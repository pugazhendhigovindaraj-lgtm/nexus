from typing import Dict, Optional
from sqlalchemy.orm import Session
from app.models.entities import Account, Merchant


def evaluate_merchant_context(db: Session, account: Account, metrics: Dict) -> Optional[Dict]:
    if account.account_category != "merchant":
        return None

    merchant = db.query(Merchant).filter(Merchant.account_id == account.id).first()
    if not merchant:
        return None

    in_count = metrics["in_count"]
    out_count = metrics["out_count"]
    unique_senders = metrics["unique_senders"]
    avg_amt = metrics["avg_amount"]
    rapid_hops = metrics["rapid_hops"]
    bh_ratio = metrics["business_hours_ratio"]

    # Counterparty diversity: high for legitimate retail/supermarket hubs
    counterparty_diversity = round(unique_senders / in_count, 3) if in_count > 0 else 0.0
    # Low outgoing ratio relative to incoming payments is expected for retail merchants
    mostly_incoming = in_count > (out_count * 2)
    ticket_deviation = abs(avg_amt - merchant.expected_ticket_size) / max(merchant.expected_ticket_size, 1.0)

    protection_score = 0.0
    if counterparty_diversity >= 0.7:
        protection_score += 0.35
    if mostly_incoming:
        protection_score += 0.25
    if rapid_hops == 0:
        protection_score += 0.20
    if bh_ratio >= 0.75:
        protection_score += 0.10
    if ticket_deviation <= 0.8:
        protection_score += 0.10

    protection_score = round(min(1.0, protection_score), 3)

    return {
        "business_name": merchant.business_name,
        "category": merchant.category,
        "expected_ticket_size": merchant.expected_ticket_size,
        "observed_avg_amount": avg_amt,
        "counterparty_diversity": counterparty_diversity,
        "mostly_incoming": mostly_incoming,
        "ticket_deviation": round(ticket_deviation, 3),
        "legitimate_hub_protection_score": protection_score,
        "recommended_risk_reduction": round(protection_score * 45.0, 2),
        "explanation": (
            f"Observed high incoming diversity ({counterparty_diversity:.0%}), "
            f"business-hours consistency ({bh_ratio:.0%}), and rapid_hops={rapid_hops} "
            f"compared against {merchant.category} baseline."
        ),
    }

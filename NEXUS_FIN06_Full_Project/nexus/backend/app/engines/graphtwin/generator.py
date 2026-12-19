import random
from datetime import datetime, timedelta, timezone
from typing import Dict, List
from sqlalchemy.orm import Session

from app.models.entities import (
    Bank, Account, AccountProfile, Merchant, Transaction, SimulationScenario, AuditLog
)

MERCHANT_TEMPLATES = [
    ("MetroFresh Supermarket", "supermarket", 45, 720.0),
    ("CityCare General Hospital", "hospital", 30, 2400.0),
    ("UrbanStyle Retail", "retail", 35, 1100.0),
    ("SpiceGarden Restaurant", "restaurant", 38, 540.0),
    ("QuickCart Online Store", "online", 50, 950.0),
    ("PayBridge Collections", "payment_collector", 60, 480.0),
]


def log_audit(db: Session, actor: str, action: str, entity_type: str, entity_id: str = None, details: dict = None):
    db.add(AuditLog(
        actor=actor,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details or {},
    ))


def generate_banking_environment(
    db: Session,
    scenario_type: str = "mixed",
    num_banks: int = 3,
    accounts_per_bank: int = 100,
    seed: int = 42,
    actor: str = "system",
) -> SimulationScenario:
    rng = random.Random(seed)
    scenario_id = f"SCEN_{scenario_type.upper()}_{seed}_{num_banks}x{accounts_per_bank}"

    existing = db.query(SimulationScenario).filter(SimulationScenario.id == scenario_id).first()
    if existing:
        return existing

    scenario = SimulationScenario(
        id=scenario_id,
        name=f"{scenario_type.replace('_', ' ').title()} ({num_banks} banks, {num_banks * accounts_per_bank} accounts)",
        scenario_type=scenario_type,
        seed=seed,
        config_json={"num_banks": num_banks, "accounts_per_bank": accounts_per_bank},
        status="generated",
    )
    db.add(scenario)
    db.flush()

    bank_ids = []
    for i in range(num_banks):
        letter = chr(65 + i) if i < 26 else f"{i + 1}"
        bank_id = f"BANK_{letter}"
        bank = db.query(Bank).filter(Bank.id == bank_id).first()
        if not bank:
            bank = Bank(id=bank_id, name=f"Nexus Synthetic Bank {letter}", code=f"NXB{letter}")
            db.add(bank)
            db.flush()
        bank_ids.append(bank_id)

    base_time = datetime.now(timezone.utc) - timedelta(days=30)

    for b_idx, bank_id in enumerate(bank_ids):
        letter = bank_id.replace("BANK_", "")
        merchant_count = 3 if scenario_type in ("high_volume_merchant", "mixed") else 2
        for a_idx in range(1, accounts_per_bank + 1):
            acc_id = f"ACC-{letter}-{a_idx:04d}"
            # Ensure unique IDs across multiple scenarios if needed
            if db.query(Account).filter(Account.id == acc_id).first():
                acc_id = f"ACC-{seed}-{letter}-{a_idx:04d}"
            created_at = base_time - timedelta(days=rng.randint(30, 365))

            if a_idx <= merchant_count:
                m_name, m_cat, m_vol, m_ticket = MERCHANT_TEMPLATES[(b_idx + a_idx) % len(MERCHANT_TEMPLATES)]
                account = Account(
                    id=acc_id,
                    bank_id=bank_id,
                    scenario_id=scenario_id,
                    account_category="merchant",
                    display_name=f"{m_name} ({letter})",
                    created_at=created_at,
                    ground_truth_label="legitimate_merchant",
                )
                db.add(account)
                db.flush()
                db.add(Merchant(
                    id=f"MRC-{scenario.seed}-{letter}-{a_idx:03d}",
                    account_id=acc_id,
                    business_name=f"{m_name} ({letter})",
                    category=m_cat,
                    expected_daily_volume=m_vol,
                    expected_ticket_size=m_ticket,
                    protection_baseline=0.85,
                ))
                db.add(AccountProfile(
                    account_id=acc_id,
                    expected_daily_tx_count=float(m_vol),
                    expected_avg_amount=m_ticket,
                    expected_in_out_ratio=3.5,
                    expected_counterparty_diversity=0.92,
                    business_hours_bias=0.85,
                ))
            else:
                account = Account(
                    id=acc_id,
                    bank_id=bank_id,
                    scenario_id=scenario_id,
                    account_category="retail_customer",
                    display_name=f"Customer {letter}-{a_idx:04d}",
                    created_at=created_at,
                    ground_truth_label="legitimate",
                )
                db.add(account)
                db.flush()
                db.add(AccountProfile(
                    account_id=acc_id,
                    expected_daily_tx_count=2.0,
                    expected_avg_amount=round(rng.uniform(800, 2500), 2),
                    expected_in_out_ratio=1.0,
                    expected_counterparty_diversity=0.45,
                    business_hours_bias=0.72,
                ))

    log_audit(db, actor, "GENERATE_ENVIRONMENT", "simulation_scenario", scenario_id, scenario.config_json)
    db.commit()
    db.refresh(scenario)
    return scenario


def generate_transactions_for_scenario(
    db: Session,
    scenario_id: str,
    normal_tx_count: int = 450,
    window_days: int = 14,
    actor: str = "system",
) -> Dict:
    scenario = db.query(SimulationScenario).filter(SimulationScenario.id == scenario_id).first()
    if not scenario:
        raise ValueError(f"Scenario '{scenario_id}' not found")

    existing_tx_count = db.query(Transaction).filter(Transaction.scenario_id == scenario_id).count()
    if existing_tx_count > 0:
        return {"scenario_id": scenario_id, "transactions_created": 0, "existing_transactions": existing_tx_count}

    rng = random.Random(scenario.seed + 100)
    accounts: List[Account] = db.query(Account).filter(Account.scenario_id == scenario_id).all()
    merchants = [a for a in accounts if a.account_category == "merchant"]
    customers = [a for a in accounts if a.account_category == "retail_customer"]

    now = datetime.now(timezone.utc)
    start_time = now - timedelta(days=window_days)
    tx_rows: List[Transaction] = []
    tx_seq = 1

    def add_tx(sender: Account, receiver: Account, amount: float, tx_type: str, ts: datetime, pattern: str):
        nonlocal tx_seq
        tx_rows.append(Transaction(
            id=f"TX-{scenario.seed}-{tx_seq:06d}",
            scenario_id=scenario_id,
            sender_id=sender.id,
            receiver_id=receiver.id,
            sender_bank_id=sender.bank_id,
            receiver_bank_id=receiver.bank_id,
            amount=round(amount, 2),
            tx_type=tx_type,
            timestamp=ts,
            ground_truth_pattern=pattern,
        ))
        tx_seq += 1

    def rand_business_time():
        day_offset = rng.randint(0, max(1, window_days - 1))
        hour = rng.randint(9, 20)
        minute = rng.randint(0, 59)
        return start_time + timedelta(days=day_offset, hours=hour, minutes=minute)

    # 1. Normal customer-to-customer & bill transfers
    for _ in range(normal_tx_count):
        s, r = rng.sample(customers, 2)
        add_tx(s, r, rng.uniform(250, 4800), rng.choice(["transfer", "salary", "bill"]), rand_business_time(), "normal")

    # 2. Legitimate high-volume merchant payments
    if merchants and scenario.scenario_type in ("normal", "high_volume_merchant", "mixed"):
        per_merchant = 90 if scenario.scenario_type in ("high_volume_merchant", "mixed") else 25
        for m in merchants:
            senders = rng.sample(customers, min(len(customers), per_merchant))
            for s in senders:
                add_tx(s, m, rng.uniform(180, 1450), "merchant_payment", rand_business_time(), "merchant_normal")

    # 3. Suspicious multi-account mule & split/convergence networks
    if scenario.scenario_type in ("suspicious_network", "split_and_converge", "mixed") and len(customers) >= 12:
        banks_present = sorted(list({a.bank_id for a in customers}))
        by_bank = {b: [a for a in customers if a.bank_id == b] for b in banks_present}

        def pick_from_bank(idx: int, offset: int) -> Account:
            b = banks_present[idx % len(banks_present)]
            return by_bank[b][offset % len(by_bank[b])]

        # Mark a small controlled ring of ground-truth suspicious accounts
        source = pick_from_bank(0, 1)
        mules = [pick_from_bank(0, 2), pick_from_bank(1, 2), pick_from_bank(1, 3), pick_from_bank(2, 2)]
        collector = pick_from_bank(2, 3)

        for acc in [source] + mules + [collector]:
            acc.ground_truth_label = "suspicious_mule"

        burst_time = now - timedelta(days=2, hours=2)
        for wave in range(3):
            t0 = burst_time + timedelta(hours=wave * 8)
            total_amt = rng.uniform(42000, 68000)
            split_amt = total_amt / len(mules)
            # Split hop across banks
            for idx, m in enumerate(mules):
                add_tx(source, m, split_amt * rng.uniform(0.95, 1.05), "split_hop", t0 + timedelta(minutes=idx * 4), "split_and_converge")
            # Rapid forwarding & convergence into collector
            for idx, m in enumerate(mules):
                add_tx(m, collector, split_amt * 0.96, "converge_hop", t0 + timedelta(minutes=22 + idx * 5), "split_and_converge")

    db.bulk_save_objects(tx_rows)
    scenario.status = "transactions_ready"
    log_audit(db, actor, "GENERATE_TRANSACTIONS", "simulation_scenario", scenario_id, {"transactions_created": len(tx_rows)})
    db.commit()
    return {"scenario_id": scenario_id, "transactions_created": len(tx_rows)}

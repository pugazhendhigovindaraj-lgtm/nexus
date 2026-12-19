import time
from typing import Dict, List
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import (
    Account, DetectionResult, RiskIndicator, SimulationResult, SimulationScenario
)
from app.engines.traceweave.engine import build_directed_graph, compute_account_graph_metrics
from app.engines.merchantshield.engine import evaluate_merchant_context
from app.engines.graphtwin.generator import log_audit


def classify_risk(score: float) -> str:
    if score >= settings.RISK_CRITICAL_THRESHOLD:
        return "Critical"
    if score >= settings.RISK_HIGH_THRESHOLD:
        return "High"
    if score >= settings.RISK_MEDIUM_THRESHOLD:
        return "Medium"
    return "Low"


def _compute_metrics(y_true: List[int], y_pred: List[int]) -> Dict:
    tp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 1 and yp == 1)
    fp = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 0 and yp == 1)
    tn = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 0 and yp == 0)
    fn = sum(1 for yt, yp in zip(y_true, y_pred) if yt == 1 and yp == 0)
    precision = round(tp / (tp + fp), 4) if (tp + fp) else 0.0
    recall = round(tp / (tp + fn), 4) if (tp + fn) else 0.0
    fpr = round(fp / (fp + tn), 4) if (fp + tn) else 0.0
    return {
        "precision": precision,
        "recall": recall,
        "false_positive_rate": fpr,
        "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
    }


def run_unified_detection(db: Session, scenario_id: str, actor: str = "system") -> Dict:
    t_start = time.perf_counter()
    scenario = db.query(SimulationScenario).filter(SimulationScenario.id == scenario_id).first()
    if not scenario:
        raise ValueError(f"Scenario '{scenario_id}' not found")

    # Clear prior detection results for clean re-run
    db.query(DetectionResult).filter(DetectionResult.scenario_id == scenario_id).delete()
    db.query(SimulationResult).filter(SimulationResult.scenario_id == scenario_id).delete()
    db.flush()

    G = build_directed_graph(db, scenario_id)
    graph_metrics = compute_account_graph_metrics(G, db, scenario_id)
    accounts = db.query(Account).filter(Account.scenario_id == scenario_id).all()

    alerts_created = 0
    y_true = []
    pred_volume_only = []
    pred_graph_only = []
    pred_nexus_unified = []

    for acc in accounts:
        m = graph_metrics.get(acc.id, {
            "in_count": 0, "out_count": 0, "total_count": 0, "in_amount": 0.0,
            "out_amount": 0.0, "avg_amount": 0.0, "unique_senders": 0,
            "unique_receivers": 0, "cross_bank_count": 0, "rapid_hops": 0,
            "in_out_ratio": 0.0, "business_hours_ratio": 1.0, "tx_ids": []
        })

        # Ground-truth label is ONLY recorded for post-hoc evaluation metrics below
        y_true.append(1 if acc.ground_truth_label == "suspicious_mule" else 0)

        # Baseline 1: Volume-only detector (flags high-volume merchants as false positives)
        vol_flag = 1 if m["total_count"] >= 20 else 0
        pred_volume_only.append(vol_flag)

        # Feature-based explainable scoring (NO access to ground_truth_label)
        indicators = []
        raw_score = 0.0

        if m["rapid_hops"] >= 1:
            contrib = min(35.0, m["rapid_hops"] * 12.0)
            raw_score += contrib
            indicators.append(("rapid_pass_through", float(m["rapid_hops"]), 12.0, contrib,
                               f"{m['rapid_hops']} rapid incoming-to-outgoing fund hop(s) within 120 minutes."))

        if m["cross_bank_count"] >= 3:
            contrib = min(22.0, m["cross_bank_count"] * 2.5)
            raw_score += contrib
            indicators.append(("cross_bank_exposure", float(m["cross_bank_count"]), 2.5, contrib,
                               f"{m['cross_bank_count']} cross-bank transactions observed."))

        if m["avg_amount"] >= 8000:
            contrib = min(25.0, (m["avg_amount"] / 10000.0) * 14.0)
            raw_score += contrib
            indicators.append(("elevated_avg_amount", m["avg_amount"], 1.4, contrib,
                               f"Elevated average transaction amount of {m['avg_amount']:,.2f}."))

        if m["total_count"] >= 20:
            contrib = 18.0
            raw_score += contrib
            indicators.append(("high_transaction_volume", float(m["total_count"]), 0.9, contrib,
                               f"High total transaction count ({m['total_count']})."))

        if m["unique_receivers"] >= 3 and m["out_count"] >= 3 and m["avg_amount"] >= 5000:
            contrib = 16.0
            raw_score += contrib
            indicators.append(("fan_out_splitting", float(m["unique_receivers"]), 4.0, contrib,
                               f"Funds distributed to {m['unique_receivers']} distinct recipients at high value."))

        initial_score = round(min(100.0, raw_score), 2)
        pred_graph_only.append(1 if initial_score >= settings.RISK_HIGH_THRESHOLD else 0)

        # MERCHANTSHIELD contextual adjustment
        merchant_ctx = evaluate_merchant_context(db, acc, m)
        adjustment = 0.0
        if merchant_ctx and m["rapid_hops"] == 0:
            adjustment = -merchant_ctx["recommended_risk_reduction"]

        final_score = round(max(0.0, min(100.0, initial_score + adjustment)), 2)
        risk_cat = classify_risk(final_score)
        pred_nexus_unified.append(1 if final_score >= settings.RISK_HIGH_THRESHOLD else 0)

        if final_score >= settings.RISK_MEDIUM_THRESHOLD:
            alert_id = f"ALT-{scenario.seed}-{acc.id}"
            reasons = [ind[4] for ind in indicators]
            if merchant_ctx:
                reasons.append(f"MERCHANTSHIELD context applied ({adjustment:+.1f} pts).")
            dr = DetectionResult(
                id=alert_id,
                scenario_id=scenario_id,
                account_id=acc.id,
                engine_source="NEXUS_UNIFIED",
                initial_risk_score=initial_score,
                merchant_adjustment=adjustment,
                final_risk_score=final_score,
                risk_category=risk_cat,
                detection_reason=" ".join(reasons) if reasons else "Elevated behavioural indicators.",
                supporting_tx_ids=m["tx_ids"],
                merchant_context=merchant_ctx,
                status="Open",
            )
            db.add(dr)
            db.flush()
            for name, obs, wt, contrib, expl in indicators:
                db.add(RiskIndicator(
                    detection_result_id=dr.id,
                    indicator_name=name,
                    observed_value=obs,
                    weight=wt,
                    contribution=round(contrib, 2),
                    explanation=expl,
                ))
            alerts_created += 1

    latency_ms = round((time.perf_counter() - t_start) * 1000.0, 2)

    for method_name, preds in [
        ("volume_only", pred_volume_only),
        ("graph_only", pred_graph_only),
        ("nexus_unified", pred_nexus_unified),
    ]:
        ev = _compute_metrics(y_true, preds)
        db.add(SimulationResult(
            scenario_id=scenario_id,
            method=method_name,
            precision=ev["precision"],
            recall=ev["recall"],
            false_positive_rate=ev["false_positive_rate"],
            latency_ms=latency_ms,
            confusion_matrix=ev["confusion_matrix"],
        ))

    scenario.status = "detected"
    log_audit(db, actor, "RUN_DETECTION", "simulation_scenario", scenario_id, {
        "alerts_created": alerts_created,
        "latency_ms": latency_ms,
    })
    db.commit()
    return {"scenario_id": scenario_id, "alerts_created": alerts_created, "latency_ms": latency_ms}

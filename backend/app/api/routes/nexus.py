from typing import Optional
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.entities import (
    Bank, Account, Merchant, Transaction, SimulationScenario,
    DetectionResult, RiskIndicator, InvestigationCase, SimulationResult, AuditLog
)
from app.engines.graphtwin.generator import (
    generate_banking_environment, generate_transactions_for_scenario, log_audit
)
from app.engines.traceweave.engine import build_directed_graph, trace_flows
from app.engines.risk_engine.engine import run_unified_detection

router = APIRouter(prefix="/api", tags=["NEXUS Intelligence"])


class GenerateEnvRequest(BaseModel):
    scenario_type: str = "mixed"
    num_banks: int = 3
    accounts_per_bank: int = 100
    seed: int = 42


class GenerateTxRequest(BaseModel):
    scenario_id: str
    normal_tx_count: int = 450
    window_days: int = 14


class TraceRequest(BaseModel):
    scenario_id: str
    account_id: str
    max_depth: int = 3


class CaseCreateRequest(BaseModel):
    alert_id: str
    assigned_to: Optional[str] = "investigator"
    note: Optional[str] = None


class CaseUpdateRequest(BaseModel):
    status: Optional[str] = None
    assigned_to: Optional[str] = None
    note: Optional[str] = None


# ---- Dashboard ----
@router.get("/dashboard/summary")
def dashboard_summary(db: Session = Depends(get_db)):
    return {
        "total_banks": db.query(Bank).count(),
        "total_accounts": db.query(Account).count(),
        "total_transactions": db.query(Transaction).count(),
        "legitimate_merchants": db.query(Merchant).count(),
        "total_scenarios": db.query(SimulationScenario).count(),
        "flagged_accounts": db.query(DetectionResult).filter(DetectionResult.risk_category.in_(["Medium", "High", "Critical"])).count(),
        "critical_alerts": db.query(DetectionResult).filter(DetectionResult.risk_category == "Critical").count(),
        "open_cases": db.query(InvestigationCase).filter(InvestigationCase.status != "Closed").count(),
    }


@router.get("/dashboard/alerts")
def dashboard_alerts(limit: int = 25, db: Session = Depends(get_db)):
    alerts = db.query(DetectionResult).order_by(DetectionResult.final_risk_score.desc()).limit(limit).all()
    return [
        {
            "id": a.id,
            "scenario_id": a.scenario_id,
            "account_id": a.account_id,
            "initial_risk_score": a.initial_risk_score,
            "merchant_adjustment": a.merchant_adjustment,
            "final_risk_score": a.final_risk_score,
            "risk_category": a.risk_category,
            "detection_reason": a.detection_reason,
            "status": a.status,
            "merchant_context": a.merchant_context,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in alerts
    ]


@router.get("/dashboard/activity")
def dashboard_activity(limit: int = 20, db: Session = Depends(get_db)):
    logs = db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "actor": l.actor,
            "action": l.action,
            "entity_type": l.entity_type,
            "entity_id": l.entity_id,
            "details": l.details,
            "timestamp": l.timestamp.isoformat() if l.timestamp else None,
        }
        for l in logs
    ]


# ---- Banking & Network ----
@router.get("/banks")
def list_banks(db: Session = Depends(get_db)):
    return [{"id": b.id, "name": b.name, "code": b.code} for b in db.query(Bank).all()]


@router.get("/accounts")
def list_accounts(scenario_id: Optional[str] = None, bank_id: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(Account)
    if scenario_id:
        q = q.filter(Account.scenario_id == scenario_id)
    if bank_id:
        q = q.filter(Account.bank_id == bank_id)
    return [
        {
            "id": a.id,
            "bank_id": a.bank_id,
            "scenario_id": a.scenario_id,
            "account_category": a.account_category,
            "display_name": a.display_name,
        }
        for a in q.limit(500).all()
    ]


@router.get("/network/graph")
def network_graph(scenario_id: str = Query(...), limit_edges: int = 250, db: Session = Depends(get_db)):
    G = build_directed_graph(db, scenario_id)
    alerts = {
        r.account_id: {"score": r.final_risk_score, "category": r.risk_category}
        for r in db.query(DetectionResult).filter(DetectionResult.scenario_id == scenario_id).all()
    }
    nodes = [
        {
            "id": nid,
            "bank_id": data.get("bank_id"),
            "account_category": data.get("account_category"),
            "display_name": data.get("display_name"),
            "risk_score": alerts.get(nid, {}).get("score", 0.0),
            "risk_category": alerts.get(nid, {}).get("category", "Low"),
        }
        for nid, data in G.nodes(data=True)
    ]
    edges = [
        {
            "source": u,
            "target": v,
            "total_amount": round(data["total_amount"], 2),
            "tx_count": data["tx_count"],
            "cross_bank": data["cross_bank"],
        }
        for u, v, data in list(G.edges(data=True))[:limit_edges]
    ]
    return {"scenario_id": scenario_id, "nodes": nodes, "edges": edges}


# ---- TRACEWEAVE ----
@router.post("/trace/forward")
def trace_forward(req: TraceRequest, db: Session = Depends(get_db)):
    try:
        return trace_flows(db, req.scenario_id, req.account_id, direction="forward", max_depth=req.max_depth)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/trace/reverse")
def trace_reverse(req: TraceRequest, db: Session = Depends(get_db)):
    try:
        return trace_flows(db, req.scenario_id, req.account_id, direction="reverse", max_depth=req.max_depth)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ---- MERCHANTSHIELD ----
@router.get("/merchant/profiles")
def merchant_profiles(db: Session = Depends(get_db)):
    merchants = db.query(Merchant).all()
    return [
        {
            "id": m.id,
            "account_id": m.account_id,
            "business_name": m.business_name,
            "category": m.category,
            "expected_daily_volume": m.expected_daily_volume,
            "expected_ticket_size": m.expected_ticket_size,
            "protection_baseline": m.protection_baseline,
        }
        for m in merchants
    ]


# ---- GRAPH TWIN & Detection ----
@router.get("/simulation/scenarios")
def list_scenarios(db: Session = Depends(get_db)):
    return [
        {
            "id": s.id,
            "name": s.name,
            "scenario_type": s.scenario_type,
            "seed": s.seed,
            "status": s.status,
            "config_json": s.config_json,
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s in db.query(SimulationScenario).order_by(SimulationScenario.created_at.desc()).all()
    ]


@router.post("/simulation/generate")
def sim_generate(req: GenerateEnvRequest, db: Session = Depends(get_db)):
    scen = generate_banking_environment(
        db, req.scenario_type, req.num_banks, req.accounts_per_bank, req.seed, actor="api_user"
    )
    return {"id": scen.id, "name": scen.name, "status": scen.status}


@router.post("/simulation/transactions")
def sim_transactions(req: GenerateTxRequest, db: Session = Depends(get_db)):
    try:
        return generate_transactions_for_scenario(
            db, req.scenario_id, req.normal_tx_count, req.window_days, actor="api_user"
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/detection/run")
def detection_run(scenario_id: str = Query(...), db: Session = Depends(get_db)):
    try:
        return run_unified_detection(db, scenario_id, actor="api_user")
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/detection/performance")
def detection_performance(scenario_id: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(SimulationResult)
    if scenario_id:
        q = q.filter(SimulationResult.scenario_id == scenario_id)
    return [
        {
            "scenario_id": r.scenario_id,
            "method": r.method,
            "precision": r.precision,
            "recall": r.recall,
            "false_positive_rate": r.false_positive_rate,
            "latency_ms": r.latency_ms,
            "confusion_matrix": r.confusion_matrix,
        }
        for r in q.all()
    ]


# ---- Investigations ----
@router.get("/investigations")
def list_investigations(db: Session = Depends(get_db)):
    cases = db.query(InvestigationCase).order_by(InvestigationCase.created_at.desc()).all()
    return [
        {
            "id": c.id,
            "alert_id": c.alert_id,
            "account_id": c.account_id,
            "assigned_to": c.assigned_to,
            "status": c.status,
            "notes": c.notes or [],
            "updated_at": c.updated_at.isoformat() if c.updated_at else None,
        }
        for c in cases
    ]


@router.post("/investigations")
def create_investigation(req: CaseCreateRequest, db: Session = Depends(get_db)):
    alert = db.query(DetectionResult).filter(DetectionResult.id == req.alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    count = db.query(InvestigationCase).count() + 1
    case_id = f"CASE-{count:04d}"
    notes = []
    if req.note:
        notes.append({"author": req.assigned_to or "investigator", "text": req.note, "timestamp": datetime.now(timezone.utc).isoformat()})
    case = InvestigationCase(
        id=case_id,
        alert_id=alert.id,
        account_id=alert.account_id,
        assigned_to=req.assigned_to,
        status="New",
        notes=notes,
    )
    db.add(case)
    log_audit(db, req.assigned_to or "investigator", "CREATE_CASE", "investigation_case", case_id, {"alert_id": alert.id})
    db.commit()
    return {"id": case.id, "alert_id": case.alert_id, "status": case.status}


@router.patch("/investigations/{case_id}")
def update_investigation(case_id: str, req: CaseUpdateRequest, db: Session = Depends(get_db)):
    case = db.query(InvestigationCase).filter(InvestigationCase.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    if req.status:
        case.status = req.status
    if req.assigned_to:
        case.assigned_to = req.assigned_to
    if req.note:
        current_notes = list(case.notes or [])
        current_notes.append({"author": case.assigned_to or "investigator", "text": req.note, "timestamp": datetime.now(timezone.utc).isoformat()})
        case.notes = current_notes
    log_audit(db, case.assigned_to or "investigator", "UPDATE_CASE", "investigation_case", case_id, {"status": case.status})
    db.commit()
    return {"id": case.id, "status": case.status, "assigned_to": case.assigned_to, "notes": case.notes}

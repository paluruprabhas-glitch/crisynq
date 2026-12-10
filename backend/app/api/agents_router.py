from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.db_models import (
    AgentMessage,
    AgentRun,
    ApprovalRequest,
    AuditLog,
    DeliveryOrder,
    EmergencyIncident,
    Notification,
    ResourceAllocation,
    User,
)
from app.orchestrator.workflow import execute_emergency_orchestration
from app.schemas.api_schemas import ApprovalDecisionRequest, DeliveryStatusUpdate
from app.security.auth import get_client_ip, get_current_user, require_roles
from app.security.guardrails import sanitize_text
from app.services.analytics_service import compute_analytics_overview
from app.services.approval_service import decide_approval
from app.services.audit_service import ws_manager
from app.services.delivery_service import list_serialized_deliveries, transition_delivery_status
from app.simulation.flood_simulation import (
    SIMULATION_STATE,
    advance_simulation_deliveries,
    reset_simulation_data,
    seed_flood_scenario,
    start_flood_simulation,
)

router = APIRouter(prefix="/api", tags=["AI Agents, Approvals, Deliveries, Simulation & Analytics"])


@router.post("/orchestrate/{incident_id}")
async def trigger_orchestration(
    incident_id: str,
    current_user: User = Depends(require_roles("emergency_coordinator", "field_responder")),
    db: Session = Depends(get_db),
):
    """Execute the 6-agent LangGraph orchestration pipeline for a given incident."""
    try:
        return await execute_emergency_orchestration(db, incident_id=incident_id, actor_user=current_user)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/agents/runs")
def list_agent_runs(
    incident_id: Optional[str] = None,
    include_simulated: bool = False,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return persisted agent execution records with inputs, outputs, evidence, and confidence."""
    q = db.query(AgentRun)
    if incident_id:
        q = q.filter(AgentRun.incident_id == incident_id)
    if not include_simulated:
        q = q.filter(AgentRun.is_simulated.is_(False))
    rows = q.order_by(AgentRun.started_at.desc()).limit(60).all()
    return [
        {
            "id": r.id,
            "workflow_run_id": r.workflow_run_id,
            "incident_id": r.incident_id,
            "agent_name": r.agent_name,
            "status": r.status,
            "current_task": r.current_task,
            "execution_mode": r.execution_mode,
            "execution_time_ms": r.execution_time_ms,
            "input_payload": r.input_payload,
            "output_payload": r.output_payload,
            "evidence": r.evidence,
            "confidence": r.confidence,
            "error_message": r.error_message,
            "connected_agents": r.connected_agents,
            "is_simulated": r.is_simulated,
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "completed_at": r.completed_at.isoformat() if r.completed_at else None,
        }
        for r in rows
    ]


@router.get("/agents/messages")
def list_agent_messages(
    incident_id: Optional[str] = None,
    include_simulated: bool = False,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return structured inter-agent messages for auditability and timeline inspection."""
    q = db.query(AgentMessage)
    if incident_id:
        q = q.filter(AgentMessage.incident_id == incident_id)
    if not include_simulated:
        q = q.filter(AgentMessage.is_simulated.is_(False))
    rows = q.order_by(AgentMessage.created_at.desc()).limit(60).all()
    return [
        {
            "id": m.id,
            "workflow_run_id": m.workflow_run_id,
            "incident_id": m.incident_id,
            "sender_agent": m.sender_agent,
            "recipient_agent": m.recipient_agent,
            "message_type": m.message_type,
            "summary": m.summary,
            "payload": m.payload,
            "is_simulated": m.is_simulated,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
        for m in rows
    ]


@router.get("/approvals")
def list_approvals(
    status_filter: Optional[str] = None,
    include_simulated: bool = False,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List pending and historical human approval requests."""
    q = db.query(ApprovalRequest)
    if not include_simulated:
        q = q.filter(ApprovalRequest.is_simulated.is_(False))
    if status_filter:
        q = q.filter(ApprovalRequest.status == status_filter)
    rows = q.order_by(ApprovalRequest.created_at.desc()).all()
    return [
        {
            "id": a.id,
            "workflow_run_id": a.workflow_run_id,
            "incident_id": a.incident_id,
            "delivery_order_id": a.delivery_order_id,
            "action_type": a.action_type,
            "title": a.title,
            "summary": a.summary,
            "ai_recommendation": a.ai_recommendation,
            "status": a.status,
            "approver_id": a.approver_id,
            "decision_comments": a.decision_comments,
            "decided_at": a.decided_at.isoformat() if a.decided_at else None,
            "is_simulated": a.is_simulated,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in rows
    ]


@router.post("/approvals/{approval_id}/decide")
def decide_approval_endpoint(
    approval_id: str,
    payload: ApprovalDecisionRequest,
    request: Request,
    current_user: User = Depends(require_roles("emergency_coordinator")),
    db: Session = Depends(get_db),
):
    """Approve or reject a proposed relief action with transactional inventory reservation."""
    approval = decide_approval(
        db,
        approval_id=approval_id,
        decision=payload.decision,
        comments=sanitize_text(payload.comments, 1000),
        approver=current_user,
        ip_address=get_client_ip(request),
    )
    return {
        "id": approval.id,
        "status": approval.status,
        "decided_at": approval.decided_at.isoformat() if approval.decided_at else None,
        "delivery_order_id": approval.delivery_order_id,
    }


@router.get("/deliveries")
def list_deliveries(
    include_simulated: bool = False,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return delivery orders with warehouse, vehicle, and latest simulated GPS tracking."""
    return list_serialized_deliveries(db, include_simulated=include_simulated)


@router.patch("/deliveries/{delivery_id}/status")
async def update_delivery_status(
    delivery_id: str,
    payload: DeliveryStatusUpdate,
    request: Request,
    current_user: User = Depends(
        require_roles("logistics_operator", "warehouse_manager", "emergency_coordinator", "field_responder")
    ),
    db: Session = Depends(get_db),
):
    """Transition delivery status while strictly blocking unapproved dispatches."""
    result = transition_delivery_status(
        db,
        delivery_id=delivery_id,
        new_status=payload.delivery_status,
        status_note=sanitize_text(payload.status_note, 255),
        progress_percent=payload.progress_percent,
        actor_user=current_user,
        ip_address=get_client_ip(request),
    )
    await ws_manager.broadcast(
        "delivery_update",
        {"order_code": result["order_code"], "delivery_status": result["delivery_status"]},
    )
    return result


@router.get("/notifications")
def list_notifications(
    include_simulated: bool = False,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List operational notifications for the command center."""
    q = db.query(Notification)
    if not include_simulated:
        q = q.filter(Notification.is_simulated.is_(False))
    rows = q.order_by(Notification.created_at.desc()).limit(40).all()
    return [
        {
            "id": n.id,
            "category": n.category,
            "severity": n.severity,
            "title": n.title,
            "message": n.message,
            "is_read": n.is_read,
            "is_simulated": n.is_simulated,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in rows
    ]


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Mark an operational notification as read."""
    notif = db.query(Notification).filter(Notification.id == notification_id).first()
    if notif:
        notif.is_read = True
        db.commit()
    return {"status": "ok"}


@router.get("/audit-logs")
def list_audit_logs(
    _admin: User = Depends(require_roles("super_admin", "emergency_coordinator")),
    db: Session = Depends(get_db),
):
    """Return immutable audit log entries for security and compliance review."""
    rows = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(100).all()
    return [
        {
            "id": a.id,
            "actor_role": a.actor_role,
            "action": a.action,
            "entity_type": a.entity_type,
            "entity_id": a.entity_id,
            "details": a.details,
            "is_simulated": a.is_simulated,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in rows
    ]


@router.get("/analytics/overview")
def analytics_overview(
    include_simulated: bool = False,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return live measured KPIs and Recharts datasets from database records."""
    return compute_analytics_overview(db, include_simulated=include_simulated)


@router.get("/simulation/state")
def get_simulation_state(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Return current flood simulation state, approvals, deliveries, and agent runs."""
    inc_id = SIMULATION_STATE.get("incident_id")
    deliveries, approvals, runs = [], [], []
    if inc_id:
        deliveries = [
            {
                "id": d.id,
                "order_code": d.order_code,
                "destination_name": d.destination_name,
                "approval_status": d.approval_status,
                "delivery_status": d.delivery_status,
                "supplies": d.supplies,
            }
            for d in db.query(DeliveryOrder).filter(DeliveryOrder.is_simulated.is_(True)).all()
        ]
        approvals = [
            {"id": a.id, "title": a.title, "status": a.status, "action_type": a.action_type}
            for a in db.query(ApprovalRequest).filter(ApprovalRequest.is_simulated.is_(True)).all()
        ]
        runs = [
            {
                "id": r.id,
                "agent_name": r.agent_name,
                "status": r.status,
                "execution_time_ms": r.execution_time_ms,
                "confidence": r.confidence,
            }
            for r in db.query(AgentRun).filter(AgentRun.is_simulated.is_(True)).order_by(AgentRun.started_at.asc()).all()
        ]
    return {
        "simulation_state": SIMULATION_STATE,
        "deliveries": deliveries,
        "approvals": approvals,
        "agent_runs": runs,
    }


@router.post("/simulation/seed")
def seed_simulation_endpoint(
    current_user: User = Depends(require_roles("emergency_coordinator", "field_responder")),
    db: Session = Depends(get_db),
):
    """Seed isolated simulated flood emergency scenario data."""
    return seed_flood_scenario(db, actor_user=current_user)


@router.post("/simulation/start")
async def start_simulation_endpoint(
    current_user: User = Depends(require_roles("emergency_coordinator")),
    db: Session = Depends(get_db),
):
    """Seed (if needed) and execute the 6-agent flood simulation workflow."""
    return await start_flood_simulation(db, actor_user=current_user)


@router.post("/simulation/pause")
def pause_simulation(_user: User = Depends(require_roles("emergency_coordinator"))):
    """Pause simulated delivery progression."""
    from datetime import datetime, timezone

    SIMULATION_STATE["status"] = "paused"
    SIMULATION_STATE["last_updated"] = datetime.now(timezone.utc).isoformat()
    return {"simulation_state": SIMULATION_STATE}


@router.post("/simulation/resume")
def resume_simulation(_user: User = Depends(require_roles("emergency_coordinator"))):
    """Resume a paused flood simulation."""
    from datetime import datetime, timezone

    if SIMULATION_STATE.get("status") == "paused":
        SIMULATION_STATE["status"] = "running"
    SIMULATION_STATE["last_updated"] = datetime.now(timezone.utc).isoformat()
    return {"simulation_state": SIMULATION_STATE}


@router.post("/simulation/advance")
async def advance_simulation_endpoint(
    _user: User = Depends(require_roles("emergency_coordinator", "logistics_operator")),
    db: Session = Depends(get_db),
):
    """Advance approved simulated relief convoys along their corridors."""
    return await advance_simulation_deliveries(db)


@router.post("/simulation/reset")
def reset_simulation_endpoint(
    _user: User = Depends(require_roles("emergency_coordinator")),
    db: Session = Depends(get_db),
):
    """Reset simulated records while preserving real operational data."""
    return reset_simulation_data(db)


@router.get("/simulation/report")
def get_simulation_report(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Generate the final labelled simulated operational response report."""
    from datetime import datetime, timezone

    inc = db.query(EmergencyIncident).filter(EmergencyIncident.is_simulated.is_(True)).first()
    if not inc:
        raise HTTPException(status_code=404, detail="No active simulation scenario found")

    runs = db.query(AgentRun).filter(AgentRun.is_simulated.is_(True)).order_by(AgentRun.started_at.asc()).all()
    allocs = db.query(ResourceAllocation).filter(ResourceAllocation.is_simulated.is_(True)).all()
    orders = db.query(DeliveryOrder).filter(DeliveryOrder.is_simulated.is_(True)).all()
    approvals = db.query(ApprovalRequest).filter(ApprovalRequest.is_simulated.is_(True)).all()

    return {
        "report_label": "SIMULATED FLOOD EMERGENCY OPERATIONAL REPORT",
        "is_simulated": True,
        "session_id": inc.simulation_session_id,
        "incident": {"id": inc.id, "title": inc.title, "severity": inc.severity, "status": inc.status},
        "agents_executed": [
            {
                "agent_name": r.agent_name,
                "execution_mode": r.execution_mode,
                "execution_time_ms": r.execution_time_ms,
                "confidence": r.confidence,
            }
            for r in runs
        ],
        "total_allocated_units": sum(a.allocated_quantity for a in allocs),
        "delivery_orders": [
            {
                "order_code": o.order_code,
                "destination": o.destination_name,
                "approval_status": o.approval_status,
                "delivery_status": o.delivery_status,
                "supplies": o.supplies,
            }
            for o in orders
        ],
        "approvals_recorded": [
            {"title": a.title, "status": a.status, "comments": a.decision_comments} for a in approvals
        ],
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

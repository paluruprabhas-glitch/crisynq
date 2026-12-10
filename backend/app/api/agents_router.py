from datetime import datetime, timezone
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
    DeliveryTracking,
    EmergencyIncident,
    Inventory,
    Notification,
    ResourceAllocation,
    SupplyRequest,
    User,
    Vehicle,
    Warehouse,
)
from app.orchestrator.workflow import execute_emergency_orchestration
from app.schemas.api_schemas import ApprovalDecisionRequest, DeliveryStatusUpdate
from app.security.auth import get_client_ip, get_current_user, require_roles
from app.security.guardrails import sanitize_text
from app.services.approval_service import decide_approval
from app.services.audit_service import create_notification, record_audit_log, ws_manager
from app.simulation.flood_simulation import (
    SIMULATION_STATE,
    advance_simulation_deliveries,
    reset_simulation_data,
    seed_flood_scenario,
    start_flood_simulation,
)

router = APIRouter(prefix="/api", tags=["AI Agents, Approvals, Deliveries, Simulation & Analytics"])


# --- Multi-Agent Orchestration & Monitoring ---
@router.post("/orchestrate/{incident_id}")
async def trigger_orchestration(
    incident_id: str,
    current_user: User = Depends(require_roles("emergency_coordinator", "field_responder")),
    db: Session = Depends(get_db),
):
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


# --- Human Approvals ---
@router.get("/approvals")
def list_approvals(
    status_filter: Optional[str] = None,
    include_simulated: bool = False,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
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


# --- Deliveries ---
@router.get("/deliveries")
def list_deliveries(
    include_simulated: bool = False,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(DeliveryOrder)
    if not include_simulated:
        q = q.filter(DeliveryOrder.is_simulated.is_(False))
    rows = q.order_by(DeliveryOrder.created_at.desc()).all()
    wh_map = {w.id: w.name for w in db.query(Warehouse).all()}
    veh_map = {v.id: v.vehicle_code for v in db.query(Vehicle).all()}
    out = []
    for d in rows:
        tracks = (
            db.query(DeliveryTracking)
            .filter(DeliveryTracking.delivery_order_id == d.id)
            .order_by(DeliveryTracking.recorded_at.desc())
            .limit(5)
            .all()
        )
        out.append(
            {
                "id": d.id,
                "order_code": d.order_code,
                "incident_id": d.incident_id,
                "warehouse_id": d.warehouse_id,
                "warehouse_name": wh_map.get(d.warehouse_id, "Unknown"),
                "destination_name": d.destination_name,
                "destination_lat": d.destination_lat,
                "destination_lng": d.destination_lng,
                "vehicle_id": d.vehicle_id,
                "vehicle_code": veh_map.get(d.vehicle_id, "Unassigned"),
                "route_option_id": d.route_option_id,
                "supplies": d.supplies,
                "estimated_distance_km": d.estimated_distance_km,
                "estimated_duration_min": d.estimated_duration_min,
                "approval_status": d.approval_status,
                "delivery_status": d.delivery_status,
                "is_simulated": d.is_simulated,
                "created_at": d.created_at.isoformat() if d.created_at else None,
                "latest_tracking": {
                    "progress_percent": tracks[0].progress_percent,
                    "status_note": tracks[0].status_note,
                    "latitude": tracks[0].latitude,
                    "longitude": tracks[0].longitude,
                    "is_simulated_gps": tracks[0].is_simulated_gps,
                }
                if tracks
                else None,
            }
        )
    return out


@router.patch("/deliveries/{delivery_id}/status")
async def update_delivery_status(
    delivery_id: str,
    payload: DeliveryStatusUpdate,
    request: Request,
    current_user: User = Depends(require_roles("logistics_operator", "warehouse_manager", "emergency_coordinator", "field_responder")),
    db: Session = Depends(get_db),
):
    order = db.query(DeliveryOrder).filter(DeliveryOrder.id == delivery_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Delivery order not found")

    # CRITICAL SECURITY INVARIANT: Never allow unapproved dispatch or transit
    if payload.delivery_status in ("preparing", "dispatched", "in_transit", "delivered"):
        if order.approval_status != "approved":
            raise HTTPException(
                status_code=403,
                detail="Human approval required: unapproved delivery orders cannot be prepared, dispatched, or delivered.",
            )

    order.delivery_status = payload.delivery_status
    order.updated_at = datetime.now(timezone.utc)

    progress = payload.progress_percent
    if progress is None:
        progress = {
            "preparing": 10.0,
            "dispatched": 25.0,
            "in_transit": 60.0,
            "delivered": 100.0,
            "delayed": 50.0,
            "cancelled": 0.0,
        }.get(payload.delivery_status, 0.0)

    if order.vehicle_id:
        veh = db.query(Vehicle).filter(Vehicle.id == order.vehicle_id).first()
        if veh:
            if payload.delivery_status == "delivered":
                veh.status = "idle"
                veh.availability = True
                veh.latitude = order.destination_lat
                veh.longitude = order.destination_lng
                veh.current_location_name = order.destination_name
            elif payload.delivery_status in ("dispatched", "in_transit"):
                veh.status = "in_transit"
                veh.availability = False
            elif payload.delivery_status == "delayed":
                veh.status = "delayed"

    # Consume reserved inventory upon delivery completion
    if payload.delivery_status == "delivered":
        for item in order.supplies or []:
            inv = db.query(Inventory).filter(Inventory.id == item.get("inventory_id")).first()
            qty = int(item.get("quantity") or 0)
            if inv and qty > 0:
                inv.quantity = max(0, inv.quantity - qty)
                inv.reserved_quantity = max(0, inv.reserved_quantity - qty)
            s_req = db.query(SupplyRequest).filter(SupplyRequest.id == item.get("supply_request_id")).first()
            if s_req:
                s_req.status = "fulfilled"
        create_notification(
            db,
            category="delivery_completed",
            severity="info",
            title=f"Delivery Completed: {order.order_code}",
            message=f"Relief convoy arrived at {order.destination_name} and completed handoff.",
            target_role="emergency_coordinator",
            related_entity_type="delivery_order",
            related_entity_id=order.id,
            is_simulated=order.is_simulated,
        )
    elif payload.delivery_status == "delayed":
        create_notification(
            db,
            category="delivery_delay",
            severity="warning",
            title=f"Delivery Delayed: {order.order_code}",
            message=payload.status_note,
            target_role="emergency_coordinator",
            related_entity_type="delivery_order",
            related_entity_id=order.id,
            is_simulated=order.is_simulated,
        )

    db.add(
        DeliveryTracking(
            delivery_order_id=order.id,
            vehicle_id=order.vehicle_id,
            latitude=order.destination_lat if payload.delivery_status == "delivered" else order.destination_lat,
            longitude=order.destination_lng if payload.delivery_status == "delivered" else order.destination_lng,
            progress_percent=progress,
            status_note=sanitize_text(payload.status_note, 255),
            is_simulated_gps=True,
        )
    )

    record_audit_log(
        db,
        actor_user=current_user,
        actor_role=current_user.role.name if current_user.role else "operator",
        action=f"delivery_status_{payload.delivery_status}",
        entity_type="delivery_order",
        entity_id=order.id,
        details={"progress": progress, "note": payload.status_note},
        ip_address=get_client_ip(request),
        is_simulated=order.is_simulated,
    )
    db.commit()
    await ws_manager.broadcast("delivery_update", {"order_code": order.order_code, "delivery_status": order.delivery_status})
    return {"id": order.id, "order_code": order.order_code, "delivery_status": order.delivery_status, "progress_percent": progress}


# --- Notifications & Audit Logs ---
@router.get("/notifications")
def list_notifications(
    include_simulated: bool = False,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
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
def mark_notification_read(notification_id: str, _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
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


# --- Analytics & Operational Report ---
@router.get("/analytics/overview")
def analytics_overview(
    include_simulated: bool = False,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inc_q = db.query(EmergencyIncident)
    req_q = db.query(SupplyRequest)
    inv_q = db.query(Inventory)
    veh_q = db.query(Vehicle)
    del_q = db.query(DeliveryOrder)
    app_q = db.query(ApprovalRequest)
    run_q = db.query(AgentRun)

    if not include_simulated:
        inc_q = inc_q.filter(EmergencyIncident.is_simulated.is_(False))
        req_q = req_q.filter(SupplyRequest.is_simulated.is_(False))
        inv_q = inv_q.filter(Inventory.is_simulated.is_(False))
        veh_q = veh_q.filter(Vehicle.is_simulated.is_(False))
        del_q = del_q.filter(DeliveryOrder.is_simulated.is_(False))
        app_q = app_q.filter(ApprovalRequest.is_simulated.is_(False))
        run_q = run_q.filter(AgentRun.is_simulated.is_(False))

    incidents = inc_q.all()
    requests = req_q.all()
    inventories = inv_q.all()
    vehicles = veh_q.all()
    deliveries = del_q.all()
    approvals = app_q.all()
    runs = run_q.all()

    total_req_qty = sum(r.required_quantity for r in requests)
    total_alloc_qty = sum(r.allocated_quantity for r in requests)
    fulfilled_reqs = sum(1 for r in requests if r.status in ("fulfilled", "allocated"))
    unfulfilled_reqs = sum(1 for r in requests if r.allocated_quantity < r.required_quantity)
    low_stock_items = sum(1 for i in inventories if (i.quantity - i.reserved_quantity) <= i.min_stock_level)
    active_vehicles = sum(1 for v in vehicles if v.status in ("assigned", "in_transit"))
    completed_deliveries = sum(1 for d in deliveries if d.delivery_status == "delivered")

    # Category breakdown for charts
    cat_stats: dict[str, dict[str, int]] = {}
    for inv in inventories:
        entry = cat_stats.setdefault(inv.category, {"available": 0, "reserved": 0, "requested": 0})
        entry["available"] += max(0, inv.quantity - inv.reserved_quantity)
        entry["reserved"] += inv.reserved_quantity
    for req in requests:
        entry = cat_stats.setdefault(req.supply_category, {"available": 0, "reserved": 0, "requested": 0})
        entry["requested"] += req.required_quantity

    # Agent stats from real AgentRun rows
    agent_perf: dict[str, dict[str, float | int]] = {}
    for run in runs:
        a = agent_perf.setdefault(run.agent_name, {"runs": 0, "total_ms": 0, "avg_confidence": 0.0})
        a["runs"] += 1
        a["total_ms"] += run.execution_time_ms
        a["avg_confidence"] += run.confidence

    agent_chart = [
        {
            "agent": name.replace(" Agent", ""),
            "runs": st["runs"],
            "avg_ms": round(st["total_ms"] / st["runs"], 1),
            "avg_confidence_pct": round((st["avg_confidence"] / st["runs"]) * 100.0, 1),
        }
        for name, st in agent_perf.items()
    ]

    return {
        "kpis": {
            "total_incidents": len(incidents),
            "active_incidents": sum(1 for i in incidents if i.status not in ("resolved", "closed")),
            "total_supply_requests": len(requests),
            "fulfilled_requests": fulfilled_reqs,
            "unfulfilled_requests": unfulfilled_reqs,
            "requested_units": total_req_qty,
            "allocated_units": total_alloc_qty,
            "total_warehouses": db.query(Warehouse).filter(Warehouse.is_simulated.is_(False) if not include_simulated else True).count(),
            "low_stock_warnings": low_stock_items,
            "total_vehicles": len(vehicles),
            "active_vehicles": active_vehicles,
            "pending_approvals": sum(1 for a in approvals if a.status == "pending"),
            "total_deliveries": len(deliveries),
            "completed_deliveries": completed_deliveries,
            "agent_executions": len(runs),
        },
        "supply_by_category": [{"category": k, **v} for k, v in cat_stats.items()],
        "agent_statistics": agent_chart,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


# --- Flood Emergency Simulation Endpoints ---
@router.get("/simulation/state")
def get_simulation_state(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    inc_id = SIMULATION_STATE.get("incident_id")
    deliveries = []
    approvals = []
    runs = []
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
    return seed_flood_scenario(db, actor_user=current_user)


@router.post("/simulation/start")
async def start_simulation_endpoint(
    current_user: User = Depends(require_roles("emergency_coordinator")),
    db: Session = Depends(get_db),
):
    return await start_flood_simulation(db, actor_user=current_user)


@router.post("/simulation/pause")
def pause_simulation(_user: User = Depends(require_roles("emergency_coordinator"))):
    SIMULATION_STATE["status"] = "paused"
    SIMULATION_STATE["last_updated"] = datetime.now(timezone.utc).isoformat()
    return {"simulation_state": SIMULATION_STATE}


@router.post("/simulation/resume")
def resume_simulation(_user: User = Depends(require_roles("emergency_coordinator"))):
    if SIMULATION_STATE.get("status") == "paused":
        SIMULATION_STATE["status"] = "running"
    SIMULATION_STATE["last_updated"] = datetime.now(timezone.utc).isoformat()
    return {"simulation_state": SIMULATION_STATE}


@router.post("/simulation/advance")
async def advance_simulation_endpoint(
    _user: User = Depends(require_roles("emergency_coordinator", "logistics_operator")),
    db: Session = Depends(get_db),
):
    return await advance_simulation_deliveries(db)


@router.post("/simulation/reset")
def reset_simulation_endpoint(
    _user: User = Depends(require_roles("emergency_coordinator")),
    db: Session = Depends(get_db),
):
    return reset_simulation_data(db)


@router.get("/simulation/report")
def get_simulation_report(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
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

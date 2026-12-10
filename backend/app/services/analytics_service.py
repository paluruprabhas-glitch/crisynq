from datetime import datetime, timezone
from typing import Any, Dict

from sqlalchemy.orm import Session

from app.models.db_models import (
    AgentRun,
    ApprovalRequest,
    DeliveryOrder,
    EmergencyIncident,
    Inventory,
    SupplyRequest,
    Vehicle,
    Warehouse,
)


def compute_analytics_overview(db: Session, include_simulated: bool = False) -> Dict[str, Any]:
    """Compute real-time operational KPIs, supply category metrics, and agent execution stats."""
    inc_q = db.query(EmergencyIncident)
    req_q = db.query(SupplyRequest)
    inv_q = db.query(Inventory)
    veh_q = db.query(Vehicle)
    del_q = db.query(DeliveryOrder)
    app_q = db.query(ApprovalRequest)
    run_q = db.query(AgentRun)
    wh_q = db.query(Warehouse)

    if not include_simulated:
        inc_q = inc_q.filter(EmergencyIncident.is_simulated.is_(False))
        req_q = req_q.filter(SupplyRequest.is_simulated.is_(False))
        inv_q = inv_q.filter(Inventory.is_simulated.is_(False))
        veh_q = veh_q.filter(Vehicle.is_simulated.is_(False))
        del_q = del_q.filter(DeliveryOrder.is_simulated.is_(False))
        app_q = app_q.filter(ApprovalRequest.is_simulated.is_(False))
        run_q = run_q.filter(AgentRun.is_simulated.is_(False))
        wh_q = wh_q.filter(Warehouse.is_simulated.is_(False))

    incidents = inc_q.all()
    requests = req_q.all()
    inventories = inv_q.all()
    vehicles = veh_q.all()
    deliveries = del_q.all()
    approvals = app_q.all()
    runs = run_q.all()

    cat_stats: dict[str, dict[str, int]] = {}
    for inv in inventories:
        entry = cat_stats.setdefault(inv.category, {"available": 0, "reserved": 0, "requested": 0})
        entry["available"] += max(0, inv.quantity - inv.reserved_quantity)
        entry["reserved"] += inv.reserved_quantity
    for req in requests:
        entry = cat_stats.setdefault(req.supply_category, {"available": 0, "reserved": 0, "requested": 0})
        entry["requested"] += req.required_quantity

    agent_perf: dict[str, dict[str, float | int]] = {}
    for run in runs:
        stats = agent_perf.setdefault(run.agent_name, {"runs": 0, "total_ms": 0, "avg_confidence": 0.0})
        stats["runs"] += 1
        stats["total_ms"] += run.execution_time_ms
        stats["avg_confidence"] += run.confidence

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
            "fulfilled_requests": sum(1 for r in requests if r.status in ("fulfilled", "allocated")),
            "unfulfilled_requests": sum(1 for r in requests if r.allocated_quantity < r.required_quantity),
            "requested_units": sum(r.required_quantity for r in requests),
            "allocated_units": sum(r.allocated_quantity for r in requests),
            "total_warehouses": wh_q.count(),
            "low_stock_warnings": sum(1 for i in inventories if (i.quantity - i.reserved_quantity) <= i.min_stock_level),
            "total_vehicles": len(vehicles),
            "active_vehicles": sum(1 for v in vehicles if v.status in ("assigned", "in_transit")),
            "pending_approvals": sum(1 for a in approvals if a.status == "pending"),
            "total_deliveries": len(deliveries),
            "completed_deliveries": sum(1 for d in deliveries if d.delivery_status == "delivered"),
            "agent_executions": len(runs),
        },
        "supply_by_category": [{"category": k, **v} for k, v in cat_stats.items()],
        "agent_statistics": agent_chart,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

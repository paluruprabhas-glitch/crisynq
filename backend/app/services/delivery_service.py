from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.db_models import (
    DeliveryOrder,
    DeliveryTracking,
    Inventory,
    SupplyRequest,
    User,
    Vehicle,
    Warehouse,
)
from app.services.audit_service import create_notification, record_audit_log

DEFAULT_PROGRESS_BY_STATUS: dict[str, float] = {
    "preparing": 10.0,
    "dispatched": 25.0,
    "in_transit": 60.0,
    "delivered": 100.0,
    "delayed": 50.0,
    "cancelled": 0.0,
}

APPROVAL_GATED_STATUSES = frozenset({"preparing", "dispatched", "in_transit", "delivered"})


def consume_reserved_inventory_for_order(db: Session, order: DeliveryOrder) -> None:
    """Deduct reserved inventory and mark linked supply requests fulfilled upon delivery completion."""
    for item in order.supplies or []:
        qty = int(item.get("quantity") or 0)
        inv_id = item.get("inventory_id")
        if inv_id and qty > 0:
            inv = db.query(Inventory).filter(Inventory.id == inv_id).first()
            if inv:
                inv.quantity = max(0, inv.quantity - qty)
                inv.reserved_quantity = max(0, inv.reserved_quantity - qty)

        req_id = item.get("supply_request_id")
        if req_id:
            s_req = db.query(SupplyRequest).filter(SupplyRequest.id == req_id).first()
            if s_req:
                s_req.status = "fulfilled"


def serialize_delivery_order(
    order: DeliveryOrder,
    wh_map: Dict[str, str],
    veh_map: Dict[str, str],
    latest_track: Optional[DeliveryTracking],
) -> Dict[str, Any]:
    """Serialize a DeliveryOrder ORM model into an API response dictionary."""
    return {
        "id": order.id,
        "order_code": order.order_code,
        "incident_id": order.incident_id,
        "warehouse_id": order.warehouse_id,
        "warehouse_name": wh_map.get(order.warehouse_id, "Unknown"),
        "destination_name": order.destination_name,
        "destination_lat": order.destination_lat,
        "destination_lng": order.destination_lng,
        "vehicle_id": order.vehicle_id,
        "vehicle_code": veh_map.get(order.vehicle_id, "Unassigned") if order.vehicle_id else "Unassigned",
        "route_option_id": order.route_option_id,
        "supplies": order.supplies,
        "estimated_distance_km": order.estimated_distance_km,
        "estimated_duration_min": order.estimated_duration_min,
        "approval_status": order.approval_status,
        "delivery_status": order.delivery_status,
        "is_simulated": order.is_simulated,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "latest_tracking": {
            "progress_percent": latest_track.progress_percent,
            "status_note": latest_track.status_note,
            "latitude": latest_track.latitude,
            "longitude": latest_track.longitude,
            "is_simulated_gps": latest_track.is_simulated_gps,
        }
        if latest_track
        else None,
    }


def list_serialized_deliveries(db: Session, include_simulated: bool = False) -> List[Dict[str, Any]]:
    """Query delivery orders along with warehouse, vehicle, and latest tracking telemetry."""
    q = db.query(DeliveryOrder)
    if not include_simulated:
        q = q.filter(DeliveryOrder.is_simulated.is_(False))
    rows = q.order_by(DeliveryOrder.created_at.desc()).all()
    wh_map = {w.id: w.name for w in db.query(Warehouse).all()}
    veh_map = {v.id: v.vehicle_code for v in db.query(Vehicle).all()}

    results: List[Dict[str, Any]] = []
    for order in rows:
        latest_track = (
            db.query(DeliveryTracking)
            .filter(DeliveryTracking.delivery_order_id == order.id)
            .order_by(DeliveryTracking.recorded_at.desc())
            .first()
        )
        results.append(serialize_delivery_order(order, wh_map, veh_map, latest_track))
    return results


def transition_delivery_status(
    db: Session,
    *,
    delivery_id: str,
    new_status: str,
    status_note: str,
    progress_percent: Optional[float],
    actor_user: User,
    ip_address: Optional[str] = None,
) -> Dict[str, Any]:
    """Validate approval gate, transition delivery status, update vehicle & inventory, and audit."""
    order = db.query(DeliveryOrder).filter(DeliveryOrder.id == delivery_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Delivery order not found")

    if new_status in APPROVAL_GATED_STATUSES and order.approval_status != "approved":
        raise HTTPException(
            status_code=403,
            detail="Human approval required: unapproved delivery orders cannot be prepared, dispatched, or delivered.",
        )

    order.delivery_status = new_status
    order.updated_at = datetime.now(timezone.utc)
    resolved_progress = (
        progress_percent if progress_percent is not None else DEFAULT_PROGRESS_BY_STATUS.get(new_status, 0.0)
    )

    _sync_vehicle_for_delivery_status(db, order, new_status)

    if new_status == "delivered":
        consume_reserved_inventory_for_order(db, order)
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
    elif new_status == "delayed":
        create_notification(
            db,
            category="delivery_delay",
            severity="warning",
            title=f"Delivery Delayed: {order.order_code}",
            message=status_note,
            target_role="emergency_coordinator",
            related_entity_type="delivery_order",
            related_entity_id=order.id,
            is_simulated=order.is_simulated,
        )

    db.add(
        DeliveryTracking(
            delivery_order_id=order.id,
            vehicle_id=order.vehicle_id,
            latitude=order.destination_lat,
            longitude=order.destination_lng,
            progress_percent=resolved_progress,
            status_note=status_note,
            is_simulated_gps=True,
        )
    )
    record_audit_log(
        db,
        actor_user=actor_user,
        actor_role=actor_user.role.name if actor_user.role else "operator",
        action=f"delivery_status_{new_status}",
        entity_type="delivery_order",
        entity_id=order.id,
        details={"progress": resolved_progress, "note": status_note},
        ip_address=ip_address,
        is_simulated=order.is_simulated,
    )
    db.commit()
    return {
        "id": order.id,
        "order_code": order.order_code,
        "delivery_status": order.delivery_status,
        "progress_percent": resolved_progress,
    }


def _sync_vehicle_for_delivery_status(db: Session, order: DeliveryOrder, new_status: str) -> None:
    if not order.vehicle_id:
        return
    veh = db.query(Vehicle).filter(Vehicle.id == order.vehicle_id).first()
    if not veh:
        return
    if new_status == "delivered":
        veh.status = "idle"
        veh.availability = True
        veh.latitude = order.destination_lat
        veh.longitude = order.destination_lng
        veh.current_location_name = order.destination_name
    elif new_status in ("dispatched", "in_transit"):
        veh.status = "in_transit"
        veh.availability = False
    elif new_status == "delayed":
        veh.status = "delayed"

from datetime import datetime, timezone
from fastapi import HTTPException, status
from sqlalchemy import update
from sqlalchemy.orm import Session
from app.integrations.email_client import send_email_notification
from app.models.db_models import (
    ApprovalRequest,
    DeliveryOrder,
    DeliveryTracking,
    EmergencyIncident,
    Inventory,
    ResourceAllocation,
    SupplyRequest,
    User,
    Vehicle,
    Warehouse,
)
from app.services.audit_service import create_notification, record_audit_log


def decide_approval(
    db: Session,
    *,
    approval_id: str,
    decision: str,
    comments: str,
    approver: User,
    ip_address: str | None = None,
) -> ApprovalRequest:
    """
    Human-in-the-loop approval handler.
    When approved for a delivery order:
    - Executes transactional inventory reservation (atomic decrement checking quantity >= reserved_quantity + qty).
    - Prevents negative stock and double allocation.
    - Updates delivery_order to 'approved' (still requires operator to mark preparing/dispatched).
    - Assigns vehicle status and logs initial tracking point.
    """
    approval = db.query(ApprovalRequest).filter(ApprovalRequest.id == approval_id).first()
    if not approval:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")
    if approval.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Approval request already decided as '{approval.status}'",
        )

    now = datetime.now(timezone.utc)
    approval.status = decision
    approval.approver_id = approver.id
    approval.decision_comments = comments
    approval.decided_at = now

    if approval.delivery_order_id:
        order = db.query(DeliveryOrder).filter(DeliveryOrder.id == approval.delivery_order_id).first()
        if not order:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Linked delivery order not found")

        if decision == "approved":
            # Transactional atomic inventory reservation per line item
            for item in order.supplies or []:
                inv_id = item.get("inventory_id")
                qty = int(item.get("quantity") or 0)
                req_id = item.get("supply_request_id")
                if qty <= 0 or not inv_id:
                    continue

                # Atomic conditional UPDATE preventing negative/over-allocated stock
                stmt = (
                    update(Inventory)
                    .where(
                        Inventory.id == inv_id,
                        (Inventory.quantity - Inventory.reserved_quantity) >= qty,
                    )
                    .values(reserved_quantity=Inventory.reserved_quantity + qty, last_updated_at=now)
                )
                result = db.execute(stmt)
                if result.rowcount == 0:
                    db.rollback()
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Insufficient unreserved inventory for item '{item.get('item_name')}' (needed {qty}).",
                    )

                if req_id:
                    s_req = db.query(SupplyRequest).filter(SupplyRequest.id == req_id).first()
                    if s_req:
                        s_req.allocated_quantity = min(s_req.required_quantity, s_req.allocated_quantity + qty)
                        s_req.status = (
                            "allocated" if s_req.allocated_quantity >= s_req.required_quantity else "partially_allocated"
                        )

            # Update ResourceAllocation records
            allocs = (
                db.query(ResourceAllocation)
                .filter(
                    ResourceAllocation.incident_id == order.incident_id,
                    ResourceAllocation.warehouse_id == order.warehouse_id,
                    ResourceAllocation.status == "proposed",
                )
                .all()
            )
            for alloc in allocs:
                alloc.status = "reserved"

            order.approval_status = "approved"
            order.delivery_status = "approved"

            if order.vehicle_id:
                veh = db.query(Vehicle).filter(Vehicle.id == order.vehicle_id).first()
                if veh:
                    veh.status = "assigned"
                    veh.availability = False

            wh = db.query(Warehouse).filter(Warehouse.id == order.warehouse_id).first()
            if wh:
                db.add(
                    DeliveryTracking(
                        delivery_order_id=order.id,
                        vehicle_id=order.vehicle_id,
                        latitude=wh.latitude,
                        longitude=wh.longitude,
                        progress_percent=0.0,
                        status_note=f"Approved by {approver.full_name}; awaiting warehouse dispatch preparation.",
                        is_simulated_gps=True,
                    )
                )

            incident = db.query(EmergencyIncident).filter(EmergencyIncident.id == order.incident_id).first()
            if incident and incident.status in ("reported", "analysing", "planned"):
                incident.status = "responding"

            create_notification(
                db,
                category="pending_approval",
                severity="info",
                title=f"Dispatch Approved: {order.order_code}",
                message=f"{approver.full_name} approved {order.order_code} to {order.destination_name}. Inventory reserved transactionally.",
                target_role="logistics_operator",
                related_entity_type="delivery_order",
                related_entity_id=order.id,
                is_simulated=order.is_simulated,
            )
        else:
            order.approval_status = "rejected"
            order.delivery_status = "cancelled"
            allocs = (
                db.query(ResourceAllocation)
                .filter(
                    ResourceAllocation.incident_id == order.incident_id,
                    ResourceAllocation.warehouse_id == order.warehouse_id,
                    ResourceAllocation.status == "proposed",
                )
                .all()
            )
            for alloc in allocs:
                alloc.status = "cancelled"

    record_audit_log(
        db,
        actor_user=approver,
        actor_role=approver.role.name if approver.role else "emergency_coordinator",
        action=f"approval_{decision}",
        entity_type="approval_request",
        entity_id=approval.id,
        details={"comments": comments, "delivery_order_id": approval.delivery_order_id},
        ip_address=ip_address,
        is_simulated=approval.is_simulated,
    )
    send_email_notification(
        to_email=approver.email,
        subject=f"Approval {decision.upper()}: {approval.title}",
        body=f"Decision recorded by {approver.full_name}. Comments: {comments or 'None'}",
    )
    db.commit()
    db.refresh(approval)
    return approval

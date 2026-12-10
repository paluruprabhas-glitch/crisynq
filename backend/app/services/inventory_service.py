from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.db_models import Inventory, User, Warehouse
from app.security.guardrails import sanitize_text
from app.services.audit_service import create_notification, record_audit_log


def add_or_increment_inventory(
    db: Session,
    *,
    warehouse_id: str,
    item_name: str,
    category: str,
    quantity: int,
    unit: str,
    min_stock_level: int,
    actor_user: User,
    ip_address: Optional[str] = None,
) -> Dict[str, Any]:
    """Create a warehouse inventory item or increment existing stock safely."""
    wh = db.query(Warehouse).filter(Warehouse.id == warehouse_id).first()
    if not wh:
        raise HTTPException(status_code=404, detail="Warehouse not found")

    clean_name = sanitize_text(item_name, 150)
    existing = (
        db.query(Inventory)
        .filter(
            Inventory.warehouse_id == warehouse_id,
            Inventory.category == category,
            Inventory.item_name == clean_name,
        )
        .first()
    )
    if existing:
        existing.quantity += quantity
        existing.last_updated_at = datetime.now(timezone.utc)
        item = existing
    else:
        item = Inventory(
            warehouse_id=warehouse_id,
            item_name=clean_name,
            category=category,
            quantity=quantity,
            reserved_quantity=0,
            unit=sanitize_text(unit, 40),
            min_stock_level=min_stock_level,
            is_simulated=wh.is_simulated,
        )
        db.add(item)
    db.flush()

    record_audit_log(
        db,
        actor_user=actor_user,
        actor_role=actor_user.role.name if actor_user.role else "warehouse_manager",
        action="inventory_added",
        entity_type="inventory",
        entity_id=item.id,
        details={"quantity": quantity, "category": category},
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(item)
    return {
        "id": item.id,
        "warehouse_id": item.warehouse_id,
        "item_name": item.item_name,
        "category": item.category,
        "quantity": item.quantity,
        "reserved_quantity": item.reserved_quantity,
        "available_quantity": max(0, item.quantity - item.reserved_quantity),
    }


def adjust_inventory_quantity(
    db: Session,
    *,
    inventory_id: str,
    delta_quantity: int,
    reason: str,
    actor_user: User,
    ip_address: Optional[str] = None,
) -> Dict[str, Any]:
    """Adjust warehouse inventory while enforcing non-negative and reserved stock invariants."""
    item = db.query(Inventory).filter(Inventory.id == inventory_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Inventory item not found")

    new_qty = item.quantity + delta_quantity
    if new_qty < 0 or new_qty < item.reserved_quantity:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot reduce stock below zero or reserved quantity ({item.reserved_quantity}).",
        )

    item.quantity = new_qty
    item.last_updated_at = datetime.now(timezone.utc)
    if (item.quantity - item.reserved_quantity) <= item.min_stock_level:
        create_notification(
            db,
            category="inventory_shortage",
            severity="warning",
            title=f"Low Stock Warning: {item.item_name}",
            message=(
                f"Available quantity ({item.quantity - item.reserved_quantity}) "
                f"is at or below minimum threshold ({item.min_stock_level})."
            ),
            target_role="warehouse_manager",
            related_entity_type="inventory",
            related_entity_id=item.id,
        )

    record_audit_log(
        db,
        actor_user=actor_user,
        actor_role=actor_user.role.name if actor_user.role else "warehouse_manager",
        action="inventory_adjusted",
        entity_type="inventory",
        entity_id=item.id,
        details={"delta": delta_quantity, "new_quantity": new_qty, "reason": sanitize_text(reason, 300)},
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(item)
    return {
        "id": item.id,
        "quantity": item.quantity,
        "reserved_quantity": item.reserved_quantity,
        "available_quantity": item.quantity - item.reserved_quantity,
    }

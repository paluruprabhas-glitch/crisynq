from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.integrations.routing_client import compute_candidate_routes
from app.integrations.weather_client import fetch_weather_observation
from app.models.db_models import (
    EmergencyIncident,
    Inventory,
    RouteOption,
    Supplier,
    SupplyRequest,
    User,
    Vehicle,
    Warehouse,
    WeatherObservation,
)
from app.optimisation.solver import compute_priority_score
from app.schemas.api_schemas import (
    InventoryAdjust,
    InventoryCreate,
    SupplierCreate,
    SupplyRequestCreate,
    VehicleCreate,
    VehicleLocationUpdate,
    WeatherFetchRequest,
)
from app.security.auth import get_client_ip, get_current_user, require_roles
from app.security.guardrails import sanitize_text
from app.services.audit_service import create_notification, record_audit_log

router = APIRouter(prefix="/api", tags=["Supply Chain, Weather, Vehicles & Routes"])


# --- Warehouses & Inventory ---
@router.get("/warehouses")
def list_warehouses(
    include_simulated: bool = False,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Warehouse)
    if not include_simulated:
        q = q.filter(Warehouse.is_simulated.is_(False))
    rows = q.order_by(Warehouse.name).all()
    return [
        {
            "id": w.id,
            "name": w.name,
            "code": w.code,
            "location_name": w.location_name,
            "latitude": w.latitude,
            "longitude": w.longitude,
            "capacity_units": w.capacity_units,
            "status": w.status,
            "is_simulated": w.is_simulated,
        }
        for w in rows
    ]


@router.get("/inventory")
def list_inventory(
    include_simulated: bool = False,
    category: Optional[str] = None,
    warehouse_id: Optional[str] = None,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Inventory)
    if not include_simulated:
        q = q.filter(Inventory.is_simulated.is_(False))
    if category:
        q = q.filter(Inventory.category == category)
    if warehouse_id:
        q = q.filter(Inventory.warehouse_id == warehouse_id)
    rows = q.order_by(Inventory.category, Inventory.item_name).all()
    wh_map = {w.id: w.name for w in db.query(Warehouse).all()}
    return [
        {
            "id": i.id,
            "warehouse_id": i.warehouse_id,
            "warehouse_name": wh_map.get(i.warehouse_id, "Unknown"),
            "item_name": i.item_name,
            "category": i.category,
            "quantity": i.quantity,
            "reserved_quantity": i.reserved_quantity,
            "available_quantity": max(0, i.quantity - i.reserved_quantity),
            "unit": i.unit,
            "min_stock_level": i.min_stock_level,
            "low_stock": max(0, i.quantity - i.reserved_quantity) <= i.min_stock_level,
            "is_simulated": i.is_simulated,
            "last_updated_at": i.last_updated_at.isoformat() if i.last_updated_at else None,
        }
        for i in rows
    ]


@router.post("/inventory", status_code=status.HTTP_201_CREATED)
def add_inventory_item(
    payload: InventoryCreate,
    request: Request,
    current_user: User = Depends(require_roles("warehouse_manager", "emergency_coordinator")),
    db: Session = Depends(get_db),
):
    wh = db.query(Warehouse).filter(Warehouse.id == payload.warehouse_id).first()
    if not wh:
        raise HTTPException(status_code=404, detail="Warehouse not found")

    existing = (
        db.query(Inventory)
        .filter(
            Inventory.warehouse_id == payload.warehouse_id,
            Inventory.category == payload.category,
            Inventory.item_name == sanitize_text(payload.item_name, 150),
        )
        .first()
    )
    if existing:
        existing.quantity += payload.quantity
        existing.last_updated_at = datetime.now(timezone.utc)
        item = existing
    else:
        item = Inventory(
            warehouse_id=payload.warehouse_id,
            item_name=sanitize_text(payload.item_name, 150),
            category=payload.category,
            quantity=payload.quantity,
            reserved_quantity=0,
            unit=sanitize_text(payload.unit, 40),
            min_stock_level=payload.min_stock_level,
            is_simulated=wh.is_simulated,
        )
        db.add(item)
    db.flush()
    record_audit_log(
        db,
        actor_user=current_user,
        actor_role=current_user.role.name if current_user.role else "warehouse_manager",
        action="inventory_added",
        entity_type="inventory",
        entity_id=item.id,
        details={"quantity": payload.quantity, "category": payload.category},
        ip_address=get_client_ip(request),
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


@router.patch("/inventory/{inventory_id}/adjust")
def adjust_inventory(
    inventory_id: str,
    payload: InventoryAdjust,
    request: Request,
    current_user: User = Depends(require_roles("warehouse_manager")),
    db: Session = Depends(get_db),
):
    item = db.query(Inventory).filter(Inventory.id == inventory_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Inventory item not found")

    new_qty = item.quantity + payload.delta_quantity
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
            message=f"Available quantity ({item.quantity - item.reserved_quantity}) is at or below minimum threshold ({item.min_stock_level}).",
            target_role="warehouse_manager",
            related_entity_type="inventory",
            related_entity_id=item.id,
        )
    record_audit_log(
        db,
        actor_user=current_user,
        actor_role=current_user.role.name if current_user.role else "warehouse_manager",
        action="inventory_adjusted",
        entity_type="inventory",
        entity_id=item.id,
        details={"delta": payload.delta_quantity, "new_quantity": new_qty, "reason": payload.reason},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(item)
    return {
        "id": item.id,
        "quantity": item.quantity,
        "reserved_quantity": item.reserved_quantity,
        "available_quantity": item.quantity - item.reserved_quantity,
    }


# --- Suppliers ---
@router.get("/suppliers")
def list_suppliers(
    include_simulated: bool = False,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Supplier)
    if not include_simulated:
        q = q.filter(Supplier.is_simulated.is_(False))
    rows = q.order_by(Supplier.name).all()
    return [
        {
            "id": s.id,
            "name": s.name,
            "location_name": s.location_name,
            "latitude": s.latitude,
            "longitude": s.longitude,
            "contact_name": s.contact_name,
            "contact_email": s.contact_email,
            "contact_phone": s.contact_phone,
            "available_supplies": s.available_supplies,
            "capacity_per_day": s.capacity_per_day,
            "availability_status": s.availability_status,
            "is_simulated": s.is_simulated,
        }
        for s in rows
    ]


@router.post("/suppliers", status_code=status.HTTP_201_CREATED)
def create_supplier(
    payload: SupplierCreate,
    _user: User = Depends(require_roles("warehouse_manager", "emergency_coordinator")),
    db: Session = Depends(get_db),
):
    sup = Supplier(
        name=sanitize_text(payload.name, 180),
        location_name=sanitize_text(payload.location_name, 200),
        latitude=payload.latitude,
        longitude=payload.longitude,
        contact_name=sanitize_text(payload.contact_name, 120),
        contact_email=payload.contact_email,
        contact_phone=sanitize_text(payload.contact_phone, 50),
        available_supplies=payload.available_supplies,
        capacity_per_day=payload.capacity_per_day,
    )
    db.add(sup)
    db.commit()
    db.refresh(sup)
    return {"id": sup.id, "name": sup.name}


# --- Vehicles ---
@router.get("/vehicles")
def list_vehicles(
    include_simulated: bool = False,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Vehicle)
    if not include_simulated:
        q = q.filter(Vehicle.is_simulated.is_(False))
    rows = q.order_by(Vehicle.vehicle_code).all()
    return [
        {
            "id": v.id,
            "vehicle_code": v.vehicle_code,
            "vehicle_type": v.vehicle_type,
            "capacity_units": v.capacity_units,
            "warehouse_id": v.warehouse_id,
            "current_location_name": v.current_location_name,
            "latitude": v.latitude,
            "longitude": v.longitude,
            "availability": v.availability,
            "status": v.status,
            "is_simulated": v.is_simulated,
            "gps_is_simulated": v.gps_is_simulated,
            "updated_at": v.updated_at.isoformat() if v.updated_at else None,
        }
        for v in rows
    ]


@router.post("/vehicles", status_code=status.HTTP_201_CREATED)
def create_vehicle(
    payload: VehicleCreate,
    _user: User = Depends(require_roles("logistics_operator", "emergency_coordinator")),
    db: Session = Depends(get_db),
):
    if db.query(Vehicle).filter(Vehicle.vehicle_code == payload.vehicle_code).first():
        raise HTTPException(status_code=409, detail="Vehicle code already exists")
    veh = Vehicle(
        vehicle_code=sanitize_text(payload.vehicle_code, 50),
        vehicle_type=sanitize_text(payload.vehicle_type, 60),
        capacity_units=payload.capacity_units,
        warehouse_id=payload.warehouse_id,
        current_location_name=sanitize_text(payload.current_location_name, 200),
        latitude=payload.latitude,
        longitude=payload.longitude,
        availability=True,
        status="idle",
        gps_is_simulated=True,
    )
    db.add(veh)
    db.commit()
    db.refresh(veh)
    return {"id": veh.id, "vehicle_code": veh.vehicle_code}


@router.patch("/vehicles/{vehicle_id}/location")
def update_vehicle_location(
    vehicle_id: str,
    payload: VehicleLocationUpdate,
    _user: User = Depends(require_roles("logistics_operator")),
    db: Session = Depends(get_db),
):
    veh = db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
    if not veh:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    veh.current_location_name = sanitize_text(payload.current_location_name, 200)
    veh.latitude = payload.latitude
    veh.longitude = payload.longitude
    if payload.status:
        veh.status = payload.status
        veh.availability = payload.status == "idle"
    db.commit()
    return {"id": veh.id, "status": veh.status, "gps_is_simulated": veh.gps_is_simulated}


# --- Supply Requests ---
@router.get("/requests")
def list_supply_requests(
    include_simulated: bool = False,
    incident_id: Optional[str] = None,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(SupplyRequest)
    if not include_simulated:
        q = q.filter(SupplyRequest.is_simulated.is_(False))
    if incident_id:
        q = q.filter(SupplyRequest.incident_id == incident_id)
    rows = q.order_by(SupplyRequest.priority_score.desc(), SupplyRequest.submitted_at.desc()).all()
    return [
        {
            "id": r.id,
            "incident_id": r.incident_id,
            "location_name": r.location_name,
            "latitude": r.latitude,
            "longitude": r.longitude,
            "supply_category": r.supply_category,
            "required_quantity": r.required_quantity,
            "allocated_quantity": r.allocated_quantity,
            "urgency": r.urgency,
            "people_affected": r.people_affected,
            "priority_score": r.priority_score,
            "priority_rationale": r.priority_rationale,
            "status": r.status,
            "is_simulated": r.is_simulated,
            "submitted_at": r.submitted_at.isoformat() if r.submitted_at else None,
        }
        for r in rows
    ]


@router.post("/requests", status_code=status.HTTP_201_CREATED)
def create_supply_request(
    payload: SupplyRequestCreate,
    current_user: User = Depends(require_roles("field_responder", "emergency_coordinator")),
    db: Session = Depends(get_db),
):
    inc = db.query(EmergencyIncident).filter(EmergencyIncident.id == payload.incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    score, rationale = compute_priority_score(payload.urgency, payload.people_affected, payload.required_quantity)
    req = SupplyRequest(
        incident_id=payload.incident_id,
        location_name=sanitize_text(payload.location_name, 200),
        latitude=payload.latitude,
        longitude=payload.longitude,
        supply_category=payload.supply_category,
        required_quantity=payload.required_quantity,
        urgency=payload.urgency,
        people_affected=payload.people_affected,
        priority_score=score,
        priority_rationale=rationale,
        status="pending",
        requested_by=current_user.id,
        is_simulated=inc.is_simulated,
    )
    db.add(req)
    if payload.urgency == "critical":
        create_notification(
            db,
            category="critical_request",
            severity="critical",
            title=f"Critical Supply Request: {payload.supply_category}",
            message=f"{payload.required_quantity} units needed at {payload.location_name} ({payload.people_affected:,} affected).",
            target_role="emergency_coordinator",
            related_entity_type="supply_request",
            related_entity_id=req.id,
            is_simulated=inc.is_simulated,
        )
    db.commit()
    db.refresh(req)
    return {
        "id": req.id,
        "priority_score": req.priority_score,
        "priority_rationale": req.priority_rationale,
        "status": req.status,
    }


# --- Weather Monitoring ---
@router.get("/weather")
def list_weather_observations(
    include_simulated: bool = False,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(WeatherObservation)
    if not include_simulated:
        q = q.filter(WeatherObservation.is_simulated.is_(False))
    rows = q.order_by(WeatherObservation.observed_at.desc()).limit(30).all()
    return [
        {
            "id": w.id,
            "incident_id": w.incident_id,
            "location_name": w.location_name,
            "latitude": w.latitude,
            "longitude": w.longitude,
            "temperature_c": w.temperature_c,
            "rainfall_mm": w.rainfall_mm,
            "wind_speed_kmh": w.wind_speed_kmh,
            "condition": w.condition,
            "warnings": w.warnings,
            "forecast_summary": w.forecast_summary,
            "risk_level": w.risk_level,
            "data_source": w.data_source,
            "is_simulated": w.is_simulated,
            "observed_at": w.observed_at.isoformat() if w.observed_at else None,
        }
        for w in rows
    ]


@router.post("/weather/fetch")
async def fetch_live_or_demo_weather(
    payload: WeatherFetchRequest,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    obs = await fetch_weather_observation(
        location_name=sanitize_text(payload.location_name, 200),
        latitude=payload.latitude,
        longitude=payload.longitude,
        force_simulated=payload.force_simulated,
    )
    row = WeatherObservation(
        incident_id=payload.incident_id,
        location_name=obs["location_name"],
        latitude=obs["latitude"],
        longitude=obs["longitude"],
        temperature_c=obs["temperature_c"],
        rainfall_mm=obs["rainfall_mm"],
        wind_speed_kmh=obs["wind_speed_kmh"],
        condition=obs["condition"],
        warnings=obs["warnings"],
        forecast_summary=obs["forecast_summary"],
        risk_level=obs["risk_level"],
        data_source=obs["data_source"],
        is_simulated=obs["is_simulated"],
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, **obs}


# --- Routes & Map GeoJSON Feed ---
@router.get("/routes")
def list_routes(
    incident_id: Optional[str] = None,
    include_simulated: bool = False,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(RouteOption)
    if incident_id:
        q = q.filter(RouteOption.incident_id == incident_id)
    if not include_simulated:
        q = q.filter(RouteOption.is_simulated.is_(False))
    rows = q.order_by(RouteOption.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "incident_id": r.incident_id,
            "origin_warehouse_id": r.origin_warehouse_id,
            "destination_name": r.destination_name,
            "route_label": r.route_label,
            "distance_km": r.distance_km,
            "estimated_duration_min": r.estimated_duration_min,
            "geometry_geojson": r.geometry_geojson,
            "reported_restrictions": r.reported_restrictions,
            "safety_status": r.safety_status,
            "uncertainty_notes": r.uncertainty_notes,
            "data_source": r.data_source,
            "data_freshness": r.data_freshness.isoformat() if r.data_freshness else None,
            "is_recommended": r.is_recommended,
            "is_simulated": r.is_simulated,
        }
        for r in rows
    ]


@router.post("/routes/compare")
async def compare_custom_route(
    warehouse_id: str,
    dest_name: str,
    dest_lat: float,
    dest_lng: float,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wh = db.query(Warehouse).filter(Warehouse.id == warehouse_id).first()
    if not wh:
        raise HTTPException(status_code=404, detail="Warehouse not found")
    return await compute_candidate_routes(
        origin_name=wh.name,
        orig_lat=wh.latitude,
        orig_lng=wh.longitude,
        dest_name=sanitize_text(dest_name, 200),
        dest_lat=dest_lat,
        dest_lng=dest_lng,
        road_disruptions=[],
    )

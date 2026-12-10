from datetime import datetime, timezone
import uuid
from typing import Any, Dict, List
from sqlalchemy.orm import Session
from app.models.db_models import (
    AffectedLocation,
    AgentMessage,
    AgentRun,
    ApprovalRequest,
    DeliveryOrder,
    DeliveryTracking,
    EmergencyIncident,
    Inventory,
    Notification,
    ResourceAllocation,
    RouteOption,
    Supplier,
    SupplyRequest,
    User,
    Vehicle,
    Warehouse,
    WeatherObservation,
)
from app.orchestrator.workflow import execute_emergency_orchestration
from app.services.audit_service import record_audit_log, ws_manager


# In-memory lightweight simulation state controller (paused / running / step tracking)
SIMULATION_STATE: Dict[str, Any] = {
    "status": "idle",  # idle | running | paused | awaiting_approval | in_transit | completed
    "session_id": None,
    "incident_id": None,
    "workflow_run_id": None,
    "step_index": 0,
    "last_updated": None,
}


def reset_simulation_data(db: Session) -> Dict[str, Any]:
    """Delete only simulated records (is_simulated=True) without touching real operational data."""
    db.query(DeliveryTracking).filter(
        DeliveryTracking.delivery_order_id.in_(
            db.query(DeliveryOrder.id).filter(DeliveryOrder.is_simulated.is_(True))
        )
    ).delete(synchronize_session=False)
    db.query(ApprovalRequest).filter(ApprovalRequest.is_simulated.is_(True)).delete(synchronize_session=False)
    db.query(DeliveryOrder).filter(DeliveryOrder.is_simulated.is_(True)).delete(synchronize_session=False)
    db.query(ResourceAllocation).filter(ResourceAllocation.is_simulated.is_(True)).delete(synchronize_session=False)
    db.query(RouteOption).filter(RouteOption.is_simulated.is_(True)).delete(synchronize_session=False)
    db.query(AgentMessage).filter(AgentMessage.is_simulated.is_(True)).delete(synchronize_session=False)
    db.query(AgentRun).filter(AgentRun.is_simulated.is_(True)).delete(synchronize_session=False)
    db.query(SupplyRequest).filter(SupplyRequest.is_simulated.is_(True)).delete(synchronize_session=False)
    db.query(WeatherObservation).filter(WeatherObservation.is_simulated.is_(True)).delete(synchronize_session=False)
    db.query(AffectedLocation).filter(AffectedLocation.is_simulated.is_(True)).delete(synchronize_session=False)
    db.query(EmergencyIncident).filter(EmergencyIncident.is_simulated.is_(True)).delete(synchronize_session=False)
    db.query(Vehicle).filter(Vehicle.is_simulated.is_(True)).delete(synchronize_session=False)
    db.query(Inventory).filter(Inventory.is_simulated.is_(True)).delete(synchronize_session=False)
    db.query(Supplier).filter(Supplier.is_simulated.is_(True)).delete(synchronize_session=False)
    db.query(Warehouse).filter(Warehouse.is_simulated.is_(True)).delete(synchronize_session=False)
    db.query(Notification).filter(Notification.is_simulated.is_(True)).delete(synchronize_session=False)
    db.commit()

    SIMULATION_STATE.update(
        {
            "status": "idle",
            "session_id": None,
            "incident_id": None,
            "workflow_run_id": None,
            "step_index": 0,
            "last_updated": datetime.now(timezone.utc).isoformat(),
        }
    )
    return {"status": "reset", "simulation_state": SIMULATION_STATE}


def seed_flood_scenario(db: Session, actor_user: User | None = None) -> Dict[str, Any]:
    """
    Create the complete labelled Flood Simulation Scenario:
    - 1 severe flood incident across 3 affected locations
    - 3 simulated warehouses with varying inventory (food packets, drinking water, medical kits, blankets)
    - 5 simulated relief vehicles
    - Multiple supply requests & reported road disruptions
    """
    reset_simulation_data(db)
    session_id = f"SIM-FLOOD-{uuid.uuid4().hex[:8].upper()}"

    wh1 = Warehouse(
        name="[SIM] Delta North Hub",
        code=f"SIM-WH1-{session_id[-4:]}",
        location_name="North Basin Logistics Depot (Simulated)",
        latitude=13.1520,
        longitude=80.2410,
        capacity_units=15000,
        status="operational",
        is_simulated=True,
    )
    wh2 = Warehouse(
        name="[SIM] Central Highland Depot",
        code=f"SIM-WH2-{session_id[-4:]}",
        location_name="West Elevation Staging Hub (Simulated)",
        latitude=13.0350,
        longitude=80.1450,
        capacity_units=18000,
        status="operational",
        is_simulated=True,
    )
    wh3 = Warehouse(
        name="[SIM] South Coastal Reserve",
        code=f"SIM-WH3-{session_id[-4:]}",
        location_name="South Bypass Relief Yard (Simulated)",
        latitude=12.9050,
        longitude=80.2120,
        capacity_units=12000,
        status="operational",
        is_simulated=True,
    )
    db.add_all([wh1, wh2, wh3])
    db.flush()

    sim_inventory = [
        (wh1.id, "[SIM] Drinking Water (10L)", "drinking_water", 1100, "litres", 150),
        (wh1.id, "[SIM] Emergency Food Packets", "food_packets", 900, "packs", 120),
        (wh1.id, "[SIM] Trauma Medical Kits", "medical_kits", 140, "kits", 40),
        (wh1.id, "[SIM] Thermal Blankets", "blankets", 450, "units", 80),
        (wh2.id, "[SIM] Drinking Water (10L)", "drinking_water", 1500, "litres", 200),
        (wh2.id, "[SIM] Emergency Food Packets", "food_packets", 1300, "packs", 150),
        (wh2.id, "[SIM] Trauma Medical Kits", "medical_kits", 260, "kits", 50),
        (wh2.id, "[SIM] Thermal Blankets", "blankets", 800, "units", 100),
        (wh3.id, "[SIM] Drinking Water (10L)", "drinking_water", 550, "litres", 150),
        (wh3.id, "[SIM] Emergency Food Packets", "food_packets", 420, "packs", 100),
        (wh3.id, "[SIM] Trauma Medical Kits", "medical_kits", 65, "kits", 30),
        (wh3.id, "[SIM] Thermal Blankets", "blankets", 310, "units", 75),
    ]
    for wid, name, cat, qty, unit, min_lvl in sim_inventory:
        db.add(
            Inventory(
                warehouse_id=wid,
                item_name=name,
                category=cat,
                quantity=qty,
                reserved_quantity=0,
                unit=unit,
                min_stock_level=min_lvl,
                is_simulated=True,
            )
        )

    db.add(
        Supplier(
            name="[SIM] Regional Flood Relief Suppliers Co.",
            location_name="Industrial Corridor North (Simulated)",
            latitude=13.1750,
            longitude=80.1900,
            contact_name="Sim Dispatch Desk",
            contact_email="sim-supplier@crisynq.local",
            contact_phone="+00-000-000-0001",
            available_supplies=["drinking_water", "food_packets", "medical_kits", "blankets"],
            capacity_per_day=3000,
            availability_status="available",
            is_simulated=True,
        )
    )

    sim_vehicles = [
        ("SIM-TRK-01", "Heavy Flood Convoy 4x4", 1200, wh1.id, "[SIM] Delta North Hub", 13.1520, 80.2410),
        ("SIM-TRK-02", "High-Clearance Carrier", 950, wh2.id, "[SIM] Central Highland Depot", 13.0350, 80.1450),
        ("SIM-AMB-03", "Medical Rapid Van", 450, wh2.id, "[SIM] Central Highland Depot", 13.0365, 80.1470),
        ("SIM-TRK-04", "Regional Relief Truck", 1000, wh3.id, "[SIM] South Coastal Reserve", 12.9050, 80.2120),
        ("SIM-TRK-05", "Utility Supply Carrier", 800, wh1.id, "[SIM] Delta North Hub", 13.1505, 80.2435),
    ]
    for code, vtype, cap, wid, loc_name, lat, lng in sim_vehicles:
        db.add(
            Vehicle(
                vehicle_code=code,
                vehicle_type=vtype,
                capacity_units=cap,
                warehouse_id=wid,
                current_location_name=loc_name,
                latitude=lat,
                longitude=lng,
                availability=True,
                status="idle",
                is_simulated=True,
                gps_is_simulated=True,
            )
        )

    incident = EmergencyIncident(
        title="[SIMULATION] Severe Cyclone-Induced Urban Flood (3 Zones)",
        disaster_type="flood",
        location_name="Riverfront Basin & Coastal Wards (Simulated)",
        latitude=13.0450,
        longitude=80.2480,
        description=(
            "SIMULATED SCENARIO: 118mm rainfall over 8 hours breached inner basin levees across three residential zones. "
            "Immediate food packets, drinking water, medical kits, and blankets required."
        ),
        affected_population=8600,
        severity="critical",
        status="reported",
        infrastructure_damage="Two low-level bridges submerged; Zone B clinic running on backup generator",
        reported_road_disruptions=[
            {"road": "East Riverfront Causeway", "status": "submerged_closed", "source": "Simulated Field Scout"},
            {"road": "South Canal Underpass", "status": "waterlogged_restricted", "source": "Simulated Traffic Feed"},
        ],
        required_supplies=["drinking_water", "food_packets", "medical_kits", "blankets"],
        reported_by=actor_user.id if actor_user else None,
        is_simulated=True,
        simulation_session_id=session_id,
    )
    db.add(incident)
    db.flush()

    zones = [
        ("Zone A — Kotturpuram Flood Shelter (Sim)", 13.0185, 80.2412, 3200, "critical", "confirmed_hazard"),
        ("Zone B — Velachery Marsh Camp (Sim)", 12.9815, 80.2180, 3400, "critical", "reported_hazard"),
        ("Zone C — Mylapore Lowland Hub (Sim)", 13.0368, 80.2676, 2000, "high", "estimated_risk"),
    ]
    for name, lat, lng, pop, sev, hclass in zones:
        db.add(
            AffectedLocation(
                incident_id=incident.id,
                name=name,
                latitude=lat,
                longitude=lng,
                affected_population=pop,
                severity=sev,
                hazard_classification=hclass,
                access_notes="Simulated affected zone requiring high-clearance access",
                is_simulated=True,
            )
        )

    requests_seed = [
        ("Zone A — Kotturpuram Flood Shelter (Sim)", 13.0185, 80.2412, "drinking_water", 950, "critical", 3200),
        ("Zone A — Kotturpuram Flood Shelter (Sim)", 13.0185, 80.2412, "medical_kits", 180, "critical", 3200),
        ("Zone B — Velachery Marsh Camp (Sim)", 12.9815, 80.2180, "food_packets", 1100, "critical", 3400),
        ("Zone B — Velachery Marsh Camp (Sim)", 12.9815, 80.2180, "blankets", 750, "high", 3400),
        ("Zone C — Mylapore Lowland Hub (Sim)", 13.0368, 80.2676, "drinking_water", 650, "high", 2000),
        ("Zone C — Mylapore Lowland Hub (Sim)", 13.0368, 80.2676, "food_packets", 500, "high", 2000),
    ]
    for loc_name, lat, lng, cat, qty, urg, pop in requests_seed:
        db.add(
            SupplyRequest(
                incident_id=incident.id,
                location_name=loc_name,
                latitude=lat,
                longitude=lng,
                supply_category=cat,
                required_quantity=qty,
                urgency=urg,
                people_affected=pop,
                status="pending",
                requested_by=actor_user.id if actor_user else None,
                is_simulated=True,
            )
        )

    record_audit_log(
        db,
        actor_user=actor_user,
        actor_role=actor_user.role.name if actor_user and actor_user.role else "system",
        action="simulation_seeded",
        entity_type="emergency_incident",
        entity_id=incident.id,
        details={"session_id": session_id, "zones": 3, "warehouses": 3, "vehicles": 5},
        is_simulated=True,
    )
    db.commit()

    SIMULATION_STATE.update(
        {
            "status": "ready",
            "session_id": session_id,
            "incident_id": incident.id,
            "workflow_run_id": None,
            "step_index": 1,
            "last_updated": datetime.now(timezone.utc).isoformat(),
        }
    )
    return {
        "session_id": session_id,
        "incident_id": incident.id,
        "simulation_state": SIMULATION_STATE,
    }


async def start_flood_simulation(db: Session, actor_user: User | None = None) -> Dict[str, Any]:
    if not SIMULATION_STATE.get("incident_id"):
        seed_flood_scenario(db, actor_user=actor_user)

    incident_id = SIMULATION_STATE["incident_id"]
    SIMULATION_STATE["status"] = "running"
    SIMULATION_STATE["last_updated"] = datetime.now(timezone.utc).isoformat()

    orch_result = await execute_emergency_orchestration(
        db,
        incident_id=incident_id,
        actor_user=actor_user,
        force_simulated_external=True,
    )
    SIMULATION_STATE.update(
        {
            "status": "awaiting_approval",
            "workflow_run_id": orch_result["workflow_run_id"],
            "step_index": 10,
            "last_updated": datetime.now(timezone.utc).isoformat(),
        }
    )
    return {
        "simulation_state": SIMULATION_STATE,
        "orchestration": orch_result,
    }


async def advance_simulation_deliveries(db: Session) -> Dict[str, Any]:
    """
    Advance approved simulated deliveries along their route coordinates (clearly labelled SIMULATED GPS)
    from approved -> dispatched -> in_transit -> delivered.
    Never advances unapproved orders.
    """
    if SIMULATION_STATE.get("status") == "paused":
        return {"message": "Simulation is paused", "simulation_state": SIMULATION_STATE, "updated_orders": []}

    orders = (
        db.query(DeliveryOrder)
        .filter(
            DeliveryOrder.is_simulated.is_(True),
            DeliveryOrder.approval_status == "approved",
            DeliveryOrder.delivery_status.in_(["approved", "preparing", "dispatched", "in_transit"]),
        )
        .all()
    )
    if not orders:
        return {
            "message": "No approved simulated delivery orders ready to advance.",
            "simulation_state": SIMULATION_STATE,
            "updated_orders": [],
        }

    updated: List[Dict[str, Any]] = []
    for order in orders:
        wh = db.query(Warehouse).filter(Warehouse.id == order.warehouse_id).first()
        orig_lat = wh.latitude if wh else order.destination_lat
        orig_lng = wh.longitude if wh else order.destination_lng
        last_track = (
            db.query(DeliveryTracking)
            .filter(DeliveryTracking.delivery_order_id == order.id)
            .order_by(DeliveryTracking.recorded_at.desc())
            .first()
        )
        cur_pct = last_track.progress_percent if last_track else 0.0
        next_pct = min(100.0, cur_pct + 35.0)
        frac = next_pct / 100.0
        new_lat = round(orig_lat + (order.destination_lat - orig_lat) * frac, 5)
        new_lng = round(orig_lng + (order.destination_lng - orig_lng) * frac, 5)

        if next_pct >= 100.0:
            order.delivery_status = "delivered"
            note = "[SIMULATED GPS] Relief convoy arrived at destination & confirmed receipt."
            if order.vehicle_id:
                veh = db.query(Vehicle).filter(Vehicle.id == order.vehicle_id).first()
                if veh:
                    veh.latitude = new_lat
                    veh.longitude = new_lng
                    veh.status = "idle"
                    veh.availability = True
                    veh.current_location_name = order.destination_name
            # Release reserved inventory upon actual delivery consumption
            for item in order.supplies or []:
                inv = db.query(Inventory).filter(Inventory.id == item.get("inventory_id")).first()
                qty = int(item.get("quantity") or 0)
                if inv and qty > 0:
                    inv.quantity = max(0, inv.quantity - qty)
                    inv.reserved_quantity = max(0, inv.reserved_quantity - qty)
                s_req = db.query(SupplyRequest).filter(SupplyRequest.id == item.get("supply_request_id")).first()
                if s_req:
                    s_req.status = "fulfilled"
        elif next_pct >= 35.0:
            order.delivery_status = "in_transit"
            note = f"[SIMULATED GPS] Convoy in transit ({int(next_pct)}% complete)."
            if order.vehicle_id:
                veh = db.query(Vehicle).filter(Vehicle.id == order.vehicle_id).first()
                if veh:
                    veh.latitude = new_lat
                    veh.longitude = new_lng
                    veh.status = "in_transit"
        else:
            order.delivery_status = "dispatched"
            note = "[SIMULATED GPS] Convoy departed warehouse."

        db.add(
            DeliveryTracking(
                delivery_order_id=order.id,
                vehicle_id=order.vehicle_id,
                latitude=new_lat,
                longitude=new_lng,
                progress_percent=next_pct,
                status_note=note,
                is_simulated_gps=True,
            )
        )
        updated.append(
            {
                "order_code": order.order_code,
                "delivery_status": order.delivery_status,
                "progress_percent": next_pct,
                "latitude": new_lat,
                "longitude": new_lng,
                "is_simulated_gps": True,
            }
        )

    all_sim_orders = db.query(DeliveryOrder).filter(DeliveryOrder.is_simulated.is_(True)).all()
    if all_sim_orders and all(o.delivery_status in ("delivered", "cancelled") for o in all_sim_orders):
        SIMULATION_STATE["status"] = "completed"
        SIMULATION_STATE["step_index"] = 16
        if SIMULATION_STATE.get("incident_id"):
            inc = db.query(EmergencyIncident).filter(EmergencyIncident.id == SIMULATION_STATE["incident_id"]).first()
            if inc:
                inc.status = "resolved"
    else:
        SIMULATION_STATE["status"] = "in_transit"
        SIMULATION_STATE["step_index"] = 14

    SIMULATION_STATE["last_updated"] = datetime.now(timezone.utc).isoformat()
    db.commit()
    await ws_manager.broadcast("simulation_gps_update", {"orders": updated, "simulation_state": SIMULATION_STATE})
    return {"simulation_state": SIMULATION_STATE, "updated_orders": updated}

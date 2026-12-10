from typing import Any, Dict, List
from sqlalchemy.orm import Session
from app.agents.agent_base import BaseAgentResult, Timer
from app.models.db_models import Inventory, SupplyRequest, Vehicle, Warehouse
from app.optimisation.solver import (
    InventoryInput,
    RequestInput,
    VehicleInput,
    optimise_resource_allocation,
)


async def run_resource_optimisation_agent(
    db: Session,
    incident_id: str,
    is_simulated: bool,
) -> BaseAgentResult:
    """
    Agent 5: Resource Optimisation Agent.
    Uses Google OR-Tools deterministic MILP optimisation to rank supply requests,
    allocate available warehouse inventory without over-allocation, match vehicles
    within capacity constraints, and report unfulfilled demand.
    """
    with Timer() as timer:
        req_rows = (
            db.query(SupplyRequest)
            .filter(
                SupplyRequest.incident_id == incident_id,
                SupplyRequest.is_simulated == is_simulated,
                SupplyRequest.status.in_(["pending", "prioritised", "partially_allocated"]),
            )
            .all()
        )
        wh_rows = (
            db.query(Warehouse)
            .filter(Warehouse.is_simulated == is_simulated, Warehouse.status == "operational")
            .all()
        )
        wh_map = {w.id: w for w in wh_rows}

        inv_rows = db.query(Inventory).filter(Inventory.is_simulated == is_simulated).all()
        veh_rows = (
            db.query(Vehicle)
            .filter(Vehicle.is_simulated == is_simulated, Vehicle.availability.is_(True), Vehicle.status == "idle")
            .all()
        )

        req_inputs = [
            RequestInput(
                id=r.id,
                location_name=r.location_name,
                latitude=r.latitude,
                longitude=r.longitude,
                supply_category=r.supply_category,
                required_quantity=max(0, r.required_quantity - r.allocated_quantity),
                urgency=r.urgency,
                people_affected=r.people_affected,
            )
            for r in req_rows
            if (r.required_quantity - r.allocated_quantity) > 0
        ]

        inv_inputs: List[InventoryInput] = []
        for inv in inv_rows:
            wh = wh_map.get(inv.warehouse_id)
            if not wh:
                continue
            avail = max(0, inv.quantity - inv.reserved_quantity)
            if avail > 0:
                inv_inputs.append(
                    InventoryInput(
                        id=inv.id,
                        warehouse_id=wh.id,
                        warehouse_name=wh.name,
                        warehouse_lat=wh.latitude,
                        warehouse_lng=wh.longitude,
                        item_name=inv.item_name,
                        category=inv.category,
                        available_quantity=avail,
                    )
                )

        veh_inputs = [
            VehicleInput(
                id=v.id,
                vehicle_code=v.vehicle_code,
                vehicle_type=v.vehicle_type,
                capacity_units=v.capacity_units,
                warehouse_id=v.warehouse_id,
                latitude=v.latitude,
                longitude=v.longitude,
            )
            for v in veh_rows
        ]

        opt_result = optimise_resource_allocation(req_inputs, inv_inputs, veh_inputs)

        # Persist priority scores back onto supply_requests
        prio_lookup = {p["supply_request_id"]: p for p in opt_result["prioritised_requests"]}
        for r in req_rows:
            if r.id in prio_lookup:
                r.priority_score = prio_lookup[r.id]["priority_score"]
                r.priority_rationale = prio_lookup[r.id]["priority_rationale"]
                if r.status == "pending":
                    r.status = "prioritised"
        db.flush()

        summary = opt_result.get("summary", {})
        evidence = [
            f"Solver executed: {opt_result['solver']}",
            f"Evaluated {len(req_inputs)} active requests against {len(inv_inputs)} stocked items and {len(veh_inputs)} idle vehicles",
            f"Fulfillment rate: {summary.get('fulfillment_rate_pct', 100.0)}% ({summary.get('total_allocated_units', 0)}/{summary.get('total_requested_units', 0)} units)",
        ]
        if opt_result["unfulfilled_demand"]:
            evidence.append(f"Flagged {len(opt_result['unfulfilled_demand'])} request(s) with unfulfilled demand")

        output = {
            "request_priority": opt_result["prioritised_requests"],
            "supply_allocation": opt_result["allocations"],
            "vehicle_recommendations": opt_result["vehicle_assignments"],
            "remaining_inventory": opt_result["remaining_inventory"],
            "unfulfilled_demand": opt_result["unfulfilled_demand"],
            "allocation_explanation": opt_result["explanation"],
            "summary": summary,
        }

    return BaseAgentResult(
        agent_name="Resource Optimisation Agent",
        output=output,
        evidence=evidence,
        confidence=0.98,
        execution_mode="ortools_cbc_milp",
        execution_time_ms=timer.elapsed_ms,
        connected_agents=["Emergency Coordination Agent"],
    )

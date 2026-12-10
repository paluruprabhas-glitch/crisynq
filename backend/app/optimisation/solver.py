from dataclasses import dataclass
from typing import Any, Dict, List
from ortools.linear_solver import pywraplp
from app.integrations.routing_client import haversine_km


URGENCY_WEIGHTS = {
    "critical": 4.0,
    "high": 2.5,
    "medium": 1.5,
    "low": 1.0,
}


@dataclass
class RequestInput:
    id: str
    location_name: str
    latitude: float
    longitude: float
    supply_category: str
    required_quantity: int
    urgency: str
    people_affected: int


@dataclass
class InventoryInput:
    id: str
    warehouse_id: str
    warehouse_name: str
    warehouse_lat: float
    warehouse_lng: float
    item_name: str
    category: str
    available_quantity: int  # quantity - reserved_quantity


@dataclass
class VehicleInput:
    id: str
    vehicle_code: str
    vehicle_type: str
    capacity_units: int
    warehouse_id: str | None
    latitude: float
    longitude: float


def compute_priority_score(urgency: str, people_affected: int, required_qty: int) -> tuple[float, str]:
    base = URGENCY_WEIGHTS.get(urgency, 1.0) * 20.0
    pop_score = min(40.0, (people_affected / 100.0) * 1.6)
    scale_score = min(10.0, required_qty / 200.0)
    total = round(min(100.0, base + pop_score + scale_score), 2)
    rationale = (
        f"Urgency '{urgency}' (+{base:.1f}), affected population {people_affected} (+{pop_score:.1f}), "
        f"demand scale {required_qty} (+{scale_score:.1f}) -> priority {total}/100."
    )
    return total, rationale


def optimise_resource_allocation(
    requests: List[RequestInput],
    inventories: List[InventoryInput],
    vehicles: List[VehicleInput],
) -> Dict[str, Any]:
    """
    Deterministic Mixed-Integer / Linear Resource Optimisation using Google OR-Tools (CBC/GLOP).

    Enforces:
    1. Inventory conservation: sum_r x[r, i] <= available_quantity[i] (never over-allocates).
    2. Demand cap: sum_i x[r, i] <= required_quantity[r].
    3. Category matching: x[r, i] = 0 if request.category != inventory.category.
    4. Objective: Maximize priority-weighted allocated units while penalizing distance (km).
    5. Vehicle matching: Greedily/deterministically assigns available vehicles to warehouse->destination
       deliveries respecting vehicle capacity_units (splits or caps shipments so no vehicle exceeds capacity).
    """
    if not requests:
        return {
            "solver": "OR-Tools CBC/MILP",
            "prioritised_requests": [],
            "allocations": [],
            "unfulfilled_demand": [],
            "vehicle_assignments": [],
            "remaining_inventory": [
                {
                    "inventory_id": inv.id,
                    "warehouse_id": inv.warehouse_id,
                    "category": inv.category,
                    "remaining_quantity": inv.available_quantity,
                }
                for inv in inventories
            ],
            "explanation": "No pending supply requests to optimise.",
        }

    # Rank requests deterministically
    scored_requests = []
    for req in requests:
        score, rationale = compute_priority_score(req.urgency, req.people_affected, req.required_quantity)
        scored_requests.append((score, rationale, req))
    scored_requests.sort(key=lambda item: item[0], reverse=True)

    solver = pywraplp.Solver.CreateSolver("CBC")
    if solver is None:
        solver = pywraplp.Solver.CreateSolver("GLOP")

    # Decision variables x[r_idx, i_idx] = integer units allocated from inventory i to request r
    x: dict[tuple[int, int], Any] = {}
    distances: dict[tuple[int, int], float] = {}

    for r_idx, (score, _rat, req) in enumerate(scored_requests):
        for i_idx, inv in enumerate(inventories):
            if inv.category == req.supply_category and inv.available_quantity > 0:
                max_possible = min(req.required_quantity, inv.available_quantity)
                x[(r_idx, i_idx)] = solver.IntVar(0, max_possible, f"x_{r_idx}_{i_idx}")
                distances[(r_idx, i_idx)] = haversine_km(
                    inv.warehouse_lat, inv.warehouse_lng, req.latitude, req.longitude
                )

    # Constraint 1: Inventory conservation (never exceed available stock)
    for i_idx, inv in enumerate(inventories):
        vars_for_inv = [x[(r_idx, i_idx)] for r_idx in range(len(scored_requests)) if (r_idx, i_idx) in x]
        if vars_for_inv:
            solver.Add(sum(vars_for_inv) <= inv.available_quantity)

    # Constraint 2: Request demand upper bound
    for r_idx, (_score, _rat, req) in enumerate(scored_requests):
        vars_for_req = [x[(r_idx, i_idx)] for i_idx in range(len(inventories)) if (r_idx, i_idx) in x]
        if vars_for_req:
            solver.Add(sum(vars_for_req) <= req.required_quantity)

    # Objective: Maximize priority-weighted fulfillment minus small distance penalty
    objective = solver.Objective()
    for (r_idx, i_idx), var in x.items():
        prio_score = scored_requests[r_idx][0]
        dist_km = distances[(r_idx, i_idx)]
        # Weight priority heavily (10.0 * prio_score) and subtract 0.05 * dist_km per unit
        coeff = max(1.0, (prio_score * 10.0) - (dist_km * 0.05))
        objective.SetCoefficient(var, coeff)
    objective.SetMaximization()

    status = solver.Solve()
    if status not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
        raise RuntimeError(f"OR-Tools solver failed to find feasible solution (status={status})")

    # Track remaining stock and vehicle capacities
    inv_remaining = {inv.id: inv.available_quantity for inv in inventories}
    available_vehicles = [
        {
            "id": v.id,
            "vehicle_code": v.vehicle_code,
            "vehicle_type": v.vehicle_type,
            "capacity_units": v.capacity_units,
            "remaining_capacity": v.capacity_units,
            "warehouse_id": v.warehouse_id,
            "latitude": v.latitude,
            "longitude": v.longitude,
        }
        for v in vehicles
        if v.capacity_units > 0
    ]

    allocations: List[Dict[str, Any]] = []
    unfulfilled_demand: List[Dict[str, Any]] = []
    vehicle_assignments: List[Dict[str, Any]] = []
    prioritised_requests: List[Dict[str, Any]] = []

    for r_idx, (score, rationale, req) in enumerate(scored_requests):
        total_req_allocated = 0
        req_alloc_details = []

        for i_idx, inv in enumerate(inventories):
            if (r_idx, i_idx) not in x:
                continue
            qty = int(round(x[(r_idx, i_idx)].solution_value()))
            if qty <= 0:
                continue

            # Strictly bound to remaining inventory (defense-in-depth)
            qty = min(qty, inv_remaining[inv.id])
            if qty <= 0:
                continue

            # Assign vehicle(s) respecting vehicle capacity constraints
            qty_left_to_assign = qty
            # Prefer idle vehicles at the source warehouse, else closest available vehicle
            candidate_vehicles = sorted(
                [v for v in available_vehicles if v["remaining_capacity"] > 0],
                key=lambda v: (
                    0 if v["warehouse_id"] == inv.warehouse_id else 1,
                    haversine_km(v["latitude"], v["longitude"], inv.warehouse_lat, inv.warehouse_lng),
                    -v["remaining_capacity"],
                ),
            )

            if not candidate_vehicles:
                # Cannot transport without vehicle capacity -> record as unfulfilled transport constraint
                continue

            for veh in candidate_vehicles:
                if qty_left_to_assign <= 0:
                    break
                load = min(qty_left_to_assign, veh["remaining_capacity"])
                if load <= 0:
                    continue

                veh["remaining_capacity"] -= load
                inv_remaining[inv.id] -= load
                qty_left_to_assign -= load
                total_req_allocated += load

                dist_km = distances[(r_idx, i_idx)]
                alloc_row = {
                    "supply_request_id": req.id,
                    "location_name": req.location_name,
                    "destination_lat": req.latitude,
                    "destination_lng": req.longitude,
                    "supply_category": req.supply_category,
                    "warehouse_id": inv.warehouse_id,
                    "warehouse_name": inv.warehouse_name,
                    "inventory_id": inv.id,
                    "item_name": inv.item_name,
                    "vehicle_id": veh["id"],
                    "vehicle_code": veh["vehicle_code"],
                    "vehicle_capacity_units": veh["capacity_units"],
                    "requested_quantity": req.required_quantity,
                    "allocated_quantity": load,
                    "distance_km": dist_km,
                    "explanation": (
                        f"OR-Tools assigned {load} units of {inv.item_name} from {inv.warehouse_name} "
                        f"({dist_km} km away) via {veh['vehicle_code']} (cap {veh['capacity_units']})."
                    ),
                }
                allocations.append(alloc_row)
                req_alloc_details.append(alloc_row)
                vehicle_assignments.append(
                    {
                        "vehicle_id": veh["id"],
                        "vehicle_code": veh["vehicle_code"],
                        "warehouse_id": inv.warehouse_id,
                        "destination": req.location_name,
                        "assigned_units": load,
                        "capacity_units": veh["capacity_units"],
                        "utilisation_pct": round(
                            ((veh["capacity_units"] - veh["remaining_capacity"]) / veh["capacity_units"]) * 100.0, 1
                        ),
                    }
                )

        unfulfilled_qty = max(0, req.required_quantity - total_req_allocated)
        if unfulfilled_qty > 0:
            unfulfilled_demand.append(
                {
                    "supply_request_id": req.id,
                    "location_name": req.location_name,
                    "supply_category": req.supply_category,
                    "required_quantity": req.required_quantity,
                    "allocated_quantity": total_req_allocated,
                    "unfulfilled_quantity": unfulfilled_qty,
                    "reason": "Insufficient regional warehouse inventory or available vehicle capacity.",
                }
            )

        prioritised_requests.append(
            {
                "supply_request_id": req.id,
                "location_name": req.location_name,
                "supply_category": req.supply_category,
                "urgency": req.urgency,
                "people_affected": req.people_affected,
                "priority_score": score,
                "priority_rationale": rationale,
                "required_quantity": req.required_quantity,
                "allocated_quantity": total_req_allocated,
                "unfulfilled_quantity": unfulfilled_qty,
            }
        )

    remaining_inventory = [
        {
            "inventory_id": inv.id,
            "warehouse_id": inv.warehouse_id,
            "warehouse_name": inv.warehouse_name,
            "category": inv.category,
            "item_name": inv.item_name,
            "initial_available": inv.available_quantity,
            "remaining_quantity": inv_remaining[inv.id],
        }
        for inv in inventories
    ]

    total_req = sum(r.required_quantity for r in requests)
    total_alloc = sum(a["allocated_quantity"] for a in allocations)

    return {
        "solver": "Google OR-Tools CBC MILP",
        "prioritised_requests": prioritised_requests,
        "allocations": allocations,
        "unfulfilled_demand": unfulfilled_demand,
        "vehicle_assignments": vehicle_assignments,
        "remaining_inventory": remaining_inventory,
        "summary": {
            "total_requested_units": total_req,
            "total_allocated_units": total_alloc,
            "total_unfulfilled_units": max(0, total_req - total_alloc),
            "fulfillment_rate_pct": round((total_alloc / total_req) * 100.0, 1) if total_req > 0 else 100.0,
        },
        "explanation": (
            f"Deterministic OR-Tools optimisation allocated {total_alloc}/{total_req} requested units "
            f"across {len(allocations)} shipment assignments while respecting all warehouse stock limits and vehicle capacities."
        ),
    }

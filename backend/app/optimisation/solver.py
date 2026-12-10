from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from ortools.linear_solver import pywraplp

from app.integrations.routing_client import haversine_km

URGENCY_WEIGHTS: Dict[str, float] = {
    "critical": 4.0,
    "high": 2.5,
    "medium": 1.5,
    "low": 1.0,
}


@dataclass(frozen=True)
class RequestInput:
    """Normalized supply demand input for the deterministic OR-Tools solver."""

    id: str
    location_name: str
    latitude: float
    longitude: float
    supply_category: str
    required_quantity: int
    urgency: str
    people_affected: int


@dataclass(frozen=True)
class InventoryInput:
    """Normalized warehouse stock item available for allocation."""

    id: str
    warehouse_id: str
    warehouse_name: str
    warehouse_lat: float
    warehouse_lng: float
    item_name: str
    category: str
    available_quantity: int


@dataclass(frozen=True)
class VehicleInput:
    """Normalized relief vehicle capacity record."""

    id: str
    vehicle_code: str
    vehicle_type: str
    capacity_units: int
    warehouse_id: str | None
    latitude: float
    longitude: float


def compute_priority_score(urgency: str, people_affected: int, required_qty: int) -> Tuple[float, str]:
    """Compute a transparent 0-100 priority score and human-readable rationale."""
    base = URGENCY_WEIGHTS.get(urgency, 1.0) * 20.0
    pop_score = min(40.0, (people_affected / 100.0) * 1.6)
    scale_score = min(10.0, required_qty / 200.0)
    total = round(min(100.0, base + pop_score + scale_score), 2)
    rationale = (
        f"Urgency '{urgency}' (+{base:.1f}), affected population {people_affected} (+{pop_score:.1f}), "
        f"demand scale {required_qty} (+{scale_score:.1f}) -> priority {total}/100."
    )
    return total, rationale


def _solve_supply_milp(
    scored_requests: List[Tuple[float, str, RequestInput]],
    inventories: List[InventoryInput],
) -> Tuple[Dict[Tuple[int, int], int], Dict[Tuple[int, int], float]]:
    """Build and solve the OR-Tools CBC MILP maximizing priority-weighted supply fulfillment."""
    solver = pywraplp.Solver.CreateSolver("CBC") or pywraplp.Solver.CreateSolver("GLOP")
    if solver is None:
        raise RuntimeError("Unable to initialize OR-Tools linear solver.")

    decision_vars: Dict[Tuple[int, int], Any] = {}
    distances: Dict[Tuple[int, int], float] = {}

    for r_idx, (_score, _rat, req) in enumerate(scored_requests):
        for i_idx, inv in enumerate(inventories):
            if inv.category == req.supply_category and inv.available_quantity > 0:
                max_possible = min(req.required_quantity, inv.available_quantity)
                decision_vars[(r_idx, i_idx)] = solver.IntVar(0, max_possible, f"x_{r_idx}_{i_idx}")
                distances[(r_idx, i_idx)] = haversine_km(
                    inv.warehouse_lat, inv.warehouse_lng, req.latitude, req.longitude
                )

    for i_idx, inv in enumerate(inventories):
        vars_for_inv = [decision_vars[(r, i_idx)] for r in range(len(scored_requests)) if (r, i_idx) in decision_vars]
        if vars_for_inv:
            solver.Add(sum(vars_for_inv) <= inv.available_quantity)

    for r_idx, (_score, _rat, req) in enumerate(scored_requests):
        vars_for_req = [decision_vars[(r_idx, i)] for i in range(len(inventories)) if (r_idx, i) in decision_vars]
        if vars_for_req:
            solver.Add(sum(vars_for_req) <= req.required_quantity)

    objective = solver.Objective()
    for (r_idx, i_idx), var in decision_vars.items():
        coeff = max(1.0, (scored_requests[r_idx][0] * 10.0) - (distances[(r_idx, i_idx)] * 0.05))
        objective.SetCoefficient(var, coeff)
    objective.SetMaximization()

    status = solver.Solve()
    if status not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
        raise RuntimeError(f"OR-Tools solver failed to find feasible solution (status={status})")

    solved_quantities = {
        key: int(round(var.solution_value()))
        for key, var in decision_vars.items()
        if int(round(var.solution_value())) > 0
    }
    return solved_quantities, distances


def _assign_vehicles_for_allocation(
    *,
    req: RequestInput,
    inv: InventoryInput,
    quantity: int,
    dist_km: float,
    inv_remaining: Dict[str, int],
    available_vehicles: List[Dict[str, Any]],
) -> Tuple[int, List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Match an allocated stock slice to available vehicles respecting capacity limits."""
    qty_to_assign = min(quantity, inv_remaining[inv.id])
    if qty_to_assign <= 0:
        return 0, [], []

    candidates = sorted(
        [v for v in available_vehicles if v["remaining_capacity"] > 0],
        key=lambda v: (
            0 if v["warehouse_id"] == inv.warehouse_id else 1,
            haversine_km(v["latitude"], v["longitude"], inv.warehouse_lat, inv.warehouse_lng),
            -v["remaining_capacity"],
        ),
    )
    if not candidates:
        return 0, [], []

    assigned_total = 0
    allocs: List[Dict[str, Any]] = []
    veh_assignments: List[Dict[str, Any]] = []

    for veh in candidates:
        if qty_to_assign <= 0:
            break
        load = min(qty_to_assign, veh["remaining_capacity"])
        if load <= 0:
            continue

        veh["remaining_capacity"] -= load
        inv_remaining[inv.id] -= load
        qty_to_assign -= load
        assigned_total += load

        allocs.append(
            {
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
        )
        veh_assignments.append(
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

    return assigned_total, allocs, veh_assignments


def optimise_resource_allocation(
    requests: List[RequestInput],
    inventories: List[InventoryInput],
    vehicles: List[VehicleInput],
) -> Dict[str, Any]:
    """
    Deterministic Mixed-Integer Resource Optimisation using Google OR-Tools (CBC/GLOP).

    Guarantees inventory conservation, demand upper bounds, category matching,
    minimum-distance preference, and strict vehicle capacity enforcement.
    """
    if not requests:
        return {
            "solver": "Google OR-Tools CBC MILP",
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

    scored_requests = sorted(
        [(*compute_priority_score(r.urgency, r.people_affected, r.required_quantity), r) for r in requests],
        key=lambda item: item[0],
        reverse=True,
    )
    solved_quantities, distances = _solve_supply_milp(scored_requests, inventories)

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
        for i_idx, inv in enumerate(inventories):
            qty = solved_quantities.get((r_idx, i_idx), 0)
            if qty <= 0:
                continue
            assigned, alloc_rows, veh_rows = _assign_vehicles_for_allocation(
                req=req,
                inv=inv,
                quantity=qty,
                dist_km=distances[(r_idx, i_idx)],
                inv_remaining=inv_remaining,
                available_vehicles=available_vehicles,
            )
            total_req_allocated += assigned
            allocations.extend(alloc_rows)
            vehicle_assignments.extend(veh_rows)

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

    total_req = sum(r.required_quantity for r in requests)
    total_alloc = sum(a["allocated_quantity"] for a in allocations)

    return {
        "solver": "Google OR-Tools CBC MILP",
        "prioritised_requests": prioritised_requests,
        "allocations": allocations,
        "unfulfilled_demand": unfulfilled_demand,
        "vehicle_assignments": vehicle_assignments,
        "remaining_inventory": [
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
        ],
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

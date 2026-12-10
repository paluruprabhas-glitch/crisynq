from collections import defaultdict
from typing import Any, Dict, List, Tuple

from sqlalchemy.orm import Session

from app.agents.agent_base import BaseAgentResult, Timer
from app.integrations.gemini_client import invoke_gemini_json
from app.integrations.routing_client import haversine_km
from app.models.db_models import Inventory, Supplier, SupplyRequest, Warehouse


def _summarize_warehouse_stock(
    warehouses: List[Warehouse],
    inventory_rows: List[Inventory],
    incident_lat: float,
    incident_lng: float,
) -> Tuple[Dict[str, int], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Aggregate available unreserved stock by category and rank warehouses by proximity."""
    wh_map = {w.id: w for w in warehouses}
    available_by_cat: Dict[str, int] = defaultdict(int)
    available_inventory: List[Dict[str, Any]] = []
    wh_scores: Dict[str, Dict[str, Any]] = {}

    for inv in inventory_rows:
        wh = wh_map.get(inv.warehouse_id)
        if not wh:
            continue
        free_qty = max(0, inv.quantity - inv.reserved_quantity)
        available_by_cat[inv.category] += free_qty
        dist_km = haversine_km(wh.latitude, wh.longitude, incident_lat, incident_lng)

        available_inventory.append(
            {
                "inventory_id": inv.id,
                "warehouse_id": wh.id,
                "warehouse_name": wh.name,
                "category": inv.category,
                "item_name": inv.item_name,
                "total_quantity": inv.quantity,
                "reserved_quantity": inv.reserved_quantity,
                "available_quantity": free_qty,
                "unit": inv.unit,
                "distance_km": dist_km,
                "low_stock": free_qty <= inv.min_stock_level,
            }
        )
        score = wh_scores.setdefault(
            wh.id,
            {
                "warehouse_id": wh.id,
                "warehouse_name": wh.name,
                "code": wh.code,
                "distance_km": dist_km,
                "total_available_units": 0,
                "categories_stocked": [],
            },
        )
        score["total_available_units"] += free_qty
        if free_qty > 0 and inv.category not in score["categories_stocked"]:
            score["categories_stocked"].append(inv.category)

    recommended_warehouses = sorted(
        wh_scores.values(),
        key=lambda w: (w["distance_km"], -w["total_available_units"]),
    )
    return available_by_cat, available_inventory, recommended_warehouses


def _match_shortages_to_suppliers(
    required_by_cat: Dict[str, int],
    available_by_cat: Dict[str, int],
    suppliers: List[Supplier],
    incident_lat: float,
    incident_lng: float,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Identify category deficits and match eligible backup regional suppliers."""
    shortages: List[Dict[str, Any]] = []
    supplier_suggestions: List[Dict[str, Any]] = []

    for cat, req_qty in required_by_cat.items():
        avail_qty = available_by_cat.get(cat, 0)
        if req_qty <= avail_qty:
            continue
        deficit = req_qty - avail_qty
        shortages.append(
            {
                "category": cat,
                "required_quantity": req_qty,
                "available_quantity": avail_qty,
                "shortage_quantity": deficit,
            }
        )
        for sup in suppliers:
            if cat in (sup.available_supplies or []) and sup.availability_status != "unavailable":
                supplier_suggestions.append(
                    {
                        "supplier_id": sup.id,
                        "supplier_name": sup.name,
                        "location_name": sup.location_name,
                        "category_needed": cat,
                        "shortage_quantity": deficit,
                        "capacity_per_day": sup.capacity_per_day,
                        "availability_status": sup.availability_status,
                        "distance_km": haversine_km(sup.latitude, sup.longitude, incident_lat, incident_lng),
                        "requires_human_po_approval": True,
                    }
                )
    return shortages, supplier_suggestions


async def run_supply_chain_intelligence_agent(
    db: Session,
    incident_id: str,
    incident_lat: float,
    incident_lng: float,
    is_simulated: bool,
) -> BaseAgentResult:
    """
    Agent 3: Supply Chain Intelligence Agent.

    Queries live warehouse inventory, computes shortages against requests,
    and recommends regional backup suppliers where deficits exist.
    """
    with Timer() as timer:
        warehouses = (
            db.query(Warehouse)
            .filter(Warehouse.is_simulated == is_simulated, Warehouse.status == "operational")
            .all()
        )
        inventory_rows = db.query(Inventory).filter(Inventory.is_simulated == is_simulated).all()
        requests = (
            db.query(SupplyRequest)
            .filter(
                SupplyRequest.incident_id == incident_id,
                SupplyRequest.is_simulated == is_simulated,
                SupplyRequest.status.in_(["pending", "prioritised", "partially_allocated"]),
            )
            .all()
        )
        suppliers = db.query(Supplier).filter(Supplier.is_simulated == is_simulated).all()

        available_by_cat, available_inventory, recommended_warehouses = _summarize_warehouse_stock(
            warehouses, inventory_rows, incident_lat, incident_lng
        )

        required_by_cat: Dict[str, int] = defaultdict(int)
        for req in requests:
            required_by_cat[req.supply_category] += max(0, req.required_quantity - req.allocated_quantity)

        shortages, supplier_suggestions = _match_shortages_to_suppliers(
            required_by_cat, available_by_cat, suppliers, incident_lat, incident_lng
        )

        sourcing_explanation = (
            f"Inspected {len(inventory_rows)} inventory records across {len(recommended_warehouses)} operational warehouse(s). "
            f"Identified {len(shortages)} category shortage(s) against {len(requests)} active request(s)."
        )
        gemini_out, exec_mode = await invoke_gemini_json(
            system_instruction=(
                "You are CRISYNQ Supply Chain Intelligence Agent. Summarise inventory posture and sourcing advice in JSON with key: sourcing_note (string)."
            ),
            prompt_payload={"required": dict(required_by_cat), "available": dict(available_by_cat), "shortages": shortages},
        )
        if gemini_out and isinstance(gemini_out.get("sourcing_note"), str):
            sourcing_explanation = f"{sourcing_explanation} {gemini_out['sourcing_note']}"

        evidence = [
            f"Queried {len(warehouses)} operational warehouses and {len(inventory_rows)} live inventory items",
            f"Demand across {len(requests)} requests: {dict(required_by_cat)}",
            f"Free unreserved warehouse stock: {dict(available_by_cat)}",
        ]
        if shortages:
            evidence.append(f"Detected {len(shortages)} supply deficit(s); matched {len(supplier_suggestions)} backup supplier(s)")

        output = {
            "available_inventory": available_inventory,
            "required_quantities": dict(required_by_cat),
            "available_totals": dict(available_by_cat),
            "supply_shortages": shortages,
            "recommended_warehouses": recommended_warehouses,
            "supplier_suggestions": supplier_suggestions,
            "sourcing_explanation": sourcing_explanation,
        }

    return BaseAgentResult(
        agent_name="Supply Chain Intelligence Agent",
        output=output,
        evidence=evidence,
        confidence=0.95,
        execution_mode=exec_mode,
        execution_time_ms=timer.elapsed_ms,
        connected_agents=["Resource Optimisation Agent", "Emergency Coordination Agent"],
    )

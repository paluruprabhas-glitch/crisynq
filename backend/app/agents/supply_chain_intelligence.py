from collections import defaultdict
from typing import Any, Dict, List
from sqlalchemy.orm import Session
from app.agents.agent_base import BaseAgentResult, Timer
from app.integrations.gemini_client import invoke_gemini_json
from app.integrations.routing_client import haversine_km
from app.models.db_models import Inventory, Supplier, SupplyRequest, Warehouse


async def run_supply_chain_intelligence_agent(
    db: Session,
    incident_id: str,
    incident_lat: float,
    incident_lng: float,
    is_simulated: bool,
) -> BaseAgentResult:
    """
    Agent 3: Supply Chain Intelligence Agent.
    Queries real database inventory, warehouses, and suppliers, calculates deficits against
    submitted supply requests, and suggests regional supplier replenishment where shortages exist.
    """
    with Timer() as timer:
        warehouses = (
            db.query(Warehouse)
            .filter(Warehouse.is_simulated == is_simulated, Warehouse.status == "operational")
            .all()
        )
        wh_map = {w.id: w for w in warehouses}
        inventory_rows = (
            db.query(Inventory)
            .filter(Inventory.is_simulated == is_simulated)
            .all()
        )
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

        available_by_cat: dict[str, int] = defaultdict(int)
        available_inventory: List[Dict[str, Any]] = []
        wh_scores: dict[str, dict[str, Any]] = {}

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
            if wh.id not in wh_scores:
                wh_scores[wh.id] = {
                    "warehouse_id": wh.id,
                    "warehouse_name": wh.name,
                    "code": wh.code,
                    "distance_km": dist_km,
                    "total_available_units": 0,
                    "categories_stocked": [],
                }
            wh_scores[wh.id]["total_available_units"] += free_qty
            if free_qty > 0 and inv.category not in wh_scores[wh.id]["categories_stocked"]:
                wh_scores[wh.id]["categories_stocked"].append(inv.category)

        required_by_cat: dict[str, int] = defaultdict(int)
        for req in requests:
            remaining_need = max(0, req.required_quantity - req.allocated_quantity)
            required_by_cat[req.supply_category] += remaining_need

        shortages: List[Dict[str, Any]] = []
        supplier_suggestions: List[Dict[str, Any]] = []
        for cat, req_qty in required_by_cat.items():
            avail_qty = available_by_cat.get(cat, 0)
            if req_qty > avail_qty:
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

        recommended_warehouses = sorted(
            wh_scores.values(),
            key=lambda w: (w["distance_km"], -w["total_available_units"]),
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

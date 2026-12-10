from collections import defaultdict
from typing import Any, Dict, List
import uuid
from sqlalchemy.orm import Session
from app.agents.agent_base import BaseAgentResult, Timer
from app.integrations.gemini_client import invoke_gemini_json
from app.models.db_models import (
    ApprovalRequest,
    DeliveryOrder,
    EmergencyIncident,
    ResourceAllocation,
    RouteOption,
)
from app.services.audit_service import create_notification


async def run_emergency_coordination_agent(
    db: Session,
    *,
    workflow_run_id: str,
    incident: EmergencyIncident,
    intel_out: Dict[str, Any],
    weather_out: Dict[str, Any],
    supply_out: Dict[str, Any],
    route_out: Dict[str, Any],
    optim_out: Dict[str, Any],
    is_simulated: bool,
) -> BaseAgentResult:
    """
    Agent 6: Emergency Coordination Agent.
    Synthesises outputs from all 5 specialist agents, detects conflicts and missing info,
    creates proposed delivery orders (strictly 'pending_approval'), creates approval_requests,
    and emits operational notifications without executing autonomous dispatch.
    """
    with Timer() as timer:
        allocations = optim_out.get("supply_allocation", [])
        unfulfilled = optim_out.get("unfulfilled_demand", [])
        weather_risk = weather_out.get("risk_classification", "moderate")
        missing_info = list(intel_out.get("missing_information", []))

        # Detect cross-agent conflicts
        detected_conflicts: List[str] = []
        if weather_risk in ("high", "severe") and allocations:
            detected_conflicts.append(
                f"Weather Risk ({weather_risk.upper()}) intersects proposed convoy schedule; require high-clearance dispatch verification."
            )
        if route_out.get("restrictions_flagged_count", 0) > 0:
            detected_conflicts.append(
                "Reported road disruptions detected on primary corridors; coordinator must verify bypass clearance."
            )
        if unfulfilled:
            detected_conflicts.append(
                f"{len(unfulfilled)} request(s) cannot be fully met from regional warehouse stock; supplier purchase approval recommended."
            )

        # Group allocations by (warehouse_id, location_name, vehicle_id) to form clean delivery orders
        grouped: dict[tuple[str, str, str], List[Dict[str, Any]]] = defaultdict(list)
        for alloc in allocations:
            key = (alloc["warehouse_id"], alloc["location_name"], alloc.get("vehicle_id") or "")
            grouped[key].append(alloc)

        # Lookup candidate route per warehouse
        route_rows = db.query(RouteOption).filter(RouteOption.incident_id == incident.id).all()
        best_route_by_wh: dict[str, RouteOption] = {}
        for rt in route_rows:
            if rt.origin_warehouse_id:
                existing = best_route_by_wh.get(rt.origin_warehouse_id)
                if not existing or (rt.is_recommended and not existing.is_recommended):
                    best_route_by_wh[rt.origin_warehouse_id] = rt

        # Avoid creating duplicate proposed orders if pending approvals already exist for this workflow
        proposed_deliveries: List[Dict[str, Any]] = []
        required_approvals: List[Dict[str, Any]] = []

        # Persist ResourceAllocation records (status='proposed' — inventory NOT reserved until human approves!)
        for alloc in allocations:
            db.add(
                ResourceAllocation(
                    id=str(uuid.uuid4()),
                    workflow_run_id=workflow_run_id,
                    incident_id=incident.id,
                    supply_request_id=alloc["supply_request_id"],
                    warehouse_id=alloc["warehouse_id"],
                    inventory_id=alloc["inventory_id"],
                    vehicle_id=alloc.get("vehicle_id"),
                    requested_quantity=alloc["requested_quantity"],
                    allocated_quantity=alloc["allocated_quantity"],
                    unfulfilled_quantity=0,
                    explanation=alloc["explanation"],
                    status="proposed",
                    is_simulated=is_simulated,
                )
            )

        for idx, ((wh_id, dest_name, veh_id), items) in enumerate(grouped.items(), start=1):
            order_id = str(uuid.uuid4())
            order_code = f"{'SIM-' if is_simulated else ''}DLV-{workflow_run_id[:6].upper()}-{idx:02d}"
            rt = best_route_by_wh.get(wh_id)
            supplies_payload = [
                {
                    "supply_request_id": it["supply_request_id"],
                    "inventory_id": it["inventory_id"],
                    "category": it["supply_category"],
                    "item_name": it["item_name"],
                    "quantity": it["allocated_quantity"],
                }
                for it in items
            ]
            dest_lat = items[0]["destination_lat"]
            dest_lng = items[0]["destination_lng"]

            order = DeliveryOrder(
                id=order_id,
                order_code=order_code,
                incident_id=incident.id,
                warehouse_id=wh_id,
                destination_name=dest_name,
                destination_lat=dest_lat,
                destination_lng=dest_lng,
                vehicle_id=veh_id or None,
                route_option_id=rt.id if rt else None,
                supplies=supplies_payload,
                estimated_distance_km=rt.distance_km if rt else items[0]["distance_km"],
                estimated_duration_min=rt.estimated_duration_min if rt else round(items[0]["distance_km"] * 2.0, 1),
                approval_status="pending_approval",
                delivery_status="pending_approval",
                idempotency_key=f"{workflow_run_id}:{wh_id}:{dest_name}:{veh_id}",
                is_simulated=is_simulated,
            )
            db.add(order)
            db.flush()

            approval_id = str(uuid.uuid4())
            total_units = sum(s["quantity"] for s in supplies_payload)
            wh_name = items[0]["warehouse_name"]
            veh_code = items[0]["vehicle_code"]
            approval_title = f"Approve Dispatch {order_code}: {total_units} units -> {dest_name}"
            approval_summary = (
                f"Dispatch {veh_code} from {wh_name} carrying {total_units} relief units to {dest_name}. "
                f"Route safety remains {rt.safety_status if rt else 'UNVERIFIED_REQUIRES_FIELD_CHECK'}. "
                f"Approval will transactionally reserve inventory."
            )

            approval = ApprovalRequest(
                id=approval_id,
                workflow_run_id=workflow_run_id,
                incident_id=incident.id,
                delivery_order_id=order_id,
                action_type="vehicle_dispatch",
                title=approval_title,
                summary=approval_summary,
                ai_recommendation={
                    "order_code": order_code,
                    "warehouse": wh_name,
                    "vehicle": veh_code,
                    "supplies": supplies_payload,
                    "route_label": rt.route_label if rt else "Direct Estimated Corridor",
                    "weather_risk": weather_risk,
                    "conflicts": detected_conflicts,
                },
                status="pending",
                is_simulated=is_simulated,
            )
            db.add(approval)

            create_notification(
                db,
                category="pending_approval",
                severity="warning" if weather_risk in ("high", "severe") else "info",
                title=f"Human Approval Required: {order_code}",
                message=approval_summary,
                target_role="emergency_coordinator",
                related_entity_type="approval_request",
                related_entity_id=approval_id,
                is_simulated=is_simulated,
            )

            proposed_deliveries.append(
                {
                    "delivery_order_id": order_id,
                    "order_code": order_code,
                    "warehouse_name": wh_name,
                    "destination_name": dest_name,
                    "vehicle_code": veh_code,
                    "total_units": total_units,
                    "supplies": supplies_payload,
                    "estimated_distance_km": order.estimated_distance_km,
                    "estimated_duration_min": order.estimated_duration_min,
                    "approval_status": "pending_approval",
                }
            )
            required_approvals.append(
                {
                    "approval_request_id": approval_id,
                    "action_type": "vehicle_dispatch",
                    "title": approval_title,
                    "status": "pending",
                }
            )

        # If shortages exist, also create a supplier order approval proposal
        for sup_idx, sup in enumerate(supply_out.get("supplier_suggestions", [])[:2], start=1):
            sup_approval_id = str(uuid.uuid4())
            sup_title = f"Approve Supplier PO: {sup['shortage_quantity']} {sup['category_needed']} from {sup['supplier_name']}"
            db.add(
                ApprovalRequest(
                    id=sup_approval_id,
                    workflow_run_id=workflow_run_id,
                    incident_id=incident.id,
                    delivery_order_id=None,
                    action_type="supplier_order",
                    title=sup_title,
                    summary=f"Cover regional deficit of {sup['shortage_quantity']} {sup['category_needed']} via {sup['supplier_name']}.",
                    ai_recommendation=sup,
                    status="pending",
                    is_simulated=is_simulated,
                )
            )
            required_approvals.append(
                {
                    "approval_request_id": sup_approval_id,
                    "action_type": "supplier_order",
                    "title": sup_title,
                    "status": "pending",
                }
            )

        incident.status = "planned"
        db.flush()

        gemini_out, exec_mode = await invoke_gemini_json(
            system_instruction=(
                "You are CRISYNQ Emergency Coordination Agent. Provide JSON with: "
                "executive_brief (string) and coordinator_checklist (list of strings)."
            ),
            prompt_payload={
                "incident_title": incident.title,
                "deliveries": proposed_deliveries,
                "conflicts": detected_conflicts,
                "unfulfilled": unfulfilled,
            },
        )
        executive_brief = (
            f"Prepared {len(proposed_deliveries)} proposed relief delivery order(s) awaiting human approval "
            f"for incident '{incident.title}'."
        )
        if gemini_out and isinstance(gemini_out.get("executive_brief"), str):
            executive_brief = gemini_out["executive_brief"]

        evidence = [
            f"Synthesised outputs from 5 specialist agents for incident '{incident.title}'",
            f"Created {len(proposed_deliveries)} delivery order(s) in pending_approval state (autonomous dispatch blocked)",
            f"Created {len(required_approvals)} human approval checkpoint(s)",
        ]

        output = {
            "proposed_emergency_operation": executive_brief,
            "resource_allocation_plan": allocations,
            "proposed_delivery_schedule": proposed_deliveries,
            "candidate_routes": route_out.get("candidate_routes", [])[:4],
            "required_approvals": required_approvals,
            "detected_conflicts": detected_conflicts,
            "missing_information": missing_info,
            "outstanding_risks": intel_out.get("identified_risks", []) + weather_out.get("operational_weather_risks", []),
            "execution_status": "awaiting_human_approval",
        }

    return BaseAgentResult(
        agent_name="Emergency Coordination Agent",
        output=output,
        evidence=evidence,
        confidence=0.92 if not detected_conflicts else 0.84,
        execution_mode=exec_mode,
        execution_time_ms=timer.elapsed_ms,
        connected_agents=[
            "Emergency Intelligence Agent",
            "Weather Monitoring Agent",
            "Supply Chain Intelligence Agent",
            "Route Intelligence Agent",
            "Resource Optimisation Agent",
        ],
    )

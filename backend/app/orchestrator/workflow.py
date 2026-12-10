import asyncio
from typing import Any, Dict, List, TypedDict
import uuid
from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.agents.agent_base import persist_agent_message, persist_agent_run
from app.agents.emergency_coordination import run_emergency_coordination_agent
from app.agents.emergency_intelligence import run_emergency_intelligence_agent
from app.agents.resource_optimisation import run_resource_optimisation_agent
from app.agents.route_intelligence import run_route_intelligence_agent
from app.agents.supply_chain_intelligence import run_supply_chain_intelligence_agent
from app.agents.weather_monitoring import run_weather_monitoring_agent
from app.core.config import get_settings
from app.models.db_models import AffectedLocation, EmergencyIncident, User, WeatherObservation
from app.services.audit_service import create_notification, record_audit_log, ws_manager

settings = get_settings()


class OrchestrationState(TypedDict, total=False):
    workflow_run_id: str
    incident_id: str
    is_simulated: bool
    force_simulated_weather: bool
    force_simulated_routing: bool
    incident_data: Dict[str, Any]
    affected_locations: List[Dict[str, Any]]
    intel_out: Dict[str, Any]
    weather_out: Dict[str, Any]
    supply_out: Dict[str, Any]
    route_out: Dict[str, Any]
    optim_out: Dict[str, Any]
    coord_out: Dict[str, Any]
    errors: List[str]


async def _run_with_retry(coro_fn, retries: int, timeout_s: int):
    last_err = None
    for attempt in range(retries + 1):
        try:
            return await asyncio.wait_for(coro_fn(), timeout=timeout_s)
        except Exception as exc:
            last_err = exc
            if attempt < retries:
                await asyncio.sleep(0.25)
    raise last_err


async def execute_emergency_orchestration(
    db: Session,
    incident_id: str,
    actor_user: User | None = None,
    force_simulated_external: bool = False,
) -> Dict[str, Any]:
    """
    Central LangGraph Multi-Agent Orchestrator.
    Executes all 6 specialised agents in a structured StateGraph with message passing,
    retries, timeouts, database persistence, WebSocket broadcasts, and human approval checkpoint.
    """
    incident = db.query(EmergencyIncident).filter(EmergencyIncident.id == incident_id).first()
    if not incident:
        raise ValueError(f"Incident {incident_id} not found")

    workflow_run_id = str(uuid.uuid4())
    is_sim = bool(incident.is_simulated or force_simulated_external)

    incident.status = "analysing"
    db.flush()

    affected_rows = db.query(AffectedLocation).filter(AffectedLocation.incident_id == incident.id).all()
    affected_list = [
        {
            "id": loc.id,
            "name": loc.name,
            "latitude": loc.latitude,
            "longitude": loc.longitude,
            "affected_population": loc.affected_population,
            "severity": loc.severity,
            "hazard_classification": loc.hazard_classification,
        }
        for loc in affected_rows
    ]
    incident_dict = {
        "id": incident.id,
        "title": incident.title,
        "disaster_type": incident.disaster_type,
        "location_name": incident.location_name,
        "latitude": incident.latitude,
        "longitude": incident.longitude,
        "description": incident.description,
        "affected_population": incident.affected_population,
        "severity": incident.severity,
        "infrastructure_damage": incident.infrastructure_damage,
        "reported_road_disruptions": incident.reported_road_disruptions,
        "required_supplies": incident.required_supplies,
    }

    timeout_s = settings.AGENT_TIMEOUT_SECONDS
    retries = settings.AGENT_MAX_RETRIES

    async def node_emergency_intel(state: OrchestrationState) -> OrchestrationState:
        res = await _run_with_retry(
            lambda: run_emergency_intelligence_agent(state["incident_data"], state["affected_locations"]),
            retries,
            timeout_s,
        )
        persist_agent_run(
            db,
            workflow_run_id=workflow_run_id,
            incident_id=incident.id,
            agent_name=res.agent_name,
            current_task="Analysing disaster report, severity criteria, and baseline resource needs",
            input_payload={"incident_title": incident.title, "affected_zones": len(affected_list)},
            result=res,
            is_simulated=is_sim,
        )
        persist_agent_message(
            db,
            workflow_run_id=workflow_run_id,
            incident_id=incident.id,
            sender_agent="Emergency Intelligence Agent",
            recipient_agent="Weather & Supply & Route Agents",
            message_type="intelligence_assessment",
            summary=f"Classified as {res.output['incident_classification']} ({len(affected_list)} zone(s)).",
            payload={"preliminary_severity": res.output["preliminary_severity"], "recommended_resources": res.output["recommended_resources"]},
            is_simulated=is_sim,
        )
        db.commit()
        await ws_manager.broadcast("agent_step", {"workflow_run_id": workflow_run_id, "agent": res.agent_name, "status": "completed"})
        return {"intel_out": res.output}

    async def node_weather(state: OrchestrationState) -> OrchestrationState:
        res = await _run_with_retry(
            lambda: run_weather_monitoring_agent(
                state["incident_data"],
                state["affected_locations"],
                force_simulated=state["force_simulated_weather"],
            ),
            retries,
            timeout_s,
        )
        # Store primary weather observation
        obs_list = res.output.get("weather_observations", [])
        if obs_list:
            top = obs_list[0]
            db.add(
                WeatherObservation(
                    incident_id=incident.id,
                    location_name=top["location_name"],
                    latitude=top["latitude"],
                    longitude=top["longitude"],
                    temperature_c=top["temperature_c"],
                    rainfall_mm=top["rainfall_mm"],
                    wind_speed_kmh=top["wind_speed_kmh"],
                    condition=top["condition"],
                    warnings=top["warnings"],
                    forecast_summary=top["forecast_summary"],
                    risk_level=top["risk_level"],
                    data_source=top["data_source"],
                    is_simulated=top["is_simulated"],
                )
            )
            if top["risk_level"] in ("high", "severe"):
                create_notification(
                    db,
                    category="weather_warning",
                    severity="critical" if top["risk_level"] == "severe" else "warning",
                    title=f"Weather Risk ({top['risk_level'].upper()}): {top['location_name']}",
                    message=res.output.get("operational_advisory", "Elevated weather hazard detected."),
                    target_role="emergency_coordinator",
                    related_entity_type="incident",
                    related_entity_id=incident.id,
                    is_simulated=is_sim,
                )
        persist_agent_run(
            db,
            workflow_run_id=workflow_run_id,
            incident_id=incident.id,
            agent_name=res.agent_name,
            current_task="Retrieving meteorological data and evaluating operational weather risk",
            input_payload={"location": incident.location_name, "force_simulated": state["force_simulated_weather"]},
            result=res,
            is_simulated=is_sim,
        )
        persist_agent_message(
            db,
            workflow_run_id=workflow_run_id,
            incident_id=incident.id,
            sender_agent="Weather Monitoring Agent",
            recipient_agent="Emergency Coordination Agent",
            message_type="weather_risk_report",
            summary=f"Weather risk {res.output['risk_classification'].upper()} via {res.output['data_source']}.",
            payload={"risk_classification": res.output["risk_classification"], "is_simulated": res.output["is_simulated"]},
            is_simulated=is_sim,
        )
        db.commit()
        await ws_manager.broadcast("agent_step", {"workflow_run_id": workflow_run_id, "agent": res.agent_name, "status": "completed"})
        return {"weather_out": res.output}

    async def node_supply_chain(state: OrchestrationState) -> OrchestrationState:
        res = await _run_with_retry(
            lambda: run_supply_chain_intelligence_agent(
                db, incident.id, incident.latitude, incident.longitude, incident.is_simulated
            ),
            retries,
            timeout_s,
        )
        if res.output.get("supply_shortages"):
            create_notification(
                db,
                category="inventory_shortage",
                severity="warning",
                title=f"Supply Shortages Detected ({len(res.output['supply_shortages'])})",
                message=res.output.get("sourcing_explanation", "Regional stock below requested quantities."),
                target_role="warehouse_manager",
                related_entity_type="incident",
                related_entity_id=incident.id,
                is_simulated=is_sim,
            )
        persist_agent_run(
            db,
            workflow_run_id=workflow_run_id,
            incident_id=incident.id,
            agent_name=res.agent_name,
            current_task="Auditing warehouse stock, deficits, and backup regional suppliers",
            input_payload={"incident_id": incident.id},
            result=res,
            is_simulated=is_sim,
        )
        persist_agent_message(
            db,
            workflow_run_id=workflow_run_id,
            incident_id=incident.id,
            sender_agent="Supply Chain Intelligence Agent",
            recipient_agent="Resource Optimisation Agent",
            message_type="inventory_snapshot",
            summary=res.output["sourcing_explanation"][:220],
            payload={"shortages": res.output["supply_shortages"]},
            is_simulated=is_sim,
        )
        db.commit()
        await ws_manager.broadcast("agent_step", {"workflow_run_id": workflow_run_id, "agent": res.agent_name, "status": "completed"})
        return {"supply_out": res.output}

    async def node_route_intel(state: OrchestrationState) -> OrchestrationState:
        res = await _run_with_retry(
            lambda: run_route_intelligence_agent(
                db,
                incident.id,
                incident.location_name,
                incident.latitude,
                incident.longitude,
                incident.reported_road_disruptions or [],
                incident.is_simulated,
                force_simulated_routing=state["force_simulated_routing"],
            ),
            retries,
            timeout_s,
        )
        persist_agent_run(
            db,
            workflow_run_id=workflow_run_id,
            incident_id=incident.id,
            agent_name=res.agent_name,
            current_task="Evaluating candidate corridors and reported road restrictions",
            input_payload={"destination": incident.location_name, "disruptions": len(incident.reported_road_disruptions or [])},
            result=res,
            is_simulated=is_sim,
        )
        persist_agent_message(
            db,
            workflow_run_id=workflow_run_id,
            incident_id=incident.id,
            sender_agent="Route Intelligence Agent",
            recipient_agent="Resource Optimisation Agent",
            message_type="route_comparison",
            summary=res.output["recommendation"],
            payload={"restrictions_flagged": res.output["restrictions_flagged_count"]},
            is_simulated=is_sim,
        )
        db.commit()
        await ws_manager.broadcast("agent_step", {"workflow_run_id": workflow_run_id, "agent": res.agent_name, "status": "completed"})
        return {"route_out": res.output}

    async def node_optimisation(state: OrchestrationState) -> OrchestrationState:
        res = await _run_with_retry(
            lambda: run_resource_optimisation_agent(db, incident.id, incident.is_simulated),
            retries,
            timeout_s,
        )
        persist_agent_run(
            db,
            workflow_run_id=workflow_run_id,
            incident_id=incident.id,
            agent_name=res.agent_name,
            current_task="Solving deterministic OR-Tools supply & vehicle allocation MILP",
            input_payload={"incident_id": incident.id},
            result=res,
            is_simulated=is_sim,
        )
        persist_agent_message(
            db,
            workflow_run_id=workflow_run_id,
            incident_id=incident.id,
            sender_agent="Resource Optimisation Agent",
            recipient_agent="Emergency Coordination Agent",
            message_type="optimised_allocation_plan",
            summary=res.output["allocation_explanation"],
            payload=res.output.get("summary", {}),
            is_simulated=is_sim,
        )
        db.commit()
        await ws_manager.broadcast("agent_step", {"workflow_run_id": workflow_run_id, "agent": res.agent_name, "status": "completed"})
        return {"optim_out": res.output}

    async def node_coordination(state: OrchestrationState) -> OrchestrationState:
        res = await _run_with_retry(
            lambda: run_emergency_coordination_agent(
                db,
                workflow_run_id=workflow_run_id,
                incident=incident,
                intel_out=state["intel_out"],
                weather_out=state["weather_out"],
                supply_out=state["supply_out"],
                route_out=state["route_out"],
                optim_out=state["optim_out"],
                is_simulated=incident.is_simulated,
            ),
            retries,
            timeout_s,
        )
        persist_agent_run(
            db,
            workflow_run_id=workflow_run_id,
            incident_id=incident.id,
            agent_name=res.agent_name,
            current_task="Synthesising 5-agent outputs and issuing approval-gated relief plan",
            input_payload={"workflow_run_id": workflow_run_id},
            result=res,
            is_simulated=is_sim,
        )
        persist_agent_message(
            db,
            workflow_run_id=workflow_run_id,
            incident_id=incident.id,
            sender_agent="Emergency Coordination Agent",
            recipient_agent="Human Emergency Coordinator",
            message_type="approval_gate_proposal",
            summary=res.output["proposed_emergency_operation"][:240],
            payload={"required_approvals": len(res.output["required_approvals"])},
            is_simulated=is_sim,
        )
        record_audit_log(
            db,
            actor_user=actor_user,
            actor_role=actor_user.role.name if actor_user and actor_user.role else "system",
            action="orchestration_completed",
            entity_type="emergency_incident",
            entity_id=incident.id,
            details={"workflow_run_id": workflow_run_id, "proposed_orders": len(res.output["proposed_delivery_schedule"])},
            is_simulated=incident.is_simulated,
        )
        db.commit()
        await ws_manager.broadcast(
            "orchestration_complete",
            {"workflow_run_id": workflow_run_id, "incident_id": incident.id, "proposed_orders": len(res.output["proposed_delivery_schedule"])},
        )
        return {"coord_out": res.output}

    # Build LangGraph StateGraph
    graph_builder = StateGraph(OrchestrationState)
    graph_builder.add_node("emergency_intelligence", node_emergency_intel)
    graph_builder.add_node("weather_monitoring", node_weather)
    graph_builder.add_node("supply_chain_intelligence", node_supply_chain)
    graph_builder.add_node("route_intelligence", node_route_intel)
    graph_builder.add_node("resource_optimisation", node_optimisation)
    graph_builder.add_node("emergency_coordination", node_coordination)

    graph_builder.add_edge(START, "emergency_intelligence")
    graph_builder.add_edge("emergency_intelligence", "weather_monitoring")
    graph_builder.add_edge("weather_monitoring", "supply_chain_intelligence")
    graph_builder.add_edge("supply_chain_intelligence", "route_intelligence")
    graph_builder.add_edge("route_intelligence", "resource_optimisation")
    graph_builder.add_edge("resource_optimisation", "emergency_coordination")
    graph_builder.add_edge("emergency_coordination", END)

    compiled_graph = graph_builder.compile()

    initial_state: OrchestrationState = {
        "workflow_run_id": workflow_run_id,
        "incident_id": incident.id,
        "is_simulated": is_sim,
        "force_simulated_weather": is_sim,
        "force_simulated_routing": is_sim,
        "incident_data": incident_dict,
        "affected_locations": affected_list,
        "errors": [],
    }
    final_state = await compiled_graph.ainvoke(initial_state)

    return {
        "workflow_run_id": workflow_run_id,
        "incident_id": incident.id,
        "status": "awaiting_human_approval",
        "agents": {
            "emergency_intelligence": final_state.get("intel_out"),
            "weather_monitoring": final_state.get("weather_out"),
            "supply_chain_intelligence": final_state.get("supply_out"),
            "route_intelligence": final_state.get("route_out"),
            "resource_optimisation": final_state.get("optim_out"),
            "emergency_coordination": final_state.get("coord_out"),
        },
    }

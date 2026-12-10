import asyncio
import logging
import uuid
from typing import Any, Callable, Coroutine, Dict, List, TypedDict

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
logger = logging.getLogger(__name__)


class OrchestrationState(TypedDict, total=False):
    """Shared typed state passed across the 6-agent LangGraph execution graph."""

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


async def _run_with_retry(
    coro_fn: Callable[[], Coroutine[Any, Any, Any]],
    retries: int,
    timeout_s: int,
) -> Any:
    """Execute an async agent step with bounded timeout and exponential-like brief retry."""
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            return await asyncio.wait_for(coro_fn(), timeout=timeout_s)
        except Exception as exc:
            last_err = exc
            logger.warning("Agent step attempt %d/%d failed: %s", attempt + 1, retries + 1, type(exc).__name__)
            if attempt < retries:
                await asyncio.sleep(0.25)
    assert last_err is not None
    raise last_err


class CrisisSwarmOrchestrator:
    """Coordinates the 6 specialised CRISYNQ agents inside a LangGraph StateGraph."""

    def __init__(
        self,
        db: Session,
        incident: EmergencyIncident,
        workflow_run_id: str,
        actor_user: User | None,
        is_simulated: bool,
    ) -> None:
        self.db = db
        self.incident = incident
        self.workflow_run_id = workflow_run_id
        self.actor_user = actor_user
        self.is_simulated = is_simulated
        self.timeout_s = settings.AGENT_TIMEOUT_SECONDS
        self.retries = settings.AGENT_MAX_RETRIES

    async def _record_step(
        self,
        *,
        task_label: str,
        input_payload: Dict[str, Any],
        result: Any,
        recipient: str,
        message_type: str,
        summary: str,
        msg_payload: Dict[str, Any],
    ) -> None:
        persist_agent_run(
            self.db,
            workflow_run_id=self.workflow_run_id,
            incident_id=self.incident.id,
            agent_name=result.agent_name,
            current_task=task_label,
            input_payload=input_payload,
            result=result,
            is_simulated=self.is_simulated,
        )
        persist_agent_message(
            self.db,
            workflow_run_id=self.workflow_run_id,
            incident_id=self.incident.id,
            sender_agent=result.agent_name,
            recipient_agent=recipient,
            message_type=message_type,
            summary=summary,
            payload=msg_payload,
            is_simulated=self.is_simulated,
        )
        self.db.commit()
        await ws_manager.broadcast(
            "agent_step",
            {"workflow_run_id": self.workflow_run_id, "agent": result.agent_name, "status": "completed"},
        )

    async def node_emergency_intel(self, state: OrchestrationState) -> OrchestrationState:
        res = await _run_with_retry(
            lambda: run_emergency_intelligence_agent(state["incident_data"], state["affected_locations"]),
            self.retries,
            self.timeout_s,
        )
        await self._record_step(
            task_label="Analysing disaster report, severity criteria, and baseline resource needs",
            input_payload={"incident_title": self.incident.title, "affected_zones": len(state["affected_locations"])},
            result=res,
            recipient="Weather & Supply & Route Agents",
            message_type="intelligence_assessment",
            summary=f"Classified as {res.output['incident_classification']} ({len(state['affected_locations'])} zone(s)).",
            msg_payload={
                "preliminary_severity": res.output["preliminary_severity"],
                "recommended_resources": res.output["recommended_resources"],
            },
        )
        return {"intel_out": res.output}

    async def node_weather(self, state: OrchestrationState) -> OrchestrationState:
        res = await _run_with_retry(
            lambda: run_weather_monitoring_agent(
                state["incident_data"],
                state["affected_locations"],
                force_simulated=state["force_simulated_weather"],
            ),
            self.retries,
            self.timeout_s,
        )
        obs_list = res.output.get("weather_observations", [])
        if obs_list:
            top = obs_list[0]
            self.db.add(
                WeatherObservation(
                    incident_id=self.incident.id,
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
                    self.db,
                    category="weather_warning",
                    severity="critical" if top["risk_level"] == "severe" else "warning",
                    title=f"Weather Risk ({top['risk_level'].upper()}): {top['location_name']}",
                    message=res.output.get("operational_advisory", "Elevated weather hazard detected."),
                    target_role="emergency_coordinator",
                    related_entity_type="incident",
                    related_entity_id=self.incident.id,
                    is_simulated=self.is_simulated,
                )
        await self._record_step(
            task_label="Retrieving meteorological data and evaluating operational weather risk",
            input_payload={"location": self.incident.location_name, "force_simulated": state["force_simulated_weather"]},
            result=res,
            recipient="Emergency Coordination Agent",
            message_type="weather_risk_report",
            summary=f"Weather risk {res.output['risk_classification'].upper()} via {res.output['data_source']}.",
            msg_payload={"risk_classification": res.output["risk_classification"], "is_simulated": res.output["is_simulated"]},
        )
        return {"weather_out": res.output}

    async def node_supply_chain(self, _state: OrchestrationState) -> OrchestrationState:
        res = await _run_with_retry(
            lambda: run_supply_chain_intelligence_agent(
                self.db,
                self.incident.id,
                self.incident.latitude,
                self.incident.longitude,
                self.incident.is_simulated,
            ),
            self.retries,
            self.timeout_s,
        )
        if res.output.get("supply_shortages"):
            create_notification(
                self.db,
                category="inventory_shortage",
                severity="warning",
                title=f"Supply Shortages Detected ({len(res.output['supply_shortages'])})",
                message=res.output.get("sourcing_explanation", "Regional stock below requested quantities."),
                target_role="warehouse_manager",
                related_entity_type="incident",
                related_entity_id=self.incident.id,
                is_simulated=self.is_simulated,
            )
        await self._record_step(
            task_label="Auditing warehouse stock, deficits, and backup regional suppliers",
            input_payload={"incident_id": self.incident.id},
            result=res,
            recipient="Resource Optimisation Agent",
            message_type="inventory_snapshot",
            summary=res.output["sourcing_explanation"][:220],
            msg_payload={"shortages": res.output["supply_shortages"]},
        )
        return {"supply_out": res.output}

    async def node_route_intel(self, state: OrchestrationState) -> OrchestrationState:
        res = await _run_with_retry(
            lambda: run_route_intelligence_agent(
                self.db,
                self.incident.id,
                self.incident.location_name,
                self.incident.latitude,
                self.incident.longitude,
                self.incident.reported_road_disruptions or [],
                self.incident.is_simulated,
                force_simulated_routing=state["force_simulated_routing"],
            ),
            self.retries,
            self.timeout_s,
        )
        await self._record_step(
            task_label="Evaluating candidate corridors and reported road restrictions",
            input_payload={
                "destination": self.incident.location_name,
                "disruptions": len(self.incident.reported_road_disruptions or []),
            },
            result=res,
            recipient="Resource Optimisation Agent",
            message_type="route_comparison",
            summary=res.output["recommendation"],
            msg_payload={"restrictions_flagged": res.output["restrictions_flagged_count"]},
        )
        return {"route_out": res.output}

    async def node_optimisation(self, _state: OrchestrationState) -> OrchestrationState:
        res = await _run_with_retry(
            lambda: run_resource_optimisation_agent(self.db, self.incident.id, self.incident.is_simulated),
            self.retries,
            self.timeout_s,
        )
        await self._record_step(
            task_label="Solving deterministic OR-Tools supply & vehicle allocation MILP",
            input_payload={"incident_id": self.incident.id},
            result=res,
            recipient="Emergency Coordination Agent",
            message_type="optimised_allocation_plan",
            summary=res.output["allocation_explanation"],
            msg_payload=res.output.get("summary", {}),
        )
        return {"optim_out": res.output}

    async def node_coordination(self, state: OrchestrationState) -> OrchestrationState:
        res = await _run_with_retry(
            lambda: run_emergency_coordination_agent(
                self.db,
                workflow_run_id=self.workflow_run_id,
                incident=self.incident,
                intel_out=state["intel_out"],
                weather_out=state["weather_out"],
                supply_out=state["supply_out"],
                route_out=state["route_out"],
                optim_out=state["optim_out"],
                is_simulated=self.incident.is_simulated,
            ),
            self.retries,
            self.timeout_s,
        )
        record_audit_log(
            self.db,
            actor_user=self.actor_user,
            actor_role=self.actor_user.role.name if self.actor_user and self.actor_user.role else "system",
            action="orchestration_completed",
            entity_type="emergency_incident",
            entity_id=self.incident.id,
            details={
                "workflow_run_id": self.workflow_run_id,
                "proposed_orders": len(res.output["proposed_delivery_schedule"]),
            },
            is_simulated=self.incident.is_simulated,
        )
        await self._record_step(
            task_label="Synthesising 5-agent outputs and issuing approval-gated relief plan",
            input_payload={"workflow_run_id": self.workflow_run_id},
            result=res,
            recipient="Human Emergency Coordinator",
            message_type="approval_gate_proposal",
            summary=res.output["proposed_emergency_operation"][:240],
            msg_payload={"required_approvals": len(res.output["required_approvals"])},
        )
        await ws_manager.broadcast(
            "orchestration_complete",
            {
                "workflow_run_id": self.workflow_run_id,
                "incident_id": self.incident.id,
                "proposed_orders": len(res.output["proposed_delivery_schedule"]),
            },
        )
        return {"coord_out": res.output}

    def build_graph(self):
        """Construct and compile the deterministic 6-agent LangGraph StateGraph."""
        builder = StateGraph(OrchestrationState)
        builder.add_node("emergency_intelligence", self.node_emergency_intel)
        builder.add_node("weather_monitoring", self.node_weather)
        builder.add_node("supply_chain_intelligence", self.node_supply_chain)
        builder.add_node("route_intelligence", self.node_route_intel)
        builder.add_node("resource_optimisation", self.node_optimisation)
        builder.add_node("emergency_coordination", self.node_coordination)

        builder.add_edge(START, "emergency_intelligence")
        builder.add_edge("emergency_intelligence", "weather_monitoring")
        builder.add_edge("weather_monitoring", "supply_chain_intelligence")
        builder.add_edge("supply_chain_intelligence", "route_intelligence")
        builder.add_edge("route_intelligence", "resource_optimisation")
        builder.add_edge("resource_optimisation", "emergency_coordination")
        builder.add_edge("emergency_coordination", END)
        return builder.compile()


async def execute_emergency_orchestration(
    db: Session,
    incident_id: str,
    actor_user: User | None = None,
    force_simulated_external: bool = False,
) -> Dict[str, Any]:
    """Run the 6-agent LangGraph emergency response workflow for an incident."""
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

    runner = CrisisSwarmOrchestrator(
        db=db,
        incident=incident,
        workflow_run_id=workflow_run_id,
        actor_user=actor_user,
        is_simulated=is_sim,
    )
    compiled_graph = runner.build_graph()
    final_state = await compiled_graph.ainvoke(
        {
            "workflow_run_id": workflow_run_id,
            "incident_id": incident.id,
            "is_simulated": is_sim,
            "force_simulated_weather": is_sim,
            "force_simulated_routing": is_sim,
            "incident_data": incident_dict,
            "affected_locations": affected_list,
        }
    )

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

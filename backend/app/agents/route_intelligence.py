import uuid
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.agents.agent_base import BaseAgentResult, Timer
from app.integrations.routing_client import compute_candidate_routes
from app.models.db_models import RouteOption, Warehouse


async def run_route_intelligence_agent(
    db: Session,
    incident_id: str,
    dest_name: str,
    dest_lat: float,
    dest_lng: float,
    road_disruptions: List[Dict[str, Any]],
    is_simulated: bool,
    force_simulated_routing: bool = False,
) -> BaseAgentResult:
    """
    Agent 4: Route Intelligence Agent.
    Computes and compares candidate routes from operational warehouses to the incident zone,
    flags reported road closures/restrictions, and records explicit safety uncertainty.
    Never claims a route is verified safe without authoritative field confirmation.
    """
    with Timer() as timer:
        warehouses = (
            db.query(Warehouse)
            .filter(Warehouse.is_simulated == is_simulated, Warehouse.status == "operational")
            .all()
        )

        # Clear stale route options for this incident before storing fresh candidates
        db.query(RouteOption).filter(RouteOption.incident_id == incident_id).delete(synchronize_session=False)

        all_candidates: List[Dict[str, Any]] = []
        for wh in warehouses[:3]:
            routes = await compute_candidate_routes(
                origin_name=wh.name,
                orig_lat=wh.latitude,
                orig_lng=wh.longitude,
                dest_name=dest_name,
                dest_lat=dest_lat,
                dest_lng=dest_lng,
                road_disruptions=road_disruptions,
                force_simulated=force_simulated_routing,
            )
            for rt in routes:
                row_id = str(uuid.uuid4())
                db_route = RouteOption(
                    id=row_id,
                    incident_id=incident_id,
                    origin_warehouse_id=wh.id,
                    destination_name=dest_name,
                    route_label=rt["route_label"],
                    distance_km=rt["distance_km"],
                    estimated_duration_min=rt["estimated_duration_min"],
                    geometry_geojson=rt["geometry_geojson"],
                    reported_restrictions=rt["reported_restrictions"],
                    safety_status=rt["safety_status"],
                    uncertainty_notes=rt["uncertainty_notes"],
                    data_source=rt["data_source"],
                    is_recommended=rt["is_recommended"],
                    is_simulated=is_simulated or rt["is_simulated"],
                )
                db.add(db_route)
                all_candidates.append(
                    {
                        "route_option_id": row_id,
                        "origin_warehouse_id": wh.id,
                        "origin_warehouse_name": wh.name,
                        **rt,
                    }
                )

        db.flush()

        recommended = [r for r in all_candidates if r.get("is_recommended")]
        best_route = min(recommended or all_candidates, key=lambda r: r["estimated_duration_min"]) if all_candidates else None
        restrictions_found = sum(len(r.get("reported_restrictions", [])) for r in all_candidates)
        is_demo_routing = any(r.get("is_simulated") for r in all_candidates)

        evidence = [
            f"Evaluated {len(all_candidates)} candidate corridors across {len(warehouses[:3])} warehouse(s)",
            f"Reported road disruptions factored in: {len(road_disruptions)}",
            "Safety policy enforced: all routes remain UNVERIFIED or RESTRICTED until field reconnaissance confirms clearance",
        ]
        if best_route:
            evidence.append(
                f"Fastest candidate without reported chokepoints: {best_route['route_label']} "
                f"({best_route['distance_km']} km, ~{best_route['estimated_duration_min']} min)"
            )

        output = {
            "candidate_routes": all_candidates,
            "best_candidate": best_route,
            "reported_restrictions": road_disruptions,
            "restrictions_flagged_count": restrictions_found,
            "data_freshness": best_route["data_freshness"] if best_route else None,
            "route_uncertainty": (
                "Routing estimates cannot verify flood depth, bridge structural integrity, or downed power lines. "
                "Human coordinator approval and field scout confirmation are mandatory before dispatch."
            ),
            "recommendation": (
                f"Prefer '{best_route['route_label']}' (~{best_route['estimated_duration_min']} min) pending field verification."
                if best_route
                else "No candidate corridors available."
            ),
        }

    return BaseAgentResult(
        agent_name="Route Intelligence Agent",
        output=output,
        evidence=evidence,
        confidence=0.78 if road_disruptions else 0.85,
        execution_mode="sim_geometric_routing" if is_demo_routing else "osrm_live_routing",
        execution_time_ms=timer.elapsed_ms,
        connected_agents=["Resource Optimisation Agent", "Emergency Coordination Agent"],
    )

from typing import Any, Dict, List

from app.agents.agent_base import BaseAgentResult, Timer
from app.integrations.gemini_client import invoke_gemini_json
from app.integrations.weather_client import fetch_weather_observation


async def run_weather_monitoring_agent(
    incident_data: Dict[str, Any],
    affected_locations: List[Dict[str, Any]],
    force_simulated: bool = False,
) -> BaseAgentResult:
    """
    Agent 2: Weather Monitoring Agent.
    Retrieves weather observations (live Open-Meteo/OpenWeatherMap or labelled simulation adapter),
    evaluates rainfall & wind operational risks, and flags conditions affecting logistics.
    """
    with Timer() as timer:
        target_locs = affected_locations[:3] if affected_locations else [
            {
                "name": incident_data.get("location_name"),
                "latitude": incident_data.get("latitude"),
                "longitude": incident_data.get("longitude"),
            }
        ]

        observations: List[Dict[str, Any]] = []
        for loc in target_locs:
            obs = await fetch_weather_observation(
                location_name=str(loc.get("name") or "Incident Zone"),
                latitude=float(loc.get("latitude") or incident_data.get("latitude")),
                longitude=float(loc.get("longitude") or incident_data.get("longitude")),
                force_simulated=force_simulated,
            )
            observations.append(obs)

        risk_order = {"low": 1, "moderate": 2, "high": 3, "severe": 4}
        worst_obs = max(observations, key=lambda o: risk_order.get(o.get("risk_level", "low"), 1))
        overall_risk = worst_obs["risk_level"]

        operational_risks: List[str] = []
        if worst_obs["rainfall_mm"] >= 25:
            operational_risks.append(
                f"Active rainfall ({worst_obs['rainfall_mm']} mm) elevates flash-flood and low-road submersion risk."
            )
        if worst_obs["wind_speed_kmh"] >= 45:
            operational_risks.append(
                f"Elevated wind speed ({worst_obs['wind_speed_kmh']} km/h) may slow high-profile relief trucks."
            )
        if not operational_risks:
            operational_risks.append("Weather conditions currently within standard convoy operating thresholds.")

        gemini_out, exec_mode = await invoke_gemini_json(
            system_instruction=(
                "You are CRISYNQ Weather Monitoring Agent. Evaluate meteorological observations and return JSON with: "
                "operational_advisory (string) and convoy_precautions (list of strings)."
            ),
            prompt_payload={"observations": observations, "disaster_type": incident_data.get("disaster_type")},
        )
        advisory = operational_risks[0]
        if gemini_out and isinstance(gemini_out.get("operational_advisory"), str):
            advisory = gemini_out["operational_advisory"]

        is_sim = any(o.get("is_simulated") for o in observations)
        evidence = [
            f"Queried {len(observations)} meteorological point(s) via {worst_obs['data_source']}",
            f"Peak observed rainfall: {worst_obs['rainfall_mm']} mm | Wind: {worst_obs['wind_speed_kmh']} km/h | Temp: {worst_obs['temperature_c']} °C",
            f"Overall weather risk classification: {overall_risk.upper()}",
        ]

        output = {
            "weather_observations": observations,
            "risk_classification": overall_risk,
            "operational_advisory": advisory,
            "operational_weather_risks": operational_risks,
            "affected_areas": [o["location_name"] for o in observations],
            "data_source": worst_obs["data_source"],
            "data_timestamp": worst_obs["observed_at"],
            "is_simulated": is_sim,
        }

    return BaseAgentResult(
        agent_name="Weather Monitoring Agent",
        output=output,
        evidence=evidence,
        confidence=0.82 if is_sim else 0.91,
        execution_mode=f"{exec_mode}+{'sim_weather' if is_sim else 'live_weather'}",
        execution_time_ms=timer.elapsed_ms,
        connected_agents=["Resource Optimisation Agent", "Emergency Coordination Agent"],
    )

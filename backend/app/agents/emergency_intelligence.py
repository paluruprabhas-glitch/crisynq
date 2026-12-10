from typing import Any, Dict, List

from app.agents.agent_base import BaseAgentResult, Timer
from app.integrations.gemini_client import invoke_gemini_json

SEVERITY_CRITERIA = {
    "critical": "Population >= 5,000 OR severe infrastructure collapse/multi-zone isolation.",
    "high": "Population >= 1,000 OR significant road/utility disruption requiring coordinated relief.",
    "moderate": "Population >= 200 OR localized damage manageable by regional depot.",
    "low": "Limited localized impact (<200 affected) without major route loss.",
}


async def run_emergency_intelligence_agent(incident_data: Dict[str, Any], affected_locations: List[Dict[str, Any]]) -> BaseAgentResult:
    """
    Agent 1: Emergency Intelligence Agent.
    Analyses incident report, evaluates severity using documented criteria, extracts risks,
    estimates baseline resource needs, and flags missing operational fields.
    """
    with Timer() as timer:
        pop = int(incident_data.get("affected_population") or 0)
        reported_sev = str(incident_data.get("severity") or "high").lower()
        disaster_type = str(incident_data.get("disaster_type") or "flood").lower()
        infra = str(incident_data.get("infrastructure_damage") or "").strip()
        roads = incident_data.get("reported_road_disruptions") or []

        # Documented deterministic severity rubric
        if pop >= 5000 or reported_sev == "critical" or len(roads) >= 2:
            prelim_sev = "critical"
        elif pop >= 1000 or reported_sev == "high" or bool(infra):
            prelim_sev = "high"
        elif pop >= 200 or reported_sev == "moderate":
            prelim_sev = "moderate"
        else:
            prelim_sev = "low"

        # Evidence-based resource estimates (per-person baseline for 72h relief window)
        eff_pop = max(pop, sum(int(loc.get("affected_population") or 0) for loc in affected_locations), 250)
        est_resources = {
            "drinking_water_litres": eff_pop * 3,
            "food_packets": eff_pop * 2,
            "medical_kits": max(20, int(eff_pop * 0.08)),
            "blankets": max(50, int(eff_pop * 0.5)),
            "hygiene_kits": max(40, int(eff_pop * 0.3)),
        }

        risks: List[str] = []
        if disaster_type == "flood":
            risks.extend([
                "Waterborne contamination risk requiring immediate potable water distribution",
                "Submerged arterial roads and bridge approach instability",
                "Power substation outages affecting cold-chain medical kits",
            ])
        elif disaster_type == "earthquake":
            risks.extend(["Structural collapse & aftershock hazard", "Trauma medical surge demand"])
        elif disaster_type == "cyclone":
            risks.extend(["High wind debris blocking corridors", "Coastal storm surge flooding"])
        else:
            risks.append(f"Operational supply continuity risk from {disaster_type}")

        if roads:
            risks.append(f"{len(roads)} reported road disruption(s) may delay heavy convoy transit")

        missing_info: List[str] = []
        if not infra:
            missing_info.append("Verified structural status of local hospitals, bridges, and power substations")
        if not affected_locations:
            missing_info.append("Granular sub-zone GPS coordinates for relief camps")
        if pop == 0:
            missing_info.append("Confirmed headcount of displaced population at shelter hubs")

        evidence = [
            f"Reported disaster type: {disaster_type} at {incident_data.get('location_name')}",
            f"Affected population estimate: {eff_pop:,} across {max(1, len(affected_locations))} zone(s)",
            f"Documented criteria matched ({prelim_sev}): {SEVERITY_CRITERIA[prelim_sev]}",
        ]
        if roads:
            evidence.append(f"Road disruptions cited in incident report: {len(roads)}")

        gemini_out, exec_mode = await invoke_gemini_json(
            system_instruction=(
                "You are CRISYNQ Emergency Intelligence Agent. Analyse the emergency report and return JSON with keys: "
                "incident_classification (string), additional_risks (list of strings), "
                "missing_information (list of strings), confidence_adjustment (float between -0.15 and 0.1)."
            ),
            prompt_payload={"incident": incident_data, "affected_locations": affected_locations},
        )

        classification = f"{disaster_type.replace('_', ' ').title()} Emergency — {prelim_sev.upper()} Priority"
        confidence = 0.86 if not missing_info else 0.76
        if gemini_out:
            classification = str(gemini_out.get("incident_classification") or classification)[:180]
            extra_risks = gemini_out.get("additional_risks")
            if isinstance(extra_risks, list):
                for r in extra_risks[:3]:
                    if isinstance(r, str) and r not in risks:
                        risks.append(r)
            extra_missing = gemini_out.get("missing_information")
            if isinstance(extra_missing, list):
                for m in extra_missing[:3]:
                    if isinstance(m, str) and m not in missing_info:
                        missing_info.append(m)

        output = {
            "incident_classification": classification,
            "disaster_type": disaster_type,
            "preliminary_severity": prelim_sev,
            "severity_criteria": SEVERITY_CRITERIA[prelim_sev],
            "affected_locations": affected_locations or [
                {
                    "name": incident_data.get("location_name"),
                    "latitude": incident_data.get("latitude"),
                    "longitude": incident_data.get("longitude"),
                    "affected_population": eff_pop,
                    "severity": prelim_sev,
                }
            ],
            "identified_risks": risks,
            "recommended_resources": est_resources,
            "missing_information": missing_info,
            "confidence": confidence,
            "uncertainty_notes": (
                "Field headcount and secondary bridge integrity remain unverified until responder reconnaissance."
                if missing_info
                else "Core incident telemetry present; subject to real-time weather/route updates."
            ),
        }

    return BaseAgentResult(
        agent_name="Emergency Intelligence Agent",
        output=output,
        evidence=evidence,
        confidence=confidence,
        execution_mode=exec_mode,
        execution_time_ms=timer.elapsed_ms,
        connected_agents=[
            "Weather Monitoring Agent",
            "Supply Chain Intelligence Agent",
            "Route Intelligence Agent",
            "Emergency Coordination Agent",
        ],
    )

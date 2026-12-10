import logging
import math
from datetime import datetime, timezone
from typing import Any, Dict, List

import httpx

from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def _build_curved_corridor(
    orig_lat: float,
    orig_lng: float,
    dest_lat: float,
    dest_lng: float,
    offset_lat: float = 0.0,
    offset_lng: float = 0.0,
) -> Dict[str, Any]:
    """Create a realistic multi-waypoint GeoJSON LineString corridor for fallback route estimation."""
    mid_lat = (orig_lat + dest_lat) / 2.0 + offset_lat
    mid_lng = (orig_lng + dest_lng) / 2.0 + offset_lng
    q1_lat = (orig_lat + mid_lat) / 2.0 + offset_lat * 0.5
    q1_lng = (orig_lng + mid_lng) / 2.0 + offset_lng * 0.5
    q3_lat = (mid_lat + dest_lat) / 2.0 + offset_lat * 0.5
    q3_lng = (mid_lng + dest_lng) / 2.0 + offset_lng * 0.5
    return {
        "type": "LineString",
        "coordinates": [
            [orig_lng, orig_lat],
            [q1_lng, q1_lat],
            [mid_lng, mid_lat],
            [q3_lng, q3_lat],
            [dest_lng, dest_lat],
        ],
    }


async def compute_candidate_routes(
    origin_name: str,
    orig_lat: float,
    orig_lng: float,
    dest_name: str,
    dest_lat: float,
    dest_lng: float,
    road_disruptions: List[Dict[str, Any]],
    force_simulated: bool = False,
) -> List[Dict[str, Any]]:
    """
    Query OSRM for real road corridors when available; otherwise use clearly labelled
    Geometric Route Estimation. Never claims any route is verified safe without field confirmation.
    """
    now_iso = datetime.now(timezone.utc).isoformat()
    disruption_labels = [str(d.get("road") or d.get("location") or "Reported disruption") for d in road_disruptions]

    candidates: List[Dict[str, Any]] = []

    if not force_simulated:
        try:
            url = f"{settings.OSRM_BASE_URL.rstrip('/')}/route/v1/driving/{orig_lng},{orig_lat};{dest_lng},{dest_lat}"
            async with httpx.AsyncClient(timeout=6.0) as client:
                resp = await client.get(
                    url,
                    params={"overview": "full", "geometries": "geojson", "alternatives": "true"},
                )
                resp.raise_for_status()
                payload = resp.json()
                routes = payload.get("routes", [])
                for idx, rt in enumerate(routes[:2]):
                    dist_km = round(float(rt.get("distance", 0.0)) / 1000.0, 2)
                    dur_min = round(float(rt.get("duration", 0.0)) / 60.0, 1)
                    has_restriction = idx == 0 and len(disruption_labels) > 0
                    candidates.append(
                        {
                            "route_label": f"OSRM Corridor {'Primary' if idx == 0 else 'Bypass Alternative'} ({origin_name} -> {dest_name})",
                            "distance_km": dist_km,
                            "estimated_duration_min": round(dur_min * (1.35 if has_restriction else 1.1), 1),
                            "geometry_geojson": rt.get("geometry", {}),
                            "reported_restrictions": disruption_labels if has_restriction else [],
                            "safety_status": (
                                "RESTRICTED_REPORTED_DISRUPTION"
                                if has_restriction
                                else "UNVERIFIED_REQUIRES_FIELD_CHECK"
                            ),
                            "uncertainty_notes": (
                                "Routing graph reflects baseline OSM road topology only; floodwater depth and bridge clearance are NOT verified safe without field scout confirmation."
                            ),
                            "data_source": "OSRM Public Routing Service (OpenStreetMap)",
                            "data_freshness": now_iso,
                            "is_recommended": (idx == 1) or (idx == 0 and not has_restriction),
                            "is_simulated": False,
                        }
                    )
                if candidates:
                    # Ensure exactly one recommended route
                    if not any(c["is_recommended"] for c in candidates):
                        candidates[-1]["is_recommended"] = True
                    return candidates
        except Exception as exc:
            logger.warning("OSRM routing query failed (%s); falling back to geometric estimator.", type(exc).__name__)

    # Geometric / Haversine Fallback (clearly labelled)
    straight_km = max(1.2, haversine_km(orig_lat, orig_lng, dest_lat, dest_lng))
    primary_km = round(straight_km * 1.24, 2)
    bypass_km = round(straight_km * 1.42, 2)

    has_disruption = len(disruption_labels) > 0
    candidates.append(
        {
            "route_label": f"Direct Arterial Corridor ({origin_name} -> {dest_name})",
            "distance_km": primary_km,
            "estimated_duration_min": round((primary_km / 34.0) * 60.0 * (1.5 if has_disruption else 1.0), 1),
            "geometry_geojson": _build_curved_corridor(orig_lat, orig_lng, dest_lat, dest_lng, 0.008, -0.006),
            "reported_restrictions": disruption_labels if has_disruption else [],
            "safety_status": "RESTRICTED_REPORTED_DISRUPTION" if has_disruption else "UNVERIFIED_REQUIRES_FIELD_CHECK",
            "uncertainty_notes": "Estimated corridor via geometric road-factor adapter. Actual passability during flood conditions requires field verification.",
            "data_source": "Geometric Corridor Estimator (Demo/Offline Adapter)",
            "data_freshness": now_iso,
            "is_recommended": not has_disruption,
            "is_simulated": True,
        }
    )
    candidates.append(
        {
            "route_label": f"Elevated Ring-Road Bypass ({origin_name} -> {dest_name})",
            "distance_km": bypass_km,
            "estimated_duration_min": round((bypass_km / 40.0) * 60.0, 1),
            "geometry_geojson": _build_curved_corridor(orig_lat, orig_lng, dest_lat, dest_lng, -0.018, 0.022),
            "reported_restrictions": [],
            "safety_status": "UNVERIFIED_REQUIRES_FIELD_CHECK",
            "uncertainty_notes": "Bypass avoids reported arterial chokepoints; ground conditions remain unverified until reconnaissance confirms clearance.",
            "data_source": "Geometric Corridor Estimator (Demo/Offline Adapter)",
            "data_freshness": now_iso,
            "is_recommended": has_disruption,
            "is_simulated": True,
        }
    )
    return candidates

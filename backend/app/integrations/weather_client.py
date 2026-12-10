import logging
from datetime import datetime, timezone
from typing import Any, Dict, List

import httpx

from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)

WMO_CODE_LABELS = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    51: "Light drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    80: "Rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    95: "Thunderstorm",
    96: "Thunderstorm with hail",
}


def _classify_weather_risk(rainfall_mm: float, wind_kmh: float) -> tuple[str, List[str]]:
    warnings: List[str] = []
    if rainfall_mm >= 50 or wind_kmh >= 75:
        risk = "severe"
        if rainfall_mm >= 50:
            warnings.append("Severe Flash Flood & Road Washout Warning (>=50mm rainfall)")
        if wind_kmh >= 75:
            warnings.append("Severe Gale Wind Warning (>=75 km/h)")
    elif rainfall_mm >= 25 or wind_kmh >= 50:
        risk = "high"
        if rainfall_mm >= 25:
            warnings.append("Heavy Rainfall & Low-lying Waterlogging Advisory")
        if wind_kmh >= 50:
            warnings.append("High Wind Advisory for High-Profile Relief Vehicles")
    elif rainfall_mm >= 8 or wind_kmh >= 30:
        risk = "moderate"
        warnings.append("Moderate Rain / Wet Road Caution")
    else:
        risk = "low"
    return risk, warnings


def _simulated_weather_fallback(location_name: str, latitude: float, longitude: float, reason: str) -> Dict[str, Any]:
    """Clearly labelled demonstration weather adapter when external API is unreachable or simulation is active."""
    # Deterministic variation based on coordinates
    rain = round(38.0 + abs(latitude * 1.7 + longitude * 0.3) % 45.0, 1)
    wind = round(28.0 + abs(latitude * 2.1) % 34.0, 1)
    temp = round(26.5 + (latitude % 4.0), 1)
    risk, warnings = _classify_weather_risk(rain, wind)
    return {
        "location_name": location_name,
        "latitude": latitude,
        "longitude": longitude,
        "temperature_c": temp,
        "rainfall_mm": rain,
        "wind_speed_kmh": wind,
        "condition": "Heavy Monsoon Rain (Demonstration Adapter)",
        "warnings": warnings,
        "forecast_summary": [
            {"horizon": "+3h", "rainfall_mm": round(rain * 0.72, 1), "wind_kmh": round(wind * 0.9, 1)},
            {"horizon": "+6h", "rainfall_mm": round(rain * 0.48, 1), "wind_kmh": round(wind * 0.78, 1)},
            {"horizon": "+12h", "rainfall_mm": round(rain * 0.25, 1), "wind_kmh": round(wind * 0.65, 1)},
        ],
        "risk_level": risk,
        "data_source": f"Simulated Demonstration Weather Adapter ({reason})",
        "is_simulated": True,
        "observed_at": datetime.now(timezone.utc).isoformat(),
    }


async def fetch_weather_observation(
    location_name: str,
    latitude: float,
    longitude: float,
    force_simulated: bool = False,
) -> Dict[str, Any]:
    """
    Fetch real weather telemetry from Open-Meteo (or OpenWeatherMap if configured).
    Falls back cleanly to a clearly labelled Demonstration Weather Adapter if offline/unavailable.
    """
    if force_simulated:
        return _simulated_weather_fallback(location_name, latitude, longitude, "Flood Simulation Scenario")

    # Try OpenWeatherMap first if user provided WEATHER_API_KEY
    if settings.WEATHER_API_KEY.strip():
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                resp = await client.get(
                    "https://api.openweathermap.org/data/2.5/weather",
                    params={
                        "lat": latitude,
                        "lon": longitude,
                        "appid": settings.WEATHER_API_KEY.strip(),
                        "units": "metric",
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                rain_1h = float(data.get("rain", {}).get("1h", 0.0))
                wind_kmh = round(float(data.get("wind", {}).get("speed", 0.0)) * 3.6, 1)
                temp_c = float(data.get("main", {}).get("temp", 25.0))
                condition = str(data.get("weather", [{}])[0].get("description", "Unknown")).title()
                risk, warnings = _classify_weather_risk(rain_1h, wind_kmh)
                return {
                    "location_name": location_name,
                    "latitude": latitude,
                    "longitude": longitude,
                    "temperature_c": round(temp_c, 1),
                    "rainfall_mm": round(rain_1h, 1),
                    "wind_speed_kmh": wind_kmh,
                    "condition": condition,
                    "warnings": warnings,
                    "forecast_summary": [],
                    "risk_level": risk,
                    "data_source": "OpenWeatherMap Live API",
                    "is_simulated": False,
                    "observed_at": datetime.now(timezone.utc).isoformat(),
                }
        except Exception as exc:
            logger.warning("OpenWeatherMap query failed (%s); falling back to Open-Meteo.", type(exc).__name__)

    # Try Open-Meteo (live free meteorological API)
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": latitude,
                    "longitude": longitude,
                    "current": "temperature_2m,precipitation,rain,wind_speed_10m,weather_code",
                    "hourly": "precipitation,wind_speed_10m",
                    "forecast_days": 1,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            cur = data.get("current", {})
            temp_c = float(cur.get("temperature_2m", 25.0))
            rainfall = float(cur.get("rain", cur.get("precipitation", 0.0)) or 0.0)
            wind_kmh = float(cur.get("wind_speed_10m", 10.0) or 0.0)
            wmo_code = int(cur.get("weather_code", 0) or 0)
            condition = WMO_CODE_LABELS.get(wmo_code, f"Meteorological Code {wmo_code}")

            hourly = data.get("hourly", {})
            h_rain = hourly.get("precipitation", [])
            h_wind = hourly.get("wind_speed_10m", [])
            forecast_summary = []
            for idx, label in [(3, "+3h"), (6, "+6h"), (12, "+12h")]:
                if idx < len(h_rain) and idx < len(h_wind):
                    forecast_summary.append(
                        {
                            "horizon": label,
                            "rainfall_mm": round(float(h_rain[idx] or 0.0), 1),
                            "wind_kmh": round(float(h_wind[idx] or 0.0), 1),
                        }
                    )

            risk, warnings = _classify_weather_risk(rainfall, wind_kmh)
            return {
                "location_name": location_name,
                "latitude": latitude,
                "longitude": longitude,
                "temperature_c": round(temp_c, 1),
                "rainfall_mm": round(rainfall, 1),
                "wind_speed_kmh": round(wind_kmh, 1),
                "condition": condition,
                "warnings": warnings,
                "forecast_summary": forecast_summary,
                "risk_level": risk,
                "data_source": "Open-Meteo Live Meteorological API",
                "is_simulated": False,
                "observed_at": datetime.now(timezone.utc).isoformat(),
            }
    except Exception as exc:
        logger.warning("Open-Meteo query failed (%s); using demonstration weather adapter.", type(exc).__name__)
        return _simulated_weather_fallback(location_name, latitude, longitude, "Live API Unreachable")

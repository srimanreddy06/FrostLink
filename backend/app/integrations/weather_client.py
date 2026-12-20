"""Open-Meteo Weather API integration with cold-wave risk calculation."""

from datetime import datetime, timezone
from typing import Any, Dict, Tuple
import httpx

from app.algorithms.warmth_os import classify_cold_wave_risk
from app.config.settings import get_settings

# Fallback cold-wave coordinates & realistic winter demo baselines for Area A, B, C
DEMO_AREA_WEATHER = {
    "AREA-A": {"area_name": "Area A – North Valley Camp", "lat": 34.0837, "lon": 74.7973, "temp": -5.4, "feels": -10.8, "wind": 24.0, "precip": 3.2, "min_24h": -8.5},
    "AREA-B": {"area_name": "Area B – East Ridge Shelter", "lat": 31.1048, "lon": 77.1734, "temp": 0.8, "feels": -3.1, "wind": 14.0, "precip": 0.4, "min_24h": -2.0},
    "AREA-C": {"area_name": "Area C – Central Logistics Hub", "lat": 30.3165, "lon": 78.0322, "temp": 5.2, "feels": 3.4, "wind": 9.5, "precip": 0.0, "min_24h": 2.1},
}


async def fetch_area_weather(area_code: str, area_name: str, latitude: float, longitude: float) -> Dict[str, Any]:
    """Fetch live weather from Open-Meteo or fallback cleanly only in DEMO_MODE."""
    settings = get_settings()
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": "temperature_2m,apparent_temperature,precipitation,wind_speed_10m",
        "hourly": "temperature_2m",
        "forecast_days": 2,
        "timezone": "UTC",
    }

    try:
        async with httpx.AsyncClient(timeout=settings.weather_request_timeout_seconds) as client:
            resp = await client.get(settings.open_meteo_base_url, params=params)
            resp.raise_for_status()
            data = resp.json()

        current = data.get("current", {})
        hourly_temps = data.get("hourly", {}).get("temperature_2m", [])[:24]
        temp_c = float(current.get("temperature_2m", 0.0))
        feels_c = float(current.get("apparent_temperature", temp_c))
        wind_kmh = float(current.get("wind_speed_10m", 10.0))
        precip_mm = float(current.get("precipitation", 0.0))
        min_forecast = float(min(hourly_temps)) if hourly_temps else temp_c
        source = "open-meteo-live"
    except Exception as exc:
        if not settings.demo_mode:
            raise RuntimeError(f"Open-Meteo weather fetch failed in production mode: {exc}") from exc
        baseline = DEMO_AREA_WEATHER.get(
            area_code,
            {"temp": -1.5, "feels": -5.0, "wind": 16.0, "precip": 1.0, "min_24h": -4.0},
        )
        temp_c = baseline["temp"]
        feels_c = baseline["feels"]
        wind_kmh = baseline["wind"]
        precip_mm = baseline["precip"]
        min_forecast = baseline["min_24h"]
        source = "demo-weather-fallback"

    risk_level, risk_score, advisory_note = classify_cold_wave_risk(temp_c, min_forecast, wind_kmh)

    return {
        "area_code": area_code,
        "area_name": area_name,
        "latitude": latitude,
        "longitude": longitude,
        "temperature_c": round(temp_c, 1),
        "feels_like_c": round(feels_c, 1),
        "wind_speed_kmh": round(wind_kmh, 1),
        "precipitation_mm": round(precip_mm, 1),
        "min_forecast_temp_c": round(min_forecast, 1),
        "cold_wave_risk": risk_level,
        "risk_score": risk_score,
        "is_official_warning": False,  # Always explicitly distinguished from official govt warnings
        "advisory_note": advisory_note,
        "source": source,
        "recorded_at": datetime.now(timezone.utc),
    }


def fetch_area_weather_sync(area_code: str, area_name: str, latitude: float, longitude: float) -> Tuple[float, float, float, str]:
    """Synchronous helper returning (temp_c, wind_kmh, min_forecast_temp_c, source)."""
    settings = get_settings()
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": "temperature_2m,wind_speed_10m",
        "hourly": "temperature_2m",
        "forecast_days": 1,
        "timezone": "UTC",
    }
    try:
        with httpx.Client(timeout=settings.weather_request_timeout_seconds) as client:
            resp = client.get(settings.open_meteo_base_url, params=params)
            resp.raise_for_status()
            data = resp.json()
        current = data.get("current", {})
        hourly_temps = data.get("hourly", {}).get("temperature_2m", [])[:24]
        temp_c = float(current.get("temperature_2m", 0.0))
        wind_kmh = float(current.get("wind_speed_10m", 10.0))
        min_forecast = float(min(hourly_temps)) if hourly_temps else temp_c
        return temp_c, wind_kmh, min_forecast, "open-meteo-live"
    except Exception as exc:
        if not settings.demo_mode:
            raise RuntimeError(f"Open-Meteo weather fetch failed: {exc}") from exc
        baseline = DEMO_AREA_WEATHER.get(area_code, {"temp": -1.5, "wind": 16.0, "min_24h": -4.0})
        return baseline["temp"], baseline["wind"], baseline["min_24h"], "demo-weather-fallback"

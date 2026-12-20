"""WarmthOS: Weather-aware need detection and explainable urgency scoring engine."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


WEIGHTS = {
    "weather_severity": 0.30,
    "resource_shortage": 0.30,
    "vulnerability": 0.25,
    "waiting_time": 0.10,
    "population_affected": 0.05,
}

VULNERABILITY_MAP = {
    "Critical": 1.0,
    "High": 0.78,
    "Moderate": 0.50,
    "Low": 0.25,
}

SHELTER_PENALTY_MAP = {
    "None": 0.25,
    "Limited": 0.12,
    "Adequate": 0.0,
}


def priority_from_score(score: float) -> str:
    """Map numeric 0-100 score to humanitarian priority tier."""
    if score >= 80:
        return "Critical"
    if score >= 60:
        return "High"
    if score >= 40:
        return "Moderate"
    return "Low"


def calculate_weather_severity(
    temperature_c: float,
    wind_speed_kmh: float = 15.0,
    min_forecast_temp_c: Optional[float] = None,
) -> float:
    """Normalize cold-wave weather severity to [0.0, 1.0].

    Sub-zero temperatures and strong wind chill push severity toward 1.0.
    """
    effective_temp = min(temperature_c, min_forecast_temp_c) if min_forecast_temp_c is not None else temperature_c
    # Wind chill penalty: strong wind above 15 km/h amplifies exposure risk
    wind_penalty = max(0.0, (wind_speed_kmh - 15.0) * 0.12)
    adjusted_temp = effective_temp - wind_penalty

    # 15C or warmer -> 0.05 baseline; -12C or colder -> 1.0
    if adjusted_temp >= 15.0:
        return 0.05
    if adjusted_temp <= -12.0:
        return 1.0
    normalized = (15.0 - adjusted_temp) / 27.0
    return round(min(1.0, max(0.05, normalized)), 4)


def calculate_urgency_score(
    *,
    temperature_c: float,
    wind_speed_kmh: float,
    min_forecast_temp_c: Optional[float],
    required_quantity: int,
    available_supplies: int,
    fulfilled_quantity: int,
    vulnerability_level: str,
    shelter_availability: str,
    submitted_at: datetime,
    people_affected: int,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Compute explainable WarmthOS urgency score (0-100) and breakdown.

    Weights:
    - Weather severity: 30%
    - Resource shortage: 30%
    - Vulnerability: 25%
    - Request waiting time: 10%
    - Population affected: 5%
    """
    current_time = now or datetime.now(timezone.utc)
    if submitted_at.tzinfo is None:
        submitted_at = submitted_at.replace(tzinfo=timezone.utc)

    # 1. Weather severity (30%)
    weather_norm = calculate_weather_severity(temperature_c, wind_speed_kmh, min_forecast_temp_c)

    # 2. Resource shortage (30%)
    covered = max(0, available_supplies + fulfilled_quantity)
    unmet = max(0, required_quantity - covered)
    shortage_ratio = unmet / max(1, required_quantity)
    shortage_norm = round(min(1.0, max(0.0, shortage_ratio)), 4)

    # 3. Vulnerability (25%) combining vulnerability tier and lack of shelter
    base_vuln = VULNERABILITY_MAP.get(vulnerability_level, 0.5)
    shelter_bonus = SHELTER_PENALTY_MAP.get(shelter_availability, 0.1)
    vuln_norm = round(min(1.0, base_vuln + shelter_bonus), 4)

    # 4. Waiting time (10%): saturates at 48 hours
    wait_hours = max(0.0, (current_time - submitted_at).total_seconds() / 3600.0)
    wait_norm = round(min(1.0, wait_hours / 48.0), 4)

    # 5. Population affected (5%): saturates at 500 people
    pop_norm = round(min(1.0, max(0.05, people_affected / 500.0)), 4)

    contributions = {
        "weather_severity": round(weather_norm * WEIGHTS["weather_severity"] * 100, 2),
        "resource_shortage": round(shortage_norm * WEIGHTS["resource_shortage"] * 100, 2),
        "vulnerability": round(vuln_norm * WEIGHTS["vulnerability"] * 100, 2),
        "waiting_time": round(wait_norm * WEIGHTS["waiting_time"] * 100, 2),
        "population_affected": round(pop_norm * WEIGHTS["population_affected"] * 100, 2),
    }

    total_score = round(min(100.0, max(0.0, sum(contributions.values()))), 1)
    priority_level = priority_from_score(total_score)

    reasons: List[str] = [
        f"Weather exposure: {temperature_c:.1f}°C (forecast min {min_forecast_temp_c if min_forecast_temp_c is not None else temperature_c:.1f}°C, wind {wind_speed_kmh:.0f} km/h) contributes {contributions['weather_severity']:.1f}/30 pts.",
        f"Supply gap: {unmet} of {required_quantity} units still unmet ({int(shortage_norm * 100)}% deficit) contributes {contributions['resource_shortage']:.1f}/30 pts.",
        f"Vulnerability & shelter: {vulnerability_level} vulnerability with '{shelter_availability}' shelter contributes {contributions['vulnerability']:.1f}/25 pts.",
        f"Waiting time: {wait_hours:.1f} hours elapsed contributes {contributions['waiting_time']:.1f}/10 pts.",
        f"Population scale: {people_affected} people affected contributes {contributions['population_affected']:.1f}/5 pts.",
    ]

    breakdown = {
        "normalized": {
            "weather_severity": weather_norm,
            "resource_shortage": shortage_norm,
            "vulnerability": vuln_norm,
            "waiting_time": wait_norm,
            "population_affected": pop_norm,
        },
        "weights": WEIGHTS,
        "weighted_points": contributions,
        "unmet_quantity": unmet,
        "wait_hours": round(wait_hours, 1),
    }

    return {
        "urgency_score": total_score,
        "priority_level": priority_level,
        "urgency_breakdown": breakdown,
        "urgency_reasons": reasons,
    }


def classify_cold_wave_risk(temperature_c: float, min_forecast_temp_c: float, wind_speed_kmh: float) -> tuple[str, float, str]:
    """Calculate FrostLink cold-wave risk indicator (distinct from official government warnings)."""
    severity = calculate_weather_severity(temperature_c, wind_speed_kmh, min_forecast_temp_c)
    risk_score = round(severity * 100, 1)
    if risk_score >= 78:
        level = "Severe"
        note = "FrostLink calculated indicator: Severe sub-zero exposure risk. Pre-position thermal blankets and winter kits."
    elif risk_score >= 58:
        level = "High"
        note = "FrostLink calculated indicator: High cold stress expected within 24h. Prioritize shelter insulation and warm clothing."
    elif risk_score >= 38:
        level = "Moderate"
        note = "FrostLink calculated indicator: Moderate cold conditions. Maintain standard safety stock."
    else:
        level = "Low"
        note = "FrostLink calculated indicator: Low immediate cold-wave risk."
    return level, risk_score, note

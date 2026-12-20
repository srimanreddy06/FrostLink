"""Relief Requests and WarmthOS urgency scoring endpoints."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.algorithms.warmth_os import calculate_urgency_score, priority_from_score
from app.config.settings import get_settings
from app.integrations.gemini_ai import generate_request_ai_summary
from app.integrations.weather_client import DEMO_AREA_WEATHER, fetch_area_weather_sync
from app.middleware.security import get_current_user, require_roles
from app.repositories.base import FrostLinkStore
from app.repositories.factory import get_store
from app.schemas.schemas import (
    ReliefRequestCreate,
    ReliefRequestOut,
    ReliefRequestVerify,
    UrgencyOverrideRequest,
)
from app.services.audit_service import create_notification, record_audit_log

router = APIRouter(prefix="/requests", tags=["Relief Requests & WarmthOS"])


@router.post("", response_model=ReliefRequestOut, status_code=status.HTTP_201_CREATED)
def create_relief_request(
    payload: ReliefRequestCreate,
    current_user: Dict[str, Any] = Depends(require_roles("beneficiary", "ngo", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    """Submit a winter relief request and compute its initial WarmthOS weather-aware urgency score."""
    settings = get_settings()
    area_defaults = DEMO_AREA_WEATHER.get(
        payload.area_code,
        {"area_name": payload.area_code, "lat": 34.08, "lon": 74.79},
    )
    area_name = payload.area_name or area_defaults["area_name"]
    lat = payload.latitude if payload.latitude is not None else area_defaults["lat"]
    lon = payload.longitude if payload.longitude is not None else area_defaults["lon"]

    area_ngos = store.list_organisations(org_type="ngo", area_code=payload.area_code)
    org_id = area_ngos[0]["org_id"] if area_ngos else current_user.get("org_id")

    try:
        temp_c, wind_kmh, min_fc, weather_src = fetch_area_weather_sync(payload.area_code, area_name, lat, lon)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    now = datetime.now(timezone.utc)
    urg = calculate_urgency_score(
        temperature_c=temp_c,
        wind_speed_kmh=wind_kmh,
        min_forecast_temp_c=min_fc,
        required_quantity=payload.required_quantity,
        available_supplies=payload.available_supplies,
        fulfilled_quantity=0,
        vulnerability_level=payload.vulnerability_level,
        shelter_availability=payload.shelter_availability,
        submitted_at=now,
        people_affected=payload.people_affected,
        now=now,
    )

    try:
        ai_summary = generate_request_ai_summary(
            area_name=area_name,
            category=payload.category,
            required_quantity=payload.required_quantity,
            available_supplies=payload.available_supplies,
            people_affected=payload.people_affected,
            temperature_c=temp_c,
            urgency_score=urg["urgency_score"],
            priority_level=urg["priority_level"],
            description=payload.description,
        )
    except RuntimeError:
        ai_summary = f"Summary pending verification ({urg['priority_level']} urgency, {urg['urgency_score']}/100)."

    req_id = f"REQ-{uuid.uuid4().hex[:6].upper()}"
    req = store.create_request(
        {
            "request_id": req_id,
            "requester_id": current_user["user_id"],
            "org_id": org_id,
            "area_code": payload.area_code,
            "area_name": area_name,
            "latitude": lat,
            "longitude": lon,
            "people_affected": payload.people_affected,
            "category": payload.category,
            "required_quantity": payload.required_quantity,
            "fulfilled_quantity": 0,
            "available_supplies": payload.available_supplies,
            "shelter_availability": payload.shelter_availability,
            "vulnerability_level": payload.vulnerability_level,
            "vulnerability_details": payload.vulnerability_details,
            "living_conditions": payload.living_conditions,
            "description": payload.description,
            "status": "Verified" if current_user["role"] in ("ngo", "admin") else "Pending",
            "urgency_score": urg["urgency_score"],
            "priority_level": urg["priority_level"],
            "urgency_breakdown": urg["urgency_breakdown"],
            "urgency_reasons": urg["urgency_reasons"],
            "urgency_overridden": False,
            "ai_summary": ai_summary,
            "weather_temp_c": round(temp_c, 1),
            "weather_condition": f"{weather_src} · {temp_c:.1f}°C (min {min_fc:.1f}°C)",
            "is_demo": settings.demo_mode,
            "submitted_at": now.isoformat(),
        }
    )

    create_notification(
        store,
        role_target="ngo",
        title=f"New {req['priority_level']} Relief Request ({req['area_name']})",
        message=f"{req['required_quantity']} {req['category']} requested for {req['people_affected']} people. WarmthOS Score: {req['urgency_score']}.",
        category="request",
        severity="critical" if req["priority_level"] == "Critical" else "warning",
        related_entity_id=req_id,
    )
    record_audit_log(
        store,
        actor=current_user,
        action="RELIEF_REQUEST_CREATED",
        entity_type="ReliefRequest",
        entity_id=req_id,
        details={"urgency_score": req["urgency_score"], "priority": req["priority_level"]},
    )
    return req


@router.get("", response_model=List[ReliefRequestOut])
def list_relief_requests(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    area_code: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    """List relief requests sorted by WarmthOS urgency score descending."""
    requester_id = current_user["user_id"] if current_user["role"] == "beneficiary" else None
    status_in = [status_filter] if status_filter else None
    items = store.list_requests(requester_id=requester_id, status_in=status_in, area_code=area_code)

    if current_user["role"] in ("donor", "volunteer"):
        for item in items:
            item["vulnerability_details"] = "Protected aggregate vulnerability tier"
            item["living_conditions"] = "Protected"
    return items


@router.get("/{request_id}", response_model=ReliefRequestOut)
def get_relief_request(
    request_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    req = store.get_request(request_id)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Relief request not found.")
    if current_user["role"] == "beneficiary" and req["requester_id"] != current_user["user_id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    if current_user["role"] in ("donor", "volunteer"):
        req["vulnerability_details"] = "Protected aggregate vulnerability tier"
        req["living_conditions"] = "Protected"
    return req


@router.patch("/{request_id}/verify", response_model=ReliefRequestOut)
def verify_relief_request(
    request_id: str,
    payload: ReliefRequestVerify,
    current_user: Dict[str, Any] = Depends(require_roles("ngo", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    req = store.get_request(request_id)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Relief request not found.")

    action_map = {"verify": "Verified", "reject": "Rejected", "flag": "Flagged"}
    new_status = action_map[payload.action]
    updated = store.update_request(request_id, {"status": new_status}) or req

    create_notification(
        store,
        user_id=updated["requester_id"],
        title=f"Relief Request {request_id} {new_status}",
        message=payload.reason or f"Your request for {updated['category']} in {updated['area_name']} is now '{new_status}'.",
        category="request",
        severity="info" if payload.action == "verify" else "warning",
        related_entity_id=request_id,
    )
    record_audit_log(
        store,
        actor=current_user,
        action=f"RELIEF_REQUEST_{payload.action.upper()}",
        entity_type="ReliefRequest",
        entity_id=request_id,
        details={"reason": payload.reason},
    )
    return updated


@router.post("/{request_id}/calculate-urgency", response_model=ReliefRequestOut)
def recalculate_or_override_urgency(
    request_id: str,
    payload: UrgencyOverrideRequest = UrgencyOverrideRequest(),
    current_user: Dict[str, Any] = Depends(require_roles("ngo", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    req = store.get_request(request_id)
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Relief request not found.")

    if payload.urgency_score is not None:
        if not payload.override_reason or len(payload.override_reason.strip()) < 3:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A documented override_reason is required when manually overriding urgency score.",
            )
        new_score = round(payload.urgency_score, 1)
        new_priority = priority_from_score(new_score)
        reasons = list(req.get("urgency_reasons") or [])
        reasons.insert(0, f"Human override by {current_user['full_name']}: {payload.override_reason.strip()}")
        updates = {
            "urgency_score": new_score,
            "priority_level": new_priority,
            "urgency_overridden": True,
            "override_reason": payload.override_reason.strip(),
            "overridden_by": current_user["user_id"],
            "urgency_reasons": reasons,
        }
    else:
        if payload.simulate_temp_c is not None:
            temp_c = payload.simulate_temp_c
            wind_kmh = 28.0 if temp_c <= -5 else 15.0
            min_fc = temp_c - 3.0
            src = "cold-wave-simulation"
        else:
            try:
                temp_c, wind_kmh, min_fc, src = fetch_area_weather_sync(
                    req["area_code"], req["area_name"], float(req["latitude"]), float(req["longitude"])
                )
            except RuntimeError as exc:
                raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

        sub_dt = req["submitted_at"]
        if isinstance(sub_dt, str):
            sub_dt = datetime.fromisoformat(sub_dt)

        urg = calculate_urgency_score(
            temperature_c=temp_c,
            wind_speed_kmh=wind_kmh,
            min_forecast_temp_c=min_fc,
            required_quantity=int(req["required_quantity"]),
            available_supplies=int(req.get("available_supplies", 0)),
            fulfilled_quantity=int(req.get("fulfilled_quantity", 0)),
            vulnerability_level=req["vulnerability_level"],
            shelter_availability=req["shelter_availability"],
            submitted_at=sub_dt,
            people_affected=int(req["people_affected"]),
        )
        updates = {
            "urgency_score": urg["urgency_score"],
            "priority_level": urg["priority_level"],
            "urgency_breakdown": urg["urgency_breakdown"],
            "urgency_reasons": urg["urgency_reasons"],
            "urgency_overridden": False,
            "weather_temp_c": round(temp_c, 1),
            "weather_condition": f"{src} · {temp_c:.1f}°C (min {min_fc:.1f}°C)",
        }

    updated = store.update_request(request_id, updates) or req
    record_audit_log(
        store,
        actor=current_user,
        action="URGENCY_SCORE_UPDATED",
        entity_type="ReliefRequest",
        entity_id=request_id,
        details={
            "score": updated["urgency_score"],
            "priority": updated["priority_level"],
            "overridden": updated["urgency_overridden"],
        },
    )
    return updated

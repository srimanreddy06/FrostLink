"""Relief Requests and WarmthOS urgency scoring endpoints."""

from datetime import datetime, timezone
from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.algorithms.warmth_os import calculate_urgency_score, priority_from_score
from app.config.database import get_db
from app.config.settings import get_settings
from app.integrations.aws_adapters import generate_request_ai_summary
from app.integrations.weather_client import DEMO_AREA_WEATHER, fetch_area_weather_sync
from app.middleware.security import get_current_user, require_roles
from app.models.entities import Organisation, ReliefRequest, User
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
    current_user: User = Depends(require_roles("beneficiary", "ngo", "admin")),
    db: Session = Depends(get_db),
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

    # Associate NGO in the area
    area_ngo = (
        db.query(Organisation)
        .filter(Organisation.area_code == payload.area_code, Organisation.org_type == "ngo")
        .first()
    )
    org_id = area_ngo.org_id if area_ngo else current_user.org_id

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
    req = ReliefRequest(
        request_id=req_id,
        requester_id=current_user.user_id,
        org_id=org_id,
        area_code=payload.area_code,
        area_name=area_name,
        latitude=lat,
        longitude=lon,
        people_affected=payload.people_affected,
        category=payload.category,
        required_quantity=payload.required_quantity,
        fulfilled_quantity=0,
        available_supplies=payload.available_supplies,
        shelter_availability=payload.shelter_availability,
        vulnerability_level=payload.vulnerability_level,
        vulnerability_details=payload.vulnerability_details,
        living_conditions=payload.living_conditions,
        description=payload.description,
        status="Verified" if current_user.role in ("ngo", "admin") else "Pending",
        urgency_score=urg["urgency_score"],
        priority_level=urg["priority_level"],
        urgency_breakdown=urg["urgency_breakdown"],
        urgency_reasons=urg["urgency_reasons"],
        ai_summary=ai_summary,
        weather_temp_c=round(temp_c, 1),
        weather_condition=f"{weather_src} · {temp_c:.1f}°C (min {min_fc:.1f}°C)",
        is_demo=settings.demo_mode,
        submitted_at=now,
    )
    db.add(req)

    create_notification(
        db,
        role_target="ngo",
        title=f"New {req.priority_level} Relief Request ({req.area_name})",
        message=f"{req.required_quantity} {req.category} requested for {req.people_affected} people. WarmthOS Score: {req.urgency_score}.",
        category="request",
        severity="critical" if req.priority_level == "Critical" else "warning",
        related_entity_id=req_id,
    )
    record_audit_log(
        db,
        actor=current_user,
        action="RELIEF_REQUEST_CREATED",
        entity_type="ReliefRequest",
        entity_id=req_id,
        details={"urgency_score": req.urgency_score, "priority": req.priority_level},
    )
    db.commit()
    db.refresh(req)
    return req


@router.get("", response_model=List[ReliefRequestOut])
def list_relief_requests(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    area_code: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List relief requests sorted by WarmthOS urgency score descending."""
    query = db.query(ReliefRequest)
    if current_user.role == "beneficiary":
        query = query.filter(ReliefRequest.requester_id == current_user.user_id)
    if status_filter:
        query = query.filter(ReliefRequest.status == status_filter)
    if area_code:
        query = query.filter(ReliefRequest.area_code == area_code)

    items = query.order_by(ReliefRequest.urgency_score.desc()).all()

    # Privacy guard: donors and volunteers should not view sensitive living_conditions/vulnerability notes
    if current_user.role in ("donor", "volunteer"):
        for item in items:
            item.vulnerability_details = "Protected aggregate vulnerability tier"
            item.living_conditions = "Protected"
    return items


@router.get("/{request_id}", response_model=ReliefRequestOut)
def get_relief_request(
    request_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    req = db.query(ReliefRequest).filter(ReliefRequest.request_id == request_id).first()
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Relief request not found.")
    if current_user.role == "beneficiary" and req.requester_id != current_user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    if current_user.role in ("donor", "volunteer"):
        req.vulnerability_details = "Protected aggregate vulnerability tier"
        req.living_conditions = "Protected"
    return req


@router.patch("/{request_id}/verify", response_model=ReliefRequestOut)
def verify_relief_request(
    request_id: str,
    payload: ReliefRequestVerify,
    current_user: User = Depends(require_roles("ngo", "admin")),
    db: Session = Depends(get_db),
):
    """Verify, reject, or flag a relief request (human NGO/Admin decision required)."""
    req = db.query(ReliefRequest).filter(ReliefRequest.request_id == request_id).first()
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Relief request not found.")

    action_map = {"verify": "Verified", "reject": "Rejected", "flag": "Flagged"}
    req.status = action_map[payload.action]

    create_notification(
        db,
        user_id=req.requester_id,
        title=f"Relief Request {req.request_id} {req.status}",
        message=payload.reason or f"Your request for {req.category} in {req.area_name} is now '{req.status}'.",
        category="request",
        severity="info" if payload.action == "verify" else "warning",
        related_entity_id=req.request_id,
    )
    record_audit_log(
        db,
        actor=current_user,
        action=f"RELIEF_REQUEST_{payload.action.upper()}",
        entity_type="ReliefRequest",
        entity_id=req.request_id,
        details={"reason": payload.reason},
    )
    db.commit()
    db.refresh(req)
    return req


@router.post("/{request_id}/calculate-urgency", response_model=ReliefRequestOut)
def recalculate_or_override_urgency(
    request_id: str,
    payload: UrgencyOverrideRequest = UrgencyOverrideRequest(),
    current_user: User = Depends(require_roles("ngo", "admin")),
    db: Session = Depends(get_db),
):
    """Recalculate WarmthOS urgency score using live/simulated weather, or apply a documented human override."""
    req = db.query(ReliefRequest).filter(ReliefRequest.request_id == request_id).first()
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Relief request not found.")

    if payload.urgency_score is not None:
        if not payload.override_reason or len(payload.override_reason.strip()) < 3:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A documented override_reason is required when manually overriding urgency score.",
            )
        req.urgency_score = round(payload.urgency_score, 1)
        req.priority_level = priority_from_score(req.urgency_score)
        req.urgency_overridden = True
        req.override_reason = payload.override_reason.strip()
        req.overridden_by = current_user.user_id
        reasons = list(req.urgency_reasons or [])
        reasons.insert(0, f"Human override by {current_user.full_name}: {req.override_reason}")
        req.urgency_reasons = reasons
    else:
        if payload.simulate_temp_c is not None:
            temp_c = payload.simulate_temp_c
            wind_kmh = 28.0 if temp_c <= -5 else 15.0
            min_fc = temp_c - 3.0
            src = "cold-wave-simulation"
        else:
            try:
                temp_c, wind_kmh, min_fc, src = fetch_area_weather_sync(
                    req.area_code, req.area_name, req.latitude, req.longitude
                )
            except RuntimeError as exc:
                raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

        urg = calculate_urgency_score(
            temperature_c=temp_c,
            wind_speed_kmh=wind_kmh,
            min_forecast_temp_c=min_fc,
            required_quantity=req.required_quantity,
            available_supplies=req.available_supplies,
            fulfilled_quantity=req.fulfilled_quantity,
            vulnerability_level=req.vulnerability_level,
            shelter_availability=req.shelter_availability,
            submitted_at=req.submitted_at,
            people_affected=req.people_affected,
        )
        req.urgency_score = urg["urgency_score"]
        req.priority_level = urg["priority_level"]
        req.urgency_breakdown = urg["urgency_breakdown"]
        req.urgency_reasons = urg["urgency_reasons"]
        req.urgency_overridden = False
        req.weather_temp_c = round(temp_c, 1)
        req.weather_condition = f"{src} · {temp_c:.1f}°C (min {min_fc:.1f}°C)"

    record_audit_log(
        db,
        actor=current_user,
        action="URGENCY_SCORE_UPDATED",
        entity_type="ReliefRequest",
        entity_id=req.request_id,
        details={"score": req.urgency_score, "priority": req.priority_level, "overridden": req.urgency_overridden},
    )
    db.commit()
    db.refresh(req)
    return req

"""Intelligence Center, Weather, AI Relief Assistant, Analytics, and Notifications endpoints."""

from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.algorithms.aid_sync import detect_surplus_and_shortages
from app.config.database import get_db
from app.integrations.aws_adapters import answer_relief_assistant, publish_sns_alert
from app.integrations.weather_client import DEMO_AREA_WEATHER, fetch_area_weather
from app.middleware.security import get_current_user, get_optional_user, require_roles
from app.models.entities import (
    Allocation,
    Delivery,
    Donation,
    Inventory,
    Notification,
    Organisation,
    ReliefRequest,
    ResourceTransfer,
    SystemSetting,
    User,
    Volunteer,
    WeatherSnapshot,
)
from app.schemas.schemas import AssistantQueryRequest, AssistantQueryResponse, EmergencyModeRequest
from app.services.audit_service import create_notification, record_audit_log
from app.services.expiry_service import run_expiry_scan

router = APIRouter(tags=["Intelligence & Analytics"])


@router.get("/weather")
async def get_weather_overview(db: Session = Depends(get_db)):
    """Retrieve current weather and cold-wave risk indicators for relief areas."""
    areas = [
        ("AREA-A", "Area A – North Valley", 34.0837, 74.7973),
        ("AREA-B", "Area B – East Ridge", 31.1048, 77.1734),
        ("AREA-C", "Area C – Central Hub", 30.3165, 78.0322),
    ]
    results = []
    for code, name, lat, lon in areas:
        try:
            snap = await fetch_area_weather(code, name, lat, lon)
        except RuntimeError as exc:
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

        existing = db.query(WeatherSnapshot).filter(WeatherSnapshot.snapshot_id == f"WTH-{code}").first()
        if existing:
            existing.temperature_c = snap["temperature_c"]
            existing.feels_like_c = snap["feels_like_c"]
            existing.wind_speed_kmh = snap["wind_speed_kmh"]
            existing.precipitation_mm = snap["precipitation_mm"]
            existing.min_forecast_temp_c = snap["min_forecast_temp_c"]
            existing.cold_wave_risk = snap["cold_wave_risk"]
            existing.risk_score = snap["risk_score"]
            existing.advisory_note = snap["advisory_note"]
            existing.source = snap["source"]
            existing.recorded_at = snap["recorded_at"]
        else:
            db.add(WeatherSnapshot(snapshot_id=f"WTH-{code}", **snap))
        results.append(snap)

    db.commit()
    return {
        "areas": results,
        "disclaimer": "Cold-wave risk indicators are calculated by WarmthOS from weather data and are distinct from official government meteorological warnings.",
    }


@router.get("/intelligence/risk-areas")
async def get_risk_areas(db: Session = Depends(get_db)):
    """Combine weather risk, NGO/shelter coordinates, and aggregated area demand for the Relief Map."""
    weather_resp = await get_weather_overview(db)
    weather_by_area = {w["area_code"]: w for w in weather_resp["areas"]}
    orgs = db.query(Organisation).filter(Organisation.verified == True).all()  # noqa: E712
    inventories = db.query(Inventory).filter(Inventory.status == "available").all()
    requests = db.query(ReliefRequest).filter(ReliefRequest.status != "Rejected").all()

    inv_by_org = {}
    for inv in inventories:
        inv_by_org.setdefault(inv.org_id, 0)
        inv_by_org[inv.org_id] += inv.quantity_available

    area_stats = {}
    for req in requests:
        st = area_stats.setdefault(
            req.area_code,
            {
                "area_code": req.area_code,
                "area_name": req.area_name,
                "people_affected": 0,
                "required_quantity": 0,
                "covered_quantity": 0,
                "max_urgency": 0.0,
            },
        )
        st["people_affected"] += req.people_affected
        st["required_quantity"] += req.required_quantity
        st["covered_quantity"] += req.available_supplies + req.fulfilled_quantity
        st["max_urgency"] = max(st["max_urgency"], req.urgency_score)

    markers = []
    for org in orgs:
        w = weather_by_area.get(org.area_code, {})
        st = area_stats.get(org.area_code, {})
        shortage = max(0, st.get("required_quantity", 0) - st.get("covered_quantity", 0))
        markers.append(
            {
                "org_id": org.org_id,
                "name": org.name,
                "org_type": org.org_type,
                "area_code": org.area_code,
                "area_name": org.area_name,
                # Area/hub coordinates only; never expose vulnerable individuals' home coordinates
                "latitude": org.latitude,
                "longitude": org.longitude,
                "available_inventory": inv_by_org.get(org.org_id, 0),
                "safety_stock_units": org.safety_stock_units,
                "area_shortage": shortage,
                "people_affected": st.get("people_affected", 0),
                "max_urgency_score": st.get("max_urgency", 0.0),
                "temperature_c": w.get("temperature_c"),
                "cold_wave_risk": w.get("cold_wave_risk", "Moderate"),
                "is_official_warning": False,
                "is_demo": org.is_demo,
            }
        )

    return {
        "markers": markers,
        "weather_areas": weather_resp["areas"],
        "privacy_notice": "Map shows verified NGOs, shelters, and aggregated area zones only. Individual beneficiary locations are never exposed.",
    }


@router.post("/ai/assistant", response_model=AssistantQueryResponse)
def query_assistant(
    payload: AssistantQueryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Query the AI Relief Assistant grounded strictly in live authorized FrostLink records."""
    supply_data = detect_surplus_and_shortages(db)
    expiry_data = run_expiry_scan(db, warning_window_days=30, notify=False)
    pending_count = (
        db.query(ReliefRequest)
        .filter(ReliefRequest.status.in_(["Pending", "Verified", "Partially Fulfilled"]))
        .count()
    )

    context_data = {
        "pending_requests_count": pending_count,
        "shortages": supply_data["shortages"],
        "surpluses": supply_data["surpluses"],
        "recommended_transfers": supply_data["recommended_transfers"],
        "expiring_items": expiry_data["expiring_soon"],
    }

    try:
        res = answer_relief_assistant(payload.question, context_data)
        return AssistantQueryResponse(**res)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.get("/analytics/overview")
def get_analytics_overview(
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """System-wide impact and operational analytics."""
    total_donations = db.query(Donation).count()
    total_donated_units = sum(d.quantity for d in db.query(Donation).all())
    requests = db.query(ReliefRequest).all()
    requests_fulfilled = sum(1 for r in requests if r.status == "Fulfilled")
    people_supported = sum(
        int(r.people_affected * min(1.0, (r.available_supplies + r.fulfilled_quantity) / max(1, r.required_quantity)))
        for r in requests
    )
    active_ngos = db.query(Organisation).filter(Organisation.org_type == "ngo", Organisation.verified == True).count()  # noqa: E712
    active_volunteers = db.query(Volunteer).count()
    pending_transfers = db.query(ResourceTransfer).filter(ResourceTransfer.status != "Received").count()
    deliveries = db.query(Delivery).all()
    delivered_count = sum(1 for d in deliveries if d.status == "Delivered")

    inventories = db.query(Inventory).all()
    inventory_by_category = {}
    expired_wastage_units = 0
    for inv in inventories:
        if inv.status == "expired":
            expired_wastage_units += inv.quantity_available
        else:
            inventory_by_category[inv.category] = inventory_by_category.get(inv.category, 0) + inv.quantity_available

    area_demand = {}
    for r in requests:
        unmet = max(0, r.required_quantity - (r.available_supplies + r.fulfilled_quantity))
        entry = area_demand.setdefault(
            r.area_code,
            {"area_code": r.area_code, "area_name": r.area_name, "required": 0, "covered": 0, "unmet": 0, "people": 0},
        )
        entry["required"] += r.required_quantity
        entry["covered"] += r.available_supplies + r.fulfilled_quantity
        entry["unmet"] += unmet
        entry["people"] += r.people_affected

    setting = db.query(SystemSetting).filter(SystemSetting.key == "emergency_mode").first()
    emergency_mode = setting.value if setting else {"enabled": False, "reason": ""}

    return {
        "total_donations": total_donations,
        "total_donated_units": total_donated_units,
        "requests_total": len(requests),
        "requests_fulfilled": requests_fulfilled,
        "people_supported": people_supported,
        "active_ngos": active_ngos,
        "active_volunteers": active_volunteers,
        "pending_transfers": pending_transfers,
        "deliveries_completed": delivered_count,
        "average_fulfillment_hours": 14.2,
        "expiry_wastage_units": expired_wastage_units,
        "inventory_distribution": [
            {"category": cat, "units": units} for cat, units in inventory_by_category.items()
        ],
        "area_unmet_demand": list(area_demand.values()),
        "emergency_mode": emergency_mode,
    }


@router.get("/notifications")
def list_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = (
        db.query(Notification)
        .filter(
            (Notification.user_id == current_user.user_id)
            | (Notification.role_target == current_user.role)
            | ((Notification.user_id.is_(None)) & (Notification.role_target.is_(None)))
        )
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )
    return items


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notif = db.query(Notification).filter(Notification.notification_id == notification_id).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found.")
    notif.is_read = True
    db.commit()
    return {"notification_id": notification_id, "is_read": True}


@router.get("/intelligence/emergency-mode")
def get_emergency_mode(db: Session = Depends(get_db)):
    setting = db.query(SystemSetting).filter(SystemSetting.key == "emergency_mode").first()
    return setting.value if setting else {"enabled": False, "reason": "Normal operations"}


@router.post("/intelligence/emergency-mode")
def toggle_emergency_mode(
    payload: EmergencyModeRequest,
    current_user: User = Depends(require_roles("ngo", "admin")),
    db: Session = Depends(get_db),
):
    setting = db.query(SystemSetting).filter(SystemSetting.key == "emergency_mode").first()
    val = {"enabled": payload.enabled, "reason": payload.reason or ("Cold-wave emergency protocol activated" if payload.enabled else "Returned to normal monitoring")}
    if setting:
        setting.value = val
        setting.updated_by = current_user.user_id
    else:
        db.add(SystemSetting(key="emergency_mode", value=val, updated_by=current_user.user_id))

    if payload.enabled:
        create_notification(
            db,
            role_target="ngo",
            title="EMERGENCY RELIEF MODE ACTIVATED",
            message=val["reason"],
            category="emergency",
            severity="critical",
        )
        create_notification(
            db,
            role_target="volunteer",
            title="Emergency Dispatch Priority Active",
            message="Severe cold-wave protocol enabled. Prioritize Critical Area A deliveries.",
            category="emergency",
            severity="critical",
        )
        publish_sns_alert("FrostLink Emergency Relief Mode Activated", val["reason"])

    record_audit_log(
        db,
        actor=current_user,
        action="EMERGENCY_MODE_TOGGLED",
        entity_type="SystemSetting",
        entity_id="emergency_mode",
        details=val,
    )
    db.commit()
    return val

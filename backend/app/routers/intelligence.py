"""Intelligence Center, Weather, AI Relief Assistant, Analytics, and Notifications endpoints."""

import hmac
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, status

from app.algorithms.aid_sync import detect_surplus_and_shortages
from app.config.settings import get_settings
from app.integrations.gemini_ai import answer_relief_assistant
from app.integrations.weather_client import fetch_area_weather
from app.middleware.security import get_current_user, get_optional_user, require_roles
from app.repositories.base import FrostLinkStore
from app.repositories.factory import get_store
from app.schemas.schemas import AssistantQueryRequest, AssistantQueryResponse, EmergencyModeRequest
from app.services.audit_service import create_notification, record_audit_log
from app.services.expiry_service import run_expiry_scan
from app.services.scheduler_service import run_all_scheduled_checks

router = APIRouter(tags=["Intelligence & Analytics"])


@router.get("/weather")
async def get_weather_overview(store: FrostLinkStore = Depends(get_store)):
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

        store.upsert_weather_snapshot(f"WTH-{code}", snap)
        results.append(snap)

    return {
        "areas": results,
        "disclaimer": "Cold-wave risk indicators are calculated by WarmthOS from weather data and are distinct from official government meteorological warnings.",
    }


@router.get("/intelligence/risk-areas")
async def get_risk_areas(store: FrostLinkStore = Depends(get_store)):
    """Combine weather risk, NGO/shelter coordinates, and aggregated area demand for the Relief Map."""
    weather_resp = await get_weather_overview(store)
    weather_by_area = {w["area_code"]: w for w in weather_resp["areas"]}
    orgs = store.list_organisations(verified=True)
    inventories = store.list_inventory(status="available")
    requests = store.list_requests(status_neq="Rejected")

    inv_by_org: Dict[str, int] = {}
    for inv in inventories:
        inv_by_org[inv["org_id"]] = inv_by_org.get(inv["org_id"], 0) + int(inv.get("quantity_available", 0))

    area_stats: Dict[str, Dict[str, Any]] = {}
    for req in requests:
        st = area_stats.setdefault(
            req["area_code"],
            {
                "area_code": req["area_code"],
                "area_name": req["area_name"],
                "people_affected": 0,
                "required_quantity": 0,
                "covered_quantity": 0,
                "max_urgency": 0.0,
            },
        )
        st["people_affected"] += int(req["people_affected"])
        st["required_quantity"] += int(req["required_quantity"])
        st["covered_quantity"] += int(req.get("available_supplies", 0)) + int(req.get("fulfilled_quantity", 0))
        st["max_urgency"] = max(st["max_urgency"], float(req.get("urgency_score", 0.0)))

    markers = []
    for org in orgs:
        w = weather_by_area.get(org["area_code"], {})
        st = area_stats.get(org["area_code"], {})
        shortage = max(0, st.get("required_quantity", 0) - st.get("covered_quantity", 0))
        markers.append(
            {
                "org_id": org["org_id"],
                "name": org["name"],
                "org_type": org["org_type"],
                "area_code": org["area_code"],
                "area_name": org["area_name"],
                "latitude": float(org["latitude"]),
                "longitude": float(org["longitude"]),
                "available_inventory": inv_by_org.get(org["org_id"], 0),
                "safety_stock_units": int(org.get("safety_stock_units", 0)),
                "area_shortage": shortage,
                "people_affected": st.get("people_affected", 0),
                "max_urgency_score": st.get("max_urgency", 0.0),
                "temperature_c": w.get("temperature_c"),
                "cold_wave_risk": w.get("cold_wave_risk", "Moderate"),
                "is_official_warning": False,
                "is_demo": bool(org.get("is_demo", False)),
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
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    supply_data = detect_surplus_and_shortages(store)
    expiry_data = run_expiry_scan(store, warning_window_days=30, notify=False)
    pending_count = len(store.list_requests(status_in=["Pending", "Verified", "Partially Fulfilled"]))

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
    current_user: Optional[Dict[str, Any]] = Depends(get_optional_user),
    store: FrostLinkStore = Depends(get_store),
):
    donations = store.list_donations()
    total_donations = len(donations)
    total_donated_units = sum(int(d.get("quantity", 0)) for d in donations)
    requests = store.list_requests()
    requests_fulfilled = sum(1 for r in requests if r.get("status") == "Fulfilled")
    people_supported = sum(
        int(
            int(r["people_affected"])
            * min(
                1.0,
                (int(r.get("available_supplies", 0)) + int(r.get("fulfilled_quantity", 0)))
                / max(1, int(r["required_quantity"])),
            )
        )
        for r in requests
    )
    active_ngos = len(store.list_organisations(org_type="ngo", verified=True))
    active_volunteers = len(store.list_volunteers())
    pending_transfers = sum(1 for t in store.list_transfers() if t.get("status") != "Received")
    delivered_count = sum(1 for d in store.list_deliveries() if d.get("status") == "Delivered")

    inventories = store.list_inventory()
    inventory_by_category: Dict[str, int] = {}
    expired_wastage_units = 0
    for inv in inventories:
        if inv.get("status") == "expired":
            expired_wastage_units += int(inv.get("quantity_available", 0))
        else:
            cat = inv["category"]
            inventory_by_category[cat] = inventory_by_category.get(cat, 0) + int(inv.get("quantity_available", 0))

    area_demand: Dict[str, Dict[str, Any]] = {}
    for r in requests:
        covered = int(r.get("available_supplies", 0)) + int(r.get("fulfilled_quantity", 0))
        unmet = max(0, int(r["required_quantity"]) - covered)
        entry = area_demand.setdefault(
            r["area_code"],
            {"area_code": r["area_code"], "area_name": r["area_name"], "required": 0, "covered": 0, "unmet": 0, "people": 0},
        )
        entry["required"] += int(r["required_quantity"])
        entry["covered"] += covered
        entry["unmet"] += unmet
        entry["people"] += int(r["people_affected"])

    setting = store.get_setting("emergency_mode")
    emergency_mode = setting["value"] if setting else {"enabled": False, "reason": ""}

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
        "inventory_distribution": [{"category": cat, "units": units} for cat, units in inventory_by_category.items()],
        "area_unmet_demand": list(area_demand.values()),
        "emergency_mode": emergency_mode,
    }


@router.get("/notifications")
def list_notifications(
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    return store.list_notifications(user_id=current_user["user_id"], role=current_user["role"], limit=50)


@router.patch("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    updated = store.mark_notification_read(notification_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Notification not found.")
    return {"notification_id": notification_id, "is_read": True}


@router.get("/intelligence/emergency-mode")
def get_emergency_mode(store: FrostLinkStore = Depends(get_store)):
    setting = store.get_setting("emergency_mode")
    return setting["value"] if setting else {"enabled": False, "reason": "Normal operations"}


@router.post("/intelligence/emergency-mode")
def toggle_emergency_mode(
    payload: EmergencyModeRequest,
    current_user: Dict[str, Any] = Depends(require_roles("ngo", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    val = {
        "enabled": payload.enabled,
        "reason": payload.reason
        or ("Cold-wave emergency protocol activated" if payload.enabled else "Returned to normal monitoring"),
    }
    store.set_setting("emergency_mode", val, updated_by=current_user["user_id"])

    if payload.enabled:
        create_notification(
            store,
            role_target="ngo",
            title="EMERGENCY RELIEF MODE ACTIVATED",
            message=val["reason"],
            category="emergency",
            severity="critical",
        )
        create_notification(
            store,
            role_target="volunteer",
            title="Emergency Dispatch Priority Active",
            message="Severe cold-wave protocol enabled. Prioritize Critical Area A deliveries.",
            category="emergency",
            severity="critical",
        )

    record_audit_log(
        store,
        actor=current_user,
        action="EMERGENCY_MODE_TOGGLED",
        entity_type="SystemSetting",
        entity_id="emergency_mode",
        details=val,
    )
    return val


@router.api_route("/intelligence/run-scheduled-checks", methods=["GET", "POST"])
def trigger_scheduled_checks(
    authorization: Optional[str] = Header(default=None),
    x_scheduler_secret: Optional[str] = Header(default=None),
    current_user: Optional[Dict[str, Any]] = Depends(get_optional_user),
    store: FrostLinkStore = Depends(get_store),
):
    """Trigger scheduled weather, shortage, expiry, and delivery checks (Vercel Cron Bearer CRON_SECRET, X-Scheduler-Secret, or Admin)."""
    settings = get_settings()
    bearer_token = authorization[7:].strip() if authorization and authorization.startswith("Bearer ") else None

    expected_secrets = [s for s in (settings.cron_secret, settings.scheduler_secret) if s]
    authorized_bearer = bool(bearer_token and any(hmac.compare_digest(bearer_token, s) for s in expected_secrets))
    authorized_header = bool(
        x_scheduler_secret
        and settings.scheduler_secret
        and hmac.compare_digest(x_scheduler_secret, settings.scheduler_secret)
    )
    authorized_admin = bool(current_user and current_user.get("role") == "admin")

    if not (authorized_bearer or authorized_header or authorized_admin):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Scheduler authorization required.")
    return run_all_scheduled_checks(store)

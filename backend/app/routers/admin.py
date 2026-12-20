"""Administration, organisations, volunteers, complaints, audit logs, and demo reset endpoints."""

from datetime import datetime, timezone
from typing import Any, Dict, List
import uuid
from fastapi import APIRouter, Depends, HTTPException, status

from app.config.settings import get_settings
from app.middleware.security import get_current_user, require_roles
from app.repositories.base import FrostLinkStore
from app.repositories.factory import get_store
from app.schemas.schemas import (
    ComplaintCreate,
    ComplaintUpdate,
    OrganisationOut,
    OrganisationUpdate,
)
from app.services.audit_service import create_notification, record_audit_log

router = APIRouter(tags=["Administration & Directory"])


@router.get("/organisations", response_model=List[OrganisationOut])
def list_organisations(store: FrostLinkStore = Depends(get_store)):
    """Public/authenticated directory of participating NGOs and shelters."""
    return store.list_organisations()


@router.patch("/organisations/{org_id}", response_model=OrganisationOut)
def update_organisation(
    org_id: str,
    payload: OrganisationUpdate,
    current_user: Dict[str, Any] = Depends(require_roles("ngo", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    org = store.get_organisation(org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Organisation not found.")
    if current_user["role"] == "ngo" and current_user.get("org_id") != org_id:
        raise HTTPException(status_code=403, detail="NGOs can only edit their own organisation profile.")
    if payload.verified is not None and current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Only system administrators can verify organisations.")

    updates: Dict[str, Any] = {}
    for field in ("name", "address", "capacity", "safety_stock_units", "transport_available", "verified"):
        val = getattr(payload, field)
        if val is not None:
            updates[field] = val

    updated = store.update_organisation(org_id, updates) or org
    record_audit_log(
        store,
        actor=current_user,
        action="ORGANISATION_UPDATED",
        entity_type="Organisation",
        entity_id=org_id,
    )
    return updated


@router.get("/volunteers")
def list_volunteers(
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    vols = store.list_volunteers()
    users = {u["user_id"]: u for u in store.list_users() if u.get("role") == "volunteer"}
    return [
        {
            "volunteer_id": v["volunteer_id"],
            "user_id": v["user_id"],
            "full_name": users[v["user_id"]]["full_name"] if v["user_id"] in users else "Volunteer",
            "org_id": v.get("org_id"),
            "area_code": v["area_code"],
            "vehicle_type": v.get("vehicle_type", "Relief Van"),
            "capacity_units": int(v.get("capacity_units", 200)),
            "availability_status": v.get("availability_status", "available"),
            "completed_deliveries": int(v.get("completed_deliveries", 0)),
        }
        for v in vols
    ]


@router.get("/admin/users")
def list_all_users(
    current_user: Dict[str, Any] = Depends(require_roles("admin")),
    store: FrostLinkStore = Depends(get_store),
):
    users = store.list_users()
    return [
        {
            "user_id": u["user_id"],
            "email": u["email"],
            "full_name": u["full_name"],
            "role": u["role"],
            "org_id": u.get("org_id"),
            "area_code": u.get("area_code"),
            "is_active": bool(u.get("is_active", True)),
            "is_verified": bool(u.get("is_verified", True)),
            "created_at": u["created_at"],
        }
        for u in users
    ]


@router.patch("/admin/users/{user_id}/toggle-active")
def toggle_user_active(
    user_id: str,
    current_user: Dict[str, Any] = Depends(require_roles("admin")),
    store: FrostLinkStore = Depends(get_store),
):
    user = store.get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if user["user_id"] == current_user["user_id"]:
        raise HTTPException(status_code=400, detail="Cannot deactivate your own admin account.")

    new_active = not bool(user.get("is_active", True))
    store.update_user(user_id, {"is_active": new_active})
    record_audit_log(
        store,
        actor=current_user,
        action="USER_ACTIVE_TOGGLED",
        entity_type="User",
        entity_id=user_id,
        details={"is_active": new_active},
    )
    return {"user_id": user_id, "is_active": new_active}


@router.patch("/admin/users/{user_id}/verify")
def verify_user_account(
    user_id: str,
    current_user: Dict[str, Any] = Depends(require_roles("admin")),
    store: FrostLinkStore = Depends(get_store),
):
    """Admin-only verification for NGO/partner accounts."""
    user = store.get_user_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    now_iso = datetime.now(timezone.utc).isoformat()
    store.update_user(
        user_id,
        {
            "is_verified": True,
            "approved_by": current_user["user_id"],
            "approved_at": now_iso,
        },
    )
    create_notification(
        store,
        user_id=user_id,
        title="Account Verified by Administrator",
        message=f"Your {user.get('role', '').upper()} account has been verified and activated.",
        category="admin",
        severity="info",
        related_entity_id=user_id,
    )
    record_audit_log(
        store,
        actor=current_user,
        action="USER_VERIFIED",
        entity_type="User",
        entity_id=user_id,
        details={"role": user.get("role")},
    )
    return {"user_id": user_id, "is_verified": True}


@router.get("/admin/audit-logs")
def get_audit_logs(
    limit: int = 80,
    current_user: Dict[str, Any] = Depends(require_roles("admin")),
    store: FrostLinkStore = Depends(get_store),
):
    return store.list_audit_logs(limit=limit)


@router.get("/complaints")
def list_complaints(
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    reporter_id = None if current_user["role"] == "admin" else current_user["user_id"]
    return store.list_complaints(reporter_id=reporter_id)


@router.post("/complaints", status_code=status.HTTP_201_CREATED)
def create_complaint(
    payload: ComplaintCreate,
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    cmp_row = store.create_complaint(
        {
            "complaint_id": f"CMP-{uuid.uuid4().hex[:6].upper()}",
            "reporter_id": current_user["user_id"],
            "subject": payload.subject,
            "description": payload.description,
            "related_entity_id": payload.related_entity_id,
            "status": "Open",
        }
    )
    record_audit_log(
        store,
        actor=current_user,
        action="COMPLAINT_FILED",
        entity_type="Complaint",
        entity_id=cmp_row["complaint_id"],
    )
    return cmp_row


@router.patch("/complaints/{complaint_id}")
def update_complaint(
    complaint_id: str,
    payload: ComplaintUpdate,
    current_user: Dict[str, Any] = Depends(require_roles("admin")),
    store: FrostLinkStore = Depends(get_store),
):
    cmp_row = store.get_complaint(complaint_id)
    if not cmp_row:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    updates: Dict[str, Any] = {"status": payload.status}
    if payload.resolution_note:
        updates["resolution_note"] = payload.resolution_note
    updated = store.update_complaint(complaint_id, updates) or cmp_row
    record_audit_log(
        store,
        actor=current_user,
        action="COMPLAINT_UPDATED",
        entity_type="Complaint",
        entity_id=complaint_id,
        details={"status": payload.status},
    )
    return updated


@router.post("/admin/reset-demo")
def reset_demo_dataset(
    current_user: Dict[str, Any] = Depends(require_roles("admin", "ngo")),
):
    """Reset Demo Mode data back to the initial Area A/B/C hackathon scenario."""
    settings = get_settings()
    if not settings.demo_mode:
        raise HTTPException(status_code=403, detail="Reset is only allowed in DEMO_MODE=true.")

    from app.config.database import SessionLocal
    from app.services.seed_service import seed_demo_data

    db = SessionLocal()
    try:
        seed_demo_data(db, force_reset=True)
    finally:
        db.close()
    return {"reset": True, "message": "Demo dataset reset to Area A / B / C baseline."}

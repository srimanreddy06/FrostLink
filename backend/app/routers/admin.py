"""Administration, organisations, volunteers, complaints, audit logs, and demo reset endpoints."""

from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.config.settings import get_settings
from app.middleware.security import get_current_user, require_roles
from app.models.entities import AuditLog, Complaint, Organisation, User, Volunteer
from app.schemas.schemas import (
    ComplaintCreate,
    ComplaintUpdate,
    OrganisationOut,
    OrganisationUpdate,
)
from app.services.audit_service import record_audit_log
from app.services.seed_service import seed_demo_data

router = APIRouter(tags=["Administration & Directory"])


@router.get("/organisations", response_model=List[OrganisationOut])
def list_organisations(db: Session = Depends(get_db)):
    """Public/authenticated directory of participating NGOs and shelters."""
    return db.query(Organisation).order_by(Organisation.area_code.asc()).all()


@router.patch("/organisations/{org_id}", response_model=OrganisationOut)
def update_organisation(
    org_id: str,
    payload: OrganisationUpdate,
    current_user: User = Depends(require_roles("ngo", "admin")),
    db: Session = Depends(get_db),
):
    org = db.query(Organisation).filter(Organisation.org_id == org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organisation not found.")
    if current_user.role == "ngo" and current_user.org_id != org_id:
        raise HTTPException(status_code=403, detail="NGOs can only edit their own organisation profile.")
    if payload.verified is not None and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Only system administrators can verify organisations.")

    for field in ("name", "address", "capacity", "safety_stock_units", "transport_available", "verified"):
        val = getattr(payload, field)
        if val is not None:
            setattr(org, field, val)

    record_audit_log(
        db,
        actor=current_user,
        action="ORGANISATION_UPDATED",
        entity_type="Organisation",
        entity_id=org.org_id,
    )
    db.commit()
    db.refresh(org)
    return org


@router.get("/volunteers")
def list_volunteers(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    vols = db.query(Volunteer).all()
    users = {u.user_id: u for u in db.query(User).filter(User.role == "volunteer").all()}
    return [
        {
            "volunteer_id": v.volunteer_id,
            "user_id": v.user_id,
            "full_name": users[v.user_id].full_name if v.user_id in users else "Volunteer",
            "org_id": v.org_id,
            "area_code": v.area_code,
            "vehicle_type": v.vehicle_type,
            "capacity_units": v.capacity_units,
            "availability_status": v.availability_status,
            "completed_deliveries": v.completed_deliveries,
        }
        for v in vols
    ]


@router.get("/admin/users")
def list_all_users(
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [
        {
            "user_id": u.user_id,
            "email": u.email,
            "full_name": u.full_name,
            "role": u.role,
            "org_id": u.org_id,
            "area_code": u.area_code,
            "is_active": u.is_active,
            "is_verified": u.is_verified,
            "created_at": u.created_at,
        }
        for u in users
    ]


@router.patch("/admin/users/{user_id}/toggle-active")
def toggle_user_active(
    user_id: str,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.user_id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.user_id == current_user.user_id:
        raise HTTPException(status_code=400, detail="Cannot deactivate your own admin account.")
    user.is_active = not user.is_active
    record_audit_log(
        db,
        actor=current_user,
        action="USER_ACTIVE_TOGGLED",
        entity_type="User",
        entity_id=user.user_id,
        details={"is_active": user.is_active},
    )
    db.commit()
    return {"user_id": user.user_id, "is_active": user.is_active}


@router.get("/admin/audit-logs")
def get_audit_logs(
    limit: int = 80,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    return db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(min(200, limit)).all()


@router.get("/complaints")
def list_complaints(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Complaint)
    if current_user.role != "admin":
        q = q.filter(Complaint.reporter_id == current_user.user_id)
    return q.order_by(Complaint.created_at.desc()).all()


@router.post("/complaints", status_code=status.HTTP_201_CREATED)
def create_complaint(
    payload: ComplaintCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cmp_row = Complaint(
        complaint_id=f"CMP-{uuid.uuid4().hex[:6].upper()}",
        reporter_id=current_user.user_id,
        subject=payload.subject,
        description=payload.description,
        related_entity_id=payload.related_entity_id,
        status="Open",
    )
    db.add(cmp_row)
    record_audit_log(
        db,
        actor=current_user,
        action="COMPLAINT_FILED",
        entity_type="Complaint",
        entity_id=cmp_row.complaint_id,
    )
    db.commit()
    db.refresh(cmp_row)
    return cmp_row


@router.patch("/complaints/{complaint_id}")
def update_complaint(
    complaint_id: str,
    payload: ComplaintUpdate,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    cmp_row = db.query(Complaint).filter(Complaint.complaint_id == complaint_id).first()
    if not cmp_row:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    cmp_row.status = payload.status
    if payload.resolution_note:
        cmp_row.resolution_note = payload.resolution_note
    record_audit_log(
        db,
        actor=current_user,
        action="COMPLAINT_UPDATED",
        entity_type="Complaint",
        entity_id=complaint_id,
        details={"status": payload.status},
    )
    db.commit()
    db.refresh(cmp_row)
    return cmp_row


@router.post("/admin/reset-demo")
def reset_demo_dataset(
    current_user: User = Depends(require_roles("admin", "ngo")),
    db: Session = Depends(get_db),
):
    """Reset Demo Mode data back to the initial Area A/B/C hackathon scenario."""
    settings = get_settings()
    if not settings.demo_mode:
        raise HTTPException(status_code=403, detail="Reset is only allowed in DEMO_MODE=true.")
    seed_demo_data(db, force_reset=True)
    return {"reset": True, "message": "Demo dataset reset to Area A / B / C baseline."}

"""Last-mile Delivery tracking and QR-based verification endpoints."""

from datetime import datetime, timezone
from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.config.settings import get_settings
from app.integrations.aws_adapters import save_uploaded_evidence
from app.middleware.security import get_current_user, require_roles
from app.models.entities import Delivery, User, Volunteer
from app.schemas.schemas import (
    DeliveryCreate,
    DeliveryOut,
    DeliveryStatusUpdate,
    QRGenerateRequest,
    QRGenerateResponse,
    QRVerifyRequest,
    QRVerifyResponse,
)
from app.services.audit_service import record_audit_log
from app.services.qr_service import generate_delivery_qr, verify_delivery_qr

router = APIRouter(prefix="/deliveries", tags=["Deliveries & QR Verification"])


@router.post("", response_model=DeliveryOut, status_code=status.HTTP_201_CREATED)
def create_delivery(
    payload: DeliveryCreate,
    current_user: User = Depends(require_roles("ngo", "admin")),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    del_id = f"DEL-{uuid.uuid4().hex[:6].upper()}"
    delivery = Delivery(
        delivery_id=del_id,
        allocation_id=payload.allocation_id,
        transfer_id=payload.transfer_id,
        donation_id=payload.donation_id,
        source_org_id=payload.source_org_id,
        target_org_id=payload.target_org_id,
        volunteer_id=payload.volunteer_id,
        category=payload.category,
        quantity=payload.quantity,
        pickup_location=payload.pickup_location,
        dropoff_location=payload.dropoff_location,
        status="Assigned" if payload.volunteer_id else "Pending Assignment",
        notes=payload.notes,
        timeline=[
            {
                "event": "Delivery Created",
                "status": "Assigned" if payload.volunteer_id else "Pending Assignment",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "actor_role": current_user.role,
                "note": payload.notes or "Scheduled for dispatch",
            }
        ],
        is_demo=settings.demo_mode,
    )
    db.add(delivery)
    record_audit_log(
        db,
        actor=current_user,
        action="DELIVERY_CREATED",
        entity_type="Delivery",
        entity_id=del_id,
    )
    db.commit()
    db.refresh(delivery)
    return delivery


@router.get("", response_model=List[DeliveryOut])
def list_deliveries(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Delivery)
    if status_filter:
        query = query.filter(Delivery.status == status_filter)
    items = query.order_by(Delivery.created_at.desc()).all()

    # Privacy-preserving delivery confirmation for donors: hide beneficiary/evidence internals
    if current_user.role == "donor":
        for d in items:
            d.evidence_url = None
            d.notes = "Confirmed humanitarian dispatch (beneficiary details protected)"
    return items


@router.patch("/{delivery_id}/status", response_model=DeliveryOut)
def update_delivery_status(
    delivery_id: str,
    payload: DeliveryStatusUpdate,
    current_user: User = Depends(require_roles("ngo", "volunteer", "beneficiary", "admin")),
    db: Session = Depends(get_db),
):
    delivery = db.query(Delivery).filter(Delivery.delivery_id == delivery_id).first()
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found.")

    # If a volunteer accepts an unassigned delivery, link their Volunteer record automatically
    if payload.status == "Assigned":
        if payload.volunteer_id:
            delivery.volunteer_id = payload.volunteer_id
        elif current_user.role == "volunteer":
            vol = db.query(Volunteer).filter(Volunteer.user_id == current_user.user_id).first()
            if vol:
                delivery.volunteer_id = vol.volunteer_id
                vol.availability_status = "on_delivery"

    delivery.status = payload.status
    if payload.evidence_url:
        delivery.evidence_url = payload.evidence_url
    if payload.notes:
        delivery.notes = payload.notes
    if payload.status == "Delivered":
        delivery.beneficiary_confirmed = True

    tl = list(delivery.timeline or [])
    tl.append(
        {
            "event": f"Status -> {payload.status}",
            "status": payload.status,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "actor_role": current_user.role,
            "note": payload.notes or f"Updated by {current_user.full_name}",
        }
    )
    delivery.timeline = tl

    record_audit_log(
        db,
        actor=current_user,
        action="DELIVERY_STATUS_UPDATED",
        entity_type="Delivery",
        entity_id=delivery.delivery_id,
        details={"status": payload.status},
    )
    db.commit()
    db.refresh(delivery)
    return delivery


@router.post("/{delivery_id}/upload-evidence")
async def upload_delivery_evidence(
    delivery_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles("volunteer", "ngo", "admin")),
    db: Session = Depends(get_db),
):
    delivery = db.query(Delivery).filter(Delivery.delivery_id == delivery_id).first()
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found.")

    content = await file.read()
    try:
        evidence_url = save_uploaded_evidence(file.filename or "evidence.jpg", content, folder="evidence")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    delivery.evidence_url = evidence_url
    record_audit_log(
        db,
        actor=current_user,
        action="DELIVERY_EVIDENCE_UPLOADED",
        entity_type="Delivery",
        entity_id=delivery.delivery_id,
        details={"evidence_url": evidence_url},
    )
    db.commit()
    return {"delivery_id": delivery.delivery_id, "evidence_url": evidence_url}


@router.post("/{delivery_id}/generate-qr", response_model=QRGenerateResponse)
def generate_qr_code(
    delivery_id: str,
    payload: QRGenerateRequest = QRGenerateRequest(),
    current_user: User = Depends(require_roles("ngo", "volunteer", "admin")),
    db: Session = Depends(get_db),
):
    """Generate a single-use, HMAC-signed expiring QR verification token for this delivery."""
    delivery = db.query(Delivery).filter(Delivery.delivery_id == delivery_id).first()
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found.")

    res = generate_delivery_qr(db, delivery=delivery, step_type=payload.step_type, issued_by=current_user)
    return QRGenerateResponse(**res)


@router.post("/verify-qr", response_model=QRVerifyResponse)
def verify_qr_code(
    payload: QRVerifyRequest,
    current_user: User = Depends(require_roles("ngo", "volunteer", "beneficiary", "admin")),
    db: Session = Depends(get_db),
):
    """Verify a scanned QR token once; blocks expired, forged, or replayed tokens."""
    try:
        res = verify_delivery_qr(
            db,
            qr_payload=payload.qr_payload,
            actor=current_user,
            evidence_url=payload.evidence_url,
            notes=payload.notes,
        )
        return QRVerifyResponse(**res)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        msg = str(exc)
        code = status.HTTP_409_CONFLICT if "Duplicate" in msg or "already been used" in msg else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=code, detail=msg) from exc

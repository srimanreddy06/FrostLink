"""Last-mile Delivery tracking and QR-based verification endpoints."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status

from app.config.settings import get_settings
from app.integrations.cloudinary_storage import save_uploaded_media
from app.middleware.security import get_current_user, require_roles
from app.repositories.base import FrostLinkStore
from app.repositories.factory import get_store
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
    current_user: Dict[str, Any] = Depends(require_roles("ngo", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    settings = get_settings()
    del_id = f"DEL-{uuid.uuid4().hex[:6].upper()}"
    delivery = store.create_delivery(
        {
            "delivery_id": del_id,
            "allocation_id": payload.allocation_id,
            "transfer_id": payload.transfer_id,
            "donation_id": payload.donation_id,
            "source_org_id": payload.source_org_id,
            "target_org_id": payload.target_org_id,
            "volunteer_id": payload.volunteer_id,
            "category": payload.category,
            "quantity": payload.quantity,
            "pickup_location": payload.pickup_location,
            "dropoff_location": payload.dropoff_location,
            "status": "Assigned" if payload.volunteer_id else "Pending Assignment",
            "beneficiary_confirmed": False,
            "notes": payload.notes,
            "timeline": [
                {
                    "event": "Delivery Created",
                    "status": "Assigned" if payload.volunteer_id else "Pending Assignment",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "actor_role": current_user["role"],
                    "note": payload.notes or "Scheduled for dispatch",
                }
            ],
            "is_demo": settings.demo_mode,
        }
    )
    record_audit_log(
        store,
        actor=current_user,
        action="DELIVERY_CREATED",
        entity_type="Delivery",
        entity_id=del_id,
    )
    return delivery


@router.get("", response_model=List[DeliveryOut])
def list_deliveries(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    items = store.list_deliveries(status=status_filter)
    if current_user["role"] == "donor":
        for d in items:
            d["evidence_url"] = None
            d["notes"] = "Confirmed humanitarian dispatch (beneficiary details protected)"
    return items


@router.patch("/{delivery_id}/status", response_model=DeliveryOut)
def update_delivery_status(
    delivery_id: str,
    payload: DeliveryStatusUpdate,
    current_user: Dict[str, Any] = Depends(require_roles("ngo", "volunteer", "beneficiary", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    delivery = store.get_delivery(delivery_id)
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found.")

    updates: Dict[str, Any] = {"status": payload.status}
    if payload.status == "Assigned":
        if payload.volunteer_id:
            updates["volunteer_id"] = payload.volunteer_id
        elif current_user["role"] == "volunteer":
            vol = store.get_volunteer_by_user(current_user["user_id"])
            if vol:
                updates["volunteer_id"] = vol["volunteer_id"]
                store.update_volunteer(vol["volunteer_id"], {"availability_status": "on_delivery"})

    if payload.evidence_url:
        updates["evidence_url"] = payload.evidence_url
    if payload.notes:
        updates["notes"] = payload.notes
    if payload.status == "Delivered":
        updates["beneficiary_confirmed"] = True

    tl = list(delivery.get("timeline") or [])
    tl.append(
        {
            "event": f"Status -> {payload.status}",
            "status": payload.status,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "actor_role": current_user["role"],
            "note": payload.notes or f"Updated by {current_user['full_name']}",
        }
    )
    updates["timeline"] = tl

    updated = store.update_delivery(delivery_id, updates) or delivery
    record_audit_log(
        store,
        actor=current_user,
        action="DELIVERY_STATUS_UPDATED",
        entity_type="Delivery",
        entity_id=delivery_id,
        details={"status": payload.status},
    )
    return updated


@router.post("/{delivery_id}/upload-evidence")
async def upload_delivery_evidence(
    delivery_id: str,
    file: UploadFile = File(...),
    current_user: Dict[str, Any] = Depends(require_roles("volunteer", "ngo", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    delivery = store.get_delivery(delivery_id)
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found.")

    content = await file.read()
    try:
        evidence_url = save_uploaded_media(file.filename or "evidence.jpg", content, folder="evidence", private=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    store.update_delivery(delivery_id, {"evidence_url": evidence_url})
    record_audit_log(
        store,
        actor=current_user,
        action="DELIVERY_EVIDENCE_UPLOADED",
        entity_type="Delivery",
        entity_id=delivery_id,
        details={"evidence_url": evidence_url},
    )
    return {"delivery_id": delivery_id, "evidence_url": evidence_url}


@router.post("/{delivery_id}/generate-qr", response_model=QRGenerateResponse)
def generate_qr_code(
    delivery_id: str,
    payload: QRGenerateRequest = QRGenerateRequest(),
    current_user: Dict[str, Any] = Depends(require_roles("ngo", "volunteer", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    delivery = store.get_delivery(delivery_id)
    if not delivery:
        raise HTTPException(status_code=404, detail="Delivery not found.")

    res = generate_delivery_qr(store, delivery=delivery, step_type=payload.step_type, issued_by=current_user)
    return QRGenerateResponse(**res)


@router.post("/verify-qr", response_model=QRVerifyResponse)
def verify_qr_code(
    payload: QRVerifyRequest,
    current_user: Dict[str, Any] = Depends(require_roles("ngo", "volunteer", "beneficiary", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    try:
        res = verify_delivery_qr(
            store,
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

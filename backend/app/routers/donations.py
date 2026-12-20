"""Smart Donation Hub endpoints including AI image classification and lifecycle transitions."""

from typing import Any, Dict, List, Optional
import uuid
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status

from app.config.settings import get_settings
from app.integrations.cloudinary_storage import save_uploaded_media
from app.integrations.gemini_ai import classify_donation_image
from app.middleware.security import get_current_user, require_roles
from app.repositories.base import FrostLinkStore
from app.repositories.factory import get_store
from app.schemas.schemas import (
    DonationCreate,
    DonationOut,
    DonationStatusUpdate,
    ImageClassifyRequest,
    ImageClassifyResponse,
)
from app.services.audit_service import create_notification, record_audit_log

router = APIRouter(prefix="/donations", tags=["Donations"])


@router.post("/classify-image", response_model=ImageClassifyResponse)
def classify_image_endpoint(
    payload: ImageClassifyRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Suggest donation category via Amazon Rekognition (or clearly labeled Demo Mode adapter)."""
    try:
        result = classify_donation_image(
            filename=payload.filename,
            image_base64=payload.image_base64,
            hint=payload.hint,
        )
        return ImageClassifyResponse(**result)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post("/upload-image")
async def upload_donation_image(
    file: UploadFile = File(...),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Upload a donation photograph safely (Cloudinary in production, local validated storage in Demo mode)."""
    content = await file.read()
    try:
        url = save_uploaded_media(file.filename or "donation.jpg", content, folder="donations", private=False)
        return {"image_url": url}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post("", response_model=DonationOut, status_code=status.HTTP_201_CREATED)
def create_donation(
    payload: DonationCreate,
    current_user: Dict[str, Any] = Depends(require_roles("donor", "ngo", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    """Create a new winter relief donation with unique ID and initial 'Submitted' status."""
    settings = get_settings()
    target_org_id = payload.target_org_id
    if not target_org_id:
        orgs = store.list_organisations(org_type="ngo", area_code=payload.area_code)
        if not orgs:
            orgs = store.list_organisations(org_type="ngo")
        target_org_id = orgs[0]["org_id"] if orgs else None

    donation_id = f"DON-{uuid.uuid4().hex[:6].upper()}"
    donation = store.create_donation(
        {
            "donation_id": donation_id,
            "donor_id": current_user["user_id"],
            "target_org_id": target_org_id,
            "title": payload.title.strip(),
            "category": payload.category,
            "ai_suggested_category": payload.ai_suggested_category,
            "ai_confidence": payload.ai_confidence,
            "quantity": payload.quantity,
            "condition": payload.condition,
            "description": payload.description,
            "image_url": payload.image_url,
            "pickup_location": payload.pickup_location,
            "area_code": payload.area_code,
            "availability_date": payload.availability_date,
            "expiry_date": payload.expiry_date,
            "scheduled_collection_at": payload.scheduled_collection_at,
            "status": "Collection Scheduled" if payload.scheduled_collection_at else "Submitted",
            "is_demo": settings.demo_mode,
        }
    )

    create_notification(
        store,
        role_target="ngo",
        title=f"New Donation Submitted: {donation['title']}",
        message=f"{donation['quantity']} {donation['category']} offered in {donation['area_code']} (ID: {donation_id}).",
        category="donation",
        severity="info",
        related_entity_id=donation_id,
    )
    record_audit_log(
        store,
        actor=current_user,
        action="DONATION_CREATED",
        entity_type="Donation",
        entity_id=donation_id,
        details={"category": donation["category"], "quantity": donation["quantity"]},
    )
    return donation


@router.get("", response_model=List[DonationOut])
def list_donations(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    category: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    """List donations scoped appropriately to the caller's role."""
    donor_id = current_user["user_id"] if current_user["role"] == "donor" else None
    target_org_id = current_user.get("org_id") if current_user["role"] == "ngo" else None
    return store.list_donations(
        donor_id=donor_id,
        target_org_id=target_org_id,
        status=status_filter,
        category=category,
    )


@router.get("/{donation_id}", response_model=DonationOut)
def get_donation(
    donation_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    donation = store.get_donation(donation_id)
    if not donation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation not found.")
    if current_user["role"] == "donor" and donation["donor_id"] != current_user["user_id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot view another donor's record.")
    return donation


@router.patch("/{donation_id}/status", response_model=DonationOut)
def update_donation_status(
    donation_id: str,
    payload: DonationStatusUpdate,
    current_user: Dict[str, Any] = Depends(require_roles("ngo", "volunteer", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    """Advance donation lifecycle and automatically induct stock when marked 'In Inventory'."""
    donation = store.get_donation(donation_id)
    if not donation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation not found.")

    previous_status = donation["status"]
    updates: Dict[str, Any] = {"status": payload.status}
    if payload.target_org_id:
        updates["target_org_id"] = payload.target_org_id
    if payload.scheduled_collection_at:
        updates["scheduled_collection_at"] = payload.scheduled_collection_at
    if payload.rejection_reason:
        updates["rejection_reason"] = payload.rejection_reason

    updated = store.update_donation(donation_id, updates) or donation

    if payload.status == "In Inventory" and previous_status != "In Inventory":
        existing_inv = store.get_inventory_by_source_donation(donation_id)
        if not existing_inv:
            org_id = updated.get("target_org_id") or current_user.get("org_id") or "ORG-AREA-C"
            org = store.get_organisation(org_id)
            store.create_inventory(
                {
                    "inventory_id": f"INV-{uuid.uuid4().hex[:6].upper()}",
                    "org_id": org_id,
                    "source_donation_id": donation_id,
                    "item_name": updated["title"],
                    "category": updated["category"],
                    "quantity_total": int(updated["quantity"]),
                    "quantity_available": int(updated["quantity"]),
                    "quantity_reserved": 0,
                    "safety_stock": int(org["safety_stock_units"]) if org else 50,
                    "condition": updated["condition"],
                    "expiry_date": updated.get("expiry_date"),
                    "status": "available",
                    "version": 1,
                    "is_demo": bool(updated.get("is_demo", False)),
                }
            )

    create_notification(
        store,
        user_id=updated["donor_id"],
        title=f"Donation {donation_id}: {payload.status}",
        message=f"Your donation '{updated['title']}' updated from '{previous_status}' to '{payload.status}'.",
        category="donation",
        severity="info",
        related_entity_id=donation_id,
    )
    record_audit_log(
        store,
        actor=current_user,
        action="DONATION_STATUS_UPDATED",
        entity_type="Donation",
        entity_id=donation_id,
        details={"from": previous_status, "to": payload.status},
    )
    return updated

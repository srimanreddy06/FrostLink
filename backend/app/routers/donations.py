"""Smart Donation Hub endpoints including AI image classification and lifecycle transitions."""

from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.config.database import get_db
from app.config.settings import get_settings
from app.integrations.aws_adapters import classify_donation_image, save_uploaded_evidence
from app.middleware.security import get_current_user, require_roles
from app.models.entities import Donation, Inventory, Organisation, User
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
    current_user: User = Depends(get_current_user),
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
    current_user: User = Depends(get_current_user),
):
    """Upload a donation photograph safely (S3 in AWS mode, local validated storage in Demo mode)."""
    content = await file.read()
    try:
        url = save_uploaded_evidence(file.filename or "donation.jpg", content, folder="donations")
        return {"image_url": url}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post("", response_model=DonationOut, status_code=status.HTTP_201_CREATED)
def create_donation(
    payload: DonationCreate,
    current_user: User = Depends(require_roles("donor", "ngo", "admin")),
    db: Session = Depends(get_db),
):
    """Create a new winter relief donation with unique ID and initial 'Submitted' status."""
    settings = get_settings()
    target_org_id = payload.target_org_id
    if not target_org_id:
        default_org = (
            db.query(Organisation)
            .filter(Organisation.area_code == payload.area_code, Organisation.org_type == "ngo")
            .first()
        )
        if not default_org:
            default_org = db.query(Organisation).filter(Organisation.org_type == "ngo").first()
        target_org_id = default_org.org_id if default_org else None

    donation_id = f"DON-{uuid.uuid4().hex[:6].upper()}"
    donation = Donation(
        donation_id=donation_id,
        donor_id=current_user.user_id,
        target_org_id=target_org_id,
        title=payload.title.strip(),
        category=payload.category,
        ai_suggested_category=payload.ai_suggested_category,
        ai_confidence=payload.ai_confidence,
        quantity=payload.quantity,
        condition=payload.condition,
        description=payload.description,
        image_url=payload.image_url,
        pickup_location=payload.pickup_location,
        area_code=payload.area_code,
        availability_date=payload.availability_date,
        expiry_date=payload.expiry_date,
        scheduled_collection_at=payload.scheduled_collection_at,
        status="Collection Scheduled" if payload.scheduled_collection_at else "Submitted",
        is_demo=settings.demo_mode,
    )
    db.add(donation)

    create_notification(
        db,
        role_target="ngo",
        title=f"New Donation Submitted: {donation.title}",
        message=f"{donation.quantity} {donation.category} offered in {donation.area_code} (ID: {donation_id}).",
        category="donation",
        severity="info",
        related_entity_id=donation_id,
    )
    record_audit_log(
        db,
        actor=current_user,
        action="DONATION_CREATED",
        entity_type="Donation",
        entity_id=donation_id,
        details={"category": donation.category, "quantity": donation.quantity},
    )
    db.commit()
    db.refresh(donation)
    return donation


@router.get("", response_model=List[DonationOut])
def list_donations(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    category: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List donations scoped appropriately to the caller's role."""
    query = db.query(Donation)
    if current_user.role == "donor":
        query = query.filter(Donation.donor_id == current_user.user_id)
    elif current_user.role == "ngo" and current_user.org_id:
        query = query.filter(
            (Donation.target_org_id == current_user.org_id) | (Donation.target_org_id.is_(None))
        )

    if status_filter:
        query = query.filter(Donation.status == status_filter)
    if category:
        query = query.filter(Donation.category == category)

    return query.order_by(Donation.created_at.desc()).all()


@router.get("/{donation_id}", response_model=DonationOut)
def get_donation(
    donation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve a single donation's tracking details."""
    donation = db.query(Donation).filter(Donation.donation_id == donation_id).first()
    if not donation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation not found.")
    if current_user.role == "donor" and donation.donor_id != current_user.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot view another donor's record.")
    return donation


@router.patch("/{donation_id}/status", response_model=DonationOut)
def update_donation_status(
    donation_id: str,
    payload: DonationStatusUpdate,
    current_user: User = Depends(require_roles("ngo", "volunteer", "admin")),
    db: Session = Depends(get_db),
):
    """Advance donation lifecycle and automatically induct stock when marked 'In Inventory'."""
    donation = db.query(Donation).filter(Donation.donation_id == donation_id).first()
    if not donation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Donation not found.")

    previous_status = donation.status
    donation.status = payload.status
    if payload.target_org_id:
        donation.target_org_id = payload.target_org_id
    if payload.scheduled_collection_at:
        donation.scheduled_collection_at = payload.scheduled_collection_at
    if payload.rejection_reason:
        donation.rejection_reason = payload.rejection_reason

    # When received into NGO inventory, create an Inventory batch automatically (idempotent per donation_id)
    if payload.status == "In Inventory" and previous_status != "In Inventory":
        existing_inv = db.query(Inventory).filter(Inventory.source_donation_id == donation.donation_id).first()
        if not existing_inv:
            org_id = donation.target_org_id or current_user.org_id or "ORG-AREA-C"
            org = db.query(Organisation).filter(Organisation.org_id == org_id).first()
            db.add(
                Inventory(
                    inventory_id=f"INV-{uuid.uuid4().hex[:6].upper()}",
                    org_id=org_id,
                    source_donation_id=donation.donation_id,
                    item_name=donation.title,
                    category=donation.category,
                    quantity_total=donation.quantity,
                    quantity_available=donation.quantity,
                    quantity_reserved=0,
                    safety_stock=org.safety_stock_units if org else 50,
                    condition=donation.condition,
                    expiry_date=donation.expiry_date,
                    status="available",
                    is_demo=donation.is_demo,
                )
            )

    create_notification(
        db,
        user_id=donation.donor_id,
        title=f"Donation {donation.donation_id}: {payload.status}",
        message=f"Your donation '{donation.title}' updated from '{previous_status}' to '{payload.status}'.",
        category="donation",
        severity="info",
        related_entity_id=donation.donation_id,
    )
    record_audit_log(
        db,
        actor=current_user,
        action="DONATION_STATUS_UPDATED",
        entity_type="Donation",
        entity_id=donation.donation_id,
        details={"from": previous_status, "to": payload.status},
    )
    db.commit()
    db.refresh(donation)
    return donation

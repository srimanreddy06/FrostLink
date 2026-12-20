"""NGO-to-NGO Resource Exchange transfer workflow endpoints."""

from datetime import datetime, timezone
from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.algorithms.aid_sync import (
    detect_surplus_and_shortages,
    haversine_km,
    reserve_inventory_atomic,
)
from app.config.database import get_db
from app.config.settings import get_settings
from app.middleware.security import get_current_user, require_roles
from app.models.entities import Delivery, Inventory, Organisation, ReliefRequest, ResourceTransfer, User
from app.schemas.schemas import TransferCreate, TransferOut
from app.services.audit_service import create_notification, record_audit_log

router = APIRouter(prefix="/transfers", tags=["NGO Resource Transfers"])


def _enrich_transfers(items: List[ResourceTransfer], db: Session) -> List[TransferOut]:
    orgs = {o.org_id: o for o in db.query(Organisation).all()}
    out: List[TransferOut] = []
    for t in items:
        src = orgs.get(t.source_org_id)
        tgt = orgs.get(t.target_org_id)
        out.append(
            TransferOut(
                transfer_id=t.transfer_id,
                source_org_id=t.source_org_id,
                source_org_name=src.name if src else t.source_org_id,
                target_org_id=t.target_org_id,
                target_org_name=tgt.name if tgt else t.target_org_id,
                inventory_id=t.inventory_id,
                category=t.category,
                quantity=t.quantity,
                matching_score=t.matching_score,
                estimated_distance_km=t.estimated_distance_km,
                reason=t.reason,
                status=t.status,
                requested_by=t.requested_by,
                approved_by=t.approved_by,
                is_demo=t.is_demo,
                created_at=t.created_at,
                updated_at=t.updated_at,
            )
        )
    return out


@router.get("/recommended")
def get_recommended_transfers(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return live AidSync inter-NGO transfer recommendations respecting safety stock."""
    return detect_surplus_and_shortages(db)


@router.post("", response_model=TransferOut, status_code=status.HTTP_201_CREATED)
def create_transfer(
    payload: TransferCreate,
    current_user: User = Depends(require_roles("ngo", "admin")),
    db: Session = Depends(get_db),
):
    """Request an inter-NGO resource transfer while enforcing source NGO safety stock limits."""
    if payload.source_org_id == payload.target_org_id:
        raise HTTPException(status_code=400, detail="Source and target organisations must differ.")

    src_org = db.query(Organisation).filter(Organisation.org_id == payload.source_org_id).first()
    tgt_org = db.query(Organisation).filter(Organisation.org_id == payload.target_org_id).first()
    inv = db.query(Inventory).filter(Inventory.inventory_id == payload.inventory_id).first()
    if not src_org or not tgt_org or not inv:
        raise HTTPException(status_code=404, detail="Organisation or inventory batch not found.")
    if inv.org_id != payload.source_org_id:
        raise HTTPException(status_code=400, detail="Inventory batch does not belong to source NGO.")

    max_transferable = max(0, inv.quantity_available - inv.safety_stock)
    if payload.quantity > max_transferable:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Transfer of {payload.quantity} units violates safety stock ({inv.safety_stock}). "
                f"Maximum transferable surplus is {max_transferable} units."
            ),
        )

    dist = haversine_km(src_org.latitude, src_org.longitude, tgt_org.latitude, tgt_org.longitude)
    settings = get_settings()
    transfer = ResourceTransfer(
        transfer_id=f"TRF-{uuid.uuid4().hex[:6].upper()}",
        source_org_id=payload.source_org_id,
        target_org_id=payload.target_org_id,
        inventory_id=payload.inventory_id,
        category=inv.category,
        quantity=payload.quantity,
        matching_score=round(max(50.0, 96.0 - dist * 0.05), 1),
        estimated_distance_km=dist,
        reason=payload.reason,
        status="Requested",
        requested_by=current_user.user_id,
        is_demo=settings.demo_mode,
    )
    db.add(transfer)

    create_notification(
        db,
        role_target="ngo",
        title=f"Inter-NGO Transfer Requested ({transfer.transfer_id})",
        message=f"Request to transfer {transfer.quantity} {transfer.category} from {src_org.name} to {tgt_org.name}.",
        category="transfer",
        severity="info",
        related_entity_id=transfer.transfer_id,
    )
    record_audit_log(
        db,
        actor=current_user,
        action="TRANSFER_REQUESTED",
        entity_type="ResourceTransfer",
        entity_id=transfer.transfer_id,
        details={"quantity": transfer.quantity, "source": src_org.org_id, "target": tgt_org.org_id},
    )
    db.commit()
    db.refresh(transfer)
    return _enrich_transfers([transfer], db)[0]


@router.get("", response_model=List[TransferOut])
def list_transfers(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(ResourceTransfer)
    if status_filter:
        query = query.filter(ResourceTransfer.status == status_filter)
    items = query.order_by(ResourceTransfer.created_at.desc()).all()
    return _enrich_transfers(items, db)


@router.patch("/{transfer_id}/approve", response_model=TransferOut)
def approve_transfer(
    transfer_id: str,
    current_user: User = Depends(require_roles("ngo", "admin")),
    db: Session = Depends(get_db),
):
    """Approve transfer, enforce safety stock, atomically reserve stock, and create volunteer Delivery."""
    trf = db.query(ResourceTransfer).filter(ResourceTransfer.transfer_id == transfer_id).first()
    if not trf:
        raise HTTPException(status_code=404, detail="Transfer not found.")
    if trf.status not in ("Recommended", "Requested"):
        raise HTTPException(status_code=409, detail=f"Transfer is already '{trf.status}'.")

    inv = db.query(Inventory).filter(Inventory.inventory_id == trf.inventory_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Source inventory not found.")
    max_transferable = max(0, inv.quantity_available - inv.safety_stock)
    if trf.quantity > max_transferable:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot approve: exceeds source safety stock ({inv.safety_stock}). Max transferable: {max_transferable}.",
        )

    try:
        reserve_inventory_atomic(db, trf.inventory_id, trf.quantity)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    trf.status = "Reserved"
    trf.approved_by = current_user.user_id

    src_org = db.query(Organisation).filter(Organisation.org_id == trf.source_org_id).first()
    tgt_org = db.query(Organisation).filter(Organisation.org_id == trf.target_org_id).first()

    # Create delivery assignment if not already present
    existing_del = db.query(Delivery).filter(Delivery.transfer_id == trf.transfer_id).first()
    if not existing_del:
        del_id = f"DEL-{uuid.uuid4().hex[:6].upper()}"
        db.add(
            Delivery(
                delivery_id=del_id,
                transfer_id=trf.transfer_id,
                source_org_id=trf.source_org_id,
                target_org_id=trf.target_org_id,
                category=trf.category,
                quantity=trf.quantity,
                pickup_location=src_org.name if src_org else trf.source_org_id,
                dropoff_location=tgt_org.name if tgt_org else trf.target_org_id,
                status="Pending Assignment",
                notes=f"NGO-to-NGO Transfer {trf.transfer_id}",
                timeline=[
                    {
                        "event": "Transfer Approved & Inventory Reserved",
                        "status": "Pending Assignment",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "actor_role": current_user.role,
                        "note": f"Reserved {trf.quantity} {trf.category}",
                    }
                ],
                is_demo=trf.is_demo,
            )
        )
        create_notification(
            db,
            role_target="volunteer",
            title=f"Transfer Ready for Pickup: {trf.quantity} {trf.category}",
            message=f"{src_org.name if src_org else trf.source_org_id} -> {tgt_org.name if tgt_org else trf.target_org_id} ({del_id}).",
            category="delivery",
            severity="info",
            related_entity_id=del_id,
        )

    record_audit_log(
        db,
        actor=current_user,
        action="TRANSFER_APPROVED_RESERVED",
        entity_type="ResourceTransfer",
        entity_id=trf.transfer_id,
        details={"quantity": trf.quantity},
    )
    db.commit()
    db.refresh(trf)
    return _enrich_transfers([trf], db)[0]


@router.patch("/{transfer_id}/dispatch", response_model=TransferOut)
def dispatch_transfer(
    transfer_id: str,
    current_user: User = Depends(require_roles("ngo", "volunteer", "admin")),
    db: Session = Depends(get_db),
):
    trf = db.query(ResourceTransfer).filter(ResourceTransfer.transfer_id == transfer_id).first()
    if not trf:
        raise HTTPException(status_code=404, detail="Transfer not found.")
    if trf.status not in ("Approved", "Reserved"):
        raise HTTPException(status_code=409, detail=f"Transfer must be Reserved/Approved before dispatch (current: {trf.status}).")

    trf.status = "In Transit"
    delivery = db.query(Delivery).filter(Delivery.transfer_id == trf.transfer_id).first()
    if delivery:
        delivery.status = "In Transit"
        tl = list(delivery.timeline or [])
        tl.append(
            {
                "event": "Transfer Dispatched",
                "status": "In Transit",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "actor_role": current_user.role,
                "note": "Shipment departed source hub.",
            }
        )
        delivery.timeline = tl

    record_audit_log(
        db,
        actor=current_user,
        action="TRANSFER_DISPATCHED",
        entity_type="ResourceTransfer",
        entity_id=trf.transfer_id,
    )
    db.commit()
    db.refresh(trf)
    return _enrich_transfers([trf], db)[0]


@router.patch("/{transfer_id}/receive", response_model=TransferOut)
def receive_transfer(
    transfer_id: str,
    current_user: User = Depends(require_roles("ngo", "beneficiary", "admin")),
    db: Session = Depends(get_db),
):
    """Confirm receipt of an NGO transfer and automatically update target inventory and unmet demand."""
    trf = db.query(ResourceTransfer).filter(ResourceTransfer.transfer_id == transfer_id).first()
    if not trf:
        raise HTTPException(status_code=404, detail="Transfer not found.")
    if trf.status == "Received":
        raise HTTPException(status_code=409, detail="Transfer already marked as Received.")
    if trf.status not in ("Reserved", "In Transit", "Approved"):
        raise HTTPException(status_code=409, detail=f"Cannot receive transfer in status '{trf.status}'.")

    src_inv = db.query(Inventory).filter(Inventory.inventory_id == trf.inventory_id).first()
    if src_inv:
        src_inv.quantity_reserved = max(0, src_inv.quantity_reserved - trf.quantity)
        src_inv.quantity_total = max(0, src_inv.quantity_total - trf.quantity)

    dest_inv = (
        db.query(Inventory)
        .filter(
            Inventory.org_id == trf.target_org_id,
            Inventory.category == trf.category,
            Inventory.status == "available",
        )
        .first()
    )
    if dest_inv:
        dest_inv.quantity_total += trf.quantity
        dest_inv.quantity_available += trf.quantity
        dest_inv.version += 1
    else:
        tgt_org = db.query(Organisation).filter(Organisation.org_id == trf.target_org_id).first()
        db.add(
            Inventory(
                inventory_id=f"INV-{uuid.uuid4().hex[:6].upper()}",
                org_id=trf.target_org_id,
                item_name=f"Transferred {trf.category}",
                category=trf.category,
                quantity_total=trf.quantity,
                quantity_available=trf.quantity,
                quantity_reserved=0,
                safety_stock=tgt_org.safety_stock_units if tgt_org else 50,
                condition="New",
                status="available",
                is_demo=trf.is_demo,
            )
        )

    # Reduce unmet demand on target NGO relief requests
    target_reqs = (
        db.query(ReliefRequest)
        .filter(
            ReliefRequest.org_id == trf.target_org_id,
            ReliefRequest.category == trf.category,
            ReliefRequest.status.in_(["Verified", "Partially Fulfilled", "Pending"]),
        )
        .order_by(ReliefRequest.urgency_score.desc())
        .all()
    )
    remaining = trf.quantity
    for req in target_reqs:
        if remaining <= 0:
            break
        unmet = max(0, req.required_quantity - (req.available_supplies + req.fulfilled_quantity))
        if unmet > 0:
            applied = min(unmet, remaining)
            req.fulfilled_quantity += applied
            remaining -= applied
            req.status = (
                "Fulfilled"
                if (req.fulfilled_quantity + req.available_supplies >= req.required_quantity)
                else "Partially Fulfilled"
            )

    trf.status = "Received"
    delivery = db.query(Delivery).filter(Delivery.transfer_id == trf.transfer_id).first()
    if delivery and delivery.status != "Delivered":
        delivery.status = "Delivered"
        delivery.beneficiary_confirmed = True
        tl = list(delivery.timeline or [])
        tl.append(
            {
                "event": "Received by Destination NGO",
                "status": "Delivered",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "actor_role": current_user.role,
                "note": "Inventory & relief demand reconciled automatically.",
            }
        )
        delivery.timeline = tl

    record_audit_log(
        db,
        actor=current_user,
        action="TRANSFER_RECEIVED",
        entity_type="ResourceTransfer",
        entity_id=trf.transfer_id,
        details={"quantity": trf.quantity, "target_org": trf.target_org_id},
    )
    db.commit()
    db.refresh(trf)
    return _enrich_transfers([trf], db)[0]

"""QR code generation and single-use HMAC-signed verification token service."""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import io
import json
import uuid
import qrcode
from sqlalchemy.orm import Session

from app.config.settings import get_settings
from app.models.entities import (
    Allocation,
    Delivery,
    Donation,
    Inventory,
    Organisation,
    QRVerificationToken,
    ReliefRequest,
    ResourceTransfer,
    User,
    Volunteer,
)
from app.services.audit_service import create_notification, record_audit_log


def _sign_token(token_id: str, delivery_id: str, step_type: str, exp_ts: int) -> str:
    settings = get_settings()
    msg = f"{token_id}:{delivery_id}:{step_type}:{exp_ts}".encode("utf-8")
    return hmac.new(settings.qr_token_secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def _hash_payload(raw_payload: str) -> str:
    return hashlib.sha256(raw_payload.encode("utf-8")).hexdigest()


def generate_delivery_qr(
    db: Session,
    *,
    delivery: Delivery,
    step_type: str,
    issued_by: User,
) -> dict:
    """Generate a server-signed, expiring QR verification token and base64 PNG."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(hours=settings.qr_token_ttl_hours)
    exp_ts = int(expires_at.timestamp())
    token_id = f"QRT-{uuid.uuid4().hex[:10].upper()}"
    sig = _sign_token(token_id, delivery.delivery_id, step_type, exp_ts)

    payload_obj = {
        "token_id": token_id,
        "delivery_id": delivery.delivery_id,
        "step": step_type,
        "exp": exp_ts,
        "sig": sig,
    }
    qr_payload = json.dumps(payload_obj, separators=(",", ":"))
    token_hash = _hash_payload(qr_payload)

    token_row = QRVerificationToken(
        token_id=token_id,
        delivery_id=delivery.delivery_id,
        token_hash=token_hash,
        qr_payload=qr_payload,
        step_type=step_type,
        issued_by=issued_by.user_id,
        expires_at=expires_at,
        is_used=False,
    )
    db.add(token_row)

    img = qrcode.make(qr_payload)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    qr_b64 = base64.b64encode(buf.getvalue()).decode("utf-8")

    record_audit_log(
        db,
        actor=issued_by,
        action="QR_TOKEN_GENERATED",
        entity_type="Delivery",
        entity_id=delivery.delivery_id,
        details={"token_id": token_id, "step_type": step_type},
    )
    db.commit()

    return {
        "token_id": token_id,
        "delivery_id": delivery.delivery_id,
        "step_type": step_type,
        "qr_payload": qr_payload,
        "qr_image_base64": f"data:image/png;base64,{qr_b64}",
        "expires_at": expires_at,
    }


def verify_delivery_qr(
    db: Session,
    *,
    qr_payload: str,
    actor: User,
    evidence_url: str | None = None,
    notes: str | None = None,
) -> dict:
    """Validate signature, expiry, single-use replay guard, and reconcile inventory/delivery state."""
    try:
        parsed = json.loads(qr_payload)
        token_id = parsed["token_id"]
        delivery_id = parsed["delivery_id"]
        step_type = parsed["step"]
        exp_ts = int(parsed["exp"])
        sig = parsed["sig"]
    except Exception as exc:
        raise ValueError(f"Malformed QR verification payload: {exc}") from exc

    expected_sig = _sign_token(token_id, delivery_id, step_type, exp_ts)
    if not hmac.compare_digest(expected_sig, sig):
        raise ValueError("Invalid QR signature. Verification rejected.")

    now = datetime.now(timezone.utc)
    if now.timestamp() > exp_ts:
        raise ValueError("QR verification token has expired.")

    token_row = db.query(QRVerificationToken).filter(QRVerificationToken.token_id == token_id).first()
    if not token_row:
        raise ValueError("QR token record does not exist on server.")
    if token_row.is_used:
        raise ValueError("Duplicate confirmation blocked: this QR token has already been used.")

    delivery = db.query(Delivery).filter(Delivery.delivery_id == delivery_id).first()
    if not delivery:
        raise ValueError(f"Delivery {delivery_id} not found.")

    # Enforce role boundaries
    if step_type == "delivery" and actor.role not in ("ngo", "beneficiary", "volunteer", "admin"):
        raise PermissionError("User role not authorized to confirm delivery.")

    # Mark token consumed atomically
    updated = (
        db.query(QRVerificationToken)
        .filter(QRVerificationToken.token_id == token_id, QRVerificationToken.is_used == False)  # noqa: E712
        .update(
            {
                QRVerificationToken.is_used: True,
                QRVerificationToken.used_at: now,
                QRVerificationToken.used_by: actor.user_id,
            },
            synchronize_session=False,
        )
    )
    if updated != 1:
        db.rollback()
        raise ValueError("Duplicate confirmation blocked by concurrent verification guard.")

    step_status_map = {
        "pickup": "Picked Up",
        "dispatch": "In Transit",
        "delivery": "Delivered",
    }
    new_status = step_status_map.get(step_type, "Delivered")
    delivery.status = new_status
    if evidence_url:
        delivery.evidence_url = evidence_url
    if notes:
        delivery.notes = notes
    if step_type == "delivery":
        delivery.beneficiary_confirmed = True

    timeline = list(delivery.timeline or [])
    timeline.append(
        {
            "event": f"QR Verified ({step_type.title()})",
            "status": new_status,
            "timestamp": now.isoformat(),
            "actor_role": actor.role,
            "note": notes or f"Verified via QR token {token_id}",
        }
    )
    delivery.timeline = timeline

    # Reconcile downstream entities on final delivery confirmation
    if new_status == "Delivered":
        if delivery.volunteer_id:
            vol = db.query(Volunteer).filter(Volunteer.volunteer_id == delivery.volunteer_id).first()
            if vol:
                vol.completed_deliveries += 1
                vol.availability_status = "available"

        if delivery.allocation_id:
            alloc = db.query(Allocation).filter(Allocation.allocation_id == delivery.allocation_id).first()
            if alloc and alloc.status != "Delivered":
                alloc.status = "Delivered"
                qty = alloc.approved_quantity or alloc.recommended_quantity
                inv = db.query(Inventory).filter(Inventory.inventory_id == alloc.inventory_id).first()
                if inv:
                    inv.quantity_reserved = max(0, inv.quantity_reserved - qty)
                    inv.quantity_total = max(0, inv.quantity_total - qty)
                req = db.query(ReliefRequest).filter(ReliefRequest.request_id == alloc.request_id).first()
                if req:
                    req.fulfilled_quantity += qty
                    if req.fulfilled_quantity + req.available_supplies >= req.required_quantity:
                        req.status = "Fulfilled"
                    else:
                        req.status = "Partially Fulfilled"

        if delivery.transfer_id:
            trf = db.query(ResourceTransfer).filter(ResourceTransfer.transfer_id == delivery.transfer_id).first()
            if trf and trf.status != "Received":
                trf.status = "Received"
                src_inv = db.query(Inventory).filter(Inventory.inventory_id == trf.inventory_id).first()
                if src_inv:
                    src_inv.quantity_reserved = max(0, src_inv.quantity_reserved - trf.quantity)
                    src_inv.quantity_total = max(0, src_inv.quantity_total - trf.quantity)

                # Credit receiving NGO inventory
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
                    new_inv = Inventory(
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
                    db.add(new_inv)

                # Automatically reduce unmet demand on matching relief requests for target org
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
                remaining_credit = trf.quantity
                for req in target_reqs:
                    if remaining_credit <= 0:
                        break
                    unmet = max(0, req.required_quantity - (req.available_supplies + req.fulfilled_quantity))
                    if unmet > 0:
                        applied = min(unmet, remaining_credit)
                        req.fulfilled_quantity += applied
                        remaining_credit -= applied
                        if req.fulfilled_quantity + req.available_supplies >= req.required_quantity:
                            req.status = "Fulfilled"
                        else:
                            req.status = "Partially Fulfilled"

        if delivery.donation_id:
            don = db.query(Donation).filter(Donation.donation_id == delivery.donation_id).first()
            if don:
                don.status = "Delivered"
                create_notification(
                    db,
                    user_id=don.donor_id,
                    title="Donation Delivered",
                    message=f"Your donation '{don.title}' ({don.quantity} {don.category}) has been verified and delivered.",
                    category="delivery",
                    severity="info",
                    related_entity_id=delivery.delivery_id,
                )

    record_audit_log(
        db,
        actor=actor,
        action="QR_VERIFIED",
        entity_type="Delivery",
        entity_id=delivery.delivery_id,
        details={"token_id": token_id, "step_type": step_type, "new_status": new_status},
    )
    db.commit()

    return {
        "verified": True,
        "delivery_id": delivery.delivery_id,
        "step_type": step_type,
        "new_delivery_status": new_status,
        "verified_at": now,
        "message": f"QR verification succeeded. Delivery {delivery.delivery_id} is now '{new_status}'.",
    }

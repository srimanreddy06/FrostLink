"""QR code generation and single-use HMAC-signed verification token service."""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import io
import json
from typing import Any, Dict, Optional
import uuid
import qrcode

from app.config.settings import get_settings
from app.repositories.base import FrostLinkStore
from app.services.audit_service import create_notification, record_audit_log


def _sign_token(token_id: str, delivery_id: str, step_type: str, exp_ts: int) -> str:
    settings = get_settings()
    msg = f"{token_id}:{delivery_id}:{step_type}:{exp_ts}".encode("utf-8")
    return hmac.new(settings.qr_token_secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def _hash_payload(raw_payload: str) -> str:
    return hashlib.sha256(raw_payload.encode("utf-8")).hexdigest()


def generate_delivery_qr(
    store: FrostLinkStore,
    *,
    delivery: Dict[str, Any],
    step_type: str,
    issued_by: Dict[str, Any],
) -> Dict[str, Any]:
    """Generate a server-signed, expiring QR verification token and base64 PNG."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(hours=settings.qr_token_ttl_hours)
    exp_ts = int(expires_at.timestamp())
    token_id = f"QRT-{uuid.uuid4().hex[:10].upper()}"
    sig = _sign_token(token_id, delivery["delivery_id"], step_type, exp_ts)

    payload_obj = {
        "token_id": token_id,
        "delivery_id": delivery["delivery_id"],
        "step": step_type,
        "exp": exp_ts,
        "sig": sig,
    }
    qr_payload = json.dumps(payload_obj, separators=(",", ":"))
    token_hash = _hash_payload(qr_payload)

    store.create_qr_token(
        {
            "token_id": token_id,
            "delivery_id": delivery["delivery_id"],
            "token_hash": token_hash,
            "qr_payload": qr_payload,
            "step_type": step_type,
            "issued_by": issued_by["user_id"],
            "expires_at": expires_at.isoformat(),
            "expires_at_epoch": exp_ts,
            "is_used": False,
        }
    )

    img = qrcode.make(qr_payload)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    qr_b64 = base64.b64encode(buf.getvalue()).decode("utf-8")

    record_audit_log(
        store,
        actor=issued_by,
        action="QR_TOKEN_GENERATED",
        entity_type="Delivery",
        entity_id=delivery["delivery_id"],
        details={"token_id": token_id, "step_type": step_type},
    )

    return {
        "token_id": token_id,
        "delivery_id": delivery["delivery_id"],
        "step_type": step_type,
        "qr_payload": qr_payload,
        "qr_image_base64": f"data:image/png;base64,{qr_b64}",
        "expires_at": expires_at,
    }


def verify_delivery_qr(
    store: FrostLinkStore,
    *,
    qr_payload: str,
    actor: Dict[str, Any],
    evidence_url: Optional[str] = None,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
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

    token_row = store.get_qr_token(token_id)
    if not token_row:
        raise ValueError("QR token record does not exist on server.")
    if token_row.get("is_used"):
        raise ValueError("Duplicate confirmation blocked: this QR token has already been used.")

    delivery = store.get_delivery(delivery_id)
    if not delivery:
        raise ValueError(f"Delivery {delivery_id} not found.")

    if step_type == "delivery" and actor["role"] not in ("ngo", "beneficiary", "volunteer", "admin"):
        raise PermissionError("User role not authorized to confirm delivery.")

    # Atomic single-use token consumption
    store.consume_qr_token_atomic(token_id, now.isoformat(), actor["user_id"])

    step_status_map = {"pickup": "Picked Up", "dispatch": "In Transit", "delivery": "Delivered"}
    new_status = step_status_map.get(step_type, "Delivered")
    timeline = list(delivery.get("timeline") or [])
    timeline.append(
        {
            "event": f"QR Verified ({step_type.title()})",
            "status": new_status,
            "timestamp": now.isoformat(),
            "actor_role": actor["role"],
            "note": notes or f"Verified via QR token {token_id}",
        }
    )

    delivery_updates: Dict[str, Any] = {"status": new_status, "timeline": timeline}
    if evidence_url:
        delivery_updates["evidence_url"] = evidence_url
    if notes:
        delivery_updates["notes"] = notes
    if step_type == "delivery":
        delivery_updates["beneficiary_confirmed"] = True

    store.update_delivery(delivery_id, delivery_updates)

    if new_status == "Delivered":
        if delivery.get("volunteer_id"):
            vol = store.get_volunteer(delivery["volunteer_id"])
            if vol:
                store.update_volunteer(
                    vol["volunteer_id"],
                    {
                        "completed_deliveries": int(vol.get("completed_deliveries", 0)) + 1,
                        "availability_status": "available",
                    },
                )

        if delivery.get("allocation_id"):
            alloc = store.get_allocation(delivery["allocation_id"])
            if alloc and alloc.get("status") != "Delivered":
                store.update_allocation(alloc["allocation_id"], {"status": "Delivered"})
                qty = int(alloc.get("approved_quantity") or alloc.get("recommended_quantity") or 0)
                store.consume_reserved_inventory_atomic(alloc["inventory_id"], qty)
                req = store.get_request(alloc["request_id"])
                if req:
                    new_fulfilled = int(req.get("fulfilled_quantity", 0)) + qty
                    new_req_status = (
                        "Fulfilled"
                        if (new_fulfilled + int(req.get("available_supplies", 0)) >= int(req["required_quantity"]))
                        else "Partially Fulfilled"
                    )
                    store.update_request(
                        req["request_id"],
                        {"fulfilled_quantity": new_fulfilled, "status": new_req_status},
                    )

        if delivery.get("transfer_id"):
            trf = store.get_transfer(delivery["transfer_id"])
            if trf and trf.get("status") != "Received":
                store.update_transfer(trf["transfer_id"], {"status": "Received"})
                qty = int(trf["quantity"])
                store.consume_reserved_inventory_atomic(trf["inventory_id"], qty)

                dest_matches = [
                    i
                    for i in store.list_inventory(org_id=trf["target_org_id"], category=trf["category"], status="available")
                ]
                if dest_matches:
                    store.credit_inventory_atomic(dest_matches[0]["inventory_id"], qty)
                else:
                    tgt_org = store.get_organisation(trf["target_org_id"])
                    store.create_inventory(
                        {
                            "inventory_id": f"INV-{uuid.uuid4().hex[:6].upper()}",
                            "org_id": trf["target_org_id"],
                            "item_name": f"Transferred {trf['category']}",
                            "category": trf["category"],
                            "quantity_total": qty,
                            "quantity_available": qty,
                            "quantity_reserved": 0,
                            "safety_stock": int(tgt_org["safety_stock_units"]) if tgt_org else 50,
                            "condition": "New",
                            "status": "available",
                            "is_demo": bool(trf.get("is_demo", False)),
                        }
                    )

                target_reqs = store.list_requests(
                    org_id=trf["target_org_id"],
                    category=trf["category"],
                    status_in=["Verified", "Partially Fulfilled", "Pending"],
                )
                remaining_credit = qty
                for req in target_reqs:
                    if remaining_credit <= 0:
                        break
                    covered = int(req.get("available_supplies", 0)) + int(req.get("fulfilled_quantity", 0))
                    unmet = max(0, int(req["required_quantity"]) - covered)
                    if unmet > 0:
                        applied = min(unmet, remaining_credit)
                        new_fulfilled = int(req.get("fulfilled_quantity", 0)) + applied
                        remaining_credit -= applied
                        new_req_status = (
                            "Fulfilled"
                            if (new_fulfilled + int(req.get("available_supplies", 0)) >= int(req["required_quantity"]))
                            else "Partially Fulfilled"
                        )
                        store.update_request(
                            req["request_id"],
                            {"fulfilled_quantity": new_fulfilled, "status": new_req_status},
                        )

        if delivery.get("donation_id"):
            don = store.get_donation(delivery["donation_id"])
            if don:
                store.update_donation(don["donation_id"], {"status": "Delivered"})
                create_notification(
                    store,
                    user_id=don["donor_id"],
                    title="Donation Delivered",
                    message=f"Your donation '{don['title']}' ({don['quantity']} {don['category']}) has been verified and delivered.",
                    category="delivery",
                    severity="info",
                    related_entity_id=delivery_id,
                )

    record_audit_log(
        store,
        actor=actor,
        action="QR_VERIFIED",
        entity_type="Delivery",
        entity_id=delivery_id,
        details={"token_id": token_id, "step_type": step_type, "new_status": new_status},
    )

    return {
        "verified": True,
        "delivery_id": delivery_id,
        "step_type": step_type,
        "new_delivery_status": new_status,
        "verified_at": now,
        "message": f"QR verification succeeded. Delivery {delivery_id} is now '{new_status}'.",
    }

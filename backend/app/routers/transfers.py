"""NGO-to-NGO Resource Exchange transfer workflow endpoints."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.algorithms.aid_sync import detect_surplus_and_shortages, haversine_km
from app.config.settings import get_settings
from app.middleware.security import get_current_user, require_roles
from app.repositories.base import FrostLinkStore
from app.repositories.factory import get_store
from app.schemas.schemas import TransferCreate, TransferOut
from app.services.audit_service import create_notification, record_audit_log

router = APIRouter(prefix="/transfers", tags=["NGO Resource Transfers"])


def _enrich_transfers(items: List[Dict[str, Any]], store: FrostLinkStore) -> List[TransferOut]:
    orgs = {o["org_id"]: o for o in store.list_organisations()}
    out: List[TransferOut] = []
    for t in items:
        src = orgs.get(t["source_org_id"])
        tgt = orgs.get(t["target_org_id"])
        out.append(
            TransferOut(
                transfer_id=t["transfer_id"],
                source_org_id=t["source_org_id"],
                source_org_name=src["name"] if src else t["source_org_id"],
                target_org_id=t["target_org_id"],
                target_org_name=tgt["name"] if tgt else t["target_org_id"],
                inventory_id=t["inventory_id"],
                category=t["category"],
                quantity=int(t["quantity"]),
                matching_score=float(t.get("matching_score", 0.0)),
                estimated_distance_km=float(t.get("estimated_distance_km", 0.0)),
                reason=t["reason"],
                status=t["status"],
                requested_by=t.get("requested_by"),
                approved_by=t.get("approved_by"),
                is_demo=bool(t.get("is_demo", False)),
                created_at=t["created_at"],
                updated_at=t["updated_at"],
            )
        )
    return out


@router.get("/recommended")
def get_recommended_transfers(
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    """Return live AidSync inter-NGO transfer recommendations respecting safety stock."""
    return detect_surplus_and_shortages(store)


@router.post("", response_model=TransferOut, status_code=status.HTTP_201_CREATED)
def create_transfer(
    payload: TransferCreate,
    current_user: Dict[str, Any] = Depends(require_roles("ngo", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    if payload.source_org_id == payload.target_org_id:
        raise HTTPException(status_code=400, detail="Source and target organisations must differ.")

    src_org = store.get_organisation(payload.source_org_id)
    tgt_org = store.get_organisation(payload.target_org_id)
    inv = store.get_inventory(payload.inventory_id)
    if not src_org or not tgt_org or not inv:
        raise HTTPException(status_code=404, detail="Organisation or inventory batch not found.")
    if inv["org_id"] != payload.source_org_id:
        raise HTTPException(status_code=400, detail="Inventory batch does not belong to source NGO.")

    safety_stock = int(inv.get("safety_stock", 0))
    max_transferable = max(0, int(inv["quantity_available"]) - safety_stock)
    if payload.quantity > max_transferable:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Transfer of {payload.quantity} units violates safety stock ({safety_stock}). "
                f"Maximum transferable surplus is {max_transferable} units."
            ),
        )

    dist = haversine_km(
        float(src_org["latitude"]),
        float(src_org["longitude"]),
        float(tgt_org["latitude"]),
        float(tgt_org["longitude"]),
    )
    settings = get_settings()
    transfer = store.create_transfer(
        {
            "transfer_id": f"TRF-{uuid.uuid4().hex[:6].upper()}",
            "source_org_id": payload.source_org_id,
            "target_org_id": payload.target_org_id,
            "inventory_id": payload.inventory_id,
            "category": inv["category"],
            "quantity": payload.quantity,
            "matching_score": round(max(50.0, 96.0 - dist * 0.05), 1),
            "estimated_distance_km": dist,
            "reason": payload.reason,
            "status": "Requested",
            "requested_by": current_user["user_id"],
            "is_demo": settings.demo_mode,
        }
    )

    create_notification(
        store,
        role_target="ngo",
        title=f"Inter-NGO Transfer Requested ({transfer['transfer_id']})",
        message=f"Request to transfer {transfer['quantity']} {transfer['category']} from {src_org['name']} to {tgt_org['name']}.",
        category="transfer",
        severity="info",
        related_entity_id=transfer["transfer_id"],
    )
    record_audit_log(
        store,
        actor=current_user,
        action="TRANSFER_REQUESTED",
        entity_type="ResourceTransfer",
        entity_id=transfer["transfer_id"],
        details={"quantity": transfer["quantity"], "source": src_org["org_id"], "target": tgt_org["org_id"]},
    )
    return _enrich_transfers([transfer], store)[0]


@router.get("", response_model=List[TransferOut])
def list_transfers(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    items = store.list_transfers(status=status_filter)
    return _enrich_transfers(items, store)


@router.patch("/{transfer_id}/approve", response_model=TransferOut)
def approve_transfer(
    transfer_id: str,
    current_user: Dict[str, Any] = Depends(require_roles("ngo", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    trf = store.get_transfer(transfer_id)
    if not trf:
        raise HTTPException(status_code=404, detail="Transfer not found.")
    if trf["status"] not in ("Recommended", "Requested"):
        raise HTTPException(status_code=409, detail=f"Transfer is already '{trf['status']}'.")

    inv = store.get_inventory(trf["inventory_id"])
    if not inv:
        raise HTTPException(status_code=404, detail="Source inventory not found.")

    safety_stock = int(inv.get("safety_stock", 0))
    qty = int(trf["quantity"])
    max_transferable = max(0, int(inv["quantity_available"]) - safety_stock)
    if qty > max_transferable:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot approve: exceeds source safety stock ({safety_stock}). Max transferable: {max_transferable}.",
        )

    src_org = store.get_organisation(trf["source_org_id"])
    tgt_org = store.get_organisation(trf["target_org_id"])
    existing_del = store.get_delivery_by_transfer(transfer_id)
    del_id = existing_del["delivery_id"] if existing_del else f"DEL-{uuid.uuid4().hex[:6].upper()}"
    delivery_data = (
        None
        if existing_del
        else {
            "delivery_id": del_id,
            "transfer_id": transfer_id,
            "source_org_id": trf["source_org_id"],
            "target_org_id": trf["target_org_id"],
            "category": trf["category"],
            "quantity": qty,
            "pickup_location": src_org["name"] if src_org else trf["source_org_id"],
            "dropoff_location": tgt_org["name"] if tgt_org else trf["target_org_id"],
            "status": "Pending Assignment",
            "beneficiary_confirmed": False,
            "notes": f"NGO-to-NGO Transfer {transfer_id}",
            "timeline": [
                {
                    "event": "Transfer Approved & Inventory Reserved",
                    "status": "Pending Assignment",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "actor_role": current_user["role"],
                    "note": f"Reserved {qty} {trf['category']}",
                }
            ],
            "is_demo": bool(trf.get("is_demo", False)),
        }
    )

    try:
        updated_trf = store.approve_transfer_atomic(
            transfer_id=transfer_id,
            inventory_id=trf["inventory_id"],
            quantity=qty,
            safety_stock=safety_stock,
            transfer_updates={"status": "Reserved", "approved_by": current_user["user_id"]},
            delivery_data=delivery_data,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    if delivery_data:
        create_notification(
            store,
            role_target="volunteer",
            title=f"Transfer Ready for Pickup: {qty} {trf['category']}",
            message=f"{src_org['name'] if src_org else trf['source_org_id']} -> {tgt_org['name'] if tgt_org else trf['target_org_id']} ({del_id}).",
            category="delivery",
            severity="info",
            related_entity_id=del_id,
        )

    record_audit_log(
        store,
        actor=current_user,
        action="TRANSFER_APPROVED_RESERVED",
        entity_type="ResourceTransfer",
        entity_id=transfer_id,
        details={"quantity": qty},
    )
    return _enrich_transfers([updated_trf], store)[0]


@router.patch("/{transfer_id}/dispatch", response_model=TransferOut)
def dispatch_transfer(
    transfer_id: str,
    current_user: Dict[str, Any] = Depends(require_roles("ngo", "volunteer", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    trf = store.get_transfer(transfer_id)
    if not trf:
        raise HTTPException(status_code=404, detail="Transfer not found.")
    if trf["status"] not in ("Approved", "Reserved"):
        raise HTTPException(status_code=409, detail=f"Transfer must be Reserved/Approved before dispatch (current: {trf['status']}).")

    updated = store.update_transfer(transfer_id, {"status": "In Transit"}) or trf
    delivery = store.get_delivery_by_transfer(transfer_id)
    if delivery:
        tl = list(delivery.get("timeline") or [])
        tl.append(
            {
                "event": "Transfer Dispatched",
                "status": "In Transit",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "actor_role": current_user["role"],
                "note": "Shipment departed source hub.",
            }
        )
        store.update_delivery(delivery["delivery_id"], {"status": "In Transit", "timeline": tl})

    record_audit_log(
        store,
        actor=current_user,
        action="TRANSFER_DISPATCHED",
        entity_type="ResourceTransfer",
        entity_id=transfer_id,
    )
    return _enrich_transfers([updated], store)[0]


@router.patch("/{transfer_id}/receive", response_model=TransferOut)
def receive_transfer(
    transfer_id: str,
    current_user: Dict[str, Any] = Depends(require_roles("ngo", "beneficiary", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    trf = store.get_transfer(transfer_id)
    if not trf:
        raise HTTPException(status_code=404, detail="Transfer not found.")
    if trf["status"] == "Received":
        raise HTTPException(status_code=409, detail="Transfer already marked as Received.")
    if trf["status"] not in ("Reserved", "In Transit", "Approved"):
        raise HTTPException(status_code=409, detail=f"Cannot receive transfer in status '{trf['status']}'.")

    qty = int(trf["quantity"])
    store.consume_reserved_inventory_atomic(trf["inventory_id"], qty)

    dest_matches = store.list_inventory(org_id=trf["target_org_id"], category=trf["category"], status="available")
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
                "version": 1,
                "is_demo": bool(trf.get("is_demo", False)),
            }
        )

    target_reqs = store.list_requests(
        org_id=trf["target_org_id"],
        category=trf["category"],
        status_in=["Verified", "Partially Fulfilled", "Pending"],
    )
    remaining = qty
    for req in target_reqs:
        if remaining <= 0:
            break
        covered = int(req.get("available_supplies", 0)) + int(req.get("fulfilled_quantity", 0))
        unmet = max(0, int(req["required_quantity"]) - covered)
        if unmet > 0:
            applied = min(unmet, remaining)
            new_fulfilled = int(req.get("fulfilled_quantity", 0)) + applied
            remaining -= applied
            new_status = (
                "Fulfilled"
                if (new_fulfilled + int(req.get("available_supplies", 0)) >= int(req["required_quantity"]))
                else "Partially Fulfilled"
            )
            store.update_request(req["request_id"], {"fulfilled_quantity": new_fulfilled, "status": new_status})

    updated = store.update_transfer(transfer_id, {"status": "Received"}) or trf
    delivery = store.get_delivery_by_transfer(transfer_id)
    if delivery and delivery.get("status") != "Delivered":
        tl = list(delivery.get("timeline") or [])
        tl.append(
            {
                "event": "Received by Destination NGO",
                "status": "Delivered",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "actor_role": current_user["role"],
                "note": "Inventory & relief demand reconciled automatically.",
            }
        )
        store.update_delivery(
            delivery["delivery_id"],
            {"status": "Delivered", "beneficiary_confirmed": True, "timeline": tl},
        )

    record_audit_log(
        store,
        actor=current_user,
        action="TRANSFER_RECEIVED",
        entity_type="ResourceTransfer",
        entity_id=transfer_id,
        details={"quantity": qty, "target_org": trf["target_org_id"]},
    )
    return _enrich_transfers([updated], store)[0]

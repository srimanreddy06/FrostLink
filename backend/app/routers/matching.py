"""Intelligent Resource Matching Engine endpoints."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, status

from app.algorithms.aid_sync import generate_matching_recommendations, is_inventory_expired
from app.middleware.security import get_current_user, require_roles
from app.repositories.base import FrostLinkStore
from app.repositories.factory import get_store
from app.schemas.schemas import AllocationDecisionRequest, AllocationOut, MatchingRecommendRequest
from app.services.audit_service import create_notification, record_audit_log

router = APIRouter(prefix="/matching", tags=["Resource Matching"])


def _enrich_allocations(items: List[Dict[str, Any]], store: FrostLinkStore) -> List[AllocationOut]:
    orgs = {o["org_id"]: o for o in store.list_organisations()}
    reqs = {r["request_id"]: r for r in store.list_requests()}
    out: List[AllocationOut] = []
    for a in items:
        src = orgs.get(a["source_org_id"])
        req = reqs.get(a["request_id"])
        out.append(
            AllocationOut(
                allocation_id=a["allocation_id"],
                request_id=a["request_id"],
                inventory_id=a["inventory_id"],
                source_org_id=a["source_org_id"],
                source_org_name=src["name"] if src else a["source_org_id"],
                target_org_id=a.get("target_org_id"),
                target_area=req["area_name"] if req else None,
                category=a["category"],
                recommended_quantity=int(a["recommended_quantity"]),
                approved_quantity=int(a.get("approved_quantity", 0)),
                matching_score=float(a["matching_score"]),
                estimated_distance_km=float(a["estimated_distance_km"]),
                explanation=a["explanation"],
                unmet_demand_after=int(a.get("unmet_demand_after", 0)),
                status=a["status"],
                approved_by=a.get("approved_by"),
                is_demo=bool(a.get("is_demo", False)),
                created_at=a["created_at"],
            )
        )
    return out


@router.post("/recommend", response_model=List[AllocationOut])
def run_matching_engine(
    payload: MatchingRecommendRequest = MatchingRecommendRequest(),
    current_user: Dict[str, Any] = Depends(require_roles("ngo", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    """Run AidSync deterministic matching engine for verified relief requests."""
    recs = generate_matching_recommendations(
        store,
        target_request_id=payload.request_id,
        allow_inter_ngo=payload.allow_inter_ngo,
    )
    record_audit_log(
        store,
        actor=current_user,
        action="MATCHING_ENGINE_RUN",
        entity_type="Allocation",
        details={"recommendations_count": len(recs), "request_id": payload.request_id},
    )
    return _enrich_allocations([r["allocation"] for r in recs], store)


@router.get("/recommendations", response_model=List[AllocationOut])
def list_recommendations(
    status_filter: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    items = store.list_allocations(status=status_filter)
    return _enrich_allocations(items, store)


@router.post("/{allocation_id}/approve", response_model=AllocationOut)
def approve_allocation(
    allocation_id: str,
    payload: AllocationDecisionRequest = AllocationDecisionRequest(),
    current_user: Dict[str, Any] = Depends(require_roles("ngo", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    """Human approval of a recommended allocation: atomically reserves inventory and creates a Delivery."""
    alloc = store.get_allocation(allocation_id)
    if not alloc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Allocation not found.")
    if alloc["status"] != "Recommended":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Allocation is already '{alloc['status']}' and cannot be approved again.",
        )

    inv = store.get_inventory(alloc["inventory_id"])
    if not inv or is_inventory_expired(inv.get("expiry_date")):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Inventory batch is missing or expired and cannot be allocated.",
        )

    qty = int(payload.approved_quantity or alloc["recommended_quantity"])
    req = store.get_request(alloc["request_id"])
    src_org = store.get_organisation(alloc["source_org_id"])
    tgt_org = store.get_organisation(alloc["target_org_id"]) if alloc.get("target_org_id") else None

    unmet_now = (
        max(
            0,
            int(req["required_quantity"])
            - (int(req.get("available_supplies", 0)) + int(req.get("fulfilled_quantity", 0)) + qty),
        )
        if req
        else 0
    )

    del_id = f"DEL-{uuid.uuid4().hex[:6].upper()}"
    now_iso = datetime.now(timezone.utc).isoformat()
    delivery_data = {
        "delivery_id": del_id,
        "allocation_id": allocation_id,
        "source_org_id": alloc["source_org_id"],
        "target_org_id": alloc.get("target_org_id"),
        "category": alloc["category"],
        "quantity": qty,
        "pickup_location": src_org["name"] if src_org else alloc["source_org_id"],
        "dropoff_location": tgt_org["name"] if tgt_org else (req["area_name"] if req else "Relief Site"),
        "status": "Pending Assignment",
        "beneficiary_confirmed": False,
        "notes": payload.reason or f"Approved allocation {allocation_id}",
        "timeline": [
            {
                "event": "Allocation Approved & Stock Reserved",
                "status": "Pending Assignment",
                "timestamp": now_iso,
                "actor_role": current_user["role"],
                "note": f"Reserved {qty} {alloc['category']}",
            }
        ],
        "is_demo": bool(alloc.get("is_demo", False)),
    }

    try:
        updated_alloc = store.approve_allocation_atomic(
            allocation_id=allocation_id,
            inventory_id=alloc["inventory_id"],
            quantity=qty,
            allocation_updates={
                "approved_quantity": qty,
                "status": "Approved",
                "approved_by": current_user["user_id"],
                "unmet_demand_after": unmet_now,
            },
            delivery_data=delivery_data,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    create_notification(
        store,
        role_target="volunteer",
        title=f"New Delivery Available: {qty} {alloc['category']}",
        message=f"Pickup from {delivery_data['pickup_location']} -> {delivery_data['dropoff_location']} (ID: {del_id}).",
        category="delivery",
        severity="info",
        related_entity_id=del_id,
    )
    record_audit_log(
        store,
        actor=current_user,
        action="ALLOCATION_APPROVED",
        entity_type="Allocation",
        entity_id=allocation_id,
        details={"approved_quantity": qty, "delivery_id": del_id},
    )
    return _enrich_allocations([updated_alloc], store)[0]


@router.post("/{allocation_id}/reject", response_model=AllocationOut)
def reject_allocation(
    allocation_id: str,
    payload: AllocationDecisionRequest = AllocationDecisionRequest(),
    current_user: Dict[str, Any] = Depends(require_roles("ngo", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    alloc = store.get_allocation(allocation_id)
    if not alloc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Allocation not found.")
    if alloc["status"] != "Recommended":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only Recommended allocations can be rejected.")

    updates: Dict[str, Any] = {"status": "Rejected", "approved_by": current_user["user_id"]}
    if payload.reason:
        updates["explanation"] = f"{alloc['explanation']} | Rejected: {payload.reason}"
    updated = store.update_allocation(allocation_id, updates) or alloc

    record_audit_log(
        store,
        actor=current_user,
        action="ALLOCATION_REJECTED",
        entity_type="Allocation",
        entity_id=allocation_id,
        details={"reason": payload.reason},
    )
    return _enrich_allocations([updated], store)[0]

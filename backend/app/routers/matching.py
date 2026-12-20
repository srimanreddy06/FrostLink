"""Intelligent Resource Matching Engine endpoints."""

from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.algorithms.aid_sync import generate_matching_recommendations, reserve_inventory_atomic
from app.config.database import get_db
from app.middleware.security import get_current_user, require_roles
from app.models.entities import Allocation, Delivery, Organisation, ReliefRequest, User
from app.schemas.schemas import AllocationDecisionRequest, AllocationOut, MatchingRecommendRequest
from app.services.audit_service import create_notification, record_audit_log

router = APIRouter(prefix="/matching", tags=["Resource Matching"])


def _enrich_allocations(items: List[Allocation], db: Session) -> List[AllocationOut]:
    orgs = {o.org_id: o for o in db.query(Organisation).all()}
    reqs = {r.request_id: r for r in db.query(ReliefRequest).all()}
    out: List[AllocationOut] = []
    for a in items:
        src = orgs.get(a.source_org_id)
        req = reqs.get(a.request_id)
        out.append(
            AllocationOut(
                allocation_id=a.allocation_id,
                request_id=a.request_id,
                inventory_id=a.inventory_id,
                source_org_id=a.source_org_id,
                source_org_name=src.name if src else a.source_org_id,
                target_org_id=a.target_org_id,
                target_area=req.area_name if req else None,
                category=a.category,
                recommended_quantity=a.recommended_quantity,
                approved_quantity=a.approved_quantity,
                matching_score=a.matching_score,
                estimated_distance_km=a.estimated_distance_km,
                explanation=a.explanation,
                unmet_demand_after=a.unmet_demand_after,
                status=a.status,
                approved_by=a.approved_by,
                is_demo=a.is_demo,
                created_at=a.created_at,
            )
        )
    return out


@router.post("/recommend", response_model=List[AllocationOut])
def run_matching_engine(
    payload: MatchingRecommendRequest = MatchingRecommendRequest(),
    current_user: User = Depends(require_roles("ngo", "admin")),
    db: Session = Depends(get_db),
):
    """Run AidSync deterministic matching engine for verified relief requests."""
    recs = generate_matching_recommendations(
        db,
        target_request_id=payload.request_id,
        allow_inter_ngo=payload.allow_inter_ngo,
    )
    record_audit_log(
        db,
        actor=current_user,
        action="MATCHING_ENGINE_RUN",
        entity_type="Allocation",
        details={"recommendations_count": len(recs), "request_id": payload.request_id},
    )
    db.commit()
    return _enrich_allocations([r["allocation"] for r in recs], db)


@router.get("/recommendations", response_model=List[AllocationOut])
def list_recommendations(
    status_filter: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Allocation)
    if status_filter:
        query = query.filter(Allocation.status == status_filter)
    items = query.order_by(Allocation.matching_score.desc(), Allocation.created_at.desc()).all()
    return _enrich_allocations(items, db)


@router.post("/{allocation_id}/approve", response_model=AllocationOut)
def approve_allocation(
    allocation_id: str,
    payload: AllocationDecisionRequest = AllocationDecisionRequest(),
    current_user: User = Depends(require_roles("ngo", "admin")),
    db: Session = Depends(get_db),
):
    """Human approval of a recommended allocation: atomically reserves inventory and creates a Delivery."""
    alloc = db.query(Allocation).filter(Allocation.allocation_id == allocation_id).first()
    if not alloc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Allocation not found.")
    if alloc.status != "Recommended":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Allocation is already '{alloc.status}' and cannot be approved again.",
        )

    qty = payload.approved_quantity or alloc.recommended_quantity
    try:
        reserve_inventory_atomic(db, alloc.inventory_id, qty)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    alloc.approved_quantity = qty
    alloc.status = "Approved"
    alloc.approved_by = current_user.user_id

    req = db.query(ReliefRequest).filter(ReliefRequest.request_id == alloc.request_id).first()
    src_org = db.query(Organisation).filter(Organisation.org_id == alloc.source_org_id).first()
    tgt_org = db.query(Organisation).filter(Organisation.org_id == alloc.target_org_id).first() if alloc.target_org_id else None

    if req:
        unmet_now = max(0, req.required_quantity - (req.available_supplies + req.fulfilled_quantity + qty))
        alloc.unmet_demand_after = unmet_now

    # Create dispatch delivery task for volunteers
    del_id = f"DEL-{uuid.uuid4().hex[:6].upper()}"
    delivery = Delivery(
        delivery_id=del_id,
        allocation_id=alloc.allocation_id,
        source_org_id=alloc.source_org_id,
        target_org_id=alloc.target_org_id,
        category=alloc.category,
        quantity=qty,
        pickup_location=src_org.name if src_org else alloc.source_org_id,
        dropoff_location=(tgt_org.name if tgt_org else (req.area_name if req else "Relief Site")),
        status="Pending Assignment",
        notes=payload.reason or f"Approved allocation {alloc.allocation_id}",
        timeline=[
            {
                "event": "Allocation Approved & Stock Reserved",
                "status": "Pending Assignment",
                "timestamp": alloc.updated_at.isoformat() if alloc.updated_at else "",
                "actor_role": current_user.role,
                "note": f"Reserved {qty} {alloc.category}",
            }
        ],
        is_demo=alloc.is_demo,
    )
    db.add(delivery)

    create_notification(
        db,
        role_target="volunteer",
        title=f"New Delivery Available: {qty} {alloc.category}",
        message=f"Pickup from {delivery.pickup_location} -> {delivery.dropoff_location} (ID: {del_id}).",
        category="delivery",
        severity="info",
        related_entity_id=del_id,
    )
    record_audit_log(
        db,
        actor=current_user,
        action="ALLOCATION_APPROVED",
        entity_type="Allocation",
        entity_id=alloc.allocation_id,
        details={"approved_quantity": qty, "delivery_id": del_id},
    )
    db.commit()
    db.refresh(alloc)
    return _enrich_allocations([alloc], db)[0]


@router.post("/{allocation_id}/reject", response_model=AllocationOut)
def reject_allocation(
    allocation_id: str,
    payload: AllocationDecisionRequest = AllocationDecisionRequest(),
    current_user: User = Depends(require_roles("ngo", "admin")),
    db: Session = Depends(get_db),
):
    alloc = db.query(Allocation).filter(Allocation.allocation_id == allocation_id).first()
    if not alloc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Allocation not found.")
    if alloc.status != "Recommended":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only Recommended allocations can be rejected.")

    alloc.status = "Rejected"
    alloc.approved_by = current_user.user_id
    if payload.reason:
        alloc.explanation = f"{alloc.explanation} | Rejected: {payload.reason}"

    record_audit_log(
        db,
        actor=current_user,
        action="ALLOCATION_REJECTED",
        entity_type="Allocation",
        entity_id=alloc.allocation_id,
        details={"reason": payload.reason},
    )
    db.commit()
    db.refresh(alloc)
    return _enrich_allocations([alloc], db)[0]

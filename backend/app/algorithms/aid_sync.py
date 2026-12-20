"""AidSync: Deterministic Resource Matching, Atomic Reservation, FEFO, and NGO Transfer Engine."""

from datetime import date, datetime
import math
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

from app.models.entities import Allocation, Inventory, Organisation, ReliefRequest, ResourceTransfer


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two coordinates."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def is_inventory_expired(expiry_date_str: Optional[str], reference_date: Optional[date] = None) -> bool:
    """Return True if an inventory batch has a valid expiry date strictly in the past."""
    if not expiry_date_str:
        return False
    ref = reference_date or date.today()
    try:
        exp = datetime.strptime(expiry_date_str[:10], "%Y-%m-%d").date()
        return exp < ref
    except ValueError:
        return False


def days_until_expiry(expiry_date_str: Optional[str], reference_date: Optional[date] = None) -> Optional[int]:
    """Compute signed days until expiry; negative means already expired."""
    if not expiry_date_str:
        return None
    ref = reference_date or date.today()
    try:
        exp = datetime.strptime(expiry_date_str[:10], "%Y-%m-%d").date()
        return (exp - ref).days
    except ValueError:
        return None


def score_inventory_candidate(
    request: ReliefRequest,
    inv: Inventory,
    source_org: Organisation,
    distance_km: float,
    protect_safety_stock: bool = True,
) -> Tuple[float, int, str]:
    """Compute deterministic matching score (0-100) and maximum assignable quantity.

    Factors:
    - Request urgency alignment
    - Available stock vs unmet demand (respecting safety stock for external NGOs)
    - Proximity (distance_km)
    - Transport availability
    - Item condition
    - First-Expiry-First-Out (FEFO) urgency bonus for perishable items
    """
    unmet = max(0, request.required_quantity - (request.available_supplies + request.fulfilled_quantity))
    if unmet <= 0 or inv.quantity_available <= 0:
        return 0.0, 0, "No unmet demand or available inventory."

    # Same-area NGO can use its full available stock; external NGO preserves safety_stock
    same_org = request.org_id == source_org.org_id
    if protect_safety_stock and not same_org:
        assignable_pool = max(0, inv.quantity_available - inv.safety_stock)
    else:
        assignable_pool = inv.quantity_available

    if assignable_pool <= 0:
        return 0.0, 0, "Stock is reserved within source NGO safety stock."

    alloc_qty = min(unmet, assignable_pool)

    # Sub-scores
    fulfillment_ratio = alloc_qty / unmet
    distance_score = max(0.0, 1.0 - (distance_km / 120.0))  # 0 km -> 1.0, >=120 km -> 0.0
    urgency_factor = request.urgency_score / 100.0
    transport_factor = 1.0 if source_org.transport_available else 0.55
    condition_factor = 1.0 if inv.condition in ("New", "Packaged") else 0.88

    # FEFO bonus: items expiring within 30 days get prioritized ahead of long-shelf items
    fefo_bonus = 0.0
    d_exp = days_until_expiry(inv.expiry_date)
    if d_exp is not None and 0 <= d_exp <= 30:
        fefo_bonus = 0.08 * (1.0 - d_exp / 30.0)

    raw_score = (
        0.35 * fulfillment_ratio
        + 0.25 * distance_score
        + 0.20 * urgency_factor
        + 0.12 * transport_factor
        + 0.08 * condition_factor
        + fefo_bonus
    ) * 100.0
    score = round(min(100.0, max(1.0, raw_score)), 1)

    safety_note = (
        f"Respects source safety stock ({inv.safety_stock} units retained)."
        if (protect_safety_stock and not same_org)
        else "Local direct inventory."
    )
    fefo_note = f" FEFO priority ({d_exp}d to expiry)." if d_exp is not None else ""
    explanation = (
        f"Matched {alloc_qty} {inv.category} from {source_org.name} ({distance_km:.1f} km away, "
        f"{'transport ready' if source_org.transport_available else 'limited transport'}). "
        f"Covers {int(fulfillment_ratio * 100)}% of remaining unmet demand ({unmet} units). "
        f"{safety_note}{fefo_note}"
    )
    return score, alloc_qty, explanation


def generate_matching_recommendations(
    db: Session,
    target_request_id: Optional[str] = None,
    allow_inter_ngo: bool = True,
) -> List[Dict[str, Any]]:
    """Run deterministic matching for verified/partially fulfilled requests.

    Skips expired/quarantined batches and avoids duplicating pending Recommended allocations
    for the same request + inventory pair.
    """
    req_query = db.query(ReliefRequest).filter(
        ReliefRequest.status.in_(["Verified", "Partially Fulfilled"])
    )
    if target_request_id:
        req_query = req_query.filter(ReliefRequest.request_id == target_request_id)

    requests = req_query.order_by(ReliefRequest.urgency_score.desc()).all()
    orgs = {o.org_id: o for o in db.query(Organisation).all()}
    inventories = (
        db.query(Inventory)
        .filter(Inventory.status == "available", Inventory.quantity_available > 0)
        .all()
    )

    # Track virtual remaining available stock during recommendation pass to prevent double-suggesting
    virtual_available = {inv.inventory_id: inv.quantity_available for inv in inventories}
    results: List[Dict[str, Any]] = []

    for req in requests:
        unmet = max(0, req.required_quantity - (req.available_supplies + req.fulfilled_quantity))
        if unmet <= 0:
            continue

        # Collect candidates matching category & non-expired
        candidates: List[Tuple[float, int, str, float, Inventory, Organisation]] = []
        for inv in inventories:
            if inv.category != req.category:
                continue
            if is_inventory_expired(inv.expiry_date):
                continue
            if virtual_available.get(inv.inventory_id, 0) <= 0:
                continue

            src_org = orgs.get(inv.org_id)
            if not src_org or not src_org.verified:
                continue
            if not allow_inter_ngo and req.org_id and src_org.org_id != req.org_id:
                continue

            dist = haversine_km(req.latitude, req.longitude, src_org.latitude, src_org.longitude)

            # Temporarily reflect virtual available quantity for multi-request fairness
            original_avail = inv.quantity_available
            inv.quantity_available = virtual_available[inv.inventory_id]
            score, qty, explanation = score_inventory_candidate(req, inv, src_org, dist, protect_safety_stock=True)
            inv.quantity_available = original_avail

            if qty > 0 and score > 0:
                candidates.append((score, qty, explanation, dist, inv, src_org))

        # Sort by FEFO expiry first if perishable, then matching score descending
        candidates.sort(
            key=lambda c: (
                1 if c[4].expiry_date else 0,
                -(days_until_expiry(c[4].expiry_date) or 9999) if c[4].expiry_date else 0,
                c[0],
            ),
            reverse=True,
        )

        remaining_unmet = unmet
        for score, max_qty, explanation, dist, inv, src_org in candidates:
            if remaining_unmet <= 0:
                break
            rec_qty = min(remaining_unmet, max_qty, virtual_available[inv.inventory_id])
            if rec_qty <= 0:
                continue

            existing = (
                db.query(Allocation)
                .filter(
                    Allocation.request_id == req.request_id,
                    Allocation.inventory_id == inv.inventory_id,
                    Allocation.status == "Recommended",
                )
                .first()
            )
            unmet_after = max(0, remaining_unmet - rec_qty)
            virtual_available[inv.inventory_id] -= rec_qty
            remaining_unmet = unmet_after

            if existing:
                existing.recommended_quantity = rec_qty
                existing.matching_score = score
                existing.estimated_distance_km = dist
                existing.explanation = explanation
                existing.unmet_demand_after = unmet_after
                alloc = existing
            else:
                count = db.query(Allocation).count() + len(results) + 1
                alloc = Allocation(
                    allocation_id=f"ALC-{1000 + count}",
                    request_id=req.request_id,
                    inventory_id=inv.inventory_id,
                    source_org_id=src_org.org_id,
                    target_org_id=req.org_id,
                    category=req.category,
                    recommended_quantity=rec_qty,
                    approved_quantity=0,
                    matching_score=score,
                    estimated_distance_km=dist,
                    explanation=explanation,
                    unmet_demand_after=unmet_after,
                    status="Recommended",
                    is_demo=req.is_demo,
                )
                db.add(alloc)

            results.append(
                {
                    "allocation": alloc,
                    "source_org_name": src_org.name,
                    "target_area": req.area_name,
                }
            )

    db.commit()
    return results


def reserve_inventory_atomic(db: Session, inventory_id: str, quantity: int) -> Inventory:
    """Atomically reserve inventory using optimistic version checking.

    Prevents simultaneous allocation of the same stock and prevents negative inventory.
    Raises ValueError if stock is insufficient, expired, or concurrently modified.
    """
    if quantity <= 0:
        raise ValueError("Reservation quantity must be positive.")

    inv = db.query(Inventory).filter(Inventory.inventory_id == inventory_id).first()
    if not inv:
        raise ValueError(f"Inventory item {inventory_id} not found.")
    if inv.status != "available":
        raise ValueError(f"Inventory item {inventory_id} is '{inv.status}' and cannot be allocated.")
    if is_inventory_expired(inv.expiry_date):
        raise ValueError(f"Inventory item {inventory_id} is expired and blocked from distribution.")
    if inv.quantity_available < quantity:
        raise ValueError(
            f"Insufficient available stock in {inventory_id}: requested {quantity}, available {inv.quantity_available}."
        )

    expected_version = inv.version
    updated_rows = (
        db.query(Inventory)
        .filter(
            Inventory.inventory_id == inventory_id,
            Inventory.version == expected_version,
            Inventory.quantity_available >= quantity,
        )
        .update(
            {
                Inventory.quantity_available: Inventory.quantity_available - quantity,
                Inventory.quantity_reserved: Inventory.quantity_reserved + quantity,
                Inventory.version: expected_version + 1,
            },
            synchronize_session=False,
        )
    )
    if updated_rows != 1:
        db.rollback()
        raise ValueError("Concurrent inventory update detected; reservation aborted to prevent duplicate allocation.")

    db.flush()
    db.refresh(inv)
    return inv


def detect_surplus_and_shortages(db: Session) -> Dict[str, Any]:
    """Identify inventory surpluses (above safety stock), shortages, and recommended NGO transfers."""
    orgs = {o.org_id: o for o in db.query(Organisation).all()}
    inventories = db.query(Inventory).filter(Inventory.status == "available").all()
    requests = (
        db.query(ReliefRequest)
        .filter(ReliefRequest.status.in_(["Verified", "Partially Fulfilled", "Pending"]))
        .order_by(ReliefRequest.urgency_score.desc())
        .all()
    )

    surpluses: List[Dict[str, Any]] = []
    for inv in inventories:
        if is_inventory_expired(inv.expiry_date):
            continue
        excess = inv.quantity_available - inv.safety_stock
        if excess > 0:
            org = orgs.get(inv.org_id)
            surpluses.append(
                {
                    "inventory_id": inv.inventory_id,
                    "org_id": inv.org_id,
                    "org_name": org.name if org else inv.org_id,
                    "area_code": org.area_code if org else "",
                    "area_name": org.area_name if org else "",
                    "category": inv.category,
                    "quantity_available": inv.quantity_available,
                    "safety_stock": inv.safety_stock,
                    "surplus_units": excess,
                }
            )

    shortages: List[Dict[str, Any]] = []
    for req in requests:
        unmet = max(0, req.required_quantity - (req.available_supplies + req.fulfilled_quantity))
        if unmet > 0:
            org = orgs.get(req.org_id) if req.org_id else None
            shortages.append(
                {
                    "request_id": req.request_id,
                    "org_id": req.org_id,
                    "org_name": org.name if org else req.area_name,
                    "area_code": req.area_code,
                    "area_name": req.area_name,
                    "category": req.category,
                    "required_quantity": req.required_quantity,
                    "covered_quantity": req.available_supplies + req.fulfilled_quantity,
                    "shortage_units": unmet,
                    "urgency_score": req.urgency_score,
                    "priority_level": req.priority_level,
                }
            )

    # Recommend inter-NGO transfers pairing surpluses to highest-urgency shortages
    recommended_transfers: List[Dict[str, Any]] = []
    for short in shortages:
        for surp in surpluses:
            if surp["category"] != short["category"]:
                continue
            if surp["org_id"] == short["org_id"] or surp["surplus_units"] <= 0:
                continue
            src_org = orgs.get(surp["org_id"])
            tgt_org = orgs.get(short["org_id"]) if short["org_id"] else None
            dist = (
                haversine_km(src_org.latitude, src_org.longitude, tgt_org.latitude, tgt_org.longitude)
                if (src_org and tgt_org)
                else 25.0
            )
            qty = min(surp["surplus_units"], short["shortage_units"])
            if qty > 0:
                recommended_transfers.append(
                    {
                        "source_org_id": surp["org_id"],
                        "source_org_name": surp["org_name"],
                        "source_area": surp["area_name"],
                        "target_org_id": short["org_id"],
                        "target_org_name": short["org_name"],
                        "target_area": short["area_name"],
                        "inventory_id": surp["inventory_id"],
                        "category": surp["category"],
                        "recommended_quantity": qty,
                        "estimated_distance_km": dist,
                        "urgency_score": short["urgency_score"],
                        "reason": (
                            f"Transfer {qty} {surp['category']} from {surp['org_name']} "
                            f"(surplus {surp['surplus_units']} above {surp['safety_stock']} safety stock) "
                            f"to address {short['priority_level']} urgency shortage in {short['area_name']}."
                        ),
                    }
                )

    return {
        "surpluses": surpluses,
        "shortages": shortages,
        "recommended_transfers": recommended_transfers,
    }

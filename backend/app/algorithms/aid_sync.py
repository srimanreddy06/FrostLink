"""AidSync: Deterministic Resource Matching, Atomic Reservation, FEFO, and NGO Transfer Engine."""

from datetime import date, datetime
import math
from typing import Any, Dict, List, Optional, Tuple

from app.repositories.base import FrostLinkStore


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
    request: Dict[str, Any],
    inv: Dict[str, Any],
    source_org: Dict[str, Any],
    distance_km: float,
    protect_safety_stock: bool = True,
) -> Tuple[float, int, str]:
    """Compute deterministic matching score (0-100) and maximum assignable quantity."""
    unmet = max(
        0,
        int(request["required_quantity"]) - (int(request.get("available_supplies", 0)) + int(request.get("fulfilled_quantity", 0))),
    )
    avail = int(inv["quantity_available"])
    if unmet <= 0 or avail <= 0:
        return 0.0, 0, "No unmet demand or available inventory."

    same_org = request.get("org_id") == source_org["org_id"]
    safety_stock = int(inv.get("safety_stock", 0))
    assignable_pool = max(0, avail - safety_stock) if (protect_safety_stock and not same_org) else avail
    if assignable_pool <= 0:
        return 0.0, 0, "Stock is reserved within source NGO safety stock."

    alloc_qty = min(unmet, assignable_pool)

    fulfillment_ratio = alloc_qty / unmet
    distance_score = max(0.0, 1.0 - (distance_km / 120.0))
    urgency_factor = float(request.get("urgency_score", 0.0)) / 100.0
    transport_factor = 1.0 if source_org.get("transport_available", True) else 0.55
    condition_factor = 1.0 if inv.get("condition") in ("New", "Packaged") else 0.88

    fefo_bonus = 0.0
    d_exp = days_until_expiry(inv.get("expiry_date"))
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
        f"Respects source safety stock ({safety_stock} units retained)."
        if (protect_safety_stock and not same_org)
        else "Local direct inventory."
    )
    fefo_note = f" FEFO priority ({d_exp}d to expiry)." if d_exp is not None else ""
    explanation = (
        f"Matched {alloc_qty} {inv['category']} from {source_org['name']} ({distance_km:.1f} km away, "
        f"{'transport ready' if source_org.get('transport_available') else 'limited transport'}). "
        f"Covers {int(fulfillment_ratio * 100)}% of remaining unmet demand ({unmet} units). "
        f"{safety_note}{fefo_note}"
    )
    return score, alloc_qty, explanation


def generate_matching_recommendations(
    store: FrostLinkStore,
    target_request_id: Optional[str] = None,
    allow_inter_ngo: bool = True,
) -> List[Dict[str, Any]]:
    """Run deterministic matching for verified/partially fulfilled requests."""
    if target_request_id:
        single = store.get_request(target_request_id)
        requests = [single] if (single and single.get("status") in ("Verified", "Partially Fulfilled")) else []
    else:
        requests = store.list_requests(status_in=["Verified", "Partially Fulfilled"])

    orgs = {o["org_id"]: o for o in store.list_organisations()}
    inventories = [
        i for i in store.list_inventory(status="available") if int(i.get("quantity_available", 0)) > 0
    ]

    virtual_available = {inv["inventory_id"]: int(inv["quantity_available"]) for inv in inventories}
    existing_count = len(store.list_allocations())
    results: List[Dict[str, Any]] = []

    for req in requests:
        unmet = max(
            0,
            int(req["required_quantity"]) - (int(req.get("available_supplies", 0)) + int(req.get("fulfilled_quantity", 0))),
        )
        if unmet <= 0:
            continue

        candidates: List[Tuple[float, int, str, float, Dict[str, Any], Dict[str, Any]]] = []
        for inv in inventories:
            if inv["category"] != req["category"]:
                continue
            if is_inventory_expired(inv.get("expiry_date")):
                continue
            if virtual_available.get(inv["inventory_id"], 0) <= 0:
                continue

            src_org = orgs.get(inv["org_id"])
            if not src_org or not src_org.get("verified", False):
                continue
            if not allow_inter_ngo and req.get("org_id") and src_org["org_id"] != req["org_id"]:
                continue

            dist = haversine_km(
                float(req["latitude"]),
                float(req["longitude"]),
                float(src_org["latitude"]),
                float(src_org["longitude"]),
            )
            inv_snapshot = {**inv, "quantity_available": virtual_available[inv["inventory_id"]]}
            score, qty, explanation = score_inventory_candidate(req, inv_snapshot, src_org, dist, protect_safety_stock=True)
            if qty > 0 and score > 0:
                candidates.append((score, qty, explanation, dist, inv, src_org))

        candidates.sort(
            key=lambda c: (
                1 if c[4].get("expiry_date") else 0,
                -(days_until_expiry(c[4].get("expiry_date")) or 9999) if c[4].get("expiry_date") else 0,
                c[0],
            ),
            reverse=True,
        )

        remaining_unmet = unmet
        for score, max_qty, explanation, dist, inv, src_org in candidates:
            if remaining_unmet <= 0:
                break
            rec_qty = min(remaining_unmet, max_qty, virtual_available[inv["inventory_id"]])
            if rec_qty <= 0:
                continue

            existing = store.find_recommended_allocation(req["request_id"], inv["inventory_id"])
            unmet_after = max(0, remaining_unmet - rec_qty)
            virtual_available[inv["inventory_id"]] -= rec_qty
            remaining_unmet = unmet_after

            if existing:
                alloc = store.update_allocation(
                    existing["allocation_id"],
                    {
                        "recommended_quantity": rec_qty,
                        "matching_score": score,
                        "estimated_distance_km": dist,
                        "explanation": explanation,
                        "unmet_demand_after": unmet_after,
                    },
                ) or existing
            else:
                existing_count += 1
                alloc = store.create_allocation(
                    {
                        "allocation_id": f"ALC-{1000 + existing_count}",
                        "request_id": req["request_id"],
                        "inventory_id": inv["inventory_id"],
                        "source_org_id": src_org["org_id"],
                        "target_org_id": req.get("org_id"),
                        "category": req["category"],
                        "recommended_quantity": rec_qty,
                        "approved_quantity": 0,
                        "matching_score": score,
                        "estimated_distance_km": dist,
                        "explanation": explanation,
                        "unmet_demand_after": unmet_after,
                        "status": "Recommended",
                        "is_demo": bool(req.get("is_demo", False)),
                    }
                )

            results.append(
                {
                    "allocation": alloc,
                    "source_org_name": src_org["name"],
                    "target_area": req["area_name"],
                }
            )

    return results


def reserve_inventory_atomic(store: FrostLinkStore, inventory_id: str, quantity: int) -> Dict[str, Any]:
    """Atomically reserve inventory via store while enforcing expiry checks."""
    inv = store.get_inventory(inventory_id)
    if not inv:
        raise ValueError(f"Inventory item {inventory_id} not found.")
    if is_inventory_expired(inv.get("expiry_date")):
        raise ValueError(f"Inventory item {inventory_id} is expired and blocked from distribution.")
    return store.reserve_inventory_atomic(inventory_id, quantity)


def detect_surplus_and_shortages(store: FrostLinkStore) -> Dict[str, Any]:
    """Identify inventory surpluses (above safety stock), shortages, and recommended NGO transfers."""
    orgs = {o["org_id"]: o for o in store.list_organisations()}
    inventories = store.list_inventory(status="available")
    requests = store.list_requests(status_in=["Verified", "Partially Fulfilled", "Pending"])

    surpluses: List[Dict[str, Any]] = []
    for inv in inventories:
        if is_inventory_expired(inv.get("expiry_date")):
            continue
        avail = int(inv.get("quantity_available", 0))
        safety = int(inv.get("safety_stock", 0))
        excess = avail - safety
        if excess > 0:
            org = orgs.get(inv["org_id"])
            surpluses.append(
                {
                    "inventory_id": inv["inventory_id"],
                    "org_id": inv["org_id"],
                    "org_name": org["name"] if org else inv["org_id"],
                    "area_code": org["area_code"] if org else "",
                    "area_name": org["area_name"] if org else "",
                    "category": inv["category"],
                    "quantity_available": avail,
                    "safety_stock": safety,
                    "surplus_units": excess,
                }
            )

    shortages: List[Dict[str, Any]] = []
    for req in requests:
        covered = int(req.get("available_supplies", 0)) + int(req.get("fulfilled_quantity", 0))
        unmet = max(0, int(req["required_quantity"]) - covered)
        if unmet > 0:
            org = orgs.get(req.get("org_id")) if req.get("org_id") else None
            shortages.append(
                {
                    "request_id": req["request_id"],
                    "org_id": req.get("org_id"),
                    "org_name": org["name"] if org else req["area_name"],
                    "area_code": req["area_code"],
                    "area_name": req["area_name"],
                    "category": req["category"],
                    "required_quantity": int(req["required_quantity"]),
                    "covered_quantity": covered,
                    "shortage_units": unmet,
                    "urgency_score": float(req.get("urgency_score", 0.0)),
                    "priority_level": req.get("priority_level", "Moderate"),
                }
            )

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
                haversine_km(
                    float(src_org["latitude"]),
                    float(src_org["longitude"]),
                    float(tgt_org["latitude"]),
                    float(tgt_org["longitude"]),
                )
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

"""Inventory management, surplus/shortage detection, and expiry monitoring endpoints."""

from typing import Any, Dict, List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.algorithms.aid_sync import detect_surplus_and_shortages
from app.config.settings import get_settings
from app.middleware.security import get_current_user, require_roles
from app.repositories.base import FrostLinkStore
from app.repositories.factory import get_store
from app.schemas.schemas import InventoryCreate, InventoryOut, InventoryUpdate
from app.services.audit_service import record_audit_log
from app.services.expiry_service import run_expiry_scan

router = APIRouter(prefix="/inventory", tags=["Inventory"])


def _enrich_inventory(items: List[Dict[str, Any]], store: FrostLinkStore) -> List[InventoryOut]:
    orgs = {o["org_id"]: o for o in store.list_organisations()}
    out: List[InventoryOut] = []
    for inv in items:
        org = orgs.get(inv["org_id"])
        out.append(
            InventoryOut(
                inventory_id=inv["inventory_id"],
                org_id=inv["org_id"],
                org_name=org["name"] if org else inv["org_id"],
                area_code=org["area_code"] if org else None,
                source_donation_id=inv.get("source_donation_id"),
                item_name=inv["item_name"],
                category=inv["category"],
                quantity_total=int(inv["quantity_total"]),
                quantity_available=int(inv["quantity_available"]),
                quantity_reserved=int(inv.get("quantity_reserved", 0)),
                safety_stock=int(inv.get("safety_stock", 0)),
                condition=inv["condition"],
                expiry_date=inv.get("expiry_date"),
                status=inv["status"],
                version=int(inv.get("version", 1)),
                is_demo=bool(inv.get("is_demo", False)),
                created_at=inv["created_at"],
                updated_at=inv["updated_at"],
            )
        )
    return out


@router.get("", response_model=List[InventoryOut])
def list_inventory(
    org_id: Optional[str] = None,
    category: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    items = store.list_inventory(org_id=org_id, category=category, status=status_filter)
    return _enrich_inventory(items, store)


@router.post("", response_model=InventoryOut, status_code=status.HTTP_201_CREATED)
def add_inventory_item(
    payload: InventoryCreate,
    current_user: Dict[str, Any] = Depends(require_roles("ngo", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    settings = get_settings()
    org_id = payload.org_id or current_user.get("org_id") or "ORG-AREA-C"
    org = store.get_organisation(org_id)
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target organisation not found.")

    inv = store.create_inventory(
        {
            "inventory_id": f"INV-{uuid.uuid4().hex[:6].upper()}",
            "org_id": org_id,
            "item_name": payload.item_name.strip(),
            "category": payload.category,
            "quantity_total": payload.quantity_total,
            "quantity_available": payload.quantity_total,
            "quantity_reserved": 0,
            "safety_stock": payload.safety_stock,
            "condition": payload.condition,
            "expiry_date": payload.expiry_date,
            "status": "available",
            "version": 1,
            "is_demo": settings.demo_mode,
        }
    )
    record_audit_log(
        store,
        actor=current_user,
        action="INVENTORY_CREATED",
        entity_type="Inventory",
        entity_id=inv["inventory_id"],
        details={"org_id": org_id, "category": inv["category"], "quantity": inv["quantity_total"]},
    )
    return _enrich_inventory([inv], store)[0]


@router.patch("/{inventory_id}", response_model=InventoryOut)
def update_inventory_item(
    inventory_id: str,
    payload: InventoryUpdate,
    current_user: Dict[str, Any] = Depends(require_roles("ngo", "admin")),
    store: FrostLinkStore = Depends(get_store),
):
    inv = store.get_inventory(inventory_id)
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inventory item not found.")

    updates: Dict[str, Any] = {"version": int(inv.get("version", 1)) + 1}
    if payload.quantity_available is not None:
        if payload.quantity_available < 0:
            raise HTTPException(status_code=400, detail="Available quantity cannot be negative.")
        updates["quantity_available"] = payload.quantity_available
        updates["quantity_total"] = payload.quantity_available + int(inv.get("quantity_reserved", 0))
    if payload.safety_stock is not None:
        updates["safety_stock"] = payload.safety_stock
    if payload.status is not None:
        updates["status"] = payload.status
    if payload.expiry_date is not None:
        updates["expiry_date"] = payload.expiry_date

    updated = store.update_inventory(inventory_id, updates) or inv
    record_audit_log(
        store,
        actor=current_user,
        action="INVENTORY_UPDATED",
        entity_type="Inventory",
        entity_id=inventory_id,
        details={"quantity_available": updated["quantity_available"], "status": updated["status"]},
    )
    return _enrich_inventory([updated], store)[0]


@router.get("/shortages")
def get_inventory_shortages(
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    data = detect_surplus_and_shortages(store)
    return {"shortages": data["shortages"], "count": len(data["shortages"])}


@router.get("/surplus")
def get_inventory_surplus(
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    data = detect_surplus_and_shortages(store)
    return {"surpluses": data["surpluses"], "count": len(data["surpluses"])}


@router.get("/expiring")
def get_expiring_inventory(
    warning_days: int = Query(default=30, ge=1, le=365),
    notify: bool = Query(default=False),
    current_user: Dict[str, Any] = Depends(get_current_user),
    store: FrostLinkStore = Depends(get_store),
):
    return run_expiry_scan(store, warning_window_days=warning_days, notify=notify)

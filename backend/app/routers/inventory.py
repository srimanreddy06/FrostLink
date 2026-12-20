"""Inventory management, surplus/shortage detection, and expiry monitoring endpoints."""

from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.algorithms.aid_sync import detect_surplus_and_shortages
from app.config.database import get_db
from app.config.settings import get_settings
from app.middleware.security import get_current_user, require_roles
from app.models.entities import Inventory, Organisation, User
from app.schemas.schemas import InventoryCreate, InventoryOut, InventoryUpdate
from app.services.audit_service import record_audit_log
from app.services.expiry_service import run_expiry_scan

router = APIRouter(prefix="/inventory", tags=["Inventory"])


def _enrich_inventory(items: List[Inventory], db: Session) -> List[InventoryOut]:
    orgs = {o.org_id: o for o in db.query(Organisation).all()}
    out: List[InventoryOut] = []
    for inv in items:
        org = orgs.get(inv.org_id)
        out.append(
            InventoryOut(
                inventory_id=inv.inventory_id,
                org_id=inv.org_id,
                org_name=org.name if org else inv.org_id,
                area_code=org.area_code if org else None,
                source_donation_id=inv.source_donation_id,
                item_name=inv.item_name,
                category=inv.category,
                quantity_total=inv.quantity_total,
                quantity_available=inv.quantity_available,
                quantity_reserved=inv.quantity_reserved,
                safety_stock=inv.safety_stock,
                condition=inv.condition,
                expiry_date=inv.expiry_date,
                status=inv.status,
                version=inv.version,
                is_demo=inv.is_demo,
                created_at=inv.created_at,
                updated_at=inv.updated_at,
            )
        )
    return out


@router.get("", response_model=List[InventoryOut])
def list_inventory(
    org_id: Optional[str] = None,
    category: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Inventory)
    if org_id:
        query = query.filter(Inventory.org_id == org_id)
    if category:
        query = query.filter(Inventory.category == category)
    if status_filter:
        query = query.filter(Inventory.status == status_filter)
    items = query.order_by(Inventory.updated_at.desc()).all()
    return _enrich_inventory(items, db)


@router.post("", response_model=InventoryOut, status_code=status.HTTP_201_CREATED)
def add_inventory_item(
    payload: InventoryCreate,
    current_user: User = Depends(require_roles("ngo", "admin")),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    org_id = payload.org_id or current_user.org_id or "ORG-AREA-C"
    org = db.query(Organisation).filter(Organisation.org_id == org_id).first()
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target organisation not found.")

    inv = Inventory(
        inventory_id=f"INV-{uuid.uuid4().hex[:6].upper()}",
        org_id=org_id,
        item_name=payload.item_name.strip(),
        category=payload.category,
        quantity_total=payload.quantity_total,
        quantity_available=payload.quantity_total,
        quantity_reserved=0,
        safety_stock=payload.safety_stock,
        condition=payload.condition,
        expiry_date=payload.expiry_date,
        status="available",
        is_demo=settings.demo_mode,
    )
    db.add(inv)
    record_audit_log(
        db,
        actor=current_user,
        action="INVENTORY_CREATED",
        entity_type="Inventory",
        entity_id=inv.inventory_id,
        details={"org_id": org_id, "category": inv.category, "quantity": inv.quantity_total},
    )
    db.commit()
    db.refresh(inv)
    return _enrich_inventory([inv], db)[0]


@router.patch("/{inventory_id}", response_model=InventoryOut)
def update_inventory_item(
    inventory_id: str,
    payload: InventoryUpdate,
    current_user: User = Depends(require_roles("ngo", "admin")),
    db: Session = Depends(get_db),
):
    inv = db.query(Inventory).filter(Inventory.inventory_id == inventory_id).first()
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inventory item not found.")

    if payload.quantity_available is not None:
        if payload.quantity_available < 0:
            raise HTTPException(status_code=400, detail="Available quantity cannot be negative.")
        inv.quantity_available = payload.quantity_available
        inv.quantity_total = payload.quantity_available + inv.quantity_reserved
    if payload.safety_stock is not None:
        inv.safety_stock = payload.safety_stock
    if payload.status is not None:
        inv.status = payload.status
    if payload.expiry_date is not None:
        inv.expiry_date = payload.expiry_date
    inv.version += 1

    record_audit_log(
        db,
        actor=current_user,
        action="INVENTORY_UPDATED",
        entity_type="Inventory",
        entity_id=inv.inventory_id,
        details={"quantity_available": inv.quantity_available, "status": inv.status},
    )
    db.commit()
    db.refresh(inv)
    return _enrich_inventory([inv], db)[0]


@router.get("/shortages")
def get_inventory_shortages(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = detect_surplus_and_shortages(db)
    return {"shortages": data["shortages"], "count": len(data["shortages"])}


@router.get("/surplus")
def get_inventory_surplus(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = detect_surplus_and_shortages(db)
    return {"surpluses": data["surpluses"], "count": len(data["surpluses"])}


@router.get("/expiring")
def get_expiring_inventory(
    warning_days: int = Query(default=30, ge=1, le=365),
    notify: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return run_expiry_scan(db, warning_window_days=warning_days, notify=notify)

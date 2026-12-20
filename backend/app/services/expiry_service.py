"""Expiry monitoring, quarantine, and FEFO waste prevention service."""

from datetime import date
from typing import Any, Dict, List
from sqlalchemy.orm import Session

from app.algorithms.aid_sync import days_until_expiry
from app.integrations.aws_adapters import publish_sns_alert
from app.models.entities import Inventory, Organisation
from app.services.audit_service import create_notification


def run_expiry_scan(db: Session, warning_window_days: int = 21, notify: bool = False) -> Dict[str, Any]:
    """Scan perishable inventory, quarantine expired items, and flag near-expiry stock."""
    orgs = {o.org_id: o for o in db.query(Organisation).all()}
    items = db.query(Inventory).filter(Inventory.expiry_date.isnot(None)).all()

    expiring_soon: List[Dict[str, Any]] = []
    newly_expired: List[Dict[str, Any]] = []
    quarantined_units = 0
    saved_or_active_units = 0

    today = date.today()
    for inv in items:
        d_left = days_until_expiry(inv.expiry_date, today)
        if d_left is None:
            continue
        org = orgs.get(inv.org_id)
        org_name = org.name if org else inv.org_id

        if d_left < 0:
            if inv.status != "expired":
                inv.status = "expired"
                newly_expired.append(
                    {
                        "inventory_id": inv.inventory_id,
                        "item_name": inv.item_name,
                        "org_name": org_name,
                        "expiry_date": inv.expiry_date,
                        "quantity": inv.quantity_available,
                    }
                )
                if notify:
                    create_notification(
                        db,
                        role_target="ngo",
                        title=f"Expired Stock Quarantined: {inv.item_name}",
                        message=f"{inv.quantity_available} units at {org_name} expired on {inv.expiry_date} and were blocked from allocation.",
                        category="expiry",
                        severity="critical",
                        related_entity_id=inv.inventory_id,
                    )
                    publish_sns_alert(
                        "FrostLink Expired Inventory Alert",
                        f"Inventory {inv.inventory_id} ({inv.item_name}) at {org_name} expired on {inv.expiry_date}.",
                    )
            quarantined_units += inv.quantity_available
        elif d_left <= warning_window_days and inv.status == "available":
            saved_or_active_units += inv.quantity_available
            expiring_soon.append(
                {
                    "inventory_id": inv.inventory_id,
                    "org_id": inv.org_id,
                    "org_name": org_name,
                    "item_name": inv.item_name,
                    "category": inv.category,
                    "quantity_available": inv.quantity_available,
                    "expiry_date": inv.expiry_date,
                    "days_left": d_left,
                    "status": inv.status,
                    "fefo_action": "Prioritize immediate FEFO dispatch" if d_left <= 7 else "Schedule FEFO allocation",
                }
            )
            if notify and d_left <= 7:
                create_notification(
                    db,
                    role_target="ngo",
                    title=f"Near-Expiry FEFO Alert: {inv.item_name}",
                    message=f"{inv.quantity_available} units at {org_name} expire in {d_left} day(s) ({inv.expiry_date}).",
                    category="expiry",
                    severity="warning",
                    related_entity_id=inv.inventory_id,
                )

    if newly_expired or notify:
        db.commit()

    expiring_soon.sort(key=lambda x: x["days_left"])
    return {
        "expiring_soon": expiring_soon,
        "newly_expired": newly_expired,
        "quarantined_units": quarantined_units,
        "at_risk_units": saved_or_active_units,
    }

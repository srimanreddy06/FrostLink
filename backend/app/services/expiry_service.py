"""Expiry monitoring, quarantine, and FEFO waste prevention service."""

from datetime import date
from typing import Any, Dict, List

from app.algorithms.aid_sync import days_until_expiry
from app.repositories.base import FrostLinkStore
from app.services.audit_service import create_notification


def run_expiry_scan(store: FrostLinkStore, warning_window_days: int = 21, notify: bool = False) -> Dict[str, Any]:
    """Scan perishable inventory, quarantine expired items, and flag near-expiry stock."""
    orgs = {o["org_id"]: o for o in store.list_organisations()}
    items = store.list_inventory(has_expiry=True)

    expiring_soon: List[Dict[str, Any]] = []
    newly_expired: List[Dict[str, Any]] = []
    quarantined_units = 0
    at_risk_units = 0

    today = date.today()
    for inv in items:
        d_left = days_until_expiry(inv.get("expiry_date"), today)
        if d_left is None:
            continue
        org = orgs.get(inv["org_id"])
        org_name = org["name"] if org else inv["org_id"]
        avail = int(inv.get("quantity_available", 0))

        if d_left < 0:
            if inv.get("status") != "expired":
                store.update_inventory(inv["inventory_id"], {"status": "expired"})
                newly_expired.append(
                    {
                        "inventory_id": inv["inventory_id"],
                        "item_name": inv["item_name"],
                        "org_name": org_name,
                        "expiry_date": inv["expiry_date"],
                        "quantity": avail,
                    }
                )
                if notify:
                    create_notification(
                        store,
                        role_target="ngo",
                        title=f"Expired Stock Quarantined: {inv['item_name']}",
                        message=f"{avail} units at {org_name} expired on {inv['expiry_date']} and were blocked from allocation.",
                        category="expiry",
                        severity="critical",
                        related_entity_id=inv["inventory_id"],
                    )
            quarantined_units += avail
        elif d_left <= warning_window_days and inv.get("status") == "available":
            at_risk_units += avail
            expiring_soon.append(
                {
                    "inventory_id": inv["inventory_id"],
                    "org_id": inv["org_id"],
                    "org_name": org_name,
                    "item_name": inv["item_name"],
                    "category": inv["category"],
                    "quantity_available": avail,
                    "expiry_date": inv["expiry_date"],
                    "days_left": d_left,
                    "status": inv["status"],
                    "fefo_action": "Prioritize immediate FEFO dispatch" if d_left <= 7 else "Schedule FEFO allocation",
                }
            )
            if notify and d_left <= 7:
                create_notification(
                    store,
                    role_target="ngo",
                    title=f"Near-Expiry FEFO Alert: {inv['item_name']}",
                    message=f"{avail} units at {org_name} expire in {d_left} day(s) ({inv['expiry_date']}).",
                    category="expiry",
                    severity="warning",
                    related_entity_id=inv["inventory_id"],
                )

    expiring_soon.sort(key=lambda x: x["days_left"])
    return {
        "expiring_soon": expiring_soon,
        "newly_expired": newly_expired,
        "quarantined_units": quarantined_units,
        "at_risk_units": at_risk_units,
    }

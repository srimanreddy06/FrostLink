"""SQLAlchemy persistence implementation supporting both PostgreSQL (Neon) and SQLite (local dev)."""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models.entities import (
    Allocation,
    AuditLog,
    Complaint,
    Delivery,
    Donation,
    Inventory,
    Notification,
    Organisation,
    PasswordResetToken,
    QRVerificationToken,
    RefreshToken,
    ReliefRequest,
    ResourceTransfer,
    ScheduledJobLock,
    SystemSetting,
    User,
    Volunteer,
    WeatherSnapshot,
)
from app.repositories.base import FrostLinkStore


def _parse_dt(val: Any) -> Optional[datetime]:
    if val is None or isinstance(val, datetime):
        return val
    if isinstance(val, str):
        return datetime.fromisoformat(val)
    return None


def _row_to_dict(row: Any) -> Optional[Dict[str, Any]]:
    if row is None:
        return None
    out: Dict[str, Any] = {}
    for col in row.__table__.columns:
        val = getattr(row, col.name)
        if isinstance(val, datetime):
            out[col.name] = val.isoformat()
        else:
            out[col.name] = val
    return out


class SQLAlchemyStore(FrostLinkStore):
    """Unified repository backed by SQLAlchemy ORM (PostgreSQL / SQLite)."""

    def __init__(self, db: Session):
        self.db = db

    def close(self) -> None:
        self.db.close()

    # --- Users & Auth Tokens ---
    def get_user_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        return _row_to_dict(self.db.query(User).filter(User.user_id == user_id).first())

    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        return _row_to_dict(self.db.query(User).filter(User.email == email.lower()).first())

    def list_users(self) -> List[Dict[str, Any]]:
        return [_row_to_dict(u) for u in self.db.query(User).order_by(User.created_at.desc()).all()]

    def create_user(self, data: Dict[str, Any]) -> Dict[str, Any]:
        payload = {**data, "email": data["email"].lower()}
        if "created_at" in payload:
            payload["created_at"] = _parse_dt(payload["created_at"])
        if "approved_at" in payload:
            payload["approved_at"] = _parse_dt(payload["approved_at"])
        obj = User(**payload)
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj) or {}

    def update_user(self, user_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        obj = self.db.query(User).filter(User.user_id == user_id).first()
        if not obj:
            return None
        for k, v in updates.items():
            if k in ("approved_at", "created_at"):
                v = _parse_dt(v)
            setattr(obj, k, v)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj)

    def count_users(self) -> int:
        return self.db.query(User).count()

    def create_refresh_token(self, data: Dict[str, Any]) -> Dict[str, Any]:
        payload = {**data, "expires_at": _parse_dt(data["expires_at"])}
        obj = RefreshToken(**payload)
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj) or {}

    def get_refresh_token_by_hash(self, token_hash: str) -> Optional[Dict[str, Any]]:
        return _row_to_dict(self.db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first())

    def revoke_refresh_token(self, token_id: str) -> None:
        obj = self.db.query(RefreshToken).filter(RefreshToken.token_id == token_id).first()
        if obj:
            obj.is_revoked = True
            self.db.commit()

    def create_password_reset_token(self, data: Dict[str, Any]) -> Dict[str, Any]:
        payload = {**data, "expires_at": _parse_dt(data["expires_at"])}
        obj = PasswordResetToken(**payload)
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj) or {}

    def get_password_reset_token_by_hash(self, token_hash: str) -> Optional[Dict[str, Any]]:
        return _row_to_dict(self.db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == token_hash).first())

    def consume_password_reset_token_atomic(self, token_id: str) -> bool:
        updated = (
            self.db.query(PasswordResetToken)
            .filter(PasswordResetToken.token_id == token_id, PasswordResetToken.is_used == False)  # noqa: E712
            .update({PasswordResetToken.is_used: True}, synchronize_session=False)
        )
        self.db.commit()
        return updated == 1

    # --- Organisations ---
    def get_organisation(self, org_id: str) -> Optional[Dict[str, Any]]:
        return _row_to_dict(self.db.query(Organisation).filter(Organisation.org_id == org_id).first())

    def list_organisations(
        self,
        *,
        org_type: Optional[str] = None,
        area_code: Optional[str] = None,
        verified: Optional[bool] = None,
    ) -> List[Dict[str, Any]]:
        q = self.db.query(Organisation)
        if org_type is not None:
            q = q.filter(Organisation.org_type == org_type)
        if area_code is not None:
            q = q.filter(Organisation.area_code == area_code)
        if verified is not None:
            q = q.filter(Organisation.verified == verified)  # noqa: E712
        return [_row_to_dict(o) for o in q.order_by(Organisation.area_code.asc()).all()]

    def create_organisation(self, data: Dict[str, Any]) -> Dict[str, Any]:
        obj = Organisation(**data)
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj) or {}

    def update_organisation(self, org_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        obj = self.db.query(Organisation).filter(Organisation.org_id == org_id).first()
        if not obj:
            return None
        for k, v in updates.items():
            setattr(obj, k, v)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj)

    # --- Donations ---
    def get_donation(self, donation_id: str) -> Optional[Dict[str, Any]]:
        return _row_to_dict(self.db.query(Donation).filter(Donation.donation_id == donation_id).first())

    def list_donations(
        self,
        *,
        donor_id: Optional[str] = None,
        target_org_id: Optional[str] = None,
        status: Optional[str] = None,
        category: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        q = self.db.query(Donation)
        if donor_id:
            q = q.filter(Donation.donor_id == donor_id)
        if target_org_id:
            q = q.filter((Donation.target_org_id == target_org_id) | (Donation.target_org_id.is_(None)))
        if status:
            q = q.filter(Donation.status == status)
        if category:
            q = q.filter(Donation.category == category)
        return [_row_to_dict(d) for d in q.order_by(Donation.created_at.desc()).all()]

    def create_donation(self, data: Dict[str, Any]) -> Dict[str, Any]:
        obj = Donation(**data)
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj) or {}

    def update_donation(self, donation_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        obj = self.db.query(Donation).filter(Donation.donation_id == donation_id).first()
        if not obj:
            return None
        for k, v in updates.items():
            setattr(obj, k, v)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj)

    # --- Inventory ---
    def get_inventory(self, inventory_id: str) -> Optional[Dict[str, Any]]:
        return _row_to_dict(self.db.query(Inventory).filter(Inventory.inventory_id == inventory_id).first())

    def get_inventory_by_source_donation(self, donation_id: str) -> Optional[Dict[str, Any]]:
        return _row_to_dict(self.db.query(Inventory).filter(Inventory.source_donation_id == donation_id).first())

    def list_inventory(
        self,
        *,
        org_id: Optional[str] = None,
        category: Optional[str] = None,
        status: Optional[str] = None,
        has_expiry: bool = False,
    ) -> List[Dict[str, Any]]:
        q = self.db.query(Inventory)
        if org_id:
            q = q.filter(Inventory.org_id == org_id)
        if category:
            q = q.filter(Inventory.category == category)
        if status:
            q = q.filter(Inventory.status == status)
        if has_expiry:
            q = q.filter(Inventory.expiry_date.isnot(None))
        return [_row_to_dict(i) for i in q.order_by(Inventory.updated_at.desc()).all()]

    def create_inventory(self, data: Dict[str, Any]) -> Dict[str, Any]:
        obj = Inventory(**data)
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj) or {}

    def update_inventory(self, inventory_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        obj = self.db.query(Inventory).filter(Inventory.inventory_id == inventory_id).first()
        if not obj:
            return None
        for k, v in updates.items():
            setattr(obj, k, v)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj)

    def _reserve_no_commit(self, inventory_id: str, quantity: int, min_available: Optional[int] = None) -> Inventory:
        if quantity <= 0:
            raise ValueError("Reservation quantity must be positive.")
        inv = self.db.query(Inventory).filter(Inventory.inventory_id == inventory_id).first()
        if not inv:
            raise ValueError(f"Inventory item {inventory_id} not found.")
        if inv.status != "available":
            raise ValueError(f"Inventory item {inventory_id} is '{inv.status}' and cannot be allocated.")
        required_avail = min_available if min_available is not None else quantity
        if inv.quantity_available < required_avail:
            raise ValueError(
                f"Insufficient available stock in {inventory_id}: need {required_avail}, available {inv.quantity_available}."
            )
        expected_version = inv.version
        updated = (
            self.db.query(Inventory)
            .filter(
                Inventory.inventory_id == inventory_id,
                Inventory.version == expected_version,
                Inventory.quantity_available >= required_avail,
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
        if updated != 1:
            self.db.rollback()
            raise ValueError("Concurrent inventory update detected; reservation aborted.")
        self.db.flush()
        self.db.refresh(inv)
        return inv

    def reserve_inventory_atomic(self, inventory_id: str, quantity: int) -> Dict[str, Any]:
        inv = self._reserve_no_commit(inventory_id, quantity)
        self.db.commit()
        self.db.refresh(inv)
        return _row_to_dict(inv) or {}

    def consume_reserved_inventory_atomic(self, inventory_id: str, quantity: int) -> Optional[Dict[str, Any]]:
        inv = self.db.query(Inventory).filter(Inventory.inventory_id == inventory_id).first()
        if not inv:
            return None
        inv.quantity_reserved = max(0, inv.quantity_reserved - quantity)
        inv.quantity_total = max(0, inv.quantity_total - quantity)
        inv.version += 1
        self.db.commit()
        self.db.refresh(inv)
        return _row_to_dict(inv)

    def credit_inventory_atomic(self, inventory_id: str, quantity: int) -> Optional[Dict[str, Any]]:
        inv = self.db.query(Inventory).filter(Inventory.inventory_id == inventory_id).first()
        if not inv:
            return None
        inv.quantity_total += quantity
        inv.quantity_available += quantity
        inv.version += 1
        self.db.commit()
        self.db.refresh(inv)
        return _row_to_dict(inv)

    # --- Relief Requests ---
    def get_request(self, request_id: str) -> Optional[Dict[str, Any]]:
        return _row_to_dict(self.db.query(ReliefRequest).filter(ReliefRequest.request_id == request_id).first())

    def list_requests(
        self,
        *,
        requester_id: Optional[str] = None,
        org_id: Optional[str] = None,
        status_in: Optional[List[str]] = None,
        status_neq: Optional[str] = None,
        area_code: Optional[str] = None,
        category: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        q = self.db.query(ReliefRequest)
        if requester_id:
            q = q.filter(ReliefRequest.requester_id == requester_id)
        if org_id:
            q = q.filter(ReliefRequest.org_id == org_id)
        if status_in:
            q = q.filter(ReliefRequest.status.in_(status_in))
        if status_neq:
            q = q.filter(ReliefRequest.status != status_neq)
        if area_code:
            q = q.filter(ReliefRequest.area_code == area_code)
        if category:
            q = q.filter(ReliefRequest.category == category)
        return [_row_to_dict(r) for r in q.order_by(ReliefRequest.urgency_score.desc()).all()]

    def create_request(self, data: Dict[str, Any]) -> Dict[str, Any]:
        payload = {**data}
        if "submitted_at" in payload:
            payload["submitted_at"] = _parse_dt(payload["submitted_at"])
        obj = ReliefRequest(**payload)
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj) or {}

    def update_request(self, request_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        obj = self.db.query(ReliefRequest).filter(ReliefRequest.request_id == request_id).first()
        if not obj:
            return None
        for k, v in updates.items():
            setattr(obj, k, v)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj)

    # --- Allocations ---
    def get_allocation(self, allocation_id: str) -> Optional[Dict[str, Any]]:
        return _row_to_dict(self.db.query(Allocation).filter(Allocation.allocation_id == allocation_id).first())

    def find_recommended_allocation(self, request_id: str, inventory_id: str) -> Optional[Dict[str, Any]]:
        return _row_to_dict(
            self.db.query(Allocation)
            .filter(
                Allocation.request_id == request_id,
                Allocation.inventory_id == inventory_id,
                Allocation.status == "Recommended",
            )
            .first()
        )

    def list_allocations(self, *, status: Optional[str] = None) -> List[Dict[str, Any]]:
        q = self.db.query(Allocation)
        if status:
            q = q.filter(Allocation.status == status)
        return [_row_to_dict(a) for a in q.order_by(Allocation.matching_score.desc(), Allocation.created_at.desc()).all()]

    def create_allocation(self, data: Dict[str, Any]) -> Dict[str, Any]:
        obj = Allocation(**data)
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj) or {}

    def update_allocation(self, allocation_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        obj = self.db.query(Allocation).filter(Allocation.allocation_id == allocation_id).first()
        if not obj:
            return None
        for k, v in updates.items():
            setattr(obj, k, v)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj)

    def approve_allocation_atomic(
        self,
        *,
        allocation_id: str,
        inventory_id: str,
        quantity: int,
        allocation_updates: Dict[str, Any],
        delivery_data: Dict[str, Any],
    ) -> Dict[str, Any]:
        alloc = self.db.query(Allocation).filter(Allocation.allocation_id == allocation_id).first()
        if not alloc:
            raise ValueError("Allocation not found.")
        if alloc.status != "Recommended":
            raise ValueError(f"Allocation is already '{alloc.status}' and cannot be approved again.")
        self._reserve_no_commit(inventory_id, quantity)
        for k, v in allocation_updates.items():
            setattr(alloc, k, v)
        self.db.add(Delivery(**delivery_data))
        self.db.commit()
        self.db.refresh(alloc)
        return _row_to_dict(alloc) or {}

    # --- Resource Transfers ---
    def get_transfer(self, transfer_id: str) -> Optional[Dict[str, Any]]:
        return _row_to_dict(self.db.query(ResourceTransfer).filter(ResourceTransfer.transfer_id == transfer_id).first())

    def list_transfers(self, *, status: Optional[str] = None) -> List[Dict[str, Any]]:
        q = self.db.query(ResourceTransfer)
        if status:
            q = q.filter(ResourceTransfer.status == status)
        return [_row_to_dict(t) for t in q.order_by(ResourceTransfer.created_at.desc()).all()]

    def create_transfer(self, data: Dict[str, Any]) -> Dict[str, Any]:
        obj = ResourceTransfer(**data)
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj) or {}

    def update_transfer(self, transfer_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        obj = self.db.query(ResourceTransfer).filter(ResourceTransfer.transfer_id == transfer_id).first()
        if not obj:
            return None
        for k, v in updates.items():
            setattr(obj, k, v)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj)

    def approve_transfer_atomic(
        self,
        *,
        transfer_id: str,
        inventory_id: str,
        quantity: int,
        safety_stock: int,
        transfer_updates: Dict[str, Any],
        delivery_data: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        trf = self.db.query(ResourceTransfer).filter(ResourceTransfer.transfer_id == transfer_id).first()
        if not trf:
            raise ValueError("Transfer not found.")
        if trf.status not in ("Recommended", "Requested"):
            raise ValueError(f"Transfer is already '{trf.status}'.")
        self._reserve_no_commit(inventory_id, quantity, min_available=quantity + safety_stock)
        for k, v in transfer_updates.items():
            setattr(trf, k, v)
        if delivery_data:
            self.db.add(Delivery(**delivery_data))
        self.db.commit()
        self.db.refresh(trf)
        return _row_to_dict(trf) or {}

    # --- Deliveries ---
    def get_delivery(self, delivery_id: str) -> Optional[Dict[str, Any]]:
        return _row_to_dict(self.db.query(Delivery).filter(Delivery.delivery_id == delivery_id).first())

    def get_delivery_by_transfer(self, transfer_id: str) -> Optional[Dict[str, Any]]:
        return _row_to_dict(self.db.query(Delivery).filter(Delivery.transfer_id == transfer_id).first())

    def list_deliveries(self, *, status: Optional[str] = None) -> List[Dict[str, Any]]:
        q = self.db.query(Delivery)
        if status:
            q = q.filter(Delivery.status == status)
        return [_row_to_dict(d) for d in q.order_by(Delivery.created_at.desc()).all()]

    def create_delivery(self, data: Dict[str, Any]) -> Dict[str, Any]:
        obj = Delivery(**data)
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj) or {}

    def update_delivery(self, delivery_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        obj = self.db.query(Delivery).filter(Delivery.delivery_id == delivery_id).first()
        if not obj:
            return None
        for k, v in updates.items():
            setattr(obj, k, v)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj)

    # --- Volunteers ---
    def get_volunteer(self, volunteer_id: str) -> Optional[Dict[str, Any]]:
        return _row_to_dict(self.db.query(Volunteer).filter(Volunteer.volunteer_id == volunteer_id).first())

    def get_volunteer_by_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        return _row_to_dict(self.db.query(Volunteer).filter(Volunteer.user_id == user_id).first())

    def list_volunteers(self) -> List[Dict[str, Any]]:
        return [_row_to_dict(v) for v in self.db.query(Volunteer).all()]

    def create_volunteer(self, data: Dict[str, Any]) -> Dict[str, Any]:
        obj = Volunteer(**data)
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj) or {}

    def update_volunteer(self, volunteer_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        obj = self.db.query(Volunteer).filter(Volunteer.volunteer_id == volunteer_id).first()
        if not obj:
            return None
        for k, v in updates.items():
            setattr(obj, k, v)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj)

    # --- QR Tokens ---
    def get_qr_token(self, token_id: str) -> Optional[Dict[str, Any]]:
        return _row_to_dict(self.db.query(QRVerificationToken).filter(QRVerificationToken.token_id == token_id).first())

    def create_qr_token(self, data: Dict[str, Any]) -> Dict[str, Any]:
        payload = {k: v for k, v in data.items() if k != "expires_at_epoch"}
        if "expires_at" in payload:
            payload["expires_at"] = _parse_dt(payload["expires_at"])
        obj = QRVerificationToken(**payload)
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj) or {}

    def consume_qr_token_atomic(self, token_id: str, used_at: str, used_by: str) -> Dict[str, Any]:
        dt = _parse_dt(used_at) or datetime.now(timezone.utc)
        updated = (
            self.db.query(QRVerificationToken)
            .filter(QRVerificationToken.token_id == token_id, QRVerificationToken.is_used == False)  # noqa: E712
            .update(
                {
                    QRVerificationToken.is_used: True,
                    QRVerificationToken.used_at: dt,
                    QRVerificationToken.used_by: used_by,
                },
                synchronize_session=False,
            )
        )
        if updated != 1:
            self.db.rollback()
            raise ValueError("Duplicate confirmation blocked: this QR token has already been used.")
        self.db.commit()
        return self.get_qr_token(token_id) or {}

    # --- Weather Snapshots ---
    def upsert_weather_snapshot(self, snapshot_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        existing = self.db.query(WeatherSnapshot).filter(WeatherSnapshot.snapshot_id == snapshot_id).first()
        payload = {**data, "snapshot_id": snapshot_id}
        if "recorded_at" in payload:
            payload["recorded_at"] = _parse_dt(payload["recorded_at"])
        if existing:
            for k, v in payload.items():
                setattr(existing, k, v)
            self.db.commit()
            self.db.refresh(existing)
            return _row_to_dict(existing) or {}
        obj = WeatherSnapshot(**payload)
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj) or {}

    def list_weather_snapshots(self) -> List[Dict[str, Any]]:
        return [_row_to_dict(w) for w in self.db.query(WeatherSnapshot).all()]

    # --- Notifications ---
    def get_notification(self, notification_id: str) -> Optional[Dict[str, Any]]:
        return _row_to_dict(self.db.query(Notification).filter(Notification.notification_id == notification_id).first())

    def list_notifications(self, *, user_id: str, role: str, limit: int = 50) -> List[Dict[str, Any]]:
        items = (
            self.db.query(Notification)
            .filter(
                (Notification.user_id == user_id)
                | (Notification.role_target == role)
                | ((Notification.user_id.is_(None)) & (Notification.role_target.is_(None)))
            )
            .order_by(Notification.created_at.desc())
            .limit(limit)
            .all()
        )
        return [_row_to_dict(n) for n in items]

    def create_notification(self, data: Dict[str, Any]) -> Dict[str, Any]:
        obj = Notification(**data)
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj) or {}

    def mark_notification_read(self, notification_id: str) -> Optional[Dict[str, Any]]:
        obj = self.db.query(Notification).filter(Notification.notification_id == notification_id).first()
        if not obj:
            return None
        obj.is_read = True
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj)

    # --- Audit Logs ---
    def create_audit_log(self, data: Dict[str, Any]) -> Dict[str, Any]:
        obj = AuditLog(**data)
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj) or {}

    def list_audit_logs(self, limit: int = 80) -> List[Dict[str, Any]]:
        items = self.db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(min(200, limit)).all()
        return [_row_to_dict(a) for a in items]

    # --- System Settings & Job Locks ---
    def get_setting(self, key: str) -> Optional[Dict[str, Any]]:
        return _row_to_dict(self.db.query(SystemSetting).filter(SystemSetting.key == key).first())

    def set_setting(self, key: str, value: Dict[str, Any], updated_by: Optional[str] = None) -> Dict[str, Any]:
        existing = self.db.query(SystemSetting).filter(SystemSetting.key == key).first()
        if existing:
            existing.value = value
            existing.updated_by = updated_by
            self.db.commit()
            self.db.refresh(existing)
            return _row_to_dict(existing) or {}
        obj = SystemSetting(key=key, value=value, updated_by=updated_by)
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj) or {}

    def acquire_job_lock(self, job_name: str, lock_seconds: int = 300) -> bool:
        now = datetime.now(timezone.utc)
        lock_until = now + timedelta(seconds=lock_seconds)
        existing = self.db.query(ScheduledJobLock).filter(ScheduledJobLock.job_name == job_name).first()
        if not existing:
            self.db.add(
                ScheduledJobLock(
                    job_name=job_name,
                    last_run_at=now,
                    locked_until=lock_until,
                    last_status="running",
                )
            )
            try:
                self.db.commit()
                return True
            except Exception:
                self.db.rollback()
                return False

        updated = (
            self.db.query(ScheduledJobLock)
            .filter(
                ScheduledJobLock.job_name == job_name,
                (ScheduledJobLock.locked_until.is_(None)) | (ScheduledJobLock.locked_until < now),
            )
            .update(
                {
                    ScheduledJobLock.locked_until: lock_until,
                    ScheduledJobLock.last_run_at: now,
                    ScheduledJobLock.last_status: "running",
                },
                synchronize_session=False,
            )
        )
        self.db.commit()
        return updated == 1

    def release_job_lock(self, job_name: str, status: str, details: Optional[Dict[str, Any]] = None) -> None:
        now = datetime.now(timezone.utc)
        obj = self.db.query(ScheduledJobLock).filter(ScheduledJobLock.job_name == job_name).first()
        if obj:
            obj.locked_until = now
            obj.last_status = status
            obj.details = details or {}
            self.db.commit()

    # --- Complaints ---
    def get_complaint(self, complaint_id: str) -> Optional[Dict[str, Any]]:
        return _row_to_dict(self.db.query(Complaint).filter(Complaint.complaint_id == complaint_id).first())

    def list_complaints(self, *, reporter_id: Optional[str] = None) -> List[Dict[str, Any]]:
        q = self.db.query(Complaint)
        if reporter_id:
            q = q.filter(Complaint.reporter_id == reporter_id)
        return [_row_to_dict(c) for c in q.order_by(Complaint.created_at.desc()).all()]

    def create_complaint(self, data: Dict[str, Any]) -> Dict[str, Any]:
        obj = Complaint(**data)
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj) or {}

    def update_complaint(self, complaint_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        obj = self.db.query(Complaint).filter(Complaint.complaint_id == complaint_id).first()
        if not obj:
            return None
        for k, v in updates.items():
            setattr(obj, k, v)
        self.db.commit()
        self.db.refresh(obj)
        return _row_to_dict(obj)

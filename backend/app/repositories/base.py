"""Unified SQLAlchemy persistence interface for PostgreSQL (production) and SQLite (local dev)."""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class FrostLinkStore(ABC):
    """Repository contract backed by SQLAlchemy ORM (PostgreSQL / SQLite)."""

    def close(self) -> None:
        return None

    # --- Users & Auth Tokens ---
    @abstractmethod
    def get_user_by_id(self, user_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def list_users(self) -> List[Dict[str, Any]]: ...

    @abstractmethod
    def create_user(self, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    def update_user(self, user_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def count_users(self) -> int: ...

    @abstractmethod
    def create_refresh_token(self, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    def get_refresh_token_by_hash(self, token_hash: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def revoke_refresh_token(self, token_id: str) -> None: ...

    @abstractmethod
    def create_password_reset_token(self, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    def get_password_reset_token_by_hash(self, token_hash: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def consume_password_reset_token_atomic(self, token_id: str) -> bool: ...

    # --- Organisations ---
    @abstractmethod
    def get_organisation(self, org_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def list_organisations(
        self,
        *,
        org_type: Optional[str] = None,
        area_code: Optional[str] = None,
        verified: Optional[bool] = None,
    ) -> List[Dict[str, Any]]: ...

    @abstractmethod
    def create_organisation(self, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    def update_organisation(self, org_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

    # --- Donations ---
    @abstractmethod
    def get_donation(self, donation_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def list_donations(
        self,
        *,
        donor_id: Optional[str] = None,
        target_org_id: Optional[str] = None,
        status: Optional[str] = None,
        category: Optional[str] = None,
    ) -> List[Dict[str, Any]]: ...

    @abstractmethod
    def create_donation(self, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    def update_donation(self, donation_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

    # --- Inventory ---
    @abstractmethod
    def get_inventory(self, inventory_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def get_inventory_by_source_donation(self, donation_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def list_inventory(
        self,
        *,
        org_id: Optional[str] = None,
        category: Optional[str] = None,
        status: Optional[str] = None,
        has_expiry: bool = False,
    ) -> List[Dict[str, Any]]: ...

    @abstractmethod
    def create_inventory(self, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    def update_inventory(self, inventory_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def reserve_inventory_atomic(self, inventory_id: str, quantity: int) -> Dict[str, Any]: ...

    @abstractmethod
    def consume_reserved_inventory_atomic(self, inventory_id: str, quantity: int) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def credit_inventory_atomic(self, inventory_id: str, quantity: int) -> Optional[Dict[str, Any]]: ...

    # --- Relief Requests ---
    @abstractmethod
    def get_request(self, request_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def list_requests(
        self,
        *,
        requester_id: Optional[str] = None,
        org_id: Optional[str] = None,
        status_in: Optional[List[str]] = None,
        status_neq: Optional[str] = None,
        area_code: Optional[str] = None,
        category: Optional[str] = None,
    ) -> List[Dict[str, Any]]: ...

    @abstractmethod
    def create_request(self, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    def update_request(self, request_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

    # --- Allocations ---
    @abstractmethod
    def get_allocation(self, allocation_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def find_recommended_allocation(self, request_id: str, inventory_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def list_allocations(self, *, status: Optional[str] = None) -> List[Dict[str, Any]]: ...

    @abstractmethod
    def create_allocation(self, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    def update_allocation(self, allocation_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def approve_allocation_atomic(
        self,
        *,
        allocation_id: str,
        inventory_id: str,
        quantity: int,
        allocation_updates: Dict[str, Any],
        delivery_data: Dict[str, Any],
    ) -> Dict[str, Any]: ...

    # --- Resource Transfers ---
    @abstractmethod
    def get_transfer(self, transfer_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def list_transfers(self, *, status: Optional[str] = None) -> List[Dict[str, Any]]: ...

    @abstractmethod
    def create_transfer(self, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    def update_transfer(self, transfer_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def approve_transfer_atomic(
        self,
        *,
        transfer_id: str,
        inventory_id: str,
        quantity: int,
        safety_stock: int,
        transfer_updates: Dict[str, Any],
        delivery_data: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]: ...

    # --- Deliveries ---
    @abstractmethod
    def get_delivery(self, delivery_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def get_delivery_by_transfer(self, transfer_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def list_deliveries(self, *, status: Optional[str] = None) -> List[Dict[str, Any]]: ...

    @abstractmethod
    def create_delivery(self, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    def update_delivery(self, delivery_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

    # --- Volunteers ---
    @abstractmethod
    def get_volunteer(self, volunteer_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def get_volunteer_by_user(self, user_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def list_volunteers(self) -> List[Dict[str, Any]]: ...

    @abstractmethod
    def create_volunteer(self, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    def update_volunteer(self, volunteer_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

    # --- QR Tokens ---
    @abstractmethod
    def get_qr_token(self, token_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def create_qr_token(self, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    def consume_qr_token_atomic(self, token_id: str, used_at: str, used_by: str) -> Dict[str, Any]: ...

    # --- Weather Snapshots ---
    @abstractmethod
    def upsert_weather_snapshot(self, snapshot_id: str, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    def list_weather_snapshots(self) -> List[Dict[str, Any]]: ...

    # --- Notifications ---
    @abstractmethod
    def get_notification(self, notification_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def list_notifications(self, *, user_id: str, role: str, limit: int = 50) -> List[Dict[str, Any]]: ...

    @abstractmethod
    def create_notification(self, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    def mark_notification_read(self, notification_id: str) -> Optional[Dict[str, Any]]: ...

    # --- Audit Logs ---
    @abstractmethod
    def create_audit_log(self, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    def list_audit_logs(self, limit: int = 80) -> List[Dict[str, Any]]: ...

    # --- System Settings & Job Locks ---
    @abstractmethod
    def get_setting(self, key: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def set_setting(self, key: str, value: Dict[str, Any], updated_by: Optional[str] = None) -> Dict[str, Any]: ...

    @abstractmethod
    def acquire_job_lock(self, job_name: str, lock_seconds: int = 300) -> bool: ...

    @abstractmethod
    def release_job_lock(self, job_name: str, status: str, details: Optional[Dict[str, Any]] = None) -> None: ...

    # --- Complaints ---
    @abstractmethod
    def get_complaint(self, complaint_id: str) -> Optional[Dict[str, Any]]: ...

    @abstractmethod
    def list_complaints(self, *, reporter_id: Optional[str] = None) -> List[Dict[str, Any]]: ...

    @abstractmethod
    def create_complaint(self, data: Dict[str, Any]) -> Dict[str, Any]: ...

    @abstractmethod
    def update_complaint(self, complaint_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]: ...

"""Audit logging and notification creation helpers."""

from typing import Any, Dict, Optional
import uuid
from sqlalchemy.orm import Session

from app.models.entities import AuditLog, Notification, User


def record_audit_log(
    db: Session,
    *,
    actor: Optional[User],
    action: str,
    entity_type: str,
    entity_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None,
) -> AuditLog:
    """Persist an immutable audit log entry for security and accountability."""
    entry = AuditLog(
        log_id=str(uuid.uuid4()),
        actor_id=actor.user_id if actor else None,
        actor_email=actor.email if actor else "system",
        actor_role=actor.role if actor else "system",
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details or {},
        ip_address=ip_address,
    )
    db.add(entry)
    return entry


def create_notification(
    db: Session,
    *,
    title: str,
    message: str,
    category: str = "system",
    severity: str = "info",
    user_id: Optional[str] = None,
    role_target: Optional[str] = None,
    related_entity_id: Optional[str] = None,
) -> Notification:
    """Create an in-app notification targeted to a user or role."""
    notif = Notification(
        notification_id=f"NTF-{uuid.uuid4().hex[:8].upper()}",
        user_id=user_id,
        role_target=role_target,
        title=title,
        message=message,
        category=category,
        severity=severity,
        related_entity_id=related_entity_id,
    )
    db.add(notif)
    return notif

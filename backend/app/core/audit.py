"""Audit logging helper - records who did what, in which workspace."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog


def log_audit(
    db: Session,
    *,
    action: str,
    user_id: int | None = None,
    workspace_id: int | None = None,
    entity_type: str = "",
    entity_id: str | int = "",
    details: dict[str, Any] | None = None,
    message: str = "",
    ip_address: str = "",
) -> AuditLog:
    """Append an audit entry. Never pass secrets in `details`."""
    entry = AuditLog(
        action=action,
        user_id=user_id,
        workspace_id=workspace_id,
        entity_type=entity_type,
        entity_id=str(entity_id),
        details=details or {},
        message=message,
        ip_address=ip_address,
    )
    db.add(entry)
    return entry

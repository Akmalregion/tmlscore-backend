"""High-level audit helper used by services and endpoints.

Every security-relevant action (login, register, logout, password reset, token
refresh, ...) writes one immutable row to ``audit_logs`` so the platform can
answer "who did what, from where, when".
"""

from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.repositories.audit_repository import AuditLogRepository


def record_audit(
    db: Session,
    action: str,
    *,
    user_id: int | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
    request: Request | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Persist one audit entry; IP and user-agent are taken from the request."""
    ip_address = request.client.host if request and request.client else None
    user_agent = request.headers.get("user-agent") if request else None
    AuditLogRepository(db).add_entry(
        action=action,
        user_id=user_id,
        entity_type=entity_type,
        entity_id=entity_id,
        ip_address=ip_address,
        user_agent=user_agent,
        details=details,
    )

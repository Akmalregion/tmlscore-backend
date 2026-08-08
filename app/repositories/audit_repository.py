"""Repository for the append-only audit log."""

from typing import Any

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.repositories.base import BaseRepository


class AuditLogRepository(BaseRepository[AuditLog]):
    """Audit-trail access: append-only writes plus ownership-scoped reads."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, AuditLog)

    def add_entry(
        self,
        *,
        action: str,
        user_id: int | None = None,
        entity_type: str | None = None,
        entity_id: int | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> AuditLog:
        """Persist one audit entry and return it with generated fields loaded."""
        entry = AuditLog(
            action=action,
            user_id=user_id,
            entity_type=entity_type,
            entity_id=entity_id,
            ip_address=ip_address,
            user_agent=user_agent,
            details=details,
        )
        self.db.add(entry)
        self.db.commit()
        self.db.refresh(entry)
        return entry

    def list_for_user(
        self, user_id: int, *, skip: int = 0, limit: int = 50
    ) -> list[AuditLog]:
        """Return a user's own audit events, newest first.

        Every row is filtered by ``user_id`` so users can only ever see their
        own activity — other users' audit logs are never exposed.
        """
        return (
            self.db.query(AuditLog)
            .filter(AuditLog.user_id == user_id)
            .order_by(AuditLog.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def count_for_user(self, user_id: int) -> int:
        """Count the user's own audit events."""
        return self.db.query(AuditLog).filter(AuditLog.user_id == user_id).count()

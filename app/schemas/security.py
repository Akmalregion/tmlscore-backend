"""Pydantic schemas for the Security Center endpoints (/users/me/sessions, /users/me/audit)."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class SessionRead(BaseModel):
    """One login session as shown to the owning user in the Security Center."""

    id: int
    ip_address: str | None = None
    user_agent: str | None = None
    created_at: datetime | None = None
    expires_at: datetime | None = None
    revoked_at: datetime | None = None
    is_active: bool = False

    model_config = ConfigDict(from_attributes=True)


class SessionList(BaseModel):
    """Paginated list of the caller's own sessions."""

    total: int
    items: list[SessionRead]


class AuditEventRead(BaseModel):
    """One audit-log row scoped to the caller's own account."""

    id: int
    action: str
    entity_type: str | None = None
    entity_id: int | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    details: dict[str, Any] | None = None
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class AuditEventList(BaseModel):
    """Paginated list of the caller's own audit events."""

    total: int
    items: list[AuditEventRead]

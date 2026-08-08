"""Pydantic schemas for the /disputes endpoints.

The ``type`` field is validated at the schema layer (422 for unknown values)
and again in the service (defense in depth). Statuses follow the lifecycle
``OPEN -> UNDER_REVIEW -> RESOLVED | REJECTED``; clients only ever read them
for now — there is deliberately no user-facing status mutation yet.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.dispute import DISPUTE_STATUSES, DISPUTE_TYPES

DisputeType = Literal[*DISPUTE_TYPES]
DisputeStatus = Literal[*DISPUTE_STATUSES]


class DisputeCreate(BaseModel):
    """A new dispute submitted by the current user."""

    type: DisputeType
    description: str = Field(..., min_length=1, max_length=4000)


class DisputeRead(BaseModel):
    """One dispute belonging to the current user."""

    id: int
    user_id: int
    type: str
    description: str
    status: DisputeStatus
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class DisputeList(BaseModel):
    """Paginated list of the user's disputes, newest first."""

    total: int
    items: list[DisputeRead]

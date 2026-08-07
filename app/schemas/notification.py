"""Notification Pydantic schemas for the /users/me/notifications endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class NotificationRead(BaseModel):
    id: int
    type: str
    title: str
    body: str | None = None
    is_read: bool = False
    read_at: datetime | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class NotificationList(BaseModel):
    total: int
    unread_count: int
    items: list[NotificationRead]


class UnreadCountResponse(BaseModel):
    unread_count: int
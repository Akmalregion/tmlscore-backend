"""User-preference Pydantic schemas for the /users/me/preferences endpoints."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# Supported themes and languages validated at the API boundary.
Theme = Literal["light", "dark", "system"]


class UserPreferenceBase(BaseModel):
    currency: str = Field(default="UZS", min_length=3, max_length=10)
    language: str = Field(default="uz", min_length=2, max_length=10)
    theme: Theme = "system"
    email_notifications: bool = True
    sms_notifications: bool = False
    score_change_alerts: bool = True


class UserPreferenceUpdate(BaseModel):
    """Partial update; only the fields explicitly sent are applied."""

    currency: str | None = Field(default=None, min_length=3, max_length=10)
    language: str | None = Field(default=None, min_length=2, max_length=10)
    theme: Theme | None = None
    email_notifications: bool | None = None
    sms_notifications: bool | None = None
    score_change_alerts: bool | None = None


class UserPreferenceRead(UserPreferenceBase):
    id: int
    user_id: int

    model_config = ConfigDict(from_attributes=True)
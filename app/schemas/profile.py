"""Profile-related Pydantic schemas (password change, avatar upload)."""

from pydantic import BaseModel, Field


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class AvatarResponse(BaseModel):
    message: str
    avatar_url: str | None = None
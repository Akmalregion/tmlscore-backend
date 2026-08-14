"""Auth-related Pydantic schemas: request/response models for the auth API."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.user import EMAIL_PATTERN, UserRead


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255, pattern=EMAIL_PATTERN)
    password: str = Field(..., min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds until the access token expires


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., min_length=16, max_length=512)


class LogoutRequest(BaseModel):
    refresh_token: str = Field(..., min_length=16, max_length=512)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255, pattern=EMAIL_PATTERN)


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=1, max_length=4096)
    new_password: str = Field(..., min_length=8, max_length=128)


class MessageResponse(BaseModel):
    message: str
    detail: dict | None = None


class RegisterResponse(BaseModel):
    user: UserRead
    # Development returns the token so demo/tests/e2e work without email.
    # Production sets this to None (email delivery is still future work).
    verification_token: str | None = None


class UserMe(BaseModel):
    id: int
    email: str
    first_name: str
    last_name: str
    phone: str
    role: str
    is_active: bool
    is_email_verified: bool
    avatar_url: str | None = None
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


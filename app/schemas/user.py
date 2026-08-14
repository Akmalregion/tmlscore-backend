from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.pii import decrypt_optional

# Shared email regex used across user and auth schemas.
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class UserBase(BaseModel):
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    email: str = Field(
        ...,
        min_length=3,
        max_length=255,
        pattern=EMAIL_PATTERN,
    )
    phone: str = Field(..., min_length=7, max_length=30)
    birth_date: date
    # Optional since Phase 7: public launch can turn passport collection off
    # (COLLECT_PASSPORT=false) so registration never asks for this PII field.
    # The default remains required for closed-beta compatibility.
    passport_number: str | None = Field(default=None, min_length=5, max_length=20)
    monthly_income: int = Field(..., ge=0)
    employment_status: str = Field(..., min_length=2, max_length=50)


class UserCreate(UserBase):
    password: str = Field(..., min_length=8, max_length=128)


class UserUpdate(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    email: str | None = Field(
        default=None,
        min_length=3,
        max_length=255,
        pattern=EMAIL_PATTERN,
    )
    phone: str | None = Field(default=None, min_length=7, max_length=30)
    birth_date: date | None = None
    passport_number: str | None = Field(default=None, min_length=5, max_length=20)
    monthly_income: int | None = Field(default=None, ge=0)
    employment_status: str | None = Field(default=None, min_length=2, max_length=50)


class UserRead(UserBase):
    id: int
    role: str = "user"
    avatar_url: str | None = None
    is_active: bool = True
    is_email_verified: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)

    @field_validator("passport_number", mode="before")
    @classmethod
    def _decrypt_passport_for_api(cls, value: str | None) -> str | None:
        """Decrypt at-rest ciphertext (or pass through legacy plaintext)."""
        return decrypt_optional(value)

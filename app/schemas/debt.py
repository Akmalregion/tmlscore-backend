"""Debt Pydantic schemas for the /debts endpoints."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

# A debt is either money the user owes (borrowed) or money owed to the user (lent).
VALID_DEBT_DIRECTIONS = ("borrowed", "lent")
# Lifecycle: active -> paid, or active -> overdue (due date passed).
VALID_DEBT_STATUSES = ("active", "paid", "overdue")


class DebtCreate(BaseModel):
    """Payload for creating a new debt."""

    direction: str = Field(..., min_length=1, max_length=10)
    counterparty: str = Field(..., min_length=1, max_length=255)
    amount: Decimal = Field(..., gt=0, max_digits=12, decimal_places=2)
    due_date: date | None = None
    description: str | None = Field(default=None, max_length=2000)


class DebtUpdate(BaseModel):
    """Partial update for an existing debt."""

    counterparty: str | None = Field(default=None, min_length=1, max_length=255)
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    remaining: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    due_date: date | None = None
    description: str | None = Field(default=None, max_length=2000)


class DebtPayRequest(BaseModel):
    """Partial or full payment against a debt."""

    amount: Decimal = Field(..., gt=0, max_digits=12, decimal_places=2)


class DebtRead(BaseModel):
    """One debt as returned by the API."""

    id: int
    user_id: int
    direction: str
    counterparty: str
    amount: Decimal
    remaining: Decimal
    due_date: date | None = None
    status: str
    description: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class DebtList(BaseModel):
    """Paginated debt list."""

    total: int
    items: list[DebtRead]


class DebtSummary(BaseModel):
    """Aggregated debt totals for the dashboard."""

    total_borrowed: Decimal
    total_lent: Decimal
    # Outstanding balances: what the user still has to pay / receive.
    total_payable: Decimal
    total_receivable: Decimal
    active_count: int
    overdue_count: int
    paid_count: int

"""Zakat calculator Pydantic schemas for the /zakat endpoints."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class ZakatRead(BaseModel):
    """Zakat obligation computed from the user's current finances.

    ``total_assets`` = account balance (lifetime net from transactions) plus the
    balance of all savings goals. ``total_debts`` is the outstanding borrowed
    debt (what the user still owes). ``zakat_amount`` is 2.5% of ``net_assets``,
    always calculated; ``nisab_met`` shows whether the wealth reaches the
    85g-gold nisab (informational).
    """

    gold_price_per_gram: Decimal
    nisab_grams: int
    nisab_amount: Decimal
    total_assets: Decimal
    total_debts: Decimal
    net_assets: Decimal
    nisab_met: bool
    zakat_amount: Decimal


class ZakatPaymentCreate(BaseModel):
    """Mark a zakat payment as paid for a period year (Phase 4 depth)."""

    amount: Decimal = Field(gt=0)
    period_year: int = Field(ge=2000, le=2100)
    notes: str | None = Field(default=None, max_length=500)


class ZakatPaymentRead(BaseModel):
    """One recorded zakat payment."""

    id: int
    amount: Decimal
    period_year: int
    paid_at: datetime
    notes: str | None = None


class ZakatPaymentList(BaseModel):
    """Paginated list of recorded zakat payments."""

    total: int
    items: list[ZakatPaymentRead] = []


class ZakatAnnualRead(BaseModel):
    """Zakat period summary: due, paid, remaining and the poor-share note.

    ``poor_share`` equals the remaining amount — per mainstream Shariah
    opinion the whole zakat is distributed to the 8 eligible asnaf categories
    (with the poor (kambag'al) among them); the value is informational.
    """

    period_year: int
    zakat_due: Decimal
    zakat_paid: Decimal
    zakat_remaining: Decimal
    poor_share: Decimal
    nisab_met: bool

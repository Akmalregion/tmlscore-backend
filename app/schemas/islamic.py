"""Pydantic schemas for the /islamic endpoints (Phase 4 — Islamic Finance)."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class ShariahStatusRead(BaseModel):
    """The user's Shariah-awareness snapshot.

    ``compliance_score`` is a transparent 0-100 heuristic built from the user's
    own data (riba exposure, haram-flagged expense rows, zakat payment record).
    It is an educational indicator — never a religious ruling.
    """

    riba_exposure: bool
    riba_note: str
    haram_spend_count: int
    haram_spend_total: Decimal = Decimal("0")
    halal_ratio: Decimal | None = None
    compliance_score: int
    compliance_label: str
    zakat_due: Decimal = Decimal("0")
    zakat_paid: Decimal = Decimal("0")
    zakat_remaining: Decimal = Decimal("0")
    nisab_met: bool = False
    note: str


class IslamicProductRead(BaseModel):
    """One halal financing product offered by the platform (educational)."""

    code: str
    name: str
    category: str
    shariah_basis: str
    description: str
    available: bool = True


class MurabahaScheduleRow(BaseModel):
    """One installment of a Murabaha plan."""

    month: int
    installment: Decimal
    balance: Decimal


class MurabahaQuoteRead(BaseModel):
    """Murabaha quote: cost + disclosed markup, fixed monthly installments."""

    asset_value: Decimal
    markup_pct: Decimal
    markup_amount: Decimal
    total_amount: Decimal
    installments: int
    installment_amount: Decimal
    schedule: list[MurabahaScheduleRow] = []
    disclaimer: str


class IjaraScheduleRow(BaseModel):
    """One rental period of an Ijara lease."""

    month: int
    rental: Decimal
    ownership_fee: Decimal
    total_period: Decimal


class IjaraQuoteRead(BaseModel):
    """Ijara (lease-to-own) quote: rental stream + final ownership transfer."""

    asset_value: Decimal
    lease_term_months: int
    rental_monthly: Decimal
    ownership_fee: Decimal
    total_amount: Decimal
    schedule: list[IjaraScheduleRow] = []
    disclaimer: str


class FinancingContractCreate(BaseModel):
    """Create a planning-only halal financing contract."""

    product_type: str = Field(pattern="^(murabaha|ijara)$")
    asset_name: str = Field(min_length=1, max_length=200)
    asset_value: Decimal = Field(gt=0)
    # Murabaha
    markup_pct: Decimal | None = Field(default=None, ge=0, le=100)
    installments: int | None = Field(default=None, ge=2, le=120)
    # Ijara
    rental_monthly: Decimal | None = Field(default=None, gt=0)
    lease_term_months: int | None = Field(default=None, ge=1, le=120)
    advance_payment: Decimal = Field(default=Decimal("0"), ge=0)


class FinancingContractRead(BaseModel):
    """A stored halal financing contract (planning/education record)."""

    id: int
    product_type: str
    status: str
    asset_name: str
    asset_value: Decimal
    markup_pct: Decimal | None = None
    markup_amount: Decimal | None = None
    total_amount: Decimal | None = None
    installments: int | None = None
    installment_amount: Decimal | None = None
    rental_monthly: Decimal | None = None
    lease_term_months: int | None = None
    advance_payment: Decimal = Decimal("0")
    remaining_balance: Decimal | None = None
    start_date: date | None = None
    created_at: datetime


class FinancingContractList(BaseModel):
    """Paginated list of the user's financing contracts."""

    total: int
    items: list[FinancingContractRead] = []

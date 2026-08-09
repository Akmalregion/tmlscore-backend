"""Pydantic schemas for the /islamic endpoints (Phase 4 — Islamic Finance)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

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
    """A stored halal financing contract (planning/education record).

    ``status`` is one of ``draft | submitted | under_review | approved_sim |
    rejected | cancelled``. Phase 5 statuses describe an **internal,
    product-simulated** governance workflow — ``approved_sim`` is never a bank
    approval, a fatwa or funding.
    """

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
    updated_at: datetime | None = None
    reviewer_id: int | None = None
    review_note: str | None = None
    disclaimer: str = (
        "Simulyatsiya qilingan ichki ko'rib chiqish — bank qarori, fatvo yoki "
        "moliyalashtirish emas."
    )


class FinancingContractList(BaseModel):
    """Paginated list of the user's financing contracts."""

    total: int
    items: list[FinancingContractRead] = []


class AdminFinancingContractRead(FinancingContractRead):
    """Admin view of any user's financing contract (owner identity included)."""

    owner_email: str
    owner_name: str


class AdminFinancingContractList(BaseModel):
    """Paginated list of all financing contracts (admin only)."""

    total: int
    items: list[AdminFinancingContractRead] = []


class FinancingContractTransition(BaseModel):
    """Admin review decision on a submitted/under-review financing contract.

    ``action`` is one of ``under_review | approved_sim | rejected``.
    ``note`` is **required** when rejecting a contract and is stored on the
    contract as ``review_note``. The whole workflow is simulated product
    governance — it never approves real funding.
    """

    action: Literal["under_review", "approved_sim", "rejected"]
    note: str | None = Field(default=None, max_length=2000)


class ContractHistoryEntry(BaseModel):
    """One immutable audit event for a financing contract."""

    id: int
    action: str
    user_id: int | None = None
    from_status: str | None = None
    to_status: str | None = None
    note: str | None = None
    created_at: datetime


class ContractHistoryList(BaseModel):
    """Audit trail (newest first) for one financing contract."""

    total: int
    items: list[ContractHistoryEntry] = []

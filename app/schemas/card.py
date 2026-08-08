"""Pydantic schemas for the /cards endpoints.

Security note: only ``last4`` (and an optional masked number) travel over the
wire — the full PAN is never collected or stored.
"""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.dashboard import MonthlySeries
from app.schemas.transaction import TransactionRead

# Allowed card types / networks / face designs, validated at the API boundary.
VALID_CARD_TYPES = ("debit", "credit")
VALID_NETWORKS = ("humo", "uzcard", "visa", "mastercard")
VALID_COLORS = ("indigo", "violet", "emerald", "sunset", "ocean", "slate")
# Card lifecycle state. These are TMLScore placeholders: a future bank API
# integration will be the source of truth for real freeze/lock behaviour.
VALID_STATUSES = ("active", "frozen", "locked", "closed")


class CardCreate(BaseModel):
    """Payload for linking a new card. Only last4 is collected (no PAN)."""

    name: str | None = Field(default=None, max_length=100)
    card_type: str = Field(default="debit", min_length=1, max_length=20)
    network: str | None = Field(default=None, max_length=20)
    bank_name: str | None = Field(default=None, max_length=120)
    card_holder: str | None = Field(default=None, max_length=150)
    last4: str = Field(..., pattern=r"^\d{4}$", description="Last 4 digits of the PAN")
    masked_number: str | None = Field(default=None, max_length=30)
    currency: str = Field(default="UZS", min_length=3, max_length=10)
    color: str = Field(default="indigo", min_length=1, max_length=30)
    is_default: bool = False
    daily_spending_limit: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2
    )
    monthly_spending_limit: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2
    )
    online_payments: bool = True
    notes: str | None = Field(default=None, max_length=2000)
    # Link all currently-unlinked transactions to the new card on creation.
    adopt_unlinked: bool = False


class CardUpdate(BaseModel):
    """Partial card update; only sent fields are applied."""

    name: str | None = Field(default=None, max_length=100)
    card_type: str | None = Field(default=None, min_length=1, max_length=20)
    network: str | None = Field(default=None, max_length=20)
    bank_name: str | None = Field(default=None, max_length=120)
    card_holder: str | None = Field(default=None, max_length=150)
    currency: str | None = Field(default=None, min_length=3, max_length=10)
    color: str | None = Field(default=None, min_length=1, max_length=30)
    is_default: bool | None = None
    status: str | None = Field(default=None, min_length=1, max_length=20)
    daily_spending_limit: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2
    )
    monthly_spending_limit: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2
    )
    online_payments: bool | None = None
    notes: str | None = Field(default=None, max_length=2000)


class CardRead(BaseModel):
    """One card, as shown in the My Cards list and detail page."""

    id: int
    user_id: int
    name: str
    card_type: str
    network: str | None = None
    bank_name: str | None = None
    card_holder: str | None = None
    last4: str
    masked_number: str | None = None
    currency: str
    color: str
    is_default: bool
    status: str
    daily_spending_limit: Decimal | None = None
    monthly_spending_limit: Decimal | None = None
    online_payments: bool
    notes: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    # Number of transactions currently linked to this card (computed).
    linked_transaction_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class CardList(BaseModel):
    """Paginated card list (the module has a small bounded dataset)."""

    total: int
    items: list[CardRead]


class CardAdoptResponse(BaseModel):
    """Result of linking unlinked transactions to a card."""

    card_id: int
    linked_count: int


class CardNotificationsResponse(BaseModel):
    """Result of generating smart notifications for a card."""

    card_id: int
    sent_count: int


# ---------------------------------------------------------------------------
# Analytics / AI
# ---------------------------------------------------------------------------


class CardHealthFactor(BaseModel):
    """One factor of the AI card-health score."""

    key: str
    label: str
    value: int
    # excellent | good | average | poor
    status: str
    description: str


class CardHealth(BaseModel):
    """AI-powered card health score (0-100)."""

    score: int
    # excellent | good | average | needs_improvement
    band: str
    label: str
    factors: list[CardHealthFactor]


class CardInsight(BaseModel):
    """One AI-generated insight about the card's spending behaviour."""

    key: str
    # positive | warning | negative | info
    kind: str
    icon: str
    title: str
    description: str
    metric: Decimal | None = None
    unit: str | None = None


class CardCategoryStat(BaseModel):
    """One expense category of the current month, with month-over-month delta."""

    category_name: str
    amount: Decimal
    count: int
    percentage: Decimal
    previous_amount: Decimal
    # Positive = spent more than last month; None when there is no baseline.
    change_percentage: Decimal | None = None


class LargestTransaction(BaseModel):
    """The biggest single transaction on the card."""

    amount: Decimal
    merchant_name: str | None = None
    transaction_date: datetime | None = None


class CardSpendingStats(BaseModel):
    """Spending snapshot of the card across time windows."""

    # Sum of income minus expenses for the card's whole linked history.
    current_balance: Decimal
    # Marked True because the balance is simulated from transactions until the
    # bank API integration provides the real ledger balance.
    balance_simulated: bool = True
    today_spending: Decimal
    weekly_spending: Decimal
    monthly_spending: Decimal
    monthly_income: Decimal
    average_transaction: Decimal
    largest_transaction: LargestTransaction | None = None
    transaction_count: int


class CardAnalytics(BaseModel):
    """Full AI analytics payload for one card."""

    card_id: int
    linked_transaction_count: int
    spending: CardSpendingStats
    categories: list[CardCategoryStat]
    health: CardHealth
    insights: list[CardInsight]
    monthly_trend: MonthlySeries
    recent_transactions: list[TransactionRead]


"""Pydantic schemas for the /budgets endpoints."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

# Status of a budget based on its current utilisation.
VALID_BUDGET_STATUSES = ("ok", "approaching", "exceeded")


class BudgetCreate(BaseModel):
    """Payload for creating a budget.

    ``category_id`` may be omitted (or passed as null) to create an overall
    monthly budget that spans every expense category.
    """

    category_id: int | None = Field(default=None)
    name: str | None = Field(default=None, max_length=120)
    monthly_limit: Decimal = Field(
        ..., gt=0, max_digits=14, decimal_places=2
    )
    alert_threshold_pct: int = Field(default=80, ge=10, le=100)
    is_active: bool = True
    notes: str | None = Field(default=None, max_length=2000)


class BudgetUpdate(BaseModel):
    """Partial budget update; the target category is not changeable (create a
    new budget instead). Only the sent fields are applied."""

    name: str | None = Field(default=None, max_length=120)
    monthly_limit: Decimal | None = Field(
        default=None, gt=0, max_digits=14, decimal_places=2
    )
    alert_threshold_pct: int | None = Field(default=None, ge=10, le=100)
    is_active: bool | None = None
    notes: str | None = Field(default=None, max_length=2000)


class BudgetRead(BaseModel):
    """One budget with live progress computed from current-month spending."""

    id: int
    user_id: int
    category_id: int | None = None
    category_name: str | None = None
    name: str | None = None
    monthly_limit: Decimal
    alert_threshold_pct: int = 80
    is_active: bool = True
    notes: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    # Computed live from this month's expense transactions.
    spent: Decimal = Decimal("0")
    utilisation_pct: Decimal = Decimal("0")
    # ok | approaching | exceeded
    status: str = "ok"
    remaining: Decimal | None = None

    model_config = ConfigDict(from_attributes=True)


class BudgetList(BaseModel):
    """Paginated budget list (small bounded dataset)."""

    total: int
    items: list[BudgetRead]


class BudgetAlert(BaseModel):
    """One alert raised for a budget by POST /budgets/check-alerts."""

    budget_id: int
    name: str
    spent: Decimal
    monthly_limit: Decimal
    utilisation_pct: Decimal
    status: str
    title: str
    body: str


class BudgetCheckResponse(BaseModel):
    """Result of running the alert pass."""

    checked: int
    sent: int
    alerts: list[BudgetAlert]


class BudgetSummary(BaseModel):
    """Aggregated budget picture for the dashboard."""

    total_budgets: int
    active_budgets: int
    overall_limit: Decimal | None = None
    total_spent: Decimal = Decimal("0")
    total_remaining: Decimal | None = None
    approaching_count: int = 0
    exceeded_count: int = 0

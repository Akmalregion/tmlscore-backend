"""SavingsGoal Pydantic schemas for the /savings endpoints."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

VALID_GOAL_STATUSES = ("active", "completed", "paused")


class SavingsGoalCreate(BaseModel):
    """Payload for creating a new savings goal."""

    title: str = Field(..., min_length=1, max_length=255)
    target_amount: Decimal = Field(..., gt=0, max_digits=12, decimal_places=2)
    monthly_target: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=2
    )
    deadline: date | None = None


class SavingsGoalUpdate(BaseModel):
    """Partial update for an existing savings goal."""

    title: str | None = Field(default=None, min_length=1, max_length=255)
    target_amount: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=2
    )
    monthly_target: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=2
    )
    deadline: date | None = None
    status: str | None = Field(default=None, min_length=1, max_length=20)


class SavingsGoalContributeRequest(BaseModel):
    """A deposit towards a savings goal."""

    amount: Decimal = Field(..., gt=0, max_digits=12, decimal_places=2)


class SavingsGoalRead(BaseModel):
    """One savings goal as returned by the API."""

    id: int
    user_id: int
    title: str
    target_amount: Decimal
    current_amount: Decimal
    monthly_target: Decimal | None = None
    deadline: date | None = None
    status: str
    # Progress ratio current/target (0..1+, 1.0 == completed).
    progress: float
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class SavingsGoalList(BaseModel):
    """Paginated savings goal list."""

    total: int
    items: list[SavingsGoalRead]


class SavingsGoalSummary(BaseModel):
    """Aggregated savings totals for the dashboard."""

    total_saved: Decimal
    total_target: Decimal
    active_count: int
    completed_count: int
    overall_progress: float

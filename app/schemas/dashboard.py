"""Pydantic schemas for the /dashboard analytics endpoints."""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class DashboardSummary(BaseModel):
    """Aggregate totals plus a savings rate (net / income, as a percentage)."""

    total_income: Decimal
    total_expense: Decimal
    net: Decimal
    count: int
    # None when there is no income to base a rate on.
    savings_rate: Decimal | None = None


class MonthlyPoint(BaseModel):
    """One calendar month of the series, formatted as ``YYYY-MM``."""

    month: str
    income: Decimal
    expense: Decimal
    net: Decimal
    count: int


class MonthlySeries(BaseModel):
    """Continuous, zero-filled monthly series for the requested range."""

    points: list[MonthlyPoint]


class CategoryBreakdownItem(BaseModel):
    """One category row of the breakdown with its share of the total."""

    category_id: int | None = None
    category_name: str
    amount: Decimal
    count: int
    # Percentage share of the type's total, e.g. 34.5 for 34.5%.
    percentage: Decimal

    model_config = ConfigDict(from_attributes=True)


class CategoryBreakdown(BaseModel):
    """Per-category totals (and shares) for one transaction type."""

    transaction_type: str
    total_amount: Decimal
    items: list[CategoryBreakdownItem]

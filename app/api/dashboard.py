"""Dashboard endpoints: /dashboard.

Aggregated financial analytics for the authenticated user: lifetime (or
date-filtered) totals with a savings rate, a continuous zero-filled monthly
series, and a per-category breakdown with percentage shares. Every endpoint is
ownership-scoped to the current user.
"""

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.dashboard import (
    CategoryBreakdown,
    DashboardSummary,
    MonthlySeries,
)
from app.services.dashboard_service import (
    get_category_breakdown,
    get_dashboard_summary,
    get_monthly_series,
)

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary)
def read_dashboard_summary(
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Total income/expense/net plus savings rate (null without income)."""
    return get_dashboard_summary(
        db, current_user.id, date_from=date_from, date_to=date_to
    )


@router.get("/monthly", response_model=MonthlySeries)
def read_dashboard_monthly(
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Zero-filled monthly income/expense/net series (defaults to 12 months)."""
    return get_monthly_series(
        db, current_user.id, date_from=date_from, date_to=date_to
    )


@router.get("/categories", response_model=CategoryBreakdown)
def read_dashboard_categories(
    transaction_type: str = Query(
        default="expense", pattern="^(income|expense)$"
    ),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Spend/income per category with percentage shares."""
    return get_category_breakdown(
        db,
        current_user.id,
        transaction_type=transaction_type,
        date_from=date_from,
        date_to=date_to,
    )

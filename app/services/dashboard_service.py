"""Service functions for the /dashboard analytics endpoints.

Everything is ownership-scoped: each function only ever aggregates the
authenticated user's own transactions. The dashboard reuses the transaction
summary for totals and adds two dedicated aggregations:

- Monthly series: calendar-month buckets that are zero-filled so charts can be
  rendered without client-side gap handling. Defaults to the last 12 months.
- Category breakdown: totals per category with percentage shares, resolving the
  category through ``category_id`` when present and falling back to the legacy
  denormalized ``category`` label (otherwise "Uncategorized").
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.repositories.transaction_repository import TransactionRepository
from app.services.transaction_service import summarize_transactions

# Default window for the monthly series when no range is supplied.
DEFAULT_MONTHS = 12
ZERO = Decimal("0")
_PERCENT = Decimal("100")


def get_dashboard_summary(
    db: Session,
    user_id: int,
    *,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> dict:
    """Return income/expense/net totals plus a savings rate."""
    base = summarize_transactions(
        db, user_id, date_from=date_from, date_to=date_to
    )
    income = base["total_income"]
    net = base["net"]
    savings_rate = None
    if income > 0:
        savings_rate = (net / income * _PERCENT).quantize(Decimal("0.1"))
    return {**base, "savings_rate": savings_rate}


def get_monthly_series(
    db: Session,
    user_id: int,
    *,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> dict:
    """Return a continuous monthly series, zero-filling months without data."""
    end = date_to or datetime.now()
    start = date_from or _months_ago(end, DEFAULT_MONTHS - 1)

    rows = TransactionRepository(db).monthly_totals_for_user(
        user_id, date_from=start, date_to=end
    )
    buckets: dict[str, dict] = {}
    for month, transaction_type, amount, count in rows:
        bucket = buckets.setdefault(
            month, {"income": ZERO, "expense": ZERO, "count": 0}
        )
        bucket[transaction_type] += amount
        bucket["count"] += count

    points = []
    for month_start in _iter_months(start, end):
        month = month_start.strftime("%Y-%m")
        bucket = buckets.get(month, {"income": ZERO, "expense": ZERO, "count": 0})
        income = bucket["income"]
        expense = bucket["expense"]
        points.append(
            {
                "month": month,
                "income": income,
                "expense": expense,
                "net": income - expense,
                "count": bucket["count"],
            }
        )
    return {"points": points}


def get_category_breakdown(
    db: Session,
    user_id: int,
    *,
    transaction_type: str,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> dict:
    """Return per-category totals for one transaction type, sorted by amount."""
    rows = TransactionRepository(db).category_totals_for_user(
        user_id,
        transaction_type=transaction_type,
        date_from=date_from,
        date_to=date_to,
    )
    total = ZERO
    for _, _, amount, _ in rows:
        total += amount

    items = []
    for name, category_id, amount, count in rows:
        percentage = ZERO if total == 0 else (amount / total * _PERCENT).quantize(
            Decimal("0.1")
        )
        items.append(
            {
                "category_id": category_id,
                "category_name": name,
                "amount": amount,
                "count": count,
                "percentage": percentage,
            }
        )
    return {"transaction_type": transaction_type, "total_amount": total, "items": items}


def _iter_months(start: datetime, end: datetime):
    """Yield the first instant of every calendar month in [start, end]."""
    current = start.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    last = end.replace(day=1)
    while current <= last:
        yield current
        if current.month == 12:
            current = current.replace(year=current.year + 1, month=1)
        else:
            current = current.replace(month=current.month + 1)


def _months_ago(dt: datetime, months: int) -> datetime:
    """Return the first instant of the month ``months`` months before ``dt``."""
    index = dt.month - 1 - months
    year = dt.year + index // 12
    month = index % 12 + 1
    return dt.replace(
        year=year, month=month, day=1, hour=0, minute=0, second=0, microsecond=0
    )

"""Budget service: business logic for monthly spending limits + alerts.

Every function is ownership-scoped: users can only read or mutate their own
budgets. Spent amounts are never stored — they are computed live from the
user's expense transactions of the current calendar month, so the progress is
always up to date.

``budget_status()`` is a pure function (no database) and unit-tested directly;
the database-backed helpers gather the month's spending and persist alerts.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.budget import Budget
from app.repositories.budget_repository import BudgetRepository
from app.repositories.category_repository import CategoryRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.transaction_repository import TransactionRepository
from app.schemas.budget import BudgetAlert, BudgetCreate, BudgetUpdate
from app.services.notification_service import create_notification

ZERO = Decimal("0")
HUNDRED = Decimal("100")

# Default display name for a category-less (overall) budget.
DEFAULT_OVERALL_NAME = "Umumiy byudjet"


class BudgetValidationError(ValueError):
    """Raised for invalid budget payloads (mapped to a 400 response)."""


def month_start(now: datetime | None = None) -> datetime:
    """Return the first instant of the current calendar month."""
    now = now or datetime.now()
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _month_label(now: datetime | None = None) -> str:
    """Return a human-friendly month key (``2026-08``) used in dedup titles."""
    return (now or datetime.now()).strftime("%Y-%m")


# ---------------------------------------------------------------------------
# Pure helpers (unit-testable without a database)
# ---------------------------------------------------------------------------


def budget_status(utilisation_pct: Decimal, threshold_pct: int) -> str:
    """Classify a budget by utilisation.

    ``ok``          — utilisation below the alert threshold.
    ``approaching`` — utilisation at/above the threshold but not over 100%.
    ``exceeded``    — utilisation above 100% (limit already spent).
    """
    if utilisation_pct >= HUNDRED:
        return "exceeded"
    if utilisation_pct >= Decimal(threshold_pct):
        return "approaching"
    return "ok"


def budget_display_name(budget: Budget, category_name: str | None) -> str:
    """Resolve the label shown to the user for a budget."""
    if budget.name:
        return budget.name
    if category_name:
        return category_name
    return DEFAULT_OVERALL_NAME


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------


def create_budget(db: Session, user_id: int, data: BudgetCreate) -> Budget:
    """Create a budget, enforcing the one-overall / one-per-category rules."""
    repo = BudgetRepository(db)
    category_name = None

    if data.category_id is None:
        if repo.find_overall(user_id) is not None:
            raise BudgetValidationError(
                "Umumiy byudjet allaqachon mavjud — bittasini yangilang"
            )
    else:
        category = CategoryRepository(db).get_for_user(
            user_id, data.category_id
        )
        if category is None:
            raise BudgetValidationError(
                "Kategoriya topilmadi yoki mavjud emas"
            )
        if category.category_type != "expense":
            raise BudgetValidationError(
                "Byudjet faqat xarajat (expense) kategoriyalariga o'rnatiladi"
            )
        if repo.find_for_category(user_id, data.category_id) is not None:
            raise BudgetValidationError(
                "Bu kategoriya uchun byudjet allaqachon mavjud"
            )
        category_name = category.name

    budget = Budget(
        user_id=user_id,
        category_id=data.category_id,
        name=data.name or (category_name or None),
        monthly_limit=data.monthly_limit,
        alert_threshold_pct=data.alert_threshold_pct,
        is_active=data.is_active,
        notes=data.notes,
    )
    return repo.create(budget)


def update_budget(
    db: Session,
    user_id: int,
    budget_id: int,
    data: BudgetUpdate,
) -> Budget | None:
    """Partially update a budget; returns None when it does not exist."""
    repo = BudgetRepository(db)
    budget = repo.get_for_user(user_id, budget_id)
    if budget is None:
        return None
    values = data.model_dump(exclude_unset=True)
    if not values:
        return budget
    return repo.update(budget, **values)


def delete_budget(db: Session, user_id: int, budget_id: int) -> bool:
    """Delete one budget; returns False when it does not exist."""
    repo = BudgetRepository(db)
    budget = repo.get_for_user(user_id, budget_id)
    if budget is None:
        return False
    repo.delete(budget)
    return True


def get_budget(db: Session, user_id: int, budget_id: int) -> Budget | None:
    """Return one budget only when it belongs to the user."""
    return BudgetRepository(db).get_for_user(user_id, budget_id)

# ---------------------------------------------------------------------------
# Live progress
# ---------------------------------------------------------------------------


def month_spent(db: Session, user_id: int, category_id: int | None) -> Decimal:
    """Sum of the user's expense transactions since the start of the month.

    ``category_id`` None sums every expense (overall budget); otherwise only
    the expenses of that category are counted.
    """
    summary = TransactionRepository(db).summary_for_user(
        user_id,
        category_id=category_id,
        date_from=month_start(),
    )
    return summary["expense"] or ZERO


def budget_progress(db: Session, user_id: int, budget: Budget) -> dict:
    """Compute one budget's live progress: spent, utilisation, status."""
    category_name = None
    if budget.category_ref is not None:
        category_name = budget.category_ref.name
    spent = month_spent(db, user_id, budget.category_id)
    utilisation = ZERO
    if budget.monthly_limit > 0:
        utilisation = (spent / budget.monthly_limit) * HUNDRED
    utilisation = min(utilisation, Decimal("9999.99"))
    remaining = budget.monthly_limit - spent if budget.monthly_limit > spent else ZERO
    return {
        "budget": budget,
        "category_name": category_name,
        "display_name": budget_display_name(budget, category_name),
        "spent": spent,
        "utilisation_pct": utilisation,
        "status": budget_status(utilisation, budget.alert_threshold_pct),
        "remaining": remaining,
    }


def list_budgets(
    db: Session,
    user_id: int,
    *,
    include_inactive: bool = False,
) -> list[Budget]:
    """Return the user's budgets (active first, newest first)."""
    return BudgetRepository(db).list_for_user(
        user_id, include_inactive=include_inactive
    )


def list_budgets_with_progress(
    db: Session,
    user_id: int,
    *,
    include_inactive: bool = False,
) -> list[dict]:
    """Return every budget of the user enriched with live progress."""
    return [
        budget_progress(db, user_id, budget)
        for budget in list_budgets(db, user_id, include_inactive=include_inactive)
    ]


def budget_summary(db: Session, user_id: int) -> dict:
    """Aggregate the user's budgets for dashboard widgets."""
    rows = list_budgets_with_progress(db, user_id)
    overall = BudgetRepository(db).find_overall(user_id)
    total_spent = sum((row["spent"] for row in rows), ZERO)
    total_limit = sum((row["budget"].monthly_limit for row in rows), ZERO)
    return {
        "total_budgets": BudgetRepository(db).count_for_user(user_id),
        "active_budgets": len(rows),
        "overall_limit": overall.monthly_limit if overall else None,
        "total_spent": total_spent,
        "total_remaining": max(ZERO, total_limit - total_spent)
        if total_limit > 0
        else None,
        "approaching_count": sum(
            1 for row in rows if row["status"] == "approaching"
        ),
        "exceeded_count": sum(1 for row in rows if row["status"] == "exceeded"),
    }


def check_budget_alerts(db: Session, user_id: int) -> dict:
    """Evaluate every active budget and raise in-app alerts (deduplicated).

    Alerts are deduplicated per calendar month: the same budget alert is not
    delivered twice within one month, so calling the endpoint repeatedly is
    safe. Returns ``{checked, sent, alerts}``.
    """
    repo = NotificationRepository(db)
    since = month_start()
    sent = 0
    alerts: list[BudgetAlert] = []

    for row in list_budgets_with_progress(db, user_id):
        status = row["status"]
        if status == "ok":
            continue

        title, body = _alert_text(row)
        # Dedup within the current month using the stable title key.
        if repo.recent_by_title(user_id, title, since):
            continue

        create_notification(
            db,
            user_id=user_id,
            type="budget",
            title=title,
            body=body,
        )
        sent += 1
        alerts.append(
            BudgetAlert(
                budget_id=row["budget"].id,
                name=row["display_name"],
                spent=row["spent"],
                monthly_limit=row["budget"].monthly_limit,
                utilisation_pct=row["utilisation_pct"],
                status=status,
                title=title,
                body=body,
            )
        )

    return {
        "checked": len(list_budgets_with_progress(db, user_id)),
        "sent": sent,
        "alerts": alerts,
    }


def _alert_text(row: dict) -> tuple[str, str]:
    """Build the (title, body) pair for a budget alert (Uzbek)."""
    name = row["display_name"]
    spent = row["spent"]
    limit = row["budget"].monthly_limit
    pct = row["utilisation_pct"].quantize(Decimal("0.01"))
    if row["status"] == "exceeded":
        title = f"🚨 {name} limiti oshdi — {_month_label()}"
        body = (
            f"Bu oy {name} uchun {spent:,.0f} so'm sarflandi "
            f"(limit {limit:,.0f} so'm, {pct}%). Xarajatlarni nazoratga oling."
        )
    else:
        title = f"⚠️ {name} limitiga yaqinlashyapsiz — {_month_label()}"
        body = (
            f"Bu oy {name} uchun {spent:,.0f} so'm sarflandi "
            f"(limit {limit:,.0f} so'm, {pct}%). Limit oshib ketmasin!"
        )
    return title, body

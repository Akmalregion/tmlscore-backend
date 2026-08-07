"""Service functions for personal debts (Qarzlar moduli).

Business rules enforced here:
- ``direction`` must be ``borrowed`` (men qarzdorman) or ``lent`` (menga
  qarzdorlar).
- ``remaining`` always starts at the full ``amount`` and only decreases via
  ``pay_debt``; it can never go below zero.
- A payment cannot exceed the outstanding balance.
- ``status`` is derived: ``paid`` when nothing is outstanding, ``overdue``
  when the due date has passed, otherwise ``active``.
- ``refresh_overdue`` transitions eligible active debts to ``overdue`` and
  pushes an in-app notification, so users get reminded without polling.
- Every operation is ownership-scoped.
"""

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.debt import Debt
from app.repositories.debt_repository import DebtRepository
from app.schemas.debt import (
    VALID_DEBT_DIRECTIONS,
    DebtCreate,
    DebtSummary,
    DebtUpdate,
)
from app.services.notification_service import create_notification

ZERO = Decimal("0")


class DebtValidationError(ValueError):
    """Raised for invalid debt payloads (mapped to a 400 response)."""


def _derive_status(due_date: date | None, remaining: Decimal) -> str:
    """Compute the lifecycle status from balance and due date."""
    if remaining <= ZERO:
        return "paid"
    if due_date is not None and due_date < date.today():
        return "overdue"
    return "active"


def create_debt(db: Session, user_id: int, data: DebtCreate) -> Debt:
    """Create a new debt owned by the user."""
    if data.direction not in VALID_DEBT_DIRECTIONS:
        raise DebtValidationError(
            f"direction '{data.direction}' not supported; expected one of "
            f"{', '.join(VALID_DEBT_DIRECTIONS)}"
        )
    debt = Debt(
        user_id=user_id,
        direction=data.direction,
        counterparty=data.counterparty.strip(),
        amount=data.amount,
        remaining=data.amount,
        due_date=data.due_date,
        description=data.description,
        status=_derive_status(data.due_date, data.amount),
    )
    return DebtRepository(db).create(debt)


def list_debts(
    db: Session,
    user_id: int,
    *,
    status: str | None = None,
    direction: str | None = None,
    skip: int = 0,
    limit: int = 100,
) -> tuple[list[Debt], int]:
    """Return (items, total) of the user's debts after refreshing overdue."""
    refresh_overdue(db, user_id)
    repo = DebtRepository(db)
    items = repo.list_for_user(
        user_id, status=status, direction=direction, skip=skip, limit=limit
    )
    total = repo.count_for_user(user_id, status=status, direction=direction)
    return items, total


def get_debt(db: Session, user_id: int, debt_id: int) -> Debt | None:
    """Return one debt only when it belongs to the user."""
    refresh_overdue(db, user_id)
    return DebtRepository(db).get_for_user(user_id, debt_id)


def update_debt(
    db: Session,
    user_id: int,
    debt_id: int,
    data: DebtUpdate,
) -> Debt | None:
    """Partially update a debt; returns None when it is not found."""
    repo = DebtRepository(db)
    debt = repo.get_for_user(user_id, debt_id)
    if debt is None:
        return None

    values = data.model_dump(exclude_unset=True)

    # Rebase remaining when only the original amount changes.
    if "amount" in values and "remaining" not in values:
        delta = values["amount"] - debt.amount
        values["remaining"] = max(ZERO, debt.remaining + delta)
    if "remaining" in values:
        values["remaining"] = max(ZERO, values["remaining"])

    values["status"] = _derive_status(
        values.get("due_date", debt.due_date), values["remaining"]
    )
    return repo.update(debt, **values)


def delete_debt(db: Session, user_id: int, debt_id: int) -> bool:
    """Delete one debt; returns False when it is not found."""
    repo = DebtRepository(db)
    debt = repo.get_for_user(user_id, debt_id)
    if debt is None:
        return False
    repo.delete(debt)
    return True


def pay_debt(
    db: Session,
    user_id: int,
    debt_id: int,
    amount: Decimal,
) -> Debt | None:
    """Apply a partial or full payment; returns None when the debt is missing."""
    repo = DebtRepository(db)
    debt = repo.get_for_user(user_id, debt_id)
    if debt is None:
        return None
    if amount > debt.remaining:
        raise DebtValidationError(
            "To'lov qoldiqdan oshmasligi kerak (qoldiq: "
            f"{debt.remaining:,.2f} so'm)"
        )
    new_remaining = debt.remaining - amount
    status = _derive_status(debt.due_date, new_remaining)
    return repo.update(debt, remaining=new_remaining, status=status)


def refresh_overdue(db: Session, user_id: int) -> int:
    """Mark active debts overdue when due and notify the user.

    Returns the number of debts transitioned. Notifications are created
    exactly once per transition (only ``active`` rows are considered).
    """
    repo = DebtRepository(db)
    overdue = repo.overdue_eligible(user_id, date.today())
    for debt in overdue:
        repo.update(debt, status="overdue")
        create_notification(
            db,
            user_id=user_id,
            type="debt",
            title="Qarz muddati o'tdi",
            body=(
                f"'{debt.counterparty}' bo'yicha {debt.remaining:,.2f} so'm "
                "qarz muddati o'tdi. Iloji boricha tezroq to'lang."
            ),
        )
    return len(overdue)


def get_debt_summary(db: Session, user_id: int) -> DebtSummary:
    """Aggregate debt totals for the user (overdue refresh included)."""
    refresh_overdue(db, user_id)
    return DebtSummary(**DebtRepository(db).summary_for_user(user_id))

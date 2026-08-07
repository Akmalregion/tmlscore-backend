"""Repository for personal debts.

Every debt belongs to exactly one user, so all reads/writes are scoped by
``user_id``. The summary query aggregates borrowed/lent and outstanding
balances in one pass.
"""

from datetime import date
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.debt import Debt
from app.repositories.base import BaseRepository

ZERO = Decimal("0")


class DebtRepository(BaseRepository[Debt]):
    """Persistence operations for debts, scoped per user."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, Debt)

    def list_for_user(
        self,
        user_id: int,
        *,
        status: str | None = None,
        direction: str | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[Debt]:
        """Return the user's debts, newest first, optionally filtered."""
        query = self.db.query(Debt).filter(Debt.user_id == user_id)
        if status:
            query = query.filter(Debt.status == status)
        if direction:
            query = query.filter(Debt.direction == direction)
        return (
            query.order_by(Debt.created_at.desc(), Debt.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def count_for_user(
        self, user_id: int, *, status: str | None = None, direction: str | None = None
    ) -> int:
        """Count the user's debts, optionally filtered."""
        query = self.db.query(Debt).filter(Debt.user_id == user_id)
        if status:
            query = query.filter(Debt.status == status)
        if direction:
            query = query.filter(Debt.direction == direction)
        return query.count()

    def get_for_user(self, user_id: int, debt_id: int) -> Debt | None:
        """Return one debt only when it belongs to the user."""
        return (
            self.db.query(Debt)
            .filter(Debt.id == debt_id, Debt.user_id == user_id)
            .first()
        )

    def overdue_eligible(self, user_id: int, today: date) -> list[Debt]:
        """Return active debts whose due date has passed (candidates for overdue)."""
        return (
            self.db.query(Debt)
            .filter(
                Debt.user_id == user_id,
                Debt.status == "active",
                Debt.due_date.isnot(None),
                Debt.due_date < today,
            )
            .all()
        )

    def summary_for_user(self, user_id: int) -> dict:
        """Aggregate totals: borrowed/lent, payable/receivable and status counts."""
        rows = (
            self.db.query(
                Debt.direction,
                Debt.status,
                func.coalesce(func.sum(Debt.amount), 0),
                func.coalesce(func.sum(Debt.remaining), 0),
                func.count(Debt.id),
            )
            .filter(Debt.user_id == user_id)
            .group_by(Debt.direction, Debt.status)
            .all()
        )

        total_borrowed = ZERO
        total_lent = ZERO
        total_payable = ZERO
        total_receivable = ZERO
        counts = {"active": 0, "paid": 0, "overdue": 0}
        for direction, status, amount, remaining, count in rows:
            amount = Decimal(str(amount or 0))
            remaining = Decimal(str(remaining or 0))
            if direction == "borrowed":
                total_borrowed += amount
                total_payable += remaining
            else:
                total_lent += amount
                total_receivable += remaining
            counts[status] += int(count)
        return {
            "total_borrowed": total_borrowed,
            "total_lent": total_lent,
            "total_payable": total_payable,
            "total_receivable": total_receivable,
            "active_count": counts["active"],
            "overdue_count": counts["overdue"],
            "paid_count": counts["paid"],
        }

"""Repository for budgets.

Every budget belongs to exactly one user, so all reads/writes are scoped by
``user_id``. Uniqueness rules (at most one overall budget, at most one per
category) are enforced in the service layer because PostgreSQL treats NULL
``category_id`` values as distinct inside a unique constraint.
"""

from sqlalchemy.orm import Session

from app.models.budget import Budget
from app.repositories.base import BaseRepository


class BudgetRepository(BaseRepository[Budget]):
    """Persistence operations for budgets, scoped per user."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, Budget)

    def list_for_user(
        self,
        user_id: int,
        *,
        include_inactive: bool = False,
    ) -> list[Budget]:
        """Return the user's budgets (active first, then newest first)."""
        query = self.db.query(Budget).filter(Budget.user_id == user_id)
        if not include_inactive:
            query = query.filter(Budget.is_active.is_(True))
        return (
            query.order_by(
                Budget.is_active.desc(),
                Budget.created_at.desc(),
                Budget.id.desc(),
            )
            .all()
        )

    def get_for_user(self, user_id: int, budget_id: int) -> Budget | None:
        """Return one budget only when it belongs to the user."""
        return (
            self.db.query(Budget)
            .filter(
                Budget.id == budget_id,
                Budget.user_id == user_id,
            )
            .first()
        )

    def find_overall(self, user_id: int) -> Budget | None:
        """Return the user's overall (category-less) budget, if any."""
        return (
            self.db.query(Budget)
            .filter(
                Budget.user_id == user_id,
                Budget.category_id.is_(None),
            )
            .first()
        )

    def find_for_category(
        self, user_id: int, category_id: int
    ) -> Budget | None:
        """Return the user's budget for one category, if any."""
        return (
            self.db.query(Budget)
            .filter(
                Budget.user_id == user_id,
                Budget.category_id == category_id,
            )
            .first()
        )

    def count_for_user(self, user_id: int) -> int:
        """Count all of the user's budgets (active or not)."""
        return (
            self.db.query(Budget.id).filter(Budget.user_id == user_id).count()
        )

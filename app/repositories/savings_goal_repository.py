"""Repository for savings goals.

Every goal belongs to exactly one user, so all reads/writes are scoped by
``user_id``. ``stats_for_user`` feeds the savings-goals credit factor and the
dashboard summary in a single query.
"""

from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.savings_goal import SavingsGoal
from app.repositories.base import BaseRepository

ZERO = Decimal("0")


class SavingsGoalRepository(BaseRepository[SavingsGoal]):
    """Persistence operations for savings goals, scoped per user."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, SavingsGoal)

    def list_for_user(
        self,
        user_id: int,
        *,
        status: str | None = None,
        skip: int = 0,
        limit: int = 100,
    ) -> list[SavingsGoal]:
        """Return the user's goals, newest first, optionally filtered by status."""
        query = self.db.query(SavingsGoal).filter(SavingsGoal.user_id == user_id)
        if status:
            query = query.filter(SavingsGoal.status == status)
        return (
            query.order_by(SavingsGoal.created_at.desc(), SavingsGoal.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def count_for_user(self, user_id: int, *, status: str | None = None) -> int:
        """Count the user's goals, optionally filtered by status."""
        query = self.db.query(SavingsGoal).filter(SavingsGoal.user_id == user_id)
        if status:
            query = query.filter(SavingsGoal.status == status)
        return query.count()

    def get_for_user(self, user_id: int, goal_id: int) -> SavingsGoal | None:
        """Return one goal only when it belongs to the user."""
        return (
            self.db.query(SavingsGoal)
            .filter(SavingsGoal.id == goal_id, SavingsGoal.user_id == user_id)
            .first()
        )

    def stats_for_user(self, user_id: int) -> dict:
        """Aggregate totals: saved/target amounts and active/completed counts."""
        rows = (
            self.db.query(
                SavingsGoal.status,
                func.coalesce(func.sum(SavingsGoal.current_amount), 0),
                func.coalesce(func.sum(SavingsGoal.target_amount), 0),
                func.count(SavingsGoal.id),
            )
            .filter(SavingsGoal.user_id == user_id)
            .group_by(SavingsGoal.status)
            .all()
        )

        total_saved = ZERO
        total_target = ZERO
        counts = {"active": 0, "completed": 0, "paused": 0}
        for status, saved, target, count in rows:
            total_saved += Decimal(str(saved or 0))
            total_target += Decimal(str(target or 0))
            counts[status] = int(count)

        overall_progress = 0.0
        if total_target > 0:
            overall_progress = float(total_saved / total_target)
        return {
            "total_saved": total_saved,
            "total_target": total_target,
            "active_count": counts["active"],
            "completed_count": counts["completed"],
            "overall_progress": overall_progress,
        }

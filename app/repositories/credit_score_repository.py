"""Repository for credit score snapshots.

Each row is an immutable point-in-time snapshot of a user's computed score.
History is retained so the API can serve trend charts.
"""

from sqlalchemy.orm import Session

from app.models.credit_score import CreditScore
from app.repositories.base import BaseRepository


class CreditScoreRepository(BaseRepository[CreditScore]):
    """Persistence operations for credit score snapshots, scoped per user."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, CreditScore)

    def latest_for_user(self, user_id: int) -> CreditScore | None:
        """Return the most recent snapshot for the user, or None."""
        return (
            self.db.query(CreditScore)
            .filter(CreditScore.user_id == user_id)
            .order_by(CreditScore.calculated_at.desc(), CreditScore.id.desc())
            .first()
        )

    def list_for_user(
        self,
        user_id: int,
        *,
        skip: int = 0,
        limit: int = 50,
    ) -> list[CreditScore]:
        """Return score snapshots for the user, newest first."""
        return (
            self.db.query(CreditScore)
            .filter(CreditScore.user_id == user_id)
            .order_by(CreditScore.calculated_at.desc(), CreditScore.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def count_for_user(self, user_id: int) -> int:
        """Return the number of snapshots the user has."""
        return (
            self.db.query(CreditScore)
            .filter(CreditScore.user_id == user_id)
            .count()
        )

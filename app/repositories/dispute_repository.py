"""Repository for data-dispute requests, scoped per user.

Every dispute belongs to exactly one user, so all reads/writes are filtered by
``user_id``. A user can never see or mutate someone else's dispute.
"""

from sqlalchemy.orm import Session

from app.models.dispute import Dispute
from app.repositories.base import BaseRepository


class DisputeRepository(BaseRepository[Dispute]):
    """Persistence operations for disputes, scoped per user."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, Dispute)

    def list_for_user(
        self,
        user_id: int,
        *,
        status: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> list[Dispute]:
        """Return the user's disputes, newest first, optionally by status."""
        query = self.db.query(Dispute).filter(Dispute.user_id == user_id)
        if status:
            query = query.filter(Dispute.status == status)
        return (
            query.order_by(Dispute.created_at.desc(), Dispute.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def count_for_user(self, user_id: int, *, status: str | None = None) -> int:
        """Count the user's disputes, optionally filtered by status."""
        query = self.db.query(Dispute).filter(Dispute.user_id == user_id)
        if status:
            query = query.filter(Dispute.status == status)
        return query.count()

    def get_for_user(self, user_id: int, dispute_id: int) -> Dispute | None:
        """Return one dispute only when it belongs to the user."""
        return (
            self.db.query(Dispute)
            .filter(Dispute.id == dispute_id, Dispute.user_id == user_id)
            .first()
        )

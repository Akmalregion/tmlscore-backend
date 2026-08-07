"""Repository for personalized recommendations.

Open (not yet applied) recommendations are replaced on regeneration, while
applied ones are retained as a record of actions the user took.
"""

from sqlalchemy.orm import Session

from app.models.recommendation import Recommendation
from app.repositories.base import BaseRepository


class RecommendationRepository(BaseRepository[Recommendation]):
    """Persistence operations for recommendations, scoped per user."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, Recommendation)

    def _base_query(
        self,
        user_id: int,
        *,
        recommendation_type: str | None = None,
        priority: str | None = None,
        include_applied: bool = False,
    ):
        """Query for the user's recommendations with optional filters."""
        query = self.db.query(Recommendation).filter(
            Recommendation.user_id == user_id
        )
        if recommendation_type:
            query = query.filter(
                Recommendation.recommendation_type == recommendation_type
            )
        if priority:
            query = query.filter(Recommendation.priority == priority)
        if not include_applied:
            query = query.filter(Recommendation.is_applied.is_(False))
        return query

    def list_for_user(
        self,
        user_id: int,
        *,
        skip: int = 0,
        limit: int = 50,
        recommendation_type: str | None = None,
        priority: str | None = None,
        include_applied: bool = False,
    ) -> list[Recommendation]:
        """Return the user's recommendations, newest first."""
        return (
            self._base_query(
                user_id,
                recommendation_type=recommendation_type,
                priority=priority,
                include_applied=include_applied,
            )
            .order_by(Recommendation.created_at.desc(), Recommendation.id.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def count_for_user(
        self,
        user_id: int,
        *,
        recommendation_type: str | None = None,
        priority: str | None = None,
        include_applied: bool = False,
    ) -> int:
        """Count the user's recommendations with the same filters."""
        return self._base_query(
            user_id,
            recommendation_type=recommendation_type,
            priority=priority,
            include_applied=include_applied,
        ).count()

    def get_for_user(self, user_id: int, recommendation_id: int) -> Recommendation | None:
        """Return one recommendation only when it belongs to the user."""
        return (
            self.db.query(Recommendation)
            .filter(
                Recommendation.user_id == user_id,
                Recommendation.id == recommendation_id,
            )
            .first()
        )

    def update_flags(
        self,
        recommendation: Recommendation,
        *,
        is_read: bool | None = None,
        is_applied: bool | None = None,
    ) -> Recommendation:
        """Set read/applied flags in place and commit."""
        if is_read is not None:
            recommendation.is_read = is_read
        if is_applied is not None:
            recommendation.is_applied = is_applied
        self.db.commit()
        self.db.refresh(recommendation)
        return recommendation

    def delete_open_for_user(self, user_id: int) -> int:
        """Remove every recommendation that was not applied; returns row count."""
        deleted = (
            self.db.query(Recommendation)
            .filter(
                Recommendation.user_id == user_id,
                Recommendation.is_applied.is_(False),
            )
            .delete()
        )
        self.db.commit()
        return deleted or 0

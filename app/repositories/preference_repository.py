"""Repository for user preferences (one-to-one with users)."""

from sqlalchemy.orm import Session

from app.models.user_preference import UserPreference
from app.repositories.base import BaseRepository


class UserPreferenceRepository(BaseRepository[UserPreference]):
    """Persistence operations for per-user preferences."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, UserPreference)

    def get_by_user_id(self, user_id: int) -> UserPreference | None:
        """Return the preference row for a user, or None when not yet created."""
        return (
            self.db.query(UserPreference)
            .filter(UserPreference.user_id == user_id)
            .first()
        )
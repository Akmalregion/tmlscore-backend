"""Service functions for user preferences (lazy-create + upsert)."""

from sqlalchemy.orm import Session

from app.models.user_preference import UserPreference
from app.repositories.preference_repository import UserPreferenceRepository

# Defaults used when a preference row is created for the first time.
DEFAULT_PREFERENCES = {
    "currency": "UZS",
    "language": "uz",
    "theme": "system",
    "email_notifications": True,
    "sms_notifications": False,
    "score_change_alerts": True,
}


def get_or_create_preferences(db: Session, user_id: int) -> UserPreference:
    """Return the user's preferences, creating them with defaults on first use."""
    repo = UserPreferenceRepository(db)
    preferences = repo.get_by_user_id(user_id)
    if preferences is None:
        preferences = UserPreference(user_id=user_id, **DEFAULT_PREFERENCES)
        repo.create(preferences)
    return preferences


def update_preferences(db: Session, user_id: int, values: dict) -> UserPreference:
    """Apply a partial update to the user's preferences (upsert semantics)."""
    repo = UserPreferenceRepository(db)
    preferences = get_or_create_preferences(db, user_id)
    for key, value in values.items():
        setattr(preferences, key, value)
    db.commit()
    db.refresh(preferences)
    return preferences
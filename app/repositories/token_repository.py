"""Repository for refresh-token storage, rotation and revocation."""

from datetime import datetime, timezone

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.refresh_token import RefreshToken
from app.repositories.base import BaseRepository


class RefreshTokenRepository(BaseRepository[RefreshToken]):
    """Persistence operations for opaque refresh tokens (hashed at rest)."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, RefreshToken)

    def find_active_by_hash(self, token_hash: str) -> RefreshToken | None:
        """Return a non-revoked, not-yet-expired token by its SHA-256 digest."""
        return (
            self.db.query(RefreshToken)
            .filter(
                RefreshToken.token_hash == token_hash,
                RefreshToken.revoked_at.is_(None),
            )
            .first()
        )

    def revoke(self, token: RefreshToken) -> None:
        """Revoke a single refresh token (called during logout)."""
        token.revoked_at = datetime.now(timezone.utc)
        self.db.commit()

    def revoke_by_id(self, token_id: int) -> None:
        """Revoke a refresh token by id (used when its session is revoked)."""
        token = self.db.get(RefreshToken, token_id)
        if token is not None:
            token.revoked_at = datetime.now(timezone.utc)
            self.db.commit()

    def revoke_all_for_user(self, user_id: int) -> None:
        """Revoke every active refresh token belonging to a user."""
        self.db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(timezone.utc))
        )
        self.db.commit()

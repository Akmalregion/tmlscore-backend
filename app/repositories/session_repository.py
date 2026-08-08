"""Repository for login-session records (device/IP bookkeeping)."""

from datetime import datetime, timezone

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.session import Session as UserSession
from app.repositories.base import BaseRepository


class SessionRepository(BaseRepository[UserSession]):
    """Persistence operations for authenticated login sessions."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, UserSession)

    def create_session(
        self,
        *,
        user_id: int,
        refresh_token_id: int,
        ip_address: str | None,
        user_agent: str | None,
        expires_at: datetime | None,
    ) -> UserSession:
        """Record a new login session bound to a refresh token."""
        session = UserSession(
            user_id=user_id,
            refresh_token_id=refresh_token_id,
            ip_address=ip_address,
            user_agent=user_agent,
            expires_at=expires_at,
        )
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)
        return session

    def revoke_by_refresh_token(self, refresh_token_id: int) -> None:
        """Revoke the session currently linked to a refresh token."""
        session = (
            self.db.query(UserSession)
            .filter(UserSession.refresh_token_id == refresh_token_id)
            .first()
        )
        if session is not None:
            session.revoked_at = datetime.now(timezone.utc)
            self.db.commit()

    def list_for_user(self, user_id: int, limit: int = 100) -> list[UserSession]:
        """Return a user's sessions, newest first (revoked ones included)."""
        return (
            self.db.query(UserSession)
            .filter(UserSession.user_id == user_id)
            .order_by(UserSession.created_at.desc())
            .limit(limit)
            .all()
        )

    def revoke_by_id(self, user_id: int, session_id: int) -> UserSession | None:
        """Revoke one of a user's own sessions; ``None`` when not found/owned."""
        session = (
            self.db.query(UserSession)
            .filter(
                UserSession.id == session_id,
                UserSession.user_id == user_id,
            )
            .first()
        )
        if session is None:
            return None
        session.revoked_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(session)
        return session

    def revoke_all_for_user(self, user_id: int) -> None:
        """Revoke every active session belonging to a user."""
        self.db.execute(
            update(UserSession)
            .where(
                UserSession.user_id == user_id,
                UserSession.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(timezone.utc))
        )
        self.db.commit()

"""Repository for in-app notifications."""

from datetime import datetime, timezone

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.notification import Notification
from app.repositories.base import BaseRepository


class NotificationRepository(BaseRepository[Notification]):
    """Persistence operations for notifications scoped to a user."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, Notification)

    def list_for_user(
        self,
        user_id: int,
        skip: int = 0,
        limit: int = 50,
        unread_only: bool = False,
    ) -> list[Notification]:
        """Return the user's notifications, newest first, with pagination."""
        query = self.db.query(Notification).filter(Notification.user_id == user_id)
        if unread_only:
            query = query.filter(Notification.is_read.is_(False))
        return (
            query.order_by(Notification.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def count_for_user(self, user_id: int, unread_only: bool = False) -> int:
        """Count the user's notifications, optionally only unread ones."""
        query = self.db.query(Notification).filter(Notification.user_id == user_id)
        if unread_only:
            query = query.filter(Notification.is_read.is_(False))
        return query.count()

    def get_for_user(self, user_id: int, notification_id: int) -> Notification | None:
        """Return one notification only when it belongs to the user."""
        return (
            self.db.query(Notification)
            .filter(
                Notification.user_id == user_id,
                Notification.id == notification_id,
            )
            .first()
        )

    def create_notification(
        self,
        *,
        user_id: int,
        type: str,
        title: str,
        body: str | None = None,
    ) -> Notification:
        """Persist a new notification and return it with generated fields loaded."""
        notification = Notification(
            user_id=user_id,
            type=type,
            title=title,
            body=body,
        )
        self.db.add(notification)
        self.db.commit()
        self.db.refresh(notification)
        return notification

    def recent_by_title(
        self,
        user_id: int,
        title: str,
        since: datetime,
    ) -> Notification | None:
        """Return a matching notification created after ``since``, if any.

        Used to keep generated smart notifications idempotent: the same
        insight is not delivered twice within the deduplication window.
        """
        return (
            self.db.query(Notification)
            .filter(
                Notification.user_id == user_id,
                Notification.title == title,
                Notification.created_at >= since,
            )
            .order_by(Notification.created_at.desc())
            .first()
        )

    def mark_read(self, notification: Notification) -> Notification:
        """Mark a single notification as read (idempotent)."""
        if not notification.is_read:
            notification.is_read = True
            notification.read_at = datetime.now(timezone.utc)
            self.db.commit()
            self.db.refresh(notification)
        return notification

    def mark_all_read(self, user_id: int) -> int:
        """Mark every unread notification of the user as read; returns row count."""
        result = self.db.execute(
            update(Notification)
            .where(
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
            .values(is_read=True, read_at=datetime.now(timezone.utc))
        )
        self.db.commit()
        return result.rowcount or 0

    def delete_for_user(self, user_id: int, notification_id: int) -> bool:
        """Delete one notification if it belongs to the user."""
        notification = self.get_for_user(user_id, notification_id)
        if notification is None:
            return False
        self.db.delete(notification)
        self.db.commit()
        return True

    def clear_for_user(self, user_id: int) -> int:
        """Delete every notification of the user; returns the number removed."""
        deleted = (
            self.db.query(Notification)
            .filter(Notification.user_id == user_id)
            .delete()
        )
        self.db.commit()
        return deleted or 0
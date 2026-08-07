"""High-level notification helpers used by endpoints and future modules.

Other modules (credit score, recommendations, loans, ...) call
``create_notification`` to push in-app alerts to users without touching the
repository directly.
"""

from sqlalchemy.orm import Session

from app.models.notification import Notification
from app.repositories.notification_repository import NotificationRepository


def create_notification(
    db: Session,
    *,
    user_id: int,
    type: str = "info",
    title: str,
    body: str | None = None,
) -> Notification:
    """Create a new notification for a user."""
    return NotificationRepository(db).create_notification(
        user_id=user_id,
        type=type,
        title=title,
        body=body,
    )


def list_notifications(
    db: Session,
    user_id: int,
    skip: int = 0,
    limit: int = 50,
    unread_only: bool = False,
) -> list[Notification]:
    """Return a page of the user's notifications (newest first)."""
    return NotificationRepository(db).list_for_user(
        user_id,
        skip=skip,
        limit=limit,
        unread_only=unread_only,
    )


def count_notifications(
    db: Session,
    user_id: int,
    unread_only: bool = False,
) -> int:
    """Return the number of notifications (optionally only unread ones)."""
    return NotificationRepository(db).count_for_user(
        user_id, unread_only=unread_only
    )


def get_notification(
    db: Session, user_id: int, notification_id: int
) -> Notification | None:
    """Return one notification only if it belongs to the user."""
    return NotificationRepository(db).get_for_user(user_id, notification_id)


def mark_notification_read(
    db: Session, user_id: int, notification_id: int
) -> Notification | None:
    """Mark one notification as read; returns None when not found."""
    repo = NotificationRepository(db)
    notification = repo.get_for_user(user_id, notification_id)
    return repo.mark_read(notification) if notification is not None else None


def mark_all_notifications_read(db: Session, user_id: int) -> int:
    """Mark all the user's notifications as read; returns the row count."""
    return NotificationRepository(db).mark_all_read(user_id)


def delete_notification(
    db: Session, user_id: int, notification_id: int
) -> bool:
    """Delete one notification; returns False when it does not exist."""
    return NotificationRepository(db).delete_for_user(user_id, notification_id)


def clear_notifications(db: Session, user_id: int) -> int:
    """Delete every notification of the user; returns the number removed."""
    return NotificationRepository(db).clear_for_user(user_id)
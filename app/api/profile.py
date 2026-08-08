"""Authenticated user profile endpoints: /users/me.

Includes the user's own profile CRUD, password change, account deactivation,
avatar upload, preferences and in-app notifications. Every endpoint resolves
the caller via ``get_current_user`` so users can only act on their own data.
"""

import os
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.core.config import settings
from app.db.database import get_db
from app.models.user import User
from app.repositories.audit_repository import AuditLogRepository
from app.repositories.session_repository import SessionRepository
from app.repositories.token_repository import RefreshTokenRepository
from app.schemas.auth import MessageResponse
from app.schemas.notification import (
    NotificationList,
    NotificationRead,
    UnreadCountResponse,
)
from app.schemas.preference import (
    UserPreferenceRead,
    UserPreferenceUpdate,
)
from app.schemas.profile import AvatarResponse, ChangePasswordRequest
from app.schemas.security import (
    AuditEventList,
    AuditEventRead,
    SessionList,
    SessionRead,
)
from app.schemas.user import UserRead, UserUpdate
from app.services.audit_service import record_audit
from app.services.notification_service import (
    clear_notifications,
    count_notifications,
    delete_notification,
    get_notification,
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
)
from app.services.preference_service import (
    get_or_create_preferences,
    update_preferences,
)
from app.services.user_service import (
    change_password,
    deactivate_user,
    find_existing_user_for_update,
    partial_edit_user,
    set_avatar,
)

router = APIRouter(prefix="/users/me", tags=["profile"])

# Allowed avatar image formats -> stored file extension.
AVATAR_ALLOWED_CONTENT_TYPES = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}
AVATAR_SUBDIR = "avatars"


def _avatar_dir(user_id: int) -> str:
    """Absolute path where a user's avatar files live."""
    return os.path.join(settings.UPLOAD_DIR, AVATAR_SUBDIR, str(user_id))


def _delete_avatar_file(avatar_url: str | None) -> None:
    """Best-effort removal of the file behind a public avatar URL."""
    if not avatar_url:
        return
    prefix = "/uploads/"
    if not avatar_url.startswith(prefix):
        return
    path = os.path.join(settings.UPLOAD_DIR, avatar_url[len(prefix):])
    try:
        if os.path.isfile(path):
            os.remove(path)
    except OSError:
        # A missing or locked file must never break the API flow.
        pass


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------


@router.get("", response_model=UserRead)
def read_profile(current_user: User = Depends(get_current_user)):
    """Return the authenticated user's full profile."""
    return current_user


@router.patch("", response_model=UserRead)
def update_profile(
    payload: UserUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update the authenticated user's own profile."""
    email = payload.email if payload.email is not None else current_user.email
    passport_number = (
        payload.passport_number
        if payload.passport_number is not None
        else current_user.passport_number
    )
    existing_user = find_existing_user_for_update(
        db,
        user_id=current_user.id,
        email=email,
        passport_number=passport_number,
    )
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email or passport number already registered",
        )

    updated = partial_edit_user(db, current_user.id, payload)
    record_audit(
        db,
        "profile_updated",
        user_id=current_user.id,
        entity_type="user",
        entity_id=current_user.id,
        request=request,
        details={"fields": list(payload.model_dump(exclude_unset=True).keys())},
    )
    return updated


@router.post("/change-password", response_model=MessageResponse)
def change_my_password(
    payload: ChangePasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Change the authenticated user's password.

    The current password must be provided; on success every existing login
    session (refresh token) is revoked so all devices are signed out.
    """
    user = change_password(
        db,
        current_user.id,
        payload.current_password,
        payload.new_password,
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )

    SessionRepository(db).revoke_all_for_user(user.id)
    record_audit(
        db,
        "password_changed",
        user_id=user.id,
        entity_type="user",
        entity_id=user.id,
        request=request,
    )
    return MessageResponse(
        message="Password changed successfully. You have been signed out of all devices."
    )


# ---------------------------------------------------------------------------
# Security Center (Phase 2, Task 3): sessions + the user's own audit trail
# ---------------------------------------------------------------------------


def _session_read(session) -> SessionRead:
    """Build a SessionRead with an ``is_active`` flag from a Session row."""
    now = datetime.now(timezone.utc)
    is_active = session.revoked_at is None and (
        session.expires_at is None or session.expires_at > now
    )
    read = SessionRead.model_validate(session)
    read.is_active = is_active
    return read


@router.get("/sessions", response_model=SessionList)
def list_my_sessions(
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SessionList:
    """List the caller's login sessions (active + recently revoked).

    Ownership-scoped: only ``current_user``'s own sessions are ever returned.
    """
    items = SessionRepository(db).list_for_user(current_user.id, limit=limit)
    return SessionList(
        total=len(items),
        items=[_session_read(item) for item in items],
    )


@router.post("/sessions/{session_id}/revoke", response_model=MessageResponse)
def revoke_my_session(
    session_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    """Revoke one of the caller's sessions and its refresh token.

    Returns 404 when the session does not exist or belongs to another user —
    sessions are never revocable cross-account.
    """
    session = SessionRepository(db).revoke_by_id(current_user.id, session_id)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Session not found"
        )

    if session.refresh_token_id is not None:
        RefreshTokenRepository(db).revoke_by_id(session.refresh_token_id)

    record_audit(
        db,
        "session_revoked",
        user_id=current_user.id,
        entity_type="session",
        entity_id=session.id,
        request=request,
        details={"ip_address": session.ip_address},
    )
    return MessageResponse(message="Session revoked")


@router.get("/audit", response_model=AuditEventList)
def list_my_audit(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AuditEventList:
    """Recent security events for the caller's account only.

    The query filters on ``user_id`` in SQL, so other users' audit rows are
    never readable through this endpoint.
    """
    repo = AuditLogRepository(db)
    items = repo.list_for_user(current_user.id, skip=skip, limit=limit)
    total = repo.count_for_user(current_user.id)
    return AuditEventList(
        total=total,
        items=[AuditEventRead.model_validate(item) for item in items],
    )


@router.delete("", response_model=MessageResponse)
def deactivate_my_account(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Soft-delete the authenticated user's account (is_active -> False)."""
    if not deactivate_user(db, current_user.id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    SessionRepository(db).revoke_all_for_user(current_user.id)
    record_audit(
        db,
        "account_deactivated",
        user_id=current_user.id,
        entity_type="user",
        entity_id=current_user.id,
        request=request,
    )
    return MessageResponse(message="Your account has been deactivated.")


# ---------------------------------------------------------------------------
# Avatar
# ---------------------------------------------------------------------------


@router.post("/avatar", response_model=AvatarResponse)
async def upload_avatar(
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Upload a new avatar image (JPEG / PNG / WebP)."""
    extension = AVATAR_ALLOWED_CONTENT_TYPES.get(file.content_type or "")
    if extension is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Avatar must be a JPEG, PNG or WebP image",
        )

    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    data = await file.read()
    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )
    if len(data) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Avatar exceeds the {settings.MAX_UPLOAD_SIZE_MB} MB limit",
        )

    # Replace any previously uploaded avatar file.
    _delete_avatar_file(current_user.avatar_url)
    subdir = _avatar_dir(current_user.id)
    os.makedirs(subdir, exist_ok=True)
    filename = f"{uuid4().hex}.{extension}"
    with open(os.path.join(subdir, filename), "wb") as fh:
        fh.write(data)

    avatar_url = f"/uploads/{AVATAR_SUBDIR}/{current_user.id}/{filename}"
    set_avatar(db, current_user.id, avatar_url)
    record_audit(
        db,
        "avatar_uploaded",
        user_id=current_user.id,
        entity_type="user",
        entity_id=current_user.id,
        request=request,
        details={"filename": filename},
    )
    return AvatarResponse(message="Avatar uploaded successfully", avatar_url=avatar_url)


@router.delete("/avatar", response_model=AvatarResponse)
def delete_avatar(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Remove the authenticated user's avatar."""
    _delete_avatar_file(current_user.avatar_url)
    set_avatar(db, current_user.id, None)
    record_audit(
        db,
        "avatar_deleted",
        user_id=current_user.id,
        entity_type="user",
        entity_id=current_user.id,
        request=request,
    )
    return AvatarResponse(message="Avatar deleted successfully", avatar_url=None)


# ---------------------------------------------------------------------------
# Preferences
# ---------------------------------------------------------------------------


@router.get("/preferences", response_model=UserPreferenceRead)
def read_my_preferences(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return the user's preferences, created with defaults on first access."""
    return get_or_create_preferences(db, current_user.id)


@router.put("/preferences", response_model=UserPreferenceRead)
def update_my_preferences(
    payload: UserPreferenceUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update the user's preferences (only sent fields are applied)."""
    values = payload.model_dump(exclude_unset=True)
    return update_preferences(db, current_user.id, values)


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------


@router.get("/notifications", response_model=NotificationList)
def list_my_notifications(
    skip: int = 0,
    limit: int = 50,
    unread_only: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return a page of the user's notifications, newest first."""
    limit = min(max(limit, 1), 100)
    items = list_notifications(
        db,
        current_user.id,
        skip=skip,
        limit=limit,
        unread_only=unread_only,
    )
    return NotificationList(
        total=count_notifications(db, current_user.id, unread_only=unread_only),
        unread_count=count_notifications(db, current_user.id, unread_only=True),
        items=items,
    )


@router.get("/notifications/unread-count", response_model=UnreadCountResponse)
def unread_notification_count(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return the number of unread notifications for the user."""
    return UnreadCountResponse(
        unread_count=count_notifications(db, current_user.id, unread_only=True)
    )


@router.get("/notifications/{notification_id}", response_model=NotificationRead)
def read_notification(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return a single notification owned by the user."""
    notification = get_notification(db, current_user.id, notification_id)
    if notification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found",
        )
    return notification


@router.patch("/notifications/read-all", response_model=MessageResponse)
def mark_all_my_notifications_read(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Mark every unread notification of the user as read."""
    marked = mark_all_notifications_read(db, current_user.id)
    return MessageResponse(message=f"{marked} notification(s) marked as read")


@router.patch("/notifications/{notification_id}/read", response_model=NotificationRead)
def mark_my_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Mark a single notification of the user as read."""
    notification = mark_notification_read(db, current_user.id, notification_id)
    if notification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found",
        )
    return notification


@router.delete("/notifications", response_model=MessageResponse)
def clear_my_notifications(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete every notification of the user."""
    cleared = clear_notifications(db, current_user.id)
    return MessageResponse(message=f"{cleared} notification(s) deleted")


@router.delete("/notifications/{notification_id}", response_model=MessageResponse)
def delete_my_notification(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete a single notification owned by the user."""
    if not delete_notification(db, current_user.id, notification_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found",
        )
    return MessageResponse(message="Notification deleted successfully")


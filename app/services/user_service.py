from sqlalchemy.orm import Session

from app.auth.security import hash_password, verify_password
from app.crud.user import (
    create_user,
    delete_user,
    get_all_users,
    get_user_by_email,
    get_user_by_email_or_passport,
    get_user_by_id,
    patch_user,
    update_user,
)


def list_users(db: Session, skip: int = 0, limit: int = 100):
    return get_all_users(db, skip=skip, limit=limit)


def find_user(db: Session, user_id: int):
    return get_user_by_id(db, user_id)


def find_user_by_email(db: Session, email: str):
    return get_user_by_email(db, email)


def find_existing_user(db: Session, email: str, passport_number: str | None):
    return get_user_by_email_or_passport(db, email, passport_number)


def find_existing_user_for_update(
    db: Session,
    user_id: int,
    email: str,
    passport_number: str | None,
):
    return get_user_by_email_or_passport(
        db,
        email,
        passport_number,
        exclude_user_id=user_id,
    )


def add_user(db: Session, user):
    return create_user(db, user)


def edit_user(db: Session, user_id: int, user):
    return update_user(db, user_id, user)


def partial_edit_user(db: Session, user_id: int, user):
    return patch_user(db, user_id, user)


def remove_user(db: Session, user_id: int):
    return delete_user(db, user_id)


def change_password(
    db: Session,
    user_id: int,
    current_password: str,
    new_password: str,
):
    """Verify the current password and store the new one.

    Returns the updated user, or ``None`` when the user does not exist or the
    current password is wrong.
    """
    user = get_user_by_id(db, user_id)
    if (
        user is None
        or user.hashed_password is None
        or not verify_password(current_password, user.hashed_password)
    ):
        return None

    user.hashed_password = hash_password(new_password)
    db.commit()
    db.refresh(user)
    return user


def deactivate_user(db: Session, user_id: int) -> bool:
    """Soft-delete a user by flipping ``is_active`` to False."""
    user = get_user_by_id(db, user_id)
    if user is None:
        return False
    user.is_active = False
    db.commit()
    return True


def set_avatar(db: Session, user_id: int, avatar_url: str | None):
    """Update the user's avatar URL (None clears it)."""
    user = get_user_by_id(db, user_id)
    if user is None:
        return None
    user.avatar_url = avatar_url
    db.commit()
    db.refresh(user)
    return user

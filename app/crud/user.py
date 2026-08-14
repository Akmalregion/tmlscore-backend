from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.auth.security import hash_password
from app.core.config import settings
from app.core.pii import decrypt_optional, encrypt_optional
from app.models.user import User
from app.schemas.user import UserCreate, UserUpdate


def get_all_users(db: Session, skip: int = 0, limit: int = 100):
    stmt = select(User).offset(skip).limit(limit)
    return db.execute(stmt).scalars().all()


def get_user_by_id(db: Session, user_id: int):
    return db.query(User).filter(User.id == user_id).first()


def get_user_by_email(db: Session, email: str):
    return db.query(User).filter(User.email == email).first()


def get_user_by_email_or_passport(
    db: Session,
    email: str,
    passport_number: str | None,
    exclude_user_id: int | None = None,
):
    """Find a user matching the email and/or passport.

    ``passport_number`` is optional since Phase 7 (public launch may not
    collect passports). A None passport must never widen the match to a
    ``passport_number IS NULL`` scan — that would let one registration claim
    every passport-less user, so the clause is simply skipped.

    Duplicate checks compare the provided plaintext against stored values.
    Legacy plaintext rows still collide; Fernet ciphertext is non-deterministic
    so encrypted duplicates may not be detected (acceptable while
    ``COLLECT_PASSPORT=false`` in production). Login is email-based.
    """
    conditions = [User.email == email]
    if passport_number:
        # Match leftover plaintext rows. Encrypted rows cannot be looked up by
        # re-encrypting (non-deterministic Fernet) — see docs/SECURITY.md.
        conditions.append(User.passport_number == passport_number)
    query = db.query(User).filter(or_(*conditions))
    if exclude_user_id is not None:
        query = query.filter(User.id != exclude_user_id)
    return query.first()


def _passport_to_store(passport_number: str | None) -> str | None:
    """Return the passport to persist under the current collection policy.

    Phase 7 public-launch policy is \"do not collect real passport data\".
    When ``settings.COLLECT_PASSPORT`` is False, any provided value is
    discarded instead of stored (never store PII we promise not to collect).
    When collection is on, values are encrypted at rest when
    ``PII_ENCRYPTION_KEY`` is configured (required in production).
    """
    if not settings.COLLECT_PASSPORT:
        return None
    return encrypt_optional(passport_number or None)


def _passport_from_store(stored: str | None) -> str | None:
    """Decrypt a stored passport for API responses (legacy plaintext passthrough)."""
    return decrypt_optional(stored)


def create_user(db: Session, user: UserCreate):
    data = user.model_dump(exclude={"password"})
    data["hashed_password"] = hash_password(user.password)
    # Phase 7: never store a passport we promised not to collect; else encrypt.
    data["passport_number"] = _passport_to_store(data.get("passport_number"))

    db_user = User(**data)

    db.add(db_user)
    db.commit()
    db.refresh(db_user)

    return db_user


def update_user(db: Session, user_id: int, user: UserCreate):
    db_user = get_user_by_id(db, user_id)

    if not db_user:
        return None

    data = user.model_dump(exclude={"password"})
    data["hashed_password"] = hash_password(user.password)
    # Phase 7: drop a passport supplied while collection is disabled.
    data["passport_number"] = _passport_to_store(data.get("passport_number"))

    for key, value in data.items():
        setattr(db_user, key, value)

    db.commit()
    db.refresh(db_user)

    return db_user


def patch_user(db: Session, user_id: int, user: UserUpdate):
    db_user = get_user_by_id(db, user_id)

    if not db_user:
        return None

    for key, value in user.model_dump(exclude_unset=True).items():
        if key == "passport_number":
            # Drop while collection is off; otherwise encrypt at rest.
            value = _passport_to_store(value)
        setattr(db_user, key, value)

    db.commit()
    db.refresh(db_user)

    return db_user


def delete_user(db: Session, user_id: int):
    db_user = get_user_by_id(db, user_id)

    if not db_user:
        return False

    db.delete(db_user)
    db.commit()

    return True

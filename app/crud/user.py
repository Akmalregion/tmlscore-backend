from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.auth.security import hash_password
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
    passport_number: str,
    exclude_user_id: int | None = None,
):
    query = db.query(User).filter(
        or_(User.email == email, User.passport_number == passport_number)
    )
    if exclude_user_id is not None:
        query = query.filter(User.id != exclude_user_id)
    return query.first()


def create_user(db: Session, user: UserCreate):
    data = user.model_dump(exclude={"password"})
    data["hashed_password"] = hash_password(user.password)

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

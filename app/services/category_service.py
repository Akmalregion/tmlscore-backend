"""Service functions for transaction categories (system + user-defined).

Business rules enforced here:
- A category type must be one of ``income`` / ``expense``.
- Category names are unique per user (system rows are shared).
- System categories are read-only for users: they can never be edited or deleted.
- Deleting a user category is safe: transactions keep their ``category`` label
  and their ``category_id`` is set to NULL by the ``ON DELETE SET NULL`` rule.
"""

from sqlalchemy.orm import Session

from app.models.category import Category
from app.repositories.category_repository import CategoryRepository
from app.schemas.category import CategoryCreate, CategoryUpdate, VALID_CATEGORY_TYPES


class CategoryValidationError(ValueError):
    """Raised for invalid category payloads (mapped to a 400 response)."""


class CategoryPermissionError(PermissionError):
    """Raised when a user tries to modify a system category (mapped to 403)."""


def list_categories(
    db: Session,
    user_id: int,
    *,
    skip: int = 0,
    limit: int = 100,
    category_type: str | None = None,
) -> tuple[list[Category], int]:
    """Return (items, total) of system + user categories for the user."""
    repo = CategoryRepository(db)
    items = repo.list_for_user(
        user_id,
        skip=skip,
        limit=limit,
        category_type=category_type,
    )
    total = repo.count_for_user(user_id, category_type=category_type)
    return items, total


def get_category(db: Session, user_id: int, category_id: int) -> Category | None:
    """Return a category when it is a system row or owned by the user."""
    return CategoryRepository(db).get_for_user(user_id, category_id)


def create_category(
    db: Session,
    user_id: int,
    data: CategoryCreate,
) -> Category:
    """Create a new user-owned category (never a system row)."""
    if data.category_type not in VALID_CATEGORY_TYPES:
        raise CategoryValidationError(
            "category_type must be one of: " + ", ".join(VALID_CATEGORY_TYPES)
        )

    repo = CategoryRepository(db)
    if repo.find_by_name(user_id, data.name) is not None:
        raise CategoryValidationError("You already have a category with this name")

    category = Category(user_id=user_id, is_system=False, **data.model_dump())
    return repo.create(category)


def update_category(
    db: Session,
    user_id: int,
    category_id: int,
    data: CategoryUpdate,
) -> Category | None:
    """Partially update a user-owned category; returns None when not found."""
    repo = CategoryRepository(db)
    category = repo.get_for_user(user_id, category_id)
    if category is None:
        return None
    if category.is_system:
        raise CategoryPermissionError("System categories cannot be edited")

    values = data.model_dump(exclude_unset=True)
    if values.get("category_type") not in (None, *VALID_CATEGORY_TYPES):
        raise CategoryValidationError(
            "category_type must be one of: " + ", ".join(VALID_CATEGORY_TYPES)
        )

    new_name = values.get("name")
    if new_name is not None:
        existing = repo.find_by_name(user_id, new_name)
        if existing is not None and existing.id != category.id:
            raise CategoryValidationError("You already have a category with this name")

    return repo.update(category, **values)


def delete_category(db: Session, user_id: int, category_id: int) -> bool:
    """Delete a user-owned category; returns False when not found."""
    repo = CategoryRepository(db)
    category = repo.get_for_user(user_id, category_id)
    if category is None:
        return False
    if category.is_system:
        raise CategoryPermissionError("System categories cannot be deleted")
    repo.delete(category)
    return True

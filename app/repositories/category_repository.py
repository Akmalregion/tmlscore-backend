"""Repository for transaction categories.

Categories are either platform system rows (``is_system``, shared by all users)
or user-defined rows scoped to a single user. All category queries are scoped
so a user can only ever see or own what they are allowed to.
"""

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.category import Category
from app.repositories.base import BaseRepository


class CategoryRepository(BaseRepository[Category]):
    """Persistence operations for categories, scoped per user."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, Category)

    def list_for_user(
        self,
        user_id: int,
        *,
        skip: int = 0,
        limit: int = 100,
        category_type: str | None = None,
        include_system: bool = True,
    ) -> list[Category]:
        """Return system categories plus the user's own, name-sorted."""
        query = self._scoped_query(
            user_id, category_type=category_type, include_system=include_system
        )
        return (
            query.order_by(Category.is_system.desc(), Category.name.asc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def count_for_user(
        self,
        user_id: int,
        *,
        category_type: str | None = None,
        include_system: bool = True,
    ) -> int:
        """Count system categories plus the user's own matching the filters."""
        query = self._scoped_query(
            user_id, category_type=category_type, include_system=include_system
        )
        return query.count()

    def get_for_user(self, user_id: int, category_id: int) -> Category | None:
        """Return a category when it is a system row or owned by the user."""
        return (
            self.db.query(Category)
            .filter(
                Category.id == category_id,
                or_(Category.user_id == user_id, Category.is_system.is_(True)),
            )
            .first()
        )

    def get_own(self, user_id: int, category_id: int) -> Category | None:
        """Return a category strictly owned by the user (never a system row)."""
        return (
            self.db.query(Category)
            .filter(
                Category.id == category_id,
                Category.user_id == user_id,
            )
            .first()
        )

    def find_by_name(self, user_id: int, name: str) -> Category | None:
        """Return a user-owned category with the given name (case-insensitive)."""
        return (
            self.db.query(Category)
            .filter(Category.user_id == user_id, Category.name.ilike(name))
            .first()
        )

    def _scoped_query(
        self,
        user_id: int,
        *,
        category_type: str | None,
        include_system: bool,
    ):
        query = self.db.query(Category)
        if include_system:
            query = query.filter(
                or_(Category.user_id == user_id, Category.is_system.is_(True))
            )
        else:
            query = query.filter(Category.user_id == user_id)
        if category_type:
            query = query.filter(Category.category_type == category_type)
        return query

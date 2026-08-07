"""Generic base repository implementing the Repository pattern.

A repository isolates the persistence layer from the rest of the application.
Each domain model gets its own small repository that inherits from
``BaseRepository`` and adds model-specific queries. This keeps SQLAlchemy
usage inside one layer and makes the codebase easy to test and maintain.
"""

from typing import Generic, TypeVar

from sqlalchemy.orm import Session

from app.db.database import Base

ModelType = TypeVar("ModelType", bound=Base)


class BaseRepository(Generic[ModelType]):
    """Provide common CRUD operations for a SQLAlchemy model."""

    def __init__(self, db: Session, model: type[ModelType]) -> None:
        """Initialize the repository with a session and the model class."""
        self.db = db
        self.model = model

    def get(self, obj_id: int) -> ModelType | None:
        """Return a single entity by primary key, or None if not found."""
        return self.db.get(self.model, obj_id)

    def list(
        self,
        skip: int = 0,
        limit: int = 100,
        order_by: str | None = None,
        descending: bool = False,
        **filters: object,
    ) -> list[ModelType]:
        """Return entities with optional filtering, sorting and pagination."""
        query = self.db.query(self.model)

        for field, value in filters.items():
            query = query.filter(getattr(self.model, field) == value)

        if order_by is not None:
            column = getattr(self.model, order_by)
            query = query.order_by(column.desc() if descending else column.asc())

        return query.offset(skip).limit(limit).all()

    def count(self, **filters: object) -> int:
        """Return the number of entities matching the given filters."""
        query = self.db.query(self.model)
        for field, value in filters.items():
            query = query.filter(getattr(self.model, field) == value)
        return query.count()

    def create(self, obj: ModelType) -> ModelType:
        """Persist a new entity and return it with generated fields loaded."""
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return obj

    def update(self, obj: ModelType, **values: object) -> ModelType:
        """Update the given entity in place and return it."""
        for key, value in values.items():
            setattr(obj, key, value)
        self.db.commit()
        self.db.refresh(obj)
        return obj

    def delete(self, obj: ModelType) -> None:
        """Delete the given entity from the database."""
        self.db.delete(obj)
        self.db.commit()

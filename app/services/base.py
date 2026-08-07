"""Base service class for shared business-logic concerns."""

from typing import Generic, TypeVar

from app.repositories.base import BaseRepository

RepositoryType = TypeVar("RepositoryType", bound=BaseRepository)


class BaseService(Generic[RepositoryType]):
    """Thin base class that wires a service to its repository.

    Concrete services should inherit from this class and add the actual
    business rules (validation, domain logic, cross-entity orchestration).
    """

    def __init__(self, repository: RepositoryType) -> None:
        """Initialize the service with its data-access repository."""
        self.repository = repository

"""Service layer: application / business logic independent of transport.

Services orchestrate repositories, enforce business rules and are directly
testable. Endpoints stay thin and only handle HTTP concerns.
"""

from app.services.base import BaseService

__all__ = ["BaseService"]


"""Dispute service: create + list the current user's data-dispute requests.

Foundation only — there is deliberately no admin review workflow yet, so the
``status`` field simply records where the request is in its lifecycle
(``OPEN`` -> ``UNDER_REVIEW`` -> ``RESOLVED`` | ``REJECTED``). Every read and
write is ownership-scoped to the authenticated user, enforced by the
repository layer.
"""

from sqlalchemy.orm import Session

from app.models.dispute import DISPUTE_STATUSES, DISPUTE_TYPES, Dispute
from app.repositories.dispute_repository import DisputeRepository

MAX_DESCRIPTION_LENGTH = 4000


class DisputeValidationError(ValueError):
    """Raised for invalid dispute payloads (mapped to a 400 response)."""


def create_dispute(
    db: Session,
    user_id: int,
    *,
    dispute_type: str,
    description: str,
) -> Dispute:
    """Create a new ``OPEN`` dispute owned by the user."""
    if dispute_type not in DISPUTE_TYPES:
        raise DisputeValidationError(
            "type must be one of: " + ", ".join(DISPUTE_TYPES)
        )
    description = (description or "").strip()
    if not description:
        raise DisputeValidationError("description is required")
    if len(description) > MAX_DESCRIPTION_LENGTH:
        raise DisputeValidationError(
            f"description is too long (max {MAX_DESCRIPTION_LENGTH} characters)"
        )
    dispute = Dispute(
        user_id=user_id,
        type=dispute_type,
        description=description,
        status="OPEN",
    )
    return DisputeRepository(db).create(dispute)


def list_disputes(
    db: Session,
    user_id: int,
    *,
    status: str | None = None,
    skip: int = 0,
    limit: int = 50,
) -> tuple[list[Dispute], int]:
    """Return ``(items, total)`` of the user's disputes, newest first."""
    if status is not None and status not in DISPUTE_STATUSES:
        raise DisputeValidationError(
            "status must be one of: " + ", ".join(DISPUTE_STATUSES)
        )
    repo = DisputeRepository(db)
    return (
        repo.list_for_user(user_id, status=status, skip=skip, limit=limit),
        repo.count_for_user(user_id, status=status),
    )

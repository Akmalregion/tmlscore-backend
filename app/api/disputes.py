"""Dispute endpoints: /disputes — the current user's data-dispute requests.

A dispute is how a user tells the platform "this information is wrong"
(an incorrect transaction, debt, profile/financial information, score factor
or an unauthorized activity). Every endpoint is ownership-scoped: a user only
ever sees or creates their own disputes. There is deliberately no admin /
compliance workflow yet — just create + list with a status lifecycle.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.dispute import DisputeCreate, DisputeList, DisputeRead
from app.services.dispute_service import (
    DisputeValidationError,
    create_dispute,
    list_disputes,
)

router = APIRouter(prefix="/disputes", tags=["disputes"])


@router.post("", response_model=DisputeRead, status_code=status.HTTP_201_CREATED)
def submit_dispute(
    payload: DisputeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DisputeRead:
    """Submit a new dispute about the user's own financial data."""
    try:
        dispute = create_dispute(
            db,
            current_user.id,
            dispute_type=payload.type,
            description=payload.description,
        )
    except DisputeValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    return DisputeRead.model_validate(dispute)


@router.get("", response_model=DisputeList)
def my_disputes(
    dispute_status: str | None = Query(default=None, alias="status"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DisputeList:
    """List the current user's disputes, newest first."""
    try:
        items, total = list_disputes(
            db, current_user.id, status=dispute_status, skip=skip, limit=limit
        )
    except DisputeValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    return DisputeList(
        total=total,
        items=[DisputeRead.model_validate(item) for item in items],
    )

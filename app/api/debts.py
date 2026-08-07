"""Debt endpoints: /debts.

All endpoints are ownership-scoped to the authenticated user. Overdue
refreshing happens automatically on reads, so users always see the current
status without explicit housekeeping.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.debt import (
    DebtCreate,
    DebtList,
    DebtPayRequest,
    DebtRead,
    DebtSummary,
    DebtUpdate,
    VALID_DEBT_DIRECTIONS,
    VALID_DEBT_STATUSES,
)
from app.services.debt_service import (
    DebtValidationError,
    create_debt,
    delete_debt,
    get_debt,
    get_debt_summary,
    list_debts,
    pay_debt,
    update_debt,
)

router = APIRouter(prefix="/debts", tags=["debts"])


def _not_found(debt_id: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Debt {debt_id} not found",
    )


@router.get("", response_model=DebtList)
def list_debts_endpoint(
    status_filter: str | None = Query(default=None, alias="status"),
    direction_filter: str | None = Query(default=None, alias="direction"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DebtList:
    """List the user's debts, optionally filtered by status/direction."""
    if status_filter and status_filter not in VALID_DEBT_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status; expected one of {', '.join(VALID_DEBT_STATUSES)}",
        )
    if direction_filter and direction_filter not in VALID_DEBT_DIRECTIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid direction; expected one of "
            f"{', '.join(VALID_DEBT_DIRECTIONS)}",
        )
    items, total = list_debts(
        db,
        current_user.id,
        status=status_filter,
        direction=direction_filter,
        skip=skip,
        limit=limit,
    )
    return DebtList(total=total, items=items)


@router.post("", response_model=DebtRead, status_code=status.HTTP_201_CREATED)
def create_debt_endpoint(
    payload: DebtCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DebtRead:
    """Create a new debt (borrowed or lent)."""
    try:
        debt = create_debt(db, current_user.id, payload)
    except DebtValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return debt


@router.get("/summary", response_model=DebtSummary)
def debt_summary_endpoint(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DebtSummary:
    """Return aggregated debt totals (payable/receivable/overdue)."""
    return get_debt_summary(db, current_user.id)


@router.get("/{debt_id}", response_model=DebtRead)
def get_debt_endpoint(
    debt_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DebtRead:
    """Return one debt belonging to the user."""
    debt = get_debt(db, current_user.id, debt_id)
    if debt is None:
        raise _not_found(debt_id)
    return debt


@router.patch("/{debt_id}", response_model=DebtRead)
def update_debt_endpoint(
    debt_id: int,
    payload: DebtUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DebtRead:
    """Partially update a debt (balance, due date, description, ...)."""
    try:
        debt = update_debt(db, current_user.id, debt_id, payload)
    except DebtValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if debt is None:
        raise _not_found(debt_id)
    return debt


@router.delete("/{debt_id}", response_model=MessageResponse)
def delete_debt_endpoint(
    debt_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    """Delete one debt belonging to the user."""
    if not delete_debt(db, current_user.id, debt_id):
        raise _not_found(debt_id)
    return MessageResponse(message="Debt deleted successfully")


@router.post("/{debt_id}/pay", response_model=DebtRead)
def pay_debt_endpoint(
    debt_id: int,
    payload: DebtPayRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DebtRead:
    """Apply a partial or full payment; a full payment closes the debt."""
    try:
        debt = pay_debt(db, current_user.id, debt_id, payload.amount)
    except DebtValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if debt is None:
        raise _not_found(debt_id)
    return debt

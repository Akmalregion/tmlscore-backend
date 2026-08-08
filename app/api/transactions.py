"""Transaction endpoints: /transactions.

Authenticated users manage their own financial transactions with rich
filtering (type, category, date range, amount range, free-text search),
sorting and pagination, plus a summary endpoint for dashboard totals.
"""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.transaction import (
    TransactionCreate,
    TransactionList,
    TransactionRead,
    TransactionSummary,
    TransactionUpdate,
)
from app.services.transaction_service import (
    TransactionValidationError,
    create_transaction,
    delete_transaction,
    get_transaction,
    list_transactions,
    summarize_transactions,
    update_transaction,
)

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.get("", response_model=TransactionList)
def read_transactions(
    transaction_type: str | None = Query(default=None, description="income | expense"),
    category_id: int | None = Query(default=None),
    card_id: int | None = Query(default=None, description="Filter by linked card"),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    min_amount: float | None = Query(default=None, ge=0),
    max_amount: float | None = Query(default=None, ge=0),
    search: str | None = Query(default=None, max_length=255),
    sort_by: str = Query(default="transaction_date"),
    order: str = Query(default="desc", pattern="^(asc|desc)$"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List the user's transactions with filters, sorting and pagination."""
    items, total = list_transactions(
        db,
        current_user.id,
        skip=skip,
        limit=limit,
        transaction_type=transaction_type,
        category_id=category_id,
        card_id=card_id,
        date_from=date_from,
        date_to=date_to,
        min_amount=min_amount,
        max_amount=max_amount,
        search=search,
        sort_by=sort_by,
        order=order,
    )
    return TransactionList(total=total, items=items)


@router.get("/summary", response_model=TransactionSummary)
def read_transaction_summary(
    category_id: int | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return income/expense/net totals for the user within the filters."""
    return summarize_transactions(
        db,
        current_user.id,
        category_id=category_id,
        date_from=date_from,
        date_to=date_to,
    )


@router.post("", response_model=TransactionRead, status_code=status.HTTP_201_CREATED)
def create_transaction_endpoint(
    payload: TransactionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new transaction for the authenticated user."""
    try:
        return create_transaction(db, current_user.id, payload)
    except TransactionValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/{transaction_id}", response_model=TransactionRead)
def read_transaction(
    transaction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return one of the user's transactions."""
    transaction = get_transaction(db, current_user.id, transaction_id)
    if transaction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found",
        )
    return transaction


@router.patch("/{transaction_id}", response_model=TransactionRead)
def update_transaction_endpoint(
    transaction_id: int,
    payload: TransactionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Partially update one of the user's transactions."""
    try:
        transaction = update_transaction(db, current_user.id, transaction_id, payload)
    except TransactionValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if transaction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found",
        )
    return transaction


@router.delete("/{transaction_id}", response_model=MessageResponse)
def delete_transaction_endpoint(
    transaction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete one of the user's transactions."""
    deleted = delete_transaction(db, current_user.id, transaction_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found",
        )
    return MessageResponse(message="Transaction deleted successfully")

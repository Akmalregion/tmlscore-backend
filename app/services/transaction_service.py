"""Service functions for financial transactions.

Business rules enforced here:
- Amount must be positive (validated by the Pydantic schema as well).
- ``transaction_type`` must be ``income`` / ``expense``.
- ``source`` must be ``manual`` / ``csv``.
- A ``category_id`` must reference a category the user can see (system row or
  their own); a mismatched or foreign category is rejected.
- Every mutation is ownership-scoped, so users can never touch someone else's
  transactions.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.transaction import Transaction
from app.repositories.category_repository import CategoryRepository
from app.repositories.transaction_repository import TransactionRepository
from app.schemas.transaction import (
    TransactionCreate,
    TransactionUpdate,
    VALID_SOURCES,
    VALID_TRANSACTION_TYPES,
)
from app.services.dedup import compute_dedup_hash


class TransactionValidationError(ValueError):
    """Raised for invalid transaction payloads (mapped to a 400 response)."""


def list_transactions(
    db: Session,
    user_id: int,
    *,
    skip: int = 0,
    limit: int = 50,
    transaction_type: str | None = None,
    category_id: int | None = None,
    card_id: int | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    min_amount: float | None = None,
    max_amount: float | None = None,
    search: str | None = None,
    sort_by: str = "transaction_date",
    order: str = "desc",
) -> tuple[list[Transaction], int]:
    """Return (items, total) of the user's transactions with the filters."""
    repo = TransactionRepository(db)
    filters = {
        "transaction_type": transaction_type,
        "category_id": category_id,
        "card_id": card_id,
        "date_from": date_from,
        "date_to": date_to,
        "min_amount": min_amount,
        "max_amount": max_amount,
        "search": search,
    }
    items = repo.list_for_user(
        user_id,
        skip=skip,
        limit=limit,
        sort_by=sort_by,
        order=order,
        **filters,
    )
    total = repo.count_for_user(user_id, **filters)
    return items, total


def get_transaction(
    db: Session,
    user_id: int,
    transaction_id: int,
) -> Transaction | None:
    """Return one transaction only when it belongs to the user."""
    return TransactionRepository(db).get_for_user(user_id, transaction_id)


def create_transaction(
    db: Session,
    user_id: int,
    data: TransactionCreate,
) -> Transaction:
    """Create a new transaction owned by the user."""
    _validate_payload(
        transaction_type=data.transaction_type,
        source=data.source,
    )
    if data.category_id is not None:
        _validate_category_access(db, user_id, data.category_id)
    if data.card_id is not None:
        _validate_card_access(db, user_id, data.card_id)

    # The transaction date is resolved in Python (falling back to "now") so the
    # de-duplication hash is deterministic even when the client omits the date.
    transaction_date = data.transaction_date or datetime.now()
    transaction = Transaction(
        user_id=user_id,
        **data.model_dump(exclude={"transaction_date"}),
        transaction_date=transaction_date,
    )
    transaction.dedup_hash = compute_dedup_hash(
        user_id,
        transaction_date,
        transaction.amount,
        transaction.merchant_name,
    )
    return TransactionRepository(db).create(transaction)


def update_transaction(
    db: Session,
    user_id: int,
    transaction_id: int,
    data: TransactionUpdate,
) -> Transaction | None:
    """Partially update a transaction; returns None when not found."""
    repo = TransactionRepository(db)
    transaction = repo.get_for_user(user_id, transaction_id)
    if transaction is None:
        return None

    values = data.model_dump(exclude_unset=True)
    _validate_payload(
        transaction_type=values.get("transaction_type"),
    )
    if "category_id" in values and values["category_id"] is not None:
        _validate_category_access(db, user_id, values["category_id"])
    if values.get("card_id") is not None:
        _validate_card_access(db, user_id, values["card_id"])

    # Recompute the de-duplication hash whenever the fields it depends on change.
    if any(key in values for key in ("transaction_date", "amount", "merchant_name")):
        values["dedup_hash"] = compute_dedup_hash(
            user_id,
            values.get("transaction_date", transaction.transaction_date),
            values.get("amount", transaction.amount),
            values.get("merchant_name", transaction.merchant_name),
        )

    return repo.update(transaction, **values)


def delete_transaction(db: Session, user_id: int, transaction_id: int) -> bool:
    """Delete one transaction; returns False when not found."""
    repo = TransactionRepository(db)
    transaction = repo.get_for_user(user_id, transaction_id)
    if transaction is None:
        return False
    repo.delete(transaction)
    return True


def summarize_transactions(
    db: Session,
    user_id: int,
    *,
    category_id: int | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> dict:
    """Return income/expense/net totals for the user within the filters."""
    summary = TransactionRepository(db).summary_for_user(
        user_id,
        category_id=category_id,
        date_from=date_from,
        date_to=date_to,
    )
    income = summary["income"]
    expense = summary["expense"]
    return {
        "total_income": income,
        "total_expense": expense,
        "net": income - expense,
        "count": summary["count"],
    }


def _validate_payload(
    *,
    transaction_type: str | None = None,
    source: str | None = None,
) -> None:
    """Raise TransactionValidationError for unsupported enum values."""
    if transaction_type is not None and transaction_type not in VALID_TRANSACTION_TYPES:
        raise TransactionValidationError(
            "transaction_type must be one of: "
            + ", ".join(VALID_TRANSACTION_TYPES)
        )
    if source is not None and source not in VALID_SOURCES:
        raise TransactionValidationError(
            "source must be one of: " + ", ".join(VALID_SOURCES)
        )


def _validate_category_access(
    db: Session,
    user_id: int,
    category_id: int,
) -> None:
    """Ensure the category exists and is visible to the user (system or own)."""
    category = CategoryRepository(db).get_for_user(user_id, category_id)
    if category is None:
        raise TransactionValidationError(
            "Category not found or not accessible"
        )


def _validate_card_access(
    db: Session,
    user_id: int,
    card_id: int,
) -> None:
    """Ensure the card exists and belongs to the user."""
    from app.repositories.card_repository import CardRepository

    card = CardRepository(db).get_for_user(user_id, card_id)
    if card is None:
        raise TransactionValidationError("Card not found or not accessible")

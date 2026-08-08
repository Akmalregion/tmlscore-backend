"""Repository for financial transactions.

Every transaction belongs to exactly one user, so all reads/writes are scoped
by ``user_id``. The list query supports the Step 4 filter/search/sort contract:
type, category, date range, amount range, free-text search and sort column.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.transaction import Transaction
from app.repositories.base import BaseRepository

# Columns a client may sort by; anything else falls back to transaction_date.
SORTABLE_COLUMNS = frozenset(
    {"transaction_date", "amount", "created_at", "updated_at", "id"}
)


class TransactionRepository(BaseRepository[Transaction]):
    """Persistence operations for transactions, scoped per user."""

    def __init__(self, db: Session) -> None:
        super().__init__(db, Transaction)

    def list_for_user(
        self,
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
    ) -> list[Transaction]:
        """Return the user's transactions matching all supplied filters."""
        query = self._scoped_query(
            user_id,
            transaction_type=transaction_type,
            category_id=category_id,
            card_id=card_id,
            date_from=date_from,
            date_to=date_to,
            min_amount=min_amount,
            max_amount=max_amount,
            search=search,
        )
        column = getattr(
            Transaction,
            sort_by if sort_by in SORTABLE_COLUMNS else "transaction_date",
        )
        # Secondary sort by id keeps ordering deterministic for equal values
        # (e.g. several transactions on the same date): the newest-created
        # one always comes first, which is what "recent transactions" expects.
        if order == "asc":
            query = query.order_by(column.asc(), Transaction.id.asc())
        else:
            query = query.order_by(column.desc(), Transaction.id.desc())
        return query.offset(skip).limit(limit).all()

    def count_for_user(
        self,
        user_id: int,
        *,
        transaction_type: str | None = None,
        category_id: int | None = None,
        card_id: int | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        min_amount: float | None = None,
        max_amount: float | None = None,
        search: str | None = None,
    ) -> int:
        """Count the user's transactions matching all supplied filters."""
        query = self._scoped_query(
            user_id,
            transaction_type=transaction_type,
            category_id=category_id,
            card_id=card_id,
            date_from=date_from,
            date_to=date_to,
            min_amount=min_amount,
            max_amount=max_amount,
            search=search,
        )
        return query.count()

    def get_for_user(self, user_id: int, transaction_id: int) -> Transaction | None:
        """Return one transaction only when it belongs to the user."""
        return (
            self.db.query(Transaction)
            .filter(
                Transaction.id == transaction_id,
                Transaction.user_id == user_id,
            )
            .first()
        )

    def exists_dedup_hash(self, user_id: int, dedup_hash: str) -> bool:
        """Return True when the user already has a row with this dedup hash."""
        return (
            self.db.query(Transaction.id)
            .filter(
                Transaction.user_id == user_id,
                Transaction.dedup_hash == dedup_hash,
            )
            .first()
            is not None
        )

    def summary_for_user(
        self,
        user_id: int,
        *,
        category_id: int | None = None,
        card_id: int | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> dict:
        """Aggregate income/expense totals for the user within the filters.

        Returns ``{"income": Decimal, "expense": Decimal, "count": int}``.
        """
        query = self._scoped_query(
            user_id,
            category_id=category_id,
            card_id=card_id,
            date_from=date_from,
            date_to=date_to,
        )
        rows = (
            query.with_entities(
                Transaction.transaction_type,
                Transaction.amount,
            )
            .all()
        )

        income = Decimal("0")
        expense = Decimal("0")
        for transaction_type, amount in rows:
            amount = Decimal(str(amount or 0))
            if transaction_type == "income":
                income += amount
            else:
                expense += amount
        return {
            "income": income,
            "expense": expense,
            "count": len(rows),
        }

    def monthly_totals_for_user(
        self,
        user_id: int,
        *,
        card_id: int | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> list[tuple[str, str, Decimal, int]]:
        """Return ``(month, transaction_type, total, count)`` rows per month.

        ``month`` is formatted as ``YYYY-MM``. Only months containing at least
        one transaction are returned; the dashboard service fills the gaps.
        """
        month_label = func.to_char(
            func.date_trunc("month", Transaction.transaction_date), "YYYY-MM"
        ).label("month")
        query = self.db.query(
            month_label,
            Transaction.transaction_type,
            func.sum(Transaction.amount),
            func.count(Transaction.id),
        ).filter(Transaction.user_id == user_id)
        if card_id is not None:
            query = query.filter(Transaction.card_id == card_id)
        if date_from is not None:
            query = query.filter(Transaction.transaction_date >= date_from)
        if date_to is not None:
            query = query.filter(Transaction.transaction_date <= date_to)
        query = query.group_by(month_label, Transaction.transaction_type).order_by(
            month_label.asc()
        )
        return [
            (month, transaction_type, Decimal(str(amount or 0)), int(count))
            for month, transaction_type, amount, count in query.all()
        ]

    def category_totals_for_user(
        self,
        user_id: int,
        *,
        transaction_type: str,
        card_id: int | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> list[tuple[str, int | None, Decimal, int]]:
        """Return ``(category_name, category_id, total, count)`` grouped by category.

        The name resolves through the category table when a ``category_id`` is
        set, falls back to the legacy denormalized ``category`` label, and rows
        with neither are reported as ``Uncategorized``. Sorted by amount desc.
        """
        amount_sum = func.sum(Transaction.amount)
        category_name = func.coalesce(
            Category.name, Transaction.category, "Uncategorized"
        ).label("category_name")
        query = (
            self.db.query(
                category_name,
                Transaction.category_id,
                amount_sum,
                func.count(Transaction.id),
            )
            .outerjoin(Category, Category.id == Transaction.category_id)
            .filter(
                Transaction.user_id == user_id,
                Transaction.transaction_type == transaction_type,
            )
        )
        if card_id is not None:
            query = query.filter(Transaction.card_id == card_id)
        if date_from is not None:
            query = query.filter(Transaction.transaction_date >= date_from)
        if date_to is not None:
            query = query.filter(Transaction.transaction_date <= date_to)
        query = query.group_by(category_name, Transaction.category_id).order_by(
            amount_sum.desc()
        )
        return [
            (name, category_id, Decimal(str(amount or 0)), int(count))
            for name, category_id, amount, count in query.all()
        ]

    def recurring_merchants_for_user(
        self,
        user_id: int,
        *,
        card_id: int | None = None,
        date_from: datetime | None = None,
        min_occurrences: int = 2,
    ) -> list[tuple[str, int]]:
        """Return ``(merchant_name, count)`` for repeated expense merchants.

        A merchant appearing at least ``min_occurrences`` times in the window
        is treated as a likely subscription / recurring payment (Netflix,
        Spotify, monthly gym fee, ...).
        """
        query = (
            self.db.query(
                Transaction.merchant_name,
                func.count(Transaction.id),
            )
            .filter(
                Transaction.user_id == user_id,
                Transaction.merchant_name.isnot(None),
                Transaction.transaction_type == "expense",
            )
        )
        if card_id is not None:
            query = query.filter(Transaction.card_id == card_id)
        if date_from is not None:
            query = query.filter(Transaction.transaction_date >= date_from)
        query = (
            query.group_by(Transaction.merchant_name)
            .having(func.count(Transaction.id) >= min_occurrences)
            .order_by(func.count(Transaction.id).desc())
        )
        return [(name, int(count)) for name, count in query.all()]

    def _scoped_query(
        self,
        user_id: int,
        *,
        transaction_type: str | None = None,
        category_id: int | None = None,
        card_id: int | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        min_amount: float | None = None,
        max_amount: float | None = None,
        search: str | None = None,
    ):
        query = self.db.query(Transaction).filter(Transaction.user_id == user_id)

        if transaction_type:
            query = query.filter(Transaction.transaction_type == transaction_type)
        if category_id is not None:
            query = query.filter(Transaction.category_id == category_id)
        if card_id is not None:
            query = query.filter(Transaction.card_id == card_id)
        if date_from is not None:
            query = query.filter(Transaction.transaction_date >= date_from)
        if date_to is not None:
            query = query.filter(Transaction.transaction_date <= date_to)
        if min_amount is not None:
            query = query.filter(Transaction.amount >= min_amount)
        if max_amount is not None:
            query = query.filter(Transaction.amount <= max_amount)
        if search:
            pattern = f"%{search}%"
            query = query.filter(
                or_(
                    Transaction.merchant_name.ilike(pattern),
                    Transaction.description.ilike(pattern),
                    Transaction.category.ilike(pattern),
                )
            )
        return query

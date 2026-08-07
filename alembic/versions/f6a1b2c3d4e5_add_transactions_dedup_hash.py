"""add transactions.dedup_hash

Revision ID: f6a1b2c3d4e5
Revises: e5f6a1b2c3d4
Create Date: 2026-08-06 14:00:00.000000

Adds a de-duplication hash to transactions so CSV imports can skip records
that already exist (entered manually or imported before). The column is
backfilled for existing rows using the same canonical hash as the application
(``app/services/dedup.py``), then a partial unique index on ``(user_id,
dedup_hash)`` guarantees uniqueness at the database level.

The migration is introspection-guarded and additive: safe on populated DBs.
"""

import hashlib
from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

# revision identifiers, used by Alembic.
revision: str = "f6a1b2c3d4e5"
down_revision: Union[str, Sequence[str], None] = "e5f6a1b2c3d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _column_exists(conn, table: str, column: str) -> bool:
    """Return True if the given column exists in the table."""
    return column in {c["name"] for c in inspect(conn).get_columns(table)}


def _index_exists(conn, table: str, index: str) -> bool:
    """Return True if the given index exists on the table."""
    return index in {i["name"] for i in inspect(conn).get_indexes(table)}


def _dedup_hash(user_id, transaction_date, amount, merchant_name):
    """Mirror of app/services/dedup.py compute_dedup_hash (kept self-contained)."""
    if transaction_date is None:
        return None
    truncated = transaction_date.replace(second=0, microsecond=0)
    merchant = (merchant_name or "").strip().lower()
    canonical = "|".join(
        [
            str(user_id),
            truncated.strftime("%Y-%m-%dT%H:%M:%S"),
            f"{amount:.2f}",
            merchant,
        ]
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def upgrade() -> None:
    """Add dedup_hash, backfill existing rows, then create the partial index."""
    conn = op.get_bind()

    if not _column_exists(conn, "transactions", "dedup_hash"):
        op.add_column(
            "transactions",
            sa.Column("dedup_hash", sa.String(64), nullable=True),
        )

    if not _index_exists(conn, "transactions", "uq_transactions_user_dedup"):
        # Backfill hashes for rows created before this migration.
        rows = conn.execute(
            sa.text(
                "SELECT id, user_id, transaction_date, amount, merchant_name "
                "FROM transactions WHERE dedup_hash IS NULL"
            )
        ).mappings()
        for row in rows:
            value = _dedup_hash(
                row["user_id"],
                row["transaction_date"],
                row["amount"],
                row["merchant_name"],
            )
            if value is not None:
                conn.execute(
                    sa.text("UPDATE transactions SET dedup_hash = :h WHERE id = :id"),
                    {"h": value, "id": row["id"]},
                )

        op.execute(
            "CREATE UNIQUE INDEX uq_transactions_user_dedup "
            "ON transactions (user_id, dedup_hash) "
            "WHERE dedup_hash IS NOT NULL"
        )


def downgrade() -> None:
    """Remove the index and the column (best-effort reversal)."""
    op.drop_index("uq_transactions_user_dedup", table_name="transactions", if_exists=True)
    conn = op.get_bind()
    if _column_exists(conn, "transactions", "dedup_hash"):
        op.drop_column("transactions", "dedup_hash")

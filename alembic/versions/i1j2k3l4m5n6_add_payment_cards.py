"""add payment_cards table and transactions.card_id link

Revision ID: i1j2k3l4m5n6
Revises: h8i9j0k1l2m3
Create Date: 2026-08-07 12:00:00.000000

Adds the Mening Kartalarim (My Cards) table and an optional ``card_id``
link on ``transactions``. Cards never store the full PAN — only ``last4``
and an optional masked number. Additive and idempotent: tables, columns and
indexes are created only when missing, so the migration is safe on a
populated database.
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

# revision identifiers, used by Alembic.
revision: str = "i1j2k3l4m5n6"
down_revision: Union[str, Sequence[str], None] = "h8i9j0k1l2m3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_exists(conn, table: str) -> bool:
    """Return True if the given table exists in the database."""
    return inspect(conn).has_table(table)


def _index_exists(conn, table: str, index: str) -> bool:
    """Return True if the given index exists on the table."""
    return index in {i["name"] for i in inspect(conn).get_indexes(table)}


def _column_exists(conn, table: str, column: str) -> bool:
    """Return True if the given column exists on the table."""
    return column in {c["name"] for c in inspect(conn).get_columns(table)}


def upgrade() -> None:
    """Create the payment_cards table and the transactions.card_id link."""
    conn = op.get_bind()

    if not _table_exists(conn, "payment_cards"):
        op.create_table(
            "payment_cards",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("name", sa.String(100), server_default="My Card", nullable=False),
            sa.Column("card_type", sa.String(20), server_default="debit", nullable=False),
            sa.Column("network", sa.String(20), nullable=True),
            sa.Column("bank_name", sa.String(120), nullable=True),
            sa.Column("card_holder", sa.String(150), nullable=True),
            sa.Column("last4", sa.String(4), nullable=False),
            sa.Column("masked_number", sa.String(30), nullable=True),
            sa.Column("currency", sa.String(10), server_default="UZS", nullable=False),
            sa.Column("color", sa.String(30), server_default="indigo", nullable=False),
            sa.Column("is_default", sa.Boolean(), server_default="false", nullable=False),
            sa.Column("status", sa.String(20), server_default="active", nullable=False),
            sa.Column("daily_spending_limit", sa.Numeric(14, 2), nullable=True),
            sa.Column("monthly_spending_limit", sa.Numeric(14, 2), nullable=True),
            sa.Column("online_payments", sa.Boolean(), server_default="true", nullable=False),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
        )
    for index, table in (
        ("ix_payment_cards_id", "payment_cards"),
        ("ix_payment_cards_user_id", "payment_cards"),
        ("ix_payment_cards_user_default", "payment_cards"),
    ):
        if not _index_exists(conn, table, index):
            columns = index.rsplit("_", 1)[-1]
            if index == "ix_payment_cards_user_default":
                op.create_index(index, table, ["user_id", "is_default"])
            else:
                op.create_index(index, table, [columns])

    # Link existing transactions to a card: SET NULL keeps history when the
    # card is later deleted.
    if not _column_exists(conn, "transactions", "card_id"):
        op.add_column(
            "transactions",
            sa.Column(
                "card_id",
                sa.Integer(),
                sa.ForeignKey("payment_cards.id", ondelete="SET NULL"),
                nullable=True,
            ),
        )
    if not _index_exists(conn, "transactions", "ix_transactions_card_id"):
        op.create_index("ix_transactions_card_id", "transactions", ["card_id"])


def downgrade() -> None:
    """Reverse the change (best-effort)."""
    op.drop_index("ix_transactions_card_id", table_name="transactions", if_exists=True)
    op.drop_column("transactions", "card_id")
    for index, table in (
        ("ix_payment_cards_user_default", "payment_cards"),
        ("ix_payment_cards_user_id", "payment_cards"),
        ("ix_payment_cards_id", "payment_cards"),
    ):
        op.drop_index(index, table_name=table, if_exists=True)
    op.drop_table("payment_cards")

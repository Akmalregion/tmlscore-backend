"""add debts and savings_goals tables

Revision ID: h8i9j0k1l2m3
Revises: g7h8i9j0k1l2
Create Date: 2026-08-06 17:30:00.000000

Adds the Qarzlar (Debts) and Jamg'arma Maqsadlari (Savings Goals) tables.
Additive and idempotent — tables and indexes are created only when missing,
so the migration is safe on a populated database.
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

# revision identifiers, used by Alembic.
revision: str = "h8i9j0k1l2m3"
down_revision: Union[str, Sequence[str], None] = "g7h8i9j0k1l2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_exists(conn, table: str) -> bool:
    """Return True if the given table exists in the database."""
    return inspect(conn).has_table(table)


def _index_exists(conn, table: str, index: str) -> bool:
    """Return True if the given index exists on the table."""
    return index in {i["name"] for i in inspect(conn).get_indexes(table)}


def upgrade() -> None:
    """Create the debts and savings_goals tables."""
    conn = op.get_bind()

    if not _table_exists(conn, "debts"):
        op.create_table(
            "debts",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("direction", sa.String(10), nullable=False),
            sa.Column("counterparty", sa.String(255), nullable=False),
            sa.Column("amount", sa.Numeric(12, 2), nullable=False),
            sa.Column("remaining", sa.Numeric(12, 2), nullable=False),
            sa.Column("due_date", sa.Date(), nullable=True),
            sa.Column("status", sa.String(20), server_default="active", nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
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
    if not _index_exists(conn, "debts", "ix_debts_id"):
        op.create_index("ix_debts_id", "debts", ["id"])
    if not _index_exists(conn, "debts", "ix_debts_user_id"):
        op.create_index("ix_debts_user_id", "debts", ["user_id"])
    if not _index_exists(conn, "debts", "ix_debts_due_date"):
        op.create_index("ix_debts_due_date", "debts", ["due_date"])
    if not _index_exists(conn, "debts", "ix_debts_user_status"):
        op.create_index("ix_debts_user_status", "debts", ["user_id", "status"])

    if not _table_exists(conn, "savings_goals"):
        op.create_table(
            "savings_goals",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("target_amount", sa.Numeric(12, 2), nullable=False),
            sa.Column(
                "current_amount",
                sa.Numeric(12, 2),
                server_default="0",
                nullable=False,
            ),
            sa.Column("monthly_target", sa.Numeric(12, 2), nullable=True),
            sa.Column("deadline", sa.Date(), nullable=True),
            sa.Column(
                "status", sa.String(20), server_default="active", nullable=False
            ),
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
    if not _index_exists(conn, "savings_goals", "ix_savings_goals_id"):
        op.create_index("ix_savings_goals_id", "savings_goals", ["id"])
    if not _index_exists(conn, "savings_goals", "ix_savings_goals_user_id"):
        op.create_index("ix_savings_goals_user_id", "savings_goals", ["user_id"])
    if not _index_exists(conn, "savings_goals", "ix_savings_goals_user_status"):
        op.create_index(
            "ix_savings_goals_user_status", "savings_goals", ["user_id", "status"]
        )


def downgrade() -> None:
    """Drop the new tables and their indexes (best-effort reversal)."""
    for index, table in (
        ("ix_savings_goals_user_status", "savings_goals"),
        ("ix_savings_goals_user_id", "savings_goals"),
        ("ix_savings_goals_id", "savings_goals"),
        ("ix_debts_user_status", "debts"),
        ("ix_debts_due_date", "debts"),
        ("ix_debts_user_id", "debts"),
        ("ix_debts_id", "debts"),
    ):
        op.drop_index(index, table_name=table, if_exists=True)
    op.drop_table("savings_goals")
    op.drop_table("debts")

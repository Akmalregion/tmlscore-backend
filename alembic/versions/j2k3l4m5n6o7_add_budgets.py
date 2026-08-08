"""add budgets table (category spending limits + alerts)

Revision ID: j2k3l4m5n6o7
Revises: i1j2k3l4m5n6
Create Date: 2026-08-07 16:00:00.000000

Adds the "Byudjet" (budget) table: monthly spending limits that are either
overall (``category_id`` NULL) or scoped to one expense category. Spent amounts
are computed live from ``transactions`` — the table stores only the plan.
Additive and idempotent, matching the style of the other migrations: the table
and indexes are created only when missing, so the migration is safe on a
populated database.
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

# revision identifiers, used by Alembic.
revision: str = "j2k3l4m5n6o7"
down_revision: Union[str, Sequence[str], None] = "i1j2k3l4m5n6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_exists(conn, table: str) -> bool:
    """Return True if the given table exists in the database."""
    return inspect(conn).has_table(table)


def _index_exists(conn, table: str, index: str) -> bool:
    """Return True if the given index exists on the table."""
    return index in {i["name"] for i in inspect(conn).get_indexes(table)}


def upgrade() -> None:
    """Create the budgets table."""
    conn = op.get_bind()

    if not _table_exists(conn, "budgets"):
        op.create_table(
            "budgets",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "category_id",
                sa.Integer(),
                sa.ForeignKey("categories.id", ondelete="CASCADE"),
                nullable=True,
            ),
            sa.Column("name", sa.String(120), nullable=True),
            sa.Column("monthly_limit", sa.Numeric(14, 2), nullable=False),
            sa.Column("alert_threshold_pct", sa.Integer(), server_default="80",
                      nullable=False),
            sa.Column("is_active", sa.Boolean(), server_default="true",
                      nullable=False),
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
        ("ix_budgets_id", "budgets"),
        ("ix_budgets_user_id", "budgets"),
        ("ix_budgets_category_id", "budgets"),
        ("ix_budgets_user_category", "budgets"),
    ):
        if not _index_exists(conn, table, index):
            columns = index.rsplit("_", 1)[-1]
            if index == "ix_budgets_user_category":
                op.create_index(index, table, ["user_id", "category_id"])
            else:
                op.create_index(index, table, [columns])


def downgrade() -> None:
    """Reverse the change (best-effort)."""
    for index in (
        "ix_budgets_user_category",
        "ix_budgets_category_id",
        "ix_budgets_user_id",
        "ix_budgets_id",
    ):
        op.drop_index(index, table_name="budgets", if_exists=True)
    op.drop_table("budgets")

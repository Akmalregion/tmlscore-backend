"""add disputes table (data-dispute foundation)

Revision ID: k3l4m5n6o7p8
Revises: j2k3l4m5n6o7
Create Date: 2026-08-08 08:30:00.000000

Adds the ``disputes`` table: user-submitted requests that some of their own
financial data is incorrect (a transaction, a debt, profile/financial
information, a score factor, or an unauthorized activity). The module is a
foundation — no full compliance workflow — with the status lifecycle
``OPEN -> UNDER_REVIEW -> RESOLVED | REJECTED``. Additive and idempotent,
matching the style of the other migrations: the table and indexes are created
only when missing, so it is safe on a populated database.
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

# revision identifiers, used by Alembic.
revision: str = "k3l4m5n6o7p8"
down_revision: Union[str, Sequence[str], None] = "j2k3l4m5n6o7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_exists(conn, table: str) -> bool:
    """Return True if the given table exists in the database."""
    return inspect(conn).has_table(table)


def _index_exists(conn, table: str, index: str) -> bool:
    """Return True if the given index exists on the table."""
    return index in {i["name"] for i in inspect(conn).get_indexes(table)}


def upgrade() -> None:
    """Create the disputes table."""
    conn = op.get_bind()

    if not _table_exists(conn, "disputes"):
        op.create_table(
            "disputes",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("type", sa.String(40), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column(
                "status", sa.String(20), server_default="OPEN", nullable=False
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
    for index, table, columns in (
        ("ix_disputes_id", "disputes", ["id"]),
        ("ix_disputes_user_id", "disputes", ["user_id"]),
        ("ix_disputes_user_created", "disputes", ["user_id", "created_at"]),
        ("ix_disputes_user_status", "disputes", ["user_id", "status"]),
    ):
        if not _index_exists(conn, table, index):
            op.create_index(index, table, columns)


def downgrade() -> None:
    """Reverse the change (best-effort)."""
    for index in (
        "ix_disputes_user_status",
        "ix_disputes_user_created",
        "ix_disputes_user_id",
        "ix_disputes_id",
    ):
        op.drop_index(index, table_name="disputes", if_exists=True)
    op.drop_table("disputes")

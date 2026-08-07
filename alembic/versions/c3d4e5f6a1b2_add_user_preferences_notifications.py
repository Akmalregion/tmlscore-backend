"""add user_preferences and notifications tables

Revision ID: c3d4e5f6a1b2
Revises: b2c3d4e5f6a1
Create Date: 2026-08-06 10:00:00.000000

Additive and idempotent: both tables are created only when missing and every
index is guarded by an introspection check, so the migration is safe to run on
a populated database.
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

# revision identifiers, used by Alembic.
revision: str = "c3d4e5f6a1b2"
down_revision: Union[str, Sequence[str], None] = "b2c3d4e5f6a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_exists(conn, table: str) -> bool:
    """Return True if the given table exists in the database."""
    return inspect(conn).has_table(table)


def _index_exists(conn, table: str, index: str) -> bool:
    """Return True if the given index exists on the table."""
    return index in {i["name"] for i in inspect(conn).get_indexes(table)}


def upgrade() -> None:
    """Create the user_preferences and notifications tables."""
    conn = op.get_bind()

    # ------------------------------------------------------------------
    # user_preferences - one-to-one settings row per user
    # ------------------------------------------------------------------
    if not _table_exists(conn, "user_preferences"):
        op.create_table(
            "user_preferences",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("currency", sa.String(10), server_default="UZS", nullable=False),
            sa.Column("language", sa.String(10), server_default="uz", nullable=False),
            sa.Column("theme", sa.String(20), server_default="system", nullable=False),
            sa.Column(
                "email_notifications",
                sa.Boolean(),
                server_default=sa.true(),
                nullable=False,
            ),
            sa.Column(
                "sms_notifications",
                sa.Boolean(),
                server_default=sa.false(),
                nullable=False,
            ),
            sa.Column(
                "score_change_alerts",
                sa.Boolean(),
                server_default=sa.true(),
                nullable=False,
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
    if not _index_exists(conn, "user_preferences", "ix_user_preferences_id"):
        op.create_index("ix_user_preferences_id", "user_preferences", ["id"])
    if not _index_exists(conn, "user_preferences", "ix_user_preferences_user_id"):
        op.create_index(
            "ix_user_preferences_user_id",
            "user_preferences",
            ["user_id"],
            unique=True,
        )

    # ------------------------------------------------------------------
    # notifications - in-app alerts per user
    # ------------------------------------------------------------------
    if not _table_exists(conn, "notifications"):
        op.create_table(
            "notifications",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("type", sa.String(50), server_default="info", nullable=False),
            sa.Column("title", sa.String(255), nullable=False),
            sa.Column("body", sa.Text(), nullable=True),
            sa.Column("is_read", sa.Boolean(), server_default=sa.false(), nullable=False),
            sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
        )
    if not _index_exists(conn, "notifications", "ix_notifications_id"):
        op.create_index("ix_notifications_id", "notifications", ["id"])
    if not _index_exists(conn, "notifications", "ix_notifications_user_id"):
        op.create_index("ix_notifications_user_id", "notifications", ["user_id"])


def downgrade() -> None:
    """Drop both tables and their indexes."""
    op.drop_index("ix_notifications_user_id", table_name="notifications", if_exists=True)
    op.drop_index("ix_notifications_id", table_name="notifications", if_exists=True)
    op.drop_table("notifications")
    op.drop_index(
        "ix_user_preferences_user_id", table_name="user_preferences", if_exists=True
    )
    op.drop_index(
        "ix_user_preferences_id", table_name="user_preferences", if_exists=True
    )
    op.drop_table("user_preferences")

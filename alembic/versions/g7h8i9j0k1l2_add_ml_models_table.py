"""add ml_models table

Revision ID: g7h8i9j0k1l2
Revises: f6a1b2c3d4e5
Create Date: 2026-08-06 16:00:00.000000

Adds the ML model registry used by the Step 9 pipeline: one row per trained
and registered model version (metadata + on-disk artifact path). Additive and
idempotent — the table and its indexes are created only when missing, so the
migration is safe on a populated database.
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

# revision identifiers, used by Alembic.
revision: str = "g7h8i9j0k1l2"
down_revision: Union[str, Sequence[str], None] = "f6a1b2c3d4e5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _table_exists(conn, table: str) -> bool:
    """Return True if the given table exists in the database."""
    return inspect(conn).has_table(table)


def _index_exists(conn, table: str, index: str) -> bool:
    """Return True if the given index exists on the table."""
    return index in {i["name"] for i in inspect(conn).get_indexes(table)}


def upgrade() -> None:
    """Create the ml_models registry table."""
    conn = op.get_bind()

    if not _table_exists(conn, "ml_models"):
        op.create_table(
            "ml_models",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("version", sa.String(50), nullable=False),
            sa.Column("model_type", sa.String(50), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("artifact_path", sa.String(500), nullable=False),
            sa.Column("features", sa.JSON(), nullable=True),
            sa.Column("metrics", sa.JSON(), nullable=True),
            sa.Column(
                "training_rows", sa.Integer(), server_default="0", nullable=False
            ),
            sa.Column(
                "trained_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
        )
    if not _index_exists(conn, "ml_models", "ix_ml_models_id"):
        op.create_index("ix_ml_models_id", "ml_models", ["id"])
    if not _index_exists(conn, "ml_models", "ix_ml_models_version"):
        op.create_index("ix_ml_models_version", "ml_models", ["version"], unique=True)


def downgrade() -> None:
    """Drop the registry table and its indexes (best-effort reversal)."""
    op.drop_index("ix_ml_models_version", table_name="ml_models", if_exists=True)
    op.drop_index("ix_ml_models_id", table_name="ml_models", if_exists=True)
    op.drop_table("ml_models")

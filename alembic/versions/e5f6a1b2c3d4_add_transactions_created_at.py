"""add transactions.created_at

Revision ID: e5f6a1b2c3d4
Revises: d4e5f6a1b2c3
Create Date: 2026-08-06 13:00:00.000000

The Transaction model declares created_at, but the column was never added by a
migration, so every INSERT on transactions fails with "column transactions.
created_at does not exist". This additive migration closes the drift. It is
introspection-guarded so it is safe to run on a populated database.
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

# revision identifiers, used by Alembic.
revision: str = "e5f6a1b2c3d4"
down_revision: Union[str, Sequence[str], None] = "d4e5f6a1b2c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add the missing created_at column to transactions (additive)."""
    conn = op.get_bind()
    columns = {c["name"] for c in inspect(conn).get_columns("transactions")}
    if "created_at" not in columns:
        op.add_column(
            "transactions",
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
        )


def downgrade() -> None:
    """Remove the column (best-effort reversal)."""
    conn = op.get_bind()
    columns = {c["name"] for c in inspect(conn).get_columns("transactions")}
    if "created_at" in columns:
        op.drop_column("transactions", "created_at")

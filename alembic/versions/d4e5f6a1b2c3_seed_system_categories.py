"""seed system transaction categories

Revision ID: d4e5f6a1b2c3
Revises: c3d4e5f6a1b2
Create Date: 2026-08-06 12:00:00.000000

Seeds the platform's default (system) transaction categories shared by every
user. The insert is idempotent: it only adds rows whose (name, category_type)
pair does not already exist as a system category, so re-running the migration
on a populated database is safe.
"""

from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d4e5f6a1b2c3"
down_revision: Union[str, Sequence[str], None] = "c3d4e5f6a1b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Default taxonomy: incomes and expenses users can start tracking with.
SYSTEM_CATEGORIES = [
    ("Salary", "income"),
    ("Business", "income"),
    ("Investment", "income"),
    ("Bonus", "income"),
    ("Other Income", "income"),
    ("Food", "expense"),
    ("Transport", "expense"),
    ("Housing", "expense"),
    ("Utilities", "expense"),
    ("Health", "expense"),
    ("Shopping", "expense"),
    ("Education", "expense"),
    ("Entertainment", "expense"),
    ("Travel", "expense"),
    ("Other Expense", "expense"),
]


def upgrade() -> None:
    """Insert the default system categories (idempotent)."""
    categories = sa.table(
        "categories",
        sa.column("id", sa.Integer),
        sa.column("name", sa.String),
        sa.column("category_type", sa.String),
        sa.column("is_system", sa.Boolean),
        sa.column("user_id", sa.Integer),
        sa.column("created_at", sa.DateTime),
    )
    conn = op.get_bind()

    existing = {
        (row.name, row.category_type)
        for row in conn.execute(
            sa.select(categories.c.name, categories.c.category_type).where(
                categories.c.is_system.is_(True)
            )
        )
    }

    for name, category_type in SYSTEM_CATEGORIES:
        if (name, category_type) in existing:
            continue
        conn.execute(
            categories.insert().values(
                name=name,
                category_type=category_type,
                is_system=True,
                user_id=None,
                created_at=sa.func.now(),
            )
        )


def downgrade() -> None:
    """Remove the seeded system categories (best-effort, rows only)."""
    conn = op.get_bind()
    conn.execute(
        sa.text("DELETE FROM categories WHERE is_system = TRUE")
    )

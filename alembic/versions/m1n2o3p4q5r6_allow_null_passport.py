"""allow null passport for public launch

Revision ID: m1n2o3p4q5r6
Revises: a7b8c9d0e1f2
Create Date: 2026-08-10 12:00:00.000000

Phase 7 (public-launch readiness): ``users.passport_number`` becomes nullable
so deployments with ``COLLECT_PASSPORT=false`` can register users without
asking for this PII field. Existing rows are untouched; PostgreSQL/SQLite
unique indexes allow multiple NULLs, so the unique constraint stays safe for
passport-less accounts.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'm1n2o3p4q5r6'
down_revision: Union[str, Sequence[str], None] = 'a7b8c9d0e1f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Allow passport-less users (public launch PII policy)."""
    op.alter_column(
        'users',
        'passport_number',
        existing_type=sa.String(length=20),
        existing_nullable=False,
        nullable=True,
    )


def downgrade() -> None:
    """Reinstate NOT NULL (only safe when no NULL rows exist)."""
    op.alter_column(
        'users',
        'passport_number',
        existing_type=sa.String(length=20),
        existing_nullable=True,
        nullable=False,
    )

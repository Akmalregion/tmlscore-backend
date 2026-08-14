"""widen passport_number for Fernet ciphertext

Revision ID: n2o3p4q5r6s7
Revises: m1n2o3p4q5r6
Create Date: 2026-08-13 20:00:00.000000

Passport encryption at rest stores ``enc:v1:<fernet-token>`` in
``users.passport_number``. Fernet tokens exceed the old String(20) width, so
this additive migration widens the column to 512. Existing plaintext rows are
untouched; run ``scripts/encrypt_passports.py --apply`` to rewrite them once
``PII_ENCRYPTION_KEY`` is configured.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'n2o3p4q5r6s7'
down_revision: Union[str, Sequence[str], None] = 'm1n2o3p4q5r6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Widen passport_number so encrypted values fit."""
    op.alter_column(
        'users',
        'passport_number',
        existing_type=sa.String(length=20),
        type_=sa.String(length=512),
        existing_nullable=True,
    )


def downgrade() -> None:
    """Shrink back to 20 (only safe when no ciphertext rows exist)."""
    op.alter_column(
        'users',
        'passport_number',
        existing_type=sa.String(length=512),
        type_=sa.String(length=20),
        existing_nullable=True,
    )

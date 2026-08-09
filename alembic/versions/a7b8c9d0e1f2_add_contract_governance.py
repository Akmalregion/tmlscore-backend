"""add contract governance fields

Revision ID: a7b8c9d0e1f2
Revises: 624cf1a68831
Create Date: 2026-08-09 12:00:00.000000

Phase 5 (Governance workflow): extend ``financing_contracts`` with the fields
needed by the internal status machine and audit trail.

- ``updated_at`` — timestamp of the last status transition;
- ``reviewer_id`` — the admin who last transitioned the contract
  (SET NULL if the reviewer account is deleted);
- ``review_note`` — optional internal review note (mandatory for "rejected").

No new table is needed: the existing ``audit_logs`` table already supports
entity_type='financing_contract' + entity_id for the immutable trail.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'a7b8c9d0e1f2'
down_revision: Union[str, Sequence[str], None] = '624cf1a68831'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add the Phase 5 governance columns to financing_contracts."""
    op.add_column(
        'financing_contracts',
        sa.Column('updated_at', sa.DateTime(timezone=True),
                  server_default=sa.text('now()'), nullable=True),
    )
    op.add_column(
        'financing_contracts',
        sa.Column('reviewer_id', sa.Integer(), nullable=True),
    )
    op.create_index(
        op.f('ix_financing_contracts_reviewer_id'),
        'financing_contracts',
        ['reviewer_id'],
        unique=False,
    )
    op.create_foreign_key(
        'fk_financing_contracts_reviewer_id_users',
        'financing_contracts',
        'users',
        ['reviewer_id'],
        ['id'],
        ondelete='SET NULL',
    )
    op.add_column(
        'financing_contracts',
        sa.Column('review_note', sa.Text(), nullable=True),
    )
    op.create_index(
        op.f('ix_financing_contracts_status'),
        'financing_contracts',
        ['status'],
        unique=False,
    )


def downgrade() -> None:
    """Reverse the Phase 5 governance columns."""
    op.drop_index(op.f('ix_financing_contracts_status'),
                  table_name='financing_contracts')
    op.drop_constraint(
        'fk_financing_contracts_reviewer_id_users',
        'financing_contracts',
        type_='foreignkey',
    )
    op.drop_index(op.f('ix_financing_contracts_reviewer_id'),
                  table_name='financing_contracts')
    op.drop_column('financing_contracts', 'review_note')
    op.drop_column('financing_contracts', 'reviewer_id')
    op.drop_column('financing_contracts', 'updated_at')

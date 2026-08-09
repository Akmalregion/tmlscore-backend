"""add zakat payments and financing contracts

Revision ID: 624cf1a68831
Revises: k3l4m5n6o7p8
Create Date: 2026-08-09 05:50:33.687091

Phase 4 (Islamic Finance Foundation): two new ownership-scoped tables.
- ``financing_contracts`` — planning-only halal financing contracts
  (Murabaha cost-plus / Ijara lease-to-own); no real money is moved.
- ``zakat_payments`` — recorded zakat payments for a period year so the
  dashboard can show due / paid / remaining.

Both tables cascade-delete with their user, mirroring every other user-owned
table in the schema.

NOTE: the original autogenerate also detected pre-existing drift (budgets
indexes, refresh_tokens unique constraint, ...). That drift is unrelated to
Phase 4 and intentionally left untouched here — it belongs in a separate,
deliberate migration if it is ever needed.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '624cf1a68831'
down_revision: Union[str, Sequence[str], None] = 'k3l4m5n6o7p8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add the halal financing and zakat-payment tables."""
    op.create_table('financing_contracts',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('product_type', sa.String(length=20), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('asset_name', sa.String(length=200), nullable=False),
    sa.Column('asset_value', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('markup_pct', sa.Numeric(precision=5, scale=2), nullable=True),
    sa.Column('markup_amount', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('total_amount', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('installments', sa.Integer(), nullable=True),
    sa.Column('installment_amount', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('rental_monthly', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('lease_term_months', sa.Integer(), nullable=True),
    sa.Column('advance_payment', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('remaining_balance', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('start_date', sa.Date(), nullable=True),
    sa.Column('created_at', sa.TIMESTAMP(), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_financing_contracts_id'), 'financing_contracts', ['id'], unique=False)
    op.create_index(op.f('ix_financing_contracts_user_id'), 'financing_contracts', ['user_id'], unique=False)
    op.create_table('zakat_payments',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.Column('period_year', sa.Integer(), nullable=False),
    sa.Column('paid_at', sa.TIMESTAMP(), server_default=sa.text('now()'), nullable=False),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_zakat_payments_id'), 'zakat_payments', ['id'], unique=False)
    op.create_index(op.f('ix_zakat_payments_period_year'), 'zakat_payments', ['period_year'], unique=False)
    op.create_index(op.f('ix_zakat_payments_user_id'), 'zakat_payments', ['user_id'], unique=False)


def downgrade() -> None:
    """Drop the halal financing and zakat-payment tables."""
    op.drop_index(op.f('ix_zakat_payments_user_id'), table_name='zakat_payments')
    op.drop_index(op.f('ix_zakat_payments_period_year'), table_name='zakat_payments')
    op.drop_index(op.f('ix_zakat_payments_id'), table_name='zakat_payments')
    op.drop_table('zakat_payments')
    op.drop_index(op.f('ix_financing_contracts_user_id'), table_name='financing_contracts')
    op.drop_index(op.f('ix_financing_contracts_id'), table_name='financing_contracts')
    op.drop_table('financing_contracts')

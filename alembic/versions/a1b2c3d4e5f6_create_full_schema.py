"""create full schema (users, loans, transactions, credit_scores, ai_predictions)

Revision ID: a1b2c3d4e5f6
Revises: 0a8a17d0c50e
Create Date: 2026-08-05 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = '0a8a17d0c50e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create all business tables.

    Uses ``IF NOT EXISTS`` so it works both on the existing local database
    (tables already created via ``Base.metadata.create_all``) and on a fresh
    database (empty initial migration ``0a8a17d0c50e`` does nothing).
    """
    op.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            first_name VARCHAR(100) NOT NULL,
            last_name VARCHAR(100) NOT NULL,
            email VARCHAR(255) NOT NULL UNIQUE,
            phone VARCHAR(30) NOT NULL,
            birth_date DATE NOT NULL,
            passport_number VARCHAR(20) NOT NULL UNIQUE,
            monthly_income BIGINT NOT NULL,
            employment_status VARCHAR(50) NOT NULL,
            hashed_password VARCHAR(255)
        )
    """)

    op.execute("""
        CREATE TABLE IF NOT EXISTS credit_scores (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            score INTEGER NOT NULL,
            risk_level VARCHAR(20),
            calculated_at TIMESTAMP DEFAULT now()
        )
    """)

    op.execute("""
        CREATE TABLE IF NOT EXISTS loans (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            loan_amount NUMERIC(12, 2) NOT NULL,
            interest_rate NUMERIC(5, 2) NOT NULL,
            loan_term_months INTEGER NOT NULL,
            monthly_payment NUMERIC(12, 2),
            remaining_balance NUMERIC(12, 2),
            status VARCHAR(20) DEFAULT 'active',
            issued_at TIMESTAMP DEFAULT now(),
            due_date DATE
        )
    """)

    op.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            transaction_date TIMESTAMP DEFAULT now(),
            amount NUMERIC(12, 2) NOT NULL,
            transaction_type VARCHAR(20) NOT NULL,
            merchant_name VARCHAR(255),
            category VARCHAR(100)
        )
    """)

    op.execute("""
        CREATE TABLE IF NOT EXISTS ai_predictions (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            prediction VARCHAR(50),
            confidence NUMERIC(5, 2),
            model_version VARCHAR(50),
            created_at TIMESTAMP DEFAULT now()
        )
    """)

    # Add the hashed_password column to a pre-existing users table
    # (already populated database created without migrations).
    op.execute(
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS hashed_password VARCHAR(255)"
    )

    # Indexes to match the SQLAlchemy model definitions
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_users_email ON users (email)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_users_passport_number ON users (passport_number)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_users_id ON users (id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_credit_scores_id ON credit_scores (id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_loans_id ON loans (id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_transactions_id ON transactions (id)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_ai_predictions_id ON ai_predictions (id)"
    )


def downgrade() -> None:
    """Drop all business tables."""
    op.execute("DROP TABLE IF EXISTS ai_predictions CASCADE")
    op.execute("DROP TABLE IF EXISTS transactions CASCADE")
    op.execute("DROP TABLE IF EXISTS loans CASCADE")
    op.execute("DROP TABLE IF EXISTS credit_scores CASCADE")
    op.execute("DROP TABLE IF EXISTS users CASCADE")

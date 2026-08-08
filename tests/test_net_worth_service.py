"""Unit tests for the net worth service (assets - liabilities).

Hermetic SQLite tests mirroring the zakat service tests: a fresh in-memory
database per test, with transactions/savings/debts created through the real
services so the repository aggregations are exercised.
"""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.database import Base
from app.models import User  # noqa: F401  (registers every model on Base.metadata)
from app.schemas.debt import DebtCreate
from app.schemas.savings import SavingsGoalCreate
from app.schemas.transaction import TransactionCreate
from app.services.debt_service import create_debt
from app.services.net_worth_service import compute_net_worth
from app.services.savings_goal_service import contribute_to_goal, create_goal
from app.services.transaction_service import create_transaction


@pytest.fixture()
def db():
    """Fresh SQLite in-memory session for every test."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


def _create_user(db, user_id: int = 1) -> User:
    user = User(
        first_name="Test",
        last_name="User",
        email="networth@test.io",
        phone="+998901234567",
        birth_date=date(1995, 5, 10),
        passport_number=f"NW{user_id:08d}",
        monthly_income=5_000_000,
        employment_status="employed",
    )
    db.add(user)
    db.commit()
    return user


def _add_income(db, user_id: int, amount: str) -> None:
    create_transaction(
        db,
        user_id,
        TransactionCreate(
            amount=Decimal(amount),
            transaction_type="income",
            merchant_name="Salary",
        ),
    )


def _add_expense(db, user_id: int, amount: str) -> None:
    create_transaction(
        db,
        user_id,
        TransactionCreate(
            amount=Decimal(amount),
            transaction_type="expense",
            merchant_name="Rent",
        ),
    )


def test_empty_user_has_zero_net_worth(db):
    user = _create_user(db)
    result = compute_net_worth(db, user.id)
    assert result["cash_balance"] == Decimal("0")
    assert result["savings_balance"] == Decimal("0")
    assert result["total_assets"] == Decimal("0")
    assert result["total_liabilities"] == Decimal("0")
    assert result["net_worth"] == Decimal("0")


def test_assets_come_from_transactions_and_savings(db):
    user = _create_user(db)
    _add_income(db, user.id, "10000000")
    _add_expense(db, user.id, "2000000")
    goal = create_goal(
        db,
        user.id,
        SavingsGoalCreate(title="Fond", target_amount=Decimal("5000000")),
    )
    contribute_to_goal(db, user.id, goal.id, Decimal("1000000"))

    result = compute_net_worth(db, user.id)
    assert result["cash_balance"] == Decimal("8000000")
    assert result["savings_balance"] == Decimal("1000000")
    assert result["total_assets"] == Decimal("9000000")
    assert result["total_liabilities"] == Decimal("0")
    assert result["net_worth"] == Decimal("9000000")


def test_borrowed_debts_reduce_net_worth(db):
    user = _create_user(db)
    _add_income(db, user.id, "10000000")
    create_debt(
        db,
        user.id,
        DebtCreate(
            direction="borrowed",
            counterparty="Bank",
            amount=Decimal("3000000"),
        ),
    )

    result = compute_net_worth(db, user.id)
    assert result["total_liabilities"] == Decimal("3000000")
    assert result["net_worth"] == Decimal("7000000")


def test_lent_debts_are_not_liabilities(db):
    user = _create_user(db)
    _add_income(db, user.id, "10000000")
    create_debt(
        db,
        user.id,
        DebtCreate(
            direction="lent",
            counterparty="Akmal",
            amount=Decimal("3000000"),
        ),
    )

    result = compute_net_worth(db, user.id)
    assert result["total_liabilities"] == Decimal("0")
    assert result["net_worth"] == Decimal("10000000")


def test_negative_net_worth_is_reported_honestly(db):
    user = _create_user(db)
    _add_income(db, user.id, "5000000")
    create_debt(
        db,
        user.id,
        DebtCreate(
            direction="borrowed",
            counterparty="Bank",
            amount=Decimal("20000000"),
        ),
    )

    result = compute_net_worth(db, user.id)
    assert result["net_worth"] == Decimal("-15000000")

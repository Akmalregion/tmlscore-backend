"""Unit tests for the zakat calculator service.

Hermetic SQLite tests: the gold price is passed explicitly so the results do
not depend on environment configuration.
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
from app.services.savings_goal_service import contribute_to_goal, create_goal
from app.services.transaction_service import create_transaction
from app.services.zakat_service import (
    NISAB_GOLD_GRAMS,
    ZAKAT_RATE,
    calculate_zakat,
)

# 1,200,000 UZS per gram -> nisab = 102,000,000 UZS
GOLD_PRICE = Decimal("1200000")
NISAB = GOLD_PRICE * NISAB_GOLD_GRAMS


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
        email="zakat@test.io",
        phone="+998901234567",
        birth_date=date(1995, 5, 10),
        passport_number=f"GH{user_id:08d}",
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


def test_no_financial_data_means_no_zakat(db):
    user = _create_user(db)
    result = calculate_zakat(db, user.id, GOLD_PRICE)

    assert result["total_assets"] == Decimal("0")
    assert result["total_debts"] == Decimal("0")
    assert result["net_assets"] == Decimal("0")
    assert result["nisab_met"] is False
    assert result["zakat_amount"] == Decimal("0")
    assert result["nisab_amount"] == NISAB
    assert result["nisab_grams"] == NISAB_GOLD_GRAMS


def test_wealth_below_nisab_still_calculates_2_point_5_percent(db):
    user = _create_user(db)
    _add_income(db, user.id, "100000000")  # 100M < 102M nisab

    result = calculate_zakat(db, user.id, GOLD_PRICE)
    assert result["net_assets"] == Decimal("100000000")
    assert result["nisab_met"] is False
    # 2.5% is always calculated even when the nisab is not met.
    assert result["zakat_amount"] == (Decimal("100000000") * ZAKAT_RATE).quantize(
        Decimal("0.01")
    )


def test_wealth_above_nisab_pays_2_point_5_percent(db):
    user = _create_user(db)
    _add_income(db, user.id, "120000000")

    result = calculate_zakat(db, user.id, GOLD_PRICE)
    assert result["nisab_met"] is True
    expected = (Decimal("120000000") * ZAKAT_RATE).quantize(Decimal("0.01"))
    assert result["zakat_amount"] == expected


def test_borrowed_debts_reduce_net_assets(db):
    user = _create_user(db)
    _add_income(db, user.id, "120000000")
    create_debt(
        db,
        user.id,
        DebtCreate(
            direction="borrowed",
            counterparty="Bank",
            amount=Decimal("30000000"),
        ),
    )

    result = calculate_zakat(db, user.id, GOLD_PRICE)
    assert result["total_debts"] == Decimal("30000000")
    assert result["net_assets"] == Decimal("90000000")
    assert result["nisab_met"] is False  # 90M < 102M
    assert result["zakat_amount"] == (Decimal("90000000") * ZAKAT_RATE).quantize(
        Decimal("0.01")
    )


def test_lent_debts_do_not_reduce_assets(db):
    user = _create_user(db)
    _add_income(db, user.id, "120000000")
    create_debt(
        db,
        user.id,
        DebtCreate(
            direction="lent",
            counterparty="Akmal",
            amount=Decimal("30000000"),
        ),
    )

    result = calculate_zakat(db, user.id, GOLD_PRICE)
    assert result["total_debts"] == Decimal("0")  # only borrowed reduces
    assert result["zakat_amount"] == (Decimal("120000000") * ZAKAT_RATE).quantize(
        Decimal("0.01")
    )


def test_savings_goals_count_as_assets(db):
    user = _create_user(db)
    _add_income(db, user.id, "100000000")  # below nisab alone
    goal = create_goal(
        db,
        user.id,
        SavingsGoalCreate(title="Fond", target_amount=Decimal("100000000")),
    )
    contribute_to_goal(db, user.id, goal.id, Decimal("5000000"))

    result = calculate_zakat(db, user.id, GOLD_PRICE)
    assert result["total_assets"] == Decimal("105000000")  # 100M + 5M
    assert result["nisab_met"] is True
    assert result["zakat_amount"] == (Decimal("105000000") * ZAKAT_RATE).quantize(
        Decimal("0.01")
    )


def test_net_assets_never_negative(db):
    user = _create_user(db)
    _add_income(db, user.id, "10000000")
    create_debt(
        db,
        user.id,
        DebtCreate(
            direction="borrowed",
            counterparty="Bank",
            amount=Decimal("50000000"),
        ),
    )

    result = calculate_zakat(db, user.id, GOLD_PRICE)
    assert result["net_assets"] == Decimal("0")
    assert result["zakat_amount"] == Decimal("0")

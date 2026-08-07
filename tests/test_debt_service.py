"""Unit tests for the debt service layer.

Hermetic tests: they use an in-memory SQLite database (all tables created from
``Base.metadata``), so they run without PostgreSQL, Redis or any external
service. The PostgreSQL-backed integration tests live under tests/integration/.
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.database import Base
from app.models import User  # noqa: F401  (registers every model on Base.metadata)
from app.schemas.debt import DebtCreate
from app.services.debt_service import (
    DebtValidationError,
    create_debt,
    delete_debt,
    get_debt,
    get_debt_summary,
    list_debts,
    pay_debt,
)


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


def _create_user(db, user_id: int, email: str) -> User:
    user = User(
        first_name="Test",
        last_name="User",
        email=email,
        phone="+998901234567",
        birth_date=date(1995, 5, 10),
        passport_number=f"AB{user_id:08d}",
        monthly_income=5_000_000,
        employment_status="employed",
    )
    db.add(user)
    db.commit()
    return user


def _make_debt(user_id: int, direction: str = "borrowed", amount="5000000",
               due_date: date | None = None) -> DebtCreate:
    return DebtCreate(
        direction=direction,
        counterparty="Akmal aka",
        amount=Decimal(amount),
        due_date=due_date,
        description="personal debt",
    )


def test_create_borrowed_debt(db):
    user = _create_user(db, 1, "debt1@test.io")
    debt = create_debt(db, user.id, _make_debt(user.id))

    assert debt.user_id == user.id
    assert debt.direction == "borrowed"
    assert debt.remaining == Decimal("5000000")
    assert debt.status == "active"


def test_create_lent_debt_is_receivable(db):
    user = _create_user(db, 1, "debt1@test.io")
    debt = create_debt(db, user.id, _make_debt(user.id, direction="lent"))

    assert debt.direction == "lent"
    summary = get_debt_summary(db, user.id)
    assert summary.total_receivable == Decimal("5000000")
    assert summary.total_payable == Decimal("0")


def test_invalid_direction_rejected(db):
    user = _create_user(db, 1, "debt1@test.io")
    with pytest.raises(DebtValidationError):
        create_debt(db, user.id, _make_debt(user.id, direction="gifted"))


def test_past_due_date_marks_overdue(db):
    user = _create_user(db, 1, "debt1@test.io")
    debt = create_debt(
        db,
        user.id,
        _make_debt(user.id, due_date=date.today() - timedelta(days=1)),
    )
    assert debt.status == "overdue"


def test_pay_debt_partial_then_full(db):
    user = _create_user(db, 1, "debt1@test.io")
    debt = create_debt(db, user.id, _make_debt(user.id))

    partial = pay_debt(db, user.id, debt.id, Decimal("2000000"))
    assert partial.remaining == Decimal("3000000")
    assert partial.status == "active"

    full = pay_debt(db, user.id, debt.id, Decimal("3000000"))
    assert full.remaining == Decimal("0")
    assert full.status == "paid"


def test_pay_debt_cannot_exceed_remaining(db):
    user = _create_user(db, 1, "debt1@test.io")
    debt = create_debt(db, user.id, _make_debt(user.id))

    with pytest.raises(DebtValidationError):
        pay_debt(db, user.id, debt.id, Decimal("6000000"))


def test_list_filters_by_direction_and_status(db):
    user = _create_user(db, 1, "debt1@test.io")
    create_debt(db, user.id, _make_debt(user.id, direction="borrowed"))
    lent = create_debt(db, user.id, _make_debt(user.id, direction="lent"))
    pay_debt(db, user.id, lent.id, Decimal("5000000"))  # -> paid

    borrowed_only, _ = list_debts(db, user.id, direction="borrowed")
    assert len(borrowed_only) == 1
    assert borrowed_only[0].direction == "borrowed"

    paid_only, _ = list_debts(db, user.id, status="paid")
    assert len(paid_only) == 1
    assert paid_only[0].id == lent.id


def test_summary_totals(db):
    user = _create_user(db, 1, "debt1@test.io")
    create_debt(db, user.id, _make_debt(user.id, direction="borrowed", amount="4000000"))
    create_debt(db, user.id, _make_debt(user.id, direction="lent", amount="1000000"))

    summary = get_debt_summary(db, user.id)
    assert summary.total_borrowed == Decimal("4000000")
    assert summary.total_lent == Decimal("1000000")
    assert summary.total_payable == Decimal("4000000")
    assert summary.total_receivable == Decimal("1000000")
    assert summary.active_count == 2


def test_ownership_is_scoped(db):
    user1 = _create_user(db, 1, "debt1@test.io")
    user2 = _create_user(db, 2, "debt2@test.io")
    debt = create_debt(db, user1.id, _make_debt(user1.id))

    assert get_debt(db, user2.id, debt.id) is None
    assert pay_debt(db, user2.id, debt.id, Decimal("1000")) is None
    assert delete_debt(db, user2.id, debt.id) is False


def test_delete_debt(db):
    user = _create_user(db, 1, "debt1@test.io")
    debt = create_debt(db, user.id, _make_debt(user.id))

    assert delete_debt(db, user.id, debt.id) is True
    assert get_debt(db, user.id, debt.id) is None

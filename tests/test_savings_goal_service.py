"""Unit tests for the savings-goal service layer (Credit Builder).

Hermetic SQLite tests: they run without PostgreSQL/Redis by building a fresh
in-memory schema from ``Base.metadata`` for every test.
"""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.database import Base
from app.models import User  # noqa: F401  (registers every model on Base.metadata)
from app.schemas.savings import SavingsGoalCreate
from app.services.savings_goal_service import (
    SavingsGoalValidationError,
    contribute_to_goal,
    create_goal,
    delete_goal,
    get_goal,
    get_goal_summary,
    list_goals,
    update_goal,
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
        passport_number=f"CD{user_id:08d}",
        monthly_income=5_000_000,
        employment_status="employed",
    )
    db.add(user)
    db.commit()
    return user


def _make_goal(title: str = "Favqulodda fond", target: str = "5000000") -> SavingsGoalCreate:
    return SavingsGoalCreate(
        title=title,
        target_amount=Decimal(target),
        monthly_target=Decimal("500000"),
        deadline=date.today().replace(year=date.today().year + 1),
    )


def test_create_goal_starts_active_at_zero(db):
    user = _create_user(db, 1, "savings1@test.io")
    goal = create_goal(db, user.id, _make_goal())

    assert goal.user_id == user.id
    assert goal.status == "active"
    assert goal.current_amount == Decimal("0")
    assert goal.target_amount == Decimal("5000000")


def test_contribute_increases_balance(db):
    user = _create_user(db, 1, "savings1@test.io")
    goal = create_goal(db, user.id, _make_goal())

    updated = contribute_to_goal(db, user.id, goal.id, Decimal("1000000"))
    assert updated.current_amount == Decimal("1000000")
    assert updated.status == "active"


def test_contribute_completes_goal_and_notifies(db):
    user = _create_user(db, 1, "savings1@test.io")
    goal = create_goal(db, user.id, _make_goal(target="1000000"))

    updated = contribute_to_goal(db, user.id, goal.id, Decimal("1000000"))
    assert updated.status == "completed"
    assert updated.current_amount == Decimal("1000000")


def test_contribute_to_completed_goal_rejected(db):
    user = _create_user(db, 1, "savings1@test.io")
    goal = create_goal(db, user.id, _make_goal(target="1000000"))
    contribute_to_goal(db, user.id, goal.id, Decimal("1000000"))

    with pytest.raises(SavingsGoalValidationError):
        contribute_to_goal(db, user.id, goal.id, Decimal("1000"))


def test_update_goal_lowering_target_completes_it(db):
    user = _create_user(db, 1, "savings1@test.io")
    goal = create_goal(db, user.id, _make_goal(target="5000000"))
    contribute_to_goal(db, user.id, goal.id, Decimal("2000000"))

    from app.schemas.savings import SavingsGoalUpdate

    updated = update_goal(
        db,
        user.id,
        goal.id,
        SavingsGoalUpdate(target_amount=Decimal("1000000")),
    )
    assert updated.status == "completed"


def test_list_goals_and_summary(db):
    user = _create_user(db, 1, "savings1@test.io")
    goal = create_goal(db, user.id, _make_goal())
    contribute_to_goal(db, user.id, goal.id, Decimal("2500000"))

    items, total = list_goals(db, user.id)
    assert total == 1
    assert items[0].id == goal.id

    summary = get_goal_summary(db, user.id)
    assert summary.total_saved == Decimal("2500000")
    assert summary.total_target == Decimal("5000000")
    assert summary.active_count == 1
    assert summary.overall_progress == 0.5


def test_ownership_is_scoped(db):
    user1 = _create_user(db, 1, "savings1@test.io")
    user2 = _create_user(db, 2, "savings2@test.io")
    goal = create_goal(db, user1.id, _make_goal())

    assert get_goal(db, user2.id, goal.id) is None
    assert contribute_to_goal(db, user2.id, goal.id, Decimal("1000")) is None
    assert delete_goal(db, user2.id, goal.id) is False


def test_read_schema_serializes_progress(db):
    """Regression: the API returns SavingsGoalRead (from_attributes), so the
    model must expose ``progress`` or every goal response 500s."""
    from app.schemas.savings import SavingsGoalRead

    user = _create_user(db, 1, "savings1@test.io")
    goal = create_goal(db, user.id, _make_goal(target="2000000"))
    updated = contribute_to_goal(db, user.id, goal.id, Decimal("800000"))

    read = SavingsGoalRead.model_validate(updated)
    assert read.progress == 0.4
    assert read.status == "active"
    assert read.current_amount == Decimal("800000")

    done = contribute_to_goal(db, user.id, goal.id, Decimal("1200000"))
    read_done = SavingsGoalRead.model_validate(done)
    assert read_done.progress == 1.0
    assert read_done.status == "completed"

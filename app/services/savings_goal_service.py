"""Service functions for savings goals (Credit Builder moduli).

Business rules enforced here:
- A goal starts ``active`` with ``current_amount`` of zero.
- ``contribute`` only increases the balance; it never exceeds the target
  (once reached the goal flips to ``completed`` and the user is notified).
- The ``status`` lifecycle is ``active`` -> ``completed`` (with ``paused``
  available through update).
- Every operation is ownership-scoped.
"""

from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.savings_goal import SavingsGoal
from app.repositories.savings_goal_repository import SavingsGoalRepository
from app.schemas.savings import (
    VALID_GOAL_STATUSES,
    SavingsGoalCreate,
    SavingsGoalSummary,
    SavingsGoalUpdate,
)
from app.services.notification_service import create_notification

ZERO = Decimal("0")


class SavingsGoalValidationError(ValueError):
    """Raised for invalid goal payloads (mapped to a 400 response)."""


def create_goal(
    db: Session, user_id: int, data: SavingsGoalCreate
) -> SavingsGoal:
    """Create a new savings goal owned by the user."""
    goal = SavingsGoal(
        user_id=user_id,
        title=data.title.strip(),
        target_amount=data.target_amount,
        current_amount=ZERO,
        monthly_target=data.monthly_target,
        deadline=data.deadline,
        status="active",
    )
    return SavingsGoalRepository(db).create(goal)


def list_goals(
    db: Session,
    user_id: int,
    *,
    status: str | None = None,
    skip: int = 0,
    limit: int = 100,
) -> tuple[list[SavingsGoal], int]:
    """Return (items, total) of the user's savings goals."""
    repo = SavingsGoalRepository(db)
    items = repo.list_for_user(user_id, status=status, skip=skip, limit=limit)
    total = repo.count_for_user(user_id, status=status)
    return items, total


def get_goal(db: Session, user_id: int, goal_id: int) -> SavingsGoal | None:
    """Return one goal only when it belongs to the user."""
    return SavingsGoalRepository(db).get_for_user(user_id, goal_id)


def update_goal(
    db: Session,
    user_id: int,
    goal_id: int,
    data: SavingsGoalUpdate,
) -> SavingsGoal | None:
    """Partially update a goal; returns None when it is not found."""
    repo = SavingsGoalRepository(db)
    goal = repo.get_for_user(user_id, goal_id)
    if goal is None:
        return None

    values = data.model_dump(exclude_unset=True)
    if "status" in values and values["status"] not in VALID_GOAL_STATUSES:
        raise SavingsGoalValidationError(
            f"status '{values['status']}' not supported; expected one of "
            f"{', '.join(VALID_GOAL_STATUSES)}"
        )
    # Lowering the target below the current balance completes the goal.
    target = values.get("target_amount", goal.target_amount)
    if values.get("current_amount", goal.current_amount) >= target:
        values["status"] = "completed"
    return repo.update(goal, **values)


def delete_goal(db: Session, user_id: int, goal_id: int) -> bool:
    """Delete one goal; returns False when it is not found."""
    repo = SavingsGoalRepository(db)
    goal = repo.get_for_user(user_id, goal_id)
    if goal is None:
        return False
    repo.delete(goal)
    return True


def contribute_to_goal(
    db: Session,
    user_id: int,
    goal_id: int,
    amount: Decimal,
) -> SavingsGoal | None:
    """Deposit money into a goal; returns None when the goal is missing."""
    repo = SavingsGoalRepository(db)
    goal = repo.get_for_user(user_id, goal_id)
    if goal is None:
        return None
    if goal.status == "completed":
        raise SavingsGoalValidationError(
            "'{0}' maqsadi allaqachon bajarilgan — maqsadni yangilang".format(
                goal.title
            )
        )
    new_current = goal.current_amount + amount
    status = goal.status
    if new_current >= goal.target_amount:
        status = "completed"
        create_notification(
            db,
            user_id=user_id,
            type="savings",
            title="Jamg'arma maqsadiga erishdingiz! 🎉",
            body=(
                f"'{goal.title}' maqsadi yakunlandi "
                f"({goal.target_amount:,.2f} so'm). Kredit ballingizga ijobiy "
                "ta'sir qiladi."
            ),
        )
    return repo.update(goal, current_amount=new_current, status=status)


def get_goal_summary(db: Session, user_id: int) -> SavingsGoalSummary:
    """Aggregate savings totals for the user."""
    return SavingsGoalSummary(**SavingsGoalRepository(db).stats_for_user(user_id))

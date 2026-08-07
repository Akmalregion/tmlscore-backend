"""Savings goal endpoints: /savings.

All endpoints are ownership-scoped to the authenticated user. Goals power the
seventh credit-score factor (Credit Builder).
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.savings import (
    VALID_GOAL_STATUSES,
    SavingsGoalContributeRequest,
    SavingsGoalCreate,
    SavingsGoalList,
    SavingsGoalRead,
    SavingsGoalSummary,
    SavingsGoalUpdate,
)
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

router = APIRouter(prefix="/savings", tags=["savings"])


def _not_found(goal_id: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Savings goal {goal_id} not found",
    )


@router.get("/goals", response_model=SavingsGoalList)
def list_goals_endpoint(
    status_filter: str | None = Query(default=None, alias="status"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SavingsGoalList:
    """List the user's savings goals, optionally filtered by status."""
    if status_filter and status_filter not in VALID_GOAL_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status; expected one of {', '.join(VALID_GOAL_STATUSES)}",
        )
    items, total = list_goals(
        db, current_user.id, status=status_filter, skip=skip, limit=limit
    )
    return SavingsGoalList(total=total, items=items)


@router.post(
    "/goals", response_model=SavingsGoalRead, status_code=status.HTTP_201_CREATED
)
def create_goal_endpoint(
    payload: SavingsGoalCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SavingsGoalRead:
    """Create a new savings goal (Credit Builder)."""
    return create_goal(db, current_user.id, payload)


@router.get("/goals/summary", response_model=SavingsGoalSummary)
def goal_summary_endpoint(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SavingsGoalSummary:
    """Return aggregated savings totals (saved/target/progress)."""
    return get_goal_summary(db, current_user.id)


@router.get("/goals/{goal_id}", response_model=SavingsGoalRead)
def get_goal_endpoint(
    goal_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SavingsGoalRead:
    """Return one savings goal belonging to the user."""
    goal = get_goal(db, current_user.id, goal_id)
    if goal is None:
        raise _not_found(goal_id)
    return goal


@router.patch("/goals/{goal_id}", response_model=SavingsGoalRead)
def update_goal_endpoint(
    goal_id: int,
    payload: SavingsGoalUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SavingsGoalRead:
    """Partially update a goal (title, target, status, ...)."""
    try:
        goal = update_goal(db, current_user.id, goal_id, payload)
    except SavingsGoalValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if goal is None:
        raise _not_found(goal_id)
    return goal


@router.delete("/goals/{goal_id}", response_model=MessageResponse)
def delete_goal_endpoint(
    goal_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    """Delete one savings goal belonging to the user."""
    if not delete_goal(db, current_user.id, goal_id):
        raise _not_found(goal_id)
    return MessageResponse(message="Savings goal deleted successfully")


@router.post("/goals/{goal_id}/contribute", response_model=SavingsGoalRead)
def contribute_endpoint(
    goal_id: int,
    payload: SavingsGoalContributeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SavingsGoalRead:
    """Deposit money into a goal; reaching the target completes it."""
    try:
        goal = contribute_to_goal(db, current_user.id, goal_id, payload.amount)
    except SavingsGoalValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if goal is None:
        raise _not_found(goal_id)
    return goal

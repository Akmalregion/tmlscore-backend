"""Budget endpoints: /budgets.

Ownership-scoped like every other module: the authenticated user can only
read/mutate their own budgets. Progress is computed live from the current
month's expense transactions, so the list is always up to date. The alert
endpoint is idempotent within a calendar month (deduplicated notifications).
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.budget import (
    BudgetCheckResponse,
    BudgetCreate,
    BudgetList,
    BudgetRead,
    BudgetSummary,
    BudgetUpdate,
)
from app.services.budget_service import (
    BudgetValidationError,
    budget_progress,
    budget_summary,
    check_budget_alerts,
    create_budget,
    delete_budget,
    get_budget,
    list_budgets_with_progress,
    update_budget,
)

router = APIRouter(prefix="/budgets", tags=["budgets"])


def _not_found(budget_id: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Byudjet {budget_id} topilmadi",
    )


def _to_read(row: dict) -> BudgetRead:
    """Serialize a progress row into the API schema."""
    budget = row["budget"]
    return BudgetRead(
        id=budget.id,
        user_id=budget.user_id,
        category_id=budget.category_id,
        category_name=row["category_name"],
        name=budget.name,
        monthly_limit=budget.monthly_limit,
        alert_threshold_pct=budget.alert_threshold_pct,
        is_active=budget.is_active,
        notes=budget.notes,
        created_at=budget.created_at,
        updated_at=budget.updated_at,
        spent=row["spent"],
        utilisation_pct=row["utilisation_pct"],
        status=row["status"],
        remaining=row["remaining"],
    )


@router.get("", response_model=BudgetList)
def read_budgets(
    include_inactive: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> BudgetList:
    """List the user's budgets with live monthly progress."""
    rows = list_budgets_with_progress(
        db, current_user.id, include_inactive=include_inactive
    )
    return BudgetList(total=len(rows), items=[_to_read(row) for row in rows])


@router.post("", response_model=BudgetRead, status_code=status.HTTP_201_CREATED)
def create_budget_endpoint(
    payload: BudgetCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> BudgetRead:
    """Create a monthly budget (overall or per expense category)."""
    try:
        budget = create_budget(db, current_user.id, payload)
    except BudgetValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _to_read(budget_progress(db, current_user.id, budget))


@router.get("/summary", response_model=BudgetSummary)
def read_budget_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> BudgetSummary:
    """Aggregated budget totals for dashboard widgets."""
    return BudgetSummary(**budget_summary(db, current_user.id))


@router.post("/check-alerts", response_model=BudgetCheckResponse)
def run_budget_alerts(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> BudgetCheckResponse:
    """Raise approaching/exceeded alerts as notifications (dedup per month)."""
    result = check_budget_alerts(db, current_user.id)
    return BudgetCheckResponse(**result)


@router.get("/{budget_id}", response_model=BudgetRead)
def read_budget(
    budget_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> BudgetRead:
    """Return one budget with live progress."""
    budget = get_budget(db, current_user.id, budget_id)
    if budget is None:
        raise _not_found(budget_id)
    return _to_read(budget_progress(db, current_user.id, budget))


@router.patch("/{budget_id}", response_model=BudgetRead)
def update_budget_endpoint(
    budget_id: int,
    payload: BudgetUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> BudgetRead:
    """Partially update a budget (limit, threshold, active flag, ...)."""
    budget = update_budget(db, current_user.id, budget_id, payload)
    if budget is None:
        raise _not_found(budget_id)
    return _to_read(budget_progress(db, current_user.id, budget))


@router.delete("/{budget_id}", response_model=MessageResponse)
def delete_budget_endpoint(
    budget_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MessageResponse:
    """Delete one budget belonging to the user."""
    if not delete_budget(db, current_user.id, budget_id):
        raise _not_found(budget_id)
    return MessageResponse(message="Byudjet o'chirildi")

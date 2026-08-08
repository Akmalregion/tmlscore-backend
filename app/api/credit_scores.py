"""Credit score endpoints: /credit-scores.

All endpoints are ownership-scoped to the authenticated user.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.credit_score import (
    CreditScoreList,
    CreditScoreRead,
    ScoreChangeExplanation,
    ScoreFactorBreakdown,
    ScoreSimulation,
)
from app.services.credit_score_service import (
    build_factor_breakdown,
    compute_metrics,
    get_latest,
    get_score_change_explanation,
    list_history,
    recalculate,
    simulate_score_adjustments,
    to_schema,
)

router = APIRouter(prefix="/credit-scores", tags=["credit-scores"])


@router.post(
    "/recalculate",
    response_model=CreditScoreRead,
    status_code=status.HTTP_201_CREATED,
)
def recalculate_score(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CreditScoreRead:
    """Compute a fresh 300-850 score snapshot from the user's current data.

    Each call stores a new snapshot row, so repeated calls build a history
    that can be charted over time.
    """
    return to_schema(recalculate(db, current_user))


@router.get("/me", response_model=CreditScoreRead)
def get_my_score(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CreditScoreRead:
    """Return the latest score snapshot, or 404 before the first recalculation."""
    snapshot = get_latest(db, current_user.id)
    if snapshot is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No credit score yet — call POST /credit-scores/recalculate to generate one",
        )
    return to_schema(snapshot)


@router.get("/history", response_model=CreditScoreList)
def get_score_history(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CreditScoreList:
    """List score snapshots newest-first for trend charts."""
    items, total = list_history(db, current_user.id, skip=skip, limit=limit)
    return CreditScoreList(total=total, items=[to_schema(item) for item in items])


@router.get("/change", response_model=ScoreChangeExplanation)
def get_score_change_explanation_endpoint(
    lang: str = Query(default="uz", pattern="^(uz|ru|en)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ScoreChangeExplanation:
    """Explain the score move between the last two snapshots (or why not).

    ``reason_available`` is ``False`` — and the text explicitly says
    "Reason unavailable" — whenever the engine cannot honestly attribute the
    move (no previous snapshot, different model versions, no factor
    breakdown). The endpoint never fabricates a driver.
    """
    return ScoreChangeExplanation(
        **get_score_change_explanation(db, current_user, lang=lang)
    )


@router.get("/factors", response_model=ScoreFactorBreakdown)
def get_score_factors(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ScoreFactorBreakdown:
    """Break the current score into its six weighted factors with upside.

    Each factor carries its 0-100 sub-score, its contribution to the current
    300-850 score and how many points it could still add (``+N``).
    """
    metrics = compute_metrics(db, current_user)
    return build_factor_breakdown(metrics)


@router.get("/simulate", response_model=ScoreSimulation)
def simulate_what_if(
    expense_change_pct: float | None = Query(default=None, ge=-100, le=100),
    income_change_pct: float | None = Query(default=None, ge=-50, le=200),
    savings_rate_pct: float | None = Query(default=None, ge=0, le=100),
    history_months: int | None = Query(default=None, ge=0, le=60),
    savings_goal_progress_pct: float | None = Query(
        default=None,
        ge=0,
        le=100,
        description="Simulated average savings-goal progress (0-100%) for the Credit Builder factor",
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ScoreSimulation:
    """Simulate the 300-850 score after user-adjusted behavior.

    All parameters are optional; passing none returns the unchanged baseline
    (current score = simulated score) so the frontend can render slider
    defaults from real data.
    """
    metrics = compute_metrics(db, current_user)
    return simulate_score_adjustments(
        metrics,
        expense_change=(
            expense_change_pct / 100 if expense_change_pct is not None else None
        ),
        income_change=(
            income_change_pct / 100 if income_change_pct is not None else None
        ),
        savings_rate_pct=savings_rate_pct,
        history_months=history_months,
        savings_goal_progress_pct=savings_goal_progress_pct,
    )

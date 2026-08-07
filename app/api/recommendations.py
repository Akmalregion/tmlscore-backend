"""Recommendation endpoints: /recommendations.

Generates personalized, rule-based financial advice derived from the same
transparent metrics as the Step 7 credit score engine, plus a "what-if"
score-improvement forecast. Every endpoint is ownership-scoped to the
authenticated user.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.recommendation import (
    RecommendationGenerate,
    RecommendationList,
    RecommendationRead,
    RecommendationUpdate,
    ScoreForecast,
)
from app.services.credit_score_service import compute_metrics
from app.services.recommendation_service import (
    generate_recommendations,
    get_recommendation,
    list_recommendations,
    score_forecast,
    update_recommendation,
)

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


@router.post(
    "/generate",
    response_model=RecommendationGenerate,
    status_code=status.HTTP_201_CREATED,
)
def generate_advice(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RecommendationGenerate:
    """(Re)generate personalized advice from the current score metrics.

    Replaces previously open recommendations; applied ones are kept as a record.
    Also pushes an in-app notification per recommendation.
    """
    created, score, risk = generate_recommendations(db, current_user)
    return RecommendationGenerate(
        score=score,
        risk_level=risk,
        total=len(created),
        items=[RecommendationRead.model_validate(item) for item in created],
    )


@router.get("/score-forecast", response_model=ScoreForecast)
def read_score_forecast(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ScoreForecast:
    """Simulate the 300-850 score after following the current advice."""
    metrics = compute_metrics(db, current_user)
    return score_forecast(metrics)


@router.get("", response_model=RecommendationList)
def read_recommendations(
    recommendation_type: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    include_applied: bool = Query(default=False),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RecommendationList:
    """List the user's recommendations (open ones by default, newest first)."""
    items, total = list_recommendations(
        db,
        current_user.id,
        skip=skip,
        limit=limit,
        recommendation_type=recommendation_type,
        priority=priority,
        include_applied=include_applied,
    )
    return RecommendationList(
        total=total,
        items=[RecommendationRead.model_validate(item) for item in items],
    )


@router.get("/{recommendation_id}", response_model=RecommendationRead)
def read_one_recommendation(
    recommendation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RecommendationRead:
    """Return one recommendation; 404 when it does not belong to the user."""
    recommendation = get_recommendation(db, current_user.id, recommendation_id)
    if recommendation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recommendation not found",
        )
    return RecommendationRead.model_validate(recommendation)


@router.patch("/{recommendation_id}", response_model=RecommendationRead)
def patch_recommendation(
    recommendation_id: int,
    payload: RecommendationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RecommendationRead:
    """Mark a recommendation as read and/or applied."""
    recommendation = update_recommendation(
        db,
        current_user.id,
        recommendation_id,
        is_read=payload.is_read,
        is_applied=payload.is_applied,
    )
    if recommendation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recommendation not found",
        )
    return RecommendationRead.model_validate(recommendation)

"""Recommendation engine: rule-based financial advice + score forecast.

Step 8 builds directly on the Step 7 credit score engine. Every recommendation
is derived from the *same* transparent metrics and sub-scores, so advice always
matches the actual factors that are dragging the score down, and the
``estimated_score_improvement`` / forecast endpoints are honest "what-if"
simulations of the exact weighted formula the engine uses.

``build_recommendations()`` and ``score_forecast()`` are pure (no database) and
unit-tested directly; the database-backed helpers generate, persist and notify.
"""

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.recommendation import Recommendation
from app.models.user import User
from app.repositories.recommendation_repository import RecommendationRepository
from app.schemas.recommendation import FactorGain, ScoreForecast
from app.services.credit_score_service import (
    SUBSCORE_FUNCS,
    TARGETS,
    WEIGHTS,
    compute_metrics,
    evaluate,
    risk_level_for_score,
    score_from_sub_scores,
)
from app.services.notification_service import create_notification

ZERO = Decimal("0")
SAVINGS_TARGET_RATE = Decimal("0.2")
PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}


@dataclass
class RecommendationDraft:
    """An engine-produced recommendation before persistence."""

    title: str
    description: str
    recommendation_type: str
    priority: str
    potential_impact: Decimal | None = None
    estimated_score_improvement: int | None = None


# ---------------------------------------------------------------------------
# Pure engine functions (unit-testable without a database)
# ---------------------------------------------------------------------------


def simulate_score(metrics: dict, corrections: dict) -> int:
    """Re-evaluate the score with selected factors raised to given targets.

    Factors not mentioned keep their current sub-score; a correction never
    lowers a factor below what it already is.
    """
    sub_scores = {key: SUBSCORE_FUNCS[key](metrics) for key in WEIGHTS}
    for key, target in corrections.items():
        sub_scores[key] = max(sub_scores[key], target)
    return score_from_sub_scores(sub_scores)


def improvement_for(metrics: dict, factor: str) -> int:
    """Points the score would gain if ``factor`` reached its target."""
    current_score, _, _ = evaluate(metrics)
    return max(0, simulate_score(metrics, {factor: TARGETS[factor]}) - current_score)


def build_recommendations(metrics: dict) -> list[RecommendationDraft]:
    """Generate personalized advice from scoring metrics (pure, deterministic)."""
    drafts: list[RecommendationDraft] = []

    month_income = metrics["income_3m"] / 3
    month_net = metrics["net_3m"] / 3
    declared = metrics["declared_monthly_income"]
    coverage = metrics["income_coverage"]
    rate = metrics["savings_rate_3m"]

    # --- Income ---
    if metrics["month_count_with_income"] == 0:
        if declared > 0:
            drafts.append(
                RecommendationDraft(
                    title="Record your income transactions",
                    description=(
                        f"You declared a monthly income of {declared:,.0f} but we have "
                        "not seen any income transactions yet. Recording them "
                        "consistently gives the score a reliable picture of your cash "
                        "flow."
                    ),
                    recommendation_type="income",
                    priority="high",
                    estimated_score_improvement=improvement_for(
                        metrics, "income_stability"
                    ),
                )
            )
        else:
            drafts.append(
                RecommendationDraft(
                    title="Add income transactions",
                    description=(
                        "Add income transactions so the engine can measure your cash "
                        "flow and income stability."
                    ),
                    recommendation_type="income",
                    priority="medium",
                    estimated_score_improvement=improvement_for(
                        metrics, "income_stability"
                    ),
                )
            )
    elif coverage is not None and coverage < Decimal("0.6"):
        drafts.append(
            RecommendationDraft(
                title="Record all income sources",
                description=(
                    f"Your recorded income covers only {coverage * 100:.0f}% of the "
                    f"{declared:,.0f} monthly income you declared. Log every income "
                    "source to close the gap and stabilise this factor."
                ),
                recommendation_type="income",
                priority="high",
                estimated_score_improvement=improvement_for(
                    metrics, "income_stability"
                ),
            )
        )

    # --- Savings / spending ---
    if rate is None:
        if metrics["txn_count"] > 0:
            drafts.append(
                RecommendationDraft(
                    title="Start saving regularly",
                    description=(
                        "We could not measure a savings rate from the last 3 months. "
                        "Aim to keep at least 20% of your income after spending."
                    ),
                    recommendation_type="savings",
                    priority="medium",
                    estimated_score_improvement=improvement_for(
                        metrics, "savings_discipline"
                    ),
                )
            )
    elif rate < ZERO:
        drafts.append(
            RecommendationDraft(
                title="Bring spending below income",
                description=(
                    f"Spending exceeded income by {abs(rate) * 100:.0f}% over the "
                    f"last 3 months, an average shortfall of {abs(month_net):,.0f} "
                    "per month. Keep monthly spending under income to stop the score "
                    "dropping."
                ),
                recommendation_type="spending",
                priority="high",
                potential_impact=abs(month_net),
                estimated_score_improvement=improvement_for(
                    metrics, "payment_discipline"
                ),
            )
        )
    elif rate < SAVINGS_TARGET_RATE:
        gap = max(ZERO, month_income * SAVINGS_TARGET_RATE - month_net)
        drafts.append(
            RecommendationDraft(
                title="Raise your savings rate to 20%",
                description=(
                    f"Your savings rate is {rate * 100:.0f}% over the last 3 months. "
                    f"Reaching 20% means saving about {gap:,.0f} more per month - "
                    "automate a transfer to a savings account right after payday."
                ),
                recommendation_type="savings",
                priority="medium",
                potential_impact=gap,
                estimated_score_improvement=improvement_for(
                    metrics, "savings_discipline"
                ),
            )
        )

    # --- Payment discipline (overspent months, even when the average is fine) ---
    if metrics["negative_months"] > 0:
        drafts.append(
            RecommendationDraft(
                title="Avoid months that exceed income",
                description=(
                    f"{metrics['negative_months']} of {metrics['total_months']} "
                    "recorded months had spending above income. Even one overspent "
                    "month weakens payment discipline, so track monthly budgets "
                    "closely."
                ),
                recommendation_type="spending",
                priority="medium",
                estimated_score_improvement=improvement_for(
                    metrics, "payment_discipline"
                ),
            )
        )


    # --- Data depth ---
    if metrics["months_of_history"] < 6 or metrics["txn_count"] < 24:
        drafts.append(
            RecommendationDraft(
                title="Build longer transaction history",
                description=(
                    "Credit scoring rewards data depth. Continue recording "
                    "transactions for at least 6 months to give the model more "
                    "signal."
                ),
                recommendation_type="data",
                priority="medium",
                estimated_score_improvement=improvement_for(metrics, "data_depth"),
            )
        )

    # --- Account maturity (passive: improves as the account ages) ---
    if metrics["account_age_months"] < 6:
        drafts.append(
            RecommendationDraft(
                title="Let your account mature",
                description=(
                    "Your account is new. The score automatically matures as the "
                    "account ages."
                ),
                recommendation_type="data",
                priority="low",
                estimated_score_improvement=improvement_for(
                    metrics, "account_maturity"
                ),
            )
        )

    # --- Profile reliability ---
    if declared <= 0:
        drafts.append(
            RecommendationDraft(
                title="Add your monthly income",
                description=(
                    "A declared monthly income strengthens the profile-reliability "
                    "factor of the score."
                ),
                recommendation_type="income",
                priority="medium",
                estimated_score_improvement=improvement_for(
                    metrics, "profile_reliability"
                ),
            )
        )
    elif metrics["employment_status"] == "unemployed":
        drafts.append(
            RecommendationDraft(
                title="Update your employment status",
                description=(
                    "Keeping your employment status current improves profile "
                    "reliability."
                ),
                recommendation_type="income",
                priority="low",
                estimated_score_improvement=improvement_for(
                    metrics, "profile_reliability"
                ),
            )
        )

    # Highest priority first; within a priority, biggest score gain first.
    return sorted(
        drafts,
        key=lambda d: (
            PRIORITY_RANK[d.priority],
            -(d.estimated_score_improvement or 0),
        ),
    )


def score_forecast(metrics: dict) -> ScoreForecast:
    """Simulate the score after following every recommendation.

    The per-factor ``FactorGain`` list shows each factor's individual upside;
    the total ``estimated_improvement`` is computed by applying all targets at
    once, so it is not simply the sum of the individual gains.
    """
    current_score, current_risk, _ = evaluate(metrics)
    sub_scores = {key: SUBSCORE_FUNCS[key](metrics) for key in WEIGHTS}

    gains: list[FactorGain] = []
    for factor in WEIGHTS:
        potential = max(sub_scores[factor], TARGETS[factor])
        if potential > sub_scores[factor]:
            simulated = score_from_sub_scores({**sub_scores, factor: potential})
            gains.append(
                FactorGain(
                    factor=factor,
                    current_subscore=sub_scores[factor],
                    potential_subscore=potential,
                    points_gain=max(0, simulated - current_score),
                )
            )
    gains.sort(key=lambda gain: gain.points_gain, reverse=True)

    forecast_sub = {
        key: max(sub_scores[key], TARGETS[key]) for key in sub_scores
    }
    forecast_score = score_from_sub_scores(forecast_sub)
    return ScoreForecast(
        current_score=current_score,
        forecast_score=forecast_score,
        estimated_improvement=max(0, forecast_score - current_score),
        current_risk_level=current_risk,
        forecast_risk_level=risk_level_for_score(forecast_score),
        factor_gains=gains,
    )


# ---------------------------------------------------------------------------
# Database-backed orchestration
# ---------------------------------------------------------------------------


def generate_recommendations(
    db: Session, user: User
) -> tuple[list[Recommendation], int, str]:
    """Replace the user's open recommendations with fresh ones and notify.

    Applied recommendations are kept as a record; open (not applied) ones are
    deleted and regenerated from the latest metrics, so the list never grows
    stale. Returns ``(created rows, current score, risk level)``.
    """
    metrics = compute_metrics(db, user)
    score, risk, _ = evaluate(metrics)
    drafts = build_recommendations(metrics)

    repo = RecommendationRepository(db)
    repo.delete_open_for_user(user.id)

    created: list[Recommendation] = []
    for draft in drafts:
        recommendation = Recommendation(
            user_id=user.id,
            title=draft.title,
            description=draft.description,
            recommendation_type=draft.recommendation_type,
            priority=draft.priority,
            potential_impact=draft.potential_impact,
            estimated_score_improvement=draft.estimated_score_improvement,
        )
        repo.create(recommendation)
        created.append(recommendation)
        create_notification(
            db,
            user_id=user.id,
            type="recommendation",
            title=draft.title,
            body=draft.description,
        )
    return created, score, risk


def list_recommendations(
    db: Session,
    user_id: int,
    *,
    skip: int = 0,
    limit: int = 50,
    recommendation_type: str | None = None,
    priority: str | None = None,
    include_applied: bool = False,
) -> tuple[list[Recommendation], int]:
    """Return ``(items, total)`` for the user with the given filters."""
    repo = RecommendationRepository(db)
    return (
        repo.list_for_user(
            user_id,
            skip=skip,
            limit=limit,
            recommendation_type=recommendation_type,
            priority=priority,
            include_applied=include_applied,
        ),
        repo.count_for_user(
            user_id,
            recommendation_type=recommendation_type,
            priority=priority,
            include_applied=include_applied,
        ),
    )


def get_recommendation(
    db: Session, user_id: int, recommendation_id: int
) -> Recommendation | None:
    """Return one recommendation only if it belongs to the user."""
    return RecommendationRepository(db).get_for_user(user_id, recommendation_id)


def update_recommendation(
    db: Session,
    user_id: int,
    recommendation_id: int,
    *,
    is_read: bool | None = None,
    is_applied: bool | None = None,
) -> Recommendation | None:
    """Update read/applied flags; returns None when the recommendation is missing."""
    repo = RecommendationRepository(db)
    recommendation = repo.get_for_user(user_id, recommendation_id)
    if recommendation is None:
        return None
    return repo.update_flags(
        recommendation, is_read=is_read, is_applied=is_applied
    )


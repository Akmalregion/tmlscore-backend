"""Unit tests for the pure Step 8 recommendation engine (no database).

These tests exercise ``build_recommendations()``, ``simulate_score()`` and
``score_forecast()`` directly with synthetic metrics, so the advice generation
and the score-improvement forecast are fully deterministic.
"""

from decimal import Decimal

from app.services.credit_score_service import MAX_SCORE, MIN_SCORE, evaluate
from app.services.recommendation_service import (
    TARGETS,
    build_recommendations,
    score_forecast,
    simulate_score,
)

TYPES = {"savings", "spending", "debt", "income", "data"}
PRIORITIES = {"high", "medium", "low"}
RISK_LEVELS = {"low", "medium", "high", "very_high"}


def _metrics(**overrides) -> dict:
    base = {
        "months_of_history": 0,
        "month_count_with_income": 0,
        "income_3m": Decimal("0"),
        "expense_3m": Decimal("0"),
        "net_3m": Decimal("0"),
        "savings_rate_3m": None,
        "negative_months": 0,
        "total_months": 0,
        "txn_count": 0,
        "monthly_income_volatility": None,
        "declared_monthly_income": Decimal("5000000"),
        "income_coverage": None,
        "account_age_months": 0,
        "employment_status": "employed",
    }
    base.update(overrides)
    return base


def _assert_valid_draft(draft):
    assert draft.title
    assert draft.description
    assert draft.recommendation_type in TYPES
    assert draft.priority in PRIORITIES
    assert draft.estimated_score_improvement is not None
    assert draft.estimated_score_improvement >= 0
    assert draft.estimated_score_improvement < 550


def test_empty_profile_gets_advice():
    drafts = build_recommendations(_metrics())
    assert drafts
    for draft in drafts:
        _assert_valid_draft(draft)


def test_generation_is_deterministic():
    metrics = _metrics()
    first = [d.title for d in build_recommendations(metrics)]
    second = [d.title for d in build_recommendations(metrics)]
    assert first == second


def test_negative_savings_yields_spending_advice_with_impact():
    metrics = _metrics(
        months_of_history=3,
        month_count_with_income=3,
        total_months=3,
        txn_count=6,
        income_3m=Decimal("6000000"),
        expense_3m=Decimal("9000000"),
        net_3m=Decimal("-3000000"),
        savings_rate_3m=Decimal("-0.5"),
        negative_months=3,
        income_coverage=Decimal("1"),
        account_age_months=3,
    )
    drafts = build_recommendations(metrics)
    spending = [d for d in drafts if d.recommendation_type == "spending"]
    assert spending
    impacts = [d.potential_impact for d in spending if d.potential_impact is not None]
    assert impacts
    # Average monthly shortfall: 3,000,000 / 3.
    assert max(impacts) == Decimal("1000000")


def test_low_savings_impact_matches_target_gap():
    # Monthly income 4,000,000; monthly net 400,000; target 20% = 800,000.
    metrics = _metrics(
        months_of_history=6,
        month_count_with_income=6,
        total_months=6,
        txn_count=12,
        income_3m=Decimal("12000000"),
        expense_3m=Decimal("10800000"),
        net_3m=Decimal("1200000"),
        savings_rate_3m=Decimal("0.1"),
        negative_months=0,
        income_coverage=Decimal("1"),
        account_age_months=6,
    )
    drafts = build_recommendations(metrics)
    savings = [d for d in drafts if d.recommendation_type == "savings"]
    assert savings
    assert savings[0].potential_impact == Decimal("400000")


def test_forecast_improves_a_weak_score():
    forecast = score_forecast(_metrics())
    assert MIN_SCORE <= forecast.current_score <= MAX_SCORE
    assert MIN_SCORE <= forecast.forecast_score <= MAX_SCORE
    assert forecast.forecast_score >= forecast.current_score
    assert forecast.estimated_improvement > 0
    assert forecast.current_risk_level in RISK_LEVELS
    assert forecast.forecast_risk_level in RISK_LEVELS
    assert forecast.factor_gains


def test_forecast_is_zero_for_strong_profile():
    strong = _metrics(
        months_of_history=24,
        month_count_with_income=24,
        income_3m=Decimal("30000000"),
        expense_3m=Decimal("12000000"),
        net_3m=Decimal("18000000"),
        savings_rate_3m=Decimal("0.6"),
        negative_months=0,
        total_months=24,
        txn_count=240,
        monthly_income_volatility=Decimal("0.05"),
        income_coverage=Decimal("1"),
        account_age_months=24,
        # Credit Builder already maxed out, so no further gain is possible.
        savings_goals_count=2,
        savings_goals_avg_progress=Decimal("1.0"),
        savings_goals_completed=1,
    )
    forecast = score_forecast(strong)
    assert forecast.estimated_improvement == 0
    assert forecast.current_score == forecast.forecast_score
    assert forecast.factor_gains == []


def test_simulation_raises_only_the_targeted_factor():
    metrics = _metrics()
    base_score, _, _ = evaluate(metrics)
    simulated = simulate_score(metrics, {"data_depth": 70})
    assert simulated > base_score
    # A higher target never lowers the score.
    higher = simulate_score(metrics, {"data_depth": 100})
    assert higher >= simulated


def test_forecast_matches_simulate_with_all_targets():
    metrics = _metrics()
    forecast = score_forecast(metrics)
    all_targets = {factor: TARGETS[factor] for factor in TARGETS}
    assert forecast.forecast_score == simulate_score(metrics, all_targets)

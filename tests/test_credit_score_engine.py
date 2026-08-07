"""Unit tests for the pure rule-based credit score engine (no database).

These tests exercise ``evaluate()`` and the individual sub-scores directly
with synthetic metrics, so score/risk behaviour is fully deterministic.
"""

from decimal import Decimal

from app.services.credit_score_service import (
    MAX_SCORE,
    MIN_SCORE,
    evaluate,
    risk_level_for_score,
)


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


def test_empty_history_scores_very_high_risk():
    score, risk, points = evaluate(_metrics(), lang="en")
    assert MIN_SCORE <= score <= MAX_SCORE
    assert risk == "very_high"
    assert any("No transaction history" in point for point in points)


def test_strong_profile_scores_low_risk():
    metrics = _metrics(
        months_of_history=12,
        month_count_with_income=12,
        income_3m=Decimal("15000000"),
        expense_3m=Decimal("6000000"),
        net_3m=Decimal("9000000"),
        savings_rate_3m=Decimal("0.6"),
        negative_months=0,
        total_months=12,
        txn_count=120,
        monthly_income_volatility=Decimal("0.05"),
        income_coverage=Decimal("1"),
        account_age_months=24,
    )
    score, risk, points = evaluate(metrics, lang="en")
    assert score >= 800
    assert risk == "low"
    assert any("Strong savings rate" in point for point in points)


def test_score_bounds_are_respected():
    low = evaluate(
        _metrics(declared_monthly_income=Decimal("0"), employment_status="unemployed")
    )
    high = evaluate(
        _metrics(
            months_of_history=12,
            month_count_with_income=12,
            income_3m=Decimal("15000000"),
            expense_3m=Decimal("0"),
            net_3m=Decimal("15000000"),
            savings_rate_3m=Decimal("1"),
            negative_months=0,
            total_months=12,
            txn_count=500,
            monthly_income_volatility=Decimal("0"),
            income_coverage=Decimal("5"),
            account_age_months=60,
        )
    )
    for result in (low, high):
        assert MIN_SCORE <= result[0] <= MAX_SCORE
    assert low[0] <= high[0]


def test_risk_level_bands():
    assert risk_level_for_score(720) == "low"
    assert risk_level_for_score(719) == "medium"
    assert risk_level_for_score(660) == "medium"
    assert risk_level_for_score(659) == "high"
    assert risk_level_for_score(580) == "high"
    assert risk_level_for_score(579) == "very_high"
    assert risk_level_for_score(300) == "very_high"


def test_negative_months_penalise_payment_discipline():
    clean = _metrics(
        months_of_history=6,
        month_count_with_income=6,
        income_3m=Decimal("6000000"),
        expense_3m=Decimal("3000000"),
        net_3m=Decimal("3000000"),
        savings_rate_3m=Decimal("0.5"),
        negative_months=0,
        total_months=6,
        txn_count=12,
        income_coverage=Decimal("1"),
    )
    stressed = _metrics(
        months_of_history=6,
        month_count_with_income=6,
        income_3m=Decimal("6000000"),
        expense_3m=Decimal("7000000"),
        net_3m=Decimal("-1000000"),
        savings_rate_3m=Decimal("-0.17"),
        negative_months=6,
        total_months=6,
        txn_count=12,
        income_coverage=Decimal("1"),
    )
    clean_score, _, _ = evaluate(clean, lang="en")
    stressed_score, _, stressed_points = evaluate(stressed, lang="en")
    assert clean_score > stressed_score
    assert any("Spending exceeded income" in point for point in stressed_points)


def test_missing_income_data_is_neutral_low():
    no_income = _metrics(txn_count=12, months_of_history=3, total_months=3)
    score, risk, points = evaluate(no_income)
    assert score > MIN_SCORE  # profile factors still contribute
    assert risk in {"high", "very_high"}


# ---------------------------------------------------------------------------
# Seventh factor: savings goals (Credit Builder)
# ---------------------------------------------------------------------------


def _goal_metrics(**overrides) -> dict:
    """Base metrics with the Credit Builder inputs enabled."""
    return _metrics(
        months_of_history=6,
        month_count_with_income=6,
        income_3m=Decimal("9000000"),
        expense_3m=Decimal("4500000"),
        net_3m=Decimal("4500000"),
        savings_rate_3m=Decimal("0.5"),
        negative_months=0,
        total_months=6,
        txn_count=24,
        income_coverage=Decimal("1"),
        **overrides,
    )


def test_savings_goals_factor_is_neutral_without_goals():
    from app.services.credit_score_service import savings_goals_score

    assert savings_goals_score(_metrics()) == 50  # never penalises


def test_savings_goals_factor_rewards_progress_and_completion():
    from app.services.credit_score_service import savings_goals_score

    base = _metrics()
    early = savings_goals_score(
        {**base, "savings_goals_count": 1, "savings_goals_avg_progress": Decimal("0.4")}
    )
    mid = savings_goals_score(
        {**base, "savings_goals_count": 1, "savings_goals_avg_progress": Decimal("0.6")}
    )
    completed = savings_goals_score(
        {
            **base,
            "savings_goals_count": 2,
            "savings_goals_avg_progress": Decimal("1.0"),
            "savings_goals_completed": 1,
        }
    )

    assert 40 <= early < mid < completed <= 100
    assert completed == 100


def test_savings_goals_raise_the_overall_score():
    without = evaluate(_goal_metrics(), lang="en")
    with_goals = evaluate(
        _goal_metrics(
            savings_goals_count=2,
            savings_goals_avg_progress=Decimal("1.0"),
            savings_goals_completed=1,
        ),
        lang="en",
    )

    assert with_goals[0] > without[0]
    assert any("savings goal" in point.lower() for point in with_goals[2])

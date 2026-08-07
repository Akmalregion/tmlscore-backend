"""Unit tests for the score factor breakdown and the what-if simulator.

These are pure tests (no database): they exercise
``build_factor_breakdown()``, ``factor_status()``, ``apply_adjustments()`` and
``simulate_score_adjustments()`` from ``app.services.credit_score_service``
with synthetic metrics, mirroring the style of the Step 8 engine tests.
"""

from decimal import Decimal

from app.services.credit_score_service import (
    FACTOR_ORDER,
    MIN_SCORE,
    TARGETS,
    WEIGHTS,
    apply_adjustments,
    build_factor_breakdown,
    evaluate,
    factor_status,
    simulate_score_adjustments,
)

VALID_STATUSES = {"ideal", "good", "fair", "poor"}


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


def _solid_profile() -> dict:
    """A realistically healthy profile (good income, savings, history)."""
    return _metrics(
        months_of_history=3,
        total_months=3,
        month_count_with_income=3,
        income_3m=Decimal("15000000"),
        expense_3m=Decimal("9000000"),
        net_3m=Decimal("6000000"),
        savings_rate_3m=Decimal("0.4"),
        negative_months=0,
        txn_count=40,
        monthly_income_volatility=None,
        declared_monthly_income=Decimal("5000000"),
        income_coverage=Decimal("1.0"),
        account_age_months=10,
        employment_status="employed",
    )


def test_factor_status_thresholds():
    assert factor_status(90) == "ideal"
    assert factor_status(85) == "ideal"
    assert factor_status(75) == "good"
    assert factor_status(55) == "fair"
    assert factor_status(50) == "fair"
    assert factor_status(30) == "poor"


def test_build_factor_breakdown_matches_evaluate():
    metrics = _solid_profile()
    breakdown = build_factor_breakdown(metrics)
    score, risk_level, _ = evaluate(metrics)

    assert breakdown["score"] == score
    assert breakdown["risk_level"] == risk_level
    assert len(breakdown["factors"]) == len(FACTOR_ORDER)
    assert {f["key"] for f in breakdown["factors"]} == set(FACTOR_ORDER)
    assert set(WEIGHTS) == set(FACTOR_ORDER)

    for f in breakdown["factors"]:
        assert 0 <= f["subscore"] <= 100
        assert f["status"] in VALID_STATUSES
        assert f["target_subscore"] == TARGETS[f["key"]]
        assert f["improvement_potential"] >= 0
        assert 0 < f["weight"] <= 1

    # The per-factor contributions should reconstruct the score (approx).
    total = sum(f["points_contribution"] for f in breakdown["factors"])
    assert abs(total - (score - MIN_SCORE)) <= 6


def test_apply_adjustments_recomputes_derived_metrics():
    metrics = _metrics(
        income_3m=Decimal("9000000"),
        expense_3m=Decimal("9000000"),
        savings_rate_3m=Decimal("0"),
        income_coverage=Decimal("1.0"),
        declared_monthly_income=Decimal("3000000"),
    )
    m = apply_adjustments(metrics, expense_change=-0.5)
    assert m["expense_3m"] == Decimal("4500000")
    assert m["savings_rate_3m"] == Decimal("0.5")
    assert m["income_coverage"] == Decimal("1.0")
    # The original metrics are not mutated.
    assert metrics["expense_3m"] == Decimal("9000000")


def test_apply_adjustments_increases_history():
    metrics = _metrics(months_of_history=2, total_months=2, txn_count=10)
    m = apply_adjustments(metrics, history_months=6)
    assert m["months_of_history"] == 8
    assert m["total_months"] == 8
    assert m["txn_count"] == 10


def test_simulate_baseline_is_unchanged():
    metrics = _solid_profile()
    sim = simulate_score_adjustments(metrics)
    assert sim["current_score"] == sim["simulated_score"]
    assert sim["estimated_change"] == 0
    assert sim["current_risk_level"] == sim["simulated_risk_level"]
    for f in sim["factors"]:
        assert f["delta"] == 0


def test_simulate_reducing_expense_raises_score():
    metrics = _metrics(
        months_of_history=2,
        total_months=2,
        month_count_with_income=2,
        income_3m=Decimal("9000000"),
        expense_3m=Decimal("12000000"),
        net_3m=Decimal("-3000000"),
        savings_rate_3m=Decimal("-0.333333"),
        negative_months=2,
        txn_count=30,
        declared_monthly_income=Decimal("3000000"),
        income_coverage=Decimal("1.0"),
        account_age_months=4,
        employment_status="employed",
    )
    base_score, _, _ = evaluate(metrics)

    sim = simulate_score_adjustments(metrics, expense_change=-0.3)
    assert sim["current_score"] == base_score
    assert sim["simulated_score"] > base_score
    assert sim["estimated_change"] == sim["simulated_score"] - base_score
    # Spending is now within income, so the overspending months resolve.
    payment = next(f for f in sim["factors"] if f["key"] == "payment_discipline")
    assert payment["simulated_subscore"] > payment["current_subscore"]
    savings = next(f for f in sim["factors"] if f["key"] == "savings_discipline")
    assert savings["simulated_subscore"] > savings["current_subscore"]


def test_simulate_history_months_raises_data_depth():
    metrics = _metrics(months_of_history=2, total_months=2, txn_count=10)
    sim = simulate_score_adjustments(metrics, history_months=6)
    data = next(f for f in sim["factors"] if f["key"] == "data_depth")
    assert data["simulated_subscore"] > data["current_subscore"]
    assert sim["simulated_score"] >= sim["current_score"]


def test_simulate_savings_rate_override():
    metrics = _metrics(
        income_3m=Decimal("9000000"),
        expense_3m=Decimal("9000000"),
        savings_rate_3m=Decimal("0"),
        income_coverage=Decimal("1.0"),
        declared_monthly_income=Decimal("3000000"),
        month_count_with_income=2,
    )
    sim = simulate_score_adjustments(metrics, savings_rate_pct=25)
    savings = next(f for f in sim["factors"] if f["key"] == "savings_discipline")
    assert savings["simulated_subscore"] == 90  # rate >= 0.2 maps to 90
    assert sim["simulated_score"] >= sim["current_score"]


def test_simulate_never_lowers_with_improving_inputs():
    metrics = _metrics(
        months_of_history=2,
        total_months=3,
        negative_months=1,
        month_count_with_income=2,
        income_3m=Decimal("9000000"),
        expense_3m=Decimal("10000000"),
        net_3m=Decimal("-1000000"),
        savings_rate_3m=Decimal("-0.111111"),
        income_coverage=Decimal("1.0"),
        declared_monthly_income=Decimal("3000000"),
        txn_count=20,
        account_age_months=3,
        employment_status="employed",
    )
    sim = simulate_score_adjustments(
        metrics, expense_change=-0.4, income_change=0.1, history_months=6
    )
    assert sim["simulated_score"] >= sim["current_score"]

"""Unit tests for the Card Management AI engine (pure functions).

The card-health scoring and insight generation are deterministic and free of
database access, so they are tested directly — mirroring how the credit-score
engine is tested. The CardCreate schema's security-sensitive ``last4`` rule is
also pinned here.
"""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.card import CardCreate
from app.services.card_service import (
    _pct_change,
    build_card_insights,
    compute_card_health,
    health_band_for_score,
)

Z = Decimal("0")
D = Decimal


def _insight_keys(insights):
    return {i["key"] for i in insights}


# ---------------------------------------------------------------------------
# Health bands
# ---------------------------------------------------------------------------


def test_health_band_boundaries():
    assert health_band_for_score(85) == ("excellent", "A'lo")
    assert health_band_for_score(100) == ("excellent", "A'lo")
    assert health_band_for_score(84) == ("good", "Yaxshi")
    assert health_band_for_score(70) == ("good", "Yaxshi")
    assert health_band_for_score(69) == ("average", "O'rtacha")
    assert health_band_for_score(55) == ("average", "O'rtacha")
    assert health_band_for_score(54) == ("needs_improvement", "Yaxshilash kerak")
    assert health_band_for_score(0) == ("needs_improvement", "Yaxshilash kerak")


# ---------------------------------------------------------------------------
# Card health score
# ---------------------------------------------------------------------------


def _excellent_metrics():
    """A healthy card: regular income, low spending, positive savings."""
    return {
        "months": 6,
        "months_with_income": 6,
        "months_with_activity": 6,
        "negative_months": 0,
        "income": D("6000000"),
        "expense": D("2000000"),  # ratio 0.33 -> spending_behavior 100
        "savings_rate": D("0.66"),
        "current_month_spending": D("250000"),
        "current_month_limit": D("1000000"),  # utilisation 0.25 -> 100
    }


def test_health_score_excellent_card():
    result = compute_card_health(_excellent_metrics())
    assert result["band"] == "excellent"
    assert result["score"] >= 85
    assert len(result["factors"]) == 6
    keys = [f["key"] for f in result["factors"]]
    assert keys == [
        "income_stability",
        "spending_behavior",
        "budget_discipline",
        "debt_ratio",
        "savings_rate",
        "payment_consistency",
    ]
    # Every factor of a genuinely healthy card scores high.
    assert all(f["value"] >= 80 for f in result["factors"])


def test_health_score_poor_card():
    metrics = {
        "months": 6,
        "months_with_income": 1,  # weak income stability
        "months_with_activity": 2,  # sparse activity
        "negative_months": 4,  # mostly overspent
        "income": D("1000000"),
        "expense": D("2000000"),  # ratio 2.0 -> spending_behavior 30
        "savings_rate": D("-1.0"),
        "current_month_spending": D("1200000"),
        "current_month_limit": D("1000000"),  # over limit -> 25
    }
    result = compute_card_health(metrics)
    assert result["band"] == "needs_improvement"
    assert result["score"] < 55
    assert result["score"] >= 0


def test_health_score_no_limit_is_neutral():
    metrics = _excellent_metrics()
    metrics["current_month_limit"] = None
    result = compute_card_health(metrics)
    # Budget discipline degrades to a neutral 60 but the card stays excellent.
    factor = next(f for f in result["factors"] if f["key"] == "budget_discipline")
    assert factor["value"] == 60
    assert factor["status"] == "good"


def test_health_score_empty_history_is_needs_improvement():
    result = compute_card_health({})
    # Neutral factors (no limit -> 60, unknown savings -> 40) still add up to a
    # low score, and the band must reflect that.
    assert result["score"] < 55
    assert result["band"] == "needs_improvement"


# ---------------------------------------------------------------------------
# Insights
# ---------------------------------------------------------------------------


def _base_insight_data(**overrides):
    data = {
        "balance": D("500000"),
        "monthly_spending": D("1000000"),
        "monthly_income": D("3000000"),
        "monthly_limit": None,
        "daily_limit": None,
        "today_spending": Z,
        "current_month_categories": [],
        "previous_month_categories": [],
        "largest_transaction": None,
        "savings_rate_current": D("0.5"),
        "savings_rate_previous": D("0.4"),
        "recurring_merchants": [],
        "salary_received": False,
    }
    data.update(overrides)
    return data


def test_insight_category_spike_reports_percentage():
    insights = build_card_insights(
        _base_insight_data(
            current_month_categories=[{"name": "Food", "amount": D("1240000")}],
            previous_month_categories=[{"name": "Food", "amount": D("1000000")}],
            monthly_spending=D("1240000"),
        )
    )
    spike = next(i for i in insights if i["key"] == "category_spike")
    assert spike["kind"] == "warning"
    assert "Food" in spike["title"]
    assert "24" in spike["description"]  # +24% month over month
    assert spike["metric"] == D("24.00")


def test_insight_transport_increase():
    insights = build_card_insights(
        _base_insight_data(
            current_month_categories=[
                {"name": "Food", "amount": D("300000")},
                {"name": "Transport", "amount": D("600000")},
            ],
            previous_month_categories=[
                {"name": "Food", "amount": D("250000")},
                {"name": "Transport", "amount": D("300000")},  # +100%
            ],
            monthly_spending=D("900000"),
        )
    )
    assert "transport_increase" in _insight_keys(insights)


def test_insight_savings_increase():
    insights = build_card_insights(_base_insight_data())
    assert "savings_increase" in _insight_keys(insights)
    savings = next(i for i in insights if i["key"] == "savings_increase")
    assert savings["kind"] == "positive"


def test_insight_no_savings_increase_when_flat():
    insights = build_card_insights(
        _base_insight_data(
            savings_rate_current=D("0.4"),
            savings_rate_previous=D("0.4"),
        )
    )
    assert "savings_increase" not in _insight_keys(insights)


def test_insight_budget_exceeded():
    insights = build_card_insights(
        _base_insight_data(
            monthly_limit=D("1000000"),
            monthly_spending=D("1200000"),
        )
    )
    exceeded = next(i for i in insights if i["key"] == "budget_exceeded")
    assert exceeded["kind"] == "negative"
    assert exceeded["metric"] == D("200000")


def test_insight_budget_approaching():
    insights = build_card_insights(
        _base_insight_data(
            monthly_limit=D("1000000"),
            monthly_spending=D("850000"),
        )
    )
    assert "budget_approaching" in _insight_keys(insights)


def test_insight_large_transaction():
    insights = build_card_insights(
        _base_insight_data(
            monthly_spending=D("1000000"),
            largest_transaction={"amount": D("500000"), "merchant_name": "Apple"},
        )
    )
    large = next(i for i in insights if i["key"] == "large_transaction")
    assert "Apple" in large["description"]
    assert "50" in large["description"]  # 50% of the monthly spend


def test_insight_salary_received():
    insights = build_card_insights(_base_insight_data(salary_received=True))
    assert "salary_received" in _insight_keys(insights)


def test_insight_subscription_detected():
    insights = build_card_insights(
        _base_insight_data(
            recurring_merchants=[{"merchant_name": "Netflix", "count": 3}],
        )
    )
    sub = next(i for i in insights if i["key"] == "subscription")
    assert "Netflix" in sub["description"]
    assert "3" in sub["description"]


def test_insight_score_improvement_tip_for_low_savings():
    insights = build_card_insights(
        _base_insight_data(
            monthly_income=D("3000000"),
            savings_rate_current=D("0.05"),
        )
    )
    assert "score_improvement_tip" in _insight_keys(insights)


def test_insight_category_concentration():
    insights = build_card_insights(
        _base_insight_data(
            monthly_spending=D("1000000"),
            current_month_categories=[{"name": "Shopping", "amount": D("700000")}],
        )
    )
    conc = next(i for i in insights if i["key"] == "category_concentration")
    assert "70" in conc["description"]


def test_insight_positive_balance():
    insights = build_card_insights(_base_insight_data(balance=D("100000")))
    assert "positive_balance" in _insight_keys(insights)


def test_insights_are_deduplicated_by_key():
    insights = build_card_insights(
        _base_insight_data(
            current_month_categories=[{"name": "Food", "amount": D("100000")}],
            previous_month_categories=[{"name": "Food", "amount": D("10000")}],
        )
    )
    assert len(_insight_keys(insights)) == len(insights)


# ---------------------------------------------------------------------------
# Helpers / schema
# ---------------------------------------------------------------------------


def test_pct_change():
    assert _pct_change(D("125"), D("100")) == D("25.00")
    assert _pct_change(D("80"), D("100")) == D("-20.00")
    assert _pct_change(D("50"), Z) is None


def test_card_create_rejects_non_four_digit_last4():
    with pytest.raises(ValidationError):
        CardCreate(last4="123")
    with pytest.raises(ValidationError):
        CardCreate(last4="12ab")
    with pytest.raises(ValidationError):
        CardCreate(last4="12345")


def test_card_create_accepts_valid_last4():
    card = CardCreate(last4="4321", card_type="debit")
    assert card.last4 == "4321"
    assert card.is_default is False
    assert card.adopt_unlinked is False



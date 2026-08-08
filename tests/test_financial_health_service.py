"""Unit tests for the Phase 3 financial-health assessor (no database).

``assess_health()`` is pure: these tests feed synthetic inputs straight in, so
every pillar classification and the overall score are fully deterministic.
"""

from decimal import Decimal

from app.services.financial_health_service import assess_health

PILLAR_KEYS = {"liquidity", "leverage", "savings_discipline", "score_standing", "data_quality"}
STATUSES = {"good", "attention", "weak"}


def _health(**overrides) -> dict:
    base = dict(
        income_3m=Decimal("15000000"),
        expense_3m=Decimal("9000000"),
        total_liabilities=Decimal("0"),
        savings_rate_3m=Decimal("0.30"),
        savings_goals_count=1,
        savings_goals_avg_progress=Decimal("0.5"),
        txn_count=60,
        months_of_history=8,
        score=780,
        risk_level="low",
        lang="uz",
    )
    base.update(overrides)
    return assess_health(**base)


def test_report_always_has_five_pillars_and_overall():
    h = _health()
    assert {p["key"] for p in h["pillars"]} == PILLAR_KEYS
    assert h["overall"]["status"] in STATUSES
    assert 0 <= h["overall"]["score"] <= 100
    assert h["overall"]["summary"]
    assert all(p["link"] for p in h["pillars"])


def test_empty_user_report_is_honest():
    h = _health(
        income_3m=Decimal("0"),
        expense_3m=Decimal("0"),
        total_liabilities=Decimal("0"),
        savings_rate_3m=None,
        savings_goals_count=0,
        savings_goals_avg_progress=None,
        txn_count=0,
        months_of_history=0,
        score=None,
        risk_level=None,
    )
    by_key = {p["key"]: p for p in h["pillars"]}
    assert by_key["score_standing"]["status"] == "attention"
    assert "hisoblanmagan" in by_key["score_standing"]["value"].lower()
    assert by_key["data_quality"]["status"] == "weak"
    assert "yetarli emas" in h["overall"]["summary"]


def test_healthy_user_all_good():
    h = _health()
    by_key = {p["key"]: p for p in h["pillars"]}
    assert by_key["liquidity"]["status"] == "good"
    assert by_key["leverage"]["status"] == "good"
    assert by_key["savings_discipline"]["status"] == "good"
    assert by_key["score_standing"]["status"] == "good"
    assert by_key["data_quality"]["status"] == "good"
    assert h["overall"]["status"] == "good"
    assert h["overall"]["score"] >= 80


def test_high_debt_user_leverage_weak():
    # Outstanding liabilities ≈ one full year of observed income → DTI ~100%.
    h = _health(total_liabilities=Decimal("60000000"), income_3m=Decimal("15000000"))
    leverage = next(p for p in h["pillars"] if p["key"] == "leverage")
    assert leverage["status"] == "weak"
    assert leverage["value"].endswith("%")


def test_overspending_user_liquidity_and_savings_weak():
    h = _health(expense_3m=Decimal("20000000"), savings_rate_3m=Decimal("-0.3"))
    by_key = {p["key"]: p for p in h["pillars"]}
    assert by_key["liquidity"]["status"] == "weak"
    assert by_key["savings_discipline"]["status"] == "weak"


def test_high_risk_score_standing_weak():
    h = _health(score=380, risk_level="very_high")
    by_key = {p["key"]: p for p in h["pillars"]}
    assert by_key["score_standing"]["status"] == "weak"


def test_moderate_dti_is_attention():
    # DTI 40% → attention band.
    h = _health(
        income_3m=Decimal("15000000"),
        total_liabilities=Decimal("24000000"),
    )
    leverage = next(p for p in h["pillars"] if p["key"] == "leverage")
    assert leverage["status"] == "attention"


def test_localized_status_labels():
    h = _health(lang="ru")
    assert h["lang"] == "ru"
    assert h["overall"]["status_label"]
    assert all(p["status_label"] for p in h["pillars"])
    h2 = _health(lang="en")
    assert h2["lang"] == "en"
    assert h2["overall"]["status_label"]


def test_overall_carries_five_level_band():
    h = _health()
    assert h["overall"]["band"] in {
        "excellent",
        "good",
        "fair",
        "needs_attention",
        "critical",
    }
    assert h["overall"]["band_label"]


def test_health_band_maps_from_score_thresholds():
    from app.services.financial_health_service import health_band

    assert health_band(95) == "excellent"
    assert health_band(80) == "excellent"
    assert health_band(79) == "good"
    assert health_band(65) == "good"
    assert health_band(64) == "fair"
    assert health_band(50) == "fair"
    assert health_band(49) == "needs_attention"
    assert health_band(35) == "needs_attention"
    assert health_band(34) == "critical"
    assert health_band(0) == "critical"


"""Unit tests for Phase 3 score explainability helpers (no database).

Exercises ``build_score_summary``, ``rank_factors_weakest_first``,
``build_checklist`` and the extended ``build_factor_breakdown`` output keys
with synthetic metrics/factors, so the "why is my score X" rendering is fully
deterministic.
"""

from decimal import Decimal

from app.services.credit_score_service import (
    build_checklist,
    build_factor_breakdown,
    build_score_summary,
    rank_factors_weakest_first,
)


def _metrics(**overrides) -> dict:
    base = {
        "months_of_history": 6,
        "month_count_with_income": 6,
        "income_3m": Decimal("15000000"),
        "expense_3m": Decimal("9000000"),
        "net_3m": Decimal("6000000"),
        "savings_rate_3m": Decimal("0.30"),
        "negative_months": 0,
        "total_months": 6,
        "txn_count": 60,
        "monthly_income_volatility": Decimal("0.1"),
        "declared_monthly_income": Decimal("5000000"),
        "income_coverage": Decimal("1.0"),
        "account_age_months": 12,
        "employment_status": "employed",
        "savings_goals_count": 1,
        "savings_goals_completed": 0,
        "savings_goals_avg_progress": Decimal("0.5"),
    }
    base.update(overrides)
    return base


def _factor(key, sub, potential, status) -> dict:
    return {
        "key": key,
        "label": key.upper(),
        "description": "",
        "tip": f"tip for {key}",
        "subscore": sub,
        "weight": 0.14,
        "status": status,
        "points_contribution": 0,
        "target_subscore": 80,
        "improvement_potential": potential,
    }


# ---------------------------------------------------------------------------
# build_factor_breakdown / build_score_summary
# ---------------------------------------------------------------------------


def test_build_factor_breakdown_has_phase3_keys():
    metrics = _metrics()
    data = build_factor_breakdown(metrics)
    assert "summary" in data and isinstance(data["summary"], str) and data["summary"]
    assert "checklist" in data
    assert "weakest_to_strongest" in data
    assert data["weakest_to_strongest"] == [
        f["key"] for f in sorted(data["factors"], key=lambda f: f["subscore"])
    ]


def test_summary_no_data_message_in_all_langs():
    metrics = _metrics(
        txn_count=0,
        income_3m=Decimal("0"),
        expense_3m=Decimal("0"),
        net_3m=Decimal("0"),
        savings_rate_3m=None,
        month_count_with_income=0,
        months_of_history=0,
        total_months=0,
        savings_goals_count=0,
        savings_goals_avg_progress=None,
    )
    data = build_factor_breakdown(metrics)
    assert "hali shakllanmagan" in data["summary"]
    ru = build_score_summary(metrics, data["factors"], data["score"], data["risk_level"], lang="ru")
    en = build_score_summary(metrics, data["factors"], data["score"], data["risk_level"], lang="en")
    assert "Балл пока не сформирован" in ru
    assert "not formed yet" in en


def test_summary_mentions_score_and_strongest_factor():
    metrics = _metrics()
    data = build_factor_breakdown(metrics)
    assert str(data["score"]) in data["summary"]
    strongest = max(data["factors"], key=lambda f: f["subscore"])
    assert strongest["label"] in data["summary"]


def test_summary_falls_back_to_uz_for_unknown_lang():
    metrics = _metrics()
    data = build_factor_breakdown(metrics, lang="xx")
    assert "Ballingiz" in data["summary"]


def test_checklist_integrated_with_real_breakdown():
    # Weak transaction profile -> several fair/poor factors end up on the list.
    metrics = _metrics(
        txn_count=4,
        months_of_history=1,
        total_months=1,
        month_count_with_income=0,
        income_3m=Decimal("0"),
        expense_3m=Decimal("500000"),
        net_3m=Decimal("-500000"),
        savings_rate_3m=None,
        savings_goals_count=0,
        savings_goals_avg_progress=None,
    )
    data = build_factor_breakdown(metrics)
    assert data["checklist"]
    potentials = [i["improvement_potential"] for i in data["checklist"]]
    assert potentials == sorted(potentials, reverse=True)


# ---------------------------------------------------------------------------
# build_checklist / rank_factors_weakest_first (pure)
# ---------------------------------------------------------------------------


def test_checklist_only_weak_factors_sorted_by_potential():
    factors = [
        _factor("a", 60, 20, "fair"),
        _factor("b", 30, 50, "poor"),
        _factor("c", 90, 0, "ideal"),
        _factor("d", 75, 5, "good"),
    ]
    items = build_checklist(factors)
    assert [i["factor_key"] for i in items] == ["b", "a"]
    assert items[0]["improvement_potential"] == 50
    assert items[0]["tip"]
    assert items[0]["label"]


def test_checklist_empty_when_all_factors_healthy():
    factors = [_factor("a", 90, 0, "good"), _factor("b", 95, 0, "ideal")]
    assert build_checklist(factors) == []


def test_ranking_weakest_first():
    factors = [
        _factor("a", 70, 10, "fair"),
        _factor("b", 40, 60, "poor"),
        _factor("c", 95, 0, "ideal"),
    ]
    assert rank_factors_weakest_first(factors) == ["b", "a", "c"]

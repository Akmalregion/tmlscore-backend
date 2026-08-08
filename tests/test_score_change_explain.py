"""Unit tests for the score change-explanation helper (no database).

``explain_score_change`` is pure: these tests cover every honesty edge case —
no snapshots, no previous snapshot, unchanged score, model-version mismatch,
missing factor breakdown, and real up/down moves with factors present. The
golden rule is that the helper never fabricates a reason: whenever attribution
is impossible, ``reason_available`` is ``False`` and the text explicitly says
"Reason unavailable".
"""

from datetime import date

from app.services.credit_score_service import explain_score_change


def _factors(sub_scores: dict) -> list[dict]:
    """Minimal factor-breakdown entries in the engine's shape."""
    return [
        {
            "key": key,
            "label": key.replace("_", " "),
            "description": "d",
            "tip": "t",
            "subscore": sub,
            "weight": 1.0,
            "status": "ok" if sub >= 70 else "attention",
            "points_contribution": sub,
            "target_subscore": 90,
            "improvement_potential": max(0, 90 - sub),
        }
        for key, sub in sub_scores.items()
    ]


def test_no_snapshots_means_reason_unavailable():
    r = explain_score_change(previous_score=None, current_score=None, lang="en")
    assert r["has_score"] is False
    assert r["direction"] == "none"
    assert r["reason_available"] is False
    assert "Reason unavailable" in r["explanation"]
    assert r["drivers"] == []


def test_no_previous_snapshot_is_reason_unavailable():
    r = explain_score_change(previous_score=None, current_score=620, lang="en")
    assert r["has_score"] is True
    assert r["previous_score"] is None
    assert r["current_score"] == 620
    assert r["delta"] is None
    assert r["reason_available"] is False
    assert "Reason unavailable" in r["explanation"]


def test_unchanged_score_is_honest_without_reason():
    r = explain_score_change(previous_score=650, current_score=650, lang="uz")
    assert r["delta"] == 0
    assert r["direction"] == "unchanged"
    assert r["reason_available"] is False
    assert "o'zgarmadi" in r["explanation"]


def test_model_version_mismatch_is_reason_unavailable():
    r = explain_score_change(
        previous_score=600,
        current_score=630,
        previous_model="rule-v1",
        current_model="rule-v2",
        current_factors=_factors({"income_stability": 80}),
        lang="en",
    )
    assert r["delta"] == 30
    assert r["direction"] == "up"
    assert r["reason_available"] is False
    assert "Reason unavailable" in r["explanation"]
    assert r["drivers"] == []


def test_missing_factor_breakdown_is_reason_unavailable():
    r = explain_score_change(
        previous_score=600,
        current_score=630,
        previous_model="rule-v1",
        current_model="rule-v1",
        current_factors=None,
        lang="en",
    )
    assert r["delta"] == 30
    assert r["reason_available"] is False
    assert "Reason unavailable" in r["explanation"]


def test_up_move_with_factors_is_attributed_and_drivers_ranked():
    factors = _factors({"income_stability": 82, "savings_discipline": 64})
    r = explain_score_change(
        previous_score=600,
        current_score=648,
        previous_model="rule-v1",
        current_model="rule-v1",
        current_factors=factors,
        lang="uz",
    )
    assert r["delta"] == 48
    assert r["direction"] == "up"
    assert r["reason_available"] is True
    assert "+48" in r["explanation"]
    # drivers are current factor sub-scores ranked weakest -> strongest
    assert [d["key"] for d in r["drivers"]] == [
        "savings_discipline",
        "income_stability",
    ]


def test_down_move_with_factors_is_attributed():
    factors = _factors({"income_stability": 82, "savings_discipline": 64})
    r = explain_score_change(
        previous_score=648,
        current_score=600,
        previous_model="rule-v1",
        current_model="rule-v1",
        current_factors=factors,
        lang="uz",
    )
    assert r["delta"] == -48
    assert r["direction"] == "down"
    assert r["reason_available"] is True
    assert "tushdi" in r["explanation"]


def test_score_date_and_model_version_are_passed_through():
    r = explain_score_change(
        previous_score=600,
        current_score=648,
        previous_model="rule-v1",
        current_model="rule-v1",
        current_factors=_factors({"income_stability": 80}),
        score_date=date(2026, 8, 8),
        lang="en",
    )
    assert r["score_date"] == date(2026, 8, 8)
    assert r["model_version"] == "rule-v1"


def test_unknown_lang_falls_back_to_uz():
    r = explain_score_change(
        previous_score=600,
        current_score=648,
        previous_model="rule-v1",
        current_model="rule-v1",
        current_factors=_factors({"income_stability": 80}),
        lang="xx",
    )
    assert r["reason_available"] is True
    assert "+48" in r["explanation"]

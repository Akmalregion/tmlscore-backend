"""Unit tests for the Approval Odds (P1 #5) pure estimator.

``estimate_approval_odds`` is deterministic and free of database access, so it
is tested directly: bounds, grades, monotonicity and the factor breakdown.
"""

from decimal import Decimal

from app.services.loan_service import estimate_approval_odds

D = Decimal

BASE_KWARGS = {
    "monthly_income": D("5000000"),
    "monthly_debt_payment": D("500000"),
    "history_months": 6,
}


def _estimate(**overrides):
    kwargs = {**BASE_KWARGS, **overrides}
    return estimate_approval_odds(**kwargs)


def test_excellent_profile_scores_high():
    result = _estimate(score=780, monthly_income=D("15000000"))
    assert result["probability"] >= 70
    assert result["grade"] == "high"
    assert result["label"] == "Yuqori"


def test_poor_profile_scores_low():
    result = _estimate(score=420, monthly_income=D("1500000"))
    assert result["probability"] < 40
    assert result["grade"] == "low"
    assert result["label"] == "Past"


def test_probability_is_clamped_to_bounds():
    result = _estimate(score=850, monthly_income=D("50000000"), monthly_debt_payment=D("0"))
    assert result["probability"] == 100
    result = _estimate(score=300, monthly_income=D("0"))
    assert result["probability"] == 0


def test_higher_score_never_lowers_probability():
    low = _estimate(score=500)["probability"]
    high = _estimate(score=720)["probability"]
    assert high >= low


def test_missing_score_uses_neutral_base():
    result = _estimate(score=None)
    assert result["score"] is None
    assert 0 <= result["probability"] <= 100
    factor = next(f for f in result["factors"] if f["key"] == "score_level")
    assert factor["status"] == "neutral"


def test_high_debt_burden_drags_probability_down():
    light = _estimate(score=650, monthly_debt_payment=D("200000"))
    heavy = _estimate(score=650, monthly_debt_payment=D("4000000"))
    assert heavy["probability"] < light["probability"]


def test_factor_keys_and_dti_present():
    result = _estimate(score=650, monthly_income=D("4000000"))
    keys = {f["key"] for f in result["factors"]}
    assert keys == {"score_level", "debt_to_income", "income_level", "data_depth"}
    assert result["debt_to_income_ratio"] is not None
    assert all(f["impact"] in ("positive", "negative", "neutral") for f in result["factors"])
    assert result["reasons"]
    assert result["next_steps"]


def test_no_income_reports_poor_dti_factor():
    result = _estimate(score=650, monthly_income=D("0"))
    factor = next(f for f in result["factors"] if f["key"] == "debt_to_income")
    assert factor["status"] == "poor"
    assert result["debt_to_income_ratio"] is None


def test_shariah_candidate_flag_is_informational_only():
    # Phase 3.3 / Phase 4: the financing-readiness facade reports riba-free
    # (halal) candidacy as informational only — never an approval, fatwa or
    # bank decision. The flag is present in both riba-clean and riba-exposed
    # profiles, with an honest per-language note.
    clean = _estimate(score=650, monthly_income=D("5000000"))
    assert clean["is_halal_candidate"] is True
    assert clean["halal_note"]
    riba = _estimate(score=650, monthly_income=D("5000000"), riba_exposure=True)
    assert riba["is_halal_candidate"] is False
    assert riba["halal_note"]

"""Unit tests for the Shariah compliance rules (Phase 4).

``classify_text``, ``riba_exposure``, ``compliance_score`` and
``compliance_label`` are pure (no database), so they are tested directly with
lightweight objects instead of SQLAlchemy rows.
"""

from decimal import Decimal
from types import SimpleNamespace

from app.services.shariah_rules import (
    BANNED_KEYWORDS,
    HALAL_KEYWORDS,
    classify_text,
    compliance_label,
    compliance_score,
    riba_exposure,
)


def _loan(status="active", interest_rate=Decimal("18.0")):
    return SimpleNamespace(status=status, interest_rate=interest_rate)


def test_banned_keywords_are_non_empty():
    assert "alcohol" in BANNED_KEYWORDS
    assert "gambling" in BANNED_KEYWORDS
    assert "pork" in BANNED_KEYWORDS


def test_halal_keywords_are_non_empty():
    assert "murabaha" in HALAL_KEYWORDS
    assert "zakat" in HALAL_KEYWORDS


def test_classify_text_detects_haram_keywords():
    assert classify_text("Alkogol do'koni") == "haram"
    assert classify_text("Casino Royale") == "haram"
    assert classify_text("Pork market") == "haram"


def test_classify_text_banned_wins_over_halal():
    # A merchant called "Halal vodka" must still be flagged haram.
    assert classify_text("Halal vodka") == "haram"


def test_classify_text_detects_halal_keywords():
    assert classify_text("Zakat jamg'armasi") == "halal"
    assert classify_text("Murabaha rejasi") == "halal"


def test_classify_text_unknown_for_neutral():
    assert classify_text("Bakaleya") == "unknown"
    assert classify_text(None) == "unknown"
    assert classify_text("") == "unknown"


def test_riba_exposure_true_for_active_interest_loan():
    assert riba_exposure([_loan()]) is True


def test_riba_exposure_false_when_no_interest():
    assert riba_exposure([_loan(interest_rate=Decimal("0"))]) is False
    assert riba_exposure([_loan(status="closed")]) is False
    assert riba_exposure([]) is False


def test_compliance_score_baseline_and_penalties():
    assert compliance_score(
        riba_exposure=False,
        haram_spend_count=0,
        zakat_paid_this_year=False,
        nisab_met=True,
    ) == 60
    # Riba penalty -35.
    assert compliance_score(
        riba_exposure=True,
        haram_spend_count=0,
        zakat_paid_this_year=False,
        nisab_met=True,
    ) == 25
    # Haram spends penalty -20.
    assert compliance_score(
        riba_exposure=False,
        haram_spend_count=3,
        zakat_paid_this_year=False,
        nisab_met=True,
    ) == 40


def test_compliance_score_zakat_bonus_only_when_nisab_met():
    assert compliance_score(
        riba_exposure=False,
        haram_spend_count=0,
        zakat_paid_this_year=True,
        nisab_met=True,
    ) == 75
    # No bonus when nisab is not met.
    assert compliance_score(
        riba_exposure=False,
        haram_spend_count=0,
        zakat_paid_this_year=True,
        nisab_met=False,
    ) == 60


def test_compliance_score_clamped_to_bounds():
    assert compliance_score(
        riba_exposure=True,
        haram_spend_count=10,
        zakat_paid_this_year=False,
        nisab_met=True,
    ) == 5
    assert compliance_score(
        riba_exposure=False,
        haram_spend_count=0,
        zakat_paid_this_year=True,
        nisab_met=True,
    ) == 75


def test_compliance_label_localized():
    assert compliance_label(85, "uz") != ""
    assert compliance_label(60, "ru") != ""
    assert compliance_label(20, "en") != ""
    # Unknown language falls back to uz.
    assert compliance_label(50, "xx") == compliance_label(50, "uz")

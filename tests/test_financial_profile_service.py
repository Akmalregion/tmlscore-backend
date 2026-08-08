"""Unit tests for the financial-profile composer (no database).

``compose_financial_profile`` is a pure function over precomputed snapshots,
so these tests never touch the database — same pattern as the financial-health
``assess_health`` tests. The DB-gathering wrapper (``compute_financial_profile``)
is thin and covered by the PostgreSQL-backed integration module.
"""

from decimal import Decimal

from app.services.financial_profile_service import compose_financial_profile

ZERO = Decimal("0")


def _metrics(**overrides) -> dict:
    """A realistic metrics dict as produced by ``compute_metrics``."""
    base = {
        "months_of_history": 6,
        "month_count_with_income": 3,
        "income_3m": Decimal("9000000"),
        "expense_3m": Decimal("6000000"),
        "net_3m": Decimal("3000000"),
        "savings_rate_3m": Decimal("0.33"),
        "negative_months": 0,
        "total_months": 6,
        "txn_count": 45,
        "monthly_income_volatility": Decimal("0.10"),
        "declared_monthly_income": Decimal("4000000"),
        "income_coverage": Decimal("0.75"),
        "account_age_months": 12,
        "employment_status": "employed",
        "savings_goals_count": 1,
        "savings_goals_completed": 0,
        "savings_goals_avg_progress": Decimal("0.50"),
    }
    base.update(overrides)
    return base


_NET_WORTH = {
    "cash_balance": Decimal("1000000"),
    "savings_balance": Decimal("2000000"),
    "total_assets": Decimal("3000000"),
    "total_liabilities": Decimal("1000000"),
    "net_worth": Decimal("2000000"),
}

_ZAKAT = {
    "gold_price_per_gram": Decimal("1000000"),
    "nisab_grams": 85,
    "nisab_amount": Decimal("85000000"),
    "total_assets": Decimal("3000000"),
    "total_debts": Decimal("1000000"),
    "net_assets": Decimal("2000000"),
    "nisab_met": False,
    "zakat_amount": Decimal("50000.00"),
}


def _profile(**overrides) -> dict:
    """A full profile dict with sensible defaults; override any input."""
    kwargs = {
        "metrics": _metrics(),
        "net_worth": _NET_WORTH,
        "debt_total": Decimal("1000000"),
        "zakat": _ZAKAT,
        "riba_exposure": False,
        "score": 650,
        "risk_level": "medium",
        "model_version": "rule-v1",
        "lang": "uz",
    }
    kwargs.update(overrides)
    return compose_financial_profile(**kwargs)


def test_income_basis_observed_and_dti():
    p = _profile()
    assert p["income"]["basis"] == "observed"
    assert p["income"]["observed_monthly"] == Decimal("3000000")
    # Annual income 36m, debt 1m -> DTI ~0.0278 -> comfortable.
    expected_dti = Decimal("1000000") / Decimal("36000000")
    assert p["debt"]["annual_dti"] == expected_dti
    assert p["debt"]["dti_status"] == "comfortable"
    assert "Keng imkoniyat" in p["debt"]["dti_status_label"]


def test_no_income_yields_no_dti():
    m = _metrics(income_3m=ZERO, expense_3m=ZERO, declared_monthly_income=ZERO)
    p = _profile(metrics=m)
    assert p["income"]["basis"] == "none"
    assert p["income"]["observed_monthly"] == ZERO
    assert p["debt"]["annual_dti"] is None
    assert p["debt"]["dti_status"] == "no_income"
    assert p["debt"]["dti_status_label"] == "Daromad aniqlanmadi — hisoblash mumkin emas"


def test_declared_income_fallback_when_unobserved():
    m = _metrics(income_3m=ZERO, expense_3m=ZERO, declared_monthly_income=Decimal("3000000"))
    p = _profile(metrics=m)
    assert p["income"]["basis"] == "declared"
    assert p["income"]["observed_monthly"] == ZERO
    assert p["debt"]["dti_status"] == "comfortable"


def test_tight_dti_band():
    m = _metrics(income_3m=Decimal("3000000"))
    p = _profile(metrics=m, debt_total=Decimal("7000000"))
    # monthly income 1m -> annual 12m; debt 7m -> DTI 0.583 < 0.60 -> tight.
    assert p["debt"]["dti_status"] == "tight"


def test_on_time_ratio_reflects_negative_months():
    m = _metrics(negative_months=2, total_months=6)
    p = _profile(metrics=m)
    assert p["payment_discipline"]["negative_months"] == 2
    assert p["payment_discipline"]["total_months"] == 6
    assert p["payment_discipline"]["on_time_ratio"] == Decimal("4") / Decimal("6")


def test_on_time_ratio_none_without_history():
    m = _metrics(total_months=0, negative_months=0)
    p = _profile(metrics=m)
    assert p["payment_discipline"]["on_time_ratio"] is None


def test_data_depth_flag_thresholds():
    assert _profile()["data_depth"]["enough_data"] is True
    m = _metrics(months_of_history=2, txn_count=5)
    assert _profile(metrics=m)["data_depth"]["enough_data"] is False
    m = _metrics(months_of_history=6, txn_count=5)
    assert _profile(metrics=m)["data_depth"]["enough_data"] is False


def test_islamic_factors_passthrough():
    p = _profile(riba_exposure=True)
    islam = p["islamic_factors"]
    assert islam["zakat"]["net_assets"] == Decimal("2000000")
    assert islam["zakat"]["zakat_amount"] == Decimal("50000.00")
    assert islam["zakat"]["nisab_met"] is False
    assert islam["zakat"]["nisab_amount"] == Decimal("85000000")
    assert islam["riba_exposure"] is True
    assert "riba" in islam["riba_note"].lower()


def test_no_riba_note_when_clean():
    p = _profile(riba_exposure=False)
    assert p["islamic_factors"]["riba_exposure"] is False
    assert "topilmadi" in p["islamic_factors"]["riba_note"]


def test_expense_share_and_monthly_avg():
    p = _profile()
    assert p["expenses"]["monthly_avg"] == Decimal("2000000")
    assert p["expenses"]["share_of_income"] == Decimal("6000000") / Decimal("9000000")


def test_score_snapshot_mirrors_input():
    p = _profile()
    assert p["score"] == {"score": 650, "risk_level": "medium", "model_version": "rule-v1"}
    empty = _profile(score=None, risk_level=None, model_version=None)
    assert empty["score"] == {"score": None, "risk_level": None, "model_version": None}


def test_net_worth_passthrough():
    p = _profile()
    assert p["net_worth"]["net_worth"] == Decimal("2000000")
    assert p["net_worth"]["total_assets"] == Decimal("3000000")


def test_ru_and_en_labels_are_selected():
    ru = _profile(lang="ru")
    en = _profile(lang="en")
    assert ru["debt"]["dti_status_label"] != en["debt"]["dti_status_label"]
    assert ru["debt"]["dti_status_label"] != ""
    assert en["debt"]["dti_status_label"] != ""


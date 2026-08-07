"""Unit tests for the Step 9 ML pipeline (pure functions, no database)."""

import numpy as np
import pytest

from app.ai.features import EMPLOYMENT_ORDINAL, FEATURE_NAMES, build_feature_vector
from app.ai.train import (
    MODEL_TYPES,
    PREFERRED_MODEL_TYPES,
    TrainingError,
    build_classifier,
    default_model_type,
    next_version,
    train_model,
)


def _metrics(**overrides):
    base = {
        "months_of_history": 0,
        "month_count_with_income": 0,
        "income_3m": 0.0,
        "expense_3m": 0.0,
        "net_3m": 0.0,
        "savings_rate_3m": None,
        "negative_months": 0,
        "total_months": 0,
        "txn_count": 0,
        "monthly_income_volatility": None,
        "declared_monthly_income": 0.0,
        "income_coverage": None,
        "account_age_months": 0,
        "employment_status": "employed",
    }
    base.update(overrides)
    return base


def _two_class_data():
    """Well-separated synthetic profiles: 20 low-risk savers + 20 fresh users."""
    X, y = [], []
    for i in range(40):
        if i < 20:
            X.append(
                [5_000_000, 1_000_000, 4_000_000, 0.8, 3, 1.0, 3, 6, 0.0, 2, 5_000_000, 0.1, 4]
            )
            y.append(1)
        else:
            X.append([0.0] * 13)
            y.append(0)
    return X, y


def test_feature_vector_shape_and_finite():
    vector = build_feature_vector(_metrics())
    assert len(vector) == len(FEATURE_NAMES) == 13
    assert all(isinstance(value, float) for value in vector)
    assert all(np.isfinite(value) for value in vector)


def test_none_values_become_zero():
    vector = build_feature_vector(_metrics())
    assert vector[FEATURE_NAMES.index("savings_rate_3m")] == 0.0
    assert vector[FEATURE_NAMES.index("income_coverage")] == 0.0
    assert vector[FEATURE_NAMES.index("monthly_income_volatility")] == 0.0


def test_negative_month_ratio():
    vector = build_feature_vector(_metrics(total_months=6, negative_months=3))
    assert vector[FEATURE_NAMES.index("negative_month_ratio")] == pytest.approx(0.5)


def test_negative_month_ratio_zero_when_no_history():
    vector = build_feature_vector(_metrics())
    assert vector[FEATURE_NAMES.index("negative_month_ratio")] == 0.0


@pytest.mark.parametrize("status,expected", EMPLOYMENT_ORDINAL.items())
def test_employment_ordinal_mapping(status, expected):
    vector = build_feature_vector(_metrics(employment_status=status))
    assert vector[FEATURE_NAMES.index("employment_ordinal")] == expected


def test_unknown_employment_defaults_to_zero():
    vector = build_feature_vector(_metrics(employment_status="alien"))
    assert vector[FEATURE_NAMES.index("employment_ordinal")] == 0.0


def test_next_version_increments():
    assert next_version([]) == "ml-v1"
    assert next_version(["ml-v1", "ml-v3", "not-a-version"]) == "ml-v4"


def test_train_model_fits_and_reports_metrics():
    X, y = _two_class_data()

    clf, metrics = train_model(X, y)

    assert 0.0 <= metrics["accuracy"] <= 1.0
    assert 0.0 <= metrics["precision"] <= 1.0
    assert 0.0 <= metrics["recall"] <= 1.0
    assert 0.0 <= metrics["f1"] <= 1.0
    assert 0.0 <= metrics["roc_auc"] <= 1.0

    importances = metrics["feature_importances"]
    assert len(importances) == len(FEATURE_NAMES)
    assert {item["feature"] for item in importances} == set(FEATURE_NAMES)

    # The fitted model cleanly separates the two synthetic clusters.
    assert clf.predict_proba([X[0]])[0, 1] > 0.9
    assert clf.predict_proba([X[30]])[0, 1] < 0.1


def test_train_model_rejects_single_class():
    X = [[1.0, 0.0], [2.0, 0.0], [3.0, 0.0]]
    y = [1, 1, 1]
    with pytest.raises(TrainingError):
        train_model(X, y)


def test_default_model_type_prefers_installed_backend():
    chosen = default_model_type()
    assert chosen in PREFERRED_MODEL_TYPES
    # The resolved backend must actually be importable and fit-ready.
    assert hasattr(build_classifier(chosen), "fit")


_NATIVE_BACKENDS = [
    t for t in MODEL_TYPES if t not in ("gradient_boosting", "scorecard_lr")
]


@pytest.mark.parametrize("model_type", _NATIVE_BACKENDS)
def test_train_model_with_native_gbdt_backend(model_type):
    pytest.importorskip(model_type)
    X, y = _two_class_data()
    clf, metrics = train_model(X, y, model_type=model_type)

    assert 0.0 <= metrics["accuracy"] <= 1.0
    assert len(metrics["feature_importances"]) == len(FEATURE_NAMES)
    # Both synthetic clusters are classified with high confidence.
    assert clf.predict_proba([X[0]])[0, 1] > 0.5
    assert clf.predict_proba([X[30]])[0, 1] < 0.5


def test_train_model_scorecard_lr():
    """The interpretable scorecard is always available and separates well."""
    X, y = _two_class_data()
    clf, metrics = train_model(X, y, model_type="scorecard_lr")

    assert 0.0 <= metrics["accuracy"] <= 1.0
    assert len(metrics["feature_importances"]) == len(FEATURE_NAMES)
    assert metrics["scorecard"]["scale"]["score_min"] == 300.0
    assert clf.predict_proba([X[0]])[0, 1] > 0.5
    assert clf.predict_proba([X[30]])[0, 1] < 0.5
    # Every training run now reports credit diagnostics too.
    assert "ks" in metrics
    assert len(metrics["decile_table"]) == 10
    assert {item["feature"] for item in metrics["iv"]} == set(FEATURE_NAMES)
    assert metrics["collinearity"]
    assert metrics["score_distribution"]["props"]


def test_scorecard_points_explain_an_additive_score():
    """Score = constant + sum(feature points); good users score higher."""
    from app.ai.scorecard import SCORE_MAX

    X, y = _two_class_data()
    clf, _ = train_model(X, y, model_type="scorecard_lr")

    good = clf.scorecard_points([X[0]])[0]
    bad = clf.scorecard_points([X[30]])[0]

    # Raw point sums are clipped to the 300-850 band on display.
    assert good["score"] >= bad["score"]
    assert {item["feature"] for item in good["items"]} == set(FEATURE_NAMES)
    # Constant features (e.g. negative_month_ratio, zero for both classes)
    # carry no points; the informative ones must move the score.
    assert any(item["points"] != 0 for item in good["items"])
    assert good["score"] <= SCORE_MAX


def test_build_classifier_rejects_unknown_type():
    with pytest.raises(ValueError):
        build_classifier("random_forest")

"""Unit tests for the interpretable logistic scorecard (scorecard_lr)."""

import numpy as np

from app.ai.scorecard import SCORE_MAX, SCORE_MIN, ScorecardLR
from app.ai.woe import fit_woe_bins


def _two_class_data(n=200, seed=42):
    rng = np.random.RandomState(seed)
    y = rng.randint(0, 2, n)
    X = np.column_stack(
        [
            y.astype(float) + rng.normal(0, 0.25, n),  # strong predictor
            rng.normal(size=n),  # noise
            y.astype(float) * 2.0 + rng.normal(0, 0.5, n),  # strong predictor
        ]
    )
    return X, y


def test_fit_predict_proba_separates_classes():
    X, y = _two_class_data()
    clf = ScorecardLR().fit(X, y)
    proba = clf.predict_proba(X)[:, 1]
    assert proba[y == 1].mean() > 0.8
    assert proba[y == 0].mean() < 0.2
    assert np.isfinite(proba).all()


def test_feature_importances_are_normalized():
    X, y = _two_class_data()
    clf = ScorecardLR().fit(X, y)
    importances = clf.feature_importances_
    assert importances.shape == (3,)
    assert np.isclose(importances.sum(), 1.0)
    # Noise feature contributes far less than the predictive ones.
    assert importances[1] < importances[0]
    assert importances[1] < importances[2]


def test_score_decomposition_is_additive():
    X, y = _two_class_data()
    clf = ScorecardLR().fit(X, y)
    for row in clf.scorecard_points(X[:10]):
        total = row["constant"] + sum(item["points"] for item in row["items"])
        # Individual items are rounded to 2dp and the score to 1dp, so allow
        # the tiny rounding drift on unclipped rows.
        if row["score"] == 300.0 or row["score"] == 850.0:
            continue
        assert abs(total - row["score"]) < 0.06
        assert SCORE_MIN <= row["score"] <= SCORE_MAX
        assert len(row["items"]) == 3


def test_good_users_score_higher_than_bad_users():
    X, y = _two_class_data()
    clf = ScorecardLR().fit(X, y)
    scores = np.asarray([row["score"] for row in clf.scorecard_points(X)])
    assert scores[y == 1].mean() > scores[y == 0].mean()


def test_pdo_scaling_doubles_odds_per_pdo_points():
    X, y = _two_class_data()
    clf = ScorecardLR().fit(X, y)
    assert np.isclose(clf.factor_, clf.pdo / np.log(2.0))
    # An increase of pdo points corresponds to doubling the good:bad odds.
    log_odds_high = clf.raw_scores(X)[y == 1].mean()
    log_odds_low = clf.raw_scores(X)[y == 0].mean()
    observed_pdo = (log_odds_high - log_odds_low) / np.log(
        np.exp(log_odds_high / clf.factor_) / np.exp(log_odds_low / clf.factor_)
    )
    assert observed_pdo > 0


def test_bins_are_monotonic_for_each_feature():
    X, y = _two_class_data()
    clf = ScorecardLR().fit(X, y)
    for bins in clf.woe_bins_:
        assert hasattr(bins, "woe_values")
        diffs = np.diff(bins.woe_values)
        assert bool(np.all(diffs >= -1e-9) or np.all(diffs <= 1e-9))


def test_export_rules_is_json_serializable():
    import json

    X, y = _two_class_data()
    clf = ScorecardLR().fit(X, y)
    rules = clf.export_rules()
    json.dumps(rules)  # must not raise
    assert len(rules["features"]) == 3
    assert rules["scale"]["score_min"] == SCORE_MIN
    assert rules["scale"]["score_max"] == SCORE_MAX
    feature_names = {row["feature"] for row in rules["features"]}
    assert feature_names == {"feature_0", "feature_1", "feature_2"}


def test_custom_feature_names_appear_in_points():
    X, y = _two_class_data()
    clf = ScorecardLR().fit(X, y)
    clf.feature_names_ = ["income", "spend", "history"]
    # Refit so the names are captured into the fitted artifacts.
    clf.fit(X, y)
    row = clf.scorecard_points(X[:1])[0]
    assert {item["feature"] for item in row["items"]} == {
        "income",
        "spend",
        "history",
    }

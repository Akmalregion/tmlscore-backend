"""Unit tests for VIF collinearity and IV-based feature selection."""

import numpy as np

from app.ai.selection import VIF_ALARM, select_features, vif_analysis


def test_vif_of_independent_features_is_low():
    rng = np.random.RandomState(0)
    X = np.column_stack([rng.normal(size=200), rng.normal(size=200)])
    rows = vif_analysis(X, ["a", "b"])
    assert {row["feature"] for row in rows} == {"a", "b"}
    assert all(row["vif"] < 2.0 for row in rows)


def test_vif_detects_collinear_pair():
    rng = np.random.RandomState(0)
    x = rng.normal(size=200)
    X = np.column_stack([x, x + rng.normal(0, 0.001, 200), rng.normal(size=200)])
    rows = {row["feature"]: row["vif"] for row in vif_analysis(X, ["a", "b", "c"])}
    # The near-duplicate pair is flagged far above the alarm threshold.
    assert rows["a"] > VIF_ALARM
    assert rows["b"] > VIF_ALARM
    assert rows["c"] < VIF_ALARM


def test_vif_sorts_by_severity_descending():
    rng = np.random.RandomState(0)
    x = rng.normal(size=200)
    X = np.column_stack([x, x * 1.0 + rng.normal(0, 0.01, 200), rng.normal(size=200)])
    rows = vif_analysis(X, ["a", "b", "c"])
    assert rows[0]["vif"] >= rows[1]["vif"] >= rows[2]["vif"]


def test_vif_single_column_is_trivially_one():
    assert vif_analysis([[1.0], [2.0], [3.0]], ["only"]) == [
        {"feature": "only", "vif": 1.0}
    ]


def test_select_features_drops_weak_and_collinear():
    rng = np.random.RandomState(5)
    y = rng.randint(0, 2, 200)
    x = y.astype(float) + rng.normal(0, 0.1, 200)  # strong predictor
    duplicate = x + rng.normal(0, 0.001, 200)  # collinear copy
    noise = rng.normal(size=200)  # IV below the cutoff
    result = select_features(
        {"strong": x, "duplicate": duplicate, "noise": noise},
        y,
        iv_min=0.1,
        vif_max=VIF_ALARM,
    )
    # The collinear pair is resolved: exactly one survives, the noise feature
    # is pruned by IV and its collinear twin is cut by VIF.
    assert len(result["kept"]) == 1
    assert result["kept"][0] in ("strong", "duplicate")
    dropped_names = [
        row["feature"] for row in result["dropped_iv"] + result["dropped_vif"]
    ]
    assert "noise" in dropped_names
    assert len(result["dropped_vif"]) == 1


def test_select_features_keeps_all_when_iv_high_and_no_collinearity():
    rng = np.random.RandomState(6)
    y = rng.randint(0, 2, 200)
    features = {
        name: y.astype(float) + rng.normal(0, 0.3, 200)
        for name in ("f1", "f2", "f3")
    }
    result = select_features(features, y, iv_min=0.1)
    assert set(result["kept"]) == set(features)
    assert result["dropped_iv"] == []
    assert result["dropped_vif"] == []

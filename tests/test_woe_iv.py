"""Unit tests for the WOE/IV binning engine (pure numpy, no database)."""

import numpy as np
import pytest

from app.ai.woe import (
    WoeBin,
    bin_stats,
    feature_quality,
    fit_woe_bins,
    iv_of_feature,
    transform_woe,
    woe,
)


def _separable_data(n=200, seed=42):
    """Good users cluster at high values, bad users at low values."""
    rng = np.random.RandomState(seed)
    y = rng.randint(0, 2, n)
    values = y.astype(float) + rng.normal(0, 0.2, n)
    return values, y


def test_woe_sign_and_bounds():
    assert woe(0.9, 0.1) > 0
    assert woe(0.1, 0.9) < 0
    assert woe(0.5, 0.5) == pytest.approx(0.0, abs=1e-9)
    # Empty bins stay finite thanks to the epsilon floor.
    assert np.isfinite(woe(0.0, 1.0))
    assert np.isfinite(woe(1.0, 0.0))


def test_constant_feature_gets_zero_iv():
    values = np.ones(50)
    labels = np.array([0, 1] * 25)
    bins = fit_woe_bins(values, labels)
    assert bins.iv_total == 0.0
    assert bins.splits.size == 0
    assert np.allclose(transform_woe(values, bins), 0.0)


def test_separable_feature_has_high_iv():
    values, y = _separable_data()
    bins = fit_woe_bins(values, y, max_bins=6)
    assert bins.iv_total > 2.0
    # A signal column must separate cleanly into > 1 bin.
    assert bins.woe_values.size >= 2
    assert bins.monotonic


def test_bins_are_monotonic_after_merge():
    """The merge loop must never return a non-monotonic WOE sequence."""
    rng = np.random.RandomState(7)
    y = rng.randint(0, 2, 300)
    values = y * 3.0 + rng.normal(0, 1.0, 300) + (rng.randint(0, 2, 300) * 1.5)
    bins = fit_woe_bins(values, y, max_bins=8, min_samples=5)
    diffs = np.diff(bins.woe_values)
    assert bool(np.all(diffs >= -1e-9) or np.all(diffs <= 1e-9))
    assert (bins.bin_totals >= 5).all()


def test_every_bin_holds_at_least_min_samples():
    values, y = _separable_data(n=80)
    bins = fit_woe_bins(values, y, max_bins=10, min_samples=5)
    assert (bins.bin_totals >= 5).all()
    assert bins.bin_totals.sum() == 80


def test_transform_maps_values_to_correct_woe():
    values, y = _separable_data()
    bins = fit_woe_bins(values, y, max_bins=6)
    encoded = transform_woe(values, bins)
    # Encoding only ever outputs one of the fitted WOE values.
    assert set(np.round(encoded, 9)).issubset(set(np.round(bins.woe_values, 9)))
    # A value above every threshold must land in the top bin.
    encoded_high = transform_woe([values.max() + 10.0], bins)
    assert encoded_high[0] == pytest.approx(bins.woe_values[-1])


def test_nan_rows_get_dedicated_bin():
    values, y = _separable_data()
    values_with_nan = np.concatenate([values, [np.nan]])
    y_with_nan = np.concatenate([y, [1]])
    bins = fit_woe_bins(values_with_nan, y_with_nan, max_bins=4)
    encoded = transform_woe([np.nan], bins)
    # NaN rows are assigned the dedicated last bin (their own WOE value).
    assert encoded[0] == pytest.approx(bins.woe_values[-1])
    assert np.isfinite(encoded[0])


def test_bin_stats_reports_counts():
    values = np.array([1.0, 2.0, 3.0, 4.0])
    labels = np.array([1, 1, 0, 0])
    good, bad, woe_vals, iv_vals = bin_stats(values, labels, np.array([2.5]))
    assert good.tolist() == [2.0, 0.0]
    assert bad.tolist() == [0.0, 2.0]
    assert np.isfinite(woe_vals).all()
    assert iv_vals.sum() > 0


def test_iv_of_feature_matches_bin_iv():
    values, y = _separable_data()
    bins = fit_woe_bins(values, y)
    assert iv_of_feature(values, y) == pytest.approx(bins.iv_total)


def test_feature_quality_sorts_by_iv_descending():
    rng = np.random.RandomState(3)
    y = rng.randint(0, 2, 200)
    features = {
        "strong": y.astype(float) + rng.normal(0, 0.1, 200),
        "noise": rng.normal(size=200),
        "weak": y.astype(float) * 0.3 + rng.normal(0, 1.5, 200),
        "constant": np.zeros(200),
    }
    table = feature_quality(features, y)
    # Rows are sorted by descending IV.
    assert all(
        table[i]["iv"] >= table[i + 1]["iv"] for i in range(len(table) - 1)
    )
    by_name = {row["feature"]: row for row in table}
    assert by_name["constant"]["iv"] == 0.0
    assert by_name["strong"]["iv"] > by_name["noise"]["iv"]
    assert by_name["noise"]["unique"] == 200


def test_feature_quality_rejects_length_mismatch():
    with pytest.raises(ValueError):
        feature_quality({"a": [1.0, 2.0]}, [0, 1, 1])


def test_fit_woe_bins_rejects_empty_column():
    with pytest.raises(ValueError):
        fit_woe_bins([], [])

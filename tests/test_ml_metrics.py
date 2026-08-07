"""Unit tests for KS, decile table, and PSI drift statistics."""

import numpy as np

from app.ai.metrics import (
    decile_table,
    ks_statistic,
    probability_distribution,
    psi,
    psi_distribution,
    psi_interpretation,
)


def _proba_labels():
    """Perfectly separated scores: good rows near 1, bad rows near 0."""
    y = np.array([1] * 50 + [0] * 50)
    proba = np.concatenate([np.linspace(0.6, 0.99, 50), np.linspace(0.01, 0.4, 50)])
    return proba, y


def test_ks_statistic_is_perfect_for_separated_scores():
    proba, y = _proba_labels()
    assert ks_statistic(y, proba) == 1.0


def test_ks_statistic_is_zero_for_uninformative_scores():
    y = np.array([1, 0] * 25)
    proba = np.linspace(0, 1, 50)  # no rank association with the label
    assert 0.0 <= ks_statistic(y, proba) <= 0.2


def test_ks_statistic_handles_single_class():
    assert ks_statistic([1, 1, 1], [0.5, 0.6, 0.7]) == 0.0


def test_decile_table_buckets_and_captures():
    proba, y = _proba_labels()
    table = decile_table(y, proba, buckets=10)
    assert len(table) == 10
    assert sum(row["count"] for row in table) == 100
    assert table[0]["bucket"] == 1
    # Perfect ranking: the top decile holds the 10 highest good users.
    assert table[0]["good"] == 10
    assert table[0]["bad"] == 0
    assert table[0]["bad_rate"] == 0.0
    assert table[-1]["cum_bad_pct"] == 1.0
    assert table[0]["ks"] > 0


def test_decile_table_empty_for_single_class():
    assert decile_table([1, 1, 1], [0.5, 0.6, 0.7]) == []


def test_probability_distribution_props_sum_to_one():
    proba = np.random.RandomState(1).normal(0.5, 0.2, 200)
    dist = probability_distribution(proba, buckets=10)
    assert len(dist["splits"]) == 9
    assert len(dist["props"]) == 10
    assert sum(dist["props"]) == 1.0
    assert len(dist["bins"]) == 10


def test_probability_distribution_constant_scores():
    dist = probability_distribution([0.7] * 50)
    assert dist["props"] == [1.0]


def test_psi_is_zero_for_identical_distributions():
    assert psi([0.5, 0.5], [0.5, 0.5]) == 0.0


def test_psi_is_positive_for_shifted_distributions():
    assert psi([0.9, 0.1], [0.1, 0.9]) > 1.0


def test_psi_interpretation_bands():
    assert psi_interpretation(0.05) == "good"
    assert psi_interpretation(0.15) == "monitor"
    assert psi_interpretation(0.5) == "action"


def test_psi_distribution_same_population_is_stable():
    proba = np.random.RandomState(2).normal(0.5, 0.2, 300)
    base = probability_distribution(proba, buckets=10)
    value, bins = psi_distribution(proba, base["splits"], base["props"])
    # The same scores re-binned with their own thresholds are near-zero PSI.
    assert value < 1e-6
    assert len(bins) == 10
    assert sum(row["expected"] for row in bins) == 1.0
    assert sum(row["actual"] for row in bins) == 1.0


def test_psi_distribution_shifted_population_detected():
    base_scores = np.random.RandomState(3).normal(0.5, 0.1, 300)
    live_scores = np.random.RandomState(4).normal(0.9, 0.1, 300)
    base = probability_distribution(base_scores, buckets=10)
    value, _ = psi_distribution(live_scores, base["splits"], base["props"])
    assert value > 0.5

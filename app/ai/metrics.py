"""Model evaluation statistics: KS, decile table, PSI drift monitoring.

Pure numpy helpers in the spirit of ``scorecardpy``:

* ``ks_statistic`` — Kolmogorov–Smirnov distance between the good and bad
  cumulative probability distributions, the industry-standard ranking metric
  for credit models.
* ``decile_table`` — the classic 10-bucket population table (min/max score,
  bad rate, cumulative captures and per-bucket KS) shown to admins after each
  training run.
* ``psi`` / ``psi_distribution`` — Population Stability Index comparing the
  live score distribution against the training-time base distribution. Rules
  of thumb: < 0.1 stable, 0.1–0.25 monitor, >= 0.25 action required.
"""

import numpy as np

_EPS = 1e-10


def ks_statistic(y_true, proba) -> float:
    """KS statistic: max absolute gap between cumulative good and bad CDFs.

    ``y_true`` binary with 1 = good, ``proba`` = P(good). Returns a value in
    [0, 1]; 0.3+ is considered a strong credit model, < 0.1 weak.
    """
    y = np.asarray(y_true, dtype=int)
    p = np.asarray(proba, dtype=float)
    if len(y) == 0 or len(np.unique(y)) < 2:
        return 0.0
    order = np.argsort(p, kind="mergesort")
    y = y[order]
    total_good = int(y.sum())
    total_bad = len(y) - total_good
    if total_good == 0 or total_bad == 0:
        return 0.0
    cum_good = np.cumsum(y) / total_good
    cum_bad = np.cumsum(1 - y) / total_bad
    return float(np.max(np.abs(cum_good - cum_bad)))


def decile_table(y_true, proba, buckets: int = 10) -> list[dict]:
    """Population table: rows sorted by descending score into ``buckets``.

    Each row carries ``bucket``, ``min_proba``/``max_proba`` (the score band),
    ``count``, ``good``/``bad``, ``bad_rate`` and the cumulative capture
    percentages used to eyeball rank ordering. Returns an empty list when
    either class is missing or there are too few rows to bucket.
    """
    y = np.asarray(y_true, dtype=int)
    p = np.asarray(proba, dtype=float)
    n = len(y)
    if n == 0 or len(np.unique(y)) < 2 or buckets < 2:
        return []
    k = min(buckets, n)
    order = np.argsort(p, kind="mergesort")[::-1]  # highest score first
    p_sorted, y_sorted = p[order], y[order]
    edges = np.linspace(0, n, k + 1).round().astype(int)
    total_good = int(y_sorted.sum())
    total_bad = n - total_good
    rows = []
    cum_good = cum_bad = 0
    for i in range(k):
        lo, hi = edges[i], edges[i + 1]
        chunk = y_sorted[lo:hi]
        good = int(chunk.sum())
        bad = int(len(chunk) - good)
        cum_good += good
        cum_bad += bad
        rows.append(
            {
                "bucket": i + 1,
                "min_proba": round(float(p_sorted[hi - 1]), 4),
                "max_proba": round(float(p_sorted[lo]), 4),
                "count": int(len(chunk)),
                "good": good,
                "bad": bad,
                "bad_rate": round(bad / len(chunk) if len(chunk) else 0.0, 4),
                "cum_good_pct": round(cum_good / total_good, 4),
                "cum_bad_pct": round(cum_bad / total_bad, 4),
                "ks": round(abs(cum_good / total_good - cum_bad / total_bad), 4),
            }
        )
    return rows

def _histogram(
    proba: np.ndarray, splits: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Count proportions over bins defined by interior ``splits`` thresholds.

    Returns ``(counts, props, edges)``; bin *i* covers ``(edges[i], edges[i+1]]``.
    """
    edges = np.concatenate([[-np.inf], np.asarray(splits, dtype=float), [np.inf]])
    idx = np.clip(np.searchsorted(edges, proba, side="right") - 1, 0, len(edges) - 2)
    counts = np.bincount(idx, minlength=len(edges) - 1).astype(float)
    total = counts.sum()
    props = counts / total if total else counts
    return counts, props, edges


def probability_distribution(proba, buckets: int = 10) -> dict:
    """Training-time base distribution of model scores (for drift baselines).

    Returns ``{"splits": [...], "props": [...], "bins": [...]}`` where
    ``splits`` are quantile interior thresholds of the scores and ``props``
    the share of the population in each band. Stored inside ``ml_models``
    metrics so ``GET /ml/drift`` can later compare live scores against it.
    """
    proba = np.asarray(proba, dtype=float)
    n = len(proba)
    if n == 0:
        raise ValueError("cannot build a distribution from an empty sample")
    uniq = np.sort(np.unique(proba))
    if uniq.size <= 1:
        return {"splits": [], "props": [1.0], "bins": ["all"]}
    k = min(buckets, uniq.size)
    idx = np.linspace(0, uniq.size - 1, k + 1).round().astype(int)
    splits = uniq[idx[1:-1]]
    counts, props, edges = _histogram(proba, splits)
    labels = [
        f"({edges[i]:.3f}, {edges[i + 1]:.3f}]" for i in range(len(edges) - 1)
    ]
    return {
        "splits": [float(s) for s in splits],
        "props": [round(float(p), 6) for p in props],
        "bins": labels,
    }


def psi(expected_props, actual_props) -> float:
    """Population Stability Index between two proportion vectors."""
    expected = np.asarray(expected_props, dtype=float) + _EPS
    actual = np.asarray(actual_props, dtype=float) + _EPS
    expected /= expected.sum()
    actual /= actual.sum()
    return float(((actual - expected) * np.log(actual / expected)).sum())


def psi_distribution(
    test_scores, base_splits, base_props
) -> tuple[float, list[dict]]:
    """PSI of live scores against the training-time base distribution.

    ``test_scores`` are binned with the stored ``base_splits`` thresholds;
    each returned bin row carries ``expected``/``actual`` proportions and the
    bin's PSI contribution so the drift endpoint can show where the
    population moved.
    """
    scores = np.asarray(test_scores, dtype=float)
    counts, actual, edges = _histogram(
        scores, np.asarray(base_splits, dtype=float)
    )
    expected = np.zeros(len(edges) - 1)
    n = min(len(expected), len(base_props))
    expected[:n] = np.asarray(base_props, dtype=float)[:n]
    psi_value = psi(expected, actual)
    bins = [
        {
            "min": None if i == 0 else float(edges[i]),
            "max": None if i == len(edges) - 2 else float(edges[i + 1]),
            "expected": round(float(expected[i]), 6),
            "actual": round(float(actual[i]), 6),
            "psi_contribution": round(
                float(
                    (max(actual[i], _EPS) - max(expected[i], _EPS))
                    * np.log(max(actual[i], _EPS) / max(expected[i], _EPS))
                ),
                6,
            ),
        }
        for i in range(len(edges) - 1)
    ]
    return psi_value, bins


def psi_interpretation(psi_value: float) -> str:
    """Map a PSI value to an operational label: good / monitor / action."""
    if psi_value < 0.1:
        return "good"
    if psi_value < 0.25:
        return "monitor"
    return "action"

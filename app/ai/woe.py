"""Weight-of-evidence (WOE) and information value (IV) feature engineering.

Implements the methodology of ``scorecardpy`` / ``toad.ScoreCard`` as pure,
dependency-light functions that fit TMLScore's pipeline (no pandas, no
``eval()``, no blocking input prompts):

* ``quantile_splits`` — equal-frequency initial bin edges per numeric column.
* ``fit_woe_bins`` — bin a column, compute per-bin WOE/IV, then greedily merge
  adjacent bins until the WOE sequence is monotonic and every bin is big
  enough (the classic scorecard merge loop).
* ``transform_woe`` — map raw values to their bin's WOE (the encoding consumed
  by the interpretable logistic scorecard).
* ``feature_quality`` — one-row-per-feature IV/Gini screening table, sorted by
  predictive power, the counterpart of ``scorecardpy::perf_eva`` / IV reports.

All functions are numpy-only and operate on plain ``(values, labels)`` pairs so
they are trivially unit-testable without a database. Missing data is handled by
treating NaN values as a dedicated last bin, mirroring the "missing → separate
bin" scorecard convention.
"""

from dataclasses import dataclass

import numpy as np

# Floor applied to good/bad proportions before taking the WOE log; keeps the
# statistic finite for empty bins while the merge loop below absorbs them.
_EPS = 1e-6

# Optional column of NaN handling: when a value is NaN it is mapped to its own
# final bin (last threshold is ``inf`` sentinel), so missingness is never lost.
_NAN_BIN_INDEX = -1


def woe(good_prop: float, bad_prop: float) -> float:
    """Weight of evidence for one bin: ``ln(good_prop / bad_prop)``.

    Proportions are clipped to ``_EPS`` first so the result stays finite even
    when a bin contains only good or only bad observations.
    """
    g = max(float(good_prop), _EPS)
    b = max(float(bad_prop), _EPS)
    return float(np.log(g / b))


def iv_contribution(good_prop: float, bad_prop: float) -> float:
    """IV contribution of one bin: ``(good_prop - bad_prop) * WOE``."""
    return float((good_prop - bad_prop) * woe(good_prop, bad_prop))


@dataclass
class WoeBin:
    """Fitted binning for one numeric column.

    ``splits`` are the interior thresholds; bin *i* covers
    ``(splits[i-1], splits[i]]`` (``splits[-1]`` = -inf, ``splits[n]`` = +inf).
    ``woe_values[i]`` is the WOE assigned to bin *i* and ``iv_total`` the
    feature's aggregate information value. ``monotonic`` records whether the
    final WOE sequence is monotonically non-increasing / non-decreasing.
    """

    splits: np.ndarray
    woe_values: np.ndarray
    iv_total: float
    monotonic: bool
    # Per-bin good/bad counts for diagnostics (raw counts, no smoothing).
    good_counts: np.ndarray
    bad_counts: np.ndarray
    bin_totals: np.ndarray


def _quantile_splits(values: np.ndarray, max_bins: int) -> np.ndarray:
    """Equal-frequency (quantile) interior thresholds for ``values``.

    Boundaries are drawn from the *unique sorted* values so every split is an
    actually observed value, which keeps ``searchsorted`` based mapping stable.
    Rounding rounds half *up* (``np.round`` uses banker's rounding and can
    collapse a boundary onto the minimum value, emptying every bin).
    """
    uniq = np.sort(np.unique(values[~np.isnan(values)]))
    n = len(uniq)
    if n <= 1:
        return np.array([], dtype=float)
    k = min(max_bins, n)
    if k <= 1:
        return np.array([], dtype=float)
    # Interior quantile indices (drop the 0% and 100% ends); duplicates that
    # arise from coarse rounding are collapsed by ``np.unique``.
    step = (n - 1) / k
    idx = np.floor(np.arange(1, k) * step + 0.5).astype(int)
    idx = np.unique(np.clip(idx, 0, n - 1))
    return uniq[idx].astype(float)



def _bin_indices(values: np.ndarray, splits: np.ndarray) -> np.ndarray:
    """Map each value to a bin index given interior thresholds.

    Bin *i* holds values in ``(splits[i-1], splits[i]]``; NaN values are
    placed into a dedicated final bin ``_NAN_BIN_INDEX`` (``-1``).
    """
    values = np.asarray(values, dtype=float)
    if splits.size == 0:
        return np.zeros(values.shape[0], dtype=int)
    edges = np.concatenate([[-np.inf], np.asarray(splits, dtype=float), [np.inf]])
    idx = np.searchsorted(edges, values, side="right") - 1
    idx = np.clip(idx, 0, len(edges) - 2)
    # NaN compares neither ≤ nor > any edge, so it lands at the start; park
    # those rows in a dedicated bin appended at the end.
    nan_mask = np.isnan(values)
    if nan_mask.any():
        idx = np.where(nan_mask, _NAN_BIN_INDEX, idx)
    return idx


def bin_stats(
    values: np.ndarray, labels: np.ndarray, splits: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Per-bin good/bad counts and WOE/IV values for one column.

    ``labels`` must be binary with 1 = good (low risk). Returns
    ``(good_counts, bad_counts, woe_values, iv_values)`` arrays aligned with
    the bins implied by ``splits`` (one extra final bin holds NaN rows).
    """
    values = np.asarray(values, dtype=float)
    labels = np.asarray(labels, dtype=int)
    idx = _bin_indices(values, splits)
    n_bins = splits.size + 1
    # Re-index NaN bin (-1) to the last position.
    idx = np.where(idx == _NAN_BIN_INDEX, n_bins - 1, idx)
    good_counts = np.bincount(idx[labels == 1], minlength=n_bins).astype(float)
    bad_counts = np.bincount(idx[labels == 0], minlength=n_bins).astype(float)
    total_good = good_counts.sum()
    total_bad = bad_counts.sum()
    if total_good == 0 or total_bad == 0:
        return good_counts, bad_counts, np.zeros(n_bins), np.zeros(n_bins)
    good_props = good_counts / total_good
    bad_props = bad_counts / total_bad
    woe_values = np.array(
        [woe(g, b) for g, b in zip(good_props, bad_props)], dtype=float
    )
    iv_values = np.array(
        [iv_contribution(g, b) for g, b in zip(good_props, bad_props)], dtype=float
    )
    return good_counts, bad_counts, woe_values, iv_values


def _is_monotonic(seq: np.ndarray) -> bool:
    """True when the WOE sequence is monotonically up or down (allowing ties)."""
    if seq.size < 2:
        return True
    diffs = np.diff(seq)
    return bool(np.all(diffs >= 0) or np.all(diffs <= 0))


def _merge_splits(splits: np.ndarray, merge_index: int) -> np.ndarray:
    """Remove the threshold between two adjacent bins, merging them."""
    return np.delete(splits, merge_index)


def fit_woe_bins(
    values,
    labels,
    *,
    max_bins: int = 8,
    min_samples: int = 2,
) -> WoeBin:
    """Fit monotonic WOE bins for one numeric column.

    Starts from equal-frequency quantile bins, then merges adjacent bins
    (closest WOE first) until:

    1. the WOE sequence is monotonic — the classic scorecard constraint that
       guarantees every threshold moves risk in one direction, and
    2. every bin holds at least ``min_samples`` rows.

    Returns a :class:`WoeBin` with ``splits``/``woe_values`` ready for
    ``transform_woe``. Constant or single-value columns yield one bin with
    WOE 0 and IV 0 (no discriminative information).
    """
    values = np.asarray(values, dtype=float)
    labels = np.asarray(labels, dtype=int)
    if values.shape[0] != labels.shape[0]:
        raise ValueError("values and labels must have the same length")
    if values.shape[0] == 0:
        raise ValueError("cannot fit WOE bins on an empty column")

    n_unique = np.unique(values[~np.isnan(values)]).size
    if n_unique <= 1:
        return WoeBin(
            splits=np.array([], dtype=float),
            woe_values=np.zeros(1),
            iv_total=0.0,
            monotonic=True,
            good_counts=np.zeros(1),
            bad_counts=np.zeros(1),
            bin_totals=np.asarray([values.shape[0]], dtype=float),
        )

    splits = _quantile_splits(values, max_bins)
    for _ in range(max_bins + 2):
        good_counts, bad_counts, woe_values, iv_values = bin_stats(
            values, labels, splits
        )
        totals = good_counts + bad_counts
        monotonic = _is_monotonic(woe_values)
        bins_small = bool((totals < min_samples).any())
        if splits.size == 0 or (monotonic and not bins_small):
            break
        # Prefer merging adjacent bins with the closest WOE; when monotonicity
        # already holds, merge the smallest bin with its nearest neighbour.
        if not monotonic:
            diffs = np.abs(np.diff(woe_values))
            merge_index = int(np.argmin(diffs))
        else:
            pair_totals = totals[:-1] + totals[1:]
            merge_index = int(np.argmin(pair_totals))
        splits = _merge_splits(splits, merge_index)

    good_counts, bad_counts, woe_values, iv_values = bin_stats(values, labels, splits)
    return WoeBin(
        splits=np.asarray(splits, dtype=float),
        woe_values=woe_values,
        iv_total=float(iv_values.sum()),
        monotonic=_is_monotonic(woe_values),
        good_counts=good_counts,
        bad_counts=bad_counts,
        bin_totals=good_counts + bad_counts,
    )

def transform_woe(values, bins: WoeBin) -> np.ndarray:

    """Encode raw values as their fitted bin's WOE.

    ``bins`` is the output of ``fit_woe_bins``. Rows whose bin index would be
    out of range (e.g. NaN) fall back to the overall IV-neutral WOE 0.
    """
    values = np.asarray(values, dtype=float)
    idx = _bin_indices(values, bins.splits)
    idx = np.where(idx == _NAN_BIN_INDEX, len(bins.woe_values) - 1, idx)
    idx = np.clip(idx, 0, len(bins.woe_values) - 1)
    return bins.woe_values[idx]


def iv_of_feature(values, labels, *, max_bins: int = 8) -> float:
    """Total information value of one numeric column against binary labels."""
    return fit_woe_bins(values, labels, max_bins=max_bins).iv_total


def _gini_metric(values, labels) -> float | None:
    """Gini coefficient ``2*AUC - 1`` of the raw column vs the labels."""
    labels = np.asarray(labels, dtype=int)
    values = np.asarray(values, dtype=float)
    try:
        from sklearn.metrics import roc_auc_score

        if len(np.unique(labels)) < 2 or np.unique(values).size < 2:
            return None
        auc = roc_auc_score(labels, values)
        return float(2.0 * auc - 1.0)
    except Exception:  # noqa: BLE001 - screening stats must never crash training
        return None


def feature_quality(
    features: dict[str, list[float] | np.ndarray], labels, *, max_bins: int = 8
) -> list[dict]:
    """IV screening table for every feature, strongest first.

    Each row mirrors ``scorecardpy``'s IV report: ``feature``, ``iv``, ``gini``
    and ``unique`` (number of distinct values, so constants are visible). The
    list is sorted by descending IV so callers can pick the ``iv >= threshold``
    head directly.
    """
    labels = np.asarray(labels, dtype=int)
    rows: list[dict] = []
    for name, values in features.items():
        values = np.asarray(values, dtype=float)
        if values.shape[0] != labels.shape[0]:
            raise ValueError(
                f"feature {name!r} length {values.shape[0]} != labels length "
                f"{labels.shape[0]}"
            )
        bins = fit_woe_bins(values, labels, max_bins=max_bins)
        rows.append(
            {
                "feature": name,
                "iv": round(float(bins.iv_total), 4),
                "gini": _gini_metric(values, labels),
                "unique": int(np.unique(values[~np.isnan(values)]).size),
            }
        )
    rows.sort(key=lambda row: -row["iv"])
    return rows


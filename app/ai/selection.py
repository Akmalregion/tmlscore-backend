"""Feature selection diagnostics: VIF collinearity and IV-based pruning.

Pure numpy implementation of the two classic credit-scorecard screening steps
that ``scorecardpy`` performs with ``statsmodels``:

* ``vif_analysis`` — variance inflation factor per feature, computed from
  an OLS ``R²`` via ``numpy.linalg.lstsq`` (a feature that is predictable from
  the others is redundant). VIF >= 10 is the usual collinearity alarm.
* ``select_features`` — drop features whose IV is below ``iv_min`` (no
  predictive power), then greedily remove the highest-VIF survivor until all
  remaining features are under ``vif_max``.
"""

import numpy as np

VIF_ALARM = 10.0


def _ols_r2(target: np.ndarray, predictors: np.ndarray) -> float:
    """R² of regressing ``target`` on ``predictors`` (with intercept)."""
    n = predictors.shape[0]
    design = np.column_stack([np.ones(n), predictors])
    coef, *_ = np.linalg.lstsq(design, target, rcond=None)
    pred = design @ coef
    ss_res = float(((target - pred) ** 2).sum())
    ss_tot = float(((target - target.mean()) ** 2).sum())
    if ss_tot <= 0.0:
        return 1.0
    return 1.0 - ss_res / ss_tot


def vif_analysis(X, feature_names: list[str]) -> list[dict]:
    """Variance inflation factor for every feature, highest first.

    ``X`` is a matrix (rows x columns), ``feature_names`` its column labels.
    Returns rows like ``{"feature": ..., "vif": ...}``. Constant columns get
    ``vif = 1.0`` (nothing to inflate); perfectly collinear ones get a capped
    large value so callers can still sort by severity.
    """
    X = np.asarray(X, dtype=float)
    names = list(feature_names)
    if X.shape[1] != len(names):
        raise ValueError(
            f"matrix has {X.shape[1]} columns but {len(names)} feature names"
        )
    if X.shape[1] == 1:
        return [{"feature": names[0], "vif": 1.0}]

    # Standardize so the scale of each column does not dominate the fit.
    mean = X.mean(axis=0)
    std = X.std(axis=0)
    Xs = (X - mean) / (std + 1e-12)

    rows = []
    for j in range(Xs.shape[1]):
        r2 = _ols_r2(Xs[:, j], np.delete(Xs, j, axis=1))
        if r2 >= 1.0:
            vif = 1e6  # perfectly collinear
        else:
            vif = 1.0 / (1.0 - r2)
        rows.append({"feature": names[j], "vif": round(float(vif), 2)})
    rows.sort(key=lambda row: -row["vif"])
    return rows


def select_features(
    features: dict[str, list[float] | np.ndarray],
    labels,
    *,
    iv_min: float = 0.02,
    vif_max: float = VIF_ALARM,
    max_bins: int = 8,
) -> dict:
    """Select features by IV >= ``iv_min``, then cut collinear features.

    Returns ``{"kept": [...], "dropped_iv": [...], "dropped_vif": [...]}``
    where the dropped lists mirror :func:`app.ai.woe.feature_quality` rows
    (each with ``feature`` and ``iv``) so the admin UI can explain every
    exclusion. ``kept`` preserves the input order.
    """
    from app.ai.woe import feature_quality

    quality = feature_quality(features, labels, max_bins=max_bins)
    by_name = {row["feature"]: row for row in quality}

    kept = [
        row["feature"] for row in quality if row["iv"] >= iv_min
    ]
    dropped_iv = [row for row in quality if row["iv"] < iv_min]
    dropped_vif: list[dict] = []

    if len(kept) > 1:
        matrix = np.column_stack([np.asarray(features[name], dtype=float) for name in kept])
        for _ in range(len(kept)):
            vifs = vif_analysis(matrix, kept)
            worst = vifs[0]
            if worst["vif"] <= vif_max or len(kept) <= 1:
                break
            dropped_vif_row = {
                "feature": worst["feature"],
                "iv": by_name[worst["feature"]]["iv"],
                "vif": worst["vif"],
            }
            dropped_vif.append(dropped_vif_row)
            kept.remove(worst["feature"])
            matrix = np.column_stack(
                [np.asarray(features[name], dtype=float) for name in kept]
            )

    return {
        "kept": kept,
        "dropped_iv": [
            {"feature": row["feature"], "iv": row["iv"]} for row in dropped_iv
        ],
        "dropped_vif": dropped_vif,
    }

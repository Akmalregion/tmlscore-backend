"""Interpretable logistic scorecard (``scorecard_lr`` model type).

A scikit-learn-style estimator that reproduces the ``toad.ScoreCard`` /
``scorecardpy`` methodology without adding either dependency:

1. Each numeric feature is WOE-binned on the training data
   (:mod:`app.ai.woe`), producing monotonic bins plus an explicit handling of
   missing values.
2. A logistic regression is fit on the WOE-transformed matrix.
3. Raw log-odds are rescaled onto the TMLScore 300–850 range with the classic
   scorecard identity ``score = offset + factor * log(odds_good)`` where
   ``factor = pdo / ln(2)`` and ``offset`` anchors ``base_score`` at
   ``base_odds``. Because the transform is additive, every bin gets an
   attributable point contribution — the *“why this score”* breakdown served
   to the dashboard via ``scorecard_points``.

The class exposes the same ``fit`` / ``predict`` / ``predict_proba`` /
``feature_importances_`` surface as the GBDT backends so the shared training
pipeline in :mod:`app.ai.train` treats it transparently, and ``export_rules``
returns a JSON-serializable summary for the model registry.
"""

from __future__ import annotations

import numpy as np
from sklearn.linear_model import LogisticRegression

from app.ai.woe import WoeBin, fit_woe_bins, transform_woe

# TMLScore exposes scores on the same band as the rule engine (300–850).
SCORE_MIN = 300.0
SCORE_MAX = 850.0


class ScorecardLR:
    """Logistic regression on WOE-encoded features with scorecard scaling."""

    def __init__(
        self,
        max_bins: int = 8,
        min_samples: int = 2,
        base_score: float = 600.0,
        base_odds: float = 50.0,
        pdo: float = 20.0,
        random_state: int = 42,
    ):
        self.max_bins = max_bins
        self.min_samples = min_samples
        self.base_score = float(base_score)
        self.base_odds = float(base_odds)
        self.pdo = float(pdo)
        self.random_state = random_state

    # -- sklearn-style estimator surface -----------------------------------
    def fit(self, X, y):
        """Fit WOE bins per column, then a logistic model on the WOE matrix."""
        X = np.asarray(X, dtype=float)
        y = np.asarray(y, dtype=int)
        self.feature_names_: list[str] = getattr(
            self, "feature_names_", [f"feature_{i}" for i in range(X.shape[1])]
        )
        self.woe_bins_: list[WoeBin] = [
            fit_woe_bins(
                X[:, i],
                y,
                max_bins=self.max_bins,
                min_samples=self.min_samples,
            )
            for i in range(X.shape[1])
        ]
        X_woe = self._transform(X)
        self.model_ = LogisticRegression(
            max_iter=500,
            C=1.0,
            solver="lbfgs",
            random_state=self.random_state,
        )
        self.model_.fit(X_woe, y)

        intercept = float(self.model_.intercept_[0])
        coef = self.model_.coef_[0].astype(float)
        # Scorecard scaling. The logistic model emits
        # log(odds_good) = log(P(low risk) / P(attention)), so the classic
        # anchor formula with odds of *good* is:
        #     score = offset + factor * log(odds_good)
        #     factor = PDO / ln(2),  offset = base_score - factor * ln(base_odds)
        # A PDO of 20 means +20 points for every doubling of the good:bad odds.
        self.factor_ = self.pdo / np.log(2.0)
        self.offset_ = self.base_score - self.factor_ * np.log(self.base_odds)
        # Points for every (feature, bin) pair: +factor * coef * woe_bin.
        self.bin_points_: list[np.ndarray] = [
            self.factor_ * coef[i] * bins.woe_values
            for i, bins in enumerate(self.woe_bins_)
        ]
        # Constant shared by every applicant: offset + factor * intercept.
        self.constant_points_ = self.offset_ + self.factor_ * intercept
        self.classes_ = self.model_.classes_
        return self

    def _transform(self, X) -> np.ndarray:
        X = np.asarray(X, dtype=float)
        return np.column_stack(
            [
                transform_woe(X[:, i], self.woe_bins_[i])
                for i in range(len(self.woe_bins_))
            ]
        )

    def predict_proba(self, X) -> np.ndarray:
        """P(bad), P(good) columns following the binary classifier convention."""
        return self.model_.predict_proba(self._transform(X))

    def predict(self, X) -> np.ndarray:
        return self.model_.predict(self._transform(X))

    @property
    def feature_importances_(self) -> np.ndarray:
        """Normalized absolute logistic coefficients (additive attribution)."""
        coef = np.abs(self.model_.coef_[0])
        total = coef.sum()
        return coef / total if total > 0 else np.zeros_like(coef)

    def raw_scores(self, X) -> np.ndarray:
        """Unclipped scorecard scores (``offset + factor * log(odds_good)``)."""
        X_woe = self._transform(X)
        log_odds = self.model_.intercept_[0] + X_woe @ self.model_.coef_[0]
        return self.offset_ + self.factor_ * log_odds

    # -- Explanability ------------------------------------------------------
    def scorecard_points(self, X) -> list[dict]:
        """Per-row “why this score” breakdown.

        Each element contains ``score`` (clipped to 300–850), ``constant`` and
        ``items`` — one entry per feature with its bin WOE, logistic
        coefficient and attributable points (most negative first, so the
        biggest score drags are visible at the top).
        """
        X = np.asarray(X, dtype=float)
        X_woe = self._transform(X)
        scores = np.clip(self.raw_scores(X), SCORE_MIN, SCORE_MAX)
        rows = []
        for r in range(X.shape[0]):
            items = [
                {
                    "feature": self.feature_names_[i],
                    "woe": round(float(X_woe[r, i]), 4),
                    "coefficient": round(float(self.model_.coef_[0][i]), 4),
                    "points": round(float(self.bin_points_[i][self._bin_of(X[r, i], i)]), 2),
                }
                for i in range(X.shape[1])
            ]
            items.sort(key=lambda item: item["points"])
            rows.append(
                {
                    "score": round(float(scores[r]), 1),
                    "constant": round(float(self.constant_points_), 1),
                    "items": items,
                }
            )
        return rows

    def _bin_of(self, value: float, feature_index: int) -> int:
        """Bin index for a raw value, mirroring :func:`app.ai.woe._bin_indices`."""
        from app.ai.woe import _bin_indices

        idx = _bin_indices(np.asarray([value], dtype=float), self.woe_bins_[feature_index].splits)
        if idx[0] == -1:  # NaN -> dedicated final bin
            return len(self.woe_bins_[feature_index].woe_values) - 1
        return int(np.clip(idx[0], 0, len(self.woe_bins_[feature_index].woe_values) - 1))

    def export_rules(self) -> dict:
        """JSON-serializable scorecard summary for the model registry."""
        return {
            "scale": {
                "base_score": self.base_score,
                "base_odds": self.base_odds,
                "pdo": self.pdo,
                "score_min": SCORE_MIN,
                "score_max": SCORE_MAX,
                "constant_points": round(float(self.constant_points_), 2),
            },
            "features": [
                {
                    "feature": self.feature_names_[i],
                    "coefficient": round(float(self.model_.coef_[0][i]), 6),
                    "intercept": round(float(self.model_.intercept_[0]), 6),
                    "iv": round(float(self.woe_bins_[i].iv_total), 4),
                    "monotonic": bool(self.woe_bins_[i].monotonic),
                    "bins": [
                        {
                            "woe": round(float(woe_val), 4),
                            "good": int(good),
                            "bad": int(bad),
                        }
                        for woe_val, good, bad in zip(
                            self.woe_bins_[i].woe_values,
                            self.woe_bins_[i].good_counts,
                            self.woe_bins_[i].bad_counts,
                        )
                    ],
                }
                for i in range(len(self.woe_bins_))
            ],
        }


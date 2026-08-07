"""AI/ML layer of the TMLScore platform.

Implemented as part of Step 9:
  - ``features`` — deterministic feature engineering from the rule-engine metrics,
  - ``train`` — gradient-boosting training, evaluation and append-only versioning,
  - ``predict`` — live risk predictions persisted into ``ai_predictions``.

The underlying models are scikit-learn estimators serialized with joblib; the
``ml_models`` registry table tracks every trained version and its metrics.
"""


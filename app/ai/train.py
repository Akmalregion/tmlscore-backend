"""Model training, evaluation and registry versioning.

The pipeline trains a gradient-boosting classifier that predicts whether a
user belongs to the rule engine's *low* risk band (score >= 720). The label is
a surrogate derived from the transparent Step 7 rules — the only ground truth
available until real default/repayment data is collected. Swapping the label
for production data later does not change the pipeline shape.

The GBDT backend is pluggable: LightGBM (the default when installed), XGBoost,
CatBoost, or scikit-learn's ``GradientBoostingClassifier`` as the always
available fallback — see ``build_classifier`` / ``default_model_type``.

Every run:
  1. builds one labeled row per user from the shared feature vector,
  2. splits train/test and fits the selected GBDT classifier,
  3. records evaluation metrics + feature importances,
  4. writes the artifact with joblib and registers a new ``ml_models`` row
     (versions are append-only: ``ml-v1``, ``ml-v2``, ...).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.features import FEATURE_NAMES, build_feature_vector
from app.ai.metrics import (
    decile_table,
    ks_statistic,
    probability_distribution,
)
from app.ai.selection import vif_analysis
from app.ai.woe import feature_quality
from app.core.config import settings
from app.models.ml_model import MLModel
from app.models.user import User
from app.services.credit_score_service import compute_metrics, evaluate

# Same band as the rule engine's "low" risk level (see credit_score_service).
LOW_RISK_THRESHOLD = 720
MIN_TRAINING_ROWS = 10
TEST_SPLIT = 0.25

# Supported backends. ``gradient_boosting`` (scikit-learn) and ``scorecard_lr``
# (the interpretable WOE + logistic scorecard, see app/ai/scorecard.py) are
# always available; the native libraries are optional extras used only when
# installed. ``PREFERRED_MODEL_TYPES`` drives the default picked by
# ``default_model_type()`` when the API caller does not choose one explicitly.
MODEL_TYPES = (
    "lightgbm",
    "xgboost",
    "catboost",
    "gradient_boosting",
    "scorecard_lr",
)
PREFERRED_MODEL_TYPES = ("lightgbm", "xgboost", "gradient_boosting")
SCORECARD_LR = "scorecard_lr"
MODEL_TYPE_LABELS = {
    "lightgbm": "LightGBM",
    "xgboost": "XGBoost",
    "catboost": "CatBoost",
    "gradient_boosting": "Gradient boosting",
    "scorecard_lr": "Interpretable scorecard (WOE + logistic)",
}

# Small, fast hyper-parameters: plenty for a surrogate model and quick retrains.
MODEL_HYPERPARAMS = {
    "n_estimators": 60,
    "max_depth": 2,
    "learning_rate": 0.1,
    "random_state": 42,
}


def build_classifier(model_type: str):
    """Instantiate the requested GBDT classifier.

    ``model_type`` must be one of ``MODEL_TYPES``. Native libraries are imported
    lazily so an uninstalled backend raises ``ImportError`` (cleanly reported by
    the API) instead of breaking this module's import.
    """
    if model_type == "lightgbm":
        from lightgbm import LGBMClassifier

        return LGBMClassifier(
            n_estimators=60,
            num_leaves=7,
            min_child_samples=5,
            learning_rate=0.1,
            random_state=42,
            verbosity=-1,
            deterministic=True,
            force_col_wise=True,
        )
    if model_type == "xgboost":
        from xgboost import XGBClassifier

        return XGBClassifier(
            n_estimators=60,
            max_depth=2,
            learning_rate=0.1,
            random_state=42,
            n_jobs=1,
            verbosity=0,
            eval_metric="logloss",
        )
    if model_type == "catboost":
        from catboost import CatBoostClassifier

        return CatBoostClassifier(
            iterations=60,
            depth=2,
            learning_rate=0.1,
            random_seed=42,
            verbose=False,
            allow_writing_files=False,
        )
    if model_type == "gradient_boosting":
        return GradientBoostingClassifier(**MODEL_HYPERPARAMS)
    if model_type == "scorecard_lr":
        from app.ai.scorecard import ScorecardLR

        return ScorecardLR()
    raise ValueError(f"Unknown model type: {model_type!r}")


def default_model_type() -> str:
    """Return the best GBDT backend that is actually importable.

    Preference order: LightGBM, XGBoost, then the always-available scikit-learn
    gradient boosting. The scikit-learn fallback keeps the pipeline runnable on
    minimal installs (base requirements without the ``[ml]`` extra).
    """
    for candidate in PREFERRED_MODEL_TYPES:
        try:
            build_classifier(candidate)
        except ImportError:
            continue
        return candidate
    return "gradient_boosting"


class TrainingNotEnoughDataError(Exception):
    """Raised when fewer than ``MIN_TRAINING_ROWS`` labeled rows are available."""


class TrainingError(Exception):
    """Raised when the model cannot be trained (e.g. a single class present)."""


@dataclass
class TrainingResult:
    """Summary of one training run, ready to be serialized to the API."""

    version: str
    model_type: str
    training_rows: int
    metrics: dict
    features: list[str]
    trained_at: datetime | None = None


def train_model(
    X, y, *, model_type: str = "gradient_boosting"
) -> tuple[object, dict]:
    """Pure training/evaluation: fit the classifier and compute metrics.

    ``X`` is a sequence of feature vectors, ``y`` binary labels (1 = low risk).
    ``model_type`` selects the GBDT backend (see ``build_classifier``). Returns
    ``(fitted_model, metrics_dict)``. Splitting is stratified when the minority
    class has at least two samples so both classes appear in the test fold;
    ROC-AUC is reported only when both classes are present in the fold.
    """
    X_arr = np.asarray(X, dtype=float)
    y_arr = np.asarray(y, dtype=int)

    classes, counts = np.unique(y_arr, return_counts=True)
    if len(classes) < 2:
        raise TrainingError(
            "Cannot train: only one risk class present in the training data "
            "(both low-risk and non-low-risk users are required)."
        )

    stratify = y_arr if counts.min() >= 2 else None
    X_train, X_test, y_train, y_test = train_test_split(
        X_arr, y_arr, test_size=TEST_SPLIT, random_state=42, stratify=stratify
    )

    clf = build_classifier(model_type)
    if model_type == SCORECARD_LR:
        # The scorecard reports per-feature points under their real names.
        clf.feature_names_ = FEATURE_NAMES
    clf.fit(X_train, y_train)

    y_pred = clf.predict(X_test)
    proba = clf.predict_proba(X_test)
    metrics = {
        "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
        "precision": round(float(precision_score(y_test, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_test, y_pred, zero_division=0)), 4),
    }
    if len(np.unique(y_test)) == 2:
        metrics["roc_auc"] = round(float(roc_auc_score(y_test, proba[:, 1])), 4)

    # Credit-metric diagnostics, scorecardpy-style: KS, decile table, IV
    # screening, VIF collinearity and the training score distribution that
    # powers PSI drift monitoring (GET /ml/drift).
    metrics["ks"] = round(ks_statistic(y_test, proba[:, 1]), 4)
    metrics["decile_table"] = decile_table(y_test, proba[:, 1])
    metrics["iv"] = feature_quality(
        {name: X_arr[:, i] for i, name in enumerate(FEATURE_NAMES)}, y_arr
    )
    metrics["collinearity"] = vif_analysis(X_arr, FEATURE_NAMES)
    metrics["score_distribution"] = probability_distribution(
        clf.predict_proba(X_arr)[:, 1]
    )
    if model_type == SCORECARD_LR:
        metrics["scorecard"] = clf.export_rules()

    importances = sorted(
        zip(FEATURE_NAMES, clf.feature_importances_), key=lambda item: -item[1]
    )
    metrics["feature_importances"] = [
        {"feature": name, "importance": round(float(value), 4)}
        for name, value in importances
    ]
    return clf, metrics


def run_training(db: Session, *, model_type: str | None = None) -> TrainingResult:
    """Train a new model from all users and register it in ``ml_models``.

    ``model_type`` picks the GBDT backend (see ``build_classifier``); ``None``
    resolves to the best installed one via ``default_model_type()``.

    Raises ``TrainingNotEnoughDataError`` when fewer than ``MIN_TRAINING_ROWS``
    users can be scored, and ``TrainingError`` when the label distribution
    makes training impossible.
    """
    if model_type is None:
        model_type = default_model_type()

    users = db.scalars(select(User)).all()

    rows: list[tuple[list[float], int]] = []
    for user in users:
        try:
            metrics = compute_metrics(db, user)
            _, risk_level, _ = evaluate(metrics)
        except Exception:  # noqa: BLE001 - one broken user must not sink training
            continue
        label = 1 if risk_level == "low" else 0
        rows.append((build_feature_vector(metrics), label))

    if len(rows) < MIN_TRAINING_ROWS:
        raise TrainingNotEnoughDataError(
            f"Not enough data to train: {len(rows)} labelable user(s), "
            f"need at least {MIN_TRAINING_ROWS}. Let more users build history first."
        )

    clf, metrics = train_model(
        [row[0] for row in rows],
        [row[1] for row in rows],
        model_type=model_type,
    )

    version = next_version(db.scalars(select(MLModel.version)).all())
    artifact_dir = Path(settings.ML_MODEL_DIR) / version
    artifact_dir.mkdir(parents=True, exist_ok=True)
    # Store a POSIX path so the registry stays portable across OSes
    # (Windows stores backslashes, which break container/Linux loads).
    artifact_path = (artifact_dir / "model.joblib").as_posix()
    joblib.dump(clf, artifact_path)

    registry = MLModel(
        version=version,
        model_type=model_type,
        description=(
            f"{MODEL_TYPE_LABELS.get(model_type, model_type)} surrogate trained on "
            "the transparent rule-engine labels (low-risk band = score >= 720)."
        ),
        artifact_path=artifact_path,
        features=FEATURE_NAMES,
        metrics=metrics,
        training_rows=len(rows),
    )
    db.add(registry)
    db.commit()
    db.refresh(registry)

    return TrainingResult(
        version=registry.version,
        model_type=registry.model_type,
        training_rows=registry.training_rows,
        metrics=metrics,
        features=FEATURE_NAMES,
        trained_at=registry.trained_at,
    )


def next_version(existing: Sequence[str]) -> str:
    """Return the next registry version, e.g. ``ml-v4`` after ``[ml-v1, ml-v3]``."""
    max_number = 0
    for version in existing:
        if version.startswith("ml-v") and version[4:].isdigit():
            max_number = max(max_number, int(version[4:]))
    return f"ml-v{max_number + 1}"

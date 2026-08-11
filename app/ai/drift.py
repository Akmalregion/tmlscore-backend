"""Population drift monitoring for the latest registered model.

``drift_report`` compares the current score distribution (recomputed over
every scoreable user) against the training-time base distribution stored in
``ml_models.metrics["score_distribution"]`` using the Population Stability
Index. This is the standard early-warning signal for credit models: a rising
PSI means the applicant population has shifted and the surrogate's cutoffs may
no longer rank risk correctly.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.features import features_for_user
from app.ai.metrics import psi_distribution, psi_interpretation
from app.ai.predict import latest_model, load_model_artifact
from app.models.ml_model import MLModel
from app.models.user import User


class DriftNotAvailableError(Exception):
    """Raised when drift cannot be computed (no model / no base distribution)."""


# Bounded length of the drift history kept inside ml_models.metrics.
DRIFT_HISTORY_MAX_ENTRIES = 20


def append_drift_history(
    metrics: dict | None, report: dict, max_entries: int = DRIFT_HISTORY_MAX_ENTRIES
) -> dict:
    """Return a copy of ``metrics`` with the drift snapshot appended (bounded).

    Pure helper (no DB) so the bounding rule is unit-testable. The persisted
    list is ``drift_history`` — newest last — trimmed to ``max_entries`` rows.
    This is the lightweight alert-history store for the Telegram ``/alerts``
    command; it deliberately avoids a new table/migration.
    """
    metrics = dict(metrics or {})
    history = list(metrics.get("drift_history") or [])
    history.append(
        {
            "version": report["version"],
            "model_type": report["model_type"],
            "psi": report["psi"],
            "status": report["status"],
            "scored_rows": report["scored_rows"],
            "scored_at": report["scored_at"].isoformat(),
        }
    )
    metrics["drift_history"] = history[-max_entries:]
    return metrics


def _model_scores(db: Session, model: MLModel) -> list[float]:
    """P(low risk) for every scoreable user using the given artifact.

    Raises :class:`~app.ai.predict.ModelArtifactNotFoundError` when the
    registered artifact is missing on disk.
    """
    clf = load_model_artifact(model)
    scores: list[float] = []
    users = db.scalars(select(User)).all()
    for user in users:
        try:
            vector = features_for_user(db, user)
            scores.append(float(clf.predict_proba([vector])[0, 1]))
        except Exception:  # noqa: BLE001 - one broken user must not sink the report
            continue
    return scores


def drift_report(db: Session, *, version: str | None = None) -> dict:
    """PSI report of live scores vs the model's training-time distribution.

    ``version`` defaults to the latest registered model. Raises
    :class:`DriftNotAvailableError` when the model has no stored baseline
    (models trained before this feature shipped) or too few users can be
    scored.
    """
    if version is not None:
        model = db.scalar(select(MLModel).where(MLModel.version == version))
        if model is None:
            raise DriftNotAvailableError(f"Model {version!r} not found in the registry")
    else:
        model = latest_model(db)
        if model is None:
            raise DriftNotAvailableError(
                "No trained model is registered yet; run POST /ml/train first."
            )

    baseline = (model.metrics or {}).get("score_distribution")
    if not baseline or not baseline.get("props"):
        raise DriftNotAvailableError(
            f"Model {model.version} has no training score distribution; "
            "retrain it to enable drift monitoring."
        )

    scores = _model_scores(db, model)
    if len(scores) < 2:
        raise DriftNotAvailableError(
            "Not enough users to compare score distributions (need at least 2)."
        )

    psi_value, bins = psi_distribution(
        scores, baseline.get("splits", []), baseline.get("props", [])
    )
    report = {
        "version": model.version,
        "model_type": model.model_type,
        "psi": round(psi_value, 6),
        "status": psi_interpretation(psi_value),
        "training_rows": model.training_rows or 0,
        "scored_rows": len(scores),
        "bins": bins,
        "scored_at": datetime.now(timezone.utc),
    }
    # Lightweight alert history: append to the registry row's metrics JSON so
    # Telegram `/alerts` (and future monitoring dashboards) can list recent
    # snapshots without a new table. Bounded and failure-tolerant.
    model.metrics = append_drift_history(model.metrics, report)
    db.commit()
    return report

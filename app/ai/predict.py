"""Live prediction with the latest registered model.

``predict_user`` loads the most recently trained artifact, builds the shared
feature vector for the user, and persists the outcome in ``ai_predictions``.
The stored probability is P(low risk): users at or above 50% are labeled
``good``, below it ``attention``.
"""

import joblib
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.features import FEATURE_LABELS, features_for_user
from app.models.ai_prediction import AIPrediction
from app.models.ml_model import MLModel
from app.models.user import User

# Decision threshold on P(low risk).
GOOD_PROBABILITY = 0.5


class MLModelNotFoundError(Exception):
    """Raised when no model is registered yet."""


def latest_model(db: Session) -> MLModel | None:
    """Return the most recently registered model, or None."""
    return db.scalars(select(MLModel).order_by(MLModel.id.desc()).limit(1)).first()


def resolve_artifact_path(artifact_path: str) -> str:
    """Normalize a stored artifact path for the current OS.

    Historically models could be trained on Windows, which persists
    ``ml_artifacts\\ml-v1\\model.joblib`` with backslashes. Linux and macOS
    treat backslashes as literal filename characters, so those loads fail.
    Converting to POSIX separators first lets ``Path`` parse either form.
    """
    return str(Path(artifact_path.replace("\\", "/")))


class ModelArtifactNotFoundError(Exception):
    """Raised when a registered model's artifact file is missing on disk."""


def load_model_artifact(model: MLModel):
    """Load a registered model's artifact, with a clear error when it is gone.

    A registry row whose ``model.joblib`` was deleted or moved must never
    surface as a raw ``FileNotFoundError`` (500); callers get an actionable
    message telling them to re-run training.
    """
    artifact = resolve_artifact_path(model.artifact_path)
    if not Path(artifact).is_file():
        raise ModelArtifactNotFoundError(
            f"Artifact for registered model {model.version!r} is missing on disk "
            f"(expected at {model.artifact_path!r}). Run POST /ml/train to "
            "re-create it."
        )
    return joblib.load(artifact)


def predict_user(db: Session, user: User) -> AIPrediction:
    """Score one user with the latest model and persist the prediction.

    Raises ``MLModelNotFoundError`` when no trained model is registered yet,
    and ``ModelArtifactNotFoundError`` when the registered artifact is missing.
    """
    model = latest_model(db)
    if model is None:
        raise MLModelNotFoundError(
            "No trained model is registered yet; run POST /ml/train first."
        )

    clf = load_model_artifact(model)
    vector = features_for_user(db, user)
    # predict_proba columns follow sorted classes ([0, 1]) — index 1 is low risk.
    probability = float(clf.predict_proba([vector])[0, 1])
    label = "good" if probability >= GOOD_PROBABILITY else "attention"

    prediction = AIPrediction(
        user_id=user.id,
        prediction=label,
        confidence=round(probability * 100, 2),
        model_version=model.version,
    )
    db.add(prediction)
    db.commit()
    db.refresh(prediction)
    return prediction


def explain_scorecard(clf, vector: list[float]) -> dict | None:
    """Per-feature point breakdown for scorecard artifacts, else ``None``.

    ``scorecard_lr`` artifacts expose ``scorecard_points`` which decomposes
    the final score into ``constant + sum(feature points)``; every other model
    type returns ``None`` so the API simply omits the explanation.
    """
    if not hasattr(clf, "scorecard_points"):
        return None
    return clf.scorecard_points([vector])[0]


def scorecard_explanation_for_user(db: Session, user: User) -> dict | None:
    """“Why this score” breakdown using the latest scorecard_lr model.

    Each item is enriched with an Uzbek ``label`` for the dashboard; the raw
    internal feature key stays available as ``feature``.
    """
    model = latest_model(db)
    if model is None or model.model_type != "scorecard_lr":
        return None
    clf = load_model_artifact(model)
    points = explain_scorecard(clf, features_for_user(db, user))
    if points is None:
        return None
    for item in points["items"]:
        item["label"] = FEATURE_LABELS.get(item["feature"], item["feature"])
    return points


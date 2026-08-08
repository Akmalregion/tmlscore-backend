"""ML pipeline endpoints: /ml.

Admin-only model training, an append-only model registry, and per-user risk
predictions. Predictions are stored in ``ai_predictions`` and are ownership
scoped to the authenticated user.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.drift import DriftNotAvailableError, drift_report
from app.ai.predict import (
    MLModelNotFoundError,
    ModelArtifactNotFoundError,
    predict_user,
    scorecard_explanation_for_user,
)
from app.ai.registry import (
    RegisteredArtifactError,
    OrphanNotFoundError,
    delete_orphan_artifact,
    scan_artifacts,
)
from app.ai.train import (
    MODEL_TYPES,
    TrainingError,
    TrainingNotEnoughDataError,
    run_training,
)
from app.auth.deps import get_current_user, require_roles
from app.core.config import settings
from app.db.database import get_db
from app.models.ai_prediction import AIPrediction
from app.models.ml_model import MLModel
from app.models.user import User
from app.schemas.ml import (
    AIPredictionList,
    AIPredictionRead,
    ModelDriftRead,
    ModelMetrics,
    ModelRegistryRead,
    ScorecardExplanation,
    TrainingResultRead,
)
from app.schemas.auth import MessageResponse

router = APIRouter(prefix="/ml", tags=["ml"])


@router.post(
    "/train",
    response_model=TrainingResultRead,
    status_code=status.HTTP_201_CREATED,
)
def train_model(
    model_type: str | None = Query(
        default=None,
        pattern=f"^({'|'.join(MODEL_TYPES)})$",
        description=(
            "Backend to train: lightgbm, xgboost, catboost, gradient_boosting, "
            "or the interpretable scorecard_lr. Defaults to the best installed "
            "library."
        ),
    ),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
) -> TrainingResultRead:
    """Train a new model from all users and register it as the next version.

    Returns evaluation metrics (accuracy, precision, recall, F1, ROC-AUC and
    feature importances) so admins can compare versions before adopting one.
    """
    try:
        result = run_training(db, model_type=model_type)
    except TrainingNotEnoughDataError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except TrainingError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except (ImportError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    return TrainingResultRead(
        version=result.version,
        model_type=result.model_type,
        training_rows=result.training_rows,
        metrics=ModelMetrics(**result.metrics),
        features=result.features,
        trained_at=result.trained_at,
    )


@router.get("/models", response_model=list[ModelRegistryRead])
def list_models(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
) -> list[ModelRegistryRead]:
    """List every registered model version, newest first."""
    models = db.scalars(select(MLModel).order_by(MLModel.id.desc())).all()
    return [ModelRegistryRead.model_validate(model) for model in models]


@router.get("/models/{version}", response_model=ModelRegistryRead)
def get_model(
    version: str,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
) -> ModelRegistryRead:
    """Return one registered model version by its ``ml-vN`` version string."""
    model = db.scalar(select(MLModel).where(MLModel.version == version))
    if model is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Model not found"
        )
    return ModelRegistryRead.model_validate(model)


@router.get("/artifacts")
def artifact_report(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
) -> dict:
    """Compare the on-disk model directory with the ``ml_models`` registry.

    Reports three groups (Phase 2, Task 1):
    - ``registered``: every registry row with an ``on_disk`` flag,
    - ``orphan_files``: ``ml-v<N>`` artifacts on disk that no registry row
      references (safe to delete),
    - ``missing_files``: registry rows whose artifact was deleted/moved
      (re-run ``POST /ml/train`` to recover).
    """
    rows = db.scalars(select(MLModel).order_by(MLModel.id)).all()
    return scan_artifacts(settings.ML_MODEL_DIR, rows)


@router.delete("/artifacts/{version}", response_model=MessageResponse)
def delete_orphan(
    version: str,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
) -> MessageResponse:
    """Delete an orphan artifact version from disk.

    Only versions that are NOT in the ``ml_models`` registry can be removed —
    the only valid registered artifact is protected (``RegisteredArtifactError``
    → 409). Returns the removed path so admins can verify what happened.
    """
    rows = db.scalars(select(MLModel).order_by(MLModel.id)).all()
    try:
        removed = delete_orphan_artifact(settings.ML_MODEL_DIR, version, rows)
    except RegisteredArtifactError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except OrphanNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    return MessageResponse(message=f"Orphan artifact removed", detail={"path": removed})


@router.post(
    "/predict",
    response_model=AIPredictionRead,
    status_code=status.HTTP_201_CREATED,
)
def predict_me(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AIPredictionRead:
    """Predict the user's risk with the latest model and store the result.

    When the latest model is ``scorecard_lr``, the response also carries a
    per-feature “why this score” breakdown (``scorecard_points``).
    """
    try:
        prediction = predict_user(db, current_user)
    except MLModelNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except ModelArtifactNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    read = AIPredictionRead.model_validate(prediction)
    points = scorecard_explanation_for_user(db, current_user)
    if points is not None:
        read.scorecard_points = ScorecardExplanation(**points)
    return read


@router.get("/drift", response_model=ModelDriftRead)
def model_drift(
    version: str | None = Query(default=None, description="Model version (defaults to the latest)"),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
) -> ModelDriftRead:
    """PSI drift report: live score distribution vs the training baseline.

    The live population is rescored with the model and compared against the
    ``score_distribution`` recorded at training time. ``status`` is
    ``good`` (< 0.1), ``monitor`` (0.1–0.25) or ``action`` (>= 0.25).
    """
    try:
        report = drift_report(db, version=version)
    except DriftNotAvailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except ModelArtifactNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    return ModelDriftRead(**report)


@router.get("/predictions", response_model=AIPredictionList)
def my_predictions(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AIPredictionList:
    """List the user's prediction history, newest first."""
    total = (
        db.scalar(
            select(func.count())
            .select_from(AIPrediction)
            .where(AIPrediction.user_id == current_user.id)
        )
        or 0
    )
    items = db.scalars(
        select(AIPrediction)
        .where(AIPrediction.user_id == current_user.id)
        .order_by(AIPrediction.id.desc())
        .offset(skip)
        .limit(limit)
    ).all()
    return AIPredictionList(
        total=total, items=[AIPredictionRead.model_validate(item) for item in items]
    )


@router.get("/predictions/{prediction_id}", response_model=AIPredictionRead)
def get_prediction(
    prediction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AIPredictionRead:
    """Return one of the user's predictions; 404 when not owned."""
    prediction = db.scalar(
        select(AIPrediction).where(
            AIPrediction.id == prediction_id,
            AIPrediction.user_id == current_user.id,
        )
    )
    if prediction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Prediction not found"
        )
    return AIPredictionRead.model_validate(prediction)

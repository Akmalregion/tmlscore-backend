"""ML model registry: one row per trained and registered model version."""

from datetime import datetime

from sqlalchemy import JSON, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.database import Base


class MLModel(Base):
    """Metadata for one trained model artifact.

    Rows are append-only: every training run creates a new version, so older
    models stay queryable and can be re-activated later. The serialized
    classifier itself lives on disk at ``artifact_path``.
    """

    __tablename__ = "ml_models"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    version: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    model_type: Mapped[str] = mapped_column(String(50))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    artifact_path: Mapped[str] = mapped_column(String(500))
    # Ordered feature names consumed by the pipeline (mirrors ai/features.py).
    features: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # Evaluation results: accuracy, precision, recall, f1, roc_auc, importances.
    metrics: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    training_rows: Mapped[int] = mapped_column(Integer, default=0)
    trained_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

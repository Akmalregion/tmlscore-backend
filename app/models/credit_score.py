"""CreditScore model: a computed credit score snapshot for a user."""

from datetime import date, datetime

from sqlalchemy import Date, ForeignKey, Integer, String, TIMESTAMP, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.database import Base


class CreditScore(Base):
    """A credit score (300-850) computed for a user at a point in time."""

    __tablename__ = "credit_scores"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Score on the FICO-like 300-850 scale.
    score: Mapped[int] = mapped_column(Integer)
    # Risk level: low | medium | high | very_high
    risk_level: Mapped[str | None] = mapped_column(String(20), nullable=True)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    score_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    calculated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now()
    )

    user = relationship("User", back_populates="credit_scores")

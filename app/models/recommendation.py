"""Recommendation model: AI-generated financial advice for a user."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.database import Base


class Recommendation(Base):
    """A single actionable financial recommendation generated for a user."""

    __tablename__ = "recommendations"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    # Domain: savings | spending | debt | income
    recommendation_type: Mapped[str] = mapped_column(String(50))
    # Priority: high | medium | low
    priority: Mapped[str] = mapped_column(String(20), default="medium")
    # Estimated monthly impact in the user's base currency.
    potential_impact: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    # Predicted credit-score delta if the user follows the advice.
    estimated_score_improvement: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    is_applied: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    user = relationship("User", back_populates="recommendations")

"""SavingsGoal model: monthly savings targets ("Credit Builder").

Each goal tracks a target amount, the current accumulated amount, an optional
monthly contribution target and an optional deadline. Fulfilled goals power the
seventh credit-score factor (``savings_goals``).
"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Index, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.database import Base


class SavingsGoal(Base):
    """A single savings goal belonging to a user."""

    __tablename__ = "savings_goals"
    __table_args__ = (
        # Fast filtering of a user's goals by status (active/completed/paused).
        Index("ix_savings_goals_user_status", "user_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    target_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    current_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=0, nullable=False
    )
    # Optional planned monthly contribution (e.g. 500_000 so'm).
    monthly_target: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), nullable=True
    )
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Status: active | completed | paused
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user = relationship("User", back_populates="savings_goals")

    @property
    def progress(self) -> float:
        """Progress ratio current/target (0..1+); 1.0 means the goal is done.

        Exposed on the API through ``SavingsGoalRead`` so the dashboard can
        render a progress bar without an extra query.
        """
        if not self.target_amount:
            return 0.0
        return float(self.current_amount / self.target_amount)

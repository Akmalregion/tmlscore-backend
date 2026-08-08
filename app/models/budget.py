"""Budget model: monthly spending limits, optionally scoped to a category.

Implements the Karmon AI-style "Byudjet + alertlar" feature: a user defines
monthly limits (overall and/or per category) and TMLScore tracks progress and
sends approaching/exceeded alerts. The table itself only stores the plan —
the actual spent amounts are always computed live from ``transactions``.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.database import Base


class Budget(Base):
    """A monthly spending budget owned by a user.

    ``category_id`` is NULL for an overall budget that spans every expense
    category. At most one overall budget and at most one budget per category
    is allowed per user (enforced in the service layer, because PostgreSQL
    treats NULLs as distinct inside a unique constraint).
    """

    __tablename__ = "budgets"
    __table_args__ = (
        # Fast lookup of a user's budgets (optionally for one category).
        Index("ix_budgets_user_category", "user_id", "category_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # NULL = overall budget; otherwise the budget targets one expense category.
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="CASCADE"), nullable=True, index=True
    )
    # Optional display label (falls back to the category name in the API).
    name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # How much may be spent per calendar month.
    monthly_limit: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    # Alert fires once utilisation reaches this percentage (default 80%).
    alert_threshold_pct: Mapped[int] = mapped_column(
        Integer, default=80, nullable=False
    )
    # Disabled budgets are kept but not tracked/alarmed.
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user = relationship("User", back_populates="budgets")
    category_ref = relationship("Category")

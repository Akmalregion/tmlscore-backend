"""Debt model: track personal borrowings and lendings.

A debt is either ``borrowed`` (the user owes money to a counterparty) or
``lent`` (a counterparty owes money to the user). ``remaining`` tracks the
outstanding balance after partial payments; ``status`` is derived from
payments and the due date (``active`` | ``paid`` | ``overdue``).
"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, DateTime, ForeignKey, Index, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.database import Base


class Debt(Base):
    """A single personal debt belonging to a user."""

    __tablename__ = "debts"
    __table_args__ = (
        # Fast filtering of a user's debts by status (active/overdue/paid).
        Index("ix_debts_user_status", "user_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Direction: borrowed (men qarzdorman) | lent (menga qarzdorlar).
    direction: Mapped[str] = mapped_column(String(10), nullable=False)
    # Counterparty name: a person, a bank, a store, ...
    counterparty: Mapped[str] = mapped_column(String(255), nullable=False)
    # Original amount and the outstanding balance.
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    remaining: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    # When the debt should be settled; overdue is derived from this.
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    # Status: active | paid | overdue
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user = relationship("User", back_populates="debts")

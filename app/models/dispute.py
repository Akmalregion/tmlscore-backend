"""Dispute model: a user-submitted correction request about their own data.

A dispute is the user's way of saying "this information is wrong" — an
incorrect transaction, an incorrect debt, wrong profile/financial
information, a suspicious score factor or an unauthorized activity. The
module is deliberately a *foundation* (no full compliance workflow yet):
it stores the request and a status lifecycle so a normal user can open and
track a dispute.

Status lifecycle: ``OPEN`` -> ``UNDER_REVIEW`` -> ``RESOLVED`` | ``REJECTED``.
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.database import Base

# Allowed dispute types (ordered tuple so API enums stay deterministic).
DISPUTE_TYPES = (
    "incorrect_transaction",
    "incorrect_debt",
    "incorrect_financial_information",
    "incorrect_score_factor",
    "unauthorized_activity",
    "other",
)

# Allowed status lifecycle, in display order.
DISPUTE_STATUSES = ("OPEN", "UNDER_REVIEW", "RESOLVED", "REJECTED")


class Dispute(Base):
    """A single data-dispute request belonging to a user."""

    __tablename__ = "disputes"
    __table_args__ = (
        # Fast lookup of a user's disputes for the list view.
        Index("ix_disputes_user_created", "user_id", "created_at"),
        # Fast filtering by status for the current user.
        Index("ix_disputes_user_status", "user_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # One of ``DISPUTE_TYPES`` (validated by the service + schema).
    type: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    # One of ``DISPUTE_STATUSES``; new disputes always start OPEN.
    status: Mapped[str] = mapped_column(
        String(20), default="OPEN", nullable=False, index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user = relationship("User", back_populates="disputes")

"""FinancingContract model — halal financing agreements (Phase 4, Faza 5/6).

Unlike the dormant conventional ``loans`` table, this table stores Shariah-
compliant financing contracts: Murabaha (cost-plus, disclosed markup, fixed
installments) and Ijara (lease-to-own with rental + final ownership transfer).
Contracts are recorded for planning/education purposes — the platform does not
execute real money transfers.

Phase 5 (Governance workflow) extends the table with a status machine
(draft → submitted → under_review → approved_sim | rejected, plus cancelled)
and an internal audit trail. ``approved_sim`` is a **product-simulated**
decision only — it is never a bank approval, a fatwa or funding.
"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    TIMESTAMP,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.database import Base


class FinancingContract(Base):
    """A halal financing contract owned by a user."""

    __tablename__ = "financing_contracts"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # murabaha | ijara
    product_type: Mapped[str] = mapped_column(String(20), nullable=False)
    # draft | submitted | under_review | approved_sim | rejected | cancelled
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    asset_name: Mapped[str] = mapped_column(String(200))
    asset_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    # --- Murabaha ---
    markup_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    markup_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    total_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    installments: Mapped[int | None] = mapped_column(Integer, nullable=True)
    installment_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )

    # --- Ijara ---
    rental_monthly: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    lease_term_months: Mapped[int | None] = mapped_column(Integer, nullable=True)

    advance_payment: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0")
    )
    remaining_balance: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # --- Phase 5 governance ---
    # The admin who last transitioned the contract (under_review / approved_sim /
    # rejected). NULL while the contract is still a user-owned draft.
    reviewer_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # Mandatory for "rejected", optional otherwise. Always an internal review
    # note — never a Shariah ruling.
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    user = relationship(
        "User", foreign_keys=[user_id], back_populates="financing_contracts"
    )
    reviewer = relationship("User", foreign_keys=[reviewer_id])

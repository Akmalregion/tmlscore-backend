"""FinancingContract model — halal financing agreements (Phase 4, Faza 5/6).

Unlike the dormant conventional ``loans`` table, this table stores Shariah-
compliant financing contracts: Murabaha (cost-plus, disclosed markup, fixed
installments) and Ijara (lease-to-own with rental + final ownership transfer).
Contracts are recorded for planning/education purposes — the platform does not
execute real money transfers.
"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, ForeignKey, Integer, Numeric, String, TIMESTAMP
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
    # draft | active | completed | cancelled
    status: Mapped[str] = mapped_column(String(20), default="draft")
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

    user = relationship("User", back_populates="financing_contracts")

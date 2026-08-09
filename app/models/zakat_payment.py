"""ZakatPayment model: a recorded zakat payment for a period (Phase 4)."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import ForeignKey, Integer, Numeric, String, Text, TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.database import Base


class ZakatPayment(Base):
    """A zakat payment the user recorded as paid for a given year.

    Phase 4 (Zakat depth): lets users mark their obligation as paid so the
    dashboard can show due / paid / remaining for the current period and the
    kambag'al (poor-share) breakdown is honest — every recorded amount is
    assumed to be distributed to the 8 eligible asnaf categories.
    """

    __tablename__ = "zakat_payments"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    # Zakat period year (e.g. 2026) — one payment per year is the norm.
    period_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    paid_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now()
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    user = relationship("User", back_populates="zakat_payments")

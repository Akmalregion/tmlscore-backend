"""PaymentCard model: a user's linked payment card.

Security-first design: the full card number (PAN) is **never** stored. Only
the last four digits and an optional masked representation (e.g.
``8600 **** **** 1234``) are persisted, so a database leak cannot expose
usable card data. Card state (freeze/lock, limits, online-payment toggle) is
stored locally as a placeholder for a future bank-API integration: these
values simulate what the bank would enforce once the API is wired up.
"""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.database import Base


class PaymentCard(Base):
    """A card the user manages inside TMLScore."""

    __tablename__ = "payment_cards"
    __table_args__ = (
        # Fast lookup of a user's cards, including the single-default rule.
        Index("ix_payment_cards_user_default", "user_id", "is_default"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Display label the user can rename (e.g. "Asosiy karta").
    name: Mapped[str] = mapped_column(String(100), default="My Card")
    # debit | credit
    card_type: Mapped[str] = mapped_column(String(20), default="debit")
    # Payment network: humo | uzcard | visa | mastercard (None when unknown).
    network: Mapped[str | None] = mapped_column(String(20), nullable=True)
    bank_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    card_holder: Mapped[str | None] = mapped_column(String(150), nullable=True)
    # Only the last four digits of the PAN (full number is never stored).
    last4: Mapped[str] = mapped_column(String(4))
    # Optional masked full number for display: "8600 **** **** 1234".
    masked_number: Mapped[str | None] = mapped_column(String(30), nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="UZS")
    # Card-face design accent key (indigo | violet | emerald | sunset | ocean | slate).
    color: Mapped[str] = mapped_column(String(30), default="indigo")
    # Exactly one card per user may be default.
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    # active | frozen | locked | closed — bank integration placeholder.
    status: Mapped[str] = mapped_column(String(20), default="active")
    # Spending-limit placeholders (None = no limit configured).
    daily_spending_limit: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    monthly_spending_limit: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    # Placeholder for the bank-API online-payment switch.
    online_payments: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user = relationship("User", back_populates="cards")
    transactions = relationship("Transaction", back_populates="card")

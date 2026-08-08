"""Transaction model: a single money movement (income or expense)."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    TIMESTAMP,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.database import Base


class Transaction(Base):
    """A financial transaction belonging to a user."""

    __tablename__ = "transactions"
    __table_args__ = (
        # Fast lookup of a user's history for the dashboard / score engine.
        Index("ix_transactions_user_date", "user_id", "transaction_date"),
        # Enforces one record per (user, canonical row) for CSV de-duplication.
        Index(
            "uq_transactions_user_dedup",
            "user_id",
            "dedup_hash",
            unique=True,
            postgresql_where=text("dedup_hash IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # Optional link to the payment card the transaction was made with. Deleted
    # cards leave the transaction intact (SET NULL) so history is preserved.
    card_id: Mapped[int | None] = mapped_column(
        ForeignKey("payment_cards.id", ondelete="SET NULL"), nullable=True, index=True
    )
    transaction_date: Mapped[datetime] = mapped_column(
        TIMESTAMP, server_default=func.now(), index=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    # Income or expense.
    transaction_type: Mapped[str] = mapped_column(String(20))
    currency: Mapped[str] = mapped_column(String(10), default="UZS")
    merchant_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Denormalized legacy category label (kept for backwards compatibility).
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Origin of the record: manual | csv
    source: Mapped[str] = mapped_column(String(20), default="manual")
    # SHA-256 de-duplication hash (user, date, amount, merchant) for CSV imports.
    dedup_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user = relationship("User", back_populates="transactions")
    category_ref = relationship("Category")
    card = relationship("PaymentCard", back_populates="transactions")


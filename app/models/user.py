"""User model — the core identity of the TMLScore platform."""

from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, Date, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.database import Base


class User(Base):
    """A registered user of the TMLScore platform."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    phone: Mapped[str] = mapped_column(String(30))
    birth_date: Mapped[date] = mapped_column(Date)
    # PII. Public-launch policy (Phase 7): when COLLECT_PASSPORT=false the API
    # never stores a passport number, so the column is nullable. Dev/demo keeps
    # populating it. Multiple NULLs are allowed in PostgreSQL/SQLite unique
    # indexes, so the unique constraint stays safe for passport-less users.
    # Width is 512 so Fernet ciphertext (enc:v1:...) fits; plaintext inputs
    # remain <= 20 chars at the schema layer.
    passport_number: Mapped[str | None] = mapped_column(
        String(512), unique=True, index=True, nullable=True
    )
    monthly_income: Mapped[int] = mapped_column(BigInteger)
    employment_status: Mapped[str] = mapped_column(String(50))
    hashed_password: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # --- Auth / access control ---
    # Role: user | admin
    role: Mapped[str] = mapped_column(String(20), default="user", index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    avatar_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # --- Audit timestamps ---
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # --- Relationships ---
    credit_scores = relationship(
        "CreditScore", back_populates="user", cascade="all, delete-orphan"
    )
    loans = relationship("Loan", back_populates="user", cascade="all, delete-orphan")
    transactions = relationship(
        "Transaction", back_populates="user", cascade="all, delete-orphan"
    )
    ai_predictions = relationship(
        "AIPrediction", back_populates="user", cascade="all, delete-orphan"
    )
    recommendations = relationship(
        "Recommendation", back_populates="user", cascade="all, delete-orphan"
    )
    uploaded_files = relationship(
        "UploadedFile", back_populates="user", cascade="all, delete-orphan"
    )
    audit_logs = relationship("AuditLog", back_populates="user")
    sessions = relationship("Session", back_populates="user", cascade="all, delete-orphan")
    refresh_tokens = relationship(
        "RefreshToken", back_populates="user", cascade="all, delete-orphan"
    )
    categories = relationship("Category", back_populates="user")
    cards = relationship(
        "PaymentCard", back_populates="user", cascade="all, delete-orphan"
    )
    budgets = relationship(
        "Budget", back_populates="user", cascade="all, delete-orphan"
    )
    preference = relationship(
        "UserPreference",
        back_populates="user",
        cascade="all, delete-orphan",
        uselist=False,
    )
    notifications = relationship(
        "Notification", back_populates="user", cascade="all, delete-orphan"
    )
    debts = relationship("Debt", back_populates="user", cascade="all, delete-orphan")
    disputes = relationship(
        "Dispute", back_populates="user", cascade="all, delete-orphan"
    )
    savings_goals = relationship(
        "SavingsGoal", back_populates="user", cascade="all, delete-orphan"
    )
    zakat_payments = relationship(
        "ZakatPayment", back_populates="user", cascade="all, delete-orphan"
    )
    financing_contracts = relationship(
        "FinancingContract",
        back_populates="user",
        cascade="all, delete-orphan",
        foreign_keys="FinancingContract.user_id",
    )

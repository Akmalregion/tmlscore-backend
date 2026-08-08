"""Legacy ``loans`` table — deliberately dormant (PATH A decision, Phase 1).

The TMLScore roadmap targets Shariah-conscious financing (Murabaha, Ijara).
``interest_rate`` is a conventional/riba-style field, so this table is NOT
exposed as an interest-bearing credit product API. It is only read by the
financing-readiness estimate (``GET /loans/eligibility``) so any historical
active loan rows contribute their scheduled monthly payment to the user's
debt-to-income picture.

Real financing products (halal contracts) land in the Islamic phases on a
dedicated ``financing_contracts`` model; until then user liabilities are
tracked on the ``debts`` table instead. No conventional loan CRUD is planned.
"""

from sqlalchemy import Column, Date, ForeignKey, Integer, Numeric, String, TIMESTAMP
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.db.database import Base


class Loan(Base):
    """Legacy conventional-loan row (dormant). Reserved for future Shariah phases."""

    __tablename__ = "loans"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    loan_amount = Column(Numeric(12, 2), nullable=False)
    interest_rate = Column(Numeric(5, 2), nullable=False)
    loan_term_months = Column(Integer, nullable=False)
    monthly_payment = Column(Numeric(12, 2))
    remaining_balance = Column(Numeric(12, 2))
    status = Column(String(20), default="active")
    issued_at = Column(TIMESTAMP, server_default=func.now())
    due_date = Column(Date)

    user = relationship("User", back_populates="loans")

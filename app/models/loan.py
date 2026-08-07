from sqlalchemy import Column, Date, ForeignKey, Integer, Numeric, String, TIMESTAMP
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.db.database import Base


class Loan(Base):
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

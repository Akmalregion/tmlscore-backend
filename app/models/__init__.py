"""SQLAlchemy models.

Importing every model here ensures ``Base.metadata`` is fully populated
before Alembic (autogenerate) and the application inspect the schema.
"""

from .ai_prediction import AIPrediction
from .audit_log import AuditLog
from .budget import Budget
from .category import Category
from .credit_score import CreditScore
from .debt import Debt
from .dispute import Dispute
from .financing_contract import FinancingContract
from .loan import Loan
from .ml_model import MLModel
from .notification import Notification
from .payment_card import PaymentCard
from .recommendation import Recommendation
from .refresh_token import RefreshToken
from .savings_goal import SavingsGoal
from .session import Session
from .transaction import Transaction
from .uploaded_file import UploadedFile
from .user import User
from .user_preference import UserPreference
from .zakat_payment import ZakatPayment

__all__ = [
    "AIPrediction",
    "AuditLog",
    "Budget",
    "Category",
    "CreditScore",
    "Debt",
    "Dispute",
    "FinancingContract",
    "Loan",
    "MLModel",
    "Notification",
    "PaymentCard",
    "Recommendation",
    "RefreshToken",
    "SavingsGoal",
    "Session",
    "Transaction",
    "UploadedFile",
    "User",
    "UserPreference",
    "ZakatPayment",
]

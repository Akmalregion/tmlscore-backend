"""Net worth service: assets (cash + savings) minus liabilities (debts).

Phase 1 implements the simple, transparent definition from the roadmap:
- assets     = lifetime transaction net balance + savings-goal balances
- liabilities = outstanding borrowed debts (``debts`` where the user owes)
- net worth  = assets - liabilities — reported as-is (it may be negative;
  that is honest information, unlike the zakat calculator which clamps to 0).

Loans are intentionally NOT included: the ``loans`` table is dormant
conventional data (PATH A decision, Phase 1) — real financing liabilities
arrive with the halal product phases (Murabaha/Ijara). This service reuses
the same summary helpers as the zakat calculator without coupling to it.
"""

from decimal import Decimal

from sqlalchemy.orm import Session

from app.repositories.debt_repository import DebtRepository
from app.repositories.savings_goal_repository import SavingsGoalRepository
from app.services.transaction_service import summarize_transactions

ZERO = Decimal("0")


def compute_net_worth(db: Session, user_id: int) -> dict:
    """Compute the user's net worth snapshot (assets, liabilities, net)."""
    balance = summarize_transactions(db, user_id)["net"]
    savings = SavingsGoalRepository(db).stats_for_user(user_id)["total_saved"]
    liabilities = DebtRepository(db).summary_for_user(user_id)["total_payable"]

    total_assets = balance + savings
    net_worth = total_assets - liabilities

    return {
        "cash_balance": balance,
        "savings_balance": savings,
        "total_assets": total_assets,
        "total_liabilities": liabilities,
        "net_worth": net_worth,
    }

"""Loan endpoints: /loans.

Currently exposes the Approval Odds (P1 #5) estimate: how likely a lender would
approve the authenticated user, based on the same transparent metrics as the
credit score (score level, income, debt-to-income, data depth).
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.loan import EligibilityFactor, LoanEligibility
from app.services.loan_service import compute_eligibility

router = APIRouter(prefix="/loans", tags=["loans"])


@router.get("/eligibility", response_model=LoanEligibility)
def loan_eligibility(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> LoanEligibility:
    """Estimate the user's credit approval probability (Approval Odds).

    The estimate is computed live from the latest credit score, declared
    monthly income, open loans and borrowed debts. It is a transparent
    rule-based estimate, not a lending decision.
    """
    result = compute_eligibility(db, current_user)
    result["factors"] = [EligibilityFactor(**f) for f in result["factors"]]
    return LoanEligibility(**result)

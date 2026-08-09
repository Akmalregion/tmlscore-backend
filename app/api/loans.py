"""Loan endpoints: /loans — financing readiness (Approval Odds), read-only.

PATH A decision (Phase 1): this router exposes NO conventional loan CRUD.
``interest_rate``-based credit products are out of scope for an
ethical/Shariah-conscious roadmap, so the only endpoint is the generic
financing-readiness estimate: how likely a lender would approve the user,
based on the same transparent metrics as the credit score (score level,
income, debt-to-income, data depth). Halal financing products arrive in the
Islamic phases (Murabaha/Ijara).
"""

from fastapi import APIRouter, Depends, Query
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
    lang: str = Query(default="uz", pattern="^(uz|ru|en)$"),
) -> LoanEligibility:
    """Estimate the user's credit approval probability (Approval Odds).

    The estimate is computed live from the latest credit score, declared
    monthly income, open loans and borrowed debts. It is a transparent
    rule-based estimate, not a lending decision. Since Phase 4 the payload
    also reports whether the profile is a Shariah (riba-free) candidate for
    halal financing products.
    """
    result = compute_eligibility(db, current_user, lang=lang)
    result["factors"] = [EligibilityFactor(**f) for f in result["factors"]]
    return LoanEligibility(**result)

"""Light financial-education tools: /tools.

Phase 2, Task 4 — the preferred Option A calculator: pure financing-readiness
math ("To'lov qobiliyati") on the user's own metrics. No interest-rate math,
no product offer, no Shariah/halal claims — the response carries an explicit
disclaimer. Ownership-scoped to the authenticated user.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.services.affordability_service import compute_affordability

router = APIRouter(prefix="/tools", tags=["tools"])


@router.get("/affordability")
def my_affordability(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    """Estimate the caller's sustainable monthly payment capacity.

    Honest, rule-based financing readiness: observed vs declared income, the
    estimated monthly debt burden and a recommended maximum installment.
    Deliberately NOT an interest calculation and NOT a halal product offer.
    """
    return compute_affordability(db, current_user)

"""Financial profile endpoint: /financial-profile (Faza 2.1 aggregate).

Authenticated users read their own consolidated financial snapshot —
income, expenses, DTI, savings rate, net worth, on-time payment, data depth
and Islamic factors. Ownership-scoped: every number is derived from the
current user's data at request time.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.financial_profile import FinancialProfileRead
from app.services.financial_profile_service import compute_financial_profile

router = APIRouter(prefix="/financial-profile", tags=["financial-profile"])


@router.get("", response_model=FinancialProfileRead)
def my_financial_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    lang: str = Query(default="uz", pattern="^(uz|ru|en)$"),
) -> FinancialProfileRead:
    """Consolidated financial-profile snapshot (Faza 2.1).

    Aggregates the existing transparent metrics into one read model: income,
    expenses, DTI, savings rate, net worth, on-time payment, data depth and
    Islamic (zakat + riba-awareness) factors. No redundant storage — every
    value is recomputed live from transactions + profile.
    """
    return FinancialProfileRead(
        **compute_financial_profile(db, current_user, lang=lang)
    )

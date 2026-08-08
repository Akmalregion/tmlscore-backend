"""API endpoints for the financial-health (Moliyaviy salomatlik) report."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.financial_health import FinancialHealthRead
from app.services.financial_health_service import compute_financial_health

router = APIRouter(prefix="/financial-health", tags=["financial-health"])


@router.get("", response_model=FinancialHealthRead)
def my_financial_health(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    lang: str = Query(default="uz", pattern="^(uz|ru|en)$"),
) -> FinancialHealthRead:
    """Financial-health report built from the user's own data (Phase 3).

    Composes existing transparent metrics into five pillars (liquidity,
    leverage, savings discipline, score standing, data quality). No new ML
    and no financial-product claims.
    """
    return FinancialHealthRead(**compute_financial_health(db, current_user, lang=lang))

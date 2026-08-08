"""Financial Report endpoints: /financial-report.

One consolidated, explainable financial report for the authenticated user:
profile, cash flow, savings, debt, score + factors + change explanation,
financial health, recommendations and financing readiness — each marked with
its data source. Ownership-scoped like every other endpoint.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.financial_report import FinancialReportRead
from app.services.financial_report_service import build_financial_report

router = APIRouter(prefix="/financial-report", tags=["financial-report"])


@router.get("", response_model=FinancialReportRead)
def my_financial_report(
    lang: str = Query(default="uz", pattern="^(uz|ru|en)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FinancialReportRead:
    """Return the current user's consolidated financial report.

    Composes the existing rule-based services (credit score, financial health,
    affordability, eligibility, recommendations) — no new scoring engine, no
    LLM, no bureau claims. Financing readiness is always marked as an estimate.
    """
    return FinancialReportRead(**build_financial_report(db, current_user, lang=lang))

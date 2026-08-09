"""Pydantic schemas for the /financial-report endpoint.

The consolidated report composes data from the existing services
(credit score, financial health, affordability, eligibility, recommendations,
net worth helpers) into one ownership-scoped payload. Nested sections are
deliberately free-form ``dict`` fields: they are produced by services that
already validate their own shapes, and this schema only guarantees the outer
contract every consumer can rely on.
"""

from datetime import datetime

from pydantic import BaseModel


class FinancialReportRead(BaseModel):
    """One consolidated financial report for the authenticated user."""

    generated_at: datetime
    lang: str
    disclaimer: str
    profile: dict
    cashflow: dict
    savings: dict
    debt: dict
    score: dict
    health: dict
    recommendations: dict
    financing_readiness: dict
    ml: dict
    # Phase 4: Shariah-awareness snapshot (educational, never a ruling).
    islamic: dict | None = None
    # Section -> source marker (USER_PROVIDED | IMPORTED | CALCULATED |
    # MODEL_DERIVED) so every number can be traced back to where it came from.
    data_sources: dict[str, str]

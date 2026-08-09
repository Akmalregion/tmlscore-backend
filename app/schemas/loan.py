"""Pydantic schemas for the /loans endpoints (Approval Odds)."""

from decimal import Decimal

from pydantic import BaseModel


class EligibilityFactor(BaseModel):
    """One factor that shapes the approval probability."""

    key: str
    label: str
    # good | fair | poor | neutral
    status: str
    # positive | negative | neutral
    impact: str
    description: str


class LoanEligibility(BaseModel):
    """Approval Odds response (Credit Karma-style probability)."""

    score: int | None = None
    risk_level: str | None = None
    monthly_income: Decimal = Decimal("0")
    monthly_debt_payment: Decimal = Decimal("0")
    debt_to_income_ratio: Decimal | None = None
    # Estimated approval probability as a percentage (0-100).
    probability: int
    # high | medium | low
    grade: str
    label: str
    factors: list[EligibilityFactor] = []
    reasons: list[str] = []
    next_steps: list[str] = []
    # Shariah-conscious flag (Phase 4): True when the profile has no active
    # interest-bearing (riba) loans — a candidate for halal financing products.
    is_halal_candidate: bool = False
    # Localized explanation of the halal-candidate flag.
    halal_note: str = ""

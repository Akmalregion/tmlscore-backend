"""Pydantic schemas for the /financial-health endpoint."""

from pydantic import BaseModel


class HealthPillar(BaseModel):
    """One financial-health pillar with its status and an actionable tip."""

    key: str
    label: str
    status: str  # good | attention | weak
    status_label: str
    value: str
    tip: str
    link: str  # frontend view name to navigate to for action


class OverallHealth(BaseModel):
    """Aggregate 0-100 health score with a plain-language summary."""

    status: str  # good | attention | weak
    status_label: str
    # Finer five-level band (excellent | good | fair | needs_attention |
    # critical) mapped from the same 0-100 score, for the report + dashboard.
    band: str | None = None
    band_label: str | None = None
    score: int  # 0-100
    summary: str


class FinancialHealthRead(BaseModel):
    """Full financial-health report: overall score + the five pillars."""

    overall: OverallHealth
    pillars: list[HealthPillar]
    lang: str

"""Pydantic schemas for the /credit-scores endpoints."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict


class CreditScoreRead(BaseModel):
    """One computed score snapshot (300-850 FICO-like scale)."""

    id: int
    user_id: int
    score: int
    risk_level: str | None = None
    explanation: str | None = None
    # The explanation split into individual bullet points for easy rendering.
    explanation_points: list[str] = []
    model_version: str | None = None
    score_date: date | None = None
    calculated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class CreditScoreList(BaseModel):
    """Paginated score history, newest first."""

    total: int
    items: list[CreditScoreRead]


class ScoreFactor(BaseModel):
    """One factor of the credit score with its contribution and upside."""

    key: str
    label: str
    description: str
    tip: str
    subscore: int
    weight: float
    status: str
    points_contribution: int
    target_subscore: int
    improvement_potential: int


class ScoreFactorBreakdown(BaseModel):
    """Structured 'why is my score X' answer (Credit Karma-style)."""

    score: int
    risk_level: str
    factors: list[ScoreFactor]


class SimulationFactorDelta(BaseModel):
    """Per-factor change shown in the what-if simulator."""

    key: str
    label: str
    current_subscore: int
    simulated_subscore: int
    delta: int


class ScoreSimulation(BaseModel):
    """'What-if' simulation: current vs adjusted 300-850 score."""

    current_score: int
    current_risk_level: str
    simulated_score: int
    simulated_risk_level: str
    estimated_change: int
    factors: list[SimulationFactorDelta]

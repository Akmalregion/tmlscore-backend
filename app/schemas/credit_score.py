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

    # ``model_version`` is an API field, not a Pydantic namespace guard.
    model_config = ConfigDict(from_attributes=True, protected_namespaces=())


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


class ChecklistItem(BaseModel):
    """One actionable checklist entry tied to a weak score factor."""

    factor_key: str
    label: str
    tip: str
    improvement_potential: int


class ScoreFactorBreakdown(BaseModel):
    """Structured 'why is my score X' answer (Credit Karma-style).

    Phase 3 adds ``summary`` (one plain-language paragraph), the factors
    ranked ``weakest_to_strongest`` and an actionable ``checklist`` so the
    breakdown is not just numbers.
    """

    score: int
    risk_level: str
    factors: list[ScoreFactor]
    summary: str | None = None
    weakest_to_strongest: list[str] = []
    checklist: list[ChecklistItem] = []


class SimulationFactorDelta(BaseModel):
    """Per-factor change shown in the what-if simulator."""

    key: str
    label: str
    current_subscore: int
    simulated_subscore: int
    delta: int


class ScoreChangeExplanation(BaseModel):
    """Honest explanation of the score move between the last two snapshots.

    ``reason_available`` is ``False`` (and the text says "Reason unavailable")
    whenever the engine cannot honestly attribute the move — e.g. no previous
    snapshot, different model versions, or no factor breakdown to point at.
    """

    has_score: bool
    previous_score: int | None = None
    current_score: int | None = None
    delta: int | None = None
    # up | down | unchanged | none
    direction: str = "none"
    reason_available: bool = False
    explanation: str
    # Current factor sub-scores ranked weakest -> strongest (drivers reference,
    # never a claim that a factor caused a past change).
    drivers: list[dict] = []
    score_date: date | None = None
    model_version: str | None = None

    # ``model_version`` is an API field, not a Pydantic namespace guard.
    model_config = ConfigDict(protected_namespaces=())


class ScoreSimulation(BaseModel):
    """'What-if' simulation: current vs adjusted 300-850 score."""

    current_score: int
    current_risk_level: str
    simulated_score: int
    simulated_risk_level: str
    estimated_change: int
    factors: list[SimulationFactorDelta]

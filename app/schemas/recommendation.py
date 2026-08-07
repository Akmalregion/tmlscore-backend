"""Pydantic schemas for the /recommendations endpoints."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class RecommendationRead(BaseModel):
    """One personalized financial recommendation."""

    id: int
    user_id: int
    title: str
    description: str
    # Domain: savings | spending | debt | income | data
    recommendation_type: str
    # Priority: high | medium | low
    priority: str
    # Estimated monthly impact in the user's base currency.
    potential_impact: Decimal | None = None
    # Predicted credit-score delta if the user follows the advice.
    estimated_score_improvement: int | None = None
    is_read: bool = False
    is_applied: bool = False
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class RecommendationList(BaseModel):
    """Paginated list of recommendations."""

    total: int
    items: list[RecommendationRead]


class RecommendationGenerate(BaseModel):
    """Result of regenerating recommendations for the current score."""

    score: int
    risk_level: str
    total: int
    items: list[RecommendationRead]


class RecommendationUpdate(BaseModel):
    """Mutable flags on a recommendation (mark read / applied)."""

    is_read: bool | None = None
    is_applied: bool | None = None


class FactorGain(BaseModel):
    """How much a single factor contributes to the forecast improvement."""

    factor: str
    current_subscore: int
    potential_subscore: int
    points_gain: int


class ScoreForecast(BaseModel):
    """'What if' simulation of the 300-850 score after following the advice."""

    current_score: int
    forecast_score: int
    estimated_improvement: int
    current_risk_level: str
    forecast_risk_level: str
    factor_gains: list[FactorGain]

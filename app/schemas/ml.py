"""Pydantic schemas for the /ml endpoints."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class FeatureImportance(BaseModel):
    """One feature's contribution to the model (higher = more influential)."""

    feature: str
    importance: float


class KSDecileRow(BaseModel):
    """One row of the KS/decile population table (scorecardpy-style)."""

    bucket: int
    min_proba: float
    max_proba: float
    count: int
    good: int
    bad: int
    bad_rate: float
    cum_good_pct: float
    cum_bad_pct: float
    ks: float


class IVItem(BaseModel):
    """One feature's IV/Gini screening result (higher IV = more predictive)."""

    feature: str
    iv: float
    gini: float | None = None
    unique: int


class VIFItem(BaseModel):
    """One feature's variance inflation factor (>= 10 signals collinearity)."""

    feature: str
    vif: float


class ScoreDistribution(BaseModel):
    """Training-time score distribution used as the PSI drift baseline."""

    splits: list[float]
    props: list[float]
    bins: list[str] = []


class ScorecardScale(BaseModel):
    """Scorecard point scaling: score = offset - factor * log(odds)."""

    base_score: float
    base_odds: float
    pdo: float
    score_min: float
    score_max: float
    constant_points: float


class ScorecardBin(BaseModel):
    """One WOE bin: encoded weight plus raw good/bad counts."""

    woe: float
    good: int
    bad: int


class ScorecardFeatureRule(BaseModel):
    """One feature's scorecard rule: logistic coefficient + WOE bins."""

    feature: str
    coefficient: float
    intercept: float
    iv: float
    monotonic: bool
    bins: list[ScorecardBin]


class ScorecardRules(BaseModel):
    """Serialized scorecard rules stored in the model registry metrics."""

    scale: ScorecardScale
    features: list[ScorecardFeatureRule]


class ScorecardPoint(BaseModel):
    """One feature's attributable points for a single prediction."""

    feature: str
    woe: float
    coefficient: float
    points: float
    label: str | None = None


class ScorecardExplanation(BaseModel):
    """“Why this score” breakdown: constant + per-feature points."""

    score: float
    constant: float
    items: list[ScorecardPoint]


class ModelMetrics(BaseModel):
    """Evaluation results of one training run."""

    accuracy: float
    precision: float
    recall: float
    f1: float
    roc_auc: float | None = None
    ks: float | None = None
    decile_table: list[KSDecileRow] | None = None
    iv: list[IVItem] | None = None
    collinearity: list[VIFItem] | None = None
    score_distribution: ScoreDistribution | None = None
    scorecard: ScorecardRules | None = None
    feature_importances: list[FeatureImportance]


class TrainingResultRead(BaseModel):
    """Response of POST /ml/train: the freshly registered version."""

    version: str
    model_type: str
    training_rows: int
    metrics: ModelMetrics
    features: list[str]
    trained_at: datetime | None = None

    # ``model_type`` is an API field, not a Pydantic namespace guard.
    model_config = ConfigDict(protected_namespaces=())


class ModelRegistryRead(BaseModel):
    """One row of the model registry (GET /ml/models)."""

    id: int
    version: str
    model_type: str
    description: str | None = None
    artifact_path: str
    features: list[str] | None = None
    metrics: ModelMetrics | None = None
    training_rows: int | None = None
    trained_at: datetime | None = None

    # ``model_type`` is an API field, not a Pydantic namespace guard.
    model_config = ConfigDict(from_attributes=True, protected_namespaces=())


class AIPredictionRead(BaseModel):
    """A stored prediction (POST /ml/predict output + history rows)."""

    id: int
    user_id: int
    prediction: str | None = None
    # P(low risk) expressed as a percentage, e.g. 72.5.
    confidence: float | None = None
    model_version: str | None = None
    created_at: datetime | None = None
    # Only present when the latest model is ``scorecard_lr``: a per-feature
    # “why this score” breakdown of the predicted risk.
    scorecard_points: ScorecardExplanation | None = None

    # ``model_version`` is an API field, not a Pydantic namespace guard.
    model_config = ConfigDict(from_attributes=True, protected_namespaces=())


class AIPredictionList(BaseModel):
    """Paginated prediction history, newest first."""

    total: int
    items: list[AIPredictionRead]


class DriftBin(BaseModel):
    """One score band of the PSI comparison (expected vs live population)."""

    min: float | None = None
    max: float | None = None
    expected: float
    actual: float
    psi_contribution: float


class ModelDriftRead(BaseModel):
    """PSI drift report of the live population vs the training baseline."""

    version: str
    model_type: str
    psi: float
    status: str
    training_rows: int
    scored_rows: int
    bins: list[DriftBin]
    scored_at: datetime | None = None

    # ``model_type`` is an API field, not a Pydantic namespace guard.
    model_config = ConfigDict(protected_namespaces=())


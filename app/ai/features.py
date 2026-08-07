"""Feature engineering for the ML risk pipeline.

Every training row and every live prediction is built from the *same* ordered
feature vector, which is derived from the transparent metrics of the Step 7
rule engine (``app/services/credit_score_service.py::compute_metrics``). That
keeps the ML surrogate aligned with the real score drivers and guarantees that
the feature order used at training time matches prediction time exactly.
"""

from sqlalchemy.orm import Session

from app.models.user import User
from app.services.credit_score_service import compute_metrics

# Ordinal encoding of employment status, mirroring the rule engine's baseline.
EMPLOYMENT_ORDINAL = {
    "employed": 4,
    "self_employed": 3,
    "retired": 2,
    "student": 1,
    "unemployed": 0,
}

# Canonical, ordered feature list. Never reorder without retraining every
# registered model — the vector is positional by design.
FEATURE_NAMES = [
    "income_3m",
    "expense_3m",
    "net_3m",
    "savings_rate_3m",
    "month_count_with_income",
    "income_coverage",
    "months_of_history",
    "txn_count",
    "negative_month_ratio",
    "account_age_months",
    "declared_monthly_income",
    "monthly_income_volatility",
    "employment_ordinal",
]

# Uzbek display labels for the scorecard “why this score” breakdown. The keys
# are the internal feature names; the labels are what the dashboard shows.
FEATURE_LABELS = {
    "income_3m": "3 oylik daromad",
    "expense_3m": "3 oylik xarajat",
    "net_3m": "3 oylik yalpi qoldiq",
    "savings_rate_3m": "Jamg'arma darajasi (3 oy)",
    "month_count_with_income": "Daromadli oylar soni",
    "income_coverage": "Daromad deklaratsiyaga mosligi",
    "months_of_history": "Tarix uzunligi (oy)",
    "txn_count": "Tranzaksiyalar soni",
    "negative_month_ratio": "Defitsit oylar ulushi",
    "account_age_months": "Hisob yoshi (oy)",
    "declared_monthly_income": "Deklaratsiya qilingan daromad",
    "monthly_income_volatility": "Daromad barqarorligi",
    "employment_ordinal": "Bandlik holati",
}


def _num(value) -> float:
    """Coerce a metric value to float, treating None as 0.0."""
    return 0.0 if value is None else float(value)


def build_feature_vector(metrics: dict) -> list[float]:
    """Map a ``compute_metrics`` result dict to the ordered numeric vector."""
    total = metrics.get("total_months") or 0
    negative = metrics.get("negative_months") or 0
    negative_ratio = negative / total if total else 0.0

    return [
        _num(metrics.get("income_3m")),
        _num(metrics.get("expense_3m")),
        _num(metrics.get("net_3m")),
        _num(metrics.get("savings_rate_3m")),
        _num(metrics.get("month_count_with_income")),
        _num(metrics.get("income_coverage")),
        _num(metrics.get("months_of_history")),
        _num(metrics.get("txn_count")),
        negative_ratio,
        _num(metrics.get("account_age_months")),
        _num(metrics.get("declared_monthly_income")),
        _num(metrics.get("monthly_income_volatility")),
        float(EMPLOYMENT_ORDINAL.get(metrics.get("employment_status"), 0)),
    ]


def features_for_user(db: Session, user: User) -> list[float]:
    """Build the feature vector for a live user (metrics + encoding)."""
    return build_feature_vector(compute_metrics(db, user))

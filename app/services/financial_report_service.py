"""Financial Report service — one consolidated, explainable financial picture.

This is the single report facade (hard rule 9): it *composes* the existing
services — credit-score metrics + factor breakdown, financial health, savings
and debt summaries, recommendations, affordability and eligibility — instead
of duplicating any of their math. It adds two things on top:

- a ``data_sources`` map marking every section as ``USER_PROVIDED``,
  ``IMPORTED``, ``CALCULATED`` or ``MODEL_DERIVED``, so a user can always tell
  where a number came from;
- explicit disclaimers: the report is NOT a bureau report, never promises a
  loan approval, and the financing-readiness estimate is exactly that — an
  estimate, never a lending decision.

The ML prediction is included as a *secondary* signal only (label +
confidence, MODEL_DERIVED); it never drives the rule-based score.
"""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ai_prediction import AIPrediction
from app.models.user import User
from app.repositories.debt_repository import DebtRepository
from app.repositories.savings_goal_repository import SavingsGoalRepository
from app.services.affordability_service import compute_affordability
from app.services.credit_score_service import (
    build_factor_breakdown,
    compute_metrics,
    get_latest,
    get_score_change_explanation,
)
from app.services.financial_health_service import compute_financial_health
from app.services.islamic_service import get_shariah_status
from app.services.loan_service import compute_eligibility
from app.services.recommendation_service import list_recommendations

REPORT_DISCLAIMER = {
    "uz": (
        "Bu hisobot TMLScore'ning shaffof qoidalariga asoslangan moliyaviy "
        "ko'rsatkichlar jamlanmasidir. Bu kredit byurosi (bureau) hisoboti "
        "EMAS, kredit ma'qullashini va'da qilmaydi va hech qanday moliyaviy "
        "mahsulot taklifi emas."
    ),
    "ru": (
        "Это отчёт TMLScore — сводка финансовых показателей на основе "
        "прозрачных правил. Это НЕ отчёт кредитного бюро, он не обещает "
        "одобрение кредита и не является предложением финансового продукта."
    ),
    "en": (
        "This is a TMLScore report — a summary of financial indicators based "
        "on transparent rules. It is NOT a credit bureau report, it does not "
        "promise loan approval, and it is not an offer of any financial product."
    ),
}

READINESS_DISCLAIMER = {
    "uz": (
        "To'lov qobiliyati va ma'qullash ehtimoli — faqat taxmin (estimate). "
        "Yakuniy qaror har doim kredit beruvchiga tegishli."
    ),
    "ru": (
        "Платёжеспособность и вероятность одобрения — лишь оценка. "
        "Финальное решение всегда остаётся за кредитором."
    ),
    "en": (
        "Affordability and approval probability are only an estimate. "
        "The final decision always belongs to the lender."
    ),
}


def _t(lang: str, table: dict) -> str:
    """Localize a text from a ``{uz, ru, en}`` table (default uz)."""
    l = (lang or "uz").lower()
    return table.get(l, table["uz"])


def _compose_profile(user: User, metrics: dict) -> dict:
    """USER_PROVIDED profile facts + account maturity (CALCULATED)."""
    return {
        "first_name": user.first_name,
        "last_name": user.last_name,
        "email": user.email,
        "employment_status": user.employment_status,
        "declared_monthly_income": user.monthly_income,
        "account_age_months": metrics["account_age_months"],
        "member_since": user.created_at.isoformat() if user.created_at else None,
        "source": "USER_PROVIDED",
    }


def _compose_cashflow(metrics: dict) -> dict:
    """3-month income/expense/net and savings rate (CALCULATED)."""
    return {
        "income_3m": metrics["income_3m"],
        "expense_3m": metrics["expense_3m"],
        "net_3m": metrics["net_3m"],
        "savings_rate_3m": metrics["savings_rate_3m"],
        "txn_count": metrics["txn_count"],
        "months_of_history": metrics["months_of_history"],
        "month_count_with_income": metrics["month_count_with_income"],
        "source": "CALCULATED",
    }


def _compose_savings(goal_stats: dict) -> dict:
    """Savings-goal balances and progress (USER_PROVIDED goals, sums CALCULATED)."""
    return {
        "total_saved": goal_stats["total_saved"],
        "total_target": goal_stats["total_target"],
        "active_count": goal_stats["active_count"],
        "completed_count": goal_stats["completed_count"],
        "overall_progress": goal_stats["overall_progress"],
        "source": "USER_PROVIDED",
    }


def _compose_debt(debt_summary: dict) -> dict:
    """Debt totals and status counts (USER_PROVIDED rows, sums CALCULATED)."""
    return {
        "total_borrowed": debt_summary["total_borrowed"],
        "total_lent": debt_summary["total_lent"],
        "total_payable": debt_summary["total_payable"],
        "total_receivable": debt_summary["total_receivable"],
        "active_count": debt_summary["active_count"],
        "overdue_count": debt_summary["overdue_count"],
        "paid_count": debt_summary["paid_count"],
        "source": "USER_PROVIDED",
    }


def _compose_score(
    db: Session, user: User, snapshot, lang: str
) -> dict:
    """Latest score snapshot + factor breakdown + change explanation."""
    if snapshot is None:
        return {
            "present": False,
            "score": None,
            "risk_level": None,
            "model_version": None,
            "score_date": None,
            "factors": [],
            "summary": None,
            "change": get_score_change_explanation(db, user, lang=lang),
            "source": "MODEL_DERIVED",
        }
    metrics = compute_metrics(db, user)
    factors = build_factor_breakdown(metrics, lang=lang)
    return {
        "present": True,
        "score": snapshot.score,
        "risk_level": snapshot.risk_level,
        "model_version": snapshot.model_version,
        "score_date": snapshot.score_date.isoformat() if snapshot.score_date else None,
        "factors": factors.get("factors", []),
        "summary": factors.get("summary"),
        "change": get_score_change_explanation(db, user, lang=lang),
        "source": "MODEL_DERIVED",
    }


def _compose_health(db: Session, user: User, lang: str) -> dict:
    """Financial-health report with its five-level overall band."""
    return {
        **compute_financial_health(db, user, lang=lang),
        "source": "CALCULATED",
    }


def _compose_recommendations(db: Session, user: User) -> dict:
    """Open, data-derived recommendations (MODEL_DERIVED)."""
    items, total = list_recommendations(
        db, user.id, include_applied=False, limit=10
    )
    return {
        "total": total,
        "items": [
            {
                "id": r.id,
                "title": r.title,
                "description": r.description,
                "recommendation_type": r.recommendation_type,
                "priority": r.priority,
                "estimated_score_improvement": r.estimated_score_improvement,
                "potential_impact": r.potential_impact,
            }
            for r in items
        ],
        "source": "MODEL_DERIVED",
    }



def _compose_financing_readiness(
    db: Session, user: User, lang: str
) -> dict:
    """Affordability + Approval Odds composed as an *estimate* (not approval)."""
    affordability = compute_affordability(db, user)
    eligibility = compute_eligibility(db, user)
    return {
        "is_estimate": True,
        "disclaimer": _t(lang, READINESS_DISCLAIMER),
        "affordability": affordability,
        "eligibility": {
            "probability": eligibility["probability"],
            "grade": eligibility["grade"],
            "label": eligibility["label"],
            "score": eligibility["score"],
            "risk_level": eligibility["risk_level"],
            "monthly_income": eligibility["monthly_income"],
            "monthly_debt_payment": eligibility["monthly_debt_payment"],
            "debt_to_income_ratio": eligibility["debt_to_income_ratio"],
            "factors": eligibility["factors"],
            "reasons": eligibility["reasons"],
            "next_steps": eligibility["next_steps"],
        },
        "source": "CALCULATED",
    }


def _compose_ml(db: Session, user: User) -> dict:
    """Latest ML prediction — secondary signal only (label + confidence)."""
    prediction = db.scalar(
        select(AIPrediction)
        .where(AIPrediction.user_id == user.id)
        .order_by(AIPrediction.id.desc())
        .limit(1)
    )
    if prediction is None:
        return {
            "present": False,
            "prediction": None,
            "confidence": None,
            "model_version": None,
            "source": "MODEL_DERIVED",
        }
    return {
        "present": True,
        "prediction": prediction.prediction,
        "confidence": (
            float(prediction.confidence)
            if prediction.confidence is not None
            else None
        ),
        "model_version": prediction.model_version,
        "source": "MODEL_DERIVED",
    }


def _compose_islamic(db: Session, user: User, lang: str) -> dict:
    """Shariah-awareness snapshot (Phase 4) — educational, never a ruling."""
    return {
        **get_shariah_status(db, user, lang=lang),
        "source": "CALCULATED",
    }


def compose_report_sections(
    *,
    profile: dict,
    cashflow: dict,
    savings: dict,
    debt: dict,
    score: dict,
    health: dict,
    recommendations: dict,
    financing_readiness: dict,
    ml: dict,
    islamic: dict | None = None,
    lang: str = "uz",
) -> dict:
    """Pure composition of the report payload (unit-testable without a DB).

    Assembles the sections and attaches the ``data_sources`` map so every
    section can be traced back to its origin. No new math happens here.
    """
    l = lang if lang in ("uz", "ru", "en") else "uz"
    return {
        "generated_at": datetime.now(),
        "lang": l,
        "disclaimer": _t(l, REPORT_DISCLAIMER),
        "profile": profile,
        "cashflow": cashflow,
        "savings": savings,
        "debt": debt,
        "score": score,
        "health": health,
        "recommendations": recommendations,
        "financing_readiness": financing_readiness,
        "ml": ml,
        "islamic": islamic,
        "data_sources": {
            "profile": "USER_PROVIDED",
            "cashflow": "CALCULATED",
            "savings": "USER_PROVIDED",
            "debt": "USER_PROVIDED",
            "score": "MODEL_DERIVED",
            "health": "CALCULATED",
            "recommendations": "MODEL_DERIVED",
            "financing_readiness": "CALCULATED",
            "ml": "MODEL_DERIVED",
            "islamic": "CALCULATED",
        },
    }


def build_financial_report(db: Session, user: User, lang: str = "uz") -> dict:
    """Gather the user's data and compose the consolidated report."""
    l = lang if lang in ("uz", "ru", "en") else "uz"
    metrics = compute_metrics(db, user)
    goal_stats = SavingsGoalRepository(db).stats_for_user(user.id)
    debt_summary = DebtRepository(db).summary_for_user(user.id)
    snapshot = get_latest(db, user.id)
    return compose_report_sections(
        profile=_compose_profile(user, metrics),
        cashflow=_compose_cashflow(metrics),
        savings=_compose_savings(goal_stats),
        debt=_compose_debt(debt_summary),
        score=_compose_score(db, user, snapshot, l),
        health=_compose_health(db, user, l),
        recommendations=_compose_recommendations(db, user),
        financing_readiness=_compose_financing_readiness(db, user, l),
        ml=_compose_ml(db, user),
        islamic=_compose_islamic(db, user, l),
        lang=l,
    )


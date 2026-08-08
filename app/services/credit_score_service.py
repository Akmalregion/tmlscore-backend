"""Credit score engine: a transparent, rule-based 300-850 score.

The engine turns transaction and profile metrics into seven weighted 0-100
sub-scores and maps the weighted average onto the FICO-like 300-850 scale.
Every factor contributes to a human-readable explanation, so a user always
knows *why* the score is what it is.

``evaluate()`` is pure (no database access) and is unit-tested directly;
``compute_metrics()`` gathers the inputs from the database.
"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.credit_score import CreditScore
from app.models.user import User
from app.repositories.credit_score_repository import CreditScoreRepository
from app.repositories.savings_goal_repository import SavingsGoalRepository
from app.repositories.transaction_repository import TransactionRepository
from app.schemas.credit_score import CreditScoreRead
from app.services.notification_service import create_notification
from app.services.preference_service import get_or_create_preferences
from app.services.transaction_service import summarize_transactions

# Snapshot metadata.
MODEL_VERSION = "rule-v1"
MIN_SCORE = 300
MAX_SCORE = 850

# A recalculation must move at least this many points before an in-app alert
# is sent — smaller changes are treated as noise and skipped.
SCORE_ALERT_THRESHOLD = 5

ZERO = Decimal("0")
ONE_HUNDRED = Decimal("100")

# Factor weights (sum to 1.0).
# ``savings_goals`` is the Credit Builder factor: committed, progressing
# savings goals raise the score. Rebalanced so the total still equals 1.0.
WEIGHTS = {
    "income_stability": Decimal("0.23"),
    "savings_discipline": Decimal("0.19"),
    "payment_discipline": Decimal("0.15"),
    "data_depth": Decimal("0.13"),
    "account_maturity": Decimal("0.10"),
    "profile_reliability": Decimal("0.10"),
    "savings_goals": Decimal("0.10"),
}

# Risk bands on the 300-850 scale, highest threshold first.
_RISK_BANDS = (
    (720, "low"),
    (660, "medium"),
    (580, "high"),
    (MIN_SCORE - 1, "very_high"),
)

_EMPLOYMENT_BASE = {
    "employed": 80,
    "self_employed": 80,
    "retired": 70,
    "student": 60,
    "unemployed": 40,
}

# Factor metadata: Uzbek labels/descriptions/tips for the frontend, plus the
# realistic improvement target used by the factor breakdown and the
# recommendation engine's "what-if" simulation.
FACTOR_META = {
    "income_stability": {
        "label": "Daromad barqarorligi",
        "description": "So'nggi 3 oydagi daromad deklaratsiya qilingan oylik daromadga qanchalik mos kelishi.",
        "tip": "Daromadni muntazam yozib boring — deklaratsiya qilingan miqdorga yaqin bo'lishi ballni oshiradi.",
        "target": 80,
    },
    "savings_discipline": {
        "label": "Tejamkorlik intizomi",
        "description": "3 oy davomida ishlangan puldan qancha qismi saqlanib qolgani.",
        "tip": "Xarajat daromadning 80% dan oshmasin — tejamkorlik darajasi 20%+ bo'lsa a'lo ball.",
        "target": 90,
    },
    "payment_discipline": {
        "label": "To'lov intizomi",
        "description": "Daromaddan ortiq sarflangan oylar ulushi qancha kam bo'lsa, shuncha yaxshi.",
        "tip": "Har oy xarajatni daromaddan oshirmang — barcha oylar intizomli bo'lsin.",
        "target": 100,
    },
    "data_depth": {
        "label": "Ma'lumotlar chuqurligi",
        "description": "Tranzaksiya tarixining uzunligi va hajmi.",
        "tip": "Tranzaksiyalarni muntazam kiritib boring — tarix qancha uzun bo'lsa, baho shuncha ishonchli.",
        "target": 70,
    },
    "account_maturity": {
        "label": "Hisob yoshi",
        "description": "Hisob yaratilganidan beri o'tgan vaqt.",
        "tip": "Hisob yoshi bilan ball tabiiy ravishda o'sadi — yangi hisob uchun bu normal.",
        "target": 50,
    },
    "profile_reliability": {
        "label": "Profil ishonchliligi",
        "description": "Bandlik holati va deklaratsiya qilingan daromad to'liqligi.",
        "tip": "Profilda ish holati va oylik daromadni to'ldiring.",
        "target": 90,
    },
    "savings_goals": {
        "label": "Jamg'arma maqsadlari",
        "description": "Jamg'arma maqsadlari soni, to'ldirilish darajasi va yakunlanganlari.",
        "tip": "Jamg'arma maqsadini yarating va muntazam to'ldiring — ballingiz oshadi.",
        "target": 85,
    },
}
TARGETS = {key: FACTOR_META[key]["target"] for key in FACTOR_META}
FACTOR_ORDER = tuple(FACTOR_META)


def score_from_sub_scores(sub_scores: dict) -> int:
    """Map factor sub-scores to the 300-850 scale via the weighted average.

    Used both by ``evaluate()`` and by the Step 8 recommendation engine's
    "what-if" simulation, so a simulated score is always on the same scale.
    """
    weighted = sum(sub_scores[key] * WEIGHTS[key] for key in WEIGHTS)
    raw = MIN_SCORE + weighted * (MAX_SCORE - MIN_SCORE) / ONE_HUNDRED
    return int(min(MAX_SCORE, max(MIN_SCORE, round(raw))))



# ---------------------------------------------------------------------------
# Pure scoring functions (unit-testable without a database)
# ---------------------------------------------------------------------------


def risk_level_for_score(score: int) -> str:
    """Map a 300-850 score to its risk band."""
    for threshold, level in _RISK_BANDS:
        if score >= threshold:
            return level
    return "very_high"


def income_stability_score(metrics: dict) -> int:
    """0-100: recent income vs the declared monthly income + consistency."""
    if metrics["income_3m"] <= 0:
        return 0
    coverage = metrics["income_coverage"] or ZERO
    score = 40 + coverage * 60
    if metrics["month_count_with_income"] >= 2:
        score += 15
    return max(0, min(100, int(score)))


def savings_discipline_score(metrics: dict) -> int:
    """0-100: how much of earned money is kept over the last 3 months."""
    rate = metrics["savings_rate_3m"]
    if rate is None:
        return 30  # no income data: neutral-low
    if rate >= Decimal("0.2"):
        return 90
    if rate >= 0:
        return 70
    if rate >= Decimal("-0.2"):
        return 45
    return 20

def payment_discipline_score(metrics: dict) -> int:
    """0-100: share of recorded months without spending above income."""
    total = metrics["total_months"]
    if total <= 0:
        return 0
    fraction = metrics["negative_months"] / total
    return max(0, 100 - int(round(fraction * 60)))


def data_depth_score(metrics: dict) -> int:
    """0-100: transaction history length and volume."""
    return min(100, metrics["months_of_history"] * 8 + metrics["txn_count"])


def account_maturity_score(metrics: dict) -> int:
    """0-100: account age in months (6 per month, saturated at ~17 months)."""
    return min(100, metrics["account_age_months"] * 6)


def profile_reliability_score(metrics: dict) -> int:
    """0-100: declared employment status and a non-zero declared income."""
    base = _EMPLOYMENT_BASE.get(metrics["employment_status"], 60)
    if metrics["declared_monthly_income"] > 0:
        base += 10
    return min(100, base)


def savings_goals_score(metrics: dict) -> int:
    """0-100: commitment to savings goals (progress + volume).

    This is the Credit Builder factor: it never punishes — a user with no
    goals gets a neutral 50 (fair) and a clear path upward, while committed
    users earn up to 100 as goals progress or complete.
    """
    count = metrics.get("savings_goals_count", 0)
    if count == 0:
        return 50  # neutral: factor rewards, does not penalise
    progress = metrics.get("savings_goals_avg_progress") or ZERO
    completed = metrics.get("savings_goals_completed", 0)

    base = 40
    if progress >= Decimal("0.5"):
        base += 20
    if progress >= Decimal("0.8"):
        base += 15
    if progress >= Decimal("1.0"):
        base += 15
    if count >= 2:
        base += 5
    if completed > 0:
        base += 10
    return max(0, min(100, base))


# Sub-score functions per factor, shared with the recommendation engine.
SUBSCORE_FUNCS = {
    "income_stability": income_stability_score,
    "savings_discipline": savings_discipline_score,
    "payment_discipline": payment_discipline_score,
    "data_depth": data_depth_score,
    "account_maturity": account_maturity_score,
    "profile_reliability": profile_reliability_score,
    "savings_goals": savings_goals_score,
}


def evaluate(metrics: dict, lang: str = "uz") -> tuple[int, str, list[str]]:
    """Pure evaluation: return ``(score, risk_level, explanation_points)``."""
    sub_scores = {
        "income_stability": income_stability_score(metrics),
        "savings_discipline": savings_discipline_score(metrics),
        "payment_discipline": payment_discipline_score(metrics),
        "data_depth": data_depth_score(metrics),
        "account_maturity": account_maturity_score(metrics),
        "profile_reliability": profile_reliability_score(metrics),
        "savings_goals": savings_goals_score(metrics),
    }
    score = score_from_sub_scores(sub_scores)
    risk_level = risk_level_for_score(score)
    points = build_explanation(metrics, score, risk_level, sub_scores, lang=lang)
    return score, risk_level, points


def build_explanation(
    metrics: dict,
    score: int,
    risk_level: str,
    sub_scores: dict,
    lang: str = "uz",
) -> list[str]:
    """Human-readable bullet points explaining each factor in UZ, RU, or EN."""
    points = []
    l = lang.lower() if lang else "uz"
    if l not in ("uz", "ru", "en"):
        l = "uz"

    if metrics["txn_count"] == 0:
        if l == "ru":
            points.append("История транзакций пока отсутствует — добавьте транзакции для расчета балла.")
        elif l == "en":
            points.append("No transaction history yet — add transactions and recalculate to build a score.")
        else:
            points.append("Tranzaksiyalar tarixi hali mavjud emas — ballni shakllantirish uchun tranzaksiya kiriting.")
    else:
        rate = metrics["savings_rate_3m"]
        if rate is not None:
            pct = int(round(rate * ONE_HUNDRED))
            if rate >= Decimal("0.2"):
                if l == "ru":
                    points.append(f"Высокий уровень сбережений {pct}% за последние 3 месяца.")
                elif l == "en":
                    points.append(f"Strong savings rate of {pct}% over the last 3 months.")
                else:
                    points.append(f"Oxirgi 3 oyda {pct}% yuqori jamg'arma ko'rsatkichi.")
            elif rate >= 0:
                if l == "ru":
                    points.append(f"Положительный уровень сбережений {pct}% за последние 3 месяца.")
                elif l == "en":
                    points.append(f"Positive savings rate of {pct}% over the last 3 months.")
                else:
                    points.append(f"Oxirgi 3 oyda {pct}% ijobiy jamg'arma ko'rsatkichi.")
            else:
                abs_pct = abs(pct)
                if l == "ru":
                    points.append(f"Расходы превысили доходы на {abs_pct}% за последние 3 месяца.")
                elif l == "en":
                    points.append(f"Spending exceeded income by {abs_pct}% over the last 3 months.")
                else:
                    points.append(f"Oxirgi 3 oyda xarajatlar daromaddan {abs_pct}% ga oshib ketdi.")

        coverage = metrics["income_coverage"]
        if coverage is not None:
            if coverage >= Decimal("0.9"):
                if l == "ru":
                    points.append("Текущий доход соответствует заявленному месячному доходу.")
                elif l == "en":
                    points.append("Recent income is consistent with your declared monthly income.")
                else:
                    points.append("Oxirgi daromadingiz profilda ko'rsatilgan oylik daromadga mos keladi.")
            elif coverage < Decimal("0.6"):
                if l == "ru":
                    points.append("Текущий доход значительно ниже заявленного месячного дохода.")
                elif l == "en":
                    points.append("Recent income is well below your declared monthly income.")
                else:
                    points.append("Oxirgi daromad profilda ko'rsatilgan oylik daromaddan sezilarli darajada past.")

        if metrics["negative_months"] == 0 and metrics["total_months"] > 0:
            if l == "ru":
                points.append("Каждый зафиксированный месяц расходы не превышали доход.")
            elif l == "en":
                points.append("Every recorded month stayed within income.")
            else:
                points.append("Barcha oylarda xarajatlar daromad doirasida bo'lgan.")
        elif metrics["negative_months"] > 0:
            neg = metrics["negative_months"]
            tot = metrics["total_months"]
            if l == "ru":
                points.append(f"В {neg} из {tot} месяцев расходы превысили доход.")
            elif l == "en":
                points.append(f"{neg} of {tot} recorded months had spending above income.")
            else:
                points.append(f"{tot} ta oydan {neg} ta oyda xarajatlar daromaddan yuqori bo'lgan.")

        hist = metrics["months_of_history"]
        if hist < 6:
            if l == "ru":
                points.append(f"Всего {hist} мес. истории — более длительная история повышает балл.")
            elif l == "en":
                points.append(f"Only {hist} month(s) of history — longer history improves the score.")
            else:
                points.append(f"Atigi {hist} oylik tarix — uzoqroq tarix ballni oshirishga yordam beradi.")
        else:
            if l == "ru":
                points.append(f"{hist} мес. истории транзакций обеспечивают стабильную оценку.")
            elif l == "en":
                points.append(f"{hist} months of transaction history support a stable estimate.")
            else:
                points.append(f"{hist} oylik tranzaksiyalar tarixi barqaror baholashni ta'minlaydi.")

    if metrics["account_age_months"] < 6:
        if l == "ru":
            points.append("Ваш аккаунт новый; балл повышается по мере роста возраста аккаунта.")
        elif l == "en":
            points.append("Your account is new; the score matures as the account ages.")
        else:
            points.append("Akkauntingiz yangi; hisob muddati ortishi bilan ball o'sib boradi.")

    goals_count = metrics.get("savings_goals_count", 0)
    if goals_count > 0:
        goals_progress = int(round((metrics.get("savings_goals_avg_progress") or ZERO) * ONE_HUNDRED))
        if l == "ru":
            points.append(f"У вас {goals_count} активных целей сбережений (средний прогресс {goals_progress}%).")
        elif l == "en":
            points.append(f"You have {goals_count} active savings goal(s) at {goals_progress}% average progress.")
        else:
            points.append(f"Sizda {goals_count} ta faol jamg'arma maqsadi bor (o'rtacha {goals_progress}% bajarilgan).")
    elif metrics["txn_count"] > 0:
        if l == "ru":
            points.append("Создание цели сбережений помогает повысить ваш балл (Credit Builder).")
        elif l == "en":
            points.append("Creating a savings goal and funding it regularly can raise your score (Credit Builder factor).")
        else:
            points.append("Jamg'arma maqsadi yaratish va uni muntazam to'ldirish ballingizni oshiradi.")

    if risk_level in ("high", "very_high"):
        if l == "ru":
            points.append("Для повышения балла держите расходы ниже дохода и регулярно фиксируйте поступления.")
        elif l == "en":
            points.append("Improve the score by keeping monthly spending below income and recording income consistently.")
        else:
            points.append("Ballingizni oshirish uchun oylik xarajatlarni daromaddan past ushlang.")

    return points

# ---------------------------------------------------------------------------
# Score transparency: factor breakdown + "what-if" simulator
# ---------------------------------------------------------------------------


def factor_status(subscore: int) -> str:
    """Classify a 0-100 factor sub-score for the breakdown UI."""
    if subscore >= 85:
        return "ideal"
    if subscore >= 70:
        return "good"
    if subscore >= 50:
        return "fair"
    return "poor"


def build_factor_breakdown(metrics: dict) -> dict:
    """Return every factor with its sub-score, weight, contribution and upside.

    ``points_contribution`` is how many points of the current 300-850 score
    the factor provides; ``improvement_potential`` is how many points the
    score would gain if the factor reached its realistic target.
    """
    sub_scores = {key: SUBSCORE_FUNCS[key](metrics) for key in FACTOR_ORDER}
    score, risk_level, _ = evaluate(metrics)
    spread = MAX_SCORE - MIN_SCORE
    factors = []
    for key in FACTOR_ORDER:
        sub = sub_scores[key]
        contribution = int(round(sub * WEIGHTS[key] * spread / ONE_HUNDRED))
        target = FACTOR_META[key]["target"]
        potential = score_from_sub_scores({**sub_scores, key: target})
        factors.append(
            {
                "key": key,
                "label": FACTOR_META[key]["label"],
                "description": FACTOR_META[key]["description"],
                "tip": FACTOR_META[key]["tip"],
                "subscore": sub,
                "weight": float(WEIGHTS[key]),
                "status": factor_status(sub),
                "points_contribution": contribution,
                "target_subscore": target,
                "improvement_potential": max(0, potential - score),
            }
        )
    return {"score": score, "risk_level": risk_level, "factors": factors}


def apply_adjustments(
    metrics: dict,
    *,
    expense_change: float | None = None,
    income_change: float | None = None,
    savings_rate: Decimal | None = None,
    history_months: int | None = None,
    savings_goal_progress: Decimal | None = None,
) -> dict:
    """Return a copy of the metrics with user "what-if" adjustments applied.

    ``expense_change``/``income_change`` are fractional (e.g. -0.2 = 20% less
    spending). Derived metrics (savings rate, income coverage, negative
    months) are recomputed honestly so the simulated sub-scores come from the
    exact same scoring functions as the real score.
    """
    m = dict(metrics)
    if income_change is not None:
        m["income_3m"] = m["income_3m"] * (Decimal("1") + Decimal(str(income_change)))
    if expense_change is not None:
        m["expense_3m"] = m["expense_3m"] * (Decimal("1") + Decimal(str(expense_change)))
    if savings_rate is not None:
        m["savings_rate_3m"] = savings_rate

    income, expense = m["income_3m"], m["expense_3m"]
    if income > 0:
        if income_change is not None or expense_change is not None:
            # Recompute the savings rate from the adjusted flows, but only
            # when those inputs changed: an explicit ``savings_rate``
            # override must win over the recomputation.
            m["savings_rate_3m"] = (income - expense) / income
        declared = m["declared_monthly_income"]
        if declared > 0:
            m["income_coverage"] = income / (declared * 3)
        if (
            (expense_change is not None or income_change is not None)
            and expense <= income
            and m["negative_months"] > 0
        ):
            m["negative_months"] = 0
    if history_months is not None and history_months > 0:
        m["months_of_history"] += history_months
        m["total_months"] += history_months
    if savings_goal_progress is not None:
        # "Commit to a savings goal" scenario: at least one active goal with
        # the given progress (clamped to the 0..1 range).
        m["savings_goals_count"] = max(1, m.get("savings_goals_count", 0))
        m["savings_goals_avg_progress"] = max(
            ZERO, min(Decimal("1"), savings_goal_progress)
        )
    return m


def simulate_score_adjustments(
    metrics: dict,
    *,
    expense_change: float | None = None,
    income_change: float | None = None,
    savings_rate_pct: float | None = None,
    history_months: int | None = None,
    savings_goal_progress_pct: float | None = None,
) -> dict:
    """'What-if' simulation: current score vs the score after the adjustments."""
    savings_rate = None
    if savings_rate_pct is not None:
        savings_rate = Decimal(str(savings_rate_pct)) / ONE_HUNDRED
    savings_goal_progress = None
    if savings_goal_progress_pct is not None:
        savings_goal_progress = Decimal(str(savings_goal_progress_pct)) / ONE_HUNDRED
    adjusted = apply_adjustments(
        metrics,
        expense_change=expense_change,
        income_change=income_change,
        savings_rate=savings_rate,
        history_months=history_months,
        savings_goal_progress=savings_goal_progress,
    )
    current_score, current_risk, _ = evaluate(metrics)
    simulated_score, simulated_risk, _ = evaluate(adjusted)
    current_sub = {key: SUBSCORE_FUNCS[key](metrics) for key in FACTOR_ORDER}
    simulated_sub = {key: SUBSCORE_FUNCS[key](adjusted) for key in FACTOR_ORDER}
    return {
        "current_score": current_score,
        "current_risk_level": current_risk,
        "simulated_score": simulated_score,
        "simulated_risk_level": simulated_risk,
        "estimated_change": simulated_score - current_score,
        "factors": [
            {
                "key": key,
                "label": FACTOR_META[key]["label"],
                "current_subscore": current_sub[key],
                "simulated_subscore": simulated_sub[key],
                "delta": simulated_sub[key] - current_sub[key],
            }
            for key in FACTOR_ORDER
        ],
    }


# ---------------------------------------------------------------------------
# Database-backed orchestration
# ---------------------------------------------------------------------------


def compute_metrics(db: Session, user: User) -> dict:
    """Derive scoring metrics from the user's profile and transactions."""
    monthly_rows = TransactionRepository(db).monthly_totals_for_user(user.id)
    buckets: dict[str, dict] = {}
    total_txns = 0
    for month, transaction_type, amount, count in monthly_rows:
        bucket = buckets.setdefault(month, {"income": ZERO, "expense": ZERO})
        bucket[transaction_type] += amount
        total_txns += count

    month_incomes = [
        bucket["income"] for bucket in buckets.values() if bucket["income"] > 0
    ]
    volatility = None
    if len(month_incomes) >= 2:
        mean = sum(month_incomes, ZERO) / len(month_incomes)
        variance = (
            sum((income - mean) ** 2 for income in month_incomes) / len(month_incomes)
        )
        if mean > 0:
            volatility = variance.sqrt() / mean

    negative_months = sum(
        1 for bucket in buckets.values() if bucket["expense"] > bucket["income"]
    )

    start_3m = _months_start(2)
    summary = summarize_transactions(db, user.id, date_from=start_3m)
    income_3m = summary["total_income"]
    expense_3m = summary["total_expense"]

    savings_rate = None
    if income_3m > 0:
        savings_rate = summary["net"] / income_3m

    declared = Decimal(str(user.monthly_income))
    income_coverage = None
    if declared > 0 and income_3m > 0:
        income_coverage = income_3m / (declared * 3)

    age_days = 0
    if user.created_at is not None:
        age_days = (date.today() - user.created_at.date()).days

    # Savings-goal metrics power the seventh (Credit Builder) factor.
    goal_stats = SavingsGoalRepository(db).stats_for_user(user.id)
    active_goals = SavingsGoalRepository(db).list_for_user(
        user.id, status="active"
    )
    goals_avg_progress = None
    if active_goals:
        ratios = [
            goal.current_amount / goal.target_amount
            for goal in active_goals
            if goal.target_amount > 0
        ]
        if ratios:
            goals_avg_progress = sum(ratios, ZERO) / len(ratios)

    return {
        "months_of_history": len(buckets),
        "month_count_with_income": len(month_incomes),
        "income_3m": income_3m,
        "expense_3m": expense_3m,
        "net_3m": summary["net"],
        "savings_rate_3m": savings_rate,
        "negative_months": negative_months,
        "total_months": len(buckets),
        "txn_count": total_txns,
        "monthly_income_volatility": volatility,
        "declared_monthly_income": declared,
        "income_coverage": income_coverage,
        "account_age_months": age_days // 30,
        "employment_status": user.employment_status,
        "savings_goals_count": goal_stats["active_count"],
        "savings_goals_completed": goal_stats["completed_count"],
        "savings_goals_avg_progress": goals_avg_progress,
    }


def score_change_alert(
    previous_score: int,
    new_score: int,
    threshold: int = SCORE_ALERT_THRESHOLD,
) -> tuple[str, str, str] | None:
    """Return ``(type, title, body)`` when a recalc crosses the alert threshold.

    No alert is produced for noise-level changes (``|delta| < threshold``), so
    re-calculating with unchanged data stays quiet. The returned tuple is ready
    for ``create_notification`` — this is the Credit Karma-style "monitoring +
    alerts" behaviour for the 300-850 score.
    """
    delta = new_score - previous_score
    if abs(delta) < threshold:
        return None
    if delta > 0:
        return (
            "score",
            "Kredit ball oshdi 📈",
            f"Ballingiz {previous_score} → {new_score} (+{delta}). "
            "Yaxshi davom eting!",
        )
    return (
        "score",
        "Kredit ball pasaydi 📉",
        f"Ballingiz {previous_score} → {new_score} ({delta}). "
        "Sababini bilish uchun ball faktorlarini ko'ring.",
    )


def recalculate(db: Session, user: User) -> CreditScore:
    """Compute a fresh score snapshot from the user's current data.

    When the new score moves by at least ``SCORE_ALERT_THRESHOLD`` points an
    in-app notification is created, so users always notice changes that matter
    (respecting the user's ``score_change_alerts`` preference). The snapshot
    itself is committed first so the history stays consistent even if the
    notification write fails.
    """
    metrics = compute_metrics(db, user)
    score, risk_level, points = evaluate(metrics)
    repo = CreditScoreRepository(db)
    previous = repo.latest_for_user(user.id)
    snapshot = CreditScore(
        user_id=user.id,
        score=score,
        risk_level=risk_level,
        explanation="\n".join(points),
        model_version=MODEL_VERSION,
        score_date=date.today(),
    )
    created = repo.create(snapshot)

    if previous is not None:
        alert = score_change_alert(previous.score, created.score)
        if alert is not None:
            preferences = get_or_create_preferences(db, user.id)
            if preferences.score_change_alerts:
                create_notification(
                    db,
                    user_id=user.id,
                    type=alert[0],
                    title=alert[1],
                    body=alert[2],
                )
    return created


def get_latest(db: Session, user_id: int) -> CreditScore | None:
    """Return the user's most recent snapshot, or None."""
    return CreditScoreRepository(db).latest_for_user(user_id)


def list_history(
    db: Session,
    user_id: int,
    *,
    skip: int = 0,
    limit: int = 50,
) -> tuple[list[CreditScore], int]:
    """Return (snapshots newest-first, total count) for the user."""
    repo = CreditScoreRepository(db)
    return repo.list_for_user(user_id, skip=skip, limit=limit), repo.count_for_user(
        user_id
    )


def to_schema(snapshot: CreditScore) -> CreditScoreRead:
    """Adapt an ORM snapshot to the API schema, splitting the explanation."""
    return CreditScoreRead(
        id=snapshot.id,
        user_id=snapshot.user_id,
        score=snapshot.score,
        risk_level=snapshot.risk_level,
        explanation=snapshot.explanation,
        explanation_points=(snapshot.explanation or "").splitlines(),
        model_version=snapshot.model_version,
        score_date=snapshot.score_date,
        calculated_at=snapshot.calculated_at,
    )


def _months_start(months_back: int, now: datetime | None = None) -> datetime:
    """Return the first day of the month ``months_back`` months ago."""
    now = now or datetime.now()
    index = now.month - 1 - months_back
    year = now.year + index // 12
    month = index % 12 + 1
    return now.replace(
        year=year, month=month, day=1, hour=0, minute=0, second=0, microsecond=0
    )

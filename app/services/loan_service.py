"""Approval Odds (P1 #5): estimate the probability a lender approves the user.

Credit Karma-style: the estimate is built from the same transparent metrics the
300-850 score uses — score level, monthly income and the debt-to-income ratio.
``estimate_approval_odds()`` is **pure** (no database) and unit-tested directly;
``compute_eligibility()`` gathers the inputs from the database.

All outputs are honest rule-based estimates, not guaranteed outcomes: the
actual decision always belongs to the lender.
"""

from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.user import User
from app.services.credit_score_service import (
    compute_metrics,
    get_latest,
    risk_level_for_score,
)

ZERO = Decimal("0")

# Debts carry no payment schedule, so an outstanding borrowed balance is spread
# over this many months as a conservative monthly obligation.
DEBT_SPREAD_MONTHS = Decimal("6")

# Shariah-conscious flags (Phase 4): a riba-free profile is a halal candidate.
_HALAL_CANDIDATE_NOTE = {
    "uz": (
        "Profil riba (foiz)siz — halol (Shariah-compliant) moliyalashtirish "
        "mahsulotlariga nomzod sifatida baholanadi (Murabaha / Ijara)."
    ),
    "ru": (
        "Профиль свободен от рибы (процентов) — рассматривается как кандидат "
        "на халяльное финансирование (Мурабаха / Иджара)."
    ),
    "en": (
        "Riba-free profile — assessed as a candidate for halal (Shariah-compliant) "
        "financing products (Murabaha / Ijara)."
    ),
}

_RIBA_EXPOSED_NOTE = {
    "uz": (
        "Faol foizli (riba) kreditlar mavjud — halol moliyalashtirishga o'tishdan "
        "oldin ularni yopish yoki qayta moliyalashtirish tavsiya etiladi."
    ),
    "ru": (
        "Обнаружены активные процентные (риба) кредиты — до перехода на халяльное "
        "финансирование рекомендуется их закрыть или рефинансировать."
    ),
    "en": (
        "Active interest-bearing (riba) loans found — consider closing or "
        "refinancing them before pursuing halal financing."
    ),
}


def estimate_approval_odds(
    *,
    score: int | None,
    monthly_income: Decimal,
    monthly_debt_payment: Decimal,
    history_months: int = 0,
    riba_exposure: bool = False,
    lang: str = "uz",
) -> dict:
    """Estimate the approval probability (0-100) for the given profile.

    Deterministic and database-free. The 300-850 score seeds the probability;
    income, debt-to-income and data depth then adjust it. Returns the full
    payload used by ``GET /loans/eligibility``.
    """
    income = max(monthly_income, ZERO)
    debt = max(monthly_debt_payment, ZERO)

    factors: list[dict] = []
    reasons: list[str] = []
    next_steps: list[str] = []

    # --- Score level ---
    if score is None:
        probability = Decimal("35")
        factors.append(
            {
                "key": "score_level",
                "label": "Kredit ball",
                "status": "neutral",
                "impact": "neutral",
                "description": "Ball hali hisoblanmagan — bashorat daromadga asoslangan.",
            }
        )
        reasons.append("Kredit ball hali hisoblanmagan — aniqlik uchun ballni yangilang.")
        next_steps.append("Kredit ball sahifasida «Ballni yangilash» tugmasini bosing.")
    else:
        probability = (Decimal(score) - Decimal("300")) / Decimal("550") * Decimal("100")
        if score >= 720:
            score_level, score_impact, score_reason = (
                "good",
                "positive",
                "A'lo ball (720+) — ishonchli mijoz profili.",
            )
        elif score >= 580:
            score_level, score_impact, score_reason = (
                "fair",
                "neutral",
                "O'rtacha ball (580-719) — ehtimol o'rtacha, shartlar bilan.",
            )
        else:
            score_level, score_impact, score_reason = (
                "poor",
                "negative",
                "Past ball (580 dan past) — xavf yuqori baholanadi.",
            )
        factors.append(
            {
                "key": "score_level",
                "label": "Kredit ball",
                "status": score_level,
                "impact": score_impact,
                "description": score_reason,
            }
        )
        reasons.append(score_reason)

    # --- Debt-to-income ---
    dti: Decimal | None = None
    if income > 0:
        dti = debt / income
        if dti > Decimal("0.5"):
            probability *= Decimal("0.50")
            dti_level, dti_impact, dti_reason = (
                "poor",
                "negative",
                "Qarz yuki daromadning 50% dan oshadi — kredit beruvchi xavfli ko'radi.",
            )
        elif dti > Decimal("0.4"):
            probability *= Decimal("0.65")
            dti_level, dti_impact, dti_reason = (
                "fair",
                "negative",
                "Qarz yuki daromadning 40-50% ini egallaydi.",
            )
        elif dti > Decimal("0.3"):
            probability *= Decimal("0.80")
            dti_level, dti_impact, dti_reason = (
                "fair",
                "neutral",
                "Qarz yuki daromadning 30-40% ini egallaydi.",
            )
        else:
            probability *= Decimal("1.05")
            dti_level, dti_impact, dti_reason = (
                "good",
                "positive",
                "Qarz yuki daromadning 30% dan past — juda yaxshi ko'rsatkich.",
            )
        factors.append(
            {
                "key": "debt_to_income",
                "label": "Qarz/daromad nisbati",
                "status": dti_level,
                "impact": dti_impact,
                "description": dti_reason,
            }
        )
        reasons.append(dti_reason)
    else:
        probability *= Decimal("0.70")
        factors.append(
            {
                "key": "debt_to_income",
                "label": "Qarz/daromad nisbati",
                "status": "poor",
                "impact": "negative",
                "description": "Daromad ko'rsatilmagan — bashoratni aniqlash qiyin.",
            }
        )
        reasons.append("Oylik daromad profilingizda ko'rsatilmagan.")

    # --- Income level ---
    if income >= Decimal("10000000"):
        probability *= Decimal("1.05")
        income_status, income_impact = "good", "positive"
        income_reason = "Yuqori daromad (10 mln+ so'm) — to'lov qobiliyati yuqori."
    elif income >= Decimal("3000000"):
        income_status, income_impact = "fair", "neutral"
        income_reason = "O'rtacha daromad — to'lov qobiliyati yetarli."
    elif income > 0:
        probability *= Decimal("0.85")
        income_status, income_impact = "poor", "negative"
        income_reason = "Past daromad — to'lov qobiliyati cheklangan."
    else:
        probability *= Decimal("0.85")
        income_status, income_impact = "poor", "negative"
        income_reason = "Daromad ko'rsatilmagan."
    factors.append(
        {
            "key": "income_level",
            "label": "Daromad darajasi",
            "status": income_status,
            "impact": income_impact,
            "description": income_reason,
        }
    )

    # --- Data depth ---
    if history_months >= 6:
        depth_status, depth_impact = "good", "positive"
        depth_reason = "6+ oylik moliyaviy tarix — baho ishonchli."
    elif history_months >= 3:
        depth_status, depth_impact = "fair", "neutral"
        depth_reason = "3-5 oylik tarix — baho o'rtacha ishonchli."
    else:
        depth_status, depth_impact = "poor", "negative"
        depth_reason = "Moliyaviy tarix juda qisqa — ma'lumot chuqurligi past."
    factors.append(
        {
            "key": "data_depth",
            "label": "Ma'lumotlar chuqurligi",
            "status": depth_status,
            "impact": depth_impact,
            "description": depth_reason,
        }
    )

    probability = int(
        min(Decimal("100"), max(Decimal("0"), probability)).to_integral_value()
    )

    if probability >= 70:
        grade, label = "high", "Yuqori"
        next_steps.append("Hujjatlarni tayyorlab, bankka onlayn ariza topshirishingiz mumkin.")
    elif probability >= 40:
        grade, label = "medium", "O'rtacha"
        next_steps.append("Qarz yukini kamaytirish yoki daromadni oshirish ehtimolni ko'taradi.")
    else:
        grade, label = "low", "Past"
        next_steps.append("Avval ballni ko'taring va qarzlarni kamaytiring — keyin qayta tekshiring.")
    next_steps.append(
        "Bu bashorat faqat hisob-kitob — yakuniy qaror har doim kredit beruvchiga tegishli."
    )

    return {
        "score": score,
        "risk_level": risk_level_for_score(score) if score is not None else None,
        "probability": probability,
        "grade": grade,
        "label": label,
        "debt_to_income_ratio": dti,
        "factors": factors,
        "reasons": reasons,
        "next_steps": next_steps,
        # Phase 4: riba-free profiles are halal-financing candidates.
        "is_halal_candidate": not riba_exposure,
        "halal_note": (
            _RIBA_EXPOSED_NOTE.get(lang, _RIBA_EXPOSED_NOTE["uz"])
            if riba_exposure
            else _HALAL_CANDIDATE_NOTE.get(lang, _HALAL_CANDIDATE_NOTE["uz"])
        ),
    }


def compute_eligibility(db: Session, user: User, lang: str = "uz") -> dict:
    """Gather the user's data and run the Approval Odds estimate."""
    snapshot = get_latest(db, user.id)
    score = snapshot.score if snapshot is not None else None

    monthly_income = user.monthly_income or ZERO

    # Monthly payment on open loans (schedule known).
    loan_payments = sum(
        (loan.monthly_payment or ZERO)
        for loan in user.loans
        if loan.status == "active"
    )
    # Outstanding borrowed debts have no schedule — spread over 6 months.
    borrowed_balance = sum(
        (debt.remaining or ZERO)
        for debt in user.debts
        if debt.direction == "borrowed" and debt.status in ("active", "overdue")
    )
    monthly_debt_payment = loan_payments + borrowed_balance / DEBT_SPREAD_MONTHS

    # Phase 4: any active interest-bearing loan means the profile is exposed to
    # riba and is therefore not a halal-financing candidate yet.
    riba_exposure = any(
        loan.status == "active" and (loan.interest_rate or ZERO) > ZERO
        for loan in user.loans
    )

    metrics = compute_metrics(db, user)
    history_months = metrics["months_of_history"]

    result = estimate_approval_odds(
        score=score,
        monthly_income=monthly_income,
        monthly_debt_payment=monthly_debt_payment,
        history_months=history_months,
        riba_exposure=riba_exposure,
        lang=lang,
    )
    result["monthly_income"] = monthly_income
    result["monthly_debt_payment"] = monthly_debt_payment
    return result

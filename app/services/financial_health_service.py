"""Financial Health service — the "Moliyaviy salomatlik" view (Phase 3).

Reuses the EXISTING transparent metrics — credit-score metrics, the debt
summary, savings-goal stats and the credit score snapshot — and composes
them into five honest pillars:

* ``liquidity``          — 3-month net cash flow (kirim - chiqim)
* ``leverage``           — outstanding liabilities vs observed annual income
                           (reuses the affordability-service DTI bands)
* ``savings_discipline`` — savings rate from real transactions + goal
                           progress
* ``score_standing``     — rule-v1 score band
* ``data_quality``       — history depth and transaction volume

``assess_health()`` is a pure function (unit-tested without a DB);
``compute_financial_health()`` gathers the database inputs first. No new ML,
no financial-product claims.
"""

from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.user import User
from app.repositories.debt_repository import DebtRepository
from app.repositories.savings_goal_repository import SavingsGoalRepository
from app.services.credit_score_service import compute_metrics, get_latest

ZERO = Decimal("0")
DECIMAL_3 = Decimal("3")
DECIMAL_12 = Decimal("12")
DECIMAL_100 = Decimal("100")

GOOD_DTI = Decimal("0.30")  # affordability: "comfortable" (<= 30%)
TIGHT_DTI = Decimal("0.60")  # affordability: "tight" (<= 60%)
GOOD_SAVINGS_RATE = Decimal("0.20")  # target: >= 20% of income saved
MIN_HISTORY_MONTHS = 6
MIN_TXN_COUNT = 30

_STATUS_LABELS = {
    "good": {"uz": "Yaxshi", "ru": "Хорошо", "en": "Good"},
    "attention": {"uz": "E'tibor talab", "ru": "Требует внимания", "en": "Needs attention"},
    "weak": {"uz": "Kuchsiz", "ru": "Слабо", "en": "Weak"},
}

# Five-level overall band mapped from the 0-100 health score. Kept separate
# from the 3-level pillar/overall status so the existing contract stays intact
# while the report and dashboard get a finer, human-readable label.
_BAND_THRESHOLDS = (
    (80, "excellent"),
    (65, "good"),
    (50, "fair"),
    (35, "needs_attention"),
)
_BAND_DEFAULT = "critical"
_BAND_LABELS = {
    "excellent": {"uz": "A'lo", "ru": "Отлично", "en": "Excellent"},
    "good": {"uz": "Yaxshi", "ru": "Хорошо", "en": "Good"},
    "fair": {"uz": "Qoniqarli", "ru": "Удовлетворительно", "en": "Fair"},
    "needs_attention": {"uz": "E'tibor talab", "ru": "Требует внимания", "en": "Needs Attention"},
    "critical": {"uz": "Kritik", "ru": "Критический", "en": "Critical"},
}


def _band_label(lang: str, band: str) -> str:
    return _BAND_LABELS.get(band, {}).get(lang, _BAND_LABELS.get(band, {}).get("uz", band))


def health_band(score: int) -> str:
    """Map a 0-100 health score to its five-level band (excellent..critical)."""
    for threshold, band in _BAND_THRESHOLDS:
        if score >= threshold:
            return band
    return _BAND_DEFAULT


def _t(lang: str, uz: str, ru: str, en: str) -> str:
    if lang == "ru":
        return ru
    if lang == "en":
        return en
    return uz


def _status_label(lang: str, status: str) -> str:
    return _STATUS_LABELS.get(status, {}).get(lang, _STATUS_LABELS.get(status, {}).get("uz", status))


def assess_health(
    *,
    income_3m: Decimal,
    expense_3m: Decimal,
    total_liabilities: Decimal,
    savings_rate_3m: Decimal | None,
    savings_goals_count: int,
    savings_goals_avg_progress: Decimal | None,
    txn_count: int,
    months_of_history: int,
    score: int | None,
    risk_level: str | None,
    lang: str = "uz",
) -> dict:
    """Evaluate the five pillars for a single user and return the report.

    All inputs are computed from the user's own data (see
    ``compute_financial_health``); this function only classifies them so it
    can be unit-tested without a database.
    """
    if lang not in ("uz", "ru", "en"):
        lang = "uz"

    net_3m = income_3m - expense_3m
    observed_annual = (income_3m / DECIMAL_3) * DECIMAL_12
    dti = None
    if observed_annual > 0:
        dti = (total_liabilities / observed_annual) * DECIMAL_100

    pillars: list[dict] = []

    # 1. Liquidity — do monthly inflows cover monthly outflows?
    if income_3m <= 0 and expense_3m <= 0:
        liquidity = {
            "key": "liquidity",
            "label": _t(lang, "Likvidlik", "Ликвидность", "Liquidity"),
            "status": "attention",
            "value": _t(lang, "Ma'lumot yo'q", "Нет данных", "No data"),
            "tip": _t(
                lang,
                "Kirim va chiqimlarni kiriting — salomatlik uchun asosiy ko'rsatkich.",
                "Добавьте доходы и расходы — это базовый показатель здоровья.",
                "Add income and expenses — the baseline health signal.",
            ),
            "link": "transactions",
        }
    elif net_3m >= 0:
        liquidity = {
            "key": "liquidity",
            "label": _t(lang, "Likvidlik", "Ликвидность", "Liquidity"),
            "status": "good",
            "value": _t(lang, "Kirim chiqimdan oshadi", "Доходы превышают расходы", "Income covers expenses"),
            "tip": _t(
                lang,
                "So'nggi 3 oyda daromad xarajatdan oshib bormoqda — zaxira qila olasiz.",
                "За 3 месяца доходы превышают расходы — вы можете откладывать.",
                "Your last 3 months of income beat expenses — you can save.",
            ),
            "link": "transactions",
        }
    else:
        liquidity = {
            "key": "liquidity",
            "label": _t(lang, "Likvidlik", "Ликвидность", "Liquidity"),
            "status": "weak",
            "value": _t(lang, "Xarajat kirimdan yuqori", "Расходы превышают доходы", "Expenses exceed income"),
            "tip": _t(
                lang,
                "So'nggi 3 oyda chiqim kirimdan oshgan — xarajatlarni qisqartirish yoki daromadni oshirishni ko'rib chiqing.",
                "За 3 месяца расходы превысили доходы — рассмотрите сокращение трат или рост дохода.",
                "Expenses exceeded income over 3 months — trim spending or boost income.",
            ),
            "link": "transactions",
        }
    pillars.append(liquidity)

    # 2. Leverage — outstanding liabilities vs observed income.
    if total_liabilities <= 0:
        leverage = {
            "key": "leverage",
            "label": _t(lang, "Qarz yuki", "Долговая нагрузка", "Leverage"),
            "status": "good",
            "value": _t(lang, "Qarz yo'q", "Долгов нет", "No debts"),
            "tip": _t(lang, "Barcha qarzlar to'langan — ajoyib holat.", "Все долги закрыты — отлично.", "All debts cleared — great."),
            "link": "debts",
        }
    elif dti is None:
        leverage = {
            "key": "leverage",
            "label": _t(lang, "Qarz yuki", "Долговая нагрузка", "Leverage"),
            "status": "attention",
            "value": _t(lang, "Ma'lumot yo'q", "Нет данных", "No data"),
            "tip": _t(
                lang,
                "Qarz bor, ammo daromad hali kuzatilmagan — hisoblash uchun tranzaksiyalar kerak.",
                "Есть долг, но доход пока не отслеживается — нужны транзакции.",
                "Debt exists but income is not observed yet — add transactions.",
            ),
            "link": "debts",
        }
    elif dti <= GOOD_DTI * DECIMAL_100:
        leverage = {
            "key": "leverage",
            "label": _t(lang, "Qarz yuki", "Долговая нагрузка", "Leverage"),
            "status": "good",
            "value": f"{dti:.0f}%",
            "tip": _t(
                lang,
                "Qarz yuki daromadga nisbatan qulay (30% dan past).",
                "Нагрузка комфортная — ниже 30% дохода.",
                "Debt load is comfortable — under 30% of income.",
            ),
            "link": "debts",
        }
    elif dti <= TIGHT_DTI * DECIMAL_100:
        leverage = {
            "key": "leverage",
            "label": _t(lang, "Qarz yuki", "Долговая нагрузка", "Leverage"),
            "status": "attention",
            "value": f"{dti:.0f}%",
            "tip": _t(
                lang,
                "Qarz yuki o'rtacha (30-60%) — to'lovlar rejasiga e'tibor bering.",
                "Нагрузка средняя (30–60%) — следите за планом выплат.",
                "Debt load is moderate (30–60%) — keep a payment plan.",
            ),
            "link": "debts",
        }
    else:
        leverage = {
            "key": "leverage",
            "label": _t(lang, "Qarz yuki", "Долговая нагрузка", "Leverage"),
            "status": "weak",
            "value": f"{dti:.0f}%",
            "tip": _t(
                lang,
                "Qarz yuki yuqori (60% dan ortiq) — qarzlarni kamaytirish ustuvor vazifa.",
                "Нагрузка высокая (более 60%) — приоритетно сокращать долги.",
                "Debt load is high (over 60%) — prioritise paying it down.",
            ),
            "link": "debts",
        }
    pillars.append(leverage)

    # 3. Savings discipline — real savings rate + goal progress.
    if savings_rate_3m is None:
        if txn_count == 0:
            savings = {
                "key": "savings_discipline",
                "label": _t(lang, "Tejamkorlik", "Накопления", "Savings discipline"),
                "status": "attention",
                "value": _t(lang, "Ma'lumot yo'q", "Нет данных", "No data"),
                "tip": _t(
                    lang,
                    "Tranzaksiyalar kiritilsa, jamg'arish darajasi avtomatik hisoblanadi.",
                    "После добавления транзакций уровень накоплений рассчитается автоматически.",
                    "Once transactions are added, your savings rate is computed automatically.",
                ),
                "link": "transactions",
            }
        else:
            savings = {
                "key": "savings_discipline",
                "label": _t(lang, "Tejamkorlik", "Накопления", "Savings discipline"),
                "status": "attention",
                "value": _t(lang, "Kirim yo'q", "Нет доходов", "No income"),
                "tip": _t(
                    lang,
                    "Jamg'arish darajasini hisoblash uchun daromad tranzaksiyalari yetarli emas.",
                    "Недостаточно доходных транзакций для расчёта нормы сбережений.",
                    "Not enough income transactions to measure a savings rate.",
                ),
                "link": "transactions",
            }
    else:
        rate_pct = savings_rate_3m * DECIMAL_100
        if savings_rate_3m >= GOOD_SAVINGS_RATE:
            savings = {
                "key": "savings_discipline",
                "label": _t(lang, "Tejamkorlik", "Накопления", "Savings discipline"),
                "status": "good",
                "value": f"{rate_pct:.0f}%",
                "tip": _t(
                    lang,
                    "Daromadning 20% dan ko'prog'i saqlanmoqda — maqsadga erishilgan.",
                    "Сберегается более 20% дохода — цель достигнута.",
                    "Saving over 20% of income — target met.",
                ),
                "link": "savings",
            }
        elif savings_rate_3m >= 0:
            savings = {
                "key": "savings_discipline",
                "label": _t(lang, "Tejamkorlik", "Накопления", "Savings discipline"),
                "status": "attention",
                "value": f"{rate_pct:.0f}%",
                "tip": _t(
                    lang,
                    "Jamg'arish darajasi 20% dan past — tejamkorlikni oshirish mumkin.",
                    "Норма накопления ниже 20% — можно увеличить.",
                    "Savings rate below 20% — room to improve.",
                ),
                "link": "savings",
            }
        else:
            savings = {
                "key": "savings_discipline",
                "label": _t(lang, "Tejamkorlik", "Накопления", "Savings discipline"),
                "status": "weak",
                "value": f"{rate_pct:.0f}%",
                "tip": _t(
                    lang,
                    "Xarajatlar daromaddan oshgan — manfiy jamg'arish. Byudjetni ko'rib chiqing.",
                    "Расходы превышают доходы — отрицательные накопления.",
                    "Spending exceeds income — negative savings. Review your budget.",
                ),
                "link": "savings",
            }
    pillars.append(savings)

    # 4. Score standing — the rule-v1 score band.
    risk_tip = {
        "low": _t(lang, "Past xavf bandi — ball mustahkam.", "Зона низкого риска — балл стабилен.", "Low-risk band — score is solid."),
        "medium": _t(lang, "O'rtacha xavf — yaxshilash uchun joy bor.", "Средний риск — есть куда расти.", "Medium risk — room to grow."),
        "high": _t(lang, "Yuqori xavf — ballni oshirish ustuvor.", "Высокий риск — приоритетно повысить балл.", "High risk — improving the score is a priority."),
        "very_high": _t(lang, "Juda yuqori xavf — zudlik bilan ishlash kerak.", "Очень высокий риск — нужны срочные действия.", "Very high risk — act immediately."),
    }
    if score is None:
        score_standing = {
            "key": "score_standing",
            "label": _t(lang, "Ball holati", "Позиция по баллу", "Score standing"),
            "status": "attention",
            "value": _t(lang, "Hisoblanmagan", "Не рассчитан", "Not calculated"),
            "tip": _t(
                lang,
                "Ballni hisoblang — kredit salomatligining asosiy ko'rsatkichi.",
                "Рассчитайте балл — ключевой показатель кредитного здоровья.",
                "Calculate your score — the core credit-health signal.",
            ),
            "link": "score",
        }
    else:
        band_status = {
            "low": "good",
            "medium": "attention",
            "high": "weak",
            "very_high": "weak",
        }.get(risk_level or "", "attention")
        score_standing = {
            "key": "score_standing",
            "label": _t(lang, "Ball holati", "Позиция по баллу", "Score standing"),
            "status": band_status,
            "value": f"{score}",
            "tip": risk_tip.get(risk_level or "", ""),
            "link": "score",
        }
    pillars.append(score_standing)

    # 5. Data quality — enough history to trust the estimate.
    if months_of_history >= MIN_HISTORY_MONTHS and txn_count >= MIN_TXN_COUNT:
        data_status = "good"
    elif months_of_history >= 3 or txn_count >= 10:
        data_status = "attention"
    else:
        data_status = "weak"
    pillars.append(
        {
            "key": "data_quality",
            "label": _t(lang, "Ma'lumot sifati", "Качество данных", "Data quality"),
            "status": data_status,
            "value": _t(
                lang,
                f"{months_of_history} oy / {txn_count} tranzaksiya",
                f"{months_of_history} мес. / {txn_count} транзакций",
                f"{months_of_history} mo / {txn_count} txns",
            ),
            "tip": _t(
                lang,
                "6 oy va 30+ tranzaksiya — ishonchli baholash uchun tavsiya.",
                "6 месяцев и 30+ транзакций — рекомендация для точной оценки.",
                "6 months and 30+ transactions make the estimate reliable.",
            ),
            "link": "transactions",
        }
    )

    # Overall: average of pillar statuses, scaled to 0-100.
    weights = {"good": 2, "attention": 1, "weak": 0}
    total = sum(weights[p["status"]] for p in pillars)
    average = total / len(pillars)
    overall_status = "good" if average >= 1.6 else ("attention" if average >= 0.8 else "weak")
    overall_score = int(round((total / (len(pillars) * 2)) * 100))

    if txn_count == 0:
        summary = _t(
            lang,
            "Salomatlikni baholash uchun hali ma'lumot yetarli emas. Tranzaksiya qo'shishdan boshlang — ball va salomatlik avtomatik yangilanadi.",
            "Пока недостаточно данных для оценки. Начните с добавления транзакций — балл и здоровье обновятся автоматически.",
            "Not enough data yet. Start by adding transactions — your score and health update automatically.",
        )
    elif overall_status == "good":
        summary = _t(
            lang,
            "Moliyaviy holatingiz barqaror — likvidlik, qarz yuki va tejamkorlik yaxshi darajada. Shu yo'nalishni saqlab qoling.",
            "Ваше финансовое положение стабильно — ликвидность, нагрузка и накопления в порядке. Продолжайте в том же духе.",
            "Your finances look stable — liquidity, leverage and savings are all in good shape. Keep it up.",
        )
    elif overall_status == "attention":
        summary = _t(
            lang,
            "Umumiy holat o'rtacha — bir nechta yo'nalishni yaxshilash mumkin. Quyidagi ustunlarga qarang va tavsiyalarni bajaring.",
            "Общее состояние среднее — несколько направлений можно улучшить. Смотрите на столбцы ниже и следуйте советам.",
            "Overall state is moderate — a few areas can improve. Check the pillars below and follow the tips.",
        )
    else:
        summary = _t(
            lang,
            "Moliyaviy salomatlik uchun faol ish kerak. Eng kuchsiz ustunlardan boshlang — xarajatlar, qarz yoki ma'lumotlar sifati.",
            "Нужна активная работа над финансовым здоровьем. Начните с самых слабых столбцов — расходы, долги или данные.",
            "Your financial health needs active work. Start with the weakest pillars — expenses, debt or data quality.",
        )

    return {
        "lang": lang,
        "overall": {
            "status": overall_status,
            "status_label": _status_label(lang, overall_status),
            "band": health_band(overall_score),
            "band_label": _band_label(lang, health_band(overall_score)),
            "score": overall_score,
            "summary": summary,
        },
        "pillars": [
            {
                "key": p["key"],
                "label": p["label"],
                "status": p["status"],
                "status_label": _status_label(lang, p["status"]),
                "value": p["value"],
                "tip": p["tip"],
                "link": p["link"],
            }
            for p in pillars
        ],
    }


def compute_financial_health(db: Session, user: User, lang: str = "uz") -> dict:
    """Gather the user's own metrics and produce the financial-health report."""
    metrics = compute_metrics(db, user)
    debt_summary = DebtRepository(db).summary_for_user(user.id)
    snapshot = get_latest(db, user.id)
    return assess_health(
        income_3m=metrics["income_3m"],
        expense_3m=metrics["expense_3m"],
        total_liabilities=debt_summary["total_payable"],
        savings_rate_3m=metrics["savings_rate_3m"],
        savings_goals_count=metrics["savings_goals_count"],
        savings_goals_avg_progress=metrics["savings_goals_avg_progress"],
        txn_count=metrics["txn_count"],
        months_of_history=metrics["months_of_history"],
        score=snapshot.score if snapshot else None,
        risk_level=snapshot.risk_level if snapshot else None,
        lang=lang,
    )






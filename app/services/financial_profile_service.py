"""Financial Profile service — Faza 2.1: yagona moliyaviy profil (aggregate).

Roadmap 2.1 bandi income, expenses, DTI, savings rate, net worth, on-time
payment, data depth va Islamic omillarni bitta snapshot'ga birlashtirgan
"Financial Profile"ni so'raydi. Kodbaza bu qismlarning har birini allaqachon
jonli hisoblaydi (credit-score metrics, net worth, debt summary, zakat),
shuning uchun faza *aggregate endpoint* variantini tanlaydi — ortiqcha
``financial_profiles`` jadvali o'rniga: har bir raqam manba ma'lumotlardan
hosil qilinadi va hech qachon sinxrondan chiqib qolmaydi.

``compose_financial_profile()`` — sof funksiya (DBsiz unit-testlanadi);
``compute_financial_profile()`` avval ma'lumotlarni yig'adi — financial-health
servisidagi kabi pattern.
"""

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.user import User
from app.repositories.debt_repository import DebtRepository
from app.services.credit_score_service import compute_metrics, get_latest
from app.services.financial_health_service import MIN_HISTORY_MONTHS, MIN_TXN_COUNT
from app.services.net_worth_service import compute_net_worth
from app.services.shariah_rules import (
    compliance_score as shariah_compliance_score,
    haram_spend_stats,
)
from app.services.zakat_service import (
    calculate_zakat,
    paid_zakat_for_year,
)

ZERO = Decimal("0")
THREE = Decimal("3")
TWELVE = Decimal("12")

# DTI bandlari affordability_service chegaralari bilan sinxron saqlanadi.
_COMFORTABLE_DTI = Decimal("0.30")
_TIGHT_DTI = Decimal("0.60")

_DTI_STATUS_LABELS = {
    "comfortable": {
        "uz": "Keng imkoniyat — qarz yuki daromadga nisbatan past",
        "ru": "Свободно — долговая нагрузка низкая относительно дохода",
        "en": "Comfortable — debt burden is low relative to income",
    },
    "tight": {
        "uz": "Cheklangan — qarz yuki o'rtacha; to'lovlarni rejalashtiring",
        "ru": "Ограниченно — нагрузка средняя; планируйте платежи",
        "en": "Tight — debt burden is moderate; plan your payments",
    },
    "limited": {
        "uz": "Qiyin — qarz yuki yuqori; avval qarzlarni kamaytiring",
        "ru": "Сложно — нагрузка высокая; сначала сократите долги",
        "en": "Limited — debt burden is high; reduce debts first",
    },
    "no_income": {
        "uz": "Daromad aniqlanmadi — hisoblash mumkin emas",
        "ru": "Доход не определён — расчёт невозможен",
        "en": "No income detected — cannot compute",
    },
}

_RIBA_NOTES = {
    "exposed": {
        "uz": "Faol kreditlarda foiz (riba) mavjud — halol moliyalashtirishga o'tishni ko'rib chiqing.",
        "ru": "Активные кредиты содержат процент (риба) — рассмотрите переход на халяльное финансирование.",
        "en": "Active loans carry interest (riba) — consider switching to halal financing.",
    },
    "none": {
        "uz": "Riba (foiz) bilan bog'liq faol kredit topilmadi.",
        "ru": "Активных кредитов с рибой (процентом) не найдено.",
        "en": "No interest-bearing (riba) active loans found.",
    },
}


def _t(lang: str, uz: str, ru: str, en: str) -> str:
    if lang == "ru":
        return ru
    if lang == "en":
        return en
    return uz


def _money(value) -> Decimal:
    return Decimal(str(value)) if value is not None else ZERO


def compose_financial_profile(
    *,
    metrics: dict,
    net_worth: dict,
    debt_total: Decimal,
    zakat: dict,
    riba_exposure: bool,
    compliance_score: int | None = None,
    score: int | None,
    risk_level: str | None,
    model_version: str | None,
    lang: str = "uz",
) -> dict:
    """Pure aggregation of the user's financial profile (unit-testable).

    Every input is a precomputed snapshot (metrics dict, net-worth dict,
    debt total, zakat dict, riba flag, score snapshot) so the math can be
    tested without a database — same pattern as ``assess_health``.
    """
    income_3m = _money(metrics.get("income_3m"))
    expense_3m = _money(metrics.get("expense_3m"))
    declared_monthly = _money(metrics.get("declared_monthly_income"))

    observed_monthly = income_3m / THREE
    if observed_monthly > ZERO:
        income_basis = "observed"
        monthly_income = observed_monthly
    elif declared_monthly > ZERO:
        income_basis = "declared"
        monthly_income = declared_monthly
    else:
        income_basis = "none"
        monthly_income = ZERO

    # Annualized debt-to-income, consistent with the affordability service.
    annual_dti: Decimal | None = None
    dti_status = "no_income"
    if monthly_income > ZERO:
        annual_income = monthly_income * TWELVE
        annual_dti = debt_total / annual_income
        if annual_dti < _COMFORTABLE_DTI:
            dti_status = "comfortable"
        elif annual_dti < _TIGHT_DTI:
            dti_status = "tight"
        else:
            dti_status = "limited"

    total_months = int(metrics.get("total_months", 0))
    negative_months = int(metrics.get("negative_months", 0))
    on_time_ratio: Decimal | None = None
    if total_months > 0:
        on_time_ratio = Decimal(total_months - negative_months) / Decimal(total_months)

    share_of_income: Decimal | None = None
    if income_3m > ZERO:
        share_of_income = expense_3m / income_3m

    months_of_history = int(metrics.get("months_of_history", 0))
    txn_count = int(metrics.get("txn_count", 0))

    return {
        "lang": lang,
        "income": {
            "observed_monthly": observed_monthly,
            "declared_monthly": declared_monthly,
            "basis": income_basis,
            "volatility": metrics.get("monthly_income_volatility"),
            "coverage": metrics.get("income_coverage"),
            "months_with_income": int(metrics.get("month_count_with_income", 0)),
        },
        "expenses": {
            "monthly_avg": expense_3m / THREE,
            "share_of_income": share_of_income,
        },
        "debt": {
            "total": debt_total,
            "annual_dti": annual_dti,
            "dti_status": dti_status,
            "dti_status_label": _t(lang, **_DTI_STATUS_LABELS[dti_status]),
        },
        "savings": {
            "rate_3m": metrics.get("savings_rate_3m"),
            "goals_active": int(metrics.get("savings_goals_count", 0)),
            "goals_completed": int(metrics.get("savings_goals_completed", 0)),
            "avg_progress": metrics.get("savings_goals_avg_progress"),
        },
        "net_worth": {
            "cash_balance": net_worth["cash_balance"],
            "savings_balance": net_worth["savings_balance"],
            "total_assets": net_worth["total_assets"],
            "total_liabilities": net_worth["total_liabilities"],
            "net_worth": net_worth["net_worth"],
        },
        "payment_discipline": {
            "negative_months": negative_months,
            "total_months": total_months,
            "on_time_ratio": on_time_ratio,
        },
        "data_depth": {
            "months_of_history": months_of_history,
            "txn_count": txn_count,
            "enough_data": (
                months_of_history >= MIN_HISTORY_MONTHS and txn_count >= MIN_TXN_COUNT
            ),
        },
        "islamic_factors": {
            "zakat": {
                "net_assets": zakat["net_assets"],
                "nisab_met": zakat["nisab_met"],
                "zakat_amount": zakat["zakat_amount"],
                "nisab_amount": zakat["nisab_amount"],
            },
            "riba_exposure": riba_exposure,
            "riba_note": _t(
                lang, **_RIBA_NOTES["exposed" if riba_exposure else "none"]
            ),
            "compliance_score": compliance_score,
        },
        "score": {
            "score": score,
            "risk_level": risk_level,
            "model_version": model_version,
        },
    }


def compute_financial_profile(db: Session, user: User, lang: str = "uz") -> dict:
    """Gather the user's own data and compose the financial-profile snapshot."""
    metrics = compute_metrics(db, user)
    snapshot = get_latest(db, user.id)
    debt_total = DebtRepository(db).summary_for_user(user.id)["total_payable"]
    riba_exposure = any(
        loan.status == "active" and (loan.interest_rate or ZERO) > ZERO
        for loan in user.loans
    )
    zakat = calculate_zakat(db, user.id)
    return compose_financial_profile(
        metrics=metrics,
        net_worth=compute_net_worth(db, user.id),
        debt_total=debt_total,
        zakat=zakat,
        riba_exposure=riba_exposure,
        compliance_score=shariah_compliance_score(
            riba_exposure=riba_exposure,
            haram_spend_count=haram_spend_stats(db, user.id)["count"],
            zakat_paid_this_year=paid_zakat_for_year(
                db, user.id, date.today().year
            )
            > ZERO,
            nisab_met=zakat["nisab_met"],
        ),
        score=snapshot.score if snapshot is not None else None,
        risk_level=snapshot.risk_level if snapshot is not None else None,
        model_version=snapshot.model_version if snapshot is not None else None,
        lang=lang,
    )

"""To'lov qobiliyati (affordability) helper — Phase 2, Task 4.

Pure financing-readiness math on the user's own metrics: **no interest rate,
no product offer**. This is the PATH A-friendly Option A calculator: it answers
"what can this profile sustainably afford per month?" using the same
transparent metrics the 300-850 rule engine uses, and it is explicitly NOT a
halal/Shariah product launch.

Conservative assumptions (documented, kept in sync with the Approval Odds
module):
- a borrower can sustainably devote up to ``MAX_DTI`` (35%) of monthly income
  to fixed payments,
- a lump debt without a schedule is spread over ``DEBT_SPREAD_MONTHS`` months
  as a proxy monthly burden,
- ``income_basis`` prefers *observed* (3-month average) income over the
  self-declared value, because observed income is what the bank would verify.
"""

from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.user import User
from app.repositories.debt_repository import DebtRepository
from app.services.credit_score_service import compute_metrics

ZERO = Decimal("0")
MAX_DTI = Decimal("0.35")  # max share of monthly income for fixed payments
DEBT_SPREAD_MONTHS = Decimal("6")  # months a lump debt is spread over
OBSERVED_MONTHS = Decimal("3")  # window used by income_3m

# Debt-to-annual-income bands for the honest status label.
_COMFORTABLE_DTI = Decimal("0.30")
_TIGHT_DTI = Decimal("0.60")

DISCLAIMER = (
    "To'lov qobiliyati — bu an'anaviy kredit qobiliyatini baholash matematikasi. "
    "Bu foizli kredit taklifi emas va Islomiy moliyalashtirish mahsuloti emas."
)


def _money(value) -> Decimal:
    return Decimal(str(value)) if value is not None else ZERO


def compute_affordability_from_metrics(metrics: dict, debt_total) -> dict:
    """Pure affordability math over a metrics dict + debt total (unit-testable)."""
    observed_monthly = _money(metrics["income_3m"]) / OBSERVED_MONTHS
    declared_monthly = _money(metrics["declared_monthly_income"])
    debt_total = _money(debt_total)
    monthly_debt_burden = debt_total / DEBT_SPREAD_MONTHS

    if observed_monthly > 0:
        income_basis = "observed"
        monthly_income = observed_monthly
    elif declared_monthly > 0:
        income_basis = "declared"
        monthly_income = declared_monthly
    else:
        income_basis = "none"
        monthly_income = ZERO

    if income_basis == "none":
        status = "no_income"
        status_label = "Daromad aniqlanmadi — hisoblash mumkin emas"
    elif income_basis == "declared":
        status = "declared_only"
        status_label = (
            "Ma'lumot yetarli emas — tranzaksiyalar orqali kuzatilgan daromad "
            "kerak (kuzatilgan daromad ishonchliroq)"
        )
    else:
        # Annualized debt-to-income: observed 3-month income annualized.
        annual_income = observed_monthly * Decimal("12")
        dti = debt_total / annual_income if annual_income > 0 else Decimal("9")
        if dti < _COMFORTABLE_DTI:
            status, status_label = "comfortable", "Keng imkoniyat — qarz yuki daromadga nisbatan past"
        elif dti < _TIGHT_DTI:
            status, status_label = "tight", "Cheklangan — qarz yuki o'rtacha; to'lovlarni rejalashtiring"
        else:
            status, status_label = "limited", "Qiyin — qarz yuki yuqori; avval qarzlarni kamaytiring"

    capacity = monthly_income * MAX_DTI
    max_installment = max(capacity - monthly_debt_burden, ZERO)

    return {
        "income_basis": income_basis,
        "observed_monthly_income": observed_monthly,
        "declared_monthly_income": declared_monthly,
        "total_debt": debt_total,
        "estimated_monthly_debt_burden": monthly_debt_burden,
        "status": status,
        "status_label": status_label,
        "recommended_max_installment": max_installment,
        "explanation": [
            f"Kuzatilgan oylik daromad (3 oy o'rtacha): {observed_monthly:,.0f} so'm",
            f"E'lon qilingan oylik daromad: {declared_monthly:,.0f} so'm",
            f"Jami qarz qoldig'i: {debt_total:,.0f} so'm",
            f"Hisobiy oylik qarz yuki (6 oyga taqsimlangan): {monthly_debt_burden:,.0f} so'm",
            f"Barqaror to'lov chegarasi (daromadning 35%): {capacity:,.0f} so'm",
        ],
        "disclaimer": DISCLAIMER,
    }


def compute_affordability(db: Session, user: User) -> dict:
    """Gather DB inputs, then delegate to the pure math above."""
    metrics = compute_metrics(db, user)
    debt_total = DebtRepository(db).summary_for_user(user.id)["total_payable"]
    return compute_affordability_from_metrics(metrics, debt_total)

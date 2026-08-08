"""Pydantic schemas for the financial profile (/financial-profile).

Faza 2.1 aggregate: barcha raqamlar tranzaksiya + profil ma'lumotlaridan jonli
hisoblanadi (saqlanmaydi), shuning uchun faqat o'qish uchun snapshot.
"""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.schemas.net_worth import NetWorth


class IncomeProfile(BaseModel):
    """Observed vs declared monthly income plus stability signals."""

    # 3-month average observed monthly income (tranzaksiyadan).
    observed_monthly: Decimal = Decimal("0")
    # Self-declared monthly income (user profile).
    declared_monthly: Decimal = Decimal("0")
    # observed | declared | none — which basis is used for the DTI math.
    basis: str = "none"
    # Coefficient of variation of monthly income (None until 2+ income months).
    volatility: Decimal | None = None
    # observed 3m income / (declared income * 3) — declared-income honesty.
    coverage: Decimal | None = None
    months_with_income: int = 0


class ExpenseProfile(BaseModel):
    """Observed monthly expense average and its share of income."""

    monthly_avg: Decimal = Decimal("0")
    # expense_3m / income_3m (0..1+); None when income is zero.
    share_of_income: Decimal | None = None


class DebtProfile(BaseModel):
    """Total outstanding liabilities and the annualized debt-to-income ratio."""

    total: Decimal = Decimal("0")
    # total / (observed monthly income * 12); None without income.
    annual_dti: Decimal | None = None
    # comfortable | tight | limited | no_income (affordability bands).
    dti_status: str = "no_income"
    dti_status_label: str = ""


class SavingsProfile(BaseModel):
    """Savings rate from real transactions plus savings-goal engagement."""

    rate_3m: Decimal | None = None
    goals_active: int = 0
    goals_completed: int = 0
    avg_progress: Decimal | None = None


class PaymentDiscipline(BaseModel):
    """On-time proxy: how many tracked months spent within income."""

    negative_months: int = 0
    total_months: int = 0
    # (total_months - negative_months) / total_months; None when no history.
    on_time_ratio: Decimal | None = None


class DataDepth(BaseModel):
    """History depth and transaction volume behind the profile."""

    months_of_history: int = 0
    txn_count: int = 0
    # True once history >= 6 months and txn count >= 30 (health thresholds).
    enough_data: bool = False


class ZakatFactor(BaseModel):
    """Zakat snapshot (2.5% of net zakatable assets)."""

    net_assets: Decimal = Decimal("0")
    nisab_met: bool = False
    zakat_amount: Decimal = Decimal("0")
    nisab_amount: Decimal = Decimal("0")


class IslamicFactors(BaseModel):
    """Shariah-awareness signals: zakat obligation and riba exposure."""

    zakat: ZakatFactor = ZakatFactor()
    # Any active loan with interest_rate > 0 (PATH A dormant table).
    riba_exposure: bool = False
    riba_note: str = ""


class ScoreSnapshot(BaseModel):
    """Latest credit-score snapshot used by the profile."""

    model_config = ConfigDict(protected_namespaces=())

    score: int | None = None
    risk_level: str | None = None
    model_version: str | None = None


class FinancialProfileRead(BaseModel):
    """Consolidated financial profile: the roadmap 2.1 aggregate endpoint."""

    lang: str = "uz"
    income: IncomeProfile
    expenses: ExpenseProfile
    debt: DebtProfile
    savings: SavingsProfile
    net_worth: NetWorth
    payment_discipline: PaymentDiscipline
    data_depth: DataDepth
    islamic_factors: IslamicFactors
    score: ScoreSnapshot

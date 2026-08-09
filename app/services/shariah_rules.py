"""Shariah compliance rules — Phase 4 (Islamic Finance Foundation).

This module centralises the Shariah-conscious classification logic so the
rest of the platform (financial profile, report, /loans/eligibility, the
Islamic products API) speaks one consistent language:

- ``classify_text`` marks a free-text category/merchant as ``haram`` (matches a
  banned keyword such as alcohol/gambling/pork/conventional-interest banking),
  ``halal`` (an explicit halal keyword) or ``unknown``;
- ``riba_exposure`` detects any active interest-bearing loan (the ``loans``
  table is dormant conventional data, so it is the only riba source today);
- ``compliance_score`` turns the binary signals into a transparent 0-100 score
  used by ``GET /islamic/shariah-status`` and the financial profile.

Everything here is pure (no database) except ``haram_spend_stats``, which only
reads the user's own expense transactions.
"""

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.transaction import Transaction

ZERO = Decimal("0")

# Keywords that flag a transaction as non-permissible (haram) in Shariah.
# Matched case-insensitively against category label + merchant name.
BANNED_KEYWORDS = frozenset(
    {
        "alcohol",
        "alkogol",
        "spirt",
        "vodka",
        "pivo",
        "wine",
        "vino",
        "casino",
        "gambling",
        "qimor",
        "bet",
        "bukmeker",
        "poker",
        "lottery",
        "loter",
        "pork",
        "cho'chqa",
        "svinina",
        "riba",
        "interest",
        "foiz",
        "smoking",
        "chekil",
        "tabak",
        "sigaret",
    }
)

# Explicit halal-positive keywords (helpful for merchant/category labels).
HALAL_KEYWORDS = frozenset(
    {
        "halal",
        "halol",
        "zakat",
        "zakot",
        "sadaqa",
        "sadaka",
        "qurban",
        "iftor",
        "masjid",
        "murabaha",
        "ijara",
        "shariah",
        "shariat",
    }
)

def classify_text(text: str | None) -> str:
    """Return ``haram``, ``halal`` or ``unknown`` for a free-text label.

    Banned keywords win over halal keywords: a label like "Alkogol do'koni"
    must stay haram even if the merchant brand contains "halal".
    """
    if not text:
        return "unknown"
    lowered = text.lower()
    if any(kw in lowered for kw in BANNED_KEYWORDS):
        return "haram"
    if any(kw in lowered for kw in HALAL_KEYWORDS):
        return "halal"
    return "unknown"


def riba_exposure(loans) -> bool:
    """True when any loan is active and carries a positive interest rate.

    ``loans`` may be a list of SQLAlchemy ``Loan`` rows or lightweight objects
    exposing ``status`` and ``interest_rate`` (keeps this helper unit-testable
    without a database).
    """
    for loan in loans:
        if loan.status == "active" and (loan.interest_rate or ZERO) > ZERO:
            return True
    return False


def haram_spend_stats(db: Session, user_id: int) -> dict:
    """Count expense transactions flagged as haram by keyword.

    Returns the number of matching expense rows and their summed amount. The
    classification is a transparent keyword heuristic — never a religious
    ruling — and the result is labelled as such everywhere it is surfaced.
    """
    rows = db.execute(
        select(Transaction)
        .where(
            Transaction.user_id == user_id,
            Transaction.transaction_type == "expense",
        )
        .order_by(Transaction.id.desc())
    ).scalars()
    count = 0
    total = ZERO
    for txn in rows:
        if classify_text(txn.category) == "haram" or classify_text(
            txn.merchant_name
        ) == "haram":
            count += 1
            total += Decimal(str(txn.amount or ZERO))
    return {"count": count, "total": total}


def halal_spend_ratio(db: Session, user_id: int) -> Decimal | None:
    """Share of expense spend that is NOT keyword-flagged as haram.

    ``None`` when the user has no expense transactions at all.
    """
    totals = db.execute(
        select(
            func.coalesce(func.sum(Transaction.amount), 0).label("total"),
            func.count(Transaction.id).label("n"),
        ).where(
            Transaction.user_id == user_id,
            Transaction.transaction_type == "expense",
        )
    ).one()
    total_expense = Decimal(str(totals.total or ZERO))
    if total_expense <= ZERO:
        return None
    haram_total = haram_spend_stats(db, user_id)["total"]
    halal = total_expense - haram_total
    ratio = halal / total_expense
    return ratio.quantize(Decimal("0.001"))


def compliance_score(
    *,
    riba_exposure: bool,
    haram_spend_count: int,
    zakat_paid_this_year: bool,
    nisab_met: bool,
) -> int:
    """Transparent 0-100 Shariah-awareness score.

    Deterministic and database-free so it can be unit-tested directly:
    - starts at 60 (neutral, knowledge-first baseline),
    - -35 when the profile carries active riba loans,
    - -20 when haram-flagged expense rows were found,
    - +15 when zakat is paid (when nisab is met and payment recorded),
    - clamped to [0, 100].
    """
    score = 60
    if riba_exposure:
        score -= 35
    if haram_spend_count > 0:
        score -= 20
    if nisab_met and zakat_paid_this_year:
        score += 15
    return max(0, min(100, score))


def compliance_label(score: int, lang: str = "uz") -> str:
    """Localized label for the 0-100 compliance score."""
    if score >= 80:
        table = {
            "uz": "Halol yo'nalishda — riba va harom xarajatlarsiz profil",
            "ru": "Халяльный профиль — без рибы и харам-расходов",
            "en": "Halal-oriented — riba-free with no haram spends",
        }
    elif score >= 50:
        table = {
            "uz": "Shariah-oniylik shakllanmoqda — yaxshilash imkoniyati bor",
            "ru": "Осознанность формируется — есть возможности для улучшения",
            "en": "Shariah awareness forming — room to improve",
        }
    else:
        table = {
            "uz": "Riba/harom xarajatlar mavjud — yaxshilash uchun qadamlar tavsiya",
            "ru": "Обнаружены риба/харам-расходы — рекомендуются шаги по улучшению",
            "en": "Riba/haram spends detected — corrective steps recommended",
        }
    return table.get(lang, table["uz"])


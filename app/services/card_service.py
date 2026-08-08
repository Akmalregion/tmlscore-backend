"""Card Management service: business logic + AI analytics for payment cards.

Every function is ownership-scoped: users can only ever read or mutate their
own cards. The AI layer (health score, insights, smart notifications) follows
the same pattern as the credit-score engine — the scoring/insight functions
are **pure** (no database) and unit-tested directly, while the thin
database-backed helpers gather the inputs and persist results.

Design decisions:
- Full PANs are never stored; only ``last4`` and an optional masked number.
- Card state (freeze/lock, limits, online payments) is a TMLScore placeholder
  until the bank API integration lands — the UI labels it as a simulation.
- The balance is *simulated* from linked transactions until the bank API
  provides the real ledger balance.
"""

from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.payment_card import PaymentCard
from app.models.transaction import Transaction
from app.repositories.card_repository import CardRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.transaction_repository import TransactionRepository
from app.schemas.card import (
    VALID_CARD_TYPES,
    VALID_COLORS,
    VALID_NETWORKS,
    VALID_STATUSES,
    CardCreate,
    CardRead,
    CardUpdate,
)
from app.schemas.transaction import TransactionRead
from app.services.dashboard_service import _iter_months, _months_ago
from app.services.notification_service import create_notification

ZERO = Decimal("0")
HUNDRED = Decimal("100")
_ONE = Decimal("0.01")
_INT = Decimal("1")

# Salary detection keywords matched against merchant / category labels.
_SALARY_KEYWORDS = (
    "salary",
    "maosh",
    "ish haqi",
    "oklad",
    "зарплата",
    "заработная",
    "daromad",
)

# ---------------------------------------------------------------------------
# Pure AI engine: card health score (0-100)
# ---------------------------------------------------------------------------

# Factor weights (sum to 1.0).
HEALTH_WEIGHTS = {
    "income_stability": Decimal("0.20"),
    "spending_behavior": Decimal("0.20"),
    "budget_discipline": Decimal("0.15"),
    "debt_ratio": Decimal("0.15"),
    "savings_rate": Decimal("0.20"),
    "payment_consistency": Decimal("0.10"),
}

HEALTH_FACTOR_META = {
    "income_stability": {
        "label": "Daromad barqarorligi",
        "description": "Karta tarixida daromad qayd etilgan oylar ulushi.",
    },
    "spending_behavior": {
        "label": "Sarflash xulq-atvori",
        "description": "Xarajat daromadga nisbatan qanchalik past bo'lsa, shuncha yaxshi.",
    },
    "budget_discipline": {
        "label": "Limitga rioya qilish",
        "description": "Oylik xarajat oylik limitdan qanchalik past bo'lsa, shuncha yaxshi.",
    },
    "debt_ratio": {
        "label": "Qarz nisbati",
        "description": "Daromaddan ortiq sarflangan oylar ulushi qancha kam bo'lsa, shuncha yaxshi.",
    },
    "savings_rate": {
        "label": "Tejamkorlik darajasi",
        "description": "Daromaddan saqlab qolingan ulush (20%+ a'lo hisoblanadi).",
    },
    "payment_consistency": {
        "label": "To'lov izchilligi",
        "description": "Karta muntazam ishlatilgan oylar ulushi.",
    },
}

# (min_score, band, Uzbek label) — highest threshold first.
HEALTH_BANDS = (
    (85, "excellent", "A'lo"),
    (70, "good", "Yaxshi"),
    (55, "average", "O'rtacha"),
    (0, "needs_improvement", "Yaxshilash kerak"),
)


def health_band_for_score(score: int) -> tuple[str, str]:
    """Map a 0-100 health score onto its band (band, label)."""
    for threshold, band, label in HEALTH_BANDS:
        if score >= threshold:
            return band, label
    return HEALTH_BANDS[-1][1], HEALTH_BANDS[-1][2]


def _factor_status(value: int) -> str:
    """Label a 0-100 subscore as excellent/good/average/poor."""
    if value >= 80:
        return "excellent"
    if value >= 60:
        return "good"
    if value >= 40:
        return "average"
    return "poor"


def compute_card_health(metrics: dict) -> dict:
    """Compute the 0-100 AI card-health score from pure numeric metrics.

    ``metrics`` keys (all optional, missing ones degrade to a neutral score):
    - months, months_with_income, months_with_activity, negative_months (int)
    - income, expense (Decimal) — totals of the whole linked history
    - savings_rate (Decimal | None)
    - current_month_spending, current_month_limit (Decimal | None)
    """
    months = max(0, int(metrics.get("months") or 0))
    months_with_income = max(0, int(metrics.get("months_with_income") or 0))
    months_with_activity = max(0, int(metrics.get("months_with_activity") or 0))
    negative_months = max(0, int(metrics.get("negative_months") or 0))
    income = metrics.get("income") or ZERO
    expense = metrics.get("expense") or ZERO
    savings_rate = metrics.get("savings_rate")
    monthly_spending = metrics.get("current_month_spending") or ZERO
    monthly_limit = metrics.get("current_month_limit")

    def _share(part: int, whole: int) -> int:
        if whole <= 0:
            return 0
        return int((Decimal(part) / Decimal(whole) * HUNDRED).quantize(_INT))

    # --- Factor subscores (0-100) ---
    subscores: dict[str, int] = {}

    # 1. Income stability: share of months with an income transaction.
    subscores["income_stability"] = _share(months_with_income, months)

    # 2. Spending behaviour: expense vs income ratio over the whole history.
    if income <= 0:
        subscores["spending_behavior"] = 30
    else:
        ratio = expense / income
        if ratio <= Decimal("0.5"):
            subscores["spending_behavior"] = 100
        elif ratio <= Decimal("0.8"):
            subscores["spending_behavior"] = 80
        elif ratio <= Decimal("1.0"):
            subscores["spending_behavior"] = 55
        else:
            subscores["spending_behavior"] = 30

    # 3. Budget discipline: utilisation of the monthly limit.
    if monthly_limit is None or monthly_limit <= 0:
        subscores["budget_discipline"] = 60  # neutral: no limit configured
    else:
        utilisation = monthly_spending / monthly_limit
        if utilisation <= Decimal("0.5"):
            subscores["budget_discipline"] = 100
        elif utilisation <= Decimal("0.8"):
            subscores["budget_discipline"] = 80
        elif utilisation <= Decimal("1.0"):
            subscores["budget_discipline"] = 55
        else:
            subscores["budget_discipline"] = 25

    # 4. Debt ratio: inverse of the share of overspent months.
    subscores["debt_ratio"] = _share(months - negative_months, months)

    # 5. Savings rate mapped to a subscore.
    if savings_rate is None:
        subscores["savings_rate"] = 40
    elif savings_rate >= Decimal("0.20"):
        subscores["savings_rate"] = 100
    elif savings_rate >= Decimal("0.10"):
        subscores["savings_rate"] = 85
    elif savings_rate >= 0:
        subscores["savings_rate"] = 60
    else:
        subscores["savings_rate"] = 30

    # 6. Payment consistency: share of months with any card activity.
    subscores["payment_consistency"] = _share(months_with_activity, months)

    # --- Weighted total ---
    total = sum(
        (Decimal(subscores[key]) * weight for key, weight in HEALTH_WEIGHTS.items()),
        ZERO,
    )
    score = int(total.quantize(_INT, rounding=ROUND_HALF_UP))
    score = max(0, min(100, score))
    band, label = health_band_for_score(score)

    factors = [
        {
            "key": key,
            "label": HEALTH_FACTOR_META[key]["label"],
            "value": subscores[key],
            "status": _factor_status(subscores[key]),
            "description": HEALTH_FACTOR_META[key]["description"],
        }
        for key in HEALTH_WEIGHTS
    ]
    return {"score": score, "band": band, "label": label, "factors": factors}


# ---------------------------------------------------------------------------
# Pure AI engine: insights
# ---------------------------------------------------------------------------


def _pct_change(current: Decimal, previous: Decimal) -> Decimal | None:
    """Percentage change of ``current`` vs ``previous`` (None without baseline)."""
    if previous <= 0:
        return None
    return ((current - previous) / previous * HUNDRED).quantize(_ONE)


def _fmt_amount(value: Decimal) -> str:
    """Compact Uzbek-style amount, e.g. ``1 250 000``."""
    return f"{int(value):,}".replace(",", " ")


def _build_spikes(current_cats: list[dict], previous_cats: list[dict]) -> list[tuple]:
    """Return expense categories with a >=15% or brand-new month-over-month spike.

    Each tuple is ``(name, current_amount, previous_amount, change_pct|None)``
    where ``change_pct`` is None for brand-new categories.
    """
    prev_map = {c["name"]: c["amount"] for c in previous_cats}
    spikes: list[tuple[str, Decimal, Decimal, Decimal | None]] = []
    for cat in current_cats:
        name = cat["name"]
        cur = cat["amount"] or ZERO
        prev = prev_map.get(name, ZERO)
        if prev > 0:
            change = _pct_change(cur, prev)
            if change is not None and change >= Decimal("15"):
                spikes.append((name, cur, prev, change))
        elif cur > 0 and previous_cats:
            # Brand-new category with a real previous-month baseline.
            spikes.append((name, cur, prev, None))
    spikes.sort(key=lambda s: (s[3] or HUNDRED), reverse=True)
    return spikes


def build_card_insights(data: dict) -> list[dict]:
    """Generate deterministic AI insights from aggregated card statistics.

    ``data`` keys:
    - balance, monthly_spending, monthly_income (Decimal)
    - monthly_limit, daily_limit (Decimal | None)
    - today_spending (Decimal)
    - current_month_categories / previous_month_categories:
        list of ``{"name", "amount"}``
    - largest_transaction: ``{"amount", "merchant_name"} | None``
    - savings_rate_current, savings_rate_previous (Decimal | None)
    - recurring_merchants: list of ``{"merchant_name", "count"}``
    - salary_received (bool)
    """
    insights: list[dict] = []
    seen: set[str] = set()

    def add(insight: dict) -> None:
        if insight["key"] not in seen:
            seen.add(insight["key"])
            insights.append(insight)

    monthly_income = data.get("monthly_income") or ZERO
    monthly_spending = data.get("monthly_spending") or ZERO
    balance = data.get("balance") or ZERO
    today_spending = data.get("today_spending") or ZERO
    monthly_limit = data.get("monthly_limit")
    daily_limit = data.get("daily_limit")
    savings_cur = data.get("savings_rate_current")
    savings_prev = data.get("savings_rate_previous")

    # --- 1. Category spike ("spent 24% more on restaurants this month") ---
    spikes = _build_spikes(
        data.get("current_month_categories") or [],
        data.get("previous_month_categories") or [],
    )
    if spikes:
        name, cur, prev, change = spikes[0]
        if change is not None:
            add(
                {
                    "key": "category_spike",
                    "kind": "warning",
                    "icon": "📊",
                    "title": f"{name} xarajatlari oshdi",
                    "description": (
                        f"Siz bu oy {name} uchun o'tgan oyga nisbatan "
                        f"{_fmt_amount(cur - prev)} so'm ({change:.0f}%) ko'proq "
                        f"sarfladingiz."
                    ),
                    "metric": change,
                    "unit": "%",
                }
            )
        else:
            add(
                {
                    "key": "category_spike",
                    "kind": "warning",
                    "icon": "📊",
                    "title": f"{name} — yangi xarajat turi",
                    "description": (
                        f"{name} yo'nalishida {_fmt_amount(cur)} so'm sarflandi. "
                        "Bu o'tgan oyda kuzatilmagan edi."
                    ),
                    "metric": cur,
                    "unit": "so'm",
                }
            )

    # --- 2. Transport increase (specific rule) ---
    transport = next((s for s in spikes if "transport" in s[0].lower()), None)
    if transport is not None:
        name, cur, prev, change = transport
        add(
            {
                "key": "transport_increase",
                "kind": "warning",
                "icon": "🚌",
                "title": "Transport xarajatlari oshdi",
                "description": (
                    f"Transportga {_fmt_amount(cur)} so'm sarflandi"
                    + (f" — o'tgan oydan {change:.0f}% ko'p." if change else ".")
                ),
                "metric": change if change is not None else cur,
                "unit": "%" if change is not None else "so'm",
            }
        )

    # --- 3. Savings increased month-over-month ---
    if savings_cur is not None and savings_prev is not None and savings_cur > savings_prev:
        add(
            {
                "key": "savings_increase",
                "kind": "positive",
                "icon": "🐖",
                "title": "Tejamkorlik oshdi",
                "description": (
                    f"Siz o'tgan oyga nisbatan ko'proq jamg'aryapsiz "
                    f"({savings_cur * HUNDRED:.0f}% vs {savings_prev * HUNDRED:.0f}%). "
                    "Shu tartibda davom eting!"
                ),
                "metric": (savings_cur - savings_prev) * HUNDRED,
                "unit": "%",
            }
        )

    # --- 4. Credit-score improvement tip ---
    if monthly_income > 0 and (savings_cur or ZERO) < Decimal("0.20"):
        add(
            {
                "key": "score_improvement_tip",
                "kind": "info",
                "icon": "📈",
                "title": "Kredit Ballni yaxshilash imkoniyati",
                "description": (
                    "Keraksiz xarajatlarni qisqartirib, tejamkorlikni 20% ga "
                    "yetkazsangiz, Kredit Ballingiz ijobiy o'zgarishi mumkin."
                ),
                "metric": None,
                "unit": None,
            }
        )

    # --- 5. Budget: monthly limit exceeded or nearly reached ---
    if monthly_limit is not None and monthly_limit > 0:
        utilisation = monthly_spending / monthly_limit
        if monthly_spending > monthly_limit:
            add(
                {
                    "key": "budget_exceeded",
                    "kind": "negative",
                    "icon": "🚨",
                    "title": "Oylik limit oshirildi",
                    "description": (
                        f"Bu oydagi xarajat oylik limitdan "
                        f"{_fmt_amount(monthly_spending - monthly_limit)} so'mga "
                        f"oshdi ({utilisation * HUNDRED:.0f}% ishlatildi)."
                    ),
                    "metric": monthly_spending - monthly_limit,
                    "unit": "so'm",
                }
            )
        elif utilisation >= Decimal("0.8"):
            add(
                {
                    "key": "budget_approaching",
                    "kind": "warning",
                    "icon": "⚠️",
                    "title": "Oylik limitga yaqinlashmoqda",
                    "description": (
                        f"Oylik limitning {utilisation * HUNDRED:.0f}% ishlatildi — "
                        "qolgan xarajatlarga e'tiborli bo'ling."
                    ),
                    "metric": monthly_limit - monthly_spending,
                    "unit": "so'm",
                }
            )

    # --- 6. Daily limit nearly exhausted ---
    if daily_limit is not None and daily_limit > 0 and today_spending > 0:
        if today_spending >= daily_limit * Decimal("0.8"):
            add(
                {
                    "key": "daily_limit_near",
                    "kind": "warning",
                    "icon": "⏰",
                    "title": "Kunlik limit deyarli tugadi",
                    "description": (
                        f"Bugun {_fmt_amount(today_spending)} so'm sarflandi — "
                        f"kunlik limitning "
                        f"{today_spending / daily_limit * HUNDRED:.0f}% ishlatildi."
                    ),
                    "metric": daily_limit - today_spending,
                    "unit": "so'm",
                }
            )

    # --- 7. Large transaction detected ---
    largest = data.get("largest_transaction")
    if largest and monthly_spending > 0:
        largest_amount = largest.get("amount") or ZERO
        if largest_amount >= monthly_spending * Decimal("0.3"):
            merchant = largest.get("merchant_name") or "Noma'lum"
            share = largest_amount / monthly_spending * HUNDRED
            add(
                {
                    "key": "large_transaction",
                    "kind": "warning",
                    "icon": "💸",
                    "title": "Katta tranzaksiya aniqlandi",
                    "description": (
                        f"{merchant} — {_fmt_amount(largest_amount)} so'm. "
                        f"Bu oylik xarajatlarning {share:.0f}% ini tashkil qiladi."
                    ),
                    "metric": largest_amount,
                    "unit": "so'm",
                }
            )

    # --- 8. Salary received this month ---
    if data.get("salary_received"):
        add(
            {
                "key": "salary_received",
                "kind": "positive",
                "icon": "💼",
                "title": "Maosh olindi",
                "description": (
                    "Ushbu oyda karta hisobiga daromad tushdi. Rejali sarflang!"
                ),
                "metric": None,
                "unit": None,
            }
        )

    # --- 9. Likely subscription / recurring payment ---
    recurring = data.get("recurring_merchants") or []
    if recurring:
        sub = recurring[0]
        add(
            {
                "key": "subscription",
                "kind": "info",
                "icon": "🔁",
                "title": "Obuna to'lovi aniqlandi",
                "description": (
                    f"{sub['merchant_name']} so'nggi oylarda {sub['count']} marta "
                    "to'langan. Bu muntazam obuna bo'lishi mumkin."
                ),
                "metric": None,
                "unit": None,
            }
        )

    # --- 10. Spending concentration on one category ---
    current_cats = data.get("current_month_categories") or []
    if current_cats and monthly_spending > 0:
        top_cat = max(current_cats, key=lambda c: c["amount"] or ZERO)
        share = (top_cat["amount"] or ZERO) / monthly_spending * HUNDRED
        if share >= Decimal("40"):
            add(
                {
                    "key": "category_concentration",
                    "kind": "info",
                    "icon": "🎯",
                    "title": "Xarajatlar to'planishi",
                    "description": (
                        f"Xarajatlaringizning {share:.0f}% {top_cat['name']} ga "
                        "to'plangan. Diversifikatsiya qilishni o'ylab ko'ring."
                    ),
                    "metric": share,
                    "unit": "%",
                }
            )

    # --- 11. Positive simulated balance ---
    if balance > 0:
        add(
            {
                "key": "positive_balance",
                "kind": "positive",
                "icon": "✅",
                "title": "Ijobiy qoldiq",
                "description": (
                    "Karta balansida ijobiy qoldiq mavjud "
                    f"({_fmt_amount(balance)} so'm, tranzaksiyalar asosida hisoblangan)."
                ),
                "metric": balance,
                "unit": "so'm",
            }
        )

    return insights


# ---------------------------------------------------------------------------
# Database-backed helpers
# ---------------------------------------------------------------------------


class CardValidationError(ValueError):
    """Raised for invalid card payloads (mapped to a 400 response)."""


def _validate_enums(
    *,
    card_type: str | None = None,
    network: str | None = None,
    color: str | None = None,
    status: str | None = None,
) -> None:
    """Raise CardValidationError for unsupported enum values."""
    if card_type is not None and card_type not in VALID_CARD_TYPES:
        raise CardValidationError(
            "card_type must be one of: " + ", ".join(VALID_CARD_TYPES)
        )
    if network is not None and network not in VALID_NETWORKS:
        raise CardValidationError(
            "network must be one of: " + ", ".join(VALID_NETWORKS)
        )
    if color is not None and color not in VALID_COLORS:
        raise CardValidationError("color must be one of: " + ", ".join(VALID_COLORS))
    if status is not None and status not in VALID_STATUSES:
        raise CardValidationError(
            "status must be one of: " + ", ".join(VALID_STATUSES)
        )


def list_cards(db: Session, user_id: int) -> list[PaymentCard]:
    """Return the user's cards (defaults first, then newest first)."""
    return CardRepository(db).list_for_user(user_id)


def get_card(db: Session, user_id: int, card_id: int) -> PaymentCard | None:
    """Return one card only when it belongs to the user."""
    return CardRepository(db).get_for_user(user_id, card_id)


def _to_read(card: PaymentCard, linked_count: int) -> dict:
    """Serialize a card, filling the computed linked-transaction count."""
    data = CardRead.model_validate(card).model_dump()
    data["linked_transaction_count"] = linked_count
    return data


def _cards_to_read(db: Session, user_id: int, cards: list[PaymentCard]) -> list[dict]:
    """Serialize cards with their linked-transaction counts."""
    repo = CardRepository(db)
    return [
        _to_read(card, repo.count_linked_transactions(card.id)) for card in cards
    ]


def create_card(
    db: Session,
    user_id: int,
    payload: CardCreate,
) -> PaymentCard:
    """Link a new card for the user (first card becomes default automatically)."""
    _validate_enums(
        card_type=payload.card_type,
        network=payload.network,
        color=payload.color,
    )

    repo = CardRepository(db)
    has_cards = repo.count_for_user(user_id) > 0
    name = (payload.name or "").strip() or "My Card"
    values = payload.model_dump(exclude={"name", "is_default", "adopt_unlinked"})
    values["name"] = name

    # First card or an explicit default: enforce the single-default invariant.
    is_default = payload.is_default or not has_cards
    if is_default:
        repo.clear_defaults(user_id)
    values["is_default"] = is_default

    card = PaymentCard(user_id=user_id, **values)
    card = repo.create(card)

    if payload.adopt_unlinked:
        adopt_unlinked_transactions(db, user_id, card.id)

    create_notification(
        db,
        user_id=user_id,
        type="card",
        title=f"Karta qo'shildi: {name}",
        body=(
            f"{card.bank_name or 'Bank'} · *{card.last4} karta muvaffaqiyatli "
            "qo'shildi. AI tahlil va xavfsizlik boshqaruvi endi mavjud."
        ),
    )
    return card


def update_card(
    db: Session,
    user_id: int,
    card_id: int,
    payload: CardUpdate,
) -> PaymentCard | None:
    """Partially update a card; returns None when it does not belong to the user."""
    repo = CardRepository(db)
    card = repo.get_for_user(user_id, card_id)
    if card is None:
        return None

    values = payload.model_dump(exclude_unset=True)
    _validate_enums(
        card_type=values.get("card_type"),
        network=values.get("network"),
        color=values.get("color"),
        status=values.get("status"),
    )
    if "name" in values and values["name"] is not None:
        values["name"] = values["name"].strip() or "My Card"
    if values.get("is_default") is True:
        repo.clear_defaults(user_id)
    return repo.update(card, **values)


def delete_card(db: Session, user_id: int, card_id: int) -> bool:
    """Delete one card; transactions are unlinked (SET NULL), never removed.

    Returns False when the card does not belong to the user.
    """
    repo = CardRepository(db)
    card = repo.get_for_user(user_id, card_id)
    if card is None:
        return False
    was_default = card.is_default
    repo.delete(card)
    # Promote the newest remaining card so the user always keeps a default.
    if was_default:
        remaining = repo.list_for_user(user_id)
        if remaining:
            repo.update(remaining[0], is_default=True)
    return True


def set_default(db: Session, user_id: int, card_id: int) -> PaymentCard | None:
    """Make one card the user's default (clearing any previous default)."""
    repo = CardRepository(db)
    card = repo.get_for_user(user_id, card_id)
    if card is None:
        return None
    repo.clear_defaults(user_id)
    return repo.update(card, is_default=True)


def set_status(
    db: Session,
    user_id: int,
    card_id: int,
    status: str,
) -> PaymentCard | None:
    """Transition a card to a new status (freeze/unfreeze/lock/unlock/close).

    This only updates TMLScore state — a real bank-API integration will
    enforce the state on the card issuer later.
    """
    _validate_enums(status=status)
    card = CardRepository(db).get_for_user(user_id, card_id)
    if card is None:
        return None
    return CardRepository(db).update(card, status=status)


def adopt_unlinked_transactions(db: Session, user_id: int, card_id: int) -> int:
    """Link every currently-unlinked transaction of the user to the card.

    Returns the number of transactions that were linked.
    """
    card = CardRepository(db).get_for_user(user_id, card_id)
    if card is None:
        return -1
    result = db.execute(
        update(Transaction)
        .where(
            Transaction.user_id == user_id,
            Transaction.card_id.is_(None),
        )
        .values(card_id=card_id)
    )
    db.commit()
    return result.rowcount or 0


def list_card_transactions(
    db: Session,
    user_id: int,
    card_id: int,
    *,
    skip: int = 0,
    limit: int = 50,
    transaction_type: str | None = None,
    category_id: int | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    search: str | None = None,
) -> tuple[list[Transaction], int] | None:
    """Return ``(items, total)`` for the card's linked transactions.

    Returns None when the card does not belong to the user.
    """
    if CardRepository(db).get_for_user(user_id, card_id) is None:
        return None
    repo = TransactionRepository(db)
    filters = {
        "transaction_type": transaction_type,
        "category_id": category_id,
        "date_from": date_from,
        "date_to": date_to,
        "search": search,
    }
    items = repo.list_for_user(
        user_id,
        skip=skip,
        limit=limit,
        card_id=card_id,
        sort_by="transaction_date",
        order="desc",
        **filters,
    )
    total = repo.count_for_user(user_id, card_id=card_id, **filters)
    return items, total


def _savings_rate(income: Decimal, expense: Decimal) -> Decimal | None:
    """(income - expense) / income as a rate, None without income."""
    if income <= 0:
        return None
    return (income - expense) / income


def get_card_analytics(
    db: Session,
    user_id: int,
    card_id: int,
) -> dict | None:
    """Compute the full AI analytics payload for one card.

    Returns None when the card does not belong to the user. The balance is
    simulated from linked transactions (income - expense) until a bank API
    integration provides the real ledger balance.
    """
    card = CardRepository(db).get_for_user(user_id, card_id)
    if card is None:
        return None

    repo = TransactionRepository(db)
    now = datetime.now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = today_start.replace(day=1)
    prev_month_start = _months_ago(now, 1)
    prev_month_end = month_start - timedelta(microseconds=1)
    week_start = today_start - timedelta(days=6)

    lifetime = repo.summary_for_user(user_id, card_id=card_id)
    monthly = repo.summary_for_user(
        user_id, card_id=card_id, date_from=month_start
    )
    previous = repo.summary_for_user(
        user_id,
        card_id=card_id,
        date_from=prev_month_start,
        date_to=prev_month_end,
    )
    today = repo.summary_for_user(user_id, card_id=card_id, date_from=today_start)
    week = repo.summary_for_user(user_id, card_id=card_id, date_from=week_start)

    cat_cur = repo.category_totals_for_user(
        user_id, transaction_type="expense", card_id=card_id, date_from=month_start
    )
    cat_prev = repo.category_totals_for_user(
        user_id,
        transaction_type="expense",
        card_id=card_id,
        date_from=prev_month_start,
        date_to=prev_month_end,
    )

    trend_rows = repo.monthly_totals_for_user(
        user_id, card_id=card_id, date_from=_months_ago(now, 11)
    )
    trend = _build_monthly_trend(trend_rows, start=_months_ago(now, 11), end=now)

    recent = repo.list_for_user(user_id, card_id=card_id, limit=8)
    largest_rows = repo.list_for_user(
        user_id,
        card_id=card_id,
        transaction_type="expense",
        sort_by="amount",
        order="desc",
        limit=1,
    )
    largest = largest_rows[0] if largest_rows else None

    recurring = repo.recurring_merchants_for_user(
        user_id, card_id=card_id, date_from=_months_ago(now, 2), min_occurrences=2
    )

    # Salary detection on the current month's income transactions.
    salary_received = False
    income_txns = repo.list_for_user(
        user_id,
        card_id=card_id,
        transaction_type="income",
        date_from=month_start,
        limit=100,
    )
    for txn in income_txns:
        haystack = f"{(txn.merchant_name or '').lower()} {(txn.category or '').lower()}"
        if any(k in haystack for k in _SALARY_KEYWORDS):
            salary_received = True
            break

    # --- Spending stats ---
    income = lifetime["income"]
    expense = lifetime["expense"]
    balance = income - expense
    average = (
        (expense / lifetime["count"]).quantize(_ONE)
        if lifetime["count"] > 0
        else ZERO
    )

    spending = {
        "current_balance": balance,
        "balance_simulated": True,
        "today_spending": today["expense"],
        "weekly_spending": week["expense"],
        "monthly_spending": monthly["expense"],
        "monthly_income": monthly["income"],
        "average_transaction": average,
        "largest_transaction": (
            {
                "amount": largest.amount,
                "merchant_name": largest.merchant_name,
                "transaction_date": largest.transaction_date,
            }
            if largest
            else None
        ),
        "transaction_count": lifetime["count"],
    }

    # --- Categories with month-over-month deltas ---
    prev_map = {name: amount for name, _cid, amount, _cnt in cat_prev}
    categories = []
    for name, _cid, amount, count in cat_cur:
        prev_amount = prev_map.get(name, ZERO)
        pct = (
            (amount / monthly["expense"] * HUNDRED).quantize(_ONE)
            if monthly["expense"] > 0
            else ZERO
        )
        categories.append(
            {
                "category_name": name,
                "amount": amount,
                "count": count,
                "percentage": pct,
                "previous_amount": prev_amount,
                "change_percentage": _pct_change(amount, prev_amount),
            }
        )
    categories.sort(key=lambda c: c["amount"], reverse=True)

    # --- Health score metrics ---
    month_buckets: dict[str, dict[str, Decimal]] = {}
    for label, tx_type, amount, _cnt in trend_rows:
        bucket = month_buckets.setdefault(
            label, {"income": ZERO, "expense": ZERO}
        )
        bucket[tx_type] = bucket.get(tx_type, ZERO) + amount
    months = len(month_buckets)
    months_with_income = sum(1 for b in month_buckets.values() if b["income"] > 0)
    months_with_activity = sum(
        1 for b in month_buckets.values() if b["income"] > 0 or b["expense"] > 0
    )
    negative_months = sum(
        1 for b in month_buckets.values() if b["expense"] > b["income"]
    )

    health = compute_card_health(
        {
            "months": months,
            "months_with_income": months_with_income,
            "months_with_activity": months_with_activity,
            "negative_months": negative_months,
            "income": income,
            "expense": expense,
            "savings_rate": _savings_rate(income, expense),
            "current_month_spending": monthly["expense"],
            "current_month_limit": card.monthly_spending_limit,
        }
    )

    # --- Insights ---
    insights = build_card_insights(
        {
            "balance": balance,
            "monthly_spending": monthly["expense"],
            "monthly_income": monthly["income"],
            "monthly_limit": card.monthly_spending_limit,
            "daily_limit": card.daily_spending_limit,
            "today_spending": today["expense"],
            "current_month_categories": [
                {"name": name, "amount": amount} for name, _cid, amount, _cnt in cat_cur
            ],
            "previous_month_categories": [
                {"name": name, "amount": amount}
                for name, _cid, amount, _cnt in cat_prev
            ],
            "largest_transaction": (
                {"amount": largest.amount, "merchant_name": largest.merchant_name}
                if largest
                else None
            ),
            "savings_rate_current": _savings_rate(monthly["income"], monthly["expense"]),
            "savings_rate_previous": _savings_rate(
                previous["income"], previous["expense"]
            ),
            "recurring_merchants": [
                {"merchant_name": name, "count": count} for name, count in recurring
            ],
            "salary_received": salary_received,
        }
    )

    recent_reads = [
        TransactionRead.model_validate(t).model_dump() for t in recent
    ]
    return {
        "card_id": card_id,
        "linked_transaction_count": lifetime["count"],
        "spending": spending,
        "categories": categories,
        "health": health,
        "insights": insights,
        "monthly_trend": trend,
        "recent_transactions": recent_reads,
    }


def _build_monthly_trend(
    rows: list[tuple[str, str, Decimal, int]],
    *,
    start: datetime,
    end: datetime,
) -> dict:
    """Build a zero-filled monthly series (same contract as dashboard)."""
    buckets = {month: {"income": ZERO, "expense": ZERO} for month in _iter_months(start, end)}
    for label, tx_type, amount, _cnt in rows:
        if label in buckets:
            buckets[label][tx_type] = buckets[label].get(tx_type, ZERO) + amount
    return {
        "months": list(buckets.keys()),
        "income": [buckets[m]["income"] for m in buckets],
        "expense": [buckets[m]["expense"] for m in buckets],
    }


def send_smart_notifications(db: Session, user_id: int, card_id: int) -> int:
    """Persist AI insights as smart notifications (deduplicated).

    Each insight title is delivered at most once per 7-day window, so
    re-running the endpoint does not spam the notification centre.
    """
    analytics = get_card_analytics(db, user_id, card_id)
    if analytics is None:
        return -1

    repo = NotificationRepository(db)
    since = datetime.now() - timedelta(days=7)
    sent = 0
    for insight in analytics["insights"]:
        if insight["kind"] not in ("positive", "warning", "negative"):
            continue
        if repo.recent_by_title(user_id, insight["title"], since):
            continue
        create_notification(
            db,
            user_id=user_id,
            type="card",
            title=insight["title"],
            body=insight["description"],
        )
        sent += 1
    return sent







"""Zakat calculator service: turns the user's finances into a zakat amount.

Business rules:
- ``total_assets`` = lifetime net balance from transactions + the balance of all
  savings goals (money actually set aside is zakatable wealth).
- ``total_debts``   = outstanding borrowed debt (``total_payable``) — money the
  user still owes, which is deducted before zakat is computed.
- ``net_assets``    = max(0, total_assets - total_debts).
- ``nisab``         = 85 grams of gold at the current price (informational).
- ``zakat``         = 2.5% of ``net_assets``, always calculated so the dashboard
  shows a concrete number even when the 85g-gold nisab is not met.
"""

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.zakat_payment import ZakatPayment
from app.repositories.debt_repository import DebtRepository
from app.repositories.savings_goal_repository import SavingsGoalRepository
from app.services.transaction_service import summarize_transactions

ZERO = Decimal("0")
ZAKAT_RATE = Decimal("0.025")  # 2.5%
NISAB_GOLD_GRAMS = 85


def calculate_zakat(
    db: Session,
    user_id: int,
    gold_price_per_gram: Decimal | None = None,
) -> dict:
    """Compute the user's current zakat obligation.

    ``gold_price_per_gram`` overrides the configured reference price (useful for
    tests or a future live gold-price integration).
    """
    price = gold_price_per_gram
    if price is None:
        price = Decimal(str(settings.GOLD_PRICE_UZS_PER_GRAM))
    nisab_amount = price * NISAB_GOLD_GRAMS

    # Account balance = lifetime net income from transactions.
    balance = summarize_transactions(db, user_id)["net"]

    # Savings-goals balance — money already put aside counts as wealth.
    goal_stats = SavingsGoalRepository(db).stats_for_user(user_id)
    savings = goal_stats["total_saved"]

    # Outstanding debts — only borrowed debts reduce zakatable wealth.
    debt_summary = DebtRepository(db).summary_for_user(user_id)
    debts = debt_summary["total_payable"]

    total_assets = balance + savings
    net_assets = total_assets - debts
    if net_assets < ZERO:
        net_assets = ZERO

    nisab_met = net_assets >= nisab_amount
    # 2.5% is always computed on the net assets; the nisab check is shown on the
    # dashboard for reference only (nisab_met stays informational).
    zakat_amount = (net_assets * ZAKAT_RATE).quantize(Decimal("0.01"))

    return {
        "gold_price_per_gram": price,
        "nisab_grams": NISAB_GOLD_GRAMS,
        "nisab_amount": nisab_amount,
        "total_assets": total_assets,
        "total_debts": debts,
        "net_assets": net_assets,
        "nisab_met": nisab_met,
        "zakat_amount": zakat_amount,
    }


def record_zakat_payment(
    db: Session,
    user_id: int,
    amount: Decimal,
    period_year: int,
    notes: str | None = None,
) -> ZakatPayment:
    """Persist a zakat payment record for the given period year."""
    payment = ZakatPayment(
        user_id=user_id,
        amount=amount,
        period_year=period_year,
        notes=notes,
    )
    db.add(payment)
    db.commit()
    db.refresh(payment)
    return payment


def list_zakat_payments(
    db: Session,
    user_id: int,
    skip: int = 0,
    limit: int = 50,
) -> tuple[list[ZakatPayment], int]:
    """Return (payments, total) newest-first for the user."""
    base = select(ZakatPayment).where(ZakatPayment.user_id == user_id)
    total = db.scalar(
        select(func.count()).select_from(ZakatPayment).where(
            ZakatPayment.user_id == user_id
        )
    )
    items = list(
        db.scalars(
            base.order_by(ZakatPayment.paid_at.desc(), ZakatPayment.id.desc())
            .offset(skip)
            .limit(limit)
        )
    )
    return items, int(total or 0)


def paid_zakat_for_year(db: Session, user_id: int, period_year: int) -> Decimal:
    """Sum of the user's recorded zakat payments for a period year."""
    total = db.scalar(
        select(func.coalesce(func.sum(ZakatPayment.amount), 0)).where(
            ZakatPayment.user_id == user_id,
            ZakatPayment.period_year == period_year,
        )
    )
    return Decimal(str(total or ZERO))


def zakat_annual_summary(
    db: Session,
    user_id: int,
    period_year: int,
    gold_price_per_gram: Decimal | None = None,
) -> dict:
    """Period summary: due, paid, remaining and the poor-share (kambag'al).

    Per mainstream Shariah opinion the entire zakat is distributed among the 8
    eligible asnaf categories (the poor among them), so the kambag'al share for
    the outstanding amount equals the full remaining balance. Informational.
    """
    zakat = calculate_zakat(db, user_id, gold_price_per_gram)
    due = zakat["zakat_amount"]
    paid = paid_zakat_for_year(db, user_id, period_year)
    remaining = max(due - paid, ZERO)
    return {
        "period_year": period_year,
        "zakat_due": due,
        "zakat_paid": paid,
        "zakat_remaining": remaining,
        "poor_share": remaining,
        "nisab_met": zakat["nisab_met"],
    }

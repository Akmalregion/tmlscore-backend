"""Pydantic schemas for the net worth module (/net-worth)."""

from decimal import Decimal

from pydantic import BaseModel


class NetWorth(BaseModel):
    """Snapshot of the user's assets, liabilities and resulting net worth.

    Phase 1 definition (documented in the service): assets = lifetime
    transaction net cash balance + savings-goal balances; liabilities =
    outstanding borrowed debts. Loans are excluded because the ``loans``
    table is dormant conventional data (PATH A) — financing liabilities
    arrive with the halal product phases.
    """

    # Lifetime net cash balance from transactions (income - expense).
    cash_balance: Decimal = Decimal("0")
    # Money already set aside inside savings goals.
    savings_balance: Decimal = Decimal("0")
    # cash_balance + savings_balance.
    total_assets: Decimal = Decimal("0")
    # Outstanding borrowed debts (money the user still owes).
    total_liabilities: Decimal = Decimal("0")
    # total_assets - total_liabilities; reported honestly, may be negative.
    net_worth: Decimal = Decimal("0")

"""Zakat calculator Pydantic schemas for the /zakat endpoints."""

from decimal import Decimal

from pydantic import BaseModel


class ZakatRead(BaseModel):
    """Zakat obligation computed from the user's current finances.

    ``total_assets`` = account balance (lifetime net from transactions) plus the
    balance of all savings goals. ``total_debts`` is the outstanding borrowed
    debt (what the user still owes). ``zakat_amount`` is 2.5% of ``net_assets``,
    always calculated; ``nisab_met`` shows whether the wealth reaches the
    85g-gold nisab (informational).
    """

    gold_price_per_gram: Decimal
    nisab_grams: int
    nisab_amount: Decimal
    total_assets: Decimal
    total_debts: Decimal
    net_assets: Decimal
    nisab_met: bool
    zakat_amount: Decimal

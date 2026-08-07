"""Canonical de-duplication hash for transactions.

Two records count as duplicates when they are created by the same user on the
same date (rounded to the minute), with the same amount and merchant name.
The hash is used both when creating manual transactions and when importing CSV
files, so imports never re-insert a transaction that already exists.

The canonical string is intentionally simple and stable:
``user_id|transaction_date(no seconds)|amount(2dp)|merchant(lower)``.
The Alembic migration that backfills existing rows mirrors this exact logic.
"""

import hashlib
from datetime import datetime
from decimal import Decimal


def compute_dedup_hash(
    user_id: int,
    transaction_date: datetime | None,
    amount: Decimal,
    merchant_name: str | None,
) -> str | None:
    """Return the SHA-256 de-duplication hash for a transaction, or None."""
    if transaction_date is None:
        return None
    truncated = transaction_date.replace(second=0, microsecond=0)
    merchant = (merchant_name or "").strip().lower()
    canonical = "|".join(
        [
            str(user_id),
            truncated.strftime("%Y-%m-%dT%H:%M:%S"),
            f"{amount:.2f}",
            merchant,
        ]
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

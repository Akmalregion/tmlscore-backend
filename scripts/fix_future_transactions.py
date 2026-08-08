"""Repair future-dated transactions left over from the pre-fix demo seed.

The original demo seed (before ``_rand_date`` was capped at today) could write
transactions whose ``transaction_date`` falls on a later day than today. Those
rows sort above everything else and make the "recent transactions" list look
scrambled: the newest real transaction gets buried below dates that have not
happened yet.

This script shifts every transaction dated *after today* backwards by the same
offset so the newest future one lands exactly on "now", preserving their
relative order. It also recomputes ``dedup_hash`` for the changed rows so future
CSV imports still de-duplicate correctly. Transactions that are later *today*
(same calendar day) are left alone — they show today's date and are not part of
the confusion.

Idempotent and safe:

    python scripts/fix_future_transactions.py           # dry-run: report only
    python scripts/fix_future_transactions.py --apply   # persist the repair
"""

import argparse
from datetime import datetime, time, timedelta

from sqlalchemy import select

from app.db.database import SessionLocal
from app.models.transaction import Transaction
from app.services.dedup import compute_dedup_hash


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Shift transactions dated after today back into the past."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="persist the changes (default is a dry-run report)",
    )
    args = parser.parse_args()

    now = datetime.now()
    # First instant of tomorrow: everything >= this is a future calendar day.
    cutoff = datetime.combine(now.date() + timedelta(days=1), time.min)
    db = SessionLocal()
    try:
        rows = list(
            db.scalars(
                select(Transaction)
                .where(Transaction.transaction_date >= cutoff)
                .order_by(Transaction.transaction_date.desc())
            )
        )
        if not rows:
            print(
                f"No future-dated transactions found "
                f"(today={now.date().isoformat()}). Nothing to do."
            )
            return

        latest = rows[0].transaction_date
        shift = latest - now
        print(
            f"Found {len(rows)} transaction(s) dated after today. "
            f"Latest is {latest.isoformat()}, now is {now.isoformat()}, "
            f"shift={shift}."
        )
        print(f"{'USER':>6} {'ID':>5}  {'BEFORE':<21}  {'AFTER':<21}")
        for txn in rows:
            new_date = txn.transaction_date - shift
            print(
                f"{txn.user_id:>6} {txn.id:>5}  "
                f"{str(txn.transaction_date):<21}  {str(new_date):<21}"
            )
            txn.transaction_date = new_date
            txn.dedup_hash = compute_dedup_hash(
                txn.user_id, new_date, txn.amount, txn.merchant_name
            )

        if args.apply:
            db.commit()
            print("Committed.")
        else:
            db.rollback()
            print("Dry-run only — nothing was changed. Re-run with --apply to persist.")
    finally:
        db.close()


if __name__ == "__main__":
    main()

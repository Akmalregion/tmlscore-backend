"""Rewrite leftover plaintext ``users.passport_number`` values to Fernet ciphertext.

Dry-run by default — prints how many rows would be updated. Pass ``--apply``
to commit. Requires ``PII_ENCRYPTION_KEY``. Does not log passport values or
the key. Idempotent: already-prefixed ``enc:v1:`` rows are skipped.

Usage:
    python scripts/encrypt_passports.py            # dry-run
    python scripts/encrypt_passports.py --apply    # rewrite plaintext rows
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.pii import ENC_PREFIX, encrypt_optional, is_encrypted  # noqa: E402
from app.db.database import SessionLocal  # noqa: E402
from app.models.user import User  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Commit encrypted rewrites (default: dry-run report only).",
    )
    args = parser.parse_args()

    if not (settings.PII_ENCRYPTION_KEY or "").strip():
        print("PII_ENCRYPTION_KEY is not configured; refusing to run.", file=sys.stderr)
        return 1

    with SessionLocal() as db:
        rows = db.scalars(select(User).where(User.passport_number.is_not(None))).all()
        candidates = [
            u for u in rows if u.passport_number and not is_encrypted(u.passport_number)
        ]
        already = sum(1 for u in rows if is_encrypted(u.passport_number))
        print(f"Users with passport set:     {len(rows)}")
        print(f"Already encrypted (skipped): {already}")
        print(f"Plaintext candidates:        {len(candidates)}")

        if not args.apply:
            print("\nDry-run: no rows changed. Re-run with --apply to encrypt.")
            return 0

        updated = 0
        for user in candidates:
            # encrypt_optional never logs the value; do not print it here either.
            user.passport_number = encrypt_optional(user.passport_number)
            updated += 1
        db.commit()
        print(f"\nEncrypted {updated} passport row(s). Prefix={ENC_PREFIX!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

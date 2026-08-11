"""Delete test junk users left behind by the integration test suites.

Patterns covered:
  - foundation_...        (Step 1 scripts)
  - auth.xxx@test.io      (Step 2 auth integration tests)
  - user.xxx@test.io      (Step 3 user-module integration tests)
  - diag.xxx@test.io      (ad-hoc diagnostic runs)

The seeded development user (akmal@example.com) is intentionally kept.

Usage:
    python scripts/cleanup_test_users.py          # junk users only
    python scripts/cleanup_test_users.py --demo   # ALSO delete demo accounts

Public-launch note (Phase 7): demo accounts share a public password and include
an admin, so they must never exist in production. Run the ``--demo`` sweep once
against the production DB before launch, or simply never seed there.
"""

import sys
from pathlib import Path

from sqlalchemy import text

# Make the project root importable when the script is run directly.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db.database import engine  # noqa: E402

also_demo = "--demo" in sys.argv

with engine.begin() as conn:
    n = conn.execute(
        text(
            "DELETE FROM users "
            "WHERE email LIKE 'foundation_%' "
            "OR email LIKE 'auth.%@test.io' "
            "OR email LIKE 'user.%@test.io' "
            "OR email LIKE 'diag.%@test.io'"
        )
    ).rowcount
print("deleted junk users:", n)

if also_demo:
    with engine.begin() as conn:
        n_demo = conn.execute(
            text("DELETE FROM users WHERE email LIKE '%@demo.uz'")
        ).rowcount
    print("deleted demo accounts:", n_demo)

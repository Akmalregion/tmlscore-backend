"""Delete test junk users left behind by the integration test suites.

Patterns covered:
  - foundation_...        (Step 1 scripts)
  - auth.xxx@test.io      (Step 2 auth integration tests)
  - user.xxx@test.io      (Step 3 user-module integration tests)
  - diag.xxx@test.io      (ad-hoc diagnostic runs)

The seeded development user (akmal@example.com) is intentionally kept.
"""

import sys
from pathlib import Path

from sqlalchemy import text

# Make the project root importable when the script is run directly.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db.database import engine  # noqa: E402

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

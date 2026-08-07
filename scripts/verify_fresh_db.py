"""Temporary script: verify the full migration chain on a fresh database."""
import os
import subprocess
import sys
from urllib.parse import urlparse

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

from app.core.config import settings

TEST_DB = "tmlscore_foundation_test"

# 1) Derive the admin connection URL (same server, 'postgres' maintenance DB).
url = make_url(settings.DATABASE_URL)
admin_url = url.set(database="postgres")
admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")

# 2) Drop the old test DB if present, then create a fresh one.
with admin_engine.connect() as conn:
    conn.execute(text(f'DROP DATABASE IF EXISTS {TEST_DB}'))
    conn.execute(text(f'CREATE DATABASE {TEST_DB}'))
admin_engine.dispose()

# 3) Run the full migration chain against the fresh DB.
test_url = url.set(database=TEST_DB)
env = dict(os.environ)
env["DATABASE_URL"] = test_url.render_as_string(hide_password=False)
result = subprocess.run(
    [sys.executable, "-m", "alembic", "upgrade", "head"],
    env=env,
    capture_output=True,
    text=True,
)
print("ALEMBIC RETURNCODE:", result.returncode)
if result.returncode != 0:
    print(result.stdout)
    print(result.stderr)
    raise SystemExit(1)

# 4) Verify all expected tables and a few key columns exist.
expected = {
    "users", "transactions", "categories", "credit_scores", "loans",
    "recommendations", "uploaded_files", "audit_logs", "sessions",
    "refresh_tokens", "ai_predictions",
}
engine = create_engine(test_url)
insp = inspect(engine)
tables = set(insp.get_table_names())
missing = expected - tables
if missing:
    raise SystemExit(f"MISSING TABLES: {missing}")

check_cols = {
    "users": {"role", "is_active", "is_email_verified", "avatar_url", "created_at", "updated_at"},
    "transactions": {"category_id", "currency", "source", "description", "updated_at"},
    "credit_scores": {"explanation", "model_version", "score_date"},
}
for table, cols in check_cols.items():
    actual = {c["name"] for c in insp.get_columns(table)}
    diff = cols - actual
    if diff:
        raise SystemExit(f"MISSING COLUMNS in {table}: {diff}")

# 5) Report FK constraints on transactions.
fks = {f["referred_table"] for f in insp.get_foreign_keys("transactions")}
print("transactions FKs ->", sorted(fks))

print("FRESH_DB_OK tables:", len(tables))

# 6) Cleanup: drop the test database.
engine.dispose()
admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
with admin_engine.connect() as conn:
    conn.execute(text(f'DROP DATABASE IF EXISTS {TEST_DB}'))
admin_engine.dispose()
print("CLEANUP_OK")

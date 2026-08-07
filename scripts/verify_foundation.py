"""Temporary verification script for the foundation migration."""
from sqlalchemy import inspect, text

from app.db.database import engine

insp = inspect(engine)
print("TABLES:", sorted(insp.get_table_names()))
print("users cols:", sorted(c["name"] for c in insp.get_columns("users")))
print("transactions cols:", sorted(c["name"] for c in insp.get_columns("transactions")))
print("credit_scores cols:", sorted(c["name"] for c in insp.get_columns("credit_scores")))
print("categories cols:", sorted(c["name"] for c in insp.get_columns("categories")))
print("sessions cols:", sorted(c["name"] for c in insp.get_columns("sessions")))
print("refresh_tokens cols:", sorted(c["name"] for c in insp.get_columns("refresh_tokens")))
print("recommendations cols:", sorted(c["name"] for c in insp.get_columns("recommendations")))
print("audit_logs cols:", sorted(c["name"] for c in insp.get_columns("audit_logs")))
print("uploaded_files cols:", sorted(c["name"] for c in insp.get_columns("uploaded_files")))

with engine.connect() as conn:
    print("users count:", conn.execute(text("SELECT COUNT(*) FROM users")).scalar())
    rows = conn.execute(
        text("SELECT email, role, is_active, is_email_verified FROM users WHERE email='akmal@example.com'")
    ).fetchall()
    print("akmal row:", rows)
    print("transactions count:", conn.execute(text("SELECT COUNT(*) FROM transactions")).scalar())
    print("categories count:", conn.execute(text("SELECT COUNT(*) FROM categories")).scalar())
    print("transactions currency:", conn.execute(text("SELECT currency, source FROM transactions LIMIT 3")).fetchall())

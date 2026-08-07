"""Temporary dev helper: promote a user to the admin role (usage: `python scripts/promote_admin.py <email-or-id>`)."""

import sys

from sqlalchemy import create_engine, text

from app.core.config import settings


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: python scripts/promote_admin.py <email-or-id>")
    key = sys.argv[1]
    engine = create_engine(settings.DATABASE_URL)
    with engine.connect() as conn:
        result = conn.execute(
            text("UPDATE users SET role='admin' WHERE email=:k OR CAST(id AS text)=:k RETURNING id, email, role"),
            {"k": key},
        )
        conn.commit()
        row = result.fetchone()
    engine.dispose()
    if row is None:
        raise SystemExit(f"no user matched {key!r}")
    print(f"promoted: id={row[0]} email={row[1]} role={row[2]}")


if __name__ == "__main__":
    main()

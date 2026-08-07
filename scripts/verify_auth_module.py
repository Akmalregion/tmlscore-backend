"""Step 2 (Auth module) verification script.

Confirms the auth schema objects actually hold data after a full auth flow:
refresh tokens are hashed, sessions are recorded and the audit trail is populated.
"""

from sqlalchemy import text

from app.db.database import SessionLocal

with SessionLocal() as db:
    print("=== Auth module verification ===")
    print(
        "refresh_tokens rows:",
        db.execute(text("SELECT COUNT(*) FROM refresh_tokens")).scalar(),
    )
    print(
        "sessions rows:",
        db.execute(text("SELECT COUNT(*) FROM sessions")).scalar(),
    )
    print(
        "revoked refresh tokens:",
        db.execute(text("SELECT COUNT(*) FROM refresh_tokens WHERE revoked_at IS NOT NULL")).scalar(),
    )
    print(
        "audit_logs:",
        db.execute(
            text(
                "SELECT action, COUNT(*) FROM audit_logs "
                "GROUP BY action ORDER BY action"
            )
        ).fetchall(),
    )
    print(
        "verified emails:",
        db.execute(text("SELECT COUNT(*) FROM users WHERE is_email_verified")).scalar(),
    )
    sample = db.execute(
        text("SELECT token_hash, revoked_at IS NOT NULL FROM refresh_tokens ORDER BY id DESC LIMIT 1")
    ).first()
    print(
        "latest refresh token is hashed (64 hex chars):",
        sample[0] is not None and len(sample[0]) == 64,
    )
    print("=== done ===")

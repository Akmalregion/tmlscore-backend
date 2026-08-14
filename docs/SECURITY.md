# TMLScore — Security

> Phase 1 hardening baseline (light). This document describes the security
> posture of the platform and the production checklist. It is a living
> document: keep it in sync with code changes.

## 1. Secrets

- All configuration lives in environment variables / `.env` (`app/core/config.py`).
  The real `.env` is **never committed**; `.env.example` is the committed template.
- **`SECRET_KEY`**: used to sign JWT access tokens (HS256). The process **refuses
  to start** when `APP_ENV=production` and `SECRET_KEY` is a known placeholder or
  shorter than 32 characters. Generate a real one with:

  ```bash
  python -c "import secrets; print(secrets.token_urlsafe(64))"
  ```

- Refresh tokens are stored as **SHA-256 hashes only** — a DB leak cannot replay them.
- Telegram bot token and webhook secret are optional and read from the environment.

## 2. PII handling (policy)

- `users.passport_number` is **PII**. New values are encrypted at rest with
  Fernet (`PII_ENCRYPTION_KEY`, prefix `enc:v1:`) via `app/core/pii.py` when a
  key is configured. Legacy plaintext rows remain readable and are re-encrypted
  on the next write (or via `scripts/encrypt_passports.py --apply`).
  - Production **requires** `PII_ENCRYPTION_KEY` (validated like `SECRET_KEY`).
  - The column is unique-indexed and is only surfaced (decrypted) via the
    authenticated owner (`/users/me`) and admin user management endpoints.
  - It must never be logged, exported, or included in analytics/report payloads.
  - **Uniqueness limitation:** Fernet is non-deterministic, so the unique index
    uniqueness is per ciphertext, not per identity. Duplicate-passport checks
    still match leftover plaintext; encrypted duplicates may not collide.
    Deterministic encryption / HMAC-indexed lookup is a follow-up. Login is
    email-based. With `COLLECT_PASSPORT=false` (production default) new
    passports are not stored at all.
- Cards: only `last4` + optional masked number are stored — **full PANs never touch
  the system**.
- Audit logs capture IP and User-Agent for auth events; treat them as PII too.

## 3. Transport & headers

Every HTTP response carries:

| Header | Value | Purpose |
|---|---|---|
| `X-Content-Type-Options` | `nosniff` | no MIME sniffing of static assets |
| `X-Frame-Options` | `DENY` | clickjacking protection |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | keep paths off cross-origin referrers |
| `Strict-Transport-Security` | `max-age=31536000; includeSubDomains` | **HTTPS only** (or `APP_ENV=production` behind a TLS proxy) |

TLS itself is terminated by the reverse proxy (production) — the app should not
bind TLS directly unless required.

## 4. Auth & authorization

- Argon2 (`pwdlib`) password hashing; JWT HS256 access tokens with refresh rotation.
- RBAC: `admin` vs `user`; `/users` management is admin-only.
- **Ownership scoping everywhere**: every module (transactions, cards, budgets,
  debts, savings, imports, net worth, loans eligibility) reads/writes only rows of
  the authenticated user.
- Rate limiting (Redis fixed window) on login/register/forgot-password:
  **fail-open** outside production when Redis/store errors; **fail-closed**
  (HTTP 503 "Service temporarily unavailable") when `APP_ENV=production`.
- Auth service tokens (`verification_token` on register, `reset_token` on
  forgot-password) are returned in JSON **only outside production** so
  demo/tests/e2e keep working. Production omits them — email delivery is still
  future work.

## 5. Production checklist

1. `APP_ENV=production` and a **real** `SECRET_KEY` (32+ chars) — the app refuses to
   start otherwise.
2. A real **`PII_ENCRYPTION_KEY`** (Fernet urlsafe-base64) — required in production
   even when `COLLECT_PASSPORT=false` (legacy rows may still need decrypt).
3. `DEBUG=false`, `DB_ECHO=false`.
4. HTTPS only (reverse proxy) with HSTS; renew the TLS certificate.
5. PostgreSQL and Redis reachable only from the app network; use the Docker compose
   stack (migrations auto-run on startup).
6. `CORS_ORIGINS` set to the real frontend origin(s); never `*`.
7. Uploads are size- and extension-restricted (`MAX_UPLOAD_SIZE_MB`, CSV only for
   imports); files are served from a dedicated `/uploads` mount.
8. Run the full test suite before deploy (currently 480+ passing).
9. Review `docs/SECURITY.md` and the audit findings in `PROJECT_STATUS.md`
   (Technical Debt section) before each release.

## 6. Closed beta (Phase 6)

This section documents the posture for the **limited closed beta** phase —
friends/invited users, not a public launch.

- **Passport numbers are encrypted at rest** when `PII_ENCRYPTION_KEY` is set
  (required in production). Prefer `COLLECT_PASSPORT=false` for beta batches
  that should not collect KYC. Constraints:
  - Limit real KYC data: invite only trusted users and tell them not to enter
    real passport data unless required.
  - Passport values must never be logged, exported, or included in report /
    analytics payloads (they surface decrypted only via the owner `/users/me`
    and admin user management).
- **Auth rate limits are active** (Redis fixed window; fail-open outside
  production, fail-closed HTTP 503 in production when Redis is down): login
  per-IP 20/5min, login per-email 5/5min, register 5/hour, forgot-password
  5/15min. Verify they stay active before each beta batch.
- **Security Center API** (sessions list, logout-all, change password, audit
  history) is covered by `tests/integration/test_security_center.py`. The SPA
  Security Center UI (sessions/audit-log screens) is still open on the
  roadmap — do not claim a dedicated UI exists until it ships.
- **Beta banner + disclaimers**: the SPA shows a dismissible “Closed beta”
  banner and per-view disclaimers stating that scores are not a licensed
  bureau score, `approved_sim` is a simulation, and Islamic calculators are
  educational. Do not weaken these texts.
- **Demo accounts** (`@demo.uz`, password `Demo1234!`) exist for evaluation
  only. Never attach real user data to them.
- **Support contact** is configured via `SUPPORT_EMAIL` (see
  `.env.example`) and published in the beta user guide.
- Full pre-launch checklist: `docs/CLOSED_BETA_CHECKLIST.md`.

## 7. Public launch (Phase 7)

Posture for the **open public launch** (v1).

- **`COLLECT_PASSPORT=false` (production default).** v1 does **not** collect
  passport data: the register UI stops asking for it and the API guard
  (`_passport_to_store` in `app/crud/user.py`) drops any passport value on
  create/update/patch. The column stays `NULLABLE` (migration
  `m1n2o3p4q5r6`) and is wide enough for Fernet ciphertext (migration
  `n2o3p4q5r6s7`). Pre-existing rows are preserved; when a key is configured
  they are encrypted at rest and decrypted only for the owner (`/users/me`)
  and admins, and must never be logged or exported.
- **Service tokens never leave the server in production.** `POST /auth/register`
  returns `verification_token=null` and `POST /auth/forgot-password` omits
  `detail.reset_token` when `APP_ENV=production`. Development still returns
  them for demo/tests/e2e. Email delivery remains future work.
- **`DEMO_MODE=false` (production default).** Demo chips are hidden on the
  login screen and `scripts/seed_demo.py` refuses to run via
  `ensure_seed_allowed()`. The SPA learns the live flags from the auth-free
  `GET /meta` endpoint instead of baking them into static assets.
- **Swagger docs are disabled in production** — `/docs` and `/redoc` return
  404 when `APP_ENV=production`.
- **`GET /meta` is public and minimal** — `app_env`, `demo_mode`,
  `collect_passport`, `support_email`, `app_version`. No user data, no
  secrets, no internal version strings.
- **Public legal pages** `/terms` and `/privacy` are served from
  `app/static/legal/` (draft placeholders until legal review). The SPA links
  to them from the auth note + auth footer.
- **Drift alert history is bounded** — `append_drift_history` keeps the latest
  20 records; the Telegram `/alerts` command shows the latest 10.
- **Container healthcheck** — the compose `api` service probes
  `/health` every 30s (curl ships in the image).
- Pre-launch checklist: `docs/E2E_CHECKLIST.md`; deployment:
  `docs/OPS_RUNBOOK.md`.

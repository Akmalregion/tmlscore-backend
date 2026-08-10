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

- `users.passport_number` is **PII**: it is stored plaintext today. **This phase does
  NOT encrypt it** — that is a deliberate policy decision (encryption-at-rest is a
  Phase 2+ item). The constraint for now:
  - The passport column is unique-indexed and is only surfaced via the
    authenticated owner (`/users/me`) and admin user management endpoints.
  - It must never be logged, exported, or included in analytics/report payloads.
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
- Rate limiting (Redis fixed window) on login/register/forgot-password; fails open
  when Redis is down.

## 5. Production checklist

1. `APP_ENV=production` and a **real** `SECRET_KEY` (32+ chars) — the app refuses to
   start otherwise.
2. `DEBUG=false`, `DB_ECHO=false`.
3. HTTPS only (reverse proxy) with HSTS; renew the TLS certificate.
4. PostgreSQL and Redis reachable only from the app network; use the Docker compose
   stack (migrations auto-run on startup).
5. `CORS_ORIGINS` set to the real frontend origin(s); never `*`.
6. Uploads are size- and extension-restricted (`MAX_UPLOAD_SIZE_MB`, CSV only for
   imports); files are served from a dedicated `/uploads` mount.
7. Run the full test suite before deploy (currently 450+ passing).
8. Review `docs/SECURITY.md` and the audit findings in `PROJECT_STATUS.md`
   (Technical Debt section) before each release.

## 6. Closed beta (Phase 6)

This section documents the posture for the **limited closed beta** phase —
friends/invited users, not a public launch.

- **Passport numbers are NOT encrypted yet.** `users.passport_number` stays
  plaintext (deliberate decision; encryption-at-rest is a future migration).
  Constraints during beta:
  - Limit real KYC data: invite only trusted users and tell them not to enter
    real passport data unless required.
  - Passport values must never be logged, exported, or included in report /
    analytics payloads (they surface only via the owner `/users/me` and
    admin user management).
- **Auth rate limits are active** (Redis fixed window, fails open when Redis
  is down): login per-IP 20/5min, login per-email 5/5min, register 5/hour,
  forgot-password 5/15min. Verify they stay active before each beta batch.
- **Security Center** (sessions list, logout-all, change password, audit
  history) is the self-service incident tool for beta users — covered by
  `tests/integration/test_security_center.py`.
- **Beta banner + disclaimers**: the SPA shows a dismissible “Closed beta”
  banner and per-view disclaimers stating that scores are not a licensed
  bureau score, `approved_sim` is a simulation, and Islamic calculators are
  educational. Do not weaken these texts.
- **Demo accounts** (`@demo.uz`, password `Demo1234!`) exist for evaluation
  only. Never attach real user data to them.
- **Support contact** is configured via `SUPPORT_EMAIL` (see
  `.env.example`) and published in the beta user guide.
- Full pre-launch checklist: `docs/CLOSED_BETA_CHECKLIST.md`.

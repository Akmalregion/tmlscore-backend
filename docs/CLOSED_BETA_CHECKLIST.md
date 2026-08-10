# TMLScore — Closed Beta Checklist

> Phase 6: safe and clear enough for a **limited closed beta** (friends /
> invited users). This is **not** a public marketplace or lender launch.

Use this checklist before inviting every new batch of beta users, and at
least once before the first invite. Tick each item and note the date.

## 1. Secrets & configuration

- [ ] `APP_ENV=production` in the deployed `.env`
- [ ] `SECRET_KEY` is a **real** random value (32+ chars) — the app refuses
      to start in production with a placeholder:
      `python -c "import secrets; print(secrets.token_urlsafe(64))"`
- [ ] `DEBUG=false` and `DB_ECHO=false`
- [ ] `LOG_LEVEL=INFO` (debug logging is not needed for beta)
- [ ] `CORS_ORIGINS` contains only the real frontend origin(s) —
      **never `*`** in production
- [ ] HTTPS terminates at the reverse proxy; HSTS is applied automatically
      when `APP_ENV=production` (or over HTTPS). TLS certificate renewed.
- [ ] Telegram bot token is optional; if set, `TELEGRAM_ADMIN_CHAT_IDS`
      lists real admin IDs only

## 2. Database, Redis, migrations

- [ ] PostgreSQL + Redis are reachable **only from the app network**
- [ ] Migrations run automatically on startup (Alembic `upgrade head`) —
      verified on a fresh DB with `python scripts/verify_fresh_db.py`
- [ ] A **backup/restore** procedure exists and was tested (e.g. `pg_dump` +
      restore to a scratch DB). Do not rely on Docker volumes alone.
- [ ] Redis restarts cleanly (rate-limit limiter **fails open** when Redis
      is down, so a Redis outage must not take auth offline silently —
      confirm in logs)

## 3. Users: demo vs real

- [ ] Demo accounts (`@demo.uz`, password `Demo1234!`) are clearly labelled
      **demo** on the login screen and must never be used as real users
- [ ] At least one admin account exists
      (seed: `aziz.karimov@demo.uz`; promote any user with
      `python scripts/promote_admin.py <email>`)
- [ ] New real (invited) users are created via normal registration
      (`/auth/register`); do **not** reuse demo accounts for real people
- [ ] A support contact placeholder is set in `.env`
      (`SUPPORT_EMAIL`) and shown in the user guide

## 4. PII warning

- [ ] **`users.passport_number` is stored plaintext** — this phase does NOT
      encrypt it (encryption-at-rest is a future migration). Consequences:
  - [ ] Only invite users you trust with this limitation
  - [ ] Never log/export passport numbers; the API only surfaces it to the
        owner (`/users/me`) and admins
  - [ ] Full card PANs never enter the system (only `last4` + masked)
  - [ ] Audit logs contain IP/User-Agent — treat as PII
- [ ] In-app guidance tells users not to enter real KYC data unless needed

## 5. Islamic calculators = educational

- [ ] Zakat, Murabaha and Ijara tools are explicitly **illustrative /
      educational** — no bank approval, no offer, no real money movement
- [ ] `approved_sim` status is a **product simulation only** — never present
      it as real funding
- [ ] Governance review workflow is **simulated** (internal status machine),
      not a bank/fatwa decision

## 6. PATH A / loans

- [ ] No conventional (interest-bearing) loan CRUD — `loans` stays dormant;
      only Financing Readiness / Approval Odds as an indicator
- [ ] `approved_sim` must never imply real bank funding anywhere in the UI

## 7. Observability (light)

- [ ] `/health` returns 200 + `database: connected`; 503 when DB is down
- [ ] Admin Telegram bot `/stats` reports user / transaction / model /
      prediction counts (documented in README)
- [ ] Drift monitor is either enabled with real admin chat IDs or explicitly
      disabled — no silent half-configuration

## 8. Security Center

- [ ] Sessions list, “logout all devices”, password change and audit history
      all work (UI → Security Center; API covered by
      `tests/integration/test_security_center.py`)
- [ ] Auth rate limits active: login per-IP (20/5min), login per-email
      (5/5min), register (5/hour), forgot-password (5/15min)
- [ ] `docs/SECURITY.md` closed-beta section is up to date

## 9. Onboarding / empty states

- [ ] New users see the short onboarding checklist (income/profile →
      transactions/CSV → recalculate score → optional Islamic tools)
- [ ] Empty states on transactions / score / report / Islamic contracts have
      one clear CTA each (no dead ends)

## 10. Before each beta batch

- [ ] Run the full test suite: `venv\Scripts\python -m pytest -q`
      (expect all green)
- [ ] `git status` clean; docs in sync with code
- [ ] Beta banner visible: “Closed beta — ma'lumotlar o'zgarishi mumkin”

---
Last reviewed: _fill in_ · Support contact: _fill in from `.env SUPPORT_EMAIL`_

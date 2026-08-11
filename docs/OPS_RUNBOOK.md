# TMLScore — Operations Runbook (Phase 7)

> Production deployment & operations guide. Complements
> [CLOSED_BETA_CHECKLIST.md](CLOSED_BETA_CHECKLIST.md) (invite batches) and
> [E2E_CHECKLIST.md](E2E_CHECKLIST.md) (pre-launch verification).
> Sana: 2026-08-10.

## 1. Topology

PostgreSQL 16 + Redis 7 + API container behind an HTTPS reverse proxy
(Nginx / Caddy / cloud LB). The API binds `0.0.0.0:8000` and serves the SPA,
`/static`, `/uploads`, `/health`, `/meta` and the public legal pages
(`/terms`, `/privacy`). Interactive docs (`/docs`, `/redoc`) are **disabled**
in production.

## 2. Production environment

| Var | Value | Why |
|---|---|---|
| `APP_ENV` | `production` | HSTS, strict `SECRET_KEY` check, `/docs` disabled |
| `SECRET_KEY` | 32+ char random (use 64) | JWT signing; the app **refuses to start** with a weak key |
| `DEBUG` | `false` | |
| `DB_ECHO` | `false` | no SQL in logs |
| `DEMO_MODE` | `false` | SPA hides demo chips; `seed_demo.py` refuses to run |
| `COLLECT_PASSPORT` | `false` | v1 PII policy: API drops any passport value; UI hides the field |
| `CORS_ORIGINS` | `["https://yourdomain.com"]` | never `*` |
| `SUPPORT_EMAIL` | ops@yourdomain.com | published via `/meta` + auth footer |
| `DATABASE_URL` | `postgresql+psycopg://...@db:5432/tmlscore` | compose injects the service name |
| `REDIS_URL` | `redis://redis:6379/0` | rate limiting |

Full template with comments: `.env.example`. The real `.env` is never committed.

## 3. Deploy

```bash
docker compose up --build -d
# Migrations run automatically (alembic upgrade head) before uvicorn starts.
docker compose ps                     # all three services healthy
curl -fsS http://localhost:8000/health
```

Rollback: point the image tag at the previous commit and `docker compose up -d`.

## 4. Migrations

- Auto-run on container start (`alembic upgrade head`).
- Manual local run: `alembic upgrade head` / `alembic downgrade -1`.
- Always add a **new** revision for schema changes; never edit applied ones.
- Verify a fresh DB boots through every migration:
  `python scripts/verify_fresh_db.py`.

## 5. Backups

```bash
docker compose exec db pg_dump -U tmlscore tmlscore > tmlscore_$(date +%F).sql
docker compose exec -T db psql -U tmlscore tmlscore < backup.sql   # restore
```

Test the restore before you need it. Keep off-host copies.

## 6. Health & monitoring

- `GET /health` — liveness endpoint without DB dependency; the compose api
  healthcheck hits it every 30s.
- `GET /meta` — deployment facts (`app_env`, `demo_mode`, `collect_passport`,
  `support_email`, `app_version`); the SPA adapts to it.
- Telegram bot — drift PSI alerts + failed-prediction monitoring; configure
  `TELEGRAM_BOT_TOKEN` + `TELEGRAM_ADMIN_CHAT_IDS` (webhook mode in prod via
  `TELEGRAM_WEBHOOK_URL`). `/alerts` shows the latest 10 drift alerts.
- Drift alert history is bounded to the latest 20 records.

## 7. Demo / test data policy

- `DEMO_MODE=false` blocks `scripts/seed_demo.py` via `ensure_seed_allowed()`.
- Demo accounts (`@demo.uz`) exist only where explicitly seeded — never attach
  real user data to them.
- `scripts/cleanup_test_users.py --demo` purges synthetic/test accounts.

## 8. First-run smoke test

1. Open `https://yourdomain.com` — login screen with **no** demo chips and
   **no** "Closed beta" banner.
2. Register a fresh account — **no passport field** is shown
   (`COLLECT_PASSPORT=false`).
3. `/terms` and `/privacy` render the legal pages; the auth footer links to
   both.
4. Run the full checklist: `docs/E2E_CHECKLIST.md`.

## 9. Emergency procedures

- **API down**: `docker compose ps`, `docker compose logs api --tail 200`.
- **DB slow/full**: check the `postgres_data` volume; run `VACUUM (ANALYZE)`.
- **Compromised `SECRET_KEY`**: rotate the env var, then revoke all sessions
  (`refresh_tokens` / `sessions` truncation or per-user logout-all) and notify
  users.

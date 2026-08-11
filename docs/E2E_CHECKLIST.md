# TMLScore — E2E / pre-launch checklist (Phase 7)

> Run these before every public-launch release. Adapts to the live deployment:
> demo/passport expectations are read from `GET /meta`, not hard-coded.
> Sana: 2026-08-10.

## 1. Static checks (fast, no services)

```bash
node --check app/static/js/app.js
node scripts/check_frontend.js    # JS-referenced IDs exist in HTML; CSS classes exist
python scripts/check_html.py      # tag balance — "Unclosed: NONE"
```

## 2. Unit + integration tests (needs live PostgreSQL)

```bash
pytest -q
```

Expect 480 passed / 0 failed (verified 2026-08-10: **480 passed / 0 failed**
in 0:12:29, live PostgreSQL). The suite covers the Phase 7 backend surface:
`/meta`, `/terms`, `/privacy`, production `/docs` off, `COLLECT_PASSPORT=false`
API guard, `append_drift_history` bounding and `ensure_seed_allowed()`.

## 3. Browser E2E (needs the API on :8000)

```bash
node scripts/e2e_browser_test.js
```

Checks (adapts to `/meta`):
- auth view renders; Chart.js loaded
- `/meta` JSON shape (`app_env`, `demo_mode`, `collect_passport`, `support_email`)
- `#demo-hint` visibility matches `demo_mode`
- `#passport-field` visibility matches `collect_passport`
- `/terms` and `/privacy` return 200
- auth legal footer links point to `/terms` and `/privacy`
- demo login → dashboard → transactions → ML predict (only when `demo_mode=true`)

## 4. Public-launch mode check (`DEMO_MODE=false`, `COLLECT_PASSPORT=false`)

With the production `.env` loaded, the SPA must show:

- ❌ no demo chips on the login screen
- ❌ no passport field on the register screen
- ❌ no "Closed beta" banner / beta notes
- ✅ terms + privacy links in the auth footer
- ✅ `/meta` reflects the real flags

## 5. Release gates

- [ ] `node --check` + `check_frontend.js` + `check_html.py` pass
- [ ] full `pytest -q` green (0 failed)
- [ ] E2E script passes in demo mode
- [ ] `/meta` matches the deployment flags
- [ ] `/docs` returns 404 (production)
- [ ] docker-compose `api` healthcheck is healthy
- [ ] `docs/OPS_RUNBOOK.md` §2 variables set correctly

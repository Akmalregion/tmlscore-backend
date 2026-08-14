# TMLScore

AI-powered financial intelligence and credit scoring platform.

> 📐 Architecture, module map and roadmap: see **[ARCHITECTURE.md](ARCHITECTURE.md)**.

> 🚀 **Phase 7 — public-launch readiness** (v1). The deployment is configured
> via the auth-free **`GET /meta`** endpoint: `DEMO_MODE` and
> `COLLECT_PASSPORT` tell the SPA whether to show demo accounts / ask for a
> passport (both are `false` in production, and the API drops any passport data
> when collection is off). Swagger `/docs` is **disabled in production**, and
> legal pages live at `/terms` + `/privacy`. Pre-launch checklist:
> **[E2E_CHECKLIST.md](docs/E2E_CHECKLIST.md)** · deployment:
> **[OPS_RUNBOOK.md](docs/OPS_RUNBOOK.md)**.

## 🚀 Features

- **Foundation** ✅
  - Clean Architecture layers: API → Service → Repository → Models
  - Typed configuration via `pydantic-settings` (`.env`)
  - Structured JSON logging
  - Redis client factory (rate limiting / caching / queues)
  - Generic `BaseRepository` / `BaseService` patterns
  - Docker + Docker Compose (PostgreSQL 16, Redis 7, API)
  - Alembic schema for **18 tables**: users, transactions, categories,
    credit_scores, loans, recommendations, uploaded_files, audit_logs,
    sessions, refresh_tokens, ai_predictions, user_preferences, notifications,
    ml_models, debts, savings_goals, payment_cards, budgets
- **User CRUD API** — create, read, update, partial-update and delete users
  (**admin only** via `require_roles("admin")`)
- **Authentication (full module)** ✅
  - `POST /auth/register` → creates user + email-verification token
  - `GET /auth/verify-email` → verifies the email
  - `POST /auth/login` → returns **access + refresh token** pair
  - `POST /auth/refresh` → **rotates** the refresh token (old one is revoked)
  - `POST /auth/logout` / `POST /auth/logout-all` → revoke one / all sessions
  - `GET /auth/me` (Bearer token required)
  - `POST /auth/forgot-password` / `POST /auth/reset-password`
  - **Refresh tokens** stored as SHA-256 hashes only, 30-day expiry
  - **RBAC** — `require_roles("admin")` dependency + `/auth/admin/users` demo
  - **Audit log** — register/login/refresh/logout/password events with IP & UA
  - **Rate limiting** — Redis fixed-window limiter (per-IP and per-email);
    fail-open outside production, **fail-closed HTTP 503** in production when
    Redis/store errors
  - **Service tokens** — register `verification_token` and forgot-password
    `reset_token` are returned in JSON only in development; production omits
    them (email delivery is future work)
- **User module** ✅
  - `GET/PATCH/DELETE /users/me` — read, update and deactivate your own profile
  - `POST /users/me/change-password` — verifies the current password, sets the
    new one and signs the user out of every device
  - Avatar upload (JPEG / PNG / WebP, size-limited) served from `/uploads`
  - Preferences `GET/PUT /users/me/preferences` — currency, language, theme,
    email/SMS notifications, score-change alerts (auto-created with defaults)
  - In-app notifications — list, unread count, mark one/all as read, delete one,
    clear all
  - Reusable `create_notification()` service helper for future modules
    (credit score, loans, recommendations, ...)
  - `/users` management CRUD is now **admin only**
- **Transactions module** ✅
  - `GET/POST /categories`, `GET/PATCH/DELETE /categories/{id}` — system +
    user-defined categories; **system categories are read-only** (403 on edit),
    ownership-scoped (foreign rows are invisible → 404)
  - **Seed migration** ships 15 platform categories (5 income / 10 expense)
  - `GET/POST /transactions`, `GET/PATCH/DELETE /transactions/{id}` with
    `transaction_type` (income|expense), `currency` (default UZS), `source`
    (manual|csv), optional `category_id` / merchant / description
  - `GET /transactions/summary` — total income, total expense, net, count
  - Search (`?search=`), type filter, date-range filter, sort
    (`sort_by` + `order`), skip/limit pagination
  - Ownership-scoped everywhere: a user can never read or touch another
    user's transactions
- **Cards module (Mening kartalarim)** ✅
  - `GET/POST /cards`, `GET/PATCH/DELETE /cards/{id}` — link and manage your
    cards; **ownership-scoped** (foreign cards are invisible → 404)
  - **Security-first**: the full PAN is never collected or stored — only `last4`
    (plus an optional masked number) is persisted, so a DB leak cannot expose
    usable card data
  - Single **default card** invariant per user; 6 card face designs, Humo /
    Uzcard / Visa / Mastercard networks, debit/credit types, per-card currency
  - **Security actions** (simulated until the bank API integration lands):
    freeze/unfreeze, lock/unlock, daily/monthly spending limits and an
    online-payments switch — the UI labels them as simulations
  - `POST /cards/{id}/adopt` — link every currently-unlinked transaction to a
    card; cards link to transactions via `card_id` (`SET NULL` when a card is
    deleted, so transaction history survives)
  - `GET /cards/{id}/analytics` — **AI card-health score (0–100)** from six
    factors (income stability, spending behaviour, budget discipline, debt
    ratio, savings rate, payment consistency), category breakdown with
    month-over-month deltas, zero-filled monthly trend, a balance simulated
    from linked transactions, and smart insights (budget exceeded/approaching,
    large transaction, salary received, subscription detection, category
    concentration, ...)
  - `GET /cards/{id}/transactions` — paginated, filterable card history
  - `POST /cards/{id}/send-notifications` — push the AI insights as in-app
    notifications (deduplicated per 7-day window)
- **CSV import module** ✅
  - `POST /imports/csv` — multipart upload of a `.csv` file with rows for
    `date, amount, type` (plus optional `merchant`, `category`, `description`)
  - Header aliases (`sana/summa/tur/...`), date formats, thousands separators
    and `credit`/`debit` type synonyms are accepted; invalid rows are reported
    individually with their file line number
  - **De-duplication**: a canonical SHA-256 hash `(user, date, amount,
    merchant)` skips rows that already exist (manual or previously imported);
    a partial unique index enforces it at the database level
  - Unknown category names are auto-created as user categories; system
    categories are reused when the name matches
  - `GET /imports` / `GET /imports/{id}` — import history (counts, status,
    per-row errors), ownership-scoped
  - `GET /imports/template` — downloadable CSV template
  - File metadata is recorded in `uploaded_files` (pending → completed/failed)
- **Dashboard module** ✅
  - `GET /dashboard/summary` — total income/expense/net, transaction count and a
    **savings rate** (net ÷ income, null when there is no income)
  - `GET /dashboard/monthly` — continuous **zero-filled** monthly series
    (income/expense/net per month), defaults to the last 12 months
  - `GET /dashboard/categories` — per-category totals with **percentage shares**
    for income or expense; resolves via `category_id` (with category table
    fallback to the legacy label, else "Uncategorized")
  - All endpoints accept `date_from`/`date_to` ranges and are ownership-scoped
- **Credit score module** ✅
  - `POST /credit-scores/recalculate` — computes a fresh **300–850 score** from
    transaction + profile data and stores a history snapshot
  - `GET /credit-scores/me` — latest snapshot (404 before the first recalculation)
  - `GET /credit-scores/history` — paginated score history (newest first) for trends
  - The score view plots that history as a **trend chart** with per-measurement
    deltas, and shows an **illustrative** forecast (labelled "taxminiy — kafolat
    emas", never a guarantee) from `GET /recommendations/score-forecast` (Phase 2.3)
  - **Transparent rule engine** (`rule-v1`): six weighted factors — income
    stability, savings rate, payment discipline, data depth, account maturity
    and profile reliability — with `risk_level` (`low`/`medium`/`high`/`very_high`)
    and human-readable `explanation_points`
- **Recommendation module** ✅
  - `POST /recommendations/generate` — (re)generates personalized advice from
    the current score metrics; replaces stale open advice, keeps applied ones,
    and pushes an in-app notification per recommendation
  - `GET /recommendations` — list (open by default) with `recommendation_type`,
    `priority` and `include_applied` filters, skip/limit pagination
  - `GET /recommendations/{id}` / `PATCH /recommendations/{id}` — read one,
    mark as read / applied
  - `GET /recommendations/score-forecast` — honest **"what-if" simulation** of
    the 300–850 score after following the advice, with per-factor upside
  - Every recommendation carries `potential_impact` (monthly, in the user's
    currency) and `estimated_score_improvement` derived from the *same* six
    weighted factors as the credit score engine
- **ML pipeline** ✅
  - `POST /ml/train?model_type=...` (**admin**) — trains a model on the rule
    engine's `low` risk band from a **shared 13-feature vector** built from the
    Step 7 score metrics; `model_type` selects the backend (`lightgbm` default,
    `xgboost`, `catboost`, `gradient_boosting`, or the always-available
    `scorecard_lr`), returns evaluation metrics (accuracy, precision, recall,
    F1, ROC-AUC), feature importances, **KS + decile population table**,
    **IV/Gini screening**, and **VIF collinearity** diagnostics
  - **Interpretable scorecard** (`scorecard_lr`) — `scorecardpy`/`toad`
    methodology reimplemented as pure numpy (no new dependencies): monotonic
    **WOE binning** with explicit missing-value bins, a logistic model on the
    WOE matrix, and the classic `score = offset + factor·log(odds)` scaling
    onto the 300–850 band; `POST /ml/predict` then returns a per-feature
    **"why this score" breakdown** (`scorecard_points`: constant + attribute
    per feature)
  - **PSI drift monitoring** — every training run stores the training-time
    score distribution; `GET /ml/drift` (**admin**) re-scores the live
    population and reports the Population Stability Index (`good` < 0.1,
    `monitor` 0.1–0.25, `action` ≥ 0.25) plus per-band shifts
  - **Append-only model versioning** — every run registers a new version
    (`ml-v1`, `ml-v2`, ...) in the `ml_models` registry with its artifact,
    metrics and trained-at timestamp (`GET /ml/models`, `GET /ml/models/{version}`)
  - `POST /ml/predict` — risk prediction for the current user with the latest
    model, stored in `ai_predictions` (`good` / `attention` + confidence %)
  - `GET /ml/predictions` / `GET /ml/predictions/{id}` — prediction history,
    ownership-scoped; 409 until a model has been trained
  - Surrogate labels come from the transparent rule engine until real
    default/repayment data is available; swapping the label later requires no
    pipeline changes
- **Public launch (Phase 7)** ✅
  - `GET /meta` — auth-free deployment facts: `app_env`, `demo_mode`,
    `collect_passport`, `support_email`, `app_version` (no user data)
  - `DEMO_MODE` / `COLLECT_PASSPORT` flags drive the SPA: demo chips and the
    passport field are hidden when the flag is off; the API **drops** any
    passport value when `COLLECT_PASSPORT=false` (see `docs/SECURITY.md` §7)
  - Passport values that *are* stored are **encrypted at rest** with Fernet
    (`PII_ENCRYPTION_KEY`, required in production); legacy plaintext is still
    readable and can be rewritten via `scripts/encrypt_passports.py`
  - `GET /terms` / `GET /privacy` — public legal pages (draft until legal review)
  - Swagger `/docs` + `/redoc` are **disabled in production**
  - **Bounded drift alert history** — latest 20 records kept; Telegram
    `/alerts` shows the latest 10
  - `scripts/seed_demo.py` refuses to run when `DEMO_MODE=false`
- **Password hashing** with Argon2 (`pwdlib`)
- **Database migrations** via Alembic (additive & introspection-guarded — safe on populated DBs)
- **Health check** endpoint with correct 503 status when DB is down

## 🛠 Tech Stack

- Python 3.13 (`requires-python >=3.13`; Docker image `python:3.13-slim`)
- FastAPI · Pydantic v2 · pydantic-settings
- SQLAlchemy 2.0 · Alembic · PostgreSQL · Redis
- JWT (`python-jose`) · Argon2 (`pwdlib`)
- Scikit-learn / XGBoost / LightGBM / CatBoost (ML pipeline — `[ml]` extra)
- pytest (unit tests)

## 📦 Local setup

```bash
# 1. Create virtual environment and install dependencies
python -m venv venv
venv\Scripts\activate           # Windows
pip install -r requirements.txt

# 2. Configure environment
copy .env.example .env          # then fill in DATABASE_URL, SECRET_KEY, ...

> ⚠️ **Production security:** the app **refuses to start** when `APP_ENV=production`
> and `SECRET_KEY` is the placeholder or shorter than 32 chars. Generate a real one
> with `python -c "import secrets; print(secrets.token_urlsafe(64))"`. Every response
> also carries baseline security headers (nosniff, frame-deny, referrer-policy, HSTS
> over HTTPS). See **[docs/SECURITY.md](docs/SECURITY.md)**.

# 3. Run database migrations
alembic upgrade head

# 4. Start the API
uvicorn app.main:app --reload
```

## 🐳 Docker setup

```bash
docker compose up --build
```

Starts PostgreSQL 16, Redis 7 and the API (migrations run automatically on startup).
API: `http://localhost:8000` · Docs: `http://localhost:8000/docs`.

> **ML artifacts persistence:** trained models are stored under
> `ml_artifacts/` (host) / `/app/ml_artifacts` (container). Docker Compose
> mounts the `ml_artifacts_data` volume there, so models survive
> `docker compose down`. Cross-platform note: artifact paths are stored in
> POSIX form, and legacy Windows-trained registry rows are normalized on load.

> **Docker + local PostgreSQL:** if a local PostgreSQL already listens on 5432,
> set `POSTGRES_HOST_PORT=5433` in `.env` so the Docker DB binds 5433 instead.
> To seed the demo dataset into the dockerized database, run the seed with the
> container's connection string:
> ```powershell
> $env:DATABASE_URL='postgresql+psycopg://tmlscore:tmlscore@localhost:5433/tmlscore'
> python scripts/seed_demo.py
> ```

## 🚀 Quick demo (3 minutes)

1. Start the API (see Local setup / Docker above).
2. Seed realistic demo data (19 users with 6 months of transactions, scores,
   and one admin account):

   ```powershell
   $env:PYTHONPATH='.'
   python scripts/seed_demo.py
   ```

   Every seeded account uses the password **`Demo1234!`**:
   - **Admin:** `aziz.karimov@demo.uz` — can train models
   - **Low risk:** `dilnoza.rahimova@demo.uz` — score ~820
   - **High risk:** `otabek.ismoilov@demo.uz` — score ~496, gets advice

3. **Open the web dashboard** — `http://localhost:8000/` (FastAPI serves the
   single-page UI at the root). Login page has **one-click demo chips**
   (Admin / Low risk / High risk) that pre-fill the credentials above, so the
   full flow takes seconds: login → view score gauge + charts → generate
   recommendations → admin trains a model in **AI tahlil** → hit **Bashorat
   qilish** for the ML risk forecast.

4. Try the same flow via the interactive docs (`http://localhost:8000/docs`):

   | Step | Call |
   |------|------|
   | Login | `POST /auth/login` → copy `access_token`, click **Authorize** |
   | My score | `POST /credit-scores/recalculate`, then `GET /credit-scores/me` |
   | Train a model | `POST /ml/train` (admin) — defaults to **LightGBM** |
   | Pick a backend | `POST /ml/train?model_type=xgboost` (also `catboost`/`gradient_boosting`/`scorecard_lr`) |
   | AI prediction | `POST /ml/predict` → `good`/`attention` + confidence % (scorecard breakdown for `scorecard_lr`) |
   | Advice | `POST /recommendations/generate`, then `GET /recommendations` |
   | Drift check | `GET /ml/drift` (admin) → PSI of the live population vs training |


5. Promote any existing user to admin with `python scripts/promote_admin.py <email-or-id>`.

## 🧪 Tests

```bash
pytest tests -v
```

Full suite baseline: **480 passed** (Phase 7, includes live PostgreSQL
integration tests; ~13 min). Security-hardening adds focused unit tests for
production token omission, rate-limit fail-closed, and passport Fernet
helpers (`tests/test_pii.py`, `tests/test_rate_limit_failover.py`, extensions
to `test_security.py` / `test_public_launch.py` / `test_ml_artifacts.py`).
Static frontend tests cover the closed-beta banner/onboarding DOM hooks and
the Phase 7 `/meta` visibility wiring; `tests/test_seed_demo.py` guards the
demo seed against future-dated transactions.

## 📡 Monitoring (light)

- `GET /health` — DB connectivity check (503 when the DB is down).
- Telegram admin bot: `/stats` reports **real DB counts** (users, transactions,
  credit scores, models, today's AI predictions) for closed-beta observability;
  `/drift` + `/models` for the ML pipeline. The bot is optional (no token = skipped).

## 📡 Main endpoints

| Method | Path                     | Description                                   |
|--------|--------------------------|-----------------------------------------------|
| GET    | `/health`                | DB connectivity check                         |
| GET    | `/users`                 | List users (`skip`/`limit`) — **admin only**  |
| POST   | `/users/`                | Create user — **admin only**                  |
| GET    | `/users/{id}`            | Get user by id — **admin only**               |
| PUT    | `/users/{id}`            | Full replace user — **admin only**            |
| PATCH  | `/users/{id}`            | Partial update user — **admin only**          |
| DELETE | `/users/{id}`            | Delete user — **admin only**                  |
| GET    | `/users/me`              | My profile                                    |
| PATCH  | `/users/me`              | Update my profile                             |
| DELETE | `/users/me`              | Deactivate my account                         |
| POST   | `/users/me/change-password` | Change my password (signs out all devices) |
| POST   | `/users/me/avatar`       | Upload my avatar (JPEG/PNG/WebP)              |
| DELETE | `/users/me/avatar`       | Delete my avatar                              |
| GET    | `/users/me/preferences`  | Read my preferences (auto-created)            |
| PUT    | `/users/me/preferences`  | Update my preferences                         |
| GET    | `/users/me/notifications`| List my notifications                         |
| GET    | `/users/me/notifications/unread-count` | Unread notification count         |
| GET    | `/users/me/notifications/{id}` | Get one notification                   |
| PATCH  | `/users/me/notifications/read-all` | Mark all my notifications read      |
| PATCH  | `/users/me/notifications/{id}/read` | Mark one notification read       |
| DELETE | `/users/me/notifications` | Delete all my notifications                  |
| DELETE | `/users/me/notifications/{id}` | Delete one notification                |
| POST   | `/auth/register`         | Register + get email-verification token       |
| GET    | `/auth/verify-email`     | Verify email (`?token=...`)                   |
| POST   | `/auth/login`            | Login → access + refresh token                |
| POST   | `/auth/refresh`          | Rotate refresh token → new token pair         |
| POST   | `/auth/logout`           | Revoke a refresh token / session              |
| POST   | `/auth/logout-all`       | Revoke all of the user's sessions             |
| GET    | `/auth/me`               | Current user profile (auth)                   |
| POST   | `/auth/forgot-password`  | Request a password-reset token                |
| POST   | `/auth/reset-password`   | Set a new password with the reset token       |
| GET    | `/auth/admin/users`      | List all users — **admin only**               |
| GET    | `/categories`            | List system + my categories (`category_type`) |
| POST   | `/categories`            | Create my category                            |
| GET    | `/categories/{id}`       | Get one category (system or mine)             |
| PATCH  | `/categories/{id}`       | Update my category (system → 403)             |
| DELETE | `/categories/{id}`       | Delete my category (system → 403)             |
| GET    | `/transactions`          | List my transactions (search/filter/sort)     |
| POST   | `/transactions`          | Create a transaction                          |
| GET    | `/transactions/summary`  | Income/expense/net totals                     |
| GET    | `/transactions/{id}`     | Get one of my transactions                    |
| PATCH  | `/transactions/{id}`     | Update one of my transactions                 |
| DELETE | `/transactions/{id}`     | Delete one of my transactions                 |
| GET    | `/cards`                 | List my cards (defaults first, newest first)  |
| POST   | `/cards`                 | Link a card (only `last4` — no PAN)           |
| GET    | `/cards/{id}`            | Get one of my cards                           |
| PATCH  | `/cards/{id}`            | Update my card (limits, status, security)     |
| DELETE | `/cards/{id}`            | Delete my card (transactions stay linked)     |
| POST   | `/cards/{id}/freeze`     | Freeze card — simulated                       |
| POST   | `/cards/{id}/unfreeze`   | Unfreeze card — simulated                     |
| POST   | `/cards/{id}/lock`       | Lock card — simulated                         |
| POST   | `/cards/{id}/unlock`     | Unlock card — simulated                       |
| POST   | `/cards/{id}/adopt`      | Link all unlinked transactions to the card    |
| GET    | `/cards/{id}/analytics`  | AI health score + insights + category stats   |
| GET    | `/cards/{id}/transactions` | Paginated card transaction history          |
| POST   | `/cards/{id}/send-notifications` | Push AI insights as notifications (dedup) |
| POST   | `/imports/csv`           | Import transactions from a CSV file           |
| GET    | `/imports`               | List my CSV import history                    |
| GET    | `/imports/{id}`          | Get one import's metadata                     |
| GET    | `/imports/template`      | Download a CSV template                       |
| GET    | `/budgets`               | List my budgets (with live utilisation)       |
| POST   | `/budgets`               | Create a budget (overall or per category)     |
| GET    | `/budgets/summary`       | Aggregated budget overview                    |
| POST   | `/budgets/check-alerts`  | Re-check budget alerts and notify             |
| GET    | `/budgets/{id}`          | Get one of my budgets                         |
| PATCH  | `/budgets/{id}`          | Update a budget (limit / threshold / active)  |
| DELETE | `/budgets/{id}`          | Delete one of my budgets                      |
| GET    | `/debts`                 | List my debts (borrowed / lent, overdue refresh) |
| POST   | `/debts`                 | Create a debt                                 |
| GET    | `/debts/summary`         | Payable / receivable totals and status counts |
| GET    | `/debts/{id}`            | Get one of my debts                           |
| PATCH  | `/debts/{id}`            | Update a debt (status, terms)                 |
| DELETE | `/debts/{id}`            | Delete one of my debts                        |
| POST   | `/debts/{id}/pay`        | Register a payment on a debt                  |
| GET    | `/savings/goals`         | List my savings goals (Credit Builder)        |
| POST   | `/savings/goals`         | Create a savings goal                         |
| GET    | `/savings/goals/summary` | Saved totals across goals                     |
| POST   | `/savings/goals/{goal_id}/contribute` | Contribute to a goal               |
| PATCH  | `/savings/goals/{goal_id}` | Update a goal (target, monthly plan)        |
| DELETE | `/savings/goals/{goal_id}` | Delete a goal                               |
| POST   | `/sms/parse`             | Parse a bank SMS into a transaction           |
| POST   | `/sms/parse-preview`     | Preview the parsed SMS result                 |
| GET    | `/zakat/calculate`       | Zakat obligation (2.5% of net assets, 85g nisab) |
| GET    | `/zakat/annual`          | Zakat period summary (due / paid / remaining, poor share) |
| POST   | `/zakat/records`         | Record a zakat payment for a period year |
| GET    | `/zakat/records`         | My zakat payment history |
| GET    | `/islamic/shariah-status`| Shariah-awareness snapshot (compliance score, riba exposure, haram stats) |
| GET    | `/islamic/products`      | Educational halal product catalogue |
| GET    | `/islamic/murabaha/calculator` | Murabaha quote (cost + disclosed profit, no interest) |
| GET    | `/islamic/ijara/calculator`   | Ijara (rent-to-own) quote |
| GET    | `/islamic/contracts`     | My planning-only financing contracts |
| POST   | `/islamic/contracts`     | Save a planning-only draft contract |
| POST   | `/islamic/contracts/{id}/submit` | Submit my draft for internal (simulated) review |
| POST   | `/islamic/contracts/{id}/cancel` | Cancel my draft/submitted contract |
| GET    | `/islamic/contracts/{id}/history` | Immutable audit trail for one of my contracts |
| GET    | `/islamic/admin/contracts`         | Admin review queue (optional `?status=` filter) |
| POST   | `/islamic/admin/contracts/{id}/transition` | Admin review decision: `under_review \| approved_sim \| rejected` (note required on reject; `approved_sim` is simulated only) |
| GET    | `/loans/eligibility`     | Financing readiness / Approval Odds (read-only, no loan CRUD; reports `is_halal_candidate` informational flag) |
| GET    | `/net-worth`             | My assets, liabilities and net worth          |
| GET    | `/exports/transactions.csv` | Download my transactions as CSV (BOM)      |
| GET    | `/exports/score-history.csv` | Download my score history as CSV           |
| GET    | `/exports/report.html`   | Printable HTML score report (save as PDF)     |
| GET    | `/dashboard/summary`     | Totals + savings rate (optional date range)   |
| GET    | `/dashboard/monthly`     | Zero-filled monthly income/expense series     |
| GET    | `/dashboard/categories`  | Category breakdown with percentage shares     |
| POST   | `/credit-scores/recalculate` | Compute a fresh 300–850 score snapshot    |
| GET    | `/credit-scores/me`          | Latest score snapshot (404 until first run) |
| GET    | `/credit-scores/history`     | Paginated score history (newest first)      |
| GET    | `/credit-scores/factors`     | Score factor breakdown + plain-language summary, weakest→strongest ranking and an actionable checklist (Phase 3) |
| GET    | `/credit-scores/simulate`    | What-if score simulator (expense/income/savings/goal/history) |
| GET    | `/financial-health`          | Five-pillar financial-health report: liquidity, leverage, savings discipline, score standing, data quality (Phase 3, `?lang=uz|ru|en`) |
| POST   | `/recommendations/generate`  | (Re)generate personalized advice + notify   |
| GET    | `/recommendations`           | List my recommendations (type/priority)     |
| GET    | `/recommendations/{id}`      | Get one recommendation                      |
| PATCH  | `/recommendations/{id}`      | Mark a recommendation read / applied       |
| GET    | `/recommendations/score-forecast` | Simulated score after following advice |
| POST   | `/ml/train`                  | Train & register a new model — **admin** (`?model_type=lightgbm\|xgboost\|catboost\|gradient_boosting\|scorecard_lr`) |
| GET    | `/ml/models`                 | List registered model versions — **admin** |
| GET    | `/ml/models/{version}`       | One model version's details — **admin** |
| POST   | `/ml/predict`                | Risk prediction with the latest model (+ `scorecard_points` for scorecard_lr) |
| GET    | `/ml/predictions`            | My prediction history (newest first) |
| GET    | `/ml/predictions/{id}`       | One of my predictions |
| GET    | `/ml/drift`                  | PSI drift report of the live population — **admin** (`?version=` optional) |
| GET    | `/ml/artifacts`              | Registry vs on-disk artifact drift report (orphan/missing files) — **admin** (Phase 2) |
| DELETE | `/ml/artifacts/{version}`    | Delete an *orphan* artifact version (registered versions are protected) — **admin** (Phase 2) |

Ops: dry-run orphans with `python scripts/cleanup_ml_artifacts.py`, then
`--delete`. The `ml_artifacts/` directory is gitignored (only `.gitkeep` is
tracked); never commit model binaries.

Interactive docs are available at `http://localhost:8000/docs`.

## Status

🚧 In Development — Step 1 (Foundation) ✅, Step 2 (Auth module) ✅, Step 3
(User module — profile, avatar, preferences, notifications) ✅, Step 4
(Transactions module — categories, CRUD, filters, summary) ✅, Step 5
(CSV import — upload, validate, parse, de-duplicate) ✅, Step 6
(Dashboard — summary, monthly analytics, category breakdown) ✅, Step 7
(Credit score engine — 300–850 score + risk explanation) ✅, Step 8
(Recommendation engine — personalized advice + score improvement forecast) ✅
Step 9 (ML pipeline — feature engineering, training, evaluation, model
versioning) ✅, Step 10 (Cards module — Mening kartalarim: card linking,
security actions, AI card-health score + insights) ✅, Phase 4/5 (Islamic
Finance Foundation — Zakat payments + annual summary, Shariah-compliance
status, halal product catalogue, Murabaha / Ijara **illustrative** calculators
with draft contracts, SPA "Islomiy moliya" view) ✅, the Pre-Phase-5 close
(score history trend + illustrative forecast, data-source strategy note) ✅
and Phase 5 (Governance workflow — internal simulated review: status machine
draft → submitted → under_review → approved_sim | rejected + cancelled, admin
review queue, immutable audit trail, reject note required) ✅
and Phase 7 (Public-launch readiness — `DEMO_MODE`/`COLLECT_PASSPORT` flags +
auth-free `/meta`, optional passport, legal pages, prod `/docs` off) ✅
complete. Full test suite passing (**480 tests**); quick-start demo + seed
scripts added, Docker image pinned to the tested Python 3.13 runtime.

### Phase 3 — beta polish (2026-08-08)

- **Deep score explainability** — `GET /credit-scores/factors` now returns a
  plain-language `summary` (uz/ru/en), the factors ranked
  `weakest_to_strongest` and an actionable `checklist` built from the weak
  factors; the SPA shows a "Nima qilish kerak?" checklist, a factor ranking
  and a score-history list with per-change deltas.
- **Financial health** — new `GET /financial-health` endpoint and
  "Moliyaviy salomatlik" view: five transparent pillars (liquidity, leverage,
  savings discipline, score standing, data quality) with an overall 0-100
  score, built entirely from the user's own existing data.
- **Recommendations polish** — recommendations are now clearly tied to the
  score: the empty state guides the user to calculate a score first.
- **ML orphan-artifact cleanup** — `python scripts/cleanup_ml_artifacts.py`
  reports registry vs disk drift (dry-run) and `--delete` removes orphan
  `ml-v<N>` artifacts while never touching a registered version; Pydantic
  `model_`/`model_type` namespace warnings are gone (clean startup).
- **Scale display fixed** — the score bands header now reads 300–850 (the
  engine is FICO-like 300–850; the stale "300 – 900" text was removed).

> **Islamic finance scope (Phase 4/5, 2026-08-09):** Zakat calculator + payment
> records + annual summary, Shariah-compliance status (`GET /islamic/shariah-status`),
> an educational halal product catalogue, and **illustrative** Murabaha (cost +
> disclosed profit in fixed installments) and Ijara (rent-to-own) calculators with
> planning-only draft contracts — all exposed in the "Islomiy moliya" SPA view.
> Phase 5 adds an **internal governance workflow** over those drafts: a simulated
> status machine (draft → submitted → under_review → approved_sim | rejected,
> plus cancelled), an admin review queue and an immutable audit trail
> (`GET /islamic/contracts/{id}/history`). `approved_sim` is a **product-simulated
> decision only** — never a bank decision, fatwa or funding.
> Every calculator is explicitly labelled educational: **not** an approval, offer,
> fatwa or bank decision; there is no disbursement, escrow or marketplace.
> Conventional interest-bearing products remain locked (**PATH A**): the legacy
> `loans.interest_rate` field is never exposed as a credit product, and
> `GET /loans/eligibility` stays a read-only financing-readiness estimate that also
> reports `is_halal_candidate` (informational only — not a Shariah ruling). The
> score view's forecast is labelled "taxminiy — kafolat emas".

### Phase 6 — closed beta polish (2026-08-10)

- **Global dismissible beta banner** — every screen carries the unified
  disclaimer: TML Score is **not** a licensed credit-bureau score; financing
  readiness / `approved_sim` are **not** bank approvals; Zakat/Murabaha/Ijara
  tools are **educational**. Dismissal is persisted in `localStorage`.
- **Auth screen notes** — demo-account hint (`Demo1234!`) + "🧪 Closed beta"
  note at login/register.
- **Onboarding checklist card** — fresh users (no transactions and/or no score
  yet) see 4 next steps on the dashboard; the card hides once both exist.
- **Empty-state CTAs** — score hero explains "ballni yangilash", transactions
  empty states link to add/CSV-import, report + Islamic contracts empty states
  guide the user.
- **Telegram `/stats`** — now reports real DB counts (users, transactions,
  credit scores, models, today's AI predictions) instead of a placeholder.
- **Docs** — `docs/CLOSED_BETA_CHECKLIST.md` (pre-invite runbook) +
  `docs/CLOSED_BETA_USER_GUIDE.md` (user-facing, uz); `SUPPORT_EMAIL` config +
  CORS "no `*` in prod" note.
- **Tests** — 451 → **462 passed** (+6 static frontend banner/onboarding DOM +
  JS hooks, +5 `tests/test_seed_demo.py` no-future-dates/realism guards).

### Phase 7 — public-launch readiness (2026-08-10)

- **Config flags** — `DEMO_MODE` + `COLLECT_PASSPORT` (prod: `false`). The SPA
  adapts through the auth-free `GET /meta` endpoint (env, demo_mode,
  collect_passport, support_email, app_version): demo chips, the passport
  field and the "Closed beta" banner are hidden in production.
- **PII policy** — `COLLECT_PASSPORT=false` means the API never stores a
  passport even if the client sends one (`_passport_to_store` guard) and
  `users.passport_number` is nullable (migration `m1n2o3p4q5r6`). When
  collection is on (or legacy rows exist), values are Fernet-encrypted at
  rest (`PII_ENCRYPTION_KEY`, migration `n2o3p4q5r6s7` widens the column).
- **Legal pages** — draft `GET /terms` + `GET /privacy` with auth-footer
  links + support email; `/docs` and `/redoc` return 404 in production.
- **Drift + seed safety** — bounded drift alert history (last 20, Telegram
  `/alerts` shows 10); the demo seed is refused when `DEMO_MODE=false`
  (`ensure_seed_allowed()`).
- **Infra / E2E** — docker-compose `api` healthcheck; `docs/OPS_RUNBOOK.md`
  (deploy runbook) + `docs/E2E_CHECKLIST.md` (pre-launch gate); `SECURITY.md`
  §7; `scripts/e2e_browser_test.js` asserts `/meta`-driven UI visibility and
  legal pages.
- **Tests** — 462 → **480 passed** (+14 `tests/test_public_launch.py`, +3
  static frontend `/meta` hooks, +1 integration `COLLECT_PASSPORT=false`).

### Security hardening (2026-08-13)

- Production omits auth service tokens from JSON (register / forgot-password).
- Rate limiter fail-closed (HTTP 503) when Redis/store errors in production.
- Passport encryption at rest (`app/core/pii.py`, `PII_ENCRYPTION_KEY`).
- `ml_artifacts/` gitignored with `.gitkeep`; cleanup script documented for ops.
- Docs drift fixed in `PROJECT_STATUS.md` / `docs/SECURITY.md`.


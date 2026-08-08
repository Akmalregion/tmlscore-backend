# TMLScore — Architecture

AI-powered financial intelligence and credit scoring platform.

## 1. Layered architecture (Clean Architecture)

```
HTTP / REST
   │
   ▼
API layer            app/api, app/auth      routes, validation, HTTP concerns
   │
   ▼
Service layer        app/services           business rules & orchestration
   │
   ▼
Repository layer     app/repositories       data access (SQLAlchemy)
   │
   ▼
Data layer           app/models, app/db     ORM models, engine, migrations
   │
   ▼
Infrastructure       PostgreSQL · Redis · Docker
```

Rules of the layering:

- **API layer** never touches SQL directly; it calls services only.
- **Service layer** holds business logic and is framework-agnostic, so it is
  unit-testable without HTTP.
- **Repository layer** is the only place that constructs SQLAlchemy queries.
  Generic CRUD lives in `BaseRepository`; each model adds its own queries.
- **Models** are declarative SQLAlchemy classes; schemas (Pydantic) live in
  `app/schemas` and never leak into the repositories.
- Dependencies are **injected** (FastAPI `Depends`, constructor injection for
  services) — no hidden globals, easy to swap for tests.

## 2. Module map

| Module          | Location                       | Status |
|-----------------|--------------------------------|--------|
| Foundation      | core, db, repositories, models | ✅ Step 1 |
| Auth (JWT/RT)   | app/auth                       | ✅ Step 2 |
| Users           | app/api/users, app/api/profile | ✅ Step 3 |
| Transactions    | app/models/transaction         | ✅ Step 4 |
| Cards           | app/api/cards, app/services/card_service | ✅ Step 10 |
| CSV import      | app/api/imports, app/services/csv_import_service | ✅ Step 5 |
| Dashboard       | app/api/dashboard, app/services/dashboard_service | ✅ Step 6 |
| Credit score    | app/api/credit_scores, app/services/credit_score_service | ✅ Step 7 |
| Recommendations | app/api/recommendations, app/services/recommendation_service | ✅ Step 8 |
| ML pipeline     | app/api/ml, app/ai, app/models/ml_model | ✅ Step 9 |

## 3. Database design (normalized PostgreSQL)

```
users ─┬─ transactions ── categories
       ├─ payment_cards ── transactions (card_id, SET NULL)
       ├─ loans
       ├─ credit_scores
       ├─ ai_predictions
       ├─ recommendations
       ├─ uploaded_files
       ├─ audit_logs
       ├─ sessions ── refresh_tokens
       ├─ categories (user-defined)
       ├─ user_preferences (1:1)
       └─ notifications

ml_models (model registry, standalone)
```

- All money columns are `NUMERIC(12,2)`; amounts are stored in a per-row
  `currency` (default `UZS`).
- `transactions.user_id + transaction_date` has a composite index for
  dashboard and scoring queries; a partial unique index on
  `(user_id, dedup_hash)` prevents CSV-import duplicates.
- Foreign keys use `ON DELETE CASCADE` for owned data and `SET NULL` for
  optional references (e.g. category, audit user).
- Every table carries `created_at`; mutable tables add `updated_at`.
- `user_preferences` is a 1:1 table (unique `user_id`) auto-created with
  defaults on first read; `notifications` carries a `type` bucket (`score`,
  `recommendation`, `loan`, `card`, `system`) plus an `is_read` flag and
  `read_at`.
- `payment_cards` stores only `last4` (+ optional masked number) — the full PAN
  is never persisted; `transactions.card_id` links transactions to cards with
  `ON DELETE SET NULL` so history survives card deletion. A composite index on
  `(user_id, is_default)` enforces fast single-default lookups.
- Additive, introspection-guarded Alembic migrations keep existing data safe.

## 4. Key technical decisions

| Decision | Rationale |
|----------|-----------|
| `pydantic-settings` config | Typed, validated, env-file aware; single source of truth |
| JSON structured logging | Machine-parseable logs for centralised log pipelines |
| `BaseRepository` / `BaseService` | One pattern for all CRUD; DRY; easy mocking |
| Redis in the stack | Rate limiting, caching, future job queues |
| ML deps in `[ml]` extra | Keeps the runtime image small; stack evolves independently |
| `pyproject.toml` canonical | Modern packaging; `requirements.txt` mirrors it for Docker |
| Docker Compose | Reproducible local/prod environment (Postgres 16, Redis 7, API) |

## 5. Roadmap

1. ✅ **Foundation** — structure, config, logging, DB schema, Docker
2. ✅ **Auth** — JWT + refresh tokens, RBAC, email verification, rate limits, audit log
3. ✅ **User module** — profile, avatar, preferences, notifications
4. ✅ **Transactions** — CRUD, categories, search/filter/sort
5. ✅ **CSV import** — upload, validate, parse, de-duplicate
6. ✅ **Dashboard** — summary, monthly analytics, category breakdown
7. ✅ **Credit score engine** — 300–850 score + risk explanation
8. ✅ **Recommendation engine** — AI advice + score improvement forecast
9. ✅ **ML pipeline** — feature engineering, training, evaluation, versioning (LightGBM/XGBoost/CatBoost/sklearn backends)
10. ✅ **Cards** — payment card linking, security actions (freeze/lock), AI card-health score + insights, card analytics
11. 🚧 **Tests, docs, deployment** — integration tests, quick-start guides, Docker image pinned to Python 3.13 with full ML stack

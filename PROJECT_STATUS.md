# TMLScore Project Status

> Audit natijalari — Faza 0 (Complete Project Audit). Sana: 2026-08-08.
> Faza 1 (STABILITY + LOANS DECISION + DOCS + CSV UI) yakuni bilan yangilangan.
> Faza 3 (Deep Explainability + Financial Health + Beta Polish) yakuni bilan yangilangan.
> Faza 2.1 (Financial Profile aggregate) va Faza 2.2 (Score UX + Profile UI) yakuni bilan yangilangan. Sana: 2026-08-09.
> Faza 5 (Islamic Finance Foundation — backend + SPA UI) yakuni bilan yangilangan. Sana: 2026-08-09.
> Phase 5 (Governance workflow — status machine + audit trail) yakuni bilan yangilangan. Sana: 2026-08-09.
> Phase 6 (Closed beta polish — banner/disclaimers, onboarding, empty-states, `/stats`, docs) yakuni bilan yangilangan. Sana: 2026-08-10.
> Phase 7 (Public-launch readiness — demo/passport flags, `/meta`, legal pages, prod `/docs` off) yakuni bilan yangilangan. Sana: 2026-08-10.
> Security hardening (prod token omission, rate-limit fail-closed, passport encryption at rest, docs drift) — 2026-08-13.
> Asos: faqat repozitoriyadagi real kod, migratsiyalar, jonli DB va test natijalari.
> Har bir holat kodga tekshirilib qo'yilgan — rejadagi taxminlar emas.

## 1. Executive Summary

TMLScore — FastAPI ustiga qurilgan, AI yordamida ishlaydigan shaxsiy moliya va
kredit-skorlash platformasi. Loyiha sog'lom holatda: qatlamli arxitektura (API →
Service → Repository → Model), to'liq auth moduli (JWT + refresh rotation +
RBAC + audit log + rate limit), kredit-ball qoida dvigateli (300–850), ML
pipeline (LightGBM/XGBoost/CatBoost/sklearn/scorecard), tranzaksiya moduli,
CSV/SMS import, dashboard, kartalar, byudjetlar, qarzlar, jamg'arma maqsadlari,
Approval Odds, eksport va Zakat kalkulyatori mavjud.

**Yakuniy holat: HEALTHY.** Test soni Faza 5 yakunida aniq raqam bilan
yangilangan (pastdagi bo'limga qarang), DB migratsiyalar
head holatda, Redis va PostgreSQL ishlayapti, jonli DB'da real ma'lumotlar bor
(4182 foydalanuvchi, 7857 tranzaksiya).

Asosiy kamchiliklar: (1) ba'zi backend modullarning (audit-log) frontendda UI
si yo'q, (2) `loans` jadvali uchun CRUD API yo'q — faqat eligibility
hisob-kitobi (PATH A qarori — ataylab), (3) Islamic Finance Foundation
po'devori tugadi (shariah rules, Zakat payment records, Murabaha/Ijara
kalkulyatorlari + draft shartnomalar, SPA UI) — lekin bu **illustrative/
ta'limiy**: jonli marketplace, real disbursement, bank approval yoki escrow
YO'Q, (4) Security Center UI (sessions/audit-log) va SHAP barcha modellar uchun ochiq — README Pre-Phase-5 yakunida kod bilan sinxronlandi.

## 2. Technology Stack

Faqat repozitoriyada tasdiqlangan texnologiyalar:

| Qatlam | Texnologiya | Versiya | Izoh |
|---|---|---|---|
| Til | Python | 3.13 (requires-python >=3.13) | `venv` — CPython 3.13 |
| Web framework | FastAPI | 0.138.2 | + uvicorn 0.49.0 |
| Validation | Pydantic / pydantic-settings | 2.13.4 / 2.14.2 | `app/core/config.py` |
| ORM / migratsiya | SQLAlchemy / Alembic | 2.0.51 / 1.18.5 | head: `n2o3p4q5r6s7` (passport NULLABLE + widened for encryption; prior `m1n2o3p4q5r6`) |
| DB | PostgreSQL | 16 (Docker) | Jonli: localhost:5432/tmlscore |
| Cache/rate-limit | Redis | 7 (Docker) | Jonli: ishlayapti (PING OK) |
| Auth | python-jose + pwdlib | 3.5.0 / 0.3.0 | JWT HS256 + Argon2 |
| ML | scikit-learn 1.9.0, lightgbm 4.7.0, catboost 1.2.10, xgboost 3.4.0, pandas 3.0.5, numpy 2.5.1 | | xgboost Docker'da `--no-deps` |
| Frontend | Vanilla JS SPA | — | Chart.js 4.4.1 (CDN) |
| Telegram bot | aiogram | 3.30.0 | Admin monitoring + drift alert |
| Scheduling | apscheduler | 3.11.0 | Drift tekshiruvi |
| Test | pytest 9.1.1 + httpx 0.28.1 | | TestClient |
| Container | Docker / docker-compose | — | Postgres 16 + Redis 7 + API |

**Yo'q (tasdiqlanmagan):** TypeScript, Tailwind, React/Next, LLM provayderlar,
SHAP. Model versioning DB'da `ml_models` orqali bor.

## 3. Current Architecture

Qatlamli Clean Architecture (ARCHITECTURE.md va `app/` tuzilishi bilan mos):

```
HTTP / REST
   ↓
API layer        app/api (24 router) + app/auth
   ↓
Service layer    app/services (28 servis)
   ↓
Repository layer app/repositories (16 repository)
   ↓
Data layer       app/models (21 model) + app/db + alembic/
   ↓
Infrastructure   PostgreSQL · Redis · Docker · Telegram bot
```

- AI/ML alohida qatlamda: `app/ai/` (features, train, predict, scorecard, woe,
  metrics, selection, drift).
- SPA static: `app/static/` (index.html + css + js), `/` orqali servis qilinadi.
- Telegram bot: `app/telegram_bot/` (admin-only handlerlar + drift monitor).
- Ilova `lifespan`'da botni start qiladi (`start_bot`), token bo'lmasa o'tkazib
  yuboradi.

Arxitektura izchil va toza. Asosiy oqimlar (tranzaksiya → score → tavsiya →
ML bashorat) bir-biriga ulangan.

## 4. Database Status

18 ta amaliy jadval + `alembic_version`. Migratsiya head: `n2o3p4q5r6s7`
(passport column widened for Fernet; previous public-launch head was
`m1n2o3p4q5r6` — passport NULLABLE).

| Jadval | Maqsad | Muhim maydonlar | Status |
|---|---|---|---|
| users | Foydalanuvchi | email, passport_number (unique), monthly_income, employment_status, role, is_active | ✅ |
| transactions | Kirim/chiqim | user_id, category_id (SET NULL), card_id (SET NULL), amount, transaction_type, currency, source, dedup_hash | ✅ 2 index (user_date, dedup partial unique) |
| categories | Kategoriyalar | name, category_type, is_system, user_id | ✅ unique(user_id,name) |
| credit_scores | Ball snapshottlari | score 300–850, risk_level, explanation, model_version, score_date | ✅ |
| loans | Kreditlar | loan_amount, interest_rate, loan_term_months, monthly_payment, remaining_balance, status, due_date | ⚠️ faqat model — CRUD API yo'q |
| recommendations | AI tavsiyalar | title, description, recommendation_type, priority, potential_impact, is_read/applied | ✅ |
| uploaded_files | CSV import metadatasi | filenames, file_path, status, total/imported/error_rows | ✅ |
| audit_logs | Xavfsizlik trail | action, ip_address, user_agent, details JSON | ✅ |
| sessions | Login sessiyalar | user_id, refresh_token_id, ip, expires_at, revoked_at | ✅ |
| refresh_tokens | Refresh tokenlar | token_hash (SHA-256, unique), expires_at, revoked_at, replaced_by | ✅ |
| ai_predictions | ML bashoratlar | prediction (good/attention), confidence, model_version | ✅ |
| user_preferences | 1:1 sozlamalar | currency, language, theme, notifications, score_change_alerts | ✅ unique(user_id) |
| notifications | In-app xabarlar | type, title, body, is_read, read_at | ✅ |
| ml_models | Model registry | version (unique), model_type, artifact_path, features, metrics | ✅ append-only |
| debts | Qarzlar | direction, counterparty, amount, remaining, due_date, status | ✅ index(user_id,status) |
| savings_goals | Jamg'arma maqsadlari | title, target/current_amount, monthly_target, deadline, status | ✅ index(user_id,status) |
| payment_cards | Kartalar | last4 (PAN saqlanmaydi!), masked_number, network, status, limits, is_default | ✅ index(user_id,is_default) |
| budgets | Byudjetlar | category_id (NULL=umumiy), monthly_limit, alert_threshold_pct, is_active | ✅ index(user_id,category_id) |

Dublikat/ustma-ust modellar: jiddiy yo'q. `loans` jadvali "dormant" — Eligibility
hisob-kitobi uni o'qiydi, lekin uni yaratadigan yo'l yo'q. `transactions.category`
(denormalized legacy label) `category_id` bilan parallel saqlanadi — ataylab.

## 5. API Status

~105 endpoint, 18 router + auth. Barchasi Bearer auth talab qiladi (register,
login, verify-email, forgot/reset, health, static bundan mustasno). Admin-only:
`/users` CRUD, `/auth/admin/users`, `/ml/train`, `/ml/models`, `/ml/drift`.

**Ishlayotgan (to'liq) modullar:**
- Auth: register/login/refresh-rotation/logout/logout-all/me/forgot/reset/verify-email
- Profile: me PATCH/DELETE, change-password, avatar, preferences GET/PUT
- Notifications: list, unread-count, read-one/all, delete-one/all
- Categories: CRUD (system read-only, ownership scoped)
- Transactions: CRUD, summary, search/filter/sort/pagination
- Cards: CRUD, freeze/unlock/lock, adopt, analytics, transactions, send-notifications
- CSV import: upload, history, template
- Dashboard: summary, monthly, categories
- Credit scores: recalculate, me, history, factors, simulate
- Recommendations: generate, list, get, patch, score-forecast
- Debts: CRUD, summary, pay
- Savings goals: CRUD, summary, contribute
- SMS: parse-preview, parse (dedup bilan tranzaksiyaga aylantiradi)
- Zakat: calculate
- Budgets: CRUD, summary, check-alerts
- Loans: eligibility (Approval Odds)
- Exports: transactions.csv, score-history.csv, report.html (BOM'li CSV, PDF)
- ML: train (admin), models list/get (admin), predict, predictions, drift (admin)

**Eskirgan matn:** ~~`index.html` CSV import manzili (`POST /transactions/csv/import`)~~
— Faza 1 da tozalandi (real: `POST /imports/csv`).

**Bo'shliqlar:** `loans` CRUD yo'q (PATH A); Security Center **SPA UI**
(sessions/audit-log ekranlari) hali yo'q — lekin sessions/audit **API** +
`tests/integration/test_security_center.py` mavjud. CSV import frontend UI
Faza 1 da qo'shilgan.

## 6. Authentication & Security

| Mavzu | Holat | Izoh |
|---|---|---|
| Access token | ✅ | JWT HS256, 30 daqiqa |
| Refresh token | ✅ | 30 kun, SHA-256 hash saqlanadi, rotation + replaced_by, logout-all |
| Parol hashing | ✅ | Argon2 (`pwdlib.recommended`) |
| RBAC | ✅ | `require_roles("admin")`, role user/admin |
| Email verification | ✅ | Service token + verify-email endpoint |
| Password reset | ✅ | Token, barcha sessiyalarni revoke qiladi |
| Rate limiting | ✅ | Redis fixed-window; login IP/email, register, forgot; fail-open (dev) / fail-closed 503 (prod) |
| Audit log | ✅ | register/login/refresh/logout/password + IP/UA |
| CORS | ✅ | Faqat `CORS_ORIGINS` originlar |
| Upload xavfsizligi | ✅ | Avatar (JPEG/PNG/WebP, size-limit), CSV fayl tekshiruvi |
| `.env` xavfsizligi | ✅ | `.env` `.gitignore`'da |
| PAN xavfsizligi | ✅ | Faqat last4/masked saqlanadi |

**Xavf/cheklovlar:**
- `forgot-password` / `register` service tokenlari **faqat development**da
  JSON da qaytariladi; `APP_ENV=production` da o'tkazib yuboriladi (email
  delivery hali kelajak ishi).
- Rate limit: production da Redis/store xatosida **fail-closed** (HTTP 503);
  dev/test da fail-open (ataylab).
- Non-auth endpointlar uchun rate limit yo'q.
- Passport at-rest encryption (`PII_ENCRYPTION_KEY` / `enc:v1:`) — unique index
  ciphertext bo'yicha; deterministic lookup follow-up. `COLLECT_PASSPORT=false`
  prod default.
- birth_date, phone PII; GDPR/privasiya siyosati hujjati draft (`/privacy`).

## 7. ML / Scoring Status

**1) Qoida dvigateli (rule-v1)** — `app/services/credit_score_service.py`
- 7 omil: income_stability .23, savings_discipline .19, payment_discipline .15,
  data_depth .13, account_maturity .10, profile_reliability .10, savings_goals .10
- 300–850 ball; risk bandlari: low ≥720, medium ≥660, high ≥580, very_high <580
- `evaluate()` sof (DB'siz, unit-testlangan); `compute_metrics()` DB dan oladi
- Ball o'zgarishi ≥5 ball bo'lsa in-app notification (preferensiyaga qarab)
- Faktor breakdown + "what-if" simulyator endpointlari bor

**2) Feature engineering** — `app/ai/features.py`
- 13 ta tartiblangan feature, qoida dvigatelining metrikalaridan olinadi
- `FEATURE_NAMES` pozitsion — qayta tartiblash retrain talab qiladi

**3) Training** — `app/ai/train.py`
- 5 backend: lightgbm, xgboost, catboost, gradient_boosting, scorecard_lr
- Surrogate label: rule-engine "low risk" (score ≥720) → 1, aks holda 0
- ≥10 labelable user talab; append-only versiyalar `ml-vN`
- Metrics: accuracy, precision, recall, F1, ROC-AUC, decile table, KS,
  probability distribution, VIF, feature importances

**4) Scorecard** — `app/ai/scorecard.py` + `woe.py`
- WOE binning + logistic regression, PDO=20 scale → 300–850
- `scorecard_points()` — har bir feature uchun ball hissasi ("why this score")

**5) Prediction** — `app/ai/predict.py`
- `ai_predictions` ga saqlanadi; threshold 0.5 → good/attention
- `scorecard_explanation_for_user` — scorecard model uchun breakdown + uzcha label

**6) Drift** — `app/ai/drift.py`
- PSI hisobi, status good/monitor/action; Telegram bot orqali adminlarga alert

**Jonli holat:** DB'da 1 ta `ml_models` yozuvi; `ml_artifacts/` da 3 ta
(`ml-v1`, `ml-v2`, `ml-v3` directorilar) — 2 tasi registry'da yo'q (orphan).
Real default/repayment ma'lumotlari yo'q — hamma label surrogate. Kutilgan holat.

## 8. Financial Features

| Xususiyat | Holat | Izoh |
|---|---|---|
| Kirim/Chiqim/Tranzaksiyalar | ✅ IMPLEMENTED | CRUD, summary, filter/sort/pagination |
| Kategoriyalar | ✅ IMPLEMENTED | 15 system kategoriya seed qilingan |
| Qarzlar (Debt) | ✅ IMPLEMENTED | borrowed/lent, pay, summary, overdue |
| Jamg'arma maqsadlari | ✅ IMPLEMENTED | Credit Builder, contribute, progress |
| To'lov xulq-atvori | ⚠️ PARTIAL | Faqat `payment_discipline` (negative-month ratio); real to'lov tarixi yo'q |
| Cash flow | ✅ IMPLEMENTED | dashboard summary/monthly/categories |
| Moliyaviy salomatlik | ✅ IMPLEMENTED | karta health score (0–100) + score factorlar |
| Kredit risk | ✅ IMPLEMENTED | rule engine + ML surrogate + risk_level |
| CSV import | ✅ IMPLEMENTED | backend + Faza 1 frontend UI (upload/tarix/shablon) |
| SMS parsing | ✅ IMPLEMENTED | Uzcard/Humo/Click/Payme, preview+parse |
| Byudjet + alertlar | ✅ IMPLEMENTED | oylik progress, 80% threshold, dedup alertlar |
| Approval Odds (loans) | ✅ IMPLEMENTED | 4 omil: score, DTI, income, data depth |
| Eksport | ✅ IMPLEMENTED | CSV (BOM) + HTML report (print/PDF) |
| Net worth balansi | ✅ IMPLEMENTED | `GET /net-worth` + dashboard (Faza 1) |
| Kredit kalkulyator | ❌ MISSING | Roadmap 1.4 — kodda yo'q |
| Loans CRUD | ❌ MISSING (PATH A) | `loans` jadvali bor, conventional CRUD ochilmaydi |

## 9. Islamic Finance Status

Faza 5 — Islamic Finance Foundation **backend + SPA UI** (2026-08-09) yakunlandi.
Barcha API'lar mavjud `app/api/islamic.py` + `app/api/zakat.py` dan, servislar
`app/services/shariah_rules.py` / `app/services/islamic_service.py` dan qayta
ishlatiladi (duplikat yo'q).

| Xususiyat | Holat | Izoh |
|---|---|---|
| Shariah-compliance tekshiruvi | ✅ IMPLEMENTED | `shariah_rules.classify/riba/haram_spend/compliance_score` + `GET /islamic/shariah-status` (compliance_score, label, riba_exposure, haram stats, zakat summary) |
| Zakat kalkulyatori | ✅ IMPLEMENTED | 2.5% net_assets, nisab 85g oltin, gold_price UZS/gram; `GET /zakat/calculate` |
| Zakat payment records | ✅ IMPLEMENTED | `ZakatPayment` modeli + `/zakat/records` (POST/GET) + `/zakat/annual` (due/paid/remaining, kambag'al ulushi); SPA'da hisob + yillik jamlama + to'lash |
| Halal mahsulotlar katalogi | ✅ IMPLEMENTED | `GET /islamic/products` — halal aktivlar (draft/active); SPA'da ro'yxat + status pillalari |
| Murabaha (cost + ustama, foizsiz) | ✅ IMPLEMENTED (illustrative) | quote kalkulyatori (`GET /islamic/murabaha/calculator`) + draft shartnoma (`GET/POST /islamic/contracts`); SPA'da "Ustama (profit)" — foiz emas |
| Ijara (rent-to-own) | ✅ IMPLEMENTED (illustrative) | quote (`GET /islamic/ijara/calculator`) + draft shartnoma; SPA'da ijara jadvali; **buyout (iqtina') hali yo'q** |
| Governance workflow (ichki review) | ✅ IMPLEMENTED (simulyatsiya) | status machine `draft → submitted → under_review → approved_sim \| rejected` (+ `cancelled`); user submit/cancel (o'z shartnomasi), admin review queue + transition (reject izohi majburiy); har o'tishda immutable `audit_logs`; `approved_sim` faqat **simulyatsiya** — bank/fatvo/funding emas |
| Musharakah / Mudarabah | ❌ MISSING | Faza 6.3 ochiq — hali yozilmagan |
| Sukuk / purification | ❌ MISSING | Keyingi bosqich |
| Halal/Riba-free yorliqlash (tranzaksiya/karta) | ⚠️ Cheklangan | Katalog va qaror kartalarida `is_halal` ko'rinadi; tranzaksiya/kartalarda individual yorliq yo'q |

Eslatma (PATH A): `loans.interest_rate` an'anaviy foizli kredit modeli — `loans`
CRUD Islamic mahsulot sifatida ochilmaydi (ataylab). Murabaha/Ijara
hisob-kitoblari **illustrative / ta'limiy**: bank tasdig'i (approval), real
disbursement, escrow va marketplace YO'Q — UI har bir kalkulyatorda buni
ko'rsatadi.

## 10. Frontend Status

Vanilla JS SPA (Chart.js 4.4.1 CDN). `index.html`, `app.js`, `style.css`
(loyiha davomida kattalashib bormoqda). 15 ta view: dashboard, score,
transactions, cards, budgets, loans, debts, savings, sms, zakat, islamic,
recommendations, ml, profile + auth view.

- i18n: uz / ru / en (`LANG_LS`)
- Tema: light/dark toggle (orange `#F5A300`)
- Dashboard: ball gauge, monthly/category chartlar, mini-tranzaksiyalar
- Score: gauge + risk + tarix trend chart (Ball tarixi) + delta ro'yxati + faktor breakdown + what-if simulyator + bashorat (label: "taxminiy — kafolat emas")
- Notification bell: badge + dropdown + read-all
- Byudjet: summary + ro'yxat + modal + alert check
- Approval Odds: gauge + factorlar + sabablar + keyingi qadamlar
- Eksport tugmalari: score CSV, hisobot PDF, transactions CSV
- Karta: health score, freeze/lock, adopt, analytics, settings modal
- Islamic Finance: shariah status kartasi (compliance score, riba ta'siri, haram
  stats), zakat (hisob + yillik jamlama + to'lash), halal katalog (draft/active),
  Murabaha/Ijara kalkulyatorlari ("Ustama (profit)", installment jadvali) + draft
  shartnoma saqlash; barcha kalkulyatorlarda ta'limiy disclaimerlar

**Backend↔Frontend ulanish:**
- ✅ Ulangan: auth, profil, skor, tranzaksiyalar, kartalar, byudjet, qarzlar,
  jamg'arma, SMS, zakat, tavsiyalar, ML (predict), notification, eksport, loans,
  islamic (shariah-status, catalog, quotes, contracts)
- ⚠️ UI si yo'q: ML train/model registry/drift (admin), Security Center SPA
  (sessions/audit-log ekranlari) — API + integration testlar bor
- ✅ CSV import + import tarixi UI — Faza 1 da qo'shilgan

**Frontend nuqsonlari (tarixiy — Faza 1 da yopilgan):**
- ~~`loadSMS` duplikati~~ — birlashtirildi (Faza 1)
- ~~eskirgan CSV import manzili matni~~ — tozalandi (Faza 1)

## 11. Testing Status

Haqiqiy ishga tushirilgan natija (`venv\Scripts\python.exe -m pytest`):

- **Total: 480** | **Passed: 480** | **Failed: 0** | **Skipped: 0** | **Errors: 0**
  (Phase 7, 2026-08-10, jonli PG). Security-hardening (2026-08-13) qo'shimcha
  unit testlar: token omission, rate-limit fail-closed, PII Fernet, ML cleanup
  loop — unit (integration'siz) **364 passed / 2 skipped**.
- Vaqt: ~750 soniya (0:12:29) — Phase 7 (Public-launch readiness) yakuni, 2026-08-10
- 22 unit test fayli + 11 integration test fayli
- Qamrov: auth flow, jwt, security, credit score engine, score breakdown,
  score alerts, recommendation engine, ML (features, metrics, selection, woe,
  scorecard, artifact paths), budget, card, debt, savings, loan, export, sms,
  zakat, shariah rules, islamic service, static frontend (islamic view id'lari,
  murabaha "profit" yorlig'i, disclaimers, quick-link) + barcha modul
  integration testlari
- Faza 5 qo'shimchasi: 420 → **425 passed** (+5 static frontend testi)
- Pre-Phase-5 yopilish (2026-08-09): 425 → **427 passed** (+1 static forecast disclaimer, +1 shariah-candidate loan service)
- Phase 5 (Governance workflow, 2026-08-09): 427 → **451 passed** (+16 unit `test_contract_governance.py`, +6 integration `test_islamic_governance_module.py`, +2 static frontend)
- Phase 6 (Closed beta polish, 2026-08-10): 451 → **462 passed** (+6 static frontend banner/onboarding DOM + JS hook'lar, +5 `tests/test_seed_demo.py` kelajak-sanali ma'lumot bermaslik + realism)
- Phase 7 (Public-launch readiness, 2026-08-10): 462 → **480 passed** (0:12:29): +14 unit `tests/test_public_launch.py` (`/meta`/legal/docs/drift/seed-guard/migratsiya), +3 static frontend Phase 7 DOM id'lar + JS hook'lar + cache-bust, +1 integration `COLLECT_PASSPORT=false` register
- Coverage o'lchovi yo'q (pytest-cov sozlanmagan)
- 252 warning (asosan pydantic `model_*` protected-namespace + joblib/numpy
  deprecation) — jiddiy emas

## 12. Docker / Deployment Status

- `Dockerfile`: python:3.13-slim, pinlangan deps, xgboost `--no-deps` (nvidia
  wheel muammosini yechish), `libgomp1` (lightgbm/xgboost), HEALTHCHECK curl,
  CMD `alembic upgrade head && uvicorn`
- `docker-compose.yml`: db (Postgres 16, healthcheck), redis (Redis 7,
  healthcheck), api (depends_on healthy, uploads + ml_artifacts volume'lar)
- Migratsiyalar container startida avtomatik ishlaydi
- **Lokal ish muhtiti tasdiqlandi:** DB head da, Redis PING OK, 299 test o'tadi (Faza 1)
- Docker build bu muhitda ishga tushirib tekshirilmadi (faqat fayllar tahlili)
- Qayd: README "Python 3.14 target in Docker" deydi, Dockerfile esa 3.13 — README xatosi

## 13. Technical Debt

| Daraja | Muammo |
|---|---|
| ~~HIGH~~ ✅ | `loans` jadvali dormant — **PATH A qarori** (Faza 1): CRUD o'rniga faqat financing-readiness; halal mahsulotlar (Murabaha/Ijara) keyingi fazalarda |
| ~~HIGH~~ ✅ | README yangilandi (Faza 1): budgets/loans/exports/debts/savings/sms/zakat/net-worth endpointlari, test soni 299, Docker 3.13-slim |
| ~~MEDIUM~~ ✅ | CSV import frontend UI qo'shildi (Faza 1): file-input + natija/tarix paneli + shablon |
| **MEDIUM** | Orphan ML artifacts: ops `python scripts/cleanup_ml_artifacts.py` (dry-run) keyin `--delete`; `ml_artifacts/` gitignore'da (faqat `.gitkeep`) |
| **MEDIUM** | Telegram bot TODO: `/stats` bajarildi (Phase 6, real DB count'lar); `drift.py` alert tarixi DB dan — hali ochiq |
| ~~LOW~~ ✅ | `loadSMS` duplikati va eskirgan CSV matni tozalandi (Faza 1) |
| **LOW** | Pydantic `model_*` warninglari, joblib/numpy deprecation (cosmetic) |
| **LOW** | Coverage hisoboti yo'q |

## 14. Critical Problems

Jiddiy "buzilgan" narsa topilmadi — asosiy tizim ishlaydi. Strategik muammolar:

1. **Shariah/halal moliyaviy mahsulot modeli yo'q** — loyiha "ethical/Shariah-
   conscious financing" yo'nalishida, lekin `loans.interest_rate` an'anaviy riba
   modeliga asoslangan; Murabaha/Ijara uchun na model, na API bor.
2. **Real to'lov/default ma'lumotlari yo'q** — ML model "surrogate" bo'lib
   qoladi; bank hamkorlik yoki yangi data manbai talab qilinadi.
3. ~~**CSV import UI'siz qolgan**~~ — Faza 1 da UI qo'shildi (file-input +
   natija/tarix paneli + shablon yuklab olish).

## 15. Missing Features

1. ✅ **Net worth balansi** — Faza 1 da qo'shildi (`GET /net-worth` + dashboard
   stat; aktiv = tranzaksiya balansi + jamg'arma, passiv = qarzlar; testlar bilan)
2. **Kredit kalkulyator + ta'lim** (hali yo'q)
3. **Loans CRUD + to'lov jadvali** — **PATH A qarori**: an'anaviy (riba) kredit
   CRUD rejalamaydi; halal moliyalashtirish (Murabaha/Ijara) keyingi fazalarda
4. **AI avto-kategorizatsiya**
5. **Security Center / faollik monitoringi** — qisman: SECRET_KEY guard +
   security headers + `docs/SECURITY.md` (Faza 1); sessions/audit-log UI hali yo'q
6. **Telegram Mini App** (faqat admin bot bor)
7. **Ovozli kiritish / chek OCR / fiskal QR**
8. **Karta sinxronizatsiyasi** (bank API hamkorligi)
9. **Marketplace**
10. **Murabaha / Ijara / Shariah-compliance / Sukuk / purification**
11. **Credit Builder yo'l xaritasi**

## 16. Recommended Development Order

Faza 0 va Faza 1 yakuniga ko'ra (haqiqiy auditga asoslangan):

**Faza 0 (2026-08-08 — BAJARILDI):**
1. ✅ Uncommitted ish **commit** qilindi (`abd13bc`): budgets, loans/eligibility,
   exports, score alerts + 44 test.
2. ✅ README yangilandi (endpoint jadvali, test soni, Docker versiyasi).
3. ✅ CSV import + import tarixi frontend UI.
4. ✅ `loadSMS` duplikati va eskirgan CSV matni tozalandi.

**Faza 1 — "STABILITY + LOANS DECISION + DOCS + CSV UI" (2026-08-08 — BAJARILDI):**
- ✅ **Loans qarori (PATH A)**: an'anaviy (riba) kredit CRUD YO'Q; `loans` dormant
  holda, eligibility "financing readiness" sifatida; halal mahsulotlar keyin.
- ✅ **Net worth balansi** (`GET /net-worth` + dashboard) — aktiv (balans+jamg'arma)
  − passiv (qarzlar); testlar bilan.
- ✅ **Security hardening (yengil)**: production SECRET_KEY guard, security headers
  middleware, `docs/SECURITY.md`.
- ✅ **README + hujjatlar** — haqiqiy holatga moslandi.

**Keyingi (Faza 1.5 / 2):**
- Kredit kalkulyator + ta'lim, Security Center UI (sessions/audit-log)
- ML registry orphan-artifact tozalash + `/ml/drift` UI (admin)
- Financial Profile + TML Financial Score yaxlitlash

**Faza 2 — "Islamic Finance Foundation":**
- Shariah-compliance konsepti (Shariah omilini score modeliga qo'shish)
- Murabaha modeli (markup, xarajat tarkibi, jadval) — `loans` jadvalini
  kengaytirish yoki yangi `financing_contracts` jadvali
- Ijara (ijara + iqtina'), Musharakah/Mudarabah hisoblash modullari
- Halal/Riba-free yorliqlash va filtrlash

**Faza 3 — "Ekosistema":**
- Telegram Mini App, avto-kategorizatsiya, OCR/QR import, karta sinxron,
  marketplace

(To'liq tartib va mustaqillik tahlili ROADMAP.md da.)

## 17. Phase 1 Progress (2026-08-08)

Faza 1 — **STABILITY + LOANS DECISION + DOCS + CSV UI** — yakunlandi.

| Band | Natija |
|---|---|
| Git / uncommitted ish | Commit `abd13bc`: budgets, exports, loans/eligibility, score alerts + 44 test |
| README | Endpoint jadvaliga budgets/debts/savings/sms/zakat/loans/net-worth/exports; test soni 299; Docker 3.13-slim; SECRET_KEY ogohlantirishi; Islamic scope qaydi |
| **Loans qarori** | **PATH A**: `loans.interest_rate` riba-modeli bo'lgani uchun an'anaviy kredit CRUD **expose qilinmaydi**; `loans` dormant, `GET /loans/eligibility` faqat financing-readiness; model/API docstring'larida hujjatlashtirildi; halal mahsulotlar Faza 5 (Murabaha) da |
| Net worth | Yangi `app/services/net_worth_service.py` + `GET /net-worth` + dashboard stat; aktiv = tranzaksiya balansi + jamg'arma; passiv = qarzlar (payable); net = aktiv − passiv (manfiy ham rostiy xabar qilinadi); bo'sh user va data'li user testlari |
| Security | Production'da placeholder/qisqa `SECRET_KEY` **rad etiladi** (`APP_ENV=production`); `SecurityHeadersMiddleware` — nosniff, X-Frame-Options DENY, Referrer-Policy, HSTS (HTTPS/production); `docs/SECURITY.md` yaratildi (secrets, PII/passport polisi, headers, production checklist) |
| CSV import UI | Tranzaksiyalar view'ida file-input + upload tugmasi + natija (total/imported/duplicate/error + per-row errors) + import tarixi paneli + shablon yuklab olish; eskirgan matn (`/transactions/csv/import`) to'zaldi; `loadSMS` duplikati birlashtirildi |
| Tests | 280 → **299 passed** (0 failed / 0 errors): net-worth service (5), security (7), net-worth integration (3), static frontend (4) |

**Remaining risks (Faza 1 yakunida):**
1. `loans` jadvali hali ham "eski riba modeli" — hech qanday kredit mahsulot
   yo'q; strategik yo'nalish (halal) uchun bosim oshmoqda → Faza 4–5 rejada.
2. ~~Passport PII ochiq matnda~~ — Fernet at-rest encryption + `PII_ENCRYPTION_KEY` (prod majburiy); uniqueness follow-up.
3. ML orphan-artifacts va Telegram bot `drift.py` alert-tarixi TODO'lari ochiq (MEDIUM).
4. Frontend E2E brauzer testi (Playwright/Puppeteer) hali avtomatlashtirilmagan.

## 18. Phase 3 Progress (2026-08-08)

Faza 3 — **Deep Score Explainability + Financial Health + Beta Polish** —
yakunlandi. **Islamic financing mahsulotlari ishga tushirilmadi** (faqat
shaffoflik xususiyatlari).

| Band | Natija |
|---|---|
| Deep explainability | `GET /credit-scores/factors` endi `summary` (uz/ru/en — template, LLM emas), `weakest_to_strongest` (kuchsizdan kuchliga) va `checklist` (faqat fair/poor faktorlar, eng katta imkoniyat bo'yicha tartiblangan) qaytaradi; SPA'da "Nima qilish kerak?" checklist kartasi, faktorlar reytingi, ball-tarixi delta ro'yxati va score-meta'da summary paragrafi |
| Financial health | Yangi `app/services/financial_health_service.py` (sof `assess_health()` + DB wrapper) + `GET /financial-health` (auth + `?lang=uz|ru|en`) + "Moliyaviy salomatlik" view — 5 ustun: likvidlik (3-oy sof oqim), qarz yuki (affordability DTI bandlari), tejamkorlik (real savings rate), ball holati (rule-v1 band), ma'lumot sifati (6 oy / 30+ txn); umumiy 0–100 skor + halol summary; har bir ustunda "Ko'rish" tugmasi tegishli view'ga olib boradi |
| Tavsiyalar UX | Tavsiyalar bo'sh holati endi foydalanuvchini avval ball hisoblashga yo'naltiradi (tavsiyalar ballga asoslanadi) |
| ML orphan cleanup | `scripts/cleanup_ml_artifacts.py` (dry-run hisobot + `--delete`); faqat `ml-v<N>` orphan dir'lar, ro'yxatdagi versiya hech qachon o'chirilmaydi; jonli holat: ml-v1 registered+on-disk, ml-v2/ml-v3 orphan; Pydantic `model_`/`model_type` namespace ogohlantirishlari tozalandi (`protected_namespaces=()`) — `-W error::UserWarning` da toza import |
| Scale fix | Ball darajalari matni 300–900 → **300–850** (dvigatel FICO-like 300–850); SCORE_BANDS ham 850 max |
| Recent transactions tartibi | "So'nggi tranzaksiyalar" mini-kartasi va to'liq Tranzaksiyalar ro'yxati endi **xronologik (eng eski → eng yangi)** ko'rsatiladi — eng yangi tranzaksiya ro'yxatning **oxirida** (bank ko'chirma uslubi). API baribir newest-first qaytaradi; `txnChronological()` helper'i UI'da aylantiradi, mini-karta oxirgi 5 tasini oladi. Ildiz sabab: eski seed `_rand_date` kelajak sanalar yozgan — `scripts/fix_future_transactions.py` (dry-run + `--apply`) jonli DB'da **1294 ta kelajak sanali** tranzaksiyani o'tmishga surdi (dedup_hash qayta hisoblandi); seed hozir `now.day` bilan cheklangan, yangi kelajak sanalar generatsiyalanmaydi |
| Tests | 319 → **343 passed** (+24): `tests/test_score_explain.py` (10), `tests/test_financial_health_service.py` (9), `tests/integration/test_financial_health_module.py` (4, live PG), static frontend (health view + explainability DOM id'lar + tranzaksiyalar tartibi helper) |

**Ochiq (Faza 3.1 / keyingi):**
1. 3.1 "Why this score" barcha ML model tiplari uchun (SHAP/permutation) — faqat
   scorecard_lr + rule-v1 faktorlar.
2. ✅ 3.3 Shariah-ready qismi — bajarildi (2026-08-09): `/loans/eligibility`
   payloadida `is_halal_candidate` + `halal_note` (axborot uchun, fatvo emas).
3. Telegram bot DB TODO'lari va frontend E2E avtomatizatsiyasi.

## 19. Phase 2.1 Progress (2026-08-08)

Faza 2.1 — **Financial Profile aggregate** — yakunlandi. `financial_profiles`
jadvali yaratilmadi: profil har bir so'rovda mavjud servislardan (compute_metrics,
net_worth, DebtRepository, zakat) **jonli yig'iladi** — sinxrondan chiqib
qolmaydigan yagona snapshot.

| Band | Natija |
|---|---|
| Service | `app/services/financial_profile_service.py` (+227): sof `compose_financial_profile()` (DBsiz unit-testlanadi) + `compute_financial_profile()` (ma'lumot yig'uvchi wrapper); DTI bandlari affordability chegaralari bilan sinxron; `_DTI_STATUS_LABELS` / `_RIBA_NOTES` uz/ru/en |
| API | `GET /financial-profile?lang=uz\|ru\|en` (auth) — `app/api/financial_profile.py`; `score` blokida rule-v1 snapshot (score, risk_level, model_version) |
| Schema | `app/schemas/financial_profile.py` (+116): income (basis/volatility/coverage), expenses, debt (annual_dti + status), savings, net_worth, payment_discipline, data_depth, islamic_factors (zakat + riba_exposure), score |
| Tests | 13 unit (`tests/test_financial_profile_service.py`) + 4 integration (`tests/integration/test_financial_profile_module.py`, live PG: fresh user, 3-oy "observed" basis, lang switch, Decimal-as-string) |
| Total | 343 → **391 passed** (0 failed / 0 errors) |

## 20. Phase 2.2 Progress (2026-08-09)

Faza 2.2 — **TML Score product ko'rinishi + Financial Profile UI** — yakunlandi.
Qoidaviy rule-v1 (300–850) asosiy ball bo'lib qoladi; ML faqat ikkinchi darajali
readout. Financial Profile endi SPA'da to'liq view'ga ega.

| Band | Natija |
|---|---|
| Score taqdimoti | Composable faktorlar allaqachon `GET /credit-scores/factors` da mavjud (summary + checklist + weakest_to_strongest) — ularga tegilmaydi; SPA score view'ga **ML ikkinchi darajali karta** qo'shildi (`loadScoreMLSecondary`): `POST /ml/predict` → good/attention + confidence; model o'qitilmagan bo'lsa karta ko'rinmaydi (xato emas); rule-v1 ga hech qanday o'zgartirish kiritilmadi (dokumentlangan bug bo'lmasa) |
| "Why this score" | Phase 3 `renderScoreChange` (change-box) + faktor checklist re-use qilinadi — yangi duplikat yozilmadi; ML scorecard_points (`renderPrediction`) ham re-use qilinadi |
| Profile UI | Yangi "Moliyaviy profil" view (`view-financial-profile`): nav item + `VIEW_LOADERS`; `loadFinancialProfile()` → `GET /financial-profile?lang=uz|ru|en`; kartalar: daromad (basis/volatility/coverage), DTI bandlari + pill, net worth (manfiy qizil), jamg'arma, to'lov intizomi, ma'lumot chuqurligi, islomiy omillar ("axborot uchun" — mahsulot taklifi EMAS); score snapshot chip + "Batafsil" havolasi; loading/empty/error holatlari |
| Decimal-as-string | Frontend `fmtMoney`/`fmtPct` Number() orqali ishlaydi — Decimal string qiymatlar xuddi money formatting kabi; unit-integration testida tasdiqlangan |
| Quick-links | Score view'da → Profil/Salomatlik/Tavsiyalar; Profil view'da → Ball/Salomatlik/Hisobot; `init()` da global `[data-goto]` wiring |
| lang | I18N_TITLES'ga uz/ru/en `financial-profile`; API'ga `CURRENT_LANG` uzatiladi (uz/ru/en) |
| CSS | `.fp-head`, `.fp-score-chip`, `.fp-quicklinks`, `.fp-nw.pos/.neg`, `.fp-note`, `.ml-secondary-*` (light/dark) |
| Tests | Static frontend +4 (`tests/test_static_frontend.py`): profile view DOM id'lari, "informational not offer" matni, ML secondary readout, quick-links; `node --check` — JS sintaksisi toza |
| Total | 391 → **395 passed** (0 failed / 0 errors) — to'liq `pytest -q` yugurishida (11:06 daqiqa, shu jumladan jonli PG integration testlari) |

### 20.1 Phase 2.3–2.4 yopilishi (2026-08-09, Pre-Phase-5)

| Band | Holat | Natija |
|---|---|---|
| 2.3 Score trend + proyeksiya | ✅ DONE | UI'da allaqachon `chart-history` chiziqli trend (sana + ball), `history-list` har bir o'lchovda oldingisiga nisbatan delta, `score-trend-note` trend izohi; proyeksiya — mavjud `GET /recommendations/score-forecast` re-use qilinadi (yangi API yozilmadi); label: **"taxminiy / illustrative — aniq kafolat emas"**; uydirma faktor-sabablar yo'q |
| 2.4 Real data manbasi | 📄 STRATEGY ONLY | Kod YO'Q — strategiya hujjatlashtirildi: hozir CSV/SMS/manual; kelajakda bank API / open-banking / TPS (kredit byuro) hamkorligi orqali tranzaksiya manbaini kengaytirish; soft-pull skoring Faza 8 B2B API ga tayyorgarlik. Xavflar: foydalanuvchi roziligi, OAuth, PII siyosati |

### 20.2 Phase 5 — Governance workflow (2026-08-09)

Ichki (simulyatsiya qilingan) ko'rib chiqish jarayoni — **bank qarori, fatvo yoki
moliyalashtirish EMAS**. PATH A buzilmadi, marketplace/money movement boshlamadi.

| Band | Holat | Natija |
|---|---|---|
| Status machine | ✅ DONE | `draft → submitted → under_review → approved_sim \| rejected` (+ `cancelled` faqat draft/submitted'dan). `CONTRACT_TRANSITIONS` `app/services/islamic_service.py`'da yagona manba; noqonuniy o'tish 400. `updated_at`, `reviewer_id`, `review_note` — migratsiya `a7b8c9d0e1f2` |
| API | ✅ DONE | User: `GET /islamic/contracts/{id}`, `POST .../submit`, `POST .../cancel`, `GET .../history` (faqat o'z shartnomasi; begona → 404). Admin: `GET /islamic/admin/contracts?status=` (review queue), `POST /islamic/admin/contracts/{id}/transition` (`under_review \| approved_sim \| rejected`; reject izohi majburiy → aks holda 400). RBAC `require_roles("admin")`; disclaimer `FinancingContractRead.disclaimer` + docstring |
| Audit | ✅ DONE | Har o'tishda immutable `audit_logs` yozuvi: `entity_type='financing_contract'`, action `contract_submit/cancel/under_review/approve_sim/reject`, details `{contract_id, from_status, to_status, note}`; `GET .../history` yangidan eskiga. Mavjud audit log re-used — yangi jadval yozilmadi |
| UI | ✅ DONE | SPA: `#governance-banner` (\"bank qarori, fatvo yoki moliyalashtirish (funding) emas\"), status pill'lari (`pill/pill-warn/pill-ok/pill-bad`), rolga qarab tugmalar (user: submit/cancel; admin: review queue + approve/reject), reject uchun prompt (izoh majburiy), har shartnomada \"Tarix\" paneli, admin status filtri |
| Tests | ✅ DONE | 427 → **451 passed / 0 failed** (to'liq `pytest -q`, jonli PG bilan): +16 unit `tests/test_contract_governance.py` (legal/illegal o'tishlar, RBAC, ownership, reject-notesiz fail, audit yozuvlari), +6 integration `tests/integration/test_islamic_governance_module.py` (user journey, admin review, isolation, reject-notesiz 400, audit), +2 static frontend (banner/filter DOM + JS hook'lar) |
| Docs | ✅ DONE | ROADMAP (5.2→DONE, 5.4 governance, yo'nalish xaritasi, test soni), `docs/islamic-finance-foundation.md` (governance states diagram + limitations), README (yangi endpoint qatorlari) |
| Limitat. | — | `approved_sim` faqat mahsulot simulyatsiyasi; bank approval, fatvo, funding, disbursement, escrow YO'Q; rejected/cancelled terminal (qayta submit yo'q); is_halal tag'lari faqat axborot |

**Hali ochiq (boshqa fazalardan):**
1. 1.3 Security Center UI (sessions/audit-log), 1.4 kredit kalkulyator,
   1.5 Credit Builder yo'l xaritasi, 3.1 SHAP barcha modellar,
   4.2 Shariah omili score modelida (rule-v2), 6.3 Musharakah/Mudarabah,
   jonli marketplace/approval.

### 20.3 Phase 6 — Closed beta polish (2026-08-10)

> Cheklangan closed beta (do'stlar/invited) uchun xavfsizlik va tushunarlilik.
> Marketplace yoki real moliyalashtirish qo'shilmadi (PATH A saqlanadi).

| Band | Holat | Natija |
|---|---|---|
| Global beta banner | ✅ DONE | Dismissible `#beta-banner` (localStorage persist) har view'da ko'rinadi; yagona disclaimer: **litsenziyali kredit byuro balli emas**, financing readiness / `approved_sim` **bank tasdig'i emas**, Zakot/Murabaha/Ijara **ta'limiy**. Mavjud disclaimers birlashtirildi |
| Auth + demo eslatmalari | ✅ DONE | `demo-hint-note` (demo hisoblar faqat ko'rgazma) + `beta-note` login/register ekranida |
| Onboarding checklist | ✅ DONE | `#onboarding-card` yangi foydalanuvchilarga 4 qadamli CTA; tranzaksiya VA ball mavjud bo'lgach yashirinadi (`maybeShowOnboarding`); `[data-goto]` tugmalari delegated handler bilan ishlaydi (dinamik render ham) |
| Empty-state CTA'lar | ✅ DONE | `#score-empty` hero'dagi "Ballni yangilash" yo'riqnomasi; tranzaksiyalar/mini-list/CSV, report scoreBox, islamic contracts bo'sh holatlari yo'naltiradi |
| Telegram `/stats` | ✅ DONE | Placeholder o'rniga real DB count'lar: users, transactions, credit_scores, models, bugungi predictlar; DB xatoligida bot ishdan chiqmaydi (try/except + `esc`) |
| Docs | ✅ DONE | `docs/CLOSED_BETA_CHECKLIST.md` (invite oldi runbook), `docs/CLOSED_BETA_USER_GUIDE.md` (uz user guide), `SECURITY.md` closed-beta bo'limi, `SUPPORT_EMAIL` config + `.env.example`, CORS prod eslatmasi |
| Tests | ✅ DONE | 451 → **462 passed** (+6 static frontend banner/onboarding DOM+JS, +5 `tests/test_seed_demo.py`): `node --check` toza; to'liq `pytest -q` jonli PG bilan 0:13:40 |
| Limitat. | — | Hali ochiq: Security Center UI, Musharakah/Mudarabah, Ijara buyout, `drift.py` alert-tarixi DB, jonli marketplace/approval |

### 20.4 Phase 7 — Public-launch readiness (2026-08-10)

> Open public launch (v1) uchun tayyorlik. PATH A saqlanadi — marketplace yoki
> real funding qo'shilmadi. Test soni: **480 passed** (0 failed / 0 errors,
> 0:12:29, jonli PG bilan).

| Band | Holat | Natija |
|---|---|---|
| Config flags | ✅ DONE | `DEMO_MODE` + `COLLECT_PASSPORT` (`app/core/config.py`; default `true`, prod'da `false`). `.env.example`'da izohli qatorlar + CORS prod eslatmasi |
| Passport-nullable | ✅ DONE | Migratsiya `m1n2o3p4q5r6` — `users.passport_number` NULLABLE (eski qatorlar saqlanadi). v1 PII siyosati: yangi foydalanuvchilardan passport YIG'ILMAYDI |
| API guard | ✅ DONE | `_passport_to_store()` `app/crud/user.py` — `COLLECT_PASSPORT=false` da create/update/patch'da passport qiymati tashlab yuboriladi |
| `/meta` | ✅ DONE | Auth-free: `app_env`, `demo_mode`, `collect_passport`, `support_email`, `app_version`. SPA statik assetlarda flag saqlamaydi — `/meta` orqali moslashadi |
| Legal sahifalar | ✅ DONE | `GET /terms`, `GET /privacy` — `app/static/legal/` draft sahifalar; SPA auth-note + auth-footer'da havolalar |
| `/docs` prod | ✅ DONE | `APP_ENV=production` da `/docs` va `/redoc` → 404 (`_DOCS_ENABLED`) |
| Drift history | ✅ DONE | `append_drift_history` — oxirgi 20 yozuv (eski siqiladi); Telegram `/alerts` oxirgi 10 ta ko'rsatadi |
| Seed guard | ✅ DONE | `ensure_seed_allowed()` `scripts/seed_demo.py` — `DEMO_MODE=false` da ishni rad etadi (`--force` yo'q) |
| Frontend | ✅ DONE | `loadMeta()` DOMContentLoaded'da `/meta`; `applyMetaUi()`: demo-chips / passport-field / beta-banner prod'da yashirinadi; `submitRegister` `collect_passport=false` da passport yubormaydi; auth-footer `/terms` `/privacy` + support email; cache-bust `?v=10` |
| Infra | ✅ DONE | docker-compose `api` healthcheck (`curl /health`, 30s interval); `.env.example` yangi flaglar |
| E2E | ✅ DONE | `scripts/e2e_browser_test.js` — `/meta` fetch + demo/passport visibility + `/terms` `/privacy` 200 + legal havolalar; demo login flow faqat `demo_mode=true` da |
| Docs | ✅ DONE | `docs/OPS_RUNBOOK.md` (deploy runbook), `docs/E2E_CHECKLIST.md` (pre-launch gate), `SECURITY.md` §7 public-launch, README/ROADMAP yangilandi |
| Tests | ✅ DONE | 462 → **480 passed** (0 failed / 0 errors, 0:12:29, jonli PG bilan): +14 unit `tests/test_public_launch.py` (`/meta` auth-free shape + secrets-yo'q, `/terms` `/privacy`, prod `/docs` 404, `_passport_to_store`, drift bounding, seed guard, migratsiya), +3 static frontend (Phase 7 DOM id'lar + JS hook'lar + cache-bust `?v=10`), +1 integration `COLLECT_PASSPORT=false` register |
| Limitat. | — | Passport kolonnasi eski qatorlar uchun qoladi (shifrlash kelajakda); legal sahifalar draft — yuridik ko'rib chiqish kerak; `/meta` minimal — sensiv ma'lumot yo'q |
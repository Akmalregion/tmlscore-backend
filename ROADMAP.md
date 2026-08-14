# TMLScore — Roadmap

> Faza 0 (Complete Project Audit) natijasiga asoslangan. Sana: 2026-08-08.
> Barcha bandlar haqiqiy kod/db/test holatiga tekshirilib qo'yilgan.
> Yo'nalish: Existing TMLScore → AI-powered financial intelligence va
> ethical/Shariah-conscious financing platformasi.

## Yo'nalish xaritasi

```
Existing TMLScore (sog'lom, 280 test)
   ↓
0. Komit + hujjatlar + UI bo'shliqlari   ✅ (2026-08-08)
   ↓
1. Stability + Loans Decision (PATH A) + Net worth + Docs + CSV UI   ✅ (2026-08-08)
   ↓
2. Financial Profile + TML Financial Score yaxlitlash   ✅ (2.1–2.3 bajarildi; 2.4 strategiya)
   ↓
3. Score Explainability (allaqachon kuchli — to'ldirish)   ✅ (2026-08-08)
   ↓
4. Financial Health + Financing Readiness   ✅ (2026-08-08)
   ↓
5. Islamic Finance Foundation (Shariah compliance, Riba-free)   ✅ (2026-08-09: backend + SPA UI)
   ↓
6. Zakat kengaytmasi   ✅ (2026-08-09 — Faza 5 ichida: payment records + annual summary)
   ↓
7. Murabaha   ✅ (2026-08-09 — illustrative quotes + draft shartnoma, Faza 5 ichida)
   ↓
8. Ijara   ✅ (2026-08-09 — illustrative quotes + draft shartnoma, Faza 5 ichida)
   ↓
9. Governance workflow (ichki ko'rib chiqish)   ✅ (2026-08-09 — status machine + audit trail)
   ↓
10. Closed beta polish (Phase 6)   ✅ (2026-08-10 — banner/disclaimers, onboarding, empty-states, `/stats`, user guide)
   ↓
11. AI Financial Copilot   🔴 keyingi (avval public-launch mezonlari: Security Center UI, E2E)
   ↓
12. Financing Marketplace
   ↓
13. TML Financial Passport
   ↓
14. B2B API
   ↓
15. Future Investment Intelligence
```

Audit shuni ko'rsatdiki, original tartibdagi ba'zi bog'liqliklar allaqachon
mavjud (score + explainability kuchli), lekin quyidagi "oldingi shartlar"
etishmaydi:
- ~~Loans CRUD~~ → **PATH A qarori** (Phase 1): conventional kredit CRUD
  rejalamaydi; Financing Readiness faqat ko'rsatkich, halal mahsulotlar Faza 5 da
- Net worth / to'liq moliyaviy profil — **qo'shildi** (`GET /net-worth`, Phase 1)
- ~~Shariah-compliance (Murabaha/Ijara oldidan)~~ — **bajarildi** (Faza 5,
  `app/services/shariah_rules.py` + `GET /islamic/shariah-status`)

Shu sababli tartib quyida moslashtirildi.

---

## Faza 0 — Komit va tezkor tuzatishlar (1–2 hafta)

Maqsad: mavjud ishni yakunlash va hujjatlar/UI bo'shliqlarini yopish.

| # | Band | Holat | Izoh |
|---|---|---|---|
| 0.1 | Uncommitted ishni commit qilish | ✅ DONE (2026-08-08) | Commit `abd13bc`: budgets, loans/eligibility, exports, score alerts + 44 test |
| 0.2 | README yangilash | ✅ DONE (2026-08-08) | endpoint jadvaliga budgets/loans/exports/debts/savings/sms/zakat/net-worth qo'shildi; test soni 299; Docker 3.13-slim |
| 0.3 | CSV import frontend UI | ✅ DONE (2026-08-08) | transactions view'ga file-input + upload + natija/tarix paneli + shablon |
| 0.4 | Frontend nuqsonlar | ✅ DONE (2026-08-08) | `loadSMS` duplikati birlashtirildi, eskirgan CSV matni tozalandi |
| 0.5 | ML orphan-artifact tozalash | ✅ DONE (2026-08-08) | `scripts/cleanup_ml_artifacts.py` (dry-run + `--delete`) + `GET/DELETE /ml/artifacts` (Phase 2) |

## Faza 1 — Stability + Loans Decision + Docs + CSV UI (2026-08-08)

> **Loans qarori — PATH A (Phase 1):** `loans.interest_rate` riba modeli bo'lgani
> uchun an'anaviy (conventional) kredit CRUD **rejalamaydi**. `loans` dormant
> holda, eligibility (Approval Odds) faqat **financing readiness** ko'rsatkichi
> sifatida ishlatiladi; foydalanuvchi passivlari `debts` da qoladi. Haqiqiy
> moliyalashtirish mahsulotlari — halal (Murabaha/Ijara) — Faza 4–6 da.

| # | Band | Holat | Izoh |
|---|---|---|---|
| 1.1 | **Loans CRUD** (Mening kreditlarim) | ✅ CLOSED (PATH A) | Conventional kredit CRUD ochilmaydi; eligibility readiness sifatida saqlanadi; halal mahsulotlar Faza 5 da |
| 1.2 | **Net worth balansi** (aktiv − passiv) | ✅ DONE (2026-08-08) | `GET /net-worth` + dashboard stat; aktiv = balans + jamg'arma, passiv = qarzlar; 8 ta test |
| 1.3 | **Security Center** (yengil hardening) | 🟡 PARTIAL | ✅ SECRET_KEY + PII encryption + headers + `docs/SECURITY.md`; ✅ sessions/audit **API** + `tests/integration/test_security_center.py`; ❌ SPA sessions/audit-log UI hali yo'q |
| 1.4 | **Kredit kalkulyator + ta'lim** | 🔴 OPEN | oylilik to'lov, ball darajalari tushuntiruvi |
| 1.5 | Credit Builder yo'l xaritasi | 🔴 OPEN | recommendation/forecast API bor |

## Faza 2 — Financial Profile va TML Financial Score yaxlitlash (3–5 hafta)

Maqsad: tarqoq metrikalarni yagona "TML Financial Score" ekotizimiga birlashtirish.

| # | Band | Izoh |
|---|---|---|
| 2.1 | Financial Profile modeli (income, expenses, DTI, savings rate, net worth, on-time payment, data depth, Islamic factors) | ✅ DONE (2026-08-08): `GET /financial-profile` aggregate endpoint tanlandi — mavjud compute_metrics/net_worth/zakat servislaridan jonli yig'iladi (yangi jadval yo'q), `tests/test_financial_profile_service.py` 13 unit test |
| 2.2 | TML Score zamonaviy ko'rinishi: 300–850 + composable factorlar + ML yordamchi | ✅ DONE (2026-08-09): rule-v1 asosiy (o'zgartirilmaydi); score view'da ML ikkinchi darajali readout (`POST /ml/predict` → good/attention + confidence, model bo'lmasa karta ko'rinmaydi); "Why this score" Phase 3 explanation re-use qilinadi; quick-links → profil/salomatlik/tavsiyalar |
| 2.3 | Score tarixida trend + proyeksiya (linear/ML extrapolation) | ✅ DONE (2026-08-09): `chart-history` chiziqli trend + `history-list` delta ro'yxati + `score-trend-note` allaqachon bor edi; proyeksiya — mavjud `GET /recommendations/score-forecast` re-use qilinadi (yangi API yo'q); label: **"taxminiy / illustrative — kafolat emas"** |
| 2.4 | Real data manbasi (bank API / SMS / CSV yetarli emas) — hamkorlik strategiyasi | 🟡 STRATEGY ONLY (2026-08-09): strategiya PROJECT_STATUS §20.1 da; kod yozilmadi |

## Faza 3 — Score Explainability va Financial Health (2–3 hafta)

Audit: explainability allaqachon kuchli (faktor breakdown, simulyator,
scorecard_points). Qolgani:

| # | Band | Izoh |
|---|---|---|
| 3.1 | "Why this score" barcha model tiplari uchun (SHAP yoki permutation-based) | hozir faqat scorecard_lr |
| 3.2 | Health skor konsolidatsiyasi (credit score + card health + zakat + budget) — "Financial Health" paneli | ✅ DONE (2026-08-08): `GET /financial-health` + "Moliyaviy salomatlik" view — 5 ustun: likvidlik, qarz yuki, tejamkorlik, ball holati, ma'lumot sifati |
| 3.3 | Financing Readiness indikatori (Approval Odds + affordability + Shariah-ready) | ✅ DONE (2026-08-09): `/loans/eligibility` yagona facade — score + DTI + daromad + ma'lumot chuqurligi + `is_halal_candidate`/`halal_note` (axborot uchun — fatvo/bank qarori emas); `/tools/affordability` to'lov qobiliyati; UI "Qarzlar" view'ida; tests: bo'sh user + high-debt user |

### Faza 3 (beta polish, 2026-08-08 — BAJARILDI)

Deep score explainability, financial health summary, recommendations UX
polish, ML orphan-artifact cleanup — **islamic financing mahsulotlarisiz**:

- ✅ `GET /credit-scores/factors` → `summary` (uz/ru/en) + `weakest_to_strongest`
  + `checklist` (kuchsiz faktorlardan tuzilgan "Nima qilish kerak?" rejasi).
- ✅ Score view: summary paragrafi, checklist kartasi, faktorlar reytingi,
  ball-tarixi ro'yxati (har bir o'lchov oldingisiga nisbatan delta bilan).
- ✅ `GET /financial-health` endpoint + frontend "Moliyaviy salomatlik" view
  (5 ustun, 0–100 umumiy skor, pillarga "Ko'rish" tugmalari).
- ✅ Tavsiyalar bo'sh holati endi foydalanuvchini avval ball hisoblashga yo'naltiradi.
- ✅ `scripts/cleanup_ml_artifacts.py` — registry/disks drifini xabar qiladi,
  `--delete` bilan faqat orphan `ml-v<N>` larni o'chiradi (ro'yxatdagi versiya
  hech qachon o'chirilmaydi).
- ✅ Pydantic `model_`/`model_type` namespace ogohlantirishlari tozalandi
  (toza startup).
- ✅ Ball shkalasi matni 300–850 ga tuzatildi (eskirgan "300 – 900" o'chirildi).
- ✅ "So'nggi tranzaksiyalar" tartibi tuzatildi — ro'yxat xronologik ko'rinadi
  (eng eski yuqorida, **eng yangisi oxirida**); `scripts/fix_future_transactions.py`
  (dry-run + `--apply`) eski seeddan qolgan 1294 ta kelajak sanali tranzaksiyani
  o'tmishga surdi.
- ✅ Testlar: 319 → **343 passed** (+24: explainability 10, financial health
  service 9, integration 4, tranzaksiyalar tartibi 1).

## Faza 4 — Islamic Finance Foundation (4–6 hafta)

Audit: faqat Zakat bor edi; `loans.interest_rate` riba modeli. **Faza 5 (2026-08-09) da
backend + SPA UI bilan yakunlandi** — quyidagi bandlar o'sha ish doirasida bajarildi.

| # | Band | Izoh |
|---|---|---|
| 4.1 | **Shariah-compliance konsepti**: maqbul/harom operatsiyalarni filtr, `is_halal` bayroq, riba ogohlantirish | ✅ DONE (2026-08-09): `app/services/shariah_rules.py` (classify, riba, haram_spend, compliance_score) + `GET /islamic/shariah-status` (score, label, riba_exposure, haram stats); transaksiya/kredit bayroqlari cheklangan — katalog va qaror kartalarida `is_halal` |
| 4.2 | Shariah omilini score modeliga qo'shish (halal xulq-atvor bonus/penalty) | 🔴 OPEN (rule-v2): financial profile'da `islamic_factors` readout bor, lekin score modeliga penalty/bonus qo'shilmadi |
| 4.3 | **Zakat kengaytmasi**: oylik/yllik hisobot, to'langanlikni belgilash, kambag'al ulushini hisoblash, QR/eksport | ✅ DONE (2026-08-09): `ZakatPayment` modeli + `/zakat/records` (POST/GET) + `/zakat/annual` + SPA UI (hisob + yillik jamlama + to'lash) |
| 4.4 | Halal/Riba-free yorliqlash UI (tranzaksiya, karta, kredit) | ✅ DONE (2026-08-09): "Islomiy moliya" SPA view — halal katalog (draft/active), Murabaha/Ijara "Foizsiz (riba-free)" yorlig'i bilan; tranzaksiya/kartalarda individual yorliq yo'q |

## Faza 5 — Murabaha (4–6 hafta)

Shariah moliyalashtirish: "cost + markup, installments, no interest".

| # | Band | Izoh |
|---|---|---|
| 5.1 | Murabaha modeli: `financing_contracts` (cost, markup_pct, installments, schedule, deferred_payment) | ✅ DONE (2026-08-09): yangi `financing_contracts` jadvali (product_type='murabaha', asset_value, markup_pct, installments, advance_payment, installment_amount) + migratsiya |
| 5.2 | Murabaha API: request, approval simulyatsiyasi, installment schedule, remaining | ✅ DONE (2026-08-09): quote kalkulyatori + draft shartnoma + **governance workflow** (submit → under_review → approved_sim | rejected) — `approved_sim` ataylab **simulyatsiya** (bank tasdig'i/fatvo/funding emas); installment schedule + remaining bor |
| 5.3 | Murabaha kalkulyator + UI | ✅ DONE (2026-08-09): SPA'da "Ustama (profit)" — foiz emas; installment jadvali, disclaimers, draft saqlash |
| 5.4 | **Governance workflow** (ichki ko'rib chiqish + audit trail) | ✅ DONE (2026-08-09): status machine `draft → submitted → under_review → approved_sim | rejected` (+ `cancelled`); user: submit/cancel (faqat o'z draft/submitted); admin: review queue + transition (reject **izohi majburiy**); har o'tishda immutable `audit_logs` yozuvi; ownership-scoped; `approved_sim` — faqat **simulyatsiya** (bank qarori/fatvo/funding EMAS) |

## Faza 6 — Ijara (4–6 hafta)

| # | Band | Izoh |
|---|---|---|
| 6.1 | Ijara modeli: rent-to-own (ijara + iqtina'), ownership transfer logic | ✅ DONE (2026-08-09): `financing_contracts` product_type='ijara' (asset_value, rental_monthly, lease_term_months, advance_payment); ownership transfer logic backendda minimal |
| 6.2 | Ijara API: lease terms, payment schedule, buyout | 🟡 PARTIAL: ijara quote + draft shartnoma bor; **buyout (iqtina') yakuniy to'lovi yo'q** |
| 6.3 | Musharakah / Mudarabah hisoblash modullari (profit-sharing) | 🔴 OPEN — hali yozilmagan |

### Faza 5 (2026-08-09 — BAJARILDI)

Islamic Finance Foundation — **backend + SPA UI** (illustrative/ta'limiy poydevor,
moliyaviy mahsulot emas):

- ✅ `app/services/shariah_rules.py` — classify / riba / haram_spend / compliance_score
  (`tests/test_shariah_rules.py`).
- ✅ Zakat payments modeli + `/zakat/records` (POST/GET) + `/zakat/annual`
  + `tests/test_islamic_service.py`.
- ✅ `financing_contracts` modeli + Murabaha/Ijara quote kalkulyatorlari +
  `GET/POST /islamic/contracts` (draft).
- ✅ **Governance workflow (Phase 5)**: status machine
  `draft → submitted → under_review → approved_sim | rejected` (+ `cancelled`);
  user submit/cancel faqat o'z shartnomasida; admin review queue
  (`GET /islamic/admin/contracts`, status filtri) + transition
  (`POST /islamic/admin/contracts/{id}/transition`, reject **izohi majburiy**);
  `GET /islamic/contracts/{id}/history` — immutable audit trail (har o'tishda
  `audit_logs` yozuvi: contract_id, from_status, to_status, note);
  `reviewer_id` + `review_note` + `updated_at` migratsiyada; SPA: banner
  \"simulyatsiya — bank qarori/fatvo/funding emas\", status pill'lari,
  rolga qarab tugmalar, tarix paneli.
- ✅ `/islamic`: shariah-status, products, murabaha/ijara calculators, contracts;
  `financial_report`'da islamic bo'lim.
- ✅ SPA "Islomiy moliya" view: shariah status kartasi, zakat (hisob + yillik + to'lash),
  halal katalog, Murabaha/Ijara kalkulyatorlari ("Ustama (profit)", installment
  jadvali), shartnoma loyihalari ro'yxati; `fp-islamic` kartadan quick-link.
- ✅ Disclaimers: har kalkulyatorda "ta'limiy / bank tasdig'i (approval) emas /
  taklif (offer) emas / tasdiqlangan kredit emas".
- ✅ Testlar: 420 → **451 passed** (+31: governance unit 16, integration 6,
  static frontend 2, pre-jami +7 ilgari 427).
- ⚠️ Cheklovlar: real marketplace, disbursement, escrow, bank approval YO'Q;
  Musharakah/Mudarabah va Ijara buyout ochiq.

### Phase 6 (2026-08-10 — BAJARILDI)

Closed beta polish — cheklangan do'stlar/invited beta uchun xavfsiz va tushunarli.
**Marketplace yoki real funding qo'shilmadi** (PATH A saqlanadi):

- ✅ Global dismissible beta banner (`#beta-banner`, localStorage persist) —
  yagona disclaimer: litsenziyali kredit byuro balli emas / financing readiness
  va `approved_sim` bank tasdig'i emas / Zakot-Murabaha-Ijara ta'limiy.
- ✅ Auth ekranida demo-hint (`Demo1234!`) + `beta-note`.
- ✅ Onboarding checklist (`#onboarding-card`) yangi foydalanuvchiga 4 CTA;
  `[data-goto]` delegated handler orqali statik+dinamik ishlaydi.
- ✅ Empty-state CTA'lar: `#score-empty`, tranzaksiyalar (qo'shish/CSV),
  report va islamic shartnomalar bo'sh holatlari.
- ✅ Telegram bot `/stats` — real DB count'lar (users, transactions, scores,
  models, bugungi predictlar).
- ✅ `docs/CLOSED_BETA_CHECKLIST.md` + `docs/CLOSED_BETA_USER_GUIDE.md`,
  `SUPPORT_EMAIL` config, SECURITY.md closed-beta bo'limi, CORS prod eslatmasi.
- ✅ Testlar: 451 → **462 passed** (+6 static frontend, +5 `tests/test_seed_demo.py`).

### Phase 7 (2026-08-10 — BAJARILDI)

Public-launch readiness (v1) — open launch uchun tayyorlik:
- ✅ `DEMO_MODE` + `COLLECT_PASSPORT` flaglari (`app/core/config.py`, prod'da
  `false`): SPA `GET /meta` orqali moslashadi — demo chips / passport field /
  "Closed beta" banner prod'da yashirinadi; `COLLECT_PASSPORT=false` da API
  passportni saqlamaydi (`_passport_to_store` guard), `users.passport_number`
  NULLABLE migratsiyada (`m1n2o3p4q5r6`).
- ✅ `GET /meta` (auth-free deployment facts: env, demo_mode, collect_passport,
  support_email, app_version); `GET /terms` + `GET /privacy` (legal draft
  sahifalar); SPA auth-note + auth-footer havolalari.
- ✅ `/docs` va `/redoc` prod'da 404 (`APP_ENV=production`).
- ✅ Drift alert-tarixi bounded — oxirgi 20 yozuv; Telegram `/alerts` oxirgi 10.
- ✅ `ensure_seed_allowed()` — `DEMO_MODE=false` da `seed_demo.py` rad etiladi.
- ✅ Infra: docker-compose `api` healthcheck (`curl /health`); `.env.example`
  yangi flaglar + CORS prod izohi.
- ✅ Docs: `docs/OPS_RUNBOOK.md`, `docs/E2E_CHECKLIST.md`, `SECURITY.md` §7,
  README yangilandi.
- ✅ E2E: `scripts/e2e_browser_test.js` — `/meta` + UI visibility + legal 200.
- ✅ Testlar: 462 → **480 passed** (0 failed): +14 `tests/test_public_launch.py`
  (`/meta`/legal/docs/drift/seed-guard/migratsiya), +3 static frontend `/meta`
  DOM id'lar + JS hook'lar, +1 integration `COLLECT_PASSPORT=false` register.


## Faza 7 — AI Financial Copilot (6–8 hafta)

Audit: LLM provayder yo'q; infrastructure tayyor (services, notifications, ML).

| # | Band | Izoh |
|---|---|---|
| 7.1 | LLM provayder integratsiyasi (abstraktsiya; OpenAI/Gemini/local) | yangi dep — alohida extra |
| 7.2 | Tabiiy tilda savol-javob (ball, byudjet, zakat, kreditlar) | RAG-style, ownership-scoped |
| 7.3 | Ovozli kiritish (Karmon AI usuli) — transkript → tranzaksiya | SMS parser qayta ishlatiladi |
| 7.4 | Chek OCR / fiskal QR import | |

## Faza 8 — Financing Marketplace (6–8 hafta)

| # | Band | Izoh |
|---|---|---|
| 8.1 | Halal kredit mahsulotlari katalogi (banklar bilan hamkorlik) | Approval Odds asosida |
| 8.2 | Shaxsiylashtirilgan takliflar (score + profile → matching) | recommendation engine asosida |
| 8.3 | Soft-pull so'rov oqimi (ballga ta'sir qilmaydi — Credit Karma) | |

## Faza 9 — TML Financial Passport (4–6 hafta)

| # | Band | Izoh |
|---|---|---|
| 9.1 | Portativ moliyaviy profil (score + tarix + net worth + zakat + compliance) | konsolidatsiya |
| 9.2 | QR/token orqali boshqa tashkilotlarga ulashish (foydalanuvchi roziligi bilan) | audit + consent |

## Faza 10 — B2B API (4–6 hafta)

| # | Band | Izoh |
|---|---|---|
| 10.1 | API kalitlari, OAuth2 client credentials, rate limit tiers | auth moduliga qo'shimcha |
| 10.2 | Skoring/xavf baholashni tashqi talab qilish (soft-pull) | `/ml/predict` asosida |
| 10.3 | Webhook'lar (score o'zgarishi, drift) | notification asosida |

## Faza 11 — Future Investment Intelligence (6+ hafta)

| # | Band | Izoh |
|---|---|---|
| 11.1 | Halal investitsiya tahlili (sukuk, ISE filtrlash, risk/return) | |
| 11.2 | Portfel tavsiyalari + shariah screening | |

---

## Xulosa bo'yicha ustuvorliklar (auditdan)

1. ✅ **Uncommitted ishni commit qilish** — bajarildi (0.1, `abd13bc`).
2. ✅ **Loans qarori (PATH A)** — conventional CRUD ochilmadi; Financing
   Readiness faqat ko'rsatkich (1.1).
3. ✅ **CSV import UI** — bajarildi (0.3) + **Net worth** qo'shildi (1.2).
4. **Security Center** — yengil hardening bajarildi (1.3 partial); sessions UI
   va Shariah-compliance + Murabaha **Faza 5 da bajarildi** (2026-08-09).
5. **README/hujjatlar** — har doim kod bilan sinxron tutish (0.2 bajarildi).
6. ✅ **Islamic Finance Foundation (Faza 5)** — backend + SPA UI yakunlandi
   (2026-08-09): shariah_rules, zakat payments, Murabaha/Ijara quotes + draft
   shartnomalar, halal katalog; kalkulyatorlar **illustrative** — marketplace,
   disbursement, escrow, bank approval keyinroq.
7. ✅ **Closed beta (Phase 6) — BAJARILDI** (2026-08-10): cheklangan beta uchun
   tayyorlik — banner/disclaimers, onboarding, empty-state CTA'lar, Telegram
   `/stats` real count'lar, checklist + user guide. **Keyingi qadam** — public
   launch mezonlari: 1.3 Security Center UI (sessions/audit-log), `drift.py`
   alert-tarixi DB, frontend E2E (Playwright/Puppeteer). To'liq Financing
   Marketplace (Faza 8) hali **emas** — bank hamkorlik + approval
   integratsiyasi talab qiladi.
8. ✅ **Public-launch readiness (Phase 7) — BAJARILDI** (2026-08-10): demo/
   passport flaglari + `/meta`, legal sahifalar, prod `/docs` yopiq, drift
   alert-tarixi bounded, docker api healthcheck, `OPS_RUNBOOK` +
   `E2E_CHECKLIST`, `SECURITY.md` §7; testlar 462 → **480 passed**.
   Ochiq qolgan: Security Center UI,
   SHAP barcha modellar, Musharakah/Mudarabah (6.3), Ijara buyout (6.2),
   Shariah score omili (4.2), Marketplace (Faza 8).
9. **Ochiq texnik bandlar** — Musharakah/Mudarabah (6.3), Ijara buyout (6.2),
   Shariah score omili rule-v2 (4.2), sukuk/purification.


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
2. Financial Profile + TML Financial Score yaxlitlash   🟡 (2.1 ✅ 2.2 ✅, 2.3/2.4 ochiq)
   ↓
3. Score Explainability (allaqachon kuchli — to'ldirish)   ✅ (2026-08-08)
   ↓
4. Financial Health + Financing Readiness   ✅ (2026-08-08)
   ↓
5. Islamic Finance Foundation (Shariah compliance, Riba-free)   🔴 keyingi
   ↓
6. Zakat kengaytmasi
   ↓
7. Murabaha
   ↓
8. Ijara
   ↓
9. AI Financial Copilot
   ↓
10. Financing Marketplace
   ↓
11. TML Financial Passport
   ↓
12. B2B API
   ↓
13. Future Investment Intelligence
```

Audit shuni ko'rsatdiki, original tartibdagi ba'zi bog'liqliklar allaqachon
mavjud (score + explainability kuchli), lekin quyidagi "oldingi shartlar"
etishmaydi:
- ~~Loans CRUD~~ → **PATH A qarori** (Phase 1): conventional kredit CRUD
  rejalamaydi; Financing Readiness faqat ko'rsatkich, halal mahsulotlar Faza 5 da
- Net worth / to'liq moliyaviy profil — **qo'shildi** (`GET /net-worth`, Phase 1)
- Shariah-compliance (Murabaha/Ijara oldidan)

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
| 1.3 | **Security Center** (yengil hardening) | 🟡 PARTIAL | ✅ SECRET_KEY production guard + security headers + `docs/SECURITY.md`; ❌ sessions/devices UI, audit-log UI hali yo'q |
| 1.4 | **Kredit kalkulyator + ta'lim** | 🔴 OPEN | oylilik to'lov, ball darajalari tushuntiruvi |
| 1.5 | Credit Builder yo'l xaritasi | 🔴 OPEN | recommendation/forecast API bor |

## Faza 2 — Financial Profile va TML Financial Score yaxlitlash (3–5 hafta)

Maqsad: tarqoq metrikalarni yagona "TML Financial Score" ekotizimiga birlashtirish.

| # | Band | Izoh |
|---|---|---|
| 2.1 | Financial Profile modeli (income, expenses, DTI, savings rate, net worth, on-time payment, data depth, Islamic factors) | ✅ DONE (2026-08-08): `GET /financial-profile` aggregate endpoint tanlandi — mavjud compute_metrics/net_worth/zakat servislaridan jonli yig'iladi (yangi jadval yo'q), `tests/test_financial_profile_service.py` 13 unit test |
| 2.2 | TML Score zamonaviy ko'rinishi: 300–850 + composable factorlar + ML yordamchi | ✅ DONE (2026-08-09): rule-v1 asosiy (o'zgartirilmaydi); score view'da ML ikkinchi darajali readout (`POST /ml/predict` → good/attention + confidence, model bo'lmasa karta ko'rinmaydi); "Why this score" Phase 3 explanation re-use qilinadi; quick-links → profil/salomatlik/tavsiyalar |
| 2.3 | Score tarixida trend + proyeksiya (linear/ML extrapolation) | 🔴 OPEN (keyingi) — credit_scores tarixi bor |
| 2.4 | Real data manbasi (bank API / SMS / CSV yetarli emas) — hamkorlik strategiyasi | 🟡 STRATEGY ONLY (2026-08-09): bir paragraf strategiya PROJECT_STATUS §20 da; kod yozilmadi |

## Faza 3 — Score Explainability va Financial Health (2–3 hafta)

Audit: explainability allaqachon kuchli (faktor breakdown, simulyator,
scorecard_points). Qolgani:

| # | Band | Izoh |
|---|---|---|
| 3.1 | "Why this score" barcha model tiplari uchun (SHAP yoki permutation-based) | hozir faqat scorecard_lr |
| 3.2 | Health skor konsolidatsiyasi (credit score + card health + zakat + budget) — "Financial Health" paneli | ✅ DONE (2026-08-08): `GET /financial-health` + "Moliyaviy salomatlik" view — 5 ustun: likvidlik, qarz yuki, tejamkorlik, ball holati, ma'lumot sifati |
| 3.3 | Financing Readiness indikatori (Approval Odds + affordability + Shariah-ready) | 🟡 PARTIAL: Approval Odds (`/loans/eligibility`) + affordability (`/tools/affordability`) bor; Shariah-ready hali yo'q |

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

Audit: faqat Zakat bor; `loans.interest_rate` riba modeli. Bu faza asosiy yo'nalish.

| # | Band | Izoh |
|---|---|---|
| 4.1 | **Shariah-compliance konsepti**: maqbul/harom operatsiyalarni filtr, `is_halal` bayroq, riba ogohlantirish | transaksiya + kredit modeliga |
| 4.2 | Shariah omilini score modeliga qo'shish (halal xulq-atvor bonus/penalty) | rule-v2 |
| 4.3 | **Zakat kengaytmasi**: oylik/yllik hisobot, to'langanlikni belgilash, kambag'al ulushini hisoblash, QR/eksport | zakat_service asosida |
| 4.4 | Halal/Riba-free yorliqlash UI (tranzaksiya, karta, kredit) | frontend |

## Faza 5 — Murabaha (4–6 hafta)

Shariah moliyalashtirish: "cost + markup, installments, no interest".

| # | Band | Izoh |
|---|---|---|
| 5.1 | Murabaha modeli: `financing_contracts` (cost, markup_pct, installments, schedule, deferred_payment) | `loans` jadvalini kengaytirish yoki yangi jadval |
| 5.2 | Murabaha API: request, approval simulyatsiyasi, installment schedule, remaining | eligibility asosida |
| 5.3 | Murabaha kalkulyator + UI | |

## Faza 6 — Ijara (4–6 hafta)

| # | Band | Izoh |
|---|---|---|
| 6.1 | Ijara modeli: rent-to-own (ijara + iqtina'), ownership transfer logic | |
| 6.2 | Ijara API: lease terms, payment schedule, buyout | |
| 6.3 | Musharakah / Mudarabah hisoblash modullari (profit-sharing) | |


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
   va Shariah-compliance + Murabaha keyingi (Faza 4–5).
5. **README/hujjatlar** — har doim kod bilan sinxron tutish (0.2 bajarildi).


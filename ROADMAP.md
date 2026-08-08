# TMLScore — Roadmap

> Faza 0 (Complete Project Audit) natijasiga asoslangan. Sana: 2026-08-08.
> Barcha bandlar haqiqiy kod/db/test holatiga tekshirilib qo'yilgan.
> Yo'nalish: Existing TMLScore → AI-powered financial intelligence va
> ethical/Shariah-conscious financing platformasi.

## Yo'nalish xaritasi

```
Existing TMLScore (sog'lom, 280 test)
   ↓
0. Komit + hujjatlar + UI bo'shliqlari   ← TEZDA (1–2 hafta)
   ↓
1. Mahsulot to'liqligi (Loans CRUD, Net worth, Security Center)
   ↓
2. Financial Profile + TML Financial Score yaxlitlash
   ↓
3. Score Explainability (allaqachon kuchli — to'ldirish)
   ↓
4. Financial Health + Financing Readiness
   ↓
5. Islamic Finance Foundation (Shariah compliance, Riba-free)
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
- Loans CRUD (kreditlar yaratilmasa Eligibility va Marketplace real data bilan ishlamaydi)
- Net worth / to'liq moliyaviy profil (Passport va Copilot uchun asos)
- Shariah-compliance (Murabaha/Ijara oldidan)

Shu sababli tartib quyida moslashtirildi.

---

## Faza 0 — Komit va tezkor tuzatishlar (1–2 hafta)

Maqsad: mavjud ishni yakunlash va hujjatlar/UI bo'shliqlarini yopish.

| # | Band | Holat | Izoh |
|---|---|---|---|
| 0.1 | Uncommitted ishni commit qilish | 🔴 OPEN | budgets, loans/eligibility, exports, score alerts + 44 test — ko'rib chiqib commit |
| 0.2 | README yangilash | 🔴 OPEN | endpoint jadvaliga budgets/loans/exports/debts/savings/sms/zakat qo'shish; test soni 280; Docker 3.13 |
| 0.3 | CSV import frontend UI | 🔴 OPEN | transactions view'ga file-input + upload + tarix paneli |
| 0.4 | Frontend nuqsonlar | 🔴 OPEN | `loadSMS` duplikati, eskirgan CSV import matni |
| 0.5 | ML orphan-artifact tozalash | 🟡 OPEN | `ml_artifacts/` 3 ta, registry 1 ta — moslashtirish |

## Faza 1 — Mahsulot to'liqligi (2–4 hafta)

Maqsad: yopiq qolgan moliyaviy mahsulotlar — kreditlar, net worth, xavfsizlik.

| # | Band | Prioritet | Bog'liqlik |
|---|---|---|---|
| 1.1 | **Loans CRUD** (Mening kreditlarim: yaratish, to'lov jadvali, amortizatsiya, status) | HIGH | loans jadvali tayyor; eligibility (0.x) bilan bog'lanadi |
| 1.2 | **Net worth balansi** (aktiv − passiv: karta balanslari + jamg'arma + omonat vs qarzlar + kreditlar) | HIGH | transactions + cards + loans |
| 1.3 | **Security Center** (sessions/devices UI, audit-log ro'yxati, shubhali kirish alerti) | MEDIUM | audit_logs + sessions tayyor |
| 1.4 | **Kredit kalkulyator + ta'lim** (oylilik to'lov, ball darajalari tushuntiruvi) | MEDIUM | statik + interactive |
| 1.5 | Credit Builder yo'l xaritasi (faktor + simulyator natijasidan bosqichma-bosqich reja) | MEDIUM | recommendation/forecast API bor |

## Faza 2 — Financial Profile va TML Financial Score yaxlitlash (3–5 hafta)

Maqsad: tarqoq metrikalarni yagona "TML Financial Score" ekotizimiga birlashtirish.

| # | Band | Izoh |
|---|---|---|
| 2.1 | Financial Profile modeli (income, expenses, DTI, savings rate, net worth, on-time payment, data depth, Islamic factors) | yangi `financial_profiles` jadvali yoki aggregate endpoint |
| 2.2 | TML Score zamonaviy ko'rinishi: 300–850 + composable factorlar + ML yordamchi | mavjud rule-v1 + scorecard_lr asosida |
| 2.3 | Score tarixida trend + proyeksiya (linear/ML extrapolation) | credit_scores tarixi bor |
| 2.4 | Real data manbasi (bank API / SMS / CSV yetarli emas) — hamkorlik strategiyasi | P3 #17 ga tayyorgarlik |

## Faza 3 — Score Explainability va Financial Health (2–3 hafta)

Audit: explainability allaqachon kuchli (faktor breakdown, simulyator,
scorecard_points). Qolgani:

| # | Band | Izoh |
|---|---|---|
| 3.1 | "Why this score" barcha model tiplari uchun (SHAP yoki permutation-based) | hozir faqat scorecard_lr |
| 3.2 | Health skor konsolidatsiyasi (credit score + card health + zakat + budget) — "Financial Health" paneli | dashboard |
| 3.3 | Financing Readiness indikatori (Approval Odds + affordability + Shariah-ready) | loans/eligibility asosida |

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

1. **Uncommitted ishni commit qilish** — darhol (0.1).
2. **Loans CRUD** — eng katta "dormant" bo'shliq (1.1), ko'p modullarga bog'liq.
3. **CSV import UI** — tez va yuqori qiymat (0.3).
4. **Shariah-compliance + Murabaha** — asosiy strategik yo'nalish (Faza 4–5).
5. **README/hujjatlar** — har doim kod bilan sinxron tutish.


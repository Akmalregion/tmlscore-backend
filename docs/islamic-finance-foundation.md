# Islamic Finance Foundation — UI entry points (Faza 5)

Sana: 2026-08-09. Backend `feat(islamic)` commiti (`3d4b579`) bilan, SPA UI esa
keyingi commit bilan keldi.

## Maqsad

Shariah-conscious moliya poydevori: compliance tekshiruvi, zakat hisobi/to'lovi,
halal katalog va **illustrative** Murabaha/Ijara kalkulyatorlari. Bu qadamda
**real moliyaviy mahsulot yo'q**: marketplace, disbursement, escrow va bank
approval YO'Q.

## UI kirish nuqtalari

1. **Nav: "Islomiy moliya"** (`data-view="islamic"` → `#view-islamic`) — asosiy
   view. Quyidagi bo'limlardan iborat:
   - `#islamic-status` — shariah status kartasi (compliance_score, label,
     riba ta'siri, haram stats, zakat paid/remaining). API: `GET /islamic/shariah-status`.
   - `#islamic-zakat-calc` + `#islamic-zakat-annual` + `#islamic-zakat-form` +
     `#islamic-zakat-payments` — zakat hisobi, yillik jamlama, to'lov yozish,
     to'lovlar tarixi. API: `/zakat` (calculate / records / annual).
   - `#islamic-products` — halal katalog (draft/active status pillalari).
     API: `GET /islamic/products`.
   - `#murabaha-calculator` — form (`#murabaha-form`), natija
     (`#murabaha-result`), draft saqlash (`#murabaha-save-box`). API:
     `POST /islamic/contracts` (product_type=murabaha) → `POST /islamic/contracts`.
   - `#ijara-calculator` — xuddi shunday (`#ijara-form`, `#ijara-result`,
     `#ijara-save-box`). API: `POST /islamic/contracts` (product_type=ijara).
   - `#islamic-contracts` — foydalanuvchining draft shartnomalari ro'yxati.
     API: `GET /islamic/contracts`.
2. **Financial Profile quick-link** — `#fp-islamic` kartadagi "Ko'rish" tugmasi
   `data-goto="islamic"` orqali view'ni ochadi.

## Atamalar (riba-free)

- Murabaha ustamasi **"Ustama (profit)"** deb yuritiladi — "foiz stavkasi"
  (interest rate) emas. Kalkulyator `#murabaha-calculator` ichida "Foizsiz
  (riba-free)" yorlig'i bor.
- Barcha kalkulyatorlarda disclaimer: **ta'limiy hisob-kitob — bank tasdig'i
  (approval) emas, taklif (offer) emas, tasdiqlangan kredit emas.**

## Governance workflow (Phase 5 — ichki ko'rib chiqish)

Draft shartnomalar ichki (simulyatsiya qilingan) review oqimidan o'tishi mumkin.
Bu **mahsulot ichidagi jarayon** — bank approval, fatvo yoki funding EMAS.

```
        ┌──────────┐  submit (user)   ┌────────────┐
draft ─▶│ submitted │────────────────▶│ under_review│
        └────┬─────┘                  └─────┬──────┘
             │ cancel (user)               │ admin: approved_sim
             ▼                              ▼
        ┌──────────┐                ┌───────────────┐
        │ cancelled │               │ approved_sim  │  (simulyatsiya)
        └──────────┘                └───────────────┘
                                     │ admin: rejected (izoh majburiy)
                                     ▼
                               ┌───────────┐
                               │ rejected  │
                               └───────────┘
```

Qoidalar:
- **User**: faqat o'z shartnomasini submit/cancel qila oladi (`draft`/`submitted` dan).
- **Admin**: `submitted → under_review → approved_sim | rejected`. Reject **izohi
  majburiy** (`review_note`). Boshqa userning shartnomasini ko'ra oladi, lekin
  submit/cancel qila olmaydi.
- **Audit**: har bir o'tishda `audit_logs`'ga immutable yozuv
  (`entity_type='financing_contract'`, action `contract_submit/cancel/
  under_review/approve_sim/reject`, details `{contract_id, from_status,
  to_status, note}`). Tarix: `GET /islamic/contracts/{id}/history`.
- API: user `POST /islamic/contracts/{id}/submit|cancel`; admin
  `GET /islamic/admin/contracts?status=` va
  `POST /islamic/admin/contracts/{id}/transition`.
- UI: banner \"Ichki simulyatsiya qilingan ko'rib chiqish — bank qarori, fatvo
  yoki moliyalashtirish (funding) emas\"; status pillalari; rolga qarab tugmalar;
  reject uchun izoh talab qilinadi; har shartnomada audit tarixi paneli.

## Cheklovlar

- `loans.interest_rate` an'anaviy foizli model — PATH A bo'yicha Islamic
  mahsulot sifatida ochilmaydi.
- Musharakah/Mudarabah (6.3), Ijara buyout (6.2), sukuk/purification hali yo'q.
- Tranzaksiya/kartalarda individual `is_halal` yorlig'i yo'q (katalog va qaror
  kartalarida bor).
- **Governance cheklovlari**: `approved_sim` faqat mahsulot simulyatsiyasi —
  bank approval, fatvo, funding, disbursement, escrow YO'Q. `rejected` va
  `cancelled` terminal holat (qayta submit yo'q). Audit trail immutable —
  tahrirlash/miqchish API'si yo'q.

## Testlar

`tests/test_static_frontend.py` — islomiy view id'lari, JS funksiya nomlari,
murabaha "profit" yorlig'i (interest emas), disclaimers, quick-link +
Phase 5 governance hook'lari (banner/filter DOM, JS action'lar) (7 test).
`tests/test_contract_governance.py` — status machine (16 unit test: legal/illegal
o'tishlar, RBAC, ownership, reject-notesiz fail, audit yozuvlari).
`tests/integration/test_islamic_governance_module.py` — jonli PG (6 test: user
journey, admin review, isolation, audit).
Jami suite: **451 passed** (2026-08-09).

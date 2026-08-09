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
     riba ta'siri, haram stats, zakat paid/remaining). API: `GET /api/islamic/shariah-status`.
   - `#islamic-zakat-calc` + `#islamic-zakat-annual` + `#islamic-zakat-form` +
     `#islamic-zakat-payments` — zakat hisobi, yillik jamlama, to'lov yozish,
     to'lovlar tarixi. API: `/api/zakat` (calculate/record/list/paid/annual_summary).
   - `#islamic-products` — halal katalog (draft/active status pillalari).
     API: `GET /api/islamic/catalog`.
   - `#murabaha-calculator` — form (`#murabaha-form`), natija
     (`#murabaha-result`), draft saqlash (`#murabaha-save-box`). API:
     `POST /api/islamic/quotes` (product_type=murabaha) → `POST /api/islamic/contracts`.
   - `#ijara-calculator` — xuddi shunday (`#ijara-form`, `#ijara-result`,
     `#ijara-save-box`). API: `POST /api/islamic/quotes` (product_type=ijara).
   - `#islamic-contracts` — foydalanuvchining draft shartnomalari ro'yxati.
     API: `GET /api/islamic/contracts`.
2. **Financial Profile quick-link** — `#fp-islamic` kartadagi "Ko'rish" tugmasi
   `data-goto="islamic"` orqali view'ni ochadi.

## Atamalar (riba-free)

- Murabaha ustamasi **"Ustama (profit)"** deb yuritiladi — "foiz stavkasi"
  (interest rate) emas. Kalkulyator `#murabaha-calculator` ichida "Foizsiz
  (riba-free)" yorlig'i bor.
- Barcha kalkulyatorlarda disclaimer: **ta'limiy hisob-kitob — bank tasdig'i
  (approval) emas, taklif (offer) emas, tasdiqlangan kredit emas.**

## Cheklovlar

- `loans.interest_rate` an'anaviy foizli model — PATH A bo'yicha Islamic
  mahsulot sifatida ochilmaydi.
- Musharakah/Mudarabah (6.3), Ijara buyout (6.2), sukuk/purification hali yo'q.
- Tranzaksiya/kartalarda individual `is_halal` yorlig'i yo'q (katalog va qaror
  kartalarida bor).

## Testlar

`tests/test_static_frontend.py` — islomiy view id'lari, JS funksiya nomlari,
murabaha "profit" yorlig'i (interest emas), disclaimers, quick-link (5 test).
Jami suite: **425 passed** (2026-08-09).

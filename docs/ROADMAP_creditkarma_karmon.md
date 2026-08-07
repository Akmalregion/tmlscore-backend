# TMLScore — Credit Karma va Karmon AI tadqiqoti: qo'llash rejasi

Sana: 2026-08-06
Maqsad: Karmon AI (karmon.ai) va Credit Karma (Intuit) platformalarini o'rganib,
TMLScore kredit skoring platformasiga qo'llash mumkin bo'lgan eng kerakli jihatlarni
aniqlash va ustuvorlik bo'yicha amalga oshirish rejasini tuzish.

---

## 1. Tadqiqot xulosalari

### 1.1 Karmon AI (karmon.ai) — O'zbekiston shaxsiy moliya platformasi

O'zbekiston bozoriga mo'ljallangan, AI-ga asoslangan shaxsiy moliya ilovasi.
Asosiy xususiyatlari:

| Xususiyat | Tavsif |
|---|---|
| 🎤 **Ovozli kiritish (Voice Input)** | Foydalanuvchi gaplashadi, AI summa/kategoriya/izohni ajratib tranzaksiya yaratadi |
| 🧾 **Chek OCR skaneri** | Qog'oz/digital chek fotosuratidan har bir qatorni o'qib, tranzaksiyalarni avtomatik kiritadi |
| 📷 **Fiskal QR skaner** | O'zbekiston fiskal cheklaridagi QR orqali bir bosishda to'liq xaridni import qiladi |
| 💳 **Uzcard/Humo kartalari sinxroni** | Kartalarni ulab real vaqt rejimida monitoring |
| 📊 **Byudjet + alertlar** | Kategoriya bo'yicha byudjet, progress, limitga yaqinlashganda bildirishnoma |
| 🧠 **AI kategorizatsiya va analitika** | Xarajatlarni avtomatik kategoriyalash, "pul qayerga ketmoqda" tahlili |
| 💡 **AI tavsiyalar** | Tejash, investitsiya, moliyaviy salomatlikni yaxshilash bo'yicha shaxsiy maslahatlar |
| 🎯 **Maqsadlar + kredit hisobi** | Moliyaviy maqsadlar, qarzlarni kuzatish, Zakat hisoblash |
| ✈️ **Telegram Mini App** | Telegram ichida to'liq ilova tajribasi |
| 🖥️ **Web dashboard + mobil ilova** | Chuqur analitika uchun keng dashboard; iOS/Android ilova; ko'p qurilma sinxroni |
| 🔐 **Ishonch/transparens** | Ma'lumot xavfsizligi, shaffoflik; "biz sizning pullaringizni saqlamaymiz" |

Karmon AI O'zbekistondagi asosiy tendensiyani ko'rsatadi: **kiritish qulayligi**
(ovoz/chek/QR) + **telegram ichida ishlash** + **byudjet nazorati** + **AI maslahatlar**.

### 1.2 Credit Karma (Intuit) — AQSh bepul kredit ball platformasi

140+ million a'zosi bor, bepul kredit ball va moliyaviy ko'rsatkichlar platformasi.
Asosiy xususiyatlari:

| Xususiyat | Tavsif |
|---|---|
| 🆓 **Bepul kredit ball (300–850)** | TransUnion/Equifax'dan VantageScore 3.0 — soft-pull, ballga ta'sir qilmaydi, cheksiz tekshirish |
| 🧾 **Kredit hisoboti + tarix** | Ikkala byurondan istalgan payt hisobot, ball tarixi trendi |
| 🔎 **Faktor tahlili (Factor breakdown)** | Har bir kredit faktoriga (to'lov intizomi, utilization, kredit yoshi, aralashma) ta'sir darajasi: ijobiy/salbiy |
| 🧮 **"What-if" simulyator** | "Agar ... qilsam ball qancha bo'ladi?" — qarz to'lash, yangi hisob ochish, kechikish va h.k. |
| 📉 **Bepul kredit monitoring + alertlar** | Hisobotdagi o'zgarishlar haqida zudlik bilan xabar |
| ✅ **Approval Odds** | Tavsiya etilgan mahsulotga ma'qullanish ehtimoli foizi |
| 🎯 **Shaxsiylashtirilgan tavsiyalar** | Kredit kartalar, kreditlar, ipoteka, avto, sug'urta, omonat — ball darajasiga qarab |
| 🏗️ **Kredit oshirish (Credit Builder / Spark)** | Kreditsizlar uchun kredit qurish vositalari, "to'lovni shu sanada qiling" kabi vaqtli maslahatlar |
| 🛡️ **Identifikatsiya monitoringi** | Shaxsiy ma'lumot o'g'irligidan ogohlantirish |
| 🏦 **Net worth, Financial Goals, Unclaimed Money** | Aktiv/passiv balansi, moliyaviy maqsadlar, yo'qolgan pullarni topish |
| 📚 **Ta'lim va kalkulyatorlar** | Maqolalar, kredit kalkulyatorlari, "nima yaxshi ball" bo'yicha tushuntirishlar |
| 🧾 **Bepul soliq to'ldirish** | TurboTax bilan integratsiya |

Credit Karma modelining kuchi: **bepul/soft-pull ball** + **tushuntiriladigan ball
(faktorlar, simulyator)** + **doimiy monitoring/alertlar** + **shaxsiylashtirilgan tavsiyalar**.

---

## 2. TMLScore joriy holati

| Modul | Bor |
|---|---|
| **Auth** | JWT + refresh token, RBAC (user/admin), audit_log, session |
| **Kredit ball** | 300–850 gauge, `credit_score` tarixiy model, ball formulasi |
| **ML** | LightGBM / XGBoost / CatBoost, model trening, bashorat, **drift monitoring**, `ai_prediction`, `ml_model` |
| **Tranzaksiyalar** | Kategoriyalar, CSV import, grafiklar |
| **Tavsiyalar** | AI-generatsiya qilingan tavsiyalar (`recommendation`) |
| **Bildirishnomalar** | `notification` model (hozircha sodda) |
| **Kreditlar** | `loan` modeli (asosiy holatda) |
| **Boshqa** | Profil + preferensiyalar (jumladan theme), Telegram bot, Docker, SPA (dashboard/score/tx/recs/ML/profile) |

---

## 3. Qo'llash rejasi (ustuvorlik bo'yicha)

Umumiy tamoyil: **soft-pull tajribasi** ("ballni tekshirish ballga ta'sir qilmaydi"),
**shaffoflik** (faktorlar va simulyatsiyalar — "nega shu ball"), **harakatga undovchi
maslahatlar** ("qilsangiz +N ball"), **bepul/cheksiz monitoring**.

### 🔴 P0 — Darhol qo'llash (2–3 hafta, eng yuqori qiymat)

#### 1. Ball "What-if" simulyatori  *(Credit Karma)*
- **Nima:** foydalanuvchi qandaydir parametrni o'zgartirib ballni qayta hisoblaydi
  ("Agar qarzni 2 mln ga kamaytirsam?", "Agar har oy 1 mln ortiq yig'sam?").
- **Backend:** `GET /credit-scores/simulate` — ball formulasi inputlarini (daromad,
  xarajat/chegara, kredit yuki, kechikishlar, oylik hissa) qabul qilib, "hozirgi vs
  proyeksiya" qiymatini qaytaradi. ML bashorat ham qo'shiladi (`ai_prediction`).
- **Frontend:** score sahifasida "Nima bo'lardi agar..." paneli — slayderlar/inputlar
  orqali jonli qayta hisoblash.
- **Fayllar:** `app/api/credit_scores.py`, `app/static/js/app.js`, `index.html`.

#### 2. Ball faktorlari tahlili (Factor Breakdown)  *(Credit Karma)*
- **Nima:** ball nimadan iboratligini aniq ko'rsatish — har bir faktor uchun daraja
  (ideal/yaxshi/qoniqarli/past) va ijobiy/salbiy belgi hamda "shuni qilsangiz +N".
- **Backend:** `GET /credit-scores/factors` — hisoblangan komponentlar (daromad
  barqarorligi, xarajat/utilizatsiya nisbati, tranzaksiya intizomi, kredit yoshi, yuk).
- **Frontend:** kartalar ro'yxati (faktor, holat, ta'sir +/-), har biri bilan
  bog'langan tavsiya.
- **Fayllar:** `app/api/credit_scores.py`, yangi schema, frontend score sahifasi.

#### 3. Ball tarixi trendi  *(Credit Karma)*
- **Nima:** oy/hafta davomida ball o'zgarishining chiziqli grafigi.
- **Backend:** `credit_score` modelida tarix saqlanadi — `GET /credit-scores/history`.
- **Frontend:** Chart.js line chart (dark/light rejimga mos — mavjud `chartPalette`).
- **Fayllar:** `app/api/credit_scores.py`, `app/static/js/app.js`.

#### 4. Ball o'zgarish alertlari  *(Credit Karma)*
- **Nima:** ball ma'lum chegaradan o'tganda (masalan -10 yoki +20) bildirishnoma.
- **Backend:** `notification` modelidan foydalanish; periodik ishchi (`apscheduler`
  yoki celery) ball o'zgarishini kuzatadi; Telegram bot orqali ham yuborish.
- **Frontend:** bell-ikonka + bildirishnomalar paneli.
- **Fayllar:** `app/models/notification.py` (kengaytirish), yangi `watcher` xizmati,
  `app/telegram_bot/`.

### 🟠 P1 — Yuqori qiymat (1–2 oy)

#### 5. Kredit qobiliyati / Approval Odds  *(Credit Karma)*
- **Nima:** "Ma'lumotlaringiz bo'yicha kredit olish ehtimoli: Yuqori / O'rta / Past"
  — ML bashorat (`ai_prediction`) + `loan` modeli bilan bog'lash.
- **Backend:** `GET /loans/eligibility` — score + daromad + yuk bo'yicha ehtimollik.
- **Frontend:** loan paneli; tavsiyalar bilan bog'lash.

#### 6. Ovozli tranzaksiya kiritish  *(Karmon AI)*
- **Nima:** "5 mln oziq-ovqat" deyish bilan tranzaksiya yaratiladi.
- **Texnika:** frontend Web Speech API → matn → backend NLP parseri (summa,
  valyuta, kategoriya, izohni ajratadi). Naqshlarni to'g'rilash uchun kichik
  model/bazaviy regex+ML hibrid.
- **Fayllar:** `app/api/transactions.py` (voice endpoint), `app/services/parser.py`.

#### 7. Chek OCR skaneri  *(Karmon AI)*
- **Nima:** chek fotosuratidan tranzaksiyalarni avtomatik kiritish (CSV importni
  kengaytiradi).
- **Texnika:** Tesseract/OCR yoki fiskal QR parsiya; qatorlarni kategoriyalash
  uchun mavjud ML infratuzilma.
- **Fayllar:** `app/api/imports.py` (upload + parse), `app/services/ocr.py`.

#### 8. Fiskal QR import  *(Karmon AI)*
- **Nima:** O'zbekiston fiskal cheklaridagi QR ni suratga olib, to'liq xaridni bir
  bosishda import qilish (summa, tovarlar, sana). Bozor uchun noyob va juda foydali.
- **Fayllar:** `app/api/imports.py`, yangi QR-parser.

#### 9. Byudjet + limit alertlari  *(Karmon AI)*
- **Nima:** kategoriya bo'yicha oylik byudjet, progress-bar, limitga 80/100% da
  bildirishnoma.
- **Backend:** `budget` modeli + CRUD, "limitga yaqin" hisobi; `notification` bilan.
- **Frontend:** dashboard kartasi + kategoriyalar sahifasida progress.
- **Fayllar:** `app/models/budget.py` (yangi), `app/api/budgets.py` (yangi).
### 🟡 P2 — O'rtacha qiymat (3–6 oy)

#### 10. AI avto-kategorizatsiya  *(Karmon AI)*
- Kategoriasiz tranzaksiyalarni ML bilan avtomatik kategoriyalash (mavjud
  model infratuzilmasi + `ai_prediction`). Foydalanuvchi tasdiqlaydi/to'g'rilaydi,
  tuzatishlar qayta o'qitishga ketadi (feedback loop).

#### 11. Moliyaviy maqsadlar (Financial Goals)  *(Karmon AI, Credit Karma)*
- Maqsad yaratish (masalan "6 oyda 12 mln tejash"), oylik hissa, progress.
- `goal` modeli + dashboard kartasi; byudjet bilan bog'lanadi.

#### 12. Kredit kalkulyator + ta'lim  *(Credit Karma)*
- Kredit oylik to'lov kalkulyatori, "ball qanday hisoblanadi" sahifasi,
  ball darajalari (yomon/fair/yaxshi/a'lo) tushuntiruvi. Statik content + interaktiv.

#### 13. Net worth balansi  *(Credit Karma)*
- Aktivlar (balans, omonat) va passivlar (kreditlar) farqi — oddiy hisob,
  `loan` + tranzaksiyalar asosida.

#### 14. Telegram Mini App  *(Karmon AI)*
- Mavjud botni to'liq Mini App darajasiga ko'tarish: ball, oxirgi tranzaksiyalar,
  tez kiritish — Telegram ichida. O'zbekiston bozori uchun katta ahamiyat.

#### 15. Ma'lumot eksporti  *(Karmon AI)*
- Tranzaksiyalar/hisobotlarni CSV/PDF eksport qilish (import allaqachon bor).

#### 16. Kredit oshirish yo'l xaritasi (Credit Builder)  *(Credit Karma)*
- "Ball +80 gacha oshishi mumkin: 3 oylik yo'l xarita" — ball faktorlari (№2) va
  simulyator (№1) natijalaridan tuzilgan bosqichma-bosqich reja.

### ⚪ P3 — Keyinroq / tashqi omillarga bog'liq

#### 17. Uzcard/Humo kartalari sinxronizatsiyasi  *(Karmon AI)*
- Real vaqt monitoring — bank API hamkorligi/birlashma talab qiladi. API tayyor
  bo'lishi bilanoq ulash; hozircha "manual + import" yo'li to'ldiriladi.

#### 18. Security Center / faollik monitoringi  *(Credit Karma)*
- `audit_log` va `session` mavjud — frontendda "qurilmalarim, oxirgi kirishlar,
  aktiv seanslar" paneli, shubhali kirishdan ogohlantirish.

#### 19. Kredit mahsulotlari marketpleysi  *(Credit Karma)*
- Ball darajasiga qarab mos kredit/karta takliflari (banklar bilan hamkorlikda).
  Approval Odds (№5) asosida.

#### 20. Zakat kalkulyatori  *(Karmon AI)*
- O'zbekiston auditoriyasiga mos qo'shimcha; `loan`/aktivlar hisobidan.

---

## 4. Amalga oshirish xaritasi (fazalar)

| Faza | Muddat | Ish qamrovi |
|---|---|---|
| **Faza 1 — "Ball shaffofligi"** | 2–3 hafta | P0 #1–4: simulyator, faktor tahlili, tarix trendi, ball alertlari |
| **Faza 2 — "Tez kiritish + nazorat"** | 1–2 oy | P1 #5–9: Approval Odds, ovozli kiritish, OCR, fiskal QR, byudjet+alertlar |
| **Faza 3 — "Moliyaviy o'sish"** | 3–6 oy | P2 #10–16: avto-kategoriya, maqsadlar, kalkulyator, net worth, Mini App, eksport, kredit yo'l xaritasi |
| **Faza 4 — "Ekosistema"** | 6+ oy | P3 #17–20: karta sinxron, Security Center, marketpleys, Zakat |

## 5. UX tamoyillari (har ikkala platformadan o'rganish)

1. **"Soft-pull" xabari** — ballni istalgancha tekshirish mumkinligi va bu ballga
   ta'sir qilmasligi haqida doimiy eslatma (Credit Karma).
2. **Tushuntiriladigan ball** — raqam emas, "nega" (faktorlar, simulyator) (Credit Karma).
3. **Harakatga undash** — har bir tahlil "keyingi qadam" bilan tugaydi ("+N ball
   uchun X qiling") (Credit Karma).
4. **Ishonch/transparens** — ma'lumotlar xavfsizligi va "biz pulingizni
   saqlamaymiz" kabi ochiq pozitsiya (Karmon AI).
5. **Kiritish qulayligi** — ovoz/chek/QR — "3 soniyada tranzaksiya" (Karmon AI).
6. **Telegram'da bo'lish** — foydalanuvchi qayerda bo'lsa, xizmat u yerda (Karmon AI).

---

*Manbalar: karmon.ai (2026-08), creditkarma.com (2026-08).*


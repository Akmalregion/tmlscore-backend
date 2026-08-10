# TMLScore — Closed Beta User Guide

> Phase 6. This is a **limited closed beta** for invited users. Data and
> numbers may change. TML Score is a **demo platform, not a licensed credit
> bureau or a lender** — nothing on this site is a bank approval or an offer.

## 1. Ro'yxatdan o'tish / kirish

1. Saytda **«Ro'yxatdan o'tish»** yorlig'ini oching.
2. Ism, familiya, email, telefon, tug'ilgan sana, pasport raqami va oylik
   daromadni kiriting (kamida 8 belgidan iborat parol).
3. Ro'yxatdan o'tgach tizim avtomatik kiritadi — **Kredit ball** va
   **Moliyaviy profil** darhol ochiladi.

Demo (sinov) hisoblar login ekranidagi yorliqlar orqali to'ldiriladi
(parol: `Demo1234!`). Demo hisoblar faqat ko'rgazma uchun.

## 2. Tranzaksiyalar qo'shish

- **Tranzaksiyalar → «+ Yangi tranzaksiya»** — qo'lda kirim/chiqim qo'shish.
- **CSV import** — `date, amount, type (income|expense)` ustunli CSV shablonni
  yuklab olib to'ldiring va yuklang. Duplikatlar avtomatik o'tkazib yuboriladi.
- SMS import: bank SMS matnini tashlang — tizim uni tranzaksiyaga aylantiradi.

Tranzaksiyalar ma'lumoti qanchalik to'liq bo'lsa, ball va tavsiyalar shunchalik
ishonchli bo'ladi.

## 3. Kredit ball va nima uchun shunday

- Ball **300–850** oraliqda, **shaffof qoidalar** (rule engine) asosida
  hisoblanadi: daromad barqarorligi, chiqim/tejamkorlik nisbati, qarz yuki
  (DTI), to'lov intizomi va ma'lumot chuqurligi.
- «Nega aynan bu ball?» bloki har bir omil ta'sirini tushuntiradi.
- **TML Score litsenziyali kredit byuro balli emas** — bu shaxsiy tahlil
  ko'rsatkichi, bank qaroriga teng emas.

## 4. Moliyaviy salomatlik va profil

- **Moliyaviy profil** — daromad, DTI, net worth, jamg'arma va intizomning
  yagona snapshot'i.
- **Moliyaviy salomatlik** — 5 ustun (likvidlik, qarz yuki, tejamkorlik, ball,
  ma'lumot sifati) bo'yicha umumiy baho.
- **Financing readiness / Approval Odds** — faqat ko'rsatkich
  (**bank tasdig'i emas**).

## 5. Zakot va Islomiy kalkulyatorlar

- **Zakot** — sof aktivlardan (balans + jamg'arma − qarzlar) 2.5% hisob,
  85g oltin nisobi ma'lumot uchun.
- **Murabaha / Ijara** — foizsiz (riba-free) ta'limiy hisoblar: ochiq ustama,
  bo'lib to'lash jadvali. Natija **illustrative quote**, **tasdiqlangan kredit
  yoki taklif (offer) emas**.
- Shariah compliance indikatori — diniy hukm (fatvo) emas, axborot uchun.

## 6. Shartnoma loyihasi → ko'rib chiqish (simulyatsiya)

1. Murabaha/Ijara kalkulyatorida hisoblab **«Loyiha sifatida saqlash»**.
2. «Shartnomalar» ro'yxatidan **«Ko'rib chiqishga yuborish»**.
3. Status oqimi: `draft → submitted → under_review → approved_sim | rejected`.
4. **Bu bank qarori, fatvo yoki moliyalashtirish (funding) emas** —
   `approved_sim` faqat mahsulot simulyatsiyasi.

## 7. Muammo bo'lsa

- Xato/xatoliklar haqida administratorga yozing (support kontakt:
  `.env` dagi `SUPPORT_EMAIL` — beta boshlanishida e'longa qo'yiladi).
- O'z hisobingiz xavfsizligi uchun **Security Center** (sessiyalar, barcha
  qurilmalardan chiqish, parol almashtirish, audit tarixi) bo'limidan
  foydalaning.

---
Eslatma: bu **closed beta** — ma'lumotlar o'zgarishi mumkin. Haqiqiy
moliyalashtirish, marketplace yoki bank integratsiyasi hali yo'q.

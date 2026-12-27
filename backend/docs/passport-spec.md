# Hudud pasporti va AKM pasporti — spetsifikatsiya

Loyiha egasining talabi (2026-12-27): «Tashkilotlar» sahifasida avval faqat viloyatlar chiqadi; viloyat → tuman → AKM
bo'yicha ichma-ich kiriladi va har bosqichda katta, to'liq ekranli **pasport** ko'rinadi. Maydonlar — «Блоклар.docx»;
ma'lumoti yo'q maydon bo'sh turadi, lekin tahrirlanadi. AKM manzillari xaritada; AKMlar sigla bo'yicha kiradi.

## 1. Tushunchalar

1. **Tuman (shahar) hududi** — `organizations.District` (hudud + nom). Bitta hududda bir nechta AKM bo'lishi mumkin: «Kattaqo'rg'on»
   → Kattaqo'rg'on SHAKM va Kattaqo'rg'on TAKM. Nom — AKM qisqa nomidan «TAKM» / «SHAKM» qo'shimchasisiz. Tuman darajasidagi
   tashkilot saqlanganda hududi avtomatik biriktiriladi; boshqa viloyatga ko'chirilsa — o'sha viloyatdagi shu nomli hududga.
   Keyin nomi o'zgarsa hudud o'zgarmaydi (admin'da tuzatiladi).
2. **Pasport** uch xil: `region` (viloyat), `district` (tuman / shahar), `organization` (bitta AKM). Milliy kutubxona hech qaysi hudud
   pasportiga kirmaydi; arxivlangan AKM hisobga olinmaydi.
3. **Sigla** — AKMning 3 harfli kodi (`Organization.sigla`, unikal, katta lotin harflari). AKM foydalanuvchining logini — sigla
   (login registrga sezgir emas: `XAA` = `adl`).
4. **Xarita havolasi** — `Organization.map_url` (hujjatda berilgan havola). «Xaritada ochish» Google Maps'da koordinatani ochadi; havola faqat koordinata bo'lmaganda ishlatiladi. Koordinata qo'lda o'zgartirilsa, eskirgan havola o'chadi.

## 2. Maydonlar

`kind`: `int` — butun son, `decimal` — kasr (2 xonagacha), `flag` — AKMda ha / yo'q, hududda «nechta AKM», `formula` — hisoblanadi
(tahrirlanmaydi), `system` — reestrdan (tahrirlanmaydi).

| Blok | Maydonlar (kalit) | Avtomatik manba |
|---|---|---|
| Asosiy ma'lumotlar | `population` aholi soni; `orgCount` AKMlar (faqat hududda, system); `buildings` binolar; `rooms` xonalar; `fund` jami fond; `users` foydalanuvchilar; `coverage` aholi qamrovi = users ÷ population × 100 | AKM: BINO 1, profil; viloyat: hududlar ma'lumotnomasi. BINO 2, savolnomadagi binolar soni. FOND 1. FOYD 3.1 + 3.2 (bo'lmasa 1.1…1.5, bo'lmasa 4.1 + 4.2) |
| Bino | `mainBuildings` asosiy, `extraBuildings` qo'shimcha; `overhaul` kapital ta'mir talab qiladi; `emergency` avariya holatida; `adapted` moslashtirilgan obyektlar; `accessible` nogironligi bo'lganlar uchun sharoit; `area` umumiy maydon | binolar soni (birinchisi — asosiy); BINO 10.6, bo'lmasa savolnoma «Binoning texnik holati»; BINO 5; BINO 10.7, bo'lmasa savolnoma; BINO 7.1, profil |
| Moddiy-texnik baza | `computers` kompyuterlar; `oldComputers` eskirgan; `seats` o'rinlar; `internet` internet ulangan | MTB 1, profil; —; BINO 9, profil; MTB 2, bo'lmasa savolnoma «Internet turi» |
| Fond | `fund`; `newItems` yangi kelib tushgan; `fundPer1000` = fund ÷ population × 1000; `renewal` = newItems ÷ fund × 100 | FOND 1; FOND 2.1 + 2.2 + 2.3 |
| Kadrlar | `staffUnits` shtat birligi; `staffActual` amaldagi; `libraryEducated` kutubxona ma'lumotli; `vacancies` bo'sh ish o'rinlari; `trained` malaka oshirganlar | «Xodimlar» moduli (tashkilotda xodim yoki shtat kiritilgan bo'lsa), bo'lmasa KADR 1, 2, 5.1 + 5.3, 3, 7.1 |
| Xizmat ko'rsatish | `users`; `visits` tashriflar; `issued` berilgan resurslar; `visitsPerUser` = visits ÷ users | XIZMAT 1, 2 (uch ustun yig'indisi) |
| Raqamlashtirish | `eResources`; `catalogued` elektron katalogga kiritilgan; `catalogCoverage` = catalogued ÷ fund × 100; `digitized`; `eServices` | — (qo'lda) |
| Madaniy-ma'rifiy tadbirlar | `events`; `participants`; `youthParticipants`; `outreachEvents` sayyor | — (qo'lda) |
| Moliya | `budget` ajratilgan, mln so'm; `spent` sarflangan, mln so'm; `absorption` o'zlashtirilgan = spent ÷ budget × 100; `fundBudget` fond uchun mablag' | —; —; formula; FOND 3.1 + 3.2 + 3.3 |

Hisobot qiymatlari — har AKM va shakl bo'yicha eng oxirgi davrdagi **qabul qilingan** hisobotdan (21-invariant).

## 3. Qiymat qanday aniqlanadi

1. AKM: qo'lda kiritilgan qiymat bo'lsa — o'sha; bo'lmasa avtomatik; bo'lmasa bo'sh (`null`).
2. Tuman: qo'lda kiritilgan bo'lsa — o'sha; bo'lmasa AKMlari yig'indisi (bo'shlari qo'shilmaydi; hammasi bo'sh — `null`).
3. Viloyat: qo'lda kiritilgan bo'lsa — o'sha; bo'lmasa viloyat AKMi + tumanlar qiymatlari yig'indisi (tumanda qo'lda kiritilgan qiymat
   ham hisobga olinadi). `population` — qo'lda, bo'lmasa hududlar ma'lumotnomasi, bo'lmasa tumanlar yig'indisi (viloyat AKMi
   aholisi — butun viloyat, shuning uchun qo'shilmaydi).
4. `flag` hududda — «ha» bo'lgan AKMlar soni.
5. `filled` / `total` — nechta AKMda qiymat bor. Tumanda qo'lda kiritilgan qiymat uning hamma AKMlarini to'ldirilgan qiladi.
6. Formula o'sha darajaning yakuniy qiymatlaridan hisoblanadi; bittasi bo'sh yoki maxraj 0 bo'lsa — `null`.
7. Har maydonda `source` (`manual`, `report`, `building`, `staff`, `profile`, `registry`, `sum`, `formula`, `null`) va `auto` — qo'lda
   kiritilgani olib tashlansa chiqadigan qiymat.

## 4. API

| Yo'l | Usul | Kimga | Nima |
|---|---|---|---|
| `/api/passports/regions` | GET | boshqaruvchi, rahbar | viloyatlar (AKM, tuman soni, aholi, fond, foydalanuvchi, xaritadagi AKMlar) va qidiruv uchun barcha AKMlar |
| `/api/passports/regions/{id}`, `/api/passports/districts/{id}` | GET | boshqaruvchi, rahbar | hudud pasporti: bloklar, tumanlar (viloyatda), AKMlar (manzil, koordinata, havola) |
| `/api/passports/organizations/{id}` | GET | hamma; AKM — o'z qamrovi, tashqarisi 404 | AKM pasporti |
| yuqoridagi uchtasi | PATCH | boshqaruvchi | `{version, values: {kalit: son | true/false | null}}` |

PATCH: faqat yuborilgan kalitlar o'zgaradi; `null` — qo'lda kiritilgan qiymat olib tashlanadi (avtomatik qiymat qaytadi). `version` —
o'qilgan versiya (yozuv yo'q bo'lsa 0), mos kelmasa 409 va hech narsa yozilmaydi. Noma'lum kalit, formula / system maydon, manfiy
son, butun maydonga kasr, AKMda `flag`ga son — 400. Hududda `flag` — son. Har o'zgarish auditda: `passport.update`.

## 5. Yuklash buyruqlari

1. `manage.py import_org_directory <json> [--dry-run]` — sigla, manzil, koordinata, havola. Idempotent. Bo'sh maydonlarni to'ldiradi;
   mavjud (savolnomadan yoki qo'lda kiritilgan) manzil va koordinataga tegmaydi, farqini hisobotda aytadi. Sigla — hujjatdagisi.
   Koordinata O'zbekistondan tashqarida, havola `http(s)` emas yoki kod bazada yo'q bo'lsa — buyruq to'xtaydi, hech narsa yozilmaydi.
   Fayl repozitoriyga kirmaydi (`resources/`).
2. `manage.py create_sigla_users --out <fayl.csv> [--dry-run]` — siglasi bor har faol AKM uchun logini sigla bo'lgan AKM foydalanuvchi
   yaratadi (allaqachon bo'lsa — tegmaydi). Tasodifiy parollar faqat shu yangi faylga yoziladi: ekranga ham, auditga ham chiqmaydi.
   Mavjud faylni ustidan yozmaydi. Sigla logini boshqa tashkilot foydalanuvchisida bo'lsa — to'xtaydi.

## 6. Ko'rinish

Hudud va AKMning yagona sahifasi — pasport: tizimning istalgan joyida (respublika paneli, reyting, qidiruv) hudud yoki AKM bosilsa, shu yer ochiladi.
Eski `/leader/regions/<id>` va `/leader/orgs/<id>` manzillari pasportga yo'naltiriladi (`frontend/next.config.ts`).

1. `/manager/organizations`, `/leader/organizations`: faqat viloyatlar kartalari va barcha AKMlar bo'yicha qidiruv (nomi, siglasi, tumani).
2. `?region=<id>` → viloyat pasporti, `?district=<id>` → tuman pasporti, `?org=<id>` → AKM. Eski `?org=` va `?tab=moderation`
   havolalari ishlaydi; `?tab=all` — barcha tashkilotlar jadvali (yangi tashkilot, ko'chirish, arxivlash, eksport). Ichkariga kirganda sahifa to'liq kenglikda, yon menyu yig'ilgan; «To'liq ekran» tugmasi bor.
3. AKM sahifasi: birinchi tab — «Pasport», keyin profil bo'limlari alohida tablarda (Suratlar, Bino va jihozlar, Asosiy, Rahbar, Manzil, Aloqa, Ijtimoiy tarmoqlar, Ko'chma punktlar), so'ng Foydalanuvchilar, Hisobotlar tarixi, Ball, O'zgarishlar. Suratlar «Pasport»da ham ko'rinadi. Yon daraxt yo'q.
   Hisobotlar tarixida yuborilgan hisobot davri bosilsa — hisobot ochiladi (rahbar — o'qish, boshqaruvchi — ko'rib chiqish).
4. Xarita — OpenStreetMap (Leaflet): AKM nuqtalari, bosilganda nomi, manzili, «Xaritada ochish» va pasportiga o'tish. CSP'da faqat
   `https://tile.openstreetmap.org` rasmlariga ruxsat.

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
| Fond | `fund`; `newItems` yangi kelib tushgan; `purchased` sotib olingan; `fundPerCapita` = fund ÷ population; `fundPer1000` = fund ÷ population × 1000; `renewal` = newItems ÷ fund × 100; `fundTurnover` = issued ÷ fund | FOND 1; FOND 2.1 + 2.2 + 2.3; FOND 2.2 |
| Kadrlar | `staffUnits` shtat birligi; `staffActual` amaldagi; `libraryEducated` kutubxona ma'lumotli; `vacancies` bo'sh ish o'rinlari; `trained` malaka oshirganlar; `specialistShare` = libraryEducated ÷ staffActual × 100; `vacancyRate` = vacancies ÷ staffUnits × 100 | «Xodimlar» moduli (tashkilotda xodim yoki shtat kiritilgan bo'lsa), bo'lmasa KADR 1, 2, 5.1 + 5.3, 3, 7.1 |
| Xizmat ko'rsatish | `users`; `visits` tashriflar; `issued` berilgan resurslar; `visitsPerUser` = visits ÷ users; `visitsPer1000` = visits ÷ population × 1000; `issuedPerUser` = issued ÷ users | XIZMAT 1, 2 (uch ustun yig'indisi) |
| Raqamlashtirish | `eResources`; `catalogued` elektron katalogga kiritilgan; `catalogCoverage` = catalogued ÷ fund × 100; `digitized`; `eServices` | — (qo'lda) |
| Madaniy-ma'rifiy tadbirlar | `events`; `participants`; `youthParticipants`; `outreachEvents` sayyor | — (qo'lda) |
| Moliya | `budget` ajratilgan, mln so'm; `spent` sarflangan, mln so'm; `absorption` o'zlashtirilgan = spent ÷ budget × 100; `fundBudget` fond uchun mablag'; `purchasedPerMillion` = purchased ÷ fundBudget | —; —; formula; FOND 3.1 + 3.2 + 3.3 |

Formulalar — «Формулалар.docx» (loyiha egasi, 2026-12-27), 9 ta: `coverage`, `visitsPer1000`, `issuedPerUser`, `fundTurnover`,
`fundPerCapita`, `purchasedPerMillion`, `renewal`, `specialistShare`, `vacancyRate`. Qolganlari — «Блоклар.docx»dan. Hujjatdagi
«ажратилган маблағ (млн сўм)» — FOND shaklining 3-qatori «Ajratilgan mablag'» (`fundBudget`), chunki «Сотиб олинган» ham shu
shaklda (2.2); «мутахассис ходимлар» — `libraryEducated` (KADR 5.1 + 5.3, «mutaxassis»).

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
| `/api/passports/regions/{id}`, `/api/passports/districts/{id}` | GET | boshqaruvchi, rahbar; viloyat AKM — faqat o'z viloyati va uning tumanlari (boshqasi, tuman AKMga esa hammasi — 404) | hudud pasporti: bloklar, tumanlar (viloyatda), AKMlar (manzil, koordinata, havola) |
| `/api/passports/organizations/{id}` | GET | hamma; AKM — o'z qamrovi, tashqarisi 404 | AKM pasporti |
| yuqoridagi uchtasi | PATCH | boshqaruvchi; AKM — faqat o'z tashkiloti pasporti (4.1) | `{version, values: {kalit: son | true/false | null}, confirmed?}` |
| `/api/organizations/{id}/confirm` | POST | AKM — faqat o'z tashkiloti | ma'lumotlar to'g'riligini tasdiqlash (4.1); javob — `confirmation` |

PATCH: faqat yuborilgan kalitlar o'zgaradi; `null` — qo'lda kiritilgan qiymat olib tashlanadi (avtomatik qiymat qaytadi). `version` —
o'qilgan versiya (yozuv yo'q bo'lsa 0), mos kelmasa 409 va hech narsa yozilmaydi. Noma'lum kalit, formula / system maydon, manfiy
son, butun maydonga kasr, AKMda `flag`ga son — 400. Hududda `flag` — son. Har o'zgarish auditda: `passport.update`.

### 4.1. AKM tahriri va tasdiqlash

Loyiha egasi (2026-12-27): kutubxona ma'lumotini AKMning o'zi to'ldiradi va «to'g'ri kiritdim» deb tasdiqlaydi — to'g'riligiga
o'zi javobgar. Ayniqsa «Bino va jihozlar».

1. AKM faqat o'z tashkiloti pasportini va bino ma'lumotini (docs/org-building-spec.md 4.2) o'zgartiradi. Qamrovidagi boshqa tashkilot
   (viloyat AKMga — tumani) — 403, qamrovdan tashqarisi — 404.
2. AKM saqlaganda `confirmed: true` majburiy, aks holda 400 (`errors.confirmed`) va hech narsa yozilmaydi. Saqlash bilan birga
   tasdiq ham yoziladi. O'zgarish bo'lmasa ham, `POST …/confirm` bilan borini tasdiqlash mumkin.
3. Tasdiq — `DataConfirmation` (tashkilotda bitta yozuv): `confirmed_by`, `confirmed_at`, `is_current`. Har tasdiq auditda:
   `organization.confirm`.
4. Tasdiqdan keyin ma'lumotni boshqaruvchi (pasport, bino, profil) yoki savolnoma importi o'zgartirsa — `is_current = false`: AKM qayta
   tekshirib, qayta tasdiqlaydi. O'zgarishsiz saqlash tasdiqni bekor qilmaydi. AKMning o'z ishi (qabul qilingan «Bino» hisoboti,
   boshqaruvchi tasdiqlagan profil so'rovi) ham bekor qilmaydi.
5. AKM pasporti javobida `confirmation`: `{confirmedAt, confirmedBy, current}` yoki `null` (hech qachon tasdiqlanmagan; hudud
   pasportida doim `null`).
6. Ekranda tasdiq holati alohida ko'rsatilmaydi (loyiha egasi, 2026-12-27): ma'lumotni kiritgan admin saqlashda tasdiqlaydi va javobgar
   o'zi — «tasdiqlanmagan» degan ogohlantirish yo'q. Kim va qachon kiritgani — «Oxirgi tahrir» qatorida va auditda.
7. Profil maydonlari (rahbar, manzil, aloqa…) avvalgidek boshqaruvchi moderatsiyasidan o'tadi.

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
   havolalari ishlaydi; `?tab=all` — barcha tashkilotlar jadvali (yangi tashkilot, ko'chirish, arxivlash, eksport). Sahifa to'liq kenglikda, yon menyu boshqa sahifalardagidek qoladi; «To'liq ekran» tugmasi bor.
3. AKM sahifasi: birinchi tab — «Pasport», keyin profil bo'limlari alohida tablarda (Suratlar, Bino va jihozlar, Asosiy, Rahbar, Manzil, Aloqa, Ijtimoiy tarmoqlar, Ko'chma punktlar), so'ng Foydalanuvchilar, Hisobotlar tarixi, Ball, O'zgarishlar. Suratlar «Pasport»da ham ko'rinadi. Yon daraxt yo'q.
   Hisobotlar tarixida yuborilgan hisobot davri bosilsa — hisobot ochiladi (rahbar — o'qish, boshqaruvchi — ko'rib chiqish).
   AKMda «Kutubxona profili» (`/akm/profile`) — o'z tashkilotining xuddi shu sahifasi: tahrirlash va profil to'liqligi
   bilan. «Ball» va «Foydalanuvchilar» tablari AKMga ko'rsatilmaydi. Viloyat AKMda «Hudud pasporti» (`/akm/organizations`) — o'z
   viloyati, tumanlari va AKMlari, faqat o'qish.
4. Xarita — OpenStreetMap (Leaflet): AKM nuqtalari, bosilganda nomi, manzili, «Xaritada ochish» va pasportiga o'tish. CSP'da faqat
   `https://tile.openstreetmap.org` rasmlariga ruxsat.

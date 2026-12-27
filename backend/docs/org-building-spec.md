# Tashkilot binosi ma'lumotlari va «Bino» hisobotini oldindan to'ldirish

Loyiha egasi (2026-12-11): bino haqidagi ma'lumotlar kam o'zgaradi. Ular hisobot sifatida ham kiritiladi, lekin
tashkilotning o'ziga ham biriktiriladi va tashkilot sahifasida ko'rinadi. Admin «Hisobot yuborish» qilganda AKM «Bino»
shaklini oldingi ma'lumotlar bilan to'ldirilgan holda ochadi, faqat o'zgarganini tuzatib yuboradi. Avval import qilingan
savolnomalar shu tartibga o'tkaziladi.

Loyiha egasi (2026-12-20): boshqaruvchi «Bino va jihozlar» bo'limini qo'lda tahrirlay oladi va yangi maydon qo'sha
oladi; yangi maydon — qo'lda yoziladigan matn (1.3, 4.2).

Loyiha egasi (2026-12-27): bu bo'limni AKMning o'zi ham to'ldiradi — faqat o'z tashkilotinikini va to'g'riligini tasdiqlab
(docs/passport-spec.md 4.1). Quyida «boshqaruvchi tahriri» deyilgan qoidalar AKM tahririga ham tegishli.

## 1. Ma'lumotlar

### 1.1. Tashkilotga biriktirilgan shakl qiymatlari — `OrganizationFormData`

- Har tashkilotda har bir bog'langan shakl kodi uchun bitta yozuv (`organization`, `form_code` — yagona).
- Bog'langan shakllar: `organizations.building.LINKED_FORMS = ("BINO",)`.
- `values` — hisobot qiymatlari bilan bir xil ko'rinishda: `{qator kodi: {ustun yo'li: qiymat}}`. Fayl ustunlari
  saqlanmaydi: suratlar tashkilot suratlarida turadi.
- `source`:
  - `import` — savolnomadan;
  - `report` — qabul qilingan hisobotdan;
  - `manual` — boshqaruvchi qo'lda tahrirlagan.
- `note` — manba nomi (fayl yoki e'lon nomi; `manual` — tahrirlagan boshqaruvchining ismi), `submission_id` — hisobot (faqat `report`; bog'liqlik yo'nalishi uchun
  tashqi kalit emas, son).
- Yozish faqat `organizations/building.py` orqali, audit `organization.form_data` bilan. Bu yozuv tashkilot profilining
  «O'zgarishlar tarixi»da ko'rsatilmaydi.

### 1.2. Savolnoma (hujjat) — `BuildingQuestionnaire`

- Har bir import qilingan fayl uchun bitta yozuv (`organization`, `source` — fayl nomi, yagona).
- `sections` — `[{"title": bo'lim, "rows": [[qator, qiymat], …]}]`, hujjatdagi tartibda.
- Matn lotinga o'giriladi. Bo'sh qatorlar va namuna matnlari tashlanadi: «-», «матн», «Маълумот» sarlavha qatori.
- Bir tashkilotda bir nechta bino (fayl) bo'lsa, hammasi saqlanadi.
- `edited_by`, `edited_at` — boshqaruvchi tahrirlagan bo'lsa: kim va qachon (import qilingan holatida — bo'sh).

### 1.3. Qo'shimcha maydonlar

- Boshqaruvchi qo'shgan, hujjatda ham, shaklda ham yo'q maydonlar: nomi va qiymati — erkin matn. Faqat shu
  tashkilotga tegishli.
- Alohida jadval emas: `BuildingQuestionnaire` yozuvi, `source = "Qo'lda kiritilgan"` (`building.MANUAL_SOURCE`),
  tashkilotda bittadan ko'p emas. Savolnomasi yo'q tashkilotda ham ochiladi.

## 2. Yangilanish qoidalari

1. Savolnoma importi (`import_buildings`) bog'langan shaklga qiymat yozadi, faqat yozuvning manbasi `report` yoki
   `manual` bo'lmasa. Qabul qilingan hisobot va boshqaruvchi yozgani savolnomadan ishonchliroq deb hisoblanadi. Import o'z qiymatlarini
   ustiga yozadi (birlashtiradi). Qayta import hech narsani o'zgartirmaydi.
2. Bog'langan shakldagi hisobot qabul qilinganda (`submissions.transitions._accept`) tashkilot yozuvi shu hisobotning
   qiymatlari bilan almashtiriladi: `source = report`. Fayl ustunlari va bo'sh qiymatlar olinmaydi. Amal bilan bitta
   tranzaksiyada.
   Yozuv `manual` bo'lsa ham almashtiriladi: qabul qilingan hisobot — yangiroq.
3. Savolnoma yozuvi har importda faylning joriy mazmuni bilan yangilanadi (o'zgarmagan bo'lsa — tegilmaydi).
   Boshqaruvchi tahrirlagan yozuvga (`edited_at` bor) import tegmaydi va buni chiqishda aytadi.
4. Boshqaruvchi tahriri (4.2) yozuvni to'liq almashtiradi. Oldingi va keyingi mazmun audit jurnalida to'liq qoladi —
   olib tashlangan maydon ham yo'qolmaydi. Mazmun o'zgarmagan bo'lsa — hech narsa yozilmaydi.

## 3. Savolnoma → «Bino» shakli (faqat hujjatda aniq yozilgani)

| Shakl qatori / ustuni | Savolnoma | Qoida |
|---|---|---|
| `3.1` / `son` — Bino qurilgan yil | Бино маълумотлари → «Қурилган йили» | matnda bitta yil bo'lsa; oraliq («1961-1966») — yozilmaydi |
| `3.2` / `son` — Oxirgi ta'mirlangan yil | «Охирги таъмирланган йил» | xuddi shunday |
| `5` / `moslashgan` | «Бино ташкилот фаолиятига мос келиши» | «мос келади», «ҳа» → «Moslashgan»; «мос келмайди», «йўқ» → «Moslashmagan» (bo'shliq va imlo xatosi farq qilmaydi); «қисман» — yozilmaydi |
| `7.1` / `maydon` — Binoning umumiy maydoni | Бино → «Умумий майдон» (bo'lmasa Кадастр) | `profile.building.areaM2` qoidasi, 1 kasr xonasigacha; noaniq son («157/1 m²», «1.252 m²») — yozilmaydi |

Bino holati baholari (`10.x`) savolnomadagi «яхши / ўрта» bilan mos kelmaydi (shakl — 4 bosqichli baho), shuning uchun
olinmaydi. Ular hujjat jadvalida (1.2) ko'rinadi. Bir tashkilotda bir nechta fayl bo'lsa, shakl qiymatlari profil kabi
asosiy binodan olinadi (`docs/org-import-spec.md`).

## 4. API

### 4.1. O'qish

`GET /api/organizations/{id}/building` — istalgan rol; tashkilot qamrovda bo'lmasa (`can_read_org` yolg'on) — 404.

```json
{
  "forms": {"BINO": {"values": {…}, "source": "import", "note": "…docx", "updatedAt": "…", "version": 1}},
  "questionnaires": [{"id": "7", "version": 1, "source": "…docx", "manual": false, "editedBy": null, "editedAt": null,
                      "updatedAt": "…", "sections": [{"title": "…", "rows": [["…", "…"]]}]}]
}
```

`manual` — «Qo'shimcha maydonlar» yozuvi (1.3).

### 4.2. Tahrirlash

`PATCH /api/organizations/{id}/building` — boshqaruvchi; AKM — faqat o'z tashkiloti va tanada `confirmed: true` bilan. Javob — 4.1 dagi to'liq ko'rinish. Tanada ikkitadan
kamida bittasi (ikkalasi bo'lsa — bitta tranzaksiyada):

```json
{
  "form": {"code": "BINO", "version": 1, "values": {"7.1": {"maydon": 443.6}}},
  "questionnaire": {"id": "7", "version": 1, "sections": [{"title": "…", "rows": [["nomi", "qiymati"]]}]}
}
```

- `form` — bog'langan shakl qiymatlari to'liq (yuborilmagan katak — olib tashlangan). `code` — faqat bog'langan shakl.
  `version` — mijoz o'qigan versiya, yozuv yo'q bo'lsa — `0`. Qiymat — matn, son, mantiqiy yoki matnlar ro'yxati;
  bo'sh qiymat saqlanmaydi. Natija: `source = manual`, `note` — boshqaruvchining ismi, `submission_id` — bo'sh.
- `questionnaire` — yozuvning to'liq mazmuni. `id: null` va `version: 0` — «Qo'shimcha maydonlar» yozuvi yaratiladi
  (bor bo'lsa — 409 `conflict`). Maydon nomi va qiymati — matn. Nomi ham, qiymati ham bo'sh qator va nomsiz bo'sh
  bo'lim tashlanadi; qiymati bor, nomi yo'q qator — 400. Nomi bor, qiymati bo'sh qator saqlanadi.
- Chegaralar: 50 bo'lim, jami 500 qator, bo'lim nomi 200, maydon nomi 300, qiymat 5000 belgi.
- Xatolar tartibi: rol (403) → tashkilot / yozuv (404; boshqa tashkilotning savolnomasi ham 404) → AKMda egalik (403) → tana (400) →
  `version` (409 `conflict`).
- Shakl ustunining turi (son / ro'yxat) serverda tekshirilmaydi (`organizations` shakllarni bilmaydi): mijoz sonli
  ustunga faqat son, ro'yxatli ustunga faqat variantlardan birini yuboradi, aks holda oldindan to'ldirilgan hisobot
  katagi yaroqsiz bo'lib qoladi.
- Audit: `organization.form_data`, `organization.questionnaire` — kim, oldingi va keyingi mazmun bilan.

### 4.3. Sahifa

Tashkilot sahifasi, «Bino va jihozlar» bo'limi. Shakl qatorlari nomlari joriy e'lon qilingan «Bino» shaklidan olinadi;
savolnoma — bo'limlar bo'yicha jadval. Boshqaruvchida uch joyda «Tahrirlash»:

- «Qo'shimcha maydonlar» — nomi va qiymati qo'lda yoziladi, «Maydon qo'shish»; boshqa rollarda faqat to'ldirilgan bo'lsa
  ko'rinadi;
- «Bino ma'lumotlari» (shakl) — son, ro'yxat va matn kataklari;
- har bir savolnoma — maydon nomi va qiymati matn, maydon va bo'lim qo'shish, maydonni olib tashlash.

AKM o'z tashkilotinikini xuddi shunday tahrirlaydi, har saqlashda tasdiqlab. Rahbar, viloyat AKM (tumaninikini) — faqat o'qiydi.

## 5. Hisobotni oldindan to'ldirish

`GET /api/submissions/{id}/prefill-source` (bor endpoint) bog'langan shakl uchun ikki manbadan yangisini qaytaradi:

1. shu tashkilotning shu kodli boshqa e'londagi oxirgi yuborilgan hisoboti;
2. tashkilot yozuvi (1.1).

Javobga qo'shiladi: `kind` (`report` / `organization`) va `auto` (bog'langan shakl uchun `true`).

`auto = true` bo'lsa va hisobot `not_started` holatida, qiymatlari bo'sh bo'lsa, frontend ochilganda qiymatlarni
o'zi qo'yadi (avtosaqlash saqlaydi) va xabar ko'rsatadi: «Oldingi ma'lumotlar bilan to'ldirildi — tekshirib,
o'zgarganini tuzating». Boshqa shakllarda — avvalgidek, faqat tugma.

## 6. Testlar (shu spetsifikatsiyadan)

- import: shakl qiymatlari va savolnoma yoziladi; qayta import — o'zgarishsiz; manba `report` bo'lsa shakl
  qiymatlariga tegilmaydi (savolnoma baribir yangilanadi).
- qabul qilish: «Bino» hisoboti qabul qilinsa, tashkilot yozuvi `report` bo'ladi, fayl ustuni yo'q; boshqa shakl
  qabul qilinsa — yozuv yo'q.
- `prefill-source`: oldingi hisobot bo'lmasa — tashkilot yozuvi (`kind = organization`, `auto = true`); ikkalasi bo'lsa —
  yangisi; bog'lanmagan shaklda `auto = false` va tashkilot yozuvi ishlatilmaydi.
- `GET /organizations/{id}/building`: qamrovda — 200; qamrovdan tashqarida — 404; tizimga kirmagan — 401.
- `PATCH …/building` (4.2): faqat boshqaruvchi (AKM, rahbar — 403); qiymat va qatorlar almashadi, manba `manual`,
  audit oldingi mazmun bilan; «Qo'shimcha maydonlar» yaratiladi va ikkinchisi yaratilmaydi; eskirgan `version` — 409,
  hech narsa yozilmaydi; boshqa tashkilot savolnomasi — 404; nomsiz qiymat, noma'lum kalit, bog'lanmagan shakl, chegaradan
  oshish — 400; o'zgarishsiz saqlash — audit va versiya o'zgarmaydi.
- tahrirlangan yozuvlarga qayta import tegmaydi; hisobot qabul qilinsa, `manual` yozuv ham almashadi; `manual` yozuv
  yangi «Bino» hisobotini oldindan to'ldiradi.
- savolnoma → shakl qoidalari (3-bo'lim): bitta yil / oraliq, «мос келади» / «қисман», maydon.

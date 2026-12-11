# Tashkilot binosi ma'lumotlari va «Bino» hisobotini oldindan to'ldirish

Loyiha egasi (2026-12-11): bino haqidagi ma'lumotlar kam o'zgaradi. Ular hisobot sifatida ham kiritiladi, lekin
tashkilotning o'ziga ham biriktiriladi va tashkilot sahifasida ko'rinadi. Admin «Hisobot yuborish» qilganda AKM «Bino»
shaklini oldingi ma'lumotlar bilan to'ldirilgan holda ochadi, faqat o'zgarganini tuzatib yuboradi. Avval import qilingan
savolnomalar shu tartibga o'tkaziladi.

## 1. Ma'lumotlar

### 1.1. Tashkilotga biriktirilgan shakl qiymatlari — `OrganizationFormData`

- Har tashkilotda har bir bog'langan shakl kodi uchun bitta yozuv (`organization`, `form_code` — yagona).
- Bog'langan shakllar: `organizations.building.LINKED_FORMS = ("BINO",)`.
- `values` — hisobot qiymatlari bilan bir xil ko'rinishda: `{qator kodi: {ustun yo'li: qiymat}}`. Fayl ustunlari
  saqlanmaydi: suratlar tashkilot suratlarida turadi.
- `source`:
  - `import` — savolnomadan;
  - `report` — qabul qilingan hisobotdan.
- `note` — manba nomi (fayl yoki e'lon nomi), `submission_id` — hisobot (faqat `report`; bog'liqlik yo'nalishi uchun
  tashqi kalit emas, son).
- Yozish faqat `organizations/building.py` orqali, audit `organization.form_data` bilan. Bu yozuv tashkilot profilining
  «O'zgarishlar tarixi»da ko'rsatilmaydi.

### 1.2. Savolnoma (hujjat) — `BuildingQuestionnaire`

- Har bir import qilingan fayl uchun bitta yozuv (`organization`, `source` — fayl nomi, yagona).
- `sections` — `[{"title": bo'lim, "rows": [[qator, qiymat], …]}]`, hujjatdagi tartibda.
- Matn lotinga o'giriladi. Bo'sh qatorlar va namuna matnlari tashlanadi: «-», «матн», «Маълумот» sarlavha qatori.
- Bir tashkilotda bir nechta bino (fayl) bo'lsa, hammasi saqlanadi.

## 2. Yangilanish qoidalari

1. Savolnoma importi (`import_buildings`) bog'langan shaklga qiymat yozadi, faqat yozuvning manbasi `report`
   bo'lmasa. Qabul qilingan hisobot savolnomadan yangiroq va ishonchliroq deb hisoblanadi. Import o'z qiymatlarini
   ustiga yozadi (birlashtiradi). Qayta import hech narsani o'zgartirmaydi.
2. Bog'langan shakldagi hisobot qabul qilinganda (`submissions.transitions._accept`) tashkilot yozuvi shu hisobotning
   qiymatlari bilan almashtiriladi: `source = report`. Fayl ustunlari va bo'sh qiymatlar olinmaydi. Amal bilan bitta
   tranzaksiyada.
3. Savolnoma yozuvi har importda faylning joriy mazmuni bilan yangilanadi (o'zgarmagan bo'lsa — tegilmaydi).

## 3. Savolnoma → «Bino» shakli (faqat hujjatda aniq yozilgani)

| Shakl qatori / ustuni | Savolnoma | Qoida |
|---|---|---|
| `3.1` / `son` — Bino qurilgan yil | Бино маълумотлари → «Қурилган йили» | matnda bitta yil bo'lsa; oraliq («1961-1966») — yozilmaydi |
| `3.2` / `son` — Oxirgi ta'mirlangan yil | «Охирги таъмирланган йил» | xuddi shunday |
| `5` / `moslashgan` | «Бино ташкилот фаолиятига мос келиши» | «мос келади», «ҳа» → «Moslashgan»; «мос келмайди», «йўқ» → «Moslashmagan» (bo'shliq va imlo xatosi farq qilmaydi); «қисман» — yozilmaydi |
| `7.1` / `maydon` — Binoning umumiy maydoni | Бино → «Умумий майдон» (bo'lmasa Кадастр) | `profile.building.areaM2` qoidasi, 1 kasr xonasigacha; kasr ko'rinishi («157/1 m²») — noaniq, yozilmaydi |

Bino holati baholari (`10.x`) savolnomadagi «яхши / ўрта» bilan mos kelmaydi (shakl — 4 bosqichli baho), shuning uchun
olinmaydi. Ular hujjat jadvalida (1.2) ko'rinadi. Bir tashkilotda bir nechta fayl bo'lsa, shakl qiymatlari profil kabi
asosiy binodan olinadi (`docs/org-import-spec.md`).

## 4. API

`GET /api/organizations/{id}/building` — istalgan rol; tashkilot qamrovda bo'lmasa (`can_read_org` yolg'on) — 404.

```json
{
  "forms": {"BINO": {"values": {…}, "source": "import", "note": "…docx", "updatedAt": "…"}},
  "questionnaires": [{"source": "…docx", "updatedAt": "…", "sections": [{"title": "…", "rows": [["…", "…"]]}]}]
}
```

Frontend: tashkilot sahifasi, «Bino va jihozlar» bo'limi. Shakl qatorlari nomlari joriy e'lon qilingan «Bino»
shaklidan olinadi; savolnoma — bo'limlar bo'yicha jadval.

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
- savolnoma → shakl qoidalari (3-bo'lim): bitta yil / oraliq, «мос келади» / «қисман», maydon.

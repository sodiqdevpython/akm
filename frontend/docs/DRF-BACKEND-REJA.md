# AKM MONITORING — DRF backend rejasi

> **Maqsad:** AKM MONITORING tizimining backendini Django REST Framework'da noldan, bo'limma-bo'lim qurish.
> Hech narsa nazardan chetda qolmasin, ma'lumotlar bazasi hech qachon yo'qolmasin.
> **Manbalar:** mavjud Next.js prototipi kodi (`services/api.ts`, `lib/*`, `types/domain.ts`),
> [LOYIHA-HAQIDA.md](LOYIHA-HAQIDA.md), [backend.md](backend.md), mijoz hujjatlari.
> **Qanday ishlatiladi:** har bir modul alohida sessiyada quriladi. Har bir sessiya shu hujjatning tegishli bo'limini va
> [LOYIHA-HAQIDA.md](LOYIHA-HAQIDA.md) ni o'qib boshlaydi (11-bo'lim).

---

## Mundarija

1. [Asosiy qarorlar](#1-asosiy-qarorlar)
2. [Rollar va qamrov](#2-rollar-va-qamrov)
3. [Modullarga bo'lish](#3-modullarga-bolish)
4. [Har bir modul tafsilotlari](#4-har-bir-modul-tafsilotlari)
5. [Holatlar mashinasi](#5-holatlar-mashinasi)
6. [Invariantlar: hech qachon buzilmasligi kerak bo'lgan qoidalar](#6-invariantlar-hech-qachon-buzilmasligi-kerak-bolgan-qoidalar)
7. [Qayerdan boshlash: bosqichlar](#7-qayerdan-boshlash-bosqichlar)
8. [Testlar strategiyasi](#8-testlar-strategiyasi)
9. [Real vaqtda ishlaydigan qismlar](#9-real-vaqtda-ishlaydigan-qismlar)
10. [Ma'lumotlar bazasi xavfsizligi va Docker](#10-malumotlar-bazasi-xavfsizligi-va-docker)
11. [Claude bilan ishlash tartibi](#11-claude-bilan-ishlash-tartibi)
12. [Frontend bilan bog'lanish](#12-frontend-bilan-boglanish)
13. [Keyinga qoldirilganlar](#13-keyinga-qoldirilganlar)
14. [Ochiq savollar](#14-ochiq-savollar)

---

## 1. Asosiy qarorlar

| Mavzu | Qaror | Sabab |
|---|---|---|
| Stek | Django + DRF + PostgreSQL | |
| Haqiqat manbai | **Faqat PostgreSQL** | Boshqa saqlash joyi yo'q: na kesh, na navbat |
| Kesh va navbat (Redis, Celery) | **Ishlatilmaydi** | ~200 foydalanuvchi, bir vaqtda onlayn bo'lganlar kam. Og'ir hisoblar natijasi Postgres'da saqlanadi. Qism qancha kam bo'lsa, nosozlik ehtimoli shuncha kam (9.1-bo'lim) |
| Server | gunicorn, 3–4 jarayon | Bu hajm uchun yetarli |
| Rejali ishlar | **Django management buyruqlari + oddiy rejalashtiruvchi** (`scheduler` konteyneri yoki cron) | Eslatmalar hozir brauzerdan ishga tushadi. Serverda bu ishlamaydi (9-bo'lim) |
| Real vaqt | **Polling**, WebSocket keyinroq va faqat kerak bo'lsa | Bu tizimga sekundlik tezlik kerak emas |
| Kirish | **Login va parol** (Django auth, argon2) | E-IMZO, SMS va OneID **umuman hisobga olinmaydi**. Autentifikatsiya alohida qatlam qilinadi, keyin qo'shish oson bo'ladi |
| API uslubi | Oddiy **REST** (resurslar va amallar) | Hozirgi "command" protokoli TS kodini serverda qayta ishlatish uchun qilingan. Python'da bunga ehtiyoj yo'q |
| Tekshiruv dvigateli | **Django'siz sof Python paket** (`engine/`) | Bazaga bog'liq emas, alohida testlanadi, golden testlar bilan tekshiriladi |
| Frontenddagi TS dvigatel | **Qoladi** (jonli tekshiruv uchun) | Server natijasi asosiy. Ikkalasi bir xil golden testlar bilan sinaladi |
| Hisobot qiymatlari | Hisobot ichida **JSONB** (`ValueGrid`) va har yuborishda nusxa | Shakllar dinamik, katakma-katak EAV jadvali og'ir va sekin |
| Shakl tuzilmasi | Ustun va qator daraxtlari, qoidalar **JSONB** da | Konstruktor shu tuzilmani boshqaradi; versiyalar o'zgarmaydi |
| Vaqt | `USE_TZ=True`, `TIME_ZONE='Asia/Tashkent'` | Kechikish Toshkent kalendar kunlarida hisoblanadi |
| Bir vaqtda o'zgartirish | `version` maydoni (optimistic lock) + holat o'tishlarida `select_for_update` | Ikki kishi bir vaqtda saqlasa, ma'lumot yo'qolmaydi, `409` qaytadi |
| O'chirish | **Soft delete** (arxiv). Hisobotlar hech qachon o'chirilmaydi | Tarix saqlanishi shart |
| API hujjati | drf-spectacular → OpenAPI → frontend uchun TS turlari | Front va back o'rtasida shartnoma |

---

## 2. Rollar va qamrov

Tizimda **4 xil foydalanuvchi** bor, lekin texnik jihatdan **3 ta rol**: `akm`, `manager`, `leader`. Tuman va viloyat
AKMning roli bir xil (`akm`), farqi **tashkilot darajasida** (`organization.level`: `district` yoki `region`).
Shuning uchun ruxsat har doim **rol + qamrov** bo'yicha tekshiriladi.

### 2.1. Kim kim

**Tuman (shahar) AKM** eng oddiy foydalanuvchi:
- faqat o'z tashkilotining hisobotlarini to'ldiradi, izoh va fayl qo'shadi, ogohlantirishlarni asoslaydi, yuboradi;
- o'z profilini o'zgartira oladi, lekin o'zgarish boshqaruvchi moderatsiyasidan o'tadi;
- boshqa tashkilotlarning hisobotlarini ko'rmaydi. Faqat o'z hududidagi o'rnini va o'rtacha ballni ko'radi, ya'ni
  boshqalarning qiymatlarini emas, faqat yig'ma natijani.

**Viloyat AKM** ikki vazifani bajaradi:
- **o'zi ham hisobot topshiradi**, xuddi tuman AKM kabi. Shakllar va qoidalar bir xil, lekin ko'rsatkichlar
  miqyosi kattaroq;
- **o'z viloyatidagi tumanlarni ko'radi**: ularning hisobotlari, holati, ballari, viloyat bo'yicha yig'ma natija.
- ⚠️ Hozirgi kodda viloyat tumanlarni **faqat ko'radi**: tasdiqlamaydi, qaytarmaydi, tahrirlamaydi. Real hayotda esa
  viloyat tumanlar hisobotini yig'ib, o'zi imzolab Milliy kutubxonaga yuboradi (Buxoro hujjati). Viloyatga
  **koordinator** vazifasi (tumanlarni tekshirib, keyingi bosqichga o'tkazish) kerakmi, buni mijoz hal qiladi
  (14-bo'lim). Birinchi versiyada "faqat ko'radi" qilinadi, lekin ma'lumot modelida tasdiqlash bosqichlari uchun joy
  qoldiriladi (13-bo'lim).

**Boshqaruvchi** (Milliy kutubxonaning mas'ul xodimi) tizimning asosiy boshqaruvchisi:
- **hamma** tuman va viloyat AKMlarini ko'radi;
- hisobot e'lonlarini yaratadi, e'lon qiladi, muddatni uzaytiradi, yopadi, eslatma yuboradi;
- kelgan hisobotlarni ko'rib chiqadi: qabul qiladi, sabab bilan qaytaradi, katakka izoh qoldiradi, asoslashlar
  bo'yicha qaror beradi, toza hisobotlarni ommaviy qabul qiladi;
- shakllarni konstruktorda yaratadi va versiyalaydi, ball sozlamalarini o'zgartiradi;
- tashkilotlar reestrini boshqaradi: yaratish, arxivlash, boshqa hududga ko'chirish, profil o'zgarishlarini
  tasdiqlash. Profilni moderatsiyasiz to'g'ridan-to'g'ri tahrirlay oladi.
- ⚠️ **Muhim farq:** hozirgi kodda boshqaruvchi AKM hisobotidagi **qiymatlarni o'zi tahrirlamaydi**. U hisobotni
  izoh bilan qaytaradi, AKM tuzatadi. Ma'lumot uchun AKM javob beradi, shuning uchun shunday qilingan. Agar mijoz
  "boshqaruvchi o'zi tuzata olsin" desa, bu **alohida amal** bo'ladi: sababi majburiy, audit jurnaliga yoziladi,
  AKMga xabar boradi.

**Rahbar** (Milliy kutubxona rahbariyati):
- **faqat o'qiydi**, hech narsani o'zgartirmaydi;
- butun respublika miqyosida statistika, KPI, reyting, hududlar va tashkilotlarni solishtirish;
- Excel va PDF eksport.

Bitta foydalanuvchida bir nechta rol bo'lishi mumkin, masalan boshqaruvchi + rahbar. Bunday holda tizimga kirgach
rol tanlanadi va har bir so'rov **tanlangan rol** bilan tekshiriladi.

### 2.2. Qamrov (kim nimani ko'radi)

| Ma'lumot | Tuman AKM | Viloyat AKM | Boshqaruvchi | Rahbar |
|---|---|---|---|---|
| O'z hisobotlari (qiymatlar, izohlar, fayllar) | ✅ | ✅ | ✅ | ✅ |
| O'z viloyatidagi tumanlar hisobotlari | ❌ | ✅ (o'qish) | ✅ | ✅ |
| Boshqa viloyatlar hisobotlari | ❌ | ❌ | ✅ | ✅ |
| Hududdagi o'rin va o'rtacha (yig'ma, qiymatlarsiz) | ✅ | ✅ | ✅ | ✅ |
| Boshqa tashkilotlar ma'lumotnomasi | faqat nomi, darajasi, hududi | xuddi shunday (o'z tumanlari to'liq) | to'liq | to'liq |
| Shakllar, e'lonlar, ball sozlamalari | ✅ | ✅ | ✅ | ✅ |
| Bildirishnomalar | faqat o'ziniki | faqat o'ziniki | o'ziniki | o'ziniki |
| Audit jurnali | ❌ | ❌ | ✅ | ❌ |

**Amalga oshirish qoidasi:** qamrov **bitta joyda** hisoblanadi, masalan `core/scope.py` dagi
`scope_for(user, role)`. Hamma `get_queryset()` shu funksiyadan foydalanadi. Prototipdagi `services/visibility.ts`
ham xuddi shunday qilingan. Qamrov tekshiruvi har bir view'da alohida yozilsa, ertami-kechmi bittasi esdan chiqadi.

### 2.3. Ruxsatlar jadvali (amallar)

| Amal | Tuman AKM | Viloyat AKM | Boshqaruvchi | Rahbar |
|---|---|---|---|---|
| Hisobot qiymatlarini saqlash | o'ziniki | o'ziniki | ❌ (14-bo'lim) | ❌ |
| Izoh, fayl, asoslash, yuborish | o'ziniki | o'ziniki | ❌ | ❌ |
| Katakka izoh (ko'rib chiqishda) | ❌ | ❌ | ✅ | ❌ |
| Qabul, qaytarish, ommaviy qabul, asoslash qarori | ❌ | ❌ | ✅ | ❌ |
| E'lonlar: yaratish, e'lon qilish, uzaytirish, yopish, eslatma | ❌ | ❌ | ✅ | ❌ |
| Shakllar va konstruktor | ❌ | ❌ | ✅ | ❌ |
| Ball sozlamalari | ❌ | ❌ | ✅ | ❌ |
| Tashkilot profili | o'ziniki, moderatsiya bilan | o'ziniki, moderatsiya bilan | ✅ to'g'ridan-to'g'ri | ❌ |
| Tashkilot yaratish, arxivlash, ko'chirish, moderatsiya qarori | ❌ | ❌ | ✅ | ❌ |
| Statistika, reyting, solishtirish | o'z natijalari | o'zi va tumanlari | ✅ | ✅ |
| Eksport (Excel/PDF) | o'z hisoboti | o'z hisoboti (tumanlarniki ❓) | ✅ | ✅ |
| Bildirishnomani o'qilgan deb belgilash | o'ziniki | o'ziniki | o'ziniki | o'ziniki |

Bu jadval **ruxsatlar matritsasi testining** asosi (8-bo'lim).

---

## 3. Modullarga bo'lish

**Asosiy tamoyil: modullar bo'yicha bo'linadi, rollar bo'yicha emas.** Bitta hisobotni AKM to'ldiradi, boshqaruvchi
qabul qiladi, rahbar tahlil qiladi. Rol bo'yicha bo'linsa, bitta mantiq 3 joyda yoziladi va vaqt o'tib ular bir-biridan
farq qila boshlaydi. "Bilinar-bilinmas kamchiliklar"ning asosiy manbai aynan shu. Rollar har bir modul ustidagi
ruxsat qatlami bo'ladi.

| # | Modul | Ichida | Bog'liq |
|---|---|---|---|
| 0 | `core` | Docker, sozlamalar, foydalanuvchilar, rollar, login, qamrov (`scope_for`), audit jurnali, umumiy abstrakt model | — |
| 1 | `engine` | **Django'siz paket:** shakl modeli, katak manzillari, formula tili, 19 qoida turi, avtomatik qoidalar, ball, KPI, yig'ish | — |
| 2 | `organizations` | Tashkilotlar reestri, ierarxiya, profil, moderatsiya | `core` |
| 3 | `templates` | Shakllar, versiyalar, konstruktor API, seed import | `core`, `engine` |
| 4 | `campaigns` | E'lonlar: davr, shakllar, qamrov, muddat, eslatmalar, uzaytirish, yopish | `organizations`, `templates` |
| 5 | `submissions` | Hisobotlar: qiymatlar, avtosaqlash, izohlar, fayllar, asoslash, yuborish | `engine`, `campaigns` |
| 6 | `review` | Ko'rib chiqish: qabul, qaytarish, ommaviy qabul, asoslash qarori, katak izohlari | `submissions` |
| 7 | `notifications` | Bildirishnomalar va ularni o'qish | `core` |
| 8 | `analytics` | Yig'indilar, KPI, reyting, statistika, solishtirish, eksport | `engine`, `review` |
| 9 | `jobs` | Rejali ishlar (management buyruqlari): muddat eslatmalari, zaxira tekshiruvi | `campaigns`, `notifications` |

Taxminiy papka tuzilmasi:

```
backend/
  config/              settings (base, dev, prod, test), urls
  engine/              sof Python — Django import qilinmaydi
    model.py refs.py expr.py resolve.py autorules.py rules/ scoring.py kpi.py aggregation.py
    tests/             golden testlar shu yerda
  apps/
    core/ organizations/ templates/ campaigns/ submissions/ review/ notifications/ analytics/ jobs/
  tests/
    permissions/       ruxsatlar matritsasi (rol bo'yicha)
    scenarios/         to'liq oqim testlari
  fixtures/            seed: report-templates.json, expected-findings.json, real tashkilotlar ro'yxati
  docker/ scripts/ (backup.sh, restore.sh)
```

---

## 4. Har bir modul tafsilotlari

Har bir modul uchun: vazifa → modellar → endpointlar → qoidalar → tayyorlik mezoni. Qoidalar mavjud
prototip kodidan olingan (`services/api.ts`).

### 4.0. `core`

- **Modellar:**
  - `User` (login, F.I.Sh., lavozim, telefon, `organization` FK, `roles` ro'yxati);
  - `AuditLog` (kim, qachon, qaysi rol, amal, obyekt, oldingi va keyingi qiymat, IP). **Faqat yoziladi**: o'zgartirish
    va o'chirish yo'q;
  - abstrakt `BaseModel` (`created_at`, `updated_at`, `version`).
- **Endpointlar:**
  - `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`;
  - `POST /api/auth/role` (bir nechta roli borlar uchun);
  - `GET /api/audit` (faqat boshqaruvchi).
- **Qoidalar:**
  - sessiya 8 soat, faoliyatsizlik 30 daqiqa;
  - kirish urinishlari cheklanadi (foydalanuvchi va IP bo'yicha);
  - har bir o'zgartiruvchi amal audit jurnaliga yoziladi.
- **Tayyor:** login ishlaydi, `scope_for` testlangan, audit jurnaliga yozish bitta yordamchi funksiya orqali.

### 4.1. `engine` (eng muhim qism)

- **Vazifasi:** prototipdagi `lib/validation`, `lib/scoring`, `lib/kpi`, `lib/aggregation` ning Python versiyasi.
  Kirish: shakl, qiymatlar, oldingi davr, boshqa shakllar. Chiqish: topilmalar va ball.
- **Tarkibi:**
  - **shakl modeli:** ustun va qator daraxtlari, barglar, hisoblanadigan kataklar, yopiq kataklar;
  - **katak manzillari:** `J1:3.1.2/kitob.nusxada`, `*` belgisi;
  - **formula tili:** hisoblanadigan ustunlar uchun;
  - **19 qoida turi:** `tree_sum`, `tree_subset`, `row_equals`, `row_sum`, `row_compare`, `col_equals`, `col_sum`,
    `col_compare`, `cross_table`, `period_cumulative`, `period_change`, `period_unchanged`, `conditional_required`,
    `pair_compare`, `value_type`, `format`, `required`, `non_negative`, `computed_mismatch`, `not_empty`, `min_fill`;
  - **jiddiylik:** `block` (yuborishni to'xtatadi), `error` (−5), `warning` (−2, asoslash mumkin), `info` (0);
  - **ball:**
    - shakl bali = 100 − Σ min(qoida ayirmasi, 15) − min(bo'sh majburiy kataklar × 1, 10);
    - e'lon bali = vaznli o'rtacha − kechikish (kuniga 2, ko'pi bilan 20) − qaytarilganlik (5);
  - **sifat indeksi:** 0.3 × to'liqlik + 0.5 × muvofiqlik + 0.2 × o'z vaqtida;
  - **20 ta KPI** (ro'yxat [LOYIHA-HAQIDA.md](LOYIHA-HAQIDA.md) 9-bo'limida);
  - **yig'ish:** tashkilotlar bo'yicha yig'indi; choraklardan yig'ma davr: `flow` qo'shiladi, `stock` uchun oxirgi
    chorak olinadi.
- **Bo'sh qiymat qoidalari** (eng ko'p xato chiqadigan joy):
  - `null` = kiritilmagan, `0` = nol, `'NA'` = tatbiq etilmaydi;
  - solishtirish qoidasida operand bo'sh yoki `NA` bo'lsa, qoida ishlamaydi;
  - guruh ichida bo'shlar 0 deb olinadi;
  - `conditional_required` faqat barg qatorlarga qo'llanadi;
  - har bir topilmada qiymatlar "muhri" (`stamp`) bo'ladi. Qiymat o'zgarsa, eski asoslash eskiradi.
- **Qoidalar:**
  - Django, baza va tarmoq import qilinmaydi;
  - kasr sonlar `Decimal` yoki tolerantlik bilan solishtiriladi (prototipdagi `approxEqual` ga qarang);
  - natija TS versiyasi bilan **aynan bir xil** bo'lishi shart.
- **Tayyor:** `expected-findings.json` bo'yicha J1–J10 topilmalari va ballari aynan mos keladi; har bir qoida turiga
  alohida test bor; IR farqi (84 va 100) hujjatlashtirilgan.

### 4.2. `organizations`

- **Modellar:**
  - `Organization`: nomi, qisqa nomi, turi, `level` (`national` / `region` / `district`), `parent` FK, `region` FK,
    `status` (`active` / `archived`), profil maydonlari (direktor, manzil, telefonlar, ish vaqti, **aholi soni**);
  - `OrganizationPhoto`, `MobilePoint`;
  - `ProfileChangeRequest` (moderatsiya: maydonlar, holat, qaror, izoh).
- **Endpointlar:**
  - ro'yxat va karta (qamrov bo'yicha, boshqalarniki qisqartirilgan);
  - `PATCH` profil (AKM uchun moderatsiya so'rovi yaratadi, boshqaruvchi uchun to'g'ridan-to'g'ri saqlaydi);
  - yaratish, arxivlash, ko'chirish, moderatsiya qarori (boshqaruvchi).
- **Qoidalar:**
  - tashkilot **o'chirilmaydi**, faqat arxivlanadi;
  - boshqa hududga ko'chirilganda eski hisobotlar o'z joyida qoladi;
  - AKM faqat `profile.*` maydonlarini o'zgartira oladi.
- **Seed:** 14 viloyat va 189 tuman. **Real ro'yxat kerak**: prototipdagisi to'qima (masalan Buxoro'da "Kogon
  shahar" yo'q).

### 4.3. `templates`

- **Modellar:**
  - `Template`: `family_id`, `code` (J1…), nomi, `kind` (`matrix` / `single_row` / `dynamic_list` / `plan_fact`),
    `periodicity`, `version`, `status` (`draft` / `published` / `archived`);
  - JSONB maydonlar: `columns`, `rows`, `rules`, `disabled_cells`, `scoring`, `auto_rule_overrides`.
- **Endpointlar:** ro'yxat, bitta shakl, yaratish, saqlash (faqat qoralama), e'lon qilish, yangi versiya, nusxa,
  arxivlash, qoralamani o'chirish.
- **Qoidalar:**
  - **e'lon qilingan versiya hech qachon o'zgarmaydi**, o'zgarish faqat yangi versiya orqali;
  - saqlashdan oldin tuzilma `engine` orqali tekshiriladi: qator kodlari unikal, havolalar mavjud kataklarga ishora
    qiladi;
  - avtomatik qoidalarni o'chirib bo'lmaydi, faqat ball va jiddiyligi o'zgaradi.
- **Seed:** `seed/report-templates.json` dagi 10 shakl import qilinadi (J7 — 2026-11-22 da Buxoro 7-ilovasidan qo'shildi).

### 4.4. `campaigns`

- **Modellar:**
  - `Campaign`: nomi, `period` (`2026-Q3`, `2026-H1`, `2026-Y`), holat (`draft` / `published` / `closed`),
    `opens_at`, `deadline`, `reminders` (kunlar ro'yxati), `late_policy`, `scoring_snapshot` (JSONB);
  - `CampaignTemplate` (shakl + **aniq versiya**);
  - `CampaignAudience` (darajalar, hududlar, tashkilotlar);
  - `DeadlineExtension` (tashkilot yoki hammasi, yangi muddat, sabab, kim, qachon).
- **Endpointlar:**
  - yaratish, tahrirlash va o'chirish (faqat qoralama);
  - e'lon qilish;
  - uzaytirish;
  - yopishdan oldin ko'rish (preview) va yopish;
  - eslatma yuborish;
  - monitoring (holatlar soni, tashkilotlar bo'yicha).
- **Qoidalar:**
  - bitta davr uchun bitta e'lon;
  - e'londa shakl kodlari takrorlanmaydi;
  - e'lon qilinganda qamrovdagi har bir tashkilot × shakl uchun hisobot (`not_started`) yaratiladi va
    bildirishnoma ketadi. **Bitta tranzaksiyada**;
  - ball sozlamalari e'lon qilingan paytda `scoring_snapshot` ga **qotiriladi**;
  - qayta e'lon qilib bo'lmaydi;
  - uzaytirishda yangi muddat amaldagidan keyin bo'lishi kerak. Uzaytirilsa, `missed` hisobotlar `not_started` ga
    qaytadi;
  - yopishda `not_started`, `draft` va `returned` hisobotlar → `missed` (0 ball). Uzaytirilgan muddati hali
    tugamaganlar bo'lsa, alohida tasdiq kerak;
  - eslatma faqat faol e'londa va faqat ishi qolgan tashkilotlarga yuboriladi.
- **⚠️ "9-oylik" davr:** real hisobotlar yig'ma bo'ladi (yanvar–sentyabr). Davr turiga `9M` (yoki umumiy "yig'ma davr")
  qo'shish kerakmi, mijoz hal qiladi (14-bo'lim). `period` maydonini kengaytiriladigan qilib loyihalang.

### 4.5. `submissions`

- **Modellar:**
  - `Submission`: e'lon, tashkilot, shakl va versiya, `status`, `values` (JSONB), `dynamic_rows` (JSONB),
    `findings`, `score`, `frozen_score`, `late_days`, `return_count`, `submitted_at`, `accepted_at`, `version`;
  - `SubmissionVersion`: **har yuborishda** qiymatlar nusxasi va ball;
  - `SubmissionEvent`: holat tarixi (kimdan, kimga, kim, qachon, sabab, kataklar);
  - `CellComment` (turi: `akm`, `manager`, `import`, `na_reason`; `resolved`);
  - `Attachment` (fayl, qator kodi);
  - `Justification` (topilma kaliti, matn, holat, `value_stamp`, qaror).
- **Endpointlar:**
  - ro'yxat va bitta hisobot (qamrov bo'yicha);
  - `PATCH values` (avtosaqlash, `version` bilan);
  - izoh, fayl yuklash va o'chirish, asoslash;
  - `POST submit` (bir nechta id bilan);
  - `POST validate` (saqlamasdan tekshirish).
- **Qoidalar:** 5- va 6-bo'limlarga qarang. Eng muhimlari:
  - qiymatlarni faqat `not_started`, `draft` va `returned` holatida o'zgartirish mumkin;
  - **yuborish "hammasi yoki hech biri"**: avval hamma shakllar tekshiriladi, bittasida xato bo'lsa hech narsa
    yozilmaydi;
  - ball va topilmalar yuborish paytida **server tomonidan** hisoblanib qotiriladi. Frontend yuborgan ballga ishonilmaydi.
- **Fayllar:** alohida volume yoki MinIO'da saqlanadi va **zaxiralanadi**. Bazada faqat havola turadi. Hajm va turi
  cheklanadi.

### 4.6. `review`

- **Endpointlar:** navbat (kelganlar), ko'rib chiqishni boshlash, katakka izoh, asoslash qarori, qabul, ommaviy qabul,
  qaytarish (sabab va kataklar bilan).
- **Qoidalar:**
  - boshqaruvchining birinchi amali `submitted` → `in_review` ga o'tkazadi;
  - **qabuldan oldin** barcha kutilayotgan asoslashlarga qaror berilishi kerak;
  - qabul qilingan yoki `missed` hisobotga asoslash qarori berib bo'lmaydi;
  - asoslash eski qiymat uchun yozilgan bo'lsa (`value_stamp` farq qiladi), uni qabul qilib bo'lmaydi;
  - asoslash qabul qilinsa, qotirilgan ball qayta hisoblanadi (ogohlantirish jarimasi qaytariladi);
  - ommaviy qabul faqat "toza" hisobotlarga: bloklovchi yoki xato topilmasi yo'q, kutilayotgan asoslash yo'q.
    Qolganlari o'tkazib yuboriladi va javobda ro'yxati qaytariladi;
  - **yopilgan e'londagi hisobotni qaytarib bo'lmaydi**, faqat qabul qilish mumkin;
  - qaytarishda `return_count + 1`, `frozen_score` tozalanadi, AKMga bildirishnoma ketadi;
  - qayta yuborilganda boshqaruvchining eski izohlari "hal qilingan" bo'ladi.

### 4.7. `notifications`

- **Modellar:**
  - `Notification`: kimga (rol, tashkilot yoki foydalanuvchi), turi, sarlavha, matn, havola, `dedup_key`;
  - `NotificationRead`: foydalanuvchi, bildirishnoma, vaqt. "O'qildi" belgisi shu yerda saqlanadi.
- **Turlari:**
  - `campaign_published`, `deadline_soon`, `deadline_missed`, `reminder`;
  - `report_received`, `report_returned`, `report_accepted`;
  - `justification_received`, `justification_decided`;
  - `profile_approved`.
- **Qoidalar:**
  - `dedup_key` ga **unikal cheklov** qo'yiladi (masalan `rem-<e'lon>-<tashkilot>-<kun>`), shunda bitta eslatma ikki
    marta ketmaydi;
  - bildirishnoma uni keltirib chiqargan amal bilan **bitta tranzaksiyada** yoziladi. Amal bekor bo'lsa, xabar ham
    yo'q;
  - "o'qildi" belgisi **har bir foydalanuvchi uchun alohida**. Prototipda umumiy AKM bildirishnomasini bittasi o'qisa,
    hammaga o'qilgan bo'lib qolardi; bu xato takrorlanmasin.
- **Endpointlar:** ro'yxat (`?after=<id>`), o'qilmaganlar soni, o'qildi, hammasini o'qildi.

### 4.8. `analytics`

- **Tarkibi:**
  - viloyat va respublika yig'indilari (**faqat qabul qilingan** hisobotlardan);
  - KPI, sifat indeksi, reyting (tashkilotlar va hududlar);
  - statistika (istalgan katak bo'yicha, davrlar dinamikasi);
  - solishtirish; anomaliyalar; issiqlik xaritasi;
  - AKM uchun "hududdagi o'rin" (faqat yig'ma, boshqalarning qiymatlarisiz).
- **Eksport:** rasmiy shakl ko'rinishidagi Excel (openpyxl: sarlavhalar, T/r, A-B-D harflari, har shakl alohida
  varaq) va PDF.
- **Tezlik (keshsiz):**
  - ball va topilmalar yuborish paytida allaqachon hisoblanib bazaga yoziladi. Analitika tayyor raqamlarni o'qiydi,
    dvigatelni 1 800 ta hisobot uchun qayta ishlatmaydi;
  - viloyat va respublika yig'indilari hisobot **qabul qilinganda** hisoblanib, alohida jadvalga
    (`AggregateSnapshot`) yoziladi. Bu kesh emas, Postgres'dagi oddiy ma'lumot;
  - sahifa sekin bo'lsa, avval o'lchanadi (`django-debug-toolbar`, `EXPLAIN`), keyin indeks yoki so'rov tuzatiladi.
    Kesh kerak bo'lsa ham, avval Django'ning ichki keshi (`LocMemCache` yoki `DatabaseCache`) olinadi, Redis oxirgi
    chora.

### 4.9. `jobs`

| Ish (management buyrug'i) | Qachon | Izoh |
|---|---|---|
| `send_deadline_reminders` | Har 15 daqiqada | Faqat ishi qolganlarga. Eng yaqin eslatma (3 yoki 1 kun). `dedup_key` bilan bir marta |
| `check_backups` | Har kuni | Oxirgi zaxira 26 soatdan eski bo'lsa, ogohlantirish |

**Qanday ishga tushadi (Celery'siz):**

- **`scheduler` konteyneri:** backend bilan bir xil image, buyrug'i `python manage.py run_scheduler`. Bu kichik buyruq
  sikl ichida har bir ishni o'z vaqtida chaqiradi. Qo'shimcha kutubxona kerak emas.
- **Yoki serverning cron'i:** `docker compose exec -T backend python manage.py send_deadline_reminders`.
- Har bir ish **idempotent**: ikki marta ishga tushsa ham natija bir xil bo'ladi (`dedup_key` unikal cheklovi). Shuning
  uchun konteyner qayta ishga tushsa yoki ish ikki marta chaqirilsa, hech narsa buzilmaydi.
- Ish o'z tranzaksiyasida bajariladi va natijasi (nechta eslatma ketdi) logga yoziladi.

E'lonni yopish **qo'lda** qilinadi (boshqaruvchi). Muddat o'tgach avtomatik yopilsinmi, buni mijoz hal qiladi.

---

## 5. Holatlar mashinasi

### Hisobot (`Submission`)

```
not_started ──(saqlash)──► draft ──(yuborish)──► submitted ──(birinchi amal)──► in_review
                                                     │                             │
                                                     └──────────┬──────────────────┘
                                                                ├─(qabul)────► accepted   (yakuniy)
                                                                └─(qaytarish)─► returned
returned ──(tuzatib qayta yuborish)──► submitted

e'lon yopilganda: not_started / draft / returned ──► missed (0 ball)
muddat uzaytirilganda: missed ──► not_started
```

| Holat | AKM nima qila oladi | Boshqaruvchi nima qila oladi |
|---|---|---|
| `not_started`, `draft` | Saqlash, izoh, fayl, asoslash, yuborish | Ko'rish |
| `returned` | Xuddi shunday (holat qayta yuborilguncha `returned` bo'lib qoladi) | Ko'rish |
| `submitted`, `in_review` | Faqat ko'rish, asoslash yozish (boshqaruvchiga xabar boradi) | Izoh, asoslash qarori, qabul, qaytarish |
| `accepted` | Ko'rish | Ko'rish |
| `missed` | Ko'rish | Muddatni uzaytirish (qayta ochiladi) |

**Barcha o'tishlar** bitta joyda yoziladi (masalan `submissions/transitions.py`). Ular `transaction.atomic` +
`select_for_update` ichida bajariladi va har biri `SubmissionEvent` va audit yozuvini qoldiradi. Holat maydonini
view'da to'g'ridan-to'g'ri o'zgartirish **taqiqlanadi**.

### E'lon (`Campaign`)

```
draft ──(e'lon qilish)──► published ──(yopish)──► closed
  │
  └─(o'chirish) — faqat qoralama
```

### Shakl (`Template`)

```
draft ──(e'lon qilish)──► published ──(yangi versiya)──► yangi draft (version + 1)
                              └─(arxivlash)──► archived
```

---

## 6. Invariantlar: hech qachon buzilmasligi kerak bo'lgan qoidalar

Bu ro'yxat **testlar uchun checklist**. Har bir invariantga kamida bitta test bo'lishi shart.

**Hisobotlar:**
1. Qiymatlar faqat `not_started`, `draft` va `returned` holatlarida o'zgaradi.
2. AKM faqat o'z tashkilotining hisobotini o'zgartiradi. Viloyat AKM ham tumanlarnikini o'zgartira olmaydi.
3. Rahbar hech narsani o'zgartira olmaydi.
4. Yuborish "hammasi yoki hech biri".
5. Bloklovchi xato bo'lsa yoki shakl butunlay bo'sh bo'lsa, yuborib bo'lmaydi.
6. E'lon hali ochilmagan yoki yopilgan bo'lsa, yuborib bo'lmaydi.
7. Ball va topilmalar yuborish paytida serverda hisoblanib qotiriladi. Keyingi tahrirlar qotirilgan ballga ta'sir
   qilmaydi.
8. Kechikish **birinchi** yuborilgan sanadan hisoblanadi. Qaytarilib qayta yuborish kechikish hisoblanmaydi.
9. Qaytarilganlik jarimasi shakl baliga emas, **e'lon baliga** qo'llanadi va bir marta ayriladi.
10. Har bir yuborishda qiymatlar nusxasi (`SubmissionVersion`) saqlanadi.

**Ko'rib chiqish:**
11. Qabuldan oldin barcha asoslashlarga qaror berilgan bo'ladi.
12. Qabul qilingan hisobotning bali boshqa o'zgarmaydi.
13. Eski qiymat uchun yozilgan asoslash qabul qilinmaydi.
14. Yopilgan e'londagi hisobot qaytarilmaydi.
15. Ommaviy qabul faqat toza hisobotlarni qabul qiladi.

**E'lonlar va shakllar:**
16. Bitta davrga bitta e'lon. E'londa shakl kodlari unikal.
17. E'lon faqat qoralama holatida tahrirlanadi va o'chiriladi. E'lon qilish bir marta bo'ladi.
18. Ball sozlamalari va shakl versiyalari e'lon paytida qotiriladi.
19. E'lon qilingan shakl versiyasi o'zgarmaydi.
20. Uzaytirilgan muddat amaldagidan keyin bo'ladi. Uzaytirish `missed` ni qayta ochadi.

**Ma'lumot va xavfsizlik:**
21. Yig'indilar va reyting faqat qabul qilingan hisobotlardan hisoblanadi.
22. AKM boshqa tashkilotning qiymatlari, izohlari, fayllari va kontaktlarini hech qanday endpoint orqali ko'ra
    olmaydi, eksport orqali ham.
23. Tashkilotlar va hisobotlar o'chirilmaydi, faqat arxivlanadi.
24. Audit jurnaliga faqat yoziladi.
25. Bitta eslatma (e'lon, tashkilot, kun) bir martadan ortiq yuborilmaydi.
26. Bir vaqtda ikkita saqlash bo'lsa, birortasining ma'lumoti jim yo'qolib ketmaydi (`409`).

---

## 7. Qayerdan boshlash: bosqichlar

Har bir bosqich **alohida sessiya** yoki bir nechta sessiyada bajariladi. Keyingisiga faqat "tayyor" mezoni
bajarilgandan keyin o'tiladi.

| Bosqich | Ish | Tayyor bo'lish mezoni |
|---|---|---|
| **0. Infra** | Docker compose, sozlamalar (dev/test/prod), CI (ruff, mypy, pytest, `makemigrations --check`), **DB himoyasi va zaxira** | `docker compose up` ishlaydi; zaxira olinadi **va tiklanib sinaladi**; external volume |
| **1. engine** | Python dvigatel + golden testlar | `expected-findings.json` bilan aynan mos; 19 qoida turining har biriga test |
| **2. core** | Foydalanuvchilar, rollar, login, `scope_for`, audit | Kirish ishlaydi, qamrov testlari o'tadi |
| **3. organizations** | Reestr, profil, moderatsiya, real ro'yxat seed'i | Qamrov va moderatsiya testlari |
| **4. templates** | Shakllar, versiyalar, seed import | 9 shakl import qilinadi; e'lon qilingan versiya o'zgarmasligi testlangan |
| **5. campaigns** | E'lonlar, uzaytirish, yopish | Invariantlar 16–20 |
| **6. submissions** | To'ldirish, avtosaqlash, yuborish | Invariantlar 1–10, 26 |
| **7. review** | Ko'rib chiqish | Invariantlar 11–15 |
| **8. notifications + jobs** | Xabarlar, eslatmalar, `scheduler` | Invariant 25; eslatmalar hech kim kirmasa ham ketadi |
| **9. analytics** | Yig'indilar, KPI, reyting, eksport | Invariantlar 21–22; KPI qiymatlari TS versiyasi bilan mos |
| **10. Ssenariy va ruxsatlar** | To'liq oqim testlari va ruxsatlar matritsasi | 8-bo'limdagi barcha qatlamlar yashil |
| **11. Frontendni ulash** | `services/` qatlamini REST'ga o'tkazish | Demo ssenariysi ([demo-script.md](demo-script.md)) yangi backend bilan to'liq o'tadi |

**Nega `engine` birinchi:** u tizimning yuragi va eng xavfli qismi. U bazaga ham, API'ga ham bog'liq emas, uning uchun
asl TS kodi va tayyor qabul testi bor. Dvigatel to'g'ri bo'lsa, qolgan ishning katta qismi CRUD va ruxsatlardan iborat
bo'ladi. Dvigatel noto'g'ri bo'lsa, qolgan hamma narsa noto'g'ri ball beradi.

---

## 8. Testlar strategiyasi

**Javob: ham modul bo'yicha, ham rol bo'yicha, lekin har biri o'z qatlamida.**

| Qatlam | Qayerda | Nimani ushlaydi | Asbob |
|---|---|---|---|
| **Dvigatel unit testlari** | `engine/tests/` | Har bir qoida turi, chegaraviy holatlar (`null` / `0` / `NA`, kasrlar) | pytest, hypothesis |
| **Golden testlar** | `engine/tests/golden/` | `expected-findings.json` → topilmalar va ballar aynan mos | pytest |
| **Modul testlari** | `apps/<modul>/tests/` | Modul mantiqi, holat o'tishlari, invariantlar | pytest-django, factory_boy |
| **Ruxsatlar matritsasi** | `tests/permissions/` | Har bir endpoint × 4 foydalanuvchi turi × "o'ziniki / tumanniki / boshqa viloyatniki" → 200 / 403 / 404 | `pytest.mark.parametrize` |
| **Ssenariy testlari** | `tests/scenarios/` | To'liq oqim: e'lon → to'ldirish → xato → tuzatish → yuborish → qaytarish → qayta yuborish → qabul → ball 95 (100 − 5) | API client |
| **Vaqt testlari** | Har modulda | Kechikish, eslatmalar, muddat uzaytirish, Toshkent vaqti | time-machine yoki freezegun |
| **Parallellik testlari** | `apps/submissions/tests/` | Ikki saqlash bir vaqtda → `409`; ikki qabul bir vaqtda → bittasi o'tadi | `TransactionTestCase` |
| **Migratsiya testlari** | CI | `makemigrations --check`; bo'sh bazaga barcha migratsiyalar qo'llanadi | CI |

### Yashirin xatolarga qarshi qoidalar

1. **Testni kodni yozgan sessiya yozmaydi.** Testlar **spetsifikatsiyadan** (shu hujjat, 6-bo'lim) yoziladi, koddan
   emas. Aks holda Claude o'z xatosini testga ham ko'chiradi va test "o'tib" ketadi.
2. **Avval test, keyin kod.** Har bir modul uchun avval invariantlar testi yoziladi va qizil bo'lishi tekshiriladi.
   Keyin kod yoziladi.
3. **Ruxsatlar matritsasi to'liq bo'lsin.** Yangi endpoint qo'shilsa, u matritsaga kirmaguncha test yiqilishi kerak.
   Masalan, barcha URL'larni yig'ib, matritsada yo'qlarini topadigan test yozing.
4. **Testni o'chirmang va testga moslab kod buzmang.** Test yiqilsa, avval qaysi biri xato ekani aniqlanadi: test yoki
   kod. Prototip muallifi IR bo'yicha shunday qilgan: qoidalarni fixture'ga moslab buzmagan.
5. **Coverage chegarasi:** `engine` uchun 95%+, qolganlari uchun 85%+. Lekin coverage maqsad emas, invariantlar
   ro'yxati maqsad.
6. **Har bir topilgan xatoga** avval uni takrorlaydigan test yoziladi, keyin tuzatiladi.

---

## 9. Real vaqtda ishlaydigan qismlar

| Joy | Prototipda | DRF'da |
|---|---|---|
| **Katak kiritilganda tekshiruv va ball** | Brauzerda, ~150 ms ichida | **Frontendda qoladi** (TS dvigatel). Server saqlashda va yuborishda qayta tekshiradi va uning natijasi asosiy hisoblanadi |
| **Avtosaqlash** | Har o'zgarishdan keyin | `PATCH /api/submissions/<id>/values` + `version`. Front 1–2 soniya kutib yuboradi. Har bosish uchun tarix yozilmaydi, nusxa faqat yuborishda olinadi |
| **Bildirishnomalar, "Yangi keldi", holat o'zgarishlari** | Har 20 soniyada `/api/sync` | Polling: `GET /api/notifications?after=<id>` va ro'yxatlar uchun `?updated_after=<vaqt>`. Fon oynada siyrakroq |
| **Muddat eslatmalari (3 va 1 kun oldin)** | ⚠️ **Brauzer ishga tushiradi**: har 10 daqiqada va sinxronlashda | **`scheduler` yoki cron** (`send_deadline_reminders`, har 15 daqiqada). Hozirgi usulda hech kim tizimga kirmasa, eslatma umuman ketmaydi |
| **Kechikish jarimasi** | Yuborish paytida | Faqat server vaqti bilan |
| **Sessiya muddati** | Server | Server (8 soat / 30 daqiqa) |
| **E'lonni yopish → `missed`** | Boshqaruvchi qo'lda | Xuddi shunday |

**Xulosa:** bu tizimga haqiqiy real-time (WebSocket) shart emas. Polling yetarli, sodda va ishonchli. WebSocket
(Django Channels) faqat mijoz alohida talab qilsa qo'shiladi.

**Frontend va backend dvigatellari mosligi:** golden fixture'lar (`expected-findings.json` va qo'shimcha holatlar)
**bitta umumiy papkada** turadi. Ham Python testlari, ham Vitest testlari shu fayllarni ishlatadi. Bir tomonda qoida
o'zgarib, ikkinchisida o'zgarmasa, testlar yiqiladi.

### 9.1. Kesh va navbat nega kerak emas

Tizimda ~200 foydalanuvchi bor (203 ta tashkilot + Milliy kutubxona xodimlari) va bir vaqtda onlayn bo'ladiganlari
undan ham kam. Bitta e'londa ~1 800 ta hisobot bo'ladi (203 × 9 shakl). Bu PostgreSQL uchun juda kichik hajm.

| Odatda nima uchun kerak bo'ladi | Bizda qanday hal qilinadi |
|---|---|
| Og'ir hisoblarni keshlash | Ball va topilmalar yuborishda, yig'indilar qabulda hisoblanib **bazaga yoziladi** |
| Rejali ishlar (Celery beat) | Management buyrug'i + `scheduler` konteyneri yoki cron |
| Bildirishnomalarni fonda yuborish | Bildirishnoma amal bilan **bitta tranzaksiyada** bazaga yoziladi. Bu hatto yaxshiroq: amal bajarilsa xabar ham bor, bajarilmasa ikkalasi ham yo'q |
| Og'ir eksport (butun respublika Excel'i) | Sinxron bajariladi, bir necha soniya. gunicorn `timeout` 60–120 soniya qilib qo'yiladi |

**Foydasi:** Redis va Celery bo'lmasa, "kesh to'lib o'chishi", navbatda qolib ketgan vazifalar, worker osilib qolishi
kabi muammolar umuman bo'lmaydi. Kuzatiladigan, zaxiralanadigan va tushunilishi kerak bo'lgan narsa bitta: PostgreSQL.

**Qachon qayta ko'rib chiqiladi:**
- bitta so'rov o'lchab ko'rilganda doimiy ravishda 10 soniyadan oshsa (masalan eksport);
- tashqi xizmatga yuborish qo'shilsa (e-pochta, Telegram, ijro.gov.uz). Bunday xizmatlar sekin yoki ishlamay
  qolishi mumkin va foydalanuvchi so'rovini ushlab turmasligi kerak.

Bunday holatda ham avval eng sodda yo'l olinadi: Postgres'dagi oddiy vazifalar jadvali va `scheduler`. Redis va
Celery faqat bu yetmasa qo'shiladi. Ishlar alohida funksiyalarda yozilgani uchun bu oson bo'ladi.

---

## 10. Ma'lumotlar bazasi xavfsizligi va Docker

### 10.1. Asosiy tamoyillar

1. **PostgreSQL yagona saqlash joyi.** Kesh ham, navbat ham yo'q (9.1-bo'lim), shuning uchun "kesh to'lib o'chishi"
   muammosi umuman yo'q. Yuklangan fayllar alohida volume'da turadi va ular ham zaxiralanadi.
2. **Ma'lumot uchta joyda bo'ladi:** asosiy baza, kunlik zaxira, boshqa serverdagi zaxira nusxasi.
3. **Zaxiradan tiklash muntazam sinab ko'riladi.** Sinalmagan zaxira zaxira hisoblanmaydi.
4. **Hech narsa jismonan o'chirilmaydi:** soft delete, faqat yoziladigan audit, versiyalar.

### 10.2. Docker compose (asosiy qismlar)

```yaml
services:
  db:
    image: postgres:17
    restart: unless-stopped
    env_file: .env.db
    volumes:
      - akm_pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $${POSTGRES_USER}"]
      interval: 10s
    logging: &logs
      driver: json-file
      options: { max-size: "10m", max-file: "5" }

  backend:
    build: .
    restart: unless-stopped
    command: gunicorn config.wsgi --workers 3 --timeout 120
    depends_on:
      db: { condition: service_healthy }
    volumes:
      - akm_media:/app/media      # yuklangan fayllar
    logging: *logs

  scheduler:                      # rejali ishlar: eslatmalar, zaxira tekshiruvi
    build: .
    restart: unless-stopped
    command: python manage.py run_scheduler
    depends_on:
      db: { condition: service_healthy }
    logging: *logs

volumes:
  akm_pgdata: { external: true }   # compose uni hech qachon o'chirmaydi
  akm_media:  { external: true }
```

**`external: true` nima beradi:** bunday volume'ni compose yaratmaydi va o'chirmaydi. `docker compose down -v` ham
unga tegmaydi. Volume'lar bir marta qo'lda yaratiladi:

```bash
docker volume create akm_pgdata
```

```bash
docker volume create akm_media
```

### 10.3. Serverda hech qachon ishlatilmaydigan buyruqlar

| Buyruq | Nima qiladi |
|---|---|
| `docker compose down -v` / `--volumes` | Compose volume'larini o'chiradi |
| `docker volume rm …`, `docker volume prune` | Volume'ni o'chiradi |
| `docker system prune --volumes` | Ishlatilmayotgan barcha volume'larni o'chiradi |
| `DROP DATABASE`, `TRUNCATE`, `manage.py flush` | Ma'lumotni o'chiradi |

### 10.4. Zaxira nusxa

- **Har kuni:** `pg_dump -Fc` (siqilgan) faylga yoziladi va **boshqa serverga yoki diskka** ko'chiriladi.
  Saqlash muddati: 7 kunlik + 4 haftalik + 12 oylik.
- **Yaxshiroq variant:** WAL arxivlash (pgBackRest yoki WAL-G). Bunda bazani **istalgan daqiqaga** qaytarish mumkin.
  Masalan "bugun 14:32 dagi holatga".
- **Fayllar** (`akm_media`) ham har kuni zaxiralanadi.
- **Har migratsiyadan oldin** deploy skripti avtomatik zaxira oladi.
- **Oyiga bir marta** zaxira alohida konteynerga tiklanadi va ma'lumot soni tekshiriladi: tashkilotlar, hisobotlar,
  oxirgi yozuv sanasi.
- `jobs` moduli har kuni oxirgi zaxira sanasini tekshiradi va eskirgan bo'lsa ogohlantiradi.

### 10.5. Migratsiyalar

- CI'da `python manage.py makemigrations --check --dry-run` ishlaydi: model o'zgarib, migratsiya unutilsa yiqiladi.
- **Ustun yoki jadval o'chirish 2 bosqichda:**
  1. kod uni ishlatishni to'xtatadi va deploy qilinadi;
  2. keyingi relizda ustun o'chiriladi.
- Har bir migratsiya ko'rib chiqiladi. Claude yozgan migratsiyada `RemoveField`, `DeleteModel`, `RunSQL` bo'lsa,
  **alohida tasdiq** kerak.
- Ma'lumot ko'chiradigan migratsiyalar (`RunPython`) qaytariladigan qilib yoziladi va zaxira nusxada sinaladi.

### 10.6. Boshqa himoyalar

- **Test bazasi alohida.** pytest-django o'zi `test_` bazasini yaratadi va o'chiradi. Production `DATABASE_URL` dev va
  test muhitida **umuman bo'lmaydi**. `.env` fayllar muhitlar bo'yicha alohida.
- **Disk to'lishi.** Docker loglariga `max-size` qo'yilgan (yuqorida). Disk bandligi kuzatiladi. Disk to'lsa Postgres
  to'xtaydi: ma'lumot yo'qolmaydi, lekin tizim ishlamay qoladi.
- **Bazadagi foydalanuvchi huquqlari.** Ilova foydalanuvchisi `audit_log` jadvalida faqat `INSERT` va `SELECT` qila
  oladi. Bu ixtiyoriy, lekin kuchli himoya.
- **Claude Code uchun taqiqlar.** Loyihaning `.claude/settings.json` fayli:

```json
{
  "permissions": {
    "deny": [
      "Bash(docker compose down -v:*)",
      "Bash(docker compose down --volumes:*)",
      "Bash(docker volume rm:*)",
      "Bash(docker volume prune:*)",
      "Bash(docker system prune:*)",
      "Bash(python manage.py flush:*)",
      "Bash(psql:*)"
    ]
  }
}
```

Bu taqiqlar faqat qo'shimcha to'siq: buyruq boshqacha yozilsa (masalan bayroqlar boshqa tartibda), ular ushlamasligi
mumkin. **Asosiy himoya** `external` volume, zaxira nusxa va Claude'ga **production bazaga ulanish berilmasligi**.

---

## 11. Claude bilan ishlash tartibi

### 11.1. Har bir modul uchun tsikl

1. **Spetsifikatsiya** (Fable 5.2, effort `high`, plan mode): shu hujjatning modul bo'limi kengaytiriladi. Unda
   modellar, maydonlar, endpointlar, javob formatlari, xato xabarlari va invariantlar bo'ladi.
2. **Testlar** (alohida sessiya, spetsifikatsiyadan): avval testlar yoziladi va qizil ekani tekshiriladi.
3. **Kod** (Opus 5.5, effort `high`; `engine`, ball va holat o'tishlarida `xhigh`).
4. **Tekshirish:** barcha testlar, `ruff`, `mypy`, `makemigrations --check`.
5. **Ko'rib chiqish:** `/code-review` yoki Fable 5.2 bilan alohida sessiya. Spetsifikatsiya checklisti bilan
   solishtiriladi.
6. **Commit**, keyin keyingi modul.

### 11.2. Sessiya boshida beriladigan kontekst

- shu hujjat (tegishli bo'lim + 2, 5, 6-bo'limlar);
- [LOYIHA-HAQIDA.md](LOYIHA-HAQIDA.md);
- prototipdagi tegishli fayl. Masalan `review` uchun `services/api.ts` ning `reviewCore` qismi, `engine` uchun
  `lib/validation/`.

### 11.3. Backend `CLAUDE.md` uchun qoidalar

- Holat faqat `transitions.py` orqali o'zgaradi.
- Qamrov faqat `scope_for()` orqali tekshiriladi.
- `engine/` Django import qilmaydi.
- Har bir o'zgartiruvchi amal audit jurnaliga yoziladi.
- Hech narsa jismonan o'chirilmaydi.
- Migratsiyada `RemoveField`, `DeleteModel` yoki `RunSQL` bo'lsa, avval tasdiq so'raladi.
- Testlarni o'chirish yoki ularni kodga moslab o'zgartirish taqiqlangan.
- Production bazaga ulanish yo'q. Volume va zaxira buyruqlari taqiqlangan.
- Javob va xato matnlari o'zbek tilida (lotin).

---

## 12. Frontend bilan bog'lanish

- Prototipdagi `services/` qatlami (hozir TS amallarini optimistik bajarib, serverda qayta bajaradi) **REST
  chaqiruvlariga** o'zgartiriladi. UI komponentlari `services/` dan tashqarida bo'lgani uchun o'zgarishlar shu qatlamda
  qoladi.
- API shartnomasi drf-spectacular (OpenAPI) orqali e'lon qilinadi. Frontend turlari undan avtomatik yaratiladi
  (masalan openapi-typescript).
- Jonli tekshiruv uchun TS dvigatel (`lib/validation`, `lib/scoring`) frontendda qoladi. Server natijasi har doim
  asosiy hisoblanadi.
- Mock dunyo (`services/mock`) faqat demo rejim uchun qoladi yoki olib tashlanadi.

---

## 13. Keyinga qoldirilganlar

Bular birinchi versiyaga kirmaydi, lekin **ma'lumot modelida ular uchun joy qoldiriladi**.

| Imkoniyat | Hozircha | Keyin qo'shish uchun nima qoldiriladi |
|---|---|---|
| E-IMZO | Yuborishda "Ma'lumotlar to'g'riligini tasdiqlayman" belgisi | `SubmissionEvent` da `signature` maydoni (bo'sh) |
| SMS va ikki bosqichli kirish | Yo'q | Autentifikatsiya alohida qatlamda |
| OneID | Yo'q | `User` da tashqi identifikator maydoni |
| Ko'p bosqichli tasdiqlash (direktor → viloyat koordinator → MK) | Bitta bosqich: AKM → boshqaruvchi | Holatlar ro'yxati kengaytiriladigan; tasdiqlash bosqichlari jadvali uchun joy |
| Monitoring topshiriqlari (Ilova.docx bo'yicha) | Yo'q | Topilmaga havola qila oladigan alohida modul |
| Joyida o'rganish | Yo'q | — |
| ~~J7 shakli~~ | ✅ 2026-11-22 da seed'ga qo'shildi | — |
| ijro.gov.uz, SIGLA, AI tahlil | Yo'q | — |
| E-pochta yoki Telegram xabarlari | Faqat tizim ichida | `Notification` dan yuboruvchi kanal qatlami |
| Kesh va navbat (Redis, Celery) | Yo'q | Ishlar alohida funksiyalarda. Qachon kerak bo'lishi 9.1-bo'limda |

---

## 14. Ochiq savollar

Backend qurilishidan oldin yoki davomida mijozdan aniqlanadi:

1. **Viloyat AKM** tumanlar hisobotini faqat ko'radimi yoki tasdiqlab Milliy kutubxonaga o'tkazadimi (koordinator)?
2. **Boshqaruvchi** AKM qiymatlarini o'zi tuzata oladimi yoki faqat qaytaradimi?
3. **"9-oylik" davr** alohida topshiriladimi yoki choraklardan avtomatik yig'iladimi?
4. **E'lon** muddat o'tgach avtomatik yopiladimi yoki faqat qo'lda?
5. **203 ta tashkilotning real ro'yxati** (nomlar, ierarxiya, aholi soni) qayerdan olinadi?
6. **J8** qaysi shakl? 6- va 8-ilovaning real namunasi kerak.
7. **IR bali:** fixture 100 beradi, dvigatel 84 beradi. Qaysi biri to'g'ri?
8. **Server qayerda joylashadi?** Davlat tashkiloti ma'lumotlari uchun serverlar O'zbekistonda bo'lishi talab
   qilinishi mumkin.
9. **Tarixiy ma'lumotlar:** o'tgan davrlar hisobotlari (Excel) tizimga import qilinadimi? Davrlararo qoidalar va
   dinamika ularsiz ishlamaydi.

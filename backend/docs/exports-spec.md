# `exports` — fon vazifasi sifatidagi eksport (Excel / PDF) — spetsifikatsiya

Manba: [DRF-BACKEND-REJA.md](../../frontend/docs/DRF-BACKEND-REJA.md) 4.8-bo'lim (eksport, «keshsiz»), 4.9 (`jobs`, Celery'siz
rejali ishlar), 9.1 («qachon qayta ko'rib chiqiladi» — Postgres'dagi vazifalar jadvali + ishchi), 2.2–2.3 (kim nimani
eksport qiladi), 6-bo'lim (21, 22, 23, 24-invariantlar); mavjud kod: `apps/analytics` (`services.results / aggregates /
kpis`, `export.workbook`), `apps/notifications/services.notify`, `apps/campaigns` (monitoring); prototip:
`frontend/app/leader/exports/page.tsx` (`rep`, `reg`, `dis`, PDF), `frontend/app/manager/campaigns/[id]/page.tsx`
(monitoring eksporti), `frontend/lib/excel/report.ts`.

Testlar shu hujjatdan yoziladi (koddan emas). Kod shu hujjatga moslanadi. Yozilgan sana: 2026-11-22.

## 0. Nima uchun va nima BOR / YO'Q

**Muammo.** Hozir barcha Excel/PDF eksportlar brauzerda tuziladi: boshqaruvchi yoki rahbar kirganda barcha hisobotlar
`GET /api/submissions/dump` orqali brauzerga yuklanadi va yig'indilar, KPI, reyting brauzerda qayta hisoblanadi. E'lonlar
ko'paygan sari bu sekinlashadi, natija esa backend analitikasidan (`apps/analytics`) farq qilib qolishi mumkin.
Backenddagi yagona eksport — sinxron `GET /api/analytics/campaigns/<id>/export` — frontendga ulanmagan.

**Yechim.** Eksport — bazadagi **vazifa** (`ExportJob`). Foydalanuvchi so'raydi → darhol `202` → alohida **ishchi**
(`run_export_worker`) faylni bazadagi haqiqiy ma'lumotdan tuzadi → foydalanuvchiga **«Eksport tayyor»** bildirishnomasi
→ fayl qamrov va egalik tekshiruvidan o'tadigan endpoint orqali yuklab olinadi. Redis / Celery yo'q (reja 9.1): navbat —
PostgreSQL jadvali, ishchi — management buyrug'i.

**Bor (shu modulda):**
- `apps/exports` ilovasi: `ExportJob` modeli, vazifa yaratish / ro'yxat / holat / yuklab olish API'si;
- ishchi: `manage.py run_export_worker` (sikl) va `manage.py process_exports --once` (bitta o'tish — dev, cron, testlar);
- 5 ta eksport turi (3-bo'lim): e'lon yig'masi (Excel), e'lon yig'masi (PDF), hududlar kesimi (KPI), hisobot intizomi,
  e'lon monitoringi;
- bildirishnoma turlari `export_ready`, `export_failed`;
- `docker-compose.yml` da `worker` xizmati (`akm_media` volume bilan).

**Yo'q (keyin yoki boshqa joyda):**

| Nima | Qachon | Hozir o'rnida nima |
|---|---|---|
| Bir nechta e'londan yig'ma davr (H1 = Q1+Q2, Y, «9-oylik») | reja 14.3 qaroridan keyin | eksport faqat bitta e'lon bo'yicha (`campaignId`) |
| «Yuborilganlar ham» (dastlabki ma'lumot) filtri | mijoz qarori (14-bo'lim, 3-savol) | qiymatlar faqat qabul qilingan hisobotlardan (21-invariant) |
| Eski eksport fayllarini diskdan tozalash | alohida tasdiq bilan (14-bo'lim, 2-savol) | muddati o'tgan fayl yuklab berilmaydi (`410`), lekin diskda qoladi |
| Bitta hisobotning «Bo'sh namuna» / «Joriy qiymatlar bilan» Excel'i, shakllar ro'yxati eksporti | o'zgarmaydi | brauzerda qoladi (13-bo'lim) |
| Word eksport | keyin (konsepsiya) | yo'q |
| E-pochta / Telegram orqali yuborish | keyin (reja 13) | faqat tizim ichidagi bildirishnoma |

## 1. Tushunchalar

- **Eksport vazifasi (`ExportJob`)** — bitta foydalanuvchining bitta eksport so'rovi: turi, parametrlari, holati, natija
  fayli. Bazada saqlanadi — server qayta ishga tushsa ham yo'qolmaydi.
- **Ishchi (worker)** — navbatdagi vazifalarni oladigan va bajaradigan jarayon. Bir nechta ishchi bir vaqtda ishlashi
  mumkin (`select_for_update(skip_locked=True)` — bitta vazifani ikkitasi olmaydi).
- **Muallif** — vazifani yaratgan foydalanuvchi va u yaratgan paytdagi **tanlangan rol** (`role`). Faylni faqat muallif,
  o'sha rol bilan yuklab oladi.
- **Ma'lumot vaqti (`dataAsOf`)** — fayl qaysi paytdagi bazadan tuzilgani (ishlov boshlangan vaqt). So'rov vaqtidan keyin
  bo'lishi mumkin; har bir varaq sarlavhasida yoziladi.

## 2. Model

### 2.1. `ExportJob` (`apps.core.models.BaseModel`: `created_at`, `updated_at`, `version`)

| Maydon | Turi | Izoh |
|---|---|---|
| `user` | FK → `core.User`, `PROTECT` | muallif |
| `role` | `CharField(16)`, `Role.choices` | yaratilgan paytdagi tanlangan rol |
| `kind` | `CharField(32)`, `ExportKind.choices` | 3-bo'lim |
| `params` | `JSONField` | tekshirilgan parametrlar, normal ko'rinishda (kalitlar tartiblangan, `null` lar olib tashlangan): `{"campaignId": 5, "regionId": 3}` |
| `params_key` | `CharField(64)` | `sha256(kind + JSON(params))` — takrorni aniqlash (10.2) |
| `status` | `CharField(16)` | `pending` → `running` → `done` / `failed`; `running` → `pending` (qayta urinish, 6.4) |
| `attempts` | `PositiveSmallIntegerField`, 0 | nechta marta `running` ga o'tgan |
| `started_at`, `finished_at` | `DateTimeField`, null | |
| `data_as_of` | `DateTimeField`, null | ishlov boshlangan vaqt (1-bo'lim) |
| `file` | `FileField(upload_to=export_path, max_length=300)`, bo'sh | `MEDIA_ROOT/exports/<yil>/<oy>/<id>-<tasodifiy 8 belgi>.<xlsx\|pdf>` |
| `file_name` | `CharField(200)`, bo'sh | foydalanuvchiga ko'rinadigan nom: `AKM_yigma_2026-Q4.xlsx` (14.6) |
| `size` | `PositiveIntegerField`, null | bayt |
| `content_type` | `CharField(100)`, bo'sh | |
| `expires_at` | `DateTimeField`, null | `finished_at + AKM_EXPORT_TTL_DAYS` (standart 7 kun) |
| `error` | `TextField`, bo'sh | foydalanuvchiga ko'rsatiladigan o'zbekcha qisqa sabab (traceback emas — u logga) |

Indekslar: `(status, created_at)` — navbat; `(user, -id)` — ro'yxat.

### 2.2. Model darajasidagi himoya

- `ExportJob.delete()` va `QuerySet.delete()` — xato (`ExportJobNotDeletable`). Vazifa o'chirilmaydi (23-invariant ruhi:
  kim, qachon, nimani eksport qilgani tarix).
- `done` yoki `failed` holatidagi vazifaning `params`, `kind`, `user`, `role`, `file`, `data_as_of` maydonlari
  o'zgartirilmaydi (`ExportJobImmutable`). Holat faqat `apps/exports/transitions.py` orqali o'zgaradi.

## 3. Eksport turlari

Barcha turlarda `campaignId` majburiy; e'lon `published` yoki `closed` bo'lishi kerak (qoralama — `404`, mavjud
`analytics.services.campaign_or_404` bilan bir xil). Ma'lumot `apps.analytics.services` funksiyalaridan olinadi —
eksport moduli o'z hisob-kitobini YOZMAYDI (bir raqam ikki joyda ikki xil chiqmasligi uchun).

| `kind` | Kimga | Parametrlar | Format | Mazmuni |
|---|---|---|---|---|
| `campaign_summary` | istalgan rol (qamrov bo'yicha) | `campaignId`, `regionId?`, `orgId?` (bittasi yoki hech biri) | xlsx | Mavjud `export.workbook()`: «Natijalar» varag'i (faqat cheklovsiz qamrovda va `orgId` berilmaganda) + har bir shakl alohida varaq (rasmiy ko'rinish: ko'p qavatli sarlavha, T/r, A-B-1-2…). Qiymatlar — `services.aggregates()` |
| `campaign_summary_pdf` | boshqaruvchi, rahbar | `campaignId`, `regionId?` | pdf | Prototipdagi PDF bilan bir xil tarkib: sarlavha, davr, ma'lumot vaqti va qamrov; 20 KPI kartasi (`services.kpis()`); «Hududlar kesimi» jadvali (har hudud: foydalanuvchilar, tashriflar, fond, aholi qamrovi %, sifat indeksi). Kutubxona — 14.1 |
| `regions_kpi` | boshqaruvchi, rahbar | `campaignId` | xlsx | Bitta varaq «Hududlar»: sarlavha, ma'lumot satri, keyin har hudud × [Hudud, Qamrov (qabul qilingan/kutilgan), 20 KPI (`nomi (birligi)`)]; oxirida «Respublika» qatori. Har hudud uchun `services.kpis(regionId=…)` |
| `discipline` | boshqaruvchi, rahbar | `campaignId` | xlsx | «Tashkilotlar» varag'i: [Hudud, Tashkilot, Kutilgan, Yuborilgan, O'z vaqtida, Intizom %, Ball, Sifat indeksi] — `services.org_results()` dan; «Hududlar» varag'i: [O'rin, Hudud, AKMlar, O'rtacha ball, Sifat indeksi, O'z vaqtida %] — `services.results()["regions"]` dan. Formula izohi — 14.3 |
| `monitoring` | boshqaruvchi, rahbar | `campaignId`, `regionId?` | xlsx | E'lon monitoringi: [Hudud, Tashkilot, har shakl kodi bo'yicha holat (o'zbekcha: «Boshlanmagan», «Qoralama», «Yuborilgan», «Ko'rib chiqilmoqda», «Qaytarilgan», «Qabul qilingan», «O'tkazib yuborilgan»), Ball, Kechikish (kun)]. Qamrov — `coverage.current()`, holatlar — haqiqiy hisobotlardan |

**Har bir varaq / hujjat sarlavhasida** (frontend `sourceLine` bilan bir xil ma'no): `Ma'lumotlar: qabul qilingan
hisobotlar` · `Qamrov: N/M hisobot` · `Yakuniy ma'lumot` (e'lon `closed`) yoki `Dastlabki ma'lumot — e'lon yopilmagan` ·
`Ma'lumot vaqti: 22.11.2026 14:32` (Toshkent vaqti). `monitoring` da birinchi qism — `Ma'lumotlar: barcha hisobotlar
holati`.

**Bo'sh natija xato emas:** qabul qilingan hisobot yo'q bo'lsa ham fayl tuziladi (qiymatlar bo'sh, sarlavhada
`Qamrov: 0/M`). Hech qanday varaq bo'lmasa — bitta «Bo'sh» varaq (mavjud xulq).

## 4. Ruxsatlar va qamrov (2.2–2.3, 22-invariant)

- Standart ruxsat — `HasRole` (kirgan + rol tanlagan). Turi bo'yicha rol cheklovi 3-bo'lim jadvalida; ruxsatsiz rol →
  `403 permission_denied` (vazifa yaratilmaydi).
- **Qamrov — faqat `scope_for()` orqali.** Vazifa yaratilganda: `orgId` / `regionId` muallif qamrovida bo'lishi shart —
  tashkilot `scope.can_read_org(orgId)` bo'lmasa yoki mavjud bo'lmasa `404`; `regionId` — AKM uchun faqat o'z hududi
  (viloyat AKM — o'z viloyati; tuman AKM — o'z tumani joylashgan hudud), boshqasi `404`; boshqaruvchi / rahbar — istalgan
  mavjud hudud, yo'q bo'lsa `404`.
- **Ishchi qamrovni qayta hisoblaydi:** fayl `scope_for(job.user, job.role)` bilan, ISHLOV paytida tuziladi (yaratilgandan
  keyin AKM boshqa hududga ko'chirilgan bo'lsa — yangi qamrov ishlatiladi). Ishlov paytida foydalanuvchi faol emas,
  `job.role` unda endi yo'q yoki `orgId`/`regionId` endi qamrovda emas → vazifa `failed` («Ruxsat o'zgargan — eksportni
  qaytadan so'rang»), fayl tuzilmaydi.
- **AKM eksport orqali boshqa tashkilotning qiymatlarini ololmaydi:** `campaign_summary` dagi qiymatlar
  `aggregates(scope)` dan (qamrovdagi tashkilotlar), «Natijalar» varag'i AKMda yo'q. Tuman AKM — faqat o'z qiymatlari;
  viloyat AKM — o'zi + tumanlari (o'qish qamrovi, reja 2.2).
- **Vazifani ko'rish va yuklab olish — faqat muallif va faqat o'sha rol bilan.** Boshqa foydalanuvchi (boshqaruvchi ham)
  yoki muallifning boshqa roli → `404` (bor-yo'qligi oshkor qilinmaydi). Audit jurnali orqali boshqaruvchi kim nima
  eksport qilganini ko'radi (9-bo'lim).

## 5. Endpointlar

Yo'llar oxirida `/` yo'q. Javob maydonlari camelCase. Hammasi `NoStoreMixin` (`Cache-Control: no-store`). Har bir yo'l va
usul `tests/permissions/test_endpoint_inventory.py` dagi `INVENTORY` ga qo'shiladi.

| Yo'l | Kimga | Nima qiladi |
|---|---|---|
| `POST /api/exports` | istalgan rol (3-bo'lim jadvali) | Vazifa yaratish: `{kind, campaignId, regionId?, orgId?}` → `202` (yangi) yoki `200` (mavjud takror, 10.2) |
| `GET /api/exports` | istalgan rol | O'z vazifalari (yangisi birinchi): `?status=&limit=20&before=<id>` → `{results, nextBefore}` |
| `GET /api/exports/<id>` | muallif | Bitta vazifa holati |
| `GET /api/exports/<id>/download` | muallif | Fayl (`Content-Disposition: attachment; filename*=UTF-8''…`) |

### 5.1. Vazifa ko'rinishi (`ExportJob` JSON)

```json
{
  "id": 42,
  "kind": "campaign_summary",
  "kindLabel": "E'lon yig'masi (Excel)",
  "params": {"campaignId": 5, "regionId": 3},
  "title": "2026-yil 4-chorak hisoboti · Namangan viloyati",
  "status": "done",
  "createdAt": "2026-11-22T14:31:58+05:00",
  "startedAt": "2026-11-22T14:32:01+05:00",
  "finishedAt": "2026-11-22T14:32:04+05:00",
  "dataAsOf": "2026-11-22T14:32:01+05:00",
  "fileName": "AKM_yigma_2026-Q4_Namangan.xlsx",
  "size": 183204,
  "expiresAt": "2026-11-29T14:32:04+05:00",
  "downloadUrl": "/api/exports/42/download",
  "error": null
}
```

- `downloadUrl` — faqat `status == "done"` va muddati o'tmagan bo'lsa, aks holda `null`.
- `error` — faqat `failed` da matn, aks holda `null`.
- `title` — e'lon nomi + (hudud nomi yoki tashkilot qisqa nomi), vazifa yaratilganda hisoblanib `params` bilan birga
  saqlanmaydi — har o'qishda bazadan (e'lon / hudud qayta nomlansa — yangi nom).
- Vaqtlar — Toshkent vaqti, ISO 8601.

### 5.2. `POST /api/exports`

- Tana: `{kind, campaignId, regionId?, orgId?}`. Noma'lum kalit, shu turda ruxsat etilmagan parametr (masalan
  `regions_kpi` da `regionId`), `regionId` va `orgId` birga, son emas (`NumberField` qoidasi: matn / `true` emas) → `400`.
- Tekshiruv tartibi: rol (`403`) → tana (`400`) → e'lon mavjud va qoralama emas (`404`) → `orgId` / `regionId` qamrovda
  (`404`) → takror (10.2, `200`) → cheklov (`429`, 10.1).
- Javob `202`: `{job: <5.1>}`; takror bo'lsa `200`: `{job: <mavjud vazifa>}`.
- Vazifa va audit yozuvi bitta tranzaksiyada (9-bo'lim).

### 5.3. `GET /api/exports`

- Faqat `user == request.user` va `role == tanlangan rol` vazifalari.
- `status` — `pending|running|done|failed` (boshqa qiymat — `400`); `limit` 1–50 (standart 20); `before` — id kursori.
- Javob: `{results: [<5.1>], nextBefore: <id|null>}`.

### 5.4. `GET /api/exports/<id>`

- Muallif emas yoki boshqa rol → `404`. Javob: `<5.1>`.
- Frontend `pending` / `running` vazifani polling bilan kuzatishi mumkin (`X-AKM-Background: 1` — sessiya faoliyatsizlik
  hisoblagichini yangilamaydi, mavjud qoida).

### 5.5. `GET /api/exports/<id>/download`

Tartib: muallif / rol (`404`) → holat `done` emas (`409 invalid_state`, «Eksport hali tayyor emas» yoki «Eksport
bajarilmadi») → `expires_at` o'tgan (`410 gone`, «Fayl muddati tugagan — eksportni qaytadan so'rang») → fayl diskda yo'q
(`410 gone`, xuddi shu xabar; logga ogohlantirish) → fayl.

- `Content-Type` — vazifadagi `content_type`; `Content-Disposition: attachment; filename="<ASCII nusxa>"; filename*=UTF-8''<file_name>`.
- Har yuklab olish auditga yoziladi (`export.download`).

## 6. Ishchi

### 6.1. Buyruqlar

- `manage.py run_export_worker [--poll 3]` — cheksiz sikl: navbatdan vazifa oladi va bajaradi; navbat bo'sh bo'lsa `poll`
  soniya kutadi. Har aylanishda `close_old_connections()`. Bitta vazifaning xatosi siklni to'xtatmaydi (log + `failed`).
  `SIGTERM` da joriy vazifani tugatib chiqadi.
- `manage.py process_exports [--once] [--limit N]` — navbatdagi vazifalarni bir marta bajaradi va chiqadi (dev, cron,
  testlar). Natija logga: nechta `done`, nechta `failed`.
- Ikkalasi ham `apps/exports/worker.py` dagi bitta funksiyani chaqiradi: `process_next(now=None) -> ExportJob | None`
  (testlar shuni to'g'ridan-to'g'ri chaqiradi).

### 6.2. Vazifani olish (claim)

Alohida qisqa tranzaksiyada:
1. Avval «osilib qolgan» vazifalar tiklanadi (6.4).
2. `ExportJob.objects.select_for_update(skip_locked=True).filter(status="pending").order_by("created_at", "id").first()`.
3. Topilsa: `status = running`, `attempts += 1`, `started_at = data_as_of = now`. Commit.

Shu tartib tufayli ikki ishchi bitta vazifani olmaydi va vazifa ikki marta `done` bo'lmaydi.

### 6.3. Bajarish va yakunlash

1. **Fayl tuzish tranzaksiyadan TASHQARIDA** (uzoq o'qish tranzaksiyasi qulf ushlab turmasligi uchun): qamrov 4-bo'lim
   bo'yicha qayta tekshiriladi, ma'lumot `apps.analytics.services` dan o'qiladi, fayl vaqtinchalik nom bilan
   (`….part`) diskka yoziladi, keyin `os.replace` bilan doimiy nomga ko'chiriladi.
2. **Yakunlash — bitta tranzaksiyada:** vazifa `select_for_update` bilan qayta o'qiladi; hali `running` va `attempts`
   o'zgarmagan bo'lsa → `done`, `file`, `file_name`, `size`, `content_type`, `finished_at`, `expires_at` yoziladi +
   `export_ready` bildirishnomasi (8-bo'lim) + audit (`export.done`). Vazifa boshqa ishchiga o'tib ketgan bo'lsa (6.4 tiklash
   bilan) — hech narsa yozilmaydi, tuzilgan fayl `.orphan` qo'shimchasi bilan qoldiriladi (o'chirilmaydi) va logga ogohlantirish.
3. **Xato:** kutilgan xato (`ExportError` — ruxsat o'zgargan, e'lon topilmadi) → darhol `failed`, `error` = o'zbekcha sabab;
   kutilmagan xato → `attempts < AKM_EXPORT_MAX_ATTEMPTS` (standart 3) bo'lsa `pending` ga qaytadi, aks holda `failed`,
   `error = "Eksportni tuzishda xatolik yuz berdi. Qaytadan urinib ko'ring yoki administratorga murojaat qiling."`; traceback
   logga. `failed` ga o'tishda `export_failed` bildirishnomasi + audit (`export.failed`) — bitta tranzaksiyada.

### 6.4. Osilib qolgan vazifalar

`running` va `started_at < now − AKM_EXPORT_STALE_SECONDS` (standart 600) bo'lgan vazifa (ishchi qulagan yoki
o'chirilgan): `attempts < MAX` bo'lsa `pending` ga qaytadi, aks holda `failed` (umumiy xato matni bilan, bildirishnoma
bilan). Har claim'dan oldin bajariladi (6.2-1). Bu holat o'tishi ham `transitions.py` da.

### 6.5. Sozlamalar

| O'zgaruvchi | Standart | Ma'nosi |
|---|---|---|
| `AKM_EXPORT_TTL_DAYS` | 7 | fayl qancha kun yuklab beriladi |
| `AKM_EXPORT_MAX_ACTIVE` | 3 | bitta foydalanuvchining bir vaqtdagi `pending`+`running` vazifalari |
| `AKM_EXPORT_MAX_ATTEMPTS` | 3 | kutilmagan xatoda nechta urinish |
| `AKM_EXPORT_STALE_SECONDS` | 600 | `running` qancha vaqtdan keyin osilgan hisoblanadi |

### 6.6. Docker

`docker-compose.yml` ga `worker` xizmati qo'shiladi: backend bilan bir xil image, `command: python manage.py
run_export_worker`, `restart: unless-stopped`, `depends_on: db (healthy)`, **`volumes: - akm_media:/app/media`** (backend
fayllarni shu volume'dan beradi), loglar — `*logs`. ⚠️ Hozirgi `scheduler` xizmatiga ham `akm_media` ulanmagan — unga
hozir kerak emas, lekin eslatma sifatida README'ga yoziladi.

Lokal: `.venv\Scripts\python.exe manage.py run_export_worker` alohida terminalda (yoki `process_exports --once`);
`.claude/launch.json` ga `worker` konfiguratsiyasi qo'shiladi.

## 7. Fayllar

- `MEDIA_ROOT/exports/<yil>/<oy>/<id>-<tasodifiy>.<kengaytma>` — tasodifiy qism yo'lni taxmin qilishdan himoya;
  `MEDIA_URL` yo'q (mavjud qoida) — fayl faqat 5.5 orqali beriladi.
- `file_name` (foydalanuvchiga): `AKM_<tur>_<davr>[_<hudud yoki tashkilot qisqa nomi>].<kengaytma>`, tur qismi:
  `yigma`, `yigma`, `hududlar_KPI`, `intizom`, `monitoring` (PDF ham `yigma`, kengaytmasi `.pdf`). Nomdagi bo'sh joy → `_`,
  `\/:*?"<>|` olib tashlanadi; ≤ 120 belgi.
- Jismonan o'chirilmaydi (14.2). Muddati o'tgan fayl yuklab berilmaydi (`410`).
- Fayl `akm_media` bilan birga zaxiralanadi (reja 10.4).

## 8. Bildirishnomalar

`apps/notifications/models.Kind` ga ikki tur (migratsiya — faqat `choices` o'zgaradi):
`EXPORT_READY = "export_ready", "Eksport tayyor"`, `EXPORT_FAILED = "export_failed", "Eksport bajarilmadi"`.

Faqat `apps/exports/hooks.py` orqali `notify()` (mavjud qoida: modullar `notify` ni o'z `hooks.py` i orqali chaqiradi),
yakunlash tranzaksiyasi ichida:

| Hodisa | `role` | `user` | `org_id` | `title` | `body` | `href` | `dedup_key` |
|---|---|---|---|---|---|---|---|
| `done` | `job.role` | `job.user` | AKM bo'lsa `user.organization_id`, aks holda `null` | «Eksport tayyor» | `<kindLabel>: <title>. Fayl 7 kun saqlanadi.` | `/exports/<id>` | `export-<id>-done` |
| `failed` | xuddi shunday | | | «Eksport bajarilmadi» | `<kindLabel>: <title>. <error>` | `/exports/<id>` | `export-<id>-failed` |

`user` aniq berilgani uchun bildirishnoma boshqa foydalanuvchilarga (o'sha tashkilotning boshqa AKM xodimiga ham)
ko'rinmaydi (`visible()` — `user IS NULL OR user = me`). `dedup_key` — bitta vazifa uchun bir marta (25-invariant ruhi).

## 9. Audit

`apps.core.audit.record()` orqali, amal bilan bitta tranzaksiyada:

| `action` | Qachon | `obj` | `after` |
|---|---|---|---|
| `export.request` | vazifa yaratildi (takror `200` — yozilmaydi) | `ExportJob` | `{kind, params}` |
| `export.done` | ishchi yakunladi | `ExportJob` | `{size, dataAsOf}` (ishchida `request` yo'q — `actor` = `job.user`, `role` = `job.role`, IP bo'sh) |
| `export.failed` | `failed` ga o'tdi | `ExportJob` | `{attempts, error}` |
| `export.download` | fayl berildi | `ExportJob` | `{}` |

Mavjud sinxron `GET /api/analytics/campaigns/<id>/export` o'zgarmaydi (`analytics.export` yozuvi bilan) — 14.5.

## 10. Cheklovlar

### 10.1. Faol vazifalar soni

Foydalanuvchida (`user`, istalgan rol) `pending` + `running` vazifalar `AKM_EXPORT_MAX_ACTIVE` ga teng yoki ko'p bo'lsa →
`429 throttled`, «Avvalgi eksportlaringiz hali tayyorlanmoqda. Ular tugagach qayta urinib ko'ring.» (`Retry-After` yo'q).
Takror so'rov (10.2) cheklovdan OLDIN tekshiriladi: faol vazifaning aynan takrori limitda ham `200` bilan o'sha vazifani
qaytaradi.

### 10.2. Takror so'rov

Shu `user`, shu `role` va shu `params_key` bilan `pending` yoki `running` vazifa bor bo'lsa — yangisi yaratilmaydi,
`200 {job: <o'sha vazifa>}`. Shu parametrli `done` vazifa bo'lsa ham YANGI vazifa yaratiladi (ma'lumot o'zgargan bo'lishi
mumkin). Parallel ikki so'rov ikkita vazifa yaratib qo'ymasligi uchun: `(user, role, params_key)` bo'yicha
`status IN (pending, running)` qisman unikal indeks; `IntegrityError` → mavjudini qaytarish.

## 11. Xato kodlari

Yangi kod: `gone` — `410` («Fayl muddati tugagan — eksportni qaytadan so'rang»), `apps/core/exceptions.py` da `Gone`
sinfi. Qolganlari mavjud: `validation_error` 400, `permission_denied` / `role_required` 403, `not_found` 404,
`invalid_state` 409, `throttled` 429.

## 12. Invariantlar — testlar uchun ro'yxat

E1. Eksportdagi yig'ma qiymatlar va KPI faqat `accepted` hisobotlardan (21); `monitoring` dagi holatlar — barcha hisobotlardan.
E2. AKM hech qanday eksport turi orqali qamrovidan tashqaridagi tashkilot qiymatlarini ololmaydi; tuman AKM faylida faqat
    o'z qiymatlari, «Natijalar» varag'i AKMda yo'q (22).
E3. `orgId` / `regionId` qamrovdan tashqarida bo'lsa — `404`, vazifa yaratilmaydi.
E4. Vazifani (holat, ro'yxat, yuklab olish) faqat muallif, faqat yaratilgan rol bilan ko'radi; qolganlariga `404`.
E5. Ishchi faylni ishlov paytidagi qamrov bilan tuzadi; ruxsat yo'qolgan bo'lsa — `failed`, fayl yo'q.
E6. Bitta vazifani ikki ishchi bir vaqtda olmaydi; vazifa ko'pi bilan bir marta `done` bo'ladi; `export_ready` bitta vazifaga
    bir marta yoziladi.
E7. Ishchi qulasa vazifa yo'qolmaydi: osilgan `running` → `pending` (urinish qolgan bo'lsa) yoki `failed`.
E8. `ExportJob` o'chirilmaydi; `done` / `failed` vazifaning mazmun maydonlari o'zgarmaydi (2.2).
E9. `done` va `failed` ga o'tish, bildirishnoma va audit — bitta tranzaksiyada (biri bo'lsa, qolganlari ham bor).
E10. Muddati o'tgan yoki diskda yo'q fayl — `410`; `done` emas — `409`.
E11. Bir vaqtda faol vazifalar ≤ `AKM_EXPORT_MAX_ACTIVE`; bir xil parametrli faol vazifa takrorlanmaydi (10.2).
E12. Eksportdagi raqamlar o'sha paytdagi `/api/analytics/campaigns/<id>/aggregate`, `/kpi`, `/results` javoblari bilan bir xil
     (bir manba).

## 13. Frontend (11-bosqich davomi)

- `services/drf.ts`: `exportsApi.request(kind, params)` → `POST /api/exports`; vazifa holati — `GET /api/exports/<id>`
  (tayyor bo'lguncha ~3 s polling, sahifa ochiq bo'lsa) va bildirishnoma (`export_ready`) — ikkalasi ham mumkin.
- `types/domain.ts` → `AppNotification.kind` ga `'export_ready' | 'export_failed'`.
- `/exports/[id]` sahifasi (barcha rollar uchun umumiy marshrut): vazifa holati, «Yuklab olish» tugmasi (`downloadUrl` →
  `/drf/exports/<id>/download`), xato matni, «Qaytadan so'rash». Bildirishnomadagi `href` shu sahifaga olib boradi.
- Backend rejimida (`NEXT_PUBLIC_AKM_DRF=1`) quyidagi tugmalar fon vazifasiga o'tadi (bosilganda toast: «Eksport
  tayyorlanmoqda — tayyor bo'lganda bildirishnoma keladi»):
  - `/leader/exports`: `rep` XLSX → `campaign_summary`, `rep` PDF → `campaign_summary_pdf`, `reg` → `regions_kpi`,
    `dis` → `discipline`; sahifadagi «Eksport tarixi» localStorage o'rniga `GET /api/exports` dan;
  - `/manager/campaigns/[id]` monitoring eksporti → `monitoring`.
- Davr o'rniga e'lon tanlanadi: frontendning davr tanlagichi davrga mos `published`/`closed` e'lonni topib `campaignId`
  beradi; e'loni yo'q yig'ma davr (H1, Y) tanlansa — backend rejimida tugma o'chiq, izoh: «Yig'ma davr eksporti hali yo'q».
- Brauzerda QOLADI: hisobot oynasidagi «Bo'sh namuna» / «Joriy qiymatlar bilan» (AKMning o'zi ochib turgan hisobot,
  import uchun shablon — darhol kerak) va shakllar ro'yxati eksporti (faqat metama'lumot). Demo rejimida (backendsiz) hamma
  eksport avvalgidek brauzerda.
- «Dastlabki ma'lumot» (`acceptedOnly = false`) filtri backend rejimida eksport oynasida ko'rsatilmaydi (14.4).

## 14. Qarorlar va ochiq savollar

1. **PDF kutubxonasi — tasdiq kerak (yangi bog'liqlik).** Taklif: `reportlab` (sof Python, Windows va Docker'da
   tizim kutubxonasiz o'rnatiladi) + repo ichida `DejaVuSans.ttf` / `DejaVuSans-Bold.ttf` (erkin litsenziya; o'zbek lotin
   `oʻ`, `gʻ`, `ʼ` belgilari uchun — reportlab'ning standart shriftlarida yo'q). WeasyPrint taklif qilinmaydi: Windows'da
   GTK talab qiladi. Tasdiqlanmaguncha `campaign_summary_pdf` turi `400` («PDF eksport hali yoqilmagan») qaytaradi va
   frontendda PDF brauzerda qoladi.
2. **Eski fayllarni o'chirish.** Loyiha qoidasi «hech narsa jismonan o'chirilmaydi». Eksport fayli — hosila (bazadan qayta
   tuziladi), lekin baribir v1 da o'chirilmaydi: muddati o'tsa faqat `410`. Hajm taxminan 0.1–2 MB × so'rovlar soni.
   Tozalash buyrug'i (`manage.py purge_exports --older-than 30`) kerak bo'lsa — alohida tasdiq bilan.
3. **«Hisobot intizomi» formulasi farq qiladi.** Prototip: `o'z vaqtida ÷ (yuborilgan + muddati o'tib yuborilmagan)`
   (muddati kelmaganlar hisobga olinmaydi). Backend (`org_results.onTimeShare`, KPI `discipline`): `o'z vaqtida ÷ kutilgan`
   (barcha hisobotlar). Eksport backend formulasidan foydalanadi (12-bo'lim, E12 — bitta manba), «Tashkilotlar» varag'ida
   izoh satri: «Intizom = o'z vaqtida yuborilgan ÷ jami kutilgan hisobotlar». Prototip formulasi kerak bo'lsa — avval
   `analytics.services` va KPI (golden testlar bilan) o'zgartiriladi, eksport o'zi o'zgarmaydi.
4. **«Yuborilganlar ham» filtri** (prototipdagi `acceptedOnly = false`, «dastlabki ma'lumot») — 21-invariantga zid,
   shuning uchun v1 da yo'q. Mijoz so'rasa: `params.includeSubmitted: true`, sarlavhada aniq «Dastlabki ma'lumot —
   qabul qilinmagan hisobotlar ham bor», faqat boshqaruvchi / rahbar.
5. **Sinxron `GET /api/analytics/campaigns/<id>/export`** qoladi (API'dan to'g'ridan-to'g'ri foydalanish, mavjud
   testlar), frontend undan foydalanmaydi. Keyinroq olib tashlash — alohida qaror.
6. **Fayl nomi** — lotin, ASCII'ga yaqin (Windows / eski Excel'da muammo bo'lmasligi uchun): `oʻ` → `o`, `ʼ` → olib tashlanadi.
7. **Ishchi alohida jarayon** (`worker` xizmati), `run_scheduler` ga qo'shilmaydi: eslatmalar (har 15 daqiqa) va eksport
   (har 3 soniya) har xil tezlikda; bog'liqlik ham bir tomonlama qoladi (`exports` → `analytics`, `notifications`,
   `campaigns`; teskari import yo'q).
8. **Yig'ma davr eksporti** (H1 = Q1+Q2, Y, «9-oylik») — mijozning 14.3-savolidan keyin; `params` ga `period` qo'shiladi,
   model o'zgarmaydi.

## 15. Testlar uchun yo'riqnoma

- Ishchi testlarda `apps.exports.worker.process_next()` bilan to'g'ridan-to'g'ri chaqiriladi (sikl kerak emas).
- Vaqt — `time-machine` (muddat, osilgan vazifa, `410`).
- Parallellik (E6, 10.2) — `TransactionTestCase` + ikki ulanish (ikki ishchi bir vaqtda claim qiladi).
- Excel mazmuni `openpyxl.load_workbook` bilan o'qiladi: varaq nomlari, sarlavha satri, bitta-ikkita katak qiymati
  `/api/analytics/...` javobi bilan solishtiriladi (E12).
- `MEDIA_ROOT` — har test uchun vaqtinchalik papka (`settings` fixture).
- Ruxsatlar: har tur × 4 foydalanuvchi turi (tuman AKM, viloyat AKM, boshqaruvchi, rahbar) × parametr (o'ziniki / boshqa
  hudud / boshqa tashkilot) → `202` / `403` / `404`.

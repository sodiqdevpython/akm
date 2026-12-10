# AKM MONITORING — backend

Django + DRF. Reja: [../frontend/docs/DRF-BACKEND-REJA.md](../frontend/docs/DRF-BACKEND-REJA.md).

## Holat

| Bosqich | Holat |
|---|---|
| 0. Infra | ✅ asosan: sozlamalar (dev/test/prod), `Dockerfile`, lokal dev bazasi (`docker-compose.yml` → `db`, port 5433). **Production — Linux: [../deploy/DEPLOY.md](../deploy/DEPLOY.md); Windows Server 2019 (Docker'siz, waitress — `serve_waitress.py`, `requirements/windows.txt`): [../deploy/windows/WINDOWS.md](../deploy/windows/WINDOWS.md)** (2026-11-23): Docker compose (db, backend, scheduler, frontend, Caddy/HTTPS), `init.sh` / `deploy.sh` (migratsiyadan oldin zaxira) / `backup.sh` (7+4+12, rsync) / `restore.sh --test` — hammasi shu kompyuterda to'liq sinab ko'rildi (kirish, e'lon, to'ldirish, fayl, yuborish, admin, zaxira va tiklash). ⚠️ **Qilinmagan:** CI, server monitoringi |
| **1. engine** | ✅ Python dvigatel + golden testlar (pastga qarang) |
| **2. core** | ✅ maxsus `User`, rollar, login + parol (argon2), sessiya (8 soat / 30 daqiqa), kirish urinishlari cheklovi, rol tanlash, `scope_for`, audit jurnali, `/api/audit` (pastga qarang) |
| **3. organizations** | ✅ hududlar va tashkilotlar reestri (daraxt), profil, suratlar, ko'chma punktlar, moderatsiya, `User.organization`, qamrov bo'yicha ma'lumotnoma, seed buyrug'i (pastga qarang). ⚠️ Seed ro'yxati **to'qima** — real reestr kutilmoqda |
| **4. templates** | ✅ hisobot shakllari: versiyalar (oila), holatlar (`draft` → `published` → `archived`), e'lon qilingan versiyaning o'zgarmasligi (model darajasida), konstruktor API, e'lon oldi tekshiruvi, nusxa, seed import (pastga qarang). **J7 (moddiy-texnik baza) qo'shildi** (2026-11-22, Buxoro 7-ilovasidan); J8 — hali noma'lum |
| **5. campaigns** | ✅ hisobot e'lonlari: davr, shakllar (aniq versiya), qamrov, muddat, holatlar (`draft` → `published` → `closed`), uzaytirish, yopish va yopish-preview, eslatma, monitoring; global ball sozlamalari (`/api/settings/scoring`) va ularni e'lon paytida qotirish (`scoringSnapshot`); faol e'londagi shaklni arxivlash cheklovi (pastga qarang). ⚠️ Bildirishnomalar hali yo'q (8-bosqich): eslatma javobida `delivered: false` |
| **6. submissions** | ✅ hisobotlar: e'lon qilinganda har bir tashkilot × shakl uchun hisobot, avtosaqlash (optimistik qulf), saqlamasdan tekshirish, katak izohlari, fayllar (`MEDIA_ROOT`), asoslash, yuborish («hammasi yoki hech biri»; ball va topilmalar serverda qotiriladi; kechikish; yuborish nusxalari), tashkilotning e'lon bo'yicha bali, yopishda `missed`, uzaytirishda qayta ochish, qotgan qamrov va monitoringda haqiqiy holatlar (pastga qarang). ⚠️ Ko'rib chiqish (qabul / qaytarish — 7-bosqich) va bildirishnomalar (8-bosqich) yo'q: yuborilgan hisobot `submitted` holatida qoladi |
| **7. review** | ✅ ko'rib chiqish (faqat boshqaruvchi): navbat, `submitted → in_review`, katak izohi, asoslash qarori (ball qayta hisoblanadi), qabul, ommaviy qabul (faqat toza hisobotlar), sabab bilan qaytarish (yopilgan e'londa yo'q) — `apps/review` + `apps/submissions/transitions.py` |
| **8. notifications + jobs** | ✅ tizim ichidagi bildirishnomalar (har foydalanuvchi uchun alohida «o'qildi»), barcha amallarga ulangan; muddat eslatmalari: `manage.py send_deadline_reminders` va `manage.py run_scheduler` (Celery'siz, idempotent) |
| **9. analytics** | ✅ tashkilotlar natijalari va reytingi, hududlar kesimi, yig'ma jadval va 20 KPI (faqat qabul qilingan hisobotlardan), Excel eksport (openpyxl). ⚠️ `AggregateSnapshot` yo'q (jonli hisoblanadi), PDF eksport yo'q |
| 10. Ssenariy va ruxsatlar testlari | ❌ 7–9-bosqichlar uchun test YOZILMAGAN (buyurtmachi qarori: avval funksional); 5–6-bosqich testlarining bir qismi 7–8-bosqichdan keyin eskirgan (pastga qarang) |
| Eksport (fon vazifasi) | 📝 spetsifikatsiya yozildi — [docs/exports-spec.md](docs/exports-spec.md) (Excel/PDF bazadan, ishchi + «Eksport tayyor» bildirishnomasi); testlar va kod hali yo'q |
| Tizim sozlamalari | ✅ Django admin (`/admin/`, faqat boshqaruvchi): «Jadval tekshiruvi yoqilgan» belgisi — o'chirilsa jadval xatolari umuman hisobga olinmaydi (vaqtinchalik chora; pastda «Tizim sozlamalari») |
| **11. Frontendni ulash** | ✅ `frontend/services/drf.ts`: `NEXT_PUBLIC_AKM_DRF=1` bo'lsa ilova demo dunyo o'rniga shu backend bilan ishlaydi (login + parol, hisobotlar, ko'rib chiqish, e'lonlar, shakllar, tashkilotlar, sozlamalar, bildirishnomalar). Cheklovlar — «7–11-bosqichlar» bo'limida |

## Tuzilma

```
engine/            sof Python paket — Django import qilinmaydi
  jscompat.py      JS bilan bir xil son/satr/JSON qoidalari (yaxlitlash, String(n), toFixed, kalit tartibi)
  values.py refs.py expr.py model.py resolve.py autorules.py context.py fill.py
  rules/           21 qoida turi (sum, compare, global_rules, misc, period)
  validate.py      validate(), validate_set()
  scoring.py kpi.py aggregation.py periods.py precheck.py pyramid.py describe.py seed.py
  tests/           qoida turlari, ball, KPI … ; tests/golden/ — TS dvigatel bilan aynan moslik
apps/core/         asos (2-bosqich):
  models.py        BaseModel (created_at, updated_at, version), User, Role, AuditLog, LoginAttempt
  scope.py         scope_for(user, role) — qamrov YAGONA joyda
  audit.py         record() — audit jurnaliga yozishning yagona yo'li
  sessions.py      sessiya muddati (middleware), tanlangan rol
  authentication.py permissions.py throttling.py   sessiya + CSRF, HasRole, kirish urinishlari cheklovi
  auth_views.py audit_views.py views.py            /api/auth/*, /api/audit, /api/health
  serializers.py   UzSerializer (o'zbekcha xato matnlari) va core sxemalari
  exceptions.py    yagona xato formati va xato sinflari
  management/commands/createuser.py
apps/organizations/ tashkilotlar (3-bosqich):
  models.py        Region, Organization (reestr + profil), OrganizationPhoto, MobilePoint, ProfileChangeRequest
  profile.py       profil: API ko'rinishi ↔ model maydonlari («yo'l → qiymat»: farq, moderatsiya, audit)
  serializers.py   so'rov tekshiruvi va OpenAPI sxemalari
  services.py      amallar: profilni saqlash / moderatsiya so'rovi, qaror, yaratish, arxivlash, ko'chirish
  payloads.py      javoblar: qamrov bo'yicha to'liq yoki qisqartirilgan tashkilot, tarix
  views.py urls.py /api/regions, /api/organizations…
  management/commands/seed_organizations.py
apps/templates/    hisobot shakllari (4-bosqich; Django label — report_templates):
  models.py        Template — shaklning bitta versiyasi (JSONB tuzilma); 19-invariant himoyasi (save/update/delete)
  transitions.py   holat o'tishlari YAGONA joyda: publish, archive, new_version, remove
  services.py      yaratish, qoralamani saqlash, nusxa, kod bandligi, e'lon oldi tekshiruvi
  serializers.py   so'rov tekshiruvi (tuzilma — engine_api/validators.py orqali) va OpenAPI sxemalari
  payloads.py      javoblar: to'liq shakl, qisqa ro'yxat elementi, tabiiy tartib
  views.py urls.py /api/templates…
  scoring_settings.py settings_views.py   global ball sozlamalari (ScoringSettings — bitta yozuv): /api/settings/scoring
  management/commands/seed_templates.py
apps/campaigns/    hisobot e'lonlari (5-bosqich):
  models.py        Campaign, CampaignTemplate (aniq versiya), CampaignAudience, DeadlineExtension; 17–18-invariant himoyasi
  coverage.py      qamrov YAGONA joyda: `plan()` — joriy reestrdan reja (qaysi faol tashkilot × qaysi shakl), `current()` —
                   e'lonning amaldagi (e'lon paytida qotgan, hisobotlardan o'qiladigan) qamrovi; tashkilotning amaldagi muddati
  transitions.py   holat o'tishlari YAGONA joyda: publish, extend, close, remove
  hooks.py         hisobotlar (6-bosqich — ulangan) va bildirishnomalar (8-bosqich — bo'sh) ulanadigan ilgaklar
  services.py      yaratish, qoralamani tahrirlash, eslatma, yopish oldi xulosasi, monitoring
  serializers.py payloads.py views.py urls.py   /api/campaigns…
apps/submissions/  hisobotlar (6-bosqich):
  models.py        Submission, SubmissionVersion, SubmissionEvent, CellComment, Attachment, Justification; o'chirilmaslik himoyasi
  transitions.py   holat o'tishlari YAGONA joyda: start, submit, e'lon amallari (yaratish, missed, qayta ochish); 7-bosqich uchun joy
  evaluation.py    dvigatel konteksti YAGONA joyda (boshqa shakllar, oldingi davr, choraklar, scoringSnapshot), e'lon bali
  services.py      o'qish (qamrov), avtosaqlash, saqlamasdan tekshirish, izohlar, fayllar, asoslash
  checks.py files.py   qiymatlarning shaklga mosligi; fayl hajmi / turi / mazmuni tekshiruvi
  hooks.py         8-bosqich (bildirishnomalar) ulanadigan ilgaklar — hozircha bo'sh
  serializers.py payloads.py views.py urls.py   /api/submissions…
apps/engine_api/   dvigatelning holatsiz HTTP qatlami (/api/engine/*)
config/            settings (base, dev, test, prod), urls
docs/              modul spetsifikatsiyalari (templates-spec.md, campaigns-spec.md, submissions-spec.md, exports-spec.md) — testlar shulardan yoziladi
tests/permissions/ endpointlar ro'yxati — ruxsatlar matritsasining boshlanishi (10-bosqichda kengayadi)
fixtures/          report-templates.json, expected-findings.json, golden/engine-parity.json (frontend/seed nusxasi);
                   organizations.json — tashkilotlar seed'i (TO'QIMA, pastga qarang)
scripts/           sync_fixtures.py
```

## Ishga tushirish (lokal, Windows PowerShell)

```powershell
uv venv .venv --python 3.10
uv pip install --python .venv\Scripts\python.exe -r requirements\dev.txt
```

Baza (bir marta): volume'lar, `.env.db` (konteyner paroli) va `.env` (`DATABASE_URL`, `TEST_DATABASE_URL` — o'sha parol bilan):

```powershell
docker volume create akm_pgdata
docker volume create akm_media
Copy-Item .env.db.example .env.db ; Copy-Item .env.example .env   # parollarni to'ldiring
docker compose up -d db
.venv\Scripts\python.exe manage.py migrate
.venv\Scripts\python.exe manage.py seed_organizations
```

Foydalanuvchi yaratish (parol terminalda so'raladi; AKM uchun `--org` — tashkilot kodi yoki id'si) va server:

```powershell
.venv\Scripts\python.exe manage.py createuser boshqaruvchi --full-name "F.I.Sh." --roles manager
.venv\Scripts\python.exe manage.py createuser kosonsoy --full-name "F.I.Sh." --roles akm --org d-nm-01
.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

API hujjati va sinab ko'rish: <http://127.0.0.1:8000/api/docs> (`auth_login` → «Try it out»).
Bu kompyuterda lokal bazaga seed kiritilgan (14 hudud, 204 tashkilot) va dev foydalanuvchilari yaratilgan:
`boshqaruvchi` (manager), `rahbar` (leader), `admin` (manager + leader — rol tanlash), `kosonsoy` (tuman AKM —
Kosonsoy, `d-nm-01`), `namangan` (viloyat AKM — `r-nm`). Parol — `.env` dagi `AKM_USER_PASSWORD`.

Frontend bilan birga: `frontend/.env.local` da `AKM_DRF_URL=http://127.0.0.1:8000` bo'lsa, Next.js brauzerning
`/drf/*` so'rovlarini shu serverning `/api/*` yo'llariga proksilaydi. AKM hisobot sahifasida «Yuborish» bosilganda
tanlangan shakllar serverda qayta tekshiriladi va natija brauzerdagi bilan solishtiriladi.

## Endpointlar (1-bosqich)

| Yo'l | Nima qiladi |
|---|---|
| `GET /api/health` | Xizmat holati, dvigatel versiyasi, baza holati |
| `GET /api/engine/meta` | 21 qoida turi, jiddiylik darajalari, 20 KPI, standart ball sozlamalari |
| `POST /api/engine/validate` | Bitta shaklni saqlamasdan tekshirish: topilmalar, ball, to'ldirilganlik |
| `POST /api/engine/validate-set` | Tashkilotning bir davrdagi barcha shakllari + e'lon bali |
| `POST /api/engine/precheck` | Shablon tuzilmasi va qoidalarini e'londan oldin tekshirish |
| `POST /api/engine/kpi` | KPI hisoblash |
| `GET /api/schema`, `/api/docs` | OpenAPI shartnomasi va Swagger UI |

Bu endpointlar holatsiz (bazaga yozmaydi). `ENGINE_API_PUBLIC=0` bo'lsa faqat tizimga kirgan foydalanuvchiga ochiq
(prod standarti; istalgan rol, rol tanlash shart emas). So'rovlar cheklovi: `ENGINE_THROTTLE_RATE`.

## Endpointlar (2-bosqich: `core`)

| Yo'l | Kimga | Nima qiladi |
|---|---|---|
| `POST /api/auth/login` | hamma | `{login, password}` → sessiya cookie'si + `{user, role, scope, expiresAt, idleExpiresAt}` |
| `POST /api/auth/logout` | hamma | Sessiyani yopadi (`204`; sessiya bo'lmasa ham) |
| `GET /api/auth/me` | kirgan | Joriy foydalanuvchi, tanlangan rol, qamrov, muddatlar. `401` bo'lsa ham CSRF cookie beradi |
| `POST /api/auth/role` | kirgan | `{role}` — bir nechta roli borlar rol tanlaydi/almashtiradi |
| `GET /api/audit` | boshqaruvchi | Audit jurnali: `?limit=50&before=<id>&action=&actorId=&objectType=&objectId=` → `{results, nextBefore}` |

**Kirish va sessiya**

- Parol argon2 bilan xeshlanadi; siyosat: kamida 10 belgi, login/F.I.Sh.ga o'xshamasin, keng tarqalgan yoki faqat
  raqamli bo'lmasin. Xato sababi oshkor qilinmaydi: noto'g'ri parol, yo'q yoki faol bo'lmagan foydalanuvchi — bir xil `401`.
- Sessiya PostgreSQL'da (`django_session`), cookie `akm_sessionid`: httpOnly, `SameSite=Lax`, prod'da `Secure`.
  Mutlaq muddat **8 soat** (kirishdan; faollik surmaydi), faoliyatsizlik **30 daqiqa** (har faol so'rov yangilaydi).
  `X-AKM-Background: 1` sarlavhali so'rov (polling) faoliyatsizlik hisoblagichini yangilamaydi. Muddati o'tgan sessiya
  bazadan o'chiriladi, cookie tozalanadi → `401` `session_expired`. Har bir kirish yangi sessiya ochadi (eski kalit
  yopiladi). Parol o'zgarsa yoki foydalanuvchi faolsizlantirilsa — sessiyalari yopiladi.
- **CSRF:** o'zgartiruvchi so'rovlarda (kirish ham) `X-CSRFToken` sarlavhasi = `akm_csrftoken` cookie qiymati
  (JS o'qiy oladi; `GET /api/auth/me` beradi; kirishda yangilanadi). Boshqa saytdan kelgan so'rov (`Origin`) rad
  etiladi. Frontend boshqa manzilda bo'lsa — `CSRF_TRUSTED_ORIGINS`.
- **Urinishlar cheklovi:** 10 daqiqada bitta login uchun 8 ta, bitta IP'dan 20 ta xato → `429` + `Retry-After` (parol
  to'g'ri bo'lsa ham). Muvaffaqiyatli kirish login hisoblagichini tozalaydi. Hisob bazada (`core_login_attempt`,
  login — kalitli xesh ko'rinishida). IP: `NUM_PROXIES` (dev 0 — `X-Forwarded-For`ga ishonilmaydi; prod standarti 1 — nginx).
- **Rollar:** `akm`, `manager`, `leader`. Bitta rolli foydalanuvchida rol darhol tanlanadi; ko'p rollida `role: null` —
  rol tanlanmaguncha rolga bog'liq endpointlar `403` `role_required`. Tekshiruv har so'rovda tanlangan rol bo'yicha.

**Qamrov** — `apps/core/scope.py → scope_for(user, role)` (yagona joy): boshqaruvchi va rahbar — hammasi; viloyat AKM —
o'zi + tumanlari (o'qish); tuman AKM — faqat o'zi; «o'ziniki» (`is_own_org`) — faqat AKMning o'z tashkiloti.
`get_queryset()` lar `scope.org_q("organization_id")` dan foydalanadi (`apps.core.permissions.current_scope(request)`).
Tashkilot `user.organization` dan (FK → `organizations.Organization`) o'qiladi; `scope_for` undan faqat `pk`, `level`
(`national`/`region`/`district`) va `district_ids()` ni kutadi. Tashkilotsiz AKM hech narsani ko'rmaydi.

**Audit** — `apps.core.audit.record(action, request=…, obj=…, before=…, after=…)`: kim, qachon, rol, amal, obyekt,
oldingi/keyingi qiymat, IP; chaqiruvchining tranzaksiyasida yoziladi; parol/token kabi maydonlar yashiriladi.
`AuditLog` ni o'zgartirish va o'chirish model darajasida taqiqlangan (`AuditLogImmutableError`).
Hozir yoziladigan amallar: `auth.login`, `auth.login_failed`, `auth.logout`, `auth.role`, `user.create`;
3-bosqichdan: `organization.create`, `organization.update`, `organization.update_moderated`, `organization.archive`,
`organization.activate`, `organization.move`, `organization.seed`, `profile_request.create`, `profile_request.cancel`,
`profile_request.approve`, `profile_request.reject`.

**Xato kodlari** (`{"detail", "code", "errors"?}`): `validation_error` 400 · `not_authenticated`, `session_expired`,
`authentication_failed` 401 · `permission_denied`, `role_required`, `role_not_assigned`, `csrf_failed` 403 ·
`not_found` 404 · `conflict` 409 (optimistik qulf: `BaseModel.save_versioned`) · `invalid_state` 409 (amal obyekt
holatiga to'g'ri kelmaydi: `apps.core.exceptions.StateConflict`) · `confirmation_required` 409 (amal alohida tasdiq talab
qiladi: `ConfirmationRequired`) · `throttled` 429. Ayrim `invalid_state` javoblarida qo'shimcha kalit bo'ladi (yuborishda
`problems` — xato sinfidagi `extra`).

**Yangi endpoint qo'shganda:** standart ruxsat — `HasRole` (kirgan + rol tanlagan; `allowed_roles = (...)` bilan
toraytiriladi; bitta yo'lda usullar har xil rollarga ochiq bo'lsa — `allowed_roles = {"GET": None, "POST": (Role.MANAGER,)}`).
Endpoint va uning har bir usuli `tests/permissions/test_endpoint_inventory.py` dagi `INVENTORY` ga yozilmaguncha test yiqiladi.

## Endpointlar (3-bosqich: `organizations`)

| Yo'l | Kimga | Nima qiladi |
|---|---|---|
| `GET /api/regions` | istalgan rol | Hududlar: `{results: [{id, code, name, shortName, population, tile}]}` |
| `GET /api/organizations` | istalgan rol | Ma'lumotnoma: `?level=&regionId=&parentId=&status=&q=` → `{results: [Organization]}` |
| `POST /api/organizations` | boshqaruvchi | Yangi viloyat yoki tuman (shahar) AKM: `{name, shortName, type, level, regionId, parentId?}` → `201` |
| `GET /api/organizations/<id>` | istalgan rol | Karta: tashkilot + `history` (o'zgarishlar tarixi) |
| `PATCH /api/organizations/<id>` | AKM (o'ziniki), boshqaruvchi | Profilni o'zgartirish: `{version, name?, shortName?, type?, profile?: {…}}` → `{organization, request}` |
| `POST /api/organizations/<id>/archive`, `/activate` | boshqaruvchi | Arxivlash / qayta faollashtirish (o'chirish yo'q) |
| `POST /api/organizations/<id>/move` | boshqaruvchi | Tuman (shahar) AKMni boshqa hududga ko'chirish: `{regionId}` |
| `GET /api/organizations/profile-requests` | istalgan rol | Moderatsiya so'rovlari: `?status=&orgId=` → `{results: [ProfileRequest]}` |
| `POST /api/organizations/profile-requests/<id>/decision` | boshqaruvchi | Qaror: `{decision: "approved" \| "rejected", note?}` → `{request, organization}` |

`Organization` shakli `frontend/types/domain.ts` dagidek (`id`, `level`, `parentId`, `name`, `shortName`, `type`, `regionId`,
`status`, `profile{…}`), qo'shimcha: `code` (seed kaliti), `version`, `updatedAt`, `restricted`. Id'lar — butun son.
To'liq sxema: `/api/docs`.

**Kim nimani ko'radi (reja 2.2, 22-invariant).** Ro'yxat va karta hammaga ochiq, lekin profil tafsilotlari faqat
qamrovdagilarda: tuman AKM — o'ziniki; viloyat AKM — o'zi va tumanlari; boshqaruvchi va rahbar — hammasi. Qolganlarida
`restricted: true`: faqat nomi, darajasi, turi, hududi, holati, `profile.fullName`, `address.region/district`; direktor,
telefonlar, e-pochta, manzil, joylashuv, suratlar, bino, ijtimoiy tarmoqlar, punktlar, aholi soni va tarix — bo'sh
(prototipdagi `redactOrg`). Qidiruv (`q`) faqat nom bo'yicha. Moderatsiya so'rovlarini AKM faqat o'z tashkiloti bo'yicha
ko'radi (viloyat AKM ham tumanlarinikini ko'rmaydi), boshqaruvchi va rahbar — hammasini.

**Profilni o'zgartirish (`PATCH`).** Faqat yuborilgan maydonlar o'zgaradi; ro'yxatlar (`workingHours`, `photos`,
`mobilePoints`, `directorHistory`, `contacts.phones`) to'liq almashtiriladi; noma'lum kalit — `400` (jim o'tkazilmaydi).
`version` majburiy: mijoz o'qigan versiya bazadagidan farq qilsa — `409 conflict` (26-invariant).
- **Boshqaruvchi** — darhol saqlanadi (`request: null`); `name`, `shortName`, `type` ni ham o'zgartira oladi (tur darajaga
  mos bo'lishi shart). Holat, daraja va hudud `PATCH` bilan o'zgarmaydi — arxivlash / ko'chirish amallari bor.
- **AKM** — faqat o'z tashkiloti va faqat `profile.*` (reestr maydoni — `403`). O'zgarish profilga **yozilmaydi**:
  moderatsiya so'rovi yaratiladi (`request.status = "pending"`, `changes: [{field, from, to}]`). Bitta tashkilotda bitta
  kutilayotgan so'rov bo'ladi: AKM yana o'zgartirsa, eskisi `cancelled` bo'ladi va maydonlari yangisiga qo'shiladi (bir xil
  maydon uchun — keyingi qiymat); hamma o'zgarishni qaytarib olsa — so'rov bekor qilinadi. Viloyat AKM tumanlarinikini
  o'zgartira olmaydi (2-invariant), rahbar — hech narsani (3-invariant).
- **Qaror** — faqat boshqaruvchi, bir marta: `approved` → o'zgarishlar shu paytdagi profil ustiga yoziladi (versiya oshadi);
  `rejected` → profilga tegilmaydi. Qaror berilgan yoki bekor qilingan so'rov — `409 invalid_state`. Qaror haqida AKMga
  bildirishnoma 8-bosqichda qo'shiladi (`services._notify_decision` — hozircha bo'sh joy).

**Reestr qoidalari.** Tashkilot o'chirilmaydi — faqat arxivlanadi (23-invariant: `DELETE` yo'q, `Organization.delete()`
xato beradi; suratlar va punktlar ham olib tashlanganda `removed_at` bilan belgilanadi). Milliy kutubxona bitta va
arxivlanmaydi; har hududda bitta faol viloyat AKM (baza cheklovi); ostida faol tumanlari bor viloyat AKM arxivlanmaydi;
yuqori tashkiloti arxivda bo'lgan tuman faollashtirilmaydi. Ko'chirish faqat tuman (shahar) AKM uchun: `regionId` va
`parentId` (yangi hududning viloyat AKMi) o'zgaradi, qamrov darhol yangi daraxtdan hisoblanadi. Barcha amallar auditga
yoziladi; kartadagi `history` shu yozuvlardan olinadi.

### Tashkilotlar seed'i

```powershell
.venv\Scripts\python.exe manage.py seed_organizations                  # fixtures/organizations.json
.venv\Scripts\python.exe manage.py seed_organizations --file real.json --update
```

⚠️ **`fixtures/organizations.json` — TO'QIMA ro'yxat.** U prototipdan (`frontend/services/mock/geo.ts`) vaqtincha olingan:
Milliy kutubxona + 14 viloyat AKM + 189 tuman (shahar) AKM. Nomlar va tarkib real reestrga mos kelmaydi (masalan Buxoroda
«Kogon shahar» yo'q), hudud aholisi — taxminiy, tumanlar aholisi — bo'sh. Real ro'yxat Milliy kutubxonadan kelishi kerak
(reja 14-bo'lim, 5-savol) — o'shanda shu fayl almashtiriladi, kod o'zgarmaydi.

Fayl formati: `national` (`code`, `name`, `shortName`, `type`, `region` — hudud kodi, ixtiyoriy `fullName`, `district`,
`population`) va `regions[]` (`code`, `name`, `shortName`, `population`, `tile{x, y}`, `organization{…}` — viloyat AKM,
`districts[]` — tuman / shahar AKMlari: `code`, `name`, `shortName`, `type`, `district`, `population`).

Buyruq idempotent: tashkilot `code` bo'yicha taniladi, bor bo'lsa qayta yaratilmaydi. Standart holatda mavjud yozuvlarga
tegilmaydi (ilova orqali kiritilgan o'zgarishlar saqlanadi). `--update` mavjudlarining faqat reestr maydonlarini (nomi,
qisqa nomi, turi, hududi, yuqori tashkiloti) fayldagiga keltiradi — ilova orqali qilingan qayta nomlash va ko'chirishlarni
ham qaytaradi, shuning uchun faqat ro'yxat almashtirilganda ishlatiladi; profil va holatga tegmaydi. Hech narsa
o'chirilmaydi: faylda yo'q tashkilotlar haqida faqat ogohlantiriladi (kerak bo'lsa boshqaruvchi arxivlaydi). Fayl
yaroqsiz bo'lsa hech narsa yozilmaydi.

### 3-bosqichdan qolgan ishlar va ochiq savollar

- **Real tashkilotlar ro'yxati** (nomlar, ierarxiya, aholi soni) — yuqorida. Lokal bazadagi 204 tashkilot — to'qima.
- **Moderatsiya doirasi — qaror qilingan (2026-11-19).** AKMning **har qanday** profil o'zgarishi moderatsiyadan o'tadi
  (reja bo'yicha; loyiha egasi tasdiqladi). Bu prototipdan farq qiladi: u yerda faqat «muhim» maydonlar (`name`,
  `shortName`, `type`, `parentId`, `profile.stir`, `profile.fullName`) moderatsiyaga ketar, qolgani (telefon, ish vaqti,
  suratlar) darhol saqlanar edi, AKM nomi/turini ham so'rashi mumkin edi — bu yerda reestr maydonlari faqat
  boshqaruvchida. 11-bosqichda (frontendni ulash) profil sahifasidagi «muhim maydonlar» belgilari shunga moslanadi.
- **Surat fayllari yuklanmaydi.** `photos[].url` va `director.photoUrl` — havola matni (`https://…` yoki `/…`). Fayl saqlash
  infratuzilmasi 6-bosqichda paydo bo'ldi (`MEDIA_ROOT`, hajm / tur / mazmun tekshiruvi — `apps/submissions/files.py`), lekin
  tashkilot suratlarini yuklash endpointi hali yo'q.
- **Bildirishnomalar** (`moderation_request` — boshqaruvchiga, `profile_approved` — AKMga) — 8-bosqich.
- ~~«Ko'chirilganda eski hisobotlar joyida qoladi»~~ — 6-bosqichda: hisobot yaratilgan paytdagi hududini o'zida saqlaydi
  (`Submission.region` → `regionId`); yig'indilar (9-bosqich) shundan hisoblanadi. Kim ko'rishi esa joriy daraxtdan
  (`scope_for`): ko'chirilgan tumanning eski hisobotlarini yangi viloyat AKMi ko'radi.
- Arxivlangan tashkilot foydalanuvchilari tizimga kira oladi va o'z kartasini ko'radi (cheklov qo'yilmagan — 5-bosqichda
  e'lon qamrovi faqat faol tashkilotlarni oladi).
- `OPTIONS` so'rovi usullari har xil rollarga ochiq yo'llarda (`/api/organizations`, `/api/organizations/<id>`) `403` qaytaradi.

### 2-bosqichdan qolgan ishlar va ma'lum cheklovlar

- **Audit jadvalini baza darajasida himoyalash** (UPDATE/DELETE'ni taqiqlovchi trigger yoki ilova foydalanuvchisiga
  faqat `INSERT`/`SELECT` huquqi — reja 10.6): `RunSQL` migratsiyasi kerak, shuning uchun alohida tasdiq bilan qilinadi.
- **Foydalanuvchilarni boshqarish API'si yo'q** — hozircha `manage.py createuser` (`--org` — tashkilotga bog'lash).
  Mavjud foydalanuvchining tashkilotini o'zgartirish uchun buyruq yo'q (hozircha `manage.py shell`).
- **Tozalash ishlari** (8-bosqich, `jobs`): `manage.py clearsessions` (foydalanuvchi qaytib kelmagan eskirgan
  sessiyalar) va eski `core_login_attempt` yozuvlari.
- Sessiya kaliti bazada ochiq saqlanadi (Django standarti; prototipda sha256 xeshi edi) — baza nusxasiga ega bo'lgan
  kishi 8 soatgacha amal qiladigan sessiyani ishlatishi mumkin.
- `createuser` dagi parol siyosati xabarlari Django'dan keladi (inglizcha).
- E-IMZO, SMS, OneID yo'q (`User.external_id` — OneID uchun joy).

## Endpointlar (4-bosqich: `templates`)

To'liq shartnoma: [docs/templates-spec.md](docs/templates-spec.md).

| Yo'l | Kimga | Nima qiladi |
|---|---|---|
| `GET /api/templates` | istalgan rol | Shakllar (har versiya — alohida element): `?status=&code=&familyId=&full=` → `{results: [...]}` |
| `POST /api/templates` | boshqaruvchi | Yangi shakl (qoralama, 1-versiya, yangi oila): `{code, title, …}` → `201` |
| `GET /api/templates/<id>` | istalgan rol | To'liq shakl (`ReportTemplate` + `revision`) |
| `PATCH /api/templates/<id>` | boshqaruvchi | Qoralamani saqlash: `{revision, …maydonlar}` → `{template, precheck}` |
| `DELETE /api/templates/<id>` | boshqaruvchi | Qoralamani o'chirish → `204` |
| `POST /api/templates/<id>/publish` | boshqaruvchi | E'lon qilish (avvalgi e'lon qilingan versiya arxivga o'tadi) |
| `POST /api/templates/<id>/new-version` | boshqaruvchi | Yangi versiya qoralamasi (`201`) yoki mavjud qoralama (`200`) |
| `POST /api/templates/<id>/duplicate` | boshqaruvchi | Nusxa — yangi oila, yangi kod: `{code, title}` → `201` |
| `POST /api/templates/<id>/archive` | boshqaruvchi | E'lon qilingan versiyani arxivlash |
| `GET /api/templates/<id>/precheck` | boshqaruvchi | E'lon oldi tekshiruvi: `{issues, errors, warnings, ok}` |

**Versiyalar.** Har bir yozuv — shaklning bitta versiyasi; `familyId` bir shaklning barcha versiyalarini bog'laydi.
JSON'dagi `version` — shakl versiyasi (frontend `ReportTemplate.version`); optimistik qulf hisoblagichi bu yerda
`revision` deb ataladi (boshqa modullarda — `version`).

**19-invariant: e'lon qilingan versiya o'zgarmaydi.** `PATCH` faqat qoralamada ishlaydi (`409 invalid_state`); bundan
tashqari model darajasida himoyalangan — `Template.save()`, `Template.objects.filter(…).update(…)` va `delete()` e'lon
qilingan yoki arxiv versiyaning mazmunini o'zgartirishga / o'chirishga urinishda xato beradi (`PublishedTemplateImmutable`,
`TemplateNotDeletable`). Ruxsat etilgan yagona o'zgarish — `published → archived`. Holat faqat `transitions.py` orqali o'zgaradi.

**Kod.** `^[A-Z][A-Z0-9]*$`, ≤ 12 belgi. Kod boshqa oilada arxivlanmagan versiya bo'lsa — band; butunlay arxivlangan
oilaning kodi qayta ishlatilishi mumkin. Oila bir marta e'lon qilingach kodi o'zgarmaydi (hisobotlar va havolalar shu
kodga bog'langan). Baza cheklovlari: oilada bitta qoralama va bitta e'lon qilingan versiya; kodda bitta e'lon qilingan.

**Saqlash va e'lon oldi tekshiruvi.** Tuzilma (ustun/qator daraxtlari, qoidalar) so'rovda tekshiriladi (`400`) —
dvigatel API'si bilan bir xil qoidalar (`apps/engine_api/validators.py`). Qoralama precheck xatolari bilan ham saqlanadi
(ish jarayonida shakl vaqtincha buzuq bo'lishi tabiiy) — `PATCH` javobida `precheck` qaytadi; xatolar faqat e'lon
qilishni to'xtatadi (`409`: «E'lon qilib bo'lmaydi: N ta xato — …»). Prototip ham shunday ishlaydi.

**Ko'rinish.** Qoralamalar faqat boshqaruvchiga ko'rinadi (AKM va rahbar uchun ro'yxatda yo'q, `GET` — `404`);
e'lon qilingan va arxiv versiyalar hammaga ochiq. Bu prototipdan qat'iyroq (u yerda qoralamalar ham hammaga sinxronlanardi).

**Nusxa.** O'z kodiga havolalar yangi kodga ko'chiriladi — `engine.rename_template_code` (frontend
`renameTemplateCode` bilan aynan mos, golden test bilan tekshiriladi).

### Shakllar seed'i

```powershell
.venv\Scripts\python.exe manage.py seed_templates
```

`fixtures/report-templates.json` dan (`engine.seed.seed_templates()`): 10 ta e'lon qilingan shakl (J1–J7, J9, J10, IR) va
bo'sh J8 qoralamasi. Idempotent — shu kodli shakl bazada bo'lsa o'tkazib yuboriladi; mavjud yozuvlar o'zgarmaydi.
Istisno: **hech qachon to'ldirilmagan bo'sh qoralama** (avvalgi seed yaratgan bo'sh J7 kabi) seed'dagi tayyor shakl bilan
to'ldiriladi va e'lon qilinadi (e'lon oldi tekshiruvi va audit bilan). Seed'dagi vaznlardan ball sozlamalarida yo'qlari
qo'shiladi (J7 = 5), boshqaruvchi o'zgartirgan vaznlarga tegilmaydi. Shu kompyuterdagi bazada J7 shu yo'l bilan e'lon qilindi.

**J7 — moddiy-texnik baza** (manba: «Buxoro viloyat, tuman (shahar) AKMlar 2025 yil 9-oylik hisobot.xlsx», 7-ilova):
qatorlar — 1 «Balansda saqlovchi (jami)» = 1.1 AKM + 1.2 boshqa tashkilotlar (tizim hisoblaydi), 2 «Xodimlar uchun»,
3 «Foydalanuvchilar uchun», 4 «Holati» = 4.1 yaroqli + 4.2 yaroqsiz (tizim hisoblaydi); ustunlar — texnik uskunalar
(kompyuter, printer, skaner, imkoniyati cheklanganlar uchun maxsus texnika, boshqalar), mebel (stol, stul, shkaf, stelaj,
boshqalar), internet (mavjud / mavjud emas — «+» belgisi, faqat 1.1-qatorda). Qoidalar: «Holati» jami = balansdagi jami
(xato), xodimlar + foydalanuvchilar uchun = balansdagi jami (ogohlantirish — asoslash mumkin), sonlar butun (xato).
Barcha son ustunlari `stock` (holatiga). Buxoro faylidagi 14 ta blokning hammasi topilmasiz (100 ball) o'tadi. Davriylik —
chorak; vazn — 5. Namangan namunasida J7 yo'q, shuning uchun seed namunasi (`sample.values`) bo'sh.
Bazadan o'qilgan shakl bilan dvigatel natijasi seed'dan to'g'ridan-to'g'ri olingani bilan aynan bir xil (test bor).

### Yillik formalar («Модуллар.docx», 2026-11-30)

Mijoz yuborgan «Модуллар.docx» — Excel ko'rinishidagi J-jadvallar o'rniga **forma (anketa)** ko'rinishida to'ldiriladigan
yillik ma'lumotlar. E'lon mantiqi o'zgarmaydi (boshqaruvchi e'lon yaratadi, shakl va tashkilotlarni tanlaydi, AKM to'ldirib
yuboradi) — farq faqat ko'rinishda: shaklning `kind` i `form` (migratsiya `report_templates/0003`). Ma'lumot modeli, dvigatel,
avtosaqlash, ball, ko'rib chiqish — boshqa shakllar bilan bir xil; frontend `kind === 'form'` bo'lsa jadval o'rniga
`components/report/ReportForm.tsx` ni chizadi (bo'limlar — kartalar, `enum` — radio tugmalar, `longtext`, sana, fayl/rasm).

```powershell
.venv\Scripts\python.exe scripts\build_forms.py      # fixtures/forms.json ni qayta yaratadi (formalar manbasi — shu skript)
.venv\Scripts\python.exe manage.py seed_forms        # bazaga kiritadi (idempotent, e'lon qilingan holatda, davriylik — yil)
.venv\Scripts\python.exe manage.py upgrade_forms     # bazadagi formaga keyin qo'shilgan qatorlar — yangi versiya (idempotent)
```

| Kod | Nomi | Mazmuni |
|---|---|---|
| BINO | Bino | aholi, binolar soni, qurilgan/ta'mirlangan yil, yangi bino (qaror), moslashganlik, balans, maydonlar + rasmlar, o'rinlar, 8 ta holat ko'rsatkichi (isitish … kutubxonaga moslik) |
| MTB | Moddiy-texnika baza | kompyuterlar (jami = soz + nosoz), internet holati, texnik vositalar, mebel, stellajlar |
| FOND | Fond | umumiy fond tarkibi (bolalar, nodir, Brayl, ilmiy, audio/video, jurnal, gazeta, CD/DVD), kelib tushgan, mablag', obuna, hisobdan chiqarilgan, tillar (boshqa tillar — qator qo'shiladi) |
| KADR | Kadrlar | shtat, xodimlar, vakant, jinsi (= xodimlar), ma'lumoti, yoshi, malaka, staj, qabul/bo'shatish (sana oralig'i), raqamli ko'nikmalar, boshqaruv xodimlari |
| FOYD | Foydalanuvchi | yosh va toifa bo'yicha, jinsi, an'anaviy/onlayn a'zolik, ko'chma kutubxona, qayta ro'yxatdan o'tganlar |
| XIZMAT | Xizmat ko'rsatish | tashrif (an'anaviy / ko'chma / masofadan), berilgan resurslar |
| KOCHMA | Ko'chma kutubxona | kutubxonalar, bibliobuslar (jami hisoblanadi), punktlar, marshrutlar (oy/chorak/yil), aholi qamrovi, kitob berilishi |

Hali qilinmagan (mijozdan aniqlik kerak): bino holati bo'yicha umumiy indeks/ball va SVOD, normativ bo'yicha keyingi ta'mir
yili, «1 000 000 so'mga nechta kitob» ko'rsatkichi, marshrutlar xaritasi. Hujjatdagi boshqa modullar (Bildirgi, Bayon,
Chora-tadbir, yangilik ko'rinishidagi E'lon) hali kiritilmagan.

### 4-bosqichdan qolgan ishlar va ochiq savollar

- **Baza darajasidagi himoya (trigger).** O'zgarmaslik hozir model darajasida (ORM orqali o'tgan har qanday yozuv).
  To'g'ridan-to'g'ri SQL'dan ham himoyalash uchun PostgreSQL trigger kerak — bu `RunSQL` migratsiyasi, shuning uchun
  alohida tasdiq bilan qilinadi (audit jadvali triggeri bilan birga).
- ~~Global ball sozlamalari API'si~~ — 5-bosqichda qo'shildi (`/api/settings/scoring`); precheck endi joriy sozlamalardan
  foydalanadi.
- ~~Faol e'londa ishlatilayotgan shaklni arxivlash cheklovi~~ — 5-bosqichda qo'shildi (`409 invalid_state`).
- ~~J7 tuzilmasi kiritilmagan~~ — 2026-11-22 da qo'shildi (yuqorida). **J8** nima ekani noma'lum — bo'sh qoralama.
- J7 ning internet ustunlari `enum` («+»): dvigatel variantlar ro'yxatini tekshirmaydi — Excel import bilan noto'g'ri
  qiymat (masalan Buxoro tuman blokidagi «80») kirib qolishi mumkin; jadvalda esa «+» taklif qilinadi.
- Qoralama o'chirilganda mazmuni saqlanmaydi (auditda faqat kod, nom, versiya) — reja shunday («faqat qoralama o'chiriladi»).

## Endpointlar (5-bosqich: `campaigns` va ball sozlamalari)

To'liq shartnoma: [docs/campaigns-spec.md](docs/campaigns-spec.md).

| Yo'l | Kimga | Nima qiladi |
|---|---|---|
| `GET /api/campaigns` | istalgan rol | E'lonlar (davr bo'yicha yangisi birinchi): `?status=&period=&year=` → `{results: [...]}` |
| `POST /api/campaigns` | boshqaruvchi | Yangi e'lon (qoralama): `{title, period, templateIds, audience, opensAt, deadline, reminders?, latePolicy?}` → `201` |
| `GET /api/campaigns/<id>` | istalgan rol | E'lon (frontend `Campaign` + `version`) |
| `PATCH /api/campaigns/<id>` | boshqaruvchi | Qoralamani tahrirlash: `{version, …maydonlar}` |
| `DELETE /api/campaigns/<id>` | boshqaruvchi | Qoralamani o'chirish → `204` |
| `POST /api/campaigns/<id>/publish` | boshqaruvchi | E'lon qilish (bir marta); ball sozlamalari `scoringSnapshot` ga qotiriladi |
| `POST /api/campaigns/<id>/extend` | boshqaruvchi | Muddatni uzaytirish: `{orgId \| null, deadline, reason}` |
| `GET /api/campaigns/<id>/close-preview` | boshqaruvchi | Yopishdan oldin ko'rish: qamrov, muddati uzaytirilgan tashkilotlar |
| `POST /api/campaigns/<id>/close` | boshqaruvchi | Yopish: `{includeExtended?}` |
| `POST /api/campaigns/<id>/remind` | boshqaruvchi | Eslatma: `{orgIds}` → `{count, orgIds, delivered}` |
| `GET /api/campaigns/<id>/monitoring` | istalgan rol (qamrov bo'yicha) | Qamrov: tashkilotlar, shakllar, hududlar bo'yicha kutilayotgan hisobotlar |
| `GET /api/settings/scoring` | istalgan rol | Global ball sozlamalari (frontend `ScoringSettings` + `version`) |
| `PUT /api/settings/scoring` | boshqaruvchi | Sozlamalarni to'liq almashtirish: `{version, …barcha kalitlar}` |

**Holatlar.** `draft → published → closed`; holat faqat `apps/campaigns/transitions.py` orqali o'zgaradi (qulf + audit).
Tekshiruv tartibi barcha o'zgartiruvchi amallarda bir xil: mavjudlik (`404`) → holat (`409 invalid_state`) → tana (`400`) →
`version` (`409 conflict`) → amalning o'z qoidalari.

**Qoidalar (16–20-invariantlar).**
- **Bitta davrga bitta e'lon:** `published` yoki `closed` e'loni bor davr uchun qoralama yaratilmaydi va saqlanmaydi (`400`),
  e'lon qilinmaydi (`409`); baza darajasida — qisman unikal indeks. Bir davrga bir nechta *qoralama* bo'lishi mumkin
  (prototipdagi kabi) — ulardan faqat bittasi e'lon qilinadi.
- **E'londa shakl kodlari takrorlanmaydi** (`400`; baza cheklovi `(campaign, code)`). Shakl — aniq versiya
  (`CampaignTemplate.template` → `Template` yozuvi) va faqat `published` holatidagisi tanlanadi.
- **Faqat qoralama tahrirlanadi va o'chiriladi; e'lon qilish bir marta.** Bundan tashqari model darajasida himoyalangan
  (`PublishedCampaignImmutable`, `CampaignNotDeletable`, `ExtensionImmutable`): e'lon qilingan e'lonning davri, shakllari,
  qamrovi, kechikish siyosati va `scoring_snapshot` i ORM orqali ham o'zgarmaydi; holat faqat oldinga yuradi.
- **Qotirish:** e'lon qilinganda shu paytdagi global sozlamalar `scoringSnapshot` ga nusxalanadi — sozlamalar keyin
  o'zgarsa ham e'lon o'sha qoidalar bilan baholanadi. Shakl versiyalari e'londa aniq yozuvlarga bog'langan.
- **Uzaytirish:** yangi muddat amaldagidan qat'iy keyin; hamma uchun (`orgId: null` — umumiy `deadline` yangilanadi) yoki
  bitta tashkilot uchun (`DeadlineExtension`); yopilgan e'londa uzaytirish yo'q. Tashkilotning amaldagi muddati —
  `coverage.effective_deadline()`.
- **Yopish:** alohida uzaytirilgan muddati hali tugamagan tashkilotlar bo'lsa — faqat `includeExtended: true` bilan
  (`409 confirmation_required`). **Eslatma** — faqat faol e'londa.
- **Shakllar:** faol (`published`) e'londa ishlatilayotgan shakl versiyasini qo'lda arxivlab bo'lmaydi (`409`). Yangi
  versiyani e'lon qilish cheklanmaydi: e'lon o'zi bog'langan (endi arxiv) versiya bilan davom etadi.

**Ko'rinish.** Qoralama e'lon faqat boshqaruvchiga ko'rinadi. AKM `extensions` da faqat umumiy va o'z qamrovidagi
tashkilotlarga (tuman AKM — o'ziniki, viloyat AKM — o'zi va tumanlariniki) berilgan uzaytirishlarni ko'radi; monitoring ham
qamrov bo'yicha filtrlanadi (`scope_for`).

**Qamrov** (`apps/campaigns/coverage.py`): faqat faol, `national` bo'lmagan tashkilotlar; `orgIds` berilgan bo'lsa — faqat
o'shalar, aks holda daraja (+ hududlar) bo'yicha; har bir tashkilotga uning darajasi shaklning `appliesTo` sida bo'lgan
shakllar. `plan()` — joriy reestrdan reja (qoralama va e'lon qilish uchun); e'lon qilingach qamrov **qotadi**:
`current()` uni yaratilgan hisobotlardan o'qiydi (keyin arxivlangan tashkilot qamrovda qoladi, keyin yaratilgani kirmaydi).
Monitoring (`statusCounts` — yetti holat bo'yicha sonlar), yopish-preview (`unsent`, `returned`, `awaitingReview`),
uzaytirish va eslatma shu qotgan qamrov va haqiqiy hisobot holatlaridan foydalanadi.

**Ball sozlamalari.** Bazada bitta yozuv (`scoring_settings`, `pk = 1`); birinchi murojaatda `fixtures/report-templates.json`
dagi `scoring` qiymatlari bilan yaratiladi. Model va servis `apps/templates` da (`ScoringSettings`,
`scoring_settings.current()` / `update()`), chunki ularni shakllarning e'lon oldi tekshiruvi ham ishlatadi. Saqlash qoidalari
prototipdagi `settingsProblems` bilan bir xil: manfiy qiymat yo'q, sifat indeksi ulushlari yig'indisi 1 (±0.001), e'lon
qilingan shakllar vaznlari yig'indisi > 0. `/api/engine/*` (holatsiz) o'zgarmagan: so'rovda `settings` berilmasa seed
standartidan foydalanadi.

### 5-bosqichdan qolgan (keyingi bosqichlardagi) ishlar

Hisobotlarga oid qism 6-bosqichda ulandi (`apps/campaigns/hooks.py` → `apps/submissions/transitions.py`): e'lon qilinganda
hisobotlar, yopishda `missed`, uzaytirishda qayta ochish, «ishi qolgan» tashkilotlar, holat sonlari, qotgan qamrov.
Qolgani — bildirishnomalar:

| Nima | Bosqich | Ilgak | Hozir |
|---|---|---|---|
| Bildirishnomalar: `campaign_published`, «Muddat uzaytirildi», `deadline_missed`, `reminder` | 8 | `on_published`, `on_extended`, `on_closed`, `on_reminded` | yuborilmaydi; eslatmada `delivered: false` (faqat auditga yoziladi) |
| Avtomatik muddat eslatmalari (`reminders`: 3 va 1 kun oldin) | 8 (`jobs`) | — | `reminders` faqat saqlanadi |

Ochiq savollar va qarorlar:
- **Bir davrga bir nechta qoralama** — prototipdagi qoida olindi (reja «bitta davrga bitta e'lon» deydi; cheklov hisobotlari
  bor — e'lon qilingan / yopilgan — e'lonlarga qo'llanadi). Qat'iyroq variant kerak bo'lsa — bitta unikal cheklov.
- **Ball sozlamalari `apps/templates` da** (reja uni `campaigns` bilan birga tilga oladi): bog'liqlik bir tomonlama qolishi
  uchun — `campaigns` → `templates`. Teskari yagona murojaat — arxivlash cheklovi (`templates/transitions.py`, kechiktirilgan import).
- **«9-oylik» davr** (reja 14-bo'lim, 3-savol) hali yo'q. `Campaign.period` — matn; yangi davr turi uchun baza migratsiyasi
  kerak emas: `engine/periods.py`, `apps/engine_api/validators.py::check_period` va frontend `lib/periods.ts` kengaytiriladi.
- **Avtomatik yopish** (reja 14-bo'lim, 4-savol) yo'q — e'lon faqat qo'lda yopiladi.
- Shaklning davriyligi (`periodicity`) e'lon davriga mosligi tekshirilmaydi (prototipda ham faqat standart tanlov).
- Lokal bazada e'lon yo'q (seed qilinmagan): sinash uchun `/api/docs` orqali yarating.
- E'lon qilingandan keyin yaratilgan tashkilotga hisobot yaratilmaydi (qamrov qotgan) — «faol e'longa tashkilot qo'shish»
  amali yo'q; kerak bo'lsa alohida amal sifatida qo'shiladi (hisobot yaratish — `transitions.create_for_campaign`, idempotent).

## Endpointlar (6-bosqich: `submissions`)

To'liq shartnoma: [docs/submissions-spec.md](docs/submissions-spec.md).

| Yo'l | Kimga | Nima qiladi |
|---|---|---|
| `GET /api/submissions` | istalgan rol (qamrov) | Hisobotlar (qisqa): `?campaignId=&orgId=&regionId=&templateId=&templateCode=&period=&status=&updatedAfter=&limit=&after=` → `{results, nextAfter}` |
| `GET /api/submissions/<id>` | istalgan rol (qamrov) | To'liq hisobot: qiymatlar, izohlar, fayllar, asoslashlar, tarix, nusxalar |
| `PATCH /api/submissions/<id>/values` | AKM (o'ziniki) | Avtosaqlash: `{version, values, dynamicRows?}`; eskirgan `version` → `409 conflict` |
| `POST /api/submissions/<id>/validate` | istalgan rol (qamrov) | Saqlamasdan tekshirish (serverda, to'liq kontekst bilan): topilmalar, ball, `problems`, `canSubmit` |
| `POST /api/submissions/submit` | AKM (o'ziniki) | Yuborish: `{ids, confirm: true}` — hammasi yoki hech biri |
| `POST /api/submissions/<id>/comments` | AKM (o'ziniki) | Katak izohi: `{cell, text, kind?: akm \| na_reason}` |
| `POST /api/submissions/<id>/comments/<izoh>/resolve` | AKM (o'ziniki), boshqaruvchi | Izohni hal qilingan deb belgilash |
| `POST /api/submissions/<id>/attachments` | AKM (o'ziniki) | Fayl yuklash (`multipart/form-data`: `file`, `rowCode?`) |
| `GET /api/submissions/<id>/attachments/<fayl>/download` | istalgan rol (qamrov) | Faylni yuklab olish |
| `DELETE /api/submissions/<id>/attachments/<fayl>` | AKM (o'ziniki) | Faylni olib tashlash (yozuv saqlanadi) → `204` |
| `POST /api/submissions/<id>/justifications` | AKM (o'ziniki) | Topilmani asoslash: `{findingKey, text}` |
| `GET /api/submissions/<id>/versions/<raqam>` | istalgan rol (qamrov) | Yuborish nusxasi (qiymatlari bilan) |
| `GET /api/submissions/org-result` | istalgan rol (qamrov) | Tashkilotning e'lon bo'yicha bali: `?campaignId=&orgId=` |

**Holatlar.** `not_started → draft → submitted → (7-bosqich: in_review → accepted / returned)`; `returned → submitted`;
e'lon yopilganda `not_started` / `draft` / `returned` → `missed`; muddat uzaytirilganda `missed → not_started`. Holat faqat
`apps/submissions/transitions.py` orqali o'zgaradi (qulf + `SubmissionEvent` + audit). Hisobotlar hech qachon o'chirilmaydi.

**Qamrov (2-, 3-, 22-invariantlar).** O'qish: tuman AKM — o'ziniki; viloyat AKM — o'zi va tumanlari; boshqaruvchi va rahbar —
hammasi; qamrovdan tashqaridagi hisobot — `404` (barcha endpointlarda, fayl yuklab olishda ham). Yozish — faqat AKM va faqat
o'z tashkilotining hisoboti: boshqaruvchi va rahbar — `403`, tumanining hisobotini ochgan viloyat AKM — `403`.
Tekshiruv tartibi: rol (`403`) → mavjudlik / qamrov (`404`) → egalik (`403`) → holat (`409 invalid_state`) → tana (`400`) →
`version` (`409 conflict`).

**Avtosaqlash (1-, 26-invariantlar).** Faqat `not_started` / `draft` / `returned` holatida; `values` — to'liq jadval;
noma'lum qator yoki ustun — `400`; birinchi o'zgarishli saqlash `not_started → draft`; o'zgarishsiz saqlash hech narsani
o'zgartirmaydi. `version` faqat hisobot yozuvini (qiymatlar, holat) qulflaydi — izoh, fayl va asoslash uni oshirmaydi
(faqat `updatedAt`). Saqlashda dvigatel ishlamaydi: to'liq tekshiruv — `validate` (so'ralganda) va yuborishda.

**Yuborish (4–8-, 10-invariantlar).** Avval barcha tanlangan hisobotlar qulflanadi va tekshiriladi; bittasida muammo bo'lsa —
`409 invalid_state` + `problems: [{id, templateCode, code, message}]` (`not_editable`, `campaign_closed`,
`campaign_not_open`, `empty`, `blockers`), hech narsa yozilmaydi. Topilmalar va ball **serverda** dvigatel bilan hisoblanib
qotiriladi (`findings`, `score`, `frozenScore`); sozlamalar — e'lonning `scoringSnapshot` i; kontekst —
`apps/submissions/evaluation.py` (shu tashkilotning shu e'londagi boshqa shakllari, oldingi davr hisoboti, yig'ma davr
choraklari). Kechikish (`lateDays`) faqat birinchi yuborishda, Toshkent kalendar kunlarida, tashkilotning amaldagi
muddatiga nisbatan; qayta yuborishda o'zgarmaydi. Har yuborishda `SubmissionVersion`; boshqaruvchining hal qilinmagan
izohlari `resolved` bo'ladi. Qaytarilganlik jarimasi shakl balida emas — faqat e'lon balida (`org-result`, 9-invariant).

**Asoslash.** Topilma serverda aniqlanadi (`ruleId`, `valueStamp` mijozdan olinmaydi); qiymat o'zgarsa asoslash eskiradi
(`validate` javobida `state: "stale"`); eskirgan «qabul qilingan» asoslash ballni qaytarmaydi.

**Fayllar.** `MEDIA_ROOT` ga saqlanadi (Docker'da `/app/media` — `akm_media` volume; lokalda `media/`), bazada faqat havola;
pdf, jpg, jpeg, png, doc, docx, xls, xlsx; ko'pi bilan 10 MB (`AKM_ATTACHMENT_MAX_BYTES`), hisobotga 30 ta; tur
kengaytmadan aniqlanadi va fayl boshi shu turga mosligi tekshiriladi. `MEDIA_URL` ataylab yo'q: fayl faqat qamrov
tekshiruvidan o'tadigan yuklab olish endpointi orqali beriladi. O'chirilgan fayl diskda qoladi (`removed_at`).

### 6-bosqichda BAJARILMAGAN (keyingi bosqichlarga qolgan) ishlar

| Nima | Bosqich | Qayerda joy qoldirilgan | Hozir |
|---|---|---|---|
| Ko'rib chiqish: `submitted → in_review`, qabul, qaytarish, ommaviy qabul, asoslash qarori, boshqaruvchining katak izohi | 7 (`review`) | `transitions.ALLOWED` (o'tishlar bor), `transitions.py` boshidagi izoh; `accepted_at`, `return_count`, `Justification.decided_*`, izoh turi `manager` | amallar yo'q — yuborilgan hisobot `submitted` bo'lib qoladi |
| Bildirishnomalar: `report_received`, `justification_received` | 8 | `apps/submissions/hooks.py`: `on_submitted`, `on_justified` (bo'sh) | yuborilmaydi |
| Hududdagi o'rin, reyting, yig'indilar (`AggregateSnapshot`), eksport | 9 (`analytics`) | `Submission.region`, qotirilgan ballar, `fill` | yo'q |
| E-IMZO | keyin | `SubmissionEvent.signature` (bo'sh) | yuborishda `confirm: true` |
| Excel'dan import (`import` turidagi izohlar) | keyin | izoh turi modelda bor | API orqali yaratib bo'lmaydi |
| Yuklangan fayllarni zaxiralash (`akm_media`), eski olib tashlangan fayllarni tozalash | 0 / 8 (`jobs`) | — | zaxira skriptlari hali yo'q (0-bosqich qoldig'i) |
| Antivirus tekshiruvi | keyin | `files.inspect` | faqat tur va fayl boshi tekshiriladi |

Qarorlar va ochiq savollar (to'liq ro'yxat — spetsifikatsiyaning 14-bo'limi):
- **Saqlashda dvigatel ishlamaydi** (reja «saqlashda va yuborishda qayta tekshiradi» deydi): avtosaqlash faqat tuzilmani
  tekshiradi; server natijasi `validate` va yuborishda. Kerak bo'lsa frontend saqlashdan keyin `validate` ni chaqiradi.
- **Izoh va fayl faqat tahrir holatida** (reja jadvali bo'yicha; prototipda cheklanmagan edi).
- **Yuborish xatosi — `409` + `problems`** (prototipda birinchi xato matni bilan `400`); **`confirm: true` majburiy**.
- **Qaytarilganlik:** e'lon balida `returnCount` lar yig'indisi × jarima (prototip va dvigatel shunday). Mijoz «necha marta
  qaytarilsa ham bir marta 5 ball» desa — bitta joy: `evaluation.org_campaign_result`.
- **Ommaviy o'tishlar** (e'lon qilish, yopish, uzaytirish oqibati) uchun alohida audit yozuvi yo'q — e'lon amalining yozuvi +
  har bir hisobotda `SubmissionEvent`.
- **Oldingi davr sifatida `not_started` hisobot ham olinadi** (faqat `missed` chiqariladi) — prototip bilan aynan bir xil.
  To'g'risi «faqat qabul qilingan» bo'lishi mumkin — mijoz bilan aniqlanadi (ikkala dvigatel va golden testlarga ta'sir qilmaydi,
  faqat `evaluation.py`).
- Arxivlangan tashkilot foydalanuvchisi o'z hisobotini tahrirlay va yubora oladi (cheklov qo'yilmagan).

## 7–11-bosqichlar (ko'rib chiqish, bildirishnomalar, analitika, frontend)

| Yo'l | Kimga | Nima qiladi |
|---|---|---|
| `GET /api/review/queue` | boshqaruvchi | Qaror kutayotgan hisobotlar (eng eskisi birinchi), `clean`, `pendingJustifications` |
| `POST /api/review/bulk-accept` | boshqaruvchi | `{ids}` → `{accepted, skipped}` — faqat toza hisobotlar |
| `POST /api/submissions/<id>/review/start` · `/comment` · `/accept` · `/return` | boshqaruvchi | Ko'rib chiqishni boshlash; katak izohi `{cell, text}`; qabul `{note?}`; qaytarish `{reason, cells?}` |
| `POST /api/submissions/<id>/review/justifications/<jid>` | boshqaruvchi | Asoslash qarori `{accept, note?}` |
| `GET /api/notifications` · `/unread-count`, `POST /api/notifications/<id>/read` · `/read-all` | har kim (o'ziniki) | Bildirishnomalar |
| `GET /api/analytics/campaigns/<id>/results` | har kim (AKM — o'z hududi, qiymatlarsiz) | Tashkilotlar bali, sifat indeksi, o'rin; hududlar kesimi |
| `GET /api/analytics/campaigns/<id>/aggregate` · `/kpi` · `/export` | qamrov bo'yicha | Yig'ma jadval, KPI, Excel (`?regionId=&orgId=`) |
| `GET /api/submissions/dump` | qamrov bo'yicha | To'liq hisobotlar to'plami (frontend sinxronlashi uchun; `updatedAfter`) |

Qoidalar (11–15-, 21-, 25-invariantlar): qabuldan oldin barcha kutilayotgan asoslashlarga qaror; yakunlangan hisobotga qaror
berilmaydi; eski qiymat uchun yozilgan asoslash qabul qilinmaydi; yopilgan e'londagi hisobot qaytarilmaydi; qaytarishda
`returnCount + 1` va `frozenScore` tozalanadi; yig'ma qiymatlar faqat qabul qilingan hisobotlardan; eslatma `dedup_key` bilan
bir marta. Jonli sinov: yuborish → qaytarish → qayta yuborish → qabul → e'lon bali 95 (100 − 5).

**Rejali ishlar:** `python manage.py run_scheduler` (har 15 daqiqada eslatmalar) — serverda alohida konteyner
(`docker-compose.yml` → `scheduler`) yoki cron bilan `send_deadline_reminders`.

**Frontend bilan ishlatish (lokal):** `frontend/.env.local` da `AKM_DRF_URL=http://127.0.0.1:8000` va `NEXT_PUBLIC_AKM_DRF=1`;
backend `runserver 127.0.0.1:8000`, frontend `npm run dev`; kirish — `createuser` bilan yaratilgan login va parol. Demo
rejimiga qaytish: `NEXT_PUBLIC_AKM_DRF=0`. Frontend boshqa portda bo'lsa — `.env` da `CSRF_TRUSTED_ORIGINS`
(dev standarti: 3000 va 3001-portlar).

**Brauzerda qo'lda tekshirilgan (2026-11-22, haqiqiy backend bilan):** kirish (AKM, viloyat AKM, boshqaruvchi, rahbar);
AKM — bosh sahifa, hisobotlar, katakka qiymat (avtosaqlash), «tatbiq etilmaydi» + sabab, yuborish va qayta yuborish oynasi
(server tekshiruvi bilan), ballar, bildirishnomalar (hammasini o'qildi), profil → moderatsiya; boshqaruvchi — panel, navbat,
katakka izoh, qaytarish, ommaviy qabul, e'lon monitoringi, muddatni uzaytirish, e'lon qoralamasini yaratish / o'chirish,
konstruktorda shakl yaratish / saqlash, sozlamalarni saqlash, moderatsiya qarori, statistika, reyting; rahbar — panel,
reyting, tashkilot kartasi, tahliliy hisobotlar, hisobotni ko'rish; viloyat AKM — hudud sahifasi (tuman hisobotini o'qiydi,
o'zgartira olmaydi — 403). Fayl yuklash / yuklab olish / o'chirish — proksi orqali API darajasida.
**Brauzerda bosib ko'rilmagan:** fayl biriktirish tugmasi (fayl tanlash oynasi), asoslash yozish va unga qaror, e'lonni
ustadan e'lon qilish va yopish, eslatma yuborish, tashkilot yaratish / arxivlash / ko'chirish, shaklni e'lon qilish va yangi
versiya, yakka qabul tugmasi.

### Ma'lum kamchiliklar va qolgan ishlar (7–11)

- **Testlar:** 7–9-bosqich va frontend ko'prigi uchun avtomatik test yo'q; to'liq `pytest` oxirgi o'zgarishlardan keyin
  ishga tushirilmagan. Eskirgani aniq: e'lon ilgaklari endi bildirishnoma yozadi (`remind` javobida `delivered: true`) —
  5-bosqichning `delivered: false` kutadigan testlari yiqiladi; `docs/campaigns-spec.md` ning bildirishnoma qismi ham yangilanmagan.
- **Frontend:** sahifalar hisob-kitobni avvalgidek brauzerda, do'konga yuklangan hisobotlardan qiladi (boshqaruvchi / rahbar
  kirganda barcha hisobotlar `dump` orqali yuklanadi — e'lonlar ko'payganda sekinlashadi; backenddagi analitika endpointlari
  hozircha faqat AKMning «hududdagi o'rin»i uchun ishlatiladi). Excel eksport tugmalari brauzerdagi eski eksportni ishlatadi
  (`/api/analytics/…/export` ulanmagan). Demo almashtirgich (Alt+1…4), OneID / E-IMZO tugmalari va «Demo javoblar» backend
  rejimida ishlamaydi. Konstruktorda saqlash fonda yuboriladi (xato bo'lsa xabar chiqadi). Tashkilot kartasidagi o'zgarishlar
  tarixi va yuborish nusxalarining qiymatlari do'konga yuklanmaydi. Tashkilot suratlarini yuklash yo'q.
- **Foydalanuvchilar:** boshqarish sahifasi / API yo'q — `manage.py createuser` (203 ta AKM uchun ommaviy yaratish buyrug'i kerak).
- **Analitika:** `AggregateSnapshot` va PDF yo'q; davrlar dinamikasi, anomaliyalar, solishtirish — faqat frontendda (brauzer hisobi).
- **Infra (0-bosqich qoldig'i):** zaxira nusxa skriptlari, CI, prod image sinovi qilinmagan.
- Lokal bazada sinov ma'lumoti bor: «2026-yil 4-chorak hisoboti» e'loni (203 tashkilot × J1–J3) va sinov bildirishnomalari.

## Django admin (`/admin/`)

`/admin/` (oxirida "/" bilan) — Django admin. Kirish **faqat boshqaruvchi** roliga (`User.is_staff` = faol + `manager`;
alohida superuser yo'q), login sahifasi `/api/auth/login` dagi urinishlar cheklovidan o'tadi. To'liq tavsif —
[docs/admin-spec.md](docs/admin-spec.md):

| Bo'lim | Nima qilish mumkin |
|---|---|
| Hamma jadval (23 ta) | **to'liq CRUD**: ro'yxat, ko'rish, qo'shish, tahrirlash, o'chirish (2026-11-23 talabi) |
| Foydalanuvchilar | + rollar belgisi, parolni almashtirish |
| Tashkilotlar | + «Arxivlash» / «Faollashtirish» amallari |
| E'lonlar | + «Qoralamani o'chirish», «Yopish», «E'lonni hisobotlari bilan butunlay o'chirish»; oddiy o'chirish ham hisobotlari bilan |
| Audit jurnali | faqat ko'rish |
| Tizim sozlamalari | «Jadval tekshiruvi yoqilgan» (pastda) |

Bog'liq yozuvi bor obyektni (masalan foydalanuvchilari bor tashkilot) admin o'chirmaydi va nima to'sayotganini ko'rsatadi. **Sinov e'lonlarini hisobotlari bilan tozalash** — faqat buyruq bilan (pilotdan oldin):
`manage.py reset_test_data --yes-i-have-a-backup` — nimalar o'chishini ko'rsatadi va «TOZALASH» deb so'raydi; e'lonlar,
hisobotlar, bildirishnomalar o'chadi; foydalanuvchilar, tashkilotlar, shakllar, sozlamalar va audit jurnali qoladi.
Windows: `deploy\windows\reset-test-data.ps1` (avval zaxira oladi).

### Tizim sozlamalari

«Tizim sozlamalari» — `SystemSettings`, bitta yozuv:

- **«Jadval tekshiruvi yoqilgan»** (standart — yoqilgan). Belgi **olib tashlansa**, hisobot jadvallaridagi xatolar umuman
  hisobga olinmaydi: serverda (`apps/submissions/evaluation.py`) ham, brauzerdagi jonli tekshiruvda ham topilmalar
  chiqmaydi, bloklovchi xato yuborishni to'xtatmaydi, ball jarimasiz. O'zgarmaydi: qiymatlarni saqlash, holat va muddat
  tekshiruvlari, butunlay bo'sh shaklni yubormaslik. Bu **vaqtinchalik chora** (qoidalar ba'zan noto'g'ri ishlayotgani
  uchun). Belgi o'chiq paytda yuborilgan hisobotlar topilmasiz va 100 ball bilan qotadi — qayta yoqilganda ular o'zgarmaydi.
- Har bir o'zgarish audit jurnaliga yoziladi (`settings.system_update`: kim, qachon, oldingi va yangi qiymat).
- Frontend sozlamani `GET /api/settings/system` (`{validationEnabled, updatedAt}`) orqali kirishda va har ~20 soniyada
  o'qiydi; o'chiq bo'lsa nazorat panelida «Jadval tekshiruvi vaqtincha o'chirilgan» yozuvi chiqadi.
- Lokal: `runserver` dan keyin <http://127.0.0.1:8000/admin/> — boshqaruvchi login va paroli bilan (masalan `boshqaruvchi`).
  Prod'da admin CSS/JS uchun `manage.py collectstatic` (`STATIC_ROOT`, standart `backend/staticfiles`) va nginx'da
  `/static/` kerak — hali sozlanmagan.
- Spetsifikatsiya: [docs/submissions-spec.md](docs/submissions-spec.md), 17-bo'lim.

## Testlar

```powershell
.venv\Scripts\python.exe -m pytest                 # hammasi (baza kerak: docker compose up -d db)
.venv\Scripts\python.exe -m pytest engine/tests    # faqat dvigatel (bazasiz)
.venv\Scripts\python.exe -m pytest --cov           # qamrov bilan
.venv\Scripts\python.exe -m ruff check . ; .venv\Scripts\python.exe -m ruff format --check .
.venv\Scripts\python.exe -m mypy engine apps config
.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
```

2-bosqichdan boshlab testlarga PostgreSQL kerak: `.env` dagi `TEST_DATABASE_URL`. pytest-django baza nomi oldiga
`test_` qo'shib (`test_akm`) alohida baza yaratadi va oxirida o'chiradi; dev bazasiga (`akm`) tegilmaydi. Vaqtga bog'liq
testlar (sessiya muddati, urinishlar cheklovi) — `time-machine`.

### TS dvigatel bilan moslik (golden)

`fixtures/golden/engine-parity.json` ni frontenddagi TS dvigatel hosil qiladi
(`frontend/lib/validation/parity.test.ts`): seed namunalari, sun'iy shablonlar (har bir qoida turi), tasodifiy
o'zgartirishlar — jami ~145 ta tekshiruv holati, shuningdek ifoda tili, son formatlash, muhrlar, ball, KPI, yig'ish,
davrlar, e'lon oldi tekshiruvi. Python natijasi qat'iy (tolerantliksiz) solishtiriladi: topilmalar tartibi, xabar
matnlari, avto-tuzatishlar, `stamp`. Xuddi shu fayl Vitest'da ham tekshiriladi — bir tomonda qoida o'zgarib,
ikkinchisida o'zgarmasa, testlar yiqiladi.

Qoida ataylab o'zgartirilganda (`frontend/` ichida, keyin `backend/` ichida):

```powershell
$env:GOLDEN_UPDATE='1'; npx vitest run lib/validation/parity.test.ts; Remove-Item Env:GOLDEN_UPDATE
```

```powershell
.venv\Scripts\python.exe scripts\sync_fixtures.py
```

### Ma'lum farqlar

- **IR bali:** `expected-findings.json` IR uchun 100 deydi, dvigatel (TS ham, Python ham) namunadagi haqiqiy xatolarni
  topib **84** beradi (IR-R03: reja 2 600, fakt 11 663; IR-R02: dalil yo'q). Qoidalar fixture'ga moslab buzilmagan —
  qaysi biri to'g'ri ekanini mijoz hal qiladi (rejaning 14-bo'limi, 7-savol).
- **`previous_stock_period("2000-Q1")`:** TS `1999-Q0` beradi (manfiy sonning qoldig'i), Python to'g'ri `1999-Q4`.
  Amalda uchramaydi; golden faylga kiritilmagan.
- **Ko'chirilmagan:** `IncrementalValidator` / `ruleDeps` (brauzerdagi jonli tahrir optimallashtiruvi) va
  `lib/templates/refactor.ts` (konstruktor) — serverda kerak emas.
- Qoida maydonida `null` — yo'q (`undefined`) bilan bir xil ko'riladi.
- **Formula cheklovi (faqat serverda):** 400 tadan ortiq element yoki 60 dan chuqur ichma-ich formulalar
  `ExprError` beradi (Python rekursiya chegarasidan himoya). TS'da bunday cheklov yo'q; real formulalar 10–20 element.

### API chegarasidagi himoya

So'rov avval `apps/engine_api/validators.py` da tekshiriladi (tuzilma, turlar, hajm: daraxt chuqurligi ≤ 12,
tugunlar ≤ 5 000, qoidalar ≤ 1 000, kataklar ≤ 250 000, matn ≤ 20 000 belgi). `test_robustness.py` tasodifiy
shablon/qoida/qiymatlar bilan (hypothesis) server hech qachon 500 qaytarmasligini tekshiradi.

### Lokal mashina eslatmasi

Bu kompyuterda Python **3.10.0** — unda `pytest 9.2+` va `hypothesis 6.150+` ichki xato beradi, shuning uchun
`requirements/dev.txt` da ular cheklangan. Python 3.10.1+ yoki 3.12 ga o'tilganda cheklovlarni olib tashlash mumkin.

## Docker

`docker-compose.yml` — rejadagi 10.2-bo'lim bo'yicha (`postgres:17`, external volume'lar). Volume'lar bir marta
qo'lda yaratiladi (`docker volume create akm_pgdata`, `docker volume create akm_media`). Yuklangan hisobot fayllari
`akm_media` da (`/app/media`) — u ham zaxiralanishi shart (reja 10.4).
**Hech qachon:** `docker compose down -v`, `docker volume rm/prune`, `docker system prune --volumes`.

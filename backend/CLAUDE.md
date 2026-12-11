# AKM MONITORING — backend (Django + DRF)

Reja va spetsifikatsiya: [../frontend/docs/DRF-BACKEND-REJA.md](../frontend/docs/DRF-BACKEND-REJA.md),
loyiha haqida: [../frontend/docs/LOYIHA-HAQIDA.md](../frontend/docs/LOYIHA-HAQIDA.md).
Har bir sessiya tegishli modul bo'limini (+ 2, 5, 6-bo'limlar) o'qib boshlaydi. Holat: [README.md](README.md).

## Buyruqlar (PowerShell, `backend/` ichida)

- Baza (lokal, port 5433): `docker compose up -d db`; migratsiya: `.venv\Scripts\python.exe manage.py migrate`
- Testlar: `.venv\Scripts\python.exe -m pytest` (baza kerak; faqat dvigatel, bazasiz: `... -m pytest engine/tests`).
  Ikki sessiya bir vaqtda test ishlatsa — ikkinchisi boshqa baza nomi bilan: `TEST_DATABASE_URL` (oxiri `/akm_agent`).
- OpenAPI tekshiruvi: `.venv\Scripts\python.exe manage.py spectacular --validate --fail-on-warn --file <fayl>`
- Lint: `.venv\Scripts\python.exe -m ruff check .` va `... -m ruff format --check .`; turlar: `... -m mypy engine apps config`
- Server: `.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000`
- Foydalanuvchi: `.venv\Scripts\python.exe manage.py createuser <login> --full-name "…" --roles akm|manager|leader [--org <kod|id>]`
- Tashkilotlar seed'i (idempotent): `.venv\Scripts\python.exe manage.py seed_organizations` (`fixtures/organizations.json` — hozircha TO'QIMA ro'yxat)
- J1–J10, IR jadval shakllari tizimda YO'Q (loyiha egasi qarori, 2026-12-04): `seed_templates` deploy'da chaqirilmaydi,
  qolganlari `manage.py remove_legacy_templates --yes` bilan o'chiriladi (deploy.sh / Windows skriptlari o'zi chaqiradi).
  `fixtures/report-templates.json` faqat dvigatel testlari va golden moslik uchun qoladi
- UI'da hisobot kampaniyasi (`Campaign`) «Hisobot yuborish» deb ataladi («e'lon» emas); shaklni nashr qilish — «e'lon qilish»
- Yillik formalar («Модуллар.docx», `kind = form`): `.venv\Scripts\python.exe scripts\build_forms.py` → `fixtures/forms.json`, so'ng `manage.py seed_forms` (idempotent; BINO, MTB, FOND, KADR, FOYD, XIZMAT, KOCHMA). Formalar tuzilmasi faqat `build_forms.py` da o'zgartiriladi;
  bazada e'lon qilingan formaga yangi qator — `upgrade_forms.PATCHES` ga ham yoziladi, `manage.py upgrade_forms` yangi versiya
  qilib e'lon qiladi (deploy o'zi chaqiradi; `docs/templates-spec.md` 7.1)
- Bino savolnomalari («ЕРП маданият», `resources/<hudud>`) → tashkilot profili va suratlari (`docs/org-import-spec.md`):
  `manage.py extract_buildings <papka> --region an --out <papka>` (bazaga yozmaydi; manifestni ko'rib tuzatiladi), so'ng
  `manage.py import_buildings <papka> [--dry-run]` (idempotent; foydalanuvchi o'zgartirgan maydonga tegmaydi). `.doc` — avval Word bilan `.docx`
- Golden fayllarni frontenddan olish: `.venv\Scripts\python.exe scripts\sync_fixtures.py` (`--check` — faqat tekshirish)
- Migratsiya tekshiruvi: `.venv\Scripts\python.exe manage.py makemigrations --check --dry-run`

## Qoidalar

- `engine/` Django, baza yoki tarmoq import qilmaydi (`engine/tests/test_no_django.py` buni tekshiradi).
- Dvigatel natijasi frontenddagi TS dvigatel bilan AYNAN bir xil bo'lishi shart. Qoida o'zgarsa: avval TS
  (`frontend/lib/validation`), keyin golden fayl (`GOLDEN_UPDATE=1 npx vitest run lib/validation/parity.test.ts`),
  `scripts/sync_fixtures.py`, so'ng Python. Sonlar/satrlar JS'dagidek formatlanadi — `engine/jscompat.py`.
- Holat faqat modulning `transitions.py` i orqali o'zgaradi (`templates`, `campaigns`, `submissions`).
  View yoki servisda holat maydonini to'g'ridan-to'g'ri o'zgartirish taqiqlangan.
- Qamrov faqat `scope_for()` orqali tekshiriladi (`apps/core/scope.py`; view'da — `apps.core.permissions.current_scope(request)`,
  queryset'da — `scope.org_q(...)`, egalik — `scope.is_own_org(...)`). View ichida rol yoki tashkilotni qo'lda solishtirish taqiqlangan.
- Ruxsat: standart — `HasRole` (tizimga kirgan + rol tanlagan); rol bo'yicha toraytirish — view'da `allowed_roles = (...)`
  yoki usul bo'yicha `allowed_roles = {"GET": None, "POST": (Role.MANAGER,)}`. Ochiq endpoint `AllowAny` ni aniq yozadi.
  Yangi endpoint va har bir usuli `tests/permissions/test_endpoint_inventory.py` dagi `INVENTORY` ga qo'shiladi.
- Xatolar: noto'g'ri ma'lumot — `ValidationError` (400); eskirgan versiya — `VersionConflict` (409 `conflict`); amal obyekt
  holatiga to'g'ri kelmasa — `StateConflict` (409 `invalid_state`); xavfli amal aniq tasdiqsiz kelsa —
  `ConfirmationRequired` (409 `confirmation_required`). Noma'lum kalitli so'rov jim o'tkazilmaydi (400). Xatoga tuzilgan
  tafsilot kerak bo'lsa — istisnoning `extra` lug'ati javobga qo'shiladi (masalan yuborishdagi `problems`).
  JSON sonlari uchun `apps.core.serializers.NumberField` (matn va `true`/`false` ni son deb qabul qilmaydi).
- Tashkilotlar o'chirilmaydi (faqat arxiv); AKM faqat o'z tashkilotining `profile.*` maydonlarini, moderatsiya orqali o'zgartiradi.
  Qamrovdan tashqaridagi tashkilot faqat `payloads.organization()` orqali (qisqartirilgan holda) chiqariladi.
- Shakllar (`apps/templates`, label `report_templates`): e'lon qilingan / arxiv versiya mazmuni o'zgarmaydi (19-invariant —
  model ham himoyalaydi); holat faqat `apps/templates/transitions.py` orqali o'zgaradi. JSON'da `version` — shakl versiyasi
  (model: `number`), optimistik qulf — `revision`. Dvigatelga shakl `Template.to_engine_dict()` orqali beriladi.
  Yangi modul avval `docs/<modul>-spec.md` ga yoziladi — testlar shundan chiqadi.
- E'lonlar (`apps/campaigns`, spetsifikatsiya — `docs/campaigns-spec.md`): holat (`draft → published → closed`) faqat
  `apps/campaigns/transitions.py` orqali o'zgaradi; faqat qoralama tahrirlanadi va o'chiriladi, e'lon qilish bir marta
  (16–18-invariantlar — model ham himoyalaydi: `PublishedCampaignImmutable`). O'zgartiruvchi amallarda tekshiruv tartibi:
  mavjudlik (404) → holat (409 `invalid_state`) → tana (400) → `version` (409 `conflict`) → amalning o'z qoidalari.
- Qamrov (qaysi tashkilot × qaysi shakl, tashkilotning amaldagi muddati) faqat `apps/campaigns/coverage.py` orqali
  hisoblanadi: `plan()` — joriy reestrdan reja (faqat faol tashkilotlar, shaklning `appliesTo` si bo'yicha; qoralama va
  e'lon qilish uchun); `current()` — e'lonning amaldagi qamrovi: e'lon qilingach hisobotlardan o'qiladi (qotgan).
  E'lon qilingan e'lon bilan ishlaydigan kod `current()` dan foydalanadi. View yoki boshqa modulda qayta yozilmaydi.
- Hisobotlar (`submissions`) va bildirishnomalar (8-bosqich) e'lon amallariga faqat `apps/campaigns/hooks.py` dagi ilgaklar
  orqali ulanadi (tranzaksiya ichida chaqiriladi; `apps.submissions` u yerda faqat funksiya ichida import qilinadi).
  Hali bajarilmagan narsa javobda `null` / `false` bilan ko'rsatiladi (`delivered`) — «yuborildi» deb ko'rsatilmaydi.
- Hisobotlar (`apps/submissions`, spetsifikatsiya — `docs/submissions-spec.md`): holat faqat
  `apps/submissions/transitions.py` orqali o'zgaradi (`transaction.atomic` + `select_for_update` + `SubmissionEvent` + audit);
  7-bosqich (`review`) amallari ham shu faylga qo'shiladi (`ALLOWED` da o'tishlari bor). Qiymatlar faqat `not_started` /
  `draft` / `returned` da o'zgaradi; yozish — faqat AKM va faqat o'z tashkiloti (`services.owned()`); o'qish — faqat
  `services.readable()` (qamrovdan tashqarida — 404, fayllar ham). Tekshiruv tartibi: rol (403) → mavjudlik / qamrov (404) →
  egalik (403) → holat (409 `invalid_state`) → tana (400) → `version` (409 `conflict`).
- Ball va topilmalar faqat serverda hisoblanadi: dvigatel konteksti YAGONA joyda — `apps/submissions/evaluation.py`
  (shu tashkilotning shu e'londagi boshqa shakllari, oldingi davr, choraklar; sozlamalar — e'lonning `scoring_snapshot` i).
  Yuborishda `findings` / `score` / `frozen_score` qotiriladi; mijoz yuborgan ball yoki topilma qabul qilinmaydi (400).
  Qaytarilganlik jarimasi shakl baliga emas, faqat e'lon baliga qo'llanadi (`evaluation.org_campaign_result`).
- Hisobot va unga bog'langan yozuvlar o'chirilmaydi (`NeverDeleted`); yuborish nusxalari va holat tarixi faqat qo'shiladi
  (`HistoryImmutable`); almashtirilgan asoslash — `superseded_at`, olib tashlangan fayl — `removed_at`.
- Fayllar `MEDIA_ROOT` da (Docker: `akm_media` volume), bazada faqat havola; `MEDIA_URL` yo'q — fayl faqat qamrov
  tekshiruvidan o'tadigan endpoint orqali beriladi. Tur / hajm / mazmun tekshiruvi — `apps/submissions/files.py`.
- Xodimlar (`apps/staff`, spetsifikatsiya — `docs/staff-spec.md`): AKM o'z xodimlarini kiritadi, moderatsiya YO'Q;
  xodim o'chirilmaydi (`dismissed_at`); lavozimlar ma'lumotnomasi — `Position` (faqat boshqaruvchi / admin yuritadi; AKM yangi lavozim qo'sha olmaydi,
  «Boshqa…» 2026-12-07 da yopildi). Hujjat turlari: ishga qabul buyrug'i, obyektivka (`objective`) — alohida.
  Xodimda avval bo'lim (`Department`, ro'yxat tashkilot darajasiga qarab: `region` / `district`), so'ng shu bo'limdagi
  lavozim (`DepartmentPosition`) tanlanadi; boshlang'ich tuzilma — `0004_seed_departments` (loyiha egasi, 2026-12-07).
  Bajariladigan fayl tekshiruvi tizim bo'ylab YAGONA joyda — `apps/core/uploads.py` (xodim hujjatlari: `inspect_any`).
- E'lon davri tanlanmaydi (loyiha egasi qarori, 2026-12-04): `period` berilmasa — joriy yil (`YYYY-Y`); bir davrga bir
  nechta e'lon mumkin (16-invariant yangilangan, `docs/campaigns-spec.md`).
- Bildirishnoma yozishning yagona yo'li — `apps.notifications.services.notify()` (amal tranzaksiyasida); modullar uni faqat
  o'z `hooks.py` i orqali chaqiradi (`apps/campaigns/hooks.py`, `apps/submissions/hooks.py`). «O'qildi» — har foydalanuvchiga alohida.
- Ko'rib chiqish (`apps/review` — faqat view'lar) amallari `apps/submissions/transitions.py` da: `accept`, `bulk_accept`,
  `return_for_revision`, `decide_justification`, `review_comment`. Analitika (`apps/analytics`) faqat o'qiydi; yig'ma
  qiymatlar faqat `accepted` hisobotlardan.
- Eksport (`apps/exports`, spetsifikatsiya — `docs/exports-spec.md`; hali qurilmagan): Excel/PDF — bazadagi vazifa
  (`ExportJob`) + ishchi (`run_export_worker`), tayyor bo'lsa `export_ready` bildirishnomasi. Raqamlar faqat
  `apps.analytics.services` dan (eksport o'z hisobini yozmaydi); fayl tranzaksiyadan tashqarida tuziladi, yakunlash +
  bildirishnoma + audit — bitta tranzaksiyada; faylni faqat muallif, o'sha rol bilan yuklab oladi.
- Tizim sozlamalari (`apps.core.models.SystemSettings`, bitta yozuv) — o'qish faqat `apps/core/system_settings.py` orqali
  (keshlanmaydi), o'zgartirish — faqat Django admin (`/admin/`, `apps/core/admin.py`, faqat boshqaruvchi, audit bilan).
  `validation_enabled = False` — jadval tekshiruvi vaqtincha o'chirilgan: `evaluation.evaluate()` qoidalarni ishlatmaydi
  (topilmasiz natija).
- Django admin (`docs/admin-spec.md`): har modul o'z `admin.py` ida; umumiy asos — `apps/core/admin_base.py`
  (`FullAdmin`, `ReadOnlyAdmin`, `register_rest`). Loyiha egasining talabi (2026-11-23): admin'da HAMMA jadval uchun
  to'liq CRUD (audit jurnali — faqat o'qish); model himoyalari faqat admin'da chetlab o'tiladi (`raw_save`, `raw_delete`),
  e'lon/hisobot o'chirish — `apps/submissions/purge.py`; har amal auditga (`admin.add/change/delete`, `campaign.purge`).
  Yangi model qo'shilsa — admin'da o'zi paydo bo'ladi (`register_rest`). Hammasini tozalash — `manage.py reset_test_data`.
  Admin yo'llari (`admin/`) API emas: ruxsatlar ro'yxati (`INVENTORY`) ularni o'tkazib yuboradi.
- Frontend ko'prigi: `frontend/services/drf.ts` (`NEXT_PUBLIC_AKM_DRF=1`). Endpoint yoki javob shakli o'zgarsa — o'sha
  fayldagi mapping ham yangilanadi.
- Global ball sozlamalari — bitta yozuv (`ScoringSettings`, `apps/templates`); o'qish va yozish faqat
  `apps/templates/scoring_settings.py` orqali (`current()`, `update()`), keshlanmaydi. E'lon qilingan e'lon global
  sozlamalar bilan emas, o'zining `scoring_snapshot` i bilan baholanadi (18-invariant). `apps/engine_api` (holatsiz) —
  istisno: `settings` berilmasa seed standartidan foydalanadi.
- Ilovalar bog'liqligi bir tomonlama: `submissions` → `campaigns` → `templates`, `organizations` → `core`. Teskari murojaat
  faqat ikki joyda va faqat funksiya ichidagi import bilan: `templates/transitions.py` (faol e'londagi shaklni arxivlash
  cheklovi) va `campaigns/hooks.py` (hisobotlar).
- Davr kaliti (`2026-Q3`, `2026-H1`, `2026-Y`) yaroqliligi bitta joyda: `apps/engine_api/validators.py::check_period`
  (+ `engine/periods.py`). Yangi davr turi (masalan «9-oylik») shu yerda va frontend `lib/periods.ts` da qo'shiladi —
  bazada cheklov faqat umumiy formatga, migratsiya kerak emas.
- Har bir o'zgartiruvchi amal audit jurnaliga yoziladi — faqat `apps.core.audit.record()` orqali (amal bilan bitta tranzaksiyada).
  `AuditLog` o'zgartirilmaydi va o'chirilmaydi. Hech narsa jismonan o'chirilmaydi (soft delete).
- Modellar `apps.core.models.BaseModel` dan meros oladi (`created_at`, `updated_at`, `version`); mijozdan kelgan o'zgarish
  `save_versioned(expected_version=…)` bilan saqlanadi (to'qnashuv → 409).
- So'rov serializerlari `apps.core.serializers.UzSerializer` dan meros oladi (o'zbekcha xato matnlari).
- Yagona saqlash joyi — PostgreSQL. SQLite, Redis, Celery qo'shilmaydi.
- Migratsiyada `RemoveField`, `DeleteModel` yoki `RunSQL` bo'lsa, avval tasdiq so'raladi.
- `AUTH_USER_MODEL = "core.User"` — o'zgartirilmaydi. Kirish: sessiya cookie'si + CSRF (`X-CSRFToken`); tafsilot — README.
- Testlarni o'chirish yoki ularni kodga moslab o'zgartirish taqiqlangan. Test yiqilsa — avval qaysi biri xato ekani
  aniqlanadi. Testlar spetsifikatsiyadan yoziladi (kodni yozgan sessiya emas).
- Production bazaga ulanish yo'q. `.env` da production `DATABASE_URL` bo'lmaydi.
- Taqiqlangan buyruqlar: `docker compose down -v`, `docker volume rm/prune`, `docker system prune`,
  `manage.py flush`, `DROP DATABASE`, `TRUNCATE` (`.claude/settings.json`).
- Javob va xato matnlari o'zbek tilida (lotin). Xato formati: `{"detail", "code", "errors"?}` (`apps/core/exceptions.py`).
- API yo'llari oxirida "/" yo'q (`APPEND_SLASH = False`): `/api/engine/validate`.
- JSON maydon nomlari frontend turlari (`frontend/types/domain.ts`) bilan bir xil — camelCase.
- Python 3.10 bilan mos kod (lokal mashina 3.10.0; Docker — 3.12).

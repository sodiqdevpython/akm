# 4-bosqich: `templates` — spetsifikatsiya

Manba: [DRF-BACKEND-REJA.md](../../frontend/docs/DRF-BACKEND-REJA.md) 4.3-bo'lim, 5-bo'lim («Shakl» holatlar mashinasi),
6-bo'lim (18–19-invariantlar); prototip: `frontend/services/api.ts` (`templatesCore`),
`frontend/services/templatesApi.test.ts`, `frontend/types/domain.ts` (`ReportTemplate`).

Testlar shu hujjatdan yoziladi (koddan emas). Kod shu hujjatga moslanadi.

## 1. Tushunchalar

- **Shakl (template)** — hisobot shaklining bitta **versiyasi**: ustun va qator daraxtlari, qoidalar, ball sozlamasi.
- **Oila (family)** — bitta shaklning barcha versiyalari (`familyId` bir xil). Oila ichida kod (`code`) bir xil.
- **Holat:** `draft` (qoralama) → `published` (e'lon qilingan) → `archived` (arxiv).

```
draft ──(e'lon qilish)──► published ──(yangi versiya)──► yangi draft (version + 1)
  │                           └─(arxivlash)──► archived
  └─(o'chirish) — faqat qoralama
```

**Asosiy invariant (19):** e'lon qilingan yoki arxivlangan versiyaning mazmuni hech qachon o'zgarmaydi. O'zgarish faqat
yangi versiya orqali. E'lon (campaign) shaklga aniq versiya bilan bog'lanadi — eski hisobotlar buzilmaydi.

## 2. Model

Ilova: `apps/templates/` (Django `label = "report_templates"`), model `apps.templates.models.Template`
(`apps.core.models.BaseModel` dan meros: `created_at`, `updated_at`, `version` — optimistik qulf hisoblagichi).

| Model maydoni | JSON | Izoh |
|---|---|---|
| `id` | `id` (son) | |
| `family` (UUID) | `familyId` (matn) | oilaning barcha versiyalarida bir xil |
| `code` | `code` | `^[A-Z][A-Z0-9]*$`, 1–12 belgi (J1, J10, IR …) |
| `title` | `title` | bo'sh emas, ≤ 300 |
| `description` | `description` | matn, standart `""` |
| `kind` | `kind` | `matrix` \| `single_row` \| `dynamic_list` \| `plan_fact` (standart `matrix`) |
| `periodicity` | `periodicity` | `quarter` \| `half_year` \| `year` (standart `quarter`) |
| `number` | `version` | **shakl versiyasi** (1, 2, 3 …) — frontend `ReportTemplate.version` |
| `status` | `status` | `draft` \| `published` \| `archived` |
| `unit` | `unit` | matn yoki `null` |
| `applies_to` | `appliesTo` | `national` / `region` / `district` ro'yxati (standart `["region", "district"]`) |
| `columns`, `rows`, `rules` | o'sha nom | JSONB ro'yxatlar (standart `[]`) |
| `disabled_cells` | `disabledCells` | `"qatorKodi/ustun.yo'li"` ro'yxati (standart `[]`) |
| `scoring` | `scoring` | `{maxScore, weight, severityPenalty?}` (standart `{"maxScore": 100, "weight": 10}`) |
| `auto_rule_overrides` | `autoRuleOverrides` | `{qoidaId: {penalty?, severity?}}` (standart `{}`) |
| `sections` | `sections` | matnlar ro'yxati yoki `null` (plan_fact bo'limlari) |
| `note` | `note` | matn, standart `""` |
| `published_at`, `archived_at` | `publishedAt`, `archivedAt` | ISO vaqt yoki `null` |
| `created_at`, `updated_at` | `createdAt`, `updatedAt` | ISO vaqt (Toshkent, `+05:00`) |
| `version` (BaseModel) | `revision` | **optimistik qulf** — har saqlashda +1; `PATCH` da majburiy |

> DIQQAT: JSON'dagi `version` — shakl versiyasi (model: `number`); qulf hisoblagichi JSON'da `revision` deb ataladi
> (boshqa modullarda u `version`, lekin bu yerda `version` nomi frontend turida band).

`Template.to_engine_dict()` — dvigatelga beriladigan dict: `engine.seed.seed_templates()` elementlari bilan bir xil
camelCase kalitlar (`id`, `familyId`, `code`, `title`, `kind`, `periodicity`, `version`, `status`, `columns`, `rows`,
`rules`, `disabledCells`, `scoring`, `appliesTo`, `autoRuleOverrides`, …). API javobidagi shakl obyekti = shu dict +
`revision`.

### Baza cheklovlari

- `(family, number)` — yagona;
- bitta oilada ko'pi bilan bitta `draft` va ko'pi bilan bitta `published`;
- bitta kodda ko'pi bilan bitta `published` va ko'pi bilan bitta `draft` (butun jadval bo'yicha).

### Model darajasidagi himoya (19-invariant — view'ni chetlab o'tganda ham)

- `status != draft` bo'lgan yozuvning **mazmun maydonlarini** (yuqoridagi jadvaldagi `code` … `note`, `number`, `family`)
  o'zgartirib `save()` qilish → `apps.templates.models.PublishedTemplateImmutable` (RuntimeError vorisi).
  Ruxsat etilgan yagona o'zgarish: `published → archived` (`status`, `archived_at`).
- `Template.objects.filter(...).update(...)` — tanlovda `draft` bo'lmagan yozuv bo'lsa va mazmun maydoni o'zgartirilsa →
  `PublishedTemplateImmutable`.
- `delete()` (obyekt yoki queryset) — `draft` bo'lmagan yozuv uchun → `apps.templates.models.TemplateNotDeletable`
  (RuntimeError vorisi). Qoralama jismonan o'chiriladi (reja shunday; hech qachon e'lon qilinmagan ish nusxasi).
- `archived → published` yoki `published → draft` kabi orqaga o'tish yo'q (`PublishedTemplateImmutable`).

## 3. Kod bandligi

Kod **band** — agar BOSHQA oilada shu kodli, `archived` bo'lmagan (ya'ni `draft` yoki `published`) versiya bo'lsa.
Butunlay arxivlangan oilaning kodi qayta ishlatilishi mumkin.

Kod o'zgarishi (faqat qoralamada, `PATCH`):
- oilada kamida bitta `draft` bo'lmagan versiya bo'lsa (oila qachondir e'lon qilingan) → kod o'zgarmaydi (`409 invalid_state`);
- aks holda yangi kod band bo'lmasligi kerak (`400`). Server havolalarni o'zi qayta yozmaydi (konstruktor buni mijozda qiladi).

## 4. Endpointlar

Barcha yo'llar `/api/` ostida, oxirida "/" yo'q, JSON maydonlari camelCase. Xato formati: `{"detail", "code", "errors"?}`.
Kirilmagan → `401 not_authenticated`; rol tanlanmagan → `403 role_required`; rol to'g'ri kelmasa → `403 permission_denied`.

| Usul va yo'l | Kimga | Natija |
|---|---|---|
| `GET /api/templates` | barcha rollar | `200 {"results": [...]}` |
| `POST /api/templates` | boshqaruvchi | `201` shakl |
| `GET /api/templates/<id>` | barcha rollar | `200` shakl |
| `PATCH /api/templates/<id>` | boshqaruvchi | `200 {"template": shakl, "precheck": {...}}` |
| `DELETE /api/templates/<id>` | boshqaruvchi | `204` |
| `POST /api/templates/<id>/publish` | boshqaruvchi | `200` shakl |
| `POST /api/templates/<id>/new-version` | boshqaruvchi | `201` yangi qoralama yoki `200` mavjud qoralama |
| `POST /api/templates/<id>/duplicate` | boshqaruvchi | `201` shakl |
| `POST /api/templates/<id>/archive` | boshqaruvchi | `200` shakl |
| `GET /api/templates/<id>/precheck` | boshqaruvchi | `200 {"issues", "errors", "warnings", "ok"}` |

**Ko'rinish:** boshqaruvchi hamma versiyalarni ko'radi. AKM va rahbar **qoralamalarni ko'rmaydi**: ro'yxatda yo'q,
`GET /api/templates/<id>` qoralama uchun `404`. (Qoralama — boshqaruvchining ish nusxasi; e'lon qilingan va arxiv
versiyalar hammaga ochiq — eski hisobotlar arxiv versiyaga bog'langan bo'lishi mumkin.)

Mavjud bo'lmagan id → `404 not_found` (ruxsat tekshiruvidan keyin).

### 4.1. `GET /api/templates`

So'rov parametrlari (hammasi ixtiyoriy): `status`, `code`, `familyId`, `full` (`true`/`false`, standart `false`).
Noto'g'ri qiymat (masalan `status=yoq`) → `400`.

Tartib: kod bo'yicha tabiiy tartibda (harfli qism alifbo bo'yicha, so'ng sonli qism son sifatida: `IR`, `J1`, `J2`, …,
`J10`), bir xil kod ichida — `version` kamayish tartibida.

`full=false` — qisqa element (og'ir `columns`/`rows`/`rules`/`disabledCells`/`autoRuleOverrides`/`sections`/`note` siz):
`id, familyId, code, title, description, kind, periodicity, version, status, unit, appliesTo, scoring, publishedAt,
archivedAt, createdAt, updatedAt, revision, rowCount, columnCount, ruleCount`
(`rowCount` — barcha qator tugunlari soni; `columnCount` — barg ustunlar soni; `ruleCount` — qo'lda yozilgan qoidalar soni).

`full=true` — har bir element to'liq shakl obyekti (`GET /api/templates/<id>` dagi kabi).

### 4.2. `POST /api/templates` — yangi shakl (qoralama)

Tana: `code`, `title` (majburiy) + ixtiyoriy: `description`, `kind`, `periodicity`, `unit`, `columns`, `rows`, `rules`,
`disabledCells`, `scoring`, `appliesTo`, `autoRuleOverrides`, `sections`, `note`.
Noma'lum kalit (shu jumladan `id`, `status`, `version`, `familyId`, `revision`) → `400`.

- kod formati noto'g'ri yoki band → `400` (`errors.code`; band bo'lsa xabarda «band» so'zi bor);
- tuzilma noto'g'ri (masalan ustunda `key` yo'q, qatorda `code` yo'q, qoidada `severity` noma'lum, `kind` noma'lum) → `400`.

Natija `201`: `status = "draft"`, `version = 1`, yangi `familyId`, `revision = 1`, `publishedAt = null`.
Audit: `template.create`.

### 4.3. `PATCH /api/templates/<id>` — qoralamani saqlash

Tana: `revision` (majburiy, mijoz o'qigan qiymat) + o'zgartiriladigan maydonlar (4.2 dagi ro'yxatdan istalgan qismi,
`code` va `title` ham). Noma'lum yoki faqat o'qiladigan kalit (`id`, `status`, `version`, `familyId`, `publishedAt` …) → `400`.

Tekshiruv tartibi: ruxsat → mavjudlik (`404`) → holat → tana (`400`) → `revision` (`409 conflict`).

- shakl qoralama emas → `409 invalid_state` (xabar: yangi versiya yaratish kerakligi);
- `revision` bazadagidan farq qilsa → `409 conflict`, hech narsa saqlanmaydi;
- kod o'zgarishi — 3-bo'lim;
- hech narsa o'zgarmagan bo'lsa → `200`, `revision` oshmaydi, audit yozilmaydi.

Natija `200 {"template": shakl, "precheck": {"issues": [...], "errors": n, "warnings": n, "ok": bool}}` —
`revision` 1 ga oshgan. `precheck` — saqlangan shaklning e'lon oldi tekshiruvi (4.8). **Qoralama precheck xatolari
bilan ham saqlanadi** (ish jarayonida shakl vaqtincha buzuq bo'lishi tabiiy); xatolar faqat e'lon qilishni to'xtatadi.
Audit: `template.update` (`before`/`after` — faqat o'zgargan maydonlar; katta JSON maydonlar uchun qisqa xulosa).

### 4.4. `POST /api/templates/<id>/publish`

Tana ixtiyoriy: `{"revision": n}` — berilsa va bazadagidan farq qilsa → `409 conflict`.

`409 invalid_state` holatlari:
- shakl qoralama emas («Faqat qoralamani e'lon qilish mumkin»);
- kod boshqa oilada band;
- oilada bundan **yangiroq** (`version` kattaroq) e'lon qilingan versiya bor («eski versiyani e'lon qilib bo'lmaydi»);
- precheck xatolari bor (`level = "error"`): xabar `E'lon qilib bo'lmaydi: N ta xato — <birinchi xato matni>`.
  Masalan: `appliesTo` bo'sh («Kimlar to'ldiradi»), qoida yo'q qatorga havola qiladi.

Muvaffaqiyat `200`: shakl `published`, `publishedAt` to'ldirilgan. Oiladagi avvalgi `published` versiya (eskirog'i)
shu tranzaksiyada `archived` bo'ladi (`archivedAt` to'ldiriladi). Xato bo'lsa hech narsa o'zgarmaydi (shakl `draft` qoladi).
Audit: `template.publish` (+ o'rnini bo'shatgan versiya uchun `template.archive`).

### 4.5. `POST /api/templates/<id>/new-version`

- oilada qoralama bor → yangi yozuv yaratilmaydi, o'sha qoralama qaytadi (`200`); so'ralgan shaklning o'zi qoralama
  bo'lsa ham shunday (`200`, o'zi);
- so'ralgan shakl oilaning eng so'nggi versiyasi emas → `409 invalid_state` («eng so'nggi» versiyadan yaratiladi);
- kod boshqa oilada band (oila butunlay arxivlangan va kod qayta ishlatilgan holat) → `409 invalid_state`;
- aks holda `201`: yangi qoralama — `version = oiladagi eng katta + 1`, o'sha `familyId` va `code`, mazmun manbadan
  to'liq nusxalangan, `publishedAt = null`, `revision = 1`. Manba versiya o'zgarmaydi (holati ham).

Audit: `template.new_version` (faqat yangi yozuv yaratilganda).

### 4.6. `POST /api/templates/<id>/duplicate`

Tana: `{"code": "...", "title": "..."}` (ikkalasi majburiy; noma'lum kalit → `400`). Kod formati noto'g'ri yoki band → `400`.

Natija `201`: yangi oila (`familyId` boshqa), `version = 1`, `status = "draft"`, berilgan `code` va `title`; mazmun
manbadan nusxalangan va **o'z kodiga havolalar yangi kodga ko'chirilgan** (frontend `renameTemplateCode` bilan aynan bir xil):
`ESKI-…` bilan boshlanadigan qoida `id` lari → `YANGI-…`; `cross_table` qoidalari va `cell`/`if`/`then` ichidagi `ESKI:`
havolalari → `YANGI:`; `autoRuleOverrides` kalitlari ham. Boshqa shakllarga havolalar (`J9:…`) saqlanadi.
Manba o'zgarmaydi. Audit: `template.duplicate`.

### 4.7. `POST /api/templates/<id>/archive` va `DELETE /api/templates/<id>`

Arxivlash:
- qoralama → `409 invalid_state` (qoralama arxivlanmaydi — o'chiriladi);
- `published` → `archived` (`archivedAt` to'ldiriladi), `200`. Audit: `template.archive`;
- allaqachon `archived` → `200`, o'zgarishsiz (audit yozilmaydi).

O'chirish:
- qoralama → `204`, yozuv bazadan o'chadi. Audit: `template.delete` (`before`: kod, nom, versiya);
- `published` yoki `archived` → `409 invalid_state` («Faqat qoralamani o'chirish mumkin»), yozuv joyida qoladi.

### 4.8. `GET /api/templates/<id>/precheck`

`engine.template_precheck()` natijasi: `{"issues": [{"key", "level", "message", "target", "ruleId"?}], "errors": n,
"warnings": n, "ok": errors == 0}`. Kontekst — bazadagi barcha shakllar (jadvallararo havolalarni tekshirish uchun);
ball sozlamalari — standart (seed). Qoidalar bo'sh qiymatlarda ishga tushirib ko'riladi (bajarilmagan qoida — xato).

## 5. Avtomatik qoidalar

Daraxtdan va global sozlamadan kelib chiqadigan qoidalar (`<KOD>-AUTO-…`, `<KOD>-G-…`) shaklning `rules` ro'yxatida
saqlanmaydi va o'chirib bo'lmaydi. `autoRuleOverrides` orqali faqat ularning `penalty` va `severity` si o'zgaradi
(`enabled` kaliti yuborilsa ham e'tiborga olinmaydi — dvigatel uni o'qimaydi).

## 6. Audit

Har bir o'zgartiruvchi amal `apps.core.audit.record()` orqali, amal bilan bitta tranzaksiyada:
`template.create`, `template.update`, `template.publish`, `template.archive`, `template.new_version`,
`template.duplicate`, `template.delete`, `template.seed`. `object_type = "report_templates.template"`, `object_id` — shakl id.
Rad etilgan amal (4xx) audit yozuvini qoldirmaydi.

## 7. Seed

`python manage.py seed_templates` — `engine.seed.seed_templates()` dagi shakllarni bazaga yozadi:
9 ta `published` (J1, J2, J3, J4, J5, J6, J9, J10, IR; `version = 1`) va 2 ta bo'sh `draft` (J7, J8).

- idempotent: shu kodli shakl (istalgan holatda) bazada bo'lsa — o'tkazib yuboriladi; ikkinchi marta ishga tushirilsa
  hech narsa yaratilmaydi va mavjud yozuvlar o'zgarmaydi;
- har bir yaratilgan shakl uchun audit: `template.seed` (`actor` bo'sh);
- bazadan o'qilgan shakl (`to_engine_dict()`) bilan `engine.validate()` natijasi seed'dan to'g'ridan-to'g'ri olingan
  shakl natijasi bilan aynan bir xil. Nodirabegim AKM 2026-H1 namunasida (`engine.seed.seed_samples()`, to'liq kontekstda:
  qolgan 8 shakl `related`, J3 uchun `sub_periods = [2026-Q2]`) shakl ballari: J1 100, J2 97, J3 95, J4 100, J5 96,
  J6 40, J9 100, J10 100, IR 84.

### 7.1. Yillik formalarga qator qo'shish (`upgrade_forms`)

`seed_forms` bazada bor formaga tegmaydi. Loyiha egasi e'lon qilingan yillik formaga yangi qator so'rasa (masalan
2026-12-09: FOND «2.3 Majburiy nusxa»), qator avval `scripts/build_forms.py` ga yoziladi (yangi bazalar uni `seed_forms`
orqali darhol oladi), so'ng `upgrade_forms.PATCHES` ga `(kod, qator kodi)` qo'shiladi. `python manage.py upgrade_forms`
(deploy'da `seed_forms` dan keyin):

- qator va uning yopiq kataklari (`disabledCells`) `fixtures/forms.json` dan olinadi;
- amaldagi (`published`) versiyada shu kodli qator bo'lsa — hech narsa qilinmaydi (idempotent);
- bo'lmasa — `transitions.new_version` → qator ota-qatoriga, fixture'dagi oldingi qatordan keyin qo'yiladi (qolgan
  qatorlar, jumladan konstruktorda qilingan o'zgarishlar, saqlanadi) → `transitions.publish` (eski versiya arxivga;
  e'lon qilingan e'lonlar o'z versiyasida qoladi — mazmuni o'zgarmaydi). Audit: `template.new_version`,
  `template.upgrade` (`addedRows`), `template.archive`, `template.publish`;
- oilada qoralama bo'lsa (boshqaruvchi konstruktorda ishlayapti) yoki ota-qator topilmasa — tegilmaydi, ogohlantiriladi;
- e'lon oldi tekshiruvidan o'tmasa — hech narsa saqlanmaydi (buyruq xato bilan tugaydi).

## 8. Aniqlashtirishlar

Testlar yozilayotganda topilgan noaniq joylar bo'yicha qarorlar.

**Standart qiymatlar va javob shakli (2, 4.2).** So'rovda berilmagan `unit` → `null`, `sections` → `null`, `description`
va `note` → `""`. Shakl obyektida barcha kalitlar har doim bor (bo'sh bo'lsa ham); vaqtlar — ISO satr yoki `null`.
`columns`/`rows`/`rules` yuborilgandek saqlanadi va qaytadi (server kalit qo'shmaydi, olib tashlamaydi).

**Model darajasidagi himoya (2).**
- `published_at` ham mazmun maydoni: e'lon qilingan/arxiv yozuvda o'zgartirilmaydi.
- `QuerySet.update(status=…)`: tanlovdagi `draft` bo'lmagan yozuvning holati o'zgarsa, faqat `published → archived`
  mumkin; boshqa har qanday o'tish (`published → draft`, `archived → published`, `archived → draft`) →
  `PublishedTemplateImmutable`. `save()` uchun ham xuddi shunday.
- `bulk_update` — ro'yxatda `draft` bo'lmagan yozuv bo'lsa, qaysi maydon bo'lishidan qat'i nazar → `PublishedTemplateImmutable`.
- Qoralama yozuv model darajasida cheklanmaydi (biznes qoidalari — `transitions.py` da).

**Ro'yxat (4.1).** Yaroqsiz `familyId` (UUID emas) → `400`. `code` filtri — aniq moslik (12 belgidan uzun qiymat → `400`).
Noma'lum so'rov parametrlari e'tiborga olinmaydi. Tabiiy tartib kaliti: (harfli boshlanish, sonli qism — yo'q bo'lsa
har qanday sondan oldin, qolgan qism alifbo bo'yicha): `J`, `J1`, `J1X`, `J2`, `J10`.

**Yaratish (4.2).** `appliesTo: []` qabul qilinadi (`201`) — bu precheck xatosi, faqat e'lon qilishni to'xtatadi.
Har bir qoidada `id` va `type` (bo'sh bo'lmagan matn) hamda ma'lum `severity` bo'lishi shart; ustunda bo'sh `key`,
qatorda bo'sh `code` → `400`.

**Saqlash (4.3).** `revision` yuborilmasa → `400`, `errors.revision`. Eskirgan `revision` → `409 conflict`, hatto tanadagi
qiymatlar bazadagi bilan bir xil bo'lsa ham (versiya tekshiruvi o'zgarishni aniqlashdan oldin).

**E'lon qilish (4.4).** Tanada noma'lum kalit → `400`. `409` tekshiruvlari tartibi: qoralamami → `revision` →
kod bandligi → oilada yangiroq e'lon qilingan versiya → precheck. E'lon qilingach `revision` aynan 1 ga oshadi
(arxivlashda ham).

**Nusxa (4.6).** Mavjud bo'lmagan id → `404` (tana tekshiruvidan oldin). Nusxada `revision = 1`, `publishedAt = null`,
`archivedAt = null`. Faqat frontend qayta yozadigan joylar o'zgaradi: `cell`/`if`/`then` siz, `cross_table` bo'lmagan
qoidaning `left`/`right` i va barcha `message` matnlari o'zgarmaydi.

**Audit (6).** `object_id` — amal natijasidagi yozuv: `template.create`, `template.new_version`, `template.duplicate`
uchun YANGI shakl id'si (manba — `before.sourceId`). `template.delete` → `before = {code, title, version, status,
familyId}`. `template.seed` yozuvlarida `actor` ham, `role` ham bo'sh.

**Seed (7).** E'lon qilingan shakllarda `publishedAt` — seed bajarilgan vaqt; J7/J8 qoralamalarida `null`.

## 9. Qolganlar (bu bosqichga kirmaydi)

- Global ball sozlamalari (`ScoringSettings`) API'si — 5-bosqich (e'lonning `scoring_snapshot` i bilan birga).
- Faol e'londa ishlatilayotgan shaklni arxivlashni cheklash — 5-bosqich (`campaigns` paydo bo'lganda).
- Frontend konstruktorini ulash — 11-bosqich.

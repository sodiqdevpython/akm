# 5-bosqich: `campaigns` (hisobot e'lonlari) va global ball sozlamalari — spetsifikatsiya

Manba: [DRF-BACKEND-REJA.md](../../frontend/docs/DRF-BACKEND-REJA.md) 4.4-bo'lim, 5-bo'lim («E'lon» holatlar mashinasi),
6-bo'lim (16–20-invariantlar); prototip: `frontend/services/api.ts` (`campaignsCore`, `settingsApi`, `audienceOrgs`,
`publishPlan`, `closePreview`), `frontend/services/scoringConfig.ts` (`settingsProblems`), `frontend/services/evaluation.ts`
(`effectiveDeadline`), `frontend/services/visibility.ts` (`redactCampaign`), `frontend/services/api.test.ts`
(«e'lonlar holat mashinasi»), `frontend/types/domain.ts` (`Campaign`, `LatePolicy`, `ScoringSettings`, `PeriodKey`).

Testlar shu hujjatdan yoziladi (koddan emas). Kod shu hujjatga moslanadi.

## 0. Bu bosqichda nima BOR va nima YO'Q

**Bor:** e'lon (`Campaign`) va uning shakllari, qamrovi, muddat uzaytirishlari; holat o'tishlari
(`draft → published → closed`); global ball sozlamalari (`ScoringSettings`) va ularni e'lon paytida qotirish; qamrovni
hisoblash (qaysi faol tashkilot × qaysi shakl) va e'lon paytida qotirish; monitoring va yopish-preview (qamrov va hisobot
holatlari soni); faol e'londa ishlatilayotgan shaklni arxivlash cheklovi.

**6-bosqichda (`submissions`) ulandi** — tafsilot [submissions-spec.md](submissions-spec.md) 8–9-bo'limlarda: e'lon
qilinganda har bir tashkilot × shakl uchun hisobot (`not_started`); yopishda `not_started` / `draft` / `returned` →
`missed`; uzaytirishda `missed` → `not_started`; «ishi qolgan» tashkilotlar; hisobot holatlari soni; qamrovni qotirish.

**Yo'q (keyingi bosqichlar):**

| Nima | Qaysi bosqich | Hozir o'rnida nima bor |
|---|---|---|
| Bildirishnomalar: `campaign_published`, «Muddat uzaytirildi», `deadline_missed`, `reminder` | 8 (`notifications`) | ilgaklarning bildirishnoma qismi bo'sh; eslatma javobida `delivered: false` |
| Avtomatik muddat eslatmalari (`reminders` kunlari bo'yicha) | 8 (`jobs`) | `Campaign.reminders` faqat saqlanadi |

Bajarilmagan narsa javobda `null` / `false` bilan aniq ko'rsatiladi — «0 ta» yoki «yuborildi» deb ko'rsatilmaydi.

## 1. Tushunchalar

- **E'lon (campaign)** — ma'lum davr uchun hisobot topshirish chaqiruvi: davr, shakllar (aniq versiya), qamrov, ochilish
  vaqti, muddat, eslatma kunlari, kechikish siyosati.
- **Holat:** `draft` (qoralama) → `published` (e'lon qilingan, «faol») → `closed` (yopilgan).

```
draft ──(e'lon qilish)──► published ──(yopish)──► closed
  │
  └─(o'chirish) — faqat qoralama
```

- **Davr (period)** — `2026-Q3` (chorak), `2026-H1` (yarim yil), `2026-Y` (yil). Yil 2000–2100. Kalit matn sifatida
  saqlanadi; qaysi kalitlar yaroqli ekani **bitta joyda** — `apps/engine_api/validators.py::check_period`
  (`engine/periods.py` bilan birga) aniqlanadi. «9-oylik» kabi yangi yig'ma davr qo'shilganda shu ikki joy (va frontend
  `lib/periods.ts`) kengaytiriladi — **baza migratsiyasi kerak emas** (ustunda faqat umumiy format cheklovi bor:
  `^[0-9]{4}-[A-Z0-9]{1,8}$`).
- **Amaldagi muddat** (tashkilot uchun) — umumiy `deadline` va shu tashkilotga berilgan alohida uzaytirishlarning eng
  kechkisi. Umumiy uzaytirish `deadline` ning o'zini o'zgartiradi.
- **Qamrov** — e'lon bo'yicha hisobot topshirishi kerak bo'lgan (tashkilot, shakl) juftliklari (3-bo'lim).

## 2. Modellar

Ilova: `apps/campaigns/` (Django `label = "campaigns"`). Barcha modellar `apps.core.models.BaseModel` dan
(`created_at`, `updated_at`, `version` — optimistik qulf; JSON'da `version`).

### 2.1. `Campaign`

| Model maydoni | JSON | Izoh |
|---|---|---|
| `id` | `id` (son) | |
| `title` | `title` | bo'sh emas (chetidagi bo'shliqlar olib tashlanadi), ≤ 300 |
| `period` | `period` | `2026-Q3` / `2026-H1` / `2026-Y` |
| `status` | `status` | `draft` \| `published` \| `closed` |
| `opens_at` | `opensAt` | ISO vaqt; shu paytgacha e'lon «rejalashtirilgan» (AKM yubora olmaydi — 6-bosqich) |
| `deadline` | `deadline` | ISO vaqt; **umumiy** muddat (umumiy uzaytirishda yangilanadi) |
| `reminders` | `reminders` | butun sonlar ro'yxati — muddatdan necha kun oldin (1…60), takrorsiz, **kamayish tartibida** (`[3, 1]`) |
| `late_policy` | `latePolicy` | `{"perDay", "cap", "graceDays"}` — sonlar, ≥ 0 |
| `scoring_snapshot` | `scoringSnapshot` | qoralamada `null`; e'lon qilinganda global sozlamalar nusxasi (4-bo'lim) |
| `created_by` (FK `core.User`, null) | `createdBy` | `{"id", "fullName"}` yoki `null` |
| `published_at`, `published_by` | `publishedAt`, `publishedBy` | ISO vaqt / `{"id", "fullName"}`; qoralamada `null` |
| `closed_at`, `closed_by` | `closedAt`, `closedBy` | xuddi shunday; yopilmaguncha `null` |
| `created_at`, `updated_at` | `createdAt`, `updatedAt` | ISO vaqt (Toshkent, `+05:00`) |
| `version` (BaseModel) | `version` | optimistik qulf: e'lonning o'zi, shakllari, qamrovi yoki uzaytirishlari o'zgarganda +1 |

Baza cheklovlari:
- `status` ma'lum qiymatlardan; `period` umumiy formatda; `deadline > opens_at`;
- **bitta davrga bitta e'lon qilingan/yopilgan e'lon:** `period` — `status != 'draft'` bo'lgan yozuvlar orasida yagona
  (qisman unikal indeks);
- `status != 'draft'` bo'lsa `scoring_snapshot` va `published_at` bo'sh emas; `status = 'closed'` bo'lsa `closed_at` bo'sh emas.

### 2.2. `CampaignTemplate` — e'londagi shakl (aniq versiya)

`campaign` (FK, `related_name="template_links"`), `template` (FK → `report_templates.Template`, `PROTECT`,
`related_name="campaign_links"`), `code` (shakl kodi nusxasi — baza cheklovi uchun).

- `Template` ning har bir yozuvi — shaklning bitta versiyasi, shuning uchun FK aniq versiyani bildiradi. E'lon qilingan
  versiya mazmuni o'zgarmaydi (19-invariant), demak e'londagi shakl ham o'zgarmaydi.
- Baza cheklovlari: `(campaign, template)` yagona; **`(campaign, code)` yagona** — e'londa shakl kodlari takrorlanmaydi
  (16-invariant, baza darajasida ham).

JSON (`Campaign.templateIds`, frontend turi bilan bir xil nom): 
`[{"templateId": 12, "version": 1, "code": "J1", "title": "…", "status": "published"}]` — `version` shakl versiyasi
(`Template.number`), `status` shakl versiyasining joriy holati (`published` yoki keyinroq `archived`). Tartib: kod bo'yicha
tabiiy tartibda (`IR`, `J1`, `J2`, …, `J10` — `apps.templates.payloads.sort_key`).

### 2.3. `CampaignAudience` — qamrov ta'rifi

Har e'longa bitta yozuv: `campaign` (OneToOne, `related_name="audience"`), `levels` (matnlar massivi),
`regions` (M2M → `organizations.Region`), `organizations` (M2M → `organizations.Organization`).

JSON (`Campaign.audience`): `{"levels": ["region", "district"], "regionIds": [2, 5], "orgIds": []}` — uchala kalit har doim
bor; `levels` doimiy tartibda (`region`, `district`), id'lar o'sish tartibida.

### 2.4. `DeadlineExtension` — muddat uzaytirish yozuvi (faqat qo'shiladi)

`campaign` (FK, `PROTECT`, `related_name="extensions"`), `organization` (FK, null — **null = barcha tashkilotlar**),
`deadline` (yangi muddat), `previous_deadline` (uzaytirishdan oldingi amaldagi muddat), `reason`, `created_by` (FK),
`created_at`.

JSON (`Campaign.extensions`, yaratilish tartibida):
`[{"id", "orgId": 11 | null, "deadline", "previousDeadline", "reason", "at", "by": {"id", "fullName"}}]`.

### 2.5. Model darajasidagi himoya (17–18-invariantlar — view'ni chetlab o'tganda ham)

Istisnolar `apps.campaigns.models` da, hammasi `RuntimeError` vorisi.

- **`PublishedCampaignImmutable`** — `status != draft` bo'lgan e'lonning qotgan maydonini o'zgartirishga urinish:
  - qotgan maydonlar: `title`, `period`, `opens_at`, `reminders`, `late_policy`, `scoring_snapshot`, `published_at`,
    `published_by`, `created_by`;
  - holat faqat oldinga: `published → closed`. `published → draft`, `closed → published`, `closed → draft` — taqiqlangan;
  - `deadline`: e'lon qilingan e'londa faqat **kechroqqa** suriladi (umumiy uzaytirish); yopilgan e'londa o'zgarmaydi;
  - yopilgan e'londa `closed_at`, `closed_by` ham o'zgarmaydi;
  - `Campaign.save()`, `Campaign.objects.filter(…).update(…)` va `bulk_update` uchun bir xil qoida (`bulk_update` —
    ro'yxatda qoralama bo'lmagan e'lon bo'lsa, maydondan qat'i nazar xato);
  - e'lon qoralama bo'lmasa, uning `CampaignTemplate` va `CampaignAudience` yozuvlarini yaratish, o'zgartirish, o'chirish
    (`save()`, `delete()`, queryset `update()` / `delete()`), shuningdek qamrovning `regions` / `organizations`
    ro'yxatlarini o'zgartirish (`add`, `remove`, `set`, `clear`) ham shu xatoni beradi.
- **`CampaignNotDeletable`** — qoralama bo'lmagan e'lonni o'chirish (`delete()` — obyekt yoki queryset). Qoralama jismonan
  o'chiriladi (shakl bog'lanishlari va qamrovi bilan birga).
- **`ExtensionImmutable`** — `DeadlineExtension` yozuvini o'zgartirish yoki o'chirish (obyekt yoki queryset); shuningdek
  e'lon `published` bo'lmagan holda uzaytirish yozuvini yaratish.
- Qoralama e'lon model darajasida cheklanmaydi (biznes qoidalari — `services.py` / `transitions.py` da).

## 3. Qamrov: qaysi tashkilot × qaysi shakl

Yagona joy: `apps/campaigns/coverage.py`.

**Qamrovdagi tashkilotlar** (prototip `audienceOrgs`):
1. faqat **faol** (`status = "active"`) va `level != "national"` tashkilotlar (Milliy kutubxona hisobot topshirmaydi;
   arxivlangan tashkilot hech qachon qamrovga kirmaydi);
2. qamrovda `organizations` (JSON `orgIds`) bo'sh bo'lmasa — **faqat shu tashkilotlar** (`levels` va `regions` hisobga
   olinmaydi);
3. aks holda — `level ∈ levels` va (`regions` bo'sh **yoki** tashkilot hududi `regions` ichida).

**Juftliklar** (prototip `publishPlan`): qamrovdagi har bir tashkilot × e'londagi har bir shakl, agar tashkilot darajasi
shaklning `appliesTo` ro'yxatida bo'lsa. Hech bir shakl mos kelmagan tashkilot rejaga kirmaydi.

Python shartnomasi:

```python
from apps.campaigns import coverage

plan = coverage.plan(campaign)  # campaign — Campaign obyekti
plan.pairs  # list[tuple[int, int]] — (tashkilot id, shakl id); tartib: tashkilotlar tartibi × shakllar tartibi
plan.org_ids  # list[int] — kamida bitta juftligi bor tashkilotlar, takrorsiz
plan.reports  # int == len(plan.pairs)

coverage.effective_deadline(campaign, org_id)  # datetime — tashkilot uchun amaldagi muddat
```

Tashkilotlar tartibi: hudud tartibi (`Region.position`, `id`), hudud ichida avval viloyat AKM, keyin tumanlar nomi bo'yicha
(`apps.organizations.payloads.ordered`). Shakllar tartibi — kod bo'yicha tabiiy tartib.

`effective_deadline` = `max(campaign.deadline, shu tashkilotga berilgan alohida uzaytirishlar muddatlari)`
(prototip `effectiveDeadline`). Alohida uzaytirishi yo'q tashkilot uchun (qamrovda bo'lmasa ham) — `campaign.deadline`.
Funksiya faqat uzaytirish yozuvlariga qaraydi, qamrovni tekshirmaydi: uzaytirish olgan tashkilot keyin arxivlansa ham
uning yozuvi hisobga olinadi (u joriy reestr rejasidan — `plan()` dan — chiqadi, lekin e'lonning qotgan qamrovida —
`current()` da — hisobotlari bilan qoladi: monitoring va yopish-preview'da ko'rinadi).

**Qotgan qamrov (6-bosqichdan).** `coverage.plan(campaign)` har doim **joriy reestrdan** hisoblanadi — bu «hozir e'lon
qilinsa nima bo'ladi» rejasi (qoralama monitoringi va e'lon qilishning o'zi shundan foydalanadi; e'lon qilingan e'lon
uchun chaqirilsa ham joriy reestrni ko'rsatadi). E'lon qilingan paytda shu reja bo'yicha hisobotlar yaratiladi va qamrov
**qotadi**:

```python
current = coverage.current(campaign)  # Plan — e'lonning AMALDAGI qamrovi
current.statuses  # {(tashkilot id, shakl id): hisobot holati} yoki None (hisobotlar yo'q)
```

- qoralama uchun `current(campaign)` = `plan(campaign)` (`statuses` — `None`);
- e'lon qilingan / yopilgan e'lon uchun — **hisobotlardan** (`hooks.report_rows`): tashkilotlar va juftliklar e'lon
  paytida yaratilgan hisobotlar bilan aynan mos. E'lon qilingandan keyin **arxivlangan tashkilot qamrovda qoladi**
  (hisobotlari bor), **keyin yaratilgan tashkilot kirmaydi** (hisoboti yo'q); tartib — o'sha (hudud tartibi, viloyat AKM,
  tumanlar nomi bo'yicha) × shakllar tartibi;
- hisoboti umuman bo'lmagan e'lon qilingan e'lon (6-bosqichdan oldin e'lon qilingan yoki `on_published` ilgagi
  almashtirilgan) uchun — `plan(campaign)` (`statuses` — `None`).

Monitoring (5.10), yopish-preview (5.7), uzaytirishdagi «tashkilot qamrovdami» tekshiruvi (5.6) va eslatma (5.9)
`coverage.current()` dan foydalanadi.

## 4. Global ball sozlamalari (`ScoringSettings`)

Model: `apps.templates.models.ScoringSettings` (jadval `scoring_settings`), servis: `apps/templates/scoring_settings.py`.

> **Qaror (joylashuv):** sozlamalar `apps/templates` da turadi, `campaigns` da emas. Sabab: ularni `templates` ham
> ishlatadi (e'lon oldi tekshiruvi — `services.default_settings()`), saqlash qoidasi esa e'lon qilingan shakllar kodlariga
> tayanadi. `campaigns` → `templates` bog'liqligi bir tomonlama qoladi (`campaigns` faqat o'qiydi va nusxalaydi).

- Bazada **bitta yozuv** (`pk = 1`, baza cheklovi bilan). Yozuv yo'q bo'lsa birinchi murojaatda
  `engine.seed.seed_scoring_settings()` qiymatlari bilan yaratiladi (`version = 1`). Yozuv o'chirilmaydi.
- `apps.templates.scoring_settings.current()` → dict: quyidagi to'qqiz kalit + `updatedAt` (yozuvning `updated_at` i).
- `apps.templates.services.default_settings()` endi shu yozuvdan o'qiydi (e'lon oldi tekshiruvi joriy sozlamalar bilan).
- `apps/engine_api` (holatsiz dvigatel API'si) o'zgarmaydi: so'rovda `settings` berilmasa, avvalgidek seed standartidan
  foydalanadi.

Obyekt (frontend `ScoringSettings`):

| Kalit | Tuzilma | Qoidalar |
|---|---|---|
| `base` | son | > 0 |
| `severity` | `{block, error, warning, info}` — har biri `{penalty, label?, blocksSubmit?, justifiable?}` | aynan shu to'rt kalit; `penalty` son ≥ 0; `label` matn (≤ 100); qolgan ikkitasi mantiqiy |
| `perRuleCap` | son | ≥ 0 |
| `emptyRequiredCell` | `{penalty, cap}` | sonlar ≥ 0 |
| `late` | `{perDay, cap, graceDays}` | sonlar ≥ 0 |
| `returnedForRevision` | `{penalty}` | son ≥ 0 |
| `justification` | `{restoresPenaltyWhenAccepted, acceptedBy?}` | mantiqiy; matn (≤ 100) |
| `templateWeights` | `{shakl kodi: vazn}` | kalit — shakl kodi formati (`^[A-Z][A-Z0-9]{0,11}$`); vazn son ≥ 0; ≤ 200 ta |
| `qualityIndex` | `{completeness, consistency, timeliness}` | sonlar ≥ 0; **yig'indisi 1** (±0.001) |

«Son» — JSON soni (matn yoki `true`/`false` emas), chekli. Butun son butunligicha saqlanadi va qaytadi.
Jadvalda ko'rsatilmagan kalit (har qanday darajada) → `400`.

**Prototipdagi `settingsProblems` qoidalari** (hammasi `400 validation_error`; `errors` kaliti — yuqori darajadagi maydon nomi):

| Buzilish | `errors` kaliti | Xabar |
|---|---|---|
| jiddiylik ayirmasi manfiy | `severity` | «Jiddiylik ayirmalari manfiy bo'lishi mumkin emas» |
| `perRuleCap`, `emptyRequiredCell.*`, `late.*`, `returnedForRevision.penalty` manfiy | o'sha maydon (`perRuleCap`, `emptyRequiredCell`, `late`, `returnedForRevision`) | «Cheklov va jarimalar manfiy bo'lishi mumkin emas» |
| shakl vazni manfiy | `templateWeights` | «Shakl vazni manfiy bo'lishi mumkin emas» |
| **e'lon qilingan** shakllar vaznlari yig'indisi ≤ 0 | `templateWeights` | «Shakllar vaznlari yig'indisi 0 dan katta bo'lishi kerak» |
| sifat indeksi ulushi manfiy | `qualityIndex` | «Sifat indeksi ulushlari manfiy bo'lishi mumkin emas» |
| sifat indeksi ulushlari yig'indisi 1 emas | `qualityIndex` | «Sifat indeksi ulushlari yig'indisi 1 bo'lishi kerak (hozir 0.95)» |

Vaznlar yig'indisi: bazadagi `published` holatidagi shakllarning (takrorsiz) kodlari bo'yicha `templateWeights[kod]`
yig'iladi; kod `templateWeights` da bo'lmasa — standart vazn **10**. E'lon qilingan shakl bo'lmasa bu qoida tekshirilmaydi.

### 4.1. `GET /api/settings/scoring` — barcha rollar

`200`: to'qqiz kalit + `updatedAt` (ISO) + `version` (optimistik qulf). Yozuv bo'lmasa — seed qiymatlari bilan yaratiladi.

### 4.2. `PUT /api/settings/scoring` — faqat boshqaruvchi

Tana: to'qqiz kalitning **hammasi** (to'liq almashtirish) + `version` (majburiy, mijoz o'qigan qiymat).
`updatedAt` yoki boshqa noma'lum kalit → `400`.

Tekshiruv tartibi: ruxsat → tana (`400`) → `version` (`409 conflict`).

- `version` bazadagidan farq qilsa → `409 conflict`, hech narsa saqlanmaydi (qiymatlar bir xil bo'lsa ham);
- qiymatlar o'zgarmagan bo'lsa → `200`, `version` oshmaydi, audit yozilmaydi;
- aks holda `200`: yangi obyekt, `version` 1 ga oshgan, `updatedAt` yangilangan.

Audit: `settings.scoring_update` (`object_type = "report_templates.scoringsettings"`, `object_id = "1"`; `before` / `after` —
faqat o'zgargan yuqori darajadagi kalitlar).

**Ta'siri:** o'zgarish faqat **keyingi** e'lon qilishlarga ta'sir qiladi. Allaqachon e'lon qilingan (yoki yopilgan)
e'lonning `scoringSnapshot` i o'zgarmaydi (18-invariant).

## 5. Endpointlar

Barcha yo'llar `/api/` ostida, oxirida "/" yo'q, JSON maydonlari camelCase. Xato formati: `{"detail", "code", "errors"?}`.
Kirilmagan → `401 not_authenticated`; rol tanlanmagan → `403 role_required`; rol to'g'ri kelmasa → `403 permission_denied`.
Mavjud bo'lmagan id → `404 not_found` (ruxsat tekshiruvidan keyin).

| Usul va yo'l | Kimga | Natija |
|---|---|---|
| `GET /api/campaigns` | barcha rollar | `200 {"results": [e'lon, …]}` |
| `POST /api/campaigns` | boshqaruvchi | `201` e'lon (qoralama) |
| `GET /api/campaigns/<id>` | barcha rollar | `200` e'lon |
| `PATCH /api/campaigns/<id>` | boshqaruvchi | `200` e'lon |
| `DELETE /api/campaigns/<id>` | boshqaruvchi | `204` |
| `POST /api/campaigns/<id>/publish` | boshqaruvchi | `200` e'lon |
| `POST /api/campaigns/<id>/extend` | boshqaruvchi | `200` e'lon |
| `GET /api/campaigns/<id>/close-preview` | boshqaruvchi | `200` yopish oldi xulosasi |
| `POST /api/campaigns/<id>/close` | boshqaruvchi | `200` e'lon |
| `POST /api/campaigns/<id>/remind` | boshqaruvchi | `200 {"count", "orgIds", "delivered"}` |
| `GET /api/campaigns/<id>/monitoring` | barcha rollar (qamrov bo'yicha) | `200` monitoring |
| `GET /api/settings/scoring` | barcha rollar | `200` sozlamalar (4.1) |
| `PUT /api/settings/scoring` | boshqaruvchi | `200` sozlamalar (4.2) |

**E'lon obyekti** (ro'yxatda ham, bitta e'londa ham bir xil): 2.1-jadvaldagi JSON kalitlar + `templateIds` (2.2) +
`audience` (2.3) + `extensions` (2.4). Barcha kalitlar har doim bor (bo'sh bo'lsa `null` yoki `[]`).

**Ko'rinish:**
- **Qoralama faqat boshqaruvchiga ko'rinadi.** AKM va rahbar uchun ro'yxatda yo'q, `GET /api/campaigns/<id>` va
  `…/monitoring` — `404`. E'lon qilingan va yopilgan e'lonlar hammaga ko'rinadi (o'z tashkiloti qamrovda bo'lmagan AKMga ham).
- **Uzaytirishlar (`extensions`):** boshqaruvchi va rahbar — hammasini ko'radi. AKM — faqat umumiy (`orgId = null`) va
  o'z qamrovidagi tashkilotlarga berilganlarini: tuman AKM — o'ziniki; viloyat AKM — o'ziniki va tumanlariniki. Boshqa
  tashkilotlarga berilgan alohida uzaytirishlar (sababi bilan) javobdan olib tashlanadi (prototip `redactCampaign`).
  Qamrov faqat `scope_for()` orqali aniqlanadi.

### 5.1. `GET /api/campaigns`

So'rov parametrlari (ixtiyoriy): `status` (`draft` / `published` / `closed`), `period` (davr kaliti), `year` (2000–2100).
Noto'g'ri qiymat → `400`. Noma'lum parametrlar e'tiborga olinmaydi. Boshqaruvchi bo'lmagan rol `status=draft` so'rasa —
bo'sh ro'yxat.

Tartib: davr bo'yicha **yangisi birinchi** (`engine.periods.compare_periods` bo'yicha kamayish: `2026-H1` → `2026-Q2` →
`2026-Q1`), bir xil davrda — `id` kamayish tartibida.

### 5.2. `POST /api/campaigns` — yangi e'lon (qoralama)

Tana:

| Kalit | Majburiy | Qoidalar |
|---|---|---|
| `title` | ha | bo'sh emas, ≤ 300 |
| `period` | ha | davr kaliti; **band bo'lmasligi kerak** (6-bo'lim) |
| `templateIds` | ha | `[{"templateId": son, "version"?: son}]`, 1…50 ta |
| `audience` | ha | `{"levels": […], "regionIds"?: […], "orgIds"?: […]}` |
| `opensAt`, `deadline` | ha | ISO vaqt; `deadline > opensAt` |
| `reminders` | yo'q | standart `[3, 1]`; butun sonlar 1…60, ≤ 10 ta; takrorlar olib tashlanadi, kamayish tartibida saqlanadi; `[]` mumkin |
| `latePolicy` | yo'q | `{"perDay", "cap", "graceDays"}` — uchalasi majburiy, sonlar ≥ 0; berilmasa — yaratish paytidagi global sozlamalarning `late` qiymati |

Noma'lum kalit (shu jumladan `id`, `status`, `version`, `scoringSnapshot`, `extensions`, `createdAt` …) → `400`.

`templateIds` (xato — `errors.templateIds`):
- har bir `templateId` mavjud va **`published`** holatidagi shakl versiyasi bo'lishi shart (qoralama yoki arxiv → `400`:
  «faqat e'lon qilingan shakl versiyasi tanlanadi»);
- `version` berilsa, shakl versiyasiga (`Template.number`) teng bo'lishi shart (aks holda `400`);
- bir shakl ikki marta yoki bir xil **kodli** ikki shakl → `400` («shaklining bir nechta versiyasi tanlangan»).

`audience` (xato — `errors.audience`):
- `levels` — `region` / `district` dan iborat ro'yxat (`national` → `400`); takrorlar olib tashlanadi;
- `regionIds` — mavjud hududlar; `orgIds` — mavjud, **faol**, `national` bo'lmagan tashkilotlar (aks holda `400`);
- `orgIds` bo'sh bo'lsa `levels` bo'sh bo'lmasligi shart (`400`);
- noma'lum kalit → `400`.

Qamrovda hozir tashkilot bor-yo'qligi saqlashda tekshirilmaydi — bu e'lon qilishda tekshiriladi (5.5).
Shaklning davriyligi (`periodicity`) e'lon davriga mosligi tekshirilmaydi (prototipda ham faqat standart tanlov).

Natija `201`: `status = "draft"`, `version = 1`, `scoringSnapshot = null`, `extensions = []`, `publishedAt = null`,
`createdBy` — so'rov egasi. Audit: `campaign.create`.

### 5.3. `PATCH /api/campaigns/<id>` — qoralamani tahrirlash

Tana: `version` (majburiy) + 5.2 dagi kalitlardan istalgan qismi. Faqat yuborilgan maydonlar o'zgaradi; `templateIds` va
`audience` yuborilsa — **to'liq almashtiriladi** (`audience` da `levels` majburiy; `regionIds` / `orgIds` berilmasa — bo'sh).
Noma'lum yoki faqat o'qiladigan kalit → `400`.

Tekshiruv tartibi: ruxsat → mavjudlik (`404`) → holat (`409 invalid_state`) → tana (`400`) → `version` (`409 conflict`).

- e'lon qoralama emas → `409 invalid_state` («Faqat qoralama e'lonni tahrirlash mumkin») — 17-invariant;
- `version` yuborilmasa → `400` (`errors.version`); bazadagidan farq qilsa → `409 conflict` (qiymatlar bir xil bo'lsa ham);
- natijaviy holat tekshiriladi: `deadline > opensAt` (`400`, `errors.deadline`); natijaviy davr band bo'lmasligi kerak
  (`400`, `errors.period` — tanada `period` bo'lmasa ham);
- hech narsa o'zgarmagan bo'lsa → `200`, `version` oshmaydi, audit yozilmaydi.

Natija `200`: e'lon, `version` aynan 1 ga oshgan (faqat shakllar yoki qamrov o'zgargan bo'lsa ham).
Audit: `campaign.update` (`before` / `after` — faqat o'zgargan kalitlar, JSON nomlarida).

### 5.4. `DELETE /api/campaigns/<id>`

- qoralama → `204`, yozuv (shakl bog'lanishlari va qamrovi bilan) bazadan o'chadi. Audit: `campaign.delete`
  (`before = {title, period, status}`);
- `published` yoki `closed` → `409 invalid_state` («Faqat qoralama e'lonni o'chirish mumkin»), yozuv joyida qoladi.

### 5.5. `POST /api/campaigns/<id>/publish` — e'lon qilish

Tana ixtiyoriy: `{"version": n}` — berilsa va bazadagidan farq qilsa → `409 conflict`. Noma'lum kalit → `400`.

`409 invalid_state` holatlari (tartibi bilan; `version` tekshiruvi 1-banddan keyin):
1. e'lon qoralama emas («E'lon allaqachon e'lon qilingan») — **e'lon qilish bir marta bo'ladi** (17-invariant);
2. shu davr uchun boshqa e'lon qilingan yoki yopilgan e'lon bor («… uchun e'lon allaqachon mavjud: «…»»);
3. e'londagi shakl versiyalaridan biri endi `published` emas (e'lon saqlangandan keyin arxivlangan) — e'lonni tahrirlab,
   amaldagi versiyani tanlash kerak;
4. qamrovda hisobot yaratiladigan tashkilot yo'q (`plan.reports == 0`) — «Qamrovda hisobot yaratiladigan tashkilot yo'q».

Muvaffaqiyat `200`, **bitta tranzaksiyada**:
- `status = "published"`, `publishedAt`, `publishedBy` to'ldiriladi, `version` aynan 1 ga oshadi;
- **`scoringSnapshot` = shu paytdagi global sozlamalar** (4-bo'lim, `current()` natijasi: to'qqiz kalit + `updatedAt`) —
  18-invariant. Shakl versiyalari allaqachon aniq yozuvlarga bog'langan va shu paytdan o'zgarmaydi;
- `hooks.on_published(campaign, plan)` chaqiriladi: `plan.pairs` dagi har bir (tashkilot, shakl) uchun hisobot
  (`not_started`) yaratiladi (8-bosqich: bildirishnoma). Ilgak xato bersa — butun amal bekor bo'ladi (e'lon
  qoralamaligicha qoladi, hisobotlar yaratilmaydi, audit yozilmaydi).

Xato bo'lsa hech narsa o'zgarmaydi. Audit: `campaign.publish` (`after`: `period`, `title`, `organizations` — `len(plan.org_ids)`,
`reports` — `plan.reports`).

Prototipdan farqi: u yerda qoralama yaratilgandayoq `scoringSnapshot` yozilardi va `create(d, publish=true)` bitta chaqiruvda
e'lon qilardi — bu yerda qoralamada `null`, e'lon qilish alohida so'rov.

### 5.6. `POST /api/campaigns/<id>/extend` — muddatni uzaytirish

Tana: `{"orgId": son | null, "deadline": ISO vaqt, "reason": matn}` — uchalasi majburiy (`orgId: null` — hamma uchun).
`reason` — chetidagi bo'shliqlarsiz 3…500 belgi. Noma'lum kalit → `400`.

Tekshiruv tartibi: ruxsat → mavjudlik (`404`) → holat (`409`) → tana (`400`).

- e'lon `published` emas (qoralama yoki **yopilgan**) → `409 invalid_state` («Faqat faol e'lon muddatini uzaytirish mumkin»);
- `orgId` berilgan: tashkilot mavjud bo'lmasa yoki e'lonning qotgan qamrovida (`coverage.current`) bo'lmasa → `400`
  (`errors.orgId`);
- **yangi muddat amaldagidan keyin bo'lishi shart** (20-invariant): `orgId = null` uchun — `deadline` dan, tashkilot uchun —
  uning amaldagi muddatidan (`coverage.effective_deadline`) qat'iy keyin; aks holda `400` (`errors.deadline`:
  «Yangi muddat amaldagi muddatdan keyin bo'lishi kerak»).

Muvaffaqiyat `200` (e'lon), bitta tranzaksiyada:
- `DeadlineExtension` yozuvi qo'shiladi (`previousDeadline` — uzaytirishdan oldingi amaldagi muddat);
- `orgId = null` bo'lsa e'lonning `deadline` i yangilanadi; alohida uzaytirishda `deadline` o'zgarmaydi;
- e'lon `version` i aynan 1 ga oshadi (ikkala holatda);
- `hooks.on_extended(campaign, extension)` chaqiriladi: shu e'londagi `missed` hisobotlar (`orgId` berilgan bo'lsa — faqat
  shu tashkilotniki) `not_started` ga qaytadi (8-bosqich: bildirishnoma).

Audit: `campaign.extend` (`before = {deadline: oldingi amaldagi muddat}`, `after = {orgId, deadline, reason}`).

### 5.7. `GET /api/campaigns/<id>/close-preview` — yopishdan oldin ko'rish

`200`:

```json
{
  "organizations": 6,
  "expectedReports": 10,
  "deadlinePending": true,
  "extendedOrgs": [{"orgId": 11, "shortName": "Kosonsoy TAKM", "deadline": "2026-11-01T18:00:00+05:00"}],
  "unsent": 10,
  "returned": 0,
  "awaitingReview": 0
}
```

- `organizations`, `expectedReports` — amaldagi qamrov (3-bo'lim, `coverage.current`): tashkilotlar va juftliklar soni;
- `deadlinePending` — umumiy muddat hali tugamagan (`deadline > hozir`);
- `extendedOrgs` — **alohida** uzaytirilgan muddati hali tugamagan (`> hozir`), qamrovdagi va ishi qolgan tashkilotlar
  (`deadline` — tashkilotning amaldagi muddati; tartib — qamrov tartibida). «Ishi qolgan» — kamida bitta `not_started` /
  `draft` / `returned` hisoboti bor (`hooks.remaining_org_ids`);
- `unsent` — `not_started` va `draft` hisobotlar soni, `returned` — `returned` hisobotlar soni, `awaitingReview` —
  `submitted` va `in_review` hisobotlar soni (butun e'lon bo'yicha). Hisobotlari yo'q e'londa (qoralama) — `null`.

Istalgan holatdagi e'lon uchun ishlaydi (qoralama va yopilgan uchun ham — o'sha tuzilma).

### 5.8. `POST /api/campaigns/<id>/close` — yopish

Tana ixtiyoriy: `{"includeExtended": bool, "version": n}`. Noma'lum kalit → `400`.

- e'lon `published` emas → `409 invalid_state` («Faqat faol e'lonni yopish mumkin»);
- `version` berilgan va farq qiladi → `409 conflict`;
- `extendedOrgs` (5.7) bo'sh emas va `includeExtended` `true` emas → **`409 confirmation_required`**
  («N ta tashkilotning uzaytirilgan muddati hali tugamagan — yopishni alohida tasdiqlang»); e'lon `published` qoladi.

Umumiy muddat hali tugamagan bo'lsa ham yopish mumkin (prototipdagi kabi — faqat preview'da `deadlinePending` ogohlantiradi).

Muvaffaqiyat `200`: `status = "closed"`, `closedAt`, `closedBy`, `version` +1; shu tranzaksiyada `hooks.on_closed(campaign)`:
`not_started` / `draft` / `returned` hisobotlar → `missed` (8-bosqich: `deadline_missed`). Audit: `campaign.close`
(`after`: `includeExtended`, `extendedOrgIds`).

Yopilgan e'lon — yakuniy holat: tahrirlash, o'chirish, e'lon qilish, uzaytirish, yopish, eslatma — hammasi `409 invalid_state`.

### 5.9. `POST /api/campaigns/<id>/remind` — eslatma yuborish

Tana: `{"orgIds": [son, …]}` — majburiy, 1…1000 ta. Noma'lum kalit → `400`.

- e'lon `published` emas → `409 invalid_state` («Eslatma faqat faol e'lon bo'yicha yuboriladi»);
- nishonlar = so'ralgan tashkilotlar (takrorsiz) ∩ e'lonning qotgan qamrovi (`coverage.current`) ∩ ishi qolganlar
  (`hooks.remaining_org_ids`: kamida bitta `not_started` / `draft` / `returned` hisoboti bor). Qamrovda bo'lmagan,
  mavjud bo'lmagan yoki barcha shakllarini yuborib bo'lgan tashkilotlar jim o'tkazib yuboriladi.

`200 {"count": n, "orgIds": [nishonlar, o'sish tartibida], "delivered": false}`:
- `delivered` — `hooks.on_reminded(campaign, org_ids)` natijasi: bildirishnomalar haqiqatan yozildimi. **8-bosqichgacha
  har doim `false`** (bildirishnomalar moduli yo'q — eslatma faqat audit jurnalida qayd etiladi);
- `count = 0` bo'lsa ilgak chaqirilmaydi va audit yozilmaydi.

E'lon o'zgarmaydi (`version` oshmaydi). Audit: `campaign.remind` (`after = {orgIds, delivered}`).

### 5.10. `GET /api/campaigns/<id>/monitoring`

`200`:

```json
{
  "campaignId": 7,
  "status": "published",
  "summary": {"organizations": 6, "expectedReports": 10,
              "statusCounts": {"not_started": 8, "draft": 1, "submitted": 1, "in_review": 0, "returned": 0, "accepted": 0, "missed": 0}},
  "templates": [{"templateId": 3, "code": "J1", "title": "…", "version": 1, "expectedReports": 6}],
  "regions": [{"regionId": 2, "organizations": 3, "expectedReports": 5}],
  "organizations": [
    {"orgId": 11, "name": "…", "shortName": "…", "level": "region", "regionId": 2, "parentId": 1,
     "deadline": "2026-10-18T18:00:00+05:00", "extended": false,
     "templateCodes": ["J1", "J2"], "expectedReports": 2,
     "statusCounts": {"not_started": 1, "draft": 1, "submitted": 0, "in_review": 0, "returned": 0, "accepted": 0, "missed": 0}}
  ]
}
```

- hammasi amaldagi qamrovdan (3-bo'lim, `coverage.current`) hisoblanadi; `organizations` — qamrov tartibida; `templates` — e'londagi barcha shakllar
  (kod tartibida; mos tashkilot bo'lmasa `expectedReports: 0`); `regions` — kamida bitta tashkiloti bor hududlar;
- tashkilotning `deadline` i — amaldagi muddat; `extended` — u umumiy `deadline` dan kech (alohida uzaytirilgan);
- `statusCounts` — hisobot holatlari soni: yetti holatning hammasi kalit sifatida bor (`not_started`, `draft`,
  `submitted`, `in_review`, `returned`, `accepted`, `missed` — 0 bo'lsa ham); tashkilotda — uning hisobotlari,
  `summary` da — ko'rinadigan tashkilotlarning hisobotlari bo'yicha. Hisobotlari yo'q e'londa (qoralama) — `null`;
- **qamrov bo'yicha filtr:** boshqaruvchi va rahbar — barcha tashkilotlar; viloyat AKM — o'zi va tumanlari; tuman AKM —
  faqat o'zi (`scope.can_read_org`). `summary`, `templates`, `regions` sonlari ham faqat ko'rinadigan tashkilotlar bo'yicha;
- qoralama e'lon uchun (faqat boshqaruvchi) — «e'lon qilinsa nima bo'ladi» rejasi (e'lon qilish tasdig'i oynasi uchun).

## 6. Qoidalar (invariantlar)

**16. Bitta davrga bitta e'lon; e'londa shakl kodlari unikal.**
- Davr **band** — agar shu davr uchun `published` yoki `closed` e'lon bo'lsa (o'zi bundan mustasno).
- Band davr uchun qoralama yaratib (`POST`) yoki saqlab (`PATCH`) bo'lmaydi → `400` (`errors.period`, xabarda
  «allaqachon mavjud»); band davrdagi qoralamani e'lon qilib bo'lmaydi → `409 invalid_state`.
- Bir davr uchun bir nechta **qoralama** bo'lishi mumkin (prototipdagi kabi); ulardan faqat bittasi e'lon qilinadi,
  qolganlari davri o'zgartirilmaguncha saqlanmaydi va e'lon qilinmaydi (o'chirish mumkin).
- Baza darajasida: qisman unikal indeks (`period`, `status != draft`) va `(campaign, code)` unikal cheklovi.

> **Qaror (reja ↔ prototip):** reja «bitta davr uchun bitta e'lon» deydi, prototip qoralamalarni hisobga olmaydi.
> Prototipdagi qoida olindi: cheklov hisobotlari bor (e'lon qilingan / yopilgan) e'lonlarga tegishli.

**17. E'lon faqat qoralama holatida tahrirlanadi va o'chiriladi; e'lon qilish bir marta.** `PATCH` / `DELETE` /
ikkinchi `publish` → `409 invalid_state`; model ham himoyalaydi (2.5).

**18. Ball sozlamalari va shakl versiyalari e'lon paytida qotiriladi.** `scoringSnapshot` e'lon qilingan paytdagi
sozlamalarga teng va keyin o'zgarmaydi (sozlamalar o'zgarsa ham); e'londagi shakllar ro'yxati va versiyalari o'zgarmaydi.

**19 (shakllar bilan bog'liq cheklov).** `published` (yopilmagan) e'londa ishlatilayotgan shakl versiyasini
**arxivlab bo'lmaydi**: `POST /api/templates/<id>/archive` → `409 invalid_state` (xabarda e'lon nomi), shakl `published`
qoladi. Qoralama yoki yopilgan e'londa ishlatilayotgan shaklni arxivlash mumkin (qoralama e'lon keyin 5.5-3 bo'yicha
e'lon qilinmaydi).

> **Qaror:** shaklning **yangi versiyasini e'lon qilish** cheklanmaydi — u avvalgi versiyani avtomatik arxivga o'tkazadi
> (`templates-spec.md` 4.4), faol e'lon esa o'zi bog'langan (endi arxiv) versiya bilan davom etadi: mazmuni o'zgarmaydi,
> hisobotlar buzilmaydi. Cheklov faqat qo'lda arxivlashga («shakl endi ishlatilmaydi») tegishli.

**20. Uzaytirilgan muddat amaldagidan keyin bo'ladi; yopilgan e'londa uzaytirish yo'q.** (5.6.) «Uzaytirish `missed` ni
qayta ochadi» qismi — `hooks.on_extended` (submissions-spec.md 8-bo'lim).

**Eslatma faqat faol e'londa** (5.9). **Holat faqat `apps/campaigns/transitions.py` orqali o'zgaradi** (`publish`,
`extend`, `close`, `remove`) — har biri bitta tranzaksiyada, e'lon yozuvi qulflangan holda (`select_for_update`), audit bilan.
Bir vaqtda kelgan ikkita `publish` so'rovidan aynan bittasi `200` oladi, ikkinchisi `409`.

## 7. Ilgaklar (6- va 8-bosqich ulanadigan joy)

`apps/campaigns/hooks.py` — hisobotlar (6-bosqich) va bildirishnomalar (8-bosqich) ulanadigan YAGONA joy. `transitions.py` /
`services.py` / `coverage.py` ularni modul orqali chaqiradi (`hooks.on_published(…)`); amal ilgaklari amal tranzaksiyasi
**ichida**, holat o'zgarganidan keyin, har amalda bir marta chaqiriladi. Hisobotlar moduli faqat funksiya ichidagi import
bilan ishlatiladi (bog'liqlik bir tomonlama: `submissions` → `campaigns`).

| Ilgak | Qachon | Hozir (6-bosqich) | 8-bosqichda qo'shiladi |
|---|---|---|---|
| `on_published(campaign, plan)` | e'lon qilinganda | `plan.pairs` bo'yicha hisobotlar (`not_started`); bor juftlik qayta yaratilmaydi | `campaign_published` |
| `on_extended(campaign, extension)` | uzaytirilganda | `missed` → `not_started` (tashkilot yoki hammasi) | «Muddat uzaytirildi» |
| `on_closed(campaign)` | yopilganda | `not_started` / `draft` / `returned` → `missed` | `deadline_missed` |
| `on_reminded(campaign, org_ids) -> bool` | eslatmada (`count > 0`) | hech narsa; qaytaradi `False` | `reminder` bildirishnomalari; qaytaradi — yozildimi |
| `remaining_org_ids(campaign, org_ids) -> list[int]` | eslatma, yopish-preview | berilganlardan kamida bitta `not_started` / `draft` / `returned` hisoboti borlari, berilgan tartibda | — |
| `report_rows(campaign) -> list[tuple[int, int, str]]` | `coverage.current` | e'londagi barcha hisobotlar: (tashkilot id, shakl id, holat) | — |

Hisobotlar qismining aniq qoidalari — [submissions-spec.md](submissions-spec.md) 8-bo'lim.

## 8. Audit

Har bir o'zgartiruvchi amal `apps.core.audit.record()` orqali, amal bilan bitta tranzaksiyada: `campaign.create`,
`campaign.update`, `campaign.delete`, `campaign.publish`, `campaign.extend`, `campaign.close`, `campaign.remind`,
`settings.scoring_update`. E'lon amallarida `object_type = "campaigns.campaign"`, `object_id` — e'lon id'si.
Rad etilgan amal (4xx) audit yozuvini qoldirmaydi.

## 9. Xato kodlari (yangi)

`confirmation_required` — `409`: amal qo'shimcha tasdiq talab qiladi (5.8: `includeExtended`). Qolganlari avvalgidek:
`validation_error` 400, `not_found` 404, `conflict` 409 (eskirgan `version`), `invalid_state` 409.

## 10. Aniqlashtirishlar

Kod va testlar yozilayotganda topilgan noaniq joylar bo'yicha qarorlar.

**Tekshiruv tartibi (barcha o'zgartiruvchi e'lon amallari).** `PATCH`, `publish`, `extend`, `close`, `remind` uchun bir xil:
mavjudlik (`404`) → holat (`409 invalid_state`) → tana tuzilmasi (`400`) → `version` (`409 conflict`) → amalning o'z
qoidalari. Masalan, yopilgan e'longa noto'g'ri tanali `extend` / `close` / `remind` → `409` (`400` emas).

**`PATCH` (5.3).** Natijaviy holat tekshiruvlari (`deadline > opensAt`, davr bandligi) bazadagi qiymatlarga tayanadi,
shuning uchun `version` tekshiruvidan **keyin** bajariladi. Tanada `opensAt` va `deadline` ikkalasi bo'lsa, ularning
o'zaro tartibi tana tekshiruvida (`version` dan oldin) ushlanadi.

**Yopish-preview (5.7).** `extendedOrgs` ga tashkilot alohida uzaytirish muddati `> hozir` bo'lsa kiradi — umumiy muddat
undan kech bo'lsa ham (prototipdagi kabi); ko'rsatiladigan `deadline` — amaldagi (ikkalasidan kechkisi).

**Ball sozlamalari (4).** `label`, `blocksSubmit`, `justifiable`, `acceptedBy` — ixtiyoriy kalitlar: `PUT` da yuborilmasa
saqlanmaydi va javobda ham bo'lmaydi (to'liq almashtirish). Javob sxemasida ular «majburiy emas» deb ko'rsatilgan.
`base` noto'g'ri bo'lsa — `errors.base`, `version` yuborilmasa — `errors.version`. Matn maydoniga (`label`, `acceptedBy`) son
yuborilsa matnga aylantiriladi (boshqa modullardagi kabi), mantiqiy qiymat — `400`. O'zgarishsiz saqlashda `updatedAt` ham
o'zgarmaydi. «Yozuv o'chirilmaydi»: API'da `DELETE` yo'q (`405`); model darajasida ham — `ScoringSettings.delete()` va
queryset `delete()` `apps.templates.models.ScoringSettingsNotDeletable` (`RuntimeError`) beradi. E'lon oldi tekshiruvi
(`GET /api/templates/<id>/precheck`, shaklni e'lon qilish) joriy sozlamalar bilan o'tadi; `/api/engine/meta` dagi
`defaultSettings` esa seed qiymatlari bo'lib qoladi (global sozlama o'zgarsa ham).

**Sanalar (5.2, 5.5, 5.6).** O'tmishdagi `opensAt` / `deadline` bilan e'lon yaratish va e'lon qilish, shuningdek o'tmishdagi
muddatga uzaytirish mumkin — faqat nisbiy qoidalar tekshiriladi (`deadline > opensAt`; yangi muddat amaldagidan keyin).
Barcha vaqtlar (`opensAt`, `deadline`, `publishedAt` …) javobda Toshkent vaqti bilan (`+05:00`) chiqadi. `POST` da
`deadline <= opensAt` → `400`, `errors.deadline`.

**«E'lon qamrovida» (5.6, 5.9, 5.10).** Tashkilot amaldagi qamrovda (`coverage.current`) kamida bitta juftlikka ega bo'lsa. Qamrov
ta'rifiga tushgan, lekin hech bir shakl darajasiga mos kelmagan tashkilot qamrovda emas: unga uzaytirib bo'lmaydi (`400`),
eslatma yo'llanmaydi, monitoringda ko'rinmaydi.

**Davr (1).** `2026-Q5`, `2026-H3`, `2026-Q`, `2026-M9`, `26-Q1` — yaroqsiz (`400`). `year` filtri davr kalitidagi yilni solishtiradi.

**Yaratish va tahrirlash (5.2, 5.3).**
- `reminders`: «≤ 10 ta» chegarasi takrorlar olib tashlanishidan **oldin** (yuborilgan ro'yxat uzunligi bo'yicha).
- `latePolicy: null` → `400` (kalit yuborilmasa — standart qiymat); ichida noma'lum kalit → `400`.
- Bir shakl ikki marta tanlansa ham xabar bir xil: «shaklining bir nechta versiyasi tanlangan».
- `PATCH`: eskirgan `version` + band davr → `409 conflict` (avval `version`); o'zgarishsiz tana + band davr → `400`
  (`errors.period` — davr bandligi o'zgarishni aniqlashdan oldin tekshiriladi). O'zgarishsiz saqlashda `updatedAt` o'zgarmaydi.

**Uzaytirish va eslatma (5.6, 5.9).** Tanada `version` yo'q (yuborilsa — noma'lum kalit, `400`). `reason` chetidagi
bo'shliqlarsiz saqlanadi. Mavjud bo'lmagan e'lon + noto'g'ri tana → `404`.

**Yopish (5.8).** Tartib: holat → tana → `version` → `confirmation_required`. `includeExtended` yuborilmasa auditda `false`.

**Monitoring (5.10).** `regions` — qamrov tartibida (tashkilotlar tartibidagi birinchi uchrashi bo'yicha, ya'ni hudud
tartibida). Alohida uzaytirish keyingi umumiy uzaytirishdan ortda qolgan bo'lsa — `extended: false` (yopish-preview'da esa,
muddati hali tugamagan bo'lsa, u `extendedOrgs` da ko'rinadi — yuqoriga qarang).

**Ilgaklar (7).** Har qanday ilgak (`on_published`, `on_extended`, `on_closed`, `on_reminded`) xato bersa, amal to'liq bekor
bo'ladi: e'lon, uzaytirish yozuvi va audit saqlanmaydi. Ilgakka berilgan obyektlarda yangi holat bor (`status`, `deadline`,
`closed_at`, `extension.pk`).

**Model himoyasi (2.5).** Maydon ustun nomi bilan berilsa ham ushlanadi: `update(published_by_id=…)`. Qoralama bo'lmagan
e'longa ikkinchi `CampaignAudience` yaratish — `PublishedCampaignImmutable` (baza xatosidan oldin).

**Arxivlash cheklovi (6, «19»).** Yangi versiya chiqqani uchun avtomatik arxivlangan (lekin faol e'londa ishlatilayotgan)
versiyaga `archive` → `200`, o'zgarishsiz (allaqachon arxivda). Xabarda faol e'lonning nomi ko'rsatiladi (shakl yopilgan
e'londa ham ishlatilgan bo'lsa — faqat faoli).

**OpenAPI.** `status` maydonlari sxemada `enum` sifatida (`CampaignStatusEnum`: `draft`, `published`, `closed`).

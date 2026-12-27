# 6-bosqich: `submissions` (hisobotlar) — spetsifikatsiya

Manba: [DRF-BACKEND-REJA.md](../../frontend/docs/DRF-BACKEND-REJA.md) 4.5-bo'lim, 2-bo'lim (rollar va qamrov), 5-bo'lim
(«Hisobot» holatlar mashinasi), 6-bo'lim (1–10, 21–26-invariantlar), 9, 10.5, 13-bo'limlar; prototip:
`frontend/services/api.ts` (`reportsCore`: `saveValues`, `addComment`, `resolveComment`, `addAttachment`,
`removeAttachment`, `justify`, `submit`; `campaignsCore.publish / extend / close`, `closePreview`, `hasRemainingWork`),
`frontend/services/evaluation.ts` (`buildValidateInput`, `effectiveDeadline`, `orgCampaignResult`, `fillRatio`),
`frontend/types/domain.ts` (`Submission`, `CellComment`, `Attachment`, `Justification`, `StatusEvent`,
`SubmissionVersion`), `frontend/docs/backend.md` («O'qish qamrovi», «Ruxsatlar jadvali»).

Testlar shu hujjatdan yoziladi (koddan emas). Kod shu hujjatga moslanadi. Shu bosqichda `docs/campaigns-spec.md` ham
yangilandi (0, 3, 5.5–5.10, 7, 10-bo'limlar) — e'lon amallari endi haqiqiy hisobotlar bilan ishlaydi (9-bo'lim).

## 0. Bu bosqichda nima BOR va nima YO'Q

**Bor:** hisobot (`Submission`) va unga bog'langan yozuvlar (yuborish nusxalari, holat tarixi, katak izohlari, fayllar,
asoslashlar); e'lon qilinganda hisobotlarni yaratish, yopishda `missed`, uzaytirishda qayta ochish; AKM tomoni: avtosaqlash,
izoh, fayl, asoslash, saqlamasdan tekshirish, yuborish (ball va topilmalar serverda qotiriladi); o'qish (qamrov bo'yicha);
tashkilotning e'lon bo'yicha bali; e'lon monitoringi va yopish-preview'da haqiqiy hisobot holatlari.

**Yo'q (keyingi bosqichlar):**

| Nima | Qaysi bosqich | Hozir o'rnida nima bor |
|---|---|---|
| Ko'rib chiqish: `submitted → in_review`, qabul, qaytarish, ommaviy qabul, asoslash qarori, boshqaruvchining katak izohi | 7 (`review`) | holatlar, maydonlar (`accepted_at`, `return_count`, `Justification.decided_*`, izoh turi `manager`) va o'tishlar jadvali (`transitions.ALLOWED`) tayyor; amallar yo'q |
| Bildirishnomalar: `report_received` (yuborilganda), `justification_received` (yuborilgan hisobotga asoslash yozilganda) | 8 (`notifications`) | `apps/submissions/hooks.py`: `on_submitted`, `on_justified` — bo'sh ilgaklar |
| Bildirishnomalar: `campaign_published`, «Muddat uzaytirildi», `deadline_missed`, `reminder` | 8 | `apps/campaigns/hooks.py` — hisobot qismi ulandi, bildirishnoma qismi hali yo'q (`delivered: false`) |
| Hududdagi o'rin, reyting, yig'indilar, eksport | 9 (`analytics`) | `Submission.region` (yaratilgan paytdagi hudud) va qotirilgan ballar saqlanadi |
| E-IMZO | keyin (reja 13) | yuborishda `confirm: true` tasdig'i; `SubmissionEvent.signature` — bo'sh maydon |
| Excel'dan import (`import` turidagi izohlar) | keyin | izoh turi `import` modelda bor, API orqali yaratib bo'lmaydi |
| Boshqaruvchining AKM qiymatlarini tahrirlashi | mijoz qarori (reja 14.2) | yo'q: boshqaruvchi qiymatlarni o'zgartirmaydi |

## 1. Tushunchalar

- **Hisobot (submission)** — bitta tashkilot × bitta e'lon × bitta shakl (aniq versiya). E'lon qilinganda yaratiladi;
  **hech qachon o'chirilmaydi** (23-invariant).
- **Holatlar:** `not_started` (boshlanmagan), `draft` (qoralama), `submitted` (yuborilgan), `in_review` (ko'rib
  chiqilmoqda), `returned` (qaytarilgan), `accepted` (qabul qilingan — yakuniy), `missed` (muddati o'tgan — 0 ball).

```
not_started ──(birinchi saqlash)──► draft ──(yuborish)──► submitted ──(7: birinchi amal)──► in_review
     │                                                        │                               │
     └──────────────(yuborish)────────────────────────────────┤                               │
                                                              └──────────┬────────────────────┘
                                                                         ├─(7: qabul)─────► accepted
                                                                         └─(7: qaytarish)─► returned
returned ──(tuzatib qayta yuborish)──► submitted

e'lon yopilganda:        not_started / draft / returned ──► missed
muddat uzaytirilganda:   missed ──► not_started   (qiymatlari saqlangan holda)
```

- **Tahrirlanadigan holatlar** (keyin matnda — «tahrir holati»): `not_started`, `draft`, `returned`.
- **Qulflangan holatlar:** `submitted`, `in_review`, `accepted`. **Yakuniy holatlar:** `accepted`, `missed`
  (`missed` faqat muddat uzaytirilganda qayta ochiladi).
- **Qiymatlar jadvali (`ValueGrid`)** — `{qator kodi: {ustun yo'li: qiymat}}`; qiymat: son, matn, juftlik `{a, b}`, `"NA"`
  yoki `null` (`apps/engine_api/validators.py::check_values`).
- **Dinamik qatorlar** — AKM qo'shgan qatorlar: `{ota qator kodi: [qator tugunlari]}`; faqat shablonda
  `allowDynamicRows: true` bo'lgan qator ostiga.
- **Topilma (finding)** — dvigatel natijasi; `key` = `ruleId@where`; `stamp` — topilma chiqqan qiymatlar muhri.
- **Amaldagi muddat** — `apps.campaigns.coverage.effective_deadline(campaign, org_id)`.
- **Ball sozlamalari** — har doim e'lonning `scoringSnapshot` i (global sozlamalar emas — 18-invariant).

## 2. Modellar

Ilova: `apps/submissions/` (Django `label = "submissions"`). Bog'liqlik bir tomonlama: `submissions` → `campaigns`,
`templates`, `organizations`, `core`, `engine`. `campaigns` hisobotlarga faqat `apps/campaigns/hooks.py` orqali (funksiya
ichidagi import bilan) murojaat qiladi.

### 2.1. `Submission` (`BaseModel`: `created_at`, `updated_at`, `version`)

| Model maydoni | JSON | Izoh |
|---|---|---|
| `id` | `id` | son |
| `campaign` (FK, `PROTECT`, `related_name="submissions"`) | `campaignId` | + `period` (e'lon davri) |
| `organization` (FK, `PROTECT`) | `orgId` | |
| `region` (FK → `organizations.Region`, `PROTECT`) | `regionId` | **yaratilgan paytdagi** hudud; tashkilot ko'chirilsa ham o'zgarmaydi |
| `template` (FK → `report_templates.Template`, `PROTECT`) | `templateId`, `templateCode`, `templateVersion` | aniq versiya (e'londagi) |
| `status` | `status` | 1-bo'limdagi yetti qiymatdan biri; standart `not_started` |
| `values` (JSONB) | `values` | `ValueGrid`; standart `{}` |
| `dynamic_rows` (JSONB) | `dynamicRows` | standart `{}` (kalit har doim bor) |
| `fill` (JSONB) | `fill` | `{"rows", "filledRows", "cells", "filledCells"}` — joriy qiymatlar bo'yicha (`engine.fill_stats`); yaratilganda va har saqlashda yangilanadi |
| `findings` (JSONB) | `findings` | **oxirgi yuborishda qotirilgan** topilmalar; yuborilmaguncha `[]` |
| `score` (JSONB, null) | `score` | oxirgi yuborishda qotirilgan `ScoreBreakdown` (`{base, deductions, emptyRequired, blockers, total}`); yuborilmaguncha `null` |
| `frozen_score` (null) | `frozenScore` | qotirilgan ball (`score.total`), qaytarilganlik jarimasiSIZ; yuborilmaguncha `null` |
| `late_days` (null) | `lateDays` | kechikish kunlari — **birinchi** yuborishda hisoblanadi; yuborilmaguncha `null`, o'z vaqtida — `0` |
| `return_count` | `returnCount` | necha marta qaytarilgan (7-bosqich oshiradi); standart 0 |
| `first_submitted_at` (null) | `firstSubmittedAt` | birinchi yuborilgan vaqt (kechikish shundan) |
| `submitted_at` (null) | `submittedAt` | oxirgi yuborilgan vaqt |
| `accepted_at` (null) | `acceptedAt` | 7-bosqich to'ldiradi |
| `created_at`, `updated_at` | `createdAt`, `updatedAt` | ISO vaqt (Toshkent, `+05:00`) |
| `version` | `version` | optimistik qulf: qiymatlar yoki holat o'zgarganda aynan 1 ga oshadi |

Hisoblanadigan JSON kalitlari: `deadline` (tashkilotning amaldagi muddati, ISO), `editable` (`true` — so'rov egasi shu
hisobotni hozir tahrirlay oladi: AKM, o'z tashkiloti, tahrir holati, e'lon `published`).

Baza cheklovlari: `(campaign, organization, template)` yagona; `status` ma'lum qiymatlardan; `return_count ≥ 0`.

Butun sonli ball JSON'da butun son bo'lib chiqadi (`95`, `95.0` emas); kasrli — bir xona aniqlikda (`84.3`).

**`version` nimani qulflaydi.** Faqat hisobot yozuvining o'zini: qiymatlar, dinamik qatorlar, holat, qotirilgan natija.
Izoh, fayl va asoslash qo'shish hisobot `version` ini **oshirmaydi** (ular alohida yozuvlar — avtosaqlash bilan
to'qnashmasin), lekin `updatedAt` ni yangilaydi (`updatedAfter` bo'yicha so'rov ularni ham ko'rsin).

### 2.2. `SubmissionVersion` — yuborish nusxasi (faqat qo'shiladi)

`submission` (FK, `related_name="versions"`), `number` (1, 2, …), `values`, `dynamic_rows`, `score` (qotirilgan ball),
`created_at`, `created_by`. `(submission, number)` yagona. **Har bir muvaffaqiyatli yuborishda** bitta yozuv (10-invariant).

JSON (hisobot ichidagi `versions`, raqam o'sish tartibida — **qiymatlarsiz**): `{"version", "at", "score", "by": {"id", "fullName"}}`.
Qiymatlari bilan — alohida endpoint (4.12).

### 2.3. `SubmissionEvent` — holat tarixi (faqat qo'shiladi)

`submission` (FK, `related_name="events"`), `from_status`, `to_status`, `actor` (FK `core.User`, null — tizim), `actor_role`,
`note` (sabab), `cells` (JSONB ro'yxat — qaytarishda izoh qoldirilgan kataklar, 7-bosqich), `score` (shu paytdagi ball, null),
`signature` (JSONB, null — **E-IMZO uchun joy, hozircha har doim bo'sh**), `created_at`.

JSON (`history`, yozilish tartibida):
`{"id", "from", "to", "at", "by": {"id", "fullName"} | null, "byRole", "note": matn | null, "cells": [], "score": son | null}`.
`signature` API'da chiqarilmaydi.

Hisobot yaratilishi hodisa emas: yangi hisobotning `history` si `[]` (prototipdagi kabi).

### 2.4. `CellComment` — katak izohi

`submission` (FK, `related_name="comments"`), `cell` (`"qatorKodi/ustun.yo'li"`), `kind` (`akm` | `manager` | `import` |
`na_reason`), `text`, `author` (FK), `author_role`, `resolved` (bool), `resolved_at`, `resolved_by`, `created_at`.

JSON (`comments`, yozilish tartibida):
`{"id", "cell", "kind", "text", "at", "author": {"id", "fullName"}, "authorRole", "resolved", "resolvedAt"}`.

Izoh o'chirilmaydi. `na_reason` («tatbiq etilmaydi» sababi): bitta katakda bitta amaldagi sabab — yangisi yozilganda shu
katakdagi avvalgi hal qilinmagan `na_reason` izohlari `resolved: true` bo'ladi (prototipda eskisi o'chirilardi).

### 2.5. `Attachment` — fayl

`submission` (FK, `related_name="attachments"`), `file` (saqlangan fayl havolasi), `name` (asl nomi), `size` (bayt), `mime`,
`row_code` (qator kodi yoki bo'sh — butun hisobotga), `uploaded_by`, `created_at`, `removed_at`, `removed_by`.

JSON (`attachments`, faqat olib tashlanmaganlari, yozilish tartibida):
`{"id", "name", "size", "mime", "rowCode": matn | null, "uploadedAt", "uploadedBy": {"id", "fullName"}, "url"}` —
`url` = `/api/submissions/<hisobot id>/attachments/<id>/download`.

Fayl «o'chirilganda» yozuv `removed_at` bilan belgilanadi (bazadan va diskdan o'chmaydi), ro'yxatdan chiqadi, yuklab
olish — `404`.

### 2.6. `Justification` — asoslash

`submission` (FK, `related_name="justifications"`), `finding_key`, `rule_id`, `text`, `author`, `status` (`pending` |
`accepted` | `rejected`), `value_stamp` (asoslash yozilgan paytdagi topilma muhri), `decided_at`, `decided_by`,
`decision_note` (7-bosqich to'ldiradi), `superseded_at` (null — amaldagi), `created_at`.

Bitta topilma kalitiga bitta **amaldagi** asoslash (baza cheklovi: `(submission, finding_key)` — `superseded_at` bo'sh
bo'lganlar orasida yagona). Shu kalitga yangi asoslash yozilsa, eskisi `superseded_at` bilan belgilanadi va javoblarda
ko'rinmaydi (prototipda eskisi almashtirilardi).

JSON (`justifications`, faqat amaldagilari, yozilish tartibida):
`{"id", "findingKey", "ruleId", "text", "author": {"id", "fullName"}, "createdAt", "status", "valueStamp",
"decidedAt": null, "decidedBy": null, "decisionNote": null}`.

**Eskirish (`stale`)** saqlanmaydi — hisoblanadi: asoslashning `valueStamp` i shu kalitli joriy topilmaning `stamp` idan
farq qilsa (va holati `rejected` bo'lmasa) asoslash eskirgan (`engine.justification_state`). Eskirgan «qabul qilingan»
asoslash ballni qaytarmaydi.

### 2.7. Model darajasidagi himoya

Istisnolar `apps.submissions.models` da, hammasi `RuntimeError` vorisi:

- **`NeverDeleted`** — `Submission`, `SubmissionVersion`, `SubmissionEvent`, `CellComment`, `Attachment`, `Justification`
  yozuvini o'chirishga urinish (`delete()` — obyekt yoki queryset).
- **`HistoryImmutable`** — mavjud `SubmissionVersion` yoki `SubmissionEvent` yozuvini o'zgartirishga urinish (`save()`
  mavjud yozuvda, queryset `update()`, `bulk_update`).

Holat maydoni model darajasida cheklanmaydi (7-bosqich amallari va testlar holatni o'rnata olishi uchun); holatni
o'zgartiradigan yagona ishlab chiqarish kodi — `apps/submissions/transitions.py`.

## 3. Qamrov va ruxsatlar

Qamrov faqat `scope_for()` orqali (`apps.core.permissions.current_scope(request)`).

**O'qish** (ro'yxat, bitta hisobot, nusxa, fayl yuklab olish, tekshirish, e'lon bali):

| Kim | Qaysi hisobotlar |
|---|---|
| Tuman (shahar) AKM | faqat o'z tashkilotiniki |
| Viloyat AKM | o'ziniki va o'z tumanlariniki (tumanlarniki — faqat o'qish) |
| Boshqaruvchi, rahbar | hammasi (qoralamalari bilan) |
| Tashkilotsiz AKM | hech narsa |

Qamrovdan tashqaridagi hisobot — **`404 not_found`** (mavjudligi ham oshkor qilinmaydi) — barcha endpointlarda, shu
jumladan fayl yuklab olishda (22-invariant). Ko'rinish joriy tashkilotlar daraxtidan aniqlanadi (tuman boshqa viloyatga
ko'chirilsa, uning eski hisobotlarini yangi viloyat AKMi ko'radi); `regionId` esa o'zgarmaydi.

**Ball va reyting** (loyiha egasi, 2026-12-27): reyting (o'rin) va boshqa tashkilotning bali faqat boshqaruvchi va rahbarga
beriladi. Viloyat AKM o'z tumanining hisobotini va statistikasini ko'radi, lekin javobda `frozenScore`, `score`,
`history[].score`, `versions[].score` — `null`; `org-result` — 404; `GET /api/analytics/campaigns/<id>/results` AKMga —
403. AKMning o'z hisobotidagi `score` API javobida qoladi (brauzerdagi tekshiruv ham shu hisobni bajaradi), lekin AKM
ekranlarida ball ko'rsatilmaydi va bildirishnomalarda yozilmaydi.

**Yozish** (qiymatlarni saqlash, izoh, fayl yuklash / o'chirish, asoslash, yuborish) — **faqat AKM va faqat o'z
tashkilotining hisoboti** (`scope.is_own_org`):

| Holat | Javob |
|---|---|
| rol `manager` yoki `leader` | `403 permission_denied` (boshqaruvchi qiymatlarni tahrirlamaydi; rahbar hech narsani o'zgartirmaydi — 3-invariant) |
| AKM, hisobot qamrovida emas | `404 not_found` |
| viloyat AKM, o'z tumanining hisoboti | `403 permission_denied` (2-invariant) |

Istisno — **izohni hal qilish** (4.5): AKM (o'z tashkiloti) va boshqaruvchi.

Tekshiruv tartibi barcha o'zgartiruvchi endpointlarda: kirish (`401`) → rol (`403`) → mavjudlik / qamrov (`404`) → egalik
(`403`) → holat (`409 invalid_state`) → tana (`400`) → `version` (`409 conflict`) → amalning o'z qoidalari.

## 4. Endpointlar

Barcha yo'llar `/api/` ostida, oxirida "/" yo'q, JSON maydonlari camelCase. Xato formati: `{"detail", "code", "errors"?}`.
Noma'lum kalitli tana — `400` (jim o'tkazilmaydi).

| Usul va yo'l | Kimga | Natija |
|---|---|---|
| `GET /api/submissions` | barcha rollar (qamrov) | `200 {"results": [qisqa hisobot, …], "nextAfter"}` |
| `GET /api/submissions/<id>` | barcha rollar (qamrov) | `200` hisobot |
| `PATCH /api/submissions/<id>/values` | AKM (o'ziniki) | `200` hisobot |
| `POST /api/submissions/<id>/validate` | barcha rollar (qamrov) | `200` tekshiruv natijasi (hech narsa saqlanmaydi) |
| `POST /api/submissions/submit` | AKM (o'ziniki) | `200 {"results": [hisobot, …]}` |
| `POST /api/submissions/<id>/comments` | AKM (o'ziniki) | `201` izoh |
| `POST /api/submissions/<id>/comments/<izoh id>/resolve` | AKM (o'ziniki), boshqaruvchi | `200` izoh |
| `POST /api/submissions/<id>/attachments` | AKM (o'ziniki) | `201` fayl |
| `GET /api/submissions/<id>/attachments/<fayl id>/download` | barcha rollar (qamrov) | `200` fayl mazmuni |
| `DELETE /api/submissions/<id>/attachments/<fayl id>` | AKM (o'ziniki) | `204` |
| `POST /api/submissions/<id>/justifications` | AKM (o'ziniki) | `201` asoslash |
| `GET /api/submissions/<id>/versions/<raqam>` | barcha rollar (qamrov) | `200` yuborish nusxasi (qiymatlari bilan) |
| `GET /api/submissions/org-result` | boshqaruvchi, rahbar; AKM — faqat o'ziniki | `200` tashkilotning e'lon bo'yicha bali |

### 4.1. `GET /api/submissions` — ro'yxat

So'rov parametrlari (hammasi ixtiyoriy; noto'g'ri qiymat → `400`; noma'lum parametr e'tiborga olinmaydi):
`campaignId`, `orgId`, `regionId`, `templateId` (sonlar), `templateCode`, `period` (davr kaliti), `status` (bitta holat yoki
vergul bilan bir nechta: `draft,returned`), `updatedAfter` (ISO vaqt — `updatedAt` shundan **keyin** bo'lganlar),
`limit` (1…2000, standart 500), `after` (id — shundan katta id'lilar).

Tartib: `id` o'sish tartibida. Natija `limit` dan ko'p bo'lsa `nextAfter` — oxirgi qaytarilgan id (keyingi sahifa:
`?after=<nextAfter>`), aks holda `null`.

Faqat qamrovdagi hisobotlar qaytadi (qamrovdan tashqaridagi `orgId` so'ralsa — bo'sh ro'yxat).

**Qisqa hisobot** (qiymatlar, topilmalar, izohlar, fayllar, tarixsiz):

```json
{
  "id": 41, "campaignId": 7, "period": "2026-Q3", "orgId": 11, "regionId": 2,
  "templateId": 3, "templateCode": "J1", "templateVersion": 1,
  "status": "draft",
  "fill": {"rows": 12, "filledRows": 5, "cells": 48, "filledCells": 17},
  "findingCounts": {"block": 0, "error": 0, "warning": 0, "info": 0},
  "frozenScore": null, "lateDays": null, "returnCount": 0,
  "firstSubmittedAt": null, "submittedAt": null, "acceptedAt": null,
  "deadline": "2026-10-18T18:00:00+05:00",
  "openComments": 0, "attachmentCount": 0,
  "createdAt": "…", "updatedAt": "…", "version": 3
}
```

- `findingCounts` — qotirilgan (`findings`) topilmalar jiddiylik bo'yicha; yuborilmagan hisobotda hammasi 0;
- `openComments` — hal qilinmagan `manager` turidagi izohlar soni; `attachmentCount` — olib tashlanmagan fayllar soni.

### 4.2. `GET /api/submissions/<id>` — bitta hisobot

`200` **hisobot**: qisqa hisobotning barcha kalitlari + `values`, `dynamicRows`, `findings`, `score`, `comments`,
`attachments`, `justifications`, `history`, `versions`, `editable`. Barcha kalitlar har doim bor.

`findings` / `score` / `frozenScore` — **oxirgi yuborishda qotirilgan natija** (qoralamada bo'sh; qaytarilgan hisobotda
— avvalgi yuborishdagisi). Joriy qiymatlar bo'yicha jonli natija — `validate` (4.4).

### 4.3. `PATCH /api/submissions/<id>/values` — avtosaqlash

Tana: `{"version": son, "values": ValueGrid, "dynamicRows"?: {…}}`. `version` va `values` majburiy. `values` — **to'liq**
jadval (almashtiriladi); `dynamicRows` yuborilmasa o'zgarmaydi, yuborilsa to'liq almashtiriladi.

`409 invalid_state`:
- hisobot tahrir holatida emas: `submitted` / `in_review` / `accepted` — «Yuborilgan hisobot qiymatlarini o'zgartirib
  bo'lmaydi»; `missed` — «Hisobot muddati o'tgan» (1-invariant);
- e'lon `published` emas — «E'lon yopilgan».

`400` (`errors.values` / `errors.dynamicRows` / `errors.version`):
- `values` tuzilmasi noto'g'ri (`check_values`: obyekt emas, katak qiymati son / matn / juftlik / `null` emas, mantiqiy
  qiymat, juda katta);
- **noma'lum qator kodi yoki ustun yo'li** — shaklda (dinamik qatorlar bilan birga) bunday qator / barg ustun yo'q;
- `dynamicRows`: ota kaliti shablonda `allowDynamicRows: true` bo'lgan qator kodi emas (`__root__` — faqat
  `dynamic_list` turidagi shaklda); qator tuguni tuzilmasi noto'g'ri (`code` yo'q …); dinamik qator kodi shablondagi yoki
  boshqa dinamik qator kodi bilan takrorlanadi; 500 tadan ko'p dinamik qator.

Katak **turi** (masalan son ustuniga matn) saqlashni to'xtatmaydi — bu dvigatel topilmasi (foydalanuvchi yozish jarayonida).
Hisoblanadigan yoki yopiq katakka yuborilgan qiymat rad etilmaydi (dvigatel e'tiborga olmaydi).

`409 conflict` — `version` bazadagidan farq qiladi (26-invariant; qiymatlar bir xil bo'lsa ham); hech narsa saqlanmaydi.

Muvaffaqiyat `200` (hisobot):
- qiymatlar (va yuborilgan bo'lsa dinamik qatorlar) saqlanadi, `fill` qayta hisoblanadi, `version` aynan 1 ga oshadi;
- holat `not_started` bo'lsa → **`draft`** (`SubmissionEvent`: `not_started → draft`); `draft` va `returned` o'zgarmaydi
  (qaytarilgan hisobot qayta yuborilguncha `returned` bo'lib qoladi);
- **hech narsa o'zgarmagan** bo'lsa (qiymatlar va dinamik qatorlar bazadagi bilan bir xil) → `200`, `version` oshmaydi,
  holat o'zgarmaydi (`not_started` ham), audit va hodisa yozilmaydi;
- saqlash dvigatelni ishga tushirmaydi: `findings` / `score` o'zgarmaydi. Har saqlash uchun nusxa (`SubmissionVersion`)
  olinmaydi — nusxa faqat yuborishda.

E'lon hali ochilmagan (`opensAt` kelajakda) bo'lsa ham saqlash mumkin — faqat yuborish to'xtatiladi.

Audit: `submission.save` — `before: {"cells": {"qator/ustun": eski qiymat}}`,
`after: {"cells": {"qator/ustun": yangi qiymat}, "changed": o'zgargan kataklar soni, "dynamicRowsChanged": bool}`
(`cells` da ko'pi bilan 100 ta katak; `changed` — jami soni); holat o'zgargan bo'lsa qo'shimcha `submission.start`
(`before: {status: "not_started"}`, `after: {status: "draft"}`).

### 4.4. `POST /api/submissions/<id>/validate` — saqlamasdan tekshirish

Tana ixtiyoriy: `{"values"?: ValueGrid, "dynamicRows"?: {…}, "include"?: ["resolved", "pyramid"]}`. `values` /
`dynamicRows` berilmasa — bazadagi saqlangan qiymatlar. Tuzilma 4.3 dagi kabi tekshiriladi (`400`). Hech narsa
saqlanmaydi, audit yozilmaydi; istalgan holatdagi hisobot uchun ishlaydi.

Dvigatel konteksti serverda yig'iladi (6-bo'lim). `200`:

```json
{
  "submissionId": 41, "status": "draft", "templateCode": "J1",
  "findings": [], "score": {"base": 100, "deductions": [], "emptyRequired": {"count": 0, "penalty": 0}, "blockers": 0, "total": 100},
  "impacts": {"byKey": {}, "bySeverity": {"block": 0, "error": 0, "warning": 0, "info": 0}},
  "counts": {"block": 0, "error": 0, "warning": 0, "info": 0},
  "ruleErrors": [],
  "fill": {"rows": 12, "filledRows": 5, "cells": 48, "filledCells": 17, "firstCell": {"row": "1", "col": "jami"}, "share": 0.4167},
  "justifications": [{"id": 5, "findingKey": "R1@2/a", "status": "pending", "state": "stale"}],
  "canSubmit": false,
  "problems": [{"code": "blockers", "message": "J1: bloklovchi xatolar tuzatilmagan (1 ta)"}],
  "engine": {"version": "1.0.0"}
}
```

- `findings`, `score`, `impacts`, `counts`, `ruleErrors`, `fill` — `/api/engine/validate` javobidagi bilan bir xil ma'noda
  (`include` bo'lsa `resolved` / `pyramid` ham);
- `justifications` — amaldagi asoslashlar holati: `state` = `stale` (qiymat o'zgargan), `orphan` (bunday kalitli topilma
  endi yo'q), aks holda `status` ning o'zi;
- `problems` — shu hisobotni **hozir** yuborishga nima to'sqinlik qiladi (5-bo'limdagi kodlar va matnlar; har bir tekshiruv
  alohida: holat, e'lon, bo'shlik, bloklovchilar); `canSubmit` = `problems` bo'sh.

### 4.5. Izohlar

**`POST /api/submissions/<id>/comments`** — tana: `{"cell": "qator/ustun", "text": matn, "kind"?: "akm" | "na_reason"}`
(`kind` standart `akm`).
- `409 invalid_state` — hisobot tahrir holatida emas («Yuborilgan hisobotga izoh qo'shib bo'lmaydi»);
- `400`: `kind` — `manager` (7-bosqich) yoki `import` (`errors.kind`); `cell` shakldagi mavjud katak emas (qator kodi va
  barg ustun yo'li — `errors.cell`); `text` — chetidagi bo'shliqlarsiz 1…2000 belgi emas (`errors.text`).

`201`: izoh (2.4), `author` — so'rov egasi, `authorRole: "akm"`, `resolved: false`. `na_reason` bo'lsa shu katakdagi avvalgi
hal qilinmagan `na_reason` izohlari `resolved: true` bo'ladi. Audit: `submission.comment`.

**`POST /api/submissions/<id>/comments/<izoh id>/resolve`** — tanasiz.
- AKM — o'z tashkilotining hisobotida va faqat tahrir holatida (aks holda `409 invalid_state`); viloyat AKM tumanniki
  uchun — `403`; rahbar — `403`;
- boshqaruvchi — yakuniy bo'lmagan istalgan holatda (`accepted` / `missed` — `409 invalid_state`);
- izoh shu hisobotga tegishli bo'lmasa — `404`.

`200`: izoh (`resolved: true`, `resolvedAt`). Allaqachon hal qilingan izoh → `200`, o'zgarishsiz (audit yozilmaydi).
Audit: `submission.comment_resolve`.

### 4.6. Fayllar

**`POST /api/submissions/<id>/attachments`** — `multipart/form-data`: `file` (majburiy), `rowCode` (ixtiyoriy).
- `409 invalid_state` — hisobot tahrir holatida emas;
- `400` (`errors.file`): fayl yo'q; bo'sh (0 bayt); **10 MB** dan katta (`AKM_ATTACHMENT_MAX_BYTES`); kengaytmasi ruxsat
  etilmagan — faqat `pdf`, `jpg`, `jpeg`, `png`, `doc`, `docx`, `xls`, `xlsx`; mazmuni kengaytmasiga mos emas (fayl boshi
  tekshiriladi: PDF `%PDF`, PNG, JPEG, `docx` / `xlsx` — ZIP, `doc` / `xls` — OLE); hisobotda allaqachon **30 ta** fayl bor;
- `400` (`errors.rowCode`): bunday qator kodi shaklda yo'q.

`201`: fayl (2.5). `name` — asl fayl nomi (yo'l qismlarisiz, ≤ 200 belgi); `mime` — **kengaytmadan** aniqlanadi (mijoz
yuborgan tur ishonchsiz); `size` — haqiqiy hajm. Audit: `submission.attachment_add`.

**`GET /api/submissions/<id>/attachments/<fayl id>/download`** — `200`, fayl mazmuni; sarlavhalar: `Content-Type` —
saqlangan `mime`, `Content-Disposition: attachment` (asl nom bilan), `X-Content-Type-Options: nosniff`. Qamrovdan tashqari,
boshqa hisobotga tegishli yoki olib tashlangan fayl — `404`. Fayllar boshqa hech qanday yo'l bilan (statik `/media/…`)
tarqatilmaydi.

**`DELETE /api/submissions/<id>/attachments/<fayl id>`** — `204`; faqat tahrir holatida (`409 invalid_state`: «Yuborilgan
hisobotdan faylni o'chirib bo'lmaydi»). Yozuv `removed_at` bilan belgilanadi. Audit: `submission.attachment_remove`.

Saqlash joyi: `MEDIA_ROOT` (`.env`: `MEDIA_ROOT`; Docker'da `/app/media` — `akm_media` volume), yo'l
`submissions/<e'lon id>/<tashkilot id>/<hisobot id>/<tasodifiy nom>.<kengaytma>`; bazada faqat havola. Dvigatel fayllardan
faqat `rowCode` ni ko'radi (dalil talab qiladigan qoidalar uchun).

### 4.7. `POST /api/submissions/<id>/justifications` — asoslash

Tana: `{"findingKey": matn, "text": matn}` — ikkalasi majburiy; `text` — chetidagi bo'shliqlarsiz 3…2000 belgi.

- `409 invalid_state` — holat `accepted` yoki `missed` («Hisobot yakunlangan — asoslash yozib bo'lmaydi»). Tahrir
  holatlarida va `submitted` / `in_review` da yozish mumkin;
- `400` (`errors.findingKey`): bunday kalitli topilma yo'q; topilma asoslanmaydigan jiddiylikda. Topilma **serverda**
  aniqlanadi: tahrir holatida — joriy saqlangan qiymatlar bo'yicha jonli tekshiruv (6-bo'lim), `submitted` / `in_review`
  da — qotirilgan `findings`. Asoslanadigan jiddiylik: sozlamalarda (`scoringSnapshot.severity[…].justifiable`) `true`
  bo'lgani; bayroq hech birida bo'lmasa — faqat `warning`.

`201`: asoslash (2.6): `status: "pending"`, `ruleId` va `valueStamp` — topilmadan (mijozdan emas). Shu kalitdagi avvalgi
amaldagi asoslash (qaror berilgan bo'lsa ham) almashtiriladi (`superseded_at`). Audit: `submission.justify`.
Holat `submitted` / `in_review` bo'lsa `hooks.on_justified(submission, justification)` chaqiriladi (8-bosqich:
boshqaruvchiga `justification_received`).

### 4.8. `POST /api/submissions/submit` — yuborish

Tana: `{"ids": [son, …], "confirm": true}`. `ids` — 1…50 ta (takrorlar bitta deb olinadi); `confirm` — «Ma'lumotlar
to'g'riligini tasdiqlayman» belgisi: `true` bo'lmasa `400` (`errors.confirm`).

Tartib: tana (`400`) → har bir id mavjud va qamrovda (`404` — bittasi topilmasa ham) → har biri o'z tashkilotiniki
(`403`) → yuborish qoidalari (5-bo'lim; buzilsa `409 invalid_state`) → yozish.

`200 {"results": [hisobot, …]}` — so'ralgan tartibda (takrorlarsiz), yangi holatda. Batafsil — 5-bo'lim.

### 4.9. `GET /api/submissions/<id>/versions/<raqam>` — yuborish nusxasi

`200 {"version", "at", "score", "by", "values", "dynamicRows"}`; bunday raqamli nusxa yo'q — `404`.

### 4.10. `GET /api/submissions/org-result` — tashkilotning e'lon bo'yicha bali

So'rov: `campaignId` (majburiy), `orgId` (AKM uchun ixtiyoriy — standart o'z tashkiloti; boshqaruvchi va rahbar uchun
majburiy, aks holda `400`). E'lon topilmasa yoki qoralama bo'lsa, tashkilot qamrovda bo'lmasa (AKM uchun — o'zidan boshqa har qanday tashkilot) yoki shu e'londa hisoboti
bo'lmasa — `404`.

```json
{
  "campaignId": 7, "orgId": 11,
  "parts": [{"code": "J1", "weight": 15, "submissionId": 41, "status": "submitted", "score": 95,
             "findings": 1, "errors": 1, "warnings": 0, "blockers": 0}],
  "score": {"weighted": 95, "latePenalty": 0, "returnPenalty": 0, "total": 95, "parts": [{"code": "J1", "score": 95, "weight": 15}]},
  "lateDays": 0, "returnCount": 0, "submitted": 1, "total": 1, "onTime": 1, "completeness": 1
}
```

Hisob (prototip `orgCampaignResult`):
- `parts` — tashkilotning shu e'londagi barcha hisobotlari, shakl kodi bo'yicha tabiiy tartibda. `weight` —
  `scoringSnapshot.templateWeights[kod]`, yo'q bo'lsa 10;
- shakl bali (`parts[].score`): `missed` → `0`; `not_started` → e'lon faol va tashkilot muddati o'tmagan bo'lsa `null`
  (hali baholanmaydi), aks holda `0`; `submitted` / `in_review` / `accepted` → `frozenScore`; `draft` / `returned` →
  joriy qiymatlar bo'yicha jonli ball;
- `findings`, `errors`, `warnings`, `blockers` — topilmalar soni: qulflangan holatda qotirilganlari, `draft` /
  `returned` da jonli, `not_started` / `missed` da 0;
- `lateDays` — hisobotlardagi eng katta kechikish; `returnCount` — hisobotlar `returnCount` lari **yig'indisi**;
- `score` — `engine.campaign_score(balli qismlar, lateDays, returnCount, scoringSnapshot, latePolicy)`:
  vaznli o'rtacha − kechikish (e'lonning `latePolicy` si) − qaytarilganlik (`returnCount × penalty`); balli (`null`
  bo'lmagan) qism yo'q bo'lsa `null`. **Qaytarilganlik jarimasi shakl baliga emas, faqat shu yerda — e'lon balida
  ayriladi (9-invariant)**: `frozenScore` va `parts[].score` jarimasiz;
- `submitted` — `submitted` / `in_review` / `accepted` holatidagilar soni; `onTime` — ulardan `lateDays` 0 bo'lganlari;
  `total` — hisobotlar soni;
- `completeness` — to'ldirilganlik o'rtachasi (0…1, 4 xonagacha yaxlitlangan): har bir hisobot uchun
  `min(1, filledRows / max(1, rows × 0.6))` (`rows = 0` → 1; `missed` → 0).

## 5. Yuborish qoidalari (1–10-invariantlar)

**«Hammasi yoki hech biri» (4-invariant).** Avval so'ralgan barcha hisobotlar qulflanadi va tekshiriladi; bittasida
muammo bo'lsa — `409 invalid_state`, **hech narsa yozilmaydi** (holat, nusxa, hodisa, audit — hech biri):

```json
{"detail": "J2: shakl bo'sh — kamida bitta ko'rsatkich kiriting", "code": "invalid_state",
 "problems": [{"id": 42, "templateCode": "J2", "code": "empty", "message": "J2: shakl bo'sh — kamida bitta ko'rsatkich kiriting"}]}
```

`problems` — muammosi bor **har bir** hisobot uchun bitta yozuv (birinchi uchragan muammosi), so'ralgan tartibda;
`detail` — birinchisining matni. Har bir hisobot uchun tekshiruv tartibi va kodlar:

| # | Shart | `code` | Xabar (`<KOD>` — shakl kodi) |
|---|---|---|---|
| 1 | holat tahrir holatida emas | `not_editable` | `<KOD>: hisobot allaqachon yuborilgan` (`missed` uchun: `<KOD>: hisobot muddati o'tgan`) |
| 2 | e'lon `published` emas (6-invariant) | `campaign_closed` | `<KOD>: e'lon yopilgan` |
| 3 | `opensAt` hali kelmagan (6-invariant) | `campaign_not_open` | `<KOD>: e'lon hali ochilmagan — 01.10.2026 09:00 dan boshlab yuborish mumkin` (Toshkent vaqti) |
| 4 | shakl butunlay bo'sh: kiritiladigan kataklari bor, lekin birortasi ham to'ldirilmagan — dvigatelning `not_empty` qoidasi sharti, qoidaning jiddiyligi o'zgartirilgan bo'lsa ham (5-invariant) | `empty` | `<KOD>: shakl bo'sh — kamida bitta ko'rsatkich kiriting` |
| 5 | yuborishni to'xtatadigan topilma bor (5-invariant) | `blockers` | `<KOD>: bloklovchi xatolar tuzatilmagan (N ta)` |

«Yuborishni to'xtatadigan» topilma: jiddiyligi sozlamalarda `blocksSubmit: true` bo'lgani; bayroq berilmagan jiddiylik
uchun — faqat `block` (`/api/engine/validate` dagi `canSubmit` bilan bir xil qoida). `error` va `warning` yuborishni
to'xtatmaydi — ball ayiradi.

Muddat o'tgan, lekin e'lon hali yopilmagan bo'lsa yuborish mumkin (kechikish jarimasi bilan).

**Serverda qotirish (7-invariant).** Har bir hisobot yuborish paytida **serverda** dvigatel bilan baholanadi: kontekst —
6-bo'lim, sozlamalar — e'lonning `scoringSnapshot` i, asoslashlar — hisobotning amaldagi asoslashlari (qabul qilingan va
eskirmagan asoslash ogohlantirish jarimasini qaytaradi). Mijoz ball yoki topilma yubora olmaydi (tanada bunday kalit —
`400`). Yoziladi: `findings`, `score`, `frozenScore = score.total`. Keyingi o'zgarishlar (global sozlamalar, shaklning
yangi versiyasi, qo'shni shakllarning tahriri) qotirilgan natijaga ta'sir qilmaydi.

**Kechikish (8-invariant).** `lateDays` faqat **birinchi** yuborishda hisoblanadi:
`engine.late_days(yuborilgan vaqt, tashkilotning amaldagi muddati)` — Toshkent kalendar kunlarida (muddatdan keyin shu
kunning o'zida yuborilsa ham 1 kun; muddatgacha — 0); muddat uzaytirishlari hisobga olinadi (umumiy va alohida). Qayta
yuborishda (`firstSubmittedAt` bor) `lateDays` **o'zgarmaydi**: qaytarilib qayta yuborish kechikish emas; birinchi
yuborishdan keyin muddat uzaytirilsa ham qayta hisoblanmaydi.

**Har bir muvaffaqiyatli yuborishda** (bitta tranzaksiyada, hisobot yozuvlari `select_for_update` bilan qulflangan):
- holat → `submitted`; `submittedAt` = hozir; `firstSubmittedAt` bo'sh bo'lsa = hozir; `version` aynan 1 ga oshadi;
- `SubmissionVersion` qo'shiladi: `number` = avvalgi nusxalar soni + 1, qiymatlar va dinamik qatorlar nusxasi, `score` =
  qotirilgan ball (10-invariant);
- `SubmissionEvent`: `from` — avvalgi holat, `to: "submitted"`, `score` — qotirilgan ball, `note` —
  `returnCount > 0` bo'lsa «Tuzatilib qayta yuborildi», aks holda `null`;
- hisobotdagi hal qilinmagan **`manager`** turidagi izohlar `resolved: true` bo'ladi (oldingi tur izohlari tuzatildi deb
  hisoblanadi); boshqa turdagi izohlar o'zgarmaydi;
- asoslashlar o'zgarmaydi (qiymat o'zgargan bo'lsa ular `valueStamp` orqali o'zi eskiradi);
- audit: har bir hisobot uchun `submission.submit` (`before: {status}`, `after: {status, score, lateDays, version:
  nusxa raqami}`);
- `hooks.on_submitted(submission, resubmitted)` chaqiriladi (8-bosqich: boshqaruvchiga `report_received`).

**Bir vaqtda ikki yuborish.** Bir hisobot uchun bir vaqtda kelgan ikki yuborishdan aynan bittasi `200` oladi, ikkinchisi
`409 invalid_state` (`not_editable`); nusxa va hodisa bittadan.

**Yopish bilan poyga.** Yuborish va e'lonni yopish bir vaqtda kelsa, natija ikkisidan biri: hisobot yuborilgan (yopilgan
e'londa `submitted` bo'lib qoladi — ko'rib chiqishni kutadi) yoki `missed` (yuborish `409`). Yarim holat bo'lmaydi.

## 6. Dvigatel konteksti (baholash)

Yagona joy: `apps/submissions/evaluation.py` (prototip `services/evaluation.ts → buildValidateInput`). Tekshirilayotgan
hisobot S (tashkilot O, e'lon C, davr P, shakl kodi K) uchun:

| Dvigatel kirishi | Nimadan olinadi |
|---|---|
| `current` | S ning shakli (`Template.to_engine_dict()`), qiymatlari, dinamik qatorlari, fayllari (`[{rowCode}]`, faqat olib tashlanmaganlari), davr P |
| `related` | O ning **shu e'londagi** boshqa hisobotlari — holati `not_started` va `missed` bo'lmaganlari (qoralamalari ham, joriy qiymatlari bilan); davr P |
| `previous` | O ning `engine.previous_stock_period(P)` davridagi e'londa K kodli shakl bo'yicha hisoboti (shaklning istalgan versiyasi), holati `missed` bo'lmasa; bo'lmasa — yo'q |
| `sub_periods` | `engine.sub_quarters(P)` dagi har bir chorak uchun O ning K kodli hisoboti, holati `missed` va `not_started` bo'lmaganlari (yig'ma davr: `2026-H1` → `2026-Q1`, `2026-Q2`; chorak uchun — bo'sh) |
| `settings` | `C.scoring_snapshot` |
| asoslashlar (ball uchun) | S ning amaldagi asoslashlari (`findingKey`, `status`, `valueStamp`) |

«Davrdagi e'lon» — shu davr uchun `published` yoki `closed` e'lon (bitta davrga bitta — 16-invariant). Kontekst faqat
shu tashkilotning o'z hisobotlaridan yig'iladi — boshqa tashkilot ma'lumoti hech qachon aralashmaydi.

Natija dvigatelniki bilan aynan bir xil: `engine.validate(current, settings, previous=…, sub_periods=…, related=…)` va
`engine.template_score(findings, settings, justifications)`.

## 7. Holat o'tishlari — `apps/submissions/transitions.py`

Holatni o'zgartiradigan yagona joy. Har bir o'tish `transaction.atomic` ichida, hisobot yozuvi `select_for_update` bilan
qulflangan holda bajariladi, `SubmissionEvent` qoldiradi va audit jurnalida iz qoldiradi.

`transitions.ALLOWED` — ruxsat etilgan o'tishlar to'plami (`(from, to)` juftliklari), 7-bosqichniki bilan birga:

| O'tish | Kim / qachon | Bosqich |
|---|---|---|
| `not_started → draft` | AKM, birinchi (o'zgarishli) saqlash | 6 |
| `not_started → submitted`, `draft → submitted`, `returned → submitted` | AKM, yuborish | 6 |
| `not_started → missed`, `draft → missed`, `returned → missed` | e'lon yopilganda | 6 |
| `missed → not_started` | muddat uzaytirilganda | 6 |
| `submitted → in_review` | boshqaruvchining birinchi amali | **7** (amal yo'q) |
| `submitted → accepted`, `in_review → accepted` | qabul | **7** |
| `submitted → returned`, `in_review → returned` | qaytarish | **7** |

Jadvalda yo'q o'tishga urinish — `apps.submissions.transitions.TransitionNotAllowed` (`RuntimeError`).

**Audit.** AKM amallari (saqlashdagi `not_started → draft`, yuborish) — har biri o'z audit yozuvi bilan
(`submission.start`, `submission.submit`). E'lon amali oqibatidagi **ommaviy** o'tishlar (yaratish, `→ missed`,
`missed → not_started`) uchun alohida audit yozuvi yozilmaydi: ularni shu tranzaksiyada yoziladigan e'lon amali yozuvi
(`campaign.publish` / `campaign.close` / `campaign.extend`) qamraydi; har bir hisobotda esa `SubmissionEvent` qoladi
(kim, qachon, sabab).

## 8. E'lon ilgaklari (`apps/campaigns/hooks.py`) — hisobotlar qismi

Ilgaklar e'lon amali tranzaksiyasi ichida chaqiriladi; xato bersa butun amal bekor bo'ladi.

**`on_published(campaign, plan)` — e'lon qilinganda.** `plan.pairs` dagi har bir (tashkilot, shakl) uchun bitta hisobot:
`status = "not_started"`, `values = {}`, `dynamicRows = {}`, `findings = []`, `score = null`, `returnCount = 0`,
`regionId` — tashkilotning **shu paytdagi** hududi, `fill` — bo'sh shakl statistikasi (`filledRows = 0`,
`filledCells = 0`), `history = []`, `version = 1`. Hammasi e'lon qilish bilan **bitta tranzaksiyada**: hisobot yaratish
xato bersa e'lon qoralamaligicha qoladi. Shu juftlik uchun hisobot allaqachon bo'lsa — qayta yaratilmaydi (idempotent).

**`on_closed(campaign)` — yopilganda.** Shu e'londagi `not_started` / `draft` / `returned` hisobotlar → **`missed`**:
`SubmissionEvent` (`from` — avvalgi holat, `to: "missed"`, `note`: «E'lon yopildi — hisobot yuborilmagan», `by` —
e'lonni yopgan foydalanuvchi, `byRole: "manager"`), `version` +1. Qiymatlar saqlanib qoladi; `frozenScore`, `score`,
`findings` o'zgarmaydi (`missed` ning bali — har doim 0, 4.10). `submitted` / `in_review` / `accepted` hisobotlarga
tegilmaydi.

**`on_extended(campaign, extension)` — uzaytirilganda.** Shu e'londagi **`missed`** hisobotlar → **`not_started`**
(`extension.organization_id` bo'lsa — faqat shu tashkilotniki): `SubmissionEvent` (`missed → not_started`, `note`:
«Muddat uzaytirildi: <sabab>»), `version` +1; qiymatlar, izohlar, fayllar joyida qoladi. (Uzaytirish faqat faol e'londa
bo'lgani uchun `missed` hisobotlar amalda uchramaydi — qoida kelajakdagi «yopilgan e'lonni qayta ochish» va holatni
to'g'ridan-to'g'ri o'rnatadigan kod uchun; 20-invariant.)

**`remaining_org_ids(campaign, org_ids)` — «ishi qolgan» tashkilotlar.** Berilganlardan shu e'londa kamida bitta tahrir
holatidagi (`not_started` / `draft` / `returned`) hisoboti borlari, berilgan tartibda.

**`report_rows(campaign)` — yangi so'rov ilgagi.** E'londagi barcha hisobotlar: `[(tashkilot id, shakl id, holat)]`.
E'lonning **qotgan qamrovi** va holat sonlari shundan olinadi (9-bo'lim).

## 9. `campaigns` dagi o'zgarishlar (5-bosqich shartnomasiga tuzatishlar)

5-bosqich spetsifikatsiyasida «6-bosqichgacha» deb belgilangan joylar endi haqiqiy hisobotlar bilan ishlaydi
(`docs/campaigns-spec.md` yangilangan):

1. **Qamrov e'lon paytida qotadi.** `coverage.plan(campaign)` o'zgarmagan (joriy reestrdan reja — qoralama va e'lon qilish
   uchun). Yangi `coverage.current(campaign)`: qoralama uchun — `plan(campaign)`; e'lon qilingan / yopilgan e'lon uchun —
   **hisobotlardan** (`hooks.report_rows`): tashkilotlar va juftliklar e'lon paytida yaratilgan hisobotlar bilan aynan mos.
   E'lon qilingandan keyin arxivlangan tashkilot qamrovda **qoladi** (hisobotlari bor), keyin yaratilgan tashkilot
   **kirmaydi** (hisoboti yo'q). Monitoring, yopish-preview, uzaytirish (`orgId` qamrovdami) va eslatma shu qotgan qamrovdan
   foydalanadi. Hisoboti umuman bo'lmagan e'lon qilingan e'lon (6-bosqichdan oldin e'lon qilingan) uchun — avvalgidek
   joriy reestrdan.
2. **Monitoring** (`GET /api/campaigns/<id>/monitoring`): `summary.statusCounts` va har bir tashkilotning `statusCounts` i
   — yetti holatning hammasi bo'yicha sonlar (`{"not_started", "draft", "submitted", "in_review", "returned", "accepted",
   "missed"}` — 0 bo'lsa ham kalit bor), so'rov egasiga ko'rinadigan tashkilotlar bo'yicha. Qoralama e'londa (hisobotlar
   hali yo'q) — `null`.
3. **Yopish-preview:** `unsent` — `not_started` + `draft` hisobotlar soni, `returned` — `returned` soni, `awaitingReview`
   — `submitted` + `in_review` soni (butun e'lon bo'yicha); qoralamada `null`. `extendedOrgs` — faqat haqiqatan ishi
   qolgan tashkilotlar.
4. **Eslatma:** nishonlar — so'ralganlar ∩ qotgan qamrov ∩ ishi qolganlar (hamma shaklini yuborgan tashkilotga eslatma
   ketmaydi).
5. **Yopish** yuborilmagan hisobotlarni `missed` qiladi; **uzaytirish** `missed` larni qayta ochadi (8-bo'lim).

## 10. Bildirishnoma ilgaklari (`apps/submissions/hooks.py`) — 8-bosqich uchun joy

Hozircha hech narsa qilmaydigan funksiyalar; amal tranzaksiyasi ichida, yozuvlar saqlangandan keyin, modul orqali
chaqiriladi (`hooks.on_submitted(…)`) — xato bersa amal bekor bo'ladi:

| Ilgak | Qachon | 8-bosqichda |
|---|---|---|
| `on_submitted(submission, resubmitted: bool)` | har bir yuborilgan hisobot uchun | boshqaruvchiga `report_received` («Yangi hisobot keldi» / «Tuzatilgan hisobot qayta yuborildi») |
| `on_justified(submission, justification)` | `submitted` / `in_review` holatidagi hisobotga asoslash yozilganda | boshqaruvchiga `justification_received` |

## 11. Audit

`apps.core.audit.record()` orqali, amal bilan bitta tranzaksiyada; `object_type = "submissions.submission"`, `object_id` —
hisobot id'si: `submission.save`, `submission.start`, `submission.submit`, `submission.comment`,
`submission.comment_resolve`, `submission.attachment_add`, `submission.attachment_remove`, `submission.justify`.
Rad etilgan amal (4xx) va o'zgarishsiz saqlash audit yozuvini qoldirmaydi. `validate` va o'qish — yozilmaydi.

## 12. Invariantlar — testlar uchun ro'yxat

| # | Qoida | Qayerda |
|---|---|---|
| 1 | Qiymatlar faqat `not_started` / `draft` / `returned` da o'zgaradi | 4.3; izoh / fayl ham — 4.5, 4.6 |
| 2 | AKM faqat o'z tashkilotining hisobotini o'zgartiradi; viloyat AKM tumanlarnikini — yo'q | 3 |
| 3 | Rahbar hech narsani o'zgartirmaydi; boshqaruvchi qiymatlarni tahrirlamaydi | 3 |
| 4 | Yuborish «hammasi yoki hech biri» | 5 |
| 5 | Bloklovchi topilma yoki butunlay bo'sh shakl yuborilmaydi | 5 |
| 6 | E'lon ochilmagan yoki yopilgan bo'lsa yuborib bo'lmaydi | 5 |
| 7 | Ball va topilmalar yuborishda serverda qotiriladi; keyingi o'zgarishlar ta'sir qilmaydi | 5 |
| 8 | Kechikish birinchi yuborishdan; qayta yuborish kechikish emas | 5 |
| 9 | Qaytarilganlik jarimasi faqat e'lon balida | 4.10 |
| 10 | Har yuborishda `SubmissionVersion` | 5, 2.2 |
| 20 | Uzaytirish `missed` ni qayta ochadi | 8 |
| 22 | AKM boshqa tashkilotning qiymatlari, izohlari, fayllarini hech qanday endpoint orqali ko'ra olmaydi | 3, 4.6 |
| 23 | Hisobotlar o'chirilmaydi | 2.7 (API'da `DELETE /api/submissions/<id>` yo'q — `405`) |
| 26 | Bir vaqtda ikki saqlash — bittasi `409`, hech kimning ma'lumoti jim yo'qolmaydi | 4.3, 13 |

## 13. Parallellik

- **Ikki saqlash bir vaqtda** (bir xil `version` bilan): aynan bittasi `200`, ikkinchisi `409 conflict`; bazada g'olibning
  qiymatlari, `version` aynan 1 ga oshgan.
- **Ikki yuborish bir vaqtda** (bitta hisobot): aynan bittasi `200`, ikkinchisi `409 invalid_state`; bitta
  `SubmissionVersion`, bitta `→ submitted` hodisasi.

## 14. Qarorlar: reja ↔ prototip farqlari

1. **Saqlashda dvigatel ishlamaydi.** Reja «server saqlashda va yuborishda qayta tekshiradi» deydi. Saqlash (har 1–2
   soniyada) faqat tuzilmani tekshiradi; to'liq tekshiruv — `validate` (so'ralganda) va yuborishda (majburiy, qotiriladi).
   Jonli tekshiruv brauzerdagi TS dvigatelda qoladi (reja 9-bo'lim).
2. **Izoh va fayl faqat tahrir holatida** (reja 5-bo'lim jadvali). Prototipda AKM istalgan holatda izoh va fayl qo'sha
   olardi (faqat faylni o'chirish cheklangan edi).
3. **Asoslash topilmasi serverda aniqlanadi** (`ruleId`, `valueStamp` mijozdan olinmaydi). Prototipda mijoz topilmaning
   o'zini yuborardi.
4. **Hech narsa o'chirilmaydi:** almashtirilgan `na_reason` izohi `resolved`, almashtirilgan asoslash `superseded_at`,
   o'chirilgan fayl `removed_at` bilan belgilanadi (prototipda yozuv o'chirilardi).
5. **O'zgarishsiz saqlash holatni o'zgartirmaydi** (`not_started` bo'lib qoladi). Prototipda har qanday saqlash
   `draft` qilardi.
6. **Yuborishda `confirm: true` majburiy** (reja 13: E-IMZO o'rniga tasdiq belgisi). Prototipda bu faqat UI'da edi.
7. **Yuborish xatosi — `409 invalid_state` + `problems`** (barcha muammoli shakllar bitta javobda). Prototipda birinchi
   xato matni `400` bilan qaytardi.
8. **Yuborishni to'xtatish qoidasi** — sozlamalardagi `blocksSubmit` bayrog'i (standart: faqat `block`); bo'sh shakl
   `not_empty` qoidasining jiddiyligi o'zgartirilgan bo'lsa ham yuborilmaydi. Prototipda faqat `block` jiddiyligi edi.
9. **Qamrov e'lon paytida qotadi** (9-bo'lim) — 5-bosqichda vaqtincha joriy reestrdan hisoblanardi.
10. **Ommaviy o'tishlar uchun alohida audit yozuvi yo'q** (7-bo'lim) — e'lon amalining yozuvi + har hisobotda hodisa.
11. **Ko'rinish joriy daraxt bo'yicha, `regionId` yaratilgan paytdagi.** Tashkilot ko'chirilsa eski hisobot «joyida
    qoladi»: yig'indilar (9-bosqich) `regionId` dan hisoblanadi; kim ko'rishi esa joriy qamrovdan (prototipdagi kabi).
12. **`not_started` oldingi davr hisoboti `previous` ga kiradi** (faqat `missed` chiqariladi) — prototipdagi
    `buildValidateInput` bilan aynan bir xil.
13. **Qaytarilganlik:** e'lon balida `returnCount` lar yig'indisi × jarima ayriladi (prototip va dvigatel shunday);
    reja va LOYIHA-HAQIDA dagi «bir marta» — «shakl balida ham, e'lon balida ham emas, faqat e'lon balida» ma'nosida
    o'qildi. Mijoz «necha marta qaytarilsa ham 5 ball» desa — bitta joy: `evaluation.org_campaign_result`.

## 15. Xato javobi kengaytmasi

`409 invalid_state` javobida yuborish uchun qo'shimcha `problems` kaliti bo'ladi (5-bo'lim). Qolgan kodlar avvalgidek:
`validation_error` 400, `permission_denied` 403, `not_found` 404, `conflict` 409, `invalid_state` 409.

## 16. Aniqlashtirishlar

Kod va testlar yozilayotganda topilgan noaniq joylar bo'yicha qarorlar.

**Yuborish muammolari (5-bo'lim jadvali).** 5-qatordagi N — yuborishni to'xtatadigan topilmalar soni, `not_empty`
topilmasidan tashqari (bo'sh shakl 4-qatorda `empty` bo'lib chiqadi). `validate` dagi `problems` da to'rtta tekshiruv
mustaqil va shu tartibda chiqadi: holat (`not_editable`), e'lon (`campaign_closed` yoki `campaign_not_open`), `empty`,
`blockers` — bir nechtasi birga chiqishi mumkin (masalan yopilgan e'londagi `missed` hisobot: `not_editable` va
`campaign_closed`); butunlay bo'sh shaklda (boshqa bloklovchi topilma bo'lmasa) `blockers` chiqmaydi — faqat `empty`.
Yuborishda (`submit`) esa har bir hisobot uchun shu tartibdagi BIRINCHI muammo qaytadi.

**Bo'sh shakl.** «Bo'sh» — dvigatelning `not_empty` qoidasi bilan aynan bir xil shart: shaklda kamida bitta kiritiladigan
katak bor va ularning birortasi to'ldirilmagan (`""`, bo'shliqlar va `null` — to'ldirilmagan; `0` va `"NA"` — to'ldirilgan).
Kiritiladigan katagi umuman yo'q shakl (masalan qatori yo'q `dynamic_list`) «bo'sh» hisoblanmaydi — brauzerdagi TS
dvigatel ham uni yuborishga yaroqli deb ko'rsatadi (server undan qattiqroq bo'lmasligi kerak); prototipda ham shunday.

**`confirm`.** Aynan JSON `true`: `"true"`, `1`, `null` yoki boshqa qiymat — `400` (`errors.confirm`).

**So'rovdagi sonlar.** `version` va `ids` elementlari — JSON butun soni: matn (`"1"`), mantiqiy qiymat va kasr son →
`400`. `version` istalgan butun son bo'lishi mumkin (0 yoki manfiy ham) — bazadagidan farq qilsa `409 conflict`.

**Vaqtlar.** Bitta amal ichida yozilgan vaqtlar (hodisaning `at` i, hisobotning `updatedAt` i, `submittedAt`) bir-biriga
millisoniyalar aniqligida teng bo'lishi kafolatlanmaydi — ular bitta tranzaksiyada, ketma-ket yoziladi.

## 17. Jadval tekshiruvini vaqtincha o'chirish (2026-11-22)

Loyiha egasining so'rovi: tekshiruv qoidalari ba'zan noto'g'ri ishlayotgani uchun ularni **vaqtincha butunlay
o'chirib qo'yish** imkoniyati. Bu vaqtinchalik chora: qoidalar tuzatilgach belgi qayta yoqiladi.

**Sozlama.** `apps.core.models.SystemSettings` — bitta yozuv (`pk = 1`), maydon `validation_enabled` («Jadval tekshiruvi
yoqilgan», standart `True`). Yozuv bo'lmasa — yoqilgan hisoblanadi; birinchi murojaatda yaratiladi
(`apps/core/system_settings.row()`). O'qish faqat `apps/core/system_settings.py` orqali, keshlanmaydi (belgi o'zgarsa,
keyingi so'rovdan amal qiladi). Yozuv o'chirilmaydi (`SystemSettingsNotDeletable`).

**O'zgartirish — Django admin** (`/admin/`, oxirida "/" bilan; API emas):
- kirish faqat **boshqaruvchi** rolidagi faol foydalanuvchiga (`User.is_staff` = faol + `manager` roli; alohida superuser
  yo'q). AKM va rahbar admin login sahifasidan o'ta olmaydi; tizimga kirgan bo'lsa ham admin sahifalari ochilmaydi
  (login sahifasiga yo'naltiriladi);
- admin login sahifasi `/api/auth/login` dagi urinishlar cheklovidan o'tadi (login va IP bo'yicha; xato urinish
  `LoginAttempt` ga yoziladi; chegara oshsa forma «Urinishlar juda ko'p…» xatosini beradi, parol to'g'ri bo'lsa ham);
- admin'da faqat «Tizim sozlamalari» bor; ro'yxat sahifasi yagona yozuvning tahrir sahifasiga yo'naltiradi; yangi yozuv
  qo'shish va o'chirish yo'q;
- belgi o'zgarganda audit jurnaliga `settings.system_update` yoziladi (`before` / `after`: `{"validation_enabled": …}`,
  kim — admin foydalanuvchi); o'zgarishsiz saqlash audit yozmaydi; `updated_by` — saqlagan foydalanuvchi.

**O'qish API'si.** `GET /api/settings/system` — rol tanlagan istalgan foydalanuvchi (`ANY_ROLE`; tizimga kirmagan — 401,
rol tanlanmagan — 403 `role_required`). Javob: `{"validationEnabled": bool, "updatedAt": ISO vaqt}`.

**Belgi o'chirilganda (`validation_enabled = False`)** — `apps/submissions/evaluation.evaluate()` dvigatel qoidalarini
umuman ishlatmaydi:
- `POST /api/submissions/<id>/validate`: `findings: []`, ball — jarimasiz (`score.total == base`, odatda 100), `blockers` 0;
  bloklovchi xatosi bo'lgan qiymatlar bilan ham `canSubmit: true` (boshqa muammo bo'lmasa);
- `POST /api/submissions/submit`: bloklovchi xato (`blockers`) yuborishni to'xtatmaydi; qotirilgan `findings` bo'sh,
  `score` / `frozenScore` jarimasiz; kechikish va qaytarilganlik jarimalari (e'lon balida) o'zgarmaydi;
- O'ZGARMAYDI: avtosaqlashdagi tuzilma tekshiruvi (`checks.py`: noma'lum qator/ustun — 400), holat va e'lon tekshiruvlari
  (`not_editable`, `campaign_closed`, `campaign_not_open`), **bo'sh shakl** (`empty`) — bitta ham katak to'ldirilmagan
  shakl baribir yuborilmaydi, egalik va qamrov;
- belgi qayta yoqilganda: yuborilmagan hisobotlar yana to'liq tekshiriladi; belgi o'chiq paytda yuborilgan hisobotlarning
  qotirilgan (bo'sh) topilmalari va bali o'zgarmaydi (7-invariant).

**Frontend** (`NEXT_PUBLIC_AKM_DRF=1`): `services/drf.ts` sozlamani kirishda va har ~20 soniyada o'qiydi
(`services/validationSwitch.ts`); o'chiq bo'lsa brauzerdagi jonli tekshiruv (`services/evaluation.ts`,
`components/grid/useReportEditor.ts`) topilma bermaydi, yuborish oynasidagi «Server tekshiruvi» ishlamaydi, nazorat
panelida «Jadval tekshiruvi vaqtincha o'chirilgan» yozuvi chiqadi. Demo rejimida (backendsiz) tekshiruv doim yoqilgan.

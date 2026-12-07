# Xodimlar (kadrlar) moduli — spetsifikatsiya

Loyiha egasining talabi (2026-12-04). Hisobot so'rovisiz, istalgan paytda kadrlar ma'lumotini ko'rish uchun:
AKM rahbari har bir xodimini qo'lda kiritadi; kiritilgan ma'lumot **avtomatik tasdiqlangan** (moderatsiya yo'q, to'g'riligi
uchun kiritgan odam javobgar). Boshqaruvchi va rahbar barcha AKMlar xodimlarini, statistikani so'rovsiz ko'radi.
KADR hisobot shakli (`seed_forms`, `KADR`) ham qoladi — bu modul undan mustaqil.

Ilova: `apps/staff` (label `staff`), bog'liqlik: `staff → organizations → core`.

## 1. Modellar

- **`Position`** — lavozimlar ma'lumotnomasi: `name` (≤ 150, katta-kichik harfsiz unikal), `is_management`
  («Boshqaruv xodimlari»), `is_active` (nofaol — yangi xodimga tanlanmaydi), `position` (tartib), `created_by`.
  Boshlang'ich ro'yxat — `0002_seed_positions` (6 ta boshqaruv lavozimi: direktor, o'rinbosar, bosh hisobchi,
  yuriskonsult, komplaens, kadrlar inspektori + kutubxona lavozimlari). O'chirilmaydi (nofaol qilinadi).
  Ro'yxatni faqat boshqaruvchi / admin yuritadi: AKM yangi lavozim **qo'sha olmaydi**, faqat bo'lim ro'yxatidan tanlaydi
  (loyiha egasi, 2026-12-07 — avvalgi «Boshqa…» imkoniyati yopildi).
- **`Department`** — bo'lim (xizmat) yoki uning sektori (`parent`): `level` (`region` — viloyat, Qoraqalpog'iston
  Resp., Toshkent sh. AKM; `district` — tuman / shahar AKM), `name` (daraja ichida katta-kichik harfsiz unikal), tartib,
  `is_active`. **`DepartmentPosition`** — bo'limda tanlanadigan lavozimlar (tartibi bilan; lavozim `Position` umumiy
  ma'lumotnomadan, bir nom bir necha bo'limda bo'lishi mumkin — masalan «Xizmat rahbari»). Loyiha egasining talabi
  (2026-12-07): xodim kiritishda **avval bo'lim, so'ng shu bo'limdagi lavozim** tanlanadi; bo'limlar ro'yxati tashkilot
  darajasiga qarab almashadi (respublika darajasi — viloyat ro'yxati). Boshlang'ich tuzilma — `0004_seed_departments`
  («АКМ бўлимлари.docx»: 8 bo'lim + 8 sektor; «Туман АКМ бўлимлари.docx»: 6 bo'lim). Ro'yxat admin'da boshqariladi.
- **`StaffUnits`** — tashkilotning tasdiqlangan shtat birligi (`approved`, 2 xona kasr).
- **`Employee`** — xodim: tashkilot, F.I.Sh., tug'ilgan sana, jinsi (`male`/`female`), lavozim, ma'lumoti
  (`higher_specialist`, `higher_other`, `secondary_specialist`, `secondary_other`), stavka (0.25…2, standart 1),
  ishga qabul qilingan sana, oldingi staj (yil), telefon, malaka oshirish (kurs sanasi, seminar, vebinar, sertifikat),
  bo'lim (`department`, ixtiyoriy — bo'limdan oldin kiritilgan yozuvlar uchun; UI'da majburiy), raqamli ko'nikmalar (kutubxona tizimlari, Excel, elektron resurslar, ijtimoiy media), izoh; ishdan bo'shatish:
  `dismissed_at`, sabab (`own_will`, `released` — lavozimdan ozod etish, `other`), izoh.
  **Xodim o'chirilmaydi** — bo'shatilgani belgilanadi; xato bo'lsa tahrirlab tuzatiladi (`dismissedAt: null` — bekor qilish).
- **`EmployeeDocument`** — xodim hujjati: turi (`hire_order` — ishga qabul buyrug'i, `objective` — obyektivka,
  `dismissal_order`, `other`), raqami, sanasi,
  fayl. **Istalgan tur** (Word, Excel, PDF, rasm, arxiv …), faqat bajariladigan / skript / makrosli fayl emas
  (`apps/core/uploads.py::inspect_any`: kengaytma ro'yxati, fayl boshi imzosi, ZIP ichidagi qismlar). Hajmi
  ≤ `AKM_STAFF_DOCUMENT_MAX_BYTES` (20 MB), bitta xodimga ≤ 30 ta. Olib tashlansa — `removed_at` (yozuv qoladi).

Barcha modellar `NeverDeleted` (model va queryset `delete()` → xato); admin'da — `raw_delete` (audit bilan).

## 2. Ruxsatlar

| | o'qish | xodim kiritish / tahrirlash / hujjat / shtat | lavozimlar ro'yxatini boshqarish |
|---|---|---|---|
| boshqaruvchi | hammasi | hammasi | ha |
| rahbar | hammasi | yo'q (403) | yo'q |
| viloyat AKM | o'zi + tumanlari | faqat o'zi (tumanniki — 403) | yo'q (faqat tanlaydi) |
| tuman AKM | o'zi | o'zi | yo'q (faqat tanlaydi) |

Qamrovdan tashqaridagi xodim / tashkilot — `404`. Tekshiruv tartibi: rol (403) → qamrov (404) → egalik (403) → tana (400)
→ `version` (409).

## 3. API (`/api/staff/…`)

- `GET positions[?includeInactive=true]` — `{results: [{id, name, isManagement, isActive, order, version, employees}]}`
  (`includeInactive` faqat boshqaruvchi uchun ta'sir qiladi; `employees` — qamrovdagi ishlayotganlar soni).
- `POST positions` (boshqaruvchi) — `{name, isManagement?, isActive?, order?}`; takroriy nom → 400.
- `PATCH positions/<id>` (boshqaruvchi) — `version` + o'sha kalitlar.
- `GET departments?orgId|level` — `{level, results: [{id, name, path, level, parentId, order, isActive, employees,
  positions: [{id, name, isManagement}]}]}`: faqat faol bo'limlar va faol lavozimlar; tartib — bo'lim, so'ng uning
  sektorlari. `orgId` — o'sha tashkilot darajasi (qamrovdan tashqarida — 404); berilmasa `level`; u ham bo'lmasa —
  foydalanuvchi tashkilotining darajasi (tashkilotsiz rol — ikkala daraja).
- `GET employees` — `?orgId&regionId&departmentId&positionId&status=active|dismissed|all&management&q&page&pageSize` →
  `{results, count, page, pageSize}`; standart `status=active`, `pageSize=50` (≤ 1000).
- `POST employees` (AKM, boshqaruvchi) — xodim maydonlari; `orgId` AKM uchun ixtiyoriy (o'z tashkiloti), boshqaruvchi uchun
  majburiy; lavozim — faqat `positionId` (`positionName` bilan yangi lavozim — 400 `positionName`, hech narsa
  yaratilmaydi). Arxivdagi tashkilotga — 400.
  Bo'lim — `departmentId`: tashkilot darajasiga mos bo'lmasa, yo'q yoki nofaol bo'lsa — 400; bo'lim berilganda
  `positionId` shu bo'lim ro'yxatida bo'lishi shart (aks holda 400 `positionId`). Javobda `departmentId`,
  `departmentName` (sektor uchun «Bo'lim › Sektor»), `hasObjective` (obyektivka biriktirilganmi).
  UI: yangi xodimda ishga qabul buyrug'i va obyektivka — alohida-alohida yuklanadi (obyektivka majburiy).
- `GET employees/<id>` — xodim + `documents` + `canEdit`.
- `PATCH employees/<id>` — `version` majburiy; `orgId` o'zgartirilmaydi (400). Bo'lim yoki lavozim o'zgarsa, juftlik
  yuqoridagidek tekshiriladi (o'zgarmagan eski juftlik qayta tekshirilmaydi); `departmentId: null` — bo'limsiz. Bo'shatish: `dismissedAt` + `dismissalReason`
  (sababsiz — 400); `dismissedAt: null` — sabab va izoh tozalanadi.
- `GET employees/export` — ro'yxat filtrlari bo'yicha Excel.
- `POST employees/<id>/documents` (multipart: `file`, `kind?`, `number?`, `issuedAt?`), `DELETE …/documents/<docId>`,
  `GET …/documents/<docId>/download` (qamrov bo'yicha; `application/octet-stream`, `nosniff`).
- `PUT units/<orgId>` — `{approvedUnits}`.
- `GET stats?orgId&regionId&dateFrom&dateTo` — KADR ko'rsatkichlari (bugungi holat bo'yicha ishlayotganlar):
  `summary` (shtat, ishlayotganlar, band stavka, vakant, qabul qilingan / bo'shatilgan va kadrlar qo'nimsizligi % —
  `dateFrom…dateTo` oralig'ida, standart — joriy yil boshidan bugungacha), `gender`, `education`, `age` (18 dan kichik,
  18–30, 31–50, 51–59, 60+), `experience` (< 1, 1–5, 5–10, 10+ yil; umumiy staj = oldingi + shu tashkilotdagi),
  `averageExperience`, `training` (3 yil ichida kurs o'tganlar / o'tmaganlar, seminar, vebinar, sertifikat), `skills`,
  `dismissalReasons`, `management`, `positions`, `departments` (`[{departmentId, name, count}]`, bo'limsiz — `null`), `byOrg` (qamrovdagi faol tashkilotlar, xodimi yo'qlari ham).

## 4. Audit

`staff.position_create`, `staff.position_update`, `staff.employee_create`, `staff.employee_update`, `staff.employee_dismiss`, `staff.employee_restore`, `staff.document_add`,
`staff.document_remove`, `staff.units_update`, `staff.export`.

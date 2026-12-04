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
- **`StaffUnits`** — tashkilotning tasdiqlangan shtat birligi (`approved`, 2 xona kasr).
- **`Employee`** — xodim: tashkilot, F.I.Sh., tug'ilgan sana, jinsi (`male`/`female`), lavozim, ma'lumoti
  (`higher_specialist`, `higher_other`, `secondary_specialist`, `secondary_other`), stavka (0.25…2, standart 1),
  ishga qabul qilingan sana, oldingi staj (yil), telefon, malaka oshirish (kurs sanasi, seminar, vebinar, sertifikat),
  raqamli ko'nikmalar (kutubxona tizimlari, Excel, elektron resurslar, ijtimoiy media), izoh; ishdan bo'shatish:
  `dismissed_at`, sabab (`own_will`, `released` — lavozimdan ozod etish, `other`), izoh.
  **Xodim o'chirilmaydi** — bo'shatilgani belgilanadi; xato bo'lsa tahrirlab tuzatiladi (`dismissedAt: null` — bekor qilish).
- **`EmployeeDocument`** — xodim hujjati (buyruq): turi (`hire_order`, `dismissal_order`, `other`), raqami, sanasi,
  fayl. **Istalgan tur** (Word, Excel, PDF, rasm, arxiv …), faqat bajariladigan / skript / makrosli fayl emas
  (`apps/core/uploads.py::inspect_any`: kengaytma ro'yxati, fayl boshi imzosi, ZIP ichidagi qismlar). Hajmi
  ≤ `AKM_STAFF_DOCUMENT_MAX_BYTES` (20 MB), bitta xodimga ≤ 30 ta. Olib tashlansa — `removed_at` (yozuv qoladi).

Barcha modellar `NeverDeleted` (model va queryset `delete()` → xato); admin'da — `raw_delete` (audit bilan).

## 2. Ruxsatlar

| | o'qish | xodim kiritish / tahrirlash / hujjat / shtat | lavozimlar ro'yxatini boshqarish |
|---|---|---|---|
| boshqaruvchi | hammasi | hammasi | ha |
| rahbar | hammasi | yo'q (403) | yo'q |
| viloyat AKM | o'zi + tumanlari | faqat o'zi (tumanniki — 403) | yo'q («Boshqa» orqali qo'shadi) |
| tuman AKM | o'zi | o'zi | yo'q («Boshqa» orqali qo'shadi) |

Qamrovdan tashqaridagi xodim / tashkilot — `404`. Tekshiruv tartibi: rol (403) → qamrov (404) → egalik (403) → tana (400)
→ `version` (409).

## 3. API (`/api/staff/…`)

- `GET positions[?includeInactive=true]` — `{results: [{id, name, isManagement, isActive, order, version, employees}]}`
  (`includeInactive` faqat boshqaruvchi uchun ta'sir qiladi; `employees` — qamrovdagi ishlayotganlar soni).
- `POST positions` (boshqaruvchi) — `{name, isManagement?, isActive?, order?}`; takroriy nom → 400.
- `PATCH positions/<id>` (boshqaruvchi) — `version` + o'sha kalitlar.
- `GET employees` — `?orgId&regionId&positionId&status=active|dismissed|all&management&q&page&pageSize` →
  `{results, count, page, pageSize}`; standart `status=active`, `pageSize=50` (≤ 1000).
- `POST employees` (AKM, boshqaruvchi) — xodim maydonlari; `orgId` AKM uchun ixtiyoriy (o'z tashkiloti), boshqaruvchi uchun
  majburiy; lavozim — `positionId` yoki `positionName` («Boshqa»: ro'yxatda yo'q nom umumiy ro'yxatga
  `is_management = false` bilan qo'shiladi, bor nom bo'lsa o'sha ishlatiladi). Arxivdagi tashkilotga — 400.
- `GET employees/<id>` — xodim + `documents` + `canEdit`.
- `PATCH employees/<id>` — `version` majburiy; `orgId` o'zgartirilmaydi (400). Bo'shatish: `dismissedAt` + `dismissalReason`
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
  `dismissalReasons`, `management`, `positions`, `byOrg` (qamrovdagi faol tashkilotlar, xodimi yo'qlari ham).

## 4. Audit

`staff.position_create` (`source: other` — «Boshqa» orqali), `staff.position_update`, `staff.employee_create`,
`staff.employee_update`, `staff.employee_dismiss`, `staff.employee_restore`, `staff.document_add`,
`staff.document_remove`, `staff.units_update`, `staff.export`.

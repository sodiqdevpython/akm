# Backend (3a-bosqich): server — haqiqat manbai

Ilova endi ikki rejimda ishlaydi. Rejim brauzerda ishga tushishda `GET /api/health` orqali aniqlanadi
(`services/sync.ts`).

| Rejim | Qachon | Ma'lumotlar | Sessiya |
| --- | --- | --- | --- |
| **server** | `AKM_BACKEND=1` (Neon `DATABASE_URL` bilan, yoki lokal PGlite) | Postgres; brauzer — optimistik nusxa | httpOnly cookie `akm_session`, bazada |
| **lokal (mustaqil demo)** | standart — `AKM_BACKEND` berilmagan | localStorage + IndexedDB, har qurilmada o'z nusxasi | mijoz demo sessiyasi |

Jonli sayt hozir taqdimot uchun **mustaqil demo** rejimida (Neon ulangan bo'lsa ham). Server rejimini qayta yoqish:
Vercel'da `AKM_BACKEND=1` muhit o'zgaruvchisini qo'shib, qayta deploy qiling.

## Muhit o'zgaruvchilari

| O'zgaruvchi | Ma'nosi |
| --- | --- |
| `AKM_BACKEND=1` | Server rejimini yoqish. Usiz ilova mustaqil demo sifatida faqat brauzerda ishlaydi. Lokal sinov: `AKM_BACKEND=1 AKM_PGLITE=memory next start`. |
| `DATABASE_URL` | Neon Postgres ulanish satri (server rejimida). Berilmasa — lokal PGlite. |
| `AKM_PGLITE=memory` | Dev'da PGlite'ni diskka emas, xotiraga ochish. |
| `AKM_DRF_URL` | DRF backend manzili (`../backend`, masalan `http://127.0.0.1:8000`). Berilsa — brauzerning `/drf/*` so'rovlari shu serverning `/api/*` yo'llariga proksilanadi (`next.config.ts → rewrites`) va yuborish oynasida «Server tekshiruvi» ishlaydi: tanlangan shakllar Python dvigatelida qayta tekshirilib, brauzerdagi natija bilan solishtiriladi (`services/serverEngine.ts`, `components/report/ServerCheck.tsx`). Berilmasa — hech narsa o'zgarmaydi. Batafsil: [DRF-BACKEND-REJA.md](DRF-BACKEND-REJA.md), `backend/README.md`. |
| `NEXT_PUBLIC_DEMO` | `0` — demo kirish yo'llari o'chadi: foydalanuvchi almashtirgich, OneID/E-IMZO demo tugmalari (server ham rad etadi). Boshqa qiymat yoki yo'q — yoqiq (jonli sayt demo). "Demo javoblar" tugmasi avvalgidek: `NEXT_PUBLIC_DEMO=1` yoki production emas. |

## Lokal ishlab chiqish (PGlite)

`npm run dev` — `DATABASE_URL` bo'lmasa, baza `.data/pglite` papkasida (git'ga kirmaydi) avtomatik yaratiladi,
sxema birinchi so'rovda qo'llanadi. Bazani tozalash: dev serverni to'xtatib, `.data/` ni o'chiring.
Testlar (`npm test`) xotiradagi PGlite'dan foydalanadi.

## Migratsiyalar

- Sxema: `lib/server/schema.ts` (Drizzle).
- `npm run db:generate` — `drizzle/` ga SQL migratsiya + ilova ichidagi nusxa `lib/server/migrations.gen.ts`
  (Vercel'da fayl tizimidan o'qimaslik uchun). Yangi migratsiyadagi `CREATE TABLE/INDEX` larni `IF NOT EXISTS` ga
  o'zgartirish tavsiya etiladi (bir vaqtda ishga tushgan nusxalar uchun), keyin `node scripts/embed-migrations.mjs`.
  `lib/server/migrations.test.ts` nusxa eskirganini aniqlaydi.
- `npm run db:migrate` — `DATABASE_URL` bazasiga qo'llash (`drizzle-kit migrate`). Majburiy emas: ilova o'zi ham
  birinchi so'rovda qo'llaydi (`ensureSchema`, drizzle'ning `drizzle.__drizzle_migrations` jadvali bilan mos).

Jadvallar: `records` (asos dunyo ustidagi o'zgargan yozuvlar; `data = null` — o'chirilgan), `meta` (global versiya va
asos dunyo davri `epoch`), `audit_log`, `sessions` (token xeshi).

**Asos dunyo davri.** Deterministik demo dunyo `meta.epoch` ga nisbatan quriladi (server ham, har bir brauzer ham),
shuning uchun joriy e'lon muddati endi "har kuni +5 kun" bo'lib siljimaydi — baza yaratilgan kunga bog'lanadi.
Yangi davr bilan boshlash — **Demo tiklash** (quyida, `POST /api/admin/reset-demo`) yoki qo'lda:
`TRUNCATE records, audit_log, sessions; UPDATE meta SET version = 0, epoch = now();`.

## Protokol

**Amal (command)** — `POST /api/commands`

```json
{ "name": "reviewApi.accept", "args": ["sub-…"], "undef": [1], "seed": "lx3k…", "baseVersion": 42 }
```

1. Sessiya (cookie) va tanlangan rol; boshqa saytdan kelgan so'rov rad etiladi (`Origin`).
2. Ruxsat — `lib/server/policy.ts` (jadval quyida); argumentlar zod bilan tekshiriladi.
3. Server dunyosi bazadan yangilanadi (`version > loadedVersion` bo'lgan yozuvlar).
4. Amal `services/api.ts` dagi o'sha yadro funksiya bilan, jarayon ichida navbat bilan (mutex) bajariladi. Server vaqti
   hokim.
5. Holat farqi (`services/overlay.ts → diffState`) bitta SQL bayonotida yoziladi:
   `UPDATE meta SET version = version + 1 WHERE version = $loaded` + yozuvlar upsert + audit qatori. Boshqa nusxa
   oldinroq yozgan bo'lsa — yangilab, 3 martagacha qayta urinadi, keyin `409`.
6. Javob: `{ ok, version, changes, result }` — `changes` = `baseVersion` dan keyingi barcha o'zgarishlar.

Xatolar: `400` (noma'lum amal, noto'g'ri argument, biznes qoidasi — o'zbekcha xabar), `401` (sessiya yo'q/tugagan),
`403` (ruxsat yo'q), `409` (to'qnashuv), `500`.

**Identifikatorlar.** Mijoz har bir amal uchun tasodifiy `seed` yaratadi; amal ichidagi barcha yangi id'lar
`${prefix}-${seed}-${n}` (masalan `cmp-…-0`). Server shu seed bilan bajaradi — mijoz darhol qaytargan id (yangi e'lon,
shablon, izoh) server bilan bir xil. Muvaffaqiyatli seed takror kelsa — qayta bajarilmaydi (`duplicate: true`,
`audit_log.command_id` unikal indeksi).

**Sinxronlash** — `GET /api/sync?since=<versiya>` → `{ version, epoch, changes, scope }` (o'qish qamrovi bo'yicha
filtrlangan — quyidagi bo'lim). Brauzer har ~20 s (fon
oynada ~60 s) va oyna fokusida so'raydi; `x-akm-background: 1` sarlavhali so'rov sessiya faoliyatsizlik vaqtini
uzaytirmaydi.

**Mijoz (optimistik).** Har bir amal darhol brauzer do'konida bajariladi va navbat bilan yuboriladi. Javobdagi
o'zgarishlar "tasdiqlangan" holatga qo'llanadi, hali javob kelmagan amallar uning ustida shu seed bilan qayta
bajariladi. Rad etilsa — toast (server xabari) va to'liq qayta sinxronlash (`since=0`).

**Boshqa endpointlar:** `GET /api/health`, `POST /api/auth/login`, `POST /api/auth/role`, `POST /api/auth/logout`,
`GET /api/auth/me`, `GET /api/audit?limit=50` (faqat boshqaruvchi), `GET /api/akm/results` (faqat AKM),
`POST /api/admin/reset-demo` (faqat boshqaruvchi, demo rejimida).

## O'qish qamrovi (kim nimani ko'radi)

Qoida bitta joyda — `services/visibility.ts` (server ham, brauzer ham ishlatadi). Boshqaruvchi va rahbar — o'zgarishsiz,
hammasi. AKM qamrovi serverdagi joriy tashkilotlar tuzilmasidan (`readScopeFor`) aniqlanadi.

| Ma'lumot | Tuman AKM | Viloyat AKM (`org.level === 'region'`) | Boshqaruvchi / rahbar |
| --- | --- | --- | --- |
| Hisobot yozuvlari va qiymatlari (`submission`, `genOrg`) — barcha davrlar | faqat o'z tashkiloti | o'zi + `parentId` bo'yicha tuman (shahar) AKMlari | hammasi |
| Boshqa tashkilotlar hisobotlari | yo'q (faqat `/api/akm/results` xulosasi) | o'z viloyatidan tashqarisi — yo'q | hammasi |
| Shablonlar, sozlamalar, hududlar | ✓ | ✓ | ✓ |
| E'lonlar | ✓, lekin boshqa tashkilotlarga berilgan alohida muddat uzaytirishlari (sababi bilan) olib tashlanadi | ✓ (o'zi + tumanlari uzaytirishlari) | ✓ |
| Tashkilotlar ma'lumotnomasi | qamrovdagilar — to'liq; boshqalar — faqat `id, level, parentId, name, shortName, type, regionId, status`, `profile.fullName`, `address.region/district` (direktor, telefonlar, e-pochta, manzil, suratlar, tarix — yo'q) | xuddi shunday | to'liq |
| Bildirishnomalar | faqat o'ziniki (`isMyNotification`: AKM roliga, umumiy yoki o'z tashkilotiga) | faqat o'ziniki (tumanlarniki emas) | o'z roli bo'yicha (o'zgarishsiz) |
| Moderatsiya so'rovlari | faqat o'z tashkilotiniki | faqat o'z tashkilotiniki | hammasi |
| Audit jurnali (`/api/audit`) | 403 | 403 | faqat boshqaruvchi |

- **`/api/sync`** — AKM uchun yuqoridagi filtr; versiya global (qamrovdan tashqaridagi yozuvlar shunchaki tushirib
  qoldiriladi, mijoz baribir joriy versiyaga o'tadi). O'chirilgan yozuv (`data: null`) egasi server xotirasida ma'lum
  bo'lsa — qamrov bo'yicha, noma'lum bo'lsa — AKMga yuborilmaydi (id ham boshqa tashkilot haqida ma'lumot beradi; mijozda
  qolgan eskirgan yozuv keyingi to'liq sinxronlashda yo'qoladi). Javobdagi `scope` (`{ orgId, orgIds }` yoki `null`)
  o'zgarsa (masalan, tuman boshqa viloyatga ko'chirildi) — mijoz dunyoni qayta quradi va `since=0` bilan sinxronlanadi.
- **Amal javoblari** (`POST /api/commands` → `changes`) — xuddi shu filtr (AKM amali boshqaruvchiga bildirishnoma
  yaratsa ham, u AKM javobiga kirmaydi).
- **Brauzer (server rejimi)** — do'kon modul yuklanishida dunyo qurmaydi (bo'sh skeleton); AKM uchun asos dunyo qamrov
  bilan quriladi (`scopeDataState`): boshqa tashkilotlar hisobot yozuvlari va generator parametrlari tashlanadi, shuning
  uchun ularning qiymatlari brauzerda hisoblanmaydi va saqlanmaydi. Qamrov/davr o'zgarganda, chiqishda va sessiya
  tugaganda hosila keshlar (baholash, yig'indilar, natijalar) tozalanadi. Demo generator kodi bundle'da bor (demo ma'lumot
  — maqbul), lekin foydalanuvchi kiritgan qiymatlar qamrovdan tashqariga chiqmaydi.
- **`GET /api/akm/results?campaigns=<id>,<id>…`** (faqat AKM, ≤ 30 e'lon) — o'z hududi (`org.regionId`) bo'yicha har
  bir faol tashkilot: `{ orgId, name, shortName, level, score, completeness, onTimeShare, submitted, total, statusCounts,
  rank }` + `ranked`, `avg`. Hisob — `services/regionResults.ts` (o'sha `orgCampaignResult`, UI'dagi tartib bilan bir xil).
  Qiymatlar, izohlar, biriktirmalar, asoslashlar yuborilmaydi. Serverda kesh: (epoch, versiya, e'lon, hudud). Mijozda
  AKM bosh sahifasi ("Hududdagi o'rin" va o'zgarishi) va "Ballarim" ("Hududdagi o'rin", "Hudud o'rtachasi" chizig'i)
  server rejimida shundan foydalanadi (`useRegionResults`; versiya o'zgarsa qayta so'raladi); lokal rejimda —
  avvalgidek brauzerda hisoblanadi. Viloyat AKMning "Hudud" sahifasi qamrovdagi (tumanlar) ma'lumotdan hisoblanadi.

## Demo ma'lumotni tiklash (server rejimi)

Jonli sayt — demo; asos dunyo soati baza yaratilgan kunga (`meta.epoch`) bog'langan, muddatlar vaqt o'tishi bilan
o'tib ketadi. `POST /api/admin/reset-demo` (faqat boshqaruvchi; `NEXT_PUBLIC_DEMO=0` bo'lsa — 403) bitta SQL
bayonotida (atomar): barcha `records` o'chiriladi, chaqiruvchidan boshqa sessiyalar yopiladi, `audit_log` saqlanadi
(+ `admin.resetDemo` qatori: o'chirilgan yozuvlar va sessiyalar soni), `meta.epoch = now()`, `meta.version + 1`.
Server nusxalari davr o'zgarganini ko'rib dunyoni qayta quradi; mijozlar keyingi sinxronlashda (`epoch` farq qiladi)
dunyoni yangi davrdan quradi va "Demo ma'lumotlar yangilandi" xabarini ko'rsatadi; boshqa foydalanuvchilar qayta
kirishi kerak. UI: yuqori paneldagi "Demo" tugmasi → "Demo ma'lumotni tiklash" (server rejimida — faqat boshqaruvchiga,
tasdiqlash oynasi bilan).

## Autentifikatsiya

- Demo qoidalari saqlangan: foydalanuvchi demo ro'yxatda, parol bo'sh emas (≥4 belgi), 2FA kodi `123456`.
  OneID/E-IMZO tugmalari va foydalanuvchi almashtirgich — server tomonda demo kirish (`provider`).
- Cookie `akm_session`: httpOnly, `SameSite=Lax`, `Path=/`, production'da `Secure`; mutlaq muddat 8 soat,
  faoliyatsizlik 30 daqiqa. Bazada token emas, uning sha256 xeshi.
- Kirish urinishlari cheklanadi (jarayon xotirasida): foydalanuvchi bo'yicha 8, IP bo'yicha 20 xato / 10 daqiqa → `429`.
- `proxy.ts` (Next 16, avvalgi middleware): `/akm`, `/manager`, `/leader` ga cookie'siz kirish → `/login?next=…`.
  Bu faqat optimistik tekshiruv; haqiqiy tekshiruv API'da.

## Ruxsatlar jadvali

| Amal | AKM | Boshqaruvchi | Rahbar |
| --- | --- | --- | --- |
| `reportsApi.saveValues`, `addComment` (akm/na_reason), `addAttachment`, `removeAttachment`, `justify`, `submit` | o'z tashkiloti | — | — |
| `reportsApi.resolveComment` | o'z tashkiloti | ✓ | — |
| `reviewApi.*` (qabul, qaytarish, izoh, qarorlar, ommaviy qabul) | — | ✓ | — |
| `campaignsApi.*` (`simulateResponses` — faqat demo) | — | ✓ | — |
| `templatesApi.*` | — | ✓ | — |
| `orgsApi.updateProfile` | o'z tashkiloti; faqat `profile.*` va moderatsiyadagi maydonlar; `bypassModeration` taqiqlangan | ✓ | — |
| `orgsApi.decideModeration`, `create`, `setStatus`, `move` | — | ✓ | — |
| `settingsApi.update` | — | ✓ | — |
| `notificationsApi.markRead`, `markAllRead` | o'zinikilar | o'zinikilar | o'zinikilar |
| `system.syncDeadlineReminders` | ✓ | ✓ | ✓ |

Viloyat AKM ham faqat o'z tashkiloti hisobotlarini o'zgartiradi (hudud sahifasi faqat o'qish uchun). Ro'yxatda
yo'q amal rad etiladi. Yadro funksiyalarining o'z tekshiruvlari (`assertOwnOrg` va holat qoidalari) ham saqlangan.

## Ma'lum cheklovlar (3a)

- **Demo foydalanuvchilar ro'yxati** (`users`, ism/telefon) brauzer do'konida hammaga — statik demo kod
  (`DEMO_USERS`), kirish sahifasi va foydalanuvchi almashtirgich uchun.
- **Umumiy AKM bildirishnomalari** (`orgId`siz) bitta yozuv — bir AKM o'qilgan deb belgilasa, hammaga o'qilgan.
- **Fayllar ulashilmaydi:** suratlar va biriktirmalar avvalgidek brauzer IndexedDB'sida, bazada faqat `idb:` havola —
  boshqa foydalanuvchi faylni ocha olmaydi. Keyingi bosqich: Vercel Blob.
- **Demo autentifikatsiya:** haqiqiy parol/OneID/SMS yo'q; demo foydalanuvchilar ro'yxati kodda (`DEMO_USERS`).
- **Optimistik xabarlar:** UI "Saqlandi"/"Qabul qilindi" ni darhol ko'rsatadi; server keyin rad etsa — alohida xato
  toast'i va holat server bo'yicha tiklanadi. Server holati o'zgargani uchun amal "hech narsa qilmasa" (masalan,
  boshqa oynada allaqachon qaytarilgan hisobotni qabul qilish) — xabarsiz, holat server bo'yicha yangilanadi.
- **Bitta jarayon navbati:** amallar har bir server nusxasida ketma-ket bajariladi; nusxalar orasida — optimistik
  versiya. Juda ko'p parallel yozuvda 409 bo'lishi mumkin (mijoz xabar ko'rsatadi va qayta sinxronlanadi).
- Kirish urinishlari cheklovi jarayon xotirasida (serverless'da nusxalar bo'yicha alohida).
- **AKM sinxronlashi server dunyosini talab qiladi:** qamrov (va `/api/akm/results`) uchun server nusxasi dunyoni
  bazadan yangilaydi (amallar bilan bitta navbatda). Sovuq nusxada birinchi so'rov sekinroq; natijalar keshi va baholash
  keshi jarayon xotirasida (serverless'da nusxalar bo'yicha alohida).

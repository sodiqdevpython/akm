# AKM MONITORING — loyiha haqida to'liq tushuntirish

> **Kim uchun:** loyihaga yangi qo'shilgan dasturchi yoki loyiha bilan tanishayotgan har kim.
> **Manbalar:** kodning o'zi (2026-yil noyabr holati, `main`), [README.md](../README.md), [backend.md](backend.md),
> [demo-script.md](demo-script.md), mijozdan olingan hujjatlar (repo tashqarisida, 14-bo'limga qarang).
> **Belgilar:** ✅ kodda bor · ⚠️ qisman / demo darajasida · ❌ yo'q · ❓ noaniq, mijozdan so'rash kerak.

---

## Mundarija

0. [Qisqacha](#0-qisqacha)
1. [Muammo va maqsad](#1-muammo-va-maqsad)
2. [Real ish jarayoni va tizim qayerda turadi](#2-real-ish-jarayoni-va-tizim-qayerda-turadi)
3. [Loyihaning hozirgi holati](#3-loyihaning-hozirgi-holati)
4. [Rollar va sahifalar](#4-rollar-va-sahifalar)
5. [Asosiy tushunchalar (domen modeli)](#5-asosiy-tushunchalar-domen-modeli)
6. [Hisobot shakllari: J1–J10 va IR](#6-hisobot-shakllari-j1j10-va-ir)
7. [Tekshiruv dvigateli](#7-tekshiruv-dvigateli)
8. [Ball tizimi](#8-ball-tizimi)
9. [KPI ko'rsatkichlari](#9-kpi-korsatkichlari)
10. [Yig'ish: viloyat, respublika, davrlar](#10-yigish-viloyat-respublika-davrlar)
11. [Boshqa funksiyalar](#11-boshqa-funksiyalar)
12. [Texnik arxitektura](#12-texnik-arxitektura)
13. [Ishga tushirish va demo](#13-ishga-tushirish-va-demo)
14. [Mijoz hujjatlari va ulardan nima bilib oldik](#14-mijoz-hujjatlari-va-ulardan-nima-bilib-oldik)
15. [Konsepsiya va kod: nima qilingan, nima qolgan](#15-konsepsiya-va-kod-nima-qilingan-nima-qolgan)
16. [Bo'shliqlar va tavsiya etiladigan keyingi ishlar](#16-boshliqlar-va-tavsiya-etiladigan-keyingi-ishlar)
17. [Ochiq savollar (mijozga)](#17-ochiq-savollar-mijozga)
18. [Lug'at](#18-lugat)

---

## 0. Qisqacha

- **Nima bu:** O'zbekiston Milliy kutubxonasi uchun tizim. U **203 ta hududiy axborot-kutubxona markazidan (AKM)**
  davriy statistik hisobotlarni elektron yig'adi, avtomatik tekshiradi, ball bilan baholaydi va umumlashtiradi.
  AKMlar 14 ta viloyat AKM va 189 ta tuman/shahar AKMdan iborat.
- **Hozir qanday ishlaydi:** AKMlar Excel shakllarni to'ldiradi, viloyat ularni yig'adi va imzolaydi, keyin
  **ijro.gov.uz orqali ERI bilan xat** sifatida yuboradi. Milliy kutubxona hammasini qo'lda solishtiradi, xatolarni
  qo'lda qidiradi, kamchiliklar bo'yicha Word'da chora-tadbirlar rejasi tuzadi.
- **Tizim nima qiladi:** shakllar veb-jadvalga aylanadi. Har bir katak kiritilayotgan paytda tekshiriladi va
  xatolar ball yo'qotishga olib keladi. Boshqaruvchi hisobotni qabul qiladi yoki qaytaradi. Rahbar tayyor
  reyting, KPI va Excel yig'masini oladi.
- **Holati:** ishlaydigan **prototip (v1) va backend (3a-bosqich)**. Hisobot yig'ish → tekshirish → baholash →
  tahlil qismi juda chuqur ishlangan. Real jarayonning **ikkinchi yarmi** hali yo'q: topshiriqlar va ijro nazorati,
  ko'p bosqichli tasdiqlash, joyida o'rganish.
- **Kod sifati:** tekshiruv va ball dvigateli sof TypeScript'da yozilgan va testlar bilan yopilgan. Shakllar real
  Namangan 2026 namunasidan olingan va real Buxoro 2025 hisobotiga juda yaqin keladi.

---

## 1. Muammo va maqsad

### Muammo

Bu bo'lim konsepsiya hujjati va real hujjatlarga asoslangan:

1. Choraklik, yarim yillik va yillik hisobotlar **Excel/Word fayllarida** keladi. Bir xil ko'rsatkich turlicha
   talqin qilinadi, formulalar va o'lchov birliklarida xato bo'ladi.
2. Respublika bo'yicha umumlashtirish uchun **qo'lda solishtirish** ko'p vaqt oladi.
3. **Bo'sh, nol va "tatbiq etilmaydi"** qiymatlar farqlanmaydi.
4. Qiymatni kim kiritgani, kim tekshirgani, qachon o'zgargani va qaysi manba bilan tasdiqlangani kuzatilmaydi.
5. Kamchiliklar bo'yicha **topshiriqlar va ularning ijrosi** alohida Word hujjatlarda yuritiladi.

### Maqsad

AKMlar faoliyatini ishonchli ma'lumot asosida monitoring qilish, hisobot intizomini mustahkamlash, muammolarni
erta aniqlash va rahbariyatga tayyor tahliliy ma'lumot berish.

### Qamrov

| Daraja | Soni | Kodda |
|---|---|---|
| Milliy kutubxona (respublika) | 1 | `level: 'national'` |
| Viloyat AKM (Qoraqalpog'iston, 12 viloyat, Toshkent shahri) | 14 | `level: 'region'` |
| Tuman (shahar) AKM | 189 | `level: 'district'` |
| **Jami monitoring obyekti** | **203** | |

203 raqami texnik chegara emas. Tashkilot qo'shish, ko'chirish va arxivlash kodsiz bajarilishi kerak (`orgsApi`).

---

## 2. Real ish jarayoni va tizim qayerda turadi

Mijoz hujjatlaridan (14-bo'lim) real jarayon quyidagicha ko'rinadi:

```
 ① Milliy kutubxona davrni e'lon qiladi (shakllar, muddat)
 ② Tuman AKMlar shakllarni to'ldiradi
 ③ Viloyat AKM tumanlarnikini yig'adi, o'zinikini qo'shadi, direktor imzolaydi
 ④ ijro.gov.uz orqali ERI bilan Milliy kutubxonaga xat + muhrlangan skanlar
 ⑤ Milliy kutubxona tekshiradi, solishtiradi
 ⑥ "Hisobot yig'ilishi" (Zoom) — natijalar muhokamasi
 ⑦ Kamchiliklar bo'yicha CHORA-TADBIRLAR REJASI (kamchilik → mexanizm → muddat → mas'ul)
 ⑧ Ijro nazorati: bayonnomalar, keyingi yig'ilishlar, joyida o'rganish
```

| Qadam | Tizimda | Izoh |
|---|---|---|
| ① E'lon | ✅ | `campaignsApi`: davr, shakllar (aniq versiya), qamrov, muddat, eslatmalar |
| ② To'ldirish | ✅ | Veb-jadval, avtosaqlash, Excel'dan import, izoh, fayl |
| ③ Viloyatda yig'ish va tasdiqlash | ⚠️ | Viloyat AKM tumanlar natijasini **ko'radi**, lekin **tasdiqlamaydi**. Har bir AKM to'g'ridan-to'g'ri Milliy kutubxonaga yuboradi |
| ④ Imzolab yuborish | ⚠️ | "E-IMZO" qadami bor, lekin **mock** |
| ⑤ Tekshirish | ✅ | Avtomatik qoidalar va boshqaruvchining ko'rib chiqishi (qabul/qaytarish) |
| ⑥ Yig'ilish | ❌ | Tizimdan tashqarida |
| ⑦ Chora-tadbirlar rejasi | ❌ | "Monitoring topshiriqlari" moduli yo'q |
| ⑧ Ijro nazorati | ❌ | Yo'q |

> **Asosiy xulosa:** kod ①–⑤ qadamlarni raqamlashtiradi va buni yaxshi qiladi. ⑥–⑧ qadamlar hali umuman qilinmagan.
> Konsepsiya hujjati ularni talab qiladi, README ularni "2-bosqichga qoldirilgan" deb belgilagan.

---

## 3. Loyihaning hozirgi holati

- **Muallif:** BehzodMavlonov. 2026-yil 27-sentyabrdan beri 16 ta commit.
- **Bosqichlar:** prototip v1 (frontend + mock ma'lumot + haqiqiy dvigatel) → 3a-bosqich (server, haqiqat manbai,
  sessiyalar, RBAC, audit) → taqdimotga tayyorgarlik (demo rejim, demo ssenariy, vizual sayqal).
- **Jonli sayt** Vercel'da. Hozir **mustaqil demo** rejimida ishlaydi: barcha ma'lumot brauzerda saqlanadi, server
  ishlatilmaydi.
- Ma'lumotlarning katta qismi **soxta, lekin deterministik**: 14 hudud, 189 tuman, e'lonlar tarixi va qiymatlar
  generatordan olinadi. Faqat **Namangan viloyat AKM (Nodirabegim nomidagi)** hisoboti real namunadan olingan.
- `domain.ts` va `services/evaluation.ts` dagi izohlarda keyinchalik **alohida NestJS backend** rejalashtirilgani
  yozilgan. Amalda esa backend Next.js ichida qurilgan (`app/api/*`, `lib/server/*`). Papka nomi ham `frontend`. ❓

---

## 4. Rollar va sahifalar

Uchta rol bor (`types/domain.ts → Role`). Navigatsiya `components/shell/nav.ts` da.

### AKM (`akm`): hisobot beruvchi markaz

| Sahifa | Yo'l | Nima qiladi |
|---|---|---|
| Bosh sahifa | `/akm/dashboard` | Kutilayotgan ball, yuborilgan shakllar (masalan 2/9), hududdagi o'rin, muddatgacha kunlar, ball dinamikasi, "E'tibor talab qiladi" ro'yxati |
| Hisobotlarim | `/akm/reports`, `/akm/reports/[id]` | Joriy e'londagi shakllar. **Ish maydoni:** chapda shakllar, markazda Excel'ga o'xshash jadval, o'ngda "Nazorat paneli" (topilmalar, ball) |
| Ballarim | `/akm/scores` | Davrlar bo'yicha ballar, hudud o'rtachasi bilan solishtirish |
| Profil | `/akm/profile` | Tashkilot ma'lumotlari: direktor, manzil, ish vaqti, suratlar, ko'chma punktlar. O'zgarish **moderatsiyadan** o'tadi |
| Hudud | `/akm/region` | **Faqat viloyat AKM** uchun: o'z tumanlarining holati (faqat o'qish) |
| Bildirishnomalar | `/akm/notifications` | Qaytarildi, qabul qilindi, muddat yaqin va hokazo |

### Boshqaruvchi (`manager`): Milliy kutubxonaning mas'ul xodimi

| Sahifa | Yo'l | Nima qiladi |
|---|---|---|
| Bosh sahifa | `/manager/dashboard` | "Bugun nima qilish kerak", joriy e'lon monitoringi, issiqlik xaritasi |
| Hisobot e'lonlari | `/manager/campaigns`, `/new`, `/[id]` | 5 qadamli e'lon yaratish ustasi, monitoring, eslatma yuborish, muddatni uzaytirish, yopish |
| Kelgan hisobotlar | `/manager/inbox`, `/manager/review/[id]` | Navbat, ko'rib chiqish (oldingi davr bilan solishtirish), katakka izoh, qabul (**A**), qaytarish (**R**), ommaviy qabul, asoslashlar bo'yicha qaror |
| Statistika | `/manager/statistics` | Istalgan katak (shakl → qator → ustun) bo'yicha yig'ma jadval, davrlar dinamikasi, hududlar ulushi |
| Reyting | `/manager/rating` | AKMlar reytingi |
| Shakllar (konstruktor) | `/manager/templates`, `/[id]` | Shakl tuzilmasi (ustun va qator daraxtlari), qoidalar quruvchisi, versiyalash, e'lon qilish |
| Sozlamalar | `/manager/settings` | Ball sozlamalari: jarimalar, vaznlar, kechikish siyosati |
| Tashkilotlar | `/manager/organizations` | Reestr: yaratish, faollashtirish/arxivlash, boshqa hududga ko'chirish, profil moderatsiyasi |

### Rahbar (`leader`): Milliy kutubxona rahbariyati

| Sahifa | Yo'l | Nima qiladi |
|---|---|---|
| Respublika paneli | `/leader/dashboard` | Hisobot intizomi, sifat indeksi, KPI, anomaliyalar, dinamika, xarita |
| Solishtirish | `/leader/compare` | Hududlarni yoki davrlarni KPI bo'yicha yonma-yon solishtirish (kamida 2 ta) |
| Reyting | `/leader/rating` | Top-3 shohsupa, AKMlar va hududlar reytingi |
| Tashkilotlar | `/leader/organizations`, `/orgs/[id]`, `/regions/[id]` | Hudud sahifasi, tashkilot kartasi, hisobotlar tarixi |
| Eksport | `/leader/exports` | Rasmiy Excel ko'rinishidagi yig'ma (har shakl alohida varaq) va PDF |

**Kirish:** `/login` (login, parol, SMS kod) va `/role`. Ikki rolli foydalanuvchi uchun rol tanlash ekrani bor.

---

## 5. Asosiy tushunchalar (domen modeli)

Hammasi bitta faylda: [types/domain.ts](../types/domain.ts).

### Tashkilot (`Organization`)

- `level`: `national` / `region` / `district`. `parentId` orqali daraxt hosil bo'ladi.
- `type`: `'Milliy kutubxona' | 'Viloyat AKM' | 'Tuman AKM' | 'Shahar AKM'`.
- `profile`: to'liq nomi, direktor, telefonlar, ish vaqti, suratlar, ko'chma punktlar, aholi soni (KPI "aholi
  qamrovi" uchun kerak).
- `status`: faol yoki arxiv. AKM profilini o'zgartirsa, o'zgarish **moderatsiya so'rovi** sifatida boshqaruvchiga boradi.

### Shablon / shakl (`ReportTemplate`)

- `code`: J1, J2, … IR. `title`, `kind`, `periodicity`, `version`, `status` (`draft/published/archived`).
- `familyId` bitta shaklning barcha versiyalarini bog'laydi. E'lon shaklga **aniq versiya** bilan bog'lanadi, shuning
  uchun eski hisobotlar buzilmaydi.
- `kind`:
  - `matrix`: qatorlar × ustunlar (J1–J6).
  - `single_row`: bitta qator, ko'p ustun (J9, J10).
  - `dynamic_list`: AKM qator qo'shadi.
  - `plan_fact`: reja/fakt (IR).
- `periodicity`: `quarter` / `half_year` / `year`. **"9-oylik" yo'q** (10-bo'limga qarang).
- `columns` va `rows` **daraxt** shaklida. Masalan, "Kitob → nomda / nusxada". Daraxt munosabatlari:
  - `sum`: ota = bolalar yig'indisi.
  - `subset`: "shundan", ya'ni bolalar ≤ ota.
  - `none`.
- Ustun xossalari:
  - `valueType`: `int`, `decimal`, `pair` ("23/19" kabi juft), `text`, `url`, `date`, `enum`, `file`.
  - `computed`: formula bilan hisoblanadigan, faqat o'qish uchun.
  - `historical`: oldingi davrdan avtomatik to'ladi.
  - `measure`: `stock` (holatiga, masalan fond) yoki `flow` (davr ichida, masalan tashrif).
- `rules`: tekshiruv qoidalari (7-bo'lim). `scoring`: maksimal ball va vazn.

### Qiymat (`CellValue`): muhim qoida

| Qiymat | Ma'nosi | UI'da |
|---|---|---|
| `null` | kiritilmagan | bo'sh katak; to'liqlik qoidasi ushlaydi |
| `0` | haqiqatan nol | `0` |
| `'NA'` | tatbiq etilmaydi (sababi izohda) | `—` |

Katak manzili: `<SHAKL>:<qatorKodi>/<ustun.yo'li>`, masalan `J1:3.1.2/kitob.nusxada`. `*` barcha barglarni bildiradi.

### E'lon (`Campaign`)

- `period`: `2026-Q3`, `2026-H1`, `2026-Y`.
- `templateIds`: shakl va versiya.
- `audience`: qaysi darajalar, hududlar va tashkilotlar.
- `opensAt`, `deadline`, `reminders` (masalan muddatdan 3 va 1 kun oldin), `latePolicy`.
- `extensions`: alohida tashkilotlarga sababi bilan uzaytirilgan muddat.
- `scoringSnapshot`: e'lon qilingan paytdagi ball sozlamalari **qotiriladi**. Sozlamalar keyin o'zgarsa, faqat
  keyingi e'lonlarga ta'sir qiladi.

### Hisobot (`Submission`): bitta AKM × bitta e'lon × bitta shakl

```
not_started ──► draft ──► submitted ──► in_review ──► accepted
                  ▲                         │
                  └──── returned ◄──────────┘   (sabab + katak izohlari bilan)

e'lon yopilganda yuborilmaganlar ──► missed (0 ball)
```

Unga quyidagilar bog'langan:

- `values` (ValueGrid);
- `comments`: katak izohlari. Turlari: `akm`, `manager`, `import`, `na_reason`;
- `attachments`: fayllar;
- `justifications`: ogohlantirishlarga asoslar;
- `history`;
- `frozenScore`: yuborilgan paytdagi ball.

### Topilma (`Finding`) va asoslash (`Justification`)

- Topilma = buzilgan qoida + kataklar + jiddiylik + ball ta'siri. Ba'zilarida **avto-tuzatish** bor, masalan
  "Σ ni to'g'rilash" yoki "https:// qo'shish".
- AKM **ogohlantirishni** izoh bilan asoslaydi, boshqaruvchi qabul yoki rad qiladi. Qabul qilinsa, jarima qaytariladi.
  Asoslangandan keyin qiymat o'zgarsa, asos **eskiradi** (`stale`).

### Bildirishnomalar (`AppNotification`)

Turlari: `campaign_published`, `deadline_soon`, `deadline_missed`, `report_returned`, `report_accepted`,
`justification_decided`, `profile_approved`, `report_received` va boshqalar. Ular **faqat tizim ichida** ko'rinadi:
e-pochta, SMS yoki Telegram yo'q.

---

## 6. Hisobot shakllari: J1–J10 va IR

Yagona manba: [seed/report-templates.json](../seed/report-templates.json). Namuna Namangan viloyati AKM va
TAKMlarining 2026-yil 1-yarim yillik hisobotlaridan olingan. Shu faylning `meta.missingTemplates` maydonida
`["J7", "J8"]` deb yozilgan edi; **J7 2026-11-22 da Buxoro 2025 9-oylik hisobotining 7-ilovasidan qo'shildi**, endi faqat
`["J8"]`.

| Kod | Nomi | Turi | Davriylik | Vazn | Tarkibi (qisqa) | Buxoro 2025 faylida | Holat |
|---|---|---|---|---|---|---|---|
| **J1** | Axborot-kutubxona fondi | matrix | chorak | 15 | Umumiy fond; fan sohalari bo'yicha; tillar bo'yicha; yangi olinganlar × Kitob/Jurnal/Gazeta/Elektron/Boshqa (nomda/nusxada) | 1-ilova | ✅ mos |
| **J2** | Foydalanuvchilar | matrix | chorak | 15 | Umumiy soni, yangi a'zolar, qayta ro'yxatdan o'tganlar × yoshi va toifasi bo'yicha | 2-ilova | ✅ mos |
| **J3** | Axborot-kutubxona xizmati | matrix | chorak | 15 | Tashrif, berilgan resurslar, ma'lumot xizmati, ekskursiya, ko'rgazma, tadbirlar, KAA, hamkorlik, bibliografiya, metodik yordam × An'anaviy / Ko'chma / Masofadan | 3-ilova | ✅ mos (10-qator 2026 da yangi) |
| **J4** | Resurslarni raqamlashtirish | matrix | chorak | 10 | Elektron versiya, audio, video, QR, dasturiy ta'minotda yuritish × Kitob/Gazeta/Jurnal/Boshqa | 4-ilova | ✅ mos |
| **J5** | Ijtimoiy tarmoqlardagi faollik | matrix | chorak | 5 | Veb-sayt, ijtimoiy tarmoqlar, messenjerlar, YouTube × Havola / Postlar / Obunachilar | 5-ilova | ✅ mos |
| **J6** | Kadrlar | matrix | yarim yil | 10 | Boshqaruv, asosiy, texnik xodimlar × shtat, amaldagi, vakant, jinsi, ma'lumoti, yoshi, malaka | **yo'q** | ✅ kodda bor |
| **J7** | Moddiy-texnik baza | matrix | chorak | 5 | Balansda (AKM / boshqa tashkilot), xodimlar uchun, foydalanuvchilar uchun, holati (yaroqli/yaroqsiz) × kompyuter, printer, skaner, imkoniyati cheklanganlar uchun uskuna, boshqa texnika; stol, stul, shkaf, stelaj, boshqa mebel; internet bor/yo'q | **7-ilova** | ✅ qo'shildi (2026-11-22); Buxoro faylidagi 14 blok topilmasiz o'tadi |
| **J8** | ? | — | — | — | Hech bir hujjatda uchramadi | **yo'q** | ❓ |
| **J9** | Kitob fondi va xarid mablag'lari | single_row | chorak | 10 | Kitob fondi (kirill/lotin), yillar bo'yicha ajratilgan mablag' va sotib olingan kitoblar, prognoz | 9-ilova | ✅ deyarli mos (Buxoro'da "sotib olingan mablag'" ustuni bor, prognoz yo'q) |
| **J10** | Davriy nashrlarga obuna | single_row | yarim yil | 5 | Yillar bo'yicha gazeta/jurnal obunasi, prognoz | 10-ilova | ✅ mos |
| **IR** | Ish reja ijrosi (reja–fakt) | plan_fact | yarim yil | 15 | Tadbir, o'lchov birligi, reja, fakt, %, muddat, mexanizm, dalil | — | ✅ (Namangan namunasidan) |

**Muhim kuzatishlar:**

- Real shakllar **"ilova" yoki "jadval"** deb raqamlanadi. Kodda **J** (jadval) ishlatilgan. "1-ilova" bilan "J1"
  bir xil narsa.
- Real Excel faylda 1–7-ilova varaqlari quyidagi bloklardan iborat: **viloyat AKM bloki → "Tuman (shahar) jami"
  bloki → har bir tuman uchun alohida blok**. 9- va 10-ilova esa bitta jadval, unda har bir tashkilot bitta qator.
  Bitta fayl butun viloyatni o'z ichiga oladi. Tizimda esa har bir tashkilot o'z
  hisobotini alohida topshiradi va jamilar avtomatik hisoblanadi.
- Shakllar **yildan yilga o'zgaradi**: J3 dagi 9.2.x qatorlari 2025 va 2026 da boshqacha nomlangan, 10-qator yangi
  qo'shilgan, J9 ustunlari farq qiladi. Shuning uchun konstruktordagi versiyalash juda zarur.

---

## 7. Tekshiruv dvigateli

Joylashuvi: [lib/validation/](../lib/validation/). Bu sof TypeScript, React'ga bog'liq emas va testlar bilan yopilgan.

### Qanday ishlaydi

1. Shablon **modelga** aylanadi (`model.ts`): qator va ustun indekslari, hisoblanadigan kataklar.
2. Daraxtdan **avtomatik qoidalar** quriladi (`autoRules.ts`): `sum` munosabati uchun `tree_sum`, `subset` uchun
   `tree_subset`. Ularni o'chirib bo'lmaydi, lekin boshqaruvchi jarima va jiddiyligini o'zgartira oladi.
3. Shablondagi qoidalar va global qoidalar qo'shiladi.
4. Katak o'zgarganda ~150 ms kutiladi (debounce), keyin **faqat shu katakka tegishli qoidalar** qayta hisoblanadi.
   Inkremental hisob ~1–5 ms davom etadi.
5. Natija: topilmalar ro'yxati → ball (8-bo'lim).

### Qoida turlari (19 ta)

| Guruh | Turlar | Misol |
|---|---|---|
| Daraxtdan avtomatik | `tree_sum`, `tree_subset` | "Jami = bolalar yig'indisi", "shundan ≤ ota" |
| Qator/ustun | `row_equals`, `row_sum`, `row_compare`, `col_equals`, `col_sum`, `col_compare` | J1: "Umumiy fond = Fan sohalari bo'yicha = Tillar bo'yicha" |
| Jadvallararo | `cross_table` | J1 dagi fond J9 dagi fondga mos kelishi |
| Davrlararo | `period_cumulative`, `period_change`, `period_unchanged` | Keskin o'zgarish (±%), "yillar davomida o'zgarmagan" |
| Shartli | `conditional_required` | "Agar X > 0 bo'lsa, Y to'ldirilishi shart" |
| Juft qiymat | `pair_compare` | "a/b" juftida a ≤ b |
| Tur va format | `value_type`, `format` (`url`, `no_composite`, `email`) | Havola `https://` bilan; "23/19" kabi aralash matn taqiqlangan |
| Global | `required`, `non_negative`, `computed_mismatch`, `not_empty`, `min_fill` | Majburiy katak; manfiy son; hisoblangan qiymat importdagidan farq qiladi; shakl umuman bo'sh; juda kam to'ldirilgan |

### Jiddiylik darajalari

| Daraja | Ball | Ta'siri |
|---|---|---|
| `block` (bloklovchi) | 0 | **Yuborishni to'xtatadi** |
| `error` (xato) | −5 | |
| `warning` (ogohlantirish) | −2 | Izoh bilan **asoslash** mumkin |
| `info` (ma'lumot) | 0 | Faqat xabar |

### Bo'sh qiymatlar bilan ishlash (README'dan)

- Solishtirish qoidasida operand bo'sh yoki `NA` bo'lsa, qoida ishlamaydi.
- Guruh ichida (`toifa.*`, daraxt bolalari) bo'sh kataklar 0 deb olinadi.
- `conditional_required` faqat barg qatorlarga qo'llanadi.

### Qo'shimcha

- **Piramida** (`pyramid.ts`): qatorlar daraxtini ko'rsatadi. Har bir ota qator uchun ✓ yoki ⚠ va farq beriladi
  (ota = bolalar yig'indisi).
- **Formula tili** (`expr.ts`): konstruktordagi hisoblanadigan ustunlar uchun.
- **Tekshirilgan:** `seed/expected-findings.json` bilan J1–J10 bo'yicha topilmalar va ballar **aynan** mos keladi.

---

## 8. Ball tizimi

Joylashuvi: [lib/scoring/index.ts](../lib/scoring/index.ts). Sozlamalar `seed` → `scoring` da, UI'da
`/manager/settings` sahifasida.

### Shakl bali

```
shakl bali = 100
           − Σ min(qoida bo'yicha ayirmalar, 15)       ← bitta qoida 15 balldan ko'p olmaydi
           − min(bo'sh majburiy kataklar × 1, 10)
```

Qabul qilingan asoslash ogohlantirish jarimasini qaytaradi.

### E'lon (yakuniy) bali

```
e'lon bali = Σ(shakl bali × vazn) / Σ vazn
           − kechikish (kuniga 2, ko'pi bilan 20)
           − qaytarilganlik (5, bir marta)
```

- **Shakllar vazni:** J1 15 · J2 15 · J3 15 · J4 10 · J5 5 · J6 10 · J9 10 · J10 5 · IR 15.
- Kechikish birinchi yuborilgan sanadan, Toshkent vaqti bo'yicha kalendar kunlarida hisoblanadi.
- Shakl yuborilganda bali qotiriladi (`frozenScore`). Keyingi tahrirlar unga ta'sir qilmaydi.
- E'lon ochiq ekan, boshlanmagan shakllar e'lon baliga kirmaydi. E'lon yopilganda ular `missed` (0 ball) bo'ladi.

### Sifat indeksi

```
sifat indeksi = 0.3 × to'liqlik% + 0.5 × muvofiqlik (ball) + 0.2 × o'z vaqtida%
```

Ball rangi: `good` / `mid` / `bad` (`scoreTone`).

**IR bo'yicha farq:** fixture IR'ga 100 ball beradi, lekin dvigatel namunada haqiqiy xatolarni topadi. Masalan, reja
2 600, fakt 11 663, va "Dalil" ustuni yo'q. Shuning uchun dvigatel IR'ga **84** beradi. Muallif fixture'ga moslab
qoidalarni buzmagan. ❓ Qaysi biri to'g'ri ekanini mijoz tasdiqlashi kerak.

---

## 9. KPI ko'rsatkichlari

Joylashuvi: [lib/kpi/index.ts](../lib/kpi/index.ts). Barcha formulalar bitta joyda (`KPIS`). Kodda havola qilingan
"11-bo'lim" batafsil TZ'ning bo'limi.

| Kod | Nomi | Formula |
|---|---|---|
| `fund` | Umumiy fond | J1:1/jami.nusxada |
| `users` | Foydalanuvchilar | J2:1/jami |
| `visits` | Tashriflar | J3:1/jami |
| `loans` | Berilgan resurslar | J3:2/jami |
| `pages` | Raqamlashtirilgan sahifalar | Σ J4:1.2 |
| `digitized` | Raqamlashtirilgan nashrlar | Σ J4:1.1 |
| `events` | Tadbirlar | J3:6/jami |
| `staff` | Xodimlar | J6:T/amaldagi |
| `visits_per_user` | Bir foydalanuvchiga tashrif | tashrif ÷ foydalanuvchi |
| `turnover` | Fond aylanishi | berilgan resurs ÷ fond |
| `renewal` | Fond yangilanishi, % | yangi olingan ÷ fond |
| `remote_share` | Masofaviy xizmat ulushi, % | J3:2 masofadan ÷ jami |
| `online_share` | Onlayn a'zolik ulushi, % | J2:1.3 ÷ J2:1 |
| `vacancy` | Vakansiya darajasi, % (past = yaxshi) | vakant ÷ shtat |
| `specialists` | Sohaviy kadrlar ulushi, % | AK ma'lumotli ÷ jami |
| `coverage` | Aholi qamrovi, % | foydalanuvchi ÷ aholi (profildan) |
| `subscriptions` | Obuna dinamikasi, % | J10 joriy yil ÷ o'tgan yil − 1 (faqat yil oxirida) |
| `social` | Ijtimoiy tarmoq auditoriyasi | Σ J5 obunachilar |
| `discipline` | Hisobot intizomi, % | o'z vaqtida ÷ kutilgan |
| `quality` | O'rtacha sifat indeksi | 8-bo'limdagi formula |

Bu ro'yxat konsepsiya hujjatidagi ko'rsatkichlar bilan to'liq mos keladi: aholi qamrovi, fond aylanishi,
raqamlashtirish, vakansiya, sohaviy kadrlar, obuna dinamikasi, hisobot intizomi.

---

## 10. Yig'ish: viloyat, respublika, davrlar

Joylashuvi: [lib/aggregation/index.ts](../lib/aggregation/index.ts).

- **Tashkiliy yig'ish:** viloyat va respublika jamilari **faqat qabul qilingan** hisobotlardan avtomatik hisoblanadi.
  Drill-down ishlaydi: respublika → hudud → tashkilot → hisobot.
- **Davrlarni birlashtirish** (`combinePeriods`): bir nechta chorakdan yig'ma davr (H1, Y) tuziladi.
  - `flow` ko'rsatkichlar (tashrif, tadbir, yangi a'zo) **yig'iladi**.
  - `stock` ko'rsatkichlar (fond, xodim, obunachi) uchun **oxirgi chorak** olinadi.
- **"9-oylik" muammosi:** real hisobotlar yig'ma, ya'ni yanvar–sentyabr bo'ladi. Kodda bunday davr kaliti yo'q:
  `PeriodKey` faqat `Q1–Q4`, `H1–H2` va `Y` ni qabul qiladi. Lekin `combinePeriods` mexanizmi Q1+Q2+Q3 ni yig'a oladi,
  shuning uchun "9-oylik"ni **choraklardan avtomatik hosil qilish** oson. Yoki uni alohida topshiriladigan davr qilish
  kerak. ❓ Mijoz qaror qilishi kerak.

---

## 11. Boshqa funksiyalar

| Funksiya | Holat | Qayerda |
|---|---|---|
| Excel'ga o'xshash jadval: Enter/Tab/strelkalar, Ctrl+V (Excel'dan), Ctrl+Z, o'ng tugma menyusi | ✅ | `components/grid/` |
| Avtosaqlash ("Saqlanmoqda… → Saqlandi") | ✅ | |
| Oldingi davr qiymati tooltip'da va ko'rib chiqishda (+ o'zgarish %) | ✅ | |
| Excel'dan import (rasmiy shakl) | ✅ | `components/report/dialogs.tsx → ExcelImportDialog`, `lib/excel/` |
| Rasmiy Excel eksport (sarlavhalar, T/r, A-B-D harflari) | ✅ | `lib/excel/report.ts` |
| PDF eksport | ✅ | `/leader/exports` |
| Word eksport | ❌ | Konsepsiyada talab qilingan |
| Yuborish ustasi: Tekshiruv → E-IMZO → Yuborish | ⚠️ E-IMZO mock | |
| Katakka izoh, sabab bilan qaytarish, izoh chiplari | ✅ | |
| Fayl biriktirish (IR dalillari, butun hisobotga) | ⚠️ | Fayllar faqat brauzer IndexedDB'sida saqlanadi, boshqa foydalanuvchi ocha olmaydi |
| Ommaviy qabul (toza hisobotlar) | ✅ | `reviewApi.bulkAccept` |
| Muddat eslatmalari, uzaytirish, e'lonni yopish | ✅ | `campaignsApi.remind/extend/close` |
| Konstruktor: ustun/qator daraxti, drag-and-drop, qoida quruvchisi (operandni jadvaldan bosib tanlash), versiyalar farqi | ✅ | `components/constructor/` |
| Xarita (viloyatlar chegarasi, geoBoundaries CC BY 4.0) | ✅ | `public/geo/uz-regions.json` |
| Issiqlik xaritasi (boshqaruvchi), anomaliyalar (rahbar) | ✅ | `/manager/dashboard`, `/leader/dashboard` |
| Tezkor o'tish (⌘K) | ✅ | `cmdk` |
| Tillar: o'zbek lotin (asosiy), kirill (avtomatik transliteratsiya), rus | ⚠️ | Hozircha faqat navigatsiya va umumiy elementlar tarjima qilingan, sahifa matnlari lotinda |
| Ekran o'lchamlari: 1280 va 768 px | ✅ | Telefon uchun alohida moslashuv tekshirilmagan |
| Demo persona almashtirgich (Alt+1…4), demo ma'lumotni tiklash | ✅ | `NEXT_PUBLIC_DEMO=0` bo'lsa yashirin |

---

## 12. Texnik arxitektura

### Stek

- **Next.js 16.3.8.** Bu odatdagi Next emas: muhim o'zgarishlar bor. Masalan, `middleware.ts` o'rniga `proxy.ts`
  ishlatiladi. Yangi kod yozishdan oldin `node_modules/next/dist/docs/` ni o'qing ([AGENTS.md](../AGENTS.md)).
- React 19, TypeScript, Tailwind 4, shadcn/Radix UI, Recharts, lucide, sonner (toast).
- zustand (do'kon), react-hook-form + zod, dnd-kit (konstruktor), cmdk, date-fns (+ Toshkent vaqt zonasi).
- **xlsx (SheetJS 0.20.3)**: Excel import/eksport.
- **Drizzle ORM** + **Neon Postgres** (production) yoki **PGlite** (lokal / test).
- **Vitest**: testlar.

### Papkalar

```
seed/                 report-templates.json (shakllar, ball, ierarxiya — yagona manba), expected-findings.json
types/                domain.ts — butun domen modeli
lib/validation/       tekshiruv dvigateli (model, refs, expr, resolve, autoRules, rules/*, engine, pyramid)
lib/scoring/          ball formulalari
lib/kpi/              KPI formulalari
lib/aggregation/      tashkiliy va davriy yig'ish
lib/excel/            rasmiy shakl eksporti/importi
lib/i18n/             tarjimalar
lib/seed/             seed JSON → shablonlar va namunalar
lib/server/           backend: baza, sxema, ruxsatlar (policy.ts), sessiyalar, audit, migratsiyalar
services/             UI uchun yagona kirish nuqtasi:
  api.ts              barcha amallar (reportsApi, reviewApi, campaignsApi, templatesApi, orgsApi, settingsApi,
                      notificationsApi)
  dbStore.ts/store.ts do'kon (React'siz yadro + useDb hook)
  sync.ts, overlay.ts server bilan sinxronlash
  visibility.ts       kim nimani ko'radi (server ham, brauzer ham)
  evaluation.ts       baholash
  analytics.ts, stats.ts, campaignStats.ts, regionResults.ts — tahlil
  mock/               deterministik soxta dunyo (geo, people, values, world)
app/(auth)            login, role
app/akm|manager|leader  rollar sahifalari
app/api/              health, commands, sync, auth/*, audit, akm/results, admin/reset-demo
components/           grid, constructor, validation (FindingsPanel, PyramidView, ScoreGauge), report, shell
proxy.ts              /akm, /manager, /leader himoyasi (cookie yo'q → /login)
```

**Qoida:** UI faqat `services/` orqali ishlaydi va to'g'ridan-to'g'ri bazaga yoki `lib/server` ga murojaat qilmaydi.

### Ikki rejim

| | Lokal (mustaqil demo) | Server |
|---|---|---|
| Qachon | standart holat | `AKM_BACKEND=1` |
| Ma'lumot | brauzer: localStorage + IndexedDB | Postgres (Neon) yoki PGlite |
| Kim ko'radi | har bir brauzerda o'z nusxasi | hammaga umumiy |
| Sessiya | mijozda | httpOnly cookie `akm_session`, 8 soat / 30 daqiqa faoliyatsizlik |

### Server rejimidagi oqim

```
UI ─► services/api.ts (amal darhol brauzerda bajariladi — optimistik)
   └► POST /api/commands { name, args, seed, baseVersion }
         ├ sessiya va rol tekshiruvi, Origin tekshiruvi
         ├ policy.ts — ruxsat; zod — argumentlar
         ├ o'sha api.ts funksiyasi serverda, navbat bilan (mutex) bajariladi
         ├ farq bitta SQL'da yoziladi: version+1 + yozuvlar + audit_log
         └ javob: { ok, version, changes }
UI ◄─ GET /api/sync?since=<versiya>  (har ~20 s, fon oynada ~60 s)
```

- Id'lar `seed` dan hosil qilinadi, shuning uchun mijoz va server bir xil id oladi. Takror kelgan amal ikkinchi marta
  bajarilmaydi.
- To'qnashuv bo'lsa 3 marta qayta urinadi, keyin `409` qaytaradi.
- Bazadagi jadvallar: `records` (asos dunyo ustidagi o'zgarishlar), `meta` (versiya, epoch), `audit_log`, `sessions`.
- Asos dunyo `meta.epoch` sanasidan deterministik quriladi. Bazada faqat o'zgargan yozuvlar saqlanadi.

### Kim nimani ko'radi (qisqa)

- **Tuman AKM:** faqat o'z hisobotlari.
- **Viloyat AKM:** o'zi va o'z tumanlari, faqat o'qish uchun.
- **Boshqaruvchi va rahbar:** hammasi.
- Boshqa tashkilotlarning shaxsiy ma'lumotlari (direktor, telefon) yashiriladi.
- Audit jurnalini faqat boshqaruvchi ko'radi.

To'liq jadval: [backend.md](backend.md).

### Ruxsatlar (qisqa)

- **AKM:** o'z hisobotlarini to'ldirish, izoh, fayl, asoslash, yuborish; o'z profilini o'zgartirish (moderatsiya orqali).
- **Boshqaruvchi:** ko'rib chiqish, e'lonlar, shakllar, sozlamalar, tashkilotlar, moderatsiya.
- **Rahbar:** faqat o'qish va eksport.

---

## 13. Ishga tushirish va demo

```bash
npm install
```

```bash
npm run dev
```

```bash
npm test
```

```bash
npm run typecheck
```

Demo foydalanuvchilar. Parol istalgan 4+ belgi, SMS kod `123456`.

| Login | Kim |
|---|---|
| `rahbar` | Rahbar |
| `boshqaruvchi` | Boshqaruvchi |
| `namangan` | Namangan viloyat AKM (real namuna ma'lumotlari) |
| `kosonsoy` | Kosonsoy tuman AKM (demo "asosiy qahramon") |
| `admin` | Boshqaruvchi + Rahbar (rol tanlash) |

Yuqori paneldagi **"Demo · …"** tugmasi personalarni almashtiradi (Alt+1…4) va demo ma'lumotni tiklaydi.
10 daqiqalik taqdimot ssenariysi: [demo-script.md](demo-script.md).

Server rejimini lokal sinash: `AKM_BACKEND=1 AKM_PGLITE=memory`. Muhit o'zgaruvchilari [backend.md](backend.md) da.

---

## 14. Mijoz hujjatlari va ulardan nima bilib oldik

Hujjatlar repo ichida emas, mijozdan alohida olingan.

| Hujjat | Nima | Asosiy xulosa |
|---|---|---|
| **AKM_MONITORING_malumotnoma_3_varaq.docx** | 3 betlik konsepsiya (ancha oldin yozilgan) | Maqsad, 10 ta modul, 6 qadamli tasdiqlash jarayoni, KPI ro'yxati, texnik talablar, 5 bosqichli joriy etish rejasi. 15-bo'limga qarang |
| **Buxoro viloyat, tuman (shahar) AKMlar 2025 yil 9-oylik hisobot.xlsx** | Bitta viloyatning **real hisoboti**. Varaqlar: 1, 2, 3, 4, 5, 7, 9, 10-ilova | Seed shakllarining realga mosligi tasdiqlandi. **J7 tuzilmasi** shu yerda. 6- va 8-ilova yo'q |
| **Xuddi shu nomdagi .pdf** | Qo'shimcha xat va muhrlangan, imzolangan skanlar | Hisobot **ijro.gov.uz orqali ERI bilan** yuboriladi. E-IMZO talabi va integratsiya nuqtasi tasdiqlandi |
| **Ilova.docx** | Hisobot yig'ilishidan keyingi **chora-tadbirlar rejasi**, viloyatlar bo'yicha ~55 band | "Monitoring topshiriqlari" moduli uchun **tayyor real namuna** |
| **Navoiy yangi binosi bo'yicha BAYONI.docx** | Zoom yig'ilishi bayonnomasi | Qarorlar, ijrochilar, muddatlar ("3 kun muddatda…"). Topshiriqlarning yana bir manbai. "Joyida o'rganish" va dalolatnoma bilan bog'liq |

### Buxoro hisobotidagi real ma'lumot holatlari (tizim nimani ushlashi kerak)

- **Arifmetika to'g'ri:** J1 ning 14 ta blokida "Umumiy = Fan sohalari = Tillar" va "4 = 4.1 + 4.2 + 4.3" bajariladi.
  Ehtimol Excel formulalari bilan hisoblangan.
- **Rasmiy shaklning o'zida xato bor:** "boshqa tillar" qatorining kodi `3.3.3` o'rniga `3.4.3` deb yozilgan, 14 ta
  blokning hammasida. Kodda `3.3.3` deb to'g'rilangan. Excel import buni hisobga olishi kerak.
- **10-ilovada "23/19" kabi matnli kataklar:** bitta katakda ikkita son (gazeta/jurnal). Kodda `no_composite`
  qoidasi va `pair` turi aynan shu holat uchun qilingan.
- **7-ilovada ustunlar siljigan:** tuman blokida "Internet mavjud" ustunida `80` turibdi. Bu tipik kiritish xatosi.
- **9-ilovada kasr artefaktlari:** jamilarda float yaxlitlash qoldiqlari bor.
- **Tashkilotlar ro'yxati:** real Buxoro'da **"Kogon shahar AKM"** bor, mock'da esa "Buxoro shahri" turibdi.
  Mock'dagi 189 ta tuman ro'yxati to'qima.

### Ilova.docx: topshiriq namunasi

Har bir band quyidagi maydonlardan iborat:

**Hudud → Aniqlangan kamchilik → Bartaraf etish mexanizmi → Kutilayotgan natija → Muddat → Mas'ul ijrochilar**

Kamchiliklarning katta qismi **to'g'ridan-to'g'ri hisobot ma'lumotidan** kelib chiqqan. Bularni tizimdagi qoidalar
yuborish paytidayoq ushlay oladi:

| Real kamchilik (umumlashtirilgan) | Tizimdagi mos qoida |
|---|---|
| 1- va 4-ilova o'rtasida nomuvofiqlik | `cross_table` |
| Ko'rsatkich yillar davomida 0 yoki o'zgarmagan | `period_unchanged` |
| Mantiqsiz katta qiymat (masalan jurnal nomlari soni) | `period_change`, `row_compare` |
| Ko'rsatkichlar keskin pasaygan | `period_change` |

Xulosa: **topshiriqlar moduli topilmalardan topshiriq yaratishi** mumkin. Bu ikki yarim jarayonni bog'laydi.

---

## 15. Konsepsiya va kod: nima qilingan, nima qolgan

### 10 ta modul (konsepsiya 4-bo'limi)

| Modul | Holat | Izoh |
|---|---|---|
| Tashkilotlar reestri | ✅ | Ierarxiya, profil, moderatsiya, arxiv, ko'chirish. **Real ro'yxat yo'q** (mock) |
| Hisobot konstruktori | ✅ | Kodsiz shakl, qoida va versiya. J7 qo'shildi, **J8 qo'shilmagan** |
| Ma'lumot kiritish | ✅ / ⚠️ | Avtosaqlash, oldingi davr, Excel import, izoh. Fayllar serverda emas |
| Avtomatik tekshiruv | ✅ | Arifmetik, mantiqiy, davrlararo, jadvallararo, to'liqlik, format, muddat |
| Tasdiqlash marshruti | ⚠️ | Faqat **1 bosqich**: AKM → Milliy kutubxona boshqaruvchisi. Konsepsiyada: operator → markaz direktori → hududiy koordinator → Milliy kutubxona |
| Tahliliy panel | ✅ | KPI, reyting, xarita, dinamika, issiqlik xaritasi, anomaliyalar |
| Monitoring topshiriqlari | ❌ | Ilova.docx — tayyor namuna |
| Joyida o'rganish | ❌ | Chek-list, foto, geolokatsiya, dalolatnoma |
| Hisobot va xabarnoma | ⚠️ | Excel ✅, PDF ✅, Word ❌. Xabarlar faqat tizim ichida |
| Ma'muriy boshqaruv | ⚠️ | Ball sozlamalari ✅, audit ✅ (server rejimida). **Foydalanuvchilarni boshqarish ❌** (demo foydalanuvchilar kodda), zaxira nusxa ❌ |

### Texnik talablar (konsepsiya 7-bo'limi)

| Talab | Holat |
|---|---|
| Markazlashgan baza, modulli veb | ✅ server rejimi bor, lekin jonli sayt lokal demo rejimida |
| Kompyuter, planshet, mobil brauzer | ⚠️ 1280 va 768 px tekshirilgan, telefon tekshirilmagan |
| Kirill, lotin, rus | ⚠️ asosan navigatsiya |
| RBAC, 2FA, shifrlangan aloqa | ⚠️ RBAC ✅, 2FA mock (`123456`), HTTPS Vercel'da |
| Audit jurnali | ✅ amallar darajasida (server rejimi). Qiymat tarixi uchun joy bor (`history`) |
| Zaxira nusxa, fayllarni xavfsizlik tekshiruvi | ❌ |

### Joriy etish bosqichlari (konsepsiya 8-bo'limi)

1. Talablarni detallashtirish → **qisman.** Batafsil TZ bor (kodda "7/11/18-bo'lim"), lekin bizda yo'q.
2. Modullarni ishlab chiqish → **hozir shu yerdamiz.** Asosiy yarmi tayyor.
3. Pilot: Qoraqalpog'iston, bitta viloyat va Toshkent shahri → hali yo'q.
4. Respublika bo'yicha joriy etish, tarixiy ma'lumotni ko'chirish, o'qitish → hali yo'q.
5. SIGLA bilan almashinuv va AI tahlil → README'da 2-bosqichga qoldirilgan.

---

## 16. Bo'shliqlar va tavsiya etiladigan keyingi ishlar

Ustuvorlik bo'yicha, mening fikrimcha. Yakuniy tartibni mijoz bilan kelishish kerak.

| # | Ish | Nega | Hajm |
|---|---|---|---|
| 1 | **Mijoz bilan aniqlashtirish:** TZ, J8, tasdiqlash zanjiri, 9-oylik davr | Quyidagi ishlarning ko'pi shunga bog'liq | — |
| 2 | ~~J7 shaklini seed'ga qo'shish~~ | ✅ 2026-11-22 da qo'shildi | — |
| 3 | **Real tashkilotlar ro'yxati** (203 ta: nomi, darajasi, ota tashkiloti) | Pilotsiz ham kerak; mock to'qima | kichik-o'rta |
| 4 | **Yig'ma "9-oylik" davr** | Real hisobotlar shunday. `combinePeriods` bor, `PeriodKey` va UI'ni kengaytirish kerak | o'rta |
| 5 | **Ko'p bosqichli tasdiqlash** (direktor → viloyat koordinator → MK) | Real jarayonda viloyat tumanlarni yig'ib imzolaydi | katta |
| 6 | **Fayllarni serverda saqlash** (masalan Vercel Blob yoki S3) | Hozir dalillar boshqa foydalanuvchiga ko'rinmaydi | o'rta |
| 7 | **Monitoring topshiriqlari moduli** (Ilova.docx bo'yicha) | Real jarayonning yo'q yarmi. Topilmadan va bayonnomadan topshiriq; ijro dalili, nazorat natijasi | katta |
| 8 | **Haqiqiy autentifikatsiya** (OneID / E-IMZO) va foydalanuvchilarni boshqarish | Production uchun majburiy | katta |
| 9 | **Tarixiy ma'lumotni import qilish** (viloyat bloklari formatidagi Excel'dan) | Davrlararo qoidalar va dinamika o'tgan davrlarsiz ishlamaydi | o'rta |
| 10 | Word eksport, e-pochta/Telegram xabarnomalari | Konsepsiyada bor | o'rta |
| 11 | Joyida o'rganish moduli | Konsepsiyada bor | katta |
| 12 | ijro.gov.uz, SIGLA integratsiyasi, AI tahlil | Keyingi bosqich | katta |

---

## 17. Ochiq savollar (mijozga)

1. **J8** qaysi shakl? 6-ilova (kadrlar) va 8-ilovaning real Excel namunasi kerak.
2. **Batafsil TZ** qayerda? Kodda "7-bo'lim" (sifat indeksi), "11-bo'lim" (KPI) va "18-bo'lim" (2-bosqich) deb havola
   qilingan hujjat bizda yo'q.
3. **Tasdiqlash zanjiri** qanday bo'ladi? Tuman AKM → viloyat AKM → Milliy kutubxona? Har bir AKM ichida
   operator → direktor bosqichi ham kerakmi?
4. **"9-oylik" va yillik** hisobotlar choraklardan avtomatik yig'iladimi yoki alohida topshiriladimi?
5. **ijro.gov.uz** bilan integratsiya kerakmi yoki tizim uning o'rnini bosadimi?
6. **203 ta tashkilotning real ro'yxati** (nomlari, rahbarlari, manzillari, aholi soni) bormi?
7. **IR bali:** fixture 100 beradi, dvigatel namunada haqiqiy xatolarni topib 84 beradi. Qaysi biri to'g'ri?
8. **Topshiriqlar moduli** keyingi ustuvor ishmi? Ilova.docx formatini namuna sifatida olsak bo'ladimi?
9. **Bu prototipmi yoki production'ga chiqadimi?** Production bo'lsa, qayerda joylashadi? Vercel va Neon xorijiy
   xizmatlar. Davlat tashkiloti va shaxsiy ma'lumotlar uchun serverlar O'zbekistonda bo'lishi talab qilinishi mumkin.
10. **Backend:** izohlarda alohida **NestJS** backend rejalashtirilgan, amalda esa Next.js ichida qurilgan. Qaysi
    yo'ldan boriladi?
11. **Shakllar o'zgarishi:** har yili shakllar biroz o'zgaradi. Yangi versiyani kim e'lon qiladi va eski davrlar bilan
    solishtirish qanday bo'ladi?
12. **Pilot** qachon va qaysi hududlarda o'tkaziladi? Konsepsiyada Qoraqalpog'iston, bitta viloyat va Toshkent shahri
    deyilgan.

---

## 18. Lug'at

| Atama | Ma'nosi |
|---|---|
| **AKM** | Axborot-kutubxona markazi (viloyat yoki tuman/shahar) |
| **TAKM** | Tuman (shahar) axborot-kutubxona markazi |
| **MK** | O'zbekiston Milliy kutubxonasi: tizim egasi, boshqaruvchi va rahbar shu yerdan |
| **Ilova / Jadval / J** | Rasmiy hisobot shakli. "1-ilova" = "Jadval-1" = J1 |
| **IR** | Ish reja ijrosi: yillik reja va fakt |
| **E'lon (campaign)** | Ma'lum davr uchun hisobot topshirish chaqiruvi |
| **Hisobot (submission)** | Bitta AKMning bitta e'londagi bitta shakli |
| **Topilma (finding)** | Tekshiruv qoidasi buzilgani haqidagi yozuv |
| **Asoslash (justification)** | AKMning ogohlantirishga izohi; boshqaruvchi qabul qilsa jarima qaytariladi |
| **Qaytarish** | Boshqaruvchi hisobotni sabab bilan AKMga qaytaradi (−5 ball) |
| **stock / flow** | Holatiga ko'rsatkich (fond) / davr ichidagi ko'rsatkich (tashrif) |
| **NA, "—"** | Tatbiq etilmaydi |
| **9-oylik** | Yanvar–sentyabr yig'ma hisobot |
| **ERI / E-IMZO** | Elektron raqamli imzo |
| **OneID** | Davlat yagona identifikatsiya tizimi |
| **ijro.gov.uz** | Davlat ijro intizomi tizimi; hisobotlar hozir shu orqali xat sifatida yuboriladi |
| **SIGLA** | Kutubxona axborot tizimi (5-bosqichda integratsiya rejalashtirilgan) ❓ |
| **Chora-tadbirlar rejasi** | Kamchiliklar bo'yicha topshiriqlar ro'yxati (Ilova.docx) |
| **Bayon (bayonnoma)** | Yig'ilish qarorlari yozuvi |
| **Dalolatnoma** | Joyida o'rganish natijasi bo'yicha rasmiy hujjat |

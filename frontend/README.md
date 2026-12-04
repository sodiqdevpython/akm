# AKM MONITORING — prototip (v1)

O'zbekiston Milliy kutubxonasi hududiy axborot-kutubxona markazlaridan (AKM) davriy hisobotlarni
elektron yig'ish, avtomatik tekshirish, ball bilan baholash va umumlashtirish tizimi prototipi.

Frontend + mock ma'lumotlar. Tekshiruv va ball dvigateli — haqiqiy, sof TypeScript, testlar bilan.

## Ishga tushirish

```bash
npm install
npm run dev        # http://localhost:3000
npm test           # Vitest: dvigatel, ball, KPI, mock generator
npm run typecheck
npm run build
```

Demo foydalanuvchilar (parol — istalgan 4+ belgi, SMS kod — `123456`; yoki OneID/E-IMZO mock tugmalari):

| Login | Kim | Rol |
|---|---|---|
| `rahbar` | Milliy kutubxona rahbariyati | Rahbar |
| `boshqaruvchi` | Mas'ul xodim | Boshqaruvchi |
| `namangan` | Nodirabegim nomidagi Namangan viloyati AKM (seed'dagi real ma'lumotlar) | AKM (viloyat) |
| `kosonsoy` | Kosonsoy tuman AKM | AKM (tuman) |
| `admin` | Boshqaruvchi + Rahbar | rol tanlash ekrani |

Yuqori paneldagi **«Demo · …»** tugmasi (taqdimot rejimi) — 4 ta demo personaga bir bosishda o'tish (joriy hisobot
o'sha rolda ochiladi; **Alt+1…4**) va **«Demo ma'lumotni tiklash»** (localStorage/IndexedDB tozalanadi, persona saqlanadi).
`NEXT_PUBLIC_DEMO=0` bo'lsa yashirin. Taqdimot ssenariysi: [docs/demo-script.md](docs/demo-script.md).

## Tuzilma

```
seed/                      report-templates.json (yagona manba), expected-findings.json
types/                     domen modeli
lib/validation/            tekshiruv dvigateli: refs, model, expr (formula tili), resolve (hisoblanadigan
                           kataklar), rules/* (19 qoida turi), autoRules (daraxtdan Σ/⊂), engine (+ inkremental
                           validator, qoida→katak indeksi), pyramid, describe
lib/scoring/               shablon bali, vaznli ball, kechikish/qaytarish, sifat indeksi
lib/kpi/                   11-bo'lim KPI formulalari (bitta joyda)
lib/aggregation/           tashkiliy piramida: yig'ish, choraklardan yig'ma davr
lib/excel/                 rasmiy shakl eksporti (sarlavhalar, T/r, A-B-D) va importi
lib/seed/                  seed JSON → shablonlar, namunalar (IR eski formatdan import)
services/                  amallar (api.ts), do'kon (dbStore.ts — React'siz yadro, store.ts — useDb), sinxronlash
                           (sync.ts, overlay.ts), kirish (auth.ts), baholash, analitika,
                           mock/ (deterministik dunyo: 14 hudud, 189 tuman, e'lonlar tarixi, qiymatlar generatori)
lib/server/                backend: baza (Drizzle: Neon / PGlite), sxema, amallar, ruxsatlar, sessiyalar, audit
app/api/                   health, commands, sync, auth/*, audit · proxy.ts — himoyalangan bo'limlar
components/grid/           ReportGrid + useReportEditor
components/constructor/    StructureTree, PropertiesPanel, RulesTab (RuleBuilder), tabs
components/validation/     FindingsPanel, PyramidView, ScoreGauge
app/(auth) · app/akm · app/manager · app/leader
```

Serverga o'rnatish (Docker, `Dockerfile` — standalone build): [../deploy/DEPLOY.md](../deploy/DEPLOY.md).

UI faqat `services/` orqali ishlaydi. Backend (server — haqiqat manbai, sessiyalar, RBAC, audit) va ikki rejim
(server / lokal) — [docs/backend.md](docs/backend.md).

## Qabul mezonlari bo'yicha holat

1. Seed'dagi 10 shablon (J1–J7, J9, J10, IR; J7 — 2026-11-22 da Buxoro 7-ilovasidan) import qilinadi, grid'da guruhlangan sarlavhalar, qator kodlari, «shundan» qatorlari — ✓
2. `lib/validation` testlari `expected-findings.json` bilan J1–J10 bo'yicha **aynan** mos (ballar va topilmalar) — ✓
   (IR bo'yicha izohni pastda qarang)
3. Katak o'zgarganda tekshiruv 150 ms debounce + ~1–5 ms inkremental hisob; bloklovchi xato bo'lsa «Yuborish» o'chiq — ✓
4. Konstruktorda yangi shakl → e'lon → e'londa tanlash → AKM to'ldiradi → qabul → statistikada — ✓ (brauzerda sinaldi)
5. Ogohlantirishni asoslash → boshqaruvchi qabul qiladi → ball qayta hisoblanadi — ✓ (test + UI)
6. Viloyat va respublika jamilari qabul qilingan hisobotlardan avtomatik, drill-down — ✓
7. Rasmiy Excel formatida eksport — ✓
8. Bo'sh / 0 / «—» UI va ma'lumotda farqlanadi (`null` / `0` / `'NA'`) — ✓
9. Bo'sh, yuklanish (skeleton), xato holatlari; 1280/768 px — ✓

## Muhim qarorlar va farqlar

- **IR (ish reja ijrosi) va fixture.** `expected-findings.json` IR uchun 100 ball va umumiy 92.6 beradi, lekin IR
  qoidalari namunada haqiqiy holatlarni topadi: 20.2 «Qayta a'zolari» — reja 2 600, fakt 11 663 (IR-R03), va
  namunada «Dalil» ustuni yo'q (IR-R02). Dvigatel IR'ga **84** beradi (Nodirabegim umumiy bali ≈ 90.2).
  Qoidalarni fixture'ga moslab buzmadim; testlarda J1–J10 aynan tekshiriladi, 92.6 esa vaznli ball formulasi
  sifatida tasdiqlanadi, IR alohida hujjatlashtirilgan (`lib/validation/engine.test.ts`).
- **Bo'sh qiymatlar:** solishtirish qoidalarida operand bo'sh/NA bo'lsa — qoida ishlamaydi; aniq nomlangan
  qo'shiluvchi bo'sh bo'lsa (masalan J6 `amaldagi.stavka`) — ishlamaydi; guruh (`toifa.*`, daraxt bolalari) ichida
  bo'shlar 0 deb olinadi. `conditional_required` barg qatorlarga qo'llanadi. Qator `*` — tizim avtomatik
  yig'adigan qatorlarsiz.
- **Hisoblanadigan ustunlar** import qilingan qiymatdan farq qilsa — «ma'lumot» darajasidagi topilma (0 ball);
  fixture'dagi 2-chorak J3 9.1.1 misoli shunday ushlanadi.
- **Ball sozlamalari** e'lon qilingan paytda e'longa qotiriladi — B8 dagi o'zgarishlar faqat keyingi e'lonlarga.
- **Qaytarilganlik jarimasi bir marta:** shakl bali yuborilganda jarimasiz qotiriladi (`frozenScore`) va keyingi
  tahrirlar unga ta'sir qilmaydi; ro'yxatlarda shakl «yangi ball − jarima» ko'rinishida, e'lon bali esa
  `Σ(shakl × vazn)/Σ vazn − kechikish − qaytarilganlik` — jarima faqat shu yerda ayriladi. Kechikish birinchi
  yuborilgan sanadan (Asia/Tashkent kalendar kunlari); e'lon ochiq ekan, boshlanmagan shakllar e'lon baliga kirmaydi.
- **Muddat eslatmalari** (`reminders`, masalan 3 va 1 kun oldin) hali yubormagan AKMlarga avtomatik yuboriladi;
  e'lon yopilganda yuborilmagan shakllar `missed` (0 ball) bo'ladi va AKMga xabar boradi.
- **Mock ma'lumotlar** har yuklanishda deterministik quriladi; localStorage'ga faqat o'zgargan yozuvlar saqlanadi.
  Xatosiz yaratilgan hisobotlar dvigateldan toza o'tishi testlangan; ~20% hisobotga real turdagi xatolar kiritilgan.
- **Xarita**: `public/geo/uz-regions.json` — geoBoundaries (CC BY 4.0) asosida soddalashtirilgan; yuklanmasa
  tile-map.
- **i18n**: `lib/i18n` — o'zbek (lotin) asosiy; kirill — lug'at bo'lmasa avtomatik transliteratsiya; rus — alohida
  lug'at. Hozircha navigatsiya va umumiy elementlar lug'atda, sahifa matnlari lotinda.

## 2-bosqichga qoldirilgan (18-bo'lim)

Monitoring topshiriqlari, joyida o'rganish, ko'p bosqichli tasdiqlash, SIGLA integratsiyasi, AI tahlil,
haqiqiy OneID/E-IMZO, audit jurnali (ma'lumot modelida `history` va `ChangeLogEntry` joyi qoldirilgan).

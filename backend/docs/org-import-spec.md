# Tashkilot suratlari (serverda) va bino savolnomalaridan import

Loyiha egasi (2026-12-11): hududlardan kelgan «ЕРП маданият» bino savolnomalaridagi (`resources/<hudud>/…docx`,
«Маданият ва санъат ташкилотлари … саволномасига 2-илова — Бино ва иншоотлар») ma'lumotlarni tizimga kiritish:
tizimda maydoni bor ma'lumotlar yoziladi, yo'g'i tashlab ketiladi, rasmlar tashkilot suratlariga joylanadi, tizimda yo'q
AKM yaratiladi. Birinchi hudud — Andijon; so'ng Buxoro, Jizzax, Navoiy, Samarqand, Sirdaryo, Surxondaryo, Toshkent viloyati, Toshkent shahri.

## 1. Tashkilot surati — serverdagi fayl

Shu paytgacha surat fayli brauzer omborida (`idb:<id>`), bazada faqat havola edi — boshqa foydalanuvchi uni ko'rmaydi.

- `OrganizationPhoto.file` — `MEDIA_ROOT` dagi fayl (`org-photos/<tashkilot>/<sha256>.<kengaytma>`), ixtiyoriy
  (eski `idb:` / tashqi havolali suratlarda bo'sh).
- Fayli bor suratning `url` i — `/api/organizations/<id>/photos/<photoId>/file`.
- `GET /api/organizations/<id>/photos/<photoId>/file` — istalgan rol. Tashkilot qamrovda bo'lmasa (`can_read_org`
  yolg'on — profil suratlari ham yashiriladi), surat olib tashlangan bo'lsa yoki fayli bo'lmasa — 404. Javob — rasm
  (`image/jpeg` / `image/png`, `inline`, `X-Content-Type-Options: nosniff`).
- Frontend `/api/…` havolani `/drf/…` orqali ochadi (`StoredImg`).
- Profil saqlanganda surat `id` si bilan qaytsa — fayl saqlanib qoladi; ro'yxatdan olib tashlansa — `removed_at`
  (fayl o'chirilmaydi).

## 2. Import — ikki bosqich

### 2.1. `manage.py extract_buildings <papka> --region <kod> --out <papka>`

Bazaga yozmaydi. Papkadagi `.docx` savolnomalarni o'qiydi (`.doc` — avval Word bilan `.docx` ga o'giriladi) va
`<out>/manifest.json` + `<out>/images/*` yozadi. Har bir fayl uchun:

- tashkilot (`building_docs.identify`). Matnlar shu tartibda ko'riladi: sarlavha qatorlari, kadastr / kampus / bino
  dagi «Тўлиқ номланиши», kadastrdagi «Туман», «Қисқа номланиши», fayl nomi (fayl nomi ko'pincha faqat raqam —
  «10_Саволномага…», ishonchsiz):
  - «… вилояти/вилоят ахборот…», «… вилояти АКМ», Qoraqalpog'istonda «… Республикаси Ахборот…» yoki «QR AKM» —
    viloyat (respublika) AKM. «… Ахборот-кутубхона марказига қарашли X тумани …» — yuqori tashkilot tilga olingan,
    viloyat AKM emas;
  - aks holda hududdagi tuman/shahar AKM joy nomi (lotinga o'girilgan nom undoshlari, `q→k`, `x→h`, birinchi harfi
    ham mos — «o'quv» ≠ «Quva»; bir yoki ikki so'z — «Sharof Rashidov») matnda qidiriladi; ortidan «вилояти» kelsa —
    bu hudud nomi, o'tkaziladi. Har matndagi birinchi topilgan joy — bitta «ovoz»; ko'p uchragani olinadi (teng bo'lsa
    — oldin uchragani): boshqa tuman faylidan ko'chirilgan sarlavha («Китоб туман АКМ … ЖАДВАЛ» — Ko'kdala faylida)
    nom / «Туман» / qisqa nom / fayl nomini bosmaydi. Turi — ortidagi «туман» / «шаҳар», yozilmagan bo'lsa tuman AKM
    afzal;
  - reestrda yo'q joy — «<Nom> туман/шаҳар» ko'rinishidan; topilsa — `create` (`Shahar AKM` yoki `Tuman AKM`, kod
    `d-<hudud>-NN` — bo'sh birinchi raqam). Nomi mos, turi boshqa (Kogon tuman bor, fayl — Kogon shahar) — ham `create`;
  - hech biri bo'lmasa — `org` va `create` bo'sh, izoh «aniqlanmadi»; import uni o'tkazib yuboradi (manifestda `org`
    qo'lda yozilishi mumkin);
- profil qiymatlari (kirilldan lotinga): `profile.fullName`, `profile.address.region` / `district` / `street`,
  `profile.foundedYear`, `profile.building.areaM2`, `profile.building.seats`, `profile.building.wifi` (3-bo'lim);
- suratlar: «Бино ҳолатидан фотолавҳалар» qatoridagilar — `exterior`, qolganlari — `interior` (taxmin; manifest
  qo'lda tuzatiladi, `"skip": true` — olinmaydi). Loyiha egasi (2026-12-11): hujjatda nima bo'lsa, o'sha kiritiladi —
  «boshqa tashkilotning surati / ko'chirilgan qiymat» deb taxmin qilib tashlab ketilmaydi va qiymat almashtirilmaydi
  (faqat surat turi — tashqi / ichki — ko'rinishiga qarab tuzatiladi). Havolasi faylda yo'q rasm («NULL») olinmaydi, izoh yoziladi;
- bir tashkilotga bir nechta fayl (bir nechta bino): rasm fayl nomlari to'qnashmaydi (`<kod>-f2-1.jpg`); profil —
  nomida «2 бино», «иккинчи», «Filial» bo'lmagan yagona fayldan, qolganlaridan faqat suratlar. Asosiysi aniq
  bo'lmasa — hammasi qoladi va izoh yoziladi (manifestda qo'lda tuzatiladi). Yo'q joyning ikkinchi fayli o'sha `create`
  kodini oladi — tashkilot bir marta yaratiladi;
- `form` — «Bino» shakli qiymatlari (`{"BINO": {qator: {ustun: qiymat}}}`) va `questionnaire` — savolnoma jadvali
  (`docs/org-building-spec.md` 1.2, 3-bo'lim). Bir nechta bino bo'lsa `form` profil kabi asosiy binodan; savolnoma —
  har fayldan.

### 2.2. `manage.py import_buildings <papka> [--dry-run]`

`manifest.json` ni bazaga yozadi. Hammasi bitta tranzaksiyada; `--dry-run` — rejani chiqaradi, hech narsa yozmaydi.

- `create` — `organizations.services.create` (audit `organization.create`); shu kodli tashkilot bor bo'lsa — o'sha olinadi;
- profil: qiymat `OrganizationPatchSerializer` bilan tekshiriladi (yaroqsizi tashlab ketiladi va hisobotda ko'rsatiladi);
  foydalanuvchi o'zgartirgan maydonga (shu yo'l `organization.update` / `organization.update_moderated` audit yozuvida
  bor) tegilmaydi; qolganlari yoziladi. Audit — `organization.import` (o'zgarishlar tarixida «Savolnomadan import»);
- suratlar: fayl mazmuni rasm bo'lishi shart (JPEG/PNG sarlavhasi); bir tashkilotda bir xil mazmunli (sha256) fayl
  ikkinchi marta qo'shilmaydi; jami 10 tadan oshmaydi; asosiy surat — tashkilotda asosiysi bo'lmasa birinchi `exterior`;
- «Bino» shakli qiymatlari va savolnoma — `organizations/building.py` orqali (`docs/org-building-spec.md` 2-bo'lim):
  qabul qilingan «Bino» hisoboti ma'lumoti bor tashkilotda shakl qiymatlariga tegilmaydi;
- profil qiymati manifestda `null` bo'lsa — maydon tozalanadi (avval xato olingan qiymatni tuzatish uchun);
- idempotent: ikkinchi marta ishga tushirilsa hech narsa o'zgarmaydi.

## 3. Profil qiymatlari qoidalari (savolnoma → profil)

| Profil | Savolnoma | Qoida |
|---|---|---|
| `fullName` | sarlavha, so'ng «Тўлиқ номланиши» (kadastr / kampus / bino) | «… ахборот-кутубхона маркази» — faqat ichida shu tashkilotning joy nomi va turi («туман» / «шаҳар»; viloyat AKM — «вилоят») bo'lsa; «Жиззах вилояти» / «Қорақалпоғистон Республикаси» kabi old qism va yuqori tashkilot («Алишер Навоий номидаги Миллий кутубхона тасарруфидаги …», «… марказига қарашли …») olib tashlanadi. Boshqa tashkilot binosi («музей»), turisiz («Галлаорол АКМ») yoki umumiy («Туман АКМ») nom — yozilmaydi |
| `address.region` | — | tashkilot hududining nomi |
| `address.district` | — | tuman — «X tumani», shahar — «X shahri»; viloyat AKM — savolnomadagi «Туман» |
| `address.street` | Кадастр → «Манзил» | lotinga, ortiqcha bo'shliqlarsiz. Javob yo'qligini bildiruvchi matn («Мавжуд эмас», «Йўқ», «-») manzil emas — yozilmaydi |
| `foundedYear` | «Ташкил этилган йили» | matndagi birinchi 1900…joriy yil oralig'idagi yil |
| `building.areaM2` | Бино → «Умумий майдон» (bo'lmasa Кадастр) | butun songa yaxlitlanadi; gektarda («га») bo'lsa — m² ga o'giriladi; 0 — yozilmaydi. Noaniq son — kasr («157/1 m²») yoki nuqta / verguldan keyin roppa-rosa 3 raqam («1.252 m²»: 1252 mi, 1,252 mi) — olinmaydi. «Бино»dagi qiymat noaniq yoki 1 m² dan kichik («0.1086 m²» — birlik xatosi) bo'lsa, «Кадастр»dagi umumiy maydon olinadi |
| `building.seats` | Хона → «Хона қуввати (ўрин сони)» (bo'lmasa Бино → «Бино қуввати (ўрин сони)») | son bo'lsa |
| `building.wifi` | «Интернет тури» | «wifi» yozilgan bo'lsa — `true`, «мавжуд эмас» — `false`, boshqasi — yozilmaydi |

Olinmaydiganlar (tizimda maydoni yo'q): kadastr / pasport raqamlari, balans qiymati, kampus, muhandislik tizimlari,
kameralar, lift, ijara, xonalar; «Масъул шахс» — direktor emas.

# Django admin (`/admin/`) va sinov ma'lumotlarini tozalash — spetsifikatsiya

Loyiha egasining so'rovi (2026-11-23): admin'da kerakli CRUD — foydalanuvchilar, tashkilotlar, barcha ma'lumotni ko'rish,
e'lon amallari; e'lon qilingan sinov e'lonlarini hisobotlari bilan o'chirish uchun — alohida buyruq (admin'da o'chirish
tugmasi YO'Q). Testlar shu hujjatdan yoziladi.

> **2026-11-23 o'zgarish (loyiha egasining talabi): admin'da HAMMA jadval uchun to'liq CRUD** — ro'yxat, ko'rish,
> qo'shish, tahrirlash, o'chirish (audit jurnalidan tashqari — u faqat o'qish). Model himoyalari (e'lon qilingan
> e'lon / shakl o'zgarmasligi, hisobotlar o'chirilmasligi) API va sayt uchun o'z kuchida, admin ularni ataylab chetlab
> o'tadi (`apps/core/admin_base.py`: `raw_save`, `raw_delete`). E'lon va hisobotni o'chirish ularning barcha bog'liq
> yozuvlarini ham o'chiradi (`apps/submissions/purge.py`). Boshqa obyektga yozuvlar bog'langan bo'lsa (PROTECT), admin
> ularni ko'rsatadi va o'chirmaydi. Har bir admin amali auditga: `admin.add`, `admin.change`, `admin.delete`,
> `campaign.purge`. Quyidagi «o'chirish yo'q / faqat o'qish» bandlari shu o'zgarish bilan BEKOR qilingan.

## 0. Umumiy qoidalar

- Kirish: faqat faol **boshqaruvchi** (`User.is_staff` = faol + `manager` roli). Boshqa rollar — admin login sahifasiga.
- Admin ma'lumotni **mavjud servis va `transitions.py` orqali** o'zgartiradi (o'sha qoidalar, o'sha audit). To'g'ridan-to'g'ri
  saqlanadigan joylar (foydalanuvchi va tashkilot maydonlari) — har bir o'zgarish `apps.core.audit.record()` bilan yoziladi.
- **Hech narsa admin orqali o'chirilmaydi** (o'chirish tugmasi va «Delete selected» amali hamma bo'limda yo'q; o'chirish
  sahifasi 403). Yagona istisno — qoralama e'lonni o'chirish amali (`campaigns.transitions.remove`, saytdagi kabi).
- Admin'dagi bo'limlar: Tizim sozlamalari; Foydalanuvchilar; Tashkilotlar; Hududlar (faqat o'qish); Hisobot shakllari,
  E'lonlar, Hisobotlar, Bildirishnomalar, Audit jurnali (faqat o'qish). «Groups» yo'q.

## 1. Foydalanuvchilar (`core.User`)

- **Ro'yxat:** login, F.I.Sh., rollar, tashkilot, faol, oxirgi kirish. Qidiruv: login, F.I.Sh.; filtr: faol, rol.
- **Qo'shish:** login, F.I.Sh., lavozim, telefon, rollar (belgilar: AKM / Boshqaruvchi / Rahbar), tashkilot, parol + takror.
  Tekshiruv: kamida bitta rol; `akm` roli bo'lsa tashkilot majburiy; login formati va unikalligi (modeldagi kabi);
  parollar mos; parol siyosati — `AUTH_PASSWORD_VALIDATORS` (`AKM_PASSWORD_VALIDATION=0` bo'lsa o'chiq); bo'sh parol — xato.
  Audit: `user.create` (`createuser` buyrug'i bilan bir xil `after`: login, fullName, position, phone, roles, orgId).
- **Tahrirlash:** F.I.Sh., lavozim, telefon, rollar, tashkilot, faol. Login o'zgarmaydi. Xuddi shu tekshiruvlar (rol, AKM →
  tashkilot). Audit: `user.update`, `before`/`after` — faqat o'zgargan maydonlar (`fullName`, `position`, `phone`, `roles`,
  `orgId`, `isActive`); o'zgarishsiz saqlash audit yozmaydi. Faolsizlantirilgan foydalanuvchi tizimga kira olmaydi va
  ochiq sessiyalari keyingi so'rovda yopiladi (mavjud xulq).
- **Parolni almashtirish:** tahrir sahifasidagi «Parolni almashtirish» havolasi; parol siyosati — yuqoridagidek. Audit:
  `user.password_change` (parol matni yozilmaydi). Foydalanuvchining eski sessiyalari yaroqsiz bo'ladi.
- **O'chirish yo'q** (faolsizlantirish).

## 2. Tashkilotlar (`organizations.Organization`)

- **Ro'yxat:** kod, qisqa nomi, turi, daraja, hudud, holat. Qidiruv: nomi, qisqa nomi, kod; filtr: daraja, hudud, holat.
- **Tahrirlash** (reestr + profil oddiy maydonlari): nomi, qisqa nomi, turi, to'liq nomi, STIR, tashkil etilgan yil,
  direktor (F.I.Sh., lavozim, telefon, e-pochta, tayinlangan sana), manzil (hudud, tuman, ko'cha, mo'ljal), kenglik/uzunlik,
  e-pochta, sayt, maydon, zallar, o'rindiqlar, kompyuterlar, Wi-Fi, aholi soni. Faqat o'qish: kod, daraja, yuqori tashkilot,
  hudud, holat, JSON maydonlar (direktorlar tarixi, ish vaqti, ijtimoiy tarmoqlar). Tur darajaga mos bo'lishi shart
  (`services.check_type`). Audit: `organization.update` — o'zgargan maydonlar (`before`/`after`); o'zgarishsiz — yozilmaydi.
- **Amallar:** «Arxivlash», «Faollashtirish» — `services.set_status` orqali (qoidalari bilan; rad etilsa — xabar, boshqalari
  davom etadi).
- **Qo'shish va ko'chirish admin'da yo'q** — saytdagi «Tashkilotlar reestri» sahifasida (qoidalar o'sha yerda).

## 3. Faqat o'qish bo'limlari

Hududlar, Hisobot shakllari, E'lonlar, Hisobotlar, Bildirishnomalar, Audit jurnali: ro'yxat (qidiruv/filtr bilan) va ko'rish
sahifasi; qo'shish, o'zgartirish, o'chirish — yo'q (sahifalari 403).

## 4. E'lon amallari (E'lonlar ro'yxatida, belgilanganlar uchun)

| Amal | Nima qiladi | Qoida |
|---|---|---|
| «Qoralamani o'chirish» | `campaigns.transitions.remove` | faqat `draft`; boshqasi — xabar, o'tkazib yuboriladi |
| «Yopish» | `campaigns.transitions.close` (`includeExtended: false`) | faqat `published`; uzaytirilgan muddati tugamagan tashkilot bo'lsa — rad (keyingi amalni taklif qiladi) |
| «Yopish (uzaytirilgan muddatlilar bilan)» | `close` (`includeExtended: true`) | faqat `published` |

Har biri saytdagi amal bilan bir xil audit yozadi (`campaign.delete`, `campaign.close`). Natija — xabar: nechtasi bajarildi,
nechtasi va nima sababdan rad etildi.

## 5. Sinov ma'lumotlarini tozalash — `manage.py reset_test_data`

Pilotdan oldin sinov e'lonlarini tozalash uchun. **Admin'da yo'q.**

- **O'chiradi:** barcha e'lonlar (har qanday holatda) va ularga bog'langan hamma narsa — shakl bog'lanishlari, qamrov,
  muddat uzaytirishlari; barcha hisobotlar va ularning yuborish nusxalari, holat tarixi, katak izohlari, fayl yozuvlari,
  asoslashlar; barcha bildirishnomalar va «o'qildi» belgilari.
- **Qoldiradi:** foydalanuvchilar, tashkilotlar, hududlar, shakllar, ball va tizim sozlamalari, **audit jurnali**,
  moderatsiya so'rovlari, diskdagi yuklangan fayllar (`MEDIA_ROOT` — o'chirilmaydi).
- **Tasdiq:** buyruq oldin nimalar o'chishini (sonlari bilan) ko'rsatadi va `TOZALASH` deb yozishni so'raydi; boshqa javob —
  hech narsa o'chirilmaydi (chiqish kodi 1). `--yes-i-have-a-backup` bayrog'isiz ishlamaydi (xabar: avval zaxira oling).
  `--noinput` — tasdiq so'ralmaydi (faqat `--yes-i-have-a-backup` bilan birga).
- Hammasi **bitta tranzaksiyada**; oxirida audit: `system.reset_test_data` (`before` — o'chirilgan yozuvlar soni jadval
  bo'yicha). Model darajasidagi o'chirish himoyasi (hisobotlar, tarix) faqat shu buyruqda chetlab o'tiladi.
- Natija: har jadval bo'yicha o'chirilgan yozuvlar soni.
- Windows: `deploy\windows\reset-test-data.ps1` — avval `backup.ps1`, keyin buyruq. Linux: `scripts/backup.sh`, keyin
  `docker compose exec backend python manage.py reset_test_data --yes-i-have-a-backup`.

# AKM MONITORING — Windows Server 2019 ga o'rnatish (Docker'siz)

Linux/Docker varianti — [../DEPLOY.md](../DEPLOY.md). Windows Server 2019 Linux konteynerlarini (WSL2) qo'llamaydi, shuning
uchun bu yerda hamma narsa to'g'ridan-to'g'ri Windows xizmatlari sifatida ishlaydi. Kod bir xil — farq faqat ishga tushirishda.

```
Internet ──► AKM-Caddy (80/443, HTTPS avtomatik)
               ├─ /drf/*  → AKM-Backend /api/*      (Django + waitress, 127.0.0.1:8000)
               ├─ /api/*, /admin/* → AKM-Backend
               ├─ /static/*  → C:\AKM\data\static   (admin CSS/JS)
               └─ qolgani   → AKM-Frontend          (Next.js, 127.0.0.1:3000)
AKM-Backend, AKM-Scheduler ─► PostgreSQL 17 (Windows xizmati, 127.0.0.1:5432)
Zaxira: Task Scheduler «AKM-Backup» har kuni 02:30 → C:\AKM\backups
```

| Papka | Nima |
|---|---|
| `C:\AKM\app` | kod: `backend`, `frontend`, `deploy` (arxivdan) |
| `C:\AKM\akm.env` | **sozlamalar va maxfiy kalitlar** (install.ps1 yaratadi) |
| `C:\AKM\data\media` | yuklangan fayllar (zaxiralanadi) |
| `C:\AKM\data\static`, `caddy` | admin CSS/JS, HTTPS sertifikatlari |
| `C:\AKM\backups` | zaxira nusxalar (7 kunlik + 4 haftalik + 12 oylik) |
| `C:\AKM\logs` | xizmatlar loglari (10 MB dan aylanadi), `backup.log` |
| `C:\AKM\tools` | `caddy.exe`, `nssm.exe` |

## 1. O'rnatiladigan dasturlar (bir marta, Administrator)

| # | Dastur | Qayerdan | E'tibor bering |
|---|---|---|---|
| 1 | **PostgreSQL 17** (x64) | enterprisedb.com → Download PostgreSQL → Windows | `postgres` parolini yozib qo'ying; port 5432; **Command Line Tools** belgilansin |
| 2 | **Python 3.12** (x64) | python.org → Windows installer (64-bit) | «Add python.exe to PATH» + Customize → «Install for all users» |
| 3 | **Node.js 24 LTS** (x64 .msi) | nodejs.org | standart sozlamalar |
| 4 | **Caddy 2** (windows amd64) | caddyserver.com/download | `C:\AKM\tools\caddy.exe` deb saqlang |
| 5 | **NSSM 2.24** | nssm.cc/download | zip ichidagi `win64\nssm.exe` → `C:\AKM\tools\nssm.exe` |

Tayyorgarlik (PowerShell, Administrator):

```powershell
New-Item -ItemType Directory -Force C:\AKM\app, C:\AKM\tools, C:\AKM\data, C:\AKM\backups, C:\AKM\logs
```

```powershell
tzutil /s "West Asia Standard Time"
```

IIS o'rnatilgan bo'lsa — 80/443 portlarini bo'shatish:

```powershell
Get-Service W3SVC -ErrorAction SilentlyContinue | Stop-Service -PassThru | Set-Service -StartupType Disabled
```

Tekshirish (yangi PowerShell oynasida):

```powershell
python --version; node -v; npm -v; & 'C:\Program Files\PostgreSQL\17\bin\psql.exe' --version; C:\AKM\tools\caddy.exe version; C:\AKM\tools\nssm.exe version
```

Server talablari: kamida 2 CPU, **8 GB RAM** (Windows + build), 60 GB disk; o'rnatish paytida internet (Python va npm
paketlari yuklanadi).

## 2. Kodni serverga ko'chirish

Ishlab chiqish kompyuterida (`C:\akm\deploy`): `.\scripts\package.ps1` → `akm-release-<sana>.tgz` ni serverga (RDP orqali
nusxa yoki tarmoq papkasi) ko'chiring va oching (Windows Server 2019 da `tar` bor):

```powershell
tar -xzf C:\Users\Administrator\Downloads\akm-release-<sana>.tgz -C C:\AKM\app
```

## 3. O'rnatish

```powershell
powershell -ExecutionPolicy Bypass -File C:\AKM\app\deploy\windows\install.ps1
```

**Birinchi marta** `C:\AKM\akm.env` yaratiladi (maxfiy kalitlar avtomatik) va skript to'xtaydi. Manzilni yozing:

```powershell
notepad C:\AKM\akm.env
```

| Holat | `AKM_SITE_ADDRESS` | `AKM_HOST` | `AKM_ORIGIN` | `AKM_HTTPS` |
|---|---|---|---|---|
| Domen | `akm.natlib.uz` | `akm.natlib.uz` | `https://akm.natlib.uz` | `1` |
| Tashqi IP, domensiz (HTTPS) | `1-2-3-4.sslip.io` | `1-2-3-4.sslip.io,1.2.3.4` | `https://1-2-3-4.sslip.io` | `1` |
| Faqat ichki tarmoq | `:80` | `10.0.0.5` | `http://10.0.0.5` | `0` |

So'ng **yana bir marta** ishga tushiring — `postgres` parolini so'raydi va hammasini o'zi qiladi (10–15 daqiqa):

```powershell
powershell -ExecutionPolicy Bypass -File C:\AKM\app\deploy\windows\install.ps1
```

Skript: PostgreSQL'da `akm` foydalanuvchisi va bazasi → Python muhiti va paketlar → `backend\.env` → migratsiyalar →
admin static → hisobot shakllari (J1–J7, J9, J10, IR) → frontend build → 4 ta Windows xizmati (AKM-Backend,
AKM-Scheduler, AKM-Frontend, AKM-Caddy; avtomatik ishga tushadi, yiqilsa qayta turadi) → firewall (80, 443) →
kunlik zaxira vazifasi → ishga tushirish va tekshiruv. Qayta ishga tushirish xavfsiz: ma'lumot o'chirilmaydi.

## 4. Boshlang'ich ma'lumotlar

```powershell
# tashkilotlar (hozircha TO'QIMA ro'yxat; real ro'yxat kelganda: ... seed_organizations --file C:\AKM\real.json)
C:\AKM\app\deploy\windows\manage.ps1 seed_organizations
# boshqaruvchi (parol so'raladi, kamida 10 belgi) — /admin/ ga ham kiradi
C:\AKM\app\deploy\windows\manage.ps1 createuser boshqaruvchi --full-name "F.I.Sh." --roles manager
# AKM foydalanuvchisi
C:\AKM\app\deploy\windows\manage.ps1 createuser kosonsoy --full-name "F.I.Sh." --roles akm --org d-nm-01
```

## 5. Zaxira va tiklash

- Avtomatik: Task Scheduler → «AKM-Backup» (har kuni 02:30). Qo'lda: `C:\AKM\app\deploy\windows\backup.ps1`.
  Natija: `C:\AKM\backups\daily\akm-db-*.dump` va `akm-media-*.zip`; log — `C:\AKM\logs\backup.log`.
- Boshqa diskka/serverga ham: `akm.env` da `BACKUP_REMOTE=\\backup-server\akm` (yoki `D:\akm-backups`).
- **Oyiga bir marta tiklashni sinang** (ishlayotgan tizimga tegmaydi):

```powershell
C:\AKM\app\deploy\windows\restore.ps1 -Test C:\AKM\backups\daily\akm-db-<sana>.dump
```

- Haqiqiy tiklash (oldin o'zi zaxira oladi, `TIKLASH` deb tasdiqlash so'raydi):

```powershell
C:\AKM\app\deploy\windows\restore.ps1 -Apply C:\AKM\backups\daily\akm-db-<sana>.dump C:\AKM\backups\daily\akm-media-<sana>.zip
```

## 6. Yangilash

Yangi arxivni `C:\AKM\app` ga oching (`tar -xzf … -C C:\AKM\app`; `akm.env`, `.venv`, `node_modules` saqlanadi) va:

```powershell
powershell -ExecutionPolicy Bypass -File C:\AKM\app\deploy\windows\update.ps1
```

Tartib: zaxira → xizmatlarni to'xtatish → paketlar → migratsiya → static → frontend build → ishga tushirish.

## 7. Kundalik boshqaruv

| Vazifa | Buyruq / joy |
|---|---|
| Holat | `Get-Service AKM-*` (yoki services.msc) |
| Qayta ishga tushirish | `Restart-Service AKM-Backend` |
| Loglar | `C:\AKM\logs\backend.err.log`, `frontend.out.log`, `caddy.err.log`, `scheduler.err.log` |
| Tizim sozlamalari («Jadval tekshiruvi yoqilgan») | `https://<manzil>/admin/` — boshqaruvchi bilan |
| Manzil o'zgarsa | `akm.env` ni tahrirlang → `install.ps1` ni qayta ishga tushiring |

## 7a. Admin va sinov ma'lumotlarini tozalash

- `https://<manzil>/admin/` (boshqaruvchi bilan): foydalanuvchilar (qo'shish, rol, parol, faolsizlantirish), tashkilotlar
  (tahrirlash, arxivlash), e'lonlar (qoralamani o'chirish, yopish), qolganlari — ko'rish. Admin hech narsani o'chirmaydi.
- Pilotdan oldin barcha **sinov** e'lonlari va hisobotlarini tozalash (avval zaxira oladi, `TOZALASH` deb so'raydi):

```powershell
C:\AKM\app\deploy\windows\reset-test-data.ps1
```

## 8. Hech qachon

`C:\AKM\data` va PostgreSQL ma'lumotlar papkasini (`C:\Program Files\PostgreSQL\17\data`) qo'lda o'chirmang;
`DROP DATABASE`, `TRUNCATE`, `manage.py flush` ishlatmang. `C:\AKM\akm.env` ni hech kimga yubormang.

## 9. Muammolar

| Belgi | Sabab va yechim |
|---|---|
| «PostgreSQL'ga ulanib bo'lmadi» | `postgres` paroli noto'g'ri yoki `postgresql-x64-17` xizmati to'xtagan (services.msc) |
| `python`/`node` topilmadi | PATH yangilanmagan — yangi PowerShell oynasini oching |
| Kirib bo'lmaydi, login sahifasiga qaytadi | HTTP orqali ochilgan, lekin `AKM_HTTPS=1` — ichki tarmoqda `AKM_HTTPS=0` qilib `install.ps1` |
| CSRF / saqlashda «Ruxsat yo'q» | `AKM_ORIGIN` brauzerdagi manzil bilan aynan bir xil emas |
| HTTPS sertifikati olinmaydi | DNS/sslip.io serverga ko'rsatmaydi yoki 80/443 tashqaridan yopiq: `C:\AKM\logs\caddy.err.log` |
| Skript ishga tushmaydi («running scripts is disabled») | `powershell -ExecutionPolicy Bypass -File …` bilan ishga tushiring |
| Frontend build xotira yetmay to'xtaydi | RAM 8 GB dan kam — xotirani oshiring yoki build vaqtida boshqa dasturlarni yoping |

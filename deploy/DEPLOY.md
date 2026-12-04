# AKM MONITORING — serverga o'rnatish va ishga tushirish

Bitta Linux server, Docker. Hammasi shu papkada (`deploy/`): `docker-compose.yml`, `Caddyfile`, `.env`, `scripts/`.
**Windows Server 2019** (Docker'siz) — [windows/WINDOWS.md](windows/WINDOWS.md).

```
Internet ──► Caddy (80/443, HTTPS avtomatik)
               ├─ /drf/*  → backend /api/*      (frontend shu yo'l orqali ishlaydi)
               ├─ /api/*, /admin/* → backend    (Django + gunicorn)
               ├─ /static/*  → admin CSS/JS
               └─ qolgani   → frontend          (Next.js)
backend ─► db (PostgreSQL 17, tashqariga ochilmaydi)      scheduler — muddat eslatmalari (har 15 daqiqa)
Ma'lumot: akm_pgdata (baza), akm_media (yuklangan fayllar) — external volume'lar + kunlik zaxira
```

## 1. Server

- **OS:** Ubuntu 22.04 / 24.04 (yoki Docker o'rnatiladigan istalgan Linux). **Kamida:** 2 CPU, 4 GB RAM, 40 GB disk
  (~200 foydalanuvchi, ~1 800 hisobot/e'lon uchun yetarli; zaxiralar alohida diskda bo'lgani yaxshi).
- **Joylashuv:** davlat tashkiloti ma'lumotlari — server O'zbekistonda bo'lishi talab qilinishi mumkin (reja 14-bo'lim, 8-savol).
- **Tarmoq:** 80 va 443 portlar ochiq; domen bo'lsa — DNS'da `A` yozuv server IP'siga (masalan `akm.natlib.uz`).

Docker o'rnatish (Ubuntu, bir marta):

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER      # keyin SSH'dan chiqib qayta kiring
docker compose version             # tekshirish
```

Firewall (ixtiyoriy, tavsiya):

```bash
sudo ufw allow OpenSSH && sudo ufw allow 80/tcp && sudo ufw allow 443/tcp && sudo ufw enable
```

## 2. Kodni serverga yuborish

Windows kompyuterda (PowerShell, `C:\akm\deploy` ichida) — arxiv (node_modules, .venv, .env'larsiz):

```powershell
.\scripts\package.ps1
```

```powershell
scp C:\akm\akm-release-*.tgz <foydalanuvchi>@<server>:/tmp/
```

Serverda:

```bash
sudo mkdir -p /opt/akm && sudo chown $USER /opt/akm
tar xzf /tmp/akm-release-*.tgz -C /opt/akm
cd /opt/akm/deploy && chmod +x scripts/*.sh
```

## 3. Sozlamalar (`.env`)

```bash
./scripts/init.sh        # birinchi marta: .env yaratadi (maxfiy kalitlar avtomatik) va to'xtaydi
nano .env                # sayt manzilini yozing
```

| Holat | `AKM_SITE_ADDRESS` | `AKM_HOST` | `AKM_ORIGIN` | `AKM_HTTPS` |
|---|---|---|---|---|
| Domen bilan (tavsiya) | `akm.natlib.uz` | `akm.natlib.uz` | `https://akm.natlib.uz` | `1` |
| Domensiz, ichki tarmoq (sinov) | `:80` | `10.0.0.5` (server IP) | `http://10.0.0.5` | `0` |

Domen bilan Caddy HTTPS sertifikatini o'zi oladi va yangilaydi (Let's Encrypt; server internetdan 80/443 orqali ko'rinishi
kerak). `.env` dagi parollarni hech kimga yubormang; fayl huquqi — `600`.

## 4. Ishga tushirish

```bash
./scripts/init.sh
```

Skript: volume'larni yaratadi → image'larni quradi (birinchi marta 5–10 daqiqa) → bazani ko'taradi → migratsiyalar →
admin static → hisobot shakllari (J1–J7, J9, J10, IR) → barcha xizmatlar → tekshiruv. Oxirida `Tayyor: https://…`.

Holatni ko'rish:

```bash
docker compose ps
docker compose logs -f --tail=100 backend
```

## 5. Boshlang'ich ma'lumotlar

**Tashkilotlar reestri.** Repo ichidagi `backend/fixtures/organizations.json` — **to'qima ro'yxat** (prototipdan). Real
ishlatish uchun Milliy kutubxonadan olingan ro'yxatni shu formatda tayyorlang (format: `backend/README.md` →
«Tashkilotlar seed'i»), faylni `backend/fixtures/` ga qo'yib, image'ni qayta quring (`./scripts/deploy.sh`), so'ng:

```bash
docker compose exec backend python manage.py seed_organizations --file /app/fixtures/real-organizations.json
```

Faqat sinov/namoyish uchun to'qima ro'yxat: `docker compose exec backend python manage.py seed_organizations`.

**Foydalanuvchilar** (parol terminalda so'raladi; kamida 10 belgi):

```bash
# Milliy kutubxona boshqaruvchisi (admin sahifasiga ham kiradi)
docker compose exec backend python manage.py createuser boshqaruvchi --full-name "F.I.Sh." --roles manager
# Rahbar (faqat ko'radi)
docker compose exec backend python manage.py createuser rahbar --full-name "F.I.Sh." --roles leader
# AKM — tashkilot kodi bilan (kodlar: reestr faylidagi `code`)
docker compose exec backend python manage.py createuser kosonsoy --full-name "F.I.Sh." --roles akm --org d-nm-01
```

**Hisobot e'loni** — boshqaruvchi saytda yaratadi: «Hisobot e'lonlari» → «Yangi e'lon» (davr, shakllar, qamrov, muddat).

## 6. Zaxira nusxa (majburiy)

Har kuni soat 02:30 da (baza + yuklangan fayllar; 7 kunlik + 4 haftalik + 12 oylik saqlanadi):

```bash
sudo mkdir -p /var/backups/akm && sudo chown $USER /var/backups/akm
crontab -e
```

```
30 2 * * * /opt/akm/deploy/scripts/backup.sh >> /var/log/akm-backup.log 2>&1
```

- Boshqa serverga/diskka ham ko'chirish: `.env` da `BACKUP_REMOTE=backup@10.0.0.9:/srv/akm-backups` (SSH kalit bilan).
- **Oyiga bir marta tiklashni sinang** (ishlayotgan tizimga tegmaydi):

```bash
./scripts/restore.sh --test /var/backups/akm/daily/akm-db-<sana>.dump
```

- Haqiqiy tiklash (ishlayotgan bazani almashtiradi, oldin o'zi zaxira oladi, `TIKLASH` deb tasdiqlash so'raydi):

```bash
./scripts/restore.sh --apply /var/backups/akm/daily/akm-db-<sana>.dump /var/backups/akm/daily/akm-media-<sana>.tgz
```

## 7. Yangilash (yangi versiya)

Windows'da yangi arxiv (`package.ps1`) → serverga → `tar xzf … -C /opt/akm` (`.env` ga tegilmaydi, u arxivda yo'q) →

```bash
cd /opt/akm/deploy && ./scripts/deploy.sh
```

`deploy.sh` migratsiyadan **oldin avtomatik zaxira** oladi, keyin migratsiya, static, xizmatlarni qayta ishga tushiradi.

## 8. Kundalik boshqaruv

| Vazifa | Buyruq / joy |
|---|---|
| Holat | `docker compose ps` |
| Loglar | `docker compose logs -f --tail=200 backend` (yoki `frontend`, `caddy`, `scheduler`, `db`) |
| Qayta ishga tushirish | `docker compose restart backend` |
| To'xtatish / yoqish | `docker compose stop` / `docker compose up -d` |
| Tizim sozlamalari («Jadval tekshiruvi yoqilgan») | `https://<domen>/admin/` — boshqaruvchi login va paroli bilan |
| API hujjati | `https://<domen>/api/docs` |
| Baza konsoli (faqat o'qish uchun!) | `docker compose exec db psql -U akm akm` |

## 8a. Sinov ma'lumotlarini tozalash (pilotdan oldin)

Barcha e'lonlar, hisobotlar va bildirishnomalar o'chadi; foydalanuvchilar, tashkilotlar, shakllar, sozlamalar va audit
jurnali qoladi. Avval zaxira, keyin buyruq (`TOZALASH` deb tasdiqlash so'raydi):

```bash
./scripts/backup.sh && docker compose exec backend python manage.py reset_test_data --yes-i-have-a-backup
```

## 9. Hech qachon ishlatilmaydigan buyruqlar

`docker compose down -v`, `docker volume rm …`, `docker volume prune`, `docker system prune --volumes`,
`manage.py flush`, `DROP DATABASE`, `TRUNCATE`. Volume'lar `external` — `docker compose down` (−v siz) ularga tegmaydi.

## 10. Muammolar

| Belgi | Sabab va yechim |
|---|---|
| Tizimga kirib bo'lmaydi, sahifa qayta login'ga qaytadi | HTTP orqali ochilgan, lekin `AKM_HTTPS=1` — `.env` da `AKM_HTTPS=0` (domensiz) yoki HTTPS bilan oching; keyin `docker compose up -d` |
| `CSRF` / «Ruxsat yo'q» saqlashda | `AKM_ORIGIN` brauzerdagi manzil bilan aynan bir xil emas (http/https, port) |
| `400 Bad Request` | `AKM_HOST` da shu domen/IP yo'q |
| HTTPS sertifikati olinmaydi | DNS hali serverga ko'rsatmaydi yoki 80/443 yopiq: `docker compose logs caddy` |
| Admin sahifasi CSS'siz | `docker compose run --rm backend python manage.py collectstatic --noinput` |
| `$'\r': command not found` | Skript Windows'da tahrirlangan (CRLF qator oxirlari): `sed -i 's/\r$//' scripts/*.sh` |
| Disk to'ldi | `df -h`; eski zaxiralar avtomatik aylantiriladi; Docker loglari cheklangan (10 MB × 5) |

## 11. Hali qilinmagan (pilotdan oldin hal qilinishi kerak)

- **Real tashkilotlar ro'yxati** (203 ta) — mijozdan.
- **Ko'p foydalanuvchini bir yo'la yaratish** (203 ta AKM) — hozir `createuser` bilan bittalab.
- **Avtomatik testlar** 7–9-bosqichlar uchun (10-bosqich) va CI; 9 ta eskirgan eslatma testi.
- **Monitoring/ogohlantirish** (server ishdan chiqsa xabar) — hozir yo'q; `docker compose ps` va loglar.
- PDF eksport (backendda), eksportni fon vazifasiga o'tkazish (`backend/docs/exports-spec.md`), «9-oylik» davr.

#!/usr/bin/env bash
# Birinchi o'rnatish (bir marta): .env (maxfiy kalitlar bilan), volume'lar, keyin deploy.sh.
# Ishlatish:  cd deploy && ./scripts/init.sh
set -euo pipefail
cd "$(dirname "$0")/.."

say() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
rand() { tr -dc 'A-Za-z0-9' </dev/urandom | head -c "$1"; }

command -v docker >/dev/null || { echo "Docker o'rnatilmagan (DEPLOY.md, 1-qadam)"; exit 1; }
docker compose version >/dev/null || { echo "docker compose plagini yo'q (DEPLOY.md, 1-qadam)"; exit 1; }

if [ ! -f .env ]; then
  say ".env yaratilmoqda (maxfiy kalitlar avtomatik)"
  cp .env.example .env
  sed -i "s|^DJANGO_SECRET_KEY=.*|DJANGO_SECRET_KEY=$(rand 64)|" .env
  sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(rand 40)|" .env
  chmod 600 .env
  echo "Tayyor. Endi .env dagi sayt manzilini (AKM_SITE_ADDRESS, AKM_HOST, AKM_ORIGIN, AKM_HTTPS) to'g'rilang"
  echo "va skriptni qayta ishga tushiring:  nano .env  &&  ./scripts/init.sh"
  exit 0
fi

# shellcheck disable=SC1091
set -a; . ./.env; set +a
if [ "${AKM_HOST:-}" = "akm.example.uz" ]; then
  echo ".env dagi sayt manzili hali namunaviy (akm.example.uz) — o'zgartiring: nano .env"; exit 1
fi

say "Doimiy volume'lar (ma'lumotlar bazasi va yuklangan fayllar)"
for v in "${AKM_PGDATA_VOLUME:-akm_pgdata}" "${AKM_MEDIA_VOLUME:-akm_media}"; do
  if docker volume inspect "$v" >/dev/null 2>&1; then echo "bor: $v"; else docker volume create "$v" >/dev/null && echo "yaratildi: $v"; fi
done

mkdir -p "${BACKUP_DIR:-/var/backups/akm}" 2>/dev/null || {
  echo "Zaxira papkasini yaratib bo'lmadi: ${BACKUP_DIR:-/var/backups/akm} — sudo mkdir -p va chown qiling"; exit 1; }

./scripts/deploy.sh

say "Birinchi o'rnatish tugadi"
cat <<'TXT'
Keyingi qadamlar (DEPLOY.md, 5-qadam):
  1) Tashkilotlar ro'yxati:   docker compose exec backend python manage.py seed_organizations --file /app/fixtures/<real>.json
  2) Boshqaruvchi:            docker compose exec backend python manage.py createuser <login> --full-name "F.I.Sh." --roles manager
  3) Zaxira (cron):           crontab -e  →  30 2 * * * /opt/akm/deploy/scripts/backup.sh >> /var/log/akm-backup.log 2>&1
TXT

#!/usr/bin/env bash
# Zaxira nusxa: PostgreSQL (pg_dump -Fc) + yuklangan fayllar (akm_media). Har kuni cron bilan (DEPLOY.md, 6-qadam).
# Saqlash: kunlik — 7 ta, haftalik (yakshanba) — 4 ta, oylik (1-sana) — 12 ta (reja 10.4).
# BACKUP_REMOTE berilsa — rsync bilan boshqa server/diskka ham ko'chiriladi (ma'lumot uch joyda bo'lsin).
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck disable=SC1091
set -a; . ./.env; set +a

DIR="${BACKUP_DIR:-/var/backups/akm}"
STAMP="$(date +%Y%m%d-%H%M)"
mkdir -p "$DIR/daily" "$DIR/weekly" "$DIR/monthly"

db_file="$DIR/daily/akm-db-$STAMP.dump"
media_file="$DIR/daily/akm-media-$STAMP.tgz"

echo "[$(date '+%F %T')] zaxira boshlandi"
docker compose exec -T db pg_dump -U "${POSTGRES_USER:-akm}" -d "${POSTGRES_DB:-akm}" -Fc >"$db_file.part"
# bo'sh yoki buzuq fayl zaxira hisoblanmaydi
docker run --rm -i postgres:17 pg_restore --list >/dev/null <"$db_file.part"
mv "$db_file.part" "$db_file"

docker run --rm -v "${AKM_MEDIA_VOLUME:-akm_media}":/media:ro -v "$DIR/daily":/out alpine \
  tar czf "/out/$(basename "$media_file")" -C /media .

if [ "$(date +%u)" = "7" ]; then cp "$db_file" "$media_file" "$DIR/weekly/"; fi
if [ "$(date +%d)" = "01" ]; then cp "$db_file" "$media_file" "$DIR/monthly/"; fi

# eski nusxalarni aylantirish (faqat shu skript yaratgan fayllar)
prune() { # papka, saqlanadigan son
  for kind in db media; do
    find "$1" -maxdepth 1 -name "akm-$kind-*" -type f -printf '%T@ %p\n' | sort -rn | tail -n +"$(( $2 + 1 ))" | cut -d' ' -f2- |
      while read -r f; do rm -f -- "$f"; done
  done
}
prune "$DIR/daily" 7
prune "$DIR/weekly" 4
prune "$DIR/monthly" 12

if [ -n "${BACKUP_REMOTE:-}" ]; then
  rsync -a --delete "$DIR/" "$BACKUP_REMOTE/"
  echo "boshqa joyga ko'chirildi: $BACKUP_REMOTE"
fi

echo "[$(date '+%F %T')] tayyor: $(du -h "$db_file" | cut -f1) baza, $(du -h "$media_file" | cut -f1) fayllar → $DIR"

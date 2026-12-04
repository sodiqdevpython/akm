#!/usr/bin/env bash
# Zaxiradan tiklash.
#
#   ./scripts/restore.sh --test  <akm-db-....dump>     # XAVFSIZ: vaqtinchalik konteynerga tiklab, yozuvlar sonini ko'rsatadi
#                                                     # (oyiga bir marta bajaring — sinalmagan zaxira zaxira emas)
#   ./scripts/restore.sh --apply <akm-db-....dump> [akm-media-....tgz]
#                                                     # ISHLAYOTGAN bazani shu nusxa bilan ALMASHTIRADI (oldin zaxira oladi)
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck disable=SC1091
set -a; . ./.env; set +a

mode="${1:-}"; dump="${2:-}"; media="${3:-}"
[ -f "$dump" ] || { sed -n '2,8p' "$0"; exit 1; }
dump="$(cd "$(dirname "$dump")" && pwd)/$(basename "$dump")"

count_sql="select 'tashkilotlar', count(*)::text from organizations_organization
  union all select 'hisobotlar', count(*)::text from submissions_submission
  union all select 'e''lonlar', count(*)::text from campaigns_campaign
  union all select 'foydalanuvchilar', count(*)::text from core_user
  union all select 'oxirgi audit', max(created_at)::text from audit_log;"

case "$mode" in
  --test)
    name="akm-restore-test-$$"
    trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT
    docker run -d --name "$name" -e POSTGRES_PASSWORD=test -e POSTGRES_DB=akm -v "$dump":/tmp/akm.dump:ro postgres:17 >/dev/null
    for _ in $(seq 1 60); do docker exec "$name" pg_isready -U postgres -d akm >/dev/null 2>&1 && break; sleep 1; done
    sleep 2
    docker exec "$name" pg_restore -U postgres -d akm --no-owner --no-privileges /tmp/akm.dump
    echo "Sinov tiklash muvaffaqiyatli. Nusxadagi ma'lumot:"
    docker exec "$name" psql -U postgres -d akm -At -F ' | ' -c "$count_sql"
    ;;
  --apply)
    echo "DIQQAT: ishlayotgan baza (${POSTGRES_DB:-akm}) shu nusxa bilan almashtiriladi: $dump"
    read -r -p "Davom etish uchun TIKLASH deb yozing: " answer
    [ "$answer" = "TIKLASH" ] || { echo "Bekor qilindi"; exit 1; }
    echo "Avval joriy holatning zaxirasi olinadi"
    ./scripts/backup.sh
    docker compose stop backend scheduler frontend
    docker compose exec -T db pg_restore -U "${POSTGRES_USER:-akm}" -d "${POSTGRES_DB:-akm}" --clean --if-exists --no-owner <"$dump"
    if [ -n "$media" ]; then
      [ -f "$media" ] || { echo "Fayllar arxivi topilmadi: $media"; exit 1; }
      media="$(cd "$(dirname "$media")" && pwd)/$(basename "$media")"
      docker run --rm -v "${AKM_MEDIA_VOLUME:-akm_media}":/media -v "$media":/tmp/media.tgz:ro alpine \
        sh -c 'tar xzf /tmp/media.tgz -C /media'
    fi
    docker compose up -d
    echo "Tiklandi. Bazadagi ma'lumot:"
    docker compose exec -T db psql -U "${POSTGRES_USER:-akm}" -d "${POSTGRES_DB:-akm}" -At -F ' | ' -c "$count_sql"
    ;;
  *) sed -n '2,8p' "$0"; exit 1 ;;
esac

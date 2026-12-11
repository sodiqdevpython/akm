#!/usr/bin/env bash
# Yangilash (va birinchi ishga tushirish): image'larni qurish → baza zaxirasi → migratsiya → static → ishga tushirish.
# Ishlatish:  cd deploy && ./scripts/deploy.sh
# Ma'lumot o'chirilmaydi: volume'lar external, migratsiyadan oldin avtomatik zaxira olinadi (reja 10.4–10.5).
set -euo pipefail
cd "$(dirname "$0")/.."

say() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
[ -f .env ] || { echo ".env yo'q — avval ./scripts/init.sh"; exit 1; }
# shellcheck disable=SC1091
set -a; . ./.env; set +a
dc() { docker compose "$@"; }

say "Image'lar qurilmoqda (backend, frontend)"
dc build

if [ -n "$(dc ps -q db 2>/dev/null)" ] && [ "$(docker inspect -f '{{.State.Running}}' "$(dc ps -q db)")" = "true" ]; then
  say "Migratsiyadan oldin zaxira"
  ./scripts/backup.sh
else
  echo "(baza hali ishlamayapti — birinchi ishga tushirish, zaxira o'tkazib yuborildi)"
fi

say "Baza"
dc up -d db
for _ in $(seq 1 60); do
  [ "$(docker inspect -f '{{.State.Health.Status}}' "$(dc ps -q db)")" = "healthy" ] && break
  sleep 2
done

say "Yuklangan fayllar papkasi (media) ruxsatlari"
# external volume `docker volume create` bilan root nomidan yaratiladi, backend esa akm (uid 1000) nomidan ishlaydi:
# egasi to'g'rilanmasa hech qanday fayl (hisobot biriktirmasi, xodim hujjati, tashkilot surati) yozilmaydi
dc run --rm --no-deps -u root backend chown -R 1000:1000 /app/media

say "Migratsiyalar"
dc run --rm --no-deps backend python manage.py migrate --noinput

say "Admin static fayllari"
dc run --rm --no-deps backend python manage.py collectstatic --noinput -v 0

say "Hisobot formalari (idempotent: bor formalarga tegilmaydi)"
dc run --rm --no-deps backend python manage.py seed_forms
# e'lon qilingan formalarga keyin qo'shilgan qatorlar (masalan FOND 2.3) — yangi versiya sifatida (idempotent)
dc run --rm --no-deps backend python manage.py upgrade_forms
# J1–J10, IR jadval shakllari tizimda yo'q (2026-12-04 qarori) — qolgan bo'lsa o'chiriladi (e'longa bog'langani qoladi)
dc run --rm --no-deps backend python manage.py remove_legacy_templates --yes
# hisobot yuborilgan paytdan ochiq (2026-12-04 qarori) — oldin rejalashtirilganlari darhol ochiladi
dc run --rm --no-deps backend python manage.py open_published_campaigns --yes

say "Xizmatlar ishga tushirilmoqda"
dc up -d --remove-orphans

say "Tekshiruv"
for _ in $(seq 1 45); do
  status=$(docker inspect -f '{{.State.Health.Status}}' "$(dc ps -q backend)" 2>/dev/null || echo "?")
  [ "$status" = "healthy" ] && break
  sleep 2
done
dc ps
if dc exec -T backend python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=5).read().decode())"; then
  echo; echo "Tayyor: ${AKM_ORIGIN:-}"
else
  echo "Backend javob bermadi — loglar: docker compose logs --tail=100 backend"; exit 1
fi

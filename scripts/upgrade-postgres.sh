#!/bin/sh
# Převod databáze továrny z PostgreSQL 16 (volume db-data) do PostgreSQL 18 (volume db18-data).
#
# Na čistém klonu není potřeba – PostgreSQL 18 začne s prázdnou databází.
# Spouštěj z kořene projektu po aktualizaci repozitáře, kdy už docker-compose.yml
# odkazuje na postgres:18. Starý volume db-data skript nemaže; zůstává jako záloha.
set -eu

PROJECT=t474-py-dark-factory-lab
OLD_VOLUME="${PROJECT}_db-data"
NEW_VOLUME="${PROJECT}_db18-data"
DB_USER="${POSTGRES_USER:-factory}"
DB_NAME="${POSTGRES_DB:-factory}"
TEMP=pg16-upgrade-t474
DUMP="backups/factory-pg16-$(date +%Y%m%d-%H%M%S).dump"

if ! docker volume inspect "$OLD_VOLUME" >/dev/null 2>&1; then
    echo "Volume $OLD_VOLUME neexistuje – není co převádět."
    exit 0
fi
if docker volume inspect "$NEW_VOLUME" >/dev/null 2>&1 \
    && docker run --rm -v "$NEW_VOLUME:/v:ro" alpine sh -c '[ -n "$(ls -A /v)" ]'; then
    echo "Volume $NEW_VOLUME už obsahuje data – převod už proběhl. Nic nedělám." >&2
    exit 1
fi

echo "1/5 Zastavuji služby, které používají databázi"
docker compose stop factory worker db

echo "2/5 Dump z PostgreSQL 16 ($OLD_VOLUME)"
mkdir -p backups
docker rm -f "$TEMP" >/dev/null 2>&1 || true
docker run -d --name "$TEMP" -v "$OLD_VOLUME:/var/lib/postgresql/data" \
    -e POSTGRES_PASSWORD=unused postgres:16 >/dev/null
trap 'docker rm -f "$TEMP" >/dev/null 2>&1 || true' EXIT
for _ in $(seq 1 30); do
    docker exec "$TEMP" pg_isready -U "$DB_USER" -d "$DB_NAME" >/dev/null 2>&1 && break
    sleep 1
done
docker exec "$TEMP" pg_dump -U "$DB_USER" -d "$DB_NAME" -Fc > "$DUMP"
docker rm -f "$TEMP" >/dev/null
echo "    uloženo do $DUMP"

echo "3/5 Startuji PostgreSQL 18 s novým volume"
docker compose up -d --wait db

echo "4/5 Obnova dat"
docker compose exec -T db pg_restore -U "$DB_USER" -d "$DB_NAME" --no-owner --exit-on-error < "$DUMP"

echo "5/5 Startuji továrnu"
docker compose up -d --wait factory worker
docker compose exec -T db psql -U "$DB_USER" -d "$DB_NAME" -tAc "select version()" | cut -c1-40
echo "Hotovo. Starý volume $OLD_VOLUME zůstal jako záloha (smažeš ho: docker volume rm $OLD_VOLUME)."

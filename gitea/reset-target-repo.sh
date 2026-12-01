#!/bin/sh
# Vrátí repozitář factory/target-shop v Gitea do výchozího stavu (všech 10 vložených chyb),
# např. po mergnutí oprav při demu. Smaže repozitář včetně PR a znovu ho založí z target-shop/.
#
# Použití (z kořene projektu, Gitea musí běžet):  sh gitea/reset-target-repo.sh
set -eu

USER="${GITEA_USER:-factory}"
PASSWORD="${GITEA_PASSWORD:-factory-demo-pass}"
URL="${GITEA_PUBLIC_URL:-http://localhost:3000}"

status=$(curl -s -o /dev/null -w '%{http_code}' -u "$USER:$PASSWORD" -X DELETE "$URL/api/v1/repos/$USER/target-shop")
case "$status" in
    204) echo "Repozitář $USER/target-shop smazán." ;;
    404) echo "Repozitář $USER/target-shop neexistoval." ;;
    *) echo "Smazání selhalo (HTTP $status)." >&2; exit 1 ;;
esac

docker compose run --rm gitea-init
echo "Hotovo. Nové běhy továrny klonují znovu původní e-shop."

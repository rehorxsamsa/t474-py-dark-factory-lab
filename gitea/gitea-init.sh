#!/bin/sh
# Jednorázová inicializace Gitea: uživatel továrny + repozitář target-shop s kódem e-shopu.
# Idempotentní – při dalším `docker compose up` nic nemění.
set -eu

GITEA="gitea --work-path /data/gitea --config /data/gitea/conf/app.ini"
API="http://gitea:3000/api/v1"
REPO="target-shop"

if $GITEA admin user list | awk 'NR>1 {print $2}' | grep -qx "$GITEA_USER"; then
    echo "gitea-init: uživatel $GITEA_USER už existuje"
else
    $GITEA admin user create --admin \
        --username "$GITEA_USER" \
        --password "$GITEA_PASSWORD" \
        --email "$GITEA_EMAIL" \
        --must-change-password=false
    echo "gitea-init: vytvořen uživatel $GITEA_USER"
fi

status=$(curl -s -o /dev/null -w '%{http_code}' -u "$GITEA_USER:$GITEA_PASSWORD" "$API/repos/$GITEA_USER/$REPO")
if [ "$status" = "200" ]; then
    echo "gitea-init: repozitář $GITEA_USER/$REPO už existuje"
    exit 0
fi

curl -fsS -u "$GITEA_USER:$GITEA_PASSWORD" -H 'Content-Type: application/json' \
    -d "{\"name\":\"$REPO\",\"description\":\"Cílový e-shop s vloženými chybami\",\"default_branch\":\"main\",\"private\":false}" \
    "$API/user/repos" >/dev/null

work=$(mktemp -d)
cp -r /seed/target-shop/. "$work/"
find "$work" \( -name '__pycache__' -o -name '.pytest_cache' -o -name '.venv' -o -name '.ruff_cache' \) -prune -exec rm -rf {} +

cd "$work"
export HOME="$work"
git init -q -b main
git config user.name "Dark Factory"
git config user.email "$GITEA_EMAIL"
git add -A
git commit -q -m "Výchozí stav e-shopu"
git push -q "http://$GITEA_USER:$GITEA_PASSWORD@gitea:3000/$GITEA_USER/$REPO.git" main
echo "gitea-init: repozitář $GITEA_USER/$REPO založen a naplněn"

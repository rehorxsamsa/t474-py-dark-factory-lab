#!/bin/sh
# Inicializace Gitea (idempotentní – při dalším `docker compose up` doplní jen to, co chybí):
#  1. správce $GITEA_USER (merge = lidská brána),
#  2. repozitář target-shop s kódem e-shopu,
#  3. robot factory-bot bez admin práv (collaborator s právem zápisu) a jeho access token
#     pro Integrátora → /secrets/gitea-bot-token,
#  4. chráněná větev main: žádný push, merge jen správce a jen se zelenou CI,
#  5. registrační token pro CI runner → /secrets/runner-token.
set -eu

# Jediný krok pod rootem: svazek se secrets patří gitu (UID 1000), pak se práva hned sníží.
if [ "$(id -u)" = "0" ]; then
    chown 1000:1000 /secrets && chmod 700 /secrets
    exec su-exec 1000:1000 /bin/sh "$0" "$@"
fi

GITEA="gitea --work-path /data/gitea --config /data/gitea/conf/app.ini"
API="http://gitea:3000/api/v1"
REPO="target-shop"
BOT="factory-bot"
ADMIN="$GITEA_USER:$GITEA_PASSWORD"
umask 077

user_exists() { $GITEA admin user list | awk 'NR>1 {print $2}' | grep -qx "$1"; }

# 1. správce
if user_exists "$GITEA_USER"; then
    echo "gitea-init: uživatel $GITEA_USER už existuje"
else
    $GITEA admin user create --admin --username "$GITEA_USER" --password "$GITEA_PASSWORD" \
        --email "$GITEA_EMAIL" --must-change-password=false
    echo "gitea-init: vytvořen uživatel $GITEA_USER"
fi

# 2. repozitář s výchozím stavem e-shopu (push ještě před ochranou main)
status=$(curl -s -o /dev/null -w '%{http_code}' -u "$ADMIN" "$API/repos/$GITEA_USER/$REPO")
if [ "$status" = "200" ]; then
    echo "gitea-init: repozitář $GITEA_USER/$REPO už existuje"
else
    curl -fsS -u "$ADMIN" -H 'Content-Type: application/json' \
        -d "{\"name\":\"$REPO\",\"description\":\"Cílový e-shop s vloženými chybami\",\"default_branch\":\"main\",\"private\":false}" \
        "$API/user/repos" >/dev/null
    work=$(mktemp -d)
    cp -r /seed/target-shop/. "$work/"
    find "$work" \( -name '__pycache__' -o -name '.pytest_cache' -o -name '.venv' -o -name '.ruff_cache' \) -prune -exec rm -rf {} +
    (
        cd "$work"
        export HOME="$work"
        git init -q -b main
        git config user.name "Dark Factory"
        git config user.email "$GITEA_EMAIL"
        git add -A
        git commit -q -m "Výchozí stav e-shopu"
        git push -q "http://$ADMIN@gitea:3000/$GITEA_USER/$REPO.git" main
    )
    echo "gitea-init: repozitář $GITEA_USER/$REPO založen a naplněn"
fi

# 3. robot bez admin práv + token pro Integrátora
if user_exists "$BOT"; then
    echo "gitea-init: robot $BOT už existuje"
else
    $GITEA admin user create --username "$BOT" --random-password \
        --email "bot@example.com" --must-change-password=false >/dev/null
    echo "gitea-init: vytvořen robot $BOT (bez admin práv)"
fi
curl -fsS -o /dev/null -u "$ADMIN" -X PUT -H 'Content-Type: application/json' \
    -d '{"permission":"write"}' "$API/repos/$GITEA_USER/$REPO/collaborators/$BOT"

token_ok() {
    [ -s /secrets/gitea-bot-token ] && [ "$(curl -s -o /dev/null -w '%{http_code}' \
        -H "Authorization: token $(cat /secrets/gitea-bot-token)" "$API/user")" = "200" ]
}
if token_ok; then
    echo "gitea-init: token robota je platný"
else
    $GITEA admin user generate-access-token --username "$BOT" \
        --token-name "integrator-$(date +%s)" --scopes "write:repository,read:user" --raw \
        > /secrets/gitea-bot-token
    echo "gitea-init: vygenerován token robota (write:repository)"
fi

# 4. chráněná main
status=$(curl -s -o /dev/null -w '%{http_code}' -u "$ADMIN" "$API/repos/$GITEA_USER/$REPO/branch_protections/main")
if [ "$status" = "200" ]; then
    echo "gitea-init: main už je chráněná"
else
    curl -fsS -o /dev/null -u "$ADMIN" -H 'Content-Type: application/json' -d "{
        \"rule_name\": \"main\",
        \"enable_push\": false,
        \"enable_merge_whitelist\": true,
        \"merge_whitelist_usernames\": [\"$GITEA_USER\"],
        \"enable_status_check\": true,
        \"status_check_contexts\": [\"ci / test*\"],
        \"block_on_outdated_branch\": false
    }" "$API/repos/$GITEA_USER/$REPO/branch_protections"
    echo "gitea-init: main chráněná (bez push, merge jen $GITEA_USER, povinná CI)"
fi

# 5. registrační token pro CI runner (REST API – CLI by volalo interní API na localhost)
if [ -s /secrets/runner-token ]; then
    echo "gitea-init: token runneru už existuje"
else
    runner_token=$(curl -fsS -u "$ADMIN" -X POST "$API/admin/actions/runners/registration-token" \
        | sed -n 's/.*"token":"\([^"]*\)".*/\1/p')
    [ -n "$runner_token" ] || { echo "gitea-init: token runneru se nepodařilo získat" >&2; exit 1; }
    printf '%s\n' "$runner_token" > /secrets/runner-token
    echo "gitea-init: vygenerován registrační token runneru"
fi

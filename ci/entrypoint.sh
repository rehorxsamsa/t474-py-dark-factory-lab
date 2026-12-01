#!/bin/sh
# Zaregistruje runner v Gitea (token vytvoří gitea-init) a spustí ho v host režimu.
set -eu
TOKEN_FILE=/secrets/runner-token
for i in $(seq 1 60); do [ -s "$TOKEN_FILE" ] && break; sleep 2; done
[ -s "$TOKEN_FILE" ] || { echo "ci: chybí registrační token ($TOKEN_FILE)"; exit 1; }
if [ ! -s /data/.runner ]; then
    act_runner register --no-interactive --config /app/config.yaml \
        --instance http://gitea:3000 --token "$(cat "$TOKEN_FILE")" \
        --name ci-t474 --labels "host:host"
fi
exec act_runner daemon --config /app/config.yaml

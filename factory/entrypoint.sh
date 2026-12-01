#!/bin/sh
# Startovní skript kontejnerů factory a worker.
# Migrace spouští jen služba, která má RUN_MIGRATIONS=1 (factory).
set -e

if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
    python manage.py migrate --noinput
fi

exec "$@"

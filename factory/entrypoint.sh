#!/bin/sh
# Startovní skript kontejnerů factory a worker.
# Migrace a seed demo ticketů spouští jen služba, která má RUN_MIGRATIONS=1 (factory).
set -e

if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
    python manage.py migrate --noinput
    python manage.py seed_demo_tickets
fi

exec "$@"

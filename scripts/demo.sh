#!/bin/sh
# Přehraje pět demo ticketů ze záznamu (AGENT_RUNNER=replay) a počká na výsledky.
# Bez modelu a bez API klíče, cena $0. Sandbox, testy, skryté scénáře na stagingu
# i pull requesty v Gitea přitom běží naostro.
# Použití (z kořene projektu, továrna běží):  sh scripts/demo.sh
# Průběh sleduj v dashboardu: http://localhost:8080
set -eu
docker compose exec -T factory python manage.py demo_replay "$@"

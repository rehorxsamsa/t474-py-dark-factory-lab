# 2. Instalace a první běh

## Spuštění

Potřebuješ jen Docker s Compose v2:

```bash
git clone <repozitář> t474-py-dark-factory-lab
cd t474-py-dark-factory-lab
cp .env.example .env        # volitelné; bez .env platí vývojové výchozí hodnoty
docker compose up -d --build
```

První start stáhne a sestaví images. Pak se samo stane:

- migrace databáze a založení pěti demo ticketů ze zadání,
- založení správce `factory` a robota `factory-bot` v Gitea,
- repozitář `factory/target-shop` s kódem e-shopu a chráněnou branchí `main`,
- registrace CI runneru (Gitea Actions).

Hotovo je, když `http://localhost:8080/api/health` vrátí `"ok": true`.

| Adresa | Co tam je |
| --- | --- |
| <http://localhost:8080> | dashboard |
| <http://localhost:8080/metrics> | metriky a srovnání A/B |
| <http://localhost:8080/api/docs> | REST API (Swagger) |
| <http://localhost:3000> | Gitea (`factory` / `factory-demo-pass`) |
| <http://localhost:8081> | Adminer (server `db`, uživatel, heslo i databáze `factory`) |

## Služby

Továrnu tvoří 13 kontejnerů:

| Služba | K čemu je |
| --- | --- |
| `factory` | Django: orchestrátor, dashboard, REST API |
| `worker` | Celery worker, jeden krok běhu = jedna úloha |
| `db`, `redis` | PostgreSQL 16, Redis 7 (broker Celery a zámky) |
| `gitea`, `gitea-init`, `ci` | Git server, jeho inicializace a CI runner |
| `agent-sandbox` | pracovní kopie repa a nástroje agentů (varianta A, pro variantu B spouští testy) |
| `agent-runner` | agent nad Claude Agent SDK (varianta B) |
| `staging` | běžící build e-shopu pro skryté scénáře |
| `egress` | jediná cesta ven: proxy s allowlistem |
| `target-shop` | zdroj e-shopu a jeho testy |
| `adminer` | správa databáze |

## První běh bez modelu

Výchozí `AGENT_RUNNER=fake` nepotřebuje klíč. V dashboardu klikni u libovolného ticketu na **Spustit**. Běh proběhne za pár sekund se skriptovanými agenty a skončí falešným PR. Do Gitea nic nepošle.

Realističtější je **replay** (kapitola 8):

```bash
sh scripts/demo.sh
```

Pět demo ticketů se přehraje ze záznamu, ale sandbox, testy, staging, PR i CI běží naostro.

## První běh s modelem

Do `.env` doplň:

```bash
ANTHROPIC_API_KEY=sk-ant-…
AGENT_RUNNER=api       # varianta A, nebo sdk pro variantu B
GIT_HOSTING=gitea
```

a spusť `docker compose up -d`. Ticket 1 („Sleva 10 % se počítá z ceny s DPH“) projde zhruba za 2–3 minuty a stojí asi $0,21. Strop na jeden běh hlídá `RUN_MAX_COST_USD` (výchozí $5).

## Ověření kódu

Všechny kontroly běží v kontejnerech:

```bash
docker compose exec factory pytest
docker compose exec factory mypy --strict .
docker compose exec factory ruff check .
docker compose exec factory ruff format --check .
docker compose run --rm target-shop pytest
sh scripts/check-guardrails.sh
```

Stejné čtyři kontroly mají i `agent-sandbox`, `agent-runner`, `staging` a `egress`.

## Vyzkoušej si

1. Zadej vlastní ticket přes formulář **Nový ticket** (třeba chybu 4 z `docs/target-bugs.md`: hledání rozlišuje velikost písmen) a sleduj detail běhu.
2. V Adminer najdi tabulky `web_run`, `web_step` a `web_agentcall` a porovnej je s detailem běhu.

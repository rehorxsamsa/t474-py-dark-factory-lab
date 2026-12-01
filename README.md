# Dark Factory Lab (Python)

Agentní pipeline, která z bug-ticketu bez zásahu člověka vyrobí otestovaný pull request. Člověk zadá záměr a schválí merge, kód píšou agenti.

![Architektura](docs/architektura-5-urovni-autonomie-Dan-Shapir.png)

- Zadání: [`docs/zadani.md`](docs/zadani.md)
- Stav práce: [`docs/progress.md`](docs/progress.md)
- Rozhodnutí mimo zadání: [`docs/decisions.md`](docs/decisions.md)

> **Stav:** milník 1 (kostra). Agenti a orchestrátor přibudou v dalších milnících.

## Spuštění

Potřebuješ jen Docker s Compose v2. Python ani další nástroje se na hostiteli neinstalují.

```bash
cp .env.example .env        # volitelné; bez .env se použijí vývojové výchozí hodnoty
docker compose up -d --build
```

Při prvním startu se automaticky provede:
- migrace databáze,
- založení uživatele v Gitea,
- vytvoření repozitáře `target-shop` a nahrání kódu e-shopu.

| Adresa | Co tam je |
| --- | --- |
| http://localhost:8080 | dashboard továrny |
| http://localhost:8080/api/docs | REST API (Swagger) |
| http://localhost:8080/api/health | stav databáze a Redisu |
| http://localhost:3000 | Gitea – přihlášení `factory` / `factory-demo-pass`, repozitář `factory/target-shop` |
| http://localhost:8081 | Adminer – server `db`, uživatel `factory`, heslo `factory`, databáze `factory` |

Porty 8080 a 8081 používají i ostatní projekty ve workspace. Jiný běžící projekt proto nejdřív zastav příkazem `docker compose down`.

Heslo PostgreSQL se nastaví jen při prvním vytvoření volume. Pokud ho později změníš v `.env`, spusť `docker compose down -v`. Smaže to všechna data.

## Ticket přes API

```bash
curl -s -X POST http://localhost:8080/api/tickets \
  -H 'Content-Type: application/json' \
  -d '{"title":"Sleva 10 % se počítá z ceny s DPH",
       "description":"Kód SLEVA10 odečte slevu z ceny s DPH.",
       "steps_to_reproduce":"Klávesnice 1×, kód SLEVA10.",
       "expected_behavior":"Sleva je 10 % z ceny bez DPH."}'
```

Nový ticket dostane stav `new`. Když chybí nebo je prázdné povinné pole, API vrátí `422`.

## Ověření (vše v Dockeru)

```bash
docker compose exec factory pytest
docker compose exec factory mypy --strict .
docker compose exec factory ruff check .
docker compose exec factory ruff format --check .
docker compose run --rm target-shop pytest     # testy cílového e-shopu
```

## Služby

| Služba | Kontejner | Účel |
| --- | --- | --- |
| `factory` | `factory-t474` | Django 5.2 + Django Ninja: dashboard, REST API, později orchestrátor |
| `worker` | `worker-t474` | Celery 5 worker |
| `db` | `db-t474` | PostgreSQL 16 |
| `redis` | `redis-t474` | Redis 7, broker Celery |
| `gitea` | `gitea-t474` | Git server s pull requesty |
| `gitea-init` | `gitea-init-t474` | jednorázová inicializace uživatele a repozitáře |
| `target-shop` | `target-shop-t474` | cílový legacy Flask e-shop s 10 vloženými chybami (seznam v [`docs/target-bugs.md`](docs/target-bugs.md)) |
| `adminer` | `adminer-t474` | správa databáze |

## Struktura

```
factory/        Django projekt (config/, core/ doména bez frameworku, web/, tasks/, tests/)
target-shop/    cílový Flask e-shop + jeho testy
gitea/          inicializační skript Gitea
holdout/        skryté scénáře (od milníku 5)
prompts/        systémové prompty agentů (od milníku 3)
agent-sandbox/  varianta A (milník 3)
agent-runner/   varianta B (milník 4)
docs/           zadání, průběh, rozhodnutí
```

Závislosti spravuje `uv` (`pyproject.toml` + `uv.lock` v `factory/` a `target-shop/`). Lock se aktualizuje taky v kontejneru:

```bash
docker compose run --rm --no-deps -e RUN_MIGRATIONS=0 factory uv lock
```

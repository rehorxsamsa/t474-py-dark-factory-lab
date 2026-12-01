# Dark Factory Lab (Python)

Agentní pipeline, která z bug-ticketu bez zásahu člověka vyrobí otestovaný pull request. Člověk zadá záměr a schválí merge, kód píšou agenti.

![Architektura](docs/architektura-5-urovni-autonomie-Dan-Shapir.png)

- Zadání: [`docs/zadani.md`](docs/zadani.md)
- Stav práce: [`docs/progress.md`](docs/progress.md)
- Rozhodnutí mimo zadání: [`docs/decisions.md`](docs/decisions.md)

> **Stav:** hotové milníky 1 (kostra) a 2 (orchestrátor). Ticket projde celým stavovým automatem až do PR a merge. Agenti jsou zatím skriptovaní (`AGENT_RUNNER=fake`), skuteční agenti nad modelem přijdou v milníku 3. Podrobnosti jsou v [`docs/progress.md`](docs/progress.md).

## Spuštění

Potřebuješ jen Docker s Compose v2. Python ani další nástroje se na hostiteli neinstalují.

```bash
cp .env.example .env        # volitelné; bez .env se použijí vývojové výchozí hodnoty
docker compose up -d --build
```

Při prvním startu se automaticky provede:
- migrace databáze,
- založení 5 demo ticketů ze zadání (ve stavu `new`),
- založení uživatele v Gitea,
- vytvoření repozitáře `target-shop` a nahrání kódu e-shopu.

| Adresa | Co tam je |
| --- | --- |
| http://localhost:8080 | dashboard: běhy, tickety, tlačítko Spustit |
| http://localhost:8080/tickets/new | formulář nového ticketu |
| http://localhost:8080/runs/1 | detail běhu: časová osa, audit agentů, „Schválit a mergnout“ |
| http://localhost:8080/api/docs | REST API (Swagger) |
| http://localhost:8080/api/health | stav databáze a Redisu |
| http://localhost:3000 | Gitea – přihlášení `factory` / `factory-demo-pass`, repozitář `factory/target-shop` |
| http://localhost:8081 | Adminer – server `db`, uživatel `factory`, heslo `factory`, databáze `factory` |

Porty 8080 a 8081 používají i ostatní projekty ve workspace. Jiný běžící projekt proto nejdřív zastav příkazem `docker compose down`.

Heslo PostgreSQL se nastaví jen při prvním vytvoření volume. Pokud ho později změníš v `.env`, spusť `docker compose down -v`. Smaže to všechna data.

## Jak běh funguje

```
Ticket → Triage → Reproduktor → Programátor ⇄ Recenzent → Validátor → PR → Člověk: Schválit a mergnout
```

- **Orchestrátor** (`factory/core/orchestrator.py`) je čistý Python, ne LLM. Každý krok spustí jako jednu Celery úlohu, kontroluje limity (`RUN_MAX_*` v `.env`) a rozhoduje o opakování nebo eskalaci.
- **Test-first:** Programátor se spustí jen po testu, který na původním kódu selhává.
- **Ochrana testů:** patch, který mění testy, se vrátí k přepracování.
- **Audit:** každé volání agenta se uloží (prompt, nástroje, výstup, tokeny, cena, doba) a je vidět v detailu běhu.

## Ticket přes API

```bash
# nový ticket – běh se spustí sám
curl -s -X POST http://localhost:8080/api/tickets \
  -H 'Content-Type: application/json' \
  -d '{"title":"Sleva 10 % se počítá z ceny s DPH",
       "description":"Kód SLEVA10 odečte slevu z ceny s DPH.",
       "steps_to_reproduce":"Klávesnice 1×, kód SLEVA10.",
       "expected_behavior":"Sleva je 10 % z ceny bez DPH."}'

curl -s http://localhost:8080/api/runs/1                 # časová osa a audit běhu
curl -s -X POST http://localhost:8080/api/runs/1/merge   # lidská brána (jen ve stavu pr_open)
curl -s -X POST http://localhost:8080/api/tickets/1/runs # replay ticketu
```

Ticket vznikne ve stavu `new` a hned se spustí jeho běh, takže odpověď už obsahuje stav `triage` a `latest_run_id`. Chybějící nebo prázdné povinné pole vrátí `422`.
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
| `factory` | `factory-t474` | Django 5.2 + Django Ninja: orchestrátor, dashboard, REST API |
| `worker` | `worker-t474` | Celery 5 worker – kroky běhů |
| `db` | `db-t474` | PostgreSQL 16 |
| `redis` | `redis-t474` | Redis 7, broker Celery a zámky běhů |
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

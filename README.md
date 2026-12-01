# Dark Factory Lab (Python)

Agentní pipeline, která z bug-ticketu bez zásahu člověka vyrobí otestovaný pull request. Člověk zadá záměr a schválí merge, kód píšou agenti.

![Architektura](docs/architektura-5-urovni-autonomie-Dan-Shapir.png)

- Zadání: [`docs/zadani.md`](docs/zadani.md)
- Stav práce: [`docs/progress.md`](docs/progress.md)
- Rozhodnutí mimo zadání: [`docs/decisions.md`](docs/decisions.md)

> **Stav:** hotové milníky 1–5. Ticket projde celou továrnou až do skutečného pull requestu v Gitea: Triage, Reproduktor, Programátor a Recenzent jsou agenti nad Claude (varianta A `AGENT_RUNNER=api` nebo B `AGENT_RUNNER=sdk`), Validátor spouští skryté scénáře proti stagingu a Integrátor otevře PR. Merge schvaluje člověk. Výchozí `AGENT_RUNNER=fake` běží bez API klíče (a do Gitea nic neposílá). Výsledky živých ověření jsou v [`docs/progress.md`](docs/progress.md).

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
- **Recenzent** posoudí diff proti specifikaci a může práci vrátit Programátorovi (max. 3 kola).
- **Validátor** (kód, ne model) nasadí původní i opravený e-shop na `staging` a spustí skryté scénáře z `holdout/`, které agenti nikdy nevidí. Projde jen bez regresí a s úplně opravenou skupinou.
- **Integrátor** publikuje změnu jako větev `factory/run-{id}` a otevře PR v Gitea s popisem (specifikace, testy, holdouty, spotřeba, odkaz na běh). Tlačítko **Schválit a mergnout** v detailu běhu PR mergne.
- Po demu vrátí `sh gitea/reset-target-repo.sh` repozitář e-shopu v Gitea do výchozího stavu se všemi chybami.

## Skuteční agenti (varianty A a B)

Do `.env` doplň klíč a přepni runner:

```bash
ANTHROPIC_API_KEY=sk-ant-…   # jen v .env, nikdy v repu
AGENT_RUNNER=api             # varianta A; sdk = varianta B
```

Pak spusť `docker compose up -d`. Model je `claude-opus-5-5`, další volby (`ANTHROPIC_EFFORT`, `AGENT_MAX_TURNS`, `RUN_MAX_COST_USD` …) jsou v `.env.example`.

**Varianta A** (`AGENT_RUNNER=api`):
- Agenti pracují ve službě `agent-sandbox`: každý běh má vlastní kopii repozitáře e-shopu z Gitea.
- Agenti nemají shell, jen 6 pojmenovaných nástrojů podle role:
  - Triage jen čte,
  - Reproduktor smí přidat nový test,
  - Programátor smí měnit jen `shop/`.
- Orchestrátor si v sandboxu sám ověří, že test na původním kódu selhává, že oprava nesáhla na testy a že je celá sada zelená.

**Kde je kód:**
- smyčka tool use: `factory/runners/api_runner.py`
- prompty rolí: `prompts/`

Demo ticket 1 tak projde za ~70 s a ~$0,18.

**Varianta B** (`AGENT_RUNNER=sdk`):
- Stejné role, prompty i pravidla, ale smyčku řídí Claude Agent SDK ve službě `agent-runner`. Ta má vlastní API klíč.
- Agent používá vestavěné nástroje `Read`, `Glob`, `Grep`, `Write` a `Edit`. Shell nemá, pytest, ruff a mypy spouští přes sandbox, takže kód psaný modelem nikdy neběží vedle API klíče.
- Kód je v `agent-runner/runner/`.

**Srovnání A/B:**
- Stejný ticket spustíš oběma variantami přes výběr varianty u tlačítka **Spustit** v dashboardu, nebo `POST /api/tickets/{id}/runs?runner=api|sdk`.
- Varianta je uložená u každého běhu.
- Na demo ticketu 1: A $0,18 / 59 s, B $0,21 / 52 s, obě se stejnou opravou.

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
docker compose exec agent-sandbox pytest       # sandbox agentů (+ mypy --strict, ruff stejně)
docker compose exec agent-runner pytest        # runner varianty B (+ mypy --strict, ruff stejně)
docker compose exec staging pytest             # staging (+ mypy --strict, ruff stejně)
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
| `agent-sandbox` | `agent-sandbox-t474` | pracovní kopie repa a nástroje agentů s allowlistem (bez API klíče) |
| `agent-runner` | `agent-runner-t474` | varianta B: agent nad Claude Agent SDK za interním `POST /run` |
| `staging` | `staging-t474` | sestavený e-shop pod Gunicornem pro skryté scénáře Validátoru |
| `adminer` | `adminer-t474` | správa databáze |

## Struktura

```
factory/        Django projekt (config/, core/ doména bez frameworku, runners/ agenti nad API, web/, tasks/, tests/)
target-shop/    cílový Flask e-shop + jeho testy
gitea/          inicializace Gitea a reset demo repozitáře (reset-target-repo.sh)
holdout/        skryté scénáře Validátoru (YAML), vidí je jen factory/worker
staging/        staging: Gunicorn + řídicí API pro nasazení sestavení
prompts/        systémové prompty agentů (Triage, Reproduktor, Programátor)
agent-sandbox/  varianta A: FastAPI exec API s allowlistem nástrojů
agent-runner/   varianta B: Claude Agent SDK + FastAPI obálka, politika nástrojů
docs/           zadání, průběh, rozhodnutí
```

Závislosti spravuje `uv` (`pyproject.toml` + `uv.lock` v `factory/` a `target-shop/`). Lock se aktualizuje taky v kontejneru:

```bash
docker compose run --rm --no-deps -e RUN_MIGRATIONS=0 factory uv lock
```

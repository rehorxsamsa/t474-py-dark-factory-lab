# Dark Factory Lab (Python)

Agentní pipeline, která z bug-ticketu bez zásahu člověka vyrobí otestovaný pull request. Člověk zadá záměr a schválí merge, kód píšou agenti.

![Architektura](docs/architektura-5-urovni-autonomie-Dan-Shapir.png)

- Zadání: [`docs/zadani.md`](docs/zadani.md)
- Stav práce: [`docs/progress.md`](docs/progress.md)
- Rozhodnutí mimo zadání: [`docs/decisions.md`](docs/decisions.md)

- Tutoriál (9 kapitol, poslední „AI v praxi“): [`docs/tutorial/`](docs/tutorial/README.md) · scénář dema: [`docs/demo.md`](docs/demo.md)
- **Interaktivní tutoriál v jednom souboru:** [`docs/tutorial.html`](docs/tutorial.html). Má menu vlevo, kvíz se skrytými odpověďmi a slovník pojmů za každou kapitolou (162 otázek, 155 pojmů), na konci příloha s technologiemi a verzemi, funkcemi, dovednostmi, triky a 7 zajímavostmi a příloha o architektuře pro seniorního vývojáře. Má hledání a tmavý režim a funguje offline
- **Prezentace:** [`docs/prezentace.pptx`](docs/prezentace.pptx) (17 snímků s poznámkami pro přednášejícího). Generuje ji `tools/presentation/build.js`. Jak aplikaci prezentovat (formáty podle publika, příprava, slidy, živé demo, záložní plán, otázky a odpovědi): [`docs/presentation-app.md`](docs/presentation-app.md)
- Audit (prosinec 2026): [`docs/audit.md`](docs/audit.md)

> **Stav:** hotové milníky 1–7 (MVP) a audit. Naostro továrna opravila všech 10 vložených chyb (každou za $0,12–0,24). Ticket projde celou továrnou až do skutečného pull requestu v Gitea se zelenou CI. Triage, Reproduktor, Programátor a Recenzent jsou agenti nad Claude: varianta A (`AGENT_RUNNER=api`), nebo varianta B (`AGENT_RUNNER=sdk`). Validátor spouští skryté scénáře proti stagingu, Integrátor otevře PR a merge schvaluje člověk. Bez API klíče jde celé demo přehrát ze záznamu (`AGENT_RUNNER=replay`, $0). Výchozí `AGENT_RUNNER=fake` je skriptovaný a do Gitea nic neposílá. Výsledky živých ověření jsou v [`docs/progress.md`](docs/progress.md).

![Domovská stránka dashboardu](docs/img/home.png)

## Spuštění

Potřebuješ jen Docker s Compose v2. Python ani další nástroje se na hostiteli neinstalují.

```bash
cp .env.example .env        # volitelné; bez .env se použijí vývojové výchozí hodnoty
docker compose up -d --build
```

Při prvním startu se automaticky provede:

- migrace databáze,
- založení 5 demo ticketů ze zadání (ve stavu `new`),
- založení správce `factory` a robota `factory-bot` v Gitea,
- vytvoření repozitáře `target-shop`, nahrání kódu e-shopu a ochrana branche `main`,
- registrace CI runneru (Gitea Actions).

| Adresa | Co tam je |
| --- | --- |
| <http://localhost:8080> | dashboard: běhy, tickety, tlačítko Spustit |
| <http://localhost:8080/tickets/new> | formulář nového ticketu |
| <http://localhost:8080/runs/1> | detail běhu: časová osa, audit agentů, stav CI, „Schválit a mergnout“ |
| <http://localhost:8080/metrics> | metriky ze zadání a grafy srovnání variant A/B |
| <http://localhost:8080/api/docs> | REST API (Swagger) |
| <http://localhost:8080/api/health> | stav databáze a Redisu |
| <http://localhost:3000> | Gitea – přihlášení `factory` / `factory-demo-pass`, repozitář `factory/target-shop` |
| <http://localhost:8081> | Adminer – server `db`, uživatel `factory`, heslo `factory`, databáze `factory` |

Porty 8080 a 8081 používají i ostatní projekty ve workspace. Jiný běžící projekt proto nejdřív zastav příkazem `docker compose down`.

Heslo PostgreSQL se nastaví jen při prvním vytvoření volume. Pokud ho později změníš v `.env`, spusť `docker compose down -v`. Smaže to všechna data.

### Aktualizace starší instalace

Instalace z doby před auditem (PostgreSQL 16, volume `db-data`) převede data jedním příkazem. Starý volume zůstane jako záloha:

```bash
sh scripts/upgrade-postgres.sh
```

Gitea 1.27 svou databázi při prvním startu 28.4 převede sama. Zálohu volume `gitea-data` udělej předem, třeba:

```bash
docker run --rm -v t474-py-dark-factory-lab_gitea-data:/data:ro -v "$PWD/backups:/b" alpine tar czf /b/gitea-data.tgz -C /data .
```

## Jak běh funguje

```text
Ticket → Triage → Reproduktor → Programátor ⇄ Recenzent → Validátor → PR → Člověk: Schválit a mergnout
```

- **Orchestrátor** (`factory/core/orchestrator.py`) je čistý Python, ne LLM. Každý krok spustí jako jednu Celery úlohu, kontroluje limity (`RUN_MAX_*` v `.env`) a rozhoduje o opakování nebo eskalaci.
- **Test-first:** Programátor se spustí jen po testu, který na původním kódu selhává.
- **Ochrana testů:** patch, který mění testy, se vrátí k přepracování.
- **Audit:** každé volání agenta se uloží (prompt, nástroje, výstup, tokeny, cena, doba) a je vidět v detailu běhu.
- **Recenzent** posoudí diff proti specifikaci a může práci vrátit Programátorovi (max. 3 kola).
- **Validátor** (kód, ne model) nasadí původní i opravený e-shop na `staging` a spustí skryté scénáře z `holdout/`, které agenti nikdy nevidí. Projde jen bez regresí a s úplně opravenou skupinou.
- **Integrátor** publikuje změnu jako branch `factory/run-{id}` a otevře PR v Gitea s popisem (specifikace, testy, holdouty, spotřeba, odkaz na běh). Tlačítko **Schválit a mergnout** v detailu běhu PR mergne.
- Po demu vrátí `sh gitea/reset-target-repo.sh` repozitář e-shopu v Gitea do výchozího stavu se všemi chybami.

## Demo bez API klíče (replay)

```bash
sh scripts/demo.sh          # přehraje 5 demo ticketů ze záznamu, ~4 minuty, $0
```

- Agenti odpovídají ze záznamu v `factory/recordings/`, model se nevolá.
- Všechno ostatní běží naostro: zápisy jdou přes sandbox s politikou role a orchestrátor ověří červený test, ochranu testů a zelenou sadu. Validátor pustí skryté scénáře na stagingu a Integrátor otevře PR v Gitea, kde proběhne CI.
- Výsledek odpovídá zadání:
  - ticket 1 projde hladce;
  - ticket 2 vrátí Recenzent;
  - u ticketu 3 jsou unit testy zelené, ale skrytý scénář selže a oprava se zopakuje;
  - ticket 4 Triage odmítne;
  - ticket 5 skončí eskalací.
- Záznamy 1, 4 a 5 jsou ze skutečných běhů. Záznamy 2 a 3 jsou **scénované** (napsané pro demo, v dashboardu označené), protože model v živém běhu obě chyby opravil napoprvé.
- Jednotlivý replay spustíš u ticketu volbou „záznam – bez modelu“. Ze skutečného běhu uložíš nový záznam příkazem `docker compose exec factory python manage.py record_run <id>`.
- Pro skutečné PR musí být `GIT_HOSTING=gitea` (výchozí v `.env.example`).
- Scénář prezentace s časy je v [`docs/demo.md`](docs/demo.md). Průvodce pro přednášejícího je v [`docs/presentation-app.md`](docs/presentation-app.md).

![Smyčka holdoutu](docs/img/run-holdout-loop.png)

## Skuteční agenti (varianty A a B)

Do `.env` doplň klíč a přepni runner:

```bash
ANTHROPIC_API_KEY=sk-ant-…   # jen v .env, nikdy v repu
AGENT_RUNNER=api             # varianta A; sdk = varianta B
```

Pak spusť `docker compose up -d`. Model je `claude-opus-5-5`, další volby (`ANTHROPIC_EFFORT`, `AGENT_MAX_TURNS`, `RUN_MAX_COST_USD` …) jsou v `.env.example`. Každá role může mít vlastní model a effort (`ANTHROPIC_MODEL_TRIAGE`, `ANTHROPIC_EFFORT_REVIEWER` …). Stránka Metriky pak ukáže cenu a úspěšnost podle role a modelu.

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
- Stránka **Metriky** (`/metrics`, `GET /api/metrics?period=7d|30d|all`) počítá sedm metrik ze zadání zvlášť pro A, B a dohromady:
  - autonomní úspěšnost
  - schválenost PR
  - lead time
  - cena za opravu
  - holdout pass rate
  - regrese (CI na `main` po merge)
  - kola review
- Falešné běhy a replay se do metrik nepočítají.

![Metriky](docs/img/metrics.png)

## Guardrails

- **Izolace:** `agent-sandbox`, `agent-runner`, `staging`, `egress` a `ci` běží bez root práv, s read-only rootfs, bez capabilities a s limity paměti, CPU a procesů. Docker socket nemá žádný kontejner.
- **Síť:** agenti, sandbox, staging, worker, databáze i Redis jsou jen v interní síti `backend`. Ven vede jen CONNECT proxy `egress` s allowlistem (výchozí `api.anthropic.com:443`).
- **Secrets:** API klíč mají jen `factory`, `worker` a `agent-runner`, nikdy ho nedostane prompt.
- **Gitea:** Integrátor pracuje jako robot `factory-bot` bez admin práv. `main` je chráněná: push do ní nejde a mergovat smí jen správce `factory`, a to až se zelenou CI (Gitea Actions, workflow `target-shop/.gitea/workflows/ci.yml`).
- **Kill switch:** tlačítko **Zastavit továrnu** (nebo `POST /api/kill-switch`) vyprázdní frontu, ukončí běžící kroky a rozpracované běhy eskaluje.
- **Chyby API:** neplatný klíč nebo chybějící oprávnění (401/403) eskaluje běh hned, bez dalších pokusů.
- **Lokální dashboard:** porty `8080`, `3000` a `8081` poslouchají jen na `127.0.0.1`. API odmítne zápisový požadavek z jiné webové stránky (`Origin`, `Sec-Fetch-Site`), takže cizí stránka v prohlížeči neobejde lidskou bránu. Dashboard nemá přihlášení, je určený jen pro lokální lab.
- **Lint jako v CI:** před PR orchestrátor spustí v sandboxu stejný `ruff check shop tests` jako CI.

Kontrola běžící továrny (66 kontrol přes `docker inspect`):

```bash
sh scripts/check-guardrails.sh
```

## Přihlášení (sdílený provoz)

Výchozí lab běží bez přihlášení, jen na `127.0.0.1`. Pro sdílený provoz nastav v `.env`:

```bash
FACTORY_AUTH=1
FACTORY_API_TOKEN=$(openssl rand -hex 32)   # hodnotu vlož do .env
```

Pak `docker compose up -d factory` a založ účet:

```bash
docker compose exec factory python manage.py createsuperuser
```

Dashboard přesměruje na `/login`. API přijme přihlášenou session, nebo hlavičku `Authorization: Bearer <FACTORY_API_TOKEN>`. Bez přihlášení zůstávají jen `/login`, `/api/health` a statické soubory. Mimo vlastní počítač patří před továrnu ještě HTTPS (reverzní proxy).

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
curl -s -X POST "http://localhost:8080/api/tickets/1/runs?runner=replay"  # nový běh ticketu (api, sdk, replay)
```

Ticket vznikne ve stavu `new` a hned se spustí jeho běh, takže odpověď už obsahuje stav `triage` a `latest_run_id`. Chybějící nebo prázdné povinné pole vrátí `422`. S `FACTORY_AUTH=1` přidej ke každému volání `-H "Authorization: Bearer $FACTORY_API_TOKEN"`.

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
docker compose exec egress pytest              # egress proxy (+ mypy --strict, ruff stejně)
sh scripts/check-guardrails.sh                 # guardrails běžící továrny
```

Dokumentace, shell skripty a Dockerfile (jednorázové kontejnery, nic se neinstaluje):

```bash
docker run --rm -v "$PWD:/w:ro" -w /w davidanson/markdownlint-cli2 "**/*.md"
docker run --rm -v "$PWD:/m:ro" -w /m koalaman/shellcheck:stable $(git ls-files '*.sh')
for f in $(git ls-files '*Dockerfile'); do docker run --rm -i hadolint/hadolint < "$f"; done
```

`docs/tutorial.html` se generuje z kapitol v `docs/tutorial/*.md`, kvízů a slovníku v `tools/tutorial/quiz_part*.py` a screenshotů v `docs/img/`. Po změně kapitoly ho vygeneruj znovu. `--check` jen ověří, že je aktuální:

```bash
docker run --rm -u 1000:1000 -v "$PWD:/w" -w /w python:3.13-slim python tools/tutorial/build.py
docker run --rm -u 1000:1000 -v "$PWD:/w:ro" -w /w python:3.13-slim python tools/tutorial/build.py --check
```

Prezentaci `docs/prezentace.pptx` generuje `tools/presentation/build.js` (pptxgenjs, verze zamčené v `package-lock.json`) v jednorázovém kontejneru s Node:

```bash
docker run --rm -u 1000:1000 -v "$PWD:/w" -w /w/tools/presentation -e npm_config_cache=/tmp/npm \
    node:24-slim sh -c "npm ci && node build.js"
```

Poslední výsledky jsou v [`docs/audit.md`](docs/audit.md).

## Služby

| Služba | Kontejner | Účel |
| --- | --- | --- |
| `factory` | `factory-t474` | Django 5.2 LTS + Django Ninja pod Gunicornem (WhiteNoise, knihovny dashboardu v repu, bez CDN): orchestrátor, dashboard, REST API (port 8080 na `127.0.0.1`) |
| `worker` | `worker-t474` | Celery 5 worker – kroky běhů (souběh 4, `WORKER_CONCURRENCY`) |
| `db` | `db-t474` | PostgreSQL 18 (volume `db18-data`) |
| `redis` | `redis-t474` | Redis 8, broker Celery a zámky běhů |
| `gitea` | `gitea-t474` | Gitea 28.4, Git server s pull requesty (port 3000 na `127.0.0.1`) |
| `gitea-init` | `gitea-init-t474` | jednorázová inicializace účtů, repozitáře, ochrany `main` a CI runneru |
| `target-shop` | `target-shop-t474` | cílový legacy Flask e-shop s 10 vloženými chybami (seznam v [`docs/target-bugs.md`](docs/target-bugs.md)) |
| `agent-sandbox` | `agent-sandbox-t474` | pracovní kopie repa a nástroje agentů s allowlistem (bez API klíče) |
| `agent-runner` | `agent-runner-t474` | varianta B: agent nad Claude Agent SDK za interním `POST /run` |
| `staging` | `staging-t474` | build e-shopu pod Gunicornem pro skryté scénáře Validátoru, 3 sloty pro souběžné validace (`STAGING_SLOTS`) |
| `egress` | `egress-t474` | CONNECT proxy s allowlistem, jediná cesta ven |
| `ci` | `ci-t474` | Gitea Actions runner (host režim, bez Docker socketu) |
| `adminer` | `adminer-t474` | správa databáze (port 8081 na `127.0.0.1`) |

## Struktura

```text
factory/        Django projekt (config/, core/ doména bez frameworku, runners/ agenti a replay, recordings/ záznamy pro demo, web/, tasks/, tests/)
target-shop/    cílový Flask e-shop + jeho testy
gitea/          inicializace Gitea a reset demo repozitáře (reset-target-repo.sh)
holdout/        skryté scénáře Validátoru (YAML), vidí je jen factory/worker
staging/        staging: Gunicorn + řídicí API pro deploy buildu
prompts/        systémové prompty agentů (Triage, Reproduktor, Programátor, Recenzent)
egress/         CONNECT proxy s allowlistem
ci/             image Gitea Actions runneru (act_runner, Python s pytest/ruff/mypy)
scripts/        demo.sh (replay dema), check-guardrails.sh
agent-sandbox/  varianta A: FastAPI exec API s allowlistem nástrojů
agent-runner/   varianta B: Claude Agent SDK + FastAPI obálka, politika nástrojů
docs/           zadání, průběh, rozhodnutí, tutoriál (kapitoly + tutorial.html), scénář dema, screenshoty
tools/tutorial/ generátor docs/tutorial.html (build.py, šablona, kvízy a slovník)
tools/presentation/ generátor docs/prezentace.pptx (build.js, pptxgenjs)
```

Závislosti spravuje `uv` (`pyproject.toml` + `uv.lock` v `factory/` a `target-shop/`). Lock se aktualizuje taky v kontejneru:

```bash
docker compose run --rm --no-deps -e RUN_MIGRATIONS=0 factory uv lock
```

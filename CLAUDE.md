# CLAUDE.md

Pokyny pro Claude Code v projektu **t474 – Dark Factory Lab (Python)**: agentní pipeline, která z bug-ticketu bez zásahu člověka vyrobí otestovaný pull request.

- **Kompletní zadání:** [`docs/zadani.md`](docs/zadani.md) — při nejasnosti vždy rozhoduje ono.
- **Architektura:** [`docs/architektura-5-urovni-autonomie-Dan-Shapir.png`](docs/architektura-5-urovni-autonomie-Dan-Shapir.png) — Ticket → Triage → Reproduktor → Programátor ⇄ Recenzent (max. 3 vrácení) → Validátor (holdout na stagingu, při selhání zpět Programátorovi) → Integrátor (PR v Gitea) → Lidská brána → merge do `main`. Překročený limit pokusů, tokenů nebo času kdykoli končí eskalací na člověka, nikdy PR.
- **Stav práce:** [`docs/progress.md`](docs/progress.md), **rozhodnutí mimo zadání:** [`docs/decisions.md`](docs/decisions.md), **audit:** [`docs/audit.md`](docs/audit.md).
- **Stav:** MVP (M1–M7) hotové a auditované. Další práce: rozšíření GitHub (`GitHubHosting`), v2 ze zadání, doporučení z auditu.

Globální pravidla workspace (`../CLAUDE.md`) platí vždy: komunikace česky, nikdy `git push`, branch `main`, kontejnery `<služba>-t474`, web na portu `8080`, Adminer `8081`, vše spouštět v Dockeru.

## Postup práce

1. Pracuj po milnících ze zadání v uvedeném pořadí. Na začátku milníku napiš krátký plán (soubory, moduly, třídy, testy) a počkej na schválení.
2. Milník je hotový, až projdou **ověřovací příkazy** (níže).
3. Po milníku commit ve tvaru `feat(mN): …` (lze rozdělit na více samostatně funkčních commitů), zápis do `docs/progress.md` (co je hotové, co zbývá, známé problémy), pak se zastav a shrň výsledek.
4. Rozhodnutí, které zadání neřeší: zvol nejjednodušší řešení a zapiš ho do `docs/decisions.md` (datum, kontext, rozhodnutí, důvod).
5. Rozšíření GitHub (`GitHubHosting`) neřeš, dokud nejsou hotové všechny milníky MVP.

## Ověřovací příkazy

```bash
docker compose up -d --build
docker compose exec factory pytest
docker compose exec factory mypy --strict .
docker compose exec factory ruff check .
docker compose exec factory ruff format --check .
```

Cílový e-shop má vlastní testy. Jeho chyby jsou záměrné a seznam je v `docs/target-bugs.md`, mimo repozitář e-shopu, aby ho agenti neviděli:

```bash
docker compose run --rm target-shop pytest
```

Sandbox agentů (od M3), runner varianty B (od M4), staging (od M5) a egress proxy (od M6) se ověřují stejnými kontrolami:

```bash
docker compose exec agent-sandbox pytest
docker compose exec agent-sandbox mypy --strict .
docker compose exec agent-sandbox ruff check .
docker compose exec agent-sandbox ruff format --check .
docker compose exec agent-runner pytest
docker compose exec agent-runner mypy --strict .
docker compose exec agent-runner ruff check .
docker compose exec agent-runner ruff format --check .
docker compose exec staging pytest
docker compose exec staging mypy --strict .
docker compose exec staging ruff check .
docker compose exec staging ruff format --check .
docker compose exec egress pytest
docker compose exec egress mypy --strict .
docker compose exec egress ruff check .
docker compose exec egress ruff format --check .
```

Python, `uv`, pytest ani ruff se na hostiteli neinstalují — vše běží v kontejnerech.

Guardrails běžící továrny (Docker socket, rootfs jen pro čtení, capabilities, limity, API klíč, sítě) ověří skript na hostiteli:

```bash
sh scripts/check-guardrails.sh
```

Dokumentace, shell skripty a Dockerfile se kontrolují v jednorázových kontejnerech (konfigurace `.markdownlint-cli2.jsonc`):

```bash
docker run --rm -v "$PWD:/w:ro" -w /w davidanson/markdownlint-cli2 "**/*.md"
docker run --rm -v "$PWD:/m:ro" -w /m koalaman/shellcheck:stable $(git ls-files '*.sh')
```

`docs/tutorial.html` je generovaný (needitovat ručně). Po změně `docs/tutorial/*.md` nebo kvízů ho přegeneruj a ověř:

```bash
docker run --rm -u 1000:1000 -v "$PWD:/w" -w /w python:3.13-slim python tools/tutorial/build.py
docker run --rm -u 1000:1000 -v "$PWD:/w:ro" -w /w python:3.13-slim python tools/tutorial/build.py --check
```

Prezentace `docs/prezentace.pptx` je taky generovaná: `docker run --rm -u 1000:1000 -v "$PWD:/w" -w /w/tools/presentation -e npm_config_cache=/tmp/npm node:24-slim sh -c "npm ci && node build.js"`.

Služby `agent-sandbox`, `agent-runner`, `staging`, `egress` a `ci` mají kód připojený **jen pro čtení** a bez automatického reloadu – po změně jejich kódu je restartuj (`docker compose restart agent-sandbox`). Formátovat se musí v jednorázovém kontejneru s připojením pro zápis:

```bash
docker compose run --rm --no-deps -v "$PWD/agent-sandbox:/w" -w /w agent-sandbox ruff format .
```

## Konvence kódu

- Python 3.13, typové anotace všude, `mypy --strict`, PEP 8 hlídaný `ruff` (lint i format).
- Závislosti přes `uv` (`pyproject.toml` + `uv.lock`); `uv.lock` se verzuje.
- Neměnné hodnotové objekty jako `@dataclass(frozen=True, slots=True)`; vstupy a výstupy API a agentů jako Pydantic v2 modely.
- Doménová logika (`factory/core/`) bez závislosti na Djangu a Celery. Django jen ve views, API routerech, modelech/repozitářích a konfiguraci; Celery jen v tenkých úlohách, které volají doménové služby.
- Rozhraní jako `typing.Protocol`, závislosti předávat konstruktorem (žádné globální singletony).
- Testy orchestrátoru (pytest + pytest-django) používají `FakeAgentRunner`; žádné volání skutečného API v testech.
- Žádné secrets v repu: `.env.example` s prázdnými hodnotami, `.env` v `.gitignore`. `ANTHROPIC_API_KEY` jen v orchestrátoru a runneru, nikdy v promptu.
- Texty UI, dokumentace a tutoriál česky, identifikátory v kódu anglicky.
- **Výjimka:** `target-shop/` je záměrně „legacy“ (bez anotací, ceny ve `float`, globální stav) a je vyřazený z mypy/ruff kontroly továrny. Neopravovat jeho chyby ručně — to je práce továrny.
- `holdout/` se nikdy nepřipojuje do `agent-sandbox` ani `agent-runner`; vidí ho jen Validátor.

## Struktura složek

```text
t474-py-dark-factory-lab/
├── docker-compose.yml
├── .env.example
├── CLAUDE.md
├── docs/           zadani.md, progress.md, decisions.md, audit.md, demo.md, presentation-app.md, tutorial/ (9 kapitol), tutorial.html a prezentace.pptx (generované), img/, architektura (PNG)
├── tools/tutorial/ generátor docs/tutorial.html: build.py, template.html, kvízy a slovník (quiz_part*.py)
├── tools/presentation/ generátor docs/prezentace.pptx: build.js (pptxgenjs, Node jen v Dockeru)
├── factory/        Django projekt: orchestrátor, dashboard, API (služby factory + worker)
│   ├── core/       doména bez frameworku (stavový automat, limity, protokoly)
│   ├── web/        Django app: modely, views, šablony, Ninja API
│   ├── tasks/      Celery úlohy
│   └── config/     Django settings, urls, celery app
├── agent-sandbox/  varianta A: FastAPI exec API s allowlistem
├── agent-runner/   varianta B: Claude Agent SDK + FastAPI obálka
├── target-shop/    cílový Flask e-shop s vloženými chybami
├── holdout/        skryté scénáře (YAML), nepřipojené do sandboxu
└── prompts/        systémový prompt každé role
```

## Docker služby

| Služba | Kontejner | Port hostitele |
| --- | --- | --- |
| `factory` | `factory-t474` | 127.0.0.1:8080 |
| `worker` | `worker-t474` | — |
| `db` | `db-t474` | — |
| `redis` | `redis-t474` | — |
| `gitea` | `gitea-t474` | 127.0.0.1:3000 |
| `gitea-init` | `gitea-init-t474` | — (jednorázová inicializace) |
| `agent-sandbox` | `agent-sandbox-t474` | — (jen interní síť, bez API klíče) |
| `agent-runner` | `agent-runner-t474` | — (jen interní síť; Claude Agent SDK, má API klíč, nemá shell) |
| `staging` | `staging-t474` | — (jen interní síť; sloty e-shopu na 8000–8002, řízení deploye na 9000) |
| `egress` | `egress-t474` | — (CONNECT proxy na 3128; jediná cesta ven, allowlist `api.anthropic.com:443`) |
| `ci` | `ci-t474` | — (Gitea Actions runner v host režimu, bez Docker socketu, jen interní síť) |
| `adminer` | `adminer-t474` | 127.0.0.1:8081 |
| `target-shop` | `target-shop-t474` | — (jen testy a zdroj) |

Gitea: robot `factory-bot` (Integrátor, bez admin práv), chráněná `main` (merge jen správce `factory` se zelenou CI), CI workflow v `target-shop/.gitea/workflows/ci.yml`.

## Bezpečnost a peníze

- Porty hostitele jen na `127.0.0.1` (hlídá `check-guardrails.sh`). Zápisové `/api/` požadavky z cizího `Origin` odmítá `web/middleware.py` – nové API endpointy nesmí tuto ochranu obcházet.
- Živé běhy s modelem (`AGENT_RUNNER=api|sdk`) stojí peníze: spouštěj je jen na výslovný pokyn uživatele s limitem (`RUN_MAX_COST_USD`). Pro demo a ladění orchestrátoru použij `replay` nebo `fake`.
- `GIT_HOSTING=gitea` na zkoušku jen dočasným přepsáním prostředí (`GIT_HOSTING=gitea docker compose up -d factory worker`), uživatelův `.env` neměň.
- Každá brána před PR (červený test, ochrana testů, zelená sada, lint jako v CI, holdout) je v kódu orchestrátoru, ne jen v promptu.
- Volitelné přihlášení `FACTORY_AUTH=1` (Django login, API přes Bearer `FACTORY_API_TOKEN`). Výchozí je vypnuté, takže testy a dokumentace počítají s otevřeným lokálním labem.
- Dashboard nenačítá nic z CDN: knihovny jsou ve `factory/web/static/vendor/` s hashem SRI, test `test_static.py` to hlídá.
- Starší instalace (PostgreSQL 16, volume `db-data`) se převádí skriptem `scripts/upgrade-postgres.sh`. Zálohy patří do `backups/` (v `.gitignore`).

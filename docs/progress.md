# Průběh projektu

| Milník | Stav |
| --- | --- |
| 1. Kostra | ✅ hotovo (2026-12-01) |
| 2. Orchestrátor | ⏳ další na řadě |
| 3. Varianta A (`ApiAgentRunner` + `agent-sandbox`) | — |
| 4. Varianta B (`AgentSdkRunner` + `agent-runner`) | — |
| 5. Recenzent, Validátor + holdout, Integrátor | — |
| 6. Guardrails | — |
| 7. Dashboard, metriky, replay, tutoriál | — |

## Milník 1 – kostra (2026-12-01)

### Hotovo
- **Docker Compose** se službami `factory`, `worker`, `db`, `redis`, `gitea`, `gitea-init`, `target-shop` a `adminer`. Kontejnery se jmenují `<služba>-t474`, porty jsou 8080, 8081 a 3000.
- **Django 5.2 + Django Ninja:**
  - `POST/GET /api/tickets`, `GET /api/tickets/{id}`, `GET /api/health` (DB a Redis)
  - úvodní stránka se seznamem ticketů
  - automatické migrace při startu
- **Doména `factory/core/`** bez Djanga: `TicketStatus` se všemi stavy ze zadání, `HealthService` s rozhraním `HealthCheck` (`typing.Protocol`).
- **Celery 5 worker** s brokerem Redis a úlohou `factory.ping`.
- **Gitea** s automatickou inicializací: uživatel `factory` a repozitář `factory/target-shop` s kódem e-shopu. Inicializace je idempotentní.
- **Cílový e-shop** (Flask, starší styl) má 10 vložených chyb včetně demo ticketů 1–3. Každou chybu jsem ověřil v kontejneru, seznam je v `docs/target-bugs.md`. Základních 17 testů je zelených.
- **Dokumentace:** `CLAUDE.md`, `README.md`, `docs/decisions.md` (D1–D19).

### Ověření (vše v Dockeru)
| Příkaz | Výsledek |
| --- | --- |
| `docker compose up -d --build` | všechny služby běží, `/api/health` je OK |
| `docker compose exec factory pytest` | 26 passed |
| `docker compose exec factory mypy --strict .` | bez chyb (26 souborů) |
| `docker compose exec factory ruff check .` | bez chyb |
| `docker compose exec factory ruff format --check .` | 26 souborů naformátováno |
| `docker compose run --rm target-shop pytest` | 17 passed |
| čistý klon bez `.env`, nová volumes | health OK za 27 s, Gitea repozitář naplněný, ticket vytvořen, worker vrátil `pong`, všechny kontroly zelené, druhý start Gitea je idempotentní |
| první commit samostatně (bez Celery) | 24 passed, mypy, ruff i format OK |

### Zbývá (další milníky)
- M2: stavový automat (`python-statemachine`), Celery úlohy kroků, ukládání běhů a kroků, protokoly `AgentRunner` a `GitHosting`, `FakeAgentRunner`, formulář pro zadání ticketu.
- Seed demo ticketů 1–5 (podle akceptačního kritéria má proběhnout automaticky) přijde s M2.

### Známé problémy a poznámky
- Django zatím běží přes `runserver` (D6). Gunicorn se stagingem přijde v M5.
- Docker Hub i ghcr.io na tomhle stroji (WSL) občas vrátí chybu credential helperu. Image jsou v lokální cache a `ghcr.io/astral-sh/uv:0.13.10` je lokálně otagovaný. Na čistém stroji se stáhnou normálně.
- Bootstrap se načítá z CDN, takže dashboard bez internetu nemá styly.
- Heslo PostgreSQL se po prvním startu nedá změnit jen přes `.env` (viz README).

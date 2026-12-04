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
| `db`, `redis` | PostgreSQL 18, Redis 8 (broker Celery a zámky) |
| `gitea`, `gitea-init`, `ci` | Git server, jeho inicializace a CI runner |
| `agent-sandbox` | pracovní kopie repa a nástroje agentů (varianta A, pro variantu B spouští testy) |
| `agent-runner` | agent nad Claude Agent SDK (varianta B) |
| `staging` | běžící build e-shopu pro skryté scénáře |
| `egress` | jediná cesta ven: proxy s allowlistem |
| `target-shop` | zdroj e-shopu a jeho testy |
| `adminer` | správa databáze |

### Schéma kontejnerů

```mermaid
flowchart TB
    host(["Hostitel: prohlížeč, porty jen na 127.0.0.1"])
    internet(["Internet: api.anthropic.com:443"])
    subgraph public["síť public"]
        factory["factory :8080<br/>Django, orchestrátor, API"]
        adminer["adminer :8081"]
        gitea["gitea :3000<br/>Git, PR, Actions"]
        egress["egress :3128 🔒<br/>CONNECT proxy s allowlistem"]
    end
    subgraph backend["síť backend (internal: true)"]
        worker["worker<br/>Celery: kroky běhu"]
        db[("db<br/>PostgreSQL 18")]
        redis[("redis<br/>broker Celery")]
        runner["agent-runner 🔒<br/>Claude Agent SDK"]
        sandbox["agent-sandbox 🔒<br/>pracovní kopie, nástroje"]
        staging["staging 🔒<br/>build e-shopu, holdout"]
        ci["ci 🔒<br/>Actions runner"]
        init["gitea-init<br/>jednorázová inicializace"]
        shop["target-shop<br/>zdroj e-shopu a testy"]
    end
    host -- 8080 --> factory
    host -- 8081 --> adminer
    host -- 3000 --> gitea
    factory -- úlohy --> redis
    factory -- SQL --> db
    adminer -- SQL --> db
    worker -- úlohy --> redis
    worker -- SQL --> db
    worker -- "POST /run" --> runner
    worker -- exec --> sandbox
    worker -- "deploy, holdout" --> staging
    worker -- PR --> gitea
    runner -- testy --> sandbox
    sandbox -- clone --> gitea
    ci -- "úlohy CI" --> gitea
    init -.-> gitea
    sandbox -. "sandbox-work (ro)" .-> staging
    runner -- HTTPS --> egress
    egress -- 443 --> internet
```

Schéma ukazuje, kdo s kým smí mluvit. Kontejnery jsou rozdělené do dvou sítí Compose:

- **`public`** je obyčejná síť s cestou ven. Jsou v ní jen čtyři kontejnery, které na schématu leží na hranici, protože jsou zároveň v síti `backend`: `factory`, `adminer` a `gitea` vystavují porty hostiteli, `egress` je jediná brána do internetu.
- **`backend`** má `internal: true`, takže z ní nevede žádná cesta ven. Agenti, sandbox, staging, CI, databáze i Redis jsou jen tady. Ani kód podstrčený agentovi promptem tak nic nepošle mimo továrnu.

Porty hostitele jsou svázané s `127.0.0.1` (`8080` dashboard, `3000` Gitea, `8081` Adminer). Z jiného stroje v síti se k továrně nikdo nepřipojí.

Jeden běh projde schématem takto:

1. Klik v dashboardu `factory` založí běh a pošle první krok do fronty v `redis`.
2. `worker` si krok vezme, stav ukládá do `db` a podle role volá agenta: ve variantě A přímo Messages API (přes `egress`) a nástroje v `agent-sandbox`, ve variantě B `POST /run` na `agent-runner`. Runner má API klíč, ale nemá shell: testy, ruff a mypy pouští přes `agent-sandbox`, který klíč nemá.
3. `agent-sandbox` si repozitář e-shopu klonuje z `gitea` do volume `sandbox-work`. Hotový build z něj čte `staging` jen pro čtení a Validátor proti němu pouští skryté scénáře.
4. Integrátor ve `worker` založí v `gitea` pull request a `ci` na něm spustí testy. Merge do `main` zůstává na člověku.

Oranžově orámované kontejnery (🔒) spouštějí kód, kterému továrna nevěří (výstup modelu, kód z PR, provoz ven). Mají rootfs jen pro čtení, `cap_drop: [ALL]`, `no-new-privileges` a limity paměti, CPU a procesů. Žádný kontejner nemá Docker socket. `gitea-init` po prvním startu doběhne a skončí, `target-shop` slouží jen jako zdroj e-shopu a k jeho testům.

Generátor tutoriálu porovnává schéma s `docker-compose.yml`. Když přibude nebo zmizí služba a schéma se neupraví, build tutoriálu selže.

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

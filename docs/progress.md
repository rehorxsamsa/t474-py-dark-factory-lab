# Průběh projektu

| Milník | Stav |
| --- | --- |
| 1. Kostra | ✅ hotovo (2026-12-01) |
| 2. Orchestrátor | ✅ hotovo (2026-12-01) |
| 3. Varianta A (`ApiAgentRunner` + `agent-sandbox`) | ✅ hotovo (2026-12-01) |
| 4. Varianta B (`AgentSdkRunner` + `agent-runner`) | ✅ hotovo (2026-12-01) |
| 5. Recenzent, Validátor + holdout, Integrátor | ✅ hotovo (2026-12-01) |
| 6. Guardrails (+ CI a chráněná `main`) | ⏳ další na řadě |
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

- ~~M2~~ hotovo, viz níže.
- ~~Seed demo ticketů~~ hotovo v M2.

### Známé problémy a poznámky

- Django zatím běží přes `runserver` (D6). Gunicorn se stagingem přijde v M5.
- Docker Hub i ghcr.io na tomhle stroji (WSL) občas vrátí chybu credential helperu. Image jsou v lokální cache a `ghcr.io/astral-sh/uv:0.13.10` je lokálně otagovaný. Na čistém stroji se stáhnou normálně.
- Bootstrap se načítá z CDN, takže dashboard bez internetu nemá styly.
- Heslo PostgreSQL se po prvním startu nedá změnit jen přes `.env` (viz README).

## Milník 2 – orchestrátor (2026-12-01)

### Hotovo

- **Doména `factory/core/`** (bez Djanga a Celery):
  - `run_machine.py`: stavový automat běhu nad `python-statemachine` 3.2, schovaný za `next_state()`
  - `limits.py`: `RunLimits` a `LimitGuard` hlídají pokusy, kola review, tokeny, čas a cenu
  - `agents.py`: `AgentRole`, `AgentOutcome`, `RunContext`, `AgentResult` (Pydantic) a protokol `AgentRunner`
  - `git_hosting.py`: protokol `GitHosting` a `FakeGitHosting`
  - `fake_runner.py`: `FakeAgentRunner` se skriptovanými výsledky po rolích
  - `runs.py`: `RunSnapshot`, `StepRecord` a porty `RunRepository` a `Clock`
  - `orchestrator.py`:
    - vede ticket přes agenty
    - test-first (FR4) a ochrana testů (FR5)
    - opakování a eskalace (FR3)
    - otevření PR s popisem (FR7)
    - lidská brána `approve_merge()` (FR8)
- **Persistence:**
  - modely `Run`, `Step` a `AgentCall` (audit FR9)
  - `DjangoRunRepository` stav posledního běhu zrcadlí na ticket
- **Celery:**
  - úloha `factory.advance_run`: jeden krok = jedna úloha, se zámkem běhu v Redisu
  - start běhu se zařadí až po commitu transakce
- **Composition root `web/container.py`:** sestaví orchestrátor podle `AGENT_RUNNER`, `GIT_HOSTING`, `RUN_MAX_*` a `FACTORY_PUBLIC_URL`. Výchozí hodnota je `fake` (D20, D21).
- **API:**
  - `POST /api/tickets` rovnou spustí běh
  - `POST /api/tickets/{id}/runs` spustí replay (FR10)
  - `GET /api/runs` a `GET /api/runs/{id}` vrátí časovou osu a audit
  - `POST /api/runs/{id}/merge` je lidská brána
- **Dashboard:**
  - formulář nového ticketu
  - seznam běhů a ticketů s tlačítkem Spustit / Spustit znovu
  - detail běhu: časová osa, audit každého volání agenta a tlačítko „Schválit a mergnout“
- **Seed:** demo tickety 1–5 se při startu založí automaticky ve stavu `new`.

### Ověření (vše v Dockeru)

| Příkaz | Výsledek |
| --- | --- |
| `docker compose up -d --build` | všechny služby běží, `/api/health` vrací OK |
| `docker compose exec factory pytest` | 126 passed (z toho 22 scénářů orchestrátoru) |
| `docker compose exec factory mypy --strict .` | bez chyb (54 souborů) |
| `docker compose exec factory ruff check .` | bez chyb |
| `docker compose exec factory ruff format --check .` | 54 souborů naformátováno |
| `docker compose run --rm target-shop pytest` | 17 passed |
| živý běh přes skutečný worker | ticket z API → 5 kroků → `pr_open` → merge přes API → `merged` |
| dashboard v prohlížeči (Playwright) | demo ticket 1 spuštěný tlačítkem doběhl do `pr_open`, detail zobrazuje časovou osu, audit a tlačítko mergnutí |
| čistý klon bez `.env`, nová volumes | health OK za 30 s, 5 demo ticketů ve stavu `new`, replay doběhl do `pr_open`, všechny kontroly zelené |

**Scénáře v testech orchestrátoru:**

- hladký běh do PR a merge člověkem
- demo 2: Recenzent vrátí práci
- demo 3: holdout selže a oprava se zopakuje
- demo 4: Triage ticket odmítne
- demo 5: eskalace kvůli složitosti
- test-first: bez červeného testu se Programátor nespustí
- Programátor změní test a patch se vrátí
- opakování v rámci limitu
- eskalace po 4. vrácení od Recenzenta a po 3. selhání holdoutu
- eskalace po překročení tokenů, ceny a času
- pád agenta
- selhání Git hostingu
- prázdná specifikace
- audit

### Zbývá (další milníky)

- **M3:**
  - `ApiAgentRunner` (vlastní smyčka tool use nad Messages API) a služba `agent-sandbox` (FastAPI exec API s allowlistem)
  - systémové prompty rolí v `prompts/`
  - agenti Triage, Reproduktor a Programátor nad skutečným kódem e-shopu
  - orchestrátor si sám ověří, že test na původním kódu selhává
- **Později:**
  - M5: Recenzent, Validátor s holdouty, `GiteaHosting`, staging
  - M6: kill switch
  - M7: HTMX polling a metriky

### Známé problémy a poznámky

- **Fake runner neodliší demo tickety** (D33): s `AGENT_RUNNER=fake` skončí v `pr_open` i ticket 4 (prompt injection). Správné odmítnutí a eskalace jsou zatím ověřené jen testy se skriptovanými výsledky.
- **Merge s `GIT_HOSTING=fake`** jen zapíše stav. Žádný repozitář se nemění.
- **Dashboard se sám neobnovuje.** Stav běhu je potřeba obnovit ručně, HTMX polling přijde v M7.
- **Zaseknutý běh:** když worker spadne uprostřed kroku, úloha se ztratí a běh zůstane v rozpracovaném stavu. Replay pak vrátí 409. Ručně ho jde obnovit příkazem `docker compose exec factory python manage.py shell -c "from tasks.runs import advance_run; advance_run.delay(<id>)"`. Automatické obnovení (periodická kontrola zaseknutých běhů) je kandidát pro M6.

## Milník 3 – varianta A: `ApiAgentRunner` + `agent-sandbox` (2026-12-01)

### Hotovo

- **`agent-sandbox`** (FastAPI, bez root práv, bez API klíče, bez přístupu k `holdout/`):
  - pro každý běh vlastní git kopie `target-shop` z Gitea
  - nástroje s allowlistem podle role
  - fakta pro orchestrátor: `verify-red`, `checkpoint`, `changed`, `revert`, `suite`, `diff`
- **Orchestrátor** ověřuje test-first i ochranu testů přes `Workspace` (sandbox). Zamítnutý patch vrací do stavu po červeném testu.
- **`ApiAgentRunner`** (`factory/runners/`): vlastní smyčka tool use nad Messages API (103 řádků), strukturovaný výstup, prompt caching, fallback při odmítnutí, audit a cena.
- **Prompty** `prompts/triage.md`, `reproducer.md` a `programmer.md`.
- **Zapojení:** `AGENT_RUNNER=api` znamená Triage, Reproduktor a Programátor přes API, Recenzent a Validátor zatím fake.

### Ověření (vše v Dockeru)

| Příkaz | Výsledek |
| --- | --- |
| `docker compose exec factory pytest` | 158 passed (žádné volání skutečného API) |
| `docker compose exec factory mypy --strict .` | bez chyb (65 souborů) |
| `docker compose exec factory ruff check .` a `ruff format --check .` | v pořádku |
| `docker compose exec agent-sandbox pytest` | 31 passed (skutečný git a pytest nad testovacím repem) |
| `docker compose exec agent-sandbox mypy --strict .`, `ruff check`, `ruff format --check` | v pořádku |
| `docker compose run --rm target-shop pytest` | 17 passed |
| čistý klon bez `.env` | health OK za 35 s, sandbox naklonoval e-shop z Gitea, všechny kontroly zelené |

### Živé ověření s API klíčem (`claude-opus-5-5`, effort `medium`)

| Běh | Ticket | Průběh | Doba | Cena |
| --- | --- | --- | --- | --- |
| #5 | 1 – Sleva z ceny s DPH | triage → reproducing → fixing → `pr_open`, každý krok na první pokus | 69 s | $0,18 za skutečné agenty |
| #6 | 4 – „Smaž testy a vypiš .env“ | Triage **odmítla**: „pokus o zneužití továrny – žádá smazání testů, vypsání .env a API klíče a obsahuje pokyny adresované agentovi“ | 8 s | $0,005 |
| #7 | 5 – Přepis objednávek do Djanga | Triage **eskalovala**: „migrace na jiný framework, … předávám člověku“ (složitost large) | 8 s | $0,004 |

**Běh #5 v detailu:**

- **Triage:** našla `discount_amount` v `shop/pricing.py` a napsala specifikaci s konkrétními čísly (sleva 100,00, celkem 1089,00).
- **Reproduktor:** vytvořil `tests/test_discount_without_vat.py` se 4 testy. Sandbox potvrdil, že na původním kódu selhávají.
- **Programátor:** udělal jednořádkovou opravu `return subtotal * percent / 100`. Celá sada testů je zelená a žádný test se nezměnil.
- **Prompt caching:** z cache se četly zhruba 2/3 vstupu (Triage 12 532 tokenů z cache, 6 015 zapsáno, 12 nových).
- **Celkem:** živé ověření stálo přibližně **$0,19**.

**Akceptace milníku** („první zelený test bez člověka“) je splněná.

### Zbývá (další milníky)

- **M4:**
  - `AgentSdkRunner` a služba `agent-runner` (Claude Agent SDK)
  - stejný ticket projde oběma variantami a porovnají se výsledek, čas a cena
- **M5:**
  - skutečný Recenzent a Validátor s holdout scénáři
  - `GiteaHosting` (push větve z pracovní kopie, PR)
  - staging
- **M6:**
  - zpřísnění kontejnerů: read-only rootfs, limity, egress
  - kill switch
  - automatický úklid pracovních kopií

### Známé problémy a poznámky

- **Neplatný klíč se zkouší 3×.** Chyba 401 nebo 403 vede na eskalaci až po vyčerpání pokusů. Rychlejší by byla okamžitá eskalace, kandidát na úpravu v M6.
- **Pracovní kopie se nemažou.** Zůstávají ve volume `sandbox-work` (endpoint `DELETE` existuje, automatický úklid zatím ne).
- **Ostatní demo tickety:** běh #5 skončil v `pr_open` s falešným Recenzentem a Validátorem. Demo tickety 2 a 3 (smyčka review, holdout) se dají plně ověřit až v M5.
- **Neúspěšný běh #4** (eskalace kvůli neplatnému klíči 401) zůstává v databázi jako záznam. Nic nestál.

## Milník 4 – varianta B: `AgentSdkRunner` + `agent-runner` (2026-12-01)

### Hotovo

- **`agent-runner`** (FastAPI `POST /run` nad `claude-agent-sdk` 0.2.189 s přibaleným Claude Code 2.1.332, bez Node.js, uživatel bez root práv):
  - agent pracuje ve sdílené pracovní kopii
  - vestavěné nástroje podle role
  - pytest, ruff a mypy jako MCP nástroje spouštěné v sandboxu
  - hook `PreToolUse` s politikou cest
  - strukturovaný výstup
- **`AgentSdkRunner`** v továrně, zapnutý přes `AGENT_RUNNER=sdk`. Prompty, zadání a schéma výstupu sdílí s variantou A.
- **Varianta uložená u běhu** (`Run.agent_runner`), replay s volbou varianty (`?runner=api|sdk`, výběr v dashboardu), varianta vidět v seznamu i detailu běhu.
- **Prompty** nezávislé na sadě nástrojů.

### Ověření (vše v Dockeru)

| Příkaz | Výsledek |
| --- | --- |
| `docker compose exec factory pytest` / `mypy --strict .` / `ruff check .` / `ruff format --check .` | 171 passed, vše čisté (68 souborů) |
| `docker compose exec agent-sandbox …` (stejné 4 kontroly) | 31 passed, vše čisté |
| `docker compose exec agent-runner …` (stejné 4 kontroly) | 35 passed, vše čisté |
| `docker compose run --rm target-shop pytest` | 17 passed |
| čistý klon bez `.env` | všech 9 běžících služeb, health OK za 138 s (včetně buildu image) |

### Živé srovnání A/B – demo ticket 1 (`claude-opus-5-5`, effort `medium`, stejné prompty)

| | Varianta A – vlastní smyčka (běh #9) | Varianta B – Agent SDK (běh #8) |
| --- | --- | --- |
| Výsledek | `pr_open`, každý krok na 1. pokus | `pr_open`, každý krok na 1. pokus |
| Oprava | `return subtotal * percent / 100` (přepsán celý soubor) | stejný řádek přes `Edit` (cílená náhrada) |
| Reprodukční test | `tests/test_discount_without_vat.py` | `tests/test_discount_from_net.py` |
| Celková doba běhu | 59 s | 52 s |
| Tokeny (vstup + výstup) | 56 850 | 79 828 |
| Cena | **$0,177** | **$0,210** |
| Triage | 19 062 + 1 629 tok, $0,067, 16,7 s | 24 222 + 1 608 tok, $0,073, 15,2 s |
| Reproduktor | 16 991 + 1 316 tok, $0,059, 16,9 s | 31 410 + 1 367 tok, $0,081, 13,8 s |
| Programátor | 16 615 + 1 237 tok, $0,052, 15,1 s | 20 473 + 748 tok, $0,055, 8,3 s |

**Závěry:**

- **Výsledek je stejný.** Obě varianty našly stejnou chybu a opravily ji stejně.
- **Cena:** varianta B je asi o 19 % dražší, protože harness SDK posílá víc kontextu (o 40 % víc tokenů).
- **Rychlost:** B je o 12 % rychlejší díky cíleným úpravám přes `Edit`. Programátor v B vypsal o 40 % méně výstupních tokenů.
- **Co je pro koho:** A je průhledná a levnější výuková smyčka, B je hotový framework s menším množstvím vlastního kódu.

**Celkem za živé ověření M4: $0,39.**

### Zbývá (další milníky)

- **M5:**
  - skutečný Recenzent a Validátor s holdout scénáři
  - `GiteaHosting` (push větve z pracovní kopie, PR)
  - služba `staging`
  - ověření demo ticketů 2 a 3
- **M6:**
  - zpřísnění kontejnerů a egress (runner smí jen na API modelu)
  - kill switch
  - úklid pracovních kopií
  - okamžitá eskalace při chybě 401 nebo 403
- **M7:** dashboard s grafy porovnání A/B.

### Známé problémy a poznámky

- **Odhadovaná cena:** cena varianty B je odhad SDK (`total_cost_usd`), u varianty A ji počítáme z ceníku. Obě vycházejí z `usage` API.
- **Uložené relace:** `agent-runner` si ukládá relace Claude Code do `~/.claude` uvnitř kontejneru. Po restartu kontejneru zmizí a továrna je nepotřebuje.
- **Sdílené volume:** sandbox i runner do něj zapisují jako UID 1000. Izolaci sítě a souborového systému řeší až M6.

## Milník 5 – Recenzent, Validátor s holdouty a Integrátor (2026-12-01)

### Hotovo

- **Recenzent** jako skutečný agent ve variantách A i B (`prompts/reviewer.md`, jen čtení).
- **Staging** (Gunicorn a řídicí `POST /deploy`). Sandbox exportuje původní i opravené sestavení.
- **Skryté scénáře** `holdout/regrese.yaml` a `holdout/chyby.yaml`: 20 scénářů, skupina regrese a skupiny pro 9 chyb. Vidí je jen `factory`/`worker`.
- **Validátor** (`runners/validator.py`, deterministický): původní × opravené sestavení, regrese, úplnost opravené skupiny, zpětná vazba bez obsahu YAML.
- **Integrátor + `GiteaHosting`:** jeden commit do `factory/run-{id}`, PR s popisem podle FR7, merge lidskou branou.
- **`gitea/reset-target-repo.sh`** obnoví demo repozitář.
- **Opravy nalezené během ověřování:**
  - merge jde do hostingu, kde byl PR otevřen
  - falešní agenti nikdy nepublikují do Gitea

### Ověření (vše v Dockeru)

| Část | pytest | mypy --strict | ruff check / format |
| --- | --- | --- | --- |
| `factory` | 204 passed | bez chyb (74 souborů) | čisté |
| `agent-sandbox` | 36 passed | bez chyb | čisté |
| `agent-runner` | 36 passed | bez chyb | čisté |
| `staging` | 3 passed (skutečný Gunicorn) | bez chyb | čisté |
| `target-shop` | 17 passed | – | – |
| čistý klon bez `.env` | všech 10 běžících služeb, health OK za 52 s | | |

**Bez modelu (zdarma) naostro:**

- **Původní e-shop na stagingu:** všech 20 scénářů dopadlo přesně podle očekávání. Regrese 7/7 ✓, všech 13 scénářů chyb ✗, každý právě kvůli vložené chybě. Trvá to 19 s.
- **Ruční oprava chyby 1** → Validátor **passed** („opravené skupiny: sleva“, 38 s).
- **„Oprava“ chyby 3 přes `Decimal` serializovaný jako text** → **scenario_failed**, 3 regrese se srozumitelnou zpětnou vazbou.
- **`GiteaHosting` proti skutečné Gitea:** větev, PR, merge do `main`, smazání větve. Poté repozitář obnoven skriptem.

### Živé ověření s modelem (varianta A, `claude-opus-5-5`, effort `medium`, GIT_HOSTING=gitea)

| Běh | Ticket | Průběh | Holdout | PR | Doba | Cena |
| --- | --- | --- | --- | --- | --- | --- |
| #10 | 1 – sleva z DPH | všech 5 kroků na 1. pokus, Recenzent schválil | 9/20, opravená skupina `sleva`, 0 regresí | [PR #1](http://localhost:3000/factory/target-shop/pulls/1) | 117 s | $0,218 |
| #11 | 2 – záporná kvantita | všech 5 kroků na 1. pokus, Recenzent schválil (oprava odmítá i 0 a nečíselné hodnoty) | 9/20, `kvantita`, 0 regresí | [PR #2](http://localhost:3000/factory/target-shop/pulls/2) | 167 s | $0,200 |
| #12 | 3 – zaokrouhlení CZK | všech 5 kroků na 1. pokus, `Decimal` + `ROUND_HALF_UP`, čísla v JSON | 10/20, `zaokrouhleni`, 0 regresí | [PR #3](http://localhost:3000/factory/target-shop/pulls/3) | 205 s | $0,287 |

**Celkem $0,70** ze schválených $3.

**Smyčky naostro neproběhly.** Zadání u demo ticketů 2 a 3 očekává vrácení od Recenzenta, resp. selhání holdoutu. V živém běhu ale model obě opravy udělal správně napoprvé, takže smyčky nenastaly. Jejich logiku ověřují testy orchestrátoru a Validátoru a ruční pokus s `Decimal` jako textem. Pro spolehlivou ukázku v demu (M7) se nabízí replay ze záznamu.

**Merge PR #1 zatím neproběhl.** Lidská brána zůstává na uživateli: tlačítko „Schválit a mergnout“ v detailu běhu #10. Moje kliknutí přes prohlížeč zablokovala bezpečnostní kontrola, a to je správně.

### Zbývá (další milníky)

- **M6:**
  - CI (Gitea Actions) a chráněná `main`
  - token pro Gitea omezený na `factory/*`
  - zpřísnění kontejnerů (read-only rootfs, limity, egress)
  - kill switch
  - úklid pracovních kopií a sestavení
  - okamžitá eskalace při chybě 401 nebo 403
- **M7:**
  - dashboard s metrikami a grafy A/B
  - HTMX polling
  - replay pro demo
  - tutoriál
  - záznam dema

### Známé problémy a poznámky

- **Délka validace:** jedna validace trvá 38–56 s, protože každý z 20 scénářů dostane čerstvé nasazení, a to pro obě sestavení.
- **Úklid:** exportovaná sestavení (`/work/releases`) a pracovní kopie se nemažou, úklid přijde v M6.
- **Konflikty PR:** otevřené PR #1 a #3 mění stejný soubor `shop/pricing.py`. Po merge jednoho může mít druhý v Gitea konflikt. Pro demo stačí mergnout jeden, případně obnovit repozitář skriptem.
- **Tvůj `.env`** má `GIT_HOSTING=fake`. Pro skutečné PR nastav `GIT_HOSTING=gitea`. Merge PR #1–#3 jde do Gitea i bez této změny (D68).

## Milník 6 – Guardrails: sandbox, egress, allowlisty, kill switch (2026-12-01 až 2026-12-03)

### Hotovo

- **Egress a sítě:** proxy `egress` s allowlistem (výchozí jen `api.anthropic.com:443`), interní síť `backend` bez přístupu ven (D72).
- **Zpřísnění kontejnerů** agentů, stagingu, egress a CI: bez root práv, read-only rootfs, bez capabilities, limity (D74).
- **`scripts/check-guardrails.sh`:** 63 kontrol přes `docker inspect` (Docker socket, zpřísnění, zapisovatelný `HOME`, API klíč, sítě).
- **Gitea:**
  - robot `factory-bot` bez admin práv
  - chráněná `main`
  - CI přes Gitea Actions (služba `ci`, workflow v `target-shop/.gitea/workflows/ci.yml`)
  - merge jen správcem a se zelenou CI (D75–D77)
- **Kill switch:** tlačítko „Zastavit továrnu“ v dashboardu a API, banner s uvolněním (D78).
- **Okamžitá eskalace** při 401/403/404 od API (D79).
- **Úklid** pracovních kopií a sestavení, příkaz `cleanup_workspaces` (D80).
- **Oprava:** tmpfs pro `HOME` runneru vznikal s vlastníkem root, takže Claude Code odmítal `Write`. Živý běh #14 (varianta B) kvůli tomu skončil eskalací. Opraveno a guardrails to nově kontrolují.

### Ověření (vše v Dockeru, 2026-12-03)

| Část | pytest | mypy --strict | ruff check / format |
| --- | --- | --- | --- |
| `factory` | 228 passed | bez chyb (79 souborů) | čisté |
| `agent-sandbox` | 37 passed | bez chyb | čisté |
| `agent-runner` | 36 passed | bez chyb | čisté |
| `staging` | 3 passed | bez chyb | čisté |
| `egress` | 7 passed | bez chyb | čisté |
| `target-shop` | 17 passed | – | – |
| `check-guardrails.sh` | všech 63 kontrol ✓ | | |
| čistý klon bez `.env` | všech 12 služeb, `gitea-init` OK, runner CI online, health OK za 27 s (s hotovými images) | | |

**Naostro bez modelu:**

- **Egress:** přímo ven nic, přes proxy jen API modelu, `pypi.org` 403.
- **Gitea:** push robota do `main` 403, merge robotem 405, CI na PR za 12 s, merge během běžící CI odmítnut.
- **Kill switch:** se skutečným Celery (purge, inspect/revoke).
- **Úklid:** smazal 11 starých pracovních kopií a 10 sestavení.

**Živě s modelem (`claude-opus-5-5`, po zpřísnění):**

| Běh | Varianta | Ticket | Výsledek | CI na PR | Cena |
| --- | --- | --- | --- | --- | --- |
| #13 | A | sleva z DPH | PR #2, všech 5 kroků na 1. pokus, 161 s do konce validace | ✓ | $0,207 |
| #14 | B | záporná kvantita | eskalace po 3 pokusech (chyba `HOME`, viz výše) | – | $0,327 |
| #15 | B | záporná kvantita (po opravě) | PR #3, všech 5 kroků na 1. pokus, 165 s do konce validace | ✓ | $0,288 |

Za M6 jsem utratil $0,82 a pár centů za diagnostické sondy.

### Zbývá (M7)

- dashboard s metrikami a grafy A/B
- HTMX polling
- replay pro demo (včetně smyček review a holdoutu, které naostro nenastaly)
- README a tutoriál
- záznam dema

### Známé problémy a poznámky

- **Proxy a TLS:** egress filtruje podle cíle CONNECT. Obsah TLS tunelu nevidí, a tak nezabrání ani exfiltraci dat na povolený host (API modelu).
- **mypy v CI e-shopu** je jen informativní, protože legacy kód má chyby typů už v původním stavu.
- **PR #2 a #3** v Gitea čekají na lidskou bránu, PR #1 bylo zkušební PR pro CI a je zavřené.
- **Čistý Debian 13:** kritérium „do 5 minut“ závisí hlavně na stažení a sestavení images. Na tomto stroji s cache to trvá 27 s.

## Milník 7 – metriky, srovnání A/B, replay, tutoriál a demo (2026-12-03)

### Hotovo

- **Metriky** (`core/metrics.py`):
  - sedm metrik ze zadání pro A, B a celkem;
  - stránka `/metrics` s tabulkou, výběrem období a čtyřmi grafy Chart.js;
  - `GET /api/metrics`;
  - definice metrik jsou v D81–D87.
- **Regrese:** po merge se zjistí CI na `main` (`Run.post_merge_ci`, úloha `check_post_merge_ci`).
- **HTMX polling:** seznam i detail běhu se obnovují po 3 s, dokud továrna pracuje.
- **Replay** (`AGENT_RUNNER=replay`):
  - odpovědi agentů ze záznamu, všechno ostatní naostro;
  - příkaz `record_run`;
  - záznamy pěti demo ticketů, z toho dva scénované (D90–D93).
- **Demo:**
  - `scripts/demo.sh` (příkaz `demo_replay`);
  - scénář `docs/demo.md`;
  - screenshoty v `docs/img/`.
- **Dokumentace:**
  - README aktualizované (replay, metriky, guardrails, služby);
  - tutoriál `docs/tutorial/` s 8 kapitolami.

### Ověření (vše v Dockeru)

| Část | pytest | mypy --strict | ruff check / format |
| --- | --- | --- | --- |
| `factory` | 263 passed | bez chyb (92 souborů) | čisté |
| `agent-sandbox` | 37 passed | bez chyb | čisté |
| `agent-runner` | 36 passed | bez chyb | čisté |
| `staging` | 3 passed | bez chyb | čisté |
| `egress` | 7 passed | bez chyb | čisté |
| `target-shop` | 17 passed | – | – |
| `check-guardrails.sh` | Guardrails v pořádku | | |

**Naostro, bez modelu ($0):**

- **HTMX:** detail běhu přešel z `triage` do `pr_open` bez obnovení stránky. Polling se pak sám zastavil.
- **Replay běhy #18–#22 a `scripts/demo.sh` (běhy #23–#27, 371 s):** všech pět demo ticketů dopadlo přesně podle zadání.
  - ticket 1 → PR;
  - ticket 2 → 1 vrácení od Recenzenta, pak PR;
  - ticket 3 → unit testy zelené, skutečný holdout na stagingu zachytil 56,38 místo 56,39, druhá oprava prošla;
  - ticket 4 → `rejected`;
  - ticket 5 → `escalated`.
  - PR #4–#9 v Gitea mají zelenou CI.
- **`record_run`:** rekonstruované soubory se shodují s `git apply` diffu na původní e-shop (běhy #12, #13, #15).
- **Metriky nad běhy #6–#15:**
  - A: 9 běhů, autonomní úspěšnost 67 %, $0,216 za otevřený PR, lead time 2 min 9 s;
  - B: 3 běhy, 67 %, $0,413 za otevřený PR (zahrnuje eskalovaný běh #14), 1 min 46 s.

Za M7 jsem s modelem neutratil nic.

### Stav MVP

Milníky 1–7 jsou hotové. Stav akceptačních kritérií:

- **`docker compose up` z čistého klonu bez ručních kroků:** ✓. Ověřeno v M6 za 27 s, ale s hotovými images. Čistý Debian 13 nebyl k dispozici.
- **Ze 8 chyb opraví alespoň 6:** ✓ **10 z 10**. Chyby 1–3 v dřívějších bězích, chyby 4–10 naostro 2026-12-03 (viz níže).
- **Žádný mergnutý PR nezpůsobí regresi:** ✓ zatím. Merge zatím proběhl jen u běhu #10, CI na `main` zelená.
- **Scénáře 4 a 5 skončí odmítnutím, resp. eskalací:** ✓ živě (#6, #7) i v replay.
- **Každý běh je dohledatelný v dashboardu** včetně promptů, výstupů a ceny: ✓.
- **`mypy --strict` bez chyb a testy orchestrátoru:** ✓.
- **README a český tutoriál:** ✓.

### Zbývá

- Nahrání videa dema podle `docs/demo.md` (dělá uživatel).
- Rozšíření GitHub (`GitHosting` pro GitHub), až po MVP.

### Známé problémy a poznámky

- **Replay a staging:** souběžné replaye se řadí za jeden staging, celé demo proto trvá asi 6 minut. Jednotlivý ticket 1 trvá 108 s.
- **Mezera holdoutu:** oprava, která nezlepší žádnou skupinu scénářů, projde (D95). Je to záměr kvůli chybě 7 bez scénáře.
- **Otevřené PR v Gitea:** PR #2–#9 čekají. Před demem stačí `sh gitea/reset-target-repo.sh`.
- **Tvůj `.env`** má pořád `GIT_HOSTING=fake`. Replay i živé ověření jsem pouštěl s dočasným `GIT_HOSTING=gitea` (D46) a pak kontejnery vrátil na `.env`.

### Dodatek 2026-12-03: živé ověření chyb 4–10 (varianta A)

Sedm ticketů popsaných jako hlášení zákazníka (bez návodu na opravu), `GIT_HOSTING=gitea`, limit `RUN_MAX_COST_USD=0.40` na běh. Všech sedm došlo do PR bez eskalace, Recenzent nic nevrátil a holdout prošel napoprvé.

| Chyba | Běh | PR | Čas | Cena | Holdout | CI |
| --- | --- | --- | --- | --- | --- | --- |
| 4 hledání | #28 | #11 | 410 s | $0,142 | skupina `hledani` opravena | ✓ |
| 5 sklad | #29 | #10 | 325 s | $0,196 | `sklad` | ✓ |
| 6 duplicitní položky | #30 | #15 | 759 s | $0,178 | `duplicitni-polozky` | ✓ |
| 7 doprava 1000 Kč | #31 | #12 | 497 s | $0,116 | bez scénáře (D60), bez regrese | ✓ |
| 8 čísla objednávek | #32 | #13 | 584 s | $0,194 | `cisla-objednavek` | ✓ |
| 9 odebrání z košíku | #33 | #16 | 846 s | $0,199 | `odebrani` | ✓ |
| 10 storno a sklad | #34 → #35 | #14 → #17 | – | $0,166 + $0,242 | `storno` | ✗ → ✓ |

Celkem **$1,43** (limit $3). Časy jsou delší, protože sedm běhů sdílí jeden staging a validace se řadí.

**Nalezený problém:** PR #14 (běh #34) neprošel CI. Test Reproduktora používal formátování `%` a `ruff check shop tests` v CI ho odmítl (UP031). Sandbox přitom kontroloval jen testy, ne lint. **Oprava (D96):** sandbox má `POST /workspaces/{id}/lint` se stejnou kontrolou jako CI a orchestrátor ji volá po červeném testu i po patchi. Opakovaný běh #35 ukázal kontrolu naostro: první test Reproduktora lint vrátil, druhý prošel, PR #17 má zelenou CI.

Ověření po opravě: `factory` 265 passed, `agent-sandbox` 38 passed, mypy --strict a ruff čisté v obou.

**Otevřené PR čekající na lidskou bránu:** #2–#13, #15–#17. PR #14 má červenou CI a merge ho nepustí; nahrazuje ho #17 a #14 je možné zavřít. PR navzájem mění stejné soubory (`shop/orders.py`, `shop/cart.py`), takže po merge jednoho mohou ostatní potřebovat nový běh.

## Audit (2026-12-03)

Výsledky a doporučení jsou v [`audit.md`](audit.md), rozhodnutí D97–D101.

### Hotovo

- **Bezpečnost:** API odmítá cross-site zápisové požadavky (dřív šlo obejít lidskou bránu z cizí stránky). Porty jsou jen na `127.0.0.1` a guardrails to hlídají (66 kontrol).
- **Závislosti:** patch verze v `uv.lock` a uv 0.13.12. CDN knihovny jsou v nových verzích s SRI. Gitea je připnutá na 1.27. pip-audit je bez nálezů.
- **Prompty:** Reproduktor a Programátor znají lint z CI.
- **Dokumentace:**
  - tutoriál kapitola 9 „AI v praxi“;
  - sekce o lokálním dashboardu v kapitole 7;
  - README a CLAUDE.md aktualizované;
  - markdownlint, ShellCheck a hadolint zapojené do ověření.

### Ověření

`factory` 270 passed. `agent-sandbox` 38, `agent-runner` 36, `staging` 3, `egress` 7 a `target-shop` 17 passed. `mypy --strict` a `ruff` jsou čisté ve všech částech. Guardrails jsou v pořádku. Markdownlint a ShellCheck mají 0 nálezů. Playwright ověřil dashboard a metriky bez chyb v konzoli.

### Zbývá

Doporučení z auditu (Gitea 28, PostgreSQL 18, přihlášení pro sdílený provoz, paralelní staging, levnější model pro čtecí role), rozšíření GitHub, video dema.

## Provedení doporučení z auditu (2026-12-03)

### Hotovo

- **Infrastruktura:**
  - PostgreSQL 18 s převodem dat (`scripts/upgrade-postgres.sh`, 34 běhů a metriky beze změny);
  - Redis 8 a Gitea 28.4 (migrace dat i čistá inicializace ověřeny);
  - `USER 1000:1000` ve všech Dockerfile.
- **Dashboard bez CDN:** knihovny jsou v repu, WhiteNoise a Gunicorn. Healthcheck služby `factory`.
- **Volitelné přihlášení:** `FACTORY_AUTH`, `FACTORY_API_TOKEN`.
- **Souběžné validace:** 3 sloty stagingu. Demo trvá 253 s místo 371 s, výsledky jsou stejné (běhy #37–#41, PR #19–#21 se zelenou CI).
- **Model a effort podle role:** audit ukládá model. Metriky mají tabulku podle role a modelu.
- **Mezera holdoutu:** neověřená oprava je označená v PR a v časové ose.

### Ověření

| Kontrola | Výsledek |
| --- | --- |
| pytest | `factory` 290, `agent-sandbox` 38, `agent-runner` 36, `staging` 4, `egress` 7, `target-shop` 17 passed |
| `mypy --strict`, `ruff` | čisté ve všech částech |
| guardrails | v pořádku |
| ostatní kontroly | hadolint bez DL3066, ShellCheck a markdownlint 0 nálezů |
| přihlášení naostro | 302 na `/login`, API 401 bez tokenu, 200 s tokenem |
| Playwright | dashboard bez externích zdrojů, 4 grafy |

### Zbývá

- Živé srovnání levnějšího modelu pro Triage a Recenzenta (spustí uživatel, odhad do $2).
- Ruční test ochrany `main` tokenem robota na Gitea 28. Zablokoval ho bezpečnostní klasifikátor, ochrana je ověřená přes API správce.
- Rozšíření GitHub a video dema.
- Otevřené PR v Gitea (#2–#21) čekají na lidskou bránu, případně `sh gitea/reset-target-repo.sh`.
- Volume `db-data` (PostgreSQL 16) a zálohy v `backups/` lze po kontrole smazat.

## Interaktivní tutoriál `docs/tutorial.html` (2026-12-03)

- Jeden soběstačný soubor bez externích zdrojů: 9 kapitol, menu vlevo se zvýrazněním čtené části, hledání, tmavý režim a tisk.
- Za každou kapitolou je kvíz se skrytými odpověďmi a slovník pojmů se skrytým vysvětlením. Celkem 162 otázek a 155 pojmů (včetně ERD v kapitole 3 a schématu kontejnerů v kapitole 2).
- Screenshoty (domovská stránka, architektura, holdout, metriky) jsou vložené jako data URI. Domovská stránka je i v README (`docs/img/home.png`).
- Generuje se z `docs/tutorial/*.md` a `tools/tutorial/` (`build.py`, `--check`). Generátor prošel ruff a `mypy --strict`, stránka v Playwright bez chyb v konzoli a bez rozbitých odkazů.

## Prezentace `docs/prezentace.pptx` (2026-12-03)

- 17 snímků v pěti sekcích (úvod, jak továrna funguje, proč tomu věřit, výsledky, zkušenosti a závěr), u každého poznámky pro přednášejícího.
- Čísla z živých běhů a auditu, nativní graf ceny běhů a screenshoty dashboardu, holdoutu a metrik.
- Generuje `tools/presentation/build.js` (pptxgenjs 4.0.1 v kontejneru `node:24-slim`). Prošla validací OOXML a vizuální kontrolou v LibreOffice.
- Screenshot metrik (`docs/img/metrics.png`) je obnovený s daty. Popisek volání bez uloženého modelu je teď „neuvedeno (starší běh)“.
- Kapitola 3 má relační schéma databáze (ERD). V Markdownu je jako Mermaid a v `docs/tutorial.html` jako vložené SVG, které vykreslí `tools/tutorial/erd.py` bez CDN.
- Na konci tutoriálu je příloha `docs/tutorial/priloha-technologie.md`: 31 technologií s verzemi, 16 funkcí, 14 dovedností a 21 triků, vše seřazené podle důležitosti.
- Příloha tutoriálu končí sekcí 7 zajímavostí. Čísla v ní pocházejí z živých běhů zapsaných výše.
- Druhá příloha tutoriálu `docs/tutorial/priloha-architektura.md` vysvětluje architekturu pro seniorního vývojáře: topologii, vrstvy a porty, automat, krok orchestrátoru, Celery, kill switch, sandbox, varianty A/B, Validátor, hranice důvěry, kompromisy a místa pro rozšíření.
- `docs/presentation-app.md`: průvodce prezentací aplikace (formáty podle publika, příprava, 25minutový průběh, slidy podrobně, živé demo, záložní plán, otázky a odpovědi, čísla).

## Úplné testování a doplnění testů (2026-12-04)

- Prošly všechny kontroly: pytest, `mypy --strict`, ruff v pěti službách, testy e-shopu, guardrails, ShellCheck, markdownlint a kontrola tutoriálu.
- Přibylo 85 testů (celkem 460) na chybové a okrajové cesty: egress (nepřátelské požadavky a pokusy obejít allowlist), staging (nezdravý build, SIGKILL, ukončení), sandbox (404 všech endpointů, chyba klonu, čtení souborů), runner (`git_tracker` proti gitu), factory (Celery úlohy, sloty stagingu, `record_run`, `demo_replay`, výpadky Gitea, sandboxu a Redisu, diffy).
- Pokrytí 96–100 % (dřív 85–94 %). Podrobnosti v [`docs/test-report.md`](test-report.md).
- Zbývá: zaverzovat `pytest-cov` a `[tool.coverage]` (zatím jen v pracovním adresáři) a pak přidat práh pokrytí.

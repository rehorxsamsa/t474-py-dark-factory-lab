# Rozhodnutí mimo zadání

Kde zadání nic neříká, volím nejjednodušší řešení a zapisuju ho sem.

## 2026-12-01 – milník 1

| # | Kontext | Rozhodnutí | Důvod |
| --- | --- | --- | --- |
| D1 | Pokyn ke spuštění zmiňoval `phpunit`, `phpstan (level 8)` a `php-cs-fixer` | Ověřuju nástroji ze zadání: `pytest`, `mypy --strict`, `ruff check` a `ruff format --check` | Projekt je v Pythonu a PHP nástroje tu nedávají smysl. Úroveň „level 8“ odpovídá `mypy --strict` |
| D2 | Zadání a diagram ležely v kořeni jako `zadani-py.md` | Přesunuty do `docs/zadani.md` a `docs/architektura-…png` | Sekce „Pokyny pro Claude Code“ počítá s `docs/zadani.md` |
| D3 | Všechny nástroje | Python, `uv`, pytest, mypy i ruff běží jen v Dockeru, `uv.lock` se generuje v kontejneru | Pravidlo workspace a pokyn uživatele „vše v Dockeru“ |
| D4 | Porty a názvy kontejnerů | Web na 8080 (kontejner poslouchá na 8000), Adminer na 8081, Gitea na 3000. Kontejnery se jmenují `<služba>-t474` | Konvence workspace. 3000 je výchozí port Gitea |
| D5 | Adminer zadání nezmiňuje | Přidán jako služba `adminer` | Konvence workspace, pohodlná kontrola DB |
| D6 | HTTP server továrny | V M1 Django `runserver`, Gunicorn až se stagingem (M5) | Kostra pro vývoj s automatickým reloadem |
| D7 | Databáze Gitea | Vlastní SQLite ve volume `gitea-data`, ne sdílený PostgreSQL | Nejjednodušší řešení, Gitea je od továrny oddělená |
| D8 | Inicializace Gitea bez ručních kroků | Jednorázová služba `gitea-init` (stejná image jako Gitea, sdílené volume) přes `gitea admin user create` založí uživatele `factory`, přes API repozitář `target-shop` a nahraje do něj obsah `target-shop/`. Je idempotentní | Akceptační kritérium „bez ručních kroků kromě `.env`“ |
| D9 | Konfigurace bez `.env` | `docker-compose.yml` má vývojové výchozí hodnoty (`${VAR:-default}`), `.env` je volitelný. Django settings vyžadují proměnné a bez nich spadnou s `ImproperlyConfigured` | Projekt jde rozjet hned po naklonování a v kódu nejsou žádné výchozí secrets |
| D10 | Ukázkové heslo Gitea `factory-demo-pass` je v `.env.example` a README | Verzuje se | Je to ukázkový údaj uvedený v dokumentaci, ne secret. V produkci se mění |
| D11 | Seznam vložených chyb | `docs/target-bugs.md`, mimo `target-shop/` | Agenti pracují s kopií repozitáře e-shopu a nesmí vidět „řešení“ |
| D12 | Počet chyb | 10 chyb (zadání chce 8–10), demo tickety 1–3 jsou mezi nimi | Rezerva pro kritérium „alespoň 6 z 8“ |
| D13 | API e-shopu | JSON endpointy `/api/products`, `/api/cart`, `/api/orders` a jednoduchá HTML stránka | Holdout scénáře (M5) budou e-shop testovat přes `httpx` |
| D14 | Ticket API v M1 (schváleno uživatelem) | `POST/GET /api/tickets` a `GET /api/tickets/{id}`. Formulář přijde v M2 | Ticket API ověří celou cestu Django → Ninja → Pydantic → PostgreSQL |
| D15 | Validace ticketu | Všechna čtyři pole jsou povinná, mezery se ořežou, prázdný řetězec vrátí 422. Pole navíc (např. `status`) vrátí 422 (`extra="forbid"`) | Klient si nesmí sám nastavit stav ticketu |
| D16 | Stavy ticketu | `TicketStatus` (StrEnum) v `core/tickets.py`, Django model ho jen ukládá. Stavový automat přijde v M2 | Doména zůstává nezávislá na Djangu |
| D17 | Ruff a české texty | Pravidla `RUF001`–`RUF003` (nejednoznačné znaky) jsou vypnutá | Česká typografie záměrně používá pomlčky „–“ a uvozovky „“ |
| D18 | Verze image | `postgres:16`, `redis:7` a `gitea/gitea:1` jsou pinované na major verzi, `uv` na 0.13.10, Python na `3.13-slim` | Rovnováha mezi reprodukovatelností a bezpečnostními záplatami |
| D19 | Odpovědi Django Ninja | Návratové hodnoty přes `ninja.Status(...)`, ne tuple | Ninja 1.8 tuple označuje jako zastaralé |

## 2026-12-01 – milník 2

| # | Kontext | Rozhodnutí | Důvod |
| --- | --- | --- | --- |
| D20 | Výchozí `AGENT_RUNNER` | `fake` (skriptovaní agenti bez modelu), dokud nejsou varianty A a B. Hodnoty `api` a `sdk` zatím skončí srozumitelnou chybou „bude k dispozici od milníku 3/4“ | Továrna jde předvést bez API klíče a testy nikdy nevolají model |
| D21 | Výchozí `GIT_HOSTING` | `fake` (PR jen v paměti), `gitea` přijde v M5 spolu s Integrátorem a `GiteaHosting` | Zadání řadí Integrátora do M5, v M2 stačí protokol |
| D22 | Integrátor | V M2 ho nedělá LLM, ale deterministický kód orchestrátoru: po úspěšném holdoutu vytvoří větev `factory/run-{id}` a otevře PR přes `GitHosting`. Selhání Git hostingu vede na eskalaci | Nejjednodušší řešení, pro git a API volání není model potřeba |
| D23 | Stav ticketu | Ticket vznikne ve stavu `new` (FR1). Hned po uložení se spustí běh, takže API vrátí stav `triage`. Stav ticketu zrcadlí stav jeho **posledního** běhu | Plně autonomní továrna nečeká na ruční start |
| D24 | Kdy se počítá neúspěšný pokus | Neočekávaný výsledek agenta, výjimka runneru, chybějící červený test (FR4) i patch měnící testy (FR5). Po 3 pokusech v jednom kroku následuje eskalace. Úspěšný přechod čítač vynuluje | „Každý krok max. 3 pokusy“ |
| D25 | Kola review a holdouty | Recenzent smí vrátit práci 3×, čtvrté vrácení eskaluje. Holdout smí selhat 2×, třetí selhání eskaluje (stejný limit jako pokusy) | Zadání: „vrácení, max. 3 kola“, pro holdouty limit neuvádí |
| D26 | Kontrola rozpočtu | Tokeny, cena a čas se kontrolují před každým krokem a hned po volání agenta. Když volání limit překročí, jeho výsledek se zahodí a běh eskaluje | PR nesmí vzniknout z běhu, který už limit přečerpal |
| D27 | Chráněné testy | Za test se považuje cokoli v adresáři `tests/`, `test_*.py`, `*_test.py` a `conftest.py` | Programátor nesmí měnit žádné testy, ani nový červený test od Reproduktora |
| D28 | Jeden krok = jedna Celery úloha | `advance_run` drží zámek běhu v Redisu (`factory:run-lock:{db}:{run}`, 15 min) a po kroku naplánuje další, dokud je co dělat. Start běhu se zařadí až po commitu transakce (`on_commit`) | Zadání: „jeden krok = jedna úloha“, Redis jako zámek běhů |
| D29 | Audit | `Step` je krok orchestrátoru, `AgentCall` (1:1 ke kroku) je volání agenta s promptem, nástroji, výstupem, strukturovaným výsledkem, tokeny, cenou a dobou. Kroky bez agenta (merge člověkem) `AgentCall` nemají | FR9. V M3 může jeden krok obsahovat víc LLM požadavků, souhrn ale zůstane na kroku |
| D30 | Replay | `POST /api/tickets/{id}/runs` (a tlačítko v dashboardu) založí nový běh, jen když ticket nemá rozpracovaný běh. Jinak vrátí 409 | FR10 bez souběžných běhů jednoho ticketu |
| D31 | Demo tickety | Příkaz `seed_demo_tickets` je idempotentní (podle názvu) a spouští se při každém startu služby `factory`. Tickety vzniknou ve stavu `new` a běh se nespustí | Akceptační kritérium „seed dat proběhne automaticky“. Demo se spouští ručně tlačítkem |
| D32 | `django-stubs-ext` | Runtime závislost, `monkeypatch()` v settings | `ModelForm[Ticket]` kvůli `mypy --strict` musí fungovat i za běhu |
| D33 | Fake runner a demo tickety | `FakeAgentRunner` v kontejneru vždy uspěje, takže i demo ticket 4 (prompt injection) skončí v `pr_open`. Scénáře 2–5 jsou ověřené testy se skriptovanými výsledky. Skutečné odmítnutí přinese Triage s modelem v M3 | Fake runner nemá stav mezi Celery úlohami a nerozumí textu ticketu |

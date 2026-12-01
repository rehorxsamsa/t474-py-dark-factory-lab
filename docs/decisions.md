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

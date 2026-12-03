# Audit projektu (2026-12-03)

Celá aplikace prošla kontrolou z pohledu kódu, závislostí, bezpečnosti, dokumentace a aktuálnosti vůči současnému Claude API a Claude Code. Opravy jsou v commitech `fix(audit)`, `chore(audit)`, `feat(audit)` a `docs(audit)`, rozhodnutí D97–D101 v [`decisions.md`](decisions.md).

## Shrnutí

| Oblast | Stav před auditem | Po auditu |
| --- | --- | --- |
| Bezpečnost API | cross-site `POST` z cizí stránky prošel (200), porty na `0.0.0.0` | 403 pro cizí `Origin`, porty jen `127.0.0.1` |
| Claude API | aktuální (Opus 5.5, effort, `output_config.format`, fallbacky, cache) | beze změny, jen prompty znají lint z CI |
| Python závislosti | o patch verzi pozadu | aktuální (Django 5.2.20 aj.), pip-audit bez nálezů |
| Frontend z CDN | Chart.js 4.4.7, htmx 2.0.4, Bootstrap 5.3.3, bez SRI | 4.6.2, 2.0.11, 5.3.9 s `integrity` |
| Dokumentace | 8 kapitol, markdownlint 140+ nálezů (bez délky řádku) | 9 kapitol (nová „AI v praxi“), markdownlint 0 |
| Shell a Docker | ShellCheck 1 varování, hadolint jen varování k pinování apt | ShellCheck 0, hadolint viz níže |

## Spuštěné kontroly

| Kontrola | Kde | Výsledek |
| --- | --- | --- |
| pytest | `factory` | 270 passed |
| pytest | `agent-sandbox` / `agent-runner` / `staging` / `egress` | 38 / 36 / 3 / 7 passed |
| pytest | `target-shop` (legacy, záměrné chyby) | 17 passed |
| `mypy --strict` | všech 5 částí továrny | bez chyb (94 + 8 + 8 + 5 + 4 souborů) |
| `ruff check`, `ruff format --check` | všech 5 částí | čisté |
| `manage.py check`, `makemigrations --check` | `factory` | bez problémů, žádné chybějící migrace |
| `docker compose config -q` | kořen | platné |
| pip-audit (z `uv export`) | `factory`, `agent-runner`, `agent-sandbox`, `staging`, `ci` | žádné známé zranitelnosti |
| `uv lock --upgrade` (zkouška) | všechny části | jen patch verze, převzato |
| ShellCheck | všechny `*.sh` | čisté |
| hadolint | všechny `Dockerfile` | DL3008 a DL3066, viz níže |
| markdownlint-cli2 | všechny `*.md` kromě zadání a promptů | 0 nálezů |
| `check-guardrails.sh` | běžící továrna | 66 kontrol v pořádku |
| Playwright | `/`, `/metrics` | knihovny se SRI načtené, 4 grafy vykreslené, konzole bez chyb |
| PHPStan, PHPUnit, ESLint, Node testy | – | nerelevantní: projekt nemá PHP ani vlastní JavaScript (Chart.js a htmx jsou hotové knihovny, inline skript grafů ověřen v prohlížeči) |

## Nálezy a opravy

### 1. Cross-site požadavky na API (závažné, opraveno)

API je bez přihlášení (lokální lab) a cookie CSRF Djanga se na Ninja API nevztahuje. Stránka z jiného webu otevřená v prohlížeči mohla poslat „simple request“ `POST http://localhost:8080/api/runs/{id}/merge` bez preflightu. Tím mohla obejít lidskou bránu, spustit placený běh (`/api/tickets/{id}/runs?runner=api`) nebo zastavit továrnu. Ověřeno naostro: `Origin: http://evil.example` dostal 200.

**Oprava:** `factory/web/middleware.py` odmítá zápisové požadavky na `/api/` s cizím `Origin` nebo `Sec-Fetch-Site: cross-site` (403). curl a skripty fungují dál. Testy jsou v `tests/test_api_origin.py`. Porty `8080`, `3000` a `8081` jsou navázané jen na `127.0.0.1` a `check-guardrails.sh` to hlídá (D97, D98).

### 2. PR se zelenými testy, ale červenou CI (opraveno už před auditem, D96)

Živý běh #34 otevřel PR, který CI zamítla kvůli lintu testu. Sandbox teď spouští stejný `ruff check shop tests` jako CI. V rámci auditu se to pravidlo dostalo i do promptů Reproduktora a Programátora, aby se zbytečně neplýtvalo pokusy.

### 3. Závislosti (opraveno)

- Python: Django 5.2.19 → 5.2.20, FastAPI 0.165.0 → 0.165.1, httpx2 2.17.1, cryptography 51. `anthropic` 2.16.0 a `claude-agent-sdk` 0.2.189 už byly nejnovější.
- uv 0.13.10 → 0.13.12 ve všech Dockerfile.
- Frontend: Bootstrap 5.3.9, htmx 2.0.11, Chart.js 4.6.2 s hashem SRI. Podvržený soubor z CDN prohlížeč nespustí (D99).
- `gitea/gitea:1` připnuto na `1.27` (D100).

### 4. Dokumentace (opraveno)

- Nová kapitola [`tutorial/09-ai-v-praxi.md`](tutorial/09-ai-v-praxi.md): čísla z živých běhů, aktuální praxe s Claude API (effort, structured outputs, fallbacky, cache, Batch API, Managed Agents), Claude Code (CLAUDE.md, milníky, auto mode, hooky, headless režim, subagenti, review), triky a OWASP Top 10 for LLM 2025.
- Kapitola 7 má novou sekci o lokálním dashboardu jako útočné ploše.
- Počty kontrol guardrails (63 → 66) a služby v README a CLAUDE.md odpovídají stavu.
- Konfigurace `.markdownlint-cli2.jsonc` (D101) a opravy formátování.

## Ověřeno jako aktuální (beze změny)

- Messages API ve variantě A:
  - model `claude-opus-5-5` a effort nastavený výslovně (výchozí u Opus 5.5 je `medium`);
  - thinking se neposílá (u Opus 5.5 je vždy adaptivní);
  - výstup přes `output_config.format` místo vynuceného `tool_choice` (u Opus 5.5 vrací 400);
  - `stop_reason` `refusal`, `max_tokens` a `model_context_window_exceeded` se ošetřují;
  - serverové fallbacky (`server-side-fallback-2026-07-01`);
  - prompt caching se stabilním prefixem;
  - append-only historie.
- Ceník v `factory/runners/pricing.py` odpovídá aktuálním cenám (Opus 5.5 $4/$20, cache read $0,20).
- Prompty rolí jsou krátké a bez přežitků psaných pro starší modely (velká písmena, „krok za krokem“, vyhrožování).
- Agent SDK ve variantě B: `permission_mode="dontAsk"`, zakázaný `Bash` a webové nástroje, `setting_sources=[]` a hook `PreToolUse`. Odpovídá doporučení nejmenších práv.

## Doporučení a jejich provedení (2026-12-03, odpoledne)

Doporučení z dopoledního auditu jsou provedená. Výjimkou jsou ta, která vylučuje zadání, a vědomé kompromisy:

| Doporučení | Výsledek | Rozhodnutí |
| --- | --- | --- |
| Gitea 28.x | ✓ `gitea/gitea:28.4`, migrace dat i inicializace od nuly ověřeny, replay do PR se zelenou CI | D102 |
| PostgreSQL 18, Redis 8 | ✓ `postgres:18` (volume `db18-data`), převod dat `scripts/upgrade-postgres.sh` (34 běhů, metriky beze změny), `redis:8` | D102 |
| hadolint DL3066 (číselný `USER`) | ✓ `USER 1000:1000` ve všech Dockerfile | – |
| Bez CDN | ✓ knihovny v `factory/web/static/vendor/`, WhiteNoise, Gunicorn místo `runserver` | D103 |
| Přihlášení | ✓ volitelné `FACTORY_AUTH=1`: Django login a Bearer token pro API, výchozí vypnuto | D104 |
| Paralelní validace | ✓ 3 sloty stagingu, Validátor si bere volný slot. Demo 253 s místo 371 s | D105 |
| Levnější model pro čtecí role | ✓ připraveno: `ANTHROPIC_MODEL_<ROLE>`, `ANTHROPIC_EFFORT_<ROLE>`, Metriky podle role a modelu. Živé srovnání spustí uživatel | D106 |
| Mezera holdoutu | ◐ uzavřít nejde bez změny katalogu e-shopu. Oprava bez ověření je teď označená v PR i v časové ose | D107 |
| hadolint DL3008 (pinovat apt) | ✗ vědomě ne: pinování by při každé záplatě Debianu rozbilo build | – |
| Python 3.14, Django 6.0 | ✗ zadání určuje Python 3.13. Django 5.2 je LTS s podporou do dubna 2028 | – |

Ruční test ochrany `main` tokenem robota (push a merge robotem) na Gitea 28 neproběhl, protože ho zablokoval bezpečnostní klasifikátor Claude Code. Nastavení ochrany (push zakázán, povinná CI `ci / test*`) je ověřené přes API správce na upgradované i čerstvé instanci.

## Původní doporučení (dopoledne)

| Doporučení | Proč zatím ne |
| --- | --- |
| Gitea 28.x (nová řada verzí) | vyžaduje přezkoušet `gitea-init.sh`, ochranu branchí a Actions. 1.27 je funkční a připnutá |
| PostgreSQL 18, Redis 8 | 16 a 7.4 jsou podporované. Přechod na novou major verzi Postgresu potřebuje migraci volume |
| hadolint DL3008 (pinovat verze apt) | balíčky jsou ze stabilního Debianu a pinování by při každé záplatě rozbilo build |
| hadolint DL3066 (číselný `USER`) | uživatel má UID 1000 a `check-guardrails.sh` UID ověřuje za běhu |
| Přihlášení do dashboardu | lab běží jen na `127.0.0.1`. Pro sdílený provoz Django auth a HTTPS |
| Mezera holdoutu (D95) | záměr kvůli chybě 7 bez scénáře. Uzavřít ji jde scénářem pro chybu 7 |
| Víc stagingů nebo paralelní validace | sedm souběžných běhů trvalo 5–14 min kvůli frontě na jeden staging |
| Levnější model pro Triage a Recenzenta | nejdřív změřit kvalitu na stránce Metriky. Kandidáti jsou Haiku 5.5, Sonnet 5.5 nebo nižší effort |
| Bez CDN (lokální kopie knihoven) | UI offline nefunguje. SRI řeší integritu, ne dostupnost |
| Python 3.14, Django 6.0 | zadání určuje Python 3.13. Django 5.2 je LTS s podporou do dubna 2028 |

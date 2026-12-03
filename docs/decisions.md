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

## 2026-12-01 – milník 3

| # | Kontext | Rozhodnutí | Důvod |
| --- | --- | --- | --- |
| D34 | Komu orchestrátor věří | Červený test (FR4) a změněné soubory (FR5) zjišťuje sandbox přes git a pytest, ne podle tvrzení agenta. Pole `test_failed_on_original` z `AgentResult` zmizelo | Model se může mýlit nebo lhát. Pravidla továrny musí stát na faktech |
| D35 | Zamítnutý patch | Když patch mění testy nebo sada testů není zelená, pracovní kopie se vrátí do stavu po červeném testu (checkpoint) a Programátor dostane zpětnou vazbu | Další pokus nezačíná od rozbitého nebo podvodného stavu |
| D36 | Přejmenování v `changed_files` | Hlásí se obě jména (nové i původní) | Jinak by šlo test „přesunout“ mimo `tests/` a ochrana FR5 by to neviděla. Chybu jsem našel při psaní testů sandboxu |
| D37 | Zdroj pracovní kopie | Sandbox klonuje veřejný repozitář `factory/target-shop` z Gitea bez credentials. Původní stav označí tagem `factory-baseline` | Gitea je zdroj pravdy a M5 z téže kopie pushne větev |
| D38 | Zápisová práva | Reproduktor smí jen **nové** soubory `tests/test_*.py`, Programátor jen `shop/` (`.py`, `.html`, žádné testy). Žádný shell, `pip`, `uv` ani síť, jen 6 pojmenovaných nástrojů | Allowlist ze zadání (sekce Bezpečnost). Nejmenší práva podle role |
| D39 | Ruff a mypy pro Programátora | Spouští se nad `shop/`, ale orchestrátor podle nich patch neposuzuje. Kritériem je zelená sada pytest | Legacy e-shop má chyby mypy už v původním stavu (3 chyby). Prompt říká nepřidávat nové |
| D40 | Strukturovaný výstup a nástroje | Výsledek role je JSON podle schématu z Pydantic modelu (`output_config.format`). Nástroje jsou `strict`, `tool_choice` zůstává `auto` | Claude Opus 5.5 vynucené volání nástroje (`any`/`tool`) nepodporuje |
| D41 | Model a parametry | `claude-opus-5-5`, `effort=medium` (výchozí hodnota modelu, nastavená explicitně). Adaptivní uvažování je u Opus 5.5 vždy zapnuté. Prompt caching nad nástroji a systémovým promptem plus posuvný breakpoint konverzace | Výchozí model ze zadání. Cache výrazně snižuje cenu smyčky (živý běh: ~2/3 vstupu z cache) |
| D42 | Odmítnutí modelem | Zapnutý server-side fallback (`fallbacks: "default"`, beta `server-side-fallback-2026-07-01`), vypíná se `ANTHROPIC_FALLBACKS=0`. Když odmítne i záložní model, je to neúspěšný pokus. Cenu počítám podle modelu, který odpověď skutečně vytvořil | Doporučené nastavení pro Opus 5.5. Uživatel ho schválil v plánu M3 |
| D43 | Kdo vidí ticket | Surový text ticketu vidí jen Triage, a to v bloku `<ticket>` s ošetřeným uzavíracím tagem. Reproduktor a Programátor pracují jen se specifikací | Menší plocha pro prompt injection |
| D44 | Role bez skutečného agenta | Recenzent a Validátor jsou ve variantě A do M5 falešní (`CompositeRunner`) a nepřičítají žádnou spotřebu | Zadání je řadí do M5. Fiktivní tokeny by zkreslily cenu za opravu (opraveno commitem `fix(m3)`) |
| D45 | Zapnutí varianty A | Výchozí hodnota zůstává `AGENT_RUNNER=fake`. Varianta A se zapíná v `.env` (`AGENT_RUNNER=api`) a vyžaduje `ANTHROPIC_API_KEY` | Továrna jde spustit i bez klíče a testy nikdy nevolají API |
| D46 | Dočasné zapnutí pro ověření | Při živém ověření jsem variantu A zapínal jen přes proměnnou prostředí (`AGENT_RUNNER=api docker compose up -d factory worker`). Uživatelův `.env` jsem neměnil | `.env` patří uživateli |

## 2026-12-01 – milník 4

| # | Kontext | Rozhodnutí | Důvod |
| --- | --- | --- | --- |
| D47 | Kde pracuje agent varianty B | `agent-runner` sdílí volume `sandbox-work` se sandboxem a agent běží s `cwd=/work/run-{id}`. Kopii zakládá sandbox a fakta pro orchestrátor (červený test, změněné soubory, zelená sada) dál zjišťuje sandbox | FR4 a FR5 platí v obou variantách stejně. Srovnání A/B se liší jen tím, kdo řídí smyčku |
| D48 | Shell ve variantě B | `Bash` je zakázaný. pytest, ruff a mypy dostane agent jako MCP nástroje (`mcp__factory__run_*`), které kód spustí v `agent-sandbox` | `agent-runner` drží API klíč. Testovací kód, který píše model, by si ho přes `Bash` mohl přečíst |
| D49 | Omezení nástrojů SDK | Vestavěné nástroje podle role (`tools`), `allowed_tools`, `disallowed_tools`, `permission_mode="dontAsk"`, `setting_sources=[]` a k tomu hook `PreToolUse` s vlastní politikou cest (stejná pravidla jako sandbox) | Dokumentace syntaxi pravidel pro cesty a `Bash` popisuje jen částečně. Hook je druhá, nezávisle testovaná pojistka |
| D50 | Prompty | Prompty rolí jsou společné pro A i B a nejmenují konkrétní nástroje. Runner B připojí krátkou poznámku o svých nástrojích | Férové srovnání. A popisuje nástroje v jejich definicích |
| D51 | Varianta u běhu | `Run.agent_runner` (fake / api / sdk) se uloží při startu a každý další krok i merge se řídí jím, ne aktuálním `.env`. Replay umí zvolit variantu (`?runner=`, výběr v dashboardu) | Bez toho by A/B srovnání nešlo spustit vedle sebe a změna `.env` by přepnula rozběhnuté běhy |
| D52 | Odmítnutí modelem ve variantě B | Server-side fallback (`fallbacks`) se ve variantě B nepoužívá, SDK ho jako volbu nemá. Odmítnutí skončí jako neúspěšný pokus | Nejjednodušší. Ve variantě A fallback zůstává |
| D53 | Cena ve variantě B | Použije se `total_cost_usd` ze SDK (jeho odhad na straně klienta), tokeny ze `usage` včetně cache. Na volání se nastaví `max_budget_usd` = `RUN_MAX_COST_USD` a orchestrátor dál hlídá rozpočet celého běhu | SDK počítá cenu sám. Dvojí pojistka proti přečerpání |
| D54 | Timeouty | Volání `agent-runner` 900 s, zámek běhu 1200 s (dřív 900 s) | Zámek nesmí vypršet uprostřed nejpomalejšího kroku |
| D55 | Ruční oprava dat | Běhům #4–#7 (z M3, varianta A) jsem v lokální databázi doplnil `agent_runner='api'`. Nová migrace jim dala výchozí `fake` | Týká se jen lokálních dat kvůli srovnání v `progress.md`, ne kódu |

## 2026-12-01 – milník 5

| # | Kontext | Rozhodnutí | Důvod |
| --- | --- | --- | --- |
| D56 | Recenzent | Skutečný LLM agent ve variantách A i B, jen čtení. Dostane specifikaci, reprodukční test a diff. Vrací `approved`, nebo `changes_requested` s konkrétní zpětnou vazbou | Posuzuje to, co testy nepoznají: opravu „na míru“ testu, okrajové případy, rozsah |
| D57 | Validátor | Deterministický kód, ne LLM. Spouští skryté HTTP scénáře (`holdout/*.yaml`) proti stagingu | Zadání mu dává jen HTTP klienta. Výsledek musí být opakovatelný a nesmí stát tokeny |
| D58 | Kdy holdout projde | Scénáře běží proti původnímu i opravenému sestavení. Projde, když (a) žádný dřív procházející scénář neselhává a (b) každá skupina, kterou oprava zlepšila, prochází celá | „100 % úspěšnost“ ze zadání nejde brát doslova: scénáře ostatních, dosud neopravených chyb musí selhávat. Pravidlo (b) zachytí neúplnou opravu |
| D59 | Typ čísel ve scénářích | Čísla se porovnávají s tolerancí 1e-6, ale typ musí sedět (423.89 ≠ "423.89") | `Decimal` serializovaný jako text je rozbité API. Ověřeno naostro: taková „oprava“ neprošla (3 regrese) |
| D60 | Chyba 7 bez scénáře | Hranice dopravy přesně 1000 Kč s DPH nemá skrytý scénář | S cenami v katalogu nejde hranici přesně trefit |
| D61 | Zpětná vazba z holdoutu | Programátor dostane název scénáře a rozdíl „čekáno × vráceno“, ne YAML | Scénáře zůstávají skryté a oprava se nedá napsat na míru jejich souboru |
| D62 | Staging | Vlastní služba: Gunicorn s e-shopem (8000) a řídicí `POST /deploy` (9000). Každý scénář dostane čerstvé nasazení. **Caddy vynechán** | Legacy e-shop má globální stav a jinak ho resetovat nejde. Caddy (TLS, reverzní proxy) pro interní validaci nic nepřidává |
| D63 | Odkud staging bere kód | Sandbox exportuje sestavení do `/work/releases/run-{id}-{baseline\|current}` (sdílený volume, staging ho má jen pro čtení) | Staging nepotřebuje git ani přístup k Gitea. Holdouty nikdy neleží ve sdíleném volume |
| D64 | Souběh validací | Zámek `factory:staging-lock` v Redisu (900 s). Validace se řadí za sebe | Staging je jen jeden |
| D65 | Integrátor | Deterministický kód. Změny z pracovní kopie publikuje jedním commitem do `factory/run-{id}` přes Gitea API „change files“ a otevře PR s popisem podle FR7 | Na straně továrny není potřeba git klon ani push. Protokol `GitHosting` dostal `publish_branch` místo `create_branch` |
| D66 | Přihlášení do Gitea | Ukázkový uživatel `factory`/`factory-demo-pass` (basic auth). Token omezený na `factory/*` přijde v M6 | Nejjednodušší pro M5. Údaje jsou ukázkové a v dokumentaci |
| D67 | Výchozí `GIT_HOSTING` | Nově `gitea` (compose, `.env.example`). Varianta `fake` ale vždy používá `FakeGitHosting` | Skuteční agenti mají vytvářet skutečné PR. Falešní agenti nesmí do Gitea poslat nesmyslný obsah |
| D68 | Merge | Git hosting pro merge se řídí PR uloženým u běhu (`fake://` znamená fake, jinak Gitea), ne aktuálním `.env` | Jinak by „merge“ PR z Gitea po změně `.env` jen zapsal stav |
| D69 | Odkazy na PR | Gitea vrací adresu, na kterou se továrna ptá (`gitea:3000`). `GiteaHosting` ji přepíše na `GITEA_PUBLIC_URL` (`localhost:3000`) | Odkaz v dashboardu musí jít otevřít v prohlížeči |
| D70 | CI a chráněná `main` | Přesunuto do M6 (schváleno uživatelem) | Gitea Actions runner potřebuje Docker socket a registrační token. Do M6 merge hlídá člověk, zelená sada a holdouty |
| D71 | Opakovatelné demo | `gitea/reset-target-repo.sh` smaže repozitář `factory/target-shop` a znovu ho založí přes `gitea-init` | Po merge oprav zůstávají chyby opravené v `main` |

## 2026-12-01 – milník 6

| # | Kontext | Rozhodnutí | Důvod |
| --- | --- | --- | --- |
| D72 | Egress | Vlastní CONNECT proxy `egress` (jen standardní knihovna) s allowlistem `host:port`, výchozí jen `api.anthropic.com:443` (`EGRESS_ALLOWLIST`). Sítě `public` a `backend` (`internal: true`). Agenti, staging, worker, db a redis jsou jen v `backend`, ven se dostanou jen přes `HTTPS_PROXY` | Docker sám egress podle domén neumí a iptables na hostiteli by nešly naklonovat. Proxy jen čte hlavičku CONNECT a do TLS tunelu nevidí |
| D73 | Runner a Gitea | `agent-runner` na Gitea nepřistupuje. Do Gitea zapisuje jen Integrátor ve `worker` | Zadání runneru Gitea povoluje, ale nepotřebuje ji. Menší plocha útoku |
| D74 | Zpřísnění kontejnerů | `agent-sandbox`, `agent-runner`, `staging`, `egress` a `ci`: UID 1000, read-only rootfs, tmpfs pro `/tmp` (a `HOME` s `uid=1000`), `cap_drop: ALL`, `no-new-privileges`, limity paměti, CPU a procesů. Kód je připojený jen pro čtení | Požadavek zadání. Ověřuje ho `scripts/check-guardrails.sh` přes `docker inspect` |
| D75 | Token jen na `factory/*` | Gitea token na větve omezit neumí. Integrátor používá robota `factory-bot` (collaborator s právem zápisu, bez admin práv, token `write:repository`). `main` je chráněná: žádný push, merge jen správce `factory` a jen se zelenou CI. Robot tedy do `main` nedostane nic | Nejbližší ekvivalent v Gitea. Ověřeno naostro: push robota do `main` 403, merge robotem 405 |
| D76 | CI | Gitea Actions runner `act_runner` 0.6.1 v host režimu (služba `ci`), bez Docker socketu, jen v interní síti. Workflow: pytest a ruff povinně, mypy jen informativně. Registrační token vytvoří `gitea-init` přes REST API | Docker-in-Docker nebo socket by sandbox prolomil. Legacy e-shop má chyby typů už v původním stavu, povinné mypy by neprošlo nikdy |
| D77 | Merge | Merge provádí účet správce `factory`, ne robot, a jen když je CI zelená. Detail běhu ukazuje stav CI | Lidská brána zůstává člověku, robot si PR mergnout nemůže |
| D78 | Kill switch | Příznak v Redisu. `POST /api/kill-switch` nastaví příznak, vyprázdní frontu (`purge`), revokuje běžící úlohy (SIGTERM) a rozpracované běhy převede do `escalated` („Zastaveno člověkem“). Otevřené PR zůstávají. Uvolnění `POST /api/kill-switch/release`. Výsledek agenta, který doběhne po zastavení, se zahodí | Požadavek zadání. Příznak brání tomu, aby se zastavená práce znovu naplánovala |
| D79 | Chyby 401/403/404 od API | `AgentConfigurationError` ukončí běh eskalací hned, bez opakování | Neplatný klíč nebo chybějící model se dalším pokusem nespraví, jen by stál čas |
| D80 | Úklid | Po skončení běhu nebo po otevření PR se smaže pracovní kopie i exportované buildy. Starší běhy uklidí příkaz `cleanup_workspaces` | Sdílený volume jinak roste s každým během. Diff a test zůstávají v databázi |

## 2026-12-03 – milník 7

| # | Kontext | Rozhodnutí | Důvod |
| --- | --- | --- | --- |
| D81 | Které běhy měřit | Metriky počítají jen běhy variant A (`api`) a B (`sdk`). `fake` a `replay` se vynechávají | Skriptované a přehrané běhy nic nestojí a vždy uspějí, takže by zkreslily cenu i úspěšnost |
| D82 | Autonomní úspěšnost | Podíl dokončených běhů (bez rozpracovaných), které došly do `pr_open` nebo `merged`. Odmítnuté tickety jsou ve jmenovateli | Definice zadání „tickety, které došly do PR bez eskalace“. Rozpracovaný běh ještě není výsledek |
| D83 | Schválenost PR | Mergnuté PR / otevřené PR. „Bez úprav“ platí vždy, protože do větve PR zapisuje jen robot továrny | Továrna nemá jak zjistit ruční úpravy jinak. Do PR nikdo jiný nezapisuje |
| D84 | Lead time | Od startu běhu po otevření PR, ne od vytvoření ticketu | Replay a srovnání A/B pouští stejný ticket znovu i po dnech. Od vytvoření ticketu by se měřilo čekání, ne práce továrny |
| D85 | Cena za opravu | Veškerá útrata varianty (i neúspěšných běhů) / mergnuté PR. K tomu pomocná „cena za otevřený PR“ | Eskalace také stojí peníze. Bez merge by metrika neměla hodnotu |
| D86 | Regrese | Po merge Celery úloha `check_post_merge_ci` počká na CI větve `main` (20 pokusů po 15 s) a výsledek uloží do `Run.post_merge_ci`. Regrese = mergnutý PR s neúspěšnou CI na `main` | Nejjednodušší měřitelný signál. CI na `main` běží po každém merge. Běh #10 (z M5) jsem doplnil zpětně podle současného stavu `main` |
| D87 | Holdout pass rate | První verdikt Validátoru (`passed` / `scenario_failed`) / běhy, které došly k validaci | „Na první pokus“ ze zadání. Selhání infrastruktury se nepočítá jako verdikt |
| D88 | Chart.js a HTMX | Z CDN s pevnou verzí (Chart.js 4.4.7, htmx 2.0.4), stejně jako Bootstrap | Bez Node a bez buildu. Dashboard je pro lokální demo |
| D89 | HTMX polling | Seznam běhů a detail běhu se obnovují po 3 s jen dokud na běhu továrna pracuje (u detailu i dokud běží CI PR). Server pozná požadavek podle `HX-Request` a vrátí jen fragment | Když je hotovo, polling se sám zastaví a stránku zbytečně nezatěžuje |
| D90 | Replay | Varianta `replay` nahradí jen model. Záznam se vybírá podle názvu ticketu. N-té volání role dostane n-tou odpověď (pořadí podle auditu běhu). Chybějící záznam eskaluje hned. Pauza `REPLAY_STEP_SECONDS` (2 s) po volání | Sandbox, testy, holdout, PR i CI běží naostro, takže záznam se musí doopravdy prosadit. Pauza dovolí sledovat demo v dashboardu |
| D91 | Formát záznamu | JSON s celým obsahem zapisovaných souborů. `record_run` je rekonstruuje z diffu běhu nad původními soubory z dočasné kopie v sandboxu (id 1 000 000 + běh) | Audit ukládá jen výsledný diff. Sandbox má vždy čistou kopii původního repozitáře |
| D92 | Scénované záznamy | Tickety 2 a 3 mají ručně napsané záznamy se smyčkou (review: kontrola `quantity < 0` propustí nulu; holdout: `Decimal` bez `ROUND_HALF_UP`). Dashboard je označí jako „scénovaný záznam“. Tickety 1, 4 a 5 jsou ze skutečných běhů #13, #6 a #7 | Model v živém běhu obě chyby opravil napoprvé. Schváleno uživatelem v plánu M7 |
| D93 | Replay a Gitea | Replay publikuje do Git hostingu podle `GIT_HOSTING` (s `gitea` skutečné PR a CI). Varianta `fake` dál nikdy | Záznam obsahuje skutečný kód, PR v Gitea je součást dema |
| D94 | Nahrání dema | Video nahrává uživatel podle `docs/demo.md`. Repozitář obsahuje `scripts/demo.sh` (replay pěti ticketů) a screenshoty v `docs/img/` | Nahrávání obrazovky Claude Code neumí. Schváleno uživatelem |
| D95 | Oprava bez zlepšení | Validátor nechává projít opravu, která nezlepší žádnou skupinu scénářů (a nic nerozbije) | Chyba 7 nemá scénář (D60) a její správná oprava nesmí neprojít. Proti „opravě, která nic neopraví“ stojí červený test a Recenzent |
| D96 | Lint před PR | Sandbox spouští `ruff check shop tests` stejně jako CI. Orchestrátor ho volá po ověření červeného testu (neúspěch = nový pokus Reproduktora) i po patchi (patch se vrátí Programátorovi) | Živě: PR #14 prošel testy i holdoutem, ale CI ho zamítla kvůli stylu testu. Kontrola před PR je levnější než červená CI u člověka |

## 2026-12-03 – audit

| # | Kontext | Rozhodnutí | Důvod |
| --- | --- | --- | --- |
| D97 | Cross-site požadavky na API bez přihlášení | Middleware `ApiOriginMiddleware` odmítne zápisový požadavek na `/api/` s cizím `Origin` nebo `Sec-Fetch-Site: cross-site`. Vlastní origin a `CSRF_TRUSTED_ORIGINS` projdou | Nejjednodušší ochrana bez přihlášení. Prohlížeč hlavičky posílá vždy, curl a skripty je neposílají, takže zůstanou funkční |
| D98 | Vystavené porty | `factory`, `gitea` a `adminer` poslouchají jen na `127.0.0.1` (port zůstává 8080/3000/8081). `check-guardrails.sh` to kontroluje | Lab bez přihlášení nemá být vidět z místní sítě. Pravidlo workspace o portech zůstává zachované |
| D99 | Knihovny z CDN | Pevné verze s atributem `integrity` (SHA-384) a `crossorigin` | Kompromitovaná CDN nesmí spustit cizí kód v dashboardu, který umí mergovat |
| D100 | Gitea | Pin na `gitea/gitea:1.27`. Přechod na řadu 28.x je doporučení auditu | Tag `1` už nové verze nedostává a přechod na 28.x potřebuje přezkoušet inicializaci a Actions |
| D101 | markdownlint | `.markdownlint-cli2.jsonc`: bez limitu délky řádku, `MD024` jen pro sourozence. `docs/zadani.md` a `prompts/` se nekontrolují | Česká próza se nezalamuje. Zadání je od uživatele a prompty nejsou dokumentace |

## 2026-12-03 – provedení doporučení z auditu

| # | Kontext | Rozhodnutí | Důvod |
| --- | --- | --- | --- |
| D102 | Verze služeb | `postgres:18` s novým volume `db18-data` (PostgreSQL 18 ukládá data do `/var/lib/postgresql/18/docker`), `redis:8`, `gitea/gitea:28.4`. Převod dat přes `pg_dump`/`pg_restore` ve skriptu, starý volume zůstává jako záloha | Uživatel zvolil převod historie. Major upgrade Postgresu přímo na starém volume nejde. Gitea si databázi převede sama, záloha volume předem |
| D103 | Statické soubory | Knihovny dashboardu v repu (`web/static/vendor`), servíruje je WhiteNoise s `WHITENOISE_USE_FINDERS` (bez `collectstatic`). `factory` běží pod Gunicornem, `--reload` jen přes `GUNICORN_CMD_ARGS` v compose | Dashboard funguje offline a nezávisí na CDN. `runserver` není pro provoz. Kód je připojený z hostitele, takže reload zůstává |
| D104 | Přihlášení | `FACTORY_AUTH` (výchozí vypnuto). Zapnuté: Django login pro dashboard, API přijme session nebo `Authorization: Bearer FACTORY_API_TOKEN` (porovnání v konstantním čase). Veřejné zůstávají `/login`, `/api/health` a statické soubory. Účet přes `createsuperuser` | Volba uživatele: lab beze změny, sdílený provoz jedním přepínačem |
| D105 | Souběžné validace | Staging má `SHOP_SLOTS` nezávislých slotů (slot n = port 8000 + n, `POST /slots/{n}/deploy`). Validátor si vezme první volný slot přes zámek v Redisu `factory:staging-slot:{n}`. Compose: 3 sloty, worker concurrency 4 | Nejjednodušší rozšíření bez dalších kontejnerů. Každý slot má vlastní proces a tím i čistý globální stav |
| D106 | Model podle role | `ANTHROPIC_MODEL_<ROLE>` a `ANTHROPIC_EFFORT_<ROLE>`. Audit ukládá model, který skutečně odpověděl (`AgentCall.model`). Metriky mají tabulku podle varianty, role a modelu. Starší volání model nemají („neuvedeno“) | Levnější model pro čtecí role se dá posoudit jen na datech. Živé měření spustí uživatel (volba uživatele) |
| D107 | Mezera holdoutu | Neuzavírá se. Verdikt bez zlepšené skupiny nese varování a Integrátor ho dá do popisu PR i do časové osy | Uzavření by vyžadovalo změnit katalog e-shopu (hranice 1000 Kč přes HTTP nejde trefit). Člověk u lidské brány má vědět, že opravu ověřily jen testy a Recenzent |

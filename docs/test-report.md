# Report testování (2026-12-04)

Úplný průchod všemi kontrolami projektu, měření pokrytí a doplnění chybějících testů.

## Shrnutí

- Všechny kontroly prošly: testy, `mypy --strict`, `ruff check` a `ruff format --check` v pěti službách. Dále testy e-shopu, guardrails, ShellCheck, markdownlint a kontrola vygenerovaného tutoriálu.
- Přibylo **85 testů**: celkem 460 testů služeb továrny (dřív 375) a 17 testů e-shopu.
- Pokrytí služeb továrny je nově **96–100 %** (dřív 85–94 %).
- Žádná chyba v produkčním kódu se nenašla. Nové testy ověřují chybové a okrajové cesty, kterými se dřív žádný test nedostal.
- Testy nevolají skutečné API modelu ani nepotřebují internet. Celé ověření tak nic nestojí.

### Proč ne PHPUnit

Projekt je v Pythonu 3.13, PHPUnit (framework pro PHP) tu použít nejde. Stejnou roli plní **pytest** (+ `pytest-django`, `pytest-asyncio`) pro testy, **mypy --strict** pro statické typy (obdoba PHPStanu na nejvyšší úrovni) a **ruff** pro lint a formátování (obdoba PHP-CS-Fixeru). Pokrytí měří **pytest-cov** (coverage.py s větvemi), stejně jako PCOV nebo Xdebug u PHPUnit.

## Výsledky kontrol

| Kontrola | Výsledek |
| --- | --- |
| `factory` – pytest | 328 prošlo (dřív 290) |
| `agent-sandbox` – pytest | 55 prošlo (dřív 38) |
| `agent-runner` – pytest | 43 prošlo (dřív 36) |
| `staging` – pytest | 11 prošlo (dřív 4) |
| `egress` – pytest | 23 prošlo (dřív 7) |
| `mypy --strict` (všech 5 služeb) | bez chyb |
| `ruff check`, `ruff format --check` (všech 5 služeb) | bez chyb |
| `target-shop` – pytest | 17 prošlo |
| `scripts/check-guardrails.sh` | Guardrails v pořádku |
| ShellCheck (všechny `*.sh`) | bez nálezů |
| markdownlint (`**/*.md`) | 0 problémů |
| `tools/tutorial/build.py --check` | `docs/tutorial.html` je aktuální |

Služba `ci` (Gitea Actions runner) vlastní Python kód nemá, jen konfiguraci a entrypoint. Ten kontroluje ShellCheck a guardrails.

## Pokrytí kódu

Pokrytí řádků i větví (branch coverage), měřené `pytest --cov` v kontejneru každé služby.

| Služba | Před | Po | Co zůstává nepokryté |
| --- | ---: | ---: | --- |
| `factory` | 94 % | **99 %** | `manage.py` a `config/wsgi.py` (spouštěcí soubory Djanga), pár obranných větví |
| `agent-sandbox` | 93 % | **99 %** | 2 obranné řádky, kam se přes validaci vstupů nedá dostat |
| `agent-runner` | 92 % | **96 %** | `client_query` (skutečná session Claude Agent SDK – potřebuje API), obal MCP nástroje, obranná větev politiky |
| `staging` | 85 % | **100 %** | – |
| `egress` | 85 % | **98 %** | `asyncio.run(main())` ve startovacím bloku `__main__` |

Nepokryté zbytky jsou záměrné: buď by test potřeboval skutečný model (a stál peníze), nebo jde o spouštěcí kód, který ověřuje health check běžícího kontejneru.

## Nové testy podle služby

### `egress` – proxy jako jediná cesta ven (`tests/test_proxy_hardening.py`)

Proxy je bezpečnostní hranice, proto testy cílí na nepřátelský vstup. Ověřují, že proxy v žádném z těchto případů neotevře tunel:

- požadavek useknutý před koncem hlaviček, hlavičky delší než 16 KiB a klient, který po připojení mlčí, dostanou **400**;
- cíl bez portu, s nečíselným portem nebo bez hostitele dostane **400**;
- **pokusy obejít allowlist** (`host:port@evil`, `evil#host:port`, povolené jméno jako prefix cizí domény, jiná loopback adresa) dostanou 400 nebo 403;
- jiná metoda než přesně `CONNECT` (`GET`, `POST`, malými písmeny, `CONNECT2`) dostane **405**;
- adresa IPv6 v hranatých závorkách se správně rozparsuje;
- `main()` načte allowlist a port z prostředí.

Fixture `upstream` (lokální echo server místo API modelu) se přesunula do `tests/conftest.py`, aby ji sdílely oba testovací soubory.

### `staging` – nasazení buildů (`tests/test_staging_errors.py`)

- build bez `shop/app.py` a kořen `releases/` místo buildu se odmítnou;
- build, který naběhne, ale nikdy neodpoví zdravě (`/health` vrací 503), se po timeoutu zastaví a slot zůstane prázdný;
- proces, který ignoruje SIGTERM, se po ochranné lhůtě zabije přes SIGKILL;
- řídicí API odmítne neznámá pole v požadavku (**422**), takže přes něj nejde podstrčit další parametr;
- při ukončení aplikace se zastaví Gunicorn ve všech slotech;
- `create_default_app` čte prostředí a vždy vytvoří aspoň jeden slot.

### `agent-sandbox` – pracovní kopie agentů (`tests/test_api_errors.py`)

- všech 9 endpointů nad neexistující pracovní kopií vrací **404** (dřív to ověřovaly jen dva);
- neúspěšný `git clone` vrací **502** s důvodem;
- pozůstatek přerušeného klonu (adresář bez `.git`) se smaže a naklonuje znovu;
- `read_file` u neexistujícího, příliš velkého a binárního souboru vrací chybový výsledek pro model, ne výjimku;
- `run_pytest` jednoho souboru funguje a cesta mimo pracovní kopii se odmítne;
- Programátor smí `run_mypy`, Reproduktor nesmí `run_mypy` ani `run_ruff` (**403**);
- Reproduktor smí zapisovat jen testy `.py`;
- `create_default_app` a `Workspaces.from_env` čtou prostředí.

### `agent-runner` – varianta B (`tests/test_agent_edges.py`)

- `git_tracker` proti **skutečnému git repozitáři** s tagem `factory-baseline`: původní test pozná jako sledovaný, nový ne, cesta mimo repozitář i adresář bez gitu vrací „nesledováno“;
- odmítnutí od sandboxu (403) se modelu vrátí jako chyba nástroje se stavovým kódem;
- prázdný výstup nástroje se označí `(prázdný výstup)`;
- přepis konverzace vynechá prázdný text a obyčejné uživatelské zprávy a zvládne výsledek nástroje bez obsahu;
- zkracování dlouhých výstupů a převod obsahu bloků;
- `create_default_app` čte prostředí.

### `factory` – orchestrátor, dashboard a API

`tests/test_tasks_control.py` – Celery úlohy a sloty stagingu (proti skutečnému Redisu v kontejneru):

- kontrola CI na `main` po merge se opakuje, dokud je CI `pending`, a pak vrátí konečný stav;
- naplánuje se až po commitu transakce (`on_commit`);
- kill switch: `purge_queue` počítá zahozené úlohy a `revoke_running_steps` ukončí jen kroky běhů, ne jiné úlohy;
- dvě souběžné validace dostanou různé sloty stagingu, slot se uvolní i po pádu validace a při obsazených slotech přijde po limitu `TimeoutError`.

`tests/test_commands.py` – management příkazy:

- `record_run`: uloží záznam pro replay (rozdělení diffu na test a opravu, bez Validátoru, výchozí název souboru), odmítne neexistující a nedokončený běh, ohlásí nečitelný originál a diff, který maže soubor; dočasnou pracovní kopii v sandboxu uklidí i po chybě;
- `demo_replay`: chybějící demo tickety, zastavená továrna, ticket s rozpracovaným během a úplný průběh až po výpis výsledků.

`tests/test_error_paths.py` – chybové cesty:

- selhání Git hostingu při merge: dashboard ukáže chybu (**409**), API vrátí **502** a běh zůstane `pr_open`;
- replay při zapnutém kill switchi vrátí **409**;
- nedostupná Gitea zobrazí stav CI „unknown“ místo pádu stránky;
- při výpadku Redisu stránky dál fungují, jen bez banneru kill switche;
- výpadek sandboxu při ověřování červeného testu i při kontrole patche je neúspěšný pokus. Běh skončí eskalací a **nikdy neotevře PR**;
- `halt` nechá dokončený běh beze změny;
- klient sandboxu: `lint`, `diff`, `discard` a chybová odpověď bez JSON;
- výstup Programátora a abstraktní základ výstupů rolí;
- holdout scénář, který čeká JSON a dostane HTML, selže s jasnou zprávou;
- diffy: dva hunky v jednom souboru, diff bez cesty, neplatná hlavička hunku, překrývající se hunky a neznámý řádek;
- textové popisy modelů (admin, logy).

## Jak to spustit

Všechno běží v Dockeru. Python, pytest ani ruff se na hostiteli neinstalují.

```bash
docker compose up -d --build --wait
for s in factory agent-sandbox agent-runner staging egress; do
  docker compose exec $s pytest --cov
  docker compose exec $s mypy --strict .
  docker compose exec $s ruff check .
  docker compose exec $s ruff format --check .
done
docker compose run --rm target-shop pytest
sh scripts/check-guardrails.sh
```

Služby `agent-sandbox`, `agent-runner`, `staging` a `egress` mají kód připojený jen pro čtení. Po změně testů je restartuj (`docker compose restart agent-sandbox`).

## Doporučení

- **Verzovat měření pokrytí.** `pytest-cov` a nastavení `[tool.coverage]` jsou v `pyproject.toml` a `uv.lock` všech pěti služeb zatím jen v pracovním adresáři (necommitnuté). Bez nich `pytest --cov` po čistém naklonování nefunguje. Nové testy samotné na nich nezávisí.
- **Práh pokrytí v CI.** Po zaverzování by stálo za to přidat `--cov-fail-under` (třeba 95 %), aby pokrytí tiše neklesalo.
- **`manage.py` a `wsgi.py` vyřadit z měření** (`omit`). Jsou to spouštěcí soubory, jejich běh ověřuje health check kontejneru.
- **Živý běh s modelem** (varianty A a B) automatické testy záměrně nepokrývají. Ověřuje se ručně podle `docs/demo.md` s limitem `RUN_MAX_COST_USD`.

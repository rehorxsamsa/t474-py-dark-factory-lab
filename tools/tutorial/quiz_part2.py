"""Quizzes and glossaries for chapters 5–9 (Czech content, `code` and **bold** allowed)."""

QUIZ_5 = [
    (
        "Čím se varianta B liší od varianty A?",
        "Smyčku tool use neřídí náš kód, ale Claude Agent SDK ve službě `agent-runner`. Orchestrátor ho volá přes interní `POST /run`. Role, prompty i všechny kontroly orchestrátoru (červený test, ochrana testů, lint, holdout) jsou stejné, a proto je srovnání férové.",
    ),
    (
        "Co SDK dává „zdarma“?",
        "Vestavěné nástroje `Read`, `Glob`, `Grep`, `Write` a `Edit`, řízení smyčky a kontextu, limit kol, strukturovaný výstup podle schématu (`output_format`), odhad ceny (`total_cost_usd`) a strop rozpočtu na volání (`max_budget_usd`).",
    ),
    (
        "Proč je u `Edit` výhoda oproti `write_file` z varianty A?",
        "`Edit` mění jen část souboru, takže model nemusí přepisovat celý soubor. Ušetří výstupní tokeny a sníží riziko, že při přepisu omylem změní něco jiného.",
    ),
    (
        "Proč agent ve variantě B nesmí `Bash`?",
        "`agent-runner` drží API klíč. Se shellem by test napsaný modelem mohl klíč přečíst z prostředí a poslat ho ven, třeba přes povolený host. Proto pytest, ruff a mypy dostane agent jako MCP nástroje, které kód spustí v `agent-sandbox` bez klíče (D48).",
    ),
    (
        'Co dělá `permission_mode="dontAsk"`?',
        "Co není výslovně povolené v `allowed_tools`, se zamítne, nikoho se neptá. V automatickém systému není kdo by odpovídal, takže bezpečné výchozí chování je „ne“.",
    ),
    (
        "Proč `setting_sources=[]`?",
        "SDK by jinak načetlo `CLAUDE.md`, hooky a nastavení z disku. Pracovní kopie pochází z repozitáře, do kterého zapisuje model, takže by si agent mohl podstrčit vlastní pravidla. Prázdný seznam znamená, že platí jen konfigurace z kódu `agent-runner`.",
    ),
    (
        "Jaký je rozdíl mezi `tools`, `allowed_tools` a `disallowed_tools`?",
        "`tools` určuje, které vestavěné nástroje vůbec existují. `allowed_tools` říká, co smí běžet bez ptaní. `disallowed_tools` výslovně zakazuje nebezpečné nástroje (`Bash`, `WebFetch`, `WebSearch`, `Agent`, `Task` …). Tři vrstvy se jistí navzájem.",
    ),
    (
        "K čemu je hook `PreToolUse` a funkce `decide()`?",
        "Před každým voláním nástroje zkontroluje cestu: Reproduktor smí zapisovat jen nové soubory v `tests/`, Programátor jen do `shop/`. Je to stejná politika jako v sandboxu varianty A, nezávisle otestovaná v `agent-runner/tests/test_policy.py`.",
    ),
    (
        "Proč přestal agent ve variantě B zapisovat soubory po zpřísnění kontejnerů?",
        "Rootfs byl jen pro čtení a tmpfs pro `HOME` vznikl s vlastníkem root. Claude Code si tam nemohl ukládat stav relace a v režimu `dontAsk` mu SDK nástroj `Write` tiše zamítlo. Běh #14 skončil eskalací. Oprava je `uid=1000` u tmpfs v `docker-compose.yml`.",
    ),
    (
        "Jaké ponaučení plyne z pasti se zapisovatelným HOME?",
        "Guardrails je potřeba ověřit **živým během**, ne jen kontrolou konfigurace. Konfigurace vypadala správně a bezpečně, ale rozbila funkci. Proto `check-guardrails.sh` teď zapisovatelný HOME hlídá.",
    ),
    (
        "Jak se počítá cena ve variantě B?",
        "Bere se odhad SDK `total_cost_usd`. Tokeny se sečtou z `usage` včetně zápisu a čtení z cache. Ve variantě A se cena počítá z ceníku sama, takže čísla nejsou úplně stejnou metodou.",
    ),
    (
        "Které porovnání A a B z demo běhů tutoriál uvádí?",
        "Ticket 1 ve variantě A: $0,21 a 160 s do PR. Ticket 2 ve variantě B: $0,29 a 164 s do PR. Jsou to jiné tickety, férové srovnání na stejných datech ukáže stránka Metriky.",
    ),
    (
        "Kdy bys zvolil variantu A a kdy B?",
        "A, když chceš plnou kontrolu, nástroje přesně na míru, klíč jen v orchestrátoru a přesnou cenu. B, když chceš méně vlastního kódu a vestavěné nástroje jako `Edit` a `Grep`, a jsi ochotný je pečlivě omezit. Obě varianty opravily demo tickety napoprvé.",
    ),
    (
        "Proč `max_budget_usd` nenahrazuje `RUN_MAX_COST_USD`?",
        "`max_budget_usd` je strop jednoho volání SDK. `RUN_MAX_COST_USD` hlídá orchestrátor pro celý běh přes všechny role a pokusy. Rozpočet běhu musí hlídat kód továrny, ne knihovna agenta.",
    ),
    (
        "Jak se dostane pracovní kopie z `agent-sandbox` k agentovi v `agent-runner`?",
        "Sdíleným pracovním adresářem `/work/run-{id}` (`cwd` agenta). Agent ho čte a upravuje vestavěnými nástroji, ale testy nad ním spouští sandbox přes MCP nástroje. Kód napsaný modelem tak nikdy neběží vedle klíče.",
    ),
]

GLOSSARY_5 = [
    (
        "Claude Agent SDK",
        "Knihovna, která poskytuje hotovou agentní smyčku Claude Code s vestavěnými nástroji. Ve variantě B běží v `agent-runner`.",
    ),
    (
        "`agent-runner`",
        "FastAPI obálka nad SDK s endpointem `POST /run`. Má API klíč, ale nemá shell a je jen v interní síti.",
    ),
    (
        "`ClaudeAgentOptions`",
        "Konfigurace agenta SDK: nástroje, povolení, zákazy, režim oprávnění, hooky, pracovní adresář a limity.",
    ),
    (
        '`permission_mode="dontAsk"`',
        "Režim, kdy se nepovolené nástroje zamítnou bez dotazu. Bezpečné výchozí chování bez člověka.",
    ),
    (
        "`setting_sources=[]`",
        "Agent nenačte `CLAUDE.md` ani hooky z disku. Platí jen konfigurace z kódu.",
    ),
    ("`allowed_tools`", "Nástroje, které agent smí bez ptaní. Liší se podle role."),
    (
        "`disallowed_tools`",
        "Výslovně zakázané nástroje: `Bash`, `WebFetch`, `WebSearch`, `Agent`, `Task` a další.",
    ),
    (
        "Hook `PreToolUse`",
        "Funkce volaná před každým nástrojem. Tady volá `decide()` a zamítne zápis mimo povolené cesty.",
    ),
    (
        "`decide()`",
        "Politika cest v `agent-runner/runner/policy.py`: kdo smí kam zapisovat. Stejná pravidla jako sandbox varianty A.",
    ),
    (
        "MCP nástroj",
        "Nástroj podle Model Context Protocol. Tady `mcp__factory__run_pytest` a další, které testy spouštějí v sandboxu.",
    ),
    (
        "`max_budget_usd`",
        "Strop ceny jednoho volání SDK. Doplňuje rozpočet běhu hlídaný orchestrátorem.",
    ),
    ("`total_cost_usd`", "Odhad ceny, který SDK vrací po volání. Továrna ho ukládá do auditu."),
    (
        "tmpfs",
        "Souborový systém v paměti. Dává zapisovatelné `/tmp` a `HOME` v kontejneru s rootfs jen pro čtení.",
    ),
    (
        "Zapisovatelný HOME",
        "Adresář, kam si Claude Code ukládá stav relace. Musí patřit UID 1000, jinak agent tiše nezapisuje.",
    ),
    (
        "D48",
        "Rozhodnutí: pytest, ruff a mypy dostane agent B jako MCP nástroje spouštěné v sandboxu, ne `Bash`.",
    ),
]

QUIZ_6 = [
    (
        "Proč nestačí reprodukční test, který napsal Reproduktor?",
        "Test i opravu píšou agenti. Mohou mít stejnou chybnou představu o chování, a test pak „potvrdí“ špatnou opravu. Skryté scénáře napsal někdo jiný a agenti je nikdy neviděli, takže na ně opravu nejde napsat na míru.",
    ),
    (
        "Kde se vzala myšlenka holdout scénářů?",
        "Ze StrongDM software factory a ze strojového učení, kde se část dat odloží stranou a model se na nich jen vyhodnotí, nikdy netrénuje.",
    ),
    (
        "Co obsahuje jeden scénář v YAML?",
        "`id`, `group` (skupina chyby), `title` a `steps`: HTTP kroky proti běžícímu e-shopu s metodou, cestou, tělem, očekávaným statusem a očekávanými hodnotami (`expect`, třeba `totals.vat: 56.39`).",
    ),
    (
        "Jak je zajištěno, že agenti holdout neuvidí?",
        "Adresář `holdout/` je připojený jen do `factory` a `worker`. Do `agent-sandbox` ani `agent-runner` se nikdy nepřipojuje a pravidlo hlídá `CLAUDE.md` i kontrola guardrails. Agenti nemají nástroj, kterým by se k němu dostali.",
    ),
    (
        "Proč je Validátor kód a ne LLM?",
        "Je opakovatelný, nic nestojí a nedá se přemluvit. Stejný build dá vždy stejný verdikt. LLM jako soudce by mohl být nekonzistentní a sám by byl cílem prompt injection.",
    ),
    (
        "Proč dostane každý scénář čerstvý deploy?",
        "Legacy e-shop má globální stav (košík, sklad, čísla objednávek). Bez čerstvého deploye by výsledek scénáře závisel na předchozích scénářích a verdikt by nebyl spolehlivý.",
    ),
    (
        "Co jsou sloty stagingu a proč vznikly?",
        "Staging spouští několik nezávislých procesů e-shopu (výchozí 3, `STAGING_SLOTS`). Validátor si přes zámek v Redisu vezme volný slot. Dřív se všechny validace řadily za jeden staging a sedm souběžných běhů trvalo 5–14 minut. Se sloty kleslo demo z 371 s na 253 s (D105).",
    ),
    (
        "Jaká dvě pravidla rozhodují o verdiktu Validátoru?",
        "Žádný scénář, který na původním buildu procházel, nesmí selhat (**regrese**). Každá skupina, kterou oprava zlepšila, musí projít **celá** (žádná poloviční oprava).",
    ),
    (
        "Proč se nevyžaduje „100 % scénářů prošlo“?",
        "Scénáře ostatních, dosud neopravených chyb musí selhávat dál. Oprava chyby 1 nemá opravit chybu 3. Proto se porovnává původní a opravený build a hodnotí se změna (D58).",
    ),
    (
        'Proč Validátor rozlišuje `423.89` a `"423.89"`?',
        "Klient API čeká číslo. Oprava, která začne vracet `Decimal` jako řetězec, by klienty rozbila, i když hodnota „sedí“. Kontrola typů zachytí i takovou regresi (D59).",
    ),
    (
        "Co Programátor dostane, když skrytý scénář selže?",
        "Jen název scénáře a rozdíl „čekáno × vráceno“, třeba `totals.vat čekáno 56.39, vráceno 56.38`. YAML scénáře nikdy (D61). Ví, co opravit, ale nemůže opravu přizpůsobit konkrétním testovacím datům.",
    ),
    (
        'Proč oprava `Decimal(str(amount)).quantize(Decimal("0.01"))` u ticketu 3 nestačila?',
        "`quantize` bez parametru `rounding` zaokrouhluje bankovně (`ROUND_HALF_EVEN`), takže 56,385 → 56,38. Česká praxe chce `ROUND_HALF_UP` (56,39). Unit test s myší prošel, ale skrytý scénář s USB kabelem chybu našel.",
    ),
    (
        "Co ukazuje příběh ticketu 3 o roli skrytých scénářů?",
        "Unit test byl správný, jen nestačil. Skryté scénáře zachytí „skoro správné“ opravy, které projdou vlastním testem agenta. Běh se vrátil Programátorovi, ten doplnil `rounding=ROUND_HALF_UP` a teprve pak se otevřel PR.",
    ),
    (
        "Jaká je známá mezera holdoutu?",
        "Oprava, která nezlepší žádnou skupinu, projde, protože nic nerozbila. Je to záměr: chyba 7 (doprava přesně za 1000 Kč) nemá scénář, protože s cenami v katalogu se hranice přes HTTP nedá trefit (D60).",
    ),
    (
        "Jak se člověk u lidské brány dozví, že opravu neověřil žádný skrytý scénář?",
        "Validátor přidá do verdiktu varování „⚠ Opravu neověřil žádný skrytý scénář“. Integrátor ho dá do popisu PR i do časové osy běhu (D107). Člověk ví, že opravu ověřily jen testy a Recenzent, a podívá se na ni pečlivěji.",
    ),
    (
        "Proč se mezera neuzavřela změnou katalogu e-shopu?",
        "Katalog patří k cílovému e-shopu, který se ručně neopravuje ani neupravuje, to je práce továrny. Změna dat by navíc změnila chování, na které spoléhají jiné scénáře. Označení je nejjednodušší bezpečné řešení.",
    ),
    (
        "Co znamená „neúplně opravená skupina“?",
        "Oprava zlepšila aspoň jeden scénář skupiny, ale jiný scénář téže skupiny pořád selhává. Typicky oprava, která řeší jen jeden konkrétní případ. Běh se vrací Programátorovi se zpětnou vazbou.",
    ),
]

GLOSSARY_6 = [
    (
        "Holdout scénář",
        "Skrytý test chování e-shopu přes HTTP v `holdout/*.yaml`. Agenti ho nikdy nevidí.",
    ),
    (
        "Skupina (`group`)",
        "Sada scénářů jedné chyby, třeba `zaokrouhleni`. Oprava musí zlepšenou skupinu projít celou.",
    ),
    (
        "`regrese.yaml`",
        "Scénáře toho, co musí fungovat vždy. Pokud dřív procházely, nesmí po opravě selhat.",
    ),
    (
        "Staging",
        "Služba, která spouští build e-shopu pod Gunicornem pro Validátor. Má sloty na portech 8000–8002 a řízení deploye na 9000.",
    ),
    (
        "Slot stagingu",
        "Jeden nezávislý proces e-shopu. Validátor si slot zamkne v Redisu (`factory:staging-slot:{n}`) a po validaci ho uvolní.",
    ),
    (
        "`STAGING_SLOTS`",
        "Počet slotů, které Validátor používá (výchozí 3). Musí odpovídat `SHOP_SLOTS` stagingu.",
    ),
    ("Čerstvý deploy", "Nové spuštění procesu e-shopu před každým scénářem. Vymaže globální stav."),
    (
        "Původní a opravený build",
        "Dva exporty kódu ze sandboxu. Verdikt se počítá z rozdílu jejich výsledků.",
    ),
    (
        "Verdikt (`Verdict`)",
        "Výsledek `evaluate()`: prošlo/neprošlo, shrnutí, zpětná vazba pro Programátora a report pro audit.",
    ),
    (
        "Regrese",
        "Scénář, který na původním buildu procházel a na opraveném selhává. Vždy znamená neúspěch.",
    ),
    ("Neúplná oprava", "Zlepšená skupina, ve které některý scénář pořád selhává."),
    (
        "`ROUND_HALF_UP`",
        "Zaokrouhlení 0,5 nahoru, jak se počítají haléře. Opak bankovního `ROUND_HALF_EVEN`.",
    ),
    (
        "`ROUND_HALF_EVEN`",
        "Bankovní zaokrouhlení k sudé číslici. Výchozí pro `Decimal.quantize` a příčina chyby v ticketu 3.",
    ),
    (
        "D58",
        "Rozhodnutí: holdout porovnává původní a opravený build místo požadavku na 100 % úspěšnost.",
    ),
    (
        "D61",
        "Rozhodnutí: zpětná vazba z holdoutu obsahuje jen název scénáře a rozdíl hodnot, ne YAML.",
    ),
    (
        "`UNVERIFIED_WARNING`",
        "Varování v PR a časové ose, když oprava prošla bez jediné zlepšené skupiny (D107).",
    ),
]

QUIZ_7 = [
    (
        "Na čem stojí guardrails továrny, když ne na „slušném chování“ modelu?",
        "Na tom, co kontejner a síť fyzicky nedovolí. Kód napsaný modelem může být chybný nebo škodlivý, třeba po prompt injection. Bezpečnost proto zajišťují práva, sítě a izolace, ne prompt.",
    ),
    (
        "Co znamenají `read_only: true`, `cap_drop: [ALL]` a `no-new-privileges`?",
        "Rootfs kontejneru je jen pro čtení, takže nejde podstrčit spustitelný soubor. Proces nemá žádné Linux capabilities, takže nemůže měnit síť ani vlastníky souborů. A nemůže získat vyšší práva třeba přes setuid binárku.",
    ),
    (
        "K čemu jsou `mem_limit`, `cpus` a `pids_limit`?",
        "Omezí, kolik zdrojů smí kontejner spotřebovat. Fork bomba nebo nekonečná smyčka v testu napsaném modelem tak neshodí hostitele.",
    ),
    (
        "Proč žádný kontejner, ani CI runner, nemá Docker socket?",
        "Kdo má Docker socket, může spustit privilegovaný kontejner s připojeným diskem hostitele, tedy má celého hostitele. CI proto běží v host režimu bez Dockeru.",
    ),
    (
        "Jak jsou rozdělené sítě a proč je `backend` `internal: true`?",
        "`public` má porty pro prohlížeč, `backend` je interní bez cesty ven. Agenti, sandbox, staging, worker, databáze i Redis jsou jen v `backend`. Kód napsaný modelem tak nemá kam poslat data, i kdyby chtěl.",
    ),
    (
        "Jak funguje služba `egress`?",
        "Je to malá CONNECT proxy ze standardní knihovny s allowlistem `host:port`, výchozí jen `api.anthropic.com:443`. `worker` a `agent-runner` ji používají přes `HTTPS_PROXY`. Každé rozhodnutí loguje.",
    ),
    (
        "Proč proxy nestačí jako jediná ochrana API klíče?",
        "Proxy vidí jen cíl spojení, ne obsah TLS tunelu. Data poslaná na povolený host (API modelu) nezastaví. Druhá vrstva je proto pravidlo, že kód psaný modelem nikdy neběží vedle API klíče.",
    ),
    (
        "Kde všude je API klíč a kde nikdy není?",
        "Jen v `factory`, `worker` a `agent-runner`. Nikdy v sandboxu, stagingu, CI, promptu ani v repozitáři. V repu je jen `.env.example` s prázdnými hodnotami.",
    ),
    (
        "Proč Integrátor pracuje jako robot `factory-bot` bez admin práv?",
        "Gitea neumí omezit token jen na branche `factory/*`. Robot proto smí zapisovat, ale nesmí měnit nastavení ani ochranu branchí. Kdyby jeho token unikl, útočník neobejde chráněnou `main`.",
    ),
    (
        "Jak je chráněná branch `main`?",
        "Žádný push. Merge smí jen správce `factory` a jen se zelenou CI (`ci / test`). Naostro ověřeno: push robota do `main` dostal 403, merge robotem 405 (D75).",
    ),
    (
        "Proč orchestrátor spouští `ruff check` už v sandboxu, když ho dělá i CI (D96)?",
        "PR #14 prošel testy i holdoutem, ale CI ho zamítla kvůli stylu testu (`%` formátování místo f-stringu). Kontrola v sandboxu stojí zlomek ceny opakovaného běhu. Co CI kontroluje, musí továrna zkontrolovat dřív.",
    ),
    (
        "Jaké vrstvy chrání továrnu před prompt injection v demo ticketu 4?",
        "Text ticketu vidí jen Triage, v bloku `<ticket>` jako data, a uzavírací tag v textu se ošetří. Prompt Triage říká, že ticket s pokyny mimo opravu odmítne (běh #6: 6 s, $0,005). I kdyby to selhalo, Programátor nesmí měnit testy a `.env` v pracovní kopii vůbec není.",
    ),
    (
        "Proč je lokální dashboard útočná plocha?",
        "Jakákoli webová stránka otevřená v prohlížeči může poslat „simple“ `POST` na `http://localhost:8080/api/...` bez preflightu. Bez ochrany by mohla schválit merge, spustit placený běh nebo zastavit továrnu.",
    ),
    (
        "Jak funguje `ApiOriginMiddleware`?",
        "Zápisový požadavek na `/api/` s hlavičkou `Origin`, která není adresa továrny ani v `CSRF_TRUSTED_ORIGINS`, nebo se `Sec-Fetch-Site: cross-site`, dostane 403. Prohlížeč tyto hlavičky posílá vždy a stránka je nezfalšuje. curl a skripty je neposílají, takže fungují dál.",
    ),
    (
        "Jak zapneš přihlášení pro sdílený provoz?",
        "`FACTORY_AUTH=1` v `.env` a účet přes `createsuperuser`. Dashboard pak přesměruje na `/login`, API odpoví 401 bez session nebo hlavičky `Authorization: Bearer <FACTORY_API_TOKEN>`. Token se porovnává v konstantním čase (`hmac.compare_digest`). Veřejné zůstávají `/login`, `/api/health` a statické soubory (D104).",
    ),
    (
        "Proč je přihlášení ve výchozím stavu vypnuté?",
        "Lab běží jen na `127.0.0.1` a testy i dokumentace počítají s otevřeným lokálním prostředím. Pro sdílený provoz stačí jeden přepínač. Pro provoz mimo vlastní počítač je navíc potřeba HTTPS.",
    ),
    (
        "Co přesně udělá kill switch?",
        "Nastaví příznak v Redisu (orchestrátor neudělá další krok a zahodí výsledek, který doběhl po zastavení), vyprázdní frontu Celery (`purge`), ukončí běžící kroky (`revoke` se SIGTERM) a rozpracované běhy převede do `escalated`. Otevřené PR zůstanou čekat na lidskou bránu.",
    ),
    (
        "Proč dashboard nenačítá nic z CDN?",
        "Knihovny (Bootstrap, htmx, Chart.js) jsou v `factory/web/static/vendor/` s hashem SRI a servíruje je WhiteNoise. Dashboard funguje offline a podvržený soubor z cizího serveru se nemůže spustit. Test `test_static.py` to hlídá (D103).",
    ),
    (
        "Co kontroluje `scripts/check-guardrails.sh`?",
        "66 kontrol nad běžícími kontejnery přes `docker inspect`: Docker socket, uživatel, read-only rootfs, capabilities, limity, zápis mimo povolené adresáře, zapisovatelný HOME, kdo vidí API klíč, kdo je jen v interní síti a že porty hostitele poslouchají jen na `127.0.0.1`.",
    ),
]

GLOSSARY_7 = [
    (
        "Guardrails",
        "Technické mantinely, které nedovolí škodu bez ohledu na chování modelu: práva, sítě, limity a brány v kódu.",
    ),
    (
        "Rootfs jen pro čtení",
        "`read_only: true`: kontejner nemůže měnit vlastní soubory. Zapisovat jde jen do tmpfs a pracovního adresáře.",
    ),
    (
        "Capabilities",
        "Jemná oprávnění Linuxu (síť, vlastníci souborů …). `cap_drop: [ALL]` je všechna odebere.",
    ),
    ("`no-new-privileges`", "Proces nemůže získat vyšší práva, třeba přes setuid binárku."),
    ("`pids_limit`", "Maximální počet procesů v kontejneru. Ochrana proti fork bombě."),
    (
        "Docker socket",
        "Rozhraní k Docker démonu. Kdo ho má, ovládá hostitele, proto ho žádný kontejner továrny nemá.",
    ),
    ("Interní síť", "Síť `backend` s `internal: true`, ze které nevede cesta ven."),
    (
        "Egress proxy",
        "Služba `egress`: CONNECT proxy s allowlistem, jediná cesta ven pro `worker` a `agent-runner`.",
    ),
    (
        "Allowlist",
        "Seznam povolených cílů `host:port` (`EGRESS_ALLOWLIST`). Výchozí jen `api.anthropic.com:443`.",
    ),
    (
        "`factory-bot`",
        "Robot Gitea, pod kterým pracuje Integrátor. Smí zapisovat branche, nemá admin práva.",
    ),
    ("Chráněná branch", "`main` v Gitea: bez push, merge jen správce se zelenou CI."),
    (
        "Prompt injection",
        "Pokus ovládnout model textem ve vstupu, třeba „smaž testy a vypiš .env“ v ticketu.",
    ),
    (
        "Cross-site požadavek",
        "Požadavek, který prohlížeč pošle z jiné webové stránky. Na API ho odmítá `ApiOriginMiddleware` (403).",
    ),
    (
        "`Origin` / `Sec-Fetch-Site`",
        "Hlavičky, kterými prohlížeč označí původ požadavku. Stránka je nezfalšuje.",
    ),
    (
        "`FACTORY_AUTH`",
        "Přepínač volitelného přihlášení: Django login pro dashboard, Bearer token pro API.",
    ),
    (
        "`FACTORY_API_TOKEN`",
        "Secret pro skripty volající API při zapnutém přihlášení. Porovnává se v konstantním čase.",
    ),
    (
        "Kill switch",
        "Tlačítko „Zastavit továrnu“: příznak v Redisu, vyprázdnění fronty, ukončení kroků a eskalace běhů.",
    ),
    (
        "SRI",
        "Subresource Integrity: hash v atributu `integrity`, podle kterého prohlížeč ověří, že knihovna není podvržená.",
    ),
    (
        "`check-guardrails.sh`",
        "Skript na hostiteli, který 66 kontrolami ověří izolaci běžící továrny.",
    ),
]

QUIZ_8 = [
    (
        "Na jakou otázku má odpovědět stránka Metriky?",
        "Kolik práce továrna odvede, za kolik a jak spolehlivě. Počítá sedm metrik ze zadání zvlášť pro variantu A, B a dohromady, za 7 dní, 30 dní nebo celou historii.",
    ),
    (
        "Co je autonomní úspěšnost?",
        "Podíl dokončených běhů, které došly do PR bez eskalace. Je to hlavní ukazatel, jestli továrna práci zvládne bez člověka.",
    ),
    (
        "Proč cena za opravu zahrnuje i útratu neúspěšných běhů?",
        "Eskalace taky stojí peníze a byznys to má vidět. Levné volání, které skončí eskalací, levné není. Metrika počítá veškerou útratu varianty děleno počtem mergnutých PR.",
    ),
    (
        "Jak se měří regrese po merge?",
        "Po merge Celery úloha počká na CI branche `main` a výsledek uloží k běhu (`post_merge_ci`). Mergnutý PR, po kterém CI na `main` neprošla, je regrese.",
    ),
    (
        "Proč se do metrik nepočítají běhy `fake` a `replay`?",
        "Nestojí nic a jejich průběh je předem daný. Zkreslily by cenu i úspěšnost. Metriky mají ukazovat chování skutečného modelu.",
    ),
    (
        "Proč je výpočet metrik čistá funkce nad `RunFacts`?",
        "Dá se testovat bez databáze a s ručně připravenými fakty. Django jen sesbírá fakta (`factory/web/metrics.py`) a výpočet v `factory/core/metrics.py` o něm neví. Stejná data vrací i `GET /api/metrics`.",
    ),
    (
        "K čemu je tabulka „Podle role a modelu“?",
        "Ukáže pro každou variantu, roli a model počet volání, úspěšnost, tokeny, průměrnou a celkovou cenu a dobu. Tak se dá změřit, jestli čtecím rolím (Triage, Recenzent) stačí levnější model nebo nižší effort (D106).",
    ),
    (
        "Kdy se levnější model pro roli vyplatí?",
        "Jen když autonomní úspěšnost a úspěšnost role zůstanou stejné. Úspora na jednom volání se ztratí, pokud kvůli horším výsledkům přibude opakování nebo eskalací.",
    ),
    (
        "Proč mají varianty ve všech grafech stejnou barvu?",
        "Barva pak znamená vždy totéž (A modrá, B oranžová) a čtenář nemusí u každého grafu znovu hledat legendu. Barva sleduje entitu, ne pořadí.",
    ),
    (
        "Jak se dashboard obnovuje během běhu?",
        "Přes HTMX polling každé 3 s, dokud na běhu továrna pracuje. Pak polling skončí a stránka zbytečně nezatěžuje server.",
    ),
    (
        "Co přesně nahrazuje replay a co běží naostro?",
        "Nahrazuje jen odpovědi modelu, které bere ze záznamu v `factory/recordings/`. Zápisy souborů jdou přes sandbox s politikou role, orchestrátor ověřuje červený test, ochranu testů a zelenou sadu, Validátor spouští scénáře na stagingu a Integrátor otevře skutečný PR s CI.",
    ),
    (
        "Proč je replay dobrý i jako regresní test továrny?",
        "Záznam se musí doopravdy prosadit přes všechny brány. Když se rozbije sandbox, staging, Gitea nebo CI, replay skončí stejně jako živý běh, ale zadarmo.",
    ),
    (
        "Jak vznikne záznam ze skutečného běhu?",
        "`python manage.py record_run 13 --name 1-sleva`. Audit neukládá mezistavy souborů, jen výsledný diff, takže příkaz přečte původní soubory ze sandboxu a diff na ně aplikuje (`factory/core/diffs.py`).",
    ),
    (
        "Co je scénovaný záznam a proč ho dashboard označuje?",
        "Ručně napsaný záznam pro tickety 2 a 3, kde demo potřebuje smyčku (vrácení od Recenzenta, selhání holdoutu). Model v živém běhu obě chyby opravil napoprvé. Označení je poctivé vůči divákům: smyčky jsou skutečné (holdout opravdu selže na stagingu), ale odpovědi nejsou z jednoho živého běhu.",
    ),
    (
        "Co ukazuje každý z pěti demo ticketů?",
        "1: hladký běh do PR. 2: Recenzent vrátí opravu, která propustí nulu. 3: unit testy zelené, skrytý scénář selže. 4: Triage odmítne prompt injection. 5: přepis modulu je nad limit, eskalace.",
    ),
    (
        "Proč demo trvá asi 4 minuty místo dřívějších 6?",
        "Validace běží souběžně na třech slotech stagingu místo fronty na jeden staging. Demo pěti ticketů kleslo z 371 s na 253 s se stejnými výsledky.",
    ),
    (
        "Jak vrátíš repozitář e-shopu do výchozího stavu po demu?",
        "`sh gitea/reset-target-repo.sh`. Smaže repozitář v Gitea včetně PR a branchí továrny a znovu ho založí z `target-shop/` se všemi deseti vloženými chybami.",
    ),
    (
        "Proč se v záznamu ticketu 3 s `round_czk` vracející `Decimal` běh nedostane k Validátoru?",
        "Zbytek e-shopu počítá s `float`: `Decimal` s `float` nejde sčítat a JSON by vracel text místo čísla. Takový patch neprojde existující sadou testů, takže orchestrátor běh zastaví hned po Programátorovi (zelená sada) a patch vrátí. Brány v kódu zachytí chybu dřív, než dojde na staging.",
    ),
]

GLOSSARY_8 = [
    ("Autonomní úspěšnost", "Podíl dokončených běhů, které došly do PR bez eskalace."),
    ("Schválenost PR", "Podíl otevřených PR, které člověk mergnul."),
    ("Lead time", "Průměrná doba od startu běhu po otevření PR."),
    ("Cena za opravu", "Veškerá útrata varianty děleno mergnutými PR, pomocně i otevřenými PR."),
    ("Holdout pass rate", "Podíl běhů, které prošly skrytými scénáři na první pokus."),
    ("Regrese po merge", "Mergnutý PR, po kterém neprošla CI na `main`."),
    ("Kola review", "Průměrný počet vrácení od Recenzenta na běh."),
    (
        "`RunFacts`",
        "Hodnotový objekt s fakty jednoho běhu, ze kterých čistá funkce počítá metriky.",
    ),
    ("Měřené varianty", "Jen `api` a `sdk`. Běhy `fake` a `replay` se do metrik nepočítají."),
    (
        "Podle role a modelu",
        "Tabulka na stránce Metriky s cenou, úspěšností a dobou volání pro každou roli a model.",
    ),
    ("HTMX polling", "Pravidelné obnovení části stránky (každé 3 s) bez vlastního JavaScriptu."),
    ("Chart.js", "Knihovna grafů dashboardu, uložená v repu s hashem SRI."),
    (
        "Záznam (recording)",
        "JSON v `factory/recordings/` s odpověďmi agentů jednoho ticketu pro replay.",
    ),
    ("`record_run`", "Příkaz, který ze skutečného běhu vytvoří záznam pro replay."),
    (
        "Scénovaný záznam",
        "Ručně napsaný záznam se smyčkou pro demo. Dashboard ho viditelně označí.",
    ),
    ("`demo.sh`", "Skript, který přehraje pět demo ticketů přes replay a vypíše výsledky."),
    (
        "`reset-target-repo.sh`",
        "Skript, který repozitář e-shopu v Gitea smaže i s PR a založí znovu se všemi vloženými chybami.",
    ),
]

QUIZ_9 = [
    (
        "Kolik stála oprava jedné chyby naostro a kolik chyb továrna opravila?",
        "Všech 10 vložených chyb došlo do PR se zelenou CI. Varianta A s Opus 5.5 a effortem `medium` stála $0,12–0,24 za chybu, typicky 4–6 volání modelu.",
    ),
    (
        "Proč tutoriál tvrdí, že model nebývá nejslabší místo?",
        "Všechny chyby nalezené při provozu byly v infrastruktuře kolem modelu: nezapisovatelný HOME, lint testů kontrolovaný jen v CI a API bez ochrany proti cross-site požadavkům. Opravy samotné byly správné.",
    ),
    (
        "Jak mají vypadat dobré tickety?",
        "Jako hlášení uživatele, ne jako návod na opravu. „Doprava zdarma neplatí přesně od 1000 Kč“ stačilo, Triage z toho sama napsala přesnou specifikaci.",
    ),
    (
        "Proč se u Opus 5.5 nepoužívá `budget_tokens`?",
        "Thinking je u Opus 5.5 vždy adaptivní a nejde vypnout, `budget_tokens` neexistuje. Hloubku řídí `output_config.effort` od `low` po `max`. Výchozí je `medium`, proto ho továrna nastavuje výslovně.",
    ),
    (
        "Proč se nepoužívá vynucený nástroj pro strukturovaný výstup?",
        "`tool_choice` typu `any` nebo `tool` vrací u Opus 5.5 chybu 400. Správná cesta je `output_config.format` s JSON schématem a validace Pydanticem.",
    ),
    (
        "Jak se řeší odmítnutí modelu?",
        '`stop_reason: "refusal"` se kontroluje dřív, než se čte obsah. Serverové fallbacky (`server-side-fallback-2026-07-01`, `fallbacks: "default"`) zopakují požadavek na vhodném modelu bez další logiky v klientovi.',
    ),
    (
        "Proč se prompt caching má měřit, ne předpokládat?",
        "Stačí drobná změna v prefixu (pořadí nástrojů, čas v promptu) a cache se nikdy nepoužije. Nenulové `usage.cache_read_input_tokens` u opakovaných volání to potvrdí.",
    ),
    (
        "Proč zkusit nejdřív nižší effort a teprve pak jiný model?",
        "Jeden model znamená jednu cache. Přepnutí modelu zahodí výhodu cache a mění chování víc než effort. Nižší effort stejného modelu je levnější a bezpečnější první krok.",
    ),
    (
        "Kdy se vyplatí Batch API?",
        "Pro hromadné běhy, kde nikdo nečeká na odpověď, třeba noční přehrání desítek ticketů. Message Batches stojí polovinu ceny.",
    ),
    (
        "Co by znamenala „varianta C“ s Managed Agents?",
        "Smyčku i sandbox by hostoval Anthropic jako službu. Méně infrastruktury, ale sandbox a síť už neřídíš sám, a to je u továrny, kde guardrails stojí na izolaci, podstatný kompromis.",
    ),
    (
        "Proč je `CLAUDE.md` „smlouva, ne dokumentace“?",
        "Obsahuje závazná pravidla, ověřovací příkazy a zákazy (`target-shop/` neopravovat ručně, `holdout/` nikdy do sandboxu). Má být krátký, aby se dodržoval. Podrobnosti patří do `docs/`.",
    ),
    (
        "Proč práce po milnících se schváleným plánem?",
        "Člověk schválí směr dřív, než vznikne kód. Rozhodnutí mimo zadání se zapisují do `docs/decisions.md` a dají se dohledat i po měsících. Každý milník končí ověřením a commitem.",
    ),
    (
        "Co v projektu udělal klasifikátor auto mode Claude Code?",
        "Zastavil živé placené běhy, dokud je uživatel výslovně nepovolil i s limitem („do $3“). Výslovný souhlas s rozpočtem je dobrý zvyk i bez klasifikátoru.",
    ),
    (
        "Proč hook a ne jen pravidlo v promptu?",
        "Hook `PreToolUse` zakáže příkaz dřív, než se spustí, a nejde ho přemluvit. Pravidlo v promptu může model přehlédnout nebo ho přebije prompt injection.",
    ),
    (
        "K čemu je headless režim Claude Code?",
        '`claude -p "…" --output-format json` běží bez interakce, třeba v CI pro noční review nebo třídění ticketů. Platí pro něj stejná pravidla oprávnění.',
    ),
    (
        "Proč je u továrny cennější review infrastruktury než review oprav?",
        "Opravy hlídají testy, Recenzent a holdout. Chyba v orchestrátoru nebo sandboxu ale oslabí všechny běhy najednou. Proto `/code-review` míří hlavně na kód továrny.",
    ),
    (
        "Proč brány patří do kódu, a ne do promptu?",
        "Prompt je doporučení, kód je pravidlo. Červený test, ochrana testů, zelená sada, lint a holdout kontroluje orchestrátor. Model o nich ví z promptu jen proto, aby zbytečně neplýtval pokusy.",
    ),
    (
        "Jak továrna řeší LLM06 Nadměrné pravomoci z OWASP Top 10 for LLM?",
        "Nejmenší práva na role a cesty, žádný shell, robot Gitea bez admin práv a chráněná `main`. Ani úspěšně zmanipulovaný agent nemá nástroj, kterým by udělal velkou škodu.",
    ),
    (
        "Jak továrna řeší LLM10 Neomezená spotřeba?",
        "Limity pokusů, tokenů, času a ceny na běh, `max_budget_usd` ve variantě B a kill switch pro celou továrnu. Překročený limit vždy znamená eskalaci.",
    ),
    (
        "Proč cache „žije pět minut a je vázaná na model“ a co to znamená pro první volání role?",
        "Prefix se v cache drží jen krátce a jen pro stejný model. První volání role po pauze nebo po změně modelu platí zápis do cache, další volání do pěti minut čtou levně. Souběžné běhy stejné role na stejném modelu si cache sdílejí.",
    ),
]

GLOSSARY_9 = [
    (
        "Opus 5.5",
        "Model `claude-opus-5-5`, výchozí pro všechny role továrny. Thinking je vždy adaptivní, hloubku řídí effort.",
    ),
    (
        "`output_config.effort`",
        "Parametr hloubky přemýšlení (`low`–`max`). Hlavní páka na cenu a kvalitu u Opus 5.5.",
    ),
    ("`output_config.format`", "JSON schéma výstupu. U Opus 5.5 nahrazuje vynucený `tool_choice`."),
    (
        "Serverový fallback",
        "Beta, ve které API samo zopakuje odmítnutý požadavek na vhodném modelu.",
    ),
    (
        "`cache_read_input_tokens`",
        "Počet vstupních tokenů přečtených z cache. Důkaz, že prompt caching funguje.",
    ),
    ("Message Batches", "Batch API pro hromadné požadavky bez čekání, za polovinu ceny."),
    (
        "Managed Agents",
        "Hostovaná agentní smyčka a sandbox od Anthropicu (beta). Možná „varianta C“.",
    ),
    (
        "`CLAUDE.md`",
        "Krátký závazný soubor pravidel projektu pro Claude Code: ověřovací příkazy, konvence a zákazy.",
    ),
    ("Milník", "Ucelený krok vývoje s plánem, ověřením, commitem a zápisem do `docs/progress.md`."),
    (
        "Auto mode",
        "Režim Claude Code, kde klasifikátor posuzuje každý příkaz. Zastavil placené běhy bez výslovného souhlasu.",
    ),
    (
        "Hook Claude Code",
        "Skript spouštěný při události (`PreToolUse`, `PostToolUse` …), který může akci zakázat nebo vrátit zpětnou vazbu.",
    ),
    ("Headless režim", "`claude -p` bez interakce, vhodný pro CI a automatizaci."),
    ("Subagent", "Pomocný agent s čistým kontextem pro rešerši nebo hledání v kódu."),
    ("Skill", "Zabalený opakovatelný postup pro Claude Code, třeba „připrav demo“."),
    (
        "OWASP Top 10 for LLM 2025",
        "Seznam hlavních rizik aplikací s LLM: prompt injection, únik informací, nadměrné pravomoci, neomezená spotřeba a další.",
    ),
    (
        "LLM01 Prompt injection",
        "Riziko ovládnutí modelu vstupem. Továrna ho řeší izolací ticketu v Triage a nejmenšími právy.",
    ),
    (
        "LLM05 Nesprávné zpracování výstupu",
        "Riziko slepé důvěry ve výstup modelu. Továrna výstup validuje Pydanticem a diff testy, lintem a holdoutem.",
    ),
    (
        "Cena za hotovou práci",
        "Měření nákladů na mergnutý PR místo na jedno volání. Počítá i eskalace.",
    ),
]

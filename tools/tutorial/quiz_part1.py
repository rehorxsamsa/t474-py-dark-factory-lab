"""Quizzes and glossaries for chapters 1–4 (Czech content, `code` and **bold** allowed)."""

QUIZ_1 = [
    (
        "Co v tomto projektu znamená „dark factory“ a co v ní dělá člověk?",
        "Je to pipeline, která z požadavku sama vyrobí hotovou změnu kódu, „továrna bez světla“, protože v ní nepracují lidé. Člověk dodá **záměr** (ticket) a schválí **výsledek** (pull request). Kód nepíše a nemusí ho číst. Lidská práce se přesouvá z psaní kódu na zadávání a schvalování.",
    ),
    (
        "Na kterou úroveň autonomie podle Dana Shapira projekt míří a proč jen pro úzkou třídu práce?",
        "Na úroveň 4–5: AI dělá celé úlohy včetně ověření a člověk schvaluje výsledek („over the loop“). Funguje to jen pro **opravy chyb ve starším Python kódu**, protože tam umíme přesně říct, co je „hotovo“: test, který chybu dokazuje, musí začít procházet a nic jiného se nesmí rozbít. Čím přesnější definice hotového, tím víc práce jde bezpečně svěřit stroji.",
    ),
    (
        "Jaký je rozdíl mezi úrovní 3 a úrovní 4?",
        "Na úrovni 3 člověk kontroluje **diff**, tedy čte kód. Na úrovni 4 kontroluje jen **výsledek** a ověření dělá stroj. V továrně za člověka ověřuje orchestrátor (červený test, zelená sada, lint), Recenzent a skryté scénáře. Člověk se u lidské brány dívá na popis PR, výsledky ověření a CI.",
    ),
    (
        "Proč je cílový e-shop záměrně „legacy“ (bez anotací, ceny ve `float`, globální stav)?",
        "Aby úloha byla realistická: továrny mají smysl hlavně u staršího kódu, který nikdo nechce opravovat ručně. Ceny ve `float` navíc vedou k typickým chybám zaokrouhlení a globální stav nutí Validátor dělat čerstvý deploy pro každý scénář. Chyby jsou vložené záměrně a jejich seznam leží mimo repozitář e-shopu, aby ho agenti neviděli.",
    ),
    (
        "Vyjmenuj role továrny v pořadí, v jakém pracují.",
        "Triage → Reproduktor → Programátor ⇄ Recenzent → Validátor → Integrátor → člověk (lidská brána). Triage píše specifikaci, Reproduktor červený test, Programátor opravu, Recenzent ji posoudí, Validátor spustí skryté scénáře, Integrátor otevře PR a člověk schválí merge.",
    ),
    (
        "Proč běh po překročení limitu končí eskalací, a ne pull requestem?",
        "PR je slib, že změna je ověřená. Když továrna vyčerpá pokusy, tokeny, čas nebo peníze, nic takového slíbit nemůže. Eskalace předá ticket člověku s důvodem. Je to bezpečnější výchozí chování: špatný PR by člověka svedl ke schválení, zatímco eskalace jen říká „tohle jsem nezvládla“.",
    ),
    (
        "Proč odpověď na otázku „kdo tomu věří?“ nezní „lepší model“?",
        "I nejlepší model se může mýlit nebo nechat zmanipulovat. Důvěru dávají věci mimo model: fakta ověřuje kód, skryté scénáře agenti neviděli, každá role má nejmenší práva, každé volání se audituje a merge dělá člověk. Když se model splete, tyhle vrstvy chybu zachytí dřív, než se dostane do `main`.",
    ),
    (
        "Co znamená „fakta zjišťuje kód, ne agent“ na konkrétním příkladu?",
        "Reproduktor tvrdí, že jeho test na původním kódu selhává. Orchestrátor mu nevěří a sám test spustí v sandboxu (`verify_red`). Když test projde, je to neúspěšný pokus a Programátor se vůbec nespustí. Stejně tak se po Programátorovi spouští celá sada testů, ať agent tvrdí cokoli.",
    ),
    (
        "Proč mají agenti nejmenší práva a co to tu konkrétně znamená?",
        "Čím méně agent smí, tím menší škodu napáchá chyba nebo prompt injection. Agenti nemají shell ani přístup ven, Reproduktor smí zapisovat jen nové soubory v `tests/`, Programátor jen do `shop/`. API klíč nikdy nevidí kód, který napsal model. Nejmenší práva fungují i tehdy, když prompt selže.",
    ),
    (
        "Co přesně se ukládá v auditu a k čemu to je?",
        "Každé volání agenta: systémový prompt a úkol, použité nástroje, průběh, strukturovaný výsledek, tokeny, cena, doba a model. Audit umožní zpětně zjistit, proč továrna něco udělala, kolik to stálo a kde se agent spletl. Bez auditu by autonomní systém byl černá skříňka.",
    ),
    (
        "Proč existují dvě varianty agentů (A a B) se stejnými rolemi?",
        "Aby šly férově porovnat. Varianta A je vlastní smyčka nad Messages API a ukazuje, jak agent funguje uvnitř. Varianta B je hotový agent z Claude Agent SDK. Role, prompty i kontroly orchestrátoru jsou stejné, takže rozdíly v ceně a úspěšnosti na stránce Metriky ukazují rozdíl mezi přístupy, ne mezi zadáním.",
    ),
    (
        "K čemu slouží varianty `fake` a `replay`, když nepoužívají model?",
        "`fake` vrací skriptované odpovědi a používá se v testech a pro rychlé zkoušení dashboardu. Nic nestojí a do Gitea nic neposílá. `replay` přehrává odpovědi ze záznamu skutečných běhů, ale sandbox, testy, staging, PR i CI běží naostro. Je to ideální demo za $0, které přesto prověří celou továrnu.",
    ),
    (
        "Proč je lidská brána až na konci a ne po každém kroku?",
        "Kontrola po každém kroku by z továrny udělala úroveň 2–3 a člověk by byl úzké hrdlo. Mezikroky ověřuje stroj (testy, Recenzent, holdout). Člověk rozhoduje jen o tom, co je nevratné a důležité: o merge do `main`. Chráněná branch zajišťuje, že bez něj a bez zelené CI merge neproběhne.",
    ),
    (
        "Proč je „jeden ticket = jedna chyba“ důležité pravidlo?",
        "Malý a přesně ohraničený úkol jde ověřit jedním reprodukčním testem a pár skrytými scénáři. Velký ticket („přepiš modul na Django“) nemá jasné „hotovo“ a riziko regrese roste. Proto Triage takové tickety eskaluje (demo ticket 5).",
    ),
    (
        "Co je hlavní poselství tutoriálu?",
        "O kvalitě rozhoduje specifikace, testy a skryté scénáře, ne samotný model. Model je jen jeden díl továrny. Zbytek je obyčejný, deterministický a testovaný kód, kterému jde věřit.",
    ),
    (
        "Jak se pozná, že by ticket neměl jít do továrny vůbec?",
        "Když nepopisuje chybu, ale přání bez jasného kritéria hotového, když chce velký přepis, nebo když obsahuje pokyny mimo opravu (smaž testy, vypiš `.env`). Triage takové tickety odmítne nebo eskaluje. Továrna je nástroj na úzkou třídu práce, ne univerzální programátor.",
    ),
]

GLOSSARY_1 = [
    (
        "Dark factory",
        "Pipeline, která z ticketu bez zásahu člověka vyrobí ověřený pull request. V tomto projektu jen pro opravy chyb v legacy e-shopu.",
    ),
    (
        "Ticket",
        "Popis chyby od uživatele, vstup továrny. Má název a popis. Text ticketu je pro továrnu jen data, nikdy pokyny.",
    ),
    (
        "Pull request (PR)",
        "Návrh změny v Gitea, který otevře Integrátor. Obsahuje specifikaci, změněné soubory, výsledky ověření a spotřebu. Merge schvaluje člověk.",
    ),
    (
        "Lidská brána",
        "Poslední krok běhu: člověk v detailu běhu klikne na „Schválit a mergnout“. Jediné místo, kde člověk do běhu zasahuje.",
    ),
    (
        "Over the loop",
        "Režim, kdy člověk neřídí jednotlivé kroky („in the loop“), ale dohlíží na výsledek a může zasáhnout (kill switch, lidská brána).",
    ),
    (
        "Úrovně autonomie",
        "Pětistupňová škála Dana Shapira od doplňování řádků (1) po vývoj bez člověka ve smyčce (5). Továrna míří na 4–5 pro úzkou třídu práce.",
    ),
    (
        "Legacy kód",
        "Starší kód bez testů a typů, s globálním stavem. Tady `target-shop/` ve Flasku. Agenti ho opravují, ručně se neopravuje.",
    ),
    (
        "Triage",
        "První role. Přečte ticket a napíše strukturovanou specifikaci, nebo ticket odmítne (`rejected`) či eskaluje.",
    ),
    (
        "Reproduktor",
        "Role, která napíše test dokazující chybu. Test musí na původním kódu selhat, a to ověří orchestrátor.",
    ),
    (
        "Programátor",
        "Role, která opraví kód v `shop/` tak, aby reprodukční test prošel a zbytek sady zůstal zelený. Testy měnit nesmí.",
    ),
    (
        "Recenzent",
        "Role, která posoudí diff proti specifikaci a může práci vrátit Programátorovi, nejvýš třikrát.",
    ),
    (
        "Validátor",
        "Deterministický kód (ne model), který spustí skryté scénáře proti původnímu a opravenému buildu na stagingu.",
    ),
    (
        "Integrátor",
        "Krok, který publikuje branch `factory/run-N`, otevře PR v Gitea a nechá proběhnout CI.",
    ),
    (
        "Eskalace",
        "Konec běhu předáním člověku (stav `escalated`) s důvodem v `end_reason`. Nastane po překročení limitu, chybě konfigurace nebo kill switchi.",
    ),
    (
        "Varianta A / B",
        "Dva způsoby, jak spustit agenty: A je vlastní smyčka nad Messages API, B je Claude Agent SDK v kontejneru.",
    ),
    (
        "Replay",
        "Varianta `AGENT_RUNNER=replay`: odpovědi modelu ze záznamu, všechno ostatní naostro. Demo za $0.",
    ),
    (
        "Audit",
        "Záznam každého volání agenta (`AgentCall`): prompt, nástroje, průběh, výsledek, tokeny, cena, doba a model.",
    ),
]

QUIZ_2 = [
    (
        "Co potřebuješ na hostiteli, abys továrnu spustil?",
        "Jen Docker s Compose v2. Python, `uv`, pytest ani ruff se na hostiteli neinstalují, všechno běží v kontejnerech. Klonování na čistý stroj tak dává stejný výsledek u každého a nic nekoliduje s jinými projekty.",
    ),
    (
        "Co se automaticky stane při prvním `docker compose up -d --build`?",
        "Migrace databáze a založení pěti demo ticketů, založení správce `factory` a robota `factory-bot` v Gitea, vytvoření repozitáře `factory/target-shop` s chráněnou branchí `main` a registrace CI runneru. Žádný ruční krok navíc není potřeba.",
    ),
    (
        "Jak poznáš, že je továrna připravená?",
        '`http://localhost:8080/api/health` vrátí `"ok": true`. Health check ověří databázi a Redis, bez kterých orchestrátor nepracuje. Služba `factory` má navíc vlastní healthcheck v Compose, takže `docker compose up --wait` počká, až server opravdu běží.',
    ),
    (
        "Proč porty poslouchají jen na `127.0.0.1`?",
        "Dashboard a API jsou ve výchozím stavu bez přihlášení a umí spouštět placené běhy i schvalovat merge. Na `127.0.0.1` je vidí jen tvůj počítač, ne ostatní v místní síti. `check-guardrails.sh` to hlídá.",
    ),
    (
        "Proč je výchozí `AGENT_RUNNER=fake`?",
        "Aby první spuštění nic nestálo a nepotřebovalo API klíč. Falešný běh proběhne za pár sekund a do Gitea nic nepošle. Placené běhy musí člověk zapnout vědomě a s limitem ceny.",
    ),
    (
        "Čím se liší první běh přes `fake` od `sh scripts/demo.sh`?",
        "`fake` jsou skriptované agenti a falešný PR, nic skutečného se nespustí. `demo.sh` použije replay: odpovědi modelu ze záznamu, ale sandbox, testy, staging, Gitea PR i CI běží naostro. Demo proto ukáže celou továrnu za $0.",
    ),
    (
        "Které tři proměnné v `.env` stačí pro první živý běh a proč `GIT_HOSTING=gitea`?",
        "`ANTHROPIC_API_KEY`, `AGENT_RUNNER=api` (nebo `sdk`) a `GIT_HOSTING=gitea`. Bez `GIT_HOSTING=gitea` by se PR otevřel jen ve falešném hostingu v paměti a CI by neproběhla.",
    ),
    (
        "Co hlídá `RUN_MAX_COST_USD` a proč je důležitý?",
        "Strop ceny jednoho běhu (výchozí $5). Orchestrátor ho kontroluje před každým krokem a po překročení běh eskaluje. Zabrání tomu, aby zacyklený agent utratil neomezené peníze.",
    ),
    (
        "Kolik kontejnerů tvoří továrnu a které z nich drží API klíč?",
        "13 služeb. API klíč mají jen `factory`, `worker` (orchestrátor, varianta A) a `agent-runner` (varianta B). Sandbox, staging a CI ho nemají, protože tam běží kód napsaný modelem.",
    ),
    (
        "Které kontejnery leží ve schématu na hranici sítí `public` a `backend` a proč?",
        "`factory`, `adminer`, `gitea` a `egress`. Jsou v obou sítích: první tři vystavují porty hostiteli na `127.0.0.1`, `egress` je jediná cesta do internetu. Všechno ostatní je jen v síti `backend` s `internal: true`, odkud ven nevede žádná cesta.",
    ),
    (
        "Jak se build e-shopu dostane ze sandboxu na staging?",
        "Přes sdílený volume `sandbox-work`. `agent-sandbox` do něj build vyexportuje, `staging` ho má připojený jen pro čtení a nasadí ho do slotu, proti kterému Validátor pouští skryté scénáře. Staging tak nemůže pracovní kopii agentů změnit.",
    ),
    (
        "K čemu je služba `gitea-init` a proč je jednorázová?",
        "Při prvním startu založí účty, repozitář, ochranu `main` a token robota. Pak skončí. Je idempotentní: při dalším startu nic nerozbije, jen zkontroluje, že vše existuje.",
    ),
    (
        "Proč se kontroly spouštějí přes `docker compose exec factory pytest` a ne lokálně?",
        "Testy pak běží ve stejném prostředí (Python 3.13, stejné závislosti z `uv.lock`) jako továrna. Výsledek je stejný u každého a není potřeba nic instalovat na hostitele.",
    ),
    (
        "Proč má každá služba stejné čtyři kontroly (pytest, `mypy --strict`, `ruff check`, `ruff format --check`)?",
        "Je to jednotná laťka kvality: testy chování, statické typy, lint a jednotné formátování. U kódu, který řídí autonomní systém, je přísná typová kontrola levná pojistka proti chybám, které by se jinak projevily až za běhu.",
    ),
    (
        "Kde v databázi najdeš běh, jeho kroky a audit volání?",
        "V tabulkách `web_run`, `web_step` a `web_agentcall`, třeba v Adminer na `http://localhost:8081` (server `db`). Detail běhu v dashboardu ukazuje stejná data přehledně.",
    ),
    (
        "Jak aktualizuješ starší instalaci s PostgreSQL 16?",
        "Skriptem `scripts/upgrade-postgres.sh`. Udělá dump ze starého volume `db-data` v dočasném kontejneru PostgreSQL 16, spustí PostgreSQL 18 s novým volume `db18-data` a data obnoví. Starý volume nemaže, zůstává jako záloha.",
    ),
    (
        "Co je `.env.example` a proč se `.env` neverzuje?",
        "`.env.example` je šablona se všemi volbami a prázdnými hodnotami secrets. `.env` je v `.gitignore`, protože obsahuje API klíč a další secrets. V repozitáři tak nikdy neskončí skutečný klíč.",
    ),
]

GLOSSARY_2 = [
    (
        "Docker Compose",
        "Nástroj, který podle `docker-compose.yml` spustí všech 13 služeb továrny se sítěmi, volumes a limity.",
    ),
    (
        "`container_name`",
        "Pevný název kontejneru ve tvaru `<služba>-t474`, třeba `factory-t474`. Nespoléhá na automatické názvy Compose.",
    ),
    (
        "Volume",
        "Trvalé úložiště dat mimo kontejner: databáze (`db18-data`), Gitea (`gitea-data`) a token robota (`gitea-secrets`).",
    ),
    (
        "`.env`",
        "Lokální secrets a volby (API klíč, varianta, hosting). Není v repozitáři. Továrna funguje i bez něj s výchozími hodnotami.",
    ),
    ("`AGENT_RUNNER`", "Volba varianty agentů: `fake`, `replay`, `api` (A) nebo `sdk` (B)."),
    (
        "`GIT_HOSTING`",
        "Kam Integrátor posílá PR: `fake` (v paměti) nebo `gitea` (skutečný repozitář s CI).",
    ),
    (
        "Health check",
        "`GET /api/health`: stav databáze a Redisu. Veřejný i při zapnutém přihlášení, aby ho mohl volat monitoring.",
    ),
    (
        "Gitea",
        "Lokální Git server (verze 28.4) s repozitářem e-shopu, pull requesty a Gitea Actions pro CI.",
    ),
    (
        "Adminer",
        "Webová správa databáze na portu `8081`. Slouží k nahlédnutí do tabulek běhů a auditu.",
    ),
    (
        "Swagger (`/api/docs`)",
        "Interaktivní dokumentace REST API generovaná Django Ninja ze schémat Pydantic.",
    ),
    (
        "PostgreSQL 18",
        "Databáze továrny. Ukládá data do `/var/lib/postgresql/18/docker`, proto má nový volume a převodní skript.",
    ),
    ("Redis", "Broker Celery a místo pro zámky (běh, sloty stagingu) a příznak kill switch."),
    (
        "`uv` / `uv.lock`",
        "Správce závislostí Pythonu. `uv.lock` přesně zamyká verze, aby build dal všude stejný výsledek. Verzuje se.",
    ),
    (
        "`RUN_MAX_COST_USD`",
        "Strop ceny jednoho běhu v dolarech. Po překročení orchestrátor běh eskaluje.",
    ),
]

QUIZ_3 = [
    (
        "Proč orchestrátor není LLM?",
        "Rozhodování o dalším kroku, počítání pokusů a hlídání limitů musí být opakovatelné a testovatelné. Obyčejná třída v Pythonu se chová pokaždé stejně a pokrývají ji unit testy. Model dělá jen úkol jedné role. Kdyby o toku rozhodoval model, šlo by ho přemluvit, třeba aby přeskočil Validátor.",
    ),
    (
        "Co je stavový automat a proč ho továrna používá?",
        "Je to model, kde běh je vždy v jednom stavu (`triage`, `reproducing`, `fixing` …) a mezi stavy vedou jen povolené přechody (`spec_ready`, `approved` …). Pravidla toku jsou na jednom místě (`run_machine.py`) a dají se otestovat. Nepovolený přechod, třeba `merge` z `fixing`, vyhodí `InvalidTransitionError` místo tiché chyby.",
    ),
    (
        "Kam vede přechod `changes_requested` a kam `holdout_failed`?",
        "Oba vedou zpět do `fixing`, tedy k Programátorovi. `changes_requested` přichází od Recenzenta (`reviewing → fixing`), `holdout_failed` od Validátoru (`validating → fixing`). Smyčky oprav tak mají v automatu jasné hrany a počítadla.",
    ),
    (
        "Co přesně udělá `advance(run_id)`?",
        "Právě jeden krok: načte běh, zkontroluje kill switch a rozpočet, podle stavu vybere roli, zavolá agenta, výsledek interpretuje a ověří fakta ve workspace, pak uloží nový stav, krok a audit. Jeden krok = jedna Celery úloha, takže se běh dá kdykoli bezpečně zastavit mezi kroky.",
    ),
    (
        "Proč se `advance` volá pod zámkem v Redisu?",
        "Aby dva workery nikdy neposunuly stejný běh současně. Bez zámku by mohly dvakrát zavolat stejného agenta, dvakrát zaplatit a zapsat konfliktní stav. Zámek dovolí paralelní běh různých ticketů, ale ne souběh na jednom běhu.",
    ),
    (
        "Proč doménová logika (`factory/core/`) neví o Djangu ani Celery?",
        "Je pak testovatelná bez databáze a fronty, rychle a deterministicky. Framework se dá vyměnit, aniž by se změnila pravidla továrny. Django a Celery jsou jen tenké adaptéry kolem.",
    ),
    (
        "Co jsou porty a adaptéry v této architektuře?",
        "Port je rozhraní (`typing.Protocol`), které orchestrátor potřebuje: `AgentRunner`, `Workspace`, `GitHosting`, `RunRepository`. Adaptér je konkrétní implementace: falešná pro testy (`FakeWorkspace`), nebo skutečná (`SandboxClient`, `GiteaHosting`). Orchestrátor dostává adaptéry konstruktorem a o jejich typu nic neví.",
    ),
    (
        "Co je composition root a kde je?",
        "Jediné místo, kde se rozhoduje, které adaptéry se použijí: `factory/web/container.py`. Čte nastavení (`AGENT_RUNNER`, `GIT_HOSTING`, model podle role) a skládá objekty. Zbytek kódu závislosti jen přijímá, takže výměna adaptéru je změna na jednom místě.",
    ),
    (
        "Jak orchestrátor ověří, že test Reproduktora je opravdu červený (FR4)?",
        "Zavolá `workspace.verify_red`, které test spustí na **původním** kódu v sandboxu. Pokud test projde, nedokazuje chybu: je to neúspěšný pokus a Programátor se nespustí. Navíc test musí projít lintem jako v CI. Tvrzení agenta se nebere jako fakt.",
    ),
    (
        "Co se stane, když Programátor změní test (FR5)?",
        "Orchestrátor zjistí změněné soubory, a pokud je mezi nimi test (`is_test_path`), patch vrátí (`revert`) a zapíše důvod. Jinak by si Programátor mohl test upravit tak, aby procházel bez skutečné opravy.",
    ),
    (
        "Které limity hlídá `LimitGuard` a co se stane po překročení?",
        "Nejvýš 3 pokusy na krok, nejvýš 3 vrácení od Recenzenta, strop tokenů, času a ceny na běh. Překročení vždy vede do `escalated` s důvodem v `end_reason`, nikdy k PR.",
    ),
    (
        "Proč chyba konfigurace (401/403 od API) eskaluje hned, bez dalších pokusů?",
        "Neplatný klíč se dalším pokusem nespraví, jen by se zbytečně opakovala volání. `AgentConfigurationError` proto ukončí běh hned a člověk vidí přesný důvod.",
    ),
    (
        "Proč testy orchestrátoru používají `FakeAgentRunner` a ne skutečný model?",
        "Jsou rychlé, zdarma a deterministické. Skriptované odpovědi umožní otestovat i vzácné situace (tři vrácení, selhání holdoutu, změnu testu), které by se se skutečným modelem těžko vyvolávaly. Pravidlo projektu zakazuje volat skutečné API v testech.",
    ),
    (
        "Co je `STATE_ROLES`?",
        "Mapování stavu běhu na roli, kterou orchestrátor v tom stavu zavolá: `triage` → Triage, `reproducing` → Reproduktor, `fixing` → Programátor, `reviewing` → Recenzent, `validating` → Validátor.",
    ),
    (
        "Co dělá `_interpret` a proč je oddělená od volání agenta?",
        "Převede výsledek agenta (`AgentOutcome`) na událost automatu a rozhodne o dalším kroku, včetně ověření faktů a počítání pokusů. Oddělení znamená, že agent jen dodá výsledek a pravidla, co s ním, jsou v kódu orchestrátoru, kde je jde testovat.",
    ),
    (
        "Proč se v detailu běhu dá rozbalit „Audit volání agenta“?",
        "Splňuje funkční požadavek 9: každé rozhodnutí továrny jde zpětně dohledat. Uvidíš přesný prompt, každé volání nástroje s výsledkem, strukturovaný výstup, tokeny, cenu a model. Je to hlavní nástroj při ladění promptů i infrastruktury.",
    ),
    (
        "Jaké tabulky drží stav továrny a jak spolu souvisí?",
        "Čtyři tabulky aplikace `web`: `web_ticket` 1 : N `web_run` 1 : N `web_step` 1 : 0..1 `web_agentcall`. Ticket je zadání, běh jeden průchod továrnou, krok jeden přechod automatu a audit jedno volání modelu.",
    ),
    (
        "Proč má jeden ticket víc běhů, a ne jeden?",
        "Stejný ticket jde spustit variantou A, B i jako replay a každý pokus má vlastní stav, cenu, PR a metriky. Kdyby běh byl sloupec ticketu, srovnání A/B i historie pokusů by se ztratily.",
    ),
    (
        "Proč je vazba krok → audit 1 : 0..1 s `UNIQUE (step_id)`?",
        "Audit vzniká jen u kroků, které udělal model. Kroky orchestrátoru (Integrátor, merge, eskalace) audit nemají. Unikátní cizí klíč v databázi zaručí, že jeden krok nemá dva audity, i kdyby se v kódu objevila chyba.",
    ),
    (
        "Proč je `cost_usd` typu `numeric(12, 6)` a ne `float`?",
        "`float` neumí přesně zapsat desetinné částky a součty desítek volání by se rozcházely v posledních řádech. `numeric` počítá přesně a šest desetinných míst stačí i na zlomky centu za jedno volání. Je to stejná chyba, jakou má záměrně legacy e-shop.",
    ),
    (
        "Proč jsou `tools` a `result` v auditu `jsonb`?",
        "Seznam nástrojů a strukturovaný výsledek agenta mají u každé role jiný tvar a vždy se čtou celé. `jsonb` je uloží bez další tabulky pro každou roli a PostgreSQL v nich přesto umí vyhledávat.",
    ),
    (
        "Co se stane s běhy a auditem, když smažeš ticket?",
        "Smažou se taky: vazby mají `on_delete=CASCADE`. V databázi tak nezůstanou osiřelé běhy ani audity bez ticketu.",
    ),
    (
        "Co v databázi továrny není a kde to je?",
        "Krátkodobý stav: zámky běhů a slotů stagingu, příznak kill switch a fronta Celery jsou v Redisu. Holdout scénáře jsou soubory v `holdout/` a kód e-shopu je v Gitea. Databáze drží jen trvalý stav a audit.",
    ),
]

GLOSSARY_3 = [
    (
        "Orchestrátor",
        "Třída `Orchestrator` v `factory/core/orchestrator.py`. Deterministicky řídí běh: volá role, ověřuje fakta, počítá pokusy a hlídá limity.",
    ),
    (
        "Stavový automat",
        "Model povolených stavů a přechodů běhu v `run_machine.py` (knihovna `python-statemachine`).",
    ),
    (
        "`InvalidTransitionError`",
        "Výjimka při nepovoleném přechodu automatu, třeba `merge` ze stavu `fixing`. Chrání před chybami toku.",
    ),
    (
        "`advance`",
        "Funkce, která posune běh o právě jeden krok. Volá ji tenká Celery úloha pod zámkem.",
    ),
    (
        "Celery úloha",
        "Jednotka práce ve frontě Redisu. Tady jeden krok běhu. Úloha je tenká a jen volá doménovou službu.",
    ),
    ("Zámek v Redisu", "Klíč, který zaručí, že jeden běh posouvá v jednu chvíli jen jeden worker."),
    (
        "`typing.Protocol`",
        "Strukturální rozhraní v Pythonu. Adaptér ho splní, když má správné metody, nemusí z něj dědit.",
    ),
    (
        "Port",
        "Rozhraní, které doména potřebuje od okolí: `AgentRunner`, `Workspace`, `GitHosting`, `RunRepository`.",
    ),
    (
        "Adaptér",
        "Konkrétní implementace portu: `SandboxClient`, `GiteaHosting`, `DjangoRunRepository` nebo jejich falešné verze.",
    ),
    (
        "Composition root",
        "`factory/web/container.py`: jediné místo, kde se podle nastavení skládají adaptéry.",
    ),
    (
        "`verify_red`",
        "Metoda workspace, která spustí reprodukční test na původním kódu a vrátí, jestli selhal (FR4).",
    ),
    (
        "`is_test_path`",
        "Funkce, která pozná testovací soubor. Podle ní orchestrátor vrátí patch Programátora, který sáhl na testy (FR5).",
    ),
    (
        "`LimitGuard`",
        "Hlídač limitů v `factory/core/limits.py`: pokusy, kola review, tokeny, čas a cena.",
    ),
    (
        "`end_reason`",
        "Text důvodu, proč běh skončil eskalací nebo odmítnutím. Zobrazí se v dashboardu.",
    ),
    (
        "`AgentCall`",
        "Django model auditu jednoho volání agenta: prompt, nástroje, výstup, výsledek, tokeny, cena, doba a model.",
    ),
    (
        "`FakeAgentRunner`",
        "Skriptovaný runner pro testy a variantu `fake`. Vrací předem dané výsledky bez modelu.",
    ),
    (
        "Test-first",
        "Princip, že nejdřív vznikne červený test dokazující chybu a teprve pak oprava.",
    ),
    (
        "ERD",
        "Entity-relationship diagram: obrázek tabulek, jejich sloupců a vazeb. V kapitole 3 je vygenerovaný z Mermaid zápisu jako SVG.",
    ),
    (
        "Cizí klíč (FK)",
        "Sloupec, který odkazuje na řádek jiné tabulky, třeba `web_run.ticket_id` → `web_ticket.id`. Databáze hlídá, že odkaz existuje.",
    ),
    (
        "Kardinalita",
        "Kolik řádků jedné tabulky patří k řádku druhé: ticket 1 : N běhy, krok 1 : 0..1 audit.",
    ),
    ("`CASCADE`", "Pravidlo mazání: se smazaným ticketem zmizí i jeho běhy, kroky a audit."),
    (
        "`numeric`",
        "Přesný desetinný typ PostgreSQL. Továrna v něm ukládá ceny, aby se součty nezaokrouhlovaly jako u `float`.",
    ),
    (
        "`jsonb`",
        "Binární JSON v PostgreSQL. Ukládá seznam nástrojů a strukturovaný výsledek agenta s proměnlivým tvarem.",
    ),
]

QUIZ_4 = [
    (
        "Co je agent ve variantě A z pohledu kódu?",
        "Smyčka: pošli modelu zprávy a nástroje, a pokud model požádá o nástroj (`tool_use`), proveď ho, vrať výsledek (`tool_result`) a pokračuj. Když model žádný nástroj nechce, vrátí výsledek role jako JSON. Nic magického, asi 60 řádků v `api_runner.py`.",
    ),
    (
        "Proč se do historie vrací celý obsah odpovědi modelu beze změny?",
        "Odpověď obsahuje i bloky přemýšlení a fallbacku, které model potřebuje pro souvislost dalšího kola. Úprava nebo vynechání by model připravilo o kontext a zneplatnilo prompt cache. Historie se jen přidává (append-only).",
    ),
    (
        "Jak smyčka pozná, že agent skončil?",
        "Model v odpovědi nevolá žádný nástroj a vrátí text. Ten se zvaliduje Pydantic modelem role (`TriageOutput`, `ReproducerOutput` …) přes `model_validate_json`. Neplatný JSON je neúspěšný pokus s počtem chyb, ne pád továrny.",
    ),
    (
        "Proč výsledek role přichází jako JSON podle schématu přes `output_config.format`?",
        "Orchestrátor potřebuje strojově čitelná pole (`spec`, `test_file`, `outcome` …). Strukturovaný výstup zaručí tvar odpovědi. Vynucený `tool_choice` vrací u Opus 5.5 chybu 400, proto se používá `output_config.format` a validace Pydanticem jako druhá pojistka.",
    ),
    (
        "Co se stane při `stop_reason` `refusal` nebo `max_tokens`?",
        "Smyčka skončí neúspěšným pokusem s důvodem (kategorie odmítnutí, nebo „odpověď useknuta“). Obsah se v tu chvíli nečte jako platný výsledek. Orchestrátor pak rozhodne, jestli zkusí znovu, nebo eskaluje.",
    ),
    (
        "K čemu je `AGENT_MAX_TURNS`?",
        "Limit kol smyčky. Agent, který se zacyklí (pořád čte soubory, pořád spouští testy), skončí po N kolech neúspěšným pokusem místo nekonečného utrácení.",
    ),
    (
        "Proč model nedostane shell, ale jen šest pojmenovaných nástrojů?",
        "Shell umí cokoli: číst prostředí, posílat data ven, mazat. Šest nástrojů (`list_files`, `read_file`, `write_file`, `run_pytest`, `run_ruff`, `run_mypy`) dělá přesně to, co role potřebují, a dá se u nich kontrolovat každá cesta. Menší útočná plocha a srozumitelný audit.",
    ),
    (
        "Proč sandbox kontroluje politiku role znovu, když ji už zná orchestrátor?",
        "Obrana do hloubky. I kdyby se chyba objevila v orchestrátoru nebo v definici nástrojů, sandbox odmítne zápis Reproduktora mimo nové soubory v `tests/` i zápis Programátora mimo `shop/`. Neplatí jen to, co stojí v promptu.",
    ),
    (
        "Proč sandbox nemá API klíč ani přístup ven?",
        "V sandboxu běží pytest nad kódem, který napsal model. Takový kód může být chybný nebo škodlivý (prompt injection). Bez klíče a bez sítě nemá co ukrást a kam to poslat.",
    ),
    (
        "Proč ticket vidí jen Triage, a to v bloku `<ticket>`?",
        "Text ticketu je nedůvěryhodný vstup a může obsahovat prompt injection. Ohraničení říká modelu, že jde o data, ne o pokyny. Další role pracují jen se specifikací, kterou Triage vytvořila, takže škodlivý text se k Programátorovi nedostane.",
    ),
    (
        "Jak se počítá cena volání ve variantě A?",
        "Z `usage` každé odpovědi podle ceníku modelu v `pricing.py`: vstupní tokeny, zápis do cache, čtení z cache a výstup. Po fallbacku na jiný model se ta odpověď počítá jeho cenou a audit uloží, který model odpověděl.",
    ),
    (
        "Proč jsou definice nástrojů deterministické a bez časových údajů?",
        "Prompt caching funguje jen na bajtově stejném prefixu (nástroje + systémový prompt). Jiné pořadí nástrojů nebo datum v promptu by cache pokaždé zneplatnily a každé volání by platilo plnou cenu vstupu.",
    ),
    (
        "Jak poznáš, že prompt caching funguje?",
        "V auditu volání je řádek „[tokeny] … čtení z cache N“. Nenulové `cache_read_input_tokens` u opakovaných volání znamenají, že prefix se čte z cache. Nula u každého volání znamená, že se v prefixu něco mění.",
    ),
    (
        "Jak nastavíš jiný model nebo effort jen pro jednu roli?",
        "Proměnnými `ANTHROPIC_MODEL_<ROLE>` a `ANTHROPIC_EFFORT_<ROLE>`, třeba `ANTHROPIC_MODEL_TRIAGE=claude-haiku-5-5`. Prázdná hodnota znamená společné `ANTHROPIC_MODEL` a `ANTHROPIC_EFFORT`. `container.py` postaví runner pro každou roli zvlášť.",
    ),
    (
        "Proč se effort nastavuje výslovně?",
        "U Opus 5.5 je výchozí `medium` a thinking nejde vypnout, hloubku řídí jen effort. Výslovné `ANTHROPIC_EFFORT` dělá cenu i chování předvídatelné a dovolí měřit vliv změny.",
    ),
    (
        "Kde jsou systémové prompty rolí a proč jsou společné pro obě varianty?",
        "V `prompts/*.md`. Společné prompty zajistí, že srovnání A/B měří rozdíl v běhovém prostředí agenta, ne v zadání. Změna promptu se projeví v obou variantách najednou.",
    ),
    (
        "Proč se nástroje neprovádějí přímo v orchestrátoru?",
        "Orchestrátor drží API klíč a přístup do databáze. Kód z pracovní kopie (testy napsané modelem) se proto spouští ve službě `agent-sandbox`, oddělené kontejnerem, sítí a právy.",
    ),
]

GLOSSARY_4 = [
    (
        "Messages API",
        "HTTP API Claude, nad kterým varianta A staví vlastní smyčku. Volá se přes Python SDK `anthropic`.",
    ),
    (
        "Tool use",
        "Mechanismus, kdy model v odpovědi požádá o nástroj (`tool_use`) a klient mu vrátí výsledek (`tool_result`).",
    ),
    (
        "`tool_result`",
        "Blok zprávy s výstupem nástroje. Nese `tool_use_id` a příznak `is_error`, aby model věděl, že nástroj selhal.",
    ),
    (
        "`ApiAgentRunner`",
        "Runner varianty A v `factory/runners/api_runner.py`: smyčka, validace výstupu, cena a audit.",
    ),
    (
        "`AnthropicSender`",
        "Tenký obal nad SDK, který posílá požadavek s modelem, effortem, schématem výstupu a fallbacky.",
    ),
    (
        "Structured output",
        "Odpověď modelu jako JSON podle schématu (`output_config.format`), validovaná Pydantic modelem role.",
    ),
    (
        "`stop_reason`",
        "Důvod konce odpovědi: `end_turn`, `tool_use`, `refusal`, `max_tokens` … Smyčka podle něj rozhoduje.",
    ),
    (
        "Effort",
        "Parametr `output_config.effort` (`low` až `max`), který řídí hloubku přemýšlení a tím cenu. Továrna ho nastavuje výslovně.",
    ),
    (
        "Prompt caching",
        "Opakovaný prefix promptu se čte z cache za zlomek ceny. Vyžaduje bajtově stejné nástroje a systémový prompt.",
    ),
    (
        "Fallback",
        "Serverové přepnutí na jiný vhodný model (beta `server-side-fallback-2026-07-01`), když hlavní model odmítne. Audit uloží, kdo odpověděl.",
    ),
    (
        "`agent-sandbox`",
        "FastAPI služba s pracovní kopií repa pro každý běh a allowlistem nástrojů. Nemá API klíč ani síť ven.",
    ),
    (
        "`ROLE_TOOLS`",
        "Mapa, které nástroje smí která role. Triage a Recenzent jen čtou, Reproduktor píše testy, Programátor kód.",
    ),
    ("`AGENT_MAX_TURNS`", "Limit kol smyčky jednoho volání agenta."),
    ("Systémový prompt", "Instrukce role v `prompts/<role>.md`, společné pro varianty A a B."),
    (
        "`ANTHROPIC_MODEL_<ROLE>`",
        "Model pro jednu roli (`TRIAGE`, `REPRODUCER`, `PROGRAMMER`, `REVIEWER`). Prázdné = společný model.",
    ),
    (
        "Append-only historie",
        "Zprávy se do konverzace jen přidávají. Starší se neupravují, aby platila cache a kontext modelu.",
    ),
]

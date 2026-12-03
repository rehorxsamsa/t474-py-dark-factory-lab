# 9. AI v praxi: dovednosti, nástroje, zkušenosti a triky

Předchozí kapitoly ukázaly, jak továrna funguje. Tahle shrnuje, co se při její stavbě i provozu osvědčilo. Patří sem práce s modelem přes API, práce s Claude Code jako vývojovým nástrojem a zkušenosti z živých běhů. Stav odpovídá prosinci 2026: Claude Opus 5.5, Claude Code 2.1, Claude Agent SDK 0.2, Python SDK `anthropic` 2.16.

## Zkušenosti z živých běhů (čísla z této továrny)

| Co | Výsledek |
| --- | --- |
| Opravené chyby | 10 z 10 vložených chyb došlo do PR se zelenou CI |
| Cena za chybu (varianta A, Opus 5.5, effort `medium`) | $0,12–0,24, typicky 4–6 volání modelu |
| Cena demo ticketu ve variantě B | $0,29 (jiný ticket, srovnání na stejných datech ukáže stránka Metriky) |
| Odmítnutí prompt injection v Triage | 6 s, $0,005 |
| Sedm souběžných běhů | $1,19, 5–14 min (fronta na jeden staging, před zavedením slotů) |

Ponaučení, která z běhů vyplynula:

1. **Model nebývá to nejslabší místo.** Všechny chyby, které jsme v továrně našli, byly v infrastruktuře kolem modelu, ne v jeho opravách:
   - nezapisovatelný HOME pod read-only rootfs (kapitola 5),
   - lint testů, který kontrolovala CI, ale ne továrna (D96),
   - API bez ochrany proti cross-site požadavkům (audit, D97).
2. **Co CI kontroluje, musí továrna zkontrolovat dřív.** PR #14 prošel testy i skrytými scénáři, a stejně ho CI zamítla kvůli stylu testu (`"%d" % x` místo f-stringu). Kontrola v sandboxu stojí zlomek ceny opakovaného běhu.
3. **Unit test nestačí ani při správném testu.** Oprava zaokrouhlení přes `Decimal.quantize` bez `ROUND_HALF_UP` prošla vlastním testem, ale skrytý scénář našel 56,38 místo 56,39 (kapitola 6). Holdout chytá právě takové „skoro správné“ opravy.
4. **Tickety pište jako hlášení uživatele, ne jako návod na opravu.** Tickety „Doprava zdarma neplatí přesně od 1000 Kč“ nebo „Číslo objednávky se po stornu opakuje“ stačily. Triage z nich sama napsala přesnou specifikaci.
5. **Souběh potřebuje kapacitu, ne jen frontu.** Sedm běhů najednou bylo levných, ale pomalých, protože validace se řadila za jeden staging. Se třemi sloty stagingu kleslo demo pěti ticketů z 371 s na 253 s.

## Práce s modelem přes API: co je dnes aktuální

Platí pro Claude API v prosinci 2026. Aktuální stav vždy ověř v dokumentaci, API se rychle mění.

- **Effort místo rozpočtu na thinking.** U Opus 5.5 nejde thinking vypnout (`{"type": "disabled"}` vrací 400) a `budget_tokens` už neexistuje. Hloubku řídí `output_config.effort` (`low` až `max`). Výchozí hodnota je u Opus 5.5 `medium`, ne `high`, proto ji továrna nastavuje výslovně (`ANTHROPIC_EFFORT`). Na opravy chyb v malém e-shopu `medium` stačilo. Vyšší effort zkoušej jen tam, kde to měření ukáže.
- **Strukturovaný výstup místo vynuceného nástroje.** `tool_choice` s typem `any` nebo `tool` vrací u Opus 5.5 chybu 400. Továrna proto chce výsledek role jako JSON podle schématu přes `output_config.format` a validuje ho Pydanticem. Neplatný výstup je neúspěšný pokus, ne pád.
- **Odmítnutí řeš na serveru.** `stop_reason: "refusal"` se kontroluje dřív, než se čte obsah. Beta `server-side-fallback-2026-07-01` s `fallbacks: "default"` zopakuje požadavek na vhodném modelu bez další logiky v klientovi.
- **Prompt caching měř, ne předpokládej.** Stabilní prefix (nástroje + systémový prompt) musí být bajtově stejný, proto jsou definice nástrojů deterministické a bez časových údajů. Jestli cache funguje, ukáže `usage.cache_read_input_tokens`: nula u opakovaných volání znamená, že prefix něco mění.
- **Obsah odpovědi vracej celý.** Do další zprávy patří celé `response.content` včetně bloků thinking, bez úprav. Historie se jen přidává (append-only). Úprava starších zpráv zneplatní cache i uložené uvažování modelu.
- **Levnější model tam, kde stačí.** Triage a Recenzent hlavně čtou. Dosud stálo jedno jejich volání na Opus 5.5 asi $0,035 a $0,040. Zkus jim nastavit Claude Haiku 5.5 nebo Sonnet 5.5 (`ANTHROPIC_MODEL_TRIAGE`, `ANTHROPIC_MODEL_REVIEWER`) a srovnej výsledky v tabulce „Podle role a modelu“ na stránce Metriky. Nejdřív ale změř levnější variantu stejného modelu (nižší effort), protože jeden model znamená jednu cache.
- **Hromadné běhy přes Batch API.** Noční přehrání desítek ticketů, kde nikdo nečeká, vyjde přes Message Batches na polovinu ceny.
- **Hostovaná alternativa.** Managed Agents (beta) od Anthropicu nabízejí smyčku i sandbox jako službu. Pro tuto továrnu by to byla „varianta C“: méně infrastruktury, ale sandbox a síť už neřídíš sám.

## Claude Code jako vývojový nástroj

Celá továrna vznikla v Claude Code, po milnících a s plánem schvalovaným člověkem. Co se osvědčilo:

- **`CLAUDE.md` je smlouva, ne dokumentace.** Obsahuje ověřovací příkazy, konvence a zákazy, třeba „`target-shop/` neopravovat ručně“ nebo „`holdout/` nikdy do sandboxu“. Má být krátký a závazný. Podrobnosti patří do `docs/`.
- **Práce po milnících s plánem a schválením.** Na začátku krátký plán: soubory, třídy a testy. Člověk ho schválí, pak teprve kód, ověření a commit. Rozhodnutí, která zadání neřeší, se zapisují do `docs/decisions.md`. Díky tomu se dají dohledat i po měsících.
- **Ověřovací příkazy, ne dojem.** Milník je hotový, až projde pytest, `mypy --strict`, `ruff` a kontrola guardrails. Agent si je spouští sám. Výsledky se zapisují do `docs/progress.md` i s čísly.
- **Režimy oprávnění chrání peníze i data.** V automatickém režimu (auto mode) posuzuje klasifikátor každý příkaz. V tomto projektu zastavil živé placené běhy, dokud je uživatel výslovně nepovolil i s limitem („do $3“). Výslovný souhlas s rozpočtem je dobrý zvyk i bez klasifikátoru.
- **Hooky pro pravidla, která se nesmí zapomenout.** Hook `PreToolUse` dokáže zakázat příkaz dřív, než se spustí, třeba `git push` nebo zápis do `holdout/`. Workspace tohoto projektu má hook, který hlídá zakázané překlady pojmů v češtině. Na rozdíl od promptu hook nejde přemluvit.
- **Headless režim pro CI.** `claude -p "…" --output-format json` spustí Claude Code bez interakce, třeba pro noční review nebo třídění ticketů. Platí pro něj stejná pravidla oprávnění jako v terminálu.
- **Subagenti a skills na opakovanou práci.** Rešerši nebo hledání v kódu můžeš předat subagentovi s čistým kontextem. Opakovaný postup, třeba „připrav demo“, je dobré mít jako skill.
- **Review před merge.** `/code-review` projde diff na chyby. U továrny, kde kód píše model, je druhý pohled na infrastrukturu (orchestrátor, sandbox) cennější než na opravy samotné.

## Triky, které továrnu dělají spolehlivou

1. **Brány v kódu, ne v promptu.** Červený test, ochrana testů, zelená sada, lint a holdout kontroluje orchestrátor. Model o nich ví z promptu jen proto, aby zbytečně neplýtval pokusy.
2. **Deterministický Validátor.** Skryté scénáře vyhodnocuje kód, ne LLM. Výsledek je opakovatelný a nic nestojí.
3. **Zpětná vazba bez úniku.** Programátor se dozví „čekáno 56.39, vráceno 56.38“, ale nikdy neuvidí YAML scénáře. Jinak by se oprava psala na míru testu.
4. **Limity na všechno.** Pokusy, tokeny, čas a dolary na běh, plus kill switch pro celou továrnu. Překročený limit znamená eskalaci, nikdy PR.
5. **Replay pro demo a regresní testy orchestrátoru.** Záznam nahradí jen model, takže demo nic nestojí a přesto prověří sandbox, staging, PR i CI.
6. **Měř cenu za hotovou práci, ne za volání.** Metrika „cena za opravu“ počítá i eskalace. Levné volání, které končí eskalací, levné není.
7. **Jeden ticket = jedna chyba.** Úzký záběr je důvod, proč může úroveň autonomie 4–5 vůbec fungovat.

## Bezpečnost AI aplikací v kostce (OWASP Top 10 for LLM 2025)

| Riziko | Jak ho továrna řeší |
| --- | --- |
| LLM01 Prompt injection | ticket vidí jen Triage, v bloku `<ticket>` jako data. Další role pracují se specifikací. Demo ticket 4 se odmítne |
| LLM02 Únik citlivých informací | API klíč jen v orchestrátoru a `agent-runner`. Kód psaný modelem běží v sandboxu bez klíče a bez sítě |
| LLM05 Nesprávné zpracování výstupu | výstup role je JSON podle schématu, validovaný Pydanticem. Diff se před PR kontroluje testy, lintem a holdoutem |
| LLM06 Nadměrné pravomoci | nejmenší práva na role a cesty, žádný shell, robot Gitea bez admin práv, chráněná `main` |
| LLM10 Neomezená spotřeba | limity pokusů, tokenů, času a ceny, kill switch |

Lokální nástroj je taky útočná plocha. Dashboard bez přihlášení na `localhost` mohla až do auditu zneužít jakákoli webová stránka otevřená v prohlížeči: cross-site `POST` na `/api/runs/{id}/merge` by obešel lidskou bránu. Oprava: middleware odmítá zápisové požadavky z cizího `Origin` a porty jsou navázané jen na `127.0.0.1` (D97, D98).

## Vyzkoušej si

1. Nastav `ANTHROPIC_EFFORT=low`, spusť jeden ticket variantou A a porovnej cenu, počet volání a výsledek s během při `medium`.
2. Najdi v auditu běhu volání s nenulovým `cache_read_input_tokens`. Kdy z cache čte i první volání role a kdy ne? (Nápověda: cache žije pět minut a je vázaná na model.)
3. Napiš hook `PreToolUse` pro Claude Code, který zakáže jakýkoli příkaz obsahující `holdout/`. Ověř ho tak, že požádáš agenta o výpis adresáře.
4. Zkus z konzole prohlížeče na jiné stránce zavolat `fetch("http://localhost:8080/api/kill-switch", {method: "POST", mode: "no-cors"})` a v panelu Network nástrojů pro vývojáře najdi odpověď 403.

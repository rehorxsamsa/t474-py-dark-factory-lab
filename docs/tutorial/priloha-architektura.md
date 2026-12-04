# Příloha: architektura pro seniorního vývojáře

Tahle příloha shrnuje architekturu pro někoho, kdo distribuované systémy zná a chce rychle pochopit, proč je továrna postavená právě takhle. Odkazy vedou na skutečné soubory v repozitáři.

## Jedna věta a tři principy

**Deterministický orchestrátor (konečný automat v čistém Pythonu) vede nedeterministické agenty a každé tvrzení modelu, na kterém něco závisí, si ověří vlastním kódem.**

1. **Model navrhuje, kód rozhoduje.** Agent vrací strukturovaný výsledek (`AgentResult`). O přechodu automatu, opakování, eskalaci i otevření PR rozhoduje `core/orchestrator.py`. „Test je červený“ ověří sandbox, diff spočítá git, holdout vyhodnotí deterministický Validátor.
2. **Izolace podle důvěry, ne podle pohodlí.** Kód psaný modelem běží v kontejneru bez API klíče a bez sítě ven. Proces s API klíčem nemá shell. Skryté scénáře vidí jen orchestrátor.
3. **Doména bez frameworku.** `factory/core/` nezná Django, Celery ani HTTP. Všechno vnější je za `typing.Protocol` a skládá se v jednom composition rootu (`web/container.py`).

## Topologie nasazení

```text
hostitel, porty jen na 127.0.0.1:  :8080 factory  :3000 gitea  :8081 adminer

┌─ síť public ────────────────────────────────────────────────────────────┐
│ factory   gitea   adminer   egress ──▶ api.anthropic.com:443            │
│                                        (jediná povolená cesta ven)      │
└─────────────────────────────────────────────────────────────────────────┘
   factory, gitea, adminer a egress jsou zároveň v síti backend
┌─ síť backend (internal: true, bez výchozí brány ven) ───────────────────┐
│ db   redis   worker   ci   staging   agent-sandbox   agent-runner       │
│                                                                         │
│ worker, agent-runner ──HTTPS_PROXY──▶ egress                            │
│ agent-sandbox ◀── volume sandbox-work ──▶ agent-runner                  │
│ agent-sandbox ── buildy v /work/releases ──▶ staging                    │
│ factory, worker ── holdout/ jen pro čtení (nikdo jiný ho nemá)          │
└─────────────────────────────────────────────────────────────────────────┘
```

Síť `backend` je `internal: true`, takže nemá výchozí bránu ven. Ven vede jediná cesta, CONNECT proxy `egress` s allowlistem `api.anthropic.com:443`. Python klienti ji dostanou přes `HTTPS_PROXY` a interní služby jsou v `NO_PROXY`.

| Služba | Odpovědnost | API klíč | Vidí holdout | Zpevnění |
| --- | --- | --- | --- | --- |
| `factory` | Django: dashboard, REST API, lidská brána, composition root | ano (nepoužívá ho) | jen pro čtení | port jen na `127.0.0.1` |
| `worker` | Celery: kroky běhů, varianta A volá Messages API | ano | jen pro čtení | jen síť `backend` |
| `agent-sandbox` | pracovní kopie běhů, nástroje podle role, pytest, ruff, export buildů | **ne** | **ne** | read-only rootfs, `cap_drop: ALL`, 1 GB, 1 CPU, 256 PID |
| `agent-runner` | varianta B: Claude Agent SDK za `POST /run` | ano | **ne** | read-only rootfs, bez Bash, HOME na tmpfs |
| `staging` | sloty e-shopu (8000 + n), řízení deploye na 9000 | ne | ne | read-only rootfs |
| `egress` | CONNECT proxy s allowlistem | ne | ne | 128 MB |
| `gitea` + `ci` | repozitář, PR, chráněná `main`, Actions runner bez Docker socketu | ne | ne | robot bez admin práv |
| `db`, `redis` | stav (PostgreSQL), fronta, zámky a kill switch (Redis) | ne | ne | jen `backend` |

## Vrstvy a směr závislostí

```text
web/ (Django: views, Ninja API, middleware, modely)     tasks/ (Celery, tenké)
        │                                                    │
        ▼                                                    ▼
web/services.py (aplikační služby) ──▶ web/container.py (composition root)
                                              │ skládá adaptéry
                       ┌──────────────────────┼───────────────────────┐
                       ▼                      ▼                       ▼
             runners/ (adaptéry)     web/repositories.py      web/kill_switch.py
          api_runner, sdk_runner,     (Django ORM ⇄ RunSnapshot)  (Redis)
          sandbox_client, gitea,
          validator, replay
                       │ implementují protokoly
                       ▼
             core/ (doména: orchestrator, run_machine, limits, holdout, metrics, protokoly)
```

Závislosti míří jen dovnitř. `core/` importuje jen stdlib, Pydantic a `python-statemachine`. Ten je navíc schovaný za funkcí `next_state()`, takže zbytek domény pracuje jen s výčty `RunState` a `RunEvent`.

### Porty a adaptéry

| Port (`typing.Protocol`) | Implementace | Poznámka |
| --- | --- | --- |
| `AgentRunner` | `FakeAgentRunner`, `ApiAgentRunner` (A), `AgentSdkRunner` (B), `RecordedAgentRunner` (replay), `HoldoutValidator`, `CompositeRunner` | Validátor je deterministický kód za stejným rozhraním jako LLM agent. `CompositeRunner` směruje podle role. |
| `Workspace` | `FakeWorkspace`, `SandboxClient` | Orchestrátor ověřuje fakta (červený test, změněné soubory, sada, lint, diff) jen přes tenhle port. |
| `GitHosting` | `FakeGitHosting`, `GiteaHosting` | Místo pro rozšíření `GitHubHosting`. |
| `RunRepository` | `DjangoRunRepository` | Mapuje ORM na neměnný `RunSnapshot` a zapisuje kroky s auditem. |
| `Clock`, `StopSwitch` | `SystemClock`; `NeverStopped`, `RedisStopSwitch` | Čas a kill switch jsou v testech plně pod kontrolou. |
| `MessageSender` | `AnthropicSender` | Šev pro testy varianty A: skriptované odpovědi místo API. |

`AgentRunner` a `Workspace` vznikají vždy v páru (`build_agents()`). Falešný agent tak nikdy nepracuje se skutečným sandboxem a naopak. `build_orchestrator()` navíc pro `fake` vynutí falešný Git hosting, takže skriptovaný běh nikdy nic nepublikuje.

## Stavový automat

```text
hlavní cesta
  triage ─spec_ready─▶ reproducing ─test_red─▶ fixing ─patch_ready─▶ reviewing
  reviewing ─approved─▶ validating ─holdout_passed─▶ pr_open ─merge (člověk)─▶ merged

smyčky zpět k Programátorovi
  reviewing  ─changes_requested─▶ fixing    (limit kol review)
  validating ─holdout_failed────▶ fixing    (limit selhání holdoutu)

konce bez PR
  triage ─reject─▶ rejected
  triage | reproducing | fixing | reviewing | validating ─escalate─▶ escalated
```

- Stav žije jen v databázi. `next_state()` vytvoří automat při každém volání z `start_value`, pošle událost a vrátí cílový stav. Je bezstavová, čistá a nepovolený přechod skončí `InvalidTransitionError`.
- `RunState.needs_agent` (pracovní stav, ne `pr_open`) je jediný predikát, podle kterého worker plánuje další krok a kill switch hledá běhy k zastavení.
- Koncové stavy jsou `merged`, `rejected` a `escalated`. `pr_open` není koncový, ale továrna v něm nic nedělá: čeká na člověka.

## Jeden krok: `Orchestrator.advance()`

Jedno volání posune běh nejvýš o jeden přechod. Průběh:

1. Načte `RunSnapshot`. Když běh nepotřebuje agenta nebo je zapnutý kill switch, skončí.
2. **Kontrola rozpočtu před voláním** (tokeny, cena, čas). Při překročení eskaluje bez volání modelu.
3. `workspace.prepare()` a `runner.run(role, ctx)`. `RunContext` je neměnný a obsahuje jen to, co agent smí znát: ticket, specifikaci, test, diff a zpětnou vazbu. Holdout v něm z principu není.
4. Výjimka agenta znamená neúspěšný pokus (`FAILED`). `AgentConfigurationError` (401, 403, 404) eskaluje hned, protože opakování nepomůže.
5. Kill switch se zkontroluje znovu: výsledek agenta, který doběhl po stisku, se zahodí.
6. Připočte spotřebu a znovu zkontroluje rozpočet.
7. `_interpret()` rozhodne podle dvojice `(state, outcome)` přes `match`. Tvrzení agenta se tu **ověřují**:
   - `TEST_RED`: cesta musí být test, sandbox ho spustí proti původnímu kódu (`verify_red` zároveň hlídá, že se nezměnil produkční kód), pak lint jako v CI. Při úspěchu `checkpoint` (commit v pracovní kopii), jinak `revert`.
   - `PATCH_READY`: změněné soubory zjistí git, ne agent. Sáhl na test? Vrátit. Nic nezměnil? Pokus. Pak celá sada a lint, při neúspěchu `revert`. Diff pro Recenzenta a PR počítá sandbox.
   - `CHANGES_REQUESTED` a `SCENARIO_FAILED` zvýší vlastní čítače (`review_rounds`, `holdout_failures`) s vlastním limitem.
8. `_apply()` z rozhodnutí udělá změnu stavu. `_Decision(event=None)` je neúspěšný pokus: zvýší `failed_attempts`, poznámka se stane zpětnou vazbou pro další pokus a po vyčerpání limitu se událost změní na `ESCALATE`. Úspěšný přechod čítač pokusů vynuluje.
9. Uloží snapshot a přidá `StepRecord` s auditem volání. Při odchodu z pracovních stavů smaže pracovní kopii.

Důsledek: každý krok je jeden záznam v časové ose a každé rozhodnutí má v kódu jedno místo. V `_interpret()` není žádný `if` nad textem odpovědi modelu, jen nad typovaným výsledkem a fakty ze sandboxu.

## Asynchronní provádění: řetěz Celery úloh

```python
@app.task(name="factory.advance_run")
def advance_run(run_id: int) -> str:
    if build_stop_switch().is_stopped():
        return STOPPED
    lock = run_lock(run_id)                     # Redis, neblokující, timeout 1200 s
    if not lock.acquire(blocking=False):
        return LOCKED                           # duplicitní úloha je neškodná
    try:
        run = orchestrator_for_run(run_id).advance(run_id)
    finally:
        with suppress(LockError):
            lock.release()
    if run.state.needs_agent and not build_stop_switch().is_stopped():
        advance_run.delay(run_id)               # další krok jako nová úloha
    return run.state.value
```

- **Krok = úloha.** Úlohy jsou krátké, kill switch zasáhne mezi kroky, pád workeru ztratí nejvýš jeden krok a běhy se střídají na `--concurrency=4`.
- **Idempotence** stojí na dvou věcech: zámku na běh a kontrole `needs_agent` uvnitř `advance()`. Druhá úloha pro tentýž běh vrátí `LOCKED`, úloha pro hotový běh nic neudělá.
- **Pořadí timeoutů** drží invariant „zámek přežije krok“: sandbox 120 s < HTTP klient sandboxu 180 s < běh SDK agenta 900 s < zámek běhu 1200 s.
- **`transaction.on_commit()`**: úloha se zařadí až po commitu, takže worker nikdy nečte nepotvrzený běh.
- **`orchestrator_for_run()`** skládá orchestrátor podle uložené varianty běhu a podle URL jeho PR. Změna `.env` uprostřed běhu tedy nepřepne variantu ani Git hosting.
- Klíče zámků a kill switche obsahují jméno databáze, takže testy (jiná DB) nikdy nesáhnou na stav běžící továrny.

## Kill switch

`services.kill_switch()` postupuje v pořadí, které nenechá žádnou mezeru:

1. Příznak v Redisu. Od teď žádná úloha nezačne krok a výsledek právě běžícího agenta se zahodí (bod 5 výše).
2. `purge` fronty: zahodí čekající úlohy.
3. `revoke(terminate=True)` běžících `advance_run`: SIGTERM probíhajícím krokům.
4. `halt()` všech pracovních běhů: přechod do `escalated` s důvodem. Otevřené PR zůstanou pro lidskou bránu.

Dokud člověk příznak neuvolní, `submit_ticket` i `replay_ticket` hlásí `FactoryStoppedError`.

## Pracovní kopie a sandbox

- **Git jako transakční log pracovní kopie.** `prepare` naklonuje repo z Gitea do `/work/<run_id>` a označí ho tagem `baseline`. Červený test se uloží commitem `checkpoint` a `revert` znamená `reset --hard` a `clean -fd`. Programátor tedy vždy začíná od stavu „chyba + červený test“ a vrácený patch nezanechá stopu.
- **Oprávnění v sandboxu, ne v promptu.** `ROLE_TOOLS` určuje nástroje role (Triage a Recenzent jen čtou). `_check_write()` určuje, kam smí role zapisovat: Reproduktor jen nové `tests/test_*.py`, Programátor jen `shop/*.py|html` a nikdy testy. Orchestrátor totéž ověří ještě jednou nezávisle (`is_test_path`).
- **Export buildů pro staging:** `release(run_id, "baseline" | "current")` zapíše strom do `/work/releases`. Staging ho dostane přes sdílený volume, nikoli přes síť ze sandboxu ven.

## Varianty agentů A a B

| | A – `ApiAgentRunner` | B – `AgentSdkRunner` |
| --- | --- | --- |
| Kde běží smyčka | ve workeru, vlastní kód (`runners/api_runner.py`) | v `agent-runner`, Claude Agent SDK |
| Nástroje | HTTP volání sandboxu (`ToolExecutor`) | vestavěné `Read`, `Glob`, `Grep` (zápisové role i `Write`, `Edit`) nad sdíleným volume + MCP nástroje pro pytest a ruff přes sandbox |
| Omezení | allowlist nástrojů podle role v sandboxu | `permission_mode="dontAsk"`, `allowed_tools`, `disallowed_tools` (Bash, WebFetch, …), `setting_sources=[]`, hook `PreToolUse` s pravidly cest |
| Výstup | JSON schéma role (`output_config.format`), validace Pydanticem | totéž schéma a validace |
| Cena | počítaná z `usage` podle ceníku (`pricing.py`), včetně cache | `total_cost_usd` ze SDK |

Obě varianty vrací stejný `AgentResult`, takže orchestrátor je na variantě nezávislý. Model a effort se dají nastavit pro každou roli zvlášť a audit ukládá model, který skutečně odpověděl (po fallbacku se liší).

## Validátor, staging a holdout

```text
HoldoutValidator.run()
  └─ staging_slot()                 Redis zámek na volný slot (STAGING_SLOTS=3), jinak čeká
       ├─ release(baseline) → pro každý scénář: čerstvý deploy (nový proces) → HTTP kroky
       └─ release(current)  → totéž
  └─ evaluate(baseline, current)
       regrese     = scénář prošel na baseline, teď neprojde
       opravené    = skupiny, kde se něco zlepšilo
       neúplné     = scénář v opravené skupině, který pořád neprojde
       passed      = žádné regrese a žádné neúplné opravy
```

- Čerstvý proces e-shopu pro každý scénář je pomalejší, ale nutný: legacy e-shop drží globální stav a výsledek by jinak závisel na pořadí scénářů.
- Zpětná vazba Programátorovi obsahuje název scénáře a „čekáno X, vráceno Y“, nikdy YAML. Agent tak nemůže optimalizovat na konkrétní test.
- Když nic nezhorší, ale ani žádnou skupinu neopraví (chyba nemá scénář), PR se otevře s varováním `UNVERIFIED_WARNING` pro lidskou bránu.
- Porovnání se dívá i na typy (`423.89` ≠ `"423.89"`), protože změna typu v JSON rozbije klienty API.

## Integrace a lidská brána

- `GiteaHosting.publish_branch()` vytvoří větev `factory/run-<id>` a celou změnu jedním commitem přes Contents API Gitea pod tokenem robota `factory-bot`. Sandbox tedy nepotřebuje žádné přihlašovací údaje k zápisu.
- Merge dělá jen `approve_merge()` na pokyn člověka, s přihlašovacími údaji správce. Ochrana `main` v Gitea navíc vyžaduje zelenou CI a robot do `main` zapisovat nesmí. Lidská brána tedy platí i při chybě v kódu továrny.
- Po merge úloha `check_post_merge_ci` s opakováním čeká na CI na `main` a výsledek uloží jako metriku regresí.

## Persistence a audit

- `Ticket` 1 : N `Run` 1 : N `Step` 1 : 0..1 `AgentCall` (ERD je v kapitole 3).
- `Run` drží čítače pro limity (`failed_attempts`, `review_rounds`, `holdout_failures`), součty tokenů a ceny, a artefakty (specifikace, test, diff, PR).
- Každý krok, i krok orchestrátoru nebo člověka, je řádek `Step`. Každé volání modelu má `AgentCall` s promptem, nástroji, výstupem, výsledkem, tokeny, cenou, dobou a modelem. Metriky se počítají jen z těchto tabulek.
- Krátkodobý stav (zámky, kill switch, fronta) je záměrně v Redisu: při jeho ztrátě se nic trvalého nepoškodí.

## Hranice důvěry

| Hrozba | Kontrola | Kde |
| --- | --- | --- |
| Prompt injection v ticketu | ticket vidí jako data jen Triage, ostatní role pracují se specifikací; práva nepřebije žádný text | `runners/roles.py` (`task_message`), `ROLE_TOOLS`, `_check_write` |
| Model „ošálí“ testy | ochrana testů, červený test na původním kódu, holdout mimo dosah | orchestrátor, sandbox, Validátor |
| Únik API klíče | kód modelu běží bez klíče; runner s klíčem nemá shell; klíč není v promptu | `docker-compose.yml`, `policy.py` |
| Exfiltrace po síti | `internal: true` + egress allowlist | `egress/proxy/server.py` |
| Únik z kontejneru | read-only rootfs, `cap_drop: ALL`, `no-new-privileges`, limity, žádný Docker socket | `docker-compose.yml`, `check-guardrails.sh` |
| Obejití lidské brány z cizího webu | porty jen na `127.0.0.1`, odmítnutí cross-site zápisu, volitelné `FACTORY_AUTH` | `web/middleware.py` |
| Utracené peníze | limity tokenů, ceny a času na běh, kill switch | `core/limits.py`, `services.kill_switch` |

## Testovatelnost

- Každý port má falešnou implementaci, takže orchestrátor se testuje celý bez sítě, Dockeru a modelu (`FakeAgentRunner`, `FakeWorkspace`, `FakeGitHosting`, řízený `Clock`).
- Varianta A se testuje přes `MessageSender` se skriptovanými odpověďmi, včetně tool use smyčky, chyb a fallbacku.
- Replay je regresní test celé infrastruktury: záznam skutečných odpovědí musí znovu projít přes skutečný sandbox, staging, Gitea i CI.
- Guardrails ověřuje skript proti běžícím kontejnerům, ne proti konfiguraci, protože bezpečná konfigurace může rozbít funkci.

## Kompromisy a známé limity

- **Synchronní volání agenta uvnitř úlohy.** Krok varianty B může trvat minuty a drží slot workeru. Je to jednodušší než stavová úloha s callbackem a řetěz úloh drží kroky oddělené. Cenou je nutnost hlídat pořadí timeoutů.
- **Zámek s timeoutem není lease s fencing tokenem.** Kdyby krok trval déle než 1200 s, mohl by druhý worker začít tentýž běh. Brání tomu pořadí timeoutů, ne algoritmus.
- **Pracovní kopie žije jen ve volume sandboxu.** Jeho ztráta znamená neúspěšné pokusy a eskalaci, ne poškozená data.
- **Jeden uzel Dockeru.** Sandbox, staging i workery škálují jen vertikálně. Přechod na víc uzlů by potřeboval sdílené úložiště místo volume `sandbox-work`.
- **Jeden staging se sloty** místo kontejneru na validaci. Je to levné a rychlé, ale izolace mezi sloty je jen procesní.
- **`python-statemachine` pro devět stavů** může vypadat jako zbytečnost. Výhodou je deklarativní seznam přechodů, který se čte jako diagram, a knihovna je schovaná za jednou funkcí.

## Kde rozšiřovat

- **Nový Git hosting** (`GitHubHosting`): implementuj `GitHosting` a přidej větev do `build_git_hosting()`. Orchestrátor se nemění.
- **Nová varianta agentů:** implementuj `AgentRunner`, přidej ji do `build_agents()` a `AVAILABLE_RUNNERS`. Brány platí automaticky.
- **Nová brána před PR:** metoda ve `Workspace` (a endpoint v sandboxu) a volání v `_check_red_test()` nebo `_check_patch()`. Žádná brána nesmí být jen v promptu.
- **Nová role:** hodnota v `AgentRole`, stav a přechody v `RunStateMachine`, větev v `_interpret()`, prompt v `prompts/` a nástroje v `ROLE_TOOLS`.

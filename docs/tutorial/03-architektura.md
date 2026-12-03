# 3. Architektura: orchestrátor a stavový automat

## Orchestrátor není LLM

Srdcem továrny je **orchestrátor** (`factory/core/orchestrator.py`): obyčejná třída v Pythonu, deterministická a pokrytá testy. Rozhoduje, kterou roli zavolat, ověřuje fakta, počítá pokusy a hlídá limity. Model jen odpovídá na úkol jedné role. O tom, co se stane dál, nerozhoduje.

```text
Ticket → Triage → Reproduktor → Programátor ⇄ Recenzent → Validátor → Integrátor → PR → Člověk
```

## Stavový automat

Každý běh ticketu má stav. Přechody popisuje `factory/core/run_machine.py` s knihovnou `python-statemachine`:

```python
spec_ready = triage.to(reproducing)
reject = triage.to(rejected)
test_red = reproducing.to(fixing)
patch_ready = fixing.to(reviewing)
changes_requested = reviewing.to(fixing)      # Recenzent vrátil práci
approved = reviewing.to(validating)
holdout_failed = validating.to(fixing)        # skrytý scénář selhal
holdout_passed = validating.to(pr_open)
merge = pr_open.to(merged)
escalate = triage.to(escalated) | reproducing.to(escalated) | ...
```

Nepovolený přechod (např. `merge` ze stavu `fixing`) vyhodí `InvalidTransitionError`. Bez automatu by tahle pravidla byla rozházená po podmínkách v kódu. S ním jsou na jednom místě a dají se otestovat.

## Jeden krok = jedna Celery úloha

`advance(run_id)` udělá právě jeden krok:

1. Načte běh a zkontroluje kill switch a rozpočet (tokeny, čas, cena).
2. Podle stavu vybere roli (`STATE_ROLES`) a zavolá agenta.
3. Výsledek agenta **interpretuje** (`_interpret`) a ověří fakta ve workspace.
4. Uloží nový stav, krok a audit volání agenta.

Celery úloha v `factory/tasks/runs.py` je tenká: zavolá `advance` pod zámkem v Redisu (dva workery nikdy neposunou stejný běh) a dokud je co dělat, naplánuje další krok. Doménová logika o Celery ani Djangu neví.

## Porty a adaptéry

Orchestrátor dostává všechny závislosti konstruktorem jako `typing.Protocol`:

| Protokol | K čemu | Implementace |
| --- | --- | --- |
| `AgentRunner` | spustí roli | `FakeAgentRunner`, `ApiAgentRunner` (A), `AgentSdkRunner` (B), `RecordedAgentRunner` (replay), `HoldoutValidator` |
| `Workspace` | pracovní kopie repa | `FakeWorkspace`, `SandboxClient` |
| `GitHosting` | branche, PR, CI, merge | `FakeGitHosting`, `GiteaHosting` |
| `RunRepository` | ukládání běhů | `InMemoryRunRepository` (testy), `DjangoRunRepository` |

O tom, co se použije, rozhoduje jen `factory/web/container.py` (composition root). Testy orchestrátoru proto běží s falešnými adaptéry, bez sítě a bez modelu, a to včetně všech pěti demo scénářů.

## Fakta ověřuje továrna, ne agent

Na dvou místech orchestrátor agentovi nevěří:

- **Test-first (FR4):** Reproduktor řekne „test je červený“. Orchestrátor ho sám spustí na původním kódu (`workspace.verify_red`). Když neselže, je to neúspěšný pokus a Programátor se nespustí.
- **Ochrana testů (FR5):** po Programátorovi se zjistí změněné soubory. Pokud sáhl na test, patch se vrátí. Pak musí projít celá sada testů.

```python
touched = [path for path in changed if is_test_path(path)]
if touched:
    self._workspace.revert(run.id)
    note = f"Programátor nesmí měnit testy, patch vrácen: {', '.join(touched)}."
```

## Limity a eskalace

`LimitGuard` (`factory/core/limits.py`) hlídá:

- nejvýš 3 pokusy na krok (`RUN_MAX_ATTEMPTS`),
- nejvýš 3 vrácení od Recenzenta (`RUN_MAX_REVIEW_ROUNDS`),
- strop tokenů, času a ceny na běh (`RUN_MAX_TOKENS`, `RUN_MAX_SECONDS`, `RUN_MAX_COST_USD`).

Překročení vždy znamená `escalated` s důvodem v `end_reason`, nikdy PR. Chyba konfigurace (neplatný klíč, 401/403) eskaluje hned, protože další pokus by jen stál peníze.

## Audit

Každé volání agenta se uloží do `AgentCall`: systémový prompt a úkol, použité nástroje, průběh, strukturovaný výsledek, tokeny, cena a doba. V detailu běhu je to rozbalovací „Audit volání agenta“ (funkční požadavek 9).

## Relační schéma databáze

Stav továrny drží PostgreSQL 18 ve čtyřech tabulkách aplikace `web`. Modely jsou v `factory/web/models.py` a jen ukládají stav. Pravidla životního cyklu jsou v `core`.

```mermaid
erDiagram
    web_ticket ||--o{ web_run : "ticket_id"
    web_run ||--o{ web_step : "run_id"
    web_step ||--o| web_agentcall : "step_id (unique)"
    web_ticket {
        bigint id PK
        varchar title "název"
        text description "popis"
        text steps_to_reproduce
        text expected_behavior
        varchar status "new, triage, fixing … merged"
        timestamptz created_at
    }
    web_run {
        bigint id PK
        bigint ticket_id FK
        varchar state "stav automatu"
        varchar agent_runner "fake, api, sdk, replay"
        text spec "specifikace od Triage"
        varchar test_file "reprodukční test"
        text diff
        text feedback "pro další pokus"
        int failed_attempts
        int review_rounds
        int holdout_failures
        bigint tokens
        numeric cost_usd
        int pr_number "NULL bez PR"
        varchar pr_url
        varchar pr_branch
        text end_reason
        timestamptz started_at
        timestamptz finished_at "NULL za běhu"
        varchar post_merge_ci "CI na main po merge"
    }
    web_step {
        bigint id PK
        bigint run_id FK
        varchar role "role agenta"
        varchar actor "kdo krok provedl"
        int attempt
        varchar state_before
        varchar state_after
        varchar outcome
        text note
        timestamptz started_at
        timestamptz finished_at
    }
    web_agentcall {
        bigint id PK
        bigint step_id FK "UNIQUE"
        varchar role
        varchar model "kdo odpověděl"
        text prompt
        jsonb tools
        text output
        text summary
        jsonb result
        int input_tokens
        int output_tokens
        numeric cost_usd
        int duration_ms
    }
```

| Vazba | Kardinalita | Proč |
| --- | --- | --- |
| `web_ticket` → `web_run` | 1 : N | Jeden ticket může běžet víckrát: živě variantou A a B nebo jako replay. Každý běh má vlastní stav, cenu a PR. |
| `web_run` → `web_step` | 1 : N | Krok je jeden přechod automatu: kdo ho udělal, pokus, stav před a po a výsledek. Z kroků je časová osa běhu i metriky (lead time, holdout na první pokus). |
| `web_step` → `web_agentcall` | 1 : 0..1 | Audit volání agenta patří ke kroku, který udělal model. Kroky orchestrátoru (Integrátor, merge, eskalace) audit nemají. `UNIQUE (step_id)` zaručí nejvýš jeden audit na krok. |

Mazání je kaskádové (`on_delete=CASCADE`): smazaný ticket vezme s sebou běhy, kroky i audit. Částky jsou `numeric(12, 6)`, ne `float`, aby se součty centů nezaokrouhlovaly. Seznam nástrojů a strukturovaný výsledek agenta jsou `jsonb`, protože mají proměnlivý tvar a vždy se čtou celé.

Mimo schéma zůstávají standardní tabulky Djanga (`auth_user` a `django_session` pro volitelné přihlášení `FACTORY_AUTH`, `django_migrations`). Na tabulky továrny nemají cizí klíč. Krátkodobý stav (zámky běhů a slotů stagingu, příznak kill switch, fronta Celery) je v Redisu, ne v databázi.

## Vyzkoušej si

1. Přečti `factory/tests/test_orchestrator.py` a najdi test, který ověřuje eskalaci po třech vráceních od Recenzenta.
2. Přidej do `FakeAgentRunner` scénář, kdy Programátor změní test, a ověř, že orchestrátor patch vrátí.
3. V Adminer (`http://localhost:8081`) spoj `web_run`, `web_step` a `web_agentcall` a sečti `cost_usd` volání po rolích. Shoduje se součet s `web_run.cost_usd`?

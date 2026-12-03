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

## Vyzkoušej si

1. Přečti `factory/tests/test_orchestrator.py` a najdi test, který ověřuje eskalaci po třech vráceních od Recenzenta.
2. Přidej do `FakeAgentRunner` scénář, kdy Programátor změní test, a ověř, že orchestrátor patch vrátí.

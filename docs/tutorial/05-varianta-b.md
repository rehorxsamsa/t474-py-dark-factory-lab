# 5. Varianta B: Claude Agent SDK v kontejneru

Varianta B (`AGENT_RUNNER=sdk`) dělá totéž co A, ale smyčku tool use neřídíme sami. Agent běží v **Claude Agent SDK** ve službě `agent-runner` a orchestrátor ho volá přes interní `POST /run` (`factory/runners/sdk_runner.py`). Role, prompty i kontroly orchestrátoru jsou stejné, a tak jde srovnání A/B férově.

## Co SDK dává zdarma

- Vestavěné nástroje `Read`, `Glob`, `Grep`, `Write` a `Edit` (`Edit` mění jen část souboru, model nemusí přepisovat celý).
- Řízení smyčky, kontextu a limitu kol (`max_turns`).
- Strukturovaný výstup podle JSON schématu (`output_format`).
- Odhad ceny (`total_cost_usd`) a strop rozpočtu na volání (`max_budget_usd`).

## Co jsme museli doplnit: nejmenší práva

Hotový agent toho umí víc, než role potřebuje. Konfigurace v `agent-runner/runner/agent.py`:

```python
ClaudeAgentOptions(
    tools=BUILTIN_TOOLS[role],                  # jaké vestavěné nástroje vůbec existují
    allowed_tools=allowed_tool_names(role),     # co smí bez ptaní
    disallowed_tools=["Bash", "WebFetch", "WebSearch", "Agent", "Task", ...],
    permission_mode="dontAsk",                  # co není povolené, se zamítne
    setting_sources=[],                         # žádný CLAUDE.md ani hooky z disku
    hooks={"PreToolUse": [HookMatcher(matcher=None, hooks=[pre_tool_use])]},
    cwd=str(workspace),                         # /work/run-{id}, pracovní kopie ze sandboxu
    ...
)
```

**Proč žádný `Bash`?** `agent-runner` drží API klíč. Kdyby agent mohl spouštět shell, test napsaný modelem by si klíč mohl přečíst z prostředí a poslat ho ven. Proto pytest, ruff a mypy dostane agent jako MCP nástroje (`mcp__factory__run_pytest` …) a ty kód spustí v `agent-sandbox`, kde žádný klíč není (rozhodnutí D48).

**Druhá pojistka: hook `PreToolUse`.** Pravidla pro cesty (Reproduktor smí zapisovat jen nové soubory v `tests/`, Programátor jen do `shop/`) kontroluje vlastní funkce `decide()` v `agent-runner/runner/policy.py`. Je to stejná politika jako v sandboxu varianty A, nezávisle otestovaná.

## Past z praxe: zapisovatelný HOME

Při zpřísnění kontejnerů (rootfs jen pro čtení) přestal agent ve variantě B zapisovat soubory. V režimu `dontAsk` mu SDK nástroj `Write` tiše zamítlo a běh #14 skončil eskalací po třech pokusech. Příčina: tmpfs pro `HOME` vznikal s vlastníkem root, a Claude Code si tam nemohl ukládat stav relace. Oprava je jeden řádek v `docker-compose.yml` (`uid=1000`). Ponaučení: guardrails je potřeba ověřit **živým během**, ne jen kontrolou konfigurace. `scripts/check-guardrails.sh` teď zapisovatelný HOME hlídá.

## A, nebo B?

| | A – vlastní smyčka | B – Agent SDK |
| --- | --- | --- |
| kód smyčky | ~60 řádků, plná kontrola | hotové, méně kódu |
| nástroje | 6 vlastních, přesně na míru | vestavěné + MCP, nutné omezovat |
| izolace klíče | klíč jen v orchestrátoru | klíč v `agent-runner`, proto bez shellu |
| cena | počítaná z ceníku | odhad SDK |
| demo ticket naostro | ticket 1 (#13): $0,21, 160 s do PR | ticket 2 (#15): $0,29, 164 s do PR |

Obě varianty opravily demo tickety napoprvé. Rozdíl je hlavně v tom, co vidíš a co musíš hlídat. Srovnání na tvých datech ukáže stránka **Metriky** (kapitola 8).

## Vyzkoušej si

1. Spusť stejný ticket variantou A i B (výběr u tlačítka **Spustit**) a porovnej audit: kolik volání nástrojů každá potřebovala?
2. Najdi v `agent-runner/tests/test_policy.py` test, který ověřuje, že Reproduktor nesmí přes `Edit` změnit existující test.

# 4. Varianta A: vlastní smyčka tool use nad Messages API

Varianta A (`AGENT_RUNNER=api`) ukazuje, jak agent funguje pod kapotou. Agent není nic magického: je to **smyčka**, ve které model buď požádá o nástroj, nebo vrátí výsledek.

## Smyčka v 60 řádcích

Jádro je metoda `ApiAgentRunner.run` v `factory/runners/api_runner.py`. Zjednodušeně:

```python
messages = [{"role": "user", "content": task}]
for turn in range(1, max_turns + 1):
    response = sender.send(system=system, tools=tools, messages=messages, schema=schema)
    messages.append({"role": "assistant", "content": response.content})
    calls = [block for block in response.content if block.type == "tool_use"]
    if calls:
        results = []
        for call in calls:
            outcome = tools.execute(ctx.run_id, role, call.name, call.input)  # v sandboxu
            results.append({"type": "tool_result", "tool_use_id": call.id,
                            "content": outcome.output, "is_error": not outcome.ok})
        messages.append({"role": "user", "content": results})
        continue                      # model dostane výsledky nástrojů a pokračuje
    text = "".join(block.text for block in response.content if block.type == "text")
    return output_model.model_validate_json(text).to_result(audit)   # strukturovaný výstup
return failed("Překročen limit kol smyčky.")
```

Za povšimnutí stojí:

- **Celý obsah odpovědi se vrací zpět** beze změny, včetně bloků přemýšlení. Jinak by model ztratil kontext.
- **Konec smyčky:** model nevolá žádný nástroj a vrátí JSON podle schématu role (`TriageOutput`, `ReproducerOutput`, …, soubor `factory/runners/roles.py`). Pydantic ho zvaliduje. Neplatný výstup je neúspěšný pokus, ne pád.
- **Odmítnutí a useknutí:** `stop_reason` `refusal` a `max_tokens` se hlásí jako neúspěšný pokus s důvodem.
- **Limit kol** (`AGENT_MAX_TURNS`) brání nekonečné smyčce.
- **Cena** se počítá z `usage` každé odpovědi včetně zápisu a čtení z prompt cache.

## Nástroje a jejich hranice

Model nevidí shell. Dostane jen šest pojmenovaných nástrojů (`factory/runners/tools.py`): `list_files`, `read_file`, `write_file`, `run_pytest`, `run_ruff` a `run_mypy`. Které z nich smí, určuje role:

| Role | Nástroje |
| --- | --- |
| Triage, Recenzent | jen čtení |
| Reproduktor | čtení, `write_file` (jen nové soubory v `tests/`), `run_pytest` |
| Programátor | čtení, `write_file` (jen `shop/`), pytest, ruff, mypy |

Nástroje se neprovádějí v orchestrátoru, ale ve službě **`agent-sandbox`** (`agent-sandbox/sandbox/tools.py`). Sandbox má vlastní kopii repozitáře pro každý běh a znovu kontroluje politiku role. Neplatí tedy jen to, co je v promptu. Sandbox nemá API klíč a nemá přístup ven, takže kód, který napíše model a spustí pytest, nemá kam utéct.

## Prompty

Systémové prompty rolí jsou v `prompts/*.md` a jsou společné pro obě varianty. Ticket vidí jen Triage, a to v ohraničeném bloku `<ticket>` jako data. Další role pracují se specifikací, kterou Triage napsala.

## Definice nástrojů a cache

Definice nástrojů jsou deterministické (stejné pořadí, žádné časové údaje). Prefix „nástroje + systémový prompt“ je pak bajtově stejný a prompt caching funguje. Při ladění nákladů je to jedna z nejlevnějších optimalizací.

## Vyzkoušej si

1. Spusť ticket 1 ve variantě A a v detailu běhu rozbal audit Programátora. V průběhu najdeš každé volání nástroje a jeho výsledek.
2. Uber Reproduktorovi v `ROLE_TOOLS` nástroj `run_pytest`. Jak se změní jeho úspěšnost a proč továrna i tak nepustí dál test, který neselhává?

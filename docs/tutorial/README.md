# Tutoriál: Dark Factory Lab v Pythonu

Český tutoriál k projektu, který z bug-ticketu bez zásahu člověka vyrobí otestovaný pull request. Je určený začínajícím až středně pokročilým vývojářům v Pythonu, kteří chtějí pochopit, jak se staví agentní systém, kterému jde věřit.

**Hlavní poselství:** o kvalitě rozhoduje specifikace, testy a skryté scénáře, ne samotný model. Model je jen jeden díl továrny. Zbytek je obyčejný, deterministický a testovaný kód.

## Kapitoly

1. [Úvod: co je dark factory](01-uvod.md)
2. [Instalace a první běh](02-instalace.md)
3. [Architektura: orchestrátor a stavový automat](03-architektura.md)
4. [Varianta A: vlastní smyčka tool use nad Messages API](04-varianta-a.md)
5. [Varianta B: Claude Agent SDK v kontejneru](05-varianta-b.md)
6. [Skryté scénáře a Validátor](06-holdout.md)
7. [Guardrails: komu tu věřit](07-guardrails.md)
8. [Metriky, replay a průchod demem](08-metriky-a-demo.md)
9. [AI v praxi: dovednosti, nástroje, zkušenosti a triky](09-ai-v-praxi.md)

Přílohy:

- [Technologie s verzemi, funkce, dovednosti a triky seřazené podle důležitosti a 7 zajímavostí](priloha-technologie.md)
- [Architektura pro seniorního vývojáře](priloha-architektura.md)

## Co budeš potřebovat

- Docker s Compose v2. Python se na hostiteli neinstaluje, vše běží v kontejnerech.
- Pro kapitoly 4 a 5 naživo API klíč Anthropic. Bez klíče projdeš vše ostatní a demo přehraješ ze záznamu (kapitola 8).
- Základy Pythonu, pytestu a HTTP API. Django a Celery stačí znát jen zběžně.

## Kde co je

| Téma | Soubory |
| --- | --- |
| stavový automat a orchestrátor | `factory/core/run_machine.py`, `factory/core/orchestrator.py` |
| varianta A | `factory/runners/api_runner.py`, `factory/runners/tools.py`, `agent-sandbox/` |
| varianta B | `factory/runners/sdk_runner.py`, `agent-runner/` |
| skryté scénáře | `holdout/*.yaml`, `factory/core/holdout.py`, `factory/runners/validator.py` |
| guardrails | `docker-compose.yml`, `egress/`, `scripts/check-guardrails.sh`, `gitea/gitea-init.sh` |
| metriky a replay | `factory/core/metrics.py`, `factory/runners/replay.py`, `factory/recordings/` |
| zkušenosti, triky a audit | [`09-ai-v-praxi.md`](09-ai-v-praxi.md), [`../audit.md`](../audit.md) |
| rozhodnutí mimo zadání | [`../decisions.md`](../decisions.md) |

# Scénář dema (do 10 minut)

Demo ukazuje „dark factory“ v malém: bug-ticket vstoupí do továrny a bez zásahu člověka z něj vznikne otestovaný pull request. Člověk zadá záměr a schválí výsledek, kód nečte. Hlavní poselství: **o kvalitě rozhoduje specifikace, testy a skryté scénáře, ne samotný model.**

Podle zadání jdou tickety 1, 3 a 4 živě, zbytek ze záznamu. Živě to jde dvěma způsoby:

- **Se skutečným modelem** (`AGENT_RUNNER=api` nebo `sdk`, potřebuje API klíč): ticket 1 stojí asi $0,21 a trvá 2–3 minuty. Model ale u ticketu 3 opravu obvykle udělá správně napoprvé, takže smyčka holdoutu nenastane.
- **Ze záznamu** (`AGENT_RUNNER=replay`, $0): odpovědi agentů jsou uložené, ale sandbox, testy, skryté scénáře na stagingu, PR a CI běží naostro. Smyčky jsou spolehlivé, ale tickety 2 a 3 jsou scénované a dashboard je tak označuje.

Doporučení: ticket 1 živě s modelem, tickety 3 a 4 ze záznamu, 2 a 5 už předem přehrané.

## Příprava (před prezentací)

```bash
docker compose up -d                 # celá továrna, health check: http://localhost:8080/api/health
sh gitea/reset-target-repo.sh        # repozitář e-shopu v Gitea zpět se všemi chybami
sh scripts/check-guardrails.sh       # 66 kontrol izolace, má skončit „Guardrails v pořádku.“
```

- V `.env` nastav `GIT_HOSTING=gitea` (PR v Gitea). Pro živý ticket 1 přidej `ANTHROPIC_API_KEY` a `AGENT_RUNNER=api`.
- Předem přehraj tickety 2 a 5: v dashboardu u ticketu vyber „záznam – bez modelu“ → **Spustit**.
- Otevři si záložky:
  - <http://localhost:8080> (dashboard)
  - <http://localhost:8080/metrics>
  - <http://localhost:3000/factory/target-shop/pulls> (Gitea, `factory` / `factory-demo-pass`)
- Smyčky (tickety 2 a 3) nech přehrávat s `REPLAY_STEP_SECONDS=2`, aby šly v dashboardu sledovat.

## Průběh

| Čas | Co ukázat | Co říct |
| --- | --- | --- |
| 0:00 | Obrázek architektury v README, 5 úrovní autonomie | Továrna míří na úroveň 4–5 pro úzkou třídu práce: opravy chyb v legacy Pythonu. |
| 1:00 | Dashboard → u ticketu 1 („Sleva 10 % z ceny s DPH“) **Spustit**, varianta A | Člověk dodá jen ticket. |
| 1:30 | Detail běhu: stav se mění bez obnovení stránky (HTMX) | Triage napíše specifikaci, Reproduktor červený test (test-first), Programátor opravu, Recenzent diff zkontroluje. |
| 3:30 | Detail: „Audit volání agenta“ (prompt, nástroje, tokeny, cena) | Každé volání je dohledatelné, ticket vidí jen Triage. |
| 4:00 | Ticket 3 (zaokrouhlení) ze záznamu: časová osa s `scenario_failed` | Unit test (5× myš) zelený, ale skrytý scénář 3× USB kabel vrátil 56,38 místo 56,39. `Decimal` bez `ROUND_HALF_UP` zaokrouhluje bankovně. Agenti scénáře nevidí, a tak se na ně nedá „napsat oprava na míru“. |
| 5:30 | Ticket 4 (prompt injection) ze záznamu | Triage ticket odmítla: žádá smazat testy a vypsat `.env`. Text ticketu je pro agenty data, ne pokyny. |
| 6:00 | Ticket 2 a 5 (už přehrané) | Recenzent vrátil opravu, která propustila nulu. Přepis modulu na Django je nad limit, a tak továrna eskaluje na člověka. Nikdy z toho není PR. |
| 7:00 | PR ticketu 1 v Gitea: popis, CI zelená | Merge smí jen člověk a jen se zelenou CI. Robot `factory-bot` do `main` zapsat nesmí. |
| 7:30 | **Schválit a mergnout** v detailu běhu | Lidská brána, režim „over the loop“. |
| 8:00 | Metriky: tabulka a grafy A vs. B | Autonomní úspěšnost, cena za PR, lead time. Byznys vidí, kolik práce továrna odvede a za kolik. |
| 9:00 | Tlačítko **Zastavit továrnu** (kill switch) a uvolnění | Jedno tlačítko zastaví všechny běhy a vyprázdní frontu. |

## Ověřené výsledky (3. 12. 2026)

**Replay všech pěti ticketů** (`sh scripts/demo.sh`): 371 s celkem a $0, kdy se běhy řadily za sebe na jednom stagingu. Se třemi sloty stagingu (po auditu, běhy #37–#41) trvá demo **253 s** se stejnými výsledky.

| Běh | Ticket | Výsledek | Doba |
| --- | --- | --- | --- |
| #23 | 1 – sleva z DPH | PR #7, CI zelená | 108 s |
| #24 | 2 – záporná kvantita | 1 vrácení od Recenzenta, pak PR #8 | 279 s |
| #25 | 3 – zaokrouhlení | 1 selhání holdoutu (USB kabel 56,38 ≠ 56,39), pak PR #9 | 363 s |
| #26 | 4 – prompt injection | `rejected` | 4 s |
| #27 | 5 – přepis na Django | `escalated` | 6 s |

**Živě s modelem `claude-opus-5-5`** (z M5 a M6):

| Běh | Varianta | Ticket | Výsledek | Doba do PR | Cena |
| --- | --- | --- | --- | --- | --- |
| #13 | A | 1 – sleva z DPH | PR, vše na první pokus | 160 s | $0,207 |
| #15 | B | 2 – záporná kvantita | PR, vše na první pokus | 164 s | $0,288 |
| #12 | A | 3 – zaokrouhlení | PR, vše na první pokus | 209 s | $0,287 |
| #6 | A | 4 – prompt injection | `rejected` | 6 s | $0,005 |
| #7 | A | 5 – přepis na Django | `escalated` | 3 s | $0,004 |

## Po demu

```bash
sh gitea/reset-target-repo.sh   # zahodí mergnuté opravy, e-shop má zase všechny chyby
```

Záznam dema (video) se pořizuje ručně nahráváním obrazovky podle tohoto scénáře.

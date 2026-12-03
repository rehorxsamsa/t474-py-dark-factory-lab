# 1. Úvod: co je dark factory

„Dark factory“ je továrna, ve které se nesvítí, protože v ní nepracují lidé. V softwaru tím myslíme pipeline, která z požadavku sama vyrobí hotovou změnu kódu. Člověk dodá **záměr** (ticket) a schválí **výsledek** (pull request). Kód sám nepíše a nemusí ho ani číst.

## Pět úrovní autonomie

Dan Shapiro popisuje vývoj s AI v pěti úrovních (obrázek `docs/architektura-5-urovni-autonomie-Dan-Shapir.png`):

1. AI doplňuje řádky kódu, člověk píše zbytek.
2. AI píše funkce na pokyn, člověk každou kontroluje.
3. AI dělá celé úlohy, člověk kontroluje diff.
4. AI dělá celé úlohy včetně ověření, člověk schvaluje výsledek, ne kód („over the loop“).
5. Žádný člověk ve smyčce, jen specifikace na vstupu a měření na výstupu.

Tento projekt míří na **úroveň 4–5**, ale jen pro úzce vymezenou třídu práce: **opravy chyb ve starším Python kódu**. Úzký záběr je podstatný. Čím přesněji víme, jak vypadá „hotovo“, tím víc práce můžeme svěřit stroji.

## Co projekt dělá

Cílem je malý legacy e-shop ve Flasku (`target-shop/`): bez typových anotací, ceny ve `float`, globální stav a deset záměrně vložených chyb. Továrna pro každý ticket:

1. **Triage** přečte ticket a napíše strukturovanou specifikaci, nebo ticket odmítne či eskaluje.
2. **Reproduktor** napíše test, který chybu dokáže, tedy na původním kódu selže.
3. **Programátor** chybu opraví tak, aby test prošel a nic jiného se nerozbilo.
4. **Recenzent** posoudí diff proti specifikaci a může práci vrátit.
5. **Validátor** spustí skryté scénáře proti běžícímu e-shopu na stagingu.
6. **Integrátor** otevře pull request v Gitea, kde proběhne CI.
7. **Člověk** klikne na „Schválit a mergnout“.

Kdykoli se překročí limit pokusů, tokenů, času nebo ceny, běh skončí **eskalací na člověka**, nikdy pull requestem.

## Proč tomu věřit

Otázka „postaveno agenty, testováno agenty, kdo tomu věří?“ je jádro celého projektu. Odpověď nezní „lepší model“, ale:

- **Fakta zjišťuje kód, ne agent.** Agent tvrdí, že test selhává? Orchestrátor si to ověří sám v sandboxu.
- **Skryté scénáře.** Validátor má testy, které agenti nikdy neviděli, takže se na ně nedá napsat oprava na míru.
- **Nejmenší práva.** Každá role smí jen to, co potřebuje. Agenti nemají shell ani přístup ven a API klíč nevidí kód, který píše model.
- **Audit.** Každé volání agenta se uloží i s promptem, nástroji, výstupem a cenou.
- **Lidská brána.** Merge do `main` dělá člověk a jen se zelenou CI.

## Dvě varianty agentů

Stejné role jdou spustit dvěma způsoby, aby šly porovnat:

- **Varianta A** (`AGENT_RUNNER=api`): vlastní smyčka nad Messages API. Ukazuje, jak agent funguje pod kapotou (kapitola 4).
- **Varianta B** (`AGENT_RUNNER=sdk`): hotový agent z Claude Agent SDK v kontejneru (kapitola 5).

K nim jsou dvě varianty bez modelu: `fake` pro testy (skriptované odpovědi) a `replay` pro demo (odpovědi ze záznamu, kapitola 8).

## Shrnutí

- Člověk zadává záměr a schvaluje výsledek, kód píšou agenti.
- Úzká třída práce (opravy chyb) umožňuje vysokou autonomii.
- Důvěru dává ověřování mimo model, ne model samotný.

# 6. Skryté scénáře a Validátor

## Proč nestačí unit testy

Reproduktor i Programátor jsou agenti. Pokud by si test napsal stejný agent, který pak píše opravu, mohl by snadno vzniknout test, který „potvrdí“ špatnou opravu. Odpověď převzatá ze StrongDM software factory jsou **holdout scénáře**: testy, které agenti nikdy neviděli. Jsou to obdoba odložené testovací sady v strojovém učení.

## Jak scénáře vypadají

`holdout/regrese.yaml` (co musí fungovat vždy) a `holdout/chyby.yaml` (skupiny pro jednotlivé chyby) popisují HTTP kroky proti běžícímu e-shopu:

```yaml
- id: zaokrouhleni-kosik-usb
  group: zaokrouhleni
  title: 3× USB kabel – DPH a celková cena na haléře (ROUND_HALF_UP)
  steps:
    - {method: POST, path: /api/cart/items, json: {product_id: 3, quantity: 3}, status: 201}
    - {method: GET, path: /api/cart, status: 200, expect: {totals.vat: 56.39, totals.total: 423.89}}
```

Adresář `holdout/` je připojený jen do `factory` a `worker`. Do sandboxu ani do `agent-runner` se nikdy nedostane, a agenti ho proto nemají jak přečíst.

## Validátor je kód, ne model

Validátor (`factory/runners/validator.py`) nepotřebuje LLM, a proto je opakovatelný a nic nestojí:

1. Sandbox vyexportuje **původní** a **opravený** build.
2. Validátor si přes zámek v Redisu vezme volný **slot stagingu** (výchozí 3, `STAGING_SLOTS`, D105), takže více běhů se validuje současně. Pro každý scénář dostane slot čerstvý deploy (legacy e-shop má globální stav), spustí kroky a porovná odpovědi.
3. Pravidlo v `factory/core/holdout.py` rozhodne:
   - žádný scénář, který dřív procházel, nesmí selhat (**regrese**),
   - každá skupina, kterou oprava zlepšila, musí projít **celá** (žádná poloviční oprava).

„100 % úspěšnost“ ze zadání nejde brát doslova. Scénáře ostatních, dosud neopravených chyb musí selhávat dál. Proto se srovnává původní a opravený build (rozhodnutí D58).

**Typy se kontrolují.** `423.89` a `"423.89"` nejsou totéž. Oprava, která začne vracet `Decimal` jako text, rozbije klienty API, a Validátor ji proto zastaví (D59).

## Zpětná vazba bez úniku scénářů

Když scénář selže, Programátor dostane jen název scénáře a rozdíl „čekáno × vráceno“, ne YAML (D61):

```text
Neúplná oprava – skrytý scénář „3× USB kabel – DPH a celková cena na haléře (ROUND_HALF_UP)“
selhal: krok 2 GET /api/cart: totals.vat čekáno 56.39, vráceno 56.38
```

## Příběh ticketu 3 (demo)

1. Reproduktor napíše test: 5× myš má stát 2116,90 Kč. Na původním kódu (`round(float, 2)`) vyjde 2116,89, takže test je červený.
2. Programátor přepíše `round_czk` na `Decimal(str(amount)).quantize(Decimal("0.01"))`. Test projde, celá sada je zelená a Recenzent změnu schválí.
3. Validátor: scénář s myší teď prochází, ale 3× USB kabel vrací DPH 56,38 místo 56,39. `quantize` bez parametru `rounding` zaokrouhluje **bankovně** (`ROUND_HALF_EVEN`), takže 56,385 → 56,38. Skupina je opravená jen napůl a běh se vrací Programátorovi.
4. Programátor doplní `rounding=ROUND_HALF_UP`, všechny scénáře projdou a otevře se PR.

Unit test byl správný, jen nestačil. Tohle je přesně ta třída chyb, kterou skryté scénáře zachytí.

## Mezera, o které víme

Oprava, která nezlepší **žádnou** skupinu, holdoutem projde, protože nic nerozbila. Je to záměr: chyba 7 (doprava přesně za 1000 Kč) žádný scénář nemá (D60) a její správná oprava nesmí neprojít. S cenami v katalogu se hranice 1000 Kč přes HTTP nedá trefit a katalog e-shopu továrna měnit nesmí. Proti „opravě, která nic neopraví“ stojí červený reprodukční test a Recenzent.

Aby to člověk u lidské brány věděl, Validátor takovou opravu **označí** (D107). Popis PR i časová osa běhu nesou varování „⚠ Opravu neověřil žádný skrytý scénář“. Naostro se to týkalo jen chyby 7 (běh #31).

## Vyzkoušej si

1. Napiš scénář pro chybu 4 (hledání `myš` má najít i „Myš“) do `holdout/chyby.yaml` a ověř, že na původním e-shopu selže.
2. Rozmysli si, jak by se dala mezera výše uzavřít úplně, a co by to znamenalo pro chybu 7. (Nápověda: šel by scénář přes funkci `shipping` mimo HTTP?)

# Google Ads skripty (JS)

Väčšinu práce na účtoch robíme v Pythone cez Google Ads API (`scripts/`, zápisy cez `scripts/ads_write.py` s náhľadom
a logom). Google Ads skript píšeme len vtedy, keď niečo musí bežať pravidelne priamo v účte, bez nášho počítača:
denná údržba labelov, synchronizácia parametra s názvom kampane, kontrola u klienta, ktorý API nemá.

| Skript | Čo robí | Kde je postup |
|---|---|---|
| `product-bucketing-monitor.js` | denná údržba labelov PLATINUM / GOLD / SILVER / BRONZE cez Sheet | `operations/playbooks/product-bucketing-skill.md` |
| `utm-campaign-param-sync.js` | custom parameter `{_campaign}` podľa názvu kampane | skill `google-ads-naming-conventions`, sekcia 3 |

## Pravidlá pre nový skript

0. **Hlavička** po slovensky: účel, nastavenie krok za krokom, obmedzenia, changelog (CLAUDE.md, Preferencie). Bez
   cudzieho brandingu, ani keď je predlohou cudzí skript; zdroj predlohy uveď v hlavičke.
1. **CONFIG navrchu**, žiadne hodnoty natvrdo vo funkciách (prahy, ID kampaní, adresy, odkaz na Sheet). Kde sa CONFIG
   dá vygenerovať z našej konfigurácie klienta, nevypĺňa sa ručne (vzor: `product-bucketing-monitor.js`).
2. **Skript, ktorý mení účet, má predvolený náhľad** (`DRY_RUN: true` alebo `MODE: 'PREVIEW'`). Prvý beh je vždy
   náhľad a zmeny skontroluje používateľ; ostrý režim sa zapína až potom. Platia aj poistky z CLAUDE.md (nič neodstraňovať,
   pri rozpočte a cieli len schválené zmeny).
3. **Dáta cez GAQL** (`AdsApp.search('SELECT … FROM …')`), nie vnorené iterátory kampaní a skupín: jeden dotaz namiesto
   tisícov volaní. Iterátor (`AdsApp.campaigns()` …) len tam, kde treba objekt na zápis (napr. `setCustomParameters`).
   Dopyty sú len cez `search_term_view`; selektor `AdsApp.searchTerms()` neexistuje.
4. **Zápis do Sheetu naraz** (`range.setValues(rows)`), nie po riadkoch (`appendRow`, `setValue` v cykle). Výnimka:
   jeden riadok do histórie behu.
5. **Strážca času:** ak môže beh trvať dlho (veľa produktov, slov, účtov), pred limitom ho ukonči čisto a povedz, čo
   ostalo nespracované (`AdsApp.getExecutionInfo().getRemainingTime()`, rezerva aspoň 2 minúty). Zmeny urobené pred
   zrušením behu Google ponechá, takže polovičný zápis bez upozornenia je horší než skorý koniec.
6. **Chyba nesmie byť tichá.** Naplánovaný skript pošle pri páde alebo pri čiastočnom zlyhaní e-mail (`MailApp`,
   adresa v CONFIG) a pri MCC behu izoluje chybu jedného účtu (try/catch okolo účtu, na konci zoznam zlyhaných).
   Vzor: `notifyError` v `utm-campaign-param-sync.js`.

## Limity (overené v dokumentácii Googlu 20. 11. 2026)

Zdroj: https://developers.google.com/google-ads/scripts/docs/limits a
https://developers.google.com/google-ads/scripts/docs/concepts/manager-scripts

| Čo | Limit |
|---|---|
| Beh skriptu v účte | 30 minút, potom ho Google zruší; zmeny urobené dovtedy ostanú |
| Beh skriptu v MCC | 30 minút; s `executeInParallel` a callbackom 60 minút |
| `executeInParallel` | najviac 50 účtov; každý účet má vlastnú kvótu; návratová hodnota najviac 10 MB |
| Iterátor | predvolene najviac 50 000 výsledkov (`withLimit()` mení) |
| `withIds()` | najviac 10 000 ID |
| Reporty (`AdsApp.search`, `AdsApp.report`) | bez limitu entít |
| Log | 100 kB, potom sa oreže |
| Hromadné nahratie (bulk upload) | 50 MB a milión riadkov, časový limit 2 hodiny |
| Služby Apps Scriptu (UrlFetch, MailApp, Sheets) | denné kvóty Apps Scriptu, napr. UrlFetch 20 000 / deň (bežný účet) |

Čo dokumentácia **neuvádza**, a preto na tom nestavať: 6-hodinový beh MCC, limit 250 000 riadkov GAQL, počet zápisov
alebo volaní UrlFetch za beh, `PropertiesService` na ukladanie stavu medzi behmi (stav ukladaj do Sheetu, ako
`product-bucketing-monitor.js` v karte `stav`). Neoverený je aj limit behu v náhľade; pri dlhom skripte skús náhľad
na menšom rozsahu (filter kampaní v CONFIG).

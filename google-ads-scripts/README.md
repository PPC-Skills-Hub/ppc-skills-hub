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
   cudzieho brandingu, ani keď je predlohou cudzí skript; zdroj predlohy uveď v hlavičke. Skript, ktorý mení účet,
   má v hlavičke aj odsek **„Ako zmenu vrátiť“** (filter podľa labelu skriptu, pôvodná hodnota z logu alebo zo Sheetu).
   **Jeden skript = jedna úloha:** dve úlohy v jednom skripte majú spoločný limit behu aj spoločnú chybu.
1. **CONFIG navrchu**, žiadne hodnoty natvrdo vo funkciách (prahy, ID kampaní, adresy, odkaz na Sheet). Kde sa CONFIG
   dá vygenerovať z našej konfigurácie klienta, nevypĺňa sa ručne (vzor: `product-bucketing-monitor.js`).
2. **Skript, ktorý mení účet, má predvolený náhľad** (`DRY_RUN: true` alebo `MODE: 'PREVIEW'`). Prvý beh je vždy
   náhľad a zmeny skontroluje používateľ; ostrý režim sa zapína až potom. Platia aj poistky z CLAUDE.md (nič neodstraňovať,
   pri rozpočte a cieli len schválené zmeny).
   - **Náhľad Googlu chráni len volania `AdsApp`.** E-mail cez `MailApp` odíde a Sheet sa prepíše aj v náhľade
     (dokumentácia, „Preview mode“). Skript preto číta `AdsApp.getExecutionInfo().isPreview()`: v náhľade buď e-mail
     neposiela, alebo mu dá predponu `[NÁHĽAD]`, a do Sheetu zapisuje len do karty náhľadu, nie do karty, z ktorej
     čerpá feed alebo ďalší beh. V náhľade sa nič nevytvorí, takže kód, ktorý po zápise číta to, čo práve vytvoril
     (nový label, nové slovo), sa správa inak než v ostrom behu.
   - **Strop počtu zmien za beh** (`MAX_CHANGES` v CONFIG). Keď by ho beh prekročil, nezmení nič a pošle e-mail:
     veľa zmien naraz je častejšie chyba vstupu než zámer. Pri zmene v Sheete podiel riadkov (vzor: `MAX_MOVE_SHARE`
     v `product-bucketing-monitor.js`).
   - **Zmenená položka dostane label s menom skriptu** (kampaň, skupina, reklama, slovo; label v CONFIG), aby sa zmeny
     dali v rozhraní vyfiltrovať a vrátiť. Label založ vopred ručne alebo v ostrom behu: v náhľade sa nevytvorí a
     priradenie neexistujúceho labelu spadne. Kde entita labely nemá (custom parameter, produkt), stačí riadok
     pred → po v logu alebo v Sheete.
3. **Dáta cez GAQL** (`AdsApp.search('SELECT … FROM …')`), nie vnorené iterátory kampaní a skupín: jeden dotaz namiesto
   tisícov volaní. Iterátor (`AdsApp.campaigns()` …) len tam, kde treba objekt na zápis (napr. `setCustomParameters`).
   Dopyty sú len cez `search_term_view`; selektor `AdsApp.searchTerms()` neexistuje.
   - **Riadky `AdsApp.search` majú polia v lowerCamelCase** (`row.metrics.costMicros`), aj keď sú v dotaze
     s podčiarkovníkom. 64-bitové čísla (`costMicros`, `impressions`, ID) ber cez `Number()`; chodia aj ako text.
     Dátumy v dotaze skladaj v časovom pásme účtu (`AdsApp.currentAccount().getTimeZone()` + `Utilities.formatDate`),
     nie v pásme servera. Pasce GAQL (čo API odmietne) sú v CLAUDE.md, „Pasce GAQL“.
   - **Rozsah cez ID alebo label, nie cez názov** (`withIds`, `campaign.id IN (…)`, label v CONFIG): názov sa zmení
     pri každej zmene stratégie (naming konvencia) a skript by ticho prestal kampaň vidieť.
   - **Selektor podľa typu kampane:** `AdsApp.campaigns()` vracia len Search a Display, Shopping je
     `shoppingCampaigns()`, Performance Max `performanceMaxCampaigns()`, video `videoCampaigns()`. Skript „pre všetky
     kampane“ prejde všetky, ktoré účet má (vzor: `utm-campaign-param-sync.js`). Selektor pre Demand Gen sme
     v referencii nenašli; čítanie ide cez GAQL.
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

Správanie náhľadu, `isPreview()`, lowerCamelCase riadkov a selektory podľa typu kampane sú overené v dokumentácii
7. 12. 2026: https://developers.google.com/google-ads/scripts/docs/preview,
https://developers.google.com/google-ads/scripts/docs/troubleshooting/execution-info,
https://developers.google.com/google-ads/scripts/docs/concepts/reports a
https://developers.google.com/google-ads/scripts/docs/reference/adsapp/adsapp. Z praxe, v dokumentácii neoverené:
čísla ako text a pád pri priradení labelu, ktorý v náhľade nevznikol.

Strop zmien, label skriptu, rozsah cez ID a pravidlá náhľadu platia od 7. 12. 2026. Automatizované pravidlá Google Ads
nezavádzame: zmeny by šli mimo schvaľovania a logu
`operations/api-zapisy/`.

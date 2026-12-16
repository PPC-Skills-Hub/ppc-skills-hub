---
description: Koniec session – čo z práce v tomto rozhovore a z dnešných súborov ešte nie je zapísané (log, brief, termíny, fronta), očíslované návrhy na výber a commit
---

Koniec session: $ARGUMENTS

Nájde, čo sa dnes rozhodlo alebo zistilo a ostalo len v rozhovore, navrhne, kam to zapísať, a zapíše len to, čo používateľ vyberie.
$ARGUMENTS môže obsahovať klienta; bez neho ide o všetkých, na ktorých sa dnes pracovalo. Účty sa nečítajú ani nemenia.
Spúšťa sa na konci každej session, v ktorej sa niečo rozhodlo, nie raz za deň: rozhodnutia z rozhovoru vidí len tá session.
Ďalší beh v ten istý deň nenavrhne, čo už je v logu, briefe alebo termínoch zapísané.

## 1. Zber (dva nezávislé zdroje)

1. **Súbory:** `python3 scripts/day_context.py [--client <klient>]`. Ukáže medzery aj z iných rozhovorov: zápis do účtu bez
   záznamu v logu, dnešný report bez odkazu, dátum v logu bez termínu, čakajúcu frontu, termíny po lehote a necommitnuté súbory.
2. **Tento rozhovor:** prejdi ho od začiatku po klientoch (po skrátení rozhovoru aj jeho zhrnutie) a vypíš, čo používateľ rozhodol,
   potvrdil alebo povedal ako fakt, čo sa zistilo o účte a čo sa odložilo. Ber len to, čo naozaj zaznelo; vlastný návrh, na ktorý
   používateľ neodpovedal, nie je rozhodnutie a patrí medzi otvorené veci.
3. **Porovnaj s tým, čo už zapísané je:** prečítaj dnešné záznamy `clients/<klient>/log.md`, sekciu pravidiel v `brief.md`
   a `python3 scripts/terminy.py --client <klient> --days 60`. Čo tam je, znova nenavrhuj.

Iný rozhovor z toho istého dňa nevidíš. Keď skript ukáže prácu, ktorú nepoznáš, povedz to a opýtaj sa na ňu, dôvod si nedomýšľaj.

## 2. Kam čo patrí

| Čo | Kam |
|---|---|
| rozhodnutie alebo zmena s dôvodom | `log.md`, riadok navrch tabuľky rozhodnutí |
| zistenie z analýzy | `log.md`, dnešná poznámka s odkazom na report |
| trvalé pravidlo klienta („toto nevylučovať“) | `brief.md`, „Trvalé pravidlá a výnimky“ |
| dočasné pravidlo | tamže s „(platí do 30. 11. 2026)“; dátum nevymýšľaj |
| fakt o firme, marža, cieľ, rozpočet | príslušná sekcia `brief.md`, hodnota „z → na“ a od koho je |
| čokoľvek s dátumom do budúcnosti | `operations/terminy.csv` cez `terminy.py add` |
| hotová úloha | `terminy.py done --id … --note …` s výsledkom |
| navrhnutá bežná zmena v účte | fronta `pending_changes.py add` (len ju vloží, do účtu nič nezapíše) |
| čaká na klienta | `brief.md`, „Otvorené otázky na klienta“, a termín na pripomenutie |
| pravidlo pre všetkých klientov alebo tím | `CLAUDE.md` alebo playbook, vždy len po výslovnom súhlase |
| osobná preferencia používateľa | pamäť Clauda |

Osobné údaje (mená a kontakty zákazníkov klienta), heslá a prístupy nezapisuj nikam. Keď nový záznam odporuje staršiemu pravidlu
v briefe, ukáž oba a navrhni nahradenie, nie druhý záznam vedľa.

## 3. Návrh na výber

Jedna očíslovaná tabuľka, zoradená po klientoch; najprv to, čo by chýbalo najviac (zápis do účtu bez logu, rozhodnutie, termín):

| # | Klient | Čo (presné znenie záznamu) | Kam | Prečo |
|---|---|---|---|---|

- Najviac 15 riadkov; drobnosti vynechaj a povedz, koľko ich je.
- Pod tabuľkou zvlášť: čo čaká vo fronte na schválenie, termíny po lehote (uzavrieť, posunúť, alebo nechať) a otvorené otázky
  z rozhovoru, na ktoré používateľ neodpovedal.
- Opýtaj sa, ktoré čísla zapísať („všetko“, „1, 3, 5“, „všetko okrem 4“), a počkaj. Pred odpoveďou nič nezapisuj.
- Keď nič nechýba, povedz to jednou vetou a prejdi na krok 4. Záznamy nevyrábaj, aby tabuľka nebola prázdna.

## 4. Zápis a záver

1. Zapíš vybrané čísla presne v schválenom znení. Po úprave `CLAUDE.md` spusti `python3 scripts/sync_codex.py`.
2. Spusti `day_context.py` znova a povedz, čo ostalo otvorené.
3. Commit a push podľa `CLAUDE.md`, „Verzionovanie a záloha“. Súbory, ktoré s dnešnou prácou v tomto rozhovore nesúvisia
   (rozrobená práca inej session), vymenuj a opýtaj sa, skôr než ich pridáš.
4. Záver v troch riadkoch: koľko záznamov pribudlo a kam, čo čaká na používateľa, prvý termín zajtra.

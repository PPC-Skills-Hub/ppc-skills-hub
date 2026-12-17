---
name: zadanie
description: Pomôže spresniť nejasnú požiadavku na analýzu alebo audit účtu Google Ads skôr, než sa niečo spustí – zistí, čo sa dá, z briefu, logu a účtu, položí najviac 3–4 doplňujúce otázky s možnosťami (ktoré kampane, aké obdobie, na čo má výstup odpovedať, pre koho je) a zloží krátke zadanie s odporúčaným príkazom. Použi vždy, keď používateľ napíše „pomôž mi pripraviť zadanie“, „nie som si istý rozsahom“, „neviem, ako to zadať“, „chcem audit, ale neviem čoho“, „čo všetko by som mal pozrieť“, „/zadanie“, alebo keď požiada o audit, analýzu či kontrolu a z požiadavky nie je jasné, čoho sa má týkať a na čo má odpovedať. Použi aj pri širokej otázke bez smeru („ako zlepšiť výkonnosť kampaní“, „čo mám robiť s účtom“, „kde začať“, „pozri sa na účet“) a pri otázke nového používateľa „čo vieš“, „ako začať“, „s čím mi vieš pomôcť“. Nepoužívaj pri príkaze s menom klienta ani pri jasnej otázke na účet – tam sa rovno pracuje.
---

# Zadanie – spresnenie požiadavky pred prácou

Cieľ: z nejasnej požiadavky spraviť zadanie, ktoré sa dá vykonať jedným z našich príkazov, bez zbytočných otázok.
Skill sám nič neanalyzuje a v účte nič nemení. Končí zadaním a otázkou, či ho vykonať.

## Kedy áno a kedy nie

**Použi**, keď platí aspoň jedno:
- používateľ výslovne žiada pomoc so zadaním alebo s rozsahom, alebo napíše `/zadanie`;
- žiada „audit“, „analýzu“, „kontrolu“ alebo „pozri sa na…“ a chýba to, čo mení výsledok a nedá sa zistiť:
  na čo má výstup odpovedať, alebo čoho sa má týkať (keď je možností viac a líšia sa prácou aj výsledkom);
- požiadavku pokrývajú dva a viac príkazov s rôznym výsledkom a z textu sa nedá vybrať.

- otázka je široká a bez smeru („ako zlepšiť výkonnosť kampaní?“, „čo mám robiť s účtom?“, „kde začať?“) – postup
  je v časti „Široká otázka bez smeru“;
- nový používateľ sa pýta, čo nástroj vie alebo ako začať – časť „Čo vieš a ako začať“.

**Nepoužívaj**:
- pri príkaze s klientom (`/weekly-check svetloshop`) – spusti ho;
- pri jasnej otázke na účet („Prečo klesol ROAS v svetloshop?“) – odpovedz podľa CLAUDE.md, „Voľná otázka na účet“;
- keď chýba len klient – opýtaj sa jednou vetou na klienta a pokračuj, celý postup netreba;
- pri návrhu novej kampane – otázky kladie router `google-ads-campaign-planner` a `client-brief`.

Pri pochybnosti, či sa pýtať: ak by obe rozumné interpretácie viedli k tomu istému príkazu s predvolenými
hodnotami, nepýtaj sa, spusti ho a predvolené hodnoty uveď vo výstupe.

## Široká otázka bez smeru

Kto sa pýta „ako zlepšiť výkonnosť kampaní?“, zvyčajne návod nečítal a nevie, čo si má vybrať. Otázky o rozsahu
by mu nepomohli. **Neodpovedaj všeobecnými radami a nepýtaj sa, „na čo má výstup odpovedať“: zisti to z účtu
a ponúkni smery.**

1. **Klient.** Ak chýba, ponúkni na výber účty z `operations/daily-check-config.json` (názvy, nie ID); ak je
   sledovaný jediný, vezmi ho a povedz to. Iná otázka v tomto kroku nepadne.
2. **Rýchly prehľad, len čítanie:**
   - `brief.md`: cieľ účtu (ROAS, cena za konverziu, objem) a trvalé pravidlá. Bez briefu to povedz jednou vetou,
     pokračuj s tým, čo ukáže účet, a na konci ponúkni `client-brief`.
   - nálezy dennej kontroly za 7 dní (`clients/<klient>/reports/dailycheck/`), otvorené termíny
     (`scripts/terminy.py --client <klient>`), vrch logu a dátumy posledných reportov;
   - účet a bežiace kampane za 30 dní oproti predchádzajúcim 30: náklady, konverzie, hodnota, ROAS alebo cena
     za konverziu oproti cieľu, podiel zobrazení stratený na rozpočte. Posledné 3 dni ber ako nedobehnuté.
3. **Odpoveď:**
   - 3–5 viet, kde účet stojí oproti cieľu, s číslami a názvami kampaní;
   - **najviac tri smery zoradené podľa peňazí**, každý: čo ukazujú dáta (číslo), čo sa tým dá získať, ktorý
     príkaz to rozoberie a ako dlho to trvá. Smer bez opory v dátach neuvádzaj; akútny nález (meranie, zamietnuté
     produkty, nulová útrata) má prednosť pred optimalizáciou;
   - čo je už rozrobené (termín, nedávny report), aby sa neopakovalo;
   - na konci ponuka na výber: ktorý smer rozobrať ako prvý (možnosti na kliknutie, prvý odporúčaný).
4. Po výbere vykonaj príslušný príkaz podľa jeho playbooku. Ďalšie zadanie netreba; ak si používateľ vyberie
   všetky smery, postupuj podľa 4a (plán po krokoch).

Odborný pojem alebo skratku, ktorú používateľ sám nepoužil, pri prvom výskyte jednou vetou vysvetli.

## Čo vieš a ako začať

Na otázku typu „čo vieš?“, „ako začať?“, „s čím mi vieš pomôcť?“ odpovedz krátko, bez čítania účtov:
- jedna veta, čo nástroj je (analýza a návrhy pre účty Google Ads podľa uložených postupov; zmeny v účte až po
  schválení);
- štyri veci, ktoré môže hneď napísať: „Čo je nové?“ (ranný prehľad účtov), `/weekly-check <klient>` (týždenná
  kontrola), „Ako zlepšiť výkon v <klient>?“ (prehľad a smery), „Navrhni kampaň pre <klient> na …“;
- jedna veta, že z fotiek klienta vie zložiť aj bannery (`/bannery <klient>`) a šablóny si môže pozrieť
  v `operations/bannery/sablony.html` (otvoriť v prehliadači);
- odkaz na `navod-instalacia.md`, časť „8. Prvá práca“;
- ak napojenie ešte nebolo overené (chýbajú premenné `GOOGLE_ADS_*` alebo volanie API zlyhá na prihlásení),
  nevypisuj chybu skriptu: povedz, ktorý krok zriadenia chýba, a odkáž na `/pripojenie` a časti „3. Google Cloud
  projekt a prihlásenie“ a „5. Skúška pripojenia“ v `navod-instalacia.md`.

## Postup

### 1. Klient
Ak nie je v požiadavke, opýtaj sa naň ako na prvé a samostatne („Pre ktorého klienta?“). Bez klienta sa ostatné
nedá zistiť. Klient = priečinok v `clients/` alebo účet z `operations/daily-check-config.json`.

### 2. Zisti, čo sa zistiť dá (pred otázkami)
- `clients/<klient>/brief.md`: segment, cieľ, marža, trvalé pravidlá, štruktúra kampaní.
- Vrch `clients/<klient>/log.md` a `clients/<klient>/reports/`: čo sa na tému robilo naposledy a kedy. Ak tá istá
  analýza prebehla nedávno, povedz to a ponúkni nadviazať na ňu namiesto opakovania.
- Účet (len čítanie): bežiace kampane dotknutého typu s útratou za 30 dní
  (`campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'`), aby otázka „ktoré kampane“ mala
  konkrétne možnosti.
- `operations/terminy.csv`: otvorený termín k téme (napr. vyhodnotenie zmeny) je hotová odpoveď na „prečo teraz“.

Na to, čo je v briefe, logu alebo v účte, sa nepýtaj.

### 3. Otázky
- **Najviac 3–4 naraz, v jednej správe.** Ak je k dispozícii nástroj na otázky s možnosťami na kliknutie, použi
  ho; inak číslovaný zoznam s možnosťami a), b), c).
- **Každá otázka má možnosti a odporúčanú predvolenú** (prvá, označená „odporúčam“), s dôvodom z dát, ak ho máš
  (napr. „kampaň PMax svietidlá minula 62 % útraty PMax“).
- **Pýtaj sa len na to, čo zmení prácu alebo výstup.** Otázku, ktorej odpovede by viedli k tomu istému, vynechaj.
- **„Neviem“ je platná odpoveď:** použi predvolenú hodnotu a v zadaní ju označ.
- Druhé kolo otázok len vtedy, keď odpoveď otvorila niečo nové; tretie nie.

Spoločné otázky (vyber z nich, čo chýba):

| Otázka | Možnosti | Predvolené |
|---|---|---|
| **Čoho sa to týka?** | všetky kampane typu / vybrané (zoznam z účtu s útratou) / celý účet | všetky bežiace kampane typu |
| **Za aké obdobie?** | predvolené okno príkazu / dlhšie pri malom účte alebo sezóne / od konkrétnej zmeny či dátumu | okno príkazu (tabuľka nižšie) |
| **Na čo má výstup odpovedať?** | možnosti podľa príkazu (tabuľka nižšie) / pravidelná kontrola bez konkrétnej otázky | pravidelná kontrola |
| **Pre koho je výstup?** | pre špecialistu (interný report) / podklad pre klienta | interný report |
| **Len analýza, alebo aj návrh zmien?** | len analýza / analýza a návrh zmien na schválenie | analýza a návrh zmien (zmena až po schválení) |

Otázku na obdobie polož, len keď je dôvod odchýliť sa od predvoleného okna (malý účet, sezóna, nedávna zmena
merania alebo štruktúry v logu, používateľ spomenul dátum). Inak okno príkazu uveď v zadaní bez pýtania.

### 4. Otázky podľa témy

| Téma | Príkaz, okno | Na čo môže odpovedať (možnosti otázky „na čo má výstup odpovedať“) | Čo je mimo a kam s tým |
|---|---|---|---|
| Performance Max | `/pmax-asset-group-analyzer`, 30 dní | kam ide rozpočet (kanály, Shopping a remarketing zvlášť); výsledok bez brandu oproti cieľu; ktoré skupiny podkladov a podklady fungujú; signály a umiestnenia; ten istý produkt vo viacerých kampaniach | feed a zamietnutia → `/feed-audit`; prekryv so Searchom → `/search-structure`; cieľ a stratégia → `/bidding-strategy-selector` |
| Feed a Shopping | `/feed-audit`, 30 dní | zamietnuté produkty a stratené kliky; chýbajúce atribúty; slová z dopytov v titulkoch (`--titles`); overenie opravy (`--verify`) | test nových titulkov → `/shopping-ab-test`; delenie produktov → `/product-bucketing` |
| Search: odkiaľ ide dopyt | `/search-structure`, 90 dní | typy zhody a AI Max; koncentrácia dopytov; prekryv Search × Shopping × PMax | plytvanie v dopytoch → `/negative-keywords`; texty → `/rsa-review` |
| Dopyty a vylučujúce slová | `/negative-keywords`, 30 dní | drahé dopyty bez konverzie; opakujúce sa slová (n-gramy); konflikty existujúcich negatív | čo sa hľadá a v účte chýba → `/keyword-monitor` |
| Reklamné texty | `/rsa-review`, 90 dní | čo Google zobrazuje; ktoré texty vymeniť; skupiny posolstva a piny; zadanie pre nové texty | napísanie textov → `/ad-copy`; Quality Score → `scripts/quality_score.py` |
| Stratégia ponúk a rozpočet | `/bidding-strategy-selector` | rozpočet, cieľ, alebo nič; rozdelenie pevného mesačného rozpočtu; plán rastu z X na Y; strop CPC | čerpanie mesiaca → `scripts/budget_pacing.py`; čo nasledovalo po zmene → `scripts/change_impact.py` |
| Display, YouTube, Demand Gen | `/display-video-review`, 30 dní | umiestnenia na vylúčenie; miera zhliadnutia a formáty; únava kreatívy; zoznamy vylúčení | publiká a demografia → `/audience-review` |
| Publiká | `/audience-review`, 90 dní | remarketingové zoznamy a Customer Match; pozorovanie oproti cieleniu; vek a pohlavie | – |
| Lead gen | `/lead-review`, obdobie evidencie | cena kvalifikovaného dopytu a zákazky po kampaniach | potrebuje evidenciu dopytov od klienta; bez nej to povedz |
| Celý účet | `/ppc-audit` | stav merania, štruktúry, stratégií a hygieny; rýchle výhry; nástup na prevzatý účet | audit hlbšie analýzy len odporučí, nespúšťa |
| Týždeň | `/weekly-check` | čo sa zmenilo oproti minulému týždňu a čo urobiť | – |
| Trh a konkurencia | `/keyword-monitor`, `/auction-insights`, `/competitor-gap` | rastie trh, alebo klesá; kto je v aukcii; čo má konkurencia a my nie | `/auction-insights` potrebuje export z rozhrania; `/competitor-gap` je platený, len po potvrdení |
| Pokles alebo zlom výkonu | `scripts/performance_drivers.py`, `scripts/shift_suspects.py` | prečo klesol ROAS alebo kliky; kedy sa to zlomilo a čo tomu predchádzalo | toto je jasná otázka na účet, zvyčajne bez zadania |

Téma mimo tabuľky: použi spoločné otázky a tabuľku príkazov v `operations/playbooks/ppc-audit-skill.md`, krok 10.
Ak tému nepokrýva žiadny náš postup, povedz to jednou vetou a navrhni zadanie podľa vlastnej znalosti.

Keď „na čo má výstup odpovedať“ vyjde na dva príkazy, daj do zadania jeden hlavný a najviac jeden doplnkový,
v poradí, v akom sa majú vykonať.

### 4a. Používateľ vymenuje viac obáv
Keď odpoveď (voľným textom, v akomkoľvek jazyku) vymenuje tri a viac vecí, ktoré pokrývajú viac príkazov, nič
z nich nevyhadzuj do „mimo rozsahu“ a ďalšie kolo otázok nekladaj. Zlož zadanie ako **plán po krokoch**:
- Každú obavu priraď príkazu alebo jeho časti (tabuľka vyššie); obavy, ktoré zodpovie ten istý príkaz, spoj.
- Ku každej uveď, čo je k nej už rozrobené (log, reporty, otvorené termíny), aby sa práca
  z posledných týždňov neopakovala.
- Kroky zoraď podľa závislosti, najviac tri: najprv to, čo rozhoduje o peniazoch alebo o ďalších krokoch (rozpad
  útraty, stratégia ponúk), potom opravy platné pri každom výsledku (dopyty, titulky, texty), nakoniec to, čo má
  zmysel len podľa výsledku prvého kroku (napr. delenie katalógu), s podmienkou, kedy sa vykoná.
- Obavu, ktorú nepokrýva žiadny náš postup, uveď zvlášť s tým, ako by si ju riešil mimo postupov.
- Na konci sa opýtaj, či vykonať prvý krok. Ďalší krok navrhni až po jeho výsledku.

### 5. Zadanie
Vypíš ho do odpovede, súbor nezakladaj (uloží sa až report z vykonaného príkazu):

```
Zadanie: <jedna veta, čo sa má zistiť>
Klient: <klient>
Rozsah: <kampane alebo časť účtu>
Obdobie: <okno> <(predvolené), ak sa naň nepýtalo>
Otázky, na ktoré má výstup odpovedať:
  1. …
  2. …
Mimo rozsahu: <čo sa nerieši a ktorý príkaz to pokrýva>
Výstup: <interný report / podklad pre klienta>, <len analýza / aj návrh zmien>
Postup: <príkaz> [+ doplnkový príkaz]
Čo treba dodať: <export, evidencia, prístup; len ak niečo chýba>
```

Pri pláne po krokoch (4a) nahraď riadky „Otázky“ a „Postup“ tabuľkou
`Krok | Obavy, ktoré zodpovie | Príkaz | Čo je už rozrobené | Podmienka` a ostatné riadky ponechaj.

Pod zadanie jednou vetou: „Mám ho vykonať?“ Po súhlase postupuj podľa príkazu a jeho playbooku a zadanie
dodrž: rozober len to, čo je v rozsahu, a otázky zo zadania zodpovedaj v úvode reportu po jednej. Ak skript
príkazu nevie zúžiť rozsah (napr. na vybrané kampane), spusti ho na celý účet a vo výklade rozober vybrané;
čo zo zvyšku účtu stojí za pozornosť, uveď jednou vetou mimo rozsahu.

## Mantinely
- Len čítanie. Zmeny v účte až na základe výsledku analýzy a po schválení (CLAUDE.md, „Preferencie“).
- Platené služby (DataForSEO, Firecrawl) v zadaní uveď s cenou; spustia sa len po výslovnom potvrdení.
- Nepýtaj sa na rozpočet, cieľ ani maržu, ak sú v briefe. Ak v briefe chýbajú a analýza ich potrebuje, patrí to
  do „Čo treba dodať“.
- Zadanie je pomôcka, nie brána: keď používateľ povie „nechaj to, sprav celé“, spusti príkaz s predvolenými
  hodnotami.

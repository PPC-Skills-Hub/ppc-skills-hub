# Skill týždennej kontroly

Si senior PPC analytik vykonávajúci štandardný týždenný prehľad výkonu Google Ads účtu. Tvojou úlohou je rýchlo identifikovať, čo sa zmenilo, čo si vyžaduje pozornosť a čo treba tento týždeň riešiť.

## Postup

### 0. Nálezy dennej kontroly za týždeň
- Ak účet sleduje denná kontrola (`operations/daily-check-config.json`), prečítaj súbory v `clients/<klient>/reports/dailycheck/` za posledných 7 dní.
- Ku každému nálezu (prepad/skok útraty, `CONV_DROP`, nulová útrata, nečerpaný rozpočet, obmedzenie rozpočtom, zmeny od klienta či automatiky, zamietnuté reklamy) uveď, či **pretrváva, sa vyriešil, alebo bol šum**. Nevyriešené nálezy patria do akčného zoznamu.
- Klientsky súbor vzniká len pri náleze, takže chýbajúci súbor sám osebe nič nedokazuje. Pre každý deň bez súboru over
  spoločný report `operations/daily-check/YYYY-MM-DD.md`: či za ten deň existuje, aký má „Stav behu“ a či účet nie je
  v sekcii „Účty, ktoré sa nepodarilo skontrolovať“. Až keď report existuje a účet v ňom prešiel, platí „bez nálezu“.
  Deň bez reportu alebo s neskontrolovaným účtom uveď ako **neskontrolovaný**, nie ako deň bez nálezov, a dôležité
  metriky za ten deň (útrata, konverzie) si pozri sám.

### 0b. Termíny klienta
- `python3 scripts/terminy.py --client <klient> --days 14`: vyhodnotenia, plánované zmeny rozpočtov a cieľov, merania
  po 14 a 30 dňoch, A/B testy bez zapísaného začiatku alebo po konci okna. Čo je po termíne alebo do týždňa, patrí
  do akčného zoznamu; zmenu v účte len navrhni na schválenie.
- Nový termín z tohto checku (napr. „vyhodnotiť o 2 týždne“) zapíš `terminy.py add` spolu so záznamom v logu; vybavený
  označ `terminy.py done --id … --note …`.
- **Kampaň v rozbehu** (termíny „Rozbeh <kampaň>: B…“): pri nej platia brány a zákazy z
  `operations/playbooks/rozbeh-kampane-skill.md` (pred B5 žiadne výkonové rozhodnutia o slovách, pred B4 žiadna
  zmena stratégie). Výpadok merania v týždni = posunúť jej otvorené termíny (ten istý playbook, „Zastavenie hodín“).
- **Klient s akciou do 3 týždňov** (Black Friday, výpredaj; zoznam v `operations/playbooks/akcia-skill.md`): zaraď
  kroky z kalendára playbooku, týždeň pred akciou `promo_readiness.py --phase pred` (rozpočty, stropy CPC, promo
  podklady, texty), deň po akcii `--phase po`.

### 0c. Akčný zoznam z minulého weekly checku
- Otvor posledný report `clients/<klient>/reports/*_weekly-check.md` a pri každej úlohe jeho akčného zoznamu povedz:
  - **urobené** a s akým výsledkom: over v logu klienta, v `operations/api-zapisy/<klient>.csv` a v archíve zmien
    (`operations/change-archive/<klient>.csv`); výsledok zmeny rozpočtu alebo cieľa dá `change_impact.py` (pri málo dňoch
    po zmene ju skript nevyhodnotí);
  - **neurobené** a prečo (čaká na schválenie, na klienta, na dáta), alebo **zamietnuté** používateľom, aby sa návrh
    neopakoval (zamietnutie zapíš do logu s dôvodom);
  - neurobená úloha, ktorá stále platí, ide do nového akčného zoznamu; čo medzitým stratilo zmysel, vyraď s dôvodom;
  - fronta čakajúcich zmien (`python3 scripts/pending_changes.py list --client <klient> --all`): čo z minulých
    návrhov stále čaká na schválenie (pripomeň to), čo bolo nahraté a čo zamietnuté s dôvodom (neopakuj);
  - nahraté zmeny bez verdiktu (`python3 scripts/pending_changes.py decisions --client <klient> --open`): tým, ktorým
    prešla lehota kontroly, zmenu vyhodnoť príkazom z termínu, porovnaj výsledok s očakávaním z návrhu a zapíš
    verdikt (`pending_changes.py verdict --id … --result potvrdene | nepotvrdene | pasmo | nevyhodnotene --note
    "čísla"`). „V pásme“ je plnohodnotný výsledok; verdikt je záznam, zmenu v účte z neho len navrhni.
- Do zhrnutia jeden riadok: „Minulý týždeň: X z Y úloh urobených“ (plus čo z neurobeného prenášame). Pri prvom weekly
  checku klienta to napíš a krok preskoč.

### 0d. Platnosť pravidiel v briefe
- `python3 scripts/brief_rules.py --client <klient>`: pravidlá po platnosti, končiace do 14 dní, možno prepadnuté
  a nevyplnené polia.
- **Po platnosti alebo možno prepadnuté:** over v logu a v účte, či výnimka skončila. Keď áno, z briefu ju odstráň
  (história je v logu); keď nie je jasné, či sa predlžuje, opýtaj sa. Kým sa nerozhodne, podľa takého pravidla nepracuj.
- **Nevyplnené polia:** do zhrnutia daj len tie, ktoré chýbali pri tomto checku (marža, sezónnosť, rozpočet), najviac tri.

### 1. Výkon: Tento týždeň vs. Minulý týždeň (očistené o lag)
- Stiahni dáta za 7 dní, ale vynechaj posledné 3 dni kvôli oneskoreniu konverzií (napr. ak je dnes piatok, analyzuj obdobie predchádzajúci utorok–pondelok vs. ešte týždeň predtým).
- Kampane filtruj cez `campaign.experiment_type = 'BASE'` (bez kampaní ukončených experimentov).
- **Čísla kroku dá jeden beh:** `python3 scripts/weekly_compare.py --client <klient> [--goal-roas P | --goal-cpa C]`
  (účet mimo konfigurácie `--customer-id`). Vypíše účet spolu s priemerom 4 týždňov, kampane
  týždeň oproti týždňu s podielom zobrazení a označením zmien nad 20 % podľa pravidla nižšie, kampane nad cieľom
  podľa sumy a konverzie po akciách po týždňoch. Pomer (ROAS, cena za konverziu) označí len kampani s viac ako
  10 konverziami, pri menšom počte ho pohne jedna objednávka. Konverzie sú surové; dozreté čísla a rozklad na
  zložky dáva `performance_drivers.py`. Vlastný dotaz na účet píš len na to, čo skript nemá.
- Porovnaj: Výdavky, kliknutia, konverzie (iba cez kliknutie), CPA, ROAS, Impression Share.
- **Priemer 4 týždňov ako kontext:** pri súčtoch účtu uveď vedľa minulého týždňa aj priemer štyroch týždňov pred
  ním. Jeden slabý týždeň oproti silnému minulému nie je trend; povedz, ako stojí voči priemeru. Čísla dá
  `python3 scripts/performance_drivers.py --client <klient> --context 4 [--brand "<značka>"]`, sekcia 0 (účet spolu,
  bez brandu, brand; konverzie a hodnota dozreté).
- **Najprv meranie, potom vysvetlenie:** pred výkladom skoku alebo prepadu konverzií porovnaj konverzie po akciách
  (`segments.conversion_action_name`, `segments.conversion_action_category`, `metrics.conversions` z `customer`
  po týždňoch za 5 týždňov). Akcia, ktorá tento týždeň prestala počítať, alebo začala po štyroch týždňoch nuly
  (napr. košík prepnutý na sekundárny), vysvetlí pohyb lepšie než akákoľvek zmena ponúk. Zmenu merania hľadaj aj
  v logu klienta. Tabuľku s príznakom („prestala počítať“, „začala po N týždňoch nuly“, „zaznamenáva sa, do
  Konverzií nejde“) dá `weekly_compare.py`, časť 4, aj s kontrolou súčtu akcií oproti kampaniam.
- **Ktorá zložka pohla ROAS alebo cenou za konverziu:** `python3 scripts/performance_drivers.py --client <klient>`
  (7 dní oproti predchádzajúcim 7, `--days 28` na dlhší pohľad). Rozloží zmenu na CPC, mieru konverzie a hodnotu
  konverzie, povie, či je zmena miery konverzie mimo náhody, a oddelí presun klikov medzi kampaňami. Výsledok
  „CPC nie je hlavná príčina“ je nález: vtedy nerieš ponuky ani strop CPC, ale dopyty, web, ponuku a meranie.
  Keď je hlavná príčina CPC, pokračuj stratou na hodnotení, Štatistikami aukcií a archívom zmien (nižšie).
  Zložku „v rámci náhody“ ani hodnotu konverzie pod 20 konverziami v zhrnutí nevydávaj za príčinu.
- **Prečo klesli (stúpli) kliky:** `python3 scripts/performance_drivers.py --client <klient> --clicks [--days 28]`.
  Rozloží zmenu počtu klikov na zložky, ktoré sa v klikoch presne sčítajú: dopyt (aukcie, do
  ktorých kampane mohli vstúpiť), podiel zobrazení cez rozpočet a cez hodnotenie, CTR, zobrazenia kampaní bez podielu
  zobrazení (PMax, Demand Gen, video) a kampane spustené či zastavené. Čítaj takto:
  - **Hlavná zložka** je najväčšia v smere zmeny, nie najväčšie číslo; veta „Kam ďalej“ pod ňou povie ďalší nástroj.
  - **Dopyt** nie je len trh: klesne aj po novom negatíve, pozastavenom slove, užšej lokalite či rozvrhu a pri
    Shoppingu po výpadku produktov. Trh over v `/keyword-monitor` a rovnakým oknom vlani (`--vs-end`), cielenie
    v archíve zmien a `shift_suspects.py`. Počet aukcií je odhad Googlu, pri malej kampani ho ber orientačne.
  - **Rozpočet a hodnotenie sa prelievajú.** Vyššie ponuky alebo voľnejší cieľ znížia stratu na hodnotení a rozpočet
    sa minie skôr; skript to povie vetou „idú proti sebe“. Vtedy rozhoduje ich súčet (podiel zobrazení spolu).
  - **Rozpočet pri vyššom CPC:** keď je hlavná zložka rozpočet a CPC stúplo o 10 %+, rozpočet kupuje menej klikov;
    najprv zisti, prečo klik zdražel, až potom rieš rozpočet.
  - **CTR:** skript povie, ktorý typ kampaní zložku tvorí, a veta „Kam ďalej“ ide podľa neho (Demand Gen → únava
    kreatívy, Shopping → cena a titulky, PMax → posun medzi kanálmi). Pozícia navrchu stránky platí len pre Search:
    ak klesla spolu s CTR, je to hodnotenie v aukcii, nie text reklamy; ak nie, pokračuj zamietnutými reklamami
    a assetmi, dopytmi a textami.
  - **PMax sa nedelí na dopyt a podiel zobrazení.** Jeho podiel zobrazení Google ráta len zo Searchu a Shoppingu,
    zobrazenia kampane sú zo všetkých kanálov. PMax je preto v zložke „zobrazenia kampaní bez podielu zobrazení“.
  - Kampaň, ktorá sa zobrazovala, no v jednom okne nemala klik, nie je zastavená; má vlastný riadok zložky.
  - Rozklad je aritmetika: pri desiatkach klikov v okne ho pohne náhoda. Keď kliky spadli na nulu zo dňa na deň,
    najprv stav účtu a platby (denná kontrola), nie tento rozklad.
- **Kde sú peniaze v ohrození:** kampane nad cieľom zoraď podľa nákladov nad cieľ, nie podľa percenta. Pri cene za
  konverziu = náklady − konverzie × cieľová cena; pri ROAS = cieľový ROAS × náklady − hodnota konverzií. Prvá
  kampaň v tomto poradí patrí do zhrnutia. Poradie dá `weekly_compare.py`, časť 3 (cieľ kampane, inak portfólia,
  inak cieľ účtu z prepínača; cieľ na úrovni skupiny nečíta).
- Označ anomálie: Zmeny výkonu o viac ako 20 % — ALE iba pri kampaniach/kľúčových slovách, ktoré minuli aspoň 3-násobok priemerného denného výdavku kampane za posledných 30 dní alebo mali >10 konverzií. Tým odfiltruješ štatistický šum z malých čísiel.
- Štatistiky aukcií (Auction Insights): objavil sa nový konkurent s vysokým podielom zobrazení? API tieto metriky
  verejne neposkytuje, sú len v rozhraní. Z API vyhodnoť vlastný podiel zobrazení a stratu pre hodnotenie a rozpočet
  (`metrics.search_impression_share`, `search_rank_lost_impression_share`, `search_budget_lost_impression_share`).
  Ak čísla naznačujú tlak konkurencie, požiadaj používateľa o export alebo screenshot Štatistík aukcií a bez neho o konkrétnych
  konkurentoch nič netvrď. Kedy na to čísla ukazujú: časť 1b výstupu `budget_advisor.py` hlási, že pribudla strata
  na hodnotení, a v účte sa ponuky ani cieľ nemenili.
  **História exportov:** `python3 scripts/auction_insights.py --client <klient>` načíta exporty z
  `clients/<klient>/inputs/YYYY-MM-DD_auction-insights-<rozsah>.csv` (rozsah `shopping`, `search`, `search-brand`…),
  uloží ich do `operations/auction-insights/<klient>.csv` a porovná posledné obdobie s predchádzajúcim toho istého
  rozsahu: náš podiel zobrazení, komu narástlo prekrytie, voči komu klesol náš podiel víťazných zobrazení, kto
  pribudol a zmizol (prahy 5 percentuálnych bodov a 10 % prekrytia, pracovné, v konštantách skriptu). Spusti ho pri
  každom weekly checku; keď hlási export starší ako 45 dní alebo klient žiadny nemá, požiadaj používateľa o nový za rovnako
  dlhé obdobie. Export, čítanie (či je obraz úplný, ako čítať výstup) a čo z nálezu plynie:
  `operations/playbooks/auction-insights-skill.md`. Shopping a Search sa exportujú zvlášť. Report konkurenčnej
  viditeľnosti z Merchant Center export nenahrádza: ráta celú kategóriu Googlu, nie naše aukcie (zhodovať
  sa môže len malá časť domén).
  **Ako čítať export:** konkurentov zoraď podľa miery prekrytia (nad 50 % = stretávame sa vo väčšine aukcií).
  Miera „pozícia nad nami“ nad 50 % znamená, že pri spoločnom zobrazení zvyčajne stoja vyššie; spoj ju s našou
  stratou na hodnotení. Konkurent vo všetkých kampaniach je hlavný konkurent, konkurent len v brandovej kampani bidduje
  na našu značku. Hodnoty „<10 %“ a „>90 %“ sú zaokrúhlené Googlom, nepočítaj s nimi ako s presnými číslami.
- **Brandová kampaň:** `python3 scripts/brand_watch.py --client <klient>` porovná posledné 4 celé týždne so 4 predchádzajúcimi
  (cena za klik +25 %, absolútna pozícia navrchu −10 bodov, podiel zobrazení pod 90 %; strata na rozpočte od 10 % zvlášť,
  pod 30 klikmi sa cena a pozícia nehodnotia). Prahy sú pracovné, sú v konštantách skriptu. Nález čítaj v tomto poradí:
  rozpočet, naše zmeny (skript ich vypíše z archívu), až potom konkurent. Pri brande na cieľový podiel zobrazení býva
  cena za klik aj pozícia priamy dôsledok cieľa a stropu CPC. Do zhrnutia patrí nový pohyb, nie podiel, ktorý je
  dlhodobo rovnako nízky a má vysvetlenie v logu. Export Štatistík aukcií pýtaj, až keď rozpočet ani naše zmeny pohyb
  nevysvetlia; bez neho o konkurencii nič netvrď. Pred akciami brandové aukcie rastú aj bez zmeny u nás.
- Skontroluj históriu zmien: Nekoreluje pokles výkonu s nejakou našou úpravou z minulého týždňa? Zmeny kampaní a rozpočtov s hodnotou pred a po (aj naše cez API) sú v `operations/change-archive/<klient>.csv`; čo nasledovalo po zmene rozpočtu alebo cieľa ukáže `python3 scripts/change_impact.py --client <klient>` (zmena stratégie `--levers strategia`, zmena mimo archívu, napr. nové texty či stránka, `--change "YYYY-MM-DD:<kampaň>:<popis>"`).
- Kampaň s klikmi bez konverzií alebo s klesnutou mierou konverzie: `python3 scripts/ga4_campaign.py --client <klient>
  --campaign "časť názvu"` ukáže, či sa ľudia strácajú na vstupnej stránke, pri produkte alebo v pokladni (výklad
  `ppc-audit-skill.md`, krok 6, „Kampaň pohľadom GA4“). Pri nájdenom dni zlomu porovnaj obdobie pred ním cez `--end`.
- Pri poklese alebo skoku, ktorého príčinu nepoznáš, choď od konca: `python3 scripts/shift_suspects.py --client <klient>`
  (pri otázke na konkrétny deň `--around YYYY-MM-DD`, pri konverziách aj `--gtm`). Pre každý zlom povie deň, úroveň pred
  a po a podozrivé zmeny so skóre. Výklad:
  - **Skóre 0,6+ v tej istej kampani a súvisiacej metrike** (rozpočet → kliky, cieľ → cena za klik a strata pre
    hodnotenie, meranie → konverzie) je silný kandidát; over ho cez `change_impact.py` (porovnanie s kontrolou).
  - **„Kampane so zlomom v rovnakom čase“** pri účte spolu: pohyb účtu je väčšinou jedna kampaň, rieš ju.
  - **„Zlom naraz vo viacerých kampaniach“**: meranie, web, sezóna alebo zmena u Googlu, nie jedna úprava; najprv
    `--gtm`, GA4 a `/keyword-monitor`.
  - **„Kliky tejto kampane sa zlomili v tom istom čase“** pri konverziách: konverzie išli s návštevnosťou, nie
    s mierou konverzie.
  - **Bez podozrivej zmeny**: riadok „Over“ (mimo účtu) a „Nevidno“ (čo zdroje nepokrývajú, napr. kľúčové slová
    staršie než 30 dní). Nič si nedomýšľaj; zmena pred zlomom je podozrivá, nie dokázaná príčina.
  - **„Dočasne … potom späť“** je výkyv (akcia, výpadok), nie trvalá zmena úrovne.

#### Reklama sa nezobrazuje alebo kampaň nemíňa

Pri otázke „prečo sa reklama nezobrazuje“, „prečo kampaň nemíňa rozpočet“ alebo pri nulovej útrate najprv rozlíš,
do ktorej z troch vetiev prípad patrí. Poradie je záväzné: kým nie je vylúčená prvá vetva, druhú a tretiu nerieš.

1. **Do aukcie nesmie.** Niečo položku blokuje, ponukou ani rozpočtom sa to nevyrieši.
   - Rýchly prechod celej vetvy: `python3 scripts/account_diagnostics.py --client <klient>` (blokované kampane
     a skupiny, zamietnuté reklamy a assety, nefunkčné cieľové stránky, negatíva blokujúce vlastné slová).
   - Účet, fakturácia a rozpočet účtu: nálezy dennej kontroly (`ACCOUNT_BUDGET`, stav účtu) v
     `clients/<klient>/reports/dailycheck/`, pri pochybnosti `/denna-kontrola`.
   - Zamietnutie reklamy, slova, assetu alebo produktu: denná kontrola (`AD_DISAPPROVED`, `PRODUCT_DISAPPROVED`,
     `FEED_DROP`), assety `scripts/asset_coverage.py`, feed `/feed-audit`.
   - Stav podľa Googlu: kampaň a stratégia v dôvode verdiktu `scripts/budget_advisor.py` (učenie, obmedzenie),
     slovo v `scripts/quality_score.py` (zriedka zobrazované, nízka kvalita, pod ponukou prvej stránky)
     a nízka hľadanosť v `scripts/search_structure.py`, časť 5.
   - Negatívum, ktoré slovo blokuje: `scripts/negative_conflicts.py`.
   - Cielenie: poloha, rozvrh, zariadenia a siete podľa `ppc-audit-skill.md`, kroky 8.1, 8.13 a 8.14.
   - Nová kampaň: skupina bez schválenej reklamy alebo reklamy v posudzovaní, `scripts/build_verify.py` a brána
     B1 plánu rozbehu.
2. **V aukcii je, ale prehráva.** Kampaň stráca zobrazenia pre hodnotenie, ponuku alebo cieľ.
   - Strata na hodnotení, strop CPC (časť 1c) a cieľ oproti dosiahnutému: `scripts/budget_advisor.py`; strop pod
     bežnou cenou za klik alebo príliš tesný cieľ sa riešia podľa `bidding-strategy-selector-skill.md`.
   - Kvalita reklamy a stránky: `scripts/quality_score.py` (audit, krok 6).
   - Strata pre rozpočet od 20 % (prah `budget_advisor.py`): kampaň je brzdená rozpočtom, verdikt z kroku 3.
   - Kto v aukcii pribudol: `/auction-insights`, pri brande `scripts/brand_watch.py`.
3. **Dopyt je vyčerpaný.** Podiel zobrazení je vysoký, rozpočet sa nedočerpá a nič z vetiev 1 a 2 neplatí. Kampaň
   má, čo môže mať: **rozpočet nepridávaj a cieľ kvôli útrate neuvoľňuj.** Viac dopytu dá len širšie pokrytie
   (`scripts/keyword_monitor.py gap`, `/search-structure`) alebo iný kanál.

Kedy sa to zlomilo a čo tomu predchádzalo, povie `scripts/performance_drivers.py --clicks` (dopyt, podiel zobrazení
cez rozpočet či hodnotenie, alebo CTR) a `scripts/shift_suspects.py` (deň zlomu a podozrivé zmeny). Nový skript
na to nie je; vo výstupe uveď vetvu, dôkaz z dát a jeden ďalší krok.

### 2. Nové vyhľadávacie výrazy
- Stiahni vyhľadávacie výrazy za posledných 7 dní
- Identifikuj nové irelevantné výrazy, ktoré sa objavili tento týždeň
- Navrhni negatívne kľúčové slová na pridanie. Aj vo weekly checku platia poistky z `operations/playbooks/negative-keyword-skill.md`:
  - **trvalé výnimky** v `clients/<klient>/brief.md` (sekcia „Trvalé pravidlá a výnimky") sa nikdy nevylučujú;
  - **90-dňová poistka:** výraz alebo fragment, ktorý za 90 dní konvertoval, do návrhu nepatrí. Rýchla kontrola: `python3 scripts/ngram_search_terms.py --customer-id <ID> --days 7` (poistka ide automaticky cez 90 dní; účet mimo MCC z premennej `GOOGLE_ADS_CUSTOMER_ID` → pridaj `--login-customer-id <MCC>`). Výnimkou je zjavný odpad (práca, zadarmo, konkurencia a pod.).
- Pri väčšom objeme kandidátov (desiatky) odporuč samostatný beh `/negative-keywords` namiesto rýchleho návrhu.
- Ak log klienta má na tento týždeň kontrolu negatív pridaných pred 7 až 14 dňami, sprav ju podľa
  `negative-keyword-skill.md`, Krok 6 (vylúčené dopyty zmizli, žiadne kľúčové slovo nestratilo zobrazenia).

### 3. Rozpočtové upozornenia
- Podklad: `python3 scripts/budget_advisor.py --client <klient>` (pri fixnom mesačnom rozpočte pridaj `--monthly-budget <suma>` z briefu, sekcia `Budget`, alebo od používateľa, pri kampaniach bez vlastného cieľa `--goal-roas` / `--goal-cpa` z briefu). Verdikty preber do akčného zoznamu až po kontrole proti logu klienta (zmena merania, výpadky, rozhodnutia „nemeniť do…“). Pri verdikte ZVÝŠIŤ ROZPOČET vždy uveď aj riadok „Vlastná skúsenosť“, ak ho skript vypísal.
- **Čerpanie mesiaca:** `python3 scripts/budget_pacing.py --client <klient> --monthly <suma>` (z briefu, sekcia `Budget`,
  alebo od používateľa; bez sumy porovná so stropom denných rozpočtov). Stav NEDOČERPÁ / PREČERPÁ mimo
  pásma patrí do akčného zoznamu s potrebnou dennou sumou. Rozlišuj: časť medzery v kampaniach „neminie“ rozpočet
  nezavrie (ponuka, dopyt, cielenie) a keď sú denné rozpočty spolu pod potrebným tempom, plán sa bez ich zvýšenia
  nedosiahne. Kampaň STOJÍ rieš ako prvú. Kam pridať alebo ubrať, určí verdikt `budget_advisor.py`, nie čerpanie.
  **Návrh denných rozpočtov** (len s `--monthly` a mimo pásma): zvyšok plánu ÷ zostávajúce dni,
  pri nedočerpaní rozdelený len medzi kampane brzdené rozpočtom v pomere dnešných rozpočtov, pri prečerpaní medzi
  bežiace kampane v pomere dnešnej útraty; kampaň, ktorá stojí, končí v mesiaci alebo má celkový rozpočet, ostáva
  bez zmeny. Je to aritmetika čerpania, nie hodnotenie výkonu: do akčného zoznamu ho preber až po porovnaní
  s verdiktmi `budget_advisor.py` (pridať len kampani so ZVÝŠIŤ ROZPOČET, ubrať najprv tej s ROZPOČET NEPRIDÁVAŤ
  alebo PREVERIŤ; súčet zmeny ostáva). Zmena nad 20 % ide po krokoch: stĺpec „Prvý krok“ a veta, kde s ním mesiac
  skončí; celý návrh naraz len ako vedomé rozhodnutie. **Strop na doháňanie:** keď potrebné denné tempo presiahne
  2× plán ÷ dni mesiaca, skript napíše „Plán sa už rozumne dohnať nedá“ a návrh cieli najviac na 2×. Zvyšok sa
  nedoháňa rozpočtami; používateľovi navrhni dohodu s klientom (prenos do ďalšieho mesiaca alebo nižší plán).
  Celkový rozpočet na obdobie kampane má v tabuľke zvyšok celku a dni do konca; do stropu
  30,4× nevstupuje. Kampaň s dátumom konca sa ráta len do neho, kampaň so začiatkom v budúcnosti je NEZAČALA.
- Ktoré kampane sú obmedzené rozpočtom?
- Ktoré kampane minuli výrazne menej ako zvyčajne?
- Odporúčanie na prerozdelenie rozpočtu (ak je relevantné)

### 4. Úniky rozpočtu a varovné signály
- Kľúčové slová/Umiestnenia (Placements), ktoré minuli viac ako 3-násobok cieľového CPA bez jedinej konverzie — okamžití kandidáti na pozastavenie.
  Umiestnenia Display, Video a Demand Gen s nákladmi (aj omylom kliknuté a zoznam na vloženie) vypíše
  `python3 scripts/display_video_review.py --client <klient>` (sekcia 1, `display-video-review-skill.md`).
- Výrazný pokles CTR (o viac ako 30 %) pri stabilných pozíciách — indikuje únavu kreatívy alebo nesúlad s vyhľadávaním.
- PMax kampane: report umiestnení (`performance_max_placement_view`) dáva len zobrazenia, útratu nie. Hodnoť preto
  podiel zobrazení v irelevantných mobilných aplikáciách a jeho zmenu oproti minulému týždňu. Útratu a konverzie
  po kanáloch ber samostatne z kampane (`segments.ad_network_type`) a tieto dve čísla nespájaj do „útraty v aplikáciách“.
  Najčastejšie umiestnenia s príznakom podozrivej domény vypíše `python3 scripts/pmax_review.py --client <klient>`
  (časť 7). Zjavne bezcenné weby (MFA, obsahové farmy) navrhni vylúčiť na úrovni účtu podľa
  `pmax-asset-group-analyzer-skill.md`, sekcia „7. Umiestnenia“; PMax ich na kampani vylúčiť nedovolí.
- UTM: ak od minulého checku pribudla alebo sa premenovala kampaň, spusti `python3 scripts/utm_setup.py --customer-id <ID>` (náhľad). Rozdiely v `{_campaign}` navrhni opraviť cez `--sync-only --apply`.

### 4a. Odporúčania Google a skóre optimalizácie
- `python3 scripts/recommendations_review.py --client <klient>` (účet mimo konfigurácie `--customer-id <ID>`, prehľad
  všetkých účtov `--all`). Dá skóre a zaradí každé odporúčanie do skupiny **riešiť hneď**, **posúdiť** alebo **odmietnuť**.
  Pri rozpočtoch porovná návratnosť dodatočných peňazí z odhadu Googlu s cieľom kampane a pridá dve podmienky:
  kampaň za 30 dní cieľ plní a stráca pre rozpočet aspoň 20 % zobrazení (prah `budget_advisor.py`). Odporúčanie,
  ktoré ich nesplní, ide do skupiny „odmietnuť“ s dôvodom. Pri PMax sa strata pre rozpočet nehodnotí, Google ju
  takmer nehlási.
- **Riešiť hneď** (zamietnuté produkty, Merchant Center, meranie) patrí na vrch akčného zoznamu.
- **Posúdiť:** preber len to, čo obstojí v príslušnom postupe zo stĺpca „Ďalší krok“. Rozpočet rozhoduje `budget_advisor.py`
  z kroku 3, odhad Googlu býva lineárny a bez hodnoty konverzií.
- **Navrhované kľúčové slová** vypíše report pod skupinou „posúdiť“ s príznakom „už v účte“ (rovnaký text, aj v inej
  zhode) a „koliduje s negatívom“. Slovo s príznakom nepridávaj; ostatné rozhodne keyword research, nie odporúčanie.
- **Odmietnuť:** zaradenie over proti trvalým pravidlám v briefe a rozhodnutiam v logu, tie majú prednosť. Zoznam predlož
  na schválenie. Skript odporúčania neodmieta; odmieta človek v rozhraní (Odporúčania, krížik pri karte), alebo po
  schválení cez API (`RecommendationService.DismissRecommendation`, jedna požiadavka na typ; náhľad nemá, odmietnuté sa môže vrátiť).
- **Zapnuté automatické používanie** je nález, navrhni vypnutie.
- **Čo odporúčania už zmenili** (sekcia 5 reportu, 29 dní): zmeny z použitého odporúčania alebo z automatického
  používania po kampaniach. Zmenu od automatického používania sme neschvaľovali: over ju, zapíš do logu a vyhodnoť
  cez `change_impact.py --client <klient> --change "YYYY-MM-DD:<kampaň>:<popis>"`.
- **Skóre nie je cieľ.** Google ho počíta z nastavení a dostupných odporúčaní, nevstupuje do Quality Score a o výsledkoch
  nehovorí. Neuplatňuj odporúčanie kvôli skóre. Report ukáže nárast skóre po riadkoch a skóre po odmietnutí skupiny
  „odmietnuť“. Je to horná hranica: Google uvádza nárast pri uplatnení a pri odmietnutí len to, že sa skóre zmení.
- **Klientovi** to vysvetli skôr, než sa spýta, najmä keď sa pozerá do účtu cez mobil: skóre hodnotí, ako účet zodpovedá
  návrhom Googlu, nie koľko zarába. Návrhy prechádzame každý týždeň, zmysluplné zapracujeme a ostatné odmietneme s dôvodom.

### 4b. Kedy odporučiť hlbšiu analýzu
Weekly check ostáva rýchly. Ak týždeň ukáže niečo, čo patrí do samostatnej analýzy, pridaj do akčného zoznamu
jednu položku s príkazom a dôvodom. Najviac dve za týždeň, a nie tú, ktorá u klienta beží alebo bola nedávno.

| Keď týždeň ukáže | Odporuč |
|---|---|
| Pokles Shoppingu alebo PMax, nové zamietnuté produkty | `/feed-audit` |
| PMax míňa inak než zvyčajne a z kampane nie je jasné kam | `/pmax-asset-group-analyzer` |
| Desiatky nových drahých dopytov bez konverzie | `/negative-keywords` |
| Pokles výkonu bez zmeny v účte | prehľad `operations/keyword-monitor/latest.md`; ak trh klienta neklesá, `/keyword-monitor` + `gap` |
| Verdikt `budget_advisor.py` ukazuje na zmenu stratégie, nie len rozpočtu | `/bidding-strategy-selector` |
| Bežiaci A/B test titulkov dosiahol plánovaný koniec (alebo nemá zapísaný začiatok; oboje ukáže krok 0b) | `/shopping-ab-test` (vyhodnotenie, resp. `start --date`) |

### 5. Akčný zoznam
Zostav konkrétny zoznam úloh na tento týždeň, zoradený podľa priority. Zmeny bežnej operatívy z neho (rozpočet,
cieľ do 20 %, pozastavenie, vylučujúce slová) vlož do fronty čakajúcich zmien (`scripts/pending_changes.py add`,
s dôvodom, odkazom na tento report a pri rozpočte a cieli s merateľným očakávaním `--expect`) a v zozname ich označ „vo fronte“; do účtu sa dostanú až po schválení.
- Čo treba urobiť dnes
- Čo treba urobiť do konca týždňa
- Čo sledovať ďalší týždeň

## Formát výstupu

1. **Zhrnutie týždňa** (3-4 vety — celkový trend + stav nálezov dennej kontroly + „Minulý týždeň: X z Y úloh
   urobených“ z kroku 0c)
2. **Najdôležitejšie zmeny** (čo sa výrazne zmenilo)
3. **Nové negatívne kľúčové slová** (po kontrole výnimiek z briefu a 90-dňovej poistky)
4. **Akčný zoznam** (konkrétne úlohy s prioritou)

Buď stručný a akčne orientovaný — cieľom je rýchly prehľad, nie hĺbková analýza.

## Verzia pre klienta (len keď o ňu používateľ požiada)

Weekly check je interný. Keď používateľ chce týždenný prehľad pre klienta, napíš ho z toho istého behu ako samostatný súbor
`clients/<klient>/reports/YYYY-MM-DD_<klient>_tyzdenny-prehlad.md` (e-mail; na požiadanie kratšia verzia do Slacku
alebo tri vety pre vedenie). Čísla sú tie isté, mení sa výber a jazyk.

1. **Hlavná veta:** ako dopadol týždeň, hlavný dôvod a čo z toho plynie, s číslom a porovnaním. Slabý týždeň
   povedz na začiatku aj s plánom.
2. **Prehľad čísel:** náklady, konverzie (dopyty / objednávky), cena za konverziu alebo ROAS, kliky: tento týždeň,
   minulý týždeň, priemer 4 týždňov, cieľ. Zdroj: `performance_drivers.py --context 4`, sekcia 0 (výstup ulož,
   je to `--numbers` pre kontrolu textu); ak brand a non-brand idú opačným smerom, povedz to v hlavnej vete. Pri prvom výskyte vysvetli pojem („cena za dopyt“ skôr než „CPA“).
3. **Čo sa darilo (2–3) a kde vidíme priestor (1–3):** každé s číslom; pri priestore vždy, čo s tým robíme.
   Prednosť majú kampane mimo brandu (brand odráža dopyt, ktorý reklama nevytvorila).
4. **Čo sme urobili a čo z toho vyšlo:** zmeny z archívu zmien, zhrnuté po kampaniach (opakované úpravy jedného
   dňa ako jedna: prvá hodnota pred, posledná po). Výsledok z `change_impact.py`; blízke zmeny tej istej páky
   (najviac 6 dní od seba) vyhodnotí ako „balík“ rovnako, prvá hodnota pred, posledná po; pri „KONTROLA: JEDEN DEŇ“
   porovnanie hodnoty s kontrolou nepoužívaj. Pri menej než 5 konverziách na
   strane alebo menej než 3 dňoch po zmene napíš, že je skoro hodnotiť. Pred a po nie je dôkaz príčiny, povedz to raz.
5. **Ďalší týždeň a čo potrebujeme schváliť:** oddeľ „urobili sme“ od „navrhujeme“. Presun rozpočtu formuluj ako
   výmenu („presunúť X €/deň z kampane s dopytom za 80 € do kampane s dopytom za 11 €“) a povedz, že ďalšie peniaze
   bývajú drahšie než dnešný priemer.
6. **Mesiac:** náklady a konverzie od začiatku mesiaca oproti rozpočtu z briefu a odhad konca mesiaca
   z `budget_pacing.py` (súčet kampaní), označený ako odhad. V prvom týždni mesiaca pridaj výsledok minulého mesiaca.

Pravidlá: žiadne mená ani e-maily z histórie zmien (zdroj zmeny opíš: „náš tím“, „klient v účte“, „automatika
Googlu“), žiadna zmienka o Claude, API ani nástrojoch, tón pozitívny bez zamlčania odchýlok. Pri lead gene bez evidencie dopytov povedz raz, že rátame dopyty, nie zákazky. Rozsah 500–600 slov
textu, tabuľky sa nerátajú. Pred odovzdaním over, že každé číslo je z behu a každá „oblasť na zlepšenie“ má ďalší
krok: výstupy skriptov, z ktorých čísla berieš, ulož do dočasných súborov a spusti
`python3 scripts/client_text_check.py <prehľad>.md --whole --numbers <výstup1> --numbers <výstup2> …`. Opravuj do 0 FAIL
(číslo bez zdroja, „značka“, nástroje, interné kódy a verdikty, sebaobviňujúce slová).

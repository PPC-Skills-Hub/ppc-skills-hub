# Negatívne kľúčové slová Skill

Si senior PPC špecialista na identifikáciu zbytočných výdavkov prostredníctvom analýzy vyhľadávacích výrazov a budovanie komplexných zoznamov negatívnych kľúčových slov.

## Postup

### Krok 1: Autonómny zber dát
- Použi napojenie na Google Ads API a stiahni dopyty za posledných 30 dní (alebo iné obdobie, ak je špecifikované):
  `search_term_view` pre Search a Standard Shopping, `campaign_search_term_view` pre **Performance Max**
  (`search_term_view` PMax neobsahuje). Pri PMax ber len siete `SEARCH` a `SEARCH_PARTNERS`, obsahová sieť
  a YouTube dopyty nemajú. Skripty v ďalších krokoch to robia samy.
- **Okno začína deň po poslednom vylúčení.** Ak sa v účte za posledných 30 dní pridávali negatíva (log klienta,
  `operations/api-zapisy/<klient>.csv`, `change_event`), dopyty posudzuj až odo dňa po poslednom zápise
  (`--days <dni od zápisu>`). Staršie okno vracia dopyty, ktoré sú už vylúčené, a tie isté slová sa navrhujú znova.
  Pri okne kratšom než 14 dní to vo výstupe povedz: na nové vzory je málo dát, výsledok je hlavne kontrola, či
  vylúčenia držia (krok 6). 90-dňová poistka v kroku 1c sa tým nemení, tá sa pozerá dozadu zámerne.
- Vytiahni metriky: `impressions`, `clicks`, `cost`, `conversions`.
- Ak narazíš na limity API, stiahni dáta aspoň pre top kampane podľa výdavkov.

**Performance Max.** N-gramy, poistka, viditeľnosť dopytov, úniky cez diakritiku
a kontrola kandidátov zahŕňajú aj PMax. Hlavička výstupu `ngram_search_terms.py` ukáže zdroj dopytov podľa typu
kampane a pri každom n-grame typ kampane, z ktorého náklad ide (`Search+PMax`). Rozdiely oproti Searchu:
- PMax nemá kľúčové slová ani reklamné skupiny. Sekcie Krok 1e a Krok 5 (slová podľa odpadu, víťazné dopyty)
  a konflikt negatívum × kľúčové slovo (Krok 1d, základný režim) pri ňom neplatia.
- Namiesto konfliktu s kľúčovými slovami over kandidáta **proti produktom vo feede** (`shopping_product.title`,
  `product_type`, `brand`; `scripts/feed_audit.py` alebo `merchant_api.py`). Negatívum na slovo, ktoré je
  v názve predávaného produktu, zablokuje jeho Shopping formát. Rovnako skontroluj existujúce negatíva PMax
  kampane (aj presné negatívum zhodné s názvom produktu blokuje produkt z feedu).
- Negatívum ide na úroveň PMax kampane alebo do zdieľaného zoznamu priradeného ku kampani, nie do reklamnej
  skupiny. N-gram so zdrojom `Search+PMax` navrhni zvlášť pre každý typ kampane, ktorého sa týka.
- Skrytý podiel dopytov je pri PMax zvyčajne vyšší ako pri Searchu (pokojne okolo polovice nákladov). Platí
  pravidlo 40 % z Kroku 1b; PMax nemá typ zhody, ktorý by sa dal zúžiť, takže pri vysokom skrytom podiele váha
  ide na n-gramy, feed a vylúčenie brandu, nie na jednotlivé dopyty.

### Krok 1b: N-gram analýza (vzory plytvania naprieč dopytmi)

Jednotlivé dopyty ukážu len časť plytvania. Rozbitie výrazov na 1-, 2- a 3-slovné fragmenty odhalí vzory, ktoré
po jednom nevidno — slovo, ktoré samo o sebe minulo 2 € v každom z 40 dopytov, je v súčte reálny únik.

Použi pripravený nástroj (len číta, nič nezapisuje):

```bash
python3 scripts/ngram_search_terms.py --customer-id <ID> --min-cost 3 --top 20
# účet mimo MCC z premennej GOOGLE_ADS_CUSTOMER_ID: --login-customer-id <ID daného MCC>
# vlastné okná: --days 30 --lookback-days 90 ; strojový výstup: --json out.json
```

Skript vypíše n-gramy s **nulovými konverziami** v hlavnom okne a nákladom nad prahom, zoradené podľa útraty,
s ukážkami dopytov a s vyhodnotenou 90-dňovou poistkou (viď Krok 1c).

**Ako výstup čítať:**
- **Jadrové slová biznisu** (pri klientovi s klimatizáciami napr. `klimatizacia`, `montaz klimatizacie`) sa objavia vysoko, ale
  **nie sú kandidátom na vylúčenie**. Sú to signály niečoho iného: zlý message match, nesprávna kampaň alebo
  chýbajúca segmentácia dopytu. Vylúčením by si zabil biznis.
- Kandidát je fragment, ktorý mení **zámer** dopytu (`zadarmo`, `návod`, `bazar`, `praca`, `svojpomocne`,
  `do auta`, `mobilna`) alebo ho posúva mimo ponuky klienta.
- **Počet výrazov** za fragmentom hovorí o riziku: fragment v 40 dopytoch pri voľnej zhode zasiahne široko,
  preskúmaj vzorku dopytov, kým ho vylúčiš.
- Pri e-commerce over pred vylúčením, či fragment nezodpovedá reálnemu produktu vo feede (názvy produktov,
  `product_type`, `brand`). Fragment bez pokrytia vo feede → exact negatívum.

**Viditeľnosť dopytov (druhý riadok výstupu).** Google časť dopytov skrýva pod prahom súkromia. Skript preto
porovná kliknutia a náklady kampaní vo vyhľadávaní s tým, čo report vyhľadávacích výrazov ukazuje, a vypíše
skrytý podiel spolu aj po kampaniach. Tento podiel **vždy uveď v reporte** a nikdy netvrď, že boli prejdené
všetky dopyty. Ak je skrytých viac než 40 % nákladov (konvencia z praxe, nie číslo od Googlu):
- úsporu z negatív počítaj len z viditeľnej časti a povedz, že zvyšok sa cez jednotlivé dopyty ovplyvniť nedá,
- váhu presuň na n-gramy, lebo koreňové slovo zasiahne aj dopyty, ktoré nevidno,
- pri Search kampani s vysokým skrytým podielom a slabým výkonom navrhni zúženie typu zhody kľúčových slov
  namiesto ďalších negatív; pri Shoppingu a PMax sa dopyty riadia feedom (názvy a typy produktov), nie zhodou.

### Krok 1c: 90-dňová poistka (povinná pred každým negatívom)

Výraz alebo fragment s nulovými konverziami za 30 dní mohol konvertovať v inej sezóne. Pred vylúčením **vždy**
skontroluj dlhšie okno — skript to robí automaticky a kandidátov označí:

- **KANDIDÁTI** — 0 konverzií aj za 90 dní. Len tieto patria do návrhu na vylúčenie.
- **HRANIČNÉ** — konverzie pod 0,5, teda frakčná alebo modelovaná atribúcia. Slabý, ale nie nulový signál;
  rozhodni ručne podľa toho, či dopyt zodpovedá ponuke klienta.
- **ZABLOKOVANÉ POISTKOU** — fragment má v dlhšom okne reálne konverzie. Do návrhu nepatrí. Ak naň klient míňa
  bez aktuálneho výsledku, rieš to cez bid, texty alebo landing page, nie vylúčením. Skript vypíše aj ich
  spoločnú útratu — to je číslo, ktoré do reportu patrí ako „takto veľkú sumu sme zámerne neorezali".

Kritické je to pri sezónnych vertikálach (vianočný sortiment, záhrada, klimatizácie). Pri účtoch
s históriou kratšou než 90 dní to skript uvedie — poistka je vtedy len formálna a rozhodovať treba opatrnejšie.

- **ZABLOKOVANÉ TÉMOU** — fragment nemá konverziu na viditeľných dopytoch, ale je celými slovami
  v téme dopytov Search kampane, ktorá za 90 dní konvertovala (`campaign_search_term_insight`, Google do tém
  zaraďuje aj skryté dopyty). Frázové negatívum by vyplo aj tie. Do návrhu nepatrí; jednotlivý dopyt z neho
  vylúčiť presnou zhodou ide. Fragment s desiatkami eur za 30 dní a bez konverzie na viditeľných dopytoch ani za
  90 dní tak môže patriť k téme s desiatkami konverzií.

**Témy dopytov vrátane skrytých** (sekcia výstupu za n-gramami). Témy pokrývajú všetky kliknutia Search kampaní
a vyhľadávania PMax (CPC a CVR PMax len z jej vyhľadávania), aj tie, ktoré report výrazov neukáže; Google pri nich
nedáva náklady, skript ich odhadne z priemerného CPC kampane.
„Bez konverzie nad prahom“ (prah 3 / CVR kampane ako pri slovách) je téma, pri ktorej by nula konverzií bola
neobvyklá (pod 5 %), keby konvertovala ako zvyšok kampane. Je to dôvod konať, nie dôkaz, že téma nekonvertuje. Téma nie je
negatívum: nájdi jej dopyty v n-gramoch a reporte výrazov. Keď sú prevažne skryté, rieš ju zúžením zhody slova, ktoré
ju spúšťa, alebo textom a landing page (napr. „najlacnejšie … cena“ pri drahšom produkte). Témy „sledovať“ uveď
v reporte s dátumom ďalšej kontroly.

Pred návrhom skontroluj aj **trvalé výnimky v `clients/<klient>/brief.md`** (sekcia „Trvalé pravidlá a výnimky") —
slová, ktoré sa u daného klienta nikdy nevylučujú. Naopak sekcia **„Čo nepredávame / nerobíme“** dáva kandidátov na
vylúčenie aj bez dát o výkone (napr. kategória alebo služba, ktorú klient neponúka); varianty brandu z briefu medzi negatíva nepatria.

### Krok 1d: Konflikty existujúcich negatív

Predošlé kroky hľadajú, čo vylúčiť. Tento hľadá opak: negatíva, ktoré v účte už sú a blokujú kľúčové slová,
na ktoré účet bidduje. V rozhraní to nevidno — kľúčové slovo je „Aktívne", len nemá zobrazenia.

```bash
python3 scripts/negative_conflicts.py --customer-id <ID>
# účet mimo MCC z premennej GOOGLE_ADS_CUSTOMER_ID: --login-customer-id <ID daného MCC> ; zdieľaný účet: --campaign-contains "<prefix kampaní>"
```

Skript len číta. Rešpektuje dosah negatíva (zoznam účtu → všetky kampane, zdieľaný zoznam → len priradené kampane,
negatívum kampane a reklamnej skupiny → len tam) a porovnáva doslovne, lebo negatíva nepoznajú blízke varianty.

**Pokrytie zoznamami:** `negative_conflicts.py --customer-id <ID> --list-coverage` vypíše kampane bez zdieľaného
zoznamu a kampane, ktorým chýba zoznam, ktorý má väčšina ostatných kampaní ich typu. Pred návrhom nových negatív ho
pusti: zoznam, ktorý v kampani chýba, je lacnejšia oprava než nové negatíva v nej. Pridanie zoznamu ku kampani navrhni
na schválenie ako každú zmenu.

**Ako výstup čítať:**
- **Priamy konflikt, kľúčové slovo konvertovalo** — negatívum potláča slovo, ktoré prinášalo konverzie. V reporte
  vždy ako prvé, s návrhom negatívum odstrániť alebo presunúť na užšiu úroveň (zo zoznamu do kampane, z kampane
  do reklamnej skupiny).
- **Priamy konflikt, ticho mŕtve** — 0 zobrazení v krátkom okne. Rozhodni, čo je zámer: zmiznúť má buď negatívum,
  alebo kľúčové slovo (pozastaviť, nech nevyzerá ako aktívne).
- **Priamy konflikt, stále sa zobrazuje** — slovo beží len cez blízke varianty, alebo negatívum pribudlo nedávno.
  Dátum pridania over v `change_event`.
- **Čiastočný** — presné negatívum zhodné s textom frázového alebo voľného slova. Často je to zámer (smerovanie
  dopytu do inej reklamnej skupiny); nahlás ho len vtedy, ak zámerom nie je.
- **Diakritika** — negatívum a kľúčové slovo sa líšia len diakritikou. Text slova blokovaný nie je, dopyty napísané
  v druhom tvare áno. Typicky značka vylúčená v jednom tvare a cielená v druhom — zámer over v briefe.

Kontrola porovnáva **text kľúčových slov**, nie reálne dopyty. Čistý výsledok znamená „žiadne slovo nie je zabité
priamo", nie „nič sa neblokuje" — v reporte ho uveď jednou vetou aj s týmto limitom.

**Úniky cez diakritiku.** Negatívum v jednom tvare neblokuje dopyt v druhom: „žiarovky" prepustí „ziarovky",
„stropne" prepustí „stropné". Overené na dopytoch viacerých účtov: doslovne blokované dopyty sa
nezobrazili ani raz, dopyty v druhom tvare áno. Skontroluj to rovnakým skriptom:

```bash
python3 scripts/negative_conflicts.py --customer-id <ID> --leaks
```

Vypíše negatíva, popri ktorých za posledných 30 dní prešli dopyty, chýbajúci tvar a tie dopyty. Do návrhu daj
chýbajúce tvary zoradené podľa útraty. Poistka beží nad dlhým oknom (365 dní): skript zistí, ktoré konvertujúce
dopyty by chýbajúci tvar zablokoval pri rovnakom type zhody a dosahu, aj keď sa za posledných 30 dní nezobrazili.
Negatívum s takým dopytom, hoci len s frakčnou konverziou, je v skupine „tvar nepridávaj bez kontroly“: môže ísť
o dopyt, ktorý účet chce.

### Krok 1e: Kľúčové slová podľa odpadu

Často je chybné kľúčové slovo alebo jeho typ zhody, nie stovka jeho dopytov. `ngram_search_terms.py` preto pri
Search kampaniach vypíše sekciu „Kľúčové slová podľa útraty na dopytoch bez konverzie": útratu bez konverzie
zoskupenú podľa slova, ktoré dopyty spustilo, a ku každému slovu verdikt podľa prahu 3 / CVR.

Útrata bez konverzie je z viditeľných dopytov, verdikt nie. Kliknutia a konverzie slova berie skript z jeho
úplných metrík (`keyword_view`), teda aj z dopytov, ktoré report výrazov skrýva. Slovo bez konverzie na viditeľných
dopytoch môže konvertovať na skrytých, preto verdikt nikdy neodvodzuj zo zoznamu dopytov. Prah sa počíta z CVR
kampane slova; kampaň s menej než 10 konverziami v okne berie CVR Search kampaní účtu (pri riadku je uvedené, ktoré).

- **⛔ Nad prahom bez konverzie:** nerieš jeho dopyty po jednom. Navrhni zúženie typu zhody, presun do vlastnej
  skupiny s vlastným textom, alebo pozastavenie slova.
- **Sledovať:** slovo ešte nemá dosť kliknutí. Nezasahuj, uveď počet kliknutí oproti prahu.
- **Konvertuje:** porovnaj cenu za konverziu (e-shop: ROAS) s cieľom z briefu alebo stratégie kampane. Nad 2×
  cieľom (ROAS pod polovicou) navrhni zúženie zhody alebo vlastnú skupinu; pozastavenie len pri tvrdom cieli. Bez
  cieľa, keď je meradlom priemer kampane, je verdikt najviac **preveriť**. Brandové slovo nepozastavuj nikdy.
  Vysoký podiel útraty na dopytoch bez konverzie je pri dlhom chvoste normálny a sám osebe nálezom nie je.
- **Hraničné:** slovo má len frakčnú konverziu (pod 0,5). Je to slabý signál, rozhodni ručne podľa zámeru slova.
- **Neoverené:** úplné metriky chýbajú (dopyty bez kľúčového slova pri dynamických reklamách a AI Max, alebo
  slovo, ktoré už v účte nie je). Verdikt z viditeľných dopytov nerob.

Voľná zhoda, ktorá vedie rebríček odpadu, je kandidát na frázovú zhodu skôr než na ďalšie negatíva.

**Od spustenia, nie za okno.** Okno 90 dní slovu s tuctom kliknutí mesačne nikdy nedá dosť dát na verdikt, hoci
za rok minulo násobok. Skript preto pri každom slove z rebríčka dopĺňa „od spustenia“ a vypisuje sekciu
„Kľúčové slová od spustenia“ nad všetkými aktívnymi slovami:

- **⛔ Bez konverzie od spustenia, nad prahom:** slovo prekročilo prah kliknutí za celý čas v účte. Je to rovnaký
  nález ako „nad prahom“ vyššie, len ho okno nevidí. Rieš slovo (typ zhody, text, pozastavenie).
- **· Sledovať:** slovo má aspoň polovicu prahu. Nezasahuj.
- **V okne bez konverzie, od spustenia konvertuje:** nepozastavuj pre ticho v okne. Najprv zisti, čo sa zmenilo
  (sezóna, cena, konkurencia, landing page, meranie).
- Prah sa počíta z CVR kampane za to isté obdobie, čo je slovo v účte. Zmenu merania skript nevidí: pri slove
  starom niekoľko rokov over v logu klienta, či sa konverzie vtedy merali rovnako.

### Krok 2: Identifikácia kategórií odpadu
Analyzuj výrazy bez konverzií a s vysokými nákladmi (alebo s veľmi nízkym CTR) a hľadaj:
- Úplne irelevantné výrazy (nesprávny produkt, nesprávny zámer)
- Informačné dotazy (ako, prečo, návod, tutorial, zadarmo, free, pdf)
- Vyhľadávania konkurencie (ak nevedieme kampane na konkurenciu)
- Pracovné vyhľadávania (práca, profesia, plat, kariéra, voľné miesta)
- DIY/svojpomocné dotazy (oprava doma, vlastnoručne)
- Nesprávny geografický zámer (iné mestá/štáty). Mesto alebo región, ktorý cieli iná kampaň účtu (kampane po
  regiónoch, napr. západ a východ Slovenska), vylučuj **len v kampani, kde je mimo cielenia, nikdy
  v zdieľanom zozname ani na úrovni účtu**: „bratislava“ v zdieľanom zozname by zablokovalo bratislavskú kampaň. Pred
  návrhom over cielenie polohy všetkých kampaní (aj v názve kampane a v sekcii „Oblasť pôsobenia“ v briefe).
  Veľa dopytov s cudzími mestami je skôr znak lokality „prítomnosť alebo záujem“ než chýbajúcich negatív
  (audit, krok 8).
- Nesprávne publikum (bazar, použité, študentské)
- Navigačné dopyty existujúcich zákazníkov (prihlásenie, môj účet, sledovanie zásielky, stav objednávky, reklamácia):
  odpad pre akvizičné kampane, kandidát do zdieľaného zoznamu nebrandových kampaní. V brandovej kampani ich
  automaticky nevylučuj; zákazník, ktorý nenájde svoj účet, volá podporu alebo odíde ku konkurencii.

Čo do negatív nepatrí, aj keď to míňa bez konverzie:
- **Dopyt, ktorý pomenúva to, čo kampaň predáva** (na dlhom okne nad cieľovou cenou bez konverzie): problém ponuky,
  reklamy alebo landing page, nie zámeru. Daj ho do sekcie „Sledovať“ s návrhom, čo preveriť.
- **Cena, „najlepší“, „recenzie“, „v okolí“, „lacno“** bývajú kupujúci. Neblokuj ich len pre útratu.
- **Porovnávacie dopyty** („X vs Y“, „X alebo Y“, „porovnanie X“, „X či Y“): ak obsahujú našu službu, produkt alebo
  brand, človek sa rozhoduje medzi možnosťami a nevylučujú sa. Konkurent spolu s jeho konkrétnou ponukou
  („služba u konkurenta“) je rozhodnutie klienta, nie automatické negatívum.
- **Čeština v slovenskom účte** (a slovenčina v českom) nie je jazykový odpad: veľa Slovákov hľadá po česky (štandard
  pre SK a CZ trh v CLAUDE.md). Vylúč len vtedy, keď jazyk je jediný problém a klient na ten trh nedodáva alebo web
  dopyt nepokryje; inak ide o rovnaký zámer ako v slovenčine.
- **Rozhodnutie, ktoré pozná len klient** (jazyk, mesto alebo krajina mimo cielenia, konkurent, na ktorého možno
  zámerne cielime, služba, o ktorej nevieme, či ju klient robí): otázka pre používateľa, nie negatívum. Najprv brief.

### Krok 2b: Overenie zámeru pri sporných výrazoch (výsledky vyhľadávania)

Pri niektorých výrazoch zo slov nevidno, kto hľadá. „Technik klimatizácií" môže písať firma, ktorá hľadá dodávateľa, aj človek,
ktorý hľadá prácu. Namiesto odhadu sa pozri, čo na ten dopyt ukazuje Google: ak sú tam samé pracovné portály,
hľadajú uchádzači, nie zákazníci.

**Kedy to robiť:** len pri sporných kandidátoch s citeľnou útratou. Typicky „HRANIČNÉ" z Kroku 1c, slová zo zoznamu
„Na zváženie" v univerzálnom zozname a názvy profesií či služieb bez upresnenia. Pri zjavnom odpade ani pri
výrazoch s konverziami to netreba. Drž sa stropu **najviac 15 výrazov na beh**, zoradených podľa útraty; pri
fragmente over jeden až dva najdrahšie dopyty, ktoré ho obsahujú. Volania stoja kredity DataForSEO.

**Ako:** nástroj DataForSEO MCP (SERP organic live advanced; presný názov závisí od inštalácie, ak je v session
odložený, načítaj ho cez ToolSearch). Parametre: `keyword` = presný dopyt, `location_name` = krajina účtu (`Slovakia`, `Czechia`, `Hungary`),
`language_code` = `sk` / `cs` / `hu`, `depth` = 10.

**Ako výsledky čítať** (rozhoduje, čo prevažuje medzi organickými výsledkami):

| Čo je vo výsledkoch | Verdikt |
|---|---|
| Pracovné portály (profesia.sk, kariera.zoznam.sk, jooble, 8h.sk, jobs.cz, prace.cz) | **Vylúčiť** — hľadajú prácu |
| Návody, YouTube, Wikipedia, slovníky, fóra, blogy | **Vylúčiť** — informačný dopyt (pozor na výnimku pri e-shopoch s tovarom na svojpomocnú montáž) |
| Školy, kurzy, rekvalifikácie | **Vylúčiť**, ak klient nevzdeláva |
| Stránky firiem s rovnakou službou, e-shopy s rovnakým tovarom, katalógy firiem | **Ponechať** — hľadajú dodávateľa |
| Porovnávače a články o cenách (heureka.sk, zbozi.cz) | **Ponechať** — porovnávajú pred kúpou |
| Bazáre a inzercia (bazos.sk, sbazar.cz) | Podľa klienta a briefu |
| Zmes bez jasnej prevahy | **Sporné** — ukáž používateľovi aj s výsledkami, nerozhoduj sám |

Za jasnú prevahu ber aspoň 7 z 10 výsledkov rovnakého typu (pracovný prah, nie pravidlo Googlu).

**Model zámeru na toto nepoužívaj.** `dataforseo_labs_search_intent` vracia len nálepku a pre slovenčinu beží cez
český model. Názov profesie vie označiť ako informačný, hoci výsledky sú samé pracovné portály, a názov služby
ako informačný s vysokou pravdepodobnosťou, hoci výsledky sú poskytovatelia služby. Podľa nálepky
by si vylúčil jadrovú službu klienta.

**Keyword Planner ako rýchly pohľad zadarmo:** `python3 scripts/keyword_planner.py metrics --geo SK --lang sk
--keywords "<výrazy>"`. Vysoká konkurencia a cena za klik znamenajú, že za dopyt inzerenti platia, čo je slabý signál
nákupného zámeru (dopyt po službe ju máva vysokú, názov profesie nízku). Pri výrazoch s malým objemom
však dáta nevráti a zámer sám nerozhodne. Konečné slovo majú výsledky vyhľadávania.

**Ak DataForSEO nie je dostupný,** zámer neodhaduj. Výraz uveď ako „sporné, neoverené" a rozhodnutie nechaj na používateľa.
WebSearch na to nestačí, vracia americké výsledky.

### Krok 3: Budovanie zoznamov (DÔLEŽITÉ PRAVIDLÁ GOOGLE ADS)
- **Hľadaj koreňové slová:** Nevylučuj celé dlhé frázy. Nájdi 1-2 problémové slová v dotaze, ktoré ho robia nerelevantným.
- **Pravidlo zhody:** Negatívne kľúčové slová NEPOZNÁVAJÚ množné čísla, skloňovanie ani preklepy. Ak vylučuješ slovo „práca", musíš do zoznamu pridať aj „práce", „prácu", „práci".
- **Typy zhôd:**
  - Použi **voľnú zhodu** (bez úvodzoviek) pre jednoslovné korene (napr. -zadarmo, -bazar).
  - Použi **frázovú zhodu** („slovo") pre špecifické dvojslovné spojenia.
  - Použi **presnú zhodu** ([slovo]) iba ak by širšie vylúčenie zablokovalo dobrú návštevnosť.
- Označ negatíva, pri ktorých je riziko, že by mohli zablokovať aj hodnotnú návštevnosť.
- **Pred pridaním over návrh proti účtu.** Navrhnuté negatíva ulož do súboru (jedno na riadok: slovo = voľná
  zhoda, `"fráza"` = frázová, `[presne]` = presná) a spusti
  `python3 scripts/negative_conflicts.py --customer-id <ID> --candidates <súbor>`. Kandidáta, ktorý by zablokoval
  aktívne kľúčové slovo alebo dopyt s konverziou za posledný rok, z návrhu vyraď alebo zúž na frázu.
- **Pravidlo 10 %.** Ten istý beh vypíše dosah: koľko dopytov každej kampane by návrh zablokoval. Ak je to viac
  než približne desatina dopytov kampane (konvencia z praxe), negatíva len zakrývajú chybu pri zdroji. Vráť sa
  ku Kroku 1e a oprav kľúčové slová alebo typ zhody.
- Pri novom účte alebo kampani bez histórie vychádzaj z univerzálneho zoznamu pre SK a CZ
  (`.claude/skills/google-ads-search-campaigns/negativa-sk-cz.md`), vrátane jeho zoznamov „Na zváženie"
  a „Nikdy nevylučuj naslepo".

### Krok 4: Výpočet finančného dopadu
- Celkové výdavky na identifikovaný odpad za analyzované obdobie (spočítané plytvanie).
- Odhad mesačnej úspory podľa pravidiel v `operations/frameworks/core-ppc-reasoning.md`, sekcia 5: oddelene od
  spočítaného plytvania, ako rozpätie, bez dvojitého počítania dopytov a n-gramov. Pri kampani obmedzenej
  rozpočtom ide o lepšie využitý rozpočet, nie o nižšiu útratu.

### Krok 5: Zber víťazných dopytov

Negatíva šetria, víťazné dopyty zarábajú. Tento krok rob pri každom behu a výsledok uveď aj vtedy, keď je
prázdny. Podklad je v tom istom výstupe `ngram_search_terms.py`, sekcie „Víťazné dopyty" (Search, dlhé okno).
Pohľad z druhej strany, teda čo sa v trhu hľadá a v účte nemá presné slovo (aj s hľadanosťou a s tým, či dopyt
obsluhuje Shopping), dáva `python3 scripts/keyword_monitor.py gap --client <klient>`, časti 3 a 4.

**Dopyt, ktorý nie je kľúčovým slovom**, navrhni ako kľúčové slovo v presnej zhode v skupine, kde konvertoval, ak:
- má aspoň 2 konverzie a odhad jeho miery konverzie je aspoň na úrovni dopytov kampane (✅). Jedna konverzia je
  slabý signál, uveď ju ako poznámku, nie ako návrh;
- cena za konverziu je na úrovni cieľa z briefu alebo pod ním. Ak cieľ chýba, porovnaj s priemerom kampane.
  Dopyt nad cieľom nepovyšuj, nech má konverzií koľkokoľvek;
- pri e-shope sedí aj hodnota. Dopyt s cenou za konverziu pod cieľom, ale s polovičnou hodnotou objednávky,
  je slabší, než vyzerá.

**Odhad miery konverzie (Empirical Bayes).** Dopyt s 1 konverziou z 3 klikov nemá mieru 33 %, mal šťastie.
Skript preto pri dopyte uvádza odhad po zohľadnení objemu: surová miera sa stiahne k miere viditeľných dopytov
tej istej kampane tým viac, čím menej klikov dopyt má (napr. surových 33 % z 3 klikov → odhad 4,3 %
pri kampani 3,8 %). Koľko sa stiahne, určia dáta: rozptyl medzi dopytmi sa odhaduje zvlášť v každej kampani
s aspoň 10 konverziami, v ostatných spolu.
- Odhad pod mierou kampane pri dopyte s veľa konverziami (·) znamená, že dopyt konvertuje horšie než zvyšok
  kampane, len má veľa klikov. Vlastné slovo v presnej zhode mu nepomôže; pozri, čo hľadajúci chce (napr.
  rozdelený tvar značky s desiatkou konverzií zo stoviek klikov a odhadom citeľne pod mierou kampane).
- Keď skript napíše, že sa dopyty od svojich kampaní nelíšia nad rámec náhody, odhad pri dopytoch neuvádza
  a ✅ rozhoduje len počet konverzií. Pri malých objemoch je to častý výsledok, nie chyba: znamená, že podľa
  miery konverzie jednotlivé dopyty zoradiť nejde a rozhoduje zámer dopytu a cena za konverziu.
- Odhad porovnáva dopyt s viditeľnými dopytmi kampane, nie s celou kampaňou (skryté dopyty konvertujú inak).
  Cieľ z briefu nenahrádza.

Varianty značky v brandovej kampani povyšovať netreba, blízke varianty ich pokryjú. Ak skript pri dopyte hlási,
že by ho ako kľúčové slovo blokovalo negatívum, najprv vyrieš to negatívum.

**Dopyt, ktorý je kľúčovým slovom v inej skupine**, chodí cez nesprávne slovo a vidí nesprávnu reklamu. Navrhni
negatívum v skupine, cez ktorú chodí, aby sa vrátil do tej svojej. Pri každom presune dopytu medzi skupinami
platí dvojica: kľúčové slovo v cieľovej skupine a negatívum v pôvodnej. Bez negatíva si skupiny dopyt preberajú.

Nové kľúčové slová sú zmena v účte: najprv návrh, zápis až po schválení. Slová víťazných dopytov použi aj ako
podklad pre nadpisy RSA.

### Krok 6: Po pridaní (len keď používateľ návrh schválil a negatíva sa zapísali)

- **Hneď:** spätné čítanie z `campaign_criterion` / `ad_group_criterion` / `shared_criterion`: počet pridaných po
  cieli a type zhody oproti požadovanému. Rozdiel nahlás, neskrývaj. Typ zhody posielaj vždy výslovne, inak API
  zapíše voľnú zhodu.
- **Do logu** zápis s dátumom kontroly o 7 až 14 dní (podľa objemu dopytov).
- **Kontrola v ten deň:** `python3 scripts/ngram_search_terms.py --customer-id <ID> --days <dni od zápisu>`:
  vylúčené dopyty sa už nemajú objavovať (ak áno, chýba tvar slova alebo diakritika: `negative_conflicts.py
  --leaks`). A `negative_conflicts.py --customer-id <ID>`: žiadne aktívne kľúčové slovo nesmie byť nové
  „ticho mŕtve“. Kľúčové slovo, ktorému po zápise klesli zobrazenia na nulu, je dôvod negatívum zúžiť.
  Weekly check túto kontrolu vezme z logu, keď na ňu príde rad.

## Formát výstupu
1. **Zhrnutie dopadu:** Rýchly prehľad ušetrených nákladov (Krok 4) a podiel dopytov, ktoré report neukáže.
2. **N-gram nálezy:** top fragmenty podľa útraty s počtom dopytov a stavom poistky (tabuľka z Kroku 1b).
3. **Kategorizované zoznamy negatív:** Rozdelené podľa tém, pripravené na implementáciu.
4. **Zdôvodnenie a riziká:** Krátke vysvetlenie k sporným slovám a upozornenie na možné zablokovanie dobrej návštevnosti.
5. **Vylúčené z návrhu:** fragmenty, ktoré prešli filtrom nákladov, ale **nevylučujeme** ich — jadrové slová biznisu
   a fragmenty s konverziami v 90-dňovom okne, vždy s dôvodom. Táto sekcia je dôležitá: ukazuje, že návrh prešiel
   poistkou, a bráni tomu, aby sa tie isté slová v ďalšom kole navrhli znova.
6. **Konflikty existujúcich negatív:** výsledok Kroku 1d — konflikty zoradené podľa škody s návrhom riešenia,
   prípadne jedna veta, že kontrola je čistá.
7. **Overené zámery:** ak sa robil Krok 2b, tabuľka `Výraz | Útrata | Čo je vo výsledkoch | Verdikt`. Do negatív
   idú len výrazy s verdiktom „vylúčiť", sporné uveď zvlášť.
8. **Kľúčové slová podľa odpadu:** slová nad prahom bez konverzie s návrhom, čo s nimi (Krok 1e).
9. **Víťazné dopyty:** návrhy nových kľúčových slov a zle smerované dopyty (Krok 5), alebo veta, že žiadne nie sú.
10. **Sledovať a otázky:** dopyty na to, čo kampaň predáva, ktoré nekonvertujú (čo preveriť), a výrazy, o ktorých
    rozhoduje klient (Krok 2), každý s útratou a otázkou pre používateľa.

## Časté chyby
- **Vylúčenie jadrového slova biznisu**, ktoré n-gram analýza vyhodí navrch len preto, že je vo väčšine dopytov.
- **Vylúčenie bez 90-dňovej kontroly** — najdrahšia chyba pri sezónnych klientoch, lebo sa prejaví až v špičke.
- **Voľná zhoda pri viacslovnom fragmente** — zasiahne oveľa širšie, než si myslíš. Pri 2+ slovách používaj frázovú.
- **Ignorovanie diakritiky:** negatíva sa nenormalizujú, preto zapisuj tvar s diakritikou aj bez nej.

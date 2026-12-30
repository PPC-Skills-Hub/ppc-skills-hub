# Destilát taktík — bidding (Smart Bidding)

> Destilát pokročilých taktík k **bidding stratégiám naprieč kanálmi** (Search, Shopping, PMax, Demand Gen).
> Načítaj ho, keď riešiš voľbu alebo nastavenie bidding stratégie — typicky z commandu
> `bidding-strategy-selector`, `ppc-audit`, `weekly-check`, alebo z kampaňových skillov.
>
> **Poznámka o povahe taktík:** to, čo je nižšie, sú **odporúčania a jedna z možností, nie striktné ani jediné
> správne postupy** — často názory/skúsenosti z väčších trhov než SK/CZ. Ber ich ako vstup do rozhodnutia a vždy
> zváž kontext klienta (viď *Povaha taktík* v `CLAUDE.md`).

## Taktiky

### Koniec „target overperformance" — rozpočet už nie je filter efektivity (17. 8. 2026)

**Status: zmena je ŽIVÁ od 17. 8. 2026.** Odporúčania nižšie sú už v „po zmene" režime.

#### Čo sa presne zmenilo

**Budget-limited** kampane s **tCPA/tROAS** už systematicky **neprekonávajú** svoj target — doručujú
**bližšie k nemu**. Google: *„If your campaign's Target CPA is $10, but your recent actual CPA performance is $5,
your campaign will deliver more closely to a $10 actual CPA."*

Mechanika: rozpočet prestal byť **filtrom efektivity** a stal sa **čistým pacing nástrojom**. Predtým
rozpočtový strop nútil algoritmus **vyzobávať len najefektívnejšie aukcie** (cherry-picking); teraz berie
**všetky aukcie spĺňajúce target rovnocenne** a rozloží spend rovnomernejšie naprieč širším inventory.
Deklarovaný cieľ Google: *„Bidding logic will be identical whether or not a campaign is budget-limited."*

**Týka sa:** Search, Shopping, Performance Max, Demand Gen, Travel + SA360 a DV360 Demand Gen. Platí rovnako pre
**individuálne aj portfolio** bid stratégie. Pri **Demand Gen** je dotknutý aj **Target CPC**.
**Netýka sa:** App, Video Reach, Video View, Hotel, Display (tie už takto fungovali) a kampaní, ktoré **nie sú
limitované rozpočtom**.

#### Prečo je to dôležité (a v čom je to aj dobrá správa)

Predtým platila **rozbitá spätná väzba**: zvýšiš rozpočet → ROAS okamžite spadne → klient sa zľakne škálovania.
To bol artefakt cherry-pickingu, nie reálny výkon. Po zmene je vzťah rozpočet↔efektivita čistejší: **target
riadi efektivitu, rozpočet riadi objem.** Kontraintuitívny dôsledok: **najvýkonnejšie aukcie môžu
zažiť menšiu konkurenciu**, keďže budget-limited spend sa prerozdelí rovnomernejšie.

**Riziko:** účty, ktoré roky bežali na „konzervatívnom" targete a žili z overperformance, teraz **stratia
efektivitu pri rovnakom nastavení** — CPA vyletí smerom k targetu, ROAS klesne smerom k targetu. Nie je to
porucha, je to nová norma.

#### Praktický postup

1. **Najprv diagnostika, nie zásah.** Identifikuj **budget-limited kampane s tCPA/tROAS**, ktoré konzistentne
   minú celý rozpočet — len tie sú dotknuté. Kampane nelimitované rozpočtom nechaj tak.
2. **Zmeraj performance gap** za **aspoň jeden celý konverzný cyklus** (pri sezónnych účtoch dlhšie):
   `reálne CPA vs. tCPA`, `reálny ROAS vs. tROAS`. Gap = presne to, čo teraz stratíš, ak nič neurobíš.
3. **Prenastav target na realitu, nie na zbožné želanie.** Ak kampaň s tCPA $10 reálne robila $5, Google sám
   odporúča **prepísať target na $5**, aby si udržal doterajší výkon. To isté opačne pri tROAS — ak kampaň
   s targetom 400 % robila 600 %, target patrí bližšie k 600 %.
   **Target má reprezentovať výkon, ktorý od Smart Biddingu naozaj chceš**, nie historicky zabudnuté číslo.

   **Konkrétna heuristika:** nastav target na **90 % priemernej reálnej ROAS za posledných 60 dní**
   a **rozpočet nechaj nezmenený**.
   Oproti Google (ktorý radí 100 % doterajšieho výkonu) je to o 10 % konzervatívnejšie — rezerva dáva
   algoritmu priestor a znižuje riziko straty objemu po prenastavení. Pevné 60-dňové okno je zároveň
   praktická odpoveď na to, čo znamená „aspoň jeden konverzný cyklus" z kroku 2.

   ⚠️ **Mantinel:** nemeň cieľ iba preto, aby zodpovedal peknému historickému číslu.
   Target musí sedieť na **reálnu maržu a náklady klienta**. Ak je doterajšia ROAS pod hranicou ziskovosti,
   prepísať target na ňu by ziskovosť zabetónovalo — vtedy je odpoveď iná kampaňová stratégia, nie nižší target.
4. **Škáluj iteratívne:** po zbere baseline **+10 % ROAS target a +20 % rozpočet**, pozoruj **1–2 týždne**,
   opakuj, kým nie si na požadovanej efektivite.
5. **Nasaď Max Bid Limits** (portfolio bid strategy) ako guardrail — nahrádzajú poistku, ktorú predtým
   poskytoval rozpočtový strop, a bránia **CPC creepu**. Pomery voči priemernému CPC: sekcia *Pravidlá Smart
   Biddingu po zmene* nižšie.
6. **Zváž Maximize Conversion Value** (už dostupné aj pre **Standard Shopping**) tam, kde chceš maximalizovať
   hodnotu v rámci rozpočtu. Pozor: **nemá ROAS guardrails** → vyžaduje aktívnejší budget management.
7. **Wait-and-see je legitímna voľba** pri malých/nízkoobjemových kampaniach — sleduj a nezasahuj, kým nemáš dáta.
8. **Nástroj:** Google spustil (6. 7. 2026) **Bid Target Adjustment Tool** na prehodnotenie targetov — použi ho
   ako vstup, nie ako autoritu.

#### Kontext pre SK/CZ trh (dôležité)

- **Odporúčaná kadencia +10 % / +20 % je z veľkých účtov.** Na SK/CZ objemoch je 1–2 týždňové okno často
  **štatisticky bezcenné** — počítaj skôr s **3–4 týždňami** na iteráciu a rob **menej, väčších** krokov, nie
  týždenné mikroúpravy (inak meníš cieľ skôr, než sa predošlá zmena usadí a dá vyhodnotiť).
- **Ak kampaň nemá 30 konverzií mesačne (tCPA) / 50 (tROAS), cieľ aj tak nemá byť nasadený** (viď prah v `CLAUDE.md`) —
  pri takých kampaniach je táto zmena z veľkej časti irelevantná a odpoveď je Maximize Conversions/Clicks.
- **Malé účty sú budget-limited takmer vždy** → podiel dotknutých kampaní je na SK/CZ vyšší než na veľkých trhoch.
  O to dôležitejšie je prejsť účet kampaň po kampani, nie plošne.
- **Nerob plošnú úpravu targetov naprieč účtom naraz.** Priorita: kampane s najväčším gapom a najvyšším spendom.

#### ⚠️ Prechodné obdobie 17.–31. 8. 2026 — pozor na dáta

V tomto okne boli **predikcie a forecasty nepresné**. Prakticky to znamená: **analýzy, audity
a reporty, ktorých dátové okno spadá do 17.–31. 8. 2026, môžu stáť na skreslených číslach** — pred vyvodením
záverov ich over na dátach po 1. 9. 2026.

#### Čo z toho pre klienta / do reportu

- Vysvetli, že **pokles ROAS/nárast CPA po polovici augusta nemusí byť chyba kampane** — je to systémová zmena
  na strane Google. Bez tohto kontextu to vyzerá ako zhoršenie práce na účte.
- **Modelový prepočet dopadu na tržby** — zrozumiteľný pre klienta: rozpočet 1 000 €, cieľová ROAS
  600 %, doteraz reálne dosahovaná 800 %. Pri 800 % = tržby 8 000 €, pri 600 % = 6 000 € → **rozdiel 2 000 €**.
  Ak je minimálna ROAS pre ziskovú prevádzku 700 %, kampaň pri nezmenenom cieli spadne **pod hranicu ziskovosti**.
- Uveď konkrétne, **ktoré kampane sú dotknuté** (budget-limited + tCPA/tROAS) a **aký bol ich gap** pred zmenou.
- Pozitívny rámec: **škálovanie rozpočtu už nebude automaticky trestané prepadom ROAS** — otvára sa priestor
  navýšiť rozpočet tam, kde to predtým „nefungovalo".

#### Načasovanie voči jesennej/vianočnej sezóne

Celú tému ber ako **prípravu na sezónu**: prenastavenie targetov treba spraviť **s dostatočným
predstihom pred sezónou**, na reálnych dátach, a po významnejšej zmene počkať pred vyhodnotením. Pôvodne sa
hovorilo o 1–2 konverzných cykloch (tak to píše aj Google, overené 30. 12. 2026), štandard nástroja je opatrnejší:
**~50 konverzií alebo 3 cykly** (viď sekcia *Dĺžka učenia* nižšie). Na SK/CZ objemoch to znamená, že úprava spravená v októbri sa už nestihne usadiť do Black Friday —
kto to nemá spravené do konca septembra, mal by zvážiť, či do sezóny zasahovať vôbec.

#### Interakcia so seasonality adjustments

Seasonality Bid Adjustment (+10–30 % pred výpredajom)
je aj po zmene silná páka na sezónny objem (sekcia *Pravidlá Smart Biddingu po zmene* nižšie). Pri sezónnych
kampaniach (Black Friday, Vianoce) aj tak nekombinuj prenastavenie targetu so seasonality adjustmentom v tom istom
týždni — nerozlíšiš, čo spôsobilo aký efekt. (Rozdiel medzi seasonality adjustmentom a Promotion mode rieši sekcia
*Sezónne páky* nižšie.)

### Sezónne páky e-commerce: rozpočet a tROAS po fázach, Seasonality Adjustments, Promotion mode

**Smer rozpočtu a tROAS podľa fázy** (plný kalendár v [operations-tactics.md](operations-tactics.md)):

| Fáza | Obdobie | Rozpočet | tROAS |
|---|---|---|---|
| Príprava | september – október | plán navýšenia | celoročný |
| Vrchol | november – 22. 12. | ↑ +50–200 % na ziskových kampaniach | ↓ dočasne nižší (ak je cieľ objem/podiel) |
| Hluché dni | 23. – 26. 12. | ↓ znížiť | ↑ sprísniť |
| Dojazd | 27. 12. – polovica januára | → postupne k normálu | ↑ späť na celoročný po výpredajoch |

**Tri rôzne páky, nemiešať ich:**
- **Seasonality Adjustment** hovorí algoritmu, že sa **zmení konverzný pomer** (nahor na Black Friday, alebo nadol
  23.–26. 12.). Na krátke okná (typicky 3–4 dni; Google ho odporúča do ~7 dní), neresetuje učenie. V API existuje
  ako zdroj `bidding_seasonality_adjustment`. Výšku počítaj z vlastných dát: `scripts/bidding_events.py season`.
  **Výška podľa CPC, nie podľa miery:** Google
  radí celý nárast miery konverzie, to vedie k preplateniu; štart +20 / +10 % podľa toho, o koľko drahší klik akcia
  unesie, ďalej podľa klikov a CPC. Riziko: úprava podľa minuloročnej akcie pri inej konkurencii a štruktúre zliav môže skončiť mierou konverzie bez zmeny, CPC
  hore, ROAS hlboko pod cieľom a týždňami útlmu po akcii; preto len z porovnateľnej akcie, inak o stupeň nižšie
  (playbook biddingu). Prečerpanie mimo akcie rieši cieľ, nie trvalé úpravy
  (postup v playbooku biddingu, „Kampaň prečerpáva mimo akcie“).
  **Názory sa líšia:** jeden pohľad (sekcia „Pravidlá Smart Biddingu po zmene“) ho
  pred výpredajom (+10 / +20 / +30 %) považuje za najlepší spôsob, ako algoritmus prebiť. Druhý
  tvrdí, že „znie lepšie, než funguje“: stojí na odhade zmeny
  miery konverzie, ktorý sa ťažko trafí, a ručná zmena cieľa a rozpočtu je spoľahlivejšia. Ani jeden pohľad nemá
  kontrolovaný test. **U nás:** použiť len na kampaniach s dostatkom konverzií (mantinel nižšie), s odhadom zmeny
  z minuloročnej špičky toho istého účtu, nie od oka. Výsledok vyhodnotiť cez `change_impact.py`; Seasonality
  Adjustment archív zmien nezachytí, preto ho zapíš do logu klienta.
- **Promotion mode** (otvorená beta od 06/2026; podľa pomocníka Googlu pre **Search, Standard Shopping
  a PMax** s cieľovým ROAS na kampani) mení priamo
  **ROAS toleranciu a pridáva denný rozpočet** na 3–14 dní a potom sa **sám vráti** na pôvodný stav. Výhoda oproti
  ručnému zníženiu tROAS: netreba si pamätať a vracať pôvodný cieľ. So Seasonality Adjustmentom môže bežať súbežne,
  keďže každý rieši inú vec.
  Tolerancia = o koľko smie celkový ROAS klesnúť (cieľ 500 % + 20 % → minimum
  400 %). V pozadí zapína **Smart Bidding Exploration**, Seasonality Adjustment v ňom **nie je**. Nefunguje pri
  **portfolio** stratégiách. Nenasadzuj ho na celý účet pred najväčším výpredajom: najprv test na pár
  kampaniach so strednou útratou, rôzne tolerancie s aj bez Seasonality Adjustmentu.
  **Čo čakať podľa veľkosti kampane (orientačne, bez kontrolovaného testu):** malá kampaň (rádovo sto konverzií
  mesačne) s výrazne vyšším rozpočtom a voľnejším ROAS útratu znásobí, no ROAS jej môže klesnúť aj mierne pod
  toleranciu; väčšia kampaň (stovky konverzií mesačne) unesie aj dvojnásobný rozpočet pri zhruba rovnakom ROAS;
  samotná tolerancia okolo 10 % na pár dní bez zmeny rozpočtu vie pridať zobrazenia aj hodnotu konverzií pri
  nezmenenom ROAS. Z toho: pri malých kampaniach počítaj s poklesom aj pod
  toleranciu; pri fixnom rozpočte stačí samotná tolerancia 10–15 %. Promotion mode a Seasonality
  Adjustment sa neprekrývajú (úprava násobí ponuky v aukciách, kde už sme; tolerancia a rozpočet vedú do nových),
  kombinácia napr. tolerancia 10 % + úprava 10–15 %.
  **Ako čítať toleranciu:** tolerancia nie je zníženie cieľa,
  ale Exploration (cieľ 500 % a tolerancia 10 % = až 10 % rozpočtu môže ísť do nových aukcií bez jedinej konverzie);
  10 % je postrčenie, 20 % citeľný dopad, 30 % pre väčšinu plytvanie, začať na 10 %. Akciu do 7 dní zapnúť 3–5 dní
  vopred, dlhšiu od prvého dňa. Nejde ani pri **zdieľanom rozpočte** (potvrdzuje pomocník Googlu). Niekde sa uvádza, že
  ho nemá Shopping ani PMax; **pomocník Googlu hovorí opak** (Search, Shopping aj PMax), platí Google. Tolerancia
  5–90 %, so samostatnou Exploration sa sčíta; Exploration pri brzde rozpočtu nebeží (kampani na strope rozpočtu
  pridať aj rozpočet). So sezónnou úpravou sa riziko sčíta, bez skúsenosti najprv len
  tolerancia. Vyhodnotiť oproti kontrolným kampaniam alebo krajine a v reporte stratégie, „Traffic diversity“
  (jedinečné kategórie dopytov s klikmi). S portfóliom a zdieľaným rozpočtom dá to isté Exploration
  priamo a ručne zvýšený rozpočet. Postup v `akcia-skill.md`, kroky 2 a 5.
  **U nás:** API (v26) Promotion mode nečíta ani nenastavuje, nastavuje sa v rozhraní
  a zapíše do logu klienta. Samostatnú Exploration API číta aj nastavuje (`target_roas_tolerance_percent_millis`,
  viď `google-ads-api-updates.md`). Ktoré kampane ho môžu mať, ukáže `promo_readiness.py` (časť 0).
- **Ručná zmena tROAS / rozpočtu** — na dlhšie fázy (celý vrchol, dojazd), kde Promotion mode nestačí.

**SK/CZ a naše mantinely:**
- **+50–200 %** je rozpätie bez dát. Pre konkrétny účet ho odvoď z minuloročného BF/decembra (Lost IS budget,
  čerpanie, ROAS v špičke) a z rozpočtu v `clients/<klient>/brief.md` (sekcia `Budget`) — zmenu rozpočtu
  odsúhlasuje používateľ a zapisuje sa tam.
- **Po 17. 8. 2026 má znížený tROAS priamy dopad:** budget-limited kampane už neprekonávajú cieľ, takže nižší
  cieľ = reálne nižšia ROAS. Znižuj ho len s vedomím marže (minimálna ziskové ROAS klienta) a ideálne cez Promotion
  mode s automatickým návratom.
- **Seasonality Adjustment má zmysel len pri Smart Biddingu s dostatkom dát.** Kampane pod prahom 30 (tCPA) / 50 (tROAS)
  konverzií mesačne (bez cieľa) z neho majú malý úžitok; tam je hlavná páka rozpočet.
- **Nekombinuj** v tom istom týždni zmenu cieľového tROAS s novou sezónnou pákou — nerozlíšiš efekty (viď vyššie).

### Black Friday so zľavami: skóre produktov, dočasné BFCM kampane, circuit breaker, wind-down

Postup pre e-shop s vysokou hodnotou objednávky a desiatkami konverzií denne. Vznikol **pred zmenou zo 17. 8. 2026 a pred Promotion mode**, preto ho čítaj s mantinelmi nižšie.

- **Zľava 40–60 % znehodnotí históriu Smart Biddingu** — produkt za polovičnú cenu je pre algoritmus nový produkt bez
  konverznej histórie. Za 4 dni výpredaja sa to sám nenaučí, treba mu povedať zmenu CR (Seasonality Adjustment) a
  riadiť, kam ide rozpočet.
- **Dve vrstvy:** evergreen kampane bežia ďalej s normálnymi rozpočtami (ochrana základu), vedľa nich dočasné BFCM
  kampane podľa skóre produktu. Skóre 0–100 zo 7 faktorov, najväčšiu váhu má **marža po zľave (25 %)** a veľkosť zľavy
  (20 %).
- **Ciele a Seasonality Adjustment podľa segmentu:** Cash Cows POAS 200 %+ / +200 %, High Potentials 150 % / +150 %,
  výpredaj zásob 100 % / +100 %, Low Score 250 %+ / +50 %. Slabé produkty teda dostávajú prísnejší cieľ aj menšie
  navýšenie.
- **Circuit breaker:** produkt s útratou > 2× AOV a POAS < 75 % ide okamžite von. Monitoring každé 2–4 h.
- **Seasonality Adjustment ako rýchla páka počas dňa**, zmena rozpočtu alebo cieľa pôsobí pomalšie cez priemery.
  Keď sa počas výpredaja vymenia víťazi (Cyber Monday: High Potentials predbehli Cash Cows), zdvihni adjustment
  segmentu, ktorý ťahá.
- **Wind-down hneď ráno po výpredaji:** Seasonality Adjustment **−60 %**, rozpočty na 40 %, PMax tROAS +15 %.
  Bez toho Smart Bidding v ďalších dňoch ďalej hľadá konverzie s výpredajovým CR. Ladí s fázou *Hluché dni* vyššie,
  len skôr — hneď po BF/CM.
- **Čo od postupu čakať:** výrazne vyššie tržby z výpredaja pri útrate, ktorá rastie pomalšie než tržby; efekt na
  ROAS je orientačný, kontrolovaný test k nemu nie je.

**SK/CZ a naše mantinely:**
- **Dočasné kampane bez histórie nie pre malé účty.** Pri pár konverziách denne nová 4-dňová kampaň nemá z čoho sa
  učiť. Segmenty podľa skóre rob cez **custom labels v existujúcich kampaniach** (Mergado) alebo portfóliovú stratégiu;
  samostatné BFCM kampane len pri účte s desiatkami konverzií denne.
- **Seasonality Adjustment +100 až +200 % je extrém** a má zmysel len pri Smart Biddingu s dostatkom dát (viď vyššie).
  U nás skôr rádovo +10–50 % a odvodené z minuloročného CR v BF oproti bežnému týždňu.
- **Circuit breaker a wind-down sú prenositeľné takmer 1:1** — automatizované pravidlo alebo skript a negatívny
  adjustment naplánovaný vopred (používateľ nemusí byť v utorok ráno online). Konkrétne zmeny v účte vždy po odsúhlasení.
- **Po 17. 8. 2026** budget-limited kampane cieľ už neprekonávajú, takže nízke ciele v BFCM segmentoch (POAS 100 %
  pri výpredaji zásob) sa naozaj prejavia nízkou návratnosťou — nastav ich len s vedomím marže.

### Pravidlá Smart Biddingu po zmene: exploration, death spiral, max CPC pomery, zámerné ciele

**Čo už neplatí:**
- **Nižší ROAS cieľ ako spôsob, ako rozšíriť dosah.** Zníženie cieľa síce spustí exploration, ale zároveň zdvihne
  bidy na aukciách, ktoré už vyhrávaš, takže preplácaš traffic, ktorý si mal. Náhrada: **Smart Bidding Exploration
  (SBE) na 10–30 %**, ktoré objavuje len nové dopyty a podiel útraty na exploration riadiš presne.
  Pre PMax a Shopping je SBE zatiaľ v bete.
- **Trik „nízky cieľ + strop rozpočtu“ proti death spiral** (málo konverzií → prísny cieľ brzdí → ešte menej
  konverzií). Po 17. 8. rozpočet nevynúti vyššiu efektivitu, kampaň jednoducho beží na nízkom cieli. Náhrada:
  **Maximize Conversion Value so stropom rozpočtu**, s očakávaním vyšších CPC.
- **Opatrné navyšovanie rozpočtu budget-limited kampaní.** Vyšší rozpočet už automaticky nezráža ROAS.

**Čo platí ďalej:**
- **Seasonality Bid Adjustment +10 / +20 / +30 % pred výpredajom** = viac objemu a vyššie pozície na známych dopytoch
  pri zhruba rovnakom ROAS. Jeden z najlepších spôsobov, ako algoritmus prebiť.
- **Rozpočet 1,5–2× dennej útraty**, aby kampaň mohla zobrať dopyt. Výnimka (~10 % prípadov): pevný rozpočet, pri
  ktorom kampaň ťažko drží pacing a hrozí prečerpanie.
- **Max CPC limit v pomere 2–4× priemerného CPC** (pod 2× príliš tesné, nad 4× bez účinku):
  hygienický strop **3×** proti absurdným klikom za 10–20× priemer, **1,5–2,5×** proti CPC creepu, samostatný strop
  na „sabotérske“ produkty, ktoré Smart Bidding sám dostatočne nestlmí. Stropy kontroluj **mesačne** a pred sezónou
  ich zdvihni, aby neškrtili ziskový objem. V API: `cpc_bid_ceiling_micros` na portfolio stratégii
  (`bidding_strategy.target_roas` / `target_cpa`, pri Max. hodnote / konverziách s cieľom
  `maximize_conversion_value` / `maximize_conversions`). **Search na portfóliu Max. konverzií / hodnoty bez cieľa
  strop ignoruje** (dokumentácia Google Ads API „Bid strategy types“; v praxi prechádzajú kliky aj niekoľkonásobne
  nad stropom). S cieľom na portfóliu strop drží.
- **ROAS cieľ meň zámerne, nie „nastav a zabudni“.** Keď kampaň prekonáva cieľ o viac ako 30 %, cieľ preventívne
  zvýš. V takej situácii často nasleduje skok útraty o desiatky percent, ktorý Smart Bidding
  ťažko udrží.
- **Manuálne CPC pri novom účte** už nie je nutné (Standard Shopping vie Max Conversion Value), ale na nových účtoch
  sa pri Max Conversion Value objavujú vysoké CPC bez nárastu konverzií. Manuál preto zatiaľ neopúšťať úplne.

**SK/CZ a naše mantinely:**
- **Death spiral a manuál pri novom účte** sú na malých účtoch bežné situácie. Postup z `CLAUDE.md` a skillu
  `google-ads-search-campaigns` (pod 30 konverzií mesačne bez cieľa: pod 15 Manual CPC, pri nízkom rozpočte Maximize
  Clicks s max CPC limitom, od 15 Maximize Conversions/Value; tROAS až od 50) s tým súhlasí. Je to ďalší dôvod nespúšťať Max Conversion Value na
  novom účte **bez max CPC limitu**.
- **SBE nasadzuj len tam, kde má kampaň dáta navyše.** Pri nízkych objemoch útrata na exploration rozriedi už aj tak
  malý signál. Pred použitím over dostupnosť v konkrétnom účte (beta pre PMax/Shopping).
- **1,5–2× dennej útraty naráža na pevné mesačné rozpočty** klientov. Pri nich sme často vo výnimke, kde
  obmedzenie rozpočtom dáva zmysel. Navýšenie rozpočtu odsúhlasuje používateľ a zapisuje sa do
  `clients/<klient>/brief.md` (sekcia `Budget`). Pravidlo má najväčší zmysel v sezónnej špičke, keď je v rozpočte rezerva.
- **Priemerné CPC pre pomer max CPC počítaj z dlhšieho okna** (60–90 dní, pri sezóne z minuloročnej špičky).
  30 dní na malej kampani je príliš hlučných. Max CPC limit pri tCPA/tROAS ide nastaviť len cez portfolio stratégiu.
  Pomer stropu k priemernému CPC za 90 dní kontroluje `scripts/budget_advisor.py`, časť 1c.
  Strop neodvodzuj z percentilov **denných** CPC: denné priemery sú vyhladené,
  ich 75.–85. percentil vychádza okolo 1,1–1,2× priemeru, teda hlboko pod pásmom. A kliky nad stropom nie sú úspora,
  kampaň ich prestane kupovať.
- **Prah „prekonanie o viac ako 30 %“ je orientačný.** Po 17. 8. budget-limited kampane cieľ už systematicky
  neprekonávajú, takže prekonanie sa týka hlavne kampaní, ktoré rozpočtom limitované nie sú. Pred zvýšením cieľa
  over prekonanie na 60-dňovom okne (heuristika vyššie) a mysli na dĺžku učenia (sekcia nižšie).

### Voľba stratégie podľa situácie: alternatívny rozhodovací strom a kde sa bije s naším štandardom

Rozšírený pohľad z e-commerce na väčších trhoch; **orientačne, nestojí na dátach ani testoch**.

**Rozhodovací strom:**

| Situácia | Stratégia | Podmienka / dôvod |
|---|---|---|
| Bežný e-shop | Target ROAS | podľa tohto pohľadu väčšina e-shopov; útrata sama nasleduje dopyt hore aj dole |
| Pevný mesačný rozpočet, kampaň limitovaná rozpočtom | Maximize Conversion Value | rozpočet musí byť nastavený správne |
| Lead gen bez spoľahlivej hodnoty leadu, lokálne firmy, predplatné | Target CPA | hodnotu konverzie nepotrebuje |
| Search s vysokou hodnotou objednávky | Target CPA, prípadne Maximize Conversions | proti yo-yo efektu |
| Brand | Target Impression Share **88–93 %** | len s max CPC limitom |
| Nula konverzných dát | Manual CPC | čo najskôr prejsť na konverznú stratégiu |
| Nikdy | Maximize Clicks | kupuje najlacnejšie kliky bez hodnoty |

**Čo pridáva:**
- **Yo-yo efekt pri tROAS.** Prekonanie cieľa číta Smart Bidding ako signál míňať viac: pár veľkých objednávok
  vystrelí ROAS, bidy stúpnu, výkon sa vráti, bidy klesnú. Najhoršie pri vysokej hodnote objednávky a malom objeme.
  Tri odpovede: zvýšiť cieľ pri prekonaní o viac ako 30 % (sekcia vyššie), tCPA v Search s vysokou hodnotou
  objednávky, alebo Maximize Conversion Value.
- **Maximize Conversion Value drží tlak v aukcii.** Nespadne do death spiral ani do yo-yo. Cena za to: reaguje
  s oneskorením (bid vychádza z minulého týždňa), takže pri častých akciách alebo nepokojnom trhu je o krok pozadu.
  Vyhodnocuj ho po týždňoch a mesiacoch. Názov klame: maximalizuje hodnotu **vzhľadom na rozpočet**.
- **tROAS potrebuje viac dát než tCPA** (predpovedá konverziu aj hodnotu) a pri lead gene stojí na správnej hodnote
  leadu. tCPA je jednoduchší algoritmus, preto znesie menší objem.
- **tIS pri brande má dve typické chyby:** žiadny max CPC limit a cieľ 95–100 %. Spolu až 5–10× vyššie
  CPC za rovnaký počet klikov. Posledné percentá podielu sú neúmerne drahé.
- **Manual CPC nevie bidovať na úrovni dopytu.** Dobré aj slabé dopyty platíš rovnako, a keď potom bidy plošne
  znížiš, tlačíš účet k najlacnejším klikom. Pre Shopping, DSA a AI Max je nepoužiteľný. Prípustný je
  na štart bez dát, pri brande, pri jadrových slovách v presnej zhode a v úzkej aukcii s rokmi overenými slovami.

**SK/CZ a naše mantinely:**
- **Maximize Clicks.** Strom vyššie ho odmieta bez výnimky a na štart bez
  dát radí Manual CPC. Náš štandard: pod 15 konverzií Manual CPC, Maximize
  Clicks s max CPC limitom len pri nízkom rozpočte (pod 500 klikov mesačne) a úzkom cielení (playbook
  `bidding-strategy-selector`, „Štart bez dát“). V Shoppingu platí to isté, hoci strom vyššie tam Manual CPC odmieta.
  Argument sedí najviac tam, kde je kampaň **limitovaná
  rozpočtom** a cielenie **široké** (Shopping, voľná zhoda, DSA): algoritmus vtedy rozpočet naplní najlacnejšími
  dopytmi a max CPC limit tomu nebráni, lebo je to strop, nie dno. Slabší je pri úzkej sade slov v presnej a frázovej
  zhode s negatívami, kde lacných zlých dopytov veľa nie je; preto ho pri nízkom rozpočte necháme. Dáta k tomu
  nie sú na žiadnej strane. Pri kampani na Maximize Clicks v bráne B3 a vo weekly checku pozri, kam idú kliky: podiel útraty
  na dopytoch bez konverzie a priemerné CPC oproti stropu. Ak kampaň kupuje hlavne lacné nerelevantné dopyty, najprv
  negatíva, potom Manual CPC (od 15 konverzií Maximize Conversions / Conversion Value bez cieľa). Strop CPC cez portfólio pri Maximize Conversions /
  Conversion Value bez cieľa v Searchi nefunguje (Google ho ignoruje, viď pravidlo o max CPC limite vyššie); kto
  ochranu proti drahým klikom potrebuje, ostane na Max Clicks so stropom alebo na Manual CPC.
- **Brand a tIS:** playbook má cieľ okolo 90 % (88–93 %) a **vždy strop CPC**. Rovnaký princíp je brand cez
  Max Clicks so stropom CPC. Strop pri tIS je priamo na kampani (`campaign.target_impression_share.cpc_bid_ceiling_micros`,
  cieľ v `location_fraction_micros`), portfólio naň netreba. Konkrétny násobok priemerného CPC pre brand daný nie je;
  pomery 2–4× sú pre tROAS/tCPA, pri brande začni nižšie a sleduj, či cieľ podielu drží.
  Pri audite brand kampaní na tIS over, či strop je nastavený a aký je cieľ.
- **„Väčšina e-shopov na tROAS“ na malé objemy neplatí.** tROAS nasadzujeme od 50 konverzií cez kliknutie mesačne
  na kampaň alebo portfólio. Navyše veľa klientov na SK/CZ má pevný mesačný rozpočet, čo je práve prípad
  pre Maximize Conversion Value. Na SK/CZ teda Max Conversion Value vyjde častejšie.
- **tCPA pri Search s vysokou hodnotou objednávky** je použiteľný nápad pre účty s pár veľkými objednávkami mesačne,
  kde tROAS skáče. Platí len tam, kde je hodnota objednávky zhruba stabilná alebo ide o získanie zákazníka; inak
  tCPA zahodí signál hodnoty. Prah 30 konverzií mesačne platí aj tu.
- **Lead gen a tCPA:** strom vyššie rieši len to, či hodnotu leadu poznáš. Naša podmienka je prísnejšia: bez offline
  konverzií tCPA optimalizuje na počet, nie na kvalitu (playbook, vetva lead gen).

### Škálovanie po krokoch, zero-sum presuny a škrtenie cieľom

- **Škálovanie ziskových kampaní po krokoch ≤ +20 % týždenne**, s 3–7 dňami pozorovania po každej zmene. Príliš
  prudké navýšenie rozhodí bidding stratégiu a resetuje fázu učenia (7–14 dní), čo výsledok dočasne zhorší.
  (Tvrdenie zdroja; Google uvádza, že zmena rozpočtu učenie nespúšťa, viď sekcia *Dĺžka učenia*. Výkyv po veľkom
  kroku tým nemizne, krok do 20 % ostáva.)
  Kandidát na škálovanie = kampaň, ktorá čerpá takmer celý rozpočet a drží cieľ, pri Lost IS (budget) nad prahom.
- **Zero-sum presuny rozpočtu.** Prerozdelenie `campaign_budget.amount_micros` pri **nezmenenom celkovom rozpočte**:
  zo slabých kampaní (nízke čerpanie, výkon pod cieľom) do tých, čo sú na strope a zarábajú. Najbezpečnejší spôsob,
  ako zlepšiť výsledok bez rozhovoru o navýšení rozpočtu.
- **Škrtenie rozpočtu príliš vysokým cieľom.** Kampaň s nízkym čerpaním a `target_roas` odtrhnutým od reality
  (napr. 900 % pri reálnych 300 %) sa dusí sama — systém nenájde aukcie, ktoré ten prah splnia. Riešenie je znížiť
  cieľ na dosiahnuteľnú úroveň, nie zvyšovať rozpočet.
- **Zapnutie tROAS až po ~15–30 konverziách** v kampani, úroveň cieľa odvodená od marže produktu. (Náš prah pre SK/CZ
  z `CLAUDE.md` je prísnejší: tROAS až od 50 konverzií mesačne, tCPA od 30.)
- **Konsolidácia rozdrobených kampaní** do bucketov podľa marže s jedným cieľom na bucket — fragmentácia znamená
  málo dát na kampaň a nestabilné učenie.
- **Zosúladenie cieľov s biznisom.** Ciele `target_cpa` / `target_roas` sa časom menia ad hoc a prestanú sedieť so
  stratégiou; raz za čas ich treba porovnať s cieľmi klienta a nezrovnalosti opraviť.
- **Lead gen prognóza:** `mesačný rozpočet / cieľové CPA` = odhad počtu dopytov, so zohľadnením 7–14 dňového lagu.

### Target ROAS: zníženie spočítať vopred, merať v zisku

- **Zníženie cieľa má cenu aj na predajoch, ktoré kampaň už má.** Na rovnaký zisk po reklame musí útrata narásť
  o `(R₁ × m − 1) ÷ (R₂ × m − 1) − 1` (m = marža ÷ DPH v hodnote). Napríklad pri marži okolo tretiny a znížení
  cieľa zo 600 na 500 % je to zhruba o polovicu viac útraty. Keď útrata narastie menej a hodnota konverzií stojí,
  ROAS klesne a **zisk po reklame s ním, aj o desiatky percent**; ak brand bez zásahu v tom čase rastie, dopyt
  bol a príčinou je cieľ. Vtedy cieľ vráť o krok späť.
- **Merať zisk, nie ROAS:** zisk po reklame = hodnota bez DPH × marža − náklady. ROAS klesá a zisk rastie = cena
  škálovania; klesá oboje = vrátiť. Odporúčania Googlu „znížte cieľový ROAS“ hlavne dovolia minúť viac.
- **Prvý cieľ** pri ~50 konverziách na dosiahnutom ROAS alebo 10 % pod ním (zhodne s naším štandardom). ROAS čítať
  podľa dňa kliku. Obchodný cieľ hneď v prvý deň kampaň zadusí (300 % → cieľ 600 % = prestane míňať).
- **Varovné signály:** nečerpaný rozpočet = cieľ privysoký (10–20 % pod skutočný ROAS, pod 50 konverziami cieľ na
  1–2 týždne preč). Cieľ hlboko pod výkonom = Max. hodnota bez cieľa, ktorá maržu nevidí. Kampaň s cieľom míňa celý
  rozpočet a cieľ neplní → páka je cieľ, nie rozpočet.
- **Tempo:** medzi zmenami cieľa 50, ideálne 60–90 konverzií, krok 10–20 %. Dve cesty škálovania, vybrať jednu:
  viac tržieb (cieľ drží, rozpočet +10–20 % každých ~50 konverzií) alebo viac zisku (rozpočet drží, cieľ hore,
  kým kampaň nespomalí).
- **Sezóna:** do výpredaja s privysokým cieľom je najhoršie; cieľ znížiť alebo odstrániť a potom vrátiť.
  Black Friday nikdy nie je východisko pre cieľ. Po otrase (výpadok, výmena katalógu) Max. hodnota bez cieľa,
  cieľ späť po 30 nových konverziách. Úpravy sezónnosti podľa tohto pohľadu „znejú lepšie, než fungujú“ (**sekcia
  vyššie tvrdí opak**, oba pohľady a naše pravidlo sú v sekcii „Sezónne páky“ pri Seasonality Adjustment).
  Black Friday v okne hlási `budget_advisor.py`, postup po otrase je v playbooku `bidding-strategy-selector`
  („Po otrase účtu“).

**SK/CZ a naše mantinely:**
- Výpočet je v `scripts/budget_advisor.py` (verdikt UVOĽNIŤ CIEĽ) a `scripts/change_impact.py` (zisk po reklame,
  oproti kontrole, potrebný rast pri zmene tROAS). Marža a DPH sú v `operations/daily-check-config.json`
  (`margin`, `value_vat`). Kde marža chýba, je zníženie cieľa otázka na klienta.
- Cestu „viac zisku“ má `budget_advisor.py` ako verdikt ZVÝŠIŤ CIEĽ: prekonanie o 30 %+ (prah
  zo sekcie vyššie), bez brzdy rozpočtom a hodnotením, krok +10–20 %, najviac na 90 % dosiahnutého ROAS.
- Čakanie 50 konverzií medzi zmenami cieľa sme prevzali s naším stropom 30 dní a minimom 14 (7 pri 100+ konverziách)
  dní (`budget_advisor.py`, playbook `bidding-strategy-selector`). Zmena rozpočtu ostáva na 14 / 7 dňoch.

### Úpravy ponúk pri automatických stratégiách: čo Google použije a čo nie (pomoc Google Ads, 2026-12)

**Zdroj:** pomoc Google Ads, [About bid adjustments](https://support.google.com/google-ads/answer/2732132),
[About Target CPA bidding](https://support.google.com/google-ads/answer/6268632),
[About Target ROAS bidding](https://support.google.com/google-ads/answer/6268637); prečítané 24. 12. 2026. Na rozdiel
od zvyšku destilátu to nie je názor autora, ale dokumentované správanie; pravidlá sa menia, pred radou over znova.

| Stratégia | Zariadenie | Poloha, čas, publikum |
|---|---|---|
| Ručná CPC, Max. kliknutia | úprava ponuky platí | platí |
| tCPA | **mení cieľ CPA na zariadení, nie ponuku**; −100 % vylúči | nepoužije sa |
| tROAS, Max. konverzie, Max. hodnota | len −100 % (vylúčenie) | nepoužije sa |
| Cieľový podiel zobrazení | len −100 % | nepoužije sa |

- **tCPA a zariadenie:** +40 % pre mobil pri cieli 10 € znamená cieľ 14 € na mobile. Google úpravy započíta do
  priemernej cieľovej CPA, takže skutočný cieľ kampane je iný než číslo v nastavení. Je to jediná ručná páka na
  zariadenie pri Smart Biddingu, ale skrytá: do briefu alebo logu ju zapíš, inak ju nástupca nenájde.
- **Úpravy netreba mazať kvôli funkcii** (Google: „They just won't be used“), no mŕtva úprava klame čitateľa účtu
  a pri prechode na ručnú CPC sa zapne. Preto ju v audite navrhujeme odstrániť (nízka priorita).
- **Rozvrh reklám a vylúčenia platia pri každej stratégii.** Úprava „+20 % v sobotu“ sa nepoužije, rozvrh áno.
- **Kampaň −100 % na zariadení prebíja skupinu:** úprava skupiny pre to isté zariadenie sa nepoužije.
- **Neoverené:** v praxi sa uvádza, že zariadenie na −100 % začne míňať, keď sa nastaví iná úprava. V pomoci
  Googlu to nie je; neber to ako pravidlo, kým to neuvidíš v účte.
- Max. konverzie s cieľovou CPA: tabuľka Googlu uvádza pri Max. konverziách len −100 %, zmenu cieľa dokumentuje pri
  tCPA. Či sa úprava zariadenia použije aj tu, z pomoci jasné nie je; pri náleze over v rozhraní.

**SK/CZ a naše mantinely:**
- Kontrola je v `scripts/account_diagnostics.py` (kontrola 10) a v audite, krok 8.13.
- Pri malých objemoch delenie podľa zariadenia zvyčajne nič nenájde (audit 8.13). Úpravu
  cieľa cez zariadenie pri tCPA preto nenavrhuj bez dát kampane za 90 dní a bez súhlasu; je to zmena cieľa.

### Bod zvratu z CM2, nie z hrubej marže; Black Friday po krokoch rebríka

- **Rebrík marže:** čisté tržby (bez DPH, vratiek, storien) → CM1 (− nákupná cena) → CM2 (− náklady na objednávku:
  doprava, balenie, vychystanie, poplatok za platbu, vratky) → CM3 (− marketing) → EBITDA (− fixné náklady).
- **Náklady na objednávku patria pred marketing.** Bod zvratu ROAS rátaný z hrubej marže (CM1) je príliš nízky
  a dovolí cieľ, pri ktorom e-shop prerába. Modelový príklad: objednávka 50 € s DPH,
  hrubá marža 60 %, náklady na objednávku 5 €. Bod zvratu z CM1 = 1,23 ÷ 0,6 = **205 %**, z CM2 = 50 ÷ 19,4 = **258 %**.
- **Black Friday to ešte zhorší:** pri zľave 20 % (objednávka 40 €, nákupná cena a 5 € na objednávku ostávajú)
  je bod zvratu z CM2 **~355 %**. Zľava ide celá z CM1 a náklady na objednávku sa nezľavnia, takže cieľ tROAS
  počas akcie nemožno znížiť len preto, že „rastie konverzný pomer“ (súvisí s Promotion mode a Seasonality
  Adjustment v sekcii „Sezónne páky“).
- **Diagnostika po akcii:** tržby hore a CM1 dole = príliš hlboká zľava alebo zlý mix produktov; CM1 v poriadku
  a CM2 dole = nižšia hodnota objednávky alebo vratky; CM2 v poriadku a CM3 dole = predražená návštevnosť (to je
  jediný krok, za ktorý odpovedá Ads). ROAS v Ads sa číta na vrchu rebríka, pred vratkami, ktoré z BF chodia týždne.

**SK/CZ a naše mantinely:**
- Pole `margin` v `operations/daily-check-config.json` a marže v briefoch sú dnes hrubá marža (CM1). Kde klient
  dodá náklady na objednávku a mieru vratiek, bod zvratu prepočítaj z CM2 (do `margin` vtedy zapíš maržu po
  nákladoch na objednávku a v briefe uveď, z čoho je). Bez nich povedz, že bod zvratu je optimistický.
- Celý rebrík potrebuje backend klienta; ponúkaj ho ako otázku pred sezónou, nie ako štandard (rovnako ako bidding
  na zisk v playbooku `bidding-strategy-selector`).
- Vyhodnotenie BF v zisku rob až po dobehnutí vratiek (~30 dní, teda v decembrovom mesačnom komentári za november).

### Segmentuj kampane, konsoliduj bidding: skóre z backendu a portfólio so zdieľanými dátami

Postup pre účty s veľmi širokým katalógom (tisíce produktov alebo trás); Multi-Target Portfolio je funkcia Search Ads 360.

- **Problém jedného poolu:** keď všetky produkty / trasy súťažia o rovnaký rozpočet, algoritmus ho nasype do pár
  osvedčených víťazov (malý zlomok položiek potom robí takmer všetky tržby) a sľubné položky nikdy nedostanú šancu.
- **Skóre z troch zdrojov:** backend (tržby, marža, LTV) + Ads (POAS, CR, CPA) + dopyt (objem hľadaní, sezónnosť).
  Štyri segmenty: **Cash Cows** (POAS > 150 %, maximalizovať), **High Potentials** (marža, málo dát, škálovať),
  **Low Score** (udržiavací rozpočet), **Sleepers** (nikdy nepropagované, kontrolovaný test).
- **Re-skórovanie raz za 1–2 týždne, nie denne** — kampane sa musia stihnúť stabilizovať.
- **Backend nájde, čo Ads nevidí:** položky s organickými predajmi, no bez rozpočtu, vedia po zafinancovaní
  priniesť citeľný podiel tržieb bez kanibalizácie Cash Cows. Spolu s konsolidáciou rozdrobenej štruktúry do
  rádovo menšieho počtu kampaní to znamená **výrazne nižšiu útratu pri rovnakom raste tržieb a marži**.
- **Segmentácia ochudobní malé segmenty o signál** → riešením je zdieľaný bidding: v SA360 Multi-Target Portfolio
  (jedno portfólio, vlastný cieľ na podskupinu; prínos, ktorý k nemu uvádza Google, je súčet viacerých vplyvov).
- **Ako u nás (Google Ads bez SA360):** portfóliová stratégia zdieľa dáta, no má **jeden cieľ**. Spájaj do portfólia
  segmenty s podobným cieľom; samostatný cieľ daj len tam, kde je rozdiel zásadný a kampaň má sama dosť konverzií
  (prah 30 pre tCPA / 50 pre tROAS mesačne z `CLAUDE.md`). Pri e-shopoch segmenty cez custom labels podľa marže / POAS (Mergado),
  „Sleepers" hľadaj v backende alebo GA4 (predávajú, ale v Ads nemajú zobrazenia).

### Dĺžka učenia: až ~50 konverzií alebo 3 konverzné cykly, nie týždne

Hranica je zo znenia oficiálnej nápovede Googlu z 09/2026; Google článok medzičasom prepísal (overené 30. 12. 2026).

- **Čo Google píše dnes** (nápoveda „About Smart Bidding learning“):
  - Stav „Učenie“ spúšťajú len **nová alebo znova zapnutá stratégia, zmena zloženia stratégie** (pridané či
    odobraté kampane, skupiny, slová) a **výrazná zmena konverzných cieľov**. Trvá najviac 7 dní.
  - **Zmena rozpočtu, cieľa, kreatív ani cielenia učenie nespúšťa** a históriu nemaže; prejaví sa v najbližšej aukcii.
  - Výkon sa po zmene cieľa usadzuje **1–2 konverzné cykly**; vyhodnocovať potom za 2 cykly alebo 2 týždne,
    podľa toho, čo je dlhšie. Viac zmien cieľa v jednom cykle Google neodporúča.
  - „50 konverzií alebo 3 cykly“ v článku už nie je.
- **Štandard nástroja ostáva opatrnejší:** výsledok zmeny stratégie, cieľa alebo konverzného cieľa sa vyhodnocuje
  po **~50 konverziách alebo 3 konverzných cykloch**, pri dostatku historických dát skôr. Nie je to citát Googlu:
  pri malých objemoch je 1–2 cykly často pár dní a pár konverzií. Je to **horná hranica, nie podmienka**. Čakacie
  doby v playbooku biddingu sa nemenia.
- **Dôvod krokov do 20 % a čakania nie je „reštart učenia“**, ale to, že sa výkon po zmene usadzuje a výsledok sa
  dovtedy nedá posúdiť.
- **Ako to čítať:** čas do vyhodnotenia odhaduj z **konverzií a dĺžky konverzného cyklu kampane**, nie z kalendára.
  Prakticky: `odhad ≈ min(50 / denné konverzie, 3 × konverzný cyklus)` v dňoch. Konverzný cyklus zisti
  z oneskorenia konverzií (`segments.conversion_lag_bucket`, prípadne „Days to conversion“ v UI).
  - E-shop s 5 konverziami denne a lagom 1–2 dni: rádovo dni až týždeň.
  - Lead gen s 10 konverziami mesačne a cyklom 14 dní: 3 cykly ≈ 6 týždňov, 50 konverzií ≈ 5 mesiacov — teda
    počítaj skôr s mesiacom a pol a viac, nie s „dvomi týždňami“.
- **Kedy vyhodnocovať a meniť:** ďalšiu zmenu stratégie alebo cieľa rob až po uplynutí tohto odhadu, nie po
  fixných 14 dňoch. Výnimka: kampaň je zjavne nefunkčná (viď zábrany v playbooku `bidding-strategy-selector`).
- **Malé objemy (SK/CZ):** ak kampaň nedá ani ~50 konverzií za 2–3 mesiace, prvá cesta je **konsolidácia kampaní**
  (menej kampaní, spoločné portfólio), aby sa učenie vôbec dokončilo. Niekedy sa radí aj
  optimalizáciu na akciu vyššie vo funneli (pridanie do košíka, začatie objednávky). **U nás je to len vedomá výnimka, nie štandard:** mäkká
  akcia v biddingu nafukuje počet konverzií a Smart Bidding sa učí na slabšom signáli (bidding playbook,
  „KRITICKÉ: add-to-cart“; `budget_advisor.py` ju z verdiktu vyradí a pri kampani na ňu upozorní). Ak ju používateľ
  schváli: nákup ostáva primárny, mäkká akcia bez plnej hodnoty košíka (inak nafúkne aj ROAS), dôvod a dátum do
  logu klienta a po dosiahnutí prahu na nákupoch späť na sekundárnu. Pri lead gene sa na mäkké akcie (klik na
  telefón či e-mail) neprepína: problém je tam kvalita, nie objem (OCT).
  **Hranica „mikrokonverzia do 10 % klikov“, ktorá sa niekedy uvádza, nie je dôkaz kvality:** košík má
  na e-shopoch bežne jednotky percent klikov, a predsa v kampaniach s košíkom
  ako primárnou akciou pripadá na jeden nákup rádovo desať aj viac košíkov. Malému lead genu nepomôžu ani kliky na kontakt:
  objem ostáva hlboko pod prahom. Ladí to s naším prahom 30 (tCPA) / 50
  (tROAS) konverzií mesačne z `CLAUDE.md`.
- **PMax:** Google v článku o zmene konverzných cieľov dopĺňa, že PMax môže potrebovať dlhšie, ak väčšina
  návštevnosti nejde zo Search alebo Shoppingu (Display, YouTube, Discover).
- **Sezóna:** novú stratégiu alebo nový konverzný cieľ nespúšťaj tesne pred Q4. Rátaj späť od Black Friday
  s odhadom učenia vyššie; pri nízkoobjemových účtoch to znamená zmenu najneskôr v septembri.
- **Pre klienta:** namiesto „učenie trvá 2–3 týždne“ hovor „výsledok zmeny vyhodnotíme, keď kampaň nazbiera zhruba
  50 konverzií alebo prejde tromi nákupnými cyklami, podľa toho, čo príde skôr“ a uveď konkrétny odhad pre jeho
  objem. Googlu túto hranicu nepripisuj (viď vyššie).

### Ciele podľa inkrementality, nie podľa vykázaného ROAS

Čísla nižšie sú orientačné, z modelovania marketingového mixu na väčších trhoch.

- **Princíp:** tROAS/tCPA nastav tak, aby kampaň bola zisková na **inkrementálnej** úrovni:
  `inkrementálny ROAS ≈ vykázaný ROAS × IF` (incrementality factor). Google potom hľadá objem nad týmto prahom —
  „nestropujeme útratu, stropujeme neefektivitu".
- **Orientačné IF z MMM:** Google Non-Brand okolo **0,6**, Google Brand okolo **0,25–0,3**, akvizičné kampane
  na sociálnych sieťach okolo 1. Brand s ROAS 15x je teda inkrementálne skôr okolo 4x. Odhady sa medzi zdrojmi
  líšia (pri brande aj smerom k jednotkám percent), ber to ako smer, nie presné číslo.
- **Ako použiť u nás:** vlastné IF pre SK/CZ klientov nemáme (žiadne MMM ani geo testy). Prakticky to znamená:
  brand ROAS nesčítavaj s non-brand pri hodnotení „ako sa darí Google Ads", pri rozhodovaní o škálovaní pozeraj
  na non-brand / ACQ časť zvlášť a pri klientoch s veľkým brand podielom zváž holdout test brand kampane. Odhad
  bez testu (potrebný IF, dni, keď kampane stáli) dáva `scripts/incrementality.py estimate`, či by
  sa test oplatil, `plan` (oboje vo vývoji, sekcia nižšie).

### Inkrementalita: ako ju merať a čo z toho platí u nás

- **Kde je rozdiel vykázané / skutočné najväčší:** brand 2–4×, remarketing 1,5–3×, PMax s brandom 1,3–2×; non-brand
  Search a Shopping malý (orientačne). Podľa staršej štúdie Googlu organika väčšinu platených kliknutí nenahradí
  (priemer, kliknutia, nie nákupy).
- **Meranie:** kampaň vypnúť v časti regiónov (geo holdout) alebo v časti týždňov a porovnať **obrat e-shopu**, nie
  konverzie v Ads. Conversion Lift od Googlu je pre veľké účty (~30 000 $/mes.+, cez zástupcu).
- **Objem:** odporúča sa aspoň pár stoviek konverzií v testovanej skupine za okno, 4–8 týždňov, mimo sezóny.
  **Na malých účtoch:** jednotlivá kampaň sa zmerať nedá, použiteľný geo test vychádza len pre skupinu kampaní
  (aj pri 8 týždňoch vychádza IF len s presnosťou okolo ±0,2, čo stačí na hrubý smer, nie na jemné rozhodnutie).
  Brand sa nezmeria ani tam, kde mu Ads pripisuje veľkú časť nákupov: GA4 mu ich pripisuje len zlomok.
- **Lacný signál bez testu:** pomer konverzií, ktoré kampani pripisuje Ads, k nákupom, ktoré jej pripisuje GA4
  (orientačne brand niekoľkonásobok, ostatné kampane 1,3–1,7×). Vysoký pomer neznamená nízku inkrementalitu, ale ukazuje, kde je
  vykázaný ROAS najviac postavený na pripisovaní. Report z `incrementality.py plan` ho uvádza pri každej kampani.
- **Bez testu (u nás hlavná cesta):** **potrebný IF = bod zvratu ÷ ROAS v Ads**, teda aká časť vykázaných tržieb
  musí byť naozaj vďaka kampani, aby sa reklama zaplatila. Nepotrebuje predpoklad o IF. Pri brande s ROAS v stovkách stačí
  okolo 1 %: inkrementalitu netreba merať, len brand nemiešať s ostatnými kampaňami. Pásma
  vyššie sú len scenár na porovnanie, nie interval pravdepodobnosti. Dni, keď kampane stáli, dávajú len
  indície (krátke, nenáhodné, často zmiešané so zmenou webu); použiť až po overení v logu.
- **Výsledok testu sa používa ako IF:** cieľ tROAS nastaviť tak, aby bola kampaň zisková pri `ROAS × IF`; IF
  obnovovať raz za 3–12 mesiacov.
- **Stratégia podľa kvadrantu výrazov** (konkurencia × objem): vysoký objem + nízka konkurencia → max. impression
  share; vysoký objem + vysoká konkurencia → tROAS; nízky objem → manuálne/obmedzené CPC. Na SK/CZ s malými
  objemami narazí na prah 50 konverzií mesačne pre tROAS z `CLAUDE.md` — manuálne CPC v malých kvadrantoch je tu
  realistickejšie než tROAS.
- **Brand: Max Clicks so stropom CPC**, nie tROAS (pri RTN s nižším stropom než pri ACQ). Pri prekryve brandu
  s bežnými slovami Brand DSA s tCPA (orientačne 5–15 $).

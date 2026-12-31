---
name: google-ads-gdn-campaigns
description: Plánovanie, štruktúrovanie a setup obsahových kampaní v Google Display Network (GDN) — od 2026 primárne ako kanál GDN v Demand Gen (samostatné Display kampane končia, skill obsahuje výnimky a migráciu bežiacich Display kampaní) — vrátane voľby formátov (Responsive Display Ads, nahrané bannery), funnel architektúry, biddingu, cielenia (audiences, kontextové, placements), vylúčení (appky, MFA weby, nevhodný obsah), frequency cappingu, dynamického remarketingu a kreatívnych best practices. Použi vždy, keď používateľ rieši čokoľvek okolo obsahovej siete, display reklám, bannerov, GDN, remarketingu cez display, responzívnych obsahových reklám, alebo aj keď hovorí "bannery", "obsahová kampaň", "display kampaň", "RDA", "dynamický remarketing", "where ads showed report", "bannerová slepota", alebo pýta "ako nastaviť GDN" či "aké vylúčenia použiť v display". Použi aj keď používateľ explicitne nepýta plný setup — kedykoľvek sa téma dotkne GDN alebo display reklamy v Google Ads, otvor tento skill.
---

# Google Ads — Obsahové kampane (GDN)

Skill na profesionálne plánovanie, štruktúrovanie a setup obsahových kampaní v Google Display Network. Pokrýva voľbu formátu, funnel architektúru, bidding, cielenie, vylúčenia, dynamický remarketing a kreatívne best practices.

> ## ⏳ Samostatné Display kampane končia — nová kampaň na GDN je Demand Gen
>
> Google 26. 5. 2026 oznámil, že typ kampane **Display** zaniká a GDN sa stáva kanálom vnútri **Demand Gen**
> (popri YouTube, Discover, Gmaile a Mapách). Migračný nástroj je v účtoch od júna 2026, zvyšné Display kampane
> Google zmigruje sám do 2027; koniec tvorby nových Display kampaní neoficiálne január 2027 (Google presný dátum
> neuviedol). Detail a checklist migrácie: `references/gdn-tactics.md`, sekcie *Nová
> kampaň: Display alebo Demand Gen?* a *Koniec samostatných Display kampaní*.
>
> **Default pre novú kampaň: Demand Gen** (skill `google-ads-demand-gen-campaigns`) s kanálom GDN zapnutým
> v channel controls; pri novej Demand Gen kampani je GDN predvolene vylúčený. Klasickú Display kampaň stavaj
> len pri jednej z výnimiek:
> 1. klient má **HTML5 alebo third-party bannery** (adserver), v Demand Gen ohlásené až na koniec 2026,
> 2. čistý brandingový nákup na **vCPM** alebo **pay-for-conversions**,
> 3. kampaň potrebuje **vlastné vylúčenia obsahu** odlišné od zvyšku účtu (v Demand Gen sú len na úrovni účtu).
>
> V Demand Gen **nie je** Manual CPC, vCPM, pay-for-conversions, úpravy ponúk (zariadenia, čas, sezónnosť),
> portfóliové stratégie ani režim Pozorovanie pre publiká (ostáva len pri demografii). Najbližšia náhrada Manual CPC
> je Target CPC. Nastavenia z tohto skillu, ktoré Demand Gen nemá, sú nižšie označené **(len Display)**. Cielenie,
> vylúčenia, kreatívne pravidlá a remarketingová logika platia pre GDN kanál v Demand Gen rovnako.
>
> **Bežiaca Display kampaň:** migráciu naplánuj podľa checklistu v `references/gdn-tactics.md` (migračný nástroj
> prenesie 42 dní histórie, je nevratný, kampaň dostane v názve `#2`, reklamy idú znova na schválenie).

## Ako tento skill používať

Keď používateľ príde s požiadavkou na GDN kampaň, **postupuj v tomto poradí**:

1. **Zisti obchodný cieľ** — predaj, leady, návštevnosť, alebo povedomie. Bez toho nevieš zvoliť bidding ani formát.
2. **Zisti fázu lievika a publikum** — ide o studené publikum (TOFU), zvažujúcich (MOFU), alebo retargeting/remarketing (BOFU)?
3. **Zvoľ typ kampane** — nová kampaň je Demand Gen s kanálom GDN (pokrýva GDN, YouTube vrátane Shorts, Discover, Gmail a Mapy). Klasická Display kampaň len pri výnimke z úvodu skillu; výnimku v návrhu pomenuj.
4. **Zisti rozpočet, trh, kreatívne assety** — má klient hotové bannery? Aké veľkosti? Má videá (dajú sa pridať do RDA)? Aký trh a denný budget? Over aj `clients/[klient]/creatives/gdn/` — ak tam klient nahral súbory, zaeviduj ich v návrhu a do účtu ich nahraj až po schválení návrhu používateľom cez `AssetService` (rovnaký princíp ako pri textových assetoch, len s `ImageAsset`), inak si obrázky vyžiadaj. Keď klient dodá len fotky, obrázky aj nahrávané bannery v pevných rozmeroch (300×600, 300×250, 728×90…) zloží command `/bannery` (`operations/playbooks/bannery-skill.md`, kanál `gdn`; vzhľad sa vyberá číslom v knižnici `operations/bannery/sablony.html`, ukáž ju používateľovi).
5. **Až potom navrhni štruktúru** — kampane, ad groups, bidding, cielenie, vylúčenia.

Ak používateľ nezadal niektorú z týchto vecí, **opýtaj sa** skôr ako začneš navrhovať.

Pre pokročilé taktiky viď `references/gdn-tactics.md` (destilát).

---

## 1. Klasická Display kampaň, alebo Demand Gen s kanálom GDN

Toto je prvé rozhodnutie. Od oznámenia konca Display kampaní (úvod skillu) je odpoveďou takmer vždy Demand Gen:

| Scenár | Odporúčanie |
|---|---|
| Lacný široký zásah (TOFU), awareness | **Demand Gen** s kanálom GDN (bidding Max. kliknutia alebo Target CPC). **Display na vCPM** len pri výnimke 2 (čistý brandingový nákup). |
| Dynamický remarketing (e-commerce, produktový feed) | **Demand Gen** s pripojeným Merchant Center a kanálom GDN |
| Konverzná kampaň s kvalitným vizuálom | **Demand Gen** |
| Omnichannel (GDN + YouTube + Gmail + Discover + Mapy) | **Demand Gen**, kanály cez channel controls |
| HTML5 / third-party bannery z adservera | **Display** (výnimka 1), migrácia keď Demand Gen podporu dostane |
| Vlastné vylúčenia obsahu len pre túto kampaň | **Display** (výnimka 3) |

Návrh Demand Gen kampane rob podľa skillu `google-ads-demand-gen-campaigns`; z tohto skillu prevezmi cielenie
(sekcia 5, krok 3), vylúčenia (krok 4), kreatívne pravidlá (sekcia 6; logo v Demand Gen len štvorcové, pomery a počty podľa `references/demand-gen-tactics.md`) a remarketingovú logiku. Strop frekvencie (krok 5) Demand Gen nemá (skill `google-ads-demand-gen-campaigns`, „Frekvencia“). Zvyšok tohto
skillu sa týka klasickej Display kampane pri výnimke a bežiacich Display kampaní pred migráciou.

---

## 2. Formáty reklám

### Responzívne obsahové reklamy (RDA) — default voľba

RDA sú predvolený a najvýkonnejší GDN formát. Nahráš podklady a strojové učenie generuje kombinácie:

- **Obrázky:** až 15 ks (landscape 1200×628, štvorcový 1200×1200, logo 1200×300)
- **Krátke nadpisy:** až 5 ks (max 30 znakov, bez interpunkcie na konci)
- **Dlhý nadpis:** 1 ks (max 90 znakov)
- **Popisy:** až 5 ks (max 90 znakov)
- **Logá:** minimálne 1 landscape + 1 štvorcové
- **Videá:** až 5 YouTube videí — **vysoko odporúčané**, algoritmus vďaka nim zobrazí reklamy aj v natívnych video slotoch a výkon výrazne rastie

**Pravidlo:** vždy nahraj maximum podkladov. RDA s plným setom assetov dosahujú v priemere o ~10 % viac konverzií.

### Nahrané grafické reklamy (Uploaded Display Ads)

Tradičné bannery (JPG, PNG, GIF, HTML5) so 100 % kontrolou nad dizajnom. Nevyhnutné, ak klient vyžaduje prísnu vizuálnu konzistenciu (napr. launch kampane s brand manuálom).

**Povinné veľkosti pre plné pokrytie:**
- Desktop: 300×250, 728×90, 160×600, 336×280
- Mobil: 300×250, 320×50, 320×100
- Univerzálne: 300×600

**Oddelenie formátov:** RDA a nahrané bannery dávaj do **separátnych ad groups** — inak nevieš vyhodnotiť, ktorý formát prináša lepší výkon.

---

## 3. Funnel architektúra (TOFU / MOFU / BOFU)

Kampane **vždy oddeľuj podľa fázy lievika**. Miešanie publík a cieľov v jednej kampani znižuje schopnosť algoritmu učiť sa.

### TOFU — Awareness (studené publikum)

- **Cieľ:** masívny lacný zásah, plnenie horného lievika
- **Formáty:** RDA (s videami ak sú dostupné)
- **Bidding:** Maximize Clicks pre získanie prvých dát (v Demand Gen aj Target CPC); viewable CPM (vCPM) **(len Display)**
- **Cielenie:** Affinity audiences, Topics, Custom Segments (URL konkurentov, záujmové kľúčové slová)
- **KPI:** Impressions, Reach, CTR, CPM
- **Frequency cap (len Display):** 3–5 zobrazení / deň / user

### MOFU — Zvažovanie

- **Cieľ:** edukácia, prehĺbenie záujmu
- **Formáty:** RDA s benefit-oriented textami
- **Bidding:** pri cieli návštevnosť Maximize Clicks; pri konverznom cieli Maximize Conversions / Conversion Value bez cieľa. Na tCPA až po nameraných 30 konverziách za 30 dní (brána B4 plánu rozbehu), nie po kalendári
- **Cielenie:** In-market audiences, Custom Intent (search history kľúčové slová), **Observation mode** na nové segmenty **(len Display)** — 2–4 týždne test, potom presun najlepších do Targeting mode; v Demand Gen namiesto toho nové segmenty v samostatnej reklamnej skupine
- **KPI:** CTR, engagement rate, micro-konverzie (formulár, pridanie do košíka), asistované konverzie

### BOFU — Remarketing a konverzia

- **Cieľ:** dokonverzia návštevníkov a zákazníkov
- **Formáty:** RDA + dynamický remarketing (s produktovým feedom pre e-commerce)
- **Bidding:** nová kampaň v Demand Gen (aj s kanálom GDN) štartuje **vždy bez cieľa** (Maximize Conversions / Conversion Value); Target CPA od nameraných 30, Target ROAS od 50 konverzií za 30 dní. Štart rovno s cieľom podľa očakávaného objemu pripadá do úvahy len pri klasickej Display kampani (výnimky v sekcii 1)
- **Cielenie:** Website visitors (segmentované: product page / cart / checkout abandoneri), Customer Match (CRM), YouTube viewers
- **KPI:** Konverzie, CPA, ROAS, View-through conversions (VTC)
- **Dynamický remarketing (e-commerce):** bezpodmienečne pripoj **produktový feed z Google Merchant Center**. Systém zobrazí používateľom presne tie produkty, ktoré si prezerali. Bez feedu je remarketing generický a výrazne slabší.

**Kritické:** Remarketing drž **vždy v separátnej kampani** od prospectingu. Inak Google alokuje väčšinu budgetu na lacné remarketingové konverzie a prospecting umrie.

### View-through conversions (VTC) — vždy ich sleduj

Display bannery málokedy generujú priame kliknutia a okamžité konverzie. Typický pattern: používateľ vidí banner → o 1–3 dni vyhľadá značku → konvertuje cez Search alebo direct. Stĺpec **"View-through conversions"** tento prínos zachytí. Bez neho GDN kampaň pôsobí ako strata peňazí, aj keď reálne asistuje konverziám. Pri prezentácii klientovi toto vždy vysvetli.

---

## 4. Štruktúra kampaní a reklamných skupín

### Na úrovni kampaní — čo oddeľovať

| Čo oddeliť | Prečo |
|---|---|
| **Remarketing vs. Akvizícia** | Radikálne odlišné správanie, CVR, CPA. Bez oddelenia algoritmus zabije prospecting. |
| **Brand vs. Non-brand** | Iná pridaná hodnota, iný budget. |
| **Podľa typu cielenia** (audiences vs. topics vs. placements) | Lepšia kontrola nad budgetom a výkonom. |
| **Podľa geo/trhu** | SK vs. CZ vs. AT majú iné CPM, inú konkurenciu. |

**Antipattern:** príliš veľa malých kampaní s drobným budgetom. Smart Bidding s cieľom potrebuje aspoň **30 konverzií mesačne na kampaň (tCPA), resp. 50 (tROAS)**. Začni s 2–4 kľúčovými kampaňami a rozširuj až po výsledkoch.

### Na úrovni ad groups

- **Úzke tematické zameranie** — jedna ad group = jedna téma/segment + jeden reklamný message.
- **Oddelenie RDA vs. uploaded bannery** — do separátnych ad groups pre čisté vyhodnotenie.
- **Observation → Targeting workflow (len Display):** nové publiká pridaj najprv v režime Observation na 2–4 týždne. Keď preukážu dobré dáta, presuň najlepšie do režimu Targeting alebo im vytvor vlastné ad groups s prispôsobeným posolstvom.

**Cieľový vek:** ak ho brief má (pole „Cieľový vek“ a `target_age` v
`operations/daily-check-config.json`), nastav ho pri zakladaní, nie až po spustení. V Displayi sa vek vylučuje kritériom veku na skupine (vylúčené vekové skupiny).
Pri optimalizovanom cielení zapni „nerozširovať demografiu“ (`ad_group.exclude_demographic_expansion`), inak ho Google
berie len ako signál. Kontrola po spustení: `/display-video-review`, sekcia 7.

### Príklad pomenovania

Naming konvenciu generuj podľa skillu `google-ads-naming-conventions`.

```
[typ]_[ciel]_[strategia]_[lokalita]_[produkt-alebo-publikum][_casovy-ramec, len pri ohraničenej kampani]
napr. d_aware_cpm_sk_affinity-domov-dekor
napr. d_conv_maxconv_sk_remarketing-opusteny-kosik
napr. d_lead_maxconv_sk_in-market-zdravie
```

---

## 5. Setup krok za krokom

### Krok 1 — Cieľ a typ kampane
Vyber obchodný cieľ (Sales, Leads, Traffic, Awareness) → Google predvyberie relevantné formáty a bidding stratégie. Typ kampane = Demand Gen s kanálom GDN; Display len pri výnimke z úvodu skillu.

### Krok 2 — Rozpočet a bidding
- **Denný budget:** Google ho môže v špičkových dňoch prekročiť až o 100 %, ale mesačne nepresiahne denný budget × 30,4.
- **Bidding podľa fázy:**
  - TOFU: Maximize Clicks alebo Target CPC (Demand Gen), vCPM len Display
  - MOFU: Maximize Clicks pri cieli návštevnosť; pri konverznom cieli Maximize Conversions bez cieľa, tCPA až od nameraných 30 konverzií za 30 dní
  - BOFU: v Demand Gen štart vždy Maximize Conversions / Conversion Value bez cieľa, Target CPA od nameraných 30 a Target ROAS od 50 konverzií za 30 dní (`operations/playbooks/bidding-strategy-selector-skill.md`); pri lead gene tCPA len s offline konverziami alebo overenou kvalitou dopytov
- **Fáza učenia:** stav „Učenie“ pri Smart Biddingu podľa Google (overené 30. 12. 2026) trvá najviac 7 dní, výkon sa potom usadzuje 1–2 konverzné cykly. Náš štandard na vyhodnotenie je opatrnejší: **~50 konverzií alebo 3 konverzné cykly**, čo príde skôr. Pri vyšších objemoch to býva **7–14 dní**, pri SK/CZ nízkych objemoch aj niekoľko týždňov (detail: `references/bidding-tactics.md`, sekcia *Dĺžka učenia*). Počas rozbehu cieľ ani stratégiu nemeň vôbec, rozpočet najviac o 20 % a nikdy nie oboje naraz (`operations/playbooks/rozbeh-kampane-skill.md`), inak nevieš, ktorá zmena čo spôsobila. Učenie reštartuje len nová stratégia, zmena zloženia stratégie a zmena konverzných cieľov, rozpočet ani cieľ nie. Plný výkon často nastupuje až po 60–90 dňoch.

### Krok 3 — Cielenie

**Na ľudí (Audience targeting):**
- Affinity (záujmy) — TOFU
- In-market (nákupný zámer) — MOFU/BOFU
- Custom Segments (vlastné — URL konkurentov, search history keywords) — MOFU
- Life Events (životné udalosti) — TOFU/MOFU pri relevantných vertikálach
- Detailed Demographics (vzdelanie, vlastníctvo nehnuteľnosti, rodinný stav) — spresnenie
- Remarketing lists + Customer Match (CRM) — BOFU
- Dynamický remarketing s produktovým feedom — BOFU e-commerce

**Na obsah (Content targeting):**
- Keywords — kontextové kľúčové slová (stránky s týmto obsahom)
- Topics — tematické kategórie stránok
- Placements — konkrétne weby a YouTube kanály (najprísnejšia kontrola)

**Demografické vrstvy (spresnenie ktorejkoľvek metódy):**
- Vek, pohlavie, rodičovský stav — Google určuje z Google účtu a správania, **nie je to 100 % presné**. Cieľ na "neznáma" skupinu nevylučuj — inak prídeš o značnú časť zásahu (Google nevie zaradiť všetkých používateľov).
- Príjmová úroveň — na Slovensku, v Česku a Maďarsku ju Google neurčuje (100 % „neurčené“), pre tieto trhy ju nenavrhuj.

**Policy brána pred návrhom publík.** Pozri v briefe pole „Citlivá vertikála“. V citlivých kategóriách (zdravie, financie a ďalšie podľa zásad Googlu o personalizovanej reklame) Google zakazuje zoznamy vytvorené inzerentom: remarketing, Customer Match a vlastné podobné publiká. Vtedy navrhuj len segmenty Googlu, vlastné segmenty podľa hľadania a demografiu (`operations/playbooks/audience-review-skill.md`, „Policy pred výkonom“). Remarketingový zoznam musí mať aspoň 100 aktívnych používateľov za 30 dní a plniť sa, Customer Match nemá byť starší ako pol roka (`scripts/audience_review.py`).

### Kombinačné stratégie cielenia

Cielenia sa dajú kombinovať pre presnejší zásah. Najpoužiteľnejšie kombinácie:

| Kombinácia | Kedy použiť | Výsledok |
|---|---|---|
| **Keywords + Placements** | Chceš sa zobrazovať na veľkých všeobecných portáloch, ale len pri relevantných článkoch | Presný web + relevantný kontext. Ideálne keď neexistujú úzko zacielené weby na tému. |
| **Placements + negatívne keywords** | Konkrétny web, ale s obsahom, ktorý s tebou nesúvisí | Zobrazíš sa na všetkých podstránkach okrem tých s vylučujúcim slovom (napr. dovolenkový portál okrem článkov o Chorvátsku). |
| **Topics + Keywords** | Chceš príbuzné weby (Topics) + presné miesto na nich (Keywords) | Užší a relevantnejší zásah ako samotné Topics. |
| **Topics + negatívne keywords** | Tematické weby bez nežiaduceho kontextu | Napr. auto weby okrem článkov o nehodách (vylúč "nehody", "autonehody"). |
| **Izolácia výkonných placements** | Po čase bežania kampane | Najviac konvertujúce automatické umiestnenia presuň do separátnej ad group ako spravované placements s vlastnou (odvážnejšou) kreatívou a vyšším bidom. |

**SK trh — kritické varovanie:** s kombinovaním to neprežeň. Čím viac podmienok cielenia naraz (úzke placements + keywords + demografia), tým menší zásah. **Na malom slovenskom internete sa príliš úzko cielená reklama nemusí zobrazovať takmer vôbec** — málo zobrazení, ešte menej kliknutí. Začni jednoduchšie, otestuj, a zužuj až podľa dát. Jedna ad group = ideálne jedna primárna metóda cielenia.

### Kuratórsky výber targeting segmentov podľa vertikál

Nižšie sú **najčastejšie používané segmenty pre typické vertikály** ako rýchla referencia. Pre **konkrétne Category ID** alebo pre vertikálu, ktorá tu nie je, použi skill `google-ads-targeting-library` — prehľadá kompletnú oficiálnu Google taxonomiu (Affinity, In-market, Life Events, Topics, Demographics) a vráti presné ID.

#### Affinity audiences (TOFU — záujmové skupiny)

| Vertikála | Odporúčané Affinity segmenty |
|---|---|
| **Beauty / Kozmetika** | Beauty Mavens, Fashionistas, Shopaholics, Health & Fitness Buffs |
| **Zdravotníctvo** | Health & Fitness Buffs, Wellness, Pharmacy |
| **Auto** | Auto Enthusiasts, Car Buyers (New/Used), Performance Vehicle Enthusiasts |
| **Nehnuteľnosti** | Home Decor Enthusiasts, DIY Enthusiasts, Real Estate |
| **E-commerce (general)** | Shopaholics, Value Shoppers, Bargain Hunters |
| **B2B / Technológie** | Business Professionals, Technophiles, Heavy Social Media Users |
| **Gastro / Food** | Cooking Enthusiasts, Foodies, Coffee Shop Regulars, Fast Food Cravers |

#### In-market audiences (MOFU/BOFU — aktívny nákupný zámer)

| Vertikála | Odporúčané In-market segmenty |
|---|---|
| **Beauty / Kozmetika** | Beauty Products & Services > Skin Care, Hair Care, Cosmetics, Beauty Services |
| **Zdravotníctvo** | Health > Health Conditions & Concerns, Medical Services, Vision Care |
| **Auto** | Autos & Vehicles > Motor Vehicles (New/Used), Auto Parts & Accessories, Auto Repair & Maintenance, Vehicle Insurance |
| **Nehnuteľnosti** | Real Estate > Residential Properties (For Sale/Rent), Commercial Properties, Moving & Relocation |
| **E-commerce (general)** | Apparel & Accessories, Consumer Electronics, Home & Garden, Gifts & Occasions |
| **B2B / Technológie** | Business Services > Business Technology, Advertising & Marketing, Accounting & Finance, Enterprise Software |
| **Gastro / Food** | Food & Groceries > Cooking Ingredients, Meal Kits, Organic Food |

#### Life Events (životné udalosti — silný intent)

| Životná udalosť | Kedy použiť |
|---|---|
| **Sťahovanie** | Nehnuteľnosti, nábytok, home decor, e-commerce so zariadením domácnosti |
| **Svadba** | Beauty, fotograf, catering, event venues, oblečenie |
| **Nové zamestnanie** | Auto (prvý auto), finančné služby, oblečenie/business fashion |
| **Absolvent školy** | Auto, nehnuteľnosti (prvý byt), technológie, bankové produkty |
| **Nové bábätko / tehotenstvo** | Baby produkty, zdravotníctvo, poistenie, auto (rodinné) |

#### Topics (kontextové cielenie na obsah stránok)

| Vertikála | Odporúčané Topics |
|---|---|
| **Beauty / Kozmetika** | Beauty & Fitness > Face & Body Care, Hair Care, Fitness |
| **Zdravotníctvo** | Health > Health Conditions, Medical Facilities & Services, Pharmacy |
| **Auto** | Autos & Vehicles > Motor Vehicles, Vehicle Brands, Parts & Services |
| **Nehnuteľnosti** | Real Estate > Real Estate Listings, Property Development, Home & Garden |
| **B2B** | Business & Industrial > Business Services, Advertising & Marketing, Business Finance |
| **Gastro** | Food & Drink > Cooking & Recipes, Restaurants, Food & Grocery Retailers |

#### Detailed Demographics (spresnenie publika)

| Segment | Použitie |
|---|---|
| **Vlastníctvo nehnuteľnosti** (Homeowners / Renters) | Nehnuteľnosti, home improvement, poistenie |
| **Rodinný stav** (Parents / Not Parents) | Detské produkty, rodinné autá, family-oriented služby |
| **Vzdelanie** (University degree) | B2B premium, finančné služby |
| **Príjmová úroveň** (v SK, CZ a HU nedostupná) | Luxury segmenty, premium služby na trhoch, kde ju Google určuje |

#### Custom Segments — ako ich správne stavať

Custom Segments sú **najsilnejší nástroj pre MOFU**, lebo kombinuješ signály:

- **Search-based:** zadaj kľúčové slová, ktoré tvoje cieľové publikum vyhľadáva na Google (vrátane konkurenčných brandov). Napr. pre auto klienta: "predaj áut bratislava", "ojazdené autá" a názvy najväčších autobazárov na trhu.
- **URL-based:** zadaj URL konkurentov alebo relevantných stránok v odvetví. Napr. pre beauty: weby najväčších e-shopov s kozmetikou a lifestylový magazín.
- **App-based:** zadaj appky, ktoré tvoje publikum používa. Napr. pre fitness: MyFitnessPal, Strava.

**Tip pre SK trh:** zadávaj kľúčové slová v slovenčine AJ v češtine — veľa SK používateľov vyhľadáva v CZ jazyku.

#### Poznámka pre neštandardných klientov

Ak klient patrí do vertikály, ktorá nie je v tabuľkách vyššie (napr. priemysel, vzdelávanie, cestovný ruch, právne služby, finančné služby), použi skill `google-ads-targeting-library` — prehľadá kompletnú oficiálnu Google taxonomiu a vráti konkrétne Category ID. Tabuľky vyššie pokrývajú len najčastejšie agentúrne vertikály ako rýchlu referenciu.

**Optimized Targeting — pozor:**
Je predvolene **zapnuté** a hľadá konverzie mimo vybraných segmentov. Pri budovaní povedomia (TOFU) môže pomôcť. Pri **remarketingových a BOFU kampaniach ho vždy vypni** — inak algoritmus minie budget na nesúvisiace publikum a znehodnotí remarketing.

### Krok 4 — Vylúčenia (kriticky dôležité pre GDN)

GDN bez vylúčení je ako otvorený kohútik — peniaze tečú na nekvalitný inventár. **Tieto vylúčenia aplikuj vždy pri klasickej Display kampani.** Pri kanáli GDN v Demand Gen plošné vylúčenie aplikácií najprv posúď: platí pre celý účet a zobrazovanie Demand Gen môže výrazne obmedziť (skill `google-ads-demand-gen-campaigns`, kanály; `operations/playbooks/ppc-audit-skill.md`, 8.4).

**Vylúčenie mobilných aplikácií (must-have):**
Predídeš plytvaniu na "omylné" prekliky v hrách a appkách (často desiatky % budgetu). Možnosť "All Apps" sa medzi 140 kategóriami **nedá nájsť priamo** — treba zadať manuálne **tri kódy naraz**, ktoré vylúčia všetky aplikácie:

```
mobileappcategory::60000
mobileappcategory::60500
mobileappcategory::69500
```

Zadaj ich do vylúčenia umiestnení na úrovni kampane, alebo v rozhraní ako zdieľaný zoznam na úrovni účtu (aplikuje sa na všetky kampane naraz). **Cez API ide len úroveň kampane** (`campaign_criterion`, `negative = true`, `mobile_app_category` = `mobileAppCategoryConstants/60000`, `/60500`, `/69500`; overené pri Display a Demand Gen 31. 12. 2026). Na úrovni účtu (`customer_negative_criterion`) API všetky tri kódy odmietne a prijme len podkategórie (`references/google-ads-api-updates.md`); Video kampane API neupraví, tam kódy zadá človek v rozhraní (potrebné len pri partneroch videa). Či zdieľaný zoznam v rozhraní kódy na úrovni účtu prijme, je neoverené. Alternatíva: v Content Suitability zruš výber kategórií aplikácií — ale manuálne odklikať 140 kategórií je zbytočne zdĺhavé, tri kódy sú rýchlejšie.

**Vylúčenie nevhodného obsahu:**
Content exclusions — vulgarizmy, tragédie, citlivé témy, sexuálne narážky. Chráni značku pred negatívnou asociáciou (banner vedľa toxického obsahu škodí brandu viac, než pomáha).

**Typ inventára (Content Suitability, úroveň účtu):**
Na úrovni účtu (Nástroje a Nastavenie → Vhodnosť obsahu) zvoľ typ inventára: Rozšírený, Štandardný alebo Obmedzený. Pre väčšinu klientov je Štandardný dobrý default; pre citlivé značky (zdravotníctvo, deti, premium) zvoľ Obmedzený.

**konspiratori.sk (SK/CZ trh — must-have pre ochranu značky):**
Na slovenskom a českom trhu vylúč konšpiračné a dezinformačné weby cez zoznam z projektu **konspiratori.sk**. Buď stiahni zoznam manuálne a pridaj ako placement exclusions na úrovni účtu, alebo zautomatizuj cez script (návod je na konspiratori.sk). Toto je pre SK/CZ klientov dôležitejšie než generické Google content exclusions, lebo Google tieto weby sám automaticky nevylučuje. **Cez API:** stiahni `konspiratori.sk/static/lists/zoznam_bez_score.txt` a `youtube_zoznam_bez_score.txt`, adresy znormalizuj na doménu a založ zdieľaný zoznam vylúčení umiestnení. Na účet ho pripoj (`customer_negative_criterion.placement_list`), ak to API prijme (zoznam manažéra áno, vlastný zoznam účtu raz odmietlo s `request_error: UNKNOWN`); inak ku kampaniam (`campaign_shared_set`), Video kampane len v rozhraní. Pokrytie overí `account_diagnostics.py`, kontrola 11; ich vlastný skript Google Ads nepoužívame (potrebuje právo upravovať kampane a posiela ID účtu na ich server).

**Pravidelné čistenie placements reportu:**
Bez pravidelného čistenia kampane minú budget na MFA (Made for Advertising) weby — generujú kliknutia, ale žiadne konverzie. Prahy a časovanie sú v `/display-video-review` (`operations/playbooks/display-video-review-skill.md`): omylom kliknuté umiestnenia vylúč hneď, vylúčenie pre náklady bez konverzie (od 3× ceny za konverziu) až pri bráne B5 plánu rozbehu, umiestnenie s konverziou nikdy, YouTube kanály jednotlivo pre vysoké CTR nevylučuj. V návrhu uveď, ktorý zoznam vylúčení sa pripojí ku kampani alebo platí na účte: zoznam bez pripojenia nechráni nič.

### Krok 5 — Frekvencia a zariadenia
- **Frequency capping (len Display; Demand Gen limit nemá):** východisko 3–5 zobrazení / deň / user pre prospecting. Pre remarketing môže byť vyšší (5–7/deň), ale sleduj, kedy nastupuje bannerová slepota. Pri malých publikách a dlhom nákupnom cykle zváž konzervatívny strop ~5/týždeň (viď `references/gdn-tactics.md`). Sú to kontextové hypotézy, nie pevné prahy.
- **Device bidding (len Display):** ak B2B produkt konvertuje primárne na desktopoch, zníž bid adjustment pre mobil. Ak e-commerce, mobil väčšinou dominuje — over v dátach. Pri Smart Biddingu Google úpravy ponúk ignoruje, platí len −100 %. V Demand Gen úpravy ponúk nie sú; zariadenia sa nastavujú v cielení reklamnej skupiny.
- **TV obrazovky:** GDN sa zobrazuje aj na TV obrazovkách (Smart TV, konzoly). Pri konverzných kampaniach to nedáva zmysel — objednávku či formulár cez TV ovládač takmer nikto nedokončí. Pre traffic/konverzné kampane TV vypni: v Display úpravou ponuky **-100 %**, v Demand Gen v cielení zariadení. TV nechaj zapnuté len pri čistých brandingových kampaniach.

### Krok 6 — Kreatíva a spustenie
- Nahraj maximum podkladov do RDA (15 obrázkov, 5 nadpisov, 5 popisov, logá, videá).
- **Consent Mode v2 + Enhanced Conversions (EÚ/SK trh):** over, že klient má správnu implementáciu. Bez toho tCPA/tROAS kampane nebudú mať dosť signálov a výkon klesne.
- Pred spustením skontroluj UTM parametre a tracking konverzií.
- Over message match: sľub v reklame musí byť okamžite viditeľný v nadpise landing page.

---

## 6. Kreatívne best practices

### Obrázky
- **Používaj** prirodzené, vysoko kvalitné fotografie. Produkt/služba musí dominovať obrázku.
- **Nepoužívaj** rozmazané, nadmerne filtrované fotky, digitálne biele pozadie, umelé logá cez celú plochu.
- **Nepoužívaj** falošné tlačidlá ("Play", "Download", "Kliknite sem") — Google ich zamietne alebo penalizuje CTR.
- Prázdny priestor nesmie zaberať viac ako 80 % plochy obrázku.

### Texty (RDA)
- **Nadpisy:** benefit-first, nie feature-first. Napr. "Znížte meškanie projektov o 40 %" > "Projektový manažment softvér".
- **Neopakuj** názov firmy v nadpisoch — je už v logu.
- **Bez interpunkcie** na konci krátkych nadpisov.
- **Popisy:** rozšír nadpis o detail, social proof, alebo urgency. Každý popis musí fungovať samostatne (Google ich mixuje).

### Rotácia kreatívy
Únavu urč z dát, nie z kalendára: reklama, ktorej CTR alebo miera konverzie je od niektorého dňa trvalo aspoň o 20 % pod vlastným vrcholom (`/display-video-review`, únava kreatívy); orientačne prichádza po týždňoch. Najslabšie podklady v RDA (označené ako "Low" v asset performance) nahraď novými. **Nemeňaj všetky naraz** — zničíš výkonnostnú históriu. Meň 1–2 assety týždenne.

---

## 7. Časté chyby, ktorým sa vyhnúť

- **Search + Display v jednej kampani** → radikálne odlišné metriky a miera úmyslu. Vždy striktne oddeliť.
- **Remarketing v rovnakej kampani ako prospecting** → algoritmus zabije prospecting.
- **Žiadne vylúčenie mobilných appiek** → desiatky percent budgetu na omylné prekliky v hrách. Treba všetky 3 kódy (60000, 60500, 69500), nie len jeden.
- **Nečistenie "Where ads showed" reportu** → budget na MFA weby bez konverzií.
- **Optimized Targeting zapnuté pri remarketingu** → znehodnotený remarketing, budget na studené publikum.
- **Príliš veľa malých kampaní** → Smart Bidding nemá dosť dát, výkon kolíše.
- **Zmena rozpočtu/CPA o viac ako 20 % naraz** → výkyv výkonu na 1–2 konverzné cykly, výsledok sa dovtedy nedá posúdiť (učenie podľa Googlu nereštartuje).
- **RDA len s 2–3 assetmi** → algoritmus nemá čo testovať, výkon o ~10 % nižší.
- **Vyhodnocovanie GDN len cez klikové konverzie** → ignoruje View-through conversions, GDN pôsobí ako strata peňazí aj keď reálne asistuje.
- **Generický remarketing bez produktového feedu (e-commerce)** → výrazne slabší výkon oproti dynamickému remarketingu.
- **Žiadny frequency cap** → bannerová slepota, negatívny brand sentiment.
- **Falošné CTA tlačidlá v banneroch** → Google zamietne alebo penalizuje.
- **Nadmerná kombinácia cielenia na SK trhu** → úzke placements + keywords + demografia naraz = takmer žiadny zásah. Na malom trhu začni jednoducho a zužuj podľa dát.
- **Vylúčenie "neznáma" demografickej skupiny** → Google nevie zaradiť všetkých používateľov, vylúčením prídeš o značnú časť zásahu.

---

## 8. Výstup pre používateľa

Keď používateľ pýta návrh GDN kampane, doruč vždy:

1. **Zhrnutie kontextu** (cieľ, publikum, budget, trh) — aby videl, na čom je návrh postavený.
2. **Demand Gen s kanálom GDN, alebo Display** — pri Display pomenuj výnimku z úvodu skillu; pri bežiacej Display kampani plán migrácie (`references/gdn-tactics.md`).
3. **Odporúčané formáty** (RDA / uploaded bannery / dynamický remarketing).
4. **Štruktúru kampaní a ad groups** vrátane pomenovania.
5. **Bidding a budget split** medzi kampane.
6. **Cielenie a vylúčenia** — vrátane appiek, MFA webov, content exclusions.
7. **Kreatívny brief** — aké obrázky, nadpisy a popisy pripraviť, koľko assetov.
8. **KPI a očakávania** — vrátane VTC metriky a reálneho časového rámca: výsledok vyhodnocujeme, až keď kampaň nazbiera ~50 konverzií alebo prejde 3 konverznými cyklami (pri SK/CZ objemoch často týždne, nie 7–14 dní; formulácia pre klienta v `references/bidding-tactics.md`, sekcia *Dĺžka učenia*), plný výkon často po 60–90 dňoch.
9. **Naming a UTM** — na záver pomenuj všetky kampane, ad groups a reklamy podľa skillu `google-ads-naming-conventions` a pripoj UTM parametre.
10. **Plán rozbehu** — najprv **brána B0 pred spustením**: kampaň vzniká pozastavená a zapína sa ako posledný krok; v cieľoch konverzií kampane len nákup alebo dopyt (nová kampaň inak preberie predvolené ciele účtu); lokalita „prítomnosť“; cieľový vek, zoznam vylúčených umiestnení pripojený (alebo platný na účte), na SK/CZ aj zoznam konšpiračných webov (`account_diagnostics.py`, kontrola 11), strop frekvencie (len Display); porovnanie lokalít, cieľov a vylúčení s kampaňou, ktorá v účte funguje. **Nový účet bez histórie:** porovnávať nie je s čím a zoznamy ešte neexistujú; platí `operations/playbooks/novy-ucet-skill.md` (základ účtu pred prvou kampaňou a tabuľka, čím nahradiť vstupy z histórie). Potom brány po spustení s dňami od spustenia (overenie, prvý týždeň, prechod na cieľ, prvé hodnotenie, koniec rozbehu), odhad, kedy kampaň dosiahne prah pre cieľ, a veta pre klienta, čo čakať. Kampaň na povedomie bez konverzného cieľa má namiesto prechodu na cieľ a hodnotenia prvkov kontrolu umiestnení, frekvencie a nárastu hľadania brandu. Postup: `operations/playbooks/rozbeh-kampane-skill.md`; termíny sa zapíšu do `operations/terminy.csv` až pri spustení.
11. **Uložiť výstup (povinné)** — ulož ako `clients/[klient]/campaigns/[YYYY-MM]-gdn-[tema].md` s hlavičkou (Skill, Stav, Poznámky).

Výstup formátuj tak, aby sa dal priamo odovzdať klientovi alebo tomu, kto má účet na starosti (jasné nadpisy, žiadny žargón bez vysvetlenia).

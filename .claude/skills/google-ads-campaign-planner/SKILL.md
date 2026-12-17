---
name: google-ads-campaign-planner
description: Hlavný router a orchestrátor pre všetky Google Ads PPC skilly. Rozhoduje, ktorý špecializovaný skill použiť na základe požiadavky používateľa — Video, GDN, Demand Gen, Standard Shopping, Search alebo PMax. Dokáže aj kombinovať viacero skillov pri full-funnel alebo multi-channel požiadavkách. Použi vždy, keď používateľ žiada o "Google Ads kampaň", "nastaviť reklamy", "PPC stratégiu", "media mix", "aký typ kampane použiť", "kampaň pre nového klienta", "audit účtu", "aký kanál zvoliť", "porovnanie PMax vs Shopping vs Search", alebo akúkoľvek požiadavku na Google Ads, kde nie je jasné, ktorý konkrétny skill použiť. Tento skill sa triggerne ako prvý a deleguje na špecializované skilly.
---

# Google Ads — Campaign Planner (Router)

Hlavný rozhodovací skill, ktorý **deleguje na špecializované PPC skilly** podľa požiadavky používateľa. Neobsahuje detailné kampanové know-how — to je v jednotlivých skilloch. Tento skill rozhoduje *kam* ísť a *čo* kombinovať.

## Ako tento skill používať

### Krok 0 — Brief a typ požiadavky (pred výberom kanála)

0. **Kampaň k akcii alebo spúšťaná v novembri a decembri:** najprv `operations/playbooks/akcia-skill.md`. Od 1. 11.
   platí „bez zmien štruktúry“ (nová kampaň sa v akcii ešte učí); novú dočasnú kampaň len so súhlasom používateľa,
   pripravenú a schválenú 3–4 dni vopred.
1. **Brief:** ak je klient známy, prečítaj `clients/<klient>/brief.md`. Ak neexistuje, najprv skill `client-brief`.
   Pozri sekcie `Účet a prístupy` a `Otvorené otázky na klienta`: s chýbajúcim cieľom, maržou alebo hodnotou dopytu
   návrh urob, ale v ňom povedz, čo je náhradné (strop CPC namiesto cieľa) a ktorá odpoveď klienta to zmení. Brief
   bez týchto sekcií a bez cieľa (staršia šablóna) doplň podľa skillu `client-brief`, „Pri existujúcom klientovi“.
2. **Nový návrh, alebo práca na bežiacom účte?** Operatívne požiadavky nerieš cez kampaňové skilly —
   presmeruj ich na príslušný command (majú vlastný playbook, poistky, report a zápis do logu):

| Požiadavka | Kam |
|---|---|
| audit účtu, „čo je zle v účte", prevzatie účtu | `/ppc-audit` (`.claude/commands/ppc-audit.md`) |
| týždenný prehľad, „ako to išlo tento týždeň" | `/weekly-check` |
| feed, zamietnuté produkty, Merchant Center | `/feed-audit` |
| voľba/úprava bidding stratégie, ciele tCPA/tROAS | `/bidding-strategy-selector` |
| negatívne KW, vyhľadávacie výrazy na bežiacom účte | `/negative-keywords` |
| analýza bežiacej PMax, asset groups | `/pmax-asset-group-analyzer` |
| delenie produktov podľa výkonu, bucketing, labely PLATINUM/GOLD | `/product-bucketing` |
| kvalita dopytov pri Lead Gen, „ktoré kampane nosia zákazky", evidencia dopytov | `/lead-review` |
| nové texty do bežiacej ad group | `/ad-copy` (pravidlá: skill `google-ads-rsa-copywriting`) |
| vyhodnotenie existujúcich RSA textov: čo Google zobrazuje, ktoré nadpisy sa líšia, piny | `/rsa-review` (hodnotí bežiace texty; nové píše `/ad-copy`) |
| „klesá trh, alebo účet?", trend a sezóna hľadanosti, skoky ceny za klik, čo sa hľadá a nie je v účte | `/keyword-monitor` |
| odkiaľ prichádza dopyt z vyhľadávania: typy zhody, AI Max, Shopping, PMax, prekryv Search × Shopping × PMax | `/search-structure` |
| A/B test titulkov alebo obrázkov produktov v Shoppingu a PMax, vyhodnotenie testu | `/shopping-ab-test` |
| klient nemá bannery ani grafika, len fotky; chýbajúci pomer strán obrázka; nová kreatíva pre PMax, Demand Gen alebo obsahovú sieť | `/bannery` (brand manuál a skladač z fotiek klienta; negeneruje, nič sa neplatí; vzhľad sa vyberá číslom v knižnici `operations/bannery/sablony.html`, ukáž ju používateľovi) |
| ktorý dopyt predáva ktorý produkt v Shoppingu a PMax, slová dopytov chýbajúce v titulkoch | `scripts/shopping_query_product.py` (GA4, zadarmo) |
| čo nám chýba oproti konkurencii: stránky, sortiment, synonymá kategórií (pre Ads aj SEO) | `/competitor-gap` (DataForSEO platené, len po potvrdení) |
| do ktorej krajiny expandovať, oplatí sa nový trh | `/market-expansion` (SERP platený, len po potvrdení) |
| komentár k mesačnému reportu klienta, štvrťročné hodnotenie | `/mesacny-komentar` |
| export hotového reportu (audit, weekly check, analýza) do PDF | `/export-pdf` |

   Kampaňové skilly nižšie sú na **návrh nových kampaní a stratégie**. Ak audit odhalí potrebu novej kampane,
   až vtedy pokračuj sem.

### Krok 1 — Zisti kontext (ak chýba)

Pred delegáciou na špecializovaný skill **musíš vedieť minimálne**:

1. **Segment klienta** — e-commerce alebo služby/Lead Gen?
2. **Obchodný cieľ** — konverzie, leady, awareness, traffic? Pri konverziách aj číslo: cieľ ROAS alebo PNO a marža
   (e-shop), akceptovaná cena za dopyt alebo hodnota zákazky a miera uzavretia (lead gen); z briefu, bloky B a C
   skillu `client-brief`.
3. **Rozpočet a trh** — koľko, aký trh (SK, CZ, DACH...)?
4. **Existujúci stav** — nový účet alebo bežiaci s históriou? Aké kampane už bežia? Pri novom alebo prázdnom účte
   najprv `operations/playbooks/novy-ucet-skill.md`: návrh kampaní potom obsahuje aj základ účtu a pri každom vstupe,
   ktorý by inak prišiel z histórie, jeho náhradu so zdrojom.

Ak toto nevieš, opýtaj sa. Bez kontextu nevieš delegovať na správny skill.

### Krok 2 — Deleguj podľa signálov

Použi rozhodovaciu tabuľku nižšie na identifikáciu správneho skillu.

**Odporúčanie pre PPC špecialistu (nie pravidlo): koľko kampaní unesie rozpočet.** Keď je návrh hotový, pri každej
kampani spočítaj očakávané konverzie mesačne: mesačný rozpočet kampane ÷ CPC × miera konverzie (CPC z Keyword
Plannera, miera konverzie z účtu, z GA4 `google / organic` alebo z briefu; zdroj uveď). Ak rozpočet rozdelený
do viacerých kampaní znamená, že žiadna nedosiahne prah pre cieľ (30 konverzií mesačne, pri tROAS 50), uveď
v návrhu možnosť menej kampaní alebo spoločného portfólia (zdieľané dáta, `references/bidding-tactics.md`) aj
s cenou: menšia kontrola nad rozpočtom po témach. Portfólio len pre kampane s podobnou ekonomikou a rovnakým typom, nikdy brand s nebrandom; pod 100 konverziami mesačne spolu je prvá voľba menej kampaní (100+ je odporúčanie, nie podmienka) a v Searchi na portfóliu bez cieľa Google strop CPC ignoruje (`operations/playbooks/bidding-strategy-selector-skill.md`, „Portfóliové biddingové stratégie“). Rozhoduje špecialista podľa kontextu; delenie môže byť zámer
(iný cieľ, marža, sezóna, test, brand). Odhad ide aj do plánu rozbehu (brána B4).

**Rozpočet novej Search kampane na bežiacom účte** spočítaj z dát účtu, nie len z Keyword Plannera
(`scripts/launch_check.py`, sekcia 4): očakávané CPC je **vyššie** z CPC starej kampane na tú istú službu
a dnešného CPC non-brand Searchu za 30 dní (história starne, klik dnes stojí toľko). Bez oboch nízka ponuka na vrch
stránky z Keyword Plannera (medián), nikdy stredná ani vysoká: ponuka na vrch stránky nie je priemerné CPC.
**Kliky za deň** = denný rozpočet ÷ očakávané CPC; pod 5 klikov denne povedz, že sa kampaň bude učiť pomaly
(zvážiť menej kampaní alebo vyšší rozpočet). Miera konverzie zo starej kampane, inak z non-brand Searchu účtu
(označ „požičaná“), vždy bez mäkkých akcií (košík a pod.; skript uvedie, koľko ich odčítal), bez nej konverzie neodhaduj. Všetko označ ako odhad.

**„Koľko dať do Google Ads“, „koľko stojí X konverzií mesačne“, „oplatí sa to“** (nová služba, nový klient, nové
mesto): prognóza z Keyword Plannera, zadarmo. Najprv `python3 scripts/keyword_planner.py ideas … --out kp.csv`, potom
`python3 scripts/search_forecast.py --kp kp.csv --service "…" [--client <klient> --campaign-contains <časť názvu>]
--budget <mesačne> [--goal <konverzie>] --exclude "…"` (bez účtu `--cvr` a `--ctr` so zdrojom, na bod zvratu
`--aov --margin` alebo `--close-rate --profit`). Vráti tri scenáre CPC z ponúk na vrch stránky (priaznivý, stredný,
opatrný) a miery konverzie z intervalu, strop trhu (hľadanosť × CTR), rozpočet na cieľ, bod zvratu (bez marže maržu,
pri ktorej je scenár na nule), príznaky a sezónu. Na bežiacom účte vypíše aj skutočnosť porovnateľných kampaní
za 90 dní: ak sa stredný scenár od nej veľmi líši, povedz prečo. S `--campaign-contains` aj kliky, podiel zobrazení
a kliky dosiahnuteľné rozpočtom; pri príznaku (strop prognózy sa líši viac než 1,5×) má prednosť skutočnosť
a o strope trhu podľa prognózy nerozhoduj. Slová do `--exclude` (bazár, konkurent, príslušenstvo,
čo klient nepredáva) vyber z vyradených a z plánu; pri pochybnosti sa opýtaj. Klientovi ukazuj stredný scenár
s rozpätím, nie priaznivý. Poradie financovania je od najhľadanejšieho slova (alebo `--only` so zoznamom), takže
„čakajúce slová“ sú tie, na ktoré rozpočet nevystačí pri štarte, nie zlé slová.

### Krok 3 — Naming ako posledný krok

Naming prichádza **až po návrhu štruktúry**. Najprv špecializovaný skill navrhne kampane, ad groups a formáty reklám → potom naming skillom pomenuješ to, čo si navrhol. Nedá sa pomenovať niečo, čo ešte neexistuje. Naming konvenciu generuj podľa skillu `google-ads-naming-conventions`.

### Krok 4 — Plán rozbehu

Návrh končí plánom rozbehu podľa `operations/playbooks/rozbeh-kampane-skill.md`: brána B0 pred spustením (kampaň
vzniká pozastavená a zapína sa ako posledný krok, ciele konverzií kampane, lokalita, zoznamy vylúčení, pri Shoppingu
a PMax feed label, porovnanie s kampaňou, ktorá v účte funguje) a brány po spustení pre každú
navrhovanú kampaň (overenie po 2 dňoch, prvý týždeň, prechod na cieľ pri 30 / 50 konverziách, inak vyhodnotenie
po 6 týždňoch, koniec rozbehu), odhad, kedy kampaň prah dosiahne, a veta pre klienta, čo čakať. Pri kombinácii
viacerých skillov je plán jeden, s bránami po kampaniach. Termíny sa zapíšu do `operations/terminy.csv` až pri
skutočnom spustení.

---

## Rozhodovacia tabuľka — jednoduchý routing

Pre požiadavky, kde je jasný jeden kanál:

| Signál od používateľa | Deleguj na skill |
|---|---|
| video, YouTube, Shorts, bumper, in-stream, video reklama, ABCD brief | **google-ads-video-campaigns** |
| banner, display, GDN, RDA, obsahová sieť, responzívne reklamy, migrácia Display kampaní | **google-ads-gdn-campaigns** (nová kampaň je Demand Gen s kanálom GDN, skill to rozhodne) |
| Demand Gen, Discover, YouTube+Gmail, škálovanie akvizície, alternatíva k Meta Ads | **google-ads-demand-gen-campaigns** |
| Google Nákupy, Shopping, feed, produktové reklamy, zombie produkty, Query Sculpting | **google-ads-standard-shopping-campaigns** |
| vyhľadávanie, kľúčové slová, Search, RSA, textové reklamy | **google-ads-search-campaigns** |
| PMax, Performance Max, automatizovaná kampaň | **google-ads-performance-max-campaigns** |
| nový klient, brief pre klienta, kontext o klientovi, čo vieme o klientovi | **client-brief** |
| naming, pomenovanie kampaní, UTM parametre | **google-ads-naming-conventions** |
| konkrétne publiká, affinity/in-market segmenty, targeting ID, category ID | **google-ads-targeting-library** |
| RSA texty, reklamné texty, nadpisy, popisy, ad copy, zlepšiť Ad Strength | **google-ads-rsa-copywriting** |
| sitelinky, odkazy na podstránky, popisky, štruktúrované úryvky, rozšírenia reklám, logo a názov firmy v reklame, obrázky vo vyhľadávaní | **google-ads-search-assets** |
| keyword research, kľúčové slová, objem vyhľadávaní, KW planner, analýza KW, sezónnosť, konkurenčná analýza KW | **google-ads-keyword-research** |

---

## Rozhodovacia tabuľka — komplexný routing

Pre požiadavky, kde treba rozhodnúť *aký typ kampane* použiť, alebo kde treba kombinovať viacero skillov:

### Podľa obchodného cieľa

| Cieľ | E-commerce | Služby / Lead Gen |
|---|---|---|
| **Awareness (TOFU)** | Video (bumper + in-stream) alebo Demand Gen s kanálom GDN (široký zásah) | Video (Talking head, UGC) alebo Demand Gen s kanálom GDN |
| **Zvažovanie (MOFU)** | Demand Gen (Lookalikes + lifestyle) alebo Video (in-feed) | Demand Gen (Testimonials + Lead Forms) alebo Video (edukácia) |
| **Konverzia (BOFU)** | Shopping (Standard alebo PMax) + Search (nonbrand) + Demand Gen (remarketing) | Search (nonbrand) + Demand Gen (remarketing) |
| **Remarketing** | Demand Gen s feedom a kanálom GDN (dynamický remarketing) | Demand Gen (remarketing, kanál GDN) |
| **Ochrana brandu** | Shopping (Brand Guardian cez Query Sculpting) + Search (brand) | Search (brand) |
| **Full-funnel** | Kombinácia: Video/GDN (TOFU) → Demand Gen (MOFU) → Shopping + Search (BOFU) | Kombinácia: Video (TOFU) → Demand Gen (MOFU) → Search (BOFU) |

### Podľa problému

| Problém | Riešenie | Skill(y) |
|---|---|---|
| PMax utráca na zlé produkty / žiadna transparentnosť | Hybrid: Standard Shopping popri PMax | **Shopping** |
| Nový účet bez konverzných dát | Najprv základ účtu podľa `operations/playbooks/novy-ucet-skill.md` (meranie, nastavenia účtu, zoznamy, publiká); kampaň sa nezakladá, kým účet nemeria konverziu. E-commerce: Search + Standard Shopping bez cieľa (Manual CPC, pod 500 klikov mesačne Maximize Clicks s CPC limitom; bidding playbook, „Štart bez dát“), PMax až po prvých ~15 konverziách. Služby / Lead Gen: len Search, Shopping bez feedu nemá čo ponúknuť. Demand Gen a Display až keď funguje vyhľadávanie alebo pri cieli povedomie | **Search** (+ **Shopping** pri e-commerce) |
| Klient chce "niečo ako Facebook Ads" v Google | Demand Gen (najbližší ekvivalent) | **Demand Gen** |
| Potrebujeme lacný široký zásah | Video bumper alebo Demand Gen s kanálom GDN; Display na vCPM len ako výnimka (samostatné Display kampane končia) | **Video** alebo **Demand Gen** (výnimky: **GDN**) |
| V účte bežia Display kampane | Plán migrácie do Demand Gen (migračný nástroj, 42 dní histórie, nevratné) | **GDN** (úvod skillu, checklist v `references/gdn-tactics.md`) |
| Brand je kanibalizovaný v PMax | Brand Guardian cez Query Sculpting | **Shopping** |
| Video je hotové, kam ho nasadiť? | Video skill (formát, cielenie, ABCD) | **Video** |
| Klient má aj e-shop aj služby | Rozdeliť na dve vetvy — e-com skilly + Lead Gen skilly | **Viaceré** |
| Audit existujúceho účtu | Command `/ppc-audit` (nie kampaňové skilly) — viď Krok 0 | **/ppc-audit** |
| Vstup na nový trh (krajinu) | Najprv `/market-expansion` (oplatí sa?). Po rozhodnutí z jeho reportu: kategórie v poradí hľadanosti a CPC trhu = poradie Shoppingu a Searchu, sezóna = kedy štartovať, najprv tovar, ktorý sa dá doručiť bez služby na mieste (montáž, servis), cieľ ROAS na rozbeh nižší a vyhodnotenie skutočného CR po 6–8 týždňoch (termín cez `scripts/terminy.py`); kľúčové slová v jazyku trhu cez Keyword Planner | **Shopping** + **Search** (+ **Keyword research**) |

---

## Full-funnel orchestrácia

Keď používateľ pýta **kompletný media mix alebo stratégiu pre nového klienta**, postupuj cez viacero skillov v tomto poradí:

### Pre e-commerce klienta

1. **Shopping skill** → štruktúra produktových kampaní (PMax vs. Standard Shopping, Query Sculpting, feed)
2. **Search skill** → nonbrand a brand Search kampane
3. **Demand Gen skill** → akvizícia nových zákazníkov (Lookalikes), remarketing vrátane dynamického s feedom (kanál GDN)
4. **Video skill** → awareness, brand building (ak má klient videá)
5. **GDN skill** → cielenie a vylúčenia pre kanál GDN v Demand Gen; samostatná Display kampaň len pri výnimke (HTML5 bannery, vCPM)
6. **Naming skill** → keď je štruktúra hotová, pomenuj všetky kampane, ad groups a reklamy podľa konvencie
7. **Plán rozbehu** → jeden plán s bránami po kampaniach (Krok 4)

### Pre Lead Gen / B2B klienta

1. **Search skill** → nonbrand a brand Search kampane (hlavný konverzný kanál)
2. **Demand Gen skill** → akvizícia (UGC, Testimonials), remarketing s Lead Forms
3. **Video skill** → edukácia, Talking head, budovanie autority
4. **GDN skill** → cielenie a vylúčenia pre kanál GDN v Demand Gen (remarketing, awareness, ak budget dovoľuje); samostatná Display kampaň len pri výnimke
5. **Naming skill** → keď je štruktúra hotová, pomenuj všetky kampane, ad groups a reklamy podľa konvencie
6. **Plán rozbehu** → jeden plán s bránami po kampaniach (Krok 4)

### Budget split odporúčanie

| Fáza | E-commerce | Lead Gen |
|---|---|---|
| **BOFU (konverzie)** | 50–60 % (Shopping + Search) | 60–70 % (Search + Demand Gen remarketing) |
| **MOFU (zvažovanie)** | 25–35 % (Demand Gen + Video) | 20–30 % (Demand Gen + Video) |
| **TOFU (awareness)** | 10–20 % (Video + Demand Gen/GDN) | 10–15 % (Video + Demand Gen/GDN) |

**Poznámka:** toto sú štartovacie pomery. Po 4–8 týždňoch dát realokuj podľa výkonu. Ak TOFU kanály preukázateľne plnia MOFU/BOFU (sleduj Brand Lift, VTC, EVC), zvýš im podiel.

---

## Display vs. Demand Gen rozhodnutie

Od 26. 5. 2026 je odpoveď iná než predtým: samostatný typ Display končí (migrácia do 2027) a GDN je kanál vnútri
Demand Gen. **Nová kampaň na GDN = Demand Gen s kanálom GDN.** Klasická Display kampaň len pri výnimke:

| Výnimka | Prečo Display |
|---|---|
| HTML5 alebo third-party bannery z adservera | V Demand Gen ohlásené až na koniec 2026 |
| Čistý brandingový nákup na vCPM alebo pay-for-conversions | Demand Gen tieto stratégie nemá |
| Vlastné vylúčenia obsahu len pre túto kampaň | V Demand Gen sú vylúčenia obsahu len na úrovni účtu |

Čo sa pri prechode na Demand Gen mení (detail a checklist migrácie: `references/gdn-tactics.md`):

| Kritérium | Display (končí) | Demand Gen s kanálom GDN |
|---|---|---|
| **Bidding** | Manual CPC, vCPM, pay-for-conversions, portfóliá, úpravy ponúk | tCPA, tROAS, Max. konverzie / hodnota, Max. kliknutia, Target CPC; bez úprav ponúk |
| **Publiká** | Pozorovanie aj cielenie | Len cielenie (pozorovanie ostáva pri demografii); lookalike segmenty (od 3/2026 ako signál) |
| **Kontrola nad umiestneniami** | Vylúčenia na kampani aj v účte | Vylúčenia umiestnení a obsahu na úrovni účtu, report „Where ads showed“ ostáva |
| **Kanály** | Len GDN | YouTube, Discover, Gmail, GDN, Mapy cez channel controls (nová kampaň má GDN predvolene vylúčený) |
| **Dynamický remarketing s feedom** | Áno | Áno (produktový feed, kanál GDN) |
| **Budget** | Aj veľmi nízky (od 5 €/deň) | Min. 15–20 €/deň na SK/CZ, inak podľa prahu konverzií (Krok 2) |

---

## Kedy nepotrebuješ tento router

Ak používateľ príde s **jasne definovanou požiadavkou** na konkrétny typ kampane ("nastav mi Shopping kampaň pre zombie produkty", "priprav YouTube bumper kampane"), preskoč router a choď priamo na príslušný skill. Router je pre situácie, kde treba najprv **rozhodnúť čo použiť**.

Preskočenie routera neznamená preskočenie kontextu. Aj pri priamom vstupe do špecializovaného skillu najprv prečítaj `clients/<klient>/brief.md` a pýtaj sa len na to, čo v ňom chýba.

---

## Časté chyby pri plánovaní

- **Všetko do PMax** → PMax nie je riešenie na všetko. Bez Search a Shopping dopĺňania stráca transparentnosť.
- **Ignorovanie fázy lievika** → každá fáza potrebuje iný typ kampane, bidding a KPI.
- **Rovnaká stratégia pre e-com a Lead Gen** → fundamentálne odlišné vetvy. E-com = feed + Shopping. Lead Gen = Search + Demand Gen + CRM.
- **Spustenie všetkého naraz** → pri obmedzenom budgete začni s BOFU (Search/Shopping) a postupne pridávaj MOFU/TOFU.
- **Žiadne meranie asistovaných konverzií** → Video, GDN a Demand Gen nikdy nevyzerajú dobre v last-click modeli. Vždy sleduj VTC, EVC, Brand Lift.

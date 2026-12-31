# Destilát taktík — operatíva (monitoring, hygiena účtu, reporting)

> Destilát pokročilých taktík k **priebežnej správe účtu naprieč kanálmi**: monitorovacie cykly a prahy, hygiena
> a ochranné nastavenia účtu, audit zmien a štruktúra klientských reportov.
> Načítaj ho z operatívnych commandov `ppc-audit`, `weekly-check`, `negative-keywords` — všade tam, kde ide
> o rytmus práce na bežiacom účte, nie o návrh novej kampane.
>
> **Poznámka o povahe taktík:** to, čo je nižšie, sú **odporúčania a jedna z možností, nie striktné ani jediné
> správne postupy** — často názory/skúsenosti z väčších trhov než SK/CZ. Ber ich ako vstup do rozhodnutia a vždy
> zváž kontext klienta (viď *Povaha taktík* v `CLAUDE.md`).

## Taktiky

### Optimalizácia ako rytmus: denný, týždenný, mesačný a kvartálny cyklus

#### Denný monitoring anomálií

Sken nákladov kampaní a účtu v trojdňovom okne, každý deň porovnaný s **rovnakým dňom o týždeň skôr** (nie
s včerajškom — víkend má iný profil). Orientačné prahy:

| Alert | Podmienka |
|---|---|
| `ZERO` | cost = 0 pri baseline ≥ 30 |
| `DROP` | prepad ≥ 50 % |
| `DoD` | ≥ 70 % oproti rovnakému dňu v týždni |
| `LOW_UTIL` | čerpanie < 20 % počas 2 dní |
| `COST_SPIKE` | nárast ≥ 50 % |

**Pozor na kalibráciu:** prahy sú stavané na väčšie účty. Pri malých (stovky eur mesačne, niekde jednotky konverzií
mesačne) treba baseline aj percentá prepočítať, inak to generuje šum. Sviatky a `ad_schedule` treba filtrovať cez
**SK/CZ kalendár**.

#### `CONV_DROP` — podpis rozbitého merania

**Náklady držia, konverzie padajú.** Alert pri zmene nákladov > −30 % súčasne s prepadom konverzií > 70 % oproti
rovnakému dňu minulý týždeň, baseline ≥ 3 konverzie, trvá aspoň 2 dni. Overenie v GA4/GTM, či sa konverzný tag
odpaľuje. Typické príčiny: zmenená ďakovná stránka, update CMS, expirovaný token, Consent Mode blokujúci tag.

#### Hygienický checklist účtu (mesačne, väčšinou jednorazové nastavenia)

- **Geo `positive_geo_target_type = PRESENCE`** namiesto defaultného `PRESENCE_OR_INTEREST` na všetkých kampaniach.
  Default zbiera aj ľudí, ktorí o mieste len čítajú.
- **Vypnuté auto-apply odporúčania**, hlavne rozšírenie typu zhody na broad a navyšovanie rozpočtov. Stav sa dá
  čítať z `recommendation_subscription` (`type`, `status`); časť typov sa dá vypnúť len v UI.
- **Vypnutá automatická tvorba assetov v PMax** — `campaign.asset_automation_settings` (text, `final_url_expansion`,
  extrakcia/vylepšovanie obrázkov, enhanced videá).
- **Vylúčené mobilné appky a hry** — kategórie `mobileappcategory` + jednotlivé appky cez `customer_negative_criterion`.
- **Frequency cap** ~5 zobrazení na používateľa/týždeň (`campaign.frequency_caps`) na Display a remarketingu vo Video kampaniach; Demand Gen limit nemá.
- **Content exclusions** na úrovni účtu cez `customer_negative_criterion`. Pozor, občas uvádzané
  `TRAGEDY_AND_CONFLICT` v API neexistuje — reálne enum hodnoty sú `SEXUALLY_SUGGESTIVE`,
  `PROFANITY`, `TRAGEDY`, `SOCIAL_ISSUES`, `JUVENILE`, `PARKED_DOMAIN`, `BELOW_THE_FOLD`, `EMBEDDED_VIDEO`,
  `LIVE_STREAMING_VIDEO` a video ratingy `VIDEO_RATING_DV_G/PG/T/MA`. Pri videu sa brand suitability od v24
  nastavuje na účte (`customer.video_brand_safety_suitability`), nie na kampani.
- **Audit remarketingu:** má kampaň priradené publikum a je `ad_group.optimized_targeting_enabled = false`? Inak sa
  z remarketingu potichu stane akvizícia na studenú návštevnosť.
- **Kvartálne zopakovať** — nové kampane nededia všetko.

#### Audit zmien v účte (`change_event`)

Rozlíšiť **naše zásahy / zmeny klienta alebo inej agentúry / automatiku Googlu** podľa `user_email` a `client_type`
(`google_ads_web_client` = UI vs. API vs. auto-apply). Externé zmeny reportovať **bez filtra významnosti** a časovo
ich korelovať s alertmi — často vysvetlia prepad alebo skok nákladov. Mesačný audit má okno ≤ 29 dní.

#### Sezónny kontext pred hodnotením výsledku

Mesiac sa nehodnotí izolovane, ale proti 12-mesačnému cyklu a kalendáru sviatkov (orientačne korekcia ~14 % na
sviatok pri lead gene, ~10 % pri e-commerce — čísla z väčšieho trhu, ber ako rádovú orientáciu). Inak si prirodzené sedlo
pomýliš s problémom.

#### Sezónny kalendár e-commerce (september – január)

Bidding a rozpočtové páky po fázach sú v [bidding-tactics.md](bidding-tactics.md).

Checklist pre e-shopy, prechádza sa pred každou fázou (vhodné do weekly-checku v danom období):

- **01 Príprava (september – október):**
  - meranie hodnôt objednávok (Google Tag + GA4) a Enhanced Conversions — oprava je práca
    v GTM a GA4, nie v Ads;
  - Merchant Center bez zamietnutí, doplnené GTIN, značka, dostupnosť (`feed-audit`);
  - remarketing 30 / 90 / 180 dní, opustený košík, minuloročná sezóna; custom segments (konkurencia, „black friday",
    vianočné nákupy, SK aj CZ výrazy). Publiká začaté až v novembri sú na BF príliš malé;
  - plán rozpočtov z minuloročných špičiek; sezónne bannery, videá a PMax assety od klienta vyžiadať včas.
- **02 Vrchol (november – 22. 12.):** ziskové kampane bez rozpočtového stropu, Seasonality Adjustment na BF,
  Promotion mode alebo dočasne nižší tROAS, promotion assets so zľavou, sitelinky, komunikácia doručenia do Vianoc
  a dopravy zadarmo (texty cez `ad-copy`).
- **03 Hluché dni (23. – 26. 12.):** CR padá, CPC nie → nižšie rozpočty, prísnejší tROAS; povianočné kreatívy
  pripravené na nasadenie hneď po Štedrom dni. Zmeny naplánovať vopred (používateľ musí byť k dispozícii, alebo ich
  nastaviť cez automatizované pravidlo, skript alebo Seasonality Adjustment nadol).
- **04 Dojazd (27. 12. – polovica januára):** texty na výpredaje, darčekové poukazy a novoročné predsavzatia;
  tROAS späť na celoročný; vyhodnotenie produktov, kategórií a dotazov (`negative-keywords`); úprava PMax
  podkladov. Zistenia zapísať do `log.md` ako podklad na budúcu sezónu.

**Postup pre klienta s akciou** (kalendár, retrospektíva minulej akcie, kontrola pripravenosti a návrat po nej):
`operations/playbooks/akcia-skill.md`.

**Počas Black Friday / Cyber Monday:**
- **Ranný ROAS v Ads je neúplný** — konverzie dobiehajú 4–8 h a dozretá hodnota býva citeľne vyššia. Napríklad o 10:00
  ukazuje Ads ROAS 280 % pri cieli 400 % a po dozretí je nad cieľom. Pred brzdením porovnaj s backendom / GA4 alebo
  s minuloročným priebehom dňa, nie s cieľom v Ads.
- **Kontrola každé 2–4 h** v BF a CM, pravidlo „circuit breaker“: produkt / kampaň s útratou > 2× AOV a POAS
  pod 75 % von.
- **Wind-down naplánuj vopred** na ráno po CM: negatívny Seasonality Adjustment, nižšie rozpočty, prísnejší cieľ
  (detail v [bidding-tactics.md](bidding-tactics.md)).
- **Pred BF si od klienta vypýtaj podklady k marži** (nákupné ceny, náklady na objednávku, vratky po objednávkach)
  a bod zvratu ROAS počas akcie prepočítaj so zľavou a nákladmi na objednávku; vychádza výrazne vyššie než
  celoročný. Výsledok BF čítaj po krokoch rebríka marže (CM1, CM2, CM3), až keď dobehnú vratky
  (detail v [bidding-tactics.md](bidding-tactics.md), sekcia „Bod zvratu z CM2“).

**Pri hodnotení výsledkov** tieto dni neporovnávaj s predošlým týždňom: 23.–26. 12. aj BF týždeň patria proti
rovnakému obdobiu minulého roka (viď *Sezónny kontext* vyššie). Denná kontrola (`daily_check.py`) bude v týchto
dňoch hlásiť prepady a skoky, ktoré sú sezónne, nie poruchy.

#### Prehliadané zdroje výkonu

- **Revízia pozastavených kampaní:** `campaign.status = PAUSED` + posledná zmena stavu z `change_event`; nad 30 dní
  a sezóna sa vrátila → návrh na obnovenie (nikdy nie na zmazanie). Zabudnutá kampaň je stratená návštevnosť.
- **Revízia zdieľaných rozpočtov:** agregácia nákladov na `campaign_budget.id`; kampaň na strope s dobrým výkonom →
  vyčleniť vlastný rozpočet, aby ju spoločný pool neškrtil v prospech slabšej kampane.

#### Sila dát v meraní: Tag Gateway a Enhanced Conversions (Google, 10/2026)

- **Google Tag Gateway** načítava Google tag z domény klienta (cez CDN, napr. Cloudflare, alebo vlastný server),
  nie z `www.googletagmanager.com`. Blokovače a obmedzenia prehliadačov ho tak odrežú menej. Podobný problém rieši
  serverové meranie (sGTM). Účet bez jedného aj druhého stráca časť
  pozorovaných konverzií; Google tvrdí +14 % pozorovaných konverzií a v Demand Gen viac ako +20 % (vlastné čísla,
  neoverené, detail v `demand-gen-tactics.md`).
- **Enhanced Conversions:** zapnuté nestačí, dôležité je, čo posielajú. Len e-mail páruje menej ako e-mail
  s telefónom a adresou. Pri lead gene s CRM sú podkladom aj pre offline konverzie.
- **Data Strength Uplift** (ohlásená metrika v UI) ukáže, koľko konverzií nastavenie dát pridáva. Kým nie je,
  stav merania sa kontroluje ručne v audite, krok 7.
- Nastavenie oboch je práca v GTM, nie v Ads.

#### Meranie hovorov: klik na číslo nie je hovor (Google, 12/2026)

- **Klik na `tel:` odkaz meria ťuknutie, nie hovor.** Na mobile sa otvorí vytáčanie a človek nemusí zavolať, na
  počítači sa otvorí aplikácia a často sa zavrie; počíta sa aj omyl a hovor, ktorý nikto nezdvihol. Hovor z opísaného
  čísla sa naopak nezapočíta vôbec. Klik ako primárna akcia učí bidding privádzať ťukajúcich, nie volajúcich.
- **DNI (Dynamic Number Insertion):** skript na webe zobrazí návštevníkovi namiesto čísla firmy sledovacie číslo
  a hovor presmeruje na skutočné. Systém vie, z ktorej návštevy a kampane hovor prišiel, či ho niekto zdvihol
  a ako dlho trval. Bez DNI (alebo čísla presmerovania v reklame) účet dĺžku ani uskutočnenie hovoru nevie.
- **Google, zadarmo** (čísla presmerovania sú aj pre SK, CZ a HU, pomocník 2382961, overené 21. 12. 2026):
  - *Hovory z reklám:* zapnuté prehľady hovorov (Nastavenia účtu → Prehľady hovorov) + akcia „Hovory z reklám“
    s minimálnou dĺžkou hovoru. Bez prehľadov hovorov sa číslo presmerovania nedosadí a hovory sa nemerajú.
  - *Hovory z webu:* akcia „Hovory na číslo na webe“ (typ `WEBSITE_CALL`); tag cez GTM vymení číslo na webe za číslo
    presmerovania pre návštevníkov z kliku na reklamu, hovor sa počíta až 60 dní po kliku od minimálnej dĺžky
    (pomocník 6095883). Číslo v akcii musí zodpovedať formátu na webe; v GTM národný formát bez „+“. Sleduje len
    návštevy z Google Ads. Klient môže pri niektorých hovoroch vidieť ako volajúceho číslo Google.
  - *Podrobnosti hovorov* (začiatok, dĺžka, prijatý či zmeškaný, predvoľba) sú v Ads a v API (`call_view`), len pri
    hovoroch cez čísla presmerovania.
- **Nástroj na sledovanie hovorov (platený):** DNI pre všetky kanály naraz, často nahrávky a hodnotenie hovoru;
  hovory sa do Ads nahrávajú ako offline konverzie (počítať možno len kvalitné). Keď klient porovnáva kanály.
- **Minimálna dĺžka** = aký hovor je pre klienta dopyt (brief, „Kvalifikovaný dopyt“); predvolene u nás 60 s.
- **Postup:** hovory merané, klik na číslo len sekundárny na porovnanie; po mesiaci porovnať kliky s hovormi
  a rozhodnúť, čo je primárne. Kontrola v účte: `account_diagnostics.py`, kontrola 8, a audit 7.2. Tag na webe je
  zadanie do `~/analytics-workspace`, prehľady hovorov sú zmena v Ads po schválení.
- **Nie každý klient to umožní.** Časté dôvody:
  - web bez prístupu ku kódu či GTM (šablónová platforma, cudzí dodávateľ webu): hovory z webu nejdú, hovory
    z reklám áno (nastavenie v Ads);
  - klient nechce v reklame ani na webe iné než vlastné číslo, alebo potrebuje vidieť číslo volajúceho (Google
    uvádza, že pri niektorých hovoroch sa ako volajúci zobrazí číslo Google);
  - ústredňa s hlásením pred spojením („early media“): podľa Googlu nie je kompatibilná, hlási zmeškané hovory;
  - telefón v reklamách v obsahovej sieti čísla presmerovania nepodporuje; trh mimo zoznamu krajín Googlu;
  - na platený nástroj nie je rozpočet.
- **Keď to nejde:** dôvod a náhradu zapíš do briefu (riadok „Meranie hovorov“, napr. „nedá sa nastaviť: web bez
  GTM; náhrada: …“). Diagnostika potom nálezy merania hovorov uvedie len ako informáciu. Náhrada podľa toho, čo
  klient dodá: počet hovorov z ústredne alebo od operátora mesačne (porovnať s klikmi na číslo), telefonáty
  v evidencii dopytov (`/lead-review`, kanál telefón). Či klik na číslo zostane primárny ako náhradný signál
  (nafúknutý, ale jediný), je vedomé rozhodnutie toho, kto schvaľuje zmeny; zapíš ho do briefu.

#### Štruktúra klientského reportu

- **KPI karty MoM:** náklady, hodnota konverzií, ROAS, počet konverzií, CPA, priemerná hodnota objednávky — každá so
  smerom zmeny a poznámkou o sezóne.
- **Impression share a potenciál škálovania** s konkrétnou sumou, nie všeobecnou vetou: Lost IS (budget) ≥ 30 %
  alebo util ≥ 90 % pri výkone nad cieľom → návrh „+X €/deň".
- **Sekcia brand vs. akvizícia** — priemerný ROAS klame. Typicky brand 30–40 % rozpočtu, ale 5–10 % hodnoty, takže
  reálny akvizičný ROAS je nižší než priemerný.
- **Dlhodobý trend 6–8 mesiacov** s komentárom k pozícii v cykle.
- **Sekcia „čo sme zmenili"** — čo, prečo a s akým očakávaným efektom, oddelene od zmien klienta a automatiky Googlu.
- **Pravidlá prezentácie dát:** konverzie podľa času konverzie, ROAS v %, hodnota v mene účtu, dáta do včerajška,
  awareness kampane sa nehodnotia cez návratnosť, extrémny ROAS na lacných produktoch popísať ako artefakt košíka.

#### Lead gen: opatrnosť s čerstvým CPA

Medzi klikom a uzavretým dopytom je oneskorenie ~48 h (pri reportovaní 7–14 dní). Čerstvý jednodňový nárast CPA je
často len artefakt lagu. Sleduj trend, ale zasahuj až po overení na viacerých dňoch; rozlišuj konverzie **podľa času
konverzie** a **podľa času kliku**. Náš `weekly-check` to už rieši vynechaním posledných 3 dní.

### Štatistika v analýzach: počíta skript, opatrnosť pri malých objemoch

- **Počty patria do skriptu, výklad jazykovému modelu.** Analýza postavená na odhade modelu halucinuje; skript dá
  pri rovnakých dátach rovnaký výsledok a nestojí tokeny pri každom behu.
- **Pri fixnom rozpočte rozhoduje výnos z ďalšieho eura, nie priemerný ROAS.** Podľa priemeru vždy „vyhrá“ brand.
  Pri návrhu presunu rozpočtu medzi kampaňami sa pýtaj, ktorá kampaň ešte škáluje (stratený podiel zobrazení pre
  rozpočet pri výkone nad cieľom), nie ktorá má najvyššie číslo. U nás to počíta `scripts/budget_advisor.py`
  (verdikt po kampaniach, výnos z ďalšieho eura zo simulácií Googlu, rozdelenie fixného rozpočtu).
- **Vlastný zásah hodnoť proti kontrole.** Okno pred a po zmene porovnaj s kampaňami, ktoré sa v tom čase nemenili,
  inak pripíšeš zmene sezónu. Rozhodovacie pravidlo (kedy sa hýbe cieľom a kedy rozpočtom) musí existovať skôr než
  výpočet; bez neho výpočet nedá použiteľný verdikt.
- **História zmien sa nedá dohnať.** `change_event` má 30 dní; kto chce vyhodnocovať zásahy spätne, musí si ich
  ukladať (prípadne jednorazovo exportovať históriu zmien z rozhrania). U nás ich denne ukladá
  `scripts/change_archive.py` do `operations/change-archive/`, zmenu vyhodnotí `scripts/change_impact.py`.
- **Položky s málo dátami nehodnoť podľa surového pomeru.** Produkt s jednou konverziou z dvoch klikov nie je
  víťaz a dopyt s jedným klikom bez konverzie nie je odpad. Náš prah 3 / CVR
  (`operations/frameworks/core-ppc-reasoning.md`) rieši to isté; pritiahnutie k priemeru účtu (shrinkage) je možnosť
  na zoradenie kandidátov.
- **Veľa porovnaní naraz vyrobí náhodných víťazov.** Pri 40 nadpisoch vedľa seba pár z nich vyjde dobre čírou
  náhodou. Texty hodnoť po kategóriách (výhoda obchodu, výhoda produktu, výzva k akcii), nie po jednom.
- **Test titulkov alebo obrázkov vo feede:** skupiny vyvážené podľa kategórie, porovnanie s kontrolnou skupinou aj
  s vlastným predošlým obdobím, výsledok ako rozpätie, nie jedno číslo.
- **Trh, alebo nastavenie?** Pri poklese porovnaj relatívnu zmenu tej istej metriky v ostatných účtoch na trhu
  alebo v ostatných krajinách toho istého klienta. Porovnávaj zmeny, nie absolútne hodnoty.
- **Pre malé objemy:** ber metódy, ktoré robia záver opatrnejším (kontrola, rozpätie, korekcia lagu). Regresie
  elasticity, rozhodovacie stromy a analýzy životnosti kreatív potrebujú stovky zásahov či kreatív a pri pár
  desiatkach konverzií mesačne dajú presne vyzerajúce číslo bez opory.

### Štatistiky aukcií: čítať s históriou a so slepými miestami

- **Vidíme len aukcie, v ktorých sme boli.** Pri strate na rozpočte nad 20 % chýbajú popoludňajšie a večerné aukcie
  a obraz konkurencie je neúplný. Podiel zobrazení konkurenta v našom reporte nie je jeho podiel na trhu.
- **Silu konkurenta čítaj z dvoch čísel naraz:** prekrytie (ako často sa stretávame) a pozícia nad nami, v Shoppingu
  náš podiel víťazných zobrazení. Vysoké prekrytie pri nízkej pozícii nad nami je dobrá správa.
- **Jedno obdobie nestačí.** Mesačný export za rovnako dlhé okno, v sezóne častejšie; sledovať 3–5 hlavných
  konkurentov a nových hráčov. U nás históriu drží `scripts/auction_insights.py`.
- **Pred reakciou over výsledok.** Posun v aukcii bez zmeny ceny za konverziu alebo ROAS nie je dôvod na zásah;
  absolútny vrch stránky sa nemusí oplatiť.
- **Dvojité zobrazenie (od 04/2025)** mení podiely bez zmeny ponúk. Brandovú kampaň exportuj zvlášť: ukáže, kto
  bidduje na našu značku.
- Postup a tabuľka „nález → kam ďalej“: `operations/playbooks/auction-insights-skill.md`.

### Čerpanie rozpočtu: doháňať s rozumom, pridávať len tam, kde rozpočet brzdí

- **100 % čerpanie znamená útratu podľa plánu, nie dobrý výkon.** Čerpanie a výsledok sa hodnotia zvlášť.
- **Pri nedočerpaní najprv hľadaj poruchu, potom rozpočet.** Zamietnuté reklamy, pozastavená kampaň, úzke cielenie
  alebo prísny cieľ. Vyšší rozpočet pomôže len kampani, ktorú rozpočet brzdí; inde je to len riziko prečerpania,
  keď sa zobrazovanie náhle zlepší.
- **Strop na doháňanie: najviac 2× bežné denné tempo** (plán ÷ dni obdobia). Kto neminie plán ani pri dvojnásobku,
  toho nebrzdí rozpočet. Čo sa do stropu nezmestí, je téma na dohodu s klientom (prenos do ďalšieho mesiaca, nižší
  plán), nie na nárazovú útratu v posledných dňoch.
- **Nové denné rozpočty = zvyšok plánu ÷ zostávajúce dni, rozdelené v dnešných pomeroch.** Kampaň so zámerným
  rozpočtom (brand s rezervou, malý pevný Display) sa z delenia vynecháva a ráta sa tým, čo naozaj minie.
- **Radšej časté malé úpravy než jedna veľká na konci mesiaca:** veľký skok rozpočtu ruší stratégiu ponúk.
- **Čo je už nad schválenou sumou, zníženie rozpočtu nevráti.** Pri klientovi s tvrdým stropom treba prečerpanie
  vidieť skôr, než nastane.
- **Jeden rozpočet na viacerých platformách hodnoť súčtom**, inak nedočerpanie na jednej skryje prečerpanie na druhej.
- U nás: `scripts/budget_pacing.py` (strop a návrh rozpočtov od 2. 12. 2026), výklad `weekly-check-skill.md`, krok 3.
  Návrh je aritmetika čerpania; komu pridať a komu ubrať, určuje `budget_advisor.py`.

### Diagnostika poklesu: najprv rozložiť, potom meniť

- **Nič nemeň, kým nevieš, čo opravuješ.** Zmena „aby sa niečo urobilo“ pred hovorom s klientom nie je vysvetliteľná
  ani opakovateľná a pri Smart Biddingu predlžuje učenie.
- **Kliky: tri otázky v poradí.** Klesli zobrazenia (rozpočet, učenie, konkurencia)? Držia zobrazenia a kleslo CTR
  (assety, pozícia, dopyty)? Drží oboje a stúplo CPC (skóre kvality, agresívnejšia stratégia)? Až keď nič nesedí,
  zmenil sa dopyt. U nás to jedným behom rozloží `performance_drivers.py --clicks`, dopyt má ako vlastnú zložku.
- **Cena za konverziu: najprv či je nárast skutočný** (meranie, oneskorenie konverzií), potom či je to cena
  škálovania, potom CPC alebo miera konverzie. U nás `performance_drivers.py` a weekly check, krok 1.
- **Škálovanie hodnoť cenou pridaných konverzií**, nie priemerom, ktorý škálovanie zdvihne vždy.
- **Cieľ tCPA nie je strop.** Cieľ nad cenou, ktorú chceme, dovolí cenu k nemu vytiahnuť, keď kampaň dostane rozpočet.
- **Kliky na nule zo dňa na deň** = stav účtu a platby; **cena za konverziu absurdná zo dňa na deň** = meranie.
- **Pokles CTR pri rovnakých zobrazeniach** over najprv na pozícii (zobrazenia navrchu stránky) a assetoch, až potom
  prepisuj texty.

### Odpoveď na otázku klienta: najprv otázky, potom čísla, potom text (2026-12)

- **E-mail prečítaj ako zoznam otázok.** V každej vete hľadaj, čo chýba na rozhodnutie. Vypýtaj si najviac tri veci,
  jednou vetou každú; prvá je marža, ak ide o zľavu alebo rozpočet. Z e-mailu samotného nediagnostikuj.
- **Odpoveď má pár viet bez odborných slov:** čo urobíme s číslom a trvaním, jedna veta, čo sa nemení a prečo, číslované
  prosby na klienta, **čo sa stane, keď neodpovie** („ak sa do štvrtka neozvete, rozpočet ostáva“) a skutočný dátum
  návratu, nie „pondelok po akcii“.
- **Odhad označ ako odhad.** Pri sume uveď menu a či je s DPH. Keď meníme názor oproti minulému e-mailu, povedz to.
- **Pozor na zámenu kampaní:** veta o cieli jednej kampane v texte pre klienta platí pre všetky, ak ju nepomenuješ.
- **Čísla v texte over** `client_text_check.py --whole --numbers <výstup skriptu>`; platia aj pravidlá klientskych textov (`CLAUDE.md`).
- **Tabuľka v e-maile** len jedna či dve a krátke; dlhšia analýza patrí do stránky alebo PDF. Koncept môže vzniknúť
  v Gmaile, odosiela vždy človek.
- **Neuvádzať dátum ani predchádzajúci opačný krok** (zníženie dnes po nedávnom zvýšení), ak vyvolá otázku „prečo nie
  skôr“; zmenu podať ako hotovú s dôvodom z dát. **Nesľubovať úpravy, ktoré závisia od iných** (správca webu), kým nie
  sú dohodnuté.

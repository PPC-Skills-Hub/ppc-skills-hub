# Destilát taktík — pmax

> Destilát pokročilých taktík pre kampane typu `pmax`. Skill `google-ads-performance-max-campaigns`
> tento súbor načíta, keď treba pokročilé taktiky nad rámec základného skillu.
>
> **Poznámka o povahe taktík:** to, čo je nižšie, sú **odporúčania a jedna z možností, nie striktné ani jediné
> správne postupy** — často názory/skúsenosti z väčších trhov než SK/CZ. Ber ich ako vstup do rozhodnutia a vždy
> zváž kontext klienta (viď *Povaha taktík* v `CLAUDE.md`).

## Taktiky

### Kedy PMax NEODPORÚČAŤ ako upgrade nad Standard Shopping

Plný destilát je v [shopping-tactics.md](shopping-tactics.md); tu je len rozhodovacia poznámka pre PMax.

V priamom porovnaní pri rovnakej útrate dobre optimalizovaný PMax Standard Shopping **neprekonáva** ani tam, kde
Standard Shopping beží bez pokročilých pák, a býva výrazne volatilnejší. Preto:

- **Neponúkaj PMax ako default „skús to, bude to lepšie".** „Just try PMax" je lenivé odporúčanie — PMax je nástroj,
  nie stratégia. Odporuč ho len keď engine a jeho páky sedia na cieľ klienta.
- **Ak klient už má silný dedikovaný Search + funkčný Standard Shopping, inkrementálny prínos PMaxu je malý** — v praxi
  míňa veľkú väčšinu (rádovo 90 %) na Shopping ads, do YouTube/Display ide minimum a bez rozlíšenia retargeting vs. cold traffic (nedá sa
  posúdiť inkrementalita).
- **Ak je pre klienta dôležitá stabilita a škálovateľnosť**, prefer Standard Shopping (nižšia volatilita = ľahšie
  škálovanie a komunikácia).
- **PMax zvažuj** tam, kde chýba kapacita na manuálnu správu pák Standard Shoppingu, kde je cieľom reach/akvizícia
  naprieč kanálmi, alebo pri malých objemoch, kde pokročilé Shopping páky (priority, portfolio bidding, query sculpting)
  aj tak nemajú dosť dát.

### Bidding: koniec „target overperformance" (17. 8. 2026) → [bidding-tactics.md](bidding-tactics.md)

Budget-limited kampane s tCPA/tROAS už neprekonávajú svoj target — doručujú bližšie k nemu. Týka sa to aj tohto
kanála. Pri návrhu alebo revízii bidding stratégie načítaj
[bidding-tactics.md](bidding-tactics.md) → sekcia *Koniec „target overperformance"*.

### Únik rozpočtu do kanálov, brand hygiena a vypnutie automatiky assetov

- **Detekcia úniku rozpočtu do kanálov.** Feed-only PMax má smerovať väčšinu rozpočtu do Shoppingu a dynamického
  remarketingu, teda tam, kde je reálny nákupný zámer. Rozpad nákladov cez `segments.ad_network_type` ×
  `segments.ad_using_product_data`: Shopping = (SEARCH, true), únik = CONTENT / YOUTUBE. Stabilný celkový výsledok
  môže maskovať prepad efektivity.
- **Podiel Shoppingu pri plnom asset sete.** Ak podiel Shoppingu klesne pod 50 % nákladov, kampaň prestáva robiť to,
  v čom je najúčinnejšia (alert `LOW_SHOP`, so šumovým filtrom na minimálnu útratu za 7 dní).
- **Podiel dynamického remarketingu.** Náklady (CONTENT, `ad_using_product_data` = true) nad ~30 % nákladov kampane
  = signál, že kampaň „prejedá" existujúci dopyt namiesto jeho rozširovania. Vysoký ROAS je tu zavádzajúci, lebo
  oslovuje ľudí, ktorí už mali záujem.
- **Engaged-view konverzie.** Ak konverzie pripísané zhliadnutiu videa bez kliku presiahnu ~10 %, nafukujú vykázaný
  výnos. Filter `segments.conversion_attribution_event_type = engaged_view` na `all_conversions`, odpočítať od
  reportovaného ROAS a rozhodnutia o škálovaní stavať na očistenom čísle.
- **Vypnutie automatickej tvorby assetov.** `campaign.asset_automation_settings`: text, `final_url_expansion`,
  extrakcia a vylepšovanie obrázkov, enhanced videá. Automaticky vygenerované materiály bývajú mimo brandu a raz
  vytvorené sa v kampani „zaseknú".
- **Brand hygiena v PMax.** Z dedikovanej brand kampane vylučuj non-brand výrazy negatívami na úrovni kampane
  (limit 10 000/kampaň), v dávkach ≤ 100/deň, aby sa nevyčerpal denný limit operácií a neblokovali sa ostatné zmeny.
- **Konsolidácia rozdrobených kampaní** do bucketov podľa marže s jedným cieľom návratnosti na bucket — viac dát na
  kampaň znamená stabilnejší signál pre bidding.

### Vylúčenie webov a aplikácií v PMax: len na úrovni účtu

Podľa nápovede Googlu. Občas sa píše aj o zjednotenom zozname pre všetky typy kampaní; vylúčenie na úrovni PMax
kampane oficiálne potvrdené nie je.

- **Kde:** Nástroje → Vhodnosť obsahu → Rozšírené nastavenia → Vylúčené umiestnenia; cez API
  `CustomerNegativeCriterion` (placement, mobilná aplikácia, kategória aplikácií, YouTube kanál či video).
  Zoznam ide viesť aj v MCC a priradiť ho účtom.
- **Dosah:** všetky kampane účtu s obsahovou sieťou (PMax, Display, Demand Gen, Video) a od 3/2024 aj partneri
  vo vyhľadávaní. Web, ktorý je pre PMax odpad, môže byť zámerné umiestnenie remarketingu alebo GDN: pred
  vylúčením pozri ostatné kampane účtu.
- **Limity:** 65 000 vylúčení na účet, celé youtube.com nie (konkrétne kanály a videá áno). Google blokuje
  „podľa možností“, nie zaručene.
- **Ako hľadať, čo vylúčiť:** `performance_max_placement_view` (len zobrazenia, bez nákladov), v našom nástroji
  `scripts/pmax_review.py`, časť 7, s príznakom podozrivej domény. Postup: playbook `pmax-asset-group-analyzer`,
  sekcia „7. Umiestnenia“.
- **Pre lead gen:** vylúčenia sú plot, nie liek. Keď PMax optimalizuje na kliky na telefón a e-mail, presunie sa
  na ďalšie podobné weby. Najprv cieľ (dopyty ako primárna konverzia), potom vylúčenia.

### Priorita kanálov a strop rozpočtu pre nízku prioritu (Google, 14. 10. 2026)

Ide o zmenu produktu, nie o taktiku. Google ju zapína postupne „v priebehu ďalších mesiacov“.

- **Ako funguje:** kanál alebo skupina kanálov má vysokú alebo nízku prioritu. Vysoká dostane rozpočet ako prvá
  (pri tCPA/tROAS v rámci cieľa), zvyšok ide nižšie. Nízkej sa dá nastaviť strop v % denného rozpočtu, Google ho
  dodržiava „podľa možností“, nie zaručene. 0 % útratu v kanáli zastaví. Všetko začína na vysokej, kým
  nič nezmeníme, kampaň beží ako doteraz. Nastavuje sa na účte, kampani aj na zdieľanom rozpočte.
- **Skupiny kanálov podľa typu kampane:** Search = vyhľadávanie Google, partneri, obsahová sieť; Shopping =
  vyhľadávanie Google, partneri; **PMax = „Google kanály“, partneri, obsahová sieť**; Demand Gen = „Google kanály“,
  obsahová sieť, len priorita bez stropu.
- **Slabina:** „Google kanály“ v PMax a Demand Gen sú vyhľadávanie, YouTube, Mapy, Gmail a Discover spolu. Povedať
  „menej YouTube, viac vyhľadávania“ stále nejde, na to ostávajú podklady (bez videa, texty pre vyhľadávanie).
- **Kedy pomôže:** podľa Googlu hlavne kampaniam s cieľom, ktoré rozpočet nebrzdí; samotná priorita tam obvykle
  nič nemení, strop áno. Pri kampani brzdenej rozpočtom stačí priorita.
- **V praxi:** namiesto vypnutia obsahovej siete alebo partnerov ich dať na nízku prioritu so stropom a otestovať
  s kontrolovaným rozpočtom. Kandidát je PMax s veľkým podielom obsahovej siete bez skutočných výsledkov, typicky
  lead gen s náhodnými klikmi na telefón a e-mail z bannerov (do obsahovej siete tam môže ísť aj väčšina
  nákladov PMax). Pri e-shope s dynamickým remarketingom s dobrým ROAS niet čo riešiť, ale **over vývoj
  po týždňoch**: obsahová sieť s feedom môže vo feed-only PMax dlho držať jednotky percent nákladov s výborným
  ROAS a potom narásť na desiatky percent pri mizivej miere konverzie. Rovnaký riadok „s produktmi“ teda nemusí
  byť remarketing; pri kampani, ktorá minie celý rozpočet, berie peniaze Shoppingu. Nález hľadá
  `scripts/pmax_review.py`, časť 2 (jedno okno); vývoj ukáže GAQL po týždňoch (`segments.week`,
  `ad_network_type`, `ad_using_product_data`).
- **Obmedzenia (10/2026):** z MCC sa nastaviť nedá. Nastavuje sa v UI kampane; zmenu zapíš do logu klienta
  (archív zmien ju nezachytí).
- **API (v26.1, 28. 10. 2026):** `campaign_budget.budget_network_settings` a predvolené hodnoty účtu
  `customer_budget_network_setting`; potrebuje knižnicu 35.0.0. Podľa API kanály neprichádzajú po typoch kampaní,
  ale ako `OWNED_AND_OPERATED`, `SEARCH_PARTNER` a `GOOGLE_DISPLAY`. Spôsobilosť účtu vracia
  `budget_network_eligibility.eligible`. Detail: `references/google-ads-api-updates.md`, v26.1.
- **Z nápovede Googlu (11/2026):**
  - Strop je % z **priemerného denného rozpočtu**, nie zo skutočnej útraty (100 € denne a 5 % = 5 € na kanál).
    Každý deň sa počíta odznova, nič sa neprenáša. 0 % kanál vypne (potvrdené Googlom). Po nastavení sa útrata
    kanála môže zmeniť hneď.
  - Zdieľaný rozpočet: len kampane rovnakého typu, nastavenie platí pre celý rozpočet a všetky kampane na ňom.
  - Celkový rozpočet kampane (total budget): priorita sa neuplatní, výnimkou je Demand Gen.
  - Experimenty: priorita ide použiť, ale všetky kanály v experimente majú rovnakú úroveň a zdieľaný rozpočet
    nie je podporovaný. Rozdielnu prioritu teda experimentom neotestuješ, len pred a po (`change_impact.py --change`).
  - Podľa stratégie: tCPA / tROAS bez brzdy rozpočtu = priorita nič nemení, strop áno; tCPA / tROAS brzdené
    rozpočtom = vysoká priorita prvá, nízka dostane rozpočet len vtedy, keď vie plniť cieľ; Max. konverzie /
    hodnota / kliknutia, manuálne CPC a cieľový podiel zobrazení = vysoká prvá, zvyšok nízkej.
  - **Pozor pri klikaní v UI:** nízku prioritu so stropom nedávaj riadku „Kanály na Googli“. V PMax je to
    vyhľadávanie, Shopping, YouTube, Gmail, Discover a Mapy spolu (pri e-shope bežne veľká väčšina útraty kampane),
    strop by pridusil celú kampaň. Nízka priorita patrí partnerom a obsahovej sieti.
  - **Spôsobilosť podľa API nehovorí, či funkciu ponúka UI:** UI ju môže ponúkať (karta „Prioritizácia kanálov“
    v nastaveniach kampane), kým API vracia `budget_network_eligibility.eligible = false` a žiadne nastavenie.
    Over ju v nastaveniach kampane. Nápoveda uvádza API a Editor ako „čoskoro“.
  - **Príklad nastavenia** pre feed-only PMax, ktorá minie celý rozpočet a obsahová sieť s feedom v nej nepredáva:
    Kanály na Googli vysoká, partneri nízka bez stropu, obsahová sieť nízka so stropom 5 %. Po uložení v UI ho
    API číta (`eligible = true`).

### ⏳ Úprava cieľa po kanáloch („Channels“, alfa test, 08/2026)

Google funkciu neoznámil, nápoveda ani blog k nej nie sú; informácie sú neoverené a môžu sa zmeniť.

- Iná funkcia než priorita kanálov vyššie. V nastaveniach PMax kampane je sekcia „Channels“ s posuvníkom pre
  vyhľadávanie, partnerov, YouTube, obsahovú sieť, Discover, Gmail a Mapy zvlášť (Shopping v zozname nie je).
  Kladná úprava kanálu cieľovú cenu za konverziu uvoľní, záporná sprísni; ľavý koniec je „Auto“. Kanál sa vypnúť
  nedá a nejde o delenie rozpočtu.
- Stav: označené „Alpha“, prístup cez zástupcu Googlu. Známe je len použitie s CPA; či funguje s tROAS,
  potvrdené nie je.
- **V praxi:** kým to nie je verejné, feed-only PMax a kontrola kanálov v `pmax_review.py` ostávajú. Ak sa funkcia
  rozšíri, rieši slabinu priority kanálov („Google kanály“ ako jeden celok).

### ACQ / RTN rozdelenie PMax a ochrana brandu

Postup z väčších e-commerce trhov; mantinel pre SK/CZ je v druhom bode.

- **PMax ACQ:** bidding „Optimize for new customer acquisition" (len noví zákazníci), customer match zoznamy ako
  vylúčenie. **PMax RTN:** štandardný PMax s 1st-party publikami (customer match, GA4, e-shop). V takých účtoch
  PMax/Shopping nesie väčšinu útraty.
- **Predpoklad:** aktuálny customer match zoznam (napr. nákupy za 540 dní) s dostatočnou veľkosťou a ideálne
  automatický upload z e-shopu/CRM. Pri malých SK/CZ e-shopoch rozdelenie zdvojnásobí počet kampaní a rozdelí
  konverzie — ak by niektorá polovica klesla pod prah 30 (tCPA) / 50 (tROAS) konverzií mesačne, radšej jedna kampaň s režimom
  „bid higher for new customers" a vyššou hodnotou nového zákazníka.
- **Kanibalizácia brandu:** PMax má byť doplnok Search/Shoppingu, nie náhrada. Kontroluj, či nemíňa na brand
  dopytoch, ktoré by prišli aj organicky (brand vylúčenia, search terms insights). Brand máva nízku inkrementalitu
  (orientačne okolo štvrtiny, viď [bidding-tactics.md](bidding-tactics.md)), takže PMax s vysokým brand podielom vyzerá v reporte lepšie, než reálne je.

### Product bucketing PLATINUM / GOLD / SILVER / BRONZE

- **Najprv vyčleniť brand** (a novinky, ručné stromy) z dát pred klasifikáciou, kampane identifikovať podľa ID.
  Brand v produktovej kampani dvíha priemer a bidding potom financuje produkty, ktoré si to nezaslúžili.
- **Adaptívne okno:** 30 dní; pri < 10 predávajúcich produktoch 60 → 90 → 120 → 180 dní; ani potom nie → nedeliť.
  Katalóg z Merchant Center (aj produkty s 0 impresiami), nie len výkonový report.
- **Buckety v pevnom poradí:** BRONZE = 0 kliknutí; PLATINUM = top ~10–50 produktov podľa hodnoty konverzií;
  SILVER = cost nad mediánom cost produktu A (0 predajov alebo ROAS v spodnom kvartile); GOLD = zvyšok.
  Prahy z rozdelenia v účte, nie fixné. Produkty pod ~50 kliknutiami zostávajú v GOLD.
- **Životaschopnosť:** kampaň s tROAS ~50 konv./mes. (ideál 60–90); SILVER < 30 → zlúčiť do GOLD. Malé účty = 2–3 buckety.
- **Labely** cez `custom_label_n` s prefixom (napr. `PREFIX_PLATINUM`) v supplemental feede (ID, label) alebo
  v Mergade; strom v asset group má strop ~1 000 uzlov, zoznamy ID neškálujú. Najnižší bucket = „všetko okrem
  vyšších", aby nové produkty vždy niekam padli. Kontrola: súčet bucketov = počet produktov vo feede.
- **Rozpočet a ciele:** pool = skutočná priemerná denná útrata za 30 dní; cieľ obchodu = 100 ÷ marža %;
  tROAS PLATINUM ~0,9×, GOLD 1,0×, SILVER ~1,2×, BRONZE ~1,1× cieľa.
- **Migrácia:** najlepšia non-brand kampaň sa stane PLATINUM (zachová históriu), ostatné nové vytvoriť pozastavené,
  po 12–24 h prekryvu zúžiť strom a staré pozastaviť. Rollback = plný strom + zapnúť staré.
- **Cyklus:** pri ~50 nových konverziách, typicky mesačne; kontrola 30d vs. 7d (pri nezhode rozhoduje dlhšie okno),
  kvartálne prejsť 0-klikové produkty proti loňsku, logovať počty a presuny.
- **Pre SK/CZ:** pri väčšine malých e-shopov vyjde PLATINUM + zvyšok alebo žiadne delenie. Pre zombie produkty
  máme v Shopping skille aj alternatívu Standard Shopping s Maximize Clicks.
- **Pred zavedením posuvný spätný test** (buckety z 1. polovice okna → výkon v 2. polovici, na viacerých posunoch).
  Keď prevaha PLATINUM medzi posunmi kolíše okolo 1× a SILVER sa obracia, nedeliť. Pri krátko žijúcich
  produktoch (kus po kuse) bucketovať **podľa modelu**, nie ID. Nástroj: `/product-bucketing`.

### Založenie PMax v účte s bežiacimi kampaňami

- **Nová kampaň nededí nič:** brand list, zoznamy negatív ani ciele. Štartuje s predvolenými cieľmi účtu (typická
  chyba: týždne bez konverzií v stĺpci napriek nákupom, lebo cieľom sú zobrazenia produktov a začatie pokladne).
- **Presun produktov:** stará kampaň s históriou si nechá najlepšie produkty s rozpočtom ~20 % nad ich doterajšie
  náklady, zvyšok ide do novej. Presun bestsellerov stojí pár dní predajov. Nová kampaň najprv, vylúčenie zo starých
  až keď sa zobrazuje, 12–24 h v oboch. Postup: PMax skill, sekcia 1, a plán rozbehu.
- **Rozpočet:** z nákladov produktov za 30 dní, s pomenovaním presun oproti nárastu. Produkty bez histórie ~30 %
  denného nákladu typickej kampane. Okno so sviatočnou akciou nafukuje ROAS.
- **Automatizácia podkladov má pri PMax 7 typov** a API vracia len nastavené; „nenastavené“ neznamená vypnuté.
  Feed-only: vypnúť všetkých 7, prázdne polia nestačia. Google aj tak v 2026 testoval AI videá, sleduj
  náklady podľa kanála. Stav: `pmax_review.py`, časť 1.
- **Obrázky z cieľovej stránky sú od 4. 12. 2026 pri každej novej PMax kampani zapnuté**, aj keď sú dynamické
  obrázky v účte vypnuté; existujúce kampane sa nemenia. Do reklám sa môže dostať banner skončenej akcie, fotka
  tímu či fotobanka a klient ponechaním potvrdzuje práva k obrázkom. Pri novej kampani vypnúť výslovne
  (rozhranie: nastavenia kampane, Obrázky; API: `GENERATE_IMAGE_EXTRACTION = OPTED_OUT`).
- **Feed-only nie je len Shopping.** Časť rozpočtu môže ísť do Searchu a videa. Mŕtve ID v strome ju posúvajú
  (keď je väčšina ID v strome bez dát, môže takmer celý rozpočet skončiť v Searchi; `feed_audit.py`, sekcia I).
- **Možnosť pre nový e-shop:** Standard Shopping a PMax až po ~15 konverziách. Prah pre cieľ ostáva 30 (tCPA) / 50 (tROAS).
- **Pre SK/CZ:** samostatná kampaň na kategóriu často neunesie prah cieľa. Väčšinou je lepšia kategória vo väčšej
  kampani a vylúčené produkty.

### Viacrozmerná segmentácia: marža, sklad, cena, novinky

- Výkonové buckety (ROAS, objem) sa pozerajú dozadu. Rozmery známe **vopred** (marža, sklad, cena voči konkurencii,
  novinka, sezóna) nezávisia od zašumenej histórie, preto pomáhajú najmä malým účtom.
- Kombinuje sa pravidlami (napr. marža > 40 % A skladom → „Profit Drivers“; málo skladom → „Low Visibility“).
- **Pre SK/CZ:** rozmery zliať do 2–3 kampaní, nie kampaň na kombináciu. Maržu radšej cez hodnotu konverzie (POAS),
  ak to klient vie; inak maržová skupina v custom labeli → `group_by: attribute` v `/product-bucketing`.

### Heroes / Others podľa konverzného pomeru, nie počtu konverzií

Možnosť s nízkou váhou: nestojí na kontrolovanom teste.

- Dve PMax kampane, delené pravidlom: **Heroes = CR nad zvoleným prahom (napr. 1,5 %) za dlhšie okno (napr. 120 dní)**, Others = zvyšok, labely
  raz týždenne. Delenie podľa počtu konverzií totiž držalo v Others produkty s dobrým CR, ktoré nemali šancu nazbierať objem.
- Očakávaný efekt: tržby rastú rýchlejšie než náklady, Heroes rastú tržbami z podobného rozpočtu, Others vo všetkom.
  Veľkosť efektu je orientačná.
- **Kontrolný trh** (rovnaký klient, iná krajina bez zmeny) je dobrý dizajn pri viactrhových klientoch.
- **Pre SK/CZ:** CR produktu pri malých dátach je šum (minimum klikov alebo shrinkage, ako pri SILVER
  v `/product-bucketing`) a ignoruje cenu a maržu. Naše delenie podľa hodnoty / ROAS / marže to zahŕňa. Kritérium
  CR testovať len ako alternatívu v spätnom teste, nie ako náhradu.

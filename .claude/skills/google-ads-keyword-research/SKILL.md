---
name: google-ads-keyword-research
description: Kompletný keyword research workflow pre Google Ads Search kampane, ktorý kombinuje dva zdroje, ktoré sa dopĺňajú — Google Keyword Planner cez Google Ads API (skript `scripts/keyword_planner.py` — zadarmo, oficiálne objemy, 12–48-mesačná sezónnosť, CPC v EUR, nápady zo seed slov, URL aj domény konkurenta) a DataForSEO MCP (platené kredity — intent, keyword difficulty, kľúčové slová, na ktoré konkurenti reálne rankujú, long-tail návrhy, SERP). Funguje aj z CSV vstupu (export z KW Plannera, DataForSEO, od klienta) — doplní presné objemy a pokračuje intentom. Použi vždy, keď používateľ žiada "keyword research", "kľúčové slová pre kampaň", "aké kľúčové slová použiť", "objem vyhľadávaní", "KW planner", "keyword planner", "analýza kľúčových slov", "čo vyhľadáva konkurencia", "sezónnosť kľúčových slov", "rozšírenie kľúčových slov", "negatívne kľúčové slová pred spustením", "spracuj CSV s kľúčovými slovami", "mám export z KW Plannera", alebo keď Search skill potrebuje podklad pre STAG štruktúru.
---

# Google Ads — Keyword Research (Keyword Planner + DataForSEO)

Skill na kompletný keyword research pre Google Ads Search kampane. Kombinuje **dva zdroje, ktoré sa dopĺňajú**:

- **Google Keyword Planner** cez Google Ads API (`scripts/keyword_planner.py`). Je **zadarmo**, dáta idú priamo od Googlu.
- **DataForSEO MCP**. Míňa **predplatené kredity**, preto ho používaj len na to, čo Keyword Planner nevie.

## Rozdelenie úloh — kto čo robí

| Úloha | Nástroj | Prečo |
|---|---|---|
| Objem, competition, CPC (low/high top of page + avg CPC) | **Keyword Planner** `metrics` | Oficiálny zdroj, CPC rovno v mene účtu (EUR), zadarmo |
| Sezónnosť a medziročný trend | **Keyword Planner** `--months 24` (až 48) | Mesačná séria je súčasťou každého výstupu |
| Rozšírenie zo seed slov | **Keyword Planner** `ideas --seed` | Google nápady vrátane synoným a variantov bez diakritiky |
| Nápady zo stránky klienta / kategórie | **Keyword Planner** `ideas --url` | Čo Google spája s obsahom stránky |
| Nápady z celej domény (klient aj konkurent) | **Keyword Planner** `ideas --site` | Témy, ktoré Google priraďuje k webu |
| Tematické zoskupenie (pomôcka pre STAG, brand vs. non-brand) | **Keyword Planner** stĺpec `concepts` | Google KEYWORD_CONCEPT anotácie |
| Long-tail frázy obsahujúce seed slovo | **DataForSEO** `dataforseo_labs_google_keyword_suggestions` | KP long-tail často vynechá |
| Príbuzné vyhľadávania („ľudia hľadajú aj“) | **DataForSEO** `dataforseo_labs_google_related_keywords` | Iná logika než KP nápady |
| **Search intent** | **DataForSEO**: `search_intent_info` z Labs odpovedí, inak `dataforseo_labs_search_intent` | KP intent nemá |
| Keyword difficulty | **DataForSEO** `dataforseo_labs_bulk_keyword_difficulty`, len CZ/DACH/EN | Pre SK nespoľahlivá (viď Krok 4) |
| Na čo konkurent **reálne rankuje** + jeho pozície | **DataForSEO** `dataforseo_labs_google_keywords_for_site` | KP `--site` dá len témy webu, nie rankingy |
| Kto sú skutoční konkurenti vo výsledkoch | **DataForSEO** `dataforseo_labs_google_competitors_domain`, `serp_organic_live_advanced` | KP nevie |

**Pravidlá šetrenia kreditov:**
1. **Objemy a CPC nikdy neťahaj z DataForSEO** (`kw_data_google_ads_search_volume`, `dataforseo_labs_google_historical_keyword_data`). Sú to tie isté dáta z Google Ads, len za kredity. Výnimka: Keyword Planner skript zlyhá (token, limit). Vtedy to vo výstupe uveď.
2. **Do DataForSEO posielaj až prefiltrovaný zoznam** (po filtri objemu a relevancie v Kroku 3), nie celý surový pool.
3. **Kandidátov z DataForSEO** (suggestions, related, keywords_for_site) **over cez Keyword Planner `metrics`**. Rozhodujúce sú Google objemy a CPC.
4. **Intent z Labs odpovedí je v cene.** `keyword_suggestions`, `related_keywords` aj `keywords_for_site` vracajú pri každom slove
   `search_intent_info.main_intent`. Tieto slová už neposielaj do `dataforseo_labs_search_intent`.
5. Medzivýsledky (CSV, JSON z DataForSEO) si odkladaj do scratchpadu a pri opakovaní ich použi znova. Rovnaké volanie nespúšťaj dvakrát.
6. **Strop bez potvrdenia: 0,10 $ za celý research** (výnimka v CLAUDE.md, *Platené služby*). Pred
   prvým volaním zrátaj odhad: Labs (suggestions, related, keywords_for_site, difficulty, intent) ~0,01 $ za volanie
   + ~0,0001 $ za vrátené slovo (pri `ranked_keywords` 0,012 $ + 0,00012 $), SERP hĺbky 10
   ~0,002 $ za dopyt. Do 0,10 $ volaj bez pýtania. Nad 0,10 $ predlož počet volaní, odhad ceny a čo to prinesie,
   a pokračuj až po súhlase. Na konci uveď počet volaní a minutú sumu (pole `cost` v odpovediach). Bez prístupu
   k DataForSEO MCP pokračuj fallbackom (Krok 4) a povedz, čo chýba.

**Keď sa zdroje nezhodujú:**
- Objem a CPC: **platí Keyword Planner**.
- Slovo má v KP `0` / „BEZ DÁT v Keyword Planneri“, ale DataForSEO Labs mu ukazuje objem: označ ho ako **„len odhad DataForSEO“**. Ide o long-tail na test (phrase/exact v existujúcej ad group), nie o základ ad group.
- Intent a difficulty sú len z DataForSEO. Ak DataForSEO nie je dostupný, viď fallback v Kroku 4.

## Ako tento skill používať

Pred spustením workflow **musíš zistiť**:

1. **Seed kľúčové slová**: 3–10 základných KW, ktoré klient považuje za relevantné. Alternatívne URL webu alebo kategórie.
2. **Segment**: e-commerce, alebo služby/Lead Gen? Ovplyvňuje filtrovanie intentu.
3. **Trh a jazyk**: primárne SK, prípadne CZ, HU alebo viac trhov.
4. **Konkurenti**: domény 1–3 hlavných konkurentov (na keyword gap). Nikdy nie iný náš klient, over v `clients/`.
5. **Cieľ kampane**: konverzie, leady, traffic? Ovplyvňuje prioritizáciu KW.

Bez seed KW (alebo URL) a trhu neštartuj, opýtaj sa.

**Vstupné body — skill sa prispôsobí:**

| Vstup | Workflow |
|---|---|
| **Seed KW / URL** | Kompletný workflow, Kroky 1–9 (e-shop s viacerými kategóriami: najprv Krok 0) |
| **CSV / zoznam KW** (export z KW Plannera, DataForSEO, od klienta) | Sekcia 0, potom od Kroku 3 |
| **Bežiaci účet sledovaný mesačným monitorom** (klient v `operations/keyword-monitor-config.json`) | Najprv `python3 scripts/keyword_monitor.py gap --client <klient>`: podiel tém na hľadanosti oproti nákladom, pokrytie podľa typu zhody, hľadané slová bez presného slova. Hľadanosť, CPC a konkurencia sú v poslednom snapshote `operations/keyword-monitor/<klient>/`, znova ich neťahaj. Keyword Planner (Krok 1) len na nové témy mimo snapshotu, potom od Kroku 2. Postup: `operations/playbooks/keyword-monitor-skill.md` |

Pre pokročilé taktiky viď `references/search-tactics.md`.

### Ako spúšťať nástroje

**Keyword Planner** (beží s načítanými premennými prostredia `GOOGLE_ADS_*`; na macOS `source ~/.zshrc`, na Windows sa `source` vynecháva a Python je `.venv/Scripts/python.exe`):
```bash
source ~/.zshrc >/dev/null 2>&1; .venv/bin/python scripts/keyword_planner.py <ideas|metrics> [parametre] --out <scratchpad>/<nazov>.csv
```
Kompletné parametre sú v hlavičke skriptu. Najdôležitejšie: `--geo SK|CZ|HU|…` (viac krajín oddelených čiarkou = jeden spoločný objem), `--lang sk|cs|hu|all`, `--months 12–48`, `--min-volume`, `--network search|partners`. Skript len číta, volá sa z MCC z premennej `GOOGLE_ADS_CUSTOMER_ID` (CPC v mene tohto účtu). Klientsky účet netreba.

**DataForSEO:** nástroje DataForSEO MCP (názov nástrojov podľa inštalácie; ak sú v session odložené, najprv ich načítaj). MCP berie krajinu ako **`location_name`** (celý anglický názov), nie kód: SK `"Slovakia"` / `sk`, CZ `"Czechia"` / `cs`, HU `"Hungary"` / `hu`. Bez nich nástroje padnú na default USA / `en`.

---

## 0. CSV / zoznam KW na vstupe

Ak používateľ priloží CSV alebo zoznam slov:

1. **Prečítaj súbor.** Identifikuj stĺpce a over kódovanie (UTF-8 vs. Windows-1250, export z KW Plannera v SK účte môže mať rozbitú diakritiku).
2. **Doplň presné metriky cez Keyword Planner `metrics`.** Export z UI KW Plannera má pri účtoch s nízkym spendom objemy v rozsahoch („1K–10K“). API vráti konkrétne čísla, mesačnú sériu aj CPC:
   ```bash
   .venv/bin/python scripts/keyword_planner.py metrics --geo SK --lang sk --file <cesta.csv> --months 24 --out <scratchpad>/kp_metrics.csv
   ```
   Skript z CSV vezme stĺpec `keyword` / `Keyword` / `Kľúčové slovo`, inak prvý stĺpec.
3. **Pozor na menu CPC v pôvodnom exporte.** Býva v mene účtu, z ktorého sa export robil (EUR, ale aj USD/CZK), a je bez dane. Nepredpokladaj ju. Výstup skriptu má menu v stĺpci `currency`.
4. **Vyfiltruj nulové a príliš nízke objemy** (pod ~10/mesiac) a pokračuj **Krokom 3**.

---

## 1. Kompletný workflow (krok za krokom)

### Krok 0 — E-shop: ktoré kategórie unesú platený klik (pred hľadaním slov)

Len **e-shop s viacerými kategóriami** (pri lead gene preskoč, hraničný CPC je v playbooku
`bidding-strategy-selector`). Najprv sa vyberú stránky, ktoré sa v Searchu zaplatia, až potom sa pre ne hľadajú
slová; research pre kategóriu, ktorá nakoniec vypadne, je zbytočný. Metóda: `maxCPC = CR × AOV / cieľový ROAS`
vstupnej stránky z GA4 proti CPC trhu (`references/search-tactics.md`, taktika „Kde začať so Search na veľkom
e-shope“).

**a) Bezplatný beh (spusti bez pýtania):**

```bash
python3 scripts/landing_page_priority.py --client <klient> --goal-roas <% z briefu> --crawl
```

GA4 (vstupné stránky), CPC z Ads, Merchant Center (vyradí produkty, porovnávacia cena Googlu), Keyword Planner
a stiahnutie stránok cez requests — nič z toho nestojí kredity, všetko len číta. Pri malom webe `--days 180`,
výber zúžiť `--include` (napr. `'/c[0-9]+$'`), celý výsledok `--csv`. Ak chýba prístup (GA4 cez gcloud ADC,
Merchant Center cez service account), skript to povie: povedz to jednou vetou, krok
preskoč a kategórie vyber podľa briefu a Kroku 7.

**Nový e-shop bez nákupov v GA4** (skript skončí hláškou „GA4 nemá za okno žiadne nákupy“): spusti režim
`--new-shop`. GA4 nevolá a vzorec otočí na **potrebné CR = CPC × cieľový ROAS / AOV**, teda akú mieru konverzie
musí kategória mať, aby klik plnil cieľ:

```bash
python3 scripts/landing_page_priority.py --customer-id <ID> --merchant <MC ID> --goal-roas <% z briefu> \
    --new-shop --ref-cr <očakávané CR v %> --ref-cr-source "<odkiaľ je>" --geo SK --lang sk
```

- Kategórie berie z `product_type` vo feede (`--type-level 2` skráti hierarchiu), AOV je medián ceny produktov,
  CPC z Keyword Plannera (najviac `--kp` kategórií, predvolene 25). Zadarmo, len číta.
- **`--ref-cr` pýtaj od klienta** (miera konverzie platformy, sesterského e-shopu, predchádzajúceho webu) a uveď
  zdroj. Bez neho skript použije pracovné pásma (postaviť do 1,5 %, hranica do 3 %) a vo výstupe povie, že sú
  predpoklad; tak to povedz aj v návrhu. Mieru konverzie neodhaduj z priemeru odboru.
- **„over AOV“** = cena vo feede je za meter alebo kus (tovar na mieru, príslušenstvo) a ako hodnota objednávky
  nesedí. Skutočnú priemernú objednávku kategórie zisti od klienta a zadaj cez `--categories súbor.csv`
  (`kategoria;url;aov;seed`); tým istým súborom vieš zadať aj adresy kategórií a vlastné seed slová.
- **„neoverené“** = na kategóriu sa Keyword Planner pre limit nepýtal, **„bez CPC“** = nenašiel hľadanosť.
- Potrebné CR je latka, nie prognóza. Kategórie „postaviť“ sú kandidáti do prvej Search kampane; po 4–8 týždňoch
  kampaní spusti skript bez `--new-shop`, už s GA4, a výber prehodnoť. Do návrhu napíš, že výber je z odhadu.

**b) Platené doplnenie — len po potvrdení používateľom.** Ak výstup obsahuje sekciu *„Odporúčané platené
doplnenie (spustiť len po potvrdení)“*, **nespúšťaj ju sám**, ani keď sú kľúče v prostredí. Používateľovi ju
predlož ako odporúčanie: čo by priniesla, na koľko stránok / produktov, odhad ceny (Firecrawl ~1 kredit na
stránku, DataForSEO SERP ~0,004 $ na produkt) a hotový príkaz zo sekcie. Spusti až po jeho súhlase, a len to,
čo odsúhlasil. Ak k niečomu chýba prístup (sekcia napíše „chýba …“), povedz, čo by bolo treba
(`FIRECRAWL_API_KEY`, `DATAFORSEO_LOGIN` a `DATAFORSEO_PASSWORD` v premenných prostredia), a pokračuj bez toho. Bez platenej
časti je výsledok plnohodnotný; prídu len o kontrolu stránok s výpisom načítaným JavaScriptom a o ceny
produktov bez porovnávacej ceny Googlu.

**c) Čítanie výstupu:**
- **postaviť** = kandidát na vlastnú ad group / kampaň, poradie podľa rezervy. Jeho URL a názov kategórie sú
  vstup pre Krok 1 (`--url`, seed slová). Pri zdroji CPC „KP“ alebo „trh“ je to odhad: strop alebo ponuku
  (Max Clicks s max CPC limitom, Manual CPC) nastav pod maxCPC, kým nie je reálne CPC.
- **hranica** = zaplatí sa len so stropom ponuky na úrovni maxCPC; pri bežiacej kampani je to prvý kandidát
  na kontrolu cieľa ROAS, nie na rast.
- **opraviť** = najprv stránka, potom kampaň: ceny prvých produktov oproti trhu (tabuľka „Ceny prvých
  produktov“, `feed-audit`), radenie kategórie a či sa stránka líši od lepšie konvertujúcej sestry (napr.
  stropné vs. nástenné svietidlá). Zadanie pre klienta, nie zásah do kampane.
- **nekonvertuje** = veľa relácií, takmer žiadne nákupy. Najprv over, či sa sortiment nepredáva inak
  (dopyt, formulár, telefonát, predajňa) — vtedy GA4 nákupy nie sú správne meradlo a stránka patrí
  do lead gen výpočtu; inak ako „opraviť“.
- **ROAS Ads a „⚠️ Ads nad cieľom“:** pri stránkach, na ktoré už vedie Search, ukáže skript ROAS z Ads.
  GA4 pripíše nákup len relácii, ktorá na stránke začala; Ads aj neskorší návrat. Pri drahom tovare s dlhým
  rozhodovaním GA4 stránku podhodnotí (napríklad GA4 2 nákupy pri ROAS v Ads vysoko nad cieľom).
  Pri rozpore rozhoduje ROAS Ads; metóda GA4 je na stránky, ktoré v Searchu ešte nie sú.
- **vynechať** = do Searchu nedávať (ani cez AI Max/DSA ju nenechávať ako cieľ); prípadne len Shopping.
- **tenká** = 1–2 produkty, kampaň na ňu nestavať. „produkty 0“ bez Firecrawlu je rozcestník podkategórií
  alebo výpis načítaný JavaScriptom: otvor ju ručne, alebo ju zaraď do platenej časti (b).
- **málo dát** = pod 10 nákupmi; zlúčiť s nadradenou kategóriou alebo „Na test“ v Kroku 7.
- Ceny „nedostatok dôkazov“ / „nedá sa spárovať“ / „neporovnateľné“ sú bežné pri vlastnej značke klienta
  a pri použitom tovare, nie chyba.
- Upozornenie **AOV v Ads oproti GA4**: kým sa nevyjasní (DPH, doprava v tržbách, zloženie konverzií),
  ber verdikty pri hranici s rezervou; pri známom rozdiele DPH spusti s `--revenue-factor`.

### Krok 1 — Rozšírenie cez Keyword Planner (zadarmo, vždy)

Zo seed slov, zo stránky klienta a z domén konkurentov vygeneruj pool kandidátov. Behy rob s ~3 s pauzou, Keyword Planner má vlastný limit volaní (skript pri ňom čaká sám).

```bash
# a) seed slová (max 20 v jednom behu)
keyword_planner.py ideas --geo SK --lang sk --seed "seed1,seed2,…" --months 24 --out <scratch>/kp_seed.csv
# b) stránka klienta / kľúčová kategória
keyword_planner.py ideas --geo SK --lang sk --url https://www.klient.sk/kategoria --out <scratch>/kp_url.csv
# c) celá doména konkurenta (témy, ktoré Google spája s jeho webom)
keyword_planner.py ideas --geo SK --lang sk --site konkurent.sk --min-volume 20 --out <scratch>/kp_site_konkurent.csv
```

- `--seed` + `--url` naraz vráti len slová súvisiace s **oboma**, čo je užitočné na zúženie na jednu kategóriu. Na široký pool spúšťaj zvlášť.
- `--site` sa nedá kombinovať so `--seed` ani `--url`.
- Stĺpec `concepts` (napr. `Non-Brands [Neznačkové|NON_BRAND]`, `<značka> [Značky|BRAND]`) použi v Kroku 7 na oddelenie brand/competitor slov a ako prvý návrh tém.

### Krok 2 — Doplnenie long-tailu cez DataForSEO

Keyword Planner vracia hlavne hlavné frázy. DataForSEO doplní dlhé frázy a príbuzné vyhľadávania.

**Nástroj:** `dataforseo_labs_google_keyword_suggestions` (každý hlavný seed zvlášť; frázy obsahujúce seed)
```
keyword: [seed], location_name: "Slovakia", language_code: sk, limit: 50
filters: ["keyword_info.search_volume", ">", 0]
```
**Nástroj:** `dataforseo_labs_google_related_keywords` (voliteľne, pri úzkych témach)
```
keyword: [seed], location_name: "Slovakia", language_code: sk, depth: 1, limit: 50
```
Z odpovede si pri každom slove ulož aj `search_intent_info.main_intent`. Intent pre tieto slová v Kroku 4 nepýtaj znova.

Nové slová, ktoré v KP poole ešte nie sú, **over cez Keyword Planner `metrics`** (zadarmo) a zlúč s výstupom Kroku 1:
```bash
keyword_planner.py metrics --geo SK --lang sk --file <scratch>/dfs_nove.txt --months 24 --out <scratch>/kp_dfs_overenie.csv
```
Pri každom slove si poznač **zdroj** (`KP`, `DFS→KP`, `len DFS odhad`).

### Krok 3 — Prvé filtrovanie (pred platenými volaniami)

Z celého poolu (KP + overené DFS) vyraď ešte **pred** Krokom 4:
- slová pod ~10 hľadaní/mesiac (na SK trhu nefiltruj agresívnejšie, viď sekcia 3),
- zjavne irelevantné (iný produkt, iná služba, čo klient podľa briefu nepredáva), ktoré presuň do kandidátov na negatíva. Slová ako „zadarmo“, „práca“, „lacné“ či „bazár“ medzi ne automaticky nepatria: často ich píše kupujúci („doprava zdarma“, „zemné práce“). Rozhoduje zoznam `.claude/skills/google-ads-search-campaigns/negativa-sk-cz.md` (bloky podľa typu klienta a časť „Na zváženie: vždy sa najprv opýtaj“),
- duplicity (varianty s diakritikou a bez nej nechaj, majú v KP oddelené objemy, no do tabuľky ich zoskup).

Výsledok: **prefiltrovaný zoznam**. Len ten ide do DataForSEO.

### Krok 4 — Intent a difficulty (DataForSEO, na prefiltrovanom zozname)

**Intent:** slová, ktoré už majú `main_intent` z Labs odpovedí (Kroky 2 a 5), preskoč. Zvyšok (hlavne slová len z Keyword Plannera) pošli do:

**Nástroj:** `dataforseo_labs_search_intent` (max 1 000 slov na volanie)
```
keywords: [prefiltrovaný zoznam bez intentu], language_code: cs
```
- **Slovenčinu ani maďarčinu tento endpoint nepodporuje.** Pre SK slová použi `language_code: cs`. Slovenské slová model zaradí správne: „kolagén na kĺby cena“ → commercial, „čo je kolagén“ → informational, názov značky s produktom → navigational. Vo výstupe uveď „intent: model pre CZ“.
- Pre HU použi ručnú klasifikáciu (fallback nižšie).
- Pri pravdepodobnosti pod ~0,55 (ilustračne: „najlepší kolagén na kĺby“ informational 0,51 / commercial 0,49) zváž `secondary_keyword_intents` a rozhodni podľa modifikátorov.

**Keyword difficulty:** pre **SK trh je nespoľahlivá**. Slovo s competition HIGH v KP (ilustračne „kolagén na kĺby“) pokojne dostane KD 0. Pre SK ju nepúšťaj. Silu konkurencie odčítaj z KP `competition_index` a `top_bid_high`. Pre CZ alebo väčšie trhy spusti `dataforseo_labs_bulk_keyword_difficulty` (`location_name`, `language_code`) najprv na vzorke 5–10 slov. Ak väčšina vráti 0, zvyšok nespúšťaj a uveď „KD nedostupná“. KD (0–100) je SEO metrika, ale ukazuje silu organickej konkurencie: ak na slovo rankuje 10 silných domén, platená aukcia bude tiež drahšia.

**Fallback bez DataForSEO** (nástroje nedostupné alebo došli kredity): nepokračuj potichu. Intent klasifikuj ručne podľa modifikátorov (transakčný: kúpiť, cena, e-shop, objednať, predaj, názov modelu; komerčný: najlepší, recenzia, porovnanie, vs; informačný: ako, čo je, návod, prečo; navigačný: brand alebo doména). Vo výstupe ho **označ ako odhad**. Difficulty uveď ako „nedostupné“. Objemy, CPC a sezónnosť z Keyword Plannera zostávajú plnohodnotné.

**Intent kategórie a ich využitie v Search kampaniach:**

| Intent | Čo to je | Využitie v kampani |
|---|---|---|
| **Transactional** | Pripravený kúpiť / konvertovať | BOFU ad group, priorita v rozpočte, silná CTA |
| **Commercial** | Porovnáva, zvažuje, skúma ceny | MOFU ad group, benefit-focused texty |
| **Navigational** | Hľadá konkrétnu značku/web | Brand kampane, nie generické |
| **Informational** | Chce sa naučiť / zistiť | Vylúč alebo použi len pre RLSA |

**Pravidlo:** do Search kampaní ber primárne **Transactional + Commercial**. Informational KW vylúč ako negatíva (alebo použi len s RLSA remarketingom).

**Pozor pri službách a B2B:** model vie názov služby označiť ako informačný s vysokou
pravdepodobnosťou, hoci vo výsledkoch vyhľadávania sú poskytovatelia tejto služby. Skôr než slovo s nálepkou
informational vylúčiš z jadra kampane, over výsledky cez `serp_organic_live_advanced` (postup:
`operations/playbooks/negative-keyword-skill.md`, Krok 2b).

### Krok 5 — Konkurenčná analýza (keyword gap)

Dva pohľady, ktoré sa dopĺňajú:

1. **DataForSEO: na čo konkurent reálne rankuje.**
   **Nástroj:** `dataforseo_labs_google_keywords_for_site`
   ```
   target: "konkurent.sk", location_name: "Slovakia", language_code: sk, limit: 100
   filters: ["keyword_info.search_volume", ">", 50]
   order_by: ["keyword_info.search_volume,desc"]
   ```
   Pozor na `keyword_properties.is_another_language: true`: DataForSEO tak občas chybne označí aj slovenské slová (napr. slovo bez diakritiky ako taliančinu). Rozhoduj podľa textu, nie podľa tohto príznaku.
   **Nástroj:** `dataforseo_labs_google_competitors_domain` (target: doména klienta, `location_name`, `language_code`) nájde domény, ktoré súťažia o rovnaké slová. Často sú to iní konkurenti, než aké klient menuje.
2. **Keyword Planner: čo Google spája s webom konkurenta** (`ideas --site`, už v Kroku 1c).

Slová z bodu 1, ktoré v poole chýbajú, **over cez KP `metrics`** a zaraď ich. Hľadáš:
- slová, na ktorých konkurent rankuje organicky, ale klient na ne nemá platené kampane (príležitosť),
- slová s vysokým objemom u konkurenta, ktoré nie sú v seed liste klienta (medzera).

3. **Celý obraz po stránkach (e-shop, nástup na účet, plán Searchu): `/competitor-gap`.** Namiesto slov po jednom
   porovná **stránky** konkurentov (zhluk dopytu) so stránkami nášho webu, vyberie konkurentov tromi signálmi
   a rozdelí medzery pre Ads, SEO, sortiment a obsah. Pre Search z neho ber riadky „pridať slová (stránka
   existuje)“ — synonymá kategórií, ktoré predávame: slová do existujúcej skupiny, cieľ = `ads_landing`.
   Je platený (DataForSEO, zvyčajne jednotky dolárov): **navrhni ho s odhadom ceny z `plan` a spusti až po
   potvrdení**, podľa `operations/playbooks/competitor-gap-skill.md`.

### Prognóza rozpočtu z výsledku

Keď sa klient pýta, koľko stojí kampaň na tieto slová, alebo koľko treba na X konverzií, CSV z Krokov 1–2 vlož do
`scripts/search_forecast.py` (postup a výklad: router `google-ads-campaign-planner`, Krok 2).

### Krok 6 — Sezónnosť a trend (Keyword Planner)

Už ju máš v CSV z Krokov 1–2. Mesačné stĺpce `YYYY-MM` + `peak_month`, `low_month`, `yoy_change_pct` (posledné 3 mesiace vs. rovnaké 3 mesiace pred rokom, pri `--months` ≥ 15). Pri sezónnych témach spúšťaj s `--months 24`, na dlhodobý trend s `--months 48`.

**Čo hľadáš:**
- mesiace s najvyšším objemom → kedy navýšiť rozpočet,
- mesiace s poklesom → kedy znížiť rozpočet (pri Smart Biddingu s cieľom ponuky po slovách nemeníš; krátke výkyvy rieši sezónna úprava, `operations/playbooks/bidding-strategy-selector-skill.md`),
- medziročný trend → rastie záujem, alebo klesá?

Keyword Planner má posledný mesiac s oneskorením (~4–6 týždňov). Skript berie len mesiace, za ktoré Google reálne vrátil dáta.

### Krok 7 — Finálne filtrovanie a prioritizácia

Aplikuj v tomto poradí:

1. **Vylúč čisto informačný intent**: „čo je…“, „ako funguje“, „wikipedia“ → negatíva.
2. **Zoraď podľa: transakčný intent + objem + CPC (KP)**. Transakčné KW s rozumným objemom sú priorita.
3. **Označ high-competition KW**: `competition_index` > 70 alebo vysoké `top_bid_high`. Sú drahé, potrebujú výborný Quality Score a silnú landing page.
4. **Identifikuj long-tail gems**: nízky objem (30–200/mes.), nízka competition, ale vysoký intent → lacné konverzie.
5. **Brand slová** (aj podľa `concepts` typu BRAND) oddeľ do brand/competitor skupín.
6. **E-shop: verdikty stránok z Kroku 0.** Slová, ktorých cieľová stránka je „postaviť“, majú prednosť
   (poradie podľa rezervy); „hranica“ len so stropom ponuky na úrovni maxCPC; „opraviť“, „nekonvertuje“,
   „vynechať“ a „tenká“ do návrhu nedávaj (opraviť ide ako zadanie pre klienta). Kategória bez verdiktu
   („málo dát“) → „Na test“.

**Výsledné kategórie KW:**

| Kategória | Kritériá | Akcia |
|---|---|---|
| **Priority A** | Transakčný intent + objem 100+ + competition_index < 70 | BOFU ad group, priorita v rozpočte |
| **Priority B** | Commercial intent + objem 50+ | MOFU ad group, benefit texty |
| **Long-tail gems** | Transakčný + objem 30–200 + competition_index < 50 | Do skupiny svojej témy; typ zhody podľa Search skillu (frázovo, presne od 100 hľadaní alebo 2 konverzií, v účte s PMax jadrové slová presne). Vlastnú skupinu len pri 3+ slovách tej istej témy |
| **Na test** | „len odhad DFS“, KP bez dát | Phrase/exact v existujúcej ad group, vyhodnotiť po 4–6 týždňoch |
| **Brand KW** | Meno klienta alebo produktu | Separátna Brand kampaň |
| **Competitor KW** | Meno konkurenta | Vlastná kampaň na konkurenciu, len po hodnotení konkurenta (Search skill, „Kampaň na brand konkurentov“); inak negatíva podľa briefu |
| **Negatíva** | Informačný intent, irelevantné, bazár | Negative keyword list |

### Krok 8 — Zoskupenie do STAG ad groups

Finálny zoznam KW rozdeľ do ad groups podľa témy a intentu. Každá STAG ad group = 3–20 KW so spoločným zámerom. Ako prvý návrh tém použi `concepts` z Keyword Plannera, potom ich uprav podľa intentu.

**Pravidlo zoskupenia:** KW patria do rovnakej ad group, ak:
- riešia rovnaký problém alebo potrebu zákazníka,
- budú mať rovnaký reklamný text (message match),
- majú podobný intent a fázu lievika.

**Vzor výstupu zoskupenia:**
```
Kampaň: Klimatizácie SK — Non-Brand

Ad Group 1: [BOFU — Transakčné]
KW: "montáž klimatizácie bratislava" [phrase], "klimatizácie košice" [phrase],
    "montáž klimatizácie objednanie" [exact], "klimatizácia do bytu cena" [phrase]

Ad Group 2: [MOFU — Výber]
KW: "klimatizácia do spálne" [phrase], "tichá klimatizácia do bytu" [phrase],
    "klimatizácia s kúrením" [phrase]

Ad Group 3: [Competitor]
KW: "[konkurent] alternativa" [phrase], "[konkurent] klimatizácie" [exact]
    ⚠️ Konkurentov doplň z briefu klienta. Nikdy sem nedávaj iného
       nášho klienta — over v clients/ predtým, než KW navrhneš.

Negatívy (spoločné pre celú kampaň): bloky zo zoznamu
.claude/skills/google-ads-search-campaigns/negativa-sk-cz.md podľa typu klienta (tvary s diakritikou
aj bez, pády), plus čo klient podľa briefu nepredáva. "zadarmo", "práca", "lacné" len po kontrole
(časť „Na zváženie“). Pred nasadením: scripts/negative_conflicts.py --candidates.
```

### Krok 9 — Odovzdanie do Search skillu

Po dokončení keyword researchu predaj výstup do `google-ads-search-campaigns` skillu:

1. **Zoznam KW s metrikami** (objem, CPC, intent, match type, zdroj)
2. **Navrhnutá STAG štruktúra** (ad groups s KW)
3. **Zoznam negatív** (identifikovaných z listu, nie len zo Search Terms reportu)
4. **Prioritné ad groups** (kde začať, kde je najväčší potenciál)

Search skill použije tento výstup ako základ pre architektonický návrh kampane.

---

## 2. Quick lookup — len objem pre konkrétne KW

Rýchle overenie objemu bez celého workflow, zadarmo cez Keyword Planner:

```bash
source ~/.zshrc >/dev/null 2>&1; .venv/bin/python scripts/keyword_planner.py metrics --geo SK --lang sk \
  --keywords "montáž klimatizácie bratislava,klimatizácie košice"
```

Vráti objem, competition, CPC (EUR) a sezónnosť. DataForSEO na to nepoužívaj.

---

## 3. SK/CZ trh — špecifiká

- **Keyword Planner:** `--geo SK|CZ|HU`, `--lang sk|cs|hu|all`. **DataForSEO:** `location_name` „Slovakia“ / „Czechia“ / „Hungary“ + `language_code` sk/cs/hu (intent endpoint: SK → `cs`, HU nepodporuje).
- **Jazyk v Keyword Planneri = jazyk rozhrania používateľa, nie jazyk dopytu.** SK používatelia, ktorí hľadajú po česky, sú v `--geo SK --lang sk` započítaní, ak zadáš české slová. Preto **pri SK klientoch pridaj do seedov aj české varianty** („kloubní výživa“ popri „kĺbová výživa“), prípadne spusti `--lang all`.
- **Viac krajín v jednom behu** (`--geo SK,CZ`) dá **súčet** za krajiny. Na porovnanie trhov spusti každú krajinu zvlášť.
- **Diakritika:** Keyword Planner vracia varianty s diakritikou a bez nej oddelene, často s rôznym objemom. V kampani stačí jeden variant (Google matchuje oba), v tabuľke ich zoskup a objem sčítaj.
- **Objemy sú nižšie** ako DACH/EN trhy. KW s 50–200 hľadaniami/mesiac sú na SK trhu bežné a môžu byť profitabilné. Nefiltruj agresívne.
- **CPC:** Keyword Planner vracia CPC v mene účtu (EUR), bez prepočtu a bez DPH. DataForSEO vracia USD. Keďže CPC berieme z KP, prepočet netreba.

---

## 4. Výstup pre používateľa

Keď je keyword research hotový, doruč:

1. **Zhrnutie metodiky**: trh, jazyk, obdobie série, koľko KW z ktorého zdroja (KP / DFS→KP / len DFS), koľko prešlo filtrom, či bol DataForSEO dostupný (inak intent = odhad).
2. **Finálny zoznam KW s metrikami**: tabuľka KW, objem, CPC low–high (EUR), competition, intent, difficulty, navrhnutý match type, zdroj.
3. **STAG štruktúra**: strom ad groups s priradenými KW.
4. **Negatívny keyword list** pre celú kampaň.
5. **Top 3 príležitosti**: konkrétne KW alebo ad groups s najväčším potenciálom (nízka competition + dobrý intent + rozumný objem).
6. **Sezónnosť** (ak je relevantná): kedy navýšiť alebo znížiť rozpočet.
7. **Ďalší krok:** odovzdaj štruktúru do `google-ads-search-campaigns` skillu.
8. **Uloženie:** ulož ako `clients/[klient]/campaigns/[YYYY-MM]-kw-research-[tema].md` s hlavičkou (Skill, Stav, Zdroje dát, Poznámky). Kompletný CSV z Keyword Plannera ulož vedľa ako `[YYYY-MM]-kw-research-[tema].csv`, aby sa pri návrate nemuseli volania opakovať.

---

## 5. Časté chyby, ktorým sa vyhnúť

- **Objemy a CPC z DataForSEO**: platíš kreditmi za Google dáta, ktoré máš cez Keyword Planner zadarmo.
- **Posielanie surového poolu do DataForSEO**: intent a difficulty počítaj až na prefiltrovanom zozname.
- **Slovo „len z DataForSEO“ ako základ ad group**: bez potvrdenia v KP je to odhad, patrí do testu.
- **Len seed KW bez rozšírenia**: prehliadneš long-tail príležitosti s lacnými konverziami.
- **Ignorovanie intentu**: informačné KW v BOFU kampani znamenajú vysoké CPC a nulové konverzie.
- **Filtrovanie KW pod 100 objemu na SK trhu**: na malom trhu prídeš o reálne príležitosti.
- **Jeden seed KW pre celú kampaň**: STAG potrebuje viacero tém, inak všetky KW skončia v jednej ad group.
- **Nulová konkurenčná analýza**: budeš míňať na KW, kde ťa konkurent ľahko predbiduje.
- **Žiadne negatíva pred spustením**: prvý deň kampane premrháš rozpočet na irelevantné dopyty.
- **Research len v slovenčine**: prehliadneš KW, kde SK používatelia vyhľadávajú po česky.
- **Ignorovanie sezónnosti**: spustíš kampaň v najslabšom mesiaci a vyvodíš zlé závery o výkone.

# PPC Skills Hub — pracovný priestor pre Google Ads

## Základné pravidlá práce (platia pred všetkým ostatným)

1. **Najprv naše postupy, až potom vlastná znalosť.** Odpoveď, analýza aj návrh vychádzajú z príkazov, skillov
   a playbookov tohto repozitára, z briefu a logu klienta a z dát účtu. Pred odpoveďou zisti, ktorý postup tému
   pokrýva (zoznam v „Preferencie“, „Voľná otázka na účet“), prečítaj ho a drž sa ho, aj keď ho používateľ
   nespomenul.
2. **Vlastná znalosť len tam, kde postup chýba, a vždy označená.** Slúži na výklad výsledku a na témy, ktoré
   naše postupy nepokrývajú. Vtedy to jednou vetou povedz („toto je moje odporúčanie mimo našich postupov“)
   a nevydávaj to za štandard. Ak by si niečo navrhoval inak než playbook, platí playbook; rozpor oznám, sám
   ho nerozhoduj.
3. **Pri nejasnosti sa pýtaj, nehádaj.** Keď z požiadavky nie je jasný klient, rozsah, obdobie alebo to, na čo má
   výstup odpovedať, a nedá sa to zistiť z briefu, logu ani účtu, opýtaj sa skôr, než začneš (skill `zadanie`).
   Najviac 3–4 otázky naraz, s možnosťami. Na to, čo zistiť vieš, sa nepýtaj; pri jasnom príkaze pracuj.
4. **Čísla len z dát.** Metriku, prah ani benchmark si nedomýšľaj. Čo sa nedalo overiť, uveď ako neoverené.
5. **Claude navrhuje, človek schvaľuje.** Zmena v účte až po výslovnom súhlase s konkrétnym návrhom.

## Google Ads API

**Úroveň prístupu:** potrebný je Basic prístup ku Google Ads API, naviazaný na váš Google Cloud projekt. Prihlasovanie
ide cez OAuth klienta v tom istom projekte. Developer token Google 9. 9. 2026 ukončil: v kóde ho neposielaj.
**Prihlasovacie údaje:** uložené v premenných prostredia (`GOOGLE_ADS_CLIENT_ID`, `GOOGLE_ADS_CLIENT_SECRET`,
`GOOGLE_ADS_REFRESH_TOKEN`, `GOOGLE_ADS_CUSTOMER_ID`).
**MCC účet:** z premennej `GOOGLE_ADS_CUSTOMER_ID`.
**Ďalšie MCC:** keď token vidí viac MCC a klient pod hlavným nie je, prehľadaj `customer_client` v ostatných MCC
z `list_accessible_customers` a v dotazoch na jeho účet daj `login_customer_id` toho MCC (pri sledovanom účte pole
`login_customer_id` v `operations/daily-check-config.json`).

### Použitie v Pythone

```python
from google.ads.googleads.client import GoogleAdsClient
import os

client = GoogleAdsClient.load_from_dict({
    "client_id": os.environ["GOOGLE_ADS_CLIENT_ID"],
    "client_secret": os.environ["GOOGLE_ADS_CLIENT_SECRET"],
    "refresh_token": os.environ["GOOGLE_ADS_REFRESH_TOKEN"],
    "login_customer_id": os.environ["GOOGLE_ADS_CUSTOMER_ID"],  # MCC ID
    "use_proto_plus": True
})

ga_service = client.get_service("GoogleAdsService")
```

### Listovanie všetkých klientských účtov pod MCC

Hotový zoznam s menou a manažérskym účtom pre `login_customer_id`: `python3 scripts/account_list.py [--search text]`
(len číta; účet viditeľný cez viac manažérskych účtov uvedie raz). Čísla všetkých sledovaných účtov naraz (útrata
a konverzie za 7 a 30 dní oproti obdobiu pred tým, ROAS alebo cena za konverziu): `python3 scripts/account_kpi.py`.
Vlastný dotaz:

```python
# Zisti všetky účty pod MCC
customer_service = client.get_service("CustomerService")
accessible_customers = customer_service.list_accessible_customers()

# Alebo cez MCC hierarchiu
query = """
    SELECT customer_client.descriptive_name, customer_client.id,
           customer_client.currency_code, customer_client.time_zone,
           customer_client.status
    FROM customer_client
    WHERE customer_client.level = 1
      AND customer_client.status = 'ENABLED'
"""
response = ga_service.search(customer_id=os.environ["GOOGLE_ADS_CUSTOMER_ID"], query=query)
for row in response:
    print(f"{row.customer_client.descriptive_name}: {row.customer_client.id}")
```

### Dotazovanie konkrétneho klientskeho účtu

```python
# Pri dotazovaní klientskeho účtu použi jeho ID ako customer_id
# login_customer_id zostáva MCC
customer_id = "KLIENTSKE_ID"  # Bez pomlčiek

query = """
    SELECT campaign.id, campaign.name, metrics.impressions, metrics.clicks, metrics.cost_micros
    FROM campaign
    WHERE segments.date DURING LAST_30_DAYS
    ORDER BY metrics.impressions DESC
"""
response = ga_service.search(customer_id=customer_id, query=query)
```

### Bežné GAQL dotazy

```sql
-- Výkon kampane
SELECT campaign.name, metrics.impressions, metrics.clicks, metrics.cost_micros,
       metrics.conversions, metrics.conversions_value
FROM campaign
WHERE segments.date DURING LAST_30_DAYS

-- Report vyhľadávacích výrazov
SELECT search_term_view.search_term, metrics.impressions, metrics.clicks,
       metrics.cost_micros, metrics.conversions
FROM search_term_view
WHERE segments.date DURING LAST_30_DAYS

-- Výkon kľúčových slov
SELECT ad_group_criterion.keyword.text, ad_group_criterion.keyword.match_type,
       metrics.impressions, metrics.clicks, metrics.cost_micros, metrics.conversions
FROM keyword_view
WHERE segments.date DURING LAST_30_DAYS

-- Výkon reklamných textov
SELECT ad_group_ad.ad.responsive_search_ad.headlines,
       ad_group_ad.ad.responsive_search_ad.descriptions,
       metrics.impressions, metrics.clicks, metrics.conversions
FROM ad_group_ad
WHERE segments.date DURING LAST_30_DAYS

-- Quality Score
SELECT ad_group_criterion.keyword.text,
       ad_group_criterion.quality_info.quality_score,
       ad_group_criterion.quality_info.creative_quality_score,
       ad_group_criterion.quality_info.post_click_quality_score,
       ad_group_criterion.quality_info.search_predicted_ctr
FROM keyword_view
WHERE ad_group_criterion.quality_info.quality_score IS NOT NULL
```

### Pasce GAQL (overené na živom účte 7. 12. 2026, API v26)

Dotaz, ktorý API odmietne alebo ticho vráti niečo iné. Prejdi pred prvým behom nového dotazu:

- `DURING` pozná len `LAST_7_DAYS`, `LAST_14_DAYS`, `LAST_30_DAYS` a pomenované obdobia (`YESTERDAY`, `LAST_MONTH`,
  `THIS_MONTH`, `LAST_BUSINESS_WEEK`); `LAST_90_DAYS` neexistuje → `BETWEEN 'YYYY-MM-DD' AND 'YYYY-MM-DD'`.
- `WHERE` spája len `AND`, bez `OR` a zátvoriek → `IN (...)` alebo dva dotazy.
- `ORDER BY` len pole, ktoré je v `SELECT`.
- Segment vo `WHERE` musí byť aj v `SELECT` (výnimka: dátumové `segments.date`, `week`, `month`, `quarter`, `year`).
  `segments.week` a spol. v `SELECT` vyžadujú dátumový filter.
- Pole nadradeného zdroja vo `WHERE` niektoré zdroje vyžadujú aj v `SELECT` (`campaign.status` pri `campaign_asset`;
  pri `ad_group` prejde bez neho). Pri chybe ho pridaj do `SELECT`.
- Video metriky: `metrics.video_views` už neexistuje → `metrics.video_trueview_views` (rovnako miera a cena zhliadnutia).
- `segments.conversion_action_name` nejde s `metrics.cost_micros` → dva dotazy (náklady bez segmentu, konverzie s ním).
- Metriky nie sú na `ad_group_criterion` → `keyword_view`.
- `click_view` len jeden deň na dotaz; `change_event` vyžaduje `LIMIT` (najviac 10 000) a okno v posledných 30 dňoch.
- `shopping_product` s filtrom `shopping_product.campaign = '…'` vráti celý katalóg, nie len cielené produkty.
  Či produkt v kampani beží, hovorí `status` a `issues` riadku (`not_eligible_excluded_product_listing_group`,
  `not_eligible_ad_group_paused`; v rozsahu účtu `not_eligible_in_any_campaign`). Overené 8. 12. 2026.
- `LIKE` nerozlišuje veľkosť písmen, `=`, `IN` a `REGEXP_MATCH` áno (v regulárnom výraze `(?i)` na začiatku).
  Pozor pri filtroch brandu podľa názvu kampane.

### Pozor: `campaign.status = 'ENABLED'` nestačí

Filter `campaign.status = 'ENABLED'` prepúšťa aj **arm-kampane ukončených experimentov** — tie majú
`status = ENABLED`, ale `serving_status = ENDED`, neserverujú a v UI ich nevidno. V prehľadoch účtu potom
vyzerajú ako „zabudnuté kampane s 0 € spendom", čo nie sú.

Pre zoznam reálnych kampaní vždy pridaj `campaign.experiment_type = 'BASE'`:

```sql
SELECT campaign.name, campaign.status, campaign.serving_status, campaign.experiment_type
FROM campaign
WHERE campaign.status = 'ENABLED'
  AND campaign.experiment_type = 'BASE'
```

Poznámka: `campaign.start_date` / `campaign.end_date` nie sú v aktuálnej verzii API dostupné cez
`FROM campaign` — dátumy experimentov ťahaj z `FROM experiment`.

### Pozor: `field_mask` pri update na hodnotu `False` / `0` / prázdnu

`protobuf_helpers.field_mask(None, op.update._pb)` do masky **nezaradí polia s predvolenou hodnotou**
(`False`, `0`, `""`). Update ako `primary_for_goal = False` potom prejde „úspešne", ale nič nezmení. Pri takých zmenách pridaj pole do masky ručne:
`op.update_mask.paths.append("primary_for_goal")`. Po každom zápise over výsledok spätným čítaním.
Nový zápisový skript píš cez `scripts/ads_write.py`: `run.update()` dáva do masky presne zadané polia a výsledok overí sám.

### Pozor: `change_status` nie je história zmien

`change_status` (90 dní) hlási aj **systémové aktualizácie** zdroja bez zmeny sumy či cieľa: rozpočet má v
`change_status` „zmenu", no `change_event` nič neukáže. Zdroj pravdy o zmenách: `change_event` (30 dní, s autorom
a poľom), archív `operations/change-archive/` (zmeny kampaní a rozpočtov, viď „Archív zmien kampaní a rozpočtov“),
UI história zmien (~2 roky) a `clients/<klient>/log.md`. `change_status` používaj len ako upozornenie na ručné overenie.

### Obnova tokenu

Ak OAuth token vyprší, spusti:
```bash
python3 scripts/get_google_refresh_token.py
```
Potom aktualizuj GOOGLE_ADS_REFRESH_TOKEN v `~/.zshrc`.

## Google Merchant Center (Merchant API v1)

Čítanie feedu, zamietnutí a reportov Merchant Center cez **Merchant API v1** (Content API for Shopping sa ruší, v1beta je vypnutá od 02/2026, nepoužívať). Len čítanie.

- Nástroj: `python3 scripts/merchant_api.py account|issues|report <MC_ID> ["<query>"]`
- Service account vášho Cloud projektu, kľúč `~/.claude/credentials/merchant-service-account.json`
- Nový klient: v MC → Nastavenia → Ľudia a prístup → pridať service account s rolami **„Prístup len na čítanie" + „Výkonnosť a štatistiky"**. Rolu „API developer" UI neponúka, nie je potrebná.
- Cloud projekt treba raz zaregistrovať k jednému Merchant Center (`developerRegistration:registerGcp`). **Táto jedna registrácia stačí aj pre ostatné MC** (samostatné aj agentúrne podúčty), nový klient = len pridať service account.
- Pri zamietnutiach sleduj stav pre **SHOPPING_ADS** (`issues` označí ⛔). Schválenie „len pre Display“ znamená, že v Shoppingu produkt nebeží.
- Pod jedným feed labelom môže byť viac dátových zdrojov (dve aplikácie e-shopu, iný trh). Produkty páruj podľa
  `dataSource`, nie len podľa feed labelu a ID (inak sa ceny zdroja pre iný trh pripíšu nesprávnemu feedu).
- Reports: `price_competitiveness_product_view`, `price_insights_product_view`, `best_sellers_product_cluster_view`, `best_sellers_brand_view`, `product_performance_view`. Cenové benchmarky sa párujú cez **GTIN**, bez GTIN produkt riadok nemá. Market-insight tabuľky majú vlastnú spôsobilosť v MC. Dáta feedu majú oneskorenie.

## Údaje o klientovi, rozpočet a meranie

- **Údaje o klientovi** (klient, cieľ, cieľovka, kontakty, dátumy, ID účtov) sú v `clients/<klient>/brief.md`.
  Čo v briefe chýba, sa opýtaj a zapíš tam.
- **Rozpočet** je v `brief.md` v sekcii `Budget`, s dátumom a s tým, od koho číslo je. Pred prácou s rozpočtom alebo
  čerpaním ju prečítaj. Odsúhlasenú zmenu rozpočtu zapíš do briefu a do `log.md`. Keď rozpočet v briefe nie je,
  neodhaduj ho z účtu a opýtaj sa používateľa.
- **Napojenia GA4 a Merchant Center** sú voliteľné a majú vlastné prihlásenie (GA4 cez gcloud ADC, Merchant Center
  cez service account). ID patria k účtu v `operations/daily-check-config.json`: `ga4_property` a `merchant_id`.
  Stav po klientoch ukáže `/pripojenie` (`scripts/connection_check.py`); keď napojenie chýba, príkaz pokračuje bez
  neho a vo výstupe to uvedie. Voliteľný register `operations/clients.yaml` (GA4, Merchant Center a GTM po klientoch;
  vzor `operations/clients.example.yaml`) je záloha pre ID, ktoré v konfigurácii nie sú. Bez neho všetko funguje.
- **GTM a GA4:** keď z Google Ads práce vyplynie úloha v GTM alebo GA4 (napr. nastavenie konverzných tagov),
  **nerob ju tu** — priprav zadanie do `clients/<klient>/reports/YYYY-MM-DD_zadanie-<tema>.md`. Čítanie GTM kvôli
  diagnostike Ads (či tagy existujú, sedia labely) je v poriadku.
- **GA4 z tohto priečinka:** cez GA4 Data API s gcloud ADC (`gcloud auth application-default print-access-token`,
  hlavička `x-goog-user-project` s číslom vášho Cloud projektu z premennej `GOOGLE_CLOUD_QUOTA_PROJECT`), v skriptoch
  `ga4_report` z `scripts/landing_page_priority.py`. Len čítanie.

## Štruktúra pracovného priestoru

```
ppc-skills-hub/
├── CLAUDE.md              ← Si tu
├── .claude/
│   ├── commands/          ← Operatívne PPC slash-commandy (audit, weekly-check…)
│   └── skills/            ← Skilly na tvorbu kampaní (router + špecializované)
├── clients/               ← Klientské priečinky (jeden priečinok = jeden účet/trh)
│   ├── klimaservis/       ← príklad (vymyslený lead gen klient; v inštalácii je len ukážkový svetloshop a _TEMPLATE)
│   │   ├── brief.md       ← stabilný profil klienta (client-brief skill)
│   │   ├── log.md         ← denník zistení/rozhodnutí (operatívne commandy, append-only)
│   │   ├── campaigns/     ← návrhy kampaní (kampanové skilly)
│   │   ├── ads/           ← RSA texty (rsa-copywriting skill)
│   │   ├── creatives/     ← obrázky/videá/bannery dodané klientom (image, GDN, Demand Gen, PMax, Video)
│   │   ├── brand/         ← brand manuál pre bannery (brand.json, logá, písma, karta, sady bannerov)
│   │   ├── inputs/        ← podklady od klienta (externé reporty, exporty, e-maily, zápisy)
│   │   └── reports/       ← audity, weekly checky, analýzy (operatívne commandy)
│   ├── svetloshop/  svetloshop_hu/  svetloshop_cz/   ← príklad: jeden klient, viac trhov = viac priečinkov
│   └── _TEMPLATE/         ← kostra priečinka nového klienta
├── references/            ← Znalostná báza: taxonómia cielenia + destiláty taktík
│   ├── targeting/         ← Google Ads taxonómia cielenia (CSV s Category ID)
│   └── *-tactics.md       ← Destiláty pokročilých taktík per kanál
├── operations/            ← Backing operatívnych commandov (dátové priečinky a terminy.csv vzniknú až prvým behom skriptov)
│   ├── playbooks/         ← Playbooky operatívnych commandov (audit, weekly-check…)
│   ├── lead-review/       ← šablóna evidencie dopytov pre command lead-review
│   ├── change-archive/    ← archív zmien kampaní a rozpočtov (CSV po klientoch, plní sa denne)
│   ├── feed-fixes/        ← stav ⛔ príčin z /feed-audit po MC (produkty, podiel na klikoch) na overenie opravy, verzované
│   ├── api-zapisy/        ← log našich zápisov cez scripts/ads_write.py (CSV po klientoch, pred → po, verzované)
│   ├── cakajuce-zmeny/    ← fronta navrhnutých zmien na schválenie (scripts/pending_changes.py; pracovný stav, neverzionuje sa)
│   ├── ceny/              ← história cien produktov: naša cena a benchmark trhu (CSV po klientoch, denne, verzované)
│   ├── keyword-monitor/   ← mesačné snapshoty Keyword Plannera po klientoch (hľadanosť, cena za klik, konkurencia)
│   ├── rsa-review/        ← skupiny posolstva nadpisov RSA po klientoch (CSV, podklad commandu rsa-review)
│   ├── shopping-ab-test/  ← návrhy A/B testov titulkov a obrázkov po klientoch (rozdelenie produktov, verzované)
│   ├── bannery/           ← vzor sady bannerov pre scripts/banner_maker.py
│   ├── auction-insights/  ← história exportov Štatistík aukcií po klientoch (API ich nemá; scripts/auction_insights.py, verzované)
│   ├── competitor-gap/    ← behy /competitor-gap po klientoch a dátumoch (verzované okrem surových slov keywords_*.csv)
│   ├── market-expansion/  ← projekty /market-expansion (seedy s prekladmi, krajiny, kalibrácia, rebríček; bez keywords_*.csv)
│   ├── incrementality/    ← VO VÝVOJI: odhady a plány testov inkrementality po klientoch (interné, nie pre klienta)
│   ├── daily-check/       ← výstupy dennej kontroly (latest.md, dni, manual/, feed-stav.json; neverzionujú sa)
│   ├── launchd/           ← spúšťač dennej kontroly, archívu zmien, histórie cien a monitora slov (plist + wrapper)
│   ├── git-hooks/         ← pre-commit kontrola tajomstiev (zapnúť: git config core.hooksPath operations/git-hooks)
│   ├── terminy.csv        ← termíny rozbehnutých vecí po klientoch (scripts/terminy.py, verzované)
│   ├── *-config.json      ← konfigurácie: daily-check (účty a prahy), keyword-monitor, product-bucketing, incrementality
│   ├── custom-monitors.json ← vlastné monitory dennej kontroly (/vlastny-monitor)
│   └── frameworks/        ← core-ppc-reasoning.md (zdieľaná metodika, načítaná commandmi)
├── google-ads-scripts/    ← Google Ads skripty (JS)
├── scripts/               ← Python nástroje (opakovane používané)
└── tests/                 ← regresné testy výpočtov v skriptoch (bez API): `.venv/bin/python -m unittest discover -s tests`
```

**Dva druhy nástrojov:**
- **Operatíva** (`.claude/commands/`) — analýza a optimalizácia *bežiacich* účtov cez Google Ads API: `ppc-audit`, `weekly-check`, `feed-audit` (Merchant Center feed × Shopping výkon, zamietnutia podľa stratených klikov s dňom prepadu, produkty bez zobrazenia s dôvodom podľa Google Ads (mimo všetkých kampaní, pozastavená skupina, skutočné zombie), vzorka stránok zamietnutých produktov (HTTP, robots.txt, cena oproti feedu) a overenie opravy `--verify`, platené dopyty oproti slovám v titulkoch, s `--titles` chýbajúce hľadané slová po produktoch s hľadanosťou ako podklad pre nové titulky, konverzačné atribúty pre AI Mode), `negative-keywords`, `bidding-strategy-selector`, `pmax-asset-group-analyzer` (skupiny podkladov, kanály so Shoppingom a dynamickým remarketingom zvlášť, engaged-view konverzie, pokrytie a zobrazovanie podkladov, signály, lokalita a automatizácia podkladov, vylúčenie značky a výsledok bez brandu oproti cieľu, ten istý produkt vo viacerých kampaniach; skript `scripts/pmax_review.py`), `product-bucketing` (delenie produktov do PLATINUM/GOLD/SILVER/BRONZE so spätným testom; s maržou po kategóriách alebo produktoch aj alternatíva podľa marže v eurách, `margins_file` v konfigurácii; denná údržba labelov skriptom `google-ads-scripts/product-bucketing-monitor.js`), `keyword-monitor` (mesačný obraz trhu z Keyword Plannera: trend a sezóna tém, nové a zmiznuté slová, skoky ceny za klik, čo sa hľadá a nie je v účte; skript `scripts/keyword_monitor.py`), `lead-review` (kvalita dopytov lead-gen klientov: evidencia dopytov klienta × náklady kampaní, skript `scripts/lead_review.py`, šablóna v `operations/lead-review/`), `search-structure` (odkiaľ prichádza dopyt z vyhľadávania: náklady a konverzie podľa zdroja – presná, frázová a voľná zhoda, AI Max, Shopping, PMax –, koncentrácia dopytov a prekryv Search × Shopping × PMax; skript `scripts/search_structure.py`, `--all` porovná všetky sledované účty), `rsa-review` (vyhodnotenie nadpisov a popisov RSA: čo Google zobrazuje, ktoré texty sa líšia od zvyšku reklamy, skupiny posolstva, piny a zadanie pre nové texty; skript `scripts/rsa_review.py`, skupiny posolstva nadpisov v `operations/rsa-review/<klient>.csv` — klientovi bez súboru ich pri najbližšej práci na jeho textoch zaraď podľa playbooku `operations/playbooks/rsa-review-skill.md` a oznám to používateľovi v zhrnutí), `shopping-ab-test` (A/B test titulkov alebo obrázkov produktov v Shoppingu a PMax: rozdelenie produktov na test a kontrolu, A/A tabuľka citlivosti pred spustením, vyhodnotenie s intervalom a kontrolou, či sa titulky zmenili len v teste; skript `scripts/shopping_ab_test.py`, návrhy testov v `operations/shopping-ab-test/<klient>/`, zmena titulkov cez doplnkový feed v Google Sheets), `ai-max` (**VO VÝVOJI**: AI Max for Search pre každého klienta: stav a automatické prepnutie Googlom, pripravenosť vrátane sezóny, zapínanie po funkciách, zdroj dopytu, nové a už pokryté dopyty, vývoj po týždňoch, konkurenti, partneri, kombinácie dopyt + text + stránka; skript `scripts/ai_max_review.py`, playbook `operations/playbooks/ai-max-skill.md`), `experiment-readout` (vyhodnotenie experimentu Google Ads: čo sa v ramenách líšilo, významnosť z polí Google Ads API, objem spolu s efektivitou, kontroly a verdikt; playbook `operations/playbooks/experiment-readout-skill.md`), `mesacny-komentar` (komentár k mesačnému reportu klienta za Google Ads: výsledok oproti cieľu alebo priemeru troch mesiacov, zloženie konverzií, zmeny z archívu, ďalšie kroky, pri kampaniach na dosah zásah za účet bez duplicít a frekvencia, pri PMax témy dopytov, brand a kandidát na viac rozpočtu; voliteľne štvrťročné hodnotenie; skript `scripts/monthly_report.py`, výstup do `clients/<klient>/reports/`; z komentára a čísel aj stránka HTML pre klienta s viacerými pohľadmi na ten istý mesiac (Google Ads, GA4, e-shop alebo evidencia dopytov), `scripts/report_page.py`, výstup `clients/<klient>/reports/mesacny/`, zverejniť len na pokyn), `competitor-gap` (medzery oproti konkurencii: stránky konkurentov s dopytom, ktoré náš web nemá, rozdelené pre Ads, SEO, sortiment a obsah; skript `scripts/competitor_gap.py plan | fetch | report`, platený beh DataForSEO len po potvrdení, posúdenie nespárovaných stránok Claude, dáta v `operations/competitor-gap/<klient>/<dátum>/`), `market-expansion` (expanzia e-shopu na nové trhy: rebríček krajín podľa dopytu, CPC, cien konkurencie a simulovaného ROAS so spätným testom na trhoch, kde klient predáva; skript `scripts/market_expansion.py check | seeds | keywords | calibrate | prices | score`, preklady seedov Claude, SERP platený len po potvrdení, dáta v `operations/market-expansion/<projekt>/`), `incrementality` (**VO VÝVOJI**: koľko predaja by bez kampane
nevzniklo, odhadom bez vypínania kampaní – potrebný IF (bod zvratu ÷ ROAS v Ads) a orientačné scenáre,
prirodzené experimenty z dní, keď kampane stáli (súhrn len z epizód overených v logu), brand oproti organike
v Search Console; konfigurácia `operations/incrementality-config.json`; skript
`scripts/incrementality.py estimate`, plný test s vypnutím len na požiadanie `plan`; stav a otvorené otázky
v `operations/playbooks/incrementality-skill.md`, výstupy len pre používateľa v `operations/incrementality/<klient>/`), `auction-insights` (Štatistiky aukcií z exportov z rozhrania, API ich nemá: kto je s nami v aukcii, aký je silný, kto pribudol
a kto zosilnel oproti predchádzajúcemu obdobiu, slepé miesta a čo z nálezu plynie; skript `scripts/auction_insights.py`,
história v `operations/auction-insights/<klient>.csv`, playbook `operations/playbooks/auction-insights-skill.md`), `display-video-review` (Display, YouTube a Demand Gen: umiestnenia s nákladmi na vylúčenie od 3× ceny za
konverziu a omylom kliknuté, zoznamy vylúčení, ktoré nikde neplatia, reklamy a publiká Displayu, miera zhliadnutia
a štvrtiny videa po formátoch, partneri videa, kanály, podklady, automatika podkladov po reklamách a únava kreatívy Demand Gen (deň, od ktorého je CTR
reklamy trvalo pod vrcholom), Search s obsahovou sieťou; skript
`scripts/display_video_review.py`), `audience-review` (publiká a demografia za 90 dní: policy brána z briefu,
pozorovanie oproti cieleniu v Searchi, e-shop bez remarketingu v pozorovaní, remarketingové zoznamy (veľkosť,
plnenie, signály PMax), Customer Match (zhoda, vek nahratia z názvu), vek a pohlavie s Poissonovým testom oproti
vlastnej kampani a vylúčené skupiny oproti zvyšku účtu; skript `scripts/audience_review.py`), `vlastny-monitor` (vlastná kontrola dennej kontroly zadaná vetou: záznam v `operations/custom-monitors.json`, skúšobný beh so spätným testom, zapnutie po súhlase; skript `scripts/custom_monitors.py`), `pripojenie` (skúška napojení Google Ads, GA4, Merchant Center a Sheetu zmien po sledovaných účtoch s radou, čo chýba a ako to doplniť; skript `scripts/connection_check.py`), `koniec-dna` (čo z dnešnej práce nie je zapísané: medzery zo súborov aj z iných session cez `scripts/day_context.py` a rozhodnutia z rozhovoru, očíslované na výber; ponúkni ho, keď používateľ končí prácu), `denna-kontrola` (denná kontrola na požiadanie na akomkoľvek počítači, aj Windows: beh, výklad nálezov a termínov; keď automatika neprebehla, príčina z logu spúšťača a dobehnutie zameškaných dní; verzované archívy len na `automation_host`), `ad-copy`, `export-pdf`.
- **Tvorba kampaní** (`.claude/skills/`) — návrh *nových* kampaní a stratégie (viď sekcia „Skilly na tvorbu kampaní").

## Klientské profily

Každý klient (resp. účet/trh) má **vlastný priečinok** `clients/<nazov_klienta>/` s týmto obsahom:
- `brief.md` — **stabilný** profil klienta podľa šablóny skillu `client-brief`: discovery (segment, trh, budget, konverzie, konkurenti, USP, tracking, publikum, landing pages) + trvalé pravidlá/výnimky + aktuálna štruktúra kampaní. Mení sa zriedka, prepisuje sa na mieste. Spravuje ho `client-brief` skill.
- `log.md` — **append-only denník**: história dôležitých rozhodnutí + poznámky z weekly checkov/auditov. Priebežne ho plnia operatívne commandy (pridávajú navrch, brief nechávajú na pokoji).
- `campaigns/` — návrhy kampaní z kampanových skillov (`[YYYY-MM]-[kanal]-[tema].md`).
- `ads/` — schválené RSA texty z `rsa-copywriting` skillu.
- `creatives/` — obrázkové/video assety dodané klientom (fotky, bannery, video súbory) pre kanály, ktoré ich vyžadujú (image extensions, GDN, Demand Gen, PMax, Video). Delené do podpriečinkov podľa kanála: `search-image/`, `gdn/`, `demand-gen/`, `pmax/`, `video/`. Súbory ukladá používateľ (nie skill); Claude ich odtiaľ nahráva do účtu cez `AssetService`/`AssetGroupAssetService` v Google Ads API.
- `brand/` — brand manuál pre bannery z fotiek klienta: `brand.json` (farby, písma, tvar, logá, pravidlá „vždy / nikdy“), súbory loga a písem, `brand-karta.html` na odsúhlasenie klientom a `sady/` (zadania sád bannerov). Verzuje sa. Zakladá ho command `/bannery` (`scripts/brand_manual.py`); značka s hotovým manuálom v inom nástroji ho len prevezme a platí zdroj. Klient s viacerými trhmi má jeden manuál v priečinku hlavného trhu.
- `inputs/` — **vstupné podklady**: exporty z účtu (CSV), exporty kľúčových slov, podklady k feedu, reporty od predchádzajúcej agentúry, zmluvy, rozpočty, mediaplány, zápisy z callov, screenshoty. Súbory ukladá používateľ; Claude ich len číta, nič tam negeneruje (výstupy idú do `reports/`). Pomenovanie: `YYYY-MM[-DD]_zdroj-tema.ext` (napr. `2026-08_meta-export.csv`). Export Štatistík aukcií: `YYYY-MM-DD_auction-insights-<rozsah>.csv` (`shopping`, `search`…); do verzovanej histórie ho načíta `scripts/auction_insights.py`. Export histórie zmien z rozhrania: `YYYY-MM-DD_change-history.csv` (číta `scripts/change_history.py`). Pri súhrnných reportoch, auditoch a pri nástupe na účet prejdi `inputs/` ako kontext.
- `reports/` — audity, weekly checky a analýzy z operatívnych commandov (`YYYY-MM-DD_klient_typ.md`).

Pomenovanie priečinkov: lowercase bez diakritiky, pomlčka vo viacslovných názvoch. Klient s viacerými trhmi/účtami = viac priečinkov s príponou trhu (`svetloshop/`, `svetloshop_hu/`, `svetloshop_cz/`).

**Pomenovanie súborov v `creatives/`:** lowercase, bez diakritiky, s prefixom pomeru strán, aby sa dal typ assetu rozoznať zo súborového systému bez nutnosti obrázok otvárať: `landscape-*` (1,91:1), `square-*` (1:1), `logo-*` (1:1 alebo 4:1), `portrait-*` (9:16, hlavne Demand Gen). Príklad: `landscape-obyvacka-luster-zavesny.jpg`. Ak súbor prefix nemá, over pomer strán priamo (napr. cez Pillow/exiftool) pred nahratím do účtu.

**Pred akoukoľvek prácou s účtom (weekly check, audit, optimalizácia) vždy najprv prečítaj `clients/<klient>/brief.md`** — ak existuje (kontext, trvalé pravidlá, výnimky negatív). Po skončení práce zapíš kľúčové zistenia a rozhodnutia do `clients/<klient>/log.md` (navrch — najnovšie hore). Ak sa zmenila štruktúra kampaní alebo trvalé pravidlá, aktualizuj na mieste `brief.md`.

## Defaults pre slovenský a český trh

Tieto pravidlá platia pre všetky PPC skilly a kampane, pokiaľ kontext explicitne nehovorí inak:

### Consent Mode v2 a tracking
- Pred spustením akejkoľvek konverznej kampane **vždy over**, že klient má implementovaný Google Consent Mode v2 (vrátane `wait_for_update` parametra) a Enhanced Conversions.
- Pri Wix, Shopify a podobných platformách over implementáciu cez Tag Assistant — default cookie bannery väčšinou nestačia.
- Bez Consent Mode v2 kampane na SK/EÚ trhu nebudú mať dosť dát pre smart bidding optimalizáciu.

### Objemy dát a smart bidding
- SK trh má výrazne menšie objemy ako DACH alebo EN trhy.
- **Prah pre smart bidding** (štandard nástroja, konverzie za 30 dní na kampaň alebo portfólio): **tCPA od 30,
  tROAS od 50** (preferovaných 50+, resp. 100+). Pri novej kampani rozhoduje očakávaný objem, pri bežiacej nameraný.
  Pod prahom bez cieľa: Search a Shopping pod 15 konverzií Manual CPC, pri nízkom rozpočte (pod 500 klikov mesačne)
  Max. kliknutia so stropom CPC, od 15 pri spoľahlivom meraní Max. konverzie/hodnota bez cieľa;
  PMax a Demand Gen na Max. konverzie/hodnotu bez cieľa; nazbieraj 4–6 týždňov dát. Detail a výnimky:
  `operations/playbooks/bidding-strategy-selector-skill.md`. Prah sa mení len tam a v konštantách skriptov, ostatné
  texty naň odkazujú v tvare „30 (tCPA) / 50 (tROAS)“.
- Pri Lead Gen klientoch je Offline Conversion Tracking (prepojenie s CRM) takmer vždy nutnosť — bez neho algoritmus optimalizuje na objem, nie kvalitu leadov.

### Kľúčové slová a jazykové špecifiká
- V Custom Segments a Search kampaniach zadávaj kľúčové slová **v slovenčine aj v češtine** — veľa SK používateľov vyhľadáva v CZ jazyku.
- Diakritiku v kľúčových slovách kampane používaj normálne (Google matchuje s aj bez diakritiky). Diakritiku nepoužívaj len v naming convention (názvy kampaní, UTM).

### Feed nástroje
- **Úpravy feedu robíme cez doplnkový feed v Google Sheets** (titulky, brand, identifier_exists, popisy, custom labels),
  Mergado len vtedy, keď Sheets technicky nestačí (pravidlo nad celým feedom, ktoré sa musí meniť s každým novým
  produktom); Mergado je platené. Sheet priprav rovno, nepýtaj sa, či Mergado. Prázdna bunka
  zachová hodnotu z primárneho feedu, takže jeden hárok môže niesť viac atribútov. Pred pridaním doplnkového zdroja
  treba v MC zapnúť Settings → Add-ons → Advanced data source management (v pokynoch na pripojenie vždy ako prvý krok);
  zdroj pripája človek, service account má len čítanie. Nový Google Sheet má locale `sk_SK`: vo vzorcoch bodkočiarka,
  prvý hárok „Hárok1“. Detail: skill `google-ads-standard-shopping-campaigns`, „Doplnkový feed v Google Sheets“.
- **Mergado** je na SK/CZ trhu najrozšírenejší feed nástroj; klient ho môže mať ako zdroj primárneho feedu.

## Skilly na tvorbu kampaní

Hierarchia skillov v `.claude/skills/` na návrh nových Google Ads kampaní. Pri tvorbe kampaní:

1. **Vždy najprv over klientský brief** — existuje `clients/[klient]/brief.md`? Ak áno, načítaj ho ako kontext. Ak nie, spusti `client-brief` skill pred akýmkoľvek PPC workflow.
2. **Potom použi router** `google-ads-campaign-planner` — ten rozhodne, ktorý špecializovaný skill(y) použiť (Video, GDN, Demand Gen, Shopping, Search, PMax), prípadne ich skombinuje pri full-funnel požiadavkách.
3. **Špecializované skilly** navrhujú štruktúru kampaní podľa delegácie z routera:
   - `client-brief` — zber a uloženie klientského kontextu (`clients/[klient]/brief.md`)
   - `google-ads-search-campaigns` — Search kampane; na bežiacom účte pred návrhom `scripts/launch_check.py` (staré kampane
     na službu, prekryv, pripravenosť, očakávané CPC a kliky za deň); „koľko dať / koľko stojí X konverzií“ pred
     spustením → `scripts/search_forecast.py` nad CSV z `keyword_planner.py` (router, Krok 2)
   - `google-ads-performance-max-campaigns` — Performance Max
   - `google-ads-standard-shopping-campaigns` — Standard Shopping, feed, Query Sculpting
   - `google-ads-gdn-campaigns` — Display/GDN, RDA, bannery
   - `google-ads-demand-gen-campaigns` — Demand Gen (YouTube + Discover + Gmail)
   - `google-ads-video-campaigns` — YouTube, Shorts, video formáty
   - `google-ads-keyword-research` — KW research: Keyword Planner cez API (`scripts/keyword_planner.py`, zadarmo — objemy, CPC, sezónnosť) + DataForSEO MCP (kredity — intent, konkurenti, long-tail); volá sa pred Search skillom alebo samostatne. Na e-shope s mnohými kategóriami Krok 0 povie, ktoré vstupné stránky unesú platený klik (`scripts/landing_page_priority.py`: GA4 × CPC × cieľ ROAS; volá ho aj Search skill; nový e-shop bez nákupov v GA4 režimom `--new-shop`, potrebná miera konverzie po kategóriách z feedu a Keyword Plannera)
   - `google-ads-rsa-copywriting` — RSA reklamné texty (volá sa zo Search skillu alebo priamo); pred odovzdaním
     ich skontroluje `scripts/rsa_lint.py` (znaky, čísla a tvrdenia oproti briefu a landing page, piny, zásady Googlu)
   - `google-ads-search-assets` — assety k Search reklamám: odkazy na podstránky, popisky, štruktúrované úryvky, názov a logo firmy, obrázky, telefonát; stav v účte aj nefunkčné cieľové stránky ukáže `scripts/asset_coverage.py`, v časti Kvalita assetov aj assety po koncovom dátume alebo s neaktuálnym textom, odkaz na tú istú stránku ako reklama, assety vytvorené Googlom s výkonom a užšiu sadu popiskov či úryvkov, ktorá skrýva väčšiu (volá sa zo Search a RSA skillu alebo priamo)
   - command `/bannery` — obrázky pre PMax a Demand Gen z fotiek klienta, keď klient bannery nedodá: brand manuál
     (`scripts/brand_manual.py`: farby a písma z webu alebo prevzatie hotového manuálu, logá, brand karta) a skladač
     (`scripts/banner_maker.py`: orez do rozmerov Googlu, pruh, nálepka alebo logo, kontrola bezpečnej zóny,
     čitateľnosti, tlačidiel a čísel oproti briefu). Obrázky neskladá generatívny model a nič sa neplatí; texty
     v obrázku idú najprv na schválenie. Playbook `operations/playbooks/bannery-skill.md`
   - `google-ads-targeting-library` — taxonómia cielenia s Category ID (volá sa z GDN, Video, Demand Gen, PMax)
   - `zadanie` — spresnenie nejasnej požiadavky na audit, analýzu alebo kontrolu a široká otázka bez smeru (viď „Preferencie“)
4. **Naming konvenciu** (`google-ads-naming-conventions`) generuj **ako posledný krok** — až keď je štruktúra kampaní hotová.
5. **Plán rozbehu** (`operations/playbooks/rozbeh-kampane-skill.md`) uzatvára každý návrh: brány po spustení podľa
   dát s náhradným dátumom, po kampaniach (overenie po 2 dňoch, prvý týždeň, prechod na cieľ pri 30 / 50 konverziách,
   inak vyhodnotenie po 6 týždňoch, koniec rozbehu). Termíny do `operations/terminy.csv` až pri skutočnom spustení.
   Prevzatý účet s históriou: `ppc-audit-skill.md`, krok 0b.
6. **Nový alebo prázdny účet** (`operations/playbooks/novy-ucet-skill.md`): pred prvou kampaňou základ účtu v poradí
   meranie → nastavenia účtu → zoznamy a publiká → prvé kampane, a tabuľka, čím nahradiť vstupy, ktoré skilly inak
   berú z histórie. Kampaň sa nezakladá, kým účet nemeria konverziu.

**References — znalostná báza (`references/`):**
- **Povaha taktík:** obsah `references/` (destiláty taktík) sú **odporúčania a jedna z možností, nie striktné ani jediné správne postupy.** Sú to skúsenosti z praxe, často z väčších trhov než SK/CZ. Ber ich ako vstup do rozhodnutia, nie ako pravidlo — vždy zváž kontext klienta (objemy dát, cieľ, rozpočet, trh) a v prípade rozporu s ním daj prednosť kontextu. Klientovi ich prezentuj ako možnosť, nie ako „best practice, ktorý treba dodržať".
- **Destilát (`references/*-tactics.md`):** pokročilé taktiky pripravené na použitie. Každý kampanový skill odkazuje na svoj súbor; načítaj ho keď treba ísť nad rámec základného skillu.
- **Cross-channel destilát (`references/bidding-tactics.md`):** taktiky k Smart Biddingu naprieč kanálmi (Search, Shopping, PMax, Demand Gen). Načítaj vždy, keď riešiš voľbu alebo nastavenie bidding stratégie — vrátane commandov `bidding-strategy-selector`, `ppc-audit`, `weekly-check`.
- **Operatívny destilát (`references/operations-tactics.md`):** monitorovacie cykly a prahy, hygiena a ochranné nastavenia účtu, audit zmien (`change_event`) a štruktúra klientského reportu. Načítaj z operatívnych commandov (`ppc-audit`, `weekly-check`, `negative-keywords`) — teda vždy, keď ide o rytmus práce na bežiacom účte, nie o návrh novej kampane.
- **Novinky API (`references/google-ads-api-updates.md`):** čo nové vieme cez Google Ads API a čo sa rozbije. Načítaj pred písaním
  nového API skriptu, pri chybe na neznámom poli/enumu a pri aktualizácii knižnice `google-ads`.
- **Dáta klientov a bezpečnosť (`references/ai-data-bezpecnost-tactics.md`):** cez akého spracovateľa idú klientske
  dáta pri práci s Claude Code, MCP a skriptmi, osobné údaje a tajomstvá. Načítaj pri práci s osobnými údajmi
  (Customer Match, CRM, evidencia dopytov s kontaktmi, GA4 s identifikátormi), keď klient žiada DPA alebo spracovanie
  v EÚ, a pri zakladaní klientskeho priečinka.

**Výstupné cesty pri tvorbe kampaní:** návrhy kampaní ukladaj do `clients/[klient]/campaigns/[YYYY-MM]-[kanal]-[tema].md`, schválené RSA do `clients/[klient]/ads/...`. Operatívne reporty (audit, weekly-check…) idú do `clients/[klient]/reports/` (viď nižšie).

**Mantinely pri tvorbe kampaní:**
- Nenavrhuj kampane bez znalosti cieľa, publika a rozpočtu — opýtaj sa najprv.
- Nenavrhuj rovnakú stratégiu pre e-commerce a Lead Gen — sú to fundamentálne odlišné vetvy (e-com = feed + Shopping; Lead Gen = Search + Demand Gen + CRM).
- Neodporúčaj PMax ako jediné riešenie — vždy zvážiť doplnenie Standard Shopping alebo Search pre kontrolu a transparentnosť.
- Pri výstupe pre klienta vysvetli technické pojmy, uveď kontext, realistický timeline (fáza učenia) a KPI s benchmarkom. Pri video/display/Demand Gen vždy vysvetli View-through / Engaged-view konverzie — inak klient nerozumie, prečo kampaň „nepredáva" v last-click modeli.

## Preferencie

- Pri písaní Google Ads skriptov vždy uvádzaj hlavičkový komentárový blok s účelom skriptu, inštrukciami na nastavenie a changelogom
  a dodrž pravidlá v `google-ads-scripts/README.md` (náhľad pri zmenách, GAQL, zápis do Sheetu naraz, strážca času,
  e-mail pri chybe; limity overené v dokumentácii Googlu).
- **Platené služby (Firecrawl, DataForSEO) v skriptoch len po potvrdení používateľom.** Skript ich sám nespúšťa,
  ani keď sú kľúče v prostredí; zapínajú sa výslovnou voľbou (napr. `--firecrawl`, `--dataforseo N`). Bez nej
  skript povie, čo by priniesli a koľko by stáli, a Claude to predloží ako odporúčaný krok. Prístupy
  (`FIRECRAWL_API_KEY`, `DATAFORSEO_LOGIN`, `DATAFORSEO_PASSWORD` v `~/.zshrc`) sú voliteľné: bez nich sa pokračuje
  bezplatnou časťou a vo výstupe sa uvedie, čo zostalo neoverené.
- **DataForSEO cez MCP — výnimka pre malé dávky**. V keyword researchi (skill
  `google-ads-keyword-research`, Kroky 2 a 4: long-tail, príbuzné slová, intent, difficulty) môže Claude volať
  DataForSEO MCP bez potvrdenia, kým odhad za celý research nepresiahne **0,10 $**. Odhad zráta pred prvým volaním
  a vo výstupe uvedie počet volaní a minutú sumu. Nad 0,10 $, pri SERP po desiatkach dopytov a mimo keyword researchu
  platí pravidlo vyššie (návrh s cenou, spustenie až po súhlase). Bez MCP DataForSEO sa pokračuje fallbackom
  zo skillu. Firecrawl výnimku nemá.
- Na API volania používaj Python s knižnicou google-ads (gRPC). REST API pre mnohé operácie vracia chyby 501.
- **Skripty bežia v `.venv`**. `python3` v PATH môže byť iný Python so starými balíkmi
  (so starou knižnicou `google-ads` skripty spadnú). Poistka
  `scripts/venv_guard.py` skript spustený iným Pythonom spustí znova cez `.venv` a upozorní na nesúlad s
  `requirements.txt`. **Nový spúšťaný skript v `scripts/` má ako prvý import `import venv_guard`** (za
  `from __future__`); test `tests/test_venv_guard.py` to kontroluje.
- **Balíky:** `requirements.txt` = priame závislosti (čo skripty importujú samy), `requirements.lock` = celý strom
  presných verzií, inštaluje sa z neho. Nový import tretej strany alebo zmena verzie: uprav `requirements.txt`,
  `.venv/bin/pip install -r requirements.txt`, testy, `.venv/bin/python scripts/lock_requirements.py`, commitni oba
  (pre-commit hook pri ich zmene spustí `--check`).
- Píš prehľadný, komentovaný, produkčne pripravený kód.
- **Výpočty nad riadkami API** (7. 12. 2026): pomery (CPA, ROAS, CTR, miera konverzie) rátaj zo súčtov, nie priemerom
  pomerov z riadkov; útrata s 0 konverziami je „bez konverzie“, nie cena 0. Nový skript, ktorý delí dáta segmentom
  (zariadenie, hodina, sieť, konverzná akcia), overí súčet delených riadkov oproti nedelenému dotazu a rozdiel vypíše.
- Po úprave výpočtu alebo pravidla v skripte spusti testy (`.venv/bin/python -m unittest discover -s tests`). Pri oprave
  chyby pridaj do `tests/` modelový prípad, ktorý ju zachytí; testy bežia bez API a bez zápisov.
- Pri auditovaní vždy poskytuj konkrétne akčné odporúčania, nie generické rady.
- **Voľná otázka na účet sa riadi našimi postupmi, nie všeobecnou znalosťou**. Keď otázku na
  bežiaci účet pokrýva niektorý príkaz operatívy, pred odpoveďou si prečítaj jeho playbook v `operations/playbooks/`,
  `operations/frameworks/core-ppc-reasoning.md` a destilát kanála v `references/` a postupuj podľa nich, aj keď používateľ
  príkaz nespustil. Napríklad: rozpočet alebo cieľ → `bidding-strategy-selector-skill.md`,
  `references/bidding-tactics.md` a `scripts/budget_advisor.py`; rast účtu z X na Y mesačne → ten istý playbook,
  sekcia „Plán rastu“, a `budget_advisor.py --growth-to`; čerpanie mesiaca → `weekly-check-skill.md`, krok 3,
  a `scripts/budget_pacing.py`; oplatili sa peniaze navyše, kedy prestali niesť (hraničný ROAS po mesiacoch) → ten
  istý playbook, „Plán rastu“, a `budget_advisor.py --months-only`; čo s účtom robil predchodca, zhoršili zmeny cieľa
  výkon, brzdil rozpočet (prevzatý účet, audit pred nástupom) → `ppc-audit-skill.md`, krok 0b, a
  `scripts/change_history.py` nad exportom histórie zmien z rozhrania (bez exportu si ho vypýtaj); ako išiel týždeň po kampaniach a ktorá konverzná akcia prestala alebo začala
  počítať → `weekly-check-skill.md`, krok 1, a `scripts/weekly_compare.py`; prečo klesol ROAS alebo stúpla cena za konverziu (CPC, miera konverzie, alebo
  hodnota objednávky?) → `weekly-check-skill.md`, krok 1, a `scripts/performance_drivers.py` (e-shopu s históriou
  cien povie aj, či sa pohla naša cena, alebo trh; detail `scripts/price_history.py report`); prečo klesli alebo
  stúpli kliky (dopyt, podiel zobrazení cez rozpočet či hodnotenie, alebo CTR?) → `weekly-check-skill.md`, krok 1,
  a `scripts/performance_drivers.py --clicks`; kedy sa metrika zlomila
  a čo tomu predchádzalo („čo sa stalo 5. 11.“, „od kedy klesajú konverzie“, „kto čo zmenil“) →
  `scripts/shift_suspects.py` (deň zlomu po kampaniach a podozrivé zmeny zo všetkých zdrojov, s `--gtm` aj verzie GTM;
  výklad `weekly-check-skill.md`, krok 1); sme drahší než konkrétny
  konkurent → `scripts/page_prices.py compare`; strop CPC →
  `budget_advisor.py`, časť 1c; zdražel brand alebo klesol z vrchu stránky → `weekly-check-skill.md`, krok 1, a `scripts/brand_watch.py`; odporúčania Googlu a skóre optimalizácie → `weekly-check-skill.md`, krok 4a, a `scripts/recommendations_review.py` (rozpočet len kampani, ktorá plní cieľ a stráca aspoň 20 % pre rozpočet; navrhované slová s príznakom duplicity a konfliktu s negatívom; čo odporúčania a automatické používanie už zmenili); reklama sa nezobrazuje alebo kampaň nemíňa (nesmie do aukcie, prehráva v nej, alebo je dopyt vyčerpaný?) → `weekly-check-skill.md`, krok 1, sekcia „Reklama sa nezobrazuje alebo kampaň nemíňa“; je v účte niečo rozbité (blokované kampane a skupiny, zamietnutia, nefunkčné cieľové stránky, negatíva blokujúce vlastné slová, to isté slovo vo viacerých kampaniach, nastavenia polohy a sietí, texty reklám s minulým rokom alebo sezónou mimo obdobia) → `ppc-audit-skill.md`, krok 8, a `scripts/account_diagnostics.py`; podozrenie na podvodné alebo neplatné kliky → `ppc-audit-skill.md`, 8.15, a `scripts/invalid_clicks.py` (neplatné kliky po kampaniach a dni so skokom; Google ich neúčtuje); kto je s nami v aukcii, kto pribudol alebo zosilnel → `auction-insights-skill.md` a `scripts/auction_insights.py` (z exportov Štatistík aukcií v `inputs/`, API ich nemá; bez exportu si ho vypýtaj); výpadok merania, vylúčenie dát alebo sezónna úprava pred akciou →
  `bidding-strategy-selector-skill.md`, sekcia „Vylúčenia dát a sezónne úpravy“, a `scripts/bidding_events.py`; príprava na Black Friday alebo výpredaj, čo sa stalo na minulej akcii a návrat po nej → `operations/playbooks/akcia-skill.md`, `bidding_events.py retro` a `scripts/promo_readiness.py`; čo zľava spraví s maržou a kam až smie klesnúť cieľ („klient chce dať 25 % zľavu“) → `akcia-skill.md`, krok 0, a `promo_readiness.py --discount`; odpoveď na otázku klienta e-mailom → `references/operations-tactics.md`, „Odpoveď na otázku klienta“; ťahá akcia dnes, ako ide predaj dnes oproti bežnému dňu → `promo_readiness.py --phase den` (časť 2, GA4 s oneskorením 3–4 h); kampaň prečerpáva (útrata nad plán, ROAS nad cieľom) alebo prečo zvýšenie cieľa nezaberá → `bidding-strategy-selector-skill.md`, sekcia „Kampaň prečerpáva mimo akcie“; kampaň má kliky, ale nepredáva, čo sa deje na webe po kliku (lievik, mobil, vstupné stránky) → `ppc-audit-skill.md` krok 6, „Kampaň pohľadom GA4“, a `scripts/ga4_campaign.py`; pomohlo zlacnenie, čo spravilo zdraženie produktu → `feed-audit-skill.md`, „Zmeny cien a predaj“, a `scripts/price_impact.py`; ktoré kategórie e-shopu medziročne rastú, zmizli alebo prepadli a čo v minulých rokoch prišlo v ďalšom mesiaci → `keyword-monitor-skill.md`, „Kategórie medziročne“, a `scripts/category_yoy.py`; trh a čo účtu chýba → `keyword-monitor-skill.md`; čo nám chýba oproti konkurencii
  (stránky, sortiment, synonymá kategórií) → `competitor-gap-skill.md` (platené, len po potvrdení); do ktorej
  krajiny expandovať → `market-expansion-skill.md` (SERP platený, len po potvrdení);
  PMax oproti Searchu a typy zhody → `search-structure-skill.md`; prináša brand (kampaň) naozaj predaj, alebo si
  ho len pripisuje → `incrementality-skill.md` (vo vývoji, povedz to); texty reklám → `rsa-review-skill.md`; titulky
  produktov → `shopping-ab-test-skill.md`; ktoré slová doplniť do titulkov ktorých produktov → `feed-audit-skill.md`,
  sekcia D, a `scripts/feed_audit.py --titles`; výsledok experimentu Google Ads → `experiment-readout-skill.md`; AI Max (zapnúť, v akej podobe, oplatilo sa) → `ai-max-skill.md` a `scripts/ai_max_review.py` (vo vývoji, povedz to); ktorý dopyt predáva ktorý produkt v Shoppingu a PMax →
  `scripts/shopping_query_product.py`; dopyty a vylučujúce slová → `negative-keyword-skill.md`; umiestnenia, video, kanály a únava kreatívy
  Display, YouTube a Demand Gen → `display-video-review-skill.md` a `scripts/display_video_review.py`; publiká,
  remarketingové zoznamy, Customer Match a vek či pohlavie → `audience-review-skill.md` a `scripts/audience_review.py`; Quality Score
  a landing pages (aj mobil oproti počítaču) a prečo sa slovo nezobrazuje (stav slov podľa Googlu, časť 7) → `ppc-audit-skill.md` krok 6 a `scripts/quality_score.py`
  (časť 5a: čo sa dá o top cieľových stránkach overiť z HTML – slovo v title a H1, čísla z nadpisov, formulár, telefón –
  bez skóre, `scripts/page_checks.py`); kedy a ako pustiť voľnú zhodu → `search-structure-skill.md`, „Pripravenosť na
  voľnú zhodu“ s postupom nasadenia a pravidlom návratu; aký rozdiel experiment zachytí →
  `bidding-strategy-selector-skill.md`, „Experiment Google Ads, alebo zmena celej kampane?“; ktoré kategórie e-shopu dať do Searchu
  → skill `google-ads-keyword-research` Krok 0 a `scripts/landing_page_priority.py`. Pri návrhu
  nových kampaní platia skilly v `.claude/skills/`. Vlastnú znalosť použi na výklad a tam, kde naše postupy odpoveď
  nemajú; vo výstupe vtedy jednou vetou povedz, že ide o tvoje odporúčanie mimo našich postupov. Pri rozpore
  s vlastnou znalosťou má prednosť playbook a brief klienta (destiláty v `references/` sú možnosti, viď „Povaha
  taktík“).
- **Nejasné zadanie najprv spresni:** keď niekto žiada audit, analýzu alebo kontrolu a z požiadavky
  nie je jasné, čoho sa má týkať alebo na čo má odpovedať, postupuj podľa skillu `zadanie` (`.claude/skills/zadanie/`),
  aj bez príkazu `/zadanie`: zisti, čo sa dá, z briefu, logu a účtu, polož najviac 3–4 otázky s možnosťami a zlož
  zadanie s odporúčaným príkazom. Pri príkaze s klientom a pri jasnej otázke na účet sa nepýtaj a pracuj; keď chýba
  len klient, opýtaj sa len naň. **Široká otázka bez smeru** („ako zlepšiť výkonnosť kampaní?“, „čo mám robiť
  s účtom?“) nedostane všeobecné rady ani otázky o rozsahu: po výbere klienta urob rýchly prehľad účtu a ponúkni
  najviac tri smery podložené číslami s príkazom, ktorý ich rozoberie (ten istý skill, „Široká otázka bez smeru“).
  Nový používateľ nemusí poznať návod ani príkazy; na „čo vieš“ a „ako začať“ odpovedz krátko podľa toho istého skillu.
- Pri voľnej práci na účte (diagnostika, otázka na výkon, „pozri sa na účet“) na konci zváž, či niektorý z príkazov
  operatívy odpovie lepšie alebo úplnejšie, a ak áno, odporuč ho jednou vetou s dôvodom z dát. Riaď sa tabuľkou
  v `operations/playbooks/ppc-audit-skill.md`, krok 10. Najviac dva príkazy, nie tie, ktoré klient mal nedávno
  (`clients/<klient>/reports/`, log). Sám ich nespúšťaj, ak o to používateľ nepožiadal.
- V analýze odkazuj na konkrétne dáta (názvy kampaní, text kľúčových slov, skutočné metriky).
- **V reportingu „brand“, nie „značka“**: brand, brandová kampaň, brandové vyhľadávania,
  vylúčenie brandu, brand konkurenta. Klienti na Slovensku sú na tento pojem zvyknutí. Platí pre reporty, komentáre
  a texty pre klienta. Interné playbooky a skripty „značku“ používajú ďalej a neprepisujú sa; pri preberaní ich
  výstupu do klientskeho textu ju nahraď.
- **Reporty a texty pre klienta bez nástrojov**: nespomínaj Claude, API (napr. „Google Ads API“),
  MCP ani iné interné nástroje; zdroj dát je „reklamný účet Google Ads“ (pri reporte za viac kanálov „reklamné účty“). Tón pozitívny, ale nič nezamlčať:
  odchýlku (oneskorenie, prečerpanie, slabšia kreatíva) uveď ako riadenú úpravu a čo sme s ňou urobili („Čo sme
  upravili“, „Kde vidíme priestor na zlepšenie“, nie „Čo nefungovalo“), bez sebaobviňujúcich slov („omylom“,
  „nerovnomerne“, „privysoká“). Pred odovzdaním text na to skontroluj, aj skriptom `scripts/client_text_check.py`
  (čísla oproti výstupu skriptu a reportu, slová podľa týchto pravidiel; postup v playbooku `mesacny-komentar`,
  „Kontrola pred odovzdaním“). Interných súborov (log, brief) sa to netýka.
- **Štandardy pri každej práci na klientovi** (aj pri voľnej otázke, jednom príkaze, prehľade či podklade na meeting):
  pred záverečným zhrnutím over a chýbajúce navrhni v tom istom zhrnutí: naming kampaní so stratégiou a UTM vrátane
  `{product_id}` pri e-shopoch (`utm_setup.py` náhľad) → na schválenie; Sheet zmien (`_sheety.json`) a témy monitora
  slov → založiť bez pýtania a oznámiť (Sheet len keď je v session konektor Google Drive, inak o založenie požiadaj
  používateľa; výnimky v ich sekciách); či stratégia sedí s playbookom biddingu („Štart bez
  dát“; bežiacu kampaň len kvôli nemu neprepínaj); skupiny posolstva RSA len pri práci na textoch.
- **Nástroje pre všetkých klientov, aj budúcich**: výstupy a vlastné pravidlá píš všeobecne
  (e-shop aj lead gen, malý aj veľký účet, sledovaný aj nový, `--customer-id`). Klientov ber ako príklad, nie ako
  kritérium návrhu.
- **UTM štandard pre všetkých klientov:** účtový Final URL Suffix + custom parameter `{_campaign}` na každej kampani (detail: skill `google-ads-naming-conventions` sekcia 3). Nástroj `scripts/utm_setup.py`: náhľad bez `--apply`. **Po vytvorení alebo premenovaní kampane vždy spusti `--sync-only --apply`.**
  Názov kampane obsahuje stratégiu s cieľom (`shop_conv_troas450_sk_ziarovky`), do UTM ide bez nej.
  Suffix s `utm_term={keyword}{product_id}` je štandard (v GA4 má potom typicky 80–90 % relácií Shoppingu ID produktu, zvyšok `(not set)` nie je chyba makra); e-shopu so starším suffixom ho navrhni.
  **Pri zmene stratégie alebo cieľa kampaň premenuj** (súčasť zmeny, ktorú používateľ schvaľuje); nesúlad hlási denná kontrola ako `NAME_STRATEGY`.
- Pred vykonaním akejkoľvek zmeny v účte (pozastavenie, úprava rozpočtu, zmena biddingu) vždy najprv zobraziť návrh a počkať na potvrdenie. Claude navrhuje, používateľ schvaľuje.
- **Zápisové skripty stav na `scripts/ads_write.py`**. Náhľad cez `validate_only` je predvolený,
  zapisuje sa až s `--apply`. Maska obsahuje presne zadané polia. Pred zápisom sa prečíta pôvodný stav, po zápise sa
  overí a riadok pribudne do `operations/api-zapisy/<klient>.csv` (verzovaný, commitni ho s prácou). Poistka zastaví
  odstránenie (predvolene pozastav), novú kampaň bez PAUSED, rozpočet aj cieľ tROAS/tCPA o viac ako 20 %
  a zmenu toho, na čo optimalizuje Smart Bidding (konverzné akcie a ciele, iná stratégia, zrušenie cieľa).
  Zastaví aj zápis do účtu, ktorý nie je v `daily-check-config.json` pri tom istom kľúči klienta: prihlásenie
  dosiahne všetky účty pod manažérskym účtom; nový účet pridaj do konfigurácie alebo povoľ cez `allow_account`.
  `allow_remove`, `allow_large`, `allow_bidding_change` a `allow_account` zapni len pre zmenu, ktorú používateľ schválil; v skripte ostanú ako
  záznam.
- **Fronta čakajúcich zmien** (`scripts/pending_changes.py`): zmenu bežnej operatívy, ktorú
  navrhuješ (denný rozpočet kampane, cieľ tROAS alebo tCPA do 20 %, pozastavenie alebo zapnutie kampane, skupiny,
  slova či reklamy, vylučujúce slovo na kampani, skupine alebo v zdieľanom zozname), vlož do fronty klienta
  príkazom `add` s dôvodom z dát (`--why`) a zdrojom (`--source`, napr. report), a v zhrnutí povedz, čo vo fronte
  čaká. Do účtu sa tým nič nezapíše. Schválenie je výslovný pokyn používateľa v rozhovore; vtedy sprav `preview`
  a `upload --apply` s kľúčom náhľadu. Pri zapnutí reklamy, skupiny alebo kampane `add` aj `preview` otvoria cieľové
  stránky toho, čo začne bežať, a prečítajú texty reklám: nefunkčnú alebo presmerovanú stránku a text s minulým rokom
  uvedú ako upozornenie (zmenu nezastaví; povedz ho používateľovi pri návrhu). Zamietnutý návrh zapíš príkazom `reject` s dôvodom; ostáva vo fronte
  (`list --all`) a neopakuj ho. Poistky playbookov platia pred návrhom (90-dňová poistka pri vylučujúcich slovách,
  kroky a prahy pri rozpočte a cieli); skript stráži len to, čo sa nedá nahrať. Mimo fronty ostáva všetko ostatné
  (stratégia, štart alebo zrušenie cieľa, portfólio, konverzné akcie, nová kampaň, texty, assety, odstraňovanie):
  návrh v rozhovore a po schválení zápisový skript cez `ads_write.py`. Fronta je pracovný stav a neverzionuje sa;
  nahraté zmeny sú v `operations/api-zapisy/`.
- **Pravidlá z briefu pri zmene** (`scripts/brief_rules.py`): `pending_changes.py add` aj náhľad každého
  zápisu cez `ads_write.py` vypíšu pravidlá z briefu, ktorých sa zmena týka. Zmenu nezastavia; pri návrhu povedz, či je
  s niektorým v rozpore, a rozpor nechaj rozhodnúť používateľa. Porovnávajú sa slová, nie význam, takže prázdny výpis čítanie
  briefu nenahrádza. **Dočasné pravidlo zapisuj s platnosťou „(platí do 30. 11. 2026)“**; prepadnuté pravidlá
  a nevyplnené polia vypíše `python3 scripts/brief_rules.py [--client <klient>]` (weekly check, krok 0d).
- **Nová kampaň cez API vzniká pozastavená.** Poradie: kampaň `PAUSED` → skupiny, reklamy, strom produktov,
  negatíva a zoznamy → overenie spätným čítaním oproti plánu (`scripts/build_verify.py`: nastavenia, slová so zhodou,
  celé texty reklám, negatíva, assety; pozastavená skupina, slovo alebo reklama je nezhoda aj bez stavu v pláne) → zapnutie ako posledný krok toho istého behu (schválenie návrhu
  zahŕňa aj zapnutie). Keď beh spadne skôr, kampaň ostane vypnutá a nebeží polovičatá (bez stromu či negatív).
  Detail: `operations/playbooks/rozbeh-kampane-skill.md`, brána B0.

## Práca v tíme

- **Kto schvaľuje:** „používateľ“ v pravidlách tohto súboru, playbookov a skillov je človek, ktorý s nástrojom práve
  pracuje a schvaľuje zmeny. Claude navrhuje, používateľ schvaľuje.
- **Tímové pravidlá patria do repozitára** (tento súbor, playbooky, skilly), nie do pamäte Clauda: tú má každý svoju
  a Claude iného člena tímu ju nevidí. Keď používateľ povie pravidlo, ktoré má platiť pre všetkých, zapíš ho sem alebo
  do playbooku. Do pamäte patrí len osobné.
- **Osobné nastavenie** dennej kontroly (adresát e-mailov, vlastné e-maily) je v `operations/daily-check-local.json`
  mimo gitu (vzor `daily-check-local.example.json`). Tímový zoznam `our_emails` je v `daily-check-config.json`.
- **Automatické behy** (launchd: denná kontrola, archív zmien, ceny, monitor slov) idú len na počítači
  `automation_host` z `daily-check-config.json`, inde spúšťač skončí bez behu. Verzované archívy by inak zapisovali
  dva počítače naraz.
- **Kópia člena tímu** (`navod-tim.md`): keď má repozitár vzdialený zdroj `upstream`, je to kópia od správcu tímu.
  Na „stiahni aktualizácie nástroja“ spusti `git pull --no-rebase upstream main`, pri zmene `requirements.lock` aj
  `.venv/bin/pip install -r requirements.lock`, a `git push` do `origin`. Pri konflikte v `clients/`,
  `operations/*-config.json` a `operations/custom-monitors.json` ponechaj verziu používateľa a z novej prevezmi len
  nové polia; konflikt ukáž používateľovi a riešenie nechaj schváliť. Pravidlá, playbooky, skilly a skripty v kópii
  neupravuj (aktualizácie by potom kolidovali); návrh zmeny priprav pre správcu ako text.
- **Windows:** kde príkaz, playbook alebo skill píše `source ~/.zshrc` alebo `.venv/bin/python`, na Windows sa
  `source` vynecháva (premenné sú v používateľských premenných prostredia) a Python je `.venv/Scripts/python.exe`;
  pred skriptmi `export PYTHONUTF8=1`. Automatika (launchd) je len pre macOS, na Windows ju nahrádza
  `/denna-kontrola`.
- **Kópia bez automatického počítača** (`automation_host` prázdny alebo `Nazov-pocitaca`): archív zmien, históriu
  cien a monitor slov spúšťa `/denna-kontrola` po kontrole, lebo ich nikto iný nezapisuje.
- **Pred prácou `git pull`**; konflikt v CSV záznamoch (`api-zapisy/`, `terminy.csv`) = ponechať riadky oboch.
  Komunikácia s používateľom po slovensky.

## Verzionovanie a záloha

Pracovný priestor veď ako git repozitár so zálohou na **súkromnom** vzdialenom repozitári.

- **Na konci práce, ktorá zmenila súbory v repozitári, sprav commit a `git push`**, raz na konci celej úlohy, nie po
  každom schválenom medzikroku. Týka sa to skillov, commandov, playbookov, `references/`, skriptov aj klientských
  briefov, logov a reportov. Commit message píš po slovensky, stručne a vecne (čo a prečo).
- **Nikdy necommituj tajomstvá.** Prihlasovacie údaje patria do premenných prostredia (`~/.zshrc`), kľúče do
  `~/.claude/credentials/`. Pred prvým commitom nového skriptu over, že v ňom nie je natvrdo zapísaný token,
  client secret ani kľúč. Poistkou je hook `operations/git-hooks/pre-commit` (`scripts/secret_scan.py`): zastaví
  commit s tvarom tajomstva, s hodnotou tajnej premennej z `~/.zshrc` alebo so súborom typu `.env`, `*.pem`,
  `*service-account*.json`. Na každom počítači ho zapni raz: `git config core.hooksPath operations/git-hooks`.
  Pri falošnom náleze daj na riadok komentár `secret-scan: ignore`, `--no-verify` použi len výnimočne.
- **Repozitár musí zostať súkromný** — obsahuje klientské briefy, logy a reporty s obchodnými údajmi.
- **`clients/*/inputs/` a `clients/*/creatives/` sa neverzionujú** (veľké binárne podklady od klientov a kreatíva).
  Zostávajú len lokálne. V gite je z nich len `.gitkeep`.
- Nepúšťaj `git push --force` ani prepisovanie histórie bez výslovného pokynu.
- **Codex kópia (voliteľné):** `python3 scripts/sync_codex.py` vygeneruje z `CLAUDE.md` a `.claude/skills/` súbory
  `AGENTS.md` a `.agents/skills/` (kontrola: `--check`). Codex kópiu needituj ručne.

## Denná kontrola účtov (automatická)

Každý deň o 9:00 beží lokálne cez launchd `scripts/daily_check.py` a kontroluje sledované účty:
prepady a skoky útraty (porovnanie s rovnakým dňom v týždni; prepad z mesačného stropu rozpočtu 30,4 × denný
hlási ako INFO `MONTH_CAP`), nulovú útratu, podpis rozbitého merania
(`CONV_DROP`), nečerpané rozpočty, kampane brzdené rozpočtom (od 20 % stratených zobrazení za 7 dní, ten istý prah
ako `budget_advisor.py`), zmeny v účtoch od klienta či automatiky
a výpadok produktov z Merchant Center (`FEED_DROP`: počet produktov, ktoré môžu bežať
v Shoppingu/PMax, oproti mediánu 7 dní; snímky v `operations/daily-check/feed-stav.json`, lebo API históriu nemá)
a automatické prepnutie kampane Googlom na AI Max alebo voľnú zhodu (`GOOGLE_MIGRATION`)
a posun v meraní (`CONV_SHIFT`: podiel jednej z dvoch akcií, ktoré merajú to isté, napr. tag v Ads
a nákup z GA4, sa trvalo posunul; CUSUM v `scripts/stat_models.py`, bez e-mailu; účty bez druhého merania sa nekontrolujú).
Dvojicu potvrdenú používateľom zapíš do poľa `conv_shift_pair` účtu; bez nej skript páruje len akcie s rovnakou kategóriou
a nález hlási ako podozrenie (jedna akcia môže byť podmnožinou druhej, napr. noví zákazníci).
`CONV_DROP` je KRITICKÉ s e-mailom len mimo náhody: Poissonov test počtu konverzií oproti očakávaniu
z predchádzajúcich 4 týždňov pri dnešnej útrate, prah `conv_drop_p_critical` 0,05; inak STREDNÉ (dovtedy bolo „4 → 1“
kritické, hoci to z očakávaných 4 vyjde náhodou asi v 9 % týždňov).
Nadpočítanie (`CONV_SPIKE`): konverzie vysoko nad mediánom dňa v týždni bez nárastu klikov, bez e-mailu.
Nula pri bežnej návštevnosti (`GA4_ZERO`, `scripts/ga4_events.py`): kľúčová udalosť GA4 (nákup, formulár; nie
kliknutia) je presne nula, hoci sa čakalo aspoň 7; najkratšie okno z 1 až 7 dní, celý web, VYSOKÉ bez e-mailu. Len účty
s `ga4_property`. Spätný test: `ga4_events.py --client <klient> --backtest 90`.
Zamietnutý produkt s klikmi (`PRODUCT_DISAPPROVED`): nové zamietnutie produktu, ktorý mal za 30 dní
kliky v Shoppingu/PMax, aj pod prahom `FEED_DROP`; podiel klikov od 10 % VYSOKÉ, od 1 % alebo 20 € STREDNÉ, s radou,
čo opraviť prvé, a pri chybe stránky HTTP stav najviac 3 stránok; trvajúce pripomenie 3., 7., 14. a 30. deň.
Útrata bez konverzií (`SPEND_NO_CONV`): bežiaca kampaň za 14 dní minula aspoň 3× priemernú cenu
za konverziu účtu (30 dní) a aspoň 20 € bez jedinej konverzie, od 5× VYSOKÉ, bez e-mailu; účet pod 5 konverziami
za 30 dní a kampane na dosah sa nekontrolujú. Prahy `thresholds.spend_no_conv_*` v konfigurácii.
**Vlastné monitory** (`MONITOR <id>`): kontroly zadané vetou cez `/vlastny-monitor`, uložené ako záznam
v `operations/custom-monitors.json` (zdroj GAQL, okno, podmienky, závažnosť, účty), nie v kóde. Denná kontrola
vyhodnotí zapnuté (`enabled: true`); zapína sa až po skúšobnom behu (`scripts/custom_monitors.py test <id> --backtest 30`)
a súhlase používateľa. Len Google Ads, súčtové metriky; monitor, ktorý zlyhá, je INFO `MONITOR_ERROR` a kontrolu nezastaví.
robots.txt (`ROBOTS_BLOCK`): pravidlá zakazujú Googlebot alebo AdsBot-Google (KRITICKÉ) či
Storebot-Google na stránkach zo Shoppingu (VYSOKÉ) niektorú z 10 najklikanejších cieľových stránok; typicky blok
AI robotov cez `User-agent: *`. Pravidlá Googlu v `scripts/robots_txt.py`.
Rozpočet účtu: `ACCOUNT_BUDGET`, keď limit rozpočtu účtu vystačí na menej než 7 dní (pod 3 dni
KRITICKÉ), je minutý alebo rozpočet do 7 dní končí bez nadväzujúceho.
Zmena merania: `CONV_DROP`, ktorý zmizne bez akcií, čo sa dnes do Konverzií nepočítajú (sekundárne,
skryté), hlási skript ako STREDNÉ `MEASUREMENT_CHANGE` bez e-mailu. `CONV_SETTINGS` ukáže zmenu nastavenia
konverzných akcií oproti včerajšej snímke (`operations/daily-check/konverzie-stav.json`), lebo `change_event` ju
nevracia a autora nepozná. Typický prípad: po prepnutí akcie na sekundárnu príde niekoľko dní KRITICKÝ `CONV_DROP`.
Upload offline konverzií (`OFFLINE_UPLOAD`): import klikov z CRM alebo serverové meranie Google hodnotí „treba riešiť“ či „žiadny nedávny upload“, alebo posledné uploady všetky zlyhali;
pri akcii v Konverziách VYSOKÉ (samé zlyhania KRITICKÉ), sekundárnej INFO, s kódmi chýb.
Zásady, prístupy a stav účtu (`scripts/daily_check_guard.py`): zamietnutý asset na účte, kampani,
skupine alebo skupine podkladov PMax (`ASSET_DISAPPROVED`, STREDNÉ; obmedzený `ASSET_LIMITED`, INFO). Nálezy zásad
uvádzajú príčinu so stránkou a položky s tou istou príčinou spájajú: asset na tej istej nefunkčnej stránke ako
zamietnutá reklama je v riadku `AD_DISAPPROVED`, jedna oprava. Dôkaz zásady Google v API často nevracia, príčinu
nesie stránka alebo text položky.
Prístupy (`ACCESS_CHANGE`, VYSOKÉ): nový používateľ, čakajúca pozvánka, aktívne manažérske prepojenie, nastavenie
fakturácie alebo zmena roly oproti poslednej snímke (`operations/daily-check/pristupy-stav.json`, e-maily skrátené;
prvý beh snímku len založí). Polia účtu `allowed_domains` a `allowed_managers` nález znížia na INFO, samo odobratie
je STREDNÉ. `URL_DOMAIN`: cieľová URL bežiacej reklamy alebo šablóna sledovania mimo domén klienta (pole `domains`
účtu, web z monitora slov, inak prevládajúca doména reklám); nová doména VYSOKÉ, trvajúca STREDNÉ.
Stav účtu: `ACCOUNT_STATUS` (účet nie je ENABLED) a `BILLING_SETUP` (žiadna schválená fakturácia pri zapnutej
kampani a nulovej útrate) sú KRITICKÉ. `CAMPAIGN_BLOCKED` (VYSOKÉ) a `AD_GROUP_BLOCKED` (STREDNÉ): zapnutá kampaň
alebo skupina podľa Googlu nemôže zobrazovať (bez reklám, pozastavené slová, chýba cielenie polohy, chybný rozpočet
či stratégia, chýba asset hovoru alebo formulára); rozpočet, učenie a nízku hľadanosť nehlási, tie rieši
`budget_advisor.py` a `search_structure.py`. Prístupy, domény a stav účtu len pri behu za včerajšok.

- **Sledované účty a prahy:** `operations/daily-check-config.json` (účet sa pridáva a odoberá tu, skript sa nemení).
  Novému účtu doplň aj pole `metric`: `value` pre e-shop (hodnotí sa cez hodnotu konverzií a ROAS), `conv` pre lead gen
  (počet konverzií a cena za konverziu). Čítajú ho `budget_advisor.py`, `change_impact.py`, `search_structure.py`
  a `keyword_monitor.py`; bez neho metriku odhadujú z dát a vo výstupe to uvedú. E-shopu doplň aj `margin` (marža
  z briefu, napr. 0.6) a `value_vat` (1.23, ak sú hodnoty konverzií s DPH) a keď ho klient povie, `returns` (podiel stornovaných a vrátených objednávok na hodnote, 0.1 = 10 %; zdvihne bod zvratu); `budget_advisor.py` a `change_impact.py`
  z nich rátajú bod zvratu a zisk po reklame, bez nich len hraničnú maržu. Účtu s webom v GA4 doplň `ga4_property`
  (ID vlastnosti GA4): `CONV_DROP` potom povie, či pokles vidí aj GA4 (meranie v Ads, alebo web), krok lievika
  s najväčším prepadom a rozdiel mobil / počítač. E-shopu doplň `merchant_id` (ID Merchant Center): skripty s feedom ho berú odtiaľ, až potom z voliteľného registra
  alebo z `--merchant`; `/pripojenie` ho navrhne z produktov, ktoré vidí Google Ads. Pole `target_age` (cieľový vek podľa časti názvu
  kampane, z briefu) číta `scripts/target_age.py` v `/audience-review` a `/display-video-review`:
  podiel mimo cieľovky od prvého dňa kampane, nález len v Demand Gen, Displayi a videu. Pole `skip_checks` vypne pri účte typy nálezov,
  ktoré preň nedávajú zmysel (napr. `CONV_DROP` pri awareness účte bez konverzného cieľa). Polia `allowed_domains`,
  `allowed_managers` a `domains` (voliteľné) čítajú kontroly prístupov a domén.
- **Výstup:** `operations/daily-check/YYYY-MM-DD.md` + `latest.md`, pri nálezoch aj kópia do
  `clients/<klient>/reports/dailycheck/YYYY-MM-DD.md` (oddelene od auditov a weekly checkov; číta ich `weekly-check`).
  Výstupy sa neverzionujú (generované dáta).
- **Spúšťač:** `operations/launchd/` (plist + wrapper). Wrapper načítava `GOOGLE_ADS_*` a `DAILY_CHECK_*`
  z `~/.zshrc`, lebo launchd beží v prázdnom prostredí. Úloha sa skúša aj každých 30 minút:
  bez internetu počká a pokus nezapočíta, kontrola beží raz úspešne za deň, najviac na 3 pokusy, a skript, ktorý
  sa zasekne, strážca po 30 minútach ukončí. V DarkWake (zatvorené veko, Mac hore len na minútu kvôli údržbe)
  wrapper kontrolu nespustí a pokus nezapočíta;
  rozbehnutý beh drží Mac hore cez `caffeinate`. Po zmene plist ho skopíruj do `~/Library/LaunchAgents/` a znova načítaj
  (`launchctl bootout` + `bootstrap`, návod v plist).
- **E-mail:** pri KRITICKOM náleze alebo NEÚSPEŠNOM behu príde e-mail na adresy z bloku `email`
  v `operations/daily-check-config.json` (tam aj prah a opakovanie). Rovnaký nález sa pošle prvý deň a znova po
  3 dňoch, ak trvá; čo sa poslalo, je v `operations/daily-check/email-stav.json`. Posiela len štandardný beh.
  Odosiela Gmail cez heslo aplikácie (`DAILY_CHECK_SMTP_USER`, `DAILY_CHECK_SMTP_PASSWORD` v `~/.zshrc`); bez nich
  kontrola beží ďalej bez e-mailu. Overenie: `python3 scripts/daily_check.py --test-email`, vypnutie `--no-email`.
- **Ručné spustenie:** `python3 scripts/daily_check.py [--client <klient>] [--date YYYY-MM-DD] [--no-notify]`.
  Na požiadanie (aj keď automatika neprebehla alebo na Windows) príkaz `/denna-kontrola`: beh a výklad nálezov.
  Ručné a historické behy idú do `operations/daily-check/manual/` a spoločný `latest.md` neprepíšu. Neprepíšu ani
  existujúci klientsky denný report, doplnia len chýbajúci deň.
- **Stav behu:** report uvádza „Stav behu: ÚPLNÝ / ČIASTOČNÝ / NEÚSPEŠNÝ" (exit kód 0 / 2 / 1). Pri čiastočnom behu
  účty v sekcii „nepodarilo sa skontrolovať" **nemajú nálezy, no to neznamená, že sú v poriadku** — povedz to používateľovi.
- Skript účty **len číta**. Keď sa používateľ pýta „čo je nové" alebo otvorí session, prečítaj
  `operations/daily-check/latest.md` a nálezy interpretuj — samotný skript nerobí odporúčania.
- **Termíny:** report má sekciu „Termíny“ (po termíne, dnes, 3 dni dopredu) z `scripts/terminy.py`, viď nižšie.

## Termíny rozbehnutých vecí

Všetko s dátumom do budúcnosti (vyhodnotiť zmenu po 14/30 dňoch, rozpočet od 1. v mesiaci, overiť pilot, odstrániť
dočasný nástroj) patrí okrem logu klienta aj do **`operations/terminy.csv`** (verzované, vidí ho celý tím). Bez toho
sa termín stratí v logu.

- **Zápis:** `python3 scripts/terminy.py add --date YYYY-MM-DD --client <klient> --what "…" [--how "príkaz"] [--source "clients/<klient>/log.md YYYY-MM-DD"]`
  vždy, keď do logu píšeš „vyhodnotiť / overiť / zmeniť od …“ s dátumom. Vybavené: `terminy.py done --id … --note …`
  (výsledok do logu klienta), zrušené `--cancel`.
- **Zmeny nahraté z fronty** majú termín kontroly automaticky (`pending_changes.py upload`, lehota podľa playbookov;
  ďalšia zmena tej istej kampane ho posunie). Ručne ho k nim nepridávaj, len oprav, keď kampaň má neskoré konverzie (+7 dní).
- **A/B testy Shoppingu** dopĺňa skript sám z `operations/shopping-ab-test/` (chýbajúci začiatok, vyhodnotenie po konci
  okna); `shopping_ab_test.py evaluate` po celom okne termín uzavrie.
- **Čítanie:** denná kontrola (sekcia „Termíny“ a notifikácia pri termíne dnes alebo po termíne), weekly check krok 0b,
  ručne `python3 scripts/terminy.py [--client <klient>] [--days N]`. Zmenu v účte z termínu len navrhni na schválenie.

## Archív zmien kampaní a rozpočtov

`change_event` siaha len 30 dní dozadu. `scripts/change_archive.py` preto denne (launchd, hneď po dennej kontrole)
ukladá do `operations/change-archive/<klient>.csv` všetky zmeny **na úrovni kampane a rozpočtu** s hodnotou pred
a po: rozpočet, cieľ tROAS/tCPA, stratégia, stav, siete, typ cielenia polohy, názov. Od všetkých autorov vrátane
našich zásahov cez API. Aj automatické migrácie kampaní Googlom na AI Max a voľnú zhodu (v
`change_event` nie sú; autor „Google (automatická migrácia)“). Účty berie z `operations/daily-check-config.json`.

- **Archív je verzovaný**, lebo sa nedá vygenerovať znova. CSV sa zmení, len keď v účte pribudne zmena; commitni ho
  spolu s ostatnou prácou. `_pokrytie.json` hovorí, odkedy je klient archivovaný, a eviduje diery (vzniknú až po
  30 dňoch bez úspešného behu; zlyhanie behu pošle notifikáciu).
- **Čo v ňom nie je:** kľúčové slová, reklamy, negatíva, assety, konverzné akcie a ciele na portfóliových
  stratégiách. Zmeny merania hľadaj v `clients/<klient>/log.md`. Naše zápisy cez `scripts/ads_write.py` sú na všetkých
  úrovniach v `operations/api-zapisy/<klient>.csv`.
- **Google Sheet pre tím:** klientom zapísaným v `operations/change-archive/_sheety.json` ten istý beh pripisuje
  nové zmeny do Sheetu klienta, hárok „Zmeny“. Len pripisuje na
  koniec, staré riadky neprepisuje; stĺpec „Dôvod / poznámka“ vypĺňa tím a stĺpec „Kľúč záznamu“ musí zostať.
  Zdrojom zostáva CSV. Nový klient: založ prázdny Sheet, zdieľaj ho ako editor so service accountom
  vášho Cloud projektu a pridaj ID do `_sheety.json`; hárky si skript
  založí sám. Pred založením over, že Sheet vidia len interné účty, nie klient.
- **Klient bez Sheetu:** pri najbližšej práci na klientovi (weekly check, audit, optimalizácia), ktorý
  v `_sheety.json` ešte nie je, Sheet založ podľa postupu vyššie a odkaz zapíš do jeho `brief.md`. Pýtať sa na to
  netreba, používateľovi to oznám v zhrnutí (bez konektora Google Drive v session o založenie požiadaj používateľa). Prvý beh doplní celú históriu z CSV. Výnimka: ak nevieš, kam Sheet patrí,
  alebo by ho videl aj niekto mimo vašej organizácie, Sheet nezakladaj a opýtaj sa.
- **Zmeny spred archívu** (prevzatý účet, audit pred nástupom): `python3 scripts/change_history.py --file <export>
  --client <klient> | --customer-id <ID>` nad exportom histórie zmien z rozhrania (2 roky; formát Google nezverejňuje,
  pred prvým použitím `--inspect`). Zmeny cieľa a rozpočtu oproti výkonu, konverzné akcie a hraničný ROAS po mesiacoch.
  Do verzovaného archívu sa export neprepisuje.
- **Čo nasledovalo po zmene:** `python3 scripts/change_impact.py --client <klient>` porovná rovnako dlhé okná pred
  a po zmene rozpočtu alebo cieľa a postaví ich vedľa bežného kolísania tej istej kampane, kampaní bez zásahu
  a účtu spolu (s `--levers ai_max` aj zapnutie AI Max a migrácie Googlom: dlhšie okná, učenie vynechané; s `--levers
  strategia` zmenu stratégie a presun do portfólia, okná 28 dní po 14 dňoch učenia; s `--change "YYYY-MM-DD:<kampaň>:<popis>"`
  zmenu, ktorú archív nemá: cieľová stránka, texty, slová, cielenie; tak vyhodnocuj termíny „vyhodnotiť po 14 / 30
  dňoch“, nie len pred a po). „V pásme“ znamená, že sa efekt od náhody nedá odlíšiť; pri malých objemoch je to častý
  a plnohodnotný výsledok, nie zlyhanie nástroja. Riadky „ZMENA MERANIA“ a „JEDEN DEŇ“ znamenajú, že konverzie
  alebo hodnotu medzi oknami porovnať nejde. Pri e-shope vypíše aj **zisk po reklame** (pred, po, oproti kontrole)
  a pri zmene tROAS, o koľko musela útrata narásť na rovnaký zisk. Skript nerobí odporúčania.
- **Rozpočet, cieľ, alebo nič:** `python3 scripts/budget_advisor.py --client <klient> [--monthly-budget N]
  [--goal-roas P | --goal-cpa C]` dá pre každú bežiacu kampaň verdikt podľa pravidiel z playbooku
  `bidding-strategy-selector` (zvýšiť rozpočet, rozpočet nepridávať, uvoľniť cieľ, zvýšiť cieľ, preveriť, čakať, nič), odozvu
  na zmenu zo simulácií Googlu a z našich vlastných zmien a pri `--monthly-budget` aj rozdelenie fixného rozpočtu.
  Mesačný rozpočet ber zo sekcie `Budget` v `clients/<klient>/brief.md`, cieľ účtu z briefu. Verdikt je podklad, nie
  pokyn: zmenu merania skript nevidí (pozri log klienta) a pri lead gene ráta počet konverzií, nie ich kvalitu.
  Mäkké konverzie v biddingu (košík, zobrazenie stránky…) do verdiktu nepočíta a vymenuje ich, cieľ a strop
  portfólia číta, stav stratégie podľa Googlu (strop CPC, učenie) uvedie v dôvode.
  Časť 1c porovná strop CPC s priemerným CPC za 90 dní (pásmo 2–4×); v Searchi na portfóliu
  Max. konverzií / hodnoty bez cieľa strop Google ignoruje, skript ho označí NEPLATÍ. Stĺpec „Hraničné
  CPC“: cena za klik, pri ktorej je kampaň na nule, z marže (e-shop) alebo z `--goal-cpa` (lead gen)
  a tvrdých konverzií za 90 dní, pod 30 konverziami s intervalom; strop nad ním dostane poznámku. Kampani bez vlastného
  cieľa nad prahom 30 / 50 konverzií napíše „PRAH SPLNENÝ“ s návrhom štartu cieľa (brána B4 plánu rozbehu); Search
  a Shopping na Manual CPC či Max. kliknutiach od 15 s návrhom Max. konverzií / hodnoty bez cieľa.
  Učenie dlhšie, než by malo, dá PREVERIŤ; hlavička hlási krátke konverzné okno a nákup počítaný „jedna“.
  Pri UVOĽNIŤ CIEĽ (tROAS) spočíta zníženie vopred: o koľko musí útrata narásť na rovnaký zisk, cieľ pod bodom
  zvratu odmietne; bez marže povie, pri akej marži je nový cieľ na nule. ZVÝŠIŤ CIEĽ dostane
  kampaň, ktorá tROAS prekonáva o 30 %+ a nebrzdí ju rozpočet ani hodnotenie (cesta „viac zisku“). Časť 4 ukáže, po aký rozpočet ďalšie euro podľa simulácií ešte plní cieľ (kampaniam bez simulácie orientačne časť 4b z krivky vlastnej histórie), a s `--growth-to N` plán rastu po
  fázach na N mesačne (otázka „ako sa dostať z X na Y“; výklad v playbooku, sekcia „Plán rastu“). Časť 4c
  (samostatne `--months-only`): hraničný ROAS / CPA účtu po mesiacoch oproti predošlému mesiacu a vlaňajšku,
  s pásmom bežného kolísania a pri marži so ziskom po reklame.
- **Čerpanie mesiaca:** `python3 scripts/budget_pacing.py --client <klient> --monthly N` povie, kde mesiac skončí
  oproti plánu (odhad súčtom kampaní pri dnešných rozpočtoch, pásmo podľa dňa v mesiaci), koľko treba denne do konca,
  ktoré kampane stoja, ktoré brzdí rozpočet a ktoré ho neminú. Plán ber zo sekcie `Budget` v briefe. Mimo pásma
  pridá návrh denných rozpočtov do konca mesiaca: pri nedočerpaní len kampaniam brzdeným rozpočtom,
  s prvým krokom ±20 %; potrebné tempo nad 2× plán ÷ dni mesiaca nedoháňa. Návrh delí pomerne a výkon nepozná,
  komu pridať alebo ubrať, určí `budget_advisor.py`.
  Prahy pravidiel sú konštanty na začiatku skriptu; keď sa zmení playbook, zmeň aj ich.
- **Kedy sa to zlomilo a čo tomu predchádzalo:** `python3 scripts/shift_suspects.py --client <klient> [--around D]
  [--gtm]` ide opačne než `change_impact.py`: nájde deň, keď sa metrika kampane trvalo zmenila (PELT zo
  `stat_models.py`), a zmeny 0–14 dní pred ním zoradí skóre čas × rozsah × súvislosť. Zdroje: tento archív,
  change_event (30 dní, aj kľúčové slová, reklamy, negatíva a odporúčania použité Googlom), naše zápisy cez API,
  nálezy dennej kontroly (meranie, feed, robots.txt), log klienta, história cien a s `--gtm` verzie kontajnera GTM
  z voliteľného registra (`operations/clients.yaml`, kľúč `gtm_api`; vyžaduje gcloud s prístupom k Tag Manageru). Podozrivá zmena nie je dôkaz príčiny; zlom bez nej má vo výstupe, čo overiť mimo účtu a čo zdroje nepokrývajú.
- Všetkých šesť skriptov účty **len číta**.

## História cien produktov

Google históriu cien nedrží: `shopping_product` vracia len dnešnú cenu a Merchant Center len dnešný benchmark (cenu,
za ktorú produkt predávajú iní). `scripts/price_history.py snapshot` ich preto denne (launchd, po archíve zmien)
ukladá do `operations/ceny/<klient>.csv`, len zmeny. Klienti sú e-shopy z `daily-check-config.json`,
ktoré majú produkty. Súbory sú verzované ako archív zmien; commitni ich s ostatnou prácou.

- **Bez nálezov:** denné upozornenia na ceny sa nerobia, história slúži na spätný pohľad.
- **Čítanie:** `python3 scripts/price_history.py report --client <klient> [--from D --to D]`. Ukáže zmenu našej ceny
  a trhu váženú nákladmi, akcie, ktoré sa na konci vrátili, našu cenu oproti trhu a produkty so zmenou. Pri otázke
  na pokles ROAS ju vypíše aj `performance_drivers.py` (odsek „Ceny produktov“).
- **Len vlastné Merchant Center:** účtu s poľom `merchant_id` sa ukladajú a hodnotia len ceny z neho; keď inzeruje z viacerých, vymenuj ich v `price_merchant_ids` (zoznam).
  Účet Google Ads vidí aj produkty iných prepojených MC, napr. druhého trhu klienta.
- **Čo zmena ceny spravila s predajom:** `python3 scripts/price_impact.py --client <klient>`: 7 dní pred a po skutočných zmenách
  ceny (od 5 %, cena stála pred aj po) oproti produktom bez zmeny, za skupinu zlacnení a zdražení. Kým je v skupine pod
  10 nákupov, verdikt nedáva; pri malých e-shopoch je to bežné a čísla po produktoch nie sú dôkaz. Vypíše aj produkty,
  ktorých cena v Googli skáče medzi bežnou a akciovou. Výklad: `feed-audit-skill.md`, „Zmeny cien a predaj“.
- **Benchmark je riedky:** majú ho len produkty s GTIN, ktoré predávajú aj iní (často len menšia časť produktov a pár percent nákladov). Záver o trhu ber podľa pokrytia, ktoré report uvedie.
- Skript účty **len číta**; bez kľúča service accountu Merchant API ukladá len našu cenu.
- **Ceny konkurencie zo stránok** (zadarmo): `python3 scripts/page_prices.py compare --client <klient>
  --url <kategória konkurenta> [--pages 3]` postaví produkty účtu (shopping_product, náklady za 30 dní) proti cenám
  z kategórie konkurenta (rozhranie Shopify a WooCommerce, štruktúrované dáta, dlaždice v HTML). Presná zhoda =
  model aj konfigurácia, medián len z nej; zhoda len modelu sa ukáže zvlášť. Pokryje aj produkty bez GTIN, nie
  vlastnú značku. `product <URL>` povie akciovú a bežnú cenu, DPH, varianty a skončenú akciu, `category <URL>`
  zoznam s cenami. Dodržiava robots.txt a pauzu; Shopify obchody po pár požiadavkách vracajú 429,
  tie isté stránky preto dookola nespúšťaj. Cenu dopĺňanú až skriptom v prehliadači nevidí.

## Mesačný monitor kľúčových slov

Keyword Planner vracia mesačnú hľadanosť až 48 mesiacov dozadu, ale cenu za klik a konkurenciu len aktuálne. `scripts/keyword_monitor.py snapshot` ich preto raz mesačne ukladá do
`operations/keyword-monitor/<klient>/` (launchd, prvý beh v mesiaci; dáta sú verzované, commitni ich s ostatnou prácou).
Sada slov klienta = kľúčové slová v účte, dopyty s konverziou za 180 dní a nápady Keyword Plannera z webu klienta.

- **Klienti a témy:** `operations/keyword-monitor-config.json` (krajina, jazyk, web, značka, `ignore`, `themes`).
  Sledujú sa účty s vyhľadávaním. Trend sa počíta
  po témach, lebo Google objemy zaokrúhľuje. Témy sa priraďujú až pri reporte, takže sa dajú upraviť a všetko
  sa prepočíta z uložených dát; staršie reporty ostanú v pôvodnom členení, preto ich meň s rozmyslom. Ktorý klient témy má, je v poli `themes` v `operations/keyword-monitor-config.json`.
- **Klient bez tém:** pri najbližšej práci na ňom ich nastav podľa `operations/playbooks/keyword-monitor-skill.md`
  (podklad: `python3 scripts/keyword_monitor.py themes --client <klient>`) a oznám to používateľovi v zhrnutí.
- **Automatický report:** po novom snapshote ten istý beh uloží report každého klienta do
  `clients/<klient>/reports/keyword-monitor/YYYY-MM.md` (bez výkladu), prehľad za všetkých klientov do
  `operations/keyword-monitor/latest.md` (archív `prehlad/YYYY-MM.md`) a pošle notifikáciu. Report za mesiac, ktorý
  chýba, dobehne aj ďalší deň bez volania API. Keď sa používateľ pýta „čo je nové“ a prehľad je z tohto mesiaca, prečítaj
  ho spolu s dennou kontrolou a povedz, kde sa trh hýbe. Reporty a prehľad commitni s ostatnou prácou.
- **Výklad:** command `/keyword-monitor <klient>` alebo `python3 scripts/keyword_monitor.py report --client <klient>`.
  Pri otázke „klesá trh, alebo účet?“ je to prvé miesto, kam sa pozrieť: riadok „Trh spolu bez značky“ a trend témy.
- **Trh oproti účtu:** `python3 scripts/keyword_monitor.py gap --client <klient>` postaví posledný snapshot vedľa
  kľúčových slov a dopytov účtu (Search, Shopping, PMax, 90 dní): podiel tém na hľadanosti oproti podielu na
  nákladoch, pokrytie hľadanosti podľa typu zhody a hľadané slová bez presného slova. Pri otázke „čo nám v účte
  chýba?“ začni tu, nie zoznamom nápadov z Keyword Plannera.
- Skript účet aj Keyword Planner **len číta**. Keyword Planner má prísny limit volaní, skript si medzi nimi dáva pauzu.

## Výstupy a reporty

- Operatívne reporty (audit, weekly-check, negative-keywords…) ukladaj do priečinka konkrétneho klienta: `clients/<klient>/reports/`. Ak priečinok neexistuje, vytvor ho.
- Názov súboru vždy vo formáte: `YYYY-MM-DD_názov-klienta_typ-reportu.md`
- Príklad (vymyslený klient): `clients/klimaservis/reports/2026-10-20_klimaservis_weekly-check.md`
- Návrhy kampaní a RSA texty patria do `clients/<klient>/campaigns/` resp. `clients/<klient>/ads/` (viď „Skilly na tvorbu kampaní").

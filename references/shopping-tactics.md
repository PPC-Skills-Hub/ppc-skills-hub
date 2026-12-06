# Destilát taktík — shopping

> Destilát pokročilých taktík pre kampane typu `shopping`. Skill `google-ads-standard-shopping-campaigns`
> tento súbor načíta, keď treba pokročilé taktiky nad rámec základného skillu.
>
> **Poznámka o povahe taktík:** to, čo je nižšie, sú **odporúčania a jedna z možností, nie striktné ani jediné
> správne postupy** — často názory/skúsenosti z väčších trhov než SK/CZ. Ber ich ako vstup do rozhodnutia a vždy
> zváž kontext klienta (viď *Povaha taktík* v `CLAUDE.md`).

## Taktiky

### PMax NIE je automatický upgrade nad Standard Shopping

Argumentácia v prospech Standard Shoppingu; opačný pohľad (kedy PMax dáva zmysel) je v [pmax-tactics.md](pmax-tactics.md).

**Kľúčový argument.** V priamom porovnaní na veľkom účte (niekoľko týždňov, rovnaká útrata) dobre
optimalizovaný PMax neporazí ani Standard Shopping **bez pokročilých pák**:

- **PMax: o pár percent nižšia hodnota konverzií aj POAS pri prakticky rovnakom spende.**
- PMax nedokázal Standard Shopping **prespendovať** ani bez budget limitov, hoci má prístup k Search + Display +
  Video (nie len Shopping ads) → potenciál naprieč kanálmi sa reálne nenaplnil.
- Standard Shopping vedie v kumulatívnom profite od začiatku; PMax je vpredu len v menšine dní.

**Prakticky použiteľné pravidlá pri odporúčaní klientovi:**

1. **PMax nie je stratégia — je nástroj.** Neodporúčaj „skús PMax namiesto Shoppingu" ako default upgrade.
   Rozhodni sa podľa toho, či engine a dostupné páky sedia na stratégiu klienta (viď mantinely v `CLAUDE.md`).
2. **Stabilita > priemer.** PMax je výrazne volatilnejší (viacero stratových dní, veľké výkyvy); Standard Shopping
   stabilný (bez stratových dní). Nižšia volatilita = **ľahšie škálovanie**, ľahšie držanie targetu,
   menej „jumpy" účet, ľahšia komunikácia s klientom. Toto je hlavný dôvod preferencie Standard Shoppingu.
3. **PMax je v praxi prevažne Shopping.** Typická alokácia: **Shopping rádovo 90 %, Search jednotky percent, YouTube
   a Display okolo 1 %.** Za obetovanú kontrolu (query sculpting, priority, portfolio bidding, negatíva) klient reálne
   nezíska hodnotný Display/YouTube reach → nevzdávaj sa pák Standard Shoppingu zbytočne.
4. **Pri silnom dedikovanom Searchi je inkrementálny prínos PMaxu malý.** Ak PMax nemá dedikovaný Search vedľa seba,
   presype väčší diel (rádovo desatinu) do Search sám, ale celkový biznis sa tým nescaluje lepšie.
5. **PMax nerozlišuje retargeting vs. cold traffic** v Display/YouTube spende → nedá sa posúdiť inkrementalita a
   zodpovedne škálovať. Ak potrebuješ túto transparentnosť, je to argument pre Standard Shopping (+ Search).

**Dôležitá výhrada k prenositeľnosti na SK/CZ:** porovnanie platí pre veľké účty s dostatočnými objemami. Reálna
sila Standard Shoppingu stojí na pokročilých pákach (**priority tiers, shared budgets, portfolio bid
strategie, query sculpting, best-seller setup**) — Standard Shopping obstojí aj bez nich.
Tie páky ale potrebujú dostatok dát; pri malých SK/CZ účtoch zvažuj, či na ne je objem (viď prah pre smart bidding
v `CLAUDE.md`).

### Bidding: koniec „target overperformance" (17. 8. 2026) → [bidding-tactics.md](bidding-tactics.md)

Budget-limited kampane s tCPA/tROAS už neprekonávajú svoj target — doručujú bližšie k nemu. Týka sa to aj tohto
kanála. Pri návrhu alebo revízii bidding stratégie načítaj
[bidding-tactics.md](bidding-tactics.md) → sekcia *Koniec „target overperformance"*.

### Dopyty podľa produktu: ktorý dopyt predal (a priviedol na) ktorý produkt

- **Ads ukáže dopyt aj produkt, nikdy nie spolu; GA4 ich spojí.** Postup: ID produktu v URL (náš štandard `utm_term={keyword}{product_id}`, pri Shoppingu
  a PMax nesie ID produktu) + GA4 `sessionManualTerm` × `sessionGoogleAdsQuery`, náklady produktu rozdelené medzi jeho
  dopyty podľa relácií („pridelený ROAS“, nie presný), kontrola súčtov.
- **Plytvanie je rozptýlené** (páry dopyt × produkt bez konverzie nesú veľkú väčšinu útraty a najnákladnejšia desatina párov
  len menšiu časť) → riešiť štruktúrou a titulkami, nie vypínaním dopytov. Vylučujúce slová po produktoch nejdú.
- **Tenký výsek nesie účet** (zlomok percenta párov vracia takmer celé tržby) → produkty s dopytmi s jasným zámerom do vlastných
  skupín a rozpočtov, generické do zberných s konzervatívnym cieľom.
- *U nás (zadarmo, bez zmeny v účte):* `python3 scripts/shopping_query_product.py --client <klient>` — dopyt ×
  **zakúpený** produkt z GA4 (položky nákupu), spätne. Slová dopytov, ktoré titulky nemajú (podklad pre
  `/shopping-ab-test`), dopyty na iný model, než aký sa predal, nákupy do košíka, koncentrácia, objednávky za
  párom. Režim s kliknutým produktom a nákladmi (`--mode clicks`) potrebuje ID produktu v URL
  (`--product-param`, predvolene `utm_term`). Vlastný parameter v `utm_campaign` sa niekedy neodporúča, náš `{_campaign}` je vedomá
  voľba (GA4 berie kampaň z `gclid`).

### Titulky cez doplnkový feed: slová z dopytov po produktoch

- V Shoppingu je titulok zoznam kľúčových slov. Najprv titulky, potom ponuky a negatíva.
- Začni jednou skupinou produktov (náklady, predaje, kliky bez predaja, málo zobrazení) a slová ber z dopytov účtu,
  overené hľadanosťou: `python3 scripts/feed_audit.py --mc <MC> --ads <ADS> --titles` (playbook `feed-audit-skill.md`, D).
- Zisk je v doplnenom hľadanom slove, nie v novom poradí. Značka dopredu, len keď sa hľadá. Cudzia značka ani obchod nie.
- Pripojenie Sheetu: priradiť k primárnemu feedu a v pravidlách atribútov dať nad neho; detail v Shopping skille.
- Účinok hodnoť oproti kontrole, nie pred a po: zobrazenia môžu v tom istom čase výrazne narásť aj zvyšku katalógu.

### Bucketing produktov, supplemental feed a pokrytie stromu

- **Bucketing (segmentácia produktov).** Pravidelná reklasifikácia produktov podľa reálneho ROAS do vrstiev
  TOP / REST / slabé cez `custom_label_n` vo feede + prestavba stromu `listing_group_filter`
  (UNIT_INCLUDED/EXCLUDED). Každá vrstva má vlastnú kampaň a rozpočet, aby najlepšie produkty nesúťažili o peniaze
  s mŕtvou váhou a systém sa učil na homogénnej množine. Na SK/CZ to dáva zmysel až pri dostatočnom katalógu
  a objeme dát — pri malom účte segmentácia dáta len rozdrobí.
- **Krížová kontrola 7 vs. 30 dní pred presunom produktu.** Tri obdobia v `shopping_performance_view` (aktuálnych 7d,
  predošlých 7d, 30d), `cost > 0`. Presun aplikuj len ak bucket zo 7d = bucket z 30d; nesúlad = sezónny šum, produkt
  zostáva. Rovnako sleduj drift: čo z nižšej vrstvy začalo konvertovať a čo z TOP prestalo doručovať.
- **Rozdelenie na TOP a REST:** dve feed-only kampane so zrkadlovým listing group stromom, rozpočty v súčte nemenné
  (zero-sum). Bestsellery sa dajú škálovať agresívne bez rizika na neoverených produktoch.
- **Optimalizácia názvov produktov** cez **supplemental feed** (Google Sheets), **nikdy zásahom do primárneho feedu**
  — inak riskuješ hromadné zamietnutie ponuky. Pri známej značke ide názov dopredu, pri neznámej typ produktu, ktorý
  zákazník reálne hľadá, potom atribúty (farba, veľkosť, materiál, objem). Rovnako sa dopĺňajú prázdne `product_type`,
  `brand` a `google_product_category`.
- **Bodový audit feedu:** ground truth zo `shopping_product` (celý feed) proti `segments.product_type_l1` (produkty
  s útratou). Hľadaj preklepy, skladové kódy namiesto názvov a jednoslovné názvy, ktoré sa nedajú spárovať s dopytom
  — pri veľkom katalógu sú to stovky produktov, ktoré existujú, ale prakticky sa nezobrazujú.
- **Pokrytie listing group stromu vs. feed:** `item_id` zo stromu krížovo proti produktom v Merchant Center; mŕtve ID
  z odstránených produktov = červený krížik a nulové doručovanie. ID ber vždy z feedu.
- **Merchant Center denne proti snapshotu** z predošlého dňa (`aggregated_reporting_context_status`): alert pri
  poklese schválených ponúk, `limit=0` (všetky SKU, inak falošné poklesy pri katalógoch nad 5 000 produktov), k tomu
  top 3 dôvody zamietnutia. Náš `feed-audit` na to má nástroj `scripts/merchant_api.py`.

### Podrobná metodika bucketingu (PLATINUM / GOLD / SILVER / BRONZE) → [pmax-tactics.md](pmax-tactics.md)

Prahy z rozdelenia v účte, poradie pravidiel, adaptívne okno, životaschopnosť bucketov, násobky tROAS, migrácia
a cyklus obnovy: [pmax-tactics.md](pmax-tactics.md) → *Product bucketing*. Labely a strom fungujú rovnako aj pre
Standard Shopping. Viacrozmerná segmentácia (marža, sklad, cena voči konkurencii, novinky) → [pmax-tactics.md](pmax-tactics.md), sekcia *Viacrozmerná
segmentácia*.

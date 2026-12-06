# Playbook: medzery oproti konkurencii (`/competitor-gap`)

Stránky, na ktoré konkurenti rankujú a náš web ich nemá, s dopytom za každou a s tímom, ktorý ich rieši:
SEO, Ads, sortiment, obsah, web. Skript `scripts/competitor_gap.py`. Výstup slúži Ads aj SEO.

**Kedy:** nástup na e-shop, plán Search kampaní („čo nám chýba oproti konkurencii“), podklad pre SEO alebo
nákup sortimentu. Pri lead gene len so službami s vlastnými stránkami (typy medzier sú stavané pre e-shop).
Netreba často: konkurencia sa mení pomaly, raz za pol roka stačí.

**Odlíšenie od iných nástrojov:** `keyword_monitor.py gap` = trh z Keyword Plannera oproti účtu (zadarmo, po témach);
keyword-research Krok 5 = slová konkurenta po jednom (DataForSEO MCP). Tu ide o **stránky** konkurenta oproti
**stránkam** nášho webu: stránka je zhluk dopytu, ktorý sa dá postaviť alebo kam sa dá viesť reklama.

---

## Krok 1: plán (zadarmo)

```bash
python3 scripts/competitor_gap.py plan --client <klient>
```

Seed dopyty sú najdrahšie a konvertujúce dopyty účtu bez značky (90 dní). Nový klient bez účtu: `--site --geo
--lang --seeds-file` (top kategórie a dopyty, 50–200 riadkov).

**Auction Insights — vždy sa opýtaj** (spolu so žiadosťou o súhlas s platením, krok 2). API ich neposkytuje,
bez nich je tretina skóre konkurentov 0. Návod pre používateľa:
1. Google Ads → hlavné Search a Shopping kampane bez značky (alebo celý účet) → *Štatistiky aukcií* (Auction insights).
2. Obdobie posledných 90 dní.
3. Pošli domény a stĺpec *Miera prekrývania* (Overlap rate) — stačí skopírovať tabuľku alebo napísať
   „a.sk 45 %, b.sk 30 %“.

Najprv pozri, či export už nemáme: `python3 scripts/auction_insights.py --client <klient>` vypíše posledné uložené
obdobie s mierou prekrytia. Nový export od používateľa ulož do histórie tým istým skriptom (súbor v
`clients/<klient>/inputs/YYYY-MM-DD_auction-insights-<rozsah>.csv`). Shopping uvádza názvy obchodov, nie domény:
doménu k názvu doplň ručne a neistú neuvádzaj.

Zadanie: `--auction "a.sk=45,b.sk=30"` (v %, pri viacerých kampaniach ber vyššiu hodnotu domény). Domény
z Auction Insights sa pridajú medzi kandidátov aj vtedy, keď ich SERP seed dopytov nenašiel; porovnávače, bazáre,
náš web a `--ignore` sa z nich vyradia rovnako ako zo SERP (Shopping aukcie často obsahujú CSS porovnávače). Ručný
`--competitors-list` sa nefiltruje, `plan` len upozorní na ignorované domény. Bez Auction Insights sa
pokračuje a report to uvedie; pri lead gene alebo účte bez Searchu nemusia existovať.

## Krok 2: platený beh — LEN PO POTVRDENÍ

`fetch` míňa kredity DataForSEO (pravidlo CLAUDE.md, *Platené služby v skriptoch*). **Nespúšťaj ho sám.**
Používateľovi predlož z plánu: koľko konkurentov a slov, horný odhad ceny a príkaz. Spusti až po súhlase:

```bash
python3 scripts/competitor_gap.py fetch --client <klient> --confirm-paid [--max-cost <$>]
```

- Strop útraty je predvolene odhad × 1,2; skript sa pred jeho prekročením zastaví. Skutočná cena je v `meta.json`.
- Bez `DATAFORSEO_LOGIN` / `DATAFORSEO_PASSWORD` sa nedá: povedz to a ponúkni lacnejšiu cestu
  (keyword-research Krok 5 cez konektor DataForSEO, ak ho používateľ má, alebo `keyword_monitor.py gap`).
- Lacnejšie: konkurentov zadaj ručne (`--competitors-list a.sk,b.sk`, bez SERP a prekryvu) alebo menej slov
  (`--max-keywords 2000`). Na SK/CZ majú menšie e-shopy stovky slov, beh býva výrazne lacnejší než odhad.
- **Zahraničný trh:** keď doma silný konkurent nie je, `--geo CZ --lang cs --competitors-list …` proti lídrom
  silnejšieho trhu. Naše rankujúce slová v cudzom trhu chýbajú, preto skoro všetko pôjde na posúdenie; párovanie
  ide naprieč jazykmi.

**Kontrola konkurentov pred posúdením:** pozri `competitors.csv` a `serp_domains.csv`. Ak sa do výberu dostal
porovnávač, bazár, výrobca bez e-shopu alebo iný náš klient, beh zopakuj s `--ignore` (alebo ručným zoznamom).
Zlý výber konkurentov pokazí všetko ďalej.

## Krok 3: posúdenie review.csv (Claude)

`review.csv` v priečinku behu (`operations/competitor-gap/<klient>/<dátum>/`) má nespárované stránky konkurentov
zoradené podľa návštevnosti, s hlavnými slovami, troma najbližšími našimi stránkami (`own_candidates` s podielom
zhody), nápovedou typu (`hint_pattern`) a počtom produktov feedu so slovom v titulku (`stocked_hint`).
Čítaj po ~50 riadkoch. Pri pochybnosti otvor stránku konkurenta (WebFetch) alebo pozri `own_inventory.csv`.

Pre každý riadok zapíš do `decisions.csv` (oddeľovač `;`):

| Stĺpec | Hodnota |
|---|---|
| `competitor_url` | skopírovaný z review.csv |
| `our_match` | naša cesta (`/lustre/c11`), ak rovnaký okruh dopytu obslúži existujúca stránka; **`NO MATCH`** = medzera; **`IRRELEVANT`** = šum dát (stránka „rankuje“ na nesúvisiace slovo) alebo tovar, ktorý do nášho sortimentu nepatrí ani teoreticky |
| `gap_pattern` | pri NO MATCH jeden z typov nižšie |
| `stocked` | `yes` / `no` / `n/a` (obsah) — máme ten tovar? Rozhoduje feed a web, nie `stocked_hint` |
| `owning_team` | nechaj prázdne (doplní sa podľa typu), alebo prepíš: `seo`, `paid`, `assortment`, `content`, `web` |
| `ads_landing` | naša existujúca stránka, kam by sa dala viesť reklama na tieto slová (pri synonyme kategórie takmer vždy) |
| `note` | jedna veta prečo, pri sporných riadkoch povinne |

**Párovanie podľa zámeru, nie podľa názvu:** „závesné svetlá do kuchyne“ = naša „Kuchynské lustre“.
Naprieč jazykmi tiež. Pár nesprávnych párov poradie medzier nezmení; nikdy nevymýšľaj zhodu, aby si sa vyhol NO MATCH.

**Typy medzier** (`gap_pattern`):

| Kód | Typ | Príklad | Tím (predvolený) |
|---|---|---|---|
| `synonym` | synonymum kategórie: tovar máme, stránka pod týmto názvom nie | „závesné svetlá“ pri lustroch | SEO (+ Ads hneď) |
| `theme` | kategória × téma (miestnosť, príležitosť, použitie) | „svietidlá do kúpeľne“ | SEO |
| `brand` | kategória × značka | „Philips žiarovky“ | sortiment |
| `attribute` | kategória × atribút (materiál, vlastnosť) — filter, ktorý si zaslúži vlastnú adresu | „stmievateľné žiarovky“ | web |
| `content` | obsahová téma | „trendy v interiéri“ | obsah |
| `hub` | obsahový hub (téma, štýl, séria) | „Inteligentná domácnosť“ | obsah |
| `howto` | návod, poradca nákupu | „ako vybrať luster“ | obsah |

## Krok 4: report (zadarmo)

```bash
python3 scripts/competitor_gap.py report --client <klient>
```

Výstup: konkurenti so skóre, súhrn podľa typu a tímu, top medzery, a zoznamy pre jednotlivé tímy; tabuľka
`gaps.csv` (základné stĺpce + `ads_action`, `ads_landing`, `in_account`, `top_keywords`, `note`).

## Výklad pre Ads

| `ads_action` | Čo s tým |
|---|---|
| **pridať slová (stránka existuje)** | Synonymum alebo téma, tovar máme, stránka na reklamu je (`ads_landing`), slová v účte nie sú → návrh slov do existujúcej reklamnej skupiny tej stránky (frázová/presná zhoda). Pred návrhom over, či stránka unesie klik: `landing_page_priority.py` (Krok 0 keyword-research). Najrýchlejší prínos celej analýzy. |
| slová v účte už sú | Dopyt už obsluhujeme reklamou; SEO stránka môže chýbať, Ads nerieši. |
| **po novej stránke** | Search až keď web stránku postaví (inak zlý message match a Quality Score). Zadanie ide do SEO/web, v logu poznač, že po spustení stránky pribudne ad group. |
| najprv sortiment | Dopyt je, tovar nie: rozhovor s nákupom, žiadna kampaň. |
| remarketing z obsahu | Len ak klient obsah napíše; publikum návštevníkov článku. |

Ads zmeny len ako návrh, schvaľuje používateľ (CLAUDE.md).

## Výklad pre SEO, sortiment a obsah

- **SEO:** synonymá a témy so `stocked = yes` zoradené podľa návštevnosti = poradie nových vstupných stránok.
  Typ `attribute` je zadanie pre web (filter s vlastnou adresou, titulkom a textom).
- **Sortiment:** `stocked = no` s vysokou hľadanosťou = podklad pre nákup („dopyt je doložený“).
- **Obsah:** `content`, `hub`, `howto` = témy článkov a poradcov; pri e-shope s väzbou na kategóriu.
- `gaps.csv` sa dá poslať SEO tímu priamo (otvorí sa v Exceli aj Sheets, oddeľovač `;`).

## Výstup

Report do `clients/<klient>/reports/YYYY-MM-DD_<klient>_competitor-gap.md`: hore výklad (koľko medzier, top 5 pre Ads
s návrhom slov, top 5 pre SEO, sortiment, obsah; čo stál beh), pod ním výstup `report`. Navrch do
`clients/<klient>/log.md` hlavné zistenia. Dáta behu sa verzionujú (okrem surových slov `keywords_*.csv`).

**Obmedzenia:** návštevnosť je odhad DataForSEO; automatické párovanie je hrubé, posúdenie je súčasť metódy;
bez GA4 je zoznam našich stránok neúplný (viac falošných medzier); Auction Insights len ručne.

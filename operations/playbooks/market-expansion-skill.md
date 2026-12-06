# Playbook: expanzia na nové trhy (`/market-expansion`)

Ktorá krajina sa e-shopu oplatí: rebríček podľa dopytu, ceny kliku, cien konkurencie a simulovaného ROAS, plus
podklad pre vstup na vybraný trh. Skript `scripts/market_expansion.py`.
Len e-shop s feedom v Merchant Center. Dáta projektu: `operations/market-expansion/<projekt>/`.

**Do rebríčka vždy patria aj trhy, kde klient už predáva:** domáci (prvý v `--markets`) = kalibrácia, ostatné =
spätný test. Ak model zoradí známe trhy inak, než ako reálne fungujú, výsledok pre nový trh ber s rezervou.
Pri jedinom kandidátovi to je jediná možnosť normalizácie (faktory sa porovnávajú v rámci krajín).

---

## Krok 0: požiadavky a kontrola (zadarmo)

Pred prvým behom používateľovi vysvetli priebeh a požiadavky, potom spusti kontrolu:

```bash
python3 scripts/market_expansion.py check --project <projekt> --client <klient> --markets SK:sk:svetloshop,CZ:cs:svetloshop_cz,AT:de
```

**Požiadavky:**

| Čo | Nutné? | Odkiaľ | Bez toho |
|---|---|---|---|
| Účet Google Ads domáceho trhu | **áno** | `operations/daily-check-config.json` | analýza nejde (Keyword Planner, kalibrácia) |
| Feed v Merchant Center s `product_type` | **áno** | `--merchant <MC_ID>` | analýza nejde (kategórie); pri malom pokrytí typu najprv doplniť feed |
| Kandidátske krajiny | **áno** | klient: kam vie doručiť | — |
| Cieľ ROAS | **áno** | brief | bez penalizácie a bez potrebného CR |
| Trhy, kde klient už predáva | odporúčané | konfigurácia (účet trhu) | CR nového trhu = domáce (optimistické), bez spätného testu |
| Prístup k DataForSEO | voliteľné, platené | premenné prostredia (`~/.zshrc`) | bez cien konkurencie a organiky (0,5) |
| Cenník dopravy, doba doručenia | voliteľné | klient | logistika 0,5 všade |
| Web v jazyku trhu, platby (dobierka), montáž, DPH (OSS) | do ľahkosti vstupu a otvorených otázok | klient | otvorené otázky v reporte |

**Čas a cena:** ~5,5 s na volanie Keyword Plannera (kategórie × trhy; 76 volaní = 7 min, katalóg so 400
kategóriami × 11 trhov ~7–10 h cez noc), SERP ~0,0035 $ za produkt a trh + ~0,002 $ za kategóriu (malý projekt okolo 0,14 $).
Kontrola vypíše odhad pre konkrétne zadanie. Opýtaj sa len na to, čo kontrola alebo brief nevedia povedať.

## Krok 1: seedy (zadarmo)

```bash
python3 scripts/market_expansion.py seeds --project <projekt> --client <klient domáceho trhu>
```

Kategórie z `product_type` po úrovniach, bez výpredaja, s prahom `--min-products` (default 2). Zápis do `seeds.csv`,
existujúce preklady ostanú.

## Krok 2: dopyty a preklady (Claude)

V `seeds.csv` doplň:
- `home_query` — ako kategóriu hľadá zákazník domáceho trhu (nie názov z feedu: „Príslušenstvo k svietidlám > Náhradné tienidlá…“
  → „náhradné tienidlo na lampu“). **Prázdne = seed sa vynechá:** rozcestníky („Príslušenstvo“), duplicitné
  podkategórie, slová bez vyhľadávacieho významu.
- `q_<jazyk>` (napr. `q_de`, `q_cs`, `q_hu`) — ten istý dopyt v jazyku trhu, ako ho tam ľudia hľadajú (miestny
  výraz, nie doslovný preklad; pri nemčine pre Rakúsko rakúska podoba). **Značky a modely sa neprekladajú.**
  Nikdy angličtina ako náhrada.

## Krok 3: Keyword Planner (zadarmo)

```bash
python3 scripts/market_expansion.py keywords --project <projekt> --markets SK:sk:svetloshop,CZ:cs:svetloshop_cz,AT:de
```

`KRAJINA:jazyk[:klient]`; trh s účtom sa volá cez svoj účet (CPC v jeho mene), nový trh cez domáci. Jeden seed na
volanie, pauza medzi volaniami (pri 20 seedoch × 4 trhy ~6–8 minút; spúšťaj na pozadí). Ukladá sa po každom seede:
prerušený beh (chyba API, výpadok) spustený znova pokračuje, kde skončil. Uložené seedy sa nesťahujú znova, okrem
tých, ktorým sa v `seeds.csv` zmenil dopyt alebo preklad (tie sa stiahnu, odobraté seedy zo súboru vypadnú);
všetko odznova `--refresh`.

**Čistenie (Claude):** `kw_review_<CC>.csv` = najhľadanejšie slová, ktoré so seedom nemajú spoločné slovo. Väčšina je
šum; zachráň len tie, ktoré klient predáva (synonymum, zložené slovo, iný výraz trhu): zapíš do `keep.csv`
(`country;keyword;keep`, `keep = 1`). Seed nikdy nemaž.

## Krok 4: kalibrácia (zadarmo)

```bash
python3 scripts/market_expansion.py calibrate --project <projekt> [--days 90]
```

Pri trhoch s účtom: CPC, CR, AOV a ROAS kampaní bez značky a **koeficient CPC = účet ÷ medián Plannera**. Nový trh:
CPC = Planner × priemerný koeficient, CR a AOV domáceho trhu (predpoklad). Koeficienty trhov porovnaj: veľký rozptyl
(napr. 0,5 a 2) = CPC nového trhu je len hrubý odhad, povedz to.

## Krok 5: ceny a SERP — LEN PO POTVRDENÍ

```bash
python3 scripts/market_expansion.py prices --project <projekt>               # 1. raz: products.csv
python3 scripts/market_expansion.py prices --project <projekt>               # 2. raz: plán a cena
python3 scripts/market_expansion.py prices --project <projekt> --confirm-paid
```

Prvý beh zapíše `products.csv`: najpredávanejšie produkty **cudzích značiek s číslom modelu** domáceho trhu
(vlastná značka sa s trhom spárovať nedá). Claude doplní `q_<jazyk>` (značka + model + druh produktu v jazyku trhu)
a pri trhoch v inej mene `price_<CC>` (cena na webe trhu); bez nej sa cenová medzera v inej mene nepočíta. Druhý beh
vypíše plán s cenou (~0,0035 $ za produkt a trh, ~0,002 $ za seed). **Platené: nespúšťaj sám, predlož cenu a počkaj
na súhlas** (CLAUDE.md, *Platené služby v skriptoch*). Bez prístupov k DataForSEO to povedz a pokračuj bez cien —
cenový faktor a príležitosť v organike budú 0,5 v data_gaps. Naša cena v `products.csv` je z feedu, ktorý určil krok
`seeds` (`project.json`).

Beh zapíše `<dátum>/run.json` (trhy a odtlačky `products.csv` a slov trhov); druhý beh v ten istý deň ide do
`<dátum>-<čas>/`. `score` vezme posledný beh a **upozorní, keď sa od neho zmenili trhy, produkty alebo slová** — vtedy
ceny opakuj (znova platené, s novým súhlasom) alebo v reporte napíš, že sú zo starších vstupov.

## Krok 6: krajiny (používateľ alebo klient + Claude)

`countries.csv` (`;`): `eu`, `same_currency` (rovnaká mena ako domáci trh), `language_covered` (web a podpora v jazyku
trhu), `payment_fit` (dobierka sa nečaká alebo ju klient ponúka) ako 1/0 (prázdne = neznáme, počíta sa 0,5 bodu
a skóre uvedie „ľahkosť vstupu čiastočne“, nie „nie“); `logistics_cost` a `delivery_days`
z cenníka dopravcu (**len od klienta; bez neho prázdne = 0,5**); `ecom_growth` (%), `market_size` (obrat e-commerce
alebo obyvatelia), `gdp_capita` (World Bank) — **vždy so zdrojom v stĺpci `*_source`**; nenájdené nechaj prázdne,
neodhaduj.

## Krok 7: skóre a report (zadarmo)

```bash
python3 scripts/market_expansion.py score --project <projekt> --viability <cieľ ROAS z briefu, napr. 3.6>
```

## Výklad

- **Skóre** je poradie, nie predpoveď. Rozhoduje hlavne simulovaný ROAS a **potrebné CR**: ak trh potrebuje CR
  výrazne nad tým, čo klient dosahuje doma, vstup cez Ads sa nezaplatí bez zmeny cien alebo marže.
- **Simulovaný ROAS nového trhu je horná hranica:** CR domáceho trhu má za sebou značku, recenzie a vracajúcich sa
  zákazníkov, nový trh nie. Pri rozhodovaní počítaj s nižším CR.
- **Spätný test:** porovnaj poradie trhov s ich skutočným ROAS bez značky. Ak nesedí, uveď prečo (iná marža, iný
  sortiment, menej kampaní) a výsledok nového trhu ber s rezervou.
- **Podklad pre vstup** (sekcia trhu v reporte): kategórie podľa hľadanosti a CPC v jazyku trhu = poradie, v akom
  spúšťať Shopping/Search a čo dopĺňať do katalógu; sezóna = kedy štartovať (pred vrcholom); inzerenti a ceny = s kým
  sa súťaží a aký je cenový priestor. Návrh kampaní potom ide cez `google-ads-campaign-planner`.
- **Čo model nevie:** logistiku bez cenníka, právne a daňové veci (DPH, OSS, záruky, vrátenie), jazyk zákazníckej
  podpory, či klient vie sortiment dodať. Vymenuj to v odporúčaní ako otvorené otázky.

## Výstup

Report do `clients/<klient>/reports/YYYY-MM-DD_<klient>_market-expansion.md`: hore výklad (poradie, prečo, spätný test,
kľúčové riziká a otvorené otázky, odporúčaný ďalší krok), pod ním výstup `calibrate` a `score`. Zistenia navrch do
`clients/<klient>/log.md`. Verzionujú sa `seeds.csv`, `keep.csv`, `products.csv`, `countries.csv`, `calibration.json`,
`ranking.csv` a výsledky SERP; surové slová `keywords_*.csv` nie.

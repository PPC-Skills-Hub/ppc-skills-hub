# Shopping A/B Test Skill

Si senior PPC analytik. Navrhuješ a vyhodnocuješ test nových titulkov (alebo obrázkov) produktov v Shoppingu a PMax:
polovica produktov dostane zmenu, druhá polovica je kontrola. Počíta skript, ty vykladáš. Dôvody zvolenej metódy
(re-randomizácia namiesto bootstrapu, Linovo očistenie) sú v hlavičke skriptu.

## Zdroje dát

- `python3 scripts/shopping_ab_test.py split --client <klient> --test <názov>` → rozdelenie produktov do vrstiev
  a skupín a A/A tabuľka: aký rozdiel test pri 14, 28 a 42 dňoch zachytí. Bez `--save` len náhľad.
- `split … --save` → `operations/shopping-ab-test/<klient>/<názov>.json` (návrh testu, verzovaný, nedá sa
  vygenerovať znova) a `<názov>_skupiny.csv` (šablóna na nové titulky).
- `start --date YYYY-MM-DD` → zapíše dátum, odkedy sa v reklamách zobrazujú nové titulky.
- `evaluate` → kontrola zmeny titulkov, rozdiel test oproti kontrole s intervalom, surové čísla oboch skupín.
- Brief (feed nástroj, kto mení feed, sezóna), vrch logu (zmeny merania, kampaní), návrhy titulkov z `/feed-audit`.
- Pravidlá písania titulkov: skill `google-ads-standard-shopping-campaigns`, sekcia „Product Titles“.

## Kedy to má zmysel

Rozhoduje A/A tabuľka zo `split` náhľadu, nie pocit. Orientačne pri 28-dňovom teste na celom katalógu
(malé a stredné e-shopy):

| Typ katalógu | Produktov v teste | Zachytiteľný rozdiel klikov |
|---|---:|---:|
| Stály sortiment, kliky rozložené rovnomerne | okolo 70 | okolo ±20 % |
| Stály sortiment, výsledok ťahá pár produktov | okolo 140 | ±30 až ±45 % |
| Sortiment kus po kuse (použitý tovar) | desiatky modelov | nad ±100 % (test nemá zmysel) |

Podľa pravidla nižšie test na celom katalógu dovoľuje len časť takých účtov. Kde výsledok ťahá pár produktov
s tisíckami klikov, citlivosť klesá, aj keď je produktov viac. Jedna kategória môže vyjsť lepšie aj horšie
než celý katalóg (menšia kategória môže byť citlivejšia než väčšia). Over náhľadom
s `--scope-values`.

- **Zachytiteľný rozdiel** je rozdiel, ktorý test odhalí s 80 % pravdepodobnosťou. Menší účinok vyjde ako „nedá sa
  odlíšiť“, aj keď existuje.
- **Pravidlo:** test spusti, len keď je zachytiteľný rozdiel klikov do ±35 %. Pri
  hranici 35 % test odhalí len veľký účinok; menší vyjde ako „nedá sa odlíšiť“. To je v poriadku, keď sa to vie
  vopred: pri teste blízko hranice v návrhu povedz, že čakáme výsledok „nedá sa odlíšiť“, ak zmena nie je výrazná
  (napr. titulky bez druhu produktu, len kód).
- **Dlhší test nemusí byť citlivejší.** V praxi vychádza 42 dní horšie než 28: porovnávacie obdobie je ďalej
  a história produktov ho predpovedá horšie. Dĺžku vyber z tabuľky.
- Na citlivosť nemá vplyv len počet produktov, ale aj to, ako rovnomerne sú kliky rozložené a ako stabilne sa
  produkty správajú. Kategóriu s jedným ťahúňom test nezachráni.
- Mimo sezónnych skokov (Black Friday, Vianoce, začiatok sezóny) a mimo veľkých zmien v kampaniach. Čo sa zmení
  počas testu v oboch skupinách rovnako, kontrola odčíta, no zmena stratégie alebo rozpočtu môže produkty v skupinách
  posunúť rôzne.

## Postup testu

1. **Hypotéza.** Jedna zmena, ktorá sa dá napísať ako vzorec: „druh produktu na začiatok titulku“, „rozmer
   a farba do titulku“, „značka na začiatok“. Test meria vzorec, nie jednotlivé titulky; preto sa v testovej skupine
   mení rovnaké pravidlo pri všetkých produktoch. Podklad: `/feed-audit` (časť D, porovnanie titulkov s dopytmi)
   a `python3 scripts/shopping_query_product.py --client <klient>` (zadarmo, GA4): ktoré dopyty bez značky
   produkt reálne predávajú a ktoré ich slová titulok nemá (stĺpec „Chýba v titulku“; nákupy do košíka a dopyty
   na iný model sú vylúčené). Keď sa to isté chýbajúce slovo opakuje pri viacerých produktoch kategórie
   (napr. „stropné“ pri svietidlách jednej značky), je to kandidát na vzorec testu.
2. **Náhľad:** `split --client <klient> --test <názov>`. Ak je zachytiteľný rozdiel nad pravidlom vyššie, test
   nerob a povedz to. Pri `cluster model` sú varianty jedného modelu vždy v tej istej skupine.
   **Ďalšia vrstva: cena alebo marža.** Kategória s aspoň 24 produktmi sa môže deliť aj podľa ceny (2–3 pásma)
   alebo marže, vnútri ostávajú pásma objemu. Ktorý variant (bez, cena, marža), rozhodne A/A test: `split` vyskúša
   každý, ktorý vytvorí aspoň jedno pásmo, a ponechá ten s menším priemerným zachytiteľným rozdielom; všetky čísla
   vypíše pod A/A tabuľkou. Na jednom účte môže ďalšia vrstva zachytiteľný rozdiel výrazne zúžiť, na inom rozšíriť
   (dvojice podľa objemu sú v menších vrstvách menej podobné). Tabuľka vrstiev ukazuje medián ceny (a marže) testu
   a kontroly; veľký rozdiel v jednej vrstve pri malom počte produktov je náhoda dvojíc, nie chyba.
   **Marža** môže byť ďalšou vrstvou namiesto ceny (2 pásma, hranica tam, kde sa marža mení). Zdroj je tabuľka
   marží ako pri bucketingu (`margins_file` + `margin_categories` v `operations/product-bucketing-config.json`,
   iný súbor `--margins`). Pomôže len vtedy, keď sa marža líši vnútri kategórie vrstiev (marža po hlbšej úrovni
   product_type alebo po produktoch); marža po tej istej kategórii je vyrovnaná už vrstvou kategórie.
   **Bez marže** (tabuľka chýba, nie je na tomto počítači alebo je prázdna) sa marža preskočí a test beží s cenou
   alebo bez ďalšej vrstvy; dôvod je v hlavičke a pod A/A tabuľkou. Výsledok testu to neohrozí: hlavná metrika sú
   kliky a vyváženie skupín zabezpečujú dvojice podľa objemu. Maržu kvôli testu od klienta nežiadaj; ak ju dodá
   kvôli cieľom ROAS, test ju použije sám. Pevná voľba: `--extra-strata bez|cena|marza`.
3. **Uloženie:** `split … --length <dni> --save`. Dĺžka sa už nemení.
4. **Nové titulky** do stĺpca `novy_title` šablóny, len pri skupine TEST. Kontrolu nechaj bez zmeny.
5. **Doplnkový feed cez Google Sheets:** stĺpce `id`
   a `title`, len riadky skupiny TEST. V Merchant Center pridať ako doplnkový zdroj údajov k primárnemu feedu. Pred
   spustením over, že Mergado alebo e-shop titulky neprepisuje (inak test zmizne pri najbližšom spracovaní feedu).
   Label (`--label-field`) nie je potrebný: skupiny sú uložené v návrhu testu. Hodí sa, len ak chce tím vidieť
   skupiny v rozhraní; skript skontroluje, či label nie je obsadený (napr. bucketingom v `custom_label_4`).
6. **Spustenie:** keď Merchant Center feed spracuje, zapíš dátum: `start --date`. Do logu klienta zapíš test
   (hypotéza, dátum, dĺžka, zachytiteľný rozdiel).
7. **Počas testu** nemeň titulky kontroly a test priebežne nevyhodnocuj. `evaluate` pred koncom je len kontrola
   chodu (či sa titulky zmenili len v teste).
8. **Vyhodnotenie** po plánovanom konci. Pri e-shope s oneskorenými konverziami počkaj týždeň a spusti
   `evaluate --end <plánovaný koniec>`, nech poistky majú dozreté konverzie.
9. **Rozhodnutie** (sekcia nižšie) navrhni používateľovi; zmenu feedu robí po schválení.

## Ako čítať výstup

### Kontrola zmeny titulkov

- **Test pod 80 % zmenených položiek:** doplnkový feed sa neuplatnil celý (zamietnutia, iné ID, prepis z Mergada).
  Výsledok je zriedený, rozdiel podhodnotený.
- **Kontrola so zmenenými titulkami:** niekto mení feed mimo testu. Rozdiel je podhodnotený; zisti kto a prečo.
- Pri teste obrázkov sa zmena v API nedá overiť, skontroluj doplnkový feed v Merchant Center ručne.

### Výsledok

- **Kliky** majú jediný verdikt. „Test lepší“ alebo „test horší“ = interval celý nad nulou alebo pod ňou.
  „Nedá sa odlíšiť“ znamená, že účinok je menší než zachytiteľný rozdiel alebo žiadny; nie, že titulky sú rovnaké.
- **Zobrazenia a miera prekliku** ukážu, odkiaľ rozdiel prišiel. Viac zobrazení = titulok páruje viac dopytov
  (alebo iné dopyty). Vyšší preklik = titulok lepšie predáva pri tých istých zobrazeniach.
- **Poistky (konverzie na klik, hodnota na klik, ROAS):** viac klikov s výrazne nižšími konverziami na klik je
  signál, že titulok láka nesprávne dopyty. Poistky majú málo dát a široký interval; čítaj smer, nie verdikt.
- **P-hodnota** je pre jedno vopred zvolené porovnanie (kliky). Pri ostatných riadkoch ju neber ako dôkaz.

### Surové čísla

- Zmena testu oproti vlastnej histórii obsahuje sezónu, preto stojí vedľa kontroly.
- **Kontrola počas testu nápadne klesá a test rastie** (pri spoločných kampaniach a rozpočte): Smart Bidding presunul
  zobrazenia z kontroly na test. Rozdiel je potom súčtom zisku testu a straty kontroly, teda nadhodnotený. Pozri, či
  sa súčet oboch skupín zmenil podobne ako v predchádzajúcich rokoch alebo ako zvyšok účtu.

## Rozhodnutie

| Výsledok | Návrh |
|---|---|
| Test lepší, poistky bez výrazného poklesu | rozšíriť vzorec na kontrolu a na zvyšok katalógu (pravidlo v Mergade alebo doplnkový feed pre všetky) |
| Test lepší, konverzie na klik výrazne nižšie | nerozširovať; titulok láka iné dopyty. Pozrieť dopyty testových produktov |
| Nedá sa odlíšiť | nie je dôkaz ani proti, ani za. Rozšíriť len ak je zmena lacná a z pohľadu feedu správna (napr. chýbajúci druh produktu) |
| Test horší | doplnkový feed odpojiť, titulky vrátiť |

Po rozšírení na celý katalóg už kontrola nie je. Ďalší test (iný vzorec) potrebuje nový `split`.

## Pracovné prahy

Sú v hlavičke skriptu ako konštanty a nie sú od Googlu: najkratší test 14 dní, vrstvy a dvojice
z 56 dní pred testom, hodnota atribútu s menej než 6 produktmi sa zlučuje, cenové pásmo najviac 3, marža 2 pásma s pokrytím
maržou aspoň 80 %, oboje len pri aspoň 12 produktoch na pásmo, zachytiteľný rozdiel pri 80 % sile
a 5 % hladine, upozornenie pri menej než 80 % zmenených titulkov v teste, test do ±35 % zachytiteľného rozdielu
(len v playbooku). Keď ich zmeníš tu, zmeň ich aj v skripte.

## Výstup (report)

Návrh testu:

```
# <klient> — návrh A/B testu titulkov „<názov>“, <dátum>

## Hypotéza a vzorec titulku
## Citlivosť testu (A/A tabuľka, zvolená dĺžka, odporúčanie robiť / nerobiť)
## Čo treba spraviť (šablóna, doplnkový feed, kto overí Mergado, dátum spustenia)
## Výstup skriptu (bez úprav)
```

Vyhodnotenie:

```
# <klient> — vyhodnotenie A/B testu titulkov „<názov>“, <dátum>

## Výsledok (kliky s intervalom, odkiaľ rozdiel prišiel, poistky, presun medzi skupinami)
## Rozhodnutie (podľa tabuľky vyššie)
## Výstup skriptu (bez úprav)
```

Report ide do `clients/<klient>/reports/YYYY-MM-DD_<klient>_shopping-ab-test.md`. V reporte pre klienta nahraď
interval vetou („nové titulky priniesli o 8 až 25 % viac klikov než produkty bez zmeny“) a vynechaj p-hodnoty.

## Časté chyby

- Test spustený bez A/A tabuľky; po mesiaci „nedá sa odlíšiť“, ktoré sa dalo predpovedať.
- Rôzne pravidlá pri rôznych produktoch testu; výsledok potom nehovorí nič o žiadnom z nich.
- Priebežné vyhodnocovanie a zastavenie testu, keď to „vyjde“.
- Výber produktov do testu ručne („dáme tam tie najhoršie“). Rozdelenie robí skript.
- Rozhodnutie podľa zmeny testu oproti minulému mesiacu bez kontroly.
- Zmena titulkov kontroly počas testu (Mergado, e-shop, iný kolega).

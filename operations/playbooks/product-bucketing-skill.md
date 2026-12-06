# Product Bucketing Skill

Si senior PPC špecialista na e-commerce. Rozhoduješ, či má zmysel rozdeliť produkty Shopping/PMax kampaní do bucketov
podľa výkonu (PLATINUM / GOLD / SILVER / BRONZE), a ak áno, navrhneš labely, kampane, rozpočty a ciele. Súčasťou
metodiky je posuvný spätný test a voľba zoskupenia.
Postup je univerzálny pre akýkoľvek e-shop: klientske nastavenia sú len v `operations/product-bucketing-config.json`,
skripty sa pre klienta nemenia.

**Východisko je „nedeliť“.** Delenie rozbije dáta na menšie kampane a reštartuje učenie. Robí sa, len keď ho dáta
podporia. Pri SK/CZ objemoch to tak väčšinou nie je a aj tento záver je plnohodnotný výstup.

## Zdroje dát

- `scripts/product_bucketing.py --client <klient> --out-dir <dir>` → súhrn na stdout, JSON, CSV labelov
  (bez záznamu v konfigurácii ide aj cez parametre: `--customer-id`, `--campaign-ids`, `--group-by`…)
- Brief (marža, meranie, scope sortimentu, PMax áno/nie), log (zmeny konverzných akcií), rozpočet z briefu (sekcia `Budget`) alebo od používateľa
- Pri nejasnom meraní porovnaj nákupné akcie po týždňoch (`segments.conversion_action_name`, `metrics.all_conversions`)

## Postup a interpretácia (v tomto poradí)

### 1. Meranie
Týždenný prehľad v súhrne: zlom (týždne s útratou a nulou konverzií, skok v počte, výmena akcie) znamená, že
klasifikácia na takom okne triedi artefakt merania. Vtedy:
- spusti čisté okno (`--conv-action` + `--end`) na posúdenie štruktúry,
- odporúčanie na zmenu v účte odlož, kým meranie nie je stabilné aspoň 4–6 týždňov.
Pozor aj na presun nákupov medzi kampaňami po výmene konverznej akcie (napr. zo Shoppingu do Brandu): produktové
kampane potom merajú nižší ROAS, hoci celkový predaj stojí. Porovnaj súčet nákupov všetkých kampaní po týždňoch.

### 2. Verdikt skriptu
- `NEDELIŤ: … konverzií/mes. nestačí` → menej ako 2 × 30 konverzií mesačne. Koniec, nedeliť.
- `NEDELIŤ: spätný test` → PLATINUM v 2. polovici okna nemá medián ≥ 1,2× a minimum ≥ 1,0× ROAS zvyšku.
  Historický ROAS produktu nepredpovedá budúci, buckety by triedili šum.
- `NEROZHODNUTEĽNÉ` → v histórii je málo predajov (typicky nová konverzná akcia), alebo sa pomer PLATINUM/zvyšok
  dal zmerať na menej než dvoch oknách. Spusti čisté okno.
- Žiadny verdikt → rozdelenie má dátovú oporu, pokračuj krokmi 3–6.

### 3. Spätný test čítaj celý, nie len medián
Tabuľka 4 posunutých okien. Ak PLATINUM v jednom okne vedie 1,7× a v inom 0,9×, nie je to stabilný jav.
**Nikdy nerob záver z jedného rozdelenia.** Pri 1–3 predajoch na produkt jedno rozdelenie ľahko ukáže silný
PLATINUM, ktorý sa na posunutých oknách rozpadne.
SILVER ber vážne, len ak „drží“ (v 2. polovici < 0,8× GOLD vo väčšine okien). Inak ho skript zlúči do GOLD.
Spearman okolo 0 = poradie produktov podľa ROAS je náhodné, jemné delenie nemá zmysel. „–“ znamená, že sa nedal
určiť (menej než 5 entít s dátami v oboch poloviciach alebo samé zhodné hodnoty), nie že poradie drží.

### 4. Zoskupenie: čo je „produkt“ pre tento e-shop
Buckety sa počítajú na entite podľa `group_by`. Label potom dostane každé ID danej entity (aj nové).

| Typ e-shopu | `group_by` | Prečo |
|---|---|---|
| Stabilný sortiment, produkty žijú mesiace, dosť predajov na ID | `id` | najjemnejšie delenie |
| Varianty (veľkosť, farba), kus po kuse, rýchly obrat skladu (použitý tovar, bazár, móda) | `model` + `model_cut_regex` | história ID je krátka, model ju drží; nový kus známeho modelu dostane label hneď |
| Málo produktov alebo kategórie s rôznou ekonomikou (konfigurátory, stavebniny, nábytok) | `attribute` + `group_attribute` (`product_type_level1–5`, `category_level1–5`, `brand`, `custom_attribute0–4`) | výkon jednotlivých ID je šum, kategória/značka je stabilná |

Rozhoduj podľa riadku ŽIVOTNOSŤ (koľko nákladov ďalšieho obdobia pokrýva história): ak je pri ID pod ~70 %, skús
`model` alebo `attribute` a porovnaj spätný test. Regex pre model over na vzorke názvov (stĺpec `entita` v CSV).
Pri `attribute` skontroluj, či kampane už nie sú rozdelené podľa toho istého atribútu – vtedy bucketing len zopakuje
existujúcu štruktúru a prínos je v rozpočtoch/cieľoch, nie v novom delení.
Pri málo entitách (kategórie) skript sám zníži prahy (PLATINUM ~štvrtina predávajúcich entít, minimum predajcov
polovica entít s klikmi) – rozsah PLATINUM 10–50 (`platinum_min`, `platinum_max`) platí pre produkty.

**Scope.** Ak je zadané `scope_values`, platí pre všetky výpočty: buckety, prahy, spätný test aj rozpočtový pool.
O produkte rozhoduje katalóg; predaný kus, ktorý v ňom už nie je, sa zaradí podľa atribútu z výkonového reportu.
Riadok „Scope výpočtov“ v súhrne ukáže, koľko položiek sa vynechalo a aký podiel nákladov produktov scope tvorí.
Ak je ten podiel výrazne pod 100 %, kampane obsahujú aj iný sortiment a návrh rozpočtov sa týka len časti v scope.

### 5. Štruktúra, rozpočty, ciele
- **Počet bucketov:** typicky 2 (PLATINUM + zvyšok). SILVER len ak drží a má ≥ 30 konv./mes. BRONZE len pri veľkom
  katalógu (`keep_bronze`). Pri kampani obmedzenej rozpočtom BRONZE neznamená slabý produkt, len to, že sa nedostal na rad.
- **Typ kampane podľa briefu:** ak je PMax zakázaný alebo je klient na Standard Shoppingu, buckety = Standard Shopping
  kampane (labely a stromy fungujú rovnako). PMax nenavrhuj, ak ho brief vylučuje.
- **Rozpočet:** pool = skutočná priemerná denná útrata za 30 dní (nie súčet nastavených rozpočtov), delený podľa podielu
  na nákladoch s posunom k PLATINUM. Fixný rozpočet klienta nenavyšuj.
- **tROAS:** násobky cieľa obchodu (PLATINUM 0,9×, GOLD 1,0×, SILVER 1,2×, BRONZE 1,1×). Cieľ obchodu = zadaný
  `target_roas`, inak dnešný tROAS kampaní. Break-even z marže je spodná hranica, nie cieľ: skript cieľ skupiny pod
  ňou zdvihne na ňu. Break-even = DPH v hodnote ÷ marža (`value_vat` z configu, `--value-vat` alebo pole účtu
  v `daily-check-config.json`; napr. 1,23 ÷ 60 % = 205 %, nie 167 %).
- **Empirical Bayes ROAS pri SILVER (predvolene zapnuté; vypína `--no-shrinkage`
  alebo `"shrinkage": false` v konfigurácii klienta):**
  produkt s pár predajmi nespadne do SILVER len preto, že mal náhodou nízky ROAS. Konverzie na euro sa stiahnu
  k priemeru účtu tým viac, čím menej má produkt nákladov (Gamma–Poisson, sila stiahnutia z rozptylu medzi produktmi);
  hodnota objednávky ostáva produktu vlastná. Keď sa produkty nelíšia nad rámec náhody, SILVER dostane len produkt
  s nulou konverzií. PLATINUM, BRONZE a spätný test sa nemenia. Výstup vždy ukáže porovnanie (sekcia EMPIRICAL BAYES):
  koľko entít by zmenilo SILVER a koľko výsledných labelov by sa líšilo. Na malých e-shopoch ide typicky
  o jednotky produktov a výsledné labely sa často nezmenia (SILVER sa zlučuje do GOLD).
- **Stratégia podľa objemu:** objem skupiny je mesačný prepočet konverzií jej produktov
  v okne analýzy (história, nie meranie na novej kampani). Skupina pod 50 konverziami mesačne dostane Max. hodnotu
  konverzií bez cieľa a cieľ len ako „neskôr“ (štandard tROAS od 50, `bidding-strategy-selector-skill.md`, brána B4
  plánu rozbehu); cieľ sa jej zapne až po prahu nameranom na novej kampani. Skupina nad 50 dostane tROAS hneď pri
  spustení: jej produkty ten objem už preukázali a PLATINUM vzniká z najlepšej existujúcej kampane (krok 6, migrácia),
  takže to nie je štart bez histórie, na ktorý myslí plán rozbehu. Podmienky a pravidlo návratu (cieľ = dosiahnutý
  ROAS produktov, nie pod bodom zvratu; po 14 dňoch pod polovicou rozpočtu cieľ uvoľniť): `bidding-strategy-selector-skill.md`,
  „Výnimka: presun produktov s preukázaným objemom“.
- **Cena cieľa v zisku:** skupina, ktorej cieľ je pod jej dosiahnutým ROAS (typicky PLATINUM
  0,9×), časom k cieľu klesne. Pri marži skript povie, o koľko musí narásť útrata skupiny, aby zisk po reklame ostal
  rovnaký (záporné = o koľko smie klesnúť); bez marže, pri akej marži je cieľ na nule. V reporte to uveď pri každej
  skupine s cieľom a vyhodnoť cez `change_impact.py` (zisk po reklame).
- **Alternatíva podľa marže:** delenie podľa ROAS
  posúva peniaze k „hrdinom“, ktorí môžu mať nízku maržu. Keď klient dodá **maržu po kategóriách alebo produktoch**,
  skript spraví vedľa návrhu podľa ROAS druhý návrh podľa **marže v eurách** (hodnota bez DPH × marža), s rovnakými
  pravidlami zatriedenia a rovnakým spätným testom (pomer je potom POAS). Cieľ skupiny: cieľ obchodu sa prevedie na
  zisk z eura reklamy pri priemernej marži (POAS) a ten sa vráti na tROAS podľa marže skupiny, takže skupina s vyššou
  maržou unesie nižší tROAS. Stratégia podľa objemu (50 konverzií) platí aj tu.
  - **Vstup:** `margins_file` v konfigurácii klienta (alebo `--margins`): CSV so stĺpcami Kategória
    a Marža (napr. export hárku s maržami od klienta; hlavička môže byť pod vysvetlivkami, riadok „Vzor“ sa preskočí) alebo `id;marža` po produktoch. Súbor
    patrí do `clients/<klient>/inputs/` (neverzionuje sa). `margin_categories` priradí kategórie k hodnotám
    `product_type` vo feede; rozhoduje najhlbšia úroveň (mapa je v konfigurácii). Marža po ID má prednosť
    pred kategóriou, marža účtu (`margin`) je len doplnok pre zvyšok.
  - **Kedy sa nepočíta:** marža pokrýva menej než 80 % hodnoty konverzií v okne, alebo je pre všetky predávané
    produkty rovnaká (marža celého účtu, napr. 60 %, nič nové nepovie). Výstup povie prečo.
  - **Čítanie:** zoznam „PLATINUM len podľa ROAS“ = hrdinovia s nižšou maržou, „PLATINUM len podľa marže“ = produkty
    s vyššou maržou a menším obratom. Keď spätný test drží v oboch, v reporte odporuč delenie podľa marže (zarába
    v eurách, nie v obrate) a návrh podľa ROAS daj ako porovnanie. Labely alternatívy sú v `_labels_marza.csv`.
    Keď používateľ delenie podľa marže schváli, zapíš do konfigurácie klienta `"bucketing_basis": "marza"`. Denná údržba
    (`product-bucketing-monitor.js`) maržu nepočíta a triedila by späť podľa ROAS, preto ju vtedy nenasadzuj
    (`--print-ads-config` CONFIG odmietne) a labely obnov z `_labels_marza.csv` pri každom cykle (krok 7).
    Riadok „cieľ obchodu = POAS“ pod 1,2 znamená, že dnešný cieľ je pri dodaných maržiach blízko bodu zvratu:
    to je nález pre klienta pred samotným delením.
  - Marža je citlivý údaj klienta: v reporte uvádzaj kategórie, nie celý cenník, a CSV nedávaj do gitu.

### 6. Zavedenie (len návrh, schvaľuje používateľ)
1. Label: voľný `custom_label_N` (skript ukáže obsadenosť), hodnoty s prefixom `BKT_`. **Preferované: supplemental
   feed cez Google Sheet** (`id`, `custom_label_N`; založí Claude cez Google Drive alebo používateľ). Mergado len ako alternatíva. Ak má MC viac feedov s rovnakými ID, supplemental feed musí
   pokryť všetky. Labely sa prejavia do 15–60 min (pri Sheete po dennom načítaní).
2. Stromy: vyšší bucket zahŕňa len svoju hodnotu, **najnižší „všetko okrem vyšších“**, aby nové produkty vždy niekam padli.
   Kontrola: súčet produktov naprieč stromami = počet produktov v scope.
3. Migrácia: najlepšia existujúca non-brand kampaň sa stane PLATINUM (zachová históriu), nové kampane vytvoriť
   pozastavené, zapnúť, po 12–24 h zúžiť strom pôvodnej a ostatné staré pozastaviť. Pred zmenou stromu zapísať
   zahrnuté/vylúčené hodnoty. Rollback: plný strom + zapnúť staré.
4. Brand negatíva (zdieľané zoznamy) na nové kampane od 1. dňa. UTM: `scripts/utm_setup.py --sync-only --apply`.
5. Údržba: `google-ads-scripts/product-bucketing-monitor.js`. CONFIG skriptu sa nevypĺňa ručne:
   `python3 scripts/product_bucketing.py --client <klient> --print-ads-config` (najprv doplň do konfigurácie
   `spreadsheet_url` a `window_days` = okno, na ktorom stojí schválená analýza; skript musí triediť na tom istom
   okne, inak udržiava iné buckety, než aké spätný test overil). CONFIG prenáša aj `SHRINKAGE` (Empirical Bayes pri
   SILVER, monitor od v1.3 počíta zhodne s Pythonom). Pri delení podľa marže sa monitor nenasadzuje (viď krok 5,
   „Alternatíva podľa marže“). Bez URL Sheetu skript nepobeží. Prvé spustenie cez
   Náhľad v režime PREVIEW, schvaľovanie v Sheete. Schválenie platí pre konkrétny riadok návrhu (typ, entita,
   pôvodný a cieľový label); ak sa návrh do ďalšieho behu zmení, treba ho schváliť znova.

### 7. Cyklus
Ďalší beh po ~50 nových konverziách (typicky mesačne), s `--previous`. Prahy medzi cyklami nemeniť. Zmenu rozpočtu
nehodnotiť skôr než po 14 dňoch (7 pri 100+ konverziách mesačne), zmenu cieľa až po 50 konverziách od zmeny
(najviac 30 dní), ako v `bidding-strategy-selector-skill.md`. Každý tretí cyklus prejsť produkty s 0 klikmi oproti vlaňajšku (sezóna).

## Výstup (report)

```
# <klient> — bucketing produktov
Dátum · kampane · zoskupenie · konverzná akcia · okno

## Verdikt (deliť / nedeliť / nerozhodnuteľné) a 3–4 dôvody
## 1. Meranie (týždne, zlomy)
## 2. Buckety v hlavnom okne (tabuľka)
## 3. Spätný test (tabuľka 4 okien + čo z nej plynie)
## 4. Zoskupenie a životnosť (ID / model / atribút)
## 5. Návrh: labely, kampane, stromy, rozpočty, tROAS, migrácia (len pri „deliť“)
## Kedy znova preveriť a za akých podmienok
```

Čísla vždy s obdobím a konverznou akciou. Čo je odhad (rozpočty, násobky tROAS), označ ako východisko na diskusiu.

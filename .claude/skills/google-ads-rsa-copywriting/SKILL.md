---
name: google-ads-rsa-copywriting
description: Tvorba Responsive Search Ads (RSA) reklamných textov pre Google Ads — 15 nadpisov a 4 popisy. Pokrýva zber kontextu (produkt, KW, CTA, USP), dve matricové šablóny (E-commerce a Služby/B2B), Hormoziho rovnicu hodnoty, prísne počítanie znakov (max 30/90), pinning stratégiu (default bez pinov, viac assetov na pozíciu, pin kvôli relevantnosti pokrýva všetky hlavné slová), dynamické vkladanie kľúčových slov (DKI) so slovenskými pravidlami skloňovania, message match a pravidlá Quality Score. Použi vždy, keď používateľ žiada "napíš RSA", "napíš reklamné texty", "texty pre Google Ads", "nadpisy pre reklamu", "popisy pre reklamu", "ad copy", "RSA texty", "texty do Ads", "napíš nadpisy", "dynamické vkladanie kľúčových slov", "keyword insertion", "DKI", alebo keď Search skill deleguje na RSA copywriting. Spúšťa sa aj keď používateľ chce zlepšiť Ad Strength, má slabý CTR a chce otestovať nové texty.
---

# Google Ads — RSA Copywriting (Reklamné texty)

Skill na tvorbu Responsive Search Ads (RSA) pre Google Ads. Cieľom je napísať **15 unikátnych nadpisov a 4 popisy** s maximálnou variabilitou, pokrytím všetkých predajných uhlov a prísnym dodržaním znakových limitov.

## Ako tento skill používať

**POVINNÝ KROK: Najprv zber kontextu** — bez týchto vstupov nepiš žiadne texty. Ak má klient `clients/<klient>/brief.md`, prečítaj ho ako prvý: produkt, USP, CTA, čísla a segment ber z neho a z účtu. Pýtaj sa len na vstupy, ktoré tam chýbajú, a čakaj na odpovede:

1. **Produkt / Služba + URL** — čo presne predávame / ponúkame? URL landing page (ak je k dispozícii)?
2. **Kľúčové slová reklamnej skupiny** — aké je **primárne** KW a aký je **celý zoznam KW** v tejto skupine? (Ak je účet dostupný cez API, zoznam si vytiahni sám z `ad_group_criterion` — nepýtaj sa naň zbytočne.)
3. **Hlavné CTA** — čo má používateľ urobiť? (kúpte, zavolajte, stiahnite, rezervujte...)
4. **Čísla, zľavy, štatistiky** — existuje konkrétna cena, zľava, počet zákazníkov, hodnotenie, garancia?
5. **Segment** — je to **e-commerce** (predaj produktov) alebo **služby/B2B** (leady, dopyty, konzultácie)?
6. **Typ skupiny** — je to **generická/produktová** skupina, **brandová**, alebo **konkurenčná**? (Rozhoduje o tom, či je DKI vôbec prípustné — viď 7.4.)
   Každý typ má inú úlohu textov:
   - **Brandová:** potvrdiť, že človek našiel správnu firmu (názov ako v briefe, oficiálny web, kontakt, prečo kúpiť
     priamo u nás), nie presviedčať od nuly.
   - **Generická / produktová:** pomenovať potrebu z kľúčového slova a povedať, prečo práve my (fakty z briefu).
   - **Konkurenčná:** ponúknuť alternatívu a to, v čom sme iní; **meno konkurenta do textu nepíš** (ochranná známka,
     sťažnosť vlastníka vedie k zamietnutiu, v EÚ aj k právnemu riziku) a neporovnávaj ho tvrdením, ktoré nevieš
     doložiť.

Bez vstupov č. 1–3 nepiš nič. Čísla (bod 4) sú silné — ak ich klient nemá, opýtaj sa prečo a navrhni alternatívu (napr. "Vyskúšajte zadarmo 14 dní").

**Body 2 (celý zoznam KW) a 6 sú povinné len ak sa uvažuje o DKI.** Bez nich sa checklist v 7.6 nedá vyhodnotiť — vtedy DKI **nenavrhuj vôbec** a povedz, že na jeho posúdenie chýba zoznam KW. Nikdy ho neodhaduj z jedného kľúčového slova.

---

## 1. Pravidlá a limity (prísne, bez výnimiek)

| Prvok | Limit | Bezpečný cieľ |
|---|---|---|
| **Nadpis** | max 30 znakov | max 27 znakov |
| **Popis** | max 90 znakov | max 85 znakov |
| **Počet nadpisov** | 15 (povinných) | 15 — viac kombinácií na testovanie; menej nadpisov môže znížiť silu reklamy (sekcia 9) |
| **Počet popisov** | 4 (povinných) | 4 |

**Za každý nadpis a popis uveď počet znakov v zátvorkách** — napr. `Zimné bundy (12)`. Ak text prekročí limit, označ ho a navrhni skrátenie. Počty nepíš odhadom: pred odovzdaním ich overí `scripts/rsa_lint.py` (sekcia 8, „Kontrola skriptom“).

**Ďalšie pravidlá:**
- **Žiadne opakovanie** — každý nadpis musí komunikovať iné posolstvo. Google penalizuje duplicitný obsah a znižuje Ad Strength.
- **Každý popis musí fungovať samostatne** — Google ich mixuje náhodne. Každý musí dávať zmysel bez kontextu ostatných.
- **Message Match** — sľub v reklame musí byť okamžite viditeľný na landing page. Ak landing page neobsahuje to, čo reklama sľubuje, Quality Score klesne.
- **Diakritika je OK** — na rozdiel od naming konvencií, v reklamných textoch diakritiku použi (slovenský zákazník číta slovensky).
- **Keyword Insertion (DKI)** — dynamické vkladanie kľúčového slova má vlastnú sekciu 7. Relevantnosť dvíha viac než statické nadpisy aj piny, v slovenčine má však **tvrdé pravidlá** (skloňovanie). Posúď ho v každej skupine s viacerými variantmi jednej témy, nikdy ho nepouži bez prejdenia checklistu v sekcii 7.
- **Odpočet** (akcia s koncom) — `{COUNTDOWN(yyyy-MM-dd HH:mm:ss,dni)}` (časové pásmo hľadajúceho) alebo
  `{GLOBAL_COUNTDOWN(…)}` (pásmo účtu); `dni` = koľko dní pred koncom sa začne zobrazovať, predvolene 5. Do dĺžky
  ráta **8 znakov**, tak ho uveď aj v počte v zátvorke (`Akcia končí o {COUNTDOWN(2026-12-24 23:59:59,5)} (22)`).
  Funguje len v RSA (a textových reklamách, DSA), **nie v PMax ani Demand Gen**. Nechaj aspoň 3 nadpisy bez odpočtu,
  nadpis s odpočtom nepinuj a po konci akcie ho vymeň (Google, answer/6193743). Lint skontroluje formát, dátum aj tieto
  pravidlá.

**Redakčné zásady Googlu** (porušenie znamená zamietnutú reklamu):
- **Interpunkcia a symboly:** žiadne opakované znamienka („!!"), žiadne symboly na upútanie pozornosti, žiadne emoji. Hviezdička je povolená pri hodnotení („5* hotel") alebo ako odkaz na zákonné podmienky.
- **Výkričník:** v nadpise ho nepoužívaj, v popisoch najviac jeden. Zásady zakazujú interpunkciu, ktorá neslúži svojmu účelu; menovitý zákaz výkričníka v nadpise v nich dnes nie je, Google ho však pri textových reklamách dlhodobo odmietal.
- **Veľké písmená:** žiadne slová VEĽKÝMI na zdôraznenie („ZADARMO"). Skratky a názvy značiek sú v poriadku.
- **Náhrady písmen a rozostupy:** nie „z1ava", „Z Ľ A V A" ani „Z.Ľ.A.V.A".
- **Telefónne číslo** do textu reklamy nepatrí, patrí do assetu Telefonát (skill `google-ads-search-assets`).
- **Opakovanie:** to isté slovo či fráza opakované v jednom texte alebo naprieč assetmi je porušenie zásad, nie len slabý štýl.
- **Pravopis a zrozumiteľnosť:** text musí byť gramaticky správny a dávať zmysel. Pri DKI to rozhoduje skloňovanie (sekcia 7.3).
- **Superlatívy** („najlepší", „č. 1", „najlacnejší") píš len vtedy, keď ich landing page dokladá.

**Pravidlo tvrdení (z čoho smie byť riadok):**
- Číslo, cena, zľava, hodnotenie, ocenenie, záruka, lehota či výsledok smie byť v texte len vtedy, keď ho už
  hovorí klient: schválené reklamy a assety v účte, brief, alebo landing page (prečítaná cez WebFetch, alebo vložená
  používateľom). Inak riadok označ **[overiť]** a opýtaj sa. Nevymýšľaj ani „zaokrúhlené“ čísla.
- **Landing page prečítaj** (WebFetch na URL reklamy): nadpis H1, podnadpisy H2, title a meta description sú to,
  čo stránka sľubuje. Ak ju prečítať nejde (ochrana proti robotom, stránka sa skladá až v prehliadači), napíš to
  a fakty ber len z účtu a briefu.
- **Pokrytie kľúčových slov:** tri kľúčové slová skupiny s najviac konverziami (inak klikmi) musia mať každé
  aspoň jeden nadpis, ktorý obsahuje všetky ich slová (poradie a predložky nerozhodujú; slovo nad 30 znakov stačí
  bez jedného slova). Najmä pri slove s podpriemernou relevantnosťou reklamy (`scripts/quality_score.py`, časť 4).
- **Zobrazené cesty** (path1, path2): po 15 znakov, bez diakritiky a medzier (pomlčka), pomenúvajú službu alebo
  produkt a prípadne miesto z cielenia skupiny, nikdy odhadnuté mesto. Napr. `klimatizacie` / `do-bytu`.
  Počet znakov uveď ako pri nadpisoch.

---

## 2. Matica nadpisov — E-commerce

Pre e-commerce klientov (predaj fyzických produktov, eshopy) štruktúruj 15 nadpisov presne podľa tejto matice. Ku každému uveď kategóriu a počet znakov.

| # | Kategória | Čo písať | Príklad |
|---|---|---|---|
| 1 | **KW — Zacielenie** | Primárne kľúčové slovo, ideálne v nominatíve | Zimné bundy |
| 2 | **Značka** | Názov e-shopu / brandu | Oficiálny e-shop Svetloshop |
| 3 | **USP 1 — Vlastnosť** | Kľúčová fyzická vlastnosť produktu | Odolné voči vetru a vode |
| 4 | **USP 2 — Prínos** | Čo zákazník ZÍSKA (benefit, nie feature) | Udržia vás v suchu a teple |
| 5 | **USP 3 — Praktickosť** | Pohodlie, ľahkosť, jednoduchosť použitia | Skladné a veľmi ľahké |
| 6 | **Doprava / Servis** | Doprava, vrátenie, doručenie | Doprava zadarmo nad 50 € |
| 7 | **Emócie** | Pocit z produktu, identita, životný štýl | Pre čistú radosť z jazdy |
| 8 | **Social Proof** | Počet zákazníkov, hodnotenie, recenzie | 4.8★ od 2 000+ zákazníkov |
| 9 | **Zákaznícky servis** | Pomoc pri výbere, poradenstvo, kontakt | S výberom poradíme |
| 10 | **Averzia k strate** | Obmedzená dostupnosť, výpredaj, bestseller | Nezmeškajte naše bestsellery |
| 11 | **Aktuálnosť / Novinka** | Nová kolekcia, nový model, sezóna | Zbrusu nové modely 2026 |
| 12 | **Dôvera / Technológia** | Certifikát, materiál, technológia | S technológiou GORE-TEX |
| 13 | **CTA 1 — Transakčná** | Priama výzva na nákup so stimulom | Kúpte dnes, zľava až 30 % |
| 14 | **CTA 2 — Objavovacia** | Pozvánka na prehliadanie / výber | Objavte celú kolekciu |
| 15 | **Číslo / Štatistika** | Konkrétne číslo — variácie, veľkosti, roky | V 10 farebných kombináciách |

---

## 3. Matica nadpisov — Služby / B2B / Lead Gen

Pre klientov predávajúcich služby, B2B riešenia alebo zbierajúcich leady. Iná štruktúra — tu nie je produkt, ale **riešenie problému a dôvera**.

| # | Kategória | Čo písať | Príklad |
|---|---|---|---|
| 1 | **KW — Zacielenie** | Primárne kľúčové slovo, typ služby | Klimatizácie Bratislava |
| 2 | **Značka / Meno** | Názov firmy alebo meno špecialistu | Klimaservis |
| 3 | **Hlavný benefit** | Čo zákazník ZÍSKA, nie čo poskytujeme | Príjemný chlad aj v lete |
| 4 | **Jedinečnosť** | Čím sa líšime od konkurencie | 15 rokov skúseností |
| 5 | **Dostupnosť** | Lokalita, čas, ako sa dostať | Montujeme aj v sobotu |
| 6 | **Proces / Jednoduchosť** | Ako to funguje, aké ľahké je začať | Objednajte obhliadku online |
| 7 | **Výsledok / Premena** | Konkrétny výsledok, nie vágny sľub | Montáž hotová za 1 deň |
| 8 | **Social Proof** | Hodnotenie, počet klientov, ocenenie | 4.9★ na Google Maps |
| 9 | **Dôvera / Certifikát** | Certifikácia, garancia, záruka | Certifikovaní technici |
| 10 | **Urgency / Dostupnosť** | Voľné termíny, naliehavosť | Voľné termíny tento týždeň |
| 11 | **Riešenie problému** | Priamy odkaz na boľavé miesto zákazníka | Horúčavy v byte? Pomôžeme |
| 12 | **Cena / Hodnota** | Cena, bezplatná konzultácia, zdarma | Obhliadka zadarmo |
| 13 | **CTA 1 — Priama** | Výzva na kontakt alebo rezerváciu | Zavolajte nám dnes |
| 14 | **CTA 2 — Mäkká** | Neinvazívna výzva pre fázu zvažovania | Zistite viac o montáži |
| 15 | **Číslo / Štatistika** | Konkrétny dôkaz výsledku alebo rozsahu | 500+ namontovaných zariadení |

---

## 4. Šablóna popisov (4 kusy)

Každý popis má max **90 znakov** (bezpečný cieľ 85). Každý musí fungovať samostatne.

| # | Čo pokryť | Štruktúra |
|---|---|---|
| **Popis 1** | Hlavný benefit + CTA | [Problém/situácia zákazníka] → [Riešenie/benefit] + [CTA]. |
| **Popis 2** | Social proof + dôvera | [Číslo/štatistika] + [Dôvod dôvery] + [CTA alebo ponuka]. |
| **Popis 3** | Vlastnosti + diferenciácia | [Kľúčové vlastnosti] + [Čím sa líšime] + [Podmienka / výzva]. |
| **Popis 4** | Urgency / Ponuka | [Časovo alebo množstevne obmedzená ponuka] + [CTA]. |

**Naliehavosť len s reálnym dátumom alebo limitom.** „Akcia do 30. 11.“, „posledné kusy“ či „len tento týždeň“ smú byť
v nadpise aj popise len vtedy, keď dátum konca alebo limit uvádza landing page alebo sekcia „Fakty pre reklamy“ v briefe.
Inak je popis 4 ponuka bez naliehavosti (dostupnosť, doprava, výzva k akcii); vymyslené „len teraz“ znižuje dôveru
a je to tvrdenie bez podkladu. Pri texte s dátumom zapíš pri nasadení termín na jeho odstránenie, aby po konci akcie
nebežal: `python3 scripts/terminy.py add --date <deň po konci> --client <klient> --what "RSA: odstrániť text akcie
„…“ (skupina …)" --source "clients/<klient>/ads/<súbor>.md"`.

**Tip pre popisy:** popis = rozšírenie toho, čo nadpis len naznačil. Kde nadpis hovorí "Doprava zadarmo nad 50 €", popis môže rozviesť: "Objednajte do polnoci, doručíme zajtra. Vrátenie do 30 dní bez otázok."

---

## 5. Hormoziho rovnica hodnoty (pozadie)

Texty stoja na tejto psychologickej rovnici. Každý nadpis by mal zvyšovať čitateľ alebo znižovať menovateľ:

```
Hodnota = (Vysnívaný výsledok × Pravdepodobnosť úspechu)
          ─────────────────────────────────────────────
          (Časové zdržanie × Námaha a obeta)
```

| Pilier | Čo robí | Príklad nadpisu |
|---|---|---|
| ↑ Vysnívaný výsledok | Ukazuje konečný benefit | "Príjemný chlad celé leto" |
| ↑ Pravdepodobnosť úspechu | Buduje dôveru, social proof | "500+ spokojných zákazníkov" |
| ↓ Časové zdržanie | Sľubuje rýchlosť výsledku | "Montáž do 7 dní" |
| ↓ Námaha a obeta | Uľahčuje prvý krok | "Objednajte sa za 2 minúty" |

Pokry všetky štyri piliere naprieč 15 nadpismi — to zaručuje psychologickú komplexnosť RSA.

---

## 6. Pinning stratégia

> ## ⛔ Statické nadpisy: default BEZ PINOV
>
> Štandardný RSA výstup **nemá pripnutý žiadny statický nadpis**. Relevantnosť reklamy (zložka Quality Score) dvíha
> nadpis s kľúčovým slovom a hlavne DKI (sekcia 7), nie pin statického nadpisu. Pin je výnimka, ktorú treba obhájiť
> (6.5), a keď pripínaš kvôli relevantnosti, nadpisy na pozícii 1 musia pokryť **každé hlavné slovo skupiny** (6.4).
> **DKI nadpis** sa pri podpriemernej relevantnosti pripína na pozíciu 1 spolu s dvoma statickými nadpismi (7.4).

### Prečo

Zdôvodnenie stojí na počte kombinácií (6.2), sile reklamy (6.6) a na porovnaní zložiek Quality Score nebrandových
slov naprieč väčším počtom účtov (dnešné nadpisy, len čítanie). Orientačný podiel slov s relevantnosťou reklamy
nad / pod priemerom:

| Slovo | Nad priemerom | Pod priemerom |
|---|---:|---:|
| v pripnutom **statickom** nadpise | 40 % | 31 % |
| v nepripnutom statickom nadpise, skupina bez pinu a bez DKI | 40 % | 34 % |
| **mimo pripnutého statického nadpisu** | **10 %** | 61 % |
| v žiadnom nadpise, skupina bez pinu a bez DKI | 5 % | 87 % |
| skupina s **DKI**, nepripnutým | **57 %** | 15 % |
| skupina s **DKI pripnutým** na pozíciu 1 | **87 %** | 2 % |

V rámci toho istého účtu:
- **Statický pin relevantnosť slova v ňom nezvýšil:** medián +5 p. b., v časti účtov horšie. Taký rozdiel vznikne
  aj náhodou, keby pin nerobil nič.
- **Statický pin škodí ostatným slovám skupiny:** vo väčšine účtov horšie, medián −13 p. b. Pripnutý nadpis obsadí prvé
  miesto vždy a nadpis s iným slovom sa tam dostane menej. Preto pin musí pokryť každé hlavné slovo (6.4).
- **DKI zvyšuje relevantnosť:** nepripnuté DKI oproti statickým nadpisom lepšie vo väčšine účtov, medián +28 p. b.,
  CTR 1,25×. Pripnuté DKI oproti nepripnutému ešte lepšie, medián +34 p. b., ale CTR 0,83×.
- Je to pozorovanie, nie experiment, a pri DKI stojí na malom počte účtov. Efekt po zmene vždy zmeraj
  (6.4, krok 5).

### 6.1 Koľko nadpisov sa vôbec zobrazí

Google zobrazí **2 alebo 3 nadpisy**, nie 15. Tretí nadpis (a druhý popis) nie je zaručený na žiadnom zariadení: podľa Googlu sa zobrazí, keď predpokladá lepší výkon alebo keď je naň miesto.

| Zobrazené nadpisy | Kedy typicky |
|---|---|
| **3 nadpisy** | širšia obrazovka a dosť miesta |
| **2 nadpisy** | úzka obrazovka (mobil), dlhé nadpisy, alebo keď Google tretí nezaradí |

Počet teda nie je pevne daný zariadením, len s ním súvisí. Toto je celý dôvod, prečo je pinning nebezpečnejší, než sa zdá — pinnuté pozície zaberajú z toho mála, čo je k dispozícii.

### 6.2 Čo pinning reálne stojí (aritmetika)

Pri 15 nadpisoch:

| Konfigurácia | Kombinácie pri 3 zobrazených nadpisoch | Pri 2 zobrazených |
|---|---|---|
| **Bez pinov** | rádovo tisíce | stovky |
| Pin na poz. 1 (1 asset), zvyšok voľný | stovky | desiatky |
| Pin na poz. 1 (**3 assety**), zvyšok voľný | stovky | desiatky |
| Pin poz. 1 + poz. 2 (po **3 assetoch**) | 81 (3 × 3 × 9) | 9 (3 × 3) |
| ❌ **Pin poz. 1 + poz. 2 (po 1 assete)** | **13** (rotuje len 3. slot) | **1** — žiadne testovanie |

Počet kombinácií na pinnutých pozíciách je súčin počtu assetov na nich. Dva piny samy osebe neznamenajú jedinú reklamu, rozhoduje, koľko assetov na každej pozícii je.

> ⚠️ **Kombinácia „jeden pin na pozíciu 1 + jeden pin na pozíciu 2" je najhorší bežný setup.**
> Všade, kde Google zobrazí len 2 nadpisy (typicky mobil), existuje **jediná možná reklama** — Google nemá
> čo optimalizovať a **zvyšných 13 nadpisov sa tam nezobrazí**. Pri 3 nadpisoch rotuje len tretí slot.
> Je to RSA, ktorá sa správa ako statická reklama, pričom platíš za písanie 15 nadpisov.

### 6.3 Ak už pinnuješ: pinnuj VIAC assetov na tú istú pozíciu

Toto je najdôležitejšie pravidlo celej sekcie a najčastejšie sa naň zabúda.

Pin neznamená „jeden nadpis na jednu pozíciu". Na tú istú pozíciu môžeš pripnúť **viac nadpisov naraz** — Google medzi nimi rotuje, ale garantuje, že v danom slote bude vždy niektorý z nich.

| ❌ Zle | ✅ Dobre |
|---|---|
| 1 nadpis pinnutý na poz. 1 | **3 nadpisy** pinnuté na poz. 1 |
| Garantuje presný text | Garantuje **typ posolstva**, a pritom sa testuje |

**Pravidlo: ak pinnuješ pozíciu, pripni na ňu minimálne 3 nadpisy.** Jeden asset na pozíciu je takmer vždy chyba: pri pine kľúčového slova navyše zhorší relevantnosť ostatných slov skupiny (Prečo, vyššie). Jediná výnimka (2 nadpisy) platí pri pine kvôli relevantnosti, keď má skupina len dve hlavné slová bez zmysluplného variantu, viď 6.4.

### 6.4 Odporúčaný postup

1. **Default — nepinnuj nič.** Napíš 15 silných nadpisov, z ktorých každý obstojí na ktorejkoľvek pozícii; tri
   hlavné slová skupiny majú každé svoj nadpis (sekcia 1, pokrytie slov). Skupina s viacerými variantmi jednej témy
   dostane nadpis s DKI, keď prejde checklistom 7.6 (sekcia 7.4).
2. **Ak klient trvá na garantovanom posolstve** (brand, právna povinnosť, regulovaná vertikála) — pinni **len pozíciu 1** a daj na ňu **3 varianty** toho posolstva (6.5).
3. **Pin kvôli relevantnosti** (relevantnosť reklamy pod priemerom na podstatných nákladoch, `scripts/quality_score.py`,
   časti 3 a 4): **len pozícia 1** a na nej nadpisy, ktoré pokrývajú **každé hlavné slovo skupiny**, spolu **aspoň 3**:
   - so DKI (prešlo checklistom 7.6): nadpis s DKI + 2 statické nadpisy s najdôležitejšími slovami,
   - bez DKI: nadpis na každé hlavné slovo, tretí **variant hlavného slova** (iný tvar, pravopis, spojenie), nie
     všeobecný nadpis, ktorý by relevantnosť riedil; keď má skupina len dve hlavné slová a zmysluplný variant
     neexistuje, stačia 2, dôvod zapíš do logu klienta,
   - slová, ktoré nemajú spoločný nadpis (viac tém v skupine): nepripínaj a navrhni rozdelenie skupiny. Slovo mimo
     pinu má relevantnosť nad priemerom len výnimočne (Prečo, vyššie).
   Ak už je na pozícii 1 pripnutý nadpis s jedným slovom skupiny, pridaj k nemu nadpisy s ďalšími slovami.
4. **Pozíciu 2 nepinnuj takmer nikdy, pozíciu 3 nechaj vždy voľnú.** Druhý pin berie variabilitu všade, kde sa
   zobrazia len 2 nadpisy.
5. **Zmeraj:** relevantnosť po 14 a 30 dňoch (`scripts/quality_score.py --measure`), CTR v `/rsa-review`. Keď sa
   relevantnosť nezlepší a CTR klesne, pin vráť a zapíš to do logu. Prepis riadkov reklamy cez API zmaže piny: po
   zápise ich over.

### 6.5 Kedy je pin naozaj opodstatnený

**Pri AI Max pin nemusí platiť.** So zapnutým prispôsobením textu a rozšírením finálnej URL môže Google text aj
stránku zmeniť a piny sa nemusia uplatniť (`operations/playbooks/ai-max-skill.md`). Pri povinnom texte alebo prísnych
pravidlách znenia najprv over, že kampaň má obe funkcie vypnuté, alebo nastav pravidlá textu (`text_guidelines`).

- **Právna alebo regulačná povinnosť** — povinný disclaimer, ktorý musí byť viditeľný vždy.
- **Brandová kampaň**, kde musí byť názov firmy v prvej pozícii.
- **Zákaz zámeny** — reklama by bez konkrétneho slova mohla klamať (napr. „prenájom" vs. „predaj").
- **Podpriemerná relevantnosť reklamy na podstatných nákladoch** — postup v 6.4, krok 3. Typický obraz: nad
  priemerom relevantnosti je len slovo z pripnutého nadpisu, ostatné slová skupiny sú pod priemerom.

Marketingová preferencia („chceme, aby bol benefit vždy druhý") **nie je** dostatočný dôvod. Vysvetli klientovi, čo ho to stojí — čísla zo 6.2 sú na to.

### 6.6 Dopad na Ad Strength

⚠️ **Pinning je najčastejšia príčina Ad Strength = POOR.** Google ju počíta okrem iného z počtu možných kombinácií, takže dva piny ju môžu zraziť na „Zlá“ aj pri 15 nadpisoch. Stojí to aj jeden pin. Príklad z jednej reklamy (živý náhľad editora, 15 nadpisov):

| Piny | Sila reklamy | Položka „Píšte jedinečnejšie nadpisy“ |
|---|---|---|
| žiadny | Vynikajúca | splnená |
| 1 nadpis na poz. 1 | Priemerná | z polovice |
| po 1 nadpise na poz. 1 a 2 | Zlá | nesplnená |

Pin nie je jediná príčina: pri rovnakom nastavení (15 nadpisov, jeden pin na poz. 1) vyjde iná reklama „Slabá“, takže rozhoduje aj rozmanitosť nadpisov.

**Vplyv zmeny over vopred v živom náhľade editora reklamy.** Hodnotenie sa prepočíta bez uloženia, reklamu pred odchodom neulož.

Ak klient rieši POOR pri pinoch na pozícii 1 aj 2, **odopnutie pozície 2 skúšaj ako prvé** — v príklade vyššie zdvihlo silu zo „Zlá“ na „Priemerná“. Odopnutie pozície 1 zdvihne silu ďalej, ale ak má pin dôvod podľa 6.5, môže znížiť relevantnosť a Quality Score. Ad Strength **nie je faktor Ad Ranku** (viď 7.5). Pri pine kvôli relevantnosti počítaj so silou „Priemerná“: je to vedomá cena, klientovi ju vysvetli vopred. Piny neodstraňuj kvôli číslu Ad Strength, ale preto, že reálne blokujú testovanie a mrhajú nadpismi.

### 6.7 Audit existujúcich RSA

Keď preberáš účet alebo riešiš slabý výkon, over pri každej RSA:

- Koľko pozícií je pinnutých? (2+ = červená vlajka)
- Koľko assetov je na každej pinnutej pozícii? (1 = červená vlajka)
- Pokrývajú nadpisy na pozícii 1 **každé hlavné slovo skupiny**? Slovo mimo pinu má zvyčajne relevantnosť pod priemerom; doplň naň nadpis na pozíciu 1, alebo pin zruš či skupinu rozdeľ (6.4).
- Skupina s viacerými variantmi jednej témy a relevantnosťou pod priemerom **bez DKI** = kandidát na nadpis s DKI pri najbližšej práci na textoch (7.4).
- Je vzorec **rovnaký naprieč všetkými reklamnými skupinami**? Ak áno, nejde o rozhodnutie — je to zdedený default, ktorý nikto neprehodnotil. Rieš ho naraz pre celý účet.

---

## 7. Dynamické vkladanie kľúčových slov (DKI)

DKI vloží do textu **kľúčové slovo z účtu** (nie vyhľadávací dopyt), ktoré spustilo zobrazenie reklamy. Jeden nadpis tak pokryje všetky varianty KW v reklamnej skupine. Použiteľné je aj v popisoch — s inými pravidlami (viď 7.1).

> ## 🔑 DKI je prvá voľba na relevantnosť, ale len cez checklist
>
> **Posúď ho v každej skupine, ktorá má viac variantov jednej témy** (synonymá, slovosled, preklepy, tvary). Ak
> prejde celým checklistom 7.6, daj do RSA **jeden nadpis s DKI**. Relevantnosť reklamy (zložka Quality Score) dvíha
> DKI výraznejšie než statický nadpis aj než pin (sekcia 6, Prečo: nepripnuté DKI +28 p. b. v 5 účtoch zo 6).
> **Pripni ho** na pozíciu 1 spolu s dvoma statickými nadpismi s hlavnými slovami len pri relevantnosti pod
> priemerom (6.4, krok 3): relevantnosť ešte stúpne, CTR však mierne klesá.
>
> **Nepoužiť DKI** je správna odpoveď pri skupine s jediným slovom (statický nadpis ho pokryje), pri slovách, ktoré
> v slovenčine neobstoja samostatne alebo nie sú v 1. páde (7.3), a vždy pri brande a konkurencii (7.4). Ak nemáš
> celý zoznam KW skupiny, DKI **nenavrhuj vôbec** — checklist sa bez neho nedá vyhodnotiť.

### 7.1 Syntax a veľkosť písmen

```
{Keyword:Záložný text}
```

Veľkosť písmen v slove `Keyword` riadi, ako sa vložené KW naformátuje:

| Zápis | Výsledok pri KW `klimatizácia s montážou` |
|---|---|
| `{keyword:…}` | klimatizácia s montážou |
| `{Keyword:…}` | Klimatizácia s montážou |
| `{KeyWord:…}` | Klimatizácia S Montážou |

**Ktorý variant kde použiť:**

| Umiestnenie | Variant | Dôvod |
|---|---|---|
| **Nadpis** | `{Keyword:…}` | Nadpis vždy začína veľkým písmenom |
| **Popis — na začiatku vety** | `{Keyword:…}` | Veta začína veľkým písmenom |
| **Popis — vnútri vety** | `{keyword:…}` | Vnútri vety sa všeobecné podstatné meno píše malým |
| **Kdekoľvek** | ~~`{KeyWord:…}`~~ | ❌ **NIKDY** — slovenčina nepoužíva Title Case |

> ⚠️ **`{KeyWord:…}` je najčastejšie kopírovaná syntax z anglických návodov a v slovenčine je vždy chyba.** Angličtina Title Case bežne používa, slovenčina nie.

> ⚠️ **Pozor na vlastné mená.** Ak KW v reklamnej skupine obsahujú názov výrobcu alebo značky, `{keyword:…}` ich zapíše malým písmenom — vnútri vety tak vznikne značka písaná nesprávne. Vtedy DKI v popise nepoužívaj a nadpis rieš `{Keyword:…}` alebo natvrdo (v konkurenčných a brandových skupinách je DKI zakázané tak či tak, viď 7.4).

### 7.2 Záložný text (fallback)

Zobrazí sa, keď sa KW nezmestí do limitu 30 znakov alebo ho Google nevie priradiť.

- Musí sám o sebe **dávať zmysel a byť gramaticky správny** — je to plnohodnotný nadpis, nie výplň.
- Ráta sa doňho **celý zápis vrátane zátvoriek?** Nie — do 30 znakov sa počíta **výsledný text**, teda buď vložené KW, alebo fallback. Píš fallback tak, aby mal max 27 znakov.
- **Fallback nesmie byť to isté, čo iný nadpis v RSA** — inak vzniká duplicita.

### 7.3 🇸🇰 Slovenské pravidlá — prečo je DKI u nás rizikovejšie než v angličtine

Angličtina neskloňuje, takže `Buy {Keyword:chocolate} today` funguje vždy. **Slovenčina skloňuje, a DKI vkladá KW presne v tom tvare, v akom je v účte.**

**Pravidlo č. 1 (NADPIS) — DKI stojí v nadpise úplne samostatne, bez akýchkoľvek dodatkov.**

Celý nadpis je len `{Keyword:Fallback}` a nič viac. Žiadna predpona, prípona, spojka, pomlčka ani CTA.

| ❌ Zlé | Výsledok |
|---|---|
| `Kúpte {Keyword:…}` | „Kúpte klimatizácia s montážou" — chýba akuzatív |
| `Cena {Keyword:…}` | „Cena montáž klimatizácie" — chýba genitív |
| `{Keyword:…} akcia` | „Montáž klimatizácie akcia" — nespojiteľné |
| `{Keyword:…} do 7 dní` | Zmestí sa len zriedka; pri dlhom KW spadne na fallback |

| ✅ Dobré | Výsledok |
|---|---|
| `{Keyword:Klimatizácia s montážou}` | „Montáž klimatizácie" — stojí samostatne, vždy gramaticky OK |

Dodatok, ktorý si chcel pripojiť, daj ako **samostatný nadpis** (`Cenová ponuka zdarma`, `Montáž do 7 dní`). Google ich poskladá vedľa seba a ty sa vyhneš pádovej pasci.

**Pravidlo č. 2 (POPIS) — vnútri vety len tam, kde rámec berie nominatív.**

V popise sa DKI do vety zapustiť dá, ale pád vloženého KW sa nemení — zostáva taký, aký je v účte (spravidla nominatív). Rámec vety mu preto musí sedieť.

| ✅ Bezpečné rámce | Výsledok |
|---|---|
| `{Keyword:Klimatizácia s montážou} do 7 dní od obhliadky.` | Začiatok vety — vždy OK |
| `Zaujíma vás {keyword:klimatizácia s montážou}?` | Nominatív v pozícii podmetu |
| `Naša špecializácia: {keyword:klimatizácia s montážou}.` | Po dvojbodke — apozícia, pád nerozhoduje |

| ❌ Nebezpečné rámce | Výsledok |
|---|---|
| `Hľadáte {keyword:…}?` | „Hľadáte klimatizácia s montážou?" — žiada akuzatív |
| `Ponúkame {keyword:…} na kľúč.` | „Ponúkame klimatizácia s montážou" — žiada akuzatív |
| `Špecialisti na {keyword:…}.` | „na klimatizácia s montážou" — žiada akuzatív |

**Praktické pravidlo:** ak pred DKI stojí sloveso alebo predložka, takmer istotne potrebuješ iný pád než ten v účte → **nepoužívaj**. Bezpečné je len: začiatok vety, pozícia podmetu, alebo po dvojbodke.

Výnimka z oboch pravidiel: iný rámec je prípustný len ak **všetky** KW v reklamnej skupine sú v rovnakom páde a do rámca sadnú. To si over slovo po slove — nie odhadom.

**Pravidlo č. 3 — kľúčové slová musia byť v účte napísané s diakritikou.** DKI vloží KW presne tak, ako je zapísané. KW `klimatizacia s montazou` vyrobí reklamu bez diakritiky, čo pôsobí lacno a znižuje CTR. Pred nasadením DKI prejdi KW v reklamnej skupine a chýbajúcu diakritiku doplň.

**Pravidlo č. 4 — veľké začiatočné písmeno rieši syntax, nie zápis KW.** Kľúčové slová nechaj v účte malými písmenami (štandard); o veľkosť písmen sa stará `{Keyword:…}` / `{keyword:…}` podľa tabuľky v 7.1.

### 7.4 Kedy DKI použiť a kedy nie

**✅ Použi, keď:**
- Reklamná skupina má **viac variantov toho istého KW** (preklepy, synonymá, slovosled) a Google hlási „Zahrňte do nadpisov obľúbené kľúčové slová".
- Všetky KW v skupine sú **jednou témou** a každé z nich obstojí ako samostatný nadpis.
- Ide o **produktové/službové generiká**, kde presná zhoda dopytu s nadpisom dvíha relevantnosť reklamy (zložka Quality Score).

**Pripnúť, alebo nechať voľný:** predvolene je nadpis s DKI **nepripnutý**. Pri relevantnosti reklamy pod priemerom
na podstatných nákladoch ho pripni na pozíciu 1 spolu s **dvoma statickými nadpismi** s najdôležitejšími slovami
(spolu 3, sekcia 6.3; záložný text DKI nesmie byť rovnaký ako ktorýkoľvek z nich). Pripnuté DKI pokryje všetky slová
skupiny, preto `rsa_lint.py` pri ňom slová mimo pinu nehlási. V porovnaní naprieč účtami malo pripnuté DKI oproti
nepripnutému vyššiu relevantnosť (medián +34 p. b.), CTR však 0,83×; zmeraj po 14 a 30 dňoch.

**❌ NIKDY nepouži, keď:**
- **Reklamná skupina cieli na konkurenciu.** Konkurenčné KW majú tvar `[značka konkurenta] + [služba]`, takže DKI by **vložilo cudziu značku do našej reklamy** — vznikol by nadpis inzerujúci konkurenta pod naším menom. To je zároveň **riziko porušenia ochrannej známky** aj nezmyselný text. Tvrdý zákaz.
- **Brandová kampaň** — vlastný brand píš natvrdo a v správnom tvare. Cez DKI by sa vložil tak, ako je KW zapísané v účte (spravidla malými písmenami).
- KW v skupine sú **tematicky rôznorodé** — vznikne nesúrodý nadpis.
- KW obsahujú **preklepy alebo skratky**, ktoré nechceš mať v reklame (`klima`, `ac`, `air conditioning`).
- Reklamná skupina je **STAG s jediným KW** — vtedy DKI nič nepridá, napíš nadpis priamo.

### 7.5 ⚠️ DKI nie je liek na Ad Strength

Klient často siahne po DKI, lebo Google hlási Ad Strength „Zlá" s odporúčaním *„Skúste v nadpisoch použiť viac kľúčových slov"*. Pred nasadením si over toto:

1. **Ad Strength nie je faktor Ad Ranku.** Je to pomôcka, nie aukčná veličina. Účet môže mať POOR naprieč všetkými skupinami a stále zdravý Quality Score — a naopak.
2. **Skutočná príčina POOR býva pinning, nie chýbajúce KW** (viď sekcia 6). Ak má RSA 15 nadpisov a napriek tomu POOR, pozri sa najprv na piny.
3. **Čo DKI naozaj zlepší, je relevantnosť reklamy** — a to *je* zložka Quality Score. To je legitímny dôvod ho nasadiť. Ad Strength je vedľajší efekt, nie cieľ.

Preto: **DKI nasadzuj kvôli Quality Score a pokrytiu variantov KW, nie kvôli číslu Ad Strength.** Ak klient chce vyššiu silu, najskôr skontroluj piny (6.6).

### 7.6 Checklist pred nasadením DKI

Prejdi **všetkých 10 bodov a vypíš ich používateľovi aj s odpoveďou** — nestačí ich odkontrolovať potichu. Ak čo i len jeden neplatí, DKI nepoužívaj.

- [ ] Mám k dispozícii **celý zoznam KW** reklamnej skupiny (bez neho končím — DKI nenavrhujem)
- [ ] Reklamná skupina **necieli na konkurenciu ani brand**
- [ ] Všetky KW v skupine sú **jednou témou**
- [ ] Všetky KW sú v účte **s diakritikou**
- [ ] Každé KW **obstojí samostatne** (gramaticky, bez akéhokoľvek dodatku)
- [ ] V nadpise je DKI **jediný obsah nadpisu** — žiadna predpona, prípona ani CTA
- [ ] V popise je DKI **na začiatku vety, v pozícii podmetu, alebo po dvojbodke** — nie za slovesom či predložkou
- [ ] Použitý je správny variant: `{Keyword:…}` v nadpise a na začiatku vety, `{keyword:…}` vnútri vety
- [ ] Žiadne KW nie je dlhšie ako **30 znakov** (inak sa zobrazí len fallback — over, či to nie je väčšina)
- [ ] Fallback je **plnohodnotný text do 27 znakov** (nadpis) a neduplikuje iný nadpis v RSA

### 7.7 Koľko DKI do RSA

**Nadpisy: maximálne 1–2 z 15.** DKI nadpis je zo svojej podstaty variabilný, takže zaberá „slot relevantnosti". Zvyšných 13–14 nadpisov drž statických podľa matice zo sekcie 2/3 — inak stratíš predajné uhly a Google nemá čo testovať.

**Popisy: maximálne 1 zo 4.** Popisy nesú argumentáciu a dôkazy; DKI tam pridáva relevantnosť, ale uberá miesto obsahu. Zvyšné tri drž statické podľa šablóny zo sekcie 4.

---

## 8. Výstup pre používateľa

Keď generuješ RSA texty, výstup **musí mať vždy** túto štruktúru:

### A. Kompletný set (15 nadpisov + 4 popisy)

```
NADPISY (15):
1. [Text] (XX znakov) [Kategória] [Zdroj]
2. [Text] (XX znakov) [Kategória] [Zdroj]
...
15. [Text] (XX znakov) [Kategória] [Zdroj]

POPISY (4):
1. [Text] (XX znakov) [Zdroj]
2. [Text] (XX znakov) [Zdroj]
3. [Text] (XX znakov) [Zdroj]
4. [Text] (XX znakov) [Zdroj]

CESTY: [path1] (XX) / [path2] (XX)
POKRYTIE KĽÚČOVÝCH SLOV: [slovo 1] → nadpis N; [slovo 2] → nadpis N; [slovo 3] → nadpis N
NA OVERENIE: [zoznam riadkov s [overiť] a čo treba potvrdiť]
```

**Zdroj** pri každom riadku: `kľúčové slovo`, `dopyt` (konvertujúci vyhľadávací dopyt), `ponechaný` (beží a Google
ho zobrazuje, `/rsa-review`), `landing page`, `asset účtu`, `brief`, alebo `nový` (formulácia bez tvrdenia, napr.
výzva k akcii; `nový` riadok nesmie niesť číslo, cenu, hodnotenie ani záruku). Popis 1 musí dávať zmysel sám,
lebo istý je len nadpis 1 a popis 1.

### B. Znakové upozornenia
Ak niektorý text prekročí bezpečný cieľ (27/85 znakov) alebo limit (30/90), uveď to **explicitne**:
```
⚠️ Nadpis 8 má 29 znakov — tesne pod limitom, zváž skrátenie.
❌ Popis 3 má 93 znakov — PREKRAČUJE LIMIT 90, musí byť skrátený.
```

### Kontrola skriptom (povinná pred odovzdaním)

Výstup ulož (sekcia F, aj návrh) a spusti:
```
python3 scripts/rsa_lint.py clients/<klient>/ads/<súbor>.md --facts clients/<klient>/brief.md \
    --url <landing page reklamy> [--keyword "<slovo skupiny>" …] [--acronyms LED,PHILIPS] [--ad N]
```
Skript prepočíta znaky (aj uvedené počty v zátvorkách), porovná každé číslo a tvrdenie s briefom (sekcia „Fakty pre
reklamy“, so zdrojom a dátumom; ak chýba, doplň ju podľa skillu `client-brief`, krok 0) a textom landing page, skontroluje piny (počet kombinácií), redakčné zásady (výkričník, symboly, VEĽKÉ písmená, telefón), duplicity
a pokrytie kľúčových slov z `--keyword` (tri slová skupiny s najviac konverziami). Ďalšie podklady (schválené
assety, e-mail klienta s cenou) pridaj ďalším `--facts`. Opravuj, kým nie je **0 FAIL**; každé WARN oprav alebo pri
riadku zdôvodni (napr. značka veľkými písmenami → `--acronyms`). Ponechaný riadok s číslom, ktoré podklady nemajú,
je WARN: beží v účte, ale over, že ešte platí. Do výstupu pre používateľa daj riadok `Kontrola: 0 FAIL, N WARN (prečo
ostali)`. Exportované CSV (`typ,text,pin,zdroj`) skript skontroluje tiež, aj sitelinky a popisky.

**Texty PMax a Demand Gen v tom istom súbore** lint kontroluje tiež (od 1. 12. 2026), s limitmi podľa typu: PMax
nadpis 30, dlhý nadpis 90, popis 90 (aspoň jeden do 60 znakov, inak FAIL; aspoň jeden nadpis do 15 odporúčaný),
názov firmy 25; Demand Gen nadpis 40, popis 90, názov firmy 25. Typ spozná z nadpisu sekcie („## 4. PMax — …“,
„Demand Gen“) alebo z nadpisu `#` súboru; bloky píš ako `NADPISY (15): A (21) · B (22)`, `DLHÉ NADPISY (5):` a
`POPISY (5):` s číslovanými riadkami, ``NÁZOV FIRMY: `svetloshop` (10)``, alebo tabuľku `| Nadpisy (max. 40) | | Popisy (max. 90) | |`.
Celý formát je v hlavičke `scripts/rsa_lint.py`; typ sa dá vynútiť `--channel pmax|dg`.

### C. Pinning odporúčanie

**Default je bez pinov.** Ak nie je dôvod pinnovať, napíš presne toto:
```
Pinning: žiadny — všetkých 15 nadpisov rotuje voľne.
Dôvod: pin statického nadpisu relevantnosť slova v ňom v dátach nezvýšil a ostatným slovám skupiny ju znížil (6, Prečo);
       žiadne posolstvo nevyžaduje garantované zobrazenie.
```

Ak pin naozaj treba (6.5), pinni **len pozíciu 1 a minimálne 3 nadpismi** (2 len pri výnimke v 6.4, s dôvodom).
Pri pine kvôli relevantnosti vypíš, ktorý nadpis pokrýva ktoré hlavné slovo:
```
Pozícia 1 (pinnuté 3 nadpisy): Nadpis 1, 2, 3 — [dôvod, napr. relevantnosť pod priemerom na 60 % nákladov skupiny]
                               [slovo A] → N1 (DKI), [slovo B] → N2, [slovo C] → N3
Pozícia 2: voľná
Pozícia 3: voľná
⚠️ Dopad: znížený počet kombinácií a sila reklamy (nevstupuje do Ad Ranku); relevantnosť zmerať po 14 a 30 dňoch.
```

**Nikdy nenavrhuj pin na pozícii 1 aj 2 súčasne** — pri jednom assete na pozíciu vznikne všade, kde sa zobrazia len 2 nadpisy (typicky mobil), jediná možná reklama, a aj s tromi assetmi na pozíciu ostáva len 9 kombinácií (viď 6.2).

### D. Voliteľné — Dynamické vkladanie KW (DKI)

**DKI posúď v každej skupine s viacerými variantmi jednej témy (sekcia 7)** a túto časť výstupu vygeneruj vždy,
keď si ho posudzoval: buď nadpis s DKI (prešiel celý checklist zo 7.6), alebo dôvod, prečo nie. Pri skupine s jediným
slovom ju vynechaj.

Ak si ho zvažoval a neprešiel, **povedz explicitne prečo** — nemlč o tom. Pri pripnutom DKI uveď aj dôvod (relevantnosť pod priemerom) a dva statické nadpisy, ktoré sú s ním na pozícii 1.

Ak prejde, uveď syntax, fallback aj počet znakov fallbacku:
```
Nadpis 1: {Keyword:Klimatizácia s montážou}   (fallback 23 znakov)
          → DKI je celý obsah nadpisu, bez dodatkov

Popis 2:  Zaujíma vás {keyword:klimatizácia s montážou}? Ozvite sa, ozveme sa do 24 h.
          → malé písmená, lebo DKI je vnútri vety v pozícii podmetu

Pokryje KW: klimatizácia s montážou · klimatizácie s montážou ·
            montáž klimatizácie · klimatizácia s inštaláciou
⚠️ `montáž klimatizácie do rodinného domu` (37 zn.) → zobrazí sa fallback
```

Ak checklist neprejde, napíš dôvod v tomto tvare:
```
❌ DKI neodporúčam — reklamná skupina cieli na konkurenciu
   (KW v tvare `[značka konkurenta] + [služba]`). Vložením by sme
   do vlastnej reklamy dostali cudziu značku.
```

### E. Voliteľné — Prompt pre ChatGPT / Gemini (nové uhly)

Ak chce používateľ **ďalšie nápady a nové predajné uhly** z iného AI nástroja, vygeneruj hotový prompt na skopírovanie. Cieľom nie sú variácie tých istých nadpisov, ale **uhly, ktoré sme my mohli prehliadnuť** — iný tón, iná cieľová skupina, iný problém, iná emócia.

Prompt generuj v **angličtine** (ChatGPT aj Gemini reagujú lepšie na EN prompty, aj keď výstup má byť slovenský).

**Šablóna promptu (Claude vyplní podtučné časti z kontextu klienta):**

```
You are an expert Google Ads copywriter. I need fresh headline and description ideas
for a Responsive Search Ad (RSA) in Slovak language.

PRODUCT / SERVICE: [produkt alebo služba]
TARGET KEYWORD: [primárne kľúčové slovo]
MAIN CTA: [hlavná výzva na akciu]
LANDING PAGE URL: [URL ak je k dispozícii]
SEGMENT: [E-commerce / Services / B2B]
KEY FACTS: [čísla, zľavy, štatistiky, hodnotenia]

STRICT RULES:
- All output must be in Slovak language WITH diacritics (č, š, ž, á, é, í, ó, ú, ľ, ĺ, ŕ, ď, ť, ň)
- Headline: max 27 characters (hard limit 30) — count carefully
- Description: max 85 characters (hard limit 90) — count carefully
- Show character count after each item in parentheses

ALREADY COVERED ANGLES (do NOT repeat these, find new ones):
[sem Claude vypíše kategórie/uhly zo svojich nadpisov — napr.
- Doprava zadarmo, Social proof (hodnotenie), Averzia k strate,
  Emócie, Aktuálnosť, Technológia GORE-TEX, CTA nákupné]

WHAT I NEED — NEW ANGLES ONLY:
Generate 10 additional headline ideas and 2 additional description ideas
that approach this product from completely different angles, such as:
- Storytelling / personal narrative
- Comparison / "vs. competition" framing
- Question format that triggers curiosity
- Seasonal or occasion-based angle
- Pain point the customer hasn't considered yet
- Aspirational identity ("for people who...")
- Objection handling ("worried about X? We...")
- Exclusivity / community angle

For each headline, note which angle/approach you used.
```

**Ako Claude vyplní "ALREADY COVERED ANGLES":** vezmi kategórie z matice (Sekcia 2 alebo 3) a vypíš len tie, ktoré reálne použil. Cieľ je, aby ChatGPT/Gemini vedel čomu sa vyhnúť a išiel naozaj iným smerom.

**Poznámka pre používateľa:** výstup z ChatGPT/Gemini skontroluj — iné AI negarantujú presné počítanie znakov. Vždy over limity pred vložením do Google Ads.

### F. Voliteľné — Uložiť výstup

Ulož schválené RSA texty ako `clients/[klient]/ads/[YYYY-MM]-rsa-[ad-group].md` s hlavičkou:

```markdown
# RSA texty — [Klient] — [Dátum]

**Skill:** google-ads-rsa-copywriting
**Ad Group:** [názov ad group]
**Primárne KW:** [kľúčové slovo]
**Stav:** návrh / schválené / implementované

---
[výstup — nadpisy + popisy + pinning]
---

## Poznámky
- [dátum]: [zmena alebo komentár]
```

**Nasadenie do účtu** (až po schválení používateľom), podľa toho, koľko sa mení:

- **Úprava bežiacej reklamy** (štandard pri vylepšovaní): vymeň najviac tri až štyri nadpisy naraz a zmenu zapíš
  do logu, inak sa pri ďalšom `/rsa-review` nedá povedať, čo zmena spravila. Do reklamy pošli vždy celý zoznam
  riadkov; prepis nahradí všetky riadky a zmaže piny, tie potom over.
- **Nové texty ako celok** (nová skupina, iná ponuka, prepis od základu): nová reklama v stave pozastavená v tej
  istej skupine, zapnúť po kontrole v rozhraní. Starú pozastav, keď je nová schválená a zobrazuje sa, nie v tom
  istom kroku. Cieľom je jedna RSA na skupinu: druhá delí zobrazenia a dáta (`ppc-audit-skill.md`, krok 5).
- **Čím:** `python3 scripts/ads_ops.py rsa --client <klient> --file <súbor textov> --ad <reklama>` s `--ad-id`
  (úprava na mieste) alebo `--ad-group-id` a `--final-url` (nová pozastavená reklama); novú skupinu so slovami
  a reklamou založí `ads_ops.py skupina`. Operácia pred odoslaním pustí `rsa_lint.py` a ukáže, čo pribudne a zmizne.
- **Dve reklamy vedľa seba nie sú test.** Google ich nezobrazuje rovnomerne, rozdiel medzi nimi je náznak, nie
  dôkaz. Keď klient chce istotu, ktorý text je lepší, navrhni experiment (variant reklamy) a vyhodnoť ho cez
  `/experiment-readout` (`operations/playbooks/rsa-review-skill.md`, časti 4 a 5).

**Skupina posolstva pri každom nadpise.** Kategórie matíc (sekcie 2 a 3) sa na vyhodnotenie spájajú do deviatich
skupín posolstva (`kw`, `znacka`, `vlastnost`, `prinos`, `cena`, `servis`, `dovera`, `urgencia`, `cta`); prevod a pravidlá
sú v `operations/playbooks/rsa-review-skill.md`. Po nasadení textov do účtu doplň každý nový nadpis so skupinou do
`operations/rsa-review/[klient].csv` (stĺpce `text,skupina`). Podľa nich `scripts/rsa_review.py` neskôr vyhodnotí,
ktoré skupiny Google zobrazuje a ktoré sa líšia v prekliku, a z toho vznikne zadanie pre ďalšie texty.

---

## 9. Časté chyby, ktorým sa vyhnúť

- **Menej ako 15 nadpisov** → Google má menej kombinácií na testovanie, preto pri novej reklame píš 15. Ad Strength tým môže klesnúť, ale automaticky nie na Poor: rozhoduje aj rozmanitosť nadpisov a piny („Vynikajúca“ vyžaduje bez pinov aspoň 11 rôznych nadpisov a ani 15 ju nezaručí; napríklad v náhľade bez pinov: 15 nadpisov = „Vynikajúca“, 11 nadpisov = „Dobrá“). Nedopĺňaj nadpisy, ktoré len opakujú posolstvo, kvôli číslu 15.
- **Opakovanie toho istého posolstva** → Google penalizuje, Quality Score klesne. Každý nadpis iné posolstvo.
- **Vágne CTA** → "Kliknite tu" vs. "Objednajte do polnoci". Konkrétnosť zvyšuje CTR.
- **Žiadne čísla / štatistiky** → abstraktné tvrdenia nevzbudzujú dôveru. "Spokojní zákazníci" < "2 000+ spokojných zákazníkov".
- **Vymyslené číslo** → „2 000+ zákazníkov“ bez zdroja v účte, briefe alebo na stránke je horšie než žiadne číslo. Označ ho [overiť] (sekcia 1, pravidlo tvrdení).
- **Popis 1 = Popis 2 (takmer totožné)** → Google ich mixuje, duplicita plytví slotmi.
- **Pin na pozícii 1 aj 2 po jednom assete** → všade, kde sa zobrazia len 2 nadpisy (typicky mobil), vznikne **jediná možná reklama** a zvyšných 13 nadpisov sa tam nezobrazí. Najhorší bežný setup (sekcia 6.2).
- **Jeden asset na pinnutej pozícii** → ak už pinnuješ, daj na pozíciu **minimálne 3 nadpisy**, nech má Google čo rotovať (sekcia 6.3). Dva len pri dvoch hlavných slovách bez variantu (6.4), nikdy tretí všeobecný nadpis do počtu.
- **Pinovanie ako default** → pin statického nadpisu relevantnosť slova v ňom v dátach nezvýšil (6, Prečo). Pin je výnimka, ktorú treba obhájiť; marketingová preferencia („benefit má byť vždy druhý") nie je dôvod (sekcia 6.5).
- **Pin, ktorý nepokrýva hlavné slová skupiny** → slovo mimo pripnutého nadpisu má relevantnosť nad priemerom len v 10 % prípadov (6, Prečo). Na pozícii 1 musí byť nadpis pre každé hlavné slovo, inak pin zruš alebo skupinu rozdeľ (6.4).
- **Ignorovanie message match** → reklama sľubuje zľavu 30 %, LP ju nemá. Bounce rate vyletí, Quality Score klesne.
- **KW v každom nadpise** → len 3 nadpisy s KW stačia. Viac = kanibalizácia, nie relevantnosť.
- **Texty bez diakritiky** → na rozdiel od naming konvencií, RSA texty píš so slovenskou diakritikou.
- **`{KeyWord:…}` skopírované z anglického návodu** → v slovenčine vyrobí „Klimatizácia S Montážou". Vždy `{Keyword:…}`.
- **DKI s dodatkom v nadpise** → „Kúpte {Keyword:…}" alebo „{Keyword:…} akcia" v slovenčine rozbije pád. V nadpise je DKI celý obsah nadpisu, nič viac (sekcia 7.3).
- **DKI v popise za slovesom alebo predložkou** → „Ponúkame {keyword:…}", „Špecialisti na {keyword:…}" žiadajú akuzatív, ktorý v účte nie je. V popise len začiatok vety, podmet, alebo po dvojbodke (sekcia 7.3).
- **`{Keyword:…}` vnútri vety v popise** → vyrobí veľké písmeno uprostred vety. Vnútri vety patrí `{keyword:…}` (sekcia 7.1).
- **DKI v konkurenčnej alebo brandovej skupine** → vloží cudziu značku do vlastnej reklamy. Tvrdý zákaz (sekcia 7.4).
- **Naháňanie Ad Strength cez DKI** → Ad Strength nie je faktor Ad Ranku. Ak je POOR pri 15 nadpisoch, príčinou býva pinning, nie chýbajúce KW (sekcia 7.5).

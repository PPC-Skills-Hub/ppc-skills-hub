# Univerzálny zoznam negatív pre SK a CZ

Štartovací zoznam negatívnych kľúčových slov pre nové aj prevzaté Search kampane na slovenskom a českom trhu.
Je to východisko, nie hotový zoznam: skutočné negatíva účtu vzniknú z jeho vlastných vyhľadávacích výrazov
(`/negative-keywords`).

## Ako zoznam používať

1. **Vyber bloky podľa klienta.** Bloky A, D a E sedia takmer každému. Bloky B a C majú výnimky uvedené pri nich.
   Blok „Kampaň na konkurenciu“ na konci do univerzálneho zoznamu nepatrí, je len pre kampaň na brand konkurentov;
   pri kontrole celého dokumentu skriptom z kroku 3 jeho nálezy pre bežné kampane ignoruj.
2. **Skontroluj brief.** Trvalé výnimky v `clients/<klient>/brief.md` majú prednosť pred týmto zoznamom.
3. **Over zoznam proti účtu ešte pred pripojením:**
   ```bash
   python3 scripts/negative_conflicts.py --customer-id <ID> --candidates <súbor so slovami>
   ```
   Skript ukáže, ktoré slová by zablokovali aktívne kľúčové slovo alebo dopyt, ktorý za posledný rok konvertoval.
   Také slovo zo zoznamu vyraď alebo ho zúž na frázu. Ako súbor môžeš dať priamo tento dokument, skript číta
   len bloky kódu.
4. **Pripoj ako zdieľaný zoznam** k vyhľadávacím kampaniam mimo brandu. K brandovej kampani ho nepripájaj bez
   kontroly, ľudia tam hľadajú aj „kontakt" či „reklamácia".
5. **Návrh ukáž používateľovi a zapíš až po schválení.**

## Pravidlá zápisu

- Slovo bez značiek je voľná zhoda, `"v úvodzovkách"` frázová, `[v zátvorkách]` presná.
- Negatíva nepoznajú blízke varianty. Každé slovo je preto v tvare **s diakritikou aj bez nej** a v hlavných
  pádoch. Ak pridávaš nové slovo, pridaj všetky tieto tvary.
- Jednoslovné korene sú vo voľnej zhode, viacslovné spojenia vo frázovej. Voľná zhoda pri viacslovnom negatíve
  zasiahne širšie, než čakáš.
- Slováci hľadajú aj po česky. Slovenský účet dostane slovenské aj české tvary, český účet stačí s českými.

## A. Práca a kariéra

Sedí takmer každému. Výnimka: personálne agentúry, účtovníctvo a mzdy.

```
brigáda
brigada
brigády
brigady
brigádu
brigadu
zamestnanie
zamestnania
zaměstnání
zamestnani
kariéra
kariera
plat
platy
mzda
mzdy
životopis
zivotopis
pohovor
nábor
nabor
profesia
jobs
"ponuka práce"
"ponuka prace"
"ponuky práce"
"ponuky prace"
"pracovná ponuka"
"pracovna ponuka"
"pracovné ponuky"
"pracovne ponuky"
"voľné miesta"
"volne miesta"
"voľné pracovné miesta"
"volne pracovne miesta"
"hľadám prácu"
"hladam pracu"
"práca z domu"
"praca z domu"
"nabídka práce"
"nabidka prace"
"nabídky práce"
"nabidky prace"
"pracovní nabídka"
"pracovni nabidka"
"volná místa"
"volna mista"
"volná pracovní místa"
"volna pracovni mista"
"hledám práci"
"hledam praci"
"práce z domu"
"prace z domu"
```

Samotné `práca` a `práce` sem nepatria, viď „Na zváženie".

## B. Vzdelávanie

Výnimka: školy, kurzy a vzdelávacie firmy. Tým tento blok nikdy nepripájaj.

```
kurz
kurzy
kurzu
kurzov
školenie
skolenie
školenia
skolenia
školení
skoleni
rekvalifikácia
rekvalifikacia
rekvalifikace
rekvalifikačný
rekvalifikacny
rekvalifikační
rekvalifikacni
štúdium
studium
učebnica
ucebnica
učebnice
ucebnice
skriptá
skripta
maturita
referát
referat
"výučný list"
"vyucny list"
"výuční list"
"vyucni list"
"učebný odbor"
"ucebny odbor"
"učební obor"
"ucebni obor"
"seminárna práca"
"seminarna praca"
"seminární práce"
"seminarni prace"
"bakalárska práca"
"bakalarska praca"
"bakalářská práce"
"bakalarska prace"
"diplomová práca"
"diplomova praca"
"diplomová práce"
"diplomova prace"
"stredná škola"
"stredna skola"
"střední škola"
"stredni skola"
"vysoká škola"
"vysoka skola"
```

## C. Svojpomocne a návody

Len pre služby. Výnimka: e-shopy s tovarom na svojpomocnú montáž (svietidlá, nábytok). Tam „návod na
montáž" alebo „svojpomocne" hľadá kupujúci.

```
svojpomocne
svojpomocná
svojpomocna
svojpomocný
svojpomocny
svépomocí
svepomoci
diy
návod
navod
návody
navody
tutoriál
tutorial
youtube
"urob si sám"
"urob si sam"
"udělej si sám"
"udelej si sam"
"ako urobiť"
"ako urobit"
"ako spraviť"
"ako spravit"
"ako vyrobiť"
"ako vyrobit"
"ako opraviť"
"ako opravit"
"ako vymeniť"
"ako vymenit"
"ako namontovať"
"ako namontovat"
"ako zapojiť"
"ako zapojit"
"ako na to"
"jak udělat"
"jak udelat"
"jak vyrobit"
"jak opravit"
"jak vyměnit"
"jak vymenit"
"jak namontovat"
"jak zapojit"
"jak na to"
```

## D. Na stiahnutie a informačné dopyty

```
stiahnuť
stiahnut
stáhnout
stahnout
download
pdf
torrent
wikipedia
wikipédia
wikipedie
wiki
fórum
forum
diskusia
diskusie
diskuze
modrykonik
reddit
význam
vyznam
definícia
definicia
definice
"na stiahnutie"
"ke stažení"
"ke stazeni"
"čo je"
"co je"
"čo to je"
"co to je"
"čo znamená"
"co znamena"
"co znamená"
"modrý koník"
"modry konik"
```

## E. Nevhodný obsah

```
porno
porn
sex
erotika
xxx
kasíno
kasino
casino
stávkovanie
stavkovanie
sázení
sazeni
```

## Na zváženie: vždy sa najprv opýtaj

Tieto slová vyzerajú ako odpad, ale často ich píše kupujúci. Do zoznamu idú len po kontrole briefu a dopytov účtu.
Pri pochybnostiach over zámer cez výsledky vyhľadávania (`operations/playbooks/negative-keyword-skill.md`, Krok 2b).

- **práca, práce, prácu, práci** (aj bez diakritiky): pri remeslách a stavebníctve je „práce" názov služby
  (zemné práce, maliarske práce, výkopové práce). Použi radšej frázy z bloku A.
- **zadarmo, zdarma, gratis, free, bezplatne**: „obhliadka zdarma" alebo „doprava zdarma" hľadá kupujúci.
- **lacné, lacno, lacný, levné, levně, levný**: cenovo citliví, ale kupujú. Vylúč len pri prémiovej ponuke.
- **recenzie, recenze, skúsenosti, zkušenosti, porovnanie, srovnání, test**: človek porovnáva tesne pred kúpou.
- **bazár, bazoš, použité, z druhej ruky, second hand, sbazar, aukro, inzercia**: pri predaji nového tovaru
  áno, pri použitom tovare je to cieľový dopyt.
- **vzor, vzory, šablóna, šablona**: pri službách odpad („vzor zmluvy"), pri e-shope dizajn tovaru („vzor drevo").
- **škola, školy**: pri B2B môžu byť školy zákazníkom („klimatizácie pre školy").
- **oprava, servis, náhradné diely, náhradní díly**: podľa toho, či to klient robí.
- **prenájom, požičovňa, pronájem, půjčovna**: podľa ponuky.
- **zákon, vyhláška, norma, dotácia, dotácie, dotace**: pri regulovaných službách je to kupujúci signál.
- **veľkoobchod, velkoobchod, veľkosklad, velkosklad**: pri B2C áno, pri B2B nie.
- **video, obrázky, fotky**: väčšinou odpad, no nie pri produkcii a kreatívnych službách.
- **názvy konkurentov**: podľa stratégie v briefe. Keď beží kampaň na konkurenciu, v ostatných kampaniach ich
  vylúč a v nej použi blok „Kampaň na konkurenciu“ nižšie.
- **mestá mimo obsluhovanej oblasti**: na úrovni kampane, nie v univerzálnom zozname.

## Kampaň na konkurenciu: zákaznícke dopyty na konkurenta

Len pre kampaň na brand konkurentov (Search skill, „Kampaň na brand konkurentov“), nie do univerzálneho zoznamu:
v bežnej kampani sú „kontakt“, „predajňa“ či „zľavový kód“ dopyty kupujúcich. Kto ich hľadá s menom konkurenta,
je jeho zákazník a u nás nenakúpi. Pripoj na úrovni kampane spolu s blokom A (práca) a s vlastným brandom
ako frázou. Maďarské tvary pridaj len účtu v Maďarsku.

```
"prihlásenie"
"prihlasenie"
"přihlášení"
"prihlaseni"
"login"
"môj účet"
"moj ucet"
"můj účet"
"muj ucet"
"kontakt"
"kontakty"
"telefón"
"telefon"
"telefónne číslo"
"telefonne cislo"
"telefonní číslo"
"telefonni cislo"
"zákaznícka linka"
"zakaznicka linka"
"zákaznická linka"
"infolinka"
"podpora"
"reklamácia"
"reklamacia"
"reklamace"
"predajňa"
"predajna"
"predajne"
"prodejna"
"prodejny"
"pobočka"
"pobocka"
"pobočky"
"pobocky"
"otváracie hodiny"
"otvaracie hodiny"
"otevírací doba"
"oteviraci doba"
"leták"
"letak"
"zľavový kód"
"zlavovy kod"
"zľavový kupón"
"zlavovy kupon"
"slevový kód"
"slevovy kod"
"slevový kupón"
"slevovy kupon"
"faktúra"
"faktura"
"aplikácia"
"aplikacia"
"aplikace"
```

Maďarsko:

```
"belépés"
"belepes"
"bejelentkezés"
"bejelentkezes"
"ügyfélszolgálat"
"ugyfelszolgalat"
"elérhetőség"
"elerhetoseg"
"nyitvatartás"
"nyitvatartas"
"üzletek"
"uzletek"
"akciós újság"
"akcios ujsag"
"kuponkód"
"kuponkod"
"állás"
"allas"
```

Mestá pri mene konkurenta („[konkurent] Žilina“) hľadajú jeho predajňu; dopĺňaj ich z dopytov po spustení.
Recenzie, skúsenosti a porovnanie nevylučuj, v tejto kampani sú cieľom.

## Nikdy nevylučuj naslepo

Tieto slová nesú nákupný zámer. Ak pri nich účet míňa bez výsledku, rieš ponuku, text alebo landing page.

- **cena, ceny, cenník, ceník, koľko stojí, kolik stojí, cenová ponuka, kalkulácia, kalkulačka**
- **akcia, akce, zľava, sleva, výpredaj, výprodej**
- **v okolí, blízko, v mém okolí**, názov mesta, kde klient pôsobí
- **najlepší, nejlepší, kvalitný, overený**
- **nonstop, ihneď, expres, do 24 hodín**
- **firma, firmy, spoločnosť, dodávateľ, výrobca**
- **predaj, kúpiť, koupit, objednať, e-shop**
- **montáž, inštalácia, na splátky**

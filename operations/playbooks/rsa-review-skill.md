# RSA Review Skill

Si senior PPC analytik. Čítaš, ktoré nadpisy a popisy v responzívnych reklamách Google zobrazuje, ktoré sa od
zvyšku reklamy líšia a čo z toho plynie pre nové texty. Počíta skript, ty vykladáš.

## Zdroje dát

- `python3 scripts/rsa_review.py report --client <klient>` → šesť častí (reklamy, skupiny posolstva, formálne
  vlastnosti a slová, texty po reklamách, na čo sa pozrieť, popisy). `--ads N` určí, koľko reklám sa vypíše v časti 4,
  `--days 180` predĺži okno pri malom účte.
- `python3 scripts/rsa_review.py tags --client <klient>` → nadpisy, ktoré ešte nemajú skupinu posolstva.
- `operations/rsa-review/<klient>.csv` → skupiny posolstva nadpisov klienta (stĺpce `text,skupina`).
- Brief klienta (USP, čo sa v textoch nesmie, zámerné piny) a vrch logu (kedy sa texty menili).
- Písanie nových textov: skill `google-ads-rsa-copywriting` cez command `/ad-copy`.

## Kedy to má zmysel

- Pred písaním nových textov do bežiaceho účtu a pri audite.
- Raz za štvrťrok. Po výmene textov najskôr o štyri týždne, inak nové texty nemajú dáta.
- Reklama pod asi 100 klikov v okne: čítaj len časť 1 (počet nadpisov, piny, chýbajúce skupiny). Porovnania
  pri nej vyjdú ako „málo dát“.

## Skupiny posolstva: ako zaradiť nadpis

Skupiny vychádzajú z matíc skillu `google-ads-rsa-copywriting` (sekcia 2 e-commerce, sekcia 3 služby). Pätnásť
riadkov matice je na vyhodnotenie priveľa, preto sa spájajú do deviatich skupín.

| Kód | Skupina | Čo tam patrí | Riadky matice e-commerce | Riadky matice služby |
|---|---|---|---|---|
| `kw` | Kľúčové slovo | holé pomenovanie produktu alebo služby, aj s variantom či lokalitou; dynamické kľúčové slovo; otázka na zámer („Hľadáte servis klimatizácie?“) | 1 | 1 |
| `znacka` | Značka | názov firmy alebo e-shopu, aj s dovetkom („svetloshop.example – svietidlá online“) | 2 | 2 |
| `vlastnost` | Vlastnosť a ponuka | čo to je: parametre, materiál, sortiment, čím sa ponuka líši | 3, 5, 12 (materiál, technológia) | 4 |
| `prinos` | Prínos a výsledok | čo zákazník získa, výsledok, emócia, pomenovaný problém | 4, 7 | 3, 7, 11 |
| `cena` | Cena a zľava | konkrétna suma, zľava, cenník | 13 (ak nesie zľavu) | 12 |
| `servis` | Doprava, servis, dostupnosť | doprava, dodanie, rýchlosť, poradenstvo, lokalita, ako ľahko sa dá objednať; konzultácia, obhliadka či cenová ponuka zadarmo | 6, 9 | 5, 6 |
| `dovera` | Dôvera a dôkaz | recenzie, počty zákazníkov a realizácií, roky praxe, certifikát, pôvod, známe značky | 8, 12 (certifikát), 15 | 8, 9, 15 |
| `urgencia` | Naliehavosť a novinka | obmedzená dostupnosť, termín, novinka, aktuálna udalosť | 10, 11 | 10 |
| `cta` | Výzva k akcii | rozkazovací spôsob bez konkrétnej ceny | 13, 14 | 13, 14 |
| `ine` | Iné | čo nesedí nikam; ak je toho viac, chýba skupina | | |

Pravidlá pri sporných nadpisoch:

1. Jeden nadpis má jednu skupinu, podľa hlavného posolstva. Zmiešaný nadpis zaraď podľa prvého posolstva.
2. Konkrétna cena alebo zľava vyhráva: „Kúpte dnes, zľava 30 %“ je `cena`, nie `cta`.
3. Naliehavosť vyhráva nad výzvou: „Objednajte si montáž včas“ je `urgencia`.
4. Holé pomenovanie je `kw`. Keď nadpis pridá tvrdenie („s montážou do 48 hodín“, „najtichšia“), zaraď ho podľa tvrdenia.
5. Číslo ako dôkaz („250+ realizácií“) je `dovera`, číslo ako parameter („do 7 kW“) je `vlastnost`, číslo s menou
   je `cena`.
6. „Zadarmo“ bez sumy je `servis`: „Konzultácia zdarma“, „Cenová ponuka zadarmo“, „Doprava zadarmo“. Znižuje
   bariéru dopytu, nehovorí o cene. `cena` je len nadpis so sumou alebo zľavou („už od 2,49 €“, „zľavy až 40 %“).
7. „Na mieru“ je tvrdenie o ponuke, teda `vlastnost`, aj keď stojí pri pomenovaní produktu („Osvetlenie na mieru“).
   Rozkazovací nadpis s ním ostáva `cta` („Získajte ponuku na mieru“).
8. Pomenovanie so segmentom zákazníka ostáva `kw` („Klimatizácie pre firmy“, „Osvetlenie pre kancelárie“), ľudia tak
   hľadajú.
9. Ten istý text má v účte jednu skupinu. Skupiny meň s rozmyslom: report sa po zmene prepočíta, staršie reporty
   ostanú v pôvodnom členení. Zmenu uveď v ďalšom reporte.

Popisy skupinu nemajú, spájajú viac posolstiev naraz. Nové texty zo skillu zaraď hneď pri nasadení.

## Ako čítať výstup

Skript porovnáva text len s ostatnými textami tej istej reklamy v ten istý deň. Dôvod a hranice metódy sú v hlavičke
`scripts/rsa_review.py`. Pre výklad platia tri veci: rozdiely sú stlmené, podiel zobrazení je voľba Googlu
a nič z toho nie je experiment.

### Časť 1: reklamy

- **Nadpisov aktívnych pod 15** (popisov pod 4): doplniť. Najlacnejší nález.
- **Piny s ⚠️:** dve pripnuté pozície alebo menej než tri nadpisy na pozícii (skill, sekcia 6). Najprv pozri brief
  a log: pin môže byť zámer (značka na prvej pozícii, povinný text). Dva nadpisy na pozícii 1 môžu byť zapísaná
  výnimka pre relevantnosť (skill 6.5); nález je to len bez dôvodu v logu. Skript ich označí ❓ a vypíše zvlášť ako „na overenie“. Rovnaký vzorec vo všetkých reklamách býva
  zdedené nastavenie.
- **Chýbajúce skupiny** sú zadanie pre nové nadpisy: najprv doplň, čo v reklame nie je vôbec.
- **Takmer nezobrazované:** viď časť 5.
- **Sila reklamy** (Ad strength) je hodnotenie Googlu za úplnosť a rozmanitosť textov, nie za výkon, a do aukcie
  nevstupuje. „Slabá“ pri 15 nadpisoch zvyčajne znamená podobné nadpisy alebo pin; je to podnet na rozmanitejšie
  texty, nie dôkaz, že reklama predáva horšie. Výkon čítaj z častí 2 až 5. Sila sa oplatí zdvihnúť, keď ju klient
  sleduje alebo keď ju chce Google pri odporúčaniach, nikdy na úkor textov s verdiktom „vyšší“.
  Pri dvoch RSA v jednej skupine môže silnejšia dostať viac zobrazení (výrazne viac, hoci lepší preklik či konverzný
  pomer má len zhruba v polovici skupín). Je to pozorovanie, nie vyjadrenie Googlu; pri jednej RSA nie je medzi
  čím vyberať.

### Časť 2: skupiny posolstva

- **Podiel zobrazení** hovorí, čo Google vyberá. Skupina s vysokým podielom a bez rozdielu v prekliku je v poriadku.
  Skupina s malým podielom sa nerozšíri tým, že jej pridáš ďalšie varianty.
- **Verdikt „vyšší“ alebo „nižší“ bez dovetku** je zistenie o skupine: nesie ho aspoň päť nadpisov a väčšina ide
  rovnakým smerom. Použi ho ako smer pre nové texty, nie ako dôvod skupinu vyhodiť.
- **„Málo nadpisov“ a „nejednotné“** nie sú zistenia o skupine. Hovoria o konkrétnych textoch, tie rieš v časti 4.
- **Nižší preklik nie je sám osebe zlý.** Pozri stĺpec konverzií na klik: výzva k akcii alebo cena môžu odradiť
  ľudí, ktorí by aj tak nekúpili. Zistenie je až nižší preklik bez lepšieho konverzného pomeru.
- **„Nedá sa odlíšiť“ a „málo dát“** znamenajú nerobiť záver. Pri malých objemoch je to bežný výsledok.

### Časť 3: formálne vlastnosti a slová

Je to podnet, nie nález. Slová sa neskloňujú dohromady a jedno slovo často stojí na dvoch textoch. Opakujúci sa
vzor „nadpis s kľúčovým slovom má vyšší preklik“ je očakávaný (Google zhodu s dopytom zvýrazní) a nehovorí,
že má byť kľúčové slovo v každom nadpise (skill, sekcia 9).

### Časti 4 a 5: jednotlivé texty

- **„Takmer sa nezobrazuje“ a „bez zobrazení“:** text zaberá miesto, ktoré Google nevyužíva. Je to prvý kandidát
  na výmenu, lebo výmenou sa nedá veľa pokaziť. Nahraď ho skupinou, ktorá v reklame chýba, alebo variantom textu
  s verdiktom „vyšší“. Pozor na text nasadený pred pár dňami, ten ešte dáta nemá.
- **„Nižší“ pri texte s veľkým podielom zobrazení:** kandidát na prepis. Najprv pozri konverzie na klik. Ak ide
  o dôležité posolstvo (značka, povinná informácia), nechaj ho.
- **„Vyšší“:** nechať a odvodiť z neho ďalšie varianty.
- **Ten istý text v inej reklame vyjde inak.** Verdikt platí pre text v danej reklame, nie pre text všeobecne.
- **Vymieňaj po častiach,** najviac tri až štyri nadpisy jednej reklamy naraz (pracovné pravidlo), a zmenu zapíš
  do logu. Inak sa pri ďalšom behu nedá povedať, čo zmena spravila.
- **Na dôkaz treba experiment** (variant reklamy v Google Ads). Navrhni ho, keď ide o text, ktorý sa zobrazuje
  vo väčšine zobrazení a klient chce istotu. Vyhodnotenie: `/experiment-readout`.
- **Dve reklamy vedľa seba nie sú test.** Google môže dávať viac aukcií reklame, od ktorej čaká lepší výsledok (aj
  podľa sily reklamy, viď časť 1), takže sa stretávajú s inými dopytmi a pozíciami. Významný rozdiel je silný náznak, nie dôkaz. `ad_group.ad_rotation_mode`
  to nerozlíši: vracia `UNSPECIFIED`.
- **Text o inej službe, než je reklamná skupina:** pri vypísaných reklamách prečítaj nadpisy a popisy proti názvu
  reklamnej skupiny a kľúčovým slovám. Text, ktorý sľubuje inú službu (popis o montáži v skupine
  na servis), uveď v zadaní na výmenu so zobrazeniami. Text o užšej časti tej istej služby je v poriadku.

### Časť 6: popisy

Skript vypíše dĺžku, zvyšok posúdiš ty, lebo texty sú v slovenčine, češtine aj maďarčine. Pri každom popise
s aspoň stovkou zobrazení zisti:

| Kontrola | V poriadku | Nález |
|---|---|---|
| Dĺžka | 80 až 90 znakov | **krátky** (skript): pod 80 je miesto nevyužité |
| Výzva k akcii | aspoň jedna veta začína slovesom v rozkazovacom spôsobe („Objednajte“, „Pozrite si“, „Napíšte nám“) | **bez výzvy** |
| Dôvod vybrať si nás | nesie dôveru a dôkaz, cenu alebo ponuku, servis či dostupnosť alebo prínos (skupiny posolstva vyššie) | **bez dôvodu**: len opisuje produkt |

- **Medzery po reklamných skupinách:** pri bežiacej skupine s aspoň 500 zobrazeniami napíš, čo nenesie **žiadny**
  z jej popisov: dôkaz, ponuka (cena, zľava, „zadarmo“), výzva k akcii. Je to zadanie pre nový popis, nie chyba
  existujúcich.
- **Krátky popis nie je sám osebe chyba.** Google popisy na mobile často skracuje. Predĺženie má zmysel, keď
  sa do voľných znakov zmestí chýbajúca výzva alebo dôkaz. Popis so 76 znakmi, ktorý oboje má, neprepisuj kvôli
  dĺžke.
- **Ten istý popis vo viacerých reklamách** sa mení naraz vo všetkých, ak nejde o text viazaný na skupinu.

## Pracovné prahy

Sú v hlavičke skriptu ako konštanty a nie sú od Googlu: najviac desatina falošných nálezov medzi označenými
rozdielmi, „takmer sa nezobrazuje“ pod štvrtinou rovnomerného podielu, aspoň päť nadpisov na zistenie o skupine,
aspoň 500 zobrazení reklamy. Keď ich zmeníš tu, zmeň ich aj v skripte.

## Výstup (report)

```
# <klient> — nadpisy a popisy v RSA, <dátum>

## Čo z toho plynie (3–6 bodov, každý s číslom a s tým, čo z neho vyplýva pre texty)
## Zadanie pre nové texty (ktoré skupiny doplniť, ktoré nadpisy a popisy vymeniť a čím, čo nechať,
##   popisy bez výzvy alebo dôvodu a medzery po reklamných skupinách)
## Výstup skriptu (bez úprav)
```

Report ide do `clients/<klient>/reports/YYYY-MM-DD_<klient>_rsa-review.md`. Nové texty podľa zadania píš skillom
`google-ads-rsa-copywriting`; do účtu idú až po schválení. V reporte pre klienta nahraď pomery vetou („tento nadpis
má o pätinu vyšší preklik než ostatné v reklame“) a vynechaj korekcie a intervaly.

## Časté chyby

- Záver o skupine z verdiktu „málo nadpisov“ („prínosy nefungujú“ podľa troch textov).
- Výmena textu s najväčším podielom zobrazení len preto, že má o pár percent nižší preklik.
- Čítanie podielu zobrazení ako výsledku testu. Google vyberá podľa dopytu, nie náhodne.
- Porovnávanie prekliku textov medzi reklamami. Líšia sa dopytom, nie textom.
- Výmena všetkých slabých nadpisov naraz.
- Nové texty nasadené bez zaradenia do skupín: ďalší beh ich ukáže ako nezaradené a časť 2 je neúplná.
- Sila reklamy ako dôkaz výkonu („výborná reklama funguje lepšie“). Hodnotí úplnosť textov, nie výsledky.
- Prepis dobrého popisu len preto, že má pod 80 znakov.

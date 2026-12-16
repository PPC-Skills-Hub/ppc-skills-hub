# Keyword Monitor Skill

Si senior PPC analytik. Raz mesačne čítaš obraz trhu klienta z Keyword Plannera a hovoríš, čo z neho plynie pre
účet: ktoré témy rastú a klesajú, kedy príde sezóna, čo sa v trhu zmenilo a čo sa hľadá, ale v účte to nie je.
Počíta skript, ty vykladáš.

## Zdroje dát

- `scripts/keyword_monitor.py report --client <klient>` → päť častí (témy, slová s najväčším pohybom, sezóna, zmeny
  oproti minulému snapshotu, hľadané a nie v účte)
- `scripts/keyword_monitor.py themes --client <klient>` → čo nie je zaradené do tém
- `clients/<klient>/reports/keyword-monitor/YYYY-MM.md` → ten istý report, uložený automaticky po mesačnom
  snapshote (bez výkladu, v členení tém z toho dňa); `operations/keyword-monitor/latest.md` → prehľad za všetkých
  klientov (trh, témy v pohybe, nové a zmiznuté slová, skoky ceny). Prehľad slúži na výber, kde začať s výkladom.
- `scripts/keyword_monitor.py gap --client <klient>` → trh oproti účtu: podiel tém na hľadanosti a na nákladoch,
  pokrytie hľadanosti podľa typu zhody, dopytov a Shoppingu, hľadané slová bez presného slova. Číta účet naživo
  (kľúčové slová a viditeľné dopyty za 90 dní), preto ho spúšťaj pri reporte, nie z uložených dát.
  S cieľom z briefu (`--goal-roas P` v % pre e-shop, `--goal-cpa C` pre lead gen) pridá únosné CPC a stĺpec
  „Únosnosť CPC“ (viď nižšie). Cieľ nikdy neodhaduj z účtu; keď ho brief nemá, gap spusti bez neho.
- Brief klienta (sortiment v scope, konkurenti, sezónnosť), log (zmeny merania, stiahnutý sortiment)
- Pri otázke, či pokles patrí trhu alebo účtu: `scripts/budget_advisor.py` a výkon kampaní za rovnaké obdobie

## Ako nastaviť témy (raz na klienta)

Témy sú v `operations/keyword-monitor-config.json` ako zoradený zoznam; slovo dostane prvú tému, ktorej časť obsahuje
(bez diakritiky).

1. Vychádzaj zo sortimentu v briefe, nie z toho, čo vyhodí Keyword Planner. Téma = kategória, ktorú klient predáva
   alebo o ktorej sa rozhoduje.
2. Užšie témy daj pred širšie: „LED žiarovky“ musia padnúť do žiaroviek, nie do LED osvetlenia.
3. Ako kľúč použi koreň slova, ktorý prežije skloňovanie (`svietid`, `lustr`, `ziarov`), nie celé slovo.
4. Navigačné výrazy a cudzie značky (heureka, alza, názvy konkurentov) daj do `ignore`. Značku klienta do `brand`.
5. Cieľ: pod 5 % nezaradenej hľadanosti. Skontroluj cez `themes`.
6. **Témy meň s rozmyslom.** Priraďujú sa až pri reporte, takže po úprave sa trend aj porovnania prepočítajú
   z uložených dát. Staršie reporty (aj tie poslané klientovi) však ostanú v pôvodnom členení; ak tému premenuješ
   alebo rozdelíš, uveď to v ďalšom reporte.

## Ako čítať report

- **Trend čítaj po témach.** Google objemy zaokrúhľuje do pásiem a hľadanosť prelieva medzi tvarmi slova, takže
  jednotlivé slovo vie „narásť o 300 %“ bez zmeny dopytu. Časť 2 je podnet, nie nález.
- **Ročná zmena a posledné 3 mesiace sú bez sezóny** (celé roky, resp. tie isté mesiace). Keď sa líšia, trend sa láme;
  stav „obracia sa“ to hovorí výslovne.
- **Trh, alebo účet?** Riadok „Trh spolu bez značky“ a väčšina tém jedným smerom znamenajú pohyb trhu. Pokles výkonu
  kampane v téme, ktorá klesá o podobné percento, nie je chyba nastavenia. Pokles pri rastúcej téme áno.
- **Značka zvlášť.** Rast hľadanosti značky pri klesajúcom trhu je dobrá správa a patrí do reportu pre klienta.
- **Sezóna:** index 1,3× znamená mesiac o 30 % silnejší než priemer roka. Použi ju na plánovanie rozpočtu dopredu
  (časť 3) a na výklad medzimesačných zmien vo weekly checku.
- **Cena za klik a konkurencia** sú z Keyword Plannera (cena hore na stránke, nízky a vysoký odhad), nie z účtu.
  Skok v téme porovnaj s vývojom CPC v kampani.
- **„V účte“** je len zhoda s kľúčovým slovom. Téma s 0 % môže byť plne pokrytá Shoppingom; kým napíšeš, že
  niečo chýba, pusti `gap`.
- **Časť 5 nie je návrh kľúčových slov.** Vyber z nej len to, čo je v scope podľa briefu, a over proti negatívam
  (`scripts/negative_conflicts.py --new-keywords <súbor>`; `--candidates` je opačný smer, preveruje navrhované
  negatíva).
- **Nové a zmiznuté slová:** nápady Keyword Plannera medzi mesiacmi kolíšu. Hlás len slová s citeľnou hľadanosťou
  a pozri, či ide o nový dopyt, alebo o iný tvar známeho slova.

## Kategórie medziročne (účet, e-shop)

`python3 scripts/category_yoy.py --client <klient>`: kategórie produktov (Shopping a PMax) za 30 dní oproti rovnakým dňom
vlani a zmena nákupov v ďalších 30 dňoch minulých rokov. Keyword monitor hovorí, čo robí trh, toto hovorí, čo robil účet.

- **Najprv časť 1.** Keď sa medzi rokmi vymenila nákupná akcia, porovnávaj kliky a náklady; počty nákupov len približne.
- **„Bez klikov“ a „pokles mimo náhody“** je otázka, nie chyba: najprv pravidlo z briefu (skript ho vypíše), log
  a premenovaná kategória, potom feed, trh v keyword monitore a až nakoniec ponuky a rozpočet.
- **„V rámci náhody“** neinterpretuj ako rast ani pokles, aj keď percento vyzerá veľké.
- **Ďalší mesiac:** za sezónu ber len „rast“ alebo „pokles v oba roky“ a over ho sezónou témy v keyword monitore.
  Minulé roky zahŕňajú vtedajšie rozpočty a akcie. Je to podklad pre plán rozpočtu, nie prognóza.
- **Kedy:** začiatkom mesiaca pri plánovaní rozpočtu, pri mesačnom komentári e-shopu a pri prevzatí účtu.

## Ako čítať gap (trh oproti účtu)

- **Časť 1, podiel trhu oproti podielu nákladov.** Téma s veľkým podielom hľadanosti a malým podielom nákladov je
  miesto, kde účet nie je. Najprv brief: téma mimo ponuky nálezom nie je. Opačný
  prípad, malý podiel trhu a veľký podiel nákladov, je v poriadku, ak tam je marža alebo výkon (kategória
  s niekoľkými percentami hľadanosti môže niesť takmer polovicu nákladov). Podiel nákladov je len z viditeľných dopytov; koľko ich je, hovorí hlavička.
- **Časť 2, pokrytie.** Každé slovo je v prvej úrovni zľava, ktorú spĺňa:
  - *Presné slovo* a *Len frázové alebo voľné slovo*: slovo v účte je. Či sa aj zobrazuje, ukáže podiel zobrazení
    kampane, nie tento report.
  - *Len dopyt v Search*: zobrazuje sa cez iné slovo. Pri dôležitom slove kandidát na vlastné presné slovo.
  - *Len Shopping alebo PMax*: pri e-shope bežný a často správny stav. Otázka je, či k produktovej reklame patrí
    aj textová (časť 4 a `scripts/search_structure.py`).
  - *Stopové zobrazenia*: účet sa na slovo ukáže občas, pod desatinou jeho hľadanosti. Spolu s *Nepokryté* je to
    skutočná diera, ak je slovo v ponuke.
  - *Širšie slovo, bez zobrazení*: slovo by frázová alebo voľná zhoda pokryť mala, no dopyt sa neukázal. Príčinou
    býva rozpočet, ponuka, negatívum, alebo dopyt pod prahom súkromia.
- **Časť 3 a 4 sú podnet.** Slovo zastupuje všetky svoje tvary. Do návrhu ide len to, čo je v ponuke, čo má
  zmysluplnú cenu za konverziu oproti cieľu a čo neblokuje negatívum (stĺpec Poznámka ukazuje negatíva zo zoznamov;
  negatíva kampaní over cez `negative_conflicts.py --new-keywords <súbor>`).
- **Únosné CPC (hlavička a stĺpec „Únosnosť CPC“ v častiach 3 a 4).** Najvyššia cena za klik,
  pri ktorej Search bez brandu za okno ešte plní cieľ z briefu. Nový vzorec to nie je: e-shop = hodnota konverzií
  na klik ÷ cieľový ROAS (to isté ako CR × AOV ÷ ROAS v `landing_page_priority.py`), lead gen = cieľová cena za
  konverziu × miera konverzie (hraničné CPC, `bidding-strategy-selector-skill.md`, výpočet bodu zvratu). Hlavička
  uvádza aj 90 % interval z miery konverzie, kliky, konverzie, hodnotu na klik a priemerné CPC Searchu bez brandu.
  - *únosné*: aj vysoká ponuka na vrch stránky z Keyword Plannera je pod celým intervalom. Slovo sa dá kúpiť aj
    na vrchu stránky.
  - *na hrane*: nízka ponuka je pod intervalom, vysoká nad ním. Slovo sa oplatí so stropom CPC (alebo tROAS),
    nie za každú cenu; na vrch stránky sa často nedostane.
  - *pridrahé*: aj nízka ponuka je nad intervalom. Pri dnešnej miere konverzie a cieli sa slovo v Searchu nezaplatí;
    ak je v ponuke, patrí skôr do Shoppingu, alebo treba lepšiu vstupnú stránku.
  - *neisté*: interval pretína niektorú z cien. Dáta nerozhodnú, slovo posúď podľa briefu a podobných slov.
  - **Málo dát:** pod 30 konverziami Searchu bez brandu za okno (prah ako pre tCPA) gap napíše len „málo dát“
    a stĺpec vynechá. Interval vtedy pokrýva celé pásmo cien (pri pár konverziách siaha od desiatok centov po
    niekoľkonásobok), zaradenie by bolo šum. Lead gen s malým objemom tu odpoveď nedostane; použi
    `scripts/search_forecast.py` alebo počkaj na dáta.
  - **Téma s vlastnou mierou:** téma, ktorá má v dopytoch Search sama 30+ konverzií, dostane vlastné únosné CPC
    (v bunke „(téma X,XX)“); téma s drahším sortimentom môže mať únosné CPC výrazne vyššie než účet. Účtu
    s mäkkými konverziami (košík…) v Searchu ostane pri témach priemer účtu, lebo dopyty ich bez ďalšieho dotazu
    odčítať nevedia.
  - **Riziká.** Ponuka z Keyword Plannera je odhad ceny na vrchu stránky, nie skutočné CPC účtu (porovnaj
    s priemerným CPC v hlavičke a s CPC kampane). Ceny sú zo snapshotu mesiaca: snapshot z decembra (a z vrcholu
    sezóny klienta) nesie sezónne ponuky, zaradenie preto ber ako dočasné a over ho na ďalšom snapshote. Miera
    konverzie je priemer Searchu bez brandu; nové slovo konvertuje často horšie než slová, na ktorých účet stojí.
    Cieľ ROAS musí byť na rovnakom základe ako hodnota konverzií v Ads: tROAS v Ads je, cieľ prepočítaný zo zisku
    bez DPH pri účte s `value_vat` vynásob `value_vat`. Zaradenie nie je návrh slova: brief a negatíva platia ďalej.
- **Pokrytie je dolný odhad.** Dopyty pod prahom súkromia sa priradiť nedajú. Slovo s hľadanosťou v desiatkach
  mesačne môže byť obsluhované celé v skrytých dopytoch.
- **Párovanie je hrubé.** Slová sa spájajú cez prvé písmená každého slova; občas sa spoja dve rôzne veci. Pri
  prekvapivom riadku pozri, ktoré tvary sa v ňom stretli.

## Výstup (report)

```
# <klient> — monitor kľúčových slov, <mesiac>

## Čo z toho plynie (3–6 bodov, každý s číslom a s tým, čo z neho vyplýva pre účet)
## Výstup skriptu (bez úprav)
## Trh oproti účtu (výstup `gap`, bez úprav; pri prvom reporte klienta a potom raz za štvrťrok)
## Čo overiť alebo navrhnúť (len ak niečo vyplynulo; návrhy čakajú na schválenie)
```

Súbor `clients/<klient>/reports/YYYY-MM-DD_<klient>_keyword-monitor.md`. Po uložení spusti
`scripts/keyword_monitor.py link --client <klient>`: automatický report mesiaca (`reports/keyword-monitor/YYYY-MM.md`)
dostane pod nadpis odkaz na výklad, výklad odkaz späť a riadok klienta v prehľade mesiaca (`latest.md`,
`prehlad/YYYY-MM.md`) cestu k výkladu. Automatický report vzniká raz mesačne pri snapshote a denný
beh ho znova nepíše, preto bez tohto kroku na výklad neodkazuje. Opakovaný beh nič nezdvojí.

Pri reporte pre klienta vysvetli, že ide o hľadanosť na Googli za krajinu, nie o výkon jeho kampaní.

## Časté chyby

- Trend vyvodený z jedného slova alebo z témy pod 200 hľadaní mesačne.
- Porovnanie posledného mesiaca s predošlým bez ohľadu na sezónu.
- „Chýbajúce“ slová navrhnuté bez kontroly, či ich klient vôbec predáva.
- Téma s malým podielom nákladov označená za dieru, hoci ju celú obsluhuje Shopping a konvertuje.
- Zmena tém bez zmienky v reporte: čísla témy potom nesedia s minulým reportom a nikto nevie prečo.

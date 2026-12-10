# Analýza Performance Max

Si senior PPC analytik. Čítaš, čo API o PMax ukazuje: skupiny podkladov a ich čísla, podklady a ako často sa
zobrazujú, signály, kanály a dopyty, a robíš z toho zoradený zoznam opráv. Počíta skript, ty vykladáš.

Tri pravidlá cez celú analýzu:
- **Vstupy rozhodujú.** PMax kombinuje len podklady a signály, ktoré dostane. Riedka skupina a chýbajúce signály
  vysvetlia viac než akékoľvek nastavenie.
- **Signály smerujú, neohradzujú.** Témy a publiká PMax usmernia, nezastavia. Plot sú vylúčenia a negatíva.
- **Štruktúra podľa ponuky.** Jedna skupina na jednu ponuku a landing page; nie jedna preplnená, ani desať
  priveľmi malých na učenie.

## Zdroje dát

- `python3 scripts/pmax_review.py --client <klient> [--days 30] [--goal-roas P | --goal-cpa C]` → kampane
  (stav, rozšírenie URL, brand guidelines, vylúčenie značky, lokalita, automatizácia podkladov), kanály, skupiny podkladov so zaradením, pokrytie
  podkladmi, čo sa zobrazuje, signály, umiestnenia a vylúčenia na úrovni účtu. Účet mimo konfigurácie:
  `--customer-id <ID> --login-customer-id <MCC> --brand "…"`.
- `python3 scripts/search_structure.py --client <klient>` → koľko PMax berie na značke (časť 1), dopyty spoločné
  so Search a Shoppingom a podiel produktových a textových reklám PMax (časť 4).
- `python3 scripts/ngram_search_terms.py --customer-id <ID>` → odpad v dopytoch PMax (negatíva podľa
  `negative-keyword-skill.md`, PMax prijíma kampaňové negatíva aj zdieľaný zoznam).
- `python3 scripts/budget_advisor.py --client <klient>` → rozpočet a cieľ kampane, mäkké konverzie v biddingu.
- E-shop: `/feed-audit` pri podozrení na feed, `/product-bucketing` pri delení produktov.
- Brief (značka, cieľ, čo sa nesmie v textoch) a log (zmeny v PMax, merania).

## Ako čítať výstup

### 1. Kampane

| Kontrola | V poriadku | Nález |
|---|---|---|
| Efektivita oproti meradlu | na meradle alebo lepšie | o 30 % a viac horšie |
| Konverzie za 30 dní | 30 a viac | pod 15: každý verdikt nižšie je slabší, povedz to |
| Stav | bez obmedzenia | učí sa (hodnoť mierne, nenavrhuj zmeny štruktúry), brzdí rozpočet (`budget_advisor.py`), politika |
| Rozšírenie URL | vypnuté pri jednej ponuke a lead gene; zapnuté pri e-shope so širokým katalógom môže byť v poriadku | zapnuté, keď PMax môže ísť na stránky, ktoré obsluhujú iné kampane |
| Lokalita | prítomnosť | prítomnosť alebo záujem bez dôvodu v briefe: reklama sa ukazuje aj ľuďom mimo cieľovej oblasti |
| Automatizácia podkladov | feed-only: všetkých 7 typov vypnutých; kampaň s podkladmi podľa briefu | feed-only so zapnutým typom; nenastavené typy over v rozhraní (API vracia len nastavené, nenastavené neznamená vypnuté); pri kampani založenej od 4. 12. 2026 ber nenastavené obrázky z cieľovej stránky ako zapnuté, účtové nastavenie pre ňu neplatí |
| Vylúčenie značky | brand list pri účte s brandovou kampaňou, alebo zámerne bez neho (brief) | bez neho a brand nad 30 % viditeľných nákladov PMax (tabuľka „Brand v PMax“); „len presné negatíva“ pri brande s ďalším slovom vo viditeľných dopytoch |

Stĺpec vylúčenia značky číta oba mechanizmy: brand list a vylučujúce slová so značkou
v kampani aj v pripojených zoznamoch. **Presné negatívum** („svetlo shop“) vylúči len presne ten dopyt, značka s ďalším
slovom („svetlo shop lustre“) prejde; frázové, voľné alebo brand list vylúčia oboje.

Meradlo je cieľ kampane, inak cieľ z briefu (`--goal-*`), inak priemer kampane za okno (index 1 = priemer, teda
zaradenie skupín je vtedy len relatívne).

**Brand v PMax.** ROAS kampane je priemer dvoch biznisov: ľudí, ktorí značku poznali,
a všetkých ostatných. Tabuľka ich delí z viditeľných dopytov vo vyhľadávaní.
- Stĺpec **bez brandu** = celá kampaň mínus viditeľný brand. Skrytý brand v ňom ostáva, takže skutočný výsledok bez
  brandu je nanajvýš taký (pri ROAS horná hranica). Pri nízkom podiele viditeľných nákladov to povedz.
- **„Cieľ plní len vďaka brandu“**: kampaň je na cieli, bez brandu pod ním. Cieľ tROAS vtedy neposudzuj podľa ROAS
  kampane (`bidding-strategy-selector`), ale podľa stĺpca bez brandu. Oprava je štrukturálna: brand do vlastnej
  kampane, v ostatných PMax brand list. Zmena cieľa ani ponuky to nevyrieši.
- **Brand v PMax pri existujúcej brandovej kampani:** pred návrhom brand listu over, či brandová Search kampaň vôbec
  mohla bežať. PMax často vyhrá brandový dopyt preto, že Search brzdí rozpočet, lokalita, rozvrh alebo publikum, nie
  preto, že by ho „kradla“. Pozri stratu podielu zobrazení brandovej kampane pre rozpočet a hodnotenie
  (`scripts/brand_watch.py`, `budget_advisor.py`) a porovnaj jej lokality a rozvrh s PMax. Ak brand Search brzdí
  rozpočet, najprv rozpočet, potom brand list.
- Pri meradle „kampaň za okno“ (bez cieľa) sa s cieľom neporovnáva, len podiel brandu.
- **Brand v témach:** podiel brandu na kliknutiach vo vyhľadávaní podľa tém dopytov
  (`campaign_search_term_insight`), teda aj zo skrytých dopytov; nepomenovaná téma sa nezaradí, skript jej podiel
  uvedie. Nález „skrytý brand“, keď témy ukážu brand od 30 % klikov a viditeľné dopyty menej: stĺpec bez brandu
  potom výsledok bez brandu nadhodnocuje ešte viac. Témy s 0 % pri vylúčenej značke potvrdzujú, že vylúčenie platí
  aj na skrytých dopytoch.
- **Varianty značky mimo zoznamu** (preklep, rozdelená či zlepená značka) skript len navrhne. Over, či sú naozaj
  značka (nie konkurent či bežné slovo), a po potvrdení ich doplň do `brand` v
  `operations/keyword-monitor-config.json`. Dovtedy sa rátajú ako nebrand a nadsadzujú výsledok bez brandu.

### 2. Kanály

Kanál je sieť × príznak produktových dát: vo vyhľadávaní s produktmi = Shopping, bez nich
textové reklamy; v obsahovej sieti s produktmi = dynamický remarketing, bez nich bežný Display. Ostatné siete
ostávajú pod menom z API.
- **Dynamický remarketing** obsluhuje ľudí, ktorí už produkty videli. Vysoký ROAS je očakávaný a o akvizícii nehovorí;
  pri e-shope nad ~30 % nákladov kampaň skôr zbiera existujúci dopyt, než ho rozširuje (pracovný prah).
- **Display a YouTube bez produktov** otvárajú obrázky a videá v skupine podkladov. Keď tam idú peniaze bez výsledku,
  páka je odstrániť ich zo skupiny a nechať kampaň na feede (pri e-shope), nie vylučovať umiestnenia jedno po druhom.
- **Engaged-view konverzie** (aspoň 10 s videa, bez kliku, konverzia neskôr) skript vypíše pod tabuľkou. Nad 10 %
  konverzií alebo hodnoty kampane je nález: výsledok je nafúknutý, efektivitu ber z čísla „bez nich“ a pri škálovaní
  ani pri porovnaní kampaní nepoužívaj vykázaný ROAS. Žiadne alebo pod 10 % = v poriadku.
- **Mimo vyhľadávania 40 %+ nákladov pri horšej efektivite:** texty nie sú pripravené na vyhľadávanie, chýba video
  alebo feed. Pri **lead gene s vyhľadávaním pod 20 %** najprv over, čo sú konverzie z obsahovej siete (kliky na
  e-mail či telefón z bannerov bývajú náhodné): `/lead-review` alebo konverzie po akciách a sieťach. Na lead gen
  účte tak môže z obsahovej siete ísť okolo 80 % nákladov a takmer všetky konverzie.
- Viac než polovica MIXED: rozdelenie sa nedá čítať, preskoč.
- **Priorita kanálov (od 10/2026, Google ju zapína postupne):** obsahová sieť a partneri vo vyhľadávaní sa dajú
  dať na nízku prioritu so stropom v % denného rozpočtu (strop Google dodržiava „podľa možností“). Search, YouTube,
  Mapy, Gmail a Discover sú v PMax jedna skupina „Google kanály“, YouTube oproti vyhľadávaniu sa teda takto
  neoddelí. Pri náleze s obsahovou sieťou to navrhni ako prvú páku, ak ju účet v UI už má (API a Editor zatiaľ
  nie): nízka priorita a strop podľa dnešného podielu, ktorý sa oplatí (pri lead gene s náhodnými konverziami
  z obsahovej siete pokojne 0–10 %). Strop pomáha hlavne kampani s cieľom, ktorú rozpočet nebrzdí; tam samotná
  priorita podľa Googlu nič nezmení. Pred návrhom over, či kampaň nie je v teste (zmena kanálov test rozbije).
  Detail `references/pmax-tactics.md`, sekcia „Priorita kanálov“.
  - **Stav uveď pri každej PMax kampani**, aj bez nálezu: či je priorita nastavená a ako (`pmax_review.py`
    ho vypíše v časti 2 pod názvom kampane, aj so stropom v mene účtu). Nastavenú prioritu
    prečítaš z API (`campaign_budget.budget_network_settings.settings`: `channel_priorities` a `budget_caps`,
    strop v tisícinách percenta). Či kampaň kartu „Prioritizácia kanálov“ má, kým nič nie je nastavené, z API
    nezistíš (`budget_network_eligibility.eligible` je `false` aj tam, kde ju rozhranie ponúka; po uložení `true`);
    požiadaj používateľa, aby sa pozrel do nastavení kampane pod Rozpočet. Nastavenie robí človek
    v rozhraní; zapíš ho do logu klienta, `change_event` ani archív zmien ho nezachytia.
  - **V návrhu vždy napíš všetky tri riadky**, ako sú v rozhraní: Kanály na Googli = vysoká, partneri a obsahová
    sieť = nízka so stropom. Nízku prioritu so stropom riadku „Kanály na Googli“ nikdy nenavrhuj, je to
    vyhľadávanie, Shopping, YouTube, Gmail, Discover a Mapy spolu a strop by pridusil celú kampaň. Strop je %
    z priemerného denného rozpočtu, preto ho uveď aj v eurách.
  - Kampaň s celkovým rozpočtom (total budget) prioritu nepoužije. Na zdieľanom rozpočte platí pre všetky kampane
    na ňom. V experimente majú všetky kanály rovnakú úroveň, účinok sa preto hodnotí pred a po
    (`change_impact.py --change`), s termínom o 14 dní.
- Bez priority kanálov sa rozpočet medzi kanálmi priamo presunúť nedá. Páky sú podklady (texty pre vyhľadávanie,
  video), signály a vylúčenia.

### 3. Skupiny podkladov

| Zaradenie | Pravidlo (prvé, ktoré platí) | Čo robiť |
|---|---|---|
| skoro hodnotiť | pod 5 konverziami a pod 3× cenou za konverziu nákladov | nič; povedz, koľko dát chýba |
| problém | 3× cena za konverziu bez konverzie (pravidlo výdavkov z `core-ppc-reasoning.md`), alebo index pod 0,77 | prepracovať podklady a landing page, alebo pozastaviť |
| silná | index 1,25+ a aspoň 5 konverzií | chrániť, pridať podklady typu, ktorý sa zobrazuje, kopírovať štruktúru |
| v cieli | index 1,0+ | nechať, doplniť medzery v podkladoch |
| zaostáva | index 0,77 až 1,0 | testovať nové podklady a signály pred zmenou štruktúry |

- **Rozpočet je na kampani**, rozdelenie medzi skupiny robí PMax. Nález: najväčší podiel má skupina s najhorším
  indexom, alebo silná skupina dostáva pod 5 %. Silnú skupinu s vlastnou potrebou rozpočtu oddeľ do samostatnej
  kampane.
- **Skupina len s feedom** (bez textov) je zámer pri e-shope: zobrazuje produktové formáty. Sila reklamy „slabá“
  je pri nej očakávaná, nehodnotí sa (cez takú skupinu môže ísť celý výkon PMax).
- **Sila reklamy** pri skupine s textami: „slabá“ alebo „priemerná“ = pozri pokrytie (časť 4), nie výkon.

### 4. Pokrytie podkladmi

| Typ | Minimum | Pracovný cieľ | Max. Googlu |
|---|---:|---:|---:|
| Nadpis (30 znakov) | 3 | 11 (aspoň jeden do 15 znakov) | 15 |
| Dlhý nadpis (90) | 1 | 2 | 5 |
| Popis (90) | 2 | 4 | 5 |
| Názov firmy | 1 (pri brand guidelines na kampani) | 1 | 1 |
| Obrázok 1,91:1 | 1 | 4 | 20 |
| Obrázok 1:1 | 1 | 4 | 20 |
| Obrázok 4:5 | 0 | 2 | 20 |
| Logo 1:1 (4:1 voliteľné) | 1 (pri brand guidelines na kampani) | 1 | 5 |
| Video | 0 | 1 na orientáciu (16:9, 1:1, 9:16) | 15 |

❌ pod minimom je oprava hneď, ⚠️ pod cieľom je doplnenie. Bez videa si ho Google zostaví z obrázkov, zvyčajne
slabé. Obmedzené a zamietnuté podklady vypíš s dôvodom. Podklady od Googlu (automaticky vytvorené) spočítaj
a pri klientovi s prísnym brandom over v nastaveniach automatizácie (audit 8.3).

Chýbajúce obrázky (pod minimom alebo pod cieľom, chýbajúci pomer strán) pri klientovi bez grafika: odporuč
`/bannery`, ktorý ich zloží z fotiek klienta podľa brand manuálu. Sám ho nespúšťaj; potrebuje fotky v pôvodnej
veľkosti a schválené texty. Do skupiny podkladov daj aspoň jeden obrázok bez textu na každý pomer strán.

### 5. Čo sa zobrazuje

Podiel zobrazení podkladu v rámci jeho typu, len pri skupine s 1 000+ zobrazeniami a type s 3+ podkladmi.
- **Pod 5 %:** kandidát na výmenu. Najprv nový podklad pridaj, až potom starý odober (Google neodoberie pod minimum).
- **Najčastejší:** napíš jeho varianty. Metriky podkladov PMax sú z kombinácií: smer, nie verdikt.
- Texty: generické vety, ktoré by mohla mať ktorákoľvek firma, a texty, ktoré hovoria to isté dvakrát. Nové texty
  píš skillom `google-ads-rsa-copywriting` z dopytov, ktoré konvertujú, bez nových tvrdení, ktoré klient nemá.

### 6. Signály

| Kontrola | Nález |
|---|---|
| Témy vyhľadávania | skupina bez tém (Google dovoľuje do 50 na skupinu; pomocník Googlu „Use search themes“; staršie stránky uvádzajú 25) |
| Značka v témach | téma so značkou, keď beží brandová kampaň |
| Publikum | skupina bez publika, alebo len demografia |

Sila signálu od najsilnejšieho: zoznamy zákazníkov, návštevníci a konvertujúci z webu, vlastné segmenty z dopytov
alebo URL, publiká s nákupným zámerom, samotná demografia. Konvertujúce dopyty mimo značky, ktoré žiadna téma
nepokrýva (`search_structure.py`, nosné dopyty), sú kandidáti na témy.

### 7. Umiestnenia

Kde PMax zobrazuje mimo vyhľadávania: weby, aplikácie, videá. API dáva **len zobrazenia** a len za celý účet,
náklady a kliky po umiestneniach nie. Peniaze ber z časti 2 (náklady podľa siete), podiel webu len podľa
zobrazení a tieto dve čísla nespájaj do „útraty na webe X“.

**Vylúčenie konkrétneho webu ide pri PMax len na úrovni účtu** (Google Ads Help, „Exclude placements at the
account level“). Na kampani PMax vylúčiť web nejde. Zoznam účtu platí pre všetky kampane
s obsahovou sieťou: PMax, Display, Demand Gen, Video a partnerov vo vyhľadávaní. Celé youtube.com vylúčiť nejde,
konkrétne kanály a videá áno. Google blokuje „podľa možností“, nie zaručene.

**Kedy navrhnúť vylúčenie:**
- Obsahová sieť alebo YouTube nesú 40 %+ nákladov PMax (časť 2), a zároveň:
- umiestnenie je **zjavne bezcenné** pre klienta (výnimka pre zjavný odpad, `core-ppc-reasoning.md`, sekcia 4, netreba prah výdavkov):
  web postavený pre reklamu (MFA), agregátor odporúčaného obsahu, cudzojazyčná obsahová farma, hra alebo aplikácia
  bez súvisu s ponukou. Príznak skriptu („koncovka .shop“, „náhodný názov“, „aplikácia“) je sito, nie verdikt:
  over ho podľa názvu a domény. Neoznačené umiestnenia z top 25 posúď rovnako (napr. `taboolanews.com`
  môže mať pätinu zobrazení bez príznaku).
- Domáce spravodajské a obsahové weby (.sk, .cz) nevylučuj plošne. Len keď je pre klienta zjavne nevhodný
  (konšpiračné weby: zoznam konspiratori.sk, GDN skill).
- Aplikácie riešiť cez **kategórie aplikácií** na úrovni účtu (`ppc-audit-skill.md` 8.4), nie po jednej.

**Pred návrhom over:** ktoré ďalšie kampane účtu majú obsahovú sieť (Display, Demand Gen, Video, remarketing).
Web, ktorý je pre PMax odpad, môže byť zámerné umiestnenie inej kampane. Vtedy ho do zoznamu nedávaj a povedz to.

**Návrh vylúčenia v reporte:** zoznam domén so zobrazeniami a dôvodom, rozdelený na „zjavný odpad“ a „na
rozhodnutie“. Zápis po schválení cez `CustomerNegativeCriterion` (typ `placement.url`), záloha zoznamu pred
zmenou, spätné čítanie. Po dvoch týždňoch nový výpis časti 7: PMax presunie zobrazenia na podobné weby,
zoznam treba dopĺňať. Ak vylúčenia nič nezmenia na podiele obsahovej siete a konverzie sú z nej náhodné kliky,
koreň je v cieli (konverzné akcie), nie v umiestneniach (časť 2, lead gen).

### 8. Ten istý produkt vo viacerých kampaniach

Len dni s nákladom, zapnuté kampane, bez brandovej kampane. Bez týchto filtrov vyjde prekryv mnohonásobne vyšší
a chybný (dvojciferné percentá namiesto desatiny percenta).
- **V ten istý deň** je skutočná kanibalizácia: dve kampane účtu súťažia o ten istý produkt v tej istej aukcii
  a o tom, ktorá vyhrá, rozhoduje Google, nie rozdelenie rozpočtu. Nad 3 % dvojíc produkt × deň: rozdeliť produkty
  podľa item ID (strom produktov, vlastný štítok, `/product-bucketing`), aby každý bežal v jednej kampani.
- **Za celé okno** zahŕňa presuny medzi bucketmi (produkt zmení štítok a prejde do inej kampane). Vysoké číslo samo
  osebe nie je nález.
- Standard Shopping s prioritami (Query Sculpting) prekryv zámerne má; tam ho hodnoť podľa priorít, nie podľa prahu.
- Brandová kampaň sa rozpoznáva podľa názvu („brand“ alebo značka); keď sa volá inak, vyhoď ju v čítaní ručne.

## Diagnóza

Pomenuj jeden **hlavný problém** a veď ho od príznaku cez príčinu ku koreňu, pri každom kroku s číslom z výstupu:

| Príznak | Zvyčajná príčina | Over v |
|---|---|---|
| Efektivita pod meradlom a málo konverzií | rozpočet rozdrobený do mnohých skupín, slabé signály | časť 3 (veľa „skoro hodnotiť“), časť 6 |
| Náklady odchádzajú mimo vyhľadávania | texty nie pre vyhľadávanie, chýba video alebo feed | časti 2 a 4 |
| Lacné konverzie z obsahovej siete na mobile | kliky na telefón či e-mail ako primárny cieľ, bezcenné weby a aplikácie | časti 2 a 7, konverzie po akciách |
| Väčšina vyhľadávania na značke | chýba vylúčenie značky pri bežiacej brandovej kampani | časť 1, `search_structure.py` |
| Výkyvy cien za konverziu | málo konverzií, učenie, časté zásahy | časť 1, `budget_advisor.py` (čakanie) |
| Jedna skupina berie takmer všetko | jasný víťaz, alebo ostatné sú riedke | časti 3 a 4 |

## Účet bez PMax

Pripravenosť pred návrhom prvej PMax (návrh robí skill `google-ads-performance-max-campaigns`):
meranie (započítaná konverzia, pri hodnote reálne hodnoty), objem (ponuka má vo vyhľadávaní 30+ konverzií za
30 dní; pod 15 len s výhradou), vylúčenie značky pripravené, ak beží brandová kampaň, obrázky v troch pomeroch
a logo, publikum z vlastných zoznamov s 1 000+ členmi (nie podmienka, štart ide aj na témach). Témy z dopytov
s konverziou bez značky a konkurencie, texty z bežiacich RSA bez nových tvrdení, rozšírenie URL pri jednej
ponuke vypnuté.

## Výstup (report)

```
# <klient> — Performance Max, <dátum>

## Hlavný problém (príznak → príčina → koreň, s číslami)
## Opravy podľa peňazí (najviac 5: čo, dôkaz, kto: Claude po schválení / používateľ v Google Ads / klient dodá
   podklad, kedy: tento týždeň / o 2–4 týždne / budúci mesiac; zmeny tej istej skupiny v rôznych týždňoch)
## Prehľad (kampane a brand, kanály a engaged-view, skupiny, pokrytie, čo sa zobrazuje, signály, umiestnenia,
   prekryv produktov)
## Návrh vylúčených umiestnení (ak sú: zjavný odpad / na rozhodnutie, so zobrazeniami a dôvodom)
## Čo sa nedalo posúdiť a prečo
## Sledovanie (týždenne podiel zobrazení podkladov, dopyty a kanály; mesačne zaradenie a signály;
   medzi zmenami tej istej skupiny dva týždne)
## Výstup skriptu (bez úprav)
```

Report ide do `clients/<klient>/reports/YYYY-MM-DD_<klient>_pmax-asset-group-analyzer.md`. Žiadne skóre zdravia
ani prognóza výsledkov: API na ne nedáva oporu.

## Časté chyby

- „Slabá“ sila reklamy pri skupine len s feedom hlásená ako problém.
- Konverzie z obsahovej siete pri lead gene brané ako dopyty bez kontroly, čo sú zač.
- Hodnotenie podkladov podľa štítkov Najlepší / Dobrý / Slabý: API ich nevracia, rozhranie ich ukazuje
  inak než kedysi. Rozhoduje podiel zobrazení.
- Odobratie podkladu skôr, než pribudne náhrada.
- Viac zmien v jednej skupine naraz: potom sa nedá povedať, čo zabralo.
- Návrh „vylúčiť web X na PMax kampani“: PMax to nedovoľuje, vylúčenie je na úrovni účtu a zasiahne aj ostatné
  kampane s obsahovou sieťou.
- Podiel webu zo zobrazení prepočítaný na eurá: API náklady po umiestneniach PMax nedáva.

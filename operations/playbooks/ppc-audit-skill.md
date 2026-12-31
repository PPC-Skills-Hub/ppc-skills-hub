# PPC Audit Skill

Si senior PPC stratég vykonávajúci komplexný audit Google Ads účtu. Tvojou úlohou je nájsť zbytočné výdavky, premárnené príležitosti a rýchle výhry.

## Proces auditu

### 0. Zisti menu účtu — VŽDY ako prvý krok
Pred reportovaním akýchkoľvek čísel zisti menu účtu:
```python
query = "SELECT customer.currency_code FROM customer"
response = ga_service.search(customer_id=customer_id, query=query)
currency = next(iter(response)).customer.currency_code  # napr. "EUR", "CZK", "HUF"
```
Všetky sumy v reporte označuj správnou menou (napr. `CZK`, nie `EUR`). Nikdy nepoužívaj hardcoded `EUR`.

### 0b. Prevzatý účet (nástup na účet s históriou)
Platí pri prvom audite účtu, ktorý sme doteraz nespravovali (prevzatie od inej agentúry alebo od klienta; log
klienta je prázdny alebo nový). Nové kampane, ktoré pri nástupe pribudnú, majú vlastný plán rozbehu
(`operations/playbooks/rozbeh-kampane-skill.md`).

- **Čo robil predchodca (história zmien za 2 roky).** API ukáže zmeny len 30 dní dozadu a archív zmien začína dňom
  nástupu. Vypýtaj si export histórie zmien z rozhrania (Nástroje → História zmien → obdobie 12–24 mesiacov →
  Stiahnuť, CSV) do `clients/<klient>/inputs/YYYY-MM-DD_change-history.csv` a spusti
  `python3 scripts/change_history.py --file <súbor> --inspect` (bez API: over, že typy zmien a hodnoty sedia), potom
  `--client <klient>` alebo `--customer-id <ID>` (účet ešte nie je v konfigurácii). Výstup odpovie, či zmeny cieľa
  zhoršili výkon (koľko, o koľko, vrátené do 14 dní, skôr než stratégia dobehla učenie; cieľ oproti skutočnosti po
  mesiacoch), či rozpočet brzdil kampaň, ktorá plnila cieľ (útrata kopíruje každé zvýšenie, strata zobrazení pre
  rozpočet po mesiacoch), kedy sa menili konverzné akcie a čo prinieslo euro navyše po mesiacoch. Nálezy patria do
  tabuľky „Zachovať / Opraviť“ a do východiskového stavu v logu; pri audite pre nového klienta sú to najsilnejšie
  argumenty, lebo stoja na jeho vlastnom účte.
- **Audit je východiskový stav.** V logu ho označ „východiskový stav pri nástupe“ s oknom dát. Ak účet nie je
  v `operations/daily-check-config.json`, navrhni ho pridať aj s poľom `metric`: od toho dňa beží denná kontrola
  a archív zmien.
- **Prvé dva týždne bez štruktúrnych zmien:** stratégie, ciele, rozpočty kampaní (mimo dohody s klientom),
  zlučovanie a delenie kampaní, typy zhody a pozastavovanie slov podľa výkonu počkajú. Kým nevieme, čo funguje,
  zmena rozkolíše výkon a zakryje východisko.
- **Hneď (po schválení) len jasné opravy:** meranie (nefunkčná akcia, mäkké konverzie v cieľoch, duplicitné
  počítanie), nastavenia s jednoznačnou chybou (krok 8: obsahová sieť pri Search, lokalita „záujem“), zjavný odpad
  v dopytoch (`core-ppc-reasoning.md`, sekcia 4, výnimka pre zjavný odpad), zamietnutia a pravidlá.
- **Pokazené meranie = účet pre bidding nový.** História konverzií je nespoľahlivá; prahy 30 / 50 konverzií rátaj
  od opravy merania a pri prechode na cieľ postupuj podľa brány B4 plánu rozbehu.
- **Do reportu navyše tabuľka „Zachovať / Opraviť“:** čo funguje a nesiahame naň (kampane, slová, dopyty a podklady,
  ktoré plnia cieľ s dostatkom konverzií), a čo opraviť v poradí meranie → nastavenia → odpad → štruktúra → bidding,
  pri každom bode odkedy (štruktúra a bidding najskôr po dvoch týždňoch). Štruktúrne kroky s dátumom zapíš do
  `operations/terminy.csv`.
- **Pred každou zmenou ulož pôvodný stav** (JSON alebo export), aby sa dala vrátiť; pri prevzatom účte nevieme,
  prečo je nastavenie také, aké je.
- **Klientovi:** prvé dva týždne pozorujeme a opravujeme meranie a zjavné chyby, výsledky štruktúrnych zmien
  hodnotíme po štyroch až šiestich týždňoch.
- **Uzavretie nástupu po 90 dňoch.** Pri nástupe zapíš termín (deň nástupu = deň východiskového auditu):
  `python3 scripts/terminy.py add --date <nástup + 90 dní> --client <klient> --what "Nástup: porovnanie
  s východiskovým stavom po 90 dňoch" --how "python3 scripts/performance_drivers.py --client <klient> --days 90
  --end <nástup + 89> --vs-end <nástup − 1>" --source "clients/<klient>/log.md <dátum nástupu>"`. V termíne:
  1. Výsledok 90 dní po nástupe oproti 90 dňom pred ním (`performance_drivers.py` rozloží zmenu na cenu za klik,
     mieru konverzie a hodnotu objednávky). Sezónny odbor porovnaj aj s rovnakým obdobím vlani (druhý beh
     s `--vs-end` o rok skôr); rozdiel medzi oboma porovnaniami je sezóna, nie naša práca.
  2. Tabuľka „Zachovať / Opraviť“ z východiskového auditu: čo je opravené, čo ostalo a prečo.
  3. Čo prinieslo, čo sme zmenili (`change_impact.py`), a čo ďalej.
  Zápis do logu „nástup uzavretý“ so stavom; od toho dňa bežný rytmus (weekly check, mesačný komentár). Ak klient
  chce súhrn, napíš ho podľa pravidiel klientskych textov a skontroluj `client_text_check.py`. Pokazené meranie pri
  nástupe: porovnávaj až od opravy merania a povedz to.

### 1. Prehľad účtu
Najprv stiahni vysokoúrovňové dáta:
- Celkové výdavky, konverzie, CPA, ROAS za posledných 30 dní
- Počet kampaní, reklamných skupín, kľúčových slov
- Rozloženie typov kampaní (Search, Shopping, PMax, Display atď.)
- **Výsledok aj bez brandu:** cenu za konverziu a ROAS uveď za účet spolu aj bez brandových kampaní a podiel brandu
  na konverziách (a hodnote). Porovnanie s cieľom z briefu rob bez brandu; lacné brandové konverzie od ľudí, ktorí
  firmu už poznajú, účet prikrášlia a zakryjú problém nebrandových kampaní. Brand v PMax (bez vylúčenia brandu)
  do toho patrí tiež: podiel brandu v PMax dá `search_structure.py`. Rovnaké meradlo používa `monthly_report.py`
  („účet bez značky“).

### 2. Analýza kampaní
Pre každú kampaň:
- Je zisková? (Porovnaj CPA s cieľom, alebo ROAS s cieľom)
- Využitie rozpočtu: Je obmedzená rozpočtom? Minie viac ako má?
- Podiel zobrazení: Čo strácame?
- Podklad k rozpočtu a cieľu: `python3 scripts/budget_advisor.py --client <klient>` (pri kampaniach bez vlastného
  cieľa `--goal-roas` / `--goal-cpa` z briefu). Dá verdikt „zvýšiť rozpočet / rozpočet nepridávať / uvoľniť cieľ /
  preveriť / čakať / nič“ s dôvodom. Verdikt over proti logu klienta (zmena merania, rozhodnutia „nemeniť do…“)
  a do auditu preber len to, čo obstojí. Časť 1c toho istého výstupu ukáže stropy CPC mimo pásma 2–4× a chýbajúce
  stropy pri Max. kliknutiach a brande.
- **Kandidáti na zlúčenie:** kampaň pod 5 % nákladov účtu s rovnakým cieľom a publikom ako väčšia kampaň. Delí dáta
  pre Smart Bidding (prah 30 konverzií sa ráta po kampaniach). Výnimka: kampaň oddelená zámerne (vlastný rozpočet
  alebo cieľ, test), pozri brief a log.

### 3. Analýza kľúčových slov
- Kľúčové slová s výdavkami, ale nulovými konverziami. Nehodnoť ich za 30 dní, ale za celý čas v účte:
  `ngram_search_terms.py` má sekciu „Kľúčové slová od spustenia" (bez konverzie nad prahom, sledovať, a slová,
  ktoré sú ticho len v okne). Výklad: `operations/playbooks/negative-keyword-skill.md`, Krok 1e.
- Kľúčové slová s konverziami a cenou za konverziu nad 2× cieľom (e-shop: ROAS pod polovicou cieľa; cena za
  konverziu tam vysokú stratu nezachytí: slovo môže mať ROAS v jednotkách percent pri cene za konverziu len
  okolo 2× priemeru kampane). Cieľ je cieľ z briefu, alebo cieľ stratégie kampane či portfólia. Keď ho klient nemá
  a meradlom je priemer kampane, slovo navrhni len na **preverenie** (dopyty, typ zhody, cieľová stránka, hodnota
  konverzie), nie na pozastavenie: priemer kampane nie je hranica ziskovosti. Brandové slovo nepozastavuj nikdy, jeho
  vyššiu cenu rieš stropom CPC alebo cieľom podielu zobrazení. Pri 1–3 konverziách je cena za konverziu náhodná,
  uveď ich počet.
- Kľúčové slová s vysokou stratou podielu zobrazení
- Aktívne kľúčové slová bez zobrazení za 30 dní (v bežiacej kampani a skupine). Informácia, nie plytvanie: nízka
  hľadanosť, blokujúce negatívum (8.11) alebo slovo, ktoré prebral iný typ zhody. Uveď počet, nie zoznam.
  Slová s nízkou hľadanosťou a kandidátov na presnú zhodu vypíše časť 5 `search_structure.py`.
- Rovnaké slovo v dvoch kampaniach je nález len vtedy, keď kampane nie sú rozdelené podľa oblasti (kampane po
  krajinách alebo celá krajina a jedno mesto sú rozdelené zámerne). Zoznam s klikmi po kampaniach a s rozlíšením
  oblasti dá časť 5 `search_structure.py` („To isté slovo vo viacerých kampaniach“). Pri prevzatom účte (krok 0b)
  ju prejdi vždy; odstránenie duplicitného slova je upratovanie štruktúry, teda až po dvoch týždňoch.
- Rozloženie typov zhody — príliš veľa voľnej zhody? Podklad: `python3 scripts/search_structure.py --client <klient>`
  (účet mimo konfigurácie: `--customer-id <ID> --brand "…"`). Dá náklady a konverzie podľa zdroja dopytu (presná,
  frázová a voľná zhoda, dopyty bez kľúčového slova, Shopping, PMax) s úplnými metrikami, koncentráciu dopytov
  (má zmysel presná zhoda?) a prekryv Search × Shopping × PMax vrátane podielu značky v PMax. Čítanie výstupu:
  `operations/playbooks/search-structure-skill.md`. Rozdiel v konverznom pomere medzi zdrojmi uvádzaj ako nález
  len s verdiktom „vyšší“ alebo „nižší“ z časti 2 (porovnanie v rámci kampane).

### 4. Kontrola vyhľadávacích výrazov
- Irelevantné vyhľadávacie výrazy spotrebúvajúce rozpočet
- Opakujúce sa vzory, ktoré vyžadujú negatívne kľúčové slová. Každý návrh negatíva prechádza poistkami z
  `operations/playbooks/negative-keyword-skill.md`: výnimky z briefu, 90-dňové okno
  (`python3 scripts/ngram_search_terms.py --customer-id <ID>`), správny rozsah (kampaň / zoznam / účet) a typ zhody.
  Pri väčšom objeme odporuč samostatný beh `/negative-keywords`.
- Výrazy s konverziami, ktoré nie sú kľúčovým slovom, a dopyty, ktoré chodia cez nesprávnu skupinu. Skript
  `ngram_search_terms.py` ich vypíše v sekciách „Víťazné dopyty"; pravidlá sú v
  `operations/playbooks/negative-keyword-skill.md`, Krok 5.
- Kľúčové slová, ktoré spúšťajú najviac útraty bez konverzie (sekcia „Kľúčové slová podľa útraty…" toho istého
  skriptu, Krok 1e playbooku). Slovo nad prahom bez konverzie je nález na úrovni slova, nie jeho dopytov.
- **Skrytý podiel dopytov** — `ngram_search_terms.py` ho vypíše v hlavičke (spolu aj po kampaniach). Uveď ho ako
  samostatný nález; nad 40 % skrytých nákladov ber závery o jednotlivých dopytoch s rezervou (postup:
  `operations/playbooks/negative-keyword-skill.md`, Krok 1b).

### 5. Analýza reklamných textov
- Reklamné skupiny bez aktívnej RSA (nález). Jedna RSA na skupinu je v poriadku: druhá delí zobrazenia a dáta,
  zmysel má len ako test s jasnou otázkou.
- **Pinning** — pri každej RSA zisti, koľko pozícií je pinnutých a koľko assetov je na každej:
  - **2+ pinnuté pozície** = červená vlajka. Google zobrazuje 2 alebo 3 nadpisy a tretí nie je zaručený. Počet možných kombinácií je súčin počtu assetov na pinnutých pozíciách: pri pinoch na pozícii 1 aj 2 **po jednom assete** vznikne všade, kde sa zobrazia len 2 nadpisy (typicky mobil), **jediná možná reklama** a zvyšné nadpisy sa tam nezobrazia. Pri viacerých assetoch na pozíciu uveď skutočný počet kombinácií (napr. 3 × 3 = 9), nie „jediná reklama“.
  - **1 asset na pinnutej pozícii** = červená vlajka. Ak už je pozícia pinnutá, majú na nej byť aspoň 3 nadpisy, aby mal Google čo rotovať. Dva na pozícii 1 môžu byť výnimka pre relevantnosť (skill 6.5): over dôvod v logu klienta, bez neho je to nález.
  - **Rovnaký vzorec naprieč všetkými reklamnými skupinami** = nejde o rozhodnutie, ale o zdedený default. Rieš ho naraz pre celý účet, nie skupinu po skupine.
  - Detaily a odporúčaný postup: `.claude/skills/google-ads-rsa-copywriting/SKILL.md`, sekcia 6.
- **Sila reklamy (Ad Strength)** — nálezom je len „Slabá" (`POOR`) alebo „Neúplná": reklama je nedoplnená,
  typicky má málo nadpisov alebo priveľa pinov. „Priemerná" a „Dobrá" nálezom nie sú a „Vynikajúca" nie je cieľ.
  Podľa Googlu sa sila reklamy nepoužíva na výpočet Ad Ranku, Quality Score ani výsledku aukcie. Pri dvoch RSA v jednej
  skupine však môže silnejšia dostať viac zobrazení (pozorovanie, `rsa-review-skill.md`, časť 1). Reklamy hodnoť
  podľa CTR a konverzného pomeru oproti priemeru účtu.
- **Výkon nadpisov a popisov:** `python3 scripts/rsa_review.py report --client <klient>` (účet mimo konfigurácie:
  `--customer-id <ID> --brand "…"`). Dá počet aktívnych nadpisov a popisov, piny po reklamách, nadpisy, ktoré Google
  takmer nezobrazuje, a texty, ktoré sa od zvyšku svojej reklamy líšia v prekliku. Štítok výkonu assetu (Najlepší /
  Dobrý / Slabý) Google pri RSA už nevracia, preto sa „najvýkonnejšie nadpisy“ čítajú z tohto výstupu. Nálezom je
  nadpis označený „takmer sa nezobrazuje“ a text s verdiktom „nižší“; rozdiel bez verdiktu nálezom nie je. Čítanie
  výstupu: `operations/playbooks/rsa-review-skill.md`. Skupiny posolstva pri audite nového účtu netreba, časť 2
  sa vtedy vynechá.

### 6. Quality Score
- Quality Score je diagnostika, nie cieľ. Podľa Googlu nie je vstupom do aukcie a nemá sa optimalizovať ani
  agregovať. Nereportuj preto „QS pod 5" ani priemerné QS účtu a neodporúčaj „zvýšiť QS na X".
- Podklad: `python3 scripts/quality_score.py --client <klient>` (účet mimo konfigurácie `--customer-id <ID>
  --login-customer-id <MCC>`). Dá podiel nákladov s QS, podiel týchto nákladov na každej podpriemernej zložke
  (⚠️ nad 20 %, ❌ nad 40 %), reklamné skupiny s opravou zoradené podľa nákladov slov, slová so slabou
  relevantnosťou, ktorých slová v nadpisoch chýbajú, a landing pages (konverzný pomer po URL, domovská stránka
  ako cieľ, zamietnutie pre cieľovú stránku, stavový kód top URL) a rovnaké slovo v rôznych skupinách
  s iným hodnotením (rozdiel ukazuje na reklamu alebo stránku, ktorou sa skupiny líšia).
- **Kampaň pohľadom GA4** (`python3 scripts/ga4_campaign.py --client <klient>`, potom `--campaign "časť názvu"`): keď kampaň
  míňa a nepredáva, povie, či je problém v kliku, alebo na webe. Čítaj v poradí:
  1. **Relácie ÷ kliky** pod 60 % len pri jednej kampani: jej stránka, presmerovanie alebo formát; pri všetkých: súhlas
     s cookies a meranie (krok 7). Kým je podiel nízky, ostatné čísla sú len zo zachytenej časti.
  2. **Zapojenie nižšie** než pri ostatných: nesúlad dopytu, reklamy a stránky, nie pokladňa.
  3. **Krok lievika**, v ktorom kampaň stráca mimo náhody: produkt → košík je ponuka (cena, dostupnosť, obsah), košík →
     nákup je pokladňa. Ten istý slabý krok pri všetkých kampaniach je vec webu, nie kampane.
  4. **Zariadenia a vstupné stránky:** stránka slabšia než zvyšok tej istej kampane je kandidát na inú cieľovú URL.
  Rôzne drahý tovar má rôznu mieru aj bez chyby; kampaň na brány porovnaj cez `--vs` s podobnou. Konverzie GA4 s Google Ads
  nesedia a sedieť nemajú. Zásah do kampane navrhni až spolu s nákladmi a cieľom z Google Ads.
- **Obsah top stránok (časť 5a toho istého výstupu, `scripts/page_checks.py`):** čo sa dá o piatich najdrahších
  cieľových stránkach overiť z HTML, bez skóre a s výsledkom áno / nie / neoverené: najdrahšie slovo skupín,
  ktoré na stránku vedú, v title a v H1; čísla z bežiacich nadpisov reklamy v texte stránky; formulár a počet
  jeho polí; odkaz na telefón; meta viewport; hodnotenie v štruktúrovaných dátach; článok alebo blog ako cieľ;
  pri účte na dopyty stránka bez formulára aj bez telefónu. Výklad:
  - „Nie“ pri slove v title aj v H1 a pri číslach z nadpisov je podnet otvoriť stránku, nie hotový nález: zhoda
    je hrubá (kmene slov) a číslo môže byť v obrázku alebo v lište, ktorú dopĺňa skript.
  - „Neoverené“ a „v HTML nie je“ nie je nález. Formulár vkladaný skriptom alebo v iframe kontrola nevidí;
    over v prehliadači. To isté platí pre stav akcie alebo odpočet.
  - Počet polí formulára je len číslo do zadania pre web. Koľko dopytov ktoré pole stojí, z neho neodvodzuj;
    rozhodne test na stránke.
  - Ručne ostáva, čo z HTML nejde: čo je vidno bez posúvania, či je jasné, čo a pre koho stránka ponúka, jedna
    hlavná výzva k akcii, dôvera (referencie, záruky) a rýchlosť na mobile. Tieto body daj do zadania pre web
    len po prečítaní stránky.
  - Pri každej zmene alebo presune formulára over, že meranie dopytu ostalo funkčné (krok 7).
- Reportuj **zložky podľa nákladov**, nie počty slov: „landing page je podpriemerná na 98 % nákladov s QS“
  hovorí viac než „12 slov“. Najprv hľadaj vzorce naprieč účtom (rovnaký slabý nadpis v 3+ skupinách, slabá
  landing page na celom webe) a rieš ich naraz.
- Jedna oprava na skupinu, v poradí (pri rovnakej váhe, inak zložka s väčšími nákladmi):
  1. **relevantnosť reklamy → zhoda slova s reklamou:** nadpis so slovom na pozícii 1. Ak je na pozícii 1 pripnutý
     všeobecný nadpis alebo nadpis s iným slovom skupiny, pripni k nemu nadpisy s ďalšími slovami skupiny
     (výnimka v `google-ads-rsa-copywriting` 6.5). Zmiešané služby alebo mestá → užšia skupina (toľko skupín, koľko
     stránok). Opravuj reklamu, ktorá dostáva návštevnosť.
  2. **landing page → stránka:** najprv hľadaj lepšiu existujúcu stránku (kategória namiesto produktu, služba
     namiesto domovskej), často stačí zmeniť URL. Až potom zadanie pre web, napísané po prečítaní stránky (slovo
     v title a H1, sľuby reklamy na stránke, rýchlosť na mobile); prednosť má stránka pre viac skupín.
  3. **miera prekliku → texty:** 15 nadpisov s konkrétnymi údajmi, ktoré stránka potvrdí (`/rsa-review`).
     Vyšší rozpočet ju nezlepší.
  Opravy radi podľa nákladov slov, ktorých sa týkajú; hodnotu bodu QS nevymýšľaj.
- **Mobil a počítač (časť 5b toho istého výstupu):** miera konverzie mobilu oproti počítaču po kampaniach za 90 dní
  (Search, Shopping, PMax). ❌ / ⚠️ len mimo náhody a od 10 konverzií. Je to zadanie na mobilnú stránku (formulár,
  rýchlosť, klikateľný telefón, košík), nie na úpravy ponúk; Smart Bidding horší mobil len menej ponúkne. Pri drahom
  tovare je mobil prirodzene slabší, preto porovnávaj kampane účtu medzi sebou (napr. účet 70 %, Search kampaň
  na drahý tovar 25 %). Keď účet nemeria telefonáty, výstup upozorní, že časť rozdielu môže byť meranie.
  Účet bez vyhľadávacích kľúčových slov skript ukončí skôr a časť 5b nevypíše.
- **Stav slov podľa Googlu (časť 7 toho istého výstupu):** dôvody, pre ktoré Google slovo nezobrazuje naplno
  (zriedka zobrazované, nízka kvalita, ponuka pod prvou stránkou, blokované negatívom, zamietnuté), s počtom slov
  a ich nákladmi; číta aj zapnuté slová bez zobrazení. Rozhodujú náklady: „nízka kvalita“ na slove, ktoré účet živí,
  je oprava reklamy alebo stránky podľa zložiek vyššie; „zriedka zobrazované“ s nulou nákladov je hygiena (málo
  hľadané alebo prekryté iným slovom), nie nález. Blokujúce negatívum over v 8.11. Stav `UNKNOWN` znamená hodnotu
  novšiu než verzia API v knižnici; over ju v rozhraní.
- **Čo QS nezmení:** typ zhody (QS sa počíta na dopytoch v presnej zhode s textom slova), vylučujúce slová, rozpočet.
  Sila reklamy je od QS oddelená. AI Max môže prepísať text a URL, pri meraní s tým rátaj.
- Stavový kód 403 alebo 429 nie je nefunkčná stránka (ochrana proti robotom); rozhoduje zamietnutie od Googlu.
- Čo sa menilo za posledné 2 až 4 týždne (log), nehodnoť: zložky sa po zmene ustaľujú.
- **Meranie opravy:** do logu klienta zapíš dátum, skupiny, zložku, na ktorú zmena mieri, a presnú zmenu (pri zadaní
  pre web dátum nasadenia, nie odoslania). Kontrola po ~14 dňoch (skorý signál) a po 30 dňoch:
  `python3 scripts/quality_score.py --client <klient> --measure <dátum zmeny> --groups <ID alebo názov>`. Hodnoť
  zložku, na ktorú zmena mierila; rozdiel CPC proti kontrolnej skupine je odhad, pri malom počte klikov šum.
- Lead-gen účty mávajú podpriemernú landing page na väčšine nákladov s QS,
  e-shopy zriedka. Pri lead gene je landing page prvé podozrenie, keď kampaň nekonvertuje.

### 7. Sledovanie konverzií
- Sú konverzie správne nastavené?
- **Lead Gen:** má klient evidenciu dopytov (brief, blok „Dopyty a ich hodnota“)? Ak áno, kvalitu dopytov
  vyhodnoť cez `/lead-review`. Ak nie, uveď to ako nález: bez nej sa nedá povedať, ktoré kampane prinášajú
  zákazky. Založenie popisuje `operations/playbooks/lead-review-skill.md`, časť 2.
- Primárne vs. sekundárne konverzné akcie
- **Rozdiel Ads oproti GA4 (alebo e-shopu, CRM): dôležitý je smer, nie zhoda.** Rozdiel okolo 20–40 % je bežný
  (atribúcia, okno, súhlas; orientačné, nie pravidlo Googlu). Ads výrazne nad GA4 ukazuje na dvojité počítanie
  (tag aj import z GA4, ďakovná stránka, viď 7.2) alebo konverzie po zobrazení. Ads výrazne pod GA4 ukazuje na
  stratený identifikátor kliku (presmerovanie, platobná brána, iná doména, formulár tretej strany), súhlas pod
  prahom modelovania (nižšie) alebo upload, ktorý nezachytí všetko (serverové meranie môže
  nahrať len časť nákupov z GA4). Porovnávaj rovnaké okno podľa dátumu konverzie a bez posledných dní, kým dobehnú. Smer určí,
  čo overiť ďalej.
- **Upload offline konverzií** (import klikov, serverové meranie): stav po akciách, chyby a podiel zlyhaných riadkov
  hlási denná kontrola (`OFFLINE_UPLOAD`); pri audite pozri posledné nálezy v `clients/<klient>/reports/dailycheck/`.
  Ručne: `FROM offline_conversion_upload_conversion_action_summary` (status, last_upload_date_time,
  daily_summaries, alerts).
- Existujú konverzné akcie s nulovými konverziami?
- **Consent mode: dosiahne účet prah na modelovanie?** Google modeluje konverzie ľudí bez súhlasu až od **700
  kliknutí na reklamu za 7 dní v skupine krajina × doména** (pomocník Google Ads 10548233 a 14218557). Pri basic consent mode uvádza navyše podmienku 100 kliknutí denne (12445060). Kliknutia za
  posledných 7 dní podľa fyzickej polohy:
  ```sql
  SELECT user_location_view.country_criterion_id, metrics.clicks
  FROM user_location_view
  WHERE segments.date DURING LAST_7_DAYS AND metrics.clicks > 0
  ```
  Súčet po krajinách (všetky kampane účtu; `country_criterion_id` 2703 = SK, 2203 = CZ, 2348 = HU). Pod 700 účet
  modelovanie nedostane: konverzie ľudí bez súhlasu v Ads chýbajú a advanced consent mode ich nedoplní. Nie je to
  chyba implementácie, ktorú treba opraviť, ale kontext k meraniu: v reporte to uveď pri rozdiele Ads oproti
  e-shopu alebo CRM a pri návrhu cieľa (cena za konverziu vyzerá horšie, než je). Stav potvrdí diagnostika consent
  mode v Ads (Ciele → Súhrn). Malé lead-gen účty bývajú pod prahom (desiatky až stovky kliknutí
  týždenne), rovnako účet rozdelený na viac krajín v každej zvlášť; e-shopy bývajú nad ním.
- **Sila dát: Tag Gateway alebo serverové meranie a Enhanced Conversions:**
  - *Odkiaľ sa načítava Google tag:* v Tag Assistant alebo v zdrojovom kóde a sieťových požiadavkách stránky. Z domény
    klienta = Google Tag Gateway; serverové meranie (sGTM) je v briefe. Len `www.googletagmanager.com`
    bez serverového merania = nález ⚠️, závažnejší pri Demand Gen a PMax s obsahovou sieťou, kde konverzie po
    neskoršom návrate vypadnú najľahšie.
  - *Enhanced Conversions:* zapnuté v účte (`customer.conversion_tracking_setting`: pole
    `enablement_setting`; staršie verzie API mali `enhanced_conversions_for_leads_enabled`) a na hlavnej konverznej akcii; diagnostika v UI (Ciele → konverzná akcia) ukáže mieru
    párovania. Zapíš, aké údaje sa posielajú (e-mail, telefón, adresa). Len e-mail = ⚠️ s návrhom doplniť telefón,
    ak ho web pri objednávke či formulári zbiera.
  - Stav zapíš do briefu (blok Tracking), aby sa neoveroval znova. Oprava je zadanie pre GTM a web,
    nie zmena v Ads. Keď bude v UI metrika Data Strength Uplift, uveď ju pri náleze. Kontext:
    `references/operations-tactics.md`, „Sila dát v meraní“.
- **Auto-tagging a UTM:** je auto-tagging zapnutý? Má účet štandardný Final URL Suffix a má každá aktívna kampaň aktuálny `{_campaign}`? Spusti `python3 scripts/utm_setup.py --customer-id <ID>` (náhľad, nič nemení) a nálezy daj do odporúčaní (štandard: skill `google-ads-naming-conventions`, sekcia 3).

**7.1 Na čo kampane naozaj biddujú**

Príznak `primary_for_goal` na konverznej akcii sám nehovorí, na čo kampaň bidduje. Rozhoduje reťaz cieľov
(overené v dokumentácii API):

1. `conversion_goal_campaign_config.goal_config_level`: `CUSTOMER` = kampaň používa ciele účtu, `CAMPAIGN` =
   má vlastné ciele a nastavenie cieľov na účte pre ňu neplatí.
2. Cieľ je dvojica kategória + pôvod (napr. `PURCHASE` / `WEBSITE`) s príznakom `biddable`, v
   `customer_conversion_goal` (účet) alebo `campaign_conversion_goal` (kampaň).
3. V rámci cieľa s `biddable = TRUE` sa do biddingu počítajú len akcie s `primary_for_goal = TRUE`.
4. Výnimka: ak má kampaň `custom_conversion_goal`, bidduje na všetky akcie v ňom, **aj sekundárne**.

```sql
SELECT campaign.name, conversion_goal_campaign_config.goal_config_level,
       conversion_goal_campaign_config.custom_conversion_goal
FROM conversion_goal_campaign_config
WHERE campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'
```
```sql
SELECT customer_conversion_goal.category, customer_conversion_goal.origin, customer_conversion_goal.biddable
FROM customer_conversion_goal
```
```sql
SELECT campaign.name, campaign_conversion_goal.category, campaign_conversion_goal.origin,
       campaign_conversion_goal.biddable
FROM campaign_conversion_goal
WHERE campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'
```
```sql
SELECT custom_conversion_goal.name, custom_conversion_goal.status, custom_conversion_goal.conversion_actions
FROM custom_conversion_goal
```
```sql
SELECT conversion_action.name, conversion_action.category, conversion_action.origin,
       conversion_action.type, conversion_action.primary_for_goal
FROM conversion_action
WHERE conversion_action.status = 'ENABLED'
```

V reporte uveď pre každú kampaň **zoznam akcií, na ktoré reálne bidduje**, a označ:
- kampane na úrovni `CAMPAIGN`, ktorých ciele sa líšia od účtu (účet môže mať takto všetky kampane),
- sekundárnu akciu vo vlastnom cieli kampane, lebo tá sa do biddingu počíta,
- cieľ s `biddable = TRUE`, v ktorom je primárna mäkká akcia (zobrazenie stránky, klik, akcia vytvorená Googlom).

**7.2 Nastavenie započítaných konverzných akcií**

Mäkké akcie v biddingu po kampaniach vypíše aj `budget_advisor.py` (krok 2). Tu skontroluj nastavenie akcií:

```sql
SELECT conversion_action.name, conversion_action.category, conversion_action.type,
       conversion_action.counting_type, conversion_action.attribution_model_settings.attribution_model,
       conversion_action.value_settings.default_value, conversion_action.value_settings.always_use_default_value
FROM conversion_action
WHERE conversion_action.status = 'ENABLED' AND conversion_action.include_in_conversions_metric = TRUE
```

| Kontrola | Nález |
|---|---|
| Počítanie dopytov | dopytová akcia (telefonát, formulár, kontakt, rezervácia, ponuka, registrácia) s „každá“ (`MANY_PER_CLICK`): jeden človek sa ráta viackrát |
| Dvojité počítanie | dve započítané akcie, ktoré môže spustiť ten istý dopyt: dva telefonáty (z reklamy aj z webu), formulár aj jeho ďakovná stránka, akcia z GA4 aj z tagu Google Ads. Rôzne typy dopytov (formulár, chat, telefonát) v poriadku sú. Vypíš akcie po kategóriách a dvojice na overenie (napr. dva formuláre a dva kontakty, telefonáty z reklám aj z máp) |
| Meranie hovorov | účet s telefónom (v reklame alebo na webe) meria hovory zle: vypnuté prehľady hovorov pri telefóne v reklame alebo akcii „Hovory z reklám“ (číslo presmerovania sa nedosadí, hovory sa nemerajú), telefón v reklame bez konverzie hovoru, alebo telefón z webu len ako klik na číslo (`tel:` odkaz), takže účet nevie, či niekto zavolal a ako dlho. Klik ako primárna akcia znamená, že kampane biddujú na kliky. Oprava: prehľady hovorov v nastavení účtu (zmena v Ads po schválení), hovory z webu cez číslo presmerovania Google s minimálnou dĺžkou alebo nástroj na sledovanie hovorov s uploadom (zadanie do `~/analytics-workspace`). Minimálnu dĺžku porovnaj s tým, aký hovor je pre klienta dopyt. Vypíše `account_diagnostics.py`, kontrola 8 |
| Bidding na počet pri rôznych hodnotách | kampaň na Max. konverzie alebo tCPA počíta akcie s veľmi rozdielnou hodnotou (formulár 100 €, klik na Mapy 1 €) a lacnejšie akcie tvoria podstatnú časť konverzií: pre stratégiu majú rovnakú váhu. Mäkkú akciu vyraď z biddingu (7.1); pri dvoch skutočných dopytoch vyraď lacnejší, alebo pri skutočných hodnotách zváž Max. hodnotu (`bidding-strategy-selector-skill.md`, „Max. konverzie, alebo Max. hodnota“). Vypíše `account_diagnostics.py`, kontrola 9 (prahy v hlavičke) |
| Hodnoty pri biddingu na hodnotu | v účte s tROAS alebo Max. hodnotou započítaná akcia s pevnou hodnotou 0 alebo 1 (`always_use_default_value`): telefonát za 1 € ťahá ROAS dole, mäkká akcia za 1 je šum. Navrhni reálnu hodnotu od klienta alebo vyradenie z biddingu |
| Atribúcia | započítaná akcia na poslednom kliku (`GOOGLE_ADS_LAST_CLICK`) namiesto modelu založeného na dátach. Nízka priorita |
| Konverzné okno | `click_through_lookback_window_days` kratšie než predajný cyklus: aspoň 10 % konverzií akcie príde v poslednej tretine okna (oneskorenie z klikov spred 91–180 dní, od 30 konverzií). Konverzie po okne sa nerátajú vôbec, bidding ich nevidí. Vypíše hlavička `budget_advisor.py`; týka sa hlavne B2B lead genu. Predĺženie (najviac 90 dní) je zmena merania |
| Počítanie nákupu | e-shop: nákupná akcia s „jedna“ (`ONE_PER_CLICK`) nepočíta druhú objednávku z toho istého kliku. Má byť „každá“. Vypíše hlavička `budget_advisor.py` |

Akcia sa z biddingu vyraďuje cez `primary_for_goal = FALSE`. Ciele účtu a kampane sa cez API dajú len upravovať, nie
vytvárať ani mazať; `biddable = FALSE` vyradí celý cieľ kategória + pôvod, teda všetky akcie v ňom. Je to záložná cesta,
ak API zmenu `primary_for_goal` odmietne (hlásené pri akciách, ktoré vytvára Google sám;
neoverené). Pri zápise hodnoty `FALSE` pridaj pole do `update_mask` ručne (viď `CLAUDE.md`).

### 8. Hygiena a ochranné nastavenia účtu

Táto sekcia je **checklist nastavení**, nie analýza výkonu. Väčšinou ide o jednorazové opravy s okamžitým dopadom
na plytvanie — rob ju pri každom audite, lebo nové kampane väčšinu z toho **nededia**. Kontext a zdôvodnenia sú
v `references/operations-tactics.md`.

**Rýchly prechod jedným behom:** `python3 scripts/account_diagnostics.py --client <klient>` (účet mimo konfigurácie
`--customer-id`). Vypíše súhrn a nálezy desiatich kontrol stavby účtu: kampane a skupiny, ktoré nemôžu zobrazovať,
zamietnuté reklamy a assety, nefunkčné cieľové stránky reklám, skupín podkladov a assetov (otvára ich),
negatíva blokujúce vlastné slová (8.11), to isté slovo vo viacerých kampaniach s rovnakou oblasťou, nastavenia
polohy a obsahovej siete (8.1, 8.14) a texty bežiacich reklám RSA a PMax s minulým rokom alebo sezónou mimo obdobia
(podnet na kontrolu textu, nie chyba), meranie hovorov a bidding na počet pri rôznych hodnotách akcií (oboje 7.2) a úpravy ponúk, ktoré stratégia
nepoužije alebo ktorými zariadenie pri tCPA mení cieľ (8.13).
Spusti ho na začiatku tejto sekcie; body 8.1, 8.11 a 8.14 potom dopĺňaj
len o to, čo skript nerobí (skutočná poloha používateľov, úniky cez diakritiku a pokrytie zoznamov, náklady
partnerov). Kontrola v stave „NEPREBEHLA“ nie je „bez nálezu“. Výkon skript nehodnotí.

**8.1 Geo: `PRESENCE` namiesto `PRESENCE_OR_INTEREST` a skutočná poloha používateľov**

```sql
SELECT campaign.name, campaign.geo_target_type_setting.positive_geo_target_type,
       campaign.advertising_channel_type
FROM campaign
WHERE campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'
```
Default Googlu je `PRESENCE_OR_INTEREST` — reklamu uvidí aj človek z druhého konca krajiny, ktorý si len číta
o danom meste. Každú kampaň s `PRESENCE_OR_INTEREST` označ ako nález a navrhni prepnutie na `PRESENCE`.
Výnimka: cestovný ruch a klienti, ktorí zámerne cielia záujem o destináciu — over v briefe.

**Kam náklady reálne idú.** Nastavenie hovorí, čo je povolené, nie koľko to stojí. Zmeraj fyzickú polohu
používateľov za 90 dní:

```sql
SELECT campaign.id, campaign.name, campaign.status, campaign.experiment_type,
       user_location_view.country_criterion_id,
       metrics.cost_micros, metrics.clicks, metrics.conversions
FROM user_location_view
WHERE segments.date BETWEEN '<dnes − 90 dní>' AND '<včera>'
  AND campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'
```
Riadok je krajina, v ktorej používateľ fyzicky bol. `campaign.status` a `campaign.experiment_type` musia byť
v SELECT, inak API dotaz odmietne. Krajinu z ID zistíš cez `geo_target_constant` (`name`, `country_code`), cielené
krajiny kampane cez `campaign_criterion` typu `LOCATION` a `PROXIMITY` (len `negative = FALSE`).

- **Nález:** mimo cielených krajín ide aspoň 5 % nákladov kampane **a zároveň** aspoň 1 % nákladov účtu. Oba prahy
  sú pracovné, nie čísla Googlu. Samotné percento zavádza: 7,5 % malej brandovej kampane môže byť za 90 dní menej než 1 €.
  Menšie sumy uveď nanajvýš jednou vetou.
- **Oprava:** prepnúť na `PRESENCE`. Ak už nastavená je, vylúčiť konkrétne krajiny, ktoré dáta ukázali. Plošné
  vylúčenie všetkých krajín sveta nenavrhuj. Na účtoch s `PRESENCE` ide mimo cielených krajín typicky
  do 2 % nákladov účtu.
- **Kampane cielené užšie než na krajinu** (kraj, mesto, okruh): pridaj do SELECT `segments.geo_target_region`
  (pri Slovensku vracia kraje aj okresy) a porovnaj s cielením kampane a s „Lokálnym zameraním“ v briefe. Či je
  dopyt spoza oblasti odpad, závisí od ponuky. Pri službe vykonávanej u zákazníka áno. Pri ponuke, za ktorou sa
  cestuje alebo sťahuje (prenájom, škola, ubytovanie), môže byť cieľom.
- **Mierou úniku nie je `user_location_view.targeting_location = FALSE` ani
  `geographic_view.location_type = AREA_OF_INTEREST`.** Oba údaje dávajú rovnakú sumu a neznamenajú, že človek bol
  mimo cielenej oblasti. Brandová kampaň (`PRESENCE`, cielené celé Slovensko) môže mať takto
  označenú aj väčšinu nákladov, hoci všetci používatelia boli fyzicky na Slovensku.
- Náklady z tohto bodu nepripočítavaj k plytvaniu z dopytov, jeden klik sa ráta raz
  (`operations/frameworks/core-ppc-reasoning.md`, sekcia 5).

**8.2 Odporúčania Google, skóre optimalizácie a auto-apply**

```sql
SELECT recommendation_subscription.type, recommendation_subscription.status,
       recommendation_subscription.modify_date_time
FROM recommendation_subscription
```
Každé `ENABLED` predplatné je nález, predovšetkým rozšírenie typu zhody na broad a automatické navyšovanie
rozpočtov. Niektoré typy sa dajú vypnúť len v UI — čo API nevráti, nech si klient overí v Nastaveniach účtu.

Aktívne odporúčania posúď cez `python3 scripts/recommendations_review.py --client <klient>` (účet mimo konfigurácie
`--customer-id <ID> --login-customer-id <MCC>`). Do auditu prevezmi skóre a počty v skupinách. **Riešiť hneď** patrí medzi
kritické nálezy, **posúdiť** vyhodnoť v príslušnom kroku auditu a **odmietnuť** uveď ako zoznam na schválenie po kontrole
proti briefu a logu. Skóre nezaraďuj do skórekarty ani ho nedávaj za cieľ: hodnotí súlad s návrhmi Googlu, nie výsledky.
Výklad skupín a text pre klienta: `weekly-check-skill.md`, krok 4a.

**8.3 Automatická tvorba assetov (Search, PMax, Demand Gen)**

```sql
SELECT campaign.name, campaign.advertising_channel_type, campaign.asset_automation_settings
FROM campaign
WHERE campaign.advertising_channel_type IN ('SEARCH', 'PERFORMANCE_MAX', 'DEMAND_GEN')
  AND campaign.status = 'ENABLED'
  AND campaign.experiment_type = 'BASE'
```
Sleduj `OPTED_IN` pri `TEXT_ASSET_AUTOMATION`, `FINAL_URL_EXPANSION_TEXT_ASSET_AUTOMATION`,
`GENERATE_IMAGE_ENHANCEMENT`, `GENERATE_IMAGE_EXTRACTION`, `GENERATE_ENHANCED_YOUTUBE_VIDEOS`,
`GENERATE_DESIGN_VERSIONS_FOR_IMAGES`, `AUTOMATED_VIDEO_CRAWL` (týchto 7 prijme PMax, výpis `pmax_review.py`, časť 1)
a v Demand Gene aj `GENERATE_VIDEOS_FROM_OTHER_ASSETS`. API vracia len nastavené typy, chýbajúci typ neznamená
vypnutý. Automaticky generované materiály bývajú mimo brandu a raz vytvorené sa
v kampani „zaseknú". Pri klientoch s prísnymi brand guidelines (viď brief) je to vždy vysoká priorita.

**Search kampane:** `TEXT_ASSET_AUTOMATION` (prispôsobenie textu) a `FINAL_URL_EXPANSION_TEXT_ASSET_AUTOMATION`
(rozšírenie URL, iná cieľová stránka, než má reklama) sú funkcie AI Max: prispôsobenie textu vyžaduje zapnutý
AI Max, rozšírenie URL zapnuté prispôsobenie textu. `OPTED_IN` pri Search kampani preto čítaj spolu s `/ai-max`
(`ai-max-skill.md`, tabuľka funkcií). Obrázky, logo, odkazy a popisky, ktoré Google k Search reklamám vytvoril sám,
v tomto poli nie sú; čo z nich beží, vypíše `asset_coverage.py` (krok 8.12, „Vytvorené Googlom“) a vypínajú sa
v rozhraní na úrovni účtu.

Kedy navrhnúť vypnutie (výklad, rozhoduje brief a používateľ):

| Automatika | Vypnúť, keď |
|---|---|
| Texty (`TEXT_ASSET_AUTOMATION`) | klient má schvaľovanie textov, regulovaný segment (zdravie, financie, právo), tvrdenia o cene alebo záruke, ktoré sa menia, alebo brief zakazuje formulácie mimo schválených |
| Rozšírenie URL (`FINAL_URL_EXPANSION…`) | web má stránky, kam platený klik nepatrí (blog, kariéra, výpredaj, staré akcie) a nie sú vylúčené; kampaň je postavená na jednej vstupnej stránke; meranie konverzie funguje len na nej |
| Obrázky (vylepšenie, výrez z webu, verzie) | prísne brand pravidlá, produktové fotky s právami tretích strán, web s fotobankou alebo cudzími logami |
| Videá (z podkladov, vylepšené, z webu) | klient má vlastné video a nechce automaticky zostrihané; brand pravidlá pre zvuk a logo |

Zapnutú automatiku bez dôvodu na vypnutie neuvádzaj ako chybu, len ako stav. Či po zapnutí niečo zmenila, ukáže
`change_impact.py --change`, čo vytvorila, `asset_coverage.py` a `pmax_review.py`.

**8.4 Vylúčenia na úrovni účtu (appky, obsahové štítky, umiestnenia)**

```sql
SELECT customer_negative_criterion.type, customer_negative_criterion.content_label.type,
       customer_negative_criterion.mobile_app_category.mobile_app_category_constant,
       customer_negative_criterion.mobile_application.name,
       customer_negative_criterion.placement.url,
       customer_negative_criterion.youtube_channel.channel_id
FROM customer_negative_criterion
```
Kontroluj dve veci:
- **Mobilné appky a hry** — bez vylúčenia `mobile_app_category` (najmä hry) tečú peniaze na omylom kliknuté
  bannery. Týka sa Display, Demand Gen aj PMax. Ak účet míňa na Display alebo Demand Gen a nemá tu ani jeden
  záznam, je to nález s vysokou prioritou. Po zápise over, že vylúčenie naozaj platí (v UI položka „Všetky
  aplikácie“). **Pri účte s Demand Gen** pred plošným vylúčením aplikácií over dopad na jeho zobrazovanie:
  aplikácie tam môžu byť hlavná plocha a vylúčenie by kampaň prakticky vyplo (neoverené).
- **Umiestnenia Display, Video a Demand Gen** — keď účet na ne míňa, spusti
  `python3 scripts/display_video_review.py --client <klient>`: umiestnenia s nákladmi na vylúčenie (od 3× ceny za
  konverziu, omylom kliknuté), zoznamy vylúčení, ktoré nikde neplatia, a kampane bez vylúčení. Do auditu prevezmi
  skórekartu a najväčšie opravy, výklad podľa `display-video-review-skill.md`.
- **Umiestnenia pri PMax** — PMax vylúčenie webu na kampani nedovolí, len zoznam na úrovni účtu (platí aj pre
  Display, Demand Gen a Video). Ak PMax míňa v obsahovej sieti a účet nemá vylúčené žiadne umiestnenia, spusti
  `python3 scripts/pmax_review.py --client <klient>` (časť 7) a zjavný odpad navrhni vylúčiť podľa
  `pmax-asset-group-analyzer-skill.md`, sekcia „7. Umiestnenia“.
- **Obsahové štítky (brand safety)** — reálne enum hodnoty sú `SEXUALLY_SUGGESTIVE`, `PROFANITY`, `TRAGEDY`,
  `SOCIAL_ISSUES`, `JUVENILE`, `PARKED_DOMAIN`, `BELOW_THE_FOLD`, `EMBEDDED_VIDEO`, `LIVE_STREAMING_VIDEO`
  a video ratingy `VIDEO_RATING_DV_G/PG/T/MA`, témy Googlu `BRAND_SUITABILITY_*` (v rozhraní „Vylúčené témy obsahu“).
  Typ inventára `customer.video_brand_safety_suitability`: `UNSPECIFIED` (nenastavené) je nález, Google také účty
  presúva na Maximálny inventár. Odporúčaný rozsah vylúčení navrhni podľa vertikály klienta,
  neplošne. Pri videu pozor: brand suitability sa od v24 nastavuje na účte
  (`customer.video_brand_safety_suitability`), nie na kampani.

**8.5 Frequency cap na Display a remarketingu**

```sql
SELECT campaign.name, campaign.frequency_caps, campaign.advertising_channel_type
FROM campaign
WHERE campaign.advertising_channel_type IN ('DISPLAY', 'VIDEO')
  AND campaign.status = 'ENABLED'
```
Prázdne `frequency_caps` pri remarketingu je nález. **Demand Gen sa nepočíta:** limit frekvencie Google v nej
nepodporuje (skill `google-ads-demand-gen-campaigns`, „Frekvencia“); pri Demand Gen remarketingu posúď frekvenciu
z jedinečného zásahu a veľkosti zoznamu. **Výška stropu je kontextová, nie pevný prah:** východisko
v GDN skille je 3–5/deň (prospecting) a max. 5–7/deň (remarketing); pri malých publikách a dlhom nákupnom cykle
býva vhodnejší konzervatívny strop ~5/týždeň (`references/gdn-tactics.md`). Existujúci strop označ za nález len
vtedy, ak ho podporujú dáta (klesajúce CTR pri rastúcej frekvencii, sťažnosti) alebo je v rozpore s briefom.

**8.6 Audit remarketingu (publikum + optimalizované cielenie)**

```sql
SELECT ad_group.name, ad_group.optimized_targeting_enabled, campaign.name
FROM ad_group
WHERE campaign.status = 'ENABLED' AND ad_group.status = 'ENABLED'
```
```sql
SELECT ad_group.name, ad_group_criterion.type, ad_group_criterion.user_list.user_list
FROM ad_group_criterion
WHERE ad_group_criterion.type IN ('USER_LIST', 'AUDIENCE') AND ad_group_criterion.negative = FALSE
```
Remarketingová kampaň bez priradeného publika alebo so zapnutým `optimized_targeting_enabled` sa potichu mení
na akvizíciu na studenú návštevnosť. Obe zistenia reportuj menovite po kampaniach.

Veľkosť a plnenie zoznamov (aspoň 100 používateľov, prázdny otvorený zoznam = nefunkčný tag), pripravenosť
(len systémové zoznamy, žiadny použiteľný s členstvom 60+ dní; zoznam na vylúčenie tých, čo nakúpili či poslali
dopyt, over ručne), publiká v Searchi
(pozorovanie oproti cieleniu, e-shop bez remarketingu v pozorovaní), Customer Match a vylúčené vekové skupiny
oproti zvyšku účtu: `python3 scripts/audience_review.py --client <klient>` (90 dní, `audience-review-skill.md`).
Do auditu prevezmi skórekartu a akcie; demografické nálezy pri Smart Biddingu len na sledovanie (8.13).

**8.7 Dlho pozastavené kampane**

```sql
SELECT campaign.name, campaign.status, campaign.advertising_channel_type
FROM campaign
WHERE campaign.status = 'PAUSED' AND campaign.experiment_type = 'BASE'
```
Dátum poslednej zmeny stavu dohľadaj v `change_event` (viď 8.9) — ten však siaha **len 30 dní dozadu**. Ak tam
zmena stavu nie je, kampaň je pozastavená **viac než 30 dní** (presný dátum z API nezistíš; uveď „> 30 dní" alebo
ho dohľadaj v `log.md` klienta). Kampaň pozastavená dlhšie, ktorej sezóna sa vrátila, je kandidát na **obnovenie** — nikdy nenavrhuj mazanie. Pozor na arm-kampane ukončených experimentov
(viď `CLAUDE.md`), tie medzi nálezy nepatria.

**8.8 Zdieľané rozpočty**

```sql
SELECT campaign_budget.id, campaign_budget.name, campaign_budget.explicitly_shared,
       campaign_budget.amount_micros, campaign.name, metrics.cost_micros
FROM campaign
WHERE campaign.status = 'ENABLED' AND segments.date DURING LAST_30_DAYS
```
Ak je pri `explicitly_shared = TRUE` jedna kampaň trvalo na strope a má výkon nad cieľom, navrhni jej vyčlenenie
vlastného rozpočtu — spoločný pool ju ticho obmedzuje v prospech slabšej kampane.

**8.9 Audit zmien v účte (kto a čo menil)**

```sql
SELECT change_event.change_date_time, change_event.user_email, change_event.client_type,
       change_event.change_resource_type, change_event.changed_fields, change_event.campaign
FROM change_event
WHERE change_event.change_date_time DURING LAST_14_DAYS
ORDER BY change_event.change_date_time DESC
LIMIT 1000
```
`change_event` má okno **maximálne 30 dní** a vyžaduje `LIMIT`. Zmeny rozdeľ na tri skupiny a reportuj ich zvlášť:
**naše zásahy** (náš e-mail, `client_type` = API/skripty), **zmeny klienta alebo inej agentúry** (`GOOGLE_ADS_WEB_CLIENT`,
ale aj API/skripty s **cudzím** e-mailom — iná agentúra či externý nástroj)
a **automatika Googlu** (auto-apply). Externé zmeny uveď **všetky, bez filtra významnosti** a časovo ich priraď
k prepadom alebo skokom nákladov — väčšinou práve ony vysvetlia, čo sa v účte stalo.

**8.10 Engaged-view a view-through konverzie (ak beží video, Demand Gen alebo PMax)**

```sql
SELECT campaign.name, segments.conversion_attribution_event_type,
       metrics.all_conversions, metrics.all_conversions_value
FROM campaign
WHERE segments.date DURING LAST_30_DAYS AND campaign.status = 'ENABLED'
```
Ak podiel konverzií s `ENGAGED_VIEW` (zhliadnutie bez kliku) presiahne ~10 %, vykázaná návratnosť je nafúknutá.
V reporte uveď číslo aj po odpočítaní a odporúčania o škálovaní stavaj na ňom. Klientovi tento rozdiel vždy
vysvetli — bez toho nepochopí, prečo sa čísla v Ads a v e-shope nezhodujú.

**8.11 Negatíva blokujúce aktívne kľúčové slová**

```bash
python3 scripts/negative_conflicts.py --customer-id <ID>
```
Skript (len číta) porovná existujúce negatíva — zoznamy účtu, zdieľané zoznamy, kampane, reklamné skupiny —
s aktívnymi kľúčovými slovami Search kampaní. V rozhraní tento stav nevidno: slovo je „Aktívne", len nemá
zobrazenia. Priamy konflikt so slovom, ktoré v minulosti konvertovalo, je kritický nález; ostatné konflikty uveď
s otázkou na zámer. Čistý výsledok uveď tiež, spolu s limitom kontroly (porovnáva text kľúčových slov, nie reálne
dopyty). Čítanie výstupu: `operations/playbooks/negative-keyword-skill.md`, Krok 1d. Rovnakým skriptom
s prepínačom `--leaks` over aj úniky cez diakritiku (negatíva, ktorým chýba druhý tvar).

S prepínačom `--list-coverage` over pokrytie zdieľanými zoznamami: kampane Searchu, Shoppingu a PMax bez akéhokoľvek
zoznamu, kampane, ktorým chýba zoznam, čo má väčšina kampaní ich typu, a zoznamy prázdne či nepriradené nikam. Nová
kampaň zoznam nededí a v dopytoch to dlho nevidno. Nebrandová kampaň bez zoznamu je nález; brand bez zoznamu (alebo
bez zoznamu, ktorý brand ráta ako negatívum) je často zámer, opýtaj sa.

**8.12 Pokrytie assetov vo vyhľadávacích kampaniach**

```bash
python3 scripts/asset_coverage.py --customer-id <ID>
```
Skript (len číta) spočíta pre každú aktívnu reklamnú skupinu Search kampaní assety, ktoré má reálne k dispozícii
(účet, kampaň, skupina): odkazy na podstránky, popisky, štruktúrované úryvky, názov a logo firmy, obrázky, telefonát,
lokalita. Kampaň má stav podľa svojej najslabšej skupiny a skript tie skupiny vypíše. Pri popiskoch a štruktúrovaných
úryvkoch ráta len najužšiu sadu, lebo užšia úroveň bráni zobrazeniu vyššej. Nálezom je každý
povinný typ pod cieľom (❌ chýba, ⚠️ slabé) a každý zamietnutý asset. Pripojenia označené ako neoverené Google ešte
neposúdil, do pokrytia sa nerátajú. Pri názve a logu firmy over, či má klient
dokončené overenie inzerenta, bez neho sa nezobrazia. Pri firme s prevádzkou je nálezom aj chýbajúca lokalita
(neprepojený Firemný profil Google). Doplnenie navrhni cez skill `google-ads-search-assets`.
Skript otvorí aj cieľové stránky assetov (účet, zapnuté kampane vrátane PMax, bez ramien experimentov). Nálezom je
HTTP chyba, presmerovanie na úvod alebo inú doménu a chybový titulok; pri HTTP 403/429 over stránku v prehliadači
(ochrana proti robotom). Zoznam „text odkazu → titulok stránky“ prejdi očami: odkaz má viesť tam, kam sľubuje.
Reťaz dvoch a viac presmerovaní je poznámka: do assetu patrí konečná adresa.
Časť „Kvalita assetov“ (všetky typy kampaní) pridáva štyri nálezy: **neaktuálny asset** (koncový dátum po termíne
alebo do 7 dní, minulý rok alebo sezóna mimo obdobia v texte; rok a sezóna sú podnet, text over), **odkaz na
podstránku, ktorý vedie na stránku reklamy** (nahradiť inou podstránkou), **assety vytvorené Googlom** so
zobrazeniami a klikmi za 30 dní (každý zobrazovaný si pozri; čo nesedí s ponukou alebo značkou, navrhni odstrániť
a doplniť vlastným; výkon je vodidlo, nie verdikt) a pri popiskoch a úryvkoch **užšiu sadu pod cieľom, ktorá skrýva
väčšiu sadu vyššie** (doplniť na cieľ, alebo odpojiť). Pri odkazoch na podstránky sa úrovne zobrazujú spolu, tam
taký nález nevzniká.

**8.13 Zariadenia, hodiny a kraje: úpravy, ktoré stratégia používa**

Ktorá páka pri ktorej stratégii vôbec funguje:

| Stratégia | Úprava ponuky pre polohu a čas | Úprava pre zariadenie | Čo navrhovať |
|---|---|---|---|
| Ručná CPC, Max. kliknutia | áno | áno | úpravy ponúk, vylúčenie „mŕtvych“ výsekov |
| Max. konverzie / hodnota, tCPA, tROAS, cieľový podiel zobrazení | ignoruje | len −100 % (vylúčenie); pri tCPA mení cieľ | vylúčenie polohy alebo zariadenia, rozvrh reklám |

**Pri tCPA úprava pre zariadenie nemení ponuku, ale cieľ CPA na tom zariadení** (+40 % pre mobil pri cieli 10 €
= cieľ 14 € na mobile) a Google ju započíta do priemernej cieľovej CPA. Je to skutočná zmena cieľa, ktorú nastavenie
kampane neukáže: over, či je zámer, inak ju navrhni odstrániť. Úprava skupiny sa nepoužije, keď má kampaň to isté
zariadenie na −100 %. Zdroj: pomoc Google Ads, „About bid adjustments“ (answer/2732132) a „About Target CPA
bidding“ (answer/6268632), overené 24. 12. 2026. Obe veci aj zoznam vylúčených zariadení vypíše
`scripts/account_diagnostics.py`, kontrola 10; dotaz nižšie je na ručné overenie.

Rozvrh reklám a vylúčenia rešpektuje každá stratégia. Smart Bidding zariadenie, polohu a čas upravuje sám pri každej
aukcii, preto ich ručné delenie pri ňom zvyčajne nič nenájde (typicky žiadny
kraj, zariadenie ani 4-hodinový blok s 10+ konverziami a cenou 1,75× nad kampaňou).

```sql
SELECT campaign.name, campaign.bidding_strategy_type, campaign_criterion.type, campaign_criterion.negative,
       campaign_criterion.bid_modifier
FROM campaign_criterion
WHERE campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'
  AND campaign_criterion.type IN ('LOCATION', 'PROXIMITY', 'AD_SCHEDULE', 'DEVICE')
```
K tomu `ad_group_bid_modifier.device.type` a `.bid_modifier` z `ad_group_bid_modifier`. Chýbajúci `bid_modifier`
znamená 1,0, nula pri zariadení je vylúčenie.

- **Nález (nízka priorita): úprava, ktorú stratégia ignoruje.** Poloha alebo čas s úpravou iné než 1,0, alebo
  zariadenie s úpravou iné než 0 pri Smart Biddingu. Neškodí, ale klame toho, kto účet číta, a pri prechode na
  ručnú CPC sa nečakane zapne. Navrhni odstrániť. Príklad: kampaň na Max. hodnotu
  s −20 % pre zariadenie na kampani aj v troch reklamných skupinách.
- **Delenie výkonu** (`segments.device`, `segments.hour` v blokoch po 4 hodinách, `user_location_view` so
  `segments.geo_target_region`, 90 dní) rob len pri kampaniach na ručnej CPC alebo Max. kliknutiach, prípadne keď
  klient alebo brief ukazuje na konkrétny čas či miesto. Výsek porovnávaj s jeho vlastnou kampaňou, nikdy s účtom.
  „Mŕtvy“ = 0 konverzií pri nákladoch aspoň 3× cieľová cena za konverziu (pri lead gene z briefu, inak cena kampane).
  Kampaň s 1–2 konverziami ako meradlo nestačí; vtedy ber cieľ z briefu. Príklad: noc 0–7 h, 46 € bez
  konverzie → rozvrh 7:00–23:30.
- **Zápis rozvrhu po schválení:** `scripts/ads_ops.py rozvrh --campaign-id … --days po-pi --from 7:00 --to 20:00`;
  existujúci rozvrh nahradí len s `--replace`.
- **Hodiny sú v časovom pásme účtu** (`customer.time_zone`), rozvrh reklám tiež. Pri účte s inou zónou než trh to
  v návrhu rozvrhu uveď.

**8.14 Siete pri vyhľadávacích kampaniach**

`campaign.network_settings.target_content_network` a `.target_search_network` pri Search kampaniach, náklady
a konverzie podľa `segments.ad_network_type` za 30 dní.
- **Displej pri Search kampani** (`target_content_network = TRUE`) je nález: kampaň míňa v obsahovej sieti
  s textovými reklamami a jej výkon sa mieša. Typicky sa
  objaví pri prevzatom účte. **Od februára 2027** takej kampani zmizne doterajšie rozdelenie útraty (Google);
  v náleze to uveď s termínom. Ak klient obsahovú sieť v Searchi chce, náhrada je nízka priorita obsahovej siete
  so stropom (dnešné správanie zodpovedá stropu 50 %), inak ju vypni.
- **Partneri vyhľadávania:** uveď, či sú zapnutí a koľko stoja. Zmenu navrhni, len keď to čísla partnerov podložia
  (náklady bez konverzií aspoň 3× cieľová cena za konverziu).
- **Priorita kanálov** (od 10/2026, Google zapína postupne, len v UI): pri obsahovej sieti a partneroch je
  alternatívou k vypnutiu nízka priorita so stropom v % denného rozpočtu. Navrhni ju, keď kanál niečo prináša, ale
  menej ako vyhľadávanie, alebo keď ho chce klient otestovať s malým rozpočtom; keď kanál nič neprináša, vypni ho.
  Rovnako v Shoppingu (partneri) a PMax (obsahová sieť, partneri; nález z `pmax_review.py` časti 2). Detail
  a obmedzenia: `references/pmax-tactics.md`, sekcia „Priorita kanálov“. Pri PMax a Demand Gen nízku prioritu
  nedávaj riadku „Kanály na Googli“ (všetky služby Googlu spolu). Dostupnosť v účte API neukáže, over ju
  v nastaveniach kampane; v tabuľke uveď stav „nastavené / nenastavené / kartu účet nemá / neoverené v rozhraní“.

**8.15 Podozrenie na podvodné kliky (na požiadanie, nie v každom audite)**

Rob, keď sa klient pýta „nekliká nám niekto na reklamy?“, alebo keď útrata stúpla bez klikov z cielenej oblasti.
Poradie je dôležité: najprv to, čo Google odfiltroval, až potom platené kliky.

- **1. Neplatné kliky:** `python3 scripts/invalid_clicks.py --client <klient>` (účet mimo konfigurácie
  `--customer-id <ID> --login-customer-id <MCC>`, `--all` všetky sledované). Miera neplatných klikov účtu, kampaní
  oproti zvyšku účtu (všetky typy vrátane vyhľadávania) a dni so skokom (aspoň 10 neplatných a miera dňa aspoň
  2× nad mierou kampane). **Neplatné kliky Google neúčtuje: nie je to strata** a vysoká miera znamená, že filter
  pracuje. Klientovi to povedz ako prvé. Kampaň ⚠️ (aspoň 30 neplatných a miera aspoň 2× nad zvyškom účtu) je
  podnet na krok 2, nie dôkaz. Obsahová sieť, Demand Gen a video mávajú mieru vyššiu, porovnávaj kampane toho istého typu.
- **2. Platené kliky po rezoch**, len pri kampani ⚠️ alebo pri konkrétnom podozrení klienta. Rezy: partneri
  vyhľadávania (`segments.ad_network_type`), umiestnenia (`/display-video-review`, sekcia 1; PMax
  `performance_max_placement_view`), mimo cielenej oblasti (`user_location_view`, 8.1), hodina a zariadenie (8.13).
  Rez je **podozrivý, len keď platí oboje**: miera konverzie výrazne pod zvyškom kampane **a** zapojenie v GA4
  výrazne pod základom (podiel zapojených relácií a čas rezu oproti reláciám z Google Ads mimo neho; `ga4_report`
  z `scripts/landing_page_priority.py`, `ga4_property` účtu). Najmenej 30 klikov v reze. „Výrazne“ pri našich
  objemoch znamená mimo náhody, nie pevný násobok: mieru konverzie over testom ako v `performance_drivers.py`
  (`cr_z`, hranica `Z_LIMIT`) a uveď počty, z ktorých je. Keď je slabá len miera konverzie a zapojenie je bežné,
  nie je to podvod, ale **nízka hodnota**: rieši sa cielením (vylúčenie umiestnenia, partnerov, oblasti), nie
  sťažnosťou. Verdikt „deň s dvojnásobkom klikov a nulou konverzií“ nepoužívaj, pri malých objemoch je deň bez
  konverzie bežný.
- **3. Čo nemáme:** IP adresy klikov Google Ads neposkytuje, sú len v logoch servera klienta. Bez nich sa nedá
  povedať, kto klikal, ani vylúčiť IP adresu; ak ich klient dodá, vylúčenie IP je zmena v účte na schválenie.
- **4. Žiadosť Googlu o prešetrenie:** keď krok 2 podozrenie potvrdí, klient alebo my podáme žiadosť cez Click
  Quality formulár: ID účtu, presné dátumy, kampane a zoznam klikov s `gclid` z `click_view` (jeden deň na dotaz).
  Google prešetruje len **posledných 60 dní** (nápoveda Googlu „About invalid traffic“, overené 7. 12. 2026), preto
  nečakaj. Výsledkom môže byť dobropis; sľubovať ho klientovi nemožno.
- **5. „Treba nástroj proti podvodným klikom?“** Naše postupy odpoveď nemajú; toto je odporúčanie mimo nich:
  kým krok 1 ukazuje bežnú mieru a krok 2 nenájde podozrivý rez, platený nástroj nemá čo riešiť. Zvážiť ho má
  zmysel až pri potvrdenom opakovanom podozrení v kampani s veľkou útratou, a aj vtedy porovnať jeho cenu so sumou,
  o ktorú ide.

Do tabuľky sekcie 8 tento bod nepatrí, kým ho audit nerobil; ak áno, stav ⚠️ len pri potvrdenom reze z kroku 2.

**Formát výstupu sekcie:** tabuľka `Kontrola | Stav (✅ / ⚠️ / ❌ / — nevzťahuje sa) | Nález | Odporúčaná akcia`.
Každý bod musí skončiť stavom; „nevzťahuje sa“ vždy s dôvodom (napr. „účet nemá Display ani Demand Gen“), nikdy
prázdny riadok ani „v poriadku“ bez kontroly. Prítomnosť nie je výkon: rozšírenie, ktoré sa nezobrazuje, strom
produktov, ktorý nepokrýva feed, alebo zoznam negatív, ktorý nie je pripojený, je nález, hoci nastavenie „existuje“.
Nálezy s priamym dopadom na plytvanie (8.1, 8.4,
8.5, 8.6) patria medzi kritické alebo vysokú prioritu, zvyšok podľa dopadu.

### 9. Rýchle výhry
Zhrň top 5-10 zmien, ktoré by mali najväčší dopad, zoradené podľa odhadovaných úspor alebo zlepšenia. Sumy
počítaj podľa `operations/frameworks/core-ppc-reasoning.md`, sekcia 5: spočítané plytvanie, odhad úspory
a príležitosť uvádzaj zvlášť a každý klik započítaj len raz.

### 10. Hlbšie analýzy nad rámec auditu
Audit ich nespúšťa, len odporučí. Odporuč analýzu, len keď ju podporuje konkrétny nález z auditu (číslo, kampaň,
produkt), nie „pre istotu“. Najviac 3–4, zoradené podľa toho, koľko peňazí sa ich týka.

| Keď audit zistí | Odporuč | Prečo |
|---|---|---|
| E-shop so Shoppingom alebo PMax a zamietnuté produkty, chýbajúce atribúty, slabé titulky alebo pokles Shoppingu | `/feed-audit` | Celý feed z Merchant Center spojený s výkonom produktov |
| PMax berie veľkú časť rozpočtu, neplní cieľ, alebo nie je jasné, kam míňa (kanály, skupiny podkladov) | `/pmax-asset-group-analyzer` | Rozpad PMax po skupinách podkladov, kanáloch a podkladoch |
| Pár produktov nesie väčšinu nákladov Shoppingu alebo PMax, zvyšok katalógu takmer nebeží | `/product-bucketing` | Overí spätným testom, či má delenie produktov oporu (výsledok môže byť „nedeliť“) |
| Verdikty z kroku 2 ukazujú na zmenu stratégie (kampaň bez cieľa nad 30 konverzií, cieľ ďaleko od výkonu, nevhodná stratégia pre objem) | `/bidding-strategy-selector` | Stratégia a výška cieľa pre každú kampaň |
| Výkon klesá a nie je jasné, či trh, alebo účet; podozrenie, že účet nepokrýva časť sortimentu | `/keyword-monitor` + `gap` | Trend trhu po témach a trh oproti účtu |
| Navrhuješ nový vzorec titulkov pre veľa produktov (nie opravu chyby) | `/shopping-ab-test` | Či zmena naozaj prinesie viac klikov; náhľad povie, či to účet unesie |
| Lead gen bez evidencie dopytov alebo s podozrením na slabú kvalitu dopytov | `/lead-review` | Cena kvalifikovaného dopytu a zákazky po kampaniach |
| Za posledných 30–60 dní sa menil rozpočet alebo cieľ a výkon sa pohol | „Čo nasledovalo po zmene“ (`scripts/change_impact.py`) | Či sa pohyb dá odlíšiť od bežného kolísania |
| ROAS alebo cena za konverziu sa pohli a nie je jasné, či kvôli CPC, miere konverzie, alebo hodnote objednávky | `scripts/performance_drivers.py` (`--days 28`) | Rozklad zmeny na zložky s kontrolou náhody a mixu kampaní |
| Desiatky drahých dopytov bez konverzie, ktoré audit nestihol prejsť | `/negative-keywords` | Úplná analýza dopytov s 90-dňovou poistkou |
| Reklamy majú nadpisy, ktoré sa takmer nezobrazujú, chýbajúce skupiny posolstva alebo piny mimo pravidiel | `/rsa-review` → `/ad-copy` | Zadanie pre nové texty a ich napísanie |
| PMax a Shopping berú dopyty, na ktoré má účet Search, alebo nie je jasné, cez akú zhodu prichádza dopyt (voľná zhoda, AI Max) | `/search-structure` | Náklady a konverzie podľa zdroja dopytu a prekryv Search × Shopping × PMax |
| Search kampaň má zapnutý AI Max (aj nevedome, v rozhraní je predvolený alebo ho prepol Google), alebo klient chce viac objemu zo Searchu pri plnení cieľa | `/ai-max` (vo vývoji) | Stav, či zapnúť a v akej podobe, zdroj dopytu, konkurenti, partneri a kombinácie |
| E-shop má Search len na pár kategórií alebo žiadny, hoci katalóg je široký | Skill `google-ads-keyword-research`, Krok 0 (`scripts/landing_page_priority.py`) | Ktoré kategórie unesú platený klik pri cieli ROAS (zadarmo; platené doplnky len po súhlase) |
| Titulky produktov v Shoppingu/PMax nemajú slová z dopytov, ktoré predávajú, alebo sa kupuje iný model, než aký sa hľadá | `scripts/shopping_query_product.py` (GA4, zadarmo), potom `/shopping-ab-test` | Ktorý dopyt predal ktorý produkt a slová chýbajúce v titulkoch |
| Účet míňa na Display, Video alebo Demand Gen a audit v 8.4 videl umiestnenia bez návratu, kampaň bez vylúčení alebo video bez merania zhliadnutí | `/display-video-review` | Umiestnenia s nákladmi, miera zhliadnutia po formátoch, kanály a podklady Demand Gen |
| PMax alebo Demand Gen má skupinu či reklamu pod minimom obrázkov alebo bez niektorého pomeru strán (8.3, 8.4) a klient nemá grafika | `/bannery` | Obrázky zložené z fotiek klienta podľa brand manuálu; potrebuje fotky a schválené texty |
| Audit v 8.6 videl prázdny alebo malý remarketingový zoznam, Search e-shopu bez zoznamov v pozorovaní, starý Customer Match alebo vylúčené vekové skupiny | `/audience-review` | Zoznamy, Customer Match a demografia s testom oproti vlastnej kampani (90 dní, raz za štvrťrok) |
| Konkurencia má kategórie či stránky, ktoré účet ani web nepokrýva (synonymá kategórií, chýbajúci sortiment) | `/competitor-gap` | Medzery s hľadanosťou pre Ads aj SEO (DataForSEO platené, len po súhlase) |

Ak niektorú z týchto analýz klient mal nedávno (pozri `clients/<klient>/reports/` a log), neodporúčaj ju znova,
odkáž na ňu.

## Formát výstupu

Štruktúruj svoj audit takto:

1. **Výkonné zhrnutie** (3-5 viet)
2. **Skóre zdravia účtu** zo skórekarty oblastí. Tabuľka `Oblasť | Stav (✅ / ⚠️ / ❌) | Kľúčové číslo | Prečo` pre
   oblasti: meranie (krok 7), plytvanie v dopytoch (4), štruktúra a kľúčové slová (2, 3), reklamy a assety (5, 8.12),
   bidding a rozpočet (2), nastavenia a hygiena (8). Stav oblasti = jej najhorší nález (❌ kritický alebo vysoký,
   ⚠️ stredný). Skóre: začni na 10, každá ❌ −1,5, každá ⚠️ −0,5, a výpočet ukáž pod tabuľkou. Rovnaký výpočet robí
   skóre porovnateľné medzi auditmi; ak ho kontext klienta skresľuje, povedz to vetou, výpočet nemeň.
2b. **Hygiena účtu** (tabuľka z bodu 8 — checklist nastavení so stavom a akciou)
3. **Kritické problémy** (oprav ihneď)
4. **Vysoká priorita** (oprav tento týždeň)
5. **Stredná priorita** (oprav tento mesiac)
6. **Nízka priorita / Nice to have**
7. **Čo funguje dobre** (toto nemeň)
8. **Odporúčané ďalšie analýzy** (z kroku 10: príkaz, nález, ktorý ho odôvodňuje, a čo od neho čakať)

Vždy uvádzaj konkrétne čísla: názvy kampaní, text kľúčových slov, skutočné sumy výdavkov a jasné odporúčané akcie.

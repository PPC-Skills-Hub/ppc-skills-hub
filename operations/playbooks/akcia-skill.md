# Akcia: Black Friday a veľký výpredaj (príprava, počas, po)

Postup pre klienta, ktorý akciu naozaj robí. Bez akcie sa nič z tohto nenastavuje,
len sa výsledky v tých dňoch čítajú oproti minulému roku (`references/operations-tactics.md`, „Pri hodnotení
výsledkov“). Klientovi, ktorý vlani nebežal, retrospektíva nevznikne; účet s rovnakým sortimentom ber len ako
orientáciu, nie ako podklad pre čísla.

Podklady: fázy sezóny a postup počas BF v `references/operations-tactics.md`; páky (sezónna úprava, Promotion mode, cieľ) v `references/bidding-tactics.md`;
pravidlá sezónnej úpravy v `bidding-strategy-selector-skill.md`, sekcia „Vylúčenia dát a sezónne úpravy“; feed pred
akciou v `feed-audit-skill.md`, sekcia „Pred Black Friday a veľkou akciou“. Pri rozpore platia playbooky.

## 0. Otázky klientovi a bod zvratu pri zľave

Klient napíše „od piatka 25 % zľava, potlačte reklamy, rozpočet nie je problém“. Skôr než otvoríš účet, vypýtaj si
tri veci, jednou vetou každú:
1. **Marža zľavnených produktov po zľave** (a či v nej je doprava, poplatky a či časť zľavy hradí dodávateľ).
2. **Odkedy dokedy platia ceny na webe a vo feede** (`sale_price`, `sale_price_effective_date`; `price` ostáva pôvodná).
3. **Koľko najviac navyše za celú akciu.** „Nie je problém“ nie je suma. Zisti aj, či ju chce minúť, alebo len dovoliť.

Potom `python3 scripts/promo_readiness.py --client <klient> --event OD:DO --discount 25 [--sale-share 60] [--sale-margin 25]`,
časť 8 (bez marže v konfigurácii `--margin`):
- **Marža po zľave = (marža − zľava) ÷ (1 − zľava).** Zo 40 % je pri zľave 25 % len 20 %, bod zvratu sa zdvihne
  z 250 na 500 % a na rovnaký hrubý zisk treba o 167 % viac objednávok. Klient uvádza vyššiu maržu? Over prečo.
- **Cieľ** počas zľavy nikdy pod bod zvratu pri zľave, radšej s rezervou (cieľ je priemer, časť klikov je pod ním).
  Krok najviac 20 % a po akcii späť. Kampaň, ktorej odhad je už pod bodom zvratu, cieľ neznižuje.
- **Rozpočet pridaj len kampani, ktorá ho míňa celý** a stráca pre rozpočet zobrazenia (PMax: čerpanie 95 %+).
- **Pravidlo zastavenia zapíš pred spustením:** ROAS od začiatku akcie oproti bodu zvratu pri zľave, kto ho denne
  pozrie, čo urobí a deň návratu (`--phase den --discount`, termín do `terminy.csv`). Posledné 3 dni sú len včasné
  varovanie, konverzie dobiehajú.
- **Search spusti, keď sú ceny na webe, Shopping a PMax, keď sú vo feede.** Podklady bežiacej PMax počas akcie nemeň.
  Odkaz na akciu pridaný na kampaň nahradí odkazy z účtu: over, čo sa stratí.

**Odpoveď klientovi:** `references/operations-tactics.md`, „Odpoveď na otázku klienta“.

## Kalendár

| Kedy | Čo | Nástroj |
|---|---|---|
| hneď ako sa o akcii dozvieš | tri otázky klientovi, bod zvratu pri zľave, pravidlo zastavenia (krok 0) | `promo_readiness.py --discount` |
| 3 týždne pred | retrospektíva minulej akcie, výška sezónnej úpravy, feed audit | `bidding_events.py retro`, `season`, `/feed-audit` |
| týždeň pred | kontrola pripravenosti, rozpočty a texty pripravené, posledné zmeny | `promo_readiness.py --phase pred` |
| 3–4 dni pred | texty akcie, vianočné texty a promo podklady schválené | `promo_readiness.py` (časť 5) |
| od 1. 11. | žiadne zmeny štruktúry (nové kampane, skupiny, prestavba) | |
| počas, ráno a popoludní | meria sa nákup, texty schválené | `promo_readiness.py --phase den` |
| počas, popoludní (od ~16:00) | ťahá akcia? predaj oproti bežným dňom a vlaňajšku, rozpočty do večera | `promo_readiness.py --phase den --last-year OD:DO` |
| počas | malé kroky, rozhodovať po dňoch | `references/operations-tactics.md` |
| deň po | rozpočty, stropy, promo podklady a texty späť | `promo_readiness.py --phase po` |
| 3 týždne po | retrospektíva tejto akcie, keď dozrejú konverzie; zistenia do logu | `bidding_events.py retro` |

Termíny „deň po“ a „3 týždne po“ vypíše `promo_readiness.py`; zapíš ich do `operations/terminy.csv`.

## 1. Retrospektíva minulej akcie

`python3 scripts/bidding_events.py retro --client <klient> --event OD:DO [--goal-roas P]`

Okná: bežné (28 dní), nábeh (21 dní pred akciou), akcia, 10 dní po, ďalších 11 dní. Pri každom náklad, CPC a miera
konverzie oproti bežnému obdobiu a ROAS (CPA) podľa dňa kliku aj podľa dňa konverzie.

- **Presun predaja z nábehu do akcie.** Skript zmeria z dňa kliku a pásma oneskorenia konverzií, koľko hodnoty
  klikov z nábehu prišlo až počas akcie, a porovná to s bežným presunom (koniec bežného obdobia do rovnako dlhého
  času po ňom; ten pozná aj Smart Bidding). Až presun nad bežný od 5 % je podklad pre dočasne miernejší cieľ
  v nábehu o toľko, koľko skript ukáže (`bidding-strategy-selector-skill.md`, „Do výpredaja s privysokým cieľom
  nevstupuj“), s maržou a bodom zvratu z briefu. Pod 30 konverziami z klikov nábehu (náhoda) a pri presune nad 30 %
  (nábeh predáva hlavne cez akciu, percentuálna úprava cieľa nedáva zmysel) skript číslo nedá a rozhoduje playbook
  biddingu. Presun v jednotkách percent je pod prahom, cieľ v nábehu sa vtedy
  nemení.
- **Stĺpce podľa kliku a podľa dňa konverzie** sú len opis. Podľa dňa konverzie okno získa nákupy zo starších klikov
  a stratí nákupy svojich klikov, ktoré prišli po ňom. Z ich rozdielu nevyvodzuj, kam kliky z nábehu predali.
- **Akcia: CPC oproti miere konverzie.** CPC rástlo viac než miera konverzie = platili sme drahšie kliky, než akcia
  uniesla. Miera rástla viac = bolo miesto na viac objemu (rozpočet, nie cieľ).
- **Po akcii.** Drahšie kliky pri nižšej miere konverzie = Smart Bidding dobiehal akciu. Až vtedy je podklad pre
  úpravu nadol hneď po akcii; inak ju nenastavuj (pravidlo v playbooku biddingu). Keď je miera
  konverzie po BF vyššia než pred ňou (Vianoce) alebo CPC ostane na úrovni novembra, úprava nadol by uškodila.
- **Útlm po akcii** je opačný vzor: kliky za deň aj CPC aspoň o 10 % pod bežným obdobím po akcii, ktorá skončila
  pod cieľom. Smart Bidding mohol slabú akciu dorovnávať nižšími ponukami; po prestrelenej
  sezónnej úprave môže trvať aj týždne, kým sa výkon vráti. Rovnako vyzerá slabší dopyt
  alebo nižší rozpočet po akcii: pozri archív zmien a stratu podielu zobrazení pre hodnotenie v tých dňoch. Skript
  útlm hlási, či akcia skončila pod cieľom, povie s `--goal-roas` / `--goal-cpa`. Útlm je podklad pre úpravu o stupeň
  nižšie na ďalšiu akciu, nie pre úpravu nadol ani zmenu cieľa.
- **Medziročný rast klikov** pred akciou a v akcii vlani: ak sa zhodoval, dnešný rast je odhad pre akciu. Rast pred akciou
  a v akcii sa môže líšiť aj násobne, ber ho len ako vodítko.
- Konverzie sú podľa dnešného nastavenia akcií. Zmenu merania medzi vlaňajškom a dneškom (log klienta) zohľadni.
- **Je tohtoročná akcia porovnateľná s minulou?** Retrospektíva aj `season` stoja na minulej akcii. Pred použitím ich
  čísel porovnaj výšku zľavy, produkty alebo kategórie v akcii (nesie ich kampaň, ktorej dávaš úpravu?), dĺžku
  a konkurenciu, ak ju poznáš. Zdroj: log klienta (krok 5), stránka akcie, klient. Keď je tohtoročná akcia slabšia
  alebo iná, vlaňajšia hodnota na klik neplatí: štart o stupeň nižšie (+10 % namiesto +20 %, pri +10 % nenastavovať).
  Typické zlyhanie: úprava podľa minuloročnej akcie pri inej konkurencii a štruktúre zliav, miera konverzie
  nevzrastie, CPC ide hore, objednávky navyše neprídu, ROAS je hlboko pod cieľom a nasleduje útlm (vyššie). Keď sa porovnať
  nedá (vlaňajšia akcia nie je zapísaná), povedz to používateľovi pri návrhu úpravy.

Výšku sezónnej úpravy rátaj zvlášť (`bidding_events.py season`): štart +20 / +10 % podľa toho, o koľko drahší klik
akcia unesie (hodnota na klik), nie celý nárast miery konverzie (playbook biddingu, „Sezónna úprava“). Retrospektíva
povie, kde, nie koľko.

## 2. Týždeň pred akciou

`python3 scripts/promo_readiness.py --client <klient> --event OD:DO [--sba]`

0. **Čo sa dá na kampaň použiť:** sezónna úprava (Smart Bidding s cieľom, PMax vždy; pri Demand Gen od API v26.2
   ako beta a bez účinku na Discover, skript to pri kampani uvedie), Promotion mode (Search, Standard Shopping
   a PMax s cieľovým ROAS na kampani, nie portfólio ani zdieľaný rozpočet; len v rozhraní, otvorená beta; pomocník
   Googlu 18111661) alebo len rozpočet a ponuky. Kampaň na manuálnom CPC nemá ani jedno (páka rozpočet a ponuky).
   Promotion mode: pri fixnom rozpočte samotná tolerancia 10–15 %; malé kampane môžu podliezť toleranciu.
   Skript to pri kampaniach s možnosťou Promotion mode vypíše:
   - **Kedy zapnúť:** akciu do 7 dní 3–5 dní vopred (víkendovú od pondelka či utorka), lebo Exploration v pozadí
     sa za víkend nestihne prejaviť; Google radí až prvý deň akcie. Akciu na 8–14 dní od prvého dňa. Nad 14 dní
     sa do okna nezmestí: cieľ a rozpočet ručne, s návratom v deň po akcii (krok 4).
   - **Tolerancia:** 10 % je postrčenie, 20 % má citeľný dopad, 30 % je pre väčšinu plytvanie (zmysel má len
     tam, kde bol cieľ dlho privysoký a čísla účtu dobre poznáš). Začni na 10 %, ďalšiu akciu podľa výsledku.
   - **So sezónnou úpravou:** neprekrývajú sa (úprava dvíha ponuky v aukciách, kde už sme, tolerancia vedie do
     nových), riziko sa však sčíta: úprava, ktorá bola sama na hrane, s toleranciou 15 % hranu prekročí. Bez
     skúsenosti s úpravou na účte najprv len tolerancia 10–15 %, úprava až pri ďalšej akcii.
   - **Len kampane s produktmi v akcii,** nie celý účet.
   - **Kde v rozhraní:** nastavenia kampane → „Režim propagácie“ (BETA): dátumy proma, „Tolerancia cieľovej NVR“,
     „Dodatočný denný rozpočet“.
   - **Z pomocníka Googlu:** tolerancia 5–90 % a so samostatne zapnutou Exploration sa sčíta (20 % + 20 % = 40 %);
     počas akcie sa cieľ a rozpočet menia len v paneli Promotion mode; koniec sa dá posunúť, kým okno nepresiahne
     14 dní; rozpočet navyše len pri dennom rozpočte, nie pri celkovom rozpočte kampane. Exploration je stavaná na
     kampane, ktoré rozpočet nebrzdí (pri brzde ju Google vypne): kampani, ktorá míňa celý rozpočet, daj
     s toleranciou aj rozpočet navyše, inak tolerancia nič nespraví.
   - **Kontrola:** pár porovnateľných kampaní (pri klientovi s viac trhmi jednu krajinu)
     nechaj bez Promotion mode a zapíš do logu, ktoré to sú. Bez toho sa po akcii nedá povedať, či zabrala
     tolerancia, alebo akcia samotná (krok 5).

1. **Rozpočty:** kampaň, ktorá minula rozpočet 3 a viac zo 7 dní alebo stráca podiel zobrazení pre rozpočet, vstúpi
   do akcie s brzdou. Zvýš rozpočet pár dní vopred, výdavky riaď cieľom. Sumu ber z `clients/<klient>/brief.md`
   (sekcia `Budget`), zmenu schvaľuje používateľ. **Pri fixnom mesačnom rozpočte** je brzda zámer: na akciu buď presun
   v rámci mesiaca (časť rozpočtu z dní po akcii do akcie), alebo dočasné navýšenie na akciu od klienta. Pozor na
   nábeh: ak retrospektíva ukáže, že kliky z nábehu predávajú aj v akcii, nešetri na nábehu celý presun.
2. **Strop CPC:** so sezónnou úpravou aspoň 3× priemerného CPC (`--sba`), inak úprava ponuky nezvýši. Po akcii späť.
3. **Limit rozpočtu účtu:** očakávaná útrata = vlaňajšie okno akcie × medziročný rast útraty za 90 dní. Úverový
   limit pri mesačnej fakturácii API neukazuje, pri útrate nad bežný mesiac ho over vo Fakturácii.
4. **Promo podklady** s dátumami akcie (začiatok aj koniec, nech po akcii zmiznú samy).
5. **Texty:** text akcie v nadpisoch a popisoch pripravený (pozastavená reklama alebo skupina sa ráta), piny väčšinou
   netreba. **Vianočné texty** hotové týždeň pred akciou, po nej sa ide rovno do Vianoc. **Schválené 3–4 dni pred
   akciou** (texty aj promo podklady): kontrola trvá väčšinou do pracovného dňa, pred akciou dlhšie. Pozastavená reklama
   kontrolou prechádza tiež. Skript vypíše zamietnuté, v kontrole a čakajúce; zamietnuté oprav
   hneď, nie v deň akcie.
6. **Bez zmien štruktúry od 1. 11.:** nová kampaň alebo skupina sa v akcii ešte učí. Skript vypíše, čo pribudlo.
7. **Sezónna úprava a vylúčenia:** úprava len podľa `season` a pravidiel v playbooku biddingu. Vylúčenie dát na akciu
   nie (je na chyby merania).

**Demand Gen (možnosť, nie štandard).** Promotion mode Demand Gen nemá, sezónna úprava je beta
(časť 0). Konverzie z Demand Gen prichádzajú neskôr než z vyhľadávania, počas akcie ho preto nehodnoť po dňoch.
Možnosť z praxe: hlavnú celoročnú kampaň na akciu nemeniť a pustiť vedľa nej samostatnú kampaň s akčnými kreatívami
na Max. konverzie alebo Max. hodnotu konverzií bez cieľa, ktorá sa po akcii pozastaví. Ide to proti bodu 6 (nová kampaň
sa v akcii ešte učí), preto len pre účet s bežiacim Demand Gen a dostatkom konverzií a len s výslovným súhlasom
používateľa: kampaň pripravená a schválená 3–4 dni pred akciou, vznikne pozastavená (brána B0 v `rozbeh-kampane-skill.md`),
pozastavenie po akcii v `terminy.csv`.

Feed: `/feed-audit` (zamietnutia podľa stratených klikov, ceny so `sale_price` a dátumami).

## 3. Počas akcie

`python3 scripts/promo_readiness.py --client <klient> --event OD:DO --phase den` ráno (~10:00) a popoludní každý deň
akcie. Chyba merania v deň akcie stojí najviac a denná kontrola (`CONV_DROP`) ju ukáže až ráno na druhý deň.
- **Meria sa nákup?** Zapojené relácie a nákupy v GA4 a nákupy v Ads po akciách (verdikt z primárnych) od polnoci do
  poslednej celej hodiny oproti priemeru 7 predošlých dní, k tomu nákupy v GA4 za posledných 30 minút.
  KRITICKÉ (GA4 bez nákupu pri bežnej návštevnosti) = hneď klientovi: objednávky v e-shope, pokladňa, platby; ak
  objednávky idú, je to meranie. PREVERIŤ pri Ads bez nákupu a GA4 s nákupmi:
  Ads dobieha do ~3 h, keď trvá aj o 2 h, tag konverzie. Pri pár nákupoch denne skript povie, že
  porovnanie je nerozhodné; vtedy rozhodujú objednávky u klienta.
- **Pri chybe merania kampane nebrzdi podľa ROAS v Ads** (Smart Bidding nevidí predaj, no predaj ide). Po oprave
  zváž vylúčenie dát na okno výpadku (`bidding_events.py`, playbook biddingu, „Vylúčenia dát a sezónne úpravy“).
- **Schválenie:** text alebo promo podklad zamietnutý počas akcie oprav hneď.
- **Pravidlo zastavenia:** pridaj `--discount <zľava>`, skript ukáže ROAS od začiatku akcie oproti bodu zvratu pri zľave,
  po kampaniach aj spolu, a vedľa ROAS bez posledných 3 dní, podľa ktorého sa pravidlo posudzuje.

**Ťahá akcia?** (časť 2 toho istého behu). Spúšťaj popoludní: GA4 má dnešné dáta s oneskorením 3–4 h (o 19:00
približne do 15:00), ranný beh ukáže len noc. Útratu v Ads má skript takmer hneď.
`--last-year OD:DO` = vlaňajšia akcia (deň s rovnakým poradím, z logu klienta alebo `bidding_events.py retro`),
`--items "regex"` = produkty akcie podľa názvu.
- **Verdikt z počtu nákupov** do poslednej celej hodiny oproti 28 dňom pred akciou: ŤAHÁ / SLABŠIE len mimo pásma
  náhody, BEŽNE v ňom, NEROZHODNÉ pod 3 nákupmi bežne do tej hodiny. Tržby sú len opis (jedna drahá objednávka
  vie urobiť veľkú časť dňa). Pri malých objemoch je BEŽNE alebo NEROZHODNÉ častý a plnohodnotný výsledok.
- **ŤAHÁ:** kampaň, ktorá pri dnešnom tempe minie rozpočet pred večerom a nemá upozornenie na CPC, je kandidát na
  +10–20 % rozpočtu (návrh na schválenie). Ku koncu akcie pridávaj menej (nižšie, „Neskoro v týždni menej pridávať“).
- **SLABŠIE:** najprv časť 1 (meria sa nákup?). Potom podiel Google Ads: klesli len nákupy z google / cpc → kampane
  (minutý rozpočet, CPC, schválenie); klesli všetky zdroje → akcia, web alebo pokladňa, nie reklama.
- **BEŽNE / NEROZHODNÉ:** po hodinách nič nemeň.
- **Upozornenie na CPC** dáva skript oproti minulému týždňu a priemeru 28 dní (CPC aspoň +20 % pri klikoch
  nanajvýš +5 %), nie oproti vlaňajšku: CPC medziročne rastie aj bez akcie. Vlaňajšok je v tabuľke na porovnanie
  objemu.
- **Tržby GA4 z google / cpc na 1 € útraty** sú skorý smer, nie ROAS v Ads (posledný klik, deň nákupu).
- Odhad za deň stojí na bežnom priebehu dňa (alebo vlaňajšom dni akcie od 10 nákupov); deň akcie môže mať inú
  špičku, ber ho orientačne. Iná akcia v 28 dňoch pred touto (BF pred vianočným výpredajom) zvýši „bežne“.

Postup a kontroly v `references/operations-tactics.md`, „Počas Black Friday / Cyber Monday“. Navyše:
- **Malé kroky:** zmena rozpočtu alebo úpravy o 10–20 bodov, potom čítať výsledok; tú istú sezónnu úpravu meniť
  najviac 1–2-krát, inak radšej novú. Úprava násobí ponuku, nie CPC: keď nezaberá, skontroluj najprv rozpočet
  (minul sa?) a strop CPC.
- **Kliky a CPC oproti rovnakému dňu vlani:** CPC rastie a kliky nie = ďalšie peniaze už len zdražujú.
- **Neskoro v týždni menej pridávať:** ku koncu akcie kupujú aj ľudia, ktorí by kúpili bez reklamy. Piatok tlač
  len na +50–70 %, nie dvojnásobok; pri malých objemoch rozhoduj po dňoch, nie po hodinách.
- Sobotu nezačínaj s piatkovou úpravou; nastav ju večer predtým.
- Cyber Monday je v Európe bežný silnejší deň, nie druhý Black Friday.

## 4. Deň po akcii

`python3 scripts/promo_readiness.py --client <klient> --event OD:DO --phase po`

- Rozpočty späť na bežnú alebo vianočnú úroveň (skript ukáže zmeny z archívu, pred → teraz).
- Strop CPC späť, ak sa na akciu dvíhal.
- Promo podklady a texty akcie vypnúť, overiť, že vianočné texty bežia. Samostatnú akčnú kampaň (Demand Gen alebo
  iná dočasná) pozastaviť.
- Sezónna úprava, ktorá beží aj po akcii, sa ukáže v skripte.
- **Cieľ z okna s akciou nemeň** (ani nahor, keď ho akcia prekonala): výpredaj nie je podklad pre cieľ
  (`bidding-strategy-selector-skill.md`). Pokles ROAS o 10–15 % v týždni po akcii je bežný.
- Úprava nadol po akcii len podľa retrospektívy (krok 1); keď ju podporí, stupňovane −20 % na 2–3 dni, −10 % na 2–3
  dni, potom nič.

## 5. Po dozretí konverzií

`bidding_events.py retro` na práve skončenú akciu, zistenia do `clients/<klient>/log.md` (podklad na ďalší rok):
presun predaja z nábehu do akcie oproti bežnému, CPC oproti miere v akcii, správanie po akcii (prestrelenie, útlm),
rast klikov. K tomu **aká akcia bola**: výška zľavy, produkty alebo kategórie v akcii a ktoré kampane ich niesli,
dĺžka, čo robila konkurencia. Bez toho sa o rok nedá posúdiť, či čísla platia (krok 1, porovnateľnosť).
`promo_readiness.py --phase po` to pripomenie.

**Promotion mode alebo Exploration: zabralo to?**
- Úspech = ROAS ostal ziskový a objem stúpol **oproti kontrole** (kampane alebo krajina bez Promotion mode, krok 2),
  nie oproti týždňu pred akciou; ten rozdiel je akcia sama. Kampane s Promotion mode a kontrolné porovnaj za okno
  akcie a rovnako dlhé okno pred ňou; Promotion mode v archíve zmien nie je, do `change_impact.py` ho zadaj cez
  `--change "YYYY-MM-DD:<kampaň>:Promotion mode tolerancia 10 %"`.
- **Či zabrala tolerancia:** v rozhraní kampaň → Prehľad → report stratégie ponúk → „Traffic diversity“, metrika
  jedinečné kategórie dopytov s klikmi. Po zapnutí má čiara stúpnuť (kampaň vstúpila do aukcií, kde predtým
  nebola); plochá čiara = tolerancia nič nespravila a výsledok je z akcie alebo rozpočtu. Kategórie s konverziami
  majú pri malých objemoch málo dát. API tento report nemá, výsledok zapíš do logu klienta.

**Zľavnené produkty oproti ostatným:** `python3 scripts/price_impact.py --client <klient> --from <začiatok> --to <koniec + 10 dní>`
(potrebuje históriu cien). Ukáže, či zľavnené produkty predali viac než tie bez zľavy; akcia na celý sortiment porovnanie nemá
a skript to povie.

## Čo postup zámerne nerobí (hoci sa to často odporúča)

- **Vylúčenie dát štvrtok – pondelok po BF:** vylúčenie je na chyby merania, na akciu slúži sezónna úprava.
- **Zvýšenie cieľa po akcii, keď ho výsledok prekonal o 20 %:** okno s výpredajom nie je podklad pre cieľ.
- **Zníženie ponúk po akcii ako štandard** (odporúčania −40 → −10 %, −20 → −10 % s vylúčením dát, −20 % na
  1–2 dni): len keď ho potvrdí retrospektíva, vylúčenie dát nie.
- **Rozpočty na minimum 24–48 h po akcii:** po BF ide rovno predvianočná sezóna (miera
  konverzie býva po BF vyššia než pred ním). Rozpočty sa po akcii vracajú na bežnú alebo vianočnú úroveň (krok 4).
- **Hodinové kroky a priebežný MER počas dňa:** pri malých objemoch je hodina šum a tržby e-shopu naživo nástroj nevidí.
- **2–4 zdieľané rozpočty:** zmena štruktúry v Q4.

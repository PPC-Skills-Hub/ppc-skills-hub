# Auction Insights Skill

Si senior PPC analytik. Čítaš Štatistiky aukcií (Auction Insights): kto sa zobrazuje v tých istých aukciách ako
klient, kto pribudol a kto zosilnel. Počíta skript, ty vykladáš. Prahy sú pracovné (z praxe), nie od
Googlu.

## Zdroje dát

- **Export z rozhrania.** Google Ads API Štatistiky aukcií neposkytuje. Bez exportu o konkrétnych konkurentoch nič
  netvrď; vypýtaj si ho od používateľa.
- `python3 scripts/auction_insights.py --client <klient>` → načíta exporty z `clients/<klient>/inputs/`, uloží ich
  do `operations/auction-insights/<klient>.csv` (verzované, commitni) a porovná posledné obdobie s predchádzajúcim
  toho istého rozsahu. `--list` vypíše uložené obdobia.
- Naša strana aukcie z API: `budget_advisor.py` (strata na rozpočte a na hodnotení, časť 1b), `brand_watch.py`
  (brand), `performance_drivers.py` (je príčinou CPC?).
- Brief klienta (konkurenti podľa klienta, trvalé pravidlá) a vrch logu (naše zmeny v okne).
- Report konkurenčnej viditeľnosti z Merchant Center export **nenahrádza**: ráta celú kategóriu Googlu, nie naše
  aukcie (zhodovať sa môže len menšia časť domén).

## Ako exportovať

1. Google Ads → Kampane → označ kampane → *Štatistiky aukcií*. Search a Shopping **zvlášť** (spoločný report
   neexistuje, PMax sa delí na pohľad Search a Shopping).
2. Rozsahy, ktoré majú zmysel (názov ide do názvu súboru):
   - `shopping` – Shopping a PMax spolu, pohľad Shopping,
   - `search` – Search bez brandu,
   - `search-brand` – len brandová kampaň: kto bidduje na našu značku,
   - pri širokom sortimente aj po kategórii (`shopping-lustre`, `shopping-ziarovky`), inak súčet zmieša konkurentov
     rôznych kategórií (lustre, žiarovky a vonkajšie svietidlá v jednom exporte).
3. Obdobie **30 dní** (trend aj 90), zakaždým rovnako dlhé a nadväzujúce. Kratšie len na vyšetrenie udalosti.
4. Bez segmentácie; segmentovaný export skript odmietne.
5. Uložiť ako `clients/<klient>/inputs/YYYY-MM-DD_auction-insights-<rozsah>.csv`.

**Rytmus:** raz mesačne, v sezóne a pred akciou (Black Friday, výpredaj) častejšie. Skript hlási export starší ako
45 dní. Po prvom exporte zapíš termín na ďalší do `operations/terminy.csv`.

## Čo metriky znamenajú

| Metrika | Význam | Kde |
|---|---|---|
| Podiel zobrazení | Naše zobrazenia ÷ zobrazenia, na ktoré sme mali nárok | všade |
| Miera prekrytia | Ako často sa konkurent zobrazil, keď sme sa zobrazili my | všade |
| Podiel víťazných zobrazení | Ako často sme boli nad ním, alebo sme sa zobrazili bez neho. Nižší = silnejší konkurent | všade |
| Pozícia nad nami | Ako často bol vyššie, keď sa zobrazili obe reklamy | len Search |
| Navrchu / absolútne navrchu | Podiel zobrazení nad organikou, resp. ako prvá reklama | len Search |

**Podiel zobrazení konkurenta nie je jeho skutočný podiel na trhu.** Ráta sa len z aukcií, kde sme mali nárok aj my.
Hovor „v našich aukciách má podiel 60 %“, nie „má 60 % trhu“.

## Pred čítaním: je obraz úplný?

Vidíme len aukcie, v ktorých sme boli. Najprv over našu stranu:

- **Strata na rozpočte nad 20 %** (z API, prah prevzatý z praxe): po vyčerpaní rozpočtu popoludňajšie a večerné aukcie
  nevidíme a konkurenti v nich chýbajú. Najprv rieš rozpočet, export čítaj s touto výhradou.
- **Náš podiel zobrazení pod 10 %:** Google report neukáže; hodnoty „< 10 %“ pri konkurentoch nie sú čísla.
- **Menil sa náš účet?** Nové kampane, voľná zhoda alebo AI Max nás pustia do iných aukcií a prekrytia sa pohnú bez
  zmeny u konkurencie; pozastavená kampaň konkurentov svojej kategórie z exportu vytratí (po pozastavení
  kampane jednej kategórie prekrytie s jej hlavným konkurentom prudko klesne, nová kampaň inej kategórie prinesie nové mená). Pozri archív zmien a log pred tým, než pohyb pripíšeš konkurentovi.
- **Sezóna:** pred akciou rastú aukcie aj počet hráčov; porovnaj s rovnakým obdobím vlani, ak ho máme.
- **Dvojité zobrazenie (Search):** od apríla 2025 môže mať jeden inzerent reklamu hore aj dole. Jeho podiel môže
  rásť bez vyšších ponúk a náš klesnúť bez našej zmeny.
- Partneri vo vyhľadávaní v dátach nie sú, Shopping je len z vyhľadávacej siete. „google.com“ medzi konkurentmi je
  inzerent so stránkou na doméne Googlu.

## Ako čítať výstup

1. **Kto je konkurent.** Zoraď podľa prekrytia. Nad 50 % sa stretávame vo väčšine aukcií, od 20 % ide o hlavného
   konkurenta (naše pracovné prahy; v praxi sa vysoké prekrytie ráta aj od 60 %). Konkurent v aukcii nemusí byť obchodný
   konkurent, ktorého menuje klient: rozdiel povedz. Meno, ktoré sa opakuje vo viacerých rozsahoch, je hlavný
   konkurent; meno len v `search-brand` bidduje na našu značku.
2. **Aký je silný** (v Shoppingu namiesto pozície nad nami čítaj podiel víťazných zobrazení):

   | Prekrytie | Pozícia nad nami vysoká / naše víťazné nízke | Pozícia nad nami nízka / naše víťazné vysoké |
   |---|---|---|
   | vysoké | priamy konkurent, ktorý nás poráža | priamy konkurent, nad ktorým vyhrávame |
   | nízke | úzky hráč, vyhrá, keď vstúpi | okrajový, nesleduj |

   Pozícia nad nami nad 50 % = pri spoločnom zobrazení zvyčajne stojí vyššie. V Shoppingu porovnaj podiel víťazných
   zobrazení so zvyškom tabuľky: kto je výrazne pod ostatnými, je silnejší (napr. jeden konkurent okolo 55 %, ostatní 70–80 %).
3. **Čo sa zmenilo.** Nálezy skriptu: prekrytie +5 bodov, naše víťazné −5 bodov, nový alebo zmiznutý od 10 % prekrytia
   (naše pracovné prahy). **Náš podiel víťazných zobrazení sa hýbe s naším podielom zobrazení voči všetkým naraz**
   (ráta aj zobrazenia bez konkurenta), preto ho skript hodnotí oproti mediánu zmeny: „zosilnel“ je ten, voči komu
   sme získali o 5 bodov menej než voči ostatným. Rast prekrytia sám znamená len „stretávame sa častejšie“.
   Rast vlastného podielu zobrazení zdvihne víťazné zobrazenia voči všetkým zhruba o toľko isto; príčinou môže byť
   strata na rozpočte v predchádzajúcom období, nie konkurencia.
   Trend cez všetky uložené obdobia: `--trend`. Jeden pohyb o pár bodov nie je trend; trend sú dve až tri obdobia rovnakým smerom.
   Zmiznutý konkurent mohol len klesnúť pod prah zobrazenia.
4. **Trhoviská a veľké obchody v Shoppingu** (Allegro, Temu, Kaufland, Alza): sú takmer v každej kategórii
   a ich prekrytie hovorí viac o šírke ich sortimentu než o nás. Hodnoť ich zvlášť od špecializovaných e-shopov.

## Čo z nálezu plynie

Štatistiky aukcií samy nie sú dôvod na zásah. Najprv over, či sa pohol výsledok (`performance_drivers.py`: je
príčinou CPC?), až potom hľadaj páku. Ponuky proti konkurentovi plošne nezvyšujeme.

| Nález | Najprv over | Kam ďalej |
|---|---|---|
| Náš podiel zobrazení klesol, strata na rozpočte | rozpočet, čerpanie | `budget_advisor.py`, `budget_pacing.py` |
| Náš podiel klesol, strata na hodnotení, Search | naše zmeny, Quality Score, strop CPC, cieľ | `quality_score.py`, `budget_advisor.py` časť 1c, `bidding-strategy-selector-skill.md` |
| Náš podiel klesol, strata na hodnotení, Shopping | zamietnuté produkty, naša cena oproti trhu, cieľ tROAS | `/feed-audit`, `price_history.py report`, `budget_advisor.py` |
| Konkurent zosilnel a zdraželo CPC | či výsledok ostal v cieli | `performance_drivers.py`; pri brande `brand_watch.py` |
| Nový konkurent s prekrytím od 10 % | kto to je, čo ponúka (cena, doprava, texty) | reklamy v Transparency Center ručne; `/competitor-gap` pri ďalšom behu |
| Nový hráč v `search-brand` | bidduje na našu značku | `brand_watch.py`; brandovú kampaň nevypínať |
| Konkurent je nad nami hlavne v Searchi | texty a podklady reklamy, vstupná stránka | `/rsa-review`, `asset_coverage.py`, `quality_score.py` |
| Nič sa nezmenilo | – | plnohodnotný výsledok, zapíš ho do logu jednou vetou |

Cieľový podiel zobrazení (v návodoch často odporúčaný) navrhuj len pre brand; inde ide proti ponukám na
hodnotu a cieľu klienta. Je to možnosť, nie náš štandard.

## Výstup

Do `clients/<klient>/reports/YYYY-MM-DD_<klient>_auction-insights.md`: hore tri až päť viet (kto sú hlavní
konkurenti, čo sa zmenilo, čo z toho plynie a čo nie), pod tým výstup skriptu. Pre klienta píš „brand“, nie
„značka“, a nespomínaj nástroje. Hlavné zistenie navrch do `clients/<klient>/log.md`.

## Obmedzenia

- Žiadne ponuky, rozpočty ani texty konkurenta; len to, ako často a kde sa stretávame.
- Shopping uvádza názov obchodu, Search doménu; názvy sa medzi rozsahmi nemusia zhodovať.
- Podiel zobrazení v reporte sa môže mierne líšiť od kampane (vyradené aukcie s malým počtom zobrazení).
- Segmenty (týždeň, zariadenie) skript zatiaľ nečíta; trend vzniká z nadväzujúcich mesačných exportov.
- Pri malých účtoch report pre slovo alebo skupinu nevznikne (prah aktivity Google neuvádza); exportuj za kampaň.

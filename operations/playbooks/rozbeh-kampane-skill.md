# Plán rozbehu novej kampane

**Kedy:** posledný krok návrhu kampane (po namingu), z routera `google-ads-campaign-planner` aj z každého kampaňového
skillu. Ďalej pri spustení kampane, ktorú navrhol niekto iný, a pri nástupe na nový účet bez histórie (základ účtu pred
prvou kampaňou: `novy-ucet-skill.md`). Na prevzatý
účet s históriou platí `ppc-audit-skill.md`, krok 0b „Prevzatý účet“; plán rozbehu tam dostanú len nové kampane.

**Prečo:** kampaňové skilly končia návrhom a bežná prevádzka (weekly check, `budget_advisor.py`) predpokladá
kampaň s dátami. Medzi tým chýbalo, čo skontrolovať v ktorý deň po spustení a kedy kampaň prejde z fázy zberu dát
na cieľ. Bez toho sa robí jedna z dvoch chýb: nič sa nedeje a „Smart Bidding to vyrieši“, alebo sa robia veľké
zmeny bez dát.

## Princípy

- **Brány podľa dát, s náhradným dátumom.** Kampaň ide ďalej, keď to hovoria dáta, nie kalendár. Keď dáta neprídu,
  náhradný dátum vynúti vyhodnotenie (čo chýba a čo s tým), nie posun ďalej.
- **Po kampaniach, nie za účet.** Brand môže byť dávno stabilný, kým nová generická kampaň zbiera dáta.
- **Každá brána je termín** v `operations/terminy.csv`. Weekly check (krok 0b) a denná kontrola ich ukážu samy.
- **Brána nič nemení sama.** Zmenu v účte navrhuje Claude a schvaľuje používateľ, ako vždy.
- Prahy sú naše: `operations/frameworks/core-ppc-reasoning.md` (časť 4) a `operations/playbooks/bidding-strategy-selector-skill.md`.
  Pevné prahy klikov („50 klikov bez konverzie = pozastaviť“) nepoužívaj, prah závisí od miery konverzie (3 / CVR).

## Brány

Deň 0 = deň spustenia kampane.

| Brána | Podmienka z dát | Náhradný dátum | Čo skontrolovať | Nástroj |
|---|---|---|---|---|
| **B0 Pred spustením** | – | – | brief: sekcia `Účet a prístupy` bez nevybavených bodov (vlastník účtu, platby, prístup, pri e-shope Merchant Center prepojený) a cieľ so zdrojom alebo riadok v `Otvorené otázky na klienta` s tým, čo platí dovtedy (skill `client-brief`, sekcie 1 a 1c); `launch_check.py` bez ❌ (pri Search); cieľový vek z briefu nastavený (Demand Gen v publiku a „nerozširovať demografiu“, Display a video vylúčením); pri Demand Gen každé video aspoň 5 sekúnd (pod 10 sekúnd nebeží v in-streame) a na YouTube verejné alebo neuvedené; Consent Mode v2 a Enhanced Conversions; pri telefóne v reklame alebo na webe hovory merané ako hovor s minimálnou dĺžkou, nie len klik na číslo, alebo v briefe dôvod, prečo to u klienta nejde, a náhrada (`account_diagnostics.py`, kontrola 8); v cieľoch kampane len nákup alebo dopyt (košík a podobné sekundárne); lokalita „prítomnosť“; siete (Search bez obsahovej siete); pri Search vedomé rozhodnutie o AI Max (v rozhraní je predvolene zapnutý, `/ai-max`); pri Search publiká v pozorovaní (zoznamy návštevníkov z `novy-ucet-skill.md` sekcie 4, bez úprav ponúk); zdieľaný zoznam univerzálnych vylúčení priradený (`negative_conflicts.py --list-coverage`); pri Display, Demand Gen a PMax na SK/CZ zoznam konšpiračných webov z konspiratori.sk na účte alebo pri kampani (`account_diagnostics.py`, kontrola 11); stratégia podľa bidding playbooku, „Štart bez dát“; strop CPC pri Max. kliknutiach alebo ponuka pri Manual CPC z hraničného CPC, pri Manual CPC má ponuku každá skupina (`cpc_bid` v pláne pre `build_verify.py`); rozpočet z briefu (sekcia `Budget`); pri Shoppingu a PMax produkty schválené pre Shopping; pri PMax brand list podľa skillu, rovnaké zoznamy negatív ako ostatné nebrandové kampane (nie prázdne) a všetkých 7 typov automatizácie nastavených výslovne; kampaň v účte zhodná s plánom (`build_verify.py`, nižšie); deň zapnutia nie piatok ani deň pred sviatkom (posúdenie reklám trvá 1–2 dni, reklamy v posudzovaní cez víkend posunú štart) | brief, `launch_check.py`, `build_verify.py`, `merchant_api.py issues`, `budget_pacing.py` |
| **B1 Beží** | zobrazenia a kliky, reklamy schválené | deň 1 (prvý pracovný deň po zapnutí), znova deň 2 | kampaň sa zobrazuje, žiadne zamietnutia reklám ani slov, konverzná akcia zaznamenáva (aj na iných kampaniach účtu), UTM a `{_campaign}` (`utm_setup.py --sync-only --apply`); bez zobrazení vôbec najprv platby a limit rozpočtu účtu (`ACCOUNT_BUDGET` v dennej kontrole), potom stav slov a reklám; Search: slová so stavom „nízka hľadanosť“ a strop CPC oproti ponuke na vrch stránky (nižšie, „Prvý deň Search kampane“); Demand Gen, Display a video: podiel mimo cieľového veku a optimalizované cielenie s „nerozširovať demografiu“ | denná kontrola, `utm_setup.py`, `display_video_review.py` (sekcia 7) |
| **B2 Prvý týždeň** | – | deň 7 | Demand Gen, Display a video: cieľový vek znova (`display_video_review.py`, sekcia 7); dopyty: **len zjavný odpad** (core-ppc-reasoning, pravidlo 3), výkonové rozhodnutia ešte nie; čerpanie rozpočtu; pri Max. kliknutiach či strop a pri Manual CPC či ponuky nebrzdia čerpanie | `ngram_search_terms.py`, `budget_pacing.py`, `budget_advisor.py` (1c) |
| **B3 Dva týždne** | – | deň 14 | dopyty znova (zjavný odpad, kandidáti na kľúčové slová); slová bez zobrazení (nízka hľadanosť); pri Max. kliknutiach podiel útraty na dopytoch bez konverzie a CPC oproti stropu (lacný odpad = najprv negatíva, potom Manual CPC); pri Manual CPC ponuky oproti odhadu prvej stránky a hraničnému CPC; východisko Quality Score zapísať do logu; pri novej PMax brandová kampaň pred a po spustení: `shift_suspects.py --campaign brand --around <deň spustenia>` (zlom klikov, konverzií alebo podielu zobrazení brandu so spustením PMax medzi podozrivými zmenami = PMax berie brand; over brand list a podiel brandu v `pmax_review.py`, časť 1) | `search_structure.py` (časť 5), `quality_score.py`, `shift_suspects.py`, `pmax_review.py` |
| **B4 Prechod na cieľ** | 30 konverzií za 30 dní pre tCPA, 50 pre tROAS, rovnomerne po týždňoch | deň 42 | medzikrok v Searchi a Shoppingu: od 15 konverzií a spoľahlivého merania z Manual CPC alebo Max. kliknutí na Max. konverzie / hodnotu bez cieľa; pri splnení: návrh cieľa (`budget_advisor.py` hlási „PRAH SPLNENÝ“ s návrhom výšky). Search bez AI Max: poznač do logu, že po ustálení cieľa je čas posúdiť `/ai-max`; nie súčasne so zmenou cieľa. Pri náhradnom dátume bez prahu: kampaň ostáva bez cieľa, priorita je objem (zlúčenie, pokrytie slov) a miera konverzie (stránka, ponuka); pod 5 konverziami pozri bod „Málo dát“ nižšie | `budget_advisor.py`, bidding playbook |
| **B5 Prvé hodnotenie prvkov** | slovo alebo dopyt dosiahol 3 / CVR klikov alebo 3× cieľovej ceny bez konverzie | deň 30 | výkonové rozhodnutia o slovách a dopytoch (kliky od spustenia, nie za okno), s 90-dňovou poistkou | `ngram_search_terms.py` („od spustenia“), `/negative-keywords` |
| **B6 Po prechode na cieľ** | čakacia doba po zmene cieľa (50 konverzií, min. 14 dní, pri 100+ konverziách min. 7, najviac 30 dní) | – | vyhodnotenie podľa „Každé odporúčanie zmeny“ v bidding playbooku (kontrola úspechu, pravidlo návratu); prechod na cieľ s inou stratégiou cez `--levers strategia` | `change_impact.py` |
| **B7 Koniec rozbehu** | cieľ plnený 4 týždne po sebe | deň 90 | zápis do logu „rozbeh ukončený“ so stavom (stratégia, plnenie cieľa, čo ostalo otvorené); ďalej bežný rytmus. Rast len cez verdikt ZVÝŠIŤ ROZPOČET alebo plán rastu | `budget_advisor.py` (časť 4, `--growth-to`) |

**Kontrola pripravenosti Search kampane (súčasť B0):** `python3 scripts/launch_check.py --client <klient> --service "…"
--url <cieľová stránka> --budget <denný> --keywords <plánované slová>` dá 10 bodov a verdikt. ❌ (manažérsky účet,
vypnuté automatické označovanie, nič sa nemeria, cieľová stránka 404/5xx) = kampaň nezakladať, návrh sa pripraviť dá.
⚠️ (meranie bez konverzií za 30 dní, dopyty počítané „každá“, prekryv s bežiacimi kampaňami, negatíva blokujú plánované
slová, menej než 4 odkazy či popisky na účte, presmerovaná stránka) = vyriešiť alebo v návrhu povedať prečo nie.
Pred ukázaním návrhu over aj samotný návrh:

| Kontrola | V poriadku, keď |
|---|---|
| Reklamy | každá skupina má RSA s 15 nadpismi a 4 popismi v limite znakov (skill `google-ads-rsa-copywriting`) |
| Slová | každá skupina má 3–20 slov |
| Negatíva | žiadne plánované ani zdieľané negatívum neblokuje plánované slovo (`launch_check.py --keywords`) |
| Prekryv | plánované slovo nebeží v inej kampani, alebo ho kryje krížové negatívum |
| Rozpočet | 5+ klikov denne pri očakávanom CPC, alebo je dôvod v návrhu |
| Nastavenia | lokalita „prítomnosť“, bez partnerov vyhľadávania a obsahovej siete |
| Stránka | cieľová stránka odpovedá, alebo je označená na overenie |
| Tvrdenia | každé [overiť] z textov je vymenované pre používateľa |

**Strom produktov (súčasť B0, PMax s feedom a Standard Shopping):** zapnutá skupina bez stromu nemá určený výber produktov,
strom zložený len z vylúčení nezobrazí nič, hoci kampaň v rozhraní vyzerá v poriadku. Pri zapnutí to vypíše fronta
čakajúcich zmien aj náhľad `ads_write.py` (`scripts/product_tree.py`), pri bežiacej PMax `pmax_review.py`, časť 4.
Či zahrnuté produkty existujú a sú spôsobilé, ukáže `feed_audit.py`.

**Kampaň oproti plánu (súčasť B0):** potvrdenie zápisu hovorí len to, že Google zmenu prijal. Čo sa uložilo, ukáže
spätné čítanie: `scripts/build_verify.py` porovná kampaň s plánom položku po položke (nastavenia, siete, lokality,
AI Max, ciele konverzií, zdieľané zoznamy, skupiny, slová s typom zhody a ponukou, celé texty RSA s pinmi, cieľové URL,
negatíva, assety kampane). Build skript ho volá po každej etape a pred zapnutím (`verify_or_exit(PLAN,
client=run.client)`; nesedí = kampaň ostane `PAUSED`); pri kampani založenej ručne v rozhraní ho spusti s plánom z
návrhu (`--plan plan.json`). Kontroluje len to, čo plán uvádza; v uvedenej časti je chyba aj položka navyše.
Neznámy kľúč v pláne (preklep, napr. `search_parnters`) je nezhoda, nie vynechaná kontrola; poznámku do plánu daj pod
kľúč začínajúci `_`. Reklamy sa párujú podľa nadpisov, cieľovej URL a popisov, na poradí nezáleží. Vzor
plánu z bežiacej kampane: `--dump "<názov>" --customer-id <ID>`.

**Prvý deň Search kampane (súčasť B1):**
- **Žiadne zobrazenia:** platby a limit rozpočtu účtu, potom stav reklám (posudzovanie, zamietnutie) a slov
  (zamietnuté, „nízka hľadanosť“), až potom negatíva, lokality a dopyt.
- **Slová s nízkou hľadanosťou** (`ad_group_criterion.system_serving_status = RARELY_SERVED`) Google nezobrazuje, kým
  hľadanosť nestúpne. Keď majú tento stav všetky slová skupiny, skupina nebeží: pridaj širšie slovo tej istej služby
  (frázová zhoda, menej slov).
- **Ponuka pod vrchom stránky:** odhady ponúk slova (`position_estimates`) Google vypĺňa len pri ručných ponukách. Pri
  Manual CPC preto porovnaj ponuku slova s `first_page_cpc_micros` a `top_of_page_cpc_micros`; pod prvou stránkou ju
  zdvihni, ak to hraničné CPC dovolí.
  Pri Max. kliknutiach a Smart Biddingu sú odhady 0. Pri Max. kliknutiach preto porovnaj
  strop CPC s ponukou na vrch stránky z Keyword Plannera (`search_forecast.py`, stĺpec ponuka low–high): strop pod
  nízkou ponukou = kampaň sa zobrazí málo alebo dole; zdvihni ho, ak to hraničné CPC dovolí, inak zúž kampaň
  (menej slov či služieb, menšia oblasť). Po zvýšení stropu počkaj 24–48 hodín. Od 2. týždňa stav stratégie
  „brzdí strop CPC“ v `budget_advisor.py` (1c).

```sql
-- slová kampane: stav zobrazovania a schválenie (deň 1)
SELECT ad_group.name, ad_group_criterion.keyword.text, ad_group_criterion.keyword.match_type,
       ad_group_criterion.system_serving_status, ad_group_criterion.approval_status
FROM ad_group_criterion
WHERE campaign.name = '...' AND ad_group_criterion.type = 'KEYWORD' AND ad_group_criterion.negative = FALSE
  AND ad_group_criterion.status = 'ENABLED'
```

**AI Max pri zakladaní Search cez API (súčasť B0):** nespoliehaj sa na predvolené. Nastav výslovne podľa návrhu
`ai_max_setting.enable_ai_max` a `asset_automation_settings` (texty, rozšírenie URL) a over spätným čítaním; pri ručnom založení
v rozhraní to isté skontroluj v nastaveniach, lebo tam je AI Max predvolene zapnutý. Rozhodnutie: skill `google-ads-search-campaigns`.

**Kontrola oproti zdrojovej kampani po vytvorení (súčasť B0):** nová kampaň nededí nič a to, čo sa kopíruje,
sa kopíruje aj s chybami. Po vytvorení, ešte pred zapnutím, prečítaj späť a porovnaj s bežiacou kampaňou, ktorá
v účte funguje (pri presune produktov s tou, z ktorej idú):
- **Lokality dvakrát:** cielené aj vylúčené (`campaign_criterion`, typ `LOCATION`, pole `negative`). Vylúčená lokalita
  zdroja nesmie byť v novej kampani cieľom a nesmie pribudnúť región navyše. Kampaň bez jedinej cielenej lokality
  beží na „Všetky krajiny a územia“: je to chyba, pokiaľ to návrh výslovne nechce.
- **Typ cielenia polohy:** „prítomnosť“ (`geo_target_type_setting.positive_geo_target_type = PRESENCE`), aj keď ho
  zdrojová kampaň má inak.
- **Ciele konverzií:** `campaign_conversion_goal` novej kampane oproti zdrojovej. Nová kampaň štartuje s predvolenými
  cieľmi účtu, hoci ostatné majú vlastné; ak sú medzi nimi košík alebo zobrazenie produktu, kampaň optimalizuje na ne.
- **Feed pri Shoppingu a PMax:** rovnaký Merchant Center, krajina predaja a feed label. Kampaň bez feed labelu ťahá
  produkty zo všetkých dátových zdrojov účtu.
Rozdiel, ktorý návrh nechcel, oprav pred zapnutím; chcený rozdiel zapíš do logu klienta.

**Nový účet bez histórie (súčasť B0):** bežiaca kampaň na porovnanie nie je a zdieľané zoznamy ešte neexistujú.
Pred prvou kampaňou prejdi `novy-ucet-skill.md` (meranie so skúškou konverzie, nastavenia účtu, zoznamy, publiká).
Kontrolu oproti zdrojovej kampani nahrádza spätné čítanie oproti schválenému návrhu (tie isté štyri body vyššie)
a kontrolu „meranie zaznamenáva“ skúšobná konverzia. `launch_check.py` spusti aj tak; ⚠️ pri meraní bez konverzií
za 30 dní je na novom účte očakávané.

**Zakladanie cez API (súčasť B0):** kampaň sa vytvorí ako `PAUSED`, potom skupiny (podklady), reklamy, strom
produktov alebo filter skupín podkladov, negatíva, zdieľané zoznamy a `{_campaign}`. Skript potom všetko spätne
prečíta (Search: `build_verify.py` oproti plánu; Shopping a PMax: počty skupín, uzlov stromu, priradené zoznamy)
a až keď sedí, kampaň zapne ako posledný krok. Pozastavená je len kampaň: skupiny, slová a reklamy vznikajú
zapnuté, inak by po zapnutí kampane nebežali. `build_verify.py` preto pozastavenú skupinu, slovo alebo reklamu hlási
ako nezhodu aj vtedy, keď plán stav neuvádza (zámer: `"status": "PAUSED"` skupiny alebo `"allow_paused": true`). Keď kontrola nesedí alebo beh spadne, kampaň ostane vypnutá a skript
povie, čo chýba. Zapnutie je súčasť
schváleného návrhu, netreba ho schvaľovať zvlášť; ak používateľ chce zapnúť sám (napr. k dátumu), skript skončí pred
zapnutím. Deň zapnutia je deň 0 plánu rozbehu.
**Search kampaniam nenastavuj jazyk** (`CampaignCriterion.language`): od 30. 9. 2026 ho API odmietne chybou
`OPERATION_NOT_PERMITTED_FOR_CONTEXT` a beh spadne v polovici. PMax
jazyk prijme (platí pre jeho ostatné kanály).

**PMax a Demand Gen** štartujú Max. konverziami alebo Max. hodnotou bez cieľa a učia sa 2–6 týždňov. **Výnimka: presun produktov s preukázaným objemom.** Nová Shopping alebo PMax kampaň môže dostať tROAS od spustenia, keď preberá produkty z bežiacej kampane, tie isté produkty v nej mali 50+ konverzií za 30 dní a nová kampaň má rovnaké meranie a ciele konverzií (bucketing, migrácia; `product-bucketing-skill.md`, „Stratégia podľa objemu“). Cieľ = dosiahnutý ROAS týchto produktov, nie vyšší, a nie pod bodom zvratu. Pravidlo návratu: ak po 14 dňoch kampaň míňa pod polovicu rozpočtu, cieľ uvoľni alebo prejdi na Max. hodnotu bez cieľa. Výnimku a dátum kontroly zapíš do logu a do `operations/terminy.csv`. Pri takej kampani je B4 splnená dňom spustenia a prvá kontrola je pravidlo návratu na 14. deň. Počas učenia
nezasahuj, kým nejde o skutočnú poruchu (bidding playbook, „Realita obdobia učenia“: viac ako 50 % prepad dlhší
ako 3–5 dní). B2 a B3 pri nich znamenajú dopyty z prehľadu vyhľadávacích tém, kanály a vylúčenie značky
(`pmax_review.py`), nie úpravy podkladov.

**Presun produktov do novej PMax alebo Shopping kampane:**
- **Poradie:** nová kampaň s produktmi → overiť, že sa zobrazuje (schválenie až 48 h, rozbeh 2–3 dni) → až potom
  vylúčiť produkty zo starých kampaní; 12–24 h bežia v oboch. Bez zobrazení po tejto dobe ostávajú staré kampane
  bez zmeny a hľadá sa príčina: zamietnutia, prepojenie Merchant Center, strom. Vylúčenie zo starých je samostatná
  zmena s vlastným náhľadom a záznamom v logu.
- **Prvé 3 dni** sleduj len náklady a zobrazovanie, výsledok ešte nečítaj.
- **Hodnoť celú skupinu produktov, nie novú kampaň.** Nová kampaň môže vyzerať dobre len preto, že prevzala predaje
  starej. Porovnaj náklady a hodnotu skupiny naprieč všetkými kampaňami pred a po presune, rovnako dlhé okná, bez
  prvých ~14 dní učenia a bez posledných dní (oneskorené konverzie, pri e-shope aspoň podľa konverzného okna). Po
  odpočítaní zostáva pod 10 dní: skoro hodnotiť. Okno s akciou (Black Friday) porovnávaj len s podobným obdobím.
- **Návrat:** produkty bez konverzie po prahu B5 (3 / CVR klikov) vráť do pôvodnej kampane. Pri cieli najprv over,
  či ho nedusí (`budget_advisor.py`).

```sql
-- skupina produktov naprieč kampaňami: filter podľa typu produktu alebo vlastného štítku, okná pred a po
SELECT campaign.name, segments.product_type_l1, segments.product_item_id,
       metrics.cost_micros, metrics.clicks, metrics.conversions, metrics.conversions_value
FROM shopping_performance_view
WHERE segments.date BETWEEN 'YYYY-MM-DD' AND 'YYYY-MM-DD'
  AND segments.product_type_l1 = '...' AND metrics.cost_micros > 0
```

**Automatika podkladov v Demand Gen (odporúčanie, nie povinný krok):** pri B1 sa pozri v UI pri každej reklame do
karty Médiá, sekcia Optimalizácia podkladov: adaptívne rozloženia (text cez obrázok), animované obrázky a videá,
ktoré Google poskladá z obrázkov. Predvolene je všetko zapnuté a pri kampani to API nastaviť nevie
(`campaign.asset_automation_settings` pri Demand Gen odmietne). Stav pri každej reklame sa dá prečítať aj zapísať cez API
(`ad_group_ad.ad_group_ad_asset_automation_settings`, vypnutie `OPTED_OUT`; reklamy sa znova na schválenie neposlali); video reklama založená cez API od v26 má
predvolene zapnutý aj text cez video (`OVERLAY_TEXT_ON_VIDEOS`, `references/google-ads-api-updates.md`, v26.2). Vypnúť odporúčame, keď sa chystá test kreatív (porovnanie
vizuálov) alebo keď záleží na tom, ako produkt v reklame vyzerá. Videá generované z obrázkov neodporúča ani skill
`google-ads-demand-gen-campaigns`. Rozhodnutie je na používateľovi, zapíš ho do logu klienta. Po vypnutí
sa reklamy znova na schválenie neposielajú (overené v praxi). Či automatika výkon zlepšuje alebo zhoršuje, nie je
podložené testom, preto to nie je povinný krok.

**Display a Video** bez konverzného cieľa (awareness) majú namiesto B4 a B5 kontrolu umiestnení, frekvencie
a nárastu hľadania značky (skilly `google-ads-gdn-campaigns`, `google-ads-video-campaigns`).

**Kontrola umiestnení a kanálov** pri Display, Video a Demand Gen: `python3 scripts/display_video_review.py
--client <klient>` (playbook `display-video-review-skill.md`). Pri B1 ukáže zamietnuté reklamy, kanály Demand Gen
po skupinách, počty podkladov a vylúčenia, ktoré kampaň chráni; omylom kliknuté umiestnenia vylúč hneď (zjavný odpad),
vylúčenie pre náklady bez konverzie až pri B5. Kampaň v rozbehu skript označí a prah konverzií jej výsledok nezhorší.

## Čo počas rozbehu nerobiť

- Nemeniť stratégiu ani cieľ počas učenia a pred B4; nemeniť rozpočet a cieľ naraz.
- Nevylučovať a nepozastavovať na základe výkonu pred B5. Zjavný odpad ide hneď.
- Voľnú zhodu a AI Max až s konverznými dátami a Smart Biddingom s cieľom alebo Max. konverziami.
- Kampane nereštrukturalizovať pred B4: delenie bez dát rozdrobí aj tak málo konverzií.

## Zastavenie hodín

- **Výpadok merania** (denná kontrola hlási CONV_DROP, log klienta): otvorené termíny rozbehu posuň o dĺžku výpadku
  plus 2 dni a dni výpadku do prahov nepočítaj. Termín sa posúva tak, že starý zrušíš
  (`terminy.py done --id … --cancel --note "posunuté na …, výpadok merania"`) a pridáš nový.
- **Výpadok so známou príčinou:** zváž aj vylúčenie dát (`bidding-strategy-selector-skill.md`, „Vylúčenia dát a
  sezónne úpravy“).
- **Zníženie rozpočtu o viac než polovicu:** B4 posuň; prah 30 / 50 konverzií sa pri menšom rozpočte dosiahne neskôr.
- **Nová kampaň počas rozbehu inej:** má vlastné brány, existujúce nereštartuj.
- **Rozbeh v sezóne** (Black Friday a Vianoce, letný útlm, sezónny sortiment ako klimatizácie alebo vonkajšie svietidlá): prvé týždne
  nie sú bežný stav. Prah B4 nazbieraný v špičke nadhodnotí bežný objem aj mieru konverzie a cieľ z nich by po
  špičke kampaň zaškrtil; v útlme naopak prah príde neskôr. Pri návrhu cieľa preto porovnaj s rovnakým obdobím vlani
  (`performance_drivers.py --vs-end`, ak má účet históriu) alebo so sezónnosťou témy (`keyword_monitor.py report`,
  trend témy), cieľ navrhni z dní mimo špičky alebo s rezervou a B6 vyhodnoť až po jej konci. Náhradné dátumy B4 a B7
  posuň o dĺžku sezóny. Krátke akcie počas rozbehu: `operations/playbooks/akcia-skill.md` a sezónna úprava
  (`bidding-strategy-selector-skill.md`, „Vylúčenia dát a sezónne úpravy“). Klientovi to povedz vopred.

## Málo dát

Kampaň pod 30 konverzií mesačne prah B4 nedosiahne nikdy (malý lead gen účet máva aj len pár konverzií za mesiac). Max. kliknutia
so stropom (pod 500 klikov mesačne) alebo Manual CPC vtedy nie sú zlyhanie, ale štandard. Ak má kampaň pri náhradnom dátume B4 menej ako 5 konverzií:
- žiadne rozhodnutia o cene za konverziu ani o cieli;
- priorita: meranie (funguje, počíta správne?), odpad v dopytoch, miera konverzie stránky a ponuky, pri lead gene
  evidencia dopytov (`/lead-review`) a offline konverzie;
- v logu aj pre klienta to pomenuj otvorene: „kampaň zbiera dáta, o cene za konverziu sa zatiaľ rozhodnúť nedá“.

## Výstup v návrhu kampane

Sekcia **„Plán rozbehu“** v návrhu (`clients/<klient>/campaigns/…`): tabuľka brán pre navrhované kampane s dňami
od spustenia. Pri malom rozpočte uveď odhad, kedy kampaň dosiahne prah B4 (očakávané konverzie mesačne z rozpočtu,
CPC a miery konverzie), a ak nikdy, povedz to. Pridaj vetu pre klienta, čo čakať:

> Prvý týždeň overujeme meranie a zbierame dáta. Dva až šesť týždňov sa kampaň učí a výkon kolíše. O cene za
> konverziu a cieli rozhodujeme, keď kampaň nazbiera aspoň 30 konverzií za mesiac (pri cieli návratnosti 50),
> najneskôr po šiestich týždňoch vyhodnotíme, čo chýba.

## Zápis termínov pri spustení

Termíny zapisuj, až keď je známy skutočný deň spustenia (Claude spustil kampaň cez API, alebo používateľ potvrdil dátum).
Do návrhu patria len dni od spustenia. Text termínu začni „Rozbeh <kampaň>:“. Príklad pre spustenie 2026-11-02:

```bash
python3 scripts/terminy.py add --date 2026-11-03 --client klimaservis --what "Rozbeh s_lead_maxclicks_sk_x: B1 deň 1 – zobrazenia, platby, stav reklám a slov, strop CPC oproti vrchu stránky" --source "clients/klimaservis/log.md 2026-11-02"
python3 scripts/terminy.py add --date 2026-11-04 --client klimaservis --what "Rozbeh s_lead_maxclicks_sk_x: B1 beží, reklamy schválené, konverzie" --source "clients/klimaservis/log.md 2026-11-02"
python3 scripts/terminy.py add --date 2026-11-09 --client klimaservis --what "Rozbeh s_lead_maxclicks_sk_x: B2 zjavný odpad v dopytoch, čerpanie" --how "python3 scripts/budget_pacing.py --client klimaservis --monthly N"
python3 scripts/terminy.py add --date 2026-11-16 --client klimaservis --what "Rozbeh s_lead_maxclicks_sk_x: B3 dopyty, slová bez zobrazení, východisko QS"
python3 scripts/terminy.py add --date 2026-12-02 --client klimaservis --what "Rozbeh s_lead_maxclicks_sk_x: B5 prvé hodnotenie slov a dopytov (od spustenia)"
python3 scripts/terminy.py add --date 2026-12-14 --client klimaservis --what "Rozbeh s_lead_maxclicks_sk_x: B4 prah pre cieľ, inak vyhodnotiť zber dát" --how "python3 scripts/budget_advisor.py --client klimaservis"
python3 scripts/terminy.py add --date 2027-01-31 --client klimaservis --what "Rozbeh s_lead_maxclicks_sk_x: B7 koniec rozbehu, zápis stavu do logu"
```

B6 sa zapisuje až pri prechode na cieľ (dátum zmeny + čakacia doba). Spustenie a zápis termínov poznač do logu klienta.

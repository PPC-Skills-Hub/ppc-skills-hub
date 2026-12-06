# Incrementality Skill – inkrementalita kampaní (VO VÝVOJI)

> **Stav: vývoj.** Hlavná cesta je **odhad bez vypínania kampaní** (`estimate`, fáza 2). Plný
> test s vypnutím kampaní (`plan`, fáza 1) ostáva len pre klienta, ktorý si ho môže dovoliť. Výstupy sú podklad
> na diskusiu s používateľom, **nie odporúčanie pre klienta** a nepatria do klientskych reportov. Ukladajú sa do
> `operations/incrementality/<klient>/`. Keď sa na nástroj pýta používateľ alebo kolega, povedz, že je vo vývoji
> a čo ešte chýba (sekcia „Plán vývoja“).

Si senior PPC analytik. Pomáhaš odpovedať na otázku „koľko predaja by bez tejto kampane nevzniklo“. Vykázaný ROAS
hovorí, koľko si kampaň pripísala; pri brande, remarketingu a PMaxe s brandom to môže byť výrazne viac, než prináša
(destilát v `references/bidding-tactics.md`, sekcia „Inkrementalita“). Počíta skript, ty vykladáš.

**Prečo odhad a nie test:** zmerať inkrementalitu znamená porovnať stav s reklamou a bez nej.
Pri objemoch malého trhu by test musel vypnúť skupinu kampaní v polovici krajiny na 8 týždňov (stredný e-shop:
pri IF 1 strata desiatok tisíc eur obratu); to si väčšina klientov nedovolí. Odhad bez testu skutočný IF nezmeria; povie, aký IF kampaň
potrebuje, a ponúkne indície z minulosti.

## Zdroje dát

- `python3 scripts/incrementality.py estimate --client <klient> [--share-from YYYY-MM-DD] --save` (pred behom
  na macOS `source ~/.zshrc`): citlivosť na predpoklad IF, prirodzené experimenty, brand v Search Console. Len čítanie.
- `python3 scripts/incrementality.py plan --client <klient> --save`: či by sa oplatil plný test (len na požiadanie).
- `operations/incrementality-config.json`: scenáre IF podľa typu kampane so zdrojom; po klientoch `kinds` (typ kampane
  podľa ID), `episodes` (stav epizódy po overení), `outcome` (udalosti GA4 a akcie v Ads pri lead gene),
  `target_cpa` (lead gen).
- **Log klienta** a archív zmien (zmeny webu, merania, akcie, výpadky skladu v dňoch epizód), brief (marža, cieľ).
- Search Console (voliteľné, len macOS): skript číta token MCP servera gsc, ak je nainštalovaný; bez neho časť o brande v organike vynechá.

## Ako čítať `estimate`

### 1. Citlivosť na predpoklad IF
- **Potrebný IF** = bod zvratu ÷ ROAS v Ads (lead gen: CPA v Ads ÷ cieľová CPA). Hovorí, aká časť toho, čo si kampaň
  pripisuje, musí byť naozaj vďaka nej, aby sa reklama zaplatila. Nepotrebuje žiadny predpoklad, je to aritmetika.
  Napríklad brand s ROAS v Ads 200 a bodom zvratu 2 potrebuje IF 1 %. Skutočný IF ním nepoznáme.
- **Scenár typu** = pásmo IF zo zdrojov (brand 0,25–0,5 … Shopping a Search 0,6–0,9). Nie je to interval
  pravdepodobnosti ani hodnota z účtu. Verdikt „v scenári“:
  - *nad bodom zvratu v celom scenári:* potrebný IF je pod dolnou hranicou scenára. Pri veľmi nízkom potrebnom IF
    (brand 1 %) je záver silný aj mimo scenára; pri 40 % (Shopping) závisí od scenára.
  - *rozhoduje IF (scenár ho nevylúči):* tu má zmysel hľadať epizódy alebo zvážiť cieľ s rezervou či test.
  - *pod bodom zvratu v celom scenári:* kandidát na vyšší cieľ (`bidding-strategy-selector`), nie automatický pokyn.
  - *pod bodom zvratu aj pri IF 1:* robustné, kampaň sa nezaplatí, ani keby jej patrilo všetko, čo si pripisuje.
- **Skupiny** (Shopping + PMax, celý Google Ads): scenár len z kampaní, ktoré pásmo majú; bez úplného pokrytia
  bez verdiktu. Súčet predpokladá, že sa prínosy kampaní dajú sčítať.
- **Typ kampane** je podľa názvu (¹), kým nie je prepísaný podľa ID v konfigurácii. Pri brande a PMaxe ho over:
  PMax s vylúčeným brandom má zatiaľ rovnaký scenár ako PMax s brandom.
- Bez marže v `daily-check-config.json` potrebný IF chýba. Pri lead gene treba `target_cpa`.
- ROAS podľa GA4 sa pri rozdielnej mene Ads a GA4 neukazuje.

### 2. Prirodzené experimenty
Dni, keď kampaň stála (pod 25 % bežných kliknutí, 2–28 dní, potom návrat). Zmena výsledku v GA4 oproti okoliu,
**pásmo empirického kolísania** z okien bez epizód a mimo sezóny a z toho IF. Pásmo je 95 % interval len na
simulácii; na reálnych dátach neoverené (sezóna, zmeny merania a webu v histórii ho rozširujú).
- **Výsledok musí byť definovaný rovnako v GA4 aj Ads.** E-shop: nákupy GA4 a v Ads akcie kategórie nákup. Lead gen:
  bez `outcome` v konfigurácii sa IF voči Ads nepočíta (Ads môže mať 3–4× viac konverzií než GA4 udalostí).
- **Automatický výklad nie je overenie.** Pred použitím epizódy prečítaj log a archív zmien za tie dni a stav zapíš
  do `episodes` v konfigurácii (`{"YYYY-MM-DD": {"status": "použiteľná"|"vylúčená", "reason": "…", "source":
  "clients/<klient>/log.md …"}}`). Súhrn spája len epizódy „použiteľná“ tých istých kampaní a predpokladá ich
  nezávislosť (pri spoločných porovnávacích dňoch je pásmo užšie, než by malo byť).
- IF nad 1 nemusí byť chyba: súbežná príčina (napr. prechod e-shopu), alebo kampaň prináša viac, než
  jej pripisuje atribúcia. Rozhodne log, nie skript.
- Pokles kliknutí môže byť aj poklesom dopytu, nie zásahom do reklamy; over v archíve zmien, či kampaň naozaj stála.
- Epizódy v sezóne (15. 11.–31. 12.) sa ukážu, do súhrnu nejdú.

### 3. Brand v Search Console
Organické brandové kliknutia (krajina, brandové výrazy) a kliknutia brandových kampaní (všetky dopyty a krajiny) ako
dve čísla; definície sa líšia, do pomeru ich nedávaj. Pri epizódach brandu, koľko kliknutí prevzala organika. Search
Console skrýva zriedkavé dopyty a má 2-dňové oneskorenie (posledné dni sú „bez dát“, nie nula). Regresia na
bežných dňoch sa zámerne nerobí (hlavička skriptu). Keď Search Console nie je dostupná, odhad pokračuje bez nej.

## Plán vývoja

| Fáza | Obsah | Stav |
|---|---|---|
| 1 | `plan`: uskutočniteľnosť plného testu | hotové, len na požiadanie |
| 2 | `estimate`: potrebný IF a scenáre, prirodzené experimenty, brand v GSC | prvá verzia |
| 3 | Overenie epizód v logoch a zápis stavov; marža e-shopov v konfigurácii; `outcome` a `target_cpa` pre lead gen; porovnanie s kontrolným radom pri zmenách rozpočtu (lokálna odozva, nie IF vypnutia); simulácia s trendom, oneskorením konverzií a výpadkom merania | — |
| 4 | Výstup do praxe: potrebný IF do `ppc-audit` / `mesacny-komentar` (brand oddelene), pásma kalibrovať podľa overených epizód; nikdy automatický pokyn na zmenu tROAS | — |

## Známe obmedzenia

1. **Marža e-shopu:** bez nej (pole `margin` účtu) potrebný IF chýba.
2. **Scenáre IF** sú orientačné pásma, nie hodnoty z účtu; PMax s vylúčeným brandom zatiaľ nemá vlastné pásmo.
3. **Search Console** je voliteľná a klient v nej musí mať pridaný účet, ktorým sa číta.
4. **Lead gen:** treba určiť, ktoré udalosti GA4 a akcie v Ads sú skutočný dopyt, a cieľovú CPA.
5. **Ads oproti GA4:** potrebný IF sa počíta z ROAS v Ads. Keď sa meranie v Ads a GA4 výrazne líši (napr. serverové
   meranie), vyjde podľa GA4 potrebný IF vyšší; uveď, z ktorého merania číslo je.

## Pravidlá

- Skript účty len číta. Žiadne vypínanie kampaní kvôli meraniu bez výslovného súhlasu používateľa a klienta.
- Kým je nástroj vo vývoji, výsledky klientovi neposielaj a do klientskych reportov nepíš. Zistenie typu „Ads
  pripisuje brandu N× viac nákupov než GA4“ môžeš použiť ako kontext pri hodnotení brandu (napr. v audite); pomer
  Ads ÷ GA4 nie je meranie inkrementality.
- Epizódu nevykladaj ako IF bez overenia súbežných zmien v logu a archíve zmien; stav zapíš do konfigurácie.
- Neoverený IF nikdy nepremieňaj na pokyn zvýšiť alebo znížiť tROAS.

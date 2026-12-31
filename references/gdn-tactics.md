# Destilát taktík — gdn

> Tento súbor je destilát pokročilých taktík pre kampane typu `gdn`.
> Skill `google-ads-gdn-campaigns` (resp. príslušný skill) tento súbor načíta, keď treba pokročilé taktiky
> nad rámec základného skillu.
>
> **Poznámka o povahe taktík:** to, čo je nižšie, sú **odporúčania a jedna z možností, nie striktné ani jediné
> správne postupy** — často názory/skúsenosti z väčších trhov než SK/CZ. Ber ich ako vstup do rozhodnutia a vždy
> zváž kontext klienta (viď *Povaha taktík* v `CLAUDE.md`).
>
> Výnimka: sekcia *Koniec samostatných Display kampaní* nižšie **nie je názor** — je to oznámená zmena
> platformy s oficiálnou Google dokumentáciou. Časové termíny sú fakt, taktické odporúčania k nim názor.

## Taktiky

### Nová kampaň: Display alebo Demand Gen?

> Toto je **rozhodovacie pravidlo, nie fakt platformy** — vychádza z termínov migrácie nižšie, ale samotné
> odporúčanie je názor. Pri konkrétnom klientovi ho vždy prever proti jeho kontextu.

**Default: nové kampane stavaj rovno ako Demand Gen.**

Hlavný argument za „ešte spravím Display" je zachovanie histórie cez migračný nástroj — lenže **nová kampaň
žiadnu históriu nemá**, takže na ňu neplatí. Postaviť dnes Display kampaň znamená naplánovať si migráciu, ktorá
je nevratná, resetuje budget, pošle reklamy znovu na schvaľovanie, premenuje kampaň na `#2` a rozbije skripty
viazané na názov. Za nulový prínos. Navyše: naučiť sa Demand Gen na novej kampani, kde nie je čo pokaziť, je
oveľa lacnejšie než sa ho učiť pri migrácii zabehnutej kampane s reálnym spendom.

#### Výnimky — kedy ešte stavať klasické Display

1. **Klient má HTML5 alebo third-party bannery (adserver).** Tvrdý blokátor — v Demand Gen prichádzajú až
   koncom 2026. Stavaj Display a migruj, keď podpora dobehne.
2. **Čistý brandingový nákup na vCPM alebo pay-for-conversions.** Demand Gen tieto stratégie nemá.
3. **Kampaň potrebuje vlastné content suitability exclusions.** V Demand Gen sú vylúčenia len na úrovni účtu —
   kampaň s odlišným režimom vylúčení než zvyšok účtu sa v DG nedá nastaviť.

Mimo týchto troch prípadov nestavaj typ kampane, ktorý má oznámený koniec.

#### Na čo si dať pozor pri novej Demand Gen kampani na SK/CZ objemoch

- **Bidding:** Demand Gen je signal-hungry viac než Display. Pravidlo z `CLAUDE.md` (30 konverzií mesačne
  pre tCPA, 50 pre tROAS) tu platí dvojnásobne. Pri menšom klientovi je možnosť **Maximize clicks** (bez stropu CPC)
  alebo **Target CPC** — Target CPC je zároveň najbližšia náhrada Manual CPC ako brzdy spendu na malých budgetoch.
  Pri konverznej kampani je to odchýlka od nášho štandardu (bidding playbook: Demand Gen štartuje na Max. konverziách
  bez cieľa), zdôvodni ju v návrhu; pri cieli „návštevnosť“ je to bežná voľba.
- **Kreatíva:** Demand Gen odmeňuje video a vertikálne formáty. Ak má klient len statické bannery 300×250,
  kampaň pobeží, ale slabšie než jeho zabehnutý Display — a bude to pripisovať Demand Genu.
  **Komunikuj to vopred, nie post factum.**
- **Channel controls:** pri novej Demand Gen kampani je **GDN defaultne vylúčený** a ad groupy bežia na
  „All Google Channels". Ak má kampaň reálne nahradiť Display, GDN musíš aktívne zapnúť.
- **Konverzie:** over Consent Mode v2 + Enhanced Conversions ešte pred spustením a klientovi vysvetli
  view-through / engaged-view konverzie — inak nepochopí, prečo kampaň „nepredáva" v last-click modeli.

### Koniec samostatných Display kampaní — GDN sa skladá do Demand Gen (2026–2027)

**Podstata:** Google Display Network **nezaniká**. Zaniká **samostatný typ kampane Display**. GDN sa stáva
jedným z inventory kanálov vnútri **Demand Gen** kampaní, popri YouTube, Discover, Gmail a Maps.
Cez *channel controls* sa dá v Demand Gen bežať aj **výhradne na GDN**, ak to dáva zmysel.

**Časová os:**

| Kedy | Čo |
|---|---|
| 26. 5. 2026 | Google oznámil migráciu |
| jún 2026 | Fázový rollout **migračného nástroja** v Google Ads účte |
| ~jan 2027 *(neoficiálne)* | Koniec vytvárania nových samostatných Display kampaní |
| do 2027 | **Automatická migrácia** zvyšných kampaní bez zásahu inzerenta |

> Dátum „január 2027" je neoficiálny; oficiálna Google dokumentácia hovorí len „coming later".
> Ber ho ako orientačný. Zvyšné termíny sú z oficiálnej dokumentácie Googlu.

**Koho sa to týka:** iba kampane typu Display. Migrujú `Enabled` aj `Paused` kampane s nedávnym spendom.
Kampane v stave `Removed` nemigrujú.

#### Migračný nástroj vs. manuálne prebudovanie

| | Migračný nástroj | Manuálne |
|---|---|---|
| História výkonu | prenáša **42 dní** | stráca sa |
| Learning phase | ~1–2 dni | plný cold start |
| Postup | jedno kliknutie | postupne znižovať Display budget + zvyšovať Demand Gen |

**Odporúčanie:** pri kampani s reálnou históriou použi nástroj — 42 dní dát je príliš veľká hodnota na to,
aby sa zahodila. Manuálne prebudovanie má zmysel len tam, kde kampaň aj tak chceš postaviť inak od nuly.

#### Čo mizne (dôležité pre SK/CZ účty)

- **Manual CPC** a **Viewable CPM (vCPM)** — pri malých SK účtoch, kde sa manuálny bidding často používal
  ako brzda na spend, treba nájsť náhradu. Demand Gen pridáva **Target CPC**, ktorý je najbližší ekvivalent.
- **Pay for conversions**
- **Bid adjustments** a **seasonality adjustments**
- **Portfolio bidding** stratégie
- **Audience observation** mód (zostáva len pre demografiu) — koniec „observe najprv, cieľ potom" prístupu
- **Brand Lift a Search Lift** štúdie pre GDN inventory
- **Combined audiences** — treba prerobiť cez Audience builder
- **Similar Audiences** → nahrádzajú ich **Lookalike segmenty**
- **Content suitability exclusions** — presúvajú sa **len na úroveň účtu**

**Podporovaný bidding v Demand Gen:** tCPA, Max conversions, Max conversion value, tROAS, Max clicks, Target CPC.

#### Čo pribúda

- Carousel ads, rozšírené video formáty, **Image-to-Video**, generatívne obrázkové nástroje
- Reporting so segmentáciou podľa **formátu** (In-Feed, Skippable In-Stream, Shorts)
- Placementy naďalej cez report **Where Ads Showed**
- **HTML5 a third-party reklamy:** avizované až na koniec 2026 — ak klient beží na HTML5 bannery,
  toto je blokátor migrácie, počkaj

#### Formáty reklám po migrácii (stav stránky Googlu k 9. 12. 2026)

| Formát | V Demand Gen na GDN |
|---|---|
| Responzívna obsahová reklama | podporovaná |
| Nahrávaný statický banner („Uploaded Display Ad (Static Image Ad)“) | podporovaný |
| Nahrávaný HTML5 banner, reklamy tretích strán | „coming soon“, plánované na koniec 2026 |
| Produktový feed, carousel | podporované |
| GIF | v stĺpci Demand Gen sa neuvádza (v Display áno) |

- Stránka nevymenúva pevné rozmery v pixeloch (300×250, 300×600, 728×90…) ani nehovorí, či sa nahrávané
  bannery prenášajú bez zmeny. Podporu formátu potvrdzuje, prenos konkrétnych rozmerov je **neoverený**.
- Migrované reklamy idú znova na schválenie. Responzívna reklama s vyhlásením (disclaimer) alebo s vlastným
  promo textom sa nezmigruje, kým sa neodstránia; chýbajúce logo nahradí zástupný obrázok.
- Dátumy konca tvorby nových Display kampaní a automatickej migrácie sú na stránke stále len „coming later“.
- **Pre výrobu bannerov:** ťažisko sú pomery strán (1,91:1, 1:1, 4:5, 9:16), ktoré berie PMax aj Demand Gen.
  Nahrávané bannery v pevných rozmeroch sú doplnok pre klienta, ktorý chce kontrolu nad vzhľadom v obsahovej
  sieti; príkaz `/bannery`, kanál `gdn`.

#### Obrázky a formáty bannerov (30. 12. 2026)

- Google pri obrázkoch responzívnych reklám odporúča fotky **bez vloženého loga a textu** a bez umelého pozadia vrátane
  čisto bieleho. Je to odporúčanie, nie zákaz. Bannery so šablónou preto patria najmä medzi nahrávané bannery; v podkladoch
  nech prevažujú čisté fotky.
- **Najprv formát, potom vzhľad:** čo banner hovorí a čím to dokazuje (vlastnosti produktu, zoznam výhod, recenzia, porovnanie,
  ponuka). Formát bez skutočného podkladu nepoužívaj. Prax autorov najmä z Mety, vplyv na výkon v Google Ads neoverený.
- Výroba: `/bannery`, šablóna podľa čísla v `operations/bannery/sablony.html`.

#### Checklist pred migráciou

1. **Audit Display kampaní podľa účelu** — prospecting / remarketing / retencia. Nemiešaj nesúvisiace ciele
   do jednej kampane; Demand Gen je na to citlivejší.
2. **Zinventarizuj learningy** — vylúčené placementy, MFA weby, appky, funkčné publiká. Po migrácii ich
   nastav znovu (content suitability exclusions už len na úrovni účtu).
3. **Skontroluj bidding** — ak kampaň beží na Manual CPC / vCPM / Pay for conversions, priprav náhradu vopred.
4. **Skontroluj automatizácie** — skripty a automatizované pravidlá viazané na názvy Display kampaní sa
   po migrácii rozbijú (názov dostane suffix `#2`).
5. **Rozšír kreatívnu knižnicu** nad rámec statických bannerov — statika aj video vo viacerých pomeroch strán,
   vertikál, štvorec. **Business logo je povinné** (inak Google vytvorí placeholder).
6. **Konsoliduj konverzné akcie** a over Consent Mode v2 + Enhanced Conversions — Demand Gen je
   signal-hungry a na SK objemoch to rozhoduje.

#### Po migrácii

- **Nechaj 2–3 týždne na stabilizáciu**, bez veľkých zmien budgetu a cielenia.
- **Skontroluj všetky nastavenia ručne** — nič nepovažuj za prenesené.
- **Reklamy idú znovu na schvaľovanie** aj keď boli predtým schválené.
- **Budget sa v deň migrácie resetuje** — ranný spend sa nezapočíta (nečakaj čistý denný graf).
- **Nastav nové KPI** — neporovnávaj Demand Gen priamo s legacy Display metrikami. Demand Gen má
  view-through a engaged-view konverzie; klientovi to treba vysvetliť vopred (viď mantinely v `CLAUDE.md`).

#### Kritické upozornenia

- **Migrácia je nevratná.** Zmigrovaná kampaň sa nedá vrátiť späť na Display.
- Kampaň uprostred **Lift study** cez nástroj nemigruj.
- Pri migrovanej kampani je **GDN defaultne opted-in**; pri novej Demand Gen kampani je GDN naopak defaultne
  **vylúčený** a ad groupy bežia na „All Google Channels". Channel controls nastav vždy zámerne.
- **Migrácia nie je fix.** Neopraví creative fatigue, zlé konverzné dáta ani slabú landing page.
  „Unified" ≠ „hands-off".

#### Čísla, ktoré Google uvádza (interné dáta, ber s rezervou)

- **+9,5 % ROI** v priemere pri pridaní GDN do Demand Gen kampaní (Google interné dáta, august 2025).
- Prípadová štúdia Googlu: **-24 % CPA**, **+19 % konverzií**.

Sú to Google interné dáta bez metodológie a z väčších trhov. Neprezentuj ich klientovi ako očakávaný výsledok —
maximálne ako argument, prečo migrácia nemusí znamenať prepad.

### Súvisiace

- Plánovanie a setup Demand Gen kampaní → [demand-gen-tactics.md](demand-gen-tactics.md),
  skill `google-ads-demand-gen-campaigns`
- Voľba bidding stratégie po strate Manual CPC → [bidding-tactics.md](bidding-tactics.md)

### Bidding: koniec „target overperformance" (17. 8. 2026) → [bidding-tactics.md](bidding-tactics.md)

Budget-limited kampane s tCPA/tROAS už neprekonávajú svoj target — doručujú bližšie k nemu. Po migrácii do
Demand Gen sa to týka aj bývalých Display kampaní. Pri návrhu alebo revízii bidding stratégie načítaj
[bidding-tactics.md](bidding-tactics.md) → sekcia *Koniec „target overperformance"*.

### Čistenie umiestnení, ochranné nastavenia a atomická výmena kreatívy

- **Mesačné čistenie umiestnení.** `group_placement_view` / `detail_placement_view`: von idú smetné weby (jedno
  zobrazenie, jeden klik, vysoký náklad) a nekvalitné alebo cudzojazyčné MFA domény (stránky postavené pre reklamu).
  Na Display to inak zožerie podstatnú časť rozpočtu bez akejkoľvek hodnoty.
- **Vylúčenie mobilných appiek a hier na úrovni účtu.** Kategórie `mobileappcategory` + jednotlivé appky cez
  `customer_negative_criterion`. Reklama v appkách generuje záplavu omylom kliknutých bannerov, ktoré stoja peniaze
  a nekonvertujú.
- **Frequency cap** ~5 zobrazení na používateľa týždenne (`campaign.frequency_caps`; Display a Video, Demand Gen limit nemá). Bez stropu ten istý človek
  uvidí reklamu desiatky ráz — plytvanie aj poškodzovanie vnímania značky.
- **Audit remarketingu.** Dve veci naraz: má kampaň priradené správne publikum (`ad_group_criterion`
  USER_LIST/AUDIENCE) a je vypnuté optimalizované cielenie (`ad_group.optimized_targeting_enabled = false`)? Inak sa
  z remarketingu potichu stane akvizícia na studenú návštevnosť.
- **Atomická výmena kreatívy.** Novú reklamu zapni a starú pozastav **v jednom `mutate`**, aby kampaň ani na okamih
  nezostala bez aktívnej kreatívy. Platí pri sezónnej obnove aj pri vyhorení bannerov (RDA až ~15 obrázkov).
- **Brand a remarketingové kampane sa nehodnotia cez ROAS**, ale cez zásah, frekvenciu a asistované konverzie
  (`all_conversions` / view-through). Ich úloha je pripomínať značku, nie doviezť okamžitý predaj.

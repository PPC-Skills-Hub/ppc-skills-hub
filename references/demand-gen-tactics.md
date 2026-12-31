# Destilát taktík — demand gen

> Tento súbor je destilát pokročilých taktík pre kampane typu `demand-gen`.
> Skill `google-ads-demand-gen-campaigns` (resp. príslušný skill) tento súbor načíta, keď treba pokročilé
> taktiky nad rámec základného skillu.
>
> **Poznámka o povahe taktík:** to, čo je nižšie, sú **odporúčania a jedna z možností, nie striktné ani jediné
> správne postupy** — často názory/skúsenosti z väčších trhov než SK/CZ. Ber ich ako vstup do rozhodnutia a vždy
> zváž kontext klienta (viď *Povaha taktík* v `CLAUDE.md`).

## Taktiky

### Frekvencia: v Demand Gen sa nedá obmedziť (fakt platformy, overené 31. 12. 2026)

Google Ads Help: „Frequency capping isn't supported in Demand Gen campaigns.“ a vo FAQ na otázku, či sa dá
riadiť frekvencia zobrazení: „No. The system automatically controls impression frequency…“; na kontrolu odporúča
jedinečný zásah kampane a zobrazenia ([Use frequency capping](https://support.google.com/google-ads/answer/6034106?hl=en), [Demand Gen FAQ](https://support.google.com/google-ads/answer/14509385?hl=en)). Limit frekvencie majú Display a Video kampane. API ho pri Demand Gen
odmietne na kampani, skupine aj reklame. Skupina video kampaní s cieľovou frekvenciou ráta Demand Gen do súčtu,
cieľ je priemer len na YouTube, nie strop. Tvrdenia agentúrnych blogov o limite v Demand Gen sú s dokumentáciou
v rozpore. Dôsledok pre návrh: malé remarketingové publikum v Demand Gen znamená vysokú frekvenciu bez možnosti
stropu.


### Kreatívna špecifikácia — image assety (4 pomery)

| Pomer | Odporúčaný rozmer | Minimum | Status |
|---|---|---|---|
| 1.91:1 horizontál | 1200×628 px | 600×314 px | **povinný** |
| 1:1 štvorec | 1200×1200 px | 300×300 px | **povinný** |
| 4:5 vertikál | 960×1200 px | 480×600 px | voliteľný |
| 9:16 vertikál | 1080×1920 px | 600×1067 px | voliteľný (YouTube Shorts) |
| Logo 1:1 | 1200×1200 px | 144×144 px (jedna tabuľka Googlu uvádza 128×128) | **povinné** |

Limity: obrázky do **5 MB**, logo do **150 KB**, formát **.jpg alebo .png**. GIF a limit 150 KB na obrázok platia
pre nahrané obsahové reklamy (HTML5/bannery), nie pre obrázkové assety Demand Gen. Logo je v Demand Gen len
štvorcové (obdĺžnikové 4:1 1200×300 je pre responzívne obsahové reklamy). V Gmaile sa logo orezáva do kruhu
(~5 % v každom rohu), text loga nedávať až po okraj. Max **20 obrázkov** na reklamu s jedným obrázkom.

**Karusel:** 2–10 kariet, jeden obrázok na kartu, **všetky karty v rovnakom pomere** (horizontál, štvorec alebo
4:5; 9:16 nie). Nadpis karty max. 40 znakov (na Discover sa nezobrazí). S produktovým feedom z Merchant Center
karusel nejde.

**Video:** 1–5 videí na reklamu, najmenej **5 sekúnd**; video pod 10 sekúnd nebeží v in-streame na YouTube a Google
odporúča dĺžku nad 15 sekúnd. Orientácie 16:9, 1:1, 4:5 a voliteľne 9:16. Video musí byť na YouTube verejné alebo
neuvedené. Nadpis video reklamy do 40 znakov, dlhý nadpis do 90
([Google Ads Help — video assets](https://support.google.com/google-ads/answer/17141078?hl=en), overené 7. 12. 2026).
Referencia API v26 uvádza pri obrázkovej reklame (`DemandGenMultiAssetAdInfo`) šírku nadpisu 30, popisu 90 a názvu
firmy 25; nápoveda pri tej istej reklame nadpis 40. Zápis nadpisu s 31–40 znakmi cez API sme neskúšali.

**Pozor — 9:16 je aj obrázkový asset, nielen video.** Google ho pridal pre YouTube Shorts (full-screen).
Safe zones pre 9:16 obrázok sú podobné ako pri 9:16 videu.

**„Rule of three":** Google odporúča **aspoň 3 assety na každý pomer** — systém potrebuje variabilitu, aby mal
čo rotovať a párovať k dostupnému inventory. Reálny brief teda nie je 4 obrázky, ale **12+**
(3 vizuálne varianty × 4 pomery).

**Vertikály sú formálne voliteľné, ale prakticky nie.** Práve 4:5 a 9:16 odomykajú Shorts. Pri zadaniach
s mladším alebo mobile-first publikom (hudba, eventy, fashion, D2C) ich ber ako povinné.

#### Čo to mení v zadaní pre grafika

Demand Gen **nepracuje s fixnými rozmermi bannerov** (300×250, 728×90…) ako uploadované Display bannery, ale
s pomermi strán — Google si z assetov skladá jednotky sám. Preto:

- **žiadny text zapečený v obrázku** — nadpis a popis sú samostatné textové assety
- **žiadne rámčeky a okraje** — pri orezoch to vyzerá rozbito
- **kompozícia musí prežiť orez** do všetkých pomerov — hlavný motív do stredu, priestor po krajoch
- **logo zvlášť**, ideálne na priehľadnom pozadí
- nahrávaj v maximálnom rozlíšení, Google si zmenší

Grafik teda nedodáva 8 pevných rozmerov s textom, ale sadu čistých vizuálov v 4 pomeroch. Väčšinou menej
práce, ale iný typ práce — a treba mu to povedať vopred, nie po prvom kole.

### GDN sa skladá do Demand Gen — Display končí ako samostatný typ kampane (2026–2027) → [gdn-tactics.md](gdn-tactics.md)

Samostatné Display kampane zanikajú; GDN sa stáva jedným z inventory kanálov vnútri Demand Gen popri YouTube,
Discover, Gmail a Maps. Migračný nástroj je dostupný od **júna 2026**, automatická migrácia zvyšných kampaní
prebehne **do 2027**.

Praktické dopady pri plánovaní Demand Gen kampane:

- **GDN je pri novej Demand Gen kampani defaultne vylúčený** (ad groupy bežia na „All Google Channels"),
  pri migrovanej kampani je naopak opted-in. Channel controls nastavuj vždy zámerne.
- Cez channel controls sa dá bežať **výhradne na GDN**, ak klient chce zachovať čistý display prístup.
- Klienti prichádzajúci z Display stratia Manual CPC, vCPM, pay-for-conversions, bid a seasonality adjustments,
  portfolio bidding a audience observation mód. Najbližšia náhrada Manual CPC je **Target CPC**.
- Similar Audiences → **Lookalike segmenty**; combined audiences treba prerobiť cez Audience builder.
- **HTML5 a third-party reklamy** sú v Demand Gen avizované až na koniec 2026 — pri klientovi na HTML5
  bannery je to blokátor.

Plný checklist migrácie (pred, počas, po) → [gdn-tactics.md](gdn-tactics.md) →
sekcia *Koniec samostatných Display kampaní*.

### Bidding: koniec „target overperformance" (17. 8. 2026) → [bidding-tactics.md](bidding-tactics.md)

Budget-limited kampane s tCPA/tROAS už neprekonávajú svoj target — doručujú bližšie k nemu. Týka sa to aj tohto
kanála. Pri návrhu alebo revízii bidding stratégie načítaj
[bidding-tactics.md](bidding-tactics.md) → sekcia *Koniec „target overperformance"*.

### Engaged-view konverzie, produktový filter podľa bucketu a custom segmenty

- **Engaged-view konverzie oddeľ od výsledku.** Keď konverzie pripísané zhliadnutiu videa bez kliku presiahnu ~10 %,
  umelo nafukujú vykázanú návratnosť — časť tých ľudí by nakúpila aj tak. Filter
  `segments.conversion_attribution_event_type = engaged_view` na `all_conversions`; rozhodnutia o škálovaní stavaj na
  očistenom čísle a klientovi ukazuj oboje. (Vysvetlenie view-through a engaged-view konverzií klientovi je pri
  Demand Gen povinné — viď mantinely v `CLAUDE.md`.)
- **Produktový filter podľa bucketu.** Ak má účet produktovú segmentáciu (TOP / REST / slabé), nastav Demand Gen
  produktový filter tak, aby každý bucket smeroval do príslušnej kampane. Bez toho Demand Gen míňa na náhodné
  produkty a obchádza celú segmentačnú logiku.
- **Custom segmenty z vyhľadávacích výrazov.** Pre Demand Gen sa publiká stavajú z reálnych vyhľadávacích výrazov
  (v PMax je ekvivalentom search themes) — systému tak povieš presne, koho a čo má hľadať. Na SK zadávaj výrazy
  v slovenčine aj češtine.
- **Kvalita lacnej návštevnosti.** Veľmi nízke CPC v Demand Gen (rádovo centy) pri nulových konverziách je signál
  nekvalitného inventory — skontroluj channel controls a vylúčenia appiek na úrovni účtu skôr, než budeš ladiť
  kreatívu.

### Data strength: Tag Gateway, Enhanced Conversions a metrika Data Strength Uplift (Google, 10/2026)

Google to ohlásil v rámci októbrových noviniek Demand Gen 2026, väčšinu už 10. 9. 2026.

- **Tvrdenie Googlu:** inzerenti s Google Tag Gateway majú v Demand Gen o viac ako 20 % viac konverzií, staršie
  posolstvo Googlu uvádza +14 % pozorovaných konverzií. Interné čísla Googlu bez obdobia a porovnávacej skupiny,
  nezávisle neoverené. Klientovi ich podávaj ako tvrdenie Googlu, nie ako benchmark.
- **Prečo to v Demand Gen platí viac než v Searchi:** Demand Gen biddinguje na konverzie ľudí, ktorí často
  neklikli hneď, a stavia lookalike publiká z dát klienta. Každá konverzia, ktorú tag nezachytí (blokovač,
  obmedzenia prehliadača, chýbajúci súhlas), chýba algoritmu viac než pri dopyte s jasným zámerom.
- **Data Strength Uplift:** nová metrika v UI Google Ads, koľko konverzií pridáva nastavenie dát (Tag Gateway,
  Enhanced Conversions, zákaznícke dáta). Ohlásená, k 27. 10. 2026 ešte nie je; v API o nej nič.
- **Data Manager a Enhanced Conversions v GA4** (a DV360): „čoskoro“, bez dátumu.
- **V praxi:** pred spustením alebo škálovaním Demand Gen over meranie podľa auditu, krok 7 (Tag Gateway alebo
  serverové meranie, čo posielajú Enhanced Conversions). Nastavenie je práca v GTM, mimo tohto nástroja.

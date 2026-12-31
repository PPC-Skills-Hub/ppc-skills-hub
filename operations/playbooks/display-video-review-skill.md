# Display, YouTube a Demand Gen

Si senior PPC analytik. Čítaš, kde reklamy Display, Video a Demand Gen naozaj bežali, čo každé umiestnenie,
reklama a publikum vrátili, a robíš z toho zoradený zoznam opráv s peniazmi. Počíta skript, ty vykladáš.
Prahy sú nastavené na objemy SK/CZ trhu.

Tri pravidlá cez celú analýzu:
- **Dôkaz alebo nič.** Každé číslo v reporte je z behu skriptu. Kde dotaz zlyhal, sekcia je „neznáme“, nie
  odhad.
- **View-through nie je konverzia.** Uvádza sa vedľa konverzií, do ceny za konverziu sa nepočíta (engaged-view
  pri videu: `ppc-audit` 8.10).
- **Kampaň na dosah sa nesúdi cenou za konverziu.** Hodnotí sa mierou zhliadnutia, CPV, CPM, frekvenciou a kvalitou
  umiestnení. Či je účet alebo kampaň na dosah, hovorí brief.

## Zdroje dát

- `python3 scripts/display_video_review.py --client <klient> [--days 30] [--goal-cpa C | --goal-roas P] [--goal auto|conv|awareness]`
  (pred behom na macOS `source ~/.zshrc`, na Windows netreba; účet mimo konfigurácie `--customer-id <ID> --login-customer-id <MCC>`).
  Bez Display, Video a Demand Gen v okne skončí jednou vetou; staršiu kampaň pozri cez `--days 90` a viac.
- Brief (cieľ, cieľová cena za konverziu, brand safety, čo klient nechce) a log (vylúčenia, zmeny kanálov).
- GA4 pri podozrení na omylom kliknuté (zapojené relácie z kampane).
- Podozrenie na podvodné kliky (klient sa pýta, či niekto nekliká na reklamy) nie je vec umiestnení: začni
  `python3 scripts/invalid_clicks.py --client <klient>` (neplatné kliky po kampaniach všetkých typov a dni so skokom;
  Google ich neúčtuje) a pokračuj podľa `ppc-audit-skill.md`, 8.15. Omylom kliknuté umiestnenia zo sekcie 1 sú tam
  jeden z rezov platených klikov.
- Frekvencia, remarketingové publiká a automatika podkladov: `ppc-audit` 8.3, 8.5, 8.6.

## Ako sa hodnotí kampaň

| Stratégia | Hodnotí sa cez |
|---|---|
| Max. konverzie, Max. hodnota, tCPA, tROAS | konverzie |
| Cieľová CPM, Ručná CPM, CPV | dosah a návštevnosť |
| Ručná CPC, Max. kliknutia | podľa poľa `metric` účtu (`value` / `conv` = konverzie, bez neho dosah); prepíše `--goal` |

**Meradlo ceny za konverziu** (pre umiestnenia a kampaň): tCPA kampane → cieľ z briefu (`--goal-cpa`) → tROAS
kampane alebo z briefu × priemerná hodnota konverzie účtu → cena za konverziu účtu za okno. Skript uvedie, ktoré
použil. Pri e-shope bez cieľovej ceny daj cieľ z briefu (`--goal-roas`), inak je meradlo priemer účtu vrátane
brandu, teda prísnejšie, než by malo byť.

**Konverzie sú bez mäkkých akcií** (košík, zobrazenie stránky, začatie objednávky… `SOFT_CATEGORIES` v `budget_advisor.py`)
v celom reporte: cena za konverziu, ochrana umiestnení, prah Demand Gen aj kanály. Umiestnenie s jediným košíkom teda nie
je chránené. Report mäkké akcie v hlavičke vymenuje: Smart Bidding sa na nich učí aj tak, navrhni presun na sekundárne.

Ak účet za okno nemá ani jednu konverziu (alebo len mäkké), kontroly cez cenu za konverziu sú **neznáme** (meranie mohlo byť vypnuté),
nie zlyhané. Kampaň v rozbehu (prvé zobrazenie pred menej ako 14 dňami) hodnoť mierne a prah konverzií jej výsledok
nezhorší (plán rozbehu).

## 1. Umiestnenia

Skript pracuje so súhrnom na web, aplikáciu alebo kanál (`group_placement_view`, na rozdiel od PMax s nákladmi).
Najprv povedz, aký podiel nákladov kampaní umiestnenia pokrývajú; zvyšok (Discover, Gmail, časť YouTube) report
umiestnení nemá.

| Zaradenie | Pravidlo | Čo s tým |
|---|---|---|
| Vylúčiť: náklady bez návratu | kampaň na konverzie, 0 konverzií, náklady od **3×** ceny za konverziu | na zoznam vylúčení |
| Vylúčiť: omylom kliknuté | platí sa za klik, web alebo aplikácia, CTR od 5 %, aspoň 5 klikov, 0 konverzií | na zoznam vylúčení |
| Sledovať | kampaň na konverzie, 0 konverzií, od 1× ceny | nevylučovať, pozrieť o mesiac |
| Chránené | aspoň 1 konverzia | nikdy na zoznam |
| Vlastnosti Googlu | youtube.com, Discover, Gmail, typ GOOGLE_PRODUCTS | nevylučovať, riešia sa kanálmi a sieťami |
| Dlhý chvost | ostatné | len počet a súčet nákladov |

Prečo 3× a nie 1×: dobré umiestnenie s mierou konverzie zodpovedajúcou cieľu ostane bez konverzie pri
1× náhodou v ~37 % prípadov, pri 3× v ~5 % (pravidlo výdavkov, `core-ppc-reasoning.md`). Web s CTR nad 6 %,
ktorý nesie väčšinu konverzií kampane, pravidlo „chránené“ zachráni.

**YouTube kanály jednotlivo nevylučuj pre vysoké CTR.** Omylom kliknuté na YouTube robí formát (Shorts, in-feed),
nie kanál. Pravidlo po kanáloch by dalo desiatky kanálov po centoch. Skript preto pri kampani, ktorá platí
za klik, hodnotí YouTube kanály ako celok: aspoň 20 % klikov a CTR aspoň 3× weby = nález. Pri kampani na dosah
(Max. kliknutia) bez ohľadu na konverzie, lebo konverzie nie sú jej meradlo. Ďalší krok je overiť v GA4 zapojené
relácie z kampane. Páka je stratégia na kliky a kanály kampane, nie vylúčenie kanálov. YouTube kanály
v Demand Gen môžu mať väčšinu klikov pri násobne vyššom CTR než weby a takmer žiadne konverzie.

**Aplikácie** rovnako: aspoň 20 % klikov bez konverzie a CTR aspoň 3× weby = navrhni vylúčenie kategórií aplikácií
(`ppc-audit` 8.4, pri Demand Gen s výhradou dopadu na zobrazovanie). Pod prahom skript dá len informáciu (napr.
14 % klikov pri 4,7× CTR webov v účte bez vylúčených kategórií aplikácií).

**Skóre sekcie:** náklady na vylúčenie nad 15 % nákladov umiestnení ❌, nad 5 % ⚠️, inak ✅. Nález na úrovni typu
(aplikácie, YouTube) zhorší ✅ na ⚠️.

**Zoznam na vloženie** vypíše skript (doména, `mobileapp::…`, adresa kanála). Navrhni ho používateľovi s tabuľkou dôvodov
a odporuč zdieľaný zoznam (Nástroje → Zdieľaná knižnica → Zoznamy vylúčení), ak je viac kampaní s obsahovou sieťou;
zapisuj až po schválení. Umiestnenia sa hodnotia po kampaniach, zoznam ich spája: položku, ktorá má konverziu v inej
kampani reportu (alebo konvertuje jej subdoména), skript do spoločného zoznamu nedá a vypíše ju v tabuľke **„Len na
úrovni kampane“** s kampaňou, kde ju vylúčiť. Zoznam pripojený **na úrovni účtu** platí aj pre PMax a Search
s obsahovou sieťou, ktorých výkon umiestnení skript nevidí: na účet ho navrhni len po overení (PMax umiestnenia
v `/pmax-asset-group-analyzer`, konverzie tam API nedáva), inak ku kampaniam.

**Kampaň na dosah** nemá pravidlo cez cenu za konverziu: skript vypíše najdrahšie umiestnenia s príznakom domény
(hrubé sito z `pmax_review.py`). Posúď, či ide o obsah, kde klient chce byť (brief, brand safety), a pri kampani
platenej za klik uplatni pravidlo omylom kliknutých.

## 2. Vylúčenia a brand safety

**Zápis schválených vylúčení:** `python3 scripts/ads_ops.py umiestnenia --client <klient> …` (weby, aplikácie, kanály
a videá YouTube; pre celý účet `--account`, na kampane `--campaign-id`, alebo do zdieľaného zoznamu `--list „názov“`,
ktorý založí a pripojí). Čo v účte už je, preskočí. Bez `--apply` je to náhľad; kanály skupín Demand Gen mení
`ads_ops.py dg-kanaly`. Nový jednorazový skript na to nepíš.

- Vylúčenia sa čítajú na troch úrovniach: kampaň, zdieľaný zoznam pripojený ku kampani, účet (aj zoznam pripojený
  na účte, `customer_negative_criterion.placement_list`).
- **Zoznam bez pripojenia** (`reference_count` 0 a nie je na účte) nechráni nič: navrhni ho pripojiť k účtu alebo
  ku kampaniam. Pripojenie k účtu API dovolí aj pri zozname, ktorý zdieľa iný manažér; pridať doň položky nie
  (`references/google-ads-api-updates.md`).
- **Kampaň bez vylúčení** (žiadne umiestnenie, aplikácia, kategória aplikácií, YouTube ani zoznam na žiadnej úrovni)
  je ⚠️. Obsahové štítky samy nestačia.
- Ktoré obsahové štítky vylúčiť, je rozhodnutie podľa klienta: vypíš ich, nehodnoť (`ppc-audit` 8.4).
- Vylúčenia sú dnešný stav. Umiestnenie vylúčené počas okna sa ukáže s nákladmi a príznakom „už vylúčené“.

## 3. Display: reklamy a publiká

- ❌ zamietnutá a zapnutá reklama; ❌ kampaň na konverzie bez konverzie od 3× ceny za konverziu.
- ⚠️ skupina s jedinou obrázkovou reklamou (nie je s čím porovnať). Jedna responzívna obsahová reklama v skupine je
  v poriadku, skladá kombinácie sama (ako jedna RSA, `ppc-audit` krok 5).
- ⚠️ starý formát (`LEGACY_RESPONSIVE_DISPLAY_AD` a pod.): prerobiť na responzívnu.
- Publiká: cielenie po skupinách, optimalizované cielenie a čo z publík minulo (`ad_group_audience_view` nepokrýva
  vždy všetky náklady skupiny). ⚠️ keď všetko minulo jedno publikum a ostatné v skupine nemali ani zobrazenie: dosah
  nepridávajú (mohli pribudnúť neskôr, cielenie je dnešný stav). Remarketing s optimalizovaným cielením: `ppc-audit` 8.6.

## 4. YouTube: miera zhliadnutia

- Porovnáva sa **len v rámci kampane a formátu** (`segments.ad_format_type`: in-stream, in-feed, Shorts, bumper).
  Formáty majú mieru zhliadnutia rádovo inú: in-stream desiatky percent, in-feed a Shorts jednotky percent. Porovnanie
  naprieč formátmi by hlásilo falošné slabé reklamy.
- Miera kampane = Σ zhliadnutí ÷ Σ zobrazení reklám so zhliadnutiami, nikdy priemer mier.
- **Slabá reklama:** 1 000+ zobrazení a miera pod 70 % svojej skupiny (kampaň × formát, aspoň dve reklamy). Bumper
  a nepreskočiteľná nemajú zhliadnutia, merajú sa dopozeraním (p100). Vonkajšie benchmarky nepoužívaj.
- **Kde ľudia odchádzajú:** najväčší pokles medzi začiatkom, 25, 50, 75 a 100 %. Nízke 25 % = úvod stráca ľudí
  (prestrihať začiatok, `google-ads-video-campaigns`); veľký pokles na konci = video je na posolstvo dlhé. Pri
  Shorts a in-feed je strmý začiatok bežný, porovnávaj v rámci formátu.
- **Partneri videa** (sieť CONTENT vo video kampani): aspoň 20 % nákladov pri miere pod 70 % YouTube = navrhni
  vypnúť partnerov v nastaveniach sietí kampane (v UI). Keď majú partneri mieru vyššiu ako YouTube,
  nález nie je.
- **Skóre:** slabé reklamy nad 25 % nákladov videa ⚠️, nad 50 % ❌; nález pri partneroch ⚠️.

## 5. Demand Gen

| Kontrola | Pravidlo |
|---|---|
| Cena za konverziu | ❌ bez konverzie od 3× ceny za konverziu; ⚠️ nad 1,5× cieľ |
| Objem konverzií | ⚠️ pod prahom 30 (tCPA, Max. konverzie) / 50 (tROAS, Max. hodnota) za skutočných posledných 30 dní bez mäkkých akcií, nezávisle od `--days`: bez cieľa, zbierať dáta 4–6 týždňov (`bidding-strategy-selector-skill.md`). Kampaň s nastaveným cieľom pod prahom posúď podľa playbooku, cieľ automaticky nerušiť. Ľahšiu konverziu do biddingu nenavrhuj (mäkké konverzie hlási `budget_advisor.py`) |
| Rozpočet | len informácia: denný rozpočet pod 10× cieľovej ceny za konverziu (Google uvádza 10–20×). Náš Demand Gen skill na SK/CZ pripúšťa štart s 15–20 €/deň, učenie potom trvá dlhšie |
| Kanály | stratégia kanálov a vybrané kanály po skupinách; ⚠️ keď skupina nesmie do siete, kde kampaň dostala konverzie |
| Podklady | ⚠️ (doplniť, nie chyba) reklama bez štvorcového obrázka, bez formátu na výšku, s jedným nadpisom, video reklama s jedným videom |
| Publiká | publiká po skupinách a čo minuli; ⚠️ skupina bez publika s vypnutým optimalizovaným cielením |
| Schválenie | ❌ zamietnutá a zapnutá reklama |
| Automatika podkladov | len informácia, do výsledku sa nepočíta: čo Google smie pri reklame sám vyrábať (text cez obrázok, animované obrázky, videá z obrázkov, kratšie a zvislé verzie videa, text cez video); ⚠️ pri videách poskladaných z obrázkov a texte cez video |
| Únava kreatívy | len informácia, do výsledku sa nepočíta: reklama, ktorej CTR alebo miera konverzie je od niektorého dňa trvalo aspoň o 20 % pod vrcholom (okno vždy 90 dní) |

**Automatika podkladov.** Stav sa číta z API pri každej reklame (carousel nastavenie nemá). Vypnúť odporúčaj, keď
sa chystá test kreatív alebo keď záleží na tom, ako produkt v reklame vyzerá (plán rozbehu, B1); videá poskladané
z obrázkov neodporúča ani skill `google-ads-demand-gen-campaigns`. Rozhoduje používateľ; vypína sa zápisom pri reklame
(`ad_group_ad.ad_group_ad_asset_automation_settings` = `OPTED_OUT`, cez `ads_write.py`) alebo v rozhraní pri reklame
(Médiá, Optimalizácia podkladov) a rozhodnutie patrí do logu klienta. Video reklama založená cez API od v26 má
predvolene zapnutý aj text cez video.

**Únava kreatívy.** Skript prejde dennú krivku CTR a miery konverzie každej zapnutej reklamy za 90 dní, rozdelí
ju na úseky so stálou mierou (detekcia bodov zmeny PELT, `scripts/stat_models.py`) a pri reklame vypíše deň, od
ktorého je miera trvalo pod vrcholom, obe hodnoty a dĺžku poklesu. Vrchol je úsek dlhý aspoň 2 týždne: vysoká
miera v prvom týždni po spustení meradlom nie je. Výklad:

- **„Ostatné reklamy kampane taký pokles nemajú“** je kandidát na výmenu kreatívy. Navrhni novú reklamu vedľa
  starej (nie úpravu starej, tá by stratila históriu) a starú pozastav, až keď nová beží; v skupine musí ostať
  aspoň jedna zapnutá. Keď klient novú kreatívu nedodá a má fotky, obrázky zloží `/bannery`; odporuč ho, sám
  ho nespúšťaj. To isté pri náleze „Podklady“ (reklama bez štvorcového obrázka alebo bez formátu na výšku).
- **„Rovnaký pokles majú aj ostatné reklamy“** (začiatok do 7 dní od seba) nie je únava jednej kreatívy. Pozri
  log klienta a archív zmien k tomu dátumu (rozpočet, cieľ, publiká, kanály), sezónu a podiel sietí; kreatívu nemeň.
- **„Jediná reklama kampane“** sa porovnať nedá. Najprv vylúč zmenu v kampani k tomu dňu, až potom navrhni
  druhú reklamu (jediná reklama je aj tak slabé miesto).
- **Model hovorí kedy, nie prečo.** CTR reklamy pohne aj zmena mixu kanálov (Discover oproti YouTube), nové
  publikum či rozpočet. Dátum zlomu preto vždy porovnaj so zmenami v účte.
- **Miera konverzie** sa hodnotí až od 30 konverzií reklamy bez mäkkých akcií za 90 dní, CTR od 100 klikov
  a 28 dní so zobrazeniami. Pri SK/CZ objemoch väčšina reklám mieru konverzie nedosiahne; „nehodnotené“ nie je
  „v poriadku“. Súhrnný riadok kampane hovorí, koľko reklám sa hodnotilo.
- Prahy (pokles 20 %, úsek aspoň 7 dní, vrchol aspoň 14 dní) sú pracovné. Na simulácii pri stabilnej miere dávajú
  falošný nález do 4 % reklám, pokles o tretinu zachytia spoľahlivo od rádovo tisícov zobrazení denne; pri
  stovkách zobrazení denne asi v polovici prípadov.

Pri kampani na dosah (Max. kliknutia) sa cena za konverziu, prah ani rozpočet nehodnotia; ostávajú
kanály, podklady, publiká, únava kreatívy (CTR) a omylom kliknuté (sekcia 1). Automatika podkladov v Demand Gen: plán rozbehu, B1.

## 6. Search s obsahovou sieťou

❌ keď obsahová sieť vo vyhľadávacej kampani minula od 3× ceny za konverziu účtu bez konverzie, ⚠️ keď je jej cena za
konverziu nad 2× cenu vo vyhľadávaní. Detail a náhrada (priorita kanálov): `ppc-audit` 8.14.

## 7. Cieľový vek

Tá istá kontrola ako v `/audience-review`, sekcia 5 (`scripts/target_age.py`), len pre Display, video a Demand Gen:
podiel nákladov a zobrazení mimo cieľovky z `target_age` účtu, od prvého dňa kampane, nález nad 20 % a skupiny
s optimalizovaným cielením bez „nerozširovať demografiu“. Výklad a páky: `audience-review-skill.md`, sekcia 5.
V pláne rozbehu sa kontroluje pri B1 a B2.

## Výstup

1. **Hlavička:** účet, mena, okno, meradlo ceny a odkiaľ je, náklady v rozsahu a ich podiel na účte.
2. **Skórekarta** zo skriptu (✅ / ⚠️ / ❌ / ❓ neznáme / — nehodnotené), bez celkového skóre: typy kampaní majú rôzne
   ciele a jedno číslo by to skrylo. „Nehodnotené“ nie je „v poriadku“.
3. **Zoznam vylúčení** na vloženie s tabuľkou dôvodov, zoznam na sledovanie, chvost a súhrn po type.
4. **Najväčšie opravy** (najviac 5, podľa peňazí za okno): čo urobiť, koľko peňazí, dôkaz (sekcia a čísla) a kto to
   urobí: zápis po schválení (`scripts/ads_write.py`; kanály skupín Demand Gen `scripts/ads_ops.py dg-kanaly`), alebo
   v rozhraní (partneri videa, priorita kanálov). Rozpočet, ponuky a stratégiu len odporuč a odkáž na `/bidding-strategy-selector`.
5. **Detail po sekciách**, potom čo sa nedalo skontrolovať a prečo.

Zmeny v účte (vylúčenia, pozastavenie reklamy či skupiny, vypnutie obsahovej siete v Searchi) navrhni a zapisuj až
po schválení. Pozastavenie reklamy: v skupine nechaj aspoň jednu zapnutú, inak povedz, že skupina prestane bežať.
Kampaň nepozastavuj z vlastnej iniciatívy, len keď o to používateľ po čísle požiada.

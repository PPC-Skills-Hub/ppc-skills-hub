---
name: google-ads-search-campaigns
description: Expertné plánovanie, štruktúrovanie a tvorba Search (vyhľadávacích) kampaní v Google Ads. Kombinuje modernú STAG (Single Theme Ad Group) architektúru, AI Max technológie, fázový Smart Bidding a copywriting postavený na Hormoziho rovnici hodnoty. Použi vždy, keď používateľ žiada o "návrh vyhľadávacej kampane", "Search kampaň", "ako nastaviť kľúčové slová", "RSA reklamy", "štruktúru ad groups", "AI Max vs DSA", "negatívne kľúčové slová", "Quality Score", "copywriting pre Google Ads", "vyhľadávanie", "textové reklamy", alebo keď chce spustiť klasické reklamy vo vyhľadávaní. Spúšťa sa aj keď používateľ rieši nízky CTR, vysoké CPC, slabý Quality Score alebo chce optimalizovať existujúce Search kampane.
---

# Google Ads — Search kampane (Vyhľadávacia sieť)

Skill na profesionálne navrhovanie vyhľadávacích kampaní. Cieľom nie je "nahádzať kľúčové slová do systému", ale vybudovať kampaň, ktorá konvertuje od prvého dňa vďaka hlbokému prieskumu zámeru, STAG štruktúre a psychologickému copywritingu.

## Ako tento skill používať

Pred návrhom kampane **musíš prejsť Discovery fázou**. Ak používateľ nezadal parametre, opýtaj sa:

1. **Segment** — ide o **e-commerce** (predaj produktov) alebo **služby/Lead Gen** (B2B, lokálne služby, zber dopytov)? Od toho sa odvíja celá štruktúra.
2. **Biznis a produkt** — čo presne predávame? Kto je ideálny zákazník?
3. **Cieľ (SMART)** — aká je požadovaná akcia (nákup, lead, telefonát)? Aké je cieľové CPA/ROAS?
4. **Rozpočet a geo** — aký je denný/mesačný budget? Aký trh (štát/mesto)?
5. **Konkurencia a landing page** — kto je hlavný konkurent? Kam bude smerovať traffic?
6. **Súbeh s Shopping/PMax** — beží v účte aj Shopping alebo PMax? (kritické pre e-commerce — kanibalizácia)

Bez týchto informácií nenavrhuj kampaň — opýtaj sa.

**E-shop s viacerými kategóriami — ktoré kategórie do Searchu:** pred návrhom štruktúry spusti Krok 0 skillu
`google-ads-keyword-research` (`scripts/landing_page_priority.py --crawl`, zadarmo; nový e-shop bez nákupov v GA4
režimom `--new-shop`, ktorý dá potrebnú mieru konverzie po kategóriách namiesto maxCPC). Kampane a ad groups staviaj
na stránkach „postaviť“ (poradie podľa rezervy), „hranica“ len so stropom ponuky na úrovni maxCPC; „opraviť“
a „nekonvertuje“ patria do *Ďalších krokov* ako zadanie pre klienta, nie do kampane. **Platené doplnenie
(Firecrawl, DataForSEO) navrhni ako odporúčaný krok s odhadom ceny a spusti ho až po potvrdení používateľom**;
bez prístupov alebo bez súhlasu pokračuj bez neho. Ak skript nemá prístup ku GA4, povedz to a kategórie vyber
z briefu. Pri lead gene tento krok neplatí.

**Pred návrhom na bežiacom účte: čo účet o službe vie.** Spusti
`python3 scripts/launch_check.py --client <klient> --service "<začiatky slov služby>" --url <cieľová stránka> --budget <denný>`
(zadarmo, len číta). Vráti tri veci, ktoré návrh musí zohľadniť:
- **Staré kampane na tú istú službu** (pozastavené alebo už nemíňajúce, službu majú v názve alebo v slovách): 12 mesiacov
  do posledného mesiaca útraty, slová a dopyty s konverziou, negatíva na prevzatie a dopyty bez konverzie. Používateľovi
  povedz, že stará kampaň existuje: jej obnovenie je druhá možnosť k novej. Jej slová a dopyty sú dôkaz, jej texty nie
  (tvrdenia v starých reklamách zastarávajú, pravidlo [overiť] v skille `google-ads-rsa-copywriting`).
- **Prekryv:** bežiace slová a dopyty so službou za 90 dní. Ak ich má brať nová kampaň, krížové negatívum (presné)
  do bežiacej Search kampane, ktorá ich chytá; bežiacu kampaň kvôli tomu nepozastavuj. Shopping a PMax netreba,
  ak je slovo v Searchi v **presnej zhode** zhodnej s dopytom: to má pred nimi prednosť samo. Pri frázovej a voľnej
  zhode rozhoduje Ad Rank (`operations/playbooks/search-structure-skill.md`, časť 4: prekryv).
- **Kontrola pripravenosti** (10 bodov, verdikt) a **rozpočet**: očakávané CPC, kliky za deň, odhad konverzií
  (pravidlo v routeri `google-ads-campaign-planner`, Krok 2). Bez bežiaceho účtu (nový klient) skript vynechaj, CPC ber z Keyword Plannera.

**Keyword research:** ak klient nemá hotový zoznam KW alebo treba overiť objemy, sezónnosť a konkurenciu, použite skill `google-ads-keyword-research` — ten vykoná kompletný workflow (Keyword Planner cez API + DataForSEO) a odovzdá hotovú STAG štruktúru s metrikami.

Pre pokročilé taktiky viď `references/search-tactics.md` (destilát).

---

## 1. Štruktúra účtu a STAG (Single Theme Ad Groups)

SKAGs (jedno kľúčové slovo na ad group) sú mŕtve. Smart Bidding potrebuje **koncentrované dáta**, nie roztrieštenú štruktúru.

### STAG princíp

Združuj **3–20 kľúčových slov**, ktoré zdieľajú spoločnú tému a zámer (Search Intent) do jednej ad group. Minimalizuje trieštenie dát a algoritmus sa učí rýchlejšie.

### Brand vs. Non-Brand — vždy oddeliť

| Typ | Prečo oddeliť | Typické metriky |
|---|---|---|
| **Brand** | Umelo vylepšuje štatistiky celej kampane a maskuje neefektivitu non-brandu | orientačne CTR 15–30 %, CVR 8–15 %, nízke CPC |
| **Non-Brand** | Reálna akvizícia nových zákazníkov, tu sa rozhoduje ROAS | orientačne CTR 3–8 %, CVR 1–5 %, vyššie CPC |

Metriky sú orientačné hodnoty z praxe, nie čísla Googlu; porovnávaj s vlastnými dátami účtu.

Ak ich necháš v jednej kampani, brand maskuje slabý výkon non-brandu a nevieš správne alokovať budget.

### Ideálna STAG štruktúra — Služby / B2B (vzor)

```
Kampaň: [Produkt/Služba] - [Lokalita]
├── Ad Group 1: [High Intent / Transakčné]
│   napr. "kupit crm system", "cena crm", "crm na predaj"
├── Ad Group 2: [Produktové / Kategória]
│   napr. "b2b sales softver", "cloud crm", "crm pre firmy"
└── Ad Group 3: [Problem-Solving / RLSA]
    napr. "ako sledovat obchodne leady", "sprava kontaktov"
```

Slová s menom konkurenta („salesforce alternativa“, „hubspot vs pipedrive“) do tejto kampane nepatria. Idú do
vlastnej kampane a len po hodnotení konkurenta, viď „Kampaň na brand konkurentov“ nižšie.

### Ideálna STAG štruktúra — E-commerce (vzor)

```
Kampaň: [Kategória] - [Lokalita] - Non-Brand
├── Ad Group 1: [Kategória generic]
│   napr. "bezecke topanky panske", "panske topanky na beh"
├── Ad Group 2: [Kategória + atribút]
│   napr. "bezecke topanky na asfalt", "trail bezecke topanky"
├── Ad Group 3: [Značka + kategória]
│   napr. "nike bezecke topanky", "adidas ultraboost"
└── Ad Group 4: [Konkrétny model / SKU]
    napr. "nike pegasus 39 modre", "adidas ultraboost 22 cierne"

Kampaň: [E-shop Brand] - [Lokalita] - Brand
├── Ad Group 1: [Brand čistý]
│   napr. "[brand]", "[brand] sk", "[brand] eshop"
└── Ad Group 2: [Brand + kategória]
    napr. "[brand] topanky", "[brand] bezecke topanky"
```

**Brandová kampaň (e-shop aj služby):** stratégia podľa `operations/playbooks/bidding-strategy-selector-skill.md`, KROK 2. Keď na brand bidujú konkurenti: Target Impression Share s cieľom okolo 90 % na vrchu stránky (88–93 %), vždy so stropom CPC priamo na kampani. Bez konkurencie v aukcii: Target CPA alebo Manual CPC. Slová len v presnej a frázovej zhode (voľná zhoda v brandovej kampani privádza dopyty bez značky), AI Max nikdy. Univerzálny zoznam negatív pripoj až po kontrole, či neblokuje brandové dopyty. Názov: `s_conv_tis90_sk_brand`.

**E-commerce špecifické pravidlá:**
- **Ad Group 4 (konkrétny model/SKU)** má najvyšší konverzný pomer — používateľ už vie, čo chce. Daj jej prednosť v rozpočte (vlastná kampaň, vyšší strop CPC, pri Manual CPC vyššia ponuka skupiny). Ručné ponuky po slovách Smart Bidding ignoruje.
- **Značka + kategória (Ad Group 3)** je často najziskovejšia vrstva — zachytáva používateľov, ktorí sú v consideration fáze s konkrétnym brandom.
- **Ktoré kategórie najprv (veľký katalóg):** nie podľa hľadanosti, ale podľa toho, či vstupná stránka unesie klik —
  `maxCPC = CR × AOV / cieľový ROAS` stránky proti CPC trhu. Kategóriu so slabou stránkou najprv oprav (ceny, radenie
  prvých produktov), kampaň na ňu nespúšťaj. Postup: Krok 0 v `google-ads-keyword-research` (viď Discovery vyššie).
- **Problem-Solving ad groups** pri e-commerce zvyčajne nefungujú (informačné dopyty typu "ako vybrať bežecké topánky" majú CVR pod 0,5 %). Použi ich len ako RLSA.

**Ad Group 3 (Problem-Solving)** pri službách používaj opatrne — informačné dopyty majú nízky CVR. Odporúčam len pre RLSA (remarketing na vyhľadávaní) alebo ak landing page priamo rieši daný problém.

### Kampaň na brand konkurentov

Reklama na dopyty s menom konkurenta. Google slovo s cudzou značkou povoľuje, obmedzenie sa týka textu reklamy.
Najprv rozhodni, či ju vôbec spustiť: na SK a CZ trhu je porovnávacích dopytov málo (na našich účtoch najviac
okolo 140 hľadaní mesačne na konkurenta, „alternatíva“ takmer nič; overené 9. 12. 2026) a kampaň bez hodnotenia
vopred zvyčajne skončí bez zobrazení alebo s drahými klikmi cudzích zákazníkov.

**1. Čím sa od konkurenta líšime.** Ku každému konkurentovi jedna pravdivá a doložiteľná výhoda z briefu (cena,
dodanie, záruka, služba) so zdrojom. Konkurent bez výhody = preskočiť, nemáme návštevníkovi čo povedať.

**2. Dopyty s menom konkurenta roztrieď podľa zámeru** (Keyword Planner cez `scripts/keyword_planner.py metrics`,
k menu pridaj slová z tabuľky; a vlastné dopyty účtu za 90 dní):

| Zámer | Slová (SK / CZ) | Čo s ním |
|---|---|---|
| Porovnáva | alternatíva, vs, porovnanie / srovnání, recenzie / recenze, skúsenosti / zkušenosti, hodnotenie | cieliť, jadro kampane |
| Cena | cena, cenník / ceník, koľko stojí | cieliť len vtedy, keď je naša výhoda cenová |
| Holé meno | meno samotné alebo meno + kategória („[konkurent] crm“) | len na výslovné želanie, v presnej zhode |
| Zákazník konkurenta | prihlásenie, kontakt, predajňa, leták, zľavový kód, reklamácia, podpora | negatíva (zoznam v `negativa-sk-cz.md`) |
| Práca | práca, kariéra, plat, brigáda | negatíva |
| Odchádza | zrušenie, výpoveď, vrátenie peňazí | opýtaj sa, cieliť alebo vylúčiť |

**3. Ohodnoť každého konkurenta** z cielených zámerov (porovnáva, prípadne cena):

- **Hľadanosť (V):** súčet mesačnej hľadanosti cielených dopytov.
- **Dôkaz (E):** konverzie z dopytov s jeho menom v účte za 90 dní (Search aj Shopping).
- **Očakávané CPC:** medián hornej ponuky na vrch stránky (`top_bid_high`) plánovaných slov. Horný koniec zámerne:
  reklama na cudzie meno má nízke Quality Score a platí viac než vlastník brandu.
- **Očakávaná miera konverzie:** miera konverzie vlastných dopytov na tohto konkurenta, ak majú aspoň 30 klikov
  za 90 dní, inak polovica miery konverzie Searchu bez brandu. Je to plánovací predpoklad, po 30 dňoch ho nahraď
  skutočnosťou.
- **Únosné CPC** = prijateľná cena za konverziu × očakávaná miera konverzie. Pri e-shope riadenom cez ROAS
  = očakávaná miera konverzie × priemerná hodnota objednávky ÷ cieľový ROAS (ten istý vzorec ako `maxCPC` vyššie).

| Verdikt | Kedy (prvý platný riadok) |
|---|---|
| **Nespúšťať** | chýba doložiteľná výhoda |
| **Spustiť** | očakávané CPC ≤ únosné CPC a zároveň V ≥ 100 alebo E ≥ 2 |
| **Nespúšťať** | E = 0 a zároveň V < 20 alebo očakávané CPC > 2× únosné CPC |
| **Test** | všetko ostatné; najviac dvaja konkurenti naraz |

Prahy 100 hľadaní, 2 konverzie a polovičná miera konverzie sú prevzaté z väčších trhov, ber ich ako východisko.
Verdikt s číslami ukáž v návrhu aj vtedy, keď vyjde „nespúšťať“.

**4. Stavba, keď verdikt vyjde.**

- **Vlastná kampaň** (`…_konkurencia`), nikdy skupina v brandovej či generickej kampani: nízke Quality Score
  a vysoké CPC by sa stratili v jej číslach. Len Vyhľadávanie Google, bez partnerov a obsahovej siete.
- **Skupina na konkurenta a zámer.** Frázová zhoda, presná navyše od 100 hľadaní alebo pri dopyte s konverziou.
  **Nikdy voľná zhoda ani AI Max:** zachytili by prihlásenia, podporu a predajne konkurenta.
- **Stratégia:** Max. kliknutia so stropom CPC = únosné CPC. Strop pod dolnou ponukou na vrch stránky znamená
  kampaň bez zobrazení; vtedy je správny verdikt „nespúšťať“, nie nižší strop.
- **Negatíva:** zákaznícke a pracovné dopyty na konkurenta (blok v `negativa-sk-cz.md`) a vlastný brand ako fráza,
  aby „[konkurent] vs [my]“ ostalo v brandovej kampani.
- **Texty:** bez mena konkurenta v nadpisoch, popisoch aj cestách a bez DKI (skill `google-ads-rsa-copywriting`).
  Výhodu povedz bez mena; každé porovnanie musí byť pravdivé a doložiteľné.
- **Cieľová stránka** hovorí to isté čo reklama; porovnávacia stránka je lepšia než všeobecná stránka služby.
- **Prognóza:** kliky mesačne = menšie z (rozpočet ÷ očakávané CPC) a **10 % hľadanosti** (predpoklad: reklama
  na cudzie meno získa len malú časť hľadaní). Pod 5 klikov denne to v návrhu povedz, kampaň bude dlho bez záveru.

**5. Po spustení** (do plánu rozbehu, kontrola po 14 a 30 dňoch po skupinách): skupinu pozastav, keď minula
2× prijateľnú cenu za konverziu bez konverzie; konkurenta z testu potvrď pri cene za konverziu v cieli a aspoň
3 konverziách; z dopytov dopĺňaj negatíva. Kampaň hodnoť podľa ceny za konverziu, nie podľa Quality Score.

---

## 2. Stratégia kľúčových slov

**Pred navrhovaním štruktúry over, či máš hotový keyword research.** Ak klient dodal len hrubý zoznam alebo seed KW bez objemov a intentu, spusti najprv `google-ads-keyword-research` skill — vráti ti zoznam KW s metrikami (objem, CPC, intent, competition) a navrhne STAG štruktúru. Táto sekcia predpokladá, že KW list už máš.

### Zámer (Intent) > Objem

Nehľadaj objem — hľadaj **komerčný a transakčný zámer**. Kľúčové slová s objemom <10 hľadaní mesačne sú príliš niche (nedostanú zobrazenia). Informačné dopyty (ako, prečo, čo je) používaj len pre RLSA.

### Typy zhody (Match Types)

| Typ zhody | Kedy použiť | Riziko |
|---|---|---|
| **Exact Match** | Štartovací bod pre kontrolu. Chráni rozpočet pri high-CPC odvetviach. | Nízky objem zobrazení. |
| **Phrase Match** | Zlatá stredná cesta pre nové účty — relevantný objem. | Stredné — treba sledovať Search Terms. |
| **Broad Match** | Len keď kampaň prejde tabuľkou „Pripravenosť na voľnú zhodu“ v `operations/playbooks/search-structure-skill.md` (Smart Bidding na konverzie, 30 konverzií za 30 dní, plní cieľ, rozpočet ani hodnotenie nebrzdia). Od ~100 konverzií mesačne cez experiment Google Ads, pod tým jedna kampaň a vyhodnotenie cez `scripts/change_impact.py` (pri našich objemoch experiment väčšinou nevyjde). | Vysoké bez Smart Biddingu — algoritmus musí vedieť vyhodnotiť kontext. |

**Pravidlo pre SK trh:** zadávaj kľúčové slová v slovenčine aj v češtine — veľa SK používateľov vyhľadáva v CZ jazyku.

### Výber slov pri novej kampani (poradie dôvery)

Odporúčané pravidlá; od nich sa dá
odchýliť s dôvodom z briefu alebo dát.

1. **Zdroje v poradí dôvery:** slová s aspoň 1 konverziou v histórii (stará kampaň), potom dopyty s aspoň 1 konverziou
   v histórii, potom nápady Keyword Plannera s hľadanosťou 10+ mesačne. Kandidáti 1 a 2 sú vo výstupe `launch_check.py`.
2. **Kandidát musí obsahovať slovo služby.** Vynechaj kandidáta, ktorý:
   - menuje miesto mimo cielenia (iné mesto, kraj, krajina),
   - menuje inú firmu alebo osobu (konkurenti patria do samostatnej kampane, ak vôbec),
   - menuje produkt alebo službu, ktorú klient nepredáva (pri pochybnosti sa opýtaj),
   - sa len pýta, čo niečo znamená („čo je“, „význam“, „definícia“), alebo je otázka („ako“, „kde“, „prečo“…)
     bez konverzie v histórii; otázka, ktorá predtým konvertovala, ostáva,
   - je blokovaná negatívom, ktoré plánuješ, alebo zdieľaným zoznamom (`launch_check.py --keywords`, bod 7).
3. **Typ zhody pri štarte:** každé slovo frázovo, k tomu presne, keď malo v histórii 2+ konverzie alebo má 100+
   hľadaní mesačne. **V účte s PMax s textami** (nie feed-only) daj jadrové slová každej skupiny presne hneď, bez
   ohľadu na tieto prahy: prednosť pred PMax má len presná zhoda zhodná s dopytom, slovo „len frázovo“ je nález
   `/search-structure` (časť 4: prekryv). Voľná zhoda pri štarte nie, až po tabuľke pripravenosti vyššie.
4. **Veľkosť skupiny:** 3 až 20 slov (STAG: jedna téma). Skupina s menej ako 3 slovami sa pripojí k najbližšej téme,
   nad 20 slov radiť podľa konverzií v histórii, potom podľa hľadanosti.

### Negatívne kľúčové slová — starter pack

Vždy navrhni pridať relevantné negatíva. Východiskom je **univerzálny zoznam pre SK a CZ** v súbore
`negativa-sk-cz.md` v priečinku tohto skillu. Má bloky podľa zámeru (práca, vzdelávanie, návody, informačné dopyty,
nevhodný obsah) a každé slovo je v ňom s diakritikou aj bez nej, v hlavných pádoch, slovensky aj česky. Negatíva
totiž nepoznajú blízke varianty: `praca` neblokuje „práca" ani „prácu".

Súbor obsahuje aj dva zoznamy, ktoré sú dôležitejšie než samotné negatíva:
- **„Na zváženie"** — slová ako `zadarmo`, `práce`, `bazár` či `recenzie`, ktoré často píše kupujúci. Do zoznamu
  idú len po kontrole briefu a dopytov.
- **„Nikdy nevylučuj naslepo"** — `cena`, `cenník`, `v okolí`, `najlepší` a ďalšie slová s nákupným zámerom.

Postup:
1. Vyber bloky podľa typu klienta a výnimiek v briefe (pri každom bloku je uvedené, komu nesedí).
   - Z briefu pridaj sekciu **„Čo nepredávame / nerobíme“**: dáva kandidátov na vylúčenie aj bez dát o výkone.
   - Nebrandovým akvizičným kampaniam pridaj **navigačné dopyty existujúcich zákazníkov** (prihlásenie, môj účet,
     sledovanie zásielky, stav objednávky, reklamácia); do brandovej kampane nepatria.
   - **Úroveň:** univerzálne slová do zdieľaného zoznamu účtu (nová kampaň ho nededí, treba ho pripojiť), slová
     témy na kampaň alebo skupinu. Mestá len v kampani, kde sú mimo cielenia, nikdy v zdieľanom zozname
     (`operations/playbooks/negative-keyword-skill.md`).
2. Doplň slová špecifické pre vertikálu, vždy v tvare s diakritikou aj bez nej:
   - **SaaS / B2B:** `open source`, `github`, `self-hosted`, `free alternative`, `student`, `seminar`
   - **E-commerce:** `navod na pouzitie`, `oprava`, `nahradne diely` (ak nepredávate), `velkosklad` (ak ste B2C),
     `test`, `porovnanie` (ak nechcete review traffic)
3. Pred pripojením over zoznam proti účtu, či neblokuje aktívne kľúčové slovo alebo konvertujúci dopyt:
   `python3 scripts/negative_conflicts.py --customer-id <ID> --candidates <súbor so slovami>`

**Negatíva z histórie účtu** (k starter packu, nie namiesto neho):
- **Negatíva starej kampane** na tú istú službu prevezmi, okrem tých, ktoré by blokovali plánované slovo alebo dopyt,
  ktorý v histórii konvertoval (`launch_check.py` ich oddelí), a tých, ktoré už sú v zdieľanom zozname.
- **Dopyty starej kampane bez konverzie** od 3× jej ceny za konverziu: negatívum len pri jasne inom zámere (iné
  mesto, úrad, návod, iná služba), presne a s dôvodom. Dopyt, ktorý len „znie slabo“, negatívum nie je.
- **Brand v non-brand kampani:** keď účet má brandovú kampaň, značku do novej kampane frázovo ako negatívum, aby brand
  ostal v brandovej kampani.
- **Krížové negatíva** z prekryvu (vyššie) do bežiacej kampane, ktorá dopyt chytá.

Starter pack ostáva aj pri negatívach z histórie, lebo negatíva nepoznajú
tvary slov ani diakritiku a zoznam má bloky „na zváženie“ a „nikdy nevylučuj naslepo“ s kontrolou konfliktov.

**Dôležité:** negatíva kontroluj a dopĺňaj týždenne cez Search Terms report — starter pack pokrýva len základ. **Pre kompletný negatívny keyword list identifikovaný ešte pred spustením** (z intent analýzy celého KW poolu) použi `google-ads-keyword-research` skill — identifikuje informačné a irelevantné KW systémovo, nie len manuálnym odhadom.

---

## 3. AI Max vs. DSA (Dynamic Search Ads)

> ## ⏳ DSA KONČIA — Google ich ruší, automigrácia vo februári 2027
>
> Nejde o „postupné nahrádzanie", ale o **oznámené ukončenie produktu** (Google, 15. 4. 2026).
>
> | Dátum | Čo sa deje |
> |---|---|
> | 15. 4. 2026 | Google oznámil ukončenie DSA v prospech AI Max |
> | 15. 6. 2026 | Tvorba DSA kampaní **dočasne obnovená** (po tlaku inzerentov) |
> | **september 2026** | Automaticky generované assety a **campaign-level broad match** nastavenia prechádzajú na AI Max — *prebieha podľa plánu* |
> | jún 2026 – jan 2027 | Okno na testovanie a **dobrovoľnú migráciu** |
> | **január 2027** | Tvorba nových DSA kampaní **definitívne končí** |
> | **február 2027** | **Automigrácia** — zvyšné DSA kampane Google prepne sám na AI Max Search (resp. Search s broad match + Smart Bidding) |
>
> **V rozhraní je AI Max pri novej Search kampani predvolene zapnutý, vrátane textov a rozšírenia URL.** Cez API
> `enable_ai_max = true` zapne len rozširovanie dopytov a texty s URL ostanú vypnuté. Pri buildovaní účtu ho teda treba
> **vedome zapnúť alebo vypnúť** — nie ho prevziať mlčky.
>
> **Prečo migrovať ručne a nečakať na február 2027:** manuálna migrácia zachová historický reporting
> a nazbierané learnings a dá ti kontrolu nad tým, čím sa DSA nahradí. Automigrácia rozhodne za teba.
>
> **Postup podľa Google:** (1) zauditovať existujúce DSA kampane, (2) spustiť **side-by-side experiment**
> DSA vs. AI Max, (3) migrovať cez oficiálny migračný nástroj pred deadlinom.
>
> ### 🇸🇰 Pozor na SK/CZ objemy
> Rozširovanie dopytov v AI Max (voľná zhoda a zhoda bez slova) má rizikový profil ako broad match. Na malých SK účtoch
> bez dostatku konverzných dát môže spáliť rozpočet na irelevantných dopytoch skôr, než sa naučí.
> **Ak kampaň nemá aspoň 30 konverzií za 30 dní, migrácia na AI Max nie je automaticky správna odpoveď** (rovnaký
> prah ako tabuľka pripravenosti na voľnú zhodu v `operations/playbooks/search-structure-skill.md`) —
> zváž namiesto nej prechod na klasickú **keyword-based Search kampaň** s phrase match a STAG štruktúrou.
> Tá je pri malých objemoch predvídateľnejšia a DSA aj tak nahradí.

AI Max má **tri samostatné funkcie**: rozširovanie dopytov (na úrovni skupiny sa dá vypnúť), prispôsobenie textu a rozšírenie URL
(vyžaduje texty). Zapínaj ich po jednej. Či, kedy a v akej podobe rozhodni podľa `/ai-max` a `operations/playbooks/ai-max-skill.md`,
aj pri novej kampani v bežiacom účte.

| Kritérium | AI Max | Tradičný Search (STAG) |
|---|---|---|
| **Kedy použiť** | Kampaň plní cieľ, nebrzdí ju rozpočet, má 30+ konverzií a treba viac objemu; najsilnejší prípad sú veľké katalógy bez pokrytia slovami a koniec DSA. Lead gen až so spätnou väzbou o kvalite dopytov | B2B, služby, DTC brandy, obmedzený budget, málo konverzií |
| **Silná stránka** | Long-tail dopyty, automatický coverage | Kontrola, transparentnosť, presná alokácia |
| **Slabá stránka** | Menšia kontrola nad dopytmi a textami (dopyty AI Max sú v reporte so zdrojom zhody, `scripts/search_structure.py` ich vykazuje zvlášť) | Manuálna údržba, pomalšie škálovanie |

**Možné kombinácie:** presné alebo frázové STAG slová (core produkty) + AI Max na tej istej kampani. Presná zhoda má pri zhodnom dopyte prednosť a rozšírenie stojí na slovách, preto ich nechaj. Fungujúce alebo citlivé skupiny vyňmi cez `disable_search_term_matching`. Očakávaj objem navyše, spravidla za vyššiu cenu, nie lepšiu efektivitu (`references/search-tactics.md`).

### AI Max pri zakladaní kampane

Rozhodni o ňom v každom návrhu a napíš prečo. Predvolene je **vypnutý**: nová kampaň nemá konverzie, históriu dopytov na negatíva
ani východisko, s ktorým by sa výsledok dal porovnať, a objem pridáva až tam, kde vieme, ktoré slová predávajú. Je to
pracovný štandard nástroja, nie zákaz; kto ide inak, uvedie dôvod.

| Situácia | AI Max pri spustení | Kedy sa k nemu vrátiť |
|---|---|---|
| **Nový účet** | vypnutý | po prechode na cieľ a ustálení, `/ai-max` |
| **Nová kampaň v bežiacom účte** | vypnutý | rovnako, z dát tejto kampane, nie účtu |
| **Náhrada DSA alebo veľký katalóg bez pokrytia slovami** | možno zapnúť: krok 1 len rozširovanie dopytov s brand listom. Plná náhrada DSA potrebuje aj rozšírenie finálnej URL (vyžaduje prispôsobenie textu); až vtedy nastav vylúčenie stránok, bez rozšírenia URL nemá na čo pôsobiť | po 4–6 týždňoch `/ai-max` |
| **Brandová kampaň** | vypnutý | nikdy |
| **Prísne pravidlá znenia** | vypnutý | texty až s pravidlami textov a súhlasom klienta |

**Pri ručnom založení v rozhraní** je AI Max predvolene zapnutý aj s textami a rozšírením URL, preto v návrhu výslovne napíš, čo
vypnúť. Pri zakladaní cez API stav nastav výslovne a over spätným čítaním (`operations/playbooks/rozbeh-kampane-skill.md`, B0).

### Ochranné mantinely pre AI Max

- **Brand mimo non-brand kampane:** v AI Max nastav **vylúčenie brandu** (brand list na úrovni kampane; zahrnutie brandov ide aj na reklamnú skupinu), prípadne frázové negatívum so značkou. Negatívum v presnej zhode prepustí značku s ďalším slovom. Nech si brand chráni Brand kampaň.
- **Vylúčenia URL** v nastavení AI Max → rozšírenie finálnej URL (vyžaduje zapnuté prispôsobenie textu): kontakt, blog, vypredane, obchodne-podmienky, kosik, prihlasenie. Povolené stránky sa dajú zúžiť page feedom na reklamnej skupine (kritérium `webpage`, URL alebo vlastný štítok); zoznam stránok založí a pripojí `scripts/ads_ops.py page-feed`, štítok na bežnej skupine Google prijme až pri zapnutom rozšírení URL. Zdroj: [Google Ads Help](https://support.google.com/google-ads/answer/15910187?hl=en).
- Pravidelne kontroluj Search Terms — AI Max má tendenciu zachytávať irelevantné dopyty ak nemá mantinely. V bežiacom účte stav, zdroj dopytu, konkurentov, partnerov a kombinácie ukáže `/ai-max`, podiel v celom účte `/search-structure`.
- **Partneri a pravidlá textov:** pri partneroch nad ~8 % zobrazení s výrazne horšou mierou konverzie ich vypni pre kampaň. Pri prísnych pravidlách znenia nastav `text_guidelines` skôr, než zapneš texty.

### Audit DSA v existujúcom účte

Pri preberaní účtu alebo audite vždy zisti, či klient beží na DSA — do februára 2027 to treba vyriešiť:

```sql
-- Skutočné DSA reklamné skupiny (spoľahlivý signál)
SELECT campaign.name, campaign.status, ad_group.name, ad_group.status
FROM ad_group
WHERE ad_group.type = 'SEARCH_DYNAMIC_ADS'
  AND ad_group.status != 'REMOVED'
```

⚠️ **Nespoliehaj sa na `campaign.dynamic_search_ads_setting.domain_name`** — to býva vyplnené aj na bežných
Search kampaniach, ktoré žiadnu DSA skupinu nemajú. Vyhodíš falošné poplachy. Rozhodujúci je
`ad_group.type = 'SEARCH_DYNAMIC_ADS'`.

Pre každú nájdenú skupinu zisti, či **reálne beží** (kampaň aj skupina ENABLED) a koľko míňa. Pauznuté DSA
skupiny automigrácia nerieši prioritne — sústreď sa na tie s reálnym spendom.

---

## 4. Search vs. Shopping vs. PMax — kanibalizácia (E-commerce)

Pri e-commerce klientoch Search kampaň **nikdy nefunguje izolovane** — vždy beží vedľa Shopping a/alebo PMax. Bez vedomého rozdelenia úloh si kanály konkurujú o rovnaké dopyty a ťažko vyhodnotíš, ktorý kanál reálne prináša výsledok.

### Pravidlá koexistencie

| Scenár | Pravidlo |
|---|---|
| **Search + Shopping (Standard)** | Fungujú dobre vedľa seba — Search zachytáva textové dopyty, Shopping produktové. Overlap je prirodzený a zvyšuje celkový zásah (dual serving). |
| **Search + PMax** | Ak dopyt zodpovedá **exact match** KW v Search, Search má prednosť pred PMax. Phrase/broad KW majú **rovnakú prioritu** ako Search Themes v PMax — rozhoduje Ad Rank (relevancia, bid, kvalita). Dôležité dopyty, ktoré chceš mať pod kontrolou, preto drž v exact match. |
| **Search Brand + PMax** | Pri brandovej Search kampani **vylúč brand z PMax** (brand list), inak PMax berie lacné brandové kliky a umelo si dvíha ROAS. Brand Search kampaň musí byť separátna. Pravidlo a kontrola podielu brandu: skill `google-ads-performance-max-campaigns`, sekcia 1. |

**V bežiacom účte súbeh zmeraj, neodhaduj:** `python3 scripts/search_structure.py --client <klient>` ukáže dopyty,
ktoré obsluhuje viac zdrojov naraz, čo v ktorom stoja, aký podiel konverzií PMax pripadá na značku a aká časť PMax
vo vyhľadávaní ide cez produktové reklamy (tie sa zobrazia popri textovej reklame Search, o miesto s ňou nesúťažia).
Čítanie výstupu: `operations/playbooks/search-structure-skill.md`.

### Kedy má Search zmysel vedľa Shopping/PMax

- **Brand ochrana** — Search Brand kampaň je najlacnejšia a najtransparentnejšia cesta k ochrane brandu.
- **High-intent kategórie** — Exact Match na "kúpiť [produkt] [atribút]" má vyšší CVR ako PMax pre rovnaký dopyt.
- **Competitor kampane** — "alternativa k [konkurent]" nefunguje cez Shopping/PMax, len cez Search. Či ju spustiť: sekcia 1, „Kampaň na brand konkurentov“.
- **Long-tail coverage** — AI Max v Search zachytí dopyty, ktoré Shopping feed nepokryje.

---

## 5. RLSA — Remarketing na vyhľadávaní

RLSA (Remarketing Lists for Search Ads) je pri e-commerce **jeden z najziskovejších nástrojov** — oslovuješ ľudí, ktorí už boli na webe a teraz aktívne vyhľadávajú.

### Čo publikum robí, závisí od biddingu

| Bidding kampane | Úprava ponuky pre publikum | Na čo publikum slúži |
|---|---|---|
| **tCPA, tROAS, Maximize Conversions, Maximize Conversion Value** | **Nepoužije sa.** Ručné úpravy ponúk pre publiká Smart Bidding ignoruje. | Signál pre algoritmus a segment v reportoch (CVR a CPA návštevníkov webu oproti novým ľuďom). |
| **Maximize Clicks, Manual CPC** | Funguje. | Vyššia ponuka pre ľudí, ktorí web už poznajú. |

Pred návrhom úpravy ponuky over stratégiu kampane (`campaign.bidding_strategy_type`). Pri Smart Biddingu úpravu ponuky nenavrhuj, len pridanie publika. Zdroj: Google Ads Help, „About bid adjustments“.

### Odporúčané RLSA segmenty pre e-commerce

| Segment | Úprava ponuky (len Maximize Clicks / Manual CPC) | Prečo |
|---|---|---|
| **Cart abandoners (7d)** | +50–100 % | Najvyšší intent — produkt mali v košíku. |
| **Product page viewers (14d)** | +30–50 % | Prezreli si produkt, ale nekúpili. |
| **Past purchasers (180d)** | +20–40 % | Opakovaný nákup — najlacnejšia konverzia. |
| **Homepage visitors (30d)** | +10–20 % | Poznajú značku, ale nemali hlbší záujem. |

### RLSA pre služby / Lead Gen

| Segment | Úprava ponuky (len Maximize Clicks / Manual CPC) | Prečo |
|---|---|---|
| **Form abandoners (14d)** | +50–80 % | Začali vypĺňať formulár, ale nedokončili. |
| **Key page visitors (30d)** | +30–50 % | Návštevníci cenníka, služieb, case studies. |
| **Blog readers (60d)** | +10–20 % | Informačná fáza — len s Broad/Phrase Match. |

Percentá sú orientačné východisko z praxe, nie čísla Googlu.

**Implementácia:** zoznamy návštevníkov (všetci, kľúčové stránky) pridaj v režime **Pozorovanie (Observation)** na
**každú** novú aj bežiacu vyhľadávaciu kampaň, pri e-shope aj lead gene; úpravu ponuky nastav až z dát o segmente.
Pozorovanie nemení, kto reklamu uvidí, len dáva dáta a pri Smart Biddingu signál. RLSA segmenty pridaj na existujúce ad groups alebo na kampaň. Nevytváraj pre ne separátne kampane — zbytočne trieštia dáta. Režim **Cielenie (Targeting)** použi len zámerne, keď má skupina bežať výhradne pre návštevníkov webu (informačné dopyty zo sekcie 1). Inak ním skupinu odrežeš od nových ľudí.

**Veľkosť zoznamu:** Google v Správcovi publík uvádza pre vyhľadávanie minimum 100 aktívnych používateľov za posledných 30 dní, starší článok o RLSA 1 000. Či zoznam vo vyhľadávaní naozaj beží, ukáže jeho veľkosť pre vyhľadávaciu sieť v Správcovi publík. Pri malých lokálnych účtoch si to over skôr, než RLSA sľúbiš klientovi.

**Na bežiacom účte** stav RLSA overí `python3 scripts/audience_review.py --client <klient>` (príkaz `/audience-review`):
veľkosť zoznamov v Searchi, pozorovanie oproti cieleniu, e-shop bez zoznamu v pozorovaní, ignorované úpravy ponúk
a test segmentov oproti kampani.

**Súhlas:** v EÚ sa do zoznamu dostanú len návštevníci so súhlasom s personalizáciou reklám (Consent Mode v2), zoznam je preto menší než návštevnosť webu.

---

## 6. Ad Copywriting (Hormozi Framework)

Kvalitná RSA (Responsive Search Ad) určuje CTR a Quality Score. Pre tvorbu nadpisov a popisov použi **Hormoziho rovnicu hodnoty**:

```
Hodnota = (Vysnívaný výsledok × Pravdepodobnosť úspechu) / (Časové zdržanie × Námaha a obeta)
```

| Pilier | Čo komunikovať | Príklady — Služby/B2B | Príklady — E-commerce |
|---|---|---|---|
| **Vysnívaný výsledok** | Konečný benefit | "Zvyste predaje o 30 %" | "Bezecke topanky pre vas maraton" |
| **Zníženie námahy** | Uľahčenie procesu | "Bez nutnosti kodovania" | "Doprava zadarmo nad 50 €" |
| **Zvýšenie pravdepodobnosti** | Social proof, garancie | "Vyuziva 500+ firiem" | "4.8/5 z 2000+ recenzii" |
| **Zníženie času** | Rýchlosť výsledku | "Nasadenie do 24 hodin" | "Dorucenie do 24 hodin" |
| **Relevancia + CTA** | Kľúčové slovo + výzva | Min. 3 nadpisy s KW, 2 s CTA | "Nike Pegasus 39 - Nakupte teraz" |

**Pre kompletné generovanie RSA textov** (15 nadpisov, 4 popisy, počítanie znakov, pinning stratégia) použi skill `google-ads-rsa-copywriting` — obsahuje hotové matricové šablóny pre E-commerce aj Služby/B2B, prísne znakové limity a štruktúrovaný výstup.

### Pravidlá pre RSA (rýchly prehľad)

- **15 nadpisov:** pokry všetky 4 piliere Hormozi frameworku + 3 s kľúčovým slovom + 2 s CTA. **Pinning:** default bez pinov; relevantnosť dvíha nadpis s kľúčovým slovom a DKI (pri viacerých variantoch jednej témy), nie pin — pravidlá a výnimky určuje výhradne skill `google-ads-rsa-copywriting` (sekcia 6).
- **4 popisy:** každý musí fungovať samostatne (Google ich mixuje). Rozvíjaj nadpisy o detail, social proof alebo urgency.
- **Žiadne opakovanie** — Google penalizuje duplicitný obsah v nadpisoch.
- **Message Match** — sľub v reklame musí byť okamžite viditeľný na landing page.
- **Assety k reklamám** — odkazy na podstránky, popisky, štruktúrované úryvky, názov a logo firmy, obrázky
  a telefonát navrhni cez skill `google-ads-search-assets`. Kampaň bez nich zaberá vo výsledkoch zlomok miesta.

---

## 7. Bidding, rozpočet a siete

### Siete — čo vypnúť

| Nastavenie | Odporúčanie |
|---|---|
| **Google Display Network** | **Vždy vypnúť** pri čistých Search kampaniach. |
| **Search Partners (SPN)** | Nová kampaň **vždy bez partnerov** (plán rozbehu, brána B0). Zapnúť ich zváž až po prahu 30 (tCPA) / 50 (tROAS) so Smart Biddingom a len so sledovaním ich miery konverzie oproti vyhľadávaniu; inak ostávajú vypnutí, často nosia spam. |
| **Cielenie na lokalitu** | Nastav **"Presence"** (Prítomnosť), NIE "Presence or interest". Inak spáliš budget na ľudí v zahraničí, ktorí sa len "zaujímajú" o tvoj trh. |
| **Jazyk** | **Nenastavuje sa** (od 30. 9. 2026). Google v Search páruje reklamy podľa jazyka reklamy, vstupnej stránky a jazykových nastavení používateľa. Cez API vráti pridanie jazyka Search kampani chybu, preto ho build skript nesmie nastavovať (`references/google-ads-api-updates.md`). Texty reklám a stránka musia byť v jazyku trhu. Kľúčové slová v slovenčine aj češtine pri SK trhu platia ďalej. |

### Bidding stratégia (2-krokový postup)

> Aktuálne zmeny Smart Biddingu (koniec target overperformance, škálovanie po krokoch, dĺžka učenia ~50 konverzií alebo 3 cykly) sú v `references/bidding-tactics.md` — načítaj pri voľbe cieľa tCPA/tROAS.

| Fáza | Kedy | Stratégia | Poznámka |
|---|---|---|---|
| **Fáza 1: Zber dát** | Nový účet, <30 konverzií/mesiac | Pod 15 konverzií **Manual CPC**; pri nízkom rozpočte (pod 500 očakávaných klikov mesačne) **Maximize Clicks** so stropom CPC (bidding playbook, „Štart bez dát“). Ponuka a strop z hraničného CPC (marža alebo hodnota dopytu z briefu, `bidding-strategy-selector-skill.md`, „Výpočet bodu zvratu“; bez nich náhradne 1,5–2× priemerného CPC za 60–90 dní, pri novej kampani z Keyword Plannera, označené ako náhradné). Od 15 konverzií za 30 dní pri spoľahlivom meraní (podmienky: `operations/playbooks/bidding-strategy-selector-skill.md`, „Spoľahlivé meranie“) **Maximize Conversions / Conversion Value bez cieľa** | Cieľ: nákup trafficu a konverzných dát (4–6 týždňov). Variant bez cieľa nemá brzdu: na portfóliu Max. konverzií / hodnoty bez cieľa Google strop CPC ignoruje. Pri Manual CPC musí mať ponuku každá skupina. |
| **Fáza 2: Výkon** | tCPA od 30, tROAS od 50 konverzií/mesiac | **tCPA** / **tROAS** | Lead gen: tCPA len s offline konverziami alebo overenou kvalitou dopytov (`/lead-review`), inak bez cieľa aj nad 30 (`bidding-strategy-selector-skill.md`, „Lead gen vs Ecommerce“). Postupný prechod — začni s tCPA mierne nad aktuálnym skutočným CPA (resp. tROAS mierne pod skutočným ROAS). |

**Prah pre SK trh (štandard nástroja, viď `CLAUDE.md`):** pod 30 (tCPA) / 50 (tROAS) konverzií mesačne bez cieľa. Ak kampaň nemá tento potenciál, zostaň bez cieľa dlhšie a pracuj na zvýšení CVR (landing page, ponuka). Detail a výnimky: `operations/playbooks/bidding-strategy-selector-skill.md`.

**Odporúčanie (rozhoduje špecialista):** pri návrhu viacerých Search kampaní spočítaj pri každej očakávané konverzie
mesačne (rozpočet ÷ CPC × miera konverzie). Ak rozdelenie rozpočtu znamená, že žiadna kampaň prah nedosiahne,
ponúkni v návrhu aj variant s menej kampaňami alebo so spoločným portfóliom a povedz, čo stojí (menšia kontrola
rozpočtu po témach). Portfólio len pre kampane s podobnou ekonomikou a rovnakým typom, nikdy brand s nebrandom; pod 100 konverziami mesačne spolu je prvá voľba menej kampaní (100+ je odporúčanie, nie podmienka) a v Searchi na portfóliu bez cieľa Google strop CPC ignoruje (`operations/playbooks/bidding-strategy-selector-skill.md`, „Portfóliové biddingové stratégie“). Postup: `google-ads-campaign-planner`, Krok 2.

### Consent Mode v2 + Enhanced Conversions (EÚ/SK trh)

Over, že klient má správne implementovaný Google Consent Mode v2 a Enhanced Conversions. Bez toho Smart Bidding nebude mať dosť signálov a Search kampane budú výrazne podperformovať — zvlášť Broad Match, ktorý sa spolieha na konverzné dáta.

---

## 8. Časté chyby, ktorým sa vyhnúť

- **Brand a Non-Brand v jednej kampani** → Brand maskuje slabý Non-Brand výkon. Vždy oddeliť.
- **SKAGs v roku 2026** → mŕtvy prístup. Smart Bidding potrebuje koncentrované dáta. Použi STAGs.
- **Broad Match bez Smart Biddingu alebo bez dát** → algoritmus nemá dáta na vyhodnotenie kontextu, výsledkom je irelevantný traffic. Pripravenosť over tabuľkou v `search-structure-skill.md`.
- **"Presence or interest" namiesto "Presence"** → budget na ľudí v zahraničí, ktorí sa len zaujímajú o tvoj trh.
- **Display Network zapnutý v Search kampani** → radikálne odlišné metriky, znehodnotí Search dáta.
- **Kampaň na konkurenciu bez hodnotenia vopred** → strop CPC pod cenou aukcie a týždne bez zobrazení, alebo kliky zákazníkov konkurenta. Najprv verdikt zo sekcie 1.
- **Žiadne negatívne kľúčové slová** → premrhaný budget na irelevantné dopyty od prvého dňa.
- **RSA s 5 nadpismi namiesto 15** → algoritmus nemá čo testovať, nižší CTR a Quality Score.
- **Opakovanie toho istého v nadpisoch** → Google penalizuje, ad strength klesne.
- **AI Max bez mantinelov** → zachytáva irelevantné dopyty, ukazuje reklamy na blog/kontakt stránkach.
- **Nekontrolovanie Search Terms reportu** → platíš za dopyty, o ktorých nevieš. Kontroluj týždenne.
- **Chýbajúci Consent Mode v2** → Smart Bidding nemá dáta, Broad Match nefunguje, CPA vyletí.
- **Telefón meraný len ako klik na číslo** → účet nevie, či niekto zavolal a ako dlho, a primárny klik učí bidding privádzať ťukajúcich. Meraj hovory z reklám aj z webu s minimálnou dĺžkou; kde to klient neumožní, dôvod a náhrada v briefe (`references/operations-tactics.md`, „Meranie hovorov“).
- **Search kampaň pre e-com bez riešenia súbehu s PMax** → pri phrase/broad KW rozhoduje Ad Rank a Search môže strácať impresie. Brand vylúč z PMax, kľúčové dopyty drž v exact match (ten má prednosť pred PMax).
- **Žiadne RLSA pri e-commerce** → ignoruješ najziskovejšie publikum (cart abandoners, product page viewers). Vždy pridaj ako Observation. Úprava ponuky má zmysel len mimo Smart Biddingu (sekcia 5).
- **Prekryv Search a PMax hlásený ako kanibalizácia** → o zobrazení pri frázovej a voľnej zhode rozhoduje Ad Rank, prednosť má len presné slovo zhodné s dopytom ([Google Ads Help](https://support.google.com/google-ads/answer/14179631)). Súbeh zmeraj (`/search-structure`), neodhaduj.

---

## 9. Výstup pre používateľa

Keď navrhuješ Search kampaň, odpoveď **musí mať vždy** túto štruktúru:

1. **Zhrnutie stratégie (Discovery)** — ciele, cieľová skupina, budget, trh. Pri e-shope aj tabuľka vybraných
   kategórií z Kroku 0 (stránka, maxCPC, CPC a jeho zdroj, verdikt) a jednou vetou, ktoré kategórie vypadli
   a prečo; ak platené doplnenie neprebehlo, uveď, čo zostalo neoverené.
2. **Architektúra kampaní a ad groups (Visual Tree)** — STAG štruktúra s príkladmi kľúčových slov v presnej/frázovej zhode.
3. **Zoznam negatívnych kľúčových slov** — na mieru ušitý pre daný biznis, s úrovňou pri každej časti: ktoré existujúce zdieľané zoznamy účtu sa k novej kampani pripoja, čo ide na kampaň a čo na skupinu.
3b. **Nastavenia kampane** — siete, lokalita „prítomnosť“ a **ciele konverzií kampane**: ktoré akcie, na úrovni účtu alebo kampane, a ich počítanie (nákup „každá“, dopyt „jedna“). Nová kampaň inak preberie predvolené ciele účtu aj s mäkkými akciami. **Publiká v pozorovaní:** ktoré zoznamy návštevníkov (sekcia 5) idú na kampaň, režim pozorovanie výslovne v nastavení cielenia kampane, bez úprav ponúk; zoznamy, ktoré ešte nie sú, založ podľa `novy-ucet-skill.md`, sekcia 4.
4. **Kreatívny brief (RSA Ad Copy)** — 15 nadpisov a 4 popisy postavené na Hormozi frameworku, plus sada assetov podľa skillu `google-ads-search-assets`.
5. **Technické nastavenia a bidding** — siete, lokalita, bidding stratégia, Consent Mode v2 upozornenie. Povinný riadok **AI Max: vypnutý alebo zapnutý, ktoré funkcie a prečo** (sekcia 3), pri ručnom založení aj čo v rozhraní vypnúť.
6. **Ďalšie kroky / otázky na klienta** — schválenie návrhu, doplňujúce otázky k landing page. Pri e-shope
   zadanie k stránkam „opraviť“ (ceny alebo radenie prvých produktov, rozdiel oproti sesterskej kategórii).
7. **Naming a UTM** — na záver pomenuj všetky kampane, ad groups a reklamy podľa skillu `google-ads-naming-conventions` a pripoj UTM parametre.
8. **Plán rozbehu** — najprv **brána B0 pred spustením**: kampaň vzniká pozastavená a zapína sa ako posledný krok; v cieľoch konverzií kampane len nákup alebo dopyt (nová kampaň inak preberie predvolené ciele účtu); lokalita „prítomnosť“; zdieľané zoznamy negatív účtu pripojené, `launch_check.py` bez ❌; porovnanie lokalít, cieľov a vylúčení s kampaňou, ktorá v účte funguje; po založení kontrola kampane oproti plánu až po texty reklám (`scripts/build_verify.py`) a zapnutie mimo piatku (posúdenie reklám trvá 1–2 dni). **Nový účet bez histórie:** porovnávať nie je s čím a zoznamy ešte neexistujú; platí `operations/playbooks/novy-ucet-skill.md` (základ účtu pred prvou kampaňou a tabuľka, čím nahradiť vstupy z histórie). Potom brány po spustení s dňami od spustenia (overenie, prvý týždeň, prechod na cieľ, prvé hodnotenie, koniec rozbehu), odhad, kedy kampaň dosiahne prah pre cieľ, a veta pre klienta, čo čakať. Postup: `operations/playbooks/rozbeh-kampane-skill.md`; termíny sa zapíšu do `operations/terminy.csv` až pri spustení.
9. **Uložiť výstup (povinné)** — ulož ako `clients/[klient]/campaigns/[YYYY-MM]-search-[tema].md` s hlavičkou (Skill, Stav, Poznámky).

Výstup formátuj tak, aby sa dal priamo odovzdať klientovi alebo tomu, kto má účet na starosti.

# Bannery z fotiek klienta (brand manuál + skladač)

Ľahká výroba obrázkov pre Performance Max a Demand Gen tam, kde klient nemá grafika ani hotové bannery, len fotky.
Fotku orežeme do rozmerov Googlu a pridáme prekryv v farbách a písme značky. Výstup je čistý a jednotný so značkou,
nie kreatívny koncept: kde je kreatíva hlavná páka (sociálne siete, veľká kampaň na dosah), patrí práca grafikovi.

Obrázky sa negenerujú, len skladajú. Žiadna platená služba. Účet sa pri tom nečíta ani nemení.

## Kedy áno a kedy nie

- **Áno:** nová skupina podkladov PMax alebo reklama Demand Gen bez obrázkov od klienta; doplnenie chýbajúceho
  pomeru strán; rýchla sada k akcii z existujúcich fotiek.
- **Nie:** klient má vlastné bannery alebo grafika (použi ich); produktové obrázky vo feede Merchant Center (tam
  Google prekryvy zamieta); obrázkové assety v Search reklamách (prekryv aj logo v nich Google zakazuje); HTML5
  a video.
- Bez fotiek od klienta to nejde. Fotky z webu klienta si vypýtaj v pôvodnej veľkosti; fotobanku a cudzie fotky
  nepoužívaj bez licencie.

## Zdroje

- `scripts/brand_manual.py` (scan, import, fonts, check, card) → `clients/<klient>/brand/`
- `scripts/banner_maker.py` (build, check, samples) → `clients/<klient>/creatives/<kanál>/`
- **knižnica šablón `operations/bannery/sablony.html`**: očíslované náčrty všetkých šablón, variantov a formátov. Človek
  vyberie číslo („šablóna 3“, „2b“), pole sady je pri náčrte. Vo farbách klienta: `scripts/banner_library.py --client
  <klient>`. Po zmene skladača ju vygeneruj znova (`python3 scripts/banner_library.py`)
- vzor sady `operations/bannery/sada-vzor.json`, brief klienta (fakty, čo sa nesmie tvrdiť)

## Krok 1: brand manuál

Manuál je priečinok `clients/<klient>/brand/` s `brand.json`, logami, písmami a `brand-karta.html`. Robí sa raz
na značku. Klient s viacerými trhmi má jeden manuál v priečinku hlavného trhu, ostatné trhy naň odkazujú v briefe.

1. **Existuje už manuál inde?** Ak má značka hotový podklad v inom nástroji (súbor `brand-research-brief.json`
   s vizuálnym systémom a súbory loga), prevezmi ho: `brand_manual.py import --client <klient> --from <priečinok>`.
   V `brand.json` ostane zdroj a dátum; platí zdroj a tu je kópia. Pri zmene v zdroji prevezmi znova, ručne doplnené
   pravidlá a stiahnuté písma ostanú.
2. **Inak z webu:** `brand_manual.py scan --client <klient> --url <web>` vypíše najčastejšie farby a písma zo
   štýlov a kandidátov na logo do `brand/navrh.json`. Je to návrh: štýly šablóny e-shopu obsahujú aj farby, ktoré
   značka nepoužíva. Otvor web, porovnaj očami (hlavička, tlačidlá, odkazy) a až potom zapíš `brand.json`:
   - `farby`: `primarna`, `text`, `pozadie` povinné; `akcent` a `zlava`, ak ich značka má.
   - `pisma`: rodina a váha pre `nadpis` a `text`. Platené alebo vlastné písmo klienta: súbor `.ttf` si vypýtaj
     a ulož do `brand/fonts/`; kým ho nemáš, použi najbližšie voľné písmo a v karte to uveď.
   - `rohy`: 0 hranaté až 0.5 úplne oblé, podľa tlačidiel na webe.
   - `loga`: PNG s priehľadným pozadím, `farebne` a `biele` (na šírku), prípadne `stvorec` a `stvorec_biele`.
     Logo z webu býva malé alebo na farebnom podklade; vtedy si ho vypýtaj od klienta. Logo neprekresľuj.
   - `logo_verzie`: `obe`, alebo `farebne` / `biele`, ak klient jednu verziu v reklamách nechce.
   - `vzdy`, `nikdy`: krátke pravidlá z briefu a od klienta (ceny v obrázku áno či nie, tón, čo sa netvrdí).
   - `nikdy_v_texte`: výrazy, ktoré kontrola v texte bannera zastaví (bez ohľadu na diakritiku a veľkosť písmen).
3. `brand_manual.py fonts` stiahne písma (rodiny Google Fonts, voľná licencia), `check` overí manuál,
   `banner_maker.py samples` vyrobí ukážky prekryvov a `brand_manual.py card` zloží `brand-karta.html`.
4. **Kartu pošli klientovi na odsúhlasenie** skôr, než vyrobíš prvú sadu. Upozornenie `check` na nízky kontrast
   textu na farbe značky nie je chyba manuálu: na tej farbe len nepoužívaj malý text.

Manuál nie je prieskum značky. Persóny, konkurencia a tón textov sú v `brief.md` a v skilloch na texty.

## Krok 2: sada bannerov

**Najprv vzhľad podľa čísla.** Používateľovi (najmä novému) ukáž knižnicu `operations/bannery/sablony.html`: z popisu
rozloženie jasné nie je. Odporuč jedno až dve čísla podľa fotiek (produkt na bielom s cenou → 3, bez ceny → 6, produkt, ktorý treba vysvetliť vlastnosťami → 7, silná fotka z prostredia → 4,
služba a ľudia → 5, krátka ponuka → 2, výrazný nadpis → 1) a nechaj ho vybrať.

Sada je súbor `clients/<klient>/brand/sady/<sada>.json` (vzor v `operations/bannery/`). Fotky ukladá človek do
`clients/<klient>/creatives/zdroj/`.

**Texty najprv na schválenie.** Pred výrobou predlož tabuľku: banner, fotka, prekryv, nadpis, podnadpis, nálepka,
zdroj každého faktu (brief, web, klient). Platí to isté ako pri RSA: číslo, cena, zľava, lehota a záruka len
overené; čo overené nie je, označ „[overiť]“ a do sady nedávaj. Nadpis drž do asi 30 znakov, podnadpis do 40,
nálepku do 15: dlhší text skript zmenší a kontrola ho označí ako ťažko čitateľný.

**Fotka a režim:**
- `cover` fotku oreže na celú plochu. `stred` [x, y] (podiely 0–1) určí, čo má ostať v zábere. Pre fotky
  z realizácií a prostredia.
- `contain` nechá fotku celú na pozadí. Len pre fotky, ktorých okraj má farbu pozadia (produkt na bielom); inak
  vznikne viditeľný rám, ktorý Google zamieta, a kontrola to označí ako chybu.
- Fotka na šírku 4:3 sa do formátu 9:16 nehodí ani jedným režimom. Banneru daj `formaty` bez `vertical` a pre
  9:16 použi fotku na výšku.
- Fotka menšia než cieľový výrez sa zväčšuje a rozmaže: kontrola hlási zväčšenie, nad 1,5× ako chybu.

**Prekryv:**
- `pruh`: farebný pruh s nadpisom, voliteľným podnadpisom a logom. Bez zadanej farby je primárny; keď by na ňom
  logo splývalo, je vo farbe pozadia s textom v primárnej.
- `nalepka`: krátka nálepka v rohu a logo v druhom rohu. Nálepka nesmie byť výzva na klik ani obsahovať šípku:
  Google samostatné tlačidlá v obrázku zamieta.
- `logo`: len logo. `ziadny`: čistý orez.
- `blok`: šablóna s výraznejším rozložením. Fotka cez plochu, logo na ploche vo farbe pozadia, nadpis (voliteľne
  podnadpis a `tlacidlo`) na ploche v primárnej farbe, plochy so šikmou hranou. Rozloženie si vyberie podľa pomeru
  strán: na výšku a štvorec logo hore a text dole, na šírku text vľavo a fotka vpravo, úzky pás logo, fotka, text.
  Fotku orezáva podľa `stred`; produkt na bielom pozadí nechá celý `rezim: contain` na jemnom farebnom podklade
  (`podklad` farbu zmení). Potrebuje farebné logo čitateľné na pozadí.
  Logo dáva vo formátoch PMax a Demand Gen vyššie než bezpečná zóna (5 % od horného okraja, v 9:16 8 %), aby
  nebolo utopené pod prázdnym pásom; text v zóne ostáva. Kontrola to uvedie ako INFO: kde Google obrázok oreže
  alebo prekryje ovládaním, môže byť logo odrezané či zakryté.
- Vo formáte 9:16 je v pruhu logo pod textom a nadpis môže mať dva riadky; v ostatných formátoch je logo vedľa textu.
- **Logo priamo na fotke** (prekryvy `nalepka` a `logo`): keď na nej splýva, kontrola to ohlási. Skús iný roh,
  kde je fotka svetlejšia alebo tmavšia; ak to nestačí, `logo_podklad: true` dá pod logo plôšku vo farbe pozadia
  značky. Podklad nepoužívaj, keď ho manuál zakazuje (pravidlo „bez rámčeka“): vtedy logo presuň alebo použi pruh.
  Viacfarebné logo môže splývať len sčasti (názov zmizne, znak ostane), preto sa meria podiel obrysu, ktorý nevidno.
- **V každej sade nechaj aspoň jeden banner bez prekryvu.** Google to pri PMax odporúča na každý pomer strán
  a kombinuje obrázky s textami reklamy sám; text v obrázku preto neopakuje nadpis reklamy, ale ho dopĺňa.

- `panel`: druhá šablóna, pokojnejšia. Jednofarebná plocha s rovnou hranou vedľa fotky (na výšku pod fotkou), na nej
  logo, veľký krátky nadpis, podnadpis až na dva riadky a `tlacidlo` vo farbe akcentu; v úzkom páse je tlačidlo na
  fotke (v 320×100 na ploche pod nadpisom a bez podnadpisu, na malej fotke by zakrylo motív). Štvorec má plochu pod
  fotkou ako formáty na výšku. Predložka ostáva v riadku s ďalším slovom („Brány / na mieru“). Plocha je v primárnej farbe, ak na nej logo vidno; inak vo farbe pozadia s nadpisom v primárnej. Pole
  `farba` to prebije. Hodí sa na ponuku s krátkym nadpisom (do asi 15 znakov vyjde naozaj veľký).
  Produkt na bielom pozadí: `rezim: contain` ho nechá na ploche fotky celý (pozadie fotky musí mať farbu pozadia
  značky, inak kontrola hlási rám). `cover` ho v niektorých formátoch odreže.
  Varianty tej istej šablóny (polia sady): `tlacidlo_na_fotke: true` dá tlačidlo do rohu fotky vo všetkých
  formátoch, `plocha_hore: true` dá vo formátoch na výšku plochu nad fotku, `web` pridá na spodok plochy malý
  riadok s adresou. Podobnú predlohu preto nestavaj ako novú šablónu, najprv skús tieto polia.

- `produkt`: šablóna na jeden konkrétny produkt s cenou (notebook, brána, hala). Fotka s logom v rohu a vedľa nej
  alebo pod ňou `stitok`, názov (`nadpis`), parametre oddelené „·“ (`podnadpis`), `cena`, `cena_povodna` (prečiarknutá),
  `cena_poznamka` („s DPH“, „bez DPH“) a `tlacidlo`. Povinný je len nadpis, bez ceny funguje tiež.
  - **Malé písmo:** v nahrávaných banneroch sa text nezmenší pod 12 px. Čo sa nezmestí, skript vynechá (najprv štítok
    alebo parametre, nakoniec tlačidlo) a napíše to; názov a cena s poznámkou ostávajú vždy. Názov drž do asi 25 znakov.
  - **Produkt na bielom:** `rezim: contain` odstrihne biele okraje a dá pod produkt jemný podklad v odtieni primárnej
    farby (`podklad` ho zmení). Biely produkt na ňom sfarbí tiež, tam použi `podklad: "#ffffff"`.
  - **Vyrezanie** (`rezim: vyrez`, aj v šablóne `blok`): produkt sa vyreže z bieleho pozadia a položí na sýtejší podklad.
    Tieň sa nepridáva, ostáva len ten, ktorý je na fotke. `vyrez_diery: true` vyreže aj uzavreté biele miesta (otvor v ráme); nedávaj ho, keď má produkt biely
    displej alebo nápis. Tieň vyfotený pod produktom sa zmení na
    priehľadný. PNG s priehľadným pozadím sa použije tak, ako je, aj s bielym produktom; biely produkt na bielom pozadí ani
    fotka z prostredia sa vyrezať nedá, kontrola to ohlási. Okraje vždy pozri.
  - **Štítok** je v akcentovej farbe manuálu, bez nej v primárnej; `stitok_farba` (názov farby z manuálu) to prebije.
  - **Logo** je vpravo hore, pri splývaní vľavo hore; pole `logo` to prebije.
  - **Cena** v obrázku sa sama nezmení: over ju v deň výroby vo feede alebo na webe a banner vypni, keď sa zmení alebo
    sa produkt vypredá. Produkt musí byť skladom. Prečiarknutá cena je najnižšia za 30 dní pred zľavou
    (`price_history.py report`). Na dlhšie bežiaci banner daj produkt bez ceny.

- `karta`: fotka cez celý banner, logo na plôške hore a `nadpis`, `podnadpis`, `cena` (s `cena_poznamka` nad ňou
  a `cena_povodna` vedľa) a `tlacidlo` v karte so zaoblenými rohmi. Karta je taká vysoká, aký je obsah, a sedí pri spodku,
  v širokom páse vpravo. Má primárnu farbu, `farba: pozadie` ju dá svetlú. Hodí sa na silnú fotku z prostredia: hlavný
  motív má byť hore (na šírku vpravo), spodok karta zakryje. `stred` s väčším y posunie motív vyššie. Produkt na bielom
  sem nepatrí. Fotka ide cez celú plochu, pre 9:16 preto treba fotku na výšku, vysokú aspoň asi 1 300 px (inak kontrola
  hlási rozmazanie).

- `vrstvy`: jednofarebný podklad, fotka v zaoblenom ráme s logom na plôške a dve prekrývajúce sa karty: `nadpis`
  v primárnej farbe a menšia svetlá s `podnadpis` (výhoda, rozsah služieb). Na výšku sú karty nad fotkou a `tlacidlo` na jej
  spodnej hrane, inak je fotka vľavo. Podklad je tmavý odtieň primárnej farby, pole `podklad` ho zmení. Hodí sa na služby,
  ľudí a realizácie; produkt na bielom ide do rámu cez `rezim: vyrez`. Telefónne číslo do bannera nedávaj: v texte
  reklamy ho Google zakazuje, pre obrázok výslovné pravidlo nemáme overené; na volania je asset volania.

- `plagat`: jednofarebné pozadie (primárna farba, `podklad` ju zmení) a na ňom vyrezaný produkt.
  Polia: `podnadpis` (názov produktu nad nadpisom), `nadpis`, `stitok` (ponuka), `poznamka` (povinný text k ponuke, napr.
  pri splátkach) a `tlacidlo`. Štítok a poznámka patria k sebe: keď sa do malého formátu nezmestia, vypadnú obe. Bez ceny;
  na cenu je `produkt`. Splátky, zľavu a podmienky píš len podľa klienta, povinný text nevynechávaj.

- `popisky`: vyrezaný produkt na čistej farbe a okolo neho dve až štyri krátke vlastnosti na plôškach; čiara vedie
  k miestu produktu, ktorého sa vlastnosť týka. Hodí sa na produkt, ktorý treba vysvetliť (materiál, rozmer, funkcia).
  - **Polia:** `nadpis`, `podnadpis`, `popisky` a `tlacidlo`. Popisok je `{"text": "Tichý chod", "bod": [0.7, 0.75]}`; `bod`
    je miesto na **celej zdrojovej fotke** (podiely 0–1 zľava a zhora), nie vo výreze. Bez `bod` je popisok bez čiary: tak
    zapíš vlastnosť, ktorú na fotke nevidno (záruka, pamäť). Bod mimo produktu kontrola ohlási a čiaru vynechá.
  - **Texty:** do asi 24 znakov, jedna vlastnosť na popisok, len pravdivé a so zdrojom ako pri RSA. Vlastnosť musí platiť
    pre produkt na fotke. Poradie = dôležitosť: v malých formátoch vypadávajú popisky od konca.
  - **Pozadie:** svetlý odtieň primárnej farby; `podklad` (napr. `primarna`) ho zmení. Fotka na bielom alebo priehľadnom pozadí.
  - **Rozloženie** si vyberie sám (vedľa produktu alebo nad a pod ním, podľa toho, kde je produkt väčší). V 160×600 je
    namiesto čiar zoznam, v 728×90 a 320×100 riadok vlastností. Pri dlhých textoch je produkt v 300×250 a 336×280
    drobný (kontrola hlási POZOR): skráť texty alebo formát vynechaj.
  - Google pre responzívne reklamy v Obsahovej sieti odporúča fotky bez vloženého textu a loga a bez umelého pozadia
    (answer/9823397, overené 30. 12. 2026; odporúčanie, nie zákaz). Šablóna preto patrí najmä do nahrávaných bannerov,
    v PMax a Demand Gen len ako doplnok k čistým fotkám.

**Nahrávané bannery Obsahovej siete (`kanal: gdn`):** rozmery 300×600, 160×600, 300×250, 336×280, 970×250, 728×90
a 320×100, súbor do 150 kB (skript kvalitu zníži sám). Len šablóny `blok`, `panel`, `produkt`, `karta`, `vrstvy`, `plagat` a `popisky`. Tlačidlo v nich je bežné.
V obrázkoch pre PMax a Demand Gen tlačidlo nedávaj (kontrola upozorní): Google ho k reklame pridáva sám a samostatné
tlačidlá v obrázku zamieta. Do malého pásu sa tlačidlo nemusí zmestiť, skript ho vtedy vynechá a napíše to.

**Výroba:** `banner_maker.py build --client <klient> --set <sada>`. Súbory idú do `creatives/<kanál>/` s predponou
pomeru strán (`landscape-`, `square-`, `portrait-4x5-`, `portrait-9x16-`), náhľad do `creatives/nahlad-<sada>.html`. Beh s `--only <id>` vyrobí jeden banner a
zapíše vlastný náhľad `creatives/nahlad-ciastkovy/<sada>/<id>.html`; náhľad celej sady neprepíše. Fotka sa pred orezom otočí podľa EXIF.

## Krok 3: kontrola pred odovzdaním

Skript hlási CHYBA (neodovzdávaj), POZOR (posúď) a INFO. Okrem toho **každý obrázok otvor a pozri**:
- je hlavný motív celý a v zábere, nie odrezaný;
- text sa číta na prvý pohľad a neprekrýva motív;
- logo je celé, čitateľné a v správnej verzii;
- obrázok vyzerá ako reklama značky, nie ako leták.

Čo kontrola stráži a odkiaľ to je:

| Kontrola | Zdroj |
|---|---|
| Rozmery 1200×628, 1200×1200, 960×1200, 1080×1920 (len Demand Gen), JPG do 5 MB, najviac 20 na pomer | Google, požiadavky na obrázky PMax a Demand Gen |
| Nahrávané bannery: presný rozmer v pixeloch, súbor do 150 kB | Google, požiadavky na nahrávané obrázkové reklamy |
| Text a logo v stredných 80 % plochy | Google, PMax („center 80%“); pri Demand Gen ju držíme tiež |
| Pri 9:16 nič dôležité v spodných ~20 % a pravých ~15 % | naša hodnota zo skillu Demand Gen; Google dáva len šablóny |
| Obrázok vypĺňa plochu, bez viditeľného rámu a bez priehľadného pozadia | Google, zásady kvality obrázka a zavádzajúceho dizajnu |
| Nálepka nie je tlačidlo | Google, zásada zavádzajúceho dizajnu |
| Najmenšie písmo, podiel prekryvu nad 40 %, zväčšenie fotky | naše prahy; Google najvyšší podiel textu neuvádza |
| Logo splýva s podkladom (nevidno aspoň 30 % jeho obrysu) | náš prah |
| Čísla v texte sú v briefe alebo manuáli; zakázané výrazy | naše pravidlo (ako pri RSA) |

Google pravidlá mení. Pred väčšou výrobou over stránky pomocníka uvedené v hlavičke `banner_maker.py`.

## Krok 4: schválenie a nahratie

Náhľad ukáž človeku, ktorý schvaľuje. Do účtu sa obrázky nahrávajú až po schválení konkrétnych súborov, bežným
postupom zakladania skupiny podkladov alebo reklamy (kampaň vzniká pozastavená, brána B0 plánu rozbehu). Bežiacu
reklamu Demand Gen neupravuj výmenou obrázka, novú kreatívu pridaj ako novú reklamu (skill Demand Gen).

Do `log.md` klienta zapíš, ktorá sada vznikla, z akých fotiek a kto schválil texty. `brand/` sa verzuje,
`creatives/` nie.

## Časté chyby

- Manuál zapísaný rovno z výstupu `scan` bez pohľadu na web: primárna farba vyjde podľa šablóny, nie značky.
- Logo stiahnuté z webu v malom rozlíšení alebo na bielom obdĺžniku.
- Cena alebo zľava v nálepke bez overenia a bez dátumu platnosti; banner beží dlhšie než akcia.
- Ten istý text v obrázku aj v nadpise reklamy.
- Všetky bannery s prekryvom, žiadny čistý.
- `contain` pri fotke z prostredia: vznikne rám.
- Brand karta poslaná klientovi bez pohľadu v prehliadači: karta ukazuje len verzie loga, ktoré manuál dovoľuje,
  a pravidlá „vždy / nikdy“ tak, ako sú v `brand.json`; interné poznámky (cesty, názvy súborov) do nich nepíš.

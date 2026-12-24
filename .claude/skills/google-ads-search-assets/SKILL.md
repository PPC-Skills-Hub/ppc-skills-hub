---
name: google-ads-search-assets
description: Návrh a kontrola assetov (rozšírení) k vyhľadávacím reklamám v Google Ads — odkazy na podstránky (sitelinky), popisky (callouts), štruktúrované úryvky (structured snippets), názov a logo firmy, obrázky, telefonát, lokalita (adresa a mapa z Firemného profilu), formulár, promo a cena. Pokrýva overené limity znakov, minimálne počty, pravidlá úrovní (účet / kampaň / reklamná skupina), slovenské a české hlavičky úryvkov, redakčné pravidlá Googlu, kontrolu aktuálneho pokrytia cez `scripts/asset_coverage.py` a postup nahratia cez API. Použi vždy, keď používateľ žiada "sitelinky", "odkazy na podstránky", "popisky", "callouts", "štruktúrované úryvky", "rozšírenia reklám", "assety k Search kampani", "doplň assety", "logo v reklame", "názov firmy v reklame", "obrázky do vyhľadávacích reklám", "telefón v reklame", "adresa v reklame", "reklama v Mapách", alebo keď rieši, že reklama zaberá málo miesta či má nízke CTR. Spúšťa sa aj zo Search skillu po návrhu štruktúry, z RSA skillu po napísaní textov a z `/ppc-audit`, keď audit nájde chýbajúce assety. Nepoužívaj na asset groups v Performance Max ani na bannery.
---

# Google Ads — assety k vyhľadávacím reklamám

Skill na návrh assetov, ktoré sa zobrazujú spolu s RSA vo vyhľadávaní. Assety nestoja nič navyše (klik na odkaz na podstránku stojí rovnako ako klik na nadpis), no reklama s nimi zaberie viac miesta a povie viac. Cieľom je, aby každá Search kampaň mala úplnú sadu a aby sa texty neopakovali s nadpismi a popismi reklamy.

Limity a pravidlá nižšie sú overené v nápovedi a zásadách Googlu. Kde ide o odporúčanie z praxe, je to uvedené.

## Ako tento skill používať

1. **Prečítaj brief** `clients/<klient>/brief.md` — USP, služby alebo kategórie, brand pravidlá, kontakty.
2. **Zisti, čo už v účte je.** Nenavrhuj naslepo, účet väčšinou nejaké assety má:
   ```bash
   python3 scripts/asset_coverage.py --customer-id <ID>
   # účet pod iným MCC: --login-customer-id <ID daného MCC> ; zdieľaný účet: --campaign-contains "<prefix>"
   ```
   Skript len číta. Vyhodnotí každú aktívnu reklamnú skupinu a kampani dá stav podľa najslabšej, takže jedna
   dobre vybavená skupina nezakryje prázdnu. Ukáže počty po úrovniach, stav oproti cieľu, najslabšie skupiny,
   zamietnuté assety a zvlášť pripojenia, ktoré Google ešte neposúdil (do pokrytia sa nerátajú). Otvorí aj cieľové
   stránky pripojených assetov a vypíše nefunkčné (HTTP chyba, presmerovanie na úvod, chybový titulok) a pri
   odkazoch na podstránky titulok stránky vedľa textu odkazu (`--no-url-check` to vypne).
   Časť „Kvalita assetov“ (`--no-quality` ju vypne) hlási assety po koncovom dátume alebo s koncom do 7 dní,
   minulý rok a sezónu mimo obdobia v texte, odkaz na podstránku, ktorý vedie na tú istú stránku ako reklama,
   a assety vytvorené Googlom s výkonom za 30 dní (sekcia 5). Pri popiskoch a úryvkoch upozorní na užšiu sadu
   pod cieľom, ktorá skrýva väčšiu sadu o úroveň vyššie (sekcia 3).
3. **Vytiahni existujúce texty**, aby si neopakoval to, čo beží (GAQL v sekcii 7), a RSA nadpisy danej kampane.
4. **Over podstránky.** Každý odkaz na podstránku potrebuje reálnu URL. Štruktúru webu si over priamo (WebFetch), nie odhadom, a skontroluj, že stránka vracia 200. Pri existujúcich odkazoch to robí `asset_coverage.py` (krok 2).
5. **Opýtaj sa len na to, čo chýba:** telefón a hodiny, keď sa dá dovolať; či má klient overenie inzerenta; kde sú logo a fotky (`clients/<klient>/creatives/search-image/`).
6. **Navrhni sadu** podľa sekcií 1 až 4, s počtom znakov a zdrojom faktu pri každom texte (sekcia 4, „Zdroj faktu“).
7. **Ulož návrh** do `clients/<klient>/ads/[YYYY-MM]-assets-[rozsah].md` a počkaj na schválenie. Do účtu nič nenahrávaj bez súhlasu (sekcia 6).

## 1. Prehľad assetov

| Asset | Limit | Koľko pripraviť | Čo treba vedieť |
|---|---|---|---|
| **Odkazy na podstránky** | text 25 znakov, 2 riadky popisu po 35 | 6 až 8 | Pod 2 sa nezobrazia vôbec. Desktop ukáže až 6, mobil až 8. |
| **Popisky** | 25 znakov | 8 až 10 | Zobrazí sa až 10. Aspoň 4 je odporúčanie z praxe. |
| **Štruktúrované úryvky** | hodnota 25 znakov, 3 až 10 hodnôt | 2 hlavičky po 4+ hodnotách | Desktop ukáže až 2 hlavičky, mobil 1. Hlavička len z pevného zoznamu. |
| **Názov firmy** | 25 znakov | 1 | Vyžaduje dokončené overenie inzerenta a útratu vo vyhľadávaní za posledných 28 dní. |
| **Logo firmy** | štvorec 1:1, odporúčané 1200 × 1200, minimum 128 × 128 | 1 | Rovnaké podmienky ako názov. Bez názvu a loga Google ukáže doménu s ikonou glóbusu. |
| **Obrázky** | štvorec 1:1 povinný (min. 300 × 300), na šírku 1,91:1 odporúčaný (min. 600 × 314), max. 5 MB | 4 a viac, najviac 20 na kampaň | Účet musí mať aspoň 60 dní a čistú históriu zásad. |
| **Telefonát** | číslo + krajina + rozvrh | 1 | Pri službách takmer vždy. Rozvrh nastav na hodiny, keď sa dá dovolať. |
| **Lokalita** | adresa, mapa, vzdialenosť | 1 prepojenie | Pri firme s prevádzkou. Zdrojom je Firemný profil Google. Reklama sa vďaka nej zobrazuje aj v Mapách. |
| **Formulár** | — | podľa potreby | Len ak má klient kto leady hneď spracovať. |
| **Promo akcia** | — | podľa akcie | Len pri reálnej časovo obmedzenej akcii, s dátumom konca. |
| **Cena** | — | min. 3 položky | Len pri pevných cenách. Nie pri cenách „na vyžiadanie". |

Google uvádza pri 6 odkazoch na podstránky v kampani až o 3,5 % viac konverzií pri podobnej cene za konverziu a pri obrázkoch priemerne o 6 % vyššie CTR. Sú to čísla Googlu, klientovi ich podávaj ako orientačné.

## 2. Texty jednotlivých assetov

### Odkazy na podstránky

- **Každý vedie na inú podstránku** a text hovorí, čo na nej človek nájde. Odkazy s rovnakým alebo podobným textom sa spolu nezobrazia.
- **Vyplň oba riadky popisu.** Odkaz bez popisov zaberie jeden riadok, s popismi tri.
- **Drž tému kampane.** Kampaň na klimatizácie má odkazy na typy klimatizácií, montáž a cenník montáže, nie na celý sortiment.
- Poskladaj mix: 3 až 4 odkazy na služby alebo kategórie, 1 na dôkaz (referencie, realizácie), 1 na cenu alebo kalkuláciu, 1 na kontakt.
- Vyhni sa prázdnym textom typu „Viac informácií" alebo „Kliknite sem".

### Popisky

- **Jedno tvrdenie na popisok.** „Doprava zadarmo od 50 €", nie „Doprava, montáž, servis".
- **Neopakuj nadpisy a popisy RSA.** Popisky reklamu dopĺňajú. Opakovanie slov medzi assetmi Google hodnotí ako porušenie zásady o opakovaní.
- **Konkrétne pred všeobecným.** „Obhliadka do 48 hodín" povie viac než „Rýchle služby".
- Pokry viac uhlov: rýchlosť, dôvera, cena, záruka, dostupnosť. Osem popiskov o rýchlosti je jeden popisok osemkrát.

### Štruktúrované úryvky

Hlavička sa vyberá z pevného zoznamu a cez API sa posiela presne v jazyku kampane:

| Význam | Slovensky | Česky | Maďarsky |
|---|---|---|---|
| Služby | Služby | Služby | Szolgáltatások |
| Typy | Typy | Typy | Típusok |
| Značky | Značky | Značky | Márkák |
| Modely | Modely | Modely | Modellek |
| Štýly | Štýly | Styly | Stílusok |
| Vybavenie | Vybavenie | Vybavení | Szolgáltatások |
| Kurzy | Kurzy | Kurzy | Tanfolyamok |
| Vzdelávacie programy | Vzdelávacie programy | Studijní programy | Diplomaprogramok |
| Destinácie | Destinácie | Cíle | Úti célok |
| Štvrte | Štvrte | Známé oblasti | Városrészek |
| Poistenie | Poistenie | Pojištění | Biztosítási módozat |
| Odporúčané hotely | Odporúčané hotely | Vybrané hotely | Kiemelt szállodák |
| Relácie | Relácie | Pořady | Műsorok |

- Pre služby býva základ `Služby` a `Typy`, pre e-shop `Značky` a `Typy` alebo `Modely`.
- Hodnoty sú krátke podstatné mená v základnom tvare: „Montáž", „Servis", „Zameranie".
- Uvádzaj len to, čo klient naozaj ponúka a čo je na webe dohľadateľné.
- Neopakuj text odkazov na podstránky. Úryvok vymenúva, odkaz vedie ďalej.

### Názov a logo firmy

- Názov musí zodpovedať doméne alebo overenému názvu inzerenta. Kľúčové slová do neho nepatria.
- Na úrovni účtu môže byť jeden názov a jedno logo, na úrovni kampane po jednom pre každú kampaň. Kampaňové použi len vtedy, keď účet inzeruje viac značiek.
- Ak klient nemá overenie inzerenta, názov ani logo sa nezobrazia. Povedz mu to ako prvý krok a asset priprav až potom.

### Obrázky

- Bez pridaného textu, loga či grafiky cez fotku. Takéto obrázky Google zamieta okamžite.
- Dôležitý obsah drž v stredných 80 % plochy, okraje sa orezávajú.
- Aspoň jeden štvorec a jeden obrázok na šírku, spolu 4 a viac.
- Reálne fotky produktu alebo práce. Fotobanka pri službách dôveru skôr znižuje (odporúčanie z praxe).
- Súbory ukladá klient alebo používateľ do `clients/<klient>/creatives/search-image/` s prefixom `square-` alebo `landscape-`. Ak prefix chýba, pomer strán over pred nahratím.

### Lokalita

- **Pre firmy, kam zákazník chodí** alebo kde na adrese záleží: prevádzka, kancelárie, škola, showroom, výdajňa.
  Čisto online e-shop ju nepotrebuje.
- **Zdrojom je prepojený Firemný profil Google.** Asset sa nepíše, prepája sa v rozhraní (Assety → Lokalita).
  V účte môže byť len jeden typ zdroja lokalít; namiesto profilu sa dá vybrať aj do 10 miest z Máp Google.
- **Reklama potom ukáže adresu, mapu a vzdialenosť** a môže sa zobraziť aj v Mapách Google a na YouTube.
- Na úrovni kampane sa dá výber lokalít zúžiť alebo vypnúť. Nastavenie kampane má prednosť pred účtom.
- Po prepojení over v `/ppc-audit` (bod 7.1), či nepribudli konverzné akcie Firemného profilu ako primárne.

### Telefonát, formulár, promo, cena

- **Telefonát:** jedno skutočné číslo, zapísané všade rovnako. Rozvrh obmedz na hodiny, keď niekto zdvihne, inak platíš za hovory do odkazovej schránky. Over, že účet má zapnuté prehľady hovorov (inak sa hovory z reklám nemerajú), akciu „Hovory z reklám“ s minimálnou dĺžkou hovoru, že sa nezdvojujú s telefonátom z webu a že sa počítajú „jedna“ (`operations/playbooks/ppc-audit-skill.md`, 7.2; `account_diagnostics.py`, kontrola 8). Telefonát z webu meraný len ako klik na číslo nie je hovor; kde meranie hovorov klient neumožní, platí dôvod a náhrada z briefu (`references/operations-tactics.md`, „Meranie hovorov“).
- **Formulár:** lead z neho nikdy neuvidí web. Navrhuj ho len pri klientoch, ktorí leady spracúvajú hneď, a dohodni, kam budú chodiť.
- **Promo:** nevymýšľaj naliehavosť. Použi len pri akcii, ktorá je aj na webe, a po jej skončení asset vypni.
  **Každé promo dostane koncový dátum** v deň konca akcie (nie neskôr) a termín odpojenia do `operations/terminy.csv`
  (`scripts/terminy.py add`). Promo po termíne zostáva pripojené a jeho stránka býva zrušená; `asset_coverage.py`
  ho hlási ako neaktuálne. To isté platí pre odkaz alebo popisok k akcii: daj mu koncový dátum, alebo doň nepíš
  rok ani názov sezóny, ktorý po akcii prestane platiť.
- **Cena:** pri variabilných cenách vynechaj, cena „od" bez kontextu vyvoláva nesprávne očakávanie.

## 3. Na ktorú úroveň čo patrí

| Úroveň | Čo sem patrí |
|---|---|
| **Účet** | Čo platí vždy: názov a logo firmy, všeobecné odkazy (Kontakt, Referencie, O nás), popisky o firme. |
| **Kampaň** | Čo patrí k téme: odkazy na podstránky danej služby, popisky k danej ponuke, úryvky s jej typmi. |
| **Reklamná skupina** | Len keď sa skupiny v kampani výrazne líšia podstránkami. Inak je to zbytočná údržba. |

Dve pravidlá, ktoré sa správajú odlišne (nápoveda Google Ads):

- **Odkazy na podstránky sa sčítavajú.** Účtové sa môžu zobraziť spolu s kampaňovými aj so skupinovými.
- **Popisky a štruktúrované úryvky sa prepisujú.** Užšia úroveň bráni zobrazeniu vyššej: skupina prebije kampaň, kampaň prebije účet, a stačí na to jediný asset. Sada na užšej úrovni preto musí byť úplná aj sama osebe, vrátane tých všeobecných. `asset_coverage.py` na to upozorní riadkom „užšia sada skrýva väčšiu vyššie“, keď je užšia sada pod cieľom a vyššie je väčšia. Jeden popisok pridaný do skupiny jej vypne všetky kampaňové.

## 4. Slovenské texty a redakčné pravidlá

- **Diakritiku používaj normálne.** Každý znak s diakritikou sa počíta ako jeden.
- **Píš prirodzene, nie Každé Slovo Veľkým.** Slovenčina veľké písmená v názvoch nepoužíva a pôsobí to cudzo: „Bezplatná obhliadka", nie „Bezplatná Obhliadka".
- **25 znakov je v slovenčine málo.** Pomáha vynechať sloveso, použiť číslo a podstatné meno: „Záruka 5 rokov", „Montáž do 7 dní".
- **Žiadne výkričníky ani symboly na upútanie pozornosti.** Pri odkazoch, popiskoch a úryvkoch ich zásady Googlu výslovne zakazujú. Nepovolené sú aj opakované znamienka, emoji, písmená nahradené číslami a rozostupy medzi písmenami.
- **Telefónne číslo do textu nepatrí.** Na to je asset Telefonát.
- **Tvrdenia musia sedieť s webom.** „Najlacnejší" či „č. 1" bez dôkazu na stránke nepíš.
- **Zdroj faktu pri každom navrhovanom texte.** Rovnaké pravidlo tvrdení ako pri RSA (skill
  `google-ads-rsa-copywriting`, sekcia 1): cena, percento, lehota, záruka, počet, „zadarmo“ a „24/7“ musia mať zdroj.
  V návrhu ho uveď značkou: `web` (stránka klienta s URL), `reklama` (bežiaca RSA), `asset` (asset, ktorý v účte už
  beží), `klient` (brief alebo potvrdenie od používateľa). Text bez zdroja označ **[overiť]** a zaraď do „Na doplnenie od
  klienta“; do účtu ide až po potvrdení.
- Pri SK účtoch, kde ľudia hľadajú aj po česky, zostávajú assety v jazyku kampane.

## 5. Automaticky vytvárané assety

Google vie na úrovni účtu sám generovať odkazy na podstránky, popisky a úryvky z webu a pri kampani obrázky a logo. Čo v účte naozaj beží, ukáže `asset_coverage.py` v časti „Kvalita assetov“: pripojenia so zdrojom „automaticky vytvorené“ po type a úrovni so zobrazeniami a klikmi za 30 dní. Postup:

- **Pozri si každý automatický asset, ktorý sa zobrazuje** (obrázok otvor cez adresu z výpisu). Čo sedí s ponukou a značkou, ponechaj. Čo je mimo ponuky, zo starej stránky alebo proti brand pravidlám z briefu, navrhni odstrániť a typ doplniť vlastným assetom.
- **Výkon je vodidlo, nie verdikt.** Automatický obrázok s vysokým CTR, ktorý ukazuje iný produkt, je stále zlý obrázok. Asset bez zobrazení netreba riešiť, kým sa nezačne zobrazovať.
- **Vypnutie automatiky** je nastavenie účtu (Assety → ponuka s tromi bodkami → Automaticky vytvárané assety na úrovni účtu). Pri klientoch s prísnymi brand pravidlami ho navrhni vypnúť, lebo texty nemá nikto pod kontrolou. Nastavenie samo skript nevidí, vidí len to, čo už vzniklo.

Stav automatiky podkladov pri Search, PMax a Demand Gen kampaniach rieši `/ppc-audit`, bod 8.3.

## 6. Nahratie do účtu

Platí pravidlo workspace: Claude navrhuje, používateľ schvaľuje. Najprv návrh v súbore, až po súhlase zápis.

1. Texty a URL zvaliduj v skripte ešte pred volaním API (dĺžky 25 / 35 / 25 znakov, 3 až 10 hodnôt úryvku).
2. Assety vytvor cez `AssetService` a pripoj cez `CustomerAssetService`, `CampaignAssetService` alebo `AdGroupAssetService` s príslušným `field_type`.
3. **Popisky, odkazy na podstránky a štruktúrovaný úryvok nahraj hotovou operáciou** `scripts/ads_ops.py popisky`,
   `podstranky` a `uryvky` (účet, kampaň alebo skupina; pri popiskoch a odkazoch aj dátum od–do). Dĺžky skontroluje
   sama, text, ktorý na tej úrovni už je, preskočí a bez `--apply` je to náhľad. Vlastný skript treba len na ostatné
   typy (telefonát, obrázky, promo, cena).
3a. Zápisový skript pre ostatné typy (telefonát s rozvrhom, obrázky) postav na `scripts/ads_write.py`: predvolene
   náhľad bez zápisu, zápis až s `--apply`.
4. Po zápise over výsledok opätovným spustením `asset_coverage.py`.
5. Zapíš zmenu do `clients/<klient>/log.md`.

## 7. Čítanie existujúcich assetov a ich výkonu

Texty, ktoré už bežia pri kampaniach:

```sql
SELECT campaign.name, campaign.status, campaign_asset.status, campaign_asset.field_type,
       asset.sitelink_asset.link_text,
       asset.sitelink_asset.description1, asset.sitelink_asset.description2,
       asset.callout_asset.callout_text, asset.structured_snippet_asset.header,
       asset.structured_snippet_asset.values, asset.final_urls
FROM campaign_asset
WHERE campaign_asset.status = 'ENABLED' AND campaign.status = 'ENABLED'
  AND campaign_asset.field_type IN ('SITELINK', 'CALLOUT', 'STRUCTURED_SNIPPET')
```

Polia použité vo `WHERE` musia byť aj v `SELECT`, inak API dotaz odmietne. Pre účtovú úroveň použi rovnaké
polia z `customer_asset`. Výkon assetov pridaj cez `metrics.impressions` a `metrics.clicks` s filtrom na dátum.

Pri hodnotení drž dve veci na pamäti: assety porovnávaj medzi sebou v rámci jedného typu, nie s reklamou bez nich, a kliknutie pripísané assetu je kliknutie na reklamu, pri ktorej sa asset zobrazil. Nízke čísla pri novom assete neznamenajú zlý asset, prahy z `operations/frameworks/core-ppc-reasoning.md` platia aj tu.

Nálezy pri bežiacich odkazoch na podstránky:
- **všetky odkazy kampane vedú na tú istú URL** (často domovskú stránku) alebo na stránku reklamy: odkaz má otvoriť
  inú stránku než reklama;
- **odkaz o inej službe**, než kampaň predáva (skopírovaný z inej kampane);
- **odkaz s aspoň 100 zobrazeniami a bez kliku** za 90 dní: preformulovať alebo vymeniť;
- odkaz na stránku reklamy, assety po koncovom dátume a automaticky vytvorené assety vypisuje `asset_coverage.py`
  (časť „Kvalita assetov“), netreba ich hľadať ručne;
- odkazy na úrovni účtu vypíš zvlášť, často nesú väčšinu zobrazení.
Nové ciele odkazov navrhuj len zo stránok, ktoré účet už používa alebo ktoré dá používateľ; URL nikdy neodhaduj a pred
nahratím nech používateľ potvrdí, že stránka žije.

## 8. Výstup pre používateľa

```markdown
# Assety — [klient], [kampaň alebo „účet"]

Stav pred návrhom: [výstup asset_coverage.py v dvoch vetách]

## Odkazy na podstránky ([úroveň])
| Text (znaky) | Popis 1 (znaky) | Popis 2 (znaky) | URL | Zdroj |
|---|---|---|---|---|
| Klimatizácie (12) | Do bytu aj do domu (18) | Obhliadka zadarmo (17) | https://… | web |

## Popisky ([úroveň])
- Záruka 5 rokov (14) [klient]
- Montáž do 7 dní (15) [overiť]

## Štruktúrované úryvky ([úroveň])
- **Služby:** Zameranie (9), Montáž (6), Servis (6), Poradenstvo (11)

## Názov, logo, obrázky
- [čo je pripravené, čo treba dodať, podmienky]

## Na doplnenie od klienta
- [telefón a hodiny, overenie inzerenta, fotky…]
```

Pri každom texte uveď počet znakov a zdroj faktu (`web`, `reklama`, `asset`, `klient`, inak `[overiť]`). Čo prekračuje limit, označ a navrhni skrátenie. Technické pojmy klientovi vysvetli jednou vetou.

## 9. Časté chyby

- **Jeden odkaz na podstránku.** Pod dva sa nezobrazí žiadny.
- **Kampaňové popisky s tromi položkami**, keď účtových je osem. Kampaňové tie účtové vyradia a reklama je chudobnejšia než predtým.
- **Odkazy vedúce na tú istú stránku** s iným textom.
- **Popisky skopírované z nadpisov RSA.** Reklama potom hovorí to isté dvakrát.
- **Úryvky s hodnotami, ktoré na webe nie sú.**
- **Názov a logo bez overenia inzerenta.** Asset je v účte, ale nezobrazuje sa.
- **Obrázok s logom alebo textom cez fotku.** Zamietnutie do pár minút.
- **Telefonát bez rozvrhu** pri firme, ktorá po piatej nezdvíha.
- **Assety nahraté bez kontroly URL.** Odkaz na 404 je zaplatený klik do prázdna.
- **Promo bez koncového dátumu.** Po akcii beží ďalej a vedie na zrušenú stránku.
- **Odkaz na stránku, na ktorú vedie reklama.** Klik naň nikam ďalej nevedie.

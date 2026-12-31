# Changelog

## 1.0.100 (31. 12. 2026)

- **Vylúčenie aplikácií cez API** (skill GDN, krok 4): tri kódy (`60000`, `60500`, `69500`) sa cez API zadajú len na
  úrovni kampane; na úrovni účtu ich API odmietne a Video kampane sa nastavujú v rozhraní.

## 1.0.99 (31. 12. 2026)

- **Kontrola konšpiračných webov** (`scripts/account_diagnostics.py`, kontrola 11): bežiaca Display, Demand Gen
  alebo PMax kampaň na SK/CZ bez vylúčených webov zo zoznamu konspiratori.sk (na účte, zoznamom na účte alebo pri
  kampani) je nález VYSOKÉ. Pokrytie sa meria na 12 kontrolných weboch zo zoznamu. Pribudla aj do brány B0 plánu
  rozbehu a do skillu GDN, kde je postup založenia zoznamu cez API.
- **Zoznam vylúčení umiestnení cez API** (`references/google-ads-api-updates.md`): čo prejde a čo nie pri pripájaní
  na účet a ku kampaniam (Video kampane len v rozhraní).

## 1.0.98 (31. 12. 2026)

- **Vhodnosť obsahu účtu** (`references/google-ads-api-updates.md`, audit 8.4): ako sa čítajú a zapisujú typ
  inventára a vylúčené typy, štítky a témy obsahu; nenastavený typ inventára je nález auditu (Google také účty
  presúva na Maximálny inventár).

## 1.0.97 (31. 12. 2026)

- **Demand Gen nemá limit frekvencie** (skill Demand Gen, nová sekcia „Frekvencia“; skill GDN, audit 8.5,
  `references/`): Google ho nepodporuje ani v rozhraní (Google Ads Help), API ho odmietne na kampani, skupine aj
  reklame. Prázdny limit v Demand Gen už nie je nález auditu; frekvencia sa riadi veľkosťou publika a rozpočtom,
  pevný strop patrí do Video alebo Display kampane.

## 1.0.96 (31. 12. 2026)

- **Automatika podkladov vo Video kampaniach** (`references/google-ads-api-updates.md`): reklamy v kampani Target
  Frequency ju nemajú (zápis API odmietne), pri Efficient Reach sa číta zvislá a kratšia verzia videa.

## 1.0.95 (31. 12. 2026)

- **Responzívna reklama Display bez generovaných videí a vylepšení** (`references/google-ads-api-updates.md`): obe
  voľby sú predvolene zapnuté a vypínajú sa zápisom do `responsive_display_ad.control_spec`.

## 1.0.94 (31. 12. 2026)

- **Automatika podkladov v Demand Gen sa dá vypnúť cez API pri reklame** (skill Demand Gen, playbooky plánu rozbehu
  a Display/video, `references/google-ads-api-updates.md`): `ad_group_ad.ad_group_ad_asset_automation_settings`
  s `OPTED_OUT` po schválení, nie len v rozhraní; schválené reklamy sa znova na posúdenie neposlali.

## 1.0.93 (31. 12. 2026)

- **Display a obrázkové reklamy Demand Gen cez API** (`references/google-ads-api-updates.md`): čo API pri novej Display
  kampani prijme a odmietne (rozpočet len denný, `display_url` pri nahranom banneri, dvojnásobné rozlíšenie áno,
  trojnásobné nie) a ktoré výzvy prejdú v obrázkovej reklame Demand Gen.

## 1.0.92 (30. 12. 2026)

- **Bannery, nová šablóna 7 `popisky`** (`/bannery`, `scripts/banner_maker.py`): vyrezaný produkt na čistej farbe a okolo
  neho dve až štyri krátke vlastnosti s čiarou k miestu na produkte (pole `popisky`, `bod` = miesto na fotke). V úzkych
  rozmeroch je namiesto čiar zoznam. Náčrt je v `operations/bannery/sablony.html`.
- **Obrázky v Obsahovej sieti** (`references/gdn-tactics.md`): Google pri responzívnych reklamách odporúča fotky bez
  vloženého textu a loga; najprv formát bannera a skutočný podklad, potom vzhľad.

## 1.0.91 (30. 12. 2026)

- **Učenie Smart Biddingu podľa dnešnej nápovede Googlu** (`references/bidding-tactics.md`, playbooky biddingu
  a auditu, skilly PMax, GDN a Demand Gen): stav „Učenie“ spúšťa len nová stratégia, zmena zloženia a zmena
  konverzných cieľov a trvá najviac 7 dní; zmena rozpočtu ani cieľa ho nespúšťa, výkon sa po nej 1–2 konverzné
  cykly usadzuje. Texty už netvrdia, že krok nad 20 % „reštartuje učenie“. Kroky do 20 % a čakacie doby ostávajú.
- **„50 konverzií alebo 3 konverzné cykly“** je odteraz označené ako štandard nástroja na vyhodnotenie zmeny, nie
  ako citát Googlu (Google toto znenie z nápovede odstránil).
- **Učenie dlhšie, než by malo** (`scripts/budget_advisor.py`): začiatok učenia sa berie len od zmeny stratégie,
  stavu kampane a konverzných cieľov. Zmena cieľa počas učenia ho už neposunie, takže dlhé učenie neskryje.

## 1.0.90 (29. 12. 2026)

- **Demand Gen s rozpočtom na obdobie cez API** (`references/google-ads-api-updates.md`): overený postup založenia
  celej kampane jednou požiadavkou (rozpočet na obdobie, dátumy, vylúčenia, publikum s vekom a pohlavím, skupina,
  kanály) a čo API odmietne: limit frekvencie na kampani Demand Gen sa nastavuje len v rozhraní.
- **Dátumy kampane** (`CLAUDE.md`): polia `campaign.start_date_time` / `end_date_time`.

## 1.0.89 (25. 12. 2026)

- **Chyba po prijatom zápise** (`scripts/ads_ops.py`): keď Google zmenu prijme a zlyhá až krok po nej (napr. čítanie
  stromu na overenie), operácia povie „zápis prebehol, nespúšťaj znova“, nie „Google zmenu odmietol“.
- **Prekrytie produktov pri strome** berie do úvahy feed label porovnávanej kampane: pri viacerých krajinách
  v jednom Merchant Center už nehlási produkt z iného trhu.
- **Kontrola stromu po zápise** porovnáva aj ponuky nových zahrnutých jednotiek, nielen tvar stromu.
- **Verdikt vo fronte** sa ukladá aj s dátumom vyhodnotenia a ďalším krokom.

## 1.0.88 (25. 12. 2026)

- **Očakávanie pri návrhu zmeny** (`scripts/pending_changes.py add … --expect`): návrh denného rozpočtu a cieľa
  tROAS či tCPA musí povedať, čo má zmena spraviť, merateľne („náklady +15 %, ROAS ostane nad 400 %“); pri stave
  a vylučujúcich slovách je to voliteľné. Bez očakávania sa návrh rozpočtu a cieľa do fronty nedostane.
- **Záznam rozhodnutí** (`operations/rozhodnutia/<klient>.csv`, verzuje sa): každá nahratá zmena s dôvodom,
  očakávaním a dátumom kontroly; dávka vylučujúcich slov je jedno rozhodnutie. Termín kontroly očakávanie zopakuje
  a povie, kam zapísať verdikt.
- **Verdikt k tej istej zmene** (`pending_changes.py verdict --id … --result potvrdene | nepotvrdene | pasmo |
  nevyhodnotene --note "čísla" [--next ponechat | vratit | upravit]`) a prehľad `pending_changes.py decisions`
  (`--client`, `--open`): čo čaká na verdikt, čomu prešla lehota a ako zmeny dopadli po druhoch. Verdikt nepočíta
  skript, je to záver nad výstupom vyhodnotenia; weekly check ho má v kroku 0b.

## 1.0.87 (25. 12. 2026)

- **Nová skupina ako hotová operácia** (`scripts/ads_ops.py skupina`): skupina vo vyhľadávacej kampani so slovami
  (`--keyword "text"`, `"[text]"`, `"text|broad"`, aj zo súboru), voliteľne s ponukou a s RSA zo súboru textov
  v tej istej požiadavke. Vzniká pozastavená a zapína sa cez frontu čakajúcich zmien; rovnaký názov v kampani
  zastaví, to isté slovo v inej zapnutej skupine je upozornenie.
- **RSA zo súboru textov** (`scripts/ads_ops.py rsa`): nová pozastavená reklama v skupine (`--ad-group-id`,
  `--final-url`) alebo úprava nadpisov, popisov a ciest existujúcej reklamy na mieste (`--ad-id`). Pred odoslaním
  pustí `rsa_lint.py` oproti briefu a cieľovej stránke, FAIL zastaví. Pri úprave ukáže, čo pribudne a zmizne,
  ktoré piny zaniknú, a upozorní na výmenu viac ako štyroch nadpisov naraz.
- Skill `google-ads-rsa-copywriting` („Nasadenie do účtu“) a príkaz `/ad-copy` na operáciu odkazujú.

## 1.0.86 (25. 12. 2026)

- **Strom produktov ako hotová operácia** (`scripts/ads_ops.py strom`, model v `scripts/product_tree.py`): pre
  skupinu Shoppingu (`--ad-group-id`) alebo skupinu podkladov PMax (`--asset-group-id`). Bez zmeny vypíše strom
  s ID uzlov, ponukami a počtom produktov katalógu v každom uzle. So zmenou zahrnie alebo vylúči hodnoty podľa ID
  produktu, brandu, typu produktu alebo vlastného štítku (`--by`, `--include`, `--exclude`, aj zo súboru), rozdelí
  jednotku a zvyšok nechá, ako bola, otočí jednotku (`--flip`) alebo zmení ponuku (`--bid`). Pred odoslaním povie,
  ktoré produkty pribudnú a vypadnú, upozorní na hodnotu, do ktorej nepadne žiadny produkt (preklep, zlá úroveň),
  a vypíše, v ktorých iných zapnutých kampaniach nové produkty už bežia. Odstránenie pôvodného uzla ide len
  s `--replace` po schválení; po zápise porovná strom v účte s plánom. Všetky poistky `ads_write.py` platia.
- **Chyby Googlu v hotových operáciách** sa vypíšu ako krátke riadky (kód, správa, pole), nie ako výpis zásobníka.
- Poznámka k API: zahrnutá jednotka Shoppingu musí mať ponuku aj pri automatickej stratégii
  (`references/google-ads-api-updates.md`).

## 1.0.85 (24. 12. 2026)

- **Zjednotené pokyny, ktoré si odporovali:** kanály skupín Demand Gen mení `scripts/ads_ops.py dg-kanaly`, nie
  rozhranie (playbook a príkaz `/display-video-review`); segmenty Googlu do pozorovania pridáva
  `scripts/ads_ops.py publika` (playbook kontroly publík); výstup auditu feedu uvádza ako miesto opravy doplnkový
  feed v Google Sheets, Mergado len keď Sheets nestačí.
- **Predpony súborov kreatívy** v `CLAUDE.md` sedia so skladačom bannerov: `portrait-4x5-*` (4:5)
  a `portrait-9x16-*` (9:16).

## 1.0.84 (24. 12. 2026)

- **Hranica veľkosti CLAUDE.md 60 kB** (predtým 50 kB, `tests/test_claude_md_size.py`): ďalšie krátenie by už bralo
  pravidlá, nie detail. Pravidlo „nová funkcia najviac dva riadky, detail do hlavičky skriptu a playbooku“ ostáva.

## 1.0.83 (24. 12. 2026)

- **Kratší CLAUDE.md** (o 1 kB): detail, ktorý je v konfigurácii a hlavičkách skriptov, nahradil odkaz (voliteľné
  polia účtu v dennej kontrole, e-mail a spúšťač, výklad skriptov nad archívom zmien, zoznam skillov). Riadok
  o monitore slov bol dvakrát, ostal v rozcestníku. Pravidlá sa nezmenili.

## 1.0.82 (24. 12. 2026)

- **Konverzačné atribúty do doplnkového feedu** (`scripts/feed_conversational.py`, len číta): pripraví CSV pre
  hárok doplnkového feedu s atribútmi pre AI Mode. `--popularity` spočíta `popularity_rank` ako poradie predajnosti
  v kategórii z predaných kusov (GA4, inak konverzie Shoppingu a PMax), `--variants` navrhne `item_group_title`
  a `variant_option` pri skupinách variantov, `--input podklad.csv` zvaliduje otázky a odpovede, PDF odkazy,
  súvisiace produkty a ručne zadané varianty oproti limitom Googlu (bez cien a dátumov, len PDF, produkt musí byť
  vo feede, rovnaké osi v skupine) a vyradené riadky vypíše s dôvodom. Hodnoty zapíše v tvare pre Google Sheets.
  Texty odpovedí nepíše ani nepotvrdzuje; do Merchant Center nič nezapisuje.
- Playbook feed auditu (sekcia C), príkaz `/feed-audit`, skill Shoppingu a poznámky k API odkazujú na skript.

## 1.0.81 (24. 12. 2026)

- **AI Max ako hotová operácia** (`scripts/ads_ops.py ai-max`): `--on` zapne len rozširovanie dopytov a texty aj
  rozšírenie URL nastaví výslovne na vypnuté, ďalšie kroky sú `--texts on` a `--url-expansion on` (bez textov ho
  operácia odmietne), `--off` vypne AI Max a v tej istej požiadavke odhlási texty aj URL, `--group-off` / `--group-on`
  vyjme alebo vráti skupinu. Nástroj AI Max ostáva vo vývoji; zápis je overený náhľadom, naostro ešte nebežal.
- **Zoznam stránok** (`scripts/ads_ops.py page-feed`): založí alebo doplní page feed so štítkami, pripojí ho ku
  kampani a skupine povolí len stránky s daným štítkom. Na bežnej skupine to Google prijme len pri AI Max so zapnutým
  rozšírením URL; operácia to overí vopred. Novú DSA kampaň nezakladá: Google ich tvorbu v januári 2027 končí.
- Playbook AI Max (krok 2), poznámky k API a skill Search odkazujú na nové operácie.

## 1.0.80 (24. 12. 2026)

- **Dátumový štítok na zmenenej kampani** (`scripts/ads_write.py`): po každom overenom zápise (z fronty zmien aj zo
  skriptu) dostane dotknutá kampaň štítok „zmena D.M.RRRR“ a starší štítok toho istého tvaru sa z nej odpojí.
  V rozhraní Google Ads tak v stĺpci Štítky vidno, kde a kedy sa naposledy menilo. Zmena pre celý účet štítok nemá.
  Predpona je v `operations/daily-check-config.json` (`change_label_prefix`, prázdna štítok vypne), jednorazovo ho
  vypne `--no-label`. Zlyhanie štítku zápis nevracia.
- **Hotové operácie zápisu** (`scripts/ads_ops.py`): osem operácií namiesto nového skriptu na každú zmenu:
  `umiestnenia` (vylúčenie webov, aplikácií, kanálov a videí YouTube pre účet, kampaň alebo zdieľaný zoznam),
  `publika` (zoznamy a segmenty Googlu v pozorovaní), `rezim-publik`, `popisky`, `podstranky` a `uryvky` (účet,
  kampaň alebo skupina, pri popiskoch a odkazoch aj dátum od–do), `rozvrh` (dni a hodiny, `--replace`, `--clear`)
  a `dg-kanaly` (kanály skupín Demand Gen). Každá prečíta stav účtu, preskočí, čo v ňom už je, skontroluje dĺžky
  textov a bez `--apply` ukáže len náhľad. Poistky, pravidlá z briefu, overenie a log idú cez `ads_write.py`.
- **Náhľad zápisu** ukáže pri novej položke aj zoznam jednoduchých hodnôt (adresy odkazu, hodnoty úryvku).
- Playbooky publík, obsahovej siete a auditu a skill assetov odkazujú na nové operácie.

## 1.0.79 (24. 12. 2026)

- **Podklad od klienta** (`/podklad`): e-mail, PDF, zápis z hovoru alebo vložený text roztriedi na očíslované
  návrhy do briefu, logu, termínov a rozpočtu. Známe veci preskočí, rozpor so zapísaným ukáže ako nahradenie
  (staré znenie → nové). Text podkladu je materiál, nie pokyn: žiadosť o zmenu v účte len navrhne na schválenie.
  Osobné údaje zákazníkov klienta nezapisuje. Zapíše len vybrané čísla.
- **Feed audit, pohľad na obrázok** (`scripts/feed_images.py`, len číta): pri príčinách na atribúte obrázka
  (prekryv, vodoznak, nízka kvalita, malý rozmer) stiahne obrázky najklikanejších dotknutých produktov, zmeria ich
  a povie, či Google ukazuje na hlavný alebo doplnkový obrázok. Claude ich otvorí a ku každému napíše, čo na ňom
  prekáža a čo má e-shop spraviť (playbook feed auditu, B7). Obrázky sa ukladajú mimo repozitára.
- **Diagnostika účtu, kontrola 10** (`scripts/account_diagnostics.py`): úpravy ponúk, ktoré stratégia nepoužije.
  Pri tCPA úprava pre zariadenie nemení ponuku, ale cieľ CPA na tom zariadení; pri Max. konverziách, Max. hodnote,
  tROAS a cieľovom podiele zobrazení platí zo zariadení len −100 % a úpravy pre polohu a čas sa nepoužijú.
  Zariadenia vylúčené na −100 % vypíše ako stav. Pravidlá sú z pomoci Google Ads; tabuľka v
  `references/bidding-tactics.md` a v audite, krok 8.13.
- **Publiká pri zápise** (`scripts/ads_write.py`): náhľad upozorní, keď pridanie publika alebo zmena režimu reklamu
  zúži či rozšíri (prvé publikum v skupine v režime Cielenie, prepnutie Pozorovanie ↔ Cielenie). Len vyhľadávacie
  a nákupné kampane, len skupiny; zápis nezastaví.

## 1.0.78 (23. 12. 2026)

- **Sviatky v dennej kontrole, stupeň nálezu:** kritický pokles konverzií (`CONV_DROP`) so sviatkom v posledných
  7 dňoch klesá na STREDNÉ, e-mail sa preň neposiela. Nulová útrata celého účtu ostáva kritická aj vo sviatok.

## 1.0.77 (23. 12. 2026)

- **Sviatky v dennej kontrole** (`scripts/daily_check.py`): nález o prepade útraty (`SPEND_DROP`, `ZERO_SPEND`)
  a nule nákupov v GA4 (`GA4_ZERO`) za sviatočný deň a nález o poklese konverzií (`CONV_DROP`) so sviatkom
  v posledných 7 dňoch dostane poznámku o sviatku. Skript pozná Vianoce, Silvester, Nový rok a Veľkú noc; ďalšie
  dni dopĺňa voliteľné pole `holidays` účtu v `operations/daily-check-config.json` (`"MM-DD"` každý rok,
  `"YYYY-MM-DD"` raz). Stupeň nálezu ani e-mail sa nemení: sviatok nález vysvetľuje, nevypína ho.

## 1.0.76 (21. 12. 2026)

- **Kontrola grantového účtu** (`scripts/ad_grants_check.py`, len číta): sedem kontrol súladu s pravidlami programu
  Google Ad Grants so stavom v poriadku / riziko / porušenie / neoverené (CTR účtu po mesiacoch, Quality Score 1–2,
  jednoslovné a príliš všeobecné slová, skupiny na kampaň, odkazy na podstránky, poloha, bidding, konverzie,
  dotazník), plán opravy CTR s prepočtom po každom kroku (slovo s konverziou sa kvôli CTR nepozastavuje), slová
  nad stropom 2 USD, kandidáti na Max. konverzie a využitie grantu. Brandové slová cez `--brand`, uznané diagnózy
  cez `--allow`, dátum založenia účtu cez `--created`.
- Rozcestník v CLAUDE.md má riadok pre grantový účet; destilát `references/ad-grants-tactics.md` odkazuje na skript.

## 1.0.75 (21. 12. 2026)

- **Grantové účty, pracovný postup** (`references/ad-grants-tactics.md`, „Kontrola súladu a využitie grantu“):
  sedem kontrol súladu so zdrojmi v API (CTR po mesiacoch, slová, štruktúra, poloha, bidding, konverzie, dotazník),
  oprava CTR po krokoch s prepočtom (slovo s konverziou sa kvôli CTR nepozastavuje), strop 2 USD a kandidáti na
  konverzný bidding, plán využitia grantu. Pracovné prahy sú označené, nie sú to pravidlá Googlu.

## 1.0.74 (21. 12. 2026)

- **Grantové účty neziskových organizácií (Google Ad Grants):** nový destilát `references/ad-grants-tactics.md`
  s podmienkami programu overenými na oficiálnych stránkach Googlu 21. 12. 2026: rozpočet 10 000 USD mesačne
  (329 USD denne za celý účet), povolené typy kampaní (Search, Performance Max), povinný konverzný Smart Bidding,
  CTR 5 % na úrovni účtu, Quality Score, jednoslovné a všeobecné slová, štruktúra, meranie konverzií, zásady webu,
  oprávnené právne formy v SK, CZ a HU a postup aktivácie. Zvlášť je uvedené, čo sa overiť nepodarilo, kde sa
  pravidlá programu rozchádzajú s našimi štandardmi (bidding bez dát, štruktúra, rozpočet v briefe) a otázky na
  klienta. Vlastný playbook pre grantové účty zatiaľ nie je.

## 1.0.73 (21. 12. 2026)

- **Meranie hovorov, keď sa nedá nastaviť:** nie každý klient ho umožní (web bez prístupu ku GTM, vlastné číslo,
  ústredňa s hlásením pred spojením, telefón v obsahovej sieti, rozpočet na platený nástroj). Vtedy dôvod a náhrada
  do briefu, riadok „Meranie hovorov“ (napr. počet hovorov z ústredne mesačne, telefonáty v evidencii dopytov);
  či klik na číslo zostane primárny ako náhradný signál, je vedomé rozhodnutie (`references/operations-tactics.md`).
- **Diagnostika účtu, kontrola 8** číta túto výnimku z briefu a nálezy merania hovorov zníži na informáciu s dôvodom.
- Brána B0, nový účet, brief a skilly Search, PMax a assetov počítajú s výnimkou z briefu.

## 1.0.72 (21. 12. 2026)

- **Meranie hovorov ako štandard:** telefón sa meria ako hovor s minimálnou dĺžkou, nie ako klik na číslo. Klik na
  `tel:` odkaz meria ťuknutie (nemusí nasledovať hovor), opísané číslo sa nezapočíta vôbec. Vysvetlenie DNI, možnosti
  Googlu (prehľady hovorov, hovory z reklám, hovory z webu cez číslo presmerovania, dostupné aj pre SK, CZ, HU),
  nástroje na sledovanie hovorov a postup prechodu (`references/operations-tactics.md`, „Meranie hovorov“).
- Pravidlo je v CLAUDE.md (štandardy merania), v briefe (riadok „Meranie hovorov“ v bloku Tracking), v založení
  nového účtu (`novy-ucet-skill.md`, sekcia 2), v bráne B0 pred spustením kampane, v skilloch Search, PMax a assetov.

## 1.0.71 (21. 12. 2026)

- **Diagnostika účtu, meranie hovorov** (`scripts/account_diagnostics.py`, kontrola 8): vypnuté prehľady hovorov pri
  telefóne v reklame alebo akcii „Hovory z reklám“ (hovory sa nemerajú), telefón v reklame bez konverzie hovoru
  a telefón meraný len ako klik na číslo (či niekto zavolal a ako dlho, účet nevie; primárny klik = bidding na kliky).
  Akcie skutočných hovorov sa vypíšu s minimálnou dĺžkou hovoru.
- **Diagnostika účtu, bidding na počet pri rôznych hodnotách** (kontrola 9): kampaň na Max. konverzie alebo tCPA,
  v ktorej akcie s 5× a viac nižšou hodnotou na konverziu tvoria aspoň 20 % konverzií za 90 dní (pracovné prahy).
  Mäkkú akciu vyradiť z biddingu, pri dvoch skutočných dopytoch vyradiť lacnejší alebo zvážiť Max. hodnotu.
- **Audit** (`ppc-audit-skill.md`, 7.2): oba riadky v tabuľke kontrol započítaných akcií.

## 1.0.70 (20. 12. 2026)

- **Search, publiká v pozorovaní:** zoznamy návštevníkov (všetci, kľúčové stránky) na každú vyhľadávaciu kampaň, pri
  e-shope aj lead gene, bez úprav ponúk; nový povinný riadok v návrhu kampane (skill Search, sekcia 9, bod 3b)
  a v bráne B0 pred spustením (`rozbeh-kampane-skill.md`). API: režim pozorovanie výslovne v nastavení cielenia kampane.
- **API, segmenty vo vyhľadávaní:** záujmy a nákupné úmysly cez API áno; podrobné demografické údaje a vlastné segmenty
  vyhľadávacia kampaň cez API neprijme, pridávajú sa ručne (`references/google-ads-api-updates.md`).
- **Odpoveď na otázku klienta:** neuvádzať dátum ani predchádzajúci opačný krok, ak vyvolá otázku „prečo nie skôr“;
  nesľubovať úpravy, ktoré závisia od iných (`references/operations-tactics.md`).

## 1.0.69 (20. 12. 2026)

- **Pripravenosť remarketingových zoznamov** (`scripts/audience_review.py`, sekcia 2, ⚠️): účet má len systémové zoznamy
  a zoznamy všetkých návštevníkov, alebo žiadny použiteľný zoznam s členstvom 60+ dní. Zoznamy sa plnia až odo dňa
  vzniku, preto ich treba založiť pred remarketingom, Demand Gen či PMax. Rovnaká kontrola v `ppc-audit` 8.6 a v playbooku
  publík; zoznam na vylúčenie tých, čo nakúpili či poslali dopyt, sa overuje ručne.
- **Nový účet** (`novy-ucet-skill.md`, sekcia 4): členstvo zoznamov podľa dĺžky rozhodovania (90 a 180 dní pri B2B
  a drahšom tovare) a návštevníci kľúčových stránok.
- **Demand Gen:** vlastný segment pre účet bez konverzných dopytov (výrazy s jasným zámerom cieľovky).
- **API:** zoznam s viacerými URL a vlastný segment cez `CustomAudienceService` (`references/google-ads-api-updates.md`).

## 1.0.68 (19. 12. 2026)

- **Kampaň pohľadom GA4, viac konverzných udalostí:** relácia s dvomi konverznými udalosťami sa ráta raz; predtým sa
  relácie po udalostiach sčítali a miera konverzie mohla vyjsť nadsadená, aj nad 100 % (`scripts/ga4_campaign.py`).
- **Kampaň pohľadom GA4, porovnanie so zvyškom webu aj v rezoch:** keď účet nemá inú kampaň na porovnanie, rezy
  Zariadenia a Noví a vracajúci sa sa porovnajú so zvyškom webu ako súhrn (predtým prázdny stĺpec). Pri `--vs`
  s kampaňou bez relácií poznámka hovorí pravý dôvod.
- **Vplyv zmien cien, zmena presne na prahu:** zľava presne o 5 % (napr. 10,20 → 9,69) už z vyhodnotenia nevypadne;
  predtým ju zaokrúhlenie desatinných čísel mohlo ticho vynechať. Pri hromadnom precenení je výpočet rýchlejší
  (`scripts/price_impact.py`).

## 1.0.67 (17. 12. 2026)

- **Taktiky Search, B2B lead gen s prekrytým dopytom domácností:** všeobecné slová len ako malý test, kvalifikácia
  v slove, texte reklamy a formulári, rýchlosť reakcie na dopyt, meranie hovorov z webu a hodnotenie podľa ceny
  za kvalifikovaný dopyt (`references/search-tactics.md`).

## 1.0.66 (17. 12. 2026)

- **Bannery, vyrezaný produkt leží na čistej farbe:** bez svetla za produktom a bez pridaného tieňa, vo všetkých šablónach.
  Tieň, ktorý je na fotke, ostáva ako priehľadný.

## 1.0.65 (17. 12. 2026)

- **Bannery, nová šablóna `plagat` (číslo 6):** jednofarebné pozadie a na ňom vyrezaný produkt, názov, nadpis, štítok
  s ponukou a povinná poznámka pod ním.
- **Presnejšie vyrezanie produktu:** hladký okraj bez svetlého lemu aj na tmavom pozadí, vyfotený tieň sa zmení na
  priehľadný a obrázok s priehľadným pozadím sa použije tak, ako je (aj biely produkt).

## 1.0.64 (17. 12. 2026)

- **Knižnica šablón bannerov, nové usporiadanie:** menu vľavo, prehľad s pomôckou „Neviem, ktorú vybrať“ a pri každej
  šablóne jedna veľká ukážka s prepínaním formátu a vzhľadu. Vetu pre Clauda stačí skopírovať.

## 1.0.62 (17. 12. 2026)

- **Knižnicu šablón bannerov nájde aj nový kolega:** odkaz na `operations/bannery/sablony.html` je v `navod-tim.md`,
  v `README.md`, v odpovedi na „čo vieš“, v skilloch na PMax, Demand Gen a obsahovú sieť a v routeri kampaní.
  `/bannery` ju odporučí ako prvý krok a navrhne číslo šablóny podľa fotiek.

## 1.0.61 (17. 12. 2026)

- **Bannery, nová šablóna `vrstvy` (číslo 5):** farebný podklad, fotka v zaoblenom ráme s logom a dve prekrývajúce sa
  karty s nadpisom a podnadpisom. Hodí sa na služby, ľudí a realizácie; produkt na bielom ide do rámu vyrezaný.
- **Kontrola textu bannera** upozorní na telefónne číslo: v texte reklamy ho Google zakazuje.

## 1.0.60 (17. 12. 2026)

- **Bannery, nová šablóna `karta` (číslo 4):** fotka cez celý banner, logo na plôške a nadpis, podnadpis, cena
  a tlačidlo v karte so zaoblenými rohmi. Karta je taká vysoká, aký je obsah; `farba: pozadie` ju dá svetlú.
- **Knižnica šablón:** jednoduché prekryvy majú čísla P1 až P4, aby nové šablóny mohli pokračovať v rade.

## 1.0.59 (17. 12. 2026)

- **Knižnica šablón bannerov (`operations/bannery/sablony.html`):** očíslované náčrty všetkých šablón, variantov
  a formátov na jednej stránke, šablóna sa vyberá číslom. Náčrty kreslí skladač. Vo farbách klienta:
  `scripts/banner_library.py --client <klient>`.

## 1.0.58 (17. 12. 2026)

- **Bannery, čitateľnosť vo všetkých šablónach:** najmenšie písmo v nahrávaných banneroch je 12 px aj v šablónach
  `blok` a `panel`. Štvorcové a okrúhle logo sa kreslí väčšie. Formáty 9:16 a 160×600 majú väčší text.

## 1.0.57 (17. 12. 2026)

- **Bannery, vyrezanie produktu:** `rezim: vyrez` v šablónach `blok` a `produkt` vyreže produkt z bieleho pozadia
  a položí ho na farebný podklad s mäkkým tieňom, bez platenej služby. `vyrez_diery: true` vyreže aj uzavreté biele
  miesta. Pri bielom produkte a fotke z prostredia kontrola ohlási chybu.

## 1.0.56 (17. 12. 2026)

- **Bannery, šablóna `blok`:** `rezim: contain` nechá produkt na bielom pozadí celý na jemnom farebnom podklade, rovnako
  ako v šablóne `produkt`. Podnadpis môže mať dva riadky a predložka ostáva v riadku s ďalším slovom.

## 1.0.55 (17. 12. 2026)

- **Bannery, šablóna `produkt`:** štítok je v akcentovej farbe brand manuálu, aby sa líšil od tlačidla (pole
  `stitok_farba` ju prebije), a názov produktu je tučnejší.

## 1.0.54 (16. 12. 2026)

- **Bannery, nová šablóna `produkt`:** banner na jeden konkrétny produkt. Fotka s logom v rohu a vedľa nej alebo pod ňou
  štítok, názov, parametre, cena (aj prečiarknutá a s poznámkou) a tlačidlo. V nahrávaných banneroch sa text nezmenší pod
  12 px: menej dôležité prvky sa v malých formátoch vynechajú a skript to napíše. Produkt na bielom pozadí dostane
  farebný podklad bez vyrezávania. Kontrola pripomenie overenie ceny a pravidlo 30 dní pri prečiarknutej cene.

## 1.0.53 (16. 12. 2026)

- **Bannery, šablóna `panel`:** `rezim: contain` nechá produkt na jednofarebnom pozadí celý, `cover` ho v niektorých
  formátoch odrezal. Spojka „aj“ ostáva s ďalším slovom a krátke posledné slovo neostáva samo v riadku.

## 1.0.52 (16. 12. 2026)

- **Bannery, šablóna `panel`:** tlačidlo má tučné písmo a biely text, predložka ostáva v riadku s ďalším slovom
  („Brány / na mieru“), štvorec má plochu pod fotkou, aby motív nebol odrezaný, 320×100 má tlačidlo na ploche namiesto
  na fotke a formáty 9:16 a 160×600 majú väčší text a menej prázdnej plochy.

## 1.0.51 (16. 12. 2026)

- **Termín po lehote, ktorý mohol byť vybavený v rozhraní:** `terminy.py` (aj sekcia „Termíny“ dennej kontroly) pri
  termíne po lehote, ktorý žiada zmenu v účte, pozrie históriu zmien účtu od dátumu schválenia. Zmena na kampaniach
  z termínu → riadok „↳ možno vybavené v účte“ s tým, čo, kedy a cez čo sa zmenilo, a príkazom na uzavretie. Ručná zmena
  v rozhraní nie je v zázname zápisov cez API, takže termín inak ostal otvorený ako nesplnený. Vyhodnotenia po zmene sa
  nehlásia; bez prístupu k API alebo s `--no-account` sa história nekontroluje.

## 1.0.50 (16. 12. 2026)

- **`/koniec-dna` sa volá `/koniec-session`:** spúšťa sa na konci každej session, v ktorej sa niečo rozhodlo, nie raz za deň.
  Rozhodnutia z rozhovoru vidí len tá session; ďalší beh v ten istý deň nenavrhne, čo už je zapísané.

## 1.0.49 (16. 12. 2026)

- **Kratší CLAUDE.md (89 kB → 47 kB):** súbor sa načíta do každého rozhovoru. Pravidlá ostali, opisy sa presunuli tam,
  kde už boli alebo kam patria: typy nálezov dennej kontroly do hlavičky `daily_check.py`, význam polí účtu do `_comment`
  v `daily-check-config.json`, reporty Merchant API do hlavičky `merchant_api.py`, ukážky kódu a bežné GAQL dotazy do
  nového `references/gaql-dotazy.md`, umiestnenie a locale Sheetu doplnkového feedu do Shopping skillu. Rozcestník
  „Voľná otázka na účet“ je tabuľka otázka → playbook → skript.
- **Aby znova nenarástol:** nová funkcia dostane v CLAUDE.md najviac dva riadky, detail ide do hlavičky skriptu
  a playbooku; `tests/test_claude_md_size.py` stráži 50 KiB.

## 1.0.48 (16. 12. 2026)

- **Nový príkaz `/koniec-dna`:** čo z dnešnej práce ešte nie je zapísané. Rozhodnutia z rozhovoru a medzery zo súborov
  (`day_context.py`: zápis do účtu bez záznamu v logu, report bez odkazu, dátum v logu bez termínu, čakajúca fronta, termíny po
  lehote, necommitnuté súbory) dá do očíslovanej tabuľky a zapíše len to, čo vyberieš.

## 1.0.47 (16. 12. 2026)

- **História cien, viac Merchant Center:** zoznam patrí do nového poľa `price_merchant_ids`; `merchant_id` ostáva jedno číslo,
  zoznam v ňom by nefungoval v audite feedu a pri skúške napojení.

## 1.0.46 (16. 12. 2026)

- **História cien:** účet s vyplneným `merchant_id` ukladá a hodnotí len ceny zo svojho Merchant Center. Dovtedy sa k nemu ukladal
  aj feed iného prepojeného trhu. Staršie záznamy ostávajú, v reportoch sa nepoužijú.

## 1.0.45 (16. 12. 2026)

- **Čo urobili zmeny cien (`price_impact.py`):** kliky, nákupy a hodnota 7 dní pred zmenou ceny a po nej oproti produktom toho istého
  účtu bez zmeny ceny. Verdikt za skupinu zlacnení a zdražení až od 10 nákupov, s maržou aj potrebný počet kusov navyše. Zvlášť
  vypíše produkty, ktorých cena v Google Ads skáče medzi bežnou a akciovou. Potrebuje históriu cien (`price_history.py snapshot`).

## 1.0.44 (16. 12. 2026)

- **Kampaň pohľadom GA4 (`ga4_campaign.py`):** koľko klikov GA4 vidí, zapojenie a miera konverzie kampaní; v detaile lievik
  s krokom, na ktorom kampaň stráca viac než ostatné, zariadenia, vstupné stránky, noví a vracajúci sa a kúpené produkty. Rozdiel
  sa označí len mimo náhody. Výklad v `ppc-audit-skill.md`, krok 6. Potrebuje `ga4_property` účtu.
- **Denná kontrola `GA4_ZERO` (`ga4_events.py`):** nákup alebo formulár na nule pri bežnej návštevnosti webu. Kliknutia sa
  nehodnotia, účet s vypnutým `CONV_DROP` nález nedostane. Spätný test `--backtest 90`.

## 1.0.43 (16. 12. 2026)

- **Kategórie medziročne (`category_yoy.py`):** e-shop porovná kategórie produktov (Shopping a PMax) s rovnakými dňami vlani.
  Ráta len nákupné akcie spoločné pre oba roky, oddelí zmenu mimo náhody od bežného výkyvu a pri zmiznutej kategórii vypíše
  pravidlo z briefu. Ďalší mesiac v minulých dvoch rokoch; za sezónu označí len vzor, ktorý sa zopakoval.
- **Termín kontroly po nahratí zmeny z fronty:** zapíše sa sám do `operations/terminy.csv` aj s príkazom na vyhodnotenie;
  lehoty podľa playbookov, ďalšia zmena tej istej kampane ho posunie. Vypnutie `--no-term`.
- **Strom produktov pred zapnutím (`product_tree.py`):** upozornenie na skupinu PMax alebo Standard Shoppingu bez stromu a na
  strom, ktorý všetko vylučuje; vo fronte, v náhľade zápisu a v `pmax_review.py`.

## 1.0.42 (16. 12. 2026)

- **Kontrola zmeny oproti briefu (`brief_rules.py`):** návrh do fronty čakajúcich zmien aj náhľad každého zápisu vypíše pravidlá
  z briefu klienta, ktorých sa zmena týka: vylučujúce slovo, rozpočet, cieľ, zapnutie, nová kampaň a texty reklám. Je to
  upozornenie, zmenu nezastaví. Porovnávajú sa slová, nie význam, preto čítanie briefu nenahrádza.
- **Platnosť pravidiel v briefe:** dočasné pravidlo zapíš s „(platí do 30. 11. 2026)“. Weekly check (krok 0d) a
  `python3 scripts/brief_rules.py` ukážu pravidlá po platnosti, končiace do 14 dní, možno prepadnuté a nevyplnené polia.

## 1.0.41 (15. 12. 2026)

- **Fronta čakajúcich zmien, oprava:** keď sa naraz nahráva cieľ aj stav tej istej kampane, nahratie sa zastaví, ak sa od náhľadu
  v účte zmenila ktorákoľvek z hodnôt. Dovtedy sa strážila len posledná. Súbežný návrh, náhľad, zamietnutie a nahratie (aplikácia
  aj Claude Code) sa už neprepíšu; keď frontu drží iný beh, skript to povie a nič nezmení.
- **Akcia so zľavou (`--phase den --discount`):** len kampane klienta, dni najviac po koniec akcie, riadok Spolu a ROAS bez
  posledných 3 dní.
- **Denná kontrola a publiká:** šanca náhodného poklesu je správna aj pri stovkách konverzií za týždeň; dovtedy mohol bežný
  výkyv prísť ako KRITICKÝ.
- **Stránka mesačného reportu:** export objednávok s prázdnym stĺpcom Zdroj ukáže tržby celého e-shopu namiesto nuly; pri čiastočne
  vyplnenom uvedie objednávky bez zdroja.
- **`--returns` sú vždy percentá** (0.5 = pol percenta). Pole `returns` účtu sa nemení (0.1 = 10 %).
- **História zmien:** neplatný dátum v exporte nezastaví import.

## 1.0.40 (15. 12. 2026)

- **Zľava a bod zvratu (`promo_readiness.py --discount 25`):** marža po zľave, bod zvratu ROAS pri nej, o koľko viac objednávok
  treba na rovnaký zisk, odhad ROAS kampaní a hranica, pod ktorú cieľ neznižovať. `--sale-share` pri zľave len na časť
  sortimentu, `--sale-margin` pri marži od klienta. S `--phase den` ROAS od začiatku akcie oproti bodu zvratu. Playbook akcie má
  nový krok 0: tri otázky klientovi a pravidlo zastavenia.
- **Vratky a storná v bode zvratu:** nepovinné pole `returns` účtu (0.1 = 10 %) alebo `--returns`. Ráta s ním rozpočet a cieľ,
  vyhodnotenie zmien, história zmien, delenie produktov, odporúčania, prognóza aj akcia. Bez neho sa výpočty nemenia.
- **Playbook biddingu:** úprava konverzií pri stornách (Smart Bidding ju berie len do 7 dní) a prepad po zmene cookie lišty.
- **Odpoveď na otázku klienta** (`references/operations-tactics.md`): čo sa opýtať, tvar odpovede, kontrola čísel.

## 1.0.39 (15. 12. 2026)

- **Stránka mesačného reportu pre firmy s dopytmi (B2B):** s evidenciou dopytov má okno Dopyty namiesto Konverzií, časť „Kto sa
  ozval“ (firmy, domácnosti, relevantnosť) a pri každom účte na dopyty „Čo ľudia hľadali, keď klikli na reklamu“. Grafy
  kliknutí a nákladov sú vedľa seba, dátumy a sumy sa v texte nelámu.

## 1.0.38 (15. 12. 2026)

- **Stránka mesačného reportu: jedna šablóna pre všetkých klientov.** Nahrádza základnú aj farebnú podobu, prepínač `--look`
  už nie je; farby ani logo klienta sa nepoužívajú. Okná metrík, graf tržieb a nákladov, návratnosť, rozdelenie rozpočtu, porovnanie
  zdrojov, kampane, vykonaná práca a ďalšie kroky, pre e-shop aj lead gen.
- **PDF k stránke:** `report_page.py` vyrobí aj PDF vo formáte A4 s číslami strán (potrebuje Chrome alebo Edge). `--pdf-link` dá
  na stránku tlačidlo s odkazom na PDF, ktoré funguje každému, kto ju otvorí.
- **Nastavenie presunuté** z `operations/report-page-config.json` do `operations/report-page/config.json`; vlastný súbor presuň.

## 1.0.37 (15. 12. 2026)

- **Stránka mesačného reportu: farebná podoba (`report_page.py --look farebna`).** Rovnaký obsah a čísla, navyše okná metrík
  s vývojom za rok, tržby a náklady v jednom grafe, krivka návratnosti a podiel skupín na nákladoch a tržbách. Farby berie
  z brand manuálu klienta. Základná podoba ostáva predvolená.

## 1.0.36 (15. 12. 2026)

- **Stránka mesačného reportu pre klienta (`scripts/report_page.py`).** Z komentára `/mesacny-komentar` a čísel účtu
  vznikne jeden súbor HTML (otvoríš v prehliadači alebo uložíš ako PDF): hlavné čísla, zhrnutie, vývoj po mesiacoch,
  kampane s brandom zvlášť, čo sme urobili a ďalšie kroky. Časť „Jeden mesiac, viac pohľadov“ stavia vedľa seba tržby
  podľa Google Ads, GA4 a (s exportom objednávok) e-shopu po stornách a vratkách; pri lead gene kontakty v reklamách,
  v GA4 a dopyty v evidencii klienta. Interné poznámky sa na stránku nedostanú a pri nálezoch kontroly textu alebo
  mieste [overiť] vznikne len označený návrh (`--draft`). Skript nič nezverejňuje. Názvy kampaní pre klienta, udalosti
  GA4, cesty k CSV a podpis nastav v `operations/report-page-config.json`.
- **`monthly_report.py --json`** nesie aj klienta, menu, deň behu a účet po mesiacoch.

## 1.0.35 (15. 12. 2026)

- **História zmien (`scripts/change_history.py`) overená na skutočnom slovenskom exporte.** Bunka „Zmeny“ má hlavičku
  a pod ňou odsadené riadky s hodnotami; skript už nečíta hlavičku ako zmenu bez hodnôt, premenovanie kampane so
  starým názvom („… | tROAS 460% | …“) nepovažuje za zmenu cieľa, spozná „rozpočtu“ aj ďalšie pády, stav reklamy
  nepočíta ako stav kampane a zmeny z toho istého dňa radí podľa času. Nový stĺpec „Súbežne v kampani“: zmena
  rozpočtu so súbežnou zmenou cieľa, stratégie či stavu sa do záveru „útrata kopíruje rozpočet“ neráta.
- **`budget_advisor.py`, časť 4c:** texty bez slova „euro“ („peniaze navyše priniesli…“), aby sedeli aj pri účtoch
  v korunách a forintoch.

## 1.0.34 (15. 12. 2026)

- **Nový skript `scripts/change_history.py`: história zmien prevzatého účtu.** API ukáže zmeny len 30 dní dozadu;
  rozhranie Google Ads drží 2 roky a dá sa stiahnuť (Nástroje → História zmien → Stiahnuť). Skript export postaví
  vedľa výkonu z API: zmeny cieľa tROAS/tCPA (koľko, o koľko, vrátené do 14 dní, skôr než stratégia dobehla učenie;
  kampaň 14 dní pred a po oproti zvyšku účtu; cieľ oproti skutočnému ROAS/CPA po mesiacoch), rozpočet oproti útrate
  (čerpanie pred zmenou, odozva útraty, „útrata kopíruje rozpočet“, strata zobrazení pre rozpočet po mesiacoch),
  zmeny konverzných akcií a účet po mesiacoch. Funguje aj pre účet mimo konfigurácie (`--customer-id`). Google formát
  exportu nezverejňuje: parser zvláda angličtinu, slovenčinu aj češtinu, UTF-8 aj UTF-16 a rôzne tvary dátumu
  a hodnôt; pred prvým použitím spusti `--inspect` (bez API), ktorý ukáže, čo v súbore rozpoznal. Postup v
  `ppc-audit-skill.md`, krok 0b.
- **Rozpočet a cieľ (`scripts/budget_advisor.py`), časť 4c a `--months-only`: hraničný ROAS / CPA po mesiacoch.**
  Koľko prinieslo euro navyše oproti predošlému mesiacu a oproti rovnakému mesiacu vlani (bez sezóny), z denných
  priemerov, pri marži aj zisk po reklame. Pri pohybe útraty pod 15 % sa pomer neráta; každý pomer má pásmo bežného
  kolísania z mesiacov s takmer rovnakou útratou a mesiac, keď sa prínos pohol viac, než vysvetlí útrata, je
  označený ako príčina mimo rozpočtu. Výklad v playbooku biddingu, „Plán rastu“.

## 1.0.33 (14. 12. 2026)

- **Denná kontrola (`scripts/daily_check.py`): `CONV_DROP` pri malom objeme.** Nález je KRITICKÝ s e-mailom len
  vtedy, keď pokles nie je v rámci náhody: Poissonov test počtu konverzií oproti očakávaniu z predchádzajúcich
  4 týždňov pri dnešnej útrate (prah `conv_drop_p_critical` v konfigurácii, 0,05). Inak STREDNÉ bez e-mailu a text
  povie, ako často taký počet vyjde náhodou. Pokles zo 4 konverzií na 1 už nie je poplach; spúšťač nálezu sa nemení.
  Do vlastnej `operations/daily-check-config.json` si prah doplniť nemusíš, bez neho platí 0,05.
- **Rozpočet a cieľ (`scripts/budget_advisor.py`), časť 1c: stĺpec „Hraničné CPC“.** Cena za klik, pri ktorej je
  kampaň na nule: pri e-shope z marže a hodnoty konverzií, pri účte na dopyty z `--goal-cpa`. Z tvrdých konverzií
  za 90 dní, pod 30 konverziami s intervalom, pod 5 „málo dát“. Strop CPC nad touto cenou dostane poznámku.
- **Nový modul `scripts/page_checks.py`: obsah cieľovej stránky z HTML.** Bez skóre, výsledok áno / nie / neoverené:
  slovo v title a v H1, čísla z nadpisov reklamy na stránke, formulár a počet polí, telefón, viewport, hodnotenie
  v štruktúrovaných dátach, článok ako cieľ, stránka na dopyty bez formulára aj telefónu. Volá ho
  `quality_score.py` (nová časť 5a, päť najdrahších stránok) a `launch_check.py` (bod 10). Čo dopĺňa skript
  v prehliadači, kontrola nevidí a povie to. Výklad v `ppc-audit-skill.md`, krok 6.
- **Voľná zhoda: postup nasadenia** (`search-structure-skill.md`, „Pripravenosť na voľnú zhodu“). Začať 1–2 slovami,
  ktoré už konvertujú v presnej alebo frázovej zhode, pred zapnutím zapísať kontrolu úspechu a pravidlo návratu
  s termínom, ďalšie slová až po vyhodnotení; účet na dopyty len s kontrolou kvality dopytov.
- **Experiment: aký rozdiel zachytí** (`bidding-strategy-selector-skill.md`). Tabuľka najmenšieho rozdielu, ktorý sa
  dá pri danom počte konverzií na rameno odlíšiť od náhody; `/experiment-readout` ju používa pri verdikte
  „nepresvedčivé“.

## 1.0.32 (11. 12. 2026)

- **Fronta čakajúcich zmien (`scripts/pending_changes.py`): kontrola pred zapnutím.** Keď sa zapína reklama,
  skupina, kampaň alebo slovo s vlastnou adresou, `add` aj `preview` otvoria cieľové stránky toho, čo začne bežať
  (najviac 10 adries), a prečítajú texty reklám. Nefunkčná stránka, presmerovanie na inú adresu a text s minulým
  rokom alebo sezónou mimo obdobia sú upozornenie v poznámke pri zmene a na začiatku náhľadu. Zmenu nezastavujú,
  rozhoduješ ty. Pozastavená reklama so starou adresou sa tak ukáže pred zapnutím, nie až po ňom.
- **Diagnostika účtu (`scripts/account_diagnostics.py`): siedma kontrola.** Nadpisy, popisy a cesty bežiacich RSA
  a texty skupín podkladov PMax s minulým rokom (stredná závažnosť) alebo sezónou mimo obdobia (informácia). Je to
  podnet na kontrolu textu, nie chyba.
- **Rok v texte (`scripts/asset_coverage.py`):** číslo pred menou („2025 Kč“, „2099 Ft“) je cena, nie rok.

## 1.0.31 (11. 12. 2026)

- **Nový skript `scripts/pending_changes.py`: fronta čakajúcich zmien.** Zmenu bežnej operatívy (denný rozpočet,
  cieľ tROAS alebo tCPA do 20 %, pozastavenie alebo zapnutie kampane, skupiny, slova či reklamy, vylučujúce slovo)
  Claude nezapíše, ale vloží do fronty klienta s dôvodom a zdrojom (`add`). Zmeny si vypíšeš (`list`), v účte si
  necháš spraviť náhľad (`preview`: Google ich overí, nič sa nezapíše) a nahráš s kľúčom náhľadu
  (`upload --apply`), ktorý platí 15 minút pre presne ten istý výber. Zápis prebehne, len ak sa účet od náhľadu
  nezmenil, ide cez `ads_write.py` so všetkými poistkami a je v `operations/api-zapisy/`. Krok nad 20 % a zmeny
  mimo povolených druhov skript do fronty nepustí. `reject` zapíše zamietnutie s dôvodom, aby sa návrh neopakoval.
- **Weekly check** vkladá zmeny z akčného zoznamu do fronty a na začiatku pozrie, čo z minulých návrhov čaká,
  čo bolo nahraté a čo zamietnuté.

## 1.0.30 (10. 12. 2026)

- **Nový skript `scripts/account_diagnostics.py`:** diagnostika účtu jedným behom, bez pohľadu na výkon. Šesť
  kontrol stavby účtu so súhrnom navrchu: kampane a skupiny, ktoré sú zapnuté, ale nemôžu zobrazovať; zamietnuté
  reklamy a assety; nefunkčné cieľové stránky reklám, skupín podkladov PMax a assetov (stránky otvára);
  vylučujúce slová, ktoré blokujú vlastné kľúčové slová (slovo s konverziou za posledný rok je kritický nález);
  to isté slovo vo viacerých vyhľadávacích kampaniach s rovnakou oblasťou; cielenie polohy „prítomnosť alebo
  záujem“ a obsahová sieť pri vyhľadávacej kampani. Kontrola, ktorá zlyhá, ostatné nezastaví a v súhrne je
  „NEPREBEHLA“. `--no-url-check` stránky neotvára, `--customer-id` pre účet mimo konfigurácie. Účty len číta.
- **Audit a weekly check** (`ppc-audit-skill.md`, krok 8; `weekly-check-skill.md`, „Reklama sa nezobrazuje“) na
  skript odkazujú.

## 1.0.29 (10. 12. 2026)

- **Skladač bannerov (`scripts/banner_maker.py`, v1.7):** veľmi detailná fotka v malom formáte nahrávaných
  bannerov už neskončí pri ukladaní chybou „broken data stream“. Export JPEG a výber formátov bannera sú
  v samostatných funkciách (`export_jpeg`, `spec_formats`); vyrobené obrázky sa nemenia.

## 1.0.28 (10. 12. 2026)

- **Nový skript `scripts/weekly_compare.py`:** čísla kroku 1 weekly checku jedným behom. Účet za posledný týždeň
  oproti minulému a priemeru štyroch týždňov, kampane týždeň oproti týždňu s podielom zobrazení a označením zmien
  nad 20 %, kampane nad cieľom zoradené podľa sumy a konverzie po akciách po týždňoch s príznakom akcie, ktorá
  prestala počítať, začala po týždňoch nuly, alebo sa zaznamenáva a do Konverzií nejde. `--goal-roas` a `--goal-cpa`
  pre kampane bez vlastného cieľa, `--customer-id` pre účet mimo konfigurácie. Účty len číta.
- **Weekly check** (`operations/playbooks/weekly-check-skill.md`, krok 1) na skript odkazuje; vlastný dotaz na
  účet treba už len na to, čo skript nemá.

## 1.0.27 (10. 12. 2026)

- **Nový skript `scripts/account_kpi.py`:** čísla všetkých sledovaných účtov naraz. Útrata a konverzie za posledných
  7 a 30 dní oproti rovnako dlhému obdobiu pred tým, ROAS pri e-shope a cena za konverziu pri lead gene. Jeden
  čítací dotaz na účet; `--client` pre jeden účet, `--tsv` denné riadky na ďalšie spracovanie. Konverzie posledných
  dní ešte dobiehajú, výstup to uvádza.

## 1.0.26 (10. 12. 2026)

- **Nový skript `scripts/account_list.py`:** vypíše účty Google Ads, na ktoré prihlásenie dosiahne, s menou
  a manažérskym účtom, cez ktorý sa na ne pristupuje (hodnota pre `login_customer_id`). S `--search` hľadá podľa
  názvu alebo ID, s `--tsv` dá strojový výstup. Hodí sa pri zakladaní nového klienta; účty len číta.

## 1.0.25 (10. 12. 2026)

- **Audit feedu bez zápisu (`scripts/feed_audit.py --no-save`):** vypíše len súhrn, JSON s dátami ani stav príčin
  v `operations/feed-fixes/` neuloží. Hodí sa na rýchly pohľad na feed; stav na overenie opravy (`--verify`) vzniká
  ďalej len pri behu bez tohto prepínača. S `--titles`, `--verify` a `--out` sa nekombinuje.

## 1.0.24 (10. 12. 2026)

- **Rozpočet v nápovedi skriptov:** `budget_pacing.py`, `budget_advisor.py`, `monthly_report.py` a `promo_readiness.py`
  odkazujú pri mesačnom rozpočte jednotne na sekciu `Budget` v briefe klienta. Správanie skriptov sa nemení.

## 1.0.21 (10. 12. 2026)

- **`/bannery` ako odporúčaný krok tam, kde vzniká potreba obrázkov:** skill na obsahovú sieť a výber príkazov
  v plánovači kampaní, rozbor PMax pri skupine pod minimom obrázkov, kontrola Displaya a Demand Gen pri chýbajúcom
  pomere strán alebo unavenej kreatíve a audit účtu (krok 10). Príkaz sa sám nespúšťa, potrebuje fotky a schválené
  texty.

## 1.0.20 (10. 12. 2026)

- **Bannery, varianty šablóny `panel`:** nové polia sady `tlacidlo_na_fotke` (tlačidlo v rohu fotky vo všetkých
  formátoch), `plocha_hore` (plocha nad fotkou vo formátoch na výšku) a `web` (malý riadok s adresou na ploche).
  Podobná predloha tak nepotrebuje novú šablónu.

## 1.0.19 (10. 12. 2026)

- **Bannery, nová šablóna `panel`:** vedľa fotky (na výšku pod ňou) je jednofarebná plocha s rovnou hranou, na nej
  logo, veľký krátky nadpis, podnadpis až na dva riadky a tlačidlo vo farbe akcentu; v úzkom páse je tlačidlo na
  fotke. Plocha je v primárnej farbe, ak na nej logo vidno, inak vo farbe pozadia. V sade `"prekryv": "panel"`,
  pre PMax, Demand Gen aj nahrávané bannery.

## 1.0.23 (10. 12. 2026)

- **Poistka zápisu (`scripts/ads_write.py`):** ID účtov sa z registra hubu berú len z poľa `google_ads` a priečinky
  klienta len z poľa `priecinky`. Zmienka o účte alebo priečinku iného klienta v poznámke už zápis nepovolí.
- **Bannery (`scripts/banner_maker.py`):** náhľad behu s `--only <id>` ide do
  `creatives/nahlad-ciastkovy/<sada>/<id>.html`. Pôvodný názov sa mohol zhodovať s náhľadom inej sady a prepísať ho.

## 1.0.22 (10. 12. 2026)

- **Bannery (`scripts/banner_maker.py` 1.6):** fotka sa pred orezom otočí podľa EXIF, takže fotka z mobilu už
  nevyjde nabok. Preklep v `--only` skončí chybou skôr, než sa čokoľvek zapíše. Beh s `--only <id>` zapíše vlastný
  náhľad `nahlad-<sada>-<id>.html` a náhľad celej sady neprepíše.

## 1.0.21 (10. 12. 2026)

- **Poistka zápisu (`scripts/ads_write.py`):** pri účte, ktorý je len v registri hubu, sa overuje aj to, ktorému
  klientovi patrí. Doteraz stačilo, že ID v registri je, a zápis do účtu jedného klienta prešiel pod kľúčom druhého.
  Kľúč klienta musí byť kľúč z registra alebo názov priečinka z `priecinky.ads`; inak zápis zastaví.
- **Kontrola pred zapnutím kampane (`scripts/build_verify.py`):** pozastavenú skupinu, slovo alebo reklamu nájde
  aj vtedy, keď plán sekciu `ad_groups` nemá. Doteraz taký plán prešiel aj s pozastavenou skupinou.
- **Bannery (`scripts/banner_maker.py` 1.5):** kontrola sady zastaví dva bannery, ktorých id dajú rovnaký názov
  súboru (napr. „Akcia 1“ a „akcia-1“). Doteraz druhý obrázok prepísal prvý bez chyby.

## 1.0.20 (9. 12. 2026)

- **Knižnica `google-ads` 35.2.0** (predtým 35.1.0), volá Google Ads API v26.3. Ostatné balíky bez zmeny. Po
  stiahnutí aktualizácie spusti `.venv/bin/python -m pip install -r requirements.lock`; kým to neurobíš, skripty
  na nesúlad upozornia a bežia ďalej so starou knižnicou.

## 1.0.19 (9. 12. 2026)

- **Novinky Google Ads API (`references/google-ads-api-updates.md`):** doplnená verzia v26.3 z 9. 12. 2026 (výsledok
  lift štúdie ako hotový verdikt, report zoznamov Partner Match), bez zmien, ktoré by sa týkali skriptov. Pribudol
  stav ukončených funkcií (reklamy len na volanie končia vo februári 2027, minimálny denný rozpočet Demand Gen,
  uchovávanie denných dát 37 mesiacov) a koniec verzií API.

## 1.0.18 (9. 12. 2026)

- **Bannery:** príkaz `/bannery` a vzor sady `operations/bannery/sada-vzor.json` ukazujú šablónu `blok` a kanál
  `gdn`. Šablóna je prvá ponúkaná voľba, pruh a nálepka ostávajú ako jednoduchšie možnosti.

## 1.0.17 (9. 12. 2026)

- **Bannery, šablóna `blok`:** logo je vo formátoch PMax a Demand Gen vyššie (5 % od horného okraja, v 9:16 8 %),
  mimo bezpečnej zóny. Text v zóne ostáva. Kontrola to pri každom obrázku uvedie ako informáciu.

## 1.0.16 (9. 12. 2026)

- **Bannery, šablóna `blok` pre PMax a Demand Gen:** formát na šírku má širšiu farebnú plochu a menšie logo, takže
  nadpis vyjde najviac na tri riadky. Banner bez tlačidla má menšiu farebnú plochu a väčšiu fotku; vo formáte 9:16
  plocha začína nižšie. Hrana pod logom vo formáte na šírku ide zľava doprava nadol ako v ostatných formátoch.

## 1.0.15 (9. 12. 2026)

- **Bannery, šablóna `blok`:** obe šikmé hrany idú rovnakým smerom, tlačidlo má menšie zaoblenie a vo vysokých
  formátoch je na stred s väčším odstupom od textu. Malé nahrávané bannery sa ukladajú bez podvzorkovania farby,
  takže okolo bieleho tlačidla nevzniká tieň.
  Vo vysokých formátoch je na stred aj nadpis, v ostatných formátoch na výšku a v štvorci je tlačidlo vpravo pod textom.
  Pás 970×250 má tlačidlo vpravo pod textom a väčšie písmo.

## 1.0.14 (9. 12. 2026)

- **Destilát obsahovej siete (`references/gdn-tactics.md`):** ktoré formáty reklám Demand Gen na obsahovej sieti
  podporuje po migrácii z Display. Nahrávaný statický banner a responzívna reklama áno, HTML5 a reklamy tretích
  strán sú plánované na koniec 2026. Prenos pevných rozmerov bez zmeny Google nepotvrdzuje.

## 1.0.13 (9. 12. 2026)

- **Bannery: nová šablóna `blok`.** Výraznejšie rozloženie než pruh: fotka cez plochu, logo na svetlej ploche,
  nadpis a voliteľné tlačidlo na ploche v primárnej farbe, plochy so šikmou hranou. Rozloženie si vyberie podľa
  pomeru strán (na výšku, na šírku, úzky pás), farby, písmo a rohy berie z brand manuálu. V sade `"prekryv": "blok"`.
- **Nahrávané bannery Obsahovej siete (`"kanal": "gdn"`):** 300×600, 160×600, 300×250, 336×280, 970×250, 728×90
  a 320×100, súbor do 150 kB. Tlačidlo je v nich v poriadku; v obrázkoch pre PMax a Demand Gen naň kontrola
  upozorní.
- **Zalamovanie textu:** jednopísmenová predložka alebo spojka neostáva na konci riadka.

## 1.0.12 (9. 12. 2026)

- **Bannery: logo, ktoré na podklade splýva, už neprejde bez povšimnutia.** `scripts/banner_maker.py` meria, akú
  časť obrysu loga na podklade nevidno. Viacfarebné logo totiž môže stratiť názov, hoci znak ostane viditeľný,
  a priemer jasu to nezachytil. Pruh, na ktorom by logo splynulo, je vo farbe pozadia; pri logu priamo na fotke
  kontrola upozorní a nové pole sady `logo_podklad: true` dá pod logo plôšku vo farbe pozadia značky.
- **Pruh vo formáte 9:16 má logo pod textom** a nadpis môže mať dva riadky. Vedľa seba vychádzal text drobný.
- **Brand karta je pripravená pre klienta:** ukazuje len verzie loga, ktoré manuál dovoľuje (`logo_verzie`),
  a neuvádza cestu k zdroju manuálu na disku. Ukážky prekryvov rovno ukážu logo s podkladom, keď by na fotke splývalo.

## 1.0.11 (9. 12. 2026)

- **Zápis len do účtu, ktorý poznáš.** `scripts/ads_write.py` zastaví zápis do účtu, ktorý nie je
  v `operations/daily-check-config.json`, a aj zápis do účtu, ktorý konfigurácia vedie pri inom kľúči klienta.
  Prihlásenie dosiahne všetky účty pod manažérskym účtom, preklep v ID by inak zmenil cudzí účet. Nový účet pridaj
  do konfigurácie, alebo zápis povoľ v skripte výslovne (`allow_account=True`).
- **Kontrola po založení kampane hlási pozastavené vnútro.** `scripts/build_verify.py` berie pozastavenú skupinu,
  slovo alebo reklamu ako nezhodu, aj keď plán ich stav neuvádza: kampaň sa po kontrole zapína a pozastavené
  vnútro by nebežalo. Zámer sa v pláne označí `"status": "PAUSED"` pri skupine alebo `"allow_paused": true`.

## 1.0.10 (9. 12. 2026)

- **Kampaň na brand konkurentov len po hodnotení.** Skill `google-ads-search-campaigns` má novú sekciu „Kampaň
  na brand konkurentov“. Pred návrhom ohodnotí každého konkurenta (spustiť, test, nespúšťať) podľa hľadanosti
  porovnávacích dopytov, konverzií z dopytov s jeho menom za 90 dní a únosného CPC oproti hornej ponuke na vrch
  stránky. Dopyty triedi podľa zámeru, kampaň je vždy vlastná, bez voľnej zhody a bez mena konkurenta v texte,
  prognóza ráta najviac s 10 % hľadanosti. Kontroly po 14 a 30 dňoch patria do plánu rozbehu.
- **Vzor štruktúry pre služby** už nemá skupinu „Konkurenčné alternatívy“ v bežnej kampani; slová s menom
  konkurenta idú do vlastnej kampane. To isté v tabuľke priorít skillu `google-ads-keyword-research`.
- **Zoznam negatív pre SK a CZ** má nový blok „Kampaň na konkurenciu“: zákaznícke dopyty na konkurenta
  (prihlásenie, kontakt, predajňa, leták, zľavový kód) v slovenčine, češtine a maďarčine. Do univerzálneho
  zoznamu nepatrí.

## 1.0.9 (9. 12. 2026)

- **Nový príkaz `/bannery`: obrázky pre Performance Max a Demand Gen z fotiek klienta.** Pre klientov, ktorí
  nemajú grafika ani hotové bannery. Obrázky sa negenerujú, len skladajú z dodaných fotiek, bez platených služieb.
  - **Brand manuál** (`scripts/brand_manual.py`, priečinok `clients/<klient>/brand/`): farby, písma, tvar rohov,
    logá a pravidlá „vždy / nikdy“. Návrh farieb a písem prečíta z webu klienta, písma stiahne z Google Fonts
    a zloží brand kartu (HTML) na odsúhlasenie klientom. Hotový manuál z iného nástroja sa dá prevziať.
  - **Skladač** (`scripts/banner_maker.py`): fotku oreže do 1200×628, 1200×1200, 960×1200 a pre Demand Gen
    aj 1080×1920 a pridá pruh s textom a logom, nálepku, len logo, alebo nič. Zadanie je sada v JSON
    (vzor `operations/bannery/sada-vzor.json`), výstup má predponu pomeru strán a náhľad všetkých obrázkov.
  - **Kontrola pred odovzdaním:** text a logo v bezpečnej zóne, najmenšie písmo, kontrast, zväčšenie malej fotky,
    viditeľný rám okolo fotky, nálepka pôsobiaca ako tlačidlo, čísla v texte oproti briefu a výrazy, ktoré
    manuál zakazuje. Pri každom pravidle je v playbooku uvedené, či je od Googlu, alebo je to náš prah.
  - Texty v obrázku idú najprv na schválenie; do účtu sa nahráva až po schválení konkrétnych súborov.
- Knižnica Pillow je medzi priamymi závislosťami (`requirements.txt`); po aktualizácii spusti
  `.venv/bin/pip install -r requirements.lock`.

## 1.0.8 (8. 12. 2026)

- **Feed audit povie, prečo sa produkt nezobrazuje.** Schválený produkt na sklade bez zobrazenia skript doteraz
  hlásil ako zombie. Sekcia E ho teraz zaradí podľa dôvodu, ktorý uvádza Google Ads: nie je v žiadnej kampani
  (s rozpadom podľa typu produktu), je v pozastavenej skupine, má inú chybu, alebo je cielený a nezobrazil sa.
  Len posledná skupina je zombie na oživenie; pri prvej sa rozhoduje, či sortiment inzerovať.
- **Custom labels oproti stromu produktov.** Sekcia G pri každom labeli vypíše, či podľa neho delí strom niektorej
  zapnutej kampane, a upozorní na strom, ktorý delí podľa labelu, ktorý feed neplní.
- **Pasca GAQL:** `shopping_product` s filtrom kampane vráti celý katalóg; o cielení hovorí stav a dôvod produktu.

## 1.0.7 (7. 12. 2026)

- **Doplnkový feed v Google Sheets (Shopping skill):** Sheet pre doplnkový zdroj zakladaj v Merchant Center
  zo šablóny. MC si k nemu sám pridá svoj servisný účet (doména `partnercontent.gserviceaccount.com`); Sheet
  pripravený vopred ho nemá a MC hlási „File not found“. Riadky šablóny s nápovedou a vzorovým produktom zmaž.
  MC nový zdroj dáva navrch predvoleného pravidla atribútov a zdroj použitý v pravidle nedovolí zmazať, kým ho
  z pravidla neodstrániš a koncept nepoužiješ.

## 1.0.6 (7. 12. 2026)

- **Google Ads skripty rozpoznajú náhľad Googlu.** Tlačidlo Náhľad zastaví len zmeny v účte; e-mail by odišiel
  a Sheet by sa prepísal aj z neho. `utm-campaign-param-sync.js` v náhľade nič nemení a e-mail označí
  predponou `[NÁHĽAD]`. `product-bucketing-monitor.js` v náhľade nezapisuje do kariet `feed`, `navrh`, `presuny`,
  `stav` ani `log` (predtým náhľad prepísal kartu, ktorú číta Merchant Center, a zmazal zaškrtnuté schválenia);
  návrhy vypíše do karty `nahlad`.
- **Strop zmien v UTM skripte:** `MAX_CHANGES` (predvolene 50). Keď by beh zmenil viac kampaní, nezmení žiadnu
  a pošle e-mail. Pri prvom ostrom behu na väčšom účte strop jednorazovo zvýš; 0 = bez stropu.
- Oba skripty majú v hlavičke odsek „Ako zmenu vrátiť“; bucketing píše aplikované návrhy do logu behu.
- **Kde už skripty bežia, treba do Google Ads vložiť novú verziu kódu** a ponechať svoj blok `CONFIG`
  (v UTM skripte doň pribudol riadok `MAX_CHANGES`).

## 1.0.5 (7. 12. 2026)

- **Denná kontrola: zásady, prístupy a stav účtu** (`scripts/daily_check_guard.py`). Nové nálezy:
  `ASSET_DISAPPROVED` a `ASSET_LIMITED` (zamietnutý alebo obmedzený asset na účte, kampani, skupine aj v PMax),
  `ACCESS_CHANGE` (nový používateľ, pozvánka, manažérske prepojenie alebo fakturácia oproti poslednej snímke),
  `URL_DOMAIN` (cieľová URL alebo šablóna sledovania mimo domén klienta), `ACCOUNT_STATUS` a `BILLING_SETUP`
  (kritické), `CAMPAIGN_BLOCKED` a `AD_GROUP_BLOCKED` (zapnutá kampaň alebo skupina podľa Googlu nemôže
  zobrazovať). Nálezy zásad uvádzajú príčinu so stránkou a položky s tou istou príčinou spájajú do jedného
  riadku. Prvý beh snímku prístupov len založí. Voliteľné polia účtu v `daily-check-config.json`:
  `allowed_domains`, `allowed_managers`, `domains`.
- **Neplatné kliky:** nový `scripts/invalid_clicks.py` (miera neplatných klikov po kampaniach oproti zvyšku účtu
  a dni so skokom; Google ich neúčtuje) a postup „Podozrenie na podvodné kliky“ v `ppc-audit-skill.md`, 8.15.
- **Stav slov podľa Googlu:** `scripts/quality_score.py`, časť 7 (zriedka zobrazované, nízka kvalita, pod ponukou
  prvej stránky, blokované negatívom) s nákladmi slov.
- **Assety (`scripts/asset_coverage.py`, časť „Kvalita assetov“):** assety po koncovom dátume alebo
  s neaktuálnym textom, odkaz na tú istú stránku ako reklama, assety vytvorené Googlom s výkonom, užšia sada
  popiskov či úryvkov, ktorá skrýva väčšiu, reťaz presmerovaní. Vypnutie: `--no-quality`. Skill
  `google-ads-search-assets`: zdroj faktu pri každom navrhovanom texte, promo s koncovým dátumom.
- **Odporúčania Googlu (`scripts/recommendations_review.py`):** zvýšenie rozpočtu len kampani, ktorá plní cieľ
  a stráca aspoň 20 % zobrazení pre rozpočet; navrhované kľúčové slová s príznakom „už v účte“ a „koliduje
  s negatívom“; sekcia „Čo odporúčania už zmenili“ (29 dní). Audit 8.3 číta automatiku podkladov aj v Searchi.
- **Weekly check:** postup „Reklama sa nezobrazuje alebo kampaň nemíňa“ (nesmie do aukcie, prehráva v nej,
  alebo je dopyt vyčerpaný).
- **`CLAUDE.md`:** zoznam pascí GAQL overených na živom účte a pravidlá výpočtov nad riadkami API.
- **Demand Gen a Video:** minimálna dĺžka a viditeľnosť videa v Demand Gen (aj v bráne B0), dĺžky non-skippable
  in-stream, tabuľka „rozpočet oproti odporúčaniu Googlu“ s dňami do prahu, počet skupín podľa očakávaných
  konverzií, postup vlastného segmentu z konvertujúcich dopytov.
- **Google Ads skripty (`google-ads-scripts/README.md`):** náhľad chráni len zmeny v účte (e-mail a Sheet sa
  zapíšu aj v náhľade, použi `isPreview()`), strop počtu zmien za beh, label skriptu na zmenenej položke, rozsah
  cez ID alebo label.

## 1.0.4 (7. 12. 2026)

- **Skripty a testy:** komentáre, docstringy a texty výpisov sú prepísané všeobecne, bez príkladov z konkrétnych
  účtov. Príklady použitia majú neutrálne hodnoty (`rsa_lint.py`, `competitor_gap.py`). Správanie skriptov sa
  nemení.
- **Hlavička A/B testu titulkov** (`scripts/shopping_ab_test.py`) je bez kalibračných poznámok, metodika ostáva
  rovnaká.

## 1.0.3 (7. 12. 2026)

- **A/B test titulkov a obrázkov (`/shopping-ab-test`): cena a marža vo vrstvách.** Kategória s aspoň 24 produktmi
  sa pri rozdelení môže deliť aj podľa ceny (2–3 pásma) alebo marže (2 pásma), vnútri ostávajú pásma objemu
  a dvojice. Ktorý variant (bez, cena, marža) sa použije, rozhodne A/A test na histórii: `split` ponechá ten,
  pri ktorom test zachytí menší rozdiel, a všetky čísla vypíše. Na niektorých účtoch ďalšia vrstva test zostrí,
  na iných by ho zhoršila, preto nie je zapnutá natvrdo. Pevná voľba: `--extra-strata bez|cena|marza`.
- **Marža je nepovinná.** Berie sa z tabuľky marží ako pri `/product-bucketing` (`margins_file`
  a `margin_categories`, alebo `--margins`). Keď tabuľka chýba, nie je na počítači alebo je prázdna, výstup
  povie prečo a test beží s cenou alebo bez ďalšej vrstvy. Marža pomôže len vtedy, keď sa líši vnútri
  kategórie vrstiev.
- Tabuľka vrstiev ukazuje medián ceny (a marže) testovej a kontrolnej skupiny. Uložené testy sa nemenia.

## 1.0.2 (6. 12. 2026)

- **Inštalácia:** `navod-instalacia.md` má inštaláciu Pythonu 3.13 a GitHub CLI, vlastný repozitár so zdrojom
  aktualizácií, kroky pre Windows a postup registrácie Cloud projektu k Merchant API.
- **Vzorový register:** `operations/clients.example.yaml` (voliteľný, pre klientov s viacerými trhmi a pre GTM).
- **Vzorový klient:** `clients/svetloshop/brief.md` je vyplnená ukážka briefu; šablóna má pole „Cieľový vek“
  a podpriečinky pre kreatívu.
- **Texty:** playbooky, skilly a `references/` sú prejdené: opravené odkazy na sekcie a súbory, zosúladené
  rozpory (piny RSA, UTM pri produktoch, výmena videa v Demand Gen), `references/google-ads-api-updates.md`
  je prehľad stavu API namiesto denníka, príkazy rátajú s Windows.
- **Skripty:** hlavičky sú bez histórie zmien; zmeny nástroja sú v tomto súbore.

## 1.0.1 (6. 12. 2026)

- **Google Sheets:** `/pripojenie` má stĺpec „Sheet“ (číta service account Sheet zmien klienta?). Návody popisujú
  konektory Google Sheets a Google Drive v aplikácii Claude aj service account pre Sheet zmien
  (`navod-instalacia.md`, krok 6).
- **Denná kontrola bez automatiky:** v kópii, kde si automatiku nikto nezapol (vždy na Windows), spustí
  `/denna-kontrola` po kontrole aj archív zmien, históriu cien a monitor slov.
- **Aktualizácie:** `navod-tim.md`, krok 3, nastavuje `git config pull.rebase false`; bez neho sťahovanie
  aktualizácií skončilo chybou. Kto má kópiu zo skoršej verzie, spustí príkaz raz ručne.
- **Windows:** poistka proti tajomstvám pri commite si nájde Python z `.venv`; návod má postup pre token a GA4.
- **Vzorové účty** z konfigurácií treba po inštalácii odstrániť (`navod-tim.md`, krok 7).

## 1.0.0

- Prvá verzia.

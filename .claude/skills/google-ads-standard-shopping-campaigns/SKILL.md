---
name: google-ads-standard-shopping-campaigns
description: Expertné plánovanie, štruktúrovanie a setup Klasických nákupných kampaní (Standard Shopping) v Google Ads pre e-commerce. Pokrýva hybridný setup popri PMax (Zombie Resurrection, Brand Guardian, Margin Defender, Clearance Liquidation), optimalizáciu feedu (Product Titles, Custom Labels, obrázky, popisy), štruktúru kampaní (Query Sculpting cez priority a negatíva v 3-tier aj 2-tier verzii, SPAGs), 2-fázový bidding (Manual CPC / Max Clicks → tROAS) a optimalizačnú rutinu (Search terms audit, vylučovanie produktov, bid modifiers, Impression Share, NCA). Použi vždy, keď používateľ rieši "Google Nákupy", "Standard Shopping", "klasické nákupné kampane", "optimalizáciu feedu pre nákupy", "zombie produkty", "ochranu brandu v nákupoch", "marginovú ochranu", "query sculpting", "SPAGs", "získanie kontroly nad PMax", alebo pýta alternatívu k Performance Max pre e-commerce. Spúšťa sa aj pri e-commerce, keď treba transparentnosť dopytov, kontrolu nad bidmi alebo PMax utráca na zlé produkty.
---

# Google Ads — Standard Shopping kampane (Klasické nákupy)

Skill na profesionálne plánovanie a optimalizáciu Standard Shopping kampaní. Tieto kampane sú chirurgický nástroj (sniper) oproti PMax-u (shotgun) — používame ich tam, kde potrebujeme maximálnu transparentnosť, presnú alokáciu rozpočtu a ochranu marže.

## Ako tento skill používať

Pred návrhom setupu **musíš zistiť 4 veci**:

1. **Dáta a rozpočet** — ide o nový e-shop (potrebuje dáta) alebo zabehnutý účet s históriou?
2. **Kvalita feedu** — má Google Merchant Center bez chýb? Používa Custom Labels?
3. **Súbeh s PMax** — beží v účte aj PMax kampaň? Ak áno, aký je jej výkon?
4. **Obchodný cieľ** — aký problém riešime (zombie produkty, ochrana marže, čistý brand, výpredaj, nový účet)?

Bez týchto informácií nenavrhuj setup — opýtaj sa.

Pre pokročilé taktiky viď `references/shopping-tactics.md` (destilát).

---

## 1. Kedy použiť Standard Shopping (Hybrid Setup s PMax)

Standard Shopping nie je náhrada PMax-u, ale jeho **chirurgické doplnenie**. Navrhni ho v týchto špecifických scenároch:

| Scenár | Problém | Riešenie cez Standard Shopping |
|---|---|---|
| **Zombie Resurrection** | PMax utráca 80 % budgetu na top 10 produktov, zvyšok katalógu ignoruje. | Vytvor Standard Shopping s **Maximize Clicks** (so stropom CPC) len pre zombie produkty: schválené, na sklade, s <10 kliknutiami/mesiac (jadro = cielené produkty s 0 zobrazeniami, hlási ho `/feed-audit`; produkty mimo všetkých kampaní zombie nie sú, tam sa rozhoduje o štruktúre). Oživíš "mŕtve" produkty. Produkty, ktoré míňajú bez konverzie, sem nepatria. |
| **Margin Defender** | PMax nerozlišuje produkty podľa ziskovosti, iba obratu. | Odčleň nízkomaržové produkty do Standard Shopping s prísnymi **Bid caps** (max CPC). Ochráni maržu. |
| **Brand Guardian** | PMax kanibalizuje brandové výrazy za drahé kliky a umelo si dvíha ROAS. | Vylúč značku z PMax (Brand Exclusions). Vytvor vyhradenú Standard Shopping kampaň pre brandové dopyty pomocou **Query Sculptingu** (priorizácia + negatívne slová). |
| **Clearance Liquidation** | Potrebuješ vyčistiť sklad za pár dní, PMax sa spolieha na históriu. | Standard Shopping s agresívnym **Manual CPC** — donútiš systém ihneď nakupovať traffic bez learning fázy. Pri akcii najprv `operations/playbooks/akcia-skill.md`: ceny cez `sale_price` s `sale_price_effective_date` (nie prepisom `price`), kampaň pripravená a schválená 3–4 dni vopred, a od 1. 11. do konca sezóny novú kampaň len so súhlasom používateľa (pravidlo „bez zmien štruktúry“). |
| **Nový účet** | PMax sa spustiť dá aj bez histórie (Max. hodnota konverzií bez cieľa), ale bez konverzných dát sa učí pomaly a ťažko sa kontroluje; cieľ (tROAS) až od 50 konverzií mesačne. | Začni so Standard Shopping na **Manual CPC**, pri nízkom rozpočte (pod 500 klikov mesačne) na **Maximize Clicks s CPC limitom**, pre získanie prvotných konverzných dát. Potom buď prepni na tROAS (od 50 konverzií), alebo použi dáta ako základ pre PMax. |

**Dôležité:** ak klient nemá žiadny z týchto problémov a PMax beží dobre, Standard Shopping nepridávaj len preto, že "viac kampaní = lepšie". V takom prípade sa sústreď na optimalizáciu PMax-u.

---

## 2. Optimalizácia feedu (základ úspechu)

Standard Shopping nemá kľúčové slová — **Google číta Product Feed z Merchant Center**. Bez kvalitného feedu kampaň zlyhá bez ohľadu na to, aký dobrý je setup.

### Product Titles (najdôležitejší atribút)

Najdôležitejšie slová idú **dopredu** — Google zobrazuje len prvých 25–70 znakov (závisí od zariadenia). Nepoužívaj propagačný text ani KAPITÁLKY.

**Vzorec podľa vertikály.** Druh produktu a značka majú byť v prvých ~35 znakoch (vidno ich aj na mobile). Značku,
ktorú ľudia hľadajú (Philips, Osram, Lenovo), daj na začiatok alebo hneď za druh; vlastnú alebo neznámu značku
až za druh. Slová ber zo skutočných dopytov (`search_term_view`, `scripts/shopping_query_product.py`),
nie z odhadu.

| Vertikála | Vzorec | Pred → po |
|---|---|---|
| Elektronika, použitý tovar | [Druh] [Značka] [Model, generácia] [kľúčové parametre] [stav] | `ThinkPad T14 i5 16GB/512GB W11 B` → `Použitý notebook Lenovo ThinkPad T14, i5, 16 GB / 512 GB, Windows 11, trieda B` |
| Dom a bývanie (svietidlá) | [Druh s rozlišujúcim slovom] [Značka] [Model] [materiál] [pätica / zdroj] [farba] | `Luster LUMEX Aura \| 3xE27 \| čierny` → `Závesný luster LUMEX Aura, kov, 3× E27, čierny` |
| Technický a spotrebný tovar (žiarovky, príslušenstvo) | [Druh] [Značka] [použitie] [farba] [balenie] | `OSRAM žiarovka do rúry, teplá biela, 2ks` → `Žiarovka do rúry OSRAM, teplá biela, 2 ks` (technické parametre len zo stránky produktu) |
| Oblečenie, obuv | [Značka] [Druh] [pohlavie] [farba] [veľkosť] [materiál] | `Topánky na beh` → `Nike Air Zoom Pegasus 39 bežecké topánky, pánske, modré, veľ. 43` |

- **Rozlišujúce slovo druhu** (závesný / stropný luster, vonkajšie / vnútorné svietidlo, použitý / nový) patrí do
  titulku, aj keď je v `product_type`. Google páruje dopyt hlavne s titulkom a ľudia rozlišujúce slovo hľadajú.
- **Nevymýšľaj parametre.** Rozmer, uhlopriečku či materiál doplň len z feedu alebo zo stránky produktu.
- **Chýbajúci druh** nájde `feed_audit.py`, sekcia D. Nový vzorec pre veľa produktov najprv ako A/B test (`/shopping-ab-test`).
- **Či sa značka hľadá, over v Keyword Planneri**, neodhaduj: `feed_audit.py --titles` vypíše hľadanosť značiek
  vybraných produktov. Značka s hľadanosťou ide dopredu, bez nej (vlastná, neznáma) na koniec titulku alebo von.
  Atribút `brand` nechaj vyplnený vždy, o zobrazení na dopyt so značkou rozhoduje aj on.
- **Zisk prináša doplnené slovo, nie nové poradie.** Preusporiadanie tých istých slov zvyčajne nič nezmení; pomáha
  slovo, ktoré ľudia hľadajú a titulok ho nemal. Slová po produktoch: `feed_audit.py --titles` (dopyty priradené
  produktu, kliky, hľadanosť). Slovo s konverziami daj dopredu spolu s druhom produktu.
- **Slová z titulku neodoberaj** bez dôvodu. Aj slovo, ktoré vyzerá zbytočne, môže párovať dopyt; odober len
  promo text, opakovanie a to, čo o produkte neplatí.
- **Tvar slova podľa hľadanosti:** jednotné alebo množné číslo a prídavné meno v tvare, ktorý ľudia píšu
  („stropné svietidlá“, nie „strop. svietidlo“); pri pochybnosti porovnaj oba tvary v Keyword Planneri.
- **Cudzia značka ani obchod do titulku nepatria** („lustre ikea“, značka konkurenta), ani keď majú vysokú
  hľadanosť. Použi druhové pomenovanie. `--titles` také slová označí, konkurentov klienta posúď sám.
- **Titulok a popis píš naraz**, aby sa neopakovali: popis začni tým, čo sa do titulku nezmestilo.

### Product Descriptions (často zanedbávané)

Google používa aj popisy produktov na matchovanie dopytov — nie len titulky. Najdôležitejšie informácie daj do **prvých 150–200 znakov**, pretože zvyšok sa v mnohých umiestneniach orezáva. Popis by mal obsahovať typ produktu, kľúčové vlastnosti, materiál, primárne use cases a hlavné benefity. Nepíš marketingové frázy — píš konkrétne atribúty, ktoré Google vie matchnúť na dopyty.

### Doplnkový feed v Google Sheets (úpravy feedu)

Úpravy feedu (titulky, `brand`, `identifier_exists`, popisy, custom labels) robíme **primárne cez doplnkový feed
v Google Sheets**. Mergado len v nevyhnutnosti, je to platený nástroj: keď Sheets technicky nestačí (pravidlo nad celým feedom, ktoré
sa musí meniť s každým novým produktom). Sheet priprav rovno, nepýtaj sa, či Mergado. Sheet patrí do priečinka klienta
na zdieľanom Disku, nie do koreňa Disku. Nový Google Sheet má locale `sk_SK`: vo vzorcoch bodkočiarka, prvý hárok
„Hárok1“. V Merchant Center pripája Sheet ako doplnkový zdroj
k primárnemu feedu používateľ (service account má v MC len čítanie).

**Pripojenie v Merchant Center (Next):**
1. Ak to účet ešte nemá: Nastavenia → Doplnky (Add-ons) → **Advanced data source management** → Pridať. Bez
   tohto doplnku sa doplnkový zdroj pridať nedá.
2. Nastavenia → Zdroje údajov → Doplnkové zdroje → Pridať doplnkové údaje o produktoch → Google Sheets →
   **vytvoriť nový Sheet zo šablóny**. MC si k nemu sám pridá ako editora svoj servisný účet
   z domény `partnercontent.gserviceaccount.com`. Sheet pripravený vopred tento účet nemá a MC hlási
   „File not found“, hoci Sheet existuje a človek, ktorý ho pripája, ho vidí. Do nového Sheetu potom zapíš `id`
   a menené atribúty (náš service account ako Redaktor, alebo ručne). Riadky šablóny s nápovedou a vzorovým produktom
   zmaž a nechaj len stĺpce, ktoré meníš. Vopred pripravený Sheet sa dá použiť, len keď ho zdieľaš s týmto účtom MC.
   Jeho adresu vidno v zdieľaní ľubovoľného Sheetu, ktorý MC založil.
3. Zdroj priradiť k primárnemu feedu (rovnaký jazyk a feed label). Zdroj, ktorý je len v zozname a nie je
   priradený, nič nemení.
4. V pravidlách atribútov primárneho feedu (Zdroje údajov → primárny zdroj → Pravidlá atribútov) musí byť pri
   meniacom sa atribúte (title, description…) **Sheet nad primárnym zdrojom**. MC berie hodnotu z prvého zdroja,
   ktorý ju má; pri opačnom poradí sa nič neprepíše. MC nový zdroj často sám dá navrch predvoleného pravidla
   („All other attributes“) pre všetky atribúty; pri Sheete len so stĺpcami, ktoré meníš, to nevadí. Zdroj, ktorý je
   v pravidle, MC nedovolí zmazať: najprv ho z pravidla odstráň a koncept pravidla použi (Apply).
5. Over, že zdroj nemá **pozastavené aktualizácie**: pozastavený zdroj nové riadky nenačíta, hoci sa primárny feed
   obnovuje denne.
6. **Overenie po pripojení:** vyžiadaj ručné načítanie zdroja, do hodiny skontroluj v MC 2–3 produkty (nový titulok
   v detaile produktu) a `python3 scripts/merchant_api.py report <MC_ID>` alebo `/feed-audit`. V reklamách sa nový
   titulok objaví za 1–3 dni; od toho dňa počítaj okno vyhodnotenia. Bežné načítanie beží raz denne.

V pokynoch pre používateľa alebo klienta vždy uveď kroky 1 a 4 až 6. Pripojenie je samostatné rozhodnutie až po tom, čo
návrhy titulkov schváli používateľ alebo klient.

- **Konverzačné atribúty pre AI Mode** (`question_and_answer`, `document_link`, `related_product`, `popularity_rank`,
  `item_group_title`, `variant_option`) idú tým istým doplnkovým feedom. Riadky v správnom zápise pripraví
  `scripts/feed_conversational.py`; kedy to má zmysel, hovorí `operations/playbooks/feed-audit-skill.md`, sekcia C.

- **Hárok pre MC drž oddelene od analýzy.** MC číta jeden hárok so stĺpcami `id` a menenými atribútmi. Podklady
  (pôvodný titulok, chýbajúce slová, kliky, zdôvodnenie) patria do iného súboru alebo aspoň iného hárka; ak by Sheet
  musel byť zdieľaný širšie („každý s odkazom“), predajné čísla v ňom nesmú byť.

- **Prázdna bunka zachová pôvodnú hodnotu z primárneho feedu, nezmaže ju.** Doplnkový zdroj prepíše len atribúty, pre
  ktoré má hodnotu. Jeden hárok preto môže niesť viac atribútov naraz a riadok vyplní len tie, ktoré mení (napr.
  stĺpec `description` len pri dvoch produktoch, `brand` aj pri produktoch bez nového titulku).
- **Zmazať hodnotu** prázdnou bunkou nejde: buď pravidlo pre feed v MC s akciou vymazania atribútu, alebo odstránenie
  hodnoty v primárnom zdroji (e-shop).
- Stĺpec `id` = `offer_id` z MC, presne v rovnakom tvare. ID začínajúce `-` alebo vyzerajúce ako číslo zapisuj
  s apostrofom (`'-1001_LUSTER`), inak ho Sheets prevedie na vzorec alebo číslo.
- Doplnkový zdroj vie len meniť existujúce produkty, nové nepridá ani neodstráni.

### Custom Labels (segmentácia pre kampane)

Custom Labels (0–4) sú kľúčový nástroj pre rozdelenie produktov do kampaní a ad groups. **Preferovaný spôsob: supplemental feed cez Google Sheet** (stĺpce `id` + `custom_label_N`), napojený v Merchant Center ako doplnkový zdroj. Alternatíva je feed nástroj (Mergado, Channable, DataFeedWatch):

| Label | Použitie | Príklady hodnôt |
|---|---|---|
| **Custom Label 0** | Marža | High Margin, Medium Margin, Low Margin |
| **Custom Label 1** | Cenová hladina | Pod 20 €, 20–50 €, Nad 50 € |
| **Custom Label 2** | Predajnosť | Bestseller, Steady, Zombie (podľa dát: command `/product-bucketing`) |
| **Custom Label 3** | Sezónnosť | Leto, Zima, Celoročné |
| **Custom Label 4** | Špeciálne kampane | Výpredaj, Novinka, Brand Guardian |

Tabuľka je príklad rozdelenia, nie pevné priradenie. **Pred priradením over, ktoré labely sú voľné:** bucketing používa voľný `custom_label_N` s hodnotami `BKT_…` a A/B test titulkov vlastný label (`scripts/product_bucketing.py` ukáže obsadenosť). Label, ktorý už riadi bežiacu kampaň, neprepisuj.

**Tip pre SK/CZ trh:** Mergado je najpoužívanejší feed nástroj. Ak ho klient používa, Custom Labels sa dajú nastaviť cez pravidlá priamo v ňom.

### Obrázky

**Minimum 500 × 500 px pre všetky produkty od 31. 1. 2027** (dovtedy 100 × 100, oblečenie 250 × 250;
odporúčané 1500 × 1500 px, support.google.com/merchants/answer/6324350). Menšie obrázky Merchant Center už hlási
ako `image_too_small_for_high_resolution`; zoznam s podielom na nákladoch dá `feed_audit.py`, sekcia B6.

Produkt musí zaberať **75–90 % plochy** obrázka. Žiadne vodoznaky, texty, logá ani rámčeky. Pre vizuálne odlíšenie v aukcii zvoľ **iný uhol záberu** ako konkurencia (skontroluj SERP). Biele pozadie funguje pre Shopping lepšie ako lifestyle fotky.

### Seller Rating (často prehliadaný CTR booster)

Aktívny Seller Rating (hodnotenie predajcu) v Google Shopping výsledkoch **výrazne zvyšuje CTR** a posilňuje dôveru nakupujúcich. Over, že klient má dostatočný počet recenzií a prepojenie s recenznou platformou (Google Customer Reviews, Trustpilot, Heureka Overené zákazníkmi). Na SK/CZ trhu je Heureka často najrýchlejšia cesta k aktívnemu Seller Ratingu.

---

## 3. Štruktúra kampaní a Query Sculpting

### Query Sculpting (cielenie cez priority a negatíva)

Funkcia **Campaign Priority** v kombinácii s negatívnymi kľúčovými slovami umožňuje filtrovať dopyty do správnych kampaní. Kampane musia vždy zdieľať rozpočet (Shared Budget). Má to cenu, ktorú v návrhu pomenuj: kampaň na zdieľanom rozpočte nemôže mať Promotion mode (`operations/playbooks/akcia-skill.md`, časť 2, bod 0) a rozpočet sa medzi úrovňami nedá presúvať. Klientovi s pravidelnými akciami (Black Friday, výpredaje) preto Query Sculpting navrhuj len s týmto vedomím.

### Možnosť A: Pokročilá 3-úrovňová štruktúra (Masterclass)

Pre maximálnu kontrolu nad generickými, brandovými a špecifickými dopytmi:

| Kampaň | Priorita | Bid / Bidding | Negatíva | Zachytáva |
|---|---|---|---|---|
| **Catcher (Všeobecné)** | HIGH | Nízky bid | Názov brandu (značky e-shopu), špecifické modely/SKU | Všeobecné upper-funnel dopyty ("bežecké topánky") |
| **Brand Guardian** | MEDIUM | Manual CPC s vysokým bidom; vysoký tROAS (1000–1500 %) až od 50 nákupov za 30 dní | Špecifické modely/SKU | Dopyty obsahujúce názov tvojho e-shopu/brandu ("bežecké topánky [brand]") |
| **SKU / High Intent** | LOW | Vysoký bid (Manual CPC); tROAS až od 50 nákupov za 30 dní | Všeobecné výrazy | Len vysoko špecifické dopyty s najvyššou šancou na nákup ("Nike Pegasus 39 modré") |

### Možnosť B: Odľahčená 2-úrovňová štruktúra (Pre menšie e-shopy)

Ak je 3-úrovňový setup pre klienta zbytočne prácny na údržbu, použi jednoduchší "Brand vs. Non-Brand" lievik:

| Kampaň | Priorita | Bid / Bidding | Negatíva | Zachytáva |
|---|---|---|---|---|
| **Catcher (Non-Brand)** | HIGH | Nízky/Stredný bid | Názov brandu (značky e-shopu) | Všetky všeobecné nebrandové dopyty |
| **Brand Guardian** | LOW | Manual CPC s vysokým bidom; vysoký tROAS (1000–1500 %) až od 50 nákupov za 30 dní | Žiadne | Iba dopyty obsahujúce názov tvojho e-shopu |

**Prečo to funguje:** Google posiela dopyt najprv do kampane s najvyššou prioritou. Ak tam narazí na negatívne slovo (napr. tvoj Brand), "pretečie" do kampane s nižšou prioritou. Výsledok: generické dopyty zachytávaš lacno, špecifické draho, a svoj Brand máš dokonale pod kontrolou v samostatnej kampani bez toho, aby na ňom parazitoval PMax.

### Možnosť C: Segmentácia podľa ziskovosti (Margin-based štruktúra)

Ak je hlavným problémom klienta **radikálny rozdiel v ziskovosti produktov** (napr. PMax míňa rozpočet na obratové, ale neziskové položky — typicky e-shopy s mixom ako televízory s 5 % maržou a HDMI káble s 80 % maržou), rozdeľ kampane priamo na základe `Custom Label 0` (Marža):

| Kampaň | Segment | Bidding | Rozpočet |
|---|---|---|---|
| **High Margin produkty** | Najväčší priestor na zisk | Agresívnejší (nižší) tROAS → maximalizuj objem predaja | Voľnejší rozpočet |
| **Low Margin produkty** | Ochrana rentability | Veľmi vysoký tROAS alebo nízke limity Manual CPC | Prísne obmedzený rozpočet |

**Podmienky pre C:** cieľ žiadnej kampane nedávaj pod jej bod zvratu (DPH v hodnote ÷ marža kategórie z briefu alebo z `inputs/marze.csv`) a rátaj s tým, že prah 50 nákupov za 30 dní platí na každú kampaň zvlášť; malý e-shop delenie podľa marže väčšinou neunesie. Podklad: `/product-bucketing` s `margins_file`.

**Kedy použiť C namiesto A/B:** keď klient nerieši brand kanibalizáciu ani rozdelenie podľa intentu, ale jeho hlavný problém je, že PMax alebo jedna spoločná Shopping kampaň "prežiera" budget na nízkomaržové produkty a ziskové produkty nedostávajú dosť impresií.

**Kombinácia A/B + C:** Možnosti sa dajú kombinovať. Napr. 3-tier Query Sculpting (A) pre intent segmentáciu + v rámci každej priority tier ešte rozdelenie ad groups podľa marže (C). Toto je najkomplexnejší setup a má zmysel len pre väčšie e-shopy s dostatočným budgetom a kapacitou na údržbu.

### Štruktúra Ad Groups

- **SPAGs (Single Product Ad Groups)** pre top bestsellery — jedna ad group = jedno Item ID. Umožňuje pridávať negatívne kľúčové slová špecificky pre jeden produkt. **ID ber vždy z aktuálneho feedu:** API prijme aj ID, ktoré vo feede nie je, a skupina potom nemá zobrazenia (najčastejšie po zmene formátu ID). Po založení over strom cez `scripts/feed_audit.py` (mŕtve ID v strome); pri väčšom počte produktov deľ cez custom label, nie zoznamom ID.
- **Skupinové ad groups** pre zvyšok katalógu — zoskupené podľa Custom Labels (marža, kategória, cenová hladina).
- **Catch-All ad group** na konci — zachytí všetko, čo nepadlo do špecifických skupín. Nízky bid, slúži na objavovanie nových príležitostí.

### Špeciálne kampane mimo hlavný A/B/C setup

**Zombie Resurrection** a **Clearance Liquidation** kampane bežia ako **samostatné kampane paralelne** vedľa hlavného Query Sculpting setupu (A/B/C). Nezdieľajú s ním Shared Budget ani priority logiku — majú vlastný rozpočet a vlastnú bidding stratégiu (Maximize Clicks pre Zombie, agresívny Manual CPC pre Clearance). Produkty sa do nich filtrujú cez Custom Labels (napr. Custom Label 2: Zombie, Custom Label 4: Výpredaj) a v hlavných kampaniach sa tieto produkty vylúčia, aby sa neprekrývali.

### Príklad pomenovania

Naming konvenciu generuj podľa skillu `google-ads-naming-conventions`.

```
[typ]_[ciel]_[strategia]_[lokalita]_[produkt-alebo-publikum][_casovy-ramec, len pri ohraničenej kampani]
napr. shop_conv_maxclicks_sk_zombie-produkty
napr. shop_conv_troas1200_sk_brand-guardian
napr. shop_conv_cpc_sk_vysoky-intent-sku
napr. shop_conv_troas300_sk_vysoka-marza-elektronika
napr. shop_conv_troas600_sk_nizka-marza-televizory
```

---

## 4. Bidding stratégia (striktný 2-fázový postup)

**Nikdy nespúšťaj Standard Shopping na Target ROAS bez dát.** **Výnimka pri presune produktov:** kampaň, ktorá preberá produkty s preukázanými 50+ konverziami za 30 dní z bežiacej kampane (bucketing, migrácia) a má rovnaké meranie a ciele konverzií, môže dostať tROAS od spustenia: cieľ = dosiahnutý ROAS týchto produktov, nie pod bodom zvratu, s kontrolou na 14. deň (`operations/playbooks/bidding-strategy-selector-skill.md`, „Výnimka: presun produktov s preukázaným objemom“).

> Aktuálne zmeny Smart Biddingu (koniec target overperformance, škálovanie po krokoch, dĺžka učenia ~50 konverzií alebo 3 cykly) sú v `references/bidding-tactics.md` — načítaj pri voľbe cieľa tROAS.

### Fáza 1 — Zber dát a kontrola (Manual CPC, pri nízkom rozpočte Maximize Clicks)

Pre nové kampane/produkty spusti **Manual CPC**; keď mesačný rozpočet ÷ očakávané CPC dá pod 500 klikov mesačne, **Maximize Clicks s CPC limitom** (`bidding-strategy-selector-skill.md`, „Štart bez dát“). Ponuku a strop počítaj z hraničného CPC (marža z briefu × hodnota objednávky × miera konverzie, `bidding-strategy-selector-skill.md`, „Výpočet bodu zvratu“); bez marže náhradne 1,5–2× priemerného CPC za 60–90 dní, pri úplne novej kampani z Keyword Plannera, a v návrhu ich označ ako náhradné. **Manual CPC** použi vždy, bez ohľadu na rozpočet, pri query sculptingu cez priority, Catch-All a Clearance. Cieľom nie je okamžitá ziskovosť, ale nákup prvotných konverzných dát a nastavenie baseline. Priebežne zvyšuj bidy pre produkty s nízkym počtom zobrazení a znižuj pre tie, čo pália rozpočet bez konverzií. Trvanie: typicky **4–6 týždňov**, kým kampaň nazbiera dáta.

**Medzikrok pod prahom 50:** kampaň s aspoň 15 nákupmi za 30 dní a spoľahlivým meraním môže ísť na **Maximize Conversion Value bez cieľa** (pri vyrovnanej hodnote objednávky Maximize Conversions). Podmienky a voľba medzi nimi: `operations/playbooks/bidding-strategy-selector-skill.md`, „Spoľahlivé meranie“ a „Max. konverzie, alebo Max. hodnota“. Na novom účte bez nákupov ostáva stratégia z Fázy 1.

### Fáza 2 — Škálovanie (Target ROAS)

Keď kampaň získa **min. 50 konverzií (nákupov) za 30 dní** (štandard nástroja pre tROAS, viď `CLAUDE.md`), prepni na tROAS. Postupný prechod (nie skok) — začni s tROAS mierne pod aktuálnym skutočným ROAS (nie z okna s akciou; výšku navrhne `scripts/budget_advisor.py`, „PRAH SPLNENÝ“), nikdy však pod bodom zvratu (DPH v hodnote ÷ marža z briefu), a postupne zvyšuj (krok a čakacia doba: `operations/playbooks/bidding-strategy-selector-skill.md`).

### Špeciálne bidding pravidlá

| Scenár | Bidding |
|---|---|
| **Brand Guardian** | Štart na **Manual CPC** s vysokým bidom (výnimka pre query sculpting, `bidding-strategy-selector-skill.md`). Extrémne vysoký tROAS (1000–1500 %), pri ktorom sa reklama zobrazí len pri lacných brandových hľadaniach, až keď kampaň sama namerala 50 nákupov za 30 dní; pravidlo „nikdy tROAS bez dát“ platí aj tu. |
| **Zombie Resurrection** | Maximize Clicks **so stropom CPC** (bez marže 1,5–2× priemerného CPC účtu za 60–90 dní, `bidding-strategy-selector-skill.md`) — cieľ je objem, nie ziskovosť, ale bez stropu Max. kliknutia na lacných produktoch kupujú drahé kliky. |
| **Clearance Liquidation** | Agresívny Manual CPC — rýchly traffic bez learning fázy. Podmienky pri akcii: `operations/playbooks/akcia-skill.md`. |
| **Catch-All** | Manual CPC = 0,05 € — zachytenie zvyšného dopytu za minimálnu cenu. |

### New Customer Acquisition (underused lever)

Google Ads ponúka nastavenie **New Customer Acquisition** aj pre Shopping kampane — algoritmus vtedy biduje agresívnejšie pri predpokladanom novom zákazníkovi a konzervatívnejšie pri existujúcom. Pre DTC e-commerce klientov zameraných na rast je to jeden z najmenej využívaných nástrojov. Podmienkou je aktuálny Customer Match zoznam existujúcich zákazníkov s dostatočnou veľkosťou, inak Google nových od vracajúcich sa nerozlíši. Predvolene režim „vyššia ponuka pre nových“; režim a výšku hodnoty nového zákazníka uveď v návrhu a zapíš do briefu (`references/pmax-tactics.md`).

---

## 5. Optimalizačná rutina (post-launch checklist)

### Týždenné úlohy

- **Search Term Audit:** Prechádzaj dopyty. Vysoko performujúce slová pridaj do Product Titles vo feede. Drahé a nerelevantné dopyty okamžite vylučuj cez negatívne kľúčové slová.
- **Vylučovanie produktov:** Ak produkt minie **3× cieľovú cenu za konverziu** (pri tROAS: cenu produktu ÷ cieľový ROAS) **bez konverzie**, alebo má kliky 3 / miera konverzie kampane bez nákupu (prah brány B5 v `operations/playbooks/rozbeh-kampane-skill.md`), excludni ho z Product Group alebo presuň medzi „míňajú bez konverzie“ (`/feed-audit`). Rátaj kliky od spustenia, nie za krátke okno, a pri sezónnom tovare pozri aj 90 dní dozadu. Uvoľníš budget pre produkty, ktoré konvertujú.
- **Targeting Overlap Check:** Sleduj súbeh s PMax. Ak obe kampane cielia rovnaké produkty (a rovnaké lokality, jazyky, časy), o tom, ktorá sa zobrazí, rozhoduje **Ad Rank** — nie automaticky PMax. Kanibalizáciu diagnostikuj dátami (impresie/konverzie produktov v oboch kampaniach; `scripts/pmax_review.py`, časť 8: nad 3 % dvojíc produkt × deň v oboch kampaniach rozdeľ produkty podľa ID), nie predpokladom. Query Sculpting má prekryv medzi vlastnými úrovňami zámerne. Použi Brand Exclusions v PMax nastaveniach na ochranu brandu. **Pozor na Search Themes v PMax** — ak sú zapnuté, PMax aktívne súťaží o rovnaké dopyty ako tvoj Standard Shopping a môže mu ukradnúť impresie. Ak po spustení PMax vidíš, že dobre fungujúci Standard Shopping zrazu prestal míňať, skús v PMax Search Themes vypnúť alebo výrazne zúžiť.

### Mesačné úlohy

- **Feed Diagnostics:** Skontroluj zamietnuté produkty (disapprovals) v Merchant Centre. Pri napojenom MC použi command `/feed-audit` (celý feed cez Merchant API v1, stav pre SHOPPING_ADS, pokrytie atribútov, ceny vs. trh, prepojenie s výkonom v Ads). Feed sa má načítavať **aspoň denne**, po dennej aktualizácii cien a skladu v e-shope; 30 dní bez obnovy je hranica, po ktorej produkty expirujú, nie štandard.
- **Device & Time Bid Modifiers (len Manual CPC / Maximize Clicks):** Ak mobilný traffic konvertuje najlepšie, aplikuj pozitívny bid modifier. Neperformujúce zariadenia vylúč (-100 % bid). Pri tROAS (Fáza 2) Smart Bidding úpravy ponúk ignoruje, platí len −100 % (rovnako ako pri publikách v Search skille, sekcia 5).
- **Impression Share monitoring:** Nenechaj drahé produkty bez zobrazení. Realokuj budget do ad groups s vysokým potenciálom.
- **Custom Labels refresh:** Over, či Zombie/Bestseller štítky stále odrážajú realitu.
- **Consent Mode v2 + Enhanced Conversions (EÚ/SK trh):** Over, že klient má správne implementovaný Google Consent Mode v2. Bez toho tROAS kampane nebudú mať dosť signálov pre optimalizáciu.

---

## 6. Časté chyby, ktorým sa vyhnúť

- **Všetko v jednej ad group "All Products"** → žiadna kontrola nad bidmi, nemožnosť vylučovať dopyty pre konkrétne produkty.
- **tROAS od prvého dňa** (okrem presunu produktov s preukázaným objemom, sekcia 4) → algoritmus nemá dáta, kampaň nerozbehne alebo výkon kolíše. Vždy najprv Fáza 1 (Manual CPC, pri nízkom rozpočte Maximize Clicks s limitom).
- **Ignorovanie Product Titles** → Google nevidí tvoje kľúčové slová, vidí len feed. Zlé titles = zlé zobrazenia.
- **Žiadne Custom Labels** → nemožnosť segmentovať produkty podľa marže, sezónnosti alebo výkonu. Všetko sa mieša.
- **Standard Shopping bez Query Sculpting** → platíš rovnako za generický dopyt "topánky" ako za "Nike Pegasus 39 modré 43". Priority + negatíva sú základ.
- **Ignorovanie súbehu s PMax** → pri rovnakých produktoch rozhoduje Ad Rank, takže Standard Shopping s nízkym bidom môže prestať dostávať impresie. Oddeľ ich funkcie (rozdelenie produktov cez listing groups, vylúčenie brandu v PMax) a over v dátach, kde sa impresie reálne presúvajú.
- **Feed sa nerefreshuje** → štandard je denné načítanie po aktualizácii cien; po 30 dňoch bez obnovy produkty expirujú. Merchant Center disapprovals zastavujú produkty bez varovania.
- **Zombie produkty v PMax nechané napospas** → PMax ich nikdy neoživí. Standard Shopping s Maximize Clicks áno.

---

## 7. Výstup pre používateľa

Keď používateľ pýta návrh Standard Shopping kampane, doruč vždy:

1. **Zhodnotenie stavu** — prečo volíme Standard Shopping (Zombie, Brand Guard, Margin Defender...) a aký je vzťah k existujúcemu PMax-u.
2. **Feed odporúčania** — vzorec pre Product Titles, požiadavky na Custom Labels, stav obrázkov.
3. **Architektúra kampane** — Query Sculpting setup podľa veľkosti klienta (3-tier vs. 2-tier) alebo Margin-based štruktúra (ak je hlavný problém ziskovosť) + SPAGs pre bestsellery.
4. **Bidding stratégia** — 2-fázový postup (Manual CPC / Max Clicks → tROAS) s konkrétnymi prahmi.
5. **Optimalizačný checklist** — Search Term audit, vylučovanie produktov, kanibalizácia s PMax.
6. **KPI a očakávania** — ROAS target, Impression Share, timeline pre prechod na tROAS.
7. **Naming a UTM** — na záver pomenuj všetky kampane, ad groups a reklamy podľa skillu `google-ads-naming-conventions` a pripoj UTM parametre.
8. **Plán rozbehu** — najprv **brána B0 pred spustením**: kampaň vzniká pozastavená a zapína sa ako posledný krok; v cieľoch konverzií kampane len nákup alebo dopyt (nová kampaň inak preberie predvolené ciele účtu); lokalita „prítomnosť“; rovnaký Merchant Center, krajina predaja a feed label ako bežiace kampane (kampaň bez feed labelu ťahá produkty zo všetkých zdrojov účtu), strom produktov a zoznamy negatív hotové pred zapnutím, strop CPC z hraničného CPC; porovnanie lokalít, cieľov a vylúčení s kampaňou, ktorá v účte funguje. **Nový účet bez histórie:** porovnávať nie je s čím a zoznamy ešte neexistujú; platí `operations/playbooks/novy-ucet-skill.md` (základ účtu pred prvou kampaňou a tabuľka, čím nahradiť vstupy z histórie). Potom brány po spustení s dňami od spustenia (overenie, prvý týždeň, prechod na cieľ, prvé hodnotenie, koniec rozbehu), odhad, kedy kampaň dosiahne prah pre cieľ, a veta pre klienta, čo čakať. Postup: `operations/playbooks/rozbeh-kampane-skill.md`; termíny sa zapíšu do `operations/terminy.csv` až pri spustení.
9. **Uložiť výstup (povinné)** — ulož ako `clients/[klient]/campaigns/[YYYY-MM]-shopping-[tema].md` s hlavičkou (Skill, Stav, Poznámky).

Výstup formátuj tak, aby sa dal priamo odovzdať klientovi alebo tomu, kto má účet na starosti.

---
name: google-ads-performance-max-campaigns
description: Expertné plánovanie, štruktúrovanie a setup Performance Max (PMax) kampaní v Google Ads pre e-commerce aj Lead Gen. Pokrýva architektúru kampaní (konsolidácia vs. segmentácia podľa marže/výkonu), Feed-only prístup, Search Themes, signály publík, ochranu brandu (Brand Exclusions), hybridný setup s Standard Shopping, stratégiu biddingu, NCA (New Customer Acquisition), Final URL Expansion, ochranu pred spamom pri leadoch a Offline Conversion Tracking. Použi vždy, keď používateľ rieši "PMax", "Performance Max", "automatizované kampane", "škálovanie e-commerce", "získavanie leadov cez PMax", "štruktúru PMax", "Feed-only PMax", "kanibalizáciu brandu", "asset groups", "Search Themes v PMax", alebo keď hľadá hlavný performance kanál pre e-commerce. Spúšťa sa aj keď iný PPC skill (Shopping, Search) odkazuje na PMax.
---

# Google Ads — Performance Max (PMax)

Skill na profesionálne navrhovanie Performance Max kampaní. PMax je "shotgun" prístup — automatizácia naprieč všetkými Google sieťami (Search, Shopping, Display, YouTube, Discover, Gmail, Maps). Tvojou úlohou je navrhnúť architektúru tak, aby maximalizovala ROAS/POAS a **chránila rozpočet pred black-box nástrahami** algoritmu.

## Ako tento skill používať

Pred návrhom setupu **musíš zistiť**:

1. **Segment** — E-commerce (s produktovým feedom) alebo Služby/Lead Gen?
2. **Objem konverzií** — získava účet viac alebo menej ako 30 (tCPA) / 50 (tROAS) konverzií mesačne?
3. **Rozpočet** — aký je denný/mesačný budget a aký je cieľ (tCPA / tROAS)?
4. **Kreatívne podklady** — má klient videá a kvalitné bannery, alebo len feed? Ak klient bannery nedodá a má aspoň fotky, obrázky zloží command `/bannery` (brand manuál + orez a šablóna, `operations/playbooks/bannery-skill.md`; vzhľad sa vyberá číslom v knižnici `operations/bannery/sablony.html`, ukáž ju používateľovi). Over `clients/[klient]/creatives/pmax/` — ak tam klient nahral súbory, zaeviduj ich v návrhu (do účtu ich nahraj až po schválení návrhu používateľom) do Asset Group cez `AssetService` + `AssetGroupAssetService`, inak si ich vyžiadaj (min. 1 landscape, 1 square, 1 logo).
5. **Súbeh s inými kampaniami** — beží v účte Search a/alebo Standard Shopping? V ktorých kampaniach sa navrhované produkty predávajú dnes (sekcia 1, Nová PMax v bežiacom účte)?

Bez týchto informácií nenavrhuj architektúru — opýtaj sa.

Pre pokročilé taktiky viď `references/pmax-tactics.md` (destilát).

---

## 1. Architektúra kampaní

**Základné pravidlo:** zamedz nadmernej segmentácii. Cieľ potrebuje na kampaň **30 (tCPA) / 50 (tROAS) konverzií mesačne** (prah z `CLAUDE.md`). Ak rozdelenie kampaní spôsobí pokles pod tento prah, kampane skonsoliduj.

### Osvedčené štruktúry

| Štruktúra | Kedy použiť | Vysvetlenie |
|---|---|---|
| **Konsolidovaná** | Malé účty (pod prahom 30 / 50 conv./mes.) | Všetky produkty/služby v jednej kampani. Maximum dát pre algoritmus. |
| **Podľa marže / POAS** | Veľké e-shopy | Kampane rozdelené podľa ziskovosti (High/Med/Low margin cez Custom Labels). Zabraňuje míňaniu na obratové, no neziskové produkty. |
| **Bestsellers vs. Zombies** | E-shopy (objemové) | Jedna kampaň pre top produkty, druhá pre produkty bez impresií, ktoré PMax inak ignoruje. Či delenie podľa výkonu dáva zmysel, over commandom `/product-bucketing` (spätný test, labely, rozpočty). |
| **E-com + Lead Gen hybrid** | Klient má e-shop aj služby | Separátne PMax kampane pre každý segment — odlišné konverzné akcie, bidding, kreatíva. |

### Ochranné vrstvy (aplikuj vždy)

**Brand Exclusions:** PMax bez vylúčenia berie aj vyhľadávania tvojej značky a dvíha si nimi ROAS. Pravidlo podľa playbooku `pmax-asset-group-analyzer-skill.md` (sekcia 1):
- **Účet má (alebo dostane) brandovú kampaň** v Search alebo Standard Shoppingu (viď Shopping skill — Brand Guardian) → v PMax **brand list** (Brand Exclusions na úrovni kampane). Platí pre Search aj Shopping inventár PMax ([Google Ads Help](https://support.google.com/google-ads/answer/14505308)). Značku do zoznamu hľadaj **celou doménou** (`svetloshop.sk`), nie názvom, a over, že URL pri návrhu je web klienta: prvý návrh Googlu býva iná firma s rovnakým menom. Ak značka v databáze Googlu nie je alebo ju zoznam odmietne (názov nie je na cieľovej stránke), ostávajú frázové negatíva.
- **Bez brandovej kampane** môže PMax brand zámerne obsluhovať; rozhodnutie zapíš do briefu. Po spustení skontroluj podiel brandu (`/pmax-asset-group-analyzer`, tabuľka „Brand v PMax“): nad 30 % viditeľných nákladov PMax je to nález.
- **Negatívum v presnej zhode** („svetlo shop“) vylúči len presne ten dopyt, značka s ďalším slovom („svetlo shop lustre“) prejde. Brand list alebo frázové negatívum vylúči oboje.

**Hybridný prístup (PMax + Standard Shopping):** PMax použi na prospecting a bestsellery. Na vysoko-úmyselné dopyty, zombie produkty a kontrolu nad maržou bež popri tom Standard Shopping (viď Shopping skill — Zombie Resurrection, Margin Defender, Query Sculpting).

### Nová PMax v bežiacom účte

Nová kampaň **nededí nič**: ani brand list, ani zoznamy negatív, ani ciele. Pred návrhom prejdi:

| Krok | Čo urobiť |
|---|---|
| **Unesie to vlastná kampaň?** | Má skupina produktov dosť konverzií na prah pre cieľ (sekcia 4)? Pri pár konverziách ju nechaj v kampani, kde je, a prípadne vylúč jednotlivé produkty. Rôzne marže oddeľuj do samostatných kampaní len vtedy, keď každá unesie prah; inak má prednosť objem (konsolidácia, sekcia 1) a rozdiel marží rieš cieľom alebo vylúčením produktov. |
| **Kde sa produkty predávajú dnes** | Náklady, konverzie a kampane po produktoch za 90 dní (`shopping_performance_view`, dotaz v `rozbeh-kampane-skill.md`), len zapnuté kampane, produkty s nákladmi, bez brandovej kampane. Dve PMax nemajú zdieľať produkty (`pmax_review.py`, časť 8). Možnosti: presunúť všetko, nechať, presunúť časť. Rozhoduje používateľ. |
| **Presun** | Stará kampaň s históriou si nechá najlepšie produkty, jej rozpočet ~20 % nad ich doterajšie náklady; zvyšok ide do novej. Presun bestsellerov stojí pár dní predajov, povedz to vopred. Poradie a hodnotenie: plán rozbehu, sekcia „Presun produktov“. |
| **Rozpočet** | Z nákladov produktov za 30 dní; v návrhu pomenuj **presun oproti nárastu** a celkový rozpočet pred a po. Produkty bez histórie: orientačne ~30 % denného nákladu typickej kampane účtu. Okno so sviatočnou akciou nafukuje ROAS. |
| **Čo pripojiť** | Brand list podľa pravidla vyššie, rovnaké zoznamy negatív ako ostatné nebrandové kampane (over, že nie sú prázdne), v cieľoch kampane len nákup, lokalita „prítomnosť“. Zoznam negatív na úrovni účtu by zablokoval aj brandovú kampaň. |

Pre nový e-shop bez konvertujúcich Shopping kampaní je možnosť začať Standard Shoppingom a PMax pridať po ~15 konverziách (`references/pmax-tactics.md`).

---

## 2. Asset Groups (Skupiny podkladov)

Asset Groups nahrádzajú ad groups — kombinujú vizuály, texty a produkty.

### Pravidlá

| Pravidlo | Detail |
|---|---|
| **Tematické zoskupenie** | Rozdeľuj podľa tém a persón (napr. "bezecke topanky" vs. "crossfit topanky"), nie mechanicky podľa webových kategórií. Každý Asset Group má špecifické texty a signály publík. |
| **Vyplň všetky sloty** | Obrázky (landscape + square + portrait), logá, nadpisy (15), popisy (4), dlhé nadpisy (5). Čím viac assetov, tým viac kombinácií algoritmus testuje. Čo kontroluje `/pmax-asset-group-analyzer` (tabuľka pokrytia v `operations/playbooks/pmax-asset-group-analyzer-skill.md`), priprav už v návrhu: aspoň jeden nadpis do 15 znakov, obrázky vo všetkých troch pomeroch vrátane 4:5, video v troch orientáciách (16:9, 1:1, 9:16) a názov firmy s logom. |
| **Video je nutnosť** (okrem Feed-only) | 10–30s video. Ak video nepridáš, Google vytvorí automatické videá z obrázkov, ktoré pôsobia lacno; po nahratí vlastného videa ich vypne ([Google Ads Help](https://support.google.com/google-ads/answer/16430641)). Ďalšie AI úpravy videí (hlas, dopočítanie pomerov strán) sú predvolene zapnuté, ovláda ich nastavenie automatizácie podkladov (sekcia 6, Skryté nastavenia). |
| **Listing Groups** | V každom Asset Group označ **iba prislúchajúce produkty**. Nikdy nenechávaj "All products" vo viacerých asset groups — budú si interne konkurovať. |

### Feed-only PMax (len pre E-commerce)

Ak PMax spaľuje rozpočet na nekvalitných Display a Video plochách, vytvor **Feed-only Asset Group**: nepridávaj žiadne texty, obrázky ani videá — len prepojenie na produktový feed. Tým donútiš algoritmus míňať peniaze primárne v sieti **Google Shopping**.

**Prázdna skupina nestačí, a nie je to výlučne Shopping:**
- Vypni **všetkých 7 typov** automatizácie podkladov vrátane rozšírenia URL (sekcia 6, Skryté nastavenia), inak si Google texty, obrázky a videá doplní sám. Vypnutie nemaže podklady, ktoré už vznikli.
- Časť rozpočtu môže ísť do Searchu a videa, preto po štarte sleduj kanály (`pmax_review.py`, časť 2). Veľký podiel Searchu býva znak mŕtvych ID v strome, teda ID, ktoré feed nemá (`feed_audit.py`, sekcia I): API ich prijme bez chyby.
- Signály publík a zoznamy zákazníkov pri feed-only urobia málo, rozhoduje feed. Témy vyhľadávania dopyty vo vyhľadávaní a Shoppingu pridať môžu: používaj ich striedmo a po pridaní skontroluj dopyty. Čas venuj titulkom a stromu produktov.

**Kedy použiť Feed-only:**
- Report výkonu kanálov (alebo `scripts/pmax_review.py`) ukazuje mimo vyhľadávania a Shoppingu 40 %+ nákladov pri horšej efektivite, alebo dynamický remarketing nad ~30 % nákladov (prahy z `operations/playbooks/pmax-asset-group-analyzer-skill.md`). Ak účet ponúka prioritu kanálov (Skryté nastavenia nižšie), skús najprv ju; feed-only je ďalší krok.
- Klient nemá kvalitné vizuály/videá a nechce automaticky generované kreátivy.
- Chceš PMax ako "vylepšený Shopping" bez Display/YouTube overheadu.

---

## 3. Cielenie: Signály publík a Search Themes

V PMax publiká nefungujú ako striktné cielenie, ale ako **"signály"** (odporúčania) pre rýchlejší štart algoritmu.

### Hierarchia signálov (od najsilnejších)

| Priorita | Typ signálu | Detail |
|---|---|---|
| **1. (najsilnejší)** | 1st Party Data | Zoznamy zákazníkov (Customer Match; Google uvádza minimum 100 aktívnych používateľov za 30 dní, [Google Ads Help](https://support.google.com/google-ads/answer/6379332?hl=en)), retargetingové zoznamy. Najvyššia kvalita signálu. |
| **2.** | Custom Segments | Ľudia, ktorí vyhľadávali top 25–50 konvertujúcich KW, alebo navštevovali URL konkurencie. |
| **3.** | In-Market | Aktívne hľadajúci produkt/službu. |
| **Nepoužívať** | Affinity | Príliš široké, riedia výkon. Vynechaj úplne. |

Pre konkrétne In-market segmenty s Category ID pre danú vertikálu použi skill `google-ads-targeting-library`.

### Search Themes (Témy vyhľadávania)

Až 50 tém na Asset Group (limit Google od 2025). Pomáhajú algoritmu rýchlejšie nájsť relevantné dopyty.

**Pravidlá:**
- Používaj **2–4 slovné frázy s nákupným úmyslom**: "kupit bezecke topanky", "montaz klimatizacie bratislava".
- Vyhýbaj sa jednoslovným generickým slovám ("topánky", "klimatizácia").
- **Bez vlastnej značky a bez konkurentov.** Téma so značkou pri bežiacej brandovej kampani je nález `/pmax-asset-group-analyzer`. Na bežiacom účte ber témy z nebrandových dopytov s konverziou (`scripts/search_structure.py`), nie zo zadania; na novom účte z keyword researchu.
- **Súbeh so Search:** Search kampaň s **exact match** KW zhodným s dopytom má prednosť pred PMax. Search Themes majú **rovnakú prioritu ako phrase/broad** KW — tam rozhoduje Ad Rank. Pri súbehu so Standard Shopping na rovnaké produkty tiež rozhoduje Ad Rank. „Kanibalizácia" je teda hypotéza, ktorú treba overiť dátami (pokles impresií/konverzií v Search/Shopping po zmene v PMax), nie automatický dôsledok.

---

## 4. Bidding a rozpočet

> Aktuálne zmeny Smart Biddingu (koniec target overperformance, škálovanie po krokoch, dĺžka učenia ~50 konverzií alebo 3 cykly) sú v `references/bidding-tactics.md` — načítaj pri voľbe cieľa tCPA/tROAS.

### Fázový prístup

| Fáza | Kedy | Stratégia | Poznámka |
|---|---|---|---|
| **Fáza 1: Učenie** | Nová kampaň, pod prahom (tCPA 30 / tROAS 50 conv./mes.) | **Maximize Conversions** (Lead Gen) alebo **Maximize Conversion Value** (E-com) BEZ tCPA/tROAS | Algoritmus potrebuje voľnosť na experimentovanie. |
| **Fáza 2: Škálovanie** | Lead Gen od 30, E-com od 50 conv./mes. | **tCPA** (Lead Gen) alebo **tROAS** (E-com) | Lead gen: tCPA len s offline konverziami alebo overenou kvalitou dopytov (`/lead-review`), inak ostáva bez cieľa aj nad 30 (`bidding-strategy-selector-skill.md`, „Lead gen vs Ecommerce“). Začni na hodnote zhodnej s aktuálnou realitou, nie z okna s akciou alebo sezónnou špičkou; výšku navrhne `scripts/budget_advisor.py` („PRAH SPLNENÝ“). **Spodná hranica tROAS je bod zvratu** (DPH v hodnote ÷ marža z briefu): cieľ pod ním nedávaj, bez marže to uveď ako otvorenú otázku na klienta. Krok cieľa najviac 20 %, pri nízkej marži 5–10 % (`bidding-strategy-selector-skill.md`), ďalší krok až po 50 konverziách od zmeny (min. 14 dní, pri 100+ konverziách mesačne 7, najviac 30; ako `bidding-strategy-selector`). |

**Výnimka pri presune produktov:** kampaň, ktorá preberá produkty s preukázanými 50+ konverziami za 30 dní z bežiacej kampane (bucketing, migrácia) a má rovnaké meranie a ciele konverzií, môže dostať tROAS od spustenia: cieľ = dosiahnutý ROAS týchto produktov, nie pod bodom zvratu, s kontrolou na 14. deň (`operations/playbooks/bidding-strategy-selector-skill.md`, „Výnimka: presun produktov s preukázaným objemom“).

### Rozpočtové pravidlá

- **Denný budget:** taký, aby kampaň mohla dosiahnuť prah pre cieľ; očakávané konverzie mesačne = rozpočet ÷ CPC × miera konverzie (`google-ads-campaign-planner`, Krok 2). Pri bežiacej kampani rozpočet posudzuje `scripts/budget_advisor.py`.
- **Fáza učenia:** stav „Učenie“ podľa Google (overené 30. 12. 2026) trvá najviac 7 dní, výkon sa potom usadzuje 1–2 konverzné cykly. Náš štandard na vyhodnotenie je opatrnejší: **~50 konverzií alebo 3 konverzné cykly**, čo príde skôr. Pri SK/CZ objemoch to býva **2–6 týždňov**, pri malých objemoch aj dlhšie. PMax s väčšinou trafficu mimo Search/Shopping potrebuje dlhšie. Počas rozbehu cieľ ani stratégiu nemeň vôbec (každá zmena cieľa spúšťa čakanie znova), rozpočet najviac o 20 % a nikdy nie rozpočet a cieľ naraz (`operations/playbooks/rozbeh-kampane-skill.md`, „Čo počas rozbehu nerobiť“). Detail: `references/bidding-tactics.md`, sekcia *Dĺžka učenia*.
- **Consent Mode v2 + Enhanced Conversions (EÚ/SK trh):** bez správnej implementácie PMax nebudú mať dosť signálov — zvlášť kritické pre Maximize Conversion Value a tROAS, kde sa algoritmus spolieha na konverzné dáta.

---

## 5. Špecifiká podľa segmentu

### E-commerce

| Oblasť | Odporúčanie |
|---|---|
| **Produktový feed** | PMax je zosilňovač feedu. Titulky podľa vzorca pre vertikálu v Shopping skille, sekcia Feed: značku, ktorú ľudia hľadajú, na začiatok alebo hneď za druh produktu, vlastnú alebo neznámu až za druh. |
| **New Customer Acquisition (NCA)** | Zváž, nie automaticky: algoritmus biduje vyššie pre nových zákazníkov, bez NCA PMax často len retargetuje existujúcich a umelo si dvíha ROAS. **Podmienka:** aktuálny zoznam zákazníkov (Customer Match) s dostatočnou veľkosťou, inak Google nových od existujúcich nerozlíši. Predvolene režim „vyššia ponuka pre nových“, nie „len noví“ (`references/pmax-tactics.md`). V návrhu uveď režim a výšku hodnoty nového zákazníka a zapíš ich do briefu: denná kontrola inak nákup nových zákazníkov vidí ako druhú konverznú akciu. |
| **Final URL Expansion** | **Feed-only: OFF.** Kampaň s podkladmi a širokým katalógom: môže byť ON pre max traffic, ale **vylúč nerelevantné URL**: FAQ, blog, dodacie podmienky, košík, prihlásenie. Ak chceš 100 % kontrolu nad landing page, prepni na OFF. |
| **Feed-only prístup** | Ak Display plytva budgetom — viď sekcia 2. |

### Lead Gen / Služby / B2B

| Oblasť | Odporúčanie |
|---|---|
| **Ochrana pred spamom (kritické!)** | PMax rád generuje nekvalitné "lacné" leady z Display siete. **Zapni reCAPTCHA**, doplň kvalifikačné otázky do formulárov, a ak používaš natívne Lead Forms, pridaj manuálne schvaľovanie. |
| **Offline Conversion Tracking (OCT)** | **Absolútna nutnosť.** Importuj offline konverzie (uzavreté obchody) z CRM (Pipedrive, HubSpot, Salesforce) späť do Ads. Bez OCT algoritmus optimalizuje na počet vyplnených e-mailov, nie na skutočný zisk. |
| **Ciele a hodnota konverzií** | V cieľoch kampane len dopyt (formulár, telefonát meraný ako hovor s minimálnou dĺžkou, nie klik na číslo, alebo náhrada z briefu, kde to nejde: `references/operations-tactics.md`, „Meranie hovorov“); newsletter, klik na e-mail a podobné mäkké akcie sú sekundárne. Predvolene **Maximize Conversions**. Bidding na hodnotu len so skutočnými hodnotami dopytov (offline konverzie z CRM alebo hodnoty potvrdené klientom z briefu, blok „Dopyty a ich hodnota“); hodnoty odhadnuté od oka nestačia (`operations/playbooks/bidding-strategy-selector-skill.md`, „Max. konverzie, alebo Max. hodnota“). |
| **Final URL Expansion** | Pri Lead Gen zvyčajne **OFF** — chceš kontrolu nad tým, kam traffic smeruje. PMax inak pošle ľudí na blog alebo kariéru stránku. |

---

## 6. Optimalizácia a skryté nastavenia

### Čo kontrolovať pravidelne

| Úloha | Frekvencia | Detail |
|---|---|---|
| **Výkon kanálov** | Mesačne | Report výkonu kanálov je od 2025 v každej PMax kampani ([Google Ads Help](https://support.google.com/google-ads/answer/16260130)). U nás `/pmax-asset-group-analyzer` (`scripts/pmax_review.py`): kanály, Shopping a dynamický remarketing zvlášť, engaged-view konverzie (nad ~10 % nafukujú ROAS, `references/pmax-tactics.md`). Mimo vyhľadávania a Shoppingu 40 %+ nákladov pri horšej efektivite (alebo dynamický remarketing nad ~30 %) → najprv priorita kanálov, potom feed-only alebo výmena kreatívy. |
| **Search Terms report** | Týždenne | Dopyty PMax s nákladmi a konverziami (`campaign_search_term_view`, `scripts/search_structure.py`). Kontroluj a nerelevantné dopyty vylučuj (rozsah viď Skryté nastavenia). |
| **Asset performance** | Každé 2 týždne | Sleduj "Low" hodnotenia a nahrádzaj slabé assety. Nemeň všetky naraz. |
| **Asset refresh** | Každých 6–8 týždňov | Obmieňaj kreatívu — creative fatigue znižuje výkon aj v PMax. |

### Skryté nastavenia

- **Negatíva v PMax — zvoľ správny rozsah:** PMax podporuje negatívne KW **na úrovni kampane** (v UI aj cez API) aj zdieľané zoznamy. Predvolene vylučuj **na úrovni PMax kampane**. **Account-level negatíva** použi len pre slová nežiaduce vo **všetkých** kampaniach účtu (práca, zadarmo, bazar…) — inak zablokuješ žiaduce dopyty aj v Search/Shopping. Pred vylúčením platia poistky z `operations/playbooks/negative-keyword-skill.md` (výnimky z briefu, 90-dňové okno).
- **Vylúčené umiestnenia — len na úrovni účtu:** konkrétny web, aplikáciu alebo YouTube kanál PMax na kampani vylúčiť nedovolí. Zoznam sa vedie v účte (Nástroje → Vhodnosť obsahu → Vylúčené umiestnenia, cez API `CustomerNegativeCriterion`) a platí pre všetky kampane s obsahovou sieťou (PMax, Display, Demand Gen, Video). Pred spustením PMax s textami a obrázkami (nie feed-only) skontroluj, že účet má vylúčené kategórie mobilných aplikácií a hier a zaparkované domény; zjavne bezcenné weby (MFA) dopĺňaj po štarte z výpisu `scripts/pmax_review.py` (časť 7). Celé youtube.com vylúčiť nejde.
- **Priorita kanálov** (nastavenia kampane → „Prioritizácia kanálov“, od 10/2026, Google ju zapína postupne): obsahovej sieti a partnerom vo vyhľadávaní sa dá dať nízka priorita so stropom v % priemerného denného rozpočtu; „Kanály na Googli“ (vyhľadávanie, Shopping, YouTube, Gmail, Discover, Mapy spolu) vždy nechaj na vysokej. Pri **Lead Gen PMax s textami a obrázkami** to daj do návrhu už pri spustení (obsahová sieť nízka, strop 10–20 %), pri e-shope s dynamickým remarketingom až podľa dát z `pmax_review.py`, časť 2. **V návrhu vždy vypíš všetky tri riadky z rozhrania** (Kanály na Googli = vysoká, partneri vo vyhľadávaní a obsahová sieť = nízka so stropom) a strop uveď v % aj v mene účtu. Nastavuje človek v rozhraní; dostupnosť v účte API neukáže. Nastavenie zapíš do logu klienta, `change_event` ani archív zmien ho nezachytia. Na zdieľanom rozpočte platí pre všetky kampane na ňom. Kampaň s celkovým rozpočtom prioritu nepoužije. Detail: `references/pmax-tactics.md`, sekcia „Priorita kanálov“.
- **Automatizácia podkladov** (`campaign.asset_automation_settings`, v rozhraní nastavenia kampane): pri PMax je 7 typov (API v25): prispôsobenie textu (`TEXT_ASSET_AUTOMATION`), rozšírenie finálnej URL (`FINAL_URL_EXPANSION_TEXT_ASSET_AUTOMATION`), obrázky z webu (`GENERATE_IMAGE_EXTRACTION`), vylepšenie obrázkov (`GENERATE_IMAGE_ENHANCEMENT`), dizajnové verzie obrázkov (`GENERATE_DESIGN_VERSIONS_FOR_IMAGES`), vylepšenie videa (`GENERATE_ENHANCED_YOUTUBE_VIDEOS`) a videá z webu (`AUTOMATED_VIDEO_CRAWL`). Pri feed-only vypni všetky; ak má klient citlivý tone of voice alebo prísne právne oddelenie, tiež. Inak si Google texty a videá vytvorí sám a raz vytvorené sa v kampani „zaseknú“ (`references/pmax-tactics.md`). Nové AI úpravy videí Google zapína predvolene, pri štarte over stav. **Pri zápise nastav všetkých 7 výslovne:** API vracia len nastavené typy a nenastavené neznamená vypnuté (stav ukáže `pmax_review.py`, časť 1), zoznam sa posiela celý. **Od 4. 12. 2026 má každá nová PMax kampaň obrázky z cieľovej stránky zapnuté, aj keď sú dynamické obrázky v účte vypnuté** (rozhranie, Editor aj API; existujúce kampane sa nemenia). Pri kampani zakladanej v rozhraní ich preto odškrtni v nastaveniach kampane, sekcia Obrázky; účtové nastavenie už nestačí. Ponechaním funkcie klient potvrdzuje práva k obrázkom na stránke (fotky výrobcov, fotobanky): ak ju brief nechce vypnúť, over to s klientom.
- **Search Themes a súbeh so Search:** ak po zapnutí Search Themes v PMax vidíš v dátach pokles impresií v Search/Shopping kampaniach, zúž Search Themes alebo dôležité dopyty pokry exact match KW v Search (tie majú prednosť).

---

## 7. Časté chyby, ktorým sa vyhnúť

- **Brandová kampaň v účte a PMax bez brand listu** → PMax berie brandové dopyty, umelo si dvíha ROAS a klient platí za kliky, ktoré by dostal lacnejšie alebo zadarmo. Bez brandovej kampane je to rozhodnutie do briefu, nie chyba (sekcia 1).
- **Nadmerná segmentácia** → 5 PMax kampaní s 10 konverziami každá = žiadna z nich nemá dosť dát. Skonsoliduj.
- **tCPA/tROAS od prvého dňa** → algoritmus nemá dáta, kampaň nerozbehne. Začni bez cieľa (výnimka: presun produktov s preukázaným objemom, sekcia Bidding).
- **Žiadne video** → Google vytvorí automatické "prezentácie" z tvojich obrázkov. Výsledok: lacný look, nízky engagement, premrhaný Display budget.
- **"All products" vo viacerých Asset Groups** → interná konkurencia, rozsypané dáta.
- **Affinity publiká ako signály** → príliš široké, riedia výkon. Používaj len 1st Party, Custom Segments a In-Market.
- **Final URL Expansion ON bez vylúčení** → PMax posiela traffic na blog, FAQ, kontakt, košík. Vylúč nerelevantné URL.
- **Lead Gen bez OCT** → algoritmus optimalizuje na objem lacných e-mailov, nie na uzavreté obchody.
- **Lead Gen bez anti-spam ochrany** → PMax generuje stovky spam leadov z Display siete. reCAPTCHA + kvalifikačné otázky sú nutnosť.
- **Auto-created assets zapnuté pri citlivom klientovi** → Google vymyslí texty, ktoré nezodpovedajú brand guidelinom alebo právnym požiadavkám.
- **Zmena rozpočtu alebo cieľa nad 20 % naraz** → učenie podľa Googlu nereštartuje, ale výkon sa 1–2 konverzné cykly usadzuje a výsledok sa dovtedy nedá posúdiť. Učenie znova spúšťa len nová stratégia, zmena zloženia stratégie a zmena konverzných cieľov.
- **Ignorovanie reportu výkonu kanálov** → nevieš kde PMax míňa, platíš za nekvalitný Display traffic bez vedomia. Po spustení `/pmax-asset-group-analyzer`.
- **Bez vylúčených umiestnení v účte** → PMax s obrázkami ide na mobilné MFA weby a do aplikácií. Lead Gen s klikom na telefón či e-mail ako cieľom to ešte zosilní (konverzie sú potom takmer samé ťuknutia v obsahovej sieti a veľká časť zobrazení ide na pár MFA webov).
- **Chýbajúci Consent Mode v2** → PMax nemá dosť konverzných signálov, bidding nefunguje, CPA vyletí.

---

## 8. Výstup pre používateľa

Keď používateľ pýta návrh PMax kampane, doruč vždy:

1. **Zhodnotenie situácie** — segment klienta, budget, konverzný potenciál, existujúce kampane.
2. **Architektúra kampaní** — konsolidácia vs. segmentácia podľa marže/výkonu, hybridný setup s Shopping/Search. V bežiacom účte aj kde sa produkty predávajú dnes, čo sa presúva a rozpočet pred a po (sekcia 1).
3. **Štruktúra Asset Groups** — témy rozdelenia, Feed-only ak relevantné, Listing Groups pravidlá.
4. **Signály publík a Search Themes** — 1st party dáta, Custom Segments, konkrétne KW frázy.
5. **Bidding stratégia** — fázový prístup (Maximize Conv. → tCPA/tROAS) s konkrétnymi prahmi.
6. **Ochranné mantinely** — Brand Exclusions (brand list pri brandovej kampani, inak rozhodnutie do briefu), negatíva (kampaňové, account-level len univerzálne), vylúčené umiestnenia a kategórie aplikácií na úrovni účtu, Final URL Expansion pravidlá, OCT (pre Lead Gen), NCA (pre E-com), anti-spam opatrenia.
7. **KPI a očakávania** — realistický timeline (2–6 týždňov učenie), kedy čakať stabilný výkon.
8. **Naming a UTM** — na záver pomenuj všetky kampane a asset groups podľa skillu `google-ads-naming-conventions` a pripoj UTM parametre.
9. **Plán rozbehu** — najprv **brána B0 pred spustením**: kampaň vzniká pozastavená a zapína sa ako posledný krok; v cieľoch konverzií kampane len nákup alebo dopyt (nová kampaň inak preberie predvolené ciele účtu); lokalita „prítomnosť“; rovnaký Merchant Center, krajina predaja a feed label ako bežiace kampane (kampaň bez feed labelu ťahá produkty zo všetkých zdrojov účtu), brand list, zoznamy negatív a všetkých 7 typov automatizácie podkladov nastavených výslovne; porovnanie lokalít, cieľov a vylúčení s kampaňou, ktorá v účte funguje. **Nový účet bez histórie:** porovnávať nie je s čím a zoznamy ešte neexistujú; platí `operations/playbooks/novy-ucet-skill.md` (základ účtu pred prvou kampaňou a tabuľka, čím nahradiť vstupy z histórie). Potom brány po spustení s dňami od spustenia (overenie, prvý týždeň, prechod na cieľ, prvé hodnotenie, koniec rozbehu), odhad, kedy kampaň dosiahne prah pre cieľ, a veta pre klienta, čo čakať. Postup: `operations/playbooks/rozbeh-kampane-skill.md`; termíny sa zapíšu do `operations/terminy.csv` až pri spustení.
10. **Uložiť výstup (povinné)** — ulož ako `clients/[klient]/campaigns/[YYYY-MM]-pmax-[tema].md` s hlavičkou (Skill, Stav, Poznámky).

Výstup formátuj tak, aby sa dal priamo odovzdať klientovi alebo tomu, kto má účet na starosti.

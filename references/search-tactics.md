# Destilát taktík — search

> Destilát pokročilých taktík pre kampane typu `search`.
> Skill `google-ads-search-campaigns` (resp. príslušný skill) tento súbor načíta, keď treba pokročilé taktiky
> nad rámec základného skillu.
>
> **Poznámka o povahe taktík:** to, čo je nižšie, sú **odporúčania a jedna z možností, nie striktné ani jediné
> správne postupy** — často názory/skúsenosti z väčších trhov než SK/CZ. Ber ich ako vstup do rozhodnutia a vždy
> zváž kontext klienta (viď *Povaha taktík* v `CLAUDE.md`).

## Taktiky

### AI Max: čo čakať a ako ho zapínať

Postup: `/ai-max`, `operations/playbooks/ai-max-skill.md`.

- **Tri samostatné funkcie:** rozširovanie dopytov, prispôsobenie textu, rozšírenie URL. Zapínaj po jednej. V rozhraní sú
  pri novej kampani zapnuté všetky, cez API len rozširovanie.
- **Čakaj objem za vyššiu cenu:** v retaile typicky o niečo vyššia hodnota konverzií pri citeľne vyššej cene za konverziu a ROAS
  v priemere bez zmeny, s veľkým rozptylom oboma smermi. Veľké zlepšenie je možný výsledok, nie očakávanie.
- **Možnosť: presná zhoda + AI Max,** skôr než plošná voľná zhoda. Presné slová ostávajú a majú prednosť, rozšírenie stojí
  na nich (väčšina zobrazení AI Max vtedy vychádza z presnej zhody). Citlivé skupiny sa dajú vyňať.
- **Pasce:** konkurenčné dopyty, partneri (bežne 3–8 % zobrazení), zlé kombinácie dopyt + text + stránka, staré voľné slová.
- **Orientačne:** lepšie vychádza pri stovkách konverzií mesačne, horšie pri vyššej hodnote objednávky
  a menšom objeme; vtedy pomáha vypnúť rozširovanie dopytov. Správanie sa líši kampaň od kampane. AI Max môže brať dvojnásobok
  zobrazení za rovnaké náklady ako slová a jeho podiel na výsledku ešte nie je prínos.
- **Over, koľko dopytov je naozaj nových:** veľká väčšina nákladov AI Max môže ísť na dopyty, ktoré už pokrývajú
  frázové a presné slová. Je to prekryv, nie meranie prírastku. Výkon sleduj aj po týždňoch a po typoch kampaní.
- **Pre SK/CZ:** rozhoduje objem kampane a typ klienta, lead gen bez spätnej väzby o kvalite nezapína. Pod ~100 konverziami
  mesačne bez experimentu.

### ⏳ Koniec Dynamic Search Ads — automigrácia na AI Max (február 2027)

> ⚠️ **Toto nie je taktika ani názor — je to oznámené ukončenie produktu s tvrdým deadlinom.** Stane sa
> bez ohľadu na to, či s tým súhlasíme. Výnimka z bežnej povahy obsahu v `references/` (poznámka o povahe taktík v úvode súboru).

#### Časová os

| Dátum | Čo sa deje |
|---|---|
| 15. 4. 2026 | Google oznámil ukončenie DSA |
| 15. 6. 2026 | Tvorba DSA kampaní dočasne obnovená |
| **september 2026** | Auto-generované assety a campaign-level broad match prechádzajú na AI Max — **prebieha teraz** |
| **január 2027** | Tvorba nových DSA kampaní definitívne končí |
| **február 2027** | **Automigrácia** zvyšných DSA → AI Max Search (resp. Search s broad match + Smart Bidding) |

Pôvodný termín automigrácie bol september 2026, posunutý po spätnej väzbe inzerentov.

#### Dve veci, ktoré sa ľahko prehliadnu

1. **AI Max je už dnes DEFAULT pri zakladaní novej Search kampane.** Pri buildovaní účtu (aj cez API) ho
   treba **vedome zapnúť alebo vypnúť** — inak dostaneš default Google bez rozhodnutia.
2. **Manuálna migrácia zachová historický reporting a learnings**, automigrácia rozhodne za teba. To je
   hlavný dôvod, prečo nečakať do februára.

#### Postup

1. Zauditovať existujúce DSA kampane — **spoľahlivý signál je `ad_group.type = 'SEARCH_DYNAMIC_ADS'`**,
   nie `campaign.dynamic_search_ads_setting` (to býva vyplnené aj na bežných Search kampaniach a vyrába
   falošné poplachy). Over aj, či kampaň **aj** skupina reálne bežia.
2. Spustiť side-by-side experiment DSA vs. AI Max.
3. Migrovať cez oficiálny nástroj pred februárom 2027.

#### 🇸🇰 Kontext pre SK/CZ

- **AI Max = keywordless matching** → rizikový profil ako broad match. Bez konverzných dát míňa na
  irelevantných dopytoch skôr, než sa naučí.
- **Migrácia na AI Max nie je automaticky správna odpoveď.** Pri kampani pod **30 konverzií za 30 dní**
  (rovnaký prah ako tabuľka pripravenosti v `operations/playbooks/search-structure-skill.md`) je často predvídateľnejšie nahradiť DSA **keyword-based Search kampaňou** (phrase
  match + STAG). DSA nahradí rovnako, ale máš kontrolu a transparentné search terms.
- Pri malých rozpočtoch zváž, či sa side-by-side experiment vôbec dá vyhodnotiť. Ak nie, rozhoduj podľa
  kontroly a predvídateľnosti, nie podľa dát, ktoré signifikantné nikdy nebudú.

---

### ⏳ Jazyk Search kampaní sa už nenastavuje (od 30. 9. 2026)

Rovnako ako DSA vyššie ide o zmenu produktu, nie o taktiku.

- Ručné jazykové cielenie (`CampaignCriterion.language`) už neplatí pre Search, AI Max for Search ani pre PMax
  vo vyhľadávaní. Google páruje reklamy „podľa jazyka reklám a vstupných stránok spolu s jazykovými preferenciami
  používateľa“. Cez API pridanie jazyka Search kampani zlyhá; detail v `google-ads-api-updates.md`.
- **Pre SK trh:** SK Search kampane mávali cielenú slovenčinu aj češtinu, lebo veľa ľudí na Slovensku hľadá
  po česky. Google nepíše, ako sa po zmene zobrazujú slovenské reklamy pri
  dopytoch v češtine. Kľúčové slová v SK aj CZ preto nechávame. Ak by klesol podiel českých dopytov v SK Search
  kampaniach (report vyhľadávacích výrazov, porovnanie pred 30. 9. a po ňom), dá sa to riešiť textami reklám
  alebo stránkou, nie nastavením jazyka.

---

### ⏳ Search s obsahovou sieťou: koniec doterajšieho rozdelenia útraty (február 2027)

Google zmenu oznámil 14. 10. 2026. Zmena produktu, nie taktika; celý opis priority kanálov je v
[pmax-tactics.md](pmax-tactics.md), sekcia „Priorita kanálov“.

- V Search kampani sa dá samostatne nastaviť priorita pre vyhľadávanie Google, partnerov a obsahovú sieť. Nízka
  priorita má strop v % denného rozpočtu („podľa možností“). Google to zapína postupne, API a Editor zatiaľ nie.
- **Od februára 2027** Search kampaniam so zapnutou obsahovou sieťou zmizne doterajšie rozdelenie útraty. Kto chce
  dnešné správanie zachovať, nastaví obsahovú sieť na nízku prioritu so stropom 50 %.
- **V praxi:** obsahovú sieť v Search kampaniach štandardne nepoužívame. Týka sa to hlavne prevzatých účtov: audit,
  krok 8.14.
  Partnerov, ktorých čísla nepresvedčia, netreba hneď vypínať; nízka priorita so stropom ich dovolí testovať lacno.
- **Z nápovede Googlu (11/2026):** kampaň na **cieľový podiel zobrazení** po migrácii v obsahovej
  sieti reklamy zobrazovať prestane. Kto prioritu v Search kampani nastaví skôr než vo februári 2027, tomu nové
  nastavenie nahradí doterajšie správanie hneď.

---

### Bidding: koniec „target overperformance" (17. 8. 2026) → [bidding-tactics.md](bidding-tactics.md)

Budget-limited kampane s tCPA/tROAS už neprekonávajú svoj target — doručujú bližšie k nemu. Týka sa to aj tohto
kanála. Pri návrhu alebo revízii bidding stratégie načítaj
[bidding-tactics.md](bidding-tactics.md) → sekcia *Koniec „target overperformance"*.

### N-gramy, 90-dňová poistka a hygiena Search/DSA

- **N-gram analýza vyhľadávacích výrazov.** Rozbi výrazy na 1-, 2- a 3-slovné fragmenty a agreguj náklady a konverzie
  na fragment (`search_term_view`, pri PMax `pmax_search_terms`, okno 90 dní). Odhalí vzory plytvania, ktoré pri
  pohľade na jednotlivé dopyty nevidno. Pred vylúčením over, či fragment nezodpovedá reálnej ponuke (pri e-commerce
  názvom vo feede) — bez pokrytia → exact negatívum.
- **90-dňová poistka pred každým negatívom.** Výraz s 0 konverziami za 30 dní mohol konvertovať v inej sezóne.
  Vždy krížovo skontroluj 90 dní dozadu; kritické pri sezónnych kategóriách.
- **Brand hygiena v brand kampani.** `search_term_view` za 90 dní, regex bez brand aliasov (varianty, preklepy) →
  exact negatívum, dávka ≤ 100/deň kvôli dennému limitu operácií. Chráň sesterské značky. Bez toho si brand nafukuje
  výsledok lacnou návštevnosťou na úkor akvizičných kampaní.
- **Prekryv Brand / Core / DSA.** Negatíva vždy na kampaň s **nižšou** prioritou (typicky DSA), a to cez zdieľaný
  zoznam, nie ako account-level keyword. Brand výrazy a core kampaň sa neorezávajú — ide o upratanie, nie obmedzenie
  zásahu. Bez toho si kampane dražia navzájom a zvyšujú si vlastné CPC.
- **Migrácia konvertujúcich výrazov z PMax do Search.** Z `campaign_search_term_insight` vyber výrazy, ktoré reálne
  prinášajú leady, pridaj ich ako exact keyword do Search kampane a **súčasne ich vylúč v PMax** (inak si kampane
  konkurujú). Získaš kontrolu nad bidom, textom a landing page pri najhodnotnejšej návštevnosti.
  *U nás:* jednotlivé dopyty PMax aj s nákladmi a konverziami vracia novší report
  `campaign_search_term_view`; používa ho `scripts/search_structure.py`, ktorý rovno ukáže, ktoré dopyty PMax
  zdieľa so Search a či ich Search má ako presné slovo. Platí to pre PMax s textovými reklamami; produktové reklamy
  PMax sa zobrazujú popri textovej reklame Search.
- **Audit nadpisov:** cieľ ≥ ~11 nadpisov na RSA, hodnotenie cez `ad_group_ad_asset_view` (`performance_label`),
  s ohľadom na pinovanie; slabé nadpisy priebežne vymieňať. (Naše pravidlá pinovania majú prednosť — viď
  `google-ads-rsa-copywriting` sekcia 6.)
  *U nás:* `performance_label` pri RSA už API nevracia (všetko `NOT_APPLICABLE`). Namiesto neho report
  dáva zobrazenia, kliky a konverzie po assetoch; vyhodnocuje ich `scripts/rsa_review.py` (command `/rsa-review`).
- **Audit Quality Score:** `ad_group_criterion.quality_info` (QS 1–10) rozpadnutý na očakávaný CTR, relevanciu
  reklamy a skúsenosť na landing page — z toho vyplýva konkrétna akcia, nie len „zlepšiť QS". Postup aj meranie
  viď sekcia „Quality Score: nájsť, opraviť, zmerať“ nižšie.

### Quality Score: nájsť, opraviť, zmerať

- **Radiť podľa nákladov na slabej zložke**, nie podľa skóre; najprv vzorce naprieč účtom (rovnaké slabé nadpisy
  v 3+ skupinách, slabá landing page na celom webe). Pomlčka = málo dopytov v presnej zhode, nie zlé skóre.
- **QS sa počíta na dopytoch v presnej zhode s textom slova** → zmena typu zhody ani vylučujúce slová ho nezmenia.
- **Rovnaké slovo v dvoch skupinách s iným hodnotením** ukazuje príčinu (reklama alebo stránka, ktorou sa líšia).
- Pri rovnakej váhe opravuj v poradí **relevantnosť → landing page → miera prekliku**.
- **Relevantnosť:** slovo skupiny musí byť v nadpisoch; všeobecný nadpis nestačí. Samotný statický pin na pozíciu 1
  relevantnosť slova nezdvihne a ostatným slovám skupiny ju môže znížiť (sekcia „Piny a DKI oproti relevantnosti
  reklamy“ nižšie). Default je preto bez pinov. Ak sa pin kvôli relevantnosti použije, musí pokryť každé hlavné
  slovo skupiny: na pozíciu 1 nadpisy so slovami skupiny, spolu aspoň 3, tretí ako variant hlavného slova
  (2 len ako výnimka, `google-ads-rsa-copywriting` 6.5). Najviac relevantnosť dvíha DKI, ak prejde checklistom 7.6.
  Ostatné nadpisy voľné, slová aj do zobrazovanej cesty. Opraviť reklamu, ktorá dostáva návštevnosť.
  Pravopisný variant a synonymum slova z nadpisu mávajú v tej istej skupine relevantnosť nižšiu než samotné slovo.
- **Toľko skupín, koľko cieľových stránok**; varianty z dopytov (materiál, model, typ) si zaslúžia vlastnú skupinu a stránku.
- **Landing page:** najprv hľadať lepšiu existujúcu stránku (kategória namiesto jedného produktu, služba namiesto
  domovskej) — často stačí zmeniť URL. Až potom zadanie pre web, napísané po prečítaní stránky: slovo v title a H1,
  sľuby reklamy na stránke, duplicitné title/meta, rýchlosť na mobile. Prednosť stránky pre viac skupín.
- **Miera prekliku:** rozpočet ju nezlepší. Slabá býva pri < 11 nadpisoch a bez čísel → 15 nadpisov s konkrétnymi
  údajmi, ktoré stránka potvrdí.
- **AI Max** môže prepísať text a zmeniť URL; pri meraní opravy QS s tým rátať.
- **Meranie:** denník zmien so zložkou, na ktorú zmena mieri (pri zadaní pre web rozhoduje dátum nasadenia), kontrola
  po 14 a 30 dňoch: denná história QS po zložkách (posledný deň s hodnotením pred zmenou → teraz) a CPC, CTR a podiel
  zobrazení v rovnako dlhých oknách **proti kontrolnej skupine** (slabé skupiny tej istej kampane bez zásahu).
  Napríklad: relevantnosť sa pohne do pár dní, QS 3 → 5, CPC klesne o 16 % pri poklese o 11 % v kontrole → oprave patrí ~5 p. b.
  *U nás:* `python3 scripts/quality_score.py --client <klient> --measure <dátum zmeny> --groups <ID alebo názov skupiny>`.

### Založenie Search kampane: počty, lokálne služby, overenie

- **Blízke varianty v Keyword Planneri:** nápady vracajú varianty (poradie slov, diakritika) ako samostatné riadky
  s identickými číslami; sčítať ich = rátať ten istý dopyt dvakrát. `search_forecast.py` ich zlučuje.
- **Lokálne služby (možnosť, nie štandard):** na štart slová s mestom a cielenie na celú krajinu, neskôr kampaň bez
  mesta v presnej zhode s okruhom okolo firmy a negatívami na neobsluhované mestá. Brand vylúčiť zo služieb, pri
  názve zo všeobecných slov najprv overiť konflikt s vlastnými slovami.
- **Hlásenie o úspechu zápisu nie je overenie:** kampaň po každej etape prečítať späť a porovnať s plánom až po text
  reklám (`scripts/build_verify.py`). Posúdenie reklám trvá 1–2 dni: nezapínať v piatok.
- Štart na ručných ponukách má vlastný prah rozpočtu (bidding playbook, „Štart bez dát“); mikrokonverzie ako
  primárne nepreberáme (`bidding-tactics.md`). Pin slova na 1. nadpis: statický pin
  nepomáha, relevantnosť dvíha DKI (nižšie).

### B2B lead gen s prekrytým dopytom domácností

Platí pre B2B služby, ktorých hlavné slová hľadajú aj domácnosti (solárne systémy, batériové úložiská, tepelné čerpadlá,
okná…). Na SK je čisto firemný dopyt malý a negatívne slová domácnosti celé neodfiltrujú. Zdrojom sú agentúrne
prípadové štúdie zo zahraničia; ich čísla nie sú benchmark.

- **Všeobecné slová len ako malý samostatný test** s vlastným rozpočtom, jadro na slová s firemným zámerom (pre firmy,
  priemyselný, na halu, do skladu, pre obce) v presnej a frázovej zhode. Keď všeobecná kampaň berie väčšinu útraty bez
  kvalifikovaných dopytov, je to signál na jej stiahnutie, nie na ďalšie negatíva (pravidlo 10 % v negative-keyword
  playbooku).
- **Kvalifikácia na troch úrovniach:** slovo → text reklamy → formulár. V texte kladné vymedzenie („pre firmy,
  priemysel a samosprávy“, „od 50 kWp na kľúč“ pri solárnych systémoch), nie záporná veta o domácnostiach. Prah veľkosti len s číslom
  potvrdeným klientom.
- **Formulár s 2–3 kvalifikačnými poľami** (firma, typ prevádzky, ročná spotreba alebo náklady, termín) a výzva na
  konkrétny krok („Požiadajte o analýzu spotreby“). Je to podnet pre web klienta; kampaň ho nenahradí.
- **Rýchlosť reakcie je súčasť výkonu:** firmy oslovujú viac dodávateľov naraz, zdroje odporúčajú ozvať sa do hodiny.
  Sľub „do niekoľkých dní“ v texte alebo na stránke zvážiť s klientom.
- **Merať hovory, nie len kliknutia na číslo:** v jednom SK prípade prišlo 60 % dopytov telefonicky. Rozšírenie
  o hovor + konverzia hovorov z webu cez presmerované číslo Googlu (na SK dostupné); zdroj formulára v skrytých
  poliach (`gclid`, `gbraid`, `wbraid`, UTM).
- **Hodnotiť cenu za kvalifikovaný dopyt** z evidencie klienta (`lead_review.py`), nie CPL; dopyty porovnávať podľa
  mesiaca príchodu. Cenotvorbu na konverzie a import z CRM riadi bidding playbook (prah 30 / 50), nie prah 15 z
  pomocníka Google.

### Piny a DKI oproti relevantnosti reklamy

Orientačne, z porovnania slov v pripnutých a nepripnutých nadpisoch naprieč účtami.

- **Statický pin na pozíciu 1** relevantnosť slova v ňom nezvyšuje (slovo v nepripnutom nadpise vychádza rovnako)
  a **ostatným slovám skupiny ju znižuje**. Default „bez pinov“ ostáva, pin kvôli relevantnosti musí pokryť každé hlavné slovo.
- **DKI** dvíha relevantnosť najviac, nepripnuté aj pripnuté, rádovo o desiatky percentuálnych bodov podielu slov
  s relevantnosťou nad priemerom; pripnuté DKI však môže mať nižší CTR. V slovenčine len cez checklist
  skloňovania (RSA skill 7.6). Najsilnejšie sa to ukazuje pri e-shopoch s názvami produktov v slovách.
- Pozor pri vlastnom vyhodnocovaní: ak sa DKI zaráta medzi piny, pin vyzerá ako príčina zlepšenia.

### Piny a sila reklamy v dátach

Orientačne, z rozborov veľkého počtu účtov na väčších trhoch.

- **Piny:** väčšina reklám nepinuje a menšia časť má pripnuté všetky tri pozície. S viac pinmi klesá CTR a rastie konverzný
  pomer: medzi 0 a 2 pinmi zanedbateľne, pri troch výrazne. Všetko však pinujú najaktívnejší
  testeri, takže to nie je len zásluha pinov.
- **Sila reklamy:** v súboji dvoch RSA v jednej skupine dostáva reklama s lepšou silou výrazne viac zobrazení, no lepší CTR má
  len zhruba v polovici skupín, lepší konverzný pomer v menej než polovici a CPA skôr vyššie. Je to páka na zobrazenia, nie na
  výsledok.
- **„Excellent“:** bez pinov aspoň 11 rôznych nadpisov, ani pri 15 ho nedosiahne ani polovica reklám. Piny na dvoch
  a viac pozíciách ho vylučujú, pin na pozícii 2 znižuje silu menej než pin na pozícii 1.
- **Možnosť, ktorú nepreberáme ako štandard:** benefit alebo výzva pripnutá na pozíciu 2 a v dôležitej
  skupine dve RSA vedľa seba (bez pinov a s pinmi). Dáta medzi 0 a 2 pinmi konverzný zisk neukazujú a dve reklamy
  v skupine nie sú test (pozri [rsa-review](../operations/playbooks/rsa-review-skill.md), časť 5). Pri našich objemoch
  by bol rozdiel v CPA navyše skôr náhodný. Naše pravidlá: `google-ads-rsa-copywriting`, sekcia 6.
  Typický priebeh v živom náhľade reklamy s 15 nadpismi: bez pinu „Vynikajúca“, pin na pozícii 1
  „Priemerná“, piny na pozícii 1 aj 2 „Zlá“.

### Brand obrana podľa konkurencie, ACQ/RTN a problem-to-product dopyty

Postup z väčších e-commerce trhov; mantinely pre SK/CZ sú pri jednotlivých bodoch.

- **Brand útrata = reakcia na konkurenciu, nie predvolená položka.** Agresívne (max. impression share), keď na
  brande biddujú konkurenti, predajcovia/marketplacy (na SK/CZ typicky Alza, Mall, Heureka, Allegro, Notino),
  alebo sú nad organikou. Stiahnuť sa, keď nikto nebidduje a organika dominuje SERP. Over cez Auction insights
  brand kampane a ručnú kontrolu SERP.
- **ACQ / RTN v Search:** brand aj non-brand rozdelené podľa toho, či je používateľ minulý zákazník (customer match
  zoznam ako vylúčenie / cielenie). Brand: Max Clicks so stropom CPC, RTN s nižším stropom. Na SK/CZ zvyčajne stačí
  pozorovacie publikum minulých zákazníkov a reporting podľa neho; deliť kampane má zmysel až pri dostatku objemu.
- **Orientačný mix** (väčšie e-commerce trhy): brand do 10–15 % útraty pri ROAS rádovo 10x a viac, non-brand Search okolo pätiny pri
  1,5–2x. Vysoký brand podiel v účte = signál, že vykázaný výkon je nafúknutý dopytom, ktorý by prišiel aj tak.
- **Problem-to-product expanzia:** okrem produktových dopytov bidovať aj na problém a použitie, ktoré produkt rieši
  (napr. matrac → „bolesť chrbta po spaní", „na čom spať pri alergii"). Takéto dopyty **nevodiť na produktový detail** —
  landing page najprv odpovie na problém, potom premostí na produkt.
- **Výhoda marže:** značka s lepšou unit economics môže na kľúčové výrazy tlačiť vysoký impression share a urobiť ich
  pre konkurenciu nerentabilnými. Platí len tam, kde to marža reálne unesie, inak ide o súboj o CPC.

### Medzery oproti konkurencii: stránky konkurentov, ktoré nemáme

Prevažne SEO metóda; pre Ads z nej plynie výber konkurentov a synonymá kategórie.

- **Skutoční konkurenti** = podiel v SERP seed dopytov (platené + organický top 10) + prekryv v Auction Insights
  + prekryv slov s naším webom (0–3), nie tí, ktorých menuje klient. Auction Insights len z rozhrania.
- **Stránka konkurenta = zhluk dopytu**; porovnáva sa so stránkami nášho webu podľa zámeru, nie slovo po slove.
- **Synonymum kategórie** (býva to veľká väčšina medzier): tovar predávame, stránka pod týmto názvom nie. Pre Ads
  najlacnejšia výhra: slová do existujúcej reklamnej skupiny s existujúcou stránkou (ak unesie klik,
  `landing_page_priority.py`). Pre SEO nová stránka.
- Téma, značka, atribút = Search až po novej stránke; „tovar nemáme“ = sortiment; obsah = remarketing.
- *U nás:* `/competitor-gap` (`scripts/competitor_gap.py`): plán zadarmo, platený beh DataForSEO len po potvrdení
  a so stropom útraty, posúdenie nespárovaných stránok Claude, tabuľka medzier pre Ads aj SEO. Orientačná cena:
  veľký obchod (desaťtisíce slov) stojí pri 5 000 slovách ~0,66 $, špecializovaný SK e-shop centy.

### Kde začať so Search na veľkom e-shope: maxCPC vstupnej stránky z GA4

- **Pred stavbou kampaní over, ktoré kategórie unesú platený klik:** `maxCPC = cieľové PNO × CR × AOV` vstupnej
  stránky (= CR × AOV / cieľový ROAS) proti reálnemu CPC. Triedenie na **postaviť / opraviť / vynechať**, nie výpočet
  na cent. Typ kampane (AI Max, DSA, STAG) sa volí až po filtri.
- **Vstupy:** GA4 vstupná stránka (relácie, konverzie, tržby, transakcie), 60–90 dní, len kategórie a kolekcie,
  bez produktových detailov. Crawl: stránky pod ~3 produkty vyradiť ako tenké.
- **Triedenie podľa `headroom = maxCPC − CPC`**; vrch zoznamu „postaviť“ je prvá vlna stavby. Stránky segmentuj
  podľa zariadenia alebo trhu, ak sa výrazne líšia.
- **„Opraviť“ = dobrá AOV, dopyt aj návštevnosť, ale nekonvertuje.** Zvyčajne cena alebo radenie prvých 10–20
  produktov oproti konkurencii. **Poradie brať zo živej stránky v predvolenom radení, nie z feedu**; priemer cien
  kategórie problém skryje. Orientačný prah: produkt je drahý pri rozdiele **nad ~10 % od mediánu trhu a aspoň 3 zhodných
  ponukách** (značka aj model v titulku), inak „nedostatok dôkazov“. Najprv opraviť (cena, radenie), znova zmerať,
  až potom kampaň.
- *U nás:* CR za všetky kanály je pre non-brand optimistické (brand, e-mail, vracajúci sa) → počítaj z `google / organic`
  alebo non-brand `cpc`, pri rozdiele s nižším. Stránky s málo konverziami (orientačne < 10 za okno) zlúč s nadradenou
  kategóriou alebo daj „na test“. CPC po kategórii z `keyword_planner.py` (top of page bid) namiesto priemeru účtu.
  Ceny oproti trhu zadarmo cez Merchant API (`price_competitiveness_product_view`) a `feed-audit`. Ten istý vzorec na
  úrovni účtu je hraničný CPC v playbooku `bidding-strategy-selector`.
  **Nástroj:** `python3 scripts/landing_page_priority.py --client <klient> --goal-roas <%>` (GA4 + CPC z Ads
  a Keyword Plannera + Merchant Center, bez crawlu); čítanie v skille `google-ads-keyword-research`, krok 7 bod 6.
- *Slabina metódy:* GA4 pripíše nákup vstupnej stránke relácie, v ktorej prebehol. Pri drahom tovare s dlhým
  rozhodovaním CR kategórie vyjde mylne nízke: drahá kategória môže mať v GA4 za pol roka len pár
  nákupov, hoci Search kampaň na tú istú stránku v Ads plní cieľ ROAS. Pri stránkach so Search kampaňou
  rozhoduje ROAS Ads. Pri lacnejších kategóriách sa obe čísla zvyčajne zhodnú.

---
name: client-brief
description: Zber a uloženie klientského briefu pred spustením akéhokoľvek PPC workflow. Obsahuje štruktúrovanú šablónu s kľúčovými informáciami o klientovi (segment, trh, budget, ciele, konkurenti, tracking, špecifiká). Výstup sa uloží ako `clients/[klient]/brief.md` a ostatné skilly ho čerpajú automaticky. Použi vždy, keď sa začína práca s novým klientom, keď iný skill hlási že nemá kontext o klientovi, alebo keď používateľ povie "pracujeme pre klienta X", "nový klient", "priprav brief pre", "čo vieme o klientovi". Použi aj na aktualizáciu existujúceho briefu keď sa zmenia klientské dáta.
---

# Client Brief

Skill na zber a uloženie klientského kontextu pred spustením PPC workflow. Výstup je štruktúrovaný `.md` súbor, ktorý ostatné skilly automaticky čerpajú — takže každý ďalší skill vie hneď kto je klient, aký je segment, trh, budget a špecifiká bez opätovného pýtania.

## Ako tento skill používať

**Brief je jediný zdroj údajov o klientovi.** Šablóna zo sekcie 2 obsahuje všetko, čo nástroje potrebujú (ID účtov, kontakty, dátumy, rozpočet, ekonomiku, prístupy). Polož otázky zo sekcie 1 a všetky sekcie vyplň priamo v briefe; pri rozpočte uveď dátum a od koho číslo je.

**Pri novom klientovi:**

1. Prečítaj web (krok 0), `inputs/` a pri existujúcom účte aj účet (kampane, konverzné akcie, prepojenia).
2. Polož otázky zo sekcie 1 – len tie, na ktoré odpoveď nemáš. Povinné otázky (●) musia mať odpoveď; „nevieme“ je platná odpoveď, ale ide do sekcie briefu `Otvorené otázky na klienta`.
3. Prejdi kontrolný zoznam „Účet a prístupy“ (sekcia 1c).
4. Vyplň šablónu zo sekcie 2 a ulož ako `clients/[nazov-klienta]/brief.md`. Založ aj prázdny `clients/[nazov-klienta]/log.md` podľa šablóny zo sekcie 2b (operatívne commandy doň budú dopĺňať zistenia).
5. Ak ostali otvorené otázky, priprav dotazník pre klienta (sekcia 1b) a zapíš termín na ich doplnenie.

Zároveň vytvor celú priečinkovú kostru pre klienta (prázdne priečinky, `mkdir -p`):

```
clients/[nazov-klienta]/campaigns/
clients/[nazov-klienta]/ads/
clients/[nazov-klienta]/reports/
clients/[nazov-klienta]/inputs/
clients/[nazov-klienta]/creatives/search-image/
clients/[nazov-klienta]/creatives/gdn/
clients/[nazov-klienta]/creatives/demand-gen/
clients/[nazov-klienta]/creatives/pmax/
clients/[nazov-klienta]/creatives/video/
```

`creatives/` je miesto, kam používateľ sám nahráva obrázky/videá/bannery dodané klientom — kampaňové skilly (GDN, Demand Gen, PMax, Video) do neho pri discovery nahliadajú a súbory odtiaľ nahrávajú do účtu cez API. Vytvor všetkých 5 podpriečinkov vopred aj keď zatiaľ nie je jasné, ktoré kanály klient nakoniec použije — je lacnejšie mať prázdny priečinok navyše než ho dopĺňať dodatočne.

**Osobné údaje a citlivé podklady:** pri zakladaní priečinka a vždy, keď klient dodá kontakty zákazníkov (Customer Match, export z CRM, evidencia dopytov s menami), žiada DPA alebo spracovanie v EÚ, prečítaj `references/ai-data-bezpecnost-tactics.md` a podľa neho rozhodni, čo do priečinka patrí a čo nie. Do briefu zapíš v sekcii `Špecifiká a obmedzenia`, ak klient má požiadavky na spracovanie dát.

`inputs/` je miesto na vstupné podklady od používateľa/klienta (externé reporty, exporty z Meta/GA4, e-maily, zápisy z callov, mediaplány). Pri zbere briefu doň nahliadni — ak tam niečo je, prečítaj to a vyťaž z toho odpovede skôr, než sa začneš pýtať.

**Pri existujúcom klientovi:** načítaj `clients/[nazov-klienta]/brief.md` a over, či sú dáta aktuálne. Ak nie, aktualizuj zmenené časti.
Brief bez sekcií z webu (krok 0: „Brand a varianty názvu“, „Čo nepredávame / nerobíme“, „Fakty pre reklamy“,
„Oblasť pôsobenia“) doplň pri najbližšej práci na klientovi podľa kroku 0 a oznám to používateľovi v zhrnutí; pýtať sa na to
netreba. Briefy hromadne neprepisuj.
Brief s nevyplnenými povinnými údajmi (cieľ, marža, hodnota dopytu, rozpočet: „[doplniť]“, „TODO“, „neurčená“) pri
najbližšej práci na klientovi neprepisuj, len doň pridaj sekciu `Otvorené otázky na klienta` s tým, čo chýba, a oznám
to v zhrnutí (dotazník podľa sekcie 1b len na požiadanie).

---

## 0. Prečítaj web (pred discovery otázkami)

Najprv to, čo klient o sebe hovorí sám, potom otázky len na to, čo na webe nie je. Prečítaj (WebFetch; Firecrawl len
podľa „Platené služby“ v `CLAUDE.md`) úvodnú stránku, „O nás“, služby alebo hlavné kategórie, kontakt a FAQ či obchodné
podmienky (doprava, záruka, kam dodávajú). Zapisuj len to, čo na stránke je, so zdrojom; čo nie je, nedomýšľaj
(cenovú úroveň podľa vzhľadu webu, publikum podľa fotiek). Do briefu z toho idú štyri sekcie šablóny:

- **Brand a varianty názvu:** názov z loga a titulku, skratky, ako sa píše v texte, právny názov z pätičky alebo
  podmienok, bežné preklepy a podoba bez diakritiky. Čítajú ich brand list a vylúčenie brandu v PMax, výnimky
  vylučujúcich slov a `brand` v `operations/keyword-monitor-config.json`.
- **Čo nepredávame / nerobíme:** čo web výslovne vylučuje (FAQ, podmienky, „nerobíme…“), čo v sortimente chýba,
  hoci to konkurencia má, a čo potvrdil klient. Pri každom zdroj: web (URL), sortiment (feed, kategórie), klient
  (kto, kedy). Je to priamy vstup pre vylučujúce slová a pre texty reklám (sľub, ktorý web nesplní).
- **Fakty pre reklamy:** čísla a tvrdenia, ktoré smú byť v reklame: ceny „od“, zľavy s dátumom konca, záruka,
  doprava a jej hranica, lehoty, hodnotenie a počet recenzií, roky na trhu, certifikáty a ocenenia. Každý fakt so
  zdrojom (URL) a dátumom prečítania. Z tejto sekcie berie čísla RSA skill a kontroluje ich `scripts/rsa_lint.py
  --facts brief.md`; pred novými textami over landing page znova (`--url`), web sa mení.
- **Oblasť pôsobenia:** kam dodávajú alebo kde pracujú (celé SK, mestá, okruh, aj zahraničie), pobočky a adresa.
  Podklad pre cielenie polohy.

Čo na webe chýba a pre PPC to treba (ceny, referencie, kontakt, kam dodávajú, čo nerobia), sa zmení na discovery
otázku pre klienta, nie na odhad. Ak stránku prečítať nejde (ochrana proti robotom, obsah až v prehliadači), napíš
to a sekcie vyplň z účtu a od klienta s označením zdroja.

**Ostatné skilly:** na začiatku každého workflow over, či existuje `clients/[nazov-klienta]/brief.md`. Ak áno, načítaj ho a použi ako kontext. Ak nie, vyzvi používateľa aby spustil `client-brief` skill.

---

## 1. Discovery otázky (polož pred vyplnením šablóny)

Opýtaj sa len na to, čo nevieš z webu (krok 0), z `inputs/` alebo z účtu. Otázky sú
v štyroch blokoch: A pre každého, B len e-shop, C len služby a lead gen, D účet a prístupy (sekcia 1c). Hybrid
(e-shop aj dopyty) dostane B aj C.

**● = povinná otázka.** Bez odpovede na ňu sa nedá postaviť cieľ, rozpočet ani bidding. Odpoveď „nevieme“ zapíš tak,
ako je, číslo nevymýšľaj a neodhaduj z priemeru odboru; otázka potom ide do sekcie briefu `Otvorené otázky na klienta`
spolu s tým, čo platí dovtedy.

### A. Spoločné (každý klient)

1. ● **Základy** — názov klienta a URL webu.
2. ● **Segment** — e-commerce (predaj produktov), služby / lead gen (dopyty), alebo hybrid?
3. **Vertikála** — čo konkrétne predáva alebo ponúka (zdravotníctvo, auto, kozmetika, SaaS…)?
4. ● **Trh a jazyk** — Slovensko, Česko, oba, iné trhy?
5. ● **Konverzná akcia** — čo je výsledok, za ktorý platíme (nákup, formulár, telefonát, rezervácia…)?
6. ● **Rozpočet** — koľko mesačne na Google Ads (a na ostatné kanály, ak ich riešime)? Je suma pevná, alebo môže
   rásť, kým sa drží cieľ? Je v nej poplatok za správu, alebo ide celá do reklamy? Odkedy a dokedy platí?
7. ● **Čo je úspech** — jedna priorita: rast tržieb alebo počtu dopytov, zisk, noví zákazníci, povedomie? Tržby
   a zisk naraz na jednej kampani riadiť nejde (bidding playbook), preto chceme jednu odpoveď.
8. **Existujúce kampane** — beží niečo v Google Ads alebo Meta Ads? Aký je výkon a čo fungovalo či nefungovalo?
9. **Konkurenti** — 2–3 hlavní konkurenti (URL).
10. **Tracking** — Consent Mode v2, Enhanced Conversions, GA4, GTM, CRM, ako sa meria telefón (podrobne v sekcii 1c).
11. **Špecifiká** — obmedzenia, sezónnosť, citlivá vertikála (YMYL, zdravotníctvo, financie), požiadavky na
    spracovanie dát.
12. **Priority a organizácia** — ktoré kategórie alebo služby chce klient tlačiť a čo neinzerovať? Kedy sa má
    spustiť? Kto na strane klienta schvaľuje návrhy a texty? Aké kreatívy vie dodať (fotky, video, logo)?

### B. Ekonomika e-shopu

1. ● **Cieľ klienta** — má stanovené PNO, ROAS alebo najvyššiu cenu za objednávku? Zapíš aj **základ**: tržby s DPH
   alebo bez, z čoho sa počíta (tržby pripísané Google Ads, všetky tržby e-shopu, alebo všetky platené kanály spolu)
   a či platí za celý účet alebo po kategóriách.
2. ● **Hrubá marža** — priemerná a **po hlavných kategóriách**. Stačí rozpätie („lustre okolo 35 %, žiarovky 50 %“).
   Ak klient vie dodať tabuľku po kategóriách alebo produktoch, patrí do `clients/<klient>/inputs/marze.csv`
   (číta ju `/product-bucketing`, `margins_file`).
3. ● **Hodnota objednávky** — posiela e-shop do merania hodnotu s DPH alebo bez? Je v nej doprava?
4. **Východisko** — objednávky mesačne, priemerná hodnota objednávky, miera konverzie webu. Pri bežiacom účte
   a GA4 to prečítaj z dát, klienta sa pýtaj len pri novom e-shope.
5. **Opakované nákupy a vratky** — aký podiel zákazníkov nakúpi znova a aký podiel objednávok sa vráti alebo
   stornuje? Vstup do výpočtu bodu zvratu (bidding playbook, „Výpočet bodu zvratu“).

### C. Ekonomika služieb a lead genu

1. ● **Akceptovaná cena za dopyt** — má klient stanovené, koľko je ochotný zaplatiť za jeden dopyt (alebo za
   získaného zákazníka)? Z čoho číslo vychádza (výpočet, skúsenosť z iného kanála, odhad)?
2. ● **Hodnota zákazky a uzavretie** — akú hodnotu má priemerná zákazka (pri paušále za 12 mesiacov) a koľko
   dopytov z desiatich sa uzavrie?
3. ● **Hrubá marža na zákazke** — koľko zo zákazky ostane po priamych nákladoch? Bez nej sa strop ceny za dopyt
   nedá vypočítať, len prevziať od klienta.
4. **Opakované zákazky** — vracia sa zákazník, ako dlho trvá zmluva?
5. **Kvalita dopytu** — čo je pre klienta kvalifikovaný dopyt? Majú formulár, telefonát a chat rovnakú hodnotu?
6. **Spracovanie** — kto na dopyt reaguje a ako rýchlo? V ktorých hodinách sa dá dovolať? Evidujú sa dopyty
   niekde (CRM, tabuľka)?

### Ako z odpovedí vznikne cieľ

Postupuj v tomto poradí a do briefu zapíš, z ktorého kroku cieľ pochádza:

1. **Klient má vlastný cieľ** (PNO, ROAS, cena za dopyt). Zapíš ho v jeho podobe aj prepočítaný na to, čo vidí
   Google Ads. PNO = náklady ÷ tržby, ROAS = 1 ÷ PNO (PNO 20 % = ROAS 500 %). Ak klient ráta PNO z tržieb bez DPH
   a hodnoty konverzií v Ads sú s DPH, cieľ v Ads = (1 ÷ PNO) × DPH: PNO 20 % pri DPH 23 % je ROAS 615 %. Ak ráta
   PNO zo všetkých tržieb e-shopu, nie je to cieľ kampaní; zapíš ho ako cieľ klienta a cieľ pre Ads dohodni zvlášť.
2. **Over ho oproti bodu zvratu**, ak poznáš maržu: bod zvratu ROAS = DPH v hodnote ÷ marža (hodnoty s DPH 23 %,
   marža 40 %: 1,23 ÷ 0,40 = 308 %); pri dopytoch strop = hodnota zákazky × miera uzavretia × marža. Cieľ klienta
   pod bodom zvratu (alebo cena za dopyt nad stropom) mu povedz, nemeň ho potichu. Pri rozdielnych maržiach
   kategórií rátaj bod zvratu po kategóriách: jeden cieľ za účet nízkomaržovú kategóriu prepláca.
3. **Klient cieľ nemá, maržu áno** — cieľ navrhni z bodu zvratu s rezervou podľa bidding playbooku
   (`operations/playbooks/bidding-strategy-selector-skill.md`, „Výpočet bodu zvratu“) a daj ho klientovi odsúhlasiť.
4. **Nie je cieľ ani marža** — kampane štartujú s náhradným stropom alebo ponukou z toho istého playbooku („Strop pre Max Clicks
   bez známej marže“), cieľ ostáva v `Otvorené otázky na klienta`. Lead gen bez čísel: navrhni evidenciu dopytov
   cez `/lead-review`.

---

## 1b. Dotazník pre klienta

Na časť otázok vie odpovedať len klient (marža, cieľ, hodnota zákazky, kto platí účet). Keď po discovery ostanú
otvorené, priprav hotový text na odoslanie a ulož ho ako
`clients/<klient>/reports/YYYY-MM-DD_<klient>_dotaznik.md`:

- Len otázky, na ktoré odpoveď nemáš; čo vieš z webu alebo z účtu, sa klienta nepýtaj.
- Bežný jazyk bez skratiek a interných pojmov, pri každej otázke jedna veta, načo odpoveď použijeme. Platia pravidlá
  textov pre klienta z CLAUDE.md (bez nástrojov, „brand“); pred odovzdaním `scripts/client_text_check.py`.
- Pri číslach ponúkni ľahšiu odpoveď: rozpätie alebo výber z možností namiesto presného čísla, a „neviem“ ako
  platnú možnosť. Príklady formulácií:
  - Marža: „Koľko vám z predajnej ceny bez DPH v priemere ostane po odpočítaní nákupnej ceny alebo výroby? Stačí
    rozpätie, ideálne zvlášť pre hlavné kategórie. Podľa toho nastavíme, koľko smie reklama stáť, aby objednávka
    zarábala.“
  - PNO: „Máte stanovené, aký podiel z tržieb smie ísť na reklamu? Ak áno, rátate ho z tržieb s DPH alebo bez
    a zo všetkých tržieb e-shopu, alebo len z tých, ktoré priniesla reklama?“
  - Cena za dopyt: „Koľko ste ochotní zaplatiť za jeden dopyt? Ak číslo nemáte, pomôže nám priemerná hodnota
    zákazky a koľko dopytov z desiatich sa zvyčajne skončí zákazkou.“
- Najviac 10–12 otázok; povinné (●) navrchu.

Odpovede zapíš do briefu, príslušné riadky zo sekcie `Otvorené otázky na klienta` vymaž a termín uzavri.

---

## 1c. Účet a prístupy (kontrolný zoznam)

Prejdi pri každom novom klientovi, pri novom aj prevzatom účte. Čo sa dá, over čítaním účtu; na zvyšok sa opýtaj.
Výsledok ide do sekcie briefu `Účet a prístupy`, nevybavené body do `Otvorené otázky na klienta`. Zmeny v účte
(prepojenia, konverzné akcie) sú zápis: navrhni ich a počkaj na súhlas.

**Účet Google Ads**
- Existuje účet? Vlastníkom má byť klient (účet aj platobný profil na jeho firmu), nie agentúra ani bývalý dodávateľ.
- Prístup: prepojenie so správcovským účtom (žiadosť odošleme, správca účtu u klienta ju prijme). Zapíš ID účtu
  a ID správcovského účtu, cez ktorý sa pristupuje (`login_customer_id`).
- Nový účet: mena a časové pásmo sa po založení zmeniť nedajú, potvrď ich vopred.
- Platby: kto platí (klient kartou, alebo na faktúru), fakturačné údaje a IČ DPH v platobnom profile.
- Overenie inzerenta: kto ho na strane klienta vybaví, keď ho Google vyžiada.

**Meranie**
- Ktoré konverzné akcie existujú, ktoré sa počítajú do Konverzií a čím sa merajú (tag v Ads, import z GA4, upload).
- Consent Mode v2 a Enhanced Conversions (CLAUDE.md, „Consent Mode v2 a tracking“), automatické označovanie,
  prepojenie GA4 s Ads. Zapíš ID GA4 property a ID kontajnera GTM.
- Úprava GTM alebo GA4 je samostatná úloha, tu len stav.

**E-shop**
- Platforma e-shopu (Shoptet, WooCommerce, Shopify, vlastná): určuje, ako vzniká feed a ako sa dá meranie upraviť.
- Merchant Center: existuje, kto je vlastník, je web overený, je prepojený s Ads? Odkiaľ ide feed (aplikácia
  e-shopu, súbor, Mergado) a ako často sa načítava. Prístup na čítanie podľa CLAUDE.md („Google Merchant Center“).

**Služby a lead gen**
- Cez čo dopyty prichádzajú (formulár, telefón, e-mail, chat) a či sa každá cesta meria.
- CRM alebo evidencia dopytov a možnosť vracať do Ads výsledok dopytu (offline konverzie).

**Zaradenie do nástroja** (po vyplnení briefu, pri účte, ktorý ideme spravovať)
- `operations/daily-check-config.json`: účet s poľami `metric`, pri e-shope `margin`, `value_vat` a `returns`, `ga4_property`,
  prípadne `target_age` (CLAUDE.md, „Denná kontrola účtov“).
- Podľa CLAUDE.md, „Štandardy pri každej práci na klientovi“: naming a UTM, Sheet zmien, témy monitora slov.

**Nový alebo prázdny účet:** čo v ňom treba založiť pred prvou kampaňou (meranie, nastavenia účtu, zoznamy, publiká) a v akom poradí, je v `operations/playbooks/novy-ucet-skill.md`.

Kampaň sa nezakladá, kým účet nemeria konverziu a nemá zapnuté automatické označovanie (`scripts/launch_check.py`
to pri Search hlási ako ❌; brána B0 v `operations/playbooks/rozbeh-kampane-skill.md`). Návrh kampaní sa pripraviť dá.

---

## 2. Šablóna klientského briefu

Klientský kontext je rozdelený do **dvoch súborov**:

- **`brief.md`** (tento skill) — **stabilný** kontext: discovery (segment, budget, konkurenti, USP, tracking, publikum, LP) + trvalé pravidlá/výnimky + aktuálna štruktúra kampaní. Mení sa zriedka, prepisuje sa na mieste. Čerpajú ho kampaňové skilly aj operatíva.
- **`log.md`** (plnia operatívne commandy) — **append-only** denník: história dôležitých rozhodnutí + poznámky z weekly checkov/auditov. Rastie v čase. Formát viď sekcia 2b.

Po zbere odpovedí vyplň a ulož túto šablónu ako `clients/[klient]/brief.md`:

```markdown
# Klientský brief: [Názov klienta]

Aktualizované: [YYYY-MM-DD]

## Základné info

- **Klient:** [Názov firmy]
- **Web:** [URL]
- **Účet ID:** [Google Ads ID bez pomlčiek] | **MCC (login_customer_id):** [ID správcovského účtu, cez ktorý sa na účet pristupuje] | **Mena:** [EUR / CZK / HUF]
- **Kontakt u klienta:** [meno, rola, e-mail] · **Schvaľuje návrhy a texty:** [meno]
- **Správca účtu u nás:** [meno]
- **Termíny:** [spustenie do YYYY-MM-DD; kampaň s koncom: do YYYY-MM-DD / priebežne]
- **Segment:** E-commerce / Služby / Lead Gen / Hybrid
- **Vertikála:** [napr. zdravotníctvo, kozmetika, auto, B2B SaaS, gastro...]

## Trh a jazyk

- **Primárny trh:** [SK / CZ / AT / DE / iné]
- **Sekundárne trhy:** [ak existujú]
- **Jazyk komunikácie:** [SK / CZ / EN]
- **Lokálne zameranie:** [celé SK / konkrétne mestá: Bratislava, Košice...]

## Obchodný cieľ a konverzie

- **Hlavná konverzná akcia:** [nákup / vyplnenie formulára / telefonát / rezervácia / registrácia]
- **Sekundárne konverzie:** [napr. pridanie do košíka, zobrazenie kontaktnej stránky]
- **Priorita:** [rast tržieb / rast počtu dopytov / zisk / noví zákazníci / povedomie] — jedna
- **Cieľová CPA / ROAS:** [cieľ v podobe, akú vidí Google Ads, napr. ROAS 615 % / cena za dopyt 50 € / nevieme] ·
  **Zdroj:** [klient (kto, kedy) / vypočítané z marže / náhradný strop] — sekcia 1 skillu, „Ako z odpovedí vznikne cieľ“
- **Cieľ klienta v jeho podobe (e-shop):** [PNO X % / ROAS X % / cena za objednávku X € / nemá] · **Základ:** [tržby
  s DPH / bez DPH; z tržieb pripísaných Ads / všetkých tržieb e-shopu / platených kanálov spolu; za účet / po kategóriách]
- **Hrubá marža (e-shop):** [X % priemerne / nevieme] — z nej `budget_advisor.py` a `change_impact.py` rátajú bod zvratu a zisk po reklame; do `operations/daily-check-config.json` ide ako `margin` (napr. 0.6)
- **Marža po kategóriách (e-shop):** [kategória X %, kategória Y % / súbor `inputs/marze.csv` / nevieme] — pri
  rozdielnych maržiach bod zvratu a cieľ po kategóriách
- **Hodnoty konverzií:** [s DPH / bez DPH; s dopravou / bez] — pri hodnotách s DPH ide do konfigurácie `value_vat` (napr. 1.23)
- **Bod zvratu (e-shop):** [ROAS X % = DPH v hodnote ÷ marža; po kategóriách, ak sa marže líšia / nedá sa určiť bez marže]
- **Východisko:** [objednávky alebo dopyty mesačne, priemerná hodnota objednávky, miera konverzie webu; zdroj a obdobie]
- **Opakované nákupy a vratky (e-shop):** [X % zákazníkov nakúpi znova, X % objednávok sa vráti alebo stornuje / nevieme]

## Dopyty a ich hodnota (len Služby / Lead Gen, pri e-commerce vynechaj)

- **Priemerná hodnota zákazky:** [X € / pri paušále hodnota za 12 mesiacov / nevieme]
- **Miera uzatvorenia (dopyt → zákazka):** [X % / odhad klienta / nevieme]
- **Hodnota dopytu:** [hodnota zákazky × miera uzatvorenia = X €]
- **Hrubá marža na zákazke:** [X % / nevieme]
- **Opakované zákazky:** [zákazník sa vracia X× / zmluva trvá X mesiacov / jednorazovo]
- **Akceptovaná cena za dopyt podľa klienta:** [X € (kto, kedy, z čoho vychádza) / nemá]
- **Strop ceny za dopyt (hraničné CPA):** [hodnota dopytu × hrubá marža = X €; cieľová CPA musí byť pod ním. Ak je
  akceptovaná cena klienta nad stropom, povedz mu to]
- **Kvalifikovaný dopyt:** [čo ním je; formulár, telefonát a chat majú rovnakú hodnotu / rozdielnu]
- **Kto dopyty spracúva:** [meno / oddelenie]
- **Rýchlosť reakcie na dopyt:** [do X minút / hodín v pracovnom čase; večer a víkend: ...]
- **Dovolateľnosť:** [dni a hodiny, keď niekto dvíha telefón]
- **Evidencia dopytov:** [CRM / zdieľaná tabuľka (`/lead-review`) / žiadna]

## Budget

- **Mesačný PPC budget celkom:** [X €] · **Platí od:** [YYYY-MM-DD] · **Číslo od:** [kto]
- **Rozdelenie (ak relevantné):** Google Ads [X €] / Meta Ads [X €] / iné [X €]
- **Pevný, alebo pružný:** [pevná suma / môže rásť, kým sa drží cieľ, najviac do X €] · **Poplatok za správu:** [v sume / mimo nej]
- **Sezónnosť budgetu:** [napr. navýšenie v Q4, pokles v lete]

## Aktuálny stav kampaní

- **Google Ads:** [beží / nebeží / nový účet]
  - Kampane: [zoznam aktívnych kampaní]
  - Výkon: [CPA, ROAS, alebo "nevieme"]
- **Meta Ads:** [beží / nebeží / nový účet]
  - Kampane: [zoznam aktívnych kampaní]
  - Výkon: [CPA, ROAS, alebo "nevieme"]
- **Iné kanály:** [Heureka, Sklik, Pinterest...]

## Konkurenti

- [konkurent1.sk] — [krátka poznámka: napr. "líder trhu, silný v Search"]
- [konkurent2.sk] — [napr. "lacnejší, slabší obsah"]
- [konkurent3.sk] — [napr. "lokálny hráč v Bratislave"]

## Produkt / Služba

- **Čo predávame:** [krátky popis]
- **Hlavné USP:** [3–5 kľúčových predajných argumentov]
- **Cenová úroveň:** [premium / stredná / nízkonákladová]
- **Bestsellery / Kľúčové kategórie:** [ak e-commerce]
- **Čo chce klient tlačiť:** [kategórie alebo služby s prioritou a prečo: marža, sklad, novinka]
- **Čo neinzerovať:** [kategórie alebo služby, ktoré klient v reklame nechce; čo nepredáva vôbec, je v sekcii nižšie]
- **Sezónnosť produktu:** [napr. letná sezóna, Vianoce, celoročné]

## Brand a varianty názvu

- **Brand:** [ako ho píše web] · **Právny názov:** [z pätičky / podmienok]
- **Varianty a preklepy:** [skratky, bez diakritiky, spojené/rozdelené, časté preklepy]
- **Zdroj:** [URL, dátum]

## Čo nepredávame / nerobíme

| Čo | Zdroj | Poznámka |
|---|---|---|
| [napr. vonkajšie svietidlá] | [web URL / sortiment / klient – kto, kedy] | [napr. vylučovať `vonkajšie`, `vonkajsie`] |

## Fakty pre reklamy

| Fakt | Zdroj | Prečítané |
|---|---|---|
| [napr. doprava zadarmo od 50 €] | [URL] | [YYYY-MM-DD] |
| [napr. záruka 5 rokov na LED zdroje] | [URL] | [YYYY-MM-DD] |

Čo tu nie je, v reklame byť nesmie (skill `google-ads-rsa-copywriting`, pravidlo tvrdení); akcia s dátumom konca len do
toho dátumu.

## Oblasť pôsobenia

- **Kam dodávame / kde pracujeme:** [celé SK / mestá / okruh X km / aj CZ, HU…] · **Zdroj:** [URL]
- **Pobočky a adresa:** [ak sú]

## Cieľová skupina

- **Primárne publikum:** [napr. ženy 25–45, B2B HR manažéri, mladí rodičia]
- **Cieľový vek:** [podľa produktu, napr. „lustre 25–64“; kto a kedy určil. Zapíš aj do `target_age`
  v `operations/daily-check-config.json`, inak ho nástroje nekontrolujú. Pri Search a Shoppingu len informácia.]
- **Sekundárne publikum:** [ak existuje]
- **Geografické zameranie:** [celé SK / konkrétne regióny]

## Tracking a technické nastavenie

- **Google Analytics 4:** [áno / nie / čiastočne] · **ID property:** [číslo; do konfigurácie dennej kontroly ako `ga4_property`] · **Prepojené s Ads:** [áno / nie]
- **Search Console:** [property / nie / nemáme prístup]
- **Konverzné akcie v účte:** [názov – čím sa meria – počíta sa do Konverzií áno/nie]
- **Google Consent Mode v2:** [implementovaný / nie / nevieme]
- **Enhanced Conversions:** [áno / nie]
- **Google Merchant Center:** [MC ID, napr. 123456789 / nie / N/A] — ID potrebuje `/feed-audit`; napojenie cez Merchant API viď CLAUDE.md
- **CRM:** [HubSpot / Pipedrive / iné / nie]
- **Offline Conversion Tracking:** [áno / nie]
- **Meranie hovorov:** [hovory z reklám od X s / hovory z webu cez číslo presmerovania Google od X s / nástroj na
  sledovanie hovorov s uploadom / len klik na číslo (nedostatočné) / nedá sa nastaviť: <dôvod>; náhrada: <čo> /
  telefón nepoužívajú] — klik na číslo nie je hovor; nie každý klient meranie umožní, preto pri „nedá sa“ vždy dôvod
  a náhradu (`references/operations-tactics.md`, „Meranie hovorov“; kontrola `account_diagnostics.py`, kontrola 8)
- **GTM:** [áno / nie] · **ID kontajnera:** [GTM-XXXXXXX]
- **Auto-tagging:** [zapnutý / vypnutý]
- **UTM (účtový Final URL Suffix + `{_campaign}`):** [nastavené YYYY-MM-DD / nie]. Štandard viď skill `google-ads-naming-conventions` sekcia 3, nástroj `scripts/utm_setup.py`.

## Účet a prístupy

- **Vlastník účtu Google Ads:** [klient / agentúra / bývalý dodávateľ – treba previesť] · **Stav:** [existuje / treba založiť]
- **Náš prístup:** [prepojený so správcovským účtom YYYY-MM-DD / žiadosť odoslaná / chýba]
- **Platby:** [klient kartou / na faktúru; platobný profil na firmu klienta áno / nie]
- **Overenie inzerenta:** [hotové / prebieha / nevyžiadané; kto ho u klienta rieši]
- **Platforma e-shopu / webu:** [Shoptet / WooCommerce / Shopify / WordPress / vlastná]
- **Merchant Center:** [vlastník, web overený áno / nie, prepojený s Ads áno / nie, prístup na čítanie áno / nie]
- **Zdroj feedu:** [aplikácia e-shopu / súbor / Mergado; ako často sa načítava]
- **Cesty dopytu (lead gen):** [formulár, telefón, e-mail, chat; ktoré sa merajú]

## Otvorené otázky na klienta

Čo pri zbere briefu ostalo bez odpovede. Po doplnení riadok vymaž a údaj zapíš do príslušnej sekcie.

| Otázka | Načo ju potrebujeme | Pýtané (kedy, koho) | Dovtedy platí |
|---|---|---|---|
| [napr. hrubá marža po kategóriách] | [bod zvratu a cieľ ROAS po kategóriách] | [YYYY-MM-DD, meno] | [napr. náhradný strop CPC 1,5–2× priemeru, bez cieľa ROAS] |

## Špecifiká a obmedzenia

- **Citlivá vertikála:** [YMYL — zdravotníctvo / financie / nie]
- **Google Ads policies obmedzenia:** [napr. zdravotnícke produkty, alkohol, hazard]
- **Brand guidelines:** [prísne / voľné / nemá]
- **Interné obmedzenia:** [napr. "nesmieme cieliť konkurentov", "len SK trh"]
- **Iné dôležité info:** [sezónne uzávierky, plánované launches, rebranding...]

## Landing pages

- **Hlavná LP:** [URL]
- **Produktové / kategóriové LP:** [URL zoznam ak e-com]
- **Kontaktná stránka:** [URL]
- **Poznámky k LP:** [napr. "LP je pomalá na mobile", "chýba social proof"]

## História spolupráce

- **Spolupráca od:** [MM/RRRR]
- **Kľúčové milníky:** [napr. "máj 2025: rebrand", "Q4 2025: spustili e-shop"]
- **Čo fungovalo:** [napr. "Search non-brand má ROAS 4x"]
- **Čo nefungovalo:** [napr. "Display vždy priniesol len spam leady"]

---
<!-- — Nasledujúce dve sekcie sú stabilný operatívny kontext (mení sa na mieste). Chronologické zistenia NEPATRIA sem, ale do log.md (viď sekcia 2b). -->

## Štruktúra kampaní

*(Aktualizované [YYYY-MM-DD])*

| Kampaň | Typ | Stratégia | Denný rozpočet | Výkon (CPA/ROAS) |
|--------|-----|-----------|----------------|------------------|
| [názov] | Search / PMax / Shopping / GDN / Video | [bidding] | [X €] | [hodnota alebo "nevieme"] |

## Trvalé pravidlá a výnimky

- [napr. "`náhradné diely` NIKDY globálne negatívne — klient ich predáva, majú vlastnú kampaň"]
- [napr. "Kampane cielené len na Bratislavu"]
```

### Platnosť pravidiel

- Dočasné pravidlo (výnimka na akciu, ponuka do dátumu, obmedzenie na sezónu) má v texte „(platí do 30. 11. 2026)“.
  V nadpise podsekcie platí pre všetky pravidlá pod ním. Trvalé pravidlo značku nemá. Dátum nevymýšľaj: keď ho
  používateľ nepovie, opýtaj sa naň, alebo pravidlo zapíš bez značky.
- Prepadnuté pravidlá a nevyplnené polia vypíše `python3 scripts/brief_rules.py --client <klient>` (weekly check, krok 0d).
- Slová, ktorých sa pravidlo týka, píš v spätných apostrofoch alebo úvodzovkách (`dvere`, „14 dní na vyskúšanie“)
  a pravidlo daj do sekcie „Trvalé pravidlá a výnimky“. Podľa nich ho fronta zmien a náhľad zápisu nájdu pri návrhu,
  ktorý sa ho týka.

### Poznámky k sekcii „Otvorené otázky na klienta“

- Patrí sem každá povinná otázka (●) s odpoveďou „nevieme“ a každý nevybavený bod zo sekcie 1c. Stĺpec „Dovtedy
  platí“ hovorí, podľa čoho sa pracuje, kým odpoveď nepríde, aby sa náhradné riešenie nestalo trvalým potichu.
- Pri uložení briefu s otvorenými otázkami zapíš termín, aby sa k nim niekto vrátil (CLAUDE.md, „Termíny
  rozbehnutých vecí“):
  `python3 scripts/terminy.py add --date <o 14 dní> --client <klient> --what "Brief: otvorené otázky na klienta (marža, cieľ…)" --source "clients/<klient>/brief.md"`.
  Jeden termín na brief, nie na otázku. Keď odpovede neprídu, termín posuň a v zhrnutí povedz, čo stále chýba.
- Operatívne commandy, ktoré na chýbajúci údaj narazia (bod zvratu bez marže, tCPA bez hodnoty dopytu), ho do tejto
  sekcie doplnia namiesto poznámky v reporte.

### Poznámky k bloku „Dopyty a ich hodnota“

Pri službách a Lead Gen tento blok nahrádza hodnotu objednávky. Bez neho je cieľová CPA odhad od stola a nedá sa povedať, či kampaň zarába.

- **Výpočet:** zákazka za 2 000 €, uzavrie sa 1 dopyt z 5, hodnota dopytu je teda 400 €. Pri hrubej marži 30 % je strop ceny za dopyt 120 €. Nad ním je dopyt stratový, cieľová CPA patrí pod neho. Úplný výpočet vrátane opakovaných zákaziek a obchodnej rezervy je v `operations/playbooks/bidding-strategy-selector-skill.md` (Výpočet bodu zvratu).
- **„Nevieme“ je platná odpoveď.** Zapíš ju a číslo nevymýšľaj. Klientovi navrhni evidenciu dopytov cez `/lead-review`; po dvoch až troch mesiacoch vzniknú čísla z jeho vlastných dát.
- **Rýchlosť reakcie a dovolateľnosť** určujú rozvrh reklám a assetu Telefonát (skill `google-ads-search-assets`): reklama s výzvou zavolať nemá bežať, keď telefón nikto nedvíha. Ak dopyty z večera a víkendu čakajú do ďalšieho pracovného dňa, povedz klientovi, že to znižuje ich hodnotu. Smer je doložený, konkrétne násobky zo štúdií predajcov softvéru klientovi nesľubuj.
- **Kto blok číta:** `bidding-strategy-selector` (strop pre tCPA), `/ppc-audit` a `/lead-review`.

---

## 2b. Šablóna log.md (denník zistení — append-only)

`log.md` plnia operatívne commandy (audit, weekly-check, negative-keywords) — pridávajú nové záznamy navrch, brief.md nechávajú na pokoji. Pri novom klientovi založ prázdny:

```markdown
# Denník — [Názov klienta]

Chronologický záznam rozhodnutí a zistení. Najnovšie hore. Plné reporty v `reports/`.

## História dôležitých rozhodnutí

| Dátum | Rozhodnutie | Dôvod |
|-------|------------|-------|
| [YYYY-MM-DD] | [čo sa rozhodlo] | [prečo] |

## Poznámky z weekly checkov / auditov

### [YYYY-MM-DD] — [typ: audit / weekly check]
- [kľúčové zistenia]
- Plný report: `clients/[klient]/reports/[YYYY-MM-DD]_[klient]_[typ].md`
```

---

## 3. Ako ostatné skilly využívajú brief

Každý PPC skill na začiatku overí existenciu briefu:

```
Existuje clients/[klient]/brief.md?
  → ÁNO: načítaj, použi ako kontext, potvrď klientovi ("Pracujem s Klimaservis — SK, Lead Gen, klimatizácie. Správne?")
  → NIE: vyzvi na spustenie client-brief skillu pred pokračovaním
```

**Čo si každý skill z briefu zoberie:**

| Skill | Čo čerpá z briefu |
|---|---|
| **Search** | Segment, trh, konkurenti, tracking, YMYL flag |
| **Shopping** | Merchant Center status, kategórie, cenová úroveň |
| **GDN / Video / Demand Gen** | Segment, publikum, sezónnosť, budget |
| **PMax** | Konverzná akcia, CRM, OCT status |
| **Bidding, audit, lead-review** | Hodnota dopytu, strop ceny za dopyt, dovolateľnosť, evidencia dopytov (Lead Gen) |
| **KW Research** | Trh, jazyk, konkurenti URL, segment |
| **RSA Copywriting** | USP, cenová úroveň, CTA, brand guidelines, **Fakty pre reklamy** (aj `rsa_lint.py --facts brief.md`), Čo nepredávame |
| **Negatíva** (`/negative-keywords`) | **Čo nepredávame / nerobíme**, Trvalé pravidlá a výnimky, varianty brandu |
| **PMax, brand list** | **Brand a varianty názvu** |
| **Cielenie polohy** (Search, PMax, audit) | **Oblasť pôsobenia** |
| **Naming** | Trh (sk/cz), segment, kategórie produktov alebo služieb (názov klienta naming nepoužíva) |
| **Bidding, budget_advisor, change_impact** (e-shop) | Cieľ a jeho zdroj, hrubá marža, hodnoty konverzií s DPH / bez DPH, bod zvratu, priorita (tržby alebo zisk), rozpočet pevný alebo pružný |
| **`/product-bucketing`** | Marža po kategóriách (`inputs/marze.csv` → `margins_file`), čo chce klient tlačiť |
| **KW Research, `landing_page_priority.py`** | Cieľ ROAS alebo PNO (`--goal-roas`, `--pno`) na rovnakom základe ako tržby v GA4, marža po kategóriách |
| **Router, plán rozbehu (B0)** | Účet a prístupy, Otvorené otázky na klienta, termín spustenia |
| **Denná kontrola** (`daily-check-config.json`) | Segment → `metric`, marža → `margin`, DPH → `value_vat`, vratky a storná → `returns` (0.1 = 10 %), ID GA4 → `ga4_property`, cieľový vek → `target_age` |
| **Targeting Library** | Vertikála → správne segmenty na grep |

---

## 4. Adresárová štruktúra

```
ppc-skills-hub/
├── CLAUDE.md                          ← spoločné pravidlá a predvolené nastavenia
├── .claude/
│   ├── commands/                      ← operatívne PPC commandy
│   └── skills/
│       ├── client-brief/SKILL.md
│       └── google-ads-*/SKILL.md
├── references/                        ← znalostná báza
│   ├── targeting/*.csv                ← taxonómia cielenia
│   └── *-tactics.md                   ← destiláty taktík
└── clients/
    ├── klimaservis/
    │   ├── brief.md                   ← stabilný kontext (tento skill)
    │   ├── log.md                     ← denník zistení (operatívne commandy, append-only)
    │   ├── campaigns/                 ← výstupy kampanových skillov
    │   │   ├── 2025-06-search-montaz.md
    │   │   ├── 2025-06-kw-research-montaz.md
    │   │   └── 2025-07-pmax-setup.md
    │   ├── ads/                       ← výstupy RSA copywriting skillu
    │   │   └── 2025-06-rsa-montaz-klimatizacie.md
    │   ├── creatives/                 ← obrázky/videá dodané klientom (uklada používateľ)
    │   │   ├── search-image/
    │   │   ├── gdn/
    │   │   ├── demand-gen/
    │   │   ├── pmax/
    │   │   └── video/
    │   ├── inputs/                    ← podklady od používateľa/klienta (reporty, exporty, e-maily)
    │   └── reports/                   ← reporty, analýzy, audity
    │       └── 2026-06-09_klimaservis_ppc-audit.md
    ├── svetloshop/                   ← jeden klient, dva trhy = dva priečinky
    │   ├── brief.md
    │   ├── campaigns/
    │   ├── ads/
    │   └── reports/
    ├── svetloshop_cz/
    │   └── brief.md
    └── notebookbazar/
        └── reports/
```

**Pomenovanie klientských priečinkov:** lowercase bez diakritiky, pomlčka namiesto medzery vo viacslovných názvoch. Ak má klient viac trhov/účtov, rozlíš ich príponou trhu:
`klimaservis/`, `svetloshop/`, `svetloshop_cz/`, `notebookbazar/`

**Pomenovanie výstupných súborov:** `[YYYY-MM]-[typ-skillu]-[tema].md`
- `2025-06-search-montaz-klimatizacie.md`
- `2025-06-kw-research-montaz.md`
- `2025-07-rsa-nastenne-klimatizacie.md`
- `2025-07-pmax-vsetky-produkty.md`

---

## 5. Časté chyby, ktorým sa vyhnúť

- **Práca bez briefu** → každý skill zbiera kontext od nuly, zbytočná strata času.
- **Brief nikdy neaktualizovaný** → po 6 mesiacoch obsahuje zastarané info (starý budget, stará LP, ukončené kampane).
- **Príliš dlhý brief** → brief nie je stratégia, len kontext. Maximálne 1–2 strany kľúčových faktov.
- **Chýbajúci YMYL flag** → Claude navrhne kreativu alebo cielenie, ktoré Google zamietne (zdravotníctvo, financie).
- **Lead Gen bez hodnoty dopytu** → cieľová CPA je odhad a kampaň sa hodnotí podľa počtu dopytov, nie podľa toho, čo priniesli. Vyplň blok „Dopyty a ich hodnota“, aj keby s odpoveďou „nevieme“.
- **E-shop bez cieľa a marže** → cieľ ROAS sa prevezme z toho, čo v účte beží, a nikto nevie, či zarába. Polož otázky bloku B; pri „nevieme“ vyplň `Otvorené otázky na klienta` a zapíš termín.
- **PNO prevzaté bez základu** → PNO 20 % z tržieb bez DPH je v Ads s hodnotami s DPH ROAS 615 %, nie 500 %; PNO zo všetkých tržieb e-shopu nie je cieľ kampaní.
- **Jedna marža pre e-shop s rozdielnymi kategóriami** → jeden cieľ prepláca nízkomaržovú kategóriu a brzdí vysokomaržovú. Pýtaj sa aspoň na rozpätie po hlavných kategóriách.
- **Účet na agentúru alebo bez overeného prístupu** → pri odchode klienta alebo dodávateľa sa stratí história. Prejdi sekciu 1c pred návrhom kampaní.
- **Chýbajúci tracking status** → Search/PMax skill navrhne tCPA bez vedomia, že Consent Mode v2 nie je implementovaný.

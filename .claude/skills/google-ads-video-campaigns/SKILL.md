---
name: google-ads-video-campaigns
description: Plánovanie, štruktúrovanie a setup YouTube/Google video kampaní vrátane voľby formátu (in-stream, bumper, in-feed, Shorts, Demand Gen — jediný typ pre konverzné video od konca Video Action kampaní), funnel architektúry (TOFU/MOFU/BOFU), bidding stratégií, cielenia, vylúčení a kreatívneho briefu podľa ABCD frameworku. Použi vždy, keď používateľ rieši čokoľvek okolo video reklamy v Google Ads alebo YouTube — či už ide o "video kampaň", "YouTube reklamu", "Demand Gen", "bumper", "in-stream", "Shorts ads", brief pre videospot, štruktúru kampaní pre nového klienta, alebo aj keď len pýta "ako spustiť video na YouTube" či "aký formát zvoliť". Použi aj keď používateľ explicitne nehovorí slovo "skill" alebo nepýta plný setup — kedykoľvek sa téma dotkne YouTube/video Google Ads, otvor tento skill.
---

# Google Ads / YouTube Video Kampane

Skill na profesionálne plánovanie, štruktúrovanie a setup video kampaní v Google Ads. Pokrýva voľbu formátu, funnel architektúru, bidding, cielenie, vylúčenia a kreatívny brief.

## Ako tento skill používať

Keď používateľ príde s požiadavkou na video kampaň, **postupuj v tomto poradí** — neprehadzuj kroky, lebo bez kontextu nevieš odporučiť správny formát ani štruktúru:

1. **Zisti obchodný cieľ** — predaj, leady, návštevnosť, alebo povedomie/zvažovanie. Bez toho sa nedá zvoliť ani typ kampane, ani bidding.
2. **Zisti fázu lievika a publikum** — ide o studené publikum (TOFU), zvažujúcich (MOFU), alebo retargeting (BOFU)?
3. **Zisti rozpočet, trh a kreatívne assety** — či má klient hotové videá, ich dĺžku a formát (16:9 / 9:16), aký trh (SK, CZ, AT...) a denný/celkový budget. Over `clients/[klient]/creatives/video/` — ak tam klient nahral súbory, zaeviduj ich v návrhu, inak si ich vyžiadaj. Video musí byť nahrané na YouTube (do reklamy sa odkazuje jeho ID, priamy súborový upload neexistuje). **Video kampaň (dosah, zhliadnutia, povedomie) cez API nevytvoríme ani neupravíme jej skupiny** — API vráti `MUTATE_NOT_ALLOWED`, ide len rozpočet (`references/google-ads-api-updates.md`). Zakladá ju používateľ v rozhraní (alebo cez Google Ads Scripts) podľa schváleného návrhu; Claude dodá štruktúru, nastavenia a ID videí. Konverzné video ide cez Demand Gen, tam po schválení nahráš `YoutubeVideoAsset` cez `AssetService` (skill `google-ads-demand-gen-campaigns`).
4. **Až potom navrhni štruktúru** — typ kampane, formáty, reklamné skupiny, bidding, cielenie, vylúčenia.
5. **Pridaj kreatívny brief podľa ABCD**, ak klient ešte nemá hotové video alebo ak treba existujúce assety upraviť.

Ak používateľ nezadal niektorú z týchto vecí, **opýtaj sa** skôr ako začneš odporúčať. Generický návrh bez znalosti cieľa a publika nemá hodnotu.

Pre pokročilé taktiky viď `references/video-tactics.md` (destilát).

---

## 1. Voľba typu kampane a formátu

Typ kampane sa vždy odvíja od **obchodného cieľa**. **Konverzné video je dnes len Demand Gen.** Video Action Campaigns sa od apríla 2025 nedajú vytvoriť a Google ich od júla 2025 do apríla 2026 automaticky previedol na Demand Gen ([Google Ads Help](https://support.google.com/google-ads/answer/15110871?hl=en)). Video kampane zostávajú na dosah, zhliadnutia a povedomie (Target CPM, CPV). Konverzný cieľ (predaj, leady) smeruj na skill `google-ads-demand-gen-campaigns`; in-stream, in-feed a Shorts sú jeho umiestnenia.

### Rozhodovacia tabuľka formátov

| Formát | Dĺžka | Bidding | Kedy použiť |
|---|---|---|---|
| **Skippable in-stream** | 12s–3min+ | CPV / Target CPM (konverzie len cez Demand Gen) | Univerzálny formát — povedomie, zvažovanie, remarketing; s konverzným cieľom ako umiestnenie Demand Gen. Divák môže preskočiť po 5s. |
| **Non-skippable in-stream** | 15s štandard, 30s na CTV, do 60s len pri niektorých podtypoch nákupu ([Google Ads Help](https://support.google.com/google-ads/answer/2375464?hl=en), overené 7. 12. 2026) | Target CPM | Garancia doručenia celej správy. Silný brand awareness, launch kampane. |
| **Bumper ads** | max 6s | Target CPM | Široký zásah, brand recall, frequency builder pri kombinácii s dlhšími formátmi. |
| **In-feed video** (predtým Discovery) | ľubovoľná | CPC (platí sa za klik) | Zvažovacia fáza — používateľ aktívne klikol, vyššia kvalifikácia. |
| **YouTube Shorts** | max 60s, 9:16 | CPV / Target CPM (konverzie len cez Demand Gen) | Mobilný zásah mladšieho publika. Vyžaduje silný hook v prvej sekunde. Rešpektuj **Safe Zones** (viď ABCD nižšie). |
| **Demand Gen** | rôzne | tCPA / tROAS / Max conv. | Jediná voľba pre konverzné video. Omnichannel: YouTube + Shorts + Discover + Gmail + GDN + Mapy. |
| **Masthead** | rôzne | rezervácia (CPD/CPM) | Len pre veľké launches s vysokým budgetom — rezervuje sa cez Google sales. |
| **Out-stream** | rôzne | viewable CPM | Mobil mimo YouTube (partnerské weby/appky). Štartuje bez zvuku. |

**Pravidlo:** Nemiešaj brand a performance ciele v jednej kampani. Ak klient chce aj povedomie aj konverzie, navrhni dve oddelené kampane s vlastnými KPI.

---

## 2. Funnel architektúra (TOFU / MOFU / BOFU)

Kampane **vždy oddeľuj podľa fázy lievika**. Miešanie publík a cieľov v jednej kampani znižuje schopnosť algoritmu učiť sa a komplikuje vyhodnotenie.

### TOFU — Awareness (studené publikum)

- **Cieľ:** kvalifikovaný zásah, plnenie horného lievika
- **Formáty:** Bumper + Non-skippable in-stream + Skippable in-stream (pre dlhší príbeh)
- **Bidding:** Target CPM, Maximize Reach, alebo CPV
- **Cielenie:** demografia, Affinity audiences, Topics, široké geo, **Placement targeting** (konkrétne YouTube kanály a videá relevantné pre cieľovú skupinu)
- **KPI:** Reach, Unique users, View rate, CPM, Brand lift (ak je dostupný)
- **Frequency cap:** napr. 2–3 zobrazenia / týždeň / user, aby sa publikum neunavilo

### MOFU — Zvažovanie

- **Cieľ:** edukácia, zaradenie značky do consideration setu
- **Formáty:** Skippable in-stream (15–60s) + In-feed video
- **Bidding:** CPV alebo Maximize Views
- **Cielenie:** Custom Segments (search history kľúčové slová konkurentov a kategórie), In-market audiences, viewers TOFU videa (napr. >25 % view), **Lookalike segmenty** v Demand Gen kampaniach (seed: viewers, engagery, návštevníci webu; od 3/2026 len signál, viď nižšie)
- **KPI:** View-through rate, Earned actions (subscribes, shares), engaged views, **Engaged-view conversions**, asistované konverzie

### BOFU — Konverzia

- **Cieľ:** lead alebo predaj
- **Formáty:** Demand Gen (in-stream, in-feed a Shorts sú jeho umiestnenia; samostatná video kampaň s konverzným cieľom od 4/2026 neexistuje)
- **Bidding:** Target CPA, Target ROAS, Maximize Conversions (stratégie Demand Gen)
- **Cielenie:** Customer Match (CRM), návštevníci webu (najmä product page / cart), YouTube channel viewers, **Lookalike segmenty** (silný prospecting v Demand Gen — seed z CRM zákazníkov, vysoko-hodnotných nákupcov, alebo subscribers; od 3/2026 signál, nie hranica)
- **KPI:** Konverzie, CPA, ROAS, conversion rate, **Engaged-view conversions** (kritické — viď poznámka nižšie)
- **Kreatíva:** silná CTA, produkt/benefit jasne v prvých 5s, end card s ponukou

### Dôležité poznámky k MOFU/BOFU video meraniu a publikám

**Engaged-view conversions (EVC) — vždy ich ukáž zvlášť.** Pri video kampaniach používateľ málokedy klikne a hneď konvertuje. Typický pattern: dopozerá video → o 1–3 dni vyhľadá značku → kúpi cez Search alebo direct. EVC (konverzia po zhliadnutí aspoň 10 s videa bez kliku) **sú súčasťou stĺpca „Konverzie“** a Smart Bidding sa na nich učí; k Konverziám ich preto nepripočítavaj, rátali by sa dvakrát. Konverzie po zobrazení (VTC) v stĺpci Konverzie nie sú, uvádzaj ich len vedľa (`operations/playbooks/bidding-strategy-selector-skill.md`, „Čo presne sa ráta“). V reporte ukáž stĺpec **„Engaged-view conversions“** ako podiel z Konverzií: keď presiahne ~10 %, vykázaná návratnosť je nafúknutá a klientovi uveď aj číslo bez nich (`operations/playbooks/ppc-audit-skill.md`, PMax a video). Klientovi tento kontext vždy vysvetli: bez neho vyzerá video v porovnaní s vyhľadávaním buď ako strata, alebo naopak lepšie, než je.

**Lookalike segmenty v Demand Gen.** Google v Demand Gen vrátil **Lookalike audiences** a v praxi patria k najsilnejším prospecting publikám. Vytvor ich zo seed zoznamov: zákazníci z CRM (Customer Match), high-value buyers, predplatitelia newslettera, návštevníci kľúčových product pages, alebo viewers TOFU videí. Pri Demand Gen kampaniach s konverzným cieľom ich daj do testu hneď v prvej iterácii. **Od marca 2026 sú predvolene signálom, nie hranicou:** úroveň dosahu a seed ukazujú smer, kampaň môže ísť aj za ne. Rozhoduje teda kvalita seedu; detail a výnimka s tvrdými hranicami: skill `google-ads-demand-gen-campaigns`, sekcia 2.

**Konkrétne targeting segmenty s ID.** Keď potrebuješ konkrétne Affinity, In-market, Topics alebo Life Events segmenty s ich Category ID pre danú vertikálu, použi skill `google-ads-targeting-library` — prehľadá kompletnú oficiálnu Google taxonomiu a vráti presné ID použiteľné v Google Ads.

### Placement Targeting — cielenie na konkrétne kanály, videá a weby

Placement targeting umožňuje zobraziť reklamu na **konkrétnych YouTube kanáloch, videách alebo webových stránkach** v Google Video Partners sieti. Je to najprísnejšia forma cielenia v YouTube kampaniach.

**Kedy použiť:**
- **TOFU/MOFU:** ak vieš, na akých kanáloch sa pohybuje tvoja cieľová skupina (napr. beauty klient → konkrétne beauty YouTube kanály, auto klient → recenzie áut).
- **Konkurenčný placement:** cielenie na videá a kanály konkurencie — tvoja reklama sa zobrazí pred ich obsahom.
- **Brand safety:** ak klient vyžaduje prísnu kontrolu nad tým, kde sa reklama zobrazuje.

**Kedy nepoužiť:**
- Ako jedinú metódu cielenia pri obmedzenom budgete — dosah je veľmi úzky.
- V kombinácii s inými metódami v tej istej ad group — zbytočne zníži dosah.

**Správny prístup:** placement targeting daj do **separátnej ad group** (alebo kampane) vedľa audience-based cielenia. Tak vieš porovnať výkon placement vs. audience prístupu.

### Kompletný tracking a meranie video kampaní

Video kampane generujú dáta na viacerých úrovniach. Pre správne vyhodnotenie musíš sledovať metriky **na každej úrovni**, nie len jednu:

| Úroveň | Metriky | Čo ti prezradia |
|---|---|---|
| **Zásah** | Impressions, Unique users, Reach, Frequency | Koľko ľudí si reklamu reálne videlo a koľkokrát |
| **Engagement** | View rate, Average watch time, Quartile views (25/50/75/100 %), Earned views/subscribes/shares | Ako veľmi video zaujalo — nízky view rate = slabý hook |
| **Klikový výkon** | CTR, Clicks, CPC | Koľko ľudí aktívne kliklo na CTA |
| **Konverzie (direct)** | Conversions, CPA, ROAS, Conversion rate | Priame konverzie po kliku |
| **Konverzie (assisted)** | **Engaged-view conversions (EVC)**, View-through conversions (VTC), Assisted conversions (v GA4) | Konverzie, kde video asistovalo, ale posledný klik bol iný kanál — **toto je väčšina skutočného prínosu videa** |
| **Brand impact** | Brand Lift (ak dostupný), nárast brand queries v Search | Dlhodobý vplyv na povedomie o značke |

**Pri prezentácii klientovi** vždy uvádzaj metriky zo všetkých relevantných úrovní. Ak ukážeš len CTR a direct conversions, video kampaň vždy vyzerá slabo oproti Search — ale reálne ju živí.

---

## 3. Štruktúra reklamných skupín

Reklamné skupiny **organizuj podľa jednej úzkej témy a jedného špecifického publika**. Umožní to čistú atribúciu výkonu a algoritmu sa lepšie učí.

**Antipattern (nerob to):** jedna ad group s 5 metódami cielenia naraz (keywords + placements + topics + custom intent + remarketing). Výsledok: znížený dosah, žiadna použiteľná dáta o tom, čo funguje.

**Správny pattern:** jedna ad group = jedna metóda cielenia + jedno publikum + jedna vizuálna varianta hlavného posolstva.

**Cieľový vek:** ak ho brief má (pole „Cieľový vek“ a `target_age` v
`operations/daily-check-config.json`), nastav ho pri zakladaní, nie až po spustení. Vo video kampani sa vek vylučuje kritériom veku na skupine. Kontrola po spustení:
`/display-video-review`, sekcia 7.

### Príklad pomenovania

Naming konvenciu generuj podľa skillu `google-ads-naming-conventions`.

```
[typ]_[ciel]_[strategia]_[lokalita]_[produkt-alebo-publikum][_casovy-ramec, len pri ohraničenej kampani]
napr. v_aware_cpm_sk_affinity-kozmetika
napr. dg_conv_maxconv_sk_remarketing-kosik
napr. v_views_cpv_sk_placement-beauty-kanaly
```

---

## 4. Setup krok za krokom

### Krok 1 — Cieľ a typ kampane
Vyber obchodný cieľ → Google ti predvybere relevantné formáty a bidding stratégie. Ak chceš zobrazovať reklamy v pevnom poradí (napr. najprv bumper teaser, potom plný spot), zvoľ podtyp **Ad Sequence**.

### Krok 2 — Rozpočet a bidding
- Daily alebo Campaign total budget — pre časovo ohraničené kampane (launch, sezóna) použi campaign total.
- Bidding podľa fázy lievika (viď tabuľka v sekcii 2).
- **Prah pre smart bidding (konverzné video = Demand Gen):** Nová Demand Gen kampaň štartuje **vždy bez cieľa** (e-shop Maximize Conversion Value, lead gen Maximize Conversions), aj keď má potenciál prah prekročiť. Cieľ pridaj, až keď kampaň **namerala** 30 konverzií (tCPA) resp. 50 (tROAS) za 30 dní (brána B4 plánu rozbehu), nie podľa odhadu ani kalendára; pri lead gene tCPA len s offline konverziami alebo overenou kvalitou dopytov (`operations/playbooks/bidding-strategy-selector-skill.md`). Pre Slovenský trh je toto bežný scenár, lebo objemy bývajú nižšie ako na DACH/EN trhoch.

### Krok 3 — Siete, lokalita, vylúčenia
- **Vypni Partnerov pre video Google** (Google video partners), ak chceš čistý YouTube inventár a máš obmedzený budget. Default je zapnutý, rozhodni o ňom vedome už v návrhu. Po spustení rozhodujú dáta: partneri s aspoň 20 % nákladov pri miere zhliadnutia pod 70 % YouTube = vypnúť (`/display-video-review`); na niektorých účtoch majú partneri mieru vyššiu než YouTube.
- **Vylúč TV screens pre konverzné kampane (Demand Gen)** — používateľ na TV nemôže kliknúť, takže pri konverznom cieli sú zobrazenia premrhané.
- **Frequency capping:** pri brand kampaniach 1–3 zobrazenia / týždeň / user. Bez capu vzniká banner blindness a negatívny brand sentiment.
- **Content exclusions:** vylúč citlivé kategórie (tragédie, sexuálne narážky, profanity) — chráni značku.
- **Placement exclusions:** vylúč detský obsah (made-for-kids), low-quality MFA stránky, ďalšie podľa prahov v `/display-video-review` (YouTube kanály jednotlivo pre vysoké CTR nevylučuj, omylom kliknuté robí formát, nie kanál).
- **Vylúčenie mobilných aplikácií:** ak kampaň využíva Google Video Partners (mimo YouTube), vylúč herné a in-app umiestnenia cez tri kódy na úrovni kampane/účtu: `mobileappcategory::60000`, `mobileappcategory::60500`, `mobileappcategory::69500`. Predídeš omylným preklikom v hrách.
- **konspiratori.sk (SK/CZ):** vylúč konšpiračné a dezinformačné weby cez zoznam z projektu konspiratori.sk (manuálne alebo cez script). Google ich sám nevylučuje.

### Krok 4 — Publiká
Definuj publikum na úrovni reklamnej skupiny. Pre každú fázu lievika použi typ publika podľa sekcie 2.

**Dôležité:** Remarketing line drž **vždy v separátnej kampani** od prospectingu. Inak Google bude alokovať väčšinu budgetu na lacné remarketingové konverzie a prospecting umrie.

### Krok 5 — Kreatíva a spustenie
- Video musí byť nahrané na YouTube kanáli klienta (public alebo unlisted).
- YouTube kanál musí byť **prepojený s Google Ads účtom** — bez toho nevidíš earned actions ani view-through dáta.
- Pridaj Final URL, CTA text, headline a (na desktop) Companion banner.
- Pred spustením skontroluj UTM parametre a tracking konverzií. Video kampani API nedovolí premenovanie ani vlastný parameter `{_campaign}` (`MUTATE_NOT_ALLOWED`): názov podľa naming skillu a `{_campaign}` nastaví používateľ v rozhraní, `utm_setup.py` ich pri Video kampani nezapíše.
- **Consent Mode v2 + Enhanced Conversions (kritické pre EÚ/SK trh):** Uisti sa, že klient má správne implementovaný Google Consent Mode v2 (vrátane `wait_for_update` parametra) a Enhanced Conversions. Bez toho **Demand Gen, tCPA aj tROAS kampane nebudú mať dostatok signálov pre optimalizáciu** a výkon citeľne klesne. Pri Wix/Shopify a podobných platformách over implementáciu cez Tag Assistant, lebo default cookie banner väčšinou nestačí.

---

## 5. Kreatívny brief — ABCD framework

Ak klient nemá hotové video alebo treba upraviť existujúce, použi **ABCD framework** od Google/YouTube. Je to overený rámec pre video reklamy:

### A — Attract (zaujmi)
- Hook v prvých **2–5 sekundách**, predtým ako sa objaví Skip tlačidlo.
- Použi neočakávané vizuály, rýchle strihy, tvár človeka pozerajúceho do kamery, pohyb, kontrast.
- **Antipattern:** dlhé intro s logom a hudbou — divák preskočí skôr ako pochopí o čo ide.

### B — Brand (značka)
- Logo alebo produkt **v prvých 5 sekundách**, ideálne integrované do scény (nie len bumper na konci).
- Audio branding (jingle, voiceover s názvom značky) výrazne zvyšuje recall.

### C — Connect (prepojenie)
- Emócia, humor, ľudia v centre. Suchý produktový popis nefunguje.
- Storytelling > feature list. Ukáž problém → riešenie → benefit.

### D — Direct (akcia)
- Jasná, konkrétna CTA v posledných 5–10 sekundách aj ako on-screen text.
- Naliehavosť ("len tento týždeň", "obmedzené množstvo"), ale len ak je pravdivá.
- Použi natívne CTA tlačidlá v Google Ads (Shop now, Learn more, Sign up).

### Safe Zones pre vertikálne formáty (Shorts, Reels, 9:16)

Pri vertikálnych videách (najmä YouTube Shorts) **nikdy neumiestňuj dôležitý text, logo ani CTA do okrajových zón**, kde ich prekrývajú natívne UI prvky aplikácie:

- **Spodných ~20 % obrazovky** — názov kanála, popis videa, CTA tlačidlo, hudba.
- **Pravých ~10–15 %** — like, dislike, comment, share, remix ikony.
- **Horných ~5–10 %** — status bar telefónu, prípadne notifikácie.

Bezpečná zóna pre dôležitý obsah je teda približne **stredných 70 % obrazovky**. Pri vytváraní briefu pre Shorts/vertikálne video toto explicitne uveď grafikovi alebo videomakerovi — inak skončí kampaň s logom prekrytým like tlačidlom.

---

## 6. Časté chyby, ktorým sa vyhnúť

- **Miešanie brand a performance v jednej kampani** → algoritmus nevie, čo má optimalizovať.
- **Partneri pre video Google ponechaní bez rozhodnutia a bez kontroly po spustení** → pri slabej miere zhliadnutia odčerpávajú rozpočet (prah v `/display-video-review`).
- **TV screens zapnuté pre konverzné kampane** → premrhané impresie.
- **Žiadny frequency cap** → unavené publikum, negatívny sentiment.
- **Remarketing v rovnakej kampani ako prospecting** → algoritmus zabije prospecting.
- **Bumper bez väzby na dlhší formát** → 6s samé osebe nevybudujú príbeh.
- **Logo až na konci** → 80 % divákov ho neuvidí.
- **Slabý hook** → skip rate cez 80 % a CPV vyletí.
- **Nevhodný formát pre fázu lievika** → napr. tCPA bumper kampaň pre studené publikum.
- **Vyhodnocovanie video kampaní len cez "Conversions"** → ignoruje Engaged-view conversions, video kampaň pôsobí ako strata peňazí aj keď reálne predáva.
- **Ignorovanie Lookalike segmentov v Demand Gen** → necháš na stole jedno z najsilnejších prospectingových publík (od 3/2026 ako signál, so silným seedom).
- **Konverzná video kampaň mimo Demand Gen** → Video Action kampane od 4/2026 neexistujú; konverzný cieľ patrí do Demand Gen.

---

## 7. Výstup pre používateľa

Keď používateľ pýta návrh kampane, doruč mu vždy:

1. **Zhrnutie kontextu** (cieľ, publikum, budget, trh) — aby videl, na čom si návrh postavil.
2. **Odporúčaný typ kampane a formáty** s krátkym zdôvodnením.
3. **Štruktúru kampaní a ad groups** vrátane pomenovania.
4. **Bidding a budget split** medzi kampane.
5. **Cielenie a vylúčenia.**
6. **Kreatívny brief (ABCD)** ak je relevantný.
7. **KPI a očakávania** — čo budete merať a aké hodnoty sú zdravé pre daný trh/fázu.
8. **Naming a UTM** — na záver pomenuj všetky kampane, ad groups a reklamy podľa skillu `google-ads-naming-conventions` a pripoj UTM parametre.
9. **Plán rozbehu** — najprv **brána B0 pred spustením**: kampaň vzniká pozastavená a zapína sa ako posledný krok; v cieľoch konverzií kampane len nákup alebo dopyt (nová kampaň inak preberie predvolené ciele účtu); lokalita „prítomnosť“; cieľový vek, zoznam vylúčených umiestnení pripojený (alebo platný na účte), rozhodnutie o partneroch videa; porovnanie lokalít, cieľov a vylúčení s kampaňou, ktorá v účte funguje. **Nový účet bez histórie:** porovnávať nie je s čím a zoznamy ešte neexistujú; platí `operations/playbooks/novy-ucet-skill.md` (základ účtu pred prvou kampaňou a tabuľka, čím nahradiť vstupy z histórie). Potom brány po spustení s dňami od spustenia (overenie, prvý týždeň, prechod na cieľ, prvé hodnotenie, koniec rozbehu), odhad, kedy kampaň dosiahne prah pre cieľ, a veta pre klienta, čo čakať. Kampaň na povedomie bez konverzného cieľa má namiesto prechodu na cieľ a hodnotenia prvkov kontrolu umiestnení, frekvencie a nárastu hľadania brandu. Postup: `operations/playbooks/rozbeh-kampane-skill.md`; termíny sa zapíšu do `operations/terminy.csv` až pri spustení.
10. **Uložiť výstup (povinné)** — ulož ako `clients/[klient]/campaigns/[YYYY-MM]-video-[tema].md` s hlavičkou (Skill, Stav, Poznámky).

Výstup formátuj tak, aby sa dal priamo odovzdať klientovi alebo tomu, kto má účet na starosti (jasné nadpisy, žiadny žargón bez vysvetlenia).

---
name: google-ads-demand-gen-campaigns
description: Expertné plánovanie, štruktúrovanie a setup Demand Gen kampaní v Google Ads — pokrýva budget management, bidding (Max Conv., tCPA, tROAS), stratégiu publík (Lookalikes, Seed listy, Optimized Targeting), kreatívu (UGC videá, produktový feed, Lead Forms, trust-based formáty), analytiku (View-through konverzie, Brand Lift, Offline Conversion Tracking) a rozlíšenie E-commerce vs. Služby/Lead Gen vetvy. Použi vždy, keď používateľ spomenie "Demand Gen", "Demand Generation", "kampane na YouTube + Discover + Gmail", "škálovanie akvizície mimo PMax", "alternatíva k Meta Ads v Google", "lookalike audiences v Google Ads", alebo keď hľadá top/mid-funnel kampaň v Google Ads na oslovenie ľudí, ktorí ešte aktívne nevyhľadávajú. Použi aj keď používateľ len pýta "čo použiť namiesto Facebook Ads" alebo "ako rozšíriť zásah nad rámec Search a PMax". Tento skill sa triggerne aj z iných PPC skillov — ak GDN alebo video kampane skill odporučí Demand Gen, použi tento skill.
---

# Google Ads — Demand Gen kampane

Skill na profesionálne plánovanie, štruktúrovanie a setup Demand Gen kampaní. Demand Gen je omnichannel formát pre top/mid-funnel akvizíciu — zobrazuje sa na YouTube (In-stream, In-feed, Shorts), v Discover, v Gmaile, v obsahovej sieti (GDN) a v Mapách Google. Od roku 2026 do neho prechádzajú samostatné Display kampane a od 4/2026 aj všetky bývalé Video Action kampane, takže je to jediný typ kampane na konverzné video a na GDN (výnimky: skill `google-ads-gdn-campaigns`). Nie je náhradou za PMax ani Search, ale ich silným doplnením pre akvizíciu nových zákazníkov.

## Ako tento skill používať

Pred každým návrhom **musíš zistiť dve veci**:

1. **Segment klienta** — ide o **E-commerce** (predaj fyzických produktov) alebo **Služby / Lead Gen** (B2B, lokálne služby, zber dopytov)? Celý setup sa od tohto bodu vetví.
2. **Obchodný cieľ** — akvizícia nových zákazníkov, remarketing, alebo oboje?

Potom postupuj v tomto poradí:
1. Zisti segment (E-com vs. Lead Gen) a obchodný cieľ
2. Zisti rozpočet, trh, dostupné kreatívne assety a CRM kvalitu — over `clients/[klient]/creatives/demand-gen/`, ak tam klient nahral obrázky/videá, zaeviduj ich v návrhu (do účtu ich po schválení nahraj cez `AssetService`/`AdGroupAdService`), inak si ich vyžiadaj; keď klient dodá len fotky, obrázky zloží command `/bannery` (`operations/playbooks/bannery-skill.md`; vzhľad sa vyberá číslom v knižnici `operations/bannery/sablony.html`, ukáž ju používateľovi)
3. Navrhni štruktúru kampane (budget, bidding, placements)
4. Navrhni stratégiu publík (seed listy, lookalikes, remarketing, vylúčenia)
5. Daj kreatívny brief prispôsobený segmentu
6. Definuj KPI a analytický rámec (vrátane VTC a Brand Lift)

Ak používateľ nezadal segment alebo rozpočet, **opýtaj sa** — generický návrh Demand Gen kampane bez znalosti segmentu nemá hodnotu.

Pre pokročilé taktiky viď `references/demand-gen-tactics.md` (destilát).

---

## 1. Technické nastavenie a štruktúra kampane

### Rozpočet

| Parameter | Odporúčanie |
|---|---|
| **Ideálny štart** | rozpočet, ktorý unesie prah pre cieľ: očakávané konverzie mesačne = rozpočet ÷ CPC × miera konverzie (postup: `google-ads-campaign-planner`, Krok 2). Orientačne z väčších trhov 100 €/deň po dobu 4–6 týždňov. |
| **Menší lokálny trh (SK/CZ)** | možné začať s 15–20 €/deň, ale výsledky prídu pomalšie. Minimálny denný rozpočet podľa meny vracia API od v26 (`references/google-ads-api-updates.md`). |
| **Očakávaný priebeh** | 1. mesiac: často strata (učenie) → 2. mesiac: break-even → 3. mesiac: zisk |

**Dôležité:** ak klient očakáva ROAS od prvého dňa, Demand Gen nie je správny kanál. Vysvetli mu fázu učenia vopred.

**Rozpočet oproti odporúčaniu Googlu (do každého návrhu, ako informácia, nie brána).** Google pre Demand Gen uvádza
denný rozpočet aspoň **10× cieľová CPA** pri tCPA a aspoň **100 USD denne** pri Max. konverziách bez cieľa
([YouTube Performance Four](https://support.google.com/google-ads/answer/14693848?hl=en),
[Demand Gen performance guide](https://support.google.com/google-ads/answer/16797388?hl=en), overené 7. 12. 2026).
Na SK/CZ pod tým štartujeme bežne; návrh má preto povedať, čo to znamená pre dĺžku učenia:

| Riadok | Výpočet |
|---|---|
| Navrhovaný denný rozpočet | z hubu alebo briefu |
| Odporúčanie Googlu | 10 × očakávaná CPA (tCPA), resp. 100 USD denne (Max. konverzie) |
| Pomer | navrhovaný ÷ odporúčaný |
| Očakávané konverzie mesačne | rozpočet × 30,4 ÷ očakávaná CPA (alebo rozpočet ÷ CPC × miera konverzie) |
| Dni do prahu | 30 (tCPA) / 50 (tROAS) ÷ očakávané konverzie denne |

Keď „dni do prahu“ vyjdú nad 6 týždňov, kampaň ostáva bez cieľa dlhšie a v pláne rozbehu rozhoduje vyhodnotenie
po 6 týždňoch, nie prechod na cieľ. Štart bez cieľa, štart s 15–20 €/deň aj prah 30 (tCPA) / 50 (tROAS) platia ďalej;
tabuľka len vopred ukáže klientovi a používateľovi, ako ďaleko je rozpočet od toho, s čím Google ráta.

### Frekvencia: Demand Gen limit nemá

Google limit frekvencie v Demand Gen **nepodporuje** a frekvenciu riadi sám ([Use frequency capping](https://support.google.com/google-ads/answer/6034106?hl=en), [Demand Gen FAQ](https://support.google.com/google-ads/answer/14509385?hl=en), overené 31. 12. 2026); API ho
odmietne na kampani, skupine aj reklame (`OPERATION_NOT_PERMITTED_FOR_CONTEXT`). Prázdny limit preto nie je chyba
ani nález auditu. Frekvenciu riadiš veľkosťou publika (remarketing: zoznam a doba členstva), rozpočtom a vypnutým
optimalizovaným cielením; sleduješ ju cez jedinečný zásah kampane a zobrazenia (Google ich na to odporúča). Keď
kampaň potrebuje pevný strop (malé remarketingové publikum, brand s citlivosťou na únavu), patrí do Video kampane
(limit na deň, týždeň, mesiac) alebo Display kampane (pri výnimke, skill `google-ads-gdn-campaigns`). Skupina
video kampaní s cieľovou frekvenciou ([video campaign groups](https://support.google.com/google-ads/answer/17114478?hl=en))
Demand Gen do súčtu len započíta a jej cieľ je priemer len na YouTube, nie strop.

### Bidding

> Aktuálne zmeny Smart Biddingu (koniec target overperformance, škálovanie po krokoch, dĺžka učenia ~50 konverzií alebo 3 cykly) sú v `references/bidding-tactics.md` — načítaj pri voľbe cieľa tCPA/tROAS.

**Vždy začni BEZ cieľovej CPA/ROAS: e-shop Maximize Conversion Value (pri vyrovnanej hodnote objednávky Maximize Conversions), lead gen Maximize Conversions.** Prah sa ráta zo stĺpca Konverzie bez konverzií po zobrazení a bez mäkkých akcií; engaged-view konverzie v ňom sú, a keď tvoria väčšinu, uveď to pri návrhu cieľa (`bidding-strategy-selector-skill.md`, „Čo presne sa ráta“). Nastavenie cieľa priskoro obmedzí objem dát a algoritmus sa nenaučí. Cieľ zapni až keď kampaň nazbiera **aspoň 30 konverzií (tCPA) resp. 50 konverzií (tROAS) za posledných 30 dní** — štandard nástroja z `CLAUDE.md`. Google pre Demand Gen radí prechod na tCPA/tROAS po aspoň 50 konverziách; pri tCPA od 30 počítaj s dlhším učením. Max Clicks a Target CPC Demand Gen podporuje (Max Clicks bez stropu CPC), patria však ku kampani na návštevnosť, nie ku konverznej (detail: `operations/playbooks/bidding-strategy-selector-skill.md`).

| Segment | Bidding po fáze učenia |
|---|---|
| **E-commerce** | Prechod na **Target ROAS** |
| **Služby / Lead Gen** | Prechod na **Target CPA**, len keď do biddingu idú offline konverzie alebo je kvalita dopytov overená (`/lead-review`); inak ostáva bez cieľa aj nad 30 konverzií (`bidding-strategy-selector-skill.md`, „Lead gen vs Ecommerce“) |

### New Customer Acquisition (underused lever)

Google Ads ponúka nastavenie **New Customer Acquisition** aj pre Demand Gen kampane — algoritmus vtedy biduje agresívnejšie pri predpokladanom novom zákazníkovi a konzervatívnejšie pri existujúcom. Pre akvizičné kampane zamerané na rast je to jeden z najmenej využívaných nástrojov. Aktivuj ho v nastaveniach kampane a prepoj s Customer Match listom existujúcich zákazníkov, aby Google vedel rozlíšiť nových od vracajúcich sa.

### Produktový feed vs. Formuláre

| Segment | Setup |
|---|---|
| **E-commerce** | **Bezpodmienečne prepoj s Google Merchant Center.** Produktové reklamy (video + feed) majú výrazne lepší CVR. Bez feedu strácaš najsilnejší formát. |
| **Služby / Lead Gen** | Natívne **Lead Forms** priamo v Google Ads, alebo traffic na vysoko konverznú landing page so silnou CTA. Lead Forms majú nižšiu kvalitu leadov, ale vyšší objem — vyváž podľa kapacity sales tímu. |

### Kanály (channel controls)

Demand Gen vyberá z kanálov YouTube, Discover, Gmail, GDN a Mapy. Nastavuj ich **vždy zámerne**: nová kampaň má
GDN predvolene vylúčený, kampaň zmigrovaná z Display ho má zapnutý (`references/gdn-tactics.md`).

- Na štarte **vypni Gmail** a začni s YouTube + Discover (najvyšší vizuálny zámer, najlepší CVR). Gmail zapni až keď je kampaň zisková — Gmail inventár má typicky nižšiu kvalitu trafficu (odporúčanie z praxe).
- **GDN** zapni, keď kampaň nahrádza Display (remarketing, lacný zásah) alebo pri dynamickom remarketingu s feedom. Vylúčenia aplikácií, MFA webov a konšpiračných webov sú na úrovni účtu (skill `google-ads-gdn-campaigns`, krok 4) a rieš ich ešte pred zapnutím GDN. **Pozor na plošné vylúčenie aplikácií:** platí pre celý účet a pri Demand Gen môže výrazne obmedziť zobrazovanie (aplikácie sú tam podľa jedného zdroja hlavná plocha; neoverené, `operations/playbooks/ppc-audit-skill.md`, 8.4). V návrhu preto uveď, čo vylúčenie spraví s ostatnými kampaňami účtu, po zapnutí over zobrazenia kampane a pri prepade vylučuj kategórie aplikácií podľa dát (`/display-video-review`: aspoň 20 % klikov bez konverzie a CTR aspoň 3× weby).
- **Mapy** zvažuj pri firme s prevádzkou.

### Architektúra reklamných skupín

**Jedna ad group = jedno publikum + rovnaké reklamy.** Len tak vieš vyhodnotiť, čo reálne funguje.

**Koľko skupín unesie rozpočet:** očakávané konverzie kampane mesačne ÷ 30, zaokrúhlené nadol, najmenej 1. Pri
40 konverziách mesačne je to jedna skupina, pri 95 tri. Viac skupín delí dáta tak, že žiadna nenazbiera dosť na
vyhodnotenie; ďalšie publikum vtedy testuj až po prvom, nie súbežne.

Alternatívna štruktúra: rozdeľ ad groups podľa formátu (Shorts / In-stream / Display), ak chceš izolovať výkon formátov.

**Zlaté pravidlo:** bežiacu reklamu neupravuj (výmena videa alebo obrázka v nej zmaže jej históriu). Novú kreatívu pridaj ako **novú reklamu vedľa starej v tej istej skupine** a starú pozastav, až keď nová beží; v skupine musí ostať aspoň jedna zapnutá (`operations/playbooks/display-video-review-skill.md`, únava kreatívy). Novú reklamnú skupinu zakladaj len vtedy, keď testuješ iné publikum alebo formát, nie pre každú kreatívu: delí to dáta.

### Príklad pomenovania

Naming konvenciu generuj podľa skillu `google-ads-naming-conventions`.

```
[typ]_[ciel]_[strategia]_[lokalita]_[produkt-alebo-publikum][_casovy-ramec, len pri ohraničenej kampani]
napr. dg_conv_maxcv_sk_lookalike-uzke (e-shop; lead gen maxconv)
napr. dg_lead_maxconv_sk_remarketing-web
napr. dg_conv_maxconv_sk_in-market-jedlo
```

---

## 2. Stratégia publík (Audience Targeting)

Demand Gen nemá kľúčové slová — **úspech stojí a padá na kvalite publík a kreatívy.**

### Lookalike segmenty sú od 3/2026 signál, nie hranica

Google 17. 2. 2026 oznámil a od marca 2026 zaviedol, že lookalike segmenty v Demand Gen sú predvolene v **režime
návrhu**: seed list a zvolená úroveň dosahu (úzka, vyvážená, široká) systému ukazujú smer, ale kampaň môže ísť
aj za ne, keď predpokladá lepšiu konverziu. Pôvodné pásma 2,5 / 5 / 10 % podobnosti už nie sú tvrdým limitom.

- **Tvrdé hranice** (napr. keď klient potrebuje presne vymedzené publikum) sa dali zachovať len žiadosťou cez
  formulár Google (vybavenie asi týždeň); prepínač v rozhraní mal prísť neskôr v roku 2026. Pred návrhom over
  v nastaveniach reklamnej skupiny, či ho účet má.
- **Dôsledok pre testovanie:** skupiny s rôznou úrovňou dosahu z toho istého seedu sa prekrývajú a ich porovnanie
  je menej čisté. Testuj radšej **rozdielne seedy** (kupujúci vs. high-value, uzavreté obchody vs. všetky leady)
  a menej skupín.
- Riadok lookalike segmentu má v reporte značku signálu a pripisujú sa mu aj konverzie mimo pôvodného pásma.

### Pred návrhom publík: policy a stav zoznamov

**Policy brána pred návrhom publík.** Pozri v briefe pole „Citlivá vertikála“. V citlivých kategóriách (zdravie, financie a ďalšie podľa zásad Googlu o personalizovanej reklame) Google zakazuje zoznamy vytvorené inzerentom: remarketing, Customer Match a vlastné podobné publiká. Vtedy navrhuj len segmenty Googlu, vlastné segmenty podľa hľadania a demografiu (`operations/playbooks/audience-review-skill.md`, „Policy pred výkonom“).

**Zoznam musí vedieť bežať.** Remarketingový zoznam potrebuje aspoň 100 aktívnych používateľov za 30 dní v sieti a má sa plniť (otvorený zoznam s nulou = nefunguje zdroj). Customer Match starší ako pol roka treba nahrať znova; nahráva klient alebo používateľ, nástroj osobné údaje nenahráva, a do názvu patrí dátum nahratia. Stav ukáže `scripts/audience_review.py`; bez funkčného zoznamu remarketing ani lookalike do návrhu nedávaj ako hotovú vec, ale ako podmienku.

### Kvalita Seed listu (základ pre Lookalikes)

Seed list je najdôležitejší vstup do kampane — v režime signálu ešte viac, lebo určuje smer, nie hranicu. Nekvalitný seed = nekvalitné lookalikes = premrhaný budget.

| Segment | Čo nahrať ako seed | Čo NIKDY nenahrávať |
|---|---|---|
| **E-commerce** | CRM zákazníkov, ktorí **reálne nakúpili** za posledných 6–12 mesiacov. Ideálne high-value buyers. | Všetkých subscribers/registrovaných bez nákupu. |
| **Služby / Lead Gen** | Len **kvalifikované leady (MQL/SQL)** alebo reálne uzavreté obchody z CRM. | Všetkých, čo len vyplnili formulár — algoritmus nájde ďalších "vyklikávačov". |

### Testing framework — poradie testovania publík

Testuj publiká v tomto poradí (od najsilnejšieho po najširšie):

1. **Remarketing** — návštevníci webu, opustené košíky / nedokončené formuláre (vlastné dáta, samostatná kampaň alebo skupina)
2. **Lookalike zo silného seedu** — kupujúci alebo uzavreté obchody z CRM; úroveň dosahu je od 3/2026 len signál (viď vyššie), preto 1–2 skupiny s rozdielnym seedom, nie úzka + vyvážená z toho istého
3. **In-market / Custom Segments** — nákupný zámer, vyhľadávacie výrazy z účtu, KW konkurencie
4. **Broad / Optimized Targeting** — najširšie cielenie, posledné v poradí

Pre konkrétne In-market segmenty s Category ID pre danú vertikálu použi skill `google-ads-targeting-library`.

**Vlastný segment z konvertujúcich dopytov účtu (postup):**

1. Vytiahni dopyty s konverziou za 90 dní zo Searchu (`search_term_view`) a zo Shoppingu a PMax (témy a dopyty
   z `scripts/ngram_search_terms.py`); na malom účte samotný Search nestačí.
2. Vyraď brand (vlastný aj varianty) a dopyty, ktoré sú v negatívach.
3. Zoraď podľa konverzií a vezmi približne 20 najsilnejších; ku každému doplň český, resp. slovenský tvar (CLAUDE.md,
   „Kľúčové slová a jazykové špecifiká“).
4. Pred založením prečítaj existujúce vlastné segmenty (`custom_audience`: názov, typ, členovia). Ak segment
   s rovnakými slovami už je, použi ho; kópiu nezakladaj.
5. Typ segmentu „ľudia, ktorí hľadali tieto výrazy“. Do názvu daj zdroj a dátum (`cs_dopyty-konv_2026-12`), aby sa dal
   po čase obnoviť.

**Účet bez konverzných dopytov** (nový účet, lead gen s pár dopytmi): segment postav z kľúčových slov s jasným
zámerom cieľového publika (pri B2B firemné výrazy: „pre firmy“, „priemyselný“, „na halu“) z kampaní a briefu,
nie zo všeobecných slov, ktoré hľadajú aj domácnosti. Objem takých výrazov býva malý; Google segment rozšíri
o podobných ľudí, čo je v Demand Gen žiadané. Druhý segment podľa problému, ktorý cieľovka rieši (napr. ceny energií
pre firmy), testuj v samostatnej skupine. Vlastný segment cez API: `references/google-ads-api-updates.md` (nejde cez
`GoogleAdsService.Mutate`).

**Malý zoznam ako signál, nie ako skupina (naše odporúčanie, nie pravidlo Googlu):** zoznam, ktorý vie bežať
(100+ aktívnych), ale má pod ~1 000 používateľov (`user_list.size_for_display`), daj radšej ako signál do akvizičnej
skupiny. Vlastná remarketingová skupina nad takým zoznamom nazbiera konverzie na vyhodnotenie príliš pomaly.

### Optimized Targeting

| Typ kampane | Optimized Targeting |
|---|---|
| **Akvizičné kampane** (Lookalikes, In-market) | **ZAPNÚŤ** — algoritmus nájde konverzie mimo definovaných hraníc (lookalike v režime návrhu za hranice ide aj tak) |
| **Remarketing** | **VYPNÚŤ** — inak sa z remarketingu stane prospecting a zničíš retargetingový lievik |

**Cieľový vek:** ak ho brief má (pole „Cieľový vek“ a `target_age` v
`operations/daily-check-config.json`), nastav ho pri zakladaní, nie až po spustení. V Demand Gen sa vek nastavuje **v publiku skupiny** (rozmer veku,
`Audience.dimensions` → `AgeDimension`), kritérium veku na skupine Google odmieta (`MUTATE_NOT_ALLOWED`). Pri zapnutom
optimalizovanom cielení zapni aj **„nerozširovať demografiu“** (`ad_group.exclude_demographic_expansion = True`), inak
ho Google berie len ako signál a reklamy idú aj mimo cieľovky. Bez neho môže ísť značná časť nákladov
na vek mimo cieľovky aj v skupine s vlastným publikom.
Kontrola po spustení: `/display-video-review`, sekcia 7.

### Vylúčenia (kritické)

Z akvizičných kampaní **vždy vylúč:**
- Existujúcich zákazníkov (nákupy / uzavreté leady za posledných 30–90 dní)
- Remarketing publiká (ak bežia v separátnej kampani)
- Nekonvertujúcich návštevníkov webu (bounce rate > 90 %, < 5s na stránke)

Bez vylúčení plytváš budget na ľudí, ktorí už konvertovali alebo nemajú záujem.

---

## 3. Kreatíva (Ad Creative)

Kreatíva je pri Demand Gen popri publiku hlavná páka výsledku (kľúčové slová kampaň nemá). Prispôsob ju segmentu klienta.

### E-commerce kreatíva

| Formát | Odporúčanie |
|---|---|
| **Video + Product Feed** | Najsilnejší formát. Emócie z videa + možnosť hneď kliknúť na produkt. |
| **Lifestyle fotky** | Vždy ukazuj produkt v kontexte použitia. Lifestyle > produkt na bielom pozadí. |
| **Social proof kreatíva** | Reklamy postavené na recenziách, star ratingoch alebo "bestseller" tagoch v kombinácii s produktovým obrázkom. Zvyšujú dôveru a CTR — najmä pri neznámych DTC brandoch. |
| **Obrázky** | Štyri pomery: 1,91:1, 1:1, 4:5 a 9:16 (odomyká Shorts), aspoň 3 obrázky na každý pomer, plus **štvorcové logo 1:1 (povinné; obdĺžnikové logo Demand Gen nemá)**. Rozmery a limity: `references/demand-gen-tactics.md`. Platí aj pre lead gen. Viac nadpisov a pri video reklame viac videí, inak to `/display-video-review` hlási ako doplniť. |

### Služby / Lead Gen kreatíva (budovanie dôvery)

Tu nepredávaš impulzívny produkt, ale **riešenie problému**. Kreatíva musí budovať dôveru.

| Formát | Popis |
|---|---|
| **Testimonials (UGC referencie)** | Spokojný klient autenticky hovorí o výsledku. Najsilnejší trust signál. |
| **Founder / Expert (Talking head)** | Prihováranie sa priamo do kamery, vysvetlenie procesu, budovanie autority. |
| **Before & After** | Pred a Po (upratovanie, rekonštrukcie, B2B výsledky). **Pozor:** Google často zamieta Before/After v Health & Beauty segmente — over policies pred spustením. |
| **Social proof kreatíva** | Čísla, výsledky, certifikácie, počet klientov ("500+ firiem nám dôveruje"), Google/Trustpilot rating v grafike. Pri Lead Gen ešte dôležitejšie ako pri E-com — používateľ sa rozhoduje pre službu, nie pre produkt. |

### Video pravidlá (oba segmenty)

- **Autentické UGC videá natočené na mobil porážajú štúdiové videá** v Demand Gen — pôsobia dôveryhodnejšie a majú lepší engagement.
- **Žiadne AI generované videá** — pôsobia genericky a nebudujú dôveru.
- **Automatika podkladov je predvolene zapnutá** (videá poskladané z obrázkov, úpravy videa, text cez video) a pri kampani ju API nastaviť nevie (`campaign.asset_automation_settings` pri Demand Gen odmietne). V návrhu pri každej reklame rozhodni, či ostane: vypni ju pri teste kreatív a keď záleží na vzhľade produktu. Po schválení ju vypne zápis pri reklame (`ad_group_ad.ad_group_ad_asset_automation_settings`, `OPTED_OUT`, cez `ads_write.py`) alebo človek v rozhraní; rozhodnutie zapíš do logu (`operations/playbooks/rozbeh-kampane-skill.md`).
- **Dĺžka a viditeľnosť videa (kontrola každého videa pred návrhom):** najmenej **5 sekúnd**, kratšie Demand Gen
  neprijme; video **pod 10 sekúnd nebeží v in-streame** na YouTube; Google odporúča videá dlhšie než 15 sekúnd
  ([asset specifications](https://support.google.com/google-ads/answer/13704860?hl=en),
  [video assets](https://support.google.com/google-ads/answer/17141078?hl=en), overené 7. 12. 2026). Video musí byť
  na YouTube **verejné alebo neuvedené** (unlisted), súkromné sa nedá použiť. Dĺžku a stav over pri videu, nie
  podľa názvu súboru.
- **Dĺžka nadpisu:** nápoveda Googlu uvádza pri obrázkovej, video aj karuselovej reklame nadpis do **40 znakov**
  ([image assets](https://support.google.com/google-ads/answer/17140672?hl=en)). Referencia API v26 má pri obrázkovej
  reklame (`DemandGenMultiAssetAdInfo.headlines`) „maximum display width 30“; pri video reklame limit neuvádza
  (overené 7. 12. 2026). Či API nadpis s 31–40 znakmi odmietne, sme zápisom neskúšali: pri reklame zakladanej cez
  API maj pripravený aj variant do 30 znakov.
- **Hook v prvých 3 sekundách:** produkt alebo hlavný benefit/riešenie problému musí byť odkomunikovaný okamžite. Bez hooku = preskočenie.
- **YouTube Shorts (9:16):** gigantický placement. Optimálna dĺžka 6–15 sekúnd, vertikálny formát.
- **Safe Zones pre Shorts:** dôležitý text, logo ani CTA neumiestňuj do spodných ~20 % a pravých ~10–15 % obrazovky — prekrývajú ich natívne tlačidlá YouTube (like, share, comment). Bezpečná zóna = stredných ~70 % obrazovky.

---

## 4. Analytika, KPI a benchmarks

Demand Gen sa **nesmie hodnotiť primárne cez last-click ROAS/CPA** — kampaň silne asistuje iným kanálom (Search, Direct, Organic). Kto hodnotí Demand Gen len cez last-click, vždy ho vypne predčasne.

### Kľúčové metriky

| Metrika | Čo meria | Prečo je dôležitá |
|---|---|---|
| **View-through conversions (VTC)** | Koľko ľudí videlo reklamu, neklikli, ale neskôr konvertovali iným kanálom | Bez VTC Demand Gen pôsobí ako strata peňazí, aj keď reálne predáva |
| **Brand Lift (nárast brandového vyhľadávania)** | Do 2–3 týždňov po spustení musí stúpnuť objem brand queries v Search | Potvrdenie, že Demand Gen plní svoju top-funnel funkciu |
| **Offline Conversion Tracking (OCT)** | Reálne uzavreté obchody z CRM posielané späť do Google Ads | **Kritické pre Služby/Lead Gen** — bez OCT algoritmus optimalizuje na "lacné e-maily", nie na skutočný zisk |

### Benchmarks (referenčné hodnoty)

Orientačné hodnoty z praxe a väčších trhov, nie čísla Googlu ani SK/CZ priemer. Klientovi ich nepodávaj ako cieľ;
po 4–6 týždňoch porovnávaj s vlastnými dátami účtu.

| Metrika | Benchmark |
|---|---|
| View rate | 15–35 % |
| CTR | 0.5–2.0 % |
| CVR | 0.5–2.0 % |
| ROAS (E-com, po fáze učenia) | 2×–5× |
| CPA | 15–60 € (závisí od marží klienta) |

### Offline Conversion Tracking — detail pre Lead Gen

Demand Gen pri Lead Gen segmente generuje veľký objem lacných leadov, no mnohé sú nekvalitné. Bez prepojenia Google Ads s CRM klienta (HubSpot, Pipedrive, Salesforce) a posielania dát o **reálne uzavretých obchodoch** späť do systému algoritmus optimalizuje len na objem, nie na kvalitu. OCT je pri Lead Gen **absolútna nutnosť**, nie nice-to-have.

### Consent Mode v2 + Enhanced Conversions (EÚ/SK trh)

Over, že klient má správne implementovaný Google Consent Mode v2 a Enhanced Conversions. Bez toho Demand Gen kampane nebudú mať dosť signálov pre optimalizáciu, čo sa prejaví na výrazne vyššej CPA a slabšom výkone Lookalike publík (menej dát na matchovanie).

---

## 5. Alternatívna stratégia pri obmedzenom budgete

Ak klient nemá dostatočný budget na plný konverzný Demand Gen (100+ €/deň), existuje pragmatická alternatíva:

- Optimalizuj kampaň na **kliky** (nie konverzie) s flexibilným rozpočtom, bez limitu Max CPC.
- Použi **horizontálne videá** — z praxe vedia doručiť veľmi lacný unikátny zásah (číslo over na vlastných dátach účtu).
- **CTR tu nie je meradlo úspechu.** Shorts a in-feed na YouTube robia omylom kliknuté (YouTube potom máva väčšinu klikov pri CTR niekoľkonásobne vyššom než weby a takmer žiadnu konverziu) a centové CPC pri nulových konverziách je znak nekvalitnej plochy. Kanály preto vyber zámerne (Shorts a in-feed zváž vypnúť) a po spustení over zapojené relácie v GA4 a `/display-video-review`.
- Cieľ: **awareness + traffic** za zlomok ceny klasickej display kampane.
- Nevhodné pre BOFU konverzné ciele, ale výborné pre TOFU plnenie lievika pri napätom budgete.

---

## 6. Časté chyby, ktorým sa vyhnúť

- **Nastavenie tCPA pred 30 / tROAS pred 50 konverziami za 30 dní** → algoritmus nemá dosť dát, výkon kolíše alebo kampaň vôbec nerozbehne.
- **Nekvalitný seed list** → Lookalikes nachádzajú "vyklikávačov" namiesto reálnych zákazníkov.
- **Optimized Targeting zapnuté pri remarketingu** → z remarketingu sa stane prospecting, retargetingový lievik je zničený.
- **Nevylúčení existujúci zákazníci z akvizičných kampaní** → budget ide na ľudí, ktorí už konvertovali.
- **Gmail zapnutý od začiatku** → nižšia kvalita trafficu, skreslené učenie algoritmu.
- **Výmena videa v bežiacej reklame** → vymazanie jej histórie, reset výkonu. Novú kreatívu pridaj ako novú reklamu vedľa starej v tej istej skupine (Zlaté pravidlo vyššie).
- **Hodnotenie len cez last-click** → Demand Gen vždy vyzerá slabo v last-click modeli. Sleduj VTC + Brand Lift.
- **Lead Gen bez OCT** → algoritmus optimalizuje na objem, nie kvalitu. Výsledok: stovky lacných, ale bezcenných leadov.
- **Produkt na bielom pozadí v kreatíve** → nefunguje v Demand Gen. Lifestyle + kontext použitia.
- **AI generované videá** → generický look, žiadna dôvera. UGC natočené na mobil vždy vyhrá.
- **Očakávanie okamžitého ROAS** → Demand Gen potrebuje 2–6 týždňov, kým sa výsledok dá vyhodnotiť (náš štandard ~50 konverzií alebo 3 konverzné cykly, pri nízkych objemoch aj dlhšie). Klient musí byť informovaný vopred.
- **Chýbajúci Consent Mode v2 na SK/EÚ trhu** → nedostatok dát pre algoritmus, slabý výkon Lookalikes.

---

## 7. Výstup pre používateľa

Keď používateľ pýta návrh Demand Gen kampane, doruč vždy:

1. **Zhrnutie kontextu** — segment (E-com / Lead Gen), cieľ, budget, trh.
2. **Vetva kampane** — jasne označ, či ideš E-com alebo Lead Gen vetvou a prečo.
3. **Štruktúra kampane** — ad groups, pomenovanie, kanály (channel controls vrátane GDN a Máp). Lokalitu, jazyk a kanály rozpíš **pre každú skupinu** (v Demand Gen sa cez API nastavujú na skupine, nie na kampani), text výzvy vyber zo zoznamu Googlu v jazyku účtu (`references/google-ads-api-updates.md`). Pri remarketingu, ako sa udrží frekvencia bez limitu (Demand Gen ho nemá, sekcia „Frekvencia“): veľkosť zoznamu, doba členstva, rozpočet a kedy ju skontrolovať. Ktorý zoznam vylúčených umiestnení sa pripojí alebo platí na účte.
4. **Bidding a budget plán** — vrátane fázy učenia a prechodu na tCPA/tROAS, tabuľky „rozpočet oproti odporúčaniu Googlu“ s dňami do prahu a počtu skupín, ktorý rozpočet unesie (sekcia 1).
5. **Stratégia publík** — seed list požiadavky, Lookalike setup (signál od 3/2026, prípadná výnimka s tvrdými hranicami), remarketing, vylúčenia.
6. **Kreatívny brief** — prispôsobený segmentu (UGC vs. produktový feed).
7. **KPI a analytický rámec** — VTC, Brand Lift, OCT setup (ak Lead Gen).
8. **Očakávania a timeline** — realistický priebeh (1. mesiac učenie, 2. break-even, 3. zisk).
9. **Naming a UTM** — na záver pomenuj všetky kampane, ad groups a reklamy podľa skillu `google-ads-naming-conventions` a pripoj UTM parametre.
10. **Plán rozbehu** — najprv **brána B0 pred spustením**: kampaň vzniká pozastavená a zapína sa ako posledný krok; v cieľoch konverzií kampane len nákup alebo dopyt (nová kampaň inak preberie predvolené ciele účtu); lokalita „prítomnosť“; cieľový vek v publiku a „nerozširovať demografiu“, zoznam vylúčených umiestnení pripojený (alebo platný na účte), lokalita, jazyk a kanály rozpísané po skupinách; každé video aspoň 5 sekúnd (pre in-stream aspoň 10) a na YouTube verejné alebo neuvedené; porovnanie lokalít, cieľov a vylúčení s kampaňou, ktorá v účte funguje. **Nový účet bez histórie:** porovnávať nie je s čím a zoznamy ešte neexistujú; platí `operations/playbooks/novy-ucet-skill.md` (základ účtu pred prvou kampaňou a tabuľka, čím nahradiť vstupy z histórie). Potom brány po spustení s dňami od spustenia (overenie, prvý týždeň, prechod na cieľ, prvé hodnotenie, koniec rozbehu), odhad, kedy kampaň dosiahne prah pre cieľ, a veta pre klienta, čo čakať. Postup: `operations/playbooks/rozbeh-kampane-skill.md`; termíny sa zapíšu do `operations/terminy.csv` až pri spustení.
11. **Uložiť výstup (povinné)** — ulož ako `clients/[klient]/campaigns/[YYYY-MM]-demandgen-[tema].md` s hlavičkou (Skill, Stav, Poznámky).

Výstup formátuj tak, aby sa dal priamo odovzdať klientovi alebo tomu, kto má účet na starosti (jasné nadpisy, žiadny žargón bez vysvetlenia, realistické očakávania).

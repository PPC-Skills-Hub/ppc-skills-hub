---
name: google-ads-naming-conventions
description: Generovanie dokonale štruktúrovaných, konzistentných a analyticky čistých názvov pre Google Ads kampane, reklamné skupiny (Ad Groups / Asset Groups) a reklamy (Ads). Zabezpečuje presné mapovanie na UTM parametre a uľahčuje reporting v GA4 a Looker Studio. Použi vždy, keď používateľ žiada o "názvy kampaní", "ako pomenovať kampane", "štruktúru názvov", "naming convention", "UTM parametre pre kampaň", "pomenovať ad groups", alebo keď nastavuje novú kampaň a potrebuje pre ňu systematické názvy. Použi aj keď iný PPC skill (Video, GDN, Demand Gen, Shopping, Search, PMax) navrhuje štruktúru kampaní — tento skill definuje autoritatívnu naming konvenciu pre všetky typy kampaní.
---

# Google Ads — Konvencia pomenovania (Naming Convention)

Skill na generovanie štruktúrovaných názvov pre Google Ads kampane, ad groups a reklamy. Názov kampane nie je text pre ľudí, ale **kód pre stroje** — musí uľahčovať filtrovanie v účte, bezchybný reporting (GA4, Looker Studio) a dokonalé mapovanie na UTM parametre.

## Ako tento skill používať

Tento skill sa používa **ako posledný krok** po tom, čo špecializovaný PPC skill (Video, GDN, Demand Gen, Shopping, Search, PMax) navrhol štruktúru kampaní. Nedá sa pomenovať niečo, čo ešte neexistuje — najprv štruktúra, potom naming.

**Postup:**

1. **Over, že štruktúra existuje** — musíš vedieť: koľko kampaní, aké ad groups, aké formáty reklám, aké publiká, aký trh a cieľ. Ak to nevieš, vráť sa na špecializovaný skill.
2. **Vygeneruj tabuľku** — prehľadná tabuľka s presnými názvami pre Kampaň, Ad Group a Reklamu.
3. **UTM** — over, že účet má štandardný Final URL Suffix, a nastav custom parameter `{_campaign}` pre nové a premenované kampane (sekcia 3, nástroj `scripts/utm_setup.py`). UTM sa nepíšu ručne do finálnych URL.

**Dôležité:** tento skill je **autoritatívny zdroj** pre naming konvencie naprieč všetkými PPC skillmi. Ak Video, GDN, Demand Gen alebo Shopping skill navrhuje štruktúru kampaní, názvy generuj podľa pravidiel z tohto skillu.

---

## 1. Základné pravidlá (kritické a záväzné)

Tieto pravidlá sú **bez výnimky** — porušenie ktoréhokoľvek z nich rozbije reporting a analytiku.

### Jazyk názvov

**Primárne slovenčina**, bez diakritiky. Anglické výrazy sú povolené len v dvoch prípadoch:

1. **Technické termíny Google Ads**, ktoré nemajú zaužívaný slovenský ekvivalent: `remarketing`, `affinity`, `in-market`, `custom-intent`, `exact`, `phrase`, `broad`, `dsa`, `spag`, `placement`, `audience-signals`, `brand`, `nonbrand`.
2. **Štandardizované skratky** typov kampaní, formátov a stratégií: `s`, `d`, `v`, `pmax`, `dg`, `shop`, `rsa`, `rda`, `conv`, `lead`, `traffic`, `aware`, `views`, `troas`, `tcpa`, `tis`, `maxconv`, `maxcv`, `maxclicks`, `tcpc`, `cpc`, `cpv`, `cpm`.

Všetko ostatné (produkty, hooky, CTA, segmenty) píš **po slovensky bez diakritiky**: `letne-pneumatiky` nie `summer-tires`, `zlava-20` nie `discount-20`, `nakup-teraz` nie `shop-now`.

### Delimitátory (podčiarkovník vs. pomlčka)

| Znak | Funkcia | Príklad |
|---|---|---|
| **Podčiarkovník `_`** | Oddeľuje HLAVNÉ PREMENNÉ | `s_conv_troas400_sk_letne-pneumatiky` |
| **Pomlčka `-`** | Spája viacslovné výrazy V RÁMCI jednej premennej | `letne-pneumatiky`, `stropne-svietidla` |

**Prečo:** analytici rozdeľujú názov kampane v reportoch pomocou funkcie SPLIT podľa podčiarkovníka. Podčiarkovník = oddeľovač premenných, pomlčka = medzera v slove.

### Povinné formátovanie

| Pravidlo | Dôvod |
|---|---|
| **Žiadne medzery** | Medzera rozbíja UTM parametre a spôsobuje chyby v reportoch. |
| **Žiadna diakritika** | Mäkčene a dĺžne spôsobujú encoding problémy (`č` → `%C4%8D`). Píš `letne` nie `letné`, `kosice` nie `košice`. |
| **Žiadne špeciálne znaky** | Zákaz `? & % ! [ ] + #`. Spôsobujú problémy v URL a filtrovacích systémoch. |
| **Všetko lowercase** | GA4 je case-sensitive — `Search` a `search` sú dva rôzne záznamy. Vždy lowercase. |
| **Stručnosť (do ~50 znakov)** | Dlhé názvy sa orezávajú v UI. Používaj štandardizované skratky. |
| **Deterministické verzie** | Nepíš `nova-kreativa`. Píš `v1`, `v2` a definuj obsah (napr. `v1_zlty-banner`). |

---

## 2. Taxonómia — štruktúra názvov

### Úroveň kampane (Campaign Level)

**Vzorec:**
```
[typ-kampane]_[ciel]_[strategia]_[lokalita]_[produkt-alebo-publikum]
[typ-kampane]_[ciel]_[strategia]_[lokalita]_[produkt-alebo-publikum]_[casovy-ramec]   ← len časovo ohraničená kampaň
```

**Stratégia s cieľom je v názve kampane**, aby v zozname kampaní bolo hneď vidno, ako kampaň
biduje: `shop_conv_troas450_sk_lustre`, `s_conv_tis90_sk_brand`, `shop_conv_cpc_sk_stropne-svietidla`.

- **Do UTM sa stratégia neprenáša.** `{_campaign}` = názov bez časti so stratégiou (`shop_conv_sk_lustre`),
  takže zmena cieľa nevytvorí v GA4 novú kampaň. Robí to `scripts/utm_setup.py` (aj skript
  `google-ads-scripts/utm-campaign-param-sync.js`), logika je v `scripts/naming.py`.
- **Pri každej zmene stratégie alebo cieľa kampaň premenuj** a spusti `utm_setup.py --sync-only --apply`
  (hodnota v UTM ostane rovnaká, kontrola len potvrdí). Denná kontrola hlási nesúlad názvu a nastavenia ako
  `NAME_STRATEGY`.
- **Strop ceny za klik do názvu nepatrí** (dlhý názov, mení sa často). Pri portfóliovej stratégii sa píše
  stratégia a cieľ portfólia.

**Dlhodobo bežiaca kampaň časový rámec nemá**, názov končí produktom alebo publikom. Žiadne `evergreen` ani iný
dodatok: väčšina spustených kampaní beží dlhodobo a tím to tak číta. Časový rámec sa pridáva len kampani, ktorá
má vopred daný koniec (sezónna akcia, výpredaj, launch). Pri rozdelení názvu podľa `_` (SPLIT) je teda šiesty stĺpec
pri dlhodobých kampaniach prázdny.

Sezónny produkt, ktorý beží celý rok a so sezónou sa mení len rozpočet (napr. vonkajšie svietidlá), je dlhodobá
kampaň, časový rámec nedostane.

**Slovník povolených premenných:**

| Premenná | Povolené hodnoty |
|---|---|
| **Typ kampane** | `s` (Search), `d` (Display/GDN), `v` (Video/YouTube), `pmax` (Performance Max), `dg` (Demand Gen), `shop` (Standard Shopping) |
| **Cieľ** | `conv` (Konverzie), `lead` (Zber dopytov), `traffic` (Návštevnosť), `aware` (Povedomie), `views` (Zhliadnutia videa) |
| **Stratégia** | `troas` + cieľ v % (`troas450`), `tcpa` + cieľ v celých jednotkách meny účtu (`tcpa25`), `maxconv` (Max. konverzie bez cieľa), `maxcv` (Max. hodnota konverzií bez cieľa), `maxclicks` (Max. kliky), `tcpc` (cieľové CPC, Demand Gen na návštevnosť; bez čísla), `tis` + % (`tis90`, cieľový podiel zobrazení), `cpc` (ručné CPC), `cpv` (cena za zhliadnutie), `cpm` (cena za tisíc zobrazení) |
| **Lokalita** | ISO kódy: `sk`, `cz`, `at`, `de`, `us`, `uk`, `emea`, `global` |
| **Produkt / Publikum** | Krátky názov kategórie po slovensky s pomlčkami: `letne-pneumatiky`, `bezecke-topanky`, `stropne-svietidla`, `klimatizacie`, `brand`, `nonbrand`, `remarketing`, `zombie`, `vysoka-marza` |
| **Časový rámec** (voliteľný) | len pri časovo ohraničenej kampani: `q4-2026`, `aug26`, `blackfriday`, `vypredaj`. Dlhodobá kampaň: vynechať |

**Príklady:**
```
s_conv_troas400_sk_nonbrand-topanky
dg_lead_maxconv_sk_b2b-softver_q1-2026
v_aware_cpm_sk-cz_brand-launch_aug26
shop_conv_maxclicks_sk_zombie-produkty
d_aware_cpm_sk_affinity-kozmetika
pmax_conv_troas350_sk_vsetky-produkty
s_lead_tcpa25_sk_klimatizacie
```

### Úroveň reklamnej skupiny (Ad Group / Asset Group)

**Vzorec:**
```
[segment-alebo-kategoria]_[typ-cielenia-alebo-zhoda]
```

**Slovník povolených premenných:**

| Premenná | Povolené hodnoty |
|---|---|
| **Segment** | Špecifická podkategória po slovensky: `bezecke-topanky`, `klimatizacie`, `stropne-svietidla`, `retargeting-30d`, `lookalike-uzke`, `opusteny-kosik`, `vysoka-marza`, `nizka-marza` |
| **Cielenie / Zhoda** | Search: `exact`, `phrase`, `broad`, `dsa`, `competitor`. Display/Video: `remarketing`, `affinity`, `in-market`, `custom-intent`, `placement`. Shopping: `spag-[sku]`, `vysoka-marza`, `nizka-marza`. PMax: `audience-signals`. |

**Príklady:**
```
bezecke-topanky_exact
klimatizacie_broad
retargeting-30d_remarketing
kozmeticke-produkty_affinity
stropne-svietidla_custom-intent
nike-pegasus-39_spag
vsetky-produkty_audience-signals
```

### Úroveň reklamy (Ad Level)

**Vzorec:**
```
[format]_[verzia]_[hlavny-hook]_[cta]
```

**Slovník povolených premenných:**

| Premenná | Povolené hodnoty |
|---|---|
| **Formát** | `rsa` (Responsive Search Ad), `rda` (Responsive Display Ad), `vid-15s`, `vid-30s`, `vid-60s`, `shorts`, `img-1x1`, `img-16x9`, `bumper-6s`, `lead-form` |
| **Verzia** | `v1`, `v2`, `v3`... |
| **Hlavný hook** | `zlava-20`, `skuska-zdarma`, `referencie`, `funkcie`, `ugc`, `hodnotenie`, `cena`, `benefity`, `pred-a-po`, `doprava-zdarma` |
| **CTA** | `nakup-teraz`, `zistit-viac`, `registracia`, `ziskat-ponuku`, `rezervovat`, `objednat` |

**Príklady:**
```
rsa_v1_zlava-20_nakup-teraz
rda_v2_referencie_zistit-viac
vid-30s_v1_ugc-hodnotenie_ziskat-ponuku
shorts_v1_produkt-demo_nakup-teraz
bumper-6s_v1_brand-pripomente_zistit-viac
```

---

## 3. UTM — štandard nástroja

UTM parametre **nepíšeme ručne do finálnych URL** reklám. Každý účet má jeden **Final URL Suffix na úrovni účtu** s ValueTrack parametrami a názov kampane dopĺňa custom parameter `{_campaign}`. Auto-tagging (`gclid`) ostáva zapnutý, UTM ho dopĺňajú, nenahrádzajú.

**Prečo:** Shopify, serverové meranie, CRM a iné nástroje mimo Google vidia len UTM, nie `gclid`. UTM sú aj záloha, keď sa `gclid` stratí (Safari/ITP, odmietnutý consent, prehliadače, ktoré ho odstraňujú). `utm_id={campaignid}` drží históriu kampane v GA4 aj po premenovaní.

### Účtový Final URL Suffix (rovnaký pre všetkých klientov)

```
utm_source=google&utm_medium=cpc&utm_campaign={_campaign}&utm_id={campaignid}&utm_term={keyword}{product_id}&utm_content={creative}&utm_source_platform=Google+Ads
```

| Parameter | Hodnota | Zdroj |
|---|---|---|
| `utm_source` | `google` | natvrdo |
| `utm_medium` | `cpc` | natvrdo |
| `utm_campaign` | názov kampane **bez časti so stratégiou** | custom parameter `{_campaign}` na kampani |
| `utm_id` | ID kampane | ValueTrack `{campaignid}` |
| `utm_term` | Search: kľúčové slovo · Shopping/PMax: ID kliknutého produktu | ValueTrack `{keyword}{product_id}` |
| `utm_content` | ID reklamy (Shopping: ID produktovej reklamy, PMax prázdne) | ValueTrack `{creative}` |
| `utm_source_platform` | `Google Ads` | natvrdo |

**`{keyword}{product_id}`:** Search kliknutie má kľúčové slovo a nemá produkt, Shopping a PMax
naopak, takže v `utm_term` je vždy len jedno. GA4 tak spojí dopyt s kliknutým produktom (`sessionManualTerm` ×
`sessionGoogleAdsQuery`, `scripts/shopping_query_product.py --mode clicks --product-param utm_term`). **Overené v GA4:**
okolo 90 % relácií `google / cpc` zo Shoppingu a PMax nesie v `sessionManualTerm` ID produktu, všetky
sedia s offer ID v Merchant Center, Search ďalej kľúčové slovo; zvyšok sú relácie bez UTM, nie chyba makra. Platí
pre všetky účty. Účet so starším štandardom (`utm_term={keyword}`) `utm_setup.py` v náhľade navrhne aktualizovať;
zmena účtu ide ako každá iná na schválenie používateľa. Po zmene over v GA4 (od nasledujúceho dňa, GA4 mešká 1–2 dni), že
Shopping a PMax relácie nesú ID produktu a nikde nie je doslovné `{product_id}` (Google `validate_only` názvy makier
nekontroluje).

### Údržba `{_campaign}` (povinný krok pri každej kampani)

`{_campaign}` nie je ValueTrack, Google ho sám nevyplní. Musí byť na **každej kampani** nastavený ako custom parameter `campaign` = URI-enkódovaný názov kampane bez časti so stratégiou (`shop_conv_troas450_sk_lustre` → `shop_conv_sk_lustre`). Bez neho je `utm_campaign` prázdne.

**Nástroj:** `scripts/utm_setup.py` (Python, cez API)

| Situácia | Príkaz |
|---|---|
| Onboarding klienta / prvé nastavenie | `python3 scripts/utm_setup.py --customer-id <ID>` (náhľad) → po schválení `--apply` |
| **Nová kampaň alebo premenovanie** (build, reštrukturalizácia) | `python3 scripts/utm_setup.py --customer-id <ID> --sync-only --apply` **hneď po zmene** |
| Kontrola (audit, weekly check) | `python3 scripts/utm_setup.py --customer-id <ID>` (bez `--apply`, vypíše rozdiely) |

Nástroj predvolene synchronizuje len aktívne kampane typu BASE (`--include-paused` pridá pozastavené), zachová ostatné custom parametre a pred zmenou uloží zálohu. Existujúci iný účtový suffix neprepíše bez `--force-suffix`; starší štandard (`utm_term={keyword}`) spozná a aktualizuje bez neho. Upozorní na suffix alebo tracking template na úrovni kampane či ad group (tie účtový prebíjajú).

**Pri builde kampane cez API** nastav `campaign.url_custom_parameters = [{key: "campaign", value: encodeURIComponent(názov bez stratégie)}]` rovno pri vytvorení (v Pythone `utm_setup.campaign_param(názov)`). Prípadne spusti `--sync-only --apply` po builde.

**Voliteľne pre účty s mnohými kampaňami alebo zmenami mimo nás:** Google Ads script `google-ads-scripts/utm-campaign-param-sync.js` (denný beh v účte) robí to isté automaticky. Pri bežných klientoch stačí Python nástroj.

**Pred zmenou vždy** zobraz náhľad a počkaj na súhlas (zmena na úrovni účtu). Zmena URL parametrov nespôsobuje reset učenia ani novú kontrolu reklám.

**GA4:** pri kliku s `gclid` aj UTM má v GA4 vždy prednosť automatické značkovanie (`gclid`) pre **zdroj, médium
a kampaň** (štandardné dimenzie a atribúcia); nastavenie na prepnutie v GA4 neexistuje (bolo len v Universal
Analytics). UTM sa však neignorujú úplne: GA4 ich ukladá do **manuálnych dimenzií** (`sessionManualTerm`,
`sessionManualAdContent`, `sessionManualCampaignName`…), ktoré nesie väčšina
relácií `google / cpc`. Na tom stojí dopyt × produkt vyššie. Inak UTM slúžia nástrojom mimo Google (Shopify, Leadhub,
CRM) a ako záloha, keď sa `gclid` stratí. Automatické značkovanie v Google Ads nechať zapnuté. Zdroj: [GA4 – výhody automatického značkovania](https://support.google.com/analytics/answer/10723328).

**Obmedzenia:** custom parameter max 250 znakov. Video a Demand Gen kampane nemusia custom parameter na úrovni kampane podporovať, tam over v UI/Editore.

---

## 4. Vzorový výstup pre používateľa

Keď používateľ zadá napríklad: *"Idem spustiť vyhľadávaciu kampaň na Slovensku, cieľom sú konverzie na letné pneumatiky. Chcem presnú zhodu. Idem testovať 2 reklamy: jedna o cene, druhá o benefitoch."*

Vygeneruj tabuľku:

| Úroveň | Typ | Názov |
|---|---|---|
| **Kampaň** | Search | `s_conv_maxclicks_sk_letne-pneumatiky` (nová kampaň pod prahom štartuje na Max. kliknutiach so stropom) |
| **Ad Group** | Exact Match | `letne-pneumatiky_exact` |
| **Ad 1** | Cena (RSA) | `rsa_v1_cena_nakup-teraz` |
| **Ad 2** | Benefity (RSA) | `rsa_v2_benefity_nakup-teraz` |

UTM (cez účtový suffix, sekcia 3):
- Custom parameter kampane: `campaign` = `s_conv_sk_letne-pneumatiky` (bez `maxclicks`; keď kampaň neskôr prejde na `troas400`, názov sa zmení, UTM nie)
- Výsledná URL po kliknutí (príklad):
```
?utm_source=google&utm_medium=cpc&utm_campaign=s_conv_sk_letne-pneumatiky&utm_id=123456789&utm_term=letne%20pneumatiky&utm_content=987654321&utm_source_platform=Google+Ads
```
- Po vytvorení kampane: `python3 scripts/utm_setup.py --customer-id <ID> --sync-only --apply`

Názvy reklám (`rsa_v1_…`) sa v UTM neprenášajú. `utm_content` nesie ID reklamy (`{creative}`). Názvy reklám slúžia na orientáciu v účte a v reportoch Google Ads.

---

## 5. Konzistencia s ostatnými PPC skillmi

Tento skill definuje **záväznú naming konvenciu** pre všetky účty. Keď iný PPC skill (Video, GDN, Demand Gen, Shopping, Search, PMax) navrhuje štruktúru kampaní, názvy generuj podľa pravidiel z tohto skillu.

**Mapovanie skratiek na PPC skilly:**

| Skill | Typ kampane skratka | Príklad kampane |
|---|---|---|
| Video / YouTube | `v` | `v_aware_cpm_sk_brand-launch_q4-2026` |
| GDN / Display | `d` | `d_aware_cpm_sk_affinity-kozmetika` |
| Demand Gen | `dg` | `dg_conv_maxconv_sk_ecom-lookalike` |
| Standard Shopping | `shop` | `shop_conv_maxclicks_sk_zombie-produkty` |
| Search | `s` | `s_conv_troas400_sk_nonbrand-topanky` |
| Performance Max | `pmax` | `pmax_conv_troas350_sk_vsetky-produkty` |

**Špeciálne scenáre zo Shopping skillu:**

| Scenár | Názov kampane |
|---|---|
| Zombie Resurrection | `shop_conv_maxclicks_sk_zombie-produkty` |
| Brand Guardian | `shop_conv_cpc_sk_brand-guardian` (po prechode na cieľ od 50 nákupov za 30 dní `shop_conv_troas1200_sk_brand-guardian`) |
| Margin Defender (High) | `shop_conv_troas300_sk_vysoka-marza` |
| Margin Defender (Low) | `shop_conv_troas600_sk_nizka-marza` |
| Clearance Liquidation | `shop_conv_cpc_sk_vypredaj_blackfriday` |
| Query Sculpting Catcher | `shop_conv_cpc_sk_catcher-nonbrand` |
| Query Sculpting High Intent | `shop_conv_cpc_sk_vysoky-intent-sku` |

Stratégia v názve musí sedieť so stratégiou zo Shopping skillu (Brand Guardian štart na Manual CPC, tROAS 1000–1500 % až od 50 nákupov za 30 dní, Clearance
Manual CPC, Zombie Max. kliknutia so stropom); inak denná kontrola hlási `NAME_STRATEGY`.

---

## 6. Časté chyby, ktorým sa vyhnúť

- **Medzery v názvoch** → rozbíja UTM, GA4 ich nesprávne parsuje.
- **Diakritika** → `košice` sa v URL zobrazí ako `ko%C5%A1ice`. Vždy `kosice`.
- **Mix uppercase/lowercase** → `Search` a `search` sú v GA4 dva rôzne záznamy. Vždy lowercase.
- **Podčiarkovník namiesto pomlčky v rámci slova** → `letne_pneumatiky` rozbíja SPLIT analytiku. Správne: `letne-pneumatiky`.
- **Anglické výrazy tam, kde stačí slovenčina** → `summer-tires`, keď sa všade inde používa `letne-pneumatiky`. SK výrazy sú default, EN len pre technické termíny.
- **Nekonzistentné skratky** → raz `search`, raz `s`, raz `src`. Drž sa slovníka z tohto skillu.
- **Názvy bez verzie** → `nova-kreativa` nevieš porovnať. `v1`, `v2` vieš.
- **Príliš dlhé názvy** → Google Ads UI ich orezáva. Drž sa ~50 znakov.
- **Chýbajúci `{_campaign}` na novej/premenovanej kampani** → `utm_campaign` je prázdne alebo so starým názvom. Po každej zmene spusti `scripts/utm_setup.py --sync-only --apply`.
- **Ručné UTM vo finálnych URL reklám** → duplicitné parametre so suffixom, ťažká údržba. UTM idú len cez účtový suffix.
- **Suffix na úrovni kampane / ad group** → prebije účtový štandard. `utm_setup.py` na to upozorní, treba ho odstrániť.

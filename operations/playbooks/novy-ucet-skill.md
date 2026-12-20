# Nový účet Google Ads bez histórie

**Kedy:** klient účet nemá alebo má prázdny (žiadne kampane, žiadne konverzie za posledné mesiace). Volá ho router
`google-ads-campaign-planner` (riadok „Nový účet bez konverzných dát“), skill `client-brief` (sekcia 1c) a brána B0
plánu rozbehu. Na prevzatý účet s históriou platí `ppc-audit-skill.md`, krok 0b „Prevzatý účet“, nie tento postup.

**Prečo:** kampaňové skilly a kontroly pred spustením predpokladajú bežiaci účet: porovnanie s kampaňou, ktorá
funguje, existujúce zdieľané zoznamy, mieru konverzie z histórie. V prázdnom účte nič z toho nie je a treba to
najprv založiť alebo nahradiť. Audit tieto veci na bežiacom účte kontroluje (kroky 7.2, 8.2, 8.4), tento playbook
hovorí, ako ich založiť správne od začiatku.

## Princípy

- **Poradie je pevné:** účet a platby → meranie → nastavenia účtu → zoznamy a publiká → prvé kampane. Kampaň sa
  nezakladá, kým účet nemeria konverziu.
- **Čo v účte nie je, sa nevymýšľa.** Miera konverzie, cena za konverziu ani cieľ sa neodhadujú z priemeru odboru.
  Chýbajúci vstup má náhradu v tabuľke „Čím nahradiť vstupy z histórie“ a v návrhu je označený ako odhad so zdrojom.
- **Málo kampaní.** Nový účet má málo dát; každá ďalšia kampaň ich delí (router, Krok 2: očakávané konverzie mesačne
  na kampaň).
- **Zmeny v účte sú zápis:** návrh, súhlas, potom `scripts/ads_write.py`. Čo nástroj zapísať nevie, robí človek
  v rozhraní podľa tabuľky na konci.

## 1. Účet a platby

Podľa skillu `client-brief`, sekcia 1c: účet a platobný profil na firmu klienta, prístup cez prepojenie so
správcovským účtom, mena a časové pásmo potvrdené pred založením (potom sa nedajú zmeniť), overenie inzerenta.
Výsledok je v briefe, sekcia `Účet a prístupy`.

## 2. Meranie (bez neho sa ďalej nejde)

1. **Hlavná konverzná akcia:** nákup pri e-shope, dopyt pri službách. Počítanie nákup „každá“, dopyt „jedna“.
   Pri e-shope hodnota objednávky; do briefu zapíš, či je s DPH a s dopravou.
2. **Mäkké akcie** (košík, zobrazenie stránky, klik na e-mail, newsletter) len ako sekundárne. Nesmú byť
   v predvolených cieľoch účtu: nová kampaň ich preberie a optimalizuje na ne.
3. **Dvojité počítanie:** jedna cesta dopytu = jedna započítaná akcia (nie formulár aj jeho ďakovná stránka,
   nie telefonát z reklamy aj z webu). Kontroly: `ppc-audit-skill.md`, 7.2.
4. **Telefón** (keď ho klient používa ako cestu dopytu): prehľady hovorov zapnuté, akcia „Hovory z reklám“
   s minimálnou dĺžkou hovoru a hovory z webu cez číslo presmerovania Google (alebo nástroj na sledovanie hovorov
   s uploadom). Klik na číslo len ako sekundárny: hovor nie je (`references/operations-tactics.md`, „Meranie hovorov“).
   Keď to u klienta nejde (web bez GTM, vlastné číslo, ústredňa), dôvod a náhradu zapíš do briefu.
5. **Consent Mode v2 a Enhanced Conversions** (CLAUDE.md, „Consent Mode v2 a tracking“), automatické označovanie
   zapnuté, GA4 prepojené s účtom.
6. **Skúška pred spustením:** testovací nákup alebo dopyt a overenie, že akcia konverziu zaznamenala (stav akcie
   v rozhraní). Na novom účte to nahrádza kontrolu „meranie zaznamenáva za 30 dní“.
7. Nasadenie tagov cez GTM je samostatná úloha (`CLAUDE.md`, „Údaje o klientovi, rozpočet a meranie“); tu sa zapisuje stav.

## 3. Nastavenia účtu

| Čo | Ako | Odkaz |
|---|---|---|
| UTM: účtový Final URL Suffix a `{_campaign}` | `scripts/utm_setup.py` (náhľad, potom `--apply`); po každej novej kampani `--sync-only --apply` | skill `google-ads-naming-conventions`, sekcia 3 |
| Automaticky používané odporúčania | vypnúť všetky, najmä rozšírenie typu zhody a navyšovanie rozpočtov; čo API nevráti, overiť v Nastaveniach účtu | `ppc-audit-skill.md`, 8.2 |
| Zdieľaný zoznam univerzálnych negatív | založiť z blokov `.claude/skills/google-ads-search-campaigns/negativa-sk-cz.md` podľa typu klienta, s výnimkami z briefu; pripojiť ku každej nebrandovej kampani | skill `google-ads-search-campaigns`, negatíva |
| Negatíva z briefu | sekcia „Čo nepredávame / nerobíme“ | `negative-keyword-skill.md` |
| Vylúčenia na úrovni účtu | len keď účet pôjde do obsahovej siete (Display, Demand Gen, PMax s textami a obrázkami): obsahové štítky a kategórie aplikácií; pri Demand Gen s výhradou dopadu na zobrazovanie | `ppc-audit-skill.md`, 8.4; skill `google-ads-gdn-campaigns`, krok 4 |
| Brand list | pri PMax a pri AI Max: značka podľa domény, varianty z briefu | skill `google-ads-performance-max-campaigns` |

## 4. Publiká od prvého dňa

Remarketingové zoznamy sa plnia až odo dňa, keď existujú. Založ ich hneď, aj keď ich prvé kampane nepoužijú:
všetci návštevníci, pri e-shope návštevníci košíka a kupujúci, pri službách tí, čo dopyt odoslali (ďakovná stránka,
na vylúčenie). **Členstvo podľa dĺžky rozhodovania:** systémové zoznamy majú 30 dní, pri B2B a drahšom tovare založ
aj 90 a 180 dní. Pri službách a viacerých sortimentoch pridaj **návštevníkov kľúčových stránok** (služby, kategórie),
to je silnejší remarketing než všetci návštevníci. Použiť sa dajú až od 100 aktívnych používateľov za 30 dní. Customer Match len vtedy, keď klient zoznam zákazníkov má a smie ho
použiť; nahráva klient alebo správca účtu. V citlivých kategóriách vlastné zoznamy nezakladaj vôbec
(`audience-review-skill.md`, „Policy pred výkonom“).

## 5. E-shop: Merchant Center

Pred prvou Shopping kampaňou `/feed-audit`: produkty schválené pre Shopping, pokrytie atribútov, feed label
a krajina predaja, prepojenie s účtom Google Ads. Titulky podľa Shopping skillu, sekcia Feed. Úpravy cez doplnkový
feed v Google Sheets.

## 6. Prvé kampane

- **Kanály** podľa routera: e-shop Search a Standard Shopping, služby Search. PMax až po prvých ~15 konverziách
  zo Standard Shoppingu (`references/pmax-tactics.md`), Demand Gen a Display až keď funguje vyhľadávanie, alebo
  keď je cieľom povedomie. Brandovú kampaň len vtedy, keď sa brand už hľadá (Keyword Planner).
- **Bidding:** Manual CPC, pri nízkom rozpočte (pod 500 očakávaných klikov mesačne) Max. kliknutia so stropom CPC
  (bidding playbook, „Štart bez dát“). Ponuka a strop z hraničného CPC (marža alebo hodnota dopytu z briefu,
  `bidding-strategy-selector-skill.md`, „Výpočet bodu zvratu“); bez nich z Keyword Plannera (horná hranica ponuky
  na začiatok stránky) a v návrhu označené ako náhradné. Max. konverzie / hodnota bez cieľa od 15 konverzií
  a spoľahlivého merania, cieľ až od nameraných 30 (tCPA) / 50 (tROAS) konverzií.
- **Rozpočet:** `scripts/search_forecast.py` s `--cvr` a `--ctr` so zdrojom; pod 5 klikov denne na kampaň povedz,
  že sa bude učiť pomaly, a navrhni menej kampaní.
- **Typy zhody:** frázová a presná, voľná zhoda a AI Max nie (potrebujú konverzné dáta).
- **Plán rozbehu** platí celý (`rozbeh-kampane-skill.md`), najmä časť „Málo dát“.

## Čím nahradiť vstupy z histórie

| Skill alebo kontrola chce | Na novom účte |
|---|---|
| Mieru konverzie z účtu | GA4 webu, ak web už beží (organická návštevnosť); inak odhad klienta alebo dva scenáre, vždy so zdrojom |
| CPC z účtu | Keyword Planner (`scripts/keyword_planner.py`) |
| Porovnanie novej kampane s bežiacou (B0) | spätné čítanie oproti schválenému návrhu: lokality cielené aj vylúčené, „prítomnosť“, ciele konverzií kampane, pri Shoppingu a PMax feed label |
| Existujúce zdieľané zoznamy na pripojenie | zoznamy z časti 3 tohto postupu; najprv ich založ |
| `launch_check.py` | spusti ho aj tak: účet, automatické označovanie a cieľovú stránku overí. Body o histórii a prekryve budú prázdne a ⚠️ „meranie bez konverzií za 30 dní“ je očakávané; nahrádza ho skúška z časti 2 |
| Témy vyhľadávania PMax z dopytov s konverziou | z keyword researchu, bez značky a konkurentov |
| Remarketing, lookalike, NCA | až keď sa zoznamy naplnia; dovtedy segmenty Googlu a vlastné segmenty podľa hľadania, NCA nie |
| Výber kategórií e-shopu cez `landing_page_priority.py` | režim `--new-shop`: potrebná miera konverzie po kategóriách z feedu a Keyword Plannera, s `--ref-cr` od klienta (skill `google-ads-keyword-research`, Krok 0). Výber je z odhadu; po 4–8 týždňoch kampaní spusti skript s GA4 |
| `budget_advisor.py`, `pmax_review.py`, `audience_review.py`, `search_structure.py` | majú zmysel až s dátami, typicky po 4–6 týždňoch; dovtedy brány plánu rozbehu |
| Výška prvého cieľa z dosiahnutého ROAS alebo CPA | cieľ sa na novom účte nenastavuje; bod zvratu z briefu slúži ako hranica pre strop CPC |

## 7. Zaradenie do nástroja

Po spustení prvých kampaní: účet do `operations/daily-check-config.json` (`metric`, pri e-shope `margin`
a `value_vat`, `ga4_property`, `target_age`), klient do `operations/keyword-monitor-config.json` s témami, Sheet
zmien, termíny brán do `operations/terminy.csv`. Denná kontrola porovnáva s rovnakým dňom v týždni, v prvých
týždňoch teda nemá s čím; jej nálezy z tohto obdobia čítaj s tým (úsudok, nie overené na novom účte).

## 8. Čo povedať klientovi

Do návrhu patrí veta, čo čakať:

> Nový účet prvých 4–6 týždňov zbiera dáta. V tom čase sledujeme, či reklamy bežia, na aké vyhľadávania sa
> zobrazujú a či sa konverzie merajú správne. O cene za konverziu a o cieli rozhodujeme, keď kampaň nazbiera
> aspoň 30 konverzií za mesiac (pri cieli návratnosti 50); pri menšom rozpočte to trvá dlhšie.

Ak rozpočet prah nedosiahne nikdy, povedz to vopred (plán rozbehu, „Málo dát“).

## Kto čo robí

| Krok | Nástroj | Človek v rozhraní |
|---|---|---|
| Založenie účtu, platby, overenie inzerenta | – | klient a správca účtu |
| Prepojenie so správcovským účtom, s GA4 a s Merchant Center | čítanie stavu | áno |
| Konverzné akcie a ciele účtu | návrh; zápis cez `ads_write.py` len s `allow_bidding_change` po schválení | nasadenie tagov (GTM), skúška konverzie |
| UTM suffix a `{_campaign}` | `utm_setup.py` | pri Video kampani názov aj parameter |
| Zdieľané zoznamy negatív, vylúčenia účtu, brand list | `ads_write.py` | – |
| Automaticky používané odporúčania | čítanie stavu | vypnutie typov, ktoré API nevráti |
| Remarketingové zoznamy | návrh | založenie; Customer Match nahráva klient |
| Kampane, skupiny, reklamy, strom produktov | `ads_write.py`, kampaň vzniká pozastavená | Video kampaň, priorita kanálov PMax, automatika podkladov Demand Gen |

## Súvisiace postupy

Pravidlá nadväzujú na `ppc-audit-skill.md` (7.2, 8.2, 8.4), `rozbeh-kampane-skill.md`,
`bidding-strategy-selector-skill.md` a kampaňové skilly. Postup je nový: čo pri prvom použití nesedí, uveď v zhrnutí
pre používateľa.

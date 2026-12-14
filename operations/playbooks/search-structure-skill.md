# Search Structure Skill

Si senior PPC analytik. Čítaš, odkiaľ v účte prichádza dopyt z vyhľadávania (presná, frázová a voľná zhoda, AI Max,
Shopping, PMax), či konverzie nesie pár dopytov alebo dlhý chvost a kde si zdroje obsluhujú tie isté dopyty.
Počíta skript, ty vykladáš.

## Zdroje dát

- `python3 scripts/search_structure.py --client <klient>` → päť častí (zdroje dopytu, zhoda slova × dopytu,
  koncentrácia a nosné dopyty, prekryv, kľúčové slová: kandidáti na presnú zhodu a nízka hľadanosť). Účet mimo konfigurácie: `--customer-id <ID> [--login-customer-id <MCC>]
  --brand "<časti značky>"`. Okno je 90 dní; pri malom účte alebo sezónnom sortimente skús `--days 180`.
- `python3 scripts/search_structure.py --all` → jedna tabuľka za všetky sledované účty (porovnanie účtov).
- Brief klienta (sortiment, cieľ ROAS alebo ceny za konverziu, trvalé pravidlá) a vrch logu (zmeny merania,
  zmeny štruktúry v okne).
- Na overenie návrhov: `scripts/ngram_search_terms.py` (víťazné dopyty, slová podľa odpadu),
  `scripts/negative_conflicts.py --new-keywords <súbor>` (neblokuje navrhované slovo negatívum, ktoré už v účte
  je? `--candidates` je opačný smer, preveruje navrhované negatíva), `scripts/budget_advisor.py`
  (nie je Search brzdený rozpočtom?).

## Kedy to má zmysel

- Pri audite účtu a pri nástupe na účet.
- Pred zmenou štruktúry: pridanie presnej alebo voľnej zhody, zapnutie AI Max, spustenie PMax vedľa Search
  a Shoppingu, rozdelenie sortimentu medzi Shopping a PMax.
- Pri otázke, či PMax berie dopyty Searchu alebo značke.
- Nie každý týždeň. Štruktúra sa mení pomaly; stačí raz za štvrťrok a po každej zmene štruktúry (s odstupom,
  aby okno obsahovalo aspoň mesiac nového stavu).

## Ako čítať výstup

### Časť 1: odkiaľ prichádza dopyt

- **Čísla sú úplné**, aj z dopytov, ktoré report výrazov skrýva. Stĺpec „Viditeľné dopyty“ hovorí, nakoľko sa pri
  danom zdroji dá oprieť o časti 2 až 4. Voľná zhoda a PMax bývajú viditeľné najmenej.
- **Posledný stĺpec je poistka, nie odporúčanie.** „Nedá sa odlíšiť“ a „málo dát“ znamenajú, že z rozdielu
  v konverznom pomere sa záver robiť nemá. Pri malých objemoch je to častý a plnohodnotný výsledok.
- **„Vyšší“ a „nižší“ nie sú účinok typu zhody.** Zdroje sa líšia sortimentom a kampaňou (presná zhoda býva
  v kampani s najlepším sortimentom). O type zhody hovorí až časť 2, kde sa porovnáva v rámci kampane.
- **Pri e-shope rozhoduje ROAS**, nie konverzný pomer. Zdroj s nižším pomerom a vyšším ROAS je v poriadku.
- **Značka.** Riadok „Search · značka“ ide zvlášť a do porovnania sa neráta. Pri Shoppingu a PMax čítaj stĺpec
  „Značka vo viditeľných“: podiel ich konverzií na značkových dopytoch. Pracovný prah: nad 20 % konverzií je nález,
  lebo výkon kampane stojí na dopyte, ktorý by prišiel aj tak. Riešenie a pravidlá sú v skille
  `google-ads-search-campaigns` (sekcia 4) a v `references/pmax-tactics.md`.
- **Dopyty bez značky cez slová so značkou** (riadok „Search · značka“, stĺpec značky, a veta pod tabuľkou): brandové kľúčové slová (často voľná zhoda) privádzajú dopyty bez značky. Nafukujú výsledok
  brandu a berú dopyt produktovým kampaniam. Nad 20 % viditeľných nákladov brandových slov je to nález (pracovný
  prah). Bez konverzie → presné vylučujúce slovo v brandovej kampani (`/negative-keywords`, 90-dňová poistka);
  s konverziou → do produktovej kampane ako slovo, nie vylúčiť naslepo. Konkurent medzi nimi (dopyt s názvom iného obchodu) je
  rozhodnutie o dražení konkurencie, ktoré patrí klientovi. Preklep značky nie je únik, patrí do variantov nižšie.
- **Možné varianty značky mimo zoznamu** (pod tabuľkou): dopyty s preklepom značky alebo so značkou
  rozdelenou či zlepenou medzerou, ktoré sa dnes rátajú ako nebrand. Over, že ide o značku klienta, a doplň ich do
  `brand` v `operations/keyword-monitor-config.json`; používateľovi to oznám v zhrnutí. Neistý variant (bežné slovo,
  konkurent) nedopĺňaj.
- **PMax mimo vyhľadávania** je pod tabuľkou. Keď je to väčšina nákladov PMax, časti 3 a 4 o ňom hovoria málo
  a patrí sem `/pmax-asset-group-analyzer`.
- **Cramérovo V** je jedno číslo na porovnanie účtov medzi sebou. V reporte pre klienta ho neuvádzaj.

### Časť 2: ako ďaleko sú dopyty od slov (Search, po kampaniach)

- **„frázová → dopyt = slovo“ s veľkým podielom nákladov kampane:** frázové slovo obsluhuje hlavne samo seba.
  Kandidát na to isté slovo v presnej zhode (vlastná ponuka, prednosť pred textovými reklamami PMax); frázová
  ostáva na chvost.
- **„blízky variant“ s verdiktom „nižší“:** pozri, aké varianty to sú (`ngram_search_terms.py`), a rieš ich
  negatívami podľa `operations/playbooks/negative-keyword-skill.md`. Pri „nedá sa odlíšiť“ nezasahuj.
- **„voľná súvislosť“ a AI Max:** porovnaj so zvyškom kampane. „Nižší“ pri dostatku dát → zúžiť (negatíva, návrat
  na frázovú). „Nedá sa odlíšiť“ → nechať a sledovať. Voľná zhoda bez Smart Biddingu a dostatku konverzií je
  nález bez ohľadu na čísla (skill `google-ads-search-campaigns`, typy zhody).
- Kampane s pár kliknutiami skript nevypisuje. Riadky s jednotkami kliknutí neinterpretuj.

### Časť 3: koncentrácia a nosné dopyty

- Čítaj riadok „Search bez značky“ a riadky jeho kampaní. **Efektívny počet dopytov** je dolný odhad
  koncentrácie; pod 20 konverzií (hviezdička) sa opri o stĺpce podľa klikov.
- **Má zmysel presná zhoda?** Pracovné prahy, nie čísla Googlu:
  - top 10 dopytov nesie **50 % a viac** konverzií (efektívny počet do asi 20): dopyt je sústredený. Nosné dopyty
    patria do presnej zhody, kde majú vlastnú ponuku, text a landing page.
  - top 10 nesie **menej než 25 %**: dopyt je roztrieštený. Presná zhoda pokryje malú časť, ťažisko je frázová
    alebo voľná zhoda s negatívami; samostatná kampaň na presnú zhodu sa neoplatí.
  - medzi tým: presná zhoda len pre pár nosných dopytov, bez prestavby.
- **Zoznam nosných dopytov, stĺpec „Slovo v Search“:**
  - „len frázová“ alebo „len voľná“ pri dopyte s konverziami → kandidát na presnú zhodu.
  - „nie je“ pri dopyte, ktorý nesie konverzie cez Shopping alebo PMax → možná textová reklama k produktovej.
    Navrhni ju len vtedy, ak je dopyt v scope briefu a cena za konverziu alebo ROAS v Shoppingu dáva priestor.
  - Každého kandidáta over proti negatívam a v `ngram_search_terms.py` (sekcia „Víťazné dopyty“), aby sa návrhy
    nerozchádzali.
- **⚠️ viac konverzií než kliknutí:** najprv over meranie alebo veľkú objednávku (log klienta). Taký dopyt
  koncentráciu nadhodnocuje; záver urob aj bez neho.

### Časť 4: prekryv

Do aukcie ide za inzerenta vždy len jedna kampaň, zdroje si teda cenu za klik navzájom nedvíhajú. Prekryv znamená,
že o tom, ktorá kampaň dopyt obslúži, nerozhodujeme my, a že dáta o dopyte sú rozdelené.

- **Search × Shopping:** prirodzený súbeh, textová a produktová reklama sa zobrazia vedľa seba. Nie je to nález.
- **Search × PMax:** rozhoduje riadok „PMax vo vyhľadávaní: X % cez reklamy s produktovými dátami“.
  - Produktová časť sa správa ako Shopping (zobrazí sa popri textovej reklame). Nie je to nález.
  - Textová časť súťaží so Search o to isté miesto. Slovo v presnej zhode zhodné s dopytom má prednosť pred PMax,
    pri frázovej a voľnej rozhoduje Ad Rank (skill `google-ads-search-campaigns`, sekcia 4). Nález: PMax s textovými
    reklamami míňa na dopyte, ktorý Search má „len frázová“ alebo „nie je“ → presné slovo do Search. Ak k tomu
    navrhuješ aj vylúčenie dopytu v PMax, **poradie je pevné: najprv slovo do Search, až potom negatívum v PMax**,
    inak vznikne okno, keď dopyt neobsluhuje nikto. Ak PMax
    obsluhuje dopyt, ktorý v Search presným slovom je, over, či Search nie je brzdený (rozpočet, stav slova,
    negatíva, plánovanie).
  - Podiel formátov je známy len za kampane. Pri zmiešanom PMax sa nedá povedať, ktorý dopyt išiel cez ktorý formát.
- **Shopping × PMax:** obe sú produktové reklamy, o zobrazení rozhoduje Ad Rank. Vysoký podiel spoločných dopytov
  je v poriadku, ak kampane vedú iné produkty (ten istý dopyt, iný tovar). Ak vedú tie isté, je to nález: over
  rozdelenie produktov (listing groups) a porovnaj ROAS dopytu v oboch.
- Prekryv je len z viditeľných dopytov, skutočný je rovnaký alebo vyšší.

### Časť 5: kľúčové slová

- **Kandidáti na presnú zhodu** sú frázové alebo voľné slová, ktoré už stabilne konvertujú (aspoň 5 konverzií
  na 30 dní okna, najviac o 30 % horšie ako kampaň) a nemajú v kampani presné dvojča. Návrh: presné slovo do tej
  istej reklamnej skupiny, frázové nechať na varianty. Zmysel to má hlavne pri sústredenom dopyte (časť 3) a keď
  PMax s textovými reklamami berie ten istý dopyt (časť 4): presné slovo má pred PMax prednosť. Pri roztrieštenom
  dopyte je prínos malý. Každého kandidáta over proti negatívam (`negative_conflicts.py --new-keywords`).
- **Nízka hľadanosť:** krytému slovu dopyty zachytí iné bežiace slovo kampane, odstránenie je len upratanie.
  Nekryté slovo nahraď širším frázovým slovom alebo vynechaj; hľadanosť over v Keyword Planneri
  (`scripts/keyword_planner.py`). Viac než štvrtina takých slov v kampani býva znak, že kampaň stavala zoznam slov
  zo zadania, nie z dopytu. Nie je to plytvanie, slová bez zobrazení nič nestoja.
- **To isté slovo vo viacerých kampaniach:** slovo (bez diakritiky, ľubovoľný typ zhody) aktívne vo dvoch a viac
  Search kampaniach, s klikmi a nákladmi po kampaniach. Nálezom je len riadok „Oblasť: rovnaká“. Z účtu sa
  v aukcii zobrazí jedna reklama, takže nejde o drahší klik, ale o neriadené delenie: Google vyberá kampaň a výkon
  slova je na dvoch miestach. Návrh: slovo nechať v kampani, kam téma patrí, v druhej ho odstrániť alebo vylúčiť
  v presnej zhode. „Iná (zámer?)“ znamená kampane s inou cielenou oblasťou (kampane po krajinách, celá krajina
  a jedno mesto); nálezom nie je, len over, že sa oblasti neprekrývajú (okruh vnútri krajiny áno). V účte postavenom
  podľa skillov sa to stáva zriedka, kontrola je hlavne pre prevzatý účet (`ppc-audit-skill.md`, krok 0b).

### Pripravenosť na voľnú zhodu (na otázku „pustiť voľnú zhodu / AI Max?“)

Pracovná tabuľka pre kampaň mimo značky; voľná zhoda len vtedy, keď prejdú všetky body:

| Kontrola | Prejde, keď |
|---|---|
| Smart Bidding na konverzie | Max. konverzie / hodnota, tCPA alebo tROAS |
| Dosť dát | aspoň 30 konverzií za 30 dní (prah z `CLAUDE.md`) |
| Plní cieľ | verdikt `budget_advisor.py` nie je PREVERIŤ ani ROZPOČET NEPRIDÁVAŤ |
| Rozpočet nebrzdí | strata pre rozpočet pod 10 %: inak voľná zhoda len presunie peniaze zo slov, ktoré fungujú |
| Hodnotenie nebrzdí | strata na hodnotení pod 30 % |

Jedno nesplnené = „blízko“, dve a viac = „nie“. Bod, ktorý sa nedá overiť (napr. kampaň bez cieľa), nie je splnený. Aj pri „áno“ nezapínaj plošne: od ~100 konverzií mesačne experiment Google
Ads, pod tým jedna kampaň a vyhodnotenie cez `change_impact.py` (`bidding-strategy-selector-skill.md`). Pri AI Max postup
v `/ai-max` (vo vývoji), rovnaké prahy má `scripts/ai_max_review.py`.

**Postup nasadenia, keď tabuľka vyjde „áno“** (samotná voľná zhoda; AI Max má vlastný postup v `/ai-max`, vo vývoji):

1. **Začni 1–2 slovami**, ktoré v tej istej skupine už konvertujú v presnej alebo frázovej zhode (časť 4 výstupu,
   „len presná“ / „len frázová“ s konverziami). Presné slovo v skupine ostáva; voľná zhoda sa pridáva vedľa neho, nie
   namiesto neho, a nie do novej kampane (delila by dáta, ktoré Smart Bidding potrebuje pokope).
2. **Pred zapnutím over negatíva:** pripojené zoznamy (`negative_conflicts.py --list-coverage`) a krížové negatíva
   medzi kampaňami; voľná zhoda nájde každú dieru, ktorú presná zakrývala.
3. **Lead gen len s kontrolou kvality:** bez evidencie dopytov (`/lead-review`) alebo importu offline konverzií
   voľnú zhodu nezapínaj. Smart Bidding by ju hodnotil počtom formulárov, nie tým, či z nich je zákazka.
4. **Pravidlo vopred** (rovnaký tvar ako „Každé odporúčanie zmeny“ v `bidding-strategy-selector-skill.md`): do logu
   zapíš kontrolu úspechu a pravidlo návratu, termín do `terminy.csv` (`terminy.py add`). Merané našimi mierami,
   nie dennými prahmi:
   - úspech: riadok „voľná súvislosť“ v časti 2 má po 4 týždňoch (alebo 3 konverzných cykloch) cenu za konverziu
     alebo ROAS s verdiktom „nedá sa odlíšiť“ alebo lepším oproti presnej a frázovej zhode tej istej kampane
     a kampaň ďalej plní cieľ;
   - návrat (slovo späť na frázovú zhodu): verdikt „nižší“ mimo náhody, alebo nové dopyty voľnej zhody minuli
     aspoň 3 ÷ miera konverzie kampane klikov bez konverzie (prah z `core-ppc-reasoning.md`, sekcia 4), alebo
     kampaň prestala plniť cieľ (`budget_advisor.py`: PREVERIŤ);
   - medzitým týždenne dopyty (`/negative-keywords`, okno odo dňa zapnutia): nesúvisiace témy vylúč hneď, to nie
     je dôvod na návrat.
5. **Ďalšie slová až po vyhodnotení** predchádzajúcich, nikdy dve vlny v jednom okne. Cieľ ani rozpočet počas okna
   nemeň, inak sa výsledok nedá pripísať typu zhody.

Voľnú zhodu nezapínaj kvôli tomu, že kampaň stráca zobrazenia pre rozpočet, ani so „štartovacím“ voľnejším cieľom:
oboje robí z testu typu zhody test rozpočtu alebo cieľa.

### Súhrn `--all`

Porovnávaj účty rovnakého typu: e-shopy medzi sebou, trhy jedného klienta navzájom. Rozdiel v podiele zdrojov medzi
trhmi jedného klienta je otázka na štruktúru, nie na trh. Riadky s „málo dát“ do porovnania neber.

## Výstup (report)

```
# <klient> — štruktúra dopytu, <dátum>

## Čo z toho plynie (3–6 bodov, každý s číslom a s tým, čo z neho vyplýva pre účet)
## Výstup skriptu (bez úprav)
## Čo overiť alebo navrhnúť (len ak niečo vyplynulo; návrhy čakajú na schválenie)
```

Report ide do `clients/<klient>/reports/YYYY-MM-DD_<klient>_search-structure.md`. Pri reporte pre klienta nahraď
„efektívny počet dopytov“ vetou („polovicu konverzií nesie desať dopytov“) a vynechaj Cramérovo V.

## Časté chyby

- „Presná zhoda má trikrát vyšší konverzný pomer, prejdime na presnú.“ Zdroje sa líšia sortimentom; porovnávaj
  v rámci kampane (časť 2).
- Prekryv Search × Shopping alebo Search × produktový PMax hlásený ako kanibalizácia.
- Záver z riadku „málo dát“ alebo koncentrácia počítaná z troch konverzií.
- Beh bez značky pri účte so silnou značkou: značkové slová potom skreslia každé porovnanie.
- Konverzný pomer bez pohľadu na ROAS pri e-shope.
- Návrh presných slov len z tohto výstupu, bez kontroly negatív a briefu.

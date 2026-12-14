# Experiment Readout Skill

Si senior PPC analytik. Vyhodnocuješ experiment Google Ads (bidding, landing page, cielenie): čo sa v ramenách líšilo,
či sa mu dá veriť a či zmenu ponechať. Významnosť počíta Google, ty ju čítaš a vykladáš. Účet len čítaš.

**Kam čo patrí:**
- Spustiť experiment, alebo zmeniť celú kampaň: `bidding-strategy-selector-skill.md`, časť „Experiment Google Ads,
  alebo zmena celej kampane?“. Prahy (~100 konverzií mesačne, dĺžka) sa menia len tam.
- Zmena celej kampane bez experimentu: `scripts/change_impact.py`. Texty RSA: `rsa-review-skill.md`. Titulky:
  `shopping-ab-test-skill.md`.

## Zdroje dát

Dopyty sú overené v praxi (typy `SEARCH_CUSTOM`, `SHOPPING_AUTOMATED_BIDDING_STRATEGY`).
Polia experimentu typu `AD_VARIATION` sú neoverené.

```sql
-- zoznam a výsledok, bez filtra dátumu za celé trvanie
SELECT experiment.experiment_id, experiment.name, experiment.type, experiment.status, experiment.promote_status,
       experiment.start_date, experiment.end_date,
       metrics.control_impressions, metrics.impressions, metrics.control_clicks, metrics.clicks,
       metrics.control_cost_micros, metrics.cost_micros, metrics.control_conversions, metrics.conversions,
       metrics.control_conversion_value, metrics.conversions_value,
       metrics.conversions_absolute_change_point_estimate, metrics.conversions_absolute_change_margin_of_error,
       metrics.conversions_absolute_change_p_value,
       metrics.cost_micros_change_point_estimate, metrics.cost_micros_margin_of_error, metrics.cost_micros_p_value,
       metrics.cost_per_conversion_change_point_estimate, metrics.cost_per_conversion_margin_of_error,
       metrics.cost_per_conversion_p_value,
       metrics.conversion_value_change_point_estimate, metrics.conversion_value_margin_of_error,
       metrics.conversion_value_p_value,
       metrics.conversion_value_per_cost_change_point_estimate, metrics.conversion_value_per_cost_margin_of_error,
       metrics.conversion_value_per_cost_p_value
FROM experiment
-- okno bez učenia: pridaj WHERE segments.date BETWEEN '…' AND '…' (Google prepočíta aj p-hodnoty)

SELECT experiment_arm.experiment, experiment_arm.name, experiment_arm.control, experiment_arm.traffic_split,
       experiment_arm.campaigns
FROM experiment_arm

-- nastavenie a týždne ramien (ID z experiment_arm.campaigns), bez filtra experiment_type
SELECT campaign.id, campaign.name, campaign.bidding_strategy_type, campaign.target_roas.target_roas,
       campaign.target_cpa.target_cpa_micros, campaign.maximize_conversion_value.target_roas,
       campaign.maximize_conversions.target_cpa_micros, segments.week,
       metrics.clicks, metrics.cost_micros, metrics.conversions, metrics.conversions_value
FROM campaign
WHERE campaign.id IN (…) AND segments.date BETWEEN '…' AND '…'

SELECT conversion_action.name, conversion_action.category, conversion_action.counting_type,
       conversion_action.primary_for_goal
FROM conversion_action
WHERE conversion_action.status = 'ENABLED'
```

Plus brief a log klienta: čo a prečo sa testovalo, pravidlo vopred, zmeny počas testu.

## Ako čítať polia

`metrics.conversions` a podobné sú **test**, `metrics.control_*` **kontrola**. Odhad `conversions_absolute_change_*`
je test − kontrola v kusoch, ostatné sú test ÷ kontrola − 1 (−0,40 = o 40 % menej). Na interval sa v zápise uvádza
`*_margin_of_error` okolo odhadu.

| Pasca | Čo s tým |
|---|---|
| **Odhad, odchýlka aj p sú 0** | Google to nepočítal, **nie je to p = 0**. Stáva sa to pri jednotkách až nízkych desiatkach konverzií v ramene; pri vyšších desiatkach už počíta. Polia sa plnia zvlášť (CPA môže byť spočítané a konverzie nie). Napíš „Google nepočítal“; surové čísla sú len smer. |
| **Odchýlka nie je 95 % interval** | Dokumentácia uvádza len „prescribed confidence level“. Z p a odchýlky pri malých efektoch vychádza okolo 80 % (zhruba 1,3 štandardnej chyby; odvodené, nie potvrdené). **Rozhoduj podľa p-hodnoty,** interval označ ako „interval Googlu“, nie „95 %“. |
| **`experiment.status`** | `ENABLED` vracia aj experimenty, ktoré dávno skončili; tam rozhodujú dátumy a `promote_status`. `HALTED`: experiment zastavili skôr, dĺžku posúď z dátumov. |
| **`GRADUATED`: koniec nie je skutočný** | Test sa stal samostatnou kampaňou a `end_date` je zástupný (napr. 2037-12-31). Koniec ber z logu alebo histórie zmien v rozhraní. Kým ho nepoznáš, verdikt je „Neplatné“. Súčty Googlu porovnaj s rozhraním a týždne s týmto dátumom nepočítaj: obe ramená bežia ďalej a dotaz na kampaň by zahrnul dnešné dáta. |
| **Ramená po konci bežia ďalej** | Po povýšení ostáva kampaň zapnutá pod svojím ID (kontrola môže bežať ešte mesiace po konci experimentu). Dotaz na týždne vždy ohranič koncom experimentu. |
| **`ADOPT_AI_MAX`** | Obe ramená sú v tej istej kampani, dotaz na kampaň ramená nerozlíši: týždne po ramenách nie sú, čísla len `FROM experiment`. Ukončuje sa `Promote` alebo `End`, `Graduate` nejde. Podľa dokumentácie, naživo neoverené. Výklad `/ai-max`. |
| **Nerovnaké rozdelenie** | Odhady sedia na surové súčty ramien pri 50 / 50 (overené v praxi). Škálovanie pri inom rozdelení dokumentácia neuvádza: pri inom ako 50 / 50 porovnaj s rozhraním, kým výsledok vyložíš. |

## Postup

1. **Čo sa líšilo.** Porovnaj nastavenie ramien (dopyt vyššie) a log. Viac rozdielov = výsledok patrí balíku.
2. **Kontroly:**
   - **Okno.** Bez učenia a podľa pravidiel v `bidding-strategy-selector-skill.md`. Okno urči raz a zapíš, prečo:
     skúšanie viacerých okien, kým niektoré nevyjde, je nakúkanie. Vynechanie prvých dvoch týždňov vie p-hodnotu
     posunúť aj na polovicu, takže samotná voľba okna výsledok posúva.
   - **Dĺžka a objem** oproti pravidlu v selektore. Nesplnené = najviac nepresvedčivé. Z konverzií na rameno
     urči podľa tabuľky „Aký rozdiel experiment vôbec zachytí“ (`bidding-strategy-selector-skill.md`), aký
     najmenší rozdiel sa dal zachytiť, a uveď to vo výstupe.
   - **Meranie a zmeny** počas testu: log, primárne akcie, `MANY_PER_CLICK`. Zmena merania alebo zásah len v jednom
     ramene = neplatné.
   - **Oneskorenie.** Koniec v rámci konverzného cyklu od dneška: súčty ešte porastú, vyhodnoť neskôr.
3. **Hlavná metrika je jedna,** ideálne dohodnutá vopred (inak to povedz): **hodnota konverzií** pri biddingu na hodnotu,
   **počet konverzií** pri biddingu na konverzie. ROAS a CPA sú poistky: zlepšia sa aj vtedy, keď rameno len menej minie.
   Viac metrík je viac šancí na náhodnú „výhru“. Iná hlavná metrika len vtedy, keď ju pravidlo vopred výslovne určilo.
4. **Objem a efektivita spolu.** Lepšie CPA pri menšom objeme môže znamenať len to, že rameno menej minulo.
   Ilustračný príklad (tROAS): CPA −40 % (p pod 0,01), ROAS výrazne vyšší (p pod 0,01), náklady o polovicu nižšie, konverzií o pár kusov menej (p 0,4),
   hodnota +15 % (p 0,6). Výklad: efektivita významne lepšia, pri objeme sa rozdiel nedá odlíšiť od náhody, čo
   neznamená „nezmenil sa“: interval konverzií je široký. Nezapisuj to ako „rovnako konverzií za polovičné náklady“.
   **Rozhodne zisk po reklame** (`bidding-strategy-selector-skill.md`, „Každé odporúčanie zmeny“): keď je hlavná metrika
   nepresvedčivá a poistka významne lepšia, spočítaj zisk aj pri spodnom okraji intervalu hodnoty:
   (hodnota testu pri spodnom okraji − hodnota kontroly) ÷ DPH × marža − (náklady testu − náklady kontroly). Bez marže
   povedz, pri akej marži vyjde nula. Napríklad: spodný okraj −20 % z hodnoty kontroly 5 000 je 4 000, teda −1 000 na
   hodnote, pri nákladoch nižších o 750. Test je lepší pri marži do zhruba 90 % (DPH 1,23), teda prakticky vždy. Google k zisku p-hodnotu
   nedáva, ide o vlastný prepočet z intervalu Googlu; uveď to. Pri lead gene počet dopytov na zisk neprevedieš: spodný
   okraj konverzií ukáž a o tom, či ho klient prijme, rozhodne používateľ.
5. **Týždne.** Koľko týždňov vyhralo ktoré rameno; náskok z jedného týždňa je slabší.
6. **Praktický dopad:** rozdiel × mesačný objem → konverzie, hodnota, náklady. Pri cieľovej marži zisk.

**Čo nerobiť oproti bežným A/B návodom:**
- **Pomer vzorky na zobrazeniach alebo klikoch pri biddingu.** Stratégia mení, do koľkých aukcií kampaň vstúpi, takže
  nerovnováha je výsledok, nie rozbité rozdelenie (pri tROAS a rozdelení 50 / 50 môže mať jedno rameno aj štvornásobok klikov druhého). Uveď ju ako
  zistenie: test mohol kampaň priškrtiť.
- **Vlastný z-test konverzie na klik pri biddingu.** Kliky sú samy ovplyvnené zmenou, takže pomer porovnáva iných ľudí.
- **Z-test na CPA alebo ROAS** z riadkov: tieto hodnoty dáva Google.

Vlastný výpočet má zmysel len pri experimente s variantom reklamy, ak Google polia nevráti a jednotka zmenou
ovplyvnená nie je (CTR na zobrazenia).

## Verdikt

Vetvy čítaj v tomto poradí a použi prvú, ktorá platí: **Neplatné → Ponechať pôvodné → Ponechať zmenu → Nepresvedčivé**.
„Nepresvedčivé“ je zvyšok: pri p ≥ 0,05 na hlavnej metrike vyhráva „Ponechať zmenu“, ak platí cesta cez poistku a zisk.

| Verdikt | Kedy |
|---|---|
| **Ponechať zmenu** | Dĺžka a objem splnené, poistky držia a buď hlavná metrika p < 0,05 správnym smerom, alebo poistka významne lepšia a zisk po reklame je lepší aj pri spodnom okraji intervalu hodnoty (krok 4) |
| **Ponechať pôvodné** | Hlavná metrika významne horšia alebo padla poistka |
| **Nepresvedčivé** | Žiadna vetva vyššie neplatí: p ≥ 0,05 bez cesty cez poistku a zisk, Google nepočítal alebo objem pod pravidlom. Uveď odhad, interval Googlu a čo by to rozhodlo (koľko konverzií na rameno by nameraný rozdiel potreboval podľa tabuľky zachytiteľného rozdielu v selektore; keď je to pri objeme kampane nedosiahnuteľné, napíš to a odporuč zmenu celej kampane s `change_impact.py` namiesto opakovania testu); pôvodné nastavenie ostáva, ak nie je dôvod mimo testu |
| **Neplatné** | Rameno nebežalo celé okno, zmena merania, zásah len v jednom ramene, koniec `GRADUATED` sa nedá určiť |

Ak výsledok z API nesedí s rozhraním Google Ads, povedz to a nerozhoduj, kým sa rozdiel nevysvetlí.

## Výstup

`clients/<klient>/reports/YYYY-MM-DD_<klient>_experiment-readout.md`:
1. Hlavička: experiment, účet, typ, okno a prečo, mena, rozdelenie.
2. Čo sa líšilo.
3. Tabuľka metrík: kontrola, test, odhad, interval Googlu, p (alebo „Google nepočítal“).
4. Kontroly a týždne.
5. Verdikt, dôvod, dopad za mesiac.
6. Návrh ďalšieho kroku.

Povýšenie alebo ukončenie experimentu a zmeny v kampaniach len navrhni a počkaj na schválenie (pravidlá CLAUDE.md).

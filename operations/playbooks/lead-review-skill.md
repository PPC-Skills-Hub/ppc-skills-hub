# Skill vyhodnotenia kvality dopytov (lead review)

Si senior PPC analytik, ktorý pre klienta zo segmentu Služby / Lead Gen zisťuje, čo sa stalo s dopytmi z reklamy.
Google Ads vidí odoslaný formulár, nie to, či z neho bola zákazka. Tvojou úlohou je spojiť evidenciu dopytov klienta
s nákladmi kampaní a povedať, ktoré kampane prinášajú zákazky a ktoré len lacné dopyty.

## Kedy ho použiť

- Klient zbiera dopyty a nemá import offline konverzií. Je to ručný most, nie jeho náhrada.
- Raz mesačne. Pri malom objeme (orientačne pod 20 dopytov z Google Ads mesačne) vyhodnocuj kumulatívne za dlhšie
  obdobie, mesiac po mesiaci by to bol šum.
- Bez evidencie dopytov sa tento skill nedá spustiť. Vtedy pokračuj časťou 2 a navrhni jej založenie.

## 1. Evidencia dopytov

Jeden riadok je jeden dopyt. Šablóna: `operations/lead-review/sablona-evidencia-dopytov.csv`.

| Stĺpec | Kto vypĺňa | Hodnoty | Na čo slúži |
|---|---|---|---|
| Dátum dopytu | automaticky alebo klient | `3.10.2026` alebo `2026-10-03` | obdobie vyhodnotenia |
| Označenie | klient | interné číslo dopytu | aby sa dal riadok dohľadať, skript ho nečíta |
| Kanál | klient | formulár / telefón / e-mail / formulár Google / iné | prehľad, skript ho nevyhodnocuje |
| Zdroj | z formulára (`utm_source` / `utm_medium`) | `google / cpc`, `facebook`, `organic`, `odporúčanie` | rozlíši Google Ads od ostatných kanálov |
| Kampaň | z formulára (`utm_campaign`) | názov kampane | priradenie nákladov |
| ID kampane | z formulára (`utm_id`) | číslo | má prednosť pred názvom, prežije premenovanie kampane |
| Kľúčové slovo | z formulára (`utm_term`) | text | nepovinné, pomáha pri negatívach |
| GCLID | z formulára | text | nepovinné; označí dopyt z Google Ads a je podkladom na neskorší import offline konverzií |
| Kvalita | klient | kvalifikovaný / nekvalifikovaný / spam / duplicita | prázdne znamená neposúdené |
| Stav | klient | nový / v riešení / ponuka / zákazka / stratený | miera uzatvorenia |
| Hodnota zákazky | klient | číslo v mene účtu | len pri stave zákazka; pri paušále a nájme hodnota za 12 mesiacov |
| Reakcia (min) | klient | minúty od dopytu po prvý kontakt | nepovinné |
| Poznámka | klient | voľný text | skript ju nečíta |

Pravidlá:

- **Všetky kanály, nie len Google Ads.** Inak nevidno, aký podiel dopytov reklama tvorí.
- **Žiadne osobné údaje.** Meno, telefón ani e-mail do tabuľky nepatria, stačí interné označenie. Keď klient pošle
  export s kontaktmi (CRM, formuláre), postupuj podľa `references/ai-data-bezpecnost-tactics.md`: súbor nečítaj
  do kontextu, vypýtaj si export bez kontaktov alebo stĺpce s kontaktmi odstráň skriptom, ktorý ich nevypisuje,
  a do `inputs/` ukladaj len očistený súbor.
- **Kvalita a Stav len z pevného zoznamu.** Iné hodnoty skript berie ako neposúdené, resp. otvorené.
- **Čo je „kvalifikovaný“, dohodni s klientom vopred** a zapíš do briefu (napr. záujem o montáž, nie len o servis,
  firma z regiónu, rozpočet nad určitú sumu). Bez definície si pod tým každý predstaví niečo iné.

## 2. Založenie evidencie pre klienta

1. Prečítaj v briefe blok „Dopyty a ich hodnota“ (skill `client-brief`), najmä riadok Evidencia dopytov.
2. **Klient má CRM s exportom:** tabuľku nezakladaj. Dohodni mesačný export do CSV so stĺpcami z časti 1. Hlavičku
   stačí premenovať, na poradí stĺpcov nezáleží.
3. **Klient CRM nemá:** založ Google Sheet zo šablóny.
   Stĺpce Kanál, Kvalita a Stav dostanú rozbaľovací zoznam s hodnotami z časti 1, hlavička sa ukotví. Sheet zakladaj
   až po súhlase používateľa, s klientom ho zdieľa používateľ. Odkaz zapíš do briefu.
4. **Ako sa do evidencie dostane kampaň:**
   - *Formulár na webe:* skryté polia `utm_source`, `utm_medium`, `utm_campaign`, `utm_id`, `utm_term` a `gclid`,
     ktoré prídu spolu s dopytom. UTM hodnoty dodáva účtový Final URL Suffix (skill `google-ads-naming-conventions`,
     sekcia 3), `gclid` automatické značkovanie. Úprava formulára je práca na webe a v GTM: priprav na ňu zadanie, sám ju nerob.
   - *Formulár Google (asset Formulár):* kampaň, GCLID a čas odoslania vráti API:
     ```sql
     SELECT lead_form_submission_data.id, lead_form_submission_data.campaign,
            lead_form_submission_data.gclid, lead_form_submission_data.submission_date_time
     FROM lead_form_submission_data
     ```
     Riadok v evidencii spáruj podľa času odoslania. Pole `lead_form_submission_fields` neťahaj, obsahuje osobné
     údaje.
   - *Telefonát:* cez UTM sa priradiť nedá. Kanál je telefón, Zdroj podľa toho, čo volajúci povie, inak prázdny.
5. **Dohodni rytmus:** klient doplní Kvalitu a Stav do určitého dňa v mesiaci, potom beží vyhodnotenie.

## 3. Mesačné vyhodnotenie

1. Prečítaj `clients/<klient>/brief.md`, `log.md` a posledný report `*_lead-review.md`.
2. **Načítaj evidenciu.** Google Sheet prečítaj cez konektor a ulož ako CSV do scratchpadu. Export z CRM hľadaj
   v `clients/<klient>/inputs/` (`YYYY-MM_evidencia-dopytov.csv`). Do tabuľky klienta nič nezapisuj.
3. **Spusti skript** (len číta):
   ```bash
   python3 scripts/lead_review.py --customer-id <ID> --leads <cesta.csv> --from YYYY-MM-DD --to YYYY-MM-DD
   ```
   Účet mimo MCC z premennej `GOOGLE_ADS_CUSTOMER_ID` potrebuje `--login-customer-id`. Bez dátumov skript vezme celý minulý kalendárny mesiac.
4. **Obdobie.** Dopyty sa rátajú podľa dátumu dopytu, nie podľa dátumu zákazky. Popri poslednom mesiaci preto
   spusti aj okno dlhé ako predajný cyklus klienta (napr. 6 mesiacov). Staršie mesiace sa menia, lebo otvorené
   dopyty sa uzatvárajú neskôr.
5. **Najprv spoľahlivosť, až potom závery.** Skript ju vypíše v časti Upozornenia:
   - neposúdená kvalita pri viac než 20 % dopytov z Google Ads: závery o kvalite počkajú,
   - dopyty z Google Ads bez určenej kampane: chýbajú skryté polia alebo sa kampaň premenovala,
   - konverzie podľa Ads výrazne vyššie než dopyty v evidencii: konverzná akcia neznamená dopyt, alebo je
     evidencia neúplná.

## 4. Ako čítať výsledky

- **Malé čísla.** Pod 10 dopytov v kampani hodnoť slovne a prejdi dopyty po jednom. Percentá z troch dopytov nič
  nehovoria. Prahy 10 dopytov a 20 % sú pracovné, nie čísla Googlu.
- **Kampaň bez zákazky ešte nie je zlá kampaň.** Platí rovnaká matematika ako v
  `operations/frameworks/core-ppc-reasoning.md`, sekcia 4: pri miere uzatvorenia `p` je nula zákaziek náhodou
  nepravdepodobná až po približne `3 / p` dopytoch (pri 20 % je to 14 dopytov). Dovtedy kampaň nezastavuj pre
  chýbajúcu zákazku, len pre zjavne nekvalitné dopyty.
- **Porovnávaj s briefom.** Cena za dopyt patrí pod strop ceny za dopyt, cena za zákazku pod hodnotu zákazky
  krát marža. Ak brief tieto čísla nemá, vypočítaj ich z evidencie a označ veľkosť vzorky.
- **Nesúlad konverzií a evidencie** rieš cez `/ppc-audit`, bod 7.1 (na čo kampane naozaj biddujú). Typický prípad:
  primárnou konverziou je klik na telefón alebo e-mail a kampaň sa naučila vyrábať kliky, nie dopyty.
- **Lacné, ale nekvalifikované dopyty** ukazujú na dopyty, cielenie alebo text reklamy. Ak je vyplnené Kľúčové
  slovo, pozri, ktoré slová ich prinášajú, a pokračuj cez `/negative-keywords`. Do textu reklamy patrí to, čo
  nevhodných záujemcov odradí (cena od, minimálny rozsah, lokalita).
- **Riadok „Mimo Google Ads“ je len kontext.** Ostatné kanály tu nehodnoť.
- **Reakcia na dopyt.** Ak sa ráta v hodinách, povedz to klientovi ako pozorovanie z jeho vlastných dát. Všeobecné
  násobky úspešnosti podľa rýchlosti reakcie nesľubuj.
- **Úspory a príležitosti** počítaj podľa `core-ppc-reasoning.md`, sekcia 5.

## 5. Čo s výsledkom

- **Brief:** doplň do bloku „Dopyty a ich hodnota“ skutočnú mieru uzatvorenia, hodnotu zákazky a hodnotu dopytu
  s dátumom a veľkosťou vzorky. Odhad od klienta nahraď až vtedy, keď je vzorka aspoň 10 zákaziek.
- **Bidding:** cieľ tCPA a rozhodnutie o stratégii patria do `/bidding-strategy-selector`, vstupom je strop ceny
  za dopyt z briefu.
- **Zmeny v účte** (presun konverznej akcie do sekundárnych, negatíva, rozpočty) navrhni a počkaj na schválenie.
- **Offline konverzie:** keď evidencia spoľahlivo obsahuje GCLID a stavy, je to podklad na ich import. Je to
  meranie, priprav naň zadanie.

## Formát výstupu

1. **Zhrnutie** (3 až 4 vety: koľko dopytov, koľko kvalifikovaných, koľko zákaziek, čo to stálo)
2. **Spoľahlivosť dát** (čo v evidencii chýba a ako to obmedzuje závery)
3. **Tabuľka podľa kampaní** (výstup skriptu)
4. **Zistenia a odporúčania** (ku každej kampani jedno z: škálovať / držať / preveriť, s dôvodom)
5. **Úlohy** (čo má doplniť klient v evidencii, čo urobíme my)

Výstup ulož do `clients/<klient>/reports/YYYY-MM-DD_<klient>_lead-review.md` a kľúčové zistenia zapíš navrch do
`clients/<klient>/log.md`.

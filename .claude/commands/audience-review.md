---
description: Publiká a demografia — pozorovanie vs. cielenie, remarketingové zoznamy, Customer Match, vek a pohlavie s testom oproti kampani
---

Ak $ARGUMENTS nie je prázdne, použi ho ako klienta (kľúč z `operations/daily-check-config.json`) alebo ID účtu;
inak sa opýtaj.

**Účty mimo konfigurácie:** klienta mimo sledovaných účtov hľadaj v `clients/<klient>/brief.md` (ID a MCC) alebo
pod MCC z premennej prostredia `GOOGLE_ADS_CUSTOMER_ID` a spusti skript s `--customer-id <ID> --login-customer-id <MCC>`.

Keď poznáš účet:
1. Prečítaj `clients/<klient>/brief.md`: čo klient predáva (policy brána: citlivá kategória → `--policy sensitive`,
   bývanie, zamestnanie či úvery v USA/Kanade → `--policy housing`), cieľová cena za konverziu (`--goal-cpa`),
   nákupný cyklus a zámerné vylúčenia. Prečítaj vrch `clients/<klient>/log.md` (Customer Match, zmeny publík).
2. Spusti `python3 scripts/audience_review.py --client <klient>` (pred behom na macOS `source ~/.zshrc`, na Windows netreba; okno 90 dní).
   Skript číta všetko z API a v účte nič nemení.
3. Prečítaj `operations/frameworks/core-ppc-reasoning.md` a `operations/playbooks/audience-review-skill.md`
   a výstup vylož podľa playbooku. Pri publikách v Searchi aj `.claude/skills/google-ads-search-campaigns/SKILL.md`,
   sekcia o publikách. Drahé a silné segmenty sú na sledovanie, nie dôkaz; povedz, koľko by ich vyšlo náhodou.
4. Vylúčenie vekovej skupiny alebo pohlavia a pridanie zoznamu do pozorovania navrhni s číslami zo skriptu,
   zapisuj až po schválení cez `scripts/ads_write.py`. Prázdny remarketingový zoznam s podozrením na tag
   (Google tag, GA4) je zadanie na opravu merania, nie oprava tu. Nahratie Customer Match robí klient alebo
   používateľ.

Výstup ulož do `clients/<klient>/reports/YYYY-MM-DD_<klient>_audience-review.md` (priečinok vytvor, ak neexistuje).
Nakoniec stručne zapíš kľúčové zistenia navrch do `clients/<klient>/log.md` s odkazom na report.

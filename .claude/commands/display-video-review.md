---
description: Display, YouTube a Demand Gen — umiestnenia na vylúčenie, vylúčenia, reklamy, publiká, miera zhliadnutia a kanály
---

Ak $ARGUMENTS nie je prázdne, použi ho ako klienta (kľúč z `operations/daily-check-config.json`) alebo ID účtu;
inak sa opýtaj.

**Účty mimo konfigurácie:** klienta mimo sledovaných účtov hľadaj v `clients/<klient>/brief.md` (ID a MCC) alebo
pod MCC z premennej prostredia `GOOGLE_ADS_CUSTOMER_ID` a spusti skript s `--customer-id <ID> --login-customer-id <MCC>`.

Keď poznáš účet:
1. Prečítaj `clients/<klient>/brief.md` (cieľ kampaní: konverzie alebo dosah, cieľová cena za konverziu, brand
   safety) a vrch `clients/<klient>/log.md` (vylúčenia, zmeny kanálov, rozbeh nových kampaní).
2. Spusti `python3 scripts/display_video_review.py --client <klient>` (pred behom na macOS `source ~/.zshrc`, na Windows netreba; cieľ z briefu
   `--goal-cpa` alebo `--goal-roas`, kampane na kliky pri nejasnom cieli `--goal conv|awareness`). Skript číta všetko
   z API a v účte nič nemení. Bez Display, Video a Demand Gen v okne skončí jednou vetou; pri staršej kampani
   skús `--days 90`.
3. Prečítaj `operations/frameworks/core-ppc-reasoning.md` a `operations/playbooks/display-video-review-skill.md`
   a výstup vylož podľa playbooku. Pri video kampaniach aj `references/video-tactics.md`, pri Demand Gen
   `references/demand-gen-tactics.md`, pri Displayi `references/gdn-tactics.md` (možnosti, nie pravidlá).
4. Zoznam vylúčení, pozastavenie slabých reklám a vypnutie obsahovej siete v Searchi navrhni s číslami zo skriptu.
   Zapisuj až po schválení cez `scripts/ads_write.py`; kanály skupín Demand Gen cez `scripts/ads_ops.py dg-kanaly`
   (náhľad, potom `--apply`). Partneri videa a priorita kanálov sa menia v rozhraní.

Výstup ulož do `clients/<klient>/reports/YYYY-MM-DD_<klient>_display-video-review.md` (priečinok vytvor, ak
neexistuje). Nakoniec stručne zapíš kľúčové zistenia navrch do `clients/<klient>/log.md` s odkazom na report.

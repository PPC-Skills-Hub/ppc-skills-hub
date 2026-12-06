---
description: Štatistiky aukcií (Auction Insights) – kto je s nami v aukcii, kto pribudol a kto zosilnel; z exportov z rozhrania (API ich nemá), s históriou a porovnaním období
---

Štatistiky aukcií pre klienta $ARGUMENTS.

1. **Identifikuj klienta.** Ak $ARGUMENTS je prázdne, opýtaj sa. Prečítaj `clients/<klient>/brief.md` (konkurenti
   podľa klienta, trvalé pravidlá) a vrch `clients/<klient>/log.md` (naše zmeny v okne, minulé zistenia).
2. **Export.** `python3 scripts/auction_insights.py --client <klient>` (API nevolá). Keď klient export nemá alebo
   je starší ako 45 dní, požiadaj používateľa o nový podľa `operations/playbooks/auction-insights-skill.md`, časť „Ako
   exportovať“ (Search a Shopping zvlášť, 30 dní, bez segmentácie, do `clients/<klient>/inputs/`). Bez exportu
   o konkrétnych konkurentoch nič netvrď.
3. **Naša strana aukcie:** `python3 scripts/budget_advisor.py --client <klient>` (strata na rozpočte a na hodnotení;
   pred behom na macOS `source ~/.zshrc`, na Windows netreba). Pri strate na rozpočte nad 20 % je obraz aukcií neúplný, povedz to.
4. **Výklad:** prečítaj `operations/frameworks/core-ppc-reasoning.md` a `operations/playbooks/auction-insights-skill.md`
   a výstup vylož podľa playbooku (kto je konkurent, aký je silný, čo sa zmenilo, čo z toho plynie).
5. **Výstup** do `clients/<klient>/reports/YYYY-MM-DD_<klient>_auction-insights.md`: hore krátky výklad, pod ním
   výstup skriptu.
6. **Log a termín:** hlavné zistenie navrch do `clients/<klient>/log.md`, termín ďalšieho exportu cez
   `scripts/terminy.py add`. Históriu `operations/auction-insights/<klient>.csv` commitni s prácou.

Len čítanie. Ponuky, ciele ani rozpočty nemeníme; navrhni a počkaj na schválenie (pravidlá CLAUDE.md).

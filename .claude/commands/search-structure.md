---
description: Štruktúra dopytu vo vyhľadávaní – náklady a konverzie podľa zdroja (presná, frázová a voľná zhoda, AI Max, Shopping, PMax), koncentrácia dopytov a prekryv Search × Shopping × PMax
---

Štruktúra dopytu pre klienta $ARGUMENTS.

1. **Identifikuj klienta.** Ak $ARGUMENTS je prázdne, opýtaj sa. Prečítaj `clients/<klient>/brief.md` (sortiment,
   cieľ, trvalé pravidlá, štruktúra kampaní) a vrch `clients/<klient>/log.md` (zmeny štruktúry a merania v okne).
2. **Značka:** skript ju berie z `operations/keyword-monitor-config.json` (pole `brand`). Ak tam klient nie je,
   zadaj ju cez `--brand "<časti značky>"`; bez značky sú porovnania skreslené.
3. **Beh:** `python3 scripts/search_structure.py --client <klient>` (pred behom na macOS `source ~/.zshrc`, na Windows netreba). Účet mimo
   `operations/daily-check-config.json`: `--customer-id <ID> [--login-customer-id <MCC>] --brand "…"`.
   Pri malom účte alebo sezónnom sortimente pridaj `--days 180`.
4. **Výklad:** prečítaj `operations/frameworks/core-ppc-reasoning.md` a
   `operations/playbooks/search-structure-skill.md` a výstup vylož podľa playbooku. Kandidátov na kľúčové slová
   over cez `scripts/ngram_search_terms.py` a `scripts/negative_conflicts.py --new-keywords <súbor>` (neblokuje
   ich negatívum, ktoré už v účte je?). Režim `--candidates` je opačný smer: preveruje navrhované negatíva.
5. **Výstup** do `clients/<klient>/reports/YYYY-MM-DD_<klient>_search-structure.md`: hore krátky výklad
   (čo z toho plynie pre účet), pod ním výstup skriptu.
6. **Log:** hlavné zistenia navrch do `clients/<klient>/log.md`.

Porovnanie všetkých sledovaných účtov v jednej tabuľke: `python3 scripts/search_structure.py --all`.

Len čítanie. Kľúčové slová, negatíva ani štruktúru kampaní nemeníme; navrhni a počkaj na schválenie (pravidlá CLAUDE.md).

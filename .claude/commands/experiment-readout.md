---
description: Vyhodnotenie experimentu Google Ads – čo sa líšilo, významnosť priamo od Googlu, objem a efektivita, kontroly a verdikt, či zmenu ponechať
---

Vyhodnotenie experimentu Google Ads pre klienta $ARGUMENTS (klient, voliteľne ID experimentu).

1. **Identifikuj klienta.** Ak $ARGUMENTS je prázdne, opýtaj sa. Prečítaj `clients/<klient>/brief.md` a vrch
   `clients/<klient>/log.md` (čo a prečo sa testovalo, pravidlo vopred, zmeny počas testu).
2. Prečítaj `operations/frameworks/core-ppc-reasoning.md` a `operations/playbooks/experiment-readout-skill.md`.
3. **Nájdi experiment** dopytom z playbooku. Bez ID vypíš experimenty s dátumami a nechaj používateľa vybrať, ak ich
   prichádza do úvahy viac.
4. **Vyhodnoť** podľa playbooku: rozdiely ramien, okno, kontroly, hlavná metrika, objem spolu s efektivitou, týždne,
   praktický dopad a verdikt.
5. **Výstup** do `clients/<klient>/reports/YYYY-MM-DD_<klient>_experiment-readout.md`, hlavné zistenia navrch do
   `clients/<klient>/log.md`.

Len čítanie. Povýšenie alebo ukončenie experimentu a zmeny v kampaniach navrhni a počkaj na schválenie (pravidlá
CLAUDE.md).

---
description: Vyhodnotenie nadpisov a popisov RSA – čo Google zobrazuje, čo sa líši od zvyšku reklamy, skupiny posolstva, piny a zadanie pre nové texty
---

Vyhodnotenie textov RSA pre klienta $ARGUMENTS.

1. **Identifikuj klienta.** Ak $ARGUMENTS je prázdne, opýtaj sa. Prečítaj `clients/<klient>/brief.md` (USP, čo sa
   v textoch nesmie, zámerné piny) a vrch `clients/<klient>/log.md` (kedy sa texty naposledy menili).
2. **Skupiny posolstva:** `python3 scripts/rsa_review.py tags --client <klient>` (pred behom na macOS `source ~/.zshrc`, na Windows netreba).
   Nadpisy, ktoré vypíše, zaraď podľa `operations/playbooks/rsa-review-skill.md` a doplň do
   `operations/rsa-review/<klient>.csv` (stĺpce `text,skupina`; súbor založ, ak chýba). Existujúce zaradenie meň
   len s dôvodom a zmenu uveď v reporte.
3. **Report:** `python3 scripts/rsa_review.py report --client <klient>`. Účet mimo
   `operations/daily-check-config.json`: `--customer-id <ID> [--login-customer-id <MCC>] --brand "…"
   --tags-file <cesta>`. Pri malom účte pridaj `--days 180`, pri viacerých reklamách `--ads 8`.
4. **Výklad:** prečítaj `operations/frameworks/core-ppc-reasoning.md` a
   `operations/playbooks/rsa-review-skill.md` a výstup vylož podľa playbooku.
5. **Výstup** do `clients/<klient>/reports/YYYY-MM-DD_<klient>_rsa-review.md`: hore výklad a zadanie pre nové
   texty, pod ním výstup skriptu.
6. **Log:** hlavné zistenia navrch do `clients/<klient>/log.md`.

Nové texty podľa zadania píš cez `/ad-copy` (skill `google-ads-rsa-copywriting`).

Len čítanie. Texty v účte nemeníme; navrhni a počkaj na schválenie (pravidlá CLAUDE.md).

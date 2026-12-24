---
description: (VO VÝVOJI) AI Max for Search – stav, či zapnúť a v akej podobe, zdroj dopytu, dopyty, partneri, kombinácie a vyhodnotenie
---

AI Max pre klienta $ARGUMENTS (klient alebo ID účtu, voliteľne otázka).

1. **Identifikuj klienta.** Ak $ARGUMENTS je prázdne, opýtaj sa. Prečítaj `clients/<klient>/brief.md`, ak existuje, a vrch
   `clients/<klient>/log.md`. Nový účet bez priečinka nie je prekážka, spusti to cez `--customer-id` a povedz, čo z briefu chýba.
2. Prečítaj `operations/frameworks/core-ppc-reasoning.md`, `operations/playbooks/ai-max-skill.md` a v
   `references/search-tactics.md` sekciu o AI Max.
3. **Spusti** `python3 scripts/ai_max_review.py --client <klient>`, účet mimo konfigurácie
   `--customer-id <ID> --login-customer-id <MCC> --brand "…"`. Konkurentov z briefu pridaj cez `--competitors`, cieľ účtu z briefu cez `--goal-roas` (v %) alebo `--goal-cpa`.
4. **Vylož** podľa playbooku: kampane so zapnutým AI Max vyhodnoť, ostatným povedz, či ho zvažovať. Pri e-shope aj lead gene
   použi ich metriku, vo výstupe povedz, že nástroj je vo vývoji.
5. **Výstup** do `clients/<klient>/reports/YYYY-MM-DD_<klient>_ai-max.md`, hlavné zistenia navrch do `clients/<klient>/log.md`.

Len čítanie. Zapnutie, vypnutie a zmeny nastavení navrhni a počkaj na schválenie (pravidlá CLAUDE.md). Schválenú zmenu zapíš
operáciou `scripts/ads_ops.py ai-max` (po častiach, playbook krok 2), zoznam stránok `ads_ops.py page-feed`; najprv náhľad.

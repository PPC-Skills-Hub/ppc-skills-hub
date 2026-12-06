---
description: A/B test titulkov a obrázkov produktov v Shoppingu a PMax – rozdelenie produktov, citlivosť testu (A/A), spustenie a vyhodnotenie s intervalom
---

A/B test titulkov (alebo obrázkov) produktov pre klienta $ARGUMENTS.

1. **Identifikuj klienta a krok.** Ak $ARGUMENTS je prázdne, opýtaj sa. Prečítaj `clients/<klient>/brief.md`
   (feed nástroj, kto mení feed, sezóna) a vrch `clients/<klient>/log.md` (zmeny merania a kampaní, bežiaci test).
   Bežiace a ukončené testy klienta sú v `operations/shopping-ab-test/<klient>/` (pole `start` v JSON).
2. Prečítaj `operations/frameworks/core-ppc-reasoning.md` a `operations/playbooks/shopping-ab-test-skill.md`.
3. **Nový test:** hypotéza a vzorec titulku (playbook, Postup testu, bod 1). Potom náhľad
   `python3 scripts/shopping_ab_test.py split --client <klient> --test <názov>` (pred behom na macOS `source ~/.zshrc`, na Windows netreba).
   Ak A/A tabuľka test nedovolí, povedz to a skonči. Inak po súhlase používateľa `split … --length <dni> --save`
   a priprav nové titulky do šablóny (skill `google-ads-standard-shopping-campaigns`, sekcia „Product Titles“).
4. **Spustenie:** keď Merchant Center spracuje doplnkový feed, `start --client <klient> --test <názov> --date …`
   a záznam do logu (hypotéza, dátum, dĺžka, zachytiteľný rozdiel).
5. **Vyhodnotenie:** `evaluate --client <klient> --test <názov>` po plánovanom konci (pri oneskorených konverziách
   o týždeň neskôr s `--end <plánovaný koniec>`). Vylož podľa playbooku a navrhni rozhodnutie.
6. **Výstup** do `clients/<klient>/reports/YYYY-MM-DD_<klient>_shopping-ab-test.md` (štruktúra v playbooku), hlavné
   zistenia navrch do `clients/<klient>/log.md`. Návrh testu (`operations/shopping-ab-test/`) commitni.

Skript účet len číta. Feed, doplnkový zdroj v Merchant Center ani kampane nemeníme; zmeny navrhni a počkaj na
schválenie (pravidlá CLAUDE.md). Doplnkový feed patrí do Google Sheetu.

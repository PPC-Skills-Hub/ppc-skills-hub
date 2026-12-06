---
description: Mesačný monitor kľúčových slov – trend a sezóna tém z Keyword Plannera, nové a zmiznuté slová, skoky ceny za klik, čo sa hľadá a nie je v účte
---

Monitor kľúčových slov pre klienta $ARGUMENTS.

1. **Identifikuj klienta.** Ak $ARGUMENTS je prázdne, opýtaj sa. Prečítaj `clients/<klient>/brief.md` (sortiment,
   čo inzerujeme a čo nie, konkurenti) a vrch `clients/<klient>/log.md`.
2. **Konfigurácia:** klient musí byť v `operations/keyword-monitor-config.json` (krajina, jazyk, web, značka).
   Ak chýba, pridaj ho; ID účtu sa berie z `operations/daily-check-config.json`.
3. **Snapshot:** mesačný snapshot robí launchd sám. Ak tento mesiac chýba alebo klient pribudol:
   `python3 scripts/keyword_monitor.py snapshot --client <klient>`.
4. **Témy:** ak klient témy nemá, alebo report hlási viac než 15 % nezaradenej hľadanosti, nastav ich podľa
   playbooku (podklad: `python3 scripts/keyword_monitor.py themes --client <klient>`). Existujúce témy meň
   len s dôvodom a zmenu uveď v reporte (staršie reporty ostanú v pôvodnom členení).
5. **Report:** `python3 scripts/keyword_monitor.py report --client <klient> --out <scratchpad>/kwm.md`
   (automatický mesačný report v `clients/<klient>/reports/keyword-monitor/` je to isté bez výkladu; nový beh
   vezme aktuálne témy).
   Prečítaj `operations/frameworks/core-ppc-reasoning.md` a `operations/playbooks/keyword-monitor-skill.md`
   a výstup vylož podľa playbooku.
6. **Trh oproti účtu:** pri prvom reporte klienta, raz za štvrťrok a vždy, keď report naznačí dieru v pokrytí:
   `python3 scripts/keyword_monitor.py gap --client <klient> --out <scratchpad>/gap.md`. Číta účet naživo
   (kľúčové slová a dopyty za 90 dní) a ukáže, čo z hľadaného účet obsluhuje presným slovom, frázou, len dopytom,
   len Shoppingom, alebo vôbec. Čítanie: playbook, časť „Ako čítať gap“.
7. **Výstup** do `clients/<klient>/reports/YYYY-MM-DD_<klient>_keyword-monitor.md`: hore krátky výklad
   (čo z toho plynie pre účet), pod ním výstup skriptu (a výstup `gap`, ak bežal). Hneď po uložení
   `python3 scripts/keyword_monitor.py link --client <klient>` (pri výklade minulého mesiaca `--month YYYY-MM`):
   automatický report mesiaca dostane odkaz na výklad a výklad odkaz späť. Automatika report píše raz mesačne
   pri snapshote, výklad sama neprepojí.
8. **Log:** hlavné zistenia navrch do `clients/<klient>/log.md`.

Len čítanie. Nové kľúčové slová, rozpočty ani kampane nemeníme; navrhni a počkaj na schválenie (pravidlá CLAUDE.md).

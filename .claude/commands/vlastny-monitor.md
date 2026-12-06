---
description: Vlastný monitor dennej kontroly zadaný vetou – preklad na záznam, skúšobný beh nad účtami so spätným testom, zapnutie po súhlase
---

Vlastný monitor: $ARGUMENTS

Monitor je záznam v `operations/custom-monitors.json`, ktorý denná kontrola (`scripts/daily_check.py`, 9:00) vyhodnotí
pri každom účte a nález dá do reportu ako `MONITOR <id>`. Formát a metriky sú v hlavičke `scripts/custom_monitors.py`.
Monitor len číta Google Ads; GA4 a Merchant Center v1 nepozná (povedz to, ak o ne ide).

1. **Zadanie.** Ak $ARGUMENTS je prázdne, opýtaj sa, čo má monitor strážiť. Zmena alebo vypnutie existujúceho
   monitora: `python3 scripts/custom_monitors.py list` a pokračuj krokom 4 s upraveným záznamom.
2. **Už to máme?** Porovnaj so vstavanými typmi nálezov v hlavičke `scripts/daily_check.py` (`ZERO_SPEND`,
   `SPEND_NO_CONV`, `CONV_DROP`, `LOW_UTIL`, `BUDGET_LIMITED`, `FEED_DROP`…). Ak vstavaná kontrola zadanie pokrýva,
   povedz to a navrhni prípadne len iný prah v `operations/daily-check-config.json`. Monitor nezakladaj nadvakrát.
3. **Preklad na záznam.** Z vety urč zdroj (`resource`), riadky (`dimensions`), okno, podmienky, závažnosť a účty.
   Pýtaj sa len na to, čo z vety a zvyklostí nevyplýva (napr. prah bez čísla). Predvolené, ak veta nehovorí inak:
   - účty `"*"`; „e-shopy“ = `only_metric: "value"`, „lead gen“ = `"conv"`;
   - bežiace kampane: `where: ["campaign.status = 'ENABLED'"]` (experimenty vylúči skript sám);
   - závažnosť STREDNÉ. KRITICKÉ pošle e-mail, preto len na výslovnú žiadosť alebo pri výpadku, ktorý stojí peniaze
     každý deň. VYSOKÉ = macOS notifikácia;
   - pri konverziách okno aspoň 7 dní (posledné dni konverzie dobiehajú), pri útrate a klikoch stačí 1 deň;
   - výpadok (pokles na nulu) = `compare_previous: true` a pokles (`cost_change_pct <= -90`). Riadok bez zobrazení
     v celom období API nevráti, preto samotné `clicks == 0` úplný výpadok nezachytí (skúšobný beh na to upozorní);
   - peňažné prahy sú v EUR, pre CZK a HUF ich skript prepočíta;
   - `advice`: čo konkrétne overiť pri náleze (jedna veta, podľa našich playbookov);
   - `sentence` = pôvodná veta, `author` = používateľ, `created` = dnešok, `enabled: false`.
   Záznam pridaj do `operations/custom-monitors.json` a spusti `python3 scripts/custom_monitors.py validate`.
4. **Skúšobný beh:** `python3 scripts/custom_monitors.py test <id> --backtest 30` (pred spustením na macOS `source ~/.zshrc`, na Windows netreba).
   Nič nezapisuje. Používateľovi ukáž: koľko nálezov by bolo včera, v koľkých z 30 dní by sa ozval a pri ktorých kampaniach
   či riadkoch. Ozve sa skoro každý deň pri tom istom riadku → je to stav, nie udalosť: navrhni prísnejší prah, dlhšie
   okno alebo iný typ podmienky (`compare_previous`). Neozval sa ani raz → povedz, či je to dobrá správa (účty sú
   v poriadku), alebo prah mimo našich objemov, a ukáž, pri akom prahu by sa ozval.
5. **Zapnutie až po súhlase používateľa:** `enabled: true`, znova `validate`, potom kontrolný beh dennej kontroly
   `python3 scripts/daily_check.py --client <klient> --no-notify --no-email --quiet` (ide do `manual/`) a pozri
   riadok `MONITOR <id>` v reporte. Monitor sa nemaže, vypína sa (`enabled: false`), aby ostal záznam.
6. **Záznam:** commit `operations/custom-monitors.json` s vetou, čo monitor stráži. Ak sa týka jedného klienta, riadok
   do jeho `clients/<klient>/log.md`.

Len čítanie účtov. Monitor nič nemení; čo z nálezu plynie, navrhni a počkaj na schválenie (pravidlá CLAUDE.md).

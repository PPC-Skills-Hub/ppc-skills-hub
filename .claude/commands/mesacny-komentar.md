---
description: Komentár k mesačnému reportu klienta za Google Ads (výsledok oproti cieľu, prečo, čo sme urobili, ďalšie kroky); voliteľne štvrťročné hodnotenie
---

Komentár k mesačnému reportu za Google Ads pre klienta $ARGUMENTS (voliteľne mesiac `YYYY-MM` a `štvrťrok`).

1. **Identifikuj klienta a mesiac.** Ak $ARGUMENTS je prázdne, opýtaj sa. Bez mesiaca ber posledný celý mesiac.
   Prečítaj `clients/<klient>/brief.md` a vrch `clients/<klient>/log.md` (čo sme v mesiaci robili, zmeny merania).
2. **Rozpočet a cieľ:** mesačný rozpočet Google Ads ber z `clients/<klient>/brief.md` (sekcia `Budget`), ciele
   z briefu a predošlý komentár z `clients/<klient>/reports/`. Ak rozpočet alebo cieľ v briefe chýba, opýtaj sa.
3. **Čísla:** `python3 scripts/monthly_report.py --client <klient> --month YYYY-MM > <dočasný súbor>` s `--monthly-budget`
   a `--goal-roas` / `--goal-cpa` / `--goal-conv`, ak ich poznáš (pred behom na macOS `source ~/.zshrc`, na Windows netreba). Štvrťrok:
   `--quarter`. K zmenám v mesiaci `python3 scripts/change_impact.py --client <klient>`, k ďalším krokom
   `python3 scripts/budget_advisor.py --client <klient>`.
4. **Výklad a text:** prečítaj `operations/frameworks/core-ppc-reasoning.md` a
   `operations/playbooks/mesacny-komentar-skill.md` a napíš komentár podľa playbooku.
5. **Výstup:** `clients/<klient>/reports/YYYY-MM-DD_<klient>_mesacny-komentar.md` (štvrťrok:
   `YYYY-MM-DD_<klient>_stvrtrocne-hodnotenie.md`).
   Existujúci súbor (napr. s časťou za iný kanál) len doplň o sekciu Google Ads.
6. **Log:** jedným riadkom navrch `clients/<klient>/log.md`, že komentár za mesiac je pripravený a čo v ňom
   ostalo na overenie.

7. **Stránka pre klienta** (keď o ňu používateľ požiada alebo ju klient už dostáva): `python3 scripts/report_page.py
   --client <klient> --month YYYY-MM --comment <súbor komentára> --numbers clients/<klient>/brief.md`, postup v playbooku,
   „Stránka reportu pre klienta“. Je to lokálny súbor; nič nezverejňuj bez výslovného pokynu.

Pred odovzdaním skontroluj text podľa pravidiel klientskych reportov (bez nástrojov, bez mien, pozitívny tón bez
zamlčania) a skriptom `scripts/client_text_check.py` (playbook, „Kontrola pred odovzdaním“): čísla oproti výstupu
`monthly_report.py` a reportu, slová podľa pravidiel. Opravuj do 0 FAIL. Len čítanie: v účte nič nemeň.

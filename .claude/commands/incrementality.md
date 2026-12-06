---
description: (VO VÝVOJI) Inkrementalita kampaní bez vypínania – potrebný IF a scenáre, prirodzené experimenty, brand v Search Console
---

Inkrementalita kampaní pre klienta $ARGUMENTS. **Nástroj je vo vývoji** (odhad bez testu, fáza 2). Výsledok je
podklad pre používateľa, nie pre klienta; na začiatku odpovede to povedz jednou vetou.

1. **Identifikuj klienta.** Ak $ARGUMENTS je prázdne, opýtaj sa. Prečítaj `clients/<klient>/brief.md` (marža, cieľ,
   meranie) a `clients/<klient>/log.md` za celý posledný rok (zmeny webu, merania, akcie, výpadky – potrebné na
   výklad epizód). Klient musí mať `ga4_property` v `operations/daily-check-config.json`.
2. Prečítaj `operations/playbooks/incrementality-skill.md` (stav vývoja, ako čítať výstup, otvorené otázky).
3. **Odhad:** `python3 scripts/incrementality.py estimate --client <klient> --save` (pred behom na macOS `source ~/.zshrc`, na Windows netreba).
   Ak log hlási zmenu merania v posledných 56 dňoch, pridaj `--share-from <deň po zmene>`.
4. **Výklad** podľa playbooku: potrebný IF pri každej kampani (najmä brand a remarketing) a čo z neho plynie bez
   ohľadu na scenár; scenár len ako porovnanie. Epizódy porovnaj s logom a archívom zmien; po overení navrhni stav
   epizódy (`episodes` v `operations/incrementality-config.json`) a zapíš ho, keď ho používateľ potvrdí. Brand oproti
   organike ako dve čísla. Povedz, čo z toho je robustné a čo len indícia.
5. Plný test s vypnutím kampaní (`plan`) spusti len na výslovnú požiadavku.
6. Výstup ostáva v `operations/incrementality/<klient>/`. Do logu klienta zapíš len zistenie, ktoré mení pohľad
   na účet. Čo nesedelo, uveď v zhrnutí pre používateľa.

Skript účet len číta. Vypínanie kampaní kvôli meraniu je zmena v účte: len návrh na schválenie používateľom a klientom.

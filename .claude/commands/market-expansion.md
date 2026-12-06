---
description: Expanzia e-shopu na nové trhy – rebríček krajín podľa dopytu, CPC, cien konkurencie a simulovaného ROAS so spätným testom na existujúcich trhoch (SERP platené len po potvrdení)
---

Analýza expanzie pre klienta / projekt $ARGUMENTS.

1. **Úvod pre používateľa (vždy, pred akýmkoľvek behom).** Prečítaj `operations/playbooks/market-expansion-skill.md`,
   `clients/<klient>/brief.md`, vrch `log.md` a `operations/frameworks/core-ppc-reasoning.md` (sekcie 3 a 5:
   simulovaný ROAS a dopyt nového trhu sú modelovaná príležitosť, uvádzaj ich s predpokladom, nie ako sľub). Potom používateľovi stručne (5–8 riadkov) povedz:
   - čo analýza zistí (rebríček krajín, simulovaný ROAS a potrebné CR, podklad pre vstup) a čo nie (logistiku bez
     cenníka, právo a dane, či klient vie tovar doručiť),
   - priebeh: kategórie z feedu → preklady (robí Claude) → Keyword Planner → kalibrácia na trhoch klienta → ceny
     konkurencie (platené, po súhlase) → skóre a report,
   - čo treba od neho alebo od klienta (tabuľka *Požiadavky* v playbooku, krok 0).
2. **Kontrola predpokladov (zadarmo):** `python3 scripts/market_expansion.py check --project <projekt> --client <klient>
   --markets <domáci>,<trhy klienta>,<kandidáti>` (pred behom na macOS `source ~/.zshrc`, na Windows netreba). Výsledok ukáž ako tabuľku stavu
   s odhadom času a ceny. **Opýtaj sa len na to, čo chýba alebo čo nevieš z briefu a konfigurácie** —
   najmä kandidátske krajiny (kam vie klient doručiť), cieľ ROAS ak nie je v briefe, cenník dopravy (voliteľné,
   bez neho neutrálne). Kritické veci (❌: chýba účet domáceho trhu alebo feed s `product_type`) treba vyriešiť
   pred pokračovaním; voliteľné (⚠️) len poznač.
3. **Seedy** (zadarmo) → **dopyty a preklady** do `seeds.csv` podľa playbooku (krok 2).
4. **Keyword Planner** (zadarmo, pri viac ako ~200 volaniach na pozadí) → posúď `kw_review_<CC>.csv`, zachránené
   slová do `keep.csv`.
5. **Kalibrácia** (zadarmo).
6. **Ceny a SERP — platené:** priprav `products.csv`, vypíš plán s cenou a **spusti až po súhlase** (`--confirm-paid`).
   Bez prístupov k DataForSEO pokračuj bez cien a povedz to.
7. **Krajiny:** `countries.csv` — logistika len od klienta (inak prázdne), verejné údaje so zdrojom.
8. **Skóre a report** podľa playbooku → `clients/<klient>/reports/YYYY-MM-DD_<klient>_market-expansion.md`, zistenia
   navrch do `log.md`.

Len čítanie. Kampane na nový trh navrhuj až po rozhodnutí, cez `google-ads-campaign-planner`.

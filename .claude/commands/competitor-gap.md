---
description: Medzery oproti konkurencii – stránky konkurentov s dopytom, ktoré náš web nemá, rozdelené pre Ads, SEO, sortiment a obsah (DataForSEO, platené len po potvrdení)
---

Medzery oproti konkurencii pre klienta $ARGUMENTS.

1. **Identifikuj klienta.** Ak $ARGUMENTS je prázdne, opýtaj sa. Prečítaj `clients/<klient>/brief.md` (sortiment,
   konkurenti, čo nepredávame) a vrch `clients/<klient>/log.md`. Prečítaj `operations/playbooks/competitor-gap-skill.md`
   a `operations/frameworks/core-ppc-reasoning.md` (sekcie 3 a 5: odporúčania zoradené podľa dopadu, hľadanosť medzery
   je príležitosť, nie úspora, a so spočítaným plytvaním sa nesčítava).
2. **Plán (zadarmo):** `python3 scripts/competitor_gap.py plan --client <klient>` (pred behom na macOS `source ~/.zshrc`, na Windows netreba).
3. **Potvrdenie a Auction Insights — v jednej správe.** Platený krok `fetch` **nespúšťaj sám**. Predlož odhad ceny,
   počet konkurentov a slov a príkaz z plánu, a **v tej istej správe sa vždy opýtaj na Auction Insights**
   (ak ich používateľ už nedodal): API ich neposkytuje, sú jedným z troch signálov výberu konkurentov a bez nich
   sa rátajú ako 0. Postup pre používateľa je v playbooku (krok 1). Dodané hodnoty pridaj ako
   `--auction "a.sk=45,…"`; ak ich nedodá, pokračuj bez nich a v reporte to uveď. `fetch` spusti až po súhlase
   (`--confirm-paid`). Bez prístupov k DataForSEO to povedz a ponúkni lacnejšiu cestu z playbooku.
4. **Kontrola konkurentov:** `competitors.csv` — porovnávač, bazár alebo iný klient používateľa → zopakuj s `--ignore`
   (opäť len po súhlase, je to ďalší platený beh).
5. **Posúdenie:** `review.csv` → `decisions.csv` podľa playbooku (krok 3).
6. **Report:** `python3 scripts/competitor_gap.py report --client <klient>` a výklad podľa playbooku.
7. **Výstup** do `clients/<klient>/reports/YYYY-MM-DD_<klient>_competitor-gap.md` (výklad hore, výstup skriptu
   pod ním), zistenia navrch do `clients/<klient>/log.md`.

Len čítanie. Kľúčové slová ani kampane v účte nemeníme; návrhy slov pre medzery „pridať slová“ ako návrh na schválenie.

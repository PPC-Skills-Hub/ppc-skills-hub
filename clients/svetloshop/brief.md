# Klientský brief: Svetloshop (ukážkový klient)

Aktualizované: 2026-01-01

Vymyslený e-shop so svietidlami. Slúži ako príklad vyplneného briefu a ako klient v návodoch, vzorových
konfiguráciách a testoch; s reálnym účtom nie je spojený a všetky čísla sú vymyslené. Pred prácou na vlastných
klientoch ho z `operations/*-config.json` nahraď svojimi účtami.

## Základné info

- **Klient:** Svetloshop, s. r. o. (vymyslený)
- **Web:** https://svetloshop.example
- **Účet ID:** 1000000001 | **MCC (login_customer_id):** 1234567890 | **Mena:** EUR
- **Kontakt u klienta:** Jana Vzorová, marketing (vymyslená osoba) · **Schvaľuje návrhy a texty:** Jana Vzorová
- **Segment:** E-commerce
- **Vertikála:** dom a bývanie (svietidlá, lustre, žiarovky)

## Trh a jazyk

- **Primárny trh:** SK (ďalšie trhy by mali vlastné priečinky `svetloshop_cz/`, `svetloshop_hu/`)
- **Jazyk komunikácie:** SK
- **Lokálne zameranie:** celé SK

## Obchodný cieľ a konverzie

- **Hlavná konverzná akcia:** nákup
- **Sekundárne konverzie:** pridanie do košíka (len sledovanie, nie v biddingu)
- **Priorita:** rast tržieb pri dodržaní cieľa
- **Cieľová CPA / ROAS:** ROAS 500 % · **Zdroj:** klient (J. Vzorová, 2026-01-01)
- **Marža:** priemerná 40 % z ceny bez DPH; hodnoty konverzií sú s DPH (bod zvratu ROAS 1,23 ÷ 0,4 ≈ 308 %)

## Budget

| Platí od | Mesačný rozpočet | Od koho číslo je |
|---|---|---|
| 2026-01-01 | 3 000 € | ukážka |

- **Pevný, alebo pružný:** môže rásť, kým sa drží cieľ, najviac do 4 000 €

## Konkurenti

- Dva veľké e-shopy so svietidlami a hobby markety (vymyslený klient, mená sa neuvádzajú)

## Brand a varianty názvu

- svetloshop, svetlo shop, svetloshop.example; vlastná značka svietidiel LUMEX

## Čo nepredávame / nerobíme

- montáž a elektroinštalačné práce, použité svietidlá, náhradné diely

## Fakty pre reklamy

- Doprava zadarmo nad 60 € · vrátenie do 30 dní · 5 000 svietidiel skladom (zdroj: web, 2026-01-01)

## Cieľová skupina

- **Primárne publikum:** ľudia, ktorí zariaďujú alebo rekonštruujú bývanie
- **Cieľový vek:** lustre a detské svietidlá 25–44 (J. Vzorová, 2026-01-01); v `target_age` konfigurácie

## Tracking a technické nastavenie

- Consent Mode v2 a Enhanced Conversions: nasadené · GA4: 123456789 · Merchant Center: 100000001

## Štruktúra kampaní

- Shopping podľa kategórií, PMax pre najpredávanejšie produkty, Search brand a Search kategórie

## Trvalé pravidlá a výnimky

- `náhradné diely` nie sú globálne negatívne slovo, hoci ich klient nepredáva: zákazníci tak hľadajú žiarovky

---
description: Skúška a nastavenie napojení – Google Ads, GA4, Merchant Center a Google Sheets po sledovaných účtoch, čo chýba a ako to doplniť
---

Napojenia: $ARGUMENTS

Overí, čo je napojené, a prevedie doplnením toho, čo chýba. $ARGUMENTS môže obsahovať klienta; bez neho ide
o všetky sledované účty z `operations/daily-check-config.json`. Skript účty **len číta**.

## Postup

1. Spusti `python3 scripts/connection_check.py [--client <klient>]` a ukáž tabuľku tak, ako ju skript vypísal
   (✓ funguje, – nenastavené, ✗ nastavené, ale zlyhalo).
2. **Google Ads nefunguje** (exit 2): rieš len to, ostatné napojenia na ňom stoja. Chýbajúce premenné prostredia
   a refresh token podľa `navod-tim.md`, krok 4 (prístupy od správcu, spoločný Cloud projekt), alebo podľa
   `navod-instalacia.md`, krok 3 (vlastný Cloud projekt).
3. **✗ pri GA4, Merchant Center alebo Sheete:** skript ku každému zlyhaniu vypíše, čo treba spraviť. Povedz to
   používateľovi po krokoch a po jeho úprave skúšku zopakuj. Kroky v konzole Google Cloud, v GA4, v Merchant
   Center a zdieľanie Sheetu robí človek; Claude ich za neho nerobí.
4. **– pri GA4:** opýtaj sa na ID vlastnosti GA4 (číslo, nie measurement ID `G-…`) a po súhlase ho zapíš do poľa
   `ga4_property` účtu v `operations/daily-check-config.json`. Lead gen aj e-shop.
5. **– pri Merchant Center:** len pri e-shope. Keď skript navrhne ID Merchant Center, ktoré vidí v Google Ads,
   over ho s používateľom a po súhlase zapíš do poľa `merchant_id`. Pri viacerých ID (viac trhov alebo zdrojov)
   sa opýtaj, ktoré patrí k účtu.
6. **– pri Sheete:** klient nemá Sheet zmien v `operations/change-archive/_sheety.json`. Postupuj podľa CLAUDE.md,
   „Archív zmien kampaní a rozpočtov“ (Klient bez Sheetu): Sheet založ cez konektor Google Drive, ak je v session,
   inak o založenie požiadaj používateľa; zdieľanie so service accountom ako editor robí človek.
7. **Konektory Google Sheets a Google Drive** skript neoverí (patria k účtu Claude, nie k nástroju). Over ich
   sám: sú v session nástroje Google Sheets a Google Drive? Ak nie, povedz, že sa pridávajú v aplikácii Claude
   (Settings > Plugins) a že bez nich pripravíš tabuľky ako CSV.
8. Po zápise spusti skúšku znova pre daného klienta a povedz výsledok.

## Čo ktoré napojenie odomyká

- **GA4** (`ga4_property`): denná kontrola povie, či pokles konverzií vidí aj web, krok lievika a mobil oproti
  počítaču; `landing_page_priority.py`, `shopping_query_product.py`, `promo_readiness.py` v deň akcie,
  `/incrementality`.
- **Merchant Center** (`merchant_id`): `/feed-audit`, história cien a benchmark trhu, `/market-expansion`,
  `/competitor-gap` (sortiment), ceny v `landing_page_priority.py`.
- **Sheet zmien** (`_sheety.json` + kľúč service accountu): tím vidí zmeny kampaní a rozpočtov v tabuľke a dopĺňa
  k nim dôvod; bez neho ostáva archív len v CSV.
- **Konektory Google Sheets a Google Drive** (aplikácia Claude): doplnkový feed, tabuľka testu titulkov
  a založenie nového Sheetu priamo z rozhovoru.

Bez nich príkazy nad Google Ads bežia ďalej; časť závislá od chýbajúceho napojenia sa preskočí a výstup to uvedie.

## Prihlásenia (každé napojenie má vlastné)

| Napojenie | Čím sa prihlasuje | Kde je ID účtu |
|---|---|---|
| Google Ads | premenné `GOOGLE_ADS_*` (OAuth klient, refresh token) | `customer_id`, prípadne `login_customer_id` |
| GA4 | `gcloud auth application-default login --client-id-file=<JSON OAuth klienta>` + rola Service Usage Consumer v Cloud projekte | `ga4_property` |
| Merchant Center | kľúč service accountu v `~/.claude/credentials/merchant-service-account.json` | `merchant_id` |
| Sheet zmien | ten istý kľúč service accountu; Sheet zdieľaný s ním ako editor, v Cloud projekte zapnuté Google Sheets API | `operations/change-archive/_sheety.json` |
| Google Sheets v rozhovore | konektory Google Sheets a Google Drive v aplikácii Claude (Settings > Plugins) | – |

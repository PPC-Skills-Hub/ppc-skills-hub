---
description: Vyhodnotenie kvality dopytov lead-gen klienta (evidencia dopytov × náklady kampaní, cena za kvalifikovaný dopyt a zákazku)
---

Najprv stiahni zoznam všetkých aktívnych účtov pod MCC pomocou Google Ads API:

```python
from google.ads.googleads.client import GoogleAdsClient
import os

client = GoogleAdsClient.load_from_dict({
    "client_id": os.environ["GOOGLE_ADS_CLIENT_ID"],
    "client_secret": os.environ["GOOGLE_ADS_CLIENT_SECRET"],
    "refresh_token": os.environ["GOOGLE_ADS_REFRESH_TOKEN"],
    "login_customer_id": os.environ["GOOGLE_ADS_CUSTOMER_ID"],
    "use_proto_plus": True
})

ga_service = client.get_service("GoogleAdsService")
query = """
    SELECT customer_client.descriptive_name, customer_client.id, customer_client.status
    FROM customer_client
    WHERE customer_client.level = 1
      AND customer_client.status = 'ENABLED'
      AND customer_client.manager = FALSE
"""
response = ga_service.search(customer_id=os.environ["GOOGLE_ADS_CUSTOMER_ID"], query=query)
for row in response:
    print(f"{row.customer_client.descriptive_name}: {row.customer_client.id}")
```

Zobraz mi prehľadný zoznam účtov s názvami a ID.

**Účty mimo hlavného MCC:** zoznam vyššie pokrýva len MCC z premennej prostredia `GOOGLE_ADS_CUSTOMER_ID`. Niektorí klienti môžu byť v inom MCC. Ak klienta v zozname nenájdeš, vezmi jeho ID a MCC zo sledovaných účtov v `operations/daily-check-config.json` (`login_customer_id`) alebo z `clients/<klient>/brief.md`; inak prehľadaj `customer_client` v ostatných MCC z `list_accessible_customers`. Pri všetkých dotazoch na takýto účet nastav `login_customer_id` na MCC, pod ktorým účet visí.

**Kampane:** pri zoznamoch aktívnych kampaní vždy filtruj aj `campaign.experiment_type = 'BASE'` (inak sa primiešajú kampane ukončených experimentov — viď CLAUDE.md).

Ak je klient identifikovaný (z $ARGUMENTS alebo zo zoznamu účtov), najprv prečítaj clients/[názov-klienta]/brief.md ako kontext, najmä blok „Dopyty a ich hodnota“ (hodnota zákazky, miera uzatvorenia, strop ceny za dopyt, evidencia dopytov). Následne prečítaj operations/frameworks/core-ppc-reasoning.md (základná metodika PPC uvažovania), potom operations/playbooks/lead-review-skill.md a vykonaj vyhodnotenie kvality dopytov pre účet $ARGUMENTS. Spojenie evidencie s nákladmi kampaní robí `python3 scripts/lead_review.py --customer-id <ID> --leads <cesta.csv> --from YYYY-MM-DD --to YYYY-MM-DD` (len číta). Evidenciu načítaj z Google Sheetu uvedeného v briefe (cez konektor, ulož ako CSV do scratchpadu) alebo z exportu v clients/[názov-klienta]/inputs/. Do tabuľky klienta nič nezapisuj.
Ak klient evidenciu dopytov nemá, vyhodnotenie nespúšťaj: navrhni jej založenie podľa časti 2 playbooku a počkaj na môj súhlas, kým čokoľvek vytvoríš na Disku.
Ak $ARGUMENTS je prázdne, opýtaj sa ma, ktorý účet chcem vyhodnotiť (môžem zadať ID alebo názov).
Výstup ulož do súboru clients/[názov-klienta]/reports/YYYY-MM-DD_názov-klienta_lead-review.md (priečinok clients/[názov-klienta]/reports/ vytvor, ak ešte neexistuje).
Nakoniec zapíš kľúčové zistenia navrch do clients/[názov-klienta]/log.md (vytvor podľa šablóny zo skillu client-brief, ak neexistuje). Ak z evidencie vyšli nové hodnoty (miera uzatvorenia, hodnota zákazky, hodnota dopytu), aktualizuj ich na mieste v brief.md s dátumom a veľkosťou vzorky.

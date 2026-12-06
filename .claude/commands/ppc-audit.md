---
description: Kompletný PPC audit Google Ads účtu (štruktúra, konverzie, bidding, hygiena, rýchle výhry)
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

Ak je klient identifikovaný (z $ARGUMENTS alebo zo zoznamu účtov), najprv prečítaj clients/[názov-klienta]/brief.md ako kontext (trvalé pravidlá, výnimky negatív, známe problémy). Následne prečítaj operations/frameworks/core-ppc-reasoning.md (základná metodika PPC uvažovania), references/operations-tactics.md (operatívny destilát — hygiena účtu, audit zmien, štruktúra reportu), references/bidding-tactics.md (pri hodnotení bidding stratégií a cieľov), potom operations/playbooks/ppc-audit-skill.md a vykonaj kompletný audit účtu $ARGUMENTS.
Ak $ARGUMENTS je prázdne, opýtaj sa ma, ktorý účet chcem auditovať (môžem zadať ID alebo názov).
Report končí sekciou „Odporúčané ďalšie analýzy“ (playbook, krok 10): ktoré hlbšie príkazy spustiť a na základe akého nálezu. Sám ich nespúšťaj, len odporuč.
Výstup ulož do súboru clients/[názov-klienta]/reports/YYYY-MM-DD_názov-klienta_ppc-audit.md (priečinok clients/[názov-klienta]/reports/ vytvor, ak ešte neexistuje).
Nakoniec stručne zapíš kľúčové zistenia a rozhodnutia navrch do clients/[názov-klienta]/log.md (vytvor podľa šablóny zo skillu client-brief, ak neexistuje) — sekcia „Poznámky z weekly checkov / auditov" s odkazom na plný report. Ak audit odhalil zmenu štruktúry kampaní alebo nové trvalé pravidlo, aktualizuj na mieste brief.md.

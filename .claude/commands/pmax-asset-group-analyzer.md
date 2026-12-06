---
description: Analýza PMax kampane — asset groups, kanály, assety a odporúčania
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

Ak $ARGUMENTS nie je prázdne, použi ho ako klienta alebo ID účtu; inak sa opýtaj.

Keď poznáš účet:
1. Prečítaj `clients/<klient>/brief.md` (značka, cieľ, čo sa nesmie v textoch) a vrch `clients/<klient>/log.md`.
2. Spusti `python3 scripts/pmax_review.py --client <klient>` (pred behom na macOS `source ~/.zshrc`, na Windows netreba; účet mimo konfigurácie
   `--customer-id <ID> --login-customer-id <MCC> --brand "…"`; cieľ z briefu `--goal-roas` / `--goal-cpa`).
   Skript číta všetko z API: kampane, kanály, skupiny podkladov so zaradením, pokrytie, čo sa zobrazuje, signály,
   umiestnenia s podozrivými doménami a vylúčenia na úrovni účtu (časť 7).
3. K značke a prekryvu so Search `python3 scripts/search_structure.py --client <klient>`, k rozpočtu a cieľu
   `python3 scripts/budget_advisor.py --client <klient>`, k odpadu v dopytoch `ngram_search_terms.py`.
4. Prečítaj `operations/frameworks/core-ppc-reasoning.md` a `operations/playbooks/pmax-asset-group-analyzer-skill.md`
   a výstup vylož podľa playbooku. Štítky Best/Good/Low sa nepýtaj ani nepoužívaj: API ich nevracia, rozhoduje
   podiel zobrazení (časť 5 skriptu).
5. Keď časť 7 ukáže zjavne bezcenné weby alebo aplikácie, navrhni ich vylúčenie podľa playbooku (sekcia „7.
   Umiestnenia“): zoznam domén so zobrazeniami a dôvodom, rozdelený na zjavný odpad a na rozhodnutie. Pri PMax
   ide vylúčenie len na úrovni účtu, preto over, ktoré ďalšie kampane s obsahovou sieťou to zasiahne. Zapisuj
   až po schválení.

<!-- Zber robí scripts/pmax_review.py. Dotazy nižšie sú len príklad. -->
Príklad dotazov, ktoré skript používa:

```python
# Zisti menu účtu
query_currency = "SELECT customer.currency_code FROM customer LIMIT 1"

# Základný prehľad PMax kampane
query_campaign = """
    SELECT campaign.name, campaign.status,
           metrics.cost_micros, metrics.conversions, metrics.conversions_value,
           metrics.impressions, metrics.clicks
    FROM campaign
    WHERE campaign.advertising_channel_type = 'PERFORMANCE_MAX'
      AND campaign.experiment_type = 'BASE'
      AND segments.date DURING LAST_30_DAYS
"""

# Výkon asset groups
query_asset_groups = """
    SELECT campaign.name, asset_group.name, asset_group.status,
           metrics.cost_micros, metrics.conversions, metrics.conversions_value,
           metrics.impressions, metrics.clicks
    FROM asset_group
    WHERE campaign.id = <ID_KAMPANE>
      AND segments.date DURING LAST_30_DAYS
"""

# Rozloženie výdavkov podľa kanálov (channel reporting): sieť + či reklama použila feed/video.
# Kombinácia segmentov oddelí Shopping (ad_using_product_data) od textového Searchu a YouTube od Display.
query_channels = """
    SELECT campaign.name,
           segments.ad_network_type, segments.ad_using_product_data, segments.ad_using_video,
           metrics.impressions, metrics.clicks, metrics.cost_micros,
           metrics.conversions, metrics.conversions_value
    FROM campaign
    WHERE campaign.id = <ID_KAMPANE>
      AND segments.date DURING LAST_30_DAYS
"""
```

Cieľ CPA alebo ROAS ber z briefu; ak chýba, skript použije cieľ kampane alebo jej priemer za okno a povie to.

Výstup ulož do súboru clients/[názov-klienta]/reports/YYYY-MM-DD_názov-klienta_pmax-asset-group-analyzer.md (priečinok clients/[názov-klienta]/reports/ vytvor, ak ešte neexistuje).
Nakoniec stručne zapíš kľúčové zistenia navrch do clients/[názov-klienta]/log.md (vytvor podľa šablóny zo skillu client-brief, ak neexistuje) — s odkazom na plný report.

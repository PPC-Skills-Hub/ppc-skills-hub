---
description: Analýza vyhľadávacích výrazov, n-gramy a návrh negatívnych kľúčových slov s 90-dňovou poistkou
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

Ak je klient identifikovaný (z $ARGUMENTS alebo zo zoznamu účtov), najprv prečítaj clients/[názov-klienta]/brief.md ako kontext — **obzvlášť trvalé pravidlá a výnimky negatív** (napr. „náhradné tienidlá nevylučovať", „žiarovky nevylučovať"). Následne prečítaj operations/frameworks/core-ppc-reasoning.md (základná metodika PPC uvažovania), references/operations-tactics.md (operatívny destilát), potom operations/playbooks/negative-keyword-skill.md a vykonaj analýzu negatívnych kľúčových slov pre účet $ARGUMENTS. Dopyty sa berú zo Search, Shopping aj Performance Max kampaní (PMax cez `campaign_search_term_view`; rozdiely pri PMax sú v playbooku, Krok 1). Súčasťou je n-gram analýza cez `python3 scripts/ngram_search_terms.py --customer-id <ID>`, povinná 90-dňová poistka pred každým navrhnutým negatívom a kontrola konfliktov existujúcich negatív cez `python3 scripts/negative_conflicts.py --customer-id <ID>`. Pri sporných výrazoch over zámer cez výsledky vyhľadávania (playbook, Krok 2b; stojí kredity DataForSEO, najviac 15 výrazov). Súčasťou každého behu sú aj úniky cez diakritiku (`negative_conflicts.py --leaks`), kľúčové slová podľa odpadu (Krok 1e) a zber víťazných dopytov (Krok 5).
Ak $ARGUMENTS je prázdne, opýtaj sa ma, ktorý účet chcem analyzovať (môžem zadať ID alebo názov).
Výstup ulož do súboru clients/[názov-klienta]/reports/YYYY-MM-DD_názov-klienta_negative-keywords.md (priečinok clients/[názov-klienta]/reports/ vytvor, ak ešte neexistuje).
Nakoniec zapíš pridané negatíva a rozhodnutia navrch do clients/[názov-klienta]/log.md (vytvor podľa šablóny zo skillu client-brief, ak neexistuje). Ak vznikla nová trvalá výnimka (slovo, ktoré sa NEMÁ vylučovať), zapíš ju aj do sekcie „Trvalé pravidlá a výnimky" v brief.md.

# Google Ads API: ukážky kódu a bežné dotazy

Presunuté z `CLAUDE.md` (16. 12. 2026). Prístup, MCC a pasce GAQL sú v `CLAUDE.md`, sekcia „Google Ads API“; novinky API
v `references/google-ads-api-updates.md`. Nový zápisový skript stav na `scripts/ads_write.py`.

## Použitie v Pythone

```python
from google.ads.googleads.client import GoogleAdsClient
import os

client = GoogleAdsClient.load_from_dict({
    "client_id": os.environ["GOOGLE_ADS_CLIENT_ID"],
    "client_secret": os.environ["GOOGLE_ADS_CLIENT_SECRET"],
    "refresh_token": os.environ["GOOGLE_ADS_REFRESH_TOKEN"],
    "login_customer_id": os.environ["GOOGLE_ADS_CUSTOMER_ID"],  # MCC ID
    "use_proto_plus": True
})

ga_service = client.get_service("GoogleAdsService")
```

## Listovanie všetkých klientských účtov pod MCC

Hotový zoznam s menou a manažérskym účtom pre `login_customer_id`: `python3 scripts/account_list.py [--search text]`
(len číta; účet viditeľný cez viac manažérskych účtov uvedie raz). Čísla všetkých sledovaných účtov naraz (útrata
a konverzie za 7 a 30 dní oproti obdobiu pred tým, ROAS alebo cena za konverziu): `python3 scripts/account_kpi.py`.
Vlastný dotaz:

```python
# Zisti všetky účty pod MCC
customer_service = client.get_service("CustomerService")
accessible_customers = customer_service.list_accessible_customers()

# Alebo cez MCC hierarchiu
query = """
    SELECT customer_client.descriptive_name, customer_client.id,
           customer_client.currency_code, customer_client.time_zone,
           customer_client.status
    FROM customer_client
    WHERE customer_client.level = 1
      AND customer_client.status = 'ENABLED'
"""
response = ga_service.search(customer_id=os.environ["GOOGLE_ADS_CUSTOMER_ID"], query=query)  # MCC
for row in response:
    print(f"{row.customer_client.descriptive_name}: {row.customer_client.id}")
```

## Dotazovanie konkrétneho klientskeho účtu

```python
# Pri dotazovaní klientskeho účtu použi jeho ID ako customer_id
# login_customer_id zostáva MCC (GOOGLE_ADS_CUSTOMER_ID)
customer_id = "KLIENTSKE_ID"  # Bez pomlčiek

query = """
    SELECT campaign.id, campaign.name, metrics.impressions, metrics.clicks, metrics.cost_micros
    FROM campaign
    WHERE segments.date DURING LAST_30_DAYS
    ORDER BY metrics.impressions DESC
"""
response = ga_service.search(customer_id=customer_id, query=query)
```

## Bežné GAQL dotazy

```sql
-- Výkon kampane
SELECT campaign.name, metrics.impressions, metrics.clicks, metrics.cost_micros,
       metrics.conversions, metrics.conversions_value
FROM campaign
WHERE segments.date DURING LAST_30_DAYS

-- Report vyhľadávacích výrazov
SELECT search_term_view.search_term, metrics.impressions, metrics.clicks,
       metrics.cost_micros, metrics.conversions
FROM search_term_view
WHERE segments.date DURING LAST_30_DAYS

-- Výkon kľúčových slov
SELECT ad_group_criterion.keyword.text, ad_group_criterion.keyword.match_type,
       metrics.impressions, metrics.clicks, metrics.cost_micros, metrics.conversions
FROM keyword_view
WHERE segments.date DURING LAST_30_DAYS

-- Výkon reklamných textov
SELECT ad_group_ad.ad.responsive_search_ad.headlines,
       ad_group_ad.ad.responsive_search_ad.descriptions,
       metrics.impressions, metrics.clicks, metrics.conversions
FROM ad_group_ad
WHERE segments.date DURING LAST_30_DAYS

-- Quality Score
SELECT ad_group_criterion.keyword.text,
       ad_group_criterion.quality_info.quality_score,
       ad_group_criterion.quality_info.creative_quality_score,
       ad_group_criterion.quality_info.post_click_quality_score,
       ad_group_criterion.quality_info.search_predicted_ctr
FROM keyword_view
WHERE ad_group_criterion.quality_info.quality_score IS NOT NULL
```

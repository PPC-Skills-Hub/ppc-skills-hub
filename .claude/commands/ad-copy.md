---
description: Tvorba RSA reklamných textov pre konkrétny účet (inšpirácia z bežiacich reklám + skill google-ads-rsa-copywriting)
---

Reklamné texty pre klienta / reklamnú skupinu: $ARGUMENTS

**Ak $ARGUMENTS určuje klienta** (názov priečinka v `clients/` alebo účet z `operations/daily-check-config.json`),
zoznam účtov nižšie preskoč: ID a MCC vezmi z konfigurácie alebo z briefu a pokračuj briefom. Inak najprv stiahni
zoznam všetkých aktívnych účtov pod MCC pomocou Google Ads API:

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

Ak je klient identifikovaný, najprv prečítaj clients/[názov-klienta]/brief.md — USP, cenová úroveň, brand guidelines a trvalé pravidlá sú dôležitý vstup pre texty a určujú, ako čítať to, čo v účte beží.

**Ktorá reklamná skupina:** ak ju používateľ nezadal, navrhni skupinu mimo značky s najväčšími nákladmi za 30 dní, ktorej
najlepšia RSA má silu „slabá“ alebo „priemerná“ alebo menej než 10 nadpisov (skupina so slabou reklamou vedľa
„dobrej“ kandidátom nie je), a ukáž ďalšie dve. Pomôže aj `python3 scripts/quality_score.py --client <klient>`
(skupiny so slabou relevantnosťou reklamy a slová, ktoré v nadpisoch chýbajú).

**Podklady pre texty skupiny:** kľúčové slová a dopyty s klikmi za 30 až 90 dní zoradené podľa konverzií (dopyty
z `ngram_search_terms.py`, sekcia víťazných dopytov), assety účtu (popisky, úryvky, odkazy na podstránky) a landing
page reklamy cez WebFetch. Z nich ber tvrdenia podľa pravidla tvrdení v skille (sekcia 1).

Potom stiahni existujúce responzívne reklamy z daného účtu ako inšpiráciu (čo už beží, aký tón, aké USP) — napr.:

```python
query = """
    SELECT ad_group.name, ad_group_ad.ad.responsive_search_ad.headlines,
           ad_group_ad.ad.responsive_search_ad.descriptions, metrics.clicks, metrics.conversions
    FROM ad_group_ad
    WHERE ad_group_ad.ad.type = 'RESPONSIVE_SEARCH_AD'
      AND segments.date DURING LAST_30_DAYS
    ORDER BY metrics.clicks DESC
"""
# customer_id = ID klientskeho účtu (bez pomlčiek), login_customer_id ostáva MCC
```

**Ak reklamy v účte už majú dáta** (rádovo stovky klikov za 90 dní), nezostaň pri inšpirácii: spusti
`python3 scripts/rsa_review.py report --client <klient>` a nové texty postav na jeho výstupe podľa
`operations/playbooks/rsa-review-skill.md`. Najprv doplň skupiny posolstva, ktoré v reklame chýbajú, vymeň nadpisy,
ktoré Google takmer nezobrazuje, a nechaj texty s verdiktom „vyšší“. Nové nadpisy po nasadení zaraď do
`operations/rsa-review/<klient>.csv`.

Potom prečítaj operations/frameworks/core-ppc-reasoning.md (alignment chain a message match sú kľúčové pri reklamných textoch) a samotnú tvorbu RSA textov vykonaj **podľa skillu `.claude/skills/google-ads-rsa-copywriting/SKILL.md`** — polož len tie otázky kontextu, na ktoré neodpovedá brief, účet ani bežiace reklamy, počkaj na odpoveď a až potom generuj texty. Skill je jediný zdroj pravdy pre copywriting (matice E-com/Služby, počítanie znakov, pinning, ukladanie).

Výstup ulož podľa konvencie skillu do `clients/[názov-klienta]/ads/[YYYY-MM]-rsa-[ad-group].md` (priečinok vytvor, ak ešte neexistuje).
Pred odovzdaním používateľovi ho skontroluj `python3 scripts/rsa_lint.py <súbor> --facts clients/[názov-klienta]/brief.md
--url <landing page> --keyword "<slovo>"` (skill, sekcia 8, „Kontrola skriptom“) a opravuj do 0 FAIL.

Texty do účtu nasaď až po schválení používateľom, operáciou `python3 scripts/ads_ops.py rsa` (náhľad je predvolený;
postup v skille, „Nasadenie do účtu“). Po nasadení zapíš navrch do `clients/[názov-klienta]/log.md` (skupina,
ID novej reklamy, čo sa zmenilo a prečo, odkaz na súbor v `ads/`). Ak sa majú texty vyhodnotiť (napr. `/rsa-review`
o 4 týždne), zapíš termín cez `python3 scripts/terminy.py add`.

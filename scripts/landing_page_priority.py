#!/usr/bin/env python3
"""
Prioritizácia vstupných stránok pre Search: unesie stránka platený klik? (GA4 + Google Ads)
==========================================================================================

ÚČEL
    Pre kategórie a kolekcie e-shopu spočíta strop ceny za klik, pri ktorom stránka ešte plní cieľ ROAS,
    a porovná ho s tým, čo klik na trhu stojí. Podklad pre otázku „kde začať so Search“ (alebo „ktoré
    kategórie v Searchu nedávajú zmysel“). Postup:

        maxCPC = CR stránky × AOV stránky / cieľový ROAS          (= cieľové PNO × CR × AOV)
        rezerva = maxCPC − CPC

    Skript LEN ČÍTA (GA4, Google Ads, Merchant Center, Keyword Planner) a v účtoch nič nemení. Počíta,
    nevykladá: čítanie výstupu je v skille `google-ads-keyword-research`, krok 7, bod 6.

VSTUPY
    GA4 (Data API, gcloud ADC)
        Vstupná stránka (bez parametrov), relácie, nákupy (`transactions`) a tržby (`purchaseRevenue`) za okno.
        CR = nákupy / relácie, AOV = tržby / nákupy. Kľúčové udalosti sa nepoužívajú, lebo bývajú medzi nimi
        aj mäkké akcie (košík, formulár). Predvolene len relácie z vyhľadávania (Organic Search + Paid Search):
        CR za všetky kanály je pre nový dopyt z vyhľadávania príliš optimistické (značka, e-mail, vracajúci sa),
        samotná organika má na SK/CZ kategóriách často pár desiatok relácií. Stĺpec „CR všetky“ ukáže rozdiel.
    Produktové detaily
        Vyradia sa stránky, ktorých adresa je odkazom produktu v Merchant Center (aj keď je produkt vnorený
        pod kategóriou, napr. Shopify `/collections/x/products/y`), a stránky podľa `--exclude` (predvolene
        košík, pokladňa, účet, vyhľadávanie, blog, kontakt, domovská stránka). `--include` zúži výber na
        stránky, ktoré mu zodpovedajú (napr. `/c[0-9]+$`, keď adresy kategórií končia číslom).
    CPC (v tomto poradí)
        1. stránka: reálne CPC z Search kampaní bez značky, ktoré na stránku vedú (aspoň MIN_PAGE_CLICKS kliknutí),
        2. Keyword Planner: priemerné CPC nápadov z adresy stránky (url seed), vážené hľadanosťou, bez slov
           so značkou; zároveň dáva hľadanosť ako mieru dopytu,
        3. trh: priemerné CPC Search kampaní bez značky v účte.
    Cieľ ROAS
        `--goal-roas` (v %) alebo `--pno` (v %), z briefu klienta. Musí byť na rovnakom základe ako tržby v GA4
        (s DPH / bez DPH): skript porovná AOV v Ads a v GA4 a pri rozdiele nad 10 % upozorní;
        `--revenue-factor` prepočíta tržby GA4 na základ Ads.

VERDIKTY
    postaviť      maxCPC ≥ CPC × BUILD_RATIO (rezerva aspoň 20 %)
    hranica       maxCPC medzi CPC × EDGE_RATIO a CPC × BUILD_RATIO: zaplatí sa len s prísnym stropom ponuky
    opraviť       maxCPC pod CPC × EDGE_RATIO, ale potrebné CR (CPC × ROAS / AOV) dosahuje štvrtina najlepších
                  stránok webu a stránka má aspoň medián relácií: dopyt aj hodnota sú, nekonvertuje. Diagnostika:
                  ceny a radenie prvých produktov (feed-audit, Merchant API price_competitiveness_product_view)
    vynechať      maxCPC pod CPC × EDGE_RATIO a potrebné CR je mimo toho, čo web dosahuje (lacný sortiment,
                  slabý zámer) alebo stránka nemá návštevnosť
    nekonvertuje  pod MIN_CONV nákupov, ale veľa relácií a horná hranica CR (90 %) je pod mediánom webu:
                  podozrivo nízke CR, preveriť ako „opraviť“ (AOV sa z pár nákupov spočítať nedá)
    málo dát      pod MIN_CONV nákupov bez jasného signálu: zlúčiť s nadradenou kategóriou alebo dlhšie okno
    bez CPC       stránka nemá CPC zo žiadneho zdroja
    Stĺpec „istota“: ✓ = verdikt platí aj na okraji 90 % intervalu CR (Wilson). „?“ = pri tomto počte nákupov
    by stránka mohla patriť aj inam.

POUŽITIE
    python3 scripts/landing_page_priority.py --client svetloshop --goal-roas 360
    python3 scripts/landing_page_priority.py --client svetloshop --goal-roas 360 --include '/c[0-9]+$' --days 180
    python3 scripts/landing_page_priority.py --client notebookbazar --pno 15 --channel all --kp 0 --csv /cesta/vystup.csv
    python3 scripts/landing_page_priority.py --customer-id 1234567890 --ga4-property 123456 --goal-roas 500 \
        --geo SK --lang sk

    --client          klient z operations/daily-check-config.json (GA4 a Merchant Center z operations/clients.yaml)
    --customer-id     účet mimo konfigurácie (+ --login-customer-id, --ga4-property, voliteľne --merchant)
    --goal-roas       cieľ ROAS v % (360 = 3,6)        --pno  cieľové PNO v % (25 = ROAS 400 %)
    --days            okno v dňoch do včerajška (default 90; pri malých weboch 180)
    --channel         search (default) | organic | all — z ktorých relácií sa počíta CR a AOV
    --min-conv        nákupov na stránku, od ktorých sa verdikt počíta (default 10)
    --kp              koľko stránok bez vlastného CPC doplniť z Keyword Plannera (default 25, 0 = vypnúť;
                      každé volanie má pauzu KP_PAUSE s)
    --geo, --lang     pre Keyword Planner (default z operations/keyword-monitor-config.json)
    --include/--exclude  regex na cestu stránky; --exclude nahrádza predvolený zoznam
    --no-merchant     nevyraďovať produkty podľa Merchant Center
    --revenue-factor  násobok tržieb GA4 na základ hodnôt v Ads (napr. 1,23 = GA4 bez DPH, Ads s DPH)
    --new-shop        režim bez GA4 (potrebné CR po kategóriách), s --ref-cr, --categories, --type-level, --brand
    --top             koľko stránok vypísať v hlavnej tabuľke (default 40), --csv / --json  uložiť celý výsledok
                      (pri --crawl aj <csv>_produkty.csv s cenami prvých produktov)
    --crawl           stiahnuť stránky s verdiktom: počet produktov (tenká stránka) a prvé produkty v predvolenom
                      radení, pri „opraviť“ a „nekonvertuje“ ich ceny oproti trhu (krok 5 autora)
    --crawl-max       najviac stránok na crawl (default 60, najnavštevovanejšie)
    --firecrawl       PLATENÉ: stránku s menej ako THIN_PRODUCTS produktmi vykresliť cez Firecrawl (~1 kredit/stránka)
    --dataforseo N    PLATENÉ: najviac N volaní DataForSEO SERP na ceny (~0,004 $/produkt; default 0 = nie)
                      Obe platené voľby len na výslovný pokyn používateľa. Bez nich výstup v sekcii „Odporúčané
                      platené doplnenie“ povie, koľko stránok a produktov by ich potrebovalo, čo by stáli a aký
                      príkaz spustiť po súhlase. Kľúče v prostredí samy nič nespúšťajú.

CRAWL A CENY (--crawl)
    Produkt na stránke = odkaz, ktorý vedie na adresu produktu z Merchant Center; netreba selektor pre každý web.
    Poradie odkazov na stránke = poradie výpisu. Shopify kolekcie cez `/collections/<x>/products.json`
    (predvolené radenie, bez parsovania HTML). Bežné weby cez requests (robots.txt, pauza CRAWL_PAUSE).
    Keď stránka vráti menej ako THIN_PRODUCTS produktov, môže ísť o výpis načítaný JavaScriptom: s --firecrawl
    sa vykreslí (rawHtml), bez neho ide do odporúčania. Tenká = 1–2 produkty, alebo 0 po vykreslení JS; 0 bez
    vykreslenia sa za tenkú nepovažuje (poznámka „produkty 0“, over ručne).
    Ceny: porovnávacia cena Googlu (`price_competitiveness_product_view`, len produkty s GTIN a dátami, zadarmo),
    inak s --dataforseo SERP DataForSEO (titulok + značka, trh a jazyk klienta, hĺbka 20; ponuky z produktových
    blokov aj organiky s cenou) — len pri novom tovare cudzej značky s číslom modelu, inde by sa ponuky
    spárovať nedali a kredity by sa minuli zbytočne. Ponuka = ten istý produkt, keď titulok obsahuje značku, všetky časti s číslom a žiadny variant
    navyše (Pro, Max, Mini…). Drahší = nad OVERPRICED od trhu; pri SERP aspoň MIN_OFFERS ponuky (autor).

NASTAVENIE
    Google Ads: premenné GOOGLE_ADS_* (viď CLAUDE.md). GA4: gcloud ADC (`gcloud auth application-default login`),
    hlavička x-goog-user-project z premennej GOOGLE_CLOUD_QUOTA_PROJECT. Merchant Center: service account (scripts/merchant_api.py).
    Len pri --crawl, voliteľne v ~/.zshrc: FIRECRAWL_API_KEY (vykreslenie JS výpisu), DATAFORSEO_LOGIN
    a DATAFORSEO_PASSWORD (API prístup z app.dataforseo.com → API Access, nie heslo do účtu). Bez nich crawl
    beží bez vykreslenia a ceny len z Merchant Center; výstup povie, čo chýbalo.

NOVÝ E-SHOP BEZ DÁT V GA4 (--new-shop)
    Keď web ešte nemá nákupy v GA4, CR a AOV stránok neexistujú a maxCPC sa spočítať nedá. Režim vzorec otočí:

        potrebné CR = CPC × cieľový ROAS / AOV

    a povie, akú mieru konverzie by kategória musela mať, aby klik zarobil na cieľ. GA4 sa nevolá.
    Kategórie: `product_type` produktov z Merchant Center (`--type-level N` skráti hierarchiu na N úrovní),
        alebo `--categories súbor.csv` s hlavičkou `kategoria;url;aov;seed` (url alebo seed, aov voliteľné len
        pri kategórii, ktorá je aj vo feede).
    AOV: medián ceny produktov kategórie z feedu (odhad: objednávka s viacerými kusmi je vyššia). `--revenue-factor`
        prepočíta cenu z feedu na základ cieľa (napr. 0,813 = cieľ ROAS z tržieb bez DPH, feed s DPH 23 %).
    CPC: Keyword Planner, seed je adresa kategórie (z CSV), inak názov poslednej úrovne `product_type`; bez slov
        so značkou z `--brand` alebo z keyword-monitor-config.json. Najviac `--kp` kategórií (podľa počtu produktov).
    Verdikt: s `--ref-cr <%>` (očakávaná miera konverzie so zdrojom: klient, sesterský e-shop, platforma) rovnaké
        pásma ako v hlavnom režime (postaviť: potrebné CR ≤ ref ÷ BUILD_RATIO, hranica: ≤ ref ÷ EDGE_RATIO).
        Bez nej pracovné pásma NEW_SHOP_BUILD_CR a NEW_SHOP_EDGE_CR; sú to predpoklady, nie meranie, výstup to
        uvedie. „tenká“ = pod THIN_PRODUCTS produktov, „bez CPC“ = Keyword Planner nemá hľadanosť, „neoverené“ =
        na kategóriu sa pre limit --kp nepýtal. „over AOV“ = potrebné CR vyšlo nad NEW_SHOP_AOV_SUSPECT: cena vo
        feede je zrejme za meter alebo kus (tovar na mieru, príslušenstvo), skutočnú hodnotu objednávky zadaj
        v --categories (cena za meter vo feede vie dať potrebné CR aj nad 100 %).
    Skupiny „opraviť“ a „nekonvertuje“ tu nie sú (potrebujú návštevnosť). Po 4–8 týždňoch kampaní spusti skript
    bez --new-shop, už s GA4.

    python3 scripts/landing_page_priority.py --customer-id 1234567890 --merchant 123456789 --goal-roas 400 \
        --new-shop --ref-cr 1.2 --geo SK --lang sk

OBMEDZENIA
    - Bez --crawl: filter tenkých stránok (pod ~3 produkty) a poradie prvých produktov sa nekontrolujú.
      Prázdna kategória s návštevnosťou môže skončiť ako „nekonvertuje“; pred stavbou ju over na webe.
    - Crawl berie odkazy na produkty v poradí HTML. Blok „odporúčame“ alebo „najpredávanejšie“ nad výpisom
      sa zaráta medzi prvé produkty; pri stránkovaní vidí len prvú stranu (na filter aj na prvých 20 stačí).
    - SERP mieša nové kusy s použitými a stav ponuky neuvádza (použitý kus môže stáť zlomok nového).
      Produkty, ktoré v Merchant Center nemajú stav „new“, sa preto cez SERP neporovnávajú
      („neporovnateľné“). Vlastnú značku (private label) ostatní nepredávajú → „nedostatok dôkazov“.
    - Výsledky z webu klienta sa zo SERP vynechajú len pri organike (produktové bloky Googlu doménu nemajú).
    - Firecrawl `/v2/scrape` s `rawHtml` vráti produkty ako v HTML, DataForSEO SERP ceny ponúk produktu.
      DataForSEO občas vráti „Internal SE Server Error“: skript to raz zopakuje, potom produkt označí „neoverené“.
    - CR a AOV sú z GA4 (atribúcia GA4, konverzie len od používateľov so súhlasom), CPC z Ads. Na triedenie to
      stačí, na presný strop ponuky nie: vzorec rozhoduje, čo postaviť, kampaň potom riadi cieľ ROAS.
    - GA4 pripíše nákup vstupnej stránke relácie, v ktorej nákup prebehol. Pri drahom tovare s dlhým
      rozhodovaním sa zákazník vráti inou cestou (značka, priamo) a CR kategórie vyjde nízke, hoci Search kampaň
      na stránku má v Ads dobrý ROAS. Pri stránkach so Search kampaňou preto stĺpec ROAS Ads a upozornenie na rozpor; rozhoduje ROAS Ads.
    - Keyword Planner CPC je odhad trhu; url seed vracia aj voľnejšie súvisiace slová. Reálne CPC stránky má prednosť.
    - Jeden cieľ ROAS pre všetky stránky. Ak sa marža po kategóriách líši, spusti s cieľom kategórie zvlášť.
    - Len e-shop (nákupy v GA4). Pri lead gene je hraničný CPC v playbooku bidding-strategy-selector.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import functools
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from statistics import median
from urllib.parse import unquote, urlsplit

from google.ads.googleads.errors import GoogleAdsException

from budget_advisor import cell, sk_num                     # rovnaký priečinok
from ngram_search_terms import build_client, date_range, fold  # rovnaký priečinok

ROOT = Path(__file__).resolve().parent.parent
ACCOUNTS_PATH = ROOT / "operations" / "daily-check-config.json"
KW_CONFIG_PATH = ROOT / "operations" / "keyword-monitor-config.json"
HUB_PATH = Path(__file__).resolve().parent.parent / "operations" / "clients.yaml"

GA4_DATA = "https://analyticsdata.googleapis.com/v1beta"
GCLOUD_PATH = "/opt/homebrew/share/google-cloud-sdk/bin"
# gcloud potrebuje Python 3.10+. Pod launchd je v PATH len systémový 3.9, preto mu Python podstrčíme sami.
GCLOUD_PYTHONS = ["/opt/homebrew/bin/python3.13", "/opt/homebrew/bin/python3.14", "/opt/homebrew/bin/python3.12"]
QUOTA_PROJECT = os.environ.get("GOOGLE_CLOUD_QUOTA_PROJECT", "")   # Cloud projekt s OAuth klientom (GTM, GA4, Google Ads)

BUILD_RATIO = 1.2          # postaviť: maxCPC aspoň o 20 % nad CPC
EDGE_RATIO = 0.9           # hranica: od 90 % CPC (so stropom ponuky na maxCPC sa klik ešte zaplatí)
FEW_RATED = 5              # pod týmto počtom stránok s verdiktom poradí dlhšie okno
MIN_CONV = 10              # nákupov na stránku, od ktorých sa verdikt počíta
MIN_PAGE_CLICKS = 30       # CPC stránky z Ads sa berie od tohto počtu kliknutí
MIN_ADS_CONV = 10          # ROAS Ads stránky sa ukazuje a porovnáva od tohto počtu konverzií
CR_REF_QUANTILE = 0.75     # opraviť: potrebné CR dosahuje aspoň štvrtina najlepších stránok
NOCONV_MIN_SESSIONS = 300  # nekonvertuje: aspoň toľko relácií (a aspoň medián hodnotených stránok)
Z90 = 1.645                # 90 % interval CR (Wilson)
AOV_MISMATCH = 0.10        # rozdiel AOV Ads / GA4, od ktorého skript upozorní na základ tržieb
KP_TOP_IDEAS = 20          # z koľkých najhľadanejších nápadov sa počíta CPC Keyword Plannera
KP_MIN_VOLUME = 10         # nápady s menšou mesačnou hľadanosťou sa do CPC nerátajú
KP_PAUSE = 4               # s medzi volaniami Keyword Plannera (prísny limit)
KP_RETRIES = 4

# Crawl a cenová diagnostika (--crawl)
THIN_PRODUCTS = 3          # tenká stránka: menej produktov (autor: pod ~3)
CRAWL_PAUSE = 1.0          # s medzi požiadavkami na web klienta
CRAWL_TIMEOUT = 20
SHOPIFY_LIMIT = 50         # koľko produktov kolekcie sa pýta z Shopify JSON
DIAG_TOP = 10              # koľko prvých produktov stránky „opraviť“ / „nekonvertuje“ sa porovná s trhom
OVERPRICED = 0.10          # drahší: nad 10 % od mediánu trhu (autor)
MIN_OFFERS = 3             # pri SERP aspoň toľko zhodných ponúk, inak „nedostatok dôkazov“ (autor)
VARIANT_WORDS = {"pro", "max", "mini", "plus", "ultra", "lite", "se", "xl", "xxl"}
USER_AGENT = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/126.0 Safari/537.36")
FIRECRAWL_URL = "https://api.firecrawl.dev/v2/scrape"
DFS_SERP_URL = "https://api.dataforseo.com/v3/serp/google/organic/live/advanced"
DFS_COST = 0.004           # $ za volanie SERP s hĺbkou 20 (zostatok účtu 19. 10. 2026: 12 volaní = 0,041 $)
FIRECRAWL_COST = 1         # kredit Firecrawlu za stránku (scrape bez extrakcie)

# Nový e-shop bez GA4 (--new-shop): pracovné pásma potrebného CR, keď nie je --ref-cr. Predpoklad, nie meranie.
NEW_SHOP_BUILD_CR = 0.015  # postaviť: kategória potrebuje najviac 1,5 %
NEW_SHOP_EDGE_CR = 0.03    # hranica: do 3 %, nad tým vynechať
NEW_SHOP_AOV_SUSPECT = 0.20  # potrebné CR nad 20 %: cena vo feede je zrejme jednotková (za meter, kus), nie objednávka
NEW_SHOP_ORDER = ["postaviť", "hranica", "vynechať", "over AOV", "tenká", "bez CPC", "neoverené"]

CHANNELS = {"search": {"Organic Search", "Paid Search"}, "organic": {"Organic Search"}, "all": None}
# Celé časti cesty, nie podreťazce: „/kontakt“ nesmie vyradiť kategóriu „/kontaktne-sosovky“.
DEFAULT_EXCLUDE = (r"^/$|^\(not set\)$|(^|/)(cart|kosik|košík|pokladna|pokladňa|checkout|checkouts|order|objednavka|"
                   r"objednávka|account|ucet|účet|muj-ucet|moj-ucet|prihlasenie|prihlaseni|login|registracia|"
                   r"registrace|search|hladat|hľadať|vyhledavani|vyhledávání|blog|clanky|clanok|články|kontakt|"
                   r"kontakty|contact|dakujeme|dekujeme|thank-you|pages|policies|products)(/|$)")
VERDICT_ORDER = ["postaviť", "hranica", "opraviť", "nekonvertuje", "vynechať", "tenká", "málo dát", "bez CPC"]
CPC_SOURCE = {"page": "stránka", "kp": "KP", "market": "trh"}
GEO = {"SK": 2703, "CZ": 2203, "HU": 2348, "AT": 2040, "DE": 2276, "PL": 2616}
LANG = {"sk": 1033, "cs": 1021, "hu": 1024, "en": 1000, "de": 1001, "pl": 1030}


# ---------- čisté výpočty (testované v tests/test_landing_page_priority.py) ----------

def normalize_path(url: str) -> str:
    """Cesta stránky bez domény, parametrov a koncovej lomky. Odreže aj šablóny Ads (`{ignore}`, `{lpurl}`)."""
    url = (url or "").strip()
    if url.startswith("(not set)"):
        return "(not set)"
    url = re.split(r"[{?#]", url, maxsplit=1)[0]
    path = urlsplit(url).path if "://" in url else url
    path = unquote(path) or "/"
    if not path.startswith("/"):
        path = "/" + path
    return path.rstrip("/") or "/"


def product_keys(links: list[str]) -> tuple[set[str], set[str]]:
    """Cesty produktov z Merchant Center a ich posledné časti (produkt vnorený pod kategóriou)."""
    paths, slugs = set(), set()
    for link in links:
        path = normalize_path(link)
        if path == "/":
            continue
        paths.add(path)
        slug = path.rsplit("/", 1)[-1]
        if len(slug) > 3:
            slugs.add(slug)
    return paths, slugs


def is_product(path: str, paths: set[str], slugs: set[str]) -> bool:
    return path in paths or path.rsplit("/", 1)[-1] in slugs


def wilson(k: float, n: float, z: float = Z90) -> tuple[float, float]:
    """Interval pre podiel k/n. Zlomkové nákupy GA4 nemá, relácie sú celé čísla."""
    if n <= 0:
        return 0.0, 1.0
    p = min(k / n, 1.0)
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def quantile(values: list[float], q: float) -> float | None:
    """Lineárna interpolácia ako v Exceli (PERCENTIL.INC)."""
    if not values:
        return None
    s = sorted(values)
    pos = (len(s) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def kp_cpc(ideas: list[dict], brand: list[str]) -> tuple[float | None, int]:
    """CPC Keyword Plannera pre stránku: priemer najhľadanejších nápadov bez značky, vážený hľadanosťou.
    Vracia (CPC, hľadanosť týchto nápadov za mesiac)."""
    folded_brand = [fold(b) for b in brand if b.strip()]
    usable = [i for i in ideas
              if i["volume"] >= KP_MIN_VOLUME and i["cpc"] > 0
              and not any(b and b in fold(i["text"]) for b in folded_brand)]
    usable = sorted(usable, key=lambda i: -i["volume"])[:KP_TOP_IDEAS]
    volume = sum(i["volume"] for i in usable)
    if not volume:
        return None, 0
    return sum(i["cpc"] * i["volume"] for i in usable) / volume, volume


def pick_cpc(page: dict, market_cpc: float | None) -> tuple[float | None, str | None]:
    """Reálne CPC stránky > Keyword Planner > priemer trhu (Search bez značky v účte)."""
    if page.get("ads_clicks", 0) >= MIN_PAGE_CLICKS and page.get("ads_cost", 0) > 0:
        return page["ads_cost"] / page["ads_clicks"], "page"
    if page.get("kp_cpc"):
        return page["kp_cpc"], "kp"
    if market_cpc:
        return market_cpc, "market"
    return None, None


def classify(pages: list[dict], roas: float, min_conv: float = MIN_CONV) -> dict:
    """Doplní každej stránke maxCPC, rezervu, verdikt a istotu. `pages` musia mať sessions, conv, revenue
    a cpc (alebo None). Vracia referenčné hodnoty webu (medián relácií, CR na porovnanie)."""
    for p in pages:
        p["cr"] = p["conv"] / p["sessions"] if p["sessions"] else 0.0
        p["aov"] = p["revenue"] / p["conv"] if p["conv"] else None
        p["cr_lo"], p["cr_hi"] = wilson(p["conv"], p["sessions"])
        p.update(max_cpc=None, headroom=None, ratio=None, required_cr=None, certain=None)
        if p["aov"]:
            p["max_cpc"] = p["cr"] * p["aov"] / roas
            if p["cpc"]:
                p["headroom"] = p["max_cpc"] - p["cpc"]
                p["ratio"] = p["max_cpc"] / p["cpc"]
                p["required_cr"] = p["cpc"] * roas / p["aov"]

    rated = [p for p in pages if p["conv"] >= min_conv and p["aov"]]
    crs = [p["cr"] for p in rated]
    cr_ref = quantile(crs, CR_REF_QUANTILE) if len(crs) >= 4 else (max(crs) if crs else None)
    cr_median = median(crs) if crs else None
    sessions_median = median([p["sessions"] for p in rated]) if rated else None

    for p in pages:
        if p["conv"] < min_conv or not p["aov"]:
            busy = p["sessions"] >= max(NOCONV_MIN_SESSIONS, sessions_median or 0)
            if busy and cr_median is not None and p["cr_hi"] < cr_median:
                p["verdict"], p["certain"] = "nekonvertuje", True
            else:
                p["verdict"] = "málo dát"
            continue
        if not p["cpc"]:
            p["verdict"] = "bez CPC"
            continue
        lo_cpc = p["cr_lo"] * p["aov"] / roas
        hi_cpc = p["cr_hi"] * p["aov"] / roas
        if p["ratio"] >= BUILD_RATIO:
            p["verdict"], p["certain"] = "postaviť", lo_cpc >= p["cpc"]
        elif p["ratio"] >= EDGE_RATIO:
            p["verdict"], p["certain"] = "hranica", False
        else:
            fixable = (cr_ref is not None and p["required_cr"] <= cr_ref
                       and p["sessions"] >= (sessions_median or 0))
            p["verdict"] = "opraviť" if fixable else "vynechať"
            p["certain"] = hi_cpc < p["cpc"]
    return {"cr_ref": cr_ref, "cr_median": cr_median, "sessions_median": sessions_median, "rated": len(rated)}


def ads_roas(p: dict) -> float | None:
    """ROAS Search kampaní bez značky na kliky na stránku (atribúcia Ads, aj nákup v neskoršej relácii)."""
    if p.get("ads_clicks", 0) < MIN_PAGE_CLICKS or p.get("ads_conv", 0) < MIN_ADS_CONV or not p.get("ads_cost"):
        return None
    return p["ads_value"] / p["ads_cost"]


def ads_conflict(p: dict, roas: float) -> str | None:
    """Rozpor GA4 a Ads: GA4 verdikt hovorí „nezaplatí sa“, Ads vidí ROAS nad cieľom, alebo naopak."""
    r = ads_roas(p)
    if r is None or p.get("verdict") in (None, "málo dát", "bez CPC"):
        return None
    if p["verdict"] in ("opraviť", "vynechať", "nekonvertuje") and r >= roas:
        return "Ads nad cieľom"
    if p["verdict"] == "postaviť" and r < roas * EDGE_RATIO:
        return "Ads pod cieľom"
    return None


def aggregate(rows: list[dict], channels: set[str] | None, factor: float = 1.0) -> dict[str, dict]:
    """Riadky GA4 (host, path, channel, sessions, conv, revenue) → stránka. Metriky zvolených kanálov
    a zvlášť za všetky kanály (`*_all`). Host = ten s najviac reláciami."""
    pages: dict[str, dict] = {}
    for r in rows:
        path = normalize_path(r["path"])
        p = pages.setdefault(path, {"path": path, "sessions": 0, "conv": 0.0, "revenue": 0.0,
                                    "sessions_all": 0, "conv_all": 0.0, "revenue_all": 0.0, "_hosts": {}})
        p["sessions_all"] += r["sessions"]
        p["conv_all"] += r["conv"]
        p["revenue_all"] += r["revenue"] * factor
        p["_hosts"][r["host"]] = p["_hosts"].get(r["host"], 0) + r["sessions"]
        if channels is None or r["channel"] in channels:
            p["sessions"] += r["sessions"]
            p["conv"] += r["conv"]
            p["revenue"] += r["revenue"] * factor
    for p in pages.values():
        hosts = p.pop("_hosts")
        p["host"] = max(hosts, key=hosts.get) if hosts else ""
    return pages


# ---------- čítanie dát ----------

@functools.lru_cache(maxsize=1)
def ga4_token() -> str:
    """Prístupový token gcloud ADC pre GA4 Data API. Platí hodinu, na jeden beh skriptu stačí jeden."""
    env = dict(os.environ, PATH=GCLOUD_PATH + os.pathsep + os.environ.get("PATH", ""))
    if not env.get("CLOUDSDK_PYTHON"):
        python = next((p for p in GCLOUD_PYTHONS if os.path.exists(p)), None)
        if python:
            env["CLOUDSDK_PYTHON"] = python
    gcloud = shutil.which("gcloud", path=env["PATH"]) or "gcloud"      # na Windows gcloud.cmd
    return subprocess.check_output([gcloud, "auth", "application-default", "print-access-token"],
                                   env=env, text=True).strip()


def ga4_realtime(property_id: str, dimensions: list[str], metrics: list[str], minutes: int = 30) -> list[tuple]:
    """GA4 Data API runRealtimeReport za posledných `minutes` minút (najviac 30 pri štandardnej službe, len čítanie)."""
    body = {"dimensions": [{"name": d} for d in dimensions], "metrics": [{"name": m} for m in metrics],
            "minuteRanges": [{"startMinutesAgo": minutes - 1, "endMinutesAgo": 0}]}
    req = urllib.request.Request(f"{GA4_DATA}/properties/{property_id}:runRealtimeReport",
                                 data=json.dumps(body).encode(), headers={
                                     "Authorization": "Bearer " + ga4_token(), "Content-Type": "application/json",
                                     "x-goog-user-project": QUOTA_PROJECT})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"GA4 realtime {property_id}: HTTP {e.code}: {e.read().decode(errors='ignore')[:300]}")
    return [tuple(v["value"] for v in r.get("dimensionValues", [])) + tuple(v["value"] for v in r["metricValues"])
            for r in data.get("rows", [])]


def ga4_report(property_id: str, start: str, end: str, dimensions: list[str], metrics: list[str],
               equals: dict[str, str] | None = None, meta: dict | None = None,
               any_of: dict[str, list[str]] | None = None) -> list[tuple]:
    """GA4 Data API runReport (gcloud ADC, len čítanie) → riadky (hodnoty dimenzií…, hodnoty metrík…) ako text.
    `equals` = filter dimenzia → presná hodnota (napr. {"sessionSourceMedium": "google / cpc"}).
    `any_of` = filter dimenzia → ktorákoľvek z hodnôt (napr. {"eventName": ["generate_lead", "phone_call"]}).
    `meta`: ak je zadaný, doplní sa doň metadata odpovede (currencyCode, timeZone)."""
    token = ga4_token()
    rows, offset, limit = [], 0, 100000
    while True:
        body = {"dateRanges": [{"startDate": start, "endDate": end}],
                "dimensions": [{"name": d} for d in dimensions], "metrics": [{"name": m} for m in metrics],
                "limit": limit, "offset": offset}
        expressions = [{"filter": {"fieldName": k, "stringFilter": {"matchType": "EXACT", "value": v}}}
                       for k, v in (equals or {}).items()]
        expressions += [{"filter": {"fieldName": k, "inListFilter": {"values": list(v)}}} for k, v in (any_of or {}).items()]
        if expressions:
            body["dimensionFilter"] = expressions[0] if len(expressions) == 1 else {"andGroup": {"expressions": expressions}}
        req = urllib.request.Request(f"{GA4_DATA}/properties/{property_id}:runReport",
                                     data=json.dumps(body).encode(), headers={
                                         "Authorization": "Bearer " + token, "Content-Type": "application/json",
                                         "x-goog-user-project": QUOTA_PROJECT})
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.load(resp)
        except urllib.error.HTTPError as e:
            raw = e.read().decode(errors="ignore")
            try:
                raw = json.loads(raw)["error"]["message"]
            except Exception:
                raw = raw[:300]
            raise SystemExit(f"GA4 {property_id}: HTTP {e.code}: {raw}")
        if meta is not None:
            meta.update(data.get("metadata", {}))
        for r in data.get("rows", []):
            rows.append(tuple(v["value"] for v in r.get("dimensionValues", [])) + tuple(v["value"] for v in r["metricValues"]))
        offset += limit
        if offset >= data.get("rowCount", 0):
            return rows


def ga4_rows(property_id: str, start: str, end: str) -> list[dict]:
    rows = ga4_report(property_id, start, end, ["hostName", "landingPage", "sessionDefaultChannelGroup"],
                      ["sessions", "transactions", "purchaseRevenue"])
    return [{"host": h, "path": p, "channel": c, "sessions": int(s), "conv": float(t), "revenue": float(v)}
            for h, p, c, s, t, v in rows]


# Hranica slova cez písmená a číslice, nie \b: v názvoch kampaní je podčiarkovník (`s_conv_sk_nonbrand-…`).
NOT_BRAND_RE = re.compile(r"(?<![a-z0-9])(non ?brand|bez (brandu|znacky)|brand excl\w*|excl\w* brand|no brand|"
                          r"without brand)(?![a-z0-9])")


def is_brand_campaign(name: str, brand: list[str]) -> bool:
    folded = fold(name)
    # „nonbrand“, „bez brandu“, „brand excluded“… v názve je opak brandu
    if NOT_BRAND_RE.search(folded):
        return False
    return "brand" in folded or any(fold(b) and fold(b) in folded for b in brand)


def fetch_ads(ga, customer_id: str, start: str, end: str, brand: list[str]) -> dict:
    """CPC po vstupných stránkach (Search bez značky), priemer trhu a AOV v Ads na kontrolu základu tržieb."""
    pages: dict[str, dict] = {}
    query = f"""
        SELECT campaign.name, campaign.advertising_channel_type, landing_page_view.unexpanded_final_url,
               metrics.clicks, metrics.cost_micros, metrics.conversions, metrics.conversions_value
        FROM landing_page_view
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type = 'SEARCH' AND metrics.clicks > 0
    """
    for row in ga.search(customer_id=customer_id, query=query):
        if is_brand_campaign(row.campaign.name, brand):
            continue
        p = pages.setdefault(normalize_path(row.landing_page_view.unexpanded_final_url),
                             {"clicks": 0, "cost": 0.0, "conv": 0.0, "value": 0.0, "campaigns": set()})
        p["clicks"] += row.metrics.clicks
        p["cost"] += row.metrics.cost_micros / 1e6
        p["conv"] += row.metrics.conversions
        p["value"] += row.metrics.conversions_value
        p["campaigns"].add(row.campaign.name)

    market = {"clicks": 0, "cost": 0.0}
    value = conv = 0.0
    query = f"""
        SELECT campaign.name, campaign.advertising_channel_type,
               metrics.clicks, metrics.cost_micros, metrics.conversions, metrics.conversions_value
        FROM campaign
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type IN ('SEARCH', 'SHOPPING', 'PERFORMANCE_MAX')
          AND metrics.clicks > 0
    """
    for row in ga.search(customer_id=customer_id, query=query):
        value += row.metrics.conversions_value
        conv += row.metrics.conversions
        if row.campaign.advertising_channel_type.name == "SEARCH" and not is_brand_campaign(row.campaign.name, brand):
            market["clicks"] += row.metrics.clicks
            market["cost"] += row.metrics.cost_micros / 1e6
    currency = next(iter(ga.search(customer_id=customer_id, query="SELECT customer.currency_code FROM customer")))
    return {"pages": pages, "market_cpc": market["cost"] / market["clicks"] if market["clicks"] else None,
            "market_clicks": market["clicks"], "ads_aov": value / conv if conv else None,
            "currency": currency.customer.currency_code}


def micros(value: dict | None) -> float | None:
    return int(value["amountMicros"]) / 1e6 if value and value.get("amountMicros") else None


def merchant_catalog(mc: str, with_benchmark: bool) -> tuple[list[dict], dict[str, float]]:
    """Produkty z Merchant Center (adresa, titulok, značka, cena) a porovnávacia cena Googlu podľa offer ID."""
    from merchant_api import list_products, report, session  # rovnaký priečinok; service account len pri použití
    s = session()
    products = []
    for p in list_products(s, mc):
        a = p.get("productAttributes", {})
        products.append({"offer_id": p.get("offerId", ""), "link": a.get("link", ""), "title": a.get("title", ""),
                         "brand": a.get("brand") or "", "price": micros(a.get("salePrice")) or micros(a.get("price")),
                         "condition": (a.get("condition") or "").lower(),
                         "product_type": (a.get("productTypes") or [""])[0]})
    benchmark = {}
    if with_benchmark:
        rows = report(s, mc, "SELECT id, offer_id, report_country_code, price, benchmark_price "
                             "FROM price_competitiveness_product_view")
        for row in rows:
            v = row.get("priceCompetitivenessProductView", {})
            if micros(v.get("benchmarkPrice")):
                benchmark[v.get("offerId", "")] = micros(v["benchmarkPrice"])
    return products, benchmark


# ---------- crawl a cenová diagnostika (voliteľné, --crawl) ----------

HREF_RE = re.compile(r"""href\s*=\s*["']([^"'#]+)""", re.I)


def product_lookup(products: list[dict]):
    """Funkcia cesta → produkt z Merchant Center (presná cesta, inak posledná časť cesty)."""
    by_path, by_slug = {}, {}
    for p in products:
        path = normalize_path(p["link"])
        if path == "/":
            continue
        by_path.setdefault(path, p)
        slug = path.rsplit("/", 1)[-1]
        if len(slug) > 3:
            by_slug.setdefault(slug, p)
    return lambda path: by_path.get(path) or by_slug.get(path.rsplit("/", 1)[-1])


def extract_products(html: str, lookup) -> list[dict]:
    """Produkty z feedu v poradí, v akom na ne stránka odkazuje (bez duplicít). Netreba selektor pre každý web:
    produktom je každý odkaz, ktorý vedie na adresu produktu z Merchant Center."""
    found, seen = [], set()
    for href in HREF_RE.findall(html or ""):
        product = lookup(normalize_path(href))
        if product and product["offer_id"] not in seen:
            seen.add(product["offer_id"])
            found.append(product)
    return found


def core_title(title: str) -> str:
    """Titulok bez doplnkov za „|“ (záruka, stav, varianty v Shopify a ClickEshope)."""
    return title.split("|", 1)[0].strip()


def model_tokens(text: str) -> tuple[set[str], set[str]]:
    """Časti titulku s číslom: (písmená aj číslice — model, veľkosť: l14, i5, 64gb; len číslice: 11, 3)."""
    mixed, pure = set(), set()
    for t in fold(core_title(text)).split():
        if any(c.isdigit() for c in t):
            (pure if t.isdigit() else mixed).add(t)
    return mixed, pure


MODEL_FILLER = {"serie", "series", "rada", "rad", "typ", "type", "model", "gen", "generation", "edition"}


def model_line(title: str, brand: str) -> set[str]:
    """Slová za značkou až po prvé číslo — rad a variant modelu („Bosch PowerDrill Pro 18 V“ → powerdrill, pro).
    Bez značky v titulku prázdne (vtedy rozhoduje len číslo modelu). Výplňové slová (séria, typ, gen) sa nerátajú."""
    words = fold(core_title(title)).split()
    brand_words = fold(brand).split() if brand else []
    if not brand_words or brand_words[-1] not in words:
        return set()
    out = set()
    for w in words[words.index(brand_words[-1]) + 1:]:
        if any(c.isdigit() for c in w):
            break
        if w not in MODEL_FILLER:
            out.add(w)
    return out


def match_offers(title: str, brand: str, offers: list[tuple[str, float]]) -> list[float]:
    """Ceny ponúk toho istého produktu (autor: značka a číslo modelu). Titulok ponuky musí mať značku, rad modelu
    za značkou (`model_line`), všetky časti s písmenami aj číslicami (L14, i5, 64GB) a aspoň polovicu samotných
    čísel (Gen 3, iPhone 11 — no „Windows 11“ v ponuke chýbať môže), a nesmie mať variant navyše (Pro, Max,
    Mini…). Bez čísla v titulku sa produkt spárovať nedá. Rad modelu pridaný 19. 10. 2026: pri „LumaDrive P
    Serie 4“ inak prešli aj LumaDrive E a LumaPro Serie 4 (iný, lacnejší model) a medián v AT vyšiel o polovicu nižší."""
    mixed, pure = model_tokens(title)
    if not (mixed or pure):
        return []
    need_pure = len(pure) if not mixed else math.ceil(len(pure) / 2)
    brand_tokens = set(fold(brand).split()) if brand else set()
    ours = set(fold(core_title(title)).split())
    line = model_line(title, brand)
    prices = []
    for offer_title, price in offers:
        tokens = set(fold(offer_title).split())
        if not mixed <= tokens or not brand_tokens <= tokens or len(pure & tokens) < need_pure:
            continue
        if not line <= tokens:          # rad modelu za značkou: LumaDrive P ≠ LumaDrive E ≠ LumaPro
            continue
        if (tokens & VARIANT_WORDS) - ours:
            continue
        prices.append(price)
    return prices


def bare_host(host: str) -> str:
    host = (host or "").lower().strip()
    return host[4:] if host.startswith("www.") else host


def serp_offers(items: list[dict], own_host: str = "") -> list[tuple[str, float]]:
    """Ponuky s cenou zo SERP DataForSEO: produktové bloky (popular_products, shopping) aj organika s cenou.
    Výsledky z webu klienta sa vynechajú (inak by sa porovnával sám so sebou)."""
    own = bare_host(own_host)
    offers = []
    for item in items or []:
        children = item.get("items") if item.get("type") in ("popular_products", "shopping") else [item]
        for child in children or []:
            if not isinstance(child, dict):
                continue
            domain = bare_host(child.get("domain") or "")
            if own and domain and (domain == own or domain.endswith("." + own)):
                continue
            price = (child.get("price") or {}).get("current")
            if price and child.get("title"):
                offers.append((child["title"], float(price)))
    return offers


def price_check(price: float | None, reference: list[float]) -> dict:
    """Naša cena oproti trhu: medián a najlacnejšia ponuka, rozdiel od mediánu, verdikt podľa autora
    (drahší = nad OVERPRICED pri aspoň MIN_OFFERS ponukách)."""
    out = {"n": len(reference), "median": median(reference) if reference else None,
           "cheapest": min(reference) if reference else None, "gap": None, "verdict": "nedostatok dôkazov"}
    if price and out["median"]:
        out["gap"] = price / out["median"] - 1
        if out["n"] >= MIN_OFFERS:
            out["verdict"] = "drahší" if out["gap"] > OVERPRICED else "v poriadku"
    return out


def base_command(argv: list[str]) -> str:
    """Pôvodný príkaz bez platených volieb (aby sa k nemu dali pripojiť tie, ktoré používateľ odsúhlasí)."""
    out, skip = [], False
    for a in argv:
        if skip:
            skip = False
            continue
        if a == "--firecrawl" or a.startswith("--dataforseo="):
            continue
        if a == "--dataforseo":
            skip = True
            continue
        out.append(shlex.quote(a))
    return "python3 scripts/landing_page_priority.py " + " ".join(out)


def paid_recommendation(paid: dict | None, command: str) -> list[str]:
    """Odporúčané platené doplnenie s odhadom ceny. Skript ho NIKDY nespustí sám: používateľ ho musí potvrdiť
    (kolega nemusí mať prístupy ani súhlas s nákladmi)."""
    if not paid or not (paid["js"] or paid["serp"]):
        return []
    lines, flags = [], []
    if paid["js"]:
        access = "" if paid["has_firecrawl"] else " — **chýba FIRECRAWL_API_KEY**, bez neho sa nedá"
        lines.append(f"- **Firecrawl** na {len(paid['js'])} stránok s menej ako {THIN_PRODUCTS} nájdenými produktmi "
                     f"(výpis môže byť načítaný JavaScriptom, alebo ide o rozcestník): ~{len(paid['js']) * FIRECRAWL_COST} "
                     f"kreditov. Prinesie: či je stránka tenká, a jej prvé produkty{access}.")
        lines += [f"  - {u}" for u in paid["js"][:10]]
        if paid["has_firecrawl"]:
            flags.append("--firecrawl")
    if paid["serp"]:
        access = "" if paid["has_dfs"] else " — **chýba DATAFORSEO_LOGIN / DATAFORSEO_PASSWORD**, bez nich sa nedá"
        lines.append(f"- **DataForSEO SERP** na {paid['serp']} produktov stránok „opraviť“ / „nekonvertuje“ bez porovnávacej "
                     f"ceny Googlu (nové, cudzia značka, s číslom modelu): ~{sk_num(paid['serp'] * DFS_COST, 2)} $. "
                     f"Prinesie: ktoré prvé produkty sú drahšie ako trh{access}.")
        if paid["has_dfs"]:
            flags.append(f"--dataforseo {paid['serp']}")
    if flags:
        lines.append(f"\nPo súhlase: `{command} {' '.join(flags)}`")
    return ["## Odporúčané platené doplnenie (spustiť len po potvrdení)\n"] + lines


def thin_verdict(count: int | None, rendered: bool) -> str | None:
    """Tenká stránka: 1–2 produkty. Nula produktov je tenká len po vykreslení JavaScriptu; bez neho môže ísť
    o výpis, ktorý sa načítava až v prehliadači."""
    if count is None:
        return None
    if 0 < count < THIN_PRODUCTS or (count == 0 and rendered):
        return "tenká"
    return None


class Crawler:
    """Stiahne kategóriu: Shopify JSON kolekcie, inak HTML; pri JS výpise (pod THIN_PRODUCTS produktov)
    voliteľne Firecrawl. Rešpektuje robots.txt, medzi požiadavkami CRAWL_PAUSE."""

    def __init__(self, render: bool):
        import requests
        self.http = requests.Session()
        self.http.headers["User-Agent"] = USER_AGENT
        self.render = render and bool(os.environ.get("FIRECRAWL_API_KEY"))
        self.robots: dict[str, object] = {}
        self.used = {"html": 0, "shopify": 0, "firecrawl": 0}
        self.js_suspects: list[str] = []    # stránky, kde by vykreslenie JS mohlo nájsť produkty (bez --firecrawl)

    def allowed(self, url: str) -> bool:
        from urllib.robotparser import RobotFileParser
        host = "{0.scheme}://{0.netloc}".format(urlsplit(url))
        if host not in self.robots:
            rp = RobotFileParser()
            try:
                r = self.http.get(host + "/robots.txt", timeout=CRAWL_TIMEOUT)
                rp.parse(r.text.splitlines() if r.ok else [])
            except Exception:
                rp.parse([])
            self.robots[host] = rp
        return self.robots[host].can_fetch(USER_AGENT, url)

    def get(self, url: str):
        time.sleep(CRAWL_PAUSE)
        try:
            return self.http.get(url, timeout=CRAWL_TIMEOUT)
        except Exception:
            return None

    def page(self, url: str, lookup) -> dict:
        if not self.allowed(url):
            return {"count": None, "products": [], "source": None, "note": "robots.txt zakazuje"}
        if "/collections/" in url:                      # Shopify: produkty v predvolenom radení kolekcie
            r = self.get(url.rstrip("/") + f"/products.json?limit={SHOPIFY_LIMIT}")
            if r is not None and r.ok and "json" in r.headers.get("content-type", ""):
                handles = [p.get("handle", "") for p in r.json().get("products", [])]
                found = [lookup("/" + h) for h in handles]
                self.used["shopify"] += 1
                return {"count": len(handles), "products": [p for p in found if p], "source": "shopify",
                        "note": f"{SHOPIFY_LIMIT}+" if len(handles) >= SHOPIFY_LIMIT else ""}
        r = self.get(url)
        found = extract_products(r.text, lookup) if r is not None and r.ok else []
        source, note = ("html", "") if r is not None and r.ok else (None, f"HTTP {r.status_code if r is not None else '—'}")
        if source:
            self.used["html"] += 1
        if len(found) < THIN_PRODUCTS:
            if not self.render:
                self.js_suspects.append(url)
            else:
                html = firecrawl_html(url)
                if html is not None:
                    self.used["firecrawl"] += 1
                    rendered = extract_products(html, lookup)
                    return {"count": len(rendered), "products": rendered, "source": "firecrawl", "note": ""}
        return {"count": len(found) if source else None, "products": found, "source": source, "note": note}


def firecrawl_html(url: str) -> str | None:
    """Stránka vykreslená v prehliadači cez Firecrawl API (míňa kredity, len pri podozrení na JS výpis)."""
    import requests
    try:
        r = requests.post(FIRECRAWL_URL, timeout=90, headers={"Authorization": "Bearer " + os.environ["FIRECRAWL_API_KEY"]},
                          json={"url": url, "formats": ["rawHtml"], "onlyMainContent": False})
        data = r.json().get("data") or {}
        return data.get("rawHtml") if r.ok else None
    except Exception as error:
        print(f"  Firecrawl {url}: {str(error)[:120]}", file=sys.stderr)
        return None


def dfs_serp(keyword: str, geo: str, lang: str) -> list[dict] | None:
    """SERP Google cez DataForSEO (live advanced, hĺbka 20). ~0,002 $ za volanie."""
    import requests
    for attempt in range(2):                     # chyby vyhľadávača DataForSEO (50000) bývajú dočasné
        try:
            r = requests.post(DFS_SERP_URL, timeout=90,
                              auth=(os.environ["DATAFORSEO_LOGIN"], os.environ["DATAFORSEO_PASSWORD"]),
                              json=[{"keyword": keyword[:200], "location_code": GEO[geo], "language_code": lang,
                                     "device": "desktop", "depth": 20}])
            task = (r.json().get("tasks") or [{}])[0]
            result = (task.get("result") or [None])[0]
            if result is not None:               # aj „partial results“ výsledok má, berie sa
                return result.get("items") or []
            message = task.get("status_message", r.status_code)
        except Exception as error:
            message = str(error)[:120]
        if attempt == 0:
            time.sleep(3)
    print(f"  DataForSEO {keyword[:40]}: {message}", file=sys.stderr)
    return None


def serp_worth_it(product: dict, own_brand: list[str]) -> bool:
    """Má zmysel platiť SERP? Nový tovar, cudzia značka (vlastnú nikto iný nepredáva) a číslo modelu v titulku
    (bez neho sa ponuky spárovať nedajú)."""
    if product.get("condition") not in (None, "", "new"):
        return False
    brand = fold(product.get("brand") or "")
    if brand and any(fold(b) and (fold(b) in brand or brand in fold(b)) for b in own_brand):
        return False
    return any(model_tokens(product["title"]))


def diagnose(page: dict, benchmark: dict, geo: str, lang: str, budget: dict, own_brand: list[str] = ()) -> list[dict]:
    """Prvých DIAG_TOP produktov stránky oproti trhu: porovnávacia cena Googlu (Merchant Center), inak SERP
    DataForSEO — len pri --dataforseo (platené, zostáva rozpočet volaní) a len pri produktoch, kde má SERP zmysel.
    Bez --dataforseo dostanú také produkty `serp_candidate`, aby výstup vedel odporučiť platené doplnenie."""
    rows = []
    for pos, product in enumerate(page.get("first_products", [])[:DIAG_TOP], 1):
        row = {"pos": pos, "offer_id": product["offer_id"], "title": product["title"], "price": product["price"],
               "benchmark": benchmark.get(product["offer_id"]), "source": None, "serp_candidate": False}
        if row["benchmark"] and product["price"]:
            # Porovnávacia cena Googlu je jedno číslo za trh (nie zoznam ponúk), prah počtu ponúk neplatí.
            gap = product["price"] / row["benchmark"] - 1
            row.update(n=None, median=row["benchmark"], cheapest=None, gap=gap, source="Google",
                       verdict="drahší" if gap > OVERPRICED else "v poriadku")
        elif product.get("condition") not in (None, "", "new"):
            # SERP mieša nové kusy s použitými a ponuka nehovorí stav: porovnanie by klamalo, kredity sa šetria
            row.update(n=None, median=None, cheapest=None, gap=None, verdict=f"neporovnateľné ({product['condition']})")
        elif not serp_worth_it(product, own_brand):
            row.update(n=None, median=None, cheapest=None, gap=None, verdict="nedá sa spárovať")
        elif budget["left"] <= 0 or geo not in GEO or lang not in LANG:
            row["serp_candidate"] = True
        else:
            title = core_title(product["title"])
            keyword = title if fold(product["brand"]) in fold(title) else f"{product['brand']} {title}".strip()
            items = dfs_serp(keyword, geo, lang)
            budget["left"] -= 1
            budget["used"] += 1
            if items is not None:
                row.update(price_check(product["price"], match_offers(product["title"], product["brand"],
                                                                      serp_offers(items, page["host"]))), source="SERP")
        if not row.get("verdict"):    # bez porovnávacej ceny a bez SERP (nevyžiadané, chyba alebo vyčerpaný limit)
            row.update(n=None, median=None, cheapest=None, gap=None, verdict="neoverené")
        rows.append(row)
    return rows


def kp_ideas(client, customer_id: str, url: str | None, geo: str, lang: str,
             keywords: list[str] | None = None) -> list[dict]:
    """Nápady Keyword Plannera z adresy stránky, zo slov, alebo z oboch (nový e-shop nemá vždy adresu kategórie)."""
    svc = client.get_service("KeywordPlanIdeaService")
    req = client.get_type("GenerateKeywordIdeasRequest")
    req.customer_id = customer_id
    req.language = f"languageConstants/{LANG[lang]}"
    req.geo_target_constants.append(f"geoTargetConstants/{GEO[geo]}")
    req.include_adult_keywords = False
    req.keyword_plan_network = client.enums.KeywordPlanNetworkEnum.GOOGLE_SEARCH
    if url and keywords:
        req.keyword_and_url_seed.url = url
        req.keyword_and_url_seed.keywords.extend(keywords)
    elif keywords:
        req.keyword_seed.keywords.extend(keywords)
    else:
        req.url_seed.url = url
    req.historical_metrics_options.include_average_cpc = True  # bez toho average_cpc_micros chodí 0
    req.page_size = 200
    for attempt in range(KP_RETRIES):
        try:
            out = []
            for idea in svc.generate_keyword_ideas(request=req):
                m = idea.keyword_idea_metrics
                out.append({"text": idea.text, "volume": m.avg_monthly_searches or 0,
                            "cpc": (m.average_cpc_micros or 0) / 1e6})
                if len(out) >= 200:
                    break
            return out
        except GoogleAdsException as e:
            quota = any(err.error_code.quota_error for err in e.failure.errors)
            if not quota or attempt == KP_RETRIES - 1:
                raise
            time.sleep(10 * (attempt + 1))
    return []


def config_ids(customer_id: str, path: Path | None = None) -> dict:
    """GA4 property a Merchant Center účtu z polí `ga4_property` a `merchant_id` v daily-check-config.json."""
    try:
        accounts = json.loads((path or ACCOUNTS_PATH).read_text(encoding="utf-8")).get("accounts", [])
    except (OSError, ValueError):
        return {}
    account = next((a for a in accounts if str(a.get("customer_id")) == str(customer_id)), {})
    return {key: str(account[field]) for key, field in (("ga4", "ga4_property"), ("merchant", "merchant_id"))
            if account.get(field)}


def hub_ids(client_key: str, customer_id: str) -> dict:
    """GA4 property a Merchant Center klienta: najprv polia účtu v daily-check-config.json (`ga4_property`,
    `merchant_id`), čo chýba, z registra (pri viacerých trhoch podľa trhu účtu)."""
    out = config_ids(customer_id)
    if len(out) == 2 or not HUB_PATH.exists():
        return out
    import yaml
    hub = yaml.safe_load(HUB_PATH.read_text(encoding="utf-8")) or {}
    for entry in hub.values():
        if not isinstance(entry, dict):
            continue
        accounts = entry.get("google_ads") or []
        match = next((a for a in accounts if str(a.get("id")) == customer_id), None)
        if not match:
            continue
        market = match.get("trh")
        for key in ("ga4", "merchant"):
            value = entry.get(key)
            if isinstance(value, dict):
                value = value.get(market)
            if value and key not in out:
                out[key] = str(value)
        return out
    return out


# ---------- výstup ----------

def money(x: float | None, cur: str, decimals: int = 2) -> str:
    return "—" if x is None else f"{sk_num(x, decimals)} {cur}"


def pct(x: float | None, decimals: int = 1) -> str:
    return "—" if x is None else f"{sk_num(x * 100, decimals)} %"


def page_row(p: dict, cur: str, roas: float) -> str:
    source = CPC_SOURCE.get(p["cpc_source"], "")
    sure = "" if p["certain"] is None else ("✓" if p["certain"] else "?")
    r = ads_roas(p)
    conflict = ads_conflict(p, roas)
    note = [f"⚠️ {conflict}"] if conflict else []
    if "products_on_page" in p:
        count = p["products_on_page"]
        note.append(f"produkty {'?' if count is None else count}{p['crawl_note'] and ' ' + p['crawl_note']}")
    if p.get("verdict_before"):
        note.append(f"pred crawlom: {p['verdict_before']}")
    if p.get("kp_volume"):
        note.append(f"KP hľadanosť {sk_num(p['kp_volume'])}/mes.")
    if p.get("ads_clicks"):
        note.append(f"Search {sk_num(p['ads_clicks'])} klik.")
    if p["verdict"] in ("opraviť", "vynechať") and p["required_cr"]:
        note.append(f"potrebné CR {pct(p['required_cr'])}")
    return (f"| {cell(p['path'])} | {sk_num(p['sessions'])} | {sk_num(p['conv'])} | {pct(p['cr'])} "
            f"| {pct(p['cr_all'])} | {money(p['aov'], cur, 0)} | {money(p['max_cpc'], cur)} "
            f"| {money(p['cpc'], cur)} {source} | {money(p['headroom'], cur)} "
            f"| {'—' if r is None else sk_num(r * 100) + ' %'} | {p['verdict']} {sure} | {'; '.join(note)} |")


def print_report(r: dict, top: int) -> None:
    cur, pages = r["currency"], r["pages"]
    print(f"# Prioritizácia vstupných stránok pre Search — {r['name']}\n")
    print(f"Okno {r['start']} – {r['end']} · relácie: **{r['channel_label']}** · cieľ ROAS **{sk_num(r['roas'] * 100)} %** "
          f"(PNO {sk_num(100 / r['roas'], 1)} %) · verdikt od {sk_num(r['min_conv'])} nákupov na stránku\n")
    s = r["stats"]
    print(f"- Stránok v GA4: {s['ga4_pages']}, vyradené produkty (Merchant Center): {s['excluded_product']}, "
          f"podľa pravidiel: {s['excluded_rule']}, hodnotené: {len(pages)} (z toho s ≥ {r['min_conv']} nákupmi: {r['ref']['rated']}).")
    print(f"- Merchant Center: {r['merchant_note']}")
    print(f"- CPC trhu (Search bez značky, {sk_num(r['market_clicks'])} klik.): {money(r['market_cpc'], cur)}; "
          f"Keyword Planner: {r['kp_note']}.")
    if r["ref"]["cr_median"] is not None:
        print(f"- CR hodnotených stránok: medián {pct(r['ref']['cr_median'])}, horná štvrtina {pct(r['ref']['cr_ref'])} "
              f"(hranica „opraviť“), medián relácií {sk_num(r['ref']['sessions_median'])}.")
    if r["aov_check"]:
        print(f"- {r['aov_check']}")
    if r["crawl_note"]:
        print(f"- Crawl: {r['crawl_note']}.")
    if r["ref"]["rated"] < FEW_RATED:
        longer = ("dlhším oknom (`--days 180`)" if r["days"] < 180 else
                  f"nižším prahom (`--min-conv 5`, verdikty potom častejšie s „?“)")
        print(f"- ⚠️ Stránok s aspoň {sk_num(r['min_conv'])} nákupmi: {r['ref']['rated']}. Na viac verdiktov spusti "
              f"s {longer} alebo zúž výber na hlavné kategórie (`--include`).")
    print()

    counts = {v: sum(1 for p in pages if p["verdict"] == v) for v in VERDICT_ORDER}
    print("| Verdikt | " + " | ".join(VERDICT_ORDER) + " |")
    print("|---|" + "---|" * len(VERDICT_ORDER))
    print("| Stránok | " + " | ".join(str(counts[v]) for v in VERDICT_ORDER) + " |\n")

    shown = [p for p in pages if p["verdict"] not in ("málo dát",)]
    shown.sort(key=lambda p: (VERDICT_ORDER.index(p["verdict"]),
                              -(p["headroom"] if p["headroom"] is not None else -1e9), -p["sessions"]))
    print("## Stránky s verdiktom\n")
    print("| Stránka | Relácie | Nákupy | CR | CR všetky | AOV | maxCPC | CPC (zdroj) | Rezerva | ROAS Ads | Verdikt | Pozn. |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|")
    for p in shown[:top]:
        print(page_row(p, cur, r["roas"]))
    if len(shown) > top:
        print(f"\n… a ďalších {len(shown) - top} (celý zoznam v --csv).")

    diagnosed = [p for p in shown if p.get("diag")]
    if diagnosed:
        print(f"\n## Ceny prvých produktov (opraviť / nekonvertuje)\n")
        print(f"Poradie zo živej stránky v predvolenom radení. Trh: porovnávacia cena Googlu z Merchant Center, inak "
              f"medián zhodných ponúk zo SERP (značka aj číslo modelu v titulku). Drahší = nad "
              f"{OVERPRICED * 100:.0f} % od trhu; pri SERP aspoň {MIN_OFFERS} ponuky.\n")
        for p in diagnosed:
            rows = p["diag"]
            pricey = sum(1 for d in rows if d["verdict"] == "drahší")
            print(f"### {p['path']} — drahších {pricey} z {len(rows)}\n")
            print("| # | Produkt | Naša cena | Trh | Zdroj | Najlacnejšia | Ponúk | Rozdiel | Verdikt |")
            print("|---:|---|---:|---:|---|---:|---:|---:|---|")
            for d in rows:
                gap = "—" if d.get("gap") is None else f"{d['gap'] * 100:+.0f} %".replace("-", "−")
                print(f"| {d['pos']} | {cell(d['title'][:60])} | {money(d['price'], cur)} | {money(d.get('median'), cur)} "
                      f"| {d.get('source') or '—'} | {money(d.get('cheapest'), cur)} "
                      f"| {'—' if d.get('n') is None else d['n']} | {gap} | {d['verdict']} |")
            print()

    recommendation = paid_recommendation(r.get("paid"), r.get("command", ""))
    if recommendation:
        print("\n".join(recommendation) + "\n")

    low = sorted([p for p in pages if p["verdict"] == "málo dát"], key=lambda p: -p["sessions"])
    if low:
        print(f"\n## Málo dát ({len(low)} stránok, najnavštevovanejšie)\n")
        for p in low[:10]:
            print(f"- {p['path']}: relácie {sk_num(p['sessions'])}, nákupy {sk_num(p['conv'])}")
    print("\n✓ = verdikt platí aj na okraji 90 % intervalu CR; ? = pri tomto počte nákupov by mohla patriť inam. "
          "CPC: stránka = reálne CPC Search kampaní bez značky, KP = Keyword Planner, trh = priemer Search bez značky. "
          f"ROAS Ads = hodnota konverzií / náklady Search bez značky na kliky na stránku (od {MIN_ADS_CONV} konverzií); "
          "Ads pripíše aj nákup v neskoršej relácii, GA4 len v relácii, ktorá na stránke začala. "
          "„⚠️ Ads nad cieľom“ = GA4 stránku podhodnocuje (typicky drahý tovar s dlhým rozhodovaním): rozhoduje ROAS Ads. "
          "Bez crawlu: tenké stránky (pod ~3 produkty) ani poradie prvých produktov skript nekontroluje.")


def write_csv(path: str, r: dict) -> None:
    cols = ["url", "sessions", "conversions", "CR", "CR_all", "revenue", "AOV", "target_ROAS", "maxCPC", "avgCPC",
            "cpc_source", "headroom", "verdict", "certain", "required_CR", "kp_volume", "ads_clicks", "ads_ROAS",
            "ads_conflict", "ads_campaigns", "products_on_page", "crawl_source"]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(cols)
        for p in r["pages"]:
            w.writerow([f"https://{p['host']}{p['path']}" if p["host"] else p["path"], p["sessions"], round(p["conv"], 2),
                        round(p["cr"], 5), round(p["cr_all"], 5), round(p["revenue"], 2),
                        round(p["aov"], 2) if p["aov"] else "", r["roas"],
                        round(p["max_cpc"], 3) if p["max_cpc"] is not None else "",
                        round(p["cpc"], 3) if p["cpc"] else "", CPC_SOURCE.get(p["cpc_source"], ""),
                        round(p["headroom"], 3) if p["headroom"] is not None else "", p["verdict"],
                        "" if p["certain"] is None else int(p["certain"]),
                        round(p["required_cr"], 5) if p["required_cr"] else "", p.get("kp_volume", ""),
                        p.get("ads_clicks", ""), round(ads_roas(p), 3) if ads_roas(p) is not None else "",
                        ads_conflict(p, r["roas"]) or "", ", ".join(sorted(p.get("ads_campaigns", []))),
                        p.get("products_on_page", ""), p.get("crawl_source") or ""])
    diag = [(p, d) for p in r["pages"] for d in p.get("diag", [])]
    if diag:
        path2 = re.sub(r"(\.csv)?$", "_produkty.csv", path, count=1)
        with open(path2, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["url", "product_id", "position", "title", "your_price", "market_price", "market_source",
                        "cheapest_market_price", "price_gap_pct", "evidence_count", "price_verdict"])
            for p, d in diag:
                w.writerow([f"https://{p['host']}{p['path']}", d["offer_id"], d["pos"], d["title"], d["price"],
                            d.get("median") or "", d.get("source") or "", d.get("cheapest") or "",
                            round(d["gap"], 4) if d.get("gap") is not None else "", d.get("n") or "", d["verdict"]])
        print(f"CSV produktov: {path2}", file=sys.stderr)


# ---------- beh ----------

# ---------- nový e-shop bez dát v GA4 (--new-shop) ----------

def required_cr(cpc: float | None, roas: float, aov: float | None) -> float | None:
    """Miera konverzie, pri ktorej klik za `cpc` pri hodnote objednávky `aov` plní cieľ ROAS."""
    return cpc * roas / aov if cpc and aov else None


def type_label(product_type: str, level: int = 0) -> str:
    """`product_type` z feedu ako „A > B > C“; level > 0 ho skráti na prvých N úrovní."""
    parts = [x.strip() for x in (product_type or "").split(">") if x.strip()]
    return " > ".join(parts[:level] if level > 0 else parts)


def catalog_categories(products: list[dict], level: int = 0, factor: float = 1.0) -> tuple[list[dict], int]:
    """Kategórie z produktov Merchant Center: počet produktov a medián ceny ako odhad AOV.
    Vracia (kategórie od najväčšej, počet produktov bez `product_type` alebo bez ceny)."""
    groups: dict[str, list[float]] = {}
    skipped = 0
    for p in products:
        label = type_label(p.get("product_type") or "", level)
        if not label or not p.get("price") or p["price"] <= 0:
            skipped += 1
            continue
        groups.setdefault(label, []).append(p["price"] * factor)
    cats = [{"name": name, "seed": name.split(" > ")[-1], "url": None, "products": len(prices),
             "aov": median(prices), "price_min": min(prices), "price_max": max(prices)}
            for name, prices in groups.items()]
    return sorted(cats, key=lambda c: (-c["products"], c["name"])), skipped


def parse_number(text: str) -> float | None:
    """Číslo v slovenskom aj anglickom zápise („1 234,50“, „1234.5“); prázdne = None."""
    cleaned = (text or "").replace("\xa0", "").replace(" ", "").replace(",", ".")
    try:
        return float(cleaned) if cleaned else None
    except ValueError:
        return None


def read_categories(path: str, catalog: list[dict], factor: float = 1.0) -> list[dict]:
    """Kategórie z CSV (`kategoria;url;aov;seed`, oddeľovač ; alebo ,). AOV z CSV má prednosť; keď chýba,
    berie sa medián ceny rovnomennej kategórie z feedu. Počet produktov len z feedu (inak None)."""
    text = Path(path).read_text(encoding="utf-8-sig")
    reader = csv.DictReader(text.splitlines(), delimiter=";" if text.splitlines()[0].count(";") else ",")
    by_name = {fold(c["name"]): c for c in catalog}
    out = []
    for row in reader:
        row = {fold(k or "").strip(): (v or "").strip() for k, v in row.items()}
        name = row.get("kategoria") or row.get("category") or ""
        if not name:
            continue
        feed = by_name.get(fold(name))
        aov = parse_number(row.get("aov", ""))
        out.append({"name": name, "url": row.get("url") or None,
                    "seed": row.get("seed") or name.split(" > ")[-1],
                    "products": feed["products"] if feed else None,
                    "aov": aov * factor if aov else (feed["aov"] if feed else None),
                    "aov_source": "CSV" if aov else ("feed" if feed else None)})
    return out


def seed_keywords(seed: str) -> list[str]:
    """Seed pre Keyword Planner z názvu kategórie: „Tmely, akryláty a silikóny“ rozdelí na samostatné slová,
    lebo celý názov nikto nehľadá."""
    return [part.strip() for part in re.split(r"[,;/]", seed or "") if part.strip()][:5]


def classify_new_shop(cats: list[dict], roas: float, ref_cr: float | None = None) -> list[dict]:
    """Verdikt kategórie podľa potrebného CR. S `ref_cr` rovnaké pásma ako hlavný režim (maxCPC = ref × AOV / ROAS
    oproti CPC), bez neho pracovné pásma NEW_SHOP_*. Mení kategórie na mieste a vracia ich zoradené."""
    build = ref_cr / BUILD_RATIO if ref_cr else NEW_SHOP_BUILD_CR
    edge = ref_cr / EDGE_RATIO if ref_cr else NEW_SHOP_EDGE_CR
    for c in cats:
        c["required_cr"] = need = required_cr(c.get("cpc"), roas, c.get("aov"))
        c["max_cpc"] = ref_cr * c["aov"] / roas if ref_cr and c.get("aov") else None
        if c.get("products") is not None and c["products"] < THIN_PRODUCTS:
            c["verdict"] = "tenká"
        elif need is None:
            c["verdict"] = "bez CPC" if c.get("asked") else "neoverené"
        elif need > NEW_SHOP_AOV_SUSPECT:
            c["verdict"] = "over AOV"
        elif need <= build:
            c["verdict"] = "postaviť"
        elif need <= edge:
            c["verdict"] = "hranica"
        else:
            c["verdict"] = "vynechať"
    return sorted(cats, key=lambda c: (NEW_SHOP_ORDER.index(c["verdict"]),
                                       c["required_cr"] if c["required_cr"] is not None else 9, c["name"]))


def print_new_shop(r: dict) -> None:
    cur, roas, ref = r["currency"], r["roas"], r["ref_cr"]
    print(f"# Kategórie pre Search: nový e-shop bez dát v GA4 ({r['name']})\n")
    print(f"Cieľ ROAS {sk_num(roas * 100, 0)} % (PNO {sk_num(100 / roas, 1)} %) · kategórie: {r['source']} · "
          f"CPC: Keyword Planner ({r['geo']}, {r['lang']}) · {r['kp_note']}\n")
    print("Potrebné CR = CPC × cieľový ROAS / AOV: akú mieru konverzie musí kategória dosiahnuť, aby klik plnil cieľ. "
          "AOV je medián ceny produktov vo feede alebo hodnota z CSV (odhad), GA4 sa nepoužilo.\n")
    if ref:
        print(f"Verdikt oproti očakávanej miere konverzie {pct(ref, 2)} ({r['ref_source'] or 'zdroj neuvedený, doplň ho'}): "
              f"postaviť do {pct(ref / BUILD_RATIO, 2)}, hranica do {pct(ref / EDGE_RATIO, 2)}.\n")
    else:
        print(f"⚠️ Bez --ref-cr: verdikt podľa pracovných pásiem (postaviť do {pct(NEW_SHOP_BUILD_CR)}, hranica do "
              f"{pct(NEW_SHOP_EDGE_CR)}). Pásma sú predpoklad, nie meranie; s očakávanou mierou konverzie od klienta "
              "alebo zo sesterského e-shopu zadaj --ref-cr.\n")
    print("| Kategória | Produktov | AOV (odhad) | CPC | Hľadanosť/mes. | Potrebné CR | maxCPC | Verdikt |")
    print("|---|---:|---:|---:|---:|---:|---:|---|")
    for c in r["categories"]:
        products = "—" if c.get("products") is None else sk_num(c["products"], 0)
        volume = sk_num(c["volume"], 0) if c.get("volume") else "—"
        print(f"| {c['name']} | {products} | {money(c.get('aov'), cur)} | {money(c.get('cpc'), cur)} | {volume} | "
              f"{pct(c.get('required_cr'), 2)} | {money(c.get('max_cpc'), cur)} | {c['verdict']} |")
    counts = {v: sum(1 for c in r["categories"] if c["verdict"] == v) for v in NEW_SHOP_ORDER}
    print("\nSpolu: " + ", ".join(f"{v} {n}" for v, n in counts.items() if n) + ".")
    for note in r["notes"]:
        print(f"- {note}")
    print("\nČo výstup nehovorí:")
    print("- Či kategória konvertovať bude. Potrebné CR je latka, nie prognóza; nízka latka znamená len to, že klik "
          "je oproti hodnote objednávky lacný.")
    print("- AOV z mediánu ceny podhodnocuje kategórie, kde sa kupuje viac kusov, a nadhodnocuje tie, kde sa predávajú "
          "hlavne lacnejšie varianty.")
    print("- CPC z Keyword Plannera je odhad trhu; seed z názvu kategórie vracia aj voľnejšie súvisiace slová.")
    print("- Po 4–8 týždňoch kampaní spusti skript bez --new-shop: s nákupmi v GA4 nahradí odhad skutočným CR a AOV.")


def run_new_shop(args, account: dict, roas: float, brand: list[str], geo: str, lang: str, mc: str | None) -> int:
    """Režim --new-shop: kategórie z feedu alebo z CSV, CPC z Keyword Plannera, potrebné CR a verdikt."""
    if geo not in GEO or lang not in LANG:
        print("Režim --new-shop potrebuje Keyword Planner: zadaj --geo a --lang (napr. --geo SK --lang sk).")
        return 1
    ref_cr = args.ref_cr / 100 if args.ref_cr else None
    notes, catalog, skipped = [], [], 0
    if mc:
        try:
            print(f"Merchant Center {mc}…", file=sys.stderr)
            products, _ = merchant_catalog(mc, with_benchmark=False)
            catalog, skipped = catalog_categories(products, args.type_level, args.revenue_factor)
            if skipped:
                notes.append(f"{skipped} produktov vo feede nemá `product_type` alebo cenu a do kategórií nevstúpilo.")
        except (SystemExit, Exception) as error:
            notes.append(f"Merchant Center {mc} sa nepodarilo načítať ({str(error).splitlines()[0][:120]}).")
    if args.categories:
        cats = read_categories(args.categories, catalog, args.revenue_factor)
        source = f"{args.categories} ({len(cats)})"
        missing = [c["name"] for c in cats if not c.get("aov")]
        if missing:
            notes.append("Bez AOV (doplň stĺpec aov alebo `product_type` vo feede): " + ", ".join(missing[:8]) + ".")
    else:
        cats, source = catalog, f"Merchant Center {mc}, product_type ({len(catalog)})"
    if not cats:
        print("Žiadne kategórie: zadaj --merchant (produkty s `product_type` a cenou) alebo --categories súbor.csv "
              "s hlavičkou kategoria;url;aov;seed.")
        return 1

    client = build_client(account.get("login_customer_id") or args.login_customer_id)
    ga = client.get_service("GoogleAdsService")
    currency = next(iter(ga.search(customer_id=account["customer_id"],
                                   query="SELECT customer.currency_code FROM customer"))).customer.currency_code
    need = [c for c in cats if c.get("aov") and (c.get("products") is None or c["products"] >= THIN_PRODUCTS)]
    todo = need[:args.kp] if args.kp > 0 else []
    done = 0
    for i, c in enumerate(todo):
        print(f"Keyword Planner {i + 1}/{len(todo)} {c['name']}…", file=sys.stderr)
        try:
            ideas = kp_ideas(client, account["customer_id"], c.get("url"), geo, lang,
                             keywords=None if c.get("url") else seed_keywords(c["seed"]))
            c["cpc"], c["volume"] = kp_cpc(ideas, brand)
            c["asked"] = True
            done += 1
        except GoogleAdsException as error:
            notes.append(f"Keyword Planner pre „{c['name']}“ zlyhal: {error.failure.errors[0].message[:100]}")
        if i < len(todo) - 1:
            time.sleep(KP_PAUSE)
    kp_note = f"doplnených {done} z {len(need)} kategórií"
    if len(need) > len(todo):
        notes.append(f"{len(need) - len(todo)} kategórií ostalo bez CPC pre limit --kp {args.kp}; zvýš ho alebo zúž "
                     "kategórie cez --type-level či --categories.")
    suspect = [c["name"] for c in cats if c.get("cpc") and c.get("aov")
               and required_cr(c["cpc"], roas, c["aov"]) > NEW_SHOP_AOV_SUSPECT]
    if suspect:
        notes.append("„over AOV“: cena vo feede je zrejme jednotková (za meter, kus) a ako hodnota objednávky nesedí. "
                     "Skutočnú priemernú objednávku týchto kategórií zisti od klienta a zadaj v --categories "
                     "(stĺpec aov): " + ", ".join(suspect[:8]) + ".")
    if not brand:
        notes.append("Brand nie je zadaný (--brand), CPC môže obsahovať aj brandové slová.")
    result = {"name": account.get("name") or account["customer_id"], "currency": currency, "roas": roas,
              "ref_cr": ref_cr, "ref_source": args.ref_cr_source, "source": source, "geo": geo, "lang": lang,
              "kp_note": kp_note, "notes": notes, "categories": classify_new_shop(cats, roas, ref_cr)}
    print_new_shop(result)
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["kategoria", "url", "produktov", "aov", "cpc", "hladanost", "potrebne_cr", "max_cpc", "verdikt"])
            for c in result["categories"]:
                w.writerow([c["name"], c.get("url") or "", c.get("products") if c.get("products") is not None else "",
                            *(("" if c.get(k) is None else round(c[k], 4)) for k in ("aov", "cpc")),
                            c.get("volume") or "", "" if c["required_cr"] is None else round(c["required_cr"], 5),
                            "" if c["max_cpc"] is None else round(c["max_cpc"], 4), c["verdict"]])
        print(f"\nCSV: {args.csv}", file=sys.stderr)
    if args.json:
        Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def main() -> int:
    parser = argparse.ArgumentParser(description="Prioritizácia vstupných stránok pre Search (GA4 + Google Ads)")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--client")
    target.add_argument("--customer-id")
    parser.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    goal = parser.add_mutually_exclusive_group()
    goal.add_argument("--goal-roas", type=float, help="cieľ ROAS v %%")
    goal.add_argument("--pno", type=float, help="cieľové PNO v %%")
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--channel", choices=list(CHANNELS), default="search")
    parser.add_argument("--min-conv", type=float, default=MIN_CONV)
    parser.add_argument("--kp", type=int, default=25)
    parser.add_argument("--geo")
    parser.add_argument("--lang")
    parser.add_argument("--ga4-property")
    parser.add_argument("--merchant")
    parser.add_argument("--no-merchant", action="store_true")
    parser.add_argument("--include")
    parser.add_argument("--exclude")
    parser.add_argument("--revenue-factor", type=float, default=1.0)
    parser.add_argument("--crawl", action="store_true")
    parser.add_argument("--crawl-max", type=int, default=60)
    parser.add_argument("--firecrawl", action="store_true", help="PLATENÉ: vykresliť JS výpis cez Firecrawl")
    parser.add_argument("--dataforseo", type=int, default=0, metavar="N",
                        help="PLATENÉ: najviac N volaní DataForSEO SERP na ceny (0 = nie)")
    parser.add_argument("--new-shop", action="store_true", help="nový e-shop bez GA4: potrebné CR po kategóriách")
    parser.add_argument("--ref-cr", type=float, help="očakávaná miera konverzie v %% (len --new-shop)")
    parser.add_argument("--ref-cr-source", help="odkiaľ je --ref-cr (klient, sesterský e-shop…), ide do výstupu")
    parser.add_argument("--categories", help="CSV kategoria;url;aov;seed (len --new-shop)")
    parser.add_argument("--type-level", type=int, default=0, help="koľko úrovní product_type (0 = všetky)")
    parser.add_argument("--brand", action="append", default=[], help="brand na vyradenie z CPC (opakovateľné)")
    parser.add_argument("--top", type=int, default=40)
    parser.add_argument("--csv")
    parser.add_argument("--json")
    args = parser.parse_args()

    if not (args.goal_roas or args.pno):
        print("Zadaj cieľ: --goal-roas <v %> alebo --pno <v %> (z briefu klienta, blok „Cieľová CPA / ROAS“).")
        return 1
    roas = args.goal_roas / 100 if args.goal_roas else 100 / args.pno

    kw_config = load_json(KW_CONFIG_PATH).get("clients", {})
    if args.client:
        account = next((a for a in load_json(ACCOUNTS_PATH).get("accounts", []) if a["client"] == args.client), None)
        if not account:
            print(f"Klient '{args.client}' nie je v {ACCOUNTS_PATH.relative_to(ROOT)}.")
            return 1
        if account.get("metric") == "conv":
            print("Účet je lead gen (metric = conv): metóda potrebuje nákupy a tržby. Hraničný CPC pre lead gen je "
                  "v operations/playbooks/bidding-strategy-selector-skill.md.")
            return 1
    else:
        account = {"client": None, "name": args.customer_id, "customer_id": args.customer_id.replace("-", ""),
                   "login_customer_id": args.login_customer_id}
    kw = kw_config.get(account.get("client") or "", {})
    brand = kw.get("brand", []) + args.brand
    geo, lang = (args.geo or kw.get("geo") or "").upper(), (args.lang or kw.get("lang") or "").lower()
    ids = hub_ids(account.get("client") or "", account["customer_id"])
    if args.new_shop:
        return run_new_shop(args, account, roas, brand, geo, lang,
                            None if args.no_merchant else (args.merchant or ids.get("merchant")))
    property_id = args.ga4_property or ids.get("ga4")
    if not property_id:
        print("Chýba GA4 property: zadaj --ga4-property (v registri operations/clients.yaml, kľúč ga4, ho nemá).")
        return 1
    mc = None if args.no_merchant else (args.merchant or ids.get("merchant"))

    start, end = date_range(args.days)
    print(f"GA4 {property_id}…", file=sys.stderr)
    rows = ga4_rows(property_id, start, end)
    if not sum(r["conv"] for r in rows):
        print("GA4 nemá za okno žiadne nákupy (transactions). Metóda je pre e-shop; over meranie nákupu v GA4. "
              "Nový e-shop bez nákupov: spusti s --new-shop (potrebné CR po kategóriách z feedu a Keyword Plannera).")
        return 1
    ga4_aov = sum(r["revenue"] for r in rows) / sum(r["conv"] for r in rows)
    pages = aggregate(rows, CHANNELS[args.channel], args.revenue_factor)
    stats = {"ga4_pages": len(pages), "excluded_product": 0, "excluded_rule": 0}

    merchant_note = "nepoužité (--no-merchant)" if args.no_merchant else "nie je v registri (zadaj --merchant)"
    products, benchmark = [], {}
    if mc:
        try:
            print(f"Merchant Center {mc}…", file=sys.stderr)
            products, benchmark = merchant_catalog(mc, with_benchmark=args.crawl)
            paths, slugs = product_keys([p["link"] for p in products])
            before = len(pages)
            pages = {k: p for k, p in pages.items() if not is_product(k, paths, slugs)}
            stats["excluded_product"] = before - len(pages)
            merchant_note = f"{mc}, {len(paths)} produktových adries"
        except (SystemExit, Exception) as error:  # bez MC skript pokračuje, len s pravidlami
            merchant_note = f"{mc} sa nepodarilo načítať ({str(error).splitlines()[0][:120]}); produkty len podľa pravidiel"
    exclude = re.compile(args.exclude or DEFAULT_EXCLUDE, re.I)
    include = re.compile(args.include, re.I) if args.include else None
    kept = {k: p for k, p in pages.items() if not exclude.search(k) and (not include or include.search(k))}
    stats["excluded_rule"] = len(pages) - len(kept)
    pages = kept

    print("Google Ads…", file=sys.stderr)
    client = build_client(account.get("login_customer_id") or args.login_customer_id)
    ads = fetch_ads(client.get_service("GoogleAdsService"), account["customer_id"], start, end, brand)
    for path, p in pages.items():
        a = ads["pages"].get(path)
        if a:
            p.update(ads_clicks=a["clicks"], ads_cost=a["cost"], ads_conv=a["conv"], ads_value=a["value"],
                     ads_campaigns=a["campaigns"])
        p["cr_all"] = p["conv_all"] / p["sessions_all"] if p["sessions_all"] else None

    # Keyword Planner len pre stránky, ktoré môžu dostať verdikt, a nemajú vlastné CPC
    kp_note = "vypnutý (--kp 0)"
    if args.kp > 0:
        if geo not in GEO or lang not in LANG:
            kp_note = "preskočený (chýba --geo/--lang alebo klient v keyword-monitor-config.json)"
        else:
            need = sorted([p for p in pages.values()
                           if p.get("ads_clicks", 0) < MIN_PAGE_CLICKS and p["host"]
                           and (p["conv"] >= args.min_conv or p["sessions"] >= NOCONV_MIN_SESSIONS)],
                          key=lambda p: -p["sessions"])[:args.kp]
            done = 0
            for i, p in enumerate(need):
                print(f"Keyword Planner {i + 1}/{len(need)} {p['path']}…", file=sys.stderr)
                try:
                    ideas = kp_ideas(client, account["customer_id"], f"https://{p['host']}{p['path']}", geo, lang)
                    p["kp_cpc"], p["kp_volume"] = kp_cpc(ideas, brand)
                    done += 1
                except GoogleAdsException as error:
                    print(f"  chyba: {error.failure.errors[0].message[:120]}", file=sys.stderr)
                time.sleep(KP_PAUSE)
            kp_note = (f"stránky bez vlastného CPC: {done} z {len(need)} ({geo}/{lang}, url seed, "
                       f"{KP_TOP_IDEAS} najhľadanejších nápadov bez značky)")

    page_list = list(pages.values())
    for p in page_list:
        p["cpc"], p["cpc_source"] = pick_cpc(p, ads["market_cpc"])
    ref = classify(page_list, roas, args.min_conv)

    crawl_note, dfs_budget, paid = None, {"left": 0, "used": 0}, None
    if args.crawl:
        if not products:
            crawl_note = "nespustený: potrebuje produkty z Merchant Center (zadaj --merchant)"
        else:
            crawler = Crawler(render=args.firecrawl)
            lookup = product_lookup(products)
            todo = sorted([p for p in page_list if p["verdict"] != "málo dát" and p["host"]],
                          key=lambda p: -p["sessions"])[:args.crawl_max]
            for i, p in enumerate(todo, 1):
                print(f"Crawl {i}/{len(todo)} {p['path']}…", file=sys.stderr)
                res = crawler.page(f"https://{p['host']}{p['path']}", lookup)
                p.update(products_on_page=res["count"], first_products=res["products"],
                         crawl_source=res["source"], crawl_note=res["note"])
                if thin_verdict(res["count"], res["source"] == "firecrawl"):
                    p["verdict_before"], p["verdict"], p["certain"] = p["verdict"], "tenká", None
            has_dfs = bool(os.environ.get("DATAFORSEO_LOGIN") and os.environ.get("DATAFORSEO_PASSWORD"))
            dfs_budget["left"] = args.dataforseo if has_dfs else 0
            for p in page_list:
                if p["verdict"] in ("opraviť", "nekonvertuje") and p.get("first_products"):
                    print(f"Ceny {p['path']}…", file=sys.stderr)
                    p["diag"] = diagnose(p, benchmark, geo, lang, dfs_budget, brand)
            used = ", ".join(f"{k} {v}" for k, v in crawler.used.items() if v)
            render = ("Firecrawl pri podozrení na JS výpis" if crawler.render else
                      "Firecrawl vyžiadaný, chýba FIRECRAWL_API_KEY" if args.firecrawl else "bez vykreslenia JS")
            dfs = (f"DataForSEO SERP {dfs_budget['used']} volaní (~{sk_num(dfs_budget['used'] * DFS_COST, 2)} $)"
                   if dfs_budget["used"] else
                   "DataForSEO vyžiadané, chýba DATAFORSEO_LOGIN / DATAFORSEO_PASSWORD" if args.dataforseo and not has_dfs
                   else "SERP nevyžiadaný")
            crawl_note = (f"{len(todo)} stránok ({used or 'nič nestiahnuté'}), {render}; ceny: porovnávacia cena "
                          f"Googlu pri {len(benchmark)} produktoch, inak {dfs}")
            paid = {"js": [] if crawler.render else crawler.js_suspects,
                    "serp": sum(1 for p in page_list for d in p.get("diag", []) if d["serp_candidate"]),
                    "has_firecrawl": bool(os.environ.get("FIRECRAWL_API_KEY")), "has_dfs": has_dfs}

    aov_check = None
    if ads["ads_aov"]:
        ratio = ads["ads_aov"] / (ga4_aov * args.revenue_factor)
        if abs(ratio - 1) > AOV_MISMATCH:
            aov_check = (f"⚠️ AOV v Ads {money(ads['ads_aov'], ads['currency'])} oproti GA4 "
                         f"{money(ga4_aov * args.revenue_factor, ads['currency'])} (pomer {sk_num(ratio, 2)}). "
                         f"Ak je rozdiel v DPH, cieľ ROAS a tržby nie sú na rovnakom základe: spusti s "
                         f"`--revenue-factor {sk_num(ratio, 2).replace(',', '.')}`, alebo cieľ prepočítaj. "
                         f"Rozdiel môže byť aj zo zloženia konverzií v Ads.")

    result = {"name": account.get("name") or account["customer_id"], "start": start, "end": end, "days": args.days,
              "channel_label": {"search": "vyhľadávanie (organické + platené)", "organic": "organické vyhľadávanie",
                                "all": "všetky kanály"}[args.channel],
              "roas": roas, "min_conv": args.min_conv, "currency": ads["currency"], "stats": stats,
              "merchant_note": merchant_note, "kp_note": kp_note, "market_cpc": ads["market_cpc"],
              "market_clicks": ads["market_clicks"], "ref": ref, "aov_check": aov_check, "crawl_note": crawl_note,
              "paid": paid, "command": base_command(sys.argv[1:]),
              "pages": page_list}
    print_report(result, args.top)
    if args.csv:
        write_csv(args.csv, result)
        print(f"\nCSV: {args.csv}", file=sys.stderr)
    if args.json:
        Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=2, default=list), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

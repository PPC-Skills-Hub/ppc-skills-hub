#!/usr/bin/env python3
"""
Medzery oproti konkurencii: stránky, na ktoré konkurenti rankujú a my ich nemáme (SEO + Google Ads)
===================================================================================================

ÚČEL
    Nájde stránky konkurentov s dopytom, ktorý náš web nemá čím obslúžiť, a rozdelí ich podľa toho, kto ich
    rieši: SEO, Ads (paid), sortiment, obsah, web. Pre Ads sú najcennejšie
    „synonymá kategórie“: tovar predávame, len pod týmto názvom nemáme stránku → slová do existujúcej
    reklamnej skupiny hneď, stránka pre SEO neskôr.

    Tri kroky (výklad a posúdenie v `operations/playbooks/competitor-gap-skill.md`, príkaz `/competitor-gap`):

      plan    ZADARMO. Seed dopyty z účtu, plán volaní DataForSEO a horný odhad ceny. Nič platené nespúšťa.
      fetch   PLATENÉ (DataForSEO). Spustí sa len s --confirm-paid a so stropom --max-cost (viď CENY).
              1. Konkurenti tromi signálmi: podiel v SERP seed dopytov (platené + organika top 10),
                 Auction Insights (ručne cez --auction, API ich nemá), prekryv slov s naším webom.
                 skóre = podiel v SERP + prekryv v aukcii + prekryv slov (0–3), najlepších --competitors.
              2. Slová konkurentov aj nášho webu s vstupnou stránkou (ranked_keywords), zoskupené do stránok:
                 stránka = zhluk dopytu. Bez domovskej stránky a bez slov so značkou konkurenta.
              3. Zoznam našich stránok: GA4 (cesta + titulok), Merchant Center (produkty), sitemap.xml.
              4. Automatické spárovanie: konkurenčná stránka je pokrytá, keď na jej slová rankujeme aj my
                 (aspoň PREMATCH_KW_SHARE jej návštevnosti), alebo keď jej hlavné slovo je v titulku či adrese
                 našej stránky. Zvyšok (najväčších --review podľa návštevnosti) ide na posúdenie do review.csv.
      report  ZADARMO. Spojí review.csv s rozhodnutiami Clauda (decisions.csv: naša stránka, NO MATCH alebo
              IRRELEVANT; typ medzery, či tovar máme, kam viesť reklamu) a zostaví tabuľku medzier + report.

    Účty, GA4 ani Merchant Center skript nemení (len číta). Dáta behu: `operations/competitor-gap/<klient>/<dátum>/`.

CENY DataForSEO (overené na odpovediach API 19. 10. 2026, pole `cost`)
    SERP live advanced, hĺbka 10 ............ 0,002 $ za dopyt
    Labs domain_intersection, limit 1 ....... 0,0121 $ za doménu (berie sa len počet spoločných slov)
    Labs ranked_keywords .................... 0,012 $ za volanie + 0,00012 $ za slovo (5 000 slov ≈ 0,66 $)
    Skutočnú cenu skript ráta z poľa `cost` v každej odpovedi. Pred každým volaním (aj pred opakovaním)
    overí, že minuté + odhad volania nepresiahne --max-cost; keď skutočná cena vyjde nad odhad, ďalšie odhady
    zväčší v tom istom pomere. Prekročiť strop môže len posledné volanie, a to najviac o rozdiel medzi jeho
    odhadom a skutočnou cenou (centy). Zaplatenú odpoveď bez výsledku neopakuje.

POUŽITIE
    python3 scripts/competitor_gap.py plan   --client svetloshop
    python3 scripts/competitor_gap.py fetch  --client svetloshop --confirm-paid [--max-cost 5]
    python3 scripts/competitor_gap.py report --client svetloshop
    python3 scripts/competitor_gap.py plan   --client svetloshop --competitors-list reflektoryonline.sk,najreflektory.sk
    python3 scripts/competitor_gap.py plan   --site novyklient.sk --geo SK --lang sk --seeds-file seeds.txt \
        --ga4-property 123456

    --client            klient z operations/daily-check-config.json (web, trh a značka z keyword-monitor-config.json,
                        GA4 a Merchant Center z operations/clients.yaml)
    --site/--geo/--lang web a trh mimo konfigurácie; --geo/--lang aj na trh konkurentov v zahraničí (autor: keď doma
                        nie je silný konkurent, porovnaj sa s lídrami silnejšieho trhu; párovanie ide naprieč jazykmi)
    --seeds-file        vlastné seed dopyty (riadok = dopyt), inak z účtu: najdrahšie a konvertujúce dopyty bez značky
    --seeds             koľko seed dopytov (default 80)
    --competitors       koľko konkurentov do analýzy (default 5); --competitors-list a.sk,b.sk ich zadá ručne
                        a preskočí SERP aj prekryv (lacnejšie)
    --candidates        koľko kandidátov zo SERP preveriť prekryvom slov (default 12)
    --auction           prekryv zobrazení z Auction Insights v %, napr. "a.sk=45,b.sk=30" (z rozhrania Google Ads)
    --ignore            ďalšie domény, ktoré nie sú konkurenti (porovnávače, bazáre a sociálne siete sú v IGNORE)
    --max-keywords      slov na doménu (default 5000, zoradené podľa odhadu návštevnosti)
    --max-cost          strop útraty v $ za beh fetch (default: odhad z plánu × 1,2)
    --review            koľko nespárovaných stránok dať na posúdenie (default 250, najväčšie podľa návštevnosti)
    --run               priečinok behu pre report (default: najnovší)

NASTAVENIE
    DATAFORSEO_LOGIN a DATAFORSEO_PASSWORD v ~/.zshrc (API prístup z app.dataforseo.com → API Access). Google Ads
    (GOOGLE_ADS_*), GA4 (gcloud ADC) a Merchant Center (service account) sú voliteľné: bez nich chýbajú seed dopyty
    z účtu (treba --seeds-file), časť nášho zoznamu stránok a kontrola, či slová už sú v účte.

OBMEDZENIA
    - Odhad návštevnosti (`etv`) je model DataForSEO, nie meranie; hľadanosť je z Google Ads. Na triedenie stačí.
    - Automatické spárovanie je hrubé (slová a text titulku); posúdenie Clauda nad review.csv je súčasť metódy.
      Autor: „stačí dosť dobré“, pár chybných párov poradie medzier nezmení.
    - Zoznam našich stránok bez GA4 je len z feedu a sitemapy: sitemap vynecháva filtre a parametrické stránky,
      takže vznikne viac falošných medzier (autor: sitemap nikdy samotný).
    - Auction Insights API neposkytuje; bez --auction sa signál ráta ako 0 a výstup to povie.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import json
import math
import os
import re
import sys
import time
from collections import defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from budget_advisor import cell, sk_num                                     # rovnaký priečinok
from landing_page_priority import (GEO, LANG, bare_host, ga4_report, hub_ids, load_json,   # rovnaký priečinok
                                   merchant_catalog, normalize_path)
from ngram_search_terms import build_client, date_range, fold               # rovnaký priečinok

ROOT = Path(__file__).resolve().parent.parent
ACCOUNTS_PATH = ROOT / "operations" / "daily-check-config.json"
KW_CONFIG_PATH = ROOT / "operations" / "keyword-monitor-config.json"
DATA_DIR = ROOT / "operations" / "competitor-gap"

DFS = "https://api.dataforseo.com/v3/"
COST_SERP = 0.002              # $ za SERP s hĺbkou 10
COST_INTERSECTION = 0.0121     # $ za domain_intersection s limit 1
COST_RANKED_CALL = 0.012       # $ za volanie ranked_keywords
COST_RANKED_ROW = 0.00012      # $ za vrátené slovo
RANKED_PAGE = 1000             # slov na jedno volanie ranked_keywords

SEEDS_BY_COST = 0.75           # podiel seedov z najdrahších dopytov, zvyšok z konvertujúcich
PREMATCH_KW_SHARE = 0.3        # pokrytá: aspoň 30 % návštevnosti stránky ide cez slová, na ktoré rankujeme aj my
OWN_RANK_MAX = 20              # naše slovo sa ráta ako pokrytie do 20. pozície
STEM = 5                       # porovnávacia dĺžka slova (SK/CZ skloňovanie: reflektory ~ reflektor)
TOP_KEYWORDS = 5               # koľko hlavných slov stránky sa ukazuje

# Nie sú to konkurenti v predaji: porovnávače, bazáre, sociálne siete, encyklopédie, globálne marketplacy.
IGNORE = ["heureka.", "pricemania.", "zbozi.cz", "srovname.cz", "najnakup.", "google.", "youtube.", "facebook.",
          "instagram.", "wikipedia.", "bazos.", "modrykonik.", "reddit.", "amazon.", "aliexpress.", "temu.",
          "ebay.", "pinterest.", "tiktok.", "linkedin.", "seznam.cz", "firmy.cz", "zlatestranky.", "azet.sk",
          "trustpilot.", "glami.", "biano.", "idealo.", "geizhals.", "arukereso.", "preisvergleich.", "welt.de",
          "news."]
STOPWORDS = {"a", "i", "na", "v", "vo", "pre", "pro", "s", "so", "z", "zo", "do", "od", "k", "ku", "o", "za", "pri",
             "the", "and", "for", "of", "sk", "cz", "eshop", "e", "shop", "cena", "ceny", "lacno", "levne", "akcia"}
# CTR podľa pozície (autor), keď `etv` chýba
CTR = {1: 0.28, 2: 0.15, 3: 0.11, 4: 0.08, 5: 0.07, 6: 0.05, 7: 0.04, 8: 0.03, 9: 0.025, 10: 0.025}

PATTERNS = {  # typ medzery → (popis, tím)
    "synonym": ("synonymum kategórie", "seo"),
    "theme": ("kategória × téma", "seo"),
    "brand": ("kategória × značka", "assortment"),
    "attribute": ("kategória × atribút", "web"),
    "content": ("obsahová téma", "content"),
    "hub": ("obsahový hub", "content"),
    "howto": ("návod / poradca", "content"),
}
TEAMS = {"seo": "SEO", "paid": "Ads", "assortment": "sortiment", "content": "obsah", "web": "web"}
CONTENT_URL_RE = re.compile(r"(^|/)(blog|magazin|clanok|clanky|clanek|novinky|poradna|poradca|rady|tipy|"
                            r"navod|navody|recept|recepty|inspiracia|inspirace)(/|-|$)", re.I)
HOWTO_RE = re.compile(r"(^|[/ -])(ako|jak|navod|poradca|pruvodce|sprievodca)([/ -]|$)", re.I)


# ---------- čisté výpočty (testované v tests/test_competitor_gap.py) ----------

def domain_stem(domain: str) -> str:
    """Značka z domény: www.hornbach.sk → hornbach, reflektory-online.sk → reflektoryonline."""
    host = bare_host(domain).split(":")[0]
    parts = host.split(".")
    core = parts[-2] if len(parts) >= 2 else parts[0]
    return core.replace("-", "")


def ignored(domain: str, own: str, extra: list[str]) -> bool:
    host = bare_host(domain)
    own = bare_host(own)
    if not host or host == own or host.endswith("." + own):
        return True
    return any(p in host for p in IGNORE + extra)


def merge_candidates(serp: dict[str, dict], auction: dict[str, float], own: str,
                     extra: list[str]) -> tuple[dict[str, dict], list[str]]:
    """Kandidáti z SERP a z Auction Insights spolu; filter IGNORE + --ignore + náš web sa použije až po zlúčení,
    aby sa porovnávač či bazár nevrátil cez Auction Insights. Vráti (kandidáti, vyradené domény z aukcie)."""
    cands = {d: dict(v) for d, v in serp.items() if not ignored(d, own, extra)}
    dropped = []
    for d, v in auction.items():
        if ignored(d, own, extra):
            dropped.append(d)
            continue
        cands.setdefault(d, {"serp_share": 0.0})["auction"] = v
    return cands, dropped


def stems(text: str) -> set[str]:
    out = set()
    for t in fold(text).split():
        if t in STOPWORDS or len(t) < 2:
            continue
        out.add(t[:STEM] if len(t) > STEM and not any(c.isdigit() for c in t) else t)
    return out


def path_text(url: str) -> str:
    return re.sub(r"[/_\-.]+", " ", normalize_path(url))


def estimated_traffic(row: dict) -> float:
    if row.get("etv") is not None:
        return float(row["etv"])
    rank = row.get("rank") or 100
    ctr = CTR.get(rank, 0.015 if rank <= 20 else 0.005)
    return (row.get("volume") or 0) * ctr


def competitor_score(serp_share: float, auction: float, overlap: float) -> float:
    return round(serp_share + auction + overlap, 3)


def shortlist(candidates: dict[str, dict], n: int) -> list[dict]:
    """Kandidáti s podielom v SERP, prekryvom v aukcii a počtom spoločných slov → skóre a poradie (autor)."""
    top_shared = max((c.get("shared", 0) for c in candidates.values()), default=0) or 1
    rows = []
    for domain, c in candidates.items():
        overlap = c.get("shared", 0) / top_shared
        rows.append({"domain": domain, "serp_share": c.get("serp_share", 0.0), "auction": c.get("auction", 0.0),
                     "shared": c.get("shared", 0), "keyword_overlap": round(overlap, 3),
                     "score": competitor_score(c.get("serp_share", 0.0), c.get("auction", 0.0), overlap)})
    return sorted(rows, key=lambda r: (-r["score"], r["domain"]))[:n]


def group_pages(rows: list[dict], domain: str) -> list[dict]:
    """Slová domény → stránky. Bez domovskej stránky a bez slov so značkou domény (to nie je medzera)."""
    brand = domain_stem(domain)
    pages: dict[str, dict] = {}
    for r in rows:
        url = r.get("url") or ""
        path = normalize_path(url)
        if path == "/" or (brand and len(brand) > 2 and brand in fold(r["keyword"]).replace(" ", "")):
            continue
        key = bare_host(urlsplit(url).netloc or domain) + path
        p = pages.setdefault(key, {"url": "https://" + key, "domain": bare_host(domain), "keywords": [],
                                   "volume": 0, "traffic": 0.0})
        p["keywords"].append((r["keyword"], estimated_traffic(r), r.get("volume") or 0))
        p["volume"] += r.get("volume") or 0
        p["traffic"] += estimated_traffic(r)
    out = []
    for p in pages.values():
        p["keywords"].sort(key=lambda k: -k[1])
        p["traffic"] = min(p["traffic"], p["volume"])          # odhad nesmie prekročiť hľadanosť (autor)
        p["keyword_count"] = len(p["keywords"])
        p["top_keywords"] = [k[0] for k in p["keywords"][:TOP_KEYWORDS]]
        if p["volume"] > 0:
            out.append(p)
    return sorted(out, key=lambda p: -p["traffic"])


class OwnIndex:
    """Naše stránky (cesta → titulok) s indexom kmeňov slov a naše rankujúce slová (slovo → naša cesta)."""

    def __init__(self, items: dict[str, str], own_keywords: dict[str, str]):
        self.items = items
        self.own_keywords = own_keywords
        self.stems = {path: stems(title + " " + path_text(path)) for path, title in items.items()}
        self.index: dict[str, set[str]] = defaultdict(set)
        for path, s in self.stems.items():
            for st in s:
                self.index[st].add(path)

    def candidates(self, text: str, n: int = 3) -> list[tuple[str, float]]:
        want = stems(text)
        if not want:
            return []
        hits = set().union(*(self.index.get(s, set()) for s in want))
        scored = [(path, len(want & self.stems[path]) / len(want)) for path in hits]
        return sorted(scored, key=lambda x: (-x[1], len(x[0])))[:n]

    def prematch(self, page: dict) -> tuple[str | None, str, list[tuple[str, float]]]:
        """(naša stránka alebo None, spôsob, kandidáti na posúdenie)."""
        covered = defaultdict(float)
        for kw, traffic, _ in page["keywords"]:
            own = self.own_keywords.get(fold(kw))
            if own:
                covered[own] += traffic
        if covered and page["traffic"] > 0:
            best = max(covered, key=covered.get)
            if sum(covered.values()) / page["traffic"] >= PREMATCH_KW_SHARE:
                return best, "slová", []
        top = page["top_keywords"][0] if page["top_keywords"] else ""
        cands = self.candidates(top)
        if cands and cands[0][1] >= 1.0:
            return cands[0][0], "text", []
        more = self.candidates(" ".join(page["top_keywords"][:3]))
        merged = {p: s for p, s in cands + more}
        return None, "", sorted(merged.items(), key=lambda x: -x[1])[:3]


def hint_pattern(page: dict, brands: set[str]) -> str:
    path = normalize_path(page["url"])
    top = page["top_keywords"][0] if page["top_keywords"] else ""
    if CONTENT_URL_RE.search(path):
        return "howto" if HOWTO_RE.search(path) or HOWTO_RE.search(fold(top)) else "content"
    if HOWTO_RE.search(fold(top)):
        return "howto"
    words = set(fold(top).split())
    if any(b and (b in words or b in fold(top)) for b in brands if len(b) > 2):
        return "brand"
    return ""


def stocked_hint(top_keyword: str, product_stems: list[set[str]]) -> int:
    """Koľko produktov z feedu má v titulku všetky kmene hlavného slova (pomôcka, rozhoduje posúdenie)."""
    want = stems(top_keyword)
    return sum(1 for s in product_stems if want and want <= s) if want else 0


def ads_action(gap: dict) -> str:
    """Čo s medzerou v Google Ads (vlastný doplnok, autor rieši len tím)."""
    pattern, stocked, landing = gap.get("gap_pattern"), gap.get("stocked"), gap.get("ads_landing")
    if pattern in ("synonym", "theme") and stocked == "yes" and landing:
        return "slová v účte už sú" if gap.get("in_account") == "yes" else "pridať slová (stránka existuje)"
    if pattern in ("synonym", "theme", "brand", "attribute") and stocked == "yes":
        return "po novej stránke"
    if pattern in ("content", "hub", "howto"):
        return "remarketing z obsahu"
    if stocked == "no":
        return "najprv sortiment"
    return "—"


def validate(gaps: list[dict], own_paths: set[str]) -> list[str]:
    """Kontroly autora pred odovzdaním."""
    problems = []
    for g in gaps:
        if not g["sum_monthly_searches"]:
            problems.append(f"{g['competitor_url']}: nulová hľadanosť")
        if normalize_path(g["competitor_url"]) in own_paths:      # rovnaká cesta u nás = párovanie ju prehliadlo
            problems.append(f"{g['competitor_url']}: rovnakú cestu máme aj my")
        if g["est_monthly_traffic"] > g["sum_monthly_searches"]:
            problems.append(f"{g['competitor_url']}: odhad návštevnosti nad hľadanosťou")
    return problems


def plan_cost(seeds: int, candidates: int, competitors: int, max_keywords: int, manual: bool) -> dict:
    serp = 0 if manual else seeds * COST_SERP
    inter = 0 if manual else candidates * COST_INTERSECTION
    domains = competitors + 1                                   # + náš web (na čo už rankujeme)
    ranked = domains * (math.ceil(max_keywords / RANKED_PAGE) * COST_RANKED_CALL + max_keywords * COST_RANKED_ROW)
    return {"serp": serp, "intersection": inter, "ranked": ranked, "total": serp + inter + ranked}


# ---------- DataForSEO (platené) ----------

class DataForSEO:
    """Platené volania so stropom útraty. Strop sa kontroluje pred každým pokusom (aj pred opakovaním)
    s odhadom ceny, ktorý sa zväčší, keď skutočná cena z poľa `cost` vyšla nad odhad. Zaplatená odpoveď
    bez výsledku sa neopakuje (druhý pokus by sa platil znova)."""

    def __init__(self, max_cost: float, http=None):
        if http is None:
            import requests
            http = requests.Session()
            http.auth = (os.environ["DATAFORSEO_LOGIN"], os.environ["DATAFORSEO_PASSWORD"])
        self.http = http
        self.max_cost, self.spent = max_cost, 0.0
        self.ratio = 1.0          # najvyšší pomer skutočná cena ÷ odhad doteraz

    def post(self, endpoint: str, body: dict, expected: float) -> dict | None:
        message = ""
        for attempt in range(2):
            if self.spent + expected * self.ratio > self.max_cost:
                raise RuntimeError(f"strop útraty {self.max_cost:.2f} $ by sa prekročil (minuté {self.spent:.3f} $)")
            charged = 0.0
            try:
                r = self.http.post(DFS + endpoint, json=[body], timeout=180)
                task = (r.json().get("tasks") or [{}])[0]
                charged = float(task.get("cost") or 0)
                self.spent += charged
                if expected and charged > expected:
                    self.ratio = max(self.ratio, charged / expected)
                result = (task.get("result") or [None])[0]
                if result is not None:
                    return result
                message = task.get("status_message", r.status_code)
            except Exception as error:
                message = str(error)[:150]
            if charged:
                message = f"{message} (zaplatené {charged:.4f} $, bez výsledku, neopakujem)"
                break
            if attempt == 0:
                time.sleep(3)
        print(f"  DataForSEO {endpoint}: {message}", file=sys.stderr)
        return None


def serp_domains(dfs: DataForSEO, seeds: list[str], geo: str, lang: str) -> dict[str, dict]:
    hits: dict[str, dict] = defaultdict(lambda: {"paid": 0, "organic": 0, "queries": set()})
    done = 0
    for i, q in enumerate(seeds, 1):
        print(f"SERP {i}/{len(seeds)} {q[:50]}…", file=sys.stderr)
        res = dfs.post("serp/google/organic/live/advanced", {"keyword": q, "location_code": GEO[geo],
                                                            "language_code": lang, "depth": 10}, COST_SERP)
        if res is None:
            continue
        done += 1
        for item in res.get("items") or []:
            domain = bare_host(item.get("domain") or "")
            if not domain:
                continue
            if item.get("type") == "paid":
                hits[domain]["paid"] += 1
                hits[domain]["queries"].add(q)
            elif item.get("type") == "organic" and (item.get("rank_group") or 99) <= 10:
                hits[domain]["organic"] += 1
                hits[domain]["queries"].add(q)
    return {d: {"serp_share": len(h["queries"]) / done if done else 0, "paid": h["paid"], "organic": h["organic"]}
            for d, h in hits.items()}, done


def ranked_keywords(dfs: DataForSEO, domain: str, geo: str, lang: str, limit: int) -> list[dict]:
    rows, offset = [], 0
    while offset < limit:
        size = min(RANKED_PAGE, limit - offset)
        print(f"Slová {domain} {offset}–{offset + size}…", file=sys.stderr)
        res = dfs.post("dataforseo_labs/google/ranked_keywords/live", {
            "target": domain, "location_code": GEO[geo], "language_code": lang, "limit": size, "offset": offset,
            "order_by": ["ranked_serp_element.serp_item.etv,desc"]}, COST_RANKED_CALL + size * COST_RANKED_ROW)
        items = (res or {}).get("items") or []
        for it in items:
            kd, se = it.get("keyword_data") or {}, (it.get("ranked_serp_element") or {}).get("serp_item") or {}
            if se.get("type") not in (None, "organic"):
                continue
            rows.append({"keyword": kd.get("keyword", ""), "volume": (kd.get("keyword_info") or {}).get("search_volume") or 0,
                         "url": se.get("url") or "", "etv": se.get("etv"), "rank": se.get("rank_group")})
        offset += size
        if len(items) < size or offset >= ((res or {}).get("total_count") or 0):
            break
    return rows


# ---------- zdroje bez DataForSEO ----------

def account_terms(account: dict, days: int, brand: list[str]) -> list[dict]:
    """Dopyty účtu (Search, Shopping, PMax) bez značky, s nákladmi a konverziami."""
    from search_structure import fetch_campaigns, fetch_terms   # rovnaký priečinok
    client = build_client(account.get("login_customer_id") or os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    ga = client.get_service("GoogleAdsService")
    start, end = date_range(days)
    campaigns = fetch_campaigns(ga, account["customer_id"], start, end, None)
    agg: dict[str, dict] = {}
    folded_brand = [fold(b) for b in brand if b.strip()]
    for t in fetch_terms(ga, account["customer_id"], start, end, campaigns):
        if any(b in t["key"] for b in folded_brand):
            continue
        a = agg.setdefault(t["key"], {"term": t["term"], "cost": 0.0, "conv": 0.0})
        a["cost"] += t["cost"]
        a["conv"] += t["conv"]
    return list(agg.values())


def pick_seeds(terms: list[dict], n: int) -> list[str]:
    by_cost = sorted(terms, key=lambda t: -t["cost"])
    by_conv = sorted([t for t in terms if t["conv"] > 0], key=lambda t: -t["conv"])
    seeds, seen = [], set()
    for t in by_cost[:int(n * SEEDS_BY_COST)] + by_conv:
        key = " ".join(sorted(fold(t["term"]).split()))   # „vonkajšie reflektory“ = „reflektory vonkajsie“: jeden SERP
        if key not in seen:
            seen.add(key)
            seeds.append(t["term"])
        if len(seeds) >= n:
            break
    return seeds


def sitemap_urls(site: str, limit: int = 20) -> list[str]:
    import requests
    from landing_page_priority import USER_AGENT
    http = requests.Session()
    http.headers["User-Agent"] = USER_AGENT
    todo, seen, urls = [f"https://{site}/sitemap.xml"], set(), []
    while todo and len(seen) < limit:
        sm = todo.pop(0)
        if sm in seen:
            continue
        seen.add(sm)
        try:
            r = http.get(sm, timeout=30)
        except Exception:
            continue
        if not r.ok:
            continue
        locs = re.findall(r"<loc>\s*([^<]+?)\s*</loc>", r.text)
        if "<sitemapindex" in r.text:
            todo += locs
        else:
            urls += locs
        time.sleep(1)
    return urls


def own_inventory(site: str, property_id: str | None, products: list[dict], days: int) -> tuple[dict[str, str], dict]:
    """Naše stránky: GA4 (cesta + titulok), feed (produkty), sitemap. Autor: nikdy nie len sitemap."""
    items: dict[str, str] = {}
    counts = {"ga4": 0, "feed": 0, "sitemap": 0}
    if property_id:
        start, end = date_range(days)
        try:
            for path, title, _ in ga4_report(property_id, start, end, ["pagePath", "pageTitle"], ["screenPageViews"]):
                p = normalize_path(path)
                if p not in items or len(title) > len(items[p]):
                    items[p] = title
                counts["ga4"] += 1
        except SystemExit as error:
            print(f"  GA4: {error}", file=sys.stderr)
    for prod in products:
        p = normalize_path(prod["link"])
        items.setdefault(p, prod["title"])
        counts["feed"] += 1
    for url in sitemap_urls(site):
        p = normalize_path(url)
        if p not in items:
            items[p] = path_text(url)
            counts["sitemap"] += 1
    return items, counts


# ---------- súbory behu ----------

def write_csv(path: Path, rows: list[dict], cols: list[str]) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols, delimiter=";", extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("; ".join(v) if isinstance(v, list) else v) for k, v in r.items()})


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig") as f:
        header = f.readline()          # oddeľovač len z hlavičky: hodnoty môžu mať veľa čiarok (JSON, zoznamy)
        f.seek(0)
        return list(csv.DictReader(f, delimiter=";" if header.count(";") >= header.count(",") else ","))


def latest_run(client_key: str) -> Path | None:
    base = DATA_DIR / client_key
    runs = sorted(p for p in base.glob("20*") if p.is_dir()) if base.exists() else []
    return runs[-1] if runs else None


# ---------- príkazy ----------

def resolve(args) -> dict:
    kw = load_json(KW_CONFIG_PATH).get("clients", {})
    if args.client:
        account = next((a for a in load_json(ACCOUNTS_PATH).get("accounts", []) if a["client"] == args.client), None)
        conf = kw.get(args.client, {})
        if not account and not args.site:
            raise SystemExit(f"Klient '{args.client}' nie je v konfigurácii; zadaj --site, --geo, --lang.")
        account = account or {"client": args.client, "name": args.client}
    else:
        account, conf = {"client": bare_host(args.site).split(".")[0], "name": args.site}, {}
    site = bare_host(args.site or conf.get("site") or "")
    geo, lang = (args.geo or conf.get("geo") or "").upper(), (args.lang or conf.get("lang") or "").lower()
    if not site or geo not in GEO or lang not in LANG:
        raise SystemExit("Chýba web alebo trh: zadaj --site, --geo (SK, CZ, HU…) a --lang (sk, cs, hu…).")
    ids = hub_ids(account.get("client") or "", account.get("customer_id", ""))
    return {"account": account, "site": site, "geo": geo, "lang": lang, "brand": conf.get("brand", []),
            "ga4": args.ga4_property or ids.get("ga4"), "merchant": args.merchant or ids.get("merchant")}


def get_seeds(args, ctx) -> tuple[list[str], str]:
    if args.seeds_file:
        lines = [l.strip() for l in Path(args.seeds_file).read_text(encoding="utf-8").splitlines() if l.strip()]
        return lines[:args.seeds], f"súbor {args.seeds_file}"
    if not ctx["account"].get("customer_id"):
        raise SystemExit("Bez účtu Google Ads treba seed dopyty: --seeds-file (riadok = dopyt; top kategórie a dopyty).")
    terms = account_terms(ctx["account"], 90, ctx["brand"])
    ctx["terms"] = terms
    return pick_seeds(terms, args.seeds), f"účet, 90 dní ({len(terms)} dopytov bez značky)"


def cmd_plan(args, ctx) -> int:
    manual = bool(args.competitors_list)
    seeds, source = ([], "nepotrebné (--competitors-list)") if manual else get_seeds(args, ctx)
    n = len(args.competitors_list.split(",")) if manual else args.competitors
    cost = plan_cost(len(seeds), args.candidates, n, args.max_keywords, manual)
    has_dfs = bool(os.environ.get("DATAFORSEO_LOGIN") and os.environ.get("DATAFORSEO_PASSWORD"))
    print(f"# Plán: medzery oproti konkurencii — {ctx['account'].get('name')} ({ctx['site']}, {ctx['geo']}/{ctx['lang']})\n")
    print(f"- Seed dopyty: {len(seeds)} ({source})" + (f", napr. {', '.join(seeds[:6])}" if seeds else ""))
    if not manual:
        print(f"- Konkurenti: SERP {len(seeds)} dopytov (~{sk_num(cost['serp'], 2)} $), prekryv slov pri "
              f"{args.candidates} kandidátoch (~{sk_num(cost['intersection'], 2)} $), Auction Insights "
              f"{'zadané ručne' if args.auction else 'nezadané (signál = 0; z rozhrania cez --auction)'}")
    else:
        print(f"- Konkurenti zadaní ručne: {args.competitors_list}")
    extra_ignore = [d.strip() for d in (args.ignore or "").split(",") if d.strip()]
    listed = [bare_host(d) for d in (args.competitors_list or "").split(",") + [p.split("=", 1)[0] for p in
              (args.auction or "").split(",") if "=" in p] if d.strip()]
    flagged = sorted({d for d in listed if ignored(d, ctx["site"], extra_ignore)})
    if flagged:
        print(f"- ⚠️ Ignorované domény (porovnávač, bazár, náš web, --ignore): {', '.join(flagged)}. Z Auction Insights "
              f"sa vyradia, v ručnom zozname zostanú — ak tam nemajú byť, odstráň ich pred spustením.")
    print(f"- Slová a stránky: {n} konkurentov + náš web, najviac {sk_num(args.max_keywords)} slov na doménu "
          f"(~{sk_num(cost['ranked'], 2)} $)")
    print(f"- Naše stránky: GA4 {'áno' if ctx['ga4'] else 'nie (chýba property)'}, Merchant Center "
          f"{'áno' if ctx['merchant'] else 'nie'}, sitemap.xml")
    print(f"\n**Horný odhad: ~{sk_num(cost['total'], 2)} $** (DataForSEO; skutočná cena býva nižšia, keď majú domény "
          f"menej slov). Strop útraty pri spustení: {sk_num(cost['total'] * 1.2, 2)} $.")
    if not has_dfs:
        print("\n⚠️ Chýba DATAFORSEO_LOGIN / DATAFORSEO_PASSWORD v ~/.zshrc: platená časť sa spustiť nedá.")
    else:
        extra = " ".join(a for a in sys.argv[2:])
        print(f"\nPLATENÉ — spustiť len po potvrdení používateľom:\n`python3 scripts/competitor_gap.py fetch {extra} --confirm-paid`")
    return 0


def cmd_fetch(args, ctx) -> int:
    if not args.confirm_paid:
        print("fetch míňa kredity DataForSEO: spusti najprv `plan`, a fetch až po potvrdení s --confirm-paid.")
        return 1
    if not (os.environ.get("DATAFORSEO_LOGIN") and os.environ.get("DATAFORSEO_PASSWORD")):
        print("Chýba DATAFORSEO_LOGIN / DATAFORSEO_PASSWORD v ~/.zshrc.")
        return 1
    manual = [bare_host(d) for d in args.competitors_list.split(",") if d.strip()] if args.competitors_list else []
    seeds, seed_source = ([], "—") if manual else get_seeds(args, ctx)
    n = len(manual) or args.competitors
    max_cost = args.max_cost or plan_cost(len(seeds), args.candidates, n, args.max_keywords, bool(manual))["total"] * 1.2
    dfs = DataForSEO(max_cost)
    run = DATA_DIR / (ctx["account"].get("client") or ctx["site"]) / date.today().isoformat()
    run.mkdir(parents=True, exist_ok=True)
    geo, lang, site = ctx["geo"], ctx["lang"], ctx["site"]
    extra_ignore = [d.strip() for d in (args.ignore or "").split(",") if d.strip()]
    auction = {}
    for part in (args.auction or "").split(","):
        if "=" in part:
            d, v = part.split("=", 1)
            auction[bare_host(d)] = float(v.replace("%", "").replace(",", ".")) / 100

    # 1. konkurenti
    seeds_done = 0
    if manual:
        # ručný zoznam zadal používateľ vedome: nevyraďujeme, len upozorníme (môže ísť o zámer)
        flagged = [d for d in manual if ignored(d, site, extra_ignore)]
        if flagged:
            print(f"⚠️ V --competitors-list sú domény z ignorovaných (porovnávač, bazár, náš web…): {', '.join(flagged)}. "
                  f"Ponechávam ich, lebo zoznam je ručný.", file=sys.stderr)
        competitors = [{"domain": d, "serp_share": "", "auction": auction.get(d, ""), "shared": "", "keyword_overlap": "",
                        "score": ""} for d in manual]
    else:
        serp, seeds_done = serp_domains(dfs, seeds, geo, lang)
        cands, dropped = merge_candidates(serp, auction, site, extra_ignore)
        if dropped:
            print(f"Z Auction Insights vyradené (ignorované domény): {', '.join(dropped)}", file=sys.stderr)
        top = sorted(cands, key=lambda d: -(cands[d].get("serp_share", 0) + cands[d].get("auction", 0)))[:args.candidates]
        for i, d in enumerate(top, 1):
            print(f"Prekryv {i}/{len(top)} {d}…", file=sys.stderr)
            res = dfs.post("dataforseo_labs/google/domain_intersection/live", {
                "target1": site, "target2": d, "location_code": GEO[geo], "language_code": lang, "limit": 1},
                COST_INTERSECTION)
            cands[d]["shared"] = (res or {}).get("total_count") or 0
        competitors = shortlist({d: cands[d] for d in top}, n)
        write_csv(run / "serp_domains.csv", [{"domain": d, **{k: v for k, v in c.items()}} for d, c in
                                             sorted(cands.items(), key=lambda x: -x[1].get("serp_share", 0))],
                  ["domain", "serp_share", "paid", "organic", "auction", "shared"])
    write_csv(run / "competitors.csv", competitors, ["domain", "serp_share", "auction", "shared", "keyword_overlap", "score"])

    # 2. slová a stránky (konkurenti + náš web)
    pages = []
    for c in competitors:
        rows = ranked_keywords(dfs, c["domain"], geo, lang, args.max_keywords)
        write_csv(run / f"keywords_{c['domain']}.csv", rows, ["keyword", "volume", "url", "etv", "rank"])
        pages += group_pages(rows, c["domain"])
    own_rows = ranked_keywords(dfs, site, geo, lang, args.max_keywords)
    write_csv(run / f"keywords_{site}.csv", own_rows, ["keyword", "volume", "url", "etv", "rank"])
    own_keywords = {}
    for r in sorted(own_rows, key=lambda r: r.get("rank") or 99):
        if (r.get("rank") or 99) <= OWN_RANK_MAX:
            own_keywords.setdefault(fold(r["keyword"]), normalize_path(r["url"]))

    # 3. naše stránky
    products = []
    if ctx["merchant"]:
        try:
            products, _ = merchant_catalog(ctx["merchant"], with_benchmark=False)
        except (SystemExit, Exception) as error:
            print(f"  Merchant Center: {str(error)[:150]}", file=sys.stderr)
    items, inv_counts = own_inventory(site, ctx["ga4"], products, 90)
    for path in own_keywords.values():
        items.setdefault(path, path_text(path))
    write_csv(run / "own_inventory.csv", [{"path": p, "title": t} for p, t in sorted(items.items())], ["path", "title"])

    # 4. automatické spárovanie
    index = OwnIndex(items, own_keywords)
    brands = {fold(p["brand"]) for p in products if p.get("brand")}
    product_stems = [stems(p["title"]) for p in products]
    terms = ctx.get("terms")
    if terms is None:
        terms = account_terms(ctx["account"], 90, ctx["brand"]) if ctx["account"].get("customer_id") else []
    term_keys = {fold(t["term"]) for t in terms}
    matched, unmatched = [], []
    for p in pages:
        own, how, cands = index.prematch(p)
        row = {"competitor_url": p["url"], "competitor_domain": p["domain"], "keyword_count": p["keyword_count"],
               "sum_monthly_searches": p["volume"], "est_monthly_traffic": round(p["traffic"], 1),
               "top_keywords": p["top_keywords"], "in_account": "yes" if any(fold(k) in term_keys for k in p["top_keywords"]) else "no"}
        if own:
            matched.append({**row, "our_match": own, "match_method": how})
        else:
            unmatched.append({**row, "own_candidates": [f"{c} ({s:.0%})" for c, s in cands],
                              "hint_pattern": hint_pattern(p, brands),
                              "stocked_hint": stocked_hint(p["top_keywords"][0] if p["top_keywords"] else "", product_stems)})
    unmatched.sort(key=lambda r: -r["est_monthly_traffic"])
    review = unmatched[:args.review]
    write_csv(run / "matched.csv", matched, ["competitor_url", "competitor_domain", "keyword_count", "sum_monthly_searches",
                                             "est_monthly_traffic", "top_keywords", "our_match", "match_method"])
    write_csv(run / "review.csv", review, ["competitor_url", "competitor_domain", "keyword_count", "sum_monthly_searches",
                                           "est_monthly_traffic", "top_keywords", "own_candidates", "hint_pattern",
                                           "stocked_hint", "in_account"])
    meta = {"client": ctx["account"].get("client"), "site": site, "geo": geo, "lang": lang, "date": date.today().isoformat(),
            "seeds": len(seeds), "seeds_done": seeds_done, "seed_source": seed_source, "auction": bool(auction),
            "competitors": competitors, "pages": len(pages), "matched": len(matched), "unmatched": len(unmatched),
            "review": len(review), "inventory": len(items), "inventory_sources": inv_counts,
            "own_keywords": len(own_keywords), "cost": round(dfs.spent, 4), "max_cost": round(max_cost, 2)}
    (run / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"# Fetch hotový — {run.relative_to(ROOT)}\n")
    print(f"- Konkurenti: {', '.join(c['domain'] for c in competitors)}")
    print(f"- Stránky konkurentov: {len(pages)}, automaticky spárované: {len(matched)}, nespárované: {len(unmatched)}, "
          f"na posúdenie: {len(review)} (review.csv)")
    print(f"- Naše stránky: {len(items)} (GA4 {inv_counts['ga4']}, feed {inv_counts['feed']}, sitemap {inv_counts['sitemap']}); "
          f"naše rankujúce slová do {OWN_RANK_MAX}. pozície: {len(own_keywords)}")
    print(f"- **Minuté: {sk_num(dfs.spent, 3)} $** (strop {sk_num(max_cost, 2)} $)")
    print("\nĎalej: posúď review.csv podľa operations/playbooks/competitor-gap-skill.md → decisions.csv → `report`.")
    return 0


def cmd_report(args, ctx) -> int:
    run = Path(args.run) if args.run else latest_run(ctx["account"].get("client") or ctx["site"])
    if not run or not (run / "review.csv").exists():
        print("Chýba beh s review.csv: najprv `fetch`.")
        return 1
    meta = json.loads((run / "meta.json").read_text(encoding="utf-8"))
    review = {r["competitor_url"]: r for r in read_csv(run / "review.csv")}
    decisions = {r["competitor_url"]: r for r in read_csv(run / "decisions.csv")}
    if not decisions:
        print(f"Chýba {run / 'decisions.csv'}: posúď review.csv podľa playbooku (stĺpce competitor_url, our_match, "
              f"gap_pattern, stocked, ads_landing, note).")
        return 1
    own_paths = {r["path"] for r in read_csv(run / "own_inventory.csv")}
    gaps, matched_review, irrelevant = [], 0, 0
    for url, r in review.items():
        d = decisions.get(url)
        if not d:
            continue
        verdict = (d.get("our_match") or "").strip().upper()
        if verdict == "IRRELEVANT":          # šum dát (stránka rankuje na nesúvisiace slovo) alebo nie náš trh
            irrelevant += 1
            continue
        if verdict != "NO MATCH":
            matched_review += 1
            continue
        pattern = (d.get("gap_pattern") or r.get("hint_pattern") or "").strip()
        stocked = (d.get("stocked") or ("n/a" if pattern in ("content", "hub", "howto") else "")).strip()
        gap = {"competitor_url": url, "competitor_domain": r["competitor_domain"],
               "keyword_count": int(float(r["keyword_count"])), "sum_monthly_searches": int(float(r["sum_monthly_searches"])),
               "est_monthly_traffic": float(r["est_monthly_traffic"]), "gap_pattern": pattern, "stocked": stocked,
               "owning_team": (d.get("owning_team") or PATTERNS.get(pattern, ("", ""))[1]).strip(),
               "top_keywords": r["top_keywords"], "ads_landing": (d.get("ads_landing") or "").strip(),
               "in_account": r.get("in_account", ""), "note": d.get("note", ""), "own_host": meta["site"]}
        gap["ads_action"] = ads_action(gap)
        gaps.append(gap)
    gaps.sort(key=lambda g: -g["est_monthly_traffic"])
    problems = validate(gaps, own_paths)
    undecided = [u for u in review if u not in decisions]
    write_csv(run / "gaps.csv", gaps, ["competitor_url", "competitor_domain", "keyword_count", "sum_monthly_searches",
                                       "est_monthly_traffic", "gap_pattern", "stocked", "owning_team", "ads_action",
                                       "ads_landing", "in_account", "top_keywords", "note"])

    print(f"# Medzery oproti konkurencii — {meta['client'] or meta['site']} ({meta['site']}, {meta['geo']}/{meta['lang']}, "
          f"dáta {meta['date']})\n")
    print("## Konkurenti\n")
    print("| Doména | Podiel v SERP | Prekryv v aukcii | Spoločné slová | Skóre |")
    print("|---|---:|---:|---:|---:|")
    for c in meta["competitors"]:
        pct = lambda v: "—" if v in ("", None) else f"{float(v) * 100:.0f} %"
        print(f"| {c['domain']} | {pct(c['serp_share'])} | {pct(c['auction'])} | {c['shared'] or '—'} "
              f"| {c['score'] if c['score'] != '' else 'ručne'} |")
    if not meta["auction"]:
        print("\nAuction Insights nezadané (signál = 0): API ich nemá, z rozhrania cez `--auction`.")
    print(f"\n## Súhrn\n")
    print(f"- Stránky konkurentov: {meta['pages']}; pokryté automaticky {meta['matched']}, po posúdení {matched_review}, "
          f"nesúvisiace {irrelevant}; "
          f"**medzery: {len(gaps)}** (posúdených {len(decisions)} z {meta['review']}; nespárovaných spolu {meta['unmatched']}, "
          f"zvyšok pod hranicou posúdenia).")
    print(f"- Hľadanosť za medzerami: {sk_num(sum(g['sum_monthly_searches'] for g in gaps))} mesačne, odhad návštevnosti "
          f"{sk_num(sum(g['est_monthly_traffic'] for g in gaps))}.")
    print(f"- Naše stránky: {meta['inventory']} (GA4 {meta['inventory_sources']['ga4']}, feed {meta['inventory_sources']['feed']}, "
          f"sitemap {meta['inventory_sources']['sitemap']}). DataForSEO: {sk_num(meta['cost'], 3)} $.")
    if undecided:
        print(f"- ⚠️ Neposúdené riadky review.csv: {len(undecided)}.")
    if problems:
        print(f"- ⚠️ Kontroly: {len(problems)} problémov, napr. {problems[0]}")
    else:
        print("- Kontroly autora: hľadanosť nenulová, žiadna medzera nie je v našom zozname, odhad návštevnosti ≤ hľadanosť ✓")

    print("\n| Typ medzery | Medzier | Hľadanosť/mes. | Tím |")
    print("|---|---:|---:|---|")
    by_pattern = defaultdict(list)
    for g in gaps:
        by_pattern[g["gap_pattern"]].append(g)
    for key, (label, team) in PATTERNS.items():
        if by_pattern.get(key):
            teams = ", ".join(sorted({TEAMS.get(g["owning_team"], g["owning_team"]) for g in by_pattern[key]}))
            print(f"| {label} | {len(by_pattern[key])} | {sk_num(sum(g['sum_monthly_searches'] for g in by_pattern[key]))} "
                  f"| {teams} |")

    def table(rows, title, cols_note):
        if not rows:
            return
        print(f"\n## {title}\n")
        print(f"| Stránka konkurenta | Hlavné slová | Hľadanosť | Návštevnosť | {cols_note} |")
        print("|---|---|---:|---:|---|")
        for g in rows[:15]:
            extra = {"Typ": PATTERNS.get(g["gap_pattern"], (g["gap_pattern"],))[0],
                     "Kam viesť reklamu": g["ads_landing"] or "—",
                     "Tovar": {"yes": "áno", "no": "nie", "n/a": "—"}.get(g["stocked"], "?")}[cols_note]
            print(f"| {cell(g['competitor_url'])} | {cell(g['top_keywords'][:80])} | {sk_num(g['sum_monthly_searches'])} "
                  f"| {sk_num(g['est_monthly_traffic'])} | {cell(extra)} |")

    table(gaps, "Top medzery podľa návštevnosti", "Typ")
    table([g for g in gaps if g["ads_action"] == "pridať slová (stránka existuje)"],
          "Ads hneď: synonymá a témy, ktoré predávame, stránka na reklamu existuje", "Kam viesť reklamu")
    table([g for g in gaps if g["ads_action"] == "po novej stránke"], "SEO / web: nové stránky (potom aj Search)", "Typ")
    table([g for g in gaps if g["stocked"] == "no"], "Sortiment: dopyt bez tovaru", "Tovar")
    table([g for g in gaps if g["owning_team"] == "content"], "Obsah: témy a návody", "Typ")
    print(f"\nCelá tabuľka: {(run / 'gaps.csv').relative_to(ROOT)}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Medzery oproti konkurencii (DataForSEO + GA4 + Google Ads)")
    parser.add_argument("command", choices=["plan", "fetch", "report"])
    parser.add_argument("--client")
    parser.add_argument("--site")
    parser.add_argument("--geo")
    parser.add_argument("--lang")
    parser.add_argument("--ga4-property")
    parser.add_argument("--merchant")
    parser.add_argument("--seeds-file")
    parser.add_argument("--seeds", type=int, default=80)
    parser.add_argument("--competitors", type=int, default=5)
    parser.add_argument("--competitors-list")
    parser.add_argument("--candidates", type=int, default=12)
    parser.add_argument("--auction")
    parser.add_argument("--ignore")
    parser.add_argument("--max-keywords", type=int, default=5000)
    parser.add_argument("--max-cost", type=float)
    parser.add_argument("--review", type=int, default=250)
    parser.add_argument("--run")
    parser.add_argument("--confirm-paid", action="store_true", help="PLATENÉ: povoliť volania DataForSEO (len po súhlase)")
    args = parser.parse_args()
    if not (args.client or args.site):
        parser.error("zadaj --client alebo --site")
    ctx = resolve(args)
    return {"plan": cmd_plan, "fetch": cmd_fetch, "report": cmd_report}[args.command](args, ctx)


if __name__ == "__main__":
    sys.exit(main())

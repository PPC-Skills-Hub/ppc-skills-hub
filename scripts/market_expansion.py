#!/usr/bin/env python3
"""
Expanzia na nové trhy: ktorá krajina sa e-shopu oplatí (Keyword Planner + Google Ads + DataForSEO)
=================================================================================================

ÚČEL
    Z produktového feedu urobí rebríček krajín podľa dopytu, ceny kliku, cien konkurencie a simulovaného ROAS.
    Výklad
    v `operations/playbooks/market-expansion-skill.md` (príkaz `/market-expansion`). Do rebríčka patria aj trhy,
    kde klient už predáva: domáci je kalibrácia, ostatné spätný test (zoradí ich model tak, ako reálne fungujú?).
    Účty skript LEN ČÍTA.

    Kroky (súbory v `operations/market-expansion/<projekt>/`):

      check      ZADARMO. Predpoklady: účet domáceho trhu, feed s `product_type` (koľko kategórií vyjde), trhy so
                 spätným testom, kandidáti, DataForSEO, cenník dopravy; odhad volaní, času a ceny.
      seeds      ZADARMO. Kategórie z `product_type` feedu (cesty rozdelené na úrovne, bez výpredaja a pod prahom
                 počtu produktov) → seeds.csv. Claude doplní dopyt v jazyku domáceho trhu a preklady do jazykov
                 trhov (stĺpce podľa jazyka; značky sa neprekladajú) — playbook.
      keywords   ZADARMO. Keyword Planner (GenerateKeywordIdeas, jeden seed na volanie, aby slovo ostalo pri svojej
                 kategórii) po trhoch; trh s účtom sa volá cez svoj účet (CPC v jeho mene), nový trh cez domáci účet.
                 Čistenie po slovách, nie po seedoch: slovo bez spoločného slova so seedom ide na posúdenie
                 (kw_review_<CC>.csv → keep.csv), slová typu „lacno, výpredaj“ sa označia, nie mažú.
      calibrate  ZADARMO. Pri trhoch s účtom: skutočné CPC bez značky / medián CPC z Keyword Plannera (koeficient),
                 CR a AOV z kampaní bez značky. Nový trh: CPC z Plannera × priemerný koeficient, CR a AOV
                 domáceho trhu (predpoklad, vo výstupe označený) a potrebné CR = CPC × cieľ ROAS ÷ AOV.
      prices     PLATENÉ (DataForSEO SERP), len s --confirm-paid a stropom útraty. Ceny konkurencie pri
                 najpredávanejších produktoch cudzích značiek (products.csv s lokálnym dopytom od Clauda;
                 párovanie značka + číslo modelu, medián, aspoň 3 ponuky) a SERP hlavných seedov (inzerenti, organika
                 → príležitosť v organike). Bez --confirm-paid vypíše plán s cenou.
      score      ZADARMO. Váhy autora, normalizácia min–max v rámci krajín, chýbajúce údaje = 0,5 (data_gaps),
                 penalizácie (ROAS pod hranicou × 0,4; bez CPC × 1/3), kontroly, report.

VÁHY (autor)
    simulovaný ROAS 20 % · cenová konkurencia 15 % · logistika 15 % · dopyt 13 % · ľahkosť vstupu 12 %
    · rast e-commerce 10 % · veľkosť trhu 5 % (strop 95. percentil) · príležitosť v organike 5 % · kúpna sila 5 %

POUŽITIE
    python3 scripts/market_expansion.py check     --project svetloshop --client svetloshop --markets SK:sk:svetloshop,CZ:cs:svetloshop_cz,AT:de
    python3 scripts/market_expansion.py seeds     --project svetloshop --client svetloshop
    python3 scripts/market_expansion.py keywords  --project svetloshop --markets SK:sk:svetloshop,CZ:cs:svetloshop_cz,HU:hu:svetloshop_hu,AT:de
    python3 scripts/market_expansion.py calibrate --project svetloshop
    python3 scripts/market_expansion.py prices    --project svetloshop              # plán a cena (zadarmo)
    python3 scripts/market_expansion.py prices    --project svetloshop --confirm-paid
    python3 scripts/market_expansion.py score     --project svetloshop --viability 3.6

    --markets     KRAJINA:jazyk[:klient], prvý = domáci trh (kalibrácia). Klient = účet z daily-check-config.json,
                  na ktorom trh beží; bez neho nový trh (volá sa cez účet domáceho trhu).
    --min-products  kategória s menším počtom produktov sa vynechá (default 2)
    --refresh     znova stiahnuť Keyword Planner aj pri uložených dátach
    --viability   hranica simulovaného ROAS pre penalizáciu (napr. cieľ ROAS z briefu: 3.6 = 360 %)
    --top-products / --top-seeds   koľko produktov a seedov na trh do SERP (default 12 / 10)
    --max-cost    strop útraty v $ pri prices (default odhad × 1,2)

NASTAVENIE
    GOOGLE_ADS_* (Keyword Planner, kalibrácia), service account Merchant Center (feed), pri prices DATAFORSEO_LOGIN
    a DATAFORSEO_PASSWORD. Krajiny a jazyky sa hľadajú v Google Ads (geo_target_constant, language_constant),
    takže ide akákoľvek krajina, ktorú Keyword Planner podporuje.

OBMEDZENIA
    - Simulovaný ROAS nového trhu stojí na predpoklade CR a AOV domáceho trhu; potrebné CR vedľa neho ukazuje,
      koľko by trh musel konvertovať. Nová značka bez recenzií a vracajúcich sa zákazníkov konvertuje horšie.
    - Autor uvádza, že Keyword Planner nadhodnocuje CPC ~10× — bral však ponuku za zobrazenie navrchu
      (top_of_page_bid). My berieme priemerné CPC (average_cpc) a kalibrujeme ho na vlastných účtoch.
    - Pri malom počte krajín je normalizácia min–max hrubá (najlepší = 1, najhorší = 0).
    - Vlastná značka klienta sa s trhom spárovať nedá → cenová konkurencia 0,5 a v data_gaps.
    - Logistiku, rast e-commerce, veľkosť trhu a HDP skript nesťahuje: sú v countries.csv (logistika od klienta,
      verejné údaje so zdrojom od Clauda). Prázdne = 0,5.

    - Ceny a SERP berie `score` z posledného behu `prices`; keď sa od neho zmenili trhy, products.csv alebo slová
      (run.json), upozorní. Opakovaný beh v ten istý deň ide do priečinka s časom, neprepíše prvý.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import json
import hashlib
import math
import os
import re
import sys
import time
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from statistics import median

from budget_advisor import cell, sk_num                                       # rovnaký priečinok
from competitor_gap import IGNORE, DataForSEO, bare_host, read_csv, write_csv  # rovnaký priečinok
from landing_page_priority import (core_title, is_brand_campaign, load_json, match_offers, merchant_catalog,  # rovnaký priečinok
                                   model_tokens, price_check, serp_offers)
from ngram_search_terms import build_client, date_range, fold                 # rovnaký priečinok
from shopping_query_product import GENERIC, same_word                         # rovnaký priečinok

ROOT = Path(__file__).resolve().parent.parent
ACCOUNTS_PATH = ROOT / "operations" / "daily-check-config.json"
KW_CONFIG_PATH = ROOT / "operations" / "keyword-monitor-config.json"
DATA_DIR = ROOT / "operations" / "market-expansion"

WEIGHTS = {"sim_roas": 0.20, "price_gap_pct": 0.15, "logistics_cost": 0.15, "demand": 0.13, "entry_ease": 0.12,
           "ecom_growth": 0.10, "market_size": 0.05, "organic_opp": 0.05, "gdp_capita": 0.05}
LOWER_IS_BETTER = {"logistics_cost", "price_gap_pct"}   # nižšia doprava a nižšia cena oproti trhu je lepšia
SKIP_TYPES = {"vypredaj", "akcia", "zlavy", "novinky", "darcekove poukazy", "sale", "outlet"}
DEAL_WORDS = {"lacn", "akci", "zlav", "vypred", "levn", "akce", "slev", "vyprod", "olcs", "akcio", "kedvezm", "leara",
              "gunst", "billig", "angebot", "rabatt", "sale", "reduz", "tanio", "promocj", "wyprzed", "ieftin",
              "reduc", "oferta", "jeftin", "popust", "akcij", "poceni", "znizan"}
KP_PAUSE = 4                 # s medzi volaniami Keyword Plannera
KP_MAX_IDEAS = 1000
COST_SERP = 0.0035           # $ za SERP hĺbky 20 (zostatok účtu 19. 10. 2026)
COST_SERP10 = 0.002          # $ za SERP hĺbky 10
ORGANIC_SHOPS_STRONG = 3     # seed je „obsadený“, keď je v organickom top 10 aspoň toľko e-shopov trhu
MIN_FACTORS = 6              # krajina hodnotená menej ako 6 z 9 faktormi skutočnými dátami sa označí (autor)


# ---------- čisté výpočty (testované v tests/test_market_expansion.py) ----------

def split_types(types: dict[str, int], min_products: int) -> list[dict]:
    """Cesty `product_type` → kategórie po úrovniach s počtom produktov (vrátane podkategórií). Výpredaj a podobné
    všeobecné uzly vynechá; každá kategória si drží celú cestu, z ktorej pochádza."""
    levels: dict[str, dict] = {}
    for path, n in types.items():
        parts = [p.strip() for p in path.split(">") if p.strip()]
        for i, part in enumerate(parts):
            if fold(part) in SKIP_TYPES:
                break
            key = fold(part)
            lv = levels.setdefault(key, {"name": part, "path": " > ".join(parts[:i + 1]), "products": 0, "depth": i})
            lv["products"] += n
    return sorted([lv for lv in levels.values() if lv["products"] >= min_products],
                  key=lambda lv: (lv["path"].split(" > ")[0], lv["depth"], -lv["products"]))


def relevant(keyword: str, seed: str) -> bool:
    """Slovo patrí k seedu, keď má s ním spoločné slovo (aj v inom tvare). Inak ide na posúdenie, nemaže sa."""
    seed_words = [w for w in fold(seed).split() if w not in GENERIC and len(w) >= 3]
    words = fold(keyword).split()
    return any(any(same_word(s, w) for w in words) for s in seed_words)


def deal_intent(keyword: str) -> bool:
    return any(w.startswith(d) for w in fold(keyword).split() for d in DEAL_WORDS)


def kp_median_cpc(rows: list[dict]) -> float | None:
    cpcs = [r["cpc"] for r in rows if r.get("cpc")]
    return median(cpcs) if cpcs else None


def simulate(cpc: float | None, cr: float | None, aov: float | None, target: float | None) -> dict:
    """ROAS = AOV × CR ÷ CPC (autor) a potrebné CR = CPC × cieľ ÷ AOV (naše doplnenie)."""
    sim = aov * cr / cpc if cpc and cr and aov else None
    need = cpc * target / aov if cpc and target and aov else None
    return {"sim_roas": sim, "required_cr": need}


ENTRY_ITEMS = ("eu", "same_currency", "language_covered", "payment_fit")
YES = ("1", "áno", "ano", "yes", "true")


def entry_ease(row: dict) -> float | None:
    """Kontrolný zoznam 0–4 (autor): EÚ, rovnaká mena ako domáci trh, jazyk pokrytý, platby sedia
    (dobierka sa nečaká alebo ju klient ponúka). Prázdna položka = neznáme = 0,5 bodu (ako chýbajúci údaj
    v celom modeli), nie „nie“; všetky prázdne = None. Ktoré chýbajú, povie `entry_missing`."""
    items = [(row.get(k) or "").strip().lower() for k in ENTRY_ITEMS]
    if all(v == "" for v in items):
        return None
    return sum(0.5 if v == "" else (1.0 if v in YES else 0.0) for v in items)


def entry_missing(row: dict) -> list[str]:
    """Položky ľahkosti vstupu bez údaja (len pri čiastočne vyplnenom riadku; úplne prázdny rieši data_gaps)."""
    missing = [k for k in ENTRY_ITEMS if not (row.get(k) or "").strip()]
    return missing if len(missing) < len(ENTRY_ITEMS) else []


def normalize(values: dict[str, float | None], invert: bool = False, cap_q: float | None = None) -> dict[str, float | None]:
    """Min–max 0–1 v rámci krajín; chýbajúce ostanú None. `cap_q` = strop na percentile pred škálovaním."""
    present = {k: v for k, v in values.items() if v is not None}
    if not present:
        return {k: None for k in values}
    vals = sorted(present.values())
    if cap_q is not None and len(vals) > 1:
        pos = (len(vals) - 1) * cap_q
        cap = vals[math.floor(pos)] + (vals[math.ceil(pos)] - vals[math.floor(pos)]) * (pos - math.floor(pos))
        present = {k: min(v, cap) for k, v in present.items()}
    lo, hi = min(present.values()), max(present.values())
    out = {}
    for k in values:
        if k not in present:
            out[k] = None
        elif hi == lo:
            out[k] = 0.5
        else:
            x = (present[k] - lo) / (hi - lo)
            out[k] = 1 - x if invert else x
    return out


def score_markets(raw: dict[str, dict], viability: float | None) -> list[dict]:
    """Vážené skóre s chýbajúcimi údajmi 0,5 a penalizáciami v poradí autora (ROAS, potom CPC)."""
    countries = list(raw)
    norm = {}
    for factor in WEIGHTS:
        norm[factor] = normalize({c: raw[c].get(factor) for c in countries}, invert=factor in LOWER_IS_BETTER,
                                 cap_q=0.95 if factor == "market_size" else None)
    rows = []
    for c in countries:
        gaps = [f for f in WEIGHTS if norm[f][c] is None]
        few = len(WEIGHTS) - len(gaps) < MIN_FACTORS
        if raw[c].get("entry_missing"):          # čiastočne vyplnená ľahkosť vstupu: počíta sa, ale priznáme neistotu
            gaps.append("entry_ease_partial")
        s = sum(WEIGHTS[f] * (0.5 if norm[f][c] is None else norm[f][c]) for f in WEIGHTS)
        penalties = []
        if viability and raw[c].get("sim_roas") is not None and raw[c]["sim_roas"] < viability:
            s *= 0.4
            penalties.append("roas")
        if raw[c].get("avg_cpc") is None:
            s *= 1 / 3
            penalties.append("no_cpc")
        rows.append({"country": c, "score": round(s * 100, 1), "penalties": penalties, "data_gaps": gaps,
                     "few_factors": few, **raw[c]})
    return sorted(rows, key=lambda r: (-r["score"], -(r.get("demand") or 0)))


def organic_opportunity(serps: list[list[str]], shops_strong: int = ORGANIC_SHOPS_STRONG) -> float | None:
    """Podiel seedov, kde v organickom top 10 nie sú aspoň `shops_strong` e-shopy trhu (doména bez IGNORE)."""
    if not serps:
        return None
    weak = sum(1 for domains in serps if sum(1 for d in domains if not any(p in d for p in IGNORE)) < shops_strong)
    return weak / len(serps)


# ---------- Google Ads (Keyword Planner, krajiny, kalibrácia) ----------

def ads_client(account: dict):
    return build_client(account.get("login_customer_id") or os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))


def geo_lang_ids(client, customer_id: str, country: str, lang: str) -> tuple[int, int]:
    ga = client.get_service("GoogleAdsService")
    geo = list(ga.search(customer_id=customer_id, query=(
        "SELECT geo_target_constant.id FROM geo_target_constant "
        f"WHERE geo_target_constant.country_code = '{country}' AND geo_target_constant.target_type = 'Country'")))
    lng = list(ga.search(customer_id=customer_id, query=(
        f"SELECT language_constant.id FROM language_constant WHERE language_constant.code = '{lang}'")))
    if not geo or not lng:
        raise SystemExit(f"Krajina {country} alebo jazyk {lang} v Google Ads neexistuje.")
    return geo[0].geo_target_constant.id, lng[0].language_constant.id


def kp_ideas(client, customer_id: str, geo_id: int, lang_id: int, seed: str) -> list[dict]:
    from keyword_planner import month_range, with_retry   # rovnaký priečinok
    svc = client.get_service("KeywordPlanIdeaService")
    req = client.get_type("GenerateKeywordIdeasRequest")
    req.customer_id = customer_id
    req.language = f"languageConstants/{lang_id}"
    req.geo_target_constants.append(f"geoTargetConstants/{geo_id}")
    req.include_adult_keywords = False
    req.keyword_plan_network = client.enums.KeywordPlanNetworkEnum.GOOGLE_SEARCH
    req.historical_metrics_options = month_range(client, 12)
    req.keyword_seed.keywords.append(seed)
    req.page_size = KP_MAX_IDEAS

    def run():
        out = []
        for idea in svc.generate_keyword_ideas(request=req):
            m = idea.keyword_idea_metrics
            months = {f"{v.year}-{v.month.value - 1:02d}": v.monthly_searches for v in m.monthly_search_volumes}
            out.append({"keyword": idea.text, "volume": m.avg_monthly_searches or 0,
                        "competition": m.competition.name if m.competition else "",
                        "cpc": (m.average_cpc_micros or 0) / 1e6 or None,
                        "bid_low": (m.low_top_of_page_bid_micros or 0) / 1e6 or None,
                        "bid_high": (m.high_top_of_page_bid_micros or 0) / 1e6 or None,
                        "months": json.dumps(months)})
            if len(out) >= KP_MAX_IDEAS:
                break
        return out
    return with_retry(run)


def account_economics(account: dict, days: int, brand: list[str]) -> dict:
    """Kampane bez značky (Search, Shopping, PMax): CPC, CR, AOV, ROAS a CPC samotného Searchu, v mene účtu."""
    client = ads_client(account)
    ga = client.get_service("GoogleAdsService")
    start, end = date_range(days)
    tot = defaultdict(float)
    folded = [fold(b) for b in brand if b.strip()]
    for row in ga.search(customer_id=account["customer_id"], query=f"""
            SELECT campaign.name, campaign.advertising_channel_type, metrics.clicks, metrics.cost_micros,
                   metrics.conversions, metrics.conversions_value
            FROM campaign WHERE segments.date BETWEEN '{start}' AND '{end}'
              AND campaign.advertising_channel_type IN ('SEARCH', 'SHOPPING', 'PERFORMANCE_MAX') AND metrics.clicks > 0"""):
        if is_brand_campaign(row.campaign.name, folded):   # „nonbrand“ a „bez brandu“ brandové nie sú
            continue
        m = row.metrics
        tot["clicks"] += m.clicks
        tot["cost"] += m.cost_micros / 1e6
        tot["conv"] += m.conversions
        tot["value"] += m.conversions_value
        if row.campaign.advertising_channel_type.name == "SEARCH":
            tot["s_clicks"] += m.clicks
            tot["s_cost"] += m.cost_micros / 1e6
    currency = list(ga.search(customer_id=account["customer_id"], query="SELECT customer.currency_code FROM customer"))[0]
    return {"currency": currency.customer.currency_code, "clicks": tot["clicks"], "cost": tot["cost"],
            "cpc": tot["cost"] / tot["clicks"] if tot["clicks"] else None,
            "search_cpc": tot["s_cost"] / tot["s_clicks"] if tot["s_clicks"] else None,
            "cr": tot["conv"] / tot["clicks"] if tot["clicks"] else None,
            "aov": tot["value"] / tot["conv"] if tot["conv"] else None,
            "roas": tot["value"] / tot["cost"] if tot["cost"] else None}


def top_products(account: dict, days: int, n: int, own_brand: list[str]) -> list[dict]:
    """Najpredávanejšie produkty cudzích značiek domáceho trhu (hodnota konverzií v Shoppingu/PMax)."""
    client = ads_client(account)
    ga = client.get_service("GoogleAdsService")
    start, end = date_range(days)
    value = defaultdict(float)
    for row in ga.search(customer_id=account["customer_id"], query=f"""
            SELECT segments.product_item_id, segments.product_brand, segments.product_title, metrics.conversions_value
            FROM shopping_performance_view WHERE segments.date BETWEEN '{start}' AND '{end}' AND metrics.conversions_value > 0"""):
        key = (row.segments.product_item_id, row.segments.product_brand, row.segments.product_title)
        value[key] += row.metrics.conversions_value
    own = [fold(b) for b in own_brand]
    out = []
    for (pid, brand, title), v in sorted(value.items(), key=lambda x: -x[1]):
        if not brand or any(o and o in fold(brand) for o in own) or not any(model_tokens(title)):
            continue
        out.append({"offer_id": pid, "brand": brand, "title": core_title(title), "value": round(v, 2)})
        if len(out) >= n:
            break
    return out


# ---------- príkazy ----------

def project_dir(args) -> Path:
    d = DATA_DIR / args.project
    d.mkdir(parents=True, exist_ok=True)
    return d


def parse_markets(spec: str) -> list[dict]:
    out = []
    for part in [p.strip() for p in spec.split(",") if p.strip()]:
        bits = part.split(":")
        out.append({"country": bits[0].upper(), "lang": bits[1].lower(), "client": bits[2] if len(bits) > 2 else ""})
    return out


def accounts_by_client() -> dict[str, dict]:
    return {a["client"]: a for a in load_json(ACCOUNTS_PATH).get("accounts", [])}


def cmd_check(args) -> int:
    """Predpoklady analýzy (zadarmo, len číta): čo je pripravené, čo chýba, odhad volaní, času a ceny."""
    accounts = accounts_by_client()
    markets = parse_markets(args.markets) if args.markets else []
    home = accounts.get(args.client or (markets[0]["client"] if markets else ""))
    ok = lambda b: "✅" if b else "❌"
    print(f"# Predpoklady — expanzia na nové trhy ({args.project})\n")
    print("| Čo | Stav | Prečo to treba |")
    print("|---|---|---|")
    print(f"| Účet Google Ads domáceho trhu v `daily-check-config.json` | {ok(home)} {home['name'] if home else ''} "
          f"| Keyword Planner (zadarmo) a kalibrácia CPC, CR a AOV |")
    mc, n_types, coverage, n_seeds = None, 0, 0.0, 0
    if home:
        mc = project_merchant(project_dir(args), args.merchant, home["client"], home["customer_id"])
    if mc:
        try:
            products, _ = merchant_catalog(mc, with_benchmark=False)
            typed = [p for p in products if p.get("product_type")]
            coverage = len(typed) / len(products) if products else 0
            types = defaultdict(int)
            for p in typed:
                types[p["product_type"]] += 1
            n_types, n_seeds = len(types), len(split_types(types, args.min_products))
            print(f"| Feed v Merchant Center s `product_type` | {ok(coverage >= 0.5)} {mc}: {len(products)} produktov, "
                  f"typ vyplnený pri {coverage:.0%} → ~{n_seeds} kategórií | seedy (kategórie) pre výskum |")
        except (SystemExit, Exception) as error:
            print(f"| Feed v Merchant Center | ❌ {str(error)[:80]} | seedy (kategórie) pre výskum |")
    else:
        print("| Feed v Merchant Center | ❌ nie je v registri (zadaj --merchant) | seedy (kategórie) pre výskum |")
    live = [m for m in markets[1:] if accounts.get(m["client"])]
    new = [m for m in markets[1:] if not accounts.get(m["client"])]
    print(f"| Trhy, kde klient už predáva (spätný test) | {'✅ ' + ', '.join(m['country'] for m in live) if live else '⚠️ žiadne'} "
          f"| CR nového trhu z ich priemeru; bez nich CR domáceho trhu (optimistické) |")
    print(f"| Kandidátske krajiny | {'✅ ' + ', '.join(m['country'] for m in new) if new else '❌ nezadané'} "
          f"| kam vie klient doručiť (logistika rozhoduje skôr ako veľkosť trhu) |")
    has_dfs = bool(os.environ.get("DATAFORSEO_LOGIN") and os.environ.get("DATAFORSEO_PASSWORD"))
    print(f"| Prístup k DataForSEO (voliteľné, platené) | {'✅' if has_dfs else '⚠️ chýba'} | ceny konkurencie a SERP; "
          f"bez neho cenový faktor 0,5 |")
    countries = {r["country"].upper(): r for r in read_csv(project_dir(args) / "countries.csv")}
    logistics = [c for c, r in countries.items() if r.get("logistics_cost", "").strip()]
    print(f"| Cenník dopravcu (od klienta) | {'✅ ' + ', '.join(logistics) if logistics else '⚠️ nie je'} "
          f"| logistika 15 % skóre; bez neho 0,5 všade |")
    print("| Cieľ ROAS (brief) | zadať pri `score --viability` | hranica penalizácie a potrebné CR |")
    calls = n_seeds * max(len(markets), 1)
    serp = (args.top_products * max(len(new), 1) + args.top_seeds * max(len(markets), 1))
    print(f"\n**Odhad:** Keyword Planner ~{calls} volaní (~{sk_num(calls * 5.5 / 60)} min, zadarmo; pri ~{n_seeds} "
          f"kategóriách × {max(len(markets), 1)} trhoch). SERP (platené, po súhlase) najviac ~{serp} dopytov "
          f"(~{sk_num(serp * COST_SERP, 2)} $). Od klienta: cenník dopravy, plán webu v jazyku trhu, montáž/servis, "
          f"DPH (OSS), platby.")
    return 0


def project_merchant(pdir: Path, explicit: str | None, client: str, customer_id: str) -> str | None:
    """Merchant Center ID: --merchant, inak uložené v projekte (project.json zo `seeds`), inak register.
    Bez registra (kolega) tak `prices` použije ten istý feed ako `seeds`."""
    if explicit:
        return explicit
    saved = load_json(pdir / "project.json").get("merchant") if (pdir / "project.json").exists() else None
    if saved:
        return saved
    from landing_page_priority import hub_ids
    return hub_ids(client, customer_id).get("merchant")


def cmd_seeds(args) -> int:
    account = accounts_by_client().get(args.client)
    pdir = project_dir(args)
    mc = project_merchant(pdir, args.merchant, args.client, account["customer_id"] if account else "")
    if not mc:
        print("Chýba Merchant Center: zadaj --merchant.")
        return 1
    (pdir / "project.json").write_text(json.dumps({"client": args.client, "merchant": mc}, ensure_ascii=False, indent=2),
                                       encoding="utf-8")
    products, _ = merchant_catalog(mc, with_benchmark=False)
    types = defaultdict(int)
    for p in products:
        if p.get("product_type"):
            types[p["product_type"]] += 1
    levels = split_types(types, args.min_products)
    path = project_dir(args) / "seeds.csv"
    old = {r["seed_id"]: r for r in read_csv(path)}
    rows = []
    for i, lv in enumerate(levels, 1):
        sid = fold(lv["path"]).replace(" ", "-")[:80]
        rows.append({**{k: v for k, v in old.get(sid, {}).items()}, "seed_id": sid, "category": lv["name"],
                     "product_type": lv["path"], "products": lv["products"]})
    cols = ["seed_id", "category", "product_type", "products", "home_query"] + \
        sorted({k for r in rows for k in r if k.startswith("q_")})
    write_csv(path, rows, cols)
    print(f"# Seedy — {args.project}\n\n- Feed {mc}: {len(products)} produktov, {len(types)} typov produktu → "
          f"{len(levels)} kategórií (aspoň {args.min_products} produkty, bez výpredaja)\n- Uložené: {path.relative_to(ROOT)}")
    print("\nĎalej: Claude doplní `home_query` (ako by kategóriu hľadal zákazník domáceho trhu) a stĺpce `q_<jazyk>` "
          "(napr. q_de) s prekladom dopytu — playbook, krok 2. Značky a modely sa neprekladajú.")
    return 0


def cmd_keywords(args) -> int:
    markets = parse_markets(args.markets)
    pdir = project_dir(args)
    seeds = read_csv(pdir / "seeds.csv")
    if not seeds:
        print("Chýba seeds.csv: najprv `seeds`.")
        return 1
    accounts = accounts_by_client()
    home = accounts.get(markets[0]["client"])
    if not home:
        print("Domáci trh (prvý v --markets) musí mať účet: KRAJINA:jazyk:klient.")
        return 1
    (pdir / "markets.json").write_text(json.dumps(markets, ensure_ascii=False, indent=2), encoding="utf-8")
    for i, m in enumerate(markets):
        col = "home_query" if i == 0 else f"q_{m['lang']}"
        current = {s["seed_id"]: s[col].strip() for s in seeds if (s.get(col) or "").strip()}
        out = pdir / f"keywords_{m['country']}.csv"
        state = pdir / f"keywords_{m['country']}.seeds.json"
        if not current:
            print(f"{m['country']}: v seeds.csv chýba stĺpec {col} s dopytmi — doplň preklad.", file=sys.stderr)
            continue
        existing = [] if args.refresh else read_csv(out)
        done = {} if args.refresh or not out.exists() else load_json(state)   # stav platí len s uloženým CSV
        rows, todo, changed = kw_plan(current, existing, done, args.refresh)
        if changed:
            print(f"{m['country']}: zmenený dopyt pri {len(changed)} seedoch ({', '.join(changed[:5])}…) — stiahnu sa znova.",
                  file=sys.stderr)
        if not todo:
            print(f"{m['country']}: uložené a aktuálne ({out.name}), preskakujem (--refresh stiahne znova).", file=sys.stderr)
            continue
        if rows:
            print(f"{m['country']}: pokračujem, {len(current) - len(todo)} seedov už uložených, zostáva {len(todo)}.",
                  file=sys.stderr)
        account = accounts.get(m["client"]) or home
        client = ads_client(account)
        geo_id, lang_id = geo_lang_ids(client, account["customer_id"], m["country"], m["lang"])
        valid = {sid: q for sid, q in current.items() if sid not in todo}
        save_keywords(out, state, rows, valid)         # aj odobraté/zmenené seedy hneď von zo súboru
        for j, sid in enumerate(todo, 1):
            query = current[sid]
            print(f"Keyword Planner {m['country']} {j}/{len(todo)} {query}…", file=sys.stderr)
            for idea in kp_ideas(client, account["customer_id"], geo_id, lang_id, query):
                rows.append({"seed_id": sid, "seed_query": query, **idea})
            valid[sid] = query
            save_keywords(out, state, rows, valid)     # checkpoint po každom seede: prerušený beh pokračuje
            time.sleep(KP_PAUSE)
        print(f"{m['country']}: {len(rows)} nápadov z {len(valid)} seedov → {out.name}", file=sys.stderr)
    write_reviews(pdir, markets)
    return 0


KW_COLS = ["seed_id", "seed_query", "keyword", "volume", "competition", "cpc", "bid_low", "bid_high", "months"]


def kw_plan(current: dict[str, str], existing: list[dict], done: dict[str, str],
            refresh: bool) -> tuple[list[dict], list[str], list[str]]:
    """Čo z Keyword Plannera ponechať a čo stiahnuť. `current` = seed_id → dopyt zo seeds.csv, `existing` = riadky
    uloženého keywords_<CC>.csv, `done` = seed_id → dopyt, s ktorým sa seed stiahol (keywords_<CC>.seeds.json;
    pri starších dátach bez neho sa odvodí z riadkov). Vráti (ponechané riadky, seedy na stiahnutie, seedy
    so zmeneným dopytom). Seed s inou formuláciou alebo odobratý zo seeds.csv sa zo súboru odstráni."""
    if refresh:
        return [], list(current), []
    done = dict(done) or {r["seed_id"]: r["seed_query"] for r in existing}
    valid = {sid for sid, q in done.items() if current.get(sid) == q}
    keep = [r for r in existing if r["seed_id"] in valid and r.get("seed_query") == current[r["seed_id"]]]
    todo = [sid for sid in current if sid not in valid]
    changed = [sid for sid, q in done.items() if sid in current and current[sid] != q]
    return keep, todo, changed


def save_keywords(out: Path, state: Path, rows: list[dict], done: dict[str, str]) -> None:
    """Zápis cez dočasný súbor (prerušenie nezanechá polovičné CSV) + zoznam hotových seedov s ich dopytom."""
    tmp = out.with_suffix(".tmp")
    write_csv(tmp, rows, KW_COLS)
    os.replace(tmp, out)
    state.write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")


def cleaned(pdir: Path, country: str, own_brand: list[str]) -> list[dict]:
    """Slová trhu po čistení: bez značky klienta, bez duplicít (slovo patrí seedu s najväčšou hľadanosťou),
    nesúvisiace s výnimkou tých, ktoré Claude zachránil v keep.csv; s označením výhodnej kúpy."""
    keep = {(r["country"], fold(r["keyword"])) for r in read_csv(pdir / "keep.csv") if r.get("keep", "1") != "0"}
    own = [fold(b).replace(" ", "") for b in own_brand if b.strip()]
    best: dict[str, dict] = {}
    for r in read_csv(pdir / f"keywords_{country}.csv"):
        k = fold(r["keyword"])
        if any(o and o in k.replace(" ", "") for o in own):
            continue
        rel = relevant(r["keyword"], r["seed_query"]) or (country, k) in keep
        if not rel:
            continue
        row = {**r, "volume": int(float(r["volume"] or 0)), "cpc": float(r["cpc"]) if r.get("cpc") else None,
               "deal": deal_intent(r["keyword"])}
        if k not in best or row["volume"] > best[k]["volume"]:
            best[k] = row
    return list(best.values())


def write_reviews(pdir: Path, markets: list[dict]) -> None:
    for m in markets:
        rows = read_csv(pdir / f"keywords_{m['country']}.csv")
        junk = [r for r in rows if not relevant(r["keyword"], r["seed_query"])]
        junk.sort(key=lambda r: -float(r["volume"] or 0))
        seen, out = set(), []
        for r in junk:
            if fold(r["keyword"]) in seen:
                continue
            seen.add(fold(r["keyword"]))
            out.append({"country": m["country"], "keyword": r["keyword"], "volume": r["volume"], "seed_query": r["seed_query"]})
            if len(out) >= 150:
                break
        write_csv(pdir / f"kw_review_{m['country']}.csv", out, ["country", "keyword", "volume", "seed_query"])


def cmd_calibrate(args) -> int:
    pdir = project_dir(args)
    markets = json.loads((pdir / "markets.json").read_text(encoding="utf-8"))
    accounts = accounts_by_client()
    kw = load_json(KW_CONFIG_PATH).get("clients", {})
    brand = kw.get(markets[0]["client"], {}).get("brand", [])
    out = {"date": date.today().isoformat(), "days": args.days, "markets": {}}
    for m in markets:
        rows = cleaned(pdir, m["country"], brand)
        entry = {"kp_median_cpc": kp_median_cpc(rows), "demand": sum(r["volume"] for r in rows), "keywords": len(rows),
                 "deal_share": (sum(r["volume"] for r in rows if r["deal"]) / sum(r["volume"] for r in rows)) if rows else None}
        acc = accounts.get(m["client"])
        if acc:
            eco = account_economics(acc, args.days, kw.get(m["client"], {}).get("brand", brand))
            entry.update(eco)
            entry["coef"] = eco["cpc"] / entry["kp_median_cpc"] if eco["cpc"] and entry["kp_median_cpc"] else None
        out["markets"][m["country"]] = entry
    coefs = [v["coef"] for v in out["markets"].values() if v.get("coef")]
    out["coef_mean"] = sum(coefs) / len(coefs) if coefs else None
    home = out["markets"][markets[0]["country"]]
    # CR nového trhu: priemer zahraničných trhov klienta (nová značka v cudzej krajine), inak domáci trh.
    # Domáce CR má za sebou známosť značky a vracajúcich sa zákazníkov — pre nový trh je optimistické.
    foreign = [out["markets"][m["country"]]["cr"] for m in markets[1:]
               if accounts.get(m["client"]) and out["markets"][m["country"]].get("cr")]
    out["new_market_cr"] = sum(foreign) / len(foreign) if foreign else home.get("cr")
    out["new_market_cr_source"] = (f"priemer zahraničných trhov klienta ({len(foreign)})" if foreign else "domáci trh")
    for m in markets:
        e = out["markets"][m["country"]]
        if not accounts.get(m["client"]):           # nový trh: CPC z Plannera × koeficient, CR a AOV predpoklad
            e["cpc"] = e["kp_median_cpc"] * out["coef_mean"] if e.get("kp_median_cpc") and out["coef_mean"] else None
            e["cr"], e["aov"], e["assumed"] = out["new_market_cr"], home.get("aov"), True
            e["cr_home"] = home.get("cr")
            e["currency"] = home.get("currency")   # Planner sa pri novom trhu volá cez domáci účet
    (pdir / "calibration.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"# Kalibrácia — {args.project} ({args.days} dní, kampane bez značky)\n")
    print("| Trh | Mena | CPC Planner (medián) | CPC účet | Koeficient | CR | AOV | ROAS účtu | Dopyt/mes. | Slov |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for c, e in out["markets"].items():
        f = lambda x, d=2: "—" if x is None else sk_num(x, d)
        print(f"| {c}{' (predpoklad)' if e.get('assumed') else ''} | {e.get('currency', '')} | {f(e.get('kp_median_cpc'))} "
              f"| {f(e.get('cpc'))} | {f(e.get('coef'))} | {'—' if e.get('cr') is None else sk_num(e['cr'] * 100, 1) + ' %'} "
              f"| {f(e.get('aov'), 0)} | {f(e.get('roas'))} | {sk_num(e['demand'])} | {e['keywords']} |")
    print(f"\nPriemerný koeficient CPC (účet ÷ Planner): {sk_num(out['coef_mean'], 2) if out['coef_mean'] else '—'}. "
          f"Pri nových trhoch CPC = Planner × koeficient, AOV domáceho trhu a CR = {out['new_market_cr_source']} "
          f"({sk_num((out['new_market_cr'] or 0) * 100, 1)} %; predpoklad).")
    return 0


def cmd_prices(args) -> int:
    pdir = project_dir(args)
    markets = json.loads((pdir / "markets.json").read_text(encoding="utf-8"))
    accounts = accounts_by_client()
    kw = load_json(KW_CONFIG_PATH).get("clients", {})
    brand = kw.get(markets[0]["client"], {}).get("brand", [])
    prod_path = pdir / "products.csv"
    if not prod_path.exists():
        home_acc = accounts[markets[0]["client"]]
        prods = top_products(home_acc, args.days, args.top_products, brand)
        mc = project_merchant(pdir, args.merchant, markets[0]["client"], home_acc["customer_id"])
        if not mc:
            print("⚠️ Merchant Center nenájdený (--merchant, project.json ani register): products.csv bez našich cien, "
                  "cenová medzera sa nespočíta.", file=sys.stderr)
        if mc:   # naša cena z feedu domáceho trhu (offer ID v Ads je malými písmenami)
            feed = {p["offer_id"].lower(): p["price"] for p in merchant_catalog(mc, with_benchmark=False)[0]}
            for p in prods:
                p["price"] = feed.get(p["offer_id"].lower(), "")
        write_csv(prod_path, prods, ["offer_id", "brand", "title", "value", "price"] +
                  [f"q_{m['lang']}" for m in markets[1:]] + [f"price_{m['country']}" for m in markets[1:]])
        print(f"Zapísané {prod_path.relative_to(ROOT)} ({len(prods)} produktov cudzích značiek s číslom modelu). "
              f"Claude doplní lokálny dopyt `q_<jazyk>` (značka + model + druh produktu v jazyku trhu), potom znova `prices`.")
        return 0
    prods = read_csv(prod_path)
    plan = []
    for i, m in enumerate(markets):
        col = "title" if i == 0 else f"q_{m['lang']}"
        for p in prods:
            if (p.get(col) or "").strip():
                plan.append(("product", m, p, p[col].strip()))
        top_seeds = sorted(cleaned(pdir, m["country"], brand), key=lambda r: -r["volume"])
        seen = []
        for r in top_seeds:
            if r["seed_query"] not in seen:
                seen.append(r["seed_query"])
            if len(seen) >= args.top_seeds:
                break
        plan += [("seed", m, None, q) for q in seen]
    cost = sum(COST_SERP if kind == "product" else COST_SERP10 for kind, *_ in plan)
    if not args.confirm_paid:
        print(f"# Plán cien a SERP — {args.project}\n\n- Produkty: {sum(1 for k, *_ in plan if k == 'product')} dopytov "
              f"(hĺbka 20), seedy: {sum(1 for k, *_ in plan if k == 'seed')} dopytov (hĺbka 10)\n"
              f"- **Odhad: ~{sk_num(cost, 2)} $** (DataForSEO), strop pri spustení {sk_num(cost * 1.2, 2)} $\n\n"
              f"PLATENÉ — spustiť len po potvrdení používateľom:\n"
              f"`python3 scripts/market_expansion.py prices --project {args.project} --confirm-paid`")
        return 0
    if not (os.environ.get("DATAFORSEO_LOGIN") and os.environ.get("DATAFORSEO_PASSWORD")):
        print("Chýba DATAFORSEO_LOGIN / DATAFORSEO_PASSWORD v ~/.zshrc.")
        return 1
    dfs = DataForSEO(args.max_cost or cost * 1.2)
    accounts_geo = {}
    res_products, res_seeds = [], []
    for kind, m, p, query in plan:
        account = accounts.get(m["client"]) or accounts[markets[0]["client"]]
        if m["country"] not in accounts_geo:
            accounts_geo[m["country"]] = geo_lang_ids(ads_client(account), account["customer_id"], m["country"], m["lang"])[0]
        print(f"SERP {m['country']} {query[:50]}…", file=sys.stderr)
        res = dfs.post("serp/google/organic/live/advanced", {"keyword": query[:200], "location_code": accounts_geo[m["country"]],
                                                            "language_code": m["lang"], "depth": 20 if kind == "product" else 10},
                       COST_SERP if kind == "product" else COST_SERP10)
        items = (res or {}).get("items") or []
        if kind == "product":
            matched = [(t, pr) for t, pr in serp_offers(items) if match_offers(p["title"], p["brand"], [(t, pr)])]
            check = price_check(None, [pr for _, pr in matched])
            res_products.append({"country": m["country"], "offer_id": p["offer_id"], "query": query,
                                 "median": check["median"], "cheapest": check["cheapest"], "offers": check["n"],
                                 "matched": " | ".join(f"{pr:.2f} {t[:70]}" for t, pr in matched)})
        else:
            organic = [bare_host(i.get("domain") or "") for i in items if i.get("type") == "organic" and (i.get("rank_group") or 99) <= 10]
            paid = [bare_host(i.get("domain") or "") for i in items if i.get("type") == "paid"]
            res_seeds.append({"country": m["country"], "query": query, "organic": organic, "paid": paid,
                              "paid_titles": [i.get("title") for i in items if i.get("type") == "paid"][:5]})
    run = new_run_dir(pdir, datetime.now())
    run.mkdir()
    write_csv(run / "prices.csv", res_products, ["country", "offer_id", "query", "median", "cheapest", "offers", "matched"])
    (run / "serp_seeds.json").write_text(json.dumps(res_seeds, ensure_ascii=False, indent=2), encoding="utf-8")
    (run / "run.json").write_text(json.dumps({"created": datetime.now().isoformat(timespec="seconds"),
                                              "spent_usd": round(dfs.spent, 4), **run_inputs(pdir, markets)},
                                             ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Hotové: {run.relative_to(ROOT)}; minuté {sk_num(dfs.spent, 3)} $.")
    return 0


def new_run_dir(pdir: Path, now: datetime) -> Path:
    """Priečinok behu cien: dátum, a ak už v ten deň beh je, dátum + čas (druhý beh neprepíše prvý).
    Názvy sa radia abecedne aj chronologicky (2026-10-19 < 2026-10-19-231500 < 2026-10-20)."""
    d = pdir / now.date().isoformat()
    return d if not d.exists() else pdir / f"{now.date().isoformat()}-{now:%H%M%S}"


def file_hash(path: Path) -> str | None:
    return hashlib.sha1(path.read_bytes()).hexdigest()[:12] if path.exists() else None


def run_inputs(pdir: Path, markets: list[dict]) -> dict:
    """Vstupy, z ktorých beh cien vychádza: trhy, products.csv (dopyty produktov) a slová trhov (SERP seedov)."""
    return {"markets": [m["country"] for m in markets],
            "files": {name: file_hash(pdir / name) for name in
                      ["products.csv"] + [f"keywords_{m['country']}.csv" for m in markets]}}


def run_mismatch(pdir: Path, run: Path | None, markets: list[dict]) -> list[str]:
    """Upozornenia, keď beh cien nesedí s aktuálnym projektom (iné trhy, zmenené produkty alebo slová)."""
    if run is None:
        return []
    meta_path = run / "run.json"
    if not meta_path.exists():
        return [f"Beh cien {run.name} nemá záznam vstupov (run.json). Over, že sa od neho nezmenili trhy, "
                f"products.csv ani slová; inak spusti `prices` znova."]
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    now = run_inputs(pdir, markets)
    warn = []
    missing = [c for c in now["markets"] if c not in meta.get("markets", [])]
    if missing:
        warn.append(f"Trhy bez cien v behu {run.name}: {', '.join(missing)} (cenový faktor a organika = 0,5).")
    for name, h in now["files"].items():
        old = meta.get("files", {}).get(name)
        if h and old and h != old:
            what = "dopyty produktov" if name == "products.csv" else f"slová trhu {name[9:11]} (seedy pre SERP)"
            warn.append(f"Od behu cien {run.name} sa zmenil {name} ({what}): ceny a organika môžu byť zo starých vstupov.")
    return warn


def latest_run(pdir: Path) -> Path | None:
    runs = sorted(p for p in pdir.glob("20*") if p.is_dir())
    return runs[-1] if runs else None


def cmd_score(args) -> int:
    pdir = project_dir(args)
    markets = json.loads((pdir / "markets.json").read_text(encoding="utf-8"))
    cal = json.loads((pdir / "calibration.json").read_text(encoding="utf-8"))
    countries = {r["country"].upper(): r for r in read_csv(pdir / "countries.csv")}
    run = latest_run(pdir)
    prices = read_csv(run / "prices.csv") if run else []
    serps = json.loads((run / "serp_seeds.json").read_text(encoding="utf-8")) if run and (run / "serp_seeds.json").exists() else []
    prods = {p["offer_id"]: p for p in read_csv(pdir / "products.csv")}
    home_c = markets[0]["country"]
    raw = {}
    for m in markets:
        c = m["country"]
        e = cal["markets"].get(c, {})
        sim = simulate(e.get("cpc"), e.get("cr"), e.get("aov"), args.viability)
        gaps = []
        for pr in prices:
            if pr["country"] != c or not pr["median"] or int(float(pr["offers"] or 0)) < 3:
                continue
            ours = price_for(prods.get(pr["offer_id"]), c, home_c, countries)
            if ours:
                gaps.append(ours / float(pr["median"]) - 1)
        row = countries.get(c, {})
        num = lambda k: float(row[k].replace(",", ".")) if row.get(k, "").strip() else None
        sim_home = simulate(e.get("cpc"), e.get("cr_home"), e.get("aov"), args.viability)["sim_roas"] if e.get("cr_home") else None
        raw[c] = {"sim_roas": sim["sim_roas"], "sim_roas_home_cr": sim_home, "required_cr": sim["required_cr"],
                  "avg_cpc": e.get("cpc"),
                  "currency": e.get("currency"), "cr": e.get("cr"), "aov": e.get("aov"), "assumed": e.get("assumed", False),
                  "real_roas": e.get("roas"), "coef": e.get("coef"),
                  "price_gap_pct": median(gaps) if gaps else None, "price_samples": len(gaps),
                  "logistics_cost": num("logistics_cost"), "demand": e.get("demand"), "entry_ease": entry_ease(row),
                  "entry_missing": entry_missing(row),
                  "ecom_growth": num("ecom_growth"), "market_size": num("market_size"),
                  "organic_opp": organic_opportunity([s["organic"] for s in serps if s["country"] == c]),
                  "gdp_capita": num("gdp_capita"), "deal_share": e.get("deal_share"), "home": c == home_c}
    rows = score_markets(raw, args.viability)
    warnings = run_mismatch(pdir, run, markets)
    print_report(args, rows, cal, serps, pdir, home_c, warnings, run)
    write_csv(pdir / "ranking.csv", [{**r, "penalties_applied": ",".join(r["penalties"]), "data_gaps": ",".join(r["data_gaps"])}
                                     for r in rows],
              ["country", "score", "sim_roas", "required_cr", "avg_cpc", "currency", "price_gap_pct", "demand", "logistics_cost",
               "entry_ease", "ecom_growth", "market_size", "organic_opp", "gdp_capita", "penalties_applied", "data_gaps"])
    return 0


def price_for(product: dict | None, country: str, home: str, countries: dict) -> float | None:
    """Naša cena na trhu: stĺpec price_<CC> v products.csv (cena na webe trhu), inak domáca cena, ak trh má
    rovnakú menu (countries.csv same_currency = 1). Inak None (cenovú medzeru v inej mene nepočítame odhadom)."""
    if not product:
        return None
    if product.get(f"price_{country}", "").strip():
        return float(product[f"price_{country}"].replace(",", "."))
    if product.get("price", "").strip() and (country == home or countries.get(country, {}).get("same_currency", "") in ("1", "áno", "yes")):
        return float(product["price"].replace(",", "."))
    return None


def print_report(args, rows, cal, serps, pdir, home_c, warnings=(), run=None) -> None:
    names = {"sim_roas": "simulovaný ROAS", "price_gap_pct": "ceny oproti trhu", "logistics_cost": "logistika",
             "demand": "dopyt", "entry_ease": "ľahkosť vstupu", "ecom_growth": "rast e-commerce", "market_size": "veľkosť trhu",
             "organic_opp": "príležitosť v organike", "gdp_capita": "kúpna sila",
             "entry_ease_partial": "ľahkosť vstupu čiastočne"}
    print(f"# Expanzia na nové trhy — {args.project}\n")
    print(f"Domáci trh (kalibrácia): **{home_c}**. Hranica simulovaného ROAS: "
          f"{sk_num(args.viability * 100) + ' %' if args.viability else 'nezadaná (bez penalizácie)'}. "
          f"Kalibrácia z {cal['date']} ({cal['days']} dní, kampane bez značky). "
          f"Ceny a SERP: {run.name if run else 'nespustené (cenový faktor a organika 0,5)'}.\n")
    for w in warnings:
        print(f"> ⚠️ {w}\n")
    print("| Poradie | Trh | Skóre | Sim. ROAS | Potrebné CR | CR (zdroj) | CPC | Dopyt/mes. | Ceny oproti trhu | Penalizácie | Chýbajúce údaje |")
    print("|---:|---|---:|---:|---:|---|---:|---:|---:|---|---|")
    for i, r in enumerate(rows, 1):
        f = lambda x, d=2: "—" if x is None else sk_num(x, d)
        cr = "—" if r["cr"] is None else f"{sk_num(r['cr'] * 100, 1)} % ({'predpoklad' if r['assumed'] else 'účet'})"
        gap = "—" if r["price_gap_pct"] is None else f"{r['price_gap_pct'] * 100:+.0f} % ({r['price_samples']} prod.)".replace("-", "−")
        sim = f(r["sim_roas"])
        if r.get("sim_roas_home_cr"):
            sim += f" (pri CR domáceho trhu {f(r['sim_roas_home_cr'])})"
        print(f"| {i} | {r['country']}{' 🏠' if r['home'] else ''}{' ⚠️ málo faktorov' if r['few_factors'] else ''} "
              f"| {sk_num(r['score'], 1)} | {sim} | {'—' if r['required_cr'] is None else sk_num(r['required_cr'] * 100, 1) + ' %'} "
              f"| {cr} | {f(r['avg_cpc'])} {r.get('currency') or ''} | {sk_num(r['demand'])} | {gap} "
              f"| {', '.join(r['penalties']) or '—'} | {', '.join(names[g] for g in r['data_gaps']) or '—'} |")
    live = [r for r in rows if r.get("real_roas") is not None]
    if live:
        print("\n## Spätný test (trhy, kde klient predáva)\n")
        print("| Trh | Skutočný ROAS bez značky | Koeficient CPC (účet ÷ Planner) | Poradie v modeli |")
        print("|---|---:|---:|---:|")
        order = {r["country"]: i for i, r in enumerate(rows, 1)}
        for r in sorted(live, key=lambda r: -r["real_roas"]):
            print(f"| {r['country']} | {sk_num(r['real_roas'], 2)} | {sk_num(r['coef'], 2) if r['coef'] else '—'} | {order[r['country']]} |")
        coefs = [r["coef"] for r in live if r.get("coef")]
        if len(coefs) > 1:
            print(f"\nRozptyl koeficientu CPC: {sk_num(min(coefs), 2)}–{sk_num(max(coefs), 2)}. Čím väčší, tým menej presné "
                  f"je CPC nového trhu (Planner × priemerný koeficient {sk_num(cal['coef_mean'], 2)}).")
    for r in rows:
        if r["home"] or r.get("real_roas") is not None:
            continue
        print(f"\n## {r['country']}: podklad pre vstup\n")
        kws = cleaned(pdir, r["country"], [])
        by_seed = defaultdict(lambda: {"volume": 0, "cpcs": []})
        for k in kws:
            by_seed[k["seed_query"]]["volume"] += k["volume"]
            if k["cpc"]:
                by_seed[k["seed_query"]]["cpcs"].append(k["cpc"])
        print("| Kategória (dopyt v jazyku trhu) | Hľadanosť/mes. | CPC Planner (medián) |")
        print("|---|---:|---:|")
        for q, v in sorted(by_seed.items(), key=lambda x: -x[1]["volume"])[:12]:
            print(f"| {cell(q)} | {sk_num(v['volume'])} | {sk_num(median(v['cpcs']), 2) if v['cpcs'] else '—'} |")
        months = defaultdict(int)
        for k in kws:
            for mo, v in json.loads(k.get("months") or "{}").items():
                months[mo[5:]] += v
        if months:
            names_m = ["január", "február", "marec", "apríl", "máj", "jún", "júl", "august", "september", "október",
                       "november", "december"]
            peak, low = max(months, key=months.get), min(months, key=months.get)
            print(f"\nSezóna: vrchol {names_m[int(peak) - 1]}, dno {names_m[int(low) - 1]} "
                  f"(pomer {sk_num(months[peak] / months[low], 2) if months[low] else '—'}×). "
                  f"Slová typu „lacno, výpredaj“: {'—' if r['deal_share'] is None else sk_num(r['deal_share'] * 100, 1) + ' %'} hľadanosti.")
        s = [x for x in serps if x["country"] == r["country"]]
        if s:
            paid = defaultdict(int)
            for x in s:
                for d in x["paid"]:
                    paid[d] += 1
            listed = ", ".join(f"{d} ({n})" for d, n in sorted(paid.items(), key=lambda x: -x[1])[:8])
            print(f"\nInzerenti v SERP hlavných kategórií: {listed}." if listed else
                  "\nInzerenti: DataForSEO v SERP hlavných kategórií reklamy nezachytil (jeho robotovi sa často "
                  "nezobrazujú) — neznamená to, že nikto neinzeruje. Inzerentov over v Auction Insights po spustení "
                  "alebo ručne v Google (Centrum transparentnosti reklám).")
    print("\nVáhy autora: " + ", ".join(f"{names[k]} {v * 100:.0f} %" for k, v in WEIGHTS.items()) +
          ". Chýbajúci údaj = 0,5. Pri malom počte krajín je normalizácia hrubá (najlepší 1, najhorší 0).")


def main() -> int:
    parser = argparse.ArgumentParser(description="Expanzia na nové trhy (Keyword Planner + Google Ads + DataForSEO)")
    parser.add_argument("command", choices=["check", "seeds", "keywords", "calibrate", "prices", "score"])
    parser.add_argument("--project", required=True)
    parser.add_argument("--client")
    parser.add_argument("--merchant")
    parser.add_argument("--markets")
    parser.add_argument("--min-products", type=int, default=2)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--viability", type=float)
    parser.add_argument("--top-products", type=int, default=12)
    parser.add_argument("--top-seeds", type=int, default=10)
    parser.add_argument("--max-cost", type=float)
    parser.add_argument("--confirm-paid", action="store_true", help="PLATENÉ: povoliť DataForSEO (len po súhlase)")
    args = parser.parse_args()
    if args.command == "seeds" and not args.client:
        parser.error("seeds potrebuje --client (feed domáceho trhu)")
    if args.command == "keywords" and not args.markets:
        parser.error("keywords potrebuje --markets")
    return {"check": cmd_check, "seeds": cmd_seeds, "keywords": cmd_keywords, "calibrate": cmd_calibrate, "prices": cmd_prices,
            "score": cmd_score}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())

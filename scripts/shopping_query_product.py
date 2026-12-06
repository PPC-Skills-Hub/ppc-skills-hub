#!/usr/bin/env python3
"""
Dopyty podľa produktu v Shoppingu a PMax: ktorý dopyt predal (alebo priviedol na) ktorý produkt (GA4 + Google Ads)
==============================================================================================================

ÚČEL
    Google Ads ukáže pri Shoppingu a PMax dopyty a zvlášť produkty, nikdy nie spolu. GA4 ich spojiť vie.
    Skript LEN ČÍTA (GA4, Google Ads, Merchant Center); účet ani URL nemení.

    Dva režimy:

      purchases  (predvolený, funguje hneď a spätne, bez zmeny v účte)
          Dopyt × ZAKÚPENÝ produkt z GA4: dopyt relácie (`sessionGoogleAdsQuery`) × položky nákupu (`itemId`,
          `itemRevenue`, `itemsPurchased`), len `google / cpc`. Ukáže, čo ktorý dopyt predal, a z toho:
            - podiel tržieb z dopytov so značkou,
            - najsilnejšie dopyty bez značky a koľko rôznych produktov predávajú,
            - produkty a dopyty, ktoré ich predávajú — a slová dopytu, ktoré v titulku produktu chýbajú
              (kandidáti na test titulkov, `/shopping-ab-test`),
            - dopyty na iný model, než aký sa predal (dopyt s číslom modelu, ktoré v titulku kúpeného produktu nie je),
            - koncentráciu (koľko tržieb nesie horné 1 % a 10 % párov) a kategórie (typ produktu z Merchant Center).
          Nevidí náklady ani dopyty bez nákupu (nevie, na ktorý produkt sa kliklo) → žiadny ROAS páru.

      clicks  (len po zmene URL: produkt v parametri, autorova metóda)
          Dopyt × KLIKNUTÝ produkt: GA4 relácie podľa dopytu a produktu z URL (`--product-param utm_content`
          = `sessionManualAdContent`, alebo `utm_term` = `sessionManualTerm`), náklady produktu zo
          `shopping_performance_view` rozdelené medzi jeho dopyty podľa relácií (pridelené náklady, NIE presné),
          pridelený ROAS, kontrola súčtov (pridelené = náklady produktu v Ads; tabuľka oproti celému Shoppingu/PMax).
          Pokrytie = podiel relácií Shoppingu a PMax s produktom v URL (Search {product_id} nenesie, preto nie je
          v menovateli; podiel z celého google / cpc sa uvádza zvlášť). Pod 20 % skript povie, že údaje chýbajú,
          a skončí.

POUŽITIE
    python3 scripts/shopping_query_product.py --client svetloshop
    python3 scripts/shopping_query_product.py --client notebookbazar --days 180 --top 20 --csv /cesta/pary.csv
    python3 scripts/shopping_query_product.py --client svetloshop --mode clicks --product-param utm_content

    --client         klient z operations/daily-check-config.json (GA4 a Merchant Center z operations/clients.yaml,
                     značka z operations/keyword-monitor-config.json)
    --ga4-property / --merchant / --customer-id / --login-customer-id   mimo konfigurácie
    --brand          časti značky oddelené čiarkou (prepíše konfiguráciu)
    --days           okno v dňoch do včerajška (default 90; autor: malý účet aspoň 30 dní, pri nákupoch radšej 90–180)
    --mode           purchases (default) | clicks
    --product-param  pri clicks: utm_term (default, náš štandard od 19. 10. 2026: {keyword}{product_id}) | utm_content
    --min-sessions   pri clicks: od koľkých relácií sa pár radí podľa prideleného ROAS (default 10, autor)
    --top            koľko riadkov v zoznamoch (default 15), --csv celá tabuľka párov

NASTAVENIE
    GA4: gcloud ADC (hlavička x-goog-user-project z premennej GOOGLE_CLOUD_QUOTA_PROJECT). Google Ads: GOOGLE_ADS_* (len pri clicks a na
    porovnanie tržieb). Merchant Center: service account (scripts/merchant_api.py) — bez neho chýba typ produktu.

OBMEDZENIA
    - Tržby a nákupy sú z atribúcie GA4 (posledná relácia s dopytom), nie z Google Ads; súčet sa líši od hodnoty
      konverzií v Ads. Dopyt majú len relácie, ktoré GA4 spojilo s Google Ads (súhlas so súbormi cookie).
    - Pri purchases je produkt ten, ktorý sa kúpil, nie nutne ten, na ktorý sa kliklo (nákup iného modelu,
      viac kusov, B2B objednávka). Práve to ukazuje sekcia „dopyty na iný model“.
    - Typ kampane berie z GA4 (`sessionGoogleAdsCampaignType`); PMax GA4 nemusí rozlíšiť od Shoppingu.
    - Vylučujúce slová po produktoch v Shoppingu ani PMax pridať nejde (autor): slabý pár sa rieši titulkom,
      cenou alebo štruktúrou, nie vylúčením.
    - Režim clicks je napísaný podľa autorovej inštrukcie a overený len na modelových dátach (testy). Produkt
      v URL (`utm_term={keyword}{product_id}`) je štandard od 22. 10. 2026 (pilot na Svetloshop SK od 19. 10. overený);
      ktoré účty ho už majú, ukáže `scripts/utm_setup.py --customer-id …` a log klienta.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import math
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

from budget_advisor import cell, sk_num                                     # rovnaký priečinok
from competitor_gap import stems                                           # rovnaký priečinok
from landing_page_priority import ga4_report, hub_ids, load_json, merchant_catalog, model_tokens  # rovnaký priečinok
from ngram_search_terms import build_client, date_range, fold              # rovnaký priečinok

ROOT = Path(__file__).resolve().parent.parent
ACCOUNTS_PATH = ROOT / "operations" / "daily-check-config.json"
KW_CONFIG_PATH = ROOT / "operations" / "keyword-monitor-config.json"

NOT_SET = {"", "(not set)", "(not provided)", "(none)"}
TITLE_GAP_SHARE = 0.15       # dopyt nesie aspoň 15 % tržieb produktu, aby jeho chýbajúce slovo stálo za test titulku
TITLE_GAP_MIN_REVENUE = 0    # a aspoň toľko tržieb (0 = bez prahu; malé e-shopy)
MIN_CLICK_COVERAGE = 0.2     # clicks: aspoň 20 % relácií Shoppingu musí niesť produkt z URL, inak údaje chýbajú
PRODUCT_CAMPAIGN_TYPES = {"Shopping", "Performance Max"}   # GA4 sessionGoogleAdsCampaignType (overené 20. 10. 2026)
GENERIC = {"cena", "ceny", "lacno", "lacne", "akcia", "zlava", "eshop", "obchod", "predaj", "kupit", "kupim",
           "levne", "prodej", "koupit", "online", "sk", "cz", "na", "pre", "pro", "s", "a"}
MANUAL_DIM = {"utm_content": "sessionManualAdContent", "utm_term": "sessionManualTerm"}


# ---------- čisté výpočty (testované v tests/test_shopping_query_product.py) ----------

def item_keys(item_id: str) -> list[str]:
    """Kľúče, pod ktorými sa ID položky z GA4 môže zhodovať s offer ID v Merchant Center:
    presné, bez Shopify predpony (`shopify_SK_123_456` → `123_456`), číselné časti (ID produktu a varianty)
    a číselná predpona pred „_“ (ClickEshop/Svetloshop: `40_PAR/ALO/9010-240` → `40`)."""
    raw = (item_id or "").strip().lower()
    keys = [raw]
    stripped = re.sub(r"^shopify_[a-z]{2}_", "", raw)
    if stripped != raw:
        keys.append(stripped)
    head = re.match(r"^(\d+)_", stripped)
    if head:
        keys.append("#" + head.group(1))
    keys += ["#" + part for part in re.split(r"[_\-/]", stripped) if part.isdigit() and len(part) >= 6]
    return keys


def catalog_index(products: list[dict]) -> dict[str, dict]:
    index: dict[str, dict] = {}
    for p in products:
        for key in item_keys(p["offer_id"]):
            index.setdefault(key, p)
        index.setdefault("t:" + fold(p["title"]), p)
    return index


def find_product(item_id: str, item_name: str, index: dict[str, dict]) -> dict | None:
    for key in item_keys(item_id):
        if key in index:
            return index[key]
    return index.get("t:" + fold(item_name))


def is_brand(query: str, brand: list[str]) -> bool:
    q = fold(query).replace(" ", "")
    return any(fold(b).replace(" ", "") in q for b in brand if b.strip())


def same_word(a: str, b: str) -> bool:
    """Rovnaké slovo v inom tvare (SK/CZ skloňovanie): spoločný začiatok bez poslednej hlásky, najviac 6 znakov.
    brány ~ brána, záhradné ~ záhradná, peny ~ pena; čísla a krátke slová len presne."""
    if a == b:
        return True
    n = min(len(a), len(b))
    if n < 4 or any(c.isdigit() for c in a + b):
        return False
    k = max(3, min(n - 1, 6))
    return a[:k] == b[:k]


def query_words(query: str) -> list[str]:
    return [w for w in fold(query).split() if w not in GENERIC and len(w) >= 3]


def related(query: str, title: str) -> bool:
    """Dopyt je o produkte: aspoň jedno jeho slovo je v titulku (aj v inom tvare). Bez zhody ide o nákup
    v tom istom košíku (pena k reflektoru), nie o dopyt na tento produkt."""
    title_words = fold(title).split()
    return any(any(same_word(w, t) for t in title_words) for w in query_words(query))


def missing_title_words(query: str, title: str) -> list[str]:
    """Slová dopytu (bez všeobecných slov), ktoré v titulku produktu nie sú ani v inom tvare.
    Len pri dopyte, ktorý je o produkte (`related`) a nehľadá iný model (`other_model`); inak prázdne."""
    if not related(query, title) or other_model(query, title):
        return []
    title_words = fold(title).split()
    return [w for w in query_words(query) if not any(same_word(w, t) for t in title_words)]


def other_model(query: str, title: str) -> list[str]:
    """Časti dopytu s číslom modelu (písmená aj číslice, alebo číslo pri modeli), ktoré v titulku kúpeného
    produktu chýbajú: „dell precision 5530“ → predal sa Lenovo P15v → [„5530“]."""
    mixed, pure = model_tokens(query)
    title_tokens = set(fold(title).split())
    return sorted(t for t in mixed | pure if t not in title_tokens and len(t) >= 2)


def concentration(values: list[float]) -> dict:
    """Podiel hornej 1 % a 10 % párov na súčte (autor: tenký výsek nesie účet)."""
    vals = sorted((v for v in values if v > 0), reverse=True)
    total = sum(vals)
    if not total:
        return {"pairs": 0, "top1": None, "top10": None}
    n1, n10 = max(1, math.ceil(len(vals) * 0.01)), max(1, math.ceil(len(vals) * 0.10))
    return {"pairs": len(vals), "top1": sum(vals[:n1]) / total, "top10": sum(vals[:n10]) / total,
            "n1": n1, "n10": n10}


def allocate(pairs: list[dict], product_cost: dict[str, float]) -> dict:
    """Autorova alokácia: náklady produktu sa rozdelia medzi jeho dopyty podľa relácií.
    `pairs`: query, product (kľúč), sessions, revenue. Doplní allocated_cost a allocated_roas; vráti kontroly."""
    sessions = defaultdict(float)
    for p in pairs:
        sessions[p["product"]] += p["sessions"]
    for p in pairs:
        cost = product_cost.get(p["product"])
        p["allocated_cost"] = cost * p["sessions"] / sessions[p["product"]] if cost and sessions[p["product"]] else None
        p["allocated_roas"] = p["revenue"] / p["allocated_cost"] if p["allocated_cost"] else None
    covered = {p["product"] for p in pairs if p["allocated_cost"] is not None}
    allocated = sum(p["allocated_cost"] or 0 for p in pairs)
    expected = sum(product_cost[k] for k in covered)
    total = sum(product_cost.values())
    return {"allocated": allocated, "expected": expected, "matches": abs(allocated - expected) < 0.01 * max(expected, 1),
            "total_cost": total, "coverage": allocated / total if total else None,
            "products_without_sessions": len(set(product_cost) - covered)}


# ---------- čítanie dát ----------

def purchases(property_id: str, start: str, end: str, meta: dict | None = None) -> list[dict]:
    rows = ga4_report(property_id, start, end,
                      ["sessionGoogleAdsCampaignType", "sessionGoogleAdsQuery", "itemId", "itemName", "transactionId"],
                      ["itemRevenue", "itemsPurchased"], {"sessionSourceMedium": "google / cpc"}, meta=meta)
    out = []
    for ctype, query, item_id, item_name, order, revenue, items in rows:
        if float(items or 0) <= 0 and float(revenue or 0) <= 0:
            continue
        out.append({"campaign_type": ctype, "query": query if query not in NOT_SET else "(not set)",
                    "item_id": item_id, "item_name": item_name, "order": order,
                    "revenue": float(revenue or 0), "items": float(items or 0)})
    return out


def ads_value(account: dict, start: str, end: str) -> dict:
    client = build_client(account.get("login_customer_id") or os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    ga = client.get_service("GoogleAdsService")
    out = defaultdict(float)
    for row in ga.search(customer_id=account["customer_id"], query=f"""
            SELECT campaign.advertising_channel_type, metrics.conversions_value, metrics.cost_micros
            FROM campaign WHERE segments.date BETWEEN '{start}' AND '{end}' AND metrics.impressions > 0"""):
        out[row.campaign.advertising_channel_type.name + ":value"] += row.metrics.conversions_value
        out[row.campaign.advertising_channel_type.name + ":cost"] += row.metrics.cost_micros / 1e6
    return out


def ads_currency(account: dict) -> str | None:
    """Mena účtu Google Ads (customer.currency_code), pri chybe None."""
    try:
        client = build_client(account.get("login_customer_id") or os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
        rows = client.get_service("GoogleAdsService").search(
            customer_id=account["customer_id"], query="SELECT customer.currency_code FROM customer")
        return next(iter(rows)).customer.currency_code or None
    except Exception as error:   # bez Ads (purchases bez prístupu) mena padne na GA4
        print(f"  Google Ads mena: {str(error).splitlines()[0][:150]}", file=sys.stderr)
        return None


def currency_labels(ads: str | None, ga4: str | None) -> tuple[str, str, str | None]:
    """(mena nákladov a hodnôt z Ads, mena tržieb z GA4, upozornenie alebo None).

    Chýbajúca mena sa doplní z druhého zdroja; bez oboch ostane prázdna (radšej nič než zlá mena).
    """
    cost = ads or ga4 or ""
    revenue = ga4 or ads or ""
    warning = None
    if ads and ga4 and ads != ga4:
        warning = (f"⚠️ GA4 počíta tržby v {ga4}, Google Ads náklady v {ads}: pridelený ROAS a porovnanie s hodnotou "
                   f"v Ads medzi menami nedávajú zmysel (zjednoť menu property GA4 alebo prepočítaj kurzom).")
    return cost, revenue, warning


def set_currencies(ctx: dict, ga4_meta: dict) -> None:
    ctx["cost_currency"], ctx["revenue_currency"], ctx["currency_warning"] = currency_labels(
        ctx.get("ads_currency"), ga4_meta.get("currencyCode"))


def product_costs(account: dict, start: str, end: str) -> dict[str, float]:
    client = build_client(account.get("login_customer_id") or os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    ga = client.get_service("GoogleAdsService")
    costs = defaultdict(float)
    for row in ga.search(customer_id=account["customer_id"], query=f"""
            SELECT segments.product_item_id, metrics.cost_micros, metrics.clicks
            FROM shopping_performance_view WHERE segments.date BETWEEN '{start}' AND '{end}' AND metrics.clicks > 0"""):
        costs[row.segments.product_item_id.lower()] += row.metrics.cost_micros / 1e6
    return costs


# ---------- výstup ----------

def pct(x: float | None) -> str:
    return "—" if x is None else f"{x * 100:.0f} %"


def report_purchases(rows: list[dict], ctx: dict, top: int) -> list[dict]:
    index = catalog_index(ctx["products"])
    brand = ctx["brand"]
    pairs: dict[tuple, dict] = {}
    for r in rows:
        prod = find_product(r["item_id"], r["item_name"], index)
        product_key = prod["offer_id"] if prod else r["item_id"]   # varianty jedného produktu spolu
        key = (fold(r["query"]), product_key)
        p = pairs.setdefault(key, {"query": r["query"], "item_id": product_key,
                                   "title": prod["title"] if prod else r["item_name"],
                                   "category": (prod or {}).get("product_type") or "", "matched": bool(prod),
                                   "brand": is_brand(r["query"], brand), "campaign_types": set(),
                                   "orders": set(), "revenue": 0.0, "items": 0.0})
        p["revenue"] += r["revenue"]
        p["items"] += r["items"]
        p["campaign_types"].add(r["campaign_type"])
        if r.get("order") not in NOT_SET:
            p["orders"].add(r["order"])
    pair_list = sorted(pairs.values(), key=lambda p: -p["revenue"])
    total = sum(p["revenue"] for p in pair_list)
    brand_rev = sum(p["revenue"] for p in pair_list if p["brand"])
    notset_rev = sum(p["revenue"] for p in pair_list if p["query"] == "(not set)")
    conc = concentration([p["revenue"] for p in pair_list])
    cur = ctx.get("revenue_currency", "")      # tržby z GA4
    ads_cur = ctx.get("cost_currency", "")     # hodnota z Google Ads

    print(f"# Dopyty podľa produktu (nákupy) — {ctx['name']}\n")
    if ctx.get("currency_warning"):
        print(ctx["currency_warning"] + "\n")
    print(f"Okno {ctx['start']} – {ctx['end']} · GA4 `google / cpc`, dopyt relácie × zakúpený produkt · tržby z atribúcie GA4\n")
    by_type = defaultdict(float)
    for r in rows:
        by_type[r["campaign_type"]] += r["revenue"]
    print(f"- Párov dopyt × produkt: {len(pair_list)}, tržby {sk_num(total)} {cur} "
          f"({', '.join(f'{k} {sk_num(v)}' for k, v in sorted(by_type.items(), key=lambda x: -x[1]))}).")
    if ctx.get("ads"):
        ads_total = sum(v for k, v in ctx["ads"].items() if k.endswith(":value"))
        print(f"- Hodnota konverzií v Google Ads za to isté obdobie: {sk_num(ads_total)} {ads_cur} (iná atribúcia, slúži "
              f"na odhad pokrytia: GA4 tu vidí {pct(total / ads_total if ads_total else None)}).")
    print(f"- Dopyty so značkou: {pct(brand_rev / total if total else None)} tržieb; bez dopytu `(not set)`: "
          f"{pct(notset_rev / total if total else None)}.")
    if conc["pairs"]:
        print(f"- Koncentrácia: horné 1 % párov ({conc['n1']}) nesie {pct(conc['top1'])} tržieb, horných 10 % "
              f"({conc['n10']}) {pct(conc['top10'])}.")
    matched = sum(1 for p in pair_list if p["matched"])
    print(f"- Produkt spárovaný s Merchant Center: {matched} z {len(pair_list)} párov"
          f"{'' if ctx['products'] else ' (Merchant Center nedostupné, typ produktu chýba)'}.")
    basket = [p for p in pair_list if not p["brand"] and p["query"] != "(not set)" and not related(p["query"], p["title"])]
    basket_rev = sum(p["revenue"] for p in basket)
    print(f"- Nákupy do košíka (dopyt bez spoločného slova s kúpeným produktom, napr. pena k reflektoru): "
          f"{len(basket)} párov, {pct(basket_rev / total if total else None)} tržieb — do titulkov sa neberú.\n")

    queries: dict[str, dict] = {}
    for p in pair_list:
        if p["brand"] or p["query"] == "(not set)":
            continue
        q = queries.setdefault(fold(p["query"]), {"query": p["query"], "revenue": 0.0, "items": 0.0, "products": {},
                                                  "orders": set()})
        q["revenue"] += p["revenue"]
        q["items"] += p["items"]
        q["orders"] |= p["orders"]
        q["products"][p["title"]] = q["products"].get(p["title"], 0) + p["revenue"]
    print("## Dopyty bez značky, ktoré predávajú\n")
    print("Objednávky: z koľkých nákupov tržby sú. Veľa tržieb z jednej-dvoch objednávok = jeden zákazník "
          "(často firemný), nie opakovateľný dopyt.\n")
    print("| Dopyt | Tržby | Objednávky | Kusy | Produktov | Najviac predal |")
    print("|---|---:|---:|---:|---:|---|")
    for q in sorted(queries.values(), key=lambda q: -q["revenue"])[:top]:
        best = max(q["products"], key=q["products"].get)
        print(f"| {cell(q['query'])} | {sk_num(q['revenue'])} {cur} | {len(q['orders']) or '—'} | {sk_num(q['items'])} "
              f"| {len(q['products'])} | {cell(best[:60])} ({pct(q['products'][best] / q['revenue'])}) |")

    products: dict[str, dict] = {}
    for p in pair_list:
        prod = products.setdefault(p["item_id"], {"title": p["title"], "category": p["category"], "revenue": 0.0,
                                                  "brand_rev": 0.0, "queries": []})
        prod["revenue"] += p["revenue"]
        prod["brand_rev"] += p["revenue"] if p["brand"] else 0
        prod["queries"].append(p)
    print("\n## Produkty a dopyty, ktoré ich predávajú — slová dopytu, ktoré v titulku chýbajú\n")
    print("Kandidáti na test titulkov (`/shopping-ab-test`): dopyt bez značky, ktorý nesie aspoň "
          f"{TITLE_GAP_SHARE * 100:.0f} % tržieb produktu, a jeho slová, ktoré titulok nemá.\n")
    print("| Produkt | Tržby | Zo značky | Hlavné dopyty | Chýba v titulku |")
    print("|---|---:|---:|---|---|")
    gap_rows = 0
    for prod in sorted(products.values(), key=lambda x: -x["revenue"])[:top]:
        qs = sorted(prod["queries"], key=lambda q: -q["revenue"])
        main = "; ".join(f"{q['query']} ({pct(q['revenue'] / prod['revenue'])})" for q in qs[:3])
        missing = []
        for q in qs:
            if q["brand"] or q["query"] == "(not set)" or q["revenue"] < TITLE_GAP_MIN_REVENUE:
                continue
            if q["revenue"] / prod["revenue"] >= TITLE_GAP_SHARE:
                words = missing_title_words(q["query"], prod["title"])
                if words:
                    missing.append(f"{', '.join(words)} („{q['query']}“)")
        gap_rows += bool(missing)
        print(f"| {cell(prod['title'][:60])} | {sk_num(prod['revenue'])} {cur} | {pct(prod['brand_rev'] / prod['revenue'])} "
              f"| {cell(main[:120])} | {cell('; '.join(missing[:2])) or '—'} |")

    others = [p for p in pair_list if not p["brand"] and p["query"] != "(not set)" and other_model(p["query"], p["title"])]
    if others:
        rev = sum(p["revenue"] for p in others)
        print(f"\n## Dopyty na iný model, než aký sa predal ({len(others)} párov, {sk_num(rev)} {cur}, "
              f"{pct(rev / total)} tržieb)\n")
        print("Dopyt s číslom modelu, ktoré v titulku kúpeného produktu nie je: zákazník hľadal jeden model a kúpil iný "
              "(náhrada, vypredaný model, B2B objednávka). Pri hľadanom modeli over dostupnosť a cenu; pri kúpenom, či si "
              "zaslúži vlastné slová.\n")
        print("| Dopyt | Kúpený produkt | Tržby | Objednávky | Kusy |")
        print("|---|---|---:|---:|---:|")
        for p in others[:top]:
            print(f"| {cell(p['query'])} | {cell(p['title'][:60])} | {sk_num(p['revenue'])} {cur} "
                  f"| {len(p['orders']) or '—'} | {sk_num(p['items'])} |")

    if any(p["category"] for p in pair_list):
        cats: dict[str, dict] = defaultdict(lambda: {"revenue": 0.0, "queries": defaultdict(float)})
        for p in pair_list:
            c = cats[p["category"].split(">")[0].strip() or "(bez typu)"]
            c["revenue"] += p["revenue"]
            if not p["brand"] and p["query"] != "(not set)":
                c["queries"][p["query"]] += p["revenue"]
        print("\n## Kategórie (typ produktu, prvá úroveň)\n")
        print("| Kategória | Tržby | Najsilnejšie dopyty bez značky |")
        print("|---|---:|---|")
        for name, c in sorted(cats.items(), key=lambda x: -x[1]["revenue"])[:top]:
            best = sorted(c["queries"].items(), key=lambda x: -x[1])[:3]
            print(f"| {cell(name)} | {sk_num(c['revenue'])} {cur} | {cell('; '.join(q for q, _ in best)) or '—'} |")
    print("\nTržby a kusy z GA4 (atribúcia GA4). Produkt = kúpený, nie nutne kliknutý; náklady a dopyty bez nákupu "
          "tento režim nevidí (režim `clicks` po zmene URL).")
    return pair_list


def click_coverage(rows: list[list], is_product) -> dict:
    """Podiel relácií s produktom v URL. Menovateľ = relácie Shoppingu a PMax (len tie nesú {product_id});
    podiel z celého google / cpc (vrátane Searchu) sa uvádza zvlášť. Riadok: [produkt, dopyt, typ kampane, relácie, …]."""
    product_rows = [r for r in rows if r[2] in PRODUCT_CAMPAIGN_TYPES]
    with_product = [r for r in product_rows if is_product(r[0])]
    covered = sum(int(r[3]) for r in with_product)
    base = sum(int(r[3]) for r in product_rows)
    total = sum(int(r[3]) for r in rows)
    return {"with_product": with_product, "covered": covered, "product_sessions": base, "all_sessions": total,
            "share": covered / base if base else 0.0, "share_all": covered / total if total else 0.0}


def report_clicks(ctx: dict, param: str, min_sessions: int, top: int) -> list[dict] | None:
    dim = MANUAL_DIM[param]
    ga4_meta: dict = {}
    rows = ga4_report(ctx["ga4"], ctx["start"], ctx["end"], [dim, "sessionGoogleAdsQuery", "sessionGoogleAdsCampaignType"],
                      ["sessions", "purchaseRevenue"], {"sessionSourceMedium": "google / cpc"}, meta=ga4_meta)
    set_currencies(ctx, ga4_meta)
    costs = product_costs(ctx["account"], ctx["start"], ctx["end"])
    index = catalog_index(ctx["products"])
    cov = click_coverage(rows, lambda pid: pid.lower() in costs or bool(find_product(pid, "", index)))
    if not cov["product_sessions"] or cov["share"] < MIN_CLICK_COVERAGE:
        print(f"# Dopyty podľa produktu (kliky) — {ctx['name']}\n")
        print(f"Produkt v URL (`{param}` → `{dim}`) nesie {pct(cov['share'])} relácií Shoppingu a PMax "
              f"({sk_num(cov['covered'])} z {sk_num(cov['product_sessions'])}; z celého `google / cpc` {pct(cov['share_all'])}). "
              f"Údaje chýbajú. Ak účtový Final URL Suffix `{{product_id}}` nemá, pridá sa podľa skillu "
              f"`google-ads-naming-conventions` (`scripts/utm_setup.py`, zmena po schválení). Ak ho má len pár dní, "
              f"počkaj na dáta (GA4 mešká 1–2 dni). Dovtedy použi `--mode purchases`.")
        return None
    print(f"Produkt v URL nesie {pct(cov['share'])} relácií Shoppingu a PMax "
          f"(z celého `google / cpc` vrátane Searchu {pct(cov['share_all'])}).\n", file=sys.stderr)
    merged: dict[tuple, list] = {}
    for pid, q, _type, s, rev in cov["with_product"]:
        key = (pid, q)
        acc = merged.setdefault(key, [0, 0.0])
        acc[0] += int(s)
        acc[1] += float(rev or 0)
    pairs = [{"query": q if q not in NOT_SET else "(not set)", "product": pid.lower(), "sessions": s,
              "revenue": rev} for (pid, q), (s, rev) in merged.items()]
    checks = allocate(pairs, costs)
    for p in pairs:
        prod = find_product(p["product"], "", index)
        p["title"] = prod["title"] if prod else p["product"]
    ranked = sorted([p for p in pairs if p["sessions"] >= min_sessions and p["allocated_roas"] is not None],
                    key=lambda p: -p["allocated_roas"])
    conc = concentration([p["revenue"] for p in pairs])
    cur = ctx.get("cost_currency", "")          # náklady z Google Ads
    rev_cur = ctx.get("revenue_currency", "")   # tržby z GA4
    print(f"# Dopyty podľa produktu (kliky, pridelené náklady) — {ctx['name']}\n")
    if ctx.get("currency_warning"):
        print(ctx["currency_warning"] + "\n")
    print(f"- Relácie s produktom v URL: {pct(cov['share'])} relácií Shoppingu a PMax "
          f"({pct(cov['share_all'])} z celého `google / cpc`); párov {len(pairs)}.")
    print(f"- Kontrola 1: pridelené náklady {sk_num(checks['allocated'], 2)} {cur} = náklady týchto produktov v Ads "
          f"{sk_num(checks['expected'], 2)} {cur} → {'✓' if checks['matches'] else '✗'}")
    print(f"- Kontrola 2: tabuľka pokrýva {pct(checks['coverage'])} nákladov Shoppingu a PMax "
          f"({sk_num(checks['total_cost'], 2)} {cur}; autor ~78–80 %); produkty s nákladmi bez relácie v GA4: "
          f"{checks['products_without_sessions']}.")
    if conc["pairs"]:
        print(f"- Horné 1 % párov nesie {pct(conc['top1'])} tržieb.")
    print(f"\n## Páry podľa prideleného ROAS (aspoň {min_sessions} relácií)\n")
    print("| Dopyt | Produkt | Relácie | Tržby | Pridelené náklady | Pridelený ROAS |")
    print("|---|---|---:|---:|---:|---:|")
    for p in ranked[:top]:
        print(f"| {cell(p['query'])} | {cell(p['title'][:60])} | {p['sessions']} | {sk_num(p['revenue'])} {rev_cur} "
              f"| {sk_num(p['allocated_cost'], 2)} {cur} | {sk_num(p['allocated_roas'], 1)} |")
    print("\nPridelené = náklady produktu rozdelené medzi jeho dopyty podľa relácií (aproximácia, nie presná hodnota).")
    return pairs


# ---------- beh ----------

def main() -> int:
    parser = argparse.ArgumentParser(description="Dopyty podľa produktu v Shoppingu a PMax (GA4 + Google Ads)")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--client")
    target.add_argument("--customer-id")
    parser.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    parser.add_argument("--ga4-property")
    parser.add_argument("--merchant")
    parser.add_argument("--brand")
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--mode", choices=["purchases", "clicks"], default="purchases")
    parser.add_argument("--product-param", choices=list(MANUAL_DIM), default="utm_term")
    parser.add_argument("--min-sessions", type=int, default=10)
    parser.add_argument("--top", type=int, default=15)
    parser.add_argument("--csv")
    args = parser.parse_args()

    kw = load_json(KW_CONFIG_PATH).get("clients", {})
    if args.client:
        account = next((a for a in load_json(ACCOUNTS_PATH).get("accounts", []) if a["client"] == args.client), None)
        if not account:
            print(f"Klient '{args.client}' nie je v {ACCOUNTS_PATH.relative_to(ROOT)}.")
            return 1
    else:
        account = {"client": None, "name": args.customer_id, "customer_id": args.customer_id.replace("-", ""),
                   "login_customer_id": args.login_customer_id}
    ids = hub_ids(account.get("client") or "", account["customer_id"])
    property_id = args.ga4_property or ids.get("ga4")
    if not property_id:
        print("Chýba GA4 property: zadaj --ga4-property (v registri operations/clients.yaml, kľúč ga4, ho nemá).")
        return 1
    brand = [b.strip() for b in args.brand.split(",")] if args.brand else kw.get(account.get("client") or "", {}).get("brand", [])
    start, end = date_range(args.days)
    products = []
    mc = args.merchant or ids.get("merchant")
    if mc:
        try:
            products, _ = merchant_catalog(mc, with_benchmark=False)
        except (SystemExit, Exception) as error:
            print(f"  Merchant Center: {str(error)[:150]}", file=sys.stderr)
    ctx = {"name": account.get("name") or account["customer_id"], "account": account, "ga4": property_id,
           "brand": brand, "products": products, "start": start, "end": end, "ads_currency": ads_currency(account)}
    set_currencies(ctx, {})   # predbežne z Ads; mena GA4 sa doplní po prvom dotaze

    if args.mode == "clicks":
        pairs = report_clicks(ctx, args.product_param, args.min_sessions, args.top)
        if pairs and args.csv:
            with open(args.csv, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f, delimiter=";")
                w.writerow(["query", "product_id", "product_title", "sessions", "revenue", "allocated_cost", "allocated_roas"])
                for p in sorted(pairs, key=lambda p: (p["sessions"] < args.min_sessions, -(p["allocated_roas"] or 0))):
                    w.writerow([p["query"], p["product"], p["title"], p["sessions"], round(p["revenue"], 2),
                                round(p["allocated_cost"], 2) if p["allocated_cost"] else "",
                                round(p["allocated_roas"], 2) if p["allocated_roas"] else ""])
        return 0 if pairs else 2

    print(f"GA4 {property_id}…", file=sys.stderr)
    ga4_meta: dict = {}
    rows = purchases(property_id, start, end, meta=ga4_meta)
    set_currencies(ctx, ga4_meta)
    if not rows:
        print("GA4 nemá za okno nákupy z `google / cpc` s položkami (itemId). Over meranie nákupu a položiek v GA4.")
        return 1
    try:
        ctx["ads"] = ads_value(account, start, end)
    except Exception as error:
        print(f"  Google Ads: {str(error).splitlines()[0][:150]}", file=sys.stderr)
    pairs = report_purchases(rows, ctx, args.top)
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["query", "brand_query", "item_id", "product_title", "product_category", "campaign_types",
                        "revenue", "items", "orders", "missing_title_words", "other_model"])
            for p in pairs:
                w.writerow([p["query"], int(p["brand"]), p["item_id"], p["title"], p["category"],
                            ", ".join(sorted(p["campaign_types"])), round(p["revenue"], 2), p["items"], len(p["orders"]),
                            ", ".join(missing_title_words(p["query"], p["title"])) if not p["brand"] else "",
                            ", ".join(other_model(p["query"], p["title"])) if not p["brand"] else ""])
        print(f"\nCSV: {args.csv}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())

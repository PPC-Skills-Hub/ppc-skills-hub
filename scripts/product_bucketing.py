#!/usr/bin/env python3
"""
Product bucketing – analýza a návrh rozdelenia produktov do bucketov PLATINUM / GOLD / SILVER / BRONZE.

Metodika:, doplnená o posuvný spätný test
pred zavedením a o zoskupenie produktov (ID / model z názvu / atribút feedu). Univerzálne pre e-shopy: všetko
klientske (kampane, konverzná akcia, zoskupenie, scope, marža) je v operations/product-bucketing-config.json.

Čo robí (LEN ČÍTANIE – v účte ani v Merchant Center nič nemení):
  1. Výkon produktov zo shopping_performance_view (len zadané produktové kampane, bez brandu).
  2. Celý katalóg zo shopping_product (aj produkty s 0 impresiami, sklad, product_type).
     Pri zadanom scope idú do VŠETKÝCH výpočtov (buckety, prahy, spätný test, rozpočtový pool) len produkty
     v scope. Rozhoduje katalóg; produkt, ktorý v ňom už nie je (predaný kus), sa zaradí podľa atribútu
     z výkonového reportu, aby jeho história nevypadla.
  3. Adaptívne okno 30 → 60 → 90 → 120 → 180 dní, kým nie je ≥ 10 predávajúcich entít.
  4. Buckety v pevnom poradí: BRONZE (0 klikov) → PLATINUM (top podľa hodnoty) → SILVER (cost nad mediánom
     a 0 predajov / ROAS v spodnom kvartile, len pri ≥ min. klikov) → GOLD (zvyšok). Prahy z rozdelenia v účte.
  5. Kontrola 7 dní vs. hlavné okno (stabilita), spätný test (buckety z 1. polovice → výkon v 2. polovici),
     životnosť entít (ID vs. model), konverzie po týždňoch (zlom v meraní).
  6. Životaschopnosť bucketov (konverzie/mes.), rozpočtový pool zo skutočnej útraty, návrh tROAS.
  7. Výstup: JSON (všetko), CSV labelov pre supplemental feed (id v pôvodnej veľkosti písmen zo shopping_product,
     custom_label_N), súhrn na stdout.

Zoskupenie (group_by):
  id         – každé ID samostatne (stabilný sortiment, dlho žijúce produkty)
  model      – názov po prvú čiarku / „|“, voliteľne orezaný regexom model_cut_regex (varianty, kus po kuse)
  attribute  – hodnota atribútu z feedu: group_attribute = brand | product_type_level1–5 | category_level1–5 |
               custom_attribute0–4 (napr. kategórie s rôznou ekonomikou)

Použitie:
  python3 scripts/product_bucketing.py --client <klient> --out-dir <dir>
  python3 scripts/product_bucketing.py --customer-id <ID> --campaign-ids <ID,ID> --group-by attribute \\
      --group-attribute product_type_level2 --margin 30 --out-dir <dir>
  python3 scripts/product_bucketing.py --client <klient> --print-ads-config   # CONFIG pre Google Ads skript
  Voľby klienta sú v operations/product-bucketing-config.json, CLI ich prebije.
"""
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)
import argparse
import csv
import datetime as dt
import json
import os
import re
import statistics
import sys
from collections import Counter, defaultdict

import stat_models                                                  # rovnaký priečinok

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT, "operations", "product-bucketing-config.json")
WINDOWS = [30, 60, 90, 120, 180]
ORDER = ["PLATINUM", "GOLD", "SILVER", "BRONZE"]
TROAS_MULT = {"PLATINUM": 0.9, "GOLD": 1.0, "SILVER": 1.2, "BRONZE": 1.1}   # násobky cieľa obchodu (článok)
# Skupina pod týmto počtom konverzií mesačne dostane Max. hodnotu konverzií bez cieľa (štandard tROAS od 50,
# bidding-strategy-selector-skill.md a budget_advisor.py MIN_CONV_FOR_TROAS); cieľ sa uvedie ako „neskôr“.
MIN_CONV_TROAS = 50
DAILY_CHECK_CONFIG = os.path.join(ROOT, "operations", "daily-check-config.json")   # value_vat účtu
BUDGET_TILT = {"PLATINUM": 1.15, "GOLD": 1.0, "SILVER": 0.8, "BRONZE": 0.9}  # posun podielu na nákladoch k cieľu
BACKTEST_OFFSETS = [0, 14, 28, 42]  # posuny konca spätného testu v dňoch (posuvný test, nie jedno rozdelenie)
ATTRIBUTES = (["brand"] + [f"product_type_level{i}" for i in range(1, 6)] + [f"category_level{i}" for i in range(1, 6)]
              + [f"custom_attribute{i}" for i in range(5)])   # polia shopping_product použiteľné na zoskupenie/scope


# ---------------------------------------------------------------- Google Ads
def ads_client(login_customer_id):
    from google.ads.googleads.client import GoogleAdsClient
    return GoogleAdsClient.load_from_dict({
        "client_id": os.environ["GOOGLE_ADS_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_ADS_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_ADS_REFRESH_TOKEN"],
        "login_customer_id": login_customer_id or os.environ["GOOGLE_ADS_CUSTOMER_ID"],
        "use_proto_plus": True,
    })


def account_currency(ga, cid):
    """Mena účtu (customer.currency_code); pri chybe prázdna, radšej nič než zlá mena."""
    try:
        return next(iter(ga.search(customer_id=cid, query="SELECT customer.currency_code FROM customer"))
                    ).customer.currency_code or ""
    except Exception:
        return ""


def campaigns_info(ga, cid, ids):
    q = f"""SELECT campaign.id, campaign.name, campaign.status, campaign.advertising_channel_type,
              campaign.bidding_strategy_type, campaign.target_roas.target_roas,
              campaign.maximize_conversion_value.target_roas, campaign_budget.amount_micros
            FROM campaign WHERE campaign.id IN ({','.join(ids)})"""
    out = {}
    for r in ga.search(customer_id=cid, query=q):
        c = r.campaign
        out[str(c.id)] = {"name": c.name, "status": c.status.name, "type": c.advertising_channel_type.name,
                          "bidding": c.bidding_strategy_type.name,
                          "target_roas": c.target_roas.target_roas or c.maximize_conversion_value.target_roas or None,
                          "budget": r.campaign_budget.amount_micros / 1e6}
    missing = set(ids) - set(out)
    if missing:
        raise SystemExit(f"Kampane {', '.join(sorted(missing))} v účte {cid} neexistujú.")
    return out


def default_campaigns(ga, cid, exclude):
    q = """SELECT campaign.id, campaign.name FROM campaign
           WHERE campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'
             AND campaign.advertising_channel_type IN ('SHOPPING', 'PERFORMANCE_MAX')"""
    return [str(r.campaign.id) for r in ga.search(customer_id=cid, query=q) if str(r.campaign.id) not in exclude]


def perf_segment(attribute):
    """Atribút shopping_product → zodpovedajúci segment výkonového reportu (hodnoty majú rovnaký tvar)."""
    if attribute == "brand":
        return "product_brand"
    if attribute.startswith("product_type_level"):
        return "product_type_l" + attribute[-1]
    return "product_" + attribute   # category_levelN, custom_attributeN


def pull_perf(ga, cid, camp_ids, start, end, conv_action, scope_attr=None):
    """Denné riadky (item, dátum) → [impr, clicks, cost, conv, value]. So `scope_attr` vráti aj hodnotu
    atribútu z posledného dňa výkonu každej položky (pre produkty, ktoré už nie sú v katalógu)."""
    rows = defaultdict(lambda: [0, 0, 0.0, 0.0, 0.0])
    titles = {}
    seen_attr = {}   # item → (dátum, hodnota scope atribútu)
    seg = perf_segment(scope_attr) if scope_attr else None
    flt = f"segments.date BETWEEN '{start}' AND '{end}' AND campaign.id IN ({','.join(camp_ids)})"
    q = f"""SELECT campaign.id, segments.date, segments.product_item_id, segments.product_title,
              {f"segments.{seg}," if seg else ""}
              metrics.impressions, metrics.clicks, metrics.cost_micros, metrics.conversions, metrics.conversions_value
            FROM shopping_performance_view WHERE {flt} AND metrics.impressions > 0"""
    for r in ga.search(customer_id=cid, query=q):
        k = (r.segments.product_item_id.lower(), r.segments.date)
        if seg and k[1] >= seen_attr.get(k[0], ("",))[0]:
            seen_attr[k[0]] = (k[1], getattr(r.segments, seg))
        x = rows[k]
        m = r.metrics
        x[0] += m.impressions
        x[1] += m.clicks
        x[2] += m.cost_micros / 1e6
        if not conv_action:
            x[3] += m.conversions
            x[4] += m.conversions_value
        titles[k[0]] = r.segments.product_title
    if conv_action:
        # Konkrétna akcia cez all_conversions – funguje pre primárnu aj sekundárnu akciu.
        q = f"""SELECT campaign.id, segments.date, segments.product_item_id, segments.conversion_action_name,
                  metrics.all_conversions, metrics.all_conversions_value
                FROM shopping_performance_view WHERE {flt} AND metrics.all_conversions > 0"""
        seen = Counter()
        for r in ga.search(customer_id=cid, query=q):
            seen[r.segments.conversion_action_name] += r.metrics.all_conversions
            if r.segments.conversion_action_name == conv_action:
                x = rows[(r.segments.product_item_id.lower(), r.segments.date)]
                x[3] += r.metrics.all_conversions
                x[4] += r.metrics.all_conversions_value
        if conv_action not in seen:
            print(f"⚠️  Akcia '{conv_action}' nemá v okne na produktoch žiadne konverzie. Akcie s konverziami: "
                  + ", ".join(f"{n} ({v:.0f})" for n, v in seen.most_common(8)), file=sys.stderr)
    return rows, titles, {item: value for item, (_, value) in seen_attr.items()}


def pull_catalog(ga, cid):
    q = ("SELECT shopping_product.item_id, shopping_product.title, shopping_product.availability, "
         "shopping_product.feed_label, " + ", ".join(f"shopping_product.{a}" for a in ATTRIBUTES) + " FROM shopping_product")
    cat = {}
    for r in ga.search(customer_id=cid, query=q):
        p = r.shopping_product
        k = p.item_id.lower()
        attrs = {a: getattr(p, a) for a in ATTRIBUTES}
        c = cat.setdefault(k, {"id": p.item_id, "title": p.title, "attrs": attrs, "in_stock": False, "feeds": set(),
                               "labels": [attrs[f"custom_attribute{i}"] for i in range(5)]})
        c["in_stock"] |= p.availability.name == "IN_STOCK"
        c["feeds"].add(p.feed_label)
    return cat


def campaign_cost(ga, cid, camp_ids, start, end):
    """Útrata kampaní za obdobie: campaign.id → suma."""
    q = f"""SELECT campaign.id, metrics.cost_micros FROM campaign
            WHERE segments.date BETWEEN '{start}' AND '{end}' AND campaign.id IN ({','.join(camp_ids)})"""
    cost = defaultdict(float)
    for r in ga.search(customer_id=cid, query=q):
        cost[str(r.campaign.id)] += r.metrics.cost_micros / 1e6
    return cost


# ---------------------------------------------------------------- zoskupenie
def make_key_fn(group_by, titles, catalog, cut_regex=None, attribute=None):
    if group_by == "id":
        return lambda item: item
    if group_by == "attribute":
        if attribute not in ATTRIBUTES:
            raise SystemExit(f"group_attribute musí byť jeden z: {', '.join(ATTRIBUTES)}")
        return lambda item: ((catalog.get(item, {}).get("attrs", {}).get(attribute) or "(bez hodnoty)").strip().lower())
    cut = re.compile(cut_regex, re.I) if cut_regex else None

    def model(item):
        t = (titles.get(item) or item).strip()
        t = re.split(r"[,|]", t, maxsplit=1)[0]
        if cut:
            t = cut.split(t, maxsplit=1)[0]
        return re.sub(r"\s+", " ", t).strip().lower() or item
    return model


def aggregate(rows, key_fn, start, end):
    """(item, date) → entita: [clicks, cost, conv, value, items]."""
    agg = defaultdict(lambda: [0, 0.0, 0.0, 0.0, set()])
    for (item, d), x in rows.items():
        if start <= d <= end:
            a = agg[key_fn(item)]
            a[0] += x[1]
            a[1] += x[2]
            a[2] += x[3]
            a[3] += x[4]
            a[4].add(item)
    return agg


def shrunk_roas(agg) -> tuple[dict, dict]:
    """Empirical Bayes ROAS (Gamma–Poisson, obdoba Beta-Binomial pre konverzie na euro nákladov), 21. 10. 2026.

    Konverzie entity ~ Poisson(náklady × λ), λ ~ Gamma(α, β). α a β sa odhadnú metódou momentov z rozptylu
    konverzií na euro medzi entitami (koľko sa produkty naozaj líšia nad rámec náhody). Odhad entity je
    (konverzie + α) ÷ (náklady + β) × vlastná hodnota objednávky (pri nule konverzií priemer účtu).
    Entita s pár eurami ostane blízko priemeru účtu, entita s veľa dátami pri svojom výsledku. β je „koľko eur
    nákladov má priemer váhu“. Bez rozptylu nad náhodou (všetky entity rovnaké) β = ∞ a všetky dostanú priemer.
    agg: entita → [kliky, náklady, konverzie, hodnota, …]. Vracia ({entita: ROAS}, {"alpha", "beta", "rate", "aov"})."""
    xs = [(x[1], x[2], x[3]) for x in agg.values() if x[1] > 0]
    cost = sum(c for c, _, _ in xs)
    conv = sum(k for _, k, _ in xs)
    value = sum(v for _, _, v in xs)
    if not xs or not cost or not conv:
        return {k: (x[3] / x[1] if x[1] else 0.0) for k, x in agg.items()}, {"alpha": None, "beta": None}
    rate, aov = conv / cost, value / conv
    # Rozptyl medzi entitami očistený o Poissonov šum; výpočet je spoločný v stat_models.
    prior = stat_models.gamma_poisson_prior([(c, k) for c, k, _ in xs])
    alpha, beta = prior["alpha"], prior["beta"]
    out = {}
    for k, x in agg.items():
        c, n, v = x[1], x[2], x[3]
        r = rate if beta is None else (n + alpha) / (c + beta)
        # Hodnota objednávky je vlastnosť produktu (cena), nie náhoda: ostáva vlastná. Náhodný je počet konverzií.
        # Priemer účtu len pri nule konverzií, keď vlastná hodnota objednávky nie je známa.
        a = v / n if n > 0 else aov
        out[k] = r * a
    return out, {"alpha": alpha, "beta": beta, "rate": rate, "aov": aov}


def classify(agg, entities, p):
    """Buckety v poradí BRONZE → PLATINUM → SILVER → GOLD. Prahy z rozdelenia v účte.

    S p["shrinkage"] sa podmienka SILVER (ROAS v spodnej štvrtine) posudzuje cez Empirical Bayes ROAS
    (shrunk_roas): produkt s pár predajmi do SILVER nespadne len preto, že mal náhodou nízky ROAS. PLATINUM
    (podiel na hodnote), BRONZE (0 klikov) a SILVER pri nule konverzií s dosť klikmi a nákladmi sa nemenia."""
    out = {}
    sellers = sorted([k for k in agg if agg[k][2] > 0], key=lambda k: -agg[k][3])
    total_val = sum(agg[k][3] for k in sellers) or 1
    plat, cum = [], 0.0
    # Pri málo entitách (zoskupenie podľa kategórie/značky) PLATINUM najviac ~štvrtina predávajúcich, nie 10–50.
    pmin = min(p["platinum_min"], max(1, len(sellers) // 4))
    for k in sellers:
        if len(plat) >= p["platinum_max"]:
            break
        if cum / total_val >= p["platinum_value_share"] and len(plat) >= pmin:
            break
        if agg[k][2] >= p["platinum_min_sales"]:
            plat.append(k)
            cum += agg[k][3]
    plat = set(plat)
    costs = [x[1] for x in agg.values() if x[1] > 0]
    med = statistics.median(costs) if costs else 0
    if p.get("shrinkage"):
        eb, prior = shrunk_roas(agg)
        r_of = lambda k: eb.get(k, 0.0)
    else:
        prior = None
        r_of = lambda k: agg[k][3] / agg[k][1] if agg[k][1] else 0.0
    roas = sorted(r_of(k) for k in sellers if agg[k][1] > 0)
    q1 = roas[len(roas) // 4] if roas else 0
    if prior is not None and prior.get("beta") is None:
        # Rozdiely medzi produktmi sú v rámci náhody: podľa ROAS sa nedá nikoho označiť za slabého. Ostáva len
        # SILVER pri nule konverzií s dosť klikmi a nákladmi (inak by poradie vyrobili drobné rozdiely v hodnote).
        q1 = float("-inf")
    for k in entities | set(agg):
        x = agg.get(k, [0, 0.0, 0.0, 0.0, set()])
        if x[0] == 0:
            out[k] = "BRONZE"
        elif k in plat:
            out[k] = "PLATINUM"
        elif x[0] >= p["min_clicks"] and x[1] > med and (x[2] == 0 or r_of(k) <= q1):
            out[k] = "SILVER"
        else:
            out[k] = "GOLD"
    info = {"median_cost": med, "roas_q1": q1 if q1 != float("-inf") else None,
            "platinum_value_share": cum / total_val}
    if prior is not None:
        info["shrinkage"] = prior
    return out, info


def bucket_sums(agg, buckets):
    s = {b: [0, 0, 0.0, 0.0, 0.0] for b in ORDER + ["NOVÉ"]}  # entít, klikov, cost, conv, value
    for k, x in agg.items():
        b = s[buckets.get(k, "NOVÉ")]
        b[0] += 1
        b[1] += x[0]
        b[2] += x[1]
        b[3] += x[2]
        b[4] += x[3]
    return s


def spearman(a, b):
    """Spearmanova korelácia poradí. Zhodné hodnoty dostanú priemerné poradie, inak by entity s rovnakým
    ROAS (typicky nula v oboch poloviciach) vyrobili falošnú zhodu. None pri menej než 5 pároch alebo keď
    má jeden rad nulový rozptyl (poradie sa nedá určiť)."""
    n = len(a)
    if n < 5:
        return None

    def rank(v):
        order = sorted(range(n), key=lambda i: v[i])
        r = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2
            i = j + 1
        return r
    ra, rb = rank(a), rank(b)
    ma, mb = sum(ra) / n, sum(rb) / n
    va, vb = sum((x - ma) ** 2 for x in ra), sum((y - mb) ** 2 for y in rb)
    if not va or not vb:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / (va * vb) ** 0.5


def roas(x):
    return x[4] / x[2] if x[2] else 0.0


def account_vat(client: str | None) -> float | None:
    """`value_vat` účtu z daily-check-config.json (1 + DPH, ak sú hodnoty konverzií s DPH). None, ak nie je zadané."""
    return account_field(client, "value_vat")


def account_field(client: str | None, field: str):
    """Pole účtu z daily-check-config.json (`value_vat`, `returns`…), None bez neho."""
    if not client or not os.path.exists(DAILY_CHECK_CONFIG):
        return None
    with open(DAILY_CHECK_CONFIG, encoding="utf-8") as fh:
        accounts = json.load(fh).get("accounts", [])
    return next((a.get(field) for a in accounts if a.get("client") == client), None)


def break_even_roas(margin: float | None, vat: float = 1.0) -> float | None:
    """Bod zvratu ROAS (násobok) = DPH v hodnote ÷ marža. Marža v percentách (60 = 60 %)."""
    return vat * 100 / margin if margin else None


def bucket_target(bucket: str, actual_roas: float, conv_month: float, store_target: float | None,
                  margin: float | None, vat: float = 1.0, explicit_target: float | None = None) -> dict:
    """Stratégia a cieľ pre jednu skupinu.

    - Pod MIN_CONV_TROAS konverziami mesačne: Max. hodnota konverzií bez cieľa, cieľ len ako „neskôr“.
    - Cieľ = cieľ obchodu × TROAS_MULT, nikdy pod bodom zvratu (zdvihne sa naň a výstup to povie).
    - Cena cieľa v zisku: skupina, ktorej cieľ je pod jej dosiahnutým ROAS
      (typicky PLATINUM 0,9×), časom k cieľu klesne. Pri známej marži `needed_growth` = o koľko musí narásť útrata
      skupiny, aby zisk po reklame ostal ako dnes; záporné = o koľko smie klesnúť. Bez marže `zero_margin` = marža,
      pri ktorej je cieľ na nule."""
    import change_impact   # rovnaký priečinok; vzorec potrebného rastu útraty
    be = break_even_roas(margin, vat)
    target = (explicit_target if explicit_target is not None
              else store_target * TROAS_MULT[bucket] if store_target else None)
    raised = bool(target and be and target < be)
    if raised:
        target = be
    out = {"strategy": "tROAS" if conv_month >= MIN_CONV_TROAS else "MAX_VALUE",
           "troas": None, "troas_later": None, "raised_to_break_even": raised,
           "needed_growth": None, "zero_margin": (vat / target) if target and not margin else None}
    if target is None:
        out["strategy"] = "MAX_VALUE"
        return out
    out["troas" if out["strategy"] == "tROAS" else "troas_later"] = target
    if margin and actual_roas:
        out["needed_growth"] = change_impact.required_spend_growth(actual_roas, target, margin / 100, vat)
    return out


def target_text(x: dict) -> str:
    """Stratégia a cieľ skupiny do riadku plánu."""
    if x["strategy"] == "MAX_VALUE":
        later = f", cieľ {x['troas_later']:.2f} až od {MIN_CONV_TROAS} konv./mes." if x["troas_later"] else ""
        return f"Max. hodnota bez cieľa{later}"
    text = f"tROAS {x['troas']:.2f}" + (" (zdvihnuté na bod zvratu)" if x["raised_to_break_even"] else "")
    if x["needed_growth"] is not None:
        g = x["needed_growth"]
        text += (f"; na rovnaký zisk útrata +{g * 100:.0f} %" if g > 0 else
                 f"; útrata smie klesnúť o {-g * 100:.0f} %" if g < 0 else "")
    elif x["zero_margin"]:
        text += f"; na nule pri marži {x['zero_margin'] * 100:.0f} %"
    return text


# ---------------------------------------------------------------- alternatíva podľa marže
# Východisko:
# delenie podľa ROAS posúva peniaze k „hrdinom“, ktorí môžu mať nízku maržu. S maržou po produktoch alebo
# kategóriách skript spraví druhé delenie podľa marže v eurách (hodnota bez DPH × marža) a cieľ každej skupiny
# odvodí z jej marže tak, aby euro reklamy prinieslo v každej skupine rovnaký zisk (rovnaký POAS).
MARGIN_MIN_COVERAGE = 0.8     # pod týmto podielom hodnoty s maržou sa alternatíva nepočíta (rozhodovala by fallback marža)


def parse_margin(text) -> float | None:
    """Marža z bunky tabuľky v percentách: „45“, „45 %“, „45,5%“, „0,45“ → 45 / 45 / 45,5 / 45. Prázdne → None."""
    t = str(text or "").strip().replace("%", "").replace(",", ".").replace(" ", "").strip()
    if not t:
        return None
    try:
        v = float(t)
    except ValueError:
        return None
    v = v * 100 if 0 < v < 1 else v
    return v if 0 < v < 100 else None


def read_margins(path: str) -> tuple[dict, dict]:
    """Marže z CSV: (kategória → %, ID produktu → %). Hlavička sa hľadá v ľubovoľnom riadku (export hárku „Marže“
    má nad ňou vysvetlivky): stĺpec s „kategór“ alebo „id“ a stĺpec s „marž“/„marz“. Riadok „Vzor…“ sa preskočí."""
    import unicodedata
    norm = lambda s: unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().strip().lower()
    with open(path, encoding="utf-8-sig", newline="") as fh:
        text = fh.read()
    delim = ";" if text.count(";") > text.count(",") else ","
    rows = list(csv.reader(text.splitlines(), delimiter=delim))
    by_cat, by_id, head = {}, {}, None
    for row in rows:
        cells = [norm(c) for c in row]
        if head is None:
            key = next((i for i, c in enumerate(cells) if c.startswith("kategor") or c == "id"), None)
            val = next((i for i, c in enumerate(cells) if c.startswith("marz")), None)
            if key is not None and val is not None:
                head = (key, val, cells[key] == "id")
            continue
        key, val, is_id = head
        if len(row) <= max(key, val) or not row[key].strip() or cells[key].startswith("vzor"):
            continue
        m = parse_margin(row[val])
        if m is not None:
            (by_id if is_id else by_cat)[row[key].strip().lower() if is_id else row[key].strip()] = m
    if head is None:
        raise SystemExit(f"V {path} chýba hlavička so stĺpcom kategórie (alebo id) a marže.")
    return by_cat, by_id


def item_margins(catalog: dict, by_cat: dict, by_id: dict, cat_map: dict | None, fallback: float | None) -> dict:
    """Marža každej položky katalógu v %: ID produktu > kategória (najhlbšia úroveň product_type, ktorá je
    v mape) > fallback (marža účtu). Bez mapy sa názov kategórie porovná priamo s hodnotou product_type."""
    value_to_cat = {}
    for cat, values in (cat_map or {c: [c] for c in by_cat}).items():
        if cat.startswith("_") or not isinstance(values, list):
            continue   # poznámka v konfigurácii
        for v in values:
            value_to_cat[str(v).strip().lower()] = cat
    out = {}
    for k, c in catalog.items():
        m = by_id.get(k)
        if m is None:
            for lvl in range(5, 0, -1):
                cat = value_to_cat.get((c["attrs"].get(f"product_type_level{lvl}") or "").strip().lower())
                if cat and cat in by_cat:
                    m = by_cat[cat]
                    break
        out[k] = m if m is not None else fallback
    return out


def margin_rows(rows: dict, margins: dict, vat: float, fallback: float | None = None) -> dict:
    """Denné riadky s hodnotou nahradenou maržou v eurách (hodnota ÷ DPH × marža). Položka mimo katalógu (predaný
    kus) dostane fallback. Položky bez marže vypadnú."""
    out = {}
    for (item, d), x in rows.items():
        m = margins.get(item) or fallback
        if m:
            out[(item, d)] = [x[0], x[1], x[2], x[3], x[4] / vat * m / 100]
    return out


def min_sellers(agg, params) -> int:
    """10 predávajúcich produktov podľa článku; pri zoskupení do pár kategórií stačí polovica entít s klikmi (min. 3)."""
    return min(params["min_sellers"], max(3, sum(1 for x in agg.values() if x[0] > 0) // 2))


def backtest(rows, key_fn, params, bt_days, end_d) -> list[dict]:
    """Buckety z 1. polovice okna → výkon v 2. polovici, posuvne na BACKTEST_OFFSETS. `value` v riadkoch je hodnota
    konverzií (delenie podľa ROAS) alebo marža v eurách (alternatíva podľa marže, pomer je potom POAS)."""
    half = bt_days // 2
    splits = []
    for off in BACKTEST_OFFSETS:
        e = end_d - dt.timedelta(days=off)
        d_ = lambda n: (e - dt.timedelta(days=n - 1)).isoformat()
        h1 = aggregate(rows, key_fn, d_(bt_days), d_(half + 1))
        h2 = aggregate(rows, key_fn, d_(half), e.isoformat())
        bt_buckets, _ = classify(h1, set(), params)
        bt = bucket_sums(h2, bt_buckets)
        rest = [sum(bt[b][i] for b in ("GOLD", "SILVER", "BRONZE", "NOVÉ")) for i in range(5)]
        both = [k for k in h1 if h1[k][0] >= 20 and h2.get(k, [0])[0] >= 20]
        if sum(1 for x in h1.values() if x[2] > 0) < min_sellers(h1, params):
            # 1. polovica bez dosť predajov (napr. nová konverzná akcia) – test by ukázal falošnú nulu
            splits.append({"h1": [d_(bt_days), d_(half + 1)], "h2": [d_(half), e.isoformat()], "buckets": None,
                           "platinum_edge": None, "silver_holds": False, "spearman_roas": None, "n_both": len(both),
                           "skipped": "málo predajov v 1. polovici"})
            continue
        splits.append({
            "h1": [d_(bt_days), d_(half + 1)], "h2": [d_(half), e.isoformat()],
            "buckets": {b: dict(zip(["entit", "clicks", "cost", "conv", "value"], v)) for b, v in bt.items()},
            "platinum_edge": roas(bt["PLATINUM"]) / roas(rest) if roas(rest) else None,
            "silver_holds": bt["SILVER"][2] > 0 and roas(bt["SILVER"]) < 0.8 * roas(bt["GOLD"]),
            "spearman_roas": spearman([h1[k][3] / h1[k][1] if h1[k][1] else 0 for k in both],
                                      [h2[k][3] / h2[k][1] if h2[k][1] else 0 for k in both]),
            "n_both": len(both)})
    return splits


def edge_verdicts(splits) -> tuple[list[str], float | None, float | None]:
    """Verdikty spätného testu (spoločné pre delenie podľa ROAS aj podľa marže) a medián / minimum prevahy PLATINUM."""
    valid = [s for s in splits if s["buckets"]]
    edges = [s["platinum_edge"] for s in valid if s["platinum_edge"] is not None]
    med = statistics.median(edges) if edges else None
    low = min(edges) if edges else None
    out = []
    if len(valid) < 2:
        out.append(f"NEROZHODNUTEĽNÉ: spätný test sa dal spraviť len na {len(valid)} z {len(splits)} oknách "
                   "(málo predajov v histórii – zmena merania? skús --conv-action a --end na čisté obdobie).")
    elif len(edges) < 2:
        out.append(f"NEROZHODNUTEĽNÉ: pomer PLATINUM/zvyšok sa dal zmerať len na {len(edges)} z {len(valid)} "
                   "okien (zvyšok produktov nemal v 2. polovici náklady alebo hodnotu).")
    elif med < 1.2 or low < 1.0:
        out.append(f"NEDELIŤ: spätný test – PLATINUM v 2. polovici medián {med:.2f}×, minimum "
                   f"{low:.2f}× zvyšku (treba medián ≥ 1,2 a minimum ≥ 1,0).")
    return out, med, low


def margin_targets(sums_value: dict, sums_margin: dict, store_target: float | None, vat: float,
                   per_month) -> dict:
    """Cieľ a stratégia skupín alternatívy. Cieľ obchodu (ROAS) sa prevedie na zisk z eura reklamy pri priemernej
    marži (POAS = ROAS × marža ÷ DPH) a ten istý POAS sa vráti na ROAS podľa marže skupiny: skupina s vyššou maržou
    unesie nižší tROAS. `sums_*` = bucket → [entít, klikov, cost, conv, hodnota | marža v €]."""
    tot_value = sum(x[4] for x in sums_value.values())
    tot_margin = sum(x[4] for x in sums_margin.values())
    blend = tot_margin / (tot_value / vat) if tot_value else None            # priemerná marža (podiel)
    poas = store_target * blend / vat if store_target and blend else None
    out = {}
    for b, xv in sums_value.items():
        xm = sums_margin[b]
        m_b = xm[4] / (xv[4] / vat) if xv[4] else blend
        target = poas * vat / m_b if poas and m_b else None
        out[b] = {"margin": m_b, "poas": xm[4] / xv[2] if xv[2] else 0.0,
                  **bucket_target(b, roas(xv), per_month(xv[3]), None, m_b * 100 if m_b else None, vat,
                                  explicit_target=target)}
    return {"blend_margin": blend, "store_poas": poas, "buckets": out}


def margin_alternative(rows, margins, fallback, vat, key_fn, entities, params, start, end, bt_days, end_d,
                       roas_buckets, main_agg, keep_bronze, store_target, per_month, pool) -> dict:
    """Druhé delenie podľa marže v eurách: rovnaké pravidlá zatriedenia a spätného testu ako pri ROAS, len hodnota
    konverzií je nahradená maržou (pomer v triedení a teste je tak POAS). Vráti `skipped`, keď marža nepokrýva
    aspoň MARGIN_MIN_COVERAGE hodnoty alebo je všade rovnaká (delenie by vyšlo ako podľa ROAS)."""
    in_window = [(i, x) for (i, d), x in rows.items() if start <= d <= end]
    tot = sum(x[4] for _, x in in_window)
    known = sum(x[4] for i, x in in_window if margins.get(i) or fallback)
    coverage = known / tot if tot else 0.0
    used = {round(margins.get(i) or fallback, 1) for i, x in in_window if x[4] > 0 and (margins.get(i) or fallback)}
    if coverage < MARGIN_MIN_COVERAGE:
        return {"skipped": f"marža pokrýva len {coverage:.0%} hodnoty konverzií v okne (treba "
                           f"{MARGIN_MIN_COVERAGE:.0%}); doplň kategórie alebo ich priradenie v margin_categories",
                "coverage": coverage}
    if len(used) <= 1:
        return {"skipped": "marža je pre všetky predávané produkty rovnaká, delenie by vyšlo rovnako ako podľa ROAS",
                "coverage": coverage}
    rows_m = margin_rows(rows, margins, vat, fallback)
    agg_m = aggregate(rows_m, key_fn, start, end)
    buckets_m, thr = classify(agg_m, entities, params)
    splits = backtest(rows_m, key_fn, params, bt_days, end_d)
    edge_notes, edge_med, edge_min = edge_verdicts(splits)
    valid = [s for s in splits if s["buckets"]]
    silver_holds = bool(valid) and sum(s["silver_holds"] for s in valid) >= len(valid) - 1
    sums_m = bucket_sums(agg_m, buckets_m)
    sums_v = bucket_sums({k: v for k, v in main_agg.items() if k in agg_m}, buckets_m)
    final = {"PLATINUM": "PLATINUM", "GOLD": "GOLD", "SILVER": "GOLD", "BRONZE": "GOLD"}
    if per_month(sums_v["SILVER"][3]) >= params["min_conv_month_campaign"] and silver_holds:
        final["SILVER"] = "SILVER"
    if keep_bronze:
        final["BRONZE"] = "BRONZE"

    def fold(sums):
        out = defaultdict(lambda: [0, 0, 0.0, 0.0, 0.0])
        for b, x in sums.items():
            if b in final:
                for i in range(5):
                    out[final[b]][i] += x[i]
        return dict(out)
    fv, fm = fold(sums_v), fold(sums_m)
    targets = margin_targets(fv, fm, store_target, vat, per_month)
    tot_cost = sum(x[2] for x in fv.values()) or 1
    w = {b: x[2] / tot_cost * BUDGET_TILT[b] for b, x in fv.items()}
    wsum = sum(w.values()) or 1
    plan = {b: {"entit": x[0], "cost_share": x[2] / tot_cost, "roas": roas(x), "conv_month": per_month(x[3]),
                "budget_day": pool * w[b] / wsum, **targets["buckets"][b]} for b, x in fv.items()}

    def entity(k):
        v = main_agg.get(k, [0, 0.0, 0.0, 0.0])
        return {"entita": k, "value": round(v[3], 2), "roas": round(v[3] / v[1], 2) if v[1] else None,
                "margin": round(agg_m[k][3] / (v[3] / vat) * 100, 1) if v[3] and k in agg_m else None}
    by_value = lambda ks: [entity(k) for k in sorted(ks, key=lambda k: -main_agg.get(k, [0, 0, 0, 0])[3])]
    return {"coverage": coverage, "margins_used": sorted(used), "thresholds": thr, "buckets": buckets_m,
            "final_map": final, "splits": splits, "verdicts": edge_notes, "platinum_edge_median": edge_med,
            "platinum_edge_min": edge_min, "blend_margin": targets["blend_margin"], "store_poas": targets["store_poas"],
            "plan": plan,
            # Hrdinovia s nízkou maržou: PLATINUM podľa ROAS, podľa marže nie. Skryté s vysokou maržou: naopak.
            "roas_only": by_value([k for k in main_agg if roas_buckets.get(k) == "PLATINUM"
                                   and buckets_m.get(k) != "PLATINUM"]),
            "margin_only": by_value([k for k in agg_m if buckets_m.get(k) == "PLATINUM"
                                     and roas_buckets.get(k) != "PLATINUM"])}


def print_shrinkage(cmp: dict, main_agg: dict, cur: str = "") -> None:
    """Porovnanie podmienky SILVER so stiahnutím ROAS (Empirical Bayes) a bez neho."""
    on = cmp["active"]
    pr = cmp["prior"]
    head = ("zapnuté (vypína --no-shrinkage alebo \"shrinkage\": false v configu)" if on
            else "vypnuté pre tohto klienta, náhľad")
    weight = (f"priemer účtu má váhu {pr['beta']:.0f} {cur} nákladov".replace("  ", " ") if pr.get("beta")
              else "rozdiely medzi produktmi sú v rámci náhody, všetky by dostali priemer účtu")
    print(f"\nEMPIRICAL BAYES ROAS pri SILVER ({head}): {weight}")
    now, other = ("so stiahnutím", "bez neho") if on else ("bez stiahnutia", "so stiahnutím")
    print(f"  SILVER {now}: {cmp['silver_now']} entít, {other}: {cmp['silver_other']}"
          f" | rozdiel vo výsledných labeloch: {cmp['label_changes']} produktov")

    def show(ks):
        rows = sorted(ks, key=lambda k: -main_agg[k][1])[:6]
        return "; ".join(f"{k[:40]} ({main_agg[k][2]:.0f} konv., {main_agg[k][1]:.0f} {cur}, ROAS "
                         f"{main_agg[k][3] / main_agg[k][1]:.2f})" for k in rows) or "žiadne"
    print(f"  {other.capitalize()} by do SILVER pribudli: {show(cmp['to_silver'])}")
    print(f"  {other.capitalize()} by zo SILVER vypadli: {show(cmp['from_silver'])}")


def print_margin_alternative(alt: dict, vat: float) -> None:
    print("\nALTERNATÍVA PODĽA MARŽE (zisk z eura reklamy, POAS):")
    if alt.get("skipped"):
        print(f"  nepočíta sa: {alt['skipped']}")
        return
    print(f"  marža pokrýva {alt['coverage']:.0%} hodnoty, použité marže {', '.join(f'{m:g} %' for m in alt['margins_used'])}"
          + (f" | priemerná marža {alt['blend_margin'] * 100:.0f} %, cieľ obchodu = POAS {alt['store_poas']:.2f}"
             if alt.get("store_poas") else ""))
    edges = [s["platinum_edge"] for s in alt["splits"] if s.get("platinum_edge")]
    print("  spätný test (POAS PLATINUM / zvyšok): " + (", ".join(f"{e:.2f}×" for e in edges) or "–")
          + (f" → medián {alt['platinum_edge_median']:.2f}×" if alt.get("platinum_edge_median") else ""))
    for b, x in alt["plan"].items():
        print(f"  {b:9} entít {x['entit']:5}  podiel cost {x['cost_share']:5.0%}  konv/mes {x['conv_month']:6.1f}  "
              f"ROAS {x['roas']:.2f}  marža {x['margin'] * 100 if x['margin'] else 0:4.0f} %  POAS {x['poas']:.2f}  "
              f"rozpočet {x['budget_day']:7.1f}/deň  {target_text(x)}")
    for title, key in (("PLATINUM len podľa ROAS (hrdinovia s nižšou maržou)", "roas_only"),
                       ("PLATINUM len podľa marže (vyššia marža, menší obrat)", "margin_only")):
        items = alt[key][:6]
        print(f"  {title}: " + ("; ".join(f"{e['entita'][:40]} (ROAS {e['roas']}, marža "
                                         f"{e['margin'] if e['margin'] is not None else '–'} %)" for e in items)
                                if items else "žiadne"))
    print("  VERDIKT ALTERNATÍVY: " + (" | ".join(alt["verdicts"]) if alt["verdicts"] else "delenie podľa marže má dátovú oporu.")
          + " Hodnota je priradená klikanému produktu, nie predanému (Shopping); pri nákupe iného produktu z tej istej"
            " kategórie to nevadí.")


def print_ads_config(cfg, pick, group_by, group_attr, scope_attr, scope_vals, conv_action, label_field, prefix, params,
                     excl, window):
    """CONFIG blok pre google-ads-scripts/product-bucketing-monitor.js z konfigurácie klienta (nič sa neprepisuje ručne).

    Monitor triedi podľa ROAS (s Empirical Bayes podľa params["shrinkage"]). Schválené delenie podľa marže
    (`bucketing_basis`: „marza“) nepočíta: vtedy CONFIG odmietne, inak by údržba vracala produkty k deleniu podľa ROAS."""
    basis = cfg.get("bucketing_basis", "roas")
    if basis not in ("roas", "marza"):
        raise SystemExit(f"bucketing_basis „{basis}“ nepoznám (roas | marza).")
    if basis == "marza":
        raise SystemExit("Schválené je delenie podľa marže (bucketing_basis „marza“), monitor "
                         "google-ads-scripts/product-bucketing-monitor.js triedi podľa ROAS a maržu nepočíta. "
                         "CONFIG sa negeneruje: labely udržiavaj z _labels_marza.csv pri každom cykle analýzy.")
    camp = pick("campaign_ids") or []
    camp = camp.split(",") if isinstance(camp, str) else camp
    camp = [c for c in (str(c).strip() for c in camp) if c and c not in excl]   # ako analýza: bez vylúčených
    js = lambda v: json.dumps(v, ensure_ascii=False)
    lines = [
        ("SPREADSHEET_URL", js(cfg.get("spreadsheet_url", "")), "Sheet na Disku"),
        ("MODE", js("PREVIEW"), "'PREVIEW' | 'AUTO'"),
        ("CAMPAIGN_IDS", js(camp), "produktové kampane bez brandu"),
        ("CONVERSION_ACTION", js(conv_action or ""), "'' = metrics.conversions"),
        ("GROUP_BY", js(group_by.upper()), "'ID' | 'MODEL' | 'ATTRIBUTE'"),
        ("GROUP_ATTRIBUTE", js(group_attr or ""), "pri GROUP_BY = 'ATTRIBUTE'"),
        ("MODEL_CUT_REGEX", js(pick("model_cut_regex") or ""), "pri GROUP_BY = 'MODEL'"),
        ("SCOPE_ATTRIBUTE", js(scope_attr), ""),
        ("SCOPE_VALUES", js(sorted(scope_vals) if scope_vals else []), "[] = celý katalóg"),
        ("LABEL_FIELD", js(label_field), ""),
        ("LABEL_PREFIX", js(prefix), ""),
        ("BUCKETS", js(cfg.get("ads_script_buckets", ["PLATINUM", "GOLD"])), "ostatné sa zlúčia do GOLD"),
        ("WINDOW_DAYS", str(window or 30), "okno zo schválenej analýzy"), ("CHECK_DAYS", "7", ""),
        ("MIN_CLICKS", str(params["min_clicks"]), ""),
        ("PLATINUM_MIN", str(params["platinum_min"]), ""), ("PLATINUM_MAX", str(params["platinum_max"]), ""),
        ("PLATINUM_VALUE_SHARE", str(params["platinum_value_share"]), ""),
        ("PLATINUM_MIN_SALES", str(params["platinum_min_sales"]), ""),
        ("SHRINKAGE", js(bool(params["shrinkage"])), "Empirical Bayes ROAS pri SILVER, zhodne s analýzou"),
        ("CYCLE_MIN_CONVERSIONS", str(cfg.get("cycle_min_conversions", 50)), ""),
        ("CYCLE_MIN_DAYS", str(cfg.get("cycle_min_days", 14)), ""),
        ("COOLDOWN_DAYS", str(cfg.get("cooldown_days", 30)), ""),
        ("MAX_MOVE_SHARE", str(cfg.get("max_move_share", 0.10)), ""),
        ("AUTO_LABEL_NEW_ITEMS", "false", ""),
        ("EMAIL", js(cfg.get("email", "")), ""),
    ]
    print("var CONFIG = {")
    for i, (k, v, c) in enumerate(lines):
        row = f"  {k}: {v}" + ("," if i < len(lines) - 1 else "")
        print(row + (" " * max(1, 40 - len(row)) + "// " + c if c else ""))
    print("};")
    if not cfg.get("spreadsheet_url"):
        print("// ⚠️ spreadsheet_url chýba v konfigurácii – založ Sheet v priečinku klienta a doplň ho.", file=sys.stderr)
    if not camp:
        print("// ⚠️ campaign_ids je prázdne (alebo sú všetky vylúčené) – skript bez kampaní nepobeží.", file=sys.stderr)
    if not window:
        print("// ⚠️ window_days chýba – doplň do konfigurácie okno zo schválenej analýzy (riadok „okno N d“) "
              "alebo zadaj --window. Bez neho skript triedi na 30 dňoch, čo nemusí zodpovedať analýze.", file=sys.stderr)


# ---------------------------------------------------------------- hlavný beh
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--client", help="kľúč v operations/product-bucketing-config.json")
    ap.add_argument("--customer-id")
    ap.add_argument("--login-customer-id")
    ap.add_argument("--campaign-ids", help="produktové kampane (čiarkou); default zo configu, inak všetky Shopping/PMax")
    ap.add_argument("--exclude-campaign-ids", help="brand / novinky / ručné stromy (čiarkou)")
    ap.add_argument("--conv-action", help="počítať len túto konverznú akciu (presný názov)")
    ap.add_argument("--group-by", choices=["id", "model", "attribute"])
    ap.add_argument("--model-cut-regex", help="regex, pred ktorým sa z názvu oddelí model (napr. procesor, veľkosť)")
    ap.add_argument("--group-attribute", choices=ATTRIBUTES, help="atribút pre --group-by attribute")
    ap.add_argument("--scope-attribute", choices=ATTRIBUTES, help="atribút na obmedzenie katalógu (default product_type_level1)")
    ap.add_argument("--scope-values", help="povolené hodnoty scope atribútu (čiarkou); prázdne = celý katalóg")
    ap.add_argument("--print-ads-config", action="store_true",
                    help="len vypíše CONFIG pre google-ads-scripts/product-bucketing-monitor.js a skončí")
    ap.add_argument("--margin", type=float, help="marža v %% → bod zvratu = DPH × 100 / marža")
    ap.add_argument("--value-vat", type=float,
                    help="1 + DPH, ak sú hodnoty konverzií s DPH (1.23); inak value_vat z configu alebo účtu")
    ap.add_argument("--target-roas", type=float, help="cieľ obchodu ako ROAS (napr. 5.0 = 500 %%), prebije maržu")
    ap.add_argument("--no-shrinkage", action="store_true",
                    help="SILVER posudzovať cez surový ROAS namiesto Empirical Bayes (predvolene zapnuté; "
                         "v configu \"shrinkage\": false)")
    ap.add_argument("--margins", help="CSV marží po kategóriách alebo ID (export hárku Marže) → alternatíva podľa "
                                      "marže; inak margins_file z configu")
    ap.add_argument("--end", help="koniec okna YYYY-MM-DD (default včera)")
    ap.add_argument("--window", type=int, choices=WINDOWS, help="pevné okno namiesto adaptívneho")
    ap.add_argument("--previous", help="CSV labelov z minulého cyklu → počet presunov")
    ap.add_argument("--out-dir", help="kam uložiť JSON a CSV (povinné okrem --print-ads-config)")
    args = ap.parse_args()

    cfg = {}
    if args.client:
        allcfg = json.load(open(CONFIG_PATH))
        if args.client not in allcfg["clients"]:
            raise SystemExit(f"Klient '{args.client}' nie je v {CONFIG_PATH}.")
        cfg = allcfg["clients"][args.client]
    pick = lambda name, default=None: getattr(args, name) if getattr(args, name) not in (None, "") else cfg.get(name, default)
    cid = str(pick("customer_id") or "").replace("-", "")
    if not cid:
        raise SystemExit("Chýba --customer-id (alebo --client).")
    params = {
        "min_clicks": cfg.get("min_clicks", 50),
        "platinum_min": cfg.get("platinum_min", 10),
        "platinum_max": cfg.get("platinum_max", 50),
        "platinum_value_share": cfg.get("platinum_value_share", 0.5),
        "platinum_min_sales": cfg.get("platinum_min_sales", 1),
        "min_sellers": cfg.get("min_sellers", 10),
        "min_conv_month_campaign": cfg.get("min_conv_month_campaign", 30),
        # Empirical Bayes ROAS pri podmienke SILVER (od 21. 10. 2026, predvolene zapnuté; vypína --no-shrinkage
        # alebo "shrinkage": false v configu). Výstup ukáže porovnanie s druhým režimom.
        "shrinkage": False if args.no_shrinkage else bool(cfg.get("shrinkage", True)),
    }
    label_field = cfg.get("label_field", "custom_label_4")
    prefix = cfg.get("label_prefix", "BKT_")
    group_by = pick("group_by", "id")
    conv_action = pick("conv_action")
    group_attr = pick("group_attribute")
    scope_attr = pick("scope_attribute", "product_type_level1")
    scope_vals = pick("scope_values")
    scope_vals = {x.strip().lower() for x in (scope_vals.split(",") if isinstance(scope_vals, str) else scope_vals)} \
        if scope_vals else None
    excl = pick("exclude_campaign_ids") or []
    excl = {str(x).strip() for x in (excl.split(",") if isinstance(excl, str) else excl) if str(x).strip()}
    if args.print_ads_config:
        print_ads_config(cfg, pick, group_by, group_attr, scope_attr, scope_vals, conv_action, label_field, prefix, params,
                         excl, args.window or cfg.get("window_days"))
        return
    if not args.out_dir:
        ap.error("--out-dir je povinné")

    ga = ads_client(pick("login_customer_id")).get_service("GoogleAdsService")
    camp = pick("campaign_ids")
    camp_ids = [str(x).strip() for x in (camp.split(",") if isinstance(camp, str) else camp)] if camp \
        else default_campaigns(ga, cid, excl)
    camp_ids = [c for c in camp_ids if c not in excl]
    if not camp_ids:
        raise SystemExit("Žiadna produktová kampaň na analýzu.")
    camps = campaigns_info(ga, cid, camp_ids)

    end = args.end or (dt.date.today() - dt.timedelta(days=1)).isoformat()
    end_d = dt.date.fromisoformat(end)
    day = lambda n: (end_d - dt.timedelta(days=n - 1)).isoformat()
    bt_days = max(args.window or 90, 90)
    pull_days = max(180, bt_days + max(BACKTEST_OFFSETS), args.window or 0)
    rows, perf_titles, perf_attr = pull_perf(ga, cid, camp_ids, day(pull_days), end, conv_action,
                                             scope_attr if scope_vals else None)
    catalog = pull_catalog(ga, cid)
    titles = {k: v["title"] for k, v in catalog.items()}
    for k, t in perf_titles.items():
        titles.setdefault(k, t)
    in_scope = {k for k, v in catalog.items() if not scope_vals or (v["attrs"][scope_attr] or "").lower() in scope_vals}
    if not in_scope:
        raise SystemExit(f"Katalóg v scope je prázdny ({scope_attr} = {sorted(scope_vals)}).")
    # Scope platí pre všetky výpočty, nie len pre export labelov. O produkte rozhoduje katalóg; ten, ktorý
    # v ňom už nie je (predaný kus), sa zaradí podľa atribútu z výkonu, inak by z histórie vypadol.
    scope_info = None
    if scope_vals:
        gone = {i for i, v in perf_attr.items() if i not in catalog and (v or "").lower() in scope_vals}
        cost30 = lambda rs: sum(x[2] for (_, d), x in rs.items() if d >= day(30))
        all_items, all_cost30 = {i for i, _ in rows}, cost30(rows)
        rows = {k: x for k, x in rows.items() if k[0] in in_scope or k[0] in gone}
        kept = {i for i, _ in rows}
        scope_info = {"attribute": scope_attr, "values": sorted(scope_vals),
                      "items_with_performance": len(kept), "of_them_not_in_catalog": len(kept & gone),
                      "items_excluded": len(all_items - kept),
                      "cost_share_30d": cost30(rows) / all_cost30 if all_cost30 else 0.0}
    key_fn = make_key_fn(group_by, titles, catalog, pick("model_cut_regex"), group_attr)
    id_fn = make_key_fn("id", titles, catalog)
    model_fn = make_key_fn("model", titles, catalog, pick("model_cut_regex"))
    entities = {key_fn(k) for k in in_scope}

    # ---- adaptívne okno
    window = args.window
    if not window:
        for w in WINDOWS:
            a = aggregate(rows, key_fn, day(w), end)
            if sum(1 for x in a.values() if x[2] > 0) >= min_sellers(a, params):
                window = w
                break
    verdicts = []
    if not window:
        window = 180
        verdicts.append("NEDELIŤ: ani za 180 dní nie je dosť predávajúcich entít.")
    main_agg = aggregate(rows, key_fn, day(window), end)
    buckets, thr = classify(main_agg, entities, params)

    # ---- kontrola 7 dní vs. hlavné okno
    agg7 = aggregate(rows, key_fn, day(7), end)
    b7, _ = classify(agg7, set(), params)
    compared = [k for k in agg7 if agg7[k][0] > 0]
    unstable = [k for k in compared if b7[k] != buckets.get(k)]

    # ---- spätný test: buckety z 1. polovice → výkon v 2. polovici, posuvne na 4 oknách.
    # Jedno rozdelenie nestačí: pri malom počte predajov na produkt výsledok kolíše podľa toho, kde sa okno rozdelí
    #.
    half = bt_days // 2
    splits = backtest(rows, key_fn, params, bt_days, end_d)
    valid = [s for s in splits if s["buckets"]]
    edge_notes, plat_edge, plat_edge_min = edge_verdicts(splits)
    silver_holds = bool(valid) and sum(s["silver_holds"] for s in valid) >= len(valid) - 1
    rhos = [s["spearman_roas"] for s in splits if s["spearman_roas"] is not None]
    rho = statistics.median(rhos) if rhos else None

    # ---- životnosť: koľko nákladov 2. polovice ide na entity s históriou z 1. polovice (ID vs. model)
    def coverage(fn):
        a1 = aggregate(rows, fn, day(bt_days), day(half + 1))
        a2 = aggregate(rows, fn, (end_d - dt.timedelta(days=half - 1)).isoformat(), end)
        tot = sum(x[1] for x in a2.values())
        return sum(a2[k][1] for k in a2 if a1.get(k, [0])[0] >= 20) / tot if tot else None
    cov = {"id": coverage(id_fn), "model": coverage(model_fn)}
    if group_by == "attribute":
        cov[group_attr] = coverage(key_fn)
    weeks = defaultdict(set)
    for (item, d), x in rows.items():
        if d >= day(bt_days):
            weeks[item].add(dt.date.fromisoformat(d).isocalendar()[:2])
    life_weeks = statistics.median([len(v) for v in weeks.values()]) if weeks else 0

    # ---- konverzie po týždňoch (zlom v meraní)
    weekly = defaultdict(lambda: [0.0, 0.0, 0.0])
    for (item, d), x in rows.items():
        if d >= day(bt_days):
            w = dt.date.fromisoformat(d)
            w = (w - dt.timedelta(days=w.weekday())).isoformat()
            weekly[w][0] += x[2]
            weekly[w][1] += x[3]
            weekly[w][2] += x[4]

    # ---- životaschopnosť a finálne buckety
    sums = bucket_sums(main_agg, buckets)
    per_month = lambda conv: conv / window * 30.4
    total_conv_m = per_month(sum(x[2] for x in main_agg.values()))
    final_map = {"PLATINUM": "PLATINUM", "GOLD": "GOLD", "SILVER": "GOLD", "BRONZE": "GOLD"}
    notes = []
    if per_month(sums["SILVER"][3]) >= params["min_conv_month_campaign"] and silver_holds:
        final_map["SILVER"] = "SILVER"
    else:
        notes.append("SILVER zlúčený do GOLD (" + ("pod prahom konverzií" if per_month(sums["SILVER"][3])
                     < params["min_conv_month_campaign"] else "spätný test: SILVER nedrží") + ").")
    if cfg.get("keep_bronze"):
        final_map["BRONZE"] = "BRONZE"
    else:
        notes.append("BRONZE zlúčený do GOLD (bez konverzií nemá tROAS z čoho učiť; najnižší strom berie všetko ostatné).")
    if total_conv_m < 2 * params["min_conv_month_campaign"]:
        verdicts.append(f"NEDELIŤ: {total_conv_m:.0f} konverzií/mes. nestačí na 2 kampane po "
                        f"{params['min_conv_month_campaign']}+.")
    # Bez aspoň dvoch merateľných pomerov nie je čo porovnať; mlčanie by vyzeralo ako kladný verdikt.
    verdicts += [v for v in edge_notes if v.startswith("NEROZHODNUTEĽNÉ")]
    if weekly:
        med_cost = statistics.median(x[0] for x in weekly.values())
        dead = [k for k, x in weekly.items() if x[0] > 0.5 * med_cost and x[1] == 0]
        if dead:
            notes.append(f"Týždne s útratou a 0 konverziami ({', '.join(sorted(dead)[:6])}"
                         + ("…" if len(dead) > 6 else "") + ") – pravdepodobne zlom v meraní, nie výkon.")
    verdicts += [v.replace("× zvyšku", "× ROAS zvyšku") for v in edge_notes if v.startswith("NEDELIŤ")]
    # PLATINUM pod 50 konverziami: stratégiu bez cieľa a poznámku dá bucket_target (MIN_CONV_TROAS) nižšie.
    if group_by == "id" and cov["id"] is not None and cov["id"] < 0.7:
        notes.append(f"ID žijú krátko (história pokrýva len {cov['id']:.0%} nákladov ďalšieho obdobia, model "
                     + (f"{cov['model']:.0%}" if cov["model"] is not None else "–")
                     + ") → zvážiť group_by model (varianty, kus po kuse) alebo attribute (kategória, značka).")

    # ---- rozpočet a ciele
    costs30 = campaign_cost(ga, cid, camp_ids, day(30), end)
    # Pool pri scope: útrata kampaní krát podiel produktov v scope na nákladoch produktov (útrata PMax mimo
    # produktov sa tak rozdelí pomerne).
    pool = sum(costs30.values()) / 30 * (scope_info["cost_share_30d"] if scope_info else 1.0)
    # Cieľ obchodu: zadaný > dnešný tROAS kampaní (vážený nákladmi) > break-even z marže.
    # Break-even (100 / marža) je spodná hranica, nie odporúčaný cieľ – násobky bucketov aplikované na break-even
    # by pri účte s vysokým dnešným tROAS cieľ zrútili.
    margin = args.margin or cfg.get("margin")
    # Hodnoty konverzií s DPH posúvajú bod zvratu: 1,23 ÷ 60 % = 205 %, nie 167 %.
    vat = args.value_vat or cfg.get("value_vat") or account_vat(args.client) or 1.0
    from change_impact import returns_share             # rovnaký priečinok
    back = returns_share(account_field(args.client, "returns"))      # reklama je zaplatená aj za vrátené objednávky
    vat, vat_text = vat / (1 - back), ("s DPH" if not back else f"s DPH a vratkami {back * 100:.0f} %")
    break_even = break_even_roas(margin, vat)
    cur = [(c["target_roas"], costs30.get(k, 0.0)) for k, c in camps.items() if c["target_roas"]]
    spent = sum(w for _, w in cur)
    current_target = (sum(t * w for t, w in cur) / spent if spent
                      else sum(t for t, _ in cur) / len(cur) if cur else None)   # bez útraty prostý priemer
    store_target = args.target_roas or cfg.get("target_roas") or current_target or break_even
    if break_even and store_target and min(TROAS_MULT.values()) * store_target < break_even:
        notes.append(f"Niektorý tROAS by bol pod break-even {break_even:.2f} (marža {margin} %"
                     + (f", hodnoty {vat_text} ÷ {vat:.2f}" if vat != 1.0 else "") + ") – zdvihnúť cieľ obchodu.")
    fsums = defaultdict(lambda: [0, 0, 0.0, 0.0, 0.0])
    for b, x in sums.items():
        if b in final_map:
            f = fsums[final_map[b]]
            for i in range(5):
                f[i] += x[i]
    tot_cost = sum(f[2] for f in fsums.values()) or 1
    w = {b: f[2] / tot_cost * BUDGET_TILT[b] for b, f in fsums.items()}
    wsum = sum(w.values()) or 1
    plan = {b: {"entit": f[0], "cost_share": f[2] / tot_cost, "roas": roas(f), "conv_month": per_month(f[3]),
                "budget_day": pool * w[b] / wsum,
                **bucket_target(b, roas(f), per_month(f[3]), store_target, margin, vat)} for b, f in fsums.items()}
    low = [b for b, x in plan.items() if x["strategy"] == "MAX_VALUE" and x["troas_later"]]
    if low:
        notes.append(f"{', '.join(low)}: pod {MIN_CONV_TROAS} konverziami mesačne, štart na Max. hodnote konverzií bez "
                     f"cieľa; cieľ až po prahu (brána B4 plánu rozbehu).")

    # ---- Empirical Bayes: porovnanie so zapnutým / vypnutým stiahnutím ROAS (mení len podmienku SILVER)
    other = dict(params, shrinkage=not params["shrinkage"])
    ob, othr = classify(main_agg, entities, other)
    ovalid = [s for s in backtest(rows, key_fn, other, bt_days, end_d) if s["buckets"]]
    osilver_holds = bool(ovalid) and sum(s["silver_holds"] for s in ovalid) >= len(ovalid) - 1
    osums = bucket_sums(main_agg, ob)
    ofinal = {"PLATINUM": "PLATINUM", "GOLD": "GOLD", "SILVER": "GOLD", "BRONZE": "GOLD"}
    if per_month(osums["SILVER"][3]) >= params["min_conv_month_campaign"] and osilver_holds:
        ofinal["SILVER"] = "SILVER"
    if cfg.get("keep_bronze"):
        ofinal["BRONZE"] = "BRONZE"
    eb_info = (thr if params["shrinkage"] else othr).get("shrinkage") or {}
    to_silver = [k for k in main_agg if ob.get(k) == "SILVER" and buckets.get(k) != "SILVER"]
    from_silver = [k for k in main_agg if buckets.get(k) == "SILVER" and ob.get(k) != "SILVER"]
    shrink_cmp = {
        "active": params["shrinkage"], "prior": eb_info,
        "silver_now": sum(1 for b in buckets.values() if b == "SILVER"),
        "silver_other": sum(1 for b in ob.values() if b == "SILVER"),
        "to_silver": to_silver, "from_silver": from_silver, "silver_holds_other": osilver_holds,
        "label_changes": sum(1 for k in in_scope if final_map[buckets.get(key_fn(k), "BRONZE")]
                             != ofinal[ob.get(key_fn(k), "BRONZE")]),
    }

    # ---- alternatíva podľa marže (len s maržou po produktoch alebo kategóriách; marža účtu je len fallback)
    margin_alt = None
    margins_path = args.margins or cfg.get("margins_file")
    if margins_path:
        path = margins_path if os.path.isabs(margins_path) else os.path.join(ROOT, margins_path)
        if not os.path.exists(path):
            margin_alt = {"skipped": f"súbor marží {margins_path} neexistuje"}
        else:
            by_cat, by_id = read_margins(path)
            im = item_margins(catalog, by_cat, by_id, cfg.get("margin_categories"), margin)
            margin_alt = margin_alternative(rows, im, margin, vat, key_fn, entities, params, day(window), end, bt_days,
                                            end_d, buckets, main_agg, cfg.get("keep_bronze"), store_target, per_month,
                                            pool)
            margin_alt["file"] = margins_path

    # ---- labely
    labels = {k: prefix + final_map[buckets.get(key_fn(k), "BRONZE")] for k in in_scope}
    moved = None
    if args.previous:
        prev = {r["id"].lower(): r[label_field] for r in csv.DictReader(open(args.previous))}
        moved = sum(1 for k, v in labels.items() if k in prev and prev[k] != v)

    # ---- výstupy
    os.makedirs(args.out_dir, exist_ok=True)
    tag = f"{args.client or cid}_{end}"
    csv_path = os.path.join(args.out_dir, f"product-bucketing_{tag}_labels.csv")
    with open(csv_path, "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["id", label_field, "entita", "sklad", "title"])
        for k in sorted(labels, key=lambda k: (labels[k], key_fn(k))):
            # shopping_product má ID v pôvodnej veľkosti písmen (ako MC), výkonové reporty ich zmenšujú
            wr.writerow([catalog[k]["id"], labels[k], key_fn(k), "IN_STOCK" if catalog[k]["in_stock"] else "OUT",
                         titles.get(k, "")])
    if margin_alt and not margin_alt.get("skipped"):
        alt_path = os.path.join(args.out_dir, f"product-bucketing_{tag}_labels_marza.csv")
        alt_labels = {k: prefix + margin_alt["final_map"][margin_alt["buckets"].get(key_fn(k), "BRONZE")] for k in in_scope}
        with open(alt_path, "w", newline="") as f:
            wr = csv.writer(f)
            wr.writerow(["id", label_field, "entita", "sklad", "title"])
            for k in sorted(alt_labels, key=lambda k: (alt_labels[k], key_fn(k))):
                wr.writerow([catalog[k]["id"], alt_labels[k], key_fn(k), "IN_STOCK" if catalog[k]["in_stock"] else "OUT",
                             titles.get(k, "")])
        margin_alt["csv"] = alt_path
        margin_alt["labels_count"] = Counter(alt_labels.values())
    stock_by_entity = Counter(key_fn(i) for i in in_scope if catalog[i]["in_stock"])
    ent_rows = []
    for k in sorted(main_agg, key=lambda k: -main_agg[k][3]):
        x = main_agg[k]
        ent_rows.append({"entita": k, "bucket": buckets.get(k), "label": prefix + final_map[buckets.get(k, "BRONZE")],
                         "clicks": x[0], "cost": round(x[1], 2), "conv": round(x[2], 2), "value": round(x[3], 2),
                         "roas": round(x[3] / x[1], 2) if x[1] else None, "bucket_7d": b7.get(k),
                         "skladom": stock_by_entity.get(k, 0)})
    result = {
        "date": dt.date.today().isoformat(), "customer_id": cid, "campaigns": camps, "conv_action": conv_action,
        "group_by": group_by, "window_days": window, "window": [day(window), end], "params": params,
        "scope": scope_info,
        "thresholds": thr, "verdicts": verdicts, "notes": notes,
        "buckets_raw": {b: dict(zip(["entit", "clicks", "cost", "conv", "value"], v)) for b, v in sums.items()},
        "plan": plan, "budget_pool_day": pool, "store_target_roas": store_target,
        "current_target_roas": current_target, "break_even_roas": break_even, "value_vat": vat,
        "stability_7d": {"compared": len(compared), "unstable": len(unstable), "examples": unstable[:15]},
        "backtest": {"days": bt_days, "offsets": BACKTEST_OFFSETS, "splits": splits,
                     "platinum_edge_median": plat_edge, "platinum_edge_min": plat_edge_min,
                     "silver_holds": silver_holds, "spearman_roas_median": rho},
        "lifespan": {"median_weeks_with_impr_id": life_weeks, "cost_coverage_by_history": cov},
        "weekly": {k: weekly[k] for k in sorted(weekly)},
        "catalog": {"in_scope": len(in_scope), "in_stock": sum(1 for k in in_scope if catalog[k]["in_stock"]),
                    "feeds": Counter(f for k in in_scope for f in catalog[k]["feeds"]),
                    "label_field_used": Counter(catalog[k]["labels"][int(label_field[-1])] for k in in_scope).most_common(5)},
        "labels_count": Counter(labels.values()), "moved_vs_previous": moved,
        "entities": ent_rows, "csv": csv_path,
        "margin_alternative": ({k: v for k, v in margin_alt.items() if k != "buckets"} if margin_alt else None),
        "shrinkage_comparison": shrink_cmp,
    }
    json_path = os.path.join(args.out_dir, f"product-bucketing_{tag}.json")
    json.dump(result, open(json_path, "w"), ensure_ascii=False, indent=1, default=list)

    # ---- súhrn
    eur = lambda v: f"{v:,.0f}".replace(",", " ")
    print(f"PRODUCT BUCKETING – {args.client or cid} | kampane: " + ", ".join(f"{c['name']} ({k})" for k, c in camps.items()))
    print(f"Zoskupenie: {group_by} | konverzie: {conv_action or 'metrics.conversions (primárne)'} | "
          f"okno {window} d ({day(window)} – {end})")
    print(f"Katalóg v scope: {result['catalog']['in_scope']} (skladom {result['catalog']['in_stock']}), feedy: "
          + ", ".join(f"{k} {v}" for k, v in result["catalog"]["feeds"].items())
          + f" | {label_field} dnes: {result['catalog']['label_field_used']}")
    if scope_info:
        print(f"Scope výpočtov: {scope_attr} = {', '.join(scope_info['values'])} | s výkonom "
              f"{scope_info['items_with_performance']} položiek (z toho {scope_info['of_them_not_in_catalog']} už mimo "
              f"katalógu), vynechaných mimo scope {scope_info['items_excluded']} | scope tvorí "
              f"{scope_info['cost_share_30d']:.0%} nákladov produktov za 30 d")
    q1_text = (f"{thr['roas_q1']:.2f}" + (" (so stiahnutím)" if params["shrinkage"] else "")
               if thr["roas_q1"] is not None else "– (rozdiely v rámci náhody, SILVER len pri 0 konverziách)")
    print(f"Prahy: medián cost {thr['median_cost']:.2f}, Q1 ROAS {q1_text}, PLATINUM berie "
          f"{thr['platinum_value_share']:.0%} hodnoty")
    print("\nBUCKETY (hlavné okno):  entít  klikov    cost   konv/mes  ROAS")
    for b in ORDER:
        x = sums[b]
        print(f"  {b:9} {x[0]:6} {x[1]:7} {eur(x[2]):>7} {per_month(x[3]):9.1f} {roas(x):5.2f}")
    print(f"\nSTABILITA 7 d vs. okno: {len(unstable)} z {len(compared)} entít mení bucket (rozhoduje dlhšie okno)")
    print(f"\nSPÄTNÝ TEST (okno {bt_days} d, buckety z 1. polovice → ROAS v 2. polovici, posuvne):")
    print("  koniec 2. pol.  PLATINUM   GOLD  SILVER  NOVÉ | PLAT/zvyšok  SILVER drží  Spearman")
    for s in splits:
        if not s["buckets"]:
            print(f"  {s['h2'][1]}     – {s['skipped']}")
            continue
        r_ = lambda b: s["buckets"][b]["value"] / s["buckets"][b]["cost"] if s["buckets"][b]["cost"] else 0
        print(f"  {s['h2'][1]}     {r_('PLATINUM'):6.2f} {r_('GOLD'):6.2f} {r_('SILVER'):7.2f} {r_('NOVÉ'):5.2f} | "
              + (f"{s['platinum_edge']:10.2f}×" if s["platinum_edge"] else "          –")
              + f"  {'áno' if s['silver_holds'] else 'nie':>11}  "
              + (f"{s['spearman_roas']:+.2f}" if s["spearman_roas"] is not None else "–"))
    print(f"  → PLATINUM/zvyšok medián {plat_edge:.2f}×, minimum {plat_edge_min:.2f}×" if plat_edge else "  → –",
          f"| SILVER drží: {'áno' if silver_holds else 'nie'} | Spearman medián: "
          + (f"{rho:+.2f}" if rho is not None else "málo dát"))
    print(f"\nŽIVOTNOSŤ: medián týždňov s impresiami na ID {life_weeks}, náklady 2. polovice s históriou: "
          + ", ".join(f"{k} {v:.0%}" for k, v in cov.items() if v is not None))
    print("\nTÝŽDNE (cost / konv / hodnota) – hľadaj zlom v meraní:")
    for k in sorted(weekly)[-14:]:
        x = weekly[k]
        print(f"  {k}  {eur(x[0]):>6}  {x[1]:6.1f}  {eur(x[2]):>8}")
    print(f"\nPLÁN (pool {eur(pool)}/deň zo skutočnej útraty 30 d, cieľ obchodu "
          + (f"{store_target:.2f}" if store_target else "nezadaný")
          + (f", dnešný tROAS {current_target:.2f}" if current_target else "")
          + (f", break-even {break_even:.2f}" + (f" pri hodnotách {vat_text} ÷ {vat:.2f}" if vat != 1.0 else "")
             if break_even else "") + "):")
    for b, x in plan.items():
        print(f"  {b:9} entít {x['entit']:5}  podiel cost {x['cost_share']:5.0%}  konv/mes {x['conv_month']:6.1f}  "
              f"ROAS {x['roas']:.2f}  rozpočet {x['budget_day']:7.1f}/deň  {target_text(x)}")
    print("\nVERDIKT: " + (" | ".join(verdicts) if verdicts else "rozdelenie má dátovú oporu."))
    for n in notes:
        print("  • " + n)
    if moved is not None:
        print(f"Presuny voči minulému cyklu: {moved}")
    print_shrinkage(shrink_cmp, main_agg, account_currency(ga, cid))
    if margin_alt:
        print_margin_alternative(margin_alt, vat)
    print(f"\nLabely: {dict(result['labels_count'])} → {csv_path}\nJSON: {json_path}")
    if margin_alt and margin_alt.get("csv"):
        print(f"Labely podľa marže: {dict(margin_alt['labels_count'])} → {margin_alt['csv']}")


if __name__ == "__main__":
    main()

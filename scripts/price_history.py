#!/usr/bin/env python3
"""
História cien produktov (naša cena a benchmark trhu)
====================================================

ÚČEL
    Google históriu cien nedrží: shopping_product v Google Ads vracia len dnešnú cenu produktu
    a price_competitiveness_product_view v Merchant API len dnešný benchmark (priemernú cenu, za ktorú produkt
    predávajú iní). Keď ROAS klesne, spätne sa potom nedá povedať, či sme zdraželi, alebo zlacnel trh. Skript preto
    každý deň uloží zmeny oboch cien do operations/ceny/<klient>.csv. Súbory sú verzované ako archív zmien:
    čo dnes neuložíme, neskôr nezistíme.

    Nálezy v dennej kontrole nerobí (používateľ 31. 10. 2026: denné upozornenia na ceny netreba, chýbala história).
    Históriu číta `report` (čo sa s cenami dialo v období) a performance_drivers.py (odsek Ceny pri rozklade ROAS).

    Benchmark má len produkt s GTIN, ktorý predávajú aj iní (pri vlastnej výrobe alebo úzkom sortimente to býva len
    zlomok katalógu). Report preto uvádza, akú časť nákladov benchmark pokrýva.

POUŽITIE
    python3 scripts/price_history.py snapshot [--client svetloshop] [--quiet]     # denne cez launchd
    python3 scripts/price_history.py report --client svetloshop [--days 30]
    python3 scripts/price_history.py report --client svetloshop --from 2026-11-20 --to 2026-12-05

ZÁZNAM (operations/ceny/<klient>.csv)
    datum, mc, feed_label, item_id, zdroj (nasa / trh), pred, po, mena, nazov
    Prvé videnie produktu je východisko (pred prázdne). Ďalej len zmeny: našej ceny každá, benchmarku od
    BENCHMARK_MIN_PCT. Produkt, ktorý z feedu zmizne, dostane prázdne po. Zmiznutý benchmark sa nezapisuje (Google ho
    niektoré dni nespočíta a vrátil by sa ako falošná zmena). Keď benchmark z MC dnes chýba pri väčšine produktov,
    ktoré ho v histórii majú, snapshot to vypíše aj s --quiet (diera v dátach je vidieť v launchd.log).

REPORT
    Naša cena: stav v prvý a posledný deň obdobia. Trh: medián benchmarku za 7 dní na začiatku a na konci obdobia
    (pri kratšom období polovica dĺžky), lebo benchmark Googlu denne kmitá okolo stabilnej úrovne (kalibrácia 21. 11.
    2026: deň od mediánu produktu typicky 1–2 %, p90 5–13 %). Produkt sa na trhu zmenil až pri posune mediánu
    od MARKET_CHANGE_PCT, hladina trhu do ±MARKET_LEVEL_PCT je v pásme šumu. Dni bez benchmarku (diera) majú
    poslednú známu hodnotu.

NASTAVENIE
    Účty z operations/daily-check-config.json, ktoré majú produkty v shopping_product (prístup do MC netreba).
    Benchmark cez service account Merchant API (scripts/merchant_api.py); bez prístupu k MC sa ukladá len naša cena.
    Účet s poľom `merchant_id` ukladá a hodnotí len ceny z tohto Merchant Center: účet Google Ads vidí aj produkty
    ďalších prepojených MC (iný trh toho istého klienta), ktoré neinzeruje. Účet, ktorý inzeruje z viacerých MC, ich vymenuje v poli
    `price_merchant_ids` (zoznam; `merchant_id` ostáva jedno číslo, čítajú ho aj iné skripty).
    Skript LEN ČÍTA účty, zapisuje iba do operations/ceny/.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import json
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "operations" / "daily-check-config.json"
OUT_DIR = ROOT / "operations" / "ceny"
FIELDS = ["datum", "mc", "feed_label", "item_id", "zdroj", "pred", "po", "mena", "nazov"]
OURS, MARKET = "nasa", "trh"
BENCHMARK_MIN_PCT = 1.0    # záznam: menší pohyb sa neukladá (surový rad pre medián, kalibrácia 21. 11. 2026)
MARKET_WINDOW_DAYS = 7     # report: medián benchmarku za toľko dní na začiatku a na konci obdobia
MARKET_CHANGE_PCT = 5.0    # report: posun mediánu produktu od tohto % je zmena trhu (~p90 denného šumu benchmarku)
MARKET_LEVEL_PCT = 3.0     # report: hladina trhu do ± tohto % je v pásme šumu (deň oproti dňu aj vyše 4 %)
GAP_SHARE = 0.5            # snapshot: benchmark pod touto časťou produktov z histórie = diera, vypíše sa
TOP_PRODUCTS = 10


def key_of(mc, feed_label: str, item_id: str) -> tuple[str, str, str]:
    return str(mc), feed_label, item_id.lower()


def num(text: str) -> float | None:
    return float(text) if text not in ("", None) else None


# ------------------------------------------------------------------------------------------------- história
def load_rows(path: Path) -> list[dict]:
    try:
        with open(path, encoding="utf-8") as fh:
            return list(csv.DictReader(fh))
    except FileNotFoundError:
        return []


def last_values(rows: list[dict]) -> dict[tuple, float | None]:
    """Posledná známa hodnota pre (mc, feed_label, item_id, zdroj); None = produkt zmizol."""
    out = {}
    for r in sorted(rows, key=lambda r: r["datum"]):   # sorted je stabilné: v rámci dňa ostáva poradie zápisu
        out[key_of(r["mc"], r["feed_label"], r["item_id"]) + (r["zdroj"],)] = num(r["po"])
    return out


def diff(last: dict, own: dict, market: dict, today: str) -> list[dict]:
    """Nové riadky histórie. own, market: {kľúč: {"item_id", "price", "currency", "title"}}."""
    rows = []

    def row(k, source, before, after, info):
        rows.append({"datum": today, "mc": k[0], "feed_label": k[1], "item_id": info.get("item_id", k[2]),
                     "zdroj": source, "pred": "" if before is None else f"{before:.2f}",
                     "po": "" if after is None else f"{after:.2f}", "mena": info.get("currency", ""),
                     "nazov": info.get("title", "")[:80]})

    for k, info in sorted(own.items()):
        old = last.get(k + (OURS,), "nové")
        if old == "nové" or old is None or abs(old - info["price"]) >= 0.005:
            row(k, OURS, None if old == "nové" else old, info["price"], info)
    for k_src, old in sorted(last.items()):
        k, source = k_src[:3], k_src[3]
        if source == OURS and old is not None and k not in own:
            row(k, OURS, old, None, {"item_id": k[2]})
    for k, info in sorted(market.items()):
        old = last.get(k + (MARKET,))
        if old is None or abs(info["price"] / old - 1) * 100 >= BENCHMARK_MIN_PCT:
            row(k, MARKET, old, info["price"], info)
    return rows


def own_merchants(account: dict) -> set[str]:
    """Merchant Center účtu z konfigurácie: `price_merchant_ids`, inak `merchant_id`; prázdna množina = bez obmedzenia."""
    many = account.get("price_merchant_ids") or [account.get("merchant_id")]
    return {str(v) for v in many if v}


def only_own(rows: list[dict], account: dict) -> list[dict]:
    """Riadky histórie z Merchant Center účtu. Keď z neho žiadny nie je (zmenené alebo zle zapísané ID), všetky."""
    mcs = own_merchants(account)
    return [r for r in rows if r["mc"] in mcs] or rows if mcs else rows


def state_at(rows: list[dict], day: str) -> dict[tuple, float | None]:
    """Hodnoty platné v deň `day` (posledný záznam s dátumom ≤ day)."""
    return last_values([r for r in rows if r["datum"] <= day])


def window_days(start: str, end: str) -> int:
    """Dĺžka okna mediánu benchmarku: MARKET_WINDOW_DAYS, pri kratšom období polovica (aspoň 1 deň)."""
    n = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
    return max(1, min(MARKET_WINDOW_DAYS, n // 2))


def market_window(rows: list[dict], first: str, last: str) -> dict[tuple, float]:
    """Medián benchmarku za dni first..last: {(mc, feed_label, item_id): medián}. Deň bez záznamu má poslednú
    známu hodnotu (pod BENCHMARK_MIN_PCT sa pohyb neukladá); dni pred prvým videním produktu sa nerátajú."""
    series: dict[tuple, list[tuple[str, float]]] = defaultdict(list)
    for r in sorted((r for r in rows if r["zdroj"] == MARKET), key=lambda r: r["datum"]):
        v = num(r["po"])
        if v is not None:
            series[key_of(r["mc"], r["feed_label"], r["item_id"])].append((r["datum"], v))
    d0, d1 = date.fromisoformat(first), date.fromisoformat(last)
    days = [(d0 + timedelta(i)).isoformat() for i in range((d1 - d0).days + 1)]
    out = {}
    for k, points in series.items():
        vals, i, cur = [], 0, None
        for d in days:
            while i < len(points) and points[i][0] <= d:
                cur = points[i][1]
                i += 1
            if cur is not None:
                vals.append(cur)
        if vals:
            out[k] = median(vals)
    return out


def summarize(rows: list[dict], start: str, end: str, weights: dict[tuple, float]) -> dict:
    """Čo sa s cenami dialo od `start` do `end`. weights: {(mc, item_id_lower): náklady} na váženie.

    Naša cena: stav v deň start a end. Trh: medián okna window_days() na začiatku a na konci (benchmark denne kmitá).
    Vracia {"from": skutočný začiatok (najskôr prvý deň histórie), "first": prvý deň histórie, zdroj: {...},
    "position": (pred, po) naša cena ÷ benchmark vážene nákladmi, "top": [...], "market_window": dni okna}.
    """
    first = min((r["datum"] for r in rows), default=None)
    if first is None:
        return {"first": None}
    start = max(start, first)
    before, after = state_at(rows, start), state_at(rows, end)
    win = window_days(start, end)
    windows = ((before, start, (date.fromisoformat(start) + timedelta(win - 1)).isoformat()),
               (after, (date.fromisoformat(end) - timedelta(win - 1)).isoformat(), end))
    for st, a, b in windows:                       # trh: bodový stav nahradí medián okna
        for k in [k for k in st if k[3] == MARKET]:
            del st[k]
        st.update({k + (MARKET,): v for k, v in market_window(rows, a, b).items()})
    changes_in = defaultdict(int)
    for r in rows:
        if start < r["datum"] <= end and r["pred"] != "":
            changes_in[key_of(r["mc"], r["feed_label"], r["item_id"]) + (r["zdroj"],)] += 1
    titles = {key_of(r["mc"], r["feed_label"], r["item_id"]): r["nazov"] for r in rows if r["nazov"]}

    def w(k):
        return weights.get((k[0], k[2]), 0.0)

    def wavg(keys, value) -> float | None:
        """Priemer vážený nákladmi; bez nákladov v období nevážený."""
        total = sum(w(k) for k in keys)
        if total:
            return sum(w(k) * value(k) for k in keys) / total
        return sum(value(k) for k in keys) / len(keys) if keys else None

    def moved_src(k, source) -> bool:
        """Zmena ceny: naša každá (od 0,5 centu), trh až posun mediánu od MARKET_CHANGE_PCT."""
        b, a = before.get(k + (source,)), after.get(k + (source,))
        if source == MARKET and b and a:
            return abs(a / b - 1) * 100 >= MARKET_CHANGE_PCT
        if source == MARKET:
            return (b is None) != (a is None)
        return b != a and (b is None or a is None or abs(a - b) >= 0.005)

    out = {"from": start, "end": end, "first": first, "top": [], "market_window": win}
    for source in (OURS, MARKET):
        keys = {k[:3] for k in set(before) | set(after) if k[3] == source}
        both = [k for k in keys if before.get(k + (source,)) and after.get(k + (source,))]
        changed = [k for k in both if moved_src(k, source)]
        total_w = sum(w(k) for k in both)
        level = wavg(both, lambda k, s=source: after[k + (s,)] / before[k + (s,)] - 1)
        out[source] = {
            "products": len(both), "changed": len(changed),
            "up": sum(1 for k in changed if after[k + (source,)] > before[k + (source,)]),
            "cost_share_changed": sum(w(k) for k in changed) / total_w if total_w else None,
            "level": level, "cost": total_w,
            # dočasná zmena len pri našej cene; benchmark kmitá denne, počet jeho zmien nič nehovorí
            "temporary": sum(1 for k in both if k not in changed and changes_in.get(k + (source,), 0) >= 2)
            if source == OURS else 0,
        }
    all_w = sum(w(k[:3]) for k in after if k[3] == OURS and after[k])
    out[MARKET]["coverage"] = out[MARKET]["cost"] / all_w if all_w else None

    full = [k for k in {k[:3] for k in after}
            if all(st.get(k + (src,)) for st in (before, after) for src in (OURS, MARKET))]
    if full:
        out["position"] = tuple(wavg(full, lambda k, st=st: st[k + (OURS,)] / st[k + (MARKET,)] - 1)
                                for st in (before, after))
    moved = [k for k in {k[:3] for k in set(before) | set(after)} if any(moved_src(k, s) for s in (OURS, MARKET))]
    for k in sorted(moved, key=lambda k: -w(k))[:TOP_PRODUCTS]:
        out["top"].append({"title": titles.get(k, k[2]), "item_id": k[2], "cost": w(k),
                           **{f"{s}_{when}": st.get(k + (s,)) for s in (OURS, MARKET)
                              for when, st in (("pred", before), ("po", after))}})
    return out


def pct(x: float | None) -> str:
    return "—" if x is None else f"{x * 100:+.1f} %".replace(".", ",")


def share(x: float | None) -> str:
    return "—" if x is None else f"{x * 100:.0f} %"


def summary_lines(s: dict) -> list[str]:
    """Krátky výklad (do performance_drivers.py aj na začiatok reportu)."""
    if not s.get("first"):
        return ["História cien pre klienta zatiaľ nie je (operations/ceny/)."]
    if s["first"] >= s["end"]:
        return [f"História cien začína {s['first']}, obdobie do {s['end']} ešte nepokrýva."]
    o, m = s[OURS], s[MARKET]
    lines = [f"Naša cena: zmenilo sa {o['changed']} z {o['products']} produktov ({share(o['cost_share_changed'])} "
             f"nákladov, {o['up']} hore), cenová hladina vážená nákladmi {pct(o['level'])}"
             + (f"; dočasná zmena (akcia, na konci späť): {o['temporary']}" if o["temporary"] else "") + "."]
    if m["products"]:
        noise = m["level"] is not None and abs(m["level"]) * 100 < MARKET_LEVEL_PCT
        lines.append(f"Trh (benchmark Merchant Center, medián {s['market_window']} dní na začiatku a na konci, "
                     f"{share(m['coverage'])} nákladov): posun od {MARKET_CHANGE_PCT:.0f} % pri {m['changed']} "
                     f"z {m['products']} produktov, hladina {pct(m['level'])}"
                     + (f" – v pásme denného šumu benchmarku (do ±{MARKET_LEVEL_PCT:.0f} %), nie zmena trhu"
                        if noise else "") + ".")
    else:
        lines.append("Trh: benchmark v období nemáme (chýba GTIN alebo prístup do Merchant Center).")
    if s.get("position"):
        b, a = s["position"]
        lines.append(f"Naša cena oproti trhu (produkty s benchmarkom): {pct(b)} → {pct(a)}.")
    if s["from"] != s.get("requested_from", s["from"]):
        lines.append(f"História cien začína {s['first']}, porovnanie je od toho dňa.")
    return lines


# ---------------------------------------------------------------------------------------------- API čítanie
def load_accounts(client: str | None = None) -> list[dict]:
    with open(CONFIG_PATH, encoding="utf-8") as fh:
        accounts = json.load(fh)["accounts"]
    return [a for a in accounts if client is None or a["client"] == client]


def google_ads(account: dict):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import daily_check  # klient Google Ads s login_customer_id účtu
    return daily_check.build_client(account["login_customer_id"]).get_service("GoogleAdsService")


def fetch_own(ga, customer_id: str) -> dict:
    """Dnešné ceny produktov (kanál ONLINE) zo shopping_product: {kľúč: {item_id, price, currency, title}}."""
    query = """
        SELECT shopping_product.merchant_center_id, shopping_product.feed_label, shopping_product.channel,
               shopping_product.item_id, shopping_product.title, shopping_product.price_micros,
               shopping_product.currency_code
        FROM shopping_product
    """
    out = {}
    for row in ga.search(customer_id=customer_id, query=query):
        p = row.shopping_product
        if p.channel.name != "ONLINE" or not p.price_micros:
            continue
        out[key_of(p.merchant_center_id, p.feed_label, p.item_id)] = {
            "item_id": p.item_id, "price": round(p.price_micros / 1e6, 2), "currency": p.currency_code,
            "title": p.title}
    return out


def fetch_market(session, mc) -> dict:
    """Dnešný benchmark z Merchant API: {kľúč: {item_id, price, currency, title}}. id = jazyk~feed label~offer_id."""
    import merchant_api
    rows = merchant_api.report(session, mc, "SELECT id, offer_id, title, benchmark_price, report_country_code "
                                            "FROM price_competitiveness_product_view")
    out = {}
    for r in rows:
        v = r.get("priceCompetitivenessProductView", {})
        bench = v.get("benchmarkPrice", {})
        if not bench.get("amountMicros"):
            continue
        feed_label = v["id"].split("~")[1] if v.get("id", "").count("~") >= 2 else ""
        out[key_of(mc, feed_label, v.get("offerId", ""))] = {
            "item_id": v.get("offerId", ""), "price": round(int(bench["amountMicros"]) / 1e6, 2),
            "currency": bench.get("currencyCode", ""), "title": v.get("title", "")}
    return out


def fetch_weights(ga, customer_id: str, start: str, end: str, prefix: str | None = None) -> dict[tuple, float]:
    """Náklady Shoppingu a PMax po produktoch: {(mc, item_id_lower): náklady}."""
    query = f"""
        SELECT campaign.name, segments.product_merchant_id, segments.product_item_id, metrics.cost_micros
        FROM shopping_performance_view
        WHERE segments.date BETWEEN '{start}' AND '{end}' AND metrics.cost_micros > 0
    """
    out: dict[tuple, float] = defaultdict(float)
    for row in ga.search(customer_id=customer_id, query=query):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        out[(str(row.segments.product_merchant_id), row.segments.product_item_id.lower())] += \
            row.metrics.cost_micros / 1e6
    return dict(out)


def history_path(client: str) -> Path:
    return OUT_DIR / f"{client}.csv"


def append_rows(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        if new:
            writer.writeheader()
        writer.writerows(rows)


def price_summary(client: str, ga, customer_id: str, start: date, end: date, prefix: str | None = None) -> list[str]:
    """Výklad pre performance_drivers.py: ceny na začiatku a na konci obdobia, váhy z nákladov obdobia."""
    rows = only_own(load_rows(history_path(client)), next(iter(load_accounts(client)), {}))
    if not rows:
        return []
    s = summarize(rows, start.isoformat(), end.isoformat(),
                  fetch_weights(ga, customer_id, start.isoformat(), end.isoformat(), prefix))
    s["requested_from"] = start.isoformat()
    return summary_lines(s)


# ---------------------------------------------------------------------------------------------------- príkazy
def cmd_snapshot(args) -> int:
    today = date.today().isoformat()
    try:
        import merchant_api
        session = merchant_api.session()
    except Exception as exc:  # kolega bez kľúča service accountu: ukladá sa len naša cena
        session = None
        print(f"Merchant API nedostupné ({str(exc).splitlines()[0][:100]}), ukladám len našu cenu.")
    market_cache: dict = {}
    failures = 0
    for account in load_accounts(args.client):
        try:
            own = fetch_own(google_ads(account), account["customer_id"])
        except Exception as exc:  # jeden účet nesmie zastaviť ostatné
            failures += 1
            print(f"{account['client']}: ceny sa nepodarilo načítať ({str(exc).splitlines()[0][:120]})")
            continue
        if not own:
            continue
        market, notes = {}, []
        mcs = own_merchants(account)
        if mcs:
            if mine := {k: v for k, v in own.items() if k[0] in mcs}:
                own = mine
            else:
                notes.append(f"z merchant_id {', '.join(sorted(mcs))} účet nevidí žiadny produkt, ukladám všetky; over konfiguráciu")
                mcs = set()
        for mc in sorted({k[0] for k in own}) if session else []:
            if mc not in market_cache:
                try:
                    market_cache[mc] = fetch_market(session, mc)
                except (Exception, SystemExit) as exc:   # merchant_api pri chybe HTTP končí cez SystemExit
                    market_cache[mc] = {}
                    notes.append(f"benchmark MC {mc} nedostupný ({str(exc).splitlines()[0][:80]})")
            market.update(market_cache[mc])
        path = history_path(account["client"])
        # cudzie MC aj z histórie: inak by sa jeho produkty dnes zapísali ako zmiznuté
        last = {k: v for k, v in last_values(load_rows(path)).items() if not mcs or k[0] in mcs}
        for mc in sorted({k[0] for k in own}) if session else []:
            known = sum(1 for k, v in last.items() if k[0] == mc and k[3] == MARKET and v is not None)
            got = len(market_cache.get(mc, {}))
            if known and got < GAP_SHARE * known and not any(mc in n for n in notes):
                notes.append(f"benchmark MC {mc}: {got} z {known} produktov z histórie (Google ho dnes nespočítal)")
        rows = diff(last, own, market, today)
        if rows:
            append_rows(path, rows)
        if not args.quiet or notes:
            print(f"{account['client']}: {len(own)} produktov s cenou, benchmark {len(market)}, zapísaných "
                  f"{len(rows)} riadkov" + (f" · {'; '.join(notes)}" if notes else ""))
    return 2 if failures else 0


def cmd_report(args) -> int:
    accounts = load_accounts(args.client)
    if not accounts:
        print(f"Klient '{args.client}' nie je v konfigurácii.")
        return 1
    account = accounts[0]
    rows = only_own(load_rows(history_path(account["client"])), account)
    if not rows:
        print(f"História cien pre {account['client']} zatiaľ nie je ({history_path(account['client']).relative_to(ROOT)}).")
        return 1
    end = args.to or date.today()
    start = args.from_ or end - timedelta(days=args.days)
    ga = google_ads(account)
    s = summarize(rows, start.isoformat(), end.isoformat(),
                  fetch_weights(ga, account["customer_id"], start.isoformat(), end.isoformat(),
                                account.get("campaign_prefix")))
    s["requested_from"] = start.isoformat()
    print(f"# {account['name']} — ceny produktov {s['from']} až {end.isoformat()}\n")
    print("Naša cena zo shopping_product (Google Ads), trh = benchmark Merchant Center (cena, za ktorú produkt predávajú "
          "iní). Váhy = náklady Shoppingu a PMax na produkt v období. Skript nič nemení.\n")
    for line in summary_lines(s):
        print(f"- {line}")
    if s["top"]:
        print(f"\n## Produkty so zmenou ceny (najviac {TOP_PRODUCTS} podľa nákladov)\n")
        print(f"Naša cena prvý a posledný deň; trh medián {s['market_window']} dní, zmena od {MARKET_CHANGE_PCT:.0f} %.\n")
        print("| Produkt | Náklady | Naša cena pred → po | Trh pred → po |")
        print("|---|---:|---|---|")
        fmt = lambda x: "—" if x is None else f"{x:.2f}"   # noqa: E731
        for t in s["top"]:
            title = (t["title"] or t["item_id"]).replace("|", "\\|")
            print(f"| {title} | {t['cost']:.0f} | {fmt(t['nasa_pred'])} → {fmt(t['nasa_po'])} | "
                  f"{fmt(t['trh_pred'])} → {fmt(t['trh_po'])} |")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="História cien produktov (naša cena a benchmark trhu)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("snapshot", help="uložiť dnešné zmeny cien (denne cez launchd)")
    p.add_argument("--client")
    p.add_argument("--quiet", action="store_true")
    p = sub.add_parser("report", help="čo sa s cenami dialo v období")
    p.add_argument("--client", required=True)
    p.add_argument("--days", type=int, default=30)
    p.add_argument("--from", dest="from_", type=date.fromisoformat)
    p.add_argument("--to", type=date.fromisoformat)
    args = parser.parse_args()
    return cmd_snapshot(args) if args.cmd == "snapshot" else cmd_report(args)


if __name__ == "__main__":
    sys.exit(main())

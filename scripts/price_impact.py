#!/usr/bin/env python3
"""
Čo urobili zmeny cien s predajom produktov v Shoppingu a PMax
=============================================================

ÚČEL
    História cien (`price_history.py`) hovorí, kedy produkt zlacnel alebo zdražel. Tento skript k tomu pridá, čo sa
    potom stalo s klikmi, nákupmi a hodnotou: porovná 7 dní pred zmenou a 7 dní od nej.
      1. Vyberie skutočné zmeny: od 5 %, s rovnakou cenou 7 dní pred a 7 dní po. Cena, ktorá v tom čase znova
         skočí, sa nehodnotí.
      2. Porovná ich s produktmi toho istého účtu, ktorých cena sa v tých dňoch nepohla. Bez toho by sa zmena počas
         akcie alebo zmeny rozpočtu pripísala cene.
      3. Výsledok dáva za skupinu (zlacnenia, zdraženia), lebo pri jednom produkte býva nákupov málo. Tabuľka produktov
         je len prehľad, nie verdikt.
      4. Pri známej marži (`margin` účtu) povie, o koľko viac kusov treba po zlacnení predať na rovnakú maržu.
      5. Vypíše produkty, ktorých cena v Googli skáče medzi dvomi hodnotami (bežná a akciová).

    Skript LEN ČÍTA a odporúčania nerobí.

POUŽITIE
    python3 scripts/price_impact.py --client <klient>
    python3 scripts/price_impact.py --client <klient> --from 2026-11-15 --to 2026-12-10 --window 14
    --window N    dní pred a po zmene (7 až 28, default 7)
    --min-change  najmenšia zmena ceny v % (default 5)
    --margin      marža v % z ceny bez DPH, ak nie je v konfigurácii
    --lag-days    koľko posledných dní vynechať kvôli dobiehaniu konverzií (default 3)
    --top         riadkov v tabuľkách (default 12)

AKO ČÍTAŤ
    - „Čakalo sa“ = koľko by skupina mala po zmene, keby sa vyvíjala ako produkty bez zmeny ceny.
    - „Mimo náhody“ sa píše len pri počte nákupov a až od MIN_CONV nákupov pred a po spolu. Pri pár nákupoch je „v rámci
      náhody“ bežný výsledok, nie dôkaz, že cena nič nespravila.
    - Kliky rastú po zlacnení aj preto, že Google lacnejší produkt ukazuje častejšie a vyššie. Viac klikov bez viac
      nákupov znamená vyššie náklady.
    - Začiatok akcie a jej koniec sú v rôznych skupinách (zlacnenie, zdraženie); typ je v tabuľke produktov.

OBMEDZENIA
    - Len obdobie od začiatku histórie cien v operations/ceny/ a produkty s klikmi.
    - Dostupnosť skript nepozná. Produkt bez klikov v jednom z okien preto vynechá (aj medzi porovnávacími); tovar,
      ktorý sa vypredal uprostred okna, stále vyzerá ako pokles. Cenu dopravy, kupóny
      a zľavy v košíku tiež nie.
    - Konverzia patrí kliknutému produktu, nie kúpenému; zákazník mohol kúpiť iný.
    - Neistota porovnávacej skupiny v teste nie je, výsledok tesne pod hranicou ber ako náznak.
"""
from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import math
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import median

import price_history as ph

EPS = 1e-9                     # tolerancia porovnania s prahom zmeny (desatinné ceny v binárnom zápise)
STABLE = 0.02                  # cena sa v okne smie hýbať najviac o toľko (prepočet kurzu, zaokrúhlenie)
MIN_CONV = 10                  # nákupov pred a po spolu, od ktorých sa skupina hodnotí
CONTROL_CONV = 10              # nákupov porovnávacích produktov pred zmenou, inak sa berie vývoj ich klikov
CONTROL_CLICKS = 30            # … a klikov, inak zmena nemá s čím porovnať
SIGNIFICANT = 0.05
RETURN_DAYS = 60               # do koľkých dní je návrat na starú cenu koniec akcie
JUMPS = 3                      # toľko zmien medzi tými istými dvomi cenami = cena skáče
FIELDS = ("clicks", "cost", "conv", "value")


# ---------- výpočty (bez API, testované v tests/test_price_impact.py) ----------

def daily_prices(rows: list[dict], end: date) -> dict[tuple, dict[date, float]]:
    """Naša cena po dňoch pre (mc, feed_label, item_id) od prvého záznamu po `end`; po zmiznutí z feedu dni chýbajú."""
    points: dict[tuple, list] = defaultdict(list)
    for r in sorted(rows, key=lambda r: r["datum"]):
        if r["zdroj"] == ph.OURS:
            points[ph.key_of(r["mc"], r["feed_label"], r["item_id"])].append((date.fromisoformat(r["datum"]), ph.num(r["po"])))
    out = {}
    for k, pts in points.items():
        series, i, cur, day = {}, 0, None, pts[0][0]
        while day <= end:
            while i < len(pts) and pts[i][0] <= day:
                cur, i = pts[i][1], i + 1
            if cur:
                series[day] = cur
            day += timedelta(days=1)
        out[k] = series
    return out


def steady(series: dict[date, float], start: date, days: int, level: float) -> bool | None:
    """Či cena v okne drží úroveň `level`; None, keď v okne deň chýba."""
    vals = [series.get(start + timedelta(days=i)) for i in range(days)]
    if any(v is None for v in vals):
        return None
    return all(abs(v / level - 1) <= STABLE for v in vals)


def changed(before: float, after: float, min_change: float) -> bool:
    """Zmena ceny aspoň o `min_change`. Tolerancia EPS, lebo podiel desatinných cien vyjde tesne pod prah
    (9,69 ÷ 10,20 − 1 = −0,04999…) a zľava presne na prahu by ticho vypadla."""
    return abs(after / before - 1) >= min_change - EPS


def kind_of(series: dict[date, float], day: date, before: float, after: float) -> str:
    """Začiatok alebo koniec akcie podľa návratu na tú istú cenu, inak trvalá zmena."""
    same = lambda a, b: abs(a / b - 1) <= STABLE                                                     # noqa: E731
    past = [v for d, v in series.items() if day - timedelta(days=RETURN_DAYS) <= d < day]
    later = [v for d, v in series.items() if day < d <= day + timedelta(days=RETURN_DAYS)]
    if after > before and any(same(v, after) for v in past):
        return "koniec akcie"
    if after < before and any(same(v, before) for v in later):
        return "akcia (cena sa vrátila)"
    if after < before and any(same(v, after) for v in past):
        return "opakované zlacnenie"
    return "zlacnenie" if after < before else "zdraženie"


def find_events(series: dict[date, float], window: int, min_change: float, last: date) -> tuple[list[dict], Counter]:
    """Hodnotiteľné zmeny ceny a počty vynechaných podľa dôvodu. `last` = posledný deň s dozretými konverziami."""
    out, skipped = [], Counter()
    for day in sorted(series):
        before, after = series.get(day - timedelta(days=1)), series[day]
        if before is None or not changed(before, after, min_change):
            continue
        pre = steady(series, day - timedelta(days=window), window, before)
        if pre is None:
            skipped["krátka história ceny pred zmenou"] += 1
        elif day + timedelta(days=window - 1) > last:
            skipped["ešte neuplynulo celé okno po zmene" if pre else "cena v okne znova skočila"] += 1
        elif pre and (post := steady(series, day, window, after)):
            out.append({"day": day, "before": before, "after": after, "kind": kind_of(series, day, before, after)})
        elif pre and post is None:
            skipped["produkt v okne zmizol z feedu"] += 1
        else:
            skipped["cena v okne znova skočila"] += 1
    return out, skipped


def jumping(series: dict[date, float], min_change: float) -> dict | None:
    """Cena, ktorá sa aspoň JUMPS-krát prepla medzi tými istými dvomi úrovňami."""
    days = sorted(series)
    moves = [(series[a], series[b]) for a, b in zip(days, days[1:]) if changed(series[a], series[b], min_change)]
    if len(moves) < JUMPS:
        return None
    low, high = min(moves[-1]), max(moves[-1])
    near = lambda v, level: abs(v / level - 1) <= STABLE                                             # noqa: E731
    same = [m for m in moves if near(min(m), low) and near(max(m), high)]
    return {"low": low, "high": high, "count": len(same)} if len(same) >= JUMPS else None


def window_sum(days: dict[date, dict], start: date, length: int) -> dict:
    out = dict.fromkeys(FIELDS, 0.0)
    for i in range(length):
        for f, v in days.get(start + timedelta(days=i), {}).items():
            out[f] += v
    return out


def add(rows) -> dict:
    out = dict.fromkeys(FIELDS, 0.0)
    for r in rows:
        for f in FIELDS:
            out[f] += r[f]
    return out


def ran_both(before: dict, after: dict) -> bool:
    """Produkt bežal v oboch oknách. Nula na jednej strane býva vypredaný tovar alebo vstup do kampane, nie cena.
    To isté pravidlo platí pre porovnávacie produkty, aby bol výber rovnaký."""
    return before["clicks"] > 0 and after["clicks"] > 0


def ratios(before: dict, after: dict) -> dict | None:
    """Vývoj porovnávacích produktov (po ÷ pred). Nákupy a hodnota pri malom počte podľa klikov. None = málo klikov."""
    if before["clicks"] < CONTROL_CLICKS or after["clicks"] <= 0:
        return None
    clicks = after["clicks"] / before["clicks"]
    enough = before["conv"] >= CONTROL_CONV and after["conv"] >= CONTROL_CONV
    return {"clicks": clicks, "cost": after["cost"] / before["cost"] if before["cost"] else clicks,
            "conv": after["conv"] / before["conv"] if enough else clicks,
            "value": after["value"] / before["value"] if enough and before["value"] else clicks}


def count_p(before: float, after: float, ratio: float) -> float | None:
    """Pravdepodobnosť takého rozdielu, keby sa skupina vyvíjala ako porovnávacia (obojstranný binomický test:
    z n nákupov pripadne na obdobie po zmene podiel ratio ÷ (1 + ratio)). None pod MIN_CONV."""
    b, a = round(before), round(after)
    n = a + b
    if n < MIN_CONV or ratio <= 0:
        return None
    p = ratio / (1 + ratio)
    pmf = [math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * math.log(p) + (n - i) * math.log(1 - p))
           for i in range(n + 1)]
    return min(1.0, 2 * min(sum(pmf[:a + 1]), sum(pmf[a:])))


def group(events: list[dict]) -> dict:
    """Súčet skupiny: pred, po, očakávanie z porovnávacích produktov a test počtu nákupov."""
    before, after = add(e["pre"] for e in events), add(e["post"] for e in events)
    expected = {f: sum(e["pre"][f] * e["ratio"][f] for e in events) for f in FIELDS}
    ratio = expected["conv"] / before["conv"] if before["conv"] else 0.0
    return {"n": len(events), "pre": before, "post": after, "expected": expected,
            "change": median(e["after"] / e["before"] - 1 for e in events), "p": count_p(before["conv"], after["conv"], ratio)}


def verdict(g: dict) -> str:
    if g["p"] is None:
        return "málo nákupov na verdikt"
    if g["p"] >= SIGNIFICANT:
        return "v rámci náhody"
    return "viac nákupov mimo náhody" if g["post"]["conv"] > g["expected"]["conv"] else "menej nákupov mimo náhody"


def units_needed(margin: float, change: float) -> float | None:
    """Koľkonásobok kusov drží rovnakú maržu v eurách po zmene ceny (change −0,10 = o 10 % lacnejšie). Marža je podiel
    z pôvodnej ceny. None = po zlacnení sa predáva pod nákupnú cenu."""
    left = margin + change
    return margin / left if left > 0 else None


# ---------- čítanie ----------

def fetch_performance(ga, customer_id: str, start: date, end: date, prefix: str | None, soft: set[str]) -> tuple[dict, dict]:
    """(výkon[kľúč][deň], názvy[kľúč]) po produktoch; konverzie bez mäkkých akcií (košík, zobrazenie stránky)."""
    cols = "campaign.name, segments.date, segments.product_merchant_id, segments.product_feed_label, segments.product_item_id"
    when = f"segments.date BETWEEN '{start}' AND '{end}'"
    perf: dict[tuple, dict] = defaultdict(lambda: defaultdict(lambda: dict.fromkeys(FIELDS, 0.0)))
    titles = {}

    def cell(r):
        k = ph.key_of(r.segments.product_merchant_id, r.segments.product_feed_label, r.segments.product_item_id)
        return k, perf[k][date.fromisoformat(r.segments.date)]
    for r in ga.search(customer_id=customer_id, query=f"""SELECT {cols}, segments.product_title, metrics.clicks, metrics.cost_micros
            FROM shopping_performance_view WHERE {when} AND metrics.clicks > 0"""):
        if not prefix or r.campaign.name.startswith(prefix):
            k, c = cell(r)
            c["clicks"] += r.metrics.clicks
            c["cost"] += r.metrics.cost_micros / 1e6
            titles[k] = r.segments.product_title
    for r in ga.search(customer_id=customer_id, query=f"""SELECT {cols}, segments.conversion_action_category, metrics.conversions,
            metrics.conversions_value FROM shopping_performance_view WHERE {when} AND metrics.conversions > 0"""):
        if (not prefix or r.campaign.name.startswith(prefix)) and r.segments.conversion_action_category.name not in soft:
            _, c = cell(r)
            c["conv"] += r.metrics.conversions
            c["value"] += r.metrics.conversions_value
    return perf, titles


# ---------- výpis ----------

def main() -> int:
    ap = argparse.ArgumentParser(description="Čo urobili zmeny cien s predajom produktov (Shopping, PMax)")
    ap.add_argument("--client", required=True)
    ap.add_argument("--from", dest="from_", type=date.fromisoformat)
    ap.add_argument("--to", type=date.fromisoformat)
    ap.add_argument("--window", type=int, default=7)
    ap.add_argument("--min-change", type=float, default=5.0)
    ap.add_argument("--margin", type=float)
    ap.add_argument("--lag-days", type=int, default=3)
    ap.add_argument("--top", type=int, default=12)
    args = ap.parse_args()
    if not 7 <= args.window <= 28 or not 3 <= args.min_change <= 50:
        print("--window je 7 až 28 dní, --min-change 3 až 50 %.")
        return 1
    import budget_advisor as ba
    account = next(iter(ph.load_accounts(args.client)), None)
    if not account:
        print(f"Klient '{args.client}' nie je v konfigurácii.")
        return 1
    rows = ph.load_rows(ph.history_path(args.client))
    if not rows:
        print(f"História cien pre {account['name']} nie je (operations/ceny/{args.client}.csv). Skript je pre e-shopy so záznamom cien.")
        return 1
    num, cell = ba.sk_num, ba.cell
    pct = ph.pct
    margin = args.margin if args.margin is not None else account.get("margin")
    margin = margin / 100 if margin and margin > 1 else margin
    last = min(args.to or date.max, date.today() - timedelta(days=args.lag_days + 1))
    first = date.fromisoformat(min(r["datum"] for r in rows))
    prices = daily_prices(rows, last)
    perf, titles = fetch_performance(ph.google_ads(account), str(account["customer_id"]), first, last,
                                     account.get("campaign_prefix"), set(ba.SOFT_CATEGORIES))
    w, limit = args.window, args.min_change / 100
    label = lambda k: cell((titles.get(k) or k[2])[:70])                                              # noqa: E731

    active = {k: s for k, s in prices.items() if k in perf}
    events, skipped, jumps = [], Counter(), []
    for k, s in active.items():
        found, skip = find_events(s, w, limit, last)
        found = [e for e in found if not args.from_ or e["day"] >= args.from_]
        skipped += skip
        events += [{**e, "key": k} for e in found]
        if j := jumping(s, limit):
            jumps.append({**j, "key": k, "clicks": sum(d["clicks"] for d in perf[k].values())})
    rated = []
    controls: dict[date, list] = {}          # porovnávacie produkty závisia len od dňa zmeny, pri hromadnom precenení sa zdieľajú
    for e in events:
        pre_day, post_day = e["day"] - timedelta(days=w), e["day"]
        e["pre"], e["post"] = window_sum(perf[e["key"]], pre_day, w), window_sum(perf[e["key"]], post_day, w)
        if not ran_both(e["pre"], e["post"]):
            skipped["produkt v jednom z okien nemal kliky (sklad, kampaň)"] += 1
            continue
        if pre_day not in controls:
            controls[pre_day] = [(k, window_sum(perf[k], pre_day, w), window_sum(perf[k], post_day, w)) for k, s in active.items()
                                 if (lvl := s.get(pre_day)) and steady(s, pre_day, 2 * w, lvl)]
            controls[pre_day] = [c for c in controls[pre_day] if ran_both(c[1], c[2])]
        control = [c[1:] for c in controls[pre_day] if c[0] != e["key"]]
        e["ratio"] = ratios(add(c[0] for c in control), add(c[1] for c in control))
        if e["ratio"] is None:
            skipped["málo klikov na produkty bez zmeny ceny"] += 1
        else:
            rated.append(e)

    day = lambda d: f"{d.day}. {d.month}."                                                            # noqa: E731
    print(f"# {account['name']} — čo urobili zmeny cien\n")
    print(f"História cien od {day(first)} {first.year}, dáta do {day(last)} {last.year} · okno {w} dní pred a {w} dní od zmeny · "
          f"zmeny od {num(args.min_change)} %\n")
    print("## 1. Koľko zmien sa dá vyhodnotiť\n")
    print(f"- Produktov s klikmi a cenou: {len(active)}. Vyhodnotených zmien: {len(rated)}.")
    if skipped:
        print("- Vynechané: " + "; ".join(f"{n}× {why}" for why, n in skipped.most_common()) + ".")

    groups = [("Zlacnenia", [e for e in rated if e["after"] < e["before"]]), ("Zdraženia", [e for e in rated if e["after"] > e["before"]])]
    if rated:
        print("\n## 2. Výsledok za skupiny\n")
        print("| Skupina | Zmien | Zmena ceny (medián) | Kliky: pred → po (čakalo sa) | Náklady | Nákupy: pred → po (čakalo sa) | Hodnota | Verdikt |")
        print("|---|---:|---:|---:|---:|---:|---:|---|")
        for name, evs in groups:
            if not evs:
                continue
            g = group(evs)
            f = lambda x, d=0: f"{num(g['pre'][x], d)} → {num(g['post'][x], d)} ({num(g['expected'][x], d)})"    # noqa: E731,B023
            print(f"| {name} | {g['n']} | {pct(g['change'])} | {f('clicks')} | {f('cost')} | {f('conv', 1)} | {f('value')} | {verdict(g)} |")
        print(f"\n„Čakalo sa“ je vývoj produktov toho istého účtu bez zmeny ceny v tých istých dňoch. Verdikt je o počte nákupov, od {MIN_CONV} "
              "nákupov pred a po spolu.")
        if margin:
            cheap = groups[0][1]
            if cheap:
                g = group(cheap)
                need = units_needed(margin, g["change"])
                got = g["post"]["conv"] / g["expected"]["conv"] if g["expected"]["conv"] else None
                print(f"\n**Marža:** pri marži {num(margin * 100)} % a zlacnení o {num(-g['change'] * 100, 1)} % treba "
                      + (f"predať {num(need, 2)}× toľko kusov, aby marža v eurách ostala rovnaká" if need else "cena klesla pod nákupnú cenu, viac kusov stratu zväčší")
                      + ("" if not need or got is None else "; či sa to podarilo, sa pri takom počte nákupov povedať nedá" if g["p"] is None
                         else f"; nákupov bolo {num(got, 2)}× oproti očakávaniu")
                      + ". Náklady na reklamu v tom nie sú.")
        else:
            print("\nMarža účtu nie je v konfigurácii (`margin`) ani v `--margin`; koľko kusov navyše zlacnenie potrebuje, sa neráta.")

        print("\n## 3. Zmeny po produktoch (prehľad, nie verdikt)\n")
        print("| Deň | Produkt | Cena | Typ | Kliky pred → po | Nákupy pred → po | Hodnota pred → po |\n|---|---|---:|---|---:|---:|---:|")
        for e in sorted(rated, key=lambda e: -(e["pre"]["clicks"] + e["post"]["clicks"]))[:args.top]:
            print(f"| {day(e['day'])} | {label(e['key'])} | {num(e['before'], 2)} → {num(e['after'], 2)} ({pct(e['after'] / e['before'] - 1)}) | {e['kind']} "
                  f"| {num(e['pre']['clicks'])} → {num(e['post']['clicks'])} | {num(e['pre']['conv'], 1)} → {num(e['post']['conv'], 1)} "
                  f"| {num(e['pre']['value'])} → {num(e['post']['value'])} |")
        if len(rated) > args.top:
            print(f"\nĎalších zmien: {len(rated) - args.top} (`--top` ich ukáže).")
    else:
        print("\nŽiadna zmena ceny sa zatiaľ vyhodnotiť nedá" + ("; dôvody sú vyššie." if skipped else
              f": v období sa cena žiadneho produktu s klikmi nezmenila o {num(args.min_change)} % a viac."))

    if jumps:
        jumps.sort(key=lambda j: -j["clicks"])
        print("\n## 4. Ceny, ktoré skáču\n")
        print(f"{len(jumps)} produktov s klikmi sa v Google Ads prepína medzi dvomi cenami. Býva to bežná a akciová cena, z ktorých Google ukazuje raz "
              "jednu, raz druhú. V niektoré dni potom reklama môže ukazovať inú cenu než web a pri nesúlade hrozí zamietnutie. Over akciovú cenu "
              "a jej platnosť vo feede a cenu na stránke (`page_prices.py product <URL>`).\n")
        print("| Produkt | Dve ceny | Prepnutí | Kliky |\n|---|---:|---:|---:|")
        for j in jumps[:args.top]:
            print(f"| {label(j['key'])} | {num(j['low'], 2)} / {num(j['high'], 2)} | {j['count']} | {num(j['clicks'])} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())

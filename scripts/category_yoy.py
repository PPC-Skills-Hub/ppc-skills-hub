#!/usr/bin/env python3
"""
Kategórie produktov medziročne a čo prišlo vlani v ďalšom mesiaci (Shopping a PMax)
===================================================================================

ÚČEL
    Medziročné čísla účtu zakryjú, že jedna kategória rastie a druhá zmizla. Skript porovná posledných 30 dní
    s rovnakými dňami vlani po kategóriách produktov a ukáže, čo sa vlani dialo v nasledujúcich 30 dňoch.
      1. Porovnateľnosť: ktoré konverzné akcie sa rátajú. Medzi rokmi sa meranie mení, preto sa porovnávajú len
         nákupné akcie spoločné pre obe obdobia; mäkké (košík, zobrazenie stránky) sa nerátajú nikdy.
      2. Kategórie: kliky, náklady, nákupy, hodnota a ROAS vlani a teraz, či je zmena počtu nákupov mimo náhody
         a ktorá zložka hodnotou pohla (kliky, miera konverzie, hodnota nákupu).
      3. Na čo sa pozrieť: kategórie, ktoré vlani predávali a dnes nemajú kliky alebo prepadli, s pravidlom
         z briefu, ak o kategórii niečo hovorí (napr. klient ju propagovať nechce).
      4. Ďalší mesiac vlani a predvlani: rast alebo pokles oproti porovnávanému obdobiu. Za sezónu sa označí len
         vzor, ktorý má v oboch rokoch rovnaký smer.

    Porovnáva sa podľa kategórie z feedu (product_type), nie podľa ID produktu: ID sa pri zmene feedu alebo aplikácie
    e-shopu zmenia a všetky vlaňajšie produkty by vyzerali ako stratené.

    Skript LEN ČÍTA a odporúčania nerobí.

POUŽITIE
    python3 scripts/category_yoy.py --client <klient>
    python3 scripts/category_yoy.py --client <klient> --by type1 --days 28
    python3 scripts/category_yoy.py --customer-id 1234567890 --login-customer-id 1234567890

    --by         type2 (predvolené, prvé dve úrovne product_type) | type1 | brand | label0 až label4
    --days       dĺžka obdobia (default 30, najviac 92)
    --end        posledný deň obdobia (default dnes − lag − 1)
    --lag-days   koľko posledných dní vynechať kvôli dobiehaniu konverzií (default 3)
    --top        koľko kategórií vypísať (default 15, ostatné spolu)

OBMEDZENIA
    - Vlani = o 364 dní skôr, aby sedeli dni v týždni. Pohyblivé sviatky a akcie (Black Friday) sa môžu minúť.
    - Len kliky na produkty (Shopping, PMax s feedom). Search v číslach nie je; podiel na nákladoch účtu výstup uvádza.
    - Premenovaná kategória vyzerá ako zmiznutá a nová. Podiel vlaňajšej hodnoty v kategóriách, ktoré existujú aj
      dnes, je vo výstupe; keď je nízky, skús `--by type1` alebo `--by brand`.
    - „Mimo náhody“ je test počtu nákupov, nie príčina. Pri mnohých kategóriách vyjde občas nejaká aj náhodou.
      Zmena môže byť trh, rozpočet, cena aj náš zásah: trh ukáže keyword monitor, zásah log a archív zmien.
    - Ďalší mesiac opisuje minulé roky vrátane vtedajších rozpočtov a akcií, nie je to prognóza.
"""
from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import json
import math
import re
import sys
from collections import defaultdict
from datetime import date, timedelta

YEAR = 364                     # celé týždne: rovnaké dni v týždni
MIN_CONV = 10                  # nákupy v oboch obdobiach spolu, od ktorých sa zmena kategórie hodnotí
SIGNIFICANT = 0.05             # hranica obojstranného testu počtu nákupov
MIN_SHARE = 0.02               # kategória sa rieši od tohto podielu na vlaňajšej hodnote
SEASON_CHANGE = 0.20           # zmena nákupov do ďalšieho mesiaca, od ktorej je to pohyb
SEASON_MIN_CONV = 20           # … ak mala kategória v oboch mesiacoch spolu aspoň toľko nákupov
COMMON_MIN = 0.8               # spoločné akcie musia niesť aspoň toľko dnešných nákupov
NAMES_MIN = 0.6                # pod týmto podielom známych kategórií výstup varuje pred premenovaním
FIELDS = ("clicks", "cost", "conv", "value")
BY = {"type2": ("product_type_l1", "product_type_l2"), "type1": ("product_type_l1",), "brand": ("product_brand",),
      **{f"label{i}": (f"product_custom_attribute{i}",) for i in range(5)}}
RULE_RE = re.compile(r"propag|nepredav|nenavrh|neinzer|nepridava|mimo kampan|utlm")


# ---------- výpočty (bez API, testované v tests/test_category_yoy.py) ----------

def windows(end: date, days: int) -> dict[str, tuple[date, date]]:
    """Porovnávané obdobia: teraz, rovnaké dni vlani a predvlani a obdobie hneď po nich."""
    start = end - timedelta(days=days - 1)
    out = {"now": (start, end)}
    for i in (1, 2):
        s, e = start - timedelta(days=YEAR * i), end - timedelta(days=YEAR * i)
        out[f"y{i}"], out[f"y{i}_next"] = (s, e), (e + timedelta(days=1), e + timedelta(days=days))
    return out


def common_actions(now: dict[str, float], before: dict[str, float]) -> tuple[set[str] | None, str]:
    """Ktoré nákupné akcie porovnať: ({akcie}, poznámka); None = všetky, lebo spoločné nestačia.
    now, before: {akcia: nákupy} bez mäkkých akcií."""
    a, b = {k for k, v in now.items() if v > 0}, {k for k, v in before.items() if v > 0}
    if not a or not b:
        return None, ""
    both = a & b
    if both and sum(now[k] for k in both) >= COMMON_MIN * sum(now.values()):
        extra = sorted((a | b) - both)
        return both, f"Nerátajú sa akcie, ktoré boli len v jednom období: {', '.join(extra)}." if extra else ""
    if len(b) == 1 and len(a) == 1:
        return None, (f"Nákup merala vlani iná akcia ({next(iter(b))}) než dnes ({next(iter(a))}). Počty a hodnoty sa dajú "
                      f"porovnať len približne; kliky a náklady platia.")
    return None, ("Nákupné akcie sa medzi rokmi vymenili (vlani " + ", ".join(sorted(b)) + "; dnes " + ", ".join(sorted(a))
                  + "). Keď merali naraz viaceré, jeden nákup je vo vlaňajších číslach viackrát; spoľahni sa na kliky.")


def change_p(now: float, before: float) -> float | None:
    """Pravdepodobnosť takého rozdielu počtov pri rovnako dlhých obdobiach a rovnakom tempe (obojstranný binomický
    test, n = súčet oboch). None pod MIN_CONV nákupov spolu."""
    a, b = round(now), round(before)
    n = a + b
    if n < MIN_CONV:
        return None
    k = min(a, b)
    tail = sum(math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) - n * math.log(2)) for i in range(k + 1))
    return min(1.0, 2 * tail)


def driver(now: dict, before: dict) -> str:
    """Zložka, ktorá hodnotou pohla najviac: kliky × miera konverzie × hodnota nákupu (logaritmický rozklad)."""
    if min(now["conv"], before["conv"], now["clicks"], before["clicks"], now["value"], before["value"]) <= 0:
        return "—"
    parts = {"kliky": math.log(now["clicks"] / before["clicks"]),
             "miera konverzie": math.log(now["conv"] / now["clicks"]) - math.log(before["conv"] / before["clicks"]),
             "hodnota nákupu": math.log(now["value"] / now["conv"]) - math.log(before["value"] / before["conv"])}
    total = sum(parts.values())
    name = max(parts, key=lambda k: parts[k] * (1 if total >= 0 else -1))
    return f"{name} {'↑' if parts[name] > 0 else '↓'}"


def verdict(now: dict, before: dict) -> str:
    if before["conv"] >= MIN_CONV / 2 and now["clicks"] == 0:
        return "bez klikov"
    if before["clicks"] == 0 and now["clicks"] > 0:
        return "nová"
    p = change_p(now["conv"], before["conv"])
    if p is None:
        return "málo nákupov"
    if p >= SIGNIFICANT:
        return "v rámci náhody"
    return "rast mimo náhody" if now["conv"] > before["conv"] else "pokles mimo náhody"


def next_change(cur: dict | None, nxt: dict | None) -> float | None:
    """Zmena počtu nákupov do ďalšieho obdobia; None pri málo nákupoch."""
    a, b = (cur or {}).get("conv", 0.0), (nxt or {}).get("conv", 0.0)
    return b / a - 1 if a > 0 and a + b >= SEASON_MIN_CONV else None


def season(y1: float | None, y2: float | None) -> str:
    """Vzor len vtedy, keď sa zopakoval: jeden rok je pozorovanie, dva roky opačným smerom nič."""
    side = lambda x: 0 if abs(x) < SEASON_CHANGE else (1 if x > 0 else -1)      # noqa: E731
    if y1 is None and y2 is None:
        return "málo nákupov"
    if y1 is None or y2 is None:
        only = y1 if y1 is not None else y2
        return "len jeden rok" if side(only) else "len jeden rok, bez pohybu"
    if side(y1) == side(y2):
        return {1: "rast v oba roky", -1: "pokles v oba roky", 0: "bez pohybu v oba roky"}[side(y1)]
    return "bez stáleho vzoru"


def known_share(now: dict[str, dict], before: dict[str, dict]) -> float | None:
    total = sum(v["value"] for v in before.values())
    return sum(v["value"] for k, v in before.items() if now.get(k, {}).get("clicks")) / total if total else None


# ---------- čítanie ----------

def fetch(ga, cid: str, window: tuple[date, date], by: str, soft: set[str]) -> tuple[dict, dict, dict]:
    """(kategórie[názov] = kliky a náklady, akcie[názov akcie][kategória] = nákupy a hodnota, kontrolné súčty)."""
    when = f"segments.date BETWEEN '{window[0].isoformat()}' AND '{window[1].isoformat()}'"
    cols = ", ".join(f"segments.{c}" for c in BY[by])
    name = lambda s: " › ".join(v for c in BY[by] if (v := getattr(s, c))) or "(bez kategórie)"    # noqa: E731
    cats: dict[str, dict] = defaultdict(lambda: {"clicks": 0.0, "cost": 0.0})
    actions: dict[str, dict] = defaultdict(lambda: defaultdict(lambda: {"conv": 0.0, "value": 0.0}))
    check = {"whole": 0.0, "parts": 0.0}
    for r in ga.search(customer_id=cid, query=f"SELECT {cols}, metrics.clicks, metrics.cost_micros, metrics.conversions "
                                              f"FROM shopping_performance_view WHERE {when}"):
        c = cats[name(r.segments)]
        c["clicks"] += r.metrics.clicks
        c["cost"] += r.metrics.cost_micros / 1e6
        check["whole"] += r.metrics.conversions
    for r in ga.search(customer_id=cid, query=f"""SELECT {cols}, segments.conversion_action_name,
            segments.conversion_action_category, metrics.conversions, metrics.conversions_value
            FROM shopping_performance_view WHERE {when}"""):
        check["parts"] += r.metrics.conversions
        if r.segments.conversion_action_category.name in soft or not r.metrics.conversions:
            continue
        cell = actions[r.segments.conversion_action_name][name(r.segments)]
        cell["conv"] += r.metrics.conversions
        cell["value"] += r.metrics.conversions_value
    return cats, actions, check


def combine(cats: dict, actions: dict, use: set[str] | None) -> dict[str, dict]:
    """Kategórie s nákupmi len z vybraných akcií (None = všetky nákupné)."""
    out = {k: {**v, "conv": 0.0, "value": 0.0} for k, v in cats.items()}
    for action, by_cat in actions.items():
        if use is None or action in use:
            for k, v in by_cat.items():
                row = out.setdefault(k, {f: 0.0 for f in FIELDS})
                row["conv"] += v["conv"]
                row["value"] += v["value"]
    return out


def brief_notes(client: str, category: str) -> list[str]:
    """Pravidlá briefu, ktoré o kategórii hovoria, že sa nepropaguje, nepredáva alebo nemá navrhovať."""
    import brief_rules as br
    need = min(2, len(br.tokens(category.split(" › ")[-1])) or 1)
    return [br.show(r, date.today()) for r in (br.load(client) or [])
            if br.is_rule(r) and RULE_RE.search(r.folded) and br.mentions(r, category.split(" › ")[-1]) >= need][:2]


# ---------- výpis ----------

def main() -> int:
    ap = argparse.ArgumentParser(description="Kategórie produktov medziročne a ďalší mesiac vlani (Shopping, PMax)")
    ap.add_argument("--client")
    ap.add_argument("--customer-id")
    ap.add_argument("--login-customer-id")
    ap.add_argument("--by", choices=sorted(BY), default="type2")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--end", type=date.fromisoformat)
    ap.add_argument("--lag-days", type=int, default=3)
    ap.add_argument("--top", type=int, default=15)
    args = ap.parse_args()
    if bool(args.client) == bool(args.customer_id):
        print("Zadaj --client (klient z konfigurácie), alebo --customer-id (účet mimo nej).")
        return 1
    if not 7 <= args.days <= 92 or not 0 <= args.lag_days <= 30:
        print("--days je 7 až 92, --lag-days 0 až 30.")
        return 1
    import budget_advisor as ba
    if args.client:
        with open(ba.CONFIG_PATH, encoding="utf-8") as fh:
            account = next((a for a in json.load(fh)["accounts"] if a["client"] == args.client), None)
        if not account:
            print(f"Klient '{args.client}' nie je v konfigurácii; účet mimo nej zadaj cez --customer-id.")
            return 1
    else:
        account = {"name": f"Účet {args.customer_id}", "customer_id": args.customer_id.replace("-", "")}
    cid = str(account["customer_id"])
    ga = ba.build_client(str(args.login_customer_id or account.get("login_customer_id") or os.environ.get("GOOGLE_ADS_CUSTOMER_ID", ""))).get_service("GoogleAdsService")
    num, pct = ba.sk_num, ba.sk_pct
    end = args.end or date.today() - timedelta(days=args.lag_days + 1)
    win = windows(end, args.days)
    raw = {k: fetch(ga, cid, w, args.by, set(ba.SOFT_CATEGORIES)) for k, w in win.items()}
    if not any(c["clicks"] for c in raw["now"][0].values()) and not any(c["clicks"] for c in raw["y1"][0].values()):
        print("Účet nemá v porovnávaných obdobiach kliky na produkty (Shopping, PMax s feedom); skript je pre e-shopy.")
        return 0
    when = f"segments.date BETWEEN '{win['now'][0].isoformat()}' AND '{win['now'][1].isoformat()}'"
    total_cost, currency = 0.0, ""
    for r in ga.search(customer_id=cid, query=f"SELECT customer.currency_code, metrics.cost_micros FROM customer WHERE {when}"):
        total_cost, currency = total_cost + r.metrics.cost_micros / 1e6, r.customer.currency_code

    totals = lambda k: {a: sum(v["conv"] for v in cats.values()) for a, cats in raw[k][1].items()}     # noqa: E731
    use, note = common_actions(totals("now"), totals("y1"))
    data = {k: combine(raw[k][0], raw[k][1], use) for k in ("now", "y1")}
    # Ďalší mesiac sa porovnáva v rámci toho istého roka: akcie spoločné pre obe jeho obdobia.
    pair = {}
    for y in ("y1", "y2"):
        u, _ = common_actions(totals(f"{y}_next"), totals(y))
        pair[y] = tuple(combine(raw[k][0], raw[k][1], u) for k in (y, f"{y}_next"))
    now, old = data["now"], data["y1"]
    span = lambda w: f"{w[0].strftime('%-d. %-m. %Y')} – {w[1].strftime('%-d. %-m. %Y')}"              # noqa: E731
    add = lambda rows: {f: sum(r[f] for r in rows) for f in FIELDS}                                     # noqa: E731
    roas = lambda t: "—" if not t["cost"] else f"{num(t['value'] / t['cost'] * 100)} %"                 # noqa: E731
    zero = {f: 0.0 for f in FIELDS}

    print(f"# {account['name']} — kategórie produktov medziročne\n")
    print(f"Teraz {span(win['now'])} · vlani {span(win['y1'])} · mena {currency} · podľa {args.by}\n")
    print("## 1. Porovnateľnosť\n")
    counted = sorted(use) if use else sorted({a for k in ("now", "y1") for a in raw[k][1]})
    print(f"- Rátané nákupné akcie: {', '.join(counted) or 'žiadna'}." + (f" ⚠️ {note}" if note and not use else f" {note}" if note else ""))
    tn, to = add(now.values()), add(old.values())
    if total_cost:
        print(f"- Kliky na produkty tvoria {pct(tn['cost'] / total_cost, signed=False)} nákladov účtu; zvyšok (Search a iné) tu nie je.")
    share = known_share(now, old)
    if share is not None:
        print(f"- Kategórie, ktoré majú kliky aj dnes, niesli vlani {pct(share, signed=False)} hodnoty."
              + (" ⚠️ Nízky podiel: kategórie sa vo feede mohli premenovať, skús `--by type1` alebo `--by brand`."
                 if share < NAMES_MIN else ""))
    for k, label in (("now", "teraz"), ("y1", "vlani")):
        c = raw[k][2]
        if abs(c["parts"] - c["whole"]) > max(0.1, 0.005 * c["whole"]):
            print(f"- ⚠️ Kontrola súčtu nesedí ({label}): po akciách {num(c['parts'], 1)}, spolu {num(c['whole'], 1)} konverzií.")

    print("\n## 2. Kategórie (vlani → teraz)\n")
    print("| Kategória | Kliky | Náklady | Nákupy | Hodnota | ROAS | Zmena nákupov | Pohla tým |\n|---|---:|---:|---:|---:|---:|---|---|")

    def line(label: str, x: dict, y: dict, judge: bool = True) -> None:
        print(f"| {ba.cell(label)} | {num(x['clicks'])} → {num(y['clicks'])} | {num(x['cost'])} → {num(y['cost'])} "
              f"| {num(x['conv'], 1)} → {num(y['conv'], 1)} | {num(x['value'])} → {num(y['value'])} | {roas(x)} → {roas(y)} "
              f"| {verdict(y, x) if judge else '—'} | {driver(y, x) if judge else '—'} |")
    order = sorted((k for k in set(now) | set(old) if any(now.get(k, zero).values()) or any(old.get(k, zero).values())), key=lambda k: -max(old.get(k, zero)["value"], now.get(k, zero)["value"], now.get(k, zero)["cost"]))
    for k in order[:args.top]:
        line(k, old.get(k, zero), now.get(k, zero))
    if order[args.top:]:
        line(f"Ostatné ({len(order) - args.top})", add(old.get(k, zero) for k in order[args.top:]),
             add(now.get(k, zero) for k in order[args.top:]), judge=False)
    line("**Spolu**", to, tn)
    print(f"\nZmena nákupov je „mimo náhody“, keď by taký rozdiel počtov vyšiel náhodou v menej než {SIGNIFICANT * 100:.0f} % "
          f"prípadov; pod {MIN_CONV} nákupmi spolu sa nehodnotí. Posledné dni môžu ešte dobehnúť.")

    print("\n## 3. Na čo sa pozrieť\n")
    look = [k for k in order if old.get(k, zero)["value"] >= MIN_SHARE * (to["value"] or math.inf)
            and verdict(now.get(k, zero), old[k]) in ("bez klikov", "pokles mimo náhody")]
    for k in look:
        x, y = old[k], now.get(k, zero)
        print(f"- **{ba.cell(k)}**: {verdict(y, x)}, vlani {num(x['value'])} {currency} ({pct(x['value'] / to['value'], signed=False)} "
              f"hodnoty), teraz {num(y['value'])} {currency}.")
        for rule in brief_notes(args.client, k) if args.client else []:
            print(f"  - brief: {rule}")
    if not look:
        print("Žiadna kategória s významným podielom na vlaňajšej hodnote nezmizla ani neprepadla mimo náhody.")
    else:
        print("\nPoradie overenia: brief a log (zámer, sklad, sortiment), premenovaná kategória, produkty mimo kampaní a zamietnutia "
              "(`feed_audit.py`), trh (`keyword_monitor.py report`), až potom ponuky a rozpočet.")

    print(f"\n## 4. Ďalších {args.days} dní v minulých rokoch\n")
    print(f"Zmena nákupov oproti obdobiu, ktoré zodpovedá dnešku: vlani {span(win['y1_next'])}, predvlani {span(win['y2_next'])}.\n")
    (c1, n1), (c2, n2) = pair["y1"], pair["y2"]
    rows = []
    for k in order:
        a, b = next_change(c1.get(k), n1.get(k)), next_change(c2.get(k), n2.get(k))
        if a is not None or b is not None:
            rows.append((k, a, b, c1.get(k, zero), n1.get(k, zero)))
    if rows:
        show = lambda x: "—" if x is None else pct(x)                                                    # noqa: E731
        print("| Kategória | Vlani nákupy | Vlani | Predvlani | Vzor |\n|---|---:|---:|---:|---|")
        for k, a, b, x, y in rows[:args.top]:
            print(f"| {ba.cell(k)} | {num(x['conv'], 1)} → {num(y['conv'], 1)} | {show(a)} | {show(b)} | {season(a, b)} |")
        a, b = next_change(add(c1.values()), add(n1.values())), next_change(add(c2.values()), add(n2.values()))
        print(f"| **Spolu** | {num(add(c1.values())['conv'], 1)} → {num(add(n1.values())['conv'], 1)} | {show(a)} | {show(b)} | {season(a, b)} |")
        print(f"\nPohyb je zmena od {SEASON_CHANGE * 100:.0f} %; kategória pod {SEASON_MIN_CONV} nákupmi v oboch obdobiach sa nehodnotí. "
              "Vzor zahŕňa aj vtedajšie rozpočty a akcie. Dopyt bez vplyvu účtu ukáže sezóna tém v keyword monitore.")
    else:
        print(f"Žiadna kategória nemala v minulých rokoch aspoň {SEASON_MIN_CONV} nákupov v dvoch po sebe idúcich obdobiach.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

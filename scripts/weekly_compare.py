#!/usr/bin/env python3
"""
Týždeň oproti týždňu po kampaniach a konverzie po akciách (Google Ads)
=====================================================================

ÚČEL
    Podklad pre krok 1 weekly checku (operations/playbooks/weekly-check-skill.md): čísla, ktoré sa dovtedy ťahali
    vlastným dotazom na účet.
      1. Účet spolu: posledný týždeň, týždeň pred ním a priemer štyroch týždňov pred nimi.
      2. Kampane: náklady, kliky, konverzie, cena za konverziu alebo ROAS a podiel zobrazení so stratou pre rozpočet
         a hodnotenie, týždeň oproti týždňu. Zmena o viac ako 20 % sa označí len kampani, ktorá za týždeň minula
         aspoň 3-násobok svojho priemerného denného výdavku za 30 dní alebo mala viac ako 10 konverzií (pravidlo
         playbooku proti šumu z malých čísel); pomer (ROAS, cena za konverziu) len nad 10 konverziami.
      3. Kde sú peniaze v ohrození: kampane nad cieľom zoradené podľa nákladov nad cieľ, nie podľa percenta
         (cena za konverziu: náklady − konverzie × cieľ; ROAS: cieľ × náklady − hodnota).
      4. Konverzie po akciách po týždňoch: akcia, ktorá prestala počítať, začala po týždňoch nuly, alebo sa
         zaznamenáva ďalej, no do stĺpca Konverzie už nejde (prepnutá na sekundárnu). Najprv meranie, potom výklad.

    Týždeň = 7 dní končiacich dňom dnes − lag − 1 (posledné 3 dni sa vynechávajú pre dobiehanie konverzií).

    Skript LEN ČÍTA a odporúčania nerobí. Ktorá zložka číslom pohla, povie `performance_drivers.py`.

POUŽITIE
    python3 scripts/weekly_compare.py --client svetloshop
    python3 scripts/weekly_compare.py --client klimaservis --goal-cpa 60
    python3 scripts/weekly_compare.py --customer-id 1234567890 --login-customer-id 1234567890 --metric value

    --client             klient z operations/daily-check-config.json
    --customer-id        účet mimo konfigurácie (s --login-customer-id manažérskeho účtu)
    --end                posledný deň novšieho týždňa (default dnes − lag − 1)
    --lag-days           koľko posledných dní vynechať (default 3, zhodne s core-ppc-reasoning.md)
    --weeks              koľko týždňov ukázať pri konverziách po akciách (default 6: posledný a päť pred ním)
    --goal-roas P        cieľ ROAS účtu v % pre kampane bez vlastného cieľa (z briefu)
    --goal-cpa C         cieľová cena za konverziu účtu pre kampane bez vlastného cieľa (z briefu)
    --metric             auto | value | conv (ako v change_impact.py)
    --top                koľko kampaní vypísať, podľa nákladov oboch týždňov (default 25)

OBMEDZENIA
    - Konverzie sú surové (stĺpec Konverzie), bez prepočtu na dozreté a bez odpočtu mäkkých akcií; to robí
      `performance_drivers.py`. Posledný týždeň môže ešte dobehnúť, hlavne pri dlhom konverznom okne.
    - Podiel zobrazení je za celý týždeň z Googlu; hodnotu pod 10 % a nad 90 % Google uvádza len ako hranicu. PMax ho ráta len
      zo Searchu a Shoppingu.
    - Cieľ kampane: vlastný, inak portfóliový, inak cieľ účtu z prepínača. Cieľ na úrovni skupiny sa nečíta
      (ten vidí `budget_advisor.py`). Brand na cieľový podiel zobrazení sa oproti cieľu návratnosti nehodnotí.
    - Zmenu nastavenia konverznej akcie skript vidí len cez čísla; kto a kedy ju zmenil, hľadaj v logu klienta
      a v nálezoch `CONV_SETTINGS` dennej kontroly.
"""
from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import json
import sys
from collections import defaultdict
from datetime import date, timedelta

FIELDS = ("cost", "clicks", "impr", "conv", "value")
CONTEXT_WEEKS = 4          # priemer štyroch týždňov pred minulým týždňom (playbook, krok 1)
ANOMALY_CHANGE = 0.20      # zmena, od ktorej sa kampaň označí
ANOMALY_SPEND_DAYS = 3     # … ak za týždeň minula aspoň toľkonásobok priemerného denného výdavku za 30 dní
ANOMALY_MIN_CONV = 10      # … alebo mala viac konverzií; pomer (ROAS, cena za konverziu) sa označí len nad týmto počtom
CHANNELS = {"SEARCH": "Search", "SHOPPING": "Shopping", "PERFORMANCE_MAX": "PMax", "DISPLAY": "Display",
            "VIDEO": "Video", "DEMAND_GEN": "Demand Gen", "MULTI_CHANNEL": "App"}
AVG_DAYS = 30
SUM_TOLERANCE = 0.005      # rozdiel súčtu akcií oproti nedelenému súčtu, od ktorého sa vypíše
ACTION_MIN_AVG = 1.0       # akcia „prestala počítať“ len ak mala v priemere aspoň toľko konverzií týždenne
ACTION_MIN_WEEKS = 3       # … a počítala aspoň v toľkých z predchádzajúcich týždňov


# ---------- výpočty (bez API, testované v tests/test_weekly_compare.py) ----------

def week_windows(end: date, weeks: int) -> list[tuple[date, date]]:
    """Sedemdňové okná od najnovšieho po najstaršie; prvé končí dňom `end`."""
    return [(end - timedelta(days=7 * i + 6), end - timedelta(days=7 * i)) for i in range(weeks)]


def window_sum(series: dict[date, dict], start: date, end: date) -> dict:
    total = {k: 0.0 for k in FIELDS}
    for day, m in series.items():
        if start <= day <= end:
            for k in FIELDS:
                total[k] += m.get(k, 0.0)
    return total


def add(a: dict, b: dict) -> dict:
    return {k: a.get(k, 0.0) + b.get(k, 0.0) for k in FIELDS}


def cpa(t: dict) -> float | None:
    """Cena za konverziu zo súčtov; útrata bez konverzie je „bez konverzie“ (None), nie cena 0."""
    return t["cost"] / t["conv"] if t["conv"] > 0 else None


def roas(t: dict) -> float | None:
    return t["value"] / t["cost"] if t["cost"] > 0 else None


def change(now: float | None, before: float | None) -> float | None:
    """Zmena ako podiel (0,2 = +20 %); None, keď chýba jedna zo strán alebo je základ nula."""
    if now is None or before is None or before == 0:
        return None
    return (now - before) / before


def anomaly(now: dict, before: dict, avg_daily_cost: float, has_value: bool) -> list[str]:
    """Metriky kampane so zmenou nad 20 %, ak kampaň prejde prahom objemu; inak prázdny zoznam."""
    big_spend = avg_daily_cost > 0 and max(now["cost"], before["cost"]) >= ANOMALY_SPEND_DAYS * avg_daily_cost
    if not big_spend and max(now["conv"], before["conv"]) <= ANOMALY_MIN_CONV:
        return []
    pairs = [("náklady", now["cost"], before["cost"]), ("kliky", now["clicks"], before["clicks"]),
             ("konverzie", now["conv"], before["conv"])]
    # Pomer (ROAS, cena za konverziu) pri pár konverziách pohne jedna objednávka: označí sa len nad prahom konverzií.
    if max(now["conv"], before["conv"]) > ANOMALY_MIN_CONV:
        pairs.append(("ROAS", roas(now), roas(before)) if has_value else ("cena za konverziu", cpa(now), cpa(before)))
    return [name for name, a, b in pairs if (ch := change(a, b)) is not None and abs(ch) > ANOMALY_CHANGE]


def over_target(t: dict, kind: str | None, target: float | None) -> float | None:
    """Náklady nad cieľ v mene účtu (kladné = nad cieľom). `kind`: "cpa" (cieľ v mene) alebo "roas" (podiel, 4,5).

    Cena za konverziu: náklady − konverzie × cieľ. ROAS: cieľ × náklady − hodnota (koľko hodnoty chýba do cieľa)."""
    if not target or kind not in ("cpa", "roas") or t["cost"] <= 0:
        return None
    return t["cost"] - t["conv"] * target if kind == "cpa" else target * t["cost"] - t["value"]


def action_flag(counted: list[float], recorded: list[float]) -> str:
    """Príznak akcie z týždenných radov od najnovšieho týždňa: `counted` = Konverzie, `recorded` = Všetky konverzie."""
    if len(counted) < 2:
        return ""
    now, prior = counted[0], counted[1:]
    active = [x for x in prior if x > 0]
    if now == 0 and len(active) >= min(ACTION_MIN_WEEKS, len(prior)) and sum(prior) / len(prior) >= ACTION_MIN_AVG:
        if recorded and recorded[0] > 0:
            return "zaznamenáva sa, do Konverzií nejde (sekundárna?)"
        return "prestala počítať"
    if now > 0 and not active:
        return f"začala po {len(prior)} týždňoch nuly"
    return ""


def sum_gap(parts: float, whole: float) -> float | None:
    """Rozdiel súčtu delených riadkov oproti nedelenému súčtu ako podiel; None, keď je v tolerancii."""
    if whole == 0:
        return None if abs(parts) < 0.01 else float("inf")
    gap = (parts - whole) / whole
    return gap if abs(gap) > SUM_TOLERANCE else None


# ---------- čítanie dát ----------

def fetch_daily(ga, customer_id: str, start: date, end: date, prefix: str | None) -> tuple[dict, dict]:
    """Denné čísla po kampaniach: (daily[kampaň][deň], meta[kampaň] = názov a kanál)."""
    query = f"""
        SELECT campaign.id, campaign.name, campaign.advertising_channel_type, segments.date, metrics.cost_micros,
               metrics.clicks, metrics.impressions, metrics.conversions, metrics.conversions_value
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.experiment_type = 'BASE'
    """
    daily: dict[str, dict[date, dict]] = defaultdict(dict)
    meta: dict[str, dict] = {}
    for row in ga.search(customer_id=customer_id, query=query):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        cid = str(row.campaign.id)
        meta[cid] = {"name": row.campaign.name, "channel": row.campaign.advertising_channel_type.name}
        daily[cid][date.fromisoformat(row.segments.date)] = {
            "cost": row.metrics.cost_micros / 1e6, "clicks": float(row.metrics.clicks),
            "impr": float(row.metrics.impressions), "conv": row.metrics.conversions,
            "value": row.metrics.conversions_value}
    return daily, meta


def fetch_actions(ga, customer_id: str, start: date, end: date, prefix: str | None) -> dict[tuple[str, str], dict]:
    """Konverzie po akciách a dňoch: {(akcia, kategória): {deň: {"conv", "value", "all"}}}.

    Z kampaní, nie z účtu, aby platil prefix kampaní účtu zdieľaného s inými projektmi."""
    query = f"""
        SELECT campaign.id, campaign.name, segments.conversion_action_name, segments.conversion_action_category,
               segments.date, metrics.conversions, metrics.conversions_value, metrics.all_conversions
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.experiment_type = 'BASE'
    """
    out: dict[tuple[str, str], dict] = defaultdict(lambda: defaultdict(lambda: {"conv": 0.0, "value": 0.0, "all": 0.0}))
    for row in ga.search(customer_id=customer_id, query=query):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        key = (row.segments.conversion_action_name, row.segments.conversion_action_category.name)
        cell = out[key][date.fromisoformat(row.segments.date)]
        cell["conv"] += row.metrics.conversions
        cell["value"] += row.metrics.conversions_value
        cell["all"] += row.metrics.all_conversions
    return out


# ---------- výpis ----------

def main() -> int:
    parser = argparse.ArgumentParser(description="Týždeň oproti týždňu po kampaniach a konverzie po akciách")
    parser.add_argument("--client")
    parser.add_argument("--customer-id")
    parser.add_argument("--login-customer-id")
    parser.add_argument("--end", type=date.fromisoformat)
    parser.add_argument("--lag-days", type=int, default=3)
    parser.add_argument("--weeks", type=int, default=6)
    parser.add_argument("--goal-roas", type=float)
    parser.add_argument("--goal-cpa", type=float)
    parser.add_argument("--metric", choices=["auto", "value", "conv"], default="auto")
    parser.add_argument("--top", type=int, default=25)
    args = parser.parse_args()
    if bool(args.client) == bool(args.customer_id):
        print("Zadaj --client (klient z konfigurácie), alebo --customer-id (účet mimo nej).")
        return 1
    if not 2 <= args.weeks <= 12 or not 0 <= args.lag_days <= 30:
        print("--weeks je 2 až 12, --lag-days 0 až 30.")
        return 1

    import budget_advisor as ba   # klient API, ciele kampaní a portfólií, podiel zobrazení, formát čísel
    import change_impact          # voľba metriky účtu

    if args.client:
        with open(ba.CONFIG_PATH, encoding="utf-8") as fh:
            accounts = [a for a in json.load(fh)["accounts"] if a["client"] == args.client]
        if not accounts:
            print(f"Klient '{args.client}' nie je v konfigurácii; účet mimo nej zadaj cez --customer-id.")
            return 1
        account = accounts[0]
    else:
        account = {"name": f"Účet {args.customer_id}", "customer_id": args.customer_id.replace("-", ""),
                   "login_customer_id": args.login_customer_id or os.environ.get("GOOGLE_ADS_CUSTOMER_ID", "")}
    customer_id, prefix = str(account["customer_id"]), account.get("campaign_prefix")
    login = str(args.login_customer_id or account.get("login_customer_id") or os.environ.get("GOOGLE_ADS_CUSTOMER_ID", ""))
    ga = ba.build_client(login).get_service("GoogleAdsService")
    currency = next(iter(ga.search(
        customer_id=customer_id, query="SELECT customer.currency_code FROM customer"))).customer.currency_code

    today = date.today()
    end = args.end or today - timedelta(days=args.lag_days + 1)
    n_windows = max(args.weeks, CONTEXT_WEEKS + 2)
    windows = week_windows(end, n_windows)
    (a_start, a_end), (b_start, b_end) = windows[0], windows[1]
    first_day = min(windows[-1][0], end - timedelta(days=AVG_DAYS - 1))

    daily, meta = fetch_daily(ga, customer_id, first_day, end, prefix)
    actions = fetch_actions(ga, customer_id, windows[args.weeks - 1][0], end, prefix)
    share_a = ba.fetch_impression_share(ga, customer_id, a_start, a_end)
    share_b = ba.fetch_impression_share(ga, customer_id, b_start, b_end)
    settings = ba.fetch_campaigns(ga, customer_id, prefix)
    portfolios = ba.fetch_portfolios(ga, customer_id)

    zero = {k: 0.0 for k in FIELDS}
    camp = {cid: [window_sum(s, w0, w1) for w0, w1 in windows] for cid, s in daily.items()}
    acct = [zero] * n_windows
    for sums in camp.values():
        acct = [add(x, y) for x, y in zip(acct, sums)]
    now, before = acct[0], acct[1]
    ctx = {k: sum(w[k] for w in acct[2:2 + CONTEXT_WEEKS]) / CONTEXT_WEEKS for k in FIELDS}
    has_value, metric_source = change_impact.value_metric(
        account, sum(w["value"] for w in acct), sum(w["cost"] for w in acct), args.metric)

    num, pct = ba.sk_num, ba.sk_pct
    money = lambda x: "—" if x is None else f"{num(x, 2)}"                       # noqa: E731
    ratio = (lambda t: "—" if roas(t) is None else f"{num(roas(t) * 100)} %") if has_value else \
            (lambda t: "bez konverzie" if cpa(t) is None and t["cost"] > 0 else money(cpa(t)))
    ratio_val = roas if has_value else cpa
    ratio_name = "ROAS" if has_value else "Cena za konverziu"
    share = lambda x: "—" if not x else ("< 10 %" if x < 0.1 else "> 90 %" if x > 0.9 else pct(x, signed=False))   # noqa: E731

    print(f"# {account['name']} — týždeň oproti týždňu\n")
    print(f"Beh {today.isoformat()} · posledný týždeň {a_start.isoformat()} až {a_end.isoformat()} · minulý "
          f"{b_start.isoformat()} až {b_end.isoformat()} · vynechané posledné dni: {args.lag_days} · mena {currency} · "
          f"hodnotené cez {'hodnotu konverzií a ROAS' if has_value else 'počet konverzií a cenu za konverziu'} "
          f"({metric_source})" + (f" · len kampane s prefixom „{prefix}“" if prefix else "") + "\n")
    if not camp:
        print("V týchto týždňoch nemá účet žiadne kampane s číslami.")
        return 0

    # --- 1. účet spolu
    print("## 1. Účet spolu\n")
    print(f"| Metrika | Posledný týždeň | Minulý týždeň | Zmena | Priemer {CONTEXT_WEEKS} týždňov pred tým | Oproti priemeru |")
    print("|---|---:|---:|---:|---:|---:|")
    rows = [("Náklady", "cost", 2), ("Kliky", "clicks", 0), ("Zobrazenia", "impr", 0), ("Konverzie", "conv", 1)]
    if has_value:
        rows.append(("Hodnota konverzií", "value", 2))
    for label, key, dec in rows:
        print(f"| {label} | {num(now[key], dec)} | {num(before[key], dec)} | {pct(change(now[key], before[key]))} "
              f"| {num(ctx[key], dec)} | {pct(change(now[key], ctx[key]))} |")
    print(f"| {ratio_name} | {ratio(now)} | {ratio(before)} | {pct(change(ratio_val(now), ratio_val(before)))} "
          f"| {ratio(ctx)} | {pct(change(ratio_val(now), ratio_val(ctx)))} |")
    print("\nPomery sú zo súčtov týždňa. Konverzie posledného týždňa môžu ešte dobehnúť; jeden slabý týždeň oproti "
          "silnému minulému nie je trend, rozhoduje poloha voči priemeru.")

    # --- 2. kampane
    avg_start = end - timedelta(days=AVG_DAYS - 1)
    order = sorted(camp, key=lambda c: -(camp[c][0]["cost"] + camp[c][1]["cost"]))
    order = [c for c in order if camp[c][0]["impr"] + camp[c][1]["impr"] > 0]
    print("\n## 2. Kampane\n")
    print(f"| Kampaň | Kanál | Náklady | Kliky | Konverzie | {ratio_name} | Podiel zobrazení | Strata rozpočet "
          "| Strata hodnotenie | Označené |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---|")
    flagged = 0
    for cid in order[:args.top]:
        x, y = camp[cid][1], camp[cid][0]          # x = minulý, y = posledný
        avg_daily = window_sum(daily[cid], avg_start, end)["cost"] / AVG_DAYS
        marks = anomaly(y, x, avg_daily, has_value)
        flagged += bool(marks)
        sa, sb = share_a.get(cid, {}), share_b.get(cid, {})
        arrow = lambda p, q: f"{p} → {q}"                                           # noqa: E731
        print(f"| {ba.cell(meta[cid]['name'])} | {CHANNELS.get(meta[cid]['channel'], meta[cid]['channel'])} "
              f"| {arrow(num(x['cost'], 2), num(y['cost'], 2))} ({pct(change(y['cost'], x['cost']))}) "
              f"| {arrow(num(x['clicks']), num(y['clicks']))} | {arrow(num(x['conv'], 1), num(y['conv'], 1))} "
              f"| {arrow(ratio(x), ratio(y))} | {arrow(share(sb.get('share')), share(sa.get('share')))} "
              f"| {arrow(share(sb.get('lost_budget')), share(sa.get('lost_budget')))} "
              f"| {arrow(share(sb.get('lost_rank')), share(sa.get('lost_rank')))} | {', '.join(marks) or '—'} |")
    rest = order[args.top:]
    if rest:
        print(f"\nOstatné kampane: {len(rest)}, náklady posledný týždeň spolu "
              f"{num(sum(camp[c][0]['cost'] for c in rest), 2)} {currency}.")
    print(f"\nHodnoty sú minulý → posledný týždeň. Označená je zmena nad {ANOMALY_CHANGE * 100:.0f} % pri kampani, ktorá "
          f"za týždeň minula aspoň {ANOMALY_SPEND_DAYS}× svoj priemerný denný výdavok za {AVG_DAYS} dní alebo mala "
          f"viac ako {ANOMALY_MIN_CONV} konverzií; {ratio_name.lower() if not has_value else ratio_name} sa označí "
          f"len nad {ANOMALY_MIN_CONV} konverziami. Označených kampaní: {flagged}. Podiel zobrazení je za celý týždeň "
          "(PMax len Search a Shopping).")

    # --- 3. náklady nad cieľ
    goal_kind = "roas" if args.goal_roas else "cpa" if args.goal_cpa else None
    goal = args.goal_roas / 100 if args.goal_roas else args.goal_cpa
    risk, no_target = [], 0
    for cid in order:
        s = settings.get(cid)
        if s and s.get("brand_tis"):
            continue
        kind, target, source = (s or {}).get("target_kind"), (s or {}).get("target"), "kampaň"
        if not target and s and s.get("portfolio") in portfolios and portfolios[s["portfolio"]]["target"]:
            p = portfolios[s["portfolio"]]
            kind, target, source = p["target_kind"], p["target"], f"portfólio {p['name']}"
        if not target and goal:
            kind, target, source = goal_kind, goal, "cieľ účtu"
        if not target:
            no_target += camp[cid][0]["cost"] > 0
            continue
        over = over_target(camp[cid][0], kind, target)
        if over is not None and over > 0:
            risk.append((over, cid, kind, target, source))
    print("\n## 3. Kde sú peniaze v ohrození (posledný týždeň)\n")
    if risk:
        print("| Kampaň | Cieľ | Zdroj cieľa | Dosiahnuté | Náklady | Nad cieľ |")
        print("|---|---:|---|---:|---:|---:|")
        for over, cid, kind, target, source in sorted(risk, reverse=True):
            t = camp[cid][0]
            got = ("bez konverzie" if cpa(t) is None else money(cpa(t))) if kind == "cpa" else f"{num((roas(t) or 0) * 100)} %"
            goal_text = money(target) if kind == "cpa" else f"{num(target * 100)} %"
            print(f"| {ba.cell(meta[cid]['name'])} | {goal_text} | {ba.cell(source)} | {got} | {num(t['cost'], 2)} "
                  f"| {num(over, 2)} {currency} |")
        print("\nZoradené podľa sumy, nie percenta. Pri cene za konverziu sú to náklady nad konverzie × cieľ, pri "
              "ROAS hodnota, ktorá do cieľa chýba. Týždeň je krátke okno: pri pár konverziách rozhoduje náhoda "
              "a posledné dni ešte dobiehajú; verdikt dá `budget_advisor.py` za 30 dní.")
    else:
        print("Žiadna kampaň s cieľom nie je za posledný týždeň nad ním.")
    if no_target:
        print(f"\nKampane s nákladmi bez cieľa: {no_target}. Cieľ účtu z briefu zadaj cez `--goal-roas` alebo "
              "`--goal-cpa`; cieľ na úrovni skupiny sa tu nečíta.")

    # --- 4. konverzie po akciách
    shown = windows[:args.weeks]
    print(f"\n## 4. Konverzie po akciách ({args.weeks} týždňov, najnovší vľavo)\n")
    heads = " | ".join(f"{w0.strftime('%-d. %-m.')}–{w1.strftime('%-d. %-m.')}" for w0, w1 in shown)
    print(f"| Akcia | Kategória | {heads} | Príznak |")
    print("|---|---|" + "---:|" * len(shown) + "---|")
    table, part_conv, part_value = [], [0.0] * len(shown), [0.0] * len(shown)
    for (name, category), days in actions.items():
        counted, recorded, values = [], [], []
        for w0, w1 in shown:
            cells = [m for d, m in days.items() if w0 <= d <= w1]
            counted.append(sum(m["conv"] for m in cells))
            recorded.append(sum(m["all"] for m in cells))
            values.append(sum(m["value"] for m in cells))
        part_conv = [p + c for p, c in zip(part_conv, counted)]
        part_value = [p + v for p, v in zip(part_value, values)]
        table.append((name, category, counted, recorded, action_flag(counted, recorded)))
    table.sort(key=lambda r: (-sum(r[2]), -sum(r[3]), r[0]))
    for name, category, counted, recorded, flag in table:
        cells = " | ".join(num(c, 1) if c or not r else f"0 (všetky {num(r, 1)})" for c, r in zip(counted, recorded))
        print(f"| {ba.cell(name)} | {category} | {cells} | {flag or '—'} |")
    if not table:
        print("| (žiadna akcia s konverziou) | | " + " | ".join("0" for _ in shown) + " | — |")
    print("\nČíslo je stĺpec Konverzie (akcie, na ktoré kampane optimalizujú). „0 (všetky N)“ znamená, že akcia sa "
          "zaznamenáva, ale do Konverzií sa nepočíta. Akcia s príznakom vysvetlí skok alebo prepad konverzií skôr "
          "než zmena ponúk; kto a kedy nastavenie zmenil, over v logu klienta.")
    gaps = []
    for i, (w0, w1) in enumerate(shown):
        g = sum_gap(part_conv[i], acct[i]["conv"])
        if g is not None:
            gaps.append(f"{w0.strftime('%-d. %-m.')}–{w1.strftime('%-d. %-m.')}: akcie {num(part_conv[i], 1)}, "
                        f"kampane {num(acct[i]['conv'], 1)}")
    if gaps:
        print("\n**Kontrola súčtu nesedí:** súčet konverzií po akciách sa líši od nedeleného súčtu kampaní ("
              + "; ".join(gaps) + "). Čísla po akciách ber s rezervou.")
    else:
        print("\nKontrola súčtu: konverzie po akciách sedia s nedeleným súčtom kampaní vo všetkých týždňoch.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

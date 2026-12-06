#!/usr/bin/env python3
"""
ÚČEL
    Vlastné monitory dennej kontroly: kontroly zadané záznamom v operations/custom-monitors.json, nie kódom.
    Používateľ opíše monitor vetou („každý deň mi povedz, keď kampaň minie včera nad 300 € bez konverzie“), Claude ho
    cez command /vlastny-monitor preloží na záznam, pustí skúšobný beh nad reálnymi účtami (aj spätne za N dní)
    a po súhlase ho zapne. Denná kontrola (scripts/daily_check.py) potom zapnuté monitory vyhodnotí pri každom
    účte a nálezy dá do reportu ako typ `MONITOR <id>`.

    Monitor beží v dennej
    kontrole (raz denne, ten istý report, notifikácia a e-mail), nie ako samostatná úloha.

    Skript LEN ČÍTA (GoogleAdsService.search). Zdroj dát v1: Google Ads API. GA4 a Merchant Center zatiaľ nie.

POUŽITIE
    python3 scripts/custom_monitors.py list                         # monitory a ich stav
    python3 scripts/custom_monitors.py validate [--file F]          # kontrola formátu (bez API)
    python3 scripts/custom_monitors.py test <id> [--client K] [--date YYYY-MM-DD] [--backtest N] [--file F]
        skúšobný beh jedného monitora (aj vypnutého) nad účtami, na ktoré platí; --backtest N vyhodnotí aj
        N predošlých dní a povie, ako často by sa ozval. Nič nezapisuje.

FORMÁT MONITORA (operations/custom-monitors.json, pole "monitors")
    id               malé písmená, číslice a pomlčky; v reporte ako `MONITOR <id>`
    name             čo monitor stráži, jednou vetou (hlavička nálezu)
    sentence         pôvodné zadanie od používateľa (záznam, nevyhodnocuje sa)
    enabled          true / false; denná kontrola berie len zapnuté, test aj vypnuté
    created, author  kedy a kto ho zadal
    accounts         "*" alebo zoznam klientov z daily-check-config.json
    only_metric      voliteľné: "value" (e-shopy) alebo "conv" (lead gen), podľa poľa metric účtu
    exclude_accounts voliteľné: klienti, pri ktorých sa nevyhodnocuje
    resource         GAQL zdroj: campaign, ad_group, keyword_view, search_term_view, ad_group_ad,
                     shopping_performance_view, asset_group, customer…
    dimensions       polia, podľa ktorých sa riadky rozlišujú a ktoré sa ukážu v náleze (napr. ["campaign.name"])
    where            voliteľné: zoznam GAQL podmienok (napr. "campaign.status = 'ENABLED'"); dátum dopĺňa skript
                     a pri zdrojoch s kampaňou aj campaign.experiment_type = 'BASE' (vypne "base_only": false)
    window_days      okno v dňoch končiace vyhodnocovaným dňom (1 = len včerajšok)
    compare_previous voliteľné: true sprístupní <metrika>_prev a <metrika>_change_pct (rovnako dlhé okno pred ním)
    conditions       všetky musia platiť: {"metric": "cost", "op": ">=", "value": 300}
                     op: >= > <= < == !=; value číslo alebo {"account": "cpa", "mult": 3} (násobok hodnoty
                     účtu za to isté okno). Peňažné hodnoty sú v EUR a pri účtoch v CZK/HUF sa prepočítajú
                     kurzom z thresholds.currency_factors.
    severity         KRITICKÉ (pošle e-mail), VYSOKÉ (notifikácia), STREDNÉ, INFO; predvolene STREDNÉ
    sort             metrika na zoradenie nálezov (zostupne), predvolene cost
    max_rows         najviac nálezov za účet, predvolene 5; zvyšok jedným riadkom
    advice           čo robiť pri náleze (pripojí sa k textu)

    Metriky: cost, clicks, impressions, conversions, conversions_value, all_conversions,
    view_through_conversions (sčítavajú sa po dňoch) a odvodené cpa, roas (v %, ako cieľ tROAS), ctr (%),
    cpc, conv_rate (%), cpm. Metriky, ktoré sa sčítať nedajú (podiel zobrazení, Quality Score), v1 nepozná.
    Konverzie posledných dní dobiehajú (oneskorené konverzie): okno 1 deň pri konverziách je citlivé na šum.
    Deň bez riadka je nula. Riadok, ktorý v celom dotazovanom období (okno, pri compare_previous aj predošlé, pri
    teste aj spätné dni) nemal zobrazenia ani náklady, API nevráti: úplný výpadok stráž cez compare_previous.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import json
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MONITORS_PATH = ROOT / "operations" / "custom-monitors.json"

SEVERITIES = ("KRITICKÉ", "VYSOKÉ", "STREDNÉ", "INFO")
OPS = {
    ">=": lambda a, b: a >= b - 1e-9,
    ">": lambda a, b: a > b + 1e-9,
    "<=": lambda a, b: a <= b + 1e-9,
    "<": lambda a, b: a < b - 1e-9,
    "==": lambda a, b: abs(a - b) <= 1e-9,
    "!=": lambda a, b: abs(a - b) > 1e-9,
}
# Metriky, ktoré sa dajú sčítať po dňoch: názov → pole GAQL (cost v mikrojednotkách).
BASE_METRICS = {
    "cost": "metrics.cost_micros",
    "clicks": "metrics.clicks",
    "impressions": "metrics.impressions",
    "conversions": "metrics.conversions",
    "conversions_value": "metrics.conversions_value",
    "all_conversions": "metrics.all_conversions",
    "view_through_conversions": "metrics.view_through_conversions",
}
# Vždy sa ťahajú (text nálezu); ostatné len keď ich monitor použije.
DEFAULT_METRICS = ("cost", "clicks", "impressions", "conversions", "conversions_value")
DERIVED = {
    "cpa": lambda m: m["cost"] / m["conversions"] if m.get("conversions") else None,
    "roas": lambda m: m["conversions_value"] / m["cost"] * 100 if m.get("cost") else None,
    "ctr": lambda m: m["clicks"] / m["impressions"] * 100 if m.get("impressions") else None,
    "cpc": lambda m: m["cost"] / m["clicks"] if m.get("clicks") else None,
    "conv_rate": lambda m: m["conversions"] / m["clicks"] * 100 if m.get("clicks") else None,
    "cpm": lambda m: m["cost"] / m["impressions"] * 1000 if m.get("impressions") else None,
}
DERIVED_NEEDS = {"cpa": ("cost", "conversions"), "roas": ("cost", "conversions_value"),
                 "ctr": ("clicks", "impressions"), "cpc": ("cost", "clicks"),
                 "conv_rate": ("conversions", "clicks"), "cpm": ("cost", "impressions")}
MONEY = {"cost", "cpa", "cpc", "cpm", "conversions_value"}
PERCENT = {"roas", "ctr", "conv_rate"}
COUNTS = {"clicks", "impressions"}
# Zdroje bez väzby na kampaň: experiment_type sa k nim pridať nedá.
NO_CAMPAIGN_RESOURCES = {"customer"}

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,60}$")
FIELD_RE = re.compile(r"^[a-z_]+(\.[a-z_]+)+$")


# ---------------------------------------------------------------------------------------------- konfigurácia

def load_monitors(path: Path | None = None) -> list[dict]:
    path = path or MONITORS_PATH   # modulová premenná až pri volaní (testy ju podstrčia)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    return data.get("monitors", [])


def base_name(metric: str) -> str:
    """cost_prev → cost, cpa_change_pct → cpa."""
    for suffix in ("_change_pct", "_prev"):
        if metric.endswith(suffix):
            return metric[: -len(suffix)]
    return metric


def metric_known(metric: str, compare: bool) -> bool:
    base = base_name(metric)
    if base != metric and not compare:
        return False
    return base in BASE_METRICS or base in DERIVED


def validate(monitors: list[dict], clients: set[str] | None = None) -> list[str]:
    """Zoznam chýb formátu (prázdny = v poriadku). clients: známi klienti z daily-check-config.json."""
    errors = []
    seen = set()
    for i, m in enumerate(monitors):
        where = f"monitor #{i + 1} ({m.get('id', '?')})"
        mid = m.get("id", "")
        if not ID_RE.match(str(mid)):
            errors.append(f"{where}: id musí byť malé písmená, číslice a pomlčky (2–61 znakov)")
        if mid in seen:
            errors.append(f"{where}: id je duplicitné")
        seen.add(mid)
        if not m.get("name"):
            errors.append(f"{where}: chýba name")
        if not isinstance(m.get("enabled"), bool):
            errors.append(f"{where}: enabled musí byť true alebo false")
        accounts = m.get("accounts", "*")
        if accounts != "*":
            if not isinstance(accounts, list) or not accounts:
                errors.append(f"{where}: accounts musí byť \"*\" alebo neprázdny zoznam klientov")
            elif clients is not None:
                unknown = [a for a in accounts if a not in clients]
                if unknown:
                    errors.append(f"{where}: neznámi klienti v accounts: {', '.join(unknown)}")
        if clients is not None:
            unknown = [a for a in m.get("exclude_accounts", []) if a not in clients]
            if unknown:
                errors.append(f"{where}: neznámi klienti v exclude_accounts: {', '.join(unknown)}")
        if m.get("only_metric") not in (None, "value", "conv"):
            errors.append(f"{where}: only_metric je \"value\" alebo \"conv\"")
        if not re.match(r"^[a-z_]+$", str(m.get("resource", ""))):
            errors.append(f"{where}: resource musí byť názov zdroja GAQL (napr. campaign)")
        dims = m.get("dimensions", [])
        if not isinstance(dims, list) or not dims or not all(isinstance(d, str) and FIELD_RE.match(d) for d in dims):
            errors.append(f"{where}: dimensions musí byť neprázdny zoznam polí (napr. [\"campaign.name\"])")
        for cond in m.get("where", []):
            if not isinstance(cond, str) or "segments.date" in cond or ";" in cond:
                errors.append(f"{where}: podmienka where „{cond}“ (dátum dopĺňa skript, bez bodkočiarky)")
        wd = m.get("window_days")
        if not isinstance(wd, int) or not 1 <= wd <= 90:
            errors.append(f"{where}: window_days musí byť celé číslo 1–90")
        compare = bool(m.get("compare_previous"))
        conds = m.get("conditions", [])
        if not conds:
            errors.append(f"{where}: chýbajú conditions")
        for c in conds:
            metric = c.get("metric", "")
            if not metric_known(metric, compare):
                hint = " (_prev a _change_pct potrebujú compare_previous: true)" if base_name(metric) != metric else ""
                errors.append(f"{where}: neznáma metrika „{metric}“{hint}")
            if c.get("op") not in OPS:
                errors.append(f"{where}: op „{c.get('op')}“ (povolené {' '.join(OPS)})")
            value = c.get("value")
            if isinstance(value, dict):
                if value.get("account") not in {**BASE_METRICS, **DERIVED} or \
                        not isinstance(value.get("mult"), (int, float)):
                    errors.append(f"{where}: value ako {{\"account\": <metrika>, \"mult\": <číslo>}}")
            elif not isinstance(value, (int, float)) or isinstance(value, bool):
                errors.append(f"{where}: value musí byť číslo alebo {{\"account\": …, \"mult\": …}}")
        if m.get("severity", "STREDNÉ") not in SEVERITIES:
            errors.append(f"{where}: severity je jedna z {', '.join(SEVERITIES)}")
        if not metric_known(m.get("sort", "cost"), compare):
            errors.append(f"{where}: sort „{m.get('sort')}“ nie je známa metrika")
        mr = m.get("max_rows", 5)
        if not isinstance(mr, int) or not 1 <= mr <= 50:
            errors.append(f"{where}: max_rows musí byť 1–50")
    return errors


def applies_to(monitor: dict, account: dict) -> bool:
    accounts = monitor.get("accounts", "*")
    if accounts != "*" and account["client"] not in accounts:
        return False
    if account["client"] in monitor.get("exclude_accounts", []):
        return False
    if monitor.get("only_metric") and account.get("metric") != monitor["only_metric"]:
        return False
    return True


# ---------------------------------------------------------------------------------------------- dotaz

def needed_metrics(monitor: dict) -> list[str]:
    used = set(DEFAULT_METRICS)
    names = [c["metric"] for c in monitor.get("conditions", [])] + [monitor.get("sort", "cost")]
    names += [c["value"]["account"] for c in monitor.get("conditions", []) if isinstance(c.get("value"), dict)]
    for name in names:
        base = base_name(name)
        if base in BASE_METRICS:
            used.add(base)
        used.update(DERIVED_NEEDS.get(base, ()))
    return [m for m in BASE_METRICS if m in used]


def build_query(monitor: dict, start: date, end: date, need_campaign_name: bool = False) -> str:
    dims = list(monitor["dimensions"])
    if need_campaign_name and "campaign.name" not in dims and monitor["resource"] not in NO_CAMPAIGN_RESOURCES:
        dims.append("campaign.name")
    fields = dims + ["segments.date"] + [BASE_METRICS[m] for m in needed_metrics(monitor)]
    where = [f"segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'"]
    if monitor.get("base_only", True) and monitor["resource"] not in NO_CAMPAIGN_RESOURCES:
        where.append("campaign.experiment_type = 'BASE'")
    where += list(monitor.get("where", []))
    return f"SELECT {', '.join(fields)} FROM {monitor['resource']} WHERE {' AND '.join(where)}"


def field_value(row, path: str):
    """Hodnota poľa z riadku podľa cesty (campaign.name); enum ako názov. proto-plus premenúva type → type_."""
    obj = row
    for part in path.split("."):
        try:
            obj = getattr(obj, part)
        except AttributeError:
            obj = getattr(obj, part + "_")
    return obj.name if hasattr(obj, "name") and not isinstance(obj, str) and hasattr(obj, "value") else obj


def collect(rows, monitor: dict, prefix: str | None = None) -> tuple[dict, dict]:
    """Riadky dotazu → ({kľúč: {deň: {metrika: hodnota}}}, {kľúč: {pole: hodnota}}). Kľúč = hodnoty dimensions.
    prefix: zdieľaný účet (campaign_prefix), riadky iných kampaní sa vynechajú."""
    metrics = needed_metrics(monitor)
    daily: dict = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    labels: dict = {}
    for row in rows:
        if prefix and not str(field_value(row, "campaign.name")).startswith(prefix):
            continue
        dims = {d: field_value(row, d) for d in monitor["dimensions"]}
        key = tuple(str(v) for v in dims.values())
        labels[key] = dims
        day = datetime.strptime(row.segments.date, "%Y-%m-%d").date()
        for m in metrics:
            value = field_value(row, BASE_METRICS[m])
            daily[key][day][m] += value / 1e6 if m == "cost" else float(value)
    return daily, labels


def window_metrics(days: dict, end: date, length: int, base: tuple | list = DEFAULT_METRICS) -> dict:
    """Súčty základných metrík za okno `length` dní končiace `end` a odvodené metriky. Metriky z `base` začínajú
    nulou: deň bez riadka z API je nula, nie neznáma hodnota, inak pokles 100 → 0 nedá nález (kontrola
    19. 11. 2026, bod 2). Odvodené pomery bez menovateľa ostanú None."""
    out: dict = {m: 0.0 for m in base}
    for i in range(length):
        for m, v in days.get(end - timedelta(days=i), {}).items():
            out[m] = out.get(m, 0.0) + v
    for name, fn in DERIVED.items():
        out[name] = fn(out)
    return out


def with_previous(now: dict, prev: dict) -> dict:
    full = dict(now)
    for m in list(BASE_METRICS) + list(DERIVED):
        p = prev.get(m)
        full[f"{m}_prev"] = p
        n = now.get(m)
        full[f"{m}_change_pct"] = (n - p) / p * 100 if n is not None and p else None
    return full


def account_totals(daily: dict, end: date, length: int, base: tuple | list = DEFAULT_METRICS) -> dict:
    """Hodnoty účtu za okno: súčet všetkých riadkov (zo samostatného dotazu na kampane)."""
    merged: dict = defaultdict(lambda: defaultdict(float))
    for days in daily.values():
        for d, vals in days.items():
            for m, v in vals.items():
                merged[d][m] += v
    return window_metrics(merged, end, length, base)


def condition_holds(cond: dict, values: dict, account: dict | None, factor: float) -> bool:
    value = values.get(cond["metric"])
    if value is None:
        return False
    target = cond["value"]
    if isinstance(target, dict):
        ref = (account or {}).get(target["account"])
        if ref is None:
            return False
        target = ref * target["mult"]
    elif base_name(cond["metric"]) in MONEY and not cond["metric"].endswith("_change_pct"):
        target = target * factor
    return OPS[cond["op"]](value, target)


def evaluate(monitor: dict, daily: dict, labels: dict, end: date, factor: float = 1.0,
             account_daily: dict | None = None) -> list[dict]:
    """Nálezy monitora za deň `end`: [{"labels", "values", "account"}], zoradené podľa sort zostupne."""
    length = monitor["window_days"]
    compare = bool(monitor.get("compare_previous"))
    base = needed_metrics(monitor)
    acc = account_totals(account_daily, end, length, base) if account_daily is not None else None
    hits = []
    for key, days in daily.items():
        values = window_metrics(days, end, length, base)
        if compare:
            values = with_previous(values, window_metrics(days, end - timedelta(days=length), length, base))
        if all(condition_holds(c, values, acc, factor) for c in monitor["conditions"]):
            hits.append({"key": key, "labels": labels[key], "values": values, "account": acc})
    sort = monitor.get("sort", "cost")
    hits.sort(key=lambda h: h["values"].get(sort) if h["values"].get(sort) is not None else float("-inf"),
              reverse=True)
    return hits


# ---------------------------------------------------------------------------------------------- text nálezu

def sk_count(n: int, one: str, few: str, many: str) -> str:
    """1 riadok, 2–4 riadky, 5+ riadkov (rovnako ako daily_check.sk_count)."""
    return f"{n} {one if n == 1 else few if 2 <= n <= 4 else many}"


def fmt(metric: str, value, currency: str) -> str:
    if value is None:
        return "—"
    base = base_name(metric)
    if metric.endswith("_change_pct"):
        return f"{value:+.0f} %"
    if base in MONEY:
        return f"{value:.2f} {currency}"
    if base in PERCENT:
        return f"{value:.1f} %"
    if base in COUNTS:
        return f"{value:.0f}"
    return f"{value:.1f}"


LABELS = {"cost": "útrata", "clicks": "kliky", "impressions": "zobrazenia", "conversions": "konverzie",
          "conversions_value": "hodnota konverzií", "all_conversions": "všetky konverzie",
          "view_through_conversions": "konverzie po zobrazení", "cpa": "cena za konverziu", "roas": "ROAS",
          "ctr": "CTR", "cpc": "CPC", "conv_rate": "miera konverzie", "cpm": "CPM"}


def label(metric: str) -> str:
    base = base_name(metric)
    name = LABELS.get(base, base)
    if metric.endswith("_prev"):
        return f"{name} predtým"
    if metric.endswith("_change_pct"):
        return f"zmena {name}"
    return name


def hit_message(monitor: dict, hit: dict, currency: str) -> str:
    length = monitor["window_days"]
    period = "včera" if length == 1 else f"za {length} dní"
    shown = ["cost", "conversions"] + [c["metric"] for c in monitor["conditions"]]
    seen, parts = set(), []
    for m in shown:
        if m in seen:
            continue
        seen.add(m)
        parts.append(f"{label(m)} {fmt(m, hit['values'].get(m), currency)}")
    refs = []
    for c in monitor["conditions"]:
        if isinstance(c.get("value"), dict) and hit.get("account"):
            a = c["value"]["account"]
            refs.append(f"{label(a)} účtu {fmt(a, hit['account'].get(a), currency)}")
    text = f"{monitor['name']}: {period} " + ", ".join(parts)
    if refs:
        text += " (" + "; ".join(dict.fromkeys(refs)) + ")"
    text += "."
    if monitor.get("advice"):
        text += " " + monitor["advice"]
    return text


def to_alerts(monitor: dict, hits: list[dict], currency: str) -> list[dict]:
    """Nálezy ako slovníky pre daily_check.Alert (severity, kind, scope, message, short)."""
    kind = f"MONITOR {monitor['id']}"
    severity = monitor.get("severity", "STREDNÉ")
    max_rows = monitor.get("max_rows", 5)
    out = [{"severity": severity, "kind": kind,
            "scope": " · ".join(str(v) for v in h["labels"].values()),
            "message": hit_message(monitor, h, currency),
            "short": monitor["name"][:40]} for h in hits[:max_rows]]
    if len(hits) > max_rows:
        rest = hits[max_rows:]
        out.append({"severity": "INFO", "kind": kind, "scope": f"ďalších {len(rest)}",
                    "message": f"{monitor['name']}: podmienku spĺňa ešte {sk_count(len(rest), 'riadok', 'riadky', 'riadkov')}, napr. "
                               + ", ".join(" · ".join(str(v) for v in h["labels"].values()) for h in rest[:3])
                               + ". Celý zoznam: `python3 scripts/custom_monitors.py test "
                               + f"{monitor['id']} --client <klient>`.",
                    "short": monitor["name"][:40]})
    return out


# ---------------------------------------------------------------------------------------------- beh nad účtom

def uses_account_refs(monitor: dict) -> bool:
    return any(isinstance(c.get("value"), dict) for c in monitor["conditions"])


def fetch(ga_service, customer_id: str, monitor: dict, start: date, end: date, prefix: str | None):
    query = build_query(monitor, start, end, need_campaign_name=bool(prefix))
    daily, labels = collect(ga_service.search(customer_id=customer_id, query=query), monitor, prefix)
    account_daily = None
    if uses_account_refs(monitor):
        acc_monitor = {"resource": "campaign", "dimensions": ["campaign.id"], "conditions": monitor["conditions"],
                       "sort": monitor.get("sort", "cost")}
        acc_query = build_query(acc_monitor, start, end, need_campaign_name=bool(prefix))
        account_daily, _ = collect(ga_service.search(customer_id=customer_id, query=acc_query), acc_monitor, prefix)
    return daily, labels, account_daily


def span_start(monitor: dict, end: date, backtest: int = 0) -> date:
    length = monitor["window_days"] * (2 if monitor.get("compare_previous") else 1)
    return end - timedelta(days=length + backtest - 1)


def daily_alerts(ga_service, account: dict, target_day: date, currency: str, factor: float,
                 monitors: list[dict] | None = None) -> list[dict]:
    """Zapnuté monitory, ktoré platia na účet, vyhodnotené za `target_day`. Chyba jedného monitora nezastaví
    ostatné ani dennú kontrolu: vráti sa ako INFO `MONITOR_ERROR`."""
    monitors = load_monitors() if monitors is None else monitors
    out = []
    for monitor in monitors:
        if not monitor.get("enabled") or not applies_to(monitor, account):
            continue
        try:
            daily, labels, acc = fetch(ga_service, account["customer_id"], monitor,
                                       span_start(monitor, target_day), target_day, account.get("campaign_prefix"))
            out += to_alerts(monitor, evaluate(monitor, daily, labels, target_day, factor, acc), currency)
        except Exception as exc:  # zlý dotaz v monitore nesmie zhodiť kontrolu účtu
            reason = (str(exc) or type(exc).__name__).splitlines()[0][:200]
            out.append({"severity": "INFO", "kind": "MONITOR_ERROR", "scope": monitor.get("id", "?"),
                        "message": f"Monitor „{monitor.get('name', monitor.get('id'))}“ sa nepodarilo vyhodnotiť: "
                                   f"{type(exc).__name__}: {reason}. Over ho: `python3 scripts/custom_monitors.py "
                                   f"test {monitor.get('id')} --client {account['client']}`.",
                        "short": "monitor zlyhal"})
    return out


# ---------------------------------------------------------------------------------------------- CLI

def cmd_list(monitors: list[dict]) -> int:
    if not monitors:
        print("Žiadne vlastné monitory (operations/custom-monitors.json). Nový: command /vlastny-monitor.")
        return 0
    for m in monitors:
        state = "ZAPNUTÝ" if m.get("enabled") else "vypnutý"
        accounts = m.get("accounts", "*")
        accounts = "všetky účty" if accounts == "*" else ", ".join(accounts)
        if m.get("only_metric"):
            accounts += f" (len metric={m['only_metric']})"
        print(f"- {m['id']} [{state}, {m.get('severity', 'STREDNÉ')}] {m['name']} · {accounts} · "
              f"okno {m['window_days']} d · od {m.get('created', '?')} ({m.get('author', '?')})")
    return 0


def outage_note(monitor: dict) -> str | None:
    """Upozornenie, keď monitor bez compare_previous čaká nulu v sčítateľnej metrike: riadok, ktorý v celom
    dotazovanom období nemal zobrazenia ani náklady, Google Ads API nevráti, takže úplný výpadok taký monitor nevidí
    (riadok s nulou za okno a s dátami skôr v období vidí). Výpadok zachytí compare_previous: true s podmienkou na
    pokles (napr. cost_change_pct <= -90)."""
    if monitor.get("compare_previous"):
        return None
    conds = monitor.get("conditions", [])
    if any(c.get("metric") in BASE_METRICS and c.get("op") in (">=", ">") and not isinstance(c.get("value"), dict)
           and c.get("value", 0) > 0 for c in conds):
        return None                      # „cost >= 300 a conversions == 0“: riadok má objem, o výpadok nejde
    for c in conds:
        if c.get("metric") in BASE_METRICS and not isinstance(c.get("value"), dict) and (
                (c.get("op") in ("==", "<=") and c.get("value") == 0) or (c.get("op") == "<" and c.get("value", 0) > 0)):
            return (f"Podmienka {c['metric']} {c['op']} {c['value']} bez compare_previous: riadok bez zobrazení "
                    f"a nákladov v celom období API nevráti, úplný výpadok tak monitor nezachytí. Na výpadok použi "
                    f"compare_previous: true a pokles, napr. {c['metric']}_change_pct <= -90 (vstavaný ZERO_SPEND "
                    f"stráži nulovú útratu kampaní).")
    return None


def cmd_test(monitor: dict, accounts: list[dict], end: date, backtest: int, thresholds: dict) -> int:
    import daily_check  # klient Google Ads a kurzy; import tu, aby daily_check mohol importovať tento modul
    print(f"Monitor {monitor['id']}: {monitor['name']}")
    print(f"Deň: {end.isoformat()} · spätne {backtest} dní · účty: {len(accounts)}")
    print("Dotaz: " + build_query(monitor, span_start(monitor, end, backtest), end))
    note = outage_note(monitor)
    if note:
        print("Pozor: " + note)
    print()
    failed = 0
    for account in accounts:
        try:
            client = daily_check.build_client(account["login_customer_id"])
            ga = client.get_service("GoogleAdsService")
            currency = next(iter(ga.search(customer_id=account["customer_id"],
                                           query="SELECT customer.currency_code FROM customer"))).customer.currency_code
            factor = thresholds.get("currency_factors", {}).get(currency, 1.0)
            daily, labels, acc = fetch(ga, account["customer_id"], monitor, span_start(monitor, end, backtest), end,
                                       account.get("campaign_prefix"))
        except Exception as exc:
            failed += 1
            print(f"=== {account['name']}: CHYBA {type(exc).__name__}: {(str(exc) or '').splitlines()[0][:300]}")
            continue
        hits = evaluate(monitor, daily, labels, end, factor, acc)
        print(f"=== {account['name']} ({currency}): {sk_count(len(hits), 'nález', 'nálezy', 'nálezov')} za {end.isoformat()}")
        for a in to_alerts(monitor, hits, currency):
            print(f"  [{a['severity']}] {a['scope']}: {a['message']}")
        if backtest:
            days_with, entities = 0, defaultdict(int)
            for i in range(1, backtest + 1):
                day_hits = evaluate(monitor, daily, labels, end - timedelta(days=i), factor, acc)
                days_with += bool(day_hits)
                for h in day_hits:
                    entities[" · ".join(str(v) for v in h["labels"].values())] += 1
            print(f"  Spätne {backtest} dní: nález v {sk_count(days_with, 'dni', 'dňoch', 'dňoch')}, "
                  f"{sk_count(len(entities), 'riadok', 'rôzne riadky', 'rôznych riadkov')}"
                  + ("" if not entities else ": " + ", ".join(
                      f"{k} ({n} d)" for k, n in sorted(entities.items(), key=lambda x: -x[1])[:8])))
    return 1 if failed == len(accounts) and accounts else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Vlastné monitory dennej kontroly (len čítanie)")
    parser.add_argument("action", choices=["list", "validate", "test"])
    parser.add_argument("id", nargs="?", help="id monitora (pri test)")
    parser.add_argument("--file", type=Path, default=MONITORS_PATH, help="súbor monitorov")
    parser.add_argument("--client", help="len jeden klient")
    parser.add_argument("--date", help="vyhodnocovaný deň (predvolene včera)")
    parser.add_argument("--backtest", type=int, default=0, help="vyhodnotiť aj N predošlých dní")
    args = parser.parse_args()

    monitors = load_monitors(args.file)
    config = json.loads((ROOT / "operations" / "daily-check-config.json").read_text(encoding="utf-8"))
    clients = {a["client"] for a in config["accounts"]}

    if args.action == "list":
        return cmd_list(monitors)
    errors = validate(monitors, clients)
    if args.action == "validate":
        print("\n".join(errors) if errors else f"V poriadku: {len(monitors)} monitorov.")
        return 1 if errors else 0
    if errors:
        print("Súbor monitorov má chyby, oprav ich pred testom:\n" + "\n".join(errors))
        return 1
    monitor = next((m for m in monitors if m["id"] == args.id), None)
    if not monitor:
        print(f"Monitor „{args.id}“ v {args.file} nie je.")
        return 1
    accounts = [a for a in config["accounts"] if applies_to(monitor, a)]
    if args.client:
        accounts = [a for a in accounts if a["client"] == args.client]
        if not accounts:
            print(f"Monitor na klienta „{args.client}“ neplatí (accounts / only_metric / exclude_accounts).")
            return 1
    end = datetime.strptime(args.date, "%Y-%m-%d").date() if args.date else date.today() - timedelta(days=1)
    return cmd_test(monitor, accounts, end, max(0, args.backtest), config["thresholds"])


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(main())

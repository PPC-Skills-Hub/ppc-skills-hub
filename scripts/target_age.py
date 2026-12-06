#!/usr/bin/env python3
"""
Cieľový vek: koľko zobrazení a nákladov ide mimo cieľovky (Google Ads)
=====================================================================

ÚČEL
    Spoločná kontrola pre `scripts/audience_review.py` a `scripts/display_video_review.py`. Cieľový vek je v
    `operations/daily-check-config.json` pri účte v poli `target_age`: zoznam pravidiel podľa časti názvu kampane,
    napr. `[{"match": "zahradne-brany", "age": "25-64"}]` (prvé, ktoré sedí; `"match": "*"` pre zvyšok účtu).
    Kampaň bez pravidla sa nekontroluje. Zdroj cieľovky (kto, kedy) je v briefe klienta.

    Kontrola beží od prvého dňa kampane, bez čakania na konverzie (30 dní):
      - podiel zobrazení a nákladov mimo cieľovky po kampaniach a skupinách, konverzie mimo cieľovky,
        neurčený vek zvlášť (do „mimo“ sa nepočíta);
      - Demand Gen, Display, Video (Google vyberá ľudí, nie dopyty): nález nad 20 % nákladov mimo cieľovky;
        Search, Shopping, PMax len informácia (zámer určuje dopyt, vylúčenie veku berie kupujúcich);
      - skupina so zapnutým optimalizovaným cielením bez „nerozširovať demografiu“
        (`ad_group.exclude_demographic_expansion`): vek v publiku nič nezaručí (Svetloshop SK 2. 11. 2026);
      - vek mimo cieľovky, ktorý konvertuje (3+ konverzie a cena za konverziu do ceny kampane): cieľovka možno
        nesedí, preveriť s klientom.

    Veková skupina Googlu sa ráta ako „v cieľovke“, keď sa s ňou prekrýva (skupiny sú hrubé: 25–34, 35–44…).

PÁKY (výklad v playbookoch audience-review a display-video-review)
    Demand Gen: vekový rozmer v publiku skupiny (kritérium veku na skupine Google odmieta) a pri optimalizovanom
    cielení `exclude_demographic_expansion = True`. Display a Video: vylúčenie veku na skupine. Search a Shopping:
    nič, len informácia.
"""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, timedelta

from budget_advisor import cell, sk_num                             # rovnaký priečinok
from ngram_search_terms import fold                                 # rovnaký priečinok

AUDIENCE_CHANNELS = {"DEMAND_GEN", "DISPLAY", "VIDEO"}   # Google vyberá ľudí: tu je mimo cieľovky nález
OUTSIDE_WARN = 0.20          # nad 20 % nákladov mimo cieľovky = ⚠️ (pracovný prah)
CONVERTING_MIN = 3           # vek mimo cieľovky s 3+ konverziami a lacnejší než kampaň: cieľovka možno nesedí
DAYS = 30
AGE_BOUNDS = {"AGE_RANGE_18_24": (18, 24), "AGE_RANGE_25_34": (25, 34), "AGE_RANGE_35_44": (35, 44),
              "AGE_RANGE_45_54": (45, 54), "AGE_RANGE_55_64": (55, 64), "AGE_RANGE_65_UP": (65, 120)}
AGE_LABELS = {"AGE_RANGE_18_24": "18–24", "AGE_RANGE_25_34": "25–34", "AGE_RANGE_35_44": "35–44",
              "AGE_RANGE_45_54": "45–54", "AGE_RANGE_55_64": "55–64", "AGE_RANGE_65_UP": "65+"}


def parse_age(text: str) -> tuple[int, int]:
    """„25-64“, „25–64“, „25+“ → (od, do)."""
    t = text.strip().replace("–", "-").replace(" ", "")
    if t.endswith("+"):
        return int(t[:-1]), 120
    lo, hi = re.fullmatch(r"(\d+)-(\d+)", t).groups()
    return int(lo), int(hi)


def rule_for(campaign: str, rules: list[dict]) -> tuple[int, int] | None:
    """Cieľovka kampane podľa prvého pravidla, ktorého `match` je v názve (bez diakritiky); `*` = ostatné."""
    name = fold(campaign).replace(" ", "")
    for r in rules or []:
        m = r.get("match", "*")
        if m == "*" or fold(m).replace(" ", "") in name:
            return parse_age(r["age"])
    return None


def outside(age: str, target: tuple[int, int]) -> bool | None:
    """Je veková skupina mimo cieľovky? None = neurčený vek (počíta sa zvlášť)."""
    if age not in AGE_BOUNDS:
        return None
    lo, hi = AGE_BOUNDS[age]
    return hi < target[0] or lo > target[1]


def summarize(rows: list[dict], target: tuple[int, int]) -> dict:
    """rows: [{age, impressions, cost, conv}] jednej kampane alebo skupiny."""
    tot = {"impressions": 0, "cost": 0.0, "conv": 0.0}
    out = {"impressions": 0, "cost": 0.0, "conv": 0.0}
    unknown = {"impressions": 0, "cost": 0.0}
    by_age: dict[str, dict] = defaultdict(lambda: {"impressions": 0, "cost": 0.0, "conv": 0.0})
    for r in rows:
        for k in tot:
            tot[k] += r[k]
        o = outside(r["age"], target)
        if o is None:
            unknown["impressions"] += r["impressions"]
            unknown["cost"] += r["cost"]
        elif o:
            for k in out:
                out[k] += r[k]
            for k in by_age[r["age"]]:
                by_age[r["age"]][k] += r[k]
    share = out["cost"] / tot["cost"] if tot["cost"] else (out["impressions"] / tot["impressions"] if tot["impressions"] else 0.0)
    cpa = tot["cost"] / tot["conv"] if tot["conv"] else None
    converting = [a for a, v in by_age.items() if v["conv"] >= CONVERTING_MIN and (cpa is None or v["cost"] / v["conv"] <= cpa)]
    return {"total": tot, "outside": out, "unknown": unknown, "share": share,
            "impr_share": out["impressions"] / tot["impressions"] if tot["impressions"] else 0.0,
            "unknown_share": unknown["cost"] / tot["cost"] if tot["cost"] else 0.0,
            "by_age": dict(by_age), "converting": converting}


def check(ga, customer_id: str, rules: list[dict], prefix: str | None = None, channels: set[str] | None = None,
          days: int = DAYS) -> dict:
    """Prečíta vek za `days` dní a nastavenia skupín. Vracia {"campaigns": [...], "expansion": [...]}."""
    if not rules:
        return {"campaigns": [], "expansion": [], "rules": False}
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    camp: dict[int, dict] = {}
    for r in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.id, campaign.name, campaign.advertising_channel_type, ad_group.id, ad_group.name,
                   ad_group_criterion.age_range.type, metrics.impressions, metrics.cost_micros, metrics.conversions
            FROM age_range_view WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
              AND campaign.status = 'ENABLED' AND metrics.impressions > 0"""):
        name, ch = r.campaign.name, r.campaign.advertising_channel_type.name
        if (prefix and not name.startswith(prefix)) or (channels and ch not in channels):
            continue
        target = rule_for(name, rules)
        if not target:
            continue
        c = camp.setdefault(r.campaign.id, {"name": name, "channel": ch, "target": target, "rows": [],
                                            "groups": defaultdict(list), "group_names": {}})
        row = {"age": r.ad_group_criterion.age_range.type_.name, "impressions": r.metrics.impressions,
               "cost": r.metrics.cost_micros / 1e6, "conv": r.metrics.conversions}
        c["rows"].append(row)
        c["groups"][r.ad_group.id].append(row)
        c["group_names"][r.ad_group.id] = r.ad_group.name
    results = []
    for cid, c in camp.items():
        s = summarize(c["rows"], c["target"])
        groups = [{"id": g, "name": c["group_names"][g], **summarize(rows, c["target"])} for g, rows in c["groups"].items()]
        audience = c["channel"] in AUDIENCE_CHANNELS
        results.append({"id": cid, "name": c["name"], "channel": c["channel"], "target": c["target"],
                        "audience": audience, "flag": audience and s["share"] > OUTSIDE_WARN, **s, "groups": groups})
    # optimalizované cielenie bez „nerozširovať demografiu“ v kampaniach s cieľovkou (Demand Gen, Display)
    expansion = []
    for r in ga.search(customer_id=customer_id, query="""
            SELECT campaign.name, campaign.advertising_channel_type, ad_group.id, ad_group.name,
                   ad_group.optimized_targeting_enabled, ad_group.exclude_demographic_expansion
            FROM ad_group WHERE campaign.status = 'ENABLED' AND ad_group.status = 'ENABLED'
              AND campaign.advertising_channel_type IN ('DEMAND_GEN', 'DISPLAY')"""):
        name = r.campaign.name
        if (prefix and not name.startswith(prefix)) or not rule_for(name, rules):
            continue
        if r.ad_group.optimized_targeting_enabled and not r.ad_group.exclude_demographic_expansion:
            expansion.append({"campaign": name, "ad_group": r.ad_group.name, "id": r.ad_group.id})
    return {"campaigns": sorted(results, key=lambda x: -x["share"]), "expansion": expansion, "rules": True}


def result(data: dict, allowed: bool = True) -> str:
    """pass / warn / info / na pre skórekartu. allowed=False: vek sa podľa policy brány účtu nesmie použiť, stav sa
    nehodnotí ako problém, keď ho nejde riešiť (overenie opráv auditu 7. 11. 2026, B)."""
    if not data.get("rules"):
        return "na"
    if not allowed:
        return "info"
    return "warn" if any(c["flag"] for c in data["campaigns"]) or data["expansion"] else "pass"


def lever(channel: str, allowed: bool = True) -> str:
    if not allowed:
        return "nepoužiť (policy)"
    return {"DEMAND_GEN": "vek v publiku skupiny (a pri optimalizovanom cielení „nerozširovať demografiu“)",
            "DISPLAY": "vylúčenie veku na skupine", "VIDEO": "vylúčenie veku na skupine"}.get(
        channel, "len informácia: zámer určuje dopyt")


def print_section(data: dict, cur: str, title: str = "Cieľový vek", allowed: bool = True) -> None:
    """allowed=False (policy brána): čísla ostanú, páky a varovania nie; zásah do veku sa nenavrhuje."""
    print(f"\n## {title}\n")
    warn = "⚠️ " if allowed else ""
    if not data.get("rules"):
        print("— Nehodnotené: účet nemá `target_age` v operations/daily-check-config.json (cieľovku doplň do briefu "
              "a konfigurácie).")
        return
    if not data["campaigns"] and not data["expansion"]:
        print("Za 30 dní žiadna kampaň s cieľovkou nemala zobrazenia.")
        return
    print(f"Posledných {DAYS} dní, od prvého dňa kampane, bez čakania na konverzie. Neurčený vek sa do „mimo“ "
          f"nepočíta. Nález len v Demand Gen, Displayi a videu nad {OUTSIDE_WARN * 100:.0f} % nákladov.\n")
    if not allowed:
        print("Policy brána: vek sa pri tomto účte nesmie použiť. Sekcia je len na informáciu, bez vylúčení a úprav.\n")
    print("| Kampaň | Typ | Cieľovka | Mimo: náklady | Mimo: zobrazenia | Konverzie mimo | Neurčený | Páka |")
    print("|---|---|---|---:|---:|---:|---:|---|")
    for c in data["campaigns"]:
        lo, hi = c["target"]
        tgt = f"{lo}–{hi}" if hi < 120 else f"{lo}+"
        print(f"| {cell(c['name'])} | {c['channel']} | {tgt} | {warn if c['flag'] else ''}{c['share'] * 100:.0f} % "
              f"({sk_num(c['outside']['cost'], 2)} {cur}) | {c['impr_share'] * 100:.0f} % | {sk_num(c['outside']['conv'], 1)} "
              f"| {c['unknown_share'] * 100:.0f} % | {lever(c['channel'], allowed)} |")
    for c in data["campaigns"]:
        if c["flag"]:
            for g in sorted(c["groups"], key=lambda g: -g["share"]):
                ages = ", ".join(f"{AGE_LABELS.get(a, a)} {sk_num(v['cost'], 2)} {cur}" for a, v in
                                 sorted(g["by_age"].items(), key=lambda x: -x[1]["cost"]))
                print(f"- {cell(c['name'])} / {cell(g['name'])}: mimo cieľovky {g['share'] * 100:.0f} % nákladov"
                      + (f" ({ages})" if ages else ""))
        if c["converting"]:
            print(f"- {warn}{cell(c['name'])}: vek mimo cieľovky konvertuje ("
                  + ", ".join(f"{AGE_LABELS.get(a, a)} {sk_num(c['by_age'][a]['conv'], 1)} konv." for a in c["converting"])
                  + ") lacnejšie než kampaň: cieľovka možno nesedí, preveriť s klientom.")
    for e in data["expansion"] if allowed else []:
        print(f"- ⚠️ {cell(e['campaign'])} / {cell(e['ad_group'])}: optimalizované cielenie bez „nerozširovať "
              f"demografiu“ (`exclude_demographic_expansion`): vek v publiku nič nezaručí.")

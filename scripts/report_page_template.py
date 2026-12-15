"""Jednotná šablóna stránky mesačného reportu pre všetkých klientov (`report_page.py`). Modul, nie spúšťaný skript.

Vzhľad je pre každého klienta rovnaký: farby, písma (Sora, Manrope, vložené z `operations/report-page/fonts.css`) aj poradie
sekcií. Meniť sa dá len obsah a názvy v `operations/report-page/config.json`. Stránka funguje na obrazovke, na mobile
a ako PDF A4 (číslované strany, sekcie sa nelámu uprostred grafu).

Zásady: jedna os na graf; farba patrí skupine (rovnaká v texte aj v grafe), nie poradiu; zmena má šípku, nielen farbu; pastelové
pozadie sekcie nič neznamená, len ju oddeľuje. Poradie farieb skupín je overené pre farboslepých (validate_palette.js).
"""
from __future__ import annotations

import html
import re
from datetime import date
from pathlib import Path

import report_page as rp
from budget_advisor import sk_num

FONTS = Path(__file__).resolve().parent.parent / "operations" / "report-page" / "fonts.css"
PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]
VIOLET = "#6a4ce2"
OTHER = "#a39c96"
WHITE_INK = {"#257de0", "#008a17"}                       # na ostatných výplniach je čitateľný tmavý text
MAX_GROUPS = len(PALETTE)
TERMS_TOP = 10
PAID_GOOGLE = {"Paid Shopping", "Paid Search", "Cross-network", "Display", "Paid Video"}


def esc(x) -> str:
    return html.escape(str(x), quote=True)


def lab(k: str) -> str:
    return f"{int(k[5:7])}/{k[2:4]}"


def count(v: float) -> str:
    return sk_num(v, 1 if v % 1 else 0)


def panel(tint: str, eyebrow: str, title: str, body: str) -> str:
    return f"<section class='panel {tint}'><p class='eyebrow'>{eyebrow}</p><h2>{title}</h2>{body}</section>" if body else ""


def box(body: str, cls: str = "") -> str:
    return f"<div class='box {cls}'>{body}</div>"


def legend(items: list[tuple[str, str]]) -> str:
    return "<div class='legend'>" + "".join(f"<span><i style='background:{c}'></i>{esc(n)}</span>" for n, c in items) + "</div>"


# ---------- hlavné metriky ----------

def spark(values: list[float], color: str) -> str:
    if len(values) < 3 or max(values) <= 0:
        return ""
    w, h, top = 200, 44, 6
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    pts = [(5 + i * (w - 10) / (len(values) - 1), top + (h - 2 * top) * (1 - (v - lo) / span)) for i, v in enumerate(values)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    return (f"<svg class='spark' viewBox='0 0 {w} {h}' aria-hidden='true'><polyline points='{line}' fill='none' stroke='{color}' "
            f"stroke-width='2.5' stroke-linejoin='round' stroke-linecap='round'/><circle cx='{pts[-1][0]:.1f}' "
            f"cy='{pts[-1][1]:.1f}' r='4.5' fill='{color}'/></svg>")


def chip(now: float, before: float, good: str | None, when: str) -> str:
    """Zmena so šípkou. good: up / down = ktorý smer je dobrý, None = bez hodnotenia (náklady)."""
    d = rp.delta(now, before)
    if d is None:
        return ""
    up, same = now > before, d == "0 %"
    tone = "" if same or good is None or abs(now / before - 1) < 0.02 else (" ok" if up == (good == "up") else " low")
    return f"<small class='chip{tone}'><b>{'→' if same else '↑' if up else '↓'} {d}</b> {when}</small>"


def series(data: dict) -> list[tuple[str, dict]]:
    end = data["periods"]["M"][1]
    return [(k, v) for k, v in sorted(data["months"].items()) if v["cost"] > 0 and k <= end]


def leads_card(leads: dict) -> str:
    """Pri firme s evidenciou dopytov je hlavným číslom dopyt, nie konverzia (klik na telefón či e-mail)."""
    notes = [f"od firiem {leads['firms']}" if leads["firms"] is not None else "",
             f"relevantné od firiem {leads['good_firms']}" if leads["good_firms"] is not None else
             f"relevantné {leads['good']}" if leads["good"] is not None else "", "z evidencie, všetky zdroje"]
    return (f"<div class='kpi violet'><p class='eyebrow'>Dopyty</p><strong>{leads['total']}</strong>"
            + "".join(f"<small>{n}</small>" for n in notes if n) + "</div>")


def kpis(data: dict, budget: float | None, cur: str, leads: dict | None = None) -> str:
    m, p, y = (data["sums"][k] for k in ("M", "P", "Y"))
    hist = [v for _, v in series(data)]
    per = lambda a, b: a / b if b else 0.0
    def card(tint, color, label, value, fn, good, note="", values=None):
        chips = chip(fn(m), fn(p), good, "medzimesačne") + chip(fn(m), fn(y), good, "medziročne")
        return (f"<div class='kpi {tint}'><p class='eyebrow'>{label}</p><strong>{value}</strong>{chips}"
                f"{f'<small>{note}</small>' if note else ''}{spark([fn(v) for v in hist], color)}</div>")
    spent = f"{sk_num(m['cost'] / budget * 100)} % rozpočtu {sk_num(budget)} {cur}" if budget else ""
    cost = card("yellow", "#b87800", "Náklady", f"{sk_num(m['cost'])} {cur}", lambda s: s["cost"], None, spent)
    if data["has_value"]:
        roas = lambda s: per(s["value"], s["cost"])
        buys, before = rp.purchases(data), rp.purchases(data, "prev")
        out = [card("blue", PALETTE[0], "Tržby z reklám", f"{sk_num(m['value'])} {cur}", lambda s: s["value"], "up"), cost,
               card("green", "#0c8f5f", "Návratnosť (ROAS)", rp.ratio(m["value"], m["cost"]), roas, "up",
                    f"z 1 {cur} reklamy {sk_num(roas(m), 2)} {cur} tržieb"),
               f"<div class='kpi violet'><p class='eyebrow'>Nákupy</p><strong>{sk_num(buys)}</strong>"
               f"{chip(buys, before, 'up', 'medzimesačne')}"
               + (f"<small>priemerný nákup {sk_num(m['value'] / buys)} {cur}</small>" if buys else "")
               + (spark([v["conv"] for v in hist], VIOLET) if m["conv"] and buys / m["conv"] > 0.95 else "") + "</div>"]
    else:
        cpa = f"{sk_num(m['cost'] / m['conv'], 2)} {cur} za konverziu" if m["conv"] >= rp.MIN_CONV_COST else ""
        out = [card("blue", PALETTE[0], "Kliknutia na web", sk_num(m["clicks"]), lambda s: s["clicks"], "up"), cost,
               card("green", "#0c8f5f", "Cena za kliknutie", f"{sk_num(per(m['cost'], m['clicks']), 2)} {cur}",
                    lambda s: per(s["cost"], s["clicks"]), "down"),
               leads_card(leads) if leads else card("violet", VIOLET, "Konverzie", count(m["conv"]), lambda s: s["conv"], "up", cpa)]
    return f"<div class='kpis'>{''.join(out)}</div>"


# ---------- grafy ----------

W, LEFT = 900, 88
HALF = 460                              # šírka grafu, keď sú dva vedľa seba


def frame(title: str, peak: float, fmt, h: int, top: int, bottom: int, key: str = "", w: int = W):
    y = lambda v: top + (h - top - bottom) * (1 - v / peak)
    out = f"<figure><figcaption>{title}</figcaption>{key}<svg viewBox='0 0 {w} {h}' role='img' aria-label='{esc(title)}'>"
    for t in (0, peak / 2, peak):
        out += (f"<line class='{'axis' if not t else 'grid'}' x1='{LEFT}' x2='{w}' y1='{y(t):.1f}' y2='{y(t):.1f}'/>"
                f"<text x='{LEFT - 10}' y='{y(t) + 4:.1f}' text-anchor='end'>{fmt(t)}</text>")
    return out, y


def pair_chart(months, cur: str) -> str:
    """Tržby a náklady po mesiacoch, obe v mene účtu na jednej osi."""
    h, top, bottom = 280, 22, 28
    out, y = frame(f"Tržby a náklady po mesiacoch ({cur})", rp.nice_max(max(max(v["value"], v["cost"]) for _, v in months)),
                   rp.axis_num, h, top, bottom, legend([("Tržby z reklám", PALETTE[0]), ("Náklady na reklamu", PALETTE[1])]))
    band = (W - LEFT) / len(months)
    bar = min(24.0, band * 0.34)
    for i, (k, v) in enumerate(months):
        x0, last = LEFT + band * i + (band - 2 * bar - 2) / 2, i == len(months) - 1
        out += (f"<g class='mark{' now' if last else ''}' tabindex='0' data-v='{sk_num(v['value'])} {esc(cur)} tržby' "
                f"data-l='{sk_num(v['cost'])} {esc(cur)} náklady · ROAS {rp.ratio(v['value'], v['cost'])} · {lab(k)}' "
                f"aria-label='{lab(k)}: tržby {sk_num(v['value'])}, náklady {sk_num(v['cost'])}'>"
                f"<rect class='hit' x='{LEFT + band * i:.1f}' y='{top}' width='{band:.1f}' height='{h - top - bottom}'/>")
        for j, val in enumerate((v["value"], v["cost"])):
            x, r = x0 + j * (bar + 2), min(4, y(0) - y(val))
            if val > 0:
                out += (f"<path style='fill:{PALETTE[j]}' d='M{x:.1f},{y(0):.1f}V{y(val) + r:.1f}q0,-{r:.1f} {r:.1f},-{r:.1f}"
                        f"h{bar - 2 * r:.1f}q{r:.1f},0 {r:.1f},{r:.1f}V{y(0):.1f}Z'/>")
        if last:
            out += f"<text class='val' x='{x0 + bar / 2:.1f}' y='{y(v['value']) - 7:.1f}' text-anchor='middle'>{sk_num(v['value'])}</text>"
        out += f"</g><text x='{LEFT + band * (i + .5):.1f}' y='{h - 8}' text-anchor='middle'>{lab(k)}</text>"
    return out + "</svg></figure>"


def line_chart(title: str, points: list[tuple[str, float]], fmt, color: str, w: int = W) -> str:
    h, top, bottom = 200, 26, 28
    out, y = frame(title, rp.nice_max(max(v for _, v in points)), fmt, h, top, bottom, w=w)
    band = (w - LEFT) / len(points)
    xy = [(LEFT + band * (i + .5), y(v)) for i, (_, v) in enumerate(points)]
    line = " ".join(f"{a:.1f},{b:.1f}" for a, b in xy)
    out += (f"<polygon points='{xy[0][0]:.1f},{y(0):.1f} {line} {xy[-1][0]:.1f},{y(0):.1f}' fill='{color}' opacity='.1'/>"
            f"<polyline points='{line}' fill='none' stroke='{color}' stroke-width='2.5' stroke-linejoin='round'/>")
    top_i = max(range(len(points)), key=lambda i: points[i][1])
    for i, ((k, v), (a, b)) in enumerate(zip(points, xy)):
        out += (f"<g class='mark dot' tabindex='0' data-v='{esc(fmt(v))}' data-l='{k}' aria-label='{k}: {esc(fmt(v))}'>"
                f"<rect class='hit' x='{a - band / 2:.1f}' y='{top}' width='{band:.1f}' height='{h - top - bottom}'/>"
                f"<circle cx='{a:.1f}' cy='{b:.1f}' r='{5.5 if i == len(points) - 1 else 4}' fill='{color}' stroke='#fff' stroke-width='2'/>"
                + (f"<text class='val' x='{a:.1f}' y='{b - 11:.1f}' text-anchor='middle'>{fmt(v)}</text>"
                   if i in (top_i, len(points) - 1) else "")
                + "</g>" + (f"<text x='{a:.1f}' y='{h - 8}' text-anchor='middle'>{k}</text>"
                            if w == W or len(points) <= 6 or (len(points) - 1 - i) % 3 == 0 else ""))
    return out + "</svg></figure>"


def trend(data: dict, cur: str) -> str:
    months = series(data)
    if len(months) < 2:
        return ""
    value = data["has_value"]
    if value:
        charts = [pair_chart(months, cur), line_chart("Návratnosť reklamy (ROAS) po mesiacoch", [
            (lab(k), v["value"] / v["cost"] * 100) for k, v in months], lambda v: f"{sk_num(v)} %", "#0c8f5f")]
    else:
        charts = [line_chart("Kliknutia na web po mesiacoch", [(lab(k), v["clicks"]) for k, v in months], sk_num, PALETTE[0], HALF),
                  line_chart(f"Náklady na reklamu po mesiacoch ({cur})", [(lab(k), v["cost"]) for k, v in months], rp.axis_num, "#b87800", HALF)]
    rows = [[lab(k), f"{sk_num(v['cost'])} {cur}", sk_num(v["clicks"]),
             *([f"{sk_num(v['value'])} {cur}", rp.ratio(v["value"], v["cost"])] if value else [])] for k, v in reversed(months)]
    table = rp.table(["Mesiac", "Náklady", "Kliknutia", *(["Tržby", "ROAS"] if value else [])], rows)
    return panel("blue", "Vývoj", "Ako sa darilo v posledných mesiacoch", ("".join(box(c) for c in charts) if value else f"<div class='two'>{''.join(box(c) for c in charts)}</div>")
                 + f"<details><summary>Čísla v tabuľke</summary>{box(table)}</details>")


# ---------- skupiny ----------

def groups(data: dict, cfg: dict) -> list[dict]:
    """Náklady a tržby podľa skupín, zostupne podľa nákladov, brand posledný; nad MAX_GROUPS najmenšie ako „Ostatné“."""
    out: dict[str, dict] = {}
    for c in data["campaigns"]:
        rule = next((r for r in cfg.get("campaigns", []) if r[0] in c["name"]), None)
        name = "Brand" if c["brand"] else rule[2] if rule and len(rule) > 2 else rp.campaign_label(c, cfg).split(" – ")[0]
        g = out.setdefault(name, {"name": name, "cost": 0.0, "value": 0.0, "clicks": 0.0})
        for k in ("cost", "value", "clicks"):
            g[k] += c[k]
    rows = sorted(out.values(), key=lambda g: (g["name"] == "Brand", -g["cost"]))
    if len(rows) > MAX_GROUPS:
        rest = [g for g in rows if g["name"] != "Brand"][MAX_GROUPS - 2:] if rows[-1]["name"] == "Brand" else rows[MAX_GROUPS - 1:]
        rows = [g for g in rows if g not in rest]
        other = {"name": "Ostatné", **{k: sum(g[k] for g in rest) for k in ("cost", "value", "clicks")}}
        rows.insert(len(rows) - (rows[-1]["name"] == "Brand"), other)
    return rows


def group_colors(rows: list[dict]) -> dict[str, str]:
    """Skupina → farba, tá istá v grafe aj pri texte."""
    return {g["name"]: OTHER if g["name"] == "Ostatné" else PALETTE[i] for i, g in enumerate(rows)}


def split(data: dict, cfg: dict, cur: str) -> str:
    rows = groups(data, cfg)
    if len(rows) < 2:
        return ""
    color, value = group_colors(rows), data["has_value"]
    second, key = ("Tržby", "value") if value else ("Kliknutia", "clicks")
    unit = lambda k: "" if k == "clicks" else f" {cur}"
    def bar(title, k):
        total = sum(g[k] for g in rows) or 1
        parts = "".join(
            f"<i class='mark' tabindex='0' style='flex:{g[k] / total:.4f};background:{color[g['name']]};"
            f"color:{'#fff' if color[g['name']] in WHITE_INK else '#191919'}' data-v='{sk_num(g[k])}{esc(unit(k))}' "
            f"data-l='{esc(g['name'])} · {sk_num(g[k] / total * 100)} %' aria-label='{esc(g['name'])}: {sk_num(g[k] / total * 100)} %'>"
            f"{f'{sk_num(g[k] / total * 100)} %' if g[k] / total >= .07 else ''}</i>" for g in rows if g[k] > 0)
        return f"<div class='split'><span>{title}</span><div>{parts}</div></div>"
    eff = (lambda g: g["value"] / g["cost"] if g["cost"] else 0) if value else (lambda g: g["cost"] / g["clicks"] if g["clicks"] else 0)
    peak = max((eff(g) for g in rows if g["name"] != "Brand"), default=0) or 1
    show = (lambda g: rp.ratio(g["value"], g["cost"])) if value else (lambda g: f"{sk_num(eff(g), 2)} {cur}" if g["clicks"] else "—")
    cells = [[f"<i class='key' style='background:{color[g['name']]}'></i>{esc(g['name'])}", f"{sk_num(g['cost'])} {cur}",
              f"{sk_num(g[key])}{unit(key)}",
              ("" if g["name"] == "Brand" else f"<span class='meter'><i style='width:{eff(g) / peak * 100:.0f}%;"
                                               f"background:{color[g['name']]}'></i></span>") + show(g)] for g in rows]
    note = ("Skupina, ktorá má v tržbách väčší podiel než v nákladoch, má nadpriemernú návratnosť. " if value else
            "Skupina, ktorá má v kliknutiach väčší podiel než v nákladoch, má lacnejšie kliknutia. ")
    if rows[-1]["name"] == "Brand":
        note += "Brand do porovnania nepatrí: hľadajú ho najmä ľudia, ktorí vás už poznajú."
    return panel("yellow", "Rozdelenie rozpočtu", "Kam išli peniaze a čo priniesli",
                 box(legend([(g["name"], color[g["name"]]) for g in rows]) + bar("Náklady", "cost") + bar(second, key))
                 + box(rp.table(["Skupina", "Náklady", second, "ROAS" if value else "Cena za kliknutie"], cells))
                 + f"<p class='note'>{note}</p>")


# ---------- pohľady, kanály, zásah, kampane ----------

def views(data: dict, model: dict | None) -> str:
    """Okná s tým istým mesiacom podľa rôznych zdrojov. Model pripraví report_page.views_shop / views_leads."""
    if not model:
        return ""
    peak = max((r["value"] for r in model["rows"]), default=0) or 1
    colors = [PALETTE[0], VIOLET, "#0c8f5f"]
    cards = "".join(
        f"<div class='box view'><p class='eyebrow'>{r['name']}</p><strong>{r['show']}</strong>"
        + (f"<div class='meter wide'><i style='width:{r['value'] / peak * 100:.0f}%;background:{colors[i]}'></i></div>" if model["bars"] else "")
        + f"<dl{'' if model['bars'] else ' class=list'}>" + "".join(f"<div><dt>{k}</dt><dd>{v}</dd></div>" for k, v in r["details"]) + f"</dl><p>{r['why']}</p></div>"
        for i, r in enumerate(model["rows"]))
    many = "tri pohľady" if len(model["rows"]) == 3 else "dva pohľady"
    return panel("violet", "Porovnanie zdrojov", f"Jeden mesiac, {many} na {model['what']}",
                 f"<div class='views'>{cards}</div><p class='note'>{model['note']}</p>")


def channels(data: dict, cur: str) -> str:
    ch = (data.get("ga4") or {}).get("channels")
    if not ch:
        return ""
    key = "revenue" if data["has_value"] else "sessions"
    rows = sorted(((rp.CHANNELS.get(k, k), v[key], k in PAID_GOOGLE) for k, v in ch.items() if v[key] > 0), key=lambda r: -r[1])
    if len(rows) < 2:
        return ""
    if len(rows) > rp.CHANNEL_TOP:
        rest = rows[rp.CHANNEL_TOP - 1:]
        rows = rows[:rp.CHANNEL_TOP - 1] + [("Ostatné spolu", sum(r[1] for r in rest), False)]
    peak, total = max(r[1] for r in rows), sum(r[1] for r in rows)
    unit = f" {cur}" if data["has_value"] else ""
    bars = "".join(
        f"<div class='row'><span>{esc(n)}</span><span class='track'><i style='width:{max(v / peak * 100, 1):.1f}%;"
        f"background:{PALETTE[0] if g else OTHER}'></i></span><b>{sk_num(v)}{unit}</b><em>{sk_num(v / total * 100)} %</em></div>"
        for n, v, g in rows)
    return panel("green", "Zdroje návštev", "Odkiaľ prišli tržby celého e-shopu" if data["has_value"] else "Odkiaľ prišli návštevy webu",
                 box(legend([("Platené kanály Googlu", PALETTE[0]), ("Ostatné zdroje", OTHER)]) + f"<div class='rows'>{bars}</div>")
                 + "<p class='note'>Podľa Google Analytics. Návštevy bez súhlasu s meraním tu chýbajú, preto ich je menej než "
                   "kliknutí na reklamy.</p>")


def who_asked(leads: dict | None) -> str:
    """Dopyty z evidencie podľa typu zákazníka a relevantnosti."""
    types = (leads or {}).get("types") or {}
    if len(types) < 2:
        return ""
    names = {"firma": "Firmy", "domácnosť": "Domácnosti", "samospráva": "Samosprávy", "iné": "Iné"}
    peak = max(t["good"] + t["other"] for t in types.values())
    order = sorted(types.items(), key=lambda x: (not x[0].startswith("firm"), -(x[1]["good"] + x[1]["other"])))
    bars = "".join(
        f"<div class='row'><span>{esc(names.get(n, n.capitalize()))}</span><span class='track'>"
        f"<i style='width:{t['good'] / peak * 100:.1f}%;background:{PALETTE[0]}'></i>"
        f"<i style='width:{t['other'] / peak * 100:.1f}%;background:{OTHER}'></i></span><b>{t['good'] + t['other']}</b>"
        f"<em>relevantné {t['good']}</em></div>" for n, t in order)
    return panel("pink", "Dopyty", "Kto sa ozval", box(legend([("Relevantné dopyty", PALETTE[0]), ("Ostatné", OTHER)])
                 + f"<div class='rows'>{bars}</div>")
                 + "<p class='note'>Podľa vašej evidencie, dopyty zo všetkých zdrojov. Relevantnosť ste určili vy.</p>")


def searches(data: dict, cur: str) -> str:
    """Najčastejšie dopyty, po ktorých ľudia klikli na reklamu."""
    terms = data.get("terms") or []
    if len(terms) < 5:
        return ""
    top, peak = terms[:TERMS_TOP], terms[0]["clicks"]
    rows = [[esc(t["term"]), f"<span class='meter'><i style='width:{t['clicks'] / peak * 100:.0f}%;background:{PALETTE[0]}'></i></span>"
             f"<span class='num'>{sk_num(t['clicks'])}</span>", f"{sk_num(t['cost'])} {cur}", f"{sk_num(t['cost'] / t['clicks'], 2)} {cur}"] for t in top]
    seen, total = sum(t["clicks"] for t in terms), data["sums"]["M"]["clicks"]
    return panel("violet", "Vyhľadávania", "Čo ľudia hľadali, keď klikli na reklamu",
                 box(rp.table(["Vyhľadávanie", "Kliknutia", "Náklady", "Cena za kliknutie"], rows))
                 + f"<p class='note'>{len(top)} najčastejších vyhľadávaní, zápis s diakritikou a bez nej je spolu. Google ukazuje vyhľadávania "
                   f"len pri časti kliknutí, v tomto mesiaci pri {sk_num(seen / total * 100)} %.</p>")


def reach(data: dict) -> str:
    r = (data.get("reach") or {}).get("M")
    total = data["sums"]["M"]["cost"]
    share = sum(c["cost"] for c in data["campaigns"] if c["channel"] in rp.REACH_CHANNELS) / total if total else 0
    if not r or not r["users"] or share < rp.REACH_SHARE:
        return ""
    bars = "".join(f"<div class='row'><span>{n}</span><span class='track'><i style='width:{v / r['users'] * 100:.1f}%;"
                   f"background:{PALETTE[0]}'></i></span><b>{sk_num(v)}</b><em>{sk_num(v / r['users'] * 100)} %</em></div>"
                   for n, v in (("Oslovení ľudia", r["users"]), ("Videli reklamu aspoň 2×", r["two"]), ("Videli reklamu aspoň 5×", r["five"])))
    return panel("pink", "Zásah", f"Reklamu videlo približne {sk_num(r['users'])} ľudí", box(f"<div class='rows'>{bars}</div>")
                 + f"<p class='note'>Priemerný počet zobrazení na človeka: {sk_num(r['impressions'] / r['users'], 1)}. Ľudia sú bez "
                   "duplicít medzi kampaňami; ide o odhad Googlu.</p>")


def campaigns(data: dict, cfg: dict, cur: str) -> str:
    value = data["has_value"]
    def row(name, c):
        p = c["prev"]
        d = lambda k: f"<small>{rp.delta(c[k], p[k]) or '—'}</small>"
        base = [name, f"{sk_num(c['cost'])} {cur}{d('cost')}", f"{sk_num(c['clicks'])}{d('clicks')}"]
        if value:
            return base + [f"{sk_num(c['conv'], 1)}{d('conv')}", f"{sk_num(c['value'])} {cur}{d('value')}",
                           f"{rp.ratio(c['value'], c['cost'])}<small>predtým {rp.ratio(p['value'], p['cost'])}</small>"]
        return base + [f"{sk_num(c['cost'] / c['clicks'], 2)} {cur}" if c["clicks"] else "—",
                       f"{sk_num(c['clicks'] / c['impressions'] * 100, 1)} %" if c["impressions"] else "—", count(c["conv"])]
    def add(cs):
        keys = ("cost", "clicks", "impressions", "conv", "value")
        return {**{k: sum(c[k] for c in cs) for k in keys}, "prev": {k: sum(c["prev"][k] for c in cs) for k in keys}}
    plain, brand = ([c for c in data["campaigns"] if bool(c["brand"]) == b] for b in (False, True))
    label = lambda c: html.escape(rp.campaign_label(c, cfg))
    rows, strong = [row(label(c), c) for c in plain], set()
    if plain and brand:
        strong.add(len(rows))
        rows.append(row("Spolu bez brandu", add(plain)))
        rows += [row(label(c), c) for c in brand]
    strong.add(len(rows))
    rows.append(row("Účet spolu", {**data["sums"]["M"], "prev": data["sums"]["P"]}))
    head = ["Kampaň", "Náklady", "Kliknutia", *(["Konverzie", "Tržby", "ROAS"] if value else
                                                 ["Cena za kliknutie", "Miera prekliku", "Konverzie"])]
    note = "Menšie číslo je zmena oproti predošlému mesiacu."
    if brand:
        note += " Brand (vyhľadávania vášho mena) uvádzame zvlášť, lebo ním prichádza hlavne ten, kto vás už pozná."
    return panel("blue", "Kampane", "Výsledky jednotlivých kampaní", box(rp.table(head, rows, strong=strong), "short" if len(rows) <= 18 else "") + f"<p class='note'>{note}</p>")


# ---------- text ----------

def summary(text: str, colors: dict[str, str]) -> str:
    """Prvý odsek väčším písmom; aspoň tri po sebe idúce odseky začínajúce tučným menom sú karty vo farbe skupiny."""
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip() and b.strip() != "---"]
    out, run = [], []
    def flush():
        if len(run) >= 3:
            cells = ""
            for b in run:
                m = re.match(r"\*\*(.+?)\*\*:?\s*(.*)", b, re.S)
                hit = max((n for n in colors if rp.fold(m[1]).startswith(rp.fold(n))), key=len, default=None)
                key = colors.get(hit, OTHER)
                cells += f"<div style='--k:{key}'><p><strong>{rp.inline(m[1])}</strong> {rp.inline(' '.join(m[2].split()))}</p></div>"
            out.append(f"<div class='notes'>{cells}</div>")
        else:
            out.extend(rp.md_html(b) for b in run)
        run.clear()
    for i, b in enumerate(blocks):
        if re.match(r"\*\*[^*\d]+?\*\*:?\s+\S", b) and "\n-" not in b:
            run.append(b)
            continue
        flush()
        out.append(f"<div class='lead'>{rp.md_html(b)}</div>" if i == 0 else rp.md_html(b))
    flush()
    return panel("plain", "Zhrnutie", "Čo priniesol tento mesiac", "".join(out))


def steps(tint: str, eyebrow: str, title: str, text: str, kind: str) -> str:
    """Odrážky „**dátum alebo názov** text“ ako riadky s dátumom (time) alebo karty (next); iný tvar je bežný zoznam."""
    text = re.sub(r"(?m)^---\s*$", "", text).strip()
    if not text:
        return ""
    items = re.findall(r"(?ms)^[-*]\s+(.*?)(?=^\s*[-*]\s+|\Z)", text)
    parts = [re.match(r"\*\*(.+?)\*\*:?\s*(.*)", " ".join(i.split())) for i in items]
    if not items or not all(parts) or not re.match(r"[-*]\s", text):
        return panel(tint, eyebrow, title, box(rp.md_html(text)))
    body = "".join(f"<li><b>{rp.inline(m[1])}</b><div>{rp.inline(m[2])}</div></li>" for m in parts)
    return panel(tint, eyebrow, title, f"<ul class='{kind}{' box' if kind == 'time' else ''}'>{body}</ul>")


# ---------- stránka ----------

CSS = """
:root{color-scheme:light;--ink:#1d1b20;--mut:#625d66;--line:#ebe8e4;--track:#efece8;--blue:#257de0;--blue-d:#1757ac;
--head:'Sora',system-ui,sans-serif;--body:'Manrope',system-ui,-apple-system,"Segoe UI",sans-serif}
*{box-sizing:border-box}body{margin:0;background:#fff;color:var(--ink);font:15.5px/1.6 var(--body)}main{max-width:980px;margin:0 auto;padding:36px 24px 48px}
h1,h2,h3{font-family:var(--head);line-height:1.25;text-wrap:balance;letter-spacing:-.01em}p{margin:0 0 12px}ul,ol{padding-left:20px;margin:0 0 12px}li{margin:5px 0}
.eyebrow{font-size:12px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;margin:0 0 4px;color:var(--e,var(--blue-d))}
.who{display:flex;align-items:stretch;gap:28px;margin-bottom:30px}.who div+div{border-left:1px solid var(--line);padding-left:28px}.who small{display:block;font-size:12px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:var(--mut)}
.who b{font-family:var(--head);font-size:23px;font-weight:700;line-height:1.5}.who .act{margin-left:auto;border:0!important;padding:0!important;align-self:center}
.btn{font:600 15px var(--body);color:#fff;background:var(--blue-d);border:0;border-radius:10px;padding:11px 18px;cursor:pointer;text-decoration:none;display:inline-block}.btn:hover{background:#0f4a96}.btn:focus-visible{outline:3px solid #9dc8f7;outline-offset:2px}.btn[hidden]{display:none}
h1{font-size:36px;margin:0 0 6px}.sub{color:var(--mut);margin:0}.rule{width:88px;height:5px;border-radius:3px;background:var(--blue);margin:18px 0 26px}
.blue{--t:#e8f1fe;--e:#1757ac}.violet{--t:#efecfe;--e:#5237c2}.green{--t:#e4f5ec;--e:#0b6b45}.yellow{--t:#fff3d4;--e:#815500}.pink{--t:#fdecf2;--e:#a3265d}.plain{--t:#fff;--e:#1757ac}
.panel{background:var(--t);border-radius:18px;padding:24px;margin:0 0 18px}.panel.plain{border:1px solid #e3dfdb}.panel h2{font-size:20px;margin:0 0 16px}.panel h3{font-size:16px;margin:16px 0 6px}
.box{background:#fff;border-radius:13px;padding:18px 20px;margin:0 0 12px}.note{font-size:13.5px;color:#4b464f;margin:2px 0 0;max-width:82ch}.panel.plain p,.panel.plain li{max-width:78ch}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:0 0 18px}.kpi{background:var(--t);border-radius:18px;padding:18px 18px 12px;display:flex;flex-direction:column;min-width:0}
.kpi strong,.view strong{font-family:var(--head);font-size:27px;font-weight:700;line-height:1.3;white-space:nowrap;letter-spacing:-.02em;margin:0 0 6px}.kpi small{font-size:13.5px;color:#4b464f;line-height:1.5}
.chip b{color:var(--ink);font-weight:700}.chip.ok b{color:#0b6b3a}.chip.low b{color:#a83c00}.spark{margin-top:auto;padding-top:12px}
.lead p{font-size:17.5px;line-height:1.55}.notes{columns:2 340px;column-gap:14px;margin-top:18px}.notes>div{background:#f8f6f4;border-left:5px solid var(--k);border-radius:4px 12px 12px 4px;padding:13px 16px;margin:0 0 12px;break-inside:avoid}.notes p{margin:0;font-size:14.5px}
figure{margin:0}figcaption{font-size:13.5px;color:var(--mut);margin-bottom:6px}svg{width:100%;height:auto;display:block}svg text{font:500 12.5px var(--body);fill:var(--mut)}svg .val{fill:var(--ink);font-weight:700;paint-order:stroke;stroke:#fff;stroke-width:5px;stroke-linejoin:round}
.grid{stroke:#e9e6e2}.axis{stroke:#c9c4bf}.hit{fill:transparent}.mark path{opacity:.5}.mark.now path,.mark:hover path,.mark:focus path{opacity:1}.mark:focus{outline:none}.mark:focus-visible .hit{stroke:#9dc8f7;stroke-width:2}.dot:hover circle,.dot:focus circle{r:7}
.legend{display:flex;flex-wrap:wrap;gap:4px 18px;font-size:13.5px;margin:0 0 12px}.legend i,.key{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:7px;vertical-align:-1px}
.split{display:grid;grid-template-columns:78px 1fr;gap:12px;align-items:center;margin:8px 0;font-size:14.5px}.split>div{display:flex;gap:2px;height:32px}.split i{border-radius:5px;font-style:normal;font-weight:700;font-size:13px;display:flex;align-items:center;padding-left:8px;min-width:4px;white-space:nowrap}.split i:hover,.split i:focus-visible{filter:brightness(1.08)}
.meter{display:inline-block;width:100px;height:8px;border-radius:4px;background:var(--track);margin-right:12px;overflow:hidden;vertical-align:1px}.meter i{display:block;height:100%;border-radius:4px}.meter.wide{display:block;width:100%;height:9px;margin:2px 0 12px}
.views{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:12px;margin-bottom:12px}.view{margin:0}.view strong{display:block;font-size:29px}.view p:last-child{font-size:14px;color:#4b464f;margin:12px 0 0}dl{margin:0;display:flex;flex-wrap:wrap;gap:6px 22px}dt{color:var(--mut);font-size:12.5px}dd{margin:0;font-weight:700}dl.list{display:block}dl.list div{display:flex;justify-content:space-between;gap:12px;padding:5px 0;border-bottom:1px solid var(--line);font-size:14px}dl.list dt{font-size:inherit}
.rows{display:grid;grid-template-columns:minmax(150px,max-content) 1fr auto auto;gap:13px 14px;align-items:center;font-size:14.5px}.rows .row{display:contents}.track{height:10px;border-radius:5px;background:var(--track);overflow:hidden}.track{display:flex;gap:2px}.track i{display:block;height:100%;border-radius:5px;flex:none}.row b{text-align:right;white-space:nowrap}.row em{font-style:normal;color:var(--mut);text-align:right;white-space:nowrap}
.num{display:inline-block;min-width:2.4em}.two{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:12px}.two .box{margin:0}.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14.5px}th,td{padding:9px 10px;border-bottom:1px solid var(--line);text-align:right;vertical-align:top;font-variant-numeric:tabular-nums}tbody tr:last-child>*{border-bottom:0}th:first-child,td:first-child{text-align:left;padding-left:0}th:last-child,td:last-child{padding-right:0}
td{white-space:nowrap}td small{display:block;color:var(--mut);font-size:12.5px}tbody th{font-weight:600;min-width:150px}thead th{color:var(--mut);font-weight:600;font-size:12px;letter-spacing:.03em;text-transform:uppercase}tr.sum>*{font-weight:800;border-top:2px solid #d8d3ce}tr.sum small{font-weight:500}
details{margin:0}summary{cursor:pointer;font-size:14px;font-weight:600;color:var(--e);margin-bottom:10px}
.time,.next{list-style:none;padding:0;margin:0}.time.box{padding:8px 20px}.time li{display:grid;grid-template-columns:104px 1fr;gap:18px;margin:0;padding:11px 0;border-bottom:1px solid var(--line)}.time li:last-child{border:0}.time b{font-family:var(--head);font-size:14.5px;color:var(--e);white-space:nowrap}
.next{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:12px}.next li{background:#fff;border-radius:13px;padding:17px 19px;margin:0;font-size:14.5px}.next b{display:block;font-family:var(--head);font-size:15.5px;line-height:1.35;margin-bottom:6px}
mark{background:#ffe08a;padding:0 3px}.draft{background:#ffe08a;border-radius:10px;padding:10px 16px;margin-bottom:22px;font-weight:700}footer{border-top:1px solid var(--line);padding-top:16px;margin-top:26px;color:var(--mut);font-size:13.5px}
#tip{position:fixed;pointer-events:none;background:#1d1b20;color:#fff;border-radius:7px;padding:6px 10px;font-size:13px;display:none;z-index:2}#tip b{display:block}
@media screen and (max-width:820px){.kpis{grid-template-columns:1fr 1fr}}
@media screen and (max-width:700px){.two{grid-template-columns:1fr}.two svg:not(.spark) text{font-size:13px!important}}
@media screen and (max-width:560px){main{padding:22px 16px 32px}h1{font-size:28px}.who{gap:16px;flex-wrap:wrap}.who div+div{padding-left:16px}.who b{font-size:19px}.who .act{margin:0;width:100%}.kpis{gap:10px}.kpi{padding:14px 14px 10px}.kpi strong{font-size:22px}.panel{padding:18px 14px;border-radius:16px}.box{padding:14px}
.split{grid-template-columns:1fr;gap:4px}.rows{grid-template-columns:1fr auto auto;gap:5px 10px}.rows .row>span:first-child{grid-column:1/-1;margin-top:6px}.time li{grid-template-columns:1fr;gap:2px}svg:not(.spark) text{font-size:21px}svg:not(.spark) .thin{display:none}.meter:not(.wide){display:none}.lead p{font-size:16.5px}}
@page{size:A4;margin:13mm 13mm 16mm;@bottom-left{content:"%(foot)s";font:500 8.5pt 'Manrope',sans-serif;color:#625d66}@bottom-right{content:counter(page) " / " counter(pages);font:500 8.5pt 'Manrope',sans-serif;color:#625d66}}
@media print{*{print-color-adjust:exact;-webkit-print-color-adjust:exact}body{font-size:12px;line-height:1.5}main{max-width:none;padding:0}.act,details,#tip{display:none!important}h1{font-size:29px}.who{margin-bottom:14px}.rule{margin:9px 0 14px}
.kpis{gap:10px;margin-bottom:12px}.kpi{padding:13px 13px 8px;border-radius:14px}.kpi strong{font-size:20.5px}.kpi small{font-size:11.5px}.panel{padding:15px 16px;margin-bottom:11px;border-radius:15px;box-decoration-break:clone;-webkit-box-decoration-break:clone}.panel h2{font-size:16.5px;margin-bottom:11px}.box{padding:13px 15px;margin-bottom:9px}
.lead p{font-size:13.2px}p{margin-bottom:8px}.notes{columns:2;margin-top:10px}.notes>div{padding:9px 13px;margin-bottom:8px}.spark{height:34px;padding-top:5px}.notes p,.next li,.rows,.split,.view p:last-child{font-size:12px}.note,figcaption,.legend{font-size:11.5px}table{font-size:12px}td small{font-size:10.5px}th,td{padding:3px 7px;line-height:1.35}.views{grid-template-columns:repeat(auto-fit,minmax(150px,1fr))}dl.list div{font-size:11.5px;padding:3px 0}thead th{font-size:10px}.eyebrow{font-size:10px}.rows{gap:8px 12px}.next{grid-template-columns:repeat(3,1fr)}.next li{padding:12px 14px}.time li{padding:7px 0}footer{margin-top:10px;padding-top:8px;font-size:10.5px}.view strong{font-size:23px}
figure,tr,li,.short,.box.view,.row,.split,.kpi,.keep{break-inside:avoid}.eyebrow,h2,h3{break-after:avoid}.panel.yellow,.panel.violet,.panel.green,.panel.pink{break-inside:avoid}}
"""

JS = """
const tip=document.getElementById('tip');document.querySelectorAll('.mark').forEach(m=>{const show=()=>{tip.textContent='';
const v=document.createElement('b');v.textContent=m.dataset.v;tip.append(v,m.dataset.l);tip.style.display='block';const r=m.getBoundingClientRect();
tip.style.left=Math.max(4,Math.min(innerWidth-tip.offsetWidth-8,r.left+r.width/2-tip.offsetWidth/2))+'px';tip.style.top=Math.max(4,r.top-tip.offsetHeight+8)+'px'};
const hide=()=>tip.style.display='none';m.addEventListener('pointerenter',show);m.addEventListener('focus',show);m.addEventListener('pointerleave',hide);m.addEventListener('blur',hide)});
(async()=>{const b=document.getElementById('pdf');if(!b||b.href)return;const name=b.dataset.file;
if(!window.claude){if(window.self===window.top){b.hidden=false;b.onclick=()=>window.print()}return}
const d=await window.claude.use('downloads');if(!d)return;const r=await fetch(name).catch(()=>null);if(!r||!r.ok)return;
const data=new Blob([await r.arrayBuffer()],{type:'application/pdf'});b.hidden=false;
b.onclick=async()=>{try{await d.save({filename:name,data})}catch(e){console.warn('PDF sa neuložilo',e)}}})();
"""


def page(data: dict, text: str, cfg: dict, *, agency: str, budget: float | None, model: dict | None, sources: str, draft: bool, leads: dict | None,
         pdf_name: str, pdf_link: str | None) -> str:
    cur = rp.SYMBOLS.get(data["currency"], data["currency"])
    start, end = (date.fromisoformat(x) for x in data["periods"]["M"])
    run = date.fromisoformat(data["run"])
    client, when = cfg.get("title") or data["name"], f"{rp.MONTHS[start.month - 1]} {start.year}"
    main, done, nxt = rp.split_comment(text)
    n = len(data["campaigns"])
    noun = "kampaň" if n == 1 else "kampane" if n < 5 else "kampaní"
    # Odkaz (napr. na Disk) funguje každému; bez neho tlačidlo v artefakte vidia len ľudia z organizácie vlastníka.
    button = (f"<a class='btn' id='pdf' href='{esc(pdf_link)}' target='_blank' rel='noopener'>Stiahnuť PDF</a>" if pdf_link else
              f"<button class='btn' id='pdf' type='button' data-file='{esc(pdf_name)}' hidden>Stiahnuť PDF</button>")
    who = (f"<div><small>Pripravila</small><b>{esc(agency)}</b></div>" if agency else "") + f"<div><small>Pre</small><b>{esc(client)}</b></div>"
    body = (("<div class='draft'>NÁVRH – pred odoslaním klientovi treba skontrolovať a doplniť.</div>" if draft else "")
            + f"<header><div class='who'>{who}<div class='act'>{button}</div></div><p class='eyebrow'>Mesačný report · Google Ads</p>"
              f"<h1>{when[:1].upper()}{when[1:]}</h1><p class='sub'>{start.day}. – {end.day}. {end.month}. {end.year} · {n} {noun} · údaje "
              f"k {run.day}. {run.month}. {run.year}</p><div class='rule'></div></header>"
            + kpis(data, budget, cur, leads) + summary(main, group_colors(groups(data, cfg))) + who_asked(leads) + views(data, None if data["has_value"] else model)
            + trend(data, cur) + split(data, cfg, cur) + searches(data, cur) + views(data, model if data["has_value"] else None) + channels(data, cur) + reach(data) + campaigns(data, cfg, cur)
            + steps("pink", "Naša práca", "Čo sme urobili", done, "time") + steps("green", "Čo ďalej", "Ďalšie kroky", nxt, "next")
            + f"<footer>Zdroj údajov: {sources}. Konverzie z posledných týždňov môžu ešte mierne pribudnúť.</footer>")
    foot = re.sub(r'["\\\n<]', "", f"{agency + ' · ' if agency else ''}{client} · Google Ads, {when}")
    fonts = FONTS.read_text(encoding="utf-8") if FONTS.exists() else ""
    about = (f"Mesačný report kampaní Google Ads: hlavné čísla, zhrnutie, vývoj po mesiacoch, rozdelenie rozpočtu, porovnanie "
             "zdrojov, výsledky kampaní, vykonaná práca a ďalšie kroky. Stránka je na čítanie a dá sa uložiť ako PDF.")
    return (f"<!DOCTYPE html><html lang='sk'><head><meta charset='utf-8'><title>{esc(client)} – {when}</title>"
            f"<meta name=\"claude:search\" content=\"{about}\"><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<meta name='robots' content='noindex,nofollow'><style>{fonts}{CSS.replace('%(foot)s', foot)}</style></head>"
            f"<body><main>{body}</main><div id='tip' role='status'></div><script>{JS}</script></body></html>")

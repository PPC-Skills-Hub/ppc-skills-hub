"""Farebnejšia podoba stránky mesačného reportu (`report_page.py --look farebna`). Modul, nie spúšťaný skript.

Obsah a čísla sú rovnaké ako pri základnej podobe, mení sa len zobrazenie: úvodný pás vo farbe brandu, okná metrík
s vývojom za rok, tržby a náklady v jednom grafe, krivka návratnosti, rozdelenie nákladov a tržieb podľa skupín
(`report-page-config.json`, tretí údaj pravidla kampane alebo text pred pomlčkou), pohľady na tržby ako okná, kampane
v kartách a práca na časovej osi. Lead gen má okná metrík, grafy klikov a nákladov a tabuľku pohľadov na dopyty.

Farby: prvá a druhá z brand manuálu (ak majú kontrast aspoň 3 : 1), ďalšie z overenej palety. Jedna os na graf; farba patrí
skupine, nie poradiu v grafe. Šípka pri zmene nesie význam aj bez farby.
"""
from __future__ import annotations

import html
import re

import report_page as rp
from budget_advisor import sk_num

EXTRA = ["#00a888", "#f2a600", "#6a4ce2", "#ee7fac"]     # overené za modrou a oranžovou (validate_palette.js)
OTHER = "#8a8f98"
MAX_GROUPS = 6
ORANGE = "#f36722"
DARK_INK = {"#f2a600", "#ee7fac", "#00a888"}             # na týchto výplniach je čitateľný tmavý text


def palette(brand: dict) -> list[str]:
    second = brand.get("accent") or ORANGE
    return [brand["color"], second, *EXTRA]


def esc(x) -> str:
    return html.escape(str(x), quote=True)


def lab(k: str) -> str:
    return f"{int(k[5:7])}/{k[2:4]}"


# ---------- okná metrík ----------

def spark(values: list[float], color: str) -> str:
    if len(values) < 3 or max(values) <= 0:
        return ""
    w, h, top = 200, 46, 6
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1
    pts = [(4 + i * (w - 8) / (len(values) - 1), top + (h - 2 * top) * (1 - (v - lo) / span)) for i, v in enumerate(values)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    return (f"<svg class='spark' viewBox='0 0 {w} {h}' aria-hidden='true'><polygon points='4,{h} {line} {w - 4},{h}' fill='{color}' "
            f"opacity='.12'/><polyline points='{line}' fill='none' stroke='{color}' stroke-width='2' stroke-linejoin='round'/>"
            f"<circle cx='{pts[-1][0]:.1f}' cy='{pts[-1][1]:.1f}' r='4' fill='{color}' stroke='#fff' stroke-width='2'/></svg>")


def chip(now: float, before: float, good: str | None, when: str) -> str:
    """Zmena so šípkou. good: up / down = ktorý smer je dobrý, None = bez hodnotenia (náklady)."""
    d = rp.delta(now, before)
    if d is None:
        return ""
    up, same = now > before, d == "0 %"
    tone = "" if same or good is None else (" ok" if up == (good == "up") else " low")
    return f"<small class='chip{tone}'><b>{'→' if same else '↑' if up else '↓'} {d}</b> {when}</small>"


def series(data: dict) -> list[tuple[str, dict]]:
    end = data["periods"]["M"][1]
    return [(k, v) for k, v in sorted(data["months"].items()) if v["cost"] > 0 and k <= end]


def cards(data: dict, budget: float | None, cur: str, pal: list[str]) -> str:
    m, p, y = (data["sums"][k] for k in ("M", "P", "Y"))
    hist = [v for _, v in series(data)]
    per = lambda a, b: a / b if b else 0.0
    def card(i, label, value, fn, good, note=""):
        chips = chip(fn(m), fn(p), good, "medzimesačne") + chip(fn(m), fn(y), good, "medziročne")
        return (f"<div class='card' style='--k:{pal[i]}'><span>{label}</span><strong>{value}</strong>{chips}"
                f"{f'<small>{note}</small>' if note else ''}{spark([fn(v) for v in hist], pal[i])}</div>")
    spent = f"{sk_num(m['cost'] / budget * 100)} % mesačného rozpočtu {sk_num(budget)} {cur}" if budget else ""
    cost = lambda i: card(i, "Náklady na reklamu", f"{sk_num(m['cost'])} {cur}", lambda s: s["cost"], None, spent)
    if data["has_value"]:
        roas = lambda s: per(s["value"], s["cost"])
        buys, before = rp.purchases(data), sum(a["months"]["prev"] for a in data["mix"].values() if a["category"] == "PURCHASE")
        out = [card(0, "Tržby z reklám", f"{sk_num(m['value'])} {cur}", lambda s: s["value"], "up"), cost(1),
               card(2, "Návratnosť (ROAS)", rp.ratio(m["value"], m["cost"]), roas, "up",
                    f"z 1 {cur} reklamy {sk_num(roas(m), 2)} {cur} tržieb"),
               f"<div class='card' style='--k:{pal[4]}'><span>Nákupy</span><strong>{sk_num(buys)}</strong>"
               f"{chip(buys, before, 'up', 'medzimesačne')}"
               + (f"<small>priemerný nákup {sk_num(m['value'] / buys)} {cur}</small>" if buys else "")
               + (spark([v["conv"] for v in hist], pal[4]) if m["conv"] and buys / m["conv"] > 0.95 else "") + "</div>"]
    else:
        out = [card(0, "Kliknutia na web", sk_num(m["clicks"]), lambda s: s["clicks"], "up"), cost(1),
               card(2, "Cena za kliknutie", f"{sk_num(per(m['cost'], m['clicks']), 2)} {cur}",
                    lambda s: per(s["cost"], s["clicks"]), "down"),
               card(4, "Konverzie", sk_num(m["conv"], 1 if m["conv"] % 1 else 0), lambda s: s["conv"], "up")]
    return f"<div class='cards'>{''.join(out)}</div>"


# ---------- grafy ----------

def frame(title: str, peak: float, fmt, legend: str, w: int, h: int, left: int, top: int, bottom: int):
    y = lambda v: top + (h - top - bottom) * (1 - v / peak)
    head = (f"<figure><figcaption>{title}</figcaption>{legend}<svg viewBox='0 0 {w} {h}' role='img' aria-label='{esc(title)}'>")
    for t in (0, peak / 2, peak):
        head += (f"<line class='{'axis' if not t else 'grid'}' x1='{left}' x2='{w}' y1='{y(t):.1f}' y2='{y(t):.1f}'/>"
                 f"<text x='{left - 8}' y='{y(t) + 4:.1f}' text-anchor='end'>{fmt(t)}</text>")
    return head, y


def pair_chart(months, cur: str, pal) -> str:
    """Tržby a náklady po mesiacoch, obe v mene účtu na jednej osi."""
    w, h, left, top, bottom = 980, 300, 84, 22, 28
    legend = (f"<div class='legend'><span><i style='background:{pal[0]}'></i>Tržby z reklám</span>"
              f"<span><i style='background:{pal[1]}'></i>Náklady na reklamu</span></div>")
    out, y = frame(f"Tržby a náklady po mesiacoch ({cur})", rp.nice_max(max(max(v["value"], v["cost"]) for _, v in months)),
                   rp.axis_num, legend, w, h, left, top, bottom)
    band = (w - left) / len(months)
    bar = min(24.0, band * 0.34)
    for i, (k, v) in enumerate(months):
        x0, last = left + band * i + (band - 2 * bar - 2) / 2, i == len(months) - 1
        out += (f"<g class='bar{' now' if last else ''}' tabindex='0' data-v='{sk_num(v['value'])} {esc(cur)} tržby' "
                f"data-l='{sk_num(v['cost'])} {esc(cur)} náklady · ROAS {rp.ratio(v['value'], v['cost'])} · {lab(k)}' "
                f"aria-label='{lab(k)}: tržby {sk_num(v['value'])}, náklady {sk_num(v['cost'])}'>"
                f"<rect class='hit' x='{left + band * i:.1f}' y='{top}' width='{band:.1f}' height='{h - top - bottom}'/>")
        for j, val in enumerate((v["value"], v["cost"])):
            x, r = x0 + j * (bar + 2), min(4, y(0) - y(val))
            if val > 0:
                out += (f"<path style='fill:{pal[j]}' d='M{x:.1f},{y(0):.1f}V{y(val) + r:.1f}q0,-{r:.1f} {r:.1f},-{r:.1f}"
                        f"h{bar - 2 * r:.1f}q{r:.1f},0 {r:.1f},{r:.1f}V{y(0):.1f}Z'/>")
        if last:
            out += f"<text class='val' x='{x0 + bar / 2:.1f}' y='{y(v['value']) - 7:.1f}' text-anchor='middle'>{sk_num(v['value'])}</text>"
        out += f"</g><text x='{left + band * (i + .5):.1f}' y='{h - 8}' text-anchor='middle'>{lab(k)}</text>"
    return out + "</svg></figure>"


def line_chart(title: str, points: list[tuple[str, float]], fmt, color: str) -> str:
    w, h, left, top, bottom = 980, 220, 84, 26, 28
    out, y = frame(title, rp.nice_max(max(v for _, v in points)), fmt, "", w, h, left, top, bottom)
    band = (w - left) / len(points)
    xy = [(left + band * (i + .5), y(v)) for i, (_, v) in enumerate(points)]
    line = " ".join(f"{a:.1f},{b:.1f}" for a, b in xy)
    out += (f"<polygon points='{xy[0][0]:.1f},{y(0):.1f} {line} {xy[-1][0]:.1f},{y(0):.1f}' fill='{color}' opacity='.1'/>"
            f"<polyline points='{line}' fill='none' stroke='{color}' stroke-width='2.5' stroke-linejoin='round'/>")
    top_i = max(range(len(points)), key=lambda i: points[i][1])
    for i, ((k, v), (a, b)) in enumerate(zip(points, xy)):
        out += (f"<g class='bar dot' tabindex='0' data-v='{esc(fmt(v))}' data-l='{k}' aria-label='{k}: {esc(fmt(v))}'>"
                f"<rect class='hit' x='{a - band / 2:.1f}' y='{top}' width='{band:.1f}' height='{h - top - bottom}'/>"
                f"<circle cx='{a:.1f}' cy='{b:.1f}' r='{5.5 if i == len(points) - 1 else 4}' fill='{color}' stroke='#fff' stroke-width='2'/>"
                + (f"<text class='val' x='{a:.1f}' y='{b - 11:.1f}' text-anchor='middle'>{fmt(v)}</text>"
                   if i in (top_i, len(points) - 1) else "")
                + f"</g><text x='{a:.1f}' y='{h - 8}' text-anchor='middle'>{k}</text>")
    return out + "</svg></figure>"


def trend(data: dict, cur: str, pal) -> str:
    months = series(data)
    if len(months) < 2:
        return ""
    if data["has_value"]:
        body = pair_chart(months, cur, pal) + line_chart(
            "Návratnosť reklamy (ROAS) po mesiacoch", [(lab(k), v["value"] / v["cost"] * 100) for k, v in months],
            lambda v: f"{sk_num(v)} %", pal[2])
    else:
        body = line_chart("Kliknutia na web po mesiacoch", [(lab(k), v["clicks"]) for k, v in months], sk_num, pal[0]) \
            + line_chart(f"Náklady na reklamu po mesiacoch ({cur})", [(lab(k), v["cost"]) for k, v in months], sk_num, pal[1])
    rows = [[lab(k), f"{sk_num(v['cost'])} {cur}", sk_num(v["clicks"]),
             *([f"{sk_num(v['value'])} {cur}", rp.ratio(v["value"], v["cost"])] if data["has_value"] else [])]
            for k, v in reversed(months)]
    head = ["Mesiac", "Náklady", "Kliknutia", *(["Tržby", "ROAS"] if data["has_value"] else [])]
    return (f"<section><h2>Vývoj po mesiacoch</h2>{body}<details><summary>Čísla v tabuľke</summary>"
            f"{rp.table(head, rows)}</details></section>")


# ---------- skupiny ----------

def groups(data: dict, cfg: dict) -> list[dict]:
    """Náklady a tržby podľa skupín, zostupne podľa nákladov; nad MAX_GROUPS sa najmenšie zlúčia do „Ostatné“."""
    out: dict[str, dict] = {}
    for c in data["campaigns"]:
        rule = next((r for r in cfg.get("campaigns", []) if r[0] in c["name"]), None)
        name = "Brand" if c["brand"] else rule[2] if rule and len(rule) > 2 else rp.campaign_label(c, cfg).split(" – ")[0]
        g = out.setdefault(name, {"name": name, "cost": 0.0, "value": 0.0})
        g["cost"] += c["cost"]
        g["value"] += c["value"]
    rows = sorted(out.values(), key=lambda g: (g["name"] == "Brand", -g["cost"]))
    if len(rows) > MAX_GROUPS:
        rest = rows[MAX_GROUPS - 1:]
        rows = rows[:MAX_GROUPS - 1] + [{"name": "Ostatné", "cost": sum(g["cost"] for g in rest),
                                         "value": sum(g["value"] for g in rest)}]
    return rows


def group_colors(rows: list[dict], pal) -> dict[str, str]:
    """Skupina → farba, tá istá v grafe aj pri texte."""
    return {g["name"]: OTHER if g["name"] == "Ostatné" else pal[i] for i, g in enumerate(rows)}


def split_bars(data: dict, cfg: dict, cur: str, pal) -> str:
    rows = groups(data, cfg)
    if len(rows) < 2 or not data["has_value"]:
        return ""
    color = group_colors(rows, pal)
    def bar(title, key):
        total = sum(g[key] for g in rows) or 1
        parts = "".join(
            f"<i class='bar' tabindex='0' style='flex:{g[key] / total:.4f};background:{color[g['name']]};"
            f"color:{'#0b0b0b' if color[g['name']] in DARK_INK else '#fff'}' data-v='{sk_num(g[key])} {esc(cur)}' "
            f"data-l='{esc(g['name'])} · {sk_num(g[key] / total * 100)} %' aria-label='{esc(g['name'])}: {sk_num(g[key] / total * 100)} %'>"
            f"{f'{sk_num(g[key] / total * 100)} %' if g[key] / total >= .06 else ''}</i>" for g in rows if g[key] > 0)
        return f"<div class='split'><span>{title}</span><div>{parts}</div></div>"
    legend = "".join(f"<span><i style='background:{color[g['name']]}'></i>{esc(g['name'])}</span>" for g in rows)
    peak = max(g["value"] / g["cost"] for g in rows if g["name"] != "Brand" and g["cost"]) or 1
    table = [[f"<i class='key' style='background:{color[g['name']]}'></i>{esc(g['name'])}", f"{sk_num(g['cost'])} {cur}",
              f"{sk_num(g['value'])} {cur}",
              ("" if g["name"] == "Brand" else
               f"<span class='meter'><i style='width:{g['value'] / g['cost'] / peak * 100 if g['cost'] else 0:.0f}%;"
               f"background:{color[g['name']]}'></i></span>") + rp.ratio(g["value"], g["cost"])] for g in rows]
    return (f"<section><h2>Kam išli peniaze a čo priniesli</h2><div class='legend'>{legend}</div>"
            + bar("Náklady", "cost") + bar("Tržby", "value") + rp.table(["Skupina", "Náklady", "Tržby", "ROAS"], table)
            + "<p class='note'>Skupina, ktorá má v tržbách väčší podiel než v nákladoch, má nadpriemernú návratnosť. Brand do "
              "porovnania nepatrí: hľadajú ho najmä ľudia, ktorí vás už poznajú.</p></section>")


# ---------- pohľady, kanály, text ----------

def views_shop(data: dict, store: dict | None, vat: float | None, cur: str, pal) -> str:
    base = rp.views_shop(data, store, vat, cur)
    if not base:
        return ""
    cost, ads, ga = data["sums"]["M"]["cost"], data["sums"]["M"]["value"], (data.get("ga4") or {}).get("ads")
    rows = [("Google Ads", ads, rp.purchases(data))]
    if ga:
        rows.append(("Google Analytics", ga["revenue"], ga["orders"]))
    if store:
        rows.append(("E-shop, objednávky z reklám" if store["has_source"] else "E-shop, všetky zdroje", store["net"], store["orders"]))
    peak = max(v for _, v, _ in rows) or 1
    boxes = "".join(
        f"<div class='view' style='--k:{pal[i]}'><span>{n}</span><strong>{sk_num(v)} {cur}</strong><div class='meter wide'>"
        f"<i style='width:{v / peak * 100:.0f}%;background:{pal[i]}'></i></div><dl>"
        + (f"<div><dt>bez DPH</dt><dd>{sk_num(v / vat)} {cur}</dd></div>" if vat else "")
        + f"<div><dt>nákupy</dt><dd>{sk_num(o)}</dd></div><div><dt>tržby ÷ náklady</dt><dd>{rp.ratio(v, cost)}</dd></div></dl></div>"
        for i, (n, v, o) in enumerate(rows))
    return re.sub(r"<div class='scroll'>.*?</div>", lambda m: f"<div class='views'>{boxes}</div>", base, count=1, flags=re.S)


def channels(data: dict, cur: str, pal) -> str:
    ch = (data.get("ga4") or {}).get("channels")
    if not ch:
        return ""
    key = "revenue" if data["has_value"] else "sessions"
    paid = {"Paid Shopping", "Paid Search", "Cross-network", "Display", "Paid Video"}
    rows = sorted(((rp.CHANNELS.get(k, k), v[key], k in paid) for k, v in ch.items() if v[key] > 0), key=lambda r: -r[1])
    if len(rows) < 2:
        return ""
    if len(rows) > rp.CHANNEL_TOP:
        rest = rows[rp.CHANNEL_TOP - 1:]
        rows = rows[:rp.CHANNEL_TOP - 1] + [("Ostatné spolu", sum(r[1] for r in rest), False)]
    peak, total = rows[0][1], sum(r[1] for r in rows)
    unit = f" {cur}" if data["has_value"] else ""
    bars = "".join(f"<div class='row'><span class='name'>{esc(n)}</span><span class='track'><i style='width:{max(v / peak * 100, .6):.1f}%;"
                   f"background:{pal[0] if g else OTHER}'></i><b>{sk_num(v)}{unit}</b><em>{sk_num(v / total * 100)} %</em></span></div>"
                   for n, v, g in rows)
    title = "Odkiaľ prišli tržby celého e-shopu" if data["has_value"] else "Odkiaľ prišli návštevy webu"
    return (f"<section><h2>{title}</h2><div class='legend'><span><i style='background:{pal[0]}'></i>Platené kanály Googlu</span>"
            f"<span><i style='background:{OTHER}'></i>Ostatné zdroje</span></div><div class='bars'>{bars}</div>"
            "<p class='note'>Podľa Google Analytics. Návštevy bez súhlasu s meraním tu chýbajú, preto ich je menej než "
            "kliknutí na reklamy.</p></section>")


def summary(text: str, colors: dict[str, str]) -> str:
    """Úvodné odseky veľkým písmom, súvislý rad odsekov začínajúcich tučným menom ako karty."""
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip() and b.strip() != "---"]
    out, run = [], []
    def flush():
        if len(run) >= 3:
            cells = ""
            for b in run:
                m = re.match(r"\*\*(.+?)\*\*:?\s*(.*)", b, re.S)
                key = next((c for n, c in colors.items() if rp.fold(m[1]).startswith(rp.fold(n))), OTHER)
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
    return f"<section><h2>Zhrnutie mesiaca</h2>{''.join(out)}</section>" if out else ""


def steps(title: str, text: str, kind: str) -> str:
    """Odrážky „**dátum alebo názov** text“ ako časová os alebo karty; iný tvar ostane bežným zoznamom."""
    text = re.sub(r"(?m)^---\s*$", "", text).strip()
    if not text:
        return ""
    items = re.findall(r"(?ms)^[-*]\s+(.*?)(?=^\s*[-*]\s+|\Z)", text)
    parts = [re.match(r"\*\*(.+?)\*\*:?\s*(.*)", " ".join(i.split())) for i in items]
    if not items or not all(parts) or not re.match(r"[-*]\s", text.strip()):
        return f"<section><h2>{title}</h2>{rp.md_html(text)}</section>"
    body = "".join(f"<li><b>{rp.inline(m[1])}</b><div>{rp.inline(m[2])}</div></li>" for m in parts)
    return f"<section><h2>{title}</h2><ul class='{kind}'>{body}</ul></section>"


CSS = """
body{background:#eef2f6}main{max-width:1080px}section{border:0;border-radius:18px;box-shadow:0 1px 2px rgba(20,40,60,.06),0 6px 20px rgba(20,40,60,.05);padding:28px}
h2{font-size:23px}.top{background:#fff;border-radius:18px 18px 0 0;padding:18px 28px;display:flex;justify-content:space-between;align-items:center;gap:20px;min-height:76px}
.top img{height:42px;max-width:220px;object-fit:contain}.top span{color:var(--mut);font-size:15px}
.hero{background:var(--c);color:#fff;border-radius:0 0 18px 18px;padding:30px 28px 92px}.hero.solo{border-radius:18px}.hero h1{font-size:36px}.hero p{margin:6px 0 0;font-size:17px}
.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin:-66px 16px 20px}
.card{background:#fff;border-radius:16px;padding:18px 18px 12px;box-shadow:0 6px 20px rgba(20,40,60,.10);display:flex;flex-direction:column;min-width:0}
.card>span,.view>span{color:var(--mut);font-size:14.5px}.card>span:before,.view>span:before{content:"";display:inline-block;width:12px;height:12px;border-radius:4px;background:var(--k);margin-right:8px;vertical-align:-1px}.card strong,.view strong{font-family:%(font)s;font-size:29px;line-height:1.25;margin:2px 0 8px;font-weight:600;white-space:nowrap}
.card small{display:block;margin:1px 0}.chip b{color:var(--ink);font-weight:650}.chip.ok b{color:#006c10}.chip.low b{color:#a83c00}.spark{margin-top:auto;padding-top:10px}
.legend{display:flex;flex-wrap:wrap;gap:6px 20px;font-size:14px;margin:6px 0 10px}.legend i,.key{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:8px;vertical-align:-1px}
figure+figure{margin-top:26px}.bar path{opacity:.5}.bar.dot circle{transition:r .1s}.bar.dot:hover circle,.bar.dot:focus circle{r:7}
.split{display:grid;grid-template-columns:80px 1fr;gap:12px;align-items:center;margin:10px 0;font-size:15px}.split>div{display:flex;gap:2px;height:34px}
.split i{border-radius:5px;font-style:normal;font-weight:600;font-size:13.5px;display:flex;align-items:center;padding-left:8px;min-width:4px;white-space:nowrap}.split i:hover,.split i:focus{filter:brightness(1.1);outline:none}
.split+.scroll{margin-top:16px}.meter{display:inline-block;width:110px;height:8px;border-radius:4px;background:#e9edf2;margin-right:12px;overflow:hidden;vertical-align:1px}.meter i{display:block;height:100%%;border-radius:4px}.meter.wide{display:block;width:100%%;height:10px;margin:4px 0 12px}
.views{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%%,260px),1fr));gap:16px}.view{background:#f6f9fc;border-radius:14px;padding:18px 20px}.view strong{display:block;font-size:31px}
dl{margin:0;display:flex;flex-wrap:wrap;gap:6px 26px}dt{color:var(--mut);font-size:13px}dd{margin:0;font-weight:600}
.track em{white-space:nowrap;font-style:normal;color:var(--mut);font-size:13.5px}.track{padding-right:140px}
.lead p{font-size:19px;line-height:1.55}.notes{columns:2 360px;column-gap:14px;margin-top:18px}.notes>div{background:#f6f9fc;border-radius:4px 14px 14px 4px;border-left:5px solid var(--k);padding:15px 18px;margin:0 0 14px;break-inside:avoid}
.notes p{margin:0;font-size:15.5px}.notes strong:first-child{font-family:%(font)s;font-weight:600}
.time,.next{list-style:none;padding:0;margin:0}.time li{display:grid;grid-template-columns:104px 1fr;gap:20px;margin:0;padding:0 0 18px;max-width:none;position:relative}.time li b{color:var(--c);font-family:%(font)s;font-weight:600;text-align:right;white-space:nowrap}
.time li div{border-left:2px solid #d5dee8;padding:0 0 4px 22px;margin-bottom:-18px;padding-bottom:20px;max-width:74ch}.time li div:before{content:"";position:absolute;left:119px;top:7px;width:12px;height:12px;border-radius:50%%;background:var(--c);border:2px solid #fff}
.next{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%%,280px),1fr));gap:16px}.next li{margin:0;background:#f6f9fc;border-radius:14px;padding:18px 20px;max-width:none}.next b{display:block;font-family:%(font)s;font-weight:600;font-size:17px;margin-bottom:6px;line-height:1.35}
@media(max-width:820px){.cards{grid-template-columns:1fr 1fr}}
@media(max-width:560px){.cards{margin:-70px 8px 16px;gap:10px}.card{padding:14px 14px 10px}.card strong{font-size:23px}.top{padding:14px 18px}.hero{padding:24px 18px 88px}.hero h1{font-size:27px}section{padding:20px 16px}.split{grid-template-columns:1fr;gap:4px}.time li{grid-template-columns:1fr;gap:2px}.time li b{text-align:left}.time li div{border:0;padding-left:0}.time li div:before{display:none}svg:not(.spark) text{font-size:20px}.meter:not(.wide){display:none}.track{padding-right:130px}.lead p{font-size:17px}}
@media print{body{background:#fff}section{box-shadow:none;border-radius:0;padding:16px 0}.hero{padding-bottom:80px}.card{box-shadow:none;border:1px solid var(--line);break-inside:avoid}.cards{grid-template-columns:repeat(4,1fr);gap:10px;margin:-60px 10px 10px}.card strong{font-size:20px}.notes>div,.view,.next li,.split,.time li{break-inside:avoid}.lead p{font-size:15px}.next{grid-template-columns:repeat(3,1fr)}}
"""


def sections(data, text, cfg, brand, *, budget, vat, store, leads, title, when, cur) -> str:
    """Telo stránky od hlavičky po ďalšie kroky."""
    pal = palette(brand)
    main, done, nxt = rp.split_comment(text)
    views = views_shop(data, store, vat, cur, pal) if data["has_value"] else \
        rp.views_leads(data, leads, cfg).replace("<table>", "<table class='text'>", 1)
    # Logo na bielom páse nad farebným: manuály často zakazujú logo na farebnom podklade.
    top = f"<div class='top'><img alt='{esc(title)}' src='{brand['logo']}'><span>Mesačný report</span></div>" if brand["logo"] else ""
    return (f"{top}<div class='hero{'' if top else ' solo'}'><h1>Google Ads – {when}</h1><p>{esc(title)}</p></div>"
            + cards(data, budget, cur, pal) + summary(main, group_colors(groups(data, cfg), pal)) + trend(data, cur, pal) + split_bars(data, cfg, cur, pal)
            + views + channels(data, cur, pal) + rp.reach_section(data) + rp.campaigns(data, cfg, cur)
            + steps("Čo sme urobili", done, "time") + steps("Ďalšie kroky", nxt, "next"))

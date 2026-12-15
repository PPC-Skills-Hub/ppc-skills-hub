#!/usr/bin/env python3
"""
Stránka mesačného reportu pre klienta (jeden HTML súbor)
========================================================

ÚČEL
    Spojí čísla (`monthly_report.py`, GA4, evidencia dopytov alebo export objednávok) a schválený komentár
    (`/mesacny-komentar`) do jednej stránky: hlavné čísla, zhrnutie, vývoj po mesiacoch, „jeden mesiac, viac pohľadov“,
    kampane s brandom zvlášť, čo sme urobili a ďalšie kroky. Súbor je sebestačný (bez externých odkazov), otvorí sa
    v prehliadači a dá sa vytlačiť do PDF. Skript nič nezverejňuje a v účtoch LEN ČÍTA.

    Jeden mesiac, viac pohľadov:
      - e-shop: tržby podľa Google Ads, podľa GA4 (návštevy google / cpc) a podľa e-shopu po stornách a vratkách
        (len s exportom objednávok); pri `value_vat` v konfigurácii aj bez DPH
      - lead gen: kontakty podľa Google Ads, podľa GA4 a dopyty v evidencii klienta (len počty, žiadne mená)

    Poistky pred odovzdaním:
      - text prejde kontrolou `client_text_check.py` (čísla oproti zdrojom, zakázané slová); FAIL alebo miesto
        [overiť] = výstup len ako NÁVRH s pásom na vrchu (prepínač --draft), bez neho sa stránka nevytvorí
      - úvod pre používateľa a „Interné poznámky“ sa do stránky nedostanú; komentár bez čiary `---` skript odmietne
      - rovnakou kontrolou slov prejde aj hotová stránka (názvy kampaní, nadpisy, vysvetlivky)

POUŽITIE
    python3 scripts/report_page.py --client svetloshop --month 2026-11 --comment <komentár.md> [--draft]
        [--monthly-budget N] [--numbers <ďalší zdroj čísel>] [--allow <číslo>]
        [--look farebna] [--store <objednávky.csv>] [--leads <evidencia.csv>] [--refresh] [--out <súbor.html>]

    --comment   súbor komentára v tvare z playbooku `mesacny-komentar-skill.md`
    --refresh   načítať čísla znova; bez neho sa použije uložená snímka mesiaca, aby sa po úprave textu nemenili
    --store     CSV objednávok: Dátum, Suma (alebo „Suma bez DPH“), voliteľne Vrátené, Stav, Zdroj
    --leads     CSV evidencie: Dátum, voliteľne Zdroj, Typ, Relevantnosť alebo Kvalita

    Výstup: clients/<klient>/reports/mesacny/YYYY-MM.html a vedľa neho snímka čísel YYYY-MM.json.

NASTAVENIE
    operations/report-page-config.json (názvy kampaní pre klienta, udalosti GA4, cesty k CSV), ga4_property
    a value_vat z operations/daily-check-config.json, farby a logo z clients/<klient>/brand/brand.json.

OBMEDZENIA
    Len Google Ads, len mesiac (nie štvrťrok). Google Ads ráta konverziu ku dňu kliku a posledné týždne ešte dobiehajú,
    GA4 ku dňu nákupu. GA4 nevidí návštevy bez súhlasu s meraním.
"""
from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import base64
import csv
import html
import io
import json
import re
import subprocess
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

from budget_advisor import build_client, sk_num
from client_text_check import VERIFY_RE, check, client_part, read_source
from landing_page_priority import ga4_report
from search_structure import load_accounts
from text_checks import Sources, fold, source_values

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "operations" / "report-page-config.json"
MONTHS = ["január", "február", "marec", "apríl", "máj", "jún", "júl", "august", "september", "október", "november",
          "december"]
SYMBOLS = {"EUR": "€", "CZK": "Kč", "HUF": "Ft"}
DEFAULT_COLOR = "#257de0"
CHANNELS = {"Paid Shopping": "Nákupy Google (platené)", "Paid Search": "Platené vyhľadávanie",
            "Organic Search": "Neplatené vyhľadávanie", "Cross-network": "Viac sietí Googlu (napr. Performance Max)",
            "Paid Social": "Platené sociálne siete", "Direct": "Priame návštevy", "Referral": "Odkazy z iných webov",
            "Organic Social": "Neplatené sociálne siete", "Display": "Obsahová sieť", "Email": "E-mail",
            "AI Assistant": "AI asistenti", "Unassigned": "Nezaradené", "Organic Shopping": "Nákupy Google (neplatené)",
            "Paid Video": "Platené video", "Organic Video": "Neplatené video", "Paid Other": "Ostatné platené"}
CHANNEL_TOP = 7
KINDS = {"SEARCH": "vyhľadávanie", "SHOPPING": "Nákupy Google", "PERFORMANCE_MAX": "Performance Max",
         "DEMAND_GEN": "Demand Gen", "DISPLAY": "obsahová sieť", "VIDEO": "video"}
REACH_CHANNELS = {"DISPLAY", "VIDEO", "DEMAND_GEN"}
REACH_SHARE = 0.5          # zásah patrí na stránku, keď kampane na dosah tvoria aspoň polovicu nákladov
MIN_CONV_COST = 5          # cenu za konverziu ukáž až od toľkých konverzií


# ---------- CSV od klienta ----------

def read_rows(text: str, columns: dict[str, tuple[str, ...]]) -> tuple[list[dict], dict[str, str]]:
    """Riadky CSV s internými názvami stĺpcov (podľa začiatku hlavičky bez diakritiky) a pôvodné hlavičky."""
    text = text.lstrip("﻿")
    first = text.splitlines()[0] if text.strip() else ""
    sep = max(",;\t", key=first.count)
    reader = csv.reader(io.StringIO(text), delimiter=sep)
    head = next(reader, [])
    found: dict[str, int] = {}
    for i, h in enumerate(head):
        for key, starts in columns.items():
            if key not in found and fold(h.strip()).startswith(starts):
                found[key] = i
                break
    rows = [{k: (r[i].strip() if i < len(r) else "") for k, i in found.items()} for r in reader if any(c.strip() for c in r)]
    return rows, {k: head[i] for k, i in found.items()}


def parse_day(text: str) -> date | None:
    text = re.sub(r"\s+", "", text.split("T")[0]) if "T" in text else text.strip()
    iso = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
    sk = re.match(r"(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})", text)
    try:
        if iso:
            return date(*map(int, iso.groups()))
        if sk:
            return date(int(sk[3]), int(sk[2]), int(sk[1]))
    except ValueError:
        pass
    return None


def parse_money(text: str) -> float:
    """„1 234,50 €“, „1.234,50“ aj „1234.50“. Prázdne = 0; nečitateľná suma je chyba, nie nula."""
    t = re.sub(r"[^\d,.\-]", "", text)
    if not t:
        if text.strip():
            raise ValueError(f"nečitateľná suma „{text}“")
        return 0.0
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    else:
        t = t.replace(",", ".")
    return float(t)


def is_google_ads(source: str) -> bool:
    s = fold(source)
    return "google" in s and any(re.search(rf"\b{w}", s) for w in ("cpc", "ads", "ppc", "reklam"))


def in_month(rows: list[dict], start: date, end: date) -> tuple[list[dict], int]:
    """Riadky mesiaca a počet riadkov s nečitateľným dátumom (tie sa nesmú stratiť potichu)."""
    out, bad = [], 0
    for r in rows:
        d = parse_day(r.get("date", ""))
        if d is None:
            bad += 1
        elif start <= d <= end:
            out.append(r)
    return out, bad


def store_summary(text: str, start: date, end: date, vat: float | None) -> dict:
    """Objednávky e-shopu za mesiac po stornách a vratkách. Sumy prevedie na úroveň s DPH, ak pozná sadzbu."""
    rows, heads = read_rows(text, {"date": ("datum",), "value": ("suma", "hodnota", "celkom", "cena"),
                                   "refund": ("vraten", "refund", "dobropis"), "status": ("stav",), "source": ("zdroj",)})
    if not {"date", "value"} <= set(heads):
        raise ValueError("export objednávok musí mať stĺpce Dátum a Suma")
    net = "bez dph" in fold(heads["value"])
    if net and not vat:
        raise ValueError("sumy sú bez DPH, ale účet nemá `value_vat`; s Google Ads sa nedajú porovnať")
    rows, bad = in_month(rows, start, end)
    has_source = "source" in heads
    if has_source:
        rows = [r for r in rows if is_google_ads(r["source"])]
    cancelled = [r for r in rows if re.search(r"storn|zrusen", fold(r.get("status", "")))]
    live = [r for r in rows if r not in cancelled]
    k = vat if net else 1.0
    gross = sum(parse_money(r["value"]) for r in live) * k
    refunds = sum(abs(parse_money(r.get("refund", ""))) for r in live) * k
    return {"orders": len(live), "cancelled": len(cancelled), "gross": gross, "refunds": refunds,
            "net": gross - refunds, "has_source": has_source, "bad_dates": bad}


def leads_summary(text: str, start: date, end: date) -> dict:
    """Počty dopytov z evidencie klienta. Mená ani poznámky sa nečítajú."""
    rows, heads = read_rows(text, {"date": ("datum",), "source": ("zdroj",), "type": ("typ",),
                                   "quality": ("relevant", "kvalita"), "status": ("stav",)})
    if "date" not in heads:
        raise ValueError("evidencia dopytov musí mať stĺpec Dátum")
    rows, bad = in_month(rows, start, end)
    rows = [r for r in rows if "duplic" not in fold(r.get("quality", ""))]
    good = [r for r in rows if fold(r.get("quality", "")).startswith(("relevant", "kvalifik"))]
    firms = [r for r in rows if fold(r.get("type", "")).startswith("firm")]
    return {"total": len(rows), "good": len(good) if "quality" in heads else None,
            "firms": len(firms) if "type" in heads else None,
            "good_firms": len([r for r in good if r in firms]) if {"type", "quality"} <= set(heads) else None,
            "ads": len([r for r in rows if is_google_ads(r["source"])]) if "source" in heads else None,
            "no_source": len([r for r in rows if not r["source"]]) if "source" in heads else None, "bad_dates": bad}


# ---------- čísla ----------

def fetch_contacts(account: dict, start: str, end: str) -> list[dict]:
    """Všetky konverzné akcie účtu v mesiaci (aj sekundárne) pre lead gen."""
    ga = build_client(account["login_customer_id"]).get_service("GoogleAdsService")
    prefix, out = account.get("campaign_prefix"), {}
    for r in ga.search(customer_id=account["customer_id"], query=f"""
            SELECT campaign.name, segments.conversion_action_name, metrics.all_conversions FROM campaign
            WHERE segments.date BETWEEN '{start}' AND '{end}' AND metrics.all_conversions > 0"""):
        if not prefix or r.campaign.name.startswith(prefix):
            n = r.segments.conversion_action_name
            out[n] = out.get(n, 0.0) + r.metrics.all_conversions
    return [{"name": k, "count": v} for k, v in sorted(out.items(), key=lambda x: -x[1])]


def fetch_ga4(prop: str, start: str, end: str, has_value: bool, events: list[str]) -> dict:
    rows = ga4_report(prop, start, end, ["sessionDefaultChannelGroup", "sessionSourceMedium"],
                      ["sessions", "transactions", "purchaseRevenue"])
    rows = [r for r in rows if "tagassistant" not in r[1]]          # naše testy merania nie sú návštevy klienta
    channels: dict[str, dict] = {}
    for ch, _, s, t, v in rows:
        c = channels.setdefault(ch, {"sessions": 0, "orders": 0, "revenue": 0.0})
        c["sessions"] += int(s)
        c["orders"] += int(float(t))
        c["revenue"] += float(v)
    ads = [r for r in rows if r[1] == "google / cpc"]
    out = {"channels": channels, "ads": {"sessions": sum(int(r[2]) for r in ads), "orders": sum(int(float(r[3])) for r in ads),
                                         "revenue": sum(float(r[4]) for r in ads)}}
    if events and not has_value:
        ev = ga4_report(prop, start, end, ["eventName"], ["eventCount"], equals={"sessionSourceMedium": "google / cpc"})
        out["events"] = {n: int(c) for n, c in ev if n in events}
    return out


def collect(account: dict, month: str, cfg: dict, args) -> dict:
    """Snímka mesiaca: výstup monthly_report.py (čísla aj text na kontrolu), GA4 a kontakty."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "m.json"
        cmd = [sys.executable, str(ROOT / "scripts" / "monthly_report.py"), "--client", account["client"],
               "--month", month, "--json", str(path)]
        if args.monthly_budget:
            cmd += ["--monthly-budget", str(args.monthly_budget)]
        run = subprocess.run(cmd, capture_output=True, text=True)
        if run.returncode or not path.exists():
            raise SystemExit(f"monthly_report.py nevrátil čísla: {(run.stderr or run.stdout).strip()[-400:]}")
        raw = json.loads(path.read_text(encoding="utf-8"))
    keep = ("cost", "clicks", "impressions", "conv", "value")
    data = {k: raw[k] for k in ("client", "name", "currency", "run", "months", "periods", "sums", "mix", "has_value")}
    data["campaigns"] = [{**{k: c[k] for k in (*keep, "id", "name", "channel", "brand")},
                          "prev": {k: c["prev"][k] for k in keep}} for c in raw["campaigns"]]
    data["reach"] = (raw.get("reach") or {}).get("account")
    data["text"] = run.stdout
    start, end = data["periods"]["M"]
    data["notes"] = []
    if account.get("ga4_property"):
        try:
            data["ga4"] = fetch_ga4(account["ga4_property"], start, end, data["has_value"], cfg.get("ga4_events", []))
            if account.get("campaign_prefix"):                      # zdieľaný účet: google / cpc nesie aj cudzie kampane
                data["ga4"].pop("ads")
                data["ga4"].pop("events", None)
        except SystemExit as e:                                     # GA4 je doplnok, stránka má vyjsť aj bez neho
            data["notes"].append(f"GA4 sa nepodarilo načítať, pohľad chýba: {str(e)[:160]}")
        except Exception as e:  # noqa: BLE001
            data["notes"].append(f"GA4 sa nepodarilo načítať, pohľad chýba: {str(e)[:160]}")
    if not data["has_value"]:
        data["contacts"] = fetch_contacts(account, start, end)
    return data


# ---------- text ----------

def split_comment(text: str) -> tuple[str, str, str]:
    """Komentár → (zhrnutie, čo sme urobili, ďalšie kroky) podľa nadpisov z playbooku."""
    parts: dict[str, list[str]] = {"main": [], "done": [], "next": []}
    where, level = "main", 0
    for ln in text.splitlines():
        m = re.match(r"(#+)\s+(.*)", ln)
        if m:
            t = fold(m.group(2))
            if re.match(r"co sme\b.*\b(urobili|upravili)", t):
                where, level = "done", len(m.group(1))
                continue
            if t.startswith("dalsie kroky"):
                where, level = "next", len(m.group(1))
                continue
            if where != "main" and len(m.group(1)) <= level:
                where = "main"
            if where == "main" and len(m.group(1)) <= 2:      # „Kampane v Google Ads“ nahrádza nadpis stránky
                continue
        parts[where].append(ln)
    return tuple("\n".join(v).strip() for v in (parts["main"], parts["done"], parts["next"]))


def inline(text: str) -> str:
    t = html.escape(re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text))
    t = re.sub(r"(?<=\d) (?=\d{3}(?!\d)|[%€×]|Kč|Ft)", "\u00a0", t)     # „1 095 €“ sa nesmie zalomiť
    t = VERIFY_RE.sub(lambda m: f"<mark>{m.group(0)}</mark>", t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = t.replace("**", "")
    return re.sub(r"`([^`]+)`", r"\1", t)


def md_html(text: str) -> str:
    """Malá podmnožina markdownu (odseky, podnadpisy, odrážky, tabuľky, tučné). Všetko ostatné sa vypíše ako text."""
    out: list[str] = []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = [ln for ln in block.splitlines() if ln.strip() and ln.strip() != "---"]
        while lines:
            first = lines[0].strip()
            if first.startswith("#"):
                out.append(f"<h3>{inline(first.lstrip('# '))}</h3>")
                lines = lines[1:]
            elif re.match(r"([-*]|\d+\.)\s", first):
                items: list[str] = []
                tag = "ol" if first[0].isdigit() else "ul"
                while lines and not lines[0].lstrip().startswith("#"):
                    m = re.match(r"\s*(?:[-*]|\d+\.)\s+(.*)", lines[0])
                    if m:
                        items.append(m.group(1))
                    else:
                        items[-1] += " " + lines[0].strip()
                    lines = lines[1:]
                out.append(f"<{tag}>" + "".join(f"<li>{inline(i)}</li>" for i in items) + f"</{tag}>")
            elif first.startswith("|") and len(lines) > 1 and re.match(r"^\|[\s:|-]+\|?$", lines[1].strip()):
                cells = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in lines if ln.strip().startswith("|")]
                out.append(table(cells[0], cells[2:], raw=False))
                lines = [ln for ln in lines if not ln.strip().startswith("|")]
            else:
                para: list[str] = []
                while lines and not re.match(r"\s*(#|[-*]\s|\d+\.\s)", lines[0]):
                    para.append(lines[0].strip())
                    lines = lines[1:]
                if not para:
                    para, lines = [lines[0].strip()], lines[1:]
                out.append(f"<p>{inline(' '.join(para))}</p>")
    return "\n".join(out)


# ---------- stavebné kamene stránky ----------

def table(head: list[str], rows: list[list[str]], raw: bool = True, strong: set[int] = frozenset()) -> str:
    esc = (lambda x: x) if raw else inline
    h = "".join(f"<th scope='col'>{esc(c)}</th>" for c in head)
    b = "".join(f"<tr{' class=sum' if i in strong else ''}>" + "".join(
        f"<th scope='row'>{esc(c)}</th>" if j == 0 else f"<td>{esc(c)}</td>" for j, c in enumerate(r)) + "</tr>"
        for i, r in enumerate(rows))
    return f"<div class='scroll'><table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>"


def delta(a: float, b: float) -> str | None:
    """Zmena v %. Od päťnásobku (kampaň, ktorá predtým takmer nebežala) percento nič nehovorí."""
    if not b:
        return None
    if a / b >= 5:
        return "viac než 5×"
    pct = round((a / b - 1) * 100)
    return f"{pct:+d} %".replace("-", "−") if pct else "0 %"


def ratio(v: float, cost: float) -> str:
    return f"{sk_num(v / cost * 100)} %" if cost else "—"


def nice_max(v: float) -> float:
    if v <= 0:
        return 1
    e = 10 ** (len(str(int(v))) - 1) if v >= 1 else 1
    return next(k * e for k in (1, 1.5, 2, 3, 4, 5, 6, 8, 10) if k * e >= v)


def axis_num(v: float) -> str:
    """Popis osi: od milióna skrátene, aby sa zmestil (forinty)."""
    return f"{sk_num(v / 1e6, 2).rstrip('0').rstrip(',')} mil." if v >= 1e6 else sk_num(v)


def column_chart(title: str, points: list[tuple[str, float]], unit: str) -> str:
    """Stĺpce po mesiacoch, posledný (hodnotený) zvýraznený. Hodnoty aj v bublinke a v tabuľke pod grafmi."""
    w, h, left, top, bottom = 520, 210, 60, 22, 26
    peak = nice_max(max(v for _, v in points))
    band = (w - left) / len(points)
    bar = min(24.0, band * 0.66)
    y = lambda v: top + (h - top - bottom) * (1 - v / peak)
    out = [f"<figure><figcaption>{html.escape(title)}</figcaption><svg viewBox='0 0 {w} {h}' role='img' "
           f"aria-label='{html.escape(title, quote=True)}'>"]
    for t in (0, peak / 2, peak):
        out.append(f"<line class='{'axis' if not t else 'grid'}' x1='{left}' x2='{w}' y1='{y(t):.1f}' y2='{y(t):.1f}'/>"
                   f"<text x='{left - 8}' y='{y(t) + 4:.1f}' text-anchor='end'>{axis_num(t)}</text>")
    for i, (label, v) in enumerate(points):
        x, last = left + band * i + (band - bar) / 2, i == len(points) - 1
        yy, base = y(v), y(0)
        r = min(4, base - yy)
        shape = (f"M{x:.1f},{base:.1f}V{yy + r:.1f}q0,-{r:.1f} {r:.1f},-{r:.1f}h{bar - 2 * r:.1f}q{r:.1f},0 {r:.1f},{r:.1f}"
                 f"V{base:.1f}Z")
        tip = f"{sk_num(v)}{' ' + unit if unit else ''}"
        out.append(f"<g class='bar{' now' if last else ''}' tabindex='0' data-v='{html.escape(tip, quote=True)}' "
                   f"data-l='{label}' aria-label='{label}: {html.escape(tip, quote=True)}'>"
                   f"<rect class='hit' x='{left + band * i:.1f}' y='{top}' width='{band:.1f}' height='{h - top - bottom}'/>"
                   + (f"<path d='{shape}'/>" if v > 0 else "")
                   + (f"<text class='val' x='{x + bar / 2:.1f}' y='{yy - 6:.1f}' text-anchor='{'end' if last and len(points) > 8 else 'middle'}'"
                      f"{f' dx={bar / 2:.0f}' if last and len(points) > 8 else ''}>{sk_num(v)}</text>" if last else "") + "</g>")
        if len(points) <= 7 or (len(points) - 1 - i) % 3 == 0:
            out.append(f"<text x='{x + bar / 2:.1f}' y='{h - 8}' text-anchor='middle'>{label}</text>")
    return "".join(out) + "</svg></figure>"


def bar_list(rows: list[tuple[str, float]], unit: str) -> str:
    peak = max(v for _, v in rows) or 1
    return "<div class='bars'>" + "".join(
        f"<div class='row'><span class='name'>{html.escape(n)}</span><span class='track'>"
        f"<i style='width:{max(v / peak * 100, 0.6 if v else 0):.1f}%'></i><b>{sk_num(v)}{' ' + unit if unit else ''}</b></span></div>"
        for n, v in rows) + "</div>"


def campaign_label(c: dict, cfg: dict) -> str:
    for part, label, *_ in cfg.get("campaigns", []):       # tretí údaj = skupina v grafe farebnej podoby
        if part in c["name"]:
            return label
    theme = c["name"].split("_")[-1] if "_" in c["name"] else c["name"].split("|")[-1].strip()
    theme = theme.replace("-", " ").strip()
    return f"{theme[:1].upper()}{theme[1:]} – {KINDS.get(c['channel'], 'kampaň')}"


def contrast_on_white(color: str) -> float:
    v = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v)
    return 1.05 / (0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05)


def branding(client: str) -> dict:
    """Farba, logo a nadpisové písmo z brand manuálu; farba s malým kontrastom sa nahradí predvolenou."""
    folder = ROOT / "clients" / client / "brand"
    out = {"color": DEFAULT_COLOR, "logo": None, "font": None}
    if not (folder / "brand.json").exists():
        return out
    b = json.loads((folder / "brand.json").read_text(encoding="utf-8"))
    color = (b.get("farby") or {}).get("primarna", "")
    if re.fullmatch(r"#[0-9a-fA-F]{6}", color) and contrast_on_white(color) >= 3:
        out["color"] = color
    accent = (b.get("farby") or {}).get("akcent", "")
    if re.fullmatch(r"#[0-9a-fA-F]{6}", accent) and contrast_on_white(accent) >= 3:
        out["accent"] = accent
    logo = (b.get("loga") or {}).get("farebne")
    if logo and (folder / logo).exists() and logo.lower().endswith((".png", ".jpg", ".svg")):
        kind = {"png": "png", "jpg": "jpeg", "svg": "svg+xml"}[logo.lower().rsplit(".", 1)[1]]
        out["logo"] = f"data:image/{kind};base64," + base64.b64encode((folder / logo).read_bytes()).decode()
    head = (b.get("pisma") or {}).get("nadpis") or {}
    font = folder / "fonts" / head.get("subor", "-")
    if font.exists() and font.stat().st_size < 400_000:
        out["font"] = (head["rodina"], base64.b64encode(font.read_bytes()).decode())
    return out


# ---------- sekcie ----------

def purchases(data: dict) -> float:
    return sum(a["months"]["main"] for a in data["mix"].values() if a["category"] == "PURCHASE")


def tiles(data: dict, budget: float | None, cur: str) -> str:
    m, p, y = (data["sums"][k] for k in ("M", "P", "Y"))
    def tile(label, value, a=None, b=None, yb=None, note=""):
        bits = [f"{delta(a, b)} oproti minulému mesiacu" if a is not None and b else "",
                f"{delta(a, yb)} medziročne" if a is not None and yb else "", note]
        return (f"<div class='tile'><span>{label}</span><strong>{value}</strong>"
                + "".join(f"<small>{b_}</small>" for b_ in bits if b_) + "</div>")
    spent = f"{sk_num(m['cost'] / budget * 100)} % mesačného rozpočtu {sk_num(budget)} {cur}" if budget else ""
    out = [tile("Náklady na reklamu", f"{sk_num(m['cost'])} {cur}", m["cost"], p["cost"], y["cost"], spent)]
    cpc = lambda s: s["cost"] / s["clicks"] if s["clicks"] else 0
    roas = lambda s: s["value"] / s["cost"] if s["cost"] else 0
    if data["has_value"]:
        out += [tile("Tržby z reklám", f"{sk_num(m['value'])} {cur}", m["value"], p["value"], y["value"]),
                tile("Návratnosť (ROAS)", ratio(m["value"], m["cost"]), roas(m), roas(p), roas(y),
                     f"z 1 {cur} reklamy {sk_num(roas(m), 2)} {cur} tržieb"),
                tile("Nákupy", sk_num(purchases(data)),
                     purchases(data), sum(a["months"]["prev"] for a in data["mix"].values() if a["category"] == "PURCHASE"))]
    else:
        out += [tile("Kliknutia na web", sk_num(m["clicks"]), m["clicks"], p["clicks"], y["clicks"]),
                tile("Cena za kliknutie", f"{sk_num(cpc(m), 2)} {cur}", cpc(m), cpc(p), cpc(y))]
        cost = f"{sk_num(m['cost'] / m['conv'], 2)} {cur} za konverziu" if m["conv"] >= MIN_CONV_COST else ""
        out.append(tile("Konverzie", sk_num(m["conv"], 1 if m["conv"] % 1 else 0), m["conv"], p["conv"], y["conv"], cost))
    return f"<section class='tiles'>{''.join(out)}</section>"


def trend(data: dict, cur: str) -> str:
    end = data["periods"]["M"][1]
    months = [(k, v) for k, v in sorted(data["months"].items()) if v["cost"] > 0 and k <= end]
    if len(months) < 2:
        return ""
    lab = lambda k: f"{int(k[5:7])}/{k[2:4]}"
    second, unit, key = ("Tržby z reklám", cur, "value") if data["has_value"] else ("Kliknutia na web", "", "clicks")
    charts = column_chart(f"{second}{f' ({unit})' if unit else ''}", [(lab(k), v[key]) for k, v in months], unit) \
        + column_chart(f"Náklady na reklamu ({cur})", [(lab(k), v["cost"]) for k, v in months], cur)
    last = "ROAS" if data["has_value"] else "Cena za kliknutie"
    rows = [[lab(k), f"{sk_num(v['cost'])} {cur}", f"{sk_num(v[key])}{' ' + unit if unit else ''}",
             ratio(v["value"], v["cost"]) if data["has_value"] else
             (f"{sk_num(v['cost'] / v['clicks'], 2)} {cur}" if v["clicks"] else "—")] for k, v in reversed(months)]
    return (f"<section><h2>Vývoj po mesiacoch</h2><div class='charts'>{charts}</div><details><summary>Čísla v tabuľke</summary>"
            + table(["Mesiac", "Náklady", second, last], rows) + "</details></section>")


def views_shop(data: dict, store: dict | None, vat: float | None, cur: str) -> str:
    cost, ads, ga4 = data["sums"]["M"]["cost"], data["sums"]["M"]["value"], data.get("ga4")
    rows, notes = [], []
    def add(name, v, orders):
        rows.append([name, f"{sk_num(v)} {cur}", *([f"{sk_num(v / vat)} {cur}"] if vat else []), sk_num(orders), ratio(v, cost)])
    add("Google Ads", ads, purchases(data))
    notes.append("<strong>Google Ads</strong> pripíše nákup reklame, na ktorú zákazník klikol, aj keď nakúpil až o niekoľko "
                 "dní pri ďalšej návšteve. Podľa tohto čísla sa riadia kampane.")
    if ga4 and ga4.get("ads"):
        add("Google Analytics, návštevy z Google Ads", ga4["ads"]["revenue"], ga4["ads"]["orders"])
        notes.append("<strong>Google Analytics</strong> priradí nákup zdroju tej návštevy, pri ktorej vznikol. Zákazníka, "
                     "ktorý klikol na reklamu a nakúpil neskôr priamo na webe, reklame nepripíše. Nevidí ani návštevy bez "
                     "súhlasu s meraním, preto býva nižšie.")
    if store:
        add("E-shop, objednávky z Google Ads po stornách a vratkách" if store["has_source"]
            else "E-shop spolu, všetky zdroje po stornách a vratkách", store["net"], store["orders"])
        notes.append("<strong>E-shop</strong> ukazuje, čo naozaj zostalo po stornách a vratkách"
                     + ("." if store["has_source"] else ", za všetky zdroje návštev spolu. Posledný stĺpec je preto podiel "
                        "celých tržieb a nákladov na Google Ads, nie návratnosť reklamy."))
    if len(rows) < 2:
        return ""
    tax = f" Tržby sú s DPH{', stĺpec „bez DPH“ je prepočet' if vat else ''}; náklady na reklamu sú bez DPH." if vat else ""
    return ("<section><h2>Jeden mesiac, " + ("tri pohľady" if len(rows) == 3 else "dva pohľady") + " na tržby</h2>"
            + table(["Zdroj", "Tržby", *(["Bez DPH"] if vat else []), "Nákupy", "Tržby ÷ náklady"], rows)
            + "<ul>" + "".join(f"<li>{n}</li>" for n in notes) + f"</ul><p class='note'>Čísla sa nesčítavajú, sú to pohľady na "
            f"tie isté nákupy.{tax}</p></section>")


def views_leads(data: dict, leads: dict | None, cfg: dict) -> str:
    rows = []
    num = lambda v: sk_num(v, 1 if v % 1 else 0)
    c = data.get("contacts") or []
    rows.append(["Google Ads, zaznamenané kontakty", num(sum(x["count"] for x in c)),
                 html.escape(", ".join(f"{x['name']}: {num(x['count'])}" for x in c)) or "—"])
    ev = (data.get("ga4") or {}).get("events")
    if ev is not None:
        names = {"contact_form_send": "odoslaný formulár", "email_click": "klik na e-mail", "phone_link_click": "klik na telefón",
                 "generate_lead": "odoslaný dopyt", "form_submit": "odoslaný formulár"}
        rows.append(["Google Analytics, návštevy z Google Ads", sk_num(sum(ev.values())),
                     html.escape(", ".join(f"{names.get(k, k)}: {v}" for k, v in sorted(ev.items(), key=lambda x: -x[1]))) or "—"])
    if leads:
        bits = []
        if leads["good"] is not None:
            bits.append(f"relevantné: {leads['good']}")
        if leads["firms"] is not None:
            bits.append(f"od firiem: {leads['firms']}" + (f" (relevantné {leads['good_firms']})" if leads["good_firms"] is not None else ""))
        if leads["ads"] is not None:
            bits.append(f"so zdrojom Google reklama: {leads['ads']}")
        if leads["no_source"]:
            bits.append(f"bez uvedeného zdroja: {leads['no_source']}")
        rows.append(["Vaša evidencia, dopyty zo všetkých zdrojov", str(leads["total"]), ", ".join(bits) or "—"])
    if len(rows) < 2:
        return ""
    notes = ["<strong>Google Ads a Google Analytics</strong> rátajú úkon na webe (klik na telefón alebo e-mail, odoslaný "
             "formulár), nie to, či z neho vznikol dopyt."]
    if leads:
        notes.append("<strong>Vaša evidencia</strong> ukazuje skutočné dopyty a ich kvalitu. Je to číslo, podľa ktorého sa "
                     "má hodnotiť prínos reklamy; potrebuje pri každom dopyte vyplnený zdroj.")
    return ("<section><h2>Jeden mesiac, " + ("tri pohľady" if len(rows) == 3 else "dva pohľady") + " na dopyty</h2>"
            + table(["Zdroj", "Počet", "Z toho"], rows) + "<ul>" + "".join(f"<li>{n}</li>" for n in notes) + "</ul></section>")


def channels(data: dict, cur: str) -> str:
    ch = (data.get("ga4") or {}).get("channels")
    if not ch:
        return ""
    key = "revenue" if data["has_value"] else "sessions"
    rows = sorted(((CHANNELS.get(k, k), v[key]) for k, v in ch.items() if v[key] > 0), key=lambda r: -r[1])
    if len(rows) < 2:
        return ""
    if len(rows) > CHANNEL_TOP:
        rows = rows[:CHANNEL_TOP - 1] + [("Ostatné spolu", sum(v for _, v in rows[CHANNEL_TOP - 1:]))]
    title = "Odkiaľ prišli tržby celého e-shopu" if data["has_value"] else "Odkiaľ prišli návštevy webu"
    return (f"<section><h2>{title}</h2>{bar_list(rows, cur if data['has_value'] else '')}<p class='note'>Podľa Google "
            f"Analytics, všetky zdroje návštev{', tržby podľa návštevy, pri ktorej nákup vznikol' if data['has_value'] else ''}. Návštevy "
            f"bez súhlasu s meraním tu chýbajú, preto ich je menej než kliknutí na reklamy.</p></section>")


def campaigns(data: dict, cfg: dict, cur: str) -> str:
    value = data["has_value"]
    def row(name, c):
        p = c["prev"]
        d = lambda k: f"<small>{delta(c[k], p[k]) or '—'}</small>"
        base = [name, f"{sk_num(c['cost'])} {cur}{d('cost')}", f"{sk_num(c['clicks'])}{d('clicks')}"]
        if value:
            return base + [f"{sk_num(c['conv'], 1)}{d('conv')}", f"{sk_num(c['value'])} {cur}{d('value')}",
                           f"{ratio(c['value'], c['cost'])}<small>{ratio(p['value'], p['cost'])} minulý mesiac</small>"]
        return base + [f"{sk_num(c['cost'] / c['clicks'], 2)} {cur}" if c["clicks"] else "—",
                       f"{sk_num(c['clicks'] / c['impressions'] * 100, 1)} %" if c["impressions"] else "—",
                       sk_num(c["conv"], 1 if c["conv"] % 1 else 0)]
    def add(cs):
        keys = ("cost", "clicks", "impressions", "conv", "value")
        return {**{k: sum(c[k] for c in cs) for k in keys}, "prev": {k: sum(c["prev"][k] for c in cs) for k in keys}}
    plain, brand = ([c for c in data["campaigns"] if bool(c["brand"]) == b] for b in (False, True))
    rows = [row(html.escape(campaign_label(c, cfg)), c) for c in plain]
    strong = set()
    if plain and brand:
        strong.add(len(rows))
        rows.append(row("Spolu bez brandu", add(plain)))
        rows += [row(html.escape(campaign_label(c, cfg)), c) for c in brand]
    strong.add(len(rows))
    rows.append(row("Účet spolu", {**data["sums"]["M"], "prev": data["sums"]["P"]}))
    head = ["Kampaň", "Náklady", "Kliknutia", *(["Konverzie", "Tržby", "ROAS"] if value else
                                                 ["Cena za kliknutie", "Miera prekliku", "Konverzie"])]
    note = "Percentá pod číslami sú zmena oproti predošlému mesiacu."
    if brand:
        note += " Brand (vyhľadávania vášho mena) uvádzame zvlášť: prichádza ním hlavne ten, kto vás už pozná, preto má iné " \
                "výsledky než ostatné kampane."
    return f"<section><h2>Kampane</h2>{table(head, rows, strong=strong)}<p class='note'>{note}</p></section>"


def reach_section(data: dict) -> str:
    r = (data.get("reach") or {}).get("M")
    total = data["sums"]["M"]["cost"]
    share = sum(c["cost"] for c in data["campaigns"] if c["channel"] in REACH_CHANNELS) / total if total else 0
    if not r or not r["users"] or share < REACH_SHARE:
        return ""
    return ("<section><h2>Koľko ľudí reklama oslovila</h2>" + table(
        ["", "Ľudia", "Podiel"], [["Oslovení spolu (približne)", sk_num(r["users"]), "100 %"],
                                  ["Videli reklamu aspoň 2×", sk_num(r["two"]), f"{sk_num(r['two'] / r['users'] * 100)} %"],
                                  ["Videli reklamu aspoň 5×", sk_num(r["five"]), f"{sk_num(r['five'] / r['users'] * 100)} %"]])
            + f"<p class='note'>Priemerný počet zobrazení na človeka: {sk_num(r['impressions'] / r['users'], 1)}. Ľudia sú bez "
              "duplicít medzi kampaňami; ide o odhad Googlu.</p></section>")


CSS = """
*{box-sizing:border-box}:root{color-scheme:light;--c:%(color)s;--ink:#191919;--mut:#5f5f5f;--line:#e4e4e4}
body{margin:0;background:#f7f7f7;color:var(--ink);font:16px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1040px;margin:0 auto;padding:32px 20px 48px}header{display:flex;justify-content:space-between;align-items:center;gap:24px;flex-wrap:wrap;margin-bottom:24px}
h1,h2,h3{font-family:%(font)s;line-height:1.25;text-wrap:balance}h1{font-size:30px;margin:0}h2{font-size:21px;margin:0 0 14px}h3{font-size:17px;margin:20px 0 6px}
header p{margin:4px 0 0;color:var(--mut)}header img{height:44px;max-width:220px;object-fit:contain}
section{background:#fff;border:1px solid var(--line);border-radius:12px;padding:24px;margin:0 0 18px}
section p,section li{max-width:74ch}ul,ol{padding-left:20px}li{margin:6px 0}.note,small{color:var(--mut);font-size:13.5px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(205px,1fr));gap:24px}.tile{min-width:0}.tile span{display:block;color:var(--mut);font-size:14px}
.tile strong{display:block;font-size:30px;line-height:1.25;margin:2px 0 6px}.tile small{display:block;line-height:1.45}
.charts{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%%,380px),1fr));gap:28px}figure{margin:0}figcaption{font-size:14px;color:var(--mut)}
svg{width:100%%;height:auto;display:block}svg text{font-size:12px;fill:var(--mut)}svg .val{fill:var(--ink);font-weight:600;paint-order:stroke;stroke:#fff;stroke-width:5px;stroke-linejoin:round}
.grid{stroke:#e7e7e7}.axis{stroke:#c2c2c2}.hit{fill:transparent}.bar path{fill:var(--c);opacity:.38}.bar.now path,.bar:hover path,.bar:focus path{opacity:1}.bar:focus{outline:none}
.bars .row{display:grid;grid-template-columns:minmax(120px,240px) 1fr;gap:14px;align-items:center;margin:9px 0;font-size:15px}.track{display:flex;align-items:center;gap:8px;padding-right:96px}
.track i{height:18px;background:var(--c);border-radius:0 4px 4px 0;flex:none}.track b{font-weight:600;white-space:nowrap}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%%;font-size:15px}th,td{padding:10px 12px;border-bottom:1px solid var(--line);text-align:right;vertical-align:top;font-variant-numeric:tabular-nums}
th:first-child,td:first-child{text-align:left;padding-left:0}tbody th{font-weight:500;min-width:170px}thead th{color:var(--mut);font-weight:500;font-size:13.5px}td{white-space:nowrap}td small{display:block}
tr.sum th,tr.sum td{font-weight:650;background:#fafafa}tr.sum small{font-weight:400}table.text td:last-child,table.text th:last-child{text-align:left;white-space:normal;min-width:220px}
details{margin-top:14px}summary{cursor:pointer;color:var(--mut);font-size:14px}mark{background:#ffe08a;padding:0 3px}
.draft{background:#ffe08a;border-radius:8px;padding:10px 16px;margin-bottom:20px;font-weight:600}footer{color:var(--mut);font-size:13.5px}
#tip{position:fixed;pointer-events:none;background:#191919;color:#fff;border-radius:6px;padding:6px 10px;font-size:13px;display:none}#tip b{display:block}
@media(max-width:560px){main{padding:20px 12px}section{padding:18px 16px}.bars .row{grid-template-columns:1fr;gap:2px}}
@media print{body{background:#fff;font-size:13px}main{max-width:none;padding:0}section{padding:14px 0;margin:0;border:0;border-top:1px solid var(--line);border-radius:0}details{display:none}.tiles{grid-template-columns:repeat(4,1fr);gap:14px}.tile strong{font-size:23px}.charts{grid-template-columns:1fr 1fr}figure,tr,li,p,.bars{break-inside:avoid}h2,h3{break-after:avoid}table{font-size:12.5px}th,td{padding:6px 8px}*{print-color-adjust:exact;-webkit-print-color-adjust:exact}}
"""
JS = """
const t=document.getElementById('tip');document.querySelectorAll('.bar').forEach(b=>{const show=()=>{t.textContent='';
const v=document.createElement('b');v.textContent=b.dataset.v;t.append(v,b.dataset.l);t.style.display='block';const r=b.getBoundingClientRect();
t.style.left=Math.max(4,Math.min(innerWidth-t.offsetWidth-8,r.left+r.width/2-t.offsetWidth/2))+'px';t.style.top=Math.max(4,r.top-t.offsetHeight+8)+'px'};
const hide=()=>t.style.display='none';b.addEventListener('pointerenter',show);b.addEventListener('focus',show);b.addEventListener('pointerleave',hide);b.addEventListener('blur',hide)});
"""


def build(data: dict, text: str, cfg: dict, brand: dict, *, agency: str = "", budget: float | None = None,
          vat: float | None = None, store: dict | None = None, leads: dict | None = None, draft: bool = False,
          look: str = "zakladna") -> str:
    cur = SYMBOLS.get(data["currency"], data["currency"])
    start = date.fromisoformat(data["periods"]["M"][0])
    title, when = cfg.get("title") or data["name"], f"{MONTHS[start.month - 1]} {start.year}"
    main, done, nxt = split_comment(text)
    block = lambda h, t: f"<section><h2>{h}</h2>{md_html(t)}</section>" if t else ""
    views = views_shop(data, store, vat, cur) if data["has_value"] else views_leads(data, leads, cfg)
    if not data["has_value"]:
        views = views.replace("<table>", "<table class='text'>", 1)
    run = date.fromisoformat(data["run"])
    if look == "farebna":
        import report_page_rich as rich                    # až tu: modul sám používa funkcie tejto stránky
    else:
        rich = None
    font = f"'{brand['font'][0]}',system-ui,sans-serif" if brand["font"] else 'system-ui,-apple-system,"Segoe UI",sans-serif'
    face = (f"@font-face{{font-family:'{brand['font'][0]}';font-weight:400 800;src:url(data:font/ttf;base64,{brand['font'][1]})}}"
            if brand["font"] else "")
    body = (("<div class='draft'>NÁVRH – pred odoslaním klientovi treba skontrolovať a doplniť.</div>" if draft else "")
            + (rich.sections(data, text, cfg, brand, budget=budget, vat=vat, store=store, leads=leads, title=title, when=when,
                             cur=cur) if rich else
            f"<header><div><h1>Google Ads – {when}</h1><p>{html.escape(title)} · mesačný report</p></div>"
            + (f"<img alt='{html.escape(title, quote=True)}' src='{brand['logo']}'>" if brand["logo"] else "") + "</header>"
            + tiles(data, budget, cur) + block("Zhrnutie mesiaca", main) + trend(data, cur) + views + channels(data, cur)
            + reach_section(data) + campaigns(data, cfg, cur) + block("Čo sme urobili", done) + block("Ďalšie kroky", nxt))
            + f"<footer>Zdroj údajov: reklamný účet Google Ads{' a Google Analytics' if data.get('ga4') else ''}"
              f"{', vaša evidencia dopytov' if leads else ''}{', export objednávok e-shopu' if store else ''}. Stav k "
              f"{run.day}. {run.month}. {run.year}; konverzie z posledných týždňov môžu ešte mierne pribudnúť."
              f"{' Pripravila ' + html.escape(agency) + '.' if agency else ''}</footer>")
    return (f"<!DOCTYPE html><html lang='sk'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,"
            f"initial-scale=1'><meta name='robots' content='noindex,nofollow'><title>{html.escape(title)} – Google Ads, {when}"
            f"</title><style>{face}{CSS % {'color': brand['color'], 'font': font}}{rich.CSS % {'font': font} if rich else ''}</style></head><body><main>{body}</main>"
            f"<div id='tip' role='status'></div><script>{JS}</script></body></html>")


def visible_text(page: str) -> str:
    """Text stránky bez štýlov, skriptov a obrázkov, na záverečnú kontrolu slov."""
    page = re.sub(r"<(style|script)\b.*?</\1>", " ", page, flags=re.S)
    return html.unescape(re.sub(r"<[^>]+>", " ", page))


def main() -> int:
    ap = argparse.ArgumentParser(description="Stránka mesačného reportu pre klienta (účty len číta, nič nezverejňuje).")
    ap.add_argument("--client", required=True)
    ap.add_argument("--month", required=True, help="YYYY-MM")
    ap.add_argument("--comment", required=True, type=Path)
    ap.add_argument("--monthly-budget", type=float)
    ap.add_argument("--numbers", action="append", default=[], type=Path)
    ap.add_argument("--allow", action="append", default=[])
    ap.add_argument("--store", type=Path)
    ap.add_argument("--leads", type=Path)
    ap.add_argument("--draft", action="store_true", help="vytvoriť návrh aj s nálezmi kontroly alebo miestami [overiť]")
    ap.add_argument("--look", choices=["zakladna", "farebna"], default="zakladna",
                    help="farebna: okná metrík, viac grafov a farieb (report_page_rich.py), súbor YYYY-MM-farebna.html")
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()

    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", a.month):
        raise SystemExit("--month musí byť v tvare YYYY-MM")
    account = next((x for x in load_accounts() if x["client"] == a.client), None)
    if not account:
        raise SystemExit(f"Klient '{a.client}' nie je v konfigurácii.")
    conf = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
    cfg = conf.get("clients", {}).get(a.client, {})
    raw = json.loads((ROOT / "operations" / "daily-check-config.json").read_text(encoding="utf-8"))
    extra = next((x for x in raw["accounts"] if x["client"] == a.client), {})
    account = {**extra, **account}

    comment = a.comment.expanduser().read_text(encoding="utf-8")
    if not any(ln.strip() == "---" for ln in comment.splitlines()[:30]):
        raise SystemExit("Komentár nemá v úvode čiaru `---`, ktorá oddeľuje interný úvod od textu pre klienta; doplň ju.")
    text = client_part(comment, None, False)

    out = a.out or ROOT / "clients" / a.client / "reports" / "mesacny" / f"{a.month}{'-farebna' if a.look == 'farebna' else ''}.html"
    snap = ROOT / "clients" / a.client / "reports" / "mesacny" / f"{a.month}.json"
    if snap.exists() and not a.refresh:
        data = json.loads(snap.read_text(encoding="utf-8"))
        print(f"Čísla: uložená snímka z {data['run']} ({snap.relative_to(ROOT)}); nové načíta --refresh.")
    else:
        data = collect(account, a.month, cfg, a)
        snap.parent.mkdir(parents=True, exist_ok=True)
        snap.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"Čísla: načítané dnes, snímka {snap.relative_to(ROOT)}.")
    for n in data["notes"]:
        print(f"POZOR {n}")

    start, end = (date.fromisoformat(x) for x in data["periods"]["M"])
    def from_csv(path, default, fn, what):
        p = path or (ROOT / default if default else None)
        if not p:
            return None
        if not p.expanduser().exists():
            print(f"POZOR {what}: súbor {p} chýba, pohľad na stránke nebude.")
            return None
        p = p.expanduser()
        res = fn(p.read_text(encoding="utf-8-sig"))
        saved = datetime.fromtimestamp(p.stat().st_mtime).date()
        print(f"{what}: {p.name}, uložené {saved}" + (" – pred koncom mesiaca alebo tesne po ňom, over, či je úplná"
                                                       if (saved - end).days < 1 else "") + f". {res}")
        if res["bad_dates"]:
            print(f"POZOR {what}: {res['bad_dates']} riadkov s nečitateľným dátumom sa nezarátalo.")
        return res
    vat = account.get("value_vat")
    store = from_csv(a.store, cfg.get("store"), lambda t: store_summary(t, start, end, vat), "Objednávky")
    leads = from_csv(a.leads, cfg.get("leads"), lambda t: leads_summary(t, start, end), "Evidencia dopytov") \
        if not data["has_value"] else None

    derived = [c["name"] for c in data["campaigns"] if not any(p in c["name"] for p, *_ in cfg.get("campaigns", []))]
    if derived:
        print("POZOR názvy odvodené bez diakritiky, doplň `campaigns` v operations/report-page-config.json: " + ", ".join(derived))
    page = build(data, text, cfg, branding(cfg.get("brand_from", a.client)), agency=conf.get("agency", ""), budget=a.monthly_budget, vat=vat,
                 store=store, leads=leads, draft=a.draft, look=a.look)

    # Čísla v texte: výstup monthly_report.py, čísla, ktoré stránka sama ukazuje, a zadané zdroje.
    empty = build(data, "", cfg, {"color": DEFAULT_COLOR, "logo": None, "font": None}, budget=a.monthly_budget, vat=vat,
                  store=store, leads=leads, look=a.look)
    sources = Sources()
    for t in [data["text"], visible_text(empty), *(read_source(p.expanduser()) for p in a.numbers)]:
        sources.merge(source_values(t))
    res = check(text, sources, source_values(" ".join(a.allow)), None)
    words = [r for r in check(visible_text(empty), sources, set(), None) if not r[1].startswith("číslo „")]
    res += [(lv, f"[stránka] {msg}") for lv, msg in words if lv == "FAIL" or (lv == "WARN" and "názov kampane" in msg)]
    for level, msg in sorted(res, key=lambda r: ("FAIL", "WARN", "INFO").index(r[0])):
        print(f"{level:<5} {msg}")
    fails = sum(r[0] == "FAIL" for r in res)
    open_marks = len(VERIFY_RE.findall(text))
    if (fails or open_marks) and not a.draft:
        print(f"\nStránka sa NEVYTVORILA: {fails} FAIL, {open_marks} miest [overiť]. Oprav ich, alebo daj --draft na návrh.")
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(f"\n{'NÁVRH' if a.draft else 'Stránka'}: {out} ({len(page) // 1024} kB). {fails} FAIL, {open_marks} miest [overiť]. "
          "Nič sa nezverejnilo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

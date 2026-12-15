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
        [--pdf-link <url>] [--store <objednávky.csv>] [--leads <evidencia.csv>] [--refresh] [--out <súbor.html>]

    --comment   súbor komentára v tvare z playbooku `mesacny-komentar-skill.md`
    --refresh   načítať čísla znova; bez neho sa použije uložená snímka mesiaca, aby sa po úprave textu nemenili
    --store     CSV objednávok: Dátum, Suma (alebo „Suma bez DPH“), voliteľne Vrátené, Stav, Zdroj
    --leads     CSV evidencie: Dátum, voliteľne Zdroj, Typ, Relevantnosť alebo Kvalita

    --pdf-link  https odkaz na PDF (napr. na Disku); tlačidlo „Stiahnuť PDF“ potom funguje každému, kto stránku otvorí

    Výstup: clients/<klient>/reports/mesacny/YYYY-MM.html, PDF <klient>-google-ads-YYYY-MM.pdf a snímka čísel YYYY-MM.json.

VZHĽAD
    Jedna šablóna pre všetkých klientov (`report_page_template.py`), farby ani logo klienta sa nepoužívajú.

ARTEFAKT
    Stránka sa dá publikovať na claude.ai tak, ako je. Tlačidlo PDF v artefakte uloží súbor priložený vedľa stránky, ale len
    ľuďom z organizácie vlastníka (a s funkciou downloads); klient s odkazom ho nevidí, preto mu patrí --pdf-link.

NASTAVENIE
    operations/report-page/config.json (názvy kampaní pre klienta, udalosti GA4, cesty k CSV, podpis), ga4_property
    a value_vat z operations/daily-check-config.json. PDF potrebuje Chrome alebo Edge.

OBMEDZENIA
    Len Google Ads, len mesiac (nie štvrťrok). Google Ads ráta konverziu ku dňu kliku a posledné týždne ešte dobiehajú,
    GA4 ku dňu nákupu. GA4 nevidí návštevy bez súhlasu s meraním.
"""
from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import html
import io
import json
import os
import re
import shutil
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
CONFIG = ROOT / "operations" / "report-page" / "config.json"
MONTHS = ["január", "február", "marec", "apríl", "máj", "jún", "júl", "august", "september", "október", "november",
          "december"]
SYMBOLS = {"EUR": "€", "CZK": "Kč", "HUF": "Ft"}
CHANNELS = {"Paid Shopping": "Nákupy Google (platené)", "Paid Search": "Platené vyhľadávanie",
            "Organic Search": "Neplatené vyhľadávanie", "Cross-network": "Viac sietí Googlu naraz",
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
    """Objednávky e-shopu za mesiac po stornách a vratkách. Sumy prevedie na úroveň s DPH, ak pozná sadzbu.

    Keď má aspoň jedna objednávka mesiaca vyplnený zdroj, ráta len tie z Google Ads a `no_source` / `no_source_net`
    povie, koľko platných objednávok zdroj nemá. Prázdny stĺpec Zdroj je to isté ako žiadny: celý e-shop."""
    rows, heads = read_rows(text, {"date": ("datum",), "value": ("suma", "hodnota", "celkom", "cena"),
                                   "refund": ("vraten", "refund", "dobropis"), "status": ("stav",), "source": ("zdroj",)})
    if not {"date", "value"} <= set(heads):
        raise ValueError("export objednávok musí mať stĺpce Dátum a Suma")
    net = "bez dph" in fold(heads["value"])
    if net and not vat:
        raise ValueError("sumy sú bez DPH, ale účet nemá `value_vat`; s Google Ads sa nedajú porovnať")
    rows, bad = in_month(rows, start, end)
    has_source = any(r.get("source") for r in rows)
    k = vat if net else 1.0

    def is_cancelled(r: dict) -> bool:
        return bool(re.search(r"storn|zrusen", fold(r.get("status", ""))))

    def sums(items: list[dict]) -> tuple[float, float]:
        return (sum(parse_money(r["value"]) for r in items) * k,
                sum(abs(parse_money(r.get("refund", ""))) for r in items) * k)

    blank = [r for r in rows if has_source and not r["source"] and not is_cancelled(r)]
    if has_source:
        rows = [r for r in rows if is_google_ads(r["source"])]
    live = [r for r in rows if not is_cancelled(r)]
    gross, refunds = sums(live)
    blank_gross, blank_refunds = sums(blank)
    return {"orders": len(live), "cancelled": len(rows) - len(live), "gross": gross, "refunds": refunds,
            "net": gross - refunds, "has_source": has_source, "no_source": len(blank),
            "no_source_net": blank_gross - blank_refunds, "bad_dates": bad}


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
    types: dict[str, dict] = {}
    for r in rows if {"type", "quality"} <= set(heads) else []:
        t = types.setdefault(r["type"].strip().lower() or "neuvedené", {"good": 0, "other": 0})
        t["good" if r in good else "other"] += 1
    return {"total": len(rows), "types": types, "good": len(good) if "quality" in heads else None,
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


def merge_terms(rows: list[tuple[str, int, float]]) -> list[dict]:
    """Dopyty [(text, kliknutia, náklady)] zlúčené bez ohľadu na diakritiku; zobrazí sa tvar s diakritikou."""
    out: dict[str, dict] = {}
    for term, clicks, cost in rows:
        t = out.setdefault(fold(term), {"term": term, "clicks": 0, "cost": 0.0})
        t["clicks"] += clicks
        t["cost"] += cost
        if sum(ord(c) > 127 for c in term) > sum(ord(c) > 127 for c in t["term"]):
            t["term"] = term
    return sorted(out.values(), key=lambda t: (-t["clicks"], -t["cost"]))


def fetch_terms(account: dict, start: str, end: str) -> list[dict]:
    """Dopyty s kliknutím vo vyhľadávacích kampaniach za mesiac (len tie, ktoré Google ukazuje)."""
    ga = build_client(account["login_customer_id"]).get_service("GoogleAdsService")
    prefix = account.get("campaign_prefix")
    return merge_terms([(r.search_term_view.search_term, r.metrics.clicks, r.metrics.cost_micros / 1e6)
                        for r in ga.search(customer_id=account["customer_id"], query=f"""
            SELECT search_term_view.search_term, campaign.name, metrics.clicks, metrics.cost_micros FROM search_term_view
            WHERE segments.date BETWEEN '{start}' AND '{end}' AND metrics.clicks > 0""")
                        if not prefix or r.campaign.name.startswith(prefix)])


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
        data["terms"] = fetch_terms(account, start, end)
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
    t = re.sub(r"(?<=\d\.) (?=\d{1,2}\.)", "\u00a0", t)                  # ani „18. 12.“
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


def campaign_label(c: dict, cfg: dict) -> str:
    for part, label, *_ in cfg.get("campaigns", []):       # tretí údaj = skupina v grafe farebnej podoby
        if part in c["name"]:
            return label
    theme = c["name"].split("_")[-1] if "_" in c["name"] else c["name"].split("|")[-1].strip()
    theme = theme.replace("-", " ").strip()
    return f"{theme[:1].upper()}{theme[1:]} – {KINDS.get(c['channel'], 'kampaň')}"


# ---------- sekcie ----------

def purchases(data: dict, period: str = "main") -> float:
    return sum(a["months"][period] for a in data["mix"].values() if a["category"] == "PURCHASE")


def views_shop(data: dict, store: dict | None, vat: float | None, cur: str) -> dict | None:
    """Tržby toho istého mesiaca podľa Google Ads, GA4 a e-shopu. None, keď je len jeden zdroj."""
    cost, ga4 = data["sums"]["M"]["cost"], (data.get("ga4") or {}).get("ads")
    rows = []
    def add(name, v, orders, why, extra=()):
        rows.append({"name": name, "value": v, "show": f"{sk_num(v)} {cur}", "why": why, "details": [
            *([("bez DPH", f"{sk_num(v / vat)} {cur}")] if vat else []), ("nákupy", sk_num(orders)), ("tržby ÷ náklady", ratio(v, cost)), *extra]})
    add("Google Ads", data["sums"]["M"]["value"], purchases(data),
        "Pripíše nákup reklame, na ktorú zákazník klikol, aj keď nakúpil až o niekoľko dní pri ďalšej návšteve. Podľa tohto "
        "čísla sa riadia kampane.")
    if ga4:
        add("Google Analytics, návštevy z reklám", ga4["revenue"], ga4["orders"],
            "Priradí nákup zdroju tej návštevy, pri ktorej vznikol. Neskorší priamy nákup reklame nepripíše a návštevy bez "
            "súhlasu s meraním nevidí, preto býva nižšie.")
    if store:
        blank = store.get("no_source") or 0
        add("E-shop, objednávky z reklám" if store["has_source"] else "E-shop spolu, všetky zdroje", store["net"], store["orders"],
            "Čo naozaj zostalo po stornách a vratkách." + (" Objednávky bez uvedeného zdroja v súčte nie sú, časť z nich "
            "mohla prísť z reklamy." if blank else "") if store["has_source"] else
            "Čo naozaj zostalo po stornách a vratkách za všetky zdroje návštev. Pomer k nákladom preto nie je návratnosť reklamy.",
            [("bez uvedeného zdroja", f"{sk_num(blank)} obj., {sk_num(store['no_source_net'])} {cur}")] if blank else ())
    if len(rows) < 2:
        return None
    return {"what": "tržby", "bars": True, "rows": rows, "note": "Čísla sa nesčítavajú, sú to pohľady na tie isté nákupy."
            + (" Tržby sú s DPH, údaj bez DPH je prepočet; náklady na reklamu sú bez DPH." if vat else "")}


def views_leads(data: dict, leads: dict | None) -> dict | None:
    """Kontakty a dopyty toho istého mesiaca podľa Google Ads, GA4 a evidencie klienta."""
    num = lambda v: sk_num(v, 1 if v % 1 else 0)
    contacts, ev = data.get("contacts") or [], (data.get("ga4") or {}).get("events")
    total = sum(x["count"] for x in contacts)
    rows = [{"name": "Google Ads", "value": total, "show": num(total), "details": [(html.escape(x["name"]), num(x["count"])) for x in contacts],
             "why": "Úkony na webe po kliknutí na reklamu, napríklad klik na telefón alebo odoslaný formulár."}]
    if ev is not None:
        names = {"contact_form_send": "odoslaný formulár", "email_click": "klik na e-mail", "phone_link_click": "klik na telefón",
                 "generate_lead": "odoslaný dopyt", "form_submit": "odoslaný formulár"}
        rows.append({"name": "Google Analytics, návštevy z reklám", "value": sum(ev.values()), "show": sk_num(sum(ev.values())),
                     "details": [(html.escape(names.get(k, k)), sk_num(v)) for k, v in sorted(ev.items(), key=lambda x: -x[1])],
                     "why": "Tie isté úkony podľa merania webu. Návštevy bez súhlasu s meraním nevidí."})
    if leads:
        labels = (("good", "relevantné"), ("firms", "od firiem"), ("good_firms", "relevantné od firiem"), ("ads", "zdroj Google reklama"),
                  ("no_source", "bez uvedeného zdroja"))
        rows.append({"name": "Vaša evidencia, všetky zdroje", "value": leads["total"], "show": sk_num(leads["total"]),
                     "details": [(t, sk_num(leads[k])) for k, t in labels if leads[k] is not None],
                     "why": "Skutočné dopyty a ich kvalita. Podľa nich sa má hodnotiť prínos reklamy, preto potrebujú vyplnený zdroj."})
    if len(rows) < 2:
        return None
    return {"what": "dopyty", "bars": False, "rows": rows,
            "note": "Reklama a web rátajú úkony na webe, evidencia skutočné dopyty. Čísla sa preto nesčítavajú."}


def build(data: dict, text: str, cfg: dict, *, agency: str = "", budget: float | None = None, vat: float | None = None,
          store: dict | None = None, leads: dict | None = None, draft: bool = False, pdf_name: str = "report.pdf",
          pdf_link: str | None = None) -> str:
    """Celá stránka v jednotnej šablóne (`report_page_template.py`)."""
    import report_page_template as template             # až tu: šablóna používa funkcie tohto modulu
    cur = SYMBOLS.get(data["currency"], data["currency"])
    model = views_shop(data, store, vat, cur) if data["has_value"] else views_leads(data, leads)
    sources = ("reklamný účet Google Ads" + (" a Google Analytics" if data.get("ga4") else "")
               + (", vaša evidencia dopytov" if leads else "") + (", export objednávok e-shopu" if store else ""))
    return template.page(data, text, cfg, agency=agency, budget=budget, model=model, leads=leads, sources=sources, draft=draft,
                         pdf_name=pdf_name, pdf_link=pdf_link)


def find_chrome() -> str | None:
    """Chrome, Edge alebo Chromium na tomto počítači (mac, Windows, Linux)."""
    roots = [os.environ.get(k, "") for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
    places = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
              *(f"{r}/{p}" for r in roots if r for p in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe"))]
    return next((p for p in places if Path(p).exists()), None) or next(
        (w for w in map(shutil.which, ("google-chrome", "chromium", "chromium-browser", "microsoft-edge")) if w), None)


def make_pdf(page: Path, pdf: Path) -> str | None:
    """PDF zo stránky cez prehliadač bez okna. Vráti dôvod, keď nevznikne; starý súbor vtedy odstráni, aby nezavádzal."""
    pdf.unlink(missing_ok=True)
    chrome = find_chrome()
    if not chrome:
        return "nenašiel som Chrome ani Edge"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        try:
            subprocess.run([chrome, "--headless=new", "--disable-gpu", f"--user-data-dir={profile}", "--no-pdf-header-footer",
                            f"--print-to-pdf={pdf.resolve()}", page.resolve().as_uri()], capture_output=True, timeout=90)
        except subprocess.TimeoutExpired:
            return "prehliadač do 90 sekúnd neodpovedal"
    return None if pdf.exists() and pdf.read_bytes()[:5] == b"%PDF-" else "prehliadač PDF nevytvoril"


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
    ap.add_argument("--pdf-link", help="https odkaz na PDF pre tlačidlo na stránke")
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()

    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", a.month):
        raise SystemExit("--month musí byť v tvare YYYY-MM")
    if a.pdf_link and not a.pdf_link.startswith("https://"):
        raise SystemExit("--pdf-link musí začínať https://")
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

    out = a.out or ROOT / "clients" / a.client / "reports" / "mesacny" / f"{a.month}.html"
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
        print("POZOR názvy odvodené bez diakritiky, doplň `campaigns` v operations/report-page/config.json: " + ", ".join(derived))
    pdf = out.with_name(f"{a.client.replace('_', '-')}-google-ads-{a.month}.pdf")
    page = build(data, text, cfg, agency=conf.get("agency", ""), budget=a.monthly_budget, vat=vat, store=store, leads=leads,
                 draft=a.draft, pdf_name=pdf.name, pdf_link=a.pdf_link)

    # Čísla v texte: výstup monthly_report.py, čísla, ktoré stránka sama ukazuje, a zadané zdroje.
    empty = build(data, "", cfg, budget=a.monthly_budget, vat=vat, store=store, leads=leads)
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
    why = make_pdf(out, pdf)
    print(f"PDF: {pdf.name} ({pdf.stat().st_size // 1024} kB)." if not why else
          f"POZOR PDF nevzniklo: {why}. Otvor stránku v prehliadači a ulož ju cez tlač.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

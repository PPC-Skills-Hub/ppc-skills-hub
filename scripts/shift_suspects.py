#!/usr/bin/env python3
"""
Kedy sa to zlomilo a čo tomu predchádzalo (Google Ads)
======================================================

ÚČEL
    Otázka „prečo klesli konverzie / stúpla cena za klik / čo sa stalo 5. novembra“ od konca: najprv nájde deň, keď
    sa metrika kampane trvalo zmenila (zlom), a až potom k nemu priradí zmeny, ktoré mu predchádzali. Opačný smer
    než `change_impact.py`, ktorý vychádza zo zmeny a pozerá, čo nasledovalo.

    1. ZLOMY — pre účet a každú kampaň s dostatkom dát: kliky, náklady, cena za klik, CTR, miera konverzie,
       konverzie, hodnota konverzie (e-shop) a straty podielu zobrazení pre rozpočet a hodnotenie (vyhľadávanie).
       Rad sa rozdelí na úseky so stálou úrovňou (PELT, `stat_models.pelt_segments`: Poissonov model s korekciou na
       rozptyl nad náhodu, úsek aspoň 7 dní). Zlom = hranica dvoch úsekov, ktoré sa líšia aspoň o --min-change
       (20 %). Kliky, náklady a konverzie sa porovnávajú oproti obvyklému dňu v týždni kampane, aby víkend nebol
       zlom. Konverzie, miera konverzie a hodnota len do dňa, keď dobehlo 95 % konverzií (krivka účtu). Mäkké
       konverzie (košík, zobrazenie stránky) sa odpočítajú. „Sila“ je pomer vierohodnosti dvoch susedných úsekov
       po korekcii na rozptyl (nad ~10 jasný zlom).
    2. PODOZRIVÉ ZMENY — všetko, čo sa stalo 0 až 14 dní pred prvým dňom novej úrovne, so skóre
       čas × rozsah × súvislosť:
         čas        0–1 deň 1,0 · 2–3 dni 0,8 · 4–7 dní 0,6 · 8–14 dní 0,35
         rozsah     tá istá kampaň 1,0 · celý účet (meranie, GTM, feed, log) 0,7 · iná kampaň 0,3
         súvislosť  či taký druh zmeny hýbe touto metrikou (tabuľka PLAUSIBLE: rozpočet → kliky a strata pre
                    rozpočet, cieľ → cena za klik a strata pre hodnotenie, meranie → konverzie, nie kliky…)
       Zdroje: archív zmien kampaní a rozpočtov (operations/change-archive, od jeho začiatku), change_event za
       30 dní (kľúčové slová, vylučujúce slová, reklamy, podklady, cielenie, skupiny; s autorom a nástrojom, aj
       automaticky použité odporúčania Googlu), naše zápisy cez API staršie než 30 dní (operations/api-zapisy),
       nálezy dennej kontroly (zmena merania a nastavení konverzií, posun merania, výpadok feedu, robots.txt),
       záznamy v logu klienta (okrem „len čítanie“), zmeny našich cien (operations/ceny) a s --gtm verzie
       kontajnera GTM (zmeny webu a merania, ktoré v histórii Google Ads nie sú).
    3. ZLOM NARAZ V CELOM ÚČTE — rovnaká metrika a smer v aspoň 3 kampaniach a polovici hodnotených do 3 dní:
       skôr meranie, web, sezóna alebo zmena u Googlu než zmena v jednej kampani.
    4. ZLOM BEZ PODOZRIVEJ ZMENY — čo overiť mimo účtu podľa metriky (dopyt, konkurencia, meranie, web, ceny).

    Zmena pred zlomom je podozrivá, nie dokázaná príčina. Dve zmeny v ten istý deň a v tej istej kampani sa z čísel
    oddeliť nedajú, skript to povie. Skript LEN ČÍTA (Google Ads, GTM, súbory) a nič nemení.

POUŽITIE
    python3 scripts/shift_suspects.py --client svetloshop
    python3 scripts/shift_suspects.py --client klimaservis --around 2026-10-14        # zlomy ±7 dní okolo dátumu
    python3 scripts/shift_suspects.py --client notebookbazar --campaign bazar --metric cvr --metric conv --gtm

    --client      klient z operations/daily-check-config.json (povinné)
    --days        dĺžka okna (default 90 dní do včera)
    --end         posledný deň okna (default včera)
    --campaign    len kampane, ktorých názov obsahuje text (účet spolu sa ukáže vždy)
    --metric      clicks | cost | cpc | ctr | cvr | conv | aov | lost_budget | lost_rank (opakovateľné)
    --around      len zlomy do 7 dní od dátumu
    --min-change  najmenšia zmena úrovne (default 0.2 = 20 %)
    --gtm         doplní verzie kontajnera GTM z registra (operations/clients.yaml, gtm_api); ~5 s na verziu
                  kvôli limitu Tag Manager API
    --top         najviac zlomov vo výpise (default 12)

OBMEDZENIA
    - change_event drží 30 dní; staršie zmeny kľúčových slov, reklám a negatív sú len v našich zápisoch cez API
      a v logu. Zmeny kampaní a rozpočtov má archív od svojho začiatku (_pokrytie.json).
    - Zmeny konverzných akcií change_event nevracia; vidno ich len cez nálezy dennej kontroly a log.
    - Verzia GTM nemá dátum zverejnenia, len vytvorenia (zverejnenie ju zvyčajne v ten deň vytvorí).
    - PELT pri malých číslach zlom nenájde (to je správne: pri pár konverziách sa úroveň od náhody neodlíši).
"""
from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import json
import math
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import budget_advisor as ba  # noqa: E402  (klient API, mäkké konverzie, formát čísel)
import change_impact  # noqa: E402  (krivka dobiehania, voľba metriky účtu)
import stat_models  # noqa: E402  (PELT)

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE_DIR = ROOT / "operations" / "change-archive"
API_LOG_DIR = ROOT / "operations" / "api-zapisy"
PRICES_DIR = ROOT / "operations" / "ceny"
CLIENTS_DIR = ROOT / "clients"
HUB_PATH = Path(__file__).resolve().parent.parent / "operations" / "clients.yaml"
GCLOUD_BIN = "/opt/homebrew/share/google-cloud-sdk/bin"

MIN_CHANGE = 0.20           # zlom = úrovne sa líšia aspoň o 20 % (rovnako ako stat_models.DROP_MIN_CHANGE)
LOOKBACK = 14               # zmeny do 14 dní pred zlomom
AROUND_DAYS = 7             # --around: zlomy do 7 dní od dátumu
MIN_SCORE = 0.15            # podozrivé s nižším skóre sa nevypisujú
TOP_SUSPECTS = 3
STOPPED = 0.05              # úroveň po zlome pod 5 % pôvodnej = kampaň prestala míňať
STOPPED_CHECK = ("kampaň prestala míňať: stav a dátum konca kampane, rozpočet a limit rozpočtu účtu, zamietnuté "
                 "reklamy alebo produkty (feed, `/feed-audit`), platby, plánovanie reklám")
SEGMENT_MIN = {"aov": ("exposure", 15),   # hodnota objednávky: aspoň 15 konverzií v každom úseku
               "cvr": ("count", 10),      # miera konverzie a konverzie: aspoň 10 konverzií v oboch úsekoch spolu
               "conv": ("count", 10)}
ONE_DAY_SHARE = 0.5         # úsek, v ktorom jeden deň nesie viac než polovicu, nie je trvalá úroveň
BLIP_DAYS = 21              # úsek do 3 týždňov medzi dvoma opačnými zlommi, po ktorom sa úroveň vráti…
BLIP_BACK = 0.2             # …do 20 % pôvodnej = dočasný výkyv (akcia, výpadok), jeden riadok
WEAK = 30                   # sila zlomu, pod ktorou je deň zlomu odhad ±1–2 dni
TIE = 0.05                  # dve najlepšie podozrivé do tohto rozdielu = nedajú sa oddeliť
ACCOUNT_TOP = 4             # najviac zlomov účtu spolu vo výpise, zvyšok miesta majú kampane
ACCOUNT_WIDE_MIN = 3        # zlom naraz v aspoň toľkých kampaniach…
ACCOUNT_WIDE_SHARE = 0.5    # …a v polovici hodnotených
ACCOUNT_WIDE_DAYS = 3       # …do toľkých dní od seba
CHANGE_EVENT_DAYS = 30      # change_event drží 30 dní
CHANGE_EVENT_LIMIT = 10000
GTM_PAUSE = 4.2             # Tag Manager API: 0,25 požiadavky za sekundu na projekt
GTM_MAX_VERSIONS = 12
PRICE_MIN_PRODUCTS = 5      # zmena ceny pri aspoň 5 produktoch…
PRICE_MIN_SHARE = 0.10      # …a 10 % sledovaných v jeden deň

# metrika: (popis, minimálny objem, pri ktorom sa hodnotí, či čaká na dobehnutie konverzií, formát úrovne)
METRICS = {
    "clicks": ("Kliky za deň", 100, False, "count"),
    "cost": ("Náklady za deň", 100, False, "money"),
    "cpc": ("Cena za klik", 100, False, "money2"),
    "ctr": ("CTR", 100, False, "pct"),
    "cvr": ("Miera konverzie", 20, True, "pct"),
    "conv": ("Konverzie za deň", 20, True, "count1"),
    "aov": ("Hodnota konverzie", 30, True, "money"),
    "lost_budget": ("Strata zobrazení pre rozpočet", 100, False, "pct"),
    "lost_rank": ("Strata zobrazení pre hodnotenie", 100, False, "pct"),
}
VOLUME_OF = {"clicks": "clicks", "cost": "clicks", "cpc": "clicks", "ctr": "clicks", "cvr": "conv", "conv": "conv",
             "aov": "conv", "lost_budget": "clicks", "lost_rank": "clicks"}

# Ktorá zmena hýbe ktorou metrikou (1 = priamo, 0,5 = možno). Pomôcka na poradie, nie pravidlo Googlu.
PLAUSIBLE = {
    "rozpočet":        {"clicks": 1, "cost": 1, "lost_budget": 1, "conv": .7, "cpc": .5, "cvr": .2},
    "cieľ a ponuky":   {"clicks": 1, "cost": 1, "cpc": 1, "lost_rank": 1, "conv": .7, "cvr": .5, "aov": .5,
                        "ctr": .3, "lost_budget": .5},
    "stav":            {"clicks": 1, "cost": 1, "conv": 1, "cpc": .3, "cvr": .3, "ctr": .3, "lost_budget": .5},
    "siete":           {"clicks": 1, "cost": 1, "ctr": 1, "cpc": .7, "cvr": .7, "conv": .5},
    "cielenie":        {"clicks": 1, "cost": 1, "cvr": .7, "conv": .7, "cpc": .5, "ctr": .5, "lost_rank": .3},
    "kľúčové slová":   {"clicks": 1, "cost": 1, "cvr": 1, "cpc": .7, "ctr": .7, "conv": .7, "lost_rank": .5,
                        "aov": .3},
    "vylučujúce slová": {"clicks": .6, "cost": .6, "cvr": .6, "ctr": .5, "conv": .3, "cpc": .3},
    "reklamy a podklady": {"ctr": 1, "cvr": .5, "lost_rank": .5, "clicks": .4, "cpc": .3, "conv": .3},
    "skupiny":         {"clicks": .8, "cost": .8, "cpc": .7, "cvr": .4, "conv": .4, "ctr": .4},
    "meranie":         {"conv": 1, "cvr": 1, "aov": 1, "cpc": .3, "cost": .2, "clicks": .1},
    "feed a ceny":     {"clicks": .7, "cost": .7, "cvr": .7, "aov": .7, "conv": .7, "ctr": .5, "cpc": .3},
    "web":             {"cvr": 1, "conv": 1, "aov": .5, "clicks": .3, "cost": .3},
    "záznam v logu":   {"clicks": .4, "cost": .4, "cpc": .4, "ctr": .4, "cvr": .4, "conv": .4, "aov": .4,
                        "lost_budget": .4, "lost_rank": .4},
    "iné":             {"clicks": .3, "cost": .3, "cpc": .3, "ctr": .3, "cvr": .3, "conv": .3, "aov": .3},
}
ARCHIVE_LEVER = {
    "rozpocet": "rozpočet", "rozpocet_nastavenie": "rozpočet", "priradeny_rozpocet": "rozpočet",
    "troas": "cieľ a ponuky", "tcpa": "cieľ a ponuky", "max_cpc": "cieľ a ponuky", "tis": "cieľ a ponuky",
    "strategia": "cieľ a ponuky", "ciele_konverzii": "meranie", "stav": "stav", "terminy": "stav",
    "siete": "siete", "poloha": "cielenie", "frekvencia": "cielenie", "ai_max": "kľúčové slová",
    "ai_max_migracia": "kľúčové slová", "zhoda_migracia": "kľúčové slová",
    "automatizacia_podkladov": "reklamy a podklady",
}
ARCHIVE_SKIP = {"nazov", "ine"}           # premenovanie a sledovacie parametre výkon nehýbu
DAILY_CHECK_CODES = {"CONV_SETTINGS": "meranie", "MEASUREMENT_CHANGE": "meranie", "CONV_SHIFT": "meranie",
                     "CONV_SPIKE": "meranie", "GA4_ZERO": "meranie", "FEED_DROP": "feed a ceny", "ROBOTS_BLOCK": "web"}
LOG_SKIP = ("len citanie", "nic nemen", "bez zmeny", "neimplement", "navrh", "podklad", "vyhodnoten", "weekly",
            "audit", "report", "analyz", "zisten", "kontrol", "prehlad", "otazk", "call", "odpoved", "naming",
            "utm", "premenov", "nazv", "monitor", "temy ")
# Záznam v logu je zmena, len keď hovorí, že sa niečo urobilo.
LOG_ACTION = ("nasaden", "zmen", "upraven", "uprava", "pridan", "odstran", "vypnut", "vypnu", "zapnut", "zapnu",
              "spusten", "spust", "pozastav", "presun", "nastav", "oprav", "zvysen", "znizen", "vymen", "implement",
              "zaloz", "prepnut", "doplnen", "obnoven", "zruse")
LOG_KINDS = [("meranie", ("konverz", "meran", "gtm", "tag ", "ga4", "consent")),
             ("web", ("web", "strank", "landing", "formular")),
             ("vylučujúce slová", ("vylucuj", "negat")),
             ("reklamy a podklady", ("reklam", "nadpis", "rsa", "text", "podklad", "obrazk")),
             ("kľúčové slová", ("klucov", "slov", "zhod")),
             ("rozpočet", ("rozpoc",)),
             ("cieľ a ponuky", ("troas", "tcpa", "ciel", "strateg", "strop")),
             ("feed a ceny", ("feed", "titulk", "produkt", "cen"))]
OUTSIDE = {
    "clicks": "dopyt na trhu (`/keyword-monitor`, prehľad trhu), konkurencia (Štatistiky aukcií), strata pre "
              "hodnotenie a rozpočet",
    "cost": "dopyt na trhu, cena za klik (konkurencia), rozpočty",
    "cpc": "konkurencia (Štatistiky aukcií, `/auction-insights`), Quality Score (`quality_score.py`), cieľ stratégie",
    "ctr": "konkurencia a pozícia, nové dopyty (`/negative-keywords`), reklamy, ktoré Google prestal zobrazovať",
    "cvr": "meranie (`--gtm`, GA4: vidí pokles aj web?), cieľová stránka a web, ponuka a ceny, nové dopyty",
    "conv": "meranie (`--gtm`, GA4), web, sezóna (`/keyword-monitor`), kliky a miera konverzie zvlášť",
    "aov": "ceny a akcie (`price_history.py report`), sortiment, zľavové kódy, mix produktov",
    "lost_budget": "rozpočet pri vyššej cene za klik, zdieľaný rozpočet, prečerpanie inej kampane",
    "lost_rank": "konkurencia (Štatistiky aukcií), cieľ stratégie, Quality Score, zamietnuté reklamy",
}
WEEKDAY_METRICS = {"clicks", "cost", "conv"}


# ---------- rady ----------

def blank() -> dict:
    return {"cost": 0.0, "clicks": 0.0, "impressions": 0.0, "conv": 0.0, "value": 0.0,
            "eligible": 0.0, "lost_budget": 0.0, "lost_rank": 0.0}


def fill_days(days: dict[date, dict], end: date) -> dict[date, dict]:
    """Doplní nulové dni medzi prvým dňom s dátami a koncom okna (pozastavená kampaň = 0 klikov, nie chýbajúci deň)."""
    if not days:
        return {}
    d, out = min(days), {}
    while d <= end:
        out[d] = days.get(d) or blank()
        d += timedelta(days=1)
    return out


def weekday_factors(days: dict[date, dict], key: str) -> dict[int, float]:
    """Obvyklý deň v týždni: priemer dňa / celkový priemer. Bez dát 1."""
    per = defaultdict(list)
    for d, m in days.items():
        per[d.weekday()].append(m[key])
    total = [v for vals in per.values() for v in vals]
    mean = sum(total) / len(total) if total else 0
    return {wd: (sum(v) / len(v) / mean if mean and v and sum(v) else 1.0) for wd, v in per.items()}


def series(days: dict[date, dict], metric: str, conv_end: date) -> list[tuple[date, float, float]]:
    """[(deň, expozícia, počet)] pre pelt_segments."""
    out = []
    if metric in WEEKDAY_METRICS:
        key = metric
        f = weekday_factors({d: m for d, m in days.items() if metric != "conv" or d <= conv_end}, key)
        for d, m in sorted(days.items()):
            if metric == "conv" and d > conv_end:
                continue
            out.append((d, max(f.get(d.weekday(), 1.0), 0.05), m[key]))
        return out
    for d, m in sorted(days.items()):
        if metric == "cpc":
            out.append((d, m["clicks"], m["cost"]))
        elif metric == "ctr":
            out.append((d, m["impressions"], m["clicks"]))
        elif metric == "cvr" and d <= conv_end:
            out.append((d, m["clicks"], m["conv"]))
        elif metric == "aov" and d <= conv_end:
            out.append((d, m["conv"], m["value"]))
        elif metric in ("lost_budget", "lost_rank"):
            out.append((d, m["eligible"], m[metric]))
    return out


def seg_loglik(seg: dict) -> float:
    c, x = seg["count"], seg["exposure"]
    return c * math.log(c / x) - c if c > 0 and x > 0 else 0.0


def find_shifts(rad: list[tuple[date, float, float]], min_change: float, metric: str = "") -> list[dict]:
    """Zlomy z PELT: hranice susedných úsekov, ktoré sa líšia aspoň o min_change, so silou zlomu.
    Pri konverziách a hodnote objednávky musia mať úseky dosť konverzií (SEGMENT_MIN): pár objednávok za týždeň
    hodnotu konverzie pohne náhodou a jedna veľká objednávka je ťažký chvost, ktorý korekcia rozptylu nezachytí."""
    rad = [r for r in rad if r[1] > 0]
    if len(rad) < 2 * stat_models.PELT_MIN_SEGMENT:
        return []
    segs = stat_models.pelt_segments(rad)
    phi = stat_models._dispersion(rad)
    out = []

    def one_day(seg: dict) -> bool:
        """Úsek, ktorý ťahá jeden deň (veľká objednávka, jednodňový skok): nad ONE_DAY_SHARE jeho počtu."""
        vals = [c for d, _, c in rad if seg["start"] <= d <= seg["end"]]
        return bool(vals) and seg["count"] > 0 and max(vals) > ONE_DAY_SHARE * seg["count"]

    for a, b in zip(segs, segs[1:]):
        if a["rate"] <= 0 and b["rate"] <= 0:
            continue
        change = (b["rate"] / a["rate"] - 1) if a["rate"] > 0 else math.inf
        if abs(change) < min_change:
            continue
        short, other = (a, b) if a["days"] <= b["days"] else (b, a)
        if short["rate"] > other["rate"] and one_day(short):     # výkyv hore z jedného dňa (pád na nulu ostáva)
            continue
        need = SEGMENT_MIN.get(metric)
        if need:
            field, n = need
            if field == "exposure" and min(a["exposure"], b["exposure"]) < n:
                continue
            if field == "count" and a["count"] + b["count"] < n:
                continue
        merged = {"count": a["count"] + b["count"], "exposure": a["exposure"] + b["exposure"]}
        strength = 2 * (seg_loglik(a) + seg_loglik(b) - seg_loglik(merged)) / phi
        out.append({"day": b["start"], "before": a, "after": b, "change": change, "strength": strength})
    return merge_blips(out)


def merge_blips(shifts: list[dict]) -> list[dict]:
    """Dva opačné zlomy okolo krátkeho úseku, po ktorom sa úroveň vráti, sú jeden dočasný výkyv."""
    out, i = [], 0
    while i < len(shifts):
        s = shifts[i]
        nxt = shifts[i + 1] if i + 1 < len(shifts) else None
        if (nxt and nxt["before"] is s["after"] and s["after"]["days"] <= BLIP_DAYS
                and (s["change"] > 0) != (nxt["change"] > 0) and s["before"]["rate"] > 0
                and abs(nxt["after"]["rate"] / s["before"]["rate"] - 1) <= BLIP_BACK):
            out.append({**s, "blip_end": s["after"]["end"], "back": nxt["after"],
                        "strength": max(s["strength"], nxt["strength"])})
            i += 2
            continue
        out.append(s)
        i += 1
    return out


# ---------- zmeny ----------

def suspect(day: date, kind: str, text: str, campaign_id: str | None = None, campaign: str = "",
            who: str = "", source: str = "") -> dict:
    return {"day": day, "kind": kind, "text": text, "campaign_id": campaign_id, "campaign": campaign,
            "who": who, "source": source}


def short(text: str, n: int = 60) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= n else text[:n - 1] + "…"


def from_archive(client: str, start: date) -> tuple[list[dict], str]:
    path = ARCHIVE_DIR / f"{client}.csv"
    if not path.exists():
        return [], "archív zmien klienta chýba"
    cov = {}
    cov_path = ARCHIVE_DIR / "_pokrytie.json"
    if cov_path.exists():
        cov = json.loads(cov_path.read_text(encoding="utf-8")).get(client, {})
    grouped = defaultdict(list)
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            day = date.fromisoformat(r["cas"][:10])
            if day < start - timedelta(days=LOOKBACK) or r["paka"] in ARCHIVE_SKIP:
                continue
            kind = ARCHIVE_LEVER.get(r["paka"], "iné")
            for cid, name in zip(r["kampan_id"].split(";"), r["kampan"].split(" ; ")):
                grouped[(day, cid.strip(), name.strip(), kind, r["kto"], r["cez"])].append(r)
    out = []
    for (day, cid, name, kind, who, via), rows in grouped.items():
        parts = []
        for paka in dict.fromkeys(r["paka"] for r in rows):           # poradie zachované
            same = [r for r in rows if r["paka"] == paka]
            first, last = same[0], same[-1]
            if paka in ("rozpocet_nastavenie", "priradeny_rozpocet") and any(r["paka"] == "rozpocet" for r in rows):
                continue                                              # nový rozpočet: stačí jeho suma
            unit = f" {last['jednotka']}" if last["jednotka"] else ""
            parts.append(f"{paka.replace('_', ' ')} {short(first['pred']) or '—'} → {short(last['po']) or '—'}{unit}"
                         + (f" ({len(same)}× v ten deň)" if len(same) > 1 else ""))
        out.append(suspect(day, kind, "; ".join(parts), cid, name, who, via))
    return out, f"archív zmien kampaní a rozpočtov od {cov.get('od', '?')}"


def archive_from(client: str) -> date | None:
    cov_path = ARCHIVE_DIR / "_pokrytie.json"
    if not cov_path.exists():
        return None
    od = json.loads(cov_path.read_text(encoding="utf-8")).get(client, {}).get("od")
    return date.fromisoformat(od[:10]) if od else None


def criterion_kind(res_type: str, ev) -> tuple[str, str]:
    """Druh zmeny a popis z typu zdroja change_event."""
    if res_type == "AD_GROUP_CRITERION":
        crit = ev.new_resource.ad_group_criterion if ev.new_resource.ad_group_criterion.criterion_id else \
            ev.old_resource.ad_group_criterion
        if crit.keyword.text:
            return ("vylučujúce slová", "vylučujúce slová v skupine") if crit.negative else \
                ("kľúčové slová", "kľúčové slová")
        return "cielenie", "cielenie skupiny"
    if res_type == "CAMPAIGN_CRITERION":
        crit = ev.new_resource.campaign_criterion if ev.new_resource.campaign_criterion.criterion_id else \
            ev.old_resource.campaign_criterion
        ctype = crit.type_.name
        if ctype == "KEYWORD":
            return "vylučujúce slová", "vylučujúce slová v kampani"
        names = {"LOCATION": "poloha", "PROXIMITY": "poloha (okruh)", "AD_SCHEDULE": "časový rozvrh",
                 "DEVICE": "zariadenia", "USER_LIST": "publiká", "LANGUAGE": "jazyk", "PLACEMENT": "umiestnenia"}
        if ctype in ("UNSPECIFIED", "UNKNOWN"):
            return "cielenie", "cielenie alebo vylúčenia kampane"
        return "cielenie", names.get(ctype, f"cielenie ({ctype.lower()})")
    if res_type in ("AD_GROUP_AD", "AD"):
        return "reklamy a podklady", "reklamy"
    if "ASSET" in res_type:
        return "reklamy a podklady", "podklady"
    if res_type in ("AD_GROUP", "AD_GROUP_BID_MODIFIER"):
        return "skupiny", "reklamné skupiny"
    return "iné", res_type.lower()


OPS = {"CREATE": "nové", "UPDATE": "zmenené", "REMOVE": "odstránené"}


def from_change_event(ga, customer_id: str, prefix: str | None, end: date, names: dict[str, str]) -> list[dict]:
    """Zmeny pod úrovňou kampane za 30 dní (kampane a rozpočty má archív s hodnotami), zoskupené po dni,
    kampani, druhu, autorovi a nástroji."""
    start = end - timedelta(days=CHANGE_EVENT_DAYS - 2)
    query = f"""
        SELECT change_event.change_date_time, change_event.user_email, change_event.client_type,
               change_event.change_resource_type, change_event.resource_change_operation, change_event.campaign,
               change_event.old_resource, change_event.new_resource
        FROM change_event
        WHERE change_event.change_date_time BETWEEN '{start.isoformat()}' AND '{(end + timedelta(days=2)).isoformat()}'
          AND change_event.change_resource_type NOT IN ('CAMPAIGN', 'CAMPAIGN_BUDGET')
        ORDER BY change_event.change_date_time ASC
        LIMIT {CHANGE_EVENT_LIMIT}"""
    grouped = defaultdict(lambda: defaultdict(int))
    for r in ga.search(customer_id=customer_id, query=query):
        ev = r.change_event
        cid = ev.campaign.split("/")[-1] if ev.campaign else None
        name = names.get(cid, "") if cid else ""
        if prefix and cid and not name.startswith(prefix):
            continue
        kind, label = criterion_kind(ev.change_resource_type.name, ev)
        key = (date.fromisoformat(ev.change_date_time[:10]), cid, name, kind, label, ev.user_email,
               ev.client_type.name)
        grouped[key][OPS.get(ev.resource_change_operation.name, ev.resource_change_operation.name.lower())] += 1
    out = []
    for (day, cid, name, kind, label, who, via), ops in grouped.items():
        text = f"{label}: " + ", ".join(f"{n}× {op}" for op, n in sorted(ops.items()))
        if via == "GOOGLE_ADS_RECOMMENDATIONS":
            text += " — automaticky použité odporúčanie Googlu"
        out.append(suspect(day, kind, text, cid, name, who, via))
    return out


def from_api_log(client: str, start: date, before: date, adgroup_campaign: dict[str, str],
                 names: dict[str, str]) -> list[dict]:
    """Naše zápisy cez ads_write.py staršie než okno change_event (novšie sú v change_event s autorom)."""
    path = API_LOG_DIR / f"{client}.csv"
    if not path.exists():
        return []
    grouped = defaultdict(int)
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            day = date.fromisoformat(r["cas"][:10])
            if not (start - timedelta(days=LOOKBACK) <= day < before) or r["zdroj"] in ("campaign", "campaign_budget"):
                continue
            res = r["resource_name"]
            m = re.search(r"campaign(?:Criteria|s)/(\d+)", res)
            cid = m.group(1) if m else None
            m = re.search(r"adGroup(?:Criteria|Ads|s|Assets)/(\d+)", res)
            if not cid and m:
                cid = adgroup_campaign.get(m.group(1))
            src = r["zdroj"]
            neg = '"negative": true' in r["po"]
            kind = ("vylučujúce slová" if neg or "negative" in src else
                    "kľúčové slová" if "keyword" in r["po"] else
                    "reklamy a podklady" if "ad" in src or "asset" in src else "iné")
            grouped[(day, cid, kind, r["ucel"])] += 1
    return [suspect(day, kind, f"zápis cez API: {purpose} ({n}×)", cid, names.get(cid or "", ""), "náš tím",
                    "operations/api-zapisy")
            for (day, cid, kind, purpose), n in grouped.items()]


def from_daily_check(client: str, start: date, names_by_text: dict[str, str]) -> list[dict]:
    """Nálezy dennej kontroly, ktoré sú zmenou (meranie, feed, robots.txt). Report dňa D hodnotí deň D − 1;
    opakovaný nález sa počíta od prvého dňa série."""
    folder = CLIENTS_DIR / client / "reports" / "dailycheck"
    if not folder.exists():
        return []
    runs: dict[tuple[str, str], list[tuple[date, str]]] = defaultdict(list)
    for f in sorted(folder.glob("*.md")):
        try:
            report_day = date.fromisoformat(f.stem[:10])
        except ValueError:
            continue
        if report_day < start - timedelta(days=LOOKBACK):
            continue
        for line in f.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\|\s*[^|]+\|\s*`([A-Z_]+)`\s*\|\s*([^|]+)\|\s*(.+?)\s*\|?$", line)
            if m and m.group(1) in DAILY_CHECK_CODES:
                runs[(m.group(1), m.group(2).strip())].append((report_day, m.group(3)))
    out = []
    for (code, where), hits in runs.items():
        prev = None
        for day, msg in hits:
            if prev is None or (day - prev).days > 2:
                cid = names_by_text.get(where)
                short = msg if len(msg) <= 160 else msg[:157] + "…"
                out.append(suspect(day - timedelta(days=1), DAILY_CHECK_CODES[code], f"{code}: {short}", cid,
                                   where if cid else "", "denná kontrola", f"dailycheck/{day.isoformat()}"))
            prev = day
    return out


def fold(text: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


def from_log(client: str, start: date) -> list[dict]:
    """Záznamy v logu klienta „## YYYY-MM-DD — …“, ktoré niečo menili (bez „len čítanie“, návrhov a podkladov)."""
    path = CLIENTS_DIR / client / "log.md"
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"#{2,3}\s+(\d{4}-\d{2}-\d{2})\s*[—–-]?\s*(.*)", line)
        if not m:
            continue
        day = date.fromisoformat(m.group(1))
        text = m.group(2).strip()
        f = fold(text)
        if day < start - timedelta(days=LOOKBACK) or any(s in f for s in LOG_SKIP) \
                or not any(w in f for w in LOG_ACTION):
            continue
        kind = next((k for k, words in LOG_KINDS if any(w in f for w in words)), "záznam v logu")
        out.append(suspect(day, kind, f"log: {text}", None, "", "log klienta", f"clients/{client}/log.md"))
    return out


def from_prices(client: str, start: date) -> list[dict]:
    """Dni, keď sa zmenila naša cena pri aspoň 5 produktoch a 10 % sledovaných (akcia, zdraženie)."""
    path = PRICES_DIR / f"{client}.csv"
    if not path.exists():
        return []
    items, changed = set(), defaultdict(list)
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            if r.get("zdroj") != "nasa":
                continue
            items.add(r["item_id"])
            if r["pred"] and r["po"] and r["pred"] != r["po"]:
                changed[date.fromisoformat(r["datum"])].append((float(r["pred"]), float(r["po"])))
    out = []
    for day, pairs in sorted(changed.items()):
        if day < start - timedelta(days=LOOKBACK) or len(pairs) < max(PRICE_MIN_PRODUCTS, PRICE_MIN_SHARE * len(items)):
            continue
        down = sum(1 for a, b in pairs if b < a)
        out.append(suspect(day, "feed a ceny", f"naša cena sa zmenila pri {len(pairs)} z {len(items)} produktov "
                                                f"({down} zlacnelo, {len(pairs) - down} zdraželo)", None, "",
                           "história cien", "operations/ceny"))
    return out


def gtm_container(customer_id: str) -> tuple[str, str] | None:
    """(accountId, containerId) kontajnera GTM z registra; pri viacerých trhoch podľa trhu účtu."""
    if not HUB_PATH.exists():
        return None
    import yaml
    hub = yaml.safe_load(HUB_PATH.read_text(encoding="utf-8")) or {}
    for entry in hub.values():
        if not isinstance(entry, dict):
            continue
        match = next((a for a in entry.get("google_ads") or [] if str(a.get("id")) == customer_id), None)
        if not match:
            continue
        public = entry.get("gtm")
        if isinstance(public, dict):
            public = public.get(match.get("trh"))
        ids = (entry.get("gtm_api") or {}).get(public)
        if ids and "/" in str(ids):
            a, c = str(ids).split("/", 1)
            return a.strip(), c.strip()
    return None


def gtm_get(url: str, token: str) -> dict:
    for attempt in range(4):
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 429) and attempt < 3:       # 403 tu býva limit volaní, nie oprávnenie
                time.sleep(GTM_PAUSE * (attempt + 2))
                continue
            raise
    return {}


def from_gtm(customer_id: str, start: date) -> tuple[list[dict], str]:
    ids = gtm_container(customer_id)
    if not ids:
        return [], "GTM: kontajner v registri (gtm_api) nie je"
    env = dict(os.environ, PATH=GCLOUD_BIN + os.pathsep + os.environ.get("PATH", ""))
    try:
        token = subprocess.check_output(["gcloud", "auth", "application-default", "print-access-token"],
                                        text=True, env=env, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return [], "GTM: chýba prihlásenie gcloud ADC"
    base = f"https://tagmanager.googleapis.com/tagmanager/v2/accounts/{ids[0]}/containers/{ids[1]}"
    try:
        headers = gtm_get(f"{base}/version_headers", token).get("containerVersionHeader", [])
        time.sleep(GTM_PAUSE)
        live = gtm_get(f"{base}/versions:live", token).get("containerVersionId")
    except (urllib.error.URLError, OSError) as exc:
        return [], f"GTM: nepodarilo sa načítať ({exc})"
    out, read = [], 0
    for h in sorted((h for h in headers if not h.get("deleted")), key=lambda h: -int(h["containerVersionId"])):
        if read >= GTM_MAX_VERSIONS:
            break
        time.sleep(GTM_PAUSE)
        try:
            v = gtm_get(f"{base}/versions/{h['containerVersionId']}", token)
        except (urllib.error.URLError, OSError):
            break
        read += 1
        created = datetime.fromtimestamp(int(v.get("fingerprint", "0")) / 1000).date()
        if created < start - timedelta(days=LOOKBACK):
            break
        name = v.get("name") or "bez názvu"
        desc = (v.get("description") or "").strip().replace("\n", " ")
        tag = " (dnes zverejnená)" if h["containerVersionId"] == live else ""
        out.append(suspect(created, "meranie", f"GTM verzia {h['containerVersionId']} „{name}“{tag}"
                                               + (f": {desc[:100]}" if desc else ""), None, "", "GTM",
                           "Tag Manager"))
    return out, f"GTM: {read} verzií kontajnera {ids[1]}"


# ---------- skóre ----------

def timing(days_before: int) -> float:
    if days_before in (-1, -2):                                # len pri slabom zlome (rank_suspects)
        return 0.4
    if days_before < 0 or days_before > LOOKBACK:
        return 0.0
    return 1.0 if days_before <= 1 else 0.8 if days_before <= 3 else 0.6 if days_before <= 7 else 0.35


def score(s: dict, shift_campaign: str | None, metric: str, shares: dict[str, float] | None = None) -> float:
    if shift_campaign is None:                                  # zlom účtu spolu
        # zmena v účte 0,7; zmena kampane podľa jej podielu na účte (kampaň s 5 % klikov účet sama nepohne)
        scope = 0.7 if s["campaign_id"] is None else 0.2 + 0.8 * (shares or {}).get(s["campaign_id"], 0.0)
    elif s["campaign_id"] is None:
        scope = 0.7
    else:
        scope = 1.0 if s["campaign_id"] == shift_campaign else 0.3
    return timing((s["shift_day"] - s["day"]).days) * scope * PLAUSIBLE.get(s["kind"], PLAUSIBLE["iné"]).get(metric, 0.1)


def rank_suspects(shift: dict, suspects: list[dict], shares: dict[str, float] | None = None
                  ) -> list[tuple[float, dict]]:
    """Zmeny 0–14 dní pred zlomom. Pri slabšom zlome (sila pod WEAK) aj 1–2 dni po ňom: hranica úseku je vtedy
    odhad a zlom mohol začať o deň-dva neskôr."""
    out = []
    early = 2 if shift["strength"] < WEAK else 0
    for s in suspects:
        if not (-early <= (shift["day"] - s["day"]).days <= LOOKBACK):
            continue
        sc = score({**s, "shift_day": shift["day"]}, shift["campaign_id"], shift["metric"], shares)
        if sc >= MIN_SCORE:
            out.append((sc, s))
    out.sort(key=lambda x: (-x[0], x[1]["day"]))
    return out


def merge_log(ranked: list[tuple[float, dict]]) -> tuple[list[tuple[float, dict]], list[dict]]:
    """Záznam v logu z toho istého dňa a druhu ako zmena v účte je jej vysvetlenie, nie ďalšia podozrivá zmena.
    Iný druh (meranie v logu a zmena polohy v účte v ten deň) ostáva samostatne."""
    same = {(x["day"], x["kind"]) for _, x in ranked if x["who"] != "log klienta"}
    keep, context = [], []
    for sc, x in ranked:
        if x["who"] == "log klienta" and (x["day"], x["kind"]) in same:
            context.append(x)
        else:
            keep.append((sc, x))
    return keep, context


def same_time(shift: dict, shifts: list[dict], names: dict[str, str]) -> list[tuple[str, dict]]:
    """Zlomy kampaní v tej istej metrike a smere do 3 dní od zlomu účtu, zoradené podľa veľkosti pri počtoch."""
    up = shift["change"] > 0
    found = [x for x in shifts if x["campaign_id"] and x["metric"] == shift["metric"] and (x["change"] > 0) == up
             and abs((x["day"] - shift["day"]).days) <= ACCOUNT_WIDE_DAYS]
    if shift["metric"] in WEEKDAY_METRICS:
        found.sort(key=lambda x: -abs(x["after"]["rate"] - x["before"]["rate"]))
    else:
        found.sort(key=lambda x: -x["strength"])
    return [(names[x["campaign_id"]], x) for x in found[:3]]


def account_wide(shifts: list[dict], evaluated: dict[str, int]) -> list[dict]:
    """Ten istý zlom (metrika, smer) vo viacerých kampaniach do 3 dní."""
    found = []
    by_metric = defaultdict(list)
    for s in shifts:
        if s["campaign_id"]:
            by_metric[(s["metric"], s["change"] > 0)].append(s)
    for (metric, up), items in by_metric.items():
        items.sort(key=lambda s: s["day"])
        for i, first in enumerate(items):
            group = [s for s in items[i:] if (s["day"] - first["day"]).days <= ACCOUNT_WIDE_DAYS]
            camps = {s["campaign_id"] for s in group}
            if len(camps) >= ACCOUNT_WIDE_MIN and len(camps) >= ACCOUNT_WIDE_SHARE * evaluated.get(metric, 0):
                found.append({"metric": metric, "up": up, "day": first["day"], "campaigns": camps})
                break
    return found


# ---------- výpis ----------

def level_text(v: float, fmt: str, currency: str) -> str:
    if fmt == "pct":
        return f"{v * 100:.1f} %".replace(".", ",")
    if fmt == "money2":
        return f"{ba.sk_num(v, 2)} {currency}"
    if fmt == "money":
        return f"{ba.sk_num(v, 0 if v >= 100 else 2)} {currency}"
    if fmt == "count1":
        return ba.sk_num(v, 1)
    return ba.sk_num(v, 0 if v >= 10 else 1)


def level(seg: dict) -> float:
    """Úroveň úseku v jednotkách metriky. Pri počtoch je expozícia obvyklý deň v týždni (priemer 1), takže miera
    je rovno počet za priemerný deň."""
    return seg["rate"]


def fetch_daily(ga, customer_id: str, start: date, end: date, prefix: str | None
                ) -> tuple[dict[str, dict[date, dict]], dict[str, str], dict[str, str]]:
    query = f"""
        SELECT campaign.id, campaign.name, campaign.advertising_channel_type, segments.date, metrics.cost_micros,
               metrics.clicks, metrics.impressions, metrics.conversions, metrics.conversions_value,
               metrics.search_impression_share, metrics.search_budget_lost_impression_share,
               metrics.search_rank_lost_impression_share
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.experiment_type = 'BASE'"""
    daily: dict[str, dict[date, dict]] = defaultdict(dict)
    names, channels = {}, {}
    for r in ga.search(customer_id=customer_id, query=query):
        if prefix and not r.campaign.name.startswith(prefix):
            continue
        cid = str(r.campaign.id)
        names[cid], channels[cid] = r.campaign.name, r.campaign.advertising_channel_type.name
        m = r.metrics
        row = blank()
        row.update(cost=m.cost_micros / 1e6, clicks=m.clicks, impressions=m.impressions, conv=m.conversions,
                   value=m.conversions_value)
        if m.search_impression_share and m.search_impression_share > 0 and m.impressions:
            elig = m.impressions / m.search_impression_share
            row.update(eligible=elig, lost_budget=elig * m.search_budget_lost_impression_share,
                       lost_rank=elig * m.search_rank_lost_impression_share)
        daily[cid][date.fromisoformat(r.segments.date)] = row
    return daily, names, channels


def main() -> int:
    ap = argparse.ArgumentParser(description="Kedy sa to zlomilo a čo tomu predchádzalo (len číta)")
    ap.add_argument("--client", required=True)
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--end", type=date.fromisoformat)
    ap.add_argument("--campaign")
    ap.add_argument("--metric", action="append", choices=list(METRICS))
    ap.add_argument("--around", type=date.fromisoformat)
    ap.add_argument("--min-change", type=float, default=MIN_CHANGE)
    ap.add_argument("--gtm", action="store_true")
    ap.add_argument("--top", type=int, default=12)
    ap.add_argument("--metric-mode", choices=["auto", "value", "conv"], default="auto")
    a = ap.parse_args()

    with open(ba.CONFIG_PATH, encoding="utf-8") as fh:
        accounts = [x for x in json.load(fh)["accounts"] if x["client"] == a.client]
    if not accounts:
        print(f"Klient '{a.client}' nie je v konfigurácii.")
        return 1
    account = accounts[0]
    customer_id, prefix = account["customer_id"], account.get("campaign_prefix")
    ga = ba.build_client(account.get("login_customer_id", os.environ.get("GOOGLE_ADS_CUSTOMER_ID", ""))).get_service("GoogleAdsService")
    currency = next(iter(ga.search(customer_id=customer_id,
                                   query="SELECT customer.currency_code FROM customer"))).customer.currency_code
    today = date.today()
    end = a.end or today - timedelta(days=1)
    start = end - timedelta(days=a.days - 1)

    daily, names, channels = fetch_daily(ga, customer_id, start, end, prefix)
    soft, _ = ba.fetch_conversion_mix(ga, customer_id, start, end)
    ba.remove_soft(daily, {cid: d for cid, d in soft.items() if cid in daily})
    raw_cost = sum(m["cost"] for d in daily.values() for m in d.values())
    raw_value = sum(m["value"] for d in daily.values() for m in d.values())
    has_value, _ = change_impact.value_metric(account, raw_value, raw_cost, a.metric_mode)
    lag = change_impact.fetch_lag(ga, customer_id, today, prefix)
    settle = change_impact.settled_lag_days(lag) or change_impact.LAG_DEFAULT
    conv_end = min(end, today - timedelta(days=settle))

    shown_metrics = a.metric or [m for m in METRICS if m != "aov" or has_value]
    # Kliky sa rátajú vždy pri konverziách: pokles konverzií s návštevnosťou je iná otázka než miera konverzie.
    metrics = list(dict.fromkeys(shown_metrics + (["clicks"] if "conv" in shown_metrics else [])))
    # Účet spolu + kampane
    rows: dict[str | None, dict[date, dict]] = {}
    total: dict[date, dict] = defaultdict(blank)
    for cid, days in daily.items():
        for d, m in days.items():
            for k in m:
                total[d][k] += m[k]
    rows[None] = fill_days(dict(total), end)
    for cid, days in daily.items():
        if a.campaign and a.campaign.lower() not in names[cid].lower():
            continue
        rows[cid] = fill_days(days, end)

    # Podiel kampane na účte podľa metriky (kliky pri návštevnosti, konverzie pri konverziách, náklady inak)
    basis = {"clicks": "clicks", "ctr": "clicks", "cpc": "cost", "cost": "cost", "lost_budget": "cost",
             "lost_rank": "cost", "cvr": "conv", "conv": "conv", "aov": "value"}
    shares: dict[str, dict[str, float]] = {}
    for metric, key in basis.items():
        tot = sum(m[key] for d in daily.values() for m in d.values())
        shares[metric] = {cid: sum(m[key] for m in d.values()) / tot for cid, d in daily.items()} if tot else {}

    shifts, evaluated = [], defaultdict(int)
    for cid, days in rows.items():
        sums = {k: sum(m[k] for d, m in days.items() if k != "conv" or d <= conv_end) for k in ("clicks", "conv")}
        for metric in metrics:
            label, min_vol, needs_settle, _ = METRICS[metric]
            if sums[VOLUME_OF[metric]] < min_vol:
                continue
            if metric.startswith("lost_") and not any(m["eligible"] for m in days.values()):
                continue
            rad = series(days, metric, conv_end)
            if cid is not None:
                evaluated[metric] += 1
            for s in find_shifts(rad, a.min_change, metric):
                s.update(metric=metric, campaign_id=cid)
                shifts.append(s)

    # Zdroje zmien
    suspects, notes = [], []
    arch, note = from_archive(a.client, start)
    suspects += arch
    notes.append(note)
    adgroup_campaign = {str(r.ad_group.id): str(r.campaign.id) for r in ga.search(
        customer_id=customer_id, query="SELECT ad_group.id, campaign.id FROM ad_group")}
    try:
        suspects += from_change_event(ga, customer_id, prefix, end, names)
        notes.append(f"change_event od {(end - timedelta(days=CHANGE_EVENT_DAYS - 2)).isoformat()} (kľúčové slová, "
                     f"negatíva, reklamy, podklady, cielenie, skupiny)")
    except Exception as exc:                                     # bez change_event pokračuj s ostatnými zdrojmi
        notes.append(f"change_event sa nepodarilo načítať ({exc.__class__.__name__})")
    suspects += from_api_log(a.client, start, end - timedelta(days=CHANGE_EVENT_DAYS - 2), adgroup_campaign, names)
    by_text = {n: cid for cid, n in names.items()}
    suspects += from_daily_check(a.client, start, by_text)
    suspects += from_log(a.client, start)
    suspects += from_prices(a.client, start)
    notes.append("zápisy cez API, denná kontrola, log klienta, história cien")
    if a.gtm:
        gtm, note = from_gtm(customer_id, start)
        suspects += gtm
        notes.append(note)
    else:
        notes.append("GTM nie (pridaj --gtm)")

    arch_from = archive_from(a.client)
    ce_from = end - timedelta(days=CHANGE_EVENT_DAYS - 2)
    if a.around:
        shifts = [s for s in shifts if abs((s["day"] - a.around).days) <= AROUND_DAYS]
    wide = account_wide(shifts, evaluated)
    shifts.sort(key=lambda s: -s["strength"])
    listed = [s for s in shifts if s["metric"] in shown_metrics]
    acc = [s for s in listed if s["campaign_id"] is None][:min(ACCOUNT_TOP, a.top)]
    shown = acc + [s for s in listed if s["campaign_id"] is not None][:max(0, a.top - len(acc))]

    title = account.get("name") or a.client
    print(f"# Kedy sa to zlomilo a čo tomu predchádzalo — {title} ({customer_id})\n")
    print(f"Okno {start.isoformat()} až {end.isoformat()} · konverzie, miera konverzie a hodnota do "
          f"{conv_end.isoformat()} (dobehlo 95 % konverzií po {settle} dňoch) · mäkké konverzie odpočítané · "
          f"zlom = úroveň aspoň o {a.min_change * 100:.0f} % iná, úseky aspoň {stat_models.PELT_MIN_SEGMENT} dní. "
          f"Skript nič nemení.")
    print("Zdroje zmien: " + "; ".join(notes) + ".\n")

    if wide:
        print("## Zlom naraz vo viacerých kampaniach\n")
        for w in wide:
            print(f"- {METRICS[w['metric']][0]} {'hore' if w['up'] else 'dole'} od ~{w['day'].isoformat()} v "
                  f"{len(w['campaigns'])} kampaniach z {evaluated[w['metric']]}: skôr meranie, web, sezóna alebo "
                  f"zmena u Googlu než zmena v jednej kampani.")
        print()

    print(f"## Zlomy ({len(listed)}, zobrazených {len(shown)}: najviac {ACCOUNT_TOP} za účet spolu, potom kampane "
          f"podľa sily)\n")
    if not shown:
        print("Žiadny zlom nad prahom: úrovne metrík sa v okne trvalo nezmenili, alebo je na to málo dát "
              "(pri malých číslach sa zmena od náhody neodlíši).")
    unexplained = []
    for i, s in enumerate(shown, 1):
        label, _, _, fmt = METRICS[s["metric"]]
        where = "Účet spolu" if s["campaign_id"] is None else names[s["campaign_id"]]
        b, af = level(s["before"]), level(s["after"])
        change = "nové" if math.isinf(s["change"]) else f"{s['change'] * 100:+.0f} %"
        if s.get("blip_end"):
            print(f"### {i}. {where}: {label} dočasne {level_text(b, fmt, currency)} → {level_text(af, fmt, currency)}"
                  f" ({change}) {s['day'].isoformat()} až {s['blip_end'].isoformat()}, potom späť na "
                  f"{level_text(s['back']['rate'], fmt, currency)}")
        else:
            print(f"### {i}. {where}: {label} {level_text(b, fmt, currency)} → {level_text(af, fmt, currency)} "
                  f"({change}) od {s['day'].isoformat()}")
        print(f"Sila {s['strength']:.0f} · pred {s['before']['start'].isoformat()}–{s['before']['end'].isoformat()}"
              f", po {s['after']['start'].isoformat()}–{s['after']['end'].isoformat()}"
              + (" · deň zlomu je odhad ±1–2 dni" if s["strength"] < WEAK else ""))
        if s["campaign_id"] is None:
            parts = same_time(s, shifts, names)
            if parts:
                print("Kampane so zlomom v rovnakom čase: " + "; ".join(
                    f"{n} {level_text(x['before']['rate'], fmt, currency)} → "
                    f"{level_text(x['after']['rate'], fmt, currency)} od {x['day'].isoformat()}" for n, x in parts))
        if s["metric"] in ("conv", "cvr") and s["campaign_id"]:
            traffic = next((x for x in shifts if x["campaign_id"] == s["campaign_id"] and x["metric"] == "clicks"
                            and (x["change"] > 0) == (s["change"] > 0)
                            and abs((x["day"] - s["day"]).days) <= ACCOUNT_WIDE_DAYS), None)
            if traffic and s["metric"] == "conv":
                print(f"Kliky tejto kampane sa zlomili v tom istom čase ({level_text(traffic['before']['rate'], 'count', currency)}"
                      f" → {level_text(traffic['after']['rate'], 'count', currency)} od {traffic['day'].isoformat()}): "
                      f"konverzie sa pohli s návštevnosťou, príčinu hľadaj pri klikoch.\n")
                continue
        ranked = rank_suspects(s, suspects, shares[s["metric"]] if s["campaign_id"] is None else None)
        ranked, context = merge_log(ranked)
        if not ranked:
            stopped = s["metric"] in ("clicks", "cost") and s["after"]["rate"] <= STOPPED * s["before"]["rate"]
            check = STOPPED_CHECK if stopped else OUTSIDE[s["metric"]]
            look_from = s["day"] - timedelta(days=LOOKBACK)
            blind = []
            if arch_from is None or look_from < arch_from:
                blind.append(f"zmeny kampaní a rozpočtov pred {arch_from.isoformat() if arch_from else '—'} "
                             f"(začiatok archívu)")
            if look_from < ce_from:
                blind.append(f"zmeny kľúčových slov, reklám a cielenia pred {ce_from.isoformat()} (change_event "
                             f"drží 30 dní; staršie len naše zápisy cez API a log)")
            print(f"Bez podozrivej zmeny 0–{LOOKBACK} dní pred zlomom. Over: {check}."
                  + (f" Nevidno: {'; '.join(blind)}." if blind else "") + "\n")
            unexplained.append(s)
            continue
        print("Podozrivé zmeny:")
        for j, (sc, x) in enumerate(ranked[:TOP_SUSPECTS], 1):
            days_before = (s["day"] - x["day"]).days
            scope = ("celý účet" if x["campaign_id"] is None else
                     "táto kampaň" if x["campaign_id"] == s["campaign_id"] else x["campaign"] or "iná kampaň")
            who = f" · {x['who']}" + (f" ({x['source']})" if x["source"] and x["source"] != x["who"] else "")
            when = f"{days_before} d pred" if days_before >= 0 else f"{-days_before} d po"
            print(f"  {j}. {sc:.2f} · {x['day'].isoformat()} ({when}) · {scope} · {x['kind']}: "
                  f"{x['text']}{who}")
        if len(ranked) > 1 and ranked[0][0] - ranked[1][0] <= TIE and ranked[0][1]["day"] == ranked[1][1]["day"]:
            print("  Prvé dve sa z čísel oddeliť nedajú (rovnaký deň, podobné skóre); rozhodni podľa toho, ktorá "
                  "metrika sa pohla (napr. strata pre hodnotenie → cieľ, nie text reklamy).")
        if len(ranked) > TOP_SUSPECTS:
            print(f"  … a {len(ranked) - TOP_SUSPECTS} ďalších s nižším skóre.")
        if context:
            print("  Log k týmto zmenám: " + "; ".join(f"{x['day'].isoformat()} {x['text'][5:]}" for x in context))
        print()

    print("## Ako čítať\n")
    print("Skóre = čas × rozsah × súvislosť (0–1). Podozrivá zmena nie je dokázaná príčina: rovnako hýbe číslami "
          "sezóna, konkurencia, web a meranie. Pri zlome bez podozrivej zmeny over zdroje mimo účtu. Čo nasledovalo "
          "po zmene rozpočtu alebo cieľa s porovnaním s kontrolou: `python3 scripts/change_impact.py --client "
          f"{a.client}`. Rozklad ROAS / ceny za konverziu na CPC × CR × AOV: `performance_drivers.py`.")
    if unexplained and not a.gtm and any(s["metric"] in ("cvr", "conv", "aov") for s in unexplained):
        print("\nZlom v konverziách bez podozrivej zmeny: spusti znova s `--gtm` (verzie kontajnera GTM).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

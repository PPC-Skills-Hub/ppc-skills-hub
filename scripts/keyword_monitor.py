#!/usr/bin/env python3
"""
Mesačný monitor kľúčových slov (Google Keyword Planner)
=======================================================

ÚČEL
    Raz mesačne uloží pre klienta obraz trhu z Keyword Plannera a z uložených obrazov povie:
      - ktoré TÉMY rastú a klesajú po odpočítaní sezóny,
      - kedy má téma sezónny vrchol a či sa práve blíži,
      - ktoré slová v trhu pribudli a zmizli oproti minulému mesiacu,
      - kde skočila cena za klik alebo konkurencia,
      - čo sa hľadá, ale v účte to nie je ako kľúčové slovo.

    Prečo ukladať: Keyword Planner vracia mesačnú hľadanosť až 48 mesiacov dozadu, ale cenu za klik
    a konkurenciu len AKTUÁLNE (overené 12. 10. 2026: pre akékoľvek zvolené obdobie vracia rovnaké hodnoty).
    Mesiac, ktorý sa neuloží, sa už spätne zistiť nedá.

    Režim `gap` postaví posledný obraz trhu vedľa toho, čo účet naozaj obsluhuje (kľúčové slová s typom
    zhody a viditeľné dopyty Search, Shopping a PMax za okno):
      - TRH A ÚČET PO TÉMACH: podiel témy na hľadanosti oproti jej podielu na nákladoch účtu,
      - POKRYTIE: aká časť hľadanosti témy má presné slovo, len frázové alebo voľné slovo, len dopyt
        v Search, len Shopping alebo PMax, širšie slovo bez zobrazení, alebo nič,
      - HĽADANÉ SLOVÁ BEZ PRESNÉHO SLOVA a z nich tie, ktoré už cez iné slovo alebo Shopping konvertujú,
      - s cieľom z briefu (--goal-roas / --goal-cpa) ÚNOSNÉ CPC: najvyššia cena za klik, pri ktorej Search bez
        brandu za okno plní cieľ (e-shop hodnota konverzií na klik ÷ cieľový ROAS, lead gen cieľová cena za
        konverziu × miera konverzie), s 90 % Wilsonovým intervalom miery konverzie, a pri slovách stĺpec
        únosné / na hrane / pridrahé / neisté podľa ponuky na vrch stránky zo snapshotu. Pod 30 konverziami
        za okno len „málo dát“. Téma s 30+ konverziami v dopytoch Search má vlastnú mieru konverzie.
    Slovo z trhu a dopyt z účtu sa párujú cez sadu koreňov slov (bez diakritiky, bez predložiek, bez ohľadu
    na poradie), lebo Keyword Planner hľadanosť tvarov a poradí toho istého spojenia spája do jedného slova.

    Skript LEN ČÍTA (účet aj Keyword Planner) a zapisuje iba do `operations/keyword-monitor/`.

ČO SA SLEDUJE (sada slov klienta)
    U  kľúčové slová zapnuté v účte
    D  dopyty, ktoré za posledných 180 dní priniesli konverziu (Search aj Shopping)
    N  nápady Keyword Plannera z webu klienta a z najlepších dopytov (trh okolo toho, čo robíme)
    Do archívu idú slová s priemernou hľadanosťou aspoň `min_volume` a všetky slová z účtu.
    Tvary toho istého slova (plastove okna / plastové okná / plastove okno) vracia Keyword Planner s rovnakou
    hľadanosťou; skript ich zlúči do jedného riadka, inak by sa v témach rátali viackrát. Zlúčia sa len slová
    s rovnakými koreňmi slov A rovnakou mesačnou sériou.
    Navigačné a cudzie výrazy (heureka, alza…) sa z vyhodnotenia vyraďujú zoznamom `ignore` v konfigurácii.

AKO SA POČÍTA TREND
    Google objemy zaokrúhľuje do pásiem, preto sa trend počíta na úrovni TÉM (súčet slov), nie slov. Slová
    do tém zaraďuje zoznam `themes` v konfigurácii (názov + časti slov, prvá zhoda vyhráva). Témy sa priraďujú
    až pri reporte: po ich úprave sa trend aj porovnania prepočítajú z uložených dát podľa nového členenia.
    Staršie reporty ostanú v pôvodnom členení, preto ich meň s rozmyslom. Sezóna sa odpočítava tak, že sa porovnávajú len celé roky
    alebo tie isté mesiace:
      ročná zmena      = posledných 12 mesiacov oproti 12 mesiacom pred nimi
      posledné 3 mes.  = posledné 3 mesiace oproti tým istým 3 mesiacom pred rokom
    Stav: rastie / klesá (obe čísla rovnakým smerom, ročná zmena aspoň ±10 %), obracia sa (posledné 3 mesiace
    sa od ročnej zmeny líšia o 15+ bodov), inak stabilná. Sezónny index mesiaca = jeho priemer za dostupné roky
    oproti priemeru všetkých mesiacov. Téma je sezónna, ak je jej najsilnejší mesiac aspoň 1,5× silnejší než
    najslabší (bežne vrchol okolo 1,3× priemeru a dno okolo 0,7×).
    Trend sa vždy počíta na DNEŠNEJ sade slov s ich celou históriou, takže ho neskresľuje, že sada sa mení.

POUŽITIE
    python3 scripts/keyword_monitor.py snapshot                      # všetci klienti z konfigurácie
    python3 scripts/keyword_monitor.py snapshot --client svetloshop
    python3 scripts/keyword_monitor.py snapshot --if-missing --quiet # len tí, čo tento mesiac snapshot nemajú
    python3 scripts/keyword_monitor.py report --client svetloshop [--out report.md]
    python3 scripts/keyword_monitor.py themes --client svetloshop      # čo ešte nie je zaradené do tém
    python3 scripts/keyword_monitor.py gap --client svetloshop [--days 90] [--top 25] [--out gap.md]
    python3 scripts/keyword_monitor.py gap --client svetloshop --goal-roas 360   # + únosné CPC (cieľ z briefu, v %)
    python3 scripts/keyword_monitor.py gap --client klimaservis --goal-cpa 150     # lead gen: cieľová cena za konverziu
    python3 scripts/keyword_monitor.py link --client svetloshop [--month 2026-12]  # po uložení výkladu: prepojí ho
                                                         # s automatickým reportom mesiaca (oba smery) a doplní
                                                         # ho do prehľadu mesiaca (latest.md, prehlad/), bez API

VÝSTUP
    operations/keyword-monitor/<klient>/snapshots.csv  — slovo × mesiac snapshotu: hľadanosť, konkurencia, ceny
    operations/keyword-monitor/<klient>/volumes.csv    — slovo × kalendárny mesiac: hľadanosť (dopĺňa sa)
    Oba súbory sú verzované, lebo sa nedajú vygenerovať znova.
    clients/<klient>/reports/keyword-monitor/YYYY-MM.md — mesačný report (bez výkladu), vzniká v režime snapshot
                                                         po novom snapshote alebo keď report za mesiac chýba;
                                                         pod nadpisom odkaz na výklad za mesiac, ak už je
                                                         (inak ho doplní režim link po uložení výkladu)
    operations/keyword-monitor/latest.md (+ prehlad/YYYY-MM.md) — prehľad za všetkých klientov: trh, témy v pohybe,
                                                         nové a zmiznuté slová, skoky ceny; pri nových reportoch
                                                         aj notifikácia

NASTAVENIE
    `operations/keyword-monitor-config.json`: pre klienta krajina, jazyk, web, značka a témy. ID účtu sa berie
    z `operations/daily-check-config.json`. Mesačne ho spúšťa launchd cez `operations/launchd/daily-check.sh`
    (voľba --if-missing: prvý beh v mesiaci snapshot urobí, ďalšie dni len overia, že existuje).

OBMEDZENIA
    - Keyword Planner má prísny limit volaní; skript medzi volaniami čaká a pri vyčerpaní limitu skúša znova.
    - Posledný ukončený mesiac má Keyword Planner až okolo polovice nasledujúceho mesiaca.
    - Nápady Keyword Plannera nie sú úplný trh a medzi mesiacmi kolíšu. „Nové“ a „zmiznuté“ slovo je podnet na
      pozretie, nie dôkaz zmeny dopytu.
    - „Nie je v účte“ znamená, že slovo nie je kľúčovým slovom. Voľná alebo frázová zhoda a Shopping ho môžu
      pokrývať aj tak; čím a ako veľmi, ukáže režim `gap`.
    - `gap` vidí len dopyty, ktoré report výrazov ukáže. Slovo označené „nepokryté“ môže účet obsluhovať
      dopytmi pod prahom súkromia Googlu. Korene slov sú hrubé (prvých pár písmen), občas spoja dve rôzne slová.
    - Únosné CPC stojí na ponuke na vrch stránky z Keyword Plannera, nie na skutočnom CPC účtu, a ponuka zo
      snapshotu v sezóne (december) býva skreslená. Cieľ ROAS musí byť na rovnakom základe ako hodnota
      konverzií v Ads (s DPH, ak má účet `value_vat`). Mäkké konverzie (košík…) sa nerátajú.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import json
import subprocess
import sys
import tempfile
import time
import unicodedata
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import keyword_planner as kp   # rovnaký priečinok: volania Keyword Plannera a prevod metrík

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "operations" / "keyword-monitor-config.json"
ACCOUNTS_PATH = ROOT / "operations" / "daily-check-config.json"
DATA_DIR = ROOT / "operations" / "keyword-monitor"

SNAPSHOT_FIELDS = ["snapshot", "keyword", "zdroj", "varianty", "hladanost", "konkurencia", "konkurencia_index",
                   "cena_low", "cena_high", "cena_priemer", "mena", "zapisane"]
DEFAULTS = {"min_volume": 10, "max_ideas": 800, "months": 48, "term_days": 180}
PAUSE_SECONDS = 4               # medzi volaniami Keyword Plannera
QUOTA_WAITS = (30, 60, 120)     # čakanie pri vyčerpanom limite

# Prahy vo vyhodnotení
TREND_THRESHOLD = 0.10          # ročná zmena, od ktorej téma rastie alebo klesá
TURN_THRESHOLD = 0.15           # rozdiel medzi poslednými 3 mesiacmi a ročnou zmenou = obrat
SMALL_THEME = 200               # téma s nižšou mesačnou hľadanosťou: trend je len orientačný
SEASONAL_STRENGTH = 1.5         # najsilnejší mesiac aspoň 1,5× silnejší než najslabší = sezónna téma
PRICE_JUMP_THEME, INDEX_JUMP_THEME = 0.25, 15
PRICE_JUMP_KEYWORD, INDEX_JUMP_KEYWORD = 0.40, 25
KEYWORD_MIN_VOLUME = 500        # slová s nižšou hľadanosťou sa jednotlivo nehlásia (zaokrúhľovanie objemov)
UNTHEMED_TOP = "Nezaradené"
BRAND_THEME = "Značka"
IGNORED_THEME = "Vyradené výrazy (ignore)"

# Režim gap
SEARCH_NETWORKS = {"SEARCH", "SEARCH_PARTNERS"}
CHANNELS = {"SEARCH": "Search", "SHOPPING": "Shopping", "PERFORMANCE_MAX": "PMax"}
COVERAGE = [("exact", "Presné slovo"), ("keyword", "Len frázové alebo voľné slovo"),
            ("search", "Len dopyt v Search"), ("shopping", "Len Shopping alebo PMax"),
            ("trace", "Stopové zobrazenia"), ("broader", "Širšie slovo, bez zobrazení"), ("none", "Nepokryté")]
MIN_SERVED_SHARE = 0.10         # dopyt ráta ako pokrytie až od zobrazení vo výške 10 % hľadanosti slova
MONTH_DAYS = 30.4
# Únosné CPC v gape: pod týmto počtom konverzií za okno je interval miery konverzie taký široký, že zaradenie slov
# je šum. Rovnaký prah ako pre tCPA (operations/playbooks/bidding-strategy-selector-skill.md, „30 (tCPA)“).
AFFORDABLE_MIN_CONV = 30
AFFORDABLE_THEME_SKIP = {BRAND_THEME, IGNORED_THEME, UNTHEMED_TOP}   # témy bez vlastnej miery konverzie

MONTH_NAMES = ["január", "február", "marec", "apríl", "máj", "jún", "júl", "august", "september", "október",
               "november", "december"]
STOPWORDS = {"a", "aj", "na", "pre", "do", "s", "so", "v", "vo", "z", "zo", "k", "ku", "pod", "od", "o", "po", "pri",
             "za", "the", "und", "es", "az", "pro", "ve", "ze", "se"}


# ---------- text ----------

def fold(text: str) -> str:
    """Malé písmená bez diakritiky a nadbytočných medzier."""
    text = unicodedata.normalize("NFKD", text.lower())
    return " ".join("".join(ch for ch in text if not unicodedata.combining(ch)).split())


def load_roots() -> tuple[str, ...]:
    """Vlastné korene z `defaults.roots` v konfigurácii, najdlhší prvý."""
    try:
        roots = json.loads(CONFIG_PATH.read_text(encoding="utf-8")).get("defaults", {}).get("roots", [])
    except (OSError, ValueError):
        roots = []
    return tuple(sorted({fold(r) for r in roots if r.strip()}, key=len, reverse=True))


ROOTS = load_roots()


def stem(token: str) -> str:
    """Hrubý koreň slova pre porovnávanie tvarov (reflektor/reflektory, brána/brány). Nie je to lingvistický stemmer.

    Skrátenie na pár znakov spája aj slová, ktoré tvarmi jedného slova nie sú. Dve poistky:
    token s číslicou je označenie modelu a neskracuje sa (p51, p51s a p510 sú tri rôzne veci); slovo, ktoré
    začína niektorým z `defaults.roots` v konfigurácii, dostane ten koreň (thinkpad a thinkbook, nejlepší
    a nejlevnější). Keď v reporte uvidíš spojené dve rôzne slová, pridaj ich rozlišujúce začiatky do `roots`."""
    if any(ch.isdigit() for ch in token):
        return token
    for root in ROOTS:
        if token.startswith(root):
            return root
    n = len(token)
    if n <= 3:
        return token
    return token[:3] if n == 4 else token[:4] if n <= 6 else token[:5]


def signature(text: str) -> frozenset:
    """Sada koreňov slov bez predložiek: rovnaká pre „vnútorné reflektory“ aj „reflektory vnútorné“."""
    return frozenset(stem(t) for t in fold(text).split() if t not in STOPWORDS)


def ignored(keyword: str, conf: dict) -> bool:
    """Slovo, ktoré do vyhodnotenia nepatrí (navigačné výrazy, cudzie značky) podľa `ignore` v konfigurácii."""
    text = fold(keyword)
    return any(fold(x) in text for x in conf.get("ignore", []))


def theme_of(keyword: str, conf: dict) -> str:
    """Téma slova podľa konfigurácie: značka, potom prvá téma, ktorej časť slova sa v ňom nachádza."""
    text = fold(keyword)
    if any(fold(b) in text for b in conf.get("brand", [])):
        return BRAND_THEME
    for theme in conf.get("themes", []):
        if any(fold(x) in text for x in theme.get("not", [])):
            continue
        if theme.get("all") and not all(fold(x) in text for x in theme["all"]):
            continue
        if not theme.get("any") or any(fold(x) in text for x in theme["any"]):
            return theme["name"]
    return UNTHEMED_TOP


# ---------- konfigurácia a súbory ----------

def load_setup() -> tuple[dict, dict, dict]:
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    accounts = {a["client"]: a for a in json.loads(ACCOUNTS_PATH.read_text(encoding="utf-8"))["accounts"]}
    return {**DEFAULTS, **config.get("defaults", {})}, config["clients"], accounts


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def read_volumes(path: Path) -> dict[str, dict[str, float]]:
    """slovo → {YYYY-MM: hľadanosť}"""
    out = {}
    for row in read_csv(path):
        out[row["keyword"]] = {k: float(v) for k, v in row.items() if k != "keyword" and v != ""}
    return out


def write_volumes(path: Path, volumes: dict[str, dict[str, float]]) -> None:
    months = sorted({m for series in volumes.values() for m in series})
    rows = [{"keyword": kw, **{m: f"{v:g}" for m, v in series.items()}} for kw, series in sorted(volumes.items())]
    write_csv(path, ["keyword"] + months, rows)


# ---------- účet ----------

def account_keywords(ga, customer_id: str, prefix: str | None) -> list[str]:
    query = """
        SELECT ad_group_criterion.keyword.text, campaign.name
        FROM ad_group_criterion
        WHERE ad_group_criterion.type = 'KEYWORD' AND ad_group_criterion.negative = FALSE
          AND ad_group_criterion.status = 'ENABLED' AND ad_group.status = 'ENABLED'
          AND campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'
    """
    return sorted({row.ad_group_criterion.keyword.text.lower() for row in ga.search(customer_id=customer_id, query=query)
                   if not prefix or row.campaign.name.startswith(prefix)})


def converting_terms(ga, customer_id: str, prefix: str | None, days: int) -> dict[str, float]:
    start, end = date.today() - timedelta(days=days), date.today() - timedelta(days=1)
    query = f"""
        SELECT search_term_view.search_term, campaign.name, metrics.conversions
        FROM search_term_view
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}' AND metrics.conversions > 0
    """
    terms: dict[str, float] = defaultdict(float)
    for row in ga.search(customer_id=customer_id, query=query):
        if not prefix or row.campaign.name.startswith(prefix):
            terms[row.search_term_view.search_term.lower()] += row.metrics.conversions
    return terms


# ---------- Keyword Planner ----------

def planner_call(fn):
    """Volanie Keyword Plannera s pauzou a s čakaním pri vyčerpanom limite (hlási ho dvoma rôznymi výnimkami)."""
    for wait in (*QUOTA_WAITS, None):
        try:
            result = fn()
            time.sleep(PAUSE_SECONDS)
            return result
        except Exception as exc:
            text = str(exc)
            if wait is None or not any(s in text for s in ("RESOURCE_EXHAUSTED", "Resource has been exhausted", "429")):
                raise
            print(f"  limit Keyword Plannera, čakám {wait} s…", file=sys.stderr)
            time.sleep(wait)


def planner_args(conf: dict, settings: dict, customer_id: str, **extra) -> SimpleNamespace:
    base = {"seed": None, "url": None, "site": None, "keywords": None, "file": None, "network": "search",
            "months": settings["months"], "limit": settings["max_ideas"], "customer_id": customer_id}
    return SimpleNamespace(**{**base, **extra})


def own_sources(row: dict, terms, in_account: set[str]) -> str:
    """Zdroje riadku s presnými metrikami: „D“ = dopyt s konverziou, „U“ = kľúčové slovo v účte.

    Keyword Planner spája blízke tvary do jedného riadku a ostatné vráti len v `close_variants`. Zdroj preto
    patrí riadku aj vtedy, keď je slovo účtu alebo dopyt iba medzi variantmi, nie v jeho hlavnom texte."""
    forms = {row["keyword"].lower()} | {v.strip().lower() for v in (row.get("close_variants") or "").split(";")
                                        if v.strip()}
    return ("D" if forms & set(terms) else "") + ("U" if forms & in_account else "")


def collect(client_key: str, conf: dict, settings: dict, account: dict) -> tuple[list[dict], dict]:
    """Stiahne sadu slov klienta s metrikami. Vráti (riadky podľa slova, počty podľa zdroja)."""
    login = account.get("login_customer_id", kp.MCC)
    customer_id = account["customer_id"]
    client = kp.get_client(login)
    ga = client.get_service("GoogleAdsService")
    currency = kp.currency_of(client, customer_id)
    geo_ids, lang_id = kp.parse_geo(conf["geo"]), kp.parse_lang(conf["lang"])

    in_account = account_keywords(ga, customer_id, account.get("campaign_prefix"))
    terms = converting_terms(ga, customer_id, account.get("campaign_prefix"), settings["term_days"])

    rows: dict[str, dict] = {}

    def add(row: dict, source: str) -> None:
        key = row["keyword"].lower()
        if key not in rows:
            rows[key] = dict(row, keyword=key, sources=set())
        rows[key]["sources"].add(source)

    # 1) trh: nápady z webu klienta a z najlepších dopytov (alebo zo slov účtu, ak dopyty s konverziou nie sú)
    if conf.get("site"):
        for row in planner_call(lambda: kp.cmd_ideas(client, planner_args(conf, settings, customer_id, site=conf["site"]),
                                                     geo_ids, lang_id, currency)):
            add(row, "N")
    seeds = conf.get("seeds") or [t for t, _ in sorted(terms.items(), key=lambda x: -x[1])] or in_account
    seeds = kp.valid_keywords(seeds)[:kp.MAX_SEEDS]
    if seeds:
        for row in planner_call(lambda: kp.cmd_ideas(client, planner_args(conf, settings, customer_id, seed=",".join(
                s.replace(",", " ") for s in seeds)), geo_ids, lang_id, currency)):
            add(row, "N")

    # 2) slová z účtu a dopyty s konverziou: presné metriky
    own = kp.valid_keywords(in_account + list(terms))
    own_keywords = set(in_account)
    if own:
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
            fh.write("\n".join(own))
        for row in planner_call(lambda: kp.cmd_metrics(client, planner_args(conf, settings, customer_id, file=fh.name),
                                                       geo_ids, lang_id, currency)):
            for source in own_sources(row, terms, own_keywords):
                add(row, source)
        Path(fh.name).unlink(missing_ok=True)

    # Tvary toho istého slova: rovnaké korene slov a rovnaká mesačná séria → jeden riadok, zdroje sa spoja.
    merged: dict[tuple, dict] = {}
    for r in rows.values():
        series = tuple(sorted((k, v) for k, v in r.items() if len(k) == 7 and k[4] == "-" and k[:4].isdigit()))
        key = (signature(r["keyword"]), r.get("avg_monthly_searches") or 0, series)
        if key not in merged:
            merged[key] = dict(r, variants=1)
            continue
        m = merged[key]
        m["sources"] |= r["sources"]
        m["variants"] += 1
        # čitateľnejší zástupca: tvar s diakritikou
        if fold(m["keyword"]) == m["keyword"] and fold(r["keyword"]) != r["keyword"]:
            m["keyword"] = r["keyword"]
    kept = [r for r in merged.values()
            if (r.get("avg_monthly_searches") or 0) >= settings["min_volume"] or "U" in r["sources"]]
    counts = {"U": sum("U" in r["sources"] for r in kept), "D": sum("D" in r["sources"] for r in kept),
              "N": sum("N" in r["sources"] for r in kept), "spolu": len(kept), "mena": currency}
    return kept, counts


def snapshot_client(client_key: str, conf: dict, settings: dict, account: dict, label: str) -> dict:
    rows, counts = collect(client_key, conf, settings, account)
    folder = DATA_DIR / client_key
    today = date.today().isoformat()

    snapshots = [r for r in read_csv(folder / "snapshots.csv") if r["snapshot"] != label]   # opakovaný beh mesiac prepíše
    for r in sorted(rows, key=lambda r: (-(r.get("avg_monthly_searches") or 0), r["keyword"])):
        snapshots.append({
            "snapshot": label, "keyword": r["keyword"], "zdroj": "".join(s for s in "UDN" if s in r["sources"]),
            "varianty": r["variants"],
            "hladanost": r.get("avg_monthly_searches") or 0, "konkurencia": r.get("competition", ""),
            "konkurencia_index": r.get("competition_index", ""), "cena_low": r.get("top_bid_low", ""),
            "cena_high": r.get("top_bid_high", ""), "cena_priemer": r.get("avg_cpc", ""),
            "mena": counts["mena"], "zapisane": today})
    write_csv(folder / "snapshots.csv", SNAPSHOT_FIELDS, snapshots)

    volumes = read_volumes(folder / "volumes.csv")
    for r in rows:
        series = {k: float(v) for k, v in r.items() if len(k) == 7 and k[4] == "-" and k[:4].isdigit()}
        if series:
            volumes.setdefault(r["keyword"], {}).update(series)   # novší ťah prepíše staršie hodnoty mesiaca
    write_volumes(folder / "volumes.csv", volumes)
    return counts


# ---------- vyhodnotenie ----------

def total_series(keywords: list[str], volumes: dict, months: list[str]) -> list[float]:
    return [sum(volumes.get(kw, {}).get(m, 0.0) for kw in keywords) for m in months]


def trend(series: list[float]) -> dict:
    """Ročná zmena a zmena posledných 3 mesiacov oproti rovnakým mesiacom pred rokom. Obe sú bez vplyvu sezóny."""
    n = len(series)
    out = {"vol12": sum(series[-12:]) / min(n, 12) if n else 0.0, "t12": None, "t3": None}
    if n >= 24 and sum(series[-24:-12]) > 0:
        out["t12"] = sum(series[-12:]) / sum(series[-24:-12]) - 1
    if n >= 15 and sum(series[-15:-12]) > 0:
        out["t3"] = sum(series[-3:]) / sum(series[-15:-12]) - 1
    return out


def state(t: dict) -> str:
    t12, t3 = t["t12"], t["t3"]
    if t12 is None:
        return "krátka história"
    if t3 is not None and t3 - t12 >= TURN_THRESHOLD and t3 > 0 and t12 < TREND_THRESHOLD:
        return "obracia sa nahor"
    if t3 is not None and t3 - t12 <= -TURN_THRESHOLD and t3 < 0 and t12 > -TREND_THRESHOLD:
        return "obracia sa nadol"
    if t12 >= TREND_THRESHOLD and (t3 is None or t3 >= 0):
        return "rastie"
    if t12 <= -TREND_THRESHOLD and (t3 is None or t3 <= 0):
        return "klesá"
    return "stabilná"


def seasonality(months: list[str], series: list[float]) -> dict | None:
    """Sezónny index kalendárnych mesiacov z posledných až 36 mesiacov. None pri sérii kratšej než 24 mesiacov."""
    if len(series) < 24:
        return None
    months, series = months[-36:], series[-36:]
    overall = sum(series) / len(series)
    if overall <= 0:
        return None
    by_month: dict[int, list[float]] = defaultdict(list)
    for m, v in zip(months, series):
        by_month[int(m[5:])].append(v)
    index = {m: (sum(v) / len(v)) / overall for m, v in by_month.items()}
    peak = max(index, key=index.get)
    low = min(index, key=index.get)
    return {"index": index, "peak": peak, "low": low,
            "strength": index[peak] / index[low] if index[low] > 0 else float("inf")}


def weighted(rows: list[dict], field: str) -> float | None:
    """Priemer poľa vážený hľadanosťou; len slová, ktoré pole majú."""
    pairs = [(float(r[field]), float(r["hladanost"] or 0)) for r in rows if r.get(field) not in ("", None)]
    weight = sum(w for _, w in pairs)
    return sum(v * w for v, w in pairs) / weight if weight else None


def sk_num(x: float | None, decimals: int = 0) -> str:
    if x is None:
        return "—"
    return f"{x:,.{decimals}f}".replace(",", " ").replace(".", ",")


def sk_pct(x: float | None) -> str:
    if x is None:
        return "—"
    if round(x * 100) == 0:
        return "0 %"
    return f"{x * 100:+.0f} %".replace("-", "−")


def report(client_key: str, conf: dict, account: dict, signals: dict | None = None) -> str:
    """Report klienta. So `signals` doplní do slovníka aj hlavné čísla pre prehľad za všetkých klientov."""
    folder = DATA_DIR / client_key
    snapshots = read_csv(folder / "snapshots.csv")
    if not snapshots:
        return f"Klient {client_key} ešte nemá žiadny snapshot. Spusti: keyword_monitor.py snapshot --client {client_key}"
    volumes = read_volumes(folder / "volumes.csv")
    labels = sorted({r["snapshot"] for r in snapshots})
    current = [r for r in snapshots if r["snapshot"] == labels[-1] and not ignored(r["keyword"], conf)]
    previous = ([r for r in snapshots if r["snapshot"] == labels[-2] and not ignored(r["keyword"], conf)]
                if len(labels) > 1 else [])
    by_kw = {r["keyword"]: r for r in current}
    months = sorted({m for kw in by_kw for m in volumes.get(kw, {})})
    currency = current[0]["mena"]

    themes: dict[str, list[dict]] = defaultdict(list)
    for r in current:
        themes[theme_of(r["keyword"], conf)].append(r)
    account_signatures = {signature(r["keyword"]) for r in current if "U" in r["zdroj"]}
    account_folded = {fold(r["keyword"]) for r in current if "U" in r["zdroj"]}

    def covered(keyword: str) -> bool:
        return fold(keyword) in account_folded or signature(keyword) in account_signatures

    out = [f"# {account['name']} — monitor kľúčových slov, snapshot {labels[-1]}", ""]
    total_volume = sum(float(r["hladanost"] or 0) for r in current)
    unthemed = sum(float(r["hladanost"] or 0) for r in themes.get(UNTHEMED_TOP, []))
    out.append(f"Slov v sade: {len(current)} (v účte {sum('U' in r['zdroj'] for r in current)}, dopyty s konverziou "
               f"{sum('D' in r['zdroj'] for r in current)}, nápady Keyword Plannera {sum('N' in r['zdroj'] for r in current)}) · "
               f"krajina {conf['geo']}, jazyk {conf['lang']} · hľadanosť do {months[-1] if months else '—'} · mena {currency}")
    out.append("Trend je počítaný po témach a bez vplyvu sezóny (celé roky alebo tie isté mesiace). Google objemy "
               "zaokrúhľuje, pri malých témach je trend len orientačný.")
    if not conf.get("themes"):
        out.append(f"\n**Témy nie sú nastavené.** Všetky slová sú v skupine „{UNTHEMED_TOP}“. Podklad na ich nastavenie: "
                   f"`python3 scripts/keyword_monitor.py themes --client {client_key}`.")
    elif total_volume and unthemed / total_volume > 0.15:
        out.append(f"\n**Pozor:** {unthemed / total_volume * 100:.0f} % hľadanosti nie je zaradených do žiadnej témy. "
                   f"Doplň témy: `python3 scripts/keyword_monitor.py themes --client {client_key}`.")

    # 1. témy
    rows = []
    for name, items in themes.items():
        keywords = [r["keyword"] for r in items]
        series = total_series(keywords, volumes, months)
        t = trend(series)
        volume = sum(float(r["hladanost"] or 0) for r in items)
        cover = sum(float(r["hladanost"] or 0) for r in items if covered(r["keyword"]))
        rows.append({"name": name, "items": items, "series": series, "t": t, "state": state(t), "volume": volume,
                     "season": seasonality(months, series), "low": weighted(items, "cena_low"),
                     "high": weighted(items, "cena_high"), "index": weighted(items, "konkurencia_index"),
                     "coverage": cover / volume if volume else None})
    rows.sort(key=lambda r: -r["volume"])

    out += ["", "## 1. Témy: hľadanosť, trend a sezóna", "",
            "| Téma | Hľadanosť/mes. | Slov | Ročná zmena | Posl. 3 mes. medziročne | Stav | Sezóna (oproti priemeru) | "
            f"Cena za klik hore ({currency}) | Konkurencia | V účte |", "|---|---:|---:|---:|---:|---|---|---|---:|---:|"]
    for r in rows:
        season = "—"
        if r["season"] and r["season"]["strength"] >= SEASONAL_STRENGTH:
            sea = r["season"]
            season = (f"{MONTH_NAMES[sea['peak'] - 1]} {sk_num(sea['index'][sea['peak']], 1)}×, dno "
                      f"{MONTH_NAMES[sea['low'] - 1]} {sk_num(sea['index'][sea['low']], 1)}×")
        elif r["season"]:
            season = "bez výraznej sezóny"
        price = "—" if r["high"] is None else f"{sk_num(r['low'], 2)}–{sk_num(r['high'], 2)}"
        small = " (malý objem)" if r["volume"] < SMALL_THEME else ""
        coverage = "—" if r["coverage"] is None else f"{r['coverage'] * 100:.0f} %"
        out.append(f"| {r['name']} | {sk_num(r['volume'])} | {len(r['items'])} | {sk_pct(r['t']['t12'])} | "
                   f"{sk_pct(r['t']['t3'])} | {r['state']}{small} | {season} | {price} | {sk_num(r['index'])} | "
                   f"{coverage} |")
    market = [r["keyword"] for r in current if theme_of(r["keyword"], conf) != BRAND_THEME]
    market_trend = trend(total_series(market, volumes, months))
    out.append(f"| **Trh spolu bez značky** | {sk_num(sum(float(by_kw[k]['hladanost'] or 0) for k in market))} | "
               f"{len(market)} | {sk_pct(market_trend['t12'])} | {sk_pct(market_trend['t3'])} | {state(market_trend)} | | | | |")
    out.append("\n„V účte“ = podiel hľadanosti témy, ktorý pripadá na slová zhodné s kľúčovým slovom v účte "
               "(aj v inom poradí či tvare). Voľná a frázová zhoda či Shopping môžu pokrývať viac. Ak klesá alebo "
               "rastie väčšina tém naraz, hýbe sa trh, nie účet.")

    # 2. slová s najväčším pohybom
    movers = []
    for r in current:
        if float(r["hladanost"] or 0) < KEYWORD_MIN_VOLUME:
            continue
        t = trend(total_series([r["keyword"]], volumes, months))
        if t["t12"] is not None and t["t3"] is not None:
            movers.append((r, t))
    up = sorted([m for m in movers if m[1]["t12"] >= TREND_THRESHOLD and m[1]["t3"] > 0], key=lambda m: -m[1]["t12"])[:8]
    down = sorted([m for m in movers if m[1]["t12"] <= -TREND_THRESHOLD and m[1]["t3"] < 0], key=lambda m: m[1]["t12"])[:8]
    out += ["", f"## 2. Slová s najväčším pohybom (hľadanosť aspoň {KEYWORD_MIN_VOLUME}/mes.)", ""]
    for title, group in (("Rastú", up), ("Klesajú", down)):
        if group:
            out.append(f"**{title}:** " + "; ".join(
                f"{r['keyword']} ({sk_num(float(r['hladanost']))}/mes., {sk_pct(t['t12'])} ročne, posl. 3 mes. {sk_pct(t['t3'])})"
                for r, t in group) + ".")
        else:
            out.append(f"**{title}:** žiadne slovo nad prahom.")

    # 3. sezóna v najbližších mesiacoch
    this_month = date.today().month
    ahead = [(this_month + k - 1) % 12 + 1 for k in range(0, 3)]
    out += ["", "## 3. Sezóna v najbližších troch mesiacoch", ""]
    lines = []
    for r in rows:
        s = r["season"]
        if not s or s["strength"] < SEASONAL_STRENGTH or r["name"] == UNTHEMED_TOP:
            continue
        outlook = ", ".join(f"{MONTH_NAMES[m - 1]} {sk_num(s['index'].get(m, 0), 1)}×" for m in ahead)
        lines.append(f"- **{r['name']}:** {outlook} (vrchol {MONTH_NAMES[s['peak'] - 1]}, dno {MONTH_NAMES[s['low'] - 1]}).")
    out += lines or ["Žiadna téma nemá výraznú sezónu, alebo je história kratšia než 24 mesiacov."]

    # 4. zmeny oproti minulému snapshotu
    out += ["", "## 4. Zmeny oproti minulému snapshotu", ""]
    new, gone, jumps = [], [], []
    if not previous:
        out.append(f"Toto je prvý snapshot ({labels[-1]}). Nové a zmiznuté slová a skoky ceny či konkurencie sa "
                   "ukážu od ďalšieho mesiaca.")
    else:
        prev = {r["keyword"]: r for r in previous}
        new = sorted([r for r in current if r["keyword"] not in prev], key=lambda r: -float(r["hladanost"] or 0))
        gone = sorted([r for r in previous if r["keyword"] not in by_kw], key=lambda r: -float(r["hladanost"] or 0))
        out.append(f"Porovnanie {labels[-2]} → {labels[-1]}.")
        for title, group in (("Nové v sade", new), ("Zmizli zo sady", gone)):
            listed = "; ".join(f"{r['keyword']} ({sk_num(float(r['hladanost'] or 0))}/mes.)" for r in group[:12])
            out.append(f"\n**{title} ({len(group)}):** {listed or 'nič'}" + (" …" if len(group) > 12 else "") + ".")
        for r in rows:
            both = [(x, prev[x["keyword"]]) for x in r["items"] if x["keyword"] in prev]
            now_high, old_high = weighted([a for a, _ in both], "cena_high"), weighted([b for _, b in both], "cena_high")
            now_idx, old_idx = weighted([a for a, _ in both], "konkurencia_index"), weighted([b for _, b in both], "konkurencia_index")
            price = (now_high - old_high) / old_high if now_high is not None and old_high else None
            index = now_idx - old_idx if now_idx is not None and old_idx is not None else None
            if (price is not None and abs(price) >= PRICE_JUMP_THEME) or (index is not None and abs(index) >= INDEX_JUMP_THEME):
                jumps.append(f"- **{r['name']}:** cena za klik hore {sk_num(old_high, 2)} → {sk_num(now_high, 2)} "
                             f"({sk_pct(price)}), konkurencia {sk_num(old_idx)} → {sk_num(now_idx)}.")
        for r in current:
            p = prev.get(r["keyword"])
            if not p or float(r["hladanost"] or 0) < KEYWORD_MIN_VOLUME:
                continue
            try:
                price = (float(r["cena_high"]) - float(p["cena_high"])) / float(p["cena_high"])
                index = float(r["konkurencia_index"]) - float(p["konkurencia_index"])
            except (ValueError, ZeroDivisionError):
                continue
            if abs(price) >= PRICE_JUMP_KEYWORD or abs(index) >= INDEX_JUMP_KEYWORD:
                jumps.append(f"- {r['keyword']} ({sk_num(float(r['hladanost']))}/mes.): cena za klik hore "
                             f"{sk_num(float(p['cena_high']), 2)} → {sk_num(float(r['cena_high']), 2)} ({sk_pct(price)}), "
                             f"konkurencia {p['konkurencia_index']} → {r['konkurencia_index']}.")
        out += ["", "**Skoky ceny za klik a konkurencie:**"] + (jumps or ["Žiadny nad prahom."])

    # 5. hľadané, ale nie v účte
    missing = sorted([r for r in current if not covered(r["keyword"]) and theme_of(r["keyword"], conf) != BRAND_THEME],
                     key=lambda r: -float(r["hladanost"] or 0))[:20]
    out += ["", "## 5. Hľadané, ale nie v účte ako kľúčové slovo (20 najhľadanejších)", "",
            "| Slovo | Téma | Hľadanosť/mes. | Konkurencia | Cena za klik hore | Zdroj |", "|---|---|---:|---:|---|---|"]
    source_text = {"D": "dopyt s konverziou", "N": "nápad Keyword Plannera"}
    for r in missing:
        price = "—" if r["cena_high"] == "" else f"{sk_num(float(r['cena_low'] or 0), 2)}–{sk_num(float(r['cena_high']), 2)}"
        sources = ", ".join(source_text[s] for s in r["zdroj"] if s in source_text)
        out.append(f"| {r['keyword']} | {theme_of(r['keyword'], conf)} | {sk_num(float(r['hladanost'] or 0))} | "
                   f"{r['konkurencia_index'] or '—'} | {price} | {sources} |")
    out.append("\nZoznam je podnet, nie návrh: obsahuje aj slová mimo ponuky klienta a konkurenčné značky. "
               "Čo z neho patrí do kampaní, rozhodni podľa briefu. Či slovo pokrýva frázová alebo voľná zhoda, "
               f"dopyt v Search alebo Shopping, ukáže `python3 scripts/keyword_monitor.py gap --client {client_key}`.")
    written = max((r.get("zapisane") or "" for r in current), default="")
    out.append(f"„V účte“ je stav ku dňu snapshotu ({written or 'dátum neznámy'}): slová a kampane pridané či zapnuté "
               "neskôr sa tu ukazujú ako chýbajúce až do ďalšieho snapshotu. Dnešný stav účtu číta `gap`.")
    if signals is not None:
        signals.update({
            "label": labels[-1], "previous": labels[-2] if previous else None, "market": market_trend,
            "market_state": state(market_trend), "themes_set": bool(conf.get("themes")),
            "unthemed": unthemed / total_volume if total_volume else None,
            "moving": [(r["name"], r["state"], r["t"]["t12"], r["t"]["t3"]) for r in rows
                       if r["name"] not in (UNTHEMED_TOP, BRAND_THEME) and r["volume"] >= SMALL_THEME
                       and r["state"] in ("rastie", "klesá", "obracia sa nahor", "obracia sa nadol")],
            "new": len(new) if previous else None, "gone": len(gone) if previous else None,
            "jumps": len(jumps) if previous else None,
        })
    return "\n".join(out)


# ---------- gap: trh oproti účtu ----------

def keyword_matches(ga, customer_id: str, prefix: str | None) -> dict[frozenset, set]:
    """Aktívne kľúčové slová Search kampaní: sada koreňov slov -> typy zhody, v ktorých slovo existuje."""
    query = """
        SELECT ad_group_criterion.keyword.text, ad_group_criterion.keyword.match_type, campaign.name
        FROM ad_group_criterion
        WHERE ad_group_criterion.type = 'KEYWORD' AND ad_group_criterion.negative = FALSE
          AND ad_group_criterion.status = 'ENABLED' AND ad_group.status = 'ENABLED'
          AND campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'
          AND campaign.advertising_channel_type = 'SEARCH'
    """
    matches: dict[frozenset, set] = defaultdict(set)
    for row in ga.search(customer_id=customer_id, query=query):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        sig = signature(row.ad_group_criterion.keyword.text)
        if sig:
            matches[sig].add(row.ad_group_criterion.keyword.match_type.name)
    return matches


def served_terms(ga, customer_id: str, prefix: str | None, start: str, end: str) -> tuple[list[dict], dict]:
    """Viditeľné dopyty Search, Shopping a PMax kampaní v sieťach vyhľadávania za okno, aj tie bez kliknutia.
    Vracia (dopyty, úplné náklady kanálov vo vyhľadávaní) — z rozdielu vidno, koľko report skrýva."""
    query = f"""
        SELECT campaign_search_term_view.search_term, campaign.name, campaign.advertising_channel_type,
               segments.ad_network_type, metrics.impressions, metrics.clicks, metrics.cost_micros,
               metrics.conversions, metrics.conversions_value
        FROM campaign_search_term_view
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type IN ('SEARCH', 'SHOPPING', 'PERFORMANCE_MAX')
    """
    terms = []
    for row in ga.search(customer_id=customer_id, query=query):
        if (prefix and not row.campaign.name.startswith(prefix)) \
                or row.segments.ad_network_type.name not in SEARCH_NETWORKS:
            continue
        terms.append({"term": row.campaign_search_term_view.search_term,
                      "channel": row.campaign.advertising_channel_type.name,
                      "impressions": row.metrics.impressions, "clicks": row.metrics.clicks,
                      "cost": row.metrics.cost_micros / 1e6, "conv": row.metrics.conversions,
                      "value": row.metrics.conversions_value})
    totals_query = f"""
        SELECT campaign.name, campaign.advertising_channel_type, segments.ad_network_type, metrics.cost_micros
        FROM campaign
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type IN ('SEARCH', 'SHOPPING', 'PERFORMANCE_MAX')
          AND metrics.impressions > 0
    """
    full: dict[str, float] = defaultdict(float)
    for row in ga.search(customer_id=customer_id, query=totals_query):
        if (prefix and not row.campaign.name.startswith(prefix)) \
                or row.segments.ad_network_type.name not in SEARCH_NETWORKS:
            continue
        full[row.campaign.advertising_channel_type.name] += row.metrics.cost_micros / 1e6
    return terms, full


def blocking_negatives(ga, customer_id: str, keywords: list[str]) -> dict[str, str]:
    """Slová z trhu, ktoré by ako kľúčové slovo blokovalo negatívum zo zoznamu účtu alebo zo zdieľaného
    zoznamu. Negatíva jednej kampane či skupiny sa nerátajú: slovo môže ísť do inej kampane."""
    import negative_conflicts as nc
    negatives, _ = nc.fetch_negatives(ga, customer_id)
    wide = [dict(n, level="ACCOUNT") for n in negatives if n["level"] in ("ACCOUNT", "LIST")]
    candidates = []
    for keyword in keywords:
        tokens = nc.tokenize(keyword)
        candidates.append({"campaign_id": 0, "ad_group_id": 0, "text": keyword, "match": "EXACT",
                           "tokens": tokens, "ftokens": nc.fold(tokens)})
    blocked = {}
    for hit in nc.find_conflicts(candidates, wide):
        real = [n for n in hit["negatives"] if n["type"] != "DIAKRITIKA"]
        if real:
            blocked[hit["keyword"]["text"]] = f"„{real[0]['text']}“ [{real[0]['match']}] · {real[0]['source']}"
    return blocked


# ---------- gap: únosné CPC ----------
#
# Únosné CPC = najvyššia cena za klik, pri ktorej Search bez brandu ešte plní cieľ z briefu. Nový vzorec nie je:
#   e-shop   hodnota konverzií na klik ÷ cieľový ROAS  (= miera konverzie × hodnota objednávky ÷ ROAS,
#            to isté ako CR × AOV / ROAS v scripts/landing_page_priority.py)
#   lead gen max. cena za konverziu × miera konverzie  (hraničné CPC, bidding-strategy-selector-skill.md)
# Neistota je v miere konverzie (90 % Wilsonov interval ako v scripts/search_forecast.py); hodnota objednávky a cieľ
# sú pevné. Cieľ sa nikdy neodhaduje z dát: bez --goal-roas / --goal-cpa sa únosné CPC nepočíta.

def affordable_target(has_value: bool, goal_roas: float | None, goal_cpa: float | None) -> tuple[dict | None, str]:
    """Cieľ pre únosné CPC z prepínačov. Vracia (cieľ, None) alebo (None, jedna veta, prečo sa nepočíta).
    E-shop (has_value) berie --goal-roas v percentách, lead gen --goal-cpa; opačný cieľ sa nepoužije, ako
    v budget_advisor.py."""
    if goal_roas is None and goal_cpa is None:
        return None, ("Únosné CPC sa nepočíta: vyžaduje cieľ z briefu (`--goal-roas P` v % pre e-shop, "
                      "`--goal-cpa C` pre lead gen); skript ho z dát neodhaduje.")
    if has_value and goal_roas:
        return {"kind": "roas", "value": goal_roas / 100, "label": f"ROAS {sk_num(goal_roas)} %"}, ""
    if not has_value and goal_cpa:
        return {"kind": "cpa", "value": goal_cpa, "label": f"cena za konverziu {sk_num(goal_cpa, 2)}"}, ""
    if has_value:
        return None, ("Únosné CPC sa nepočíta: účet sa hodnotí cez hodnotu konverzií (e-shop), zadaj cieľ "
                      "`--goal-roas` z briefu, alebo oprav `metric` účtu v daily-check-config.json.")
    return None, ("Únosné CPC sa nepočíta: účet sa hodnotí cez počet konverzií (lead gen), zadaj cieľ `--goal-cpa` "
                  "z briefu, alebo oprav `metric` účtu v daily-check-config.json.")


def affordable_cpc(clicks: float, conv: float, value: float, target: dict) -> dict | None:
    """Únosné CPC s 90 % intervalom z miery konverzie. None, keď niet klikov alebo konverzií.
    CPC je lineárne v miere konverzie (CPC = miera × K), takže interval miery sa prenesie priamo:
    K = hodnota objednávky ÷ ROAS pri e-shope, K = cieľová cena za konverziu pri lead gene."""
    from search_forecast import wilson          # rovnaký priečinok, 90 % Wilsonov interval miery konverzie
    if not clicks or conv <= 0:
        return None
    rate = conv / clicks
    low, high = wilson(conv, clicks)
    factor = (value / conv) / target["value"] if target["kind"] == "roas" else target["value"]
    return {"cpc": rate * factor, "low": low * factor, "high": high * factor, "rate": rate,
            "clicks": clicks, "conv": conv, "value_per_click": value / clicks,
            "enough": conv >= AFFORDABLE_MIN_CONV}


def affordability(cena_low, cena_high, limit: dict) -> str:
    """Zaradenie slova podľa ponuky na vrch stránky z Keyword Plannera (snapshot) oproti únosnému CPC.
    Rozhoduje celý 90 % interval: únosné = aj vysoká ponuka je pod spodnou hranicou intervalu; na hrane = nízka
    ponuka je pod intervalom a vysoká nad ním; pridrahé = aj nízka ponuka je nad hornou hranicou; inak neisté
    (interval pretína niektorú z cien). Bez ceny v snapshote „—“."""
    if cena_high in ("", None):
        return "—"
    low, high = float(cena_low or 0), float(cena_high)
    if high <= limit["low"]:
        return "únosné"
    if low > limit["high"]:
        return "pridrahé"
    if low <= limit["low"] and high > limit["high"]:
        return "na hrane"
    return "neisté"


def search_nonbrand(ga, customer_id: str, prefix: str | None, brand: list[str], start: str, end: str) -> dict:
    """Kliky, náklady, konverzie a hodnota Search kampaní bez brandu za okno (is_brand_campaign
    z landing_page_priority.py), bez mäkkých konverzií (košík, zobrazenie stránky…: SOFT_CATEGORIES
    z budget_advisor.py) ako v search_forecast.py. Dva dotazy na účet, Keyword Planner sa nevolá."""
    from budget_advisor import SOFT_CATEGORIES        # rovnaký priečinok
    from landing_page_priority import is_brand_campaign
    where = (f"campaign.advertising_channel_type = 'SEARCH' AND campaign.experiment_type = 'BASE' "
             f"AND segments.date BETWEEN '{start}' AND '{end}'")
    out = {"clicks": 0, "cost": 0.0, "conv": 0.0, "value": 0.0, "soft": 0.0, "campaigns": set(), "brand": set()}

    def keep(name: str) -> bool:
        if prefix and not name.startswith(prefix):
            return False
        if is_brand_campaign(name, brand):
            out["brand"].add(name)
            return False
        return True

    for r in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, metrics.clicks, metrics.cost_micros, metrics.conversions, metrics.conversions_value
            FROM campaign WHERE {where} AND metrics.clicks > 0"""):
        if not keep(r.campaign.name):
            continue
        out["campaigns"].add(r.campaign.name)
        out["clicks"] += r.metrics.clicks
        out["cost"] += r.metrics.cost_micros / 1e6
        out["conv"] += r.metrics.conversions
        out["value"] += r.metrics.conversions_value
    # Kategória konverzie sa nedá spojiť s klikmi v jednom dotaze, mäkké akcie sa odčítajú zvlášť.
    for r in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.name, segments.conversion_action_category, metrics.conversions,
                   metrics.conversions_value
            FROM campaign WHERE {where} AND metrics.conversions > 0"""):
        if not keep(r.campaign.name) or r.segments.conversion_action_category.name not in SOFT_CATEGORIES:
            continue
        out["soft"] += r.metrics.conversions
        out["conv"] = max(round(out["conv"] - r.metrics.conversions, 6), 0.0)
        out["value"] = max(round(out["value"] - r.metrics.conversions_value, 6), 0.0)
    return out


def affordable_block(stats: dict, target: dict, themes: dict[str, dict], days: int, currency: str,
                     vat: float | None) -> tuple[list[str], dict | None, dict[str, dict]]:
    """Riadky hlavičky gapu k únosnému CPC a limity na zaradenie slov.

    stats  = search_nonbrand() účtu, themes = téma -> kliky, konverzie a hodnota jej viditeľných dopytov v Search.
    Vracia (riadky, limit účtu alebo None, limity tém). Limit účtu je None, keď má Search bez brandu pod
    AFFORDABLE_MIN_CONV konverzií: stĺpec sa vtedy nevypisuje, lebo interval pokrýva celé pásmo cien."""
    base = affordable_cpc(stats["clicks"], stats["conv"], stats["value"], target)
    avg_cpc = stats["cost"] / stats["clicks"] if stats["clicks"] else None
    avg = f"priemerné CPC Searchu bez brandu {sk_num(avg_cpc, 2)} {currency}" if avg_cpc else "Search bez brandu bez klikov"
    scope = f"Search bez brandu, {days} dní, cieľ {target['label']}" + (f" {currency}" if target["kind"] == "cpa" else "")
    if target["kind"] == "roas":
        basis = (f"Hodnota konverzií v Ads je {'s DPH (value_vat ' + sk_num(vat, 2) + ')' if vat else 'bez DPH (value_vat nezadané)'}; "
                 f"cieľ musí byť na rovnakom základe (tROAS v Ads je).")
    else:
        basis = "Cena za konverziu bez mäkkých akcií (košík, zobrazenie stránky…)."
    if not base or not base["enough"]:
        conv = base["conv"] if base else stats["conv"]
        rough = (f" Bodový odhad {sk_num(base['cpc'], 2)} {currency} (90 % interval {sk_num(base['low'], 2)}–"
                 f"{sk_num(base['high'], 2)}) je len orientačný." if base else "")
        return [f"**Únosné CPC: málo dát** ({scope}): {sk_num(stats['clicks'])} klikov, {sk_num(conv, 1)} konv., "
                f"pod {AFFORDABLE_MIN_CONV} konverzií za okno.{rough} Zaradenie slov podľa ceny za klik sa "
                f"nevypisuje. · {avg}"], None, {}
    per_click = (f", hodnota na klik {sk_num(base['value_per_click'], 2)} {currency}" if target["kind"] == "roas" else "")
    lines = [f"**Únosné CPC {sk_num(base['cpc'], 2)} {currency}** (90 % interval {sk_num(base['low'], 2)}–"
             f"{sk_num(base['high'], 2)}; {scope}): {sk_num(base['clicks'])} klikov, {sk_num(base['conv'], 0)} konv., "
             f"miera konv. {sk_num(base['rate'] * 100, 2)} %{per_click} · {avg}. {basis}"]
    theme_limits: dict[str, dict] = {}
    # Vlastná miera konverzie témy z dopytov Search, ktoré gap už má (bez ďalšieho dotazu). Dopyty mäkké konverzie
    # odčítať nevedia; keď ich účet v Search má, témy by stáli na inom základe než účet, preto ostane priemer účtu.
    if stats.get("soft"):
        lines.append(f"Témy majú priemer účtu: Search bez brandu má aj mäkké konverzie ({sk_num(stats['soft'], 1)}), "
                     f"ktoré sa z dopytov témy bez ďalšieho dotazu odčítať nedajú.")
    else:
        for name, m in themes.items():
            if name in AFFORDABLE_THEME_SKIP:
                continue
            own = affordable_cpc(m["clicks"], m["conv"], m["value"], target)
            if own and own["enough"]:
                theme_limits[name] = own
        if theme_limits:
            lines.append(f"Vlastná miera konverzie témy (od {AFFORDABLE_MIN_CONV} konv. v dopytoch Search): " + "; ".join(
                f"{name} {sk_num(t['cpc'], 2)} {currency} ({sk_num(t['low'], 2)}–{sk_num(t['high'], 2)}, "
                f"{sk_num(t['clicks'])} kl., {sk_num(t['conv'], 0)} konv.)" for name, t in theme_limits.items())
                + ". Ostatné témy majú priemer účtu.")
    lines.append("Stĺpec „Únosnosť CPC“ v častiach 3 a 4 porovnáva ponuku na vrch stránky z Keyword Plannera s celým "
                 "intervalom: *únosné* = aj vysoká ponuka je pod ním, *na hrane* = nízka pod ním a vysoká nad ním, "
                 "*pridrahé* = aj nízka je nad ním, *neisté* = interval pretína niektorú z cien. Ponuka z Keyword "
                 "Plannera je odhad, nie skutočné CPC účtu.")
    return lines, base, theme_limits


def gap(client_key: str, conf: dict, account: dict, days: int, top: int,
        goal_roas: float | None = None, goal_cpa: float | None = None) -> str:
    snapshots = read_csv(DATA_DIR / client_key / "snapshots.csv")
    if not snapshots:
        return f"Klient {client_key} ešte nemá žiadny snapshot. Spusti: keyword_monitor.py snapshot --client {client_key}"
    label = max(r["snapshot"] for r in snapshots)
    market = [r for r in snapshots if r["snapshot"] == label and not ignored(r["keyword"], conf)]
    currency = market[0]["mena"]

    customer_id, prefix = account["customer_id"], account.get("campaign_prefix")
    ga = kp.get_client(account.get("login_customer_id", kp.MCC)).get_service("GoogleAdsService")
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    per_month = MONTH_DAYS / days
    matches = keyword_matches(ga, customer_id, prefix)
    terms, full_cost = served_terms(ga, customer_id, prefix, start.isoformat(), end.isoformat())
    broader = [sig for sig, kinds in matches.items() if kinds & {"PHRASE", "BROAD"}]

    def blank() -> dict:
        return {"impressions": 0, "clicks": 0, "cost": 0.0, "conv": 0.0, "value": 0.0}

    def add(target: dict, row: dict) -> None:
        for field in target:
            target[field] += row[field]

    # Dopyty účtu: podľa sady koreňov (na párovanie so slovami trhu) a podľa témy (na porovnanie podielov).
    by_signature: dict[frozenset, dict] = defaultdict(lambda: {ch: blank() for ch in CHANNELS})
    by_theme: dict[str, dict] = defaultdict(lambda: {ch: blank() for ch in CHANNELS})
    for term in terms:
        sig = signature(term["term"])
        if sig:
            add(by_signature[sig][term["channel"]], term)
        theme = IGNORED_THEME if ignored(term["term"], conf) else theme_of(term["term"], conf)
        add(by_theme[theme][term["channel"]], term)
    visible_cost = sum(m["cost"] for theme in by_theme.values() for m in theme.values())
    from change_impact import value_metric   # rovnaký priečinok: e-shop alebo lead gen podľa konfigurácie účtu
    has_value, _ = value_metric(account, sum(m["value"] for theme in by_theme.values() for m in theme.values()),
                                visible_cost)

    # Slová trhu sa spoja podľa koreňov rovnako ako dopyty: tvary jedného spojenia („sieťky na okná“,
    # „sieťka na okno“) majú spoločné dopyty, spoločnú hľadanosť a jednu úroveň pokrytia.
    groups: dict[frozenset, dict] = {}
    for r in market:
        r["volume"] = float(r["hladanost"] or 0)
        r["theme"] = theme_of(r["keyword"], conf)
        group = groups.setdefault(signature(r["keyword"]), {"rows": [], "volume": 0.0})
        group["rows"].append(r)
        group["volume"] += r["volume"]
    for sig, group in groups.items():
        lead = max(group["rows"], key=lambda r: r["volume"])
        served = by_signature.get(sig) if sig else None
        search, product = (served["SEARCH"] if served else blank()), blank()
        if served:
            add(product, served["SHOPPING"])
            add(product, served["PERFORMANCE_MAX"])

        def enough(m: dict) -> bool:
            return m["impressions"] > 0 and m["impressions"] * per_month >= MIN_SERVED_SHARE * group["volume"]

        kinds = matches.get(sig, set()) if sig else set()
        if "EXACT" in kinds:
            level = "exact"
        elif kinds:
            level = "keyword"
        elif enough(search):
            level = "search"
        elif enough(product):
            level = "shopping"
        elif search["impressions"] or product["impressions"]:
            level = "trace"
        elif sig and any(b < sig for b in broader):
            level = "broader"
        else:
            level = "none"
        group.update(keyword=lead["keyword"], theme=lead["theme"], variants=len(group["rows"]), level=level,
                     search=search, product=product, cena_low=lead["cena_low"], cena_high=lead["cena_high"])
        for r in group["rows"]:
            r["level"] = level

    market_volume = sum(r["volume"] for r in market)
    themes: dict[str, list[dict]] = defaultdict(list)
    for r in market:
        themes[r["theme"]].append(r)
    names = sorted(set(themes) | set(by_theme),
                   key=lambda n: (n == IGNORED_THEME, -sum(r["volume"] for r in themes.get(n, []))))

    out = [f"# {account['name']} — trh oproti účtu, snapshot {label}", ""]
    full = sum(full_cost.values())
    out.append(f"Trh: {len(market)} slov z Keyword Plannera, hľadanosť {sk_num(market_volume)}/mes. · účet: viditeľné "
               f"dopyty za {days} dní ({start.isoformat()} až {end.isoformat()}), prepočítané na mesiac · mena {currency}")
    if full:
        out.append(f"Report výrazov ukazuje {visible_cost / full * 100:.0f} % nákladov účtu vo vyhľadávaní. Zvyšok sú "
                   f"dopyty pod prahom súkromia: nedajú sa priradiť téme ani slovu, pokrytie je preto dolný odhad.")
    out.append("Slovo z trhu a dopyt sa párujú cez korene slov, bez ohľadu na poradie a tvar. Skript v účte nič nemení.")

    # Únosné CPC: len s cieľom z briefu; dáta účtu sa ťahajú až vtedy (Keyword Planner sa nevolá, ceny sú zo snapshotu).
    target, no_target = affordable_target(has_value, goal_roas, goal_cpa)
    limit, theme_limits = None, {}
    if target is None:
        out.append("\n" + no_target)
    else:
        brand = list(conf.get("brand", [])) + list(account.get("brand") or [])
        stats = search_nonbrand(ga, customer_id, prefix, brand, start.isoformat(), end.isoformat())
        theme_search = {name: channels["SEARCH"] for name, channels in by_theme.items()}
        lines, limit, theme_limits = affordable_block(stats, target, theme_search, days, currency,
                                                      account.get("value_vat"))
        out.append("")
        out += lines
    if not conf.get("themes"):
        out.append(f"\n**Témy nie sú nastavené.** Rozpad po témach má jediný riadok; nastav ich podľa "
                   f"`operations/playbooks/keyword-monitor-skill.md`.")

    # 1. trh a účet po témach
    perf_head = "ROAS" if has_value else "Cena za konv."
    out += ["", "## 1. Trh a účet po témach", "",
            f"| Téma | Hľadanosť/mes. | Podiel trhu | Náklady účtu/mes. | Podiel nákladov | Kliky/mes. Search "
            f"| Kliky/mes. Shopping | Kliky/mes. PMax | Konv./mes. | {perf_head} |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name in names:
        volume = sum(r["volume"] for r in themes.get(name, []))
        channels = by_theme.get(name, {ch: blank() for ch in CHANNELS})
        cost = sum(m["cost"] for m in channels.values())
        conv = sum(m["conv"] for m in channels.values())
        value = sum(m["value"] for m in channels.values())
        if has_value:
            perf = sk_num(value / cost, 2) if cost else "—"
        else:
            perf = sk_num(cost / conv, 2) if conv >= 0.5 else "—"
        out.append(f"| {name} | {sk_num(volume) if name in themes else '—'} "
                   f"| {f'{volume / market_volume * 100:.0f} %' if market_volume and name in themes else '—'} "
                   f"| {sk_num(cost * per_month)} | {f'{cost / visible_cost * 100:.0f} %' if visible_cost else '—'} "
                   f"| {sk_num(channels['SEARCH']['clicks'] * per_month)} "
                   f"| {sk_num(channels['SHOPPING']['clicks'] * per_month)} "
                   f"| {sk_num(channels['PERFORMANCE_MAX']['clicks'] * per_month)} "
                   f"| {sk_num(conv * per_month, 1)} | {perf} |")
    out.append("\nPodiel trhu je z hľadanosti slov v sade, podiel nákladov z viditeľných dopytov účtu zaradených do "
               "témy tým istým pravidlom. Téma s veľkým podielom trhu a malým podielom nákladov je miesto, kde účet "
               "nie je; či tam má byť, rozhoduje brief.")

    # 2. pokrytie hľadanosti
    out += ["", "## 2. Pokrytie hľadanosti témy", "",
            "| Téma | Hľadanosť/mes. | Slov | " + " | ".join(text for _, text in COVERAGE) + " |",
            "|---|---:|---:|" + "---:|" * len(COVERAGE)]
    for name in names:
        items = themes.get(name)
        if not items:
            continue
        volume = sum(r["volume"] for r in items)
        cells = []
        for level, _ in COVERAGE:
            part = sum(r["volume"] for r in items if r["level"] == level)
            cells.append(f"{part / volume * 100:.0f} %" if volume else "—")
        out.append(f"| {name} | {sk_num(volume)} | {len(items)} | " + " | ".join(cells) + " |")
    out.append(f"\nPodiely sú z hľadanosti témy a každé slovo je v prvej úrovni zľava, ktorú spĺňa. „Len dopyt "
               f"v Search“ a „Len Shopping alebo PMax“ = slovo nie je kľúčovým slovom, ale účet sa naň zobrazuje: "
               f"mesačné zobrazenia dosahujú aspoň {MIN_SERVED_SHARE * 100:.0f} % jeho hľadanosti. Pod tým sú "
               f"„Stopové zobrazenia“. „Širšie slovo, bez zobrazení“ = v účte je frázové alebo voľné slovo, ktorého "
               f"korene sú v hľadanom slove všetky, no dopyt sa v okne neukázal.")

    # 3. hľadané slová bez presného slova
    def served_cell(m: dict) -> str:
        if not m["impressions"]:
            return "—"
        shown = m["impressions"] * per_month
        return (f"{sk_num(shown) if shown >= 1 else '<1'} zobr. · {sk_num(m['clicks'] * per_month)} kl. · "
                f"{sk_num(m['conv'] * per_month, 1)} konv.")

    level_text = dict(COVERAGE)
    open_rows = [g for g in groups.values() if g["level"] != "exact" and g["theme"] != BRAND_THEME]
    listed = sorted(open_rows, key=lambda r: -r["volume"])[:top]
    converting = sorted([r for r in open_rows if r["search"]["conv"] + r["product"]["conv"] >= 1],
                        key=lambda r: -(r["search"]["conv"] + r["product"]["conv"]))[:top]
    blocked = blocking_negatives(ga, customer_id, sorted({r["keyword"] for r in listed + converting}))

    def affordable_cell(r: dict) -> str:
        """Zaradenie slova; pri téme s vlastnou mierou konverzie aj únosné CPC, ktoré sa použilo."""
        own = theme_limits.get(r["theme"])
        verdict = affordability(r["cena_low"], r["cena_high"], own or limit)
        return f"{verdict} (téma {sk_num(own['cpc'], 2)})" if own and verdict != "—" else verdict

    def table(rows: list[dict]) -> list[str]:
        # Stĺpec únosnosti len pri cieli a dosť konverziách (inak by bol celý „neisté“ alebo zavádzajúci).
        extra_head, extra_rule = (" Únosnosť CPC |", "---|") if limit else ("", "")
        lines = ["| Slovo | Téma | Hľadanosť/mes. | Pokrytie | Search (za mesiac) | Shopping a PMax (za mesiac) "
                 f"| Cena za klik hore |{extra_head} Poznámka |", f"|---|---|---:|---|---|---|---|{extra_rule}---|"]
        for r in rows:
            price = "—" if r["cena_high"] == "" else \
                f"{sk_num(float(r['cena_low'] or 0), 2)}–{sk_num(float(r['cena_high']), 2)}"
            note = f"v negatívach: {blocked[r['keyword']]}" if r["keyword"] in blocked else ""
            forms = f" (tvarov: {r['variants']})" if r["variants"] > 1 else ""
            extra = f" {affordable_cell(r)} |" if limit else ""
            lines.append(f"| {r['keyword']}{forms} | {r['theme']} | {sk_num(r['volume'])} | {level_text[r['level']]} "
                         f"| {served_cell(r['search'])} | {served_cell(r['product'])} | {price} |{extra} "
                         f"{note.replace('|', '/')} |")
        return lines

    out += ["", f"## 3. Hľadané slová bez presného kľúčového slova ({len(listed)} najhľadanejších, bez značky)", ""]
    out += table(listed) if listed else ["Každé slovo zo sady má v účte presné kľúčové slovo."]
    out.append("\nSlovo zastupuje všetky svoje tvary a poradia zo sady; hľadanosť aj čísla účtu sú za ne spolu.")
    out += ["", "## 4. Z nich tie, ktoré už konvertujú (kandidáti na presnú zhodu)", ""]
    if converting:
        out += table(converting)
        out.append("\nSlovo, ktoré konvertuje cez iné slovo alebo cez Shopping, je kandidát na vlastné presné slovo. "
                   "Pred návrhom over cenu za konverziu oproti cieľu, brief a negatíva kampaní (`negative_conflicts.py "
                   "--new-keywords <súbor>`; stĺpec Poznámka ukazuje len negatíva zo zoznamov); rovnaké dopyty "
                   "jednotlivo vypíše `ngram_search_terms.py`, sekcia „Víťazné dopyty“.")
    else:
        out.append("Žiadne slovo bez presnej zhody nemá v okne aspoň jednu konverziu.")
    out.append("\nZoznamy sú podnet, nie návrh: obsahujú aj slová mimo ponuky klienta. Čo patrí do kampaní, "
               "rozhodni podľa briefu.")
    return "\n".join(out)


def themes_help(client_key: str, conf: dict) -> str:
    """Čo ešte nie je zaradené do tém: najhľadanejšie slová a korene slov, podľa ktorých sa dajú témy doplniť."""
    snapshots = read_csv(DATA_DIR / client_key / "snapshots.csv")
    if not snapshots:
        return f"Klient {client_key} ešte nemá žiadny snapshot."
    label = max(r["snapshot"] for r in snapshots)
    current = [r for r in snapshots if r["snapshot"] == label and not ignored(r["keyword"], conf)]
    total = sum(float(r["hladanost"] or 0) for r in current)
    by_theme: dict[str, float] = defaultdict(float)
    for r in current:
        by_theme[theme_of(r["keyword"], conf)] += float(r["hladanost"] or 0)
    loose = [r for r in current if theme_of(r["keyword"], conf) == UNTHEMED_TOP]
    stems: dict[str, list] = defaultdict(lambda: [0.0, 0, []])
    for r in loose:
        for token in set(fold(r["keyword"]).split()) - STOPWORDS:
            entry = stems[stem(token)]
            entry[0] += float(r["hladanost"] or 0)
            entry[1] += 1
            if len(entry[2]) < 3:
                entry[2].append(r["keyword"])
    out = [f"Snapshot {label}: {len(current)} slov, hľadanosť spolu {sk_num(total)}/mes.", "", "Témy teraz:"]
    out += [f"  {name:<28}{sk_num(v):>9}  {v / total * 100 if total else 0:4.0f} %" for name, v in
            sorted(by_theme.items(), key=lambda x: -x[1])]
    out += ["", f"Nezaradené slová podľa hľadanosti ({len(loose)}):"]
    out += [f"  {sk_num(float(r['hladanost'] or 0)):>7}  {r['zdroj']:<3} {r['keyword']}" for r in
            sorted(loose, key=lambda r: -float(r["hladanost"] or 0))[:40]]
    out += ["", "Korene slov v nezaradených (hľadanosť, počet slov, príklady):"]
    out += [f"  {s:<8}{sk_num(v[0]):>9}{v[1]:>5}  {'; '.join(v[2])}" for s, v in
            sorted(stems.items(), key=lambda x: -x[1][0])[:30]]
    return "\n".join(out)


AUTO_NOTE = ("> Automatický mesačný report z behu snapshotu, bez výkladu. Výklad a odporúčania pre účet: "
             "`/keyword-monitor {client}`. Témy sa priraďujú pri tvorbe reportu; ak sa odvtedy zmenili, "
             "aktuálne členenie dá nový beh `report`.")
STATE_SHORT = {"rastie": "↑", "klesá": "↓", "obracia sa nahor": "↗", "obracia sa nadol": "↘"}


AUTO_NOTE_PREFIX = "> Automatický mesačný report z behu snapshotu"
BACKLINK_PREFIX = "> Automatický report za mesiac"


def report_path(client_key: str, label: str) -> Path:
    return ROOT / "clients" / client_key / "reports" / "keyword-monitor" / f"{label}.md"


def interpretations(client_key: str, label: str) -> list[Path]:
    """Výklady /keyword-monitor za mesiac `label` (clients/<klient>/reports/YYYY-MM-DD_<klient>_keyword-monitor.md),
    od najstaršieho. Mesiac výkladu = mesiac v jeho dátume, teda mesiac snapshotu, ktorý vykladá."""
    folder = ROOT / "clients" / client_key / "reports"
    return sorted(folder.glob(f"{label}-??_{client_key}_keyword-monitor.md"))


def auto_note(client_key: str, label: str) -> str:
    """Poznámka pod nadpisom automatického reportu: odkaz na výklad za ten istý mesiac, ak už existuje."""
    found = interpretations(client_key, label)
    if not found:
        return AUTO_NOTE.format(client=client_key)
    links = ", ".join(f"[{p.name}](../{p.name})" for p in reversed(found))
    return (f"{AUTO_NOTE_PREFIX}, bez výkladu. **Výklad a odporúčania za {label}:** {links}. Témy sa priraďujú pri "
            "tvorbe reportu; výklad mohol vzniknúť s novším členením tém, jeho čísla tém majú prednosť.")


def with_note(text: str, note: str, prefix: str) -> str:
    """Vloží `note` pod nadpis (prvý riadok) alebo ňou nahradí existujúci riadok začínajúci `prefix`."""
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if line.startswith(prefix):
            lines[i] = note
            return "\n".join(lines)
    return "\n".join(lines[:1] + ["", note] + lines[1:])


def write_report(client_key: str, conf: dict, account: dict, label: str) -> dict | None:
    """Uloží mesačný report klienta. None, ak klient nemá priečinok v clients/ (report sa vtedy nezapisuje)."""
    path = report_path(client_key, label)
    if not path.parent.parent.parent.exists():
        return None
    signals: dict = {}
    text = report(client_key, conf, account, signals)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(with_note(text, auto_note(client_key, label), AUTO_NOTE_PREFIX) + "\n", encoding="utf-8")
    return signals


def overview_cell(client_key: str, label: str) -> str:
    """Stĺpec Report v prehľade: automatický report a výklady za mesiac (najnovší prvý), ak už sú."""
    cell = f"`{report_path(client_key, label).relative_to(ROOT)}`"
    for path in reversed(interpretations(client_key, label)):
        cell += f" · výklad `{path.relative_to(ROOT)}`"
    return cell


def overview_files(label: str) -> list[Path]:
    """Prehľady za mesiac `label`: archív prehlad/YYYY-MM.md a latest.md, ak je z toho istého mesiaca."""
    base = ROOT / "operations" / "keyword-monitor"
    files = [base / "prehlad" / f"{label}.md"]
    latest = base / "latest.md"
    if latest.exists() and latest.read_text(encoding="utf-8").startswith(f"# Monitor kľúčových slov — prehľad {label}"):
        files.append(latest)
    return [f for f in files if f.exists()]


def link_overview(client_key: str, label: str) -> list[str]:
    """V prehľadoch za mesiac nahradí stĺpec Report riadku klienta (riadok s cestou k jeho automatickému reportu)."""
    auto = f"`{report_path(client_key, label).relative_to(ROOT)}`"
    done = []
    for path in overview_files(label):
        old = path.read_text(encoding="utf-8")
        lines = old.split("\n")
        for i, line in enumerate(lines):
            if line.startswith("| ") and auto in line:
                head = line.rstrip()[:-1].rstrip().rsplit(" | ", 1)[0]
                lines[i] = f"{head} | {overview_cell(client_key, label)} |"
        new = "\n".join(lines)
        if new != old:
            path.write_text(new, encoding="utf-8")
            done.append(f"{path.relative_to(ROOT)}: odkaz na výklad v riadku klienta")
    return done


def link_interpretation(client_key: str, label: str) -> list[str]:
    """Prepojí automatický report za mesiac s výkladmi za ten istý mesiac (oba smery, bez volania API).

    Automatický report vzniká raz mesačne pri snapshote, výklad /keyword-monitor zvyčajne neskôr. Denný beh
    --if-missing report znova nepíše, preto prepojenie robí až tento krok po uložení výkladu. Opakovaný beh
    nič nezdvojí: riadky s odkazom sa nahrádzajú. Vráti zoznam toho, čo sa zmenilo (alebo prečo nie)."""
    auto = report_path(client_key, label)
    found = interpretations(client_key, label)
    if not auto.exists():
        return [f"Automatický report {auto.relative_to(ROOT)} neexistuje (snapshot za {label} chýba?)."]
    if not found:
        return [f"Výklad za {label} v {auto.parent.parent.relative_to(ROOT)}/ nie je, nie je čo prepojiť."]
    done = []
    old = auto.read_text(encoding="utf-8")
    new = with_note(old.rstrip("\n"), auto_note(client_key, label), AUTO_NOTE_PREFIX) + "\n"
    if new != old:
        auto.write_text(new, encoding="utf-8")
        done.append(f"{auto.relative_to(ROOT)}: odkaz na výklad")
    back = (f"{BACKLINK_PREFIX} {label} (výstup skriptu bez výkladu, v členení tém zo dňa snapshotu): "
            f"[keyword-monitor/{label}.md](keyword-monitor/{label}.md)")
    for path in found:
        old = path.read_text(encoding="utf-8")
        new = with_note(old.rstrip("\n"), back, BACKLINK_PREFIX) + "\n"
        if new != old:
            path.write_text(new, encoding="utf-8")
            done.append(f"{path.relative_to(ROOT)}: odkaz na automatický report")
    done += link_overview(client_key, label)
    return done or ["Prepojenie už je, nič sa nemenilo."]


def theme_move(name: str, st: str, t12: float | None, t3: float | None) -> str:
    """Téma v prehľade: pri raste a poklese ročná zmena, pri obrate posledné 3 mesiace (tie obrat ukazujú)."""
    if st.startswith("obracia"):
        return f"{STATE_SHORT[st]} {name} {sk_pct(t3)} za 3 mes."
    return f"{STATE_SHORT[st]} {name} {sk_pct(t12)}"


def overview(label: str, items: list[tuple[str, str, dict]], failures: list[str]) -> str:
    """Prehľad za všetkých klientov s reportom za mesiac `label`. items = (kľúč, názov, signály)."""
    out = [f"# Monitor kľúčových slov — prehľad {label}", "",
           f"Vytvorené {date.today().isoformat()}. Trh = všetky sledované slová bez značky; ročná zmena / posledné "
           "3 mesiace medziročne (bez vplyvu sezóny). Témy v pohybe: ↑ rastie, ↓ klesá, ↗ obracia sa nahor, "
           "↘ obracia sa nadol (len témy s hľadanosťou aspoň 200/mes.). Výklad pre účet: `/keyword-monitor <klient>`.",
           "", "| Klient | Trh | Témy v pohybe | Nové / zmiznuté slová | Skoky ceny alebo konkurencie | Poznámka | Report |",
           "|---|---|---|---:|---:|---|---|"]
    for key, name, sig in items:
        market = f"{sk_pct(sig['market']['t12'])} / {sk_pct(sig['market']['t3'])} ({sig['market_state']})"
        moving = "; ".join(theme_move(*m) for m in sig["moving"]) or "—"
        changes = "prvý snapshot" if sig["previous"] is None else f"{sig['new']} / {sig['gone']}"
        jumps = "—" if sig["jumps"] is None else str(sig["jumps"])
        notes = []
        if not sig["themes_set"]:
            notes.append("témy nie sú nastavené")
        elif sig["unthemed"] and sig["unthemed"] > 0.15:
            notes.append(f"{sig['unthemed'] * 100:.0f} % hľadanosti bez témy")
        out.append(f"| {name} | {market} | {moving} | {changes} | {jumps} | {', '.join(notes) or '—'} | "
                   f"{overview_cell(key, label)} |")
    if failures:
        out += ["", "**Nepodarilo sa:** " + "; ".join(failures) + ". Tieto účty v prehľade nie sú, čo neznamená, "
                "že sa na trhu nič nedeje."]
    return "\n".join(out) + "\n"


def notify(title: str, message: str) -> None:
    script = (f"display notification {json.dumps(message, ensure_ascii=False)} "
              f"with title {json.dumps(title, ensure_ascii=False)}")
    try:
        subprocess.run(["osascript", "-e", script], check=False, capture_output=True, timeout=10)
    except Exception as exc:
        print(f"[notify] výnimka: {type(exc).__name__} — {exc}", file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(description="Mesačný monitor kľúčových slov (Keyword Planner)")
    parser.add_argument("mode", choices=["snapshot", "report", "themes", "gap", "link"])
    parser.add_argument("--client")
    parser.add_argument("--month", help="link: mesiac YYYY-MM (predvolene aktuálny)")
    parser.add_argument("--if-missing", action="store_true", help="snapshot len pre klientov, ktorí ho tento mesiac nemajú")
    parser.add_argument("--out", help="report a gap: uložiť aj do súboru")
    parser.add_argument("--days", type=int, default=90, help="gap: okno dopytov účtu v dňoch")
    parser.add_argument("--top", type=int, default=25, help="gap: koľko slov vypísať v zoznamoch")
    goal = parser.add_mutually_exclusive_group()
    goal.add_argument("--goal-roas", type=float,
                      help="gap: cieľový ROAS e-shopu v %% z briefu (únosné CPC); skript ho neodhaduje")
    goal.add_argument("--goal-cpa", type=float,
                      help="gap: cieľová cena za konverziu lead genu z briefu (únosné CPC); skript ju neodhaduje")
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--no-notify", action="store_true")
    args = parser.parse_args()

    settings, clients, accounts = load_setup()
    if args.client and args.client not in clients:
        print(f"Klient '{args.client}' nie je v {CONFIG_PATH.name}.")
        return 1

    if args.mode == "link":
        if not args.client:
            print("Zadaj --client.")
            return 1
        label = args.month or date.today().strftime("%Y-%m")
        result = link_interpretation(args.client, label)
        for line in result:
            print(line)
        return 0 if interpretations(args.client, label) and report_path(args.client, label).exists() else 1

    if args.mode in ("report", "themes", "gap"):
        if not args.client:
            print("Zadaj --client.")
            return 1
        if args.mode == "report":
            text = report(args.client, clients[args.client], accounts[args.client])
        elif args.mode == "gap":
            text = gap(args.client, clients[args.client], accounts[args.client], args.days, args.top,
                       args.goal_roas, args.goal_cpa)
        else:
            text = themes_help(args.client, clients[args.client])
        print(text)
        if args.out and args.mode in ("report", "gap"):
            Path(args.out).write_text(text + "\n", encoding="utf-8")
        return 0

    label = date.today().strftime("%Y-%m")
    todo = [args.client] if args.client else list(clients)
    failures, done, written = [], 0, []
    for key in todo:
        if key not in accounts:
            failures.append(f"{key}: nie je v {ACCOUNTS_PATH.name}")
            continue
        existing = read_csv(DATA_DIR / key / "snapshots.csv")
        fresh = False
        if not (args.if_missing and any(r["snapshot"] == label for r in existing)):
            try:
                counts = snapshot_client(key, clients[key], settings, accounts[key], label)
                done += 1
                fresh = True
                if not args.quiet:
                    print(f"  {key:<18} snapshot {label}: {counts['spolu']:>4} slov (v účte {counts['U']}, dopyty "
                          f"s konverziou {counts['D']}, nápady {counts['N']})")
            except Exception as exc:  # jeden klient nesmie zhodiť ostatných
                failures.append(f"{key}: {type(exc).__name__} — {str(exc).splitlines()[0][:160]}")
                continue
        # Report za mesiac: po novom snapshote, alebo keď chýba (dobehne sa aj po dni, keď snapshot zlyhal).
        if fresh or not report_path(key, label).exists():
            try:
                if write_report(key, clients[key], accounts[key], label) is not None:
                    written.append(key)
            except Exception as exc:
                failures.append(f"{key} (report): {type(exc).__name__} — {str(exc).splitlines()[0][:160]}")
    if written:
        # Prehľad za všetkých klientov so snapshotom za mesiac (report sa prepočíta z uložených dát, bez API).
        items = []
        for key in clients:
            if key in accounts and any(r["snapshot"] == label for r in read_csv(DATA_DIR / key / "snapshots.csv")):
                sig: dict = {}
                report(key, clients[key], accounts[key], sig)
                if sig.get("label") == label and report_path(key, label).parent.parent.parent.exists():
                    items.append((key, accounts[key].get("name", key), sig))
        text = overview(label, items, failures)
        (DATA_DIR / "prehlad").mkdir(parents=True, exist_ok=True)
        (DATA_DIR / "prehlad" / f"{label}.md").write_text(text, encoding="utf-8")
        (DATA_DIR / "latest.md").write_text(text, encoding="utf-8")
        moving = sum(len(sig["moving"]) for _, _, sig in items)
        if not args.quiet:
            print(f"Reporty {label}: {', '.join(written)}. Prehľad: {(DATA_DIR / 'latest.md').relative_to(ROOT)}")
        if not args.no_notify:
            notify("Monitor kľúčových slov", f"Reporty za {label}: {len(written)} klientov, tém v pohybe {moving}. "
                                             f"Prehľad v operations/keyword-monitor/latest.md")
    for f in failures:
        print(f"CHYBA: {f}")
    if not args.quiet or failures:
        print(f"Monitor kľúčových slov {label}: hotových {done}, zlyhalo {len(failures)}")
    # Pri dennom behu sa neúspech zopakuje zajtra; upozorni až v druhej polovici mesiaca, keď hrozí strata mesiaca.
    if failures and not args.no_notify and date.today().day >= 15:
        notify("Monitor kľúčových slov: snapshot chýba", f"Zlyhalo {len(failures)} klientov, mesiac {label}.")
    return 0 if not failures else (2 if done else 1)


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""
Konverzačné atribúty do doplnkového feedu (Merchant Center, AI Mode)
====================================================================

ÚČEL
    Feed audit (sekcia C) vie povedať, koľko produktov konverzačné atribúty má. Tento skript pripraví riadky,
    ktoré ich doplnia: CSV pre hárok doplnkového feedu v Google Sheets (stĺpec `id` + atribúty), hodnoty
    v zápise, ktorý Merchant Center pre Sheets čaká, a skontrolované oproti limitom Googlu.

    Z dát vie sám:
      popularity_rank    poradie predajnosti 0,0–100,0 v rámci kategórie (najvyšší stupeň product_type) z predaných
                         kusov za --days dní. Zdroj: GA4 (všetky kanály, ak má účet `ga4_property`), inak konverzie
                         Shoppingu a PMax z Google Ads. Produkt bez predaja hodnotu nedostane.
      item_group_title,  NÁVRH pri skupinách `item_group_id` s 2+ produktmi: spoločný začiatok titulkov a osi
      variant_option     variantu z atribútov, ktoré sa v skupine líšia (farba, veľkosť, materiál, vzor).
                         Je to návrh na kontrolu, nie hotový text.
    Z podkladu (--input, CSV od človeka: texty z webu klienta potvrdené klientom) zvaliduje a naformátuje:
      question_and_answer, document_link, related_product, item_group_title, variant_option.

    Skript LEN ČÍTA (Merchant API, GA4 alebo Google Ads, voliteľne otvorí PDF odkazy). Do Merchant Center ani
    do Sheetu nezapisuje: CSV prenesie do Sheetu človek alebo Claude podľa skillu
    `google-ads-standard-shopping-campaigns`, „Doplnkový feed v Google Sheets“. Postup a kedy to má zmysel:
    operations/playbooks/feed-audit-skill.md, „Konverzačné atribúty (AI Mode)“.

POUŽITIE
    python3 scripts/feed_conversational.py --client <klient> --popularity [--days 30] [--source ga4|ads]
    python3 scripts/feed_conversational.py --client <klient> --variants
    python3 scripts/feed_conversational.py --client <klient> --input podklad.csv [--check-links]
    python3 scripts/feed_conversational.py --mc 123456789 --ads 1000615594 --popularity --input podklad.csv --out x.csv

    --client       klient z operations/daily-check-config.json (merchant_id, účet Ads, ga4_property)
    --mc / --ads   účet mimo konfigurácie (--ga4 <property>, --login-customer-id)
    --popularity   doplniť popularity_rank z predajov
    --variants     doplniť návrh item_group_title a variant_option
    --input        podklad (CSV s hlavičkou `id,attribute,value1,value2,value3`):
                     question_and_answer  value1 = otázka, value2 = odpoveď
                     document_link        value1 = adresa PDF
                     related_product      value1 = vzťah, value2 = id | gtin, value3 = ID alebo GTIN súvisiaceho produktu
                     item_group_title     value1 = názov skupiny (platí pre všetky produkty skupiny)
                     variant_option       value1 = názov osi, value2 = hodnota
                   Viac hodnôt toho istého atribútu = viac riadkov s tým istým `id`.
    --check-links  otvoriť PDF odkazy (typ súboru, veľkosť do 50 MB, dostupnosť)
    --out          kam uložiť CSV (default clients/<klient>/reports/data/RRRR-MM-DD_<klient>_konverzacne-atributy.csv,
                   účet mimo konfigurácie ./konverzacne-atributy_<mc>.csv)

PRAVIDLÁ GOOGLU (pomoc Merchant Center, články 17085211, 17085297, 17084656, 17085213, 17085214, 17085146;
prečítané 24. 12. 2026)
    question_and_answer  najviac 30 dvojíc, otázka aj odpoveď do 1 000 znakov, spolu do 10 000; len o produkte,
                         bez cien a dátumov, neopakovať titulok a popis. Sheets: otázka:odpoveď, dvojice čiarkou.
    document_link        len PDF, http(s), najviac 5, do 50 MB, verejne dostupné aj pre Googlebot, stála adresa.
    related_product      vzťah:typ:identifikátor, najviac 30; vzťah part_of_set, required_part, often_bought_with,
                         substitute, different_brand, accessory; typ id alebo gtin; identifikátor len písmená,
                         číslice, podčiarkovník a pomlčka.
    popularity_rank      číslo 0–100 s najviac jedným desatinným miestom, bez znaku %.
    item_group_title     1–150 znakov, rovnaký v celej skupine, iný než titulok variantu, bez ceny a propagácie.
    variant_option       názov:hodnota, najviac 30, každé do 250 znakov; rovnaké názvy osí v celej skupine a každá
                         kombinácia hodnôt len raz.
    V Sheets sa čiarka, dvojbodka a spätná lomka vnútri hodnoty píšu so spätnou lomkou.

OBMEDZENIA
    - Všetky atribúty sú nepovinné a podľa Googlu určené hlavne pre konverzačné prostredia (AI Mode). Či ich AI Mode
      na danom trhu číta, Google neuvádza; pred prácou na feede over stav podľa playbooku.
    - popularity_rank z Google Ads vidí len predaje pripísané Shoppingu a PMax, nie celý e-shop; GA4 vidí všetky
      kanály, ale len zmerané nákupy s položkami. Pri malom počte predajov je poradie hrubé: skript vypíše, koľko
      produktov predaj malo. Kategória s menej ako MIN_CATEGORY produktmi sa radí v rámci celého feedu.
    - Texty otázok a odpovedí skript nepíše ani neoveruje ich pravdivosť. Stráži limity a zjavné porušenia (cena,
      dátum, zhoda s titulkom). Nepravdivý údaj Google považuje za zavádzajúce tvrdenie: odpovede potvrdzuje klient.
    - Návrh variantov berie len atribúty z feedu; os, ktorá je len v titulku (šírka 30 cm), nenájde.
    - Produkt s rovnakým `id` vo viacerých riadkoch feedu (jazyk, feed label) dostane jednu hodnotu.
"""
from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "operations" / "daily-check-config.json"
ATTRIBUTES = ["question_and_answer", "document_link", "related_product", "popularity_rank", "item_group_title",
              "variant_option"]
QA_MAX, QA_TEXT_MAX, QA_TOTAL_MAX = 30, 1000, 10000
DOC_MAX, DOC_URL_MAX, DOC_BYTES_MAX = 5, 2000, 50 * 1024 * 1024
RELATED_MAX = 30
RELATIONS = {"part_of_set", "required_part", "often_bought_with", "substitute", "different_brand", "accessory"}
GROUP_TITLE_MAX, VARIANT_MAX, VARIANT_TEXT_MAX = 150, 30, 250
MIN_CATEGORY = 5              # menšia kategória sa radí v rámci celého feedu (pracovný prah)
VARIANT_AXES = [("color", "farba"), ("size", "veľkosť"), ("material", "materiál"), ("pattern", "vzor")]
PRICE_RE = re.compile(r"(€|\beur\b|\bkč\b|\bczk\b|\bft\b|\bhuf\b|\bzł\b|\bpln\b|\$)", re.I)
DATE_RE = re.compile(r"\b\d{1,2}\.\s?\d{1,2}\.(\s?\d{4})?\b|\b20\d{2}\b")
PROMO_RE = re.compile(r"zľav|zlav|sleva|\bakci|akció|výpredaj|vypredaj|doprava zdarma|zadarmo|kedvezm|ingyen|%", re.I)


# ---------- čisté pomocníky (bez API, testované v tests/test_feed_conversational_build.py) ----------

def esc(text: str) -> str:
    """Hodnota pre Sheets: spätná lomka, čiarka a dvojbodka so spätnou lomkou; zalomenia riadkov ako medzera."""
    text = " ".join(str(text).split())
    return text.replace("\\", "\\\\").replace(",", "\\,").replace(":", "\\:")


def top_category(product: dict) -> str:
    """Najvyšší stupeň product_type („Záhrada > Kosačky“ → „Záhrada“); bez neho prázdny reťazec."""
    types = product.get("productAttributes", {}).get("productTypes") or []
    return types[0].split(">")[0].strip() if types else ""


def popularity(products: list[dict], units: dict[str, float]) -> dict[str, str]:
    """{id: "97.5"}: percentil predajnosti produktu v jeho kategórii z kusov za okno. Produkt bez predaja nič
    nedostane. Percentil = podiel ostatných produktov kategórie, ktoré predali menej, plus polovica rovnakých."""
    by_cat: dict[str, list[str]] = defaultdict(list)
    ids = {}
    for p in products:
        oid = (p.get("offerId") or "").lower()
        if oid and oid not in ids:
            ids[oid] = p.get("offerId")
            by_cat[top_category(p)].append(oid)
    small = [c for c, members in by_cat.items() if len(members) < MIN_CATEGORY]
    pooled = [o for c in small for o in by_cat.pop(c)]
    if pooled:                                   # malé kategórie sa radia v rámci celého feedu
        by_cat["\0feed"] = list(ids)
    out = {}
    for cat, members in by_cat.items():
        sold = {o: units.get(o, 0.0) for o in members}
        for o in (pooled if cat == "\0feed" else members):
            u = sold.get(o, 0.0)
            if u <= 0 or len(members) < 2:
                continue
            others = [v for k, v in sold.items() if k != o]
            rank = (sum(1 for v in others if v < u) + 0.5 * sum(1 for v in others if v == u)) / len(others) * 100
            out[ids[o]] = f"{rank:.1f}"
    return out


def common_title(titles: list[str]) -> str:
    """Spoločný začiatok titulkov po celých slovách, bez koncových spojok a oddeľovačov."""
    split = [t.split() for t in titles if t]
    if len(split) < 2:
        return ""
    words = []
    for group in zip(*split):
        if len({w.lower() for w in group}) != 1:
            break
        words.append(group[0])
    while words and (len(words[-1]) <= 2 or words[-1].strip("-–|,/:") == ""):
        words.pop()
    return " ".join(words).rstrip(" -–|,/:")


def variant_proposals(products: list[dict]) -> tuple[dict[str, dict], list[str]]:
    """Návrh item_group_title a variant_option pre skupiny s 2+ produktmi. Vracia ({id: {atribút: hodnota}}, poznámky)."""
    groups: dict[str, list[dict]] = defaultdict(list)
    seen = set()
    for p in products:
        a, oid = p.get("productAttributes", {}), (p.get("offerId") or "").lower()
        if a.get("itemGroupId") and oid not in seen:
            seen.add(oid)
            groups[a["itemGroupId"]].append(p)
    out, notes, no_axis, no_title = {}, [], [], []
    for gid, members in sorted(groups.items()):
        if len(members) < 2:
            continue
        attrs = [m.get("productAttributes", {}) for m in members]
        axes = [(key, label) for key, label in VARIANT_AXES
                if all(a.get(key) for a in attrs) and len({str(a[key]).lower() for a in attrs}) > 1]
        title = common_title([a.get("title", "") for a in attrs])
        combos = Counter(tuple(str(a[key]).lower() for key, _ in axes) for a in attrs)
        if not axes:
            no_axis.append(str(gid))
        elif max(combos.values()) > 1:
            notes.append(f"skupina {gid}: kombinácia hodnôt {', '.join(label for _, label in axes)} sa opakuje, "
                         "variant_option nenavrhujem (každá kombinácia smie byť len raz)")
            axes = []
        if not title:
            no_title.append(str(gid))
        for m, a in zip(members, attrs):
            row = {}
            if title and title.lower() != (a.get("title") or "").lower():
                row["item_group_title"] = title[:GROUP_TITLE_MAX]
            if axes:
                row["variant_option"] = ",".join(f"{esc(label)}:{esc(a[key])}" for key, label in axes)
            if row:
                out[m["offerId"]] = row
    if no_axis:
        notes.append(f"{len(no_axis)} skupín bez osi variantu vo feede (nelíši sa farba, veľkosť, materiál ani vzor; os "
                     f"býva len v titulku): variant_option doplň ručne cez --input. Skupiny: {', '.join(no_axis[:30])}")
    if no_title:
        notes.append(f"{len(no_title)} skupín bez spoločného začiatku titulkov: item_group_title doplň ručne. "
                     f"Skupiny: {', '.join(no_title[:30])}")
    return out, notes


def read_input(path: str) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        sample = fh.read(2048)
        fh.seek(0)
        delimiter = ";" if sample.count(";") > sample.count(",") else ","
        rows = list(csv.DictReader(fh, delimiter=delimiter))
    if not rows or not {"id", "attribute", "value1"} <= set(rows[0]):
        raise SystemExit("Podklad musí mať hlavičku id,attribute,value1,value2,value3.")
    return [{k: (v or "").strip() for k, v in r.items() if k} for r in rows if (r.get("id") or "").strip()]


def qa_problem(question: str, answer: str, title: str) -> str:
    """Dôvod, prečo dvojicu nezaradiť (prázdny reťazec = v poriadku)."""
    if not question or not answer:
        return "chýba otázka alebo odpoveď"
    if len(question) > QA_TEXT_MAX or len(answer) > QA_TEXT_MAX:
        return f"otázka alebo odpoveď nad {QA_TEXT_MAX} znakov"
    text = f"{question} {answer}"
    if PRICE_RE.search(text):
        return "obsahuje cenu alebo menu (Google: bez cien)"
    if DATE_RE.search(text):
        return "obsahuje dátum alebo rok (Google: bez časových údajov)"
    if title and answer.strip().lower() == title.strip().lower():
        return "odpoveď len opakuje titulok"
    return ""


def build_manual(rows: list[dict], products: list[dict]) -> tuple[dict[str, dict], list[str]]:
    """Podklad od človeka → {id: {atribút: hodnota pre Sheets}} a zoznam vyradených riadkov s dôvodom."""
    by_id = {}
    for p in products:
        by_id.setdefault((p.get("offerId") or "").lower(), p)
    gtins = {g for p in products for g in (p.get("productAttributes", {}).get("gtins") or [])}
    group_of = {oid: p.get("productAttributes", {}).get("itemGroupId") for oid, p in by_id.items()}
    parts: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    dropped = []

    def drop(row: dict, why: str) -> None:
        dropped.append(f"{row['id']} · {row.get('attribute', '?')}: {why}")

    for r in rows:
        oid, attr = r["id"].lower(), r.get("attribute", "").lower()
        v1, v2, v3 = r.get("value1", ""), r.get("value2", ""), r.get("value3", "")
        product = by_id.get(oid)
        if not product:
            drop(r, "produkt s týmto id vo feede nie je")
            continue
        real, a = product["offerId"], product.get("productAttributes", {})
        if attr == "question_and_answer":
            why = qa_problem(v1, v2, a.get("title", ""))
            if why:
                drop(r, why)
            elif any(q.lower() == v1.lower() for q, _ in parts[real][attr]):
                drop(r, "otázka je pri produkte dvakrát")
            else:
                parts[real][attr].append((v1, v2))
        elif attr == "document_link":
            path = re.sub(r"[?#].*$", "", v1)
            if not re.match(r"^https?://[\x21-\x7e]+$", v1) or len(v1) > DOC_URL_MAX:
                drop(r, "adresa musí začínať http(s)://, len znaky ASCII, do 2 000 znakov")
            elif not path.lower().endswith(".pdf"):
                drop(r, "odkaz musí viesť na súbor PDF")
            elif v1 not in parts[real][attr]:
                parts[real][attr].append(v1.replace(",", "%2C"))
        elif attr == "related_product":
            if v1 not in RELATIONS:
                drop(r, f"vzťah „{v1}“ nie je z povolených: {', '.join(sorted(RELATIONS))}")
            elif v2 not in ("id", "gtin") or not re.fullmatch(r"[A-Za-z0-9_-]+", v3):
                drop(r, "typ je id alebo gtin a identifikátor smie mať len písmená, číslice, _ a -")
            elif v2 == "id" and v3.lower() not in by_id:
                drop(r, f"súvisiaci produkt s id {v3} vo feede nie je")
            elif v2 == "id" and v3.lower() == oid:
                drop(r, "produkt odkazuje sám na seba")
            elif v2 == "gtin" and gtins and v3 not in gtins:
                drop(r, f"GTIN {v3} nemá žiadny produkt feedu")
            else:
                value = f"{v1}:{v2}:{by_id[v3.lower()]['offerId'] if v2 == 'id' else v3}"
                if value not in parts[real][attr]:
                    parts[real][attr].append(value)
        elif attr == "item_group_title":
            if not 1 <= len(v1) <= GROUP_TITLE_MAX:
                drop(r, f"názov skupiny má mať 1 až {GROUP_TITLE_MAX} znakov")
            elif PRICE_RE.search(v1) or PROMO_RE.search(v1):
                drop(r, "názov skupiny obsahuje cenu alebo propagačný text")
            elif not group_of.get(oid):
                drop(r, "produkt nemá item_group_id, nie je variant")
            else:
                for other, gid in group_of.items():          # rovnaký názov pre celú skupinu
                    if gid == group_of[oid]:
                        member = by_id[other]
                        if v1.lower() == (member.get("productAttributes", {}).get("title") or "").lower():
                            drop(r, f"názov skupiny je rovnaký ako titulok variantu {member['offerId']}")
                            break
                else:
                    for other, gid in group_of.items():
                        if gid == group_of[oid]:
                            parts[by_id[other]["offerId"]][attr] = [v1]
        elif attr == "variant_option":
            if not v1 or not v2 or len(v1) > VARIANT_TEXT_MAX or len(v2) > VARIANT_TEXT_MAX:
                drop(r, f"os aj hodnota sú povinné, každá do {VARIANT_TEXT_MAX} znakov")
            elif not group_of.get(oid):
                drop(r, "produkt nemá item_group_id, nie je variant")
            elif any(n.lower() == v1.lower() for n, _ in parts[real][attr]):
                drop(r, f"os „{v1}“ je pri produkte dvakrát")
            else:
                parts[real][attr].append((v1, v2))
        else:
            drop(r, f"neznámy atribút; možnosti: {', '.join(x for x in ATTRIBUTES if x != 'popularity_rank')}")

    # kontroly cez celú skupinu variantov: rovnaké osi a každá kombinácia len raz
    by_group: dict[str, list[str]] = defaultdict(list)
    for real in list(parts):
        if parts[real].get("variant_option"):
            by_group[group_of[real.lower()]].append(real)
    for gid, members in by_group.items():
        axes = {tuple(sorted(n.lower() for n, _ in parts[m]["variant_option"])) for m in members}
        combos = Counter(tuple(sorted((n.lower(), v.lower()) for n, v in parts[m]["variant_option"])) for m in members)
        why = ("produkty skupiny nemajú rovnaké osi variantu" if len(axes) > 1 else
               "rovnaká kombinácia hodnôt je pri dvoch produktoch" if max(combos.values()) > 1 else "")
        if why:
            for m in members:
                dropped.append(f"{m} · variant_option: {why} (skupina {gid})")
                del parts[m]["variant_option"]

    out: dict[str, dict] = {}
    for real, attrs in parts.items():
        row = {}
        qa = attrs.get("question_and_answer") or []
        kept, total = [], 0
        for q, ans in qa:
            if len(kept) >= QA_MAX or total + len(q) + len(ans) > QA_TOTAL_MAX:
                dropped.append(f"{real} · question_and_answer: nad limit {QA_MAX} dvojíc alebo {QA_TOTAL_MAX} znakov spolu "
                               f"(„{q[:40]}“)")
                continue
            kept.append(f"{esc(q)}:{esc(ans)}")
            total += len(q) + len(ans)
        if kept:
            row["question_and_answer"] = ",".join(kept)
        for attr, limit in (("document_link", DOC_MAX), ("related_product", RELATED_MAX)):
            values = attrs.get(attr) or []
            if len(values) > limit:
                dropped.append(f"{real} · {attr}: nad limit {limit}, vynechaných {len(values) - limit}")
            if values:
                row[attr] = ",".join(values[:limit])
        if attrs.get("item_group_title"):
            row["item_group_title"] = attrs["item_group_title"][0]
        if attrs.get("variant_option"):
            row["variant_option"] = ",".join(f"{esc(n)}:{esc(v)}" for n, v in attrs["variant_option"][:VARIANT_MAX])
        if row:
            out[real] = row
    return out, dropped


def merge(*sources: dict[str, dict]) -> dict[str, dict]:
    """Zlúči zdroje; neskorší prepíše skorší (podklad od človeka má prednosť pred návrhom z dát)."""
    out: dict[str, dict] = defaultdict(dict)
    for source in sources:
        for oid, row in source.items():
            out[oid].update(row)
    return dict(out)


def write_csv(rows: dict[str, dict], path: Path) -> list[str]:
    columns = [a for a in ATTRIBUTES if any(a in r for r in rows.values())]
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id"] + columns)
        for oid in sorted(rows):
            w.writerow([oid] + [rows[oid].get(c, "") for c in columns])
    return columns


# ---------- čítanie dát ----------

def units_ads(ads_id: str, days: int, login: str | None) -> tuple[dict[str, float], str]:
    import feed_audit
    perf, _ = feed_audit.ads_performance(ads_id, days, None, login)
    return {k: v["conv"] for k, v in perf.items() if v["conv"] > 0}, \
        f"Google Ads, konverzie Shoppingu a PMax za {days} dní (len predaje pripísané reklame)"


def units_ga4(property_id: str, days: int, products: list[dict]) -> tuple[dict[str, float], str]:
    import shopping_query_product as sqp
    from landing_page_priority import ga4_report
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    index = sqp.catalog_index([{"offer_id": p.get("offerId") or "", "title": p.get("productAttributes", {}).get("title") or ""}
                               for p in products if p.get("offerId")])
    units: dict[str, float] = defaultdict(float)
    unmatched = 0.0
    for item_id, item_name, purchased in ga4_report(property_id, start.isoformat(), end.isoformat(),
                                                    ["itemId", "itemName"], ["itemsPurchased"]):
        qty = float(purchased or 0)
        product = sqp.find_product(item_id, item_name, index) if qty > 0 else None
        if product:
            units[product["offer_id"].lower()] += qty
        else:
            unmatched += qty
    note = f"GA4, predané kusy zo všetkých kanálov za {days} dní"
    if unmatched:
        note += f"; {unmatched:.0f} kusov sa nepodarilo priradiť k produktu feedu"
    return dict(units), note


def check_link(url: str, http=None) -> str:
    """Problém s PDF odkazom, alebo prázdny reťazec. Otvára sa len hlavička odpovede."""
    import requests
    try:
        r = (http or requests).get(url, headers={"User-Agent": "Mozilla/5.0 (compatible; feed-doc-check)"},
                                   timeout=30, stream=True, allow_redirects=True)
        if r.status_code != 200:
            return f"HTTP {r.status_code}"
        if "pdf" not in (r.headers.get("Content-Type") or "").lower():
            return f"odpoveď nie je PDF ({r.headers.get('Content-Type') or 'bez typu'})"
        size = int(r.headers.get("Content-Length") or 0)
        return f"súbor má {size / 1024 / 1024:.0f} MB, limit je 50 MB" if size > DOC_BYTES_MAX else ""
    except Exception as exc:  # noqa: BLE001
        return " ".join(str(exc).split())[:100] or type(exc).__name__


def main() -> int:
    ap = argparse.ArgumentParser(description="Konverzačné atribúty do doplnkového feedu (CSV pre Google Sheets)")
    ap.add_argument("--client")
    ap.add_argument("--mc")
    ap.add_argument("--ads")
    ap.add_argument("--ga4")
    ap.add_argument("--login-customer-id")
    ap.add_argument("--popularity", action="store_true")
    ap.add_argument("--variants", action="store_true")
    ap.add_argument("--input")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--source", choices=["ga4", "ads"])
    ap.add_argument("--check-links", action="store_true")
    ap.add_argument("--out")
    args = ap.parse_args()
    if not (args.popularity or args.variants or args.input):
        ap.error("zadaj aspoň jedno z: --popularity, --variants, --input")
    if not 7 <= args.days <= 365:
        ap.error("--days je 7 až 365")
    mc, ads, ga4, login = args.mc, args.ads, args.ga4, args.login_customer_id
    if args.client:
        accounts = [a for a in json.loads(CONFIG.read_text(encoding="utf-8"))["accounts"] if a["client"] == args.client]
        if not accounts or not (mc or accounts[0].get("merchant_id")):
            print(f"Klient '{args.client}' nie je v konfigurácii alebo nemá merchant_id; zadaj --mc.")
            return 1
        acc = accounts[0]
        mc, ads = mc or str(acc["merchant_id"]), ads or str(acc["customer_id"])
        ga4, login = ga4 or acc.get("ga4_property"), login or acc.get("login_customer_id")
    if not mc:
        ap.error("zadaj --client alebo --mc")

    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import merchant_api
    products = merchant_api.list_products(merchant_api.session(), mc)
    unique = len({(p.get("offerId") or "").lower() for p in products})
    print(f"# Konverzačné atribúty – Merchant Center {mc}\n")
    print(f"Beh {time.strftime('%Y-%m-%d')} · len čítanie · {len(products)} riadkov feedu, {unique} produktov\n")

    auto, manual = {}, {}
    if args.popularity:
        source = args.source or ("ga4" if ga4 else "ads")
        if source == "ga4" and not ga4:
            print("Účet nemá ga4_property; zadaj --ga4 alebo --source ads.")
            return 1
        if source == "ads" and not ads:
            print("Na predaje z Google Ads zadaj --ads (alebo --client).")
            return 1
        units, note = units_ga4(str(ga4), args.days, products) if source == "ga4" else units_ads(ads, args.days, login)
        ranks = popularity(products, units)
        for oid, value in ranks.items():
            auto.setdefault(oid, {})["popularity_rank"] = value
        print(f"## popularity_rank\n\nZdroj: {note}. Predaj za okno malo {len(ranks)} z {unique} produktov; ostatné "
              f"hodnotu nedostanú.")
        if len(ranks) < 20:
            print("Pri takom počte predaných produktov je poradie hrubé: zváž dlhšie okno (--days 90).")
        print()
    if args.variants:
        proposals, notes = variant_proposals(products)
        for oid, row in proposals.items():
            auto.setdefault(oid, {}).update(row)
        groups = len({p.get("productAttributes", {}).get("itemGroupId") for p in products
                      if p.get("offerId") in proposals})
        print(f"## Varianty (návrh na kontrolu)\n\nNávrh pre {len(proposals)} produktov v {groups} skupinách.")
        for n in notes[:20]:
            print(f"- {n}")
        if len(notes) > 20:
            print(f"- … a ďalších {len(notes) - 20}")
        print()
    if args.input:
        manual, dropped = build_manual(read_input(args.input), products)
        if args.check_links:
            for oid, row in manual.items():
                bad = [(u, check_link(u)) for u in row.get("document_link", "").split(",") if u]
                for url, why in bad:
                    if why:
                        dropped.append(f"{oid} · document_link: {url} ({why})")
                good = [u for u, why in bad if not why]
                if good:
                    row["document_link"] = ",".join(good)
                else:
                    row.pop("document_link", None)
                time.sleep(0.3)
        print(f"## Podklad {args.input}\n\nPrijaté hodnoty pre {sum(1 for r in manual.values() if r)} produktov, "
              f"vyradených riadkov {len(dropped)}.")
        for d in dropped[:40]:
            print(f"- vyradené: {d}")
        if len(dropped) > 40:
            print(f"- … a ďalších {len(dropped) - 40}")
        if not args.check_links and any("document_link" in r for r in manual.values()):
            print("PDF odkazy sa neotvárali; over ich s --check-links (typ súboru, veľkosť, dostupnosť).")
        print()

    rows = {oid: row for oid, row in merge(auto, manual).items() if row}
    if not rows:
        print("Nič na zápis: žiadny produkt nedostal hodnotu.")
        return 0
    today = time.strftime("%Y-%m-%d")
    out = Path(args.out) if args.out else (
        ROOT / "clients" / args.client / "reports" / "data" / f"{today}_{args.client}_konverzacne-atributy.csv"
        if args.client and (ROOT / "clients" / args.client).is_dir() else Path(f"konverzacne-atributy_{mc}.csv"))
    columns = write_csv(rows, out)
    shown = out.relative_to(ROOT) if out.is_absolute() and ROOT in out.parents else out
    print(f"## Výstup\n\n{len(rows)} produktov, stĺpce: id, {', '.join(columns)} → {shown}")
    for c in columns:
        print(f"- {c}: {sum(1 for r in rows.values() if c in r)} produktov")
    print("\nCSV je podklad pre hárok doplnkového feedu (stĺpec id + tieto atribúty; prázdna bunka nič nemení). "
          "Texty a návrh variantov najprv schváľ, potom prenes do Sheetu a pripoj podľa skillu "
          "google-ads-standard-shopping-campaigns, „Doplnkový feed v Google Sheets“.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

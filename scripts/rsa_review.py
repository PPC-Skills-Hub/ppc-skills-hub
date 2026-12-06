#!/usr/bin/env python3
"""
Nadpisy a popisy v RSA: čo Google zobrazuje a čo funguje (Google Ads)
=====================================================================

ÚČEL
    Vyhodnotí texty responzívnych reklám vo vyhľadávaní a dá podklad na písanie nových. Výstup má šesť častí:

      1. REKLAMY — prehľad: sila reklamy, počet nadpisov, koľko sa ich zobrazí naraz, piny, nadpisy, ktoré
         Google takmer nezobrazuje, a skupiny posolstva, ktoré v reklame chýbajú.
      2. SKUPINY POSOLSTVA — nadpisy označené skupinou (kľúčové slovo, značka, cena, dôvera…): aký podiel
         zobrazení im Google dáva a či majú inú mieru prekliku a konverzný pomer než ostatné nadpisy.
      3. FORMÁLNE VLASTNOSTI A SLOVÁ — to isté pre vlastnosti, ktoré sa dajú zistiť z textu (číslo, cena,
         percento, otázka, dĺžka, značka), a pre slová a dvojice slov, ktoré sa opakujú vo viacerých nadpisoch.
      4. NADPISY A POPISY PO REKLAMÁCH — každý text s podielom zobrazení a porovnaním so zvyškom reklamy.
      5. NA ČO SA POZRIEŤ — zoznam nadpisov na výmenu a nadpisov, ktoré sa od zvyšku líšia.
      6. POPISY — každý aktívny popis bežiacich reklám s dĺžkou; krátky (pod 80 z 90 znakov) necháva miesto
         nevyužité. Výzvu k akcii, dôvod vybrať si firmu a súvis s reklamnou skupinou posudzuje výklad
         (playbook), nie skript: texty sú v slovenčine, češtine aj maďarčine a pravidlo zo slov by klamalo.

    Skript LEN ČÍTA a v účte nič nemení. Počíta, nevykladá: čítanie výstupu je v
    `operations/playbooks/rsa-review-skill.md`.

AKO SA POROVNÁVA
    Report assetov pripíše každé zobrazenie a každý klik VŠETKÝM textom, ktoré boli v reklame naraz vidieť
    (dva až tri nadpisy, jeden až dva popisy). Z toho plynú tri veci:
      - Text sa porovnáva len s ostatnými textami TEJ ISTEJ reklamy v TEN ISTÝ deň (vrstvy reklama × deň,
        spojené Mantelovým–Haenszelovým pomerom). Rozdiel medzi reklamami, sezóna ani výmena textu uprostred
        okna sa tak do porovnania nedostanú.
      - Počty sa delia priemerným počtom textov na jedno zobrazenie reklamy, inak by sa jeden klik rátal
        trikrát a intervaly by boli falošne úzke.
      - Rozdiely medzi textami jednej reklamy sú z princípu stlmené (dobrý nadpis zdvihne preklik aj nadpisom,
        ktoré stáli vedľa neho). Čo vyjde ako rozdiel, je skôr podhodnotené; čo nevyjde, nemusí byť rovnaké.
    Viacnásobné porovnanie: v každej tabuľke sa verdikt opiera o Benjaminiho–Hochbergovu korekciu (najviac
    desatina označených rozdielov je v priemere falošná). Interval pri čísle je pre jeden riadok; riadok,
    ktorý by sám vyšiel, ale korekciou neprešiel, má verdikt „nedá sa odlíšiť (po korekcii)“.
    Skupiny a slová majú poistku navyše: rozdiel sa pripíše skupine, len ak ho nesie aspoň 5 nadpisov s dátami
    a aspoň tri štvrtiny z nich idú rovnakým smerom (počíta sa zvlášť pre preklik a zvlášť pre konverzie na
    klik). Inak je verdikt „málo nadpisov“ alebo „nejednotné“:
    rozdiel v dátach je, ale patrí konkrétnym textom, nie vlastnosti, ktorú majú spoločnú.
    Hlavná metrika je miera prekliku (dát je rádovo viac). Konverzie na klik sú poistka: text s vyšším
    preklikom a nižším konverzným pomerom priťahuje nesprávnych ľudí.

    Podiel zobrazení textu = jeho zobrazenia / zobrazenia reklamy odo dňa jeho prvého zobrazenia (aktívny text
    do konca okna, odstránený po svoje posledné zobrazenie).
    „Takmer sa nezobrazuje“ = aktívny nepripnutý text s podielom pod štvrtinou rovnomerného podielu.

SKUPINY POSOLSTVA
    Kódy: kw, znacka, vlastnost, prinos, cena, servis, dovera, urgencia, cta, ine. Vychádzajú z matíc skillu
    `google-ads-rsa-copywriting`; definície a pravidlá zaradenia sú v playbooku. Skupiny textov klienta sú
    v `operations/rsa-review/<klient>.csv` (stĺpce `text,skupina`). Čo ešte nie je zaradené, vypíše `tags`.
    Bez súboru sa časť 2 nepočíta, ostatné áno.

POUŽITIE
    python3 scripts/rsa_review.py report --client svetloshop
    python3 scripts/rsa_review.py report --client klimaservis --days 180 --ads 8
    python3 scripts/rsa_review.py tags --client svetloshop
    python3 scripts/rsa_review.py report --customer-id 1234567890 --login-customer-id 1234567890 --brand "pekarex"

    report | tags        report = vyhodnotenie; tags = nadpisy, ktoré ešte nemajú skupinu
    --client             klient z operations/daily-check-config.json
    --customer-id        ID účtu bez pomlčiek (účet mimo konfigurácie)
    --login-customer-id  MCC pre --customer-id (default: GOOGLE_ADS_CUSTOMER_ID = hlavné MCC)
    --brand              časti značky oddelené čiarkou (prepíše konfiguráciu)
    --tags-file          iný súbor so skupinami (default operations/rsa-review/<klient>.csv)
    --days               okno v dňoch do včerajška (default 90)
    --ads                koľko reklám vypísať v časti 4 (default 5, podľa zobrazení)
    --json               uložiť výsledok aj strojovo

NASTAVENIE
    Prihlasovacie údaje sa berú z premenných prostredia (viď CLAUDE.md):
    GOOGLE_ADS_CLIENT_ID, GOOGLE_ADS_CLIENT_SECRET,
    GOOGLE_ADS_REFRESH_TOKEN, GOOGLE_ADS_CUSTOMER_ID.

OBMEDZENIA
    - Google vyberá texty podľa toho, čo pri danom dopyte predpokladá. Podiel zobrazení je teda jeho voľba,
      nie náhodné rozdelenie, a porovnanie nie je experiment. Na dôkaz treba test (experiment s variantom reklamy).
    - Pozíciu nadpisu (1, 2, 3) report assetov nevracia. Pripnutý nadpis má takmer všetky zobrazenia reklamy
      a s ostatnými sa porovnať nedá.
    - Skupinu má len nadpis. Popis spája viac posolstiev naraz, preto sa popisy hodnotia len po jednom.
    - Slová sa neskloňujú dohromady („zľava“ a „zľavy“ sú dve slová). Slová preto čítaj ako podnet.
    - Nový text s pár dňami dát vyzerá ako „takmer sa nezobrazuje“. Pozri dátum prvého zobrazenia v --json.
    - Štítok výkonu assetu (Najlepší / Dobrý / Slabý) v ad_group_ad_asset_view Google pri RSA už nevracia
      (overené 13. 10. 2026). V ad.responsive_search_ad.headlines ho vracia, ale takmer všade ako PENDING
      (16. 10. 2026: použiteľný len v Svetloshop CZ), preto sa nevypisuje.
    - Sila reklamy (Ad strength) hodnotí úplnosť a rozmanitosť textov, nie výkon. Vypisuje sa ako stav reklamy.
    - Súboj reklám v jednej reklamnej skupine skript nerobí: 16. 10. 2026 nemala žiadna skupina sledovaných
      účtov dve bežiace RSA so zobrazeniami.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import json
import math
import os
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from statistics import NormalDist

from budget_advisor import cell, sk_num                                             # rovnaký priečinok
from ngram_search_terms import STOPWORDS, build_client, date_range, fold            # rovnaký priečinok
from search_structure import load_accounts, pct, share                              # rovnaký priečinok

ROOT = Path(__file__).resolve().parent.parent
TAGS_DIR = ROOT / "operations" / "rsa-review"

FAMILIES = {
    "kw": "Kľúčové slovo",
    "znacka": "Značka",
    "vlastnost": "Vlastnosť a ponuka",
    "prinos": "Prínos a výsledok",
    "cena": "Cena a zľava",
    "servis": "Doprava, servis, dostupnosť",
    "dovera": "Dôvera a dôkaz",
    "urgencia": "Naliehavosť a novinka",
    "cta": "Výzva k akcii",
    "ine": "Iné",
}
FIELDS = {"HEADLINE": "nadpis", "DESCRIPTION": "popis"}

FDR = 0.10                  # podiel falošných nálezov, ktorý pripúšťame medzi označenými rozdielmi
MIN_EXPECTED = 5            # menej očakávaných klikov (konverzií) v jednej zo skupín = málo dát
MIN_AD_IMPRESSIONS = 500    # pod týmto počtom zobrazení reklamy sa „takmer sa nezobrazuje“ neoznačuje
LOW_SHARE_FACTOR = 0.25     # podiel zobrazení pod štvrtinou rovnomerného = takmer sa nezobrazuje
MIN_PINNED_PER_POSITION = 3 # skill google-ads-rsa-copywriting, sekcia 6.3
NGRAM_MIN_TEXTS = 2         # slovo musí byť aspoň v dvoch rôznych nadpisoch
MIN_GROUP_HEADLINES = 5     # pod týmto počtom nadpisov s dátami sa rozdiel skupiny nezovšeobecňuje
CONSISTENT_SHARE = 0.75     # aspoň toľko nadpisov skupiny musí ísť smerom verdiktu, inak je skupina nejednotná
UNTAGGED_WARN_SHARE = 0.20  # nad týmto podielom nezaradených zobrazení je časť 2 neúplná
MAX_DESCRIPTION = 90        # limit Googlu pre popis
SHORT_DESCRIPTION = 80      # pod týmto počtom znakov popis necháva časť miesta nevyužitú
STRENGTH = {"EXCELLENT": "výborná", "GOOD": "dobrá", "AVERAGE": "priemerná", "POOR": "slabá",
            "PENDING": "čaká", "NO_ADS": "—", "UNKNOWN": "—", "UNSPECIFIED": "—"}

PRICE_RE = re.compile(r"\d\s*(€|eur|kč|kc|czk|ft|huf|zł|zl|pln|lei|ron)\b|\bod\s+\d", re.IGNORECASE)
ATTRIBUTES = {
    "obsahuje číslo": lambda text, brand: bool(re.search(r"\d", text)),
    "obsahuje cenu": lambda text, brand: bool(PRICE_RE.search(text)),
    "obsahuje percento": lambda text, brand: "%" in text,
    "otázka": lambda text, brand: "?" in text,
    "dynamické kľúčové slovo": lambda text, brand: "{keyword" in text.lower(),
    "obsahuje značku": lambda text, brand: any(b in fold(text) for b in brand),
    "krátky (do 15 znakov)": lambda text, brand: len(text) <= 15 and "{keyword" not in text.lower(),
    "dlhý (26 a viac znakov)": lambda text, brand: len(text) >= 26 and "{keyword" not in text.lower(),
}


# ---------- čítanie dát ----------

def pin_status(pins: dict[int, int]) -> str | None:
    """Piny nadpisov reklamy oproti skillu google-ads-rsa-copywriting, sekcie 6.3 a 6.5. pins = {pozícia: počet}.

    None = bez pinov alebo podľa pravidla (jedna pozícia, aspoň 3 nadpisy). "flag" = mimo pravidla (dve a viac
    pozícií, alebo menej než 3 nadpisy). "check" = presne 2 nadpisy len na pozícii 1: môže to byť zapísaná výnimka
    pre relevantnosť (6.5), skript log klienta nečíta, preto to len dá na overenie."""
    if not pins:
        return None
    if len(pins) >= 2:
        return "flag"
    (pos, count), = pins.items()
    if count >= MIN_PINNED_PER_POSITION:
        return None
    return "check" if pos == 1 and count == MIN_PINNED_PER_POSITION - 1 else "flag"


def fetch_ads(ga, customer_id: str, start: str, end: str, prefix: str | None) -> dict:
    """Responzívne reklamy Search kampaní s dennými zobrazeniami a klikmi. Kľúč (ad_group.id, ad.id):
    kampane experimentov majú reklamu s rovnakým ID v inej skupine."""
    ads = {}
    listing = """
        SELECT campaign.name, campaign.status, campaign.experiment_type, ad_group.id, ad_group.name,
               ad_group.status, ad_group_ad.ad.id, ad_group_ad.status, ad_group_ad.ad_strength
        FROM ad_group_ad
        WHERE campaign.advertising_channel_type = 'SEARCH'
          AND ad_group_ad.ad.type = 'RESPONSIVE_SEARCH_AD'
          AND ad_group_ad.status != 'REMOVED'
    """
    for row in ga.search(customer_id=customer_id, query=listing):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        ads[(row.ad_group.id, row.ad_group_ad.ad.id)] = {
            "campaign": row.campaign.name, "ad_group": row.ad_group.name, "ad_id": row.ad_group_ad.ad.id,
            "current": (row.campaign.status.name == "ENABLED" and row.campaign.experiment_type.name == "BASE"
                        and row.ad_group.status.name == "ENABLED" and row.ad_group_ad.status.name == "ENABLED"),
            "strength": row.ad_group_ad.ad_strength.name,
            "impressions": 0, "clicks": 0, "conv": 0.0, "days": defaultdict(int),
            "assets": {"HEADLINE": {}, "DESCRIPTION": {}},
        }
    daily = f"""
        SELECT ad_group.id, ad_group_ad.ad.id, segments.date,
               metrics.impressions, metrics.clicks, metrics.conversions
        FROM ad_group_ad
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type = 'SEARCH'
          AND ad_group_ad.ad.type = 'RESPONSIVE_SEARCH_AD'
          AND metrics.impressions > 0
    """
    for row in ga.search(customer_id=customer_id, query=daily):
        ad = ads.get((row.ad_group.id, row.ad_group_ad.ad.id))
        if not ad:
            continue
        ad["impressions"] += row.metrics.impressions
        ad["clicks"] += row.metrics.clicks
        ad["conv"] += row.metrics.conversions
        ad["days"][row.segments.date] += row.metrics.impressions
    return ads


def fetch_assets(ga, customer_id: str, start: str, end: str, ads: dict) -> None:
    """Nadpisy a popisy reklám: väzby (aj bez zobrazení) a denné metriky. Dopĺňa `ads` na mieste."""
    links = """
        SELECT ad_group.id, ad_group_ad.ad.id, asset.id, asset.text_asset.text,
               ad_group_ad_asset_view.field_type, ad_group_ad_asset_view.enabled,
               ad_group_ad_asset_view.pinned_field, ad_group_ad_asset_view.source
        FROM ad_group_ad_asset_view
        WHERE campaign.advertising_channel_type = 'SEARCH'
          AND ad_group_ad_asset_view.field_type IN ('HEADLINE', 'DESCRIPTION')
    """
    for row in ga.search(customer_id=customer_id, query=links):
        ad = ads.get((row.ad_group.id, row.ad_group_ad.ad.id))
        if not ad:
            continue
        view = row.ad_group_ad_asset_view
        pin = view.pinned_field.name
        ad["assets"][view.field_type.name][row.asset.id] = {
            "id": row.asset.id, "text": row.asset.text_asset.text, "enabled": bool(view.enabled),
            "pin": int(pin[-1]) if pin[-1:].isdigit() else None,
            "auto": view.source.name == "AUTOMATICALLY_CREATED",
            "impressions": 0, "clicks": 0, "conv": 0.0, "days": {},
        }
    daily = f"""
        SELECT ad_group.id, ad_group_ad.ad.id, asset.id, ad_group_ad_asset_view.field_type, segments.date,
               metrics.impressions, metrics.clicks, metrics.conversions
        FROM ad_group_ad_asset_view
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type = 'SEARCH'
          AND ad_group_ad_asset_view.field_type IN ('HEADLINE', 'DESCRIPTION')
          AND metrics.impressions > 0
    """
    for row in ga.search(customer_id=customer_id, query=daily):
        ad = ads.get((row.ad_group.id, row.ad_group_ad.ad.id))
        asset = ad and ad["assets"][row.ad_group_ad_asset_view.field_type.name].get(row.asset.id)
        if not asset:
            continue
        day = asset["days"].setdefault(row.segments.date, [0, 0, 0.0])
        day[0] += row.metrics.impressions
        day[1] += row.metrics.clicks
        day[2] += row.metrics.conversions
        asset["impressions"] += row.metrics.impressions
        asset["clicks"] += row.metrics.clicks
        asset["conv"] += row.metrics.conversions


def load_tags(path: Path) -> dict[str, str]:
    """Skupiny posolstva nadpisov: text -> kód. Neznámy kód je chyba, nie tiché preskočenie."""
    if not path.exists():
        return {}
    tags = {}
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            text, code = (row.get("text") or "").strip(), (row.get("skupina") or "").strip()
            if not text or not code:
                continue
            if code not in FAMILIES:
                raise SystemExit(f"{path}: neznáma skupina '{code}' pri texte '{text}'. "
                                 f"Povolené: {', '.join(FAMILIES)}.")
            tags[text] = code
    return tags


# ---------- výpočty ----------

def build_strata(ads: list[dict], field: str, member, metric: str) -> list[tuple]:
    """Vrstvy reklama × deň: (a, n1, b, n0) pre texty skupiny a pre ostatné texty tej istej reklamy v ten
    istý deň. Počty sú vydelené počtom textov na jedno zobrazenie (klik) reklamy. Metrika `ctr` = kliky zo
    zobrazení, `cvr` = konverzie z klikov."""
    strata = []
    for ad in ads:
        scale = ad["per_impression"][field] if metric == "ctr" else ad["per_click"][field]
        per_day = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
        for asset in ad["assets"][field].values():
            offset = 0 if member(ad, asset) else 2
            for day, (impressions, clicks, conv) in asset["days"].items():
                hits, base = (clicks, impressions) if metric == "ctr" else (min(conv, clicks), clicks)
                per_day[day][offset] += hits
                per_day[day][offset + 1] += base
        strata.extend((a / scale, n1 / scale, b / scale, n0 / scale)
                      for a, n1, b, n0 in per_day.values() if n1 > 0 and n0 > 0)
    return strata


def contrast(strata: list[tuple]) -> dict | None:
    """Mantelov–Haenszelov pomer mier naprieč vrstvami s Greenlandovým–Robinsovým rozptylom.
    None = skupina nemá s čím porovnať. `enough` False = málo dát na záver."""
    if not strata:
        return None
    hits1, base1 = sum(s[0] for s in strata), sum(s[1] for s in strata)
    hits0, base0 = sum(s[2] for s in strata), sum(s[3] for s in strata)
    rate = (hits1 + hits0) / (base1 + base0)
    result = {"enough": False, "base": base1, "hits": hits1}
    if rate <= 0 or rate >= 1 or base1 * rate < MIN_EXPECTED or base0 * rate < MIN_EXPECTED:
        return result
    num = sum(a * n0 / (n1 + n0) for a, n1, b, n0 in strata)
    den = sum(b * n1 / (n1 + n0) for a, n1, b, n0 in strata)
    if den <= 0:
        return result
    result["enough"] = True
    if num <= 0:
        # Skupina bez jediného zásahu: aká je šanca na nulu pri miere ostatných textov.
        result.update(ratio=0.0, low=None, high=None, p=min(1.0, 2 * (1 - hits0 / base0) ** base1))
        return result
    variance = sum((n1 * n0 * (a + b) - a * b * (n1 + n0)) / (n1 + n0) ** 2 for a, n1, b, n0 in strata) / (num * den)
    ratio, se = num / den, math.sqrt(max(variance, 0.0))
    if se == 0:
        return {"enough": False, "base": base1, "hits": hits1}
    z = math.log(ratio) / se
    result.update(ratio=ratio, low=ratio * math.exp(-1.96 * se), high=ratio * math.exp(1.96 * se),
                  p=2 * (1 - NormalDist().cdf(abs(z))))
    return result


def adjust(tests: list[dict | None]) -> None:
    """Benjaminiho–Hochbergova korekcia v rámci jednej tabuľky: doplní q a verdikt."""
    valid = sorted((t for t in tests if t and t["enough"]), key=lambda t: t["p"])
    q = 1.0
    for rank in range(len(valid), 0, -1):
        q = min(q, valid[rank - 1]["p"] * len(valid) / rank)
        valid[rank - 1]["q"] = q
    for t in tests:
        if not t:
            continue
        if not t["enough"]:
            t["verdict"] = "málo dát"
        elif t["q"] <= FDR:
            t["verdict"] = "vyšší" if t["ratio"] > 1 else "nižší"
        elif t["p"] <= 0.05:
            t["verdict"] = "nedá sa odlíšiť (po korekcii)"
        else:
            t["verdict"] = "nedá sa odlíšiť"


def guard_groups(rows: list[dict]) -> None:
    """Poistka pri skupinách: rozdiel, ktorý stojí na pár nadpisoch alebo v ktorom nadpisy idú oboma smermi,
    je vlastnosť tých textov, nie skupiny. Verdikt sa podľa toho upraví."""
    for row in rows:
        for metric in ("ctr", "cvr"):
            test = row[metric]
            if not test or test.get("verdict") not in ("vyšší", "nižší"):
                continue
            # Smer nadpisov sa ráta v tej istej metrike ako verdikt: nižší preklik s lepším konverzným pomerom
            # je bežná kombinácia, počty z prekliku by pri konverziách dali opačný záver.
            below, above = (row["below"], row["above"]) if metric == "ctr" else (row["cvr_below"], row["cvr_above"])
            placed = below + above
            same = above if test["verdict"] == "vyšší" else below
            if placed < MIN_GROUP_HEADLINES:
                test["verdict"] += ", málo nadpisov"
            elif same / placed < CONSISTENT_SHARE:
                test["verdict"] = "nejednotné"


def directions(members: list, metric: str) -> tuple[int, int]:
    """Koľko nadpisov skupiny s dostatkom dát je v danej metrike pod a koľko nad zvyškom svojej reklamy."""
    tests = [a[metric] for _, a in members if a.get(metric) and a[metric]["enough"]]
    return sum(1 for t in tests if t["ratio"] < 1), sum(1 for t in tests if t["ratio"] > 1)


def test_text(t: dict | None) -> str:
    if not t:
        return "—"
    if not t["enough"]:
        return "málo dát"
    if t["low"] is None:
        return f"0× {t['verdict']}"
    return f"{sk_num(t['ratio'], 2)}× ({sk_num(t['low'], 2)}–{sk_num(t['high'], 2)}) {t['verdict']}"


def grams(text: str) -> set[str]:
    """Slová a dvojice slov nadpisu bez diakritiky. Nadpis s dynamickým kľúčovým slovom nemá pevný text."""
    if "{keyword" in text.lower():
        return set()
    tokens = fold(text).split()
    words = {t for t in tokens if t not in STOPWORDS and len(t) >= 3 and not t.isdigit()}
    return words | {" ".join(tokens[i:i + 2]) for i in range(len(tokens) - 1)}


def description_rows(ads: list[dict]) -> list[dict]:
    """Aktívne popisy bežiacich reklám zlúčené podľa textu (ten istý popis vo viacerých reklámach je jeden riadok).

    Dĺžka sa pri dynamickom vkladaní ({KeyWord:…}) nehodnotí, skutočný text závisí od dopytu.
    """
    rows: dict[str, dict] = {}
    for ad in ads:
        if not ad["current"]:
            continue
        for a in ad["assets"]["DESCRIPTION"].values():
            if not a["enabled"]:
                continue
            text = a["text"].strip()
            row = rows.setdefault(text, {"text": text, "chars": len(text), "dki": "{" in text,
                                         "ads": [], "impressions": 0, "clicks": 0})
            row["ads"].append(f"{ad['campaign']} / {ad['ad_group']}")
            row["impressions"] += a["impressions"]
            row["clicks"] += a["clicks"]
    for row in rows.values():
        row["short"] = not row["dki"] and row["chars"] < SHORT_DESCRIPTION
    return sorted(rows.values(), key=lambda r: (-r["impressions"], r["text"]))


def analyze(account: dict, days: int, tags: dict[str, str]) -> dict:
    ga = build_client(account.get("login_customer_id") or os.environ["GOOGLE_ADS_CUSTOMER_ID"]) \
        .get_service("GoogleAdsService")
    customer_id = account["customer_id"]
    customer = next(iter(ga.search(
        customer_id=customer_id,
        query="SELECT customer.currency_code, customer.descriptive_name FROM customer"))).customer
    start, end = date_range(days)
    brand = sorted({fold(b) for b in account.get("brand") or [] if fold(b)})

    ads = fetch_ads(ga, customer_id, start, end, account.get("campaign_prefix"))
    fetch_assets(ga, customer_id, start, end, ads)
    # Do vyhodnotenia ide reklama so zobrazeniami v okne alebo reklama, ktorá práve beží.
    ads = {key: ad for key, ad in ads.items() if ad["impressions"] or ad["current"]}

    for ad in ads.values():
        ad["per_impression"], ad["per_click"] = {}, {}
        for field, assets in ad["assets"].items():
            shown = sum(a["impressions"] for a in assets.values())
            clicked = sum(a["clicks"] for a in assets.values())
            ad["per_impression"][field] = max(shown / ad["impressions"], 1.0) if ad["impressions"] else 1.0
            ad["per_click"][field] = max(clicked / ad["clicks"], 1.0) if ad["clicks"] else 1.0
            active = [a for a in assets.values() if a["enabled"]] if ad["current"] else \
                [a for a in assets.values() if a["impressions"]]
            even = ad["per_impression"][field] / len(active) if active else None
            for asset in assets.values():
                asset["family"] = tags.get(asset["text"].strip()) if field == "HEADLINE" else None
                asset["attrs"] = {name for name, rule in ATTRIBUTES.items() if rule(asset["text"], brand)}
                asset["grams"] = grams(asset["text"]) if field == "HEADLINE" else set()
                asset["first_day"] = min(asset["days"]) if asset["days"] else None
                asset["last_day"] = max(asset["days"]) if asset["days"] else None
                # Aktívny text sa meria až do konca okna: ak ho Google prestal zobrazovať, má to byť vidieť.
                until = end if ad["current"] and asset["enabled"] else asset["last_day"]
                live = sum(n for day, n in ad["days"].items()
                           if asset["days"] and asset["first_day"] <= day <= until)
                asset["share"] = min(asset["impressions"] / live, 1.0) if live else (0.0 if ad["impressions"] else None)
                asset["rarely"] = bool(
                    ad["current"] and asset["enabled"] and asset["pin"] is None and even
                    and ad["impressions"] >= MIN_AD_IMPRESSIONS and asset["share"] is not None
                    and asset["share"] < LOW_SHARE_FACTOR * even)
        heads = ad["assets"]["HEADLINE"]
        pins = defaultdict(int)
        for a in heads.values():
            if a["enabled"] and a["pin"]:
                pins[a["pin"]] += 1
        ad["pins"] = dict(sorted(pins.items()))
        ad["pin_status"] = pin_status(ad["pins"])
        ad["pin_flag"] = ad["pin_status"] == "flag"
        present = {a["family"] for a in heads.values() if a["enabled"] and a["family"]}
        ad["missing"] = [code for code in FAMILIES if code != "ine" and code not in present] if tags else None

    ad_list = sorted(ads.values(), key=lambda ad: -ad["impressions"])
    heads = [(ad, a) for ad in ad_list for a in ad["assets"]["HEADLINE"].values()]
    head_impressions = sum(a["impressions"] for _, a in heads)

    # --- texty po reklamách (časť 4): každý text oproti ostatným textom svojej reklamy ---
    for field in FIELDS:
        tests = {"ctr": [], "cvr": []}
        for ad in ad_list:
            for asset in ad["assets"][field].values():
                for metric in ("ctr", "cvr"):
                    if asset["pin"] is not None or not asset["impressions"]:
                        asset[metric] = None   # pripnutý text má takmer všetky zobrazenia, nie je s čím porovnať
                        continue
                    asset[metric] = contrast(build_strata(
                        [ad], field, lambda _, other, target=asset: other is target, metric))
                    tests[metric].append(asset[metric])
        for metric in ("ctr", "cvr"):
            adjust(tests[metric])

    def measure(field: str, member) -> dict:
        return {"ctr": contrast(build_strata(ad_list, field, member, "ctr")),
                "cvr": contrast(build_strata(ad_list, field, member, "cvr"))}

    def group_row(label: str, members: list, member) -> dict:
        shown = [(ad, a) for ad, a in members if a["impressions"]]
        best = max(shown, key=lambda pair: pair[1]["impressions"])[1]["text"] if shown else None
        below, above = directions(members, "ctr")
        cvr_below, cvr_above = directions(members, "cvr")
        return {"label": label, "texts": len({a["text"] for _, a in members}),
                "ads": len({id(ad) for ad, a in members}),
                "below": below, "above": above, "cvr_below": cvr_below, "cvr_above": cvr_above,
                "impressions": sum(a["impressions"] for _, a in members),
                "clicks": sum(a["clicks"] for _, a in members), "example": best,
                **measure("HEADLINE", member)}

    # --- 2. skupiny posolstva ---
    families = []
    for code, label in FAMILIES.items():
        members = [(ad, a) for ad, a in heads if a["family"] == code]
        if members:
            families.append({"code": code, **group_row(label, members, lambda ad, a, c=code: a["family"] == c)})
    untagged = [(ad, a) for ad, a in heads
                if not a["family"] and (a["impressions"] or (a["enabled"] and ad["current"]))]
    untagged_share = share(sum(a["impressions"] for _, a in untagged), head_impressions)
    for metric in ("ctr", "cvr"):
        adjust([f[metric] for f in families])
    guard_groups(families)

    # --- 3. formálne vlastnosti a slová ---
    attributes = []
    for name in ATTRIBUTES:
        members = [(ad, a) for ad, a in heads if name in a["attrs"]]
        if members:
            attributes.append(group_row(name, members, lambda ad, a, n=name: n in a["attrs"]))
    texts_with = defaultdict(set)
    for _, a in heads:
        if a["impressions"]:
            for gram in a["grams"]:
                texts_with[gram].add(a["text"])
    # Slová, ktoré sa zobrazovali v tých istých nadpisoch („tichý“, „chod“, „tichý chod“), sú jedno zistenie.
    by_members = {}
    for gram, texts in texts_with.items():
        if len(texts) >= NGRAM_MIN_TEXTS:
            signature = frozenset(id(a) for _, a in heads if a["impressions"] and gram in a["grams"])
            kept = by_members.get(signature)
            if kept is None or (len(gram), kept) > (len(kept), gram):
                by_members[signature] = gram
    words = []
    for gram in by_members.values():
        members = [(ad, a) for ad, a in heads if gram in a["grams"]]
        row = group_row(gram, members, lambda ad, a, g=gram: g in a["grams"])
        if row["ctr"] and row["ctr"]["enough"]:
            words.append(row)
    for metric in ("ctr", "cvr"):
        adjust([row[metric] for row in attributes + words])
    guard_groups(attributes + words)

    for ad in ad_list:
        ad["days"] = dict(ad["days"])
        for assets in ad["assets"].values():
            for asset in assets.values():
                asset["attrs"], asset["grams"] = sorted(asset["attrs"]), sorted(asset["grams"])
    return {"client": account.get("client"), "name": account.get("name") or customer.descriptive_name,
            "customer_id": customer_id, "currency": customer.currency_code, "run": date.today().isoformat(),
            "window": [start, end], "days": days, "brand": brand, "tagged": bool(tags),
            "ads": ad_list, "families": families, "untagged_share": untagged_share,
            "untagged_texts": len({a["text"] for _, a in untagged}),
            "attributes": attributes, "words": words, "descriptions": description_rows(ad_list)}


# ---------- výpis ----------

def ad_name(ad: dict) -> str:
    return cell(f"{ad['campaign']} / {ad['ad_group']}") + ("" if ad["current"] else " (nebeží)")


def group_table(rows: list[dict], first: str, total_impressions: int) -> None:
    print(f"| {first} | Nadpisov | V reklamách | Podiel zobrazení | Preklik oproti ostatným | Nadpisov pod / nad "
          f"zvyškom reklamy (preklik) | Konverzie na klik oproti ostatným | Nadpisov pod / nad (konverzie) "
          f"| Najčastejší príklad |")
    print("|---|---:|---:|---:|---|---:|---|---:|---|")
    for row in rows:
        print(f"| {cell(row['label'])} | {row['texts']} | {row['ads']} "
              f"| {pct(share(row['impressions'], total_impressions))} | {test_text(row['ctr'])} "
              f"| {row['below']} / {row['above']} | {test_text(row['cvr'])} "
              f"| {row['cvr_below']} / {row['cvr_above']} | {cell(row['example'] or '—')} |")


def print_report(r: dict, detail_ads: int) -> None:
    ads = r["ads"]
    shown = [ad for ad in ads if ad["impressions"]]
    print(f"# {r['name']} — nadpisy a popisy v RSA\n")
    if not shown:
        print(f"V okne {r['window'][0]} až {r['window'][1]} nemá účet žiadnu responzívnu reklamu so zobrazeniami.")
        return
    impressions, clicks = sum(ad["impressions"] for ad in shown), sum(ad["clicks"] for ad in shown)
    head_impressions = sum(a["impressions"] for ad in ads for a in ad["assets"]["HEADLINE"].values())
    print(f"Beh {r['run']} · okno {r['window'][0]} až {r['window'][1]} ({r['days']} dní) · reklám so zobrazeniami "
          f"{len(shown)} · {sk_num(impressions)} zobrazení, {sk_num(clicks)} klikov · značka: "
          f"{', '.join(r['brand']) if r['brand'] else 'nezadaná'}")
    print(f"Každé zobrazenie a klik reklamy sa ráta pri všetkých textoch, ktoré boli naraz vidieť (v priemere "
          f"{sk_num(head_impressions / impressions, 1)} nadpisu). Porovnania sú preto len v rámci reklamy a dňa, "
          f"intervaly sú o to širšie a rozdiely sú z princípu stlmené. Skript v účte nič nemení.")

    # --- 1 ---
    print("\n## 1. Reklamy\n")
    print("| Kampaň / skupina | Zobrazenia | Kliky | Preklik | Konv. | Sila reklamy | Nadpisov / popisov aktívnych "
          "| Nadpisov na zobrazenie | Piny | Takmer nezobrazované | Chýbajúce skupiny |")
    print("|---|---:|---:|---:|---:|---|---:|---:|---|---:|---|")
    for ad in ads:
        heads = ad["assets"]["HEADLINE"].values()
        active = sum(1 for a in heads if a["enabled"])
        descriptions = sum(1 for a in ad["assets"]["DESCRIPTION"].values() if a["enabled"])
        pins = ", ".join(f"poz. {pos}: {count}" for pos, count in ad["pins"].items()) or "—"
        if ad["pin_flag"]:
            pins += " ⚠️"
        elif ad["pin_status"] == "check":
            pins += " ❓"
        rarely = sum(1 for a in heads if a["rarely"])
        missing = "—" if ad["missing"] is None else (", ".join(FAMILIES[c] for c in ad["missing"]) or "žiadne")
        print(f"| {ad_name(ad)} | {sk_num(ad['impressions'])} | {sk_num(ad['clicks'])} "
              f"| {pct(share(ad['clicks'], ad['impressions']), 1)} | {sk_num(ad['conv'], 1)} "
              f"| {STRENGTH.get(ad.get('strength'), '—')} | {active} / {descriptions} "
              f"| {sk_num(ad['per_impression']['HEADLINE'], 1) if ad['impressions'] else '—'} | {pins} "
              f"| {rarely if ad['current'] and ad['impressions'] >= MIN_AD_IMPRESSIONS else '—'} | {missing} |")
    print(f"\n⚠️ pri pinoch: pripnuté sú dve a viac pozícií, alebo je na pozícii menej než "
          f"{MIN_PINNED_PER_POSITION} nadpisy. ❓ = 2 nadpisy len na pozícii 1: výnimka pre relevantnosť (skill RSA 6.5), "
          f"ak je dôvod v logu klienta, inak nález. „Takmer nezobrazované“ sa počíta len pri bežiacej reklame s aspoň "
          f"{MIN_AD_IMPRESSIONS} zobrazeniami. Sila reklamy je hodnotenie Googlu za úplnosť a rozmanitosť textov, "
          f"nie za výkon.")

    # --- 2 ---
    print("\n## 2. Skupiny posolstva (nadpisy)\n")
    if not r["tagged"]:
        print("Nadpisy klienta nemajú priradené skupiny. Zoznam na zaradenie: `python3 scripts/rsa_review.py tags`, "
              "pravidlá sú v `operations/playbooks/rsa-review-skill.md`.")
    else:
        group_table(r["families"], "Skupina", head_impressions)
        if r["untagged_texts"]:
            warn = " ⚠️ Časť 2 je neúplná, doplň skupiny." if (r["untagged_share"] or 0) > UNTAGGED_WARN_SHARE else ""
            print(f"\nBez skupiny: {r['untagged_texts']} nadpisov, {pct(r['untagged_share'])} zobrazení nadpisov "
                  f"(`tags` ich vypíše).{warn}")
        print(f"\nPodiel zobrazení je voľba Googlu, nie náhodné rozdelenie. Verdikt hovorí, či sa skupina líši od "
              f"ostatných nadpisov tých istých reklám; neznamená, že výmena textu rozdiel prinesie. „Málo nadpisov“ = "
              f"rozdiel stojí na menej než {MIN_GROUP_HEADLINES} nadpisoch s dátami, je to vlastnosť tých textov, nie "
              f"skupiny. „Nejednotné“ = nadpisy skupiny idú oboma smermi.")

    # --- 3 ---
    print("\n## 3. Formálne vlastnosti a slová (nadpisy)\n")
    if r["attributes"]:
        group_table(r["attributes"], "Vlastnosť", head_impressions)
    marked = [w for w in r["words"] if w["ctr"]["verdict"].startswith(("vyšší", "nižší"))
              or (w["cvr"] and w["cvr"].get("verdict", "").startswith(("vyšší", "nižší")))]
    print(f"\nSlová a dvojice slov aspoň v {NGRAM_MIN_TEXTS} nadpisoch s dostatkom dát: {len(r['words'])}. "
          f"S rozdielom po korekcii: {len(marked)}.")
    if marked:
        print()
        group_table(sorted(marked, key=lambda w: -w["impressions"]), "Slovo", head_impressions)

    # --- 4 ---
    print("\n## 4. Texty po reklamách\n")
    print(f"Reklamy s najviac zobrazeniami (vypísané: {min(detail_ads, len(shown))} z {len(shown)}). Podiel "
          f"zobrazení = v koľkých zobrazeniach reklamy bol text vidieť, počítané odo dňa jeho prvého zobrazenia. "
          f"Porovnanie je so zvyšnými textami tej istej reklamy.")
    for ad in shown[:detail_ads]:
        print(f"\n### {ad_name(ad)}\n")
        print(f"{sk_num(ad['impressions'])} zobrazení · {sk_num(ad['clicks'])} klikov · preklik "
              f"{pct(share(ad['clicks'], ad['impressions']), 1)} · {sk_num(ad['conv'], 1)} konv.\n")
        for field, noun in FIELDS.items():
            assets = sorted(ad["assets"][field].values(), key=lambda a: (-a["impressions"], not a["enabled"]))
            assets = [a for a in assets if a["impressions"] or a["enabled"]]
            if not assets:
                continue
            family_head = " Skupina |" if field == "HEADLINE" else ""
            print(f"| {noun.capitalize()} |{family_head} Podiel zobrazení | Zobrazenia | Preklik "
                  f"| Preklik oproti ostatným | Konv. | Stav |")
            print(f"|---|{'---|' if field == 'HEADLINE' else ''}---:|---:|---:|---|---:|---|")
            for a in assets:
                state = []
                if a["pin"]:
                    state.append(f"pin {a['pin']}")
                if not a["enabled"]:
                    state.append("odstránený")
                elif not a["impressions"]:
                    state.append("bez zobrazení")
                elif a["rarely"]:
                    state.append("takmer sa nezobrazuje")
                if a["auto"]:
                    state.append("vytvoril Google")
                family = f" {FAMILIES.get(a['family'], '—')} |" if field == "HEADLINE" else ""
                print(f"| {cell(a['text'])} |{family} {pct(a['share'])} | {sk_num(a['impressions'])} "
                      f"| {pct(share(a['clicks'], a['impressions']), 1)} | {test_text(a['ctr'])} "
                      f"| {sk_num(a['conv'], 1)} | {', '.join(state) or '—'} |")
            print()
    if len(shown) > detail_ads:
        print(f"Ďalších {len(shown) - detail_ads} reklám je v --json (alebo zvýš --ads).")

    # --- 5 ---
    print("\n## 5. Na čo sa pozrieť\n")
    rarely = [(ad, a) for ad in ads for a in ad["assets"]["HEADLINE"].values() if a["rarely"]]
    differ = [(ad, a, field) for ad in ads for field in FIELDS for a in ad["assets"][field].values()
              if a["enabled"] and ad["current"] and a.get("ctr") and a["ctr"]["verdict"] in ("vyšší", "nižší")]
    pinned = [ad for ad in ads if ad["current"] and ad["pin_flag"]]
    pin_check = [ad for ad in ads if ad["current"] and ad["pin_status"] == "check"]
    if not (rarely or differ or pinned or pin_check):
        print("Nič nevyčnieva: žiadny text sa od zvyšku svojej reklamy neodlišuje a všetky sa zobrazujú.")
    if rarely:
        print("**Nadpisy, ktoré Google takmer nezobrazuje** (zaberajú miesto v reklame; kandidáti na výmenu):\n")
        by_ad = defaultdict(list)
        for ad, a in sorted(rarely, key=lambda pair: pair[1]["share"]):
            by_ad[ad_name(ad)].append(f"„{a['text']}“ ({pct(a['share'])})")
        for name, texts in by_ad.items():
            print(f"- {name}: {', '.join(texts)}")
        print()
    if differ:
        print("**Texty, ktoré sa líšia od zvyšku svojej reklamy** (po korekcii):\n")
        print("| Text | Typ | Reklama | Podiel zobrazení | Preklik oproti ostatným | Konverzie na klik oproti ostatným |")
        print("|---|---|---|---:|---|---|")
        for ad, a, field in sorted(differ, key=lambda item: item[1]["ctr"]["ratio"]):
            print(f"| {cell(a['text'])} | {FIELDS[field]} | {ad_name(ad)} | {pct(a['share'])} "
                  f"| {test_text(a['ctr'])} | {test_text(a['cvr'])} |")
        print()
    if pinned:
        print("**Reklamy s pinmi mimo pravidiel** (skill `google-ads-rsa-copywriting`, sekcia 6):\n")
        # Rovnaký vzorec vo viacerých reklamách býva zdedené nastavenie, nie rozhodnutie; preto po vzorcoch.
        patterns = defaultdict(list)
        for ad in pinned:
            patterns[", ".join(f"pozícia {pos}: {count} ks" for pos, count in ad["pins"].items())].append(ad)
        running = sum(1 for ad in ads if ad["current"])
        for pattern, group in patterns.items():
            names = "; ".join(ad_name(ad) for ad in group[:3]) + (f" a ďalších {len(group) - 3}" if len(group) > 3 else "")
            print(f"- {pattern} — {len(group)} z {running} bežiacich reklám: {names}")
    if pin_check:
        print("\n**Dva nadpisy na pozícii 1** (na overenie, nie porušenie): skill RSA 6.5 ich pripúšťa pri pine kvôli "
              "relevantnosti, keď skupina má dve hlavné slová a variant neexistuje. Je dôvod v `clients/<klient>/log.md`? "
              "Áno = v poriadku, nie = doplniť tretí nadpis ako variant hlavného slova.\n")
        names = "; ".join(ad_name(ad) for ad in pin_check[:5]) + (f" a ďalších {len(pin_check) - 5}" if len(pin_check) > 5 else "")
        print(f"- {len(pin_check)} bežiacich reklám: {names}")

    # --- 6 ---
    rows = r.get("descriptions") or []
    print("\n## 6. Popisy bežiacich reklám\n")
    if not rows:
        print("Žiadna bežiaca reklama nemá aktívny popis.")
        return
    short = [row for row in rows if row["short"]]
    print(f"Popis má najviac {MAX_DESCRIPTION} znakov. Pod {SHORT_DESCRIPTION} necháva časť miesta nevyužitú. "
          f"Krátkych: {len(short)} z {len(rows)}. Ten istý text vo viacerých reklamách je jeden riadok. Výzvu "
          f"k akcii, dôvod vybrať si firmu a súvis s reklamnou skupinou posudzuje výklad podľa playbooku.\n")
    print("| Popis | Znakov | Reklám | Zobrazenia | Preklik | Stav | Reklama (príklad) |")
    print("|---|---:|---:|---:|---:|---|---|")
    for row in rows:
        state = "krátky" if row["short"] else ("dynamický text" if row["dki"] else "—")
        print(f"| {cell(row['text'])} | {row['chars']} | {len(row['ads'])} | {sk_num(row['impressions'])} "
              f"| {pct(share(row['clicks'], row['impressions']), 1)} | {state} | {cell(row['ads'][0])} |")


def print_tags(r: dict, path: Path) -> None:
    """Nadpisy bez skupiny, od najzobrazovanejšieho. Podklad na doplnenie súboru so skupinami."""
    todo = {}
    for ad in r["ads"]:
        for a in ad["assets"]["HEADLINE"].values():
            if a["family"] or not (a["impressions"] or (a["enabled"] and ad["current"])):
                continue
            item = todo.setdefault(a["text"], {"impressions": 0, "where": ad["ad_group"], "active": False})
            item["impressions"] += a["impressions"]
            item["active"] = item["active"] or (a["enabled"] and ad["current"])
    print(f"# {r['name']} — nadpisy bez skupiny posolstva\n")
    print(f"Súbor: `{path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}` (stĺpce `text,skupina`). "
          f"Kódy: " + ", ".join(f"`{code}` {label}" for code, label in FAMILIES.items()) + ".")
    print("Pravidlá zaradenia: `operations/playbooks/rsa-review-skill.md`.\n")
    if not todo:
        print("Všetky nadpisy so zobrazeniami a všetky aktívne nadpisy skupinu majú.")
        return
    print("| Nadpis | Zobrazenia | Aktívny | Reklamná skupina (príklad) |")
    print("|---|---:|---|---|")
    for text, item in sorted(todo.items(), key=lambda kv: -kv[1]["impressions"]):
        print(f"| {cell(text)} | {sk_num(item['impressions'])} | {'áno' if item['active'] else 'nie'} "
              f"| {cell(item['where'])} |")
    print(f"\nSpolu {len(todo)} nadpisov.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Nadpisy a popisy v RSA (Google Ads)")
    parser.add_argument("mode", choices=["report", "tags"])
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--client")
    target.add_argument("--customer-id")
    parser.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    parser.add_argument("--brand", help="časti značky oddelené čiarkou")
    parser.add_argument("--tags-file")
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--ads", type=int, default=5)
    parser.add_argument("--json")
    args = parser.parse_args()

    if args.client:
        accounts = [a for a in load_accounts() if a["client"] == args.client]
        if not accounts:
            print(f"Klient '{args.client}' nie je v konfigurácii.")
            return 1
        account = accounts[0]
    else:
        account = {"customer_id": args.customer_id.replace("-", ""), "login_customer_id": args.login_customer_id}
    if args.brand:
        account["brand"] = [b.strip() for b in args.brand.split(",") if b.strip()]
    if args.tags_file:
        tags_path = Path(args.tags_file)
    elif args.client:
        tags_path = TAGS_DIR / f"{args.client}.csv"
    else:
        tags_path = None
    if args.mode == "tags" and tags_path is None:
        print("Pri --customer-id zadaj --tags-file, kam sa majú skupiny zapísať.")
        return 1

    result = analyze(account, args.days, load_tags(tags_path) if tags_path else {})
    if args.mode == "tags":
        print_tags(result, tags_path)
    else:
        print_report(result, args.ads)
    if args.json:
        Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

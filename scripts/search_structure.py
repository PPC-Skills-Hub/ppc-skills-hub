#!/usr/bin/env python3
"""
Štruktúra dopytu: presná zhoda, voľná zhoda, AI Max, Shopping a PMax (Google Ads)
=================================================================================

ÚČEL
    Povie, odkiaľ v účte prichádza dopyt z vyhľadávania a čo za ním je. Výstup má štyri časti:

      1. ODKIAĽ PRICHÁDZA DOPYT — náklady a konverzie podľa zdroja: kľúčové slová so značkou, slová v presnej,
         frázovej a voľnej zhode, dopyty bez kľúčového slova (dynamické reklamy, AI Max), Shopping a PMax.
         Metriky sú ÚPLNÉ, teda aj z dopytov, ktoré report vyhľadávacích výrazov skrýva. Pri každom zdroji je
         podiel viditeľných dopytov a podiel značky vo viditeľných dopytoch.
      2. AKO ĎALEKO SÚ DOPYTY OD SLOV (Search) — typ zhody slova × to, ako sa dopyt so slovom zhodoval
         (totožný, blízky variant, obsahuje slovo, voľná súvislosť, AI Max). Len z viditeľných dopytov
         a po kampaniach, aby sa neporovnával jeden sortiment s druhým.
      3. KONCENTRÁCIA — či konverzie nesie pár dopytov, alebo stovky drobných, a ktoré dopyty to sú.
      4. PREKRYV — dopyty, ktoré obsluhuje viac zdrojov naraz (Search, Shopping, PMax), a čo v ktorom stoja.
         Pri PMax aj to, aká časť jeho nákladov vo vyhľadávaní ide cez reklamy s produktovými dátami (formát
         ako Shopping) a aká cez textové: len textové súťažia so Search o to isté miesto.
      5. KĽÚČOVÉ SLOVÁ (Search) — kandidáti na presnú zhodu: frázové alebo voľné slovo, ktoré za okno nazbieralo
         aspoň 5 konverzií na každých 30 dní, je najviac o 30 % drahšie ako kampaň a nemá v kampani presné
         dvojča (tie isté slová bez ohľadu na poradie, diakritiku a predložky). Slová s nízkou hľadanosťou
         (Google ich takmer nezobrazuje, `RARELY_SERVED`) po kampaniach a či ich kryje iné bežiace slovo.
         To isté slovo aktívne vo viacerých Search kampaniach (text bez diakritiky, ľubovoľný typ zhody) s tým,
         ktorá kampaň ho reálne obsluhuje. Nálezom je len pri kampaniach s rovnakou cielenou oblasťou; kampane
         rozdelené podľa oblasti (iné polohy alebo okruhy) sú zámer.

    Skript LEN ČÍTA a v účte nič nemení. Počíta, nevykladá: čítanie výstupu je v
    `operations/playbooks/search-structure-skill.md`.

METÓDY
    Konverzný pomer oproti zvyšku
        Pri každom zdroji pomer jeho konverzného pomeru ku konverznému pomeru ostatných zdrojov s intervalom
        spoľahlivosti. Interval je prísnejší o počet porovnaní naraz (Bonferroni), aby z ôsmich riadkov
        nevyšiel „víťaz“ náhodou. Riadok s nulou konverzií sa hodnotí prahom kliknutí n_min z
        `operations/frameworks/core-ppc-reasoning.md` (sekcia 4), tiež sprísneným o počet porovnaní.
        Verdikt „nedá sa odlíšiť“ je plnohodnotný výsledok: rozdiel je v medziach náhody.
        Verdikt „vyšší“ alebo „nižší“ hovorí, že rozdiel nie je náhoda, nie že ho spôsobil typ zhody: zdroje
        sa líšia aj sortimentom a kampaňou. Porovnanie v rámci jednej kampane je v časti 2.
    Cramérovo V a test χ²
        Jedno číslo 0 až 1: ako silno súvisí zdroj s tým, či klik skončí konverziou. Počíta sa nad tabuľkou
        zdroj × (klik s konverziou / bez). Pri zriedkavých konverziách je V vždy nízke, preto slúži hlavne
        na porovnanie účtov medzi sebou (`--all`); veľkosť rozdielu sa číta z pomeru vyššie.
    Herfindahlov index
        Súčet štvorcov podielov dopytov na konverziách. Vypisuje sa ako „efektívny počet dopytov“ (1 / index):
        koľko rovnako silných dopytov by dalo rovnakú koncentráciu. Podiely sa počítajú z ÚPLNÝCH konverzií
        zdroja, skryté dopyty sa berú ako nekonečne roztrieštené. Číslo je teda dolný odhad koncentrácie.

    Značka: kľúčové slovo alebo dopyt, ktorý (bez diakritiky) obsahuje niektorú z častí značky. Pri `--client`
    sa berú z `operations/keyword-monitor-config.json` (pole `brand`), inak z `--brand`.

POUŽITIE
    python3 scripts/search_structure.py --client svetloshop
    python3 scripts/search_structure.py --client notebookbazar --days 180 --top 25
    python3 scripts/search_structure.py --customer-id 1234567890 --login-customer-id 1234567890 --brand "pekarex"
    python3 scripts/search_structure.py --all
    python3 scripts/search_structure.py --client svetloshop --json /cesta/vystup.json

    --client             klient z operations/daily-check-config.json
    --customer-id        ID účtu bez pomlčiek (účet mimo konfigurácie, napr. pri audite nového klienta)
    --login-customer-id  MCC pre --customer-id (default: GOOGLE_ADS_CUSTOMER_ID = hlavné MCC)
    --all                súhrn všetkých účtov z konfigurácie v jednej tabuľke (bez detailu)
    --brand              časti značky oddelené čiarkou (prepíše konfiguráciu)
    --days               okno v dňoch do včerajška (default 90)
    --metric             auto | value | conv: hodnotiť cez ROAS alebo cez cenu za konverziu. auto = pole `metric`
                         účtu v konfigurácii, inak odhad z dát; pri --customer-id e-shopu zadaj value
    --top                koľko dopytov vypísať v zoznamoch (default 15)
    --json               uložiť výsledok aj strojovo

NASTAVENIE
    Prihlasovacie údaje sa berú z premenných prostredia (viď CLAUDE.md):
    GOOGLE_ADS_CLIENT_ID, GOOGLE_ADS_CLIENT_SECRET,
    GOOGLE_ADS_REFRESH_TOKEN, GOOGLE_ADS_CUSTOMER_ID.

OBMEDZENIA
    - Dopyty PMax a Shoppingu sú z reportu `campaign_search_term_view`. Skryté dopyty (pod prahom súkromia
      Googlu) sa nedajú zaradiť ku značke ani do prekryvu; pri PMax býva skrytá takmer polovica nákladov.
    - PMax sa ráta len v sieťach vyhľadávania. Jeho náklady v obsahovej sieti, na YouTube a v Gmaile sú
      uvedené zvlášť pod prvou tabuľkou.
    - Shopping zobrazuje produktové reklamy, Search textové. Rovnaký dopyt v Search aj v Shoppingu preto nie
      je sám osebe chyba (obe reklamy sa zobrazia vedľa seba). To isté platí pre PMax v miere, v akej ide cez
      reklamy s produktovými dátami; tento podiel je známy len za kampaň, nie za jednotlivý dopyt.
    - Konverzný pomer sa porovnáva na počte konverzií. Pri e-shope rozhoduje aj hodnota: ROAS je v tabuľke,
      test sa naň nerobí. Konverzie sú z atribúcie účtu (často zlomkové), test je preto približný.
    - AI Max: k 13. 10. 2026 nebeží v žiadnom sledovanom účte. Vetva je napísaná podľa dokumentácie API
      (`segments.search_term_match_source`), na živých dátach neoverená. Rozšírenie voľnej zhody cez AI Max
      sa v prvej časti počíta pri slove, ktoré ho spustilo; zvlášť ho ukáže druhá časť.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import json
import math
import os
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from statistics import NormalDist

from google.ads.googleads.errors import GoogleAdsException

from budget_advisor import cell, sk_num                                   # rovnaký priečinok
from change_impact import metric_text, value_metric                       # rovnaký priečinok
from ngram_search_terms import build_client, date_range, fold, history_days  # rovnaký priečinok

ROOT = Path(__file__).resolve().parent.parent
ACCOUNTS_PATH = ROOT / "operations" / "daily-check-config.json"
BRANDS_PATH = ROOT / "operations" / "keyword-monitor-config.json"

# Dopyty existujú len vo vyhľadávaní (Google + partneri). Ostatné siete sa do rozpadu nerátajú.
SEARCH_NETWORKS = {"SEARCH", "SEARCH_PARTNERS"}
CHANNELS = {"SEARCH": "Search", "SHOPPING": "Shopping", "PERFORMANCE_MAX": "PMax"}
METRICS = ("clicks", "cost", "conv", "value")

ALPHA = 0.05                 # hladina pre intervaly a test, delí sa počtom porovnaní naraz
MIN_CONV_FOR_TEST = 10       # pod týmto počtom konverzií sa test χ² nerobí
MIN_EXPECTED = 5             # riadok s menej očakávanými konverziami do testu χ² nejde
MIN_CONV_CONCENTRATION = 20  # pod týmto počtom konverzií je koncentrácia podľa konverzií len orientačná
DRIVER_MIN_CONV = 1.0        # dopyt s menej konverziami sa medzi nosné dopyty neráta (zlomková atribúcia)
MIN_CLICKS_MATCH_TABLE = 20  # kampaň s menej viditeľnými klikmi sa v časti 2 nevypisuje
EXACT_MIN_CONV_PER_30 = 5    # kandidát na presnú zhodu: aspoň toľko konverzií na každých 30 dní okna
EXACT_MAX_COST_RATIO = 1.3   # a najviac o 30 % drahší ako jeho kampaň (pri ROAS: aspoň kampaň ÷ 1,3)
LOW_VOLUME_WARN = 0.25       # podiel slov s nízkou hľadanosťou v kampani, od ktorého je to nález
# Slová, ktoré presná zhoda pri porovnaní ignoruje (predložky a spojky SK/CZ); slovosled a diakritika tiež.
EXACT_STOPWORDS = {"a", "i", "na", "v", "vo", "pre", "pro", "s", "so", "z", "zo", "do", "od", "k", "ku", "o", "za", "pri"}

SOURCES = [
    ("brand", "Search · značka"),
    ("EXACT", "Search · presná zhoda"),
    ("PHRASE", "Search · frázová zhoda"),
    ("BROAD", "Search · voľná zhoda"),
    ("nokw", "Search · bez kľúčového slova"),
    ("SHOPPING", "Shopping"),
    ("PERFORMANCE_MAX", "PMax (vyhľadávanie)"),
]
KEYWORD_MATCH = {"EXACT": "presná", "PHRASE": "frázová", "BROAD": "voľná"}
TERM_MATCH = {
    "EXACT": "dopyt = slovo",
    "NEAR_EXACT": "blízky variant slova",
    "PHRASE": "dopyt obsahuje slovo",
    "NEAR_PHRASE": "obsahuje blízky variant",
    "BROAD": "voľná súvislosť",
    "AI_MAX": "AI Max",
}
MATCH_SOURCE = {
    "AI_MAX_KEYWORDLESS": "AI Max bez kľúčového slova",
    "AI_MAX_BROAD_MATCH": "AI Max, rozšírenie voľnej zhody",
    "DYNAMIC_SEARCH_ADS": "dynamická reklama",
}
PAIRS = [("SEARCH", "PERFORMANCE_MAX"), ("SEARCH", "SHOPPING"), ("SHOPPING", "PERFORMANCE_MAX")]


# ---------- čítanie dát ----------

def blank() -> dict:
    return {"clicks": 0, "cost": 0.0, "conv": 0.0, "value": 0.0}


def add(target: dict, source: dict) -> None:
    for m in METRICS:
        target[m] += source[m]


def row_metrics(row) -> dict:
    return {"clicks": row.metrics.clicks, "cost": row.metrics.cost_micros / 1e6,
            "conv": row.metrics.conversions, "value": row.metrics.conversions_value}


def fetch_campaigns(ga, customer_id: str, start: str, end: str, prefix: str | None) -> dict:
    """Search, Shopping a PMax kampane so zobrazeniami v okne. Metriky zvlášť za siete vyhľadávania
    (`search`) a za ostatné siete (`other`)."""
    query = f"""
        SELECT campaign.id, campaign.name, campaign.advertising_channel_type,
               campaign.ai_max_setting.enable_ai_max, campaign.dynamic_search_ads_setting.domain_name,
               segments.ad_network_type,
               metrics.clicks, metrics.cost_micros, metrics.conversions, metrics.conversions_value
        FROM campaign
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type IN ('SEARCH', 'SHOPPING', 'PERFORMANCE_MAX')
          AND metrics.impressions > 0
    """
    campaigns = {}
    for row in ga.search(customer_id=customer_id, query=query):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        c = campaigns.setdefault(row.campaign.id, {
            "id": row.campaign.id, "name": row.campaign.name,
            "channel": row.campaign.advertising_channel_type.name,
            "ai_max": bool(row.campaign.ai_max_setting.enable_ai_max),
            "dsa": bool(row.campaign.dynamic_search_ads_setting.domain_name),
            "search": blank(), "other": blank(),
        })
        add(c["search" if row.segments.ad_network_type.name in SEARCH_NETWORKS else "other"], row_metrics(row))
    return campaigns


def fetch_keyword_totals(ga, customer_id: str, start: str, end: str, campaigns: dict) -> list[dict]:
    """Úplné metriky kľúčových slov Search kampaní v sieťach vyhľadávania, vrátane dopytov, ktoré report
    výrazov skrýva."""
    query = f"""
        SELECT campaign.id, ad_group_criterion.keyword.text, ad_group_criterion.keyword.match_type,
               segments.ad_network_type,
               metrics.clicks, metrics.cost_micros, metrics.conversions, metrics.conversions_value
        FROM keyword_view
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type = 'SEARCH'
          AND metrics.impressions > 0
    """
    keywords = []
    for row in ga.search(customer_id=customer_id, query=query):
        if row.campaign.id not in campaigns or row.segments.ad_network_type.name not in SEARCH_NETWORKS:
            continue
        keywords.append({"campaign_id": row.campaign.id, "text": row.ad_group_criterion.keyword.text,
                         "match": row.ad_group_criterion.keyword.match_type.name, **row_metrics(row)})
    return keywords


def fetch_terms(ga, customer_id: str, start: str, end: str, campaigns: dict) -> list[dict]:
    """Viditeľné dopyty s kliknutím v sieťach vyhľadávania. Search so slovom, ktoré dopyt spustilo;
    Shopping a PMax bez neho (segmenty kľúčového slova by PMax z reportu vyradili)."""
    search_query = f"""
        SELECT campaign_search_term_view.search_term, campaign.id,
               segments.keyword.info.text, segments.keyword.info.match_type,
               segments.search_term_match_type, segments.search_term_match_source, segments.ad_network_type,
               metrics.clicks, metrics.cost_micros, metrics.conversions, metrics.conversions_value
        FROM campaign_search_term_view
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type = 'SEARCH'
          AND metrics.clicks > 0
    """
    other_query = f"""
        SELECT campaign_search_term_view.search_term, campaign.id,
               segments.search_term_match_source, segments.ad_network_type,
               metrics.clicks, metrics.cost_micros, metrics.conversions, metrics.conversions_value
        FROM campaign_search_term_view
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type IN ('SHOPPING', 'PERFORMANCE_MAX')
          AND metrics.clicks > 0
    """
    # Segment kľúčového slova vyradí dopyty bez slova: AI Max bez kľúčového slova a DSA treba zvlášť (živý účet 11/2026:
    # 215 Kč AI Max a 1 357 Kč DSA vo výstupe chýbalo). Oba zdroje v prvom dotaze nie sú, takže sa neprekryjú.
    keywordless_query = f"""
        SELECT campaign_search_term_view.search_term, campaign.id,
               segments.search_term_match_source, segments.ad_network_type,
               metrics.clicks, metrics.cost_micros, metrics.conversions, metrics.conversions_value
        FROM campaign_search_term_view
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type = 'SEARCH'
          AND segments.search_term_match_source IN ('AI_MAX_KEYWORDLESS', 'DYNAMIC_SEARCH_ADS')
          AND metrics.clicks > 0
    """
    terms = []
    for query, with_keyword in ((search_query, True), (keywordless_query, False), (other_query, False)):
        for row in ga.search(customer_id=customer_id, query=query):
            if row.campaign.id not in campaigns or row.segments.ad_network_type.name not in SEARCH_NETWORKS:
                continue
            term = row.campaign_search_term_view.search_term
            terms.append({
                "term": term, "key": fold(term), "campaign_id": row.campaign.id,
                "channel": campaigns[row.campaign.id]["channel"],
                "kw_text": row.segments.keyword.info.text if with_keyword else "",
                "kw_match": row.segments.keyword.info.match_type.name if with_keyword else "",
                "term_match": row.segments.search_term_match_type.name if with_keyword else "",
                "source": row.segments.search_term_match_source.name,
                **row_metrics(row),
            })
    return terms


def fetch_pmax_formats(ga, customer_id: str, start: str, end: str, campaigns: dict) -> dict | None:
    """PMax vo vyhľadávaní podľa toho, či reklama použila produktové dáta (formát ako Shopping), alebo nie
    (textová reklama). Report dopytov tento segment nepodporuje, preto len za kampane. None = API ho nevrátilo."""
    query = f"""
        SELECT campaign.id, segments.ad_using_product_data, segments.ad_network_type,
               metrics.clicks, metrics.cost_micros, metrics.conversions, metrics.conversions_value
        FROM campaign
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type = 'PERFORMANCE_MAX'
          AND metrics.clicks > 0
    """
    formats = {"product": blank(), "text": blank()}
    try:
        for row in ga.search(customer_id=customer_id, query=query):
            if row.campaign.id in campaigns and row.segments.ad_network_type.name in SEARCH_NETWORKS:
                add(formats["product" if row.segments.ad_using_product_data else "text"], row_metrics(row))
    except GoogleAdsException:
        return None
    return formats


def fetch_live_keywords(ga, customer_id: str, prefix: str | None) -> list[dict]:
    """Aktívne kľúčové slová Search kampaní so stavom zobrazovania (`RARELY_SERVED` = nízka hľadanosť)."""
    query = """
        SELECT campaign.id, campaign.name, ad_group.name, ad_group_criterion.keyword.text,
               ad_group_criterion.keyword.match_type, ad_group_criterion.system_serving_status
        FROM ad_group_criterion
        WHERE ad_group_criterion.type = 'KEYWORD' AND ad_group_criterion.negative = FALSE
          AND ad_group_criterion.status = 'ENABLED' AND ad_group.status = 'ENABLED'
          AND campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'
          AND campaign.advertising_channel_type = 'SEARCH'
    """
    out = []
    for row in ga.search(customer_id=customer_id, query=query):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        k = row.ad_group_criterion
        out.append({"campaign_id": row.campaign.id, "campaign": row.campaign.name, "ad_group": row.ad_group.name,
                    "text": k.keyword.text, "match": k.keyword.match_type.name,
                    "rarely": k.system_serving_status.name == "RARELY_SERVED"})
    return out


def exact_key(text: str) -> str:
    """Kľúč, pod ktorým presná zhoda berie slovo ako totožné: bez diakritiky, bez predložiek, slová zoradené."""
    return " ".join(sorted(w for w in fold(text).split() if w not in EXACT_STOPWORDS))


def exact_candidates(keywords: list[dict], live: list[dict], campaign_totals: dict, days: int,
                     has_value: bool) -> list[dict]:
    """Frázové a voľné slová, ktoré konvertujú stabilne a nemajú v kampani presné dvojča.

    keywords: metriky slov za okno (fetch_keyword_totals, môže mať viac riadkov na slovo). campaign_totals:
    campaign.id → súčet metrík kampane vo vyhľadávaní (meradlo efektivity).
    """
    exact = {(k["campaign_id"], exact_key(k["text"])) for k in live if k["match"] == "EXACT"}
    sums: dict[tuple, dict] = {}
    for k in keywords:
        if k["match"] == "EXACT":
            continue
        row = sums.setdefault((k["campaign_id"], k["text"], k["match"]),
                              {"campaign_id": k["campaign_id"], "text": k["text"], "match": k["match"], **blank()})
        add(row, k)
    need = EXACT_MIN_CONV_PER_30 * days / 30
    out = []
    for (cid, text, _), k in sums.items():
        c = campaign_totals.get(cid)
        if k["conv"] < need or not c or (cid, exact_key(text)) in exact:
            continue
        if has_value:
            ok = c["cost"] and k["cost"] and k["value"] / k["cost"] >= (c["value"] / c["cost"]) / EXACT_MAX_COST_RATIO
        else:
            ok = c["conv"] and k["cost"] / k["conv"] <= EXACT_MAX_COST_RATIO * c["cost"] / c["conv"]
        if ok:
            out.append(k)
    return sorted(out, key=lambda k: -k["conv"])


def low_volume(live: list[dict]) -> list[dict]:
    """Po kampaniach: slová s nízkou hľadanosťou a koľko z nich kryje bežiace frázové alebo voľné slovo kampane
    (všetky jeho slová sú v slove s nízkou hľadanosťou, takže dopyty zachytí aj bez neho)."""
    out = []
    by_campaign: dict[int, list[dict]] = defaultdict(list)
    for k in live:
        by_campaign[k["campaign_id"]].append(k)
    for cid, kws in by_campaign.items():
        rare = [k for k in kws if k["rarely"]]
        if not rare:
            continue
        broad_sets = [set(exact_key(k["text"]).split()) for k in kws
                      if not k["rarely"] and k["match"] in ("PHRASE", "BROAD") and exact_key(k["text"])]
        uncovered = [k for k in rare if not any(s <= set(exact_key(k["text"]).split()) for s in broad_sets)]
        out.append({"campaign": kws[0]["campaign"], "live": len(kws), "rare": len(rare),
                    "covered": len(rare) - len(uncovered), "uncovered": uncovered,
                    "flag": len(rare) / len(kws) > LOW_VOLUME_WARN})
    return sorted(out, key=lambda r: -r["rare"])


def fetch_campaign_areas(ga, customer_id: str) -> dict[int, frozenset]:
    """Cielené oblasti bežiacich Search kampaní: polohy a okruhy bez vylúčení. Kampaň bez polohy tu chýba
    (cieli celý svet), pri porovnaní dostane prázdnu množinu."""
    query = """
        SELECT campaign.id, campaign_criterion.type, campaign_criterion.location.geo_target_constant,
               campaign_criterion.proximity.geo_point.latitude_in_micro_degrees,
               campaign_criterion.proximity.geo_point.longitude_in_micro_degrees,
               campaign_criterion.proximity.radius
        FROM campaign_criterion
        WHERE campaign_criterion.type IN ('LOCATION', 'PROXIMITY') AND campaign_criterion.negative = FALSE
          AND campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'
          AND campaign.advertising_channel_type = 'SEARCH'
    """
    areas = defaultdict(set)
    for row in ga.search(customer_id=customer_id, query=query):
        c = row.campaign_criterion
        if c.type_.name == "LOCATION":
            areas[row.campaign.id].add(c.location.geo_target_constant)
        else:
            p = c.proximity
            areas[row.campaign.id].add(f"{p.geo_point.latitude_in_micro_degrees},"
                                       f"{p.geo_point.longitude_in_micro_degrees},{p.radius}")
    return {cid: frozenset(a) for cid, a in areas.items()}


def duplicate_keywords(live: list[dict], keywords: list[dict], areas: dict[int, frozenset]) -> list[dict]:
    """To isté kľúčové slovo aktívne vo viacerých Search kampaniach.

    Slovo = text bez diakritiky a veľkých písmen, typ zhody sa neberie do úvahy (presné aj frázové „x“ chcú
    ten istý dopyt). live: aktívne slová (fetch_live_keywords); keywords: metriky slov za okno
    (fetch_keyword_totals); areas: campaign.id → cielené oblasti (fetch_campaign_areas).
    `same_area` = všetky kampane cielia rovnakú oblasť, teda nález; inak sú rozdelené podľa oblasti (zámer).
    Nálezy idú prvé, potom podľa nákladov slova.
    """
    stats: dict[tuple, dict] = defaultdict(blank)
    for k in keywords:
        add(stats[(k["campaign_id"], fold(k["text"]))], k)
    groups: dict[str, dict[int, dict]] = defaultdict(dict)
    for k in live:
        key = fold(k["text"])
        row = groups[key].setdefault(k["campaign_id"], {"campaign_id": k["campaign_id"], "campaign": k["campaign"],
                                                        "text": k["text"], "matches": set(), **blank()})
        row["matches"].add(k["match"])
    out = []
    for key, by_campaign in groups.items():
        if len(by_campaign) < 2:
            continue
        rows = sorted(by_campaign.values(), key=lambda r: r["campaign"])
        for r in rows:
            add(r, stats.get((r["campaign_id"], key), blank()))
            r["matches"] = sorted(r["matches"])
        rows.sort(key=lambda r: -r["cost"])
        out.append({"text": rows[0]["text"], "rows": rows, "cost": sum(r["cost"] for r in rows),
                    "same_area": len({areas.get(r["campaign_id"], frozenset()) for r in rows}) == 1})
    return sorted(out, key=lambda d: (not d["same_area"], -d["cost"]))


def fetch_active_keywords(ga, customer_id: str, prefix: str | None) -> dict[str, set]:
    """Aktívne kľúčové slová Search kampaní: text bez diakritiky -> typy zhody, v ktorých slovo existuje."""
    from negative_conflicts import fetch_keywords
    active = defaultdict(set)
    for kw in fetch_keywords(ga, customer_id, None):
        if prefix and not kw["campaign"].startswith(prefix):
            continue
        active[fold(kw["text"])].add(kw["match"])
    return active


# ---------- výpočty ----------

def chi2_sf(x: float, df: int) -> float:
    """P(χ² ≥ x) pre celé stupne voľnosti. Uzavretý tvar, aby skript nepotreboval scipy."""
    if x <= 0:
        return 1.0
    half = x / 2
    if df % 2 == 0:
        term = total = math.exp(-half)
        for j in range(1, df // 2):
            term *= half / j
            total += term
        return total
    total = math.erfc(math.sqrt(half))
    term = math.sqrt(2 * x / math.pi) * math.exp(-half)
    for j in range(1, (df - 1) // 2 + 1):
        total += term
        term *= x / (2 * j + 1)
    return total


def association(groups: list[dict]) -> dict | None:
    """Test χ² a Cramérovo V nad tabuľkou zdroj × (klik s konverziou / bez). Riadky s príliš málo
    očakávanými konverziami sa do testu neberú. None = na test je málo dát."""
    data = [(g["clicks"], min(g["conv"], g["clicks"])) for g in groups if g["clicks"] > 0]
    clicks, conv = sum(n for n, _ in data), sum(x for _, x in data)
    if not clicks or conv < MIN_CONV_FOR_TEST:
        return None
    kept = [(n, x) for n, x in data if n * conv / clicks >= MIN_EXPECTED]
    if len(kept) < 2:
        return None
    clicks, conv = sum(n for n, _ in kept), sum(x for _, x in kept)
    rate = conv / clicks
    if rate >= 1:
        return None
    chi2 = sum((x - n * rate) ** 2 / (n * rate) + ((n - x) - n * (1 - rate)) ** 2 / (n * (1 - rate))
               for n, x in kept)
    return {"v": math.sqrt(chi2 / clicks), "p": chi2_sf(chi2, len(kept) - 1),
            "rows": len(kept), "dropped": len(data) - len(kept)}


def versus_rest(row: dict, rest: dict, comparisons: int) -> dict | None:
    """Konverzný pomer riadku oproti zvyšku: pomer s intervalom spoľahlivosti sprísneným o počet
    porovnaní. Riadok bez konverzie sa hodnotí prahom kliknutí (core-ppc-reasoning.md, sekcia 4)."""
    clicks, conv = row["clicks"], min(row["conv"], row["clicks"])
    rest_clicks, rest_conv = rest["clicks"], min(rest["conv"], rest["clicks"])
    if not clicks or not rest_clicks or rest_conv < 0.5:
        return None
    rest_rate = rest_conv / rest_clicks
    alpha = ALPHA / max(comparisons, 1)
    if conv < 0.5:
        if rest_rate >= 1:
            return None
        need = math.ceil(math.log(alpha) / math.log(1 - rest_rate))
        if clicks >= need:
            return {"verdict": "nižší", "text": f"nižší: 0 konv. z {clicks} kl., prah {need}"}
        return {"verdict": "málo dát", "text": f"málo dát ({clicks} z {need} kl.)"}
    ratio = (conv / clicks) / rest_rate
    se = math.sqrt(max(1 / conv - 1 / clicks, 0) + max(1 / rest_conv - 1 / rest_clicks, 0))
    z = NormalDist().inv_cdf(1 - alpha / 2)
    low, high = ratio * math.exp(-z * se), ratio * math.exp(z * se)
    verdict = "vyšší" if low > 1 else "nižší" if high < 1 else "nedá sa odlíšiť"
    return {"verdict": verdict, "ratio": ratio, "low": low, "high": high,
            "text": f"{sk_num(ratio, 2)}× ({sk_num(low, 2)}–{sk_num(high, 2)}) {verdict}"}


def compare_rows(rows: list[dict]) -> None:
    """Každému riadku doplní porovnanie konverzného pomeru so súčtom ostatných riadkov."""
    for row in rows:
        rest = blank()
        for other in rows:
            if other is not row:
                add(rest, other)
        row["versus"] = versus_rest(row, rest, len(rows)) if len(rows) > 1 else None


def concentration(values: list[float], total: float) -> dict:
    """Koncentrácia hodnôt (konverzie alebo kliky dopytov). Podiely sa počítajú z úplného súčtu zdroja:
    čo report skrýva, sa berie ako nekonečne roztrieštené, výsledok je dolný odhad koncentrácie."""
    values = sorted((v for v in values if v > 0), reverse=True)
    total = max(total, sum(values))
    if not total:
        return {"hhi": None, "n_eff": None, "top1": None, "top5": None, "top10": None, "visible": None}
    shares = [v / total for v in values]
    hhi = sum(s * s for s in shares)
    return {"hhi": hhi, "n_eff": 1 / hhi if hhi else None, "top1": sum(shares[:1]),
            "top5": sum(shares[:5]), "top10": sum(shares[:10]), "visible": min(sum(shares), 1.0)}


def scope_concentration(label: str, rows: list[dict], full: dict) -> dict:
    by_key = defaultdict(lambda: [0.0, 0])
    for t in rows:
        by_key[t["key"]][0] += t["conv"]
        by_key[t["key"]][1] += t["clicks"]
    return {"label": label, "queries": len(by_key), "conv_total": full["conv"], "clicks_total": full["clicks"],
            "conv": concentration([v[0] for v in by_key.values()], full["conv"]),
            "clicks": concentration([v[1] for v in by_key.values()], full["clicks"])}


ALIAS_MIN_LEN = 4           # časť značky kratšia ako 4 znaky sa na varianty nehľadá (príliš veľa náhodných zhôd)
BRAND_LEAK_WARN = 0.20      # dopyty bez značky nad 20 % viditeľných nákladov brandových slov = nález (pracovný prah)


def osa_distance(a: str, b: str) -> int:
    """Počet preklepov medzi a a b: vloženie, vynechanie, zámena, prehodenie dvoch susedných znakov."""
    prev2, prev = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            if prev2 is not None and i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        prev2, prev = prev, cur
    return prev[-1]


def brand_alias_candidates(terms: list[dict], brand: list[str]) -> list[dict]:
    """Varianty značky v dopytoch, ktoré zoznam značky nezachytil: preklep (1 znak pri značke do 6 znakov, inak 2,
    rovnaké prvé písmeno) alebo značka rozdelená či zlepená medzerou. Len na potvrdenie do poľa `brand`, nie
    automaticky (úzky zoznam ráta preklepy ako nebrand a nadsadí únik). terms: dopyty mimo značky
    s kľúčmi key (fold), clicks, cost."""
    words = {b.replace(" ", "") for b in brand if len(b.replace(" ", "")) >= ALIAS_MIN_LEN}
    found: dict[str, dict] = {}
    for t in terms:
        tokens = t["key"].split()
        spans = {" ".join(tokens[i:j]) for i in range(len(tokens)) for j in range(i + 1, min(i + 3, len(tokens)) + 1)}
        for span in spans:
            compact = span.replace(" ", "")
            for w in words:
                if compact == w:        # rozdelená alebo zlepená („notebook bazar“, „itpodpora“ pri „it podpora“)
                    hit = True
                elif " " in span or compact[:1] != w[:1] or abs(len(compact) - len(w)) > 2:
                    continue
                else:
                    hit = 0 < osa_distance(compact, w) <= (1 if len(w) <= 6 else 2)
                if hit:
                    f = found.setdefault(span, {"variant": span, "brand": w, "clicks": 0, "cost": 0.0, "example": t["key"]})
                    f["clicks"] += t["clicks"]
                    f["cost"] += t["cost"]
    return sorted(found.values(), key=lambda f: (-f["cost"], -f["clicks"]))


def keyword_status(key: str, active: dict[str, set]) -> str:
    matches = active.get(key)
    if not matches:
        return "nie je"
    if "EXACT" in matches:
        return "presná"
    return "len " + " a ".join(KEYWORD_MATCH[m] for m in ("PHRASE", "BROAD") if m in matches)


def analyze(account: dict, days: int) -> dict:
    ga = build_client(account.get("login_customer_id") or os.environ["GOOGLE_ADS_CUSTOMER_ID"]) \
        .get_service("GoogleAdsService")
    customer_id, prefix = account["customer_id"], account.get("campaign_prefix")
    customer = next(iter(ga.search(
        customer_id=customer_id,
        query="SELECT customer.currency_code, customer.descriptive_name FROM customer"))).customer
    start, end = date_range(days)
    brand = sorted({fold(b) for b in account.get("brand") or [] if fold(b)})
    result = {"client": account.get("client"), "name": account.get("name") or customer.descriptive_name,
              "customer_id": customer_id, "currency": customer.currency_code, "run": date.today().isoformat(),
              "window": [start, end], "days": days, "brand": brand}

    campaigns = fetch_campaigns(ga, customer_id, start, end, prefix)
    campaigns = {cid: c for cid, c in campaigns.items() if c["search"]["clicks"] or c["other"]["clicks"]}
    result["campaigns"] = sorted(campaigns.values(), key=lambda c: -c["search"]["cost"])
    if not any(c["search"]["clicks"] for c in campaigns.values()):
        result["empty"] = True
        return result
    result["history_days"] = history_days(ga, customer_id, days)

    keywords = fetch_keyword_totals(ga, customer_id, start, end, campaigns)
    terms = fetch_terms(ga, customer_id, start, end, campaigns)
    has_search = any(c["channel"] == "SEARCH" for c in campaigns.values())
    active = fetch_active_keywords(ga, customer_id, prefix) if has_search else {}

    def is_brand(folded: str) -> bool:
        return any(b in folded for b in brand)

    # --- 1. zdroje: úplné metriky zo slov a kampaní, viditeľné z dopytov ---
    sources = {key: {"key": key, "label": label, "full": blank(), "visible": blank(),
                     "brand_visible": blank(), "queries": set()} for key, label in SOURCES}
    keyword_sum = defaultdict(blank)            # campaign.id -> súčet všetkých slov kampane
    nonbrand_full = defaultdict(blank)          # campaign.id -> úplné metriky bez slov so značkou
    for kw in keywords:
        key = "brand" if is_brand(fold(kw["text"])) else kw["match"]
        if key not in sources:
            continue
        add(sources[key]["full"], kw)
        add(keyword_sum[kw["campaign_id"]], kw)
        if key != "brand":
            add(nonbrand_full[kw["campaign_id"]], kw)
    for cid, c in campaigns.items():
        if c["channel"] != "SEARCH":
            add(sources[c["channel"]]["full"], c["search"])
            continue
        # Čo kampaň minula vo vyhľadávaní mimo svojich kľúčových slov: dynamické reklamy a AI Max bez slova.
        rest = {m: max(c["search"][m] - keyword_sum[cid][m], 0) for m in METRICS}
        if rest["clicks"] > 0:
            add(sources["nokw"]["full"], rest)
            add(nonbrand_full[cid], rest)
    for t in terms:
        t["brand"] = is_brand(t["key"])
        if t["channel"] != "SEARCH":
            t["src"] = t["channel"]
        elif not t["kw_text"]:
            t["src"] = "nokw"
        else:
            t["src"] = "brand" if is_brand(fold(t["kw_text"])) else t["kw_match"]
        if t["src"] not in sources:
            continue
        source = sources[t["src"]]
        add(source["visible"], t)
        source["queries"].add(t["key"])
        if t["brand"]:
            add(source["brand_visible"], t)
    terms = [t for t in terms if t["src"] in sources]
    result["brand_aliases"] = brand_alias_candidates([t for t in terms if not t["brand"]], brand) if brand else []
    # Dopyty bez značky cez slová so značkou: nafukujú brand a berú dopyt
    # produktovým kampaniam. Varianty značky mimo zoznamu sú tu tiež, preto sa vypisujú aj s nimi.
    leak = [t for t in terms if t["src"] == "brand" and not t["brand"]]
    if brand and leak:
        by_term: dict[str, dict] = defaultdict(lambda: {**blank(), "term": ""})
        for t in leak:
            add(by_term[t["key"]], t)
            by_term[t["key"]]["term"] = t["term"]
        result["brand_leak"] = sorted(by_term.values(), key=lambda x: -x["cost"])

    rows = [s for s in sources.values() if s["full"]["clicks"] > 0 or s["visible"]["clicks"] > 0]
    for s in rows:
        s["queries"] = len(s["queries"])
        s.update(s["full"])                     # clicks/cost/conv/value riadku = úplné metriky
    total = blank()
    for s in rows:
        add(total, s["full"])
    result["has_value"], result["metric_source"] = value_metric(account, total["value"], total["cost"],
                                                                account.get("metric_override", "auto"))
    has_value = result["has_value"]
    compared = [s for s in rows if not (brand and s["key"] == "brand")]
    compare_rows(compared)
    result["sources"], result["total"] = rows, total
    result["association"] = association(compared)
    result["other_networks"] = {
        CHANNELS[ch]: sum(c["other"]["cost"] for c in campaigns.values() if c["channel"] == ch)
        for ch in CHANNELS}
    result["other_networks_conv"] = {
        CHANNELS[ch]: sum(c["other"]["conv"] for c in campaigns.values() if c["channel"] == ch)
        for ch in CHANNELS}
    ai_max_terms = blank()
    for t in terms:
        if t["source"].startswith("AI_MAX") or t["term_match"] == "AI_MAX":
            add(ai_max_terms, t)
    result["ai_max"] = {"campaigns": [c["name"] for c in campaigns.values() if c["ai_max"]], "visible": ai_max_terms}
    result["dsa_campaigns"] = [c["name"] for c in campaigns.values() if c["dsa"]]

    # --- 2. Search: zhoda slova × ako sa dopyt so slovom zhodoval (viditeľné dopyty, bez slov so značkou) ---
    # Po kampaniach: typ zhody sa volí v rámci kampane a kampane sa líšia sortimentom.
    match_rows = {}
    for t in terms:
        if t["channel"] != "SEARCH" or t["src"] == "brand":
            continue
        how = MATCH_SOURCE.get(t["source"]) or TERM_MATCH.get(t["term_match"], t["term_match"].lower())
        label = f"{KEYWORD_MATCH.get(t['kw_match'], 'bez slova')} → {how}"
        row = match_rows.setdefault((t["campaign_id"], label), {
            "campaign_id": t["campaign_id"], "campaign": campaigns[t["campaign_id"]]["name"],
            "label": label, "queries": set(), **blank()})
        add(row, t)
        row["queries"].add(t["key"])
    match_campaigns = defaultdict(list)
    for row in match_rows.values():
        row["queries"] = len(row["queries"])
        match_campaigns[row["campaign_id"]].append(row)
    result["match_rows"] = []
    for rows_of_campaign in sorted(match_campaigns.values(), key=lambda rs: -sum(r["cost"] for r in rs)):
        rows_of_campaign.sort(key=lambda r: -r["cost"])
        compare_rows(rows_of_campaign)
        result["match_rows"].append(rows_of_campaign)

    # --- 3. koncentrácia ---
    search_label = "Search bez značky" if brand else "Search"
    scopes = []
    search_terms = [t for t in terms if t["channel"] == "SEARCH" and t["src"] != "brand"]
    search_full = blank()
    for key in ("EXACT", "PHRASE", "BROAD", "nokw"):
        add(search_full, sources[key]["full"])
    if search_full["clicks"]:
        scopes.append(scope_concentration(search_label, search_terms, search_full))
        search_campaigns = [c for c in campaigns.values() if c["channel"] == "SEARCH" and nonbrand_full[c["id"]]["clicks"]]
        if len(search_campaigns) > 1:
            for c in sorted(search_campaigns, key=lambda c: -nonbrand_full[c["id"]]["cost"]):
                scopes.append(scope_concentration(
                    f"↳ {c['name']}", [t for t in search_terms if t["campaign_id"] == c["id"]], nonbrand_full[c["id"]]))
    for channel in ("SHOPPING", "PERFORMANCE_MAX"):
        if sources[channel]["full"]["clicks"]:
            scopes.append(scope_concentration(sources[channel]["label"],
                                              [t for t in terms if t["channel"] == channel], sources[channel]["full"]))
    scopes.append(scope_concentration("Spolu vo vyhľadávaní", terms, total))
    result["concentration"] = scopes

    # --- dopyty naprieč zdrojmi (nosné dopyty a prekryv) ---
    queries = {}
    for t in terms:
        q = queries.setdefault(t["key"], {"key": t["key"], "term": t["term"], "_best": -1, "brand": t["brand"],
                                          "channels": {}, "total": blank()})
        if t["clicks"] > q["_best"]:
            q["term"], q["_best"] = t["term"], t["clicks"]
        add(q["channels"].setdefault(t["channel"], blank()), t)
        add(q["total"], t)
    for q in queries.values():
        del q["_best"]
        q["keyword"] = keyword_status(q["key"], active) if has_search else None
        q["conv_share"] = q["total"]["conv"] / total["conv"] if total["conv"] else None
    result["drivers"] = sorted((q for q in queries.values() if q["total"]["conv"] >= DRIVER_MIN_CONV),
                               key=lambda q: -q["total"]["conv"])

    # --- 4. prekryv ---
    visible = {ch: blank() for ch in CHANNELS}
    for t in terms:
        add(visible[t["channel"]], t)
    pairs = []
    for a, b in PAIRS:
        if not visible[a]["clicks"] or not visible[b]["clicks"]:
            continue
        shared = [q for q in queries.values() if a in q["channels"] and b in q["channels"]]
        pair = {"a": CHANNELS[a], "b": CHANNELS[b], "queries": len(shared)}
        for side, ch in (("a", a), ("b", b)):
            for m in ("cost", "conv"):
                on_shared = sum(q["channels"][ch][m] for q in shared)
                pair[f"{side}_{m}_share"] = on_shared / visible[ch][m] if visible[ch][m] else None
        pairs.append(pair)
    result["overlap_pairs"] = pairs
    result["pmax_formats"] = fetch_pmax_formats(ga, customer_id, start, end, campaigns) \
        if sources["PERFORMANCE_MAX"]["full"]["clicks"] else None
    result["overlap_terms"] = sorted((q for q in queries.values() if len(q["channels"]) > 1),
                                     key=lambda q: -q["total"]["cost"])
    result["channels"] = [ch for ch in CHANNELS if visible[ch]["clicks"] or sources.get(ch, {}).get("full", {}).get("clicks")
                          or (ch == "SEARCH" and has_search)]

    # --- 5. kľúčové slová: kandidáti na presnú zhodu a nízka hľadanosť ---
    if has_search:
        live = fetch_live_keywords(ga, customer_id, prefix)
        totals = {cid: c["search"] for cid, c in campaigns.items() if c["channel"] == "SEARCH"}
        result["exact_candidates"] = exact_candidates(keywords, live, totals, days, has_value)
        for k in result["exact_candidates"]:
            k["campaign"] = campaigns[k["campaign_id"]]["name"]
            k["brand"] = is_brand(fold(k["text"]))
        result["low_volume"] = low_volume(live)
        result["live_keywords"] = len(live)
        result["duplicates"] = duplicate_keywords(live, keywords, fetch_campaign_areas(ga, customer_id))
    return result


# ---------- výpis ----------

def pct(x: float | None, decimals: int = 0) -> str:
    if x is None:
        return "—"
    return f"{x * 100:.{decimals}f} %".replace(".", ",")


def share(part: float, whole: float) -> float | None:
    return min(part / whole, 1.0) if whole else None


def performance(m: dict, has_value: bool, decimals: int) -> str:
    """ROAS pri účte s hodnotou konverzií, inak cena za konverziu."""
    if has_value:
        return f"ROAS {sk_num(m['value'] / m['cost'], 2)}" if m["cost"] else "—"
    return sk_num(m["cost"] / m["conv"], decimals) if m["conv"] >= 0.5 else "—"


def p_text(p: float) -> str:
    return "p < 0,001" if p < 0.001 else f"p = {sk_num(p, 3)}"


def association_text(assoc: dict | None, what: str) -> str:
    if not assoc:
        return (f"Súvislosť {what} s konverziou: na test je málo dát (treba aspoň {MIN_CONV_FOR_TEST} konverzií "
                f"a dva riadky s aspoň {MIN_EXPECTED} očakávanými konverziami).")
    verdict = ("konverzný pomer sa líši viac, než vysvetlí náhoda" if assoc["p"] < ALPHA
               else "rozdiely v konverznom pomere sa od náhody nedajú odlíšiť")
    dropped = f", {assoc['dropped']} riadkov s málo dátami mimo testu" if assoc["dropped"] else ""
    return (f"Súvislosť {what} s konverziou: Cramérovo V {sk_num(assoc['v'], 2)}, test χ² {p_text(assoc['p'])} "
            f"(riadkov v teste: {assoc['rows']}{dropped}) → {verdict}.")


def channel_cell(m: dict | None, has_value: bool, decimals: int) -> str:
    if not m or not m["clicks"]:
        return "—"
    text = f"{sk_num(m['cost'], decimals)} · {sk_num(m['clicks'])} kl. · {sk_num(m['conv'], 1)} konv."
    if has_value and m["cost"] and m["value"]:
        text += f" · ROAS {sk_num(m['value'] / m['cost'], 1)}"
    return text


def alias_text(aliases: list[dict], cur: str, dec: int, limit: int = 8) -> str:
    """Riadok s možnými variantmi značky na potvrdenie (prázdny reťazec, keď nie sú)."""
    if not aliases:
        return ""
    unit = f" {cur}" if cur else ""
    items = ", ".join(f"„{a['variant']}“ ({sk_num(a['cost'], dec)}{unit}, {a['clicks']} kl.)" for a in aliases[:limit])
    more = f" a ďalšie {len(aliases) - limit}" if len(aliases) > limit else ""
    return (f"Možné varianty značky mimo zoznamu (preklep alebo medzera; dnes sa rátajú ako nebrand): {items}{more}. "
            f"Ak sú to naozaj značka, doplň ich do `brand` v operations/keyword-monitor-config.json.\n")


def print_report(r: dict, top: int) -> None:
    cur, has_value = r["currency"], r.get("has_value", False)
    print(f"# {r['name']} — štruktúra dopytu vo vyhľadávaní\n")
    if r.get("empty"):
        print(f"V okne {r['window'][0]} až {r['window'][1]} nemá účet žiadne kliknutia zo Search, Shopping "
              f"ani PMax kampaní vo vyhľadávaní.")
        return
    total = r["total"]
    dec = 0 if total["cost"] >= 20000 else 2
    brand_text = ", ".join(r["brand"]) if r["brand"] else "nezadaná (--brand); značka sa neoddeľuje"
    print(f"Beh {r['run']} · okno {r['window'][0]} až {r['window'][1]} ({r['days']} dní) · mena {cur} · "
          f"hodnotené cez {metric_text(has_value, r.get('metric_source') or 'odhad z dát')} · "
          f"značka: {brand_text}")
    print("Len siete vyhľadávania (Google + partneri). Skript v účte nič nemení.")
    if r["history_days"] < r["days"] - 7:
        print(f"⚠️  Účet má dáta len za {r['history_days']} z {r['days']} dní okna.")

    # --- 1 ---
    print("\n## 1. Odkiaľ prichádza dopyt\n")
    print("Náklady, kliky a konverzie sú úplné, teda aj z dopytov, ktoré report výrazov skrýva.\n")
    perf_head = "Hodnota | ROAS" if has_value else "Cena za konv."
    print(f"| Zdroj | Náklady | Podiel | Kliky | Konv. | Konv. pomer | {perf_head} | Viditeľné dopyty "
          f"| Značka vo viditeľných | Konv. pomer oproti zvyšku |")
    print(f"|---|---:|---:|---:|---:|---:|{'---:|---:' if has_value else '---:'}|---:|---|---|")

    def perf_cells(m: dict) -> str:
        if has_value:
            return f"{sk_num(m['value'], dec)} | {sk_num(m['value'] / m['cost'], 2) if m['cost'] else '—'}"
        return performance(m, False, 2)

    for s in r["sources"]:
        full, vis, bv = s["full"], s["visible"], s["brand_visible"]
        if r["brand"] and s["key"] == "brand" and vis["cost"]:
            brand_cell = (f"bez značky v dopyte: {pct(share(vis['cost'] - bv['cost'], vis['cost']))} nákl. · "
                          f"{pct(share(vis['conv'] - bv['conv'], vis['conv']))} konv.")
        elif not r["brand"] or s["key"] == "brand" or not vis["cost"]:
            brand_cell = "—"
        else:
            brand_cell = f"{pct(share(bv['cost'], vis['cost']))} nákl. · {pct(share(bv['conv'], vis['conv']))} konv."
        versus = s.get("versus")
        versus_cell = versus["text"] if versus else ("neporovnáva sa" if s["key"] == "brand" and r["brand"] else "—")
        print(f"| {s['label']} | {sk_num(full['cost'], dec)} | {pct(share(full['cost'], total['cost']))} "
              f"| {sk_num(full['clicks'])} | {sk_num(full['conv'], 1)} | {pct(share(full['conv'], full['clicks']), 1)} "
              f"| {perf_cells(full)} | {pct(share(vis['cost'], full['cost']))} | {brand_cell} | {versus_cell} |")
    print(f"| **Spolu** | {sk_num(total['cost'], dec)} | 100 % | {sk_num(total['clicks'])} | {sk_num(total['conv'], 1)} "
          f"| {pct(share(total['conv'], total['clicks']), 1)} | {perf_cells(total)} | | | |")
    print()
    print(alias_text(r.get("brand_aliases") or [], cur, dec))
    brand_row = next((s for s in r["sources"] if s["key"] == "brand"), None)
    if r.get("brand_leak") and brand_row and brand_row["visible"]["cost"]:
        leak_cost = sum(t["cost"] for t in r["brand_leak"])
        leak_share = leak_cost / brand_row["visible"]["cost"]
        mark = "⚠️ " if leak_share >= BRAND_LEAK_WARN else ""
        top_leak = ", ".join(f"„{t['term']}“ ({sk_num(t['cost'], dec)} {cur}, {sk_num(t['conv'], 1)} konv.)"
                             for t in r["brand_leak"][:5])
        print(f"{mark}Slová so značkou priviedli dopyty bez značky: {sk_num(leak_cost, dec)} {cur}, "
              f"{pct(leak_share)} viditeľných nákladov brandových slov (počet dopytov {len(r['brand_leak'])}). Najdrahšie: "
              f"{top_leak}. Bez konverzie → presné vylučujúce slovo v brandovej kampani; s konverziou patria do "
              f"produktovej kampane. Preklep značky medzi nimi nie je únik (varianty vyššie).\n")
    what = "zdroja (bez slov so značkou)" if r["brand"] else "zdroja"
    print(association_text(r["association"], what))
    print("Cramérovo V je pri zriedkavých konverziách vždy nízke; veľkosť rozdielu čítaj z posledného stĺpca. "
          "Interval je prísnejší o počet porovnaní naraz. Zdroje sa líšia aj sortimentom a kampaňou: „vyšší“ "
          "alebo „nižší“ znamená, že rozdiel nie je náhoda, nie že ho spôsobil typ zhody.")
    for channel, cost in r["other_networks"].items():
        if cost > 0:
            print(f"{channel} mimo vyhľadávania (obsahová sieť, YouTube, Gmail, Discover): {sk_num(cost, dec)} {cur}, "
                  f"{sk_num(r['other_networks_conv'][channel], 1)} konv. V tabuľke nie sú.")
    ai = r["ai_max"]
    if ai["campaigns"] or ai["visible"]["clicks"]:
        v = ai["visible"]
        print(f"AI Max: zapnutý v {len(ai['campaigns'])} kampaniach. Viditeľné dopyty cez AI Max: "
              f"{sk_num(v['cost'], dec)} {cur}, {sk_num(v['clicks'])} kl., {sk_num(v['conv'], 1)} konv. Rozšírenie voľnej "
              f"zhody je v tabuľke pri slove, ktoré ho spustilo; zvlášť ho ukazuje časť 2.")
    elif any(s["key"] in KEYWORD_MATCH or s["key"] in ("brand", "nokw") for s in r["sources"]):
        print("AI Max nie je zapnutý v žiadnej Search kampani.")
    if r["dsa_campaigns"]:
        print(f"Dynamické reklamy (DSA) má nastavené: {', '.join(r['dsa_campaigns'])}.")

    # --- 2 ---
    if r["match_rows"]:
        print("\n## 2. Search: ako ďaleko sú dopyty od slov\n")
        scope = "bez slov so značkou" if r["brand"] else "všetky slová"
        print(f"Typ zhody kľúčového slova → ako sa dopyt so slovom zhodoval. Len viditeľné dopyty, {scope}. "
              f"Porovnáva sa v rámci kampane.\n")
        print(f"| Kampaň | Slovo → dopyt | Dopytov | Náklady | Podiel v kampani | Kliky | Konv. | Konv. pomer "
              f"| {'ROAS' if has_value else 'Cena za konv.'} | Konv. pomer oproti zvyšku kampane |")
        print("|---|---|---:|---:|---:|---:|---:|---:|---:|---|")
        skipped = 0
        for rows_of_campaign in r["match_rows"]:
            if sum(row["clicks"] for row in rows_of_campaign) < MIN_CLICKS_MATCH_TABLE:
                skipped += 1
                continue
            campaign_cost = sum(row["cost"] for row in rows_of_campaign)
            for i, row in enumerate(rows_of_campaign):
                perf = (sk_num(row["value"] / row["cost"], 2) if row["cost"] else "—") if has_value \
                    else performance(row, False, 2)
                versus = row.get("versus")
                print(f"| {cell(row['campaign']) if i == 0 else ''} | {row['label']} | {sk_num(row['queries'])} "
                      f"| {sk_num(row['cost'], dec)} | {pct(share(row['cost'], campaign_cost))} "
                      f"| {sk_num(row['clicks'])} | {sk_num(row['conv'], 1)} "
                      f"| {pct(share(row['conv'], row['clicks']), 1)} | {perf} "
                      f"| {versus['text'] if versus else '—'} |")
        if skipped:
            print(f"\nKampane s menej než {MIN_CLICKS_MATCH_TABLE} viditeľnými klikmi nie sú vypísané: {skipped}.")

    # --- 3 ---
    print("\n## 3. Koncentrácia: nesie konverzie pár dopytov, alebo stovky drobných?\n")
    print("Podiely sú z úplných konverzií zdroja; skryté dopyty sa berú ako úplne roztrieštené, skutočná "
          "koncentrácia je teda rovnaká alebo vyššia. Efektívny počet dopytov = koľko rovnako silných dopytov "
          "by dalo rovnakú koncentráciu.\n")
    print("| Rozsah | Viditeľných dopytov | Konverzie | Z toho viditeľné | Top 1 | Top 5 | Top 10 "
          "| Efektívny počet dopytov | Top 10 podľa klikov | Efektívny počet podľa klikov |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    weak = False
    for s in r["concentration"]:
        c, k = s["conv"], s["clicks"]
        mark = ""
        if c["n_eff"] and s["conv_total"] < MIN_CONV_CONCENTRATION:
            mark, weak = " *", True
        n_eff = sk_num(c["n_eff"], 1) + mark if c["n_eff"] else "—"
        print(f"| {cell(s['label'])} | {sk_num(s['queries'])} | {sk_num(s['conv_total'], 1)} | {pct(c['visible'])} "
              f"| {pct(c['top1'])} | {pct(c['top5'])} | {pct(c['top10'])} | {n_eff} "
              f"| {pct(k['top10'])} | {sk_num(k['n_eff'], 1) if k['n_eff'] else '—'} |")
    if weak:
        print(f"\n\\* Pod {MIN_CONV_CONCENTRATION} konverzií je koncentrácia podľa konverzií len orientačná; "
              f"opri sa o kliky.")

    channels = [ch for ch in CHANNELS if ch in r["channels"]]
    head = " | ".join(CHANNELS[ch] for ch in channels)
    kw_head = " | Slovo v Search" if "SEARCH" in channels else ""

    def query_row(q: dict, lead: str) -> str:
        name = cell(q["term"]) + (" (značka)" if q["brand"] else "")
        cells = " | ".join(channel_cell(q["channels"].get(ch), has_value, dec) for ch in channels)
        kw = f" | {q['keyword']}" if "SEARCH" in channels else ""
        return f"| {name} | {lead} | {cells}{kw} |"

    drivers = r["drivers"]
    print(f"\n### Dopyty, ktoré nesú konverzie (aspoň {sk_num(DRIVER_MIN_CONV, 0)} konverzia, viditeľné dopyty)\n")
    if drivers:
        print(f"| Dopyt | Konv. | Podiel konverzií | {head}{kw_head} |")
        print(f"|---|---:|---:|{'---|' * len(channels)}{'---|' if kw_head else ''}")
        odd = False
        for q in drivers[:top]:
            flag = ""
            if q["total"]["conv"] > q["total"]["clicks"]:
                flag, odd = " ⚠️", True
            print(query_row(q, f"{sk_num(q['total']['conv'], 1)}{flag} | {pct(q['conv_share'], 1)}"))
        if len(drivers) > top:
            print(f"\n… a ďalších {len(drivers) - top} (všetky sú v --json).")
        print("\nBunka zdroja: náklady · kliky · konverzie" + (" · ROAS." if has_value else "."))
        if odd:
            print("⚠️ Viac konverzií než kliknutí: over, čo konverzná akcia počíta (viac nákupov na klik, počet "
                  "kusov, alebo chyba merania). Taký dopyt koncentráciu nadhodnocuje.")
    else:
        print("Žiadny viditeľný dopyt nemá v okne celú konverziu.")

    # --- 4 ---
    print("\n## 4. Prekryv: dopyty, ktoré obsluhuje viac zdrojov naraz\n")
    if not r["overlap_pairs"]:
        print("Účet má vo vyhľadávaní len jeden zdroj dopytov, prekryv nie je čo merať.")
        print_keywords(r, has_value, dec)
        return
    print("Podiel = aká časť viditeľných nákladov a konverzií zdroja pripadá na dopyty, ktoré má spoločné "
          "s druhým zdrojom.")
    formats = r.get("pmax_formats")
    if formats and formats["product"]["cost"] + formats["text"]["cost"] > 0:
        pmax_cost = formats["product"]["cost"] + formats["text"]["cost"]
        print(f"PMax vo vyhľadávaní: {pct(share(formats['product']['cost'], pmax_cost))} nákladov ide cez reklamy "
              f"s produktovými dátami (formát ako Shopping) a {pct(share(formats['text']['cost'], pmax_cost))} cez "
              f"textové. Podiel je známy len za kampane, nie za jednotlivý dopyt.")
    print()
    print("| Dvojica | Spoločných dopytov | Prvý: náklady | Prvý: konverzie | Druhý: náklady | Druhý: konverzie |")
    print("|---|---:|---:|---:|---:|---:|")
    for p in r["overlap_pairs"]:
        print(f"| {p['a']} × {p['b']} | {sk_num(p['queries'])} | {pct(p['a_cost_share'])} | {pct(p['a_conv_share'])} "
              f"| {pct(p['b_cost_share'])} | {pct(p['b_conv_share'])} |")
    overlap = r["overlap_terms"]
    if overlap:
        print("\n### Spoločné dopyty podľa nákladov\n")
        print(f"| Dopyt | Náklady spolu | {head}{kw_head} |")
        print(f"|---|---:|{'---|' * len(channels)}{'---|' if kw_head else ''}")
        for q in overlap[:top]:
            print(query_row(q, sk_num(q["total"]["cost"], dec)))
        if len(overlap) > top:
            print(f"\n… a ďalších {len(overlap) - top} (všetky sú v --json).")
    print_keywords(r, has_value, dec)


def print_keywords(r: dict, has_value: bool, dec: int) -> None:
    """Časť 5: kandidáti na presnú zhodu a slová s nízkou hľadanosťou (len účty so Search kampaňami)."""
    if "exact_candidates" not in r:
        return
    print("\n## 5. Kľúčové slová: kandidáti na presnú zhodu, nízka hľadanosť a to isté slovo vo viacerých kampaniach\n")
    need = EXACT_MIN_CONV_PER_30 * r["days"] / 30
    cands = r["exact_candidates"]
    print(f"**Kandidáti na presnú zhodu** (frázové alebo voľné slovo s aspoň {sk_num(need, 0)} konverziami za "
          f"{r['days']} dní, najviac o {(EXACT_MAX_COST_RATIO - 1) * 100:.0f} % horšie ako kampaň, bez presného "
          f"dvojčaťa v kampani): {len(cands)}\n")
    if cands:
        print("| Slovo | Zhoda | Kampaň | Náklady | Konverzie | " + ("ROAS |" if has_value else "Cena za konv. |"))
        print("|---|---|---|---:|---:|---:|")
        for k in cands:
            # share() orezáva na 100 %, ROAS preto počítame priamo
            eff = (pct(k["value"] / k["cost"]) if has_value and k["cost"] else
                   sk_num(k["cost"] / k["conv"], 2) if not has_value else "—")
            print(f"| {cell(k['text'])}{' (značka)' if k['brand'] else ''} | {KEYWORD_MATCH.get(k['match'], k['match'])} "
                  f"| {cell(k['campaign'])} | {sk_num(k['cost'], dec)} | {sk_num(k['conv'], 1)} | {eff} |")
        print("\nPresné dvojča sa pridáva do tej istej reklamnej skupiny a frázové slovo beží ďalej: Google pri "
              "totožnom dopyte uprednostní presné slovo, takže presné dostane vlastné čísla a frázové ostatné "
              "varianty. Zmysel to má, keď časť 3 ukazuje dopyty sústredené do pár výrazov.")
    lows = r.get("low_volume") or []
    rare_total = sum(x["rare"] for x in lows)
    print(f"\n**Slová s nízkou hľadanosťou** (Google ich takmer nezobrazuje): {rare_total} z "
          f"{r.get('live_keywords', 0)} aktívnych slov vo vyhľadávacích kampaniach.")
    if lows:
        print("\n| Kampaň | Aktívnych slov | S nízkou hľadanosťou | Z toho kryje iné bežiace slovo | Nekryté (príklady) |")
        print("|---|---:|---:|---:|---|")
        for x in lows:
            flag = " ⚠️" if x["flag"] else ""
            examples = "; ".join(f"{k['text']} ({KEYWORD_MATCH.get(k['match'], k['match'])})" for k in x["uncovered"][:4])
            print(f"| {cell(x['campaign'])} | {x['live']} | {x['rare']}{flag} | {x['covered']} | {cell(examples) or '—'} |")
        print(f"\n⚠️ = viac než {LOW_VOLUME_WARN * 100:.0f} % slov kampane. Krytému slovu dopyty zachytí bežiace "
              f"frázové alebo voľné slovo, odstrániť ho nič nestojí. Nekryté nahraď širším frázovým slovom alebo "
              f"vynechaj; hľadanosť over v Keyword Planneri.")
    print_duplicates(r, dec)


def print_duplicates(r: dict, dec: int) -> None:
    """Časť 5, posledná tabuľka: to isté slovo vo viacerých Search kampaniach."""
    dups = r.get("duplicates") or []
    same = [d for d in dups if d["same_area"]]
    split = [d for d in dups if not d["same_area"]]
    print(f"\n**To isté slovo vo viacerých kampaniach:** {len(same)} pri rovnakej cielenej oblasti"
          + (f", {len(split)} v kampaniach rozdelených podľa oblasti" if split else "") + ".")
    if not dups:
        return
    print("\n| Slovo | Kampaň | Zhoda | Kliky | Náklady | Konverzie | Oblasť |")
    print("|---|---|---|---:|---:|---:|---|")
    for d in same + split[:5]:
        area = "rovnaká" if d["same_area"] else "iná (zámer?)"
        for row in d["rows"]:
            matches = ", ".join(KEYWORD_MATCH.get(m, m) for m in row["matches"])
            print(f"| {cell(d['text'])} | {cell(row['campaign'])} | {matches} | {sk_num(row['clicks'], 0)} "
                  f"| {sk_num(row['cost'], dec)} | {sk_num(row['conv'], 1)} | {area} |")
    if len(split) > 5:
        print(f"\n… a ďalších {len(split) - 5} slov v kampaniach rozdelených podľa oblasti (všetky sú v --json).")
    print("\nV jednej aukcii sa z účtu zobrazí najviac jedna reklama, takže si slová cenu nezvyšujú. Google však "
          "vyberá kampaň za nás a výkon slova sa delí na dve miesta. Pri rovnakej oblasti nechaj slovo v kampani, "
          "kam téma patrí (zvyčajne tá s klikmi a konverziami), a v druhej ho odstráň alebo pridaj ako vylučujúce "
          "slovo v presnej zhode. Kampane rozdelené podľa oblasti (iné polohy alebo okruhy) sú zámer, len over, "
          "že sa oblasti neprekrývajú.")


def print_summary(results: list[dict], failed: list[tuple[str, str]], days: int) -> None:
    print("# Štruktúra dopytu vo vyhľadávaní — všetky účty\n")
    print(f"Beh {date.today().isoformat()} · okno {days} dní do včerajška · len siete vyhľadávania. Podiely sú "
          f"z nákladov účtu vo vyhľadávaní. Detail účtu: `--client <klient>`.\n")
    labels = [label for _, label in SOURCES]
    short = {"Search · značka": "Značka", "Search · presná zhoda": "Presná", "Search · frázová zhoda": "Frázová",
             "Search · voľná zhoda": "Voľná", "Search · bez kľúčového slova": "Bez slova",
             "Shopping": "Shopping", "PMax (vyhľadávanie)": "PMax"}
    print(f"| Účet | Náklady | {' | '.join(short[l] for l in labels)} | Viditeľné dopyty | Značka v PMax (konv.) "
          f"| PMax cez produktové reklamy | Cramérovo V | Efektívny počet dopytov (Search) | Top 10 (Search) | Search × PMax (nákl. Search) |")
    print(f"|---|---:|{'---:|' * len(labels)}---:|---:|---:|---:|---:|---:|---:|")
    for r in results:
        if r.get("empty"):
            print(f"| {cell(r['name'])} | — | {' | '.join('—' for _ in labels)} | — | — | — | — | — | — | — |")
            continue
        total = r["total"]
        by_label = {s["label"]: s for s in r["sources"]}
        shares = " | ".join(pct(share(by_label[l]["full"]["cost"], total["cost"])) if l in by_label else "—"
                            for l in labels)
        visible = sum(s["visible"]["cost"] for s in r["sources"])
        pmax = by_label.get("PMax (vyhľadávanie)")
        pmax_brand = pct(share(pmax["brand_visible"]["conv"], pmax["visible"]["conv"])) \
            if pmax and r["brand"] and pmax["visible"]["conv"] else "—"
        formats = r.get("pmax_formats")
        pmax_product = pct(share(formats["product"]["cost"], formats["product"]["cost"] + formats["text"]["cost"])) \
            if formats else "—"
        assoc = r["association"]
        v = f"{sk_num(assoc['v'], 2)}{'' if assoc['p'] < ALPHA else ' (náhoda)'}" if assoc else "málo dát"
        search = next((s for s in r["concentration"] if s["label"].startswith("Search")), None)
        n_eff = top10 = "—"
        if search and search["conv"]["n_eff"]:
            mark = " *" if search["conv_total"] < MIN_CONV_CONCENTRATION else ""
            n_eff, top10 = sk_num(search["conv"]["n_eff"], 1) + mark, pct(search["conv"]["top10"])
        pair = next((p for p in r["overlap_pairs"] if (p["a"], p["b"]) == ("Search", "PMax")), None)
        print(f"| {cell(r['name'])} | {sk_num(total['cost'])} {r['currency']} | {shares} "
              f"| {pct(share(visible, total['cost']))} | {pmax_brand} | {pmax_product} | {v} | {n_eff} | {top10} "
              f"| {pct(pair['a_cost_share']) if pair else '—'} |")
    print(f"\n\\* Pod {MIN_CONV_CONCENTRATION} konverzií len orientačne. „(náhoda)“ pri Cramérovom V: rozdiely "
          f"v konverznom pomere medzi zdrojmi sa od náhody nedajú odlíšiť.")
    if failed:
        print("\n**Nepodarilo sa spracovať** (bez čísel neznamená bez nálezu):")
        for name, error in failed:
            print(f"- {name}: {error}")


def load_accounts() -> list[dict]:
    accounts = json.loads(ACCOUNTS_PATH.read_text(encoding="utf-8"))["accounts"]
    brands = json.loads(BRANDS_PATH.read_text(encoding="utf-8")).get("clients", {}) if BRANDS_PATH.exists() else {}
    for account in accounts:
        account["brand"] = brands.get(account["client"], {}).get("brand", [])
    return accounts


def main() -> int:
    parser = argparse.ArgumentParser(description="Štruktúra dopytu vo vyhľadávaní (Google Ads)")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--client")
    target.add_argument("--customer-id")
    target.add_argument("--all", action="store_true")
    parser.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    parser.add_argument("--brand", help="časti značky oddelené čiarkou")
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--metric", choices=["auto", "value", "conv"], default="auto")
    parser.add_argument("--top", type=int, default=15)
    parser.add_argument("--json")
    args = parser.parse_args()
    brand = [b.strip() for b in args.brand.split(",") if b.strip()] if args.brand else None

    if args.all:
        results, failed = [], []
        for account in load_accounts():
            try:
                results.append(analyze(account, args.days))
            except Exception as error:  # jeden nedostupný účet nesmie zhodiť súhrn ostatných
                failed.append((account["name"], str(error).splitlines()[0][:200]))
        print_summary(results, failed, args.days)
        output = results
    else:
        if args.client:
            accounts = [a for a in load_accounts() if a["client"] == args.client]
            if not accounts:
                print(f"Klient '{args.client}' nie je v konfigurácii.")
                return 1
            account = accounts[0]
        else:
            account = {"customer_id": args.customer_id.replace("-", ""), "login_customer_id": args.login_customer_id}
        if brand is not None:
            account["brand"] = brand
        account["metric_override"] = args.metric
        output = analyze(account, args.days)
        print_report(output, args.top)
        failed = []

    if args.json:
        Path(args.json).write_text(json.dumps(output, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

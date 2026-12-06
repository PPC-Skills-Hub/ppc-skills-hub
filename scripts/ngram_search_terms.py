#!/usr/bin/env python3
"""
N-gram analýza vyhľadávacích výrazov (Google Ads)
=================================================

ÚČEL
    Rozbije vyhľadávacie výrazy na 1-, 2- a 3-slovné fragmenty (n-gramy) a agreguje na ne náklady,
    kliknutia a konverzie. Odhalí vzory plytvania, ktoré pri pohľade na jednotlivé dopyty nevidno
    (napr. slovo "zadarmo" naprieč 40 rôznymi dopytmi, kde každý minul po 2 €).

    Dopyty berie zo Search, Shopping aj Performance Max kampaní. PMax nie je v search_term_view, jeho dopyty
    sa ťahajú z campaign_search_term_view (len vyhľadávanie, bez obsahovej siete a YouTube).

    Zároveň slúži ako 90-dňová poistka: pre každý navrhnutý n-gram ukáže, či za dlhšie obdobie
    niekedy konvertoval. N-gram s konverziami sa NEVYLUČUJE, aj keď za posledných 30 dní je na nule
    (typicky sezónny dopyt).

    V hlavičke vypíše aj VIDITEĽNOSŤ DOPYTOV: aký podiel kliknutí a nákladov vo vyhľadávaní report
    vyhľadávacích výrazov vôbec ukazuje (zvyšok Google skrýva pod prahom súkromia). Čím viac je
    skryté, tým menej sa dá oprieť o jednotlivé dopyty a tým dôležitejšie sú n-gramy a typy zhody.

    Na konci pridáva dva pohľady na Search kampane za dlhé okno:
      - KĽÚČOVÉ SLOVÁ PODĽA ODPADU: útrata na dopytoch bez konverzie zoskupená podľa slova, ktoré ich
        spustilo. Často je chybné slovo alebo jeho typ zhody, nie stovka jeho dopytov. Verdikt pri
        slove sa počíta z jeho ÚPLNÝCH metrík (keyword_view), teda aj z dopytov, ktoré report výrazov
        skrýva, a z CVR jeho kampane. Slovo bez úplných metrík ostáva neoverené.
      - KĽÚČOVÉ SLOVÁ OD SPUSTENIA: aktívne slová hodnotené za celý čas, čo sú v účte, nie za okno.
        Slovo s tuctom kliknutí mesačne prah v 90-dňovom okne nikdy nedosiahne, hoci za rok minulo
        násobok. Vypíše slová bez konverzie od spustenia (nad prahom / sledovať) a slová, ktoré sú
        v okne bez konverzie, ale dlhodobo konvertujú (tie sa pre ticho v okne nevypínajú). Prah sa
        počíta z CVR kampane za TO ISTÉ obdobie, aby zmena merania nezvýhodnila staré ani nové slová.
      - VÍŤAZNÉ DOPYTY: dopyty s konverziou, ktoré nie sú kľúčovým slovom (kandidáti na presnú zhodu),
        a dopyty, ktoré kľúčovým slovom sú, ale návštevnosť im chodí cez iné slovo. Pri každom overí,
        či ho neblokuje existujúce negatívum, a uvedie odhad miery konverzie po zohľadnení objemu
        (Empirical Bayes): konverzia z jedného či dvoch klikov je náhoda, nie 100 % miera.

      - TÉMY DOPYTOV VRÁTANE SKRYTÝCH (campaign_search_term_insight, Search a PMax, dlhé okno): témy pokrývajú
        všetky kliknutia vo vyhľadávaní, aj skryté; náklady Google nedáva, odhad = kliknutia × CPC kampane
        (pri PMax len z jej vyhľadávania, bez obsahovej siete a YouTube). Témy bez konverzie
        nad prahom 3 / CVR kampane a na sledovanie. Téma s konverziou zároveň vetuje n-gram, ktorý obsahuje
        celými slovami (ZABLOKOVANÉ TÉMOU): frázové negatívum by vyplo aj konvertujúce skryté dopyty.

    Skript len číta a počíta. Nič do účtu nezapisuje — negatíva navrhuje človek/Claude nad výstupom.

POUŽITIE
    python3 scripts/ngram_search_terms.py --customer-id 1234567890
    python3 scripts/ngram_search_terms.py --customer-id 1234567890 --login-customer-id 1234567890
    python3 scripts/ngram_search_terms.py --customer-id 1234567890 --days 90 --min-cost 5 --json out.json

    --customer-id        ID účtu bez pomlčiek (povinné)
    --login-customer-id  MCC, cez ktoré sa k účtu pristupuje (default: GOOGLE_ADS_CUSTOMER_ID = hlavné MCC).
                         Účty pod iným MCC vyžadujú vlastné MCC, napr. 1000804825.
    --days               hlavné okno analýzy v dňoch (default 30)
    --lookback-days      dlhé okno pre poistku (default 90)
    --min-cost           minimálny náklad n-gramu, aby sa dostal medzi kandidátov (default 3.0)
    --top                koľko kandidátov vypísať na každú dĺžku n-gramu (default 20)
    --campaign-contains  filter na podreťazec v názve kampane (napr. "brand")
    --json               ulož kompletný výstup aj ako JSON

NASTAVENIE
    Prihlasovacie údaje sa berú z premenných prostredia (viď CLAUDE.md):
    GOOGLE_ADS_CLIENT_ID, GOOGLE_ADS_CLIENT_SECRET,
    GOOGLE_ADS_REFRESH_TOKEN, GOOGLE_ADS_CUSTOMER_ID.
"""

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)
import argparse
import json
import math
import os
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import date, timedelta

from google.ads.googleads.client import GoogleAdsClient

from negative_conflicts import fetch_pmax_terms
import stat_models                                                  # rovnaký priečinok

# Slovenské a české spojky/predložky — samostatne nemajú výpovednú hodnotu, v 1-gramoch ich preskakujeme.
STOPWORDS = {
    "a", "aj", "ale", "alebo", "ako", "az", "až", "bez", "do", "ci", "či", "je", "k", "ke", "ku",
    "na", "nad", "nie", "o", "od", "po", "pod", "pre", "pri", "pro", "s", "sa", "se", "so", "u",
    "v", "ve", "vo", "z", "za", "ze", "zo", "the", "for", "and",
}

TOKEN_RE = re.compile(r"[^\w]+", re.UNICODE)

# Dopyty existujú len vo vyhľadávaní (Google + partneri). Obsahová sieť a YouTube ich nemajú,
# preto sa do základu pre viditeľnosť nerátajú.
SEARCH_NETWORKS = {"SEARCH", "SEARCH_PARTNERS"}

# Podiel skrytých nákladov, od ktorého treba závery o jednotlivých dopytoch brať s rezervou.
# Konvencia z praxe, nie číslo od Googlu.
HIDDEN_WARN_SHARE = 0.40

CHANNEL_LABELS = {"SEARCH": "Search", "SHOPPING": "Shopping", "PERFORMANCE_MAX": "PMax"}

# Od koľkých konverzií v okne sa prah slova počíta z CVR jeho kampane. Pod tým je CVR kampane
# odhad z pár prípadov a použije sa CVR Search kampaní účtu (core-ppc-reasoning.md, sekcia 4).
MIN_CONV_FOR_CAMPAIGN_CVR = 10
MIN_CLICKS_FOR_CAMPAIGN_CVR = 200   # len pre odhad miery víťazných dopytov (visible_cvr)

# Odkiaľ sa berú metriky „od spustenia“. Mesačné členenie žiada konečný rozsah dátumov; sledované účty
# staršie dáta nemajú.
LIFETIME_START = "2015-01-01"


def build_client(login_customer_id: str) -> GoogleAdsClient:
    return GoogleAdsClient.load_from_dict({
        "client_id": os.environ["GOOGLE_ADS_CLIENT_ID"],
        "client_secret": os.environ["GOOGLE_ADS_CLIENT_SECRET"],
        "refresh_token": os.environ["GOOGLE_ADS_REFRESH_TOKEN"],
        "login_customer_id": login_customer_id,
        "use_proto_plus": True,
    })


def date_range(days: int) -> tuple[str, str]:
    """Explicitný rozsah do včerajška. GAQL pozná len literály LAST_7/14/30_DAYS,
    takže pre ľubovoľné okno (90 dní) sa musí použiť BETWEEN."""
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    return start.isoformat(), end.isoformat()


def fetch_search_terms(ga_service, customer_id: str, days: int, campaign_contains: str | None):
    """Dopyty za posledných `days` dní (do včerajška): search_term_view (Search a Shopping) a pri Performance Max
    campaign_search_term_view, lebo search_term_view PMax neobsahuje. Vracia zoznam dictov s kľúčom channel."""
    start, end = date_range(days)
    query = f"""
        SELECT search_term_view.search_term,
               campaign.id,
               campaign.name,
               campaign.advertising_channel_type,
               metrics.impressions,
               metrics.clicks,
               metrics.cost_micros,
               metrics.conversions,
               metrics.conversions_value
        FROM search_term_view
        WHERE segments.date BETWEEN '{start}' AND '{end}'
    """
    rows = []
    for row in ga_service.search(customer_id=customer_id, query=query):
        campaign_name = row.campaign.name
        if campaign_contains and campaign_contains.lower() not in campaign_name.lower():
            continue
        rows.append({
            "term": row.search_term_view.search_term,
            "campaign_id": row.campaign.id,
            "campaign": campaign_name,
            "channel": row.campaign.advertising_channel_type.name,
            "impressions": row.metrics.impressions,
            "clicks": row.metrics.clicks,
            "cost": row.metrics.cost_micros / 1e6,
            "conversions": row.metrics.conversions,
            "conv_value": row.metrics.conversions_value,
        })
    rows += [dict(r, channel="PERFORMANCE_MAX")
             for r in fetch_pmax_terms(ga_service, customer_id, days, campaign_contains)]
    return rows


def channel_summary(rows) -> dict:
    """Počet dopytov, náklady a konverzie podľa typu kampane (do hlavičky výstupu)."""
    summary = defaultdict(lambda: {"terms": 0, "cost": 0.0, "conversions": 0.0})
    for r in rows:
        s = summary[r.get("channel", "SEARCH")]
        s["terms"] += 1
        s["cost"] += r["cost"]
        s["conversions"] += r["conversions"]
    return dict(summary)


def fetch_search_totals(ga_service, customer_id: str, days: int, campaign_contains: str | None) -> dict:
    """Kliknutia a náklady Search, Shopping a PMax kampaní vo vyhľadávaní (Google + partneri), kľúč campaign.id.
    Základ pre podiel dopytov, ktoré report vyhľadávacích výrazov neukáže. PMax v obsahovej sieti a na YouTube
    sa nepočíta, tam dopyty nie sú."""
    start, end = date_range(days)
    query = f"""
        SELECT campaign.id, campaign.name, segments.ad_network_type,
               metrics.clicks, metrics.cost_micros
        FROM campaign
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type IN ('SEARCH', 'SHOPPING', 'PERFORMANCE_MAX')
    """
    totals = {}
    for row in ga_service.search(customer_id=customer_id, query=query):
        if row.segments.ad_network_type.name not in SEARCH_NETWORKS:
            continue
        if campaign_contains and campaign_contains.lower() not in row.campaign.name.lower():
            continue
        total = totals.setdefault(row.campaign.id,
                                  {"campaign": row.campaign.name, "clicks": 0, "cost": 0.0})
        total["clicks"] += row.metrics.clicks
        total["cost"] += row.metrics.cost_micros / 1e6
    return totals


def visibility(rows, totals: dict) -> dict:
    """Porovná kliknutia a náklady kampaní s tým, čo ukazuje report vyhľadávacích výrazov.
    Rozdiel sú dopyty skryté pod prahom súkromia Googlu."""
    visible = defaultdict(lambda: {"clicks": 0, "cost": 0.0})
    for row in rows:
        visible[row["campaign_id"]]["clicks"] += row["clicks"]
        visible[row["campaign_id"]]["cost"] += row["cost"]

    campaigns = []
    for campaign_id, total in totals.items():
        if total["clicks"] == 0:
            continue
        seen = visible.get(campaign_id, {"clicks": 0, "cost": 0.0})
        hidden_clicks = max(total["clicks"] - seen["clicks"], 0)
        hidden_cost = max(total["cost"] - seen["cost"], 0.0)
        campaigns.append({
            "campaign": total["campaign"],
            "clicks": total["clicks"],
            "cost": round(total["cost"], 2),
            "hidden_clicks": hidden_clicks,
            "hidden_cost": round(hidden_cost, 2),
            "hidden_cost_share": round(hidden_cost / total["cost"], 3) if total["cost"] else 0.0,
        })
    campaigns.sort(key=lambda c: c["hidden_cost"], reverse=True)

    clicks = sum(c["clicks"] for c in campaigns)
    cost = sum(c["cost"] for c in campaigns)
    hidden_clicks = sum(c["hidden_clicks"] for c in campaigns)
    hidden_cost = sum(c["hidden_cost"] for c in campaigns)
    return {
        "clicks": clicks,
        "cost": round(cost, 2),
        "hidden_clicks": hidden_clicks,
        "hidden_cost": round(hidden_cost, 2),
        "hidden_clicks_share": round(hidden_clicks / clicks, 3) if clicks else 0.0,
        "hidden_cost_share": round(hidden_cost / cost, 3) if cost else 0.0,
        "campaigns": campaigns,
    }


def history_days(ga_service, customer_id: str, days: int) -> int:
    """Koľko dní z okna `days` má účet reálne dáta (od prvého dňa so zobrazeniami do včerajška)."""
    start, end = date_range(days)
    query = f"""
        SELECT segments.date, metrics.impressions
        FROM customer
        WHERE segments.date BETWEEN '{start}' AND '{end}' AND metrics.impressions > 0
    """
    dates = [row.segments.date for row in ga_service.search(customer_id=customer_id, query=query)]
    if not dates:
        return 0
    return (date.fromisoformat(end) - date.fromisoformat(min(dates))).days + 1


def unique_cost(items, term_cost: dict) -> float:
    """Náklad nad JEDINEČNÝMI výrazmi. Súčet nákladov n-gramov by jeden dopyt započítal viackrát
    (výraz „a b c" je v n-grame „a", „b" aj „c")."""
    terms = set()
    for c in items:
        terms |= c["_terms"]
    return sum(term_cost.get(term, 0.0) for term in terms)


def tokenize(term: str) -> list[str]:
    return [t for t in TOKEN_RE.split(term.lower()) if t]


def ngrams(tokens: list[str], n: int) -> list[str]:
    if n == 1:
        return [t for t in tokens if t not in STOPWORDS]
    return [" ".join(tokens[i:i + n]) for i in range(len(tokens) - n + 1)]


def aggregate(rows, n: int):
    """Agreguje metriky na n-gramy. Jeden výraz prispeje do rovnakého n-gramu len raz."""
    agg = defaultdict(lambda: {
        "cost": 0.0, "clicks": 0, "impressions": 0, "conversions": 0.0,
        "conv_value": 0.0, "terms": set(), "channels": defaultdict(float),
    })
    for row in rows:
        for gram in set(ngrams(tokenize(row["term"]), n)):
            a = agg[gram]
            a["channels"][row.get("channel", "SEARCH")] += row["cost"]
            a["cost"] += row["cost"]
            a["clicks"] += row["clicks"]
            a["impressions"] += row["impressions"]
            a["conversions"] += row["conversions"]
            a["conv_value"] += row["conv_value"]
            a["terms"].add(row["term"])
    return agg


def fold(text: str) -> str:
    """Malé písmená bez diakritiky a interpunkcie. Kľúčové slová matchujú oba tvary, preto sa
    dopyt s kľúčovým slovom porovnáva takto."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))
    return " ".join(t for t in TOKEN_RE.split(plain) if t)


def n_min(cvr: float) -> int | None:
    """Počet kliknutí, pri ktorom je nula konverzií náhodou pravdepodobná na menej než 5 %
    (operations/frameworks/core-ppc-reasoning.md, sekcia 4)."""
    if not 0 < cvr < 1:
        return None
    return math.ceil(math.log(0.05) / math.log(1 - cvr))


def fetch_insights(ga_service, customer_id: str, days: int, campaign_contains: str | None) -> list[dict]:
    """Témy dopytov (campaign_search_term_insight) kampaní Search a Performance Max za `days` dní. Google do nich
    zaraďuje všetky dopyty vrátane tých, ktoré report vyhľadávacích výrazov skrýva; náklady pri nich nie sú.
    Pri PMax sa kliky, náklady a konverzie kampane berú len z vyhľadávania (Google + partneri), lebo témy obsahujú
    len ten diel; CPC a CVR z obsahovej siete by odhad skreslili. Dotaz ide po jednej kampani (API iný tvar
    neprijme)."""
    start, end = date_range(days)
    query = f"""
        SELECT campaign.id, campaign.name, campaign.advertising_channel_type, segments.ad_network_type,
               metrics.clicks, metrics.cost_micros, metrics.conversions
        FROM campaign
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type IN ('SEARCH', 'PERFORMANCE_MAX') AND metrics.clicks > 0
    """
    by_id: dict[int, dict] = {}
    for row in ga_service.search(customer_id=customer_id, query=query):
        if campaign_contains and campaign_contains.lower() not in row.campaign.name.lower():
            continue
        channel = row.campaign.advertising_channel_type.name
        if channel == "PERFORMANCE_MAX" and row.segments.ad_network_type.name not in SEARCH_NETWORKS:
            continue
        c = by_id.setdefault(row.campaign.id, {"campaign_id": row.campaign.id, "campaign": row.campaign.name,
                                               "channel": channel, "clicks": 0, "cost": 0.0, "conversions": 0.0,
                                               "categories": []})
        c["clicks"] += row.metrics.clicks
        c["cost"] += row.metrics.cost_micros / 1e6
        c["conversions"] += row.metrics.conversions
    campaigns = [c for c in by_id.values() if c["clicks"]]
    for c in campaigns:
        insight_query = f"""
            SELECT campaign_search_term_insight.category_label, metrics.clicks, metrics.conversions
            FROM campaign_search_term_insight
            WHERE segments.date BETWEEN '{start}' AND '{end}'
              AND campaign_search_term_insight.campaign_id = '{c["campaign_id"]}'
        """
        for row in ga_service.search(customer_id=customer_id, query=insight_query):
            c["categories"].append({"label": row.campaign_search_term_insight.category_label,
                                    "clicks": row.metrics.clicks, "conversions": row.metrics.conversions})
    return campaigns


def insight_veto(gram: str, converting_labels: list[str]) -> list[str]:
    """Témy s konverziou, ktoré n-gram obsahujú ako celé slová za sebou. Frázové negatívum na taký n-gram
    by zablokovalo aj skryté dopyty, ktoré konvertujú."""
    tokens = fold(gram).split()
    if not tokens:
        return []
    hits = []
    for label in converting_labels:
        words = fold(label).split()
        if any(words[i:i + len(tokens)] == tokens for i in range(len(words) - len(tokens) + 1)):
            hits.append(label)
    return hits


def hidden_themes(campaigns: list[dict], min_clicks: int = 10) -> tuple[list[dict], dict]:
    """Témy bez konverzie. Prah kliknutí z CVR kampane (pod MIN_CONV_FOR_CAMPAIGN_CVR konverzií z CVR všetkých
    analyzovaných kampaní): od neho by nula pri CVR kampane bola neobvyklá (pod 5 %). Náklad je odhad: kliknutia × priemerné CPC kampane.
    Vracia (témy so stavom „nad prahom“ alebo „sledovať“, pokrytie: kliknutia v témach, bez témy, kampaní)."""
    clicks = sum(c["clicks"] for c in campaigns)
    conversions = sum(c["conversions"] for c in campaigns)
    account_cvr = conversions / clicks if clicks else 0.0
    themes = []
    coverage = {"clicks": clicks, "in_categories": 0, "unlabeled": 0}
    for c in campaigns:
        cvr = c["conversions"] / c["clicks"] if c["clicks"] else 0.0
        if c["conversions"] < MIN_CONV_FOR_CAMPAIGN_CVR:
            cvr = account_cvr
        threshold = n_min(cvr)
        cpc = c["cost"] / c["clicks"] if c["clicks"] else 0.0
        for cat in c["categories"]:
            coverage["in_categories"] += cat["clicks"]
            if not cat["label"]:
                coverage["unlabeled"] += cat["clicks"]
                continue
            if cat["conversions"] > 0 or cat["clicks"] < min_clicks:
                continue
            themes.append({"label": cat["label"], "campaign": c["campaign"], "clicks": cat["clicks"],
                           "est_cost": round(cat["clicks"] * cpc, 2), "threshold": threshold,
                           "status": "nad prahom" if threshold and cat["clicks"] >= threshold else "sledovať"})
    themes.sort(key=lambda t: (t["status"] != "nad prahom", -t["est_cost"]))
    return themes, coverage


def fetch_terms_by_keyword(ga_service, customer_id: str, days: int, campaign_contains: str | None):
    """Výrazy Search kampaní spolu so slovom, ktoré ich spustilo. Shopping tu nie je, nemá kľúčové slová."""
    start, end = date_range(days)
    query = f"""
        SELECT search_term_view.search_term, search_term_view.status,
               campaign.id, campaign.name, ad_group.id, ad_group.name,
               segments.keyword.info.text, segments.keyword.info.match_type,
               metrics.clicks, metrics.cost_micros, metrics.conversions, metrics.conversions_value
        FROM search_term_view
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type = 'SEARCH'
    """
    rows = []
    for row in ga_service.search(customer_id=customer_id, query=query):
        if campaign_contains and campaign_contains.lower() not in row.campaign.name.lower():
            continue
        rows.append({
            "term": row.search_term_view.search_term,
            "status": row.search_term_view.status.name,
            "campaign_id": row.campaign.id, "campaign": row.campaign.name,
            "ad_group_id": row.ad_group.id, "ad_group": row.ad_group.name,
            "keyword": row.segments.keyword.info.text,
            "match": row.segments.keyword.info.match_type.name,
            "clicks": row.metrics.clicks,
            "cost": row.metrics.cost_micros / 1e6,
            "conversions": row.metrics.conversions,
            "conv_value": row.metrics.conversions_value,
        })
    return rows


def fetch_keyword_totals(ga_service, customer_id: str, days: int, campaign_contains: str | None) -> dict:
    """Úplné metriky kľúčových slov Search kampaní za okno, vrátane dopytov, ktoré report výrazov
    skrýva. Kľúč (ad_group.id, text, typ zhody) ako pri výrazoch so spúšťajúcim slovom."""
    start, end = date_range(days)
    query = f"""
        SELECT campaign.id, campaign.name, ad_group.id,
               ad_group_criterion.keyword.text, ad_group_criterion.keyword.match_type,
               metrics.clicks, metrics.cost_micros, metrics.conversions
        FROM keyword_view
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type = 'SEARCH'
    """
    totals = {}
    for row in ga_service.search(customer_id=customer_id, query=query):
        if campaign_contains and campaign_contains.lower() not in row.campaign.name.lower():
            continue
        key = (row.ad_group.id, row.ad_group_criterion.keyword.text,
               row.ad_group_criterion.keyword.match_type.name)
        total = totals.setdefault(key, {"campaign_id": row.campaign.id,
                                        "clicks": 0, "cost": 0.0, "conversions": 0.0})
        total["clicks"] += row.metrics.clicks
        total["cost"] += row.metrics.cost_micros / 1e6
        total["conversions"] += row.metrics.conversions
    return totals


def campaign_thresholds(totals: dict) -> tuple[dict, int | None, float]:
    """Prah kliknutí pre každú kampaň z úplných metrík jej slov: campaign.id -> (prah, CVR, zdroj).
    Vracia aj prah a CVR Search kampaní účtu, ktoré sa použijú pri kampani s málo konverziami."""
    campaigns = defaultdict(lambda: {"clicks": 0, "conversions": 0.0})
    for total in totals.values():
        campaigns[total["campaign_id"]]["clicks"] += total["clicks"]
        campaigns[total["campaign_id"]]["conversions"] += total["conversions"]
    clicks = sum(c["clicks"] for c in campaigns.values())
    conversions = sum(c["conversions"] for c in campaigns.values())
    account_cvr = conversions / clicks if clicks else 0.0
    account_n = n_min(account_cvr)

    thresholds = {}
    for campaign_id, c in campaigns.items():
        cvr = c["conversions"] / c["clicks"] if c["clicks"] else 0.0
        if c["conversions"] >= MIN_CONV_FOR_CAMPAIGN_CVR and n_min(cvr):
            thresholds[campaign_id] = (n_min(cvr), cvr, "kampane")
        else:
            thresholds[campaign_id] = (account_n, account_cvr, "účtu")
    return thresholds, account_n, account_cvr


def fetch_keyword_months(ga_service, customer_id: str, campaign_contains: str | None):
    """Mesačné metriky kľúčových slov Search kampaní od LIFETIME_START, všetky stavy slov.
    Vracia (slová, kampane, účet): slová s prvým mesiacom zobrazenia a súčtom za celý čas, kampane
    a účet ako mesiac -> [kliknutia, konverzie] na výpočet CVR za rovnaké obdobie."""
    _, end = date_range(1)
    query = f"""
        SELECT campaign.id, campaign.name, ad_group.id,
               ad_group_criterion.keyword.text, ad_group_criterion.keyword.match_type, segments.month,
               metrics.clicks, metrics.cost_micros, metrics.conversions
        FROM keyword_view
        WHERE segments.date BETWEEN '{LIFETIME_START}' AND '{end}'
          AND campaign.advertising_channel_type = 'SEARCH'
          AND metrics.impressions > 0
    """
    keywords = {}
    campaigns = defaultdict(lambda: defaultdict(lambda: [0, 0.0]))
    account = defaultdict(lambda: [0, 0.0])
    for row in ga_service.search(customer_id=customer_id, query=query):
        if campaign_contains and campaign_contains.lower() not in row.campaign.name.lower():
            continue
        month = row.segments.month[:7]
        key = (row.ad_group.id, row.ad_group_criterion.keyword.text,
               row.ad_group_criterion.keyword.match_type.name)
        kw = keywords.setdefault(key, {"campaign_id": row.campaign.id, "first": month,
                                       "clicks": 0, "cost": 0.0, "conversions": 0.0})
        kw["first"] = min(kw["first"], month)
        kw["clicks"] += row.metrics.clicks
        kw["cost"] += row.metrics.cost_micros / 1e6
        kw["conversions"] += row.metrics.conversions
        for bucket in (campaigns[row.campaign.id][month], account[month]):
            bucket[0] += row.metrics.clicks
            bucket[1] += row.metrics.conversions
    return keywords, campaigns, account


def lifetime_threshold(kw: dict, campaigns: dict, account: dict) -> tuple[int | None, float, str]:
    """Prah kliknutí pre slovo od jeho prvého mesiaca: CVR jeho kampane za to isté obdobie,
    pri málo konverziách CVR Search kampaní účtu za to isté obdobie."""
    def since(months: dict) -> tuple[int, float]:
        rows = [v for month, v in months.items() if month >= kw["first"]]
        return sum(v[0] for v in rows), sum(v[1] for v in rows)

    clicks, conversions = since(campaigns[kw["campaign_id"]])
    basis = "kampane"
    if conversions < MIN_CONV_FOR_CAMPAIGN_CVR:
        clicks, conversions = since(account)
        basis = "účtu"
    cvr = conversions / clicks if clicks else 0.0
    return n_min(cvr), cvr, basis


def keywords_by_waste(rows) -> list[dict]:
    """Útrata na dopytoch bez konverzie zoskupená podľa spúšťajúceho kľúčového slova."""
    term_conv = defaultdict(float)          # (skupina, slovo, dopyt) -> konverzie
    for r in rows:
        term_conv[(r["ad_group_id"], r["keyword"], r["match"], r["term"])] += r["conversions"]

    keywords = {}
    for r in rows:
        key = (r["ad_group_id"], r["keyword"], r["match"])
        kw = keywords.setdefault(key, {
            "keyword": r["keyword"] or "(bez kľúčového slova)", "match": r["match"],
            "campaign_id": r["campaign_id"], "campaign": r["campaign"],
            "ad_group_id": r["ad_group_id"], "ad_group": r["ad_group"],
            "cost": 0.0, "clicks": 0, "conversions": 0.0, "waste": 0.0, "terms": set(),
        })
        kw["cost"] += r["cost"]
        kw["clicks"] += r["clicks"]
        kw["conversions"] += r["conversions"]
        kw["terms"].add(r["term"])
        if term_conv[(r["ad_group_id"], r["keyword"], r["match"], r["term"])] == 0:
            kw["waste"] += r["cost"]
    result = sorted(keywords.values(), key=lambda k: k["waste"], reverse=True)
    for kw in result:
        kw["terms"] = len(kw["terms"])
    return result


def fetch_inactive_keywords(ga_service, customer_id: str, campaign_contains: str | None) -> dict:
    """Pozastavené kľúčové slová Searchu (slovo, skupina alebo kampaň PAUSED, nie odstránené): text bez diakritiky
    -> zoznam (kampaň, skupina, zhoda, id skupiny, čo je pozastavené). Víťazný dopyt zhodný s takým slovom nie je
    kandidát na nové slovo: slovo existuje a niekto ho vypol."""
    query = """
        SELECT campaign.name, campaign.status, ad_group.id, ad_group.name, ad_group.status,
               ad_group_criterion.status, ad_group_criterion.keyword.text, ad_group_criterion.keyword.match_type
        FROM ad_group_criterion
        WHERE ad_group_criterion.type = 'KEYWORD' AND ad_group_criterion.negative = FALSE
          AND ad_group_criterion.status IN ('ENABLED', 'PAUSED')
          AND ad_group.status IN ('ENABLED', 'PAUSED') AND campaign.status IN ('ENABLED', 'PAUSED')
          AND campaign.experiment_type = 'BASE' AND campaign.advertising_channel_type = 'SEARCH'
    """
    out = defaultdict(list)
    for row in ga_service.search(customer_id=customer_id, query=query):
        if campaign_contains and campaign_contains.lower() not in row.campaign.name.lower():
            continue
        why = ("slovo" if row.ad_group_criterion.status.name == "PAUSED" else
               "skupina" if row.ad_group.status.name == "PAUSED" else
               "kampaň" if row.campaign.status.name == "PAUSED" else None)
        if why:
            out[fold(row.ad_group_criterion.keyword.text)].append(
                (row.campaign.name, row.ad_group.name, row.ad_group_criterion.keyword.match_type.name,
                 row.ad_group.id, why))
    return out


def winning_terms(rows, active_keywords: dict, inactive_keywords: dict | None = None
                  ) -> tuple[list[dict], list[dict]]:
    """Dopyty s konverziou: (nie sú kľúčovým slovom, sú ním v inej skupine, ale chodia cez iné slovo).
    `active_keywords`: text kľúčového slova bez diakritiky -> zoznam (kampaň, skupina, zhoda, id skupiny).
    `inactive_keywords` (fetch_inactive_keywords): dopyt zhodný s pozastaveným slovom ostáva medzi „nie sú slovom“,
    ale dostane "paused" (kde a čo je pozastavené) a nenavrhuje sa ako nové slovo. Rovnako dopyt, ktorý spustilo
    slovo s tým istým textom, ktoré dnes aktívne nie je (pozastavený Search: itpodpora, notebookbazar 12/2026). Overenie
    1. 12. 2026: 6 z 30 víťazných dopytov, napr. notebookbazar „notebook bazar“ 8,2 konv. pri pozastavenom „notebook bazar“ [BROAD]
    v tej istej skupine. Konverzie pod 0,5 sú frakčná atribúcia a za víťaza sa nerátajú."""
    terms = {}
    for r in rows:
        t = terms.setdefault((r["ad_group_id"], r["term"]), {
            "term": r["term"], "campaign_id": r["campaign_id"], "campaign": r["campaign"],
            "ad_group_id": r["ad_group_id"], "ad_group": r["ad_group"],
            "clicks": 0, "cost": 0.0, "conversions": 0.0, "conv_value": 0.0, "_triggers": defaultdict(int),
        })
        t["clicks"] += r["clicks"]
        t["cost"] += r["cost"]
        t["conversions"] += r["conversions"]
        t["conv_value"] += r["conv_value"]
        t["_triggers"][(r["keyword"], r["match"])] += r["clicks"]

    unbid, misrouted = [], []
    for t in terms.values():
        triggers = t.pop("_triggers")
        (t["keyword"], t["match"]), _ = max(triggers.items(), key=lambda kv: kv[1])
        t["other_triggers"] = len(triggers) - 1
        if t["conversions"] < 0.5:
            continue
        homes = active_keywords.get(fold(t["term"]))
        if not homes:
            paused = list((inactive_keywords or {}).get(fold(t["term"]), []))
            if not paused and fold(t["keyword"]) == fold(t["term"]):
                paused = [(t["campaign"], t["ad_group"], t["match"], t["ad_group_id"], "slovo už nie je aktívne")]
            if paused:
                # Najprv výskyt v tej istej skupine: tam je zapnutie najjednoduchšie.
                paused.sort(key=lambda p: p[3] != t["ad_group_id"])
                t["paused"] = [list(p) for p in paused]
            unbid.append(t)
        elif all(home[3] != t["ad_group_id"] for home in homes):
            t["home"] = list(homes[0][:3])
            misrouted.append(t)
    unbid.sort(key=lambda t: t["conversions"], reverse=True)
    misrouted.sort(key=lambda t: t["conversions"], reverse=True)
    return unbid, misrouted


def shrink_terms(terms: list[dict], campaign_cvr: dict[int, float], pool: list[dict] | None = None) -> dict:
    """Odhad miery konverzie dopytu po zohľadnení objemu (Empirical Bayes, Gamma–Poisson), od 12. 11. 2026.

    Dopyt s 1 klikom a 1 konverziou má surovú mieru 100 %, čo o ňom nič nehovorí. Model: konverzie dopytu ~
    Poisson(kliky × CVR dopytov kampane × θ), θ ~ Gamma so stredom okolo 1. Rozptyl θ sa odhadne zo všetkých
    dopytov `pool` (aj tých bez konverzie; predvolene `terms`): koľko sa dopyty naozaj líšia od svojej kampane nad
    rámec náhody. Odhad dopytu = CVR × (konverzie + α) ÷ (očakávané konverzie + β). Pár klikov = odhad pri
    kampani, stovky klikov = odhad pri vlastnom výsledku. Ťahá sa ku kampani, nie k účtu: brand a nebrand majú
    mieru konverzie rádovo inú. `campaign_cvr` má byť z tých istých viditeľných dopytov (visible_cvr), nie z úplných
    metrík slov: viditeľné dopyty konvertujú inak než skryté a porovnanie by bolo posunuté (Svetloshop SK 12. 11. 2026:
    +12 %).
    Rozptyl sa odhaduje zvlášť pre každú kampaň s aspoň MIN_CONV_FOR_CAMPAIGN_CVR konverziami a spolu pre ostatné:
    v súčte za účet sa rozdiely v jednej kampani stratia (notebookbazar 12. 11. 2026, brand). Keď sa dopyty kampane nelíšia
    nad rámec náhody (β None), odhad = miera kampane a "cvr_spread" je False.
    Každému dopytu z `terms` doplní "cvr_raw", "cvr_eb", "cvr_campaign" (None, keď kampaň mieru nemá alebo dopyt
    nemá kliky) a "cvr_spread". Vracia {"campaigns": {campaign_id: prior}, "rest": prior, "with_spread": počet
    kampaní s rozdielmi nad náhodu, "assessed": počet kampaní s vlastným odhadom}."""
    def expected(t: dict) -> float:
        return t["clicks"] * campaign_cvr.get(t["campaign_id"], 0.0)

    groups, conv = defaultdict(list), defaultdict(float)
    for t in (pool or terms):
        groups[t["campaign_id"]].append((expected(t), t["conversions"]))
        conv[t["campaign_id"]] += t["conversions"]
    own = {cid: stat_models.gamma_poisson_prior(pairs) for cid, pairs in groups.items()
           if conv[cid] >= MIN_CONV_FOR_CAMPAIGN_CVR}
    rest = stat_models.gamma_poisson_prior([p for cid, pairs in groups.items() if cid not in own for p in pairs])
    for t in terms:
        cvr, prior = campaign_cvr.get(t["campaign_id"], 0.0), own.get(t["campaign_id"], rest)
        t["cvr_raw"] = t["conversions"] / t["clicks"] if t["clicks"] else None
        theta = stat_models.shrunk_rate(expected(t), t["conversions"], prior) if cvr and t["clicks"] else None
        t["cvr_spread"] = theta is not None and prior["beta"] is not None
        if theta is not None and prior["beta"] is None:
            theta = 1.0
        t["cvr_campaign"] = cvr or None
        t["cvr_eb"] = cvr * theta if theta is not None else None
    return {"campaigns": own, "rest": rest, "assessed": len(own),
            "with_spread": sum(1 for p in own.values() if p["beta"] is not None)}


def visible_cvr(pool: list[dict]) -> dict[int, float]:
    """Miera konverzie viditeľných dopytov po kampaniach (campaign_id → CVR) ako stred pre shrink_terms.
    Vlastnú mieru má kampaň s aspoň MIN_CONV_FOR_CAMPAIGN_CVR konverziami alebo MIN_CLICKS_FOR_CAMPAIGN_CVR klikmi
    (nízka miera z veľa klikov je tiež informácia), inak mieru všetkých dopytov spolu. Bez druhej podmienky
    dostala nebrandová kampaň Svetloshop SK s mierou 0,4 % mieru účtu ťahanú brandom (12. 11. 2026)."""
    by = defaultdict(lambda: [0, 0.0])
    for t in pool:
        by[t["campaign_id"]][0] += t["clicks"]
        by[t["campaign_id"]][1] += t["conversions"]
    clicks, conv = sum(c for c, _ in by.values()), sum(k for _, k in by.values())
    overall = conv / clicks if clicks else 0.0
    return {cid: (k / c if c and k > 0 and (k >= MIN_CONV_FOR_CAMPAIGN_CVR or c >= MIN_CLICKS_FOR_CAMPAIGN_CVR)
                  else overall) for cid, (c, k) in by.items()}


def strong_winner(t: dict) -> bool:
    """✅ pri víťaznom dopyte: aspoň 2 konverzie a odhad miery konverzie aspoň na úrovni kampane.
    Bez odhadu (kampaň bez miery) rozhodujú len 2 konverzie ako pred 12. 11. 2026."""
    if t["conversions"] < 2:
        return False
    return t.get("cvr_eb") is None or t["cvr_eb"] >= t["cvr_campaign"]


def main() -> int:
    parser = argparse.ArgumentParser(description="N-gram analýza vyhľadávacích výrazov")
    parser.add_argument("--customer-id", required=True)
    parser.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--lookback-days", type=int, default=90)
    parser.add_argument("--min-cost", type=float, default=3.0)
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument("--campaign-contains")
    parser.add_argument("--json")
    args = parser.parse_args()

    client = build_client(args.login_customer_id)
    ga_service = client.get_service("GoogleAdsService")

    currency = next(iter(ga_service.search(
        customer_id=args.customer_id,
        query="SELECT customer.currency_code FROM customer",
    ))).customer.currency_code

    recent = fetch_search_terms(ga_service, args.customer_id, args.days, args.campaign_contains)
    if not recent:
        print(f"Za posledných {args.days} dní nie sú žiadne vyhľadávacie výrazy "
              f"(účet {args.customer_id}). Beží Search, Shopping alebo PMax kampaň?")
        return 0

    lookback = fetch_search_terms(
        ga_service, args.customer_id, args.lookback_days, args.campaign_contains
    )

    total_cost = sum(r["cost"] for r in recent)
    total_conv = sum(r["conversions"] for r in recent)
    print(f"Účet {args.customer_id} | {len(recent)} výrazov za {args.days} dní | "
          f"{total_cost:.2f} {currency} | {total_conv:.1f} konverzií")
    channels = channel_summary(recent)
    print("Zdroj dopytov: " + " · ".join(
        f"{CHANNEL_LABELS.get(ch, ch)} {s['terms']} výrazov / {s['cost']:.2f} {currency}"
        for ch, s in sorted(channels.items(), key=lambda kv: -kv[1]["cost"])))
    if "PERFORMANCE_MAX" in channels:
        print("  PMax nemá kľúčové slová: negatívum pri ňom over proti produktom vo feede, nie proti slovám. "
              "Sekcie o kľúčových slovách a víťazných dopytoch platia len pre Search.")
    vis = visibility(recent, fetch_search_totals(
        ga_service, args.customer_id, args.days, args.campaign_contains))
    if vis["clicks"]:
        print(f"Viditeľnosť dopytov: report ukazuje {(1 - vis['hidden_clicks_share']) * 100:.0f} % kliknutí a "
              f"{(1 - vis['hidden_cost_share']) * 100:.0f} % nákladov vo vyhľadávaní "
              f"(skrytých {vis['hidden_clicks']} kl. / {vis['hidden_cost']:.2f} {currency})")
        if vis["hidden_cost_share"] > HIDDEN_WARN_SHARE:
            print(f"⚠️  Skrytých je viac než {HIDDEN_WARN_SHARE * 100:.0f} % nákladov — závery o jednotlivých "
                  f"dopytoch ber s rezervou, opri sa o n-gramy a typy zhody.")
        if len(vis["campaigns"]) > 1:
            for c in vis["campaigns"][:5]:
                print(f"    skrytých {c['hidden_cost_share'] * 100:>3.0f} % | {c['hidden_cost']:>8.2f} z "
                      f"{c['cost']:>8.2f} {currency} | {c['campaign']}")
    print(f"Poistka: {len(lookback)} výrazov za {args.lookback_days} dní")
    insights = fetch_insights(ga_service, args.customer_id, args.lookback_days, args.campaign_contains)
    # Témy s konverziou (od 0,5, nižšie je frakčná atribúcia) vetujú n-gramy: konvertujú aj na skrytých dopytoch.
    converting_labels = sorted({cat["label"] for c in insights for cat in c["categories"]
                                if cat["label"] and cat["conversions"] >= 0.5})
    hist = history_days(ga_service, args.customer_id, args.lookback_days)
    if hist < args.lookback_days - 7:
        print(f"⚠️  Účet má dáta len za {hist} z {args.lookback_days} dní — poistka je čiastočná, "
              f"sezónne dopyty z obdobia pred tým neoverí. Rozhoduj opatrnejšie.")
    print()
    term_cost: dict[str, float] = defaultdict(float)
    for r in recent:
        term_cost[r["term"]] += r["cost"]

    result = {"customer_id": args.customer_id, "currency": currency,
              "days": args.days, "lookback_days": args.lookback_days,
              "history_days": hist, "visibility": vis, "channels": channels, "ngrams": {}}

    for n in (1, 2, 3):
        recent_agg = aggregate(recent, n)
        lookback_agg = aggregate(lookback, n)

        candidates = []
        for gram, a in recent_agg.items():
            if a["conversions"] > 0 or a["cost"] < args.min_cost:
                continue
            lb = lookback_agg.get(gram)
            lb_conv = lb["conversions"] if lb else 0.0
            lb_value = lb["conv_value"] if lb else 0.0
            candidates.append({
                "ngram": gram,
                "cost": round(a["cost"], 2),
                "clicks": a["clicks"],
                "impressions": a["impressions"],
                "terms": len(a["terms"]),
                "sample_terms": sorted(a["terms"])[:5],
                # Typ kampane, z ktorého náklad ide: negatívum patrí tam (PMax má vlastné negatíva kampane).
                "channels": {ch: round(cost, 2) for ch, cost in
                             sorted(a["channels"].items(), key=lambda kv: -kv[1])},
                # Poistka: ak fragment konvertoval v dlhšom okne, NEVYLUČOVAŤ.
                # Hodnoty pod 0.5 sú typicky frakčná/modelovaná atribúcia — slabý, nie nulový signál.
                "lookback_conversions": round(lb_conv, 2),
                "lookback_conv_value": round(lb_value, 2),
                "verdict": "OK" if lb_conv == 0 else ("HRANICNE" if lb_conv < 0.5 else "NEVYLUCOVAT"),
                "_terms": a["terms"],
            })
            veto = insight_veto(gram, converting_labels) if candidates[-1]["verdict"] != "NEVYLUCOVAT" else []
            if veto:
                candidates[-1].update(verdict="SKRYTE", insight_labels=veto[:3])

        candidates.sort(key=lambda c: c["cost"], reverse=True)
        result["ngrams"][f"{n}-gram"] = [{k: v for k, v in c.items() if k != "_terms"} for c in candidates]

        safe = [c for c in candidates if c["verdict"] == "OK"]
        borderline = [c for c in candidates if c["verdict"] == "HRANICNE"]
        blocked = [c for c in candidates if c["verdict"] == "NEVYLUCOVAT"]
        hidden = [c for c in candidates if c["verdict"] == "SKRYTE"]

        print(f"=== {n}-gramy: 0 konverzií za {args.days} dní a náklad ≥ {args.min_cost} {currency} ===")
        if not candidates:
            print("  (žiadni kandidáti)\n")
            continue

        def show(items, label):
            print(f"  {label} ({len(items)}):")
            if not items:
                print("    —")
                return
            for c in items[:args.top]:
                extra = "" if c["verdict"] == "OK" else \
                    f" | {c['lookback_conversions']} konv./{args.lookback_days} d"
                if len(channels) > 1:
                    extra += " | " + "+".join(CHANNEL_LABELS.get(ch, ch) for ch in c["channels"])
                print(f"    {c['cost']:>8.2f} {currency} | {c['clicks']:>4} kl. | {c['terms']:>3} výrazov | "
                      f"{c['ngram']:<32}{extra}")
                print(f"             napr.: {', '.join(c['sample_terms'][:3])}")

        show(safe, "KANDIDÁTI (0 konv. ani v dlhom okne)")
        show(borderline, "HRANIČNÉ (frakčná konverzia < 0,5 — rozhodni ručne)")
        blocked_cost = unique_cost(blocked, term_cost)
        print(f"  ZABLOKOVANÉ POISTKOU: {len(blocked)} fragmentov (dopyty spolu {blocked_cost:.2f} {currency}, "
              f"bez dvojitého počítania) má konverzie v {args.lookback_days}-dňovom okne — nevylučovať.")
        if blocked:
            print(f"    napr.: {', '.join(c['ngram'] for c in blocked[:5])}")
        if hidden:
            print(f"  ZABLOKOVANÉ TÉMOU: {len(hidden)} fragmentov (dopyty spolu {unique_cost(hidden, term_cost):.2f} "
                  f"{currency}) je v téme dopytov, ktorá konvertuje aj so skrytými dopytmi — frázovo nevylučovať.")
            for c in hidden[:5]:
                print(f"    {c['cost']:>8.2f} {currency} | {c['ngram']:<32} téma: {', '.join(c['insight_labels'])}")
        print()

    # --- Témy dopytov vrátane skrytých (campaign_search_term_insight), dlhé okno ---
    if insights:
        themes, coverage = hidden_themes(insights)
        result["insight_themes"] = themes
        print(f"=== Témy dopytov vrátane skrytých (Search a vyhľadávanie PMax, {args.lookback_days} dní) ===")
        if coverage["clicks"]:
            print(f"  Témy pokrývajú {coverage['in_categories'] / coverage['clicks'] * 100:.0f} % kliknutí Search "
                  f"kampaní a vyhľadávania PMax, z toho bez pomenovanej témy {coverage['unlabeled'] / coverage['clicks'] * 100:.0f} %. "
                  f"Náklady Google pri témach nedáva: odhad = kliknutia × priemerné CPC kampane.")
        over = [t for t in themes if t["status"] == "nad prahom"]
        watch = [t for t in themes if t["status"] == "sledovať"]
        print(f"  BEZ KONVERZIE NAD PRAHOM ({len(over)}): téma má toľko kliknutí, že pri CVR kampane by nula bola neobvyklá (pod 5 %).")
        for t in over[:args.top]:
            print(f"    ~{t['est_cost']:>8.2f} {currency} | {t['clicks']:>4} kl. (prah {t['threshold']}) | "
                  f"{t['label']:<36} | {t['campaign']}")
        if not over:
            print("    —")
        print(f"  SLEDOVAŤ: {len(watch)} tém s 10+ kliknutiami bez konverzie pod prahom"
              + (f", napr. {', '.join(t['label'] for t in watch[:5])}" if watch else "") + ".")
        print("  Téma je skupina dopytov, nie negatívum: najprv nájdi jej dopyty v reporte výrazov a n-gramoch, "
              "pri skrytých pomôže zúžiť zhodu alebo text reklamy a landing page.")
        print()

    # --- Search kampane: kľúčové slová podľa odpadu a víťazné dopyty (dlhé okno) ---
    kw_rows = fetch_terms_by_keyword(ga_service, args.customer_id, args.lookback_days,
                                     args.campaign_contains)
    if kw_rows:
        campaign_totals = defaultdict(lambda: {"cost": 0.0, "conversions": 0.0})
        for r in kw_rows:
            campaign_totals[r["campaign_id"]]["cost"] += r["cost"]
            campaign_totals[r["campaign_id"]]["conversions"] += r["conversions"]

        # Verdikt pri slove ide z jeho úplných metrík: report výrazov časť dopytov skrýva, takže slovo
        # bez konverzie na viditeľných dopytoch môže konvertovať na skrytých.
        kw_totals = fetch_keyword_totals(ga_service, args.customer_id, args.lookback_days,
                                         args.campaign_contains)
        thresholds, account_n, account_cvr = campaign_thresholds(kw_totals)

        # Aktívne kľúčové slová a negatíva: rovnaké funkcie ako pri kontrole konfliktov.
        from negative_conflicts import fetch_keywords, fetch_negatives, find_conflicts, tokenize as nc_tokenize
        from negative_conflicts import fold as nc_fold
        active_keywords = fetch_keywords(ga_service, args.customer_id, args.campaign_contains)
        life, life_campaigns, life_account = fetch_keyword_months(
            ga_service, args.customer_id, args.campaign_contains)

        print(f"=== Kľúčové slová podľa útraty na dopytoch bez konverzie (Search, {args.lookback_days} dní) ===")
        print("  Útrata bez konverzie je z viditeľných dopytov. Kliknutia, konverzie a verdikt sú z úplných "
              "metrík slova, teda aj zo skrytých dopytov.")
        if account_n:
            print(f"  Prah, od ktorého by nula konverzií bola neobvyklá (pod 5 %), sa počíta z CVR kampane. Kampaň pod "
                  f"{MIN_CONV_FOR_CAMPAIGN_CVR} konverzií berie CVR Search kampaní účtu: {account_n} kliknutí "
                  f"pri {account_cvr * 100:.1f} %.")
        else:
            print("  Prah sa nedá určiť (žiadne konverzie alebo kliknutia v okne) — slová len sleduj.")
        print("  Vysoký podiel útraty na dopytoch bez konverzie je pri dlhom chvoste bežný. "
              "Rozhoduje verdikt pri slove.")
        waste = [k for k in keywords_by_waste(kw_rows) if k["waste"] >= args.min_cost]
        for k in waste:
            full = kw_totals.get((k["ad_group_id"], k["keyword"], k["match"]))
            threshold, cvr, basis = thresholds.get(k["campaign_id"], (account_n, account_cvr, "účtu"))
            k["threshold"], k["cvr_basis"] = threshold, basis
            if not full:
                # Dopyty bez kľúčového slova (dynamické reklamy, AI Max) alebo slovo, ktoré report už nevracia.
                k["verdict"] = "neoverené"
                k["note"] = "neoverené — úplné metriky slova chýbajú, verdikt sa z viditeľných dopytov nerobí"
                continue
            k["full_clicks"], k["full_cost"] = full["clicks"], round(full["cost"], 2)
            k["full_conversions"] = round(full["conversions"], 2)
            if 0 < full["conversions"] < 0.5:
                # Frakčná alebo modelovaná atribúcia: slabý signál, nie dôkaz, že slovo konvertuje.
                k["verdict"] = "hraničné"
                k["note"] = (f"hraničné — {full['conversions']:.2f} konv. je frakčná atribúcia"
                             + (f", {full['clicks']} z {threshold} kliknutí" if threshold else "")
                             + "; rozhodni ručne")
            elif full["conversions"] > 0:
                hidden = full["conversions"] - k["conversions"]
                k["verdict"] = "konvertuje"
                k["note"] = (f"konvertuje, {full['cost'] / full['conversions']:.2f} {currency} za konverziu"
                             + (f" (z toho {hidden:.1f} konv. na skrytých dopytoch)" if hidden >= 0.05 else ""))
            elif threshold and full["clicks"] >= threshold:
                k["verdict"] = "nad prahom"
                k["note"] = (f"⛔ nad prahom bez konverzie ({full['clicks']} z {threshold} kliknutí, CVR {basis} "
                             f"{cvr * 100:.1f} %) — rieš slovo alebo typ zhody, nie jeho dopyty")
            elif threshold:
                k["verdict"] = "sledovať"
                k["note"] = f"sledovať ({full['clicks']} z {threshold} kliknutí, CVR {basis} {cvr * 100:.1f} %)"
            else:
                k["verdict"] = "bez prahu"
                k["note"] = "bez konverzie, prah sa nedá určiť"
            # Okno vidí len posledné mesiace. Čo slovo spravilo za celý čas v účte, môže verdikt obrátiť.
            since = life.get((k["ad_group_id"], k["keyword"], k["match"]))
            if since and since["clicks"] > full["clicks"]:
                k["since_launch"] = {"first": since["first"], "clicks": since["clicks"],
                                     "conversions": round(since["conversions"], 2)}
                k["note"] += (f" · od spustenia ({since['first']}): {since['clicks']} kl., "
                              f"{since['conversions']:.1f} konv.")
                if k["verdict"] == "nad prahom" and since["conversions"] >= 1:
                    k["note"] += " — dlhodobo konvertuje: prever, čo sa zmenilo, nepozastavuj naslepo"
        for k in waste[:args.top]:
            cost = k.get("full_cost") or k["cost"]
            share = min(k["waste"] / cost * 100, 100) if cost else 0
            clicks = k.get("full_clicks", k["clicks"])
            visible = f" (viditeľných {k['clicks']})" if clicks != k["clicks"] else ""
            print(f"    {k['waste']:>8.2f} {currency} ({share:>3.0f} % útraty slova) | {clicks:>4} kl.{visible} | "
                  f"{k.get('full_conversions', k['conversions']):>5.1f} konv. | {k['terms']:>3} dopytov | "
                  f"{k['keyword']} [{k['match']}] — {k['campaign']} / {k['ad_group']}")
            print(f"             {k['note']}")
        if not waste:
            print("    (žiadne slovo nad prahom nákladu)")
        print()
        result["keywords_by_waste"] = waste[:200]
        result["n_min"] = account_n

        # --- aktívne slová za celý čas v účte ---
        silent, quiet = [], []
        for kw in active_keywords:
            key = (kw["ad_group_id"], kw["text"], kw["match"])
            since = life.get(key)
            if not since:
                continue
            item = {"keyword": kw["text"], "match": kw["match"], "campaign": kw["campaign"],
                    "ad_group": kw["ad_group"], "first": since["first"], "clicks": since["clicks"],
                    "cost": round(since["cost"], 2), "conversions": round(since["conversions"], 2)}
            window = kw_totals.get(key, {"clicks": 0, "conversions": 0.0})
            item["window_clicks"], item["window_conversions"] = window["clicks"], round(window["conversions"], 2)
            if since["conversions"] < 0.5:
                threshold, cvr, basis = lifetime_threshold(since, life_campaigns, life_account)
                if not threshold or since["clicks"] < threshold / 2:
                    continue
                item.update(threshold=threshold, cvr=cvr, cvr_basis=basis,
                            verdict="nad prahom" if since["clicks"] >= threshold else "sledovať")
                silent.append(item)
            elif since["conversions"] >= 1 and window["conversions"] == 0:
                window_threshold = thresholds.get(since["campaign_id"], (account_n, account_cvr, "účtu"))[0]
                if window_threshold and window["clicks"] >= window_threshold / 2:
                    item["window_threshold"] = window_threshold
                    quiet.append(item)
        silent.sort(key=lambda i: (i["verdict"] != "nad prahom", -i["cost"]))
        quiet.sort(key=lambda i: -i["window_clicks"])

        print("=== Kľúčové slová od spustenia (Search, aktívne slová) ===")
        print("  Kliknutia a konverzie za celý čas slova v účte. Prah sa počíta z CVR kampane za to isté "
              "obdobie (kampaň pod")
        print(f"  {MIN_CONV_FOR_CAMPAIGN_CVR} konverzií berie CVR Search kampaní účtu). Zmenu merania skript "
              "nevidí: pri starom slove pozri log klienta.")
        print(f"  Bez konverzie od spustenia ({len(silent)}): ⛔ = nad prahom, · = sledovať (aspoň polovica prahu).")
        if not silent:
            print("    (žiadne)")
        for i in silent[:args.top]:
            mark = "⛔" if i["verdict"] == "nad prahom" else "· "
            fractional = f", {i['conversions']:.2f} frakčnej konv." if i["conversions"] > 0 else ""
            print(f"    {mark} {i['cost']:>8.2f} {currency} | {i['clicks']:>4} z {i['threshold']} kl."
                  f"{fractional} | od {i['first']} | v okne {i['window_clicks']} kl. | "
                  f"{i['keyword']} [{i['match']}] — {i['campaign']} / {i['ad_group']}")
            print(f"             CVR {i['cvr_basis']} za rovnaké obdobie {i['cvr'] * 100:.1f} %")
        if len(silent) > args.top:
            print(f"    … a ďalších {len(silent) - args.top} (všetky sú v --json)")
        print(f"  V okne bez konverzie, od spustenia konvertujú ({len(quiet)}): nevypínaj pre ticho v okne, "
              "pozri, čo sa zmenilo.")
        if not quiet:
            print("    (žiadne)")
        for i in quiet[:args.top]:
            print(f"    v okne {i['window_clicks']:>4} kl. bez konverzie (prah {i['window_threshold']}) | od "
                  f"{i['first']}: {i['clicks']} kl., {i['conversions']:.1f} konv., "
                  f"{i['cost'] / i['conversions']:.2f} {currency} za konv. | "
                  f"{i['keyword']} [{i['match']}] — {i['campaign']} / {i['ad_group']}")
        print()
        result["keywords_since_launch"] = {"no_conversion": silent[:200], "quiet_in_window": quiet[:200]}

        active = defaultdict(list)
        for kw in active_keywords:
            active[fold(kw["text"])].append((kw["campaign"], kw["ad_group"], kw["match"], kw["ad_group_id"]))
        unbid, misrouted = winning_terms(kw_rows, active,
                                         fetch_inactive_keywords(ga_service, args.customer_id, args.campaign_contains))

        # Odhad miery konverzie po zohľadnení objemu: rozptyl medzi dopytmi zo všetkých dopytov okna (aj bez
        # konverzie), stred = miera konverzie viditeľných dopytov kampane (pri málo konverziách všetkých spolu).
        pool: dict = {}
        for r in kw_rows:
            a = pool.setdefault((r["ad_group_id"], r["term"]),
                                {"campaign_id": r["campaign_id"], "clicks": 0, "conversions": 0.0})
            a["clicks"] += r["clicks"]
            a["conversions"] += r["conversions"]
        eb_prior = shrink_terms(unbid, visible_cvr(list(pool.values())), list(pool.values()))

        # Kontrola naopak: neblokuje navrhované kľúčové slovo existujúce negatívum?
        negatives, _ = fetch_negatives(ga_service, args.customer_id)
        proposals = []
        for t in unbid:
            tokens = nc_tokenize(t["term"])
            proposals.append({"campaign_id": t["campaign_id"], "campaign": t["campaign"],
                              "ad_group_id": t["ad_group_id"], "ad_group": t["ad_group"],
                              "text": t["term"], "match": "EXACT", "tokens": tokens,
                              "ftokens": nc_fold(tokens), "_ref": t})
        for hit in find_conflicts(proposals, negatives):
            neg = hit["negatives"][0]
            hit["keyword"]["_ref"]["blocked_by"] = f"\"{neg['text']}\" [{neg['match']}] · {neg['source']}"

        print(f"=== Víťazné dopyty, ktoré nie sú kľúčovým slovom (Search, {args.lookback_days} dní) ===")
        print("  Kandidáti na kľúčové slovo v presnej zhode. ✅ = aspoň 2 konverzie a odhad miery konverzie aspoň na "
              "úrovni dopytov kampane, · = slabý signál (jedna konverzia alebo odhad pod kampaňou), ⏸ = slovo "
              "existuje pozastavené (nie kandidát na nové slovo).")
        if eb_prior["with_spread"] or eb_prior["rest"]["beta"] is not None:
            print(f"  Odhad miery konverzie zohľadňuje objem (Empirical Bayes): dopyty sa nad rámec náhody líšia "
                  f"v {eb_prior['with_spread']} z {eb_prior['assessed']} kampaní s dosť konverziami; tam je pri dopyte "
                  f"odhad, inde platí miera kampane a ✅ rozhoduje počet konverzií.")
        else:
            print("  Odhad miery konverzie: dopyty sa od svojich kampaní nelíšia nad rámec náhody. Surová miera dopytu "
                  "s pár klikmi nič nehovorí, ber mieru jeho kampane; ✅ rozhoduje len počet konverzií.")
        print("  Cenu za konverziu porovnaj s cieľom z briefu; nad cieľom dopyt nepovyšuj.")
        if not unbid:
            print("    (žiadne)")
        for t in unbid[:args.top]:
            cpa = t["cost"] / t["conversions"]
            camp = campaign_totals[t["campaign_id"]]
            camp_cpa = camp["cost"] / camp["conversions"] if camp["conversions"] else None
            versus = ""
            if camp_cpa:
                versus = " (pod priemerom kampane)" if cpa <= camp_cpa else f" (kampaň {camp_cpa:.2f})"
            value = f" | hodnota {t['conv_value']:.0f}, ROAS {t['conv_value'] / t['cost']:.1f}" \
                if t["conv_value"] > 0 and t["cost"] > 0 else ""
            mark = "⏸ " if t.get("paused") else "✅" if strong_winner(t) else "· "
            print(f"    {mark} {t['conversions']:>5.1f} konv. | {cpa:>7.2f} {currency} za konv.{versus}{value} | "
                  f"{t['clicks']:>3} kl. | {t['term']}")
            if t.get("cvr_spread"):
                print(f"             miera konverzie: odhad {t['cvr_eb'] * 100:.1f} % (surová {t['cvr_raw'] * 100:.0f} %, "
                      f"dopyty kampane {t['cvr_campaign'] * 100:.1f} %)")
            more = f" (+{t['other_triggers']} ďalšie slová)" if t["other_triggers"] else ""
            print(f"             cez „{t['keyword']}“ [{t['match']}]{more} — {t['campaign']} / {t['ad_group']}")
            if t.get("paused"):
                p = t["paused"][0]
                where = "tá istá skupina" if p[3] == t["ad_group_id"] else f"{p[0]} / {p[1]}"
                extra = f" (+{len(t['paused']) - 1} ďalšie výskyty)" if len(t["paused"]) > 1 else ""
                print(f"             ⏸ slovo existuje pozastavené ({p[4]}; {where} [{p[2]}]){extra}: nepridávať "
                      f"nové, zvážiť zapnutie; prečo sa vyplo, over v logu klienta, archíve zmien alebo change_event")
            if t.get("blocked_by"):
                print(f"             ⚠️  ako kľúčové slovo by ho blokovalo negatívum {t['blocked_by']}")
        if len(unbid) > args.top:
            print(f"    … a ďalších {len(unbid) - args.top} (všetky sú v --json)")
        print()

        print(f"=== Dopyty, ktoré sú kľúčovým slovom v inej skupine (Search, {args.lookback_days} dní) ===")
        print("  Pri presune pridaj do pôvodnej skupiny negatívum, inak si skupiny dopyt preberajú.")
        if not misrouted:
            print("    (žiadne)")
        for t in misrouted[:args.top]:
            home = t["home"]
            print(f"    {t['conversions']:>5.1f} konv. | {t['clicks']:>3} kl. | {t['term']}")
            print(f"             chodí cez „{t['keyword']}“ [{t['match']}] — {t['campaign']} / {t['ad_group']}")
            print(f"             slovo existuje v: {home[0]} / {home[1]} [{home[2]}]")
        print()
        result["winning_terms"] = unbid[:200]
        result["winning_terms_prior"] = eb_prior
        result["misrouted_terms"] = misrouted[:200]

    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2)
        print(f"JSON uložený: {args.json}")

    return 0


if __name__ == "__main__":
    sys.exit(main())

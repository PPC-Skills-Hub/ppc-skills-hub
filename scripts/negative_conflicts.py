#!/usr/bin/env python3
"""
Konflikty negatívnych kľúčových slov (Google Ads)
=================================================

ÚČEL
    Nájde negatívne kľúčové slová, ktoré už v účte sú a blokujú kľúčové slová, na ktoré účet
    bidduje. V rozhraní Google Ads to nevidno: kľúčové slovo je „Aktívne", len nemá zobrazenia.

    Skript rešpektuje dosah negatíva:
        zoznam na úrovni účtu    -> všetky kampane
        zdieľaný zoznam          -> len kampane, ku ktorým je priradený
        negatívum kampane        -> reklamné skupiny tej kampane
        negatívum rekl. skupiny  -> len tá skupina

    Negatíva porovnáva doslovne, lebo nepoznajú blízke varianty (množné číslo, skloňovanie,
    diakritika):
        voľná zhoda    -> blokuje, ak sú v kľúčovom slove všetky slová negatíva (ľubovoľné poradie)
        frázová zhoda  -> blokuje, ak kľúčové slovo obsahuje negatívum ako súvislú frázu
        presná zhoda   -> blokuje len slovo za slovom zhodný text

    Typ konfliktu:
        PRIAMY      negatívum blokuje vlastný text kľúčového slova; prejsť môžu už len blízke
                    varianty (iný tvar slova)
        CIASTOCNY   presné negatívum proti frázovému/voľnému kľúčovému slovu: blokuje len dopyt
                    zhodný s textom, dlhšie dopyty prejdú
        DIAKRITIKA  zhoda až po odstránení diakritiky („práca" vs. „praca"): text kľúčového slova
                    blokovaný nie je, ale dopyty napísané v druhom tvare áno

    Konflikty radí podľa škody: najprv kľúčové slová, ktoré v dlhom okne konvertovali, potom tie
    bez zobrazení v krátkom okne (ticho mŕtve), nakoniec tie, ktoré sa napriek negatívu zobrazujú.

    LIMIT: porovnáva sa TEXT kľúčových slov, nie reálne dopyty. Negatívum môže blokovať dopyty,
    ktoré by kľúčové slovo chytilo, aj keď sa s jeho textom nezhoduje. Čistý výsledok znamená
    „žiadne kľúčové slovo nie je zabité priamo", nie „nič sa neblokuje".

    Skript len číta. Nič do účtu nezapisuje — o odstránení alebo zúžení negatíva rozhoduje človek.

    REŽIM KANDIDÁTOV (--candidates): namiesto existujúcich negatív preverí zoznam slov, ktoré sa
    ešte len chystáš pridať (napr. univerzálny zoznam zo Search skillu). Ukáže, ktorý kandidát by
    zablokoval aktívne kľúčové slovo alebo dopyt, ktorý v dlhom okne konvertoval. Kandidáti sa
    posudzujú, akoby platili pre celý účet. Vypíše aj dosah: koľko dopytov kampane by kandidáti
    zablokovali. Nad 10 % dopytov kampane je chyba v kľúčových slovách alebo type zhody a negatíva
    ju len zakrývajú.

    REŽIM NOVÝCH KĽÚČOVÝCH SLOV (--new-keywords): opačný smer než --candidates. Preverí zoznam
    KĽÚČOVÝCH SLOV, ktoré sa chystáš pridať, proti negatívam, ktoré už v účte sú: zoznamy účtu,
    zdieľané zoznamy a negatíva kampaní. Ukáže, v ktorých bežiacich Search kampaniach by slovo
    negatívum blokovalo (s --campaign-contains len v cieľovej kampani). Negatíva reklamných skupín
    vypíše zvlášť, lebo skupina nového slova ešte nie je známa.

    REŽIM ÚNIKOV (--leaks): nájde existujúce negatíva, popri ktorých prechádzajú dopyty v inom
    diakritickom tvare (negatívum „lumex" neblokuje dopyt „lumex"). Ku každému vypíše tvar,
    ktorý chýba, a dopyty, ktoré sa napriek negatívu zobrazili. Úniky hľadá v krátkom okne, ale
    poistku počíta nad dlhým: zistí, ktoré konvertujúce dopyty z dlhého okna by chýbajúci tvar
    zablokoval (rovnaký typ zhody a dosah ako pôvodné negatívum), aj keď sa v krátkom okne
    nezobrazili. Stačí frakčná konverzia a negatívum ide na ručnú kontrolu.

    REŽIM POKRYTIA ZOZNAMOV (--list-coverage): ku ktorým kampaniam sú zdieľané zoznamy vylučujúcich slov
    priradené. Nová kampaň zoznam nededí a v dopytoch to dlho nevidno, preto vypíše bežiace kampane
    Searchu, Shoppingu a PMax bez akéhokoľvek zoznamu a kampane, ktorým chýba zoznam, ktorý má väčšina
    ostatných kampaní toho istého typu (brandové zvlášť: zoznam bez brandu im často chýba zámerne).
    Ukáže aj zoznamy prázdne a nepriradené nikam (shared_set.member_count, reference_count).

POUŽITIE
    python3 scripts/negative_conflicts.py --customer-id 1234567890
    python3 scripts/negative_conflicts.py --customer-id 1234567890 --list-coverage
    python3 scripts/negative_conflicts.py --customer-id 1234567890 --login-customer-id 1234567890
    python3 scripts/negative_conflicts.py --customer-id 1234567890 --campaign-contains "VA | OSVETA |"
    python3 scripts/negative_conflicts.py --customer-id 1234567890 \
        --candidates .claude/skills/google-ads-search-campaigns/negativa-sk-cz.md
    python3 scripts/negative_conflicts.py --customer-id 1234567890 --leaks
    python3 scripts/negative_conflicts.py --customer-id 1234567890 --new-keywords /cesta/slova.txt \
        --campaign-contains "nonbrand"

    --customer-id       ID účtu bez pomlčiek (povinné)
    --login-customer-id  MCC, cez ktoré sa k účtu pristupuje (default: GOOGLE_ADS_CUSTOMER_ID = hlavné MCC).
                         Účty pod iným MCC vyžadujú vlastné MCC, napr. 1000804825.
    --days               krátke okno pre zobrazenia a kliknutia (default 30)
    --lookback-days      dlhé okno pre konverzie kľúčového slova (default 365)
    --campaign-contains  filter na podreťazec v názve kampane (zdieľané účty)
    --candidates         súbor s kandidátmi na negatíva: slovo = voľná zhoda, "fráza" = frázová,
                         [presne] = presná. Z Markdownu sa čítajú len bloky kódu, z obyčajného
                         textu každý riadok.
    --new-keywords       súbor s navrhovanými KĽÚČOVÝMI SLOVAMI (rovnaký zápis ako --candidates):
                         ktoré z nich by blokovalo existujúce negatívum
    --leaks             režim únikov: negatíva, ktorým chýba druhý diakritický tvar
    --list-coverage      režim pokrytia: kampane bez zdieľaného zoznamu a zoznamy, ktoré nikde neplatia
    --top                koľko kľúčových slov vypísať v každej skupine (default 30)
    --json               ulož kompletný výstup aj ako JSON

NASTAVENIE
    Prihlasovacie údaje sa berú z premenných prostredia (viď CLAUDE.md):
    GOOGLE_ADS_CLIENT_ID, GOOGLE_ADS_CLIENT_SECRET,
    GOOGLE_ADS_REFRESH_TOKEN, GOOGLE_ADS_CUSTOMER_ID.
"""

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)
import argparse
import json
import os
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import date, timedelta

from google.ads.googleads.client import GoogleAdsClient

TOKEN_RE = re.compile(r"[^\w]+", re.UNICODE)

# Dopyty existujú len vo vyhľadávaní (Google + partneri).
SEARCH_NETWORKS = {"SEARCH", "SEARCH_PARTNERS"}

# Poradie závažnosti typu konfliktu (nižšie číslo = závažnejší).
TYPE_RANK = {"PRIAMY": 0, "CIASTOCNY": 1, "DIAKRITIKA": 2}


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
    takže pre ľubovoľné okno sa musí použiť BETWEEN."""
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    return start.isoformat(), end.isoformat()


def tokenize(text: str) -> list[str]:
    """Malé písmená, rozdelenie na slová. Odstráni aj „+" zo starej upravenej voľnej zhody."""
    return [t for t in TOKEN_RE.split(text.lower()) if t]


def fold(tokens: list[str]) -> list[str]:
    """Tokeny bez diakritiky („práca" -> „praca")."""
    return ["".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))
            for t in tokens]


def conflict_type(neg_tokens: list[str], neg_match: str, kw_tokens: list[str], kw_match: str):
    """Blokuje negatívum text kľúčového slova? Vráti „PRIAMY", „CIASTOCNY" alebo None."""
    if not neg_tokens:
        return None
    if neg_match == "EXACT":
        if neg_tokens != kw_tokens:
            return None
        # Presné negatívum blokuje jediný dopyt. Presné kľúčové slovo tým stráca svoj hlavný dopyt,
        # frázové/voľné len ten najkratší.
        return "PRIAMY" if kw_match == "EXACT" else "CIASTOCNY"
    if neg_match == "PHRASE":
        n = len(neg_tokens)
        hit = any(kw_tokens[i:i + n] == neg_tokens for i in range(len(kw_tokens) - n + 1))
    else:  # BROAD
        kw_set = set(kw_tokens)
        hit = all(t in kw_set for t in neg_tokens)
    return "PRIAMY" if hit else None


def fetch_keywords(ga, customer_id: str, campaign_contains: str | None) -> list[dict]:
    """Aktívne kľúčové slová Search kampaní. Bez metrík, aby v zozname zostali aj tie s nulou."""
    query = """
        SELECT campaign.id, campaign.name, ad_group.id, ad_group.name,
               ad_group_criterion.criterion_id,
               ad_group_criterion.keyword.text, ad_group_criterion.keyword.match_type
        FROM ad_group_criterion
        WHERE ad_group_criterion.type = 'KEYWORD'
          AND ad_group_criterion.negative = FALSE
          AND ad_group_criterion.status = 'ENABLED'
          AND ad_group.status = 'ENABLED'
          AND campaign.status = 'ENABLED'
          AND campaign.experiment_type = 'BASE'
          AND campaign.advertising_channel_type = 'SEARCH'
    """
    keywords = []
    for row in ga.search(customer_id=customer_id, query=query):
        if campaign_contains and campaign_contains.lower() not in row.campaign.name.lower():
            continue
        tokens = tokenize(row.ad_group_criterion.keyword.text)
        keywords.append({
            "campaign_id": row.campaign.id,
            "campaign": row.campaign.name,
            "ad_group_id": row.ad_group.id,
            "ad_group": row.ad_group.name,
            "criterion_id": row.ad_group_criterion.criterion_id,
            "text": row.ad_group_criterion.keyword.text,
            "match": row.ad_group_criterion.keyword.match_type.name,
            "tokens": tokens,
            "ftokens": fold(tokens),
        })
    return keywords


def fetch_metrics(ga, customer_id: str, days: int) -> dict:
    """Metriky kľúčových slov za okno, kľúč (ad_group_id, criterion_id)."""
    start, end = date_range(days)
    query = f"""
        SELECT ad_group.id, ad_group_criterion.criterion_id,
               metrics.impressions, metrics.clicks, metrics.cost_micros, metrics.conversions
        FROM keyword_view
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type = 'SEARCH'
    """
    metrics = {}
    for row in ga.search(customer_id=customer_id, query=query):
        metrics[(row.ad_group.id, row.ad_group_criterion.criterion_id)] = {
            "impressions": row.metrics.impressions,
            "clicks": row.metrics.clicks,
            "cost": row.metrics.cost_micros / 1e6,
            "conversions": row.metrics.conversions,
        }
    return metrics


def fetch_negatives(ga, customer_id: str) -> tuple[list[dict], dict]:
    """Všetky negatívne kľúčové slová účtu s ich dosahom + štatistika zdrojov."""
    negatives = []
    stats = {"account": 0, "list": 0, "campaign": 0, "ad_group": 0, "lists": 0, "unattached_lists": []}

    def add(text, match, level, source, **scope):
        tokens = tokenize(text)
        if tokens:
            negatives.append({"text": text, "match": match, "level": level, "source": source,
                              "tokens": tokens, "ftokens": fold(tokens), **scope})

    # Zoznamy priradené na úrovni účtu (platia pre všetky kampane).
    account_lists = set()
    for row in ga.search(customer_id=customer_id, query="""
            SELECT customer_negative_criterion.negative_keyword_list.shared_set
            FROM customer_negative_criterion
            WHERE customer_negative_criterion.type = 'NEGATIVE_KEYWORD_LIST'"""):
        shared_set = row.customer_negative_criterion.negative_keyword_list.shared_set
        if shared_set:
            account_lists.add(shared_set)

    # Zdieľané zoznamy -> kampane, ku ktorým sú priradené.
    list_campaigns = defaultdict(set)
    for row in ga.search(customer_id=customer_id, query="""
            SELECT campaign.id, campaign_shared_set.shared_set
            FROM campaign_shared_set
            WHERE campaign_shared_set.status = 'ENABLED'"""):
        list_campaigns[row.campaign_shared_set.shared_set].add(row.campaign.id)

    # Obsah zoznamov. Zoznam účtu má vlastný typ ACCOUNT_LEVEL_NEGATIVE_KEYWORDS.
    seen_lists = {}
    for row in ga.search(customer_id=customer_id, query="""
            SELECT shared_set.resource_name, shared_set.name, shared_set.type,
                   shared_criterion.keyword.text, shared_criterion.keyword.match_type
            FROM shared_criterion
            WHERE shared_criterion.type = 'KEYWORD'
              AND shared_set.type IN ('NEGATIVE_KEYWORDS', 'ACCOUNT_LEVEL_NEGATIVE_KEYWORDS')
              AND shared_set.status = 'ENABLED'"""):
        resource = row.shared_set.resource_name
        name = row.shared_set.name
        seen_lists[resource] = name
        text = row.shared_criterion.keyword.text
        match = row.shared_criterion.keyword.match_type.name
        is_account = (resource in account_lists
                      or row.shared_set.type_.name == "ACCOUNT_LEVEL_NEGATIVE_KEYWORDS")
        if is_account:
            add(text, match, "ACCOUNT", f"zoznam „{name}“ (účet)")
            stats["account"] += 1
        elif list_campaigns.get(resource):
            add(text, match, "LIST", f"zoznam „{name}“", campaigns=list_campaigns[resource])
            stats["list"] += 1
        # Zoznam, ktorý nie je priradený nikam, nič neblokuje — do porovnania nejde.
    stats["lists"] = len(seen_lists)
    stats["unattached_lists"] = sorted(
        name for resource, name in seen_lists.items()
        if resource not in account_lists and not list_campaigns.get(resource))

    # Negatíva na úrovni kampane.
    for row in ga.search(customer_id=customer_id, query="""
            SELECT campaign.id, campaign.name,
                   campaign_criterion.keyword.text, campaign_criterion.keyword.match_type
            FROM campaign_criterion
            WHERE campaign_criterion.type = 'KEYWORD'
              AND campaign_criterion.negative = TRUE
              AND campaign.status = 'ENABLED'"""):
        add(row.campaign_criterion.keyword.text, row.campaign_criterion.keyword.match_type.name,
            "CAMPAIGN", f"kampaň „{row.campaign.name}“", campaign_id=row.campaign.id)
        stats["campaign"] += 1

    # Negatíva na úrovni reklamnej skupiny.
    for row in ga.search(customer_id=customer_id, query="""
            SELECT ad_group.id, ad_group.name,
                   ad_group_criterion.keyword.text, ad_group_criterion.keyword.match_type
            FROM ad_group_criterion
            WHERE ad_group_criterion.type = 'KEYWORD'
              AND ad_group_criterion.negative = TRUE
              AND ad_group_criterion.status != 'REMOVED'
              AND ad_group.status = 'ENABLED'
              AND campaign.status = 'ENABLED'"""):
        add(row.ad_group_criterion.keyword.text, row.ad_group_criterion.keyword.match_type.name,
            "AD_GROUP", f"reklamná skupina „{row.ad_group.name}“", ad_group_id=row.ad_group.id)
        stats["ad_group"] += 1

    return negatives, stats


def reaches(neg: dict, kw: dict) -> bool:
    """Platí negatívum pre reklamnú skupinu, v ktorej je kľúčové slovo?"""
    if neg["level"] == "ACCOUNT":
        return True
    if neg["level"] == "LIST":
        return kw["campaign_id"] in neg["campaigns"]
    if neg["level"] == "CAMPAIGN":
        return kw["campaign_id"] == neg["campaign_id"]
    return kw["ad_group_id"] == neg["ad_group_id"]


def find_conflicts(keywords: list[dict], negatives: list[dict]) -> list[dict]:
    """Pre každé kľúčové slovo zoznam negatív, ktoré ho blokujú, s typom konfliktu."""
    # Index podľa prvého slova negatíva (bez diakritiky): blokovať môže len negatívum,
    # ktorého prvé slovo sa v kľúčovom slove nachádza.
    index = defaultdict(list)
    for neg in negatives:
        index[neg["ftokens"][0]].append(neg)

    conflicts = []
    for kw in keywords:
        hits = []
        for token in set(kw["ftokens"]):
            for neg in index.get(token, ()):
                if not reaches(neg, kw):
                    continue
                kind = conflict_type(neg["tokens"], neg["match"], kw["tokens"], kw["match"])
                if kind is None and conflict_type(neg["ftokens"], neg["match"],
                                                  kw["ftokens"], kw["match"]):
                    kind = "DIAKRITIKA"
                if kind:
                    hits.append({"text": neg["text"], "match": neg["match"],
                                 "source": neg["source"], "type": kind})
        if hits:
            hits.sort(key=lambda h: TYPE_RANK[h["type"]])
            conflicts.append({"keyword": kw, "type": hits[0]["type"], "negatives": hits})
    return conflicts


def parse_candidates(path: str) -> list[dict]:
    """Kandidáti na negatíva zo súboru. V Markdowne sa čítajú len bloky kódu, v obyčajnom texte
    každý neprázdny riadok. Zápis: slovo = voľná zhoda, "fráza" = frázová, [presne] = presná."""
    with open(path, encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    if any(line.strip().startswith("```") for line in lines):
        # Čítajú sa len bloky bez označenia jazyka; ```bash a pod. sú ukážky príkazov.
        inside, skip, picked = False, False, []
        for line in lines:
            fence = line.strip()
            if fence.startswith("```"):
                skip = not inside and len(fence) > 3
                inside = not inside
            elif inside and not skip:
                picked.append(line)
        lines = picked

    candidates, seen = [], set()
    for line in lines:
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        match = "BROAD"
        if len(text) > 1 and text[0] == '"' and text[-1] == '"':
            text, match = text[1:-1], "PHRASE"
        elif len(text) > 1 and text[0] == "[" and text[-1] == "]":
            text, match = text[1:-1], "EXACT"
        tokens = tokenize(text)
        if not tokens or (text.lower(), match) in seen:
            continue
        seen.add((text.lower(), match))
        candidates.append({"text": text, "match": match, "level": "ACCOUNT", "source": "kandidát",
                           "tokens": tokens, "ftokens": fold(tokens)})
    return candidates


def merge_pmax_rows(raw: list[dict]) -> list[dict]:
    """Riadky campaign_search_term_view segmentované sieťou zlúči na (kampaň, dopyt). Dopyty sú len vo
    vyhľadávaní, riadky obsahovej siete a YouTube sa zahodia."""
    merged = {}
    for r in raw:
        if r["network"] not in SEARCH_NETWORKS:
            continue
        m = merged.setdefault((r["campaign_id"], r["term"]), {
            "term": r["term"], "campaign_id": r["campaign_id"], "campaign": r["campaign"],
            "impressions": 0, "clicks": 0, "cost": 0.0, "conversions": 0.0, "conv_value": 0.0})
        for k in ("impressions", "clicks", "cost", "conversions", "conv_value"):
            m[k] += r[k]
    return list(merged.values())


def fetch_pmax_terms(ga, customer_id: str, days: int, campaign_contains: str | None,
                     converting_only: bool = False) -> list[dict]:
    """Dopyty kampaní Performance Max za okno. search_term_view ich neobsahuje, sú len v campaign_search_term_view
    (bez reklamnej skupiny a kľúčového slova). Vracia riadky (kampaň, dopyt) so sčítaným vyhľadávaním."""
    start, end = date_range(days)
    query = f"""
        SELECT campaign_search_term_view.search_term, campaign.id, campaign.name, segments.ad_network_type,
               metrics.impressions, metrics.clicks, metrics.cost_micros, metrics.conversions,
               metrics.conversions_value
        FROM campaign_search_term_view
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND campaign.advertising_channel_type = 'PERFORMANCE_MAX'
          AND {"metrics.conversions > 0" if converting_only else "metrics.impressions > 0"}
    """
    raw = []
    for row in ga.search(customer_id=customer_id, query=query):
        if campaign_contains and campaign_contains.lower() not in row.campaign.name.lower():
            continue
        raw.append({"term": row.campaign_search_term_view.search_term, "campaign_id": row.campaign.id,
                    "campaign": row.campaign.name, "network": row.segments.ad_network_type.name,
                    "impressions": row.metrics.impressions, "clicks": row.metrics.clicks,
                    "cost": row.metrics.cost_micros / 1e6, "conversions": row.metrics.conversions,
                    "conv_value": row.metrics.conversions_value})
    return merge_pmax_rows(raw)


def fetch_converting_terms(ga, customer_id: str, days: int, campaign_contains: str | None) -> list[dict]:
    """Vyhľadávacie výrazy s konverziami za okno (Search, Shopping aj PMax), sčítané naprieč kampaňami."""
    start, end = date_range(days)
    query = f"""
        SELECT search_term_view.search_term, campaign.name,
               metrics.conversions, metrics.clicks, metrics.cost_micros
        FROM search_term_view
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          AND metrics.conversions > 0
    """
    terms = {}

    def add(text, conversions, cost):
        term = terms.setdefault(text, {"text": text, "conversions": 0.0, "cost": 0.0})
        term["conversions"] += conversions
        term["cost"] += cost

    for row in ga.search(customer_id=customer_id, query=query):
        if campaign_contains and campaign_contains.lower() not in row.campaign.name.lower():
            continue
        add(row.search_term_view.search_term, row.metrics.conversions, row.metrics.cost_micros / 1e6)
    for r in fetch_pmax_terms(ga, customer_id, days, campaign_contains, converting_only=True):
        add(r["term"], r["conversions"], r["cost"])
    return list(terms.values())


def fetch_terms(ga, customer_id: str, days: int, campaign_contains: str | None,
                converting_only: bool = False) -> list[dict]:
    """Vyhľadávacie výrazy za okno (Search, Shopping aj PMax) v tvare, ktorý berie find_conflicts.
    S `converting_only` len tie, ktoré majú v okne aspoň frakčnú konverziu. PMax nemá reklamné skupiny,
    jeho dopyty majú ad_group_id 0 (negatívum reklamnej skupiny ich nezasiahne)."""
    start, end = date_range(days)
    query = f"""
        SELECT search_term_view.search_term, campaign.id, campaign.name, ad_group.id, ad_group.name,
               metrics.impressions, metrics.clicks, metrics.cost_micros, metrics.conversions
        FROM search_term_view
        WHERE segments.date BETWEEN '{start}' AND '{end}'
          {"AND metrics.conversions > 0" if converting_only else ""}
    """
    rows = []
    for row in ga.search(customer_id=customer_id, query=query):
        if campaign_contains and campaign_contains.lower() not in row.campaign.name.lower():
            continue
        tokens = tokenize(row.search_term_view.search_term)
        rows.append({
            "campaign_id": row.campaign.id, "campaign": row.campaign.name,
            "ad_group_id": row.ad_group.id, "ad_group": row.ad_group.name,
            "text": row.search_term_view.search_term, "match": "EXACT",
            "tokens": tokens, "ftokens": fold(tokens),
            "impressions": row.metrics.impressions, "clicks": row.metrics.clicks,
            "cost": row.metrics.cost_micros / 1e6, "conversions": row.metrics.conversions,
        })
    for r in fetch_pmax_terms(ga, customer_id, days, campaign_contains, converting_only):
        tokens = tokenize(r["term"])
        rows.append({
            "campaign_id": r["campaign_id"], "campaign": r["campaign"],
            "ad_group_id": 0, "ad_group": "(PMax)",
            "text": r["term"], "match": "EXACT", "tokens": tokens, "ftokens": fold(tokens),
            "impressions": r["impressions"], "clicks": r["clicks"],
            "cost": r["cost"], "conversions": r["conversions"],
        })
    return rows


def check_leaks(ga, args, currency: str) -> int:
    """Režim --leaks: dopyty, ktoré prešli popri negatíve v inom diakritickom tvare."""
    negatives, _ = fetch_negatives(ga, args.customer_id)
    terms = fetch_terms(ga, args.customer_id, args.days, args.campaign_contains)
    print(f"Účet {args.customer_id} | {len(negatives)} negatív v dosahu | {len(terms)} dopytov "
          f"za {args.days} dní\n")

    # Negatíva podľa toho, ako ich find_conflicts vracia; dosah (kampane, skupina) je v pôvodnom zázname.
    scopes = defaultdict(list)
    for neg in negatives:
        scopes[(neg["text"], neg["match"], neg["source"])].append(neg)

    leaks = {}   # (text, zhoda, zdroj) -> negatívum + dopyty
    for hit in find_conflicts(terms, negatives):
        if hit["type"] != "DIAKRITIKA":
            continue   # dopyt blokuje aj doslovné negatívum, zobrazil sa zrejme pred jeho pridaním
        term = hit["keyword"]
        by_fold = defaultdict(list)
        for token, folded in zip(term["tokens"], term["ftokens"]):
            by_fold[folded].append(token)
        for neg in hit["negatives"]:
            leak = leaks.setdefault((neg["text"], neg["match"], neg["source"]),
                                    {"text": neg["text"], "match": neg["match"], "source": neg["source"],
                                     "missing": set(), "terms": []})
            twin = " ".join(by_fold[f][0] for f in fold(tokenize(neg["text"])) if by_fold.get(f))
            leak["missing"].add(twin)
            leak["terms"].append(term)

    if not leaks:
        print("Popri žiadnom negatíve neprešiel dopyt v inom diakritickom tvare.")
        print("LIMIT: vidno len dopyty, ktoré report vyhľadávacích výrazov ukazuje.")
        return 0

    # Poistka nad dlhým oknom: čo by chýbajúci tvar zablokoval, keby sa pridal s rovnakým typom zhody
    # a dosahom ako pôvodné negatívum. Berú sa všetky konvertujúce dopyty dlhého okna, nie len tie,
    # ktoré unikli v krátkom. Ak taký dopyt konvertuje, chýbajúci tvar je pravdepodobne zámer alebo
    # iné slovo (poľské „żaluzie" vs. slovenské „žiarovky").
    long_terms = fetch_terms(ga, args.customer_id, args.lookback_days, args.campaign_contains,
                             converting_only=True)
    for key, leak in leaks.items():
        twins = [dict(neg, tokens=tokenize(twin)) for neg in scopes[key] for twin in leak["missing"]]
        would_block = defaultdict(float)   # dopyt -> konverzie v dlhom okne
        for term in long_terms:
            if any(reaches(twin, term) and conflict_type(twin["tokens"], twin["match"],
                                                         term["tokens"], "EXACT") for twin in twins):
                would_block[term["text"]] += term["conversions"]
        leak["conversions"] = sum(would_block.values())
        leak["converting_terms"] = sorted(would_block.items(), key=lambda kv: -kv[1])

    def weight(leak):
        return (-sum(t["cost"] for t in leak["terms"]), -sum(t["impressions"] for t in leak["terms"]))

    # Aj frakčná konverzia znamená ručnú kontrolu: negatívum sa pridáva natrvalo.
    to_add = sorted((l for l in leaks.values() if l["conversions"] == 0), key=weight)
    converting = sorted((l for l in leaks.values() if l["conversions"] > 0), key=weight)

    def show(items, title, note):
        if not items:
            return
        print(f"{title} ({len(items)})\n   {note}\n")
        for leak in items[:args.top]:
            hits = sorted(leak["terms"], key=lambda t: -t["impressions"])
            print(f"  \"{leak['text']}\" [{leak['match']}] · {leak['source']}")
            print(f"      chýbajúci tvar: {', '.join(sorted(leak['missing']))}")
            print(f"      {len(hits)} dopytov za {args.days} dní, {sum(t['impressions'] for t in hits)} zobr., "
                  f"{sum(t['clicks'] for t in hits)} kl., {sum(t['cost'] for t in hits):.2f} {currency}: "
                  + ", ".join(f"{t['text']} ({t['impressions']})" for t in hits[:3]))
            if leak["converting_terms"]:
                print(f"      tvar by za {args.lookback_days} dní zablokoval {leak['conversions']:.2f} konv. "
                      f"na {len(leak['converting_terms'])} dopytoch: "
                      + ", ".join(f"{text} ({conv:.2f})" for text, conv in leak["converting_terms"][:3]))
            print()
        if len(items) > args.top:
            print(f"  … a ďalších {len(items) - args.top} (všetky sú v --json)\n")

    show(to_add, "NEGATÍVA, KTORÝM CHÝBA DRUHÝ DIAKRITICKÝ TVAR",
         f"Dopyty v druhom tvare prešli a tvar by za {args.lookback_days} dní nezablokoval žiadnu konverziu. "
         "Ak má byť slovo vylúčené, pridaj aj tento tvar.")
    show(converting, "DOPYTY V DRUHOM TVARE KONVERTUJÚ — TVAR NEPRIDÁVAJ BEZ KONTROLY",
         "Buď je pôvodné negatívum sporné, alebo ide o iné slovo, ktoré sa po odstránení diakritiky len zhoduje.")

    def unique_cost(items):
        seen = {}
        for leak in items:
            for t in leak["terms"]:
                seen[(t["text"], t["campaign"], t["ad_group"])] = t["cost"]
        return sum(seen.values())

    print(f"Súhrn: {len(to_add)} negatív na doplnenie tvaru (dopyty spolu {unique_cost(to_add):.2f} {currency} "
          f"za {args.days} dní), {len(converting)} na ručnú kontrolu.")
    print("LIMIT: vidno len dopyty, ktoré report vyhľadávacích výrazov ukazuje. Reálny únik je väčší.")

    if args.json:
        def dump(items, kind):
            return [{"kind": kind, "text": l["text"], "match": l["match"], "source": l["source"],
                     "missing": sorted(l["missing"]), "conversions_lookback": round(l["conversions"], 2),
                     "converting_terms_lookback": [{"text": text, "conversions": round(conv, 2)}
                                                   for text, conv in l["converting_terms"]],
                     "terms": [{k: t[k] for k in ("text", "campaign", "ad_group", "impressions",
                                                  "clicks", "cost", "conversions")} for t in l["terms"]]}
                    for l in items]
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({"customer_id": args.customer_id, "days": args.days,
                       "lookback_days": args.lookback_days,
                       "leaks": dump(to_add, "doplniť") + dump(converting, "kontrola")},
                      fh, ensure_ascii=False, indent=2)
        print(f"JSON uložený: {args.json}")
    return 0


def check_candidates(ga, args, currency: str) -> int:
    """Režim --candidates: čo by pripravované negatíva zablokovali."""
    candidates = parse_candidates(args.candidates)
    if not candidates:
        print(f"V súbore {args.candidates} nie sú žiadni kandidáti.")
        return 0

    keywords = fetch_keywords(ga, args.customer_id, args.campaign_contains)
    terms = fetch_converting_terms(ga, args.customer_id, args.lookback_days, args.campaign_contains)
    print(f"Účet {args.customer_id} | {len(candidates)} kandidátov | {len(keywords)} aktívnych "
          f"kľúčových slov (Search) | {len(terms)} konvertujúcich dopytov za {args.lookback_days} dní\n")

    # Dopyty sa porovnávajú ako presný text: negatívum buď dopyt blokuje, alebo nie.
    term_rows = []
    for term in terms:
        tokens = tokenize(term["text"])
        term_rows.append({"campaign_id": 0, "ad_group_id": 0, "text": term["text"], "match": "EXACT",
                          "tokens": tokens, "ftokens": fold(tokens),
                          "conversions": term["conversions"], "cost": term["cost"]})

    blocked_terms = defaultdict(list)      # kandidát -> konvertujúce dopyty
    for hit in find_conflicts(term_rows, candidates):
        for neg in hit["negatives"]:
            if neg["type"] != "DIAKRITIKA":   # dopyt v inom tvare negatívum neblokuje
                blocked_terms[(neg["text"], neg["match"])].append(hit["keyword"])

    blocked_keywords = defaultdict(list)   # kandidát -> (kľúčové slovo, typ konfliktu)
    for hit in find_conflicts(keywords, candidates):
        for neg in hit["negatives"]:
            blocked_keywords[(neg["text"], neg["match"])].append((hit["keyword"], neg["type"]))

    result = {"customer_id": args.customer_id, "candidates": len(candidates), "risky": []}
    if blocked_terms:
        print(f"⛔ KANDIDÁTI, KTORÍ BY BLOKOVALI KONVERTUJÚCE DOPYTY ({len(blocked_terms)})")
        print("   Zo zoznamu vyraď alebo zúž na frázu.\n")
        ranked = sorted(blocked_terms.items(), key=lambda kv: -sum(t["conversions"] for t in kv[1]))
        for (text, match), hits in ranked:
            hits.sort(key=lambda t: -t["conversions"])
            total = sum(t["conversions"] for t in hits)
            print(f"  \"{text}\" [{match}] — {len(hits)} dopytov, {total:.2f} konv.")
            print("      napr.: " + ", ".join(f"{t['text']} ({t['conversions']:.2f})" for t in hits[:4]))
            result["risky"].append({"text": text, "match": match, "reason": "konvertujúce dopyty",
                                    "terms": len(hits), "conversions": round(total, 2),
                                    "examples": [t["text"] for t in hits[:10]]})
        print()

    if blocked_keywords:
        print(f"⚠️  KANDIDÁTI, KTORÍ BY BLOKOVALI AKTÍVNE KĽÚČOVÉ SLOVÁ ({len(blocked_keywords)})")
        print("   Buď je kandidát v tomto účte nevhodný, alebo je nevhodné kľúčové slovo.\n")
        for (text, match), hits in sorted(blocked_keywords.items(), key=lambda kv: -len(kv[1])):
            print(f"  \"{text}\" [{match}] — {len(hits)} kľúčových slov")
            for kw, kind in hits[:3]:
                suffix = "" if kind == "PRIAMY" else f" ({kind.lower()})"
                print(f"      \"{kw['text']}\" [{kw['match']}] — {kw['campaign']} / {kw['ad_group']}{suffix}")
            if len(hits) > 3:
                print(f"      + {len(hits) - 3} ďalších")
            result["risky"].append({"text": text, "match": match, "reason": "aktívne kľúčové slová",
                                    "keywords": [kw["text"] for kw, _ in hits]})
        print()

    # Dosah: koľko dopytov by kandidáti zablokovali. Nad 10 % dopytov kampane nejde o odpad,
    # ale o chybu v kľúčových slovách alebo type zhody.
    all_terms = fetch_terms(ga, args.customer_id, args.days, args.campaign_contains)
    per_campaign = defaultdict(lambda: {"terms": 0, "cost": 0.0, "blocked": 0, "blocked_cost": 0.0,
                                        "wasted": 0.0})
    for term in all_terms:
        per_campaign[term["campaign"]]["terms"] += 1
        per_campaign[term["campaign"]]["cost"] += term["cost"]
    for hit in find_conflicts(all_terms, candidates):
        if hit["type"] == "DIAKRITIKA":
            continue
        term = hit["keyword"]
        stats = per_campaign[term["campaign"]]
        stats["blocked"] += 1
        stats["blocked_cost"] += term["cost"]
        if term["conversions"] == 0:
            stats["wasted"] += term["cost"]
    total_terms = sum(c["terms"] for c in per_campaign.values())
    total_blocked = sum(c["blocked"] for c in per_campaign.values())
    if total_terms:
        print(f"Dosah za {args.days} dní: kandidáti by zablokovali {total_blocked} z {total_terms} dopytov "
              f"({total_blocked / total_terms * 100:.1f} %), z toho útrata bez konverzie "
              f"{sum(c['wasted'] for c in per_campaign.values()):.2f} {currency}.")
        for name, stats in sorted(per_campaign.items(), key=lambda kv: -kv[1]["blocked"]):
            share = stats["blocked"] / stats["terms"] if stats["terms"] else 0
            if share > 0.10:
                print(f"  ⚠️  {name}: {stats['blocked']} z {stats['terms']} dopytov ({share * 100:.0f} %) — "
                      f"nad 10 % rieš kľúčové slová alebo typ zhody, nie negatíva")
        print()
    result["reach"] = {name: {k: round(v, 2) for k, v in stats.items()}
                       for name, stats in per_campaign.items() if stats["blocked"]}

    risky = set(blocked_terms) | set(blocked_keywords)
    print(f"Bez konfliktu: {len(candidates) - len(risky)} z {len(candidates)} kandidátov.")
    print("LIMIT: kontrola vidí len dopyty, ktoré report vyhľadávacích výrazov ukazuje, a len tie "
          "s konverziou. Trvalé výnimky z briefu over zvlášť.")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2)
        print(f"JSON uložený: {args.json}")
    return 0


# Kampane, ku ktorým sa dá priradiť zoznam vylučujúcich slov a ktoré berú dopyty.
LIST_CHANNELS = {"SEARCH": "Search", "SHOPPING": "Shopping", "PERFORMANCE_MAX": "PMax"}
LIST_MAJORITY = 0.5     # zoznam, ktorý má aspoň polovica kampaní typu, má mať každá nebrandová kampaň typu
BRAND_RE = re.compile(r"brand|znack|značk", re.IGNORECASE)
NOT_BRAND_RE = re.compile(r"non[ _-]?brand|bez[ _-]?brand|generic", re.IGNORECASE)


def is_brand(name: str) -> bool:
    """Brandová kampaň podľa názvu (náš naming: „…_brand“), nie „nonbrand“."""
    return bool(BRAND_RE.search(name)) and not NOT_BRAND_RE.search(name)


def list_coverage(campaigns: list[dict], lists: dict[int, dict], links: dict[int, set], account_lists: set
                  ) -> dict:
    """Čisté vyhodnotenie pokrytia. campaigns: [{"id", "name", "channel", "brand"}], lists: {id: {"name",
    "members", "refs"}}, links: {list_id: {campaign_id}}, account_lists: id zoznamov priradených účtu.

    Vracia {"bare": kampane bez zoznamu, "missing": [(kampaň, [zoznamy])], "empty": [...], "unused": [...]}.
    Zoznam účtu platí všade: s ním nie je kampaň „bez zoznamu“, ani mu nechýba."""
    by_campaign: dict[int, set] = defaultdict(set)
    for lid, cids in links.items():
        for cid in cids:
            by_campaign[cid].add(lid)
    bare = [c for c in campaigns if not by_campaign[c["id"]] and not account_lists]
    missing = []
    for channel in LIST_CHANNELS:
        peers = [c for c in campaigns if c["channel"] == channel]
        generic = [c for c in peers if not c["brand"]]
        if len(generic) < 2:
            continue
        common = {lid for lid in lists if lid not in account_lists
                  and sum(1 for c in generic if lid in by_campaign[c["id"]]) >= LIST_MAJORITY * len(generic)}
        for c in peers:
            lack = sorted(lists[lid]["name"] for lid in common if lid not in by_campaign[c["id"]])
            if lack and by_campaign[c["id"]]:
                missing.append((c, lack))
    return {"bare": bare, "missing": missing,
            "empty": sorted(l["name"] for l in lists.values() if not l["members"]),
            "unused": sorted(l["name"] for lid, l in lists.items()
                             if lid not in account_lists and not links.get(lid))}


def check_list_coverage(ga, args) -> int:
    """Režim --list-coverage: výpis pokrytia zdieľanými zoznamami vylučujúcich slov."""
    campaigns = []
    for row in ga.search(customer_id=args.customer_id, query="""
            SELECT campaign.id, campaign.name, campaign.advertising_channel_type
            FROM campaign
            WHERE campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'
              AND campaign.serving_status != 'ENDED'"""):
        channel = row.campaign.advertising_channel_type.name
        name = row.campaign.name
        if channel in LIST_CHANNELS and (not args.campaign_contains
                                         or args.campaign_contains.lower() in name.lower()):
            campaigns.append({"id": row.campaign.id, "name": name, "channel": channel, "brand": is_brand(name)})
    lists = {row.shared_set.id: {"name": row.shared_set.name, "members": row.shared_set.member_count,
                                 "refs": row.shared_set.reference_count}
             for row in ga.search(customer_id=args.customer_id, query="""
                 SELECT shared_set.id, shared_set.name, shared_set.member_count, shared_set.reference_count
                 FROM shared_set
                 WHERE shared_set.type = 'NEGATIVE_KEYWORDS' AND shared_set.status = 'ENABLED'""")}
    links: dict[int, set] = defaultdict(set)
    for row in ga.search(customer_id=args.customer_id, query="""
            SELECT campaign.id, shared_set.id
            FROM campaign_shared_set
            WHERE campaign_shared_set.status = 'ENABLED' AND shared_set.type = 'NEGATIVE_KEYWORDS'"""):
        links[row.shared_set.id].add(row.campaign.id)
    account_lists = {row.customer_negative_criterion.negative_keyword_list.shared_set
                     for row in ga.search(customer_id=args.customer_id, query="""
                         SELECT customer_negative_criterion.negative_keyword_list.shared_set
                         FROM customer_negative_criterion
                         WHERE customer_negative_criterion.type = 'NEGATIVE_KEYWORD_LIST'""")}
    account_lists = {int(r.rsplit("/", 1)[1]) for r in account_lists if r}

    result = list_coverage(campaigns, lists, links, account_lists)
    print(f"# Pokrytie zoznamami vylučujúcich slov — účet {args.customer_id}\n")
    print(f"Kampane (Search, Shopping, PMax): {len(campaigns)} · zdieľané zoznamy: {len(lists)}"
          + (f" · zoznamy účtu (platia všade): {len(account_lists)}" if account_lists else "") + "\n")
    if lists:
        running = {c["id"] for c in campaigns}
        print("| Zoznam | Slov | Bežiacich kampaní | Všetkých kampaní |\n|---|---:|---:|---:|")
        for lid, l in sorted(lists.items(), key=lambda x: x[1]["name"]):
            print(f"| {l['name']} | {l['members']} | {len(links.get(lid, set()) & running)} "
                  f"| {len(links.get(lid, ()))} |")
    print()
    generic_bare = [c for c in result["bare"] if not c["brand"]]
    brand_bare = [c for c in result["bare"] if c["brand"]]
    if generic_bare:
        print("**Bez akéhokoľvek zoznamu** (dopyty filtrujú len negatíva kampane a skupín): "
              + "; ".join(f"{c['name']} ({LIST_CHANNELS[c['channel']]})" for c in generic_bare) + ".")
    if brand_bare:
        print("**Brand bez zoznamu** (over, či je to zámer; zoznamy proti mimo-sortimentu a práci patria aj na brand): "
              + "; ".join(c["name"] for c in brand_bare) + ".")
    for c, lack in result["missing"]:
        tag = " — brand, over zámer" if c["brand"] else ""
        print(f"- {c['name']} ({LIST_CHANNELS[c['channel']]}){tag}: chýba {', '.join(lack)}")
    if result["empty"]:
        print(f"\n**Prázdne zoznamy:** {', '.join(result['empty'])}.")
    if result["unused"]:
        print(f"\n**Zoznamy priradené nikam** (nič neblokujú): {', '.join(result['unused'])}.")
    if not (result["bare"] or result["missing"] or result["empty"] or result["unused"]):
        print("Každá kampaň má zoznamy ako ostatné kampane svojho typu; prázdny ani nepriradený zoznam nie je.")
    print("\nPriradenie zoznamu je zmena v účte: navrhni ju, zapíše sa až po schválení. Skript nič nemení.")
    return 0


def fetch_search_campaigns(ga, customer_id: str, campaign_contains: str | None) -> dict[int, str]:
    """Bežiace Search kampane: id -> názov."""
    query = """
        SELECT campaign.id, campaign.name
        FROM campaign
        WHERE campaign.status = 'ENABLED'
          AND campaign.experiment_type = 'BASE'
          AND campaign.advertising_channel_type = 'SEARCH'
    """
    return {row.campaign.id: row.campaign.name for row in ga.search(customer_id=customer_id, query=query)
            if not campaign_contains or campaign_contains.lower() in row.campaign.name.lower()}


def negatives_blocking(proposed: list[dict], negatives: list[dict], campaigns: dict[int, str]) -> list[dict]:
    """Pre každé navrhované kľúčové slovo: v ktorých kampaniach by ho blokovalo existujúce negatívum.
    Reklamná skupina ešte nie je známa, preto sa negatíva skupín vracajú zvlášť, bez ohľadu na dosah."""
    results = [{"text": kw["text"], "match": kw["match"], "campaigns": {}, "ad_groups": []} for kw in proposed]
    placed = [dict(kw, campaign_id=cid, ad_group_id=0, _i=i) for i, kw in enumerate(proposed) for cid in campaigns]
    for hit in find_conflicts(placed, [n for n in negatives if n["level"] != "AD_GROUP"]):
        results[hit["keyword"]["_i"]]["campaigns"][hit["keyword"]["campaign_id"]] = hit["negatives"]
    loose = [dict(kw, campaign_id=0, ad_group_id=0, _i=i) for i, kw in enumerate(proposed)]
    for hit in find_conflicts(loose, [dict(n, level="ACCOUNT") for n in negatives if n["level"] == "AD_GROUP"]):
        results[hit["keyword"]["_i"]]["ad_groups"] = hit["negatives"]
    return results


def check_new_keywords(ga, args) -> int:
    """Režim --new-keywords: ktoré navrhované kľúčové slová by blokovalo negatívum, ktoré už v účte je."""
    proposed = parse_candidates(args.new_keywords)
    if not proposed:
        print(f"V súbore {args.new_keywords} nie sú žiadne slová.")
        return 0

    campaigns = fetch_search_campaigns(ga, args.customer_id, args.campaign_contains)
    negatives, stats = fetch_negatives(ga, args.customer_id)
    print(f"Účet {args.customer_id} | {len(proposed)} navrhovaných kľúčových slov | {len(campaigns)} bežiacich "
          f"Search kampaní v dosahu | {len(negatives)} negatív")
    if not campaigns:
        # Bez kampane sa dajú posúdiť len negatíva účtu; tie platia aj pre kampaň, ktorá ešte neexistuje.
        campaigns = {0: "nová kampaň (len negatíva účtu)"}
        print("V dosahu nie je žiadna bežiaca Search kampaň: posudzujú sa len negatíva na úrovni účtu.")
    print()

    def label(item: dict) -> str:
        return {"EXACT": f"[{item['text']}]", "PHRASE": f"\"{item['text']}\""}.get(item["match"], item["text"])

    def negative_text(neg: dict) -> str:
        suffix = "" if neg["type"] == "PRIAMY" else f" ({neg['type'].lower()})"
        return f"\"{neg['text']}\" [{neg['match']}] · {neg['source']}{suffix}"

    results = negatives_blocking(proposed, negatives, campaigns)
    everywhere = [r for r in results if len(r["campaigns"]) == len(campaigns)]
    somewhere = [r for r in results if r["campaigns"] and len(r["campaigns"]) < len(campaigns)]
    groups_only = [r for r in results if not r["campaigns"] and r["ad_groups"]]
    clean = [r for r in results if not r["campaigns"] and not r["ad_groups"]]

    if everywhere:
        print(f"⛔ BLOKOVANÉ VO VŠETKÝCH KAMPANIACH V DOSAHU ({len(everywhere)})")
        print("   Slovo sa nezobrazí, kým negatívum platí. Buď je mimo ponuky, alebo treba negatívum zúžiť.\n")
        for r in everywhere:
            print(f"  {label(r)} — {negative_text(next(iter(r['campaigns'].values()))[0])}")
        print()
    if somewhere:
        print(f"⚠️  BLOKOVANÉ V ČASTI KAMPANÍ ({len(somewhere)})")
        print("   Do týchto kampaní slovo nepatrí; inde môže ísť.\n")
        for r in somewhere:
            print(f"  {label(r)}")
            for cid, hits in r["campaigns"].items():
                print(f"      {campaigns[cid]}: {negative_text(hits[0])}")
        print()
    with_groups = [r for r in results if r["ad_groups"]]
    if with_groups:
        print(f"NEGATÍVA REKLAMNÝCH SKUPÍN (slov: {len(with_groups)}) — platia len v danej skupine:")
        for r in with_groups:
            print(f"  {label(r)} — " + "; ".join(negative_text(n) for n in r["ad_groups"][:3]))
        print()
    print(f"Bez konfliktu: {len(clean)} z {len(proposed)} slov"
          + (f" (ďalších {len(groups_only)} narazí len na negatívum reklamnej skupiny)." if groups_only else "."))
    print("LIMIT: porovnáva sa TEXT slova, nie dopyty, ktoré by chytilo. „ciastocny“ = presné negatívum blokuje "
          "len dopyt zhodný s textom; „diakritika“ = blokované sú dopyty v druhom diakritickom tvare.")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({"customer_id": args.customer_id, "negatives": stats, "keywords": [
                {"text": r["text"], "match": r["match"], "ad_groups": r["ad_groups"],
                 "campaigns": [{"campaign": campaigns[cid], "negatives": hits} for cid, hits in r["campaigns"].items()]}
                for r in results]}, fh, ensure_ascii=False, indent=2)
        print(f"JSON uložený: {args.json}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Negatíva, ktoré blokujú aktívne kľúčové slová")
    parser.add_argument("--customer-id", required=True)
    parser.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--lookback-days", type=int, default=365)
    parser.add_argument("--campaign-contains")
    parser.add_argument("--candidates")
    parser.add_argument("--new-keywords")
    parser.add_argument("--leaks", action="store_true")
    parser.add_argument("--list-coverage", action="store_true")
    parser.add_argument("--top", type=int, default=30)
    parser.add_argument("--json")
    args = parser.parse_args()

    client = build_client(args.login_customer_id)
    ga = client.get_service("GoogleAdsService")

    currency = next(iter(ga.search(
        customer_id=args.customer_id,
        query="SELECT customer.currency_code FROM customer",
    ))).customer.currency_code

    if args.candidates and args.new_keywords:
        parser.error("--candidates sú navrhované NEGATÍVA, --new-keywords navrhované KĽÚČOVÉ SLOVÁ; zadaj jedno.")
    if args.candidates:
        return check_candidates(ga, args, currency)
    if args.new_keywords:
        return check_new_keywords(ga, args)
    if args.leaks:
        return check_leaks(ga, args, currency)
    if args.list_coverage:
        return check_list_coverage(ga, args)

    keywords = fetch_keywords(ga, args.customer_id, args.campaign_contains)
    if not keywords:
        print(f"Účet {args.customer_id}: žiadne aktívne kľúčové slová v Search kampaniach. "
              f"Nie je čo kontrolovať.")
        return 0

    negatives, stats = fetch_negatives(ga, args.customer_id)
    print(f"Účet {args.customer_id} | {len(keywords)} aktívnych kľúčových slov (Search) | "
          f"{len(negatives)} negatív v dosahu")
    print(f"Negatíva: účet {stats['account']}, zdieľané zoznamy {stats['list']}, "
          f"kampane {stats['campaign']}, reklamné skupiny {stats['ad_group']}")
    if stats["unattached_lists"]:
        print(f"Zoznamy nepriradené k žiadnej kampani (nič neblokujú, {len(stats['unattached_lists'])} "
              f"z {stats['lists']}): {', '.join(stats['unattached_lists'])}")
    print(f"Okná: {args.days} dní (zobrazenia, kliknutia) | {args.lookback_days} dní (konverzie)\n")

    conflicts = find_conflicts(keywords, negatives)
    if not conflicts:
        print("Žiadne negatívum neblokuje text aktívneho kľúčového slova.")
        print("LIMIT: porovnáva sa text kľúčových slov. Blokované dopyty ukáže len report "
              "vyhľadávacích výrazov.")
        return 0

    recent = fetch_metrics(ga, args.customer_id, args.days)
    lookback = fetch_metrics(ga, args.customer_id, args.lookback_days)
    empty = {"impressions": 0, "clicks": 0, "cost": 0.0, "conversions": 0.0}
    for c in conflicts:
        key = (c["keyword"]["ad_group_id"], c["keyword"]["criterion_id"])
        c["recent"] = recent.get(key, empty)
        c["lookback"] = lookback.get(key, empty)

    # Radenie podľa škody: konverzie v dlhom okne, potom útrata v dlhom okne.
    conflicts.sort(key=lambda c: (-c["lookback"]["conversions"], -c["lookback"]["cost"]))

    direct = [c for c in conflicts if c["type"] == "PRIAMY"]
    groups = [
        ("⛔ PRIAMY KONFLIKT — kľúčové slovo v dlhom okne konvertovalo",
         "Prinášalo konverzie a negatívum ho teraz potláča. Rieš ako prvé.",
         [c for c in direct if c["lookback"]["conversions"] > 0]),
        (f"⚠️  PRIAMY KONFLIKT — ticho mŕtve (0 zobrazení za {args.days} dní)",
         "V rozhraní „Aktívne“, reálne neserveruje. Takmer isto kvôli negatívu.",
         [c for c in direct if c["lookback"]["conversions"] == 0 and c["recent"]["impressions"] == 0]),
        ("·  PRIAMY KONFLIKT — kľúčové slovo sa stále zobrazuje",
         "Beží len cez blízke varianty (iný tvar slova), alebo negatívum pribudlo nedávno.",
         [c for c in direct if c["lookback"]["conversions"] == 0 and c["recent"]["impressions"] > 0]),
        ("·  ČIASTOČNÝ — presné negatívum blokuje len dopyt zhodný s textom",
         "Dlhšie dopyty prejdú. Over, či je vylúčenie samotného dopytu zámer.",
         [c for c in conflicts if c["type"] == "CIASTOCNY"]),
        ("·  DIAKRITIKA — zhoda až po odstránení diakritiky",
         "Text kľúčového slova blokovaný nie je, dopyty napísané v druhom tvare áno.",
         [c for c in conflicts if c["type"] == "DIAKRITIKA"]),
    ]

    for title, note, items in groups:
        if not items:
            continue
        print(f"{title} ({len(items)})\n   {note}\n")
        for c in items[:args.top]:
            kw, r, lb = c["keyword"], c["recent"], c["lookback"]
            print(f"  \"{kw['text']}\" [{kw['match']}] — {kw['campaign']} / {kw['ad_group']}")
            for neg in c["negatives"][:3]:
                suffix = "" if neg["type"] == c["type"] else f" ({neg['type'].lower()})"
                print(f"      blokuje: \"{neg['text']}\" [{neg['match']}] · {neg['source']}{suffix}")
            if len(c["negatives"]) > 3:
                print(f"      + {len(c['negatives']) - 3} ďalších negatív")
            print(f"      {args.days} d: {r['impressions']} zobr., {r['clicks']} kl. | "
                  f"{args.lookback_days} d: {lb['conversions']:.1f} konv., "
                  f"{lb['cost']:.2f} {currency}\n")
        if len(items) > args.top:
            print(f"  … a ďalších {len(items) - args.top} (všetky sú v --json)\n")

    print("Súhrn: " + ", ".join(f"{len(items)} {label}" for label, items in [
        ("konvertujúcich", groups[0][2]), ("ticho mŕtvych", groups[1][2]),
        ("zobrazujúcich sa", groups[2][2]), ("čiastočných", groups[3][2]),
        ("diakritika", groups[4][2])]))
    print("Riešenie: negatívum odstrániť, alebo ho presunúť na užšiu úroveň, kde stále platí.")
    print("LIMIT: porovnáva sa text kľúčových slov. Blokované dopyty ukáže len report "
          "vyhľadávacích výrazov.")

    if args.json:
        result = {
            "customer_id": args.customer_id, "currency": currency,
            "days": args.days, "lookback_days": args.lookback_days,
            "keywords": len(keywords), "negatives": len(negatives), "negative_sources": stats,
            "conflicts": [{
                "type": c["type"],
                "keyword": {k: v for k, v in c["keyword"].items() if k not in ("tokens", "ftokens")},
                "negatives": c["negatives"],
                "recent": c["recent"], "lookback": c["lookback"],
            } for c in conflicts],
        }
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=2)
        print(f"JSON uložený: {args.json}")

    return 0


if __name__ == "__main__":
    sys.exit(main())

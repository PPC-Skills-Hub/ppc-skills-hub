#!/usr/bin/env python3
"""
Grantový účet neziskovej organizácie (Google Ad Grants): súlad s pravidlami programu, oprava CTR a využitie grantu
================================================================================

ÚČEL
    Grantový účet má pravidlá, za ktorých porušenie Google pozastaví slovo alebo deaktivuje celý účet. Skript ich
    prejde na živých dátach, pomenuje konkrétne slová a kampane a navrhne poradie krokov: najprv súlad, potom CTR,
    až nakoniec viac útraty.

      1. SÚLAD — sedem kontrol so stavom „v poriadku / riziko / porušenie / neoverené“:
         CTR účtu po mesiacoch, slová (Quality Score 1–2, jednoslovné, príliš všeobecné), štruktúra (skupiny na
         kampaň, odkazy na podstránky), poloha, bidding, konverzie, dotazník programu.
      2. OPRAVA CTR — čo pozastaviť a aké bude CTR účtu po každom kroku. Slovo s konverziou sa kvôli CTR nepozastavuje.
      3. STROP 2 USD — koľko konverzií priniesli slová s priemernou CPC nad stropom a ktoré kampane na Max. kliknutia
         strop drží dole.
      4. VYUŽITIE GRANTU — rezerva do 10 000 USD, kampane obmedzené rozpočtom, nové slová z dopytov.

    Pravidlá a ich znenie: `references/ad-grants-tactics.md` (overené na stránkach Googlu 21. 12. 2026). Google ich
    mení; keď sa výpis líši od upozornenia Googlu v účte alebo v e-maile, platí Google.

    Skript LEN ČÍTA a v účte nič nemení. Návrhy pozastavení a vylučujúcich slov idú na schválenie (fronta
    `pending_changes.py`), zmena stratégie mimo fronty cez `ads_write.py`.

POUŽITIE
    python3 scripts/ad_grants_check.py --customer-id 1234567890 --brand "nazov,skratka"
    python3 scripts/ad_grants_check.py --customer-id 1234567890 --created 2021-03-15 --allow "diabetes,autizmus"
    python3 scripts/ad_grants_check.py --client <klient> --ctr-target 6

    --brand     vlastné brandové slová organizácie (smú bežať ako jednoslovné), oddelené čiarkou
    --allow     ďalšie povolené jednoslovné slová (uznané diagnózy), oddelené čiarkou
    --created   dátum založenia grantového účtu; API ho nevracia. Účty od 22. 4. 2019 musia mať konverzný bidding,
                bez dátumu je iná stratégia len „riziko“, nie „porušenie“
    --ctr-target  cieľ CTR pre plán opravy v percentách (predvolene 5,5)

OKNÁ
    CTR: posledné 3 celé kalendárne mesiace a prebiehajúci mesiac. Slová a dopyty: prebiehajúci mesiac, pri menej ako
    MIN_MTD_DAYS dňoch posledných 30 dní. Konverzie, rozpočet a podiel zobrazení: posledný celý mesiac.

PRAHY
    Od Googlu: CTR 5 % (CTR_RULE), Quality Score 1–2, aspoň 2 skupiny na kampaň a 2 odkazy na podstránky, aspoň
    1 konverzia mesačne, strop ponuky 2 (BID_CAP), grant 10 000 mesačne a 329 denne, zoznam výnimiek jednoslovných slov.
    Pracovné (nie od Googlu, len východisko na úsudok): cieľ CTR 5,5 %, konverzie od 50 % klikov, vylučujúce slovo
    od 100 zobrazení s CTR pod 2 %, strata podielu pre hodnotenie nad 30 % a pre rozpočet nad 10 %.

OBMEDZENIA
    - Či ide o grantový účet, dátum jeho založenia a vyplnenie dotazníka API nepovie.
    - Či sa do CTR 5 % počíta Performance Max, Google neuvádza; skript ukáže CTR s ním aj bez neho.
    - Sumy (2, 329, 10 000) platia v USD. Účet v inej mene skript porovná bez prepočtu a povie to.
    - Výnimky jednoslovných slov sú anglický zoznam Googlu; slovenské ekvivalenty v ňom nie sú.
    - „Príliš všeobecné“ slovo je úsudok Googlu; skript dáva na posúdenie len slová s podpriemernou vstupnou stránkou
      a nízkym CTR.
    - Skratka je slovo napísané veľkými písmenami; API vracia text slova tak, ako bol zadaný.
    - Kampane experimentov sa nečítajú (campaign.experiment_type = BASE).
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import os
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import date, timedelta

from budget_advisor import build_client, cell, sk_num                  # rovnaký priečinok
from search_structure import load_accounts                             # rovnaký priečinok

# --- pravidlá programu (references/ad-grants-tactics.md) ---
CTR_RULE = 0.05                # CTR účtu za kalendárny mesiac
CTR_REVIEW_AGE_DAYS = 90       # mladší účet Google na CTR neposudzuje
MIN_AD_GROUPS = 2              # zapnuté skupiny na kampaň Search
MIN_SITELINKS = 2              # rôzne odkazy na podstránky
BID_CAP = 2.0                  # strop ponuky mimo konverzného biddingu (USD)
GRANT_MONTHLY = 10_000.0       # USD
GRANT_DAILY = 329.0            # USD, spolu za všetky kampane
SMART_BIDDING_SINCE = date(2019, 4, 22)   # účty založené od tohto dňa musia mať konverzný bidding
CONVERSION_BIDDING = {"MAXIMIZE_CONVERSIONS", "MAXIMIZE_CONVERSION_VALUE", "TARGET_CPA", "TARGET_ROAS"}
GOOGLE_SINGLE_WORDS = {"charity", "charities", "donate", "donation", "ngo", "ngos", "nonprofit", "nonprofits",
                       "volunteer", "volunteering"}

# --- pracovné prahy (nie od Googlu) ---
CTR_TARGET = 0.055             # cieľ plánu opravy, rezerva nad pravidlom
MIN_MTD_DAYS = 7               # menej ubehnutých dní mesiaca = slová a dopyty za posledných 30 dní
CONV_CLICK_RATIO = 0.5         # konverzie od tohto podielu klikov = meranie na pohľad
NEG_MIN_IMPRESSIONS = 100      # vylučujúce slovo: aspoň toľko zobrazení dopytu
NEG_MAX_CTR = 0.02             # a CTR pod touto hodnotou, bez konverzie
RANK_LOST_SWITCH = 0.30        # kampaň mimo konverzného biddingu: strata pre hodnotenie nad touto hodnotou
BUDGET_LOST_LIMITED = 0.10     # kampaň obmedzená rozpočtom: strata pre rozpočet nad touto hodnotou
TOP = 25                       # najviac riadkov v jednom zozname

OK, RISK, FAIL, UNKNOWN = "v poriadku", "riziko", "porušenie", "neoverené"
VANITY_CATEGORIES = {"PAGE_VIEW", "ENGAGEMENT"}
LEAD_CATEGORIES = {"SIGNUP", "SUBMIT_LEAD_FORM", "CONTACT", "REQUEST_QUOTE", "BOOK_APPOINTMENT", "PHONE_CALL_LEAD",
                   "IMPORTED_LEAD", "GET_DIRECTIONS", "OUTBOUND_CLICK"}
STRATEGIES = {"TARGET_ROAS": "tROAS", "MAXIMIZE_CONVERSION_VALUE": "Max. hodnota", "TARGET_CPA": "tCPA",
              "MAXIMIZE_CONVERSIONS": "Max. konverzie", "TARGET_SPEND": "Max. kliknutia", "MANUAL_CPC": "Ručná CPC",
              "TARGET_IMPRESSION_SHARE": "Cieľový podiel zobrazení"}


# ---------- čisté výpočty ----------

def ratio(a: float, b: float) -> float | None:
    """Pomer zo súčtov; None, keď menovateľ chýba."""
    return a / b if b else None


def fold(text: str) -> str:
    """Malé písmená bez diakritiky, na porovnanie slov."""
    return "".join(ch for ch in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(ch))


def windows(today: date) -> dict:
    """Okná kontroly. Posledný deň dát je včerajšok; prvého v mesiaci je prebiehajúci mesiac prázdny."""
    yesterday = today - timedelta(days=1)
    mtd_start = today.replace(day=1)
    last_end = mtd_start - timedelta(days=1)
    last_start = last_end.replace(day=1)
    first = last_start
    for _ in range(2):                                   # ešte dva celé mesiace dozadu
        first = (first - timedelta(days=1)).replace(day=1)
    mtd_days = (yesterday - mtd_start).days + 1 if yesterday >= mtd_start else 0
    if mtd_days >= MIN_MTD_DAYS:
        kw_start, kw_label = mtd_start, "prebiehajúci mesiac"
    else:
        kw_start, kw_label = yesterday - timedelta(days=29), "posledných 30 dní (z mesiaca ubehlo málo dní)"
    return {"yesterday": yesterday, "mtd_start": mtd_start, "mtd_days": mtd_days, "last_start": last_start,
            "last_end": last_end, "first": first, "kw_start": kw_start, "kw_end": yesterday, "kw_label": kw_label}


def monthly_ctr(rows: list[dict], mtd_month: str, skip: tuple[str, ...] = ("SMART",)) -> list[dict]:
    """CTR účtu po mesiacoch zo súčtov klikov a zobrazení, bez kampaní typu `skip` (Smart kampane sú vyňaté)."""
    by: dict[str, dict] = {}
    for r in rows:
        if r["channel"] in skip:
            continue
        m = by.setdefault(r["month"], {"month": r["month"], "impressions": 0.0, "clicks": 0.0, "cost": 0.0,
                                       "conversions": 0.0})
        for key in ("impressions", "clicks", "cost", "conversions"):
            m[key] += r[key]
    out = sorted(by.values(), key=lambda m: m["month"])
    for m in out:
        m["ctr"] = ratio(m["clicks"], m["impressions"])
        m["complete"] = m["month"] < mtd_month
    return out


def ctr_status(months: list[dict], age_days: int | None = None) -> tuple[str, str]:
    """Stav pravidla CTR. Dva posledné celé mesiace pod prahom = porušenie; posledný celý alebo prebiehajúci
    pod prahom = riziko. Mesiac bez zobrazení sa neposudzuje."""
    if age_days is not None and age_days < CTR_REVIEW_AGE_DAYS:
        return OK, f"účet má {age_days} dní, Google CTR posudzuje až od {CTR_REVIEW_AGE_DAYS} dní"
    judged = [m for m in months if m["ctr"] is not None]
    if not judged:
        return UNKNOWN, "žiadne zobrazenia v okne"
    complete = [m for m in judged if m["complete"]]
    if len(complete) >= 2 and all(m["ctr"] < CTR_RULE for m in complete[-2:]):
        return FAIL, "posledné dva celé mesiace pod 5 %: účtu hrozí deaktivácia alebo už nastala"
    current = [m for m in judged if not m["complete"]]
    if complete and complete[-1]["ctr"] < CTR_RULE:
        return RISK, "posledný celý mesiac pod 5 %: ďalší mesiac pod prahom znamená deaktiváciu"
    if current and current[-1]["ctr"] < CTR_RULE:
        return RISK, "prebiehajúci mesiac je pod 5 %"
    return OK, "všetky posudzované mesiace nad 5 %"


def strip_match(text: str) -> str:
    """Text slova bez znakov typu zhody (úvodzovky, hranaté zátvorky, plus)."""
    return re.sub(r'[\[\]"+]', " ", text).strip()


def is_single_word(text: str) -> bool:
    """Jednoslovné slovo podľa Googlu: bez medzery a bez pomlčky, bodky či iného špeciálneho znaku."""
    core = strip_match(text)
    return bool(core) and re.fullmatch(r"[^\W_]+", core) is not None


def single_word_verdict(text: str, allowed: set[str]) -> str | None:
    """`fail` pre nepovolené jednoslovné slovo, `review` pre skratku veľkými písmenami, None pre povolené
    alebo viacslovné. `allowed` sú brandové slová a potvrdené diagnózy, už cez fold()."""
    if not is_single_word(text):
        return None
    core = strip_match(text)
    if fold(core) in GOOGLE_SINGLE_WORDS or fold(core) in allowed:
        return None
    if len(core) >= 2 and core.isupper():
        return "review"
    return "fail"


def keyword_findings(keywords: list[dict], allowed: set[str]) -> dict:
    """Roztriedi zapnuté slová. Každé slovo má `text`, `qs` (0 = bez skóre), `lp` (zážitok zo vstupnej stránky),
    `impressions`, `clicks`. Slovo, ktoré už porušuje pravidlo, sa medzi „na posúdenie“ nedáva."""
    out = {"low_qs": [], "single": [], "acronym": [], "generic": [], "no_score": 0, "total": len(keywords)}
    for k in keywords:
        verdict = single_word_verdict(k["text"], allowed)
        low = 1 <= k["qs"] <= 2
        if not k["qs"]:
            out["no_score"] += 1
        if low:
            out["low_qs"].append(k)
        if verdict == "fail":
            out["single"].append(k)
        elif verdict == "review":
            out["acronym"].append(k)
        ctr = ratio(k["clicks"], k["impressions"])
        if not low and verdict != "fail" and k.get("lp") == "BELOW_AVERAGE" and ctr is not None and ctr < CTR_RULE:
            out["generic"].append(k)
    out["status"] = FAIL if out["low_qs"] or out["single"] else RISK if out["acronym"] or out["generic"] else OK
    return out


def structure_findings(campaigns: list[dict], ad_groups: dict[str, int], campaign_sitelinks: dict[str, set],
                       account_sitelinks: set) -> dict:
    """Skupiny na kampaň Search a odkazy na podstránky. Odkazy kampane nahrádzajú účtové, keď nejaké má."""
    few_groups, few_links = [], []
    for c in campaigns:
        if c["channel"] != "SEARCH":
            continue
        groups = ad_groups.get(c["id"], 0)
        if groups < MIN_AD_GROUPS:
            few_groups.append({**c, "groups": groups})
        links = campaign_sitelinks.get(c["id"]) or account_sitelinks
        if len(links) < MIN_SITELINKS:
            few_links.append({**c, "sitelinks": len(links)})
    return {"few_groups": few_groups, "few_links": few_links, "status": FAIL if few_groups or few_links else OK}


def geo_findings(campaigns: list[dict], targeted: set[str]) -> dict:
    """Kampaň bez kladného cielenia polohy je porušenie; „prítomnosť alebo záujem“ je upozornenie."""
    no_geo = [c for c in campaigns if c["id"] not in targeted]
    interest = [c for c in campaigns if c["id"] in targeted and c["geo_type"] == "PRESENCE_OR_INTEREST"]
    return {"no_geo": no_geo, "interest": interest, "status": FAIL if no_geo else RISK if interest else OK}


def bidding_findings(campaigns: list[dict], created: date | None) -> dict:
    """Kampane mimo konverzného biddingu. Porušenie pri účte od 22. 4. 2019, riziko pri neznámom dátume,
    v poriadku pri staršom účte. Smart kampane sú vyňaté."""
    off = [c for c in campaigns if c["channel"] != "SMART" and c["strategy"] not in CONVERSION_BIDDING]
    if not off:
        return {"off": off, "status": OK, "why": "všetky kampane na konverznom biddingu"}
    if created is None:
        return {"off": off, "status": RISK, "why": "dátum založenia účtu nie je zadaný (--created); pri účte od "
                                                    "22. 4. 2019 je to porušenie"}
    if created >= SMART_BIDDING_SINCE:
        return {"off": off, "status": FAIL, "why": "účet založený od 22. 4. 2019 musí mať konverzný bidding v každej kampani"}
    return {"off": off, "status": OK, "why": "účet spred 22. 4. 2019, povinnosť konverzného biddingu sa naň nevzťahuje"}


def conversion_findings(actions: list[dict], last_month: dict | None) -> dict:
    """Meranie konverzií. `last_month` je súčet posledného celého mesiaca (clicks, conversions); konverzie sú
    len zo započítaných akcií (stĺpec Konverzie)."""
    counted = [a for a in actions if a["counted"]]
    vanity = [a for a in counted if a["category"] in VANITY_CATEGORIES]
    many = [a for a in counted if a["category"] in LEAD_CATEGORIES and a["counting"] == "MANY_PER_CLICK"]
    conversions = last_month["conversions"] if last_month else 0.0
    clicks = last_month["clicks"] if last_month else 0.0
    share = ratio(conversions, clicks)
    near_clicks = share is not None and share >= CONV_CLICK_RATIO
    if not counted:
        status, why = FAIL, "účet nemá žiadnu započítanú konverznú akciu"
    elif conversions < 1:
        status, why = FAIL, "v poslednom celom mesiaci nebola ani jedna konverzia (Google vyžaduje aspoň 1 mesačne)"
    elif vanity or many or near_clicks:
        status, why = RISK, "konverzie sú, nastavenie merania je na pohľad"
    else:
        status, why = OK, "aspoň 1 zmysluplná konverzia v poslednom celom mesiaci"
    return {"status": status, "why": why, "counted": counted, "vanity": vanity, "many": many,
            "near_clicks": near_clicks, "share": share, "conversions": conversions}


def ctr_fix_plan(keywords: list[dict], violating: set[str], target: float = CTR_TARGET) -> dict:
    """Plán opravy CTR nad slovami okna. Krok 1 pozastaví slová porušujúce pravidlá (`violating` = kľúče slov).
    Krok 2, len ak je CTR stále pod cieľom: slová s CTR pod 5 % a bez konverzie od najväčšej záťaže
    (zobrazenia × (cieľ − CTR slova)), po jednom, kým CTR nedosiahne cieľ. Slovo s konverziou sa v kroku 2
    nepozastavuje nikdy; v kroku 1 len pre porušenie pravidla a vypíše sa ako `converting_paused`."""
    rows = [k for k in keywords if k["impressions"] > 0]
    impressions = sum(k["impressions"] for k in rows)
    clicks = sum(k["clicks"] for k in rows)
    plan = {"start": ratio(clicks, impressions), "target": target, "impressions": impressions, "clicks": clicks,
            "step1": [], "step2": [], "protected": [], "converting_paused": []}
    for k in rows:
        if k["key"] in violating:
            impressions -= k["impressions"]
            clicks -= k["clicks"]
            plan["step1"].append(k)
            if k["conversions"] > 0:
                plan["converting_paused"].append(k)
    plan["after_step1"] = ratio(clicks, impressions)
    rest = [k for k in rows if k["key"] not in violating]
    low = [k for k in rest if (ratio(k["clicks"], k["impressions"]) or 0.0) < CTR_RULE]
    plan["protected"] = sorted((k for k in low if k["conversions"] > 0), key=lambda k: -k["impressions"])
    candidates = sorted((k for k in low if k["conversions"] <= 0),
                        key=lambda k: (-(k["impressions"] * (target - k["clicks"] / k["impressions"])), k["text"]))
    current = plan["after_step1"]
    for k in candidates:
        if current is None or current >= target:
            break
        impressions -= k["impressions"]
        clicks -= k["clicks"]
        current = ratio(clicks, impressions)
        plan["step2"].append({**k, "ctr_after": current})
    plan["after_step2"] = current
    paused = plan["step1"] + plan["step2"]
    plan["carried"] = {key: sum(k[key] for k in paused) for key in ("clicks", "cost", "conversions")}
    plan["reached"] = current is not None and current >= target
    return plan


def negative_candidates(terms: list[dict], paused_keys: set[str]) -> list[dict]:
    """Dopyty na vylúčenie: aspoň NEG_MIN_IMPRESSIONS zobrazení, CTR pod NEG_MAX_CTR, bez konverzie. Dopyt, ktorý
    priniesol slovo z plánu pozastavení, sa vynecháva (zmizne s ním)."""
    out = []
    for t in terms:
        if t.get("keyword_key") in paused_keys or t["conversions"] > 0 or t["impressions"] < NEG_MIN_IMPRESSIONS:
            continue
        if t["clicks"] / t["impressions"] < NEG_MAX_CTR:
            out.append(t)
    return sorted(out, key=lambda t: (-t["impressions"], t["term"]))


def keyword_candidates(terms: list[dict], keyword_texts: set[str]) -> list[dict]:
    """Nové slová z dopytov: aspoň dve slová, ešte nie je slovom, CTR od 5 % a aspoň 1 konverzia.
    `keyword_texts` sú texty zapnutých slov cez fold()."""
    out = []
    for t in terms:
        if len(t["term"].split()) < 2 or fold(t["term"]) in keyword_texts or t["conversions"] < 1:
            continue
        if t["impressions"] and t["clicks"] / t["impressions"] >= CTR_RULE:
            out.append(t)
    return sorted(out, key=lambda t: (-t["conversions"], t["term"]))


def above_cap(keywords: list[dict], campaigns: list[dict]) -> list[dict]:
    """Po kampaniach na konverznom biddingu: kliky, náklady a konverzie slov s priemernou CPC nad stropom
    a ich podiel na konverziách kampane. Priemer nad stropom neznamená, že každý klik bol drahší."""
    smart = {c["id"]: c for c in campaigns if c["strategy"] in CONVERSION_BIDDING}
    by: dict[str, dict] = {}
    for k in keywords:
        if k["campaign_id"] not in smart:
            continue
        row = by.setdefault(k["campaign_id"], {"name": smart[k["campaign_id"]]["name"], "conversions": 0.0,
                                               "cap_clicks": 0.0, "cap_cost": 0.0, "cap_conversions": 0.0})
        row["conversions"] += k["conversions"]
        if k["clicks"] and k["cost"] / k["clicks"] > BID_CAP:
            row["cap_clicks"] += k["clicks"]
            row["cap_cost"] += k["cost"]
            row["cap_conversions"] += k["conversions"]
    for row in by.values():
        row["share"] = ratio(row["cap_conversions"], row["conversions"])
    return sorted(by.values(), key=lambda r: (-r["cap_conversions"], r["name"]))


def switch_candidates(campaigns: list[dict]) -> list[dict]:
    """Kampane mimo konverzného biddingu, ktoré v poslednom celom mesiaci stratili pre hodnotenie viac ako
    RANK_LOST_SWITCH podielu zobrazení a mali konverzie: strop ponuky ich v aukcii drží dole."""
    return [c for c in campaigns if c["channel"] != "SMART" and c["strategy"] not in CONVERSION_BIDDING
            and (c.get("rank_lost") or 0.0) > RANK_LOST_SWITCH and c.get("conversions", 0.0) > 0]


def spend_plan(campaigns: list[dict], last_month_cost: float) -> dict:
    """Rezerva grantu a kampane obmedzené rozpočtom. Horný odhad útraty navyše = náklady × (strata pre rozpočet ÷
    podiel zobrazení), pri rovnakej cene za klik; súčet sa orezáva rezervou."""
    headroom = max(GRANT_MONTHLY - last_month_cost, 0.0)
    limited = []
    for c in campaigns:
        lost, share = c.get("budget_lost") or 0.0, c.get("impression_share") or 0.0
        if lost > BUDGET_LOST_LIMITED and c.get("conversions", 0.0) >= 1 and share > 0:
            limited.append({**c, "extra": c["cost"] * lost / share, "budget_test": c["budget"] * (1 + lost / share)})
    extra = min(sum(c["extra"] for c in limited), headroom)
    return {"headroom": headroom, "used": ratio(last_month_cost, GRANT_MONTHLY), "limited": limited, "extra": extra,
            "budgets": sum(c["budget"] for c in campaigns)}


# ---------- čítanie ----------

def fetch_all(ga, customer_id: str, w: dict) -> dict:
    """Všetky dotazy účtu. Dotaz, ktorý zlyhá, vráti None a jeho kontrola vyjde ako „neoverené“."""
    errors: dict[str, str] = {}

    def run(name: str, query: str):
        try:
            return list(ga.search(customer_id=customer_id, query=query))
        except Exception as exc:                       # jeden dotaz nesmie zhodiť ostatné kontroly
            errors[name] = str(exc).strip().splitlines()[-1][:160] if str(exc).strip() else type(exc).__name__
            return None

    data: dict = {"errors": errors}
    rows = run("účet", "SELECT customer.descriptive_name, customer.currency_code FROM customer")
    data["name"] = rows[0].customer.descriptive_name if rows else customer_id
    data["currency"] = rows[0].customer.currency_code if rows else None

    rows = run("kampane po mesiacoch", f"""
        SELECT campaign.id, campaign.name, campaign.advertising_channel_type, segments.month,
               metrics.impressions, metrics.clicks, metrics.cost_micros, metrics.conversions
        FROM campaign
        WHERE segments.date BETWEEN '{w["first"]}' AND '{w["yesterday"]}' AND campaign.experiment_type = 'BASE'
          AND metrics.impressions > 0""")
    data["monthly"] = None if rows is None else [
        {"id": str(r.campaign.id), "channel": r.campaign.advertising_channel_type.name, "month": r.segments.month,
         "impressions": float(r.metrics.impressions), "clicks": float(r.metrics.clicks),
         "cost": r.metrics.cost_micros / 1e6, "conversions": float(r.metrics.conversions)} for r in rows]

    rows = run("kampane", """
        SELECT campaign.id, campaign.name, campaign.status, campaign.advertising_channel_type,
               campaign.bidding_strategy_type, campaign_budget.amount_micros,
               campaign.geo_target_type_setting.positive_geo_target_type
        FROM campaign WHERE campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'""")
    campaigns = None if rows is None else [
        {"id": str(r.campaign.id), "name": r.campaign.name, "channel": r.campaign.advertising_channel_type.name,
         "strategy": r.campaign.bidding_strategy_type.name, "budget": r.campaign_budget.amount_micros / 1e6,
         "geo_type": r.campaign.geo_target_type_setting.positive_geo_target_type.name,
         "cost": 0.0, "clicks": 0.0, "conversions": 0.0} for r in rows]
    rows = run("kampane za posledný celý mesiac", f"""
        SELECT campaign.id, metrics.clicks, metrics.cost_micros, metrics.conversions,
               metrics.search_impression_share, metrics.search_budget_lost_impression_share,
               metrics.search_rank_lost_impression_share
        FROM campaign
        WHERE segments.date BETWEEN '{w["last_start"]}' AND '{w["last_end"]}' AND campaign.status = 'ENABLED'
          AND campaign.experiment_type = 'BASE'""")
    if campaigns is not None and rows is not None:
        stats = {str(r.campaign.id): r.metrics for r in rows}
        for c in campaigns:
            m = stats.get(c["id"])
            if m is None:
                continue
            c.update(cost=m.cost_micros / 1e6, clicks=float(m.clicks), conversions=float(m.conversions),
                     impression_share=m.search_impression_share or None,
                     budget_lost=m.search_budget_lost_impression_share or None,
                     rank_lost=m.search_rank_lost_impression_share or None)
    data["campaigns"] = campaigns
    data["campaign_stats_ok"] = rows is not None

    rows = run("skupiny", """
        SELECT campaign.id, campaign.status, campaign.advertising_channel_type, ad_group.id, ad_group.status
        FROM ad_group
        WHERE campaign.status = 'ENABLED' AND ad_group.status = 'ENABLED'
          AND campaign.advertising_channel_type = 'SEARCH' AND campaign.experiment_type = 'BASE'""")
    if rows is None:
        data["ad_groups"] = None
    else:
        data["ad_groups"] = defaultdict(int)
        for r in rows:
            data["ad_groups"][str(r.campaign.id)] += 1

    rows = run("odkazy na podstránky kampaní", """
        SELECT campaign.id, campaign.status, asset.id, campaign_asset.field_type, campaign_asset.status
        FROM campaign_asset
        WHERE campaign_asset.field_type = 'SITELINK' AND campaign_asset.status = 'ENABLED'
          AND campaign.status = 'ENABLED'""")
    account_rows = run("odkazy na podstránky účtu", """
        SELECT asset.id, customer_asset.field_type, customer_asset.status FROM customer_asset
        WHERE customer_asset.field_type = 'SITELINK' AND customer_asset.status = 'ENABLED'""")
    if rows is None or account_rows is None:
        data["campaign_sitelinks"] = data["account_sitelinks"] = None
    else:
        data["campaign_sitelinks"] = defaultdict(set)
        for r in rows:
            data["campaign_sitelinks"][str(r.campaign.id)].add(r.asset.id)
        data["account_sitelinks"] = {r.asset.id for r in account_rows}

    rows = run("cielenie polohy", """
        SELECT campaign.id, campaign.status, campaign_criterion.type, campaign_criterion.negative
        FROM campaign_criterion
        WHERE campaign_criterion.type IN ('LOCATION', 'PROXIMITY') AND campaign_criterion.negative = FALSE
          AND campaign.status = 'ENABLED'""")
    data["geo_targeted"] = None if rows is None else {str(r.campaign.id) for r in rows}

    rows = run("slová", """
        SELECT campaign.id, campaign.name, campaign.status, ad_group.id, ad_group.name, ad_group.status,
               ad_group_criterion.criterion_id, ad_group_criterion.keyword.text,
               ad_group_criterion.keyword.match_type, ad_group_criterion.status,
               ad_group_criterion.quality_info.quality_score, ad_group_criterion.quality_info.post_click_quality_score
        FROM ad_group_criterion
        WHERE ad_group_criterion.type = 'KEYWORD' AND ad_group_criterion.negative = FALSE
          AND ad_group_criterion.status = 'ENABLED' AND ad_group.status = 'ENABLED'
          AND campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'""")
    stats_rows = run("výkon slov", f"""
        SELECT ad_group.id, ad_group_criterion.criterion_id,
               metrics.impressions, metrics.clicks, metrics.cost_micros, metrics.conversions
        FROM keyword_view
        WHERE segments.date BETWEEN '{w["kw_start"]}' AND '{w["kw_end"]}'""")
    if rows is None:
        data["keywords"] = None
    else:
        stats = {} if stats_rows is None else {
            f"{r.ad_group.id}~{r.ad_group_criterion.criterion_id}": r.metrics for r in stats_rows}
        data["keywords"] = []
        for r in rows:
            key = f"{r.ad_group.id}~{r.ad_group_criterion.criterion_id}"
            m = stats.get(key)
            data["keywords"].append({
                "key": key, "campaign_id": str(r.campaign.id), "campaign": r.campaign.name, "ad_group": r.ad_group.name,
                "text": r.ad_group_criterion.keyword.text, "match": r.ad_group_criterion.keyword.match_type.name,
                "qs": int(r.ad_group_criterion.quality_info.quality_score or 0),
                "lp": r.ad_group_criterion.quality_info.post_click_quality_score.name,
                "impressions": float(m.impressions) if m else 0.0, "clicks": float(m.clicks) if m else 0.0,
                "cost": m.cost_micros / 1e6 if m else 0.0, "conversions": float(m.conversions) if m else 0.0})
    data["keyword_stats_ok"] = stats_rows is not None

    rows = run("kontrolný súčet vyhľadávania", f"""
        SELECT campaign.id, campaign.status, campaign.advertising_channel_type, metrics.impressions, metrics.clicks
        FROM campaign
        WHERE segments.date BETWEEN '{w["kw_start"]}' AND '{w["kw_end"]}' AND campaign.status = 'ENABLED'
          AND campaign.advertising_channel_type = 'SEARCH' AND campaign.experiment_type = 'BASE'""")
    data["search_total"] = None if rows is None else {
        "impressions": float(sum(r.metrics.impressions for r in rows)), "clicks": float(sum(r.metrics.clicks for r in rows))}

    rows = run("dopyty", f"""
        SELECT search_term_view.search_term, campaign.id, ad_group.id, ad_group.name,
               segments.keyword.ad_group_criterion,
               metrics.impressions, metrics.clicks, metrics.cost_micros, metrics.conversions
        FROM search_term_view
        WHERE segments.date BETWEEN '{w["kw_start"]}' AND '{w["kw_end"]}' AND metrics.impressions > 0""")
    data["terms"] = None if rows is None else [
        {"term": r.search_term_view.search_term, "ad_group": r.ad_group.name,
         "keyword_key": r.segments.keyword.ad_group_criterion.rsplit("/", 1)[-1],
         "impressions": float(r.metrics.impressions), "clicks": float(r.metrics.clicks),
         "cost": r.metrics.cost_micros / 1e6, "conversions": float(r.metrics.conversions)} for r in rows]

    rows = run("konverzné akcie", """
        SELECT conversion_action.name, conversion_action.category, conversion_action.status,
               conversion_action.include_in_conversions_metric, conversion_action.counting_type
        FROM conversion_action WHERE conversion_action.status = 'ENABLED'""")
    data["actions"] = None if rows is None else [
        {"name": r.conversion_action.name, "category": r.conversion_action.category.name,
         "counted": bool(r.conversion_action.include_in_conversions_metric),
         "counting": r.conversion_action.counting_type.name} for r in rows]
    return data


# ---------- výpis ----------

def pct(x: float | None, decimals: int = 2) -> str:
    return "—" if x is None else f"{x * 100:.{decimals}f} %".replace(".", ",")


def month_label(month: str) -> str:
    return f"{month[5:7]}/{month[:4]}"


def keyword_line(k: dict) -> str:
    return f"`{k['text']}` ({cell(k['campaign'])} › {cell(k['ad_group'])})"


def listing(items: list[str], more: str = "ďalších") -> str:
    shown = "; ".join(items[:TOP])
    return shown + (f"; … a {more} {len(items) - TOP}" if len(items) > TOP else "")


def report(account: dict, ga, today: date, allowed: set[str], created: date | None, target: float) -> dict:
    """Vypíše účet a vráti stavy kontrol (na testovanie a prípadný súhrn)."""
    w = windows(today)
    d = fetch_all(ga, account["customer_id"], w)
    money = d["currency"] or "USD"
    print(f"\n## {d['name']} ({account['customer_id']})\n")
    print(f"CTR: {month_label(str(w['first']))} až {w['yesterday']}. Slová a dopyty: {w['kw_start']} až {w['kw_end']} "
          f"({w['kw_label']}). Konverzie, rozpočet a podiel zobrazení: {w['last_start']} až {w['last_end']}.")
    if d["currency"] and d["currency"] != "USD":
        print(f"\n⚠️ Účet je v mene {d['currency']}: sumy programu (2, 329, 10 000 USD) sú porovnané bez prepočtu.")
    statuses: dict[str, str] = {}
    lines: list[tuple[str, str, str]] = []

    # 1. CTR
    months, months_search = [], []
    if d["monthly"] is None:
        statuses["ctr"] = UNKNOWN
        lines.append(("1. CTR účtu", UNKNOWN, "dotaz zlyhal"))
    else:
        mtd_month = str(w["mtd_start"])
        months = monthly_ctr(d["monthly"], mtd_month)
        age = (today - created).days if created else None
        statuses["ctr"], why = ctr_status(months, age)
        lines.append(("1. CTR účtu", statuses["ctr"], why))
        if any(r["channel"] == "PERFORMANCE_MAX" for r in d["monthly"]):
            months_search = monthly_ctr(d["monthly"], mtd_month, skip=("SMART", "PERFORMANCE_MAX"))

    # 2. slová
    kw = None
    if d["keywords"] is None:
        statuses["keywords"] = UNKNOWN
        lines.append(("2. Slová", UNKNOWN, "dotaz zlyhal"))
    else:
        kw = keyword_findings(d["keywords"], allowed)
        statuses["keywords"] = kw["status"]
        lines.append(("2. Slová", kw["status"],
                      f"{len(kw['low_qs'])} so skóre 1–2, {len(kw['single'])} jednoslovných, "
                      f"{len(kw['acronym']) + len(kw['generic'])} na posúdenie; {kw['total']} zapnutých, "
                      f"{kw['no_score']} bez skóre"))

    # 3. štruktúra
    structure = None
    if d["campaigns"] is None or d["ad_groups"] is None or d["campaign_sitelinks"] is None:
        statuses["structure"] = UNKNOWN
        lines.append(("3. Štruktúra", UNKNOWN, "dotaz zlyhal"))
    else:
        structure = structure_findings(d["campaigns"], d["ad_groups"], d["campaign_sitelinks"], d["account_sitelinks"])
        statuses["structure"] = structure["status"]
        lines.append(("3. Štruktúra", structure["status"],
                      f"{len(structure['few_groups'])} kampaní s menej ako {MIN_AD_GROUPS} skupinami, "
                      f"{len(structure['few_links'])} s menej ako {MIN_SITELINKS} odkazmi na podstránky"))

    # 4. poloha
    geo = None
    if d["campaigns"] is None or d["geo_targeted"] is None:
        statuses["geo"] = UNKNOWN
        lines.append(("4. Poloha", UNKNOWN, "dotaz zlyhal"))
    else:
        geo = geo_findings(d["campaigns"], d["geo_targeted"])
        statuses["geo"] = geo["status"]
        lines.append(("4. Poloha", geo["status"], f"{len(geo['no_geo'])} kampaní bez cielenia polohy, "
                                                   f"{len(geo['interest'])} na „prítomnosť alebo záujem“"))

    # 5. bidding
    bidding = None
    if d["campaigns"] is None:
        statuses["bidding"] = UNKNOWN
        lines.append(("5. Bidding", UNKNOWN, "dotaz zlyhal"))
    else:
        bidding = bidding_findings(d["campaigns"], created)
        statuses["bidding"] = bidding["status"]
        lines.append(("5. Bidding", bidding["status"],
                      f"{len(bidding['off'])} z {len(d['campaigns'])} kampaní mimo konverzného biddingu; {bidding['why']}"))

    # 6. konverzie
    conv = None
    last = next((m for m in months if m["month"] == str(w["last_start"])), None)
    if d["actions"] is None or d["monthly"] is None:
        statuses["conversions"] = UNKNOWN
        lines.append(("6. Konverzie", UNKNOWN, "dotaz zlyhal"))
    else:
        conv = conversion_findings(d["actions"], last)
        statuses["conversions"] = conv["status"]
        lines.append(("6. Konverzie", conv["status"], conv["why"]))

    statuses["survey"] = UNKNOWN
    lines.append(("7. Dotazník programu", UNKNOWN, "API ho nevidí: opýtaj sa klienta alebo pozri e-mail od Googlu"))

    print("\n### Súlad s pravidlami programu\n")
    print("| Kontrola | Stav | Zistenie |")
    print("|---|---|---|")
    icon = {OK: "✅", RISK: "⚠️", FAIL: "⛔", UNKNOWN: "❔"}
    for name, status, why in lines:
        print(f"| {name} | {icon[status]} {status} | {why} |")
    for name, error in d["errors"].items():
        print(f"\nDotaz „{name}“ zlyhal: {error}")

    if months:
        print("\n**CTR po mesiacoch** (bez Smart kampaní, zo súčtov klikov a zobrazení)\n")
        print(f"| Mesiac | Zobrazenia | Kliky | CTR | Náklady ({money}) | Konverzie |")
        print("|---|---:|---:|---:|---:|---:|")
        for m in months:
            note = "" if m["complete"] else " (prebieha)"
            print(f"| {month_label(m['month'])}{note} | {sk_num(m['impressions'])} | {sk_num(m['clicks'])} | {pct(m['ctr'])} "
                  f"| {sk_num(m['cost'], 2)} | {sk_num(m['conversions'], 1)} |")
        if months_search:
            print("\nÚčet má Performance Max. Či ho Google do CTR 5 % počíta, nie je uvedené; len vyhľadávanie: "
                  + ", ".join(f"{month_label(m['month'])} {pct(m['ctr'])}" for m in months_search) + ".")

    if kw:
        if kw["low_qs"]:
            print(f"\n**Quality Score 1–2 (pozastaviť alebo odstrániť), {len(kw['low_qs'])}:** "
                  + listing([f"{keyword_line(k)} QS {k['qs']}" for k in kw["low_qs"]]))
        if kw["single"]:
            print(f"\n**Jednoslovné slová mimo výnimiek, {len(kw['single'])}:** "
                  + listing([keyword_line(k) for k in kw["single"]]))
            print("\nVlastné brandové slová zadaj cez `--brand`, uznané diagnózy cez `--allow`; z výpisu zmiznú.")
        if kw["acronym"]:
            print(f"\n**Skratky na potvrdenie, {len(kw['acronym'])}:** " + listing([keyword_line(k) for k in kw["acronym"]]))
        if kw["generic"]:
            print(f"\n**Možno príliš všeobecné (podpriemerná vstupná stránka a CTR pod 5 %), {len(kw['generic'])}:** "
                  + listing([keyword_line(k) for k in kw["generic"]]))
    if structure:
        if structure["few_groups"]:
            print(f"\n**Kampane s menej ako {MIN_AD_GROUPS} zapnutými skupinami:** "
                  + listing([f"{cell(c['name'])} ({c['groups']})" for c in structure["few_groups"]]))
        if structure["few_links"]:
            print(f"\n**Kampane s menej ako {MIN_SITELINKS} odkazmi na podstránky:** "
                  + listing([f"{cell(c['name'])} ({c['sitelinks']})" for c in structure["few_links"]]))
    if geo:
        if geo["no_geo"]:
            print("\n**Kampane bez cielenia polohy (zobrazujú sa celosvetovo):** "
                  + listing([cell(c["name"]) for c in geo["no_geo"]]))
        if geo["interest"]:
            print(f"\n**„Prítomnosť alebo záujem“, {len(geo['interest'])} kampaní:** pri lokálnej službe prepni na "
                  "„prítomnosť“; pri zbierke na celú krajinu je to v poriadku. "
                  + listing([cell(c["name"]) for c in geo["interest"]]))
    if bidding and bidding["off"]:
        print("\n**Kampane mimo konverzného biddingu:** "
              + listing([f"{cell(c['name'])} ({STRATEGIES.get(c['strategy'], c['strategy'])})" for c in bidding["off"]]))
        print(f"\nMimo konverzného biddingu platí strop ponuky {BID_CAP:.0f} USD. Bez konverzných dát Google pripúšťa "
              "štart na Max. kliknutia; kampaň mimo pravidla môže prepnúť sám.")
    if conv:
        if conv["counted"]:
            print("\n**Započítané konverzné akcie:** "
                  + listing([f"{cell(a['name'])} ({a['category']})" for a in conv["counted"]]))
        if conv["vanity"]:
            print("\n⚠️ Započítané akcie typu návšteva stránky či zapojenie (Google ich chce v kategórii „Other“ a mimo "
                  "stĺpca Konverzie): " + listing([cell(a["name"]) for a in conv["vanity"]]))
        if conv["many"]:
            print("\n⚠️ Dopyt alebo registrácia počítaná „každá“ (pri leade počítaj jednu na klik): "
                  + listing([cell(a["name"]) for a in conv["many"]]))
        if conv["near_clicks"]:
            print(f"\n⚠️ Konverzie tvoria {pct(conv['share'], 0)} klikov posledného celého mesiaca. Google hovorí, že "
                  f"počet konverzií sa nemá blížiť počtu klikov; prah {CONV_CLICK_RATIO * 100:.0f} % je pracovný.")

    # --- oprava CTR ---
    plan = None
    if d["keywords"] is not None and kw is not None:
        print("\n### Oprava CTR\n")
        if not d["keyword_stats_ok"]:
            print("Výkon slov sa nepodarilo prečítať, plán nejde zostaviť.")
        else:
            violating = {k["key"] for k in kw["low_qs"] + kw["single"]}
            plan = ctr_fix_plan(d["keywords"], violating, target)
            total = d["search_total"]
            if total:
                diff = total["impressions"] - plan["impressions"]
                print(f"Kontrolný súčet: slová {sk_num(plan['impressions'])} zobrazení a {sk_num(plan['clicks'])} klikov, "
                      f"kampane vyhľadávania {sk_num(total['impressions'])} a {sk_num(total['clicks'])} "
                      f"(rozdiel {sk_num(diff)} zobrazení: pozastavené slová, automatické cielenie).\n")
            if plan["start"] is None:
                print("Zapnuté slová nemali v okne žiadne zobrazenia; posúdiť ide len štruktúru, polohu, bidding a meranie.")
            else:
                print(f"1. Východisko: CTR slov {pct(plan['start'])}, cieľ {pct(target, 1)} (pracovný, rezerva nad 5 %).")
                print(f"2. Pozastaviť slová porušujúce pravidlá ({len(plan['step1'])} so zobrazeniami v okne): "
                      f"CTR {pct(plan['after_step1'])}.")
                if plan["converting_paused"]:
                    print("   Medzi nimi sú slová s konverziou, navrhni za ne viacslovnú náhradu: "
                          + listing([keyword_line(k) for k in plan["converting_paused"]]))
                if plan["step2"]:
                    print("3. Pozastaviť slová s CTR pod 5 % a bez konverzie, od najväčšej záťaže:\n")
                    print("| Slovo | Zobrazenia | Kliky | CTR slova | CTR účtu po kroku |")
                    print("|---|---:|---:|---:|---:|")
                    for k in plan["step2"][:TOP]:
                        print(f"| {keyword_line(k)} | {sk_num(k['impressions'])} | {sk_num(k['clicks'])} "
                              f"| {pct(k['clicks'] / k['impressions'])} | {pct(k['ctr_after'])} |")
                    if len(plan["step2"]) > TOP:
                        print(f"\n… a ďalších {len(plan['step2']) - TOP} slov.")
                    print()
                else:
                    print("3. Ďalšie pozastavenia kvôli CTR netreba.")
                if not plan["reached"]:
                    print(f"Cieľ {pct(target, 1)} sa pozastaveniami nedosiahne (CTR {pct(plan['after_step2'])}): zvyšok je "
                          "práca na reklamách a zhode slov.")
                if plan["protected"]:
                    print("Slová s konverziou a CTR pod 5 % sa nepozastavujú (zúž zhodu, doplň vylučujúce slová, zlepši "
                          "reklamu): " + listing([keyword_line(k) for k in plan["protected"]]))
                c = plan["carried"]
                print(f"\nCena plánu: pozastavené slová priniesli v okne {sk_num(c['clicks'])} klikov, "
                      f"{sk_num(c['cost'], 2)} {money} a {sk_num(c['conversions'], 1)} konverzií.")
        if d["terms"] is not None and plan is not None:
            paused = {k["key"] for k in plan["step1"] + plan["step2"]}
            negatives = negative_candidates(d["terms"], paused)
            if negatives:
                print(f"\n**Dopyty na vylúčenie** (aspoň {NEG_MIN_IMPRESSIONS} zobrazení, CTR pod "
                      f"{NEG_MAX_CTR * 100:.0f} %, bez konverzie; pracovné prahy). Dopyt, ktorý menuje vlastnú službu "
                      "organizácie, nevylučuj, je to problém reklamy. Platí 90-dňová poistka negatív.\n")
                print("| Dopyt | Skupina | Zobrazenia | Kliky | CTR |")
                print("|---|---|---:|---:|---:|")
                for t in negatives[:TOP]:
                    print(f"| {cell(t['term'])} | {cell(t['ad_group'])} | {sk_num(t['impressions'])} | {sk_num(t['clicks'])} "
                          f"| {pct(t['clicks'] / t['impressions'])} |")
            else:
                print("\nŽiadny dopyt nespĺňa prahy na vylúčenie.")

    # --- strop a využitie grantu ---
    if d["campaigns"] is not None:
        print(f"\n### Strop {BID_CAP:.0f} USD\n")
        if not d["campaign_stats_ok"]:
            print("Výkon kampaní za posledný celý mesiac sa nepodarilo prečítať.")
        else:
            rows = above_cap(d["keywords"] or [], d["campaigns"])
            hit = [r for r in rows if r["cap_clicks"]]
            if hit:
                print(f"Slová s priemernou CPC nad {BID_CAP:.0f} {money} v kampaniach na konverznom biddingu (okno slov). "
                      "Priemer nad stropom neznamená, že každý klik bol drahší.\n")
                print(f"| Kampaň | Kliky | Náklady ({money}) | Konverzie | Podiel na konverziách kampane |")
                print("|---|---:|---:|---:|---:|")
                for r in hit:
                    print(f"| {cell(r['name'])} | {sk_num(r['cap_clicks'])} | {sk_num(r['cap_cost'], 2)} "
                          f"| {sk_num(r['cap_conversions'], 1)} | {pct(r['share'], 0)} |")
            else:
                print(f"Žiadne slovo v kampani na konverznom biddingu nemalo priemernú CPC nad {BID_CAP:.0f} {money}.")
            switch = switch_candidates(d["campaigns"])
            if switch:
                print(f"\n**Kandidáti na Max. konverzie** (mimo konverzného biddingu, strata pre hodnotenie nad "
                      f"{RANK_LOST_SWITCH * 100:.0f} % a konverzie v poslednom celom mesiaci): "
                      + listing([f"{cell(c['name'])} (strata {pct(c['rank_lost'], 0)}, {sk_num(c['conversions'], 1)} konv.)"
                                 for c in switch]))

            print("\n### Využitie grantu\n")
            last_cost = last["cost"] if last else 0.0
            plan_spend = spend_plan(d["campaigns"], last_cost)
            print(f"- Posledný celý mesiac: {sk_num(last_cost, 2)} {money} z {sk_num(GRANT_MONTHLY)} "
                  f"({pct(plan_spend['used'], 1)}), rezerva {sk_num(plan_spend['headroom'])}. Nevyčerpaný grant sa neprenáša.")
            over = " Súčet je nad denným stropom programu; účet aj tak minie najviac 329 denne." \
                if plan_spend["budgets"] > GRANT_DAILY else ""
            print(f"- Súčet denných rozpočtov zapnutých kampaní: {sk_num(plan_spend['budgets'], 2)} {money}, "
                  f"strop programu {sk_num(GRANT_DAILY)}.{over}")
            if plan_spend["limited"]:
                print(f"- Kampane obmedzené rozpočtom (strata nad {BUDGET_LOST_LIMITED * 100:.0f} % a aspoň 1 konverzia); "
                      "horný odhad pri rovnakej cene za klik:")
                for c in plan_spend["limited"]:
                    print(f"  - {cell(c['name'])}: strata {pct(c['budget_lost'], 0)}, navyše do {sk_num(c['extra'], 2)} "
                          f"{money} mesačne, denný rozpočet na skúšku {sk_num(c['budget_test'], 2)}")
                print(f"  Spolu najviac {sk_num(plan_spend['extra'], 2)} {money} mesačne. Rozpočty dvíhaj až po oprave CTR.")
            else:
                print("- Žiadna kampaň nie je obmedzená rozpočtom: brzdou nie je rozpočet, ale zoznam slov, hodnotenie "
                      "reklám a strop ponuky.")
            if d["terms"] is not None and d["keywords"] is not None:
                new = keyword_candidates(d["terms"], {fold(k["text"]) for k in d["keywords"]})
                if new:
                    print("- Nové slová z dopytov (aspoň dve slová, CTR od 5 %, aspoň 1 konverzia), do skupiny, ktorá ich "
                          "priniesla: " + listing([f"`{t['term']}` ({cell(t['ad_group'])})" for t in new]))
                else:
                    print("- Žiadny dopyt s konverziou, ktorý by ešte nebol slovom.")

    print("\nPoradie krokov: 1. súlad (⛔), 2. CTR, 3. meranie a konverzný bidding, 4. až potom viac útraty. Zmeny v účte "
          "až po schválení; pravidlá: `references/ad-grants-tactics.md`.")
    return statuses


def parse_words(text: str | None) -> set[str]:
    return {fold(w.strip()) for w in (text or "").split(",") if w.strip()}


def main() -> int:
    parser = argparse.ArgumentParser(description="Grantový účet (Google Ad Grants): súlad, oprava CTR, využitie grantu")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--client")
    target.add_argument("--customer-id")
    parser.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    parser.add_argument("--brand", help="vlastné brandové slová oddelené čiarkou (smú byť jednoslovné)")
    parser.add_argument("--allow", help="ďalšie povolené jednoslovné slová (uznané diagnózy), oddelené čiarkou")
    parser.add_argument("--created", help="dátum založenia grantového účtu YYYY-MM-DD")
    parser.add_argument("--ctr-target", type=float, default=CTR_TARGET * 100, help="cieľ CTR v percentách")
    args = parser.parse_args()

    if args.customer_id:
        account = {"customer_id": args.customer_id.replace("-", ""), "login_customer_id": args.login_customer_id}
    else:
        found = [a for a in load_accounts() if a["client"] == args.client]
        if not found:
            print(f"Klient {args.client} nie je v operations/daily-check-config.json; použi --customer-id.")
            return 1
        account = found[0]
    try:
        created = date.fromisoformat(args.created) if args.created else None
    except ValueError:
        print("--created musí byť v tvare YYYY-MM-DD.")
        return 1
    target_ctr = args.ctr_target / 100
    if not CTR_RULE <= target_ctr < 1:
        print("--ctr-target musí byť aspoň 5 (pravidlo programu).")
        return 1
    today = date.today()
    print(f"# Grantový účet: súlad a využitie, {today.isoformat()}\n\nPravidlá programu Google Ad Grants overené "
          f"21. 12. 2026 (`references/ad-grants-tactics.md`). Skript v účte nič nemení.")
    try:
        ga = build_client(account.get("login_customer_id") or os.environ["GOOGLE_ADS_CUSTOMER_ID"]
                          ).get_service("GoogleAdsService")
        report(account, ga, today, parse_words(args.brand) | parse_words(args.allow), created, target_ctr)
    except Exception as exc:
        print(f"\nNepodarilo sa skontrolovať: {str(exc)[:300]}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

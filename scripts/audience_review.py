#!/usr/bin/env python3
"""
Publiká, remarketingové zoznamy, Customer Match a demografia (Google Ads)
========================================================================

ÚČEL
    Prečíta publiká a demografiu účtu za 90 dní a spočíta podklady pre `/audience-review`. Skript počíta,
    výklad je v `operations/playbooks/audience-review-skill.md`. Výstup:

      0. ROZSAH — účet, okno, náklady, konverzie, policy brána (z prepínača podľa briefu, API ju nevie).
      1. PUBLIKÁ V SEARCHI — pozorovanie alebo cielenie po skupinách, kampane bez segmentov, e-shop bez
         remarketingového zoznamu v pozorovaní, úpravy ponúk, ktoré stratégia ignoruje, a test segmentov
         (ad_group_audience_view, campaign_audience_view) oproti vlastnej kampani.
      2. REMARKETINGOVÉ ZOZNAMY — či môžu bežať (100+ používateľov), či sa plnia, kde sú pripojené (aj ako
         signál PMax a Demand Gen), čo je zatvorené, prázdne alebo nenájdené; či účet má okrem systémových
         a všetkých návštevníkov vlastné zoznamy a zoznam s členstvom 60+ dní.
      3. CUSTOMER MATCH — veľkosť, miera zhody, ako dávno bol nahratý (z názvu), použitie.
      4. DEMOGRAFIA — vek, pohlavie, príjem, rodičia: pokrytie a neznámy podiel, prehľad za účet, test po
         kampaniach, vylúčené skupiny oproti zvyšku účtu, vylúčené „neznáme“, úpravy ponúk.
      Na začiatku skórekarta (✅ / ⚠️ / ❌ / ❓ neznáme / — nehodnotené) a akcie podľa peňazí.

    Skript LEN ČÍTA a v účte nič nemení. Vylúčenia a pridanie zoznamov navrhuje Claude podľa playbooku,
    zapisuje sa až po schválení (`scripts/ads_write.py`).

POUŽITIE
    python3 scripts/audience_review.py --client svetloshop_cz
    python3 scripts/audience_review.py --client notebookbazar --days 120
    python3 scripts/audience_review.py --client novostav --goal-cpa 60
    python3 scripts/audience_review.py --customer-id 1234567890 --login-customer-id 1234567890 --policy sensitive

    --client / --customer-id   účet z konfigurácie / mimo nej (+ --login-customer-id)
    --days                     okno do včerajška (default 90: segmenty po rozdelení potrebujú dáta)
    --goal-cpa                 cieľová cena za konverziu z briefu (na vylúčené skupiny; inak cena účtu za okno)
    --policy                   normal | sensitive | housing (citlivá kategória Googlu / bývanie, zamestnanie,
                               úvery v USA a Kanade); určí sa z briefu, default normal
    --json                     uložiť výsledok aj strojovo

TEST SEGMENTU
    Očakávané konverzie = náklady segmentu × konverzie kampane ÷ náklady kampane. Konverzie segmentu sa zaokrúhlia
    a z Poissonovho rozdelenia sa prečíta, aká je šanca na taký nízky (vysoký) počet náhodou.
      drahý          šanca ≤ 5 % a očakávané ≥ 5
      silný          šanca ≤ 5 % a konverzie ≥ 5
      na vylúčenie   0 konverzií a očakávané ≥ 3 (náklady ≥ 3× cena kampane; náhodou ~5 %)
      tenký          očakávané < 3 a konverzie < 5;  inak v norme
    Len zapnuté kampane s 10+ konverziami. Neznáme segmenty sa netestujú. Zhruba 1 z 20 segmentov prejde 5 %
    náhodou, výstup preto uvádza, koľko segmentov sa testovalo a koľko by vyšlo náhodou.

OBMEDZENIA
    - Zoznamy, vylúčenia a nastavenia sú dnešný stav, metriky za okno.
    - Podobné publiká (SIMILAR, ukončené) a lookalike segmenty Demand Gen veľkosť nevracajú: do kontroly
      „môže bežať“ sa nerátajú.
    - Dátum nahratia Customer Match API nevracia: skript ho číta z názvu zoznamu (napr. „k 27.10.2025“).
    - Zoznam, ktorým skupina cieli (Display, Video, Demand Gen, Search v režime cielenia), nie je kandidát na
      vylúčenie: hodnotí sa ako kampaň.
    - Pri Smart Biddingu vek a pohlavie zohľadňuje Google sám v každej aukcii; drahý alebo silný segment je na
      sledovanie, nie na úpravu ponuky (ppc-audit 8.13).
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from datetime import date, timedelta

from budget_advisor import build_client, cell, sk_num               # rovnaký priečinok
from display_video_review import campaign_goal                      # rovnaký priečinok
from search_structure import load_accounts                          # rovnaký priečinok
from stat_models import poisson_cdf                                 # rovnaký priečinok
import target_age                                                   # rovnaký priečinok

AUDIENCE_TYPES = ("USER_LIST", "USER_INTEREST", "CUSTOM_AUDIENCE", "COMBINED_AUDIENCE")
# Úpravy ponúk pre publiká a demografiu Google uplatní len pri Ručnej CPC a Max. kliknutiach.
BID_ADJUST_STRATEGIES = {"MANUAL_CPC", "TARGET_SPEND", "ENHANCED_CPC"}
# Shopping demografickú úpravu ponuky podľa dostupných zdrojov neprijme (len vylúčenie); Google to nepotvrdzuje,
# overiť v rozhraní (storegrowers.com, 11/2026).
NO_DEMO_BID_CHANNELS = {"SHOPPING", "PERFORMANCE_MAX"}
OBSERVATION_DEFAULT = {"SEARCH", "SHOPPING"}   # skupina bez nastavenia publika: pozorovanie; inde cielenie
MIN_CAMPAIGN_CONV = 10      # testujú sa len segmenty kampaní s 10+ konverziami za okno
P_LIMIT = 0.05
MIN_EXPECTED_COSTLY = 5.0
MIN_CONV_STRONG = 5
MIN_EXPECTED_EXCLUDE = 3.0  # 0 konverzií pri očakávaných 3+ = náhodou ~5 %
MIN_LIST_SIZE = 100         # Google: aspoň 100 aktívnych používateľov za 30 dní v sieti
MATCH_RATE_WARN = 30        # miera zhody Customer Match pod 30 %: chýbajú telefóny alebo mená s PSČ
CM_STALE_DAYS = 180         # Customer Match starší ako pol roka: nahrať znova
DEMO_FAIL_SHARE = 0.05      # kandidáti na vylúčenie nad 5 % nákladov účtu = ❌
BID_ADJUST_MAX = 0.30       # úprava ponuky najviac ±30 %
NO_SIZE_TYPES = {"SIMILAR", "LOOKALIKE"}
MIN_LONG_LIFE = 60          # zoznam návštevníkov kratší než 60 dní nepokryje dlhšie rozhodovanie (B2B, drahší tovar)
# Zoznamy, ktoré Google alebo prepojenie GA4 založí samo: nehovoria nič o tom, či má účet vlastné publiká.
SYSTEM_LIST_PATTERNS = ("all visitors (adwords)", "adwords optimized list", "all converters", "all users of ",
                        "purchasers of ", "(system-defined)")
LIFE_FOREVER = 10000        # membership_life_span 10000 = členstvo nevyprší

DIMENSIONS = {               # view, pole kritéria, neznáme hodnoty
    "vek": ("age_range_view", "age_range", {"AGE_RANGE_UNDETERMINED", "UNKNOWN"}),
    "pohlavie": ("gender_view", "gender", {"UNDETERMINED", "UNKNOWN"}),
    "príjem": ("income_range_view", "income_range", {"INCOME_RANGE_UNDETERMINED", "UNKNOWN"}),
    "rodičia": ("parental_status_view", "parental_status", {"UNDETERMINED", "UNKNOWN"}),
}
INCOME_NAMES = {"INCOME_RANGE_0_50": "spodných 50 %", "INCOME_RANGE_50_60": "41–50 %", "INCOME_RANGE_60_70": "31–40 %",
                "INCOME_RANGE_70_80": "21–30 %", "INCOME_RANGE_80_90": "11–20 %", "INCOME_RANGE_90_UP": "top 10 %"}
SOURCE_HINT = {"RULE_BASED": "pravidlo zoznamu a Google tag na stránkach z pravidla",
               "REMARKETING": "prepojenie s GA4 a udalosti, z ktorých sa zoznam plní",
               "LOGICAL": "zoznamy, z ktorých je zložený", "BASIC": "konverznú akciu alebo tag zoznamu",
               "CRM_BASED": "nahratie zoznamu zákazníkov"}
STRATEGY_NAMES = {"TARGET_ROAS": "tROAS", "MAXIMIZE_CONVERSION_VALUE": "Max. hodnota", "TARGET_CPA": "tCPA",
                  "MAXIMIZE_CONVERSIONS": "Max. konverzie", "TARGET_SPEND": "Max. kliknutia", "MANUAL_CPC": "Ručná CPC",
                  "TARGET_IMPRESSION_SHARE": "Cieľový podiel zobrazení", "ENHANCED_CPC": "Vylepšená CPC"}
MARK = {"pass": "✅", "warn": "⚠️", "fail": "❌", "unknown": "❓ neznáme", "na": "— nehodnotené", "info": "ℹ️"}
RANK = {"na": 0, "pass": 1, "unknown": 2, "warn": 3, "fail": 4}
VERDICT_NAMES = {"costly": "drahý", "strong": "silný", "exclude": "na vylúčenie", "thin": "tenký", "inline": "v norme"}


def worst(*results: str) -> str:
    return max(results, key=lambda r: RANK[r]) if results else "na"


def segment_test(cost: float, conv: float, camp_cost: float, camp_conv: float) -> dict:
    """Segment oproti vlastnej kampani. Vracia verdict, očakávané konverzie a šancu (ak sa počíta)."""
    expected = cost * camp_conv / camp_cost if camp_cost else 0.0
    k = round(conv)
    low = poisson_cdf(k, expected)
    high = 1.0 - poisson_cdf(k - 1, expected)
    if k == 0 and expected >= MIN_EXPECTED_EXCLUDE:
        return {"verdict": "exclude", "expected": expected, "chance": low}
    if low <= P_LIMIT and expected >= MIN_EXPECTED_COSTLY:
        return {"verdict": "costly", "expected": expected, "chance": low}
    if high <= P_LIMIT and k >= MIN_CONV_STRONG:
        return {"verdict": "strong", "expected": expected, "chance": high}
    if expected < MIN_EXPECTED_EXCLUDE and k < MIN_CONV_STRONG:
        return {"verdict": "thin", "expected": expected, "chance": None}
    return {"verdict": "inline", "expected": expected, "chance": None}


def chance_text(p: float | None) -> str:
    if p is None:
        return "—"
    return "pod 0,1 %" if p < 0.001 else f"{sk_num(p * 100, 1)} %"


def by_chance(tested: int) -> float:
    """Koľko segmentov prejde hranicou 5 % náhodou (jedna strana z dvoch, približne 1 z 20)."""
    return tested * P_LIMIT


def can_serve(u: dict) -> bool | None:
    """None = Google veľkosť nevracia (podobné a lookalike)."""
    if u["type"] in NO_SIZE_TYPES:
        return None
    return u["size_search"] >= MIN_LIST_SIZE or u["size_display"] >= MIN_LIST_SIZE


def is_collecting(u: dict) -> bool:
    return u["membership"] != "CLOSED" and u["status"] != "DISABLED"


def is_all_visitors(name: str) -> bool:
    n = name.lower()
    return any(s in n for s in ("all visitors", "all users", "všetci návštevníci", "všetci používatelia",
                                "allvisitors", "general visitors"))


def is_system_list(name: str) -> bool:
    n = name.lower()
    return any(s in n for s in SYSTEM_LIST_PATTERNS)


def list_readiness(remarketing: list[dict]) -> list[str]:
    """Pripravenosť zoznamov pred remarketingom, Demand Gen či PMax (⚠️, nie ❌).

    1. Len systémové zoznamy a zoznamy všetkých návštevníkov: chýbajú kľúčové stránky (služby, kategórie)
       a tí, čo nakúpili alebo poslali dopyt (na vylúčenie).
    2. Žiadny použiteľný (otvorený, 100+) zoznam s členstvom aspoň MIN_LONG_LIFE dní.
    Zoznamy sa plnia až odo dňa vzniku, preto ich treba založiť pred kampaňou, nie s ňou.
    """
    # audit to nehlásil, lebo sa plnili a mali 100+.
    notes = []
    if remarketing and all(is_system_list(u["name"]) or is_all_visitors(u["name"]) for u in remarketing):
        notes.append("Účet má len systémové zoznamy a zoznamy všetkých návštevníkov: chýbajú návštevníci kľúčových "
                     "stránok (služby, kategórie) a tí, čo nakúpili alebo poslali dopyt (na vylúčenie).")
    usable = [u for u in remarketing if u.get("serve") and u.get("collecting")]
    if usable and max(u["life"] for u in usable) < MIN_LONG_LIFE:
        longest = max(u["life"] for u in usable)
        notes.append(f"Najdlhší použiteľný zoznam návštevníkov má {longest} d. Pri dlhšom rozhodovaní (B2B, drahší "
                     f"tovar) založ zoznamy na 90–180 d.")
    return notes


DATE_PATTERNS = (
    (re.compile(r"(\d{1,2})\.\s?(\d{1,2})\.\s?(20\d{2})"), lambda m: date(int(m[3]), int(m[2]), int(m[1]))),
    (re.compile(r"(20\d{2})-(\d{2})-(\d{2})"), lambda m: date(int(m[1]), int(m[2]), int(m[3]))),
    (re.compile(r"\b(\d{1,2})/(20\d{2})\b"), lambda m: date(int(m[2]), int(m[1]), 1)),
    (re.compile(r"(20\d{2})"), lambda m: date(int(m[1]), 7, 1)),      # len rok: polovica roka, odhad
)


def date_from_name(name: str) -> tuple[date | None, bool]:
    """Dátum nahratia z názvu zoznamu. Vracia (dátum, presný?). Len rok = 1. 7. a nepresné."""
    for i, (rx, build) in enumerate(DATE_PATTERNS):
        m = rx.search(name)
        if m:
            try:
                return build(m), i < 3
            except ValueError:
                continue
    return None, False


DEMO_NAMES = {"MALE": "muži", "FEMALE": "ženy", "PARENT": "rodič", "NOT_A_PARENT": "nie rodič",
              "UNDETERMINED": "neurčené", "UNKNOWN": "neurčené", "AGE_RANGE_UNDETERMINED": "neurčené",
              "INCOME_RANGE_UNDETERMINED": "neurčené", **INCOME_NAMES}


def demo_label(dim: str, value: str) -> str:
    if value in DEMO_NAMES:
        return DEMO_NAMES[value]
    return value.replace("AGE_RANGE_", "").replace("_UP", "+").replace("_", "–")


def bid_suggestion(verdict: str, strategy: str, expected: float, conv: float, channel: str = "SEARCH") -> str | None:
    """Úprava ponuky len pri Ručnej CPC a Max. kliknutiach, len pre drahý alebo silný segment, najviac ±30 %.
    Shopping a PMax ju neprijmú."""
    if (verdict not in ("costly", "strong") or strategy not in BID_ADJUST_STRATEGIES or not expected
            or channel in NO_DEMO_BID_CHANNELS):
        return None
    ratio = conv / expected - 1.0
    adj = max(-BID_ADJUST_MAX, min(BID_ADJUST_MAX, ratio))
    return f"{adj * 100:+.0f} %".replace("-", "−")


def rest_comparison(rows: list[dict], excluded_groups: set[int], value: str) -> dict:
    """Ten istý segment vo zvyšku účtu (mimo skupín s vylúčením): náklady, konverzie, cena."""
    cost = sum(r["cost"] for r in rows if r["value"] == value and r["ad_group_id"] not in excluded_groups)
    conv = sum(r["conv"] for r in rows if r["value"] == value and r["ad_group_id"] not in excluded_groups)
    return {"cost": cost, "conv": conv, "cpa": cost / conv if conv else None}


def run(ga, customer_id: str, query: str) -> list:
    return list(ga.search(customer_id=customer_id, query=query))


def policy_blocks(policy: str, dim: str) -> bool:
    """Smie sa rozmer demografie použiť na vylúčenie alebo úpravu ponuky? Pri bývaní, zamestnaní a úveroch
    (--policy housing) nie vek, pohlavie ani rodičia; príjem áno (rovnaké pravidlo ako výpis detailu)."""
    return policy == "housing" and dim != "príjem"


def main() -> int:
    parser = argparse.ArgumentParser(description="Publiká, remarketingové zoznamy, Customer Match a demografia")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--client")
    target.add_argument("--customer-id")
    parser.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--goal-cpa", type=float)
    parser.add_argument("--policy", choices=["normal", "sensitive", "housing"], default="normal")
    parser.add_argument("--json")
    args = parser.parse_args()

    if args.client:
        accounts = [a for a in load_accounts() if a["client"] == args.client]
        if not accounts:
            print(f"Klient '{args.client}' nie je v konfigurácii.")
            return 1
        account = accounts[0]
    else:
        account = {"client": None, "customer_id": args.customer_id, "login_customer_id": args.login_customer_id}
    customer_id, prefix = account["customer_id"], account.get("campaign_prefix")
    ga = build_client(account.get("login_customer_id") or os.environ["GOOGLE_ADS_CUSTOMER_ID"]).get_service("GoogleAdsService")
    today = date.today()
    end = today - timedelta(days=1)
    start = end - timedelta(days=args.days - 1)
    window = f"segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'"
    failed: dict[str, str] = {}

    def q(section: str, query: str) -> list:
        try:
            return run(ga, customer_id, query)
        except Exception as e:  # noqa: BLE001 — sekcia sa označí ako neznáma, beh pokračuje
            failed.setdefault(section, str(e).splitlines()[0][:200])
            return []

    def mine(name: str) -> bool:
        return not prefix or name.startswith(prefix)

    cust = run(ga, customer_id, "SELECT customer.currency_code, customer.descriptive_name FROM customer")[0].customer
    cur = cust.currency_code

    # ---------- základ ----------
    campaigns: dict[int, dict] = {}
    for r in run(ga, customer_id, f"""
            SELECT campaign.id, campaign.name, campaign.status, campaign.advertising_channel_type,
                   campaign.bidding_strategy_type, metrics.cost_micros, metrics.conversions, metrics.conversions_value
            FROM campaign WHERE {window} AND metrics.impressions > 0 AND campaign.experiment_type = 'BASE'"""):
        c = r.campaign
        if not mine(c.name):
            continue
        e = campaigns.setdefault(c.id, {"id": c.id, "name": c.name, "status": c.status.name,
                                        "channel": c.advertising_channel_type.name,
                                        "strategy": c.bidding_strategy_type.name, "cost": 0.0, "conv": 0.0, "value": 0.0})
        e["cost"] += r.metrics.cost_micros / 1e6
        e["conv"] += r.metrics.conversions
        e["value"] += r.metrics.conversions_value
    acc_cost = sum(c["cost"] for c in campaigns.values())
    acc_conv = sum(c["conv"] for c in campaigns.values())
    acc_cpa = acc_cost / acc_conv if acc_conv else None
    ref_cpa, ref_source = (args.goal_cpa, "brief (--goal-cpa)") if args.goal_cpa else (acc_cpa, "cena účtu za okno")
    is_shop = account.get("metric") == "value"
    for c in campaigns.values():
        c["goal"] = campaign_goal(c["strategy"], account.get("metric"))
    awareness = sorted(c["name"] for c in campaigns.values() if c["goal"] == "awareness" and c["conv"] >= MIN_CAMPAIGN_CONV)
    enabled = {cid for cid, c in campaigns.items() if c["status"] == "ENABLED"}

    print(f"# Publiká a demografia — {account.get('name') or cust.descriptive_name}\n")
    print(f"Okno {start.isoformat()} až {end.isoformat()} ({args.days} dní) · mena {cur} · beh {today.isoformat()}. "
          f"Skript v účte nič nemení. Zoznamy, vylúčenia a nastavenia sú dnešný stav.\n")
    if not acc_cost:
        print("Účet za okno nemíňal, nie je čo hodnotiť.")
        return 0
    print(f"Náklady {sk_num(acc_cost)} {cur}, konverzie {sk_num(acc_conv, 1)}, cena za konverziu "
          f"{sk_num(acc_cpa, 2) if acc_cpa else '—'}; meradlo pre vylúčené skupiny: "
          f"{sk_num(ref_cpa, 2) if ref_cpa else '—'} ({ref_source}).")
    policy_text = {"normal": "bez obmedzení (zoznamy aj demografia povolené)",
                   "sensitive": "citlivá kategória: remarketing, Customer Match a vlastné podobné publiká NIE sú "
                                "povolené; segmenty Googlu, vlastné segmenty a demografia áno",
                   "housing": "bývanie, zamestnanie alebo úvery v USA/Kanade: zoznamy áno, vek, pohlavie, rodičia "
                              "(a PSČ, rodinný stav) NIE"}[args.policy]
    print(f"Policy brána: **{policy_text}** (prepínač --policy podľa briefu; API to nevie overiť).\n")

    # ---------- 1. publiká: nastavenie skupín a kritériá ----------
    restriction: dict[int, bool] = {}          # ad_group.id → bid_only pre AUDIENCE
    group_campaign: dict[int, int] = {}
    for r in q("1", """
            SELECT campaign.id, campaign.name, campaign.status, campaign.advertising_channel_type, ad_group.id,
                   ad_group.status, ad_group.targeting_setting.target_restrictions
            FROM ad_group WHERE ad_group.status = 'ENABLED' AND campaign.status = 'ENABLED'"""):
        if not mine(r.campaign.name):
            continue
        group_campaign[r.ad_group.id] = r.campaign.id
        for t in r.ad_group.targeting_setting.target_restrictions:
            if t.targeting_dimension.name == "AUDIENCE":
                restriction[r.ad_group.id] = t.bid_only

    def observation(ad_group_id: int, channel: str) -> bool:
        return restriction.get(ad_group_id, channel in OBSERVATION_DEFAULT)

    criteria: list[dict] = []
    for r in q("1", f"""
            SELECT campaign.id, campaign.name, campaign.status, campaign.advertising_channel_type,
                   campaign.bidding_strategy_type, ad_group.id, ad_group.status, ad_group_criterion.type,
                   ad_group_criterion.status, ad_group_criterion.negative, ad_group_criterion.display_name,
                   ad_group_criterion.user_list.user_list, ad_group_criterion.bid_modifier
            FROM ad_group_criterion WHERE campaign.status = 'ENABLED' AND ad_group.status = 'ENABLED'
              AND ad_group_criterion.status = 'ENABLED' AND ad_group_criterion.type IN {AUDIENCE_TYPES}"""):
        if not mine(r.campaign.name):
            continue
        k = r.ad_group_criterion
        criteria.append({"campaign_id": r.campaign.id, "campaign": r.campaign.name,
                         "channel": r.campaign.advertising_channel_type.name,
                         "strategy": r.campaign.bidding_strategy_type.name, "ad_group_id": r.ad_group.id,
                         "level": "skupina", "type": k.type_.name, "negative": k.negative, "name": k.display_name,
                         "user_list": k.user_list.user_list, "bid_modifier": k.bid_modifier})
    for r in q("1", f"""
            SELECT campaign.id, campaign.name, campaign.status, campaign.advertising_channel_type,
                   campaign.bidding_strategy_type, campaign_criterion.type, campaign_criterion.status,
                   campaign_criterion.negative, campaign_criterion.display_name,
                   campaign_criterion.user_list.user_list, campaign_criterion.bid_modifier
            FROM campaign_criterion WHERE campaign.status = 'ENABLED' AND campaign_criterion.status = 'ENABLED'
              AND campaign_criterion.type IN {AUDIENCE_TYPES}"""):
        if not mine(r.campaign.name):
            continue
        k = r.campaign_criterion
        criteria.append({"campaign_id": r.campaign.id, "campaign": r.campaign.name,
                         "channel": r.campaign.advertising_channel_type.name,
                         "strategy": r.campaign.bidding_strategy_type.name, "ad_group_id": None,
                         "level": "kampaň", "type": k.type_.name, "negative": k.negative, "name": k.display_name,
                         "user_list": k.user_list.user_list, "bid_modifier": k.bid_modifier})

    # signály PMax a Demand Gen (skupiny podkladov) cez publikum
    signal_audiences: dict[str, set[str]] = defaultdict(set)
    for r in q("2", """
            SELECT campaign.name, campaign.status, asset_group.status, asset_group_signal.audience.audience
            FROM asset_group_signal WHERE campaign.status = 'ENABLED' AND asset_group.status = 'ENABLED'"""):
        if mine(r.campaign.name) and r.asset_group_signal.audience.audience:
            signal_audiences[r.asset_group_signal.audience.audience].add(r.campaign.name)
    signal_lists: dict[str, set[str]] = defaultdict(set)
    if signal_audiences:
        for r in q("2", "SELECT audience.resource_name, audience.dimensions FROM audience"):
            for d in r.audience.dimensions:
                for seg in d.audience_segments.segments:
                    ul = seg.user_list.user_list
                    if ul and r.audience.resource_name in signal_audiences:
                        signal_lists[ul] |= signal_audiences[r.audience.resource_name]

    # výkon segmentov
    perf: dict[tuple, dict] = {}
    for view, kind in (("ad_group_audience_view", "ad_group_criterion"), ("campaign_audience_view", "campaign_criterion")):
        grp = "ad_group.id, " if kind == "ad_group_criterion" else ""
        for r in q("1", f"""
                SELECT campaign.id, {grp}{kind}.type, {kind}.display_name, {kind}.user_list.user_list,
                       metrics.cost_micros, metrics.conversions
                FROM {view} WHERE {window}"""):
            if r.campaign.id not in campaigns:
                continue
            k = getattr(r, kind)
            ag = r.ad_group.id if kind == "ad_group_criterion" else None
            key = (r.campaign.id, k.display_name or k.user_list.user_list)
            p = perf.setdefault(key, {"campaign_id": r.campaign.id, "name": k.display_name or k.user_list.user_list,
                                      "type": k.type_.name, "user_list": k.user_list.user_list, "cost": 0.0,
                                      "conv": 0.0, "targeting": False})
            p["cost"] += r.metrics.cost_micros / 1e6
            p["conv"] += r.metrics.conversions
            if ag and not observation(ag, campaigns[r.campaign.id]["channel"]):
                p["targeting"] = True
            if not ag and campaigns[r.campaign.id]["channel"] not in OBSERVATION_DEFAULT:
                p["targeting"] = True

    tested_aud = 0
    aud_findings = []
    for p in perf.values():
        c = campaigns[p["campaign_id"]]
        if p["campaign_id"] not in enabled or c["conv"] < MIN_CAMPAIGN_CONV or not p["cost"] or c["goal"] != "conv":
            continue
        tested_aud += 1
        t = segment_test(p["cost"], p["conv"], c["cost"], c["conv"])
        p.update(t)
        if t["verdict"] == "exclude" and p["targeting"]:
            p["verdict"] = "costly"     # zoznamom sa cieli: hodnotí sa ako kampaň, nie vylúčenie
            p["note"] = "skupina týmto publikom cieli, nevylučovať"
        if p["verdict"] in ("costly", "strong", "exclude"):
            aud_findings.append(p)

    search = [c for c in campaigns.values() if c["channel"] == "SEARCH" and c["id"] in enabled]
    targeting_search = sorted({(campaigns[group_campaign[g]]["name"], g) for g, bid_only in restriction.items()
                               if not bid_only and g in group_campaign and group_campaign[g] in campaigns
                               and campaigns[group_campaign[g]]["channel"] == "SEARCH"
                               and any(x["ad_group_id"] == g and not x["negative"] for x in criteria)})
    no_segments = [c for c in search if not any(x["campaign_id"] == c["id"] and not x["negative"] for x in criteria)]
    no_lists = [c for c in search if is_shop and not any(
        x["campaign_id"] == c["id"] and not x["negative"] and x["type"] == "USER_LIST" for x in criteria)]
    ignored_aud_bids = [x for x in criteria if x["bid_modifier"] not in (0, 1) and not x["negative"]
                        and x["strategy"] not in BID_ADJUST_STRATEGIES]
    if "1" in failed:
        s1 = "unknown"
    elif not search:
        s1 = "na"
    elif targeting_search:
        s1 = "fail"
    else:
        s1 = "warn" if no_segments or no_lists or ignored_aud_bids else "pass"

    # ---------- 2. a 3. zoznamy ----------
    lists: dict[str, dict] = {}
    for r in q("2", """
            SELECT user_list.resource_name, user_list.id, user_list.name, user_list.type, user_list.membership_status,
                   user_list.account_user_list_status, user_list.size_for_search, user_list.size_for_display,
                   user_list.size_range_for_search, user_list.eligible_for_search, user_list.eligible_for_display,
                   user_list.match_rate_percentage, user_list.membership_life_span, user_list.closing_reason
            FROM user_list"""):
        u = r.user_list
        lists[u.resource_name] = {"rn": u.resource_name, "id": u.id, "name": u.name, "type": u.type_.name,
                                  "membership": u.membership_status.name, "status": u.account_user_list_status.name,
                                  "size_search": u.size_for_search, "size_display": u.size_for_display,
                                  "match_rate": u.match_rate_percentage, "life": u.membership_life_span,
                                  "closing": u.closing_reason.name}
    usage: dict[str, list[dict]] = defaultdict(list)
    for x in criteria:
        if x["user_list"]:
            usage[x["user_list"]].append(x)
    not_found = sorted({x["name"] or x["user_list"] for x in criteria if x["user_list"] and x["user_list"] not in lists})
    for rn, u in lists.items():
        u["uses"] = usage.get(rn, [])
        u["signals"] = sorted(signal_lists.get(rn, set()))
        u["positive"] = [x for x in u["uses"] if not x["negative"]]
        u["serve"] = can_serve(u)
        u["collecting"] = is_collecting(u)
    remarketing = [u for u in lists.values() if u["type"] not in ("CRM_BASED", "SIMILAR")]
    similar = [u for u in lists.values() if u["type"] == "SIMILAR"]
    rm_fail = [u for u in remarketing if u["positive"] and u["serve"] is False]
    rm_signal_empty = [u for u in remarketing if u["signals"] and not u["positive"] and u["serve"] is False]
    rm_empty_open = [u for u in remarketing if u["collecting"] and u["serve"] is False
                     and (u["uses"] or u["signals"])]
    allv_closed = [u for u in remarketing if is_all_visitors(u["name"]) and not u["collecting"]]
    none_serves = remarketing and not any(u["serve"] and u["collecting"] for u in remarketing)
    readiness = list_readiness(remarketing)
    if "2" in failed:
        s2 = "unknown"
    elif args.policy == "sensitive":
        s2 = "fail" if any(u["positive"] for u in remarketing) else "na"
    elif not remarketing:
        s2 = "warn"
    elif rm_fail:
        s2 = "fail"
    else:
        s2 = "warn" if none_serves or allv_closed or rm_signal_empty or not_found or readiness else "pass"

    crm = [u for u in lists.values() if u["type"] == "CRM_BASED"]
    for u in crm:
        u["date"], u["exact"] = date_from_name(u["name"])
        u["age_days"] = (today - u["date"]).days if u["date"] else None
        u["flags"] = []
        if u["match_rate"] and u["match_rate"] < MATCH_RATE_WARN:
            u["flags"].append(f"miera zhody {u['match_rate']} %")
        if u["age_days"] is not None and u["age_days"] > CM_STALE_DAYS:
            u["flags"].append(f"nahratý pred {u['age_days']} dňami" + ("" if u["exact"] else " (odhad z roku v názve)"))
        if u["life"] != LIFE_FOREVER and u["date"]:
            expiry = u["date"] + timedelta(days=u["life"])
            u["expiry"] = expiry.isoformat()
        if u["serve"] is False and (u["uses"] or u["signals"]):
            u["flags"].append("pod 100 zhodami, nebeží")
        if not u["uses"] and not u["signals"]:
            u["flags"].append("nepoužitý")
    if "2" in failed:
        s3 = "unknown"
    elif args.policy == "sensitive" or not crm:
        s3 = "fail" if args.policy == "sensitive" and any(u["positive"] for u in crm) else "na"
    elif any(u["positive"] and u["serve"] is False for u in crm):
        s3 = "fail"
    else:
        s3 = "warn" if any(f for u in crm if u["uses"] or u["signals"] for f in u["flags"]) else "pass"

    # ---------- 4. demografia ----------
    demo_rows: dict[str, list[dict]] = {}
    for dim, (view, field, _) in DIMENSIONS.items():
        rows = []
        for r in q("4", f"""
                SELECT campaign.id, ad_group.id, ad_group_criterion.{field}.type, ad_group_criterion.bid_modifier,
                       metrics.cost_micros, metrics.conversions
                FROM {view} WHERE {window} AND metrics.impressions > 0"""):
            if r.campaign.id not in campaigns:
                continue
            rows.append({"campaign_id": r.campaign.id, "ad_group_id": r.ad_group.id,
                         "value": getattr(r.ad_group_criterion, field).type_.name,
                         "bid_modifier": r.ad_group_criterion.bid_modifier,
                         "cost": r.metrics.cost_micros / 1e6, "conv": r.metrics.conversions})
        demo_rows[dim] = rows
    demo_excl: list[dict] = []
    for r in q("4", """
            SELECT campaign.id, campaign.name, campaign.status, campaign.advertising_channel_type, ad_group.id,
                   ad_group.status, ad_group_criterion.type, ad_group_criterion.status, ad_group_criterion.negative,
                   ad_group_criterion.bid_modifier, ad_group_criterion.age_range.type, ad_group_criterion.gender.type,
                   ad_group_criterion.income_range.type, ad_group_criterion.parental_status.type
            FROM ad_group_criterion WHERE ad_group_criterion.type IN ('AGE_RANGE', 'GENDER', 'INCOME_RANGE', 'PARENTAL_STATUS')
              AND campaign.status = 'ENABLED' AND ad_group.status = 'ENABLED' AND ad_group_criterion.status = 'ENABLED'"""):
        if not mine(r.campaign.name):
            continue
        k = r.ad_group_criterion
        dim = {"AGE_RANGE": "vek", "GENDER": "pohlavie", "INCOME_RANGE": "príjem", "PARENTAL_STATUS": "rodičia"}[k.type_.name]
        value = {"vek": k.age_range.type_, "pohlavie": k.gender.type_, "príjem": k.income_range.type_,
                 "rodičia": k.parental_status.type_}[dim].name
        if k.negative:
            demo_excl.append({"campaign_id": r.campaign.id, "campaign": r.campaign.name,
                              "channel": r.campaign.advertising_channel_type.name, "ad_group_id": r.ad_group.id,
                              "dim": dim, "value": value})

    demo_findings, tested_demo, ignored_demo_bids = [], 0, []
    coverage, unknown_share = {}, {}
    for dim, rows in demo_rows.items():
        unknown = DIMENSIONS[dim][2]
        agg: dict[tuple, dict] = defaultdict(lambda: {"cost": 0.0, "conv": 0.0, "bid_modifier": None})
        for r in rows:
            a = agg[(r["campaign_id"], r["value"])]
            a["cost"] += r["cost"]
            a["conv"] += r["conv"]
            if r["bid_modifier"] not in (0, 1):
                a["bid_modifier"] = r["bid_modifier"]
        covered = {r["campaign_id"] for r in rows}
        coverage[dim] = (sum(r["cost"] for r in rows), sum(campaigns[c]["cost"] for c in covered))
        total = coverage[dim][0]
        unknown_share[dim] = sum(r["cost"] for r in rows if r["value"] in unknown) / total if total else 0.0
        for (cid, value), a in agg.items():
            c = campaigns[cid]
            if a["bid_modifier"] and c["strategy"] not in BID_ADJUST_STRATEGIES:
                ignored_demo_bids.append({"campaign": c["name"], "dim": dim, "value": value, "bid_modifier": a["bid_modifier"]})
            if (cid not in enabled or c["conv"] < MIN_CAMPAIGN_CONV or value in unknown or not a["cost"]
                    or c["goal"] != "conv"):
                continue
            tested_demo += 1
            t = segment_test(a["cost"], a["conv"], c["cost"], c["conv"])
            if t["verdict"] in ("costly", "strong", "exclude"):
                blocked = policy_blocks(args.policy, dim)
                demo_findings.append({"campaign_id": cid, "campaign": c["name"], "strategy": c["strategy"],
                                      "dim": dim, "value": value, **a, **t,
                                      "channel": c["channel"], "policy_blocked": blocked,
                                      "bid": None if blocked else
                                      bid_suggestion(t["verdict"], c["strategy"], t["expected"], a["conv"], c["channel"])})
    # vylúčené skupiny oproti zvyšku účtu
    excl_groups: dict[tuple, dict] = {}
    for e in demo_excl:
        g = excl_groups.setdefault((e["dim"], e["value"]), {"dim": e["dim"], "value": e["value"], "groups": set(),
                                                             "campaigns": set(), "search_unknown": False})
        g["groups"].add(e["ad_group_id"])
        g["campaigns"].add(e["campaign"])
        if e["value"] in DIMENSIONS[e["dim"]][2] and e["channel"] == "SEARCH":
            g["search_unknown"] = True
    for g in excl_groups.values():
        g["rest"] = rest_comparison(demo_rows[g["dim"]], g["groups"], g["value"])
        rest = g["rest"]
        g["costs_leads"] = bool(ref_cpa and rest["cpa"] and rest["cpa"] <= ref_cpa and rest["conv"] >= 3)
        g["carrying_cost"] = sum(r["cost"] for r in demo_rows["vek"] if r["ad_group_id"] in g["groups"])
    # Policy brána pred akciami (audit 5. 11. 2026, nález 9): segment, ktorý sa nesmie použiť, nie je kandidát na vylúčenie.
    exclude_cost = sum(f["cost"] for f in demo_findings if f["verdict"] == "exclude" and not f["policy_blocked"])
    if "4" in failed:
        s4 = "unknown"
    elif not any(demo_rows.values()):
        s4 = "na"
    elif acc_cost and exclude_cost / acc_cost > DEMO_FAIL_SHARE:
        s4 = "fail"
    elif (any(f["verdict"] == "exclude" and not f["policy_blocked"] for f in demo_findings) or ignored_demo_bids
          or any(g["costs_leads"] or g["search_unknown"] for g in excl_groups.values())):
        s4 = "warn"
    else:
        s4 = "pass"

    # ---------- 5. cieľový vek (30 dní, od prvého dňa kampane) ----------
    age_allowed = not policy_blocks(args.policy, "vek")
    try:
        ages = target_age.check(ga, customer_id, account.get("target_age") or [], prefix)
        s5 = target_age.result(ages, age_allowed)
    except Exception as e:  # noqa: BLE001
        failed.setdefault("5", str(e).splitlines()[0][:200])
        ages, s5 = {"rules": False, "campaigns": [], "expansion": []}, "unknown"

    # ---------- výpis ----------
    def money(x: float) -> str:
        return f"{sk_num(x)} {cur}"

    print("## Skórekarta\n")
    print("| Sekcia | Výsledok | Kľúčové číslo |")
    print("|---|---|---|")
    print(f"| 1 Publiká v Searchi | {MARK[s1]} | kampane {len(search)}, bez segmentov {len(no_segments)}"
          + (f", e-shop bez remarketingu {len(no_lists)}" if is_shop else "") + f", v cielení {len(targeting_search)} |")
    print(f"| 2 Remarketingové zoznamy | {MARK[s2]} | zoznamy {len(remarketing)}, pripojené a nebežia "
          f"{len(rm_fail)}, prázdne v signáloch {len(rm_signal_empty)} |")
    print(f"| 3 Customer Match | {MARK[s3]} | zoznamy {len(crm)}, s nálezom "
          f"{sum(1 for u in crm if (u['uses'] or u['signals']) and u['flags'])}, nepoužité {sum(1 for u in crm if not u['uses'] and not u['signals'])} |")
    print(f"| 4 Demografia | {MARK[s4]} | testované {tested_demo} (náhodou ~{sk_num(by_chance(tested_demo), 1)}), "
          f"nálezy {len(demo_findings)}, vylúčené skupiny {len(excl_groups)} |")
    print(f"| 5 Cieľový vek | {MARK[s5]} | kampane s cieľovkou {len(ages['campaigns'])}, nad prahom "
          f"{sum(1 for c in ages['campaigns'] if c['flag'])}, optimalizované cielenie rozširuje vek {len(ages['expansion'])} |")
    for sec, err in failed.items():
        print(f"\n❓ Sekcia {sec}: dotaz zlyhal ({cell(err)}).")

    actions = []
    for f in demo_findings:
        if f["policy_blocked"]:
            continue   # detail ukáže „nepoužiť (policy)“, do akcií nejde
        if f["verdict"] == "exclude":
            actions.append((f["cost"], f"{f['campaign']}: {f['dim']} {demo_label(f['dim'], f['value'])} bez konverzie "
                                       f"pri {sk_num(f['expected'], 1)} očakávaných, kandidát na vylúčenie", "zápis po schválení"))
        elif f["bid"]:
            actions.append((f["cost"], f"{f['campaign']}: {f['dim']} {demo_label(f['dim'], f['value'])} "
                                       f"{VERDICT_NAMES[f['verdict']]}, úprava ponuky {f['bid']}", "zápis po schválení"))
    for c in ages["campaigns"] if age_allowed else []:
        if c["flag"]:
            actions.append((c["outside"]["cost"], f"{c['name']}: {c['share'] * 100:.0f} % nákladov mimo cieľového veku "
                                                  f"(sekcia 5)", "zápis po schválení"))
    for e in ages["expansion"] if age_allowed else []:
        actions.append((0.0, f"{e['campaign']} / {e['ad_group']}: optimalizované cielenie rozširuje vek (sekcia 5)",
                        "zápis po schválení"))
    for g in excl_groups.values():
        if g["costs_leads"]:
            actions.append((g["carrying_cost"], f"Vylúčené {g['dim']} {demo_label(g['dim'], g['value'])} "
                                                f"({', '.join(sorted(g['campaigns']))}): vo zvyšku účtu cena "
                                                f"{sk_num(g['rest']['cpa'], 2)} oproti meradlu {sk_num(ref_cpa, 2)}, preveriť",
                            "rozhodnutie používateľa"))
        if g["search_unknown"]:
            actions.append((g["carrying_cost"], f"Vylúčené neurčené ({g['dim']}) v Searchi: odrezáva ľudí, ktorých "
                                                f"Google nevie zaradiť", "v rozhraní"))
    for u in rm_fail + [u for u in crm if u["positive"] and u["serve"] is False]:
        actions.append((0.0, f"Zoznam „{u['name']}“ je pripojený a nebeží ({u['size_search']} / {u['size_display']} "
                             f"používateľov), skontrolovať {SOURCE_HINT.get(u['type'], 'zdroj')}", "overiť zdroj"))
    for c in no_lists:
        actions.append((0.0, f"{c['name']}: remarketingový zoznam do pozorovania (e-shop, Search skill)", "zápis po schválení"))
    for u in crm:
        if any(f.startswith("nahratý") for f in u["flags"]) and (u["uses"] or u["signals"]):
            actions.append((0.0, f"Customer Match „{u['name']}“ nahrať znova ({u['age_days']} dní)", "klient / používateľ"))
    print("\n## Akcie (podľa nákladov za okno)\n")
    if actions:
        for i, (amount, what, who) in enumerate(sorted(actions, key=lambda a: -a[0])[:8], 1):
            print(f"{i}. {cell(what)} — {money(amount)} · {who}")
    else:
        print("Bez akcie.")

    print("\n## 1. Publiká v Searchi\n")
    if not search:
        print("— Nehodnotené: žiadna zapnutá vyhľadávacia kampaň s návštevnosťou.")
    else:
        print("| Kampaň | Stratégia | Segmenty (pozitívne) | Z toho zoznamy | Režim | Úpravy ponúk |")
        print("|---|---|---:|---:|---|---|")
        for c in sorted(search, key=lambda c: -c["cost"]):
            pos = [x for x in criteria if x["campaign_id"] == c["id"] and not x["negative"]]
            lists_n = sum(1 for x in pos if x["type"] == "USER_LIST")
            groups = [g for g, cid in group_campaign.items() if cid == c["id"]]
            modes = {("pozorovanie" if observation(g, "SEARCH") else "cielenie") for g in groups} or {"—"}
            bids = sum(1 for x in pos if x["bid_modifier"] not in (0, 1))
            print(f"| {cell(c['name'])} | {STRATEGY_NAMES.get(c['strategy'], c['strategy'])} | {len(pos)} | {lists_n} | {', '.join(sorted(modes))} | "
                  f"{bids or '—'}{' ⚠️ ignorované' if bids and c['strategy'] not in BID_ADJUST_STRATEGIES else ''} |")
        for name, g in targeting_search:
            print(f"\n❌ {cell(name)}: skupina {g} má publiká v režime cielenia, reklamy vidia len ľudia v segmentoch. "
                  f"V poriadku len pri zámernej kampani len pre návštevníkov webu (RLSA).")
        if no_segments:
            print(f"\n⚠️ Bez jediného segmentu: {', '.join(cell(c['name']) for c in no_segments)}. Bez segmentov v pozorovaní "
                  f"nie sú dáta o publikách a Smart Bidding má menej signálov z vlastných dát.")
        if no_lists:
            print(f"\n⚠️ E-shop bez remarketingového zoznamu v pozorovaní: {', '.join(cell(c['name']) for c in no_lists)} "
                  f"(Search skill: návštevníci, košík a produkty vždy ako pozorovanie).")
        for x in ignored_aud_bids:
            print(f"\n⚠️ {cell(x['campaign'])}: úprava ponuky {sk_num(x['bid_modifier'], 2)} pre „{cell(x['name'])}“ pri "
                  f"{STRATEGY_NAMES.get(x['strategy'], x['strategy'])}, Google ju ignoruje.")
    print(f"\n**Test segmentov publík** (všetky kanály okrem PMax, kampane s {MIN_CAMPAIGN_CONV}+ konverziami): "
          f"testované {tested_aud}, náhodou by hranicu prekročilo ~{sk_num(by_chance(tested_aud), 1)}. "
          f"Drahé a silné sú na sledovanie, nie dôkaz."
          + (f" Kampane na dosah sa netestujú (konverzie nie sú ich meradlo): {', '.join(cell(n) for n in awareness)}."
             if awareness else "") + "\n")
    if aud_findings:
        print("| Kampaň | Segment | Typ | Náklady | Konverzie | Očakávané | Šanca | Verdikt |")
        print("|---|---|---|---:|---:|---:|---:|---|")
        for p in sorted(aud_findings, key=lambda p: -p["cost"]):
            print(f"| {cell(campaigns[p['campaign_id']]['name'])} | {cell(str(p['name'])[:50])} | {p['type']} "
                  f"| {sk_num(p['cost'])} | {sk_num(p['conv'], 1)} | {sk_num(p['expected'], 1)} | {chance_text(p['chance'])} "
                  f"| {VERDICT_NAMES[p['verdict']]}{' (' + p['note'] + ')' if p.get('note') else ''} |")
    else:
        print("Žiadny segment mimo normy.")

    print("\n## 2. Remarketingové zoznamy\n")
    if args.policy == "sensitive":
        print("Policy brána remarketing nepovoľuje. Zoznam pripojený k zapnutej kampani je porušenie pravidiel; "
              "pri pozastavenej ho nezapínať.\n")
    print(f"Zoznamy bez Customer Match: {len(remarketing)}; podobné publiká (ukončené, len inventár): {len(similar)}. "
          f"Bežať môže zoznam so {MIN_LIST_SIZE}+ používateľmi v sieti.\n")
    shown = sorted([u for u in remarketing if u["uses"] or u["signals"] or is_all_visitors(u["name"])],
                   key=lambda u: (u["serve"] is not False, u["name"]))
    if shown:
        print("| Zoznam | Typ | Search | Display | Trvanie | Stav | Použitie | Nález |")
        print("|---|---|---:|---:|---:|---|---|---|")
        for u in shown:
            use = [f"{x['campaign']} ({'vylúčené' if x['negative'] else x['level']})" for x in u["uses"]][:3]
            if u["signals"]:
                use.append("signál: " + ", ".join(u["signals"])[:60])
            flag = []
            if u["serve"] is False:
                flag.append("nebeží" + ("" if not u["collecting"] else f", skontrolovať {SOURCE_HINT.get(u['type'], 'zdroj')}"))
            if not u["collecting"]:
                flag.append("zatvorený")
            if u["serve"] is None:
                flag.append("veľkosť Google nevracia")
            print(f"| {cell(u['name'][:45])} | {u['type']} | {u['size_search']} | {u['size_display']} | {u['life']} d "
                  f"| {u['membership']} | {cell('; '.join(use)) or '—'} | {cell(', '.join(flag)) or '—'} |")
    for u in rm_fail:
        print(f"\n❌ „{cell(u['name'])}“ je pripojený k zapnutej kampani a nebeží ({u['size_search']} / {u['size_display']}).")
    if rm_signal_empty:
        print(f"\n⚠️ Prázdne zoznamy v signáloch PMax/Demand Gen: {len(rm_signal_empty)} (signál nič nedodá).")
    for u in allv_closed:
        print(f"\n⚠️ Zoznam všetkých návštevníkov „{cell(u['name'])}“ je zatvorený, neplní sa.")
    if none_serves:
        print("\n⚠️ Žiadny otvorený zoznam nemôže bežať.")
    if not_found:
        print(f"\n⚠️ Pripojené, ale v účte nenájdené (odstránené alebo nezdieľané): {', '.join(cell(n) for n in not_found)}.")
    for note in readiness:
        print(f"\n⚠️ {note}")
    print("\nTrvanie členstva porovnaj s dĺžkou nákupného cyklu klienta (informácia).")

    print("\n## 3. Customer Match\n")
    if args.policy == "sensitive":
        print("— Policy brána Customer Match nepovoľuje.")
    elif not crm:
        print("— Nehodnotené: účet nemá zoznam zákazníkov. Zoznam v pozorovaní dáva Smart Biddingu silný signál; "
              "nahratie je na klientovi (osobné údaje: references/ai-data-bezpecnost-tactics.md).")
    else:
        print("| Zoznam | Search | Display | Zhoda | Nahratý | Vyprší | Použitie | Nález |")
        print("|---|---:|---:|---:|---|---|---|---|")
        for u in crm:
            use = [f"{x['campaign']} ({'vylúčené' if x['negative'] else x['level']})" for x in u["uses"]][:3]
            if u["signals"]:
                use.append("signál: " + ", ".join(u["signals"])[:60])
            when = (u["date"].isoformat() + ("" if u["exact"] else " (rok)")) if u["date"] else "neznámy, opýtaj sa"
            exp = "nikdy" if u["life"] == LIFE_FOREVER else u.get("expiry", f"{u['life']} d")
            print(f"| {cell(u['name'][:45])} | {u['size_search']} | {u['size_display']} | {u['match_rate']} % | {when} "
                  f"| {exp} | {cell('; '.join(use)) or '—'} | {cell(', '.join(u['flags'])) or '—'} |")

    print("\n## 4. Demografia\n")
    if args.policy == "housing":
        print("Policy brána: vek, pohlavie a rodičia sa nesmú použiť. Dáta sú len na informáciu, bez vylúčení a úprav.\n")
    for dim, (got, camp) in coverage.items():
        if not got and not camp:
            continue
        note = "" if not camp or abs(got - camp) / camp < 0.02 else f" (kampane v reporte {money(camp)}: report nepokrýva všetko)"
        print(f"- {dim}: náklady v reporte {money(got)}{note}, neurčené {unknown_share[dim] * 100:.0f} %"
              + (" (rozmer sa netestuje)" if unknown_share[dim] > 0.99 else ""))
    print("\n**Prehľad za účet** (len orientácia, verdikty sú z testu po kampaniach)\n")
    for dim, rows in demo_rows.items():
        if not rows:
            continue
        agg: dict[str, list] = defaultdict(lambda: [0.0, 0.0])
        for r in rows:
            agg[r["value"]][0] += r["cost"]
            agg[r["value"]][1] += r["conv"]
        total = sum(v[0] for v in agg.values()) or 1
        agg = {k: v for k, v in agg.items() if v[0] > 0}
        if unknown_share[dim] > 0.99:
            print(f"- {dim}: celé neurčené, Google tento rozmer pre trh účtu neurčuje.")
            continue
        print(f"- {dim}: " + "; ".join(
            f"{demo_label(dim, k)} {v[0] / total * 100:.0f} % nákladov, konv. {sk_num(v[1], 1)}, cena "
            f"{sk_num(v[0] / v[1], 2) if v[1] else '—'}" for k, v in sorted(agg.items(), key=lambda x: -x[1][0])))
    print(f"\n**Test po kampaniach:** testované {tested_demo}, náhodou by hranicu prekročilo "
          f"~{sk_num(by_chance(tested_demo), 1)}. Pri Smart Biddingu je drahý aj silný segment na sledovanie (Google "
          f"vek a pohlavie zohľadňuje sám), úprava ponuky len pri Ručnej CPC a Max. kliknutiach, najviac ±30 %.\n")
    if demo_findings:
        print("| Kampaň | Rozmer | Segment | Náklady | Konverzie | Očakávané | Šanca | Verdikt | Páka |")
        print("|---|---|---|---:|---:|---:|---:|---|---|")
        for f in sorted(demo_findings, key=lambda f: -f["cost"]):
            lever = (f"úprava {f['bid']}" if f["bid"] else "vylúčenie po schválení" if f["verdict"] == "exclude"
                     else "sledovať (Shopping úpravu ponuky neprijme, len vylúčenie; over v rozhraní)"
                     if f["channel"] in NO_DEMO_BID_CHANNELS and f["strategy"] in BID_ADJUST_STRATEGIES
                     else "sledovať, znova o štvrťrok")
            if f["policy_blocked"]:
                lever = "nepoužiť (policy)"
            print(f"| {cell(f['campaign'])} | {f['dim']} | {demo_label(f['dim'], f['value'])} | {sk_num(f['cost'])} "
                  f"| {sk_num(f['conv'], 1)} | {sk_num(f['expected'], 1)} | {chance_text(f['chance'])} "
                  f"| {VERDICT_NAMES[f['verdict']]} | {lever} |")
    else:
        print("Žiadny segment mimo normy.")
    if excl_groups:
        print("\n**Vylúčené skupiny** (vylúčený segment sa nedá merať, preto ten istý segment vo zvyšku účtu)\n")
        print("| Rozmer | Segment | Kampane | Skupiny | Zvyšok účtu: náklady | Konverzie | Cena | Nález |")
        print("|---|---|---|---:|---:|---:|---:|---|")
        for g in excl_groups.values():
            r = g["rest"]
            flag = []
            if g["costs_leads"]:
                flag.append(f"⚠️ zvyšok účtu pod meradlom {sk_num(ref_cpa, 2)}: vylúčenie môže brať konverzie")
            if g["search_unknown"]:
                flag.append("⚠️ neurčené v Searchi")
            if not r["cost"]:
                flag.append("zvyšok účtu segment nemá, nedá sa posúdiť")
            print(f"| {g['dim']} | {demo_label(g['dim'], g['value'])} | {cell(', '.join(sorted(g['campaigns'])))[:80]} "
                  f"| {len(g['groups'])} | {sk_num(r['cost'])} | {sk_num(r['conv'], 1)} "
                  f"| {sk_num(r['cpa'], 2) if r['cpa'] else '—'} | {'; '.join(flag) or '—'} |")
    for b in ignored_demo_bids:
        print(f"\n⚠️ {cell(b['campaign'])}: úprava ponuky {sk_num(b['bid_modifier'], 2)} ({b['dim']} {demo_label(b['dim'], b['value'])}) "
              f"pri stratégii, ktorá ju ignoruje.")

    target_age.print_section(ages, cur, "5. Cieľový vek", age_allowed)

    if args.json:
        out = {"campaigns": list(campaigns.values()), "criteria": criteria, "audience_findings": aud_findings,
               "lists": list(lists.values()), "demo_findings": demo_findings,
               "demo_exclusions": [{**g, "groups": sorted(g["groups"]), "campaigns": sorted(g["campaigns"])}
                                   for g in excl_groups.values()],
               "scores": {"1": s1, "2": s2, "3": s3, "4": s4}, "failed": failed}
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(out, fh, ensure_ascii=False, indent=2, default=str)
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""
Pripravenosť pred spustením novej Search kampane (Google Ads)
=============================================================

ÚČEL
    Pred návrhom alebo spustením novej vyhľadávacej kampane prečíta, čo účet o službe už vie, a skontroluje,
    či je účet pripravený. Podklad pre Search skill („Pred návrhom na bežiacom účte“, „Výber slov pri novej kampani“), router
    (Krok 2, rozpočet) a plán rozbehu (brána B0). Výstup:

      1. PRIPRAVENOSŤ — 10 bodov (✅ / ⚠️ / ❌ / ❓) a verdikt ZABLOKOVANÉ / PRIPRAVENÉ S VAROVANÍM / PRIPRAVENÉ:
         účet, automatické označovanie, meria sa nákup alebo dopyt, meranie za 30 dní zaznamenáva, dopyty
         počítané „každá“, lokalita bežiacich kampaní, negatíva účtu a zdieľaných zoznamov oproti plánovaným
         slovám, prekryv služby s bežiacimi slovami a dopytmi (90 dní), odkazy a popisky na účte, cieľová stránka
         (odpovedá a z HTML: služba v title a v H1, formulár a telefón; scripts/page_checks.py).
      2. ČO ÚČET O SLUŽBE VIE — staré (pozastavené alebo už nemíňajúce) Search kampane so službou v názve alebo
         v slovách: 12 mesiacov do posledného mesiaca útraty, slová a dopyty s konverziou (kandidáti v poradí
         dôvery), negatíva na prevzatie a dopyty bez konverzie na posúdenie zámeru. Obnovenie starej kampane
         je druhá možnosť.
      3. PREKRYV — bežiace slová a dopyty so službou, ktoré by nová kampaň brala; krížové negatíva do kampane,
         ktorá ich chytá.
      4. ROZPOČET — očakávané CPC (vyššie zo starej kampane a dnešného non-brand Searchu), kliky za deň
         (pod 5 varovanie), stratégia na štart (Manual CPC / Max. kliknutia podľa klikov mesačne), odhad konverzií mesačne a porovnanie s prahom 30 (tCPA) / 50 (tROAS). Všetko odhad.

    Skript LEN ČÍTA a v účte nič nemení (cieľovú stránku otvorí jedným GET požiadavkom).

POUŽITIE
    python3 scripts/launch_check.py --client svetloshop --service "zahrad,bran" --url https://shop.svetloshop.sk/zahradne-brany --budget 15
    python3 scripts/launch_check.py --client notebookbazar --service "bazar,refurb" --budget 10 --keywords navrh.txt
    python3 scripts/launch_check.py --customer-id 1234567890 --login-customer-id 1234567890 --service "skol" --budget 5

    --service    1–3 začiatky slov služby oddelené čiarkou, bez diakritiky („zahrad,bran“ chytí „záhradné brány“)
    --url        cieľová stránka novej kampane
    --budget     denný rozpočet novej kampane v mene účtu
    --keywords   súbor s plánovanými slovami (slovo, "fráza", [presne]; riadok alebo blok kódu v Markdowne)
    --geo        ID cieľovej lokality (geoTargetConstant), ak sa má porovnať s bežiacimi kampaňami
    --brand      časti značky oddelené čiarkou (inak z keyword-monitor-config.json); brand sa do non-brand CPC
                 nepočíta a jeho dopyty sa nehlásia ako prekryv
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import os
import re
import sys
from collections import defaultdict
from datetime import date, timedelta

from budget_advisor import build_client, cell, sk_num, soft_by, start_strategy, subtract_soft   # rovnaký priečinok
from landing_page_priority import is_brand_campaign                 # spoločné pravidlo brandovej kampane
from negative_conflicts import fetch_negatives, negatives_blocking, parse_candidates   # rovnaký priečinok
from ngram_search_terms import fold                                 # rovnaký priečinok
from search_structure import load_accounts                          # rovnaký priečinok

LEAD_CATEGORIES = {"SUBMIT_LEAD_FORM", "CONTACT", "PHONE_CALL_LEAD", "IMPORTED_LEAD", "QUALIFIED_LEAD",
                   "CONVERTED_LEAD", "REQUEST_QUOTE", "BOOK_APPOINTMENT", "SIGNUP"}
SALE_CATEGORIES = {"PURCHASE", "STORE_SALE"}
MIN_CLICKS_DAY = 5          # pod 5 klikov denne sa kampaň učí pomaly
MIN_ACCOUNT_ASSETS = 4      # odkazy a popisky na úrovni účtu, ktoré nová kampaň zdedí
HISTORY_YEARS = 3
HISTORY_MONTHS = 12
OVERLAP_DAYS = 90
WASTE_SPEND = 3.0           # dopyt bez konverzie od 3× ceny za konverziu starej kampane = na posúdenie zámeru
TOP = 20
DAYS_IN_MONTH = 30.4
CONV_THRESHOLD = {"cpa": 30, "roas": 50}
MARK = {"pass": "✅", "warn": "⚠️", "fail": "❌", "unknown": "❓"}
RANK = {"pass": 0, "unknown": 1, "warn": 2, "fail": 3}


def has_service(text: str, stems: list[str]) -> bool:
    """Obsahuje text slovo, ktoré začína niektorým začiatkom služby? Porovnáva sa bez diakritiky. Slová delí každý
    znak mimo písmen a číslic, aj „_“ a „-“ z názvov kampaní (s_conv_maxconv_sk_jazykove-skoly)."""
    return any(tok.startswith(s) for tok in re.split(r"[^0-9a-z]+", fold(text).lower()) if tok for s in stems)


def page_content_note(facts: dict | None, stems: list[str], lead_gen: bool) -> tuple[bool, str]:
    """Obsah cieľovej stránky z HTML (page_checks.page_facts) pre bod 10: (varovanie, text).

    Varovanie, keď služba nie je v title ani v H1, alebo účet na dopyty nemá na stránke formulár ani telefón.
    Bez HTML (chyba, ochrana proti robotom) prázdny text a žiadne varovanie: neoverené nie je nález."""
    if facts is None:
        return False, ""
    import page_checks
    in_title, in_h1 = has_service(facts["title"], stems), has_service(" ".join(facts["h1"]), stems)
    parts = [f"služba v title {'áno' if in_title else 'nie'}, v H1 {'áno' if in_h1 else 'nie'}",
             f"formulár {page_checks.form_text(facts)}", f"telefón {'áno' if facts['tel'] else 'nie'}"]
    warn = not (in_title or in_h1)
    if lead_gen and not facts["form_fields"] and not facts["tel"]:
        warn = True
        parts.append("stránka na dopyty bez formulára aj telefónu v HTML, over v prehliadači")
    if facts["article"]:
        parts.append("cieľom je článok alebo blog")
    return warn, "obsah z HTML: " + ", ".join(parts)


def is_brand(text: str, brand: list[str]) -> bool:
    t = fold(text).replace(" ", "")
    return any(b and b.replace(" ", "") in t for b in brand)


def verdict(results: list[str]) -> str:
    worst = max(results, key=lambda r: RANK[r]) if results else "pass"
    return {"fail": "ZABLOKOVANÉ", "warn": "PRIPRAVENÉ S VAROVANÍM", "unknown": "PRIPRAVENÉ S VAROVANÍM"}.get(
        worst, "PRIPRAVENÉ")


def history_window(months: list[str]) -> tuple[str, str] | None:
    """12 mesiacov končiacich posledným mesiacom s útratou: (prvý deň, posledný deň). months = 'YYYY-MM-01'."""
    if not months:
        return None
    last = date.fromisoformat(max(months))
    start = date(last.year - (1 if last.month < HISTORY_MONTHS else 0), (last.month - HISTORY_MONTHS) % 12 + 1, 1)
    nxt = date(last.year + (last.month == 12), last.month % 12 + 1, 1)
    return start.isoformat(), (nxt - timedelta(days=1)).isoformat()


def expected_cpc(history_cpc: float | None, live_cpc: float | None) -> tuple[float | None, str]:
    """Vyššie z CPC starej kampane a dnešného non-brand Searchu: história starne, klik dnes stojí toľko."""
    if history_cpc and live_cpc:
        return (history_cpc, "stará kampaň") if history_cpc >= live_cpc else (live_cpc, "dnešný non-brand Search")
    if live_cpc:
        return live_cpc, "dnešný non-brand Search"
    if history_cpc:
        return history_cpc, "stará kampaň (dnes účet non-brand Search nemá)"
    return None, "bez CPC: použi nízku ponuku na vrch stránky z keyword_planner.py (medián), nie strednú"


def merge_keywords(rows: list[dict]) -> list[dict]:
    """To isté slovo (text + zhoda) z viacerých skupín ako jeden riadok, od najviac konverzií."""
    out: dict[tuple, dict] = {}
    for k in rows:
        m = out.setdefault((k["text"], k["match"]), {"text": k["text"], "match": k["match"], "conv": 0.0, "cost": 0.0,
                                                     "clicks": 0, "soft": 0.0})
        for key in ("conv", "cost", "clicks", "soft"):
            m[key] += k.get(key, 0)
    return sorted(out.values(), key=lambda k: (-k["conv"], -k["cost"]))


def budget_plan(budget: float | None, cpc: float | None, cvr: float | None) -> dict | None:
    if not budget or not cpc:
        return None
    clicks = budget / cpc
    conv = clicks * DAYS_IN_MONTH * cvr if cvr is not None else None
    return {"clicks_day": clicks, "conv_month": conv, "warn": clicks < MIN_CLICKS_DAY}


def counting_problem(actions: list[dict]) -> list[str]:
    """Dopytové akcie v stĺpci Konverzie počítané „každá“: jeden človek sa ráta viackrát."""
    return [a["name"] for a in actions if a["counted"] and a["category"] in LEAD_CATEGORIES
            and a["counting"] == "MANY_PER_CLICK"]


def run(ga, customer_id: str, query: str) -> list:
    return list(ga.search(customer_id=customer_id, query=query))


def main() -> int:
    parser = argparse.ArgumentParser(description="Pripravenosť pred spustením novej Search kampane")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--client")
    target.add_argument("--customer-id")
    parser.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    parser.add_argument("--service", required=True)
    parser.add_argument("--url")
    parser.add_argument("--budget", type=float)
    parser.add_argument("--keywords")
    parser.add_argument("--geo")
    parser.add_argument("--brand")
    args = parser.parse_args()

    if args.client:
        accounts = [a for a in load_accounts() if a["client"] == args.client]
        if not accounts:
            print(f"Klient '{args.client}' nie je v konfigurácii.")
            return 1
        account = accounts[0]
    else:
        account = {"client": None, "customer_id": args.customer_id, "login_customer_id": args.login_customer_id,
                   "brand": []}
    brand = [fold(b) for b in (args.brand.split(",") if args.brand else account.get("brand") or []) if fold(b)]
    stems = [fold(s).replace(" ", "") for s in args.service.split(",") if fold(s)]
    customer_id, prefix = account["customer_id"], account.get("campaign_prefix")
    ga = build_client(account.get("login_customer_id") or os.environ["GOOGLE_ADS_CUSTOMER_ID"]).get_service("GoogleAdsService")
    today = date.today()
    yesterday = today - timedelta(days=1)
    d30 = f"segments.date BETWEEN '{(yesterday - timedelta(days=29)).isoformat()}' AND '{yesterday.isoformat()}'"
    d90 = f"segments.date BETWEEN '{(yesterday - timedelta(days=OVERLAP_DAYS - 1)).isoformat()}' AND '{yesterday.isoformat()}'"
    failed: dict[str, str] = {}

    def q(key: str, query: str) -> list:
        try:
            return run(ga, customer_id, query)
        except Exception as e:  # noqa: BLE001 — bod sa označí ako neznámy, beh pokračuje
            failed.setdefault(key, str(e).splitlines()[0][:200])
            return []

    def mine(name: str) -> bool:
        return not prefix or name.startswith(prefix)

    cust = run(ga, customer_id, "SELECT customer.descriptive_name, customer.currency_code, customer.time_zone, "
                                "customer.auto_tagging_enabled, customer.manager, customer.status FROM customer")[0].customer
    cur = cust.currency_code
    rows: list[tuple[str, str, str]] = []      # (bod, výsledok, číslo / dôvod)

    # 1–2 účet a označovanie
    rows.append(("1 Účet", "fail" if cust.manager or cust.status.name != "ENABLED" else "pass",
                 "manažérsky účet" if cust.manager else cust.status.name))
    rows.append(("2 Automatické označovanie", "pass" if cust.auto_tagging_enabled else "fail",
                 "zapnuté" if cust.auto_tagging_enabled else "vypnuté (GA4 a Enhanced Conversions bez gclid)"))

    # 3–5 meranie
    actions = [{"name": r.conversion_action.name, "category": r.conversion_action.category.name,
                "counted": r.conversion_action.include_in_conversions_metric,
                "counting": r.conversion_action.counting_type.name}
               for r in q("3", "SELECT conversion_action.name, conversion_action.category, conversion_action.counting_type, "
                               "conversion_action.include_in_conversions_metric FROM conversion_action "
                               "WHERE conversion_action.status = 'ENABLED'")]
    counted = [a for a in actions if a["counted"] and a["category"] in LEAD_CATEGORIES | SALE_CATEGORIES]
    recorded = defaultdict(float)
    for r in q("4", f"SELECT segments.conversion_action_name, metrics.conversions FROM customer WHERE {d30}"):
        recorded[r.segments.conversion_action_name] += r.metrics.conversions
    counted.sort(key=lambda a: -recorded.get(a["name"], 0.0))
    rows.append(("3 Meria sa nákup alebo dopyt", "unknown" if "3" in failed else "pass" if counted else "fail",
                 ", ".join(a["name"] for a in counted[:3]) + (f" a ďalšie {len(counted) - 3}" if len(counted) > 3 else "")
                 or "žiadna nákupná ani dopytová akcia v stĺpci Konverzie"))

    live: dict[int, dict] = {}
    for r in q("4", f"""
            SELECT campaign.id, campaign.name, campaign.advertising_channel_type,
                   campaign.geo_target_type_setting.positive_geo_target_type, metrics.cost_micros, metrics.clicks,
                   metrics.conversions, metrics.conversions_value
            FROM campaign WHERE {d30} AND campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'
              AND metrics.impressions > 0"""):
        if not mine(r.campaign.name):
            continue
        c = live.setdefault(r.campaign.id, {"name": r.campaign.name, "channel": r.campaign.advertising_channel_type.name,
                                            "presence": r.campaign.geo_target_type_setting.positive_geo_target_type.name,
                                            "cost": 0.0, "clicks": 0, "conv": 0.0, "value": 0.0})
        c["cost"] += r.metrics.cost_micros / 1e6
        c["clicks"] += r.metrics.clicks
        c["conv"] += r.metrics.conversions
        c["value"] += r.metrics.conversions_value
    for cid, sm in soft_by(q("4", f"""SELECT campaign.id, segments.conversion_action_category, metrics.conversions,
                                      metrics.conversions_value FROM campaign WHERE {d30} AND campaign.status = 'ENABLED'
                                      AND campaign.experiment_type = 'BASE' AND metrics.conversions > 0"""),
                           lambda r: r.campaign.id).items():
        subtract_soft(live.get(cid), sm)
    live_cost = sum(c["cost"] for c in live.values())
    fired = sum(recorded.get(a["name"], 0.0) for a in counted)
    rows.append(("4 Meranie zaznamenáva (30 dní)", "unknown" if "4" in failed else
                 "pass" if fired else "warn" if live_cost else "unknown",
                 f"{sk_num(fired, 1)} konverzií z počítaných akcií" if fired or live_cost else "účet za 30 dní nemíňal"))
    many = counting_problem(actions)
    rows.append(("5 Dopyty počítané „jedna“", "warn" if many else "pass",
                 ("„každá“: " + ", ".join(many[:3])) if many else "v poriadku"))

    # 6 lokalita
    geo: dict[str, set[str]] = defaultdict(set)
    for r in q("6", "SELECT campaign.name, campaign_criterion.location.geo_target_constant FROM campaign_criterion "
                    "WHERE campaign.status = 'ENABLED' AND campaign_criterion.type = 'LOCATION' "
                    "AND campaign_criterion.negative = FALSE AND campaign.advertising_channel_type = 'SEARCH'"):
        if mine(r.campaign.name):
            geo[r.campaign_criterion.location.geo_target_constant].add(r.campaign.name)
    names = {}
    if geo:
        ids = ", ".join(f"'{g}'" for g in geo)
        for r in q("6", f"SELECT geo_target_constant.resource_name, geo_target_constant.name, geo_target_constant.target_type "
                        f"FROM geo_target_constant WHERE geo_target_constant.resource_name IN ({ids})"):
            names[r.geo_target_constant.resource_name] = f"{r.geo_target_constant.name} ({r.geo_target_constant.target_type})"
    top_geo = sorted(geo.items(), key=lambda x: -len(x[1]))
    geo_text = "; ".join(f"{names.get(g, g)} [{g.split('/')[-1]}] v kampaniach: {len(c)}" for g, c in top_geo[:3]) \
        + (f"; ďalšie lokality {len(top_geo) - 3}" if len(top_geo) > 3 else "")
    interest = sorted(c["name"] for c in live.values() if c["channel"] == "SEARCH" and c["presence"] != "PRESENCE")
    if args.geo:
        ok = any(g.split("/")[-1] == args.geo for g in geo) or not geo
        rows.append(("6 Lokalita", "pass" if ok and not interest else "warn",
                     (geo_text or "bez bežiacich Search kampaní") + ("" if ok else f"; zadané {args.geo} bežiace kampane nepoužívajú")
                     + (f"; „záujem“ namiesto prítomnosti: {', '.join(interest)}" if interest else "")))
    else:
        rows.append(("6 Lokalita", "warn" if interest else "pass" if geo else "unknown",
                     (geo_text or "bez bežiacich Search kampaní: lokalitu ber z briefu")
                     + (f"; „záujem“ namiesto prítomnosti: {', '.join(interest)}" if interest else "")))

    # 7 negatíva účtu a zdieľaných zoznamov oproti plánovaným slovám
    blocked = []
    if args.keywords:
        try:
            proposed = parse_candidates(args.keywords)
            negatives, stats = fetch_negatives(ga, customer_id)
            inherited = []
            for n in negatives:
                if n["level"] == "ACCOUNT":
                    inherited.append(n)
                elif n["level"] == "LIST":       # zdieľané zoznamy dostane aj nová kampaň (B0)
                    inherited.append(dict(n, campaigns=set(n.get("campaigns") or set()) | {0}))
            blocked = [r for r in negatives_blocking(proposed, inherited, {0: "nová kampaň"}) if r["campaigns"]]
            rows.append(("7 Negatíva oproti plánovaným slovám", "warn" if blocked else "pass",
                         f"blokované {len(blocked)} z {len(proposed)}" if blocked else f"{len(proposed)} slov bez konfliktu"))
        except Exception as e:  # noqa: BLE001
            rows.append(("7 Negatíva oproti plánovaným slovám", "unknown", f"kontrola zlyhala: {str(e)[:120]}"))
    else:
        rows.append(("7 Negatíva oproti plánovaným slovám", "unknown",
                     "bez --keywords; po návrhu slov spusti znova alebo negative_conflicts.py --new-keywords"))

    # 8 prekryv
    live_kw = []
    for r in q("8", "SELECT campaign.name, ad_group.name, ad_group_criterion.keyword.text, ad_group_criterion.keyword.match_type "
                    "FROM ad_group_criterion WHERE ad_group_criterion.type = 'KEYWORD' AND campaign.status = 'ENABLED' "
                    "AND campaign.experiment_type = 'BASE' AND ad_group.status = 'ENABLED' "
                    "AND ad_group_criterion.status = 'ENABLED' AND ad_group_criterion.negative = FALSE"):
        if mine(r.campaign.name) and has_service(r.ad_group_criterion.keyword.text, stems):
            live_kw.append({"campaign": r.campaign.name, "text": r.ad_group_criterion.keyword.text,
                            "match": r.ad_group_criterion.keyword.match_type.name})
    terms: dict[tuple, dict] = {}
    for r in q("8", f"SELECT campaign.name, search_term_view.search_term, metrics.clicks, metrics.cost_micros, "
                    f"metrics.conversions FROM search_term_view WHERE {d90} AND metrics.clicks > 0"):
        t = r.search_term_view.search_term
        if mine(r.campaign.name) and has_service(t, stems) and not is_brand(t, brand):
            e = terms.setdefault((r.campaign.name, t), {"campaign": r.campaign.name, "term": t, "clicks": 0, "cost": 0.0, "conv": 0.0})
            e["clicks"] += r.metrics.clicks
            e["cost"] += r.metrics.cost_micros / 1e6
            e["conv"] += r.metrics.conversions
    overlap_cost = sum(t["cost"] for t in terms.values())
    rows.append(("8 Prekryv s bežiacimi kampaňami", "unknown" if "8" in failed else "warn" if live_kw or terms else "pass",
                 f"slová {len(live_kw)}, dopyty {len(terms)} za {OVERLAP_DAYS} dní ({sk_num(overlap_cost)} {cur})"
                 if live_kw or terms else "služba v bežiacich slovách ani dopytoch nie je"))

    # 9 assety účtu
    assets = defaultdict(int)
    for r in q("9", "SELECT customer_asset.field_type FROM customer_asset WHERE customer_asset.status = 'ENABLED'"):
        assets[r.customer_asset.field_type.name] += 1
    sl, co = assets.get("SITELINK", 0), assets.get("CALLOUT", 0)
    rows.append(("9 Odkazy a popisky na účte", "unknown" if "9" in failed else
                 "pass" if sl >= MIN_ACCOUNT_ASSETS and co >= MIN_ACCOUNT_ASSETS else "warn",
                 f"odkazy {sl}, popisky {co}" + ("" if sl >= MIN_ACCOUNT_ASSETS and co >= MIN_ACCOUNT_ASSETS
                                                  else " (návrh doplní na kampani; asset_coverage.py)")))

    # 10 cieľová stránka
    if args.url:
        import requests
        from asset_coverage import url_problem   # rovnaký priečinok
        import page_checks                       # rovnaký priečinok
        got = page_checks.fetch(requests.Session(), args.url)
        facts = page_checks.page_facts(got["html"], got["final"]) if got["html"] else None
        res = {"status": got["status"], "final": got["final"], "error": got["error"],
               "title": facts["title"] if facts else "", "hops": 0}
        problem = url_problem(args.url, res)
        status = res["status"]
        content = page_content_note(facts, stems, account.get("metric") == "conv")
        if res["error"] or (status and status in (401, 403, 429, 503)):
            result = "unknown"
        elif status and status >= 400:
            result = "fail"
        elif problem or content[0]:
            result = "warn"
        else:
            result = "pass"
        rows.append(("10 Cieľová stránka", result,
                     "; ".join(x for x in (problem or f"HTTP {status}, „{res['title'][:60]}“", content[1]) if x)))
    else:
        rows.append(("10 Cieľová stránka", "unknown", "bez --url"))

    # ---------- staré kampane na službu ----------
    old: dict[int, dict] = {}
    start3 = date(today.year - HISTORY_YEARS, today.month, 1).isoformat()
    for r in q("2", "SELECT campaign.id, campaign.name, campaign.status FROM campaign "
                    "WHERE campaign.advertising_channel_type = 'SEARCH' AND campaign.status != 'REMOVED' "
                    "AND campaign.experiment_type = 'BASE'"):
        if mine(r.campaign.name):
            old[r.campaign.id] = {"id": r.campaign.id, "name": r.campaign.name, "status": r.campaign.status.name,
                                  "months": defaultdict(lambda: {"cost": 0.0, "clicks": 0, "conv": 0.0, "value": 0.0}),
                                  "by_name": has_service(r.campaign.name, stems)}
    for r in q("2", f"SELECT campaign.id, segments.month, metrics.cost_micros, metrics.clicks, metrics.conversions, "
                    f"metrics.conversions_value FROM campaign WHERE campaign.advertising_channel_type = 'SEARCH' "
                    f"AND segments.date BETWEEN '{start3}' AND '{yesterday.isoformat()}' AND metrics.cost_micros > 0"):
        if r.campaign.id in old:
            m = old[r.campaign.id]["months"][r.segments.month]
            m["cost"] += r.metrics.cost_micros / 1e6
            m["clicks"] += r.metrics.clicks
            m["conv"] += r.metrics.conversions
            m["value"] += r.metrics.conversions_value
    recent = (yesterday - timedelta(days=29)).isoformat()[:7]
    # stará = nemíňa posledných 30 dní (ani bežiaca s nulou); službu má v názve alebo v slovách
    kw_service = {r.campaign.id for r in q("2", "SELECT campaign.id, ad_group_criterion.keyword.text FROM ad_group_criterion "
                                                "WHERE ad_group_criterion.type = 'KEYWORD' AND ad_group_criterion.negative = FALSE "
                                                "AND campaign.advertising_channel_type = 'SEARCH' AND campaign.status != 'REMOVED'")
                  if has_service(r.ad_group_criterion.keyword.text, stems)}
    earlier = []
    for c in old.values():
        months = [m for m, v in c["months"].items() if v["cost"] > 0]
        if not months or c["id"] in live or max(months)[:7] >= recent:
            continue
        if not c["by_name"] and c["id"] not in kw_service:
            continue
        win = history_window(months)
        # Súčty priamo za celé okno: okno môže začínať pred 3-ročným pohľadom, mesiace by ho orezali.
        tot = {"cost": 0.0, "clicks": 0, "conv": 0.0, "value": 0.0}
        for r in q("2", f"SELECT metrics.cost_micros, metrics.clicks, metrics.conversions, metrics.conversions_value "
                        f"FROM campaign WHERE campaign.id = {c['id']} "
                        f"AND segments.date BETWEEN '{win[0]}' AND '{win[1]}'"):
            tot["cost"] += r.metrics.cost_micros / 1e6
            tot["clicks"] += r.metrics.clicks
            tot["conv"] += r.metrics.conversions
            tot["value"] += r.metrics.conversions_value
        subtract_soft(tot, soft_by(q("2", f"SELECT segments.conversion_action_category, metrics.conversions, metrics.conversions_value "
                                   f"FROM campaign WHERE campaign.id = {c['id']} AND segments.date BETWEEN '{win[0]}' "
                                   f"AND '{win[1]}' AND metrics.conversions > 0"), lambda r: "all").get("all"))
        earlier.append({**c, "window": win, "last": max(months)[:7], **tot})
    earlier.sort(key=lambda c: (-c["conv"], -c["cost"]))

    for c in earlier[:3]:
        w = f"segments.date BETWEEN '{c['window'][0]}' AND '{c['window'][1]}' AND campaign.id = {c['id']}"
        # Mäkké akcie sa odčítajú po kritériách (skupina + slovo), až potom sa to isté slovo z viacerých skupín spojí.
        # Párovanie len podľa textu odčítalo súčet všetkých skupín z prvého riadka (overenie opráv 7. 11. 2026, A).
        rows_kw = [{"rn": r.ad_group_criterion.resource_name, "text": r.ad_group_criterion.keyword.text,
                    "match": r.ad_group_criterion.keyword.match_type.name, "conv": r.metrics.conversions,
                    "cost": r.metrics.cost_micros / 1e6, "clicks": r.metrics.clicks}
                   for r in q("2", f"SELECT ad_group_criterion.resource_name, ad_group_criterion.keyword.text, "
                                   f"ad_group_criterion.keyword.match_type, metrics.conversions, metrics.cost_micros, "
                                   f"metrics.clicks FROM keyword_view WHERE {w}")]
        soft_kw = soft_by(q("2", f"SELECT ad_group_criterion.resource_name, segments.conversion_action_category, "
                                 f"metrics.conversions, metrics.conversions_value "
                                 f"FROM keyword_view WHERE {w} AND metrics.conversions > 0"),
                          lambda r: r.ad_group_criterion.resource_name)
        for k in rows_kw:
            subtract_soft(k, soft_kw.get(k["rn"]))
        c["keywords"] = merge_keywords(rows_kw)
        st = defaultdict(lambda: {"clicks": 0, "cost": 0.0, "conv": 0.0})
        for r in q("2", f"SELECT search_term_view.search_term, metrics.clicks, metrics.cost_micros, metrics.conversions "
                        f"FROM search_term_view WHERE {w} AND metrics.clicks > 0"):
            e = st[r.search_term_view.search_term]
            e["clicks"] += r.metrics.clicks
            e["cost"] += r.metrics.cost_micros / 1e6
            e["conv"] += r.metrics.conversions
        for term, sm in soft_by(q("2", f"SELECT search_term_view.search_term, segments.conversion_action_category, "
                                       f"metrics.conversions, metrics.conversions_value FROM search_term_view "
                                       f"WHERE {w} AND metrics.conversions > 0"),
                                lambda r: r.search_term_view.search_term).items():
            subtract_soft(st.get(term), sm)
        c["terms"] = st
        c["negatives"] = [(r.campaign_criterion.keyword.text, r.campaign_criterion.keyword.match_type.name)
                          for r in q("2", f"SELECT campaign_criterion.keyword.text, campaign_criterion.keyword.match_type "
                                          f"FROM campaign_criterion WHERE campaign.id = {c['id']} "
                                          f"AND campaign_criterion.type = 'KEYWORD' AND campaign_criterion.negative = TRUE")]

    # ---------- rozpočet ----------
    nb = [c for c in live.values() if c["channel"] == "SEARCH" and not is_brand_campaign(c["name"], brand)]
    nb_clicks = sum(c["clicks"] for c in nb)
    live_cpc = sum(c["cost"] for c in nb) / nb_clicks if nb_clicks else None
    live_cvr = sum(c["conv"] for c in nb) / nb_clicks if nb_clicks else None
    hist = earlier[0] if earlier else None
    hist_cpc = hist["cost"] / hist["clicks"] if hist and hist["clicks"] else None
    hist_cvr = hist["conv"] / hist["clicks"] if hist and hist["clicks"] and hist["conv"] else None
    cpc, cpc_source = expected_cpc(hist_cpc, live_cpc)
    cvr, cvr_source = ((hist_cvr, "stará kampaň") if hist_cvr else
                       (live_cvr, "dnešný non-brand Search (požičaná)") if live_cvr else (None, "—"))
    soft_used = (hist or {}).get("soft", 0.0) if hist_cvr else sum(c.get("soft", 0.0) for c in nb) if live_cvr else 0.0
    if soft_used:
        cvr_source += f"; bez mäkkých akcií, {sk_num(soft_used, 1)} košíkov a pod. sa nerátajú"
    plan = budget_plan(args.budget, cpc, cvr)
    is_value = account.get("metric") == "value"

    # ---------- výpis ----------
    def money(x: float | None, d: int = 0) -> str:
        return "—" if x is None else f"{sk_num(x, d)} {cur}"

    print(f"# Pripravenosť novej Search kampane — {account.get('name') or cust.descriptive_name}\n")
    print(f"Služba: {', '.join(stems)} · mena {cur} · časové pásmo {cust.time_zone} · beh {today.isoformat()}. "
          f"Skript v účte nič nemení. Odhady sú odhady.\n")
    res = [r[1] for r in rows]
    print(f"## 1. Pripravenosť: **{verdict(res)}**\n")
    print("| Bod | Výsledok | Číslo / dôvod |")
    print("|---|---|---|")
    for name, result, why in rows:
        print(f"| {name} | {MARK[result]} | {cell(why)} |")
    if verdict(res) == "ZABLOKOVANÉ":
        print("\nNávrh sa dá pripraviť, kampaň nezakladať, kým ❌ nie je opravené.")
    for r in blocked:
        negs = "; ".join(f"\"{n['text']}\" [{n['match']}] · {n['source']}" for n in next(iter(r["campaigns"].values())))
        print(f"- blokované: {cell(r['text'])} ({r['match']}) ← {cell(negs)}")
    for sec, err in failed.items():
        print(f"\n❓ Dotaz pre bod {sec} zlyhal: {cell(err)}")

    print("\n## 2. Čo účet o službe vie (staré kampane)\n")
    if not earlier:
        print("Žiadna stará Search kampaň so službou v názve alebo v slovách za posledné 3 roky.")
    for c in earlier[:3]:
        cpa = c["cost"] / c["conv"] if c["conv"] else None
        roas = c["value"] / c["cost"] if c["cost"] and c["value"] else None
        print(f"### {cell(c['name'])} ({c['status']}, naposledy míňala {c['last']})\n")
        print(f"Okno {c['window'][0]} až {c['window'][1]}: náklady {money(c['cost'])}, kliky {sk_num(c['clicks'])}, "
              f"konverzie {sk_num(c['conv'], 1)}, CPC {money(c['cost'] / c['clicks'] if c['clicks'] else None, 2)}, "
              f"miera konverzie {sk_num(c['conv'] / c['clicks'] * 100 if c['clicks'] else None, 1)} %, "
              f"cena za konverziu {money(cpa, 2)}" + (f", ROAS {sk_num(roas * 100)} %" if roas and is_value else "")
              + ". Druhá možnosť k novej kampani: obnoviť túto.\n")
        if "keywords" not in c:
            continue
        conv_kw = [k for k in c["keywords"] if k["conv"] >= 1 and not is_brand(k["text"], brand)]
        good_kw = [k for k in conv_kw if has_service(k["text"], stems)]
        print(f"**Kandidáti 1 – slová s konverziou a službou** ({len(good_kw)}): " + (", ".join(
            f"{cell(k['text'])} [{k['match']}] {sk_num(k['conv'], 1)}" for k in good_kw[:TOP]) or "žiadne") + "."
            + (f" Bez slova služby (posúď, či patria): {cell(', '.join(k['text'] for k in conv_kw if k not in good_kw)[:300])}."
               if len(conv_kw) > len(good_kw) else ""))
        conv_st = sorted(((t, v) for t, v in c["terms"].items() if v["conv"] >= 1 and not is_brand(t, brand)),
                         key=lambda x: -x[1]["conv"])
        good_st = [(t, v) for t, v in conv_st if has_service(t, stems)]
        print(f"\n**Kandidáti 2 – dopyty s konverziou a službou** ({len(good_st)}, bez brandu): " + (", ".join(
            f"{cell(t)} {sk_num(v['conv'], 1)}" for t, v in good_st[:TOP]) or "žiadne") + "."
            + (f" Ďalších {len(conv_st) - len(good_st)} konvertujúcich dopytov bez slova služby." if len(conv_st) > len(good_st) else ""))
        if cpa:
            waste = sorted(((t, v) for t, v in c["terms"].items() if v["conv"] == 0 and v["cost"] >= WASTE_SPEND * cpa),
                           key=lambda x: -x[1]["cost"])
            print(f"\n**Dopyty bez konverzie od 3× ceny za konverziu** (negatívum len pri jasne inom zámere, posúď): "
                  + (", ".join(f"{cell(t)} {money(v['cost'])}" for t, v in waste[:TOP]) or "žiadne") + ".")
        converting = [fold(t) for t, v in c["terms"].items() if v["conv"] >= 1]
        keep, drop = [], []
        for text, match in c["negatives"]:
            ft = fold(text)
            hits = [t for t in converting if (ft == t if match == "EXACT" else f" {ft} " in f" {t} " if match == "PHRASE"
                                              else all(w in t.split() for w in ft.split()))]
            (drop if hits else keep).append(f"{text} [{match}]" + (f" (blokuje konvertujúci „{hits[0]}“)" if hits else ""))
        print(f"\n**Negatíva starej kampane:** na prevzatie {len(keep)}"
              + (f" ({cell(', '.join(keep[:TOP]))}{' …' if len(keep) > TOP else ''})" if keep else "")
              + (f"; neprevziať {len(drop)}: {cell('; '.join(drop[:10]))}" if drop else "") + ".\n")

    print("## 3. Prekryv s bežiacimi kampaňami\n")
    if not live_kw and not terms:
        print("Bez prekryvu.")
    if live_kw:
        print(f"**Bežiace slová so službou** ({len(live_kw)}): " + ", ".join(
            f"{cell(k['text'])} [{k['match']}] ({cell(k['campaign'])})" for k in live_kw[:TOP]) + ".\n")
    if terms:
        print(f"**Dopyty so službou za {OVERLAP_DAYS} dní** (bez brandu; kandidáti na krížové negatívum v kampani, "
              f"ktorá ich chytá, keď ich má brať nová kampaň):\n")
        print("| Kampaň | Dopyt | Kliky | Náklady | Konverzie |")
        print("|---|---|---:|---:|---:|")
        for t in sorted(terms.values(), key=lambda t: -t["cost"])[:TOP]:
            print(f"| {cell(t['campaign'])} | {cell(t['term'])} | {t['clicks']} | {sk_num(t['cost'], 2)} | {sk_num(t['conv'], 1)} |")
        print("\nPri Shoppingu a PMax nové presné slovo v Searchi dostane prednosť samo; krížové negatívum treba "
              "do Search kampaní. Prekryv sa rieši negatívom, nie pozastavením bežiacej kampane.")

    print("\n## 4. Rozpočet (odhad)\n")
    print(f"- CPC starej kampane: {money(hist_cpc, 2)}; dnešný non-brand Search (30 dní): {money(live_cpc, 2)}")
    print(f"- Očakávané CPC: **{money(cpc, 2)}** ({cpc_source}). Ponuka na vrch stránky z Keyword Plannera nie je "
          f"priemerné CPC, len orientácia.")
    print(f"- Miera konverzie: {sk_num(cvr * 100, 2) + ' %' if cvr else '—'} ({cvr_source})")
    if plan:
        thr = CONV_THRESHOLD["roas" if is_value else "cpa"]
        print(f"- Denný rozpočet {money(args.budget, 2)} → **{sk_num(plan['clicks_day'], 1)} klikov denne**"
              + (" ⚠️ pod 5: kampaň sa bude učiť pomaly" if plan["warn"] else ""))
        print(f"- Stratégia na štart (nebrand, bidding playbook „Štart bez dát“): "
              f"**{start_strategy(plan['clicks_day'] * DAYS_IN_MONTH)}**")
        if plan["conv_month"] is not None:
            print(f"- Odhad konverzií mesačne: {sk_num(plan['conv_month'], 1)} (prah pre cieľ {thr}: "
                  f"{'dosiahne' if plan['conv_month'] >= thr else 'nedosiahne, štart bez cieľa, plán rozbehu B4'})")
        else:
            print("- Konverzie neodhadujem: účet ani stará kampaň nemá mieru konverzie.")
    elif args.budget:
        print("- Kliky za deň sa nedajú spočítať bez CPC.")
    else:
        print("- Bez --budget kliky za deň nepočítam.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

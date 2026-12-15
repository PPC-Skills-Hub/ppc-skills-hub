#!/usr/bin/env python3
"""
Odporúčania Google Ads a skóre optimalizácie: čo riešiť, čo posúdiť a čo odmietnuť
==================================================================================

ÚČEL
    Google v účte stále pridáva odporúčania a skóre optimalizácie klesá aj pri účte, ktorý plní ciele. Väčšina
    odporúčaní míňa viac peňazí alebo mení nastavenia, ktoré máme zámerne. Skript každé odporúčanie zaradí do troch
    skupín podľa našich postupov a pri rozpočtoch spočíta, či ďalšie peniaze podľa odhadu samotného Googlu plnia cieľ
    kampane. Číta ho `weekly-check` (krok 4a) a `ppc-audit` (krok 8.2), výklad je v týchto playbookoch.

      - riešiť hneď: zamietnuté produkty, problém Merchant Center, pokrytie merania,
      - posúdiť: podnet má zmysel, rozhodne príslušný postup (texty, podklady, feed, rozpočet s návratnosťou na cieli),
      - odmietnuť: odporúčanie ide proti našim pravidlám alebo odhad nesľubuje výsledok.

    Zaradenie je návrh. Trvalé pravidlá klienta z briefu a rozhodnutia z logu majú prednosť.

    Rozpočet: odporúčanie ostane v skupine „posúdiť“, len keď ďalšie peniaze podľa odhadu plnia cieľ, kampaň
    za 30 dní cieľ plní a stráca pre rozpočet aspoň 20 % zobrazení (ten istý prah ako budget_advisor.py). Inak ide
    do skupiny „odmietnuť“ s dôvodom. PMax stratu pre rozpočet takmer nehlási, pri nej sa táto podmienka nehodnotí.

    Kľúčové slová: každé navrhované slovo dostane príznak „už v účte“ (rovnaký text, aj v inej zhode) a „koliduje
    s negatívom“ (logika scripts/negative_conflicts.py). O slove rozhoduje keyword research, nie tento výpis.

    Čo odporúčania už zmenili: zmeny za 29 dní, ktoré v účte urobilo použité odporúčanie alebo automatické
    používanie (change_event podľa typu klienta). Čo po zmene nasledovalo, ukáže change_impact.py --change.

    Skript LEN ČÍTA a v účte nič nemení, odporúčania neuplatňuje ani neodmieta.

POUŽITIE
    python3 scripts/recommendations_review.py --client svetloshop
    python3 scripts/recommendations_review.py --all
    python3 scripts/recommendations_review.py --customer-id 1234567890 [--login-customer-id <MCC>]

OBMEDZENIA
    - Odhady dopadu sú predikcie Googlu bez záruky. Rozhranie ich označuje ako týždenné, dokumentácia API obdobie neuvádza.
    - Pri rozpočtoch býva odhad lineárny a hodnota konverzií často chýba, o rozpočte preto rozhoduje `budget_advisor.py`.
    - Nárast skóre vracia API po typoch odporúčaní a po kampaniach, nie po jednotlivých odporúčaniach. Pri viacerých
      odporúčaniach jedného typu sa delí rovnomerne, súčet za typ sedí s rozhraním.
    - Skóre po odmietnutí je horná hranica. Google uvádza nárast pri uplatnení odporúčania a pri odmietnutí len to, že sa
      skóre zmení. Odmietnuté odporúčanie sa môže vrátiť a nové pribúdajú.
    - Zoznam odporúčaní z API nemusí obsahovať každú kartu z rozhrania (napr. karta „Zapnite AI Max“
      v ňom chýbala). Ich nárast skóre report uvedie ako typy mimo zoznamu.
    - Nový typ odporúčania, ktorý pravidlá nepoznajú, ide do skupiny „posúdiť“.
    - Zdieľaný účet (campaign_prefix): skóre optimalizácie a predplatné API vracia len za celý účet, oddeliť ich
      pre klienta nejde. Nárast skóre odporúčania s kampaňami viacerých klientov patrí všetkým.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import os
import sys
from collections import Counter
from datetime import date, timedelta

import negative_conflicts as nc                                          # rovnaký priečinok
from budget_advisor import (BUDGET_LOST_LIMITED, build_client, cell, fetch_impression_share,  # rovnaký priečinok
                            fetch_portfolios, sk_num)
from change_impact import breakeven_roas, value_divisor                                 # rovnaký priečinok
from search_structure import load_accounts                               # rovnaký priečinok

CRITICAL = "riešiť hneď"
REVIEW = "posúdiť"
DISMISS = "odmietnuť"
VERDICTS = (CRITICAL, REVIEW, DISMISS)

DEFAULT_LOGIN = os.environ.get("GOOGLE_ADS_CUSTOMER_ID", "")
MAX_CAMPAIGNS_SHOWN = 3
PERF_DAYS = 30              # okno pre „kampaň plní cieľ“ a stratu pre rozpočet
CHANGE_DAYS = 29            # change_event siaha 30 dní dozadu, deň rezerva
MAX_KEYWORDS_SHOWN = 40
MAX_CHANGES_SHOWN = 40
# Typ klienta v change_event: zmenu urobilo odporúčanie.
REC_CLIENTS = {"GOOGLE_ADS_RECOMMENDATIONS": "odporúčanie použité v rozhraní",
               "GOOGLE_ADS_RECOMMENDATIONS_SUBSCRIPTION": "automatické používanie"}
RESOURCE_LABELS = {"CAMPAIGN_BUDGET": "rozpočet", "CAMPAIGN": "kampaň", "AD_GROUP": "reklamná skupina",
                   "AD_GROUP_CRITERION": "kľúčové slovo alebo cielenie skupiny", "CAMPAIGN_CRITERION": "cielenie kampane",
                   "AD_GROUP_AD": "reklama", "AD": "reklama", "ASSET": "podklad", "CAMPAIGN_ASSET": "podklad kampane",
                   "AD_GROUP_ASSET": "podklad skupiny", "CUSTOMER_ASSET": "podklad účtu",
                   "AD_GROUP_BID_MODIFIER": "úprava ponuky", "ASSET_SET": "sada podkladov"}
OPERATION_LABELS = {"CREATE": "pridané", "UPDATE": "zmenené", "REMOVE": "odstránené"}

# Odporúčania rozpočtu majú vlastný výpočet návratnosti, viď budget_verdict().
BUDGET_TYPES = {"CAMPAIGN_BUDGET", "MARGINAL_ROI_CAMPAIGN_BUDGET", "FORECASTING_CAMPAIGN_BUDGET",
                "RAISE_BUDGET_PERFORMANCE_TOO_LOW"}

_FEED = "/feed-audit"
_RSA = "/rsa-review, potom /ad-copy"
_ASSETS = "scripts/asset_coverage.py, skill google-ads-search-assets"
_BIDDING = "/bidding-strategy-selector"
_ADVISOR = "scripts/budget_advisor.py"
_WHY_BIDDING = "stratégia a cieľ sa menia podľa playbooku biddingu, nie podľa odporúčania"
_WHY_PMAX = "štruktúra kampaní je naše rozhodnutie, presun na PMax berie kontrolu nad dopytmi a produktmi"
_WHY_TARGET = "uvoľnenie cieľa znižuje návratnosť, rozhoduje verdikt z vlastných dát"
_WHY_STRENGTH = "sila reklamy nie je výkon, zmysel má len doplnenie chýbajúcich textov alebo podkladov"
_WHY_ATTR = "chýbajúci atribút môže obmedzovať zobrazovanie, over ho vo feede"

# typ: (skupina, názov, prečo, ďalší krok)
RULES: dict[str, tuple[str, str, str, str]] = {
    # Riešiť hneď: bez nich reklamy alebo meranie nefungujú.
    "SHOPPING_FIX_DISAPPROVED_PRODUCTS": (CRITICAL, "Zamietnuté produkty", "produkty nebežia v reklamách", _FEED),
    "SHOPPING_FIX_SUSPENDED_MERCHANT_CENTER_ACCOUNT": (CRITICAL, "Pozastavený účet Merchant Center",
                                                       "Shopping a PMax s feedom nebežia", "scripts/merchant_api.py issues <MC_ID>"),
    "SHOPPING_FIX_MERCHANT_CENTER_ACCOUNT_SUSPENSION_WARNING": (CRITICAL, "Varovanie pred pozastavením Merchant Center",
                                                                "hrozí výpadok Shoppingu", "scripts/merchant_api.py issues <MC_ID>"),
    "IMPROVE_GOOGLE_TAG_COVERAGE": (CRITICAL, "Pokrytie značky Google", "časť webu sa nemusí merať",
                                    "over v GTM, priprav zadanie pre GTM"),

    # Posúdiť: podnet má zmysel, rozhodne príslušný postup.
    "CAMPAIGN_BUDGET": (REVIEW, "Vyšší rozpočet", "", _ADVISOR),
    "MARGINAL_ROI_CAMPAIGN_BUDGET": (REVIEW, "Vyšší rozpočet (návratnosť)", "", _ADVISOR),
    "FORECASTING_CAMPAIGN_BUDGET": (REVIEW, "Vyšší rozpočet (prognóza)", "", _ADVISOR),
    "RAISE_BUDGET_PERFORMANCE_TOO_LOW": (REVIEW, "Vyšší rozpočet (nízky výkon)", "", _ADVISOR),
    "MOVE_UNUSED_BUDGET": (REVIEW, "Presun nevyužitého rozpočtu", "presun má zmysel len do kampane, ktorá plní cieľ", _ADVISOR),
    "KEYWORD": (REVIEW, "Nové kľúčové slová", "slová over proti dopytom a negatívam", "skill google-ads-keyword-research"),
    "TEXT_AD": (REVIEW, "Nová textová reklama", "over, či skupine chýba reklama", _RSA),
    "RESPONSIVE_SEARCH_AD": (REVIEW, "Nová RSA", "druhá RSA v skupine delí dáta, zmysel má len ako test alebo pri chýbajúcej reklame", _RSA),
    "RESPONSIVE_SEARCH_AD_ASSET": (REVIEW, "Doplniť texty do RSA", _WHY_STRENGTH, _RSA),
    "RESPONSIVE_SEARCH_AD_IMPROVE_AD_STRENGTH": (REVIEW, "Sila RSA", _WHY_STRENGTH, _RSA),
    "CALLOUT_ASSET": (REVIEW, "Popisky", "over pokrytie podkladov", _ASSETS),
    "SITELINK_ASSET": (REVIEW, "Odkazy na podstránky", "over pokrytie podkladov", _ASSETS),
    "CALL_ASSET": (REVIEW, "Telefonát", "over pokrytie podkladov a či klient hovory chce", _ASSETS),
    "LEAD_FORM_ASSET": (REVIEW, "Formulár pre potenciálnych zákazníkov", "over, či klient tieto dopyty spracuje", _ASSETS),
    "SHOPPING_ADD_AGE_GROUP": (REVIEW, "Feed: vek", _WHY_ATTR, _FEED),
    "SHOPPING_ADD_COLOR": (REVIEW, "Feed: farba", _WHY_ATTR, _FEED),
    "SHOPPING_ADD_GENDER": (REVIEW, "Feed: pohlavie", _WHY_ATTR, _FEED),
    "SHOPPING_ADD_GTIN": (REVIEW, "Feed: GTIN", _WHY_ATTR, _FEED),
    "SHOPPING_ADD_MORE_IDENTIFIERS": (REVIEW, "Feed: identifikátory", _WHY_ATTR, _FEED),
    "SHOPPING_ADD_SIZE": (REVIEW, "Feed: veľkosť", _WHY_ATTR, _FEED),
    "SHOPPING_ADD_PRODUCTS_TO_CAMPAIGN": (REVIEW, "Produkty mimo kampaní", "over, či sú mimo kampaní zámerne", _FEED),
    "SHOPPING_TARGET_ALL_OFFERS": (REVIEW, "Všetky produkty v Shoppingu", "over, či sú produkty mimo kampaní zámerne", _FEED),
    "IMPROVE_PERFORMANCE_MAX_AD_STRENGTH": (REVIEW, "Sila skupiny podkladov PMax", _WHY_STRENGTH + "; PMax len s feedom ju mať nemusí",
                                            "/pmax-asset-group-analyzer"),
    "IMPROVE_DEMAND_GEN_AD_STRENGTH": (REVIEW, "Sila reklamy Demand Gen", _WHY_STRENGTH, "/display-video-review"),
    "REFRESH_CUSTOMER_MATCH_LIST": (REVIEW, "Obnoviť zoznam Customer Match", "starý zoznam stráca zhodu", "/audience-review"),
    "CUSTOM_AUDIENCE_OPT_IN": (REVIEW, "Vlastné publiká", "over cieľovku a výkon publík", "/audience-review"),
    "LOWER_TARGET_ROAS": (REVIEW, "Nižší cieľ ROAS", _WHY_TARGET, _ADVISOR),
    "LOWER_TARGET_ROAS_PERFORMANCE_BID_TOO_LOW": (REVIEW, "Nižší cieľ ROAS", _WHY_TARGET, _ADVISOR),
    "RAISE_TARGET_CPA": (REVIEW, "Vyšší cieľ CPA", _WHY_TARGET, _ADVISOR),
    "RAISE_TARGET_CPA_BID_TOO_LOW": (REVIEW, "Vyšší cieľ CPA", _WHY_TARGET, _ADVISOR),
    "RAISE_TARGET_CPA_PERFORMANCE_BID_TOO_LOW": (REVIEW, "Vyšší cieľ CPA", _WHY_TARGET, _ADVISOR),

    # Odmietnuť: ide proti našim pravidlám, rozhodnutie patrí do vlastného postupu.
    "USE_BROAD_MATCH_KEYWORD": (DISMISS, "Voľná zhoda", "typ zhody meníme po analýze dopytov a ako test, nie plošne", "/search-structure"),
    "KEYWORD_MATCH_TYPE": (DISMISS, "Zmena typu zhody", "typ zhody meníme po analýze dopytov a ako test, nie plošne", "/search-structure"),
    "SEARCH_PARTNERS_OPT_IN": (DISMISS, "Partneri vyhľadávania", "zapínajú sa len s podkladom z čísel partnerov", "audit, krok 8.14"),
    "DISPLAY_EXPANSION_OPT_IN": (DISMISS, "Obsahová sieť v Searchi", "textové reklamy v obsahovej sieti miešajú výkon kampane", "audit, krok 8.14"),
    "PERFORMANCE_MAX_OPT_IN": (DISMISS, "Nová PMax", _WHY_PMAX, "skill google-ads-campaign-planner"),
    "SHOPPING_MIGRATE_REGULAR_SHOPPING_CAMPAIGN_OFFERS_TO_PERFORMANCE_MAX": (DISMISS, "Presun Shoppingu do PMax", _WHY_PMAX,
                                                                             "skill google-ads-campaign-planner"),
    "UPGRADE_SMART_SHOPPING_CAMPAIGN_TO_PERFORMANCE_MAX": (DISMISS, "Presun do PMax", _WHY_PMAX, "skill google-ads-campaign-planner"),
    "UPGRADE_LOCAL_CAMPAIGN_TO_PERFORMANCE_MAX": (DISMISS, "Presun do PMax", _WHY_PMAX, "skill google-ads-campaign-planner"),
    "MIGRATE_DYNAMIC_SEARCH_ADS_CAMPAIGN_TO_PERFORMANCE_MAX": (DISMISS, "Presun DSA do PMax", _WHY_PMAX, "skill google-ads-campaign-planner"),
    "TARGET_CPA_OPT_IN": (DISMISS, "Prechod na cieľové CPA", _WHY_BIDDING, _BIDDING),
    "TARGET_ROAS_OPT_IN": (DISMISS, "Prechod na cieľový ROAS", _WHY_BIDDING, _BIDDING),
    "MAXIMIZE_CONVERSIONS_OPT_IN": (DISMISS, "Prechod na Max. konverzie", _WHY_BIDDING, _BIDDING),
    "MAXIMIZE_CONVERSION_VALUE_OPT_IN": (DISMISS, "Prechod na Max. hodnotu", _WHY_BIDDING, _BIDDING),
    "MAXIMIZE_CLICKS_OPT_IN": (DISMISS, "Prechod na Max. kliknutia", _WHY_BIDDING, _BIDDING),
    "ENHANCED_CPC_OPT_IN": (DISMISS, "Vylepšená CPC", _WHY_BIDDING, _BIDDING),
    "SET_TARGET_CPA": (DISMISS, "Nastaviť cieľ CPA", _WHY_BIDDING, _BIDDING),
    "SET_TARGET_ROAS": (DISMISS, "Nastaviť cieľ ROAS", _WHY_BIDDING, _BIDDING),
    "FORECASTING_SET_TARGET_CPA": (DISMISS, "Nastaviť cieľ CPA", _WHY_BIDDING, _BIDDING),
    "FORECASTING_SET_TARGET_ROAS": (DISMISS, "Nastaviť cieľ ROAS", _WHY_BIDDING, _BIDDING),
    "OPTIMIZE_FOR_NEW_CUSTOMERS": (DISMISS, "Cieľ získavania nových zákazníkov",
                                   "mení, na čo optimalizuje bidding; treba hodnotu nového zákazníka od klienta", _BIDDING),
    "DYNAMIC_IMAGE_EXTENSION_OPT_IN": (DISMISS, "Automatické obrázky", "automaticky vybrané obrázky nemáme pod kontrolou", _ASSETS),
    "PERFORMANCE_MAX_FINAL_URL_OPT_IN": (DISMISS, "Rozšírenie URL v PMax", "cieľové stránky vyberáme my", "/pmax-asset-group-analyzer"),
}


# ---------- čisté výpočty ----------

def rule_for(rec_type: str) -> tuple[str, str, str, str]:
    """Pravidlo pre typ odporúčania. Neznámy typ sa nikdy neodmieta naslepo, ide na posúdenie."""
    return RULES.get(rec_type, (REVIEW, rec_type, "nový typ odporúčania, posúď ho ručne", "playbook kanála"))


def budget_verdict(delta: dict, target_kind: str | None, target: float | None,
                   breakeven: float | None = None, currency: str = "") -> tuple[str, str]:
    """Plní ďalší rozpočet podľa odhadu Googlu cieľ kampane? Pri ROAS sa porovnáva výnos z dodatočných peňazí."""
    cost, conv, value = delta["cost"], delta["conversions"], delta["value"]
    if cost <= 0:
        return REVIEW, "odhad bez dodatočných nákladov"
    if value > 0:
        marginal = value / cost
        text = f"ďalšie peniaze vrátia {marginal * 100:.0f} %"
        if target_kind == "roas" and target:
            if marginal >= target:
                return REVIEW, f"{text}, cieľ kampane {target * 100:.0f} % plnia; odhad over"
            return DISMISS, f"{text}, cieľ kampane je {target * 100:.0f} %"
        if breakeven:
            if marginal >= breakeven:
                return REVIEW, f"{text}, bod zvratu je {breakeven * 100:.0f} %; odhad over"
            return DISMISS, f"{text}, bod zvratu je {breakeven * 100:.0f} %"
        return REVIEW, f"{text}, kampaň nemá cieľ ROAS"
    if conv > 0:
        cpa = cost / conv
        unit = f" {currency}" if currency else ""
        text = f"ďalšia konverzia stojí {sk_num(cpa, 2)}{unit}"
        if target_kind == "cpa" and target:
            if cpa <= target:
                return REVIEW, f"{text}, cieľ kampane {sk_num(target, 2)}{unit} plní; odhad over"
            return DISMISS, f"{text}, cieľ kampane je {sk_num(target, 2)}{unit}"
        return REVIEW, f"{text}, odhad nemá hodnotu konverzií"
    return DISMISS, "odhad sľubuje len kliky alebo zobrazenia, nie konverzie"


def budget_conditions(perf: dict | None, target_kind: str | None, target: float | None,
                      breakeven: float | None = None, channel: str = "", currency: str = "") -> tuple[bool | None, str]:
    """Má zmysel rozpočet pridať? Kampaň musí cieľ plniť a strácať pre rozpočet aspoň BUDGET_LOST_LIMITED zobrazení.

    Vracia (True / False / None, text). None = bez dát o výkone, verdikt z odhadu ostáva. Plnenie je surové za okno
    (bez dozretia konverzií), presný verdikt dáva budget_advisor.py."""
    if not perf:
        return None, ""
    pct = lambda x: f"{x * 100:.0f} %"   # noqa: E731
    lost = perf.get("lost_budget") or 0.0
    if channel == "PERFORMANCE_MAX":
        lost_text = "PMax stratu pre rozpočet nehlási, over čerpanie v budget_advisor.py"
    elif lost < BUDGET_LOST_LIMITED:
        return False, (f"kampaň stráca pre rozpočet {pct(lost)} zobrazení, pod {pct(BUDGET_LOST_LIMITED)}: "
                       "rozpočet ju nebrzdí")
    else:
        lost_text = f"stráca pre rozpočet {pct(lost)} zobrazení"
    cost, conv, value = perf.get("cost", 0.0), perf.get("conv", 0.0), perf.get("value", 0.0)
    unit = f" {currency}" if currency else ""
    if not cost:
        return None, lost_text + f", bez nákladov za {PERF_DAYS} dní"
    if target_kind == "roas" and target:
        roas = value / cost
        if roas < target:
            return False, f"kampaň cieľ neplní (ROAS {pct(roas)} pri cieli {pct(target)} za {PERF_DAYS} dní)"
        return True, f"{lost_text}, cieľ plní (ROAS {pct(roas)} pri cieli {pct(target)})"
    if target_kind == "cpa" and target:
        if not conv:
            return False, f"kampaň cieľ neplní (bez konverzie za {PERF_DAYS} dní)"
        cpa = cost / conv
        if cpa > target:
            return False, (f"kampaň cieľ neplní (cena za konverziu {sk_num(cpa, 2)}{unit} pri cieli "
                           f"{sk_num(target, 2)}{unit} za {PERF_DAYS} dní)")
        return True, f"{lost_text}, cieľ plní (cena za konverziu {sk_num(cpa, 2)}{unit} pri cieli {sk_num(target, 2)}{unit})"
    if breakeven and value:
        roas = value / cost
        if roas < breakeven:
            return False, f"kampaň je pod bodom zvratu (ROAS {pct(roas)} pri {pct(breakeven)} za {PERF_DAYS} dní)"
        return True, f"{lost_text}, nad bodom zvratu (ROAS {pct(roas)} pri {pct(breakeven)})"
    return True, f"{lost_text}, kampaň nemá cieľ, plnenie sa nehodnotí"


def classify(rec: dict, campaign: dict | None, breakeven: float | None, currency: str = "",
             perf: dict | None = None) -> dict:
    """Doplní k odporúčaniu skupinu, názov, dôvod a ďalší krok."""
    verdict, label, why, step = rule_for(rec["type"])
    if rec["type"] in BUDGET_TYPES:
        kind = campaign.get("target_kind") if campaign else None
        target = campaign.get("target") if campaign else None
        verdict, why = budget_verdict(rec["delta"], kind, target, breakeven, currency)
        if verdict == REVIEW:      # odhad Googlu obstál, ešte musí obstáť kampaň sama
            ok, text = budget_conditions(perf, kind, target, breakeven, (campaign or {}).get("channel", ""), currency)
            if ok is False:
                verdict, why = DISMISS, f"{text}; odhad Googlu: {why}"
            elif text:
                why = f"{why}; {text}"
    return {**rec, "verdict": verdict, "label": label, "why": why, "step": step}


def keyword_flags(proposed: list[dict], keywords: list[dict], negatives: list[dict],
                  campaign_names: dict[int, str]) -> list[dict]:
    """Navrhované slová z odporúčaní s príznakmi „už v účte“ a „koliduje s negatívom“.

    proposed: [{text, match, campaign_id}]; keywords a negatives v tvare z negative_conflicts.py."""
    by_text: dict[tuple, list[dict]] = {}
    for kw in keywords:
        by_text.setdefault(tuple(kw["ftokens"]), []).append(kw)
    out = []
    for item in proposed:
        tokens = nc.tokenize(item["text"])
        kw = {"text": item["text"], "match": item["match"], "tokens": tokens, "ftokens": nc.fold(tokens)}
        flags = []
        same = by_text.get(tuple(kw["ftokens"]), [])
        if same:
            exact = [k for k in same if k["match"] == item["match"]]
            first = (exact or same)[0]
            how = "rovnaká zhoda" if exact else f"iná zhoda ({', '.join(sorted({k['match'] for k in same}))})"
            flags.append(f"už v účte, {how}: {first['campaign']} › {first['ad_group']}")
        cid = item.get("campaign_id")
        scope = {cid: campaign_names.get(cid, str(cid))} if cid else dict(campaign_names)
        if scope:
            hit = nc.negatives_blocking([kw], negatives, scope)[0]
            blocked = next(iter(hit["campaigns"].values()), None) or hit["ad_groups"]
            if blocked:
                neg = blocked[0]
                kind = "" if neg["type"] == "PRIAMY" else f", {neg['type'].lower()}"
                flags.append(f"koliduje s negatívom „{neg['text']}“ [{neg['match']}] · {neg['source']}{kind}")
        out.append({**item, "flags": flags})
    return out


def summarize_changes(events: list[dict]) -> list[dict]:
    """Zmeny z odporúčaní zlúčené po dni, kampani, zdroji a druhu zmeny; najnovšie prvé."""
    rows: dict[tuple, dict] = {}
    for e in events:
        key = (e["date"], e["campaign"], e["client"], e["resource"], e["operation"])
        row = rows.setdefault(key, {**e, "count": 0, "fields": []})
        row["count"] += 1
        row["fields"] += [f for f in e.get("fields", []) if f not in row["fields"]]
    return sorted(rows.values(), key=lambda r: (r["date"], r["campaign"]), reverse=True)


def group_rows(recs: list[dict]) -> list[dict]:
    """Riadky reportu. Rozpočty ostávajú po kampaniach, ostatné typy sa spájajú, zoradené podľa odhadu nákladov."""
    rows: dict[tuple, dict] = {}
    for i, r in enumerate(recs):
        key = (r["type"], i) if r["type"] in BUDGET_TYPES else (r["type"], r["verdict"], r.get("scope"))
        row = rows.setdefault(key, {**r, "campaigns": [], "count": 0, "uplift": 0.0,
                                    "delta": {"cost": 0.0, "clicks": 0.0, "conversions": 0.0, "value": 0.0}})
        row["count"] += 1
        row["uplift"] += r.get("uplift", 0.0)
        row["campaigns"] += [c for c in r["campaigns"] if c not in row["campaigns"]]
        for metric in row["delta"]:
            row["delta"][metric] += r["delta"][metric]
    return sorted(rows.values(), key=lambda r: (-r["delta"]["cost"], r["label"]))


def attach_uplift(recs: list[dict], by_type: dict[str, float], by_campaign: dict[tuple[str, str], float]) -> float:
    """Doplní k odporúčaniam nárast skóre v bodoch. Vráti body typov, ktoré v zozname odporúčaní nie sú.

    Rozpočty majú nárast po kampaniach. Čo z typu ostane, sa rozdelí rovnomerne medzi odporúčania bez vlastného čísla."""
    for rec_type in {r["type"] for r in recs}:
        same = [r for r in recs if r["type"] == rec_type]
        matched, rest = [], []
        for r in same:
            key = (rec_type, r["campaign_ids"][0]) if r["campaign_ids"] and rec_type in BUDGET_TYPES else None
            (matched if key in by_campaign else rest).append((r, key))
        for r, key in matched:
            r["uplift"] = by_campaign[key]
        left = max(by_type.get(rec_type, 0.0) - sum(r["uplift"] for r, _ in matched), 0.0)
        for r, _ in rest:
            r["uplift"] = left / len(rest)
    listed = {r["type"] for r in recs}
    return sum(points for rec_type, points in by_type.items() if rec_type not in listed)


def uplift_of(recs: list[dict], verdict: str) -> float:
    """Súčet nárastu skóre v jednej skupine."""
    return sum(r.get("uplift", 0.0) for r in recs if r["verdict"] == verdict)


def projected_score(score: float, points: float) -> float | None:
    """Najvyššie skóre v % po odmietnutí. Účet, pri ktorom Google skóre neuvádza, odhad nemá."""
    return min(score * 100 + points, 100.0) if score else None


def projection_text(score: float, points: float) -> str:
    after = projected_score(score, points)
    return "—" if after is None else f"+{sk_num(points, 1)} b. → najviac ~{sk_num(after, 1)} %"


def estimate_text(delta: dict, currency: str) -> str:
    """Odhad Googlu slovami. Prázdny odhad je pomlčka, nie nula."""
    parts = []
    if round(delta["value"]) > 0:                    # čo sa zaokrúhli na nulu, nie je odhad („+0 EUR“)
        parts.append(f"+{sk_num(delta['value'])} {currency} hodnoty")
    if round(delta["conversions"], 1) > 0:
        parts.append(f"+{sk_num(delta['conversions'], 1)} konv.")
    if round(delta["clicks"]) > 0:
        parts.append(f"+{sk_num(delta['clicks'])} klikov")
    if round(delta["cost"]) > 0:
        parts.append(f"náklady +{sk_num(delta['cost'])} {currency}")
    return ", ".join(parts) or "—"


def campaigns_text(names: list[str]) -> str:
    if not names:
        return "celý účet"
    shown = ", ".join(cell(n) for n in names[:MAX_CAMPAIGNS_SHOWN])
    rest = len(names) - MAX_CAMPAIGNS_SHOWN
    return f"{shown} a {rest} ďalšie" if rest > 0 else shown


def account_breakeven(account: dict) -> float | None:
    """Bod zvratu z marže, DPH a vratiek v konfigurácii účtu, bez marže žiadny."""
    margin = account.get("margin")
    return breakeven_roas(margin, value_divisor(account)) if margin else None


# ---------- čítanie ----------

def fetch_campaigns(ga, customer_id: str) -> dict[str, dict]:
    """Bežné kampane účtu (bez ramien experimentov) s cieľom vlastným alebo z portfólia."""
    portfolios = fetch_portfolios(ga, customer_id)
    out = {}
    for row in ga.search(customer_id=customer_id, query="""
            SELECT campaign.id, campaign.name, campaign.bidding_strategy, campaign.advertising_channel_type,
                   campaign.target_roas.target_roas, campaign.maximize_conversion_value.target_roas,
                   campaign.target_cpa.target_cpa_micros, campaign.maximize_conversions.target_cpa_micros
            FROM campaign
            WHERE campaign.status != 'REMOVED' AND campaign.experiment_type = 'BASE'"""):
        c = row.campaign
        troas = c.target_roas.target_roas or c.maximize_conversion_value.target_roas
        tcpa = (c.target_cpa.target_cpa_micros or c.maximize_conversions.target_cpa_micros) / 1e6
        info = {"name": c.name, "target_kind": "roas" if troas else "cpa" if tcpa else None, "target": troas or tcpa or None,
                "channel": c.advertising_channel_type.name}
        if not info["target"] and c.bidding_strategy in portfolios:
            info.update(target_kind=portfolios[c.bidding_strategy]["target_kind"],
                        target=portfolios[c.bidding_strategy]["target"])
        out[str(c.id)] = info
    return out


def fetch_recommendations(ga, customer_id: str, campaigns: dict[str, dict]) -> tuple[list[dict], int]:
    """Aktívne odporúčania a počet už odmietnutých. Odporúčania ramien experimentov sa vynechávajú."""
    recs, dismissed = [], 0
    for row in ga.search(customer_id=customer_id, query="""
            SELECT recommendation.type, recommendation.campaign, recommendation.campaigns, recommendation.dismissed,
                   recommendation.impact, recommendation.campaign_budget_recommendation,
                   recommendation.marginal_roi_campaign_budget_recommendation,
                   recommendation.forecasting_campaign_budget_recommendation,
                   recommendation.keyword_recommendation
            FROM recommendation"""):
        x = row.recommendation
        if x.dismissed:
            dismissed += 1
            continue
        resources = list(x.campaigns) or ([x.campaign] if x.campaign else [])
        ids = [res.split("/")[-1] for res in resources]
        known = [i for i in ids if i in campaigns]
        if ids and not known:
            continue
        base, potential = x.impact.base_metrics, x.impact.potential_metrics
        budget = next((b for b in (x.campaign_budget_recommendation, x.marginal_roi_campaign_budget_recommendation,
                                   x.forecasting_campaign_budget_recommendation)
                       if b.recommended_budget_amount_micros), None)
        word = x.keyword_recommendation.keyword
        recs.append({"type": x.type_.name, "campaign_ids": known, "campaigns": [campaigns[i]["name"] for i in known],
                     "keyword": {"text": word.text, "match": word.match_type.name} if word.text else None,
                     "budget_now": budget.current_budget_amount_micros / 1e6 if budget else None,
                     "budget_new": budget.recommended_budget_amount_micros / 1e6 if budget else None,
                     "delta": {"cost": (potential.cost_micros - base.cost_micros) / 1e6,
                               "clicks": potential.clicks - base.clicks,
                               "conversions": potential.conversions - base.conversions,
                               "value": potential.conversions_value - base.conversions_value}})
    return recs, dismissed


def fetch_auto_apply(ga, customer_id: str) -> list[str]:
    """Zapnuté automatické používanie odporúčaní."""
    return [row.recommendation_subscription.type_.name for row in ga.search(customer_id=customer_id, query="""
            SELECT recommendation_subscription.type, recommendation_subscription.status
            FROM recommendation_subscription""") if row.recommendation_subscription.status.name == "ENABLED"]


def fetch_uplift(ga, customer_id: str, campaigns: dict[str, dict]) -> tuple[dict[str, float], dict[tuple[str, str], float]]:
    """Nárast skóre v percentuálnych bodoch: po typoch za účet a pri rozpočtoch po kampaniach."""
    by_type: dict[str, float] = {}
    for row in ga.search(customer_id=customer_id, query="""
            SELECT segments.recommendation_type, metrics.optimization_score_uplift FROM customer"""):
        name = row.segments.recommendation_type.name
        by_type[name] = by_type.get(name, 0.0) + row.metrics.optimization_score_uplift * 100
    types = ", ".join(f"'{t}'" for t in sorted(BUDGET_TYPES))
    by_campaign: dict[tuple[str, str], float] = {}
    for row in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.id, segments.recommendation_type, metrics.optimization_score_uplift
            FROM campaign
            WHERE campaign.status != 'REMOVED' AND campaign.experiment_type = 'BASE'
              AND segments.recommendation_type IN ({types})"""):
        if str(row.campaign.id) in campaigns:
            by_campaign[(row.segments.recommendation_type.name, str(row.campaign.id))] = \
                row.metrics.optimization_score_uplift * 100
    return by_type, by_campaign


def fetch_performance(ga, customer_id: str, today: date | None = None) -> dict[str, dict]:
    """Náklady, konverzie, hodnota a strata zobrazení pre rozpočet po kampaniach za posledných PERF_DAYS dní."""
    end = (today or date.today()) - timedelta(days=1)
    start = end - timedelta(days=PERF_DAYS - 1)
    out: dict[str, dict] = {}
    for row in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.id, metrics.cost_micros, metrics.conversions, metrics.conversions_value
            FROM campaign
            WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
              AND campaign.experiment_type = 'BASE'"""):
        out[str(row.campaign.id)] = {"cost": row.metrics.cost_micros / 1e6, "conv": row.metrics.conversions,
                                     "value": row.metrics.conversions_value, "lost_budget": 0.0}
    for cid, share in fetch_impression_share(ga, customer_id, start, end).items():
        if cid in out:
            out[cid]["lost_budget"] = share["lost_budget"]
    return out


def fetch_rec_changes(ga, customer_id: str, campaigns: dict[str, dict], prefix: str | None = None,
                      today: date | None = None) -> list[dict]:
    """Zmeny za CHANGE_DAYS dní, ktoré urobilo použité odporúčanie alebo automatické používanie."""
    today = today or date.today()
    start, end = today - timedelta(days=CHANGE_DAYS), today + timedelta(days=1)
    clients = ", ".join(f"'{c}'" for c in REC_CLIENTS)
    events = []
    for row in ga.search(customer_id=customer_id, query=f"""
            SELECT change_event.change_date_time, change_event.client_type, change_event.change_resource_type,
                   change_event.resource_change_operation, change_event.changed_fields, change_event.campaign
            FROM change_event
            WHERE change_event.change_date_time BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
              AND change_event.client_type IN ({clients})
            ORDER BY change_event.change_date_time DESC
            LIMIT 10000"""):
        e = row.change_event
        cid = e.campaign.split("/")[-1] if e.campaign else ""
        name = campaigns.get(cid, {}).get("name") or (f"kampaň {cid}" if cid else "účet")
        if prefix and cid and not name.startswith(prefix):
            continue
        events.append({"date": str(e.change_date_time)[:10], "campaign": name,
                       "client": REC_CLIENTS.get(e.client_type.name, e.client_type.name),
                       "resource": e.change_resource_type.name, "operation": e.resource_change_operation.name,
                       "fields": [p.split(".")[-1] for p in getattr(e.changed_fields, "paths", [])]})
    return events


def fetch_keyword_flags(ga, customer_id: str, recs: list[dict], campaigns: dict[str, dict]) -> list[dict]:
    """Navrhované slová z odporúčaní typu KEYWORD s príznakmi. Bez takých odporúčaní nič nečíta."""
    proposed = [{"text": r["keyword"]["text"], "match": r["keyword"]["match"],
                 "campaign_id": int(r["campaign_ids"][0]) if r["campaign_ids"] else 0,
                 "campaign": r["campaigns"][0] if r["campaigns"] else ""}
                for r in recs if r.get("keyword")]
    if not proposed:
        return []
    names = {int(cid): info["name"] for cid, info in campaigns.items()}
    negatives, _stats = nc.fetch_negatives(ga, customer_id)
    return keyword_flags(proposed, nc.fetch_keywords(ga, customer_id, None), negatives, names)


def scope_to_prefix(recs: list[dict], prefix: str) -> list[dict]:
    """Zdieľaný účet (campaign_prefix): len odporúčania s kampaňou klienta. Odporúčanie len cudzích kampaní vypadne,
    pri spoločnom ostanú kampane klienta a značka „mixed“ (odhad a nárast skóre sú za všetky jeho kampane).
    Odporúčanie bez kampane platí pre celý účet, nie pre klienta: značka „account“."""
    out = []
    for r in recs:
        if not r["campaign_ids"]:
            out.append({**r, "scope": "account"})
            continue
        own = [(i, n) for i, n in zip(r["campaign_ids"], r["campaigns"]) if n.startswith(prefix)]
        if own:
            out.append({**r, "campaign_ids": [i for i, _ in own], "campaigns": [n for _, n in own],
                        "scope": "mixed" if len(own) < len(r["campaign_ids"]) else None})
    return out


def prepare(recs: list[dict], campaigns: dict[str, dict], by_type: dict[str, float],
            by_campaign: dict[tuple[str, str], float], prefix: str | None, breakeven: float | None,
            currency: str, performance: dict[str, dict] | None = None) -> tuple[list[dict], float]:
    """Nárast skóre, obmedzenie na kampane klienta a zaradenie. Nárast sa delí medzi všetky odporúčania účtu ešte
    pred obmedzením, inak by klient v zdieľanom účte dostal body aj za cudzie odporúčania toho istého typu.
    Vracia (zaradené odporúčania, body typov mimo zoznamu)."""
    unlisted = attach_uplift(recs, by_type, by_campaign)
    if prefix:
        recs = scope_to_prefix(recs, prefix)
    performance = performance or {}
    return [classify(r, campaigns.get(r["campaign_ids"][0]) if r["campaign_ids"] else None, breakeven, currency,
                     performance.get(r["campaign_ids"][0]) if r["campaign_ids"] else None)
            for r in recs], unlisted


def review_account(account: dict, ga) -> dict:
    """Načíta a zaradí odporúčania jedného účtu. Pri campaign_prefix len kampane klienta, skóre a predplatné sú
    za celý účet (report to uvedie)."""
    customer_id = account["customer_id"]
    head = next(iter(ga.search(customer_id=customer_id, query="""
            SELECT customer.optimization_score, customer.currency_code FROM customer"""))).customer
    campaigns = fetch_campaigns(ga, customer_id)
    recs, dismissed = fetch_recommendations(ga, customer_id, campaigns)
    has_budget = any(r["type"] in BUDGET_TYPES for r in recs)
    classified, unlisted = prepare(recs, campaigns, *fetch_uplift(ga, customer_id, campaigns),
                                   account.get("campaign_prefix"), account_breakeven(account), head.currency_code,
                                   fetch_performance(ga, customer_id) if has_budget else None)
    notes = []
    try:
        keywords = fetch_keyword_flags(ga, customer_id, classified, campaigns)
    except Exception as exc:       # doplnok, nesmie zhodiť celý report
        keywords, _ = [], notes.append(f"navrhované slová sa nepodarilo posúdiť: {str(exc)[:120]}")
    try:
        changes = fetch_rec_changes(ga, customer_id, campaigns, account.get("campaign_prefix"))
    except Exception as exc:
        changes = None
        notes.append(f"zmeny z odporúčaní sa nepodarilo načítať: {str(exc)[:120]}")
    return {"score": head.optimization_score, "currency": head.currency_code, "recs": classified, "unlisted": unlisted,
            "dismissed": dismissed, "auto_apply": fetch_auto_apply(ga, customer_id),
            "keywords": keywords, "changes": changes, "notes": notes}


# ---------- výpis ----------

def score_text(score: float) -> str:
    return f"{sk_num(score * 100, 1)} %" if score else "Google neuvádza"


SCOPE_NOTE = {"account": " (celý zdieľaný účet)", "mixed": " (aj kampane iných klientov, odhad a body za všetky)"}


def print_section(title: str, rows: list[dict], currency: str) -> None:
    print(f"\n## {title}\n")
    if not rows:
        print("Žiadne.")
        return
    print("| Odporúčanie | Kampane | Nárast skóre | Odhad Googlu za týždeň | Prečo | Ďalší krok |\n|---|---|---:|---|---|---|")
    for r in rows:
        label = r["label"]
        if r["budget_new"] is not None and r["type"] in BUDGET_TYPES:
            label += f": {sk_num(r['budget_now'])} → {sk_num(r['budget_new'])} {currency}/deň"
        label += SCOPE_NOTE.get(r.get("scope"), "")
        print(f"| {cell(label)} | {campaigns_text(r['campaigns'])} | {sk_num(r['uplift'], 1)} b. "
              f"| {estimate_text(r['delta'], currency)} | {cell(r['why'])} | {cell(r['step'])} |")


def report(account: dict, result: dict) -> None:
    """Report jedného účtu."""
    counts = Counter(r["verdict"] for r in result["recs"])
    print(f"# {account['name']}: odporúčania Google Ads, {date.today().isoformat()}\n")
    print(f"**Skóre optimalizácie:** {score_text(result['score'])} · **Aktívnych odporúčaní:** {len(result['recs'])} "
          f"(riešiť hneď {counts[CRITICAL]}, posúdiť {counts[REVIEW]}, odmietnuť {counts[DISMISS]}) "
          f"· **Už odmietnutých:** {result['dismissed']}")
    prefix = account.get("campaign_prefix")
    if prefix:
        print(f"\n**Zdieľaný účet:** odporúčania len pre kampane „{prefix}…“. Skóre optimalizácie, už odmietnuté, "
              "odporúčania bez kampane, typy mimo zoznamu a automatické používanie sú za celý účet, nie za klienta.")
    print(f"\n**Skóre po odmietnutí skupiny 3:** {projection_text(result['score'], uplift_of(result['recs'], DISMISS))}"
          + (" (skóre celého účtu)" if prefix else "") + ". "
          "Je to horná hranica: Google uvádza nárast pri uplatnení odporúčania, pri odmietnutí len to, že sa skóre zmení.")
    print("\nSkóre hodnotí nastavenie účtu podľa odporúčaní Googlu, nie výsledky kampaní. Odhady sú predikcie Googlu bez záruky.")
    titles = {CRITICAL: "1. Riešiť hneď", REVIEW: "2. Posúdiť", DISMISS: "3. Navrhnuté odmietnuť"}
    for verdict in VERDICTS:
        rows = group_rows([r for r in result["recs"] if r["verdict"] == verdict])
        print_section(titles[verdict], rows, result["currency"])
        if verdict == REVIEW:
            print_keywords(result.get("keywords") or [])
    if round(result["unlisted"], 1) > 0:
        print(f"\nĎalších {sk_num(result['unlisted'], 1)} b. skóre patrí typom, ktoré API v zozname odporúčaní nevrátilo. "
              "Nájdeš ich len v rozhraní, v odhade nie sú.")
    print("\n## 4. Automatické používanie odporúčaní\n")
    if result["auto_apply"]:
        print("⚠️ Zapnuté: " + ", ".join(result["auto_apply"]) + ". Každé zapnuté predplatné je nález (audit, krok 8.2).")
    else:
        print("Vypnuté, Google odporúčania sám neuplatňuje.")
    print_changes(account, result.get("changes"))
    for note in result.get("notes") or []:
        print(f"\nPoznámka: {note}")


def print_keywords(keywords: list[dict]) -> None:
    """Navrhované slová z odporúčaní s príznakmi. Rozhodnutie patrí keyword researchu."""
    if not keywords:
        return
    flagged = sum(1 for k in keywords if k["flags"])
    print(f"\n**Navrhované kľúčové slová ({len(keywords)}, s príznakom {flagged}).** Slovo s príznakom nepridávaj bez "
          "kontroly; o ostatných rozhodne keyword research (dopyty, hľadanosť, zhoda).\n")
    print("| Slovo | Zhoda | Kampaň | Príznak |\n|---|---|---|---|")
    ordered = sorted(keywords, key=lambda k: (not k["flags"], k["campaign"], k["text"]))
    for k in ordered[:MAX_KEYWORDS_SHOWN]:
        print(f"| {cell(k['text'])} | {k['match'].lower()} | {cell(k['campaign']) or '—'} "
              f"| {cell('; '.join(k['flags'])) or '—'} |")
    if len(ordered) > MAX_KEYWORDS_SHOWN:
        print(f"\n… a ďalších {len(ordered) - MAX_KEYWORDS_SHOWN} slov bez výpisu.")


def print_changes(account: dict, changes: list[dict] | None) -> None:
    """Sekcia 5: čo odporúčania v účte už zmenili."""
    print(f"\n## 5. Čo odporúčania už zmenili ({CHANGE_DAYS} dní)\n")
    if changes is None:
        print("Nepodarilo sa načítať.")
        return
    if not changes:
        print("Žiadna zmena z použitého odporúčania ani z automatického používania.")
        return
    rows = summarize_changes(changes)
    print("| Deň | Kampaň | Zdroj | Čo | Počet | Polia |\n|---|---|---|---|---:|---|")
    for r in rows[:MAX_CHANGES_SHOWN]:
        what = f"{RESOURCE_LABELS.get(r['resource'], r['resource'].lower())}: {OPERATION_LABELS.get(r['operation'], r['operation'].lower())}"
        print(f"| {r['date']} | {cell(r['campaign'])} | {r['client']} | {what} | {r['count']} "
              f"| {cell(', '.join(r['fields'][:6])) or '—'} |")
    if len(rows) > MAX_CHANGES_SHOWN:
        print(f"\n… a ďalších {len(rows) - MAX_CHANGES_SHOWN} riadkov bez výpisu.")
    client = account.get("client") or "<klient>"
    print(f"\nZmenu od autora „automatické používanie“ sme neschvaľovali: over ju a predplatné vypni (sekcia 4). "
          f"Čo po zmene nasledovalo: `python3 scripts/change_impact.py --client {client} "
          '--change "YYYY-MM-DD:<kampaň>:<popis>"`.')


def summary(results: list[tuple[dict, dict | None]]) -> None:
    """Prehľad za všetky účty."""
    print(f"# Odporúčania Google Ads po účtoch, {date.today().isoformat()}\n")
    print("| Účet | Skóre | Skóre po odmietnutí (najviac) | Riešiť hneď | Posúdiť | Odmietnuť | Automatické používanie |\n"
          "|---|---:|---:|---:|---:|---:|---|")
    for account, result in results:
        if result is None:
            print(f"| {cell(account['name'])} | nepodarilo sa skontrolovať | | | | | |")
            continue
        counts = Counter(r["verdict"] for r in result["recs"])
        auto = f"⚠️ {len(result['auto_apply'])} zapnuté" if result["auto_apply"] else "vypnuté"
        after = projected_score(result["score"], uplift_of(result["recs"], DISMISS))
        after_text = "—" if after is None else f"~{sk_num(after, 1)} %"
        shared = " (celý účet)" if account.get("campaign_prefix") else ""
        print(f"| {cell(account['name'])} | {score_text(result['score'])}{shared} | {after_text} | {counts[CRITICAL]} "
              f"| {counts[REVIEW]} | {counts[DISMISS]} | {auto} |")
    urgent = [(a, r) for a, res in results if res for r in group_rows([x for x in res["recs"] if x["verdict"] == CRITICAL])]
    if urgent:
        print("\n**Riešiť hneď:**\n")
        for account, r in urgent:
            print(f"- {account['name']}: {r['label']} ({r['why']}), ďalší krok {r['step']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Odporúčania Google Ads: čo riešiť, posúdiť a odmietnuť")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--client")
    target.add_argument("--customer-id")
    target.add_argument("--all", action="store_true")
    parser.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID", DEFAULT_LOGIN))
    args = parser.parse_args()

    if args.customer_id:
        accounts = [{"client": args.customer_id, "name": args.customer_id, "customer_id": args.customer_id.replace("-", ""),
                     "login_customer_id": args.login_customer_id}]
    else:
        accounts = load_accounts()
        if args.client:
            accounts = [a for a in accounts if a["client"] == args.client]
            if not accounts:
                print(f"Klient {args.client} nie je v operations/daily-check-config.json, použi --customer-id.")
                return 1

    results, failed = [], 0
    for account in accounts:
        try:
            ga = build_client(account.get("login_customer_id", DEFAULT_LOGIN)).get_service("GoogleAdsService")
            results.append((account, review_account(account, ga)))
        except Exception as exc:      # pri --all nesmie jeden účet zastaviť ostatné
            failed += 1
            results.append((account, None))
            print(f"{account['name']}: nepodarilo sa skontrolovať: {str(exc)[:200]}", file=sys.stderr)
    if args.all:
        summary(results)
    elif results[0][1] is not None:
        report(*results[0])
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

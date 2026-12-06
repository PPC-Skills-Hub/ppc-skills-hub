#!/usr/bin/env python3
"""
Display, YouTube a Demand Gen: umiestnenia, vylúčenia, reklamy, publiká, video a kanály (Google Ads)
===================================================================================================

ÚČEL
    Prečíta, kde reklamy Display, Video a Demand Gen naozaj bežali a čo každé umiestnenie a video vrátilo,
    a spočíta podklady pre `/display-video-review`. Skript počíta, výklad je v
    `operations/playbooks/display-video-review-skill.md`. Výstup:

      0. ROZSAH A MERANIE — kampane v rozsahu, ich podiel na nákladoch účtu, cieľ kampane (konverzie, alebo
         dosah a návštevnosť), meradlo ceny za konverziu a odkiaľ je, view-through konverzie zvlášť, či
         v účte meranie za okno niečo zaznamenalo.
      1. UMIESTNENIA — weby, aplikácie a YouTube s nákladmi (`group_placement_view`): na vylúčenie (náklady bez
         konverzie od 3× ceny za konverziu, omylom kliknuté), na sledovanie (od 1×), dlhý chvost, súhrn po
         type umiestnenia, aplikácie oproti webom, zoznam na vloženie do vylúčení a najdrahšie videá YouTube.
      2. VYLÚČENIA — po kampaniach na všetkých úrovniach (kampaň, zoznam, účet), zoznamy, ktoré nikde neplatia.
      3. DISPLAY — reklamy (zamietnuté a zapnuté, jediná reklama v skupine, staré formáty), publiká po skupinách
         a čo z nich minulo, optimalizované cielenie.
      4. YOUTUBE — miera zhliadnutia a štvrtiny videa po reklamách v rámci kampane a toho istého formátu
         (in-stream, in-feed, Shorts, bumper), kde ľudia odchádzajú, partneri videa oproti YouTube.
      5. DEMAND GEN — rozpočet oproti cieľu, objem konverzií oproti prahu, cena za konverziu, kanály po
         skupinách oproti tomu, kde prišli konverzie, počty podkladov v reklamách, publiká, zamietnutia.
         Únava kreatívy: denná krivka CTR a miery konverzie každej zapnutej reklamy za 90 dní, deň, od ktorého
         je miera trvalo aspoň o 20 % pod vrcholom (detekcia bodov zmeny PELT, stat_models.py), a porovnanie
         s ostatnými reklamami kampane (pokles všetkých naraz nie je únava jednej kreatívy).
         Automatika podkladov po reklamách (API v26.2): čo Google smie z podkladov sám vyrábať (text cez obrázok
         a video, animácie, videá z obrázkov, kratšie a zvislé verzie videa), s upozornením na generované videá.
      6. SEARCH S OBSAHOVOU SIEŤOU — vyhľadávacie kampane s rozšírením do Displayu a čo tam minuli.
      Na začiatku skórekarta (✅ / ⚠️ / ❌ / ❓ neznáme / — nehodnotené) a najväčšie opravy podľa peňazí.

    Skript LEN ČÍTA a v účte nič nemení. Vylúčenia, pozastavenie reklám a nastavenie sietí navrhuje
    Claude podľa playbooku, zapisuje sa až po schválení (`scripts/ads_write.py`).

POUŽITIE
    python3 scripts/display_video_review.py --client svetloshop_hu
    python3 scripts/display_video_review.py --client pekarex --days 60
    python3 scripts/display_video_review.py --client svetloshop --goal-cpa 25
    python3 scripts/display_video_review.py --customer-id 1234567890 --login-customer-id 1234567890

    --client / --customer-id   účet z konfigurácie / mimo nej (+ --login-customer-id)
    --days                     okno do včerajška (default 30)
    --goal-cpa / --goal-roas   cieľ z briefu pre kampane bez vlastného cieľa (inak cena za konverziu účtu)
    --goal                     auto | conv | awareness: ako hodnotiť kampane na kliky (Ručná CPC, Max. kliknutia);
                               auto = podľa poľa `metric` účtu (bez neho dosah a návštevnosť)
    --json                     uložiť výsledok aj strojovo

OBMEDZENIA
    - Vylúčenia, publiká a nastavenia kanálov sú dnešný stav, metriky sú za okno. Umiestnenie vylúčené počas
      okna sa ukáže s nákladmi a príznakom „už vylúčené“.
    - Prahy 3× (vylúčiť) a 1× (sledovať) cena za konverziu: pri 1× ostane aj dobré umiestnenie bez konverzie
      náhodou v ~37 % prípadov, pri 3× v ~5 % (pravidlo výdavkov z core-ppc-reasoning.md).
    - Video reklamy sa porovnávajú len v rámci kampane a formátu (`segments.ad_format_type`): Shorts či in-feed
      majú mieru zhliadnutia rádovo inú ako in-stream (Pekarex 10/2026: 13–15 % oproti 2,9 % v jednej kampani).
    - Rozpočet Demand Gen: Google uvádza 10× (príručka výkonu), 15× (pomocník, API) aj 20× (riešenie nízkeho
      rozpočtu) cieľovej ceny za konverziu. Skript hlási pod 10× a do výsledku sekcie to nepočíta: náš Demand Gen
      skill na SK/CZ pripúšťa štart s 15–20 €/deň.
    - Pracovné prahy (omylom kliknuté 5 % CTR a 5 klikov, aplikácie 20 % klikov a 3× CTR webov, partneri videa
      20 % nákladov, slabá reklama pod 70 % miery skupiny, skóre umiestnení 5 / 15 %) sú orientačné a nemajú
      overenie na našich objemoch.

    - Únava kreatívy hovorí, odkedy je miera nižšia, nie prečo. Okno je vždy 90 dní bez ohľadu na --days. CTR sa
      hodnotí od 100 klikov, miera konverzie od 30 konverzií bez mäkkých akcií (pri SK/CZ objemoch ju väčšina
      reklám nedosiahne a ostane nehodnotená). Prahy PELT (úsek aspoň 7 dní, pokuta 3 × ln dní, pokles 20 %) sú
      pracovné, bez kalibrácie; do výsledku sekcie 5 sa nález nepočíta.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import date, timedelta

from budget_advisor import SOFT_CATEGORIES, build_client, cell, sk_num, soft_by, subtract_soft   # rovnaký priečinok
from pmax_review import host, placement_flag                        # rovnaký priečinok
from search_structure import load_accounts                          # rovnaký priečinok
import stat_models                                                  # rovnaký priečinok
import target_age                                                   # rovnaký priečinok

IN_SCOPE = ("DISPLAY", "VIDEO", "DEMAND_GEN")
CONV_STRATEGIES = {"MAXIMIZE_CONVERSIONS", "MAXIMIZE_CONVERSION_VALUE", "TARGET_CPA", "TARGET_ROAS"}
VALUE_STRATEGIES = {"MAXIMIZE_CONVERSION_VALUE", "TARGET_ROAS"}
AWARENESS_STRATEGIES = {"TARGET_CPM", "MANUAL_CPM", "MANUAL_CPV", "TARGET_CPV", "TARGET_IMPRESSION_SHARE",
                        "TARGET_FREQUENCY"}
CLICK_STRATEGIES = {"MANUAL_CPC", "TARGET_SPEND", "ENHANCED_CPC"}   # cieľ podľa účtu (--goal, pole metric)

EXCLUDE_SPEND = 3.0         # bez konverzie od 3× ceny za konverziu = vylúčiť (náhodou len ~5 %)
WATCH_SPEND = 1.0           # bez konverzie od 1× = sledovať, nevylučovať (náhodou ~37 %)
ACCIDENTAL_CTR = 0.05       # CTR od 5 % bez konverzie = omylom kliknuté (hry, appky, Shorts)
ACCIDENTAL_CLICKS = 5       # a aspoň 5 klikov (pri 2 klikoch je CTR náhoda)
PLACEMENT_WARN, PLACEMENT_FAIL = 0.05, 0.15   # podiel nákladov na vylúčenie z nákladov umiestnení
APP_CLICK_SHARE = 0.20      # aplikácie aspoň 20 % klikov bez konverzie
APP_CTR_RATIO = 3.0         # a CTR aplikácií aspoň 3× CTR webov
TOP_PLACEMENTS = 15         # koľko najdrahších umiestnení vypísať pri kampani na dosah
TOP_VIDEOS = 10
# Vlastnosti Googlu: vylúčenie umiestnenia ich nerieši (kanály Demand Gen, siete kampane), nikdy na zoznam.
GOOGLE_HOSTS = {"youtube.com", "m.youtube.com", "discover.google.com", "mail.google.com", "gmail.com",
                "google.com", "news.google.com"}

WEAK_VIEW_RATE = 0.70       # reklama pod 70 % miery zhliadnutia svojej skupiny (kampaň × formát) = slabá
WEAK_MIN_IMPRESSIONS = 1000
VIDEO_WARN, VIDEO_FAIL = 0.25, 0.50   # podiel nákladov slabých reklám z nákladov videa
PARTNER_SHARE = 0.20        # partneri videa aspoň 20 % nákladov kampane
PARTNER_VIEW_RATE = 0.70    # a miera zhliadnutia pod 70 % YouTube
NO_VIEW_FORMATS = {"BUMPER", "INSTREAM_NON_SKIPPABLE"}   # bez zhliadnutí TrueView, hodnotí sa dopozeranie

DG_BUDGET_MULT = 10         # denný rozpočet aspoň 10× cieľová cena za konverziu (Google: 10–20×)
CONV_THRESHOLD = {"cpa": 30, "roas": 50}   # prah Smart Biddingu, bidding-strategy-selector-skill.md
DG_CPA_WARN = 1.5           # cena za konverziu nad 1,5× cieľ
SEARCH_CONTENT_WORSE = 2.0  # obsahová sieť v Searchi s cenou za konverziu nad 2× vyhľadávanie

# Automatika podkladov na reklame Demand Gen (ad_group_ad_asset_automation_settings). Názvy pre výstup;
# AUTOMATION_WARN = to, čo náš Demand Gen skill neodporúča alebo mení vzhľad videa bez schválenia klientom.
AUTOMATION_NAMES = {
    "GENERATE_DESIGN_VERSIONS_FOR_IMAGES": "adaptívne rozloženia (text cez obrázok)",
    "GENERATE_ANIMATED_IMAGES_FROM_OTHER_ASSETS": "animované obrázky",
    "GENERATE_VIDEOS_FROM_OTHER_ASSETS": "videá poskladané z obrázkov",
    "GENERATE_VERTICAL_YOUTUBE_VIDEOS": "zvislé verzie videa",
    "GENERATE_SHORTER_YOUTUBE_VIDEOS": "kratšie verzie videa",
    "GENERATE_ENHANCED_YOUTUBE_VIDEOS": "vylepšené verzie videa",
    "GENERATE_LANDING_PAGE_PREVIEW": "náhľad vstupnej stránky",
    "GENERATE_LANDING_PAGE_TEXT": "texty zo vstupnej stránky",
    "OVERLAY_TEXT_ON_VIDEOS": "text cez video",
    "TEXT_ASSET_AUTOMATION": "automaticky tvorené texty",
}
AUTOMATION_WARN = {"GENERATE_VIDEOS_FROM_OTHER_ASSETS", "OVERLAY_TEXT_ON_VIDEOS"}

FATIGUE_DAYS = 90           # okno únavy kreatívy, nezávislé od --days (30 dní je na zlom málo)
FATIGUE_MIN_CLICKS = 100    # CTR reklamy sa hodnotí od 100 klikov za okno
FATIGUE_MIN_CONV = 30       # miera konverzie od 30 konverzií bez mäkkých akcií
FATIGUE_SAME_DAYS = 7       # pokles ostatných reklám kampane do 7 dní od poklesu reklamy = spoločná príčina

FORMAT_NAMES = {"INSTREAM_SKIPPABLE": "in-stream preskočiteľná", "INSTREAM_NON_SKIPPABLE": "in-stream nepreskočiteľná",
                "INFEED": "in-feed", "BUMPER": "bumper", "SHORTS": "Shorts", "OUTSTREAM": "outstream",
                "UNKNOWN": "obrázok / iný", "UNSPECIFIED": "neuvedený"}
CHANNEL_NETWORKS = {"youtube_in_feed": "YOUTUBE", "youtube_in_stream": "YOUTUBE", "youtube_shorts": "YOUTUBE",
                    "discover": "DISCOVER", "gmail": "GMAIL", "display": "CONTENT"}
# Responzívna reklama skladá kombinácie sama: jedna v skupine je v poriadku (ako jedna RSA, ppc-audit krok 5).
RESPONSIVE_ADS = {"RESPONSIVE_DISPLAY_AD"}
LEGACY_ADS = {"LEGACY_RESPONSIVE_DISPLAY_AD", "LEGACY_APP_INSTALL_AD", "TEXT_AD", "EXPANDED_TEXT_AD"}
STRATEGY_NAMES = {"TARGET_ROAS": "tROAS", "MAXIMIZE_CONVERSION_VALUE": "Max. hodnota", "TARGET_CPA": "tCPA",
                  "MAXIMIZE_CONVERSIONS": "Max. konverzie", "TARGET_SPEND": "Max. kliknutia", "MANUAL_CPC": "Ručná CPC",
                  "MANUAL_CPM": "Ručná CPM", "TARGET_CPV": "Cieľová CPV", "TARGET_CPM": "Cieľová CPM",
                  "MANUAL_CPV": "Ručná CPV", "ENHANCED_CPC": "Vylepšená CPC"}
MARK = {"pass": "✅", "warn": "⚠️", "fail": "❌", "unknown": "❓ neznáme", "na": "— nehodnotené", "info": "ℹ️"}
RANK = {"na": 0, "pass": 1, "unknown": 2, "warn": 3, "fail": 4}


def blank() -> dict:
    return {"cost": 0.0, "conv": 0.0, "value": 0.0, "clicks": 0, "impressions": 0, "views": 0, "vtc": 0, "soft": 0.0}


def add(target: dict, m) -> None:
    target["cost"] += m.cost_micros / 1e6
    target["conv"] += m.conversions
    target["value"] += m.conversions_value
    target["clicks"] += m.clicks
    target["impressions"] += m.impressions


def worst(*results: str) -> str:
    return max(results, key=lambda r: RANK[r]) if results else "na"


def campaign_goal(strategy: str, account_metric: str | None, override: str = "auto") -> str:
    """'conv' = hodnotí sa cez konverzie, 'awareness' = dosah a návštevnosť (bez ceny za konverziu)."""
    if strategy in CONV_STRATEGIES:
        return "conv"
    if strategy in AWARENESS_STRATEGIES:
        return "awareness"
    if override in ("conv", "awareness"):
        return override
    return "conv" if account_metric in ("value", "conv") else "awareness"


def clicks_paid(strategy: str, goal: str) -> bool:
    """Platí sa za klik? Pri CPM a CPV omylom kliknuté nič navyše nestoja."""
    return goal == "conv" or strategy in CLICK_STRATEGIES


def reference_cpa(c: dict, goal_cpa: float | None, goal_roas: float | None, account: dict) -> tuple[float | None, str]:
    """Cena za konverziu, ku ktorej sa merajú umiestnenia a kampaň. Poradie: cieľ kampane, cieľ z briefu,
    cieľ ROAS prepočítaný cez priemernú hodnotu konverzie účtu, cena za konverziu účtu za okno."""
    aov = account["value"] / account["conv"] if account["conv"] else None
    if c.get("tcpa"):
        return c["tcpa"], "tCPA kampane"
    if goal_cpa:
        return goal_cpa, "brief (--goal-cpa)"
    roas = c.get("troas") or goal_roas
    if roas and aov:
        return aov / roas, ("tROAS kampane" if c.get("troas") else "brief (--goal-roas)") + " × hodnota konverzie účtu"
    if account["conv"]:
        return account["cost"] / account["conv"], "cena za konverziu účtu za okno"
    return None, "účet za okno nemá konverzie"


def classify_placement(p: dict, ref_cpa: float | None, goal: str, paid_clicks: bool) -> str:
    """'protect' | 'google' | 'exclude_spend' | 'exclude_clicks' | 'watch' | 'tail'."""
    if p["conv"] > 0:
        return "protect"
    if p["type"] == "GOOGLE_PRODUCTS" or (p["type"] == "WEBSITE" and host(p["url"]) in GOOGLE_HOSTS):
        return "google"
    if goal == "conv" and ref_cpa and p["cost"] >= EXCLUDE_SPEND * ref_cpa:
        return "exclude_spend"
    ctr = p["clicks"] / p["impressions"] if p["impressions"] else 0.0
    # Na YouTube robí omylom kliky formát (Shorts, in-feed), nie kanál: hodnotí sa súhrn typu (type_finding).
    if (paid_clicks and p["type"] in ("WEBSITE", "MOBILE_APPLICATION") and p["clicks"] >= ACCIDENTAL_CLICKS
            and ctr >= ACCIDENTAL_CTR):
        return "exclude_clicks"
    if goal == "conv" and ref_cpa and p["cost"] >= WATCH_SPEND * ref_cpa:
        return "watch"
    return "tail"


def exclusion_entry(p: dict) -> str:
    """Riadok do zoznamu vylúčení v rozhraní: doména, mobileapp::…, alebo adresa kanála či videa."""
    if p["type"] == "MOBILE_APPLICATION":
        raw = p["placement"] or p["url"]
        return raw if raw.startswith("mobileapp::") else f"mobileapp::{raw}"
    if p["type"] == "WEBSITE":
        return host(p["url"] or p["placement"])
    return p["url"] or p["placement"]


def covers(entry: str, p: dict) -> bool:
    """Zasiahne riadok zoznamu vylúčení toto umiestnenie? Vylúčená doména platí aj pre subdomény."""
    other = exclusion_entry(p)
    return other == entry or (p["type"] == "WEBSITE" and "/" not in entry and other.endswith("." + entry))


def split_exclusions(exclude: list[dict], placements: list[dict]) -> tuple[list[str], list[dict]]:
    """Spoločný zoznam a konflikty (audit 5. 11. 2026, nález 2).

    Umiestnenia sa hodnotia po kampaniach, zoznam vylúčení ich však spája. Riadok, ktorý by zasiahol umiestnenie
    s konverziou v inej kampani rozsahu (alebo jeho subdoménu s konverziou), do spoločného zoznamu nejde: vylúčiť sa dá
    len v kampaniach, kde je na vylúčenie a nič, čo by zasiahol, tam nekonvertuje (campaign_ok). Vracia (spoločný zoznam
    podľa nákladov, konflikty [{entry, exclude: [riadky], protect: [riadky], campaign_ok: [id kampaní]}])."""
    protected = [p for p in placements if p.get("cls") == "protect"]
    shared, conflicts = [], {}
    for p in sorted(exclude, key=lambda p: -p["cost"]):
        entry = exclusion_entry(p)
        hits = [q for q in protected if covers(entry, q)]
        if hits:
            c = conflicts.setdefault(entry, {"entry": entry, "exclude": [], "protect": [], "campaign_ok": []})
            c["exclude"].append(p)
            c["protect"] += [q for q in hits if q not in c["protect"]]
        elif entry not in shared:
            shared.append(entry)
    for c in conflicts.values():
        risky = {q["campaign_id"] for q in c["protect"]}
        c["campaign_ok"] = list(dict.fromkeys(p["campaign_id"] for p in c["exclude"] if p["campaign_id"] not in risky))
    return [e for e in shared if e not in conflicts], list(conflicts.values())


def placement_score(exclude_cost: float, placement_cost: float) -> str:
    if not placement_cost:
        return "na"
    share = exclude_cost / placement_cost
    return "fail" if share > PLACEMENT_FAIL else "warn" if share > PLACEMENT_WARN else "pass"


def type_finding(by_type: dict, kind: str = "MOBILE_APPLICATION", judge_conv: bool = True) -> dict | None:
    """Typ umiestnenia (aplikácie, YouTube kanály) s aspoň 20 % klikov a CTR aspoň 3× weby. Pri kampani na
    konverzie len bez konverzie; pri kampani na dosah a kliky bez ohľadu na konverzie (overiť kvalitu v GA4)."""
    apps, web = by_type.get(kind), by_type.get("WEBSITE")
    clicks = sum(m["clicks"] for m in by_type.values())
    if not apps or not web or not clicks or (judge_conv and apps["conv"] > 0):
        return None
    app_ctr = apps["clicks"] / apps["impressions"] if apps["impressions"] else 0.0
    web_ctr = web["clicks"] / web["impressions"] if web["impressions"] else 0.0
    share = apps["clicks"] / clicks
    ratio = app_ctr / web_ctr if web_ctr else None
    return {"kind": kind, "share": share, "app_ctr": app_ctr, "web_ctr": web_ctr, "ratio": ratio,
            "cost": apps["cost"], "conv": apps["conv"],
            "flag": share >= APP_CLICK_SHARE and ratio is not None and ratio >= APP_CTR_RATIO}


def view_rate(rows: list[dict]) -> float | None:
    """Σ zhliadnutí ÷ Σ zobrazení cez reklamy so zhliadnutiami; nikdy priemer mier."""
    with_views = [r for r in rows if r["views"]]
    impr = sum(r["impressions"] for r in with_views)
    return sum(r["views"] for r in with_views) / impr if impr else None


def completion_rate(rows: list[dict]) -> float | None:
    impr = sum(r["impressions"] for r in rows)
    return sum(r["q"][3] * r["impressions"] for r in rows) / impr if impr else None


def weak_ads(rows: list[dict]) -> list[dict]:
    """rows: reklamy jednej kampane v jednom formáte. Slabá = 1 000+ zobrazení a miera pod 70 % skupiny.
    Formáty bez zhliadnutí (bumper, nepreskočiteľná) sa merajú dopozeraním (p100)."""
    if len(rows) < 2:
        return []
    no_views = rows[0]["format"] in NO_VIEW_FORMATS or not any(r["views"] for r in rows)
    base = completion_rate(rows) if no_views else view_rate(rows)
    if not base:
        return []
    out = []
    for r in rows:
        if r["impressions"] < WEAK_MIN_IMPRESSIONS:
            continue
        own = r["q"][3] if no_views else (r["views"] / r["impressions"] if r["impressions"] else 0.0)
        if own < WEAK_VIEW_RATE * base:
            out.append({**r, "own": own, "base": base, "measure": "dopozeranie" if no_views else "miera zhliadnutia"})
    return out


def biggest_drop(q: tuple[float, float, float, float]) -> tuple[str, float]:
    """Najväčší pokles medzi štartom (100 %), p25, p50, p75 a p100."""
    points = (1.0,) + tuple(q)
    labels = ("začiatok → 25 %", "25 → 50 %", "50 → 75 %", "75 → 100 %")
    drops = [points[i] - points[i + 1] for i in range(4)]
    i = max(range(4), key=lambda k: drops[k])
    return labels[i], drops[i]


def partner_finding(nets: dict) -> dict | None:
    """Partneri videa (CONTENT) oproti YouTube v jednej video kampani."""
    yt, partners = nets.get("YOUTUBE"), nets.get("CONTENT")
    cost = sum(m["cost"] for m in nets.values())
    if not partners or not cost:
        return None
    yt_vr = yt["views"] / yt["impressions"] if yt and yt["impressions"] else None
    p_vr = partners["views"] / partners["impressions"] if partners["impressions"] else None
    share = partners["cost"] / cost
    flag = share >= PARTNER_SHARE and yt_vr and p_vr is not None and p_vr < PARTNER_VIEW_RATE * yt_vr
    return {"share": share, "yt_vr": yt_vr, "p_vr": p_vr, "cost": partners["cost"], "flag": bool(flag)}


def allowed_networks(strategy: str, selected: dict[str, bool]) -> set[str] | None:
    """Siete, kam smie skupina Demand Gen. None = všetky kanály."""
    if strategy == "ALL_CHANNELS":
        return None
    if strategy == "ALL_OWNED_AND_OPERATED_CHANNELS":
        return {"YOUTUBE", "DISCOVER", "GMAIL"}
    nets = {CHANNEL_NETWORKS[k] for k, on in selected.items() if on and k in CHANNEL_NETWORKS}
    return nets or None      # nič vybrané = skupina bez obmedzenia (stav pred kanálmi)


def channel_gap(allowed: set[str] | None, conv_by_network: dict[str, float]) -> list[str]:
    """Siete, kde kampaň dostala konverzie, a skupina tam nesmie."""
    if allowed is None:
        return []
    return sorted(n for n, conv in conv_by_network.items() if conv > 0 and n not in allowed)


def creative_flags(ad: dict) -> list[str]:
    """Doplniť (nie chyba): multi-asset bez štvorca či formátu na výšku alebo s jedným nadpisom, video s jedným videom."""
    flags = []
    if ad["type"] == "DEMAND_GEN_MULTI_ASSET_AD":
        if not ad["square"]:
            flags.append("bez štvorcového obrázka")
        if not ad["portrait"]:
            flags.append("bez obrázka na výšku")
        if ad["headlines"] <= 1:
            flags.append("jeden nadpis")
    elif ad["type"] == "DEMAND_GEN_VIDEO_RESPONSIVE_AD" and ad["videos"] <= 1:
        flags.append("jedno video")
    return flags


def budget_check(daily_budget: float | None, target: float | None, own_cpa: float | None) -> dict | None:
    """Denný rozpočet oproti cieľovej cene za konverziu (bez cieľa oproti vlastnej, ako odhad)."""
    base, estimate = (target, False) if target else (own_cpa, True)
    if not daily_budget or not base:
        return None
    mult = daily_budget / base
    return {"mult": mult, "estimate": estimate, "flag": mult < DG_BUDGET_MULT}


def dg_result(m: dict, ref_cpa: float | None, target: float | None, goal: str, threshold: int,
              disapproved: int, young: bool = False, conv_30: float | None = None,
              own_target: bool = False) -> tuple[str, list[str]]:
    """Výsledok kampane Demand Gen bez rozpočtu (ten je len informácia).

    Prah 30 / 50 je mesačný: porovnáva sa so skutočnými posledným 30 dňami bez mäkkých akcií (conv_30), nie s oknom
    reportu (--days 90 by dalo 60 konverzií „nad prahom“ pri 20 mesačne; audit 5. 11. 2026, nález 6). Kampaň s vlastným
    cieľom pod prahom dostane poznámku na posúdenie, nie pokyn cieľ zrušiť (bidding-strategy-selector-skill.md)."""
    notes, res = [], "pass"
    if disapproved:
        res = "fail"
        notes.append(f"zamietnuté a zapnuté reklamy: {disapproved}")
    if goal != "conv":
        return res, notes
    if ref_cpa and m["conv"] == 0 and m["cost"] >= EXCLUDE_SPEND * ref_cpa:
        res = "fail"
        notes.append(f"bez konverzie pri {m['cost'] / ref_cpa:.1f}× cene za konverziu")
    elif target and m["conv"] and m["cost"] / m["conv"] > DG_CPA_WARN * target:
        res = worst(res, "warn")
        notes.append(f"cena za konverziu {m['cost'] / m['conv'] / target:.1f}× cieľ")
    volume = m["conv"] if conv_30 is None else conv_30
    where = "za okno" if conv_30 is None else "za posledných 30 dní"
    if volume < threshold:
        if not young:
            res = worst(res, "warn")
        if own_target:
            notes.append(f"{volume:.0f} konverzií {where}, pod prahom {threshold} pri nastavenom cieli: posúď podľa "
                         f"bidding-strategy-selector (trvanie, sezóna, plnenie cieľa), cieľ automaticky nerušiť"
                         + (", kampaň je v rozbehu" if young else ""))
        else:
            notes.append(f"{volume:.0f} konverzií {where}, pod prahom {threshold}: bez cieľa, nazbierať dáta 4–6 "
                         f"týždňov (bidding-strategy-selector)" + (", kampaň je v rozbehu" if young else ""))
    return res, notes


def automation_summary(settings: dict[str, str]) -> dict:
    """Automatika podkladov reklamy: {"on": [názvy zapnutých], "warn": [názvy zapnutých z AUTOMATION_WARN], "known": bool}.

    settings: typ → stav (OPTED_IN / OPTED_OUT) z ad_group_ad_asset_automation_settings. Reklama bez nastavení
    (carousel) má known False: nie je to „všetko vypnuté“. Neznámy typ (novší než knižnica) sa vypíše názvom z API."""
    on = sorted(t for t, status in settings.items() if status == "OPTED_IN")
    return {"on": [AUTOMATION_NAMES.get(t, t) for t in on],
            "warn": [AUTOMATION_NAMES.get(t, t) for t in on if t in AUTOMATION_WARN],
            "known": bool(settings)}


def creative_fatigue(ads: dict[int, list[tuple]]) -> list[dict]:
    """Únava kreatívy v jednej kampani: pri ktorej reklame je CTR alebo miera konverzie trvalo pod vrcholom.

    ads: id reklamy → [(deň, zobrazenia, kliky, konverzie)] zoradené podľa dňa. Pre každú reklamu a metriku
    stat_models.rate_drop (PELT). Nález sa porovná s ostatnými reklamami kampane spolu: ak majú pokles tej istej
    metriky so začiatkom do FATIGUE_SAME_DAYS dní, príčina je spoločná (publikum, kanály, rozpočet, sezóna), nie
    kreatíva ("shared"). Jediná reklama kampane sa porovnať nedá ("alone").
    Vracia pre každú reklamu a metriku s nálezom alebo s málo dátami {"ad_id", "metric": "ctr"|"cvr"} a buď
    "skipped", alebo "since", "days", "peak", "now", "change", "peak_start", "peak_end", "shared", "shared_since",
    "alone". Reklama s dosť dátami a bez poklesu v zozname nie je."""
    pick = {"ctr": (lambda r: (r[0], r[1], r[2]), FATIGUE_MIN_CLICKS),
            "cvr": (lambda r: (r[0], r[2], r[3]), FATIGUE_MIN_CONV)}
    out = []
    for ad_id, rows in ads.items():
        rest: dict = defaultdict(lambda: [0.0, 0.0, 0.0])
        for other_id, other_rows in ads.items():
            if other_id != ad_id:
                for d, i, c, k in other_rows:
                    rest[d][0] += i
                    rest[d][1] += c
                    rest[d][2] += k
        rest_rows = [(d, *v) for d, v in sorted(rest.items())]
        for metric, (cols, min_count) in pick.items():
            found = stat_models.rate_drop([cols(r) for r in rows], min_count)
            if found is None:
                continue
            entry = {"ad_id": ad_id, "metric": metric}
            if "skipped" in found:
                out.append(entry | {"skipped": found["skipped"]})
                continue
            entry |= {k: found[k] for k in ("since", "days", "peak", "now", "change", "peak_start", "peak_end")}
            other = stat_models.rate_drop([cols(r) for r in rest_rows], min_count) if rest_rows else None
            together = bool(other and "skipped" not in other
                            and abs((other["since"] - found["since"]).days) <= FATIGUE_SAME_DAYS)
            entry |= {"alone": not rest_rows, "shared": together,
                      "shared_since": other["since"] if together else None}
            out.append(entry)
    return out


def run(ga, customer_id: str, query: str) -> list:
    return list(ga.search(customer_id=customer_id, query=query))


def main() -> int:
    parser = argparse.ArgumentParser(description="Display, YouTube a Demand Gen: umiestnenia, vylúčenia, video, kanály")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--client")
    target.add_argument("--customer-id")
    parser.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--goal-cpa", type=float)
    parser.add_argument("--goal-roas", type=float, help="ako desatinné číslo, 4.5 = 450 %%")
    parser.add_argument("--goal", choices=["auto", "conv", "awareness"], default="auto")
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
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=args.days - 1)
    window = f"segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'"
    scope = "campaign.advertising_channel_type IN ('DISPLAY', 'VIDEO', 'DEMAND_GEN')"
    failed: dict[str, str] = {}

    def q(section: str, query: str) -> list:
        try:
            return run(ga, customer_id, query)
        except Exception as e:  # noqa: BLE001 — sekcia sa označí ako neznáma, beh pokračuje
            failed.setdefault(section, str(e).splitlines()[0][:200])
            return []

    def mine(name: str) -> bool:
        return not prefix or name.startswith(prefix)

    currency = run(ga, customer_id, "SELECT customer.currency_code, customer.descriptive_name FROM customer")[0].customer
    cur = currency.currency_code

    # ---------- 0. rozsah ----------
    acc_m = blank()
    campaigns: dict[int, dict] = {}
    search_display: dict[int, dict] = {}
    for r in run(ga, customer_id, f"""
            SELECT campaign.id, campaign.name, campaign.advertising_channel_type, campaign.bidding_strategy_type,
                   campaign.target_cpa.target_cpa_micros, campaign.maximize_conversions.target_cpa_micros,
                   campaign.target_roas.target_roas, campaign.maximize_conversion_value.target_roas,
                   campaign_budget.amount_micros, campaign.network_settings.target_content_network,
                   metrics.impressions, metrics.clicks, metrics.cost_micros, metrics.conversions,
                   metrics.conversions_value, metrics.view_through_conversions
            FROM campaign WHERE {window} AND metrics.impressions > 0 AND campaign.experiment_type = 'BASE'"""):
        c, ch = r.campaign, r.campaign.advertising_channel_type.name
        if not mine(c.name):
            continue
        add(acc_m, r.metrics)
        if ch == "SEARCH" and c.network_settings.target_content_network:
            search_display[c.id] = {"name": c.name, "nets": defaultdict(blank)}
        if ch not in IN_SCOPE:
            continue
        strategy = c.bidding_strategy_type.name
        tcpa = (c.target_cpa.target_cpa_micros or c.maximize_conversions.target_cpa_micros) / 1e6 or None
        troas = c.target_roas.target_roas or c.maximize_conversion_value.target_roas or None
        entry = campaigns.setdefault(c.id, {"id": c.id, "name": c.name, "type": ch, "strategy": strategy,
                                            "tcpa": tcpa, "troas": troas, "budget": r.campaign_budget.amount_micros / 1e6,
                                            "m": blank(), "nets": defaultdict(blank), "first_day": None})
        add(entry["m"], r.metrics)
        entry["m"]["vtc"] += r.metrics.view_through_conversions

    print(f"# Display, YouTube a Demand Gen — {account.get('name') or currency.descriptive_name}\n")
    print(f"Okno {start.isoformat()} až {end.isoformat()} ({args.days} dní) · mena {cur} · beh "
          f"{date.today().isoformat()}. Skript v účte nič nemení. Vylúčenia, publiká a kanály sú dnešný stav.\n")
    if not campaigns and not search_display:
        print("Za okno nemíňala žiadna kampaň Display, Video ani Demand Gen a žiadna vyhľadávacia kampaň nemá "
              "zapnutú obsahovú sieť. Pri staršej kampani skús dlhšie okno (`--days`, najviac ~365).")
        return 0

    for r in q("0", f"SELECT campaign.id, segments.date, metrics.impressions FROM campaign WHERE {scope} AND {window} "
                    f"AND metrics.impressions > 0"):
        c = campaigns.get(r.campaign.id)
        if c and (c["first_day"] is None or r.segments.date < c["first_day"]):
            c["first_day"] = r.segments.date
    for r in q("0", f"SELECT campaign.id, segments.ad_network_type, metrics.impressions, metrics.clicks, "
                    f"metrics.cost_micros, metrics.conversions, metrics.conversions_value, metrics.video_trueview_views "
                    f"FROM campaign WHERE {scope} AND {window} AND metrics.impressions > 0"):
        c = campaigns.get(r.campaign.id)
        if c:
            n = c["nets"][r.segments.ad_network_type.name]
            add(n, r.metrics)
            n["views"] += r.metrics.video_trueview_views

    # Mäkké akcie po kampaniach a sieťach (jeden dotaz pre všetky kampane účtu: meradlo účtu, rozsah aj Search s obsahovou sieťou)
    soft_net = soft_by(q("0", f"""SELECT campaign.id, campaign.name, segments.ad_network_type, segments.conversion_action_category,
                                  metrics.conversions, metrics.conversions_value FROM campaign
                                  WHERE {window} AND metrics.conversions > 0 AND campaign.experiment_type = 'BASE'"""),
                       lambda r: (r.campaign.id, r.campaign.name, r.segments.ad_network_type.name,
                                  r.segments.conversion_action_category.name))
    soft_categories: dict[str, float] = defaultdict(float)
    for (cid, name, net, category), sm in soft_net.items():
        if not mine(name):
            continue
        soft_categories[SOFT_CATEGORIES[category]] += sm["conv"]
        subtract_soft(acc_m, sm)
        if cid in campaigns:
            subtract_soft(campaigns[cid]["m"], sm)
            subtract_soft(campaigns[cid]["nets"][net], sm)
    tracking = acc_m["conv"] > 0
    for c in campaigns.values():
        c["goal"] = campaign_goal(c["strategy"], account.get("metric"), args.goal)
        c["paid_clicks"] = clicks_paid(c["strategy"], c["goal"])
        c["ref_cpa"], c["ref_source"] = reference_cpa(c, args.goal_cpa, args.goal_roas, acc_m)
        c["young"] = c["first_day"] and c["first_day"] > (end - timedelta(days=14)).isoformat()
    scope_cost = sum(c["m"]["cost"] for c in campaigns.values())

    # ---------- 1. umiestnenia ----------
    placements: dict[tuple, dict] = {}
    for r in q("1", f"""
            SELECT campaign.id, group_placement_view.placement_type, group_placement_view.display_name,
                   group_placement_view.target_url, group_placement_view.placement,
                   metrics.impressions, metrics.clicks, metrics.cost_micros, metrics.conversions,
                   metrics.conversions_value, metrics.view_through_conversions
            FROM group_placement_view WHERE {scope} AND {window} AND metrics.impressions > 0"""):
        if r.campaign.id not in campaigns:
            continue
        g = r.group_placement_view
        key = (r.campaign.id, g.placement_type.name, g.placement or g.target_url)
        p = placements.setdefault(key, {"campaign_id": r.campaign.id, "type": g.placement_type.name,
                                        "name": g.display_name, "url": g.target_url, "placement": g.placement,
                                        **blank()})
        add(p, r.metrics)
    for k, sm in soft_by(q("1", f"""SELECT campaign.id, group_placement_view.placement_type, group_placement_view.placement,
                                    group_placement_view.target_url, segments.conversion_action_category, metrics.conversions,
                                    metrics.conversions_value FROM group_placement_view
                                    WHERE {scope} AND {window} AND metrics.conversions > 0"""),
                         lambda r: (r.campaign.id, r.group_placement_view.placement_type.name,
                                    r.group_placement_view.placement or r.group_placement_view.target_url)).items():
        subtract_soft(placements.get(k), sm)
    videos = [{"campaign_id": r.campaign.id, "name": r.detail_placement_view.display_name,
               "url": r.detail_placement_view.target_url, "cost": r.metrics.cost_micros / 1e6,
               "conv": r.metrics.conversions}
              for r in q("1", f"""
            SELECT campaign.id, detail_placement_view.display_name, detail_placement_view.target_url,
                   metrics.cost_micros, metrics.conversions
            FROM detail_placement_view WHERE {scope} AND detail_placement_view.placement_type = 'YOUTUBE_VIDEO'
              AND {window} AND metrics.impressions > 0 ORDER BY metrics.cost_micros DESC LIMIT 200""")
              if r.campaign.id in campaigns]
    soft_video = soft_by(q("1", f"""SELECT campaign.id, detail_placement_view.target_url, segments.conversion_action_category,
                                    metrics.conversions, metrics.conversions_value FROM detail_placement_view
                                    WHERE {scope} AND detail_placement_view.placement_type = 'YOUTUBE_VIDEO' AND {window}
                                      AND metrics.conversions > 0"""),
                         lambda r: (r.campaign.id, r.detail_placement_view.target_url))
    for v in videos:
        subtract_soft(v, soft_video.get((v["campaign_id"], v["url"])))

    # ---------- 2. vylúčenia ----------
    excl_types = ("'PLACEMENT', 'MOBILE_APPLICATION', 'MOBILE_APP_CATEGORY', 'YOUTUBE_CHANNEL', 'YOUTUBE_VIDEO', "
                  "'CONTENT_LABEL', 'PLACEMENT_LIST'")
    account_excl: dict[str, int] = defaultdict(int)
    account_lists: set[str] = set()
    excluded_hosts: set[str] = set()
    for r in q("2", "SELECT customer_negative_criterion.type, customer_negative_criterion.placement.url, "
                    "customer_negative_criterion.placement_list.shared_set FROM customer_negative_criterion"):
        t = r.customer_negative_criterion.type_.name
        account_excl[t] += 1
        if t == "PLACEMENT" and r.customer_negative_criterion.placement.url:
            excluded_hosts.add(host(r.customer_negative_criterion.placement.url))
        if t == "PLACEMENT_LIST":
            account_lists.add(r.customer_negative_criterion.placement_list.shared_set)
    campaign_excl: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    campaign_hosts: dict[int, set[str]] = defaultdict(set)
    for r in q("2", f"SELECT campaign.id, campaign_criterion.type, campaign_criterion.placement.url FROM campaign_criterion "
                    f"WHERE {scope} AND campaign_criterion.negative = TRUE AND campaign_criterion.type IN ({excl_types})"):
        campaign_excl[r.campaign.id][r.campaign_criterion.type_.name] += 1
        if r.campaign_criterion.type_.name == "PLACEMENT" and r.campaign_criterion.placement.url:
            campaign_hosts[r.campaign.id].add(host(r.campaign_criterion.placement.url))
    lists: dict[str, dict] = {}
    for r in q("2", "SELECT shared_set.resource_name, shared_set.name, shared_set.member_count, shared_set.reference_count, "
                    "shared_set.status FROM shared_set WHERE shared_set.type = 'NEGATIVE_PLACEMENTS' "
                    "AND shared_set.status = 'ENABLED'"):
        s = r.shared_set
        lists[s.resource_name] = {"name": s.name, "members": s.member_count, "refs": s.reference_count,
                                  "on_account": s.resource_name in account_lists, "hosts": set()}
    for r in q("2", "SELECT shared_set.resource_name, shared_criterion.type, shared_criterion.placement.url "
                    "FROM shared_criterion WHERE shared_set.type = 'NEGATIVE_PLACEMENTS'"):
        if (r.shared_set.resource_name in lists and r.shared_criterion.type_.name == "PLACEMENT"
                and r.shared_criterion.placement.url):
            lists[r.shared_set.resource_name]["hosts"].add(host(r.shared_criterion.placement.url))
    campaign_lists: dict[int, list[str]] = defaultdict(list)
    for r in q("2", "SELECT campaign.id, shared_set.resource_name FROM campaign_shared_set "
                    "WHERE shared_set.type = 'NEGATIVE_PLACEMENTS' AND campaign_shared_set.status = 'ENABLED'"):
        campaign_lists[r.campaign.id].append(r.shared_set.resource_name)
    for rn in account_lists:
        if rn in lists:
            excluded_hosts |= lists[rn]["hosts"]

    # ---------- 3.–5. reklamy, publiká, video, Demand Gen ----------
    ads: dict[tuple, dict] = {}
    for r in q("3", f"""
            SELECT campaign.id, ad_group.id, ad_group.name, ad_group_ad.ad.id, ad_group_ad.ad.name,
                   ad_group_ad.ad.type, ad_group_ad.status, ad_group_ad.policy_summary.approval_status,
                   metrics.impressions, metrics.clicks, metrics.cost_micros, metrics.conversions,
                   metrics.conversions_value, metrics.view_through_conversions
            FROM ad_group_ad WHERE {scope} AND {window} AND metrics.impressions > 0"""):
        if r.campaign.id not in campaigns:
            continue
        a = ads.setdefault((r.ad_group.id, r.ad_group_ad.ad.id), {
            "campaign_id": r.campaign.id, "ad_group": r.ad_group.name, "ad_group_id": r.ad_group.id,
            "ad_id": r.ad_group_ad.ad.id, "name": r.ad_group_ad.ad.name, "type": r.ad_group_ad.ad.type_.name,
            "status": r.ad_group_ad.status.name, "approval": r.ad_group_ad.policy_summary.approval_status.name, **blank()})
        add(a, r.metrics)
    for k, sm in soft_by(q("3", f"""SELECT ad_group.id, ad_group_ad.ad.id, segments.conversion_action_category, metrics.conversions,
                                    metrics.conversions_value FROM ad_group_ad
                                    WHERE {scope} AND {window} AND metrics.conversions > 0"""),
                         lambda r: (r.ad_group.id, r.ad_group_ad.ad.id)).items():
        subtract_soft(ads.get(k), sm)
    enabled_ads: dict[int, list[str]] = defaultdict(list)
    disapproved: list[dict] = []
    ad_group_campaign: dict[int, int] = {}
    for r in q("3", f"""
            SELECT campaign.id, campaign.name, ad_group.id, ad_group.name, ad_group_ad.ad.id, ad_group_ad.ad.type,
                   ad_group_ad.policy_summary.approval_status
            FROM ad_group_ad WHERE {scope} AND campaign.status = 'ENABLED' AND ad_group.status = 'ENABLED'
              AND ad_group_ad.status = 'ENABLED'"""):
        if not mine(r.campaign.name):
            continue
        enabled_ads[r.ad_group.id].append(r.ad_group_ad.ad.type_.name)
        ad_group_campaign[r.ad_group.id] = r.campaign.id
        if r.ad_group_ad.policy_summary.approval_status.name == "DISAPPROVED":
            disapproved.append({"campaign_id": r.campaign.id, "campaign": r.campaign.name, "ad_group": r.ad_group.name,
                                "ad_id": r.ad_group_ad.ad.id, "type": r.ad_group_ad.ad.type_.name})

    video_rows: list[dict] = []
    for r in q("4", f"""
            SELECT campaign.id, ad_group.name, ad_group_ad.ad.id, ad_group_ad.ad.name, segments.ad_format_type,
                   metrics.impressions, metrics.cost_micros, metrics.video_trueview_views,
                   metrics.video_quartile_p25_rate, metrics.video_quartile_p50_rate,
                   metrics.video_quartile_p75_rate, metrics.video_quartile_p100_rate
            FROM ad_group_ad WHERE campaign.advertising_channel_type IN ('VIDEO', 'DEMAND_GEN') AND {window}
              AND metrics.impressions > 0"""):
        if r.campaign.id not in campaigns:
            continue
        m = r.metrics
        q4 = (m.video_quartile_p25_rate, m.video_quartile_p50_rate, m.video_quartile_p75_rate, m.video_quartile_p100_rate)
        if not any(q4) and not m.video_trueview_views:
            continue            # obrázková reklama Demand Gen, nie video
        video_rows.append({"campaign_id": r.campaign.id, "ad_group": r.ad_group.name, "ad_id": r.ad_group_ad.ad.id,
                           "name": r.ad_group_ad.ad.name, "format": r.segments.ad_format_type.name,
                           "impressions": m.impressions, "cost": m.cost_micros / 1e6, "views": m.video_trueview_views,
                           "q": q4})

    targeting: dict[int, dict] = {}
    for r in q("3", f"""
            SELECT campaign.id, campaign.name, ad_group.id, ad_group.name, ad_group.optimized_targeting_enabled,
                   ad_group_criterion.type, ad_group_criterion.negative, ad_group_criterion.display_name
            FROM ad_group_criterion WHERE {scope} AND campaign.status = 'ENABLED' AND ad_group.status = 'ENABLED'
              AND ad_group_criterion.status != 'REMOVED' AND ad_group_criterion.type IN ('USER_LIST', 'USER_INTEREST',
                  'CUSTOM_AUDIENCE', 'COMBINED_AUDIENCE', 'AUDIENCE', 'TOPIC', 'KEYWORD', 'PLACEMENT')"""):
        if not mine(r.campaign.name):
            continue
        t = targeting.setdefault(r.ad_group.id, {"campaign_id": r.campaign.id, "name": r.ad_group.name,
                                                 "ot": r.ad_group.optimized_targeting_enabled, "positive": [], "negative": 0})
        if r.ad_group_criterion.negative:
            t["negative"] += 1
        else:
            t["positive"].append(f"{r.ad_group_criterion.type_.name}: {r.ad_group_criterion.display_name}")
    audiences: dict[int, list[dict]] = defaultdict(list)
    for r in q("3", f"""
            SELECT campaign.id, ad_group.id, ad_group.name, ad_group_criterion.type, ad_group_criterion.display_name,
                   ad_group_criterion.criterion_id,
                   metrics.impressions, metrics.clicks, metrics.cost_micros, metrics.conversions, metrics.conversions_value
            FROM ad_group_audience_view WHERE {scope} AND {window}"""):
        if r.campaign.id not in campaigns:
            continue
        a = {"campaign_id": r.campaign.id, "ad_group": r.ad_group.name, "type": r.ad_group_criterion.type_.name,
             "name": r.ad_group_criterion.display_name, "criterion_id": r.ad_group_criterion.criterion_id, **blank()}
        add(a, r.metrics)
        audiences[r.ad_group.id].append(a)
    soft_aud = soft_by(q("3", f"""SELECT ad_group.id, ad_group_criterion.criterion_id, segments.conversion_action_category,
                                  metrics.conversions, metrics.conversions_value FROM ad_group_audience_view
                                  WHERE {scope} AND {window} AND metrics.conversions > 0"""),
                       lambda r: (r.ad_group.id, r.ad_group_criterion.criterion_id))
    for gid, rows_ in audiences.items():
        for a in rows_:
            subtract_soft(a, soft_aud.get((gid, a["criterion_id"])))

    dg_groups: list[dict] = []
    dg_ads: list[dict] = []
    dg_fatigue: list[dict] = []
    if any(c["type"] == "DEMAND_GEN" for c in campaigns.values()):
        cc = "ad_group.demand_gen_ad_group_settings.channel_controls"
        for r in q("5", f"""
                SELECT campaign.id, ad_group.id, ad_group.name, ad_group.optimized_targeting_enabled,
                       {cc}.channel_strategy, {cc}.selected_channels.youtube_in_feed,
                       {cc}.selected_channels.youtube_in_stream, {cc}.selected_channels.youtube_shorts,
                       {cc}.selected_channels.discover, {cc}.selected_channels.gmail, {cc}.selected_channels.display
                FROM ad_group WHERE campaign.advertising_channel_type = 'DEMAND_GEN' AND ad_group.status = 'ENABLED'
                  AND campaign.status = 'ENABLED'"""):
            if r.campaign.id not in campaigns:
                continue
            ctl = r.ad_group.demand_gen_ad_group_settings.channel_controls
            sel = {k: getattr(ctl.selected_channels, k) for k in CHANNEL_NETWORKS}
            dg_groups.append({"campaign_id": r.campaign.id, "id": r.ad_group.id, "name": r.ad_group.name,
                              "ot": r.ad_group.optimized_targeting_enabled, "strategy": ctl.channel_strategy.name,
                              "selected": sel, "allowed": allowed_networks(ctl.channel_strategy.name, sel)})
        d = "ad_group_ad.ad.demand_gen"
        for r in q("5", f"""
                SELECT campaign.id, ad_group.name, ad_group_ad.ad.id, ad_group_ad.ad.name, ad_group_ad.ad.type,
                       {d}_multi_asset_ad.headlines, {d}_multi_asset_ad.descriptions,
                       {d}_multi_asset_ad.marketing_images, {d}_multi_asset_ad.square_marketing_images,
                       {d}_multi_asset_ad.portrait_marketing_images, {d}_multi_asset_ad.logo_images,
                       {d}_video_responsive_ad.videos, {d}_video_responsive_ad.headlines,
                       {d}_carousel_ad.carousel_cards, ad_group_ad.ad_group_ad_asset_automation_settings
                FROM ad_group_ad WHERE campaign.advertising_channel_type = 'DEMAND_GEN' AND ad_group_ad.status = 'ENABLED'
                  AND ad_group.status = 'ENABLED' AND campaign.status = 'ENABLED'"""):
            if r.campaign.id not in campaigns:
                continue
            a = r.ad_group_ad.ad
            ma, va = a.demand_gen_multi_asset_ad, a.demand_gen_video_responsive_ad
            ad = {"campaign_id": r.campaign.id, "ad_group": r.ad_group.name, "ad_id": a.id, "name": a.name,
                  "type": a.type_.name, "headlines": len(ma.headlines) or len(va.headlines),
                  "descriptions": len(ma.descriptions), "landscape": len(ma.marketing_images),
                  "square": len(ma.square_marketing_images), "portrait": len(ma.portrait_marketing_images),
                  "logos": len(ma.logo_images), "videos": len(va.videos),
                  "cards": len(a.demand_gen_carousel_ad.carousel_cards)}
            ad["flags"] = creative_flags(ad)
            ad["automation"] = automation_summary(
                {x.asset_automation_type.name if hasattr(x.asset_automation_type, "name") else str(x.asset_automation_type):
                 x.asset_automation_status.name for x in r.ad_group_ad.ad_group_ad_asset_automation_settings})
            dg_ads.append(ad)

        # Únava kreatívy: denná krivka zapnutých reklám za FATIGUE_DAYS dní (dlhšie okno než --days).
        long = (f"segments.date BETWEEN '{(end - timedelta(days=FATIGUE_DAYS - 1)).isoformat()}' "
                f"AND '{end.isoformat()}'")
        enabled = {a["ad_id"]: a["campaign_id"] for a in dg_ads}
        daily: dict[int, dict] = {ad_id: defaultdict(lambda: [0.0, 0.0, 0.0]) for ad_id in enabled}
        for r in q("5", f"""SELECT ad_group_ad.ad.id, segments.date, metrics.impressions, metrics.clicks
                            FROM ad_group_ad WHERE campaign.advertising_channel_type = 'DEMAND_GEN' AND {long}"""):
            if r.ad_group_ad.ad.id in enabled:
                point = daily[r.ad_group_ad.ad.id][date.fromisoformat(r.segments.date)]
                point[0] += r.metrics.impressions
                point[1] += r.metrics.clicks
        for r in q("5", f"""SELECT ad_group_ad.ad.id, segments.date, segments.conversion_action_category,
                                   metrics.conversions
                            FROM ad_group_ad WHERE campaign.advertising_channel_type = 'DEMAND_GEN' AND {long}
                              AND metrics.conversions > 0"""):
            if (r.ad_group_ad.ad.id in enabled
                    and r.segments.conversion_action_category.name not in SOFT_CATEGORIES):
                daily[r.ad_group_ad.ad.id][date.fromisoformat(r.segments.date)][2] += r.metrics.conversions
        by_campaign: dict[int, dict] = defaultdict(dict)
        for ad_id, days_ in daily.items():
            by_campaign[enabled[ad_id]][ad_id] = [(d, *v) for d, v in sorted(days_.items())]
        for cid, ads_ in by_campaign.items():
            dg_fatigue.extend(f | {"campaign_id": cid} for f in creative_fatigue(ads_))

    if search_display:
        for r in q("6", f"SELECT campaign.id, segments.ad_network_type, metrics.impressions, metrics.clicks, "
                        f"metrics.cost_micros, metrics.conversions, metrics.conversions_value FROM campaign "
                        f"WHERE campaign.advertising_channel_type = 'SEARCH' "
                        f"AND campaign.network_settings.target_content_network = TRUE AND {window}"):
            if r.campaign.id in search_display:
                add(search_display[r.campaign.id]["nets"][r.segments.ad_network_type.name], r.metrics)
        for (cid, _name, net, _category), sm in soft_net.items():
            if cid in search_display:
                subtract_soft(search_display[cid]["nets"][net], sm)

    # ---------- výpočty ----------
    def excluded_for(p: dict) -> bool:
        if p["type"] != "WEBSITE":
            return False
        h = host(p["url"] or p["placement"])
        if not h:
            return False
        cid = p["campaign_id"]
        hosts = excluded_hosts | campaign_hosts[cid]
        for rn in campaign_lists[cid]:
            hosts |= lists.get(rn, {}).get("hosts", set())
        return h in hosts

    for p in placements.values():
        c = campaigns[p["campaign_id"]]
        p["cls"] = classify_placement(p, c["ref_cpa"] if tracking else None, c["goal"], c["paid_clicks"])
        p["excluded"] = excluded_for(p)
        p["flag"] = placement_flag(p["type"], p["url"] or p["placement"])
    plc_cost = sum(p["cost"] for p in placements.values())
    exclude = [p for p in placements.values() if p["cls"].startswith("exclude") and not p["excluded"]]
    watch = [p for p in placements.values() if p["cls"] == "watch" and not p["excluded"]]
    tail = [p for p in placements.values() if p["cls"] == "tail"]
    exclude_cost = sum(p["cost"] for p in exclude)
    shared_entries, exclude_conflicts = split_exclusions(exclude, list(placements.values()))

    by_type: dict[int, dict[str, dict]] = defaultdict(lambda: defaultdict(blank))
    for p in placements.values():
        t = by_type[p["campaign_id"]][p["type"]]
        for k in ("cost", "conv", "clicks", "impressions"):
            t[k] += p[k]
    apps = {cid: type_finding(t, "MOBILE_APPLICATION", campaigns[cid]["goal"] == "conv") for cid, t in by_type.items()}
    yt_clicks = {cid: type_finding(t, "YOUTUBE_CHANNEL", campaigns[cid]["goal"] == "conv") for cid, t in by_type.items()
                 if campaigns[cid]["paid_clicks"]}

    def protection(cid: int) -> dict:
        own = campaign_excl.get(cid, {})
        listed = [lists[rn] for rn in campaign_lists[cid] if rn in lists]
        acc_lists = [lists[rn] for rn in account_lists if rn in lists]
        kinds = ("PLACEMENT", "MOBILE_APPLICATION", "MOBILE_APP_CATEGORY", "YOUTUBE_CHANNEL", "YOUTUBE_VIDEO")
        protected = (any(own.get(k) for k in kinds) or any(account_excl.get(k) for k in kinds)
                     or any(l["members"] for l in listed + acc_lists))
        return {"own": dict(own), "lists": [l["name"] for l in listed], "protected": protected,
                "app_category": own.get("MOBILE_APP_CATEGORY", 0) + account_excl.get("MOBILE_APP_CATEGORY", 0)}
    prot = {cid: protection(cid) for cid in campaigns}
    s1 = "unknown" if "1" in failed else placement_score(exclude_cost, plc_cost)
    if s1 == "pass" and any(f and f["flag"] for f in list(apps.values()) + list(yt_clicks.values())):
        s1 = "warn"
    unused = [l for l in lists.values() if l["refs"] == 0 and not l["on_account"]]
    unprotected = [campaigns[cid] for cid, p in prot.items() if not p["protected"] and campaigns[cid]["m"]["cost"]]
    s2 = "unknown" if "2" in failed else ("warn" if unused or unprotected else "pass") if campaigns else "na"

    display = [c for c in campaigns.values() if c["type"] == "DISPLAY"]
    one_ad_groups = [(gid, ad_group_campaign[gid]) for gid, types in enabled_ads.items()
                     if len(types) == 1 and types[0] not in RESPONSIVE_ADS
                     and campaigns.get(ad_group_campaign[gid], {}).get("type") == "DISPLAY"]
    legacy = [a for a in ads.values() if a["type"] in LEGACY_ADS and campaigns[a["campaign_id"]]["type"] == "DISPLAY"]
    dominance = []
    for gid, rows in audiences.items():
        served = [a for a in rows if a["impressions"] > 0]
        if len(rows) > 1 and len(served) == 1 and campaigns[rows[0]["campaign_id"]]["type"] == "DISPLAY":
            dominance.append({"ad_group": rows[0]["ad_group"], "audience": served[0]["name"],
                              "idle": len(rows) - 1, "campaign_id": rows[0]["campaign_id"]})
    display_fail = [c for c in display if c["goal"] == "conv" and tracking and c["ref_cpa"] and c["m"]["conv"] == 0
                    and c["m"]["cost"] >= EXCLUDE_SPEND * c["ref_cpa"]]
    display_disapproved = [d for d in disapproved if campaigns.get(d["campaign_id"], {}).get("type") == "DISPLAY"]
    if not display:
        s3 = "na"
    elif "3" in failed:
        s3 = "unknown"
    elif display_fail or display_disapproved:
        s3 = "fail"
    else:
        s3 = "warn" if one_ad_groups or dominance or legacy else "pass"

    video_campaigns = [c for c in campaigns.values() if c["type"] == "VIDEO"]
    groups_vf: dict[tuple, list[dict]] = defaultdict(list)
    for v in video_rows:
        groups_vf[(v["campaign_id"], v["format"])].append(v)
    weak = [w for (cid, _), rows in groups_vf.items() if campaigns[cid]["type"] == "VIDEO" for w in weak_ads(rows)]
    video_cost = sum(v["cost"] for v in video_rows if campaigns[v["campaign_id"]]["type"] == "VIDEO")
    weak_cost = sum(w["cost"] for w in weak)
    partners = {c["id"]: partner_finding(c["nets"]) for c in video_campaigns}
    if not video_campaigns:
        s4 = "na"
    elif "4" in failed:
        s4 = "unknown"
    else:
        share = weak_cost / video_cost if video_cost else 0.0
        s4 = "fail" if share > VIDEO_FAIL else "warn" if share > VIDEO_WARN or any(
            p and p["flag"] for p in partners.values()) else "pass"

    dg = [c for c in campaigns.values() if c["type"] == "DEMAND_GEN"]
    # Mesačný prah: skutočných posledných 30 dní bez mäkkých akcií, nezávisle od --days (nález 6).
    conv_30: dict[int, float] = defaultdict(float)
    if dg:
        last30 = f"segments.date BETWEEN '{(end - timedelta(days=29)).isoformat()}' AND '{end.isoformat()}'"
        for r in q("5", f"""SELECT campaign.id, segments.conversion_action_category, metrics.conversions FROM campaign
                            WHERE campaign.advertising_channel_type = 'DEMAND_GEN' AND {last30} AND metrics.conversions > 0"""):
            if r.segments.conversion_action_category.name not in SOFT_CATEGORIES:
                conv_30[r.campaign.id] += r.metrics.conversions
    for c in dg:
        c["conv_30"] = conv_30.get(c["id"], 0.0)
        target = c["tcpa"] or (c["ref_cpa"] if c["troas"] else None)
        own = c["m"]["cost"] / c["m"]["conv"] if c["m"]["conv"] else c["ref_cpa"]
        c["budget_check"] = budget_check(c["budget"], target, own)
        c["budget_base"] = ("cieľovej ceny za konverziu" if target else "vlastnej ceny za konverziu (odhad)"
                            if c["m"]["conv"] else f"meradla ceny ({c['ref_source']})")
        threshold = CONV_THRESHOLD["roas" if c["strategy"] in VALUE_STRATEGIES else "cpa"]
        c["threshold"] = threshold
        n_dis = sum(1 for d in disapproved if d["campaign_id"] == c["id"])
        c["result"], c["notes"] = dg_result(c["m"], c["ref_cpa"] if tracking else None, target,
                                            c["goal"], threshold, n_dis, bool(c["young"]), c["conv_30"],
                                            bool(c["tcpa"] or c["troas"]))
        conv_by_net = {n: m["conv"] for n, m in c["nets"].items()}
        for g in dg_groups:
            if g["campaign_id"] == c["id"]:
                g["gap"] = channel_gap(g["allowed"], conv_by_net)
                if g["gap"]:
                    c["result"] = worst(c["result"], "warn")
                    c["notes"].append(f"{g['name']}: kanály vynechávajú {', '.join(g['gap'])}, kde prišli konverzie")
        if any(a["flags"] for a in dg_ads if a["campaign_id"] == c["id"]):
            c["result"] = worst(c["result"], "warn")
    s5 = "na" if not dg else "unknown" if "5" in failed else worst(*[c["result"] for c in dg])

    for s in search_display.values():
        content, search = s["nets"].get("CONTENT", blank()), s["nets"].get("SEARCH", blank())
        ref = (acc_m["cost"] / acc_m["conv"]) if acc_m["conv"] else None
        s["content"], s["search"] = content, search
        if content["cost"] and content["conv"] == 0 and ref and tracking and content["cost"] >= EXCLUDE_SPEND * ref:
            s["result"] = "fail"
        elif content["conv"] and search["conv"] and (content["cost"] / content["conv"]) > SEARCH_CONTENT_WORSE * (
                search["cost"] / search["conv"]):
            s["result"] = "warn"
        else:
            s["result"] = "pass" if content["cost"] else "info"
    s6 = "unknown" if "6" in failed else worst(*[s["result"] if s["result"] != "info" else "pass"
                                                for s in search_display.values()]) if search_display else "pass"
    try:
        ages = target_age.check(ga, customer_id, account.get("target_age") or [], prefix, set(IN_SCOPE))
        s7 = target_age.result(ages)
    except Exception as e:  # noqa: BLE001
        failed.setdefault("7", str(e).splitlines()[0][:200])
        ages, s7 = {"rules": False, "campaigns": [], "expansion": []}, "unknown"

    # ---------- výpis ----------
    def money(x: float) -> str:
        return f"{sk_num(x)} {cur}"

    def cpa(m: dict) -> str:
        return sk_num(m["cost"] / m["conv"], 2) if m["conv"] else "—"

    def day(d: date) -> str:
        return f"{d.day}. {d.month}."

    print(f"Náklady v rozsahu {money(scope_cost)} z {money(acc_m['cost'])} účtu "
          f"({scope_cost / acc_m['cost'] * 100:.0f} %).".replace("(nan %)", "") if acc_m["cost"] else "")
    if soft_categories:
        print(f"\n⚠️ Mäkké akcie v konverziách za okno: "
              + ", ".join(f"{k} {sk_num(v, 1)}" for k, v in sorted(soft_categories.items(), key=lambda kv: -kv[1]))
              + ". Konverzie v tomto reporte sú bez nich (cena za konverziu, ochrana umiestnení, prah Demand Gen); "
                "Smart Bidding sa na nich však učí, over ich v `/audience-review` alebo `budget_advisor.py` a zváž presun na sekundárne.")
    if not tracking:
        print("\n❓ Účet za okno nezaznamenal žiadnu konverziu" + (" okrem mäkkých akcií" if soft_categories else "")
              + ": meranie mohlo byť vypnuté, kontroly ceny za konverziu sú neznáme, nie zlyhané.")
    print("\n## Skórekarta\n")
    print("| Sekcia | Výsledok | Kľúčové číslo |")
    print("|---|---|---|")
    print(f"| 0 Rozsah a meranie | {MARK['info']} | kampane {len(campaigns)}, {money(scope_cost)}; meranie "
          f"{'zaznamenáva' if tracking else 'za okno bez konverzií'} |")
    print(f"| 1 Umiestnenia | {MARK[s1]} | na vylúčenie {money(exclude_cost)} "
          f"({exclude_cost / plc_cost * 100 if plc_cost else 0:.0f} % nákladov umiestnení), položky {len(exclude)} |")
    print(f"| 2 Vylúčenia | {MARK[s2]} | zoznamy bez pripojenia {len(unused)}, kampane bez vylúčení {len(unprotected)} |")
    print(f"| 3 Display | {MARK[s3]} | kampane {len(display)}, zamietnuté a zapnuté {len(display_disapproved)}, "
          f"skupiny s jednou reklamou {len(one_ad_groups)} |")
    print(f"| 4 YouTube | {MARK[s4]} | slabé reklamy {money(weak_cost)} z {money(video_cost)} nákladov videa |")
    print(f"| 5 Demand Gen | {MARK[s5]} | kampane {len(dg)} |")
    print(f"| 6 Search s obsahovou sieťou | {MARK[s6]} | kampane so zapnutou obsahovou sieťou: {len(search_display)} |")
    print(f"| 7 Cieľový vek | {MARK[s7]} | nad prahom {sum(1 for c in ages['campaigns'] if c['flag'])}, "
          f"optimalizované cielenie rozširuje vek {len(ages['expansion'])} |")
    for sec, err in failed.items():
        print(f"\n❓ Sekcia {sec}: dotaz zlyhal ({cell(err)}).")

    fixes = []
    for c in ages["campaigns"]:
        if c["flag"]:
            fixes.append((c["outside"]["cost"], f"{c['name']}: {c['share'] * 100:.0f} % nákladov mimo cieľového veku "
                                                f"(sekcia 7)", "zápis po schválení"))
    for e in ages["expansion"]:
        fixes.append((0.0, f"{e['campaign']} / {e['ad_group']}: optimalizované cielenie rozširuje vek (sekcia 7)",
                      "zápis po schválení"))
    if exclude:
        fixes.append((exclude_cost, f"Vylúčiť umiestnenia: {len(exclude)} (zoznam v sekcii 1)", "zápis po schválení"))
    if weak:
        fixes.append((weak_cost, f"Slabé video reklamy: {len(weak)} (sekcia 4), pozastaviť alebo prestrihať začiatok",
                      "zápis po schválení"))
    for cid, p in partners.items():
        if p and p["flag"]:
            fixes.append((p["cost"], f"{campaigns[cid]['name']}: vypnúť partnerov videa (sekcia 4)", "v rozhraní kampane"))
    for cid, a in yt_clicks.items():
        if a and a["flag"]:
            fixes.append((a["cost"], f"{campaigns[cid]['name']}: kliky z YouTube {a['share'] * 100:.0f} % pri CTR "
                                     f"{a['ratio']:.0f}× weby, pravdepodobne omylom (sekcia 1)", "rozhodnutie používateľa"))
    for cid, a in apps.items():
        if a and a["flag"]:
            fixes.append((a["cost"], f"{campaigns[cid]['name']}: aplikácie {a['share'] * 100:.0f} % klikov bez "
                                     f"konverzie, kategórie aplikácií (sekcia 1)", "zápis po schválení"))
    for c in display_fail + [c for c in dg if c["result"] == "fail"]:
        fixes.append((c["m"]["cost"], f"{c['name']}: bez konverzie od 3× ceny za konverziu", "rozhodnutie používateľa"))
    for s in search_display.values():
        if s["result"] in ("fail", "warn"):
            fixes.append((s["content"]["cost"], f"{s['name']}: vypnúť obsahovú sieť v Searchi (sekcia 6)",
                          "zápis po schválení"))
    for l in unused:
        fixes.append((0.0, f"Zoznam vylúčení „{l['name']}“ (položky: {l['members']}) nie je pripojený nikde", "pripojiť"))
    for d in disapproved:
        fixes.append((0.0, f"Zamietnutá a zapnutá reklama {d['ad_id']} ({d['campaign']} / {d['ad_group']})", "opraviť"))
    print("\n## Najväčšie opravy (podľa peňazí za okno)\n")
    if fixes:
        for i, (amount, what, who) in enumerate(sorted(fixes, key=lambda f: -f[0])[:5], 1):
            print(f"{i}. {cell(what)} — {money(amount)} · {who}")
    else:
        print("Bez opravy s peniazmi.")

    print("\n## 0. Rozsah a meranie\n")
    print("View-through konverzie (zobrazenie bez kliku) sú zvlášť, do konverzií ani ceny za konverziu sa nepočítajú.\n")
    print("| Kampaň | Typ | Stratégia | Hodnotí sa | Náklady | Konverzie | View-through | Cena za konv. | Meradlo ceny | Beží od |")
    print("|---|---|---|---|---:|---:|---:|---:|---|---|")
    for c in sorted(campaigns.values(), key=lambda c: -c["m"]["cost"]):
        goal = "konverzie" if c["goal"] == "conv" else "dosah a návštevnosť"
        ref = f"{sk_num(c['ref_cpa'], 2)} ({c['ref_source']})" if c["goal"] == "conv" and c["ref_cpa"] else "—"
        since = (c["first_day"] + (" (rozbeh)" if c["young"] else "")) if c["first_day"] and c["first_day"] > start.isoformat() else "celé okno"
        print(f"| {cell(c['name'])} | {c['type']} | {STRATEGY_NAMES.get(c['strategy'], c['strategy'])} | {goal} "
              f"| {sk_num(c['m']['cost'])} | {sk_num(c['m']['conv'], 1)} | {c['m']['vtc']} | {cpa(c['m'])} | {cell(ref)} | {since} |")

    print("\n## 1. Umiestnenia\n")
    if "1" in failed:
        print(f"❓ Neznáme: {cell(failed['1'])}")
    else:
        print(f"Umiestneniam je pripísaných {money(plc_cost)} z {money(scope_cost)} nákladov v rozsahu "
              f"({plc_cost / scope_cost * 100 if scope_cost else 0:.0f} %); čísla nižšie pokrývajú len túto časť. "
              f"youtube.com, Discover a ďalšie vlastnosti Googlu sa nevylučujú (riešia sa kanálmi a sieťami).\n")
        if exclude:
            if shared_entries:
                print("**Zoznam na vloženie** do kampaní Display, Video a Demand Gen z tohto reportu (zdieľaný zoznam: "
                      "Nástroje → Zdieľaná knižnica → Zoznamy vylúčení, alebo kampaň → Obsah → Vylúčenia). Žiadna položka "
                      "nemá konverziu v inej kampani reportu. Výkon umiestnení v PMax a vo Searchi s obsahovou sieťou skript "
                      "nevidí: zoznam pripájaj ku kampaniam, nie na úrovni účtu, kým to neoveríš.\n")
                print("```")
                for entry in shared_entries:
                    print(entry)
                print("```\n")
            if exclude_conflicts:
                print("**Len na úrovni kampane** (v inej kampani má umiestnenie konverziu, do spoločného zoznamu nejde):\n")
                print("| Umiestnenie | Vylúčiť v kampani | Náklady | S konverziou v kampani | Konverzie |")
                print("|---|---|---:|---|---:|")
                for c in exclude_conflicts:
                    where = ", ".join(campaigns[cid]["name"] for cid in c["campaign_ok"]) or "nevylučovať: konvertuje subdoména"
                    print(f"| {cell(c['entry'][:60])} | {cell(where)} "
                          f"| {sk_num(sum(p['cost'] for p in c['exclude']), 2)} "
                          f"| {cell(', '.join(dict.fromkeys(campaigns[q['campaign_id']]['name'] for q in c['protect'])))} "
                          f"| {sk_num(sum(q['conv'] for q in c['protect']), 1)} |")
                print()
            print("| Kampaň | Umiestnenie | Typ | Pravidlo | Náklady | Kliky | CTR | Konverzie |")
            print("|---|---|---|---|---:|---:|---:|---:|")
            for p in sorted(exclude, key=lambda p: -p["cost"]):
                rule = "bez konverzie od 3× ceny" if p["cls"] == "exclude_spend" else "omylom kliknuté (CTR od 5 %)"
                print(f"| {cell(campaigns[p['campaign_id']]['name'])} | {cell((p['name'] or p['url'])[:60])} | {p['type']} "
                      f"| {rule} | {sk_num(p['cost'], 2)} | {p['clicks']} "
                      f"| {sk_num(p['clicks'] / p['impressions'] * 100 if p['impressions'] else 0, 1)} % | 0 |")
        else:
            print("Na vylúčenie podľa pravidiel nič.")
        already = [p for p in placements.values() if p["excluded"]]
        if already:
            print(f"\nUž vylúčené a v okne ešte s nákladmi (vylúčené počas okna): {len(already)}, "
                  f"{money(sum(p['cost'] for p in already))}.")
        if watch:
            print(f"\n**Na sledovanie** (bez konverzie od 1× ceny, nevylučovať, pozrieť o mesiac): {len(watch)}, "
                  f"{money(sum(p['cost'] for p in watch))}: "
                  + ", ".join(f"{cell((p['name'] or p['url'])[:40])} ({sk_num(p['cost'], 2)})"
                              for p in sorted(watch, key=lambda p: -p["cost"])[:15]) + ".")
        print(f"\nDlhý chvost (bez úsudku, priveľa malých čísel): umiestnenia {sk_num(len(tail))}, "
              f"{money(sum(p['cost'] for p in tail))}.")
        protected = [p for p in placements.values() if p["cls"] == "protect"]
        if protected:
            print(f"S konverziou (chránené): {len(protected)}, {money(sum(p['cost'] for p in protected))}: "
                  + ", ".join(f"{cell((p['name'] or p['url'])[:40])} ({sk_num(p['conv'], 1)} konv.)"
                              for p in sorted(protected, key=lambda p: -p["cost"])[:8]) + ".")
        print("\n**Podľa typu umiestnenia**\n")
        print("| Kampaň | Typ | Náklady | Kliky | CTR | Konverzie |")
        print("|---|---|---:|---:|---:|---:|")
        for cid, types in by_type.items():
            for t, m in sorted(types.items(), key=lambda x: -x[1]["cost"]):
                print(f"| {cell(campaigns[cid]['name'])} | {t} | {sk_num(m['cost'], 2)} | {m['clicks']} "
                      f"| {sk_num(m['clicks'] / m['impressions'] * 100 if m['impressions'] else 0, 2)} % | {sk_num(m['conv'], 1)} |")
        for cid, a in apps.items():
            if not a:
                continue
            ratio = f"{sk_num(a['ratio'], 1)}×" if a["ratio"] else "—"
            line = (f"{cell(campaigns[cid]['name'])}: aplikácie {a['share'] * 100:.0f} % klikov, CTR "
                    f"{sk_num(a['app_ctr'] * 100, 2)} % oproti webom {sk_num(a['web_ctr'] * 100, 2)} % ({ratio}), "
                    f"bez konverzie")
            if a["flag"]:
                print(f"\n⚠️ {line}: posúď vylúčenie kategórií aplikácií"
                      + (" (účet ani kampaň ich nemá vylúčené)." if not prot[cid]["app_category"] else "."))
            elif a["ratio"] and a["ratio"] >= APP_CTR_RATIO:
                print(f"\nℹ️ {line}; pod prahom {APP_CLICK_SHARE * 100:.0f} % klikov"
                      + (", kategórie aplikácií nie sú vylúčené nikde." if not prot[cid]["app_category"] else "."))
        for cid, a in yt_clicks.items():
            if a and a["flag"]:
                print(f"\n⚠️ {cell(campaigns[cid]['name'])}: YouTube kanály {a['share'] * 100:.0f} % klikov pri CTR "
                      f"{sk_num(a['app_ctr'] * 100, 2)} % oproti webom {sk_num(a['web_ctr'] * 100, 2)} % "
                      f"({sk_num(a['ratio'], 1)}×), konverzie {sk_num(a['conv'], 1)}. Kliky robí formát (Shorts, in-feed), "
                      f"nie jednotlivé kanály: over kvalitu kliku v GA4 (zapojené relácie), páka je stratégia na kliky "
                      f"a kanály kampane, nie vylúčenie kanálov.")
        aware = [c for c in campaigns.values() if c["goal"] == "awareness"]
        if aware:
            print("\n**Kampane na dosah a návštevnosť: najdrahšie umiestnenia** (bez ceny za konverziu; príznak "
                  "domény je hrubé sito, nie verdikt)\n")
            for c in aware:
                rows = sorted((p for p in placements.values() if p["campaign_id"] == c["id"]), key=lambda p: -p["cost"])
                if not rows:
                    continue
                print(f"- {cell(c['name'])}: " + "; ".join(
                    f"{cell((p['name'] or p['url'])[:35])} {sk_num(p['cost'], 2)}"
                    + (f" [{p['flag']}]" if p["flag"] else "") + (" [už vylúčené]" if p["excluded"] else "")
                    for p in rows[:TOP_PLACEMENTS]))
        if videos:
            agg: dict[str, dict] = {}
            for v in videos:
                a = agg.setdefault(v["url"], {"name": v["name"], "cost": 0.0, "conv": 0.0})
                a["cost"] += v["cost"]
                a["conv"] += v["conv"]
            print(f"\n**Najdrahšie videá YouTube** (z top 200 riadkov): " + "; ".join(
                f"{cell(a['name'][:40])} ({url}) {sk_num(a['cost'], 2)}, konv. {sk_num(a['conv'], 1)}"
                for url, a in sorted(agg.items(), key=lambda x: -x[1]["cost"])[:TOP_VIDEOS]) + ".")

    print("\n## 2. Vylúčenia a brand safety\n")
    if "2" in failed:
        print(f"❓ Neznáme: {cell(failed['2'])}")
    print("Na účte: " + (", ".join(f"{k} {v}" for k, v in sorted(account_excl.items())) or "nič") + ".")
    for l in lists.values():
        where = "na účte" if l["on_account"] else f"kampane {l['refs']}"
        print(f"- Zoznam „{cell(l['name'])}“: položky {l['members']}, pripojený: {where}"
              + (" ⚠️ nechráni nič" if l in unused else ""))
    print("\n| Kampaň | Náklady | Vylúčenia na kampani | Zoznamy | Chránená umiestneniami | Kategórie aplikácií |")
    print("|---|---:|---|---|---|---|")
    for cid, p in prot.items():
        own = ", ".join(f"{k} {v}" for k, v in sorted(p["own"].items())) or "—"
        print(f"| {cell(campaigns[cid]['name'])} | {sk_num(campaigns[cid]['m']['cost'])} | {own} "
              f"| {cell(', '.join(p['lists'])) or '—'} | {'áno' if p['protected'] else '⚠️ nie'} "
              f"| {p['app_category'] or 'nie'} |")
    print("\nObsahové štítky samy kampaň nechránia. Ktoré štítky vylúčiť, závisí od klienta: skript ich vypíše, nehodnotí.")

    print("\n## 3. Display: reklamy a publiká\n")
    if not display:
        print("— Nehodnotené: za okno nemíňala žiadna kampaň Display.")
    else:
        print("| Kampaň / skupina | Reklama | Typ | Schválenie | Náklady | Kliky | CTR | Konverzie |")
        print("|---|---|---|---|---:|---:|---:|---:|")
        for a in sorted((a for a in ads.values() if campaigns[a["campaign_id"]]["type"] == "DISPLAY"),
                        key=lambda a: -a["cost"]):
            print(f"| {cell(campaigns[a['campaign_id']]['name'])} / {cell(a['ad_group'])} | {cell(a['name'] or str(a['ad_id']))} "
                  f"| {a['type']} | {a['approval']} | {sk_num(a['cost'], 2)} | {a['clicks']} "
                  f"| {sk_num(a['clicks'] / a['impressions'] * 100 if a['impressions'] else 0, 2)} % | {sk_num(a['conv'], 1)} |")
        for d in display_disapproved:
            print(f"\n❌ Zamietnutá a zapnutá reklama {d['ad_id']} ({cell(d['campaign'])} / {cell(d['ad_group'])}).")
        for c in display_fail:
            print(f"\n❌ {cell(c['name'])}: {money(c['m']['cost'])} bez konverzie ({c['m']['cost'] / c['ref_cpa']:.1f}× "
                  f"cena za konverziu).")
        for gid, cid in one_ad_groups:
            print(f"\n⚠️ {cell(campaigns[cid]['name'])}: skupina s jedinou zapnutou obrázkovou reklamou (ID {gid}), "
                  f"nie je s čím porovnať.")
        for a in legacy:
            print(f"\n⚠️ Starý formát {a['type']} ({cell(a['ad_group'])}): prerobiť na responzívnu obsahovú reklamu.")
        print("\n**Publiká po skupinách** (cielenie je dnešný stav)\n")
        for gid, t in targeting.items():
            if campaigns.get(t["campaign_id"], {}).get("type") != "DISPLAY":
                continue
            print(f"- {cell(campaigns[t['campaign_id']]['name'])} / {cell(t['name'])}: optimalizované cielenie "
                  f"{'zapnuté' if t['ot'] else 'vypnuté'}; cielenie: {cell('; '.join(t['positive'])[:200]) or 'žiadne'}"
                  + (f"; vylúčené {t['negative']}" if t["negative"] else ""))
            for a in sorted(audiences.get(gid, []), key=lambda a: -a["cost"]):
                print(f"  - {cell(a['name'][:50])}: {sk_num(a['cost'], 2)}, konv. {sk_num(a['conv'], 1)}, zobr. {a['impressions']}")
        for d in dominance:
            print(f"\n⚠️ {cell(d['ad_group'])}: všetko minulo publikum „{cell(d['audience'])}“, ďalších {d['idle']} "
                  f"nemalo zobrazenie (dosah nepridávajú; mohli pribudnúť neskôr).")

    print("\n## 4. YouTube: miera zhliadnutia\n")
    if not video_campaigns:
        print("— Nehodnotené: za okno nemíňala žiadna video kampaň.")
    else:
        print("Porovnáva sa len v rámci kampane a formátu. Miera = zhliadnutia ÷ zobrazenia; bumper a nepreskočiteľné "
              "nemajú zhliadnutia, merajú sa dopozeraním (p100). Vonkajšie benchmarky sa nepoužívajú.\n")
        print("| Kampaň | Formát | Reklama | Zobrazenia | Náklady | Miera zhl. | 25/50/75/100 % | Najväčší odchod |")
        print("|---|---|---|---:|---:|---:|---|---|")
        weak_ids = {(w["ad_id"], w["format"]) for w in weak}
        for (cid, fmt), rows in sorted(groups_vf.items(), key=lambda x: -sum(r["cost"] for r in x[1])):
            if campaigns[cid]["type"] != "VIDEO":
                continue
            for r in sorted(rows, key=lambda r: -r["cost"]):
                vr = f"{sk_num(r['views'] / r['impressions'] * 100, 1)} %" if r["views"] and r["impressions"] else "—"
                drop, size = biggest_drop(r["q"])
                mark = " ⚠️ slabá" if (r["ad_id"], fmt) in weak_ids else ""
                print(f"| {cell(campaigns[cid]['name'])} | {FORMAT_NAMES.get(fmt, fmt)} | {cell(r['name'] or str(r['ad_id']))}{mark} "
                      f"| {r['impressions']} | {sk_num(r['cost'], 2)} | {vr} "
                      f"| {'/'.join(f'{x * 100:.0f}' for x in r['q'])} | {drop} (−{size * 100:.0f} b.) |")
        for c in video_campaigns:
            rows = [v for v in video_rows if v["campaign_id"] == c["id"]]
            vr = view_rate(rows)
            print(f"\n**{cell(c['name'])}**: miera zhliadnutia kampane {sk_num(vr * 100, 1)} % (reklamy so zhliadnutiami)" if vr else
                  f"\n**{cell(c['name'])}**: bez zhliadnutí TrueView", end="")
            p = partners.get(c["id"])
            nets = "; ".join(f"{n} {m['cost'] / c['m']['cost'] * 100 if c['m']['cost'] else 0:.0f} % nákladov, "
                             f"miera všetkých formátov {sk_num(m['views'] / m['impressions'] * 100 if m['impressions'] else 0, 1)} %"
                             for n, m in sorted(c["nets"].items(), key=lambda x: -x[1]["cost"]))
            print(f". Siete: {nets}.")
            if p and p["flag"]:
                print(f"⚠️ Partneri videa (CONTENT) {p['share'] * 100:.0f} % nákladov pri miere {sk_num(p['p_vr'] * 100, 1)} % "
                      f"oproti YouTube {sk_num(p['yt_vr'] * 100, 1)} %: vypnúť partnerov v nastaveniach sietí kampane.")
        print("\nNízke 25 % = úvod stráca ľudí (prestrihať začiatok); veľký odchod na konci = video je na svoje posolstvo dlhé.")

    print("\n## 5. Demand Gen\n")
    if not dg:
        print("— Nehodnotené: za okno nemíňala žiadna kampaň Demand Gen.")
    for c in dg:
        b = c["budget_check"]
        print(f"**{cell(c['name'])}** {MARK[c['result']]} · {STRATEGY_NAMES.get(c['strategy'], c['strategy'])} · "
              f"náklady {money(c['m']['cost'])}, konverzie {sk_num(c['m']['conv'], 1)}, cena {cpa(c['m'])}"
              + (" · rozbeh (menej ako 14 dní), hodnotiť mierne" if c["young"] else "") + "\n")
        for n in c["notes"]:
            print(f"- {n}")
        if b and c["goal"] == "conv":
            base = c["budget_base"]
            print(f"- {'ℹ️ ' if b['flag'] else ''}Denný rozpočet {sk_num(c['budget'], 2)} = {sk_num(b['mult'], 1)}× {base}; "
                  f"Google uvádza aspoň 10–20× (do výsledku sa nepočíta, pri SK/CZ objemoch častý stav, učenie potrvá dlhšie).")
        nets = "; ".join(f"{n} {m['cost'] / c['m']['cost'] * 100 if c['m']['cost'] else 0:.0f} % nákladov, konv. {sk_num(m['conv'], 1)}"
                         for n, m in sorted(c["nets"].items(), key=lambda x: -x[1]["cost"]))
        print(f"- Siete: {nets}.")
        for g in (g for g in dg_groups if g["campaign_id"] == c["id"]):
            sel = ", ".join(k for k, on in g["selected"].items() if on) if g["strategy"] not in (
                "ALL_CHANNELS", "ALL_OWNED_AND_OPERATED_CHANNELS") else g["strategy"]
            t = targeting.get(g["id"])
            aud = len(t["positive"]) if t else 0
            note = " ⚠️ bez publika a s vypnutým optimalizovaným cielením" if not aud and not g["ot"] else ""
            print(f"- Skupina {cell(g['name'])}: kanály {sel or 'všetky'}; optimalizované cielenie "
                  f"{'zapnuté' if g['ot'] else 'vypnuté'}; publík {aud}{note}")
            for a in sorted(audiences.get(g["id"], []), key=lambda a: -a["cost"])[:5]:
                print(f"  - {cell(a['name'][:50])}: {sk_num(a['cost'], 2)}, konv. {sk_num(a['conv'], 1)}")
        for a in (a for a in dg_ads if a["campaign_id"] == c["id"]):
            counts = (f"nadpisy {a['headlines']}, popisy {a['descriptions']}, obrázky na šírku {a['landscape']} / "
                      f"štvorec {a['square']} / na výšku {a['portrait']}, logá {a['logos']}"
                      if a["type"] == "DEMAND_GEN_MULTI_ASSET_AD" else
                      f"videá {a['videos']}, nadpisy {a['headlines']}" if a["type"] == "DEMAND_GEN_VIDEO_RESPONSIVE_AD"
                      else f"karty {a['cards']}")
            print(f"- Reklama {a['ad_id']} ({cell(a['ad_group'])}, {a['type']}): {counts}"
                  + (f" · doplniť: {', '.join(a['flags'])}" if a["flags"] else ""))
            auto = a["automation"]
            if auto["known"]:
                print("  - Automatika podkladov: " + (("zapnuté " + ", ".join(auto["on"])) if auto["on"] else "všetko vypnuté")
                      + (f". ⚠️ {', '.join(auto['warn'])}: Google mení vzhľad reklamy bez schválenia klientom, vypnúť "
                         f"v rozhraní pri reklame (Médiá, Optimalizácia podkladov), ak to nie je zámer"
                         if auto["warn"] else "") + ".")
            for f in (f for f in dg_fatigue if f["ad_id"] == a["ad_id"] and "skipped" not in f):
                name = "CTR" if f["metric"] == "ctr" else "Miera konverzie"
                why = ("jediná reklama kampane, pokles sa nedá porovnať s inou: over kanály, publikum a rozpočet, "
                       "až potom meň kreatívu" if f["alone"] else
                       f"rovnaký pokles majú aj ostatné reklamy kampane (od {day(f['shared_since'])}): skôr publikum, "
                       f"kanály, rozpočet alebo sezóna než táto kreatíva" if f["shared"] else
                       "ostatné reklamy kampane taký pokles nemajú: kandidát na výmenu kreatívy")
                print(f"  - ⚠️ {name} od {day(f['since'])} trvalo nižšie ({f['days']} dní): "
                      f"{sk_num(f['now'] * 100, 2)} % oproti {sk_num(f['peak'] * 100, 2)} % na vrchole "
                      f"({day(f['peak_start'])} – {day(f['peak_end'])}), {f['change'] * 100:+.0f} %; {why}.")
        mine_f = [f for f in dg_fatigue if f["campaign_id"] == c["id"]]
        n_ads = sum(1 for a in dg_ads if a["campaign_id"] == c["id"])
        if n_ads and "5" not in failed:
            ctr_skip = sum(1 for f in mine_f if f["metric"] == "ctr" and "skipped" in f)
            cvr_skip = sum(1 for f in mine_f if f["metric"] == "cvr" and "skipped" in f)
            drops = len({f["ad_id"] for f in mine_f if "skipped" not in f})
            print(f"- Únava kreatívy ({FATIGUE_DAYS} dní, do výsledku sa nepočíta): pokles pri {drops} z {n_ads} reklám; "
                  f"CTR hodnotené pri {n_ads - ctr_skip}, miera konverzie pri {n_ads - cvr_skip} "
                  f"(zvyšok má málo dát: pod {FATIGUE_MIN_CLICKS} klikov, {FATIGUE_MIN_CONV} konverzií alebo 28 dní).")
        print()

    print("\n## 6. Search s obsahovou sieťou\n")
    if not search_display:
        print("✅ Žiadna vyhľadávacia kampaň nemá zapnutú obsahovú sieť.")
    for s in search_display.values():
        co, se = s["content"], s["search"]
        print(f"- {MARK[s['result']]} {cell(s['name'])}: obsahová sieť {money(co['cost'])}, konv. {sk_num(co['conv'], 1)}, "
              f"cena {cpa(co)}; vyhľadávanie cena {cpa(se)}. Od februára 2027 Google tejto kampani zruší rozdelenie "
              f"útraty (ppc-audit 8.14).")

    target_age.print_section(ages, cur, "7. Cieľový vek")

    if args.json:
        out = {"campaigns": list(campaigns.values()), "placements": list(placements.values()),
               "exclude": exclude, "exclude_shared": shared_entries, "exclude_conflicts": exclude_conflicts, "watch": watch, "lists": list(lists.values()), "weak_video": weak,
               "dg_groups": dg_groups, "dg_ads": dg_ads, "dg_fatigue": dg_fatigue, "search_display": list(search_display.values()),
               "scores": {"1": s1, "2": s2, "3": s3, "4": s4, "5": s5, "6": s6}, "failed": failed}
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2, default=lambda o: sorted(o) if isinstance(o, set) else str(o))
    return 0


if __name__ == "__main__":
    sys.exit(main())

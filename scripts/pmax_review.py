#!/usr/bin/env python3
"""
Performance Max: skupiny podkladov, podklady, signály a kanály (Google Ads)
==========================================================================

ÚČEL
    Prečíta z API, čo o PMax kampaniach vidieť, a spočíta podklady pre `/pmax-asset-group-analyzer`. Skript
    počíta, výklad je v `operations/playbooks/pmax-asset-group-analyzer-skill.md`. Výstup:

      1. KAMPANE — náklady, konverzie, efektivita oproti cieľu, stav, rozšírenie URL, brand guidelines,
         vylúčenie značky (brand list). Brand v PMax z viditeľných dopytov: podiel, efektivita brandu, kampane
         a kampane bez viditeľného brandu oproti cieľu („cieľ plní len vďaka brandu“) a varianty značky mimo
         zoznamu (preklepy, medzery) na potvrdenie. Lokalita a všetkých 7 typov automatizácie podkladov (zapnuté,
         vypnuté, nenastavené).
      2. KANÁLY — náklady a konverzie podľa siete × produktových dát: Shopping, textové reklamy, dynamický
         remarketing, Display, YouTube. Engaged-view konverzie (video bez kliku) a efektivita bez nich.
      3. SKUPINY PODKLADOV — náklady, konverzie, index efektivity (1 = cieľ), podiel nákladov a zaradenie:
         skoro hodnotiť / problém / silná / v cieli / zaostáva. Skupina len s feedom (bez textov) sa označí,
         jej sila reklamy sa nehodnotí.
      4. POKRYTIE PODKLADMI — počty po type oproti minimu Googlu a pracovnému cieľu, podklady od Googlu,
         obmedzené alebo zamietnuté podklady.
      5. ČO SA ZOBRAZUJE — podiel zobrazení každého podkladu v rámci jeho typu: takmer nezobrazované (< 5 %)
         a najčastejšie. Len skupina s 1 000+ zobrazeniami a typ s 3+ podkladmi.
      6. SIGNÁLY — témy vyhľadávania a publiká po skupinách, značka v témach.
      7. UMIESTNENIA — najčastejšie weby, aplikácie a videá PMax (celý účet, len zobrazenia), podozrivé domény
         na posúdenie a stav vylúčení na úrovni účtu (umiestnenia, kategórie aplikácií). Vylúčenie umiestnenia
         sa pri PMax dá len na úrovni účtu.
      8. TEN ISTÝ PRODUKT VO VIACERÝCH KAMPANIACH (Shopping a PMax) — v ten istý deň (kanibalizácia, nad 3 %
         nález) a za celé okno; len dni s nákladom, zapnuté kampane, bez brandovej kampane (názov s „brand“
         alebo so značkou). Beží len na účte s PMax.

    Značka vo všetkých zdrojoch a prekryv dopytov so Search: `scripts/search_structure.py` (časť 1 a 4). Odpad v dopytoch:
    `scripts/ngram_search_terms.py`. Skript ich nezdvojuje.

    Skript LEN ČÍTA a v účte nič nemení.

POUŽITIE
    python3 scripts/pmax_review.py --client svetloshop
    python3 scripts/pmax_review.py --client novostav --goal-cpa 12 --days 60
    python3 scripts/pmax_review.py --customer-id 1234567890 --login-customer-id 1234567890 --brand "pekarex"

    --client / --customer-id   účet z konfigurácie / mimo nej (+ --login-customer-id, --brand)
    --days                     okno do včerajška (default 30)
    --goal-roas / --goal-cpa   cieľ z briefu pre kampane bez vlastného cieľa (inak efektivita kampane za okno)
    --metric                   auto | value | conv
    --json                     uložiť výsledok aj strojovo

OBMEDZENIA
    - Štítky Najlepší / Dobrý / Slabý API pri PMax nevracia; podklady sa hodnotia podielom zobrazení.
    - Metriky podkladov PMax pochádzajú z kombinácií: smer, nie verdikt.
    - Umiestnenia (`performance_max_placement_view`) majú len zobrazenia, nie náklady ani kliky, a len za celý účet.
      Príznak podozrivej domény je hrubé sito (koncovka, náhodný názov), nie verdikt; .sk a .cz neoznačuje.
    - Prahy zaradenia a pokrytia sú pracovné.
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
from pathlib import Path

from budget_advisor import build_client, cell, sk_num               # rovnaký priečinok
from change_impact import metric_text, value_metric                 # rovnaký priečinok
from landing_page_priority import is_brand_campaign                 # spoločné pravidlo brandovej kampane
import product_tree                                                  # rovnaký priečinok
from ngram_search_terms import fold                                 # rovnaký priečinok
from search_structure import alias_text, brand_alias_candidates, load_accounts   # rovnaký priečinok

# Typ podkladu: (minimum Googlu, pracovný cieľ, maximum Googlu). Stav k 10/2026.
COVERAGE = {
    "HEADLINE": (3, 11, 15), "LONG_HEADLINE": (1, 2, 5), "DESCRIPTION": (2, 4, 5),
    "BUSINESS_NAME": (1, 1, 1), "MARKETING_IMAGE": (1, 4, 20), "SQUARE_MARKETING_IMAGE": (1, 4, 20),
    "PORTRAIT_MARKETING_IMAGE": (0, 2, 20), "LOGO": (1, 1, 5), "LANDSCAPE_LOGO": (0, 1, 5),
    "YOUTUBE_VIDEO": (0, 1, 15),
}
BRAND_ASSETS = {"BUSINESS_NAME", "LOGO", "LANDSCAPE_LOGO"}     # pri brand guidelines sú na kampani
TEXT_TYPES = {"HEADLINE", "LONG_HEADLINE", "DESCRIPTION"}
NON_SEARCH = {"CONTENT", "YOUTUBE", "YOUTUBE_SEARCH", "YOUTUBE_WATCH", "GMAIL", "DISCOVER", "MAPS"}

TOO_EARLY_CONV = 5          # pod 5 konverziami a pod 3× cenou za konverziu nákladov = skoro hodnotiť
# 3× cena za konverziu bez konverzie = problém. Pravidlo výdavkov z operations/frameworks/core-ppc-reasoning.md:
# pri 2× je nula konverzií náhodou ešte v ~13 % prípadov (do 22. 10. 2026 tu bolo 2×).
PROBLEM_SPEND = 3.0
STAR_INDEX, BEHIND_INDEX = 1.25, 0.77
LOW_SERVE = 0.05            # podklad pod 5 % zobrazení svojho typu = takmer sa nezobrazuje
MIN_GROUP_IMPRESSIONS = 1000
MIN_TYPE_ASSETS = 3
NON_SEARCH_SHARE = 0.40     # sieť mimo vyhľadávania s aspoň 40 % nákladov a efektivitou o 30 % horšou = nález
NON_SEARCH_WORSE = 1.3
LEADGEN_SEARCH_MIN = 0.20   # lead gen: vyhľadávanie pod 20 % nákladov = nález
CONTENT_PRIORITY_HINT = 0.20  # pri náleze v kanáloch a obsahovej sieti od 20 % nákladov navrhnúť prioritu kanálov
ENGAGED_VIEW_SHARE = 0.10   # engaged-view nad 10 % konverzií (alebo hodnoty) nafukuje vykázaný výsledok
BRAND_SHARE_WARN = 0.30     # brand nad 30 % viditeľných nákladov PMax = nález (pracovný prah)
OVERLAP_SPLIT = 0.03        # produkt s nákladmi vo viac kampaniach v ten istý deň nad 3 % = kanibalizácia
TOP_OVERLAP = 10            # koľko prekrývajúcich sa produktov vypísať
SEARCH_NETWORKS = {"SEARCH", "SEARCH_PARTNERS"}

# Formát podľa siete × produktových dát: PMax nevykazuje
# kanály zvlášť, Shopping od textových reklám a dynamický remarketing od Displayu oddelí až príznak produktových dát.
FORMATS = {("SEARCH", True): "Shopping (produktové reklamy vo vyhľadávaní)",
           ("SEARCH", False): "Textové reklamy vo vyhľadávaní",
           ("CONTENT", True): "Dynamický remarketing (obsahová sieť s produktmi)",
           ("CONTENT", False): "Display (obsahová sieť bez produktov)"}

# Typy automatizácie, ktoré API pri PMax prijme (validate_only, v25, 4. 11. 2026). Zvyšných 6 typov enumu
# je pre Demand Gen a pri PMax ich API odmieta (ENUM_VALUE_NOT_PERMITTED). API vracia len nastavené typy.
PMAX_AUTOMATION = {"TEXT_ASSET_AUTOMATION": "prispôsobenie textu",
                   "FINAL_URL_EXPANSION_TEXT_ASSET_AUTOMATION": "rozšírenie URL",
                   "GENERATE_IMAGE_EXTRACTION": "obrázky z webu",
                   "GENERATE_IMAGE_ENHANCEMENT": "vylepšenie obrázkov",
                   "GENERATE_DESIGN_VERSIONS_FOR_IMAGES": "dizajnové verzie obrázkov",
                   "GENERATE_ENHANCED_YOUTUBE_VIDEOS": "vylepšenie videa",
                   "AUTOMATED_VIDEO_CRAWL": "videá z webu"}
GEO_LABELS = {"PRESENCE": "prítomnosť", "PRESENCE_OR_INTEREST": "⚠️ prítomnosť alebo záujem"}

TOP_PLACEMENTS = 25         # koľko najčastejších umiestnení vypísať
# Koncovky, na ktorých sedí väčšina webov postavených pre reklamu (MFA) v účtoch.
SUSPECT_TLDS = {"shop", "top", "online", "lat", "xyz", "site", "pro", "icu", "click", "buzz", "fun", "space",
                "cfd", "sbs", "monster", "rest", "bond", "life", "website"}
HOME_TLDS = {"sk", "cz"}    # domáce weby skript neoznačí, posúdi ich človek
RANDOM_NAME = re.compile(r"[bcdfghjklmnpqrstvwxz]{4,}")   # 4+ spoluhlásky za sebou v krátkom názve (xqpzee)


def blank() -> dict:
    return {"cost": 0.0, "conv": 0.0, "value": 0.0, "clicks": 0.0, "impressions": 0.0}


def add(target: dict, m) -> None:
    target["cost"] += m.cost_micros / 1e6
    target["conv"] += m.conversions
    target["value"] += m.conversions_value
    target["clicks"] += m.clicks
    target["impressions"] += m.impressions


def format_label(network: str, product_data: bool) -> str:
    """Kanál PMax z typu siete a príznaku produktových dát; siete bez rozlíšenia ostanú pod menom z API."""
    if (network, product_data) in FORMATS:
        return FORMATS[(network, product_data)]
    if network.startswith("YOUTUBE"):
        return "YouTube" + (" (s produktmi)" if product_data else "")
    return network + (" (s produktmi)" if product_data else "")


def engaged_view_note(m: dict, ev: dict, has_value: bool) -> str | None:
    """Engaged-view konverzie (zhliadnutie videa bez kliku, konverzia neskôr) v primárnych konverziách kampane.
    None = žiadne. Nad ENGAGED_VIEW_SHARE varovanie s efektivitou bez nich."""
    if not ev["conv"]:
        return None
    share_conv = ev["conv"] / m["conv"] if m["conv"] else 0.0
    share_value = ev["value"] / m["value"] if m["value"] else 0.0
    text = (f"engaged-view (video bez kliku): {sk_num(ev['conv'], 1)} konverzií ({share_conv * 100:.0f} %)"
            + (f", {share_value * 100:.0f} % hodnoty" if has_value else ""))
    if max(share_conv, share_value if has_value else 0.0) < ENGAGED_VIEW_SHARE:
        return text
    if has_value:
        rest = (m["value"] - ev["value"]) / m["cost"] * 100 if m["cost"] else 0.0
        return f"⚠️ {text}; ROAS bez nich {rest:.0f} %"
    rest_conv = m["conv"] - ev["conv"]
    return f"⚠️ {text}; cena za konverziu bez nich {sk_num(m['cost'] / rest_conv, 2) if rest_conv else '—'}"


def automation_summary(settings: dict[str, str]) -> dict[str, list[str]]:
    """Rozdelí typy automatizácie na zapnuté, vypnuté a nenastavené (API typ nevrátilo alebo bez stavu).
    Nenastavené neznamená vypnuté: tri typy majú pri PMax podľa dokumentácie API predvolene zapnuté."""
    out: dict[str, list[str]] = {"on": [], "off": [], "unset": []}
    for key, label in PMAX_AUTOMATION.items():
        status = settings.get(key)
        out["on" if status == "OPTED_IN" else "off" if status == "OPTED_OUT" else "unset"].append(label)
    return out


def automation_flags(summary: dict[str, list[str]], feed_only: bool) -> list[str]:
    """Nález: feed-only kampaň má mať automatizáciu vypnutú, inak si Google texty, obrázky a videá doplní sám."""
    flags = []
    if feed_only and summary["on"]:
        flags.append("feed-only so zapnutou automatizáciou")
    if feed_only and summary["unset"]:
        flags.append("feed-only: nenastavené over v rozhraní")
    return flags


def brand_exclusion(brand_list: bool, negatives: list[tuple[str, str]], brand: list[str]) -> str:
    """Ako kampaň vylučuje značku: brand list, vylučujúce slová so značkou (kampaň aj pripojené zoznamy), alebo nie.
    Presné negatívum vylúči len presne ten dopyt; značka s ďalším slovom („<značka> <produkt>“) prejde."""
    hits = [(text, match) for text, match in negatives if brand and any(b in fold(text) for b in brand)]
    exact = sum(1 for _, match in hits if match == "EXACT")
    wide = len(hits) - exact
    parts = ["brand list"] if brand_list else []
    if wide:
        parts.append(f"negatíva so značkou {len(hits)} (frázové/voľné {wide})")
    elif exact:
        parts.append(f"len presné negatíva {exact}: značka s ďalším slovom prejde")
    if parts:
        return "; ".join(parts)
    return "nie" if brand or brand_list else "nie (značka nezadaná, negatíva sa nekontrolujú)"


def theme_brand(themes: list[dict], brand: list[str]) -> dict | None:
    """Brand v témach dopytov PMax (všetky kliknutia vo vyhľadávaní vrátane skrytých). Téma bez názvu sa nedá
    zaradiť: podiel brandu sa ráta z pomenovaných tém a nepomenovaný diel sa uvedie zvlášť. None bez tém."""
    clicks = sum(t["clicks"] for t in themes)
    named = [t for t in themes if t["label"]]
    named_clicks = sum(t["clicks"] for t in named)
    if not clicks or not named_clicks:
        return None
    hits = [t for t in named if any(b in fold(t["label"]) for b in brand)]
    b_clicks = sum(t["clicks"] for t in hits)
    return {"share": b_clicks / named_clicks, "unlabeled": 1 - named_clicks / clicks, "clicks": clicks,
            "brand_clicks": b_clicks, "conv": sum(t["conv"] for t in hits),
            "top": [t["label"] for t in sorted(hits, key=lambda t: -t["clicks"])[:3]]}


def brand_split(m: dict, vis: dict, brand_vis: dict, kind: str | None, target: float | None,
                own_target: bool) -> dict:
    """Brand v PMax z viditeľných dopytov (ROAS kampane je priemer dvoch biznisov). `rest` = kampaň bez
    viditeľného brandu: skrytý brand v nej ostáva, takže je to najlepší možný odhad výsledku bez brandu (horná
    hranica ROAS, dolná hranica ceny za konverziu). Porovnanie s cieľom len pri skutočnom cieli (own_target)."""
    rest = {k: m[k] - brand_vis.get(k, 0.0) for k in ("cost", "conv", "value")}
    out = {"visible_share": vis["cost"] / m["cost"] if m["cost"] else 0.0,
           "brand_share": brand_vis["cost"] / vis["cost"] if vis["cost"] else 0.0,
           "rest": rest, "flags": []}
    if own_target and target and kind:
        full_idx, rest_idx = index(m, kind, target), index(rest, kind, target)
        if full_idx is not None and rest_idx is not None and rest_idx < 1:
            out["flags"].append("cieľ plní len vďaka brandu" if full_idx >= 1 else "bez brandu ešte ďalej od cieľa")
    if out["brand_share"] >= BRAND_SHARE_WARN:
        out["flags"].append(f"brand {out['brand_share'] * 100:.0f} % viditeľných nákladov")
    return out


PRIORITY_CHANNELS = {"OWNED_AND_OPERATED": "Kanály na Googli", "SEARCH_PARTNER": "partneri vo vyhľadávaní",
                     "GOOGLE_DISPLAY": "obsahová sieť"}
PRIORITY_TIERS = {"TIER1": "vysoká", "TIER2": "nízka"}


def channel_priority_text(priorities: list[tuple[str, list[str]]], caps: dict[str, int], budget: float | None,
                          currency: str = "", shared: bool = False) -> str:
    """Stav priority kanálov rozpočtu kampane jedným riadkom (playbook: uviesť pri každej PMax kampani).

    priorities: [(TIER1 | TIER2, [kanály])], caps: {kanál: strop v tisícinách percenta denného rozpočtu}
    z campaign_budget.budget_network_settings. Prázdne = nenastavená; či kampaň kartu v rozhraní má, API neukáže
    (budget_network_eligibility je false aj tam, kde ju rozhranie ponúka, overené 24. 11. 2026).
    Nízka priorita na „Kanály na Googli“ je ⚠️: je to vyhľadávanie, Shopping, YouTube, Gmail, Discover a Mapy spolu.
    """
    if not priorities:
        return ("Priorita kanálov: nenastavená (či kampaň kartu „Prioritizácia kanálov“ má, API neukáže; over "
                "v nastaveniach kampane pod Rozpočet).")
    parts, warn = [], ""
    for tier, channels in priorities:
        for ch in channels:
            text = f"{PRIORITY_CHANNELS.get(ch, ch.lower())} {PRIORITY_TIERS.get(tier, tier.lower())}"
            if tier == "TIER2":
                cap = caps.get(ch)
                if cap:
                    pct = cap / 1000
                    amount = (f" ≈ {sk_num(budget * pct / 100, 2)} {currency}".rstrip() + f" z {sk_num(budget, 2)}"
                              if budget else "")
                    text += f", strop {sk_num(pct, 1 if pct % 1 else 0)} % denného rozpočtu{amount}"
                else:
                    text += " bez stropu"
                if ch == "OWNED_AND_OPERATED":
                    warn = " ⚠️ „Kanály na Googli“ majú nízku prioritu: strop dusí celú kampaň, vráť na vysokú."
            parts.append(text)
    note = " Rozpočet je zdieľaný, nastavenie platí pre všetky kampane na ňom." if shared else ""
    return f"Priorita kanálov: nastavená ({'; '.join(parts)}).{note}{warn}"


def priority_is_set(text: str) -> bool:
    """Riadok z channel_priority_text hovorí, že priorita je nastavená („nenastavená“ ten istý podreťazec obsahuje)."""
    return text.startswith("Priorita kanálov: nastavená")


def fetch_channel_priority(ga, customer_id: str) -> dict[int, str]:
    """{ID kampane: riadok stavu priority kanálov} pre bežiace PMax kampane. Chyba čítania kontrolu nezastaví."""
    out = {}
    try:
        for r in run(ga, customer_id, """
                SELECT campaign.id, customer.currency_code, campaign_budget.amount_micros,
                       campaign_budget.explicitly_shared, campaign_budget.budget_network_settings.settings
                FROM campaign WHERE campaign.advertising_channel_type = 'PERFORMANCE_MAX'
                  AND campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'"""):
            b = r.campaign_budget
            pmax = [s for s in b.budget_network_settings.settings
                    if s.advertising_channel_type.name == "PERFORMANCE_MAX"]
            priorities = [(p.priority_tier.name, [c.name for c in p.network_channels])
                          for s in pmax for p in s.channel_priorities]
            caps = {c.network_channel.name: c.cap_percent_millis for s in pmax for c in s.budget_caps}
            out[r.campaign.id] = channel_priority_text(priorities, caps, b.amount_micros / 1e6 or None,
                                                       r.customer.currency_code, b.explicitly_shared)
    except Exception as error:   # staršia knižnica alebo pole mimo verzie API: stav sa uvedie ako neprečítaný
        print(f"  Priorita kanálov: {str(error).splitlines()[0][:150]}", file=sys.stderr)
    return out


def product_overlap(rows: list[dict]) -> dict:
    """Ten istý produkt vo viacerých kampaniach. rows: [{campaign, date, item, cost}] už len s nákladom,
    zapnuté kampane, bez brandovej. Dve čísla: v ten istý deň (skutočná kanibalizácia) a za celé okno (zahŕňa
    presuny medzi bucketmi, vysoké je v poriadku)."""
    by_day: dict[tuple, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    by_item: dict[str, set] = defaultdict(set)
    for r in rows:
        by_day[(r["item"], r["date"])][r["campaign"]] += r["cost"]
        by_item[r["item"]].add(r["campaign"])
    multi = {k: v for k, v in by_day.items() if len(v) > 1}
    total_cost = sum(sum(v.values()) for v in by_day.values())
    items: dict[str, dict] = {}
    pairs: dict[tuple, int] = defaultdict(int)
    for (item, _), camps in multi.items():
        it = items.setdefault(item, {"item": item, "days": 0, "cost": 0.0, "campaigns": set()})
        it["days"] += 1
        it["cost"] += sum(camps.values())
        it["campaigns"].update(camps)
        pairs[tuple(sorted(camps))] += 1
    return {"day_pairs": len(by_day), "day_multi": len(multi),
            "day_share": len(multi) / len(by_day) if by_day else 0.0,
            "cost_share": sum(sum(v.values()) for v in multi.values()) / total_cost if total_cost else 0.0,
            "items": len(by_item), "items_multi": sum(1 for v in by_item.values() if len(v) > 1),
            "campaigns": len({r["campaign"] for r in rows}),
            "top": sorted(items.values(), key=lambda x: -x["cost"])[:TOP_OVERLAP],
            "pairs": sorted(pairs.items(), key=lambda x: -x[1])}


def index(m: dict, kind: str, target: float | None) -> float | None:
    """Index efektivity: 1 = cieľ. ROAS ÷ cieľ, alebo cieľová cena ÷ cena za konverziu."""
    if not target or not m["cost"]:
        return None
    # Zaokrúhlené, inak skupina presne na meradle (jediná skupina kampane) vyjde 0,9999… a „zaostáva“.
    if kind == "roas":
        return round((m["value"] / m["cost"]) / target, 6)
    return round(target / (m["cost"] / m["conv"]), 6) if m["conv"] else 0.0


def group_tier(m: dict, idx: float | None, cpa_equiv: float | None) -> str:
    """Zaradenie skupiny; prvé pravidlo, ktoré platí. cpa_equiv = cena za konverziu, pri ktorej skupina plní cieľ."""
    if m["conv"] < TOO_EARLY_CONV and (not cpa_equiv or m["cost"] < PROBLEM_SPEND * cpa_equiv):
        return "skoro hodnotiť"
    if (cpa_equiv and m["conv"] == 0 and m["cost"] >= PROBLEM_SPEND * cpa_equiv) or (idx is not None and idx < BEHIND_INDEX):
        return "problém"
    if idx is None:
        return "—"
    if idx >= STAR_INDEX and m["conv"] >= TOO_EARLY_CONV:
        return "silná"
    return "v cieli" if idx >= 1.0 else "zaostáva"


def coverage_flags(counts: dict[str, int], brand_on_campaign: bool) -> list[tuple[str, int, str]]:
    """(typ, počet, ❌ pod minimom / ⚠️ pod cieľom) pre typy, ktoré nesedia."""
    out = []
    for field, (minimum, aim, _) in COVERAGE.items():
        if brand_on_campaign and field in BRAND_ASSETS:
            continue
        n = counts.get(field, 0)
        if n < minimum:
            out.append((field, n, "❌"))
        elif n < aim:
            out.append((field, n, "⚠️"))
    return out


def serving(assets: list[dict]) -> dict:
    """Podiel zobrazení podkladov v rámci typu. Vracia {typ: [(text, podiel, takmer_nezobrazovaný)]}."""
    by_type: dict[str, list[dict]] = defaultdict(list)
    for a in assets:
        by_type[a["field"]].append(a)
    out = {}
    for field, items in by_type.items():
        total = sum(a["impressions"] for a in items)
        if total <= 0 or len(items) < MIN_TYPE_ASSETS:
            continue
        rows = sorted(((a["label"], a["impressions"] / total) for a in items), key=lambda x: -x[1])
        out[field] = [(label, share, share < LOW_SERVE) for label, share in rows]
    return out


def host(url: str) -> str:
    """Doména bez protokolu, www a cesty, malými písmenami."""
    h = re.sub(r"^[a-z]+://", "", (url or "").strip().lower()).split("/")[0]
    return h[4:] if h.startswith("www.") else h


def placement_flag(placement_type: str, url: str) -> str | None:
    """Hrubé sito na umiestnenie, ktoré stojí za pohľad: aplikácia, podozrivá koncovka, náhodný názov."""
    if placement_type == "MOBILE_APPLICATION":
        return "aplikácia"
    if placement_type != "WEBSITE":
        return None
    labels = host(url).split(".")
    if len(labels) < 2:
        return None
    tld, name = labels[-1], labels[-2]
    if tld in HOME_TLDS:
        return None
    if tld in SUSPECT_TLDS:
        return f"koncovka .{tld}"
    if len(name) <= 8 and RANDOM_NAME.search(name):
        return "náhodný názov"
    return None


def summarize_placements(rows: list[dict], excluded: set[str]) -> dict:
    """rows: [{type, url, name, impressions}]. Pridá príznak a „už vylúčené“, spočíta podiely."""
    total = sum(r["impressions"] for r in rows)
    by_type: dict[str, int] = defaultdict(int)
    out = []
    for r in sorted(rows, key=lambda r: -r["impressions"]):
        by_type[r["type"]] += r["impressions"]
        is_excluded = r["type"] == "WEBSITE" and host(r["url"]) in excluded
        out.append({**r, "flag": None if is_excluded else placement_flag(r["type"], r["url"]),
                    "excluded": is_excluded, "share": r["impressions"] / total if total else 0.0})
    flagged = [r for r in out if r["flag"]]
    return {"rows": out, "total": total, "by_type": dict(by_type), "flagged": flagged,
            "flagged_share": sum(r["impressions"] for r in flagged) / total if total else 0.0}


def json_dump(campaigns: dict, groups: dict, placements: dict | None = None) -> str:
    """JSON výstup. Podklady skupiny sú v pamäti pod kľúčom (typ, ID), ktorý JSON nevie zapísať: idú ako zoznam."""
    safe_groups = [{**g, "assets": list(g["assets"].values())} for g in groups.values()]
    return json.dumps({"campaigns": list(campaigns.values()), "groups": safe_groups, "placements": placements},
                      ensure_ascii=False, indent=2, default=str)


# ---------- čítanie ----------

def run(ga, customer_id: str, query: str):
    return ga.search(customer_id=customer_id, query=query)


def main() -> int:
    parser = argparse.ArgumentParser(description="Performance Max: skupiny podkladov, podklady, signály a kanály")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--client")
    target.add_argument("--customer-id")
    parser.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    parser.add_argument("--brand")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--goal-roas", type=float)
    parser.add_argument("--goal-cpa", type=float)
    parser.add_argument("--metric", choices=["auto", "value", "conv"], default="auto")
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
    if args.brand:
        account["brand"] = [b.strip() for b in args.brand.split(",") if b.strip()]
    brand = [fold(b) for b in account.get("brand") or [] if fold(b)]
    customer_id, prefix = account["customer_id"], account.get("campaign_prefix")
    ga = build_client(account.get("login_customer_id") or os.environ["GOOGLE_ADS_CUSTOMER_ID"]).get_service("GoogleAdsService")
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=args.days - 1)
    window = f"segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'"
    pmax = "campaign.advertising_channel_type = 'PERFORMANCE_MAX'"

    # Nastavenia bez dátumu (aby nevypadla kampaň či skupina bez návštevnosti), metriky s dátumom.
    campaigns = {}
    for r in run(ga, customer_id, f"""
            SELECT campaign.id, campaign.name, campaign.primary_status, campaign.primary_status_reasons,
                   campaign.bidding_strategy_type, campaign.maximize_conversion_value.target_roas,
                   campaign.maximize_conversions.target_cpa_micros, campaign.brand_guidelines_enabled,
                   campaign.asset_automation_settings, campaign.geo_target_type_setting.positive_geo_target_type
            FROM campaign WHERE {pmax} AND campaign.status = 'ENABLED'
              AND campaign.experiment_type = 'BASE'"""):
        c = r.campaign
        if prefix and not c.name.startswith(prefix):
            continue
        auto = {s.asset_automation_type.name: s.asset_automation_status.name for s in c.asset_automation_settings}
        troas, tcpa = c.maximize_conversion_value.target_roas, c.maximize_conversions.target_cpa_micros / 1e6
        campaigns[c.id] = {"id": c.id, "name": c.name, "status": c.primary_status.name,
                           "reasons": [x.name for x in c.primary_status_reasons],
                           "url_expansion": auto.get("FINAL_URL_EXPANSION_TEXT_ASSET_AUTOMATION", "neuvedené"),
                           "automation": automation_summary(auto),
                           "geo": c.geo_target_type_setting.positive_geo_target_type.name,
                           "brand_guidelines": c.brand_guidelines_enabled,
                           "target_kind": "roas" if troas else "cpa" if tcpa else None,
                           "target": troas or tcpa or None, "brand_list": False, "m": blank(),
                           "networks": defaultdict(blank), "formats": defaultdict(blank),
                           "engaged_view": {"conv": 0.0, "value": 0.0}}
    if not campaigns:
        print("Účet nemá bežiacu kampaň Performance Max. Pripravenosť na PMax: playbook, časť „Účet bez PMax“.")
        return 0
    for r in run(ga, customer_id, f"SELECT campaign.id, segments.ad_network_type, segments.ad_using_product_data, "
                                  f"metrics.cost_micros, metrics.conversions, metrics.conversions_value, metrics.clicks, "
                                  f"metrics.impressions FROM campaign WHERE {pmax} AND {window}"):
        if r.campaign.id in campaigns:
            network = r.segments.ad_network_type.name
            add(campaigns[r.campaign.id]["m"], r.metrics)
            add(campaigns[r.campaign.id]["networks"][network], r.metrics)
            add(campaigns[r.campaign.id]["formats"][format_label(network, r.segments.ad_using_product_data)], r.metrics)
    for r in run(ga, customer_id, f"SELECT campaign.id, segments.conversion_attribution_event_type, metrics.conversions, "
                                  f"metrics.conversions_value FROM campaign WHERE {pmax} AND {window}"):
        if r.campaign.id in campaigns and r.segments.conversion_attribution_event_type.name == "ENGAGED_VIEW":
            ev = campaigns[r.campaign.id]["engaged_view"]
            ev["conv"] += r.metrics.conversions
            ev["value"] += r.metrics.conversions_value
    for r in run(ga, customer_id, f"SELECT campaign.id, campaign_criterion.type FROM campaign_criterion "
                                  f"WHERE {pmax} AND campaign_criterion.type = 'BRAND_LIST'"):
        if r.campaign.id in campaigns:
            campaigns[r.campaign.id]["brand_list"] = True
    # Starší spôsob vylúčenia značky: vylučujúce slová v kampani a v zoznamoch pripojených ku kampani. Auditujú sa
    # oba mechanizmy; účty často vylučujú značku len presnými slovami a brand list nemajú.
    negatives: dict[int, list[tuple[str, str]]] = defaultdict(list)
    for r in run(ga, customer_id, f"SELECT campaign.id, campaign_criterion.keyword.text, campaign_criterion.keyword.match_type "
                                  f"FROM campaign_criterion WHERE {pmax} AND campaign_criterion.negative = TRUE "
                                  f"AND campaign_criterion.type = 'KEYWORD'"):
        negatives[r.campaign.id].append((r.campaign_criterion.keyword.text, r.campaign_criterion.keyword.match_type.name))
    shared_sets: dict[int, list[int]] = defaultdict(list)
    for r in run(ga, customer_id, f"SELECT campaign.id, shared_set.id FROM campaign_shared_set WHERE {pmax} "
                                  f"AND campaign_shared_set.status = 'ENABLED' AND shared_set.type = 'NEGATIVE_KEYWORDS'"):
        shared_sets[r.shared_set.id].append(r.campaign.id)
    if shared_sets:
        for r in run(ga, customer_id, f"SELECT shared_set.id, shared_criterion.keyword.text, shared_criterion.keyword.match_type "
                                      f"FROM shared_criterion WHERE shared_set.id IN ({', '.join(map(str, shared_sets))})"):
            for cid in shared_sets[r.shared_set.id]:
                negatives[cid].append((r.shared_criterion.keyword.text, r.shared_criterion.keyword.match_type.name))
    for cid, c in campaigns.items():
        c["brand_exclusion"] = brand_exclusion(c["brand_list"], negatives.get(cid, []), brand)
    # Viditeľné dopyty PMax vo vyhľadávaní: brand oproti zvyšku a varianty značky mimo zoznamu.
    terms = []
    for r in run(ga, customer_id, f"SELECT campaign.id, campaign_search_term_view.search_term, segments.ad_network_type, "
                                  f"metrics.cost_micros, metrics.conversions, metrics.conversions_value, metrics.clicks, "
                                  f"metrics.impressions FROM campaign_search_term_view "
                                  f"WHERE {pmax} AND {window} AND metrics.clicks > 0"):
        c = campaigns.get(r.campaign.id)
        if not c or r.segments.ad_network_type.name not in SEARCH_NETWORKS:
            continue
        key = fold(r.campaign_search_term_view.search_term)
        is_brand = bool(brand) and any(b in key for b in brand)
        add(c.setdefault("visible", blank()), r.metrics)
        if is_brand:
            add(c.setdefault("brand_visible", blank()), r.metrics)
        else:
            terms.append({"key": key, "clicks": r.metrics.clicks, "cost": r.metrics.cost_micros / 1e6})
    aliases = brand_alias_candidates(terms, brand) if brand else []
    # Témy dopytov: všetky kliknutia vo vyhľadávaní vrátane skrytých (dotaz po jednej kampani, ID ako reťazec).
    if brand:
        for cid, c in campaigns.items():
            c["themes"] = [{"label": r.campaign_search_term_insight.category_label, "clicks": r.metrics.clicks,
                            "conv": r.metrics.conversions}
                           for r in run(ga, customer_id,
                                        f"SELECT campaign_search_term_insight.category_label, metrics.clicks, "
                                        f"metrics.conversions FROM campaign_search_term_insight WHERE {window} "
                                        f"AND campaign_search_term_insight.campaign_id = '{cid}'")]

    total = blank()
    for c in campaigns.values():
        for k in total:
            total[k] += c["m"][k]
    has_value, metric_source = value_metric(account, total["value"], total["cost"], args.metric)
    for c in campaigns.values():
        if not c["target_kind"] or (c["target_kind"] == "roas") != has_value:
            # Bez vlastného cieľa: cieľ z briefu, inak efektivita kampane za okno (index 1 = priemer kampane).
            goal = (args.goal_roas / 100 if args.goal_roas else None) if has_value else args.goal_cpa
            own = (c["m"]["value"] / c["m"]["cost"] if c["m"]["cost"] else None) if has_value else \
                  (c["m"]["cost"] / c["m"]["conv"] if c["m"]["conv"] else None)
            c.update(target_kind="roas" if has_value else "cpa", target=goal or own,
                     target_source="brief" if goal else "kampaň za okno")
        else:
            c["target_source"] = "cieľ kampane"
        m = c["m"]
        # Cena za konverziu, pri ktorej skupina plní cieľ (na prahy „skoro“ a „problém“).
        c["cpa_equiv"] = (c["target"] if c["target_kind"] == "cpa" else
                          ((m["value"] / m["conv"]) / c["target"] if m["conv"] and c["target"] else None))

    groups = {}
    for r in run(ga, customer_id, f"""
            SELECT campaign.id, asset_group.id, asset_group.name, asset_group.ad_strength, asset_group.primary_status,
                   asset_group.primary_status_reasons
            FROM asset_group WHERE {pmax} AND campaign.status = 'ENABLED' AND asset_group.status = 'ENABLED'"""):
        if r.campaign.id in campaigns:
            g = r.asset_group
            groups[g.id] = {"id": g.id, "campaign_id": r.campaign.id, "name": g.name, "strength": g.ad_strength.name,
                            "status": g.primary_status.name, "reasons": [x.name for x in g.primary_status_reasons],
                            "m": blank(), "counts": defaultdict(int), "auto": 0, "limited": [], "assets": {},
                            "themes": [], "audiences": 0, "feed": False, "nodes": []}
    for r in run(ga, customer_id, f"SELECT asset_group.id, metrics.cost_micros, metrics.conversions, metrics.conversions_value, "
                                  f"metrics.clicks, metrics.impressions FROM asset_group WHERE {pmax} AND {window}"):
        if r.asset_group.id in groups:
            add(groups[r.asset_group.id]["m"], r.metrics)
    for r in run(ga, customer_id, f"SELECT asset_group.id, asset_group_listing_group_filter.type "
                                  f"FROM asset_group_listing_group_filter WHERE {pmax}"):
        if r.asset_group.id in groups:
            groups[r.asset_group.id]["feed"] = True
            groups[r.asset_group.id]["nodes"].append(
                {"UNIT_INCLUDED": "in", "UNIT_EXCLUDED": "out"}.get(r.asset_group_listing_group_filter.type_.name, "split"))
    for r in run(ga, customer_id, f"""
            SELECT asset_group.id, asset_group_asset.field_type, asset_group_asset.source, asset_group_asset.primary_status,
                   asset_group_asset.primary_status_reasons, asset.id, asset.text_asset.text, asset.name
            FROM asset_group_asset WHERE {pmax} AND campaign.status = 'ENABLED' AND asset_group_asset.status = 'ENABLED'"""):
        g = groups.get(r.asset_group.id)
        if not g:
            continue
        field = r.asset_group_asset.field_type.name
        g["counts"][field] += 1
        g["auto"] += r.asset_group_asset.source.name == "AUTOMATICALLY_CREATED"
        label = r.asset.text_asset.text or r.asset.name or f"{field.lower()} {r.asset.id}"
        g["assets"][(field, r.asset.id)] = {"field": field, "label": label, "impressions": 0}
        status = r.asset_group_asset.primary_status.name
        if status in ("NOT_ELIGIBLE", "LIMITED"):
            g["limited"].append((field, label, status, ", ".join(x.name for x in r.asset_group_asset.primary_status_reasons)))
    for r in run(ga, customer_id, f"SELECT asset_group.id, asset_group_asset.field_type, asset.id, metrics.impressions "
                                  f"FROM asset_group_asset WHERE {pmax} AND {window} AND metrics.impressions > 0"):
        g = groups.get(r.asset_group.id)
        a = g and g["assets"].get((r.asset_group_asset.field_type.name, r.asset.id))
        if a:
            a["impressions"] += r.metrics.impressions
    for r in run(ga, customer_id, f"""
            SELECT asset_group.id, asset_group_signal.search_theme.text, asset_group_signal.audience.audience
            FROM asset_group_signal WHERE {pmax} AND campaign.status = 'ENABLED'"""):
        g = groups.get(r.asset_group.id)
        if not g:
            continue
        if r.asset_group_signal.search_theme.text:
            g["themes"].append(r.asset_group_signal.search_theme.text)
        elif r.asset_group_signal.audience.audience:
            g["audiences"] += 1
    brand_on_campaign = {cid: c["brand_guidelines"] for cid, c in campaigns.items()}
    if any(brand_on_campaign.values()):
        brand_counts: dict[int, dict] = defaultdict(lambda: defaultdict(int))
        for r in run(ga, customer_id, f"SELECT campaign.id, campaign.advertising_channel_type, campaign_asset.field_type "
                                      f"FROM campaign_asset WHERE {pmax} AND campaign_asset.status = 'ENABLED' "
                                      f"AND campaign_asset.field_type IN ('BUSINESS_NAME', 'LOGO', 'LANDSCAPE_LOGO')"):
            brand_counts[r.campaign.id][r.campaign_asset.field_type.name] += 1
    for g in groups.values():
        c = campaigns[g["campaign_id"]]
        g["text_assets"] = sum(g["counts"].get(t, 0) for t in TEXT_TYPES)
        g["feed_only"] = g["feed"] and g["text_assets"] == 0
        g["index"] = index(g["m"], c["target_kind"], c["target"])
        g["tier"] = group_tier(g["m"], g["index"], c["cpa_equiv"])
        g["share"] = g["m"]["cost"] / c["m"]["cost"] if c["m"]["cost"] else None
        g["coverage"] = [] if g["feed_only"] else coverage_flags(g["counts"], c["brand_guidelines"])
        g["serving"] = serving(list(g["assets"].values())) if g["m"]["impressions"] >= MIN_GROUP_IMPRESSIONS else {}
        g["brand_themes"] = [t for t in g["themes"] if brand and any(b in fold(t) for b in brand)]

    # Umiestnenia: len zobrazenia a len za celý účet; vylúčiť ich pri PMax ide tiež len na úrovni účtu.
    placement_rows = [{"type": r.performance_max_placement_view.placement_type.name,
                       "url": r.performance_max_placement_view.placement,
                       "name": r.performance_max_placement_view.display_name,
                       "impressions": r.metrics.impressions}
                      for r in run(ga, customer_id, f"""
            SELECT performance_max_placement_view.placement, performance_max_placement_view.display_name,
                   performance_max_placement_view.placement_type, metrics.impressions
            FROM performance_max_placement_view WHERE {window} AND metrics.impressions > 0""")]
    excluded_hosts, exclusions = set(), defaultdict(int)
    for r in run(ga, customer_id, "SELECT customer_negative_criterion.type, customer_negative_criterion.placement.url "
                                  "FROM customer_negative_criterion"):
        kind = r.customer_negative_criterion.type_.name
        exclusions[kind] += 1
        if kind == "PLACEMENT":
            excluded_hosts.add(host(r.customer_negative_criterion.placement.url))
    placements = summarize_placements(placement_rows, excluded_hosts)

    # Produkty v Shoppingu aj PMax: len riadky s nákladom, zapnuté kampane, bez brandovej kampane (bez
    # týchto filtrov vyšiel prekryv v dvojciferných percentách, s nimi desatina percenta).
    overlap_rows, brand_campaigns = [], set()
    for r in run(ga, customer_id, f"""
            SELECT campaign.name, campaign.status, campaign.experiment_type, segments.date, segments.product_item_id,
                   metrics.cost_micros
            FROM shopping_performance_view
            WHERE {window} AND metrics.cost_micros > 0 AND campaign.status = 'ENABLED'
              AND campaign.experiment_type = 'BASE'"""):
        name = r.campaign.name
        if prefix and not name.startswith(prefix):
            continue
        if is_brand_campaign(name, brand or []):     # „nonbrand“ a „bez brandu“ brandové nie sú
            brand_campaigns.add(name)
            continue
        overlap_rows.append({"campaign": name, "date": r.segments.date, "item": r.segments.product_item_id,
                             "cost": r.metrics.cost_micros / 1e6})
    overlap = product_overlap(overlap_rows)

    # ---------- výpis ----------
    eff_name = "ROAS" if has_value else "cena za konv."

    def eff(m: dict) -> str:
        if has_value:
            return f"{m['value'] / m['cost'] * 100:.0f} %" if m["cost"] else "—"
        return sk_num(m["cost"] / m["conv"], 2) if m["conv"] else "—"

    print(f"# Performance Max — {account.get('name') or customer_id}\n")
    print(f"Okno {start.isoformat()} až {end.isoformat()} ({args.days} dní) · hodnotené cez "
          f"{metric_text(has_value, metric_source)} · beh {date.today().isoformat()}. Skript v účte nič nemení.\n")
    print("## 1. Kampane\n")
    print(f"| Kampaň | Náklady | Konverzie | {eff_name} | Meradlo | Stav | Rozšírenie URL | Brand guidelines | Vylúčenie značky |")
    print("|---|---:|---:|---:|---|---|---|---|---|")
    for c in campaigns.values():
        tgt = (f"{c['target'] * 100:.0f} %" if c["target_kind"] == "roas" else sk_num(c["target"], 2)) if c["target"] else "—"
        status = c["status"] + (f" ({', '.join(c['reasons'])})" if c["reasons"] else "")
        print(f"| {cell(c['name'])} | {sk_num(c['m']['cost'])} | {sk_num(c['m']['conv'], 1)} | {eff(c['m'])} "
              f"| {tgt} ({c['target_source']}) | {cell(status)} | {c['url_expansion']} | "
              f"{'áno' if c['brand_guidelines'] else 'nie'} | {cell(c['brand_exclusion'])} |")
    print("\n### Lokalita a automatizácia podkladov\n")
    print("| Kampaň | Lokalita | Zapnuté | Vypnuté (počet) | Nenastavené | Nález |")
    print("|---|---|---|---:|---|---|")
    for c in campaigns.values():
        own = [g for g in groups.values() if g["campaign_id"] == c["id"]]
        feed_only = bool(own) and all(g["feed_only"] for g in own)
        a = c["automation"]
        flags = automation_flags(a, feed_only)
        print(f"| {cell(c['name'])} | {GEO_LABELS.get(c['geo'], c['geo'])} | {', '.join(a['on']) or '—'} | {len(a['off'])} "
              f"| {', '.join(a['unset']) or '—'} | {'⚠️ ' + '; '.join(flags) if flags else '—'} |")
    print("\nNenastavené API nevracia a neznamená to vypnuté: prispôsobenie textu, rozšírenie URL, vylepšenie obrázkov "
          "a videa sú pri PMax predvolene zapnuté, obrázky z webu sa riadia nastavením účtu. Skutočný stav over v rozhraní.")
    print("\n### Brand v PMax (viditeľné dopyty vo vyhľadávaní)\n")
    if not brand:
        print("Značka nie je zadaná (`brand` v operations/keyword-monitor-config.json alebo --brand), brand sa "
              "neoddeľuje.")
    else:
        print(f"Značka: {', '.join(brand)}. „Bez brandu“ = celá kampaň mínus viditeľný brand; skrytý brand v nej "
              f"ostáva, takže výsledok bez brandu je v skutočnosti nanajvýš taký. Cieľ sa porovnáva len so "
              f"skutočným cieľom (kampane alebo z briefu).\n")
        print(f"| Kampaň | Viditeľné z nákladov | Brand vo viditeľných | Brand v témach (kliky, aj skryté) "
              f"| {eff_name} brandu | {eff_name} celkom | {eff_name} bez brandu | Meradlo | Nález |")
        print("|---|---:|---:|---:|---:|---:|---:|---|---|")
        for c in campaigns.values():
            vis, bv = c.get("visible", blank()), c.get("brand_visible", blank())
            split = brand_split(c["m"], vis, bv, c["target_kind"], c["target"], c["target_source"] != "kampaň za okno")
            tb = theme_brand(c.get("themes", []), brand)
            split["themes"] = tb
            if tb and tb["share"] >= BRAND_SHARE_WARN and split["brand_share"] < BRAND_SHARE_WARN:
                split["flags"].append(f"skrytý brand: v témach {tb['share'] * 100:.0f} % klikov")
            themes_cell = (f"{tb['share'] * 100:.0f} %" + (f" (bez témy {tb['unlabeled'] * 100:.0f} %)"
                                                          if tb["unlabeled"] >= 0.05 else "")) if tb else "—"
            c["brand_split"] = split
            tgt = (f"{c['target'] * 100:.0f} %" if c["target_kind"] == "roas" else sk_num(c["target"], 2)) \
                if c["target"] else "—"
            print(f"| {cell(c['name'])} | {split['visible_share'] * 100:.0f} % | {split['brand_share'] * 100:.0f} % "
                  f"| {themes_cell} | {eff(bv)} | {eff(c['m'])} | {eff(split['rest'])} | {tgt} ({c['target_source']}) "
                  f"| {'⚠️ ' + '; '.join(split['flags']) if split['flags'] else '—'} |")
        if any(c["brand_split"]["flags"] for c in campaigns.values()):
            print("\nNález s brandom: brand do vlastnej kampane a v ostatných PMax vylúčenie značky (BRAND_LIST); "
                  "zmena ponuky ani cieľa to nevyrieši. Cieľ tROAS posudzuj podľa stĺpca bez brandu.")
        if any(c["brand_split"].get("themes") for c in campaigns.values()):
            print("\nBrand v témach: témy dopytov Google tvorí zo všetkých kliknutí vo vyhľadávaní, aj zo skrytých "
                  "dopytov; náklady k nim nedáva, preto podiel na klikoch. Téma bez názvu sa zaradiť nedá. Keď témy "
                  "ukazujú viac brandu než viditeľné dopyty, stĺpec bez brandu výsledok kampane bez brandu ešte nadhodnocuje.")
        if aliases:
            print("\n" + alias_text(aliases, "", 2))

    print("\n## 2. Kanály\n")
    priority = fetch_channel_priority(ga, customer_id)
    for c in campaigns.values():
        cost = c["m"]["cost"] or 1
        print(f"**{cell(c['name'])}**\n")
        print(priority.get(c["id"], "Priorita kanálov: nepodarilo sa prečítať z API, over v rozhraní.") + "\n")
        print(f"| Kanál (sieť × produktové dáta) | Náklady | Podiel | Konverzie | {eff_name} |")
        print("|---|---:|---:|---:|---:|")
        for label, m in sorted(c["formats"].items(), key=lambda x: -x[1]["cost"]):
            print(f"| {label} | {sk_num(m['cost'])} | {m['cost'] / cost * 100:.0f} % | {sk_num(m['conv'], 1)} | {eff(m)} |")
        non = blank()
        for net, m in c["networks"].items():
            if net in NON_SEARCH:
                for k in non:
                    non[k] += m[k]
        notes = []
        search_share = sum(m["cost"] for n, m in c["networks"].items() if n.startswith("SEARCH")) / cost
        if not has_value and search_share < LEADGEN_SEARCH_MIN:
            notes.append(f"vyhľadávanie len {search_share * 100:.0f} % nákladov (lead gen)")
        if non["cost"] / cost >= NON_SEARCH_SHARE:
            ni, ci = index(non, c["target_kind"], c["target"]), index(c["m"], c["target_kind"], c["target"])
            worse = ni is not None and ci and ni < ci / NON_SEARCH_WORSE
            notes.append(f"siete mimo vyhľadávania {non['cost'] / cost * 100:.0f} % nákladov"
                         + (" pri efektivite o viac než 30 % horšej ako kampaň" if worse else ""))
        if c["networks"].get("MIXED", blank())["cost"] / cost > 0.5:
            notes.append("viac než polovica nákladov je MIXED, rozdelenie po sieťach sa nedá spoľahlivo čítať")
        print("\n" + ("⚠️ " + "; ".join(notes) if notes else "Bez nálezu v rozdelení po sieťach.") + "\n")
        if notes and c["networks"].get("CONTENT", blank())["cost"] / cost >= CONTENT_PRIORITY_HINT:
            if priority_is_set(priority.get(c["id"], "")):
                print("Priorita kanálov je už nastavená (riadok vyššie): pri pretrvávajúcom náleze zváž nižší strop "
                      "obsahovej siete, nie ďalšiu páku. YouTube od vyhľadávania takto neoddelíš.\n")
            else:
                print("Páka: obsahová sieť na nízku prioritu so stropom v % denného rozpočtu (priorita kanálov; "
                      "karta „Prioritizácia kanálov“ v nastaveniach kampane, dostupnosť over v rozhraní, API ju "
                      "neukáže). „Kanály na Googli“ nechaj na vysokej; YouTube od vyhľadávania takto neoddelíš.\n")
        ev_note = engaged_view_note(c["m"], c["engaged_view"], has_value)
        print((ev_note or "Engaged-view konverzie (video bez kliku): žiadne.") + "\n")

    print("## 3. Skupiny podkladov\n")
    print("Index efektivity: 1 = meradlo kampane (cieľ, inak priemer kampane za okno), nad 1 lepšie.\n")
    print(f"| Kampaň / skupina | Náklady | Podiel | Konverzie | {eff_name} | Index | Zaradenie | Sila reklamy | Poznámka |")
    print("|---|---:|---:|---:|---:|---:|---|---|---|")
    for g in sorted(groups.values(), key=lambda g: -g["m"]["cost"]):
        c = campaigns[g["campaign_id"]]
        note = []
        if g["feed_only"]:
            note.append("len feed (bez textov), sila reklamy sa nehodnotí")
        if g["reasons"]:
            note.append(", ".join(g["reasons"]))
        strength = "—" if g["feed_only"] else g["strength"]
        print(f"| {cell(c['name'])} / {cell(g['name'])} | {sk_num(g['m']['cost'])} | "
              f"{g['share'] * 100:.0f} % | {sk_num(g['m']['conv'], 1)} | {eff(g['m'])} | "
              f"{sk_num(g['index'], 2) if g['index'] is not None else '—'} | {g['tier']} | {strength} | {cell('; '.join(note)) or '—'} |"
              if g["share"] is not None else
              f"| {cell(c['name'])} / {cell(g['name'])} | 0 | — | 0 | — | — | {g['tier']} | {strength} | {cell('; '.join(note)) or '—'} |")
    for c in campaigns.values():
        gs = [g for g in groups.values() if g["campaign_id"] == c["id"] and g["share"] is not None and g["index"] is not None]
        if len(gs) > 1:
            worst = min(gs, key=lambda g: g["index"])
            top = max(gs, key=lambda g: g["share"])
            if worst is top and worst["index"] < 1:
                print(f"\n⚠️ {cell(c['name'])}: najväčší podiel nákladov má skupina s najhorším indexom ({cell(top['name'])}).")
            for g in gs:
                if g["tier"] in ("silná", "v cieli") and g["share"] < 0.05:
                    print(f"\n⚠️ {cell(g['name'])} plní cieľ, ale dostáva len {g['share'] * 100:.0f} % nákladov.")

    print("\n## 4. Pokrytie podkladmi\n")
    print("❌ pod minimom Googlu, ⚠️ pod pracovným cieľom. Pri brand guidelines sú názov a logo na kampani.\n")
    for g in groups.values():
        c = campaigns[g["campaign_id"]]
        head = f"**{cell(g['name'])}** ({cell(c['name'])})"
        if g["nodes"] and (problem := product_tree.tree_problem(g["nodes"])):
            print(f"- {head}: ❌ {problem}.")
        if g["feed_only"]:
            other = ", ".join(f"{k} {v}" for k, v in sorted(g["counts"].items())) or "nič"
            print(f"- {head}: feed bez textov (ďalšie podklady: {other}). Google zobrazuje produktové formáty "
                  f"a texty si môže tvoriť sám; pokrytie sa nehodnotí.")
            continue
        counts = ", ".join(f"{k} {v}" for k, v in sorted(g["counts"].items()))
        flags = "; ".join(f"{s} {f} {n}" for f, n, s in g["coverage"]) or "✅ všetko aspoň na cieli"
        extra = []
        if not g["counts"].get("YOUTUBE_VIDEO"):
            extra.append("bez videa: Google si video môže zostaviť z obrázkov")
        if g["auto"]:
            extra.append(f"podkladov od Googlu: {g['auto']}")
        print(f"- {head}: {flags}. Počty: {counts}." + (" " + "; ".join(extra) + "." if extra else ""))
        for field, label, status, reasons in g["limited"]:
            print(f"  - {status}: {field} „{cell(label[:60])}“ ({reasons or 'bez dôvodu'})")
    if any(campaigns[cid]["brand_guidelines"] for cid in campaigns):
        for cid, counts in (brand_counts.items() if any(brand_on_campaign.values()) else []):
            missing = [f for f in ("BUSINESS_NAME", "LOGO") if not counts.get(f)]
            if missing:
                print(f"- {cell(campaigns[cid]['name'])}: na kampani chýba {', '.join(missing)} (brand guidelines).")

    print("\n## 5. Čo sa zobrazuje (podiel zobrazení v rámci typu)\n")
    any_serving = False
    for g in groups.values():
        if not g["serving"]:
            continue
        any_serving = True
        print(f"**{cell(g['name'])}**\n")
        for field, rows in g["serving"].items():
            low = [f"„{cell(l[:40])}“ {s * 100:.0f} %" for l, s, is_low in rows if is_low]
            top_label, top_share, _ = rows[0]
            print(f"- {field}: najčastejšie „{cell(top_label[:50])}“ ({top_share * 100:.0f} %)"
                  + (f"; takmer nezobrazované: {', '.join(low)}" if low else ""))
        print()
    if not any_serving:
        print(f"Žiadna skupina nemá {MIN_GROUP_IMPRESSIONS} zobrazení s aspoň {MIN_TYPE_ASSETS} podkladmi jedného typu.")

    print("\n## 6. Signály\n")
    print("| Kampaň / skupina | Témy vyhľadávania | Publiká | Značka v témach |")
    print("|---|---:|---:|---|")
    for g in groups.values():
        print(f"| {cell(campaigns[g['campaign_id']]['name'])} / {cell(g['name'])} | {len(g['themes'])} | {g['audiences']} "
              f"| {cell(', '.join(g['brand_themes'])) or '—'} |")

    print("\n## 7. Umiestnenia (celý účet, len zobrazenia)\n")
    pmax_impr = sum(c["m"]["impressions"] for c in campaigns.values())
    print(f"API pri PMax vracia len zobrazenia (nie náklady ani kliky) a len za celý účet. Umiestneniam je pripísaných "
          f"{placements['total']:,.0f} z {pmax_impr:,.0f} zobrazení PMax.".replace(",", " "))
    print("Vylúčenie umiestnenia sa pri PMax dá len na úrovni účtu a platí aj pre Display, Demand Gen a Video.\n")
    print(f"Vylúčené na úrovni účtu: umiestnenia {exclusions.get('PLACEMENT', 0)}, kategórie aplikácií "
          f"{exclusions.get('MOBILE_APP_CATEGORY', 0)}, aplikácie {exclusions.get('MOBILE_APPLICATION', 0)}, "
          f"YouTube kanály {exclusions.get('YOUTUBE_CHANNEL', 0)}, obsahové štítky {exclusions.get('CONTENT_LABEL', 0)}.")
    if placements["total"]:
        types = " · ".join(f"{t} {n / placements['total'] * 100:.0f} %"
                           for t, n in sorted(placements["by_type"].items(), key=lambda x: -x[1]))
        print(f"Podľa typu: {types}.\n")
        print(f"Podozrivé podľa domény (na posúdenie, nie verdikt): {len(placements['flagged'])} umiestnení, "
              f"{placements['flagged_share'] * 100:.0f} % zobrazení.\n")
        print("| Zobrazenia | Podiel | Typ | Umiestnenie | Príznak |")
        print("|---:|---:|---|---|---|")
        for r in placements["rows"][:TOP_PLACEMENTS]:
            where = r["url"] if r["type"] == "WEBSITE" else (r["name"] or r["url"])
            mark = "už vylúčené" if r["excluded"] else (r["flag"] or "")
            print(f"| {r['impressions']} | {sk_num(r['share'] * 100, 1)} % | {r['type']} | {cell(where[:60])} | {mark} |")
        rest = [r for r in placements["flagged"] if r not in placements["rows"][:TOP_PLACEMENTS]]
        if rest:
            print(f"\nĎalšie podozrivé mimo top {TOP_PLACEMENTS}: "
                  + ", ".join(f"{cell((r['url'] if r['type'] == 'WEBSITE' else r['name'] or r['url'])[:50])} "
                              f"({r['impressions']})" for r in rest[:30])
                  + (f" a ďalších {len(rest) - 30}" if len(rest) > 30 else "") + ".")
    else:
        print("\nZa okno nie sú žiadne umiestnenia so zobrazeniami.")

    print("\n## 8. Ten istý produkt vo viacerých kampaniach (Shopping a PMax)\n")
    print("Len dni s nákladom, zapnuté kampane, bez brandovej kampane"
          + (f" (vynechané: {', '.join(sorted(brand_campaigns))})" if brand_campaigns else "") + ".\n")
    if overlap["campaigns"] < 2:
        print("Produkty míňajú len v jednej kampani, prekryv nie je.")
    else:
        o = overlap
        print(f"- V ten istý deň: {o['day_multi']} z {o['day_pairs']} dvojíc produkt × deň "
              f"({sk_num(o['day_share'] * 100, 1)} %), {sk_num(o['cost_share'] * 100, 1)} % nákladov. Skutočná kanibalizácia: "
              f"kampane si konkurujú o ten istý produkt v tej istej aukcii.")
        print(f"- Za celé okno: {o['items_multi']} z {o['items']} produktov míňalo vo viac než jednej kampani. Zahŕňa "
              f"aj presuny medzi bucketmi, vysoké číslo samo osebe nie je problém.")
        if o["day_share"] >= OVERLAP_SPLIT:
            print(f"\n⚠️ Prekryv v ten istý deň nad {OVERLAP_SPLIT * 100:.0f} %: rozdeľ produkty podľa item ID (strom "
                  f"produktov alebo vlastný štítok), aby každý produkt bežal v jednej kampani.")
        if o["top"]:
            print("\n| Produkt (item ID) | Dni v 2+ kampaniach | Náklady v tie dni | Kampane |")
            print("|---|---:|---:|---|")
            for it in o["top"]:
                print(f"| {cell(it['item'])} | {it['days']} | {sk_num(it['cost'])} | {cell(', '.join(sorted(it['campaigns'])))} |")
            print("\nDvojice kampaní (počet dvojíc produkt × deň): "
                  + "; ".join(f"{' + '.join(cell(n) for n in p)}: {k}" for p, k in o["pairs"][:5]) + ".")

    if args.json:
        Path(args.json).write_text(json_dump(campaigns, groups, placements), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

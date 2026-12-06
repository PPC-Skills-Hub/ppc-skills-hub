#!/usr/bin/env python3
"""
AI Max for Search: stav, pripravenosť a vyhodnotenie (Google Ads)
================================================================

ÚČEL
    Podklad pre `/ai-max` (VO VÝVOJI). Skript počíta, výklad je v `operations/playbooks/ai-max-skill.md`. Výstup:

      1. STAV — Search kampane: AI Max, rozširovanie dopytov, prispôsobenie textu, rozšírenie URL, automatické prepnutie
         Googlom, skupiny s vypnutým rozširovaním, brand a URL obmedzenia, pravidlá textov, partneri, DSA.
      2. NÁLEZY — AI Max bez Smart Biddingu, pod prahom, brzdený rozpočtom, na brandovej kampani, bez vylúčenia brandu,
         rozšírenie URL bez vylúčení, partneri.
      3. PRIPRAVENOSŤ — kampane bez AI Max: bidding, objem, plnenie cieľa, rozpočet, hodnotenie a sezóna z minulého roka.
      4. ZDROJ DOPYTU — kampane s AI Max: kľúčové slová, AI Max bez slova, rozšírenie voľnej zhody (`search_term_view`,
         `segments.search_term_match_source`), s porovnaním konverzného pomeru a podielom viditeľných nákladov. Ďalej nové
         a už pokryté dopyty (dopyt AI Max prišiel za 90 dní aj cez naše slovo) a vývoj AI Max po týždňoch.
      5. PARTNERI — podiel a miera konverzie v sieti partnerov.
      6. DOPYTY — najdrahšie dopyty cez AI Max, vlastný brand a konkurenti v nich.
      7. KOMBINÁCIE — `ai_max_search_term_ad_combination_view`: dopyt + nadpis + stránka, stránky a nadpisy bez konverzie
         nad prahom klikov, najlepšie kombinácie. Podozrivé vstupné stránky z `expanded_landing_page_view`.

    Skript LEN ČÍTA a v účte nič nemení. Funguje pre každý účet: e-shop aj lead gen, v konfigurácii aj mimo nej.

POUŽITIE
    python3 scripts/ai_max_review.py --client <klient> [--days 30] [--competitors "a,b"] [--goal-roas P | --goal-cpa C]
    python3 scripts/ai_max_review.py --customer-id 1234567890 --login-customer-id 1234567890 --brand "znacka"

    --client / --customer-id   účet z konfigurácie / mimo nej (+ --login-customer-id, --brand)
    --days                     okno do včerajška (default 30); prah pripravenosti ráta vždy posledných 30 dní
    --goal-roas / --goal-cpa   cieľ účtu z briefu (ROAS v %, cena za konverziu) pre kampane bez vlastného cieľa;
                               bez neho je pri nich „plní cieľ“ neoverené a verdikt nanajvýš „overiť“
    --competitors              značky konkurentov oddelené čiarkou, inak pole `competitors` účtu v konfigurácii
    --metric                   auto | value | conv
    --json                     uložiť výsledok aj strojovo

OBMEDZENIA
    - Metriky z pohľadu kombinácií a zo `search_term_view` sa prekrývajú, nesčítavajú sa (dokumentácia Google Ads API).
    - Zdroj dopytu vidí len dopyty, ktoré Google ukáže; podiel viditeľných nákladov je vo výstupe.
    - Efekt zapnutia sa z jedného okna nedá určiť. Riadky „AI Max“ môžu brať aj dopyty, ktoré by inak prišli cez
      kľúčové slová. Porovnanie pred a po robí `scripts/change_impact.py` alebo experiment (`/experiment-readout`).
    - Automatické vytvorené texty sú tu len v kombináciách, nie po podkladoch.
    - Pokrytý dopyt je prekryv, nie meranie prírastku: vidí len dopyty, ktoré Google ukáže, a nehovorí, či by slovo
      danú aukciu vyhralo. Prírastok zmeria porovnanie celej kampane alebo experiment.
"""

from __future__ import annotations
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

from budget_advisor import SOFT_CATEGORIES, build_client, cell, sk_num   # rovnaký priečinok
from change_impact import metric_text, value_metric                      # rovnaký priečinok
from landing_page_priority import NOT_BRAND_RE                           # negácie brandu, spoločné pravidlo
from ngram_search_terms import fold                                      # rovnaký priečinok
from search_structure import load_accounts, versus_rest                  # rovnaký priečinok

# Prahy pripravenosti: rovnaké ako tabuľka „Pripravenosť na voľnú zhodu“ v search-structure-skill.md. Pri zmene zmeň oboje.
MIN_CONV = 30               # konverzie za 30 dní, prah z CLAUDE.md
MAX_BUDGET_LOST = 0.10      # strata zobrazení pre rozpočet pod 10 %
MAX_RANK_LOST = 0.30        # strata na hodnotení pod 30 %
TARGET_MISS = 1.3           # o 30 % horšie než cieľ = neplní cieľ (index ako v core-ppc-reasoning.md)
CONV_STRATEGIES = {"TARGET_CPA", "TARGET_ROAS", "MAXIMIZE_CONVERSIONS", "MAXIMIZE_CONVERSION_VALUE"}
ALPHA = 0.05                # nula konverzií je náhodou pravdepodobná na menej než 5 % (CVR Math, core-ppc-reasoning.md)
PARTNER_IMPR_NORMAL = 0.08  # bežný podiel partnerov na zobrazeniach 3–8 %; nad 8 % sa pozerá miera konverzie
PARTNER_CR_WORSE = 0.5      # miera konverzie partnerov pod polovicou vyhľadávania = nález
SUSPECT_CVR = 0.30          # miera konverzie nad 30 %: over, či sa rátajú skutočné nákupy a dopyty (živé účty 11/2026: 49 %, 86 %)
MIN_FLAG_CLICKS = 10        # pri nafúknutej miere konverzie by prah 3 / CVR vyšiel pár klikov, pod 10 sa nález nedáva
LOOSE_IMPR_RATIO = 1.5      # AI Max má aspoň 1,5× viac zobrazení na jednotku nákladov než slová: rozložiť na CTR a CPC
LOOSE_MIN_CLICKS = 20       # pod 20 klikmi AI Max sa o tom nerozhoduje
SEASON_MONTHS = 3           # koľko mesiacov dopredu sa pozerá na vlaňajšie objemy
TOP_TERMS, TOP_COMBOS = 15, 10
COVERAGE_DAYS = 90          # dopyt je pokrytý, keď za toľko dní prišiel aj cez naše slovo (pri 30 dňoch vychádza pokrytie nižšie)
COVERED_HIGH = 0.70         # pracovné prahy: od 70 % nákladov AI Max ide hlavne na dopyty, ktoré účet pozná
COVERED_LOW = 0.30          # do 30 % ide hlavne o nové dopyty
TREND_WEEKS = 10            # celé týždne vo vývoji AI Max
TREND_UNRIPE = 2            # posledné týždne sa pre oneskorené konverzie do porovnania nerátajú
MIN_TREND_WEEKS = 4         # dozreté týždne s klikmi potrebné na porovnanie začiatku a konca
MIN_TREND_CLICKS = 30       # kliky v každej polovici, pod nimi sa cena za klik neporovnáva
MIN_TREND_CONV = 10         # konverzie v každej polovici, pod nimi sa návratnosť neporovnáva

STRATEGY_LABELS = {"TARGET_SPEND": "Max. kliknutia", "MANUAL_CPC": "Manuálne CPC", "TARGET_IMPRESSION_SHARE": "Podiel zobrazení",
                   "MAXIMIZE_CONVERSIONS": "Max. konverzie", "MAXIMIZE_CONVERSION_VALUE": "Max. hodnota", "TARGET_CPA": "tCPA",
                   "TARGET_ROAS": "tROAS"}
AI_SOURCES = {"AI_MAX_KEYWORDLESS": "AI Max bez kľúčového slova", "AI_MAX_BROAD_MATCH": "AI Max, rozšírenie voľnej zhody"}
KEYWORD_SOURCE = "ADVERTISER_PROVIDED_KEYWORD"
SOURCE_LABELS = {KEYWORD_SOURCE: "Kľúčové slová", **AI_SOURCES}
STATUS_TEXT = {"OPTED_IN": "zapnuté", "OPTED_OUT": "vypnuté"}
# Stránky, kam platená návštevnosť spravidla nemá ísť (rozšírenie URL). Porovnáva sa cesta bez diakritiky.
BAD_URL = re.compile(r"(^|[/_-])(kontakt|contact|blog|clanok|clanky|magazin|kosik|cart|checkout|pokladna|objednavka|prihlas\w*|login|"
                     r"registr\w*|obchodne-podmienky|podmienky|vop|terms|gdpr|ochrana-osobnych|privacy|cookies|kariera|kariery|"
                     r"career\w*|praca|jobs|reklamac\w*|faq|vypredane|404)([/_.?-]|$)")
BRAND_NAME = re.compile(r"(^|[^a-z])(brand|znack\w*)([^a-z]|$)")


# ---------- čisté výpočty ----------

def blank() -> dict:
    return {"clicks": 0.0, "impressions": 0.0, "cost": 0.0, "conv": 0.0, "value": 0.0}


def add(target: dict, m) -> None:
    target["clicks"] += m.clicks
    target["impressions"] += m.impressions
    target["cost"] += m.cost_micros / 1e6
    target["conv"] += m.conversions
    target["value"] += m.conversions_value


def add_row(target: dict, row: dict) -> None:
    for key in ("clicks", "impressions", "cost", "conv", "value"):
        target[key] += row.get(key, 0.0)


def min_clicks(cvr: float) -> int | None:
    """Kliky, pri ktorých je nula konverzií náhodou pravdepodobná na menej než 5 %. None pri neznámej miere konverzie."""
    if not 0 < cvr < 1:
        return None
    return math.ceil(math.log(ALPHA) / math.log(1 - cvr))


def is_brand_campaign(name: str, brand: list[str]) -> bool:
    """Brandová kampaň podľa názvu: „brand“, „značka“ alebo vlastná značka z konfigurácie."""
    text = fold(name)
    if NOT_BRAND_RE.search(text):          # „non-brand“, „bez brandu“, „brand excluded“ sú opak brandu
        return False
    if BRAND_NAME.search(text):
        return True
    return any(fold(b) and fold(b) in text for b in brand)


def contains_any(term: str, names: list[str]) -> bool:
    """Obsahuje dopyt niektorý z názvov? Bez diakritiky, po celých slovách, viacslovný názov aj bez medzier."""
    key = f" {fold(term)} "
    compact = key.replace(" ", "")
    for name in names:
        folded = fold(name)
        if folded and (f" {folded} " in key or (" " in folded and folded.replace(" ", "") in compact)):
            return True
    return False


def automation_state(settings: dict[str, str]) -> dict[str, str]:
    """Prispôsobenie textu a rozšírenie URL. Nenastavené sa hlási ako nenastavené: API a rozhranie majú iné predvolené."""
    return {"text": STATUS_TEXT.get(settings.get("TEXT_ASSET_AUTOMATION"), "nenastavené"),
            "url": STATUS_TEXT.get(settings.get("FINAL_URL_EXPANSION_TEXT_ASSET_AUTOMATION"), "nenastavené")}


def goal_of(c: dict, goal: tuple | None = None) -> tuple:
    """(druh, cieľ, odkiaľ): vlastný cieľ kampane, inak cieľ účtu z --goal-roas / --goal-cpa (z briefu), inak (None, None, None)."""
    if c.get("target"):
        return c["target_kind"], c["target"], "kampaň"
    if goal and goal[1]:
        return goal[0], goal[1], "účet"
    return None, None, None


def on_target(c: dict, goal: tuple | None = None) -> bool | None:
    """Plní kampaň cieľ? None = neoverené (bez cieľa kampane aj účtu, alebo bez nákladov). Hranica je o 30 % horšie než cieľ.
    Cena za konverziu ráta len skutočné konverzie, bez mäkkých akcií (audit 5. 11. 2026, nálezy 5 a 7)."""
    kind, target, _ = goal_of(c, goal)
    if not target or not c["m"]["cost"]:
        return None
    if kind == "roas":
        return c["m"]["value"] / c["m"]["cost"] >= target / TARGET_MISS
    hard = c["m"]["conv"] - c.get("soft", 0.0)
    if hard <= 0:
        return False
    return c["m"]["cost"] / hard <= target * TARGET_MISS


def readiness(c: dict, goal: tuple | None = None) -> dict:
    """Pripravenosť kampane na rozširovanie dopytov. Bod je splnený, nesplnený alebo neoverený (chýbajú dáta, nie dôkaz).

    Mäkké akcie v konverziách blokujú: playbook pri nich AI Max nezapína, lebo Smart Bidding aj rozširovanie sa učia
    na zlom signáli. Inak: jedno nesplnené = blízko, dve a viac = nie, nič nesplnené ale niečo neoverené = overiť.
    Objem je skutočných posledných 30 dní bez mäkkých akcií (conv_30), nezávisle od --days.
    """
    soft = c.get("soft_30", c.get("soft", 0.0))
    target = on_target(c, goal)
    checks = [
        ("Smart Bidding na konverzie", c["strategy"] in CONV_STRATEGIES),
        (f"aspoň {MIN_CONV} konverzií za 30 dní", c["conv_30"] >= MIN_CONV),
        ("plní cieľ", target),
        ("rozpočet nebrzdí", c["budget_lost"] < MAX_BUDGET_LOST),
        ("hodnotenie nebrzdí", c["rank_lost"] < MAX_RANK_LOST),
    ]
    failed = [name for name, ok in checks if ok is False]
    unverified = [name for name, ok in checks if ok is None]
    blocking = [f"mäkké akcie v konverziách ({sk_num(soft, 1)})"] if soft > 0 else []
    if blocking:
        verdict = "nie"
    elif failed:
        verdict = "blízko" if len(failed) == 1 else "nie"
    else:
        verdict = "overiť" if unverified else "áno"
    return {"verdict": verdict, "failed": blocking + failed, "unverified": unverified}


def readiness_gap(r: dict) -> str:
    """Stĺpec „Čo chýba“: nesplnené body, potom neoverené."""
    parts = list(r["failed"]) + [f"neoverené: {u}" for u in r["unverified"]]
    return ", ".join(parts) or "—"


def season_warning(months: dict[str, float], today: date, threshold: float = MIN_CONV) -> str | None:
    """Vlaňajšie mesiace, ktoré prídu, s objemom pod prahom. Kampaň bez histórie sa neposudzuje."""
    low = []
    year, month = today.year - 1, today.month
    for _ in range(SEASON_MONTHS):
        month += 1
        if month > 12:
            month, year = 1, year + 1
        key = f"{year:04d}-{month:02d}"
        if key in months and months[key] < threshold:
            low.append(f"{month}/{year % 100:02d}: {sk_num(months[key])}")
    return "vlani pod prahom " + ", ".join(low) if low else None


def strategy_text(c: dict) -> str:
    label = STRATEGY_LABELS.get(c["strategy"], c["strategy"])
    if c.get("target"):
        return f"{label}, cieľ {c['target'] * 100:.0f} %" if c["target_kind"] == "roas" else f"{label}, cieľ {sk_num(c['target'], 2)}"
    return label


def campaign_findings(c: dict) -> list[str]:
    """Nálezy na kampani so zapnutým AI Max, od najvážnejšieho."""
    out = []
    clicks = c["m"]["clicks"]
    if clicks >= MIN_FLAG_CLICKS and c["m"]["conv"] / clicks > SUSPECT_CVR:
        out.append(f"Miera konverzie {c['m']['conv'] / clicks * 100:.0f} %: over, či sa rátajú skutočné nákupy a dopyty. Kým to nesedí, "
                   f"Smart Bidding aj rozširovanie sa učia na zlom signáli a čísla nižšie treba brať opatrne.")
    if c.get("soft", 0.0) > 0:
        names = ", ".join(SOFT_CATEGORIES.get(k, k) for k in sorted(c.get("soft_categories", {}))) or "mäkké akcie"
        out.append(f"Mäkké akcie v konverziách ({names}: {sk_num(c['soft'], 1)} z {sk_num(c['m']['conv'], 1)} za okno): Smart Bidding "
                   f"a rozširovanie sa učia aj na krokoch, ktoré nie sú nákup ani dopyt. Presuň ich na sekundárne, kým sa AI Max hodnotí.")
    if c["strategy"] not in CONV_STRATEGIES:
        out.append(f"Stratégia {STRATEGY_LABELS.get(c['strategy'], c['strategy'])}: Google uvádza, že funkcie AI Max potrebujú Smart Bidding na konverzie.")
    if c["is_brand"]:
        out.append("AI Max na brandovej kampani: rozširovanie dopytov ide proti jej účelu, kampaň môže brať nebrandový dopyt.")
    if c["budget_lost"] >= MAX_BUDGET_LOST:
        out.append(f"Rozpočet brzdí ({c['budget_lost'] * 100:.0f} % zobrazení): Google uvádza, že AI Max pri obmedzenom "
                   f"rozpočte nie je účinný; rozširovanie môže len presúvať peniaze zo slov, ktoré fungujú.")
    if c["conv_30"] < MIN_CONV:
        out.append(f"Pod prahom: {sk_num(c['conv_30'], 1)} konverzií za posledných 30 dní (bez mäkkých akcií), prah {MIN_CONV}. Bez dát sa rozširovanie učí pomaly "
                   f"a o výsledku sa nedá rozhodnúť.")
    if not c["is_brand"] and not c["brand_exclusion"]:
        out.append("Bez brand listu na vylúčenie (vylučujúce slová sa tu nekontrolujú): over dopyty, či kampaň neberie brand.")
    if c["url"] == "zapnuté" and not c["url_exclusions"]:
        out.append("Rozšírenie URL bez vylúčených stránok: Google môže posielať ľudí na blog, kontakt a pod.")
    if c["migrated"]:
        out.append(f"Google kampaň prepol sám: {c['migrated']}.")
    return out


def partner_finding(search: dict, partners: dict) -> str | None:
    """Partneri: nad bežným podielom zobrazení a s výrazne horšou mierou konverzie."""
    total = search["impressions"] + partners["impressions"]
    if not total or not partners["clicks"] or not search["clicks"]:
        return None
    share = partners["impressions"] / total
    search_cr = search["conv"] / search["clicks"]
    partner_cr = partners["conv"] / partners["clicks"]
    if share > PARTNER_IMPR_NORMAL and search_cr > 0 and partner_cr < PARTNER_CR_WORSE * search_cr:
        return (f"{share * 100:.0f} % zobrazení, miera konverzie {sk_num(partner_cr * 100, 2)} % oproti "
                f"{sk_num(search_cr * 100, 2)} % vo vyhľadávaní")
    return None


def source_table(rows: dict[str, dict], total_cost: float, total_impressions: float = 0.0) -> list[dict]:
    """Riadky podľa zdroja s konverzným pomerom oproti ostatným zdrojom a podielom nákladov a zobrazení kampane."""
    out = []
    for key, m in rows.items():
        rest = blank()
        for other, n in rows.items():
            if other != key:
                add_row(rest, n)
        out.append({"key": key, "label": SOURCE_LABELS.get(key, key), **m, "share": m["cost"] / total_cost if total_cost else 0.0,
                    "impr_share": m["impressions"] / total_impressions if total_impressions else 0.0,
                    "versus": versus_rest({**m, "clicks": int(m["clicks"])}, rest, len(rows)) if len(rows) > 1 else None})
    return sorted(out, key=lambda r: -r["cost"])


def loose_traffic_note(table: list[dict]) -> str | None:
    """AI Max má na jednotku nákladov oveľa viac zobrazení než kľúčové slová. Opis rozloženia nákladov, nie záver o dopytoch.

    Zobrazenia na euro = 1 / (CTR × CPC), takže pomer oproti slovám je (CTR slov ÷ CTR AI Max) × (CPC slov ÷ CPC AI Max).
    Rovnaké CTR pri polovičnom CPC dá tiež 2× a o zámere dopytov nehovorí nič (audit 5. 11. 2026, nález 8). Poznámka
    preto rozloží pomer na preklik a cenu kliku; ani nižšie CTR samo nie je dôkaz horšieho zámeru, to ukážu dopyty,
    meranie a výsledok. Porovnanie so slovami, nie podiel na celku: náklady 1:1 a zobrazenia 2:1 sú podielmi 50 % a 67 %."""
    ai = [r for r in table if r["key"] in AI_SOURCES]
    words = [r for r in table if r["key"] == KEYWORD_SOURCE]
    cost, impressions, clicks = (sum(r[k] for r in ai) for k in ("cost", "impressions", "clicks"))
    word_cost, word_impressions, word_clicks = (sum(r[k] for r in words) for k in ("cost", "impressions", "clicks"))
    if clicks < LOOSE_MIN_CLICKS or not cost or not word_cost or not word_impressions or not word_clicks:
        return None
    ratio = (impressions / cost) / (word_impressions / word_cost)
    if ratio < LOOSE_IMPR_RATIO:
        return None
    ctr_ai, ctr_words = clicks / impressions, word_clicks / word_impressions
    cpc_ai, cpc_words = cost / clicks, word_cost / word_clicks
    ctr_part, cpc_part = ctr_words / ctr_ai, cpc_words / cpc_ai
    text = (f"AI Max má na jednotku nákladov {sk_num(ratio, 1)}× viac zobrazení než kľúčové slová. Rozklad: miera prekliku "
            f"{sk_num(ctr_ai * 100, 1)} % oproti {sk_num(ctr_words * 100, 1)} % ({sk_num(ctr_part, 1)}×), cena za klik "
            f"{sk_num(cpc_ai, 2)} oproti {sk_num(cpc_words, 2)} ({sk_num(cpc_part, 1)}×). ")
    if ctr_part >= LOOSE_IMPR_RATIO ** 0.5 >= cpc_part:
        text += ("Rozdiel robí hlavne nižší preklik: AI Max sa zobrazuje na dopytoch, na ktoré ľudia klikajú menej. "
                 "Či je to iný zámer, ukážu až dopyty nižšie a výsledok kampane; nižší preklik sám to nedokazuje.")
    elif cpc_part >= LOOSE_IMPR_RATIO ** 0.5 >= ctr_part:
        text += "Rozdiel robí hlavne lacnejší klik pri podobnom preklikovaní: o voľnejších dopytoch to nehovorí."
    else:
        text += "Prispieva nižší preklik aj lacnejší klik; o zámere dopytov rozhodnú až dopyty nižšie a výsledok."
    return text


def coverage_split(terms: list[dict], keyword_terms: set[str]) -> dict:
    """Rozdelí dopyty AI Max na nové a už pokryté našimi slovami. Dopyty sa porovnávajú bez diakritiky a interpunkcie."""
    sides = {"new": blank(), "covered": blank()}
    seen: dict[str, set] = {"new": set(), "covered": set()}
    for t in terms:
        key = fold(t["term"])
        side = "covered" if key in keyword_terms else "new"
        add_row(sides[side], t)
        seen[side].add(key)
    cost = sides["new"]["cost"] + sides["covered"]["cost"]
    return {side: {**m, "terms": len(seen[side]), "share": m["cost"] / cost if cost else 0.0} for side, m in sides.items()}


def coverage_note(split: dict) -> str | None:
    """Čo z prekryvu plynie. Pod prahom klikov sa záver nerobí."""
    if split["new"]["clicks"] + split["covered"]["clicks"] < LOOSE_MIN_CLICKS:
        return None
    share = split["covered"]["share"]
    text = f"{share * 100:.0f} % nákladov AI Max ide na dopyty, ktoré za {COVERAGE_DAYS} dní prišli aj cez naše slová. "
    if share >= COVERED_HIGH:
        return text + "AI Max platí hlavne za dopyty, ktoré účet pozná: prínos over na celej kampani alebo experimentom a zváž zúženie rozširovania."
    if share <= COVERED_LOW:
        return text + "Ide hlavne o nové dopyty: rozhoduje, či riadok „nové“ plní cieľ."
    return text + "Rozhoduje výsledok riadku „nové“ a porovnanie celej kampane pred zapnutím a po ňom."


def trend_window(today: date) -> tuple[date, date]:
    """Celé týždne pondelok až nedeľa, koniec poslednou celou nedeľou."""
    end = today - timedelta(days=today.weekday() + 1)
    return end - timedelta(days=7 * TREND_WEEKS - 1), end


def signed_pct(new: float, old: float) -> str:
    return f"{(new / old - 1) * 100:+.0f} %".replace("-", "−")


def trend_note(weeks: list[dict], has_value: bool, cur: str = "") -> str | None:
    """Začiatok a koniec dozretých týždňov s AI Max. Posledné týždne sa vynechávajú pre oneskorené konverzie."""
    ripe = [w["ai"] for w in weeks[:-TREND_UNRIPE] if w["ai"]["clicks"] > 0]
    if len(ripe) < MIN_TREND_WEEKS:
        return None
    half = len(ripe) // 2
    early, late = blank(), blank()
    for row in ripe[:half]:
        add_row(early, row)
    for row in ripe[-half:]:
        add_row(late, row)
    if early["clicks"] < MIN_TREND_CLICKS or late["clicks"] < MIN_TREND_CLICKS:
        return None
    cpc_early, cpc_late = early["cost"] / early["clicks"], late["cost"] / late["clicks"]
    unit = f" {cur}" if cur else ""
    text = (f"Prvé {half} dozreté týždne oproti posledným {half}: cena za klik {sk_num(cpc_early, 2)} → {sk_num(cpc_late, 2)}{unit} "
            f"({signed_pct(cpc_late, cpc_early)})")
    if early["conv"] < MIN_TREND_CONV or late["conv"] < MIN_TREND_CONV:
        return text + f". Na porovnanie návratnosti je menej než {MIN_TREND_CONV} konverzií v polovici okna."
    if has_value:
        before, after = early["value"] / early["cost"], late["value"] / late["cost"]
        return text + f", ROAS {before * 100:.0f} → {after * 100:.0f} % ({signed_pct(after, before)})."
    before, after = early["cost"] / early["conv"], late["cost"] / late["conv"]
    return text + f", cena za konverziu {sk_num(before, 2)} → {sk_num(after, 2)}{unit} ({signed_pct(after, before)})."


def group_rows(rows: list[dict], field: str) -> list[dict]:
    """Zoskupí kombinácie podľa stránky alebo nadpisu."""
    groups: dict[str, dict] = {}
    for r in rows:
        g = groups.setdefault(r[field], {**blank(), field: r[field]})
        add_row(g, r)
    return list(groups.values())


def zero_conv_rows(rows: list[dict], cvr: float) -> list[dict]:
    """Riadky bez konverzie nad prahom klikov (3 / CVR kampane), od najdrahších."""
    need = min_clicks(cvr)
    if need is None:
        return []
    need = max(need, MIN_FLAG_CLICKS)
    return sorted([r for r in rows if r["conv"] < 0.5 and r["clicks"] >= need], key=lambda r: -r["cost"])


def suspicious_url(url: str) -> bool:
    path = re.sub(r"^https?://[^/]+", "", url.split("?")[0].lower())
    path = "".join(ch for ch in unicodedata.normalize("NFKD", path) if not unicodedata.combining(ch))
    return bool(BAD_URL.search(path))


# ---------- čítanie ----------

def run(ga, customer_id: str, query: str):
    return ga.search(customer_id=customer_id, query=query)


def fetch_campaigns(ga, customer_id: str, prefix: str | None, brand: list[str]) -> dict[int, dict]:
    campaigns = {}
    portfolio = {}
    for r in run(ga, customer_id, """SELECT bidding_strategy.resource_name, bidding_strategy.target_roas.target_roas,
                 bidding_strategy.target_cpa.target_cpa_micros, bidding_strategy.maximize_conversion_value.target_roas,
                 bidding_strategy.maximize_conversions.target_cpa_micros FROM bidding_strategy"""):
        b = r.bidding_strategy
        roas = b.target_roas.target_roas or b.maximize_conversion_value.target_roas
        cpa = (b.target_cpa.target_cpa_micros or b.maximize_conversions.target_cpa_micros) / 1e6
        portfolio[b.resource_name] = ("roas", roas) if roas else ("cpa", cpa) if cpa else (None, None)
    for r in run(ga, customer_id, """SELECT campaign.id, campaign.name, campaign.status, campaign.serving_status,
                 campaign.bidding_strategy_type, campaign.bidding_strategy, campaign.target_roas.target_roas,
                 campaign.target_cpa.target_cpa_micros, campaign.maximize_conversion_value.target_roas,
                 campaign.maximize_conversions.target_cpa_micros, campaign.ai_max_setting.enable_ai_max,
                 campaign.ai_max_setting.bundling_required, campaign.asset_automation_settings,
                 campaign.aca_migration_date_time, campaign.broad_match_migration_date_time,
                 campaign.network_settings.target_search_network, campaign.text_guidelines.term_exclusions,
                 campaign.text_guidelines.messaging_restrictions
                 FROM campaign WHERE campaign.advertising_channel_type = 'SEARCH' AND campaign.status IN ('ENABLED', 'PAUSED')
                   AND campaign.experiment_type = 'BASE'"""):
        c = r.campaign
        if prefix and not c.name.startswith(prefix):
            continue
        roas = c.target_roas.target_roas or c.maximize_conversion_value.target_roas
        cpa = (c.target_cpa.target_cpa_micros or c.maximize_conversions.target_cpa_micros) / 1e6
        kind, target = ("roas", roas) if roas else ("cpa", cpa) if cpa else portfolio.get(c.bidding_strategy, (None, None))
        auto = automation_state({s.asset_automation_type.name: s.asset_automation_status.name for s in c.asset_automation_settings})
        migrated = "; ".join(t for t in (f"AI Max {c.aca_migration_date_time[:10]}" if c.aca_migration_date_time else "",
                                         f"voľná zhoda {c.broad_match_migration_date_time[:10]}" if c.broad_match_migration_date_time else "") if t)
        campaigns[c.id] = {"id": c.id, "name": c.name, "status": c.status.name, "strategy": c.bidding_strategy_type.name,
                           "target_kind": kind, "target": target, "ai_max": bool(c.ai_max_setting.enable_ai_max),
                           "bundling": c.ai_max_setting.bundling_required.name, **auto, "migrated": migrated,
                           "partners_on": bool(c.network_settings.target_search_network),
                           "term_exclusions": len(c.text_guidelines.term_exclusions),
                           "messaging": len(c.text_guidelines.messaging_restrictions),
                           "is_brand": is_brand_campaign(c.name, brand), "m": blank(), "search": blank(), "partners": blank(),
                           "budget_lost": 0.0, "rank_lost": 0.0, "conv_30": 0.0, "soft": 0.0, "soft_30": 0.0, "soft_categories": {}, "months": {},
                           "groups": 0, "groups_off": 0, "dsa_groups": 0, "brand_exclusion": False, "brand_inclusion": 0,
                           "url_exclusions": 0, "url_inclusions": 0, "locations": 0}
    return campaigns


def fetch_settings(ga, customer_id: str, campaigns: dict[int, dict]) -> None:
    search = "campaign.advertising_channel_type = 'SEARCH'"
    for r in run(ga, customer_id, f"""SELECT campaign.id, ad_group.type, ad_group.ai_max_ad_group_setting.disable_search_term_matching
                 FROM ad_group WHERE {search} AND ad_group.status = 'ENABLED'"""):
        c = campaigns.get(r.campaign.id)
        if c:
            c["groups"] += 1
            c["groups_off"] += bool(r.ad_group.ai_max_ad_group_setting.disable_search_term_matching)
            c["dsa_groups"] += r.ad_group.type_.name == "SEARCH_DYNAMIC_ADS"
    for r in run(ga, customer_id, f"""SELECT campaign.id, campaign_criterion.type, campaign_criterion.negative FROM campaign_criterion
                 WHERE {search} AND campaign_criterion.type IN ('BRAND_LIST', 'WEBPAGE') AND campaign_criterion.status != 'REMOVED'"""):
        c = campaigns.get(r.campaign.id)
        if not c:
            continue
        kind, negative = r.campaign_criterion.type_.name, r.campaign_criterion.negative
        if kind == "BRAND_LIST":
            c["brand_exclusion"] = c["brand_exclusion"] or negative
            c["brand_inclusion"] += not negative
        elif negative:
            c["url_exclusions"] += 1
    for r in run(ga, customer_id, f"""SELECT campaign.id, ad_group_criterion.type FROM ad_group_criterion
                 WHERE {search} AND ad_group_criterion.type IN ('BRAND_LIST', 'WEBPAGE', 'LOCATION')
                   AND ad_group_criterion.status != 'REMOVED'"""):
        c = campaigns.get(r.campaign.id)
        if not c:
            continue
        kind = r.ad_group_criterion.type_.name
        c["brand_inclusion"] += kind == "BRAND_LIST"
        c["url_inclusions"] += kind == "WEBPAGE"
        c["locations"] += kind == "LOCATION"


def fetch_performance(ga, customer_id: str, campaigns: dict[int, dict], start: date, end: date, today: date) -> None:
    window = f"segments.date BETWEEN '{start}' AND '{end}'"
    search = "campaign.advertising_channel_type = 'SEARCH'"
    for r in run(ga, customer_id, f"""SELECT campaign.id, segments.ad_network_type, metrics.clicks, metrics.impressions, metrics.cost_micros,
                 metrics.conversions, metrics.conversions_value FROM campaign WHERE {search} AND {window}"""):
        c = campaigns.get(r.campaign.id)
        if c:
            add(c["m"], r.metrics)
            network = r.segments.ad_network_type.name
            if network == "SEARCH":
                add(c["search"], r.metrics)
            elif network == "SEARCH_PARTNERS":
                add(c["partners"], r.metrics)
    for r in run(ga, customer_id, f"""SELECT campaign.id, metrics.search_budget_lost_impression_share,
                 metrics.search_rank_lost_impression_share FROM campaign WHERE {search} AND {window}"""):
        c = campaigns.get(r.campaign.id)
        if c:
            c["budget_lost"] = r.metrics.search_budget_lost_impression_share
            c["rank_lost"] = r.metrics.search_rank_lost_impression_share
    for r in run(ga, customer_id, f"""SELECT campaign.id, segments.conversion_action_category, metrics.conversions FROM campaign
                 WHERE {search} AND {window} AND metrics.conversions > 0"""):
        c = campaigns.get(r.campaign.id)
        category = r.segments.conversion_action_category.name
        if c and category in SOFT_CATEGORIES:
            c["soft"] += r.metrics.conversions
            c["soft_categories"][category] = c["soft_categories"].get(category, 0.0) + r.metrics.conversions
    # Prah pripravenosti platí na skutočných posledných 30 dní, nie na okno --days prepočítané na mesiac
    # (1 deň s 2 konverziami by bol „60 za 30 dní“; audit 5. 11. 2026, nález 7).
    last30 = f"segments.date BETWEEN '{end - timedelta(days=29)}' AND '{end}'"
    for r in run(ga, customer_id, f"""SELECT campaign.id, segments.conversion_action_category, metrics.conversions FROM campaign
                 WHERE {search} AND {last30} AND metrics.conversions > 0"""):
        c = campaigns.get(r.campaign.id)
        if c:
            key = "soft_30" if r.segments.conversion_action_category.name in SOFT_CATEGORIES else "conv_30"
            c[key] += r.metrics.conversions
    since = date(today.year - 1, today.month, 1)
    for r in run(ga, customer_id, f"""SELECT campaign.id, segments.month, metrics.conversions FROM campaign WHERE {search}
                 AND segments.date BETWEEN '{since}' AND '{end}'"""):
        c = campaigns.get(r.campaign.id)
        if c:
            c["months"][r.segments.month[:7]] = c["months"].get(r.segments.month[:7], 0.0) + r.metrics.conversions


def fetch_terms(ga, customer_id: str, start: date, end: date, ids: set[int]) -> dict:
    """search_term_view po zdroji. Vracia {kampaň: {zdroj: metriky}} a dopyty AI Max s klikom."""
    sources: dict[int, dict] = defaultdict(lambda: defaultdict(blank))
    terms = []
    for r in run(ga, customer_id, f"""SELECT campaign.id, search_term_view.search_term, segments.search_term_match_source, metrics.clicks,
                 metrics.impressions, metrics.cost_micros, metrics.conversions, metrics.conversions_value FROM search_term_view
                 WHERE segments.date BETWEEN '{start}' AND '{end}' AND campaign.advertising_channel_type = 'SEARCH' AND metrics.impressions > 0"""):
        if r.campaign.id not in ids:
            continue
        source = r.segments.search_term_match_source.name
        add(sources[r.campaign.id][source], r.metrics)
        if source in AI_SOURCES and r.metrics.clicks > 0:
            row = {**blank(), "campaign_id": r.campaign.id, "term": r.search_term_view.search_term, "source": source}
            add(row, r.metrics)
            terms.append(row)
    return {"sources": sources, "terms": terms}


def fetch_keyword_terms(ga, customer_id: str, start: date, end: date, prefix: str | None) -> set[str]:
    """Dopyty, ktoré v okne prišli cez naše kľúčové slová v celom účte (pri zdieľanom účte len kampane s prefixom)."""
    out = set()
    for r in run(ga, customer_id, f"""SELECT campaign.name, search_term_view.search_term, segments.search_term_match_source, metrics.impressions
                 FROM search_term_view WHERE segments.date BETWEEN '{start}' AND '{end}'
                   AND campaign.advertising_channel_type = 'SEARCH' AND metrics.impressions > 0"""):
        if r.segments.search_term_match_source.name == KEYWORD_SOURCE and (not prefix or r.campaign.name.startswith(prefix)):
            out.add(fold(r.search_term_view.search_term))
    return out


def fetch_source_weeks(ga, customer_id: str, start: date, end: date, ids: set[int]) -> list[dict]:
    """Viditeľné dopyty kampaní s AI Max po celých týždňoch: AI Max a kľúčové slová. Týždeň bez dát ostáva prázdny."""
    weeks = {(start + timedelta(days=7 * i)).isoformat(): {"ai": blank(), "keywords": blank()} for i in range(TREND_WEEKS)}
    for r in run(ga, customer_id, f"""SELECT campaign.id, segments.week, segments.search_term_match_source, metrics.clicks, metrics.impressions,
                 metrics.cost_micros, metrics.conversions, metrics.conversions_value FROM search_term_view
                 WHERE segments.date BETWEEN '{start}' AND '{end}' AND campaign.advertising_channel_type = 'SEARCH' AND metrics.impressions > 0"""):
        week = weeks.get(r.segments.week)
        source = r.segments.search_term_match_source.name
        if week is None or r.campaign.id not in ids:
            continue
        if source in AI_SOURCES:
            add(week["ai"], r.metrics)
        elif source == KEYWORD_SOURCE:
            add(week["keywords"], r.metrics)
    return [{"week": key, **weeks[key]} for key in sorted(weeks)]


def fetch_combinations(ga, customer_id: str, start: date, end: date, ids: set[int]) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = defaultdict(list)
    for r in run(ga, customer_id, f"""SELECT campaign.id, ai_max_search_term_ad_combination_view.search_term,
                 ai_max_search_term_ad_combination_view.headline, ai_max_search_term_ad_combination_view.landing_page,
                 metrics.clicks, metrics.impressions, metrics.cost_micros, metrics.conversions, metrics.conversions_value
                 FROM ai_max_search_term_ad_combination_view
                 WHERE segments.date BETWEEN '{start}' AND '{end}' AND metrics.clicks > 0"""):
        if r.campaign.id in ids:
            v = r.ai_max_search_term_ad_combination_view
            row = {**blank(), "term": v.search_term, "headline": v.headline, "page": v.landing_page}
            add(row, r.metrics)
            out[r.campaign.id].append(row)
    return out


def fetch_expanded_pages(ga, customer_id: str, start: date, end: date, ids: set[int]) -> dict[int, list[dict]]:
    out: dict[int, dict[str, dict]] = defaultdict(dict)
    for r in run(ga, customer_id, f"""SELECT campaign.id, expanded_landing_page_view.expanded_final_url, metrics.clicks, metrics.impressions,
                 metrics.cost_micros, metrics.conversions, metrics.conversions_value FROM expanded_landing_page_view
                 WHERE segments.date BETWEEN '{start}' AND '{end}' AND metrics.clicks > 0"""):
        if r.campaign.id in ids:
            url = r.expanded_landing_page_view.expanded_final_url.split("?")[0]   # parametre klikov by jednu stránku rozsypali
            row = out[r.campaign.id].setdefault(url, {**blank(), "page": url})
            add(row, r.metrics)
    return {k: list(v.values()) for k, v in out.items()}


# ---------- výpis ----------

def main() -> int:
    parser = argparse.ArgumentParser(description="AI Max for Search: stav, pripravenosť a vyhodnotenie")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--client")
    target.add_argument("--customer-id")
    parser.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    parser.add_argument("--brand")
    parser.add_argument("--competitors")
    parser.add_argument("--days", type=int, default=30)
    goal_arg = parser.add_mutually_exclusive_group()
    goal_arg.add_argument("--goal-roas", type=float, help="cieľ ROAS účtu v %% z briefu pre kampane bez vlastného tROAS")
    goal_arg.add_argument("--goal-cpa", type=float, help="cieľová cena za konverziu z briefu pre kampane bez vlastného tCPA")
    parser.add_argument("--metric", choices=["auto", "value", "conv"], default="auto")
    parser.add_argument("--json")
    args = parser.parse_args()

    if args.client:
        account = next((a for a in load_accounts() if a["client"] == args.client), None)
        if not account:
            print(f"Klient '{args.client}' nie je v konfigurácii. Účet mimo nej: --customer-id a --login-customer-id.", file=sys.stderr)
            return 1
    else:
        account = {"customer_id": args.customer_id.replace("-", ""), "login_customer_id": args.login_customer_id, "brand": []}
    brand = [b.strip() for b in args.brand.split(",") if b.strip()] if args.brand else account.get("brand", [])
    competitors = [c.strip() for c in args.competitors.split(",") if c.strip()] if args.competitors else account.get("competitors", [])

    ga = build_client(account["login_customer_id"]).get_service("GoogleAdsService")
    customer_id, prefix = account["customer_id"], account.get("campaign_prefix")
    today = date.today()
    end = today - timedelta(days=1)
    start = end - timedelta(days=args.days - 1)
    row0 = next(iter(run(ga, customer_id, "SELECT customer.currency_code, customer.descriptive_name FROM customer"))).customer
    cur = row0.currency_code

    campaigns = fetch_campaigns(ga, customer_id, prefix, brand)
    if not campaigns:
        print("Účet nemá Search kampaň. AI Max sa týka len Search kampaní.")
        return 0
    fetch_settings(ga, customer_id, campaigns)
    fetch_performance(ga, customer_id, campaigns, start, end, today)
    total = blank()
    for c in campaigns.values():
        add_row(total, c["m"])
    has_value, source = value_metric(account, total["value"], total["cost"], args.metric)

    def eff(m: dict) -> str:
        if has_value:
            return f"{m['value'] / m['cost'] * 100:.0f} %" if m["cost"] else "—"
        return f"{sk_num(m['cost'] / m['conv'], 2)} {cur}" if m["conv"] >= 0.5 else "—"
    eff_name = "ROAS" if has_value else "Cena za konv."

    goal = ("roas", args.goal_roas / 100) if args.goal_roas else ("cpa", args.goal_cpa) if args.goal_cpa else None
    live = [c for c in campaigns.values() if c["status"] == "ENABLED"]
    ai_all = [c for c in campaigns.values() if c["ai_max"]]
    ai_on = [c for c in ai_all if c["status"] == "ENABLED" and c["m"]["impressions"] > 0]

    print(f"# AI Max — {account.get('name') or row0.descriptive_name or customer_id}\n")
    print(f"Okno {start} až {end} ({args.days} dní), hodnotené cez {metric_text(has_value, source)}, mena {cur}, beh {today}. "
          f"Skript v účte nič nemení. Nástroj je vo vývoji.\n")
    print(f"Search kampane: {len(live)} zapnutých. AI Max: {sum(c['status'] == 'ENABLED' for c in ai_all)} zapnutých kampaní, "
          f"{sum(c['status'] == 'PAUSED' for c in ai_all)} pozastavených.\n")

    print("## 1. Stav\n")
    print(f"| Kampaň | Stav | AI Max | Texty | Rozšírenie URL | Skupiny bez rozširovania | Brand | URL obmedzenia | Pravidlá textov | Stratégia | Náklady | Konverzie | {eff_name} |")
    print("|---|---|---|---|---|---:|---|---|---:|---|---:|---:|---:|")
    for c in sorted(campaigns.values(), key=lambda c: (not c["ai_max"], -c["m"]["cost"])):
        if c["status"] == "PAUSED" and not c["ai_max"] and not c["migrated"]:
            continue
        brand_txt = ("vylúčený" if c["brand_exclusion"] else "") + (" zahrnuté" if c["brand_inclusion"] else "") or "—"
        url_txt = f"{c['url_exclusions']} vyl. / {c['url_inclusions']} zahr." if c["url_exclusions"] or c["url_inclusions"] else "—"
        groups = f"{c['groups_off']} z {c['groups']}" if c["ai_max"] else "—"
        print(f"| {cell(c['name'])}{' (brand)' if c['is_brand'] else ''} | {c['status']} | {'áno' if c['ai_max'] else 'nie'} | {c['text']} | {c['url']} | {groups} | {brand_txt.strip()} "
              f"| {url_txt} | {c['term_exclusions'] + c['messaging'] or '—'} | {cell(strategy_text(c))} | {sk_num(c['m']['cost'])} | {sk_num(c['m']['conv'], 1)} | {eff(c['m'])} |")
    dsa = [c["name"] for c in live if c["dsa_groups"]]
    if dsa:
        print(f"\nDSA skupiny bežia v: {', '.join(dsa)}. Google ich v 2/2027 prevedie sám; postup je v skille `google-ads-search-campaigns`.")
    moved = [c for c in campaigns.values() if c["migrated"]]
    if moved:
        print("\nAutomatické prepnutie Googlom: " + "; ".join(f"{c['name']} ({c['migrated']})" for c in moved) + ".")
    print("\nNenastavené API nevracia. V rozhraní sú texty a rozšírenie URL pri AI Max predvolene zapnuté, v API vypnuté, skutočný stav over pri zmene.")

    print("\n## 2. Nálezy\n")
    if not ai_on:
        print("Žiadna bežiaca kampaň nemá AI Max s návštevnosťou.")
    for c in ai_on:
        items = campaign_findings(c)
        partner = partner_finding(c["search"], c["partners"])
        if partner:
            items.append(f"Partneri: {partner}. Zváž ich vypnutie pre túto kampaň.")
        print(f"**{cell(c['name'])}**" + (": bez nálezu." if not items else ""))
        for item in items:
            print(f"- {item}")
        print()

    print("## 3. Pripravenosť kampaní bez AI Max\n")
    rows = [c for c in live if not c["ai_max"] and not c["is_brand"] and c["m"]["impressions"] > 0]
    if not rows:
        print("Žiadna nebrandová bežiaca kampaň bez AI Max.")
    else:
        goal_note = (f"Kampaniam bez vlastného cieľa sa plnenie meria cieľom účtu {'ROAS ' + sk_num(args.goal_roas) + ' %' if args.goal_roas else 'CPA ' + sk_num(args.goal_cpa, 2) + ' ' + cur}. "
                     if goal else "Kampaň bez vlastného cieľa má plnenie cieľa neoverené: cieľ z briefu zadaj cez `--goal-roas` / `--goal-cpa`. ")
        print(f"Prahy z tabuľky pripravenosti v `search-structure-skill.md`. Všetkých päť bodov = áno, jeden nesplnený = blízko, inak nie; "
              f"nič nesplnené, ale niečo neoverené = overiť (chýbajúce dáta nie sú splnená podmienka). Mäkké akcie v konverziách = nie, "
              f"kým sa meranie neopraví. Konverzie sú skutočných posledných 30 dní bez mäkkých akcií, nezávisle od okna. {goal_note}"
              f"Plnenie cieľa pred zmenou over cez `budget_advisor.py`.\n")
        print("| Kampaň | Konverzie za 30 dní | Strata rozpočet | Strata hodnotenie | Verdikt | Čo chýba | Sezóna |")
        print("|---|---:|---:|---:|---|---|---|")
        for c in sorted(rows, key=lambda c: -c["conv_30"]):
            r = readiness(c, goal)
            print(f"| {cell(c['name'])} | {sk_num(c['conv_30'], 1)} | {c['budget_lost'] * 100:.0f} % | {c['rank_lost'] * 100:.0f} % | {r['verdict']} "
                  f"| {cell(readiness_gap(r))} | {season_warning(c['months'], today) or '—'} |")

    output = {"campaigns": list(campaigns.values()), "ai_max": {}}
    if ai_on:
        ids = {c["id"] for c in ai_on}
        data = fetch_terms(ga, customer_id, start, end, ids)
        combos = fetch_combinations(ga, customer_id, start, end, ids)
        pages = fetch_expanded_pages(ga, customer_id, start, end, ids)

        print("\n## 4. Zdroj dopytu\n")
        print("Z viditeľných dopytov (`search_term_view`). Porovnanie je konverzný pomer zdroja oproti ostatným zdrojom kampane. "
              "Riadok AI Max môže brať aj dopyt, ktorý by prišiel cez slovo, efekt zapnutia z neho neplynie.\n")
        for c in ai_on:
            table = source_table(data["sources"].get(c["id"], {}), c["m"]["cost"], c["m"]["impressions"])
            visible = sum(r["cost"] for r in table)
            print(f"**{cell(c['name'])}**: viditeľných {visible / c['m']['cost'] * 100 if c['m']['cost'] else 0:.0f} % nákladov kampane\n")
            if not table:
                print("Bez viditeľných dopytov.\n")
                continue
            print(f"| Zdroj | Náklady | Podiel nákladov | Podiel zobrazení | Kliky | Konverzie | {eff_name} | Konverzný pomer oproti ostatným |")
            print("|---|---:|---:|---:|---:|---:|---:|---|")
            for r in table:
                print(f"| {r['label']} | {sk_num(r['cost'])} | {r['share'] * 100:.0f} % | {r['impr_share'] * 100:.0f} % | {sk_num(r['clicks'])} | {sk_num(r['conv'], 1)} | {eff(r)} "
                      f"| {r['versus']['text'] if r['versus'] else '—'} |")
            note = loose_traffic_note(table)
            if note:
                print(f"\n{note}")
            print()
            output["ai_max"].setdefault(str(c["id"]), {})["sources"] = table

        print("### Nové a už pokryté dopyty\n")
        print(f"Pokrytý dopyt prišiel za posledných {COVERAGE_DAYS} dní aj cez naše kľúčové slovo v účte. Je to prekryv, nie meranie prírastku: "
              "ukazuje, koľko AI Max platí za dopyty, ktoré účet pozná. Prírastok zmeria porovnanie celej kampane alebo experiment.\n")
        keyword_terms = fetch_keyword_terms(ga, customer_id, end - timedelta(days=COVERAGE_DAYS - 1), end, prefix)
        scopes = [(c["name"], [t for t in data["terms"] if t["campaign_id"] == c["id"]]) for c in ai_on]
        if len(ai_on) > 1:
            scopes.append(("Spolu", data["terms"]))
        scopes = [(name, terms) for name, terms in scopes if terms]
        if not scopes:
            print("Žiadne viditeľné dopyty cez AI Max s klikom.\n")
        else:
            print(f"| Kampaň | Dopyty AI Max | Počet dopytov | Náklady | Podiel nákladov | Kliky | Konverzie | {eff_name} | Konverzný pomer nových oproti pokrytým |")
            print("|---|---|---:|---:|---:|---:|---:|---:|---|")
            for name, terms in scopes:
                split = coverage_split(terms, keyword_terms)
                versus = versus_rest({**split["new"], "clicks": int(split["new"]["clicks"])}, split["covered"], 1)
                for side, label in (("new", "nové"), ("covered", "už pokryté")):
                    m = split[side]
                    print(f"| {cell(name)} | {label} | {sk_num(m['terms'])} | {sk_num(m['cost'])} | {m['share'] * 100:.0f} % | {sk_num(m['clicks'])} | {sk_num(m['conv'], 1)} "
                          f"| {eff(m)} | {versus['text'] if versus and side == 'new' else '—'} |")
            overall = coverage_split(data["terms"], keyword_terms)
            note = coverage_note(overall)
            if note:
                print(f"\n{note}")
            output["coverage"] = overall
            print()

        print("### Vývoj po týždňoch\n")
        trend_start, trend_end = trend_window(today)
        weeks = fetch_source_weeks(ga, customer_id, trend_start, trend_end, ids)
        shown = [w for w in weeks if w["ai"]["clicks"] > 0]
        if not shown:
            print("Za posledných 10 celých týždňov AI Max nemá viditeľné dopyty s klikom.\n")
        else:
            unripe = {w["week"] for w in weeks[-TREND_UNRIPE:]}
            print(f"| Týždeň od | Náklady AI Max | Podiel viditeľných nákladov | Kliky | Cena za klik | Miera konverzie | {eff_name} | Miera konverzie slov |")
            print("|---|---:|---:|---:|---:|---:|---:|---:|")
            for w in shown:
                ai, words = w["ai"], w["keywords"]
                visible = ai["cost"] + words["cost"]
                print(f"| {w['week']}{' (dozrieva)' if w['week'] in unripe else ''} | {sk_num(ai['cost'])} | {ai['cost'] / visible * 100 if visible else 0:.0f} % | {sk_num(ai['clicks'])} "
                      f"| {sk_num(ai['cost'] / ai['clicks'], 2)} | {sk_num(ai['conv'] / ai['clicks'] * 100, 2)} % | {eff(ai)} "
                      f"| {sk_num(words['conv'] / words['clicks'] * 100, 2) + ' %' if words['clicks'] else '—'} |")
            note = trend_note(weeks, has_value, cur)
            print("\n" + (note or "Na porovnanie začiatku a konca je málo dozretých týždňov alebo klikov.") + " Zmena je opis vývoja, nie dôkaz príčiny.\n")

        print("## 5. Partneri vo vyhľadávaní\n")
        print("| Kampaň | Partneri zapnutí | Podiel zobrazení | Konverzie partnerov | Miera konverzie partnerov | Miera vo vyhľadávaní |")
        print("|---|---|---:|---:|---:|---:|")
        for c in ai_on:
            s, p = c["search"], c["partners"]
            impressions = s["impressions"] + p["impressions"]
            print(f"| {cell(c['name'])} | {'áno' if c['partners_on'] else 'nie'} | {p['impressions'] / impressions * 100 if impressions else 0:.0f} % | {sk_num(p['conv'], 1)} "
                  f"| {sk_num(p['conv'] / p['clicks'] * 100 if p['clicks'] else 0, 2)} % | {sk_num(s['conv'] / s['clicks'] * 100 if s['clicks'] else 0, 2)} % |")

        print("\n## 6. Dopyty cez AI Max\n")
        if not brand:
            print("Značka nie je zadaná (`brand` v keyword-monitor-config.json alebo --brand), vlastný brand sa neoddeľuje.")
        if not competitors:
            print("Konkurenti nie sú zadaní (`--competitors` alebo pole `competitors` účtu), v tabuľke ich vyhľadaj očami podľa briefu.")
        names = {c["id"]: c["name"] for c in ai_on}
        ai_terms = sorted(data["terms"], key=lambda t: -t["cost"])
        for label, words in (("vlastný brand", brand), ("konkurenti", competitors)):
            hits = [t for t in ai_terms if words and contains_any(t["term"], words)]
            if hits:
                cost = sum(t["cost"] for t in hits)
                all_cost = sum(t["cost"] for t in ai_terms) or 1
                print(f"**{label.capitalize()} v dopytoch AI Max:** {sk_num(cost)} {cur} ({cost / all_cost * 100:.0f} % viditeľných nákladov AI Max), "
                      + ", ".join(f"„{t['term']}“" for t in hits[:8]) + ".")
        if ai_terms:
            print(f"\n| Dopyt | Kampaň | Zdroj | Náklady | Kliky | Konverzie | {eff_name} |")
            print("|---|---|---|---:|---:|---:|---:|")
            for t in ai_terms[:TOP_TERMS]:
                print(f"| {cell(t['term'])} | {cell(names[t['campaign_id']])} | {'bez slova' if t['source'] == 'AI_MAX_KEYWORDLESS' else 'voľná zhoda'} "
                      f"| {sk_num(t['cost'])} | {sk_num(t['clicks'])} | {sk_num(t['conv'], 1)} | {eff(t)} |")
        else:
            print("Žiadne viditeľné dopyty cez AI Max s klikom.")

        print("\n## 7. Kombinácie a vstupné stránky\n")
        print("Bez konverzie = nad prahom klikov 3 / CVR kampane, pod ním je nula bežná. Metriky kombinácií sa nesčítavajú so zdrojom dopytu. "
              "Vyradiť sa dajú dopyty negatívami, stránky vylúčením URL, text odstránením.\n")
        for c in ai_on:
            rows = combos.get(c["id"], [])
            cvr = c["m"]["conv"] / c["m"]["clicks"] if c["m"]["clicks"] else 0.0
            need = min_clicks(cvr)
            print(f"**{cell(c['name'])}**: {len(rows)} kombinácií s klikom, miera konverzie kampane {sk_num(cvr * 100, 2)} %, prah {max(need, MIN_FLAG_CLICKS) if need else '—'} klikov\n")
            for label, field in (("Stránky", "page"), ("Nadpisy", "headline"), ("Dopyty", "term")):
                bad = zero_conv_rows(group_rows(rows, field), cvr)
                if bad:
                    print(f"- {label} bez konverzie: " + "; ".join(f"{cell(r[field][:80])} ({sk_num(r['clicks'])} kl., {sk_num(r['cost'])} {cur})" for r in bad[:TOP_COMBOS]))
            best = sorted([r for r in rows if r["conv"] >= 1], key=lambda r: -(r["value"] if has_value else r["conv"]))[:5]
            if best:
                print("- Najlepšie kombinácie: " + "; ".join(f"„{r['term']}“ → {cell(r['headline'][:40])} ({sk_num(r['conv'], 1)} konv., {eff(r)})" for r in best))
            odd = [p for p in pages.get(c["id"], []) if suspicious_url(p["page"])]
            if odd:
                print("- Podozrivé vstupné stránky: " + "; ".join(f"{p['page'][:90]} ({sk_num(p['clicks'])} kl., {sk_num(p['cost'])} {cur}, {sk_num(p['conv'], 1)} konv.)" for p in sorted(odd, key=lambda p: -p["cost"])[:TOP_COMBOS]))
            print()
            output["ai_max"].setdefault(str(c["id"]), {})["combinations"] = len(rows)

    if args.json:
        from pathlib import Path
        Path(args.json).write_text(json.dumps(output, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

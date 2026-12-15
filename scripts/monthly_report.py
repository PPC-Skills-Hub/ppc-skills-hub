#!/usr/bin/env python3
"""
Čísla pre mesačný komentár k reportu (Google Ads)
=================================================

ÚČEL
    Pripraví čísla za mesiac (alebo štvrťrok) pre komentár k reportu klienta. Skript počíta, text píše Claude
    podľa `operations/playbooks/mesacny-komentar-skill.md` (command `/mesacny-komentar`). Výstup:

      1. PREHĽAD ÚČTU — mesiac (M) oproti predošlému (P), rovnakému mesiacu minulého roka (Y) a cieľu. Bez cieľa
         sa porovnáva s priemerom troch mesiacov pred M (B) a výstup to pri každom riadku povie. Stav: ✅ splnené,
         🟡 o menej než 10 % horšie, 🔴 o 10 % a viac. Čerpanie len oproti mesačnému rozpočtu z registra (--monthly-budget).
      2. KAMPANE — náklady, podiel, konverzie, efektivita oproti účtu bez značky, zmena oproti P, podiel zobrazení
         a straty, a zaradenie: silná / v norme / pozornosť / málo dát / značka. Pod tabuľkou presné čísla účtu
         a kampaní (M aj P) na kontrolu textu skriptom `client_text_check.py`.
      3. Z ČOHO SÚ KONVERZIE — konverzné akcie v M oproti P: nové, zaniknuté, mäkké (košík, zobrazenie stránky)
         a dvojice dopytových akcií, ktoré môžu rátať ten istý dopyt dvakrát.
      4. ZMENY V MESIACI — z archívu zmien kampaní a rozpočtov (operations/change-archive), s hodnotou pred a po.
         Čo nasledovalo, vyhodnotí `change_impact.py`.
      5. KDE JE PRIESTOR — kampane, ktoré strácajú aspoň 20 % zobrazení pre rozpočet pri efektivite aspoň na úrovni
         účtu, s hornou hranicou konverzií navyše (predpoklad, že efektivita vydrží, čo platí málokedy celé).
      6. ZÁSAH — len keď v období míňal Display, Video alebo Demand Gen: počet oslovených ľudí za účet bez duplicít
         medzi kampaňami (M oproti P), koľkí videli reklamu aspoň 2× a 5×, priemerná frekvencia, rozdelenie po sieti
         a zásah po kampaniach (ich súčet je vyšší než účet, lebo ten istý človek je vo viacerých kampaniach).
      7. PERFORMANCE MAX — len keď v období míňala PMax: na čo sa zobrazovala. Pokrytie viditeľnými dopytmi,
         brand v témach a vo viditeľných dopytoch a výsledok bez viditeľného brandu (výpočet z pmax_review.py),
         8 najväčších tém dopytov oproti predošlému obdobiu (pribudli, vypadli, bez pomenovanej témy) a viditeľné
         dopyty s najviac konverziami. V časti 5 PMax zvlášť: kandidát na viac rozpočtu, keď ju brzdí rozpočet
         (Google BUDGET_CONSTRAINED alebo minutý rozpočet aspoň v tretine dní, rozpočet po dňoch z archívu zmien),
         zaradenie silná / v norme a výsledok bez viditeľného brandu aspoň na úrovni účtu bez brandu; horná hranica
         zo simulácie rozpočtu Googlu (+20 %), ak ju kampaň má.

    Režim --quarter: štvrťrok, ktorý končí mesiacom M (M musí štvrťrok uzatvárať), oproti predošlému štvrťroku
    a rovnakému štvrťroku minulého roka, šesť mesiacov po mesiacoch a kampane s najväčším pohybom konverzií.

    Skript LEN ČÍTA a v účte nič nemení.

POUŽITIE
    python3 scripts/monthly_report.py --client klimaservis                       # posledný celý mesiac
    python3 scripts/monthly_report.py --client svetloshop --month 2026-09 --monthly-budget 9500 --goal-roas 350
    python3 scripts/monthly_report.py --client novostav --goal-cpa 12 --goal-conv 40
    python3 scripts/monthly_report.py --client notebookbazar --month 2026-09 --quarter

    --client          klient z operations/daily-check-config.json
    --customer-id     účet mimo konfigurácie (+ --login-customer-id, --brand)
    --month           YYYY-MM (default: posledný celý mesiac)
    --quarter         štvrťročné hodnotenie (QBR) namiesto mesiaca
    --monthly-budget  mesačný rozpočet Google Ads z briefu klienta (sekcia Budget)
    --goal-roas       cieľ ROAS účtu v % z briefu; --goal-cpa cieľová cena za konverziu; --goal-conv cieľ konverzií
    --metric          auto | value | conv (ako budget_advisor.py)
    --json            uložiť výsledok aj strojovo

OBMEDZENIA
    - Konverzie sú to, čo účet ráta (dopyty, objednávky), nie podpísané zmluvy ani tržby z CRM.
    - Čísla v Data Studiu sa môžu líšiť (iná atribúcia, iný zdroj konverzií, dobiehanie). Pred vložením do reportu
      ich porovnaj.
    - Archív zmien siaha k dátumu v `_pokrytie.json`; staršie zmeny skript nevidí a povie to.
    - Podiel zobrazení len pre vyhľadávacie kampane.
    - PMax: viditeľné dopyty pokrývajú len časť kampane (často okolo polovice nákladov), témy majú aj skryté
      dopyty, ale bez nákladov. Výsledok bez brandu odčíta len viditeľný brand. Simulácia rozpočtu je dnešná
      (posledný týždeň), nie za obdobie reportu; brzda podľa Googlu je dnešný stav.
    - Zásah za účet je z Google Ads API od v26.2 (`metrics.unique_users FROM customer`). Je to odhad Googlu, ráta
      všetky kampane účtu (aj vyhľadávanie) a pri účte s `campaign_prefix` sa neuvádza, lebo by zahŕňal cudzie
      kampane. Zásah dvoch období sa nesčíta (tí istí ľudia). Hodnotu skrytú Googlom (súkromie) skript označí.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import json
import os
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from budget_advisor import (BUDGET_LOST_LIMITED, LEAD_CATEGORIES, SOFT_CATEGORIES, build_client, cell,
                            fetch_simulations, response, sim_days, sk_num)
from change_impact import metric_text, value_metric                 # rovnaký priečinok
from ngram_search_terms import fold                                 # rovnaký priečinok
from search_structure import load_accounts                         # rovnaký priečinok
from landing_page_priority import is_brand_campaign                # spoločné pravidlo brandovej kampane
from pmax_review import theme_brand                                # brand v témach dopytov PMax

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE_DIR = ROOT / "operations" / "change-archive"

AMBER = 0.10              # o menej než 10 % horšie než cieľ = 🟡, inak 🔴
STAR, SOLID = 0.8, 1.2    # cena za konverziu kampane voči účtu bez značky (pri ROAS obrátene)
MIN_CONV_TIER = 5         # pod týmto počtom konverzií je kampaň „málo dát“ (ak nemíňa veľa)
BUDGET_OK = (0.95, 1.05)  # čerpanie ✅
BUDGET_AMBER = (0.85, 1.10)
MOVER_TOP = 5             # štvrťrok: koľko kampaní s najväčším pohybom konverzií vypísať


# ---------- obdobia ----------

def month_start(d: date) -> date:
    return d.replace(day=1)


def add_months(d: date, n: int) -> date:
    y, m = divmod(d.month - 1 + n, 12)
    return date(d.year + y, m + 1, 1)


def month_end(d: date) -> date:
    return add_months(d, 1) - timedelta(days=1)


def periods(month: date, quarter: bool) -> dict[str, tuple[date, date]]:
    """M, P, Y, B (mesiac) alebo Q, PQ, YQ (štvrťrok). Každé obdobie ako (prvý deň, posledný deň)."""
    if quarter:
        q_start = add_months(month, -2)
        return {"Q": (q_start, month_end(month)),
                "PQ": (add_months(q_start, -3), q_start - timedelta(days=1)),
                "YQ": (add_months(q_start, -12), month_end(add_months(month, -12)))}
    return {"M": (month, month_end(month)),
            "P": (add_months(month, -1), month - timedelta(days=1)),
            "Y": (add_months(month, -12), month_end(add_months(month, -12))),
            "B": (add_months(month, -3), month - timedelta(days=1))}


# ---------- výpočty ----------

def blank() -> dict:
    return {"cost": 0.0, "clicks": 0.0, "impressions": 0.0, "conv": 0.0, "value": 0.0}


def total(months: dict[str, dict], start: date, end: date) -> dict:
    """Súčet mesiacov v rozsahu. Pomery sa počítajú až zo súčtov, nikdy sa nepriemerujú."""
    out = blank()
    for key, m in months.items():
        if start.isoformat() <= key <= end.isoformat():
            for k in out:
                out[k] += m[k]
    return out


def efficiency(m: dict, has_value: bool) -> float | None:
    """ROAS (pomer) alebo cena za konverziu."""
    if has_value:
        return m["value"] / m["cost"] if m["cost"] else None
    return m["cost"] / m["conv"] if m["conv"] else None


def grade(actual: float | None, goal: float | None, lower_is_better: bool = False) -> str:
    """✅ splnené, 🟡 o menej než 10 % horšie, 🔴 o 10 % a viac. Bez čísla „—“."""
    if actual is None or not goal:
        return "—"
    miss = (actual - goal) / goal if lower_is_better else (goal - actual) / goal
    if miss <= 0:
        return "✅"
    return "🟡" if miss < AMBER else "🔴"


def budget_grade(spend: float, budget: float | None) -> str:
    if not budget:
        return "—"
    r = spend / budget
    if BUDGET_OK[0] <= r <= BUDGET_OK[1]:
        return "✅"
    return "🟡" if BUDGET_AMBER[0] <= r <= BUDGET_AMBER[1] else "🔴"


def tier(c: dict, yardstick: float | None, account_cpa: float | None, has_value: bool) -> str:
    """Zaradenie kampane voči účtu bez značky (yardstick = jeho ROAS alebo cena za konverziu).

    Pod MIN_CONV_TIER konverziami: „pozornosť“, len keď kampaň minula aspoň 3× cenu za konverziu účtu a (pri ROAS)
    zaostáva; inak „málo dát“. core-ppc-reasoning.md: prvok bez konverzie sa hodnotí až od 3-násobku ceny za konverziu.
    """
    if c.get("brand"):
        return "značka"
    if not yardstick:
        return "—"
    eff = efficiency(c, has_value)
    worse = eff is None or (eff < yardstick / SOLID if has_value else eff > yardstick * SOLID)
    if c["conv"] < MIN_CONV_TIER:
        return "pozornosť" if account_cpa and c["cost"] >= 3 * account_cpa and worse else "málo dát"
    ratio = (yardstick / eff if eff else float("inf")) if has_value else eff / yardstick   # < 1 = lepšia ako účet
    if ratio <= STAR:
        return "silná"
    return "v norme" if ratio <= SOLID else "pozornosť"


def mix_flags(by_action: dict[str, dict], m_key: str, p_key: str) -> dict:
    """Konverzné akcie v M oproti P: nové, zaniknuté, mäkké a kandidáti na dvojité počítanie dopytu."""
    new = [a for a, d in by_action.items() if d["months"].get(m_key, 0) > 0 and d["months"].get(p_key, 0) == 0]
    gone = [a for a, d in by_action.items() if d["months"].get(m_key, 0) == 0 and d["months"].get(p_key, 0) > 0]
    soft = [a for a, d in by_action.items() if d["category"] in SOFT_CATEGORIES and d["months"].get(m_key, 0) > 0]
    by_cat: dict[str, list[str]] = defaultdict(list)
    for a, d in by_action.items():
        if d["category"] in LEAD_CATEGORIES and d["months"].get(m_key, 0) > 0:
            by_cat[d["category"]].append(a)
    double = {cat: names for cat, names in by_cat.items() if len(names) > 1}
    return {"new": sorted(new), "gone": sorted(gone), "soft": sorted(soft), "double": double}


def growth_bound(c: dict) -> float | None:
    """Horná hranica konverzií navyše, ak by kampaň nestrácala zobrazenia pre rozpočet: konv. × strata ÷ podiel."""
    if not c.get("share") or not c.get("lost_budget"):
        return None
    return c["conv"] * c["lost_budget"] / c["share"]


# ---------- Performance Max: dopyty a priestor (časť 7, PMax v časti 5) ----------

PMAX_THEMES_TOP = 8         # témy dopytov vypísané pri kampani
PMAX_TERMS_TOP = 5          # viditeľné dopyty s najviac konverziami
THEME_SHIFT = 3.0           # téma „pribudla / vypadla“: medzi top a v druhom období aspoň 3× menej klikov
CAPPED_SHARE = 0.95         # deň s útratou aspoň 95 % rozpočtu = rozpočet minutý
CAPPED_DAYS_SHARE = 1 / 3   # PMax brzdí rozpočet, keď ho minula aspoň v tretine dní obdobia
MONTH_DAYS = 30.4


def theme_shift(cur: list[dict], prev: list[dict], top: int = PMAX_THEMES_TOP) -> dict:
    """Témy dopytov PMax obdobia oproti predošlému: najväčšie pomenované témy, ktoré medzi nimi pribudli a vypadli
    (v druhom období aspoň THEME_SHIFT× menej klikov alebo chýba) a podiel klikov bez pomenovanej témy."""
    def by_label(rows):
        out = defaultdict(lambda: {"clicks": 0.0, "conv": 0.0})
        for r in rows:
            if r["label"]:
                out[r["label"]]["clicks"] += r["clicks"]
                out[r["label"]]["conv"] += r["conv"]
        return out
    c, p = by_label(cur), by_label(prev)
    top_c = sorted(c, key=lambda k: -c[k]["clicks"])[:top]
    top_p = sorted(p, key=lambda k: -p[k]["clicks"])[:top]
    clicks = sum(r["clicks"] for r in cur)
    return {"top": [{"label": k, **c[k], "prev": p[k]["clicks"] if k in p else 0.0} for k in top_c],
            "new": [k for k in top_c if (p[k]["clicks"] if k in p else 0.0) * THEME_SHIFT <= c[k]["clicks"]] if p else [],
            "gone": [k for k in top_p if (c[k]["clicks"] if k in c else 0.0) * THEME_SHIFT <= p[k]["clicks"]] if c else [],
            "unlabeled": (clicks - sum(v["clicks"] for v in c.values())) / clicks if clicks else 0.0}


def split_brand_terms(terms: list[dict], brand: list[str]) -> tuple[dict, dict]:
    """Viditeľné dopyty kampane spolu a len brandové: ({cost, clicks, conv, value}, {…})."""
    vis, bv = blank(), blank()
    for t in terms:
        is_brand = bool(brand) and any(b in fold(t["term"]) for b in brand)
        for k in ("cost", "clicks", "conv", "value"):
            vis[k] += t[k]
            if is_brand:
                bv[k] += t[k]
    return vis, bv


def without_brand(m: dict, brand_vis: dict) -> dict:
    """Kampaň bez viditeľného brandu. Skrytý brand v nej ostáva: horný odhad ROAS, dolný ceny za konverziu."""
    out = blank()
    for k in out:
        out[k] = max(0.0, m.get(k, 0.0) - brand_vis.get(k, 0.0))
    return out


def budget_by_day(current: float, changes: list[tuple[str, float, float]], days: list[date]) -> dict[date, float]:
    """Denný rozpočet kampane v jednotlivé dni z dnešného rozpočtu a zmien z archívu [(deň, pred, po)].
    Zmena platí od nasledujúceho dňa (v deň zmeny väčšinou bežal starý rozpočet). Pred prvou zmenou platí jej „pred“."""
    ch = sorted(changes)
    out = {}
    for d in days:
        done = [c for c in ch if c[0] < d.isoformat()]
        if done:
            out[d] = done[-1][2]
        elif ch:
            out[d] = ch[0][1]
        else:
            out[d] = current
    return out


def capped_days(daily_cost: dict[date, float], budgets: dict[date, float]) -> int:
    """Dni, keď kampaň minula aspoň CAPPED_SHARE denného rozpočtu platného v ten deň."""
    return sum(1 for d, cost in daily_cost.items() if budgets.get(d) and cost >= CAPPED_SHARE * budgets[d])


def pmax_room(c: dict, constrained: bool, capped: int, days: int, rest_eff: float | None, yard: float | None,
              has_value: bool) -> tuple[bool, str]:
    """Je PMax kandidát na viac rozpočtu? Brzdí ju rozpočet (Google alebo minutý rozpočet v tretine dní), zaradenie
    silná / v norme a výsledok bez viditeľného brandu aspoň na úrovni účtu bez brandu. (áno/nie, dôvod)."""
    brake = constrained or (days and capped >= CAPPED_DAYS_SHARE * days)
    if not brake:
        return False, "rozpočet nebrzdí"
    if c["tier"] not in ("silná", "v norme"):
        return False, f"zaradenie „{c['tier']}“"
    if rest_eff is None or yard is None:
        return True, "výsledok bez brandu sa nedá posúdiť"
    ok = rest_eff >= yard if has_value else rest_eff <= yard
    return (True, "aj bez viditeľného brandu na úrovni účtu") if ok else \
        (False, "výsledok nesie brand: bez viditeľného brandu pod úrovňou účtu, rast by išiel hlavne z brandu")


# ---------- čítanie dát ----------

def fetch_account_months(ga, customer_id: str, start: date, end: date, prefix: str | None) -> dict[str, dict]:
    """Účet po mesiacoch. Pri zdieľanom účte (prefix) sa sčítavajú kampane s prefixom."""
    query = f"""
        SELECT campaign.name, segments.month, metrics.cost_micros, metrics.clicks, metrics.impressions,
               metrics.conversions, metrics.conversions_value
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.experiment_type = 'BASE' AND metrics.impressions > 0
    """
    months: dict[str, dict] = defaultdict(blank)
    for row in ga.search(customer_id=customer_id, query=query):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        add_row(months[row.segments.month], row.metrics)
    return dict(months)


def add_row(target: dict, m) -> None:
    target["cost"] += m.cost_micros / 1e6
    target["clicks"] += m.clicks
    target["impressions"] += m.impressions
    target["conv"] += m.conversions
    target["value"] += m.conversions_value


def fetch_campaigns(ga, customer_id: str, start: date, end: date, prefix: str | None) -> dict[str, dict]:
    """Kampane po mesiacoch: id → {name, channel, months: {mesiac: metriky}}."""
    query = f"""
        SELECT campaign.id, campaign.name, campaign.advertising_channel_type, segments.month,
               metrics.cost_micros, metrics.clicks, metrics.impressions, metrics.conversions, metrics.conversions_value
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.experiment_type = 'BASE' AND metrics.impressions > 0
    """
    out: dict[str, dict] = {}
    for row in ga.search(customer_id=customer_id, query=query):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        c = out.setdefault(str(row.campaign.id), {"id": str(row.campaign.id), "name": row.campaign.name,
                                                  "channel": row.campaign.advertising_channel_type.name,
                                                  "months": defaultdict(blank)})
        add_row(c["months"][row.segments.month], row.metrics)
    return out


def fetch_impression_share(ga, customer_id: str, start: date, end: date) -> dict[str, dict]:
    """Podiel zobrazení vyhľadávacích kampaní za celé obdobie (pomery sa nesčítavajú po mesiacoch)."""
    query = f"""
        SELECT campaign.id, metrics.search_impression_share, metrics.search_budget_lost_impression_share,
               metrics.search_rank_lost_impression_share
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.advertising_channel_type = 'SEARCH' AND metrics.impressions > 0
    """
    return {str(r.campaign.id): {"share": r.metrics.search_impression_share,
                                 "lost_budget": r.metrics.search_budget_lost_impression_share,
                                 "lost_rank": r.metrics.search_rank_lost_impression_share}
            for r in ga.search(customer_id=customer_id, query=query)}


def fetch_mix(ga, customer_id: str, start: date, end: date, prefix: str | None) -> dict[str, dict]:
    """Konverzie po akciách a mesiacoch (len akcie v stĺpci Konverzie)."""
    query = f"""
        SELECT campaign.name, segments.month, segments.conversion_action_name, segments.conversion_action_category,
               metrics.conversions
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.experiment_type = 'BASE' AND metrics.conversions > 0
    """
    out: dict[str, dict] = {}
    for row in ga.search(customer_id=customer_id, query=query):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        a = out.setdefault(row.segments.conversion_action_name,
                           {"category": row.segments.conversion_action_category.name, "months": defaultdict(float)})
        a["months"][row.segments.month] += row.metrics.conversions
    return out


REACH_CHANNELS = {"DISPLAY", "VIDEO", "DEMAND_GEN"}   # sekcia Zásah sa ukáže, len keď niektorý z nich míňal
REACH_STATE_NOTES = {"PRIVACY_SUPPRESSION": "skryté Googlom pre súkromie", "QUALITY_SUPPRESSION": "skryté Googlom pre kvalitu dát",
                     "LOW_QUALITY": "nízka kvalita odhadu", "DATE_RANGE_BEYOND_RETENTION": "obdobie staršie než 3 roky"}


def reach_note(states: list[str]) -> str:
    """Výhrada k zásahu zo stavov metriky (ReachMetricState); "" pri COMPLETE alebo bez stavu."""
    return ", ".join(REACH_STATE_NOTES[x] for x in states if x in REACH_STATE_NOTES)


def reach_row(m) -> dict:
    """Zásah z riadku API: ľudia, 2+, 5+, zobrazenia a výhrada Googlu k hodnote (metrics.unique_users_info)."""
    return {"users": m.unique_users, "two": m.unique_users_two_plus, "five": m.unique_users_five_plus,
            "impressions": m.impressions,
            "note": reach_note([x.name for x in m.unique_users_info.reach_metric_states])}


def fetch_reach(ga, customer_id: str, start: date, end: date, by_network: bool = False) -> list[dict]:
    """Zásah za účet (bez duplicít medzi kampaňami), voliteľne po sieti. Jedno obdobie = jeden dotaz: zásah sa
    nedá sčítať po dňoch ani mesiacoch."""
    seg = "segments.ad_network_type, " if by_network else ""
    rows = ga.search(customer_id=customer_id, query=f"""
        SELECT {seg}metrics.unique_users, metrics.unique_users_two_plus, metrics.unique_users_five_plus,
               metrics.unique_users_info, metrics.impressions
        FROM customer WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'""")
    return [reach_row(r.metrics) | ({"network": r.segments.ad_network_type.name} if by_network else {}) for r in rows]


def fetch_campaign_reach(ga, customer_id: str, start: date, end: date, prefix: str | None) -> list[dict]:
    rows = ga.search(customer_id=customer_id, query=f"""
        SELECT campaign.name, campaign.advertising_channel_type, metrics.unique_users, metrics.unique_users_two_plus,
               metrics.unique_users_five_plus, metrics.unique_users_info, metrics.impressions, metrics.cost_micros
        FROM campaign WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.experiment_type = 'BASE' AND metrics.impressions > 0""")
    return [reach_row(r.metrics) | {"name": r.campaign.name, "channel": r.campaign.advertising_channel_type.name,
                                    "cost": r.metrics.cost_micros / 1e6}
            for r in rows if not prefix or r.campaign.name.startswith(prefix)]


def frequency(r: dict) -> float | None:
    """Priemerný počet zobrazení na osloveného človeka."""
    return r["impressions"] / r["users"] if r["users"] else None


def overlap(account_users: float, campaign_rows: list[dict]) -> float | None:
    """O koľko je súčet zásahu kampaní vyšší než zásah účtu (podiel ľudí rátaných viackrát). None bez dát."""
    summed = sum(r["users"] for r in campaign_rows)
    return 1 - account_users / summed if summed and account_users else None


def archive_changes(client: str | None, start: date, end: date) -> tuple[list[dict], str | None]:
    """Zmeny kampaní a rozpočtov z archívu v období a dátum, odkedy archív klienta pokrýva."""
    if not client:
        return [], None
    coverage = None
    cov_path = ARCHIVE_DIR / "_pokrytie.json"
    if cov_path.exists():
        coverage = json.loads(cov_path.read_text(encoding="utf-8")).get(client, {}).get("od")
    path = ARCHIVE_DIR / f"{client}.csv"
    if not path.exists():
        return [], coverage
    rows = []
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            if start.isoformat() <= r["cas"][:10] <= end.isoformat():
                rows.append({"day": r["cas"][:10], "campaign": r["kampan"], "lever": r["paka"],
                             "before": r["pred"], "after": r["po"], "unit": r["jednotka"], "source": r["cez"]})
    return sorted(rows, key=lambda r: r["day"]), coverage


def fetch_pmax_terms(ga, customer_id: str, start: date, end: date) -> dict[str, list[dict]]:
    """Viditeľné dopyty kampaní PMax (campaign_search_term_view): kampaň → [{term, cost, clicks, conv, value}]."""
    out: dict[str, dict[str, dict]] = defaultdict(dict)
    for r in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.id, campaign_search_term_view.search_term, metrics.clicks, metrics.cost_micros,
                   metrics.conversions, metrics.conversions_value
            FROM campaign_search_term_view
            WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
              AND campaign.advertising_channel_type = 'PERFORMANCE_MAX'"""):
        t = out[str(r.campaign.id)].setdefault(r.campaign_search_term_view.search_term,
                                               {"term": r.campaign_search_term_view.search_term, **blank()})
        t["cost"] += r.metrics.cost_micros / 1e6
        t["clicks"] += r.metrics.clicks
        t["conv"] += r.metrics.conversions
        t["value"] += r.metrics.conversions_value
    return {k: list(v.values()) for k, v in out.items()}


def fetch_themes(ga, customer_id: str, campaign_id: str, start: date, end: date) -> list[dict]:
    """Témy dopytov kampane (campaign_search_term_insight, aj skryté dopyty, bez nákladov). Po jednej kampani."""
    return [{"label": r.campaign_search_term_insight.category_label, "clicks": float(r.metrics.clicks),
             "conv": r.metrics.conversions}
            for r in ga.search(customer_id=customer_id, query=f"""
                SELECT campaign_search_term_insight.category_label, metrics.clicks, metrics.conversions
                FROM campaign_search_term_insight
                WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
                  AND campaign_search_term_insight.campaign_id = '{campaign_id}'""")]


def fetch_pmax_state(ga, customer_id: str, ids: list[str], start: date, end: date) -> dict[str, dict]:
    """PMax kampane: dnešný rozpočet, brzda podľa Googlu a denná útrata v období."""
    out = {i: {"budget": 0.0, "shared": False, "constrained": False, "daily": {}} for i in ids}
    id_list = ", ".join(ids)
    for r in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.id, campaign.primary_status_reasons, campaign_budget.amount_micros,
                   campaign_budget.explicitly_shared
            FROM campaign WHERE campaign.id IN ({id_list})"""):
        o = out[str(r.campaign.id)]
        o["budget"] = r.campaign_budget.amount_micros / 1e6
        o["shared"] = r.campaign_budget.explicitly_shared
        o["constrained"] = "BUDGET_CONSTRAINED" in {x.name for x in r.campaign.primary_status_reasons}
    for r in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.id, segments.date, metrics.cost_micros FROM campaign
            WHERE campaign.id IN ({id_list}) AND segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'"""):
        out[str(r.campaign.id)]["daily"][date.fromisoformat(r.segments.date)] = r.metrics.cost_micros / 1e6
    return out


def archive_budget_changes(client: str | None, campaign_id: str) -> list[tuple[str, float, float]]:
    """Zmeny rozpočtu kampane z archívu: [(deň, pred, po)]."""
    path = ARCHIVE_DIR / f"{client}.csv"
    if not client or not path.exists():
        return []
    out = []
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            if r["kampan_id"] == campaign_id and r["paka"] == "rozpocet":
                try:
                    out.append((r["cas"][:10], float(r["pred"]), float(r["po"])))
                except ValueError:
                    continue
    return out


# ---------- výpis ----------

def exact_numbers(rows_c: list[dict], main_sum: dict, prev_sum: dict, main_key: str, prev_key: str,
                  has_value: bool) -> None:
    """Presné čísla účtu a kampaní (náklady na centy, zobrazenia, CTR, cena za klik, zmeny na desatiny), aby sa
    komentár dal overiť `client_text_check.py --numbers` aj tam, kde tabuľky vyššie čísla zaokrúhľujú."""
    def fmt(m: dict) -> str:
        parts = [f"náklady {sk_num(m['cost'], 2)}", f"zobrazenia {sk_num(m['impressions'])}",
                 f"kliky {sk_num(m['clicks'])}",
                 f"CTR {pct(m['clicks'] / m['impressions'], 1) if m['impressions'] else '—'}",
                 f"cena za klik {sk_num(m['cost'] / m['clicks'], 2) if m['clicks'] else '—'}",
                 f"konverzie {sk_num(m['conv'], 1)}"]
        if has_value:
            parts.append(f"hodnota {sk_num(m['value'], 2)}")
        return " · ".join(parts)

    def delta(a: dict, b: dict) -> str:
        keys = [("náklady", "cost"), ("zobrazenia", "impressions"), ("kliky", "clicks"), ("konverzie", "conv")]
        return ", ".join(f"{name} {(a[k] - b[k]) / b[k] * 100:+.1f} %".replace(".", ",")
                         for name, k in keys if b.get(k))

    print(f"\n### Presné čísla (na kontrolu textu pre klienta)\n")
    print(f"- **Účet** {main_key}: {fmt(main_sum)} | {prev_key}: {fmt(prev_sum)} | zmena: {delta(main_sum, prev_sum) or '—'}")
    for c in rows_c:
        print(f"- {cell(c['name'])} {main_key}: {fmt(c)} | {prev_key}: {fmt(c['prev'])} | zmena: "
              f"{delta(c, c['prev']) or '—'}")


def pct(x: float | None, decimals: int = 0) -> str:
    return "—" if x is None else f"{x * 100:.{decimals}f} %".replace(".", ",")


def change(a: float | None, b: float | None) -> str:
    if a is None or not b:
        return "—"
    return f"{(a - b) / b * 100:+.0f} %".replace(".", ",")


def eff_text(x: float | None, has_value: bool) -> str:
    if x is None:
        return "—"
    return pct(x) if has_value else sk_num(x, 2)


def scorecard(rows: list[tuple[str, dict]], has_value: bool, goals: dict, bench_label: str | None,
              bench: dict | None, monthly_budget: float | None, months: int = 1) -> None:
    """Riadky metrík; stĺpce = obdobia z `rows` (prvé je hodnotené), potom cieľ alebo priemer a stav.

    `months`: počet mesiacov hodnoteného obdobia (štvrťrok 3). Mesačný rozpočet a mesačný cieľ konverzií sa ním
    násobia, aby sa štvrťrok neporovnával s mesačnou sumou."""
    main = rows[0][1]
    heads = " | ".join(label for label, _ in rows)
    print(f"| Metrika | {heads} | Zmena oproti {rows[1][0]} | Cieľ alebo meradlo | Stav |")
    print("|---|" + "---:|" * len(rows) + "---:|---|---|")
    times = f" × {months}" if months > 1 else ""

    def line(name, getter, fmt, goal=None, source="", lower=False, status=None):
        vals = [getter(m) for _, m in rows]
        cells = " | ".join(fmt(v) for v in vals)
        target = f"{fmt(goal)} ({source})" if goal else "—"
        state = status if status is not None else grade(vals[0], goal, lower)
        print(f"| {name} | {cells} | {change(vals[0], vals[1])} | {target} | {state} |")

    bench_conv = bench["conv"] / 3 if bench else None
    bench_eff = efficiency(bench, has_value) if bench else None
    b_src = bench_label or "priemer"

    def pick(goal_key: str, bench_value, scale: int = 1):
        if goals.get(goal_key):
            return goals[goal_key] * scale, "cieľ" + (times if scale > 1 else "")
        return (bench_value, b_src) if bench_value else (None, "")

    budget = monthly_budget * months if monthly_budget else None
    # Náklady sa hodnotia ako čerpanie (pásmo okolo rozpočtu), nie „viac je lepšie“: podčerpanie aj prečerpanie je odchýlka.
    line("Náklady", lambda m: m["cost"], lambda v: sk_num(v), budget, "rozpočet" + times,
         status=budget_grade(main["cost"], budget))
    line("Konverzie", lambda m: m["conv"], lambda v: sk_num(v, 1), *pick("conv", bench_conv, months))
    if has_value:
        line("Hodnota konverzií", lambda m: m["value"], lambda v: sk_num(v))
        line("ROAS", lambda m: efficiency(m, True), lambda v: eff_text(v, True), *pick("roas", bench_eff))
    else:
        goal, src = pick("cpa", bench_eff)
        line("Cena za konverziu", lambda m: efficiency(m, False), lambda v: eff_text(v, False), goal, src, lower=True)
    line("Kliky", lambda m: m["clicks"], lambda v: sk_num(v))
    line("CTR", lambda m: m["clicks"] / m["impressions"] if m["impressions"] else None, lambda v: pct(v, 1))
    line("Konverzný pomer", lambda m: m["conv"] / m["clicks"] if m["clicks"] else None, lambda v: pct(v, 1))
    line("Cena za klik", lambda m: m["cost"] / m["clicks"] if m["clicks"] else None, lambda v: sk_num(v, 2))
    if budget:
        print(f"\nČerpanie: {sk_num(main['cost'])} z {sk_num(budget)} ({pct(main['cost'] / budget)}) "
              f"{budget_grade(main['cost'], budget)}. Pri nákladoch je v stĺpci cieľa rozpočet"
              + (f" (mesačný × {months})" if months > 1 else "")
              + "; stav čerpania je ✅ pri 95–105 %, 🟡 pri 85–95 % alebo 105–110 %.")
    if months > 1 and goals.get("conv"):
        print(f"Cieľ konverzií je mesačný, za obdobie sa porovnáva × {months}.")
    if bench_label:
        print("\nKde chýba cieľ, meradlom je priemer troch mesiacov pred M (B): konverzie mesačne, efektivita zo súčtu "
              "troch mesiacov. V komentári to napíš pri čísle, nie ako cieľ klienta.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Čísla pre mesačný komentár k reportu (Google Ads)")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--client")
    target.add_argument("--customer-id")
    parser.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    parser.add_argument("--brand", help="časti značky oddelené čiarkou")
    parser.add_argument("--month", help="YYYY-MM, default posledný celý mesiac")
    parser.add_argument("--quarter", action="store_true")
    parser.add_argument("--monthly-budget", type=float)
    parser.add_argument("--goal-roas", type=float)
    parser.add_argument("--goal-cpa", type=float)
    parser.add_argument("--goal-conv", type=float)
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
        account = {"client": None, "name": None, "customer_id": args.customer_id,
                   "login_customer_id": args.login_customer_id}
    if args.brand:
        account["brand"] = [b.strip() for b in args.brand.split(",") if b.strip()]
    brand = [fold(b) for b in account.get("brand") or [] if fold(b)]

    today = date.today()
    month = (date.fromisoformat(args.month + "-01") if args.month else add_months(month_start(today), -1))
    if month_end(month) >= today:
        print("Mesiac ešte neskončil; komentár sa píše za celý mesiac.")
        return 1
    if args.quarter and month.month % 3:
        print("Pri --quarter musí --month uzatvárať štvrťrok (03, 06, 09, 12).")
        return 1
    per = periods(month, args.quarter)
    first = min(s for s, _ in per.values())
    last = max(e for _, e in per.values())

    ga = build_client(account.get("login_customer_id") or os.environ["GOOGLE_ADS_CUSTOMER_ID"]) \
        .get_service("GoogleAdsService")
    customer_id, prefix = account["customer_id"], account.get("campaign_prefix")
    cust = next(iter(ga.search(customer_id=customer_id,
                               query="SELECT customer.currency_code, customer.descriptive_name FROM customer"))).customer
    months = fetch_account_months(ga, customer_id, first, last, prefix)
    main_key = "Q" if args.quarter else "M"
    prev_key = "PQ" if args.quarter else "P"
    year_key = "YQ" if args.quarter else "Y"
    sums = {k: total(months, s, e) for k, (s, e) in per.items()}
    main_sum = sums[main_key]
    if not main_sum["cost"]:
        print(f"Účet v období {per[main_key][0]} až {per[main_key][1]} nič neminul.")
        return 0
    has_value, metric_source = value_metric(account, main_sum["value"], main_sum["cost"], args.metric)
    goals = {"conv": args.goal_conv, "roas": args.goal_roas / 100 if args.goal_roas else None, "cpa": args.goal_cpa}

    name = account.get("name") or cust.descriptive_name
    label = (f"{per[main_key][0].year} Q{(per[main_key][0].month - 1) // 3 + 1}" if args.quarter
             else per[main_key][0].strftime("%Y-%m"))
    print(f"# {name} — čísla pre {'štvrťročné hodnotenie' if args.quarter else 'mesačný komentár'} {label}\n")
    print(f"Mena {cust.currency_code} · hodnotené cez {metric_text(has_value, metric_source)} · obdobia: "
          + ", ".join(f"{k} {s.isoformat()} až {e.isoformat()}" for k, (s, e) in per.items())
          + f" · beh {today.isoformat()}. Skript v účte nič nemení. Konverzie = čo účet ráta, nie zákazky.\n")

    # --- 1 ---
    print(f"## 1. Prehľad účtu\n")
    rows = [(main_key, main_sum), (prev_key, sums[prev_key]), (year_key, sums[year_key])]
    bench = sums.get("B")
    scorecard(rows, has_value, goals, "Priemer B" if bench else None, bench, args.monthly_budget,
              3 if args.quarter else 1)
    if not sums[year_key]["cost"]:
        print(f"\n{year_key}: účet vtedy nebežal alebo nemal náklady, medziročné porovnanie chýba.")
    if args.quarter:
        print("\n### Po mesiacoch (predošlý a tento štvrťrok)\n")
        print("| Mesiac | Náklady | Konverzie | " + ("ROAS |" if has_value else "Cena za konv. |"))
        print("|---|---:|---:|---:|")
        m = per["PQ"][0]
        while m <= per["Q"][1]:
            mm = months.get(m.isoformat(), blank())
            print(f"| {m.strftime('%Y-%m')} | {sk_num(mm['cost'])} | {sk_num(mm['conv'], 1)} | "
                  f"{eff_text(efficiency(mm, has_value), has_value)} |")
            m = add_months(m, 1)

    # --- 2 ---
    campaigns = fetch_campaigns(ga, customer_id, per[prev_key][0], per[main_key][1], prefix)
    shares = fetch_impression_share(ga, customer_id, *per[main_key])
    rows_c = []
    for c in campaigns.values():
        cur = total(c["months"], *per[main_key])
        if not cur["cost"]:
            continue
        prev = total(c["months"], *per[prev_key])
        rows_c.append({**cur, "id": c["id"], "name": c["name"], "channel": c["channel"], "prev": prev,
                       "brand": is_brand_campaign(c["name"], brand),     # aj „nonbrand“ / „bez brandu“ správne
                       **shares.get(c["id"], {})})
    nonbrand = blank()
    for c in rows_c:
        if not c["brand"]:
            for k in nonbrand:
                nonbrand[k] += c[k]
    yard = efficiency(nonbrand, has_value)
    account_cpa = efficiency(nonbrand, False)
    for c in rows_c:
        c["tier"] = tier(c, yard, account_cpa, has_value)
    rows_c.sort(key=lambda c: -c["cost"])
    print(f"\n## 2. Kampane ({main_key})\n")
    print(f"Meradlo zaradenia: účet bez značky, {'ROAS' if has_value else 'cena za konverziu'} "
          f"{eff_text(yard, has_value)}. Silná = aspoň o {(1 - STAR) * 100:.0f} % lepšia, v norme = do "
          f"{(SOLID - 1) * 100:.0f} % horšia, pozornosť = horšia, alebo pod {MIN_CONV_TIER} konverziami pri nákladoch "
          f"aspoň 3× ceny za konverziu účtu.\n")
    print("| Kampaň | Náklady | Podiel | Konverzie | " + ("ROAS" if has_value else "Cena za konv.")
          + f" | Konverzie oproti {prev_key} | Podiel zobrazení | Strata rozpočet / hodnotenie | Zaradenie |")
    print("|---|---:|---:|---:|---:|---:|---:|---|---|")
    for c in rows_c:
        lost = (f"{pct(c.get('lost_budget'))} / {pct(c.get('lost_rank'))}" if c.get("share") else "—")
        print(f"| {cell(c['name'])} | {sk_num(c['cost'])} | {pct(c['cost'] / main_sum['cost'])} | {sk_num(c['conv'], 1)} "
              f"| {eff_text(efficiency(c, has_value), has_value)} | {change(c['conv'], c['prev']['conv'])} "
              f"| {pct(c.get('share')) if c.get('share') else '—'} | {lost} | {c['tier']} |")
    exact_numbers(rows_c, main_sum, sums[prev_key], main_key, prev_key, has_value)
    if args.quarter:
        movers = sorted(rows_c, key=lambda c: -abs(c["conv"] - c["prev"]["conv"]))[:MOVER_TOP]
        print(f"\nNajväčší pohyb konverzií Q oproti PQ: "
              + cell("; ".join(f"{c['name']} {sk_num(c['prev']['conv'], 1)} → {sk_num(c['conv'], 1)}" for c in movers)))

    # --- 3 ---
    mix = fetch_mix(ga, customer_id, per[prev_key][0], per[main_key][1], prefix)
    m_months = [m for m in months if per[main_key][0].isoformat() <= m <= per[main_key][1].isoformat()]
    p_months = [m for m in months if per[prev_key][0].isoformat() <= m <= per[prev_key][1].isoformat()]
    for a in mix.values():                     # sčítanie mesiacov obdobia (štvrťrok má tri)
        a["months"] = {"main": sum(v for k, v in a["months"].items() if k in m_months),
                       "prev": sum(v for k, v in a["months"].items() if k in p_months)}
    flags = mix_flags(mix, "main", "prev")
    print(f"\n## 3. Z čoho sú konverzie ({main_key} oproti {prev_key})\n")
    print(f"| Konverzná akcia | Kategória | {main_key} | Podiel | {prev_key} |")
    print("|---|---|---:|---:|---:|")
    conv_total = sum(a["months"]["main"] for a in mix.values()) or None
    for name_, a in sorted(mix.items(), key=lambda x: -x[1]["months"]["main"]):
        print(f"| {cell(name_)} | {a['category']} | {sk_num(a['months']['main'], 1)} "
              f"| {pct(a['months']['main'] / conv_total) if conv_total else '—'} | {sk_num(a['months']['prev'], 1)} |")
    notes = []
    if flags["new"]:
        notes.append(f"nové v {main_key}: {', '.join(flags['new'])}")
    if flags["gone"]:
        notes.append(f"v {main_key} bez konverzií, v {prev_key} áno: {', '.join(flags['gone'])}")
    if flags["soft"]:
        notes.append(f"mäkké akcie v konverziách (nie sú dopyt ani nákup): {', '.join(flags['soft'])}")
    for cat, names in flags["double"].items():
        notes.append(f"možné dvojité počítanie ({cat}): {', '.join(names)}, over, či nerátajú ten istý dopyt")
    print("\n" + ("\n".join(f"- {n}" for n in notes) if notes else "Zloženie konverzií sa nezmenilo."))

    # --- 4 ---
    changes, coverage = archive_changes(account.get("client"), *per[main_key])
    print(f"\n## 4. Zmeny v kampaniach a rozpočtoch ({main_key})\n")
    if coverage and coverage > per[main_key][0].isoformat():
        print(f"Archív zmien pokrýva až od {coverage}; skoršie zmeny v období skript nevidí, doplň ich z logu.\n")
    if changes:
        print("| Deň | Kampaň | Páka | Pred | Po | Cez |")
        print("|---|---|---|---|---|---|")
        for r in changes:
            print(f"| {r['day']} | {cell(r['campaign'])} | {r['lever']} | {cell(r['before'])} {r['unit']} "
                  f"| {cell(r['after'])} {r['unit']} | {r['source']} |")
        print("\nČo po zmene nasledovalo: `python3 scripts/change_impact.py --client <klient>`. Zmeny reklám, "
              "kľúčových slov, negatív a merania archív nemá, sú v logu klienta.")
    else:
        print("V archíve nie sú zmeny kampaní ani rozpočtov za obdobie" + ("" if account.get("client") else
              " (účet mimo konfigurácie archív nemá)") + ". Zmeny textov, slov a merania hľadaj v logu klienta.")

    # --- PMax: dopyty a priestor (časť 7 a PMax v časti 5) ---
    pmax_rows = [c for c in rows_c if c["channel"] == "PERFORMANCE_MAX"]
    pmax: dict[str, dict] = {}
    pmax_error = None
    if pmax_rows:
        try:
            terms_m = fetch_pmax_terms(ga, customer_id, *per[main_key])
            terms_p = fetch_pmax_terms(ga, customer_id, *per[prev_key])
            state = fetch_pmax_state(ga, customer_id, [c["id"] for c in pmax_rows], *per[main_key])
            try:
                sims = fetch_simulations(ga, customer_id)
            except Exception:  # noqa: BLE001 — simulácia je doplnok
                sims = {}
            p_start, p_end = per[main_key]
            pdays = [p_start + timedelta(days=i) for i in range((p_end - p_start).days + 1)]
            for c in pmax_rows:
                vis, bv = split_brand_terms(terms_m.get(c["id"], []), brand)
                rest = without_brand(c, bv)
                themes_m = fetch_themes(ga, customer_id, c["id"], *per[main_key])
                themes_p = fetch_themes(ga, customer_id, c["id"], *per[prev_key])
                st = state[c["id"]]
                budgets = budget_by_day(st["budget"], archive_budget_changes(account.get("client"), c["id"]), pdays)
                capped = capped_days(st["daily"], budgets)
                rest_eff = efficiency(rest, has_value)
                room, why = pmax_room(c, st["constrained"], capped, len(pdays), rest_eff, yard, has_value)
                sim = next((s for s in sims.get(c["id"], []) if s["kind"] == "BUDGET"), None)
                resp = response(sim, {"budget": st["budget"]}, has_value) if sim and st["budget"] else None
                pmax[c["id"]] = {"vis": vis, "brand_vis": bv, "rest": rest, "rest_eff": rest_eff,
                                 "terms": terms_m.get(c["id"], []), "themes": theme_shift(themes_m, themes_p),
                                 "theme_brand": theme_brand(themes_m, brand) if brand else None,
                                 "budget": st["budget"], "shared": st["shared"], "constrained": st["constrained"],
                                 "capped": capped, "days": len(pdays), "room": room, "why": why,
                                 "sim": resp, "sim_scale": MONTH_DAYS / sim_days(sim) if sim else None}
        except Exception as e:  # noqa: BLE001 — PMax časť je doplnok, zvyšok reportu má vyjsť aj bez nej
            pmax_error = str(e).splitlines()[0][:200]

    # --- 5 ---
    print(f"\n## 5. Kde je priestor\n")
    room = [c for c in rows_c if not c["brand"] and c.get("lost_budget", 0) >= BUDGET_LOST_LIMITED
            and c["tier"] in ("silná", "v norme")]
    if room:
        for c in room:
            bound = growth_bound(c)
            print(f"- {cell(c['name'])}: stráca {pct(c['lost_budget'])} zobrazení pre rozpočet pri zaradení „{c['tier']}“. "
                  f"Horná hranica: +{sk_num(bound, 1)} konverzií {'za štvrťrok' if args.quarter else 'mesačne'}, "
                  f"ak by efektivita vydržala (celá málokedy). "
                  f"Verdikt a krok rozpočtu: `budget_advisor.py`.")
    else:
        print("Žiadna kampaň mimo značky nestráca aspoň 20 % zobrazení pre rozpočet pri efektivite na úrovni účtu.")
    if pmax_rows:
        print("\n**Performance Max** (strata zobrazení pre rozpočet tu nie je; meradlo: brzda rozpočtom podľa Googlu "
              f"alebo rozpočet minutý aspoň v tretine dní obdobia):\n")
        if pmax_error:
            print(f"- Údaje PMax sa nepodarilo načítať: {pmax_error}")
        for c in pmax_rows:
            info = pmax.get(c["id"])
            if not info:
                continue
            brake = []
            if info["constrained"]:
                brake.append("Google hlási brzdu rozpočtom")
            brake.append(f"rozpočet minutý {info['capped']} z {info['days']} dní")
            head = f"- {cell(c['name'])}: {', '.join(brake)}; zaradenie „{c['tier']}“"
            if not info["room"]:
                print(f"{head}. Nie je kandidát: {info['why']}.")
                continue
            line = f"{head}; {info['why']}."
            r = info["sim"]
            if r and not r.get("out_of_range") and r.get("d_cost"):
                k = info["sim_scale"]
                gain = (f"+{sk_num(r['d_gain'] * k)} hodnoty konverzií" if r["by_value"]
                        else f"+{sk_num(r['d_gain'] * k, 1)} konverzií")
                marg = (f", ďalšie euro vráti {sk_num(r['marginal'], 2)}" if r["by_value"] and r.get("marginal")
                        else f", ďalšia konverzia za {sk_num(r['marginal'], 2)}" if r.get("marginal") else "")
                line += (f" Simulácia Googlu: +20 % rozpočtu ({sk_num(r['now'], 2)} → {sk_num(r['new'], 2)} denne) "
                         f"≈ +{sk_num(r['d_cost'] * k)} nákladov, {gain} mesačne{marg}"
                         + (" (simulácia na malom počte konverzií, orientačne)" if r.get("weak") else "") + ".")
            else:
                line += " Simulácia rozpočtu chýba alebo je mimo rozsahu, hornú hranicu nedávam."
            print(line + " Verdikt a krok: `budget_advisor.py`.")
        print("\nRozpočet mohol byť znížený zámerne (koniec sezóny, fixný mesačný rozpočet): pred návrhom pozri časť 4, "
              "log klienta a sekciu `Budget` briefu.")
    attention = [c for c in rows_c if c["tier"] == "pozornosť" and c["cost"] >= 0.1 * main_sum["cost"]]
    if attention:
        print("\nPozornosť a aspoň 10 % nákladov (opraviť alebo obmedziť): "
              + cell("; ".join(f"{c['name']} ({pct(c['cost'] / main_sum['cost'])} nákladov)" for c in attention)) + ".")

    # --- 6 ---
    reach = None
    if any(c["channel"] in REACH_CHANNELS for c in rows_c):
        print(f"\n## 6. Zásah\n")
        try:
            camp_reach = sorted(fetch_campaign_reach(ga, customer_id, *per[main_key], prefix), key=lambda r: -r["users"])
            reach = {"campaigns": camp_reach}
            if prefix:
                print(f"Účet má `campaign_prefix`, zásah za účet by zahŕňal aj cudzie kampane; nižšie len po kampaniach "
                      f"(nesčítavať, ten istý človek je vo viacerých).")
            else:
                acc = {k: (fetch_reach(ga, customer_id, *per[k]) or [None])[0] for k in (main_key, prev_key)}
                nets = sorted(fetch_reach(ga, customer_id, *per[main_key], by_network=True), key=lambda r: -r["users"])
                reach |= {"account": acc, "networks": nets}
                print("| Obdobie | Oslovení ľudia | Aspoň 2× | Aspoň 5× | Zobrazenia | Priemerná frekvencia |")
                print("|---|---:|---:|---:|---:|---:|")
                for k in (main_key, prev_key):
                    r = acc[k]
                    if not r or not r["users"]:
                        print(f"| {k} | — | — | — | — | — |")
                        continue
                    print(f"| {k} | {sk_num(r['users'])}{f" ({r['note']})" if r['note'] else ''} | {sk_num(r['two'])} "
                          f"({pct(r['two'] / r['users'])}) | {sk_num(r['five'])} ({pct(r['five'] / r['users'])}) | "
                          f"{sk_num(r['impressions'])} | {sk_num(frequency(r), 1)} |")
                m_, p_ = acc[main_key], acc[prev_key]
                if m_ and p_ and m_["users"] and p_["users"]:
                    print(f"\nZásah {main_key} oproti {prev_key}: {change(m_['users'], p_['users'])}. Zásah dvoch období "
                          f"sa nesčíta, sú v nich tí istí ľudia.")
                print(f"\n### Po sieti ({main_key})\n")
                print("| Sieť | Oslovení ľudia | Zobrazenia | Frekvencia |")
                print("|---|---:|---:|---:|")
                for r in nets:
                    if r["users"]:
                        print(f"| {r['network']} | {sk_num(r['users'])} | {sk_num(r['impressions'])} | "
                              f"{sk_num(frequency(r), 1)} |")
                over = overlap(m_["users"] if m_ else 0, camp_reach)
                if over is not None and over > 0:
                    print(f"\nSúčet zásahu kampaní je {sk_num(sum(r['users'] for r in camp_reach))}, účet má "
                          f"{sk_num(m_['users'])}: {pct(over)} zo súčtu sú ľudia rátaní vo viacerých kampaniach. "
                          f"Do reportu patrí číslo za účet.")
            print(f"\n### Po kampaniach ({main_key})\n")
            print("| Kampaň | Typ | Oslovení ľudia | Aspoň 2× | Frekvencia | Náklady na 1 000 oslovených |")
            print("|---|---|---:|---:|---:|---:|")
            for r in camp_reach:
                if r["users"]:
                    print(f"| {cell(r['name'])} | {r['channel']} | {sk_num(r['users'])} | {sk_num(r['two'])} | "
                          f"{sk_num(frequency(r), 1)} | {sk_num(r['cost'] / r['users'] * 1000, 2)} |")
            print("\nZásah je odhad Googlu (prihlásení aj neprihlásení ľudia, zariadenia). Pri kampani na konverzie "
                  "je to doplnkový údaj, pri kampani na dosah hlavný výsledok spolu s frekvenciou. Frekvencia pod 1 "
                  "znamená, že Google odhaduje viac ľudí než zobrazení (pri videu zrejme viac divákov pri jednej "
                  "obrazovke); také číslo ber ako horný odhad.")
        except Exception as e:  # noqa: BLE001 — zásah je doplnok, zvyšok reportu má vyjsť aj bez neho
            print(f"Zásah sa nepodarilo načítať: {str(e).splitlines()[0][:200]}")

    # --- 7 ---
    if pmax_rows:
        print(f"\n## 7. Performance Max: na čo sa zobrazoval ({main_key} oproti {prev_key})\n")
        if pmax_error:
            print(f"Údaje sa nepodarilo načítať: {pmax_error}")
        for c in pmax_rows:
            info = pmax.get(c["id"])
            if not info:
                continue
            vis, bv, th = info["vis"], info["brand_vis"], info["themes"]
            print(f"### {c['name']}\n")
            print(f"- Viditeľné dopyty: {len(info['terms'])}, pokrývajú {pct(vis['cost'] / c['cost']) if c['cost'] else '—'} "
                  f"nákladov a {pct(vis['clicks'] / c['clicks']) if c['clicks'] else '—'} klikov kampane (zvyšok Google "
                  f"ukazuje len v témach; obsahová sieť, YouTube a Gmail dopyty nemajú).")
            if not brand:
                print("- Brand: nezadaný (pole `brand` klienta v `operations/keyword-monitor-config.json` alebo `--brand`), "
                      "podiel sa nedá určiť.")
            else:
                tb = info["theme_brand"]
                parts = []
                if tb:
                    parts.append(f"v témach {pct(tb['share'])} pomenovaných klikov")
                if vis["cost"]:
                    parts.append(f"vo viditeľných dopytoch {pct(bv['cost'] / vis['cost'])} nákladov")
                print(f"- Brand: {', '.join(parts) or 'bez brandu v dopytoch'}. Kampaň spolu "
                      f"{eff_text(efficiency(c, has_value), has_value)}, bez viditeľného brandu "
                      f"{eff_text(info['rest_eff'], has_value)} (skrytý brand ostáva, odhad je "
                      f"{'horná hranica' if has_value else 'dolná hranica'}); účet bez brandu {eff_text(yard, has_value)}.")
            if th["top"]:
                print(f"\n| Téma dopytov | Kliky {main_key} | Konverzie {main_key} | Kliky {prev_key} |")
                print("|---|---:|---:|---:|")
                for t in th["top"]:
                    print(f"| {cell(t['label'])} | {sk_num(t['clicks'])} | {sk_num(t['conv'], 1)} | {sk_num(t['prev'])} |")
                notes = [f"bez pomenovanej témy {pct(th['unlabeled'])} klikov"]
                if th["new"]:
                    notes.append(f"pribudli medzi najväčšie: {', '.join(th['new'])}")
                if th["gone"]:
                    notes.append(f"vypadli: {', '.join(th['gone'])}")
                print("\n" + cell("; ".join(notes)) + ".")
            else:
                print("- Témy dopytov Google pre obdobie nevrátil.")
            best = sorted((t for t in info["terms"] if t["conv"] > 0), key=lambda t: (-t["conv"], -t["value"]))[:PMAX_TERMS_TOP]
            if best:
                print("\nViditeľné dopyty s najviac konverziami: " + cell("; ".join(
                    f"{t['term']} ({sk_num(t['conv'], 1)} konv."
                    + (f", {eff_text(efficiency(t, has_value), has_value)}" if t["cost"] else "") + ")" for t in best)) + ".")
            print()
        print("Klientovi: „na aké vyhľadávania sa reklamy zobrazovali“, najväčšie témy a čo pribudlo, nie celý zoznam. "
              "Podiel brandu a výsledok bez neho do interných poznámok, do textu len keď mení záver "
              "(playbook `mesacny-komentar-skill.md`).")

    if args.json:
        Path(args.json).write_text(json.dumps({"client": account.get("client"), "name": name, "currency": cust.currency_code,
                                               "run": today.isoformat(), "months": months,
                                               "periods": {k: [s.isoformat(), e.isoformat()] for k, (s, e) in per.items()},
                                               "sums": sums, "campaigns": rows_c, "mix": mix, "flags": flags,
                                               "changes": changes, "has_value": has_value, "reach": reach,
                                               "pmax": pmax},
                                              ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""
Výpadok merania a krátka akcia: vylúčenia dát a sezónne úpravy Smart Biddingu (Google Ads)
=========================================================================================

ÚČEL
    Smart Bidding sa učí z minulej miery konverzie. Deň s rozbitým meraním ho naučí niečo nepravdivé (vylúčenie dát)
    a krátku akciu nevie predvídať (sezónna úprava). Skript nájde podozrivé dni a z vlastných dát klienta spočíta
    dátumy a výšku. Výklad a pravidlá: `operations/playbooks/bidding-strategy-selector-skill.md`, sekcia
    „Vylúčenia dát a sezónne úpravy“. Prevzaté zo skillu bid-strategy-auditor, režim B.

    outage  90 dní po dňoch: prepad konverzií pri bežných klikoch, počítaná akcia bez konverzií, nadpočítanie.
            S --broke a --fixed vypíše nastavenie vylúčenia.
    season  Hodnota na klik (lead gen: miera konverzie) počas minulých akcií oproti 28 dňom pred nimi, po kampaniach a
            spolu za kampane, ktorým sa úprava dá nastaviť: o koľko drahší klik akcia unesie. Výsledok je štart úpravy
            (+20 / +10 %) alebo „nerobiť“, nie celý nárast (postup Googlu vedie k preplateniu).
    retro   Minulá akcia po fázach: bežné obdobie (28 dní), nábeh (21 dní pred akciou), akcia, 10 dní po nej a ďalších 11.
            Náklad, CPC a miera konverzie oproti bežnému obdobiu, ROAS (CPA) podľa dňa kliku aj podľa dňa konverzie,
            medziročný rast klikov a kampane. Odpovie, kde sme boli príliš opatrní či agresívni, koľko z akcie
            patrí klikom z nábehu, či Smart Bidding po akcii prestrelil (podklad pre úpravu nadol) a či prišiel
            útlm (menej a lacnejších klikov po akcii pod cieľom; podklad pre opatrnejšiu úpravu na ďalšiu akciu).

    Skript LEN ČÍTA a v účte nič nemení. Zápis ide po schválení cez scripts/ads_write.py.

POUŽITIE
    python3 scripts/bidding_events.py outage --client notebookbazar
    python3 scripts/bidding_events.py outage --all
    python3 scripts/bidding_events.py outage --client notebookbazar --broke 2026-08-22 --fixed 2026-09-14
    python3 scripts/bidding_events.py season --client svetloshop --event 2025-11-28:2025-12-01 --upcoming 2026-11-27:2026-11-30
    python3 scripts/bidding_events.py retro --client notebookbazar --event 2025-11-24:2025-11-30 [--goal-roas 600]

OBMEDZENIA
    - Dáta ukážu, kedy sa niečo stalo, nie prečo. Vylúčenie bez známej príčiny je hádanie.
    - Očakávaný deň je medián rovnakého dňa v týždni za okno; pri sezóne alebo prepade je sám poznačený.
    - Konverzie sa berú z dnešného pohľadu bez mäkkých akcií (SOFT_CATEGORIES z budget_advisor.py).
    - Sezónna úprava je zmena miery konverzie, nie návštevnosti. Akcia, ktorá prinesie viac klikov pri rovnakej
      miere, potrebuje rozpočet.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import statistics
import sys
from collections import defaultdict
from datetime import date, timedelta

from budget_advisor import LAG_BUCKET_DAYS, SOFT_CATEGORIES, build_client, cell, sk_num   # rovnaký priečinok
from search_structure import load_accounts                                                 # rovnaký priečinok

WINDOW_DAYS = 90
LAG_SHARE = 0.90            # dni, do ktorých príde 90 % konverzií: posledné dni ešte dobiehajú
MIN_EXPECTED_DROP = 8       # prepad alebo nulový beh sa hodnotí od 8 očakávaných konverzií spolu
MIN_EXPECTED_OVER = 3       # nadpočítanie od 3 očakávaných konverzií spolu
DROP_SHARE = 0.30           # prepad: 30 % očakávania a menej
OVER_FACTOR = 3.0           # nadpočítanie: 3× očakávania a viac
OVER_EXTREME = 5.0          # jeden deň stačí pri 5× očakávania
OVER_EXTREME_MIN = 10       # a aspoň 10 konverziách (90 dní na 11 účtoch: notebookbazar 26. 8. a 9. 10.)
CLICKS_LOW, CLICKS_HIGH = 0.70, 1.50    # bežné kliky oproti očakávaniu
MIN_RUN = 2                 # najmenej dní po sebe
BATCH_ZERO_SHARE = 0.40     # akcia s nulou vo viac než 40 % dní (importy): hodnotí sa týždenne
BATCH_WEEK_SHARE = 0.25     # týždeň pod 25 % mediánu týždňa
BATCH_MIN_WEEK = 4          # medián týždňa aspoň 4 konverzie, inak sa nehodnotí
REPEAT_OUTAGES = 2          # dva výpadky za okno = opraviť meranie, nie vylučovať
LONG_EXCLUSION = 14         # vylúčenie nad 14 dní si pýta upozornenie

PRIOR_DAYS = 28             # porovnávacie obdobie pred akciou
MIN_LIFT = 0.10             # zmena pod 10 % sa nenastavuje
START_HIGH, START_LOW = 0.20, 0.10   # štart úpravy: dovolené CPC > +20 % → +20 %, 10–20 % → +10 %
ROUGH_CONV = 30             # jedna akcia pod 30 konverziami = hrubý odhad
LEN_OK, LEN_WARN = 7, 14    # akcia 1–7 dní je v poriadku, 8–14 s upozornením, dlhšia nie
GOOGLE_MIN, GOOGLE_MAX = 0.1, 10.0   # rozsah conversion_rate_modifier v API

# Typy kampaní a stratégie, ktorým sa úprava dá nastaviť (nápoveda Google; pri zápise overí validate_only).
TARGET_CHANNELS = {"SEARCH", "SHOPPING", "DISPLAY", "DEMAND_GEN"}
CONV_STRATEGIES = {"TARGET_CPA", "TARGET_ROAS", "MAXIMIZE_CONVERSIONS", "MAXIMIZE_CONVERSION_VALUE"}


# ---------- čisté výpočty ----------

def lag_days(lag: dict[int, float], share: float = LAG_SHARE) -> int:
    """Horná hranica košíka oneskorenia, v ktorom kumulatívny podiel konverzií dosiahne `share`; aspoň 1 deň."""
    total = sum(lag.values())
    if total <= 0:
        return 1
    running = 0.0
    for days in sorted(lag):
        running += lag[days]
        if running / total >= share:
            return max(1, days)
    return max(1, max(lag))


def expected_by_weekday(values: dict[str, float]) -> dict[str, float]:
    """Medián rovnakého dňa v týždni z ostatných týždňov okna. Bežný priemer by hlásil každú nedeľu."""
    by_day: dict[int, list[str]] = defaultdict(list)
    for iso in values:
        by_day[date.fromisoformat(iso).weekday()].append(iso)
    out = {}
    for iso in values:
        others = [values[x] for x in by_day[date.fromisoformat(iso).weekday()] if x != iso]
        out[iso] = statistics.median(others) if others else 0.0
    return out


def _runs(days: list[str]) -> list[list[str]]:
    """Rozdelí zoradené dni na súvislé behy."""
    runs: list[list[str]] = []
    for iso in sorted(days):
        if runs and date.fromisoformat(iso) - date.fromisoformat(runs[-1][-1]) == timedelta(days=1):
            runs[-1].append(iso)
        else:
            runs.append([iso])
    return runs


def flag_days(clicks: dict[str, float], conv: dict[str, float]) -> list[dict]:
    """Podozrivé dni účtu alebo kampane: drop (prepad pri bežných klikoch), over (nadpočítanie)."""
    exp_clicks, exp_conv = expected_by_weekday(clicks), expected_by_weekday(conv)

    def normal_clicks(iso: str) -> bool:
        return exp_clicks[iso] > 0 and CLICKS_LOW * exp_clicks[iso] <= clicks[iso] <= CLICKS_HIGH * exp_clicks[iso]

    drops = [d for d in conv if exp_conv[d] > 0 and conv[d] <= DROP_SHARE * exp_conv[d] and normal_clicks(d)]
    # Pri nadpočítaní platí len horná hranica klikov: málo klikov a veľa konverzií je ešte podozrivejšie (notebookbazar 26. 8.: 114 klikov).
    overs = [d for d in conv if exp_conv[d] > 0 and conv[d] >= OVER_FACTOR * exp_conv[d]
             and exp_clicks[d] > 0 and clicks[d] <= CLICKS_HIGH * exp_clicks[d]]

    flags = []
    for kind, days, minimum in (("drop", drops, MIN_EXPECTED_DROP), ("over", overs, MIN_EXPECTED_OVER)):
        for run in _runs(days):
            expected = sum(exp_conv[d] for d in run)
            extreme = kind == "over" and any(conv[d] >= OVER_EXTREME * exp_conv[d] and conv[d] >= OVER_EXTREME_MIN for d in run)
            if (len(run) >= MIN_RUN and expected >= minimum) or extreme:
                flags.append({"kind": kind, "start": run[0], "end": run[-1], "expected": expected,
                              "actual": sum(conv[d] for d in run), "clicks_ratio":
                              sum(clicks[d] for d in run) / sum(exp_clicks[d] for d in run)})
    return sorted(flags, key=lambda f: f["start"])


def action_gaps(by_action: dict[str, dict[str, float]], all_days: list[str]) -> list[dict]:
    """Akcia bez konverzií. Bežná akcia: 2+ nulové dni po sebe s očakávaním 8+. Dávková (nula vo viac než 40 % dní,
    importy): týždeň pod 25 % mediánu týždňa, lebo nula v jednotlivý deň je u nej normálna."""
    flags = []
    for name, values in by_action.items():
        full = {d: values.get(d, 0.0) for d in all_days}
        if not any(full.values()):
            continue
        zero_share = sum(1 for v in full.values() if not v) / len(full)
        if zero_share > BATCH_ZERO_SHARE:
            weeks: dict[str, float] = defaultdict(float)
            for iso, v in full.items():
                d = date.fromisoformat(iso)
                weeks[(d - timedelta(days=d.weekday())).isoformat()] += v
            complete = sorted(weeks)[1:-1]          # prvý a posledný týždeň okna môžu byť neúplné
            if len(complete) < 4:
                continue
            median = statistics.median(weeks[w] for w in complete)
            if median < BATCH_MIN_WEEK:
                continue
            for week in complete:
                if weeks[week] < BATCH_WEEK_SHARE * median:
                    flags.append({"kind": "batch", "action": name, "start": week, "end": week,
                                  "expected": median, "actual": weeks[week]})
            continue
        expected = expected_by_weekday(full)
        for run in _runs([d for d, v in full.items() if not v]):
            total = sum(expected[d] for d in run)
            if len(run) >= MIN_RUN and total >= MIN_EXPECTED_DROP:
                flags.append({"kind": "gap", "action": name, "start": run[0], "end": run[-1],
                              "expected": total, "actual": 0.0})
    return sorted(flags, key=lambda f: f["start"])


def exclusion_window(broke: date, fixed: date, lag: int) -> tuple[date, date]:
    """Vylúčenie začína `lag` dní pred výpadkom: klikom krátko pred ním tiež chýbajú konverzie. Končí dňom opravy."""
    if fixed < broke:
        raise ValueError("Oprava je pred začiatkom výpadku.")
    return broke - timedelta(days=lag), fixed


def event_length_note(start: date, end: date) -> tuple[str, str]:
    """(stav, text): sezónna úprava je na krátku udalosť, na dlhšiu sezónu sa Smart Bidding prispôsobí sám."""
    days = (end - start).days + 1
    if days < 1:
        raise ValueError("Koniec akcie je pred začiatkom.")
    if days <= LEN_OK:
        return "ok", f"dĺžka {days} d."
    if days <= LEN_WARN:
        return "warn", f"dĺžka {days} d.: Google odporúča do 7 dní, nastavuj s rezervou"
    return "no", f"dĺžka {days} d.: na takú dĺžku úpravu nepoužívaj, sedí zmena cieľa"


def event_lift(event_conv: float, event_clicks: float, prior_conv: float, prior_clicks: float) -> float | None:
    """Miera konverzie počas akcie ÷ 28 dní pred ňou. None, keď niektoré okno nemá kliky alebo konverzie."""
    if event_clicks <= 0 or prior_clicks <= 0 or prior_conv <= 0:
        return None
    return (event_conv / event_clicks) / (prior_conv / prior_clicks)


def size_adjustment(events: list[dict]) -> dict:
    """events: [{"lift": násobok hodnoty na klik (pri lead gene miery konverzie), "conv": konverzie počas akcie}], len
    dozreté. Viac akcií = medián; jedna akcia pod 30 konverziami je hrubý odhad.

    `lift` hovorí, o koľko drahší klik akcia unesie pri rovnakom ROAS (CPA). Úprava sa však nenastavuje na celý
    tento rozdiel (postup Googlu, vedie k preplateniu: pri štvornásobnej miere netreba štvornásobné CPC),
    ale opatrne: unesie viac než +20 % → štart +20 %, 10–20 % → +10 %, menej → nič. Ďalej sa zvyšuje podľa klikov
    a CPC oproti minulej akcii. Úprava násobí ponuku, nie CPC: CPC stúpne menej než úprava.
    Výstup: lift, pct (dovolený rast CPC v %), start (štart úpravy ako podiel), modifier (1 + start), rough, verdict."""
    usable = [e for e in events if e.get("lift") is not None]
    if not usable:
        return {"lift": None, "pct": None, "start": None, "rough": True, "verdict": "bez dát"}
    lift = statistics.median(e["lift"] for e in usable)
    rough = len(usable) == 1 and usable[0]["conv"] < ROUGH_CONV
    change = lift - 1
    verdict = "nerobiť" if abs(change) < MIN_LIFT else "nastaviť" if change > 0 else "pokles"
    start = (START_HIGH if change > START_HIGH else START_LOW) if verdict == "nastaviť" else None
    return {"lift": lift, "pct": change * 100, "rough": rough, "verdict": verdict, "start": start,
            "modifier": min(GOOGLE_MAX, max(GOOGLE_MIN, 1 + start)) if start else None}


def step_down(start: float | None) -> float | None:
    """Štart úpravy o stupeň nižšie, keď tohtoročná akcia nie je porovnateľná s minulou (menšia zľava, iné produkty,
    iná dĺžka či konkurencia): +20 % → +10 %, +10 % → nenastavovať (None). úprava podľa vlaňajška
    pri inej štruktúre zliav, miera konverzie nevzrástla, ROAS hlboko pod cieľom."""
    if start is None or start <= START_LOW:
        return None
    return START_LOW


DEMAND_GEN_ADJUSTMENT_NOTE = "beta, na Discover nemá účinok"   # API v26.2 (11. 11. 2026): YouTube, Display, Gmail, Mapy


def adjustment_note(channel: str) -> str:
    """Výhrada k sezónnej úprave podľa typu kampane ("" keď žiadna)."""
    return DEMAND_GEN_ADJUSTMENT_NOTE if channel == "DEMAND_GEN" else ""


def eligible_for_adjustment(channel: str, strategy: str, has_target: bool) -> bool:
    """PMax s akoukoľvek stratégiou; Search, Shopping, Display a Demand Gen len s cieľom CPA alebo ROAS.
    Demand Gen prijíma API od v26.2 ako beta a bez účinku na Discover (adjustment_note)."""
    if channel == "PERFORMANCE_MAX":
        return True
    return channel in TARGET_CHANNELS and strategy in CONV_STRATEGIES and has_target


def eligible_for_exclusion(channel: str, strategy: str) -> bool:
    """Vylúčenie má zmysel len pri biddingu na konverzie alebo ich hodnotu, nie pri Max. kliknutiach a podiele zobrazení."""
    return channel == "PERFORMANCE_MAX" or (channel in TARGET_CHANNELS and strategy in CONV_STRATEGIES)


# ---------- retro: minulá akcia po fázach ----------

RETRO_BASE_DAYS = 28        # bežné obdobie pred nábehom
RETRO_LEAD_DAYS = 21        # nábeh: 3 týždne pred akciou (november pred BF)
RETRO_POST_DAYS = 10        # po akcii: tu Smart Bidding dobieha akciu a prestrelí
RETRO_LATE_DAYS = 11        # ďalšie obdobie (december)
GROWTH_DAYS = 42            # medziročný rast klikov: 6 týždňov pred akciou
YEAR = 364                  # rok dozadu na rovnaký deň v týždni
RETRO_CHANGE = 0.10         # zmena CPC alebo miery konverzie pod 10 % = bez zmeny
RETRO_CARRY_MIN = 0.05      # presun predaja z nábehu do akcie nad bežné oneskorenie: od 5 % hodnoty nábehu
                            # (menšia úprava cieľa je v šume; napr. 6,00 → ~5,50, teda ~8 %)
RETRO_RELAX_MAX = 0.30      # nad 30 % sa číselný návrh cieľa nedáva: nábeh vtedy predáva hlavne cez akciu a úprava
                            # o tretinu a viac (pri 100 % presune ROAS na nulu, CPA delené nulou) nie je doladenie
                            # cieľa, ale iná stratégia nábehu (kontrola 19. 11. 2026, overenie opráv)
RETRO_CARRY_MIN_CONV = 30   # konverzií z klikov nábehu: pod tým je podiel presunu náhoda (prah 30 pre tCPA z playbooku)

# Pásmo oneskorenia konverzie → dni po kliku, ktoré pokrýva (od, do vrátane). Horné hranice z LAG_BUCKET_DAYS,
# dolná = horná predošlého pásma; „menej ako deň“ = ten istý deň.
_LAG_UPPER = sorted(LAG_BUCKET_DAYS.items(), key=lambda kv: kv[1])
LAG_BUCKET_RANGE = {name: (prev, hi - 1) for (name, hi), prev in
                    zip(_LAG_UPPER, [0] + [hi for _, hi in _LAG_UPPER[:-1]])}


def retro_windows(start: date, end: date) -> list[tuple[str, str, date, date]]:
    """Okná okolo akcie: (kľúč, popis, od, do)."""
    lead0 = start - timedelta(days=RETRO_LEAD_DAYS)
    base0 = lead0 - timedelta(days=RETRO_BASE_DAYS)
    post1 = end + timedelta(days=RETRO_POST_DAYS)
    return [("base", "bežné", base0, lead0 - timedelta(days=1)),
            ("lead", "nábeh", lead0, start - timedelta(days=1)),
            ("event", "akcia", start, end),
            ("post", "po akcii", end + timedelta(days=1), post1),
            ("late", "potom", post1 + timedelta(days=1), post1 + timedelta(days=RETRO_LATE_DAYS))]


METRIC_KEYS = ("cost", "clicks", "conv", "value", "conv_d", "value_d")


def window_totals(daily: dict[str, dict], start: date, end: date) -> dict:
    """Súčet denných čísel za okno; conv_d a value_d sú konverzie podľa dňa konverzie, ostatné podľa dňa kliku."""
    out = {k: 0.0 for k in METRIC_KEYS}
    d = start
    while d <= end:
        for k in METRIC_KEYS:
            out[k] += daily.get(d.isoformat(), {}).get(k, 0.0)
        d += timedelta(days=1)
    out["days"] = (end - start).days + 1
    return out


def window_metrics(t: dict, has_value: bool) -> dict:
    """Náklad za deň, CPC, miera konverzie a návratnosť podľa kliku aj podľa dňa konverzie (ROAS alebo CPA).

    gap = podľa dňa konverzie ÷ podľa kliku − 1 v smere „lepšie“ (pri CPA obrátene). Opis, nie záver: podľa dňa
    konverzie okno získa nákupy zo starších klikov a stratí nákupy svojich klikov, ktoré prišli až po ňom. Rozdiel je
    čistý súčet oboch tokov, kam kliky okna predali, z neho nevyčítaš (to meria carry_shares z oneskorenia konverzií).
    """
    cost, clicks = t["cost"], t["clicks"]
    m = {"cost_day": cost / t["days"] if t["days"] else 0.0, "cost": cost, "clicks": clicks,
         "clicks_day": clicks / t["days"] if t["days"] else 0.0,
         "cpc": cost / clicks if clicks else None, "cr": t["conv"] / clicks if clicks else None, "conv": t["conv"]}
    if has_value:
        m["click"] = t["value"] / cost if cost else None
        m["date"] = t["value_d"] / cost if cost else None
        m["gap"] = m["date"] / m["click"] - 1 if m["click"] and m["date"] is not None else None
    else:
        m["click"] = cost / t["conv"] if t["conv"] else None
        m["date"] = cost / t["conv_d"] if t["conv_d"] else None
        m["gap"] = m["click"] / m["date"] - 1 if m["click"] and m["date"] else None
    return m


def change(now: float | None, before: float | None) -> float | None:
    return now / before - 1 if now is not None and before else None


def carry(lagged: dict[str, dict[str, float]], src: tuple[date, date], dst: tuple[date, date]) -> tuple[float, float]:
    """Koľko z konverzií (hodnoty) klikov z okna src prišlo v okne dst, odhadom z pásiem oneskorenia.

    lagged: {deň kliku ISO: {pásmo oneskorenia: konverzie alebo hodnota}}. Pásmo sa rozdelí rovnomerne na dni, ktoré
    pokrýva (14–20 dní po kliku = 1/7 na každý deň). Pásmo mimo LAG_BUCKET_RANGE (UNKNOWN) sa nepočíta nikam.
    Vracia (prišlo v dst, spolu za kliky src)."""
    moved = total = 0.0
    d = src[0]
    while d <= src[1]:
        for bucket, v in lagged.get(d.isoformat(), {}).items():
            rng = LAG_BUCKET_RANGE.get(bucket)
            if rng is None:
                continue
            total += v
            lo, hi = rng
            first, last = max(lo, (dst[0] - d).days), min(hi, (dst[1] - d).days)
            if last >= first:
                moved += v * (last - first + 1) / (hi - lo + 1)
        d += timedelta(days=1)
    return moved, total


def carry_shares(lagged: dict[str, dict[str, float]], windows: list[tuple[str, str, date, date]],
                 lagged_conv: dict[str, dict[str, float]] | None = None) -> dict | None:
    """Podiel hodnoty klikov z nábehu, ktorý prišiel až počas akcie, oproti bežnému presunu: podiel posledných
    RETRO_LEAD_DAYS dní bežného obdobia, ktorý prišiel v rovnako dlhom čase po ňom (dni na začiatku nábehu).
    Bežný presun pozná aj Smart Bidding z oneskorenia konverzií; akcia navyše je to, čo by mu v nábehu chýbalo.
    relax = o koľko nábeh vyzeral horšie, kým akcia nebola, nad bežné oneskorenie (0 až 1). lead_conv = počet konverzií
    klikov z nábehu z lagged_conv (pri e-shope je lagged hodnota), None bez neho. None = bez dát."""
    w = {k: (a, b) for k, _, a, b in windows}
    (lead0, lead1), (ev0, ev1), base1 = w["lead"], w["event"], w["base"][1]
    n = (ev1 - ev0).days
    lead_moved, lead_total = carry(lagged, (lead0, lead1), (ev0, ev1))
    base_moved, base_total = carry(lagged, (max(w["base"][0], base1 - timedelta(days=RETRO_LEAD_DAYS - 1)), base1),
                                   (lead0, lead0 + timedelta(days=n)))
    if not lead_total or not base_total:
        return None
    lead_s, base_s = lead_moved / lead_total, base_moved / base_total
    lead_conv = carry(lagged_conv, (lead0, lead1), (ev0, ev1))[1] if lagged_conv is not None else None
    return {"lead": lead_s, "base": base_s, "relax": max(0.0, 1 - (1 - lead_s) / (1 - base_s)) if base_s < 1 else 0.0,
            "lead_conv": lead_conv}


def lead_note(carry_info: dict | None, has_value: bool) -> str:
    """Výklad nábehu z presunu predaja do akcie (carry_shares)."""
    what = "hodnoty" if has_value else "konverzií"
    if carry_info is None:
        return ("Nábeh: oneskorenie konverzií sa nedalo načítať, presun predaja z nábehu do akcie nie je zmeraný. "
                "Stĺpce podľa kliku a podľa dňa konverzie to nenahradia, sú to rôzne množiny konverzií.")
    lead_s, base_s, relax = carry_info["lead"], carry_info["base"], carry_info["relax"]
    shares = (f"počas akcie prišlo {lead_s * 100:.0f} % {what} klikov z nábehu, bežne do rovnako dlhého obdobia "
              f"{base_s * 100:.0f} % (odhad z oneskorenia konverzií)")
    if relax < RETRO_CARRY_MIN:
        return (f"Nábeh: {shares}. Presun do akcie nad bežné oneskorenie je pod {RETRO_CARRY_MIN * 100:.0f} %, cieľ "
                f"v nábehu podľa toho netreba upravovať.")
    head = f"Nábeh: {shares}. Kliky z nábehu predávali v akcii viac než bežne"
    n = carry_info.get("lead_conv")
    if n is not None and n < RETRO_CARRY_MIN_CONV:
        return (f"{head}, ale z {sk_num(n, 0)} konverzií nábehu je podiel náhoda (od {RETRO_CARRY_MIN_CONV}): "
                f"číselný návrh cieľa z toho nevychádza.")
    if relax > RETRO_RELAX_MAX:
        return (f"{head}: kým akcia nebola, nábeh ukazoval len ~{(1 - relax) * 100:.0f} % toho, čo nakoniec priniesol. "
                f"Pri presune nad {RETRO_RELAX_MAX * 100:.0f} % percentuálna úprava cieľa nedáva zmysel, číselný návrh "
                f"preto nie je; ako nábeh viesť, rozhodni podľa playbooku biddingu („Do výpredaja s privysokým cieľom "
                f"nevstupuj“).")
    mild = relax if has_value else 1 / (1 - relax) - 1          # relax ≤ RETRO_RELAX_MAX < 1, delenie je bezpečné
    target = "cieľ ROAS nižší" if has_value else "cieľ CPA vyšší"
    return (f"{head}: kým akcia nebola, nábeh vyzeral o ~{relax * 100:.0f} % horšie, než nakoniec bol. Podklad pre "
            f"dočasne miernejší cieľ v nábehu ({target} o ~{mild * 100:.0f} %; playbook bidding, „Do výpredaja "
            f"s privysokým cieľom nevstupuj“).")


def post_dampening(m: dict[str, dict], has_value: bool, goal: float | None = None) -> str | None:
    """Útlm po akcii: kliky za deň aj CPC aspoň o RETRO_CHANGE pod bežným obdobím (Smart Bidding ponúka nižšie).

    Opačný vzor k prestreleniu. Jeden prípad bez kontroly: po akcii, v ktorej ROAS hlboko podliezol
    cieľ, bola kampaň takmer 30 dní utlmená, kým sa výkon vrátil. Rovnako vyzerá slabší dopyt alebo nižší rozpočet po
    akcii; rozlíši to strata podielu zobrazení pre hodnotenie a archív zmien, ktoré skript tu nečíta. None = útlm nie je.
    """
    base, event = m["base"], m["event"]

    def low(x: dict) -> tuple[bool, float | None, float | None]:
        clicks, cpc = change(x.get("clicks_day"), base.get("clicks_day")), change(x.get("cpc"), base.get("cpc"))
        return (clicks is not None and cpc is not None and clicks <= -RETRO_CHANGE and cpc <= -RETRO_CHANGE,
                clicks, cpc)

    is_low, clicks, cpc = low(m["post"])
    if not is_low:
        return None
    lasted = f", aj ďalších {RETRO_LATE_DAYS} dní" if "late" in m and low(m["late"])[0] else ""
    kpi = "ROAS" if has_value else "CPA"
    other = ("Rovnako vyzerá slabší dopyt alebo nižší rozpočet po akcii (archív zmien); útlm potvrdí strata podielu "
             "zobrazení pre hodnotenie v tých dňoch.")
    head = (f"Po akcii útlm: kliky za deň {pct(clicks)}, CPC {pct(cpc)} oproti bežnému obdobiu "
            f"({RETRO_POST_DAYS} dní po akcii{lasted}).")
    if not goal:
        return (f"{head} Či akcia skončila pod cieľom (vtedy Smart Bidding mohol slabú akciu dorovnávať nižšími "
                f"ponukami), povie --goal-{'roas' if has_value else 'cpa'}. {other}")
    ev = event.get("click")
    if ev is None:      # akcia bez nákladov alebo bez konverzií: o cieli sa nedá povedať nič
        return (f"{head} {kpi} akcie podľa kliku nepoznáme (akcia bez nákladov alebo bez konverzií), či skončila pod "
                f"cieľom, sa preto nedá povedať. {other}")
    if ev < goal if has_value else ev > goal:
        return (f"{head} Akcia skončila pod cieľom ({kpi} podľa kliku {fmt(ev, has_value)}, cieľ {fmt(goal, has_value)}): "
                f"Smart Bidding ju mohol dorovnávať nižšími ponukami (v jednom prípade takmer 30 dní útlmu po prestrelenej "
                f"sezónnej úprave). {other} Na ďalšiu akciu podklad pre sezónnu úpravu o stupeň nižšie, nie pre úpravu "
                f"nadol ani zmenu cieľa.")
    return (f"{head} Akcia cieľ splnila ({kpi} podľa kliku {fmt(ev, has_value)}), dorovnávanie slabej akcie to nie je. "
            f"{other}")


def retro_notes(m: dict[str, dict], has_value: bool, goal: float | None = None,
                carry_info: dict | None = None) -> list[str]:
    """Zistenia z okien: nábeh (presun predaja do akcie, carry_shares), akcia, po akcii (prestrelenie, útlm), oproti
    cieľu."""
    kpi = "ROAS" if has_value else "CPA"
    notes = []
    base, event, post = m["base"], m["event"], m["post"]
    if not base["clicks"] or not event["clicks"]:
        return ["Bežné obdobie alebo akcia nemá kliky: účet vtedy nebežal, retrospektíva nemá z čoho vychádzať."]
    notes.append(lead_note(carry_info, has_value))
    cpc_e, cr_e = change(event["cpc"], base["cpc"]), change(event["cr"], base["cr"])
    notes.append(f"Akcia: CPC {pct(cpc_e)}, miera konverzie {pct(cr_e)} oproti bežnému obdobiu, {kpi} podľa kliku "
                 f"{fmt(event['click'], has_value)} (bežne {fmt(base['click'], has_value)}).")
    cpc_p, cr_p = change(post["cpc"], base["cpc"]), change(post["cr"], base["cr"])
    if cpc_p is None or cr_p is None:
        notes.append("Po akcii: bez klikov.")
    elif cpc_p >= RETRO_CHANGE and cr_p <= -RETRO_CHANGE:
        notes.append(f"Po akcii: CPC {pct(cpc_p)} pri miere konverzie {pct(cr_p)}: Smart Bidding dobiehal akciu a platil "
                     f"drahšie kliky, keď už nekonvertovali. Podklad pre úpravu nadol alebo nižší rozpočet hneď po akcii; "
                     f"úpravu nadol navrhni, keď to potvrdí aj ďalšia akcia (playbook bidding).")
    elif cr_p <= -RETRO_CHANGE:
        notes.append(f"Po akcii: miera konverzie {pct(cr_p)}, CPC {pct(cpc_p)}: menej nákupov bez drahších klikov. "
                     f"Prestrelenie ponúk nebolo, pokles riešia rozpočty po akcii, nie úprava nadol.")
    else:
        notes.append(f"Po akcii: CPC {pct(cpc_p)}, miera konverzie {pct(cr_p)}: bez prestrelenia, úprava nadol nie je "
                     f"podložená.")
    damp = post_dampening(m, has_value, goal)
    if damp:
        notes.append(damp)
    if goal:
        worse = [k for k in ("lead", "event", "post") if m[k]["click"] is not None and
                 (m[k]["click"] < goal if has_value else m[k]["click"] > goal)]
        better = [k for k in ("lead", "event", "post") if m[k]["click"] is not None and k not in worse]
        names = {"lead": "nábeh", "event": "akcia", "post": "po akcii"}
        if worse:
            notes.append(f"Oproti cieľu {fmt(goal, has_value)} (podľa kliku): horšie {', '.join(names[k] for k in worse)}"
                         + (f"; splnené {', '.join(names[k] for k in better)}" if better else "")
                         + ". Kde bol cieľ splnený s rezervou, bolo miesto na viac objemu.")
        else:
            notes.append(f"Cieľ {fmt(goal, has_value)} splnený v nábehu, akcii aj po nej: bolo miesto na viac objemu.")
    return notes


def fmt(x: float | None, has_value: bool) -> str:
    if x is None:
        return "—"
    return f"{x * 100:.0f} %" if has_value else f"{sk_num(x, 2)}"


def pct(x: float | None) -> str:
    return "—" if x is None else f"{x * 100:+.0f} %"


def parse_range(text: str) -> tuple[date, date]:
    start, _, end = text.partition(":")
    return date.fromisoformat(start), date.fromisoformat(end or start)


# ---------- čítanie ----------

def run(ga, customer_id: str, query: str):
    return ga.search(customer_id=customer_id, query=query)


def fetch_lag(ga, customer_id: str, end: date, prefix: str | None) -> dict[int, float]:
    start = end - timedelta(days=WINDOW_DAYS - 1)
    lag: dict[int, float] = defaultdict(float)
    for r in run(ga, customer_id, f"""SELECT campaign.name, segments.conversion_lag_bucket, metrics.conversions FROM campaign
                 WHERE segments.date BETWEEN '{start}' AND '{end}' AND metrics.conversions > 0"""):
        if prefix and not r.campaign.name.startswith(prefix):
            continue
        days = LAG_BUCKET_DAYS.get(r.segments.conversion_lag_bucket.name)
        if days is not None:
            lag[days] += r.metrics.conversions
    return dict(lag)


def fetch_set(ga, customer_id: str) -> tuple[list[dict], list[dict]]:
    """Už nastavené vylúčenia dát a sezónne úpravy."""
    exclusions, adjustments = [], []
    for r in run(ga, customer_id, """SELECT bidding_data_exclusion.name, bidding_data_exclusion.start_date_time,
                 bidding_data_exclusion.end_date_time, bidding_data_exclusion.status FROM bidding_data_exclusion"""):
        e = r.bidding_data_exclusion
        if e.status.name != "REMOVED":
            exclusions.append({"name": e.name, "start": e.start_date_time[:10], "end": e.end_date_time[:10]})
    for r in run(ga, customer_id, """SELECT bidding_seasonality_adjustment.name, bidding_seasonality_adjustment.start_date_time,
                 bidding_seasonality_adjustment.end_date_time, bidding_seasonality_adjustment.conversion_rate_modifier,
                 bidding_seasonality_adjustment.status FROM bidding_seasonality_adjustment"""):
        a = r.bidding_seasonality_adjustment
        if a.status.name != "REMOVED":
            adjustments.append({"name": a.name, "start": a.start_date_time[:10], "end": a.end_date_time[:10],
                                "modifier": a.conversion_rate_modifier})
    return exclusions, adjustments


def fetch_campaign_settings(ga, customer_id: str, prefix: str | None) -> dict[int, dict]:
    """Bežiace kampane: typ, stratégia a či má cieľ (vlastný alebo z portfólia)."""
    portfolio_target: dict[str, bool] = {}
    for r in run(ga, customer_id, """SELECT bidding_strategy.resource_name, bidding_strategy.target_roas.target_roas,
                 bidding_strategy.target_cpa.target_cpa_micros, bidding_strategy.maximize_conversion_value.target_roas,
                 bidding_strategy.maximize_conversions.target_cpa_micros FROM bidding_strategy"""):
        b = r.bidding_strategy
        portfolio_target[b.resource_name] = bool(b.target_roas.target_roas or b.target_cpa.target_cpa_micros
                                                 or b.maximize_conversion_value.target_roas
                                                 or b.maximize_conversions.target_cpa_micros)
    out = {}
    for r in run(ga, customer_id, """SELECT campaign.id, campaign.name, campaign.advertising_channel_type,
                 campaign.bidding_strategy_type, campaign.bidding_strategy, campaign.target_roas.target_roas,
                 campaign.target_cpa.target_cpa_micros, campaign.maximize_conversion_value.target_roas,
                 campaign.maximize_conversions.target_cpa_micros FROM campaign
                 WHERE campaign.status = 'ENABLED' AND campaign.experiment_type = 'BASE'"""):
        c = r.campaign
        if prefix and not c.name.startswith(prefix):
            continue
        own = bool(c.target_roas.target_roas or c.target_cpa.target_cpa_micros or c.maximize_conversion_value.target_roas
                   or c.maximize_conversions.target_cpa_micros)
        out[c.id] = {"id": c.id, "name": c.name, "channel": c.advertising_channel_type.name,
                     "strategy": c.bidding_strategy_type.name,
                     "has_target": own or portfolio_target.get(c.bidding_strategy, False)}
    return out


def fetch_period(ga, customer_id: str, start: date, end: date, prefix: str | None) -> dict[int, dict]:
    """Po kampaniach: kliky, konverzie a hodnota bez mäkkých akcií za obdobie (aj vypnuté kampane, nech sedí súčet)."""
    data: dict[int, dict] = defaultdict(lambda: {"clicks": 0.0, "conv": 0.0, "value": 0.0, "name": ""})
    window = f"segments.date BETWEEN '{start}' AND '{end}'"
    for r in run(ga, customer_id, f"SELECT campaign.id, campaign.name, metrics.clicks FROM campaign WHERE {window} AND metrics.clicks > 0"):
        if prefix and not r.campaign.name.startswith(prefix):
            continue
        data[r.campaign.id]["clicks"] += r.metrics.clicks
        data[r.campaign.id]["name"] = r.campaign.name
    for r in run(ga, customer_id, f"""SELECT campaign.id, campaign.name, segments.conversion_action_category, metrics.conversions,
                 metrics.conversions_value FROM campaign WHERE {window} AND metrics.conversions > 0"""):
        if prefix and not r.campaign.name.startswith(prefix):
            continue
        if r.segments.conversion_action_category.name not in SOFT_CATEGORIES:
            data[r.campaign.id]["conv"] += r.metrics.conversions
            data[r.campaign.id]["value"] += r.metrics.conversions_value
            data[r.campaign.id]["name"] = r.campaign.name
    return data


def fetch_daily(ga, customer_id: str, start: date, end: date, prefix: str | None):
    """Denné kliky a konverzie účtu a konverzie po akciách, bez mäkkých akcií."""
    window = f"segments.date BETWEEN '{start}' AND '{end}'"
    clicks: dict[str, float] = {}
    d = start
    while d <= end:
        clicks[d.isoformat()] = 0.0
        d += timedelta(days=1)
    conv = dict(clicks)
    by_action: dict[str, dict[str, float]] = defaultdict(dict)
    for r in run(ga, customer_id, f"SELECT campaign.name, segments.date, metrics.clicks FROM campaign WHERE {window} AND metrics.clicks > 0"):
        if not prefix or r.campaign.name.startswith(prefix):
            clicks[r.segments.date] += r.metrics.clicks
    for r in run(ga, customer_id, f"""SELECT campaign.name, segments.date, segments.conversion_action_name,
                 segments.conversion_action_category, metrics.conversions FROM campaign WHERE {window} AND metrics.conversions > 0"""):
        if (prefix and not r.campaign.name.startswith(prefix)) or r.segments.conversion_action_category.name in SOFT_CATEGORIES:
            continue
        conv[r.segments.date] += r.metrics.conversions
        action = by_action[r.segments.conversion_action_name]
        action[r.segments.date] = action.get(r.segments.date, 0.0) + r.metrics.conversions
    return clicks, conv, dict(by_action)


# ---------- príkazy ----------

KIND_LABELS = {"drop": "prepad konverzií pri bežných klikoch", "over": "nadpočítanie",
               "gap": "akcia bez konverzií", "batch": "dávková akcia: slabý týždeň"}


def cmd_outage(args, account: dict) -> None:
    ga = build_client(account["login_customer_id"]).get_service("GoogleAdsService")
    customer_id, prefix = account["customer_id"], account.get("campaign_prefix")
    yesterday = date.today() - timedelta(days=1)
    lag = lag_days(fetch_lag(ga, customer_id, yesterday, prefix))
    end = yesterday - timedelta(days=lag)         # dni, ktoré ešte dobiehajú, sa nehodnotia
    start = end - timedelta(days=WINDOW_DAYS - 1)
    clicks, conv, by_action = fetch_daily(ga, customer_id, start, end, prefix)
    counted = {r.conversion_action.name for r in run(ga, customer_id, """SELECT conversion_action.name FROM conversion_action
               WHERE conversion_action.status = 'ENABLED' AND conversion_action.include_in_conversions_metric = TRUE""")}
    # Akcia, ktorá sa dnes nepočíta (prepnutá na sekundárnu, nahradená), nemá chýbať: notebookbazar App Purchase, Novostav e-mail.
    flags = flag_days(clicks, conv) + action_gaps({k: v for k, v in by_action.items() if k in counted}, sorted(clicks))
    exclusions, _ = fetch_set(ga, customer_id)
    settings = fetch_campaign_settings(ga, customer_id, prefix)

    print(f"\n# {account.get('name') or account['client']} — výpadky merania\n")
    print(f"Okno {start} až {end} ({WINDOW_DAYS} dní). 90 % konverzií príde do {lag} d., posledné dni sa preto nehodnotia.\n")
    if flags:
        print("| Od | Do | Typ | Akcia | Očakávané | Skutočné | Kliky oproti očakávaniu | Príčina |")
        print("|---|---|---|---|---:|---:|---:|---|")
        for f in sorted(flags, key=lambda x: x["start"]):
            ratio = f"{f['clicks_ratio'] * 100:.0f} %" if "clicks_ratio" in f else "—"
            print(f"| {f['start']} | {f['end']} | {KIND_LABELS[f['kind']]} | {cell(f.get('action', 'účet'))} | "
                  f"{sk_num(f['expected'], 1)} | {sk_num(f['actual'], 1)} | {ratio} | treba zistiť |")
        if len(flags) >= REPEAT_OUTAGES:
            print(f"\n⚠️ Nálezov za okno: {len(flags)}. Keď ide o skutočné výpadky, opravuje sa meranie, nie vylúčeniami.")
    else:
        print("Bez podozrivých dní. Prahy sú zámerne prísne: malý účet bežné nulové dni nehlási.")
    print("\nUž nastavené vylúčenia: " + ("; ".join(f"{e['name']} ({e['start']} až {e['end']})" for e in exclusions) or "žiadne"))

    if args.broke and args.fixed:
        broke, fixed = date.fromisoformat(args.broke), date.fromisoformat(args.fixed)
        first, last = exclusion_window(broke, fixed, lag)
        scope = [c["name"] for c in settings.values() if eligible_for_exclusion(c["channel"], c["strategy"])]
        out = [c["name"] for c in settings.values() if not eligible_for_exclusion(c["channel"], c["strategy"])]
        print(f"\n## Nastavenie vylúčenia (príčinu potvrdil človek?)\n\n- Názov: výpadok merania {broke} až {fixed}\n"
              f"- Od {first} 00:00 (o {lag} d. skôr, klikom pred výpadkom tiež chýbajú konverzie) do {last} 23:59")
        length = (last - first).days + 1
        if length > LONG_EXCLUSION:
            print(f"- ⚠️ Spolu {length} dní. Google neodporúča dlhé vylúčenia: pri dlhom oneskorení zváž začiatok bližšie "
                  f"k výpadku a pri nadpočítaní rovno deň výpadku.")
        print("- Kampane: " + (", ".join(scope) or "žiadna nebiduje na konverzie"))
        if out:
            print("- Bez vylúčenia, nebidujú na konverzie: " + ", ".join(out))
        print("- Po nastavení vylúčenie nemaž. Pri týždni a viac rátaj s výkyvmi počas 1–2 konverzných cyklov a 14 dní nemeň cieľ.")


def cmd_season(args, account: dict) -> None:
    ga = build_client(account["login_customer_id"]).get_service("GoogleAdsService")
    customer_id, prefix = account["customer_id"], account.get("campaign_prefix")
    today = date.today()
    lag = lag_days(fetch_lag(ga, customer_id, today - timedelta(days=1), prefix))
    settings = fetch_campaign_settings(ga, customer_id, prefix)
    eligible = {i for i, c in settings.items() if eligible_for_adjustment(c["channel"], c["strategy"], c["has_target"])}
    _, adjustments = fetch_set(ga, customer_id)

    has_value = account.get("metric", "value") != "conv"
    basis = "hodnota na klik" if has_value else "miera konverzie"
    print(f"\n# {account.get('name') or account['client']} — sezónna úprava z minulých akcií\n")
    print(f"Kampane, ktorým sa dá nastaviť: {len(eligible)} z {len(settings)} bežiacich. Podklad je {basis} počas akcie ÷ "
          f"{PRIOR_DAYS} dní pred ňou, bez mäkkých akcií: o toľko drahší klik akcia unesie pri rovnakom "
          f"{'ROAS' if has_value else 'CPA'}.\n")
    dg = [settings[i]["name"] for i in eligible if adjustment_note(settings[i]["channel"])]
    if dg:
        print(f"Demand Gen ({', '.join(dg)}): sezónna úprava je {DEMAND_GEN_ADJUSTMENT_NOTE} (platí pre YouTube, Display, "
              f"Gmail a Mapy). Pri kampani s väčšinou nákladov na Discover úprava zaberie len čiastočne.\n")
    print("| Akcia | Dozretá | Kampane | Kliky | Konverzie | Miera | Miera pred | Zmena miery | "
          + ("Hodnota na klik | Pred | Zmena hodnoty na klik |" if has_value else ""))
    print("|---|---|---|---:|---:|---:|---:|---:|" + ("---:|---:|---:|" if has_value else ""))
    events = []
    for text in args.event:
        start, end = parse_range(text)
        matured = end + timedelta(days=lag) < today
        now = fetch_period(ga, customer_id, start, end, prefix)
        before = fetch_period(ga, customer_id, start - timedelta(days=PRIOR_DAYS), start - timedelta(days=1), prefix)
        for label, ids in (("s úpravou", eligible), ("celý účet", None)):
            pick = (lambda d: [v for k, v in d.items() if ids is None or k in ids])
            c1, v1 = sum(x["clicks"] for x in pick(now)), sum(x["conv"] for x in pick(now))
            c0, v0 = sum(x["clicks"] for x in pick(before)), sum(x["conv"] for x in pick(before))
            h1, h0 = sum(x["value"] for x in pick(now)), sum(x["value"] for x in pick(before))
            lift = event_lift(v1, c1, v0, c0)
            vlift = event_lift(h1, c1, h0, c0)          # hodnota na klik: zľava v akcii zníži hodnotu objednávky
            rate, prior = (v1 / c1 if c1 else 0), (v0 / c0 if c0 else 0)
            row = (f"| {start} až {end} | {'áno' if matured else 'nie'} | {label} | {sk_num(c1)} | {sk_num(v1, 1)} | "
                   f"{sk_num(rate * 100, 2)} % | {sk_num(prior * 100, 2)} % | {f'{(lift - 1) * 100:+.0f} %' if lift else '—'} |")
            if has_value:
                row += (f" {sk_num(h1 / c1, 2) if c1 else '—'} | {sk_num(h0 / c0, 2) if c0 else '—'} | "
                        f"{f'{(vlift - 1) * 100:+.0f} %' if vlift else '—'} |")
            print(row)
            if ids is not None and matured:
                events.append({"lift": vlift if has_value else lift, "conv": v1})

    result = size_adjustment(events)
    print()
    if result["lift"] is None:
        print("**Výsledok: bez dát.** Kampane s úpravou v akcii nebežali alebo nemajú konverzie. Bez histórie je úprava odhad "
              "klienta: nazvi ju tak a navrhni ju, len ak to prijme.")
    else:
        rough = " Hrubý odhad: jedna akcia pod 30 konverziami." if result["rough"] else ""
        if result["verdict"] == "nerobiť":
            print(f"**Výsledok: nenastavovať.** Akcia unesie klik drahší len o {result['pct']:+.0f} % (pod hranicou "
                  f"{MIN_LIFT * 100:.0f} %).{rough}")
        elif result["verdict"] == "pokles":
            print(f"**Výsledok: {basis} počas akcie klesla** ({result['pct']:+.0f} %). Úprava nahor nedáva zmysel; úpravu "
                  f"nadol navrhni, len keď to potvrdia viaceré akcie (`retro`).{rough}")
        else:
            print(f"**Výsledok: štart úpravy {result['start'] * 100:+.0f} %** (conversion_rate_modifier "
                  f"{result['modifier']:.2f}). Akcia unesie klik drahší o {result['pct']:+.0f} % ({basis}), úprava však začína "
                  f"nižšie: násobí ponuku, nie CPC, a CPC si netreba vypýtať celé, čo akcia unesie (Google radí "
                  f"nastaviť celý nárast miery, to vedie k preplateniu).{rough}")
            lower = step_down(result["start"])
            print("Platí, len keď je tohtoročná akcia porovnateľná s minulou: výška zľavy, produkty v akcii (nesie ich "
                  "kampaň s úpravou?), dĺžka, konkurencia (log klienta, stránka akcie, klient). Keď je slabšia alebo iná, "
                  + (f"štart o stupeň nižšie: {lower * 100:+.0f} %." if lower else "o stupeň nižšie, teda nenastavovať.")
                  + " Prestrelená úprava stojí aj dni po akcii (útlm, `retro`).")
            print("Počas akcie zvyšuj po 10–20 bodov podľa klikov a CPC oproti minulej akcii (CPC rastie a kliky nie = ďalej "
                  "len zdražuje), po 1–2 zmenách založ novú úpravu. Najprv rozpočet a strop CPC (`promo_readiness.py`). "
                  "Rast klikov pri rovnakej miere rieši rozpočet, nie úprava.")
    if args.upcoming:
        start, end = parse_range(args.upcoming)
        state, note = event_length_note(start, end)
        print(f"\nPlánovaná akcia {start} až {end}: {note.rstrip('.')}.")
        if state != "no" and result.get("verdict") == "nastaviť":
            names = ", ".join(settings[i]["name"] for i in eligible)
            print(f"Nastavenie: názov „akcia {start}“, od {start} 00:00 do {end} 23:59, zmena {result['start'] * 100:+.0f} % "
                  f"(modifikátor {result['modifier']:.2f}), kampane: {names}. Skupiny kampaní s iným správaním v minulej "
                  f"akcii (`retro`, tabuľka kampaní) môžu dostať vlastnú úpravu.")
        overlap = [a for a in adjustments if a["start"] <= end.isoformat() and a["end"] >= start.isoformat()]
        if overlap:
            print("⚠️ Na tieto dni už je úprava: " + "; ".join(a["name"] for a in overlap))
    without = [c["name"] for i, c in settings.items() if i not in eligible]
    if without:
        print("\nBez úpravy (nemajú cieľ alebo typ to nedovoľuje): " + ", ".join(without))
    print("\nUž nastavené úpravy: " + ("; ".join(f"{a['name']} {a['start']} ({a['modifier']:.2f})" for a in adjustments) or "žiadne"))


def fetch_retro_daily(ga, customer_id: str, start: date, end: date, prefix: str | None):
    """Denné čísla účtu a kampaní bez mäkkých akcií: konverzie podľa dňa kliku (conv, value) aj podľa dňa konverzie
    (conv_d, value_d). Vracia (účet {deň: {...}}, kampane {id: {"name", "daily": {deň: {...}}}})."""
    window = f"segments.date BETWEEN '{start}' AND '{end}'"
    account: dict[str, dict] = defaultdict(lambda: {k: 0.0 for k in METRIC_KEYS})
    campaigns: dict[int, dict] = defaultdict(lambda: {"name": "", "daily": defaultdict(lambda: {k: 0.0 for k in METRIC_KEYS})})

    def add(r, values):
        if prefix and not r.campaign.name.startswith(prefix):
            return
        c = campaigns[r.campaign.id]
        c["name"] = r.campaign.name
        for k, v in values.items():
            account[r.segments.date][k] += v
            c["daily"][r.segments.date][k] += v

    for r in run(ga, customer_id, f"""SELECT campaign.id, campaign.name, segments.date, metrics.cost_micros, metrics.clicks
                 FROM campaign WHERE {window} AND metrics.impressions > 0"""):
        add(r, {"cost": r.metrics.cost_micros / 1e6, "clicks": r.metrics.clicks})
    for r in run(ga, customer_id, f"""SELECT campaign.id, campaign.name, segments.date, segments.conversion_action_category,
                 metrics.conversions, metrics.conversions_value, metrics.conversions_by_conversion_date,
                 metrics.conversions_value_by_conversion_date FROM campaign WHERE {window}"""):
        if r.segments.conversion_action_category.name in SOFT_CATEGORIES:
            continue
        m = r.metrics
        add(r, {"conv": m.conversions, "value": m.conversions_value, "conv_d": m.conversions_by_conversion_date,
                "value_d": m.conversions_value_by_conversion_date})
    return dict(account), dict(campaigns)


def fetch_retro_lag(ga, customer_id: str, start: date, end: date, prefix: str | None,
                    has_value: bool) -> tuple[dict[str, dict[str, float]], dict[str, dict[str, float]]]:
    """Konverzie bez mäkkých akcií podľa dňa kliku a pásma oneskorenia: ({deň ISO: {pásmo: hodnota alebo počet}},
    {deň ISO: {pásmo: počet}}). Počet slúži na prah RETRO_CARRY_MIN_CONV aj pri e-shope."""
    out: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    conv: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for r in run(ga, customer_id, f"""SELECT campaign.name, segments.date, segments.conversion_lag_bucket,
                 segments.conversion_action_category, metrics.conversions, metrics.conversions_value FROM campaign
                 WHERE segments.date BETWEEN '{start}' AND '{end}' AND metrics.conversions > 0"""):
        if prefix and not r.campaign.name.startswith(prefix):
            continue
        if r.segments.conversion_action_category.name in SOFT_CATEGORIES:
            continue
        bucket = r.segments.conversion_lag_bucket.name
        out[r.segments.date][bucket] += r.metrics.conversions_value if has_value else r.metrics.conversions
        conv[r.segments.date][bucket] += r.metrics.conversions
    return {d: dict(b) for d, b in out.items()}, {d: dict(b) for d, b in conv.items()}


def fetch_clicks(ga, customer_id: str, start: date, end: date, prefix: str | None) -> float:
    total = 0.0
    for r in run(ga, customer_id, f"""SELECT campaign.name, metrics.clicks FROM campaign
                 WHERE segments.date BETWEEN '{start}' AND '{end}' AND metrics.clicks > 0"""):
        if not prefix or r.campaign.name.startswith(prefix):
            total += r.metrics.clicks
    return total


def cmd_retro(args, account: dict) -> None:
    ga = build_client(account["login_customer_id"]).get_service("GoogleAdsService")
    customer_id, prefix = account["customer_id"], account.get("campaign_prefix")
    has_value = account.get("metric", "value") != "conv"
    goal = (args.goal_roas / 100 if args.goal_roas else None) if has_value else args.goal_cpa
    start, end = parse_range(args.event)
    today = date.today()
    lag = lag_days(fetch_lag(ga, customer_id, today - timedelta(days=1), prefix))
    windows = retro_windows(start, end)
    daily, campaigns = fetch_retro_daily(ga, customer_id, windows[0][2], windows[-1][3], prefix)
    m = {k: window_metrics(window_totals(daily, a, b), has_value) for k, _, a, b in windows}
    kpi = "ROAS" if has_value else "CPA"
    lagged, lagged_conv = fetch_retro_lag(ga, customer_id, windows[0][2], windows[1][3], prefix, has_value)
    carry_info = carry_shares(lagged, windows, lagged_conv)

    print(f"\n# {account.get('name') or account['client']} — retrospektíva akcie {start} až {end}\n")
    matured = windows[-1][3] + timedelta(days=lag) < today
    print(f"Bez mäkkých akcií, konverzie podľa dnešného nastavenia akcií. 90 % konverzií príde do {lag} d."
          + ("" if matured else " ⚠️ Posledné okná ešte dozrievajú.") + "\n")
    print(f"| Okno | Obdobie | Náklad/deň | Kliky/deň | CPC | CPC oproti bežnému | Miera konverzie | Miera oproti bežnému | "
          f"{kpi} podľa kliku | {kpi} podľa dňa konverzie | Rozdiel |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for k, label, a, b in windows:
        x = m[k]
        days = (b - a).days + 1
        print(f"| {label} | {a.strftime('%-d. %-m.')} – {b.strftime('%-d. %-m. %Y')} | {sk_num(x['cost_day'], 1)} | "
              f"{sk_num(x['clicks'] / days, 0)} | {sk_num(x['cpc'], 2) if x['cpc'] else '—'} | "
              f"{'—' if k == 'base' else pct(change(x['cpc'], m['base']['cpc']))} | "
              f"{sk_num(x['cr'] * 100, 2) + ' %' if x['cr'] is not None else '—'} | "
              f"{'—' if k == 'base' else pct(change(x['cr'], m['base']['cr']))} | {fmt(x['click'], has_value)} | "
              f"{fmt(x['date'], has_value)} | {pct(x['gap'])} |")
    print("\nRozdiel = podľa dňa konverzie oproti podľa kliku. Opis, nie záver: podľa dňa konverzie okno získa nákupy "
          "zo starších klikov a stratí nákupy svojich klikov, ktoré prišli až po ňom. Kam kliky z nábehu predali, "
          "meria prvé zistenie nižšie z oneskorenia konverzií.\n")
    for note in retro_notes(m, has_value, goal, carry_info):
        print(f"- {note}")

    # Medziročný rast klikov: predpoklad: rast z týždňov pred akciou sa prenesie do akcie.
    pre0 = start - timedelta(days=GROWTH_DAYS)
    pre_now = fetch_clicks(ga, customer_id, pre0, start - timedelta(days=1), prefix)
    pre_ly = fetch_clicks(ga, customer_id, pre0 - timedelta(days=YEAR), start - timedelta(days=1 + YEAR), prefix)
    ev_ly = fetch_clicks(ga, customer_id, start - timedelta(days=YEAR), end - timedelta(days=YEAR), prefix)
    cur0 = today - timedelta(days=GROWTH_DAYS)
    cur_now = fetch_clicks(ga, customer_id, cur0, today - timedelta(days=1), prefix)
    cur_ly = fetch_clicks(ga, customer_id, cur0 - timedelta(days=YEAR), today - timedelta(days=1 + YEAR), prefix)
    print(f"\n**Medziročný rast klikov** (rovnaké dni v týždni o rok skôr): 6 týždňov pred akciou "
          f"{pct(change(pre_now, pre_ly))}, akcia {pct(change(m['event']['clicks'], ev_ly))}; teraz posledných 6 týždňov "
          f"{pct(change(cur_now, cur_ly))}. Ak sa rast pred akciou a v akcii vlani zhodoval, je dnešný rast odhad pre akciu.")

    # Kampane s aspoň 5 % nákladov akcie
    rows = []
    total_event = m["event"]["cost"] or 1
    for cid, c in campaigns.items():
        cm = {k: window_metrics(window_totals(c["daily"], a, b), has_value) for k, _, a, b in windows}
        if cm["event"]["cost"] / total_event >= 0.05:
            rows.append((cm["event"]["cost"], c["name"], cm))
    if rows:
        print(f"\n**Kampane** (aspoň 5 % nákladov akcie, {kpi} podľa kliku):\n")
        print(f"| Kampaň | Podiel nákladov akcie | Bežné | Nábeh | Akcia | Po akcii | CPC akcia | CPC po akcii | Miera po akcii |")
        print("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for cost, name, cm in sorted(rows, key=lambda r: -r[0]):
            print(f"| {cell(name)} | {cost / total_event * 100:.0f} % | {fmt(cm['base']['click'], has_value)} | "
                  f"{fmt(cm['lead']['click'], has_value)} | {fmt(cm['event']['click'], has_value)} | "
                  f"{fmt(cm['post']['click'], has_value)} | {pct(change(cm['event']['cpc'], cm['base']['cpc']))} | "
                  f"{pct(change(cm['post']['cpc'], cm['base']['cpc']))} | {pct(change(cm['post']['cr'], cm['base']['cr']))} |")
    print("\nVýklad a čo s tým: playbook `operations/playbooks/akcia-skill.md`. Výška sezónnej úpravy: režim `season`.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Vylúčenia dát a sezónne úpravy Smart Biddingu")
    sub = parser.add_subparsers(dest="command", required=True)
    outage = sub.add_parser("outage", help="podozrivé dni a nastavenie vylúčenia")
    who = outage.add_mutually_exclusive_group(required=True)
    who.add_argument("--client")
    who.add_argument("--all", action="store_true")
    outage.add_argument("--broke", help="deň, keď sa meranie pokazilo (YYYY-MM-DD)")
    outage.add_argument("--fixed", help="deň opravy (YYYY-MM-DD)")
    season = sub.add_parser("season", help="výška sezónnej úpravy z minulých akcií")
    season.add_argument("--client", required=True)
    season.add_argument("--event", action="append", required=True, help="minulá akcia OD:DO, možno viackrát")
    season.add_argument("--upcoming", help="plánovaná akcia OD:DO")
    retro = sub.add_parser("retro", help="minulá akcia po fázach: nábeh, akcia, po akcii")
    retro.add_argument("--client", required=True)
    retro.add_argument("--event", required=True, help="minulá akcia OD:DO (napr. BF týždeň 2025-11-24:2025-11-30)")
    retro.add_argument("--goal-roas", type=float, help="cieľ účtu v % (e-shop), na porovnanie okien")
    retro.add_argument("--goal-cpa", type=float, help="cieľ účtu CPA (lead gen)")
    args = parser.parse_args()

    accounts = load_accounts()
    if args.command == "outage" and args.all:
        for account in accounts:
            try:
                cmd_outage(args, account)
            except Exception as exc:  # jeden účet nesmie zastaviť ostatné, povedz to vo výstupe
                print(f"\n# {account['client']}: NEPODARILO SA, {str(exc)[:200]}")
        return 0
    account = next((a for a in accounts if a["client"] == args.client), None)
    if not account:
        print(f"Klient {args.client} nie je v operations/daily-check-config.json.", file=sys.stderr)
        return 1
    {"outage": cmd_outage, "season": cmd_season, "retro": cmd_retro}[args.command](args, account)
    return 0


if __name__ == "__main__":
    sys.exit(main())

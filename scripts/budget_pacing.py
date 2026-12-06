#!/usr/bin/env python3
"""
Čerpanie mesačného rozpočtu (Google Ads)
========================================

ÚČEL
    Kde mesiac skončí oproti mesačnému rozpočtu, kým sa to ešte dá zmeniť. Odpovedá na otázky „čerpáme podľa
    plánu?“, „minieme, alebo prečerpáme?“, „ktorá kampaň prestala míňať?“ a „koľko denne treba do konca mesiaca“.

    Výstup:
      1. STAV: náklady od začiatku mesiaca (do včerajška) oproti očakávanému tempu, lineárne aj podľa dní
         v týždni (víkend nevyzerá ako problém), odhad konca mesiaca a tolerančné pásmo, ktoré sa s dňami zužuje
         (1.–7. ±25 %, 8.–14. ±15 %, 15.–21. ±10 %, 22.–28. ±5 %, potom ±3 %).
      2. TRI ODHADY KONCA MESIACA: tempo od začiatku mesiaca, profil dní v týždni za 28 dní a súčet kampaní
         (každá kampaň najviac svojím dnešným rozpočtom). Najlepší odhad je súčet kampaní, jediný berie ohľad
         na zmenu rozpočtu. Potrebné denné tempo do konca mesiaca vedľa súčtu denných rozpočtov.
      3. KAMPANE: stojí (3 dni bez zobrazení po predchádzajúcom zobrazovaní), brzdí rozpočet, neminie (rozpočet
         nie je limit, jeho zvýšenie nič nezmení), v rozpočte. Značka „po týždňoch“, keď je priemerné CPC nad
         polovicou denného rozpočtu (jeden klik pohne dňom).
      4. NÁVRH DENNÝCH ROZPOČTOV do konca mesiaca (len s `--monthly` a mimo pásma): zvyšok plánu ÷ zostávajúce dni,
         rozdelený medzi rozpočty, ktorých zmena útratu naozaj pohne. Pri nedočerpaní len kampane brzdené rozpočtom
         v pomere dnešných rozpočtov, pri prečerpaní bežiace kampane v pomere dnešnej útraty. Ostatné ostávajú bez
         zmeny s dôvodom. Vedľa návrhu prvý krok v rámci poistky ±20 % zo `ads_write.py` a kde s ním mesiac skončí.
         Strop na doháňanie: potrebné denné tempo nad 2× plán ÷ dni mesiaca skript nenavrhne a povie, že plán sa
         už rozumne dohnať nedá.
      5. ZMENY ROZPOČTOV v mesiaci z archívu zmien a dni s nezvyčajnou útratou (nad 150 % alebo pod 50 % priemeru
         toho istého dňa v týždni za 28 dní).

    Návrh rozpočtov je aritmetika čerpania, nie hodnotenie výkonu: delí pomerne a nevie, ktorá kampaň plní cieľ.
    Ktorá si pridanie zaslúži a z ktorej ubrať ako prvej, povie `budget_advisor.py` (verdikty podľa cieľa).

    Skript LEN ČÍTA a v účte nič nemení.

POUŽITIE
    python3 scripts/budget_pacing.py --client klimaservis --monthly 850
    python3 scripts/budget_pacing.py --client notebookbazar                 # bez plánu: strop 30,4 × denné rozpočty

    --client    klient z operations/daily-check-config.json (povinné)
    --monthly   mesačný rozpočet Google Ads v mene účtu (z sekcia Budget v clients/<klient>/brief.md, inak brief).
                Bez neho sa porovnáva so stropom: Google za kalendárny mesiac neúčtuje viac než 30,4 × priemerný
                denný rozpočet.
    --date      deň, ku ktorému sa počíta (default dnes; posledný celý deň je včerajšok)

OBMEDZENIA
    - Kampaň, ktorá rozpočet nebrzdí, sa odhaduje z priemeru za 28 dní, resp. od poslednej zmeny rozpočtu
      (najmenej 3 dni). Pri čerstvo zvýšenom rozpočte odhad môže zaostať, výstup to pri kampani povie.
    - Zmeny rozpočtov berie z archívu zmien; staršie nepozná.
    - Mesačný plán z registra sa nečíta automaticky (súbory majú rôzny tvar); zadáva sa cez --monthly.
    - Mesačný strop kampane (30,4 × denný rozpočet) sa uplatní, len ak sa jej rozpočet v mesiaci nemenil.
    - Návrh rozpočtov predpokladá, že kampaň brzdená rozpočtom nový rozpočet minie. Pri väčšom zvýšení to nemusí
      platiť (dopyt sa vyčerpá), návrh je preto horná hranica; koľko kampaň unesie, ukáže `budget_advisor.py`, časť 4.
    - Celkový rozpočet na obdobie kampane: Google ho rozkladá sám a v jednotlivé dni môže minúť nerovnomerne.
      Skript berie ako denný rozpočet zvyšok celku ÷ zostávajúce dni kampane a do konca mesiaca nepustí viac,
      než zo zvyšku ostáva.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)
import os

import argparse
import calendar
import json
import sys
from collections import defaultdict
from datetime import date, timedelta

import budget_advisor as ba

PROFILE_DAYS = 28
RECENT_DAYS = 7
MIN_DAYS_AFTER_CHANGE = 3
STOP_DAYS = 3
HOT_DAY, COLD_DAY = 1.5, 0.5
LUMPY_CPC_SHARE = 0.5           # priemerné CPC nad polovicou denného rozpočtu: hodnotiť po týždňoch
CANT_SPEND_LOST = 0.05          # pod touto stratou pre rozpočet a pod 60 % čerpania kampaň rozpočet neminie
BANDS = [(7, 0.25), (14, 0.15), (21, 0.10), (28, 0.05), (31, 0.03)]
CATCHUP_MAX = 2.0               # doháňanie najviac po 2× ideálne denné tempo (plán ÷ dni mesiaca); kto neminie plán
                                # ani pri dvojnásobku, toho nebrzdí rozpočet, a deň za 2× je ešte bežný výkyv
BUDGET_STEP = 0.20              # jeden krok rozpočtu; zhodne s BUDGET_JUMP_PCT v ads_write.py (test to stráži)


def tolerance(day_of_month: int) -> float:
    """Pásmo, v ktorom je odhad konca mesiaca „podľa plánu“. S pribúdajúcimi dňami sa zužuje."""
    return next(band for last, band in BANDS if day_of_month <= last)


def weekday_profile(account_daily: dict[date, float], end: date) -> dict[int, float] | None:
    """Priemerná útrata účtu pre každý deň v týždni za 28 dní končiacich `end`. None, ak chýba celých 28 dní."""
    days = [end - timedelta(days=i) for i in range(PROFILE_DAYS)]
    if min(account_daily, default=end) > days[-1]:
        return None
    sums: dict[int, list[float]] = defaultdict(list)
    for d in days:
        sums[d.weekday()].append(account_daily.get(d, 0.0))
    return {wd: sum(v) / len(v) for wd, v in sums.items()}


def expected_to_date(plan: float, first: date, end: date, last: date, profile: dict[int, float] | None
                     ) -> tuple[float, float | None]:
    """(lineárne, podľa dní v týždni) očakávané náklady od 1. do `end` pri pláne `plan` na celý mesiac."""
    days_in_month = (last - first).days + 1
    elapsed = (end - first).days + 1
    linear = plan * elapsed / days_in_month
    if not profile:
        return linear, None
    month = [first + timedelta(days=i) for i in range(days_in_month)]
    whole = sum(profile[d.weekday()] for d in month)
    done = sum(profile[d.weekday()] for d in month[:elapsed])
    return linear, (plan * done / whole if whole else None)


def projections(mtd: float, first: date, end: date, last: date, profile: dict[int, float] | None,
                campaign_daily: float, campaign_rest: float | None = None) -> dict[str, float | None]:
    """Tri odhady konca mesiaca. `campaign_daily` je súčet denného tempa kampaní (najviac ich rozpočty).
    `campaign_rest` je súčet toho, čo kampane minú do konca mesiaca, keď niektoré bežia len časť zvyšných dní
    (dátum konca, celkový rozpočet); bez neho tempo × zvyšné dni."""
    elapsed = (end - first).days + 1
    remaining = [end + timedelta(days=i) for i in range(1, (last - end).days + 1)]
    rest = campaign_rest if campaign_rest is not None else campaign_daily * len(remaining)
    return {
        "run_rate": mtd / elapsed * ((last - first).days + 1),
        "weekday": mtd + sum(profile[d.weekday()] for d in remaining) if profile else None,
        "campaign_sum": mtd + rest,
    }


def run_days(c: dict, end: date, last: date) -> int:
    """Koľko zo zvyšných dní mesiaca (po `end` do `last`) kampaň beží: od začiatku do dátumu konca."""
    first_day = max(end + timedelta(days=1), c.get("start") or end)
    last_day = min(last, c["end_date"]) if c.get("end_date") else last
    return max((last_day - first_day).days + 1, 0)


def total_budget_state(c: dict, spent: float, end: date) -> dict:
    """Celkový rozpočet na obdobie: zvyšok celku a denné tempo, ktoré ho do konca kampane minie.
    Pred začiatkom kampane sa delí celými dňami kampane."""
    left = max(c["budget_total"] - spent, 0.0)
    begin = max(end + timedelta(days=1), c.get("start") or end)
    days_left = max((c["end_date"] - begin).days + 1, 1) if c.get("end_date") else 1
    return {"left": left, "days_left": days_left, "daily": left / days_left}


def pool_rest(rows: list[dict], remaining: int) -> float:
    """Súčet toho, čo kampane minú do konca mesiaca (`rest`); zdieľaný rozpočet spolu najviac rozpočet × zvyšné dni."""
    pools: dict[str, list[dict]] = defaultdict(list)
    total = 0.0
    for c in rows:
        if c.get("shared"):
            pools[c["budget_resource"]].append(c)
        else:
            total += c["rest"]
    for members in pools.values():
        total += min(sum(c["rest"] for c in members), members[0]["budget"] * remaining)
    return total


def classify(c: dict) -> str:
    """Trieda kampane. Poradie: ešte nezačala, stojí, brzdí rozpočet, neminie, v rozpočte."""
    if c.get("not_started"):
        return "NEZAČALA"
    if c["stopped"]:
        return "STOJÍ"
    if c["lost_budget"] >= ba.BUDGET_LOST_LIMITED or c["utilization"] >= ba.FULL_UTILIZATION:
        return "BRZDÍ ROZPOČET"
    if c["lost_budget"] < CANT_SPEND_LOST and c["utilization"] < ba.UNUSED_UTILIZATION:
        return "NEMINIE"
    return "V ROZPOČTE"


def daily_rate(c: dict) -> float:
    """Denné tempo kampane do konca mesiaca: stojaca 0, brzdená posledné dni, ostatné dlhší priemer; najviac rozpočet."""
    if c["class"] == "STOJÍ":
        return 0.0
    if c["class"] == "NEZAČALA":
        return c["budget"]          # tempo ešte nepoznáme; do konca mesiaca ju ráta až od jej začiatku (run_days)
    rate = c["recent_avg"] if c["class"] == "BRZDÍ ROZPOČET" else c["long_avg"]
    return min(rate, c["budget"]) if c["budget"] else rate


def apply_month_cap(rows: list[dict], remaining: int) -> None:
    """Obmedzí denné tempo kampaní mesačným stropom: Google za kalendárny mesiac neúčtuje viac než 30,4 × denný
    rozpočet. Ráta sa za rozpočet (zdieľaný spolu); keď zvyšok stropu nestačí na tempo do konca mesiaca, tempo sa
    pomerne zníži a kampaň dostane `month_cap` = zvyšok stropu. Rozpočet zmenený v tomto mesiaci sa preskočí
    (strop sa vtedy ráta z priemeru rozpočtov, ktorý nepoznáme)."""
    if remaining <= 0:
        return
    pools: dict[str, list[dict]] = defaultdict(list)
    for c in rows:
        pools[c["budget_resource"]].append(c)
    for members in pools.values():
        budget = members[0]["budget"]
        if not budget or any(c.get("changed_in_month") or c.get("budget_total") for c in members):
            continue          # celkový rozpočet strop 30,4× nemá, drží ho zvyšok celku
        left = max(budget * ba.MONTH_DAYS - sum(c["mtd"] for c in members), 0.0)
        planned = sum(c["rate"] * c.get("run_days", remaining) for c in members)
        if planned > left:
            for c in members:
                c["rate"] = c["rate"] * left / planned if planned else 0.0
                c["month_cap"] = left


def pool_rates(rows: list[dict]) -> float:
    """Súčet denného tempa; kampane na zdieľanom rozpočte spolu najviac tým rozpočtom."""
    pools: dict[str, list[dict]] = defaultdict(list)
    total = 0.0
    for c in rows:
        if c.get("shared"):
            pools[c["budget_resource"]].append(c)
        else:
            total += c["rate"]
    for members in pools.values():
        total += min(sum(c["rate"] for c in members), members[0]["budget"])
    return total


def catch_up(plan: float, mtd: float, days_in_month: int, remaining: int) -> dict:
    """Denné tempo potrebné na plán a jeho strop. `target` je tempo, na ktoré sa návrh rozpočtov cieli: potrebné,
    najviac však CATCHUP_MAX × ideálne (plán ÷ dni mesiaca) a najmenej 0. `max_end` je koniec mesiaca pri strope."""
    ideal = plan / days_in_month
    need = (plan - mtd) / remaining
    cap = CATCHUP_MAX * ideal
    return {"ideal": ideal, "need": need, "cap": cap, "target": min(max(need, 0.0), cap),
            "unreachable": need > cap, "spent_out": need <= 0, "max_end": mtd + cap * remaining}


def budget_units(rows: list[dict], remaining: int) -> list[dict]:
    """Jednotky návrhu rozpočtov: jeden rozpočet = jedna jednotka (kampane na zdieľanom rozpočte spolu).
    `rate` je dnešné denné tempo (najviac rozpočet), `daily` priemer toho, čo jednotka minie denne do konca mesiaca,
    `lock` dôvod, prečo sa jej rozpočet v návrhu nemení (None = dá sa meniť)."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for c in rows:
        groups[c["budget_resource"]].append(c)
    units = []
    for members in groups.values():
        budget = members[0]["budget"]
        rate = sum(c["rate"] for c in members)
        rest = sum(c["rest"] for c in members)
        if len(members) == 1:
            cls = members[0]["class"]
        else:
            # Zdieľaný rozpočet sa posudzuje spolu: jedna kampaň z neho minie málo, hoci rozpočet je vyčerpaný.
            live = [c for c in members if not c.get("not_started")]
            cls = classify({
                "not_started": not live, "stopped": bool(live) and all(c["stopped"] for c in live),
                "lost_budget": max(c["lost_budget"] for c in members),
                "utilization": sum(c["recent_avg"] for c in members) / budget if budget else 0.0})
        if budget:
            rate, rest = min(rate, budget), min(rest, budget * remaining)
        lock = None
        if any(c.get("budget_total") for c in members):
            lock = "celkový rozpočet na obdobie, rozkladá ho Google"
        elif cls == "NEZAČALA":
            lock = "ešte nezačala"
        elif cls == "STOJÍ":
            lock = "stojí, najprv zistiť prečo"
        elif any(c.get("run_days", remaining) < remaining for c in members):
            lock = "končí v mesiaci"
        elif not budget:
            lock = "bez denného rozpočtu"
        units.append({"name": "; ".join(c["name"] for c in members), "shared": len(members) > 1 or members[0]["shared"],
                      "budget": budget, "rate": rate, "daily": rest / remaining if remaining else 0.0,
                      "class": cls, "lock": lock})
    return units


def propose_budgets(units: list[dict], target: float, direction: str) -> dict:
    """Návrh denných rozpočtov, aby útrata do konca mesiaca išla tempom `target` denne.

    direction "up" (nedočerpá): mení sa len rozpočet, ktorý kampaň brzdí; zvýšenie sa delí v pomere dnešných
    rozpočtov. direction "down" (prečerpá): mení sa každý bežiaci rozpočet; nový rozpočet je dnešná útrata krát
    spoločný koeficient, lebo rozpočet nad útratou nič neuberie. Ostatné jednotky ostávajú a rátajú sa tým, čo
    minú aj tak. `step` je prvý krok v rámci ±BUDGET_STEP, `daily_full` / `daily_step` denná útrata po návrhu
    a po prvom kroku. Bez návrhu je `factor` None a `reason` hovorí prečo."""
    out = []
    for u in units:
        u = dict(u)
        if not u["lock"] and direction == "up" and u["class"] != "BRZDÍ ROZPOČET":
            u["lock"] = "rozpočet ju nebrzdí, zvýšenie útratu nepohne"
        out.append(u)
    free = [u for u in out if not u["lock"]]
    fixed = sum(u["daily"] for u in out if u["lock"])
    room = target - fixed
    base = "budget" if direction == "up" else "rate"
    total = sum(u[base] for u in free)
    result = {"units": out, "factor": None, "reason": None, "fixed": fixed, "room": room,
              "daily_full": None, "daily_step": None, "stepped": False}
    if not free or total <= 0:
        result["reason"] = ("žiadnu kampaň nebrzdí rozpočet" if direction == "up"
                            else "žiadna bežiaca kampaň s denným rozpočtom")
        return result
    factor = room / total
    if direction == "up" and factor <= 1:
        result["reason"] = "kampane brzdené rozpočtom majú už dnes rozpočet na potrebné tempo"
        return result
    if direction == "down" and factor >= 1:
        result["reason"] = "dnešná útrata upraviteľných kampaní je už pod potrebným tempom"
        return result
    if direction == "down" and factor <= 0:
        result["reason"] = ("kampane, ktorých rozpočet sa v návrhu nemení, samy minú viac, než z plánu zostáva; "
                            "rozpočtami sa plán nedodrží, ostáva pozastavenie")
        return result
    daily_step = fixed
    for u in free:
        new = u[base] * factor
        u["new"] = new
        u["change"] = new / u["budget"] - 1
        u["step"] = min(max(new, u["budget"] * (1 - BUDGET_STEP)), u["budget"] * (1 + BUDGET_STEP))
        if abs(u["step"] - new) > 1e-9:
            result["stepped"] = True
        # Pri znižovaní rozpočet nad dnešnou útratou nič neuberie: útrata ostane na dnešnom tempe.
        daily_step += u["step"] if direction == "up" else min(u["rate"], u["step"])
    result.update(factor=factor, daily_full=fixed + sum(u["new"] for u in free), daily_step=daily_step)
    return result


def budget_room(rows: list[dict], last: date) -> dict:
    """Koľko kampane pri dnešných rozpočtoch najviac minú. `daily` je súčet denných rozpočtov kampaní, ktoré bežia
    celý mesiac (zdieľaný rozpočet raz). `partial_rest` je to, čo do konca mesiaca ešte môžu minúť kampane
    s koncom v mesiaci alebo s celkovým rozpočtom (rovnomerný podiel zvyšku celku), `partial_mtd` ich útrata
    od 1. Strop mesiaca aj upozornenie na nízke rozpočty musia rátať obe skupiny (kontrola 2. 12. 2026:
    upozornenie bralo len prvú a pri kampani s celkovým rozpočtom zbytočne vyzývalo zvýšiť rozpočty).

    Denný rozpočet sa ráta za rozpočet, nie za kampaň: zdieľaný rozpočet s aspoň jednou kampaňou na celý mesiac
    je celý v `daily` a jeho kampane s koncom v mesiaci nepridajú nič; keď končia všetky, rozpočet prispeje raz,
    na najdlhšie bežiacu z nich (30 €/deň na dve kampane dalo v upozornení 420 € namiesto 300)."""
    def whole(c):
        return not c["budget_total"] and not (c["end_date"] and c["end_date"] < last)

    pools: dict[str, list[dict]] = defaultdict(list)
    daily = partial_rest = partial_mtd = 0.0
    partial = 0
    for c in rows:
        if c["total_state"]:            # celkový rozpočet na obdobie má každá kampaň vlastný
            partial_rest += c["total_state"]["left"] * c["run_days"] / c["total_state"]["days_left"]
            partial_mtd += c["mtd"]
            partial += 1
        else:
            pools[c["budget_resource"]].append(c)
    for members in pools.values():
        if any(whole(c) for c in members):
            daily += members[0]["budget"]
        else:
            partial_rest += members[0]["budget"] * max(c["run_days"] for c in members)
            partial_mtd += sum(c["mtd"] for c in members)
            partial += len(members)
    return {"daily": daily, "partial_rest": partial_rest, "partial_mtd": partial_mtd, "partial": partial}


def campaigns_text(n: int) -> str:
    return f"{n} kampaň" if n == 1 else f"{n} kampane" if 2 <= n <= 4 else f"{n} kampaní"


def flagged_days(account_daily: dict[date, float], start: date, end: date) -> list[tuple[date, float, float]]:
    """Dni v [start, end] s útratou nad 150 % alebo pod 50 % priemeru toho istého dňa v týždni za 28 dní pred ním."""
    out = []
    d = start
    while d <= end:
        same = [account_daily.get(d - timedelta(days=7 * k), 0.0) for k in range(1, 5)]
        avg = sum(same) / len(same)
        cost = account_daily.get(d, 0.0)
        if avg > 0 and (cost > HOT_DAY * avg or cost < COLD_DAY * avg):
            out.append((d, cost, avg))
        d += timedelta(days=1)
    return out


def fetch_daily(ga, customer_id: str, start: date, end: date, prefix: str | None) -> dict[str, dict]:
    """Denné náklady, zobrazenia a kliky všetkých kampaní (aj pozastavených, ktoré v okne míňali)."""
    query = f"""
        SELECT campaign.id, campaign.name, segments.date, metrics.impressions, metrics.clicks, metrics.cost_micros
        FROM campaign
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
          AND campaign.experiment_type = 'BASE' AND metrics.impressions > 0
    """
    out: dict[str, dict] = {}
    for row in ga.search(customer_id=customer_id, query=query):
        if prefix and not row.campaign.name.startswith(prefix):
            continue
        c = out.setdefault(str(row.campaign.id), {"name": row.campaign.name, "days": {}})
        c["days"][date.fromisoformat(row.segments.date)] = {
            "cost": row.metrics.cost_micros / 1e6, "impr": row.metrics.impressions, "clicks": row.metrics.clicks}
    return out


def fetch_spent(ga, customer_id: str, campaigns: dict[str, dict], end: date) -> dict[str, float]:
    """Náklady kampaní s celkovým rozpočtom od ich začiatku do `end` (zvyšok celku)."""
    if not campaigns:
        return {}
    since = min(c["start"] for c in campaigns.values() if c.get("start"))
    ids = ", ".join(campaigns)
    query = f"""
        SELECT campaign.id, metrics.cost_micros
        FROM campaign
        WHERE segments.date BETWEEN '{since.isoformat()}' AND '{end.isoformat()}' AND campaign.id IN ({ids})
    """
    out: dict[str, float] = defaultdict(float)
    for row in ga.search(customer_id=customer_id, query=query):
        out[str(row.campaign.id)] += row.metrics.cost_micros / 1e6
    return out


def window_avg(days: dict[date, dict], start: date, end: date) -> float:
    n = (end - start).days + 1
    return sum(m["cost"] for d, m in days.items() if start <= d <= end) / n if n > 0 else 0.0


def main() -> int:
    parser = argparse.ArgumentParser(description="Čerpanie mesačného rozpočtu (Google Ads)")
    parser.add_argument("--client", required=True)
    parser.add_argument("--monthly", type=float)
    parser.add_argument("--date", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()

    with open(ba.CONFIG_PATH, encoding="utf-8") as fh:
        accounts = [a for a in json.load(fh)["accounts"] if a["client"] == args.client]
    if not accounts:
        print(f"Klient '{args.client}' nie je v konfigurácii.")
        return 1
    account = accounts[0]
    customer_id, prefix = account["customer_id"], account.get("campaign_prefix")
    ga = ba.build_client(account.get("login_customer_id", os.environ.get("GOOGLE_ADS_CUSTOMER_ID", ""))).get_service("GoogleAdsService")
    currency = next(iter(ga.search(
        customer_id=customer_id, query="SELECT customer.currency_code FROM customer"))).customer.currency_code

    end = args.date - timedelta(days=1)                       # dnešok nie je celý
    first = end.replace(day=1)
    last = end.replace(day=calendar.monthrange(end.year, end.month)[1])
    prev_first = (first - timedelta(days=1)).replace(day=1)
    pull_start = min(prev_first, end - timedelta(days=PROFILE_DAYS + 27))   # +4 týždne na príznaky dní
    if end.day == last.day:
        print(f"Včerajšok ({end.isoformat()}) bol posledný deň mesiaca; mesiac je uzavretý, pozri mesačný komentár.")

    enabled = ba.fetch_campaigns(ga, customer_id, prefix)
    # Kampaň ukončená pred začiatkom mesiaca je v API ďalej ENABLED (serving_status ENDED): do mesiaca nepatrí.
    enabled = {cid: c for cid, c in enabled.items() if not (c.get("end_date") and c["end_date"] < first)}
    daily = fetch_daily(ga, customer_id, pull_start, end, prefix)
    totals = {cid: c for cid, c in enabled.items() if c.get("budget_total") and c.get("end_date")}
    spent_total = fetch_spent(ga, customer_id, totals, end)
    recent_start = end - timedelta(days=RECENT_DAYS - 1)
    shares = ba.fetch_impression_share(ga, customer_id, recent_start, end)
    archive = ba.read_archive(args.client)
    budget_changes = ba.last_changes(args.client, {"rozpocet", "priradeny_rozpocet"}, archive)

    account_daily: dict[date, float] = defaultdict(float)
    for c in daily.values():
        for d, m in c["days"].items():
            account_daily[d] += m["cost"]
    mtd = sum(v for d, v in account_daily.items() if first <= d <= end)
    prev_last = first - timedelta(days=1)
    prev_month = sum(v for d, v in account_daily.items() if prev_first <= d <= prev_last)
    profile = weekday_profile(account_daily, end)

    rows = []
    long_start = end - timedelta(days=PROFILE_DAYS - 1)
    for cid, c in enabled.items():
        days = daily.get(cid, {}).get("days", {})
        changed = budget_changes.get(cid, (None,))[0]
        since = changed + timedelta(days=1) if changed and changed >= long_start else None
        fresh = since is not None and (end - since).days + 1 < MIN_DAYS_AFTER_CHANGE
        recent_from = max(recent_start, since) if since and not fresh else recent_start
        long_from = since if since and not fresh else long_start
        # Kampaň spustená v okne: priemer len od jej začiatku, inak ho riedia dni, keď ešte nebežala.
        started = c.get("start")
        if started and started <= end:
            recent_from, long_from = max(recent_from, started), max(long_from, started)
        last3 = [end - timedelta(days=i) for i in range(STOP_DAYS)]
        earlier = any(d < last3[-1] and d >= long_start and m["impr"] > 0 for d, m in days.items())
        clicks = sum(m["clicks"] for d, m in days.items() if d >= long_start)
        cost28 = sum(m["cost"] for d, m in days.items() if d >= long_start)
        tb = total_budget_state(c, spent_total.get(cid, 0.0), end) if cid in totals else None
        row = {
            "id": cid, "name": c["name"], "budget": tb["daily"] if tb else c["budget"], "shared": c["shared"],
            "budget_total": c.get("budget_total") if tb else None, "total_state": tb,
            "start": c.get("start"), "end_date": c.get("end_date"),
            "not_started": bool(c.get("start") and c["start"] > end),
            "budget_resource": c["budget_resource"], "mtd": sum(m["cost"] for d, m in days.items() if d >= first),
            "recent_avg": window_avg(days, recent_from, end), "long_avg": window_avg(days, long_from, end),
            "stopped": earlier and not any(days.get(d, {}).get("impr", 0) > 0 for d in last3),
            "lost_budget": shares.get(cid, {}).get("lost_budget", 0.0),
            "fresh_change": changed if fresh else None, "since_change": since if since and not fresh else None,
            "changed_in_month": bool(changed and changed >= first),
            "lumpy": bool(clicks and c["budget"] and cost28 / clicks > LUMPY_CPC_SHARE * c["budget"]),
        }
        row["utilization"] = row["recent_avg"] / row["budget"] if row["budget"] else 0.0
        row["class"] = classify(row)
        row["rate"] = daily_rate(row)
        row["run_days"] = run_days(row, end, last)
        rows.append(row)
    # Pozastavené alebo odstránené kampane, ktoré tento mesiac míňali: len do nákladov od začiatku mesiaca.
    gone = [(c["name"], sum(m["cost"] for d, m in c["days"].items() if d >= first))
            for cid, c in daily.items() if cid not in enabled]
    gone = [(n, v) for n, v in gone if v > 0]

    apply_month_cap(rows, (last - end).days)
    for c in rows:
        c["rest"] = c["rate"] * c["run_days"]
        if c["total_state"]:
            c["rest"] = min(c["rest"], c["total_state"]["left"])
    campaign_daily = pool_rates(rows)
    # Strop 30,4× platí pre denné rozpočty kampaní, ktoré bežia celý mesiac. Kampaň s koncom v mesiaci a celkový
    # rozpočet prispejú tým, čo už minuli, a najviac tým, čo môžu minúť do svojho konca.
    room = budget_room(rows, last)
    budgets_daily, partial = room["daily"], room["partial"]
    partial_max = room["partial_mtd"] + room["partial_rest"]
    ceiling = budgets_daily * ba.MONTH_DAYS + partial_max
    plan = args.monthly or ceiling
    plan_text = (f"plán {ba.sk_num(args.monthly)} {currency}" if args.monthly else
                 f"strop {ba.sk_num(ceiling)} {currency} (30,4 × súčet denných rozpočtov {ba.sk_num(budgets_daily, 1)}"
                 + (f" + {ba.sk_num(partial_max)} kampane s koncom v mesiaci alebo celkovým rozpočtom" if partial else "")
                 + "; mesačný plán nebol zadaný)")
    linear, weighted = expected_to_date(plan, first, end, last, profile)
    proj = projections(mtd, first, end, last, profile, campaign_daily, pool_rest(rows, (last - end).days))
    best = proj["campaign_sum"]
    band = tolerance(end.day)
    gap = best - plan
    status = ("PODĽA PLÁNU" if abs(gap) <= band * plan else "PREČERPÁ" if gap > 0 else "NEDOČERPÁ")
    remaining = (last - end).days
    confidence = "nízka" if end.day <= 7 else "stredná" if end.day <= 20 else "vysoká"

    print(f"# {account['name']} — čerpanie {first.strftime('%m/%Y')}\n")
    print(f"Ku dňu {end.isoformat()} ({end.day}. z {last.day} dní, zostáva {remaining}) · mena {currency} · "
          f"porovnanie s: {plan_text} · istota odhadu {confidence}. Skript v účte nič nemení.\n")
    expected = weighted if weighted is not None else linear
    print(f"**{status}.** Od začiatku mesiaca {ba.sk_num(mtd)} oproti očakávaným {ba.sk_num(expected)} "
          f"({ba.sk_pct(mtd / expected - 1 if expected else None)}"
          + (f"; lineárne {ba.sk_num(linear)}" if weighted is not None else "") + "). "
          f"Odhad konca mesiaca {ba.sk_num(best)}, {ba.sk_pct(gap / plan if plan else None)} oproti "
          f"{'plánu' if args.monthly else 'stropu'} (pásmo ±{band * 100:.0f} %). Minulý mesiac {ba.sk_num(prev_month)}.")
    if remaining:
        pace = catch_up(plan, mtd, last.day, remaining)
        need = pace["need"]
        if pace["spent_out"]:
            print(f"\n**Plán je už minutý:** od začiatku mesiaca {ba.sk_num(mtd)} pri pláne {ba.sk_num(plan)}. Kampane "
                  f"teraz idú {ba.sk_num(campaign_daily, 1)} denne; každý ďalší deň je nad plán.")
        else:
            print(f"\nDo konca mesiaca treba {ba.sk_num(need, 1)} denne. Kampane teraz idú "
                  f"{ba.sk_num(campaign_daily, 1)} denne, denné rozpočty spolu {ba.sk_num(budgets_daily, 1)}"
                  + (f" (bez kampaní s koncom v mesiaci alebo celkovým rozpočtom; tie do konca mesiaca minú najviac "
                     f"{ba.sk_num(room['partial_rest'])})" if partial else "")
                  + ". Google v jeden deň minie až 2× denný rozpočet, za mesiac však neúčtuje viac než 30,4 × priemer.")
        if args.monthly and pace["unreachable"]:
            print(f"**Plán sa už rozumne dohnať nedá:** potrebné tempo je {ba.sk_num(need / pace['ideal'], 1)}× bežného denného "
                  f"({ba.sk_num(pace['ideal'], 1)} = plán ÷ {last.day} dní). Nad {CATCHUP_MAX:.0f}× nedoháňame: mesiac "
                  f"by skončil nárazovou útratou, ktorú Smart Bidding nestihne využiť. Pri strope "
                  f"{ba.sk_num(pace['cap'], 1)} denne skončí mesiac najviac okolo {ba.sk_num(pace['max_end'])} "
                  f"({ba.sk_pct(pace['max_end'] / plan - 1)} oproti plánu). Zvyšok rieš s klientom (prenos do ďalšieho "
                  f"mesiaca alebo nižší plán), nie rozpočtami.")
        max_rest = budgets_daily * remaining + room["partial_rest"]
        if args.monthly and need * remaining > max_rest:
            print(f"**Rozpočty kampaní sú pod potrebným tempom:** aj keby ich kampane do konca mesiaca minuli celé, "
                  f"mesiac skončí okolo {ba.sk_num(mtd + max_rest)}. Plán sa dá dosiahnuť len vyšším "
                  f"rozpočtom kampaní, ktoré peniaze naozaj minú.")
        cant = [c for c in rows if c["class"] == "NEMINIE"]
        idle = sum(max(c["budget"] - c["rate"], 0) for c in cant if not c["shared"])
        capped = [c for c in rows if c["class"] == "BRZDÍ ROZPOČET"]
        if status == "NEDOČERPÁ" and args.monthly:
            extra = (plan - best) / remaining
            print(f"Chýba {ba.sk_num(extra, 1)} denne. V kampaniach, ktoré rozpočet neminú, leží {ba.sk_num(idle, 1)} "
                  f"denne nevyužitých: zvýšenie ich rozpočtu nepomôže, brzdí ich ponuka, dopyt alebo cielenie. "
                  + (f"Rozpočet brzdí {campaigns_text(len(capped))}; kam pridať a či plnia cieľ, povie "
                     f"`budget_advisor.py` (verdikt ZVÝŠIŤ ROZPOČET)." if capped else
                     "Žiadnu kampaň nebrzdí rozpočet: plán sa rozpočtami nedosiahne, chýba dopyt alebo ponuka."))
        elif status == "PREČERPÁ" and args.monthly:
            cut = (best - plan) / remaining
            print(f"Treba ubrať {ba.sk_num(cut, 1)} denne. Odkiaľ: najprv kampane s verdiktom ROZPOČET NEPRIDÁVAŤ "
                  f"alebo PREVERIŤ v `budget_advisor.py`, kampaň, ktorá plní cieľ, až nakoniec.")

    print("\n## Odhady konca mesiaca\n")
    print("| Spôsob | Odhad | Kedy mu veriť |")
    print("|---|---:|---|")
    print(f"| **Súčet kampaní** (najlepší) | **{ba.sk_num(proj['campaign_sum'])}** | vždy; berie dnešné rozpočty |")
    print(f"| Tempo od začiatku mesiaca | {ba.sk_num(proj['run_rate'])} | od 8. dňa, ak sa rozpočty nemenili |")
    print(f"| Profil dní v týždni (28 dní) | {ba.sk_num(proj['weekday'])} | ak sa rozpočty 28 dní nemenili |")
    spread = [v for v in proj.values() if v]
    if spread and max(spread) > 1.10 * min(spread):
        print("\nOdhady sa líšia o viac než 10 %: zvyčajne zmena rozpočtu v mesiaci (zoznam nižšie) alebo víkendy.")

    print("\n## Kampane\n")
    print("| Kampaň | Rozpočet/deň | Od 1. | Tempo/deň | Čerpanie (7 dní) | Strata pre rozpočet | Trieda | Do konca mesiaca |")
    print("|---|---:|---:|---:|---:|---:|---|---:|")
    order = {"STOJÍ": 0, "BRZDÍ ROZPOČET": 1, "NEMINIE": 2, "V ROZPOČTE": 3, "NEZAČALA": 4}
    for c in sorted(rows, key=lambda c: (order[c["class"]], -c["mtd"])):
        tags = []
        if c["shared"]:
            tags.append("zdieľaný rozpočet")
        if c["lumpy"]:
            tags.append("po týždňoch: CPC nad polovicou rozpočtu")
        if c["fresh_change"]:
            tags.append(f"rozpočet zmenený {c['fresh_change'].isoformat()}, tempo ešte nevidno")
        elif c["since_change"]:
            tags.append(f"tempo od zmeny rozpočtu {c['since_change'].isoformat()}")
        if "month_cap" in c:
            tags.append(f"mesačný strop: zostáva {ba.sk_num(c['month_cap'])}")
        if c["total_state"]:
            tags.append(f"celkový rozpočet {ba.sk_num(c['budget_total'])} na {c['start'].strftime('%-d. %-m.')}–"
                        f"{c['end_date'].strftime('%-d. %-m.')}, zostáva {ba.sk_num(c['total_state']['left'])} "
                        f"na {c['total_state']['days_left']} dní")
        elif c["end_date"] and c["end_date"] < last:
            tags.append(f"končí {c['end_date'].strftime('%-d. %-m.')}")
        name = ba.cell(c["name"]) + (f" ({'; '.join(tags)})" if tags else "")
        print(f"| {name} | {ba.sk_num(c['budget'], 1)} | {ba.sk_num(c['mtd'])} | {ba.sk_num(c['rate'], 1)} "
              f"| {c['utilization'] * 100:.0f} % | {c['lost_budget'] * 100:.0f} % | **{c['class']}** "
              f"| {ba.sk_num(c['mtd'] + c['rest'])} |")
    if gone:
        print(f"\nPozastavené kampane s nákladmi v mesiaci (len v nákladoch od 1.): "
              f"{ba.cell('; '.join(f'{n} {ba.sk_num(v)}' for n, v in gone))}.")
    if any("month_cap" in c for c in rows):
        print("\n**Mesačný strop:** kampane so značkou „mesačný strop“ minuli od 1. toľko, že im do 30,4 × denného "
              "rozpočtu zostáva menej, než by inak minuli. Do konca mesiaca minú najviac tento zvyšok, Google ich "
              "útratu brzdí. Pokles útraty v posledných dňoch mesiaca je preto očakávaný, nie porucha.")
    if any(c["class"] == "STOJÍ" for c in rows):
        print("\n**STOJÍ** znamená 3 dni bez zobrazení po predchádzajúcom zobrazovaní: over stav, schválenie reklám, "
              "platby, rozvrh a dátum konca. Rozpočet takej kampane sa nepresúva, kým nevieš, či je to zámer.")

    if args.monthly and remaining and status != "PODĽA PLÁNU":
        direction = "up" if status == "NEDOČERPÁ" else "down"
        prop = propose_budgets(budget_units(rows, remaining), pace["target"], direction)
        print("\n## Návrh denných rozpočtov do konca mesiaca\n")
        if prop["factor"] is None:
            print(f"Návrh nie je: {prop['reason']}.")
        else:
            print(f"Cieľ {ba.sk_num(pace['target'], 1)} denne"
                  + (f" (strop {CATCHUP_MAX:.0f}× bežného denného tempa, potrebných je {ba.sk_num(need, 1)})"
                     if pace["unreachable"] else "")
                  + (f". Kampane bez zmeny minú {ba.sk_num(prop['fixed'], 1)} denne, na ostatné zostáva "
                     f"{ba.sk_num(prop['room'], 1)}" if any(u["lock"] for u in prop["units"]) else "")
                  + (", delené v pomere dnešných rozpočtov." if direction == "up"
                     else ", delené v pomere dnešnej útraty (rozpočet nad útratou nič neuberie)."))
            print("\n| Rozpočet (kampane) | Trieda | Dnes | Návrh | Zmena | Prvý krok (±20 %) |")
            print("|---|---|---:|---:|---:|---:|")
            for u in sorted(prop["units"], key=lambda u: (bool(u["lock"]), -u["budget"])):
                name = ba.cell(u["name"]) + (" (zdieľaný rozpočet)" if u["shared"] else "")
                if u["lock"]:
                    print(f"| {name} | {u['class']} | {ba.sk_num(u['budget'], 2)} | bez zmeny | — | {u['lock']} |")
                else:
                    big = abs(u["step"] - u["new"]) > 1e-9
                    print(f"| {name} | {u['class']} | {ba.sk_num(u['budget'], 2)} | **{ba.sk_num(u['new'], 2)}** "
                          f"| {ba.sk_pct(u['change'])} | {ba.sk_num(u['step'], 2) if big else 'celý návrh'} |")
            end_full = mtd + prop["daily_full"] * remaining
            print(f"\nS návrhom mesiac skončí okolo {ba.sk_num(end_full)} ({ba.sk_pct(end_full / plan - 1)} oproti plánu)."
                  + (f" Zmeny nad 20 % poistka zápisu zastaví: s prvým krokom skončí okolo "
                     f"{ba.sk_num(mtd + prop['daily_step'] * remaining)}, celý návrh je vedomé rozhodnutie "
                     f"(`allow_large`) alebo viac krokov po sebe." if prop["stepped"] else ""))
            print("Návrh delí pomerne a výkon nepozná: " +
                  ("pridaj len kampani, ktorá plní cieľ (verdikt ZVÝŠIŤ ROZPOČET v `budget_advisor.py`; časť 4 povie, "
                   "po aký rozpočet ďalšie euro cieľ ešte plní). Nový rozpočet kampaň nemusí minúť celý."
                   if direction == "up" else
                   "uber najprv kampani s verdiktom ROZPOČET NEPRIDÁVAŤ alebo PREVERIŤ v `budget_advisor.py`, kampani, "
                   "ktorá plní cieľ, až nakoniec; súčet úspory musí ostať rovnaký.")
                  + " Zmenu v účte schvaľuje používateľ.")

    month_changes = [r for r in archive if r["paka"] == "rozpocet" and r["cas"][:10] >= first.isoformat()
                     and r["cas"][:10] <= end.isoformat() and (not prefix or r["kampan"].startswith(prefix))]
    print("\n## Zmeny rozpočtov v mesiaci\n")
    if month_changes:
        for r in sorted(month_changes, key=lambda r: r["cas"]):
            print(f"- {r['cas'][:16]} {ba.cell(r['kampan'])}: {r['pred'] or '—'} → {r['po']} {r['jednotka']} "
                  f"({r['kto'] or r['cez']})")
    else:
        print("Archív zmien v tomto mesiaci zmenu rozpočtu nezachytil.")

    flags = flagged_days(account_daily, first, end)
    if flags:
        print("\n## Dni s nezvyčajnou útratou\n")
        names = ["po", "ut", "st", "št", "pi", "so", "ne"]
        for d, cost, avg in flags:
            print(f"- {d.isoformat()} ({names[d.weekday()]}): {ba.sk_num(cost)} oproti priemeru {ba.sk_num(avg)} "
                  f"pre tento deň v týždni")
        print("\nDeň hneď po zmene rozpočtu vysvetľuje zmena. Jeden horúci deň nie je prečerpanie, týždeň áno.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

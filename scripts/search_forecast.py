#!/usr/bin/env python3
"""
Prognóza rozpočtu novej Search kampane z Keyword Plannera (Google Ads)
=====================================================================

ÚČEL
    Pred spustením kampane odpovie na „koľko dať do Google Ads“, „koľko stojí X konverzií mesačne“ a „oplatí sa
    to“. Vlastný, priehľadný výpočet z hľadanosti a ponúk Keyword Plannera (výstup `scripts/keyword_planner.py`)
    a z čísel účtu, nie Googlova prognóza. Výklad v routeri `google-ads-campaign-planner` (Krok 2). Výstup:

      1. PREDPOKLADY — každý so zdrojom: CPC v troch scenároch, miera konverzie, CTR, hodnota objednávky.
      2. PLÁN SLOV — slová so službou bez vylúčených, typ zhody pri štarte, strop klikov, financovanie.
      3. PROGNÓZA — priaznivý / stredný / opatrný scenár: kliky, náklady, CPC, konverzie, cena za konverziu
         (pri e-shope aj hodnota a ROAS).
      4. KOĽKO NA CIEĽ — rozpočet na X konverzií v každom scenári, alebo koľko najviac trh dá.
      5. BOD ZVRATU — najvyššia cena za konverziu a CPC, ktoré sa oplatia; bez marže marža, pri ktorej je
         scenár na nule.
      6. PRÍZNAKY — čakajúce slová, slabo financované, nad bodom zvratu, málo klikov za deň, strop trhu.
      7. SEZÓNA — najsilnejší a najslabší mesiac oproti priemeru.

VÝPOČET
    CPC: priaznivý = nízka ponuka na vrch stránky (Google: ~20. percentil toho, čo inzerenti platili), stredný =
    stred pásma, opatrný = vysoká ponuka (~80. percentil). Keď je skutočné CPC porovnateľných kampaní účtu vyššie
    než stredné CPC prognózy, všetky tri scenáre sa zväčšia tým istým pomerom. Slovo bez ponuky dostane medián
    ostatných („požičaná ponuka“). Strop klikov slova = hľadanosť × CTR. Rozpočet ide na slová od najhľadanejšieho
    (alebo v poradí zo súboru --only), každé do svojho stropu. Miera konverzie: stredný = posledných 90 dní,
    priaznivý a opatrný = hranice 90 % intervalu (Wilson) z tých istých 90 dní, nie najlepší a najhorší mesiac;
    6 mesiacov len na porovnanie (pri zmene trendu sa 90 dní a 6 mesiacov môžu líšiť aj viac než dvojnásobne).

    Skript LEN ČÍTA (účet) a nič nemení. Keyword Planner volá `keyword_planner.py`, nie tento skript.

POUŽITIE
    python3 scripts/keyword_planner.py ideas --geo SK --lang sk --seed "záhradné brány,…" --min-volume 10 \\
        --customer-id 1234567890 --out kp.csv
    python3 scripts/search_forecast.py --kp kp.csv --client svetloshop --service "zahrad,bran" \\
        --campaign-contains zahradne-brany --budget 450 --goal 20 --exclude "bazos,lomax"
    python3 scripts/search_forecast.py --kp kp.csv --service "skol" --cvr 0.03 --ctr 0.05 --budget 200 \\
        --close-rate 0.2 --profit 400       # nový klient bez účtu, lead gen

    --kp                CSV z keyword_planner.py (ideas alebo metrics)
    --service           začiatky slov služby bez diakritiky, oddelené čiarkou
    --exclude           slová, ktoré kandidáta vyradia (bazár, konkurent, nepredávaný produkt…)
    --client / --customer-id   účet na CPC, CTR, mieru konverzie a hodnotu objednávky (voliteľné)
    --campaign-contains porovnateľné kampane účtu (časť názvu); inak všetky non-brand Search
    --only              súbor s vybranými slovami (riadok = slovo, poradie = priorita financovania)
    --budget            mesačný rozpočet;  --goal  cieľ konverzií mesačne
    --cvr / --ctr       ručne (0.02 = 2 %), prepíšu účet
    --aov, --margin     e-shop: hodnota objednávky s DPH ako v Ads a marža (0.3); DPH z poľa value_vat
    --close-rate, --profit   lead gen: miera uzavretia a hrubý zisk z nového zákazníka
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import os
import re
import statistics
import sys
from collections import defaultdict
from datetime import date, timedelta

from change_impact import value_divisor                              # rovnaký priečinok
from budget_advisor import cell, sk_num, start_strategy             # rovnaký priečinok
from ngram_search_terms import fold                                 # rovnaký priečinok

DAYS = 30.4
DEFAULT_CTR = 0.05          # bez účtu: hrubý predpoklad, nahradiť po 2 týždňoch kampane
MIN_VOLUME = 10
SAME_NUMBERS_MIN = 50       # iné slová s identickými číslami = jedno hľadanie, až od tejto hľadanosti (pod ňou náhoda)
MIN_CLICKS_DAY = 5
THIN_SHARE = 0.10           # slovo financované pod 10 % stropu: kampaň sa z neho nič nenaučí
CVR_Z = 1.645               # 90 % interval miery konverzie (Wilson)
CEILING_GAP = 1.5           # strop prognózy a kliky dosiahnuteľné rozpočtom sa líšia viac = príznak
EXACT_VOLUME = 100          # presná zhoda k frázovej od 100 hľadaní mesačne
QUESTION = re.compile(r"^(ako|co|čo|kde|kedy|preco|prečo|kolko|koľko|je|su|sú|mozem|môžem|how|what|why|where)\b|"
                      r"\b(co je|čo je|vyznam|význam|definicia|definícia|navod|návod|svojpomocne|diy)\b")
CASES = ("priaznivý", "stredný", "opatrný")


def money_to_float(x: str) -> float | None:
    try:
        return float(x) if x not in ("", None) else None
    except ValueError:
        return None


def load_kp(path: str) -> tuple[list[dict], list[str]]:
    """CSV z keyword_planner.py: slová a mesačné stĺpce (YYYY-MM)."""
    with open(path, encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    months = sorted(k for k in (rows[0].keys() if rows else []) if re.fullmatch(r"\d{4}-\d{2}", k))
    out = []
    for r in rows:
        out.append({"keyword": r["keyword"], "volume": int(float(r.get("avg_monthly_searches") or 0)),
                    "low": money_to_float(r.get("top_bid_low")), "high": money_to_float(r.get("top_bid_high")),
                    "monthly": {m: int(float(r[m] or 0)) for m in months}})
    return out, months


def numbers(r: dict) -> tuple:
    """Odtlačok čísel z Keyword Plannera: hľadanosť, obe ponuky a celý mesačný rad."""
    return (r["volume"], r["low"], r["high"], tuple(sorted(r["monthly"].items())))


def word_set(keyword: str) -> str:
    """Slová bez diakritiky a bez ohľadu na poradie: „exteriérové žiarovky“ = „ziarovky exterierove“."""
    return " ".join(sorted(fold(keyword).split()))


def spelled(keyword: str) -> int:
    """Koľko znakov s diakritikou: zo zhodných zápisov sa ukáže ten spisovný."""
    return sum(1 for ch in keyword if ord(ch) > 127)


def merge_variants(rows: list[dict]) -> tuple[list[dict], list[tuple[str, str, list[str]]]]:
    """Blízke varianty, ktoré v kampani zachytí jedno slovo, ako jeden riadok plánu.

    Keyword Planner pri nápadoch vracia blízke varianty ako samostatné riadky (overené 2. 12. 2026: aj
    desiatka dvojíc s identickou hľadanosťou, ponukami aj mesačným radom v jednej téme). Pravidlá:
    - rovnaké slová (diakritika, poradie) s identickými číslami = jedno hľadanie, ráta sa raz;
    - rovnaké slová s rôznymi číslami = Planner ich meria zvlášť (tvar s diakritikou a bez nej, každý s inou
      hľadanosťou a špičkou), slovo v účte zachytí oba tvary: hľadanosť a mesačný rad sa sčítajú, ponuky ostanú
      z najhľadanejšieho tvaru;
    - iné slová s identickými číslami od SAME_NUMBERS_MIN hľadaní a s nerovným radom = Planner ich zlúčil ako
      blízke varianty („tree removal austin“ a „… tx“), ráta sa raz. Pod prahom sa čísla zhodujú náhodou.
    Vráti riadky s poľom `variants` (všetky zápisy) a poznámky (druh, ponechaný zápis, ostatné)."""
    notes: list[tuple[str, str, list[str]]] = []
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        groups[word_set(r["keyword"])].append(r)

    merged: list[dict] = []
    for group in groups.values():
        by_numbers: dict[tuple, list[dict]] = defaultdict(list)
        for r in group:
            by_numbers[numbers(r)].append(r)
        distinct = []
        for same in by_numbers.values():
            keep = max(same, key=lambda r: (spelled(r["keyword"]), -len(r["keyword"])))
            if len(same) > 1:
                notes.append(("raz", keep["keyword"], [r["keyword"] for r in same if r is not keep]))
            distinct.append(dict(keep, variants=[r["keyword"] for r in same]))
        if len(distinct) == 1:
            merged.append(distinct[0])
            continue
        top = max(distinct, key=lambda r: r["volume"])
        monthly: dict[str, int] = defaultdict(int)
        for r in distinct:
            for m, v in r["monthly"].items():
                monthly[m] += v
        merged.append(dict(top, volume=sum(r["volume"] for r in distinct), monthly=dict(monthly),
                           variants=[v for r in distinct for v in r["variants"]]))
        notes.append(("sčítané", top["keyword"], [r["keyword"] for r in distinct if r is not top]))

    out: list[dict] = []
    seen: dict[tuple, dict] = {}
    for r in sorted(merged, key=lambda r: -r["volume"]):
        values = list(r["monthly"].values())
        if r["volume"] >= SAME_NUMBERS_MIN and len(set(values)) > 1:
            twin = seen.get(numbers(r))
            if twin:
                twin["variants"] = twin["variants"] + r["variants"]
                notes.append(("raz", twin["keyword"], [r["keyword"]]))
                continue
            seen[numbers(r)] = r
        out.append(r)
    return out, notes


def select_keywords(rows: list[dict], stems: list[str], exclude: list[str],
                    notes: list | None = None) -> tuple[list[dict], list[tuple[str, str]]]:
    """Kandidáti: obsahujú slovo služby, nie sú vylúčení ani otázky, hľadanosť 10+ po zlúčení blízkych variantov
    (merge_variants). Zlúčenia pripíše do `notes`, ak ho volajúci dá."""
    candidates: list[dict] = []
    left: list[tuple[str, str]] = []
    for r in rows:
        f = fold(r["keyword"])
        tokens = f.split()
        if not any(t.startswith(s) for t in tokens for s in stems):
            continue
        hit = next((e for e in exclude if any(t.startswith(e) for t in tokens) or (" " in e and e in f)), None)
        if hit:
            left.append((r["keyword"], f"vylúčené slovo „{hit}“"))
            continue
        if QUESTION.search(f):
            left.append((r["keyword"], "otázka alebo „čo je“"))
            continue
        candidates.append(r)
    merged, merge_notes = merge_variants(candidates)
    if notes is not None:
        notes.extend(merge_notes)
    plan = []
    for r in merged:
        if r["volume"] < MIN_VOLUME:
            left.append((r["keyword"], f"hľadanosť pod {MIN_VOLUME}"))
            continue
        plan.append(r)
    return plan, left


def fill_bids(rows: list[dict]) -> None:
    """Slovo bez ponuky dostane medián ostatných a príznak; ponuka 0 nie je lacný klik, ale chýbajúce dáta."""
    lows = [r["low"] for r in rows if r["low"]]
    highs = [r["high"] for r in rows if r["high"]]
    med_low = statistics.median(lows) if lows else None
    med_high = statistics.median(highs) if highs else None
    for r in rows:
        r["borrowed"] = not r["low"] or not r["high"]
        r["low"] = r["low"] or med_low
        r["high"] = r["high"] or med_high


def case_cpc(r: dict, case: str, mid_factor: float = 1.0) -> float | None:
    if r["low"] is None or r["high"] is None:
        return None
    if case == "priaznivý":
        return r["low"] * mid_factor
    if case == "opatrný":
        return r["high"] * mid_factor
    return (r["low"] + r["high"]) / 2 * mid_factor


def wilson(conv: float, clicks: float, z: float = CVR_Z) -> tuple[float, float] | None:
    """Interval miery konverzie. Pri našich objemoch skáče mesiac od mesiaca, interval z celého obdobia nie."""
    if not clicks:
        return None
    p = conv / clicks
    if p >= 1:
        # Google Ads vie započítať viac konverzií na klik (počítanie „každá“), binomický model tu neplatí
        # a odmocnina by bola zo záporného čísla. Interval z počtu konverzií (Poisson, normálne priblíženie).
        half = z * conv ** 0.5 / clicks
        return max(p - half, 0.0), p + half
    denom = 1 + z * z / clicks
    centre = (p + z * z / (2 * clicks)) / denom
    half = z * ((p * (1 - p) / clicks + z * z / (4 * clicks * clicks)) ** 0.5) / denom
    return max(centre - half, 0.0), centre + half


def start_clicks(budget: float, mid: dict) -> tuple[float, float]:
    """(kliky, podľa ktorých sa volí stratégia na štart, kliky z rozpočet ÷ CPC). Rozhodujú kliky, ktoré prognóza
    v strednom scenári naozaj čaká: keď dopyt na slová nestačí, rozpočet ÷ CPC ich nadhodnotí a pravidlo „pod 500
    klikov mesačne“ by dalo inú stratégiu než tabuľka nad ním (kontrola 2. 12. 2026)."""
    by_budget = budget / (mid["cost"] / mid["clicks"])
    return min(mid["clicks"], by_budget), by_budget


def fund(rows: list[dict], budget: float | None, ctr: float, case: str, mid_factor: float = 1.0,
         clicks_needed: float | None = None) -> dict:
    """Rozpočet na slová v poradí priority (najhľadanejšie, alebo poradie zo súboru), každé do stropu klikov.
    Buď do vyčerpania rozpočtu, alebo do potrebného počtu klikov."""
    order = sorted((r for r in rows if case_cpc(r, "stredný") is not None), key=lambda r: r.get("priority", -r["volume"]))
    left_budget, left_clicks = budget, clicks_needed
    funded, clicks, cost = [], 0.0, 0.0
    for r in order:
        cpc = case_cpc(r, case, mid_factor)
        ceiling = r["volume"] * ctr
        take = ceiling
        if left_budget is not None:
            take = min(take, max(left_budget, 0) / cpc if cpc else 0)
        if left_clicks is not None:
            take = min(take, max(left_clicks, 0))
        funded.append({**r, "cpc": cpc, "ceiling": ceiling, "clicks": take, "cost": take * cpc,
                       "share": take / ceiling if ceiling else 0.0})
        clicks += take
        cost += take * cpc
        if left_budget is not None:
            left_budget -= take * cpc
        if left_clicks is not None:
            left_clicks -= take
    full_cost = sum(r["volume"] * ctr * case_cpc(r, case, mid_factor) for r in order)
    full_clicks = sum(r["volume"] * ctr for r in order)
    return {"keywords": funded, "clicks": clicks, "cost": cost, "full_cost": full_cost, "full_clicks": full_clicks}


def break_even(aov: float | None, margin: float | None, vat: float, close_rate: float | None,
               profit: float | None) -> float | None:
    """Najvyššia cena za konverziu, ktorá sa ešte vráti pri prvom nákupe."""
    if close_rate and profit:
        return close_rate * profit
    if aov and margin:
        return aov / vat * margin
    return None


def margin_at_zero(cpa: float | None, aov: float | None, vat: float) -> float | None:
    """Pri akej marži je cena za konverziu presne na nule (bez marže z briefu)."""
    return cpa / (aov / vat) if cpa and aov else None


def seasonality(rows: list[dict], months: list[str]) -> dict | None:
    totals = {m: sum(r["monthly"].get(m, 0) for r in rows) for m in months}
    if not totals or not any(totals.values()):
        return None
    avg = sum(totals.values()) / len(totals)
    hi = max(totals, key=totals.get)
    lo = min(totals, key=totals.get)
    return {"peak": hi, "peak_diff": totals[hi] / avg - 1, "low": lo, "low_diff": totals[lo] / avg - 1}


def reachable_clicks(clicks_month: float, share: float | None, rank_lost: float) -> float | None:
    """Kliky mesačne, ktoré bežiacim kampaniam dá väčší rozpočet: skutočné ÷ podiel zobrazení × (1 − strata hodnotením).
    Stratu hodnotením rozpočet neodstráni, stratu rozpočtom áno, preto sa neráta len s podielom zobrazení."""
    return clicks_month / share * (1 - rank_lost) if clicks_month and share else None


def ceiling_gap(full_clicks: float, reach: float | None) -> float | None:
    """Koľkokrát je strop prognózy vyšší (nad 1) alebo nižší (pod 1) než dosiahnuteľné kliky; None v pásme CEILING_GAP."""
    if not reach or not full_clicks:
        return None
    ratio = full_clicks / reach
    return ratio if ratio > CEILING_GAP or ratio < 1 / CEILING_GAP else None


def impression_shares(rows: list[tuple[float, float, float, float]]) -> dict | None:
    """Podiel zobrazení a straty viacerých kampaní spolu, vážené možnými zobrazeniami (zobrazenia ÷ podiel).
    Riadok = (zobrazenia, podiel, strata rozpočtom, strata hodnotením); kampaň bez podielu sa vynechá."""
    eligible = [(impr / share, share, budget, rank) for impr, share, budget, rank in rows if impr and share]
    total = sum(e[0] for e in eligible)
    if not total:
        return None
    return {k: sum(e[0] * e[i] for e in eligible) / total for i, k in ((1, "share"), (2, "budget_lost"), (3, "rank_lost"))}


def account_numbers(account: dict, contains: str | None, ga=None, today: date | None = None) -> dict:
    """CPC, CTR, miera konverzie (30 dní a mesačne za 6 mesiacov) a hodnota objednávky porovnateľných kampaní.

    Len kampane klienta (campaign_prefix účtu, audit 5. 11. 2026, nález 4) a konverzie bez mäkkých akcií
    (košík, zobrazenie stránky…: SOFT_CATEGORIES, nález 5). Mäkké sú v „soft“ ako diagnostika."""
    from budget_advisor import SOFT_CATEGORIES, build_client          # rovnaký priečinok
    if ga is None:
        ga = build_client(account.get("login_customer_id") or os.environ["GOOGLE_ADS_CUSTOMER_ID"]).get_service("GoogleAdsService")
    cid = account["customer_id"]
    prefix = account.get("campaign_prefix")
    brand = [fold(b) for b in account.get("brand") or [] if fold(b)] + ["brand"]
    end = (today or date.today()) - timedelta(days=1)

    def keep(name: str) -> bool:
        if prefix and not name.startswith(prefix):
            return False
        f = fold(name).replace(" ", "")
        if contains:
            return fold(contains).replace(" ", "") in f
        return not any(b.replace(" ", "") in f for b in brand)

    def totals(start: date, seg: str = "") -> dict:
        out: dict = defaultdict(lambda: {"cost": 0.0, "clicks": 0, "impr": 0, "conv": 0.0, "value": 0.0, "soft": 0.0})
        where = (f"campaign.advertising_channel_type = 'SEARCH' AND campaign.experiment_type = 'BASE' "
                 f"AND segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'")
        for r in ga.search(customer_id=cid, query=f"""
                SELECT campaign.name{', ' + seg if seg else ''}, metrics.cost_micros, metrics.clicks,
                       metrics.impressions, metrics.conversions, metrics.conversions_value
                FROM campaign WHERE {where}"""):
            if not keep(r.campaign.name):
                continue
            o = out[r.segments.month if seg else "all"]
            o["cost"] += r.metrics.cost_micros / 1e6
            o["clicks"] += r.metrics.clicks
            o["impr"] += r.metrics.impressions
            o["conv"] += r.metrics.conversions
            o["value"] += r.metrics.conversions_value
        # Kategória konverzie sa nedá spojiť s klikmi a nákladmi v jednom dotaze, mäkké akcie sa odčítajú zvlášť.
        for r in ga.search(customer_id=cid, query=f"""
                SELECT campaign.name{', ' + seg if seg else ''}, segments.conversion_action_category,
                       metrics.conversions, metrics.conversions_value
                FROM campaign WHERE {where} AND metrics.conversions > 0"""):
            if not keep(r.campaign.name) or r.segments.conversion_action_category.name not in SOFT_CATEGORIES:
                continue
            o = out[r.segments.month if seg else "all"]
            o["soft"] += r.metrics.conversions
            o["conv"] = max(round(o["conv"] - r.metrics.conversions, 6), 0.0)
            o["value"] = max(round(o["value"] - r.metrics.conversions_value, 6), 0.0)
        return out

    is_rows = [(r.metrics.impressions, r.metrics.search_impression_share, r.metrics.search_budget_lost_impression_share,
                r.metrics.search_rank_lost_impression_share) for r in ga.search(customer_id=cid, query=f"""
            SELECT campaign.name, metrics.impressions, metrics.search_impression_share,
                   metrics.search_budget_lost_impression_share, metrics.search_rank_lost_impression_share
            FROM campaign WHERE campaign.advertising_channel_type = 'SEARCH' AND campaign.experiment_type = 'BASE'
              AND segments.date BETWEEN '{(end - timedelta(days=29)).isoformat()}' AND '{end.isoformat()}'
              AND metrics.impressions > 0""") if keep(r.campaign.name)] if contains else []
    t30 = totals(end - timedelta(days=29))["all"]
    t90 = totals(end - timedelta(days=89))["all"]
    t180 = totals(end - timedelta(days=181))["all"]
    interval = wilson(t90["conv"], t90["clicks"]) if t90["conv"] else None
    return {"cpc": t30["cost"] / t30["clicks"] if t30["clicks"] else None,
            "ctr": t30["clicks"] / t30["impr"] if t30["impr"] else None,
            "cvr": t90["conv"] / t90["clicks"] if t90["clicks"] and t90["conv"] else None,
            "cvr6": t180["conv"] / t180["clicks"] if t180["clicks"] and t180["conv"] else None, "t90": t90,
            "cvr_best": interval[1] if interval else None, "cvr_worst": interval[0] if interval else None,
            "conv6": t180["conv"], "aov": t90["value"] / t90["conv"] if t90["conv"] and t90["value"] else None,
            "clicks30": t30["clicks"], "soft90": t90["soft"], "shares": impression_shares(is_rows)}


def main() -> int:
    parser = argparse.ArgumentParser(description="Prognóza rozpočtu novej Search kampane z Keyword Plannera")
    parser.add_argument("--kp", required=True)
    parser.add_argument("--service", required=True)
    parser.add_argument("--exclude", default="")
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--client")
    target.add_argument("--customer-id")
    parser.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    parser.add_argument("--campaign-contains")
    parser.add_argument("--only")
    parser.add_argument("--budget", type=float)
    parser.add_argument("--goal", type=float)
    parser.add_argument("--cvr", type=float)
    parser.add_argument("--ctr", type=float)
    parser.add_argument("--aov", type=float)
    parser.add_argument("--margin", type=float)
    parser.add_argument("--close-rate", type=float)
    parser.add_argument("--profit", type=float)
    parser.add_argument("--top", type=int, default=25)
    args = parser.parse_args()
    if not args.budget and not args.goal:
        print("Zadaj --budget (mesačný), --goal (konverzie mesačne) alebo oboje.")
        return 1

    stems = [fold(s).replace(" ", "") for s in args.service.split(",") if fold(s)]
    exclude = [fold(e) for e in args.exclude.split(",") if fold(e)]
    rows, months = load_kp(args.kp)
    merges: list = []
    plan, left = select_keywords(rows, stems, exclude, merges)
    if args.only:
        with open(args.only, encoding="utf-8") as fh:
            wanted = [fold(l.strip().strip('"[]')) for l in fh if l.strip() and not l.startswith("#")]
        order = {w: i for i, w in enumerate(wanted)}

        def rank(r: dict) -> int | None:
            """Riadok zlúčený z variantov sa nájde podľa ktoréhokoľvek zápisu."""
            hits = [order[fold(v)] for v in r.get("variants", [r["keyword"]]) if fold(v) in order]
            return min(hits) if hits else None
        found = {fold(v) for r in plan for v in r.get("variants", [r["keyword"]])}
        missing = [w for w in wanted if w not in found]
        plan = [dict(r, priority=rank(r)) for r in plan if rank(r) is not None]
        if missing:
            print(f"Zo súboru --only nie je v pláne (bez hľadanosti, vyradené alebo bez služby): {', '.join(missing[:10])}\n")
    fill_bids(plan)
    if not plan:
        print("Po filtri neostalo žiadne slovo so službou. Skontroluj --service a --exclude.")
        return 1

    acc, account, vat = {}, None, 1.0
    if args.client or args.customer_id:
        from search_structure import load_accounts                  # rovnaký priečinok
        if args.client:
            found = [a for a in load_accounts() if a["client"] == args.client]
            if not found:
                print(f"Klient '{args.client}' nie je v konfigurácii.")
                return 1
            account = found[0]
        else:
            account = {"customer_id": args.customer_id, "login_customer_id": args.login_customer_id, "brand": []}
        vat = value_divisor(account)
        acc = account_numbers(account, args.campaign_contains)
    scope = f"kampane s „{args.campaign_contains}“" if args.campaign_contains else "non-brand Search účtu"
    ctr, ctr_src = ((args.ctr, "zadané") if args.ctr else (acc["ctr"], f"{scope}, 30 dní") if acc.get("ctr") and
                    acc.get("clicks30", 0) >= 100 else (DEFAULT_CTR, "hrubý predpoklad 5 %, nahradiť po 2 týždňoch"))
    cvr, cvr_src = ((args.cvr, "zadané") if args.cvr else (acc["cvr"], f"{scope}, 90 dní, "
                    f"{sk_num(acc['t90']['conv'], 1)} konverzií bez mäkkých akcií"
                    + (f" (košík a pod. {sk_num(acc['soft90'], 1)} sa nerátajú)" if acc.get("soft90") else "")
                    + f"; 6 mesiacov {sk_num((acc.get('cvr6') or 0) * 100, 2)} %")
                    if acc.get("cvr") else (None, "chýba"))
    cvr_case = {"priaznivý": cvr, "stredný": cvr, "opatrný": cvr}
    if not args.cvr and acc.get("cvr_best"):
        cvr_case.update({"priaznivý": acc["cvr_best"], "opatrný": acc["cvr_worst"]})
    aov = args.aov or acc.get("aov")
    margin = args.margin if args.margin is not None else (account or {}).get("margin")
    be = break_even(aov, margin, vat, args.close_rate, args.profit)

    # stredný scenár: zväčšiť skutočným CPC účtu, keď je vyššie
    base_mid = fund(plan, args.budget, ctr, "stredný")
    blended = base_mid["cost"] / base_mid["clicks"] if base_mid["clicks"] else None
    mid_factor = acc["cpc"] / blended if acc.get("cpc") and blended and acc["cpc"] > blended else 1.0
    results = {c: fund(plan, args.budget, ctr, c, mid_factor) for c in CASES}

    cur = "EUR"
    with open(args.kp, encoding="utf-8-sig") as fh:
        first = next(csv.DictReader(fh), {})
        cur = first.get("currency") or cur

    def m(x: float | None, d: int = 0) -> str:
        return "—" if x is None else f"{sk_num(x, d)} {cur}"

    def pct(x: float | None, d: int = 1) -> str:
        return "—" if x is None else f"{sk_num(x * 100, d)} %"

    print(f"# Prognóza rozpočtu Search — {', '.join(stems)}\n")
    print(f"Zdroj hľadanosti a ponúk: Keyword Planner ({os.path.basename(args.kp)}, séria {months[0] if months else '?'} – "
          f"{months[-1] if months else '?'}); čísla účtu: {account.get('name') if account else 'bez účtu'}. "
          f"Všetko je odhad, nie sľub.\n")
    print("## 1. Predpoklady\n")
    print(f"- CPC: priaznivý = nízka ponuka na vrch stránky (~20. percentil), stredný = stred pásma, opatrný = vysoká "
          f"(~80. percentil)" + (f"; všetky scenáre zväčšené {sk_num(mid_factor, 2)}× na skutočné CPC {m(acc['cpc'], 2)} "
                                 f"({scope}, 30 dní)" if mid_factor > 1 else
                                 f"; skutočné CPC účtu {m(acc.get('cpc'), 2)} nie je vyššie než stredné" if acc.get("cpc") else ""))
    print(f"- CTR (strop klikov = hľadanosť × CTR): {pct(ctr)} ({ctr_src})")
    print(f"- Miera konverzie: {pct(cvr, 2)} ({cvr_src})" + (
        f"; priaznivý {pct(cvr_case['priaznivý'], 2)} a opatrný {pct(cvr_case['opatrný'], 2)} = hranice 90 % intervalu"
        if cvr_case["priaznivý"] != cvr else ""))
    if aov:
        print(f"- Hodnota konverzie: {m(aov, 2)} ({'zadané' if args.aov else scope + ', 90 dní'}), bez DPH{' a vratiek' if (account or {}).get('returns') else ''} "
              f"{m(aov / vat, 2)}")
    t = acc.get("t90")
    if t and t["clicks"]:
        print(f"- **Skutočnosť porovnateľných kampaní za 90 dní** (kontrola prognózy): mesačne ~{m(t['cost'] / 90 * DAYS)}, "
              f"CPC {m(t['cost'] / t['clicks'], 2)}, konverzie ~{sk_num(t['conv'] / 90 * DAYS, 1)}, cena za konverziu "
              f"{m(t['cost'] / t['conv'], 2) if t['conv'] else '—'}"
              + (f", ROAS {pct(t['value'] / t['cost'], 0)}" if t["value"] and t["cost"] else ""))
    sh, reach = acc.get("shares"), None
    if args.campaign_contains and sh and acc.get("clicks30", 0) >= 100:
        real = acc["clicks30"] / 30 * DAYS
        reach = reachable_clicks(real, sh["share"], sh["rank_lost"])
        print(f"- **Kliky porovnateľných kampaní** (30 dní): {sk_num(real)} mesačne pri podiele zobrazení {pct(sh['share'], 0)} "
              f"(strata rozpočtom {pct(sh['budget_lost'], 0)}, hodnotením {pct(sh['rank_lost'], 0)}); väčším rozpočtom "
              f"dosiahnuteľných ~{sk_num(reach)}. Strop prognózy: {sk_num(results['stredný']['full_clicks'])}.")
    print(f"- Mesiac = {sk_num(DAYS, 1)} dňa. Ponuka na vrch stránky nie je priemerné CPC, preto tri scenáre.\n")

    print(f"## 2. Plán slov ({len(plan)} slov so službou, poradie financovania: "
          f"{'zo súboru --only' if args.only else 'od najhľadanejšieho'})\n")
    mid = results["stredný"]
    print("| Slovo | Hľadanosť | Ponuka low–high | Zhoda pri štarte | Strop klikov | Financované (stredný) |")
    print("|---|---:|---|---|---:|---:|")
    for r in mid["keywords"][:args.top]:
        match = "frázová + presná" if r["volume"] >= EXACT_VOLUME else "frázová"
        print(f"| {cell(r['keyword'])} | {r['volume']} | {sk_num(r['low'], 2)}–{sk_num(r['high'], 2)}"
              f"{' (požičaná)' if r['borrowed'] else ''} | {match} | {sk_num(r['ceiling'], 0)} | {r['share'] * 100:.0f} % |")
    if len(mid["keywords"]) > args.top:
        print(f"\n… a ďalších {len(mid['keywords']) - args.top} slov.")
    if left:
        reasons = defaultdict(list)
        for kw, why in left:
            reasons[why].append(kw)
        print("\n**Vyradené:** " + "; ".join(f"{why} ({len(k)}): {cell(', '.join(k[:8]))}{' …' if len(k) > 8 else ''}"
                                          for why, k in reasons.items()))
    if merges:
        once = [f"{keep} = {', '.join(other)}" for kind, keep, other in merges if kind == "raz"]
        summed = [f"{keep} + {', '.join(other)}" for kind, keep, other in merges if kind == "sčítané"]
        print("\n**Zlúčené blízke varianty** (v kampani ich zachytí jedno slovo): "
              + (f"rovnaké čísla, ráta sa raz ({len(once)}): {cell('; '.join(once[:6]))}{' …' if len(once) > 6 else ''}"
                 if once else "")
              + ("; " if once and summed else "")
              + (f"tvary merané zvlášť, hľadanosť sčítaná ({len(summed)}): {cell('; '.join(summed[:6]))}"
                 f"{' …' if len(summed) > 6 else ''}" if summed else ""))

    print("\n## 3. Prognóza\n")
    head = "| | " + " | ".join(CASES) + " |"
    print(head)
    print("|---|" + "---:|" * len(CASES))
    lines = {"Rozpočet mesačne": [], "Kliky": [], "Kliky za deň": [], "CPC": [], "Konverzie": [], "Cena za konverziu": []}
    if aov:
        lines["Hodnota konverzií"] = []
        lines["ROAS"] = []
    for c in CASES:
        r = results[c]
        conv = r["clicks"] * cvr_case[c] if cvr_case[c] else None
        cpa = r["cost"] / conv if conv else None
        r.update({"conv": conv, "cpa": cpa})
        lines["Rozpočet mesačne"].append(m(r["cost"]))
        lines["Kliky"].append(sk_num(r["clicks"]))
        lines["Kliky za deň"].append(sk_num(r["clicks"] / DAYS, 1))
        lines["CPC"].append(m(r["cost"] / r["clicks"], 2) if r["clicks"] else "—")
        lines["Konverzie"].append(sk_num(conv, 1) if conv is not None else "—")
        lines["Cena za konverziu"].append(m(cpa, 2))
        if aov:
            lines["Hodnota konverzií"].append(m(conv * aov) if conv else "—")
            lines["ROAS"].append(pct(conv * aov / r["cost"], 0) if conv and r["cost"] else "—")
    for k, v in lines.items():
        print(f"| {k} | " + " | ".join(v) + " |")
    if not cvr:
        print("\nBez miery konverzie sa končí pri klikoch a nákladoch: zadaj --cvr so zdrojom.")

    if args.budget and mid["clicks"]:
        clicks, by_budget = start_clicks(args.budget, mid)
        basis = (f"kliky stredného scenára ({sk_num(clicks)} mesačne; rozpočet by pri tomto CPC kúpil "
                 f"{sk_num(by_budget)}, dopyt na tieto slová toľko nedá)" if by_budget > clicks * 1.01
                 else f"kliky stredného scenára ({sk_num(clicks)} mesačne)")
        print(f"\n**Stratégia na štart** (nebrand, bidding playbook „Štart bez dát“): "
              f"{start_strategy(clicks)}; podľa: {basis}.")

    if args.goal and cvr:
        print(f"\n## 4. Koľko na {sk_num(args.goal)} konverzií mesačne\n")
        for c in CASES:
            need = args.goal / cvr_case[c]
            g = fund(plan, None, ctr, c, mid_factor, clicks_needed=need)
            if g["clicks"] + 1e-6 < need:
                most = g["full_clicks"] * cvr_case[c]
                print(f"- {c}: trh na tieto slová nestačí, najviac ~{sk_num(most, 1)} konverzií za {m(g['full_cost'])}")
            else:
                print(f"- {c}: {m(g['cost'])} mesačne ({sk_num(need)} klikov, {sk_num(need / DAYS, 1)} denne)")

    print("\n## 5. Bod zvratu\n")
    if be:
        max_cpc = be * cvr if cvr else None
        print(f"Najvyššia cena za konverziu, ktorá sa vráti pri prvom nákupe: **{m(be, 2)}** "
              + ("(miera uzavretia × zisk zo zákazníka)" if args.close_rate else f"(hodnota bez DPH × marža {pct(margin, 0)})")
              + (f"; najvyššie CPC pri strednej miere konverzie {m(max_cpc, 2)}." if max_cpc else "."))
        for c in CASES:
            cpa = results[c]["cpa"]
            if cpa:
                print(f"- {c}: {m(cpa, 2)} → {'pod bodom zvratu, vráti sa' if cpa <= be else 'nad bodom zvratu, prerába'}")
    elif aov:
        print("Marža chýba (brief, `margin` v daily-check-config.json alebo --margin). Pri akej marži je scenár na nule:")
        for c in CASES:
            z = margin_at_zero(results[c]["cpa"], aov, vat)
            print(f"- {c}: marža {pct(z, 0)}" + (" (nad 100 %: nevráti sa pri žiadnej marži)" if z and z > 1 else "")
                  if z else f"- {c}: —")
    else:
        print("Chýba hodnota konverzie: e-shop --aov a --margin, lead gen --close-rate a --profit.")

    print("\n## 6. Príznaky\n")
    flags = []
    waiting = [r for r in mid["keywords"] if r["clicks"] <= 1e-9]
    thin = [r for r in mid["keywords"] if 0 < r["share"] < THIN_SHARE]
    if waiting:
        flags.append(f"Čakajú na vyšší rozpočet (stredný scenár ich nedosiahne): {len(waiting)} slov, napr. "
                     + cell(", ".join(r["keyword"] for r in waiting[:6])) + ". Do štartu ich nedávaj.")
    if thin:
        flags.append(f"Financované pod {THIN_SHARE * 100:.0f} % stropu: " + cell(", ".join(r["keyword"] for r in thin[:6]))
                     + ". Z takého podielu sa kampaň nič nenaučí: vyradiť, alebo uprednostniť pred lacnejším menej dôležitým.")
    if be and cvr:
        over = [r for r in mid["keywords"] if r["cpc"] > be * cvr]
        if over:
            flags.append(f"Ponuka nad bodom zvratu (CPC nad {m(be * cvr, 2)}): " + cell(", ".join(r["keyword"] for r in over[:8]))
                         + ". Prerába, aj keď konvertuje.")
    if mid["clicks"] / DAYS < MIN_CLICKS_DAY:
        flags.append(f"Stredný scenár dá {sk_num(mid['clicks'] / DAYS, 1)} klikov denne, pod {MIN_CLICKS_DAY}: kampaň sa bude učiť pomaly.")
    gap = ceiling_gap(mid["full_clicks"], reach)
    if gap:
        flags.append(f"Strop klikov prognózy je {sk_num(gap, 1)}× toho, čo porovnateľné kampane podľa podielu zobrazení "
                     f"dosiahnu ({sk_num(mid['full_clicks'])} oproti ~{sk_num(reach)} mesačne): pri bežiacej kampani má "
                     f"prednosť skutočnosť, o strope trhu podľa prognózy nerozhoduj. Over, či slová prognózy zodpovedajú "
                     f"slovám kampane (frázová zhoda berie aj iné dopyty), a sezónu.")
    if args.budget and args.budget > mid["full_cost"]:
        flags.append(f"Strop trhu: celý strop klikov týchto slov stojí v strednom scenári {m(mid['full_cost'])} mesačne, "
                     f"menej než rozpočet {m(args.budget)}. Viac peňazí sa tu minúť nedá: rozšíriť lokalitu alebo služby.")
    print("\n".join(f"- {f}" for f in flags) if flags else "Bez príznaku.")

    s = seasonality(plan, months)
    if s:
        print(f"\n## 7. Sezóna\n\nNajsilnejší mesiac {s['peak']} ({s['peak_diff'] * 100:+.0f} % oproti priemeru), "
              f"najslabší {s['low']} ({s['low_diff'] * 100:+.0f} %). V slabom mesiaci sa stropy zmenšia a ten istý "
              f"rozpočet nemusí nájsť toľko klikov.".replace("(-", "(−"))
    return 0


if __name__ == "__main__":
    sys.exit(main())

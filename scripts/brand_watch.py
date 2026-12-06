#!/usr/bin/env python3
"""
Kontrola brandovej kampane: cena za klik, pozícia a podiel zobrazení (Google Ads)
================================================================================

ÚČEL
    Brandové kliky bývajú najlacnejšie v účte. Keď zdražejú alebo reklama klesne z vrchu stránky, zvyčajne sa niečo
    zmenilo v aukcii alebo v našej kampani a v súčte účtu to nevidno. Skript porovná posledné 4 celé týždne s 4
    predchádzajúcimi a povie, či sa treba pozrieť ďalej. Číta ho `weekly-check` (krok 1), výklad je v playbooku.

    Prahy zo skillu impression-share-analyst, režim brand defense; pracovné, nie od Googlu:
      - cena za klik +25 % a viac,
      - absolútna pozícia navrchu −10 percentuálnych bodov a viac,
      - podiel zobrazení pod 90 %.
    Strata podielu na rozpočte od 10 % sa hlási zvlášť: je to rozpočet, nie konkurent.

    Vedľa nálezu vypíše naše zmeny v brandových kampaniach z archívu zmien, lebo vysvetľujú pohyb častejšie než konkurent.
    Štatistiky aukcií API neposkytuje: skript konkurenta nepomenuje, len povie, kedy si vyžiadať export z rozhrania.

    Skript LEN ČÍTA a v účte nič nemení.

POUŽITIE
    python3 scripts/brand_watch.py --client notebookbazar
    python3 scripts/brand_watch.py --all

OBMEDZENIA
    - Brandová kampaň sa spoznáva z názvu („brand“, „značka“, nie „nonbrand“). Účet bez nej nemá čo porovnať.
    - Pod 30 klikmi v okne sa cena za klik a pozícia nehodnotia: pár klikov ich pohne náhodne.
    - Hodnoty podielu „<10 %“ a „>90 %“ zaokrúhľuje Google, malé pohyby na okraji nie sú presné.
    - Sezónu skript neočisťuje. Pred akciou brandové vyhľadávania a aukcie rastú aj bez zmeny u nás.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)
import os

import argparse
import sys
from collections import defaultdict
from datetime import date, timedelta

from budget_advisor import build_client, cell, sk_num                  # rovnaký priečinok
from change_impact import DISTURBANCES, read_archive                   # rovnaký priečinok
from landing_page_priority import is_brand_campaign                    # rovnaký priečinok
from search_structure import load_accounts                             # rovnaký priečinok

CPC_RISE = 0.25
ABS_TOP_DROP = 0.10
IS_MIN = 0.90
BUDGET_LOST_MAX = 0.10
MIN_CLICKS = 30
WINDOW_WEEKS = 4
BRAND_WORDS = ["znack"]     # okrem „brand“; vlastnú značku nepridávame, nesú ju v názve aj nebrandové kampane (Kurzonline)


# ---------- čisté výpočty ----------

def windows(today: date) -> tuple[date, date, date, date]:
    """Začiatok a koniec staršieho a novšieho okna: celé týždne pondelok až nedeľa, koniec poslednou celou nedeľou."""
    end = today - timedelta(days=today.weekday() + 1)
    recent_start = end - timedelta(days=7 * WINDOW_WEEKS - 1)
    earlier_end = recent_start - timedelta(days=1)
    return earlier_end - timedelta(days=7 * WINDOW_WEEKS - 1), earlier_end, recent_start, end


def summarize(rows: list[dict]) -> dict:
    """Súčet riadkov. Podiely sú vážené oprávnenými zobrazeniami (zobrazenia ÷ podiel), nie prostým priemerom."""
    cost = sum(r["cost"] for r in rows)
    clicks = sum(r["clicks"] for r in rows)
    eligible = lost = top = 0.0
    measured = [r for r in rows if r["is"] > 0]
    for r in measured:
        e = r["impressions"] / r["is"]
        eligible += e
        lost += r["budget_lost"] * e
        top += r["abs_top"] * e
    return {"cost": cost, "clicks": clicks, "cpc": cost / clicks if clicks else None,
            "is": sum(r["impressions"] for r in measured) / eligible if eligible else None,
            "budget_lost": lost / eligible if eligible else None,
            "abs_top": top / eligible if eligible else None}


def flags(earlier: dict, recent: dict) -> list[str]:
    """Prekročené prahy. Cena a pozícia len pri dosť klikoch v oboch oknách, podiel a rozpočet pri dosť klikoch v novom."""
    found = []
    if recent["clicks"] < MIN_CLICKS:
        return found
    if earlier["clicks"] >= MIN_CLICKS:
        if earlier["cpc"] and recent["cpc"] and round(recent["cpc"] / earlier["cpc"] - 1, 6) >= CPC_RISE:
            found.append("cpc")
        if earlier["abs_top"] is not None and recent["abs_top"] is not None \
                and round(earlier["abs_top"] - recent["abs_top"], 6) >= ABS_TOP_DROP:
            found.append("abs_top")
    if recent["is"] is not None and recent["is"] < IS_MIN:
        found.append("is")
    if recent["budget_lost"] is not None and recent["budget_lost"] >= BUDGET_LOST_MAX:
        found.append("budget")
    return found


def own_changes(archive: list[dict], ids: set[str], start: date, end: date) -> list[dict]:
    """Zásahy do brandových kampaní v oboch oknách. Premenovanie a UTM výkon nemenia, preto chýbajú."""
    return [r for r in archive
            if r["kampan_id"] in ids and r["paka"] in DISTURBANCES and start.isoformat() <= r["cas"][:10] <= end.isoformat()]


def next_step(found: list[str], changes: list[dict]) -> str:
    """Čo z nálezu plynie. Poradie: rozpočet, naše zmeny, až potom konkurent."""
    if not found:
        return "Bez nálezu."
    if "budget" in found:
        return "Najprv rozpočet: brand stráca zobrazenia na rozpočte, konkurent to nevysvetlí."
    if changes:
        return "Najprv naše zmeny vyššie. Ak pohyb nevysvetlia, vyžiadaj export Štatistík aukcií brandovej kampane za obe okná."
    return "V kampani sme nič nemenili: vyžiadaj export Štatistík aukcií brandovej kampane za obe okná."


# ---------- čítanie ----------

def fetch_rows(ga, customer_id: str, start: date, end: date, prefix: str | None) -> tuple[list[dict], str]:
    """Týždenné riadky brandových Search kampaní a mena účtu."""
    currency = next(iter(ga.search(customer_id=customer_id,
                                   query="SELECT customer.currency_code FROM customer"))).customer.currency_code
    rows = []
    for r in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.id, campaign.name, segments.week, metrics.impressions, metrics.clicks, metrics.cost_micros,
                   metrics.search_impression_share, metrics.search_budget_lost_impression_share,
                   metrics.search_absolute_top_impression_share
            FROM campaign
            WHERE segments.date BETWEEN '{start}' AND '{end}' AND campaign.advertising_channel_type = 'SEARCH'
              AND campaign.experiment_type = 'BASE' AND metrics.impressions > 0"""):
        name = r.campaign.name
        if (prefix and not name.startswith(prefix)) or not is_brand_campaign(name, BRAND_WORDS):
            continue
        rows.append({"id": str(r.campaign.id), "name": name, "week": r.segments.week,
                     "impressions": r.metrics.impressions, "clicks": r.metrics.clicks,
                     "cost": r.metrics.cost_micros / 1e6, "is": r.metrics.search_impression_share,
                     "budget_lost": r.metrics.search_budget_lost_impression_share,
                     "abs_top": r.metrics.search_absolute_top_impression_share})
    return rows, currency


# ---------- výpis ----------

def pct(x: float | None) -> str:
    return "—" if x is None else f"{x * 100:.0f} %"


def money(x: float | None, currency: str) -> str:
    return "—" if x is None else f"{sk_num(x, 2)} {currency}"


def report(account: dict, today: date, ga) -> list[str] | None:
    """Vypíše účet. Vráti prekročené prahy, None pri účte bez brandovej kampane."""
    earlier_start, earlier_end, recent_start, end = windows(today)
    rows, currency = fetch_rows(ga, account["customer_id"], earlier_start, end, account.get("campaign_prefix"))
    print(f"\n## {account['name']}\n")
    if not rows:
        print("Bez brandovej Search kampane so zobrazeniami v okne, nie je čo porovnať.")
        return None
    earlier = summarize([r for r in rows if r["week"] <= earlier_end.isoformat()])
    recent = summarize([r for r in rows if r["week"] >= recent_start.isoformat()])
    print("Kampane: " + ", ".join(sorted({cell(r["name"]) for r in rows})) + "\n")
    print(f"| | {earlier_start.strftime('%-d. %-m.')}–{earlier_end.strftime('%-d. %-m.')} "
          f"| {recent_start.strftime('%-d. %-m.')}–{end.strftime('%-d. %-m.')} |\n|---|---:|---:|")
    print(f"| Náklady | {money(earlier['cost'], currency)} | {money(recent['cost'], currency)} |")
    print(f"| Kliky | {earlier['clicks']} | {recent['clicks']} |")
    print(f"| Cena za klik | {money(earlier['cpc'], currency)} | {money(recent['cpc'], currency)} |")
    print(f"| Podiel zobrazení | {pct(earlier['is'])} | {pct(recent['is'])} |")
    print(f"| Absolútna pozícia navrchu | {pct(earlier['abs_top'])} | {pct(recent['abs_top'])} |")
    print(f"| Strata podielu na rozpočte | {pct(earlier['budget_lost'])} | {pct(recent['budget_lost'])} |")

    by_week = defaultdict(list)
    for r in rows:
        by_week[r["week"]].append(r)
    print("\n| Týždeň od | Kliky | Cena za klik | Podiel zobrazení | Absolútna pozícia navrchu |\n|---|---:|---:|---:|---:|")
    for week in sorted(by_week):
        s = summarize(by_week[week])
        print(f"| {week} | {s['clicks']} | {money(s['cpc'], currency)} | {pct(s['is'])} | {pct(s['abs_top'])} |")

    found = flags(earlier, recent)
    names = {"cpc": f"cena za klik +{CPC_RISE * 100:.0f} % a viac", "abs_top": f"pozícia navrchu −{ABS_TOP_DROP * 100:.0f} bodov a viac",
             "is": f"podiel zobrazení pod {IS_MIN * 100:.0f} %", "budget": f"strata na rozpočte od {BUDGET_LOST_MAX * 100:.0f} %"}
    changes = own_changes(read_archive(account["client"]), {r["id"] for r in rows}, earlier_start, end)
    print("\n**Nález:** " + (", ".join(names[f] for f in found) if found else "žiadny prah neprekročený")
          + ("" if recent["clicks"] >= MIN_CLICKS else f" (pod {MIN_CLICKS} klikmi sa nehodnotí)") + ".")
    if changes:
        print("\n**Naše zmeny v brandových kampaniach:** " + "; ".join(
            f"{r['cas'][:10]} {r['paka']} {r['pred'] or '—'} → {r['po'] or '—'}" for r in changes))
    print(f"\n{next_step(found, changes)}")
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description="Kontrola brandovej kampane (Google Ads)")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--client")
    target.add_argument("--all", action="store_true")
    args = parser.parse_args()

    accounts = load_accounts()
    if args.client:
        accounts = [a for a in accounts if a["client"] == args.client]
        if not accounts:
            print(f"Klient {args.client} nie je v operations/daily-check-config.json.")
            return 1
    today = date.today()
    earlier_start, earlier_end, recent_start, end = windows(today)
    print(f"# Kontrola brandu, {today.isoformat()}\n\nOkná: {earlier_start}–{earlier_end} oproti {recent_start}–{end}.")
    failed = 0
    for account in accounts:
        try:
            ga = build_client(account.get("login_customer_id", os.environ.get("GOOGLE_ADS_CUSTOMER_ID", ""))).get_service("GoogleAdsService")
            report(account, today, ga)
        except Exception as exc:      # pri --all nesmie jeden účet zastaviť ostatné
            failed += 1
            print(f"\n## {account['name']}\n\nNepodarilo sa skontrolovať: {str(exc)[:200]}")
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""
Kľúčové udalosti GA4, ktoré prestali chodiť pri bežnej návštevnosti
===================================================================

ÚČEL
    Keď je návštevnosť webu normálna a nákupov či odoslaných formulárov je presne nula, nie je to slabší dopyt, ale
    pokazené meranie alebo web (pokladňa, formulár). CONV_DROP dennej kontroly to uvidí až z týždenných súčtov
    a len pri kampaniach; táto kontrola pozerá na celý web hneď, ako je nula mimo náhody.

    Okno je najkratšie z 1, 2, 3, 5 a 7 dní, v ktorom sa podľa rovnakých dní štyroch predchádzajúcich týždňov čaká
    aspoň MIN_EXPECTED udalostí: pri takom očakávaní vyjde nula náhodou menej než raz za tisíc okien. Udalosť, ktorá
    toľko nemá ani za 7 dní, sa nehodnotí. Návštevnosť = zapojené relácie bez kanála Direct (boti chodia cez Direct).

    Nález hlási denná kontrola ako GA4_ZERO (VYSOKÉ, bez e-mailu) pri účtoch s `ga4_property`.

POUŽITIE
    python3 scripts/ga4_events.py --client <klient> [--date YYYY-MM-DD]
    python3 scripts/ga4_events.py --client <klient> --backtest 90      # na koľkých dňoch by nález vznikol

OBMEDZENIA
    - Len udalosti označené v GA4 ako kľúčové a nákup (`purchase`). Kliknutia (názov s „click“)
      sa nehodnotia. Udalosť, ktorá iba klesla, sem nepatrí (CONV_DROP).
    - GA4 posledný deň ešte spracúva. Keď je neúplný, chýbajú aj relácie a deň sa nehodnotí.
    - Zámerne vypnutý formulár alebo skončená súťaž vyzerajú rovnako ako porucha: nález je otázka, čo sa zmenilo.
"""
from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import json
import re
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "operations" / "daily-check-config.json"
WINDOWS = (1, 2, 3, 5, 7)
WEEKS = 4
MIN_EXPECTED = 7.0             # Poisson: P(0 | 7) = 0,09 %
TRAFFIC_MIN = 0.7              # návštevnosť okna oproti mediánu rovnakých okien, pod ktorou sa nula nehodnotí
PURCHASE = "purchase"
CLICK_RE = re.compile(r"click|klik", re.I)      # klik na tlačidlo zmizne pri každej úprave webu, porucha to nie je


def window_total(series: dict[date, float], end: date, days: int) -> float:
    return sum(series.get(end - timedelta(days=i), 0.0) for i in range(days))


def zero_events(events: dict[str, dict[date, float]], traffic: dict[date, float], day: date) -> list[dict]:
    """Udalosti s presnou nulou v okne končiacom dňom `day`, hoci návštevnosť drží.
    Vracia [{"event", "days", "expected", "traffic"}]; traffic = podiel oproti bežným týždňom."""
    out = []
    for name, series in events.items():
        for days in WINDOWS:
            if window_total(series, day, days) > 0:
                break                                    # v dlhšom okne už nula byť nemôže
            before = [window_total(series, day - timedelta(days=7 * w), days) for w in range(1, WEEKS + 1)]
            if median(before) < MIN_EXPECTED or min(before) <= 0:
                continue                                 # málo udalostí alebo aj predtým výpadky: skús dlhšie okno
            usual = median(window_total(traffic, day - timedelta(days=7 * w), days) for w in range(1, WEEKS + 1))
            share = window_total(traffic, day, days) / usual if usual else 0.0
            if share >= TRAFFIC_MIN:
                out.append({"event": name, "days": days, "expected": median(before), "traffic": share})
            break
    return sorted(out, key=lambda x: (x["event"] != PURCHASE, -x["expected"]))


def fetch(property_id: str, start: date, end: date) -> tuple[dict, dict]:
    """(udalosti[názov][deň] = počet, návštevnosť[deň] = zapojené relácie bez Direct)."""
    from landing_page_priority import ga4_report
    s, e = start.isoformat(), end.isoformat()
    to_day = lambda x: date(int(x[:4]), int(x[4:6]), int(x[6:]))                                   # noqa: E731
    events: dict[str, dict[date, float]] = defaultdict(lambda: defaultdict(float))
    key = {PURCHASE}
    raw = ga4_report(property_id, s, e, ["date", "eventName", "isKeyEvent"], ["eventCount"])
    key |= {name for _, name, flag, _ in raw if flag == "true" and not CLICK_RE.search(name)}
    for d, name, _, count in raw:
        if name in key:
            events[name][to_day(d)] += float(count)
    traffic: dict[date, float] = defaultdict(float)
    for d, channel, sessions in ga4_report(property_id, s, e, ["date", "sessionDefaultChannelGroup"], ["engagedSessions"]):
        if channel != "Direct":
            traffic[to_day(d)] += float(sessions)
    return events, traffic


def span_text(days: int) -> str:
    return "za posledný deň" if days == 1 else f"za posledné {days} dni" if days < 5 else f"za posledných {days} dní"


def text(found: list[dict]) -> str:
    """Text nálezu pre dennú kontrolu."""
    parts = [f"`{f['event']}` 0 {span_text(f['days'])} (bežne {f['expected']:.0f}, návštevnosť {f['traffic'] * 100:.0f} % bežnej)"
             for f in found]
    return ("GA4: " + "; ".join(parts) + ". Pri takejto návštevnosti nula nie je náhoda: otvor web a prejdi pokladňu alebo formulár, "
            "potom over udalosť v GTM (shift_suspects.py --gtm ukáže verzie kontajnera) a súhlas s cookies. Ak sa formulár alebo akcia "
            "skončili zámerne, zruš udalosti príznak kľúčovej.")


def main() -> int:
    ap = argparse.ArgumentParser(description="Kľúčové udalosti GA4 s nulou pri bežnej návštevnosti")
    ap.add_argument("--client", required=True)
    ap.add_argument("--date", type=date.fromisoformat, default=date.today() - timedelta(days=1))
    ap.add_argument("--backtest", type=int, default=0, help="prejsť toľko dní dozadu")
    args = ap.parse_args()
    accounts = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))["accounts"]
    account = next((a for a in accounts if a["client"] == args.client), None)
    if not account or not account.get("ga4_property"):
        print(f"Klient '{args.client}' nie je v konfigurácii alebo nemá `ga4_property`.")
        return 1
    days = [args.date - timedelta(days=i) for i in range(max(args.backtest, 1))]
    events, traffic = fetch(account["ga4_property"], days[-1] - timedelta(days=7 * WEEKS + max(WINDOWS)), args.date)
    hits = [(d, f) for d in reversed(days) if (f := zero_events(events, traffic, d))]
    for d, found in hits:
        print(f"{d.isoformat()}: {text(found) if not args.backtest else '; '.join(f'{f0['event']} {f0['days']} d, čakalo sa {f0['expected']:.0f}' for f0 in found)}")
    judged = [n for n, s in events.items() if median(window_total(s, args.date - timedelta(days=7 * w), 7) for w in range(1, 5)) >= MIN_EXPECTED]
    print(f"{args.client}: {len(hits)} z {len(days)} dní s nálezom. Hodnotené udalosti (aspoň {MIN_EXPECTED:.0f} za týždeň): "
          + (", ".join(sorted(judged)) or "žiadna") + ".")
    return 0


if __name__ == "__main__":
    sys.exit(main())

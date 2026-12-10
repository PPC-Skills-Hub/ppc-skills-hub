#!/usr/bin/env python3
"""
Čísla účtov: útrata, konverzie a hodnota za posledné týždne (Google Ads)
========================================================================

ÚČEL
    Rýchly obraz všetkých sledovaných účtov naraz: posledných 7 a 30 dní oproti rovnako dlhému obdobiu pred nimi.
    E-shop (metric = value) dostane ROAS, lead gen (metric = conv) cenu za konverziu. Jeden dotaz na účet,
    denné riadky za celé účty (všetky kampane spolu).

    Skript LEN ČÍTA a odporúčania nerobí. Prečo sa číslo pohlo, povie `performance_drivers.py`.

POUŽITIE
    python3 scripts/account_kpi.py                      # všetky sledované účty
    python3 scripts/account_kpi.py --client svetloshop
    python3 scripts/account_kpi.py --tsv                # strojový výstup: denné riadky (klient, deň, mena, náklady,
                                                        # konverzie, hodnota, kliky, zobrazenia), tabulátory
    --days N    koľko dní dozadu načítať (default 60, aby 30 dní malo s čím porovnať)

OBMEDZENIA
    - Okná končia včerajškom. Konverzie posledných dní ešte dobiehajú, preto novšie okno pri konverziách, ROAS
      a cene za konverziu vyzerá horšie, než nakoniec bude; pri porovnaní 7 dní je to citeľné.
    - Pomery sa rátajú zo súčtov okna. Útrata bez konverzie je „bez konverzie“, nie cena 0.
    - Konverzie sú stĺpec Konverzie účtu (všetky akcie, ktoré sa doň počítajú), bez odpočtu mäkkých akcií.
    - Účet bez poľa `metric` v konfigurácii (kampane na dosah) dostane len útratu a kliky.
"""
from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import sys
from datetime import date, timedelta

FIELDS = ("cost", "conv", "value", "clicks", "impr")


def window(days: list[dict], end: date, length: int) -> dict:
    """Súčty za `length` dní končiacich dňom `end` (vrátane). `days` = [{"date": date, "cost": …, …}]."""
    start = end - timedelta(days=length - 1)
    total = {k: 0.0 for k in FIELDS}
    for row in days:
        if start <= row["date"] <= end:
            for k in FIELDS:
                total[k] += row[k]
    return total


def ratios(total: dict) -> dict:
    """ROAS a cena za konverziu zo súčtov okna; None tam, kde sa pomer nedá určiť."""
    return {"roas": total["value"] / total["cost"] if total["cost"] > 0 and total["value"] > 0 else None,
            "cpa": total["cost"] / total["conv"] if total["conv"] > 0 else None}


def change(now: float | None, before: float | None) -> float | None:
    """Zmena v percentách; None, keď chýba jedna zo strán alebo je základ nula."""
    if now is None or before is None or before == 0:
        return None
    return (now - before) / before * 100


def summarize(days: list[dict], end: date, length: int) -> dict:
    """Okno, predchádzajúce okno a zmeny hlavných čísel."""
    now, before = window(days, end, length), window(days, end - timedelta(days=length), length)
    r_now, r_before = ratios(now), ratios(before)
    return {"now": {**now, **r_now}, "before": {**before, **r_before},
            "change": {"cost": change(now["cost"], before["cost"]), "conv": change(now["conv"], before["conv"]),
                       "value": change(now["value"], before["value"]),
                       "roas": change(r_now["roas"], r_before["roas"]), "cpa": change(r_now["cpa"], r_before["cpa"])}}


def fetch(account: dict, start: date, end: date) -> tuple[str, list[dict]]:
    from daily_check import build_client

    service = build_client(str(account.get("login_customer_id") or "")).get_service("GoogleAdsService")
    query = f"""
        SELECT segments.date, customer.currency_code, metrics.cost_micros, metrics.conversions,
               metrics.conversions_value, metrics.clicks, metrics.impressions
        FROM customer
        WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
    """
    currency, rows = "", []
    for r in service.search(customer_id=str(account["customer_id"]), query=query):
        currency = r.customer.currency_code
        rows.append({"date": date.fromisoformat(r.segments.date), "cost": r.metrics.cost_micros / 1e6,
                     "conv": r.metrics.conversions, "value": r.metrics.conversions_value,
                     "clicks": float(r.metrics.clicks), "impr": float(r.metrics.impressions)})
    return currency, sorted(rows, key=lambda x: x["date"])


def num(value: float | None, digits: int = 0) -> str:
    if value is None:
        return "–"
    return f"{value:,.{digits}f}".replace(",", " ").replace(".", ",")


def pct(value: float | None) -> str:
    return "–" if value is None else f"{value:+.0f} %"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Čísla účtov za posledné týždne (len číta)")
    parser.add_argument("--client", help="len tento klient z operations/daily-check-config.json")
    parser.add_argument("--days", type=int, default=60)
    parser.add_argument("--tsv", action="store_true", help="strojový výstup: denné riadky oddelené tabulátormi")
    args = parser.parse_args(argv)
    from daily_check import load_config

    accounts = [a for a in load_config().get("accounts", []) if not args.client or a.get("client") == args.client]
    if not accounts:
        print("Žiadny sledovaný účet" + (f" s kľúčom {args.client}." if args.client else "."), file=sys.stderr)
        return 1
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=max(args.days, 14) - 1)
    failed = 0
    if not args.tsv:
        print(f"# Čísla účtov do {end.isoformat()}\n")
        print("Okno 7 a 30 dní oproti rovnako dlhému obdobiu pred ním. Konverzie posledných dní ešte dobiehajú.\n")
        print("| Účet | Mena | Útrata 7 d | zmena | Konverzie 7 d | zmena | Útrata 30 d | Konverzie 30 d | ROAS / cena za konv. 30 d | zmena |")
        print("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for account in accounts:
        key = account.get("client") or str(account.get("customer_id"))
        try:
            currency, days = fetch(account, start, end)
        except Exception as error:  # noqa: BLE001  (jeden nedostupný účet nesmie zhodiť ostatné)
            failed += 1
            print(f"{key}: účet sa nepodarilo prečítať: {str(error).splitlines()[0][:160]}", file=sys.stderr)
            continue
        if args.tsv:
            for d in days:
                print("\t".join([key, d["date"].isoformat(), currency, f"{d['cost']:.2f}", f"{d['conv']:.2f}",
                                 f"{d['value']:.2f}", f"{d['clicks']:.0f}", f"{d['impr']:.0f}"]))
            continue
        w7, w30 = summarize(days, end, 7), summarize(days, end, 30)
        metric = account.get("metric")
        if metric == "value":
            main_now = "bez hodnoty" if w30["now"]["roas"] is None else f"ROAS {num(w30['now']['roas'] * 100)} %"
            main_change = pct(w30["change"]["roas"])
        elif metric == "conv":
            main_now = "bez konverzie" if w30["now"]["cpa"] is None else f"{num(w30['now']['cpa'], 2)}"
            main_change = pct(w30["change"]["cpa"])
        else:
            main_now, main_change = "–", "–"
        print(f"| {account.get('name') or key} | {currency} | {num(w7['now']['cost'])} | {pct(w7['change']['cost'])} | "
              f"{num(w7['now']['conv'], 1)} | {pct(w7['change']['conv'])} | {num(w30['now']['cost'])} | "
              f"{num(w30['now']['conv'], 1)} | {main_now} | {main_change} |")
    return 1 if failed == len(accounts) else 0


if __name__ == "__main__":
    sys.exit(main())

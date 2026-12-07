#!/usr/bin/env python3
"""
Neplatné kliky: koľko ich Google odfiltroval, v ktorých kampaniach a v ktoré dni (Google Ads)
================================================================================

ÚČEL
    Prvý krok pri otázke „nekliká nám niekto na reklamy?“. Google neplatné kliky (opakované, automatické, omylom)
    filtruje sám a NEÚČTUJE ich; skript povie, koľko ich bolo, nie koľko sme stratili.

      1. ÚČET — neplatné kliky a ich miera za okno (neplatné ÷ (platené + neplatné)).
      2. KAMPANE — miera každej kampane oproti účtu, všetky typy kampaní vrátane vyhľadávania. Kampaň je „na pohľad“,
         keď má aspoň CAMPAIGN_MIN_INVALID neplatných klikov a mieru aspoň CAMPAIGN_RATIO× vyššiu než zvyšok účtu.
      3. DNI SO SKOKOM — deň s aspoň SPIKE_MIN_INVALID neplatnými klikmi a mierou aspoň SPIKE_RATIO× nad mierou kampane
         za celé okno. Zhluk takých dní je podnet pozrieť sa na platené kliky tých istých dní.

    Či sú podozrivé aj PLATENÉ kliky, skript nehodnotí: to je postup na požiadanie v playbooku
    (`operations/playbooks/ppc-audit-skill.md`, krok 8.15 „Podozrenie na podvodné kliky“), ktorý popri miere konverzie
    vyžaduje aj zapojenie v GA4.

    Skript LEN ČÍTA a v účte nič nemení.

POUŽITIE
    python3 scripts/invalid_clicks.py --client svetloshop_cz
    python3 scripts/invalid_clicks.py --client svetloshop_cz --days 60
    python3 scripts/invalid_clicks.py --customer-id 1234567890 --login-customer-id 1234567890
    python3 scripts/invalid_clicks.py --all

OBMEDZENIA
    - Neplatný klik nie je strata: Google ho nezaúčtoval. Vysoká miera hovorí, že filter pracuje, nie že uniká rozpočet.
    - Prahy sú pracovné, nie od Googlu. Na obsahovej sieti, v Demand Gen a vo videu býva miera vyššia než vo vyhľadávaní;
      kampaň porovnávaj najprv s kampaňami toho istého typu (stĺpec Typ).
    - Google neplatné kliky dopočítava spätne (aj dobropisom), posledné dni sa môžu zmeniť.
    - Kto klikal, API nepovie: IP adresy má len server klienta, nie Google Ads.
    - Kampane experimentov sa nečítajú (campaign.experiment_type = BASE).
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import os
import sys
from collections import defaultdict
from datetime import date, timedelta

from budget_advisor import build_client, cell, sk_num                  # rovnaký priečinok
from search_structure import load_accounts                             # rovnaký priečinok

CAMPAIGN_MIN_INVALID = 30      # menej neplatných klikov v okne = miera kampane je šum
CAMPAIGN_RATIO = 2.0           # miera kampane oproti zvyšku účtu
SPIKE_MIN_INVALID = 10         # deň so skokom: aspoň toľko neplatných klikov
SPIKE_RATIO = 2.0              # a miera dňa aspoň toľkokrát nad mierou kampane za okno
SPIKE_TOP = 15                 # najviac dní vo výpise
CHANNELS = {"SEARCH": "Vyhľadávanie", "SHOPPING": "Shopping", "PERFORMANCE_MAX": "PMax", "DISPLAY": "Display",
            "VIDEO": "Video", "DEMAND_GEN": "Demand Gen", "MULTI_CHANNEL": "App"}


# ---------- čisté výpočty ----------

def invalid_rate(clicks: float, invalid: float) -> float | None:
    """Miera neplatných klikov: neplatné ÷ (platené + neplatné). None bez klikov."""
    total = clicks + invalid
    return invalid / total if total else None


def campaign_table(days: list[dict]) -> tuple[dict, list[dict]]:
    """Súčet účtu a riadky kampaní z denných riadkov. Kampaň sa porovnáva so ZVYŠKOM účtu (bez seba), aby veľká
    kampaň nemerala samu seba. `flag` = aspoň CAMPAIGN_MIN_INVALID neplatných a miera aspoň CAMPAIGN_RATIO× zvyšku."""
    by: dict[str, dict] = {}
    for d in days:
        c = by.setdefault(d["id"], {"id": d["id"], "name": d["name"], "channel": d["channel"],
                                    "clicks": 0.0, "invalid": 0.0, "cost": 0.0})
        c["clicks"] += d["clicks"]
        c["invalid"] += d["invalid"]
        c["cost"] += d["cost"]
    account = {"clicks": sum(c["clicks"] for c in by.values()), "invalid": sum(c["invalid"] for c in by.values()),
               "cost": sum(c["cost"] for c in by.values())}
    account["rate"] = invalid_rate(account["clicks"], account["invalid"])
    rows = []
    for c in by.values():
        c["rate"] = invalid_rate(c["clicks"], c["invalid"])
        rest = invalid_rate(account["clicks"] - c["clicks"], account["invalid"] - c["invalid"])
        c["rest_rate"] = rest
        c["ratio"] = c["rate"] / rest if c["rate"] is not None and rest else None
        c["flag"] = bool(c["invalid"] >= CAMPAIGN_MIN_INVALID and c["ratio"] is not None and c["ratio"] >= CAMPAIGN_RATIO)
        rows.append(c)
    rows.sort(key=lambda c: (-c["invalid"], c["name"]))
    return account, rows


def spike_days(days: list[dict], campaigns: list[dict]) -> list[dict]:
    """Dni so skokom: aspoň SPIKE_MIN_INVALID neplatných a miera dňa aspoň SPIKE_RATIO× miery kampane za okno.
    Kampaň bez neplatných klikov v okne skok mať nemôže. Radené od najväčšieho počtu neplatných."""
    rate_of = {c["id"]: c["rate"] for c in campaigns}
    out = []
    for d in days:
        base = rate_of.get(d["id"])
        rate = invalid_rate(d["clicks"], d["invalid"])
        if d["invalid"] < SPIKE_MIN_INVALID or not base or rate is None:
            continue
        if round(rate / base, 6) >= SPIKE_RATIO:
            out.append({**d, "rate": rate, "base": base, "ratio": rate / base})
    out.sort(key=lambda d: (-d["invalid"], d["date"], d["name"]))
    return out


# ---------- čítanie ----------

def fetch_days(ga, customer_id: str, start: date, end: date, prefix: str | None) -> list[dict]:
    """Denné riadky kampaní so zobrazeniami: platené a neplatné kliky, náklady."""
    rows = []
    for r in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.id, campaign.name, campaign.advertising_channel_type, segments.date,
                   metrics.clicks, metrics.invalid_clicks, metrics.cost_micros
            FROM campaign
            WHERE segments.date BETWEEN '{start}' AND '{end}' AND campaign.experiment_type = 'BASE'
              AND metrics.impressions > 0"""):
        if prefix and not r.campaign.name.startswith(prefix):
            continue
        rows.append({"id": str(r.campaign.id), "name": r.campaign.name,
                     "channel": r.campaign.advertising_channel_type.name, "date": r.segments.date,
                     "clicks": float(r.metrics.clicks), "invalid": float(r.metrics.invalid_clicks),
                     "cost": r.metrics.cost_micros / 1e6})
    return rows


# ---------- výpis ----------

def pct(x: float | None) -> str:
    return "—" if x is None else f"{x * 100:.1f} %".replace(".", ",")


def report(account: dict, start: date, end: date, ga) -> int:
    """Vypíše účet. Vráti počet kampaní „na pohľad“."""
    days = fetch_days(ga, account["customer_id"], start, end, account.get("campaign_prefix"))
    print(f"\n## {account.get('name') or account['customer_id']}\n")
    if not days:
        print("Žiadna kampaň so zobrazeniami v okne.")
        return 0
    total, campaigns = campaign_table(days)
    print(f"Účet: {sk_num(total['invalid'])} neplatných klikov z {sk_num(total['clicks'] + total['invalid'])} "
          f"({pct(total['rate'])}). Google ich neúčtoval.\n")
    if not total["invalid"]:
        print("Google v okne neodfiltroval žiadny klik.")
        return 0
    print("| Kampaň | Typ | Platené kliky | Neplatné | Miera | Zvyšok účtu | Násobok | Stav |")
    print("|---|---|---:|---:|---:|---:|---:|---|")
    for c in campaigns:
        if not c["invalid"]:
            continue
        ratio = "—" if c["ratio"] is None else f"{c['ratio']:.1f}×".replace(".", ",")
        print(f"| {cell(c['name'])} | {CHANNELS.get(c['channel'], c['channel'])} | {sk_num(c['clicks'])} "
              f"| {sk_num(c['invalid'])} | {pct(c['rate'])} | {pct(c['rest_rate'])} | {ratio} "
              f"| {'⚠️ na pohľad' if c['flag'] else '—'} |")
    flagged = [c for c in campaigns if c["flag"]]
    print(f"\n⚠️ = aspoň {CAMPAIGN_MIN_INVALID} neplatných klikov a miera aspoň {CAMPAIGN_RATIO:.0f}× nad zvyškom účtu "
          f"(pracovné prahy). Obsahová sieť, Demand Gen a video mávajú mieru vyššiu než vyhľadávanie: porovnávaj "
          f"najprv kampane toho istého typu.")

    spikes = spike_days(days, campaigns)
    print("\n### Dni so skokom\n")
    if spikes:
        print("| Deň | Kampaň | Platené kliky | Neplatné | Miera dňa | Miera kampane | Násobok |")
        print("|---|---|---:|---:|---:|---:|---:|")
        for d in spikes[:SPIKE_TOP]:
            print(f"| {d['date']} | {cell(d['name'])} | {sk_num(d['clicks'])} | {sk_num(d['invalid'])} "
                  f"| {pct(d['rate'])} | {pct(d['base'])} | " + f"{d['ratio']:.1f}×".replace(".", ",") + " |")
        if len(spikes) > SPIKE_TOP:
            print(f"\n… a ďalších {len(spikes) - SPIKE_TOP} dní.")
        print(f"\nDeň so skokom = aspoň {SPIKE_MIN_INVALID} neplatných klikov a miera aspoň {SPIKE_RATIO:.0f}× nad mierou "
              f"kampane za okno. Aj tieto kliky Google neúčtoval; deň je podnet pozrieť sa na platené kliky tej istej "
              f"kampane a dňa (playbook auditu, krok 8.15).")
    else:
        print("Žiadny deň nad prahom.")
    if flagged:
        print("\n**Ďalší krok:** pri kampaniach ⚠️ postup „Podozrenie na podvodné kliky“ "
              "(`operations/playbooks/ppc-audit-skill.md`, krok 8.15): platené kliky po rezoch s mierou konverzie "
              "a zapojením v GA4.")
    return len(flagged)


def main() -> int:
    parser = argparse.ArgumentParser(description="Neplatné kliky po kampaniach a dňoch (Google Ads)")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--client")
    target.add_argument("--customer-id")
    target.add_argument("--all", action="store_true")
    parser.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    parser.add_argument("--days", type=int, default=30)
    args = parser.parse_args()

    if args.customer_id:
        accounts = [{"customer_id": args.customer_id.replace("-", ""), "login_customer_id": args.login_customer_id}]
    else:
        accounts = load_accounts()
        if args.client:
            accounts = [a for a in accounts if a["client"] == args.client]
            if not accounts:
                print(f"Klient {args.client} nie je v operations/daily-check-config.json.")
                return 1
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=args.days - 1)
    print(f"# Neplatné kliky, {date.today().isoformat()}\n\nOkno {start} až {end}. Neplatné kliky Google filtruje a neúčtuje; "
          f"výpis hovorí, koľko ich bolo, nie koľko stáli. Skript v účte nič nemení.")
    failed = 0
    for account in accounts:
        try:
            ga = build_client(account.get("login_customer_id") or os.environ["GOOGLE_ADS_CUSTOMER_ID"]
                              ).get_service("GoogleAdsService")
            report(account, start, end, ga)
        except Exception as exc:      # pri --all nesmie jeden účet zastaviť ostatné
            failed += 1
            print(f"\n## {account.get('name') or account['customer_id']}\n\nNepodarilo sa skontrolovať: {str(exc)[:200]}")
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

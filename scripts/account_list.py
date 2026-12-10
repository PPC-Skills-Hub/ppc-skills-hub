#!/usr/bin/env python3
"""
Zoznam účtov Google Ads, na ktoré prihlásenie dosiahne (Google Ads)
===================================================================

ÚČEL
    Pri zakladaní nového klienta treba ID účtu, menu a manažérsky účet (MCC), cez ktorý sa naň pristupuje.
    Skript vypíše všetky zapnuté účty pod manažérskymi účtami, ktoré prihlásenie vidí, a pri každom povie,
    cez ktorý MCC ide (hodnota pre `login_customer_id`). Účet viditeľný cez viac MCC sa uvedie raz, prednosť
    má MCC z premennej GOOGLE_ADS_CUSTOMER_ID.

    Skript LEN ČÍTA a v účtoch nič nemení.

POUŽITIE
    python3 scripts/account_list.py                    # tabuľka všetkých účtov
    python3 scripts/account_list.py --search svetloshop     # len účty s textom v názve alebo ID
    python3 scripts/account_list.py --tsv              # strojový výstup: id, názov, mena, mcc, názov mcc (tabulátory)

OBMEDZENIA
    - Manažérske účty sa nevypisujú, len účty, v ktorých bežia kampane.
    - Účet, ktorý prihlásenie vidí priamo (bez MCC), má v stĺpci MCC vlastné ID.
    - MCC, ktorý sa nepodarí prečítať, sa preskočí a skript to napíše na chybový výstup.
"""
from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import os
import sys

QUERY = """
    SELECT customer_client.id, customer_client.descriptive_name, customer_client.currency_code,
           customer_client.manager, customer_client.status
    FROM customer_client
    WHERE customer_client.status = 'ENABLED'
"""


def merge(groups: list[tuple[str, str, list[dict]]], preferred: str) -> list[dict]:
    """Zlúči účty z viacerých MCC: každý účet raz, prednosť má MCC `preferred`, potom poradie skupín.

    `groups` = [(id MCC, názov MCC, [{"id", "name", "currency", "manager"}])]. Manažérske účty sa vynechajú.
    """
    ordered = sorted(groups, key=lambda g: g[0] != preferred)
    seen: dict[str, dict] = {}
    for mcc, mcc_name, rows in ordered:
        for row in rows:
            if row.get("manager") or row["id"] in seen:
                continue
            seen[row["id"]] = {"id": row["id"], "name": row.get("name") or "", "currency": row.get("currency") or "",
                               "mcc": mcc, "mcc_name": mcc_name}
    return sorted(seen.values(), key=lambda a: (a["mcc"] != preferred, a["mcc_name"].lower(), a["name"].lower()))


def matches(account: dict, text: str) -> bool:
    needle = text.strip().lower().replace("-", "")
    return not needle or needle in account["name"].lower().replace("-", "") or needle in account["id"]


def tsv_line(account: dict) -> str:
    clean = lambda value: str(value).replace("\t", " ").replace("\n", " ")  # noqa: E731
    return "\t".join(clean(account[key]) for key in ("id", "name", "currency", "mcc", "mcc_name"))


def fetch_groups() -> list[tuple[str, str, list[dict]]]:
    from daily_check import build_client

    own = os.environ.get("GOOGLE_ADS_CUSTOMER_ID", "")
    client = build_client(own)
    resource_names = client.get_service("CustomerService").list_accessible_customers().resource_names
    roots = [name.split("/")[-1] for name in resource_names]
    groups = []
    for root in sorted(roots, key=lambda r: r != own):
        try:
            service = build_client(root).get_service("GoogleAdsService")
            rows, root_name = [], root
            for r in service.search(customer_id=root, query=QUERY):
                c = r.customer_client
                if str(c.id) == root:
                    root_name = c.descriptive_name or root
                rows.append({"id": str(c.id), "name": c.descriptive_name, "currency": c.currency_code,
                             "manager": bool(c.manager)})
            groups.append((root, root_name, rows))
        except Exception as error:  # noqa: BLE001  (nedostupný MCC nesmie zhodiť celý zoznam)
            print(f"Účet {root} sa nepodarilo prečítať: {str(error).splitlines()[0][:160]}", file=sys.stderr)
    return groups


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Zoznam účtov Google Ads, na ktoré prihlásenie dosiahne (len číta)")
    parser.add_argument("--search", default="", help="text v názve alebo v ID účtu")
    parser.add_argument("--tsv", action="store_true", help="strojový výstup oddelený tabulátormi")
    args = parser.parse_args(argv)
    missing = [k for k in ("GOOGLE_ADS_CLIENT_ID", "GOOGLE_ADS_CLIENT_SECRET", "GOOGLE_ADS_REFRESH_TOKEN",
                           "GOOGLE_ADS_CUSTOMER_ID") if not os.environ.get(k)]
    if missing:
        print(f"Chýbajú premenné prostredia: {', '.join(missing)}.", file=sys.stderr)
        return 2
    accounts = [a for a in merge(fetch_groups(), os.environ["GOOGLE_ADS_CUSTOMER_ID"]) if matches(a, args.search)]
    if args.tsv:
        for account in accounts:
            print(tsv_line(account))
        return 0
    print(f"Účty Google Ads: {len(accounts)}\n")
    print(f"  {'ID':<12}{'Mena':<6}{'Účet':<44}{'MCC (login_customer_id)'}")
    for a in accounts:
        print(f"  {a['id']:<12}{a['currency']:<6}{a['name'][:42]:<44}{a['mcc']}  {a['mcc_name'][:40]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

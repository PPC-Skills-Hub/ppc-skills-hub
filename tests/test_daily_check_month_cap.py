"""Regresné testy k mesačnému stropu rozpočtu (MONTH_CAP) v scripts/daily_check.py.

Prípad, ktorý ho vyvolal (30. 10. 2026): Svetloshop HU 29. 10. hlásila VYSOKÝ SPEND_DROP −55 %, hoci Google len brzdil
kampaň Reflektory na mesačnom strope (30 000 HUF/deň, od 1. 882 072 zo stropu 912 000). Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import daily_check as dc  # noqa: E402

TARGET = date(2026, 10, 29)


def campaign(daily_cost: float, yday: float, start: date = date(2026, 9, 24)) -> dict:
    """Kampaň s rovnakou útratou každý deň od `start` a útratou `yday` v deň TARGET."""
    cost = {}
    d = start
    while d < TARGET:
        cost[d] = daily_cost
        d += timedelta(days=1)
    cost[TARGET] = yday
    return {"cost": cost, "clicks": {}, "conversions": {}, "impressions": {}}


def meta(budget: float, budget_id: int, shared: bool = False) -> dict:
    return {"name": f"kampan_{budget_id}", "status": "ENABLED", "channel": "SHOPPING", "budget": budget,
            "budget_id": budget_id, "shared": shared}


class MonthCapPools(unittest.TestCase):
    def test_reflektory_binding(self):
        # 28 dní po 31 500 = 882 000 pred 29. 10., zvyšok 30 000 na 3 dni po 30 000 → strop brzdí
        per = {1: campaign(31500.0, 13000.0)}
        pools = dc.month_cap_pools(per, {1: meta(30000.0, 10)}, TARGET)
        self.assertEqual(len(pools), 1)
        self.assertAlmostEqual(pools[0]["cap"], 912000.0)
        self.assertAlmostEqual(pools[0]["drop"], 31500.0 - 13000.0)

    def test_campaign_below_budget_not_binding(self):
        per = {1: campaign(4300.0, 3900.0)}
        self.assertEqual(dc.month_cap_pools(per, {1: meta(7000.0, 11)}, TARGET), [])

    def test_start_of_31_day_month_not_binding(self):
        # 1. deň mesiaca s 31 dňami: strop 30,4 × rozpočet je menej než 31 plných dní, no brzdiť ešte nesmie
        per = {1: campaign(30000.0, 30000.0, start=date(2026, 9, 1))}
        self.assertEqual(dc.month_cap_pools(per, {1: meta(30000.0, 12)}, date(2026, 10, 1)), [])

    def test_shared_budget_summed(self):
        per = {1: campaign(16000.0, 7000.0), 2: campaign(15500.0, 6000.0)}
        pools = dc.month_cap_pools(per, {1: meta(30000.0, 13, True), 2: meta(30000.0, 13, True)}, TARGET)
        self.assertEqual(len(pools), 1)
        self.assertEqual(sorted(pools[0]["cids"]), [1, 2])


if __name__ == "__main__":
    unittest.main()

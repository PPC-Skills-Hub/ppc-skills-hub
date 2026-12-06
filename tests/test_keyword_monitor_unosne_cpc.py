"""Únosné CPC v režime gap skriptu keyword_monitor.py (1. 12. 2026).

Modelové prípady: výpočet pre e-shop aj lead gen, zaradenie slova podľa celého 90 % intervalu (únosné,
na hrane, pridrahé, neisté), „málo dát“ pod 30 konverziami a bez cieľa nič. Bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import keyword_monitor as km  # noqa: E402

ROAS_360 = {"kind": "roas", "value": 3.6, "label": "ROAS 360 %"}
CPA_40 = {"kind": "cpa", "value": 40.0, "label": "cena za konverziu 40"}


def stats(clicks, conv, value, cost, soft=0.0) -> dict:
    return {"clicks": clicks, "cost": cost, "conv": conv, "value": value, "soft": soft,
            "campaigns": set(), "brand": set()}


class AffordableCpc(unittest.TestCase):
    def test_more_conversions_than_clicks_does_not_crash(self):
        # Kontrola 2. 12. 2026: konverzie počítané „každá“ dajú viac konverzií než klikov.
        r = km.affordable_cpc(100, 120, 6000.0, CPA_40)
        self.assertAlmostEqual(r["cpc"], 48.0)
        self.assertTrue(r["low"] < r["cpc"] < r["high"])

    def test_eshop_value_per_click_over_roas(self):
        # Svetloshop SK, overenie 1. 12. 2026: 6 872 klikov, 241 konv., hodnota 30 571 € → 1,24 € (1,11–1,37)
        r = km.affordable_cpc(6872, 240.94, 30571.43, ROAS_360)
        self.assertAlmostEqual(r["cpc"], 30571.43 / 6872 / 3.6, places=6)
        self.assertAlmostEqual(r["cpc"], 1.24, places=2)
        self.assertAlmostEqual(r["low"], 1.11, places=2)
        self.assertAlmostEqual(r["high"], 1.37, places=2)
        self.assertTrue(r["enough"])

    def test_lead_gen_cpa_times_rate(self):
        r = km.affordable_cpc(1000, 50, 0.0, CPA_40)
        self.assertAlmostEqual(r["cpc"], 2.0, places=6)          # 40 × 5 %
        self.assertLess(r["low"], 2.0)
        self.assertGreater(r["high"], 2.0)

    def test_no_conversions(self):
        self.assertIsNone(km.affordable_cpc(500, 0, 0.0, CPA_40))
        self.assertIsNone(km.affordable_cpc(0, 0, 0.0, ROAS_360))


class Affordability(unittest.TestCase):
    LIMIT = {"cpc": 1.24, "low": 1.11, "high": 1.37}

    def test_affordable_when_high_bid_below_interval(self):
        self.assertEqual(km.affordability("0.40", "1.05", self.LIMIT), "únosné")

    def test_edge_when_interval_between_bids(self):
        self.assertEqual(km.affordability("0.50", "2.10", self.LIMIT), "na hrane")

    def test_too_expensive_when_low_bid_above_interval(self):
        self.assertEqual(km.affordability("1.50", "3.00", self.LIMIT), "pridrahé")

    def test_uncertain_when_interval_crosses_a_bid(self):
        self.assertEqual(km.affordability("0.50", "1.20", self.LIMIT), "neisté")   # vysoká v intervale
        self.assertEqual(km.affordability("1.30", "2.50", self.LIMIT), "neisté")   # nízka v intervale

    def test_no_price(self):
        self.assertEqual(km.affordability("", "", self.LIMIT), "—")


class AffordableBlock(unittest.TestCase):
    def test_few_conversions_no_column(self):
        # Klimaservis, overenie 1. 12. 2026: 1 684 klikov, 3 konverzie → interval pokrýva celé pásmo, len „málo dát“
        lines, limit, themes = km.affordable_block(stats(1684, 3, 80.0, 2001.45), CPA_40, {}, 90, "EUR", None)
        self.assertIsNone(limit)
        self.assertEqual(themes, {})
        self.assertEqual(len(lines), 1)
        self.assertIn("málo dát", lines[0])

    def test_enough_conversions_and_theme_rate(self):
        themes = {"Reflektory": {"clicks": 1800, "conv": 90.0, "value": 9000.0},
                  "Okná": {"clicks": 300, "conv": 5.0, "value": 900.0},
                  km.BRAND_THEME: {"clicks": 900, "conv": 100.0, "value": 9000.0}}
        lines, limit, own = km.affordable_block(stats(6872, 240.94, 30571.43, 9751.57), ROAS_360, themes,
                                                90, "EUR", 1.23)
        self.assertAlmostEqual(limit["cpc"], 1.2357, places=3)
        self.assertEqual(set(own), {"Reflektory"})                 # Okná pod 30 konv., značka nikdy
        self.assertAlmostEqual(own["Reflektory"]["cpc"], 9000 / 1800 / 3.6, places=6)
        self.assertIn("s DPH", lines[0])

    def test_soft_conversions_keep_account_rate(self):
        themes = {"Reflektory": {"clicks": 1800, "conv": 90.0, "value": 9000.0}}
        lines, limit, own = km.affordable_block(stats(6872, 240.94, 30571.43, 9751.57, soft=12), ROAS_360,
                                                themes, 90, "EUR", 1.23)
        self.assertIsNotNone(limit)
        self.assertEqual(own, {})
        self.assertTrue(any("mäkké" in line for line in lines))


class AffordableTarget(unittest.TestCase):
    def test_without_goal_nothing(self):
        target, note = km.affordable_target(True, None, None)
        self.assertIsNone(target)
        self.assertIn("vyžaduje cieľ", note)

    def test_goal_matches_metric(self):
        target, _ = km.affordable_target(True, 360, None)
        self.assertEqual((target["kind"], target["value"]), ("roas", 3.6))
        target, _ = km.affordable_target(False, None, 150)
        self.assertEqual((target["kind"], target["value"]), ("cpa", 150))

    def test_wrong_goal_for_metric_not_used(self):
        self.assertIsNone(km.affordable_target(False, 360, None)[0])     # lead gen s ROAS
        self.assertIsNone(km.affordable_target(True, None, 150)[0])      # e-shop s CPA


if __name__ == "__main__":
    unittest.main()

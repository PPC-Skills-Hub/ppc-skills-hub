"""Regresné testy k scripts/target_age.py (pravidlá cieľovky, mimo cieľovky, súhrn).

Modelové prípady sú z Svetloshop SK, Demand Gen záhradné brány (cieľovka 25–64, 2. 11. 2026). Bez API:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import target_age as ta  # noqa: E402


class Rules(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(ta.parse_age("25-64"), (25, 64))
        self.assertEqual(ta.parse_age("25–64"), (25, 64))
        self.assertEqual(ta.parse_age("35+"), (35, 120))

    def test_rule_for_campaign(self):
        rules = [{"match": "zahradne-brany", "age": "25-64"}, {"match": "*", "age": "30+"}]
        self.assertEqual(ta.rule_for("dg_conv_maxconv_sk_zahradne-brany", rules), (25, 64))
        self.assertEqual(ta.rule_for("Záhradné brány – Search", [{"match": "zahradne brany", "age": "25-64"}]), (25, 64))
        self.assertEqual(ta.rule_for("s_conv_troas360_sk_reflektory", rules), (30, 120))
        self.assertIsNone(ta.rule_for("s_conv_troas360_sk_reflektory", rules[:1]))
        self.assertIsNone(ta.rule_for("x", []))


class Outside(unittest.TestCase):
    def test_ranges(self):
        t = (25, 64)
        self.assertTrue(ta.outside("AGE_RANGE_65_UP", t))
        self.assertTrue(ta.outside("AGE_RANGE_18_24", t))
        self.assertFalse(ta.outside("AGE_RANGE_55_64", t))
        self.assertIsNone(ta.outside("AGE_RANGE_UNDETERMINED", t))
        self.assertFalse(ta.outside("AGE_RANGE_25_34", (30, 50)))     # prekryv sa ráta ako v cieľovke

    def test_summary_svetloshop_dg(self):
        # skupina s vlastným publikom 25. 10.–1. 11.: 65+ 15,04 €, 18–24 0,47 € z 49,02 €
        rows = [{"age": "AGE_RANGE_18_24", "impressions": 284, "cost": 0.47, "conv": 0},
                {"age": "AGE_RANGE_45_54", "impressions": 4173, "cost": 7.57, "conv": 0},
                {"age": "AGE_RANGE_65_UP", "impressions": 7764, "cost": 15.04, "conv": 0},
                {"age": "AGE_RANGE_UNDETERMINED", "impressions": 7551, "cost": 7.00, "conv": 0},
                {"age": "AGE_RANGE_55_64", "impressions": 6014, "cost": 18.94, "conv": 0}]
        s = ta.summarize(rows, (25, 64))
        self.assertAlmostEqual(s["share"], 15.51 / 49.02, places=3)
        self.assertAlmostEqual(s["unknown_share"], 7.00 / 49.02, places=3)
        self.assertEqual(s["converting"], [])

    def test_converting_outside(self):
        # vek mimo cieľovky s 3+ konverziami a lacnejší než kampaň → cieľovka možno nesedí (žiarovky 11 konv.)
        rows = [{"age": "AGE_RANGE_65_UP", "impressions": 1000, "cost": 100.0, "conv": 5},
                {"age": "AGE_RANGE_35_44", "impressions": 4000, "cost": 900.0, "conv": 5}]
        self.assertEqual(ta.summarize(rows, (25, 64))["converting"], ["AGE_RANGE_65_UP"])

    def test_result(self):
        self.assertEqual(ta.result({"rules": False}), "na")
        self.assertEqual(ta.result({"rules": True, "campaigns": [{"flag": False}], "expansion": []}), "pass")
        self.assertEqual(ta.result({"rules": True, "campaigns": [], "expansion": [{"ad_group": "x"}]}), "warn")


if __name__ == "__main__":
    unittest.main()

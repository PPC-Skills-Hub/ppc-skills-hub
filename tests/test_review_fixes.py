"""Regresné testy k chybám, ktoré našla kontrola (16. 10. 2026).

1. Mesačný report: stav nákladov v skórekarte je čerpanie (pásmo okolo rozpočtu), nie „viac je lepšie“.
2. Štvrťrok sa porovnáva s mesačným rozpočtom a mesačným cieľom konverzií × 3.
3. pmax_review --json zlyhal na kľúči (typ, ID) pri podkladoch skupiny.
Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import monthly_report as mr  # noqa: E402
import pmax_review as pr  # noqa: E402


def period(cost, conv=10.0):
    return {"cost": cost, "clicks": 100.0, "impressions": 1000.0, "conv": conv, "value": 0.0}


def scorecard_lines(rows, goals, budget, months=1):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        mr.scorecard(rows, False, goals, None, None, budget, months)
    return {line.split("|")[1].strip(): line for line in out.getvalue().splitlines() if line.startswith("| ")}


class CostRow(unittest.TestCase):
    def test_underspend_is_not_green_and_overspend_not_green(self):
        under = scorecard_lines([("M", period(500.0)), ("P", period(600.0))], {}, 1000.0)
        self.assertTrue(under["Náklady"].rstrip(" |").endswith("🔴"))
        over = scorecard_lines([("M", period(1200.0)), ("P", period(600.0))], {}, 1000.0)
        self.assertTrue(over["Náklady"].rstrip(" |").endswith("🔴"))
        ok = scorecard_lines([("M", period(1000.0)), ("P", period(600.0))], {}, 1000.0)
        self.assertTrue(ok["Náklady"].rstrip(" |").endswith("✅"))


class Quarter(unittest.TestCase):
    def test_budget_and_conv_goal_times_three(self):
        lines = scorecard_lines([("Q", period(3000.0, conv=30.0)), ("PQ", period(2800.0))],
                                {"conv": 10.0}, 1000.0, months=3)
        self.assertIn("3 000 (rozpočet × 3)", lines["Náklady"])
        self.assertTrue(lines["Náklady"].rstrip(" |").endswith("✅"))
        self.assertIn("30,0 (cieľ × 3)", lines["Konverzie"])
        self.assertTrue(lines["Konverzie"].rstrip(" |").endswith("✅"))


class PmaxJson(unittest.TestCase):
    def test_assets_with_tuple_keys(self):
        groups = {1: {"id": 1, "assets": {("HEADLINE", 42): {"field": "HEADLINE", "label": "x", "impressions": 5}}}}
        data = json.loads(pr.json_dump({7: {"id": 7}}, groups))
        self.assertEqual(data["groups"][0]["assets"], [{"field": "HEADLINE", "label": "x", "impressions": 5}])


if __name__ == "__main__":
    unittest.main()

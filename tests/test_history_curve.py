"""Regresné testy ku krivke klesajúcich výnosov z vlastnej histórie v scripts/budget_advisor.py (22. 10. 2026).

Pre kampane bez simulácie Googlu: prínos = b + a · ln(náklady) na týždenných bodoch, ďalšie euro = a / útrata,
strop tam, kde ďalšie euro práve plní cieľ. Orientačné, do plánu rastu nevstupuje. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import math
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import budget_advisor as ba  # noqa: E402


def curve_points(a=2000.0, b=-6000.0, costs=None):
    """Týždenné body presne na krivke prínos = b + a · ln(náklady)."""
    costs = costs or [200, 300, 400, 500, 600, 700, 800, 900, 1000, 1100]
    return [(c, b + a * math.log(c)) for c in costs]


class HistoryCurve(unittest.TestCase):
    def test_recovers_curve_and_ceiling_roas(self):
        k = ba.history_curve(curve_points(), "roas", 4.0, now_daily=500 / 7)
        self.assertAlmostEqual(k["a"], 2000.0, places=6)
        self.assertAlmostEqual(k["r2"], 1.0, places=6)
        self.assertAlmostEqual(k["marginal_now"], 2000 / 500)            # ďalšie euro pri 500 €/týždeň = 4,0
        self.assertAlmostEqual(k["ceiling_daily"], 2000 / 4.0 / 7)        # strop 500 €/týždeň
        self.assertFalse(k["beyond_history"] or k["below_history"])

    def test_ceiling_for_cpa(self):
        # počet konverzií = b + a ln(náklady), a = 10 → cena ďalšej konverzie pri 500 € = 50; cieľ CPA 80 → strop 800
        k = ba.history_curve(curve_points(a=10.0, b=-30.0), "cpa", 80.0, now_daily=500 / 7)
        self.assertAlmostEqual(k["marginal_now"], 50.0)
        self.assertAlmostEqual(k["ceiling_daily"], 800 / 7)

    def test_no_extrapolation_beyond_history(self):
        k = ba.history_curve(curve_points(), "roas", 1.0, now_daily=500 / 7)   # strop by bol 2000 €/týždeň
        self.assertTrue(k["beyond_history"])
        self.assertAlmostEqual(k["ceiling_daily"], 1100 * ba.CURVE_EXTRAPOLATE / 7)

    def test_below_history(self):
        k = ba.history_curve(curve_points(), "roas", 20.0, now_daily=500 / 7)  # strop 100 € pod najnižšou útratou
        self.assertTrue(k["below_history"])

    def test_guards(self):
        self.assertIn("týždňov", ba.history_curve(curve_points()[:5], "roas", 4.0, 70)["skipped"])
        flat = [(500 + i, 2000.0 + i) for i in range(10)]
        self.assertIn("nemenila", ba.history_curve(flat, "roas", 4.0, 70)["skipped"])
        falling = [(c, 5000 - 2 * c) for c in range(200, 1200, 100)]
        self.assertIn("neprinášala", ba.history_curve(falling, "roas", 4.0, 70)["skipped"])
        noisy = [(c, 3000.0 if i % 2 else 100.0) for i, c in enumerate(range(200, 1200, 100))]
        self.assertIn("R²", ba.history_curve(noisy, "roas", 4.0, 70)["skipped"])


class WeeklyPoints(unittest.TestCase):
    def test_complete_weeks_only(self):
        end = date(2026, 10, 21)                                          # streda → posledný celý týždeň do 18. 10.
        series = {end - timedelta(days=i): {"cost": 10.0, "value": 40.0} for i in range(30)}
        pts = ba.weekly_points(series, end, "value", weeks=4)
        self.assertEqual(pts, [(70.0, 280.0)] * 3 + [(10.0 * 6, 40.0 * 6)])   # 4. týždeň len 6 dní v sérii

    def test_weeks_without_spend_skipped(self):
        end = date(2026, 10, 18)                                          # nedeľa
        series = {end - timedelta(days=i): {"cost": 5.0, "value": 10.0} for i in range(7)}
        self.assertEqual(len(ba.weekly_points(series, end, "value", weeks=5)), 1)


if __name__ == "__main__":
    unittest.main()

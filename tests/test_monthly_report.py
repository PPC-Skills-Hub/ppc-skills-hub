"""Regresné testy k scripts/monthly_report.py (obdobia, hodnotenie, zaradenie kampaní, zloženie konverzií).

Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import monthly_report as mr  # noqa: E402


def camp(cost: float, conv: float, value: float = 0.0, brand: bool = False) -> dict:
    return {"cost": cost, "conv": conv, "value": value, "clicks": 100, "impressions": 1000, "brand": brand}


class Periods(unittest.TestCase):
    def test_month(self):
        p = mr.periods(date(2026, 9, 1), False)
        self.assertEqual(p["M"], (date(2026, 9, 1), date(2026, 9, 30)))
        self.assertEqual(p["P"], (date(2026, 8, 1), date(2026, 8, 31)))
        self.assertEqual(p["Y"], (date(2025, 9, 1), date(2025, 9, 30)))
        self.assertEqual(p["B"], (date(2026, 6, 1), date(2026, 8, 31)))

    def test_january_crosses_year(self):
        p = mr.periods(date(2027, 1, 1), False)
        self.assertEqual(p["P"], (date(2026, 12, 1), date(2026, 12, 31)))
        self.assertEqual(p["B"][0], date(2026, 10, 1))

    def test_quarter(self):
        p = mr.periods(date(2026, 9, 1), True)
        self.assertEqual(p["Q"], (date(2026, 7, 1), date(2026, 9, 30)))
        self.assertEqual(p["PQ"], (date(2026, 4, 1), date(2026, 6, 30)))
        self.assertEqual(p["YQ"], (date(2025, 7, 1), date(2025, 9, 30)))


class Grading(unittest.TestCase):
    def test_higher_is_better(self):
        self.assertEqual(mr.grade(100, 100), "✅")
        self.assertEqual(mr.grade(95, 100), "🟡")
        self.assertEqual(mr.grade(89, 100), "🔴")

    def test_cpa_lower_is_better(self):
        self.assertEqual(mr.grade(10, 12, lower_is_better=True), "✅")
        self.assertEqual(mr.grade(13, 12, lower_is_better=True), "🟡")
        self.assertEqual(mr.grade(14, 12, lower_is_better=True), "🔴")

    def test_budget(self):
        self.assertEqual(mr.budget_grade(1000, 1000), "✅")
        self.assertEqual(mr.budget_grade(900, 1000), "🟡")
        self.assertEqual(mr.budget_grade(700, 1000), "🔴")
        self.assertEqual(mr.budget_grade(1000, None), "—")

    def test_months_summed_before_ratio(self):
        months = {"2026-06-01": {"cost": 100, "clicks": 0, "impressions": 0, "conv": 1, "value": 0},
                  "2026-07-01": {"cost": 100, "clicks": 0, "impressions": 0, "conv": 9, "value": 0}}
        t = mr.total(months, date(2026, 6, 1), date(2026, 7, 31))
        self.assertEqual(mr.efficiency(t, False), 20)          # 200 / 10, nie priemer 100 a 11,1


class Tiers(unittest.TestCase):
    def test_cpa_tiers(self):
        self.assertEqual(mr.tier(camp(100, 10), 20, 20, False), "silná")      # 10 ≤ 0,8 × 20
        self.assertEqual(mr.tier(camp(200, 10), 20, 20, False), "v norme")
        self.assertEqual(mr.tier(camp(300, 10), 20, 20, False), "pozornosť")
        self.assertEqual(mr.tier(camp(30, 1), 20, 20, False), "málo dát")     # pod 3 × 20
        self.assertEqual(mr.tier(camp(70, 1), 20, 20, False), "pozornosť")    # 70 ≥ 60 a cena 70
        self.assertEqual(mr.tier(camp(100, 10, brand=True), 20, 20, False), "značka")

    def test_roas_tiers(self):
        self.assertEqual(mr.tier(camp(100, 10, 600), 4.0, 20, True), "silná")    # 6,0 ≥ 4 ÷ 0,8
        self.assertEqual(mr.tier(camp(100, 10, 380), 4.0, 20, True), "v norme")
        self.assertEqual(mr.tier(camp(100, 10, 200), 4.0, 20, True), "pozornosť")
        self.assertEqual(mr.tier(camp(70, 1, 500), 4.0, 20, True), "málo dát")   # málo konverzií, ale ROAS drží


class Mix(unittest.TestCase):
    def test_flags(self):
        mix = {"Objednávka": {"category": "PURCHASE", "months": {"main": 400, "prev": 500}},
               "Košík": {"category": "ADD_TO_CART", "months": {"main": 0, "prev": 35}},
               "Formulár A": {"category": "SUBMIT_LEAD_FORM", "months": {"main": 5, "prev": 0}},
               "Formulár B": {"category": "SUBMIT_LEAD_FORM", "months": {"main": 3, "prev": 2}}}
        f = mr.mix_flags(mix, "main", "prev")
        self.assertEqual(f["gone"], ["Košík"])
        self.assertEqual(f["new"], ["Formulár A"])
        self.assertEqual(f["double"], {"SUBMIT_LEAD_FORM": ["Formulár A", "Formulár B"]})
        self.assertEqual(f["soft"], [])


if __name__ == "__main__":
    unittest.main()

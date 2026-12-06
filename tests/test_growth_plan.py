"""Regresné testy k časti 4 v scripts/budget_advisor.py: priestor na rast pri cieli a plán po fázach (16. 10. 2026).

Strop rozpočtu podľa ceny ĎALŠIEHO eura v simulácii, hrubá simulácia (Svetloshop CZ: ďalší bod až pri 12-násobku),
fázy po +20 % s čakacou dobou. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import budget_advisor as ba  # noqa: E402


def point(x, cost, conv, value=0.0):
    return {"x": x, "cost": cost, "clicks": 0.0, "conv": conv, "value": value}


# Novostav PMax 10/2026 (týždeň simulácie): cena ďalšej konverzie rastie 5 → 28 €.
NOVOSTAV = [point(2.3, 16.2, 7.96), point(5.2, 36.5, 11.94), point(6.6, 45.9, 13.39), point(9.4, 66.0, 16.06),
           point(11.4, 80.0, 17.68), point(14.1, 98.5, 19.61), point(20.9, 146.0, 23.88), point(37.0, 259.2, 31.84),
           point(81.2, 568.2, 47.10), point(124.8, 873.4, 58.10)]

# Svetloshop CZ PMax Reflektory 10/2026: výnos ďalšej koruny klesá 169 % → 41 %.
REFLEKTORY = [point(615.3, 4306.8, 0, 16770.3), point(1038.4, 7268.9, 0, 21764.5), point(1295.9, 9071.5, 0, 24322.3),
            point(1495.1, 10465.7, 0, 26117.4), point(2006.8, 14047.3, 0, 30262.2), point(2883.8, 20186.5, 0, 36274.2)]


class EfficientCeiling(unittest.TestCase):
    def test_cpa_stops_at_first_step_over_target(self):
        r = ba.efficient_ceiling(NOVOSTAV, 8.0, "cpa", 15.0, "conv")
        self.assertEqual(r["ceiling"], 37.0)                    # krok 20,9 → 37,0 stojí 14,2 € za konverziu
        self.assertAlmostEqual(r["stop"]["marginal"], (568.2 - 259.2) / (47.10 - 31.84))
        self.assertTrue(r["stop"]["spends"])
        self.assertGreater(r["extra_cost"], 0)

    def test_marginal_not_average(self):
        # Priemerná cena pri 37 €/deň je 8,1 €, cieľ 10 € by priemerom prešiel ďaleko vyššie; ďalšia konverzia nie.
        r = ba.efficient_ceiling(NOVOSTAV, 8.0, "cpa", 10.0, "conv")
        self.assertEqual(r["ceiling"], 14.1)

    def test_roas_below_target_from_first_step(self):
        r = ba.efficient_ceiling(REFLEKTORY, 1300.0, "roas", 4.0, "value")
        self.assertEqual(r["ceiling"], 1300.0)
        self.assertEqual(r["extra_cost"], 0.0)
        self.assertLess(r["stop"]["marginal"], 1.5)             # ďalšia koruna vráti ~129 %

    def test_end_of_simulation_is_not_extrapolated(self):
        r = ba.efficient_ceiling(NOVOSTAV, 8.0, "cpa", 100.0, "conv")
        self.assertEqual(r["ceiling"], 124.8)
        self.assertIsNone(r["stop"])

    def test_coarse_simulation(self):
        # Svetloshop CZ Záhradná vrata: rozpočet 1 000, ďalší bod až pri 11 906 Kč/deň.
        pts = [point(493.5, 3027.7, 0, 293.7), point(1000.0, 5577.2, 0.19, 1684.9),
               point(11906.2, 77701.6, 14.26, 131699.1), point(19982.6, 110636.2, 21.62, 148871.6)]
        r = ba.efficient_ceiling(pts, 1000.0, "roas", 4.0, "value")
        self.assertEqual(r["coarse"], 11906.2)
        self.assertEqual(r["ceiling"], 1000.0)

    def test_no_extra_spend(self):
        pts = [point(10, 70, 5), point(12, 84, 6), point(20, 84, 6)]
        r = ba.efficient_ceiling(pts, 10.0, "cpa", 20.0, "conv")
        self.assertEqual(r["ceiling"], 12)
        self.assertFalse(r["stop"]["spends"])

    def test_zero_conversion_step_fails_cpa(self):
        pts = [point(10, 70, 5), point(12, 84, 5)]
        r = ba.efficient_ceiling(pts, 10.0, "cpa", 20.0, "conv")
        self.assertEqual(r["ceiling"], 10.0)
        self.assertIsNone(r["stop"]["marginal"])

    def test_budget_outside_simulation(self):
        self.assertIsNone(ba.efficient_ceiling(NOVOSTAV, 200.0, "cpa", 15.0, "conv"))


class Phases(unittest.TestCase):
    def funded(self, ceiling=37.0):
        return [{"id": "1", "now": 8.0, "ceiling": ceiling, "points": NOVOSTAV, "gain_key": "conv",
                 "scale": ba.MONTH_DAYS / 7}]

    def test_steps_of_twenty_percent_until_target(self):
        phases = ba.plan_phases(self.funded(), 418.0, 900.0, date(2026, 10, 16), 14)
        self.assertAlmostEqual(phases[0]["budgets"]["1"], 9.6)
        self.assertEqual(phases[1]["day"], date(2026, 10, 30))
        self.assertGreaterEqual(phases[-1]["spend"], 900.0)
        self.assertLess(phases[-2]["spend"], 900.0)
        self.assertAlmostEqual(phases[-1]["extra_gain_low"], phases[-1]["extra_gain"] / ba.LOW_CASE)

    def test_stops_at_ceiling(self):
        phases = ba.plan_phases(self.funded(ceiling=11.4), 418.0, 5000.0, date(2026, 10, 16), 14)
        self.assertEqual(phases[-1]["budgets"]["1"], 11.4)       # 8 → 9,6 → 11,4 (orezané na strop)
        self.assertEqual(len(phases), 2)

    def test_no_room(self):
        self.assertEqual(ba.plan_phases(self.funded(ceiling=8.0), 418.0, 900.0, date(2026, 10, 16), 14), [])


class Cooldown(unittest.TestCase):
    def test_cooldown_days(self):
        self.assertEqual(ba.cooldown_days({"main": {"conv": 40}}), 14)
        self.assertEqual(ba.cooldown_days({"main": {"conv": 120}}), 7)
        self.assertEqual(ba.cooldown_days({"main": {"conv": 40}, "late_share": 0.3}), 21)

    def test_target_change_waits_for_50_conversions(self):
        # Target ROAS: medzi zmenami cieľa aspoň 50 konverzií, u nás najviac 30 dní (21. 10. 2026)
        self.assertEqual(ba.cooldown_days({"main": {"conv": 60}}, ["troas"]), 25)        # 2 denne → 25 dní
        self.assertEqual(ba.cooldown_days({"main": {"conv": 40}}, ["tcpa"]), 30)         # 38 dní → strop 30
        self.assertEqual(ba.cooldown_days({"main": {"conv": 120}}, ["troas"]), 13)       # 4 denne → 12,5 → 13
        self.assertEqual(ba.cooldown_days({"main": {"conv": 300}}, ["troas"]), 7)        # 5 dní, platí 7
        self.assertEqual(ba.cooldown_days({"main": {"conv": 200}}, ["strategia"]), 8)    # 7,5 → 8
        self.assertEqual(ba.cooldown_days({"main": {"conv": 0}}, ["troas"]), 30)         # bez konverzií strop

    def test_target_wait_uses_portfolio_volume(self):
        c = {"main": {"conv": 20}, "pool_conv": 150}                                    # portfólio 5 denne
        self.assertEqual(ba.cooldown_days(c, ["troas"]), 14)                             # 10 dní, platí 14

    def test_budget_change_keeps_14_days(self):
        self.assertEqual(ba.cooldown_days({"main": {"conv": 60}}, ["rozpocet"]), 14)
        self.assertEqual(ba.cooldown_days({"main": {"conv": 60}, "late_share": 0.3}, ["troas"]), 32)

    def test_wait_reason_names_50_conversions(self):
        c = {"main": {"conv": 60, "cost": 500.0, "value": 3000.0}, "last_change": (date(2026, 10, 10), ["troas"]),
             "reasons": [], "target_kind": None, "brand_tis": False, "budget": 50.0, "utilization": 0.8,
             "lost_budget": 0.0, "lost_rank": 0.0, "share": 0.5, "shared": False}
        verdict, reason = ba.decide(c, date(2026, 10, 21))
        self.assertEqual(verdict, "ČAKAŤ")
        self.assertIn("čakacia doba 25 dní (50 konverzií po zmene cieľa pri 2,0 denne)", reason)
        self.assertIn("hodnotiť od 2026-11-04", reason)


if __name__ == "__main__":
    unittest.main()

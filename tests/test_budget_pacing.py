"""Regresné testy k scripts/budget_pacing.py (čerpanie mesačného rozpočtu, 16. 10. 2026).

Pásmo podľa dňa v mesiaci, očakávané tempo podľa dní v týždni, tri odhady konca mesiaca, triedy kampaní
a zdieľaný rozpočet. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import budget_pacing as bp  # noqa: E402

FIRST, END, LAST = date(2026, 10, 1), date(2026, 10, 15), date(2026, 10, 31)


class Tolerance(unittest.TestCase):
    def test_band_narrows(self):
        self.assertEqual(bp.tolerance(3), 0.25)
        self.assertEqual(bp.tolerance(8), 0.15)
        self.assertEqual(bp.tolerance(21), 0.10)
        self.assertEqual(bp.tolerance(28), 0.05)
        self.assertEqual(bp.tolerance(30), 0.03)


class Expected(unittest.TestCase):
    def test_flat_profile_equals_linear(self):
        profile = {wd: 10.0 for wd in range(7)}
        linear, weighted = bp.expected_to_date(310.0, FIRST, END, LAST, profile)
        self.assertAlmostEqual(linear, 150.0)
        self.assertAlmostEqual(weighted, 150.0)

    def test_weekend_drop_shifts_expectation(self):
        # Lead gen cez víkend nemíňa: očakávanie za prvých 15 dní musí rátať len pracovné dni.
        profile = {wd: (0.0 if wd >= 5 else 10.0) for wd in range(7)}
        _, weighted = bp.expected_to_date(220.0, FIRST, END, LAST, profile)
        workdays = sum(1 for i in range(15) if (FIRST + timedelta(days=i)).weekday() < 5)
        self.assertAlmostEqual(weighted, 220.0 * workdays / 22)

    def test_profile_needs_28_days(self):
        daily = {END - timedelta(days=i): 5.0 for i in range(10)}
        self.assertIsNone(bp.weekday_profile(daily, END))
        daily = {END - timedelta(days=i): 5.0 for i in range(40)}
        self.assertEqual(bp.weekday_profile(daily, END)[0], 5.0)


class Projections(unittest.TestCase):
    def test_three_methods(self):
        profile = {wd: 20.0 for wd in range(7)}
        p = bp.projections(300.0, FIRST, END, LAST, profile, campaign_daily=18.0)
        self.assertAlmostEqual(p["run_rate"], 300.0 / 15 * 31)
        self.assertAlmostEqual(p["weekday"], 300.0 + 16 * 20.0)
        self.assertAlmostEqual(p["campaign_sum"], 300.0 + 16 * 18.0)


def row(**kw):
    base = {"stopped": False, "lost_budget": 0.0, "utilization": 0.8, "recent_avg": 8.0, "long_avg": 7.0,
            "budget": 10.0, "shared": False, "budget_resource": "b1"}
    base.update(kw)
    return base


class Classes(unittest.TestCase):
    def test_order(self):
        self.assertEqual(bp.classify(row(stopped=True, lost_budget=0.5)), "STOJÍ")
        self.assertEqual(bp.classify(row(lost_budget=0.25)), "BRZDÍ ROZPOČET")
        self.assertEqual(bp.classify(row(utilization=0.97)), "BRZDÍ ROZPOČET")
        self.assertEqual(bp.classify(row(utilization=0.4, lost_budget=0.01)), "NEMINIE")
        self.assertEqual(bp.classify(row(utilization=0.4, lost_budget=0.10)), "V ROZPOČTE")

    def test_rate(self):
        capped = row(lost_budget=0.3, recent_avg=12.0)          # Google smie deň prečerpať, tempo je však rozpočet
        capped["class"] = bp.classify(capped)
        self.assertEqual(bp.daily_rate(capped), 10.0)
        normal = row()
        normal["class"] = bp.classify(normal)
        self.assertEqual(bp.daily_rate(normal), 7.0)          # dlhší priemer
        stopped = row(stopped=True)
        stopped["class"] = bp.classify(stopped)
        self.assertEqual(bp.daily_rate(stopped), 0.0)

    def test_shared_budget_pool(self):
        a = row(shared=True, budget_resource="s", budget=10.0, rate=8.0)
        b = row(shared=True, budget_resource="s", budget=10.0, rate=6.0)
        c = row(rate=3.0)
        self.assertEqual(bp.pool_rates([a, b, c]), 13.0)        # zdieľaný najviac 10 + samostatná 3


class MonthCap(unittest.TestCase):
    """Svetloshop HU 29. 10. 2026: Reflektory 30 000 HUF/deň, od 1. 882 072, strop 912 000. Bez stropu skript odhadol
    942 072, hoci Google kampaň už brzdil."""

    def test_reflektory_capped(self):
        c = row(budget=30000.0, mtd=882072.0, rate=30000.0, budget_resource="p")
        bp.apply_month_cap([c], remaining=2)
        self.assertAlmostEqual(c["month_cap"], 912000.0 - 882072.0)
        self.assertAlmostEqual(c["mtd"] + c["rate"] * 2, 912000.0)

    def test_far_from_cap_unchanged(self):
        c = row(budget=30000.0, mtd=400000.0, rate=30000.0, budget_resource="p")   # 400 000 + 16 × 30 000 < 912 000
        bp.apply_month_cap([c], remaining=16)
        self.assertEqual(c["rate"], 30000.0)
        self.assertNotIn("month_cap", c)

    def test_budget_changed_in_month_skipped(self):
        c = row(budget=30000.0, mtd=900000.0, rate=30000.0, budget_resource="p", changed_in_month=True)
        bp.apply_month_cap([c], remaining=2)
        self.assertEqual(c["rate"], 30000.0)

    def test_shared_pool_capped_together(self):
        a = row(shared=True, budget_resource="s", budget=10.0, mtd=150.0, rate=6.0)
        b = row(shared=True, budget_resource="s", budget=10.0, mtd=150.0, rate=4.0)
        bp.apply_month_cap([a, b], remaining=2)                 # zvyšok 304 − 300 = 4 na 2 dni
        self.assertAlmostEqual((a["rate"] + b["rate"]) * 2, 4.0)
        self.assertAlmostEqual(a["rate"] / b["rate"], 1.5)


class Days(unittest.TestCase):
    def test_flagged_against_same_weekday(self):
        daily = {END - timedelta(days=i): 10.0 for i in range(60)}
        daily[END] = 20.0
        flags = bp.flagged_days(daily, FIRST, END)
        self.assertEqual([d for d, _, _ in flags], [END])


def unit(name, budget, rate, cls, lock=None, shared=False):
    return {"name": name, "shared": shared, "budget": budget, "rate": rate, "daily": rate, "class": cls, "lock": lock}


class CatchUp(unittest.TestCase):
    """Strop na doháňanie (2. 12. 2026): potrebné tempo nad 2× plán ÷ dni mesiaca sa nenavrhuje."""

    def test_reachable(self):
        p = bp.catch_up(900.0, 400.0, 30, 10)
        self.assertAlmostEqual(p["ideal"], 30.0)
        self.assertAlmostEqual(p["need"], 50.0)
        self.assertFalse(p["unreachable"])
        self.assertAlmostEqual(p["target"], 50.0)

    def test_last_days_capped(self):
        # 28. z 30 dní, minutá tretina: treba 300 denne pri bežných 30. Cieľ ostane na 60, mesiac skončí pod plánom.
        p = bp.catch_up(900.0, 300.0, 30, 2)
        self.assertTrue(p["unreachable"])
        self.assertAlmostEqual(p["target"], 60.0)
        self.assertAlmostEqual(p["max_end"], 420.0)

    def test_plan_already_spent(self):
        p = bp.catch_up(900.0, 950.0, 30, 5)
        self.assertTrue(p["spent_out"])
        self.assertEqual(p["target"], 0.0)


class Proposal(unittest.TestCase):
    """Návrh denných rozpočtov do konca mesiaca (2. 12. 2026)."""

    def test_step_matches_write_guard(self):
        import ads_write
        self.assertAlmostEqual(bp.BUDGET_STEP * 100, ads_write.BUDGET_JUMP_PCT)

    def test_up_only_budget_limited_in_budget_ratio(self):
        # Klimaservis 10/2026: b2b rozpočet neminie, pridanie patrí len kampaniam brzdeným rozpočtom, pomer 15 : 5 ostáva.
        units = [unit("generic", 15.0, 15.0, "BRZDÍ ROZPOČET"), unit("baterie", 5.0, 5.0, "BRZDÍ ROZPOČET"),
                 unit("b2b", 6.0, 1.5, "NEMINIE"), unit("sluzby", 5.0, 3.5, "V ROZPOČTE")]
        p = bp.propose_budgets(units, 27.0, "up")
        new = {u["name"]: u.get("new") for u in p["units"]}
        self.assertAlmostEqual(new["generic"], 16.5)
        self.assertAlmostEqual(new["baterie"], 5.5)
        self.assertIsNone(new["b2b"])
        self.assertIsNone(new["sluzby"])
        self.assertAlmostEqual(p["daily_full"], 27.0)
        self.assertFalse(p["stepped"])

    def test_up_large_change_gets_first_step(self):
        units = [unit("generic", 10.0, 10.0, "BRZDÍ ROZPOČET"), unit("b2b", 6.0, 2.0, "NEMINIE")]
        p = bp.propose_budgets(units, 17.0, "up")
        g = next(u for u in p["units"] if u["name"] == "generic")
        self.assertAlmostEqual(g["new"], 15.0)
        self.assertAlmostEqual(g["step"], 12.0)
        self.assertTrue(p["stepped"])
        self.assertAlmostEqual(p["daily_step"], 14.0)

    def test_up_without_limited_campaign(self):
        p = bp.propose_budgets([unit("b2b", 6.0, 1.5, "NEMINIE")], 10.0, "up")
        self.assertIsNone(p["factor"])
        self.assertIn("nebrzdí", p["reason"])

    def test_down_cuts_from_spend_not_budget(self):
        # Rozpočet 20 pri útrate 8: zníženie na 16 by nič neubralo. Návrh vychádza z útraty, stojaca kampaň ostáva.
        units = [unit("shopping", 40.0, 40.0, "BRZDÍ ROZPOČET"), unit("search", 20.0, 8.0, "NEMINIE"),
                 unit("stoji", 10.0, 0.0, "STOJÍ", lock="stojí, najprv zistiť prečo")]
        p = bp.propose_budgets(units, 36.0, "down")
        new = {u["name"]: u.get("new") for u in p["units"]}
        self.assertAlmostEqual(new["shopping"], 30.0)
        self.assertAlmostEqual(new["search"], 6.0)
        self.assertIsNone(new["stoji"])
        # Prvý krok −20 %: shopping 32, search 16 je stále nad útratou 8, takže z nej neuberie nič.
        self.assertAlmostEqual(p["daily_step"], 32.0 + 8.0)

    def test_down_locked_spend_above_target(self):
        units = [unit("celkovy", 50.0, 50.0, "V ROZPOČTE", lock="celkový rozpočet na obdobie"),
                 unit("search", 20.0, 20.0, "BRZDÍ ROZPOČET")]
        p = bp.propose_budgets(units, 40.0, "down")
        self.assertIsNone(p["factor"])
        self.assertIn("pozastavenie", p["reason"])


class Room(unittest.TestCase):
    """Koľko sa dá najviac minúť: aj kampane s celkovým rozpočtom a s koncom v mesiaci."""

    def c(self, **kw):
        base = {"budget": 10.0, "budget_resource": "b1", "budget_total": None, "end_date": None,
                "total_state": None, "run_days": 10, "mtd": 0.0}
        return {**base, **kw}

    def test_total_budget_and_ending_campaign_count(self):
        rows = [self.c(budget=20.0),
                self.c(budget_resource="b2", budget_total=900.0, end_date=LAST + timedelta(days=20), mtd=150.0,
                       total_state={"left": 600.0, "days_left": 30, "daily": 20.0}, run_days=10),
                self.c(budget_resource="b3", budget=15.0, end_date=LAST - timedelta(days=6), run_days=4, mtd=90.0)]
        room = bp.budget_room(rows, LAST)
        self.assertEqual(room["daily"], 20.0)                       # len kampaň na celý mesiac
        self.assertAlmostEqual(room["partial_rest"], 200.0 + 60.0)   # tretina zvyšku celku + 4 dni × 15
        self.assertAlmostEqual(room["partial_mtd"], 240.0)
        # Potrebných 45 denne na 10 dní = 450: samotné denné rozpočty (200) nestačia, s ostatnými (460) áno.
        self.assertGreater(45.0 * 10, room["daily"] * 10)
        self.assertLessEqual(45.0 * 10, room["daily"] * 10 + room["partial_rest"])

    def test_shared_budget_counted_once(self):
        rows = [self.c(budget=30.0, budget_resource="s"), self.c(budget=30.0, budget_resource="s")]
        self.assertEqual(bp.budget_room(rows, LAST)["daily"], 30.0)

    def test_shared_budget_with_ending_campaign_counted_once(self):
        # 30 €/deň zdieľané dvoma kampaňami, jedna končí skôr. Upozornenie rátalo
        # 10 × 30 + 4 × 30 = 420 € zvyšku, hlavná prognóza (pool_rest) 300 €.
        rows = [self.c(budget=30.0, budget_resource="s", mtd=200.0),
                self.c(budget=30.0, budget_resource="s", end_date=LAST - timedelta(days=6), run_days=4, mtd=50.0)]
        room = bp.budget_room(rows, LAST)
        self.assertEqual(room["daily"], 30.0)
        self.assertEqual(room["partial_rest"], 0.0)
        self.assertEqual(room["partial_mtd"], 0.0)
        self.assertEqual(room["daily"] * 10 + room["partial_rest"], 300.0)

    def test_shared_budget_all_ending_counted_once(self):
        rows = [self.c(budget=30.0, budget_resource="s", end_date=LAST - timedelta(days=3), run_days=7, mtd=100.0),
                self.c(budget=30.0, budget_resource="s", end_date=LAST - timedelta(days=6), run_days=4, mtd=50.0)]
        room = bp.budget_room(rows, LAST)
        self.assertEqual(room["daily"], 0.0)
        self.assertEqual(room["partial_rest"], 30.0 * 7)              # rozpočet raz, na najdlhšie bežiacu
        self.assertEqual(room["partial_mtd"], 150.0)


class Units(unittest.TestCase):
    def row(self, **kw):
        base = {"name": "k", "budget": 10.0, "shared": False, "budget_resource": "b1", "rate": 5.0, "rest": 50.0,
                "class": "V ROZPOČTE", "stopped": False, "lost_budget": 0.0, "recent_avg": 5.0, "run_days": 10}
        return {**base, **kw}

    def test_shared_budget_is_one_unit_judged_together(self):
        # Každá kampaň zvlášť z rozpočtu minie málo, spolu ho vyčerpajú: jednotka je BRZDÍ ROZPOČET.
        rows = [self.row(name="a", shared=True, rate=6.0, rest=60.0, recent_avg=6.0, **{"class": "V ROZPOČTE"}),
                self.row(name="b", shared=True, rate=4.0, rest=40.0, recent_avg=4.0, **{"class": "NEMINIE"})]
        units = bp.budget_units(rows, 10)
        self.assertEqual(len(units), 1)
        self.assertEqual(units[0]["class"], "BRZDÍ ROZPOČET")
        self.assertAlmostEqual(units[0]["rate"], 10.0)
        self.assertIsNone(units[0]["lock"])

    def test_locks(self):
        rows = [self.row(name="celkovy", budget_resource="b1", budget_total=500.0),
                self.row(name="konci", budget_resource="b2", run_days=4, rest=20.0),
                self.row(name="stoji", budget_resource="b3", stopped=True, rate=0.0, rest=0.0, **{"class": "STOJÍ"})]
        locks = {u["name"]: u["lock"] for u in bp.budget_units(rows, 10)}
        self.assertIn("celkový", locks["celkovy"])
        self.assertEqual(locks["konci"], "končí v mesiaci")
        self.assertIn("stojí", locks["stoji"])


if __name__ == "__main__":
    unittest.main()

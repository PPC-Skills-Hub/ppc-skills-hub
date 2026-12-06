"""Regresné testy k časti 7 (Performance Max: na čo sa zobrazoval) a PMax v časti 5 skriptu monthly_report.py
(3. 12. 2026: mesačný prehľad s dopytmi PMax a PMax pri škálovaní). Bez API."""

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import monthly_report as mr  # noqa: E402


def t(label, clicks, conv=0.0):
    return {"label": label, "clicks": clicks, "conv": conv}


class Themes(unittest.TestCase):
    def test_shift(self):
        # Svetloshop SK 11/2026: „plastové reflektory“ 4 → 16 klikov pribudli medzi najväčšie
        cur = [t("reflektory vnutorne", 356, 27.3), t("plastové reflektory", 16, 1), t("", 282, 9.8)]
        prev = [t("reflektory vnutorne", 211), t("plastové reflektory", 4), t("okna", 90)]
        s = mr.theme_shift(cur, prev, top=3)
        self.assertEqual([x["label"] for x in s["top"]], ["reflektory vnutorne", "plastové reflektory"])
        self.assertEqual(s["new"], ["plastové reflektory"])        # 4 × 3 ≤ 16
        self.assertEqual(s["gone"], ["okna"])
        self.assertAlmostEqual(s["unlabeled"], 282 / 654)

    def test_no_previous_period(self):
        s = mr.theme_shift([t("a", 10)], [])
        self.assertEqual(s["new"], [])                            # bez predošlého obdobia sa „nové“ nehlási
        self.assertEqual(s["gone"], [])


class Brand(unittest.TestCase):
    def test_split_and_rest(self):
        terms = [{"term": "Svetloshop reflektory", "cost": 10, "clicks": 5, "conv": 2, "value": 200},
                 {"term": "reflektory", "cost": 30, "clicks": 20, "conv": 1, "value": 100}]
        vis, bv = mr.split_brand_terms(terms, ["svetloshop"])
        self.assertEqual((vis["cost"], bv["cost"], bv["value"]), (40, 10, 200))
        m = {"cost": 100.0, "clicks": 60.0, "impressions": 0.0, "conv": 4.0, "value": 500.0}
        rest = mr.without_brand(m, bv)
        self.assertEqual((rest["cost"], rest["value"]), (90, 300))
        self.assertEqual(mr.split_brand_terms(terms, [])[1]["cost"], 0)   # bez zadaného brandu nič


class Budget(unittest.TestCase):
    days = [date(2026, 11, 1) + timedelta(days=i) for i in range(30)]

    def test_budget_by_day_from_archive(self):
        # Svetloshop SK PMax reflektory: 88 → 70 € 30. 11. o 19:30, v ten deň ešte bežalo 88 €
        b = mr.budget_by_day(70.0, [("2026-11-30", 88.0, 70.0)], self.days)
        self.assertEqual(b[date(2026, 11, 30)], 88.0)
        self.assertEqual(b[date(2026, 11, 1)], 88.0)
        b2 = mr.budget_by_day(70.0, [("2026-11-10", 88.0, 70.0)], self.days)
        self.assertEqual((b2[date(2026, 11, 10)], b2[date(2026, 11, 11)]), (88.0, 70.0))
        self.assertEqual(mr.budget_by_day(50.0, [], self.days[:1])[self.days[0]], 50.0)

    def test_capped_days(self):
        budgets = {d: 100.0 for d in self.days[:3]}
        cost = {self.days[0]: 96.0, self.days[1]: 80.0, self.days[2]: 130.0}
        self.assertEqual(mr.capped_days(cost, budgets), 2)


class Room(unittest.TestCase):
    def c(self, tier="v norme"):
        return {"tier": tier}

    def test_candidate(self):
        ok, _ = mr.pmax_room(self.c(), True, 0, 30, 4.0, 3.0, True)
        self.assertTrue(ok)
        ok, _ = mr.pmax_room(self.c(), False, 10, 30, 4.0, 3.0, True)    # tretina dní minutá
        self.assertTrue(ok)

    def test_not_candidate(self):
        self.assertFalse(mr.pmax_room(self.c(), False, 5, 30, 4.0, 3.0, True)[0])          # nebrzdí
        self.assertFalse(mr.pmax_room(self.c("pozornosť"), True, 20, 30, 4.0, 3.0, True)[0])
        ok, why = mr.pmax_room(self.c("silná"), True, 20, 30, 2.5, 3.0, True)               # nesie ho brand
        self.assertFalse(ok)
        self.assertIn("brand", why)
        # lead gen: cena za konverziu bez brandu vyššia než účet = nesie ho brand
        self.assertFalse(mr.pmax_room(self.c(), True, 0, 30, 50.0, 40.0, False)[0])
        self.assertTrue(mr.pmax_room(self.c(), True, 0, 30, 30.0, 40.0, False)[0])


if __name__ == "__main__":
    unittest.main()

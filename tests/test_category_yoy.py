"""Kategórie medziročne (scripts/category_yoy.py): obdobia, spoločné akcie, náhoda, opakovanie vzoru. Bez API."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import category_yoy as y  # noqa: E402


def m(clicks=0, cost=0, conv=0, value=0):
    return {"clicks": clicks, "cost": cost, "conv": conv, "value": value}


class Obdobia(unittest.TestCase):
    def test_rovnake_dni_v_tyzdni_a_nadvazujuce_obdobie(self):
        w = y.windows(date(2026, 12, 12), 30)
        for k in ("now", "y1", "y2", "y1_next"):
            self.assertEqual((w[k][1] - w[k][0]).days, 29)
        self.assertEqual(w["y1"][0].weekday(), w["now"][0].weekday())
        self.assertEqual((w["y1_next"][0] - w["y1"][1]).days, 1)


class SpolocneAkcie(unittest.TestCase):
    def test_len_spolocna_akcia(self):
        use, note = y.common_actions({"Nákup": 130}, {"Nákup": 48, "GA4 nákup": 4})
        self.assertEqual(use, {"Nákup"})
        self.assertIn("GA4 nákup", note)
        self.assertEqual(y.common_actions({"Nákup": 5}, {"Nákup": 5}), ({"Nákup"}, ""))

    def test_vymenena_akcia_sa_prizna(self):
        use, note = y.common_actions({"Nová": 61}, {"Stará": 59})
        self.assertIsNone(use)
        self.assertIn("iná akcia", note)
        # spoločná akcia, ktorá dnes nesie menšinu nákupov, na porovnanie nestačí
        use, note = y.common_actions({"Nová": 90, "Stará": 10}, {"Stará": 50})
        self.assertIsNone(use)
        self.assertIn("vymenili", note)


class Hodnotenie(unittest.TestCase):
    def test_nahoda(self):
        self.assertIsNone(y.change_p(3, 4))
        self.assertGreater(y.change_p(30, 20), 0.05)
        self.assertLess(y.change_p(91, 57), 0.05)
        self.assertEqual(y.change_p(10, 10), 1.0)
        self.assertLess(y.change_p(1000, 2000), 1e-6)         # veľké počty nepretečú

    def test_verdikt(self):
        self.assertEqual(y.verdict(m(), m(1105, 1, 8, 1)), "bez klikov")
        self.assertEqual(y.verdict(m(16, 1, 3, 1), m()), "nová")
        self.assertEqual(y.verdict(m(100, 1, 0), m(90, 1, 1.7, 1)), "málo nákupov")
        self.assertEqual(y.verdict(m(100, 1, 10, 1), m(100, 1, 40, 1)), "pokles mimo náhody")

    def test_zlozka(self):
        self.assertEqual(y.driver(m(200, 1, 20, 2000), m(100, 1, 10, 1000)), "kliky ↑")
        self.assertEqual(y.driver(m(100, 1, 10, 300), m(100, 1, 10, 1000)), "hodnota nákupu ↓")
        self.assertEqual(y.driver(m(100, 1, 0, 0), m(100, 1, 10, 1000)), "—")

    def test_vzor_len_ked_sa_zopakoval(self):
        self.assertEqual(y.season(-0.23, -0.63), "pokles v oba roky")
        self.assertEqual(y.season(-0.25, 0.22), "bez stáleho vzoru")
        self.assertEqual(y.season(-0.39, -0.05), "bez stáleho vzoru")
        self.assertEqual(y.season(0.5, None), "len jeden rok")
        self.assertIsNone(y.next_change(m(conv=5), m(conv=6)))

    def test_premenovane_kategorie(self):
        self.assertAlmostEqual(y.known_share({"A": m(5)}, {"A": m(1, 1, 1, 30), "B": m(1, 1, 1, 70)}), 0.3)

    def test_nakupy_len_z_vybranych_akcii(self):
        cats = {"A": {"clicks": 5, "cost": 2}}
        acts = {"Nákup": {"A": {"conv": 1, "value": 10}}, "Iný": {"A": {"conv": 9, "value": 90}}}
        self.assertEqual(y.combine(cats, acts, {"Nákup"})["A"]["conv"], 1)
        self.assertEqual(y.combine(cats, acts, None)["A"]["value"], 100)


if __name__ == "__main__":
    unittest.main()

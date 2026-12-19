"""Vyhodnotenie zmien cien (scripts/price_impact.py): výber zmien, skákajúca cena, porovnanie a test. Bez API."""
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import price_impact as pi  # noqa: E402

D0 = date(2026, 11, 1)
FAR = date(2027, 1, 1)


def series(*blocks):
    """(cena, počet dní) za sebou od D0; None = produkt vo feede nie je."""
    out, day = {}, D0
    for price, days in blocks:
        for _ in range(days):
            if price is not None:
                out[day] = float(price)
            day += timedelta(days=1)
    return out


def m(clicks, conv=0, value=0, cost=0):
    return {"clicks": clicks, "cost": cost, "conv": conv, "value": value}


class VyberZmien(unittest.TestCase):
    def find(self, s, last=FAR):
        return pi.find_events(s, 7, 0.05, last)

    def test_stala_cena_pred_aj_po(self):
        found, skipped = self.find(series((100, 10), (90, 10)))
        self.assertEqual([(e["day"], e["kind"]) for e in found], [(D0 + timedelta(days=10), "zlacnenie")])
        self.assertFalse(skipped)

    def test_zmena_presne_na_prahu(self):
        # 9,69 ÷ 10,20 − 1 vyjde v binárnom zápise −0,04999…; zľava presne 5 % nesmie ticho vypadnúť
        found, skipped = self.find(series((10.20, 7), (9.69, 7)))
        self.assertEqual([e["kind"] for e in found], ["zlacnenie"])
        self.assertFalse(skipped)
        self.assertEqual(self.find(series((10.20, 7), (9.70, 7))), ([], pi.Counter()))      # 4,9 % je pod prahom
        self.assertTrue(pi.changed(10.20, 9.69, 0.05) and pi.changed(9.69, 10.20, 0.05))
        self.assertFalse(pi.changed(100, 95.01, 0.05))
        jump = series((10.20, 3), (9.69, 3), (10.20, 3), (9.69, 3))
        self.assertEqual(pi.jumping(jump, 0.05)["count"], 3)

    def test_prepocet_kurzu_nie_je_zmena(self):
        s = {D0 + timedelta(days=i): 100 + i % 2 for i in range(30)}
        self.assertEqual(self.find(s), ([], pi.Counter()))

    def test_vynechane_s_dovodom(self):
        self.assertEqual(self.find(series((100, 3), (90, 10)))[1], {"krátka história ceny pred zmenou": 1})
        self.assertEqual(self.find(series((100, 10), (90, 4)), D0 + timedelta(days=13))[1], {"ešte neuplynulo celé okno po zmene": 1})
        self.assertEqual(self.find(series((100, 10), (90, 3), (None, 9)))[1], {"produkt v okne zmizol z feedu": 1})
        self.assertEqual(self.find(series((100, 10), (90, 3), (100, 10)))[1], {"cena v okne znova skočila": 2})

    def test_typ_akcie(self):
        kinds = [e["kind"] for e in self.find(series((100, 10), (80, 10), (100, 10)))[0]]
        self.assertEqual(kinds, ["akcia (cena sa vrátila)", "koniec akcie"])

    def test_skakajuca_cena(self):
        s = series(*[(100, 2), (85, 2)] * 4)
        self.assertEqual(self.find(s)[0], [])
        self.assertEqual(pi.jumping(s, 0.05), {"low": 85.0, "high": 100.0, "count": 7})
        self.assertIsNone(pi.jumping(series((100, 10), (90, 10), (80, 10), (70, 10)), 0.05))      # postupné zlacňovanie

    def test_rad_cien_z_historie(self):
        row = lambda d, po: {"datum": d, "mc": "1", "feed_label": "SK", "item_id": "A", "zdroj": "nasa", "pred": "", "po": po}  # noqa: E731
        s = pi.daily_prices([row("2026-11-01", "10"), row("2026-11-03", ""), row("2026-11-05", "12")], date(2026, 11, 6))
        self.assertEqual(s[("1", "SK", "a")], {date(2026, 11, 1): 10, date(2026, 11, 2): 10, date(2026, 11, 5): 12, date(2026, 11, 6): 12})


class Vyhodnotenie(unittest.TestCase):
    def test_porovnavacia_skupina(self):
        self.assertIsNone(pi.ratios(m(20), m(40)))
        self.assertEqual(pi.ratios(m(100, 2), m(150, 9))["conv"], 1.5)                     # málo nákupov: vývoj klikov
        self.assertEqual(pi.ratios(m(100, 20, 200), m(150, 10, 300))["conv"], 0.5)

    def test_produkt_musi_bezat_v_oboch_oknach(self):
        self.assertFalse(pi.ran_both(m(136), m(0)))
        self.assertFalse(pi.ran_both(m(0), m(75)))
        self.assertTrue(pi.ran_both(m(1), m(1)))

    def test_nahoda(self):
        self.assertIsNone(pi.count_p(4, 3, 1.0))
        self.assertEqual(pi.count_p(10, 10, 1.0), 1.0)
        self.assertLess(pi.count_p(10, 40, 1.0), 0.05)
        self.assertGreater(pi.count_p(10, 40, 3.5), 0.05)                                  # rástli aj ostatné produkty

    def test_skupina(self):
        e = {"before": 100, "after": 90, "pre": m(100, 10, 500), "post": m(200, 40, 1800),
             "ratio": {"clicks": 1.0, "cost": 1.0, "conv": 1.0, "value": 1.0}}
        g = pi.group([e])
        self.assertEqual(pi.verdict(g), "viac nákupov mimo náhody")
        self.assertAlmostEqual(g["change"], -0.1)
        self.assertEqual(pi.verdict(pi.group([{**e, "pre": m(5), "post": m(5)}])), "málo nákupov na verdikt")

    def test_kolko_kusov_treba(self):
        self.assertAlmostEqual(pi.units_needed(0.6, -0.1), 1.2)
        self.assertAlmostEqual(pi.units_needed(0.2, -0.1), 2.0)
        self.assertIsNone(pi.units_needed(0.1, -0.15))


if __name__ == "__main__":
    unittest.main()

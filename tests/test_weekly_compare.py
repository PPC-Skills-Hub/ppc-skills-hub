"""Výpočty týždňa oproti týždňu (scripts/weekly_compare.py). Bez API a bez zápisov."""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import weekly_compare as wc  # noqa: E402


def t(cost=0.0, clicks=0.0, conv=0.0, value=0.0, impr=0.0):
    return {"cost": cost, "clicks": clicks, "impr": impr, "conv": conv, "value": value}


class Okna(unittest.TestCase):
    def test_tyzdne_nadvazuju_a_koncia_zadanym_dnom(self):
        w = wc.week_windows(date(2026, 12, 6), 3)
        self.assertEqual(w[0], (date(2026, 11, 30), date(2026, 12, 6)))
        self.assertEqual(w[1], (date(2026, 11, 23), date(2026, 11, 29)))
        self.assertEqual(w[2][1], date(2026, 11, 22))

    def test_sucet_okna_berie_len_dni_v_nom(self):
        series = {date(2026, 11, 29): t(cost=5), date(2026, 11, 30): t(cost=10, conv=1), date(2026, 12, 6): t(cost=1)}
        self.assertEqual(wc.window_sum(series, date(2026, 11, 30), date(2026, 12, 6))["cost"], 11)


class Pomery(unittest.TestCase):
    def test_utrata_bez_konverzie_nie_je_cena_nula(self):
        self.assertIsNone(wc.cpa(t(cost=50)))
        self.assertEqual(wc.cpa(t(cost=50, conv=2)), 25)
        self.assertIsNone(wc.roas(t(value=10)))

    def test_pomer_zo_suctov_nie_priemer_pomerov(self):
        # dve kampane s cenou 10 a 100: cena účtu je 110 / 11 = 10, nie priemer 55
        total = wc.add(t(cost=100, conv=10), t(cost=10, conv=1))
        self.assertAlmostEqual(wc.cpa(total), 10)

    def test_zmena_bez_zakladu(self):
        self.assertIsNone(wc.change(5, 0))
        self.assertIsNone(wc.change(None, 5))
        self.assertAlmostEqual(wc.change(80, 100), -0.2)


class Oznacenie(unittest.TestCase):
    def test_mala_kampan_sa_neoznaci(self):
        # zmena o 50 %, ale pod 3× denným výdavkom aj pod 10 konverziami
        self.assertEqual(wc.anomaly(t(cost=6, clicks=6), t(cost=4, clicks=4), avg_daily_cost=5, has_value=False), [])

    def test_kampan_nad_prahom_vydavku(self):
        marks = wc.anomaly(t(cost=70, clicks=50, conv=2), t(cost=100, clicks=100, conv=2), 12, False)
        self.assertEqual(marks, ["náklady", "kliky"])

    def test_presne_dvadsat_percent_nie_je_nad_prahom(self):
        self.assertEqual(wc.anomaly(t(cost=80, clicks=100), t(cost=100, clicks=100), 12, False), [])

    def test_pomer_len_nad_desat_konverzii(self):
        # 1 objednávka: ROAS skočí z 1351 % na 38 %, no pri jednej konverzii to nie je nález
        few = wc.anomaly(t(cost=77, clicks=327, conv=1, value=29), t(cost=76, clicks=306, conv=1, value=1029), 11, True)
        self.assertNotIn("ROAS", few)
        many = wc.anomaly(t(cost=442, clicks=270, conv=14, value=1114), t(cost=572, clicks=415, conv=23, value=1900), 70, True)
        self.assertIn("ROAS", many)
        self.assertIn("konverzie", many)


class NadCielom(unittest.TestCase):
    def test_cena_za_konverziu(self):
        self.assertAlmostEqual(wc.over_target(t(cost=100.76, conv=1), "cpa", 60), 40.76)
        self.assertAlmostEqual(wc.over_target(t(cost=32.79), "cpa", 60), 32.79)      # bez konverzie = celé náklady
        self.assertLess(wc.over_target(t(cost=100, conv=5), "cpa", 60), 0)

    def test_roas(self):
        # cieľ 350 %, náklady 442,05, hodnota 1 112,5 → do cieľa chýba 434,675
        self.assertAlmostEqual(wc.over_target(t(cost=442.05, value=1112.5), "roas", 3.5), 434.675)

    def test_bez_ciela_alebo_nakladov(self):
        self.assertIsNone(wc.over_target(t(cost=10), None, None))
        self.assertIsNone(wc.over_target(t(), "cpa", 60))


class Akcie(unittest.TestCase):
    def test_akcia_prepnuta_na_sekundarnu(self):
        flag = wc.action_flag([0, 12, 15, 9, 11], [14, 12, 15, 9, 11])
        self.assertIn("do Konverzií nejde", flag)

    def test_akcia_prestala_pocitat(self):
        self.assertEqual(wc.action_flag([0, 12, 15, 9, 11], [0, 12, 15, 9, 11]), "prestala počítať")

    def test_akcia_zacala_po_nulach(self):
        self.assertEqual(wc.action_flag([8, 0, 0, 0, 0], [8, 0, 0, 0, 0]), "začala po 4 týždňoch nuly")

    def test_riedka_akcia_bez_priznaku(self):
        # lead gen s jedným dopytom za pár týždňov: nula v poslednom týždni nie je výpadok
        self.assertEqual(wc.action_flag([0, 0, 0, 0, 1, 0], [0, 0, 0, 0, 1, 0]), "")
        self.assertEqual(wc.action_flag([0, 1, 0, 1, 1, 0], [0, 1, 0, 1, 1, 0]), "")

    def test_stale_sekundarna_bez_priznaku(self):
        self.assertEqual(wc.action_flag([0, 0, 0, 0], [154, 195, 230, 253]), "")


class KontrolaSuctu(unittest.TestCase):
    def test_v_tolerancii(self):
        self.assertIsNone(wc.sum_gap(68.4, 68.4))
        self.assertIsNone(wc.sum_gap(100.3, 100.0))
        self.assertIsNone(wc.sum_gap(0, 0))

    def test_rozdiel_sa_ohlasi(self):
        self.assertAlmostEqual(wc.sum_gap(90, 100), -0.1)
        self.assertEqual(wc.sum_gap(3, 0), float("inf"))


if __name__ == "__main__":
    unittest.main()

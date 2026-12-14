"""Regresný test: stupeň nálezu CONV_DROP podľa Poissonovho testu (bez API)."""
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import daily_check as dc  # noqa: E402
import stat_models  # noqa: E402

DAY = date(2026, 12, 13)


def series(weeks: list[float]) -> dict[date, float]:
    """Týždenné súčty od najnovšieho týždňa dozadu, celý súčet v prvom dni týždňa."""
    return {DAY - timedelta(days=7 * i): total for i, total in enumerate(weeks)}


class PoissonTest(unittest.TestCase):
    def test_cdf(self):
        self.assertAlmostEqual(stat_models.poisson_cdf(1, 4), 0.0916, places=4)   # e^-4 × (1 + 4)
        self.assertAlmostEqual(stat_models.poisson_cdf(0, 3), 0.0498, places=4)
        self.assertEqual(stat_models.poisson_cdf(5, 0), 1.0)

    def test_zlomkove_konverzie_lezia_medzi_celymi(self):
        lo, hi = stat_models.poisson_cdf(1, 4), stat_models.poisson_cdf(2, 4)
        self.assertTrue(lo < stat_models.poisson_cdf(1.5, 4) < hi)

    def test_bez_ocakavania(self):
        self.assertIsNone(stat_models.count_drop_p(0, 0))


class ConvDropChanceTest(unittest.TestCase):
    def test_maly_zaklad_je_v_ramci_nahody(self):
        # 4 → 1 pri rovnakej útrate: očakávané 4, náhodou asi v 9 % týždňov, teda nie KRITICKÉ
        expected, p = dc.conv_drop_chance(series([1, 4, 4, 4, 4]), series([100] * 5), DAY)
        self.assertAlmostEqual(expected, 4.0)
        self.assertGreater(p, 0.05)

    def test_velky_zaklad_je_mimo_nahody(self):
        expected, p = dc.conv_drop_chance(series([8, 20, 20, 20, 20]), series([100] * 5), DAY)
        self.assertAlmostEqual(expected, 20.0)
        self.assertLess(p, 0.01)

    def test_ocakavanie_sa_riadi_utratou(self):
        # polovičná útrata = polovičné očakávanie (konverzie na euro zo súčtov 4 týždňov)
        expected, _ = dc.conv_drop_chance(series([2, 10, 10, 10, 10]), series([50, 100, 100, 100, 100]), DAY)
        self.assertAlmostEqual(expected, 5.0)

    def test_jeden_silny_tyzden_nie_je_zaklad(self):
        # predošlý týždeň 14, ale priemer 4 týždňov 8: pokles na 5 sa meria oproti 8, nie 14
        expected, p = dc.conv_drop_chance(series([5, 14, 6, 6, 6]), series([100] * 5), DAY)
        self.assertAlmostEqual(expected, 8.0)
        self.assertGreater(p, 0.05)

    def test_zaklad_bez_konverzii(self):
        self.assertEqual(dc.conv_drop_chance(series([0, 0, 0, 0, 0]), series([100] * 5), DAY), (None, None))

    def test_zaklad_bez_utraty_berie_priemer_tyzdna(self):
        expected, _ = dc.conv_drop_chance(series([0, 8, 8, 8, 8]), {}, DAY)
        self.assertAlmostEqual(expected, 8.0)


if __name__ == "__main__":
    unittest.main()

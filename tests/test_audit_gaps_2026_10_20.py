"""Regresné testy k auditu (20. 10. 2026).

1. budget_advisor.py: konverzné okno oproti oneskoreniu konverzií (window_tail).
2. quality_score.py, časť 5b: mobil oproti počítaču s testom náhody (device_gap).
3. budget_advisor.py: učenie dlhšie, než by malo (cycle_days, learning_check).
Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import budget_advisor as ba  # noqa: E402
import quality_score as qs  # noqa: E402


class WindowTail(unittest.TestCase):
    def test_long_cycle_hits_end_of_30_day_window(self):
        # B2B dopyt: 20 z 80 konverzií príde 21–30 dní po kliku → okno 30 dní odrezáva.
        lag = {1: 30, 7: 15, 14: 10, 21: 5, 30: 20}
        self.assertAlmostEqual(ba.window_tail(lag, 30), 0.25)

    def test_eshop_short_lag_is_fine(self):
        lag = {1: 864.7, 2: 43.0, 3: 30.5, 4: 21.7, 21: 10, 30: 4}        # e-shop, objednávky
        self.assertLess(ba.window_tail(lag, 30), ba.WINDOW_TAIL)

    def test_short_window(self):
        # Okno 7 dní: posledná tretina = košíky 5–6 a 6–7 dní.
        self.assertAlmostEqual(ba.window_tail({1: 20, 5: 3, 6: 4, 7: 3}, 7), 7 / 30)

    def test_too_few_conversions(self):
        self.assertIsNone(ba.window_tail({1: 10, 30: 10}, 30))
        self.assertIsNone(ba.window_tail({1: 50}, 0))


class Learning(unittest.TestCase):
    def test_cycle_from_curve(self):
        # Polovica konverzií do 1 dňa (stred 0,5), polovica 1–2 dni (stred 1,5) → priemer 1,0.
        self.assertAlmostEqual(ba.cycle_days([(1, 0.5), (2, 1.0)]), 1.0)
        self.assertGreater(ba.cycle_days([(1, 0.2), (14, 0.6), (30, 1.0)]), 10)
        self.assertIsNone(ba.cycle_days([]))

    def test_eshop_learns_fast(self):
        # 5 konverzií denne, cyklus 2 dni: očakávané min(10, 6) = 6 dní; 20 dní učenia = prekročené.
        lc = ba.learning_check(5.0, 2.0, date(2026, 9, 30), date(2026, 10, 20))
        self.assertAlmostEqual(lc["expected"], 6.0)
        self.assertTrue(lc["overdue"])

    def test_lead_gen_long_learning_is_expected(self):
        # 10 konverzií mesačne, cyklus 14 dní: 3 cykly = 42 dní; 30 dní učenia je v poriadku.
        lc = ba.learning_check(10 / 30, 14.0, date(2026, 9, 20), date(2026, 10, 20))
        self.assertAlmostEqual(lc["expected"], 42.0)
        self.assertFalse(lc["overdue"])

    def test_min_days(self):
        self.assertFalse(ba.learning_check(50.0, 1.0, date(2026, 10, 10), date(2026, 10, 20))["overdue"])

    def test_unknown(self):
        self.assertIsNone(ba.learning_check(5.0, None, date(2026, 10, 1), date(2026, 10, 20)))
        self.assertIsNone(ba.learning_check(5.0, 2.0, None, date(2026, 10, 20)))

    def test_target_change_does_not_restart_learning(self):
        # Stratégia zmenená 1. 10., cieľ upravený 15. 10. a rozpočet 18. 10.: učenie beží od 1. 10. Cieľ, strop ani
        # rozpočet stav „Učenie“ podľa Googlu nespúšťajú, takže začiatok neposúvajú a dlhé učenie neskryjú.
        rows = [{"event_id": "a", "paka": "strategia", "kampan_id": "1", "cas": "2026-10-01 09:00:00"},
                {"event_id": "b", "paka": "troas", "kampan_id": "1", "cas": "2026-10-15 09:00:00"},
                {"event_id": "c", "paka": "max_cpc", "kampan_id": "1", "cas": "2026-10-16 09:00:00"},
                {"event_id": "d", "paka": "rozpocet", "kampan_id": "1", "cas": "2026-10-18 09:00:00"},
                {"event_id": "e", "paka": "tcpa", "kampan_id": "2", "cas": "2026-10-10 09:00:00"}]
        changes = ba.last_changes("x", ba.LEARNING_LEVERS, rows)
        self.assertEqual(changes["1"], (date(2026, 10, 1), ["strategia"]))
        self.assertNotIn("2", changes)   # len zmena cieľa: začiatok učenia sa berie zo začiatku archívu
        self.assertTrue(ba.learning_check(5.0, 2.0, changes["1"][0], date(2026, 10, 21))["overdue"])
        for lever in ("troas", "tcpa", "max_cpc", "tis", "rozpocet"):
            self.assertNotIn(lever, ba.LEARNING_LEVERS)


def dev(clicks, conv):
    return {"clicks": clicks, "conv": conv}


class DeviceGap(unittest.TestCase):
    def test_mobile_far_worse(self):
        g = qs.device_gap(dev(1000, 40), dev(2000, 30))          # 4 % oproti 1,5 %
        self.assertEqual(g["state"], "❌")
        self.assertAlmostEqual(g["ratio"], 0.375)

    def test_small_difference_is_noise(self):
        g = qs.device_gap(dev(200, 6), dev(300, 5))               # 3 % oproti 1,7 %, málo konverzií
        self.assertEqual(g["state"], "v rámci náhody")

    def test_few_conversions(self):
        # 2 konverzie na počítači, 0 na mobile; z by vyšlo „mimo náhody“.
        self.assertEqual(qs.device_gap(dev(109, 2), dev(377, 0))["state"], "málo konverzií")

    def test_similar_rates(self):
        self.assertEqual(qs.device_gap(dev(1000, 30), dev(1500, 40))["state"], "✅")

    def test_thin_or_no_desktop_conversions(self):
        self.assertIsNone(qs.device_gap(dev(50, 3), dev(500, 5)))
        self.assertIsNone(qs.device_gap(dev(500, 0), dev(500, 5)))


if __name__ == "__main__":
    unittest.main()

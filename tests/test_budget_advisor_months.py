"""Regresný test: časť 4c budget_advisor.py – hraničný ROAS / CPA účtu po mesiacoch (bez API)."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import budget_advisor as ba  # noqa: E402


def p(cost_day, gain_day):
    return {"cost_day": cost_day, "gain_day": gain_day}


class MarginalStepTest(unittest.TestCase):
    def test_klesajuce_vynosy_zo_suctov(self):
        # Útrata 100 → 200 denne, hodnota 500 → 630: euro navyše prinieslo 130 %, hoci priemer je 315 %.
        s = ba.marginal_step(p(100, 500), p(200, 630), True, None, band=0.2)
        self.assertEqual(s["kind"], "up")
        self.assertAlmostEqual(s["marginal"], 1.30)
        # kolísanie 20 % z 500 = ±100 hodnoty: (130 ± 100) / 100
        self.assertAlmostEqual(s["low"], 0.30)
        self.assertAlmostEqual(s["high"], 2.30)

    def test_maly_pohyb_utraty_je_sum(self):
        s = ba.marginal_step(p(100, 500), p(110, 700), True, None, band=0.2)
        self.assertEqual(s["kind"], "noise")
        self.assertIsNone(s["marginal"])

    def test_hodnota_rastie_viac_nez_vysvetli_utrata(self):
        s = ba.marginal_step(p(100, 1000), p(120, 1600), True, None, band=0.5)
        self.assertEqual(s["kind"], "other_up")

    def test_viac_utraty_hodnota_v_pasme(self):
        s = ba.marginal_step(p(100, 500), p(130, 480), True, None, band=0.2)
        self.assertEqual(s["kind"], "flat")
        s = ba.marginal_step(p(100, 500), p(130, 300), True, None, band=0.2)
        self.assertEqual(s["kind"], "up_loss")

    def test_cpa_hranicna_cena_a_pasmo_s_nulou(self):
        # 20 → 40 denne, konverzie 1,0 → 1,5: konverzia navyše za 40 (priemer predtým 20).
        s = ba.marginal_step(p(20, 1.0), p(40, 1.5), False, None, band=0.2)
        self.assertEqual(s["kind"], "up")
        self.assertAlmostEqual(s["marginal"], 40.0)
        self.assertAlmostEqual(s["low"], 20 / 0.7)
        self.assertAlmostEqual(s["high"], 20 / 0.3)
        wide = ba.marginal_step(p(20, 1.0), p(40, 1.5), False, None, band=0.6)
        self.assertIsNone(wide["low"])                     # kolísanie pripúšťa nulu konverzií navyše

    def test_hranicna_marza_bez_marze(self):
        s = ba.marginal_step(p(100, 500), p(200, 630), True, {"margin": None, "vat": 1.23}, band=None)
        self.assertAlmostEqual(s["breakeven_margin"], 1.23 * 100 / 130)
        self.assertIn("peniaze navyše priniesli 130 %, na nule pri marži 95 %", ba.step_text(s, True))
        s = ba.marginal_step(p(100, 500), p(200, 560), True, {"margin": None, "vat": 1.0}, band=None)
        self.assertIn("stratové pri akejkoľvek marži", ba.step_text(s, True))


class NoiseAndMonthsTest(unittest.TestCase):
    def test_pasmo_len_z_mesiacov_s_rovnakou_utratou(self):
        pairs = [(p(100, 500), p(105, 600)), (p(100, 500), p(100, 450)), (p(100, 500), p(95, 500)),
                 (p(100, 500), p(100, 700)), (p(100, 500), p(300, 300))]   # posledná dvojica (útrata 3×) sa nepočíta
        self.assertIsNone(ba.month_noise_band(pairs[:3]))                    # pod 4 dvojicami
        # pohyby ROAS 5 %, 10 %, 14 % a 40 %; 80. percentil (najbližšie poradie z 4) = 14 %
        self.assertAlmostEqual(ba.month_noise_band(pairs), 0.8 / 5.6)

    def test_mesiace_denne_priemery_a_vlani(self):
        months = {"2025-02": {"cost": 2800, "conv": 0, "value": 14000},
                  "2026-01": {"cost": 3100, "conv": 0, "value": 15500},
                  "2026-02": {"cost": 5600, "conv": 0, "value": 19600}}
        rows, band = ba.monthly_marginal(months, date(2026, 1, 1), date(2026, 2, 1), True,
                                         {"margin": 0.5, "vat": 1.0})
        self.assertIsNone(band)
        jan, feb = rows
        self.assertAlmostEqual(jan["cost_day"], 100.0)
        self.assertAlmostEqual(feb["cost_day"], 200.0)       # február má 28 dní, denný priemer to vyrovná
        self.assertAlmostEqual(feb["vs_prev"]["marginal"], (700 - 500) / 100)
        self.assertAlmostEqual(feb["vs_year"]["marginal"], (700 - 500) / 100)
        # zisk po reklame denne: 700 × 0,5 − 200 = 150, pred 500 × 0,5 − 100 = 150 → zmena 0
        self.assertAlmostEqual(feb["vs_prev"]["d_profit_day"], 0.0)

    def test_nedobehnuty_mesiac_sa_dorovna(self):
        months = {"2026-11": {"cost": 3000, "conv": 0, "value": 9000}}
        rows, _ = ba.monthly_marginal(months, date(2026, 11, 1), date(2026, 11, 1), True, None, {"2026-11": 0.9})
        self.assertAlmostEqual(rows[0]["gain"], 10000.0)

    def test_posun_mesiacov(self):
        self.assertEqual(ba.add_months(date(2026, 1, 1), -1), date(2025, 12, 1))
        self.assertEqual(ba.add_months(date(2026, 12, 1), 1), date(2027, 1, 1))
        self.assertEqual(ba.add_months(date(2026, 3, 1), -12), date(2025, 3, 1))


if __name__ == "__main__":
    unittest.main()

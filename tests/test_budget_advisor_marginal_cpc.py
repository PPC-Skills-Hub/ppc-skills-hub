"""Regresný test: hraničné CPC bežiacej kampane v časti 1c budget_advisor.py (bez API)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import budget_advisor as ba  # noqa: E402


class MarginalCpcTest(unittest.TestCase):
    def test_eshop_zo_suctov(self):
        # 1000 klikov, 40 konverzií, hodnota 4920 s DPH 1,23, marža 50 %: 4920 / 1,23 × 0,5 / 1000 = 2,00
        m = ba.marginal_cpc(1000, 40, 4920.0, True, 0.5, 1.23, None)
        self.assertAlmostEqual(m["cpc"], 2.0)
        self.assertIsNone(m["low"])                       # od 30 konverzií bez intervalu
        self.assertEqual(m["kind"], "bod zvratu")

    def test_pod_prahom_ma_interval(self):
        m = ba.marginal_cpc(1000, 16, 1600.0, True, 0.5, 1.0, None)
        self.assertAlmostEqual(m["cpc"], 0.8)
        self.assertLess(m["low"], m["cpc"])
        self.assertGreater(m["high"], m["cpc"])
        self.assertAlmostEqual(m["high"], 50.0 * (16 + 1.96 * 4) / 1000)

    def test_malo_konverzii_nie_je_cena_nula(self):
        m = ba.marginal_cpc(800, 2, 300.0, True, 0.5, 1.0, None)
        self.assertIsNone(m["cpc"])
        self.assertIn("málo dát", ba.marginal_cpc_cell(m))

    def test_lead_gen_z_cielovej_ceny(self):
        # cieľ 60 za dopyt, 30 dopytov z 600 klikov: 60 × 0,05 = 3,00
        m = ba.marginal_cpc(600, 30, 0.0, False, None, 1.0, 60.0)
        self.assertAlmostEqual(m["cpc"], 3.0)

    def test_bez_marze_alebo_ciela_sa_nerata(self):
        self.assertIsNone(ba.marginal_cpc(1000, 40, 4000.0, True, None, 1.0, None))
        self.assertIsNone(ba.marginal_cpc(1000, 40, 0.0, False, None, 1.0, None))
        self.assertIsNone(ba.marginal_cpc(0, 0, 0.0, True, 0.5, 1.0, None))
        self.assertEqual(ba.marginal_cpc_cell(None), "—")

    def test_strop_nad_hranicnym_cpc(self):
        sure = {"cpc": 2.0, "low": None, "high": None, "kind": "bod zvratu"}
        self.assertIn("nad hraničným CPC", ba.cap_vs_marginal(3.0, sure))
        self.assertEqual(ba.cap_vs_marginal(1.5, sure), "")
        # pri málo konverziách rozhoduje horná hranica intervalu, nie bod
        unsure = {"cpc": 2.0, "low": 1.0, "high": 3.5, "kind": "bod zvratu"}
        self.assertEqual(ba.cap_vs_marginal(3.0, unsure), "")
        self.assertEqual(ba.cap_vs_marginal(None, sure), "")


if __name__ == "__main__":
    unittest.main()

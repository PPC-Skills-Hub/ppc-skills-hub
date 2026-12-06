"""Regresné testy k auditu (20. 10. 2026).

1. scripts/budget_advisor.py, časť 1c: strop CPC oproti priemernému CPC za 90 dní a pásmu 2–4×
   z references/bidding-tactics.md.
2. scripts/performance_drivers.py: rozklad zmeny ROAS / ceny za konverziu na CPC, mieru konverzie a hodnotu
   konverzie, náhoda pri miere konverzie a účinok mixu kampaní.
Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import budget_advisor as ba  # noqa: E402
import performance_drivers as pd  # noqa: E402


def campaign(strategy="TARGET_ROAS", cap=None, channel="SEARCH", **kw):
    return {"name": "x", "channel": channel, "strategy": strategy, "cap": cap, "system_status": "", **kw}


class CapCheck(unittest.TestCase):
    def test_percentile_style_cap_is_too_tight(self):
        # Strop podľa promptu (80. percentil denných CPC) vyjde okolo 1,1× priemeru: škrtí.
        r = ba.cap_check(campaign(cap=0.45), 400.0, 1000)       # priemer 0,40
        self.assertEqual(r["state"], "PRÍLIŠ TESNÝ")
        self.assertAlmostEqual(r["ratio"], 1.125)
        self.assertIn("0,80–1,60", r["text"])                    # pásmo 2–4× priemeru

    def test_bands(self):
        # priemer 0,50: 1,4× / 1,6× / 2× / 3× / 4,2×
        states = {cap: ba.cap_check(campaign(cap=cap), 100.0, 200)["state"] for cap in (0.7, 0.8, 1.0, 1.5, 2.1)}
        self.assertEqual(states, {0.7: "PRÍLIŠ TESNÝ", 0.8: "TESNÝ", 1.0: "V PÁSME", 1.5: "V PÁSME",
                                  2.1: "BEZ ÚČINKU"})

    def test_no_cap_on_troas_suggests_hygiene_via_portfolio(self):
        r = ba.cap_check(campaign(), 100.0, 200)                 # priemer 0,50
        self.assertEqual(r["state"], "BEZ STROPU")
        self.assertIn("1,50", r["text"])
        self.assertIn("portfóliovú", r["text"])

    def test_max_clicks_without_cap_is_missing(self):
        self.assertEqual(ba.cap_check(campaign("TARGET_SPEND"), 100.0, 200)["state"], "CHÝBA")
        self.assertEqual(ba.cap_check(campaign("TARGET_IMPRESSION_SHARE"), 100.0, 200)["state"], "CHÝBA")

    def test_max_clicks_low_ratio_is_by_design(self):
        r = ba.cap_check(campaign("TARGET_SPEND", cap=0.6, system_status="LIMITED_BY_CPC_BID_CEILING"), 100.0, 200)
        self.assertEqual(r["state"], "ZÁMER")
        self.assertIn("brzdí", r["text"])

    def test_skipped_and_thin(self):
        self.assertIsNone(ba.cap_check(campaign(channel="PERFORMANCE_MAX"), 100.0, 200))
        self.assertIsNone(ba.cap_check(campaign("MANUAL_CPC", cap=1.0), 100.0, 200))
        self.assertEqual(ba.cap_check(campaign(cap=1.0), 30.0, 60)["state"], "MÁLO KLIKOV")
        # Itpodpora 10/2026: Max. kliknutia s pár klikmi = zámer, nie „málo klikov“.
        self.assertEqual(ba.cap_check(campaign("TARGET_SPEND", cap=3.5), 167.0, 52)["state"], "ZÁMER")
        self.assertEqual(ba.cap_check(campaign("TARGET_SPEND", cap=5.0), 100.0, 200)["state"], "BEZ ÚČINKU")


def window(cost, clicks, conv, value=0.0):
    return {"cost": cost, "clicks": clicks, "conv": conv, "value": value}


class Decompose(unittest.TestCase):
    def test_roas_effects_multiply_to_total(self):
        before, after = window(1000, 2000, 40, 4000), window(1100, 2000, 34, 3500)
        d = pd.decompose(before, after, True)
        roas_ratio = (3500 / 1100) / (4000 / 1000)
        self.assertAlmostEqual(d["total"], roas_ratio)
        self.assertAlmostEqual(math.prod(d["effects"].values()), roas_ratio)
        self.assertAlmostEqual(d["ratios"]["cpc"], 1.1)
        self.assertAlmostEqual(d["effects"]["cpc"], 1 / 1.1)     # vyššie CPC znižuje ROAS
        self.assertEqual(d["main"], "cr")                          # CR −15 % je väčšie než CPC +10 %

    def test_cpa_direction(self):
        d = pd.decompose(window(500, 1000, 50), window(600, 1000, 50), False)
        self.assertAlmostEqual(d["total"], 1.2)                    # cena za konverziu +20 %
        self.assertAlmostEqual(d["effects"]["cpc"], 1.2)
        self.assertAlmostEqual(d["effects"]["cr"], 1.0)
        self.assertEqual(d["main"], "cpc")
        self.assertNotIn("aov", d["effects"])

    def test_no_conversions(self):
        self.assertIsNone(pd.decompose(window(100, 200, 0, 0), window(100, 200, 5, 500), True))

    def test_conclusion_says_cpc_is_not_the_cause(self):
        d = pd.decompose(window(1000, 2000, 40, 4000), window(1000, 2000, 30, 3000), True)
        text = pd.conclusion(d, pd.cr_z(window(1000, 2000, 40), window(1000, 2000, 30)), True, True)
        self.assertIn("CPC nie je hlavná príčina", text)
        self.assertIn("v rámci náhody", text)                      # 40 → 30 konverzií pri rovnakých klikoch


class Noise(unittest.TestCase):
    def test_small_drop_is_noise_big_drop_is_not(self):
        self.assertLess(abs(pd.cr_z(window(0, 2000, 40), window(0, 2000, 30))), pd.Z_LIMIT)
        self.assertGreater(abs(pd.cr_z(window(0, 2000, 200), window(0, 2000, 140))), pd.Z_LIMIT)

    def test_same_rate_is_zero(self):
        self.assertAlmostEqual(pd.cr_z(window(0, 1000, 20), window(0, 2000, 40)), 0.0)


class Mix(unittest.TestCase):
    def test_shift_to_expensive_campaign(self):
        # CPC v kampaniach sa nezmenilo; kliky sa presunuli do drahšej kampane → celé zdraženie je mix.
        cheap = (window(100, 200, 0), window(50, 100, 0))          # 0,50 za klik
        dear = (window(200, 100, 0), window(400, 200, 0))          # 2,00 za klik
        self.assertAlmostEqual(pd.fixed_mix([cheap, dear], "cost", "clicks"), 1.0)
        account = (450 / 300) / (300 / 300)
        self.assertAlmostEqual(account, 1.5)

    def test_matured(self):
        m = pd.matured(window(100, 10, 9, 900), 0.9, 0.75)
        self.assertAlmostEqual(m["conv"], 10)
        self.assertAlmostEqual(m["value"], 1200)


if __name__ == "__main__":
    unittest.main()

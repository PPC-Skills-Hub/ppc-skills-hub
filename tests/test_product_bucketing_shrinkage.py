"""Regresné testy k Empirical Bayes ROAS v scripts/product_bucketing.py (21. 10. 2026).

Produkt s pár predajmi nemá spadnúť do SILVER len preto, že mal náhodou nízky ROAS. Gamma–Poisson: konverzie na
euro sa stiahnu k priemeru tým viac, čím menej má produkt nákladov; hodnota objednávky ostáva produktu vlastná.
Predvolene vypnuté (params["shrinkage"]). Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import product_bucketing as pb  # noqa: E402

P = {"min_clicks": 50, "platinum_min": 2, "platinum_max": 50, "platinum_value_share": 0.5, "platinum_min_sales": 1,
     "min_sellers": 3, "min_conv_month_campaign": 30}


def e(clicks, cost, conv, value):
    return [clicks, cost, conv, value, set()]


def account():
    """9 bežných produktov s ROAS 3,4–5,0 a veľa dátami, 4 skutočne slabé (ROAS 2,0–2,3, tiež veľa dát),
    1 malý s 2 objednávkami a náhodne najnižším ROAS 1,33 a 14 drobných bez konverzie (stiahnu medián nákladov)."""
    agg = {f"tiny{i}": e(20, 10.0, 0.0, 0.0) for i in range(14)}
    for i, r in enumerate([5.0, 4.8, 4.6, 4.4, 4.2, 4.0, 3.8, 3.6, 3.4]):
        agg[f"p{i}"] = e(1000, 1000.0, r * 10, r * 1000)
    for i, r in enumerate([2.3, 2.2, 2.1, 2.0]):
        agg[f"weak{i}"] = e(1000, 1000.0, r * 10, r * 1000)
    agg["small"] = e(150, 150.0, 2.0, 200.0)
    return agg


class Shrinkage(unittest.TestCase):
    def test_small_entity_pulled_to_mean(self):
        eb, prior = pb.shrunk_roas(account())
        self.assertIsNotNone(prior["beta"])
        self.assertGreater(eb["small"], 3.0)                        # surový ROAS 1,33 z dvoch objednávok
        self.assertLess(abs(eb["p0"] - 5.0), abs(eb["small"] - 200 / 150))   # veľa dát: bližšie k vlastnému

    def test_small_leaves_silver_weak_stay(self):
        agg = account()
        raw, _ = pb.classify(agg, set(), P)
        eb, info = pb.classify(agg, set(), dict(P, shrinkage=True))
        self.assertIn("shrinkage", info)
        self.assertEqual(raw["small"], "SILVER")                     # bez stiahnutia stačí náhoda
        self.assertNotEqual(eb["small"], "SILVER")
        for k in ("weak0", "weak1", "weak2", "weak3"):               # slabé s veľa dátami ostávajú SILVER
            self.assertEqual(eb[k], "SILVER")

    def test_no_real_differences_means_no_roas_silver(self):
        agg = {f"p{i}": e(100, 100.0, 4.0, 400.0 + i) for i in range(8)}
        agg["zero"] = e(100, 120.0, 0.0, 0.0)
        _, prior = pb.shrunk_roas(agg)
        self.assertIsNone(prior["beta"])
        out, info = pb.classify(agg, set(), dict(P, shrinkage=True))
        self.assertIsNone(info["roas_q1"])
        self.assertEqual([k for k, b in out.items() if b == "SILVER"], ["zero"])   # len nula konverzií

    def test_default_off_keeps_old_behaviour(self):
        agg = account()
        a, ia = pb.classify(agg, set(), P)
        b, _ = pb.classify(agg, set(), dict(P, shrinkage=False))
        self.assertEqual(a, b)
        self.assertNotIn("shrinkage", ia)

    def test_platinum_unchanged(self):
        agg = account()
        raw, _ = pb.classify(agg, set(), P)
        eb, _ = pb.classify(agg, set(), dict(P, shrinkage=True))
        self.assertEqual({k for k, v in raw.items() if v == "PLATINUM"}, {k for k, v in eb.items() if v == "PLATINUM"})


if __name__ == "__main__":
    unittest.main()

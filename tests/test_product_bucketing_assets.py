"""Regresné testy k scripts/product_bucketing.py (buckety, Spearman, kľúč modelu) a scripts/asset_coverage.py
(verdikty pokrytia assetov, dostupnosť podľa úrovne). Doplnené po audite nástroja 20. 10. 2026.

Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import asset_coverage as ac  # noqa: E402
import product_bucketing as pb  # noqa: E402

P = {"platinum_min": 1, "platinum_max": 3, "platinum_value_share": 0.5, "platinum_min_sales": 2, "min_clicks": 20}


class Buckets(unittest.TestCase):
    def test_classify(self):
        # entita: [kliky, náklady, konverzie, hodnota, položky]
        agg = {"tahun": [300, 100.0, 10.0, 1000.0, {"a"}],      # nesie väčšinu hodnoty → PLATINUM
               "dobry": [80, 30.0, 3.0, 300.0, {"b"}],         # predáva s dobrým ROAS → GOLD
               "zrut": [200, 90.0, 0.0, 0.0, {"c"}],           # nad mediánom nákladov, bez konverzie → SILVER
               "malo": [5, 2.0, 0.0, 0.0, {"d"}],              # málo klikov → GOLD (ešte nerozhodnuté)
               "nic": [0, 0.0, 0.0, 0.0, {"e"}]}               # bez klikov → BRONZE
        out, info = pb.classify(agg, {"bez_dat"}, P)
        self.assertEqual(out["tahun"], "PLATINUM")
        self.assertEqual(out["dobry"], "GOLD")
        self.assertEqual(out["zrut"], "SILVER")
        self.assertEqual(out["malo"], "GOLD")
        self.assertEqual(out["nic"], "BRONZE")
        self.assertEqual(out["bez_dat"], "BRONZE")              # produkt z katalógu bez výkonu
        self.assertAlmostEqual(info["platinum_value_share"], 1000 / 1300)

    def test_platinum_needs_min_sales(self):
        agg = {"jedna": [100, 10.0, 1.0, 500.0, {"a"}], "dve": [100, 10.0, 2.0, 400.0, {"b"}]}
        out, _ = pb.classify(agg, set(), P)
        self.assertNotEqual(out["jedna"], "PLATINUM")           # 1 predaj < platinum_min_sales
        self.assertEqual(out["dve"], "PLATINUM")

    def test_bucket_sums_new_entities(self):
        agg = {"a": [10, 5.0, 1.0, 50.0, set()], "b": [4, 2.0, 0.0, 0.0, set()]}
        s = pb.bucket_sums(agg, {"a": "GOLD"})
        self.assertEqual(s["GOLD"][:2], [1, 10])
        self.assertEqual(s["NOVÉ"][:2], [1, 4])                 # entita bez bucketu z tréningového obdobia

    def test_aggregate_window(self):
        rows = {("x", date(2026, 10, 1)): [0, 5, 2.0, 1.0, 10.0], ("x", date(2026, 9, 1)): [0, 99, 9.0, 9.0, 99.0]}
        agg = pb.aggregate(rows, lambda i: i, date(2026, 9, 15), date(2026, 10, 15))
        self.assertEqual(agg["x"][:4], [5, 2.0, 1.0, 10.0])


class Spearman(unittest.TestCase):
    def test_perfect_and_ties(self):
        self.assertAlmostEqual(pb.spearman([1, 2, 3, 4, 5], [10, 20, 30, 40, 50]), 1.0)
        self.assertAlmostEqual(pb.spearman([1, 2, 3, 4, 5], [5, 4, 3, 2, 1]), -1.0)
        self.assertIsNone(pb.spearman([1, 2, 3, 4], [1, 2, 3, 4]))           # menej než 5 párov
        self.assertIsNone(pb.spearman([0, 0, 0, 0, 0], [1, 2, 3, 4, 5]))     # nulový rozptyl
        r = pb.spearman([0, 0, 0, 1, 2], [0, 0, 1, 1, 2])                    # zhodné hodnoty = priemerné poradie
        self.assertTrue(0 < r < 1)


class ModelKey(unittest.TestCase):
    def test_model_cut(self):
        key = pb.make_key_fn("model", {"1": "Lumex LumaDrive E | séria 4", "2": "lumex lumadrive e, 2. generácia"},
                             {}, None)
        self.assertEqual(key("1"), key("2"))
        self.assertEqual(key("bez_titulku"), "bez_titulku")
        cut = pb.make_key_fn("model", {"3": "Žiarovky Isoline 60x120 biela"}, {}, r"\s\d+x\d+")
        self.assertEqual(cut("3"), "žiarovky isoline")


class AssetCoverage(unittest.TestCase):
    def test_verdict_thresholds(self):
        self.assertEqual(ac.verdict("SITELINK", 6), "✅")
        self.assertEqual(ac.verdict("SITELINK", 3), "⚠️")
        self.assertEqual(ac.verdict("SITELINK", 1), "❌")                    # povinný, pod 2 sa nezobrazí
        self.assertEqual(ac.verdict("PROMOTION", 0), "—")                   # voliteľný

    def test_narrowest_level_wins_for_callouts(self):
        self.assertEqual(ac.available("CALLOUT", {1, 2}, {3}, set()), {3})   # kampaň prebije účet
        self.assertEqual(ac.available("CALLOUT", {1, 2}, set(), set()), {1, 2})
        self.assertEqual(ac.available("SITELINK", {1}, {2}, {3}), {1, 2, 3})  # odkazy sa sčítajú

    def test_span(self):
        self.assertEqual(ac.span([3, 3]), "3")
        self.assertEqual(ac.span([0, 6, 2]), "0–6")


if __name__ == "__main__":
    unittest.main()

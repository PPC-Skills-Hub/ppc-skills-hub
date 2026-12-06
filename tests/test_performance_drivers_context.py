"""Regresné testy k sekcii „Týždeň v kontexte“ v scripts/performance_drivers.py (--context, 20. 11. 2026).
Bez API a bez zápisov."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import performance_drivers as pdr  # noqa: E402


def m(cost, clicks, conv, value=0.0):
    return {"cost": cost, "clicks": clicks, "conv": conv, "value": value}


class Context(unittest.TestCase):
    def test_average_of_sums_and_ratio_of_sums(self):
        # 4 týždne spolu: 400 € / 40 konverzií → priemer 100 € a 10 konverzií týždenne, cena 10 € (pomer súčtov)
        rows = pdr.context_rows(m(120, 300, 10), m(100, 250, 8), m(400, 1000, 40), 4, has_value=False)
        got = {r[0]: r[1:4] for r in rows}
        self.assertEqual(got["Náklady"], (120, 100, 100))
        self.assertEqual(got["Konverzie"], (10, 8, 10))
        self.assertEqual(got["Cena za konverziu"], (12, 12.5, 10))
        self.assertAlmostEqual(got["CPC"][2], 0.4)

    def test_roas_for_shop_and_missing_conversions(self):
        rows = pdr.context_rows(m(100, 200, 0, 0), m(100, 200, 5, 400), m(400, 800, 20, 2000), 4, has_value=True)
        got = {r[0]: r[1:4] for r in rows}
        self.assertEqual(got["ROAS"], (0.0, 4.0, 5.0))
        self.assertNotIn("Cena za konverziu", got)
        rows = pdr.context_rows(m(100, 200, 0), m(100, 200, 0), m(0, 0, 0), 4, has_value=False)
        self.assertEqual({r[0]: r[1:4] for r in rows}["Cena za konverziu"], (None, None, None))

    def test_brand_by_name_or_brand_parts(self):
        self.assertTrue(pdr.is_brand("s_conv_tis90_sk_brand", []))
        self.assertTrue(pdr.is_brand("Brand | Novostav", []))
        self.assertTrue(pdr.is_brand("SEA | Svetloshop – značka", ["svetloshop"]))
        self.assertFalse(pdr.is_brand("shop_conv_troas520_sk_ziarovky", ["svetloshop"]))
        # kontrola 20. 11. 2026, nález 6: negácie brandu nie sú brand
        for name in ("Search non-brand", "PMax bez brandu", "PMax brand excluded",
                     "s_conv_sk_nonbrand-bazar-notebooky_evergreen"):
            self.assertFalse(pdr.is_brand(name, []), name)


if __name__ == "__main__":
    unittest.main()

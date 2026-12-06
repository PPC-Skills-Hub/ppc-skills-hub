"""Regresné testy k scripts/shopping_query_product.py (párovanie položiek, titulky, iný model, alokácia nákladov).

Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import shopping_query_product as sq  # noqa: E402


class ItemMapping(unittest.TestCase):
    # ID z GA4 a Merchant Center overené na Svetloshop SK a notebookbazar 19. 10. 2026
    PRODUCTS = [{"offer_id": "40_PAR/ALO/9010", "title": "Vonkajší reflektor hliníkový", "product_type": "Reflektory > Vonkajšie"},
                {"offer_id": "10093459374419_51731511345491", "title": "Lenovo ThinkPad P15v Gen3", "product_type": "Notebooky"},
                {"offer_id": "X1", "title": "Soudal tmel 280 ml", "product_type": ""}]

    def setUp(self):
        self.index = sq.catalog_index(self.PRODUCTS)

    def test_variant_id_matches_product_prefix(self):            # Svetloshop: varianta v GA4, základ v MC
        self.assertEqual(sq.find_product("40_PAR/ALO/9010-240-NO-NO", "", self.index)["offer_id"], "40_PAR/ALO/9010")

    def test_shopify_prefix(self):                                # notebookbazar: shopify_ZZ_<produkt>_<varianta>
        p = sq.find_product("shopify_ZZ_10093459374419_51731511345491", "", self.index)
        self.assertEqual(p["title"], "Lenovo ThinkPad P15v Gen3")
        p = sq.find_product("Shopify_SK_51731511345491", "", self.index)  # len varianta
        self.assertEqual(p["title"], "Lenovo ThinkPad P15v Gen3")

    def test_title_fallback(self):
        self.assertEqual(sq.find_product("neznáme", "Soudal tmel 280 ml", self.index)["offer_id"], "X1")
        self.assertIsNone(sq.find_product("neznáme", "iný produkt", self.index))


class Queries(unittest.TestCase):
    def test_brand(self):
        self.assertTrue(sq.is_brand("notebook bazar notebooky", ["notebookbazar"]))
        self.assertFalse(sq.is_brand("použite notebooky", ["notebookbazar"]))

    def test_missing_title_words_with_inflection(self):
        title = "Rolovacia záhradná brána SVETLOSHOP ROLLO | bežné farby"
        self.assertEqual(sq.missing_title_words("záhradné brány", title), [])          # skloňovanie sedí
        self.assertEqual(sq.missing_title_words("zahradne dvere", title), ["dvere"])   # „dvere“ v titulku nie je
        self.assertEqual(sq.missing_title_words("zahradne brany cena", title), [])     # všeobecné slovo sa ignoruje
        self.assertTrue(sq.same_word("peny", "pena"))
        self.assertFalse(sq.same_word("5530", "5520"))

    def test_basket_purchase_is_not_title_candidate(self):
        # Svetloshop SK 10/2026: dopyt „reflektory“ predal aj PUR penu v tom istom košíku
        pena = "12x Soudal SOUDAFOAM GUN PROFESSIONAL - profesionálna PUR pena"
        self.assertFalse(sq.related("reflektory", pena))
        self.assertEqual(sq.missing_title_words("reflektory", pena), [])
        lumex = "Záhradná brána LUMEX Lumina | prelis M | orech"
        self.assertEqual(sq.missing_title_words("sekčné záhradné brány lumex", lumex), ["sekcne"])

    def test_other_model_is_not_title_candidate(self):
        # notebookbazar 10/2026: „dell precision 5530“ predal Dell Latitude 7440 — do titulku Latitude nepatrí
        self.assertEqual(sq.missing_title_words("dell precision 5530", "Dell Latitude 7440 i7, 32GB/512GB"), [])

    def test_other_model(self):
        # notebookbazar 10/2026: „dell precision 5530“ predal Lenovo ThinkPad P15v
        self.assertEqual(sq.other_model("dell precision 5530", "Lenovo ThinkPad P15v Gen3 i7, 32GB/512GB"), ["5530"])
        self.assertEqual(sq.other_model("thinkpad p15v", "Lenovo ThinkPad P15v Gen3 i7"), [])
        self.assertEqual(sq.other_model("použite notebooky", "Lenovo ThinkPad P15v"), [])

    def test_concentration(self):
        c = sq.concentration([100] + [1] * 99)
        self.assertEqual(c["n1"], 1)
        self.assertAlmostEqual(c["top1"], 100 / 199)
        self.assertEqual(sq.concentration([])["pairs"], 0)


class Allocation(unittest.TestCase):
    def test_cost_split_by_sessions_and_reconciliation(self):
        pairs = [{"query": "a", "product": "p1", "sessions": 30, "revenue": 300.0},
                 {"query": "b", "product": "p1", "sessions": 10, "revenue": 0.0},
                 {"query": "c", "product": "p2", "sessions": 5, "revenue": 50.0}]
        checks = sq.allocate(pairs, {"p1": 40.0, "p2": 10.0, "p3": 50.0})
        self.assertAlmostEqual(pairs[0]["allocated_cost"], 30.0)
        self.assertAlmostEqual(pairs[0]["allocated_roas"], 10.0)
        self.assertAlmostEqual(pairs[1]["allocated_cost"], 10.0)
        self.assertEqual(pairs[1]["allocated_roas"], 0.0)
        self.assertTrue(checks["matches"])                      # Σ pridelené = náklady produktov s reláciami
        self.assertAlmostEqual(checks["coverage"], 0.5)         # p3 bez relácie v GA4
        self.assertEqual(checks["products_without_sessions"], 1)

    def test_product_without_cost(self):
        pairs = [{"query": "a", "product": "x", "sessions": 5, "revenue": 10.0}]
        sq.allocate(pairs, {})
        self.assertIsNone(pairs[0]["allocated_cost"])
        self.assertIsNone(pairs[0]["allocated_roas"])


class ClickCoverage(unittest.TestCase):
    def test_denominator_is_shopping_and_pmax(self):
        """Audit 19. 10.: Search nesie v utm_term kľúčové slovo, nie produkt. Pri 85 % Searchu a úplne označenom
        Shoppingu/PMax nesmie pokrytie vyjsť 15 % (pod prahom 20 %) a hlásiť chýbajúce údaje."""
        rows = [["reflektory", "reflektory", "Search", "850", "0"],
                ["shopify_sk_1", "reflektor", "Shopping", "100", "50"],
                ["shopify_sk_2", "brana", "Performance Max", "50", "0"]]
        cov = sq.click_coverage(rows, lambda pid: pid.startswith("shopify_"))
        self.assertEqual(cov["share"], 1.0)
        self.assertAlmostEqual(cov["share_all"], 0.15)
        self.assertGreaterEqual(cov["share"], sq.MIN_CLICK_COVERAGE)
        self.assertEqual(len(cov["with_product"]), 2)

    def test_missing_product_in_shopping(self):
        rows = [["", "reflektor", "Shopping", "90", "0"], ["shopify_sk_1", "brana", "Shopping", "10", "0"]]
        cov = sq.click_coverage(rows, lambda pid: pid.startswith("shopify_"))
        self.assertAlmostEqual(cov["share"], 0.1)


if __name__ == "__main__":
    unittest.main()


class Currency(unittest.TestCase):
    # Svetloshop HU 24. 11. 2026: sumy v HUF sa vypisovali s „€“ (mena bola v skripte napevno).
    def test_account_currency_is_used(self):
        self.assertEqual(sq.currency_labels("HUF", "HUF"), ("HUF", "HUF", None))

    def test_missing_source_falls_back_to_other(self):
        self.assertEqual(sq.currency_labels("CZK", None), ("CZK", "CZK", None))
        self.assertEqual(sq.currency_labels(None, "EUR"), ("EUR", "EUR", None))

    def test_unknown_currency_is_empty_not_euro(self):
        self.assertEqual(sq.currency_labels(None, None), ("", "", None))

    def test_mismatch_warns(self):
        cost, revenue, warning = sq.currency_labels("HUF", "EUR")
        self.assertEqual((cost, revenue), ("HUF", "EUR"))
        self.assertIn("ROAS", warning)

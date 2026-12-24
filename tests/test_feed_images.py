"""Regresné testy k scripts/feed_images.py (24. 12. 2026): výber produktov s problémom na obrázku, ktorý obrázok
Google myslí, poznámka k rozmeru a názov súboru. Bežia bez API, bez siete a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import feed_images as fi  # noqa: E402


def product(offer, issues, stock="in_stock", image="https://e.sk/a.jpg", extra=()):
    attrs = {"availability": stock, "title": offer.upper()}
    if image:
        attrs["imageLink"] = image
    if extra:
        attrs["additionalImageLinks"] = list(extra)
    return {"offerId": offer, "productAttributes": attrs,
            "productStatus": {"itemLevelIssues": [{"code": c, "attribute": a, "severity": s, "reportingContext": ctx,
                                                   "description": c} for c, a, s, ctx in issues]}}


class KtoryObrazok(unittest.TestCase):
    def test_slot(self):
        self.assertEqual(fi.image_slot("image link"), "hlavný")
        self.assertEqual(fi.image_slot("additional_image_link"), "doplnkový")
        self.assertEqual(fi.image_slot("price"), "")
        self.assertEqual(fi.image_slot(None), "")

    def test_urls(self):
        p = product("a", [], extra=["https://e.sk/1.jpg", "https://e.sk/2.jpg", "https://e.sk/3.jpg", "https://e.sk/4.jpg"])
        self.assertEqual(fi.urls_for(p, "hlavný"), [("hlavný", "https://e.sk/a.jpg")])
        self.assertEqual([label for label, _ in fi.urls_for(p, "doplnkový")],
                         ["doplnkový 1", "doplnkový 2", "doplnkový 3", "hlavný"])
        self.assertEqual(fi.urls_for(product("b", [], image=None), "hlavný"), [])


class VyberPricin(unittest.TestCase):
    def setUp(self):
        self.products = [
            product("A", [("image_unwanted_overlays", "image link", "DISAPPROVED", "SHOPPING_ADS")]),
            product("a", [("image_unwanted_overlays", "image link", "DISAPPROVED", "FREE_LISTINGS")]),   # druhý riadok
            product("b", [("image_too_small_for_high_resolution", "image link", "NOT_IMPACTED", "SHOPPING_ADS"),
                          ("price_mismatch", "price", "DISAPPROVED", "SHOPPING_ADS")]),
            product("c", [("image_too_small", "image link", "DISAPPROVED", "FREE_LISTINGS")]),
        ]

    def test_len_priciny_na_obrazku_a_produkt_raz(self):
        issues = fi.image_issues(self.products)
        self.assertEqual(set(issues), {"image_unwanted_overlays", "image_too_small_for_high_resolution", "image_too_small"})
        self.assertEqual(list(issues["image_unwanted_overlays"]["offers"]), ["a"])
        self.assertTrue(issues["image_unwanted_overlays"]["blocks"])

    def test_blokuje_len_zamietnutie_pre_shopping(self):
        self.assertEqual(set(fi.image_issues(self.products, blocking=True)), {"image_unwanted_overlays"})
        self.assertFalse(fi.image_issues(self.products)["image_too_small"]["blocks"])   # zamietnuté len pre bezplatné

    def test_filter_kodu(self):
        self.assertEqual(set(fi.image_issues(self.products, code="image_too_small")), {"image_too_small"})

    def test_poradie_kliky_potom_sklad(self):
        offers = {"x": product("x", [], stock="out_of_stock"), "y": product("y", []), "z": product("z", [])}
        self.assertEqual(fi.pick(offers, {"x": 5, "z": 1}, 2), ["x", "z"])
        self.assertEqual(fi.pick(offers, {}, 3), ["y", "z", "x"])


class RozmerANazov(unittest.TestCase):
    def test_rozmer(self):
        self.assertIn("pod minimom", fi.size_note(480, 800))
        self.assertIn("pod odporúčanými", fi.size_note(800, 800))
        self.assertEqual(fi.size_note(1500, 1600), "rozmer v poriadku")
        self.assertIn("pomer strán 3.0:1", fi.size_note(600, 1800))

    def test_nazov_suboru_bez_ciest(self):
        self.assertEqual(fi.safe_name("../../etc/passwd", "hlavný", "jpg"), "etc-passwd_hlavny.jpg")
        self.assertEqual(fi.safe_name("SKU 12/A", "doplnkový 1", "png"), "SKU-12-A_doplnkovy1.png")

    def test_adresa_mimo_http_sa_nestahuje(self):
        self.assertEqual(fi.fetch_image("file:///etc/passwd"), {"error": "adresa nie je http(s)"})


if __name__ == "__main__":
    unittest.main()

"""Regresné testy k scripts/page_prices.py (ceny zo stránok e-shopov).

Prípady z ladenia na reálnych stránkach: mobilné menu konkurent-b.sk
s cenou („Notebooky do 100 €“) bolo falošnou dlaždicou, Shopify s obsahom z vlastnej domény (/cdn/shop/) sa
nerozpoznal, „Windows 11“ sa rátalo ako číslo modelu, „M1 Pro“ prechádzalo ako „M1“. Bez siete a bez API:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import page_prices as pp  # noqa: E402

CATEGORY = """
<html><body>
<header><a href="/kosik">Košík 0,00 €</a></header>
<ul id="mobileMenu" class="mobile-menu"><li><a href="/notebooky-do-100">Notebooky do 100 €</a></li></ul>
<div class="products">
  <div class="product">
    <a href="/collections/notebooky/products/hp-elitebook-840-g8"><img alt="HP EliteBook 840 G8"></a>
    <h3><a href="/products/hp-elitebook-840-g8">HP EliteBook 840 G8</a></h3>
    <span class="price-old"><del>420,00 €</del></span> <span class="price">386,22 €</span>
  </div>
  <div class="product">
    <h3><a href="/products/dell-latitude-7320">Dell Latitude 7320</a></h3>
    <span class="price">1 299,00 €</span> <span class="price-net">1 056,10 € bez DPH</span>
  </div>
  <div class="product">
    <h3><a href="/products/lenovo-t14">Lenovo ThinkPad T14</a></h3>
    <span>Cena 12,50 €/m²</span>
  </div>
</div>
<nav class="pagination"><a rel="next" href="?page=2">2</a></nav>
</body></html>
"""

JSONLD = """<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Brána X",
"brand":{"@type":"Brand","name":"Lumex"},"gtin13":"4012345678901","offers":{"@type":"Offer","price":"955.49",
"priceCurrency":"EUR","availability":"https://schema.org/InStock","priceValidUntil":"2020-01-31",
"priceSpecification":[{"@type":"UnitPriceSpecification","priceType":"https://schema.org/StrikethroughPrice",
"price":"1100.00","priceCurrency":"EUR"},{"@type":"UnitPriceSpecification","price":"955.49","priceCurrency":"EUR",
"valueAddedTaxIncluded":true}]}}</script>"""

AGGREGATE = """<script type="application/ld+json">{"@type":"Product","name":"Reflektor","offers":{"@type":"AggregateOffer",
"lowPrice":"12.90","highPrice":"48.00","priceCurrency":"EUR","offers":[{"@type":"Offer","name":"20 cm","price":"12.90"},
{"@type":"Offer","name":"40 cm","price":"48.00"}]}}</script>"""


class Numbers(unittest.TestCase):
    def test_parse_number(self):
        for text, want in (("1 299,90", 1299.9), ("1.299", 1299.0), ("12 990", 12990.0), ("355.47", 355.47),
                           ("1,299.00", 1299.0), (12.5, 12.5), ("", None)):
            self.assertEqual(pp.parse_number(text), want, text)

    def test_find_prices(self):
        self.assertEqual(pp.find_prices("Cena: 1 299,00 € s DPH"), [(1299.0, "EUR")])
        self.assertEqual(pp.find_prices("€ 49,90"), [(49.9, "EUR")])
        self.assertEqual(pp.find_prices("12 990 Ft"), [(12990.0, "HUF")])
        self.assertEqual(pp.find_prices("4 990,- Kč"), [(4990.0, "CZK")])
        self.assertEqual(pp.find_prices("12,50 €/m²"), [])      # cena za jednotku
        self.assertEqual(pp.find_prices("0,00 €"), [])


class Tiles(unittest.TestCase):
    def setUp(self):
        self.items = pp.tile_products(pp.parse_html(CATEGORY), "https://shop.example.sk/collections/notebooky")

    def test_menu_and_cart_ignored(self):
        names = [i["name"] for i in self.items]
        self.assertEqual(names, ["HP EliteBook 840 G8", "Dell Latitude 7320"])

    def test_old_price_is_regular_and_same_product_two_links(self):
        hp = self.items[0]
        self.assertEqual((hp["price"], hp["regular_price"], hp["currency"]), (386.22, 420.0, "EUR"))
        self.assertTrue(hp["url"].endswith("/hp-elitebook-840-g8"))

    def test_net_price_not_main(self):
        dell = self.items[1]
        self.assertEqual(dell["price"], 1299.0)
        self.assertIsNone(dell["vat_included"])

    def test_next_page(self):
        self.assertEqual(pp.next_page(pp.parse_html(CATEGORY), "https://shop.example.sk/kat"),
                         "https://shop.example.sk/kat?page=2")


class StructuredData(unittest.TestCase):
    def test_jsonld_strikethrough_vat_expired(self):
        items = pp.jsonld_products(JSONLD, "https://www.svetloshop.sk/brana")
        self.assertEqual(len(items), 1)
        i = items[0]
        self.assertEqual((i["price"], i["regular_price"], i["currency"], i["brand"], i["gtin"]),
                         (955.49, 1100.0, "EUR", "Lumex", "4012345678901"))
        self.assertTrue(i["vat_included"])
        self.assertEqual(i["availability"], "InStock")
        self.assertEqual(i["valid_until"], "2020-01-31")

    def test_aggregate_offer_variants(self):
        i = pp.jsonld_products(AGGREGATE, "https://x.sk/p")[0]
        self.assertEqual((i["price"], i["low"], i["high"]), (12.9, 12.9, 48.0))
        self.assertEqual([v["name"] for v in i["variants"]], ["20 cm", "40 cm"])

    def test_microdata(self):
        html = """<div itemscope itemtype="https://schema.org/Product"><a href="/p/1"><span itemprop="name">Brána Y</span>
        </a><div itemprop="offers" itemscope><meta itemprop="price" content="799.00"><meta itemprop="priceCurrency"
        content="EUR"></div></div>"""
        items = pp.microdata_products(pp.parse_html(html), "https://x.sk/kat")
        self.assertEqual([(i["name"], i["price"], i["currency"], i["url"]) for i in items],
                         [("Brána Y", 799.0, "EUR", "https://x.sk/p/1")])

    def test_html_product_price_near_h1(self):
        html = """<div class="detail"><h1>HP EliteBook 830 G8</h1><div><s>393,98 €</s> <b>355,47 €</b></div></div>
        <div class="related-products"><a href="/x">Iný</a> 99,00 €</div>"""
        got = pp.html_product_price(pp.parse_html(html))
        self.assertEqual((got["name"], got["price"], got["regular_price"]), ("HP EliteBook 830 G8", 355.47, 393.98))


class Matching(unittest.TestCase):
    CASES = [
        ("HP EliteBook 840 (G8) i5, 8GB/256GB, Windows 11 - C | Záruka: 1 rok", "hp",
         "HP EliteBook 830 G8 core i5 8gb 256gb Windows 11", None),
        ("HP EliteBook 840 (G8) i5, 8GB/256GB, Windows 11 - C | Záruka: 1 rok", "hp",
         "HP EliteBook 840 G8 hp-elitebook-840-g8-core-i5-1145g7-26ghz8gb-ram256gb-ssd", "presná"),
        ("Apple MacBook Pro (2021) M1, 16GB/512GB - C | Záruka: 1 rok", "apple",
         "Apple MacBook Pro 14 2021 M1 Pro 16GB 512GB", None),
        ("Apple MacBook Pro (2021) M1, 16GB/512GB - C | Záruka: 1 rok", "apple",
         "Apple MacBook Pro 13 2021 M1 16GB 512GB", "presná"),
        ("Dell Precision 7560 i7-11800H, 32GB/512GB, Windows 11 - B | Záruka: 1 rok", "dell",
         "Dell Precision 7560 Core i7 11800H 32GB RAM 512GB SSD", "presná"),
        ("Lenovo ThinkPad L14 Gen 3 i5, 16GB/256GB, Windows 11 - B", "lenovo",
         "Lenovo ThinkPad L14 Gen 2 core i5 16gb 256gb", None),
        ("Lenovo ThinkPad T14 i5 Gen 3, 16GB/256GB, Windows 11 - C", "lenovo",
         "Lenovo ThinkPad T14s Gen 3 i5 16GB 256GB", None),
        ("Lenovo ThinkPad T14 i5 Gen 3, 16GB/256GB, Windows 11 - C", "lenovo",
         "Lenovo ThinkPad T14 Gen 3 i7 16GB 256GB", "model"),
        ("Reflektor vnútorný biely", "svetloshop", "Reflektor vnútorný biely 200 mm", None),   # bez čísla modelu
        # Kontrola 19. 11. 2026, bod 3: procesor konkurenta neznámy, alebo iný konkrétny procesor
        ("HP EliteBook 840 G8 i7 16GB 256GB", "hp", "HP EliteBook 840 G8 16GB 256GB", "model"),
        ("HP EliteBook 840 G8 16GB 256GB", "hp", "HP EliteBook 840 G8 i7 16GB 256GB", "model"),
        ("Dell Latitude 5420 i5-1145G7 16GB 256GB", "dell", "Dell Latitude 5420 i5-1135G7 16GB 256GB", "model"),
        ("Dell Latitude 5420 i5-1145G7 16GB 256GB", "dell", "Dell Latitude 5420 core-i5-1145g7 16gb 256gb", "presná"),
        # Beh notebookbazar oproti konkurent-a.sk 19. 11. 2026: päťka z „Ryzen 5“ nesmie zastúpiť číslo modelu, Detachable
        # a Rugged sú iné zariadenie, dotyková verzia len rovnaký model
        ("HP EliteBook 845 G8 Ryzen 5 Pro, 16GB/512GB, Windows 11 - B", "hp",
         "HP EliteBook 835 G8 hp elitebook 835 g8 ryzen 5 pro 5650u 23ghz16gb ram512gb ssd", None),
        ("HP EliteBook 835 G8 Ryzen 5 Pro, 16GB/512GB, Windows 11 - B", "hp",
         "HP EliteBook 835 G8 hp elitebook 835 g8 ryzen 5 pro 5650u 23ghz16gb ram512gb ssd", "presná"),
        ("Dell Latitude 7320 i5 Detachable, 16GB/256GB, Windows 11 - B", "dell",
         "Dell Latitude 7320 dell latitude 7320 core i5 1145g7 26ghz16gb ram256gb ssd", None),
        ("Dell Latitude 5430 Rugged i7, 32GB/1TB, Windows 11 - C", "dell", "Dell Latitude 5430 i7 32GB 1TB", None),
        ("Dell Latitude 7320 i5 Touch, 16GB/256GB, Windows 11 - C", "dell",
         "Dell Latitude 7320 dell latitude 7320 core i5 1145g7 26ghz16gb ram256gb ssd", "model"),
    ]

    def test_cases(self):
        for title, brand, offer, want in self.CASES:
            self.assertEqual(pp.match_level(title, brand, offer), want, f"{title} → {offer}")

    def test_cpu_models(self):
        self.assertEqual(pp.cpu_models("Dell Latitude 5420 i5-1145G7, 16GB/256GB"), frozenset({"1145g7"}))
        self.assertEqual(pp.cpu_models("hp-elitebook-840-g8-core-i5-1145g7-26ghz8gb-ram256gb-ssd"), frozenset({"1145g7"}))
        self.assertEqual(pp.cpu_models("Apple MacBook Pro 13 2021 M1 16GB 512GB 2560x1600"), frozenset())

    def test_price_from_is_not_exact(self):
        ours = [{"title": "HP EliteBook 840 G8 i5 16GB 512GB", "brand": "hp", "price": 400.0, "currency": "EUR",
                 "cost": 10.0}]
        theirs = [{"name": "HP EliteBook 840 G8 i5 16GB 512GB", "url": "https://c.sk/p", "price": 200.0,
                   "currency": "EUR", "price_from": True}]
        self.assertEqual(pp.compare_items(ours, theirs)[0]["level"], "model")

    def test_config_of(self):
        self.assertEqual(pp.config_of("core-i5-1145g7-26ghz16gb-ram256gb-ssd"),
                         (frozenset({"16gb", "256gb"}), frozenset({"i5"})))

    def test_offer_text_uses_slug(self):
        text = pp.offer_text({"name": "HP EliteBook 840 G8",
                              "url": "https://www.konkurent-a.sk/hp-elitebook-840-g8-core-i5-8gb-ram256gb-ssd-1"})
        self.assertIn("ram256gb", text)

    def test_compare_and_summary(self):
        ours = [{"title": "HP EliteBook 840 (G8) i5, 8GB/256GB - C", "brand": "hp", "price": 289.0, "currency": "EUR",
                 "cost": 60.0},
                {"title": "HP EliteBook 840 (G8) i5, 16GB/256GB - C", "brand": "hp", "price": 339.0, "currency": "EUR",
                 "cost": 20.0},
                {"title": "Reflektor biely", "brand": "svetloshop", "price": 20.0, "currency": "EUR", "cost": 20.0}]
        theirs = [{"name": "HP EliteBook 840 G8", "url": "https://c.sk/hp-elitebook-840-g8-i5-16gb-ram256gb-ssd",
                   "price": 386.22, "currency": "EUR"},
                  {"name": "HP EliteBook 840 G8", "url": "https://c.sk/hp-840-g8-czk", "price": 9000, "currency": "CZK"}]
        rows = pp.compare_items(ours, theirs)
        self.assertEqual([r["level"] for r in rows], ["model", "presná", ""])
        self.assertAlmostEqual(rows[1]["diff_pct"], (339 - 386.22) / 386.22 * 100)
        s = pp.compare_summary(rows)
        self.assertEqual((s["matched"], s["model_only"], s["matched_cost"], s["cost"]), (1, 1, 20.0, 100.0))
        self.assertAlmostEqual(s["median_diff"], rows[1]["diff_pct"])
        self.assertEqual(s["cheaper"], 1)


class OurProducts(unittest.TestCase):
    """Kontrola 19. 11. 2026, bod 7: notebookbazar má to isté ID v MC notebookbazar (EUR) aj v MC notebookbazarcz (CZK); párovanie
    len cez ID nechalo z 705 produktov v EUR 326 a náklady oboch záznamov sčítalo do toho, ktorý zostal."""
    EUR = {"mc": 100000001, "feed_label": "EUR_1000708620", "channel": "ONLINE", "item_id": "SKU-1",
           "title": "HP EliteBook 840 G8 i5 16GB 256GB", "brand": "HP", "price": 100.0, "currency": "EUR"}
    CZK = {"mc": 1000665537, "feed_label": "SK", "channel": "ONLINE", "item_id": "sku-1",
           "title": "HP EliteBook 840 G8 i5 16GB 256GB", "brand": "HP", "price": 2500.0, "currency": "CZK"}
    COSTS = [{"mc": 100000001, "feed_label": "EUR_1000708620", "channel": "ONLINE", "item_id": "sku-1", "cost": 30.0},
             {"mc": 1000665537, "feed_label": "SK", "channel": "ONLINE", "item_id": "SKU-1", "cost": 5.0}]

    def test_same_id_two_markets_any_order(self):
        for order in ([self.EUR, self.CZK], [self.CZK, self.EUR]):
            got, conflicts = pp.merge_products(order, self.COSTS)
            by_cur = {p["currency"]: (p["price"], p["cost"]) for p in got}
            self.assertEqual(by_cur, {"EUR": (100.0, 30.0), "CZK": (2500.0, 5.0)})
            self.assertEqual(conflicts, 0)

    def test_same_identity_other_price_is_conflict(self):
        other_language = dict(self.EUR, price=110.0)
        got, conflicts = pp.merge_products([self.EUR, other_language, self.CZK], self.COSTS)
        self.assertEqual(([p["currency"] for p in got], conflicts), (["CZK"], 1))

    def test_local_channel_and_zero_price_skipped(self):
        local = dict(self.EUR, channel="LOCAL", feed_label="EUR_1000653108", price=90.0)
        no_price = dict(self.EUR, item_id="sku-2", price=0.0)
        got, _ = pp.merge_products([local, no_price, self.EUR], self.COSTS)
        self.assertEqual([(p["feed_label"], p["cost"]) for p in got], [("EUR_1000708620", 30.0)])


class Platforms(unittest.TestCase):
    def test_shopify_detection_own_cdn(self):
        calls = []

        class F:
            def get(self, url):
                calls.append(url)
                return NS(status_code=200, json=lambda: {"products": [
                    {"title": "HP 840 G8", "handle": "hp-840", "vendor": "HP",
                     "variants": [{"price": "339.00", "compare_at_price": "399.00", "available": True}]}]})

        html = '<link href="//konkurent-c.sk/cdn/shop/t/5/assets/x.css"> Shopify.currency = {"active":"EUR","rate":"1.0"};'
        items = pp.shopify_products(F(), "https://konkurent-c.sk/collections/notebooky", html, 1)
        self.assertEqual(calls, ["https://konkurent-c.sk/collections/notebooky/products.json?limit=250&page=1"])
        self.assertEqual((items[0]["price"], items[0]["regular_price"], items[0]["currency"], items[0]["url"]),
                         (339.0, 399.0, "EUR", "https://konkurent-c.sk/products/hp-840"))

    def test_shopify_variants_keep_own_price(self):
        # Kontrola 19. 11. 2026, bod 4: najlacnejší variant 8GB/256GB za 200 nesmie niesť názov 16GB/512GB.
        p = {"title": "HP EliteBook 840 G8 i5", "handle": "hp-840-g8", "vendor": "HP", "variants": [
            {"id": 1, "title": "8GB / 256GB", "sku": "A1", "price": "200.00", "available": True},
            {"id": 2, "title": "16GB / 512GB", "sku": "A2", "price": "400.00", "available": True},
            {"id": 3, "title": "32GB / 1TB", "sku": "A3", "price": "500.00", "available": False}]}
        items = pp.shopify_variant_items(p, "https://s.sk", "EUR")
        self.assertEqual([(i["name"], i["price"], i["sku"]) for i in items],
                         [("HP EliteBook 840 G8 i5 8GB / 256GB", 200.0, "A1"),
                          ("HP EliteBook 840 G8 i5 16GB / 512GB", 400.0, "A2")])
        self.assertEqual(items[1]["url"], "https://s.sk/products/hp-840-g8?variant=2")
        ours = [{"title": "HP EliteBook 840 G8 i5 16GB 512GB", "brand": "hp", "price": 400.0, "currency": "EUR",
                 "cost": 10.0}]
        row = pp.compare_items(ours, items)[0]
        self.assertEqual((row["level"], row["their_price"]), ("presná", 400.0))
        single = pp.shopify_variant_items({"title": "HP 840 G8", "handle": "hp-840", "variants": [
            {"id": 9, "title": "Default Title", "price": "339.00", "available": True}]}, "https://s.sk", "EUR")
        self.assertEqual((single[0]["name"], single[0]["url"]), ("HP 840 G8", "https://s.sk/products/hp-840"))

    def test_not_shopify(self):
        self.assertEqual(pp.shopify_products(None, "https://x.sk/collections/a", "<html></html>", 1), [])


class Robots(unittest.TestCase):
    def test_disallowed_is_not_fetched(self):
        class Http:
            def __init__(self):
                self.urls = []

            def get(self, url, timeout=None, headers=None):
                self.urls.append(url)
                if url.endswith("/robots.txt"):
                    return NS(status_code=200, text="User-agent: *\nDisallow: /kategoria/\n")
                return NS(status_code=200, text="<html></html>", url=url, headers={})

        http = Http()
        f = pp.Fetcher(pause=0, http=http)
        with self.assertRaises(PermissionError):
            f.get("https://x.sk/kategoria/brany")
        self.assertEqual(http.urls, ["https://x.sk/robots.txt"])
        self.assertEqual(f.get("https://x.sk/produkt/1").status_code, 200)

    def test_retry_on_429(self):
        class Http:
            n = 0

            def get(self, url, timeout=None, headers=None):
                if url.endswith("/robots.txt"):
                    return NS(status_code=404, text="")
                Http.n += 1
                return NS(status_code=429 if Http.n == 1 else 200, headers={"Retry-After": "0"}, text="", url=url)

        f = pp.Fetcher(pause=0, http=Http())
        self.assertEqual(f.get("https://x.sk/a").status_code, 200)
        self.assertEqual(Http.n, 2)


if __name__ == "__main__":
    unittest.main()

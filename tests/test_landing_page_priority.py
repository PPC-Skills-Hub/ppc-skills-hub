"""Regresné testy k scripts/landing_page_priority.py (cesty, produkty, maxCPC, zdroj CPC, verdikty).

Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import landing_page_priority as lp  # noqa: E402


def page(path: str, sessions: int, conv: float, revenue: float, cpc: float | None) -> dict:
    return {"path": path, "sessions": sessions, "conv": conv, "revenue": revenue, "cpc": cpc}


class Paths(unittest.TestCase):
    def test_ads_template_and_params_cut(self):
        url = "https://svetloshop.sk/zahradne-brany/c2{ignore}?utm_source=google&utm_medium=cpc"
        self.assertEqual(lp.normalize_path(url), "/zahradne-brany/c2")
        self.assertEqual(lp.normalize_path("https://shop.svetloshop.sk/reflektory/c11/"), "/reflektory/c11")
        self.assertEqual(lp.normalize_path("/"), "/")
        self.assertEqual(lp.normalize_path("https://svetloshop.sk"), "/")
        self.assertEqual(lp.normalize_path("/z%C3%A1clony"), "/záclony")

    def test_nested_product_recognised_by_slug(self):
        paths, slugs = lp.product_keys(["https://notebookbazar.sk/products/macbook-air-m2", "https://notebookbazar.sk/"])
        self.assertTrue(lp.is_product("/products/macbook-air-m2", paths, slugs))
        self.assertTrue(lp.is_product("/collections/notebooky/products/macbook-air-m2", paths, slugs))
        self.assertFalse(lp.is_product("/collections/notebooky", paths, slugs))
        self.assertNotIn("/", paths)                       # domovská stránka nie je produkt

    def test_default_exclude_matches_whole_segments(self):
        rx = re.compile(lp.DEFAULT_EXCLUDE, re.I)
        for path in ("/", "/cart", "/kosik/krok-2", "/blog/clanok-1", "/kontakt", "/products/x", "(not set)"):
            self.assertTrue(rx.search(path), path)
        for path in ("/kontaktne-sosovky", "/kosikove-ziarovky/c7", "/blogovacie-mikrofony", "/reflektory/c11"):
            self.assertFalse(rx.search(path), path)


class Formula(unittest.TestCase):
    def test_article_example(self):
        # článok: CR 2 %, AOV 1 000 €, PNO 10 % → maxCPC 2 €
        pages = [page("/a", 1000, 20, 20000, 1.0)]
        lp.classify(pages, roas=10, min_conv=10)
        self.assertAlmostEqual(pages[0]["max_cpc"], 2.0)
        self.assertAlmostEqual(pages[0]["headroom"], 1.0)
        self.assertEqual(pages[0]["verdict"], "postaviť")

    def test_wilson_contains_point_and_zero_has_upper(self):
        lo, hi = lp.wilson(10, 1000)
        self.assertLess(lo, 0.01)
        self.assertGreater(hi, 0.01)
        lo0, hi0 = lp.wilson(0, 1000)
        self.assertEqual(lo0, 0.0)
        self.assertGreater(hi0, 0.0)
        self.assertLess(hi0, 0.005)


class CpcSource(unittest.TestCase):
    def test_page_beats_kp_beats_market(self):
        self.assertEqual(lp.pick_cpc({"ads_clicks": 50, "ads_cost": 25.0, "kp_cpc": 0.9}, 0.4), (0.5, "page"))
        self.assertEqual(lp.pick_cpc({"ads_clicks": 10, "ads_cost": 5.0, "kp_cpc": 0.9}, 0.4), (0.9, "kp"))
        self.assertEqual(lp.pick_cpc({}, 0.4), (0.4, "market"))
        self.assertEqual(lp.pick_cpc({}, None), (None, None))

    def test_kp_weighted_without_brand_and_tiny_volume(self):
        ideas = [{"text": "ziarovky", "volume": 1000, "cpc": 0.5},
                 {"text": "ziarovky na mieru", "volume": 1000, "cpc": 1.5},
                 {"text": "svetloshop ziarovky", "volume": 5000, "cpc": 0.1},     # značka
                 {"text": "ziarovky lacno", "volume": 5, "cpc": 9.0}]       # pod KP_MIN_VOLUME
        cpc, volume = lp.kp_cpc(ideas, ["Svetloshop"])
        self.assertAlmostEqual(cpc, 1.0)
        self.assertEqual(volume, 2000)
        self.assertEqual(lp.kp_cpc([], []), (None, 0))


class Verdicts(unittest.TestCase):
    def setUp(self):
        # päť stránok s dostatkom nákupov; ROAS 4
        self.pages = [
            page("/build", 2000, 60, 6000, 0.5),    # CR 3 %, AOV 100 → maxCPC 0,75 (×1,5)
            page("/edge", 2000, 44, 4400, 0.5),     # CR 2,2 %, AOV 100 → 0,55 (×1,1)
            page("/fix", 3000, 30, 6000, 1.0),      # CR 1 %, AOV 200 → 0,50; potrebné CR 2 %
            page("/skip", 1000, 20, 400, 0.4),      # CR 2 %, AOV 20 → 0,10; potrebné CR 8 %
            page("/ok", 1500, 45, 4500, 0.3),       # CR 3 %, AOV 100 → 0,75
            page("/dead", 2500, 0, 0, 0.5),         # veľa relácií, žiadny nákup
            page("/few", 80, 2, 200, 0.5),          # málo dát
            page("/nocpc", 1000, 30, 3000, None),
        ]
        self.ref = lp.classify(self.pages, roas=4, min_conv=10)
        self.v = {p["path"]: p for p in self.pages}

    def test_piles(self):
        self.assertEqual(self.v["/build"]["verdict"], "postaviť")
        self.assertEqual(self.v["/edge"]["verdict"], "hranica")
        self.assertEqual(self.v["/fix"]["verdict"], "opraviť")
        self.assertEqual(self.v["/skip"]["verdict"], "vynechať")
        self.assertEqual(self.v["/dead"]["verdict"], "nekonvertuje")
        self.assertEqual(self.v["/few"]["verdict"], "málo dát")
        self.assertEqual(self.v["/nocpc"]["verdict"], "bez CPC")

    def test_required_cr_and_reference(self):
        self.assertAlmostEqual(self.v["/fix"]["required_cr"], 0.02)
        self.assertAlmostEqual(self.v["/skip"]["required_cr"], 0.08)
        self.assertEqual(self.ref["rated"], 6)              # /nocpc má nákupy, ráta sa do referencie webu
        self.assertTrue(self.v["/dead"]["certain"])
        self.assertFalse(self.v["/edge"]["certain"])

    def test_fix_needs_traffic(self):
        pages = [page("/a", 4000, 120, 12000, 0.5), page("/b", 4000, 120, 12000, 0.5),
                 page("/c", 4000, 120, 12000, 0.5), page("/d", 4000, 120, 12000, 0.5),
                 page("/quiet-fix", 500, 10, 1500, 1.0)]    # maxCPC 0,75 < 1; potrebné CR 2,7 % ≤ 3 %, ale málo relácií
        lp.classify(pages, roas=4, min_conv=10)
        self.assertEqual(pages[-1]["verdict"], "vynechať")

    def test_just_below_cpc_is_edge_not_skip(self):
        # Svetloshop SK, vnútorné reflektory 10/2026: maxCPC 2,03 € oproti CPC 2,15 € (pomer 0,94)
        pages = [page("/c12", 292, 30, 2130, 2.15)]
        lp.classify(pages, roas=3.6, min_conv=10)
        self.assertAlmostEqual(pages[0]["ratio"], 0.94, places=2)
        self.assertEqual(pages[0]["verdict"], "hranica")


class AdsCrossCheck(unittest.TestCase):
    def test_conflict_when_ga4_underrates_long_purchase(self):
        # Svetloshop SK 10/2026: záhradné brány, GA4 2 nákupy, Search v Ads 63 konverzií a ROAS 4,84
        p = {"verdict": "nekonvertuje", "ads_clicks": 4604, "ads_cost": 3727.0, "ads_conv": 63.0, "ads_value": 18022.0}
        self.assertAlmostEqual(lp.ads_roas(p), 4.84, places=2)
        self.assertEqual(lp.ads_conflict(p, roas=3.6), "Ads nad cieľom")

    def test_no_conflict_without_enough_ads_data_or_when_agreeing(self):
        few = {"verdict": "vynechať", "ads_clicks": 200, "ads_cost": 100.0, "ads_conv": 3.0, "ads_value": 900.0}
        self.assertIsNone(lp.ads_roas(few))
        self.assertIsNone(lp.ads_conflict(few, roas=3.6))
        agree = {"verdict": "postaviť", "ads_clicks": 500, "ads_cost": 500.0, "ads_conv": 20.0, "ads_value": 2000.0}
        self.assertIsNone(lp.ads_conflict(agree, roas=3.6))
        weak = dict(agree, ads_value=1000.0)                # ROAS 2 < 3,6 × 0,9
        self.assertEqual(lp.ads_conflict(weak, roas=3.6), "Ads pod cieľom")


CATALOG = [
    {"offer_id": "9", "link": "https://svetloshop.sk/vnutorne-ziarovky-na-okna-ideal-25mm-lamely/p9", "title": "Ideal 25", "brand": "", "price": 30.0},
    {"offer_id": "45", "link": "https://svetloshop.sk/ziarovky-na-okna-isotra-hit-25mm-lamely/p45", "title": "Hit 25", "brand": "", "price": 40.0},
    {"offer_id": "ip11", "link": "https://notebookbazar.sk/products/apple-iphone-11-64gb-b", "title": "iPhone", "brand": "Apple", "price": 99.0},
]


class Crawl(unittest.TestCase):
    def test_products_in_page_order_without_duplicates_or_non_products(self):
        lookup = lp.product_lookup(CATALOG)
        html = ('<a href="/kontakt">x</a><a href="/ziarovky-na-okna-isotra-hit-25mm-lamely/p45">a</a>'
                '<a href=\'https://svetloshop.sk/vnutorne-ziarovky-na-okna-ideal-25mm-lamely/p9?var=2\'>b</a>'
                '<a href="/ziarovky-na-okna-isotra-hit-25mm-lamely/p45#recenzie">c</a>'
                '<a href="/collections/mobily/products/apple-iphone-11-64gb-b">d</a>')
        found = [p["offer_id"] for p in lp.extract_products(html, lookup)]
        self.assertEqual(found, ["45", "9", "ip11"])        # Shopify: produkt vnorený pod kolekciou

    def test_thin_rule(self):
        self.assertEqual(lp.thin_verdict(2, rendered=False), "tenká")
        self.assertIsNone(lp.thin_verdict(0, rendered=False))   # bez vykreslenia JS nevieme, či je prázdna
        self.assertEqual(lp.thin_verdict(0, rendered=True), "tenká")
        self.assertIsNone(lp.thin_verdict(3, rendered=False))
        self.assertIsNone(lp.thin_verdict(None, rendered=False))


class Prices(unittest.TestCase):
    # ponuky zo SERP DataForSEO pre „Apple iPhone 11 64GB“ (SK, 19. 10. 2026), skrátené
    SERP = [{"type": "popular_products", "items": [
                {"title": "Apple iPhone 11 64GB Black", "price": {"current": 89}},
                {"title": "Apple iPhone 11 64GB White", "price": {"current": 239.9}},
                {"title": "Apple iPhone 11", "price": {"current": 199.99}},
                {"title": "Apple iPhone 11 Pro Max 64GB Silver MWHF2ZD/A", "price": {"current": 362}},
                {"title": "Apple iPhone 11 64GB Red", "price": {"current": 179}}]},
            {"type": "organic", "title": "Apple iPhone 11 64GB fialový", "price": {"current": 176.9}},
            {"type": "organic", "title": "Apple iPhone 11 | mobilonline.sk"}]

    def test_serp_parsing_and_matching(self):
        offers = lp.serp_offers(self.SERP)
        self.assertEqual(len(offers), 6)                   # organika bez ceny sa nepočíta
        prices = lp.match_offers("Apple iPhone 11 64GB Black trieda B", "Apple", offers)
        self.assertEqual(sorted(prices), [89, 176.9, 179, 239.9])   # bez „iPhone 11“ (chýba 64GB) a bez Pro Max

    def test_own_shop_left_out_of_serp(self):
        # notebookbazar 10/2026: SERP vracal vlastnú ponuku notebookbazar (219 €) ako „najlacnejšiu na trhu“
        items = [{"type": "organic", "domain": "www.notebookbazar.sk", "title": "ThinkPad L13 Gen 3", "price": {"current": 219}},
                 {"type": "organic", "domain": "shop.notebookbazar.sk", "title": "ThinkPad L13 Gen 3", "price": {"current": 219}},
                 {"type": "organic", "domain": "www.backmarket.sk", "title": "ThinkPad L13 Gen 3", "price": {"current": 260}}]
        self.assertEqual(lp.serp_offers(items, "notebookbazar.sk"), [("ThinkPad L13 Gen 3", 260.0)])

    def test_serp_only_when_requested_and_worth_it(self):
        products = [{"offer_id": "a", "title": "SOUDAL Čistič PU peny 150 ml", "brand": "SOUDAL", "price": 5.39, "condition": "new"},
                    {"offer_id": "b", "title": "Záhradná brána SVETLOSHOP SILENT 2750x2275mm", "brand": "SVETLOSHOP", "price": 944.0, "condition": "new"},
                    {"offer_id": "c", "title": "Vnútorné žiarovky na okná", "brand": "Isotra", "price": 30.0, "condition": "new"}]
        budget = {"left": 0, "used": 0}                    # bez --dataforseo
        rows = lp.diagnose({"host": "svetloshop.sk", "first_products": products}, {}, "SK", "sk", budget, ["svetloshop"])
        self.assertEqual([r["serp_candidate"] for r in rows], [True, False, False])
        self.assertEqual([r["verdict"] for r in rows], ["neoverené", "nedá sa spárovať", "nedá sa spárovať"])
        self.assertEqual(budget["used"], 0)

    def test_paid_never_in_command_and_recommendation_has_cost(self):
        cmd = lp.base_command(["--client", "svetloshop", "--crawl", "--firecrawl", "--dataforseo", "12", "--days", "180"])
        self.assertEqual(cmd, "python3 scripts/landing_page_priority.py --client svetloshop --crawl --days 180")
        lines = lp.paid_recommendation({"js": ["https://svetloshop.sk/reflektory/c11"], "serp": 5,
                                        "has_firecrawl": True, "has_dfs": False}, cmd)
        text = "\n".join(lines)
        self.assertIn("spustiť len po potvrdení", text)
        self.assertIn("~1 kreditov", text)
        self.assertIn("~0,02 $", text)
        self.assertIn("chýba DATAFORSEO_LOGIN", text)
        self.assertIn(f"`{cmd} --firecrawl`", text)          # DataForSEO bez prístupov sa do príkazu nedáva
        self.assertEqual(lp.paid_recommendation({"js": [], "serp": 0, "has_firecrawl": True, "has_dfs": True}, cmd), [])

    def test_refurbished_skips_serp(self):
        budget = {"left": 5, "used": 0}
        page_ = {"host": "notebookbazar.sk", "first_products": [
            {"offer_id": "x", "title": "Dell Precision 7560 i7", "brand": "Dell", "price": 649.0, "condition": "refurbished"}]}
        rows = lp.diagnose(page_, {}, "SK", "sk", budget)
        self.assertEqual(rows[0]["verdict"], "neporovnateľné (refurbished)")
        self.assertEqual(budget["used"], 0)                 # bez volania DataForSEO

    def test_refurbished_notebook_title(self):
        # notebookbazar 10/2026: časť za „|“ a „Windows 11“ nesmú zhodu zablokovať; iná konfigurácia (8GB) áno
        ours = "Lenovo ThinkPad L14 Gen 3 i5, 16GB/256GB, Windows 11 - B | Záruka: 1 rok"
        offers = [("Lenovo ThinkPad L14 Gen 3 Intel Core i5-1235U 16GB 256GB SSD", 480.0),
                  ("Lenovo ThinkPad L14 G3 14\" (2022) - Core i5 - Gen 12 (U) - 8GB - SSD 256 GB", 486.44),
                  ("Lenovo ThinkPad L14 Gen 3", 951.78)]
        self.assertEqual(lp.match_offers(ours, "Lenovo", offers), [480.0])
        self.assertEqual(lp.core_title(ours), "Lenovo ThinkPad L14 Gen 3 i5, 16GB/256GB, Windows 11 - B")

    def test_model_line_after_brand(self):
        # SERP DataForSEO, Rakúsko 19. 10. 2026: „Lumex LumaDrive P Serie 4“ nesmie spárovať E ani LumaPro
        ours = "Pohon záhradnej brány Lumex LumaDrive P série 4"
        offers = [("Lumex Garagentorantrieb LumaDrive P Serie 4", 334.5),
                  ("Lumex Garagentorantrieb LumaDrive E Serie 4", 279.83),
                  ("Lumex Garagentorantrieb LumaPro Serie 4", 299.95),
                  ("Lumex Garagentorantrieb LumaDrive P 4 Connect", 717.99),
                  ("Lumex Garagentorantrieb LumaDrive H4", 438.95)]
        self.assertEqual(lp.model_line(ours, "Lumex"), {"lumadrive", "p"})
        self.assertEqual(lp.match_offers(ours, "Lumex", offers), [334.5, 717.99])

    def test_no_model_number_no_match(self):
        self.assertEqual(lp.match_offers("Vnútorné žiarovky na okná", "Svetloshop", [("Vnútorné žiarovky", 20.0)]), [])

    def test_price_verdicts(self):
        check = lp.price_check(130.0, [100.0, 110.0, 120.0])
        self.assertAlmostEqual(check["gap"], 130 / 110 - 1)
        self.assertEqual(check["verdict"], "drahší")
        self.assertEqual(check["cheapest"], 100.0)
        self.assertEqual(lp.price_check(105.0, [100.0, 100.0, 110.0])["verdict"], "v poriadku")
        self.assertEqual(lp.price_check(200.0, [100.0, 100.0])["verdict"], "nedostatok dôkazov")


class Aggregate(unittest.TestCase):
    def test_channels_and_all_and_factor(self):
        rows = [{"host": "svetloshop.sk", "path": "/reflektory/c11/", "channel": "Organic Search", "sessions": 100, "conv": 2, "revenue": 200},
                {"host": "svetloshop.sk", "path": "/reflektory/c11", "channel": "Paid Search", "sessions": 300, "conv": 6, "revenue": 600},
                {"host": "svetloshop.sk", "path": "/reflektory/c11", "channel": "Direct", "sessions": 100, "conv": 10, "revenue": 900}]
        p = lp.aggregate(rows, lp.CHANNELS["search"], factor=1.2)["/reflektory/c11"]
        self.assertEqual(p["sessions"], 400)
        self.assertEqual(p["conv"], 8)
        self.assertAlmostEqual(p["revenue"], 960)
        self.assertEqual(p["sessions_all"], 500)
        self.assertEqual(p["conv_all"], 18)
        self.assertEqual(p["host"], "svetloshop.sk")


class NewShop(unittest.TestCase):
    """Režim --new-shop: nový e-shop bez nákupov v GA4, potrebné CR = CPC × ROAS / AOV."""

    def test_required_cr_formula(self):
        # klik 0,40 €, cieľ ROAS 400 %, objednávka 80 € → treba 2 %
        self.assertAlmostEqual(lp.required_cr(0.40, 4.0, 80.0), 0.02)
        self.assertIsNone(lp.required_cr(None, 4.0, 80.0))
        self.assertIsNone(lp.required_cr(0.40, 4.0, None))

    def test_categories_from_feed(self):
        products = [{"product_type": "Tienenie > Žiarovky", "price": 40.0},
                    {"product_type": "Tienenie > Žiarovky", "price": 60.0},
                    {"product_type": "Tienenie > Žiarovky", "price": 200.0},
                    {"product_type": "Tienenie > Rolety", "price": 30.0},
                    {"product_type": "", "price": 10.0},
                    {"product_type": "Tienenie > Rolety", "price": None}]
        cats, skipped = lp.catalog_categories(products)
        self.assertEqual(skipped, 2)
        self.assertEqual([c["name"] for c in cats], ["Tienenie > Žiarovky", "Tienenie > Rolety"])
        self.assertEqual(cats[0]["aov"], 60.0)          # medián, nie priemer (100)
        self.assertEqual(cats[0]["seed"], "Žiarovky")    # seed pre Keyword Planner = posledná úroveň
        # skrátenie hierarchie zlúči obe kategórie; prepočet na základ bez DPH
        top, _ = lp.catalog_categories(products, level=1, factor=0.5)
        self.assertEqual((top[0]["name"], top[0]["products"], top[0]["aov"]), ("Tienenie", 4, 25.0))

    def test_verdict_with_reference_cr(self):
        # očakávané CR 1,2 %: postaviť do 1,0 %, hranica do 1,33 %
        cats = [{"name": "a", "products": 10, "aov": 100.0, "cpc": 0.20},   # treba 0,8 %
                {"name": "b", "products": 10, "aov": 100.0, "cpc": 0.30},   # treba 1,2 %
                {"name": "c", "products": 10, "aov": 100.0, "cpc": 0.50},   # treba 2,0 %
                {"name": "d", "products": 2, "aov": 100.0, "cpc": 0.10},    # pod 3 produkty
                {"name": "e", "products": 10, "aov": 100.0, "cpc": None, "asked": True},  # KP bez hľadanosti
                {"name": "f", "products": 10, "aov": 100.0, "cpc": None},   # KP sa nepýtal (limit --kp)
                {"name": "g", "products": 30, "aov": 6.49, "cpc": 1.96}]    # cena za meter: treba 121 % (Svetloshop SK)
        out = {c["name"]: c for c in lp.classify_new_shop(cats, 4.0, ref_cr=0.012)}
        self.assertEqual([out[k]["verdict"] for k in "abcdefg"],
                         ["postaviť", "hranica", "vynechať", "tenká", "bez CPC", "neoverené", "over AOV"])
        self.assertAlmostEqual(out["a"]["max_cpc"], 0.30)   # 1,2 % × 100 € / 4

    def test_verdict_without_reference_uses_working_bands(self):
        cats = [{"name": "a", "products": 10, "aov": 100.0, "cpc": 0.30},   # 1,2 % → postaviť (do 1,5 %)
                {"name": "b", "products": 10, "aov": 100.0, "cpc": 0.60},   # 2,4 % → hranica (do 3 %)
                {"name": "c", "products": 10, "aov": 100.0, "cpc": 1.00}]   # 4,0 % → vynechať
        out = lp.classify_new_shop(cats, 4.0)
        self.assertEqual([c["verdict"] for c in out], ["postaviť", "hranica", "vynechať"])
        self.assertIsNone(out[0]["max_cpc"])                # bez očakávaného CR sa maxCPC nedá spočítať

    def test_seed_split(self):
        self.assertEqual(lp.seed_keywords("Tmely, akryláty a silikóny"), ["Tmely", "akryláty a silikóny"])
        self.assertEqual(lp.seed_keywords("Vonkajšie reflektory"), ["Vonkajšie reflektory"])

    def test_categories_csv_overrides_feed(self):
        import tempfile
        feed = [{"name": "Žiarovky", "products": 12, "aov": 60.0}]
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as f:
            f.write("kategoria;url;aov;seed\nŽiarovky;https://x.sk/ziarovky;;\nBrány;;1 250,50;záhradné brány\n")
        cats = lp.read_categories(f.name, feed)
        Path(f.name).unlink()
        self.assertEqual((cats[0]["aov"], cats[0]["products"], cats[0]["url"]), (60.0, 12, "https://x.sk/ziarovky"))
        self.assertEqual((cats[1]["aov"], cats[1]["products"], cats[1]["seed"]), (1250.5, None, "záhradné brány"))


if __name__ == "__main__":
    unittest.main()

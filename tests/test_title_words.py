"""Regresné testy k režimu `feed_audit.py --titles` (scripts/title_words.py, 24. 11. 2026).

Titulky, druhy a dopyty sú z Svetloshop SK (MC 100000002) a notebookbazar (MC 100000001). Bežia bez API:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import title_words as tw  # noqa: E402


def product(pid, title, ptype, brand="", **perf):
    base = {"id": pid, "title": title, "types": [ptype], "type": ptype.split(">")[-1].strip(), "brand": brand,
            "impr": 0, "clicks": 0, "cost": 0.0, "conv": 0.0, "value": 0.0}
    return {**base, **perf}


def query(term, clicks=5, conv=0.0):
    return {"term": term, "clicks": clicks, "cost": clicks * 0.5, "conv": conv}


ZIAROVKY = product("9", "Vnútorné žiarovky na okná IDEAL | 25mm lamely", "Žiarovky > Vnútorné žiarovky", "svetloshop")
TESNENIE = product("449", "Tesnenie na plastové okná | profil ALUPLAST", "Servis > Pre okná")
REFLEKTOR_OUT = product("41", "Vonkajšie hliníkové reflektory ohýbané | antracit (RAL 7016)", "Reflektory > Vonkajšie reflektory")
REFLEKTOR_IN = product("10", "Vnútorné PVC reflektory | biela", "Reflektory > Vnútorné reflektory")
FEED = [ZIAROVKY, TESNENIE, REFLEKTOR_OUT, REFLEKTOR_IN]


def words_for(prod, queries, brand=("svetloshop",)):
    prepared = tw.prepare_queries(queries, list(brand))
    return tw.product_words(prod, prepared, tw.type_title_index(FEED), tw.feed_brand_words(FEED), tw.type_vocab(FEED))


class Assignment(unittest.TestCase):
    def test_missing_word_from_assigned_query(self):
        res = words_for(ZIAROVKY, [query("vnútorné žiarovky na plastové okná cena", 72, 2.2)])
        self.assertEqual(res["assigned"], 1)
        self.assertEqual([m["word"] for m in res["missing"]], ["plastove"])
        self.assertEqual(res["missing"][0]["clicks"], 72)

    def test_query_for_other_product_kind_is_not_assigned(self):
        # „žiarovky na plastové okná“ má s tesnením dve spoločné slová, ale hľadá žiarovky.
        res = words_for(TESNENIE, [query("žiarovky na plastové okná", 20)])
        self.assertEqual(res["assigned"], 0)
        self.assertEqual(res["missing"], [])

    def test_sibling_type_adjective_is_foreign(self):
        res = words_for(REFLEKTOR_OUT, [query("vnutorne reflektory biele", 4), query("reflektory vonkajšie plechove", 4)])
        self.assertEqual([m["word"] for m in res["missing"]], ["plechove"])

    def test_one_shared_word_is_not_enough(self):
        res = words_for(REFLEKTOR_IN, [query("reflektory do kuchyne", 9)])
        self.assertEqual(res["assigned"], 0)

    def test_brand_query_and_stopwords_dropped(self):
        prepared = tw.prepare_queries([query("svetloshop žiarovky"), query("najlacnejšie vonkajšie reflektory cena")], ["svetloshop"])
        self.assertEqual([q["words"] for q in prepared], [["vonkajsie", "reflektory"]])

    def test_noise_below_threshold_hidden(self):
        res = words_for(REFLEKTOR_OUT, [query("hlinikove reflektory 2mm", 2)])
        self.assertEqual(res["missing"], [])

    def test_conversion_keeps_low_click_word(self):
        res = words_for(REFLEKTOR_IN, [query("plastové reflektory vnútorné", 2, 1.2)])
        self.assertEqual([m["word"] for m in res["missing"]], ["plastove"])


class Flags(unittest.TestCase):
    def test_retailer_flagged_and_sorted_last(self):
        res = words_for(REFLEKTOR_IN, [query("reflektory vnutorne obi", 30, 1.7), query("drevene reflektory vnutorne", 8)])
        self.assertEqual([(m["word"], m["retailer"]) for m in res["missing"]], [("drevene", False), ("obi", True)])
        self.assertEqual([q["term"] for q in res["queries"]], ["drevene reflektory vnutorne"])

    def test_variant_word_has_type_share(self):
        feed = FEED + [product("11", "Vnútorné PVC reflektory | dub sonoma", "Reflektory > Vnútorné reflektory")]
        prepared = tw.prepare_queries([query("vnutorne reflektory biele", 4)], [])
        res = tw.product_words(feed[-1], prepared, tw.type_title_index(feed), set(), tw.type_vocab(feed))
        self.assertEqual(res["missing"][0]["word"], "biele")
        self.assertAlmostEqual(res["missing"][0]["type_share"], 0.5)

    def test_other_products_brand_flagged(self):
        dell = product("d", "Dell Latitude 7430 i7, 16GB/512GB", "Notebook", "Dell")
        lenovo = product("l", "Lenovo ThinkPad L14 Gen 3 i5", "Notebook", "Lenovo")
        feed = [dell, lenovo]
        prepared = tw.prepare_queries([query("lenovo dell latitude", 6)], [])
        res = tw.product_words(dell, prepared, tw.type_title_index(feed), tw.feed_brand_words(feed), tw.type_vocab(feed))
        self.assertTrue(res["missing"][0]["other_brand"])

    def test_word_forms_merged(self):
        lenovo = product("l", "Lenovo ThinkPad L14 Gen 3 i5", "Notebook", "Lenovo")
        prepared = tw.prepare_queries([query("lenovo thinkpad notebook", 10), query("notebooky lenovo thinkpad", 4)], [])
        res = tw.product_words(lenovo, prepared, tw.type_title_index([lenovo]), set(), tw.type_vocab([lenovo]))
        self.assertEqual([(m["word"], m["clicks"], m["queries"]) for m in res["missing"]], [("notebook", 14, 2)])

    def test_late_word(self):
        long_title = "Typizovaná sekčná záhradná brána SVETLOSHOP SILENT s pohonom a montážou | hladký panel | orech"
        self.assertEqual(tw.late_words(long_title, ["orech", "sekcna"]), ["orech"])


class Selection(unittest.TestCase):
    ROWS = [product("a", "A", "T", cost=100, clicks=50, conv=5, value=400, impr=1000),
            product("b", "B", "T", cost=80, clicks=200, conv=0, value=0, impr=900),
            product("c", "C", "T", cost=5, clicks=3, conv=1, value=900, impr=40),
            product("d", "D", "T", cost=0, clicks=0, conv=0, value=0, impr=0)]

    def test_groups(self):
        ids = lambda g, n=2: [r["id"] for r in tw.select_products(self.ROWS, g, n)]
        self.assertEqual(ids("spend"), ["a", "b"])
        self.assertEqual(ids("sales"), ["c", "a"])
        self.assertEqual(ids("clicks", 1), ["b"])

    def test_traffic_group_needs_type_median(self):
        rows = [product(str(i), "X", "T", impr=v) for i, v in enumerate([400, 300, 200, 10, 0])]
        self.assertEqual([r["id"] for r in tw.select_products(rows, "traffic", 5)], ["4", "3"])
        quiet = [product(str(i), "X", "T", impr=v) for i, v in enumerate([20, 10, 0])]
        self.assertEqual(tw.select_products(quiet, "traffic", 5), [])


if __name__ == "__main__":
    unittest.main()

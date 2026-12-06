"""Regresné testy k auditu PMax (22. 10. 2026).

pmax_review.py: kanály podľa siete × produktových dát,
engaged-view konverzie, brand oproti zvyšku a cieľu, ten istý produkt vo viacerých kampaniach. search_structure.py:
varianty značky mimo zoznamu. feed_audit.py: platené dopyty oproti slovám v titulkoch. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import feed_audit as fa  # noqa: E402
import pmax_review as pr  # noqa: E402
import search_structure as ss  # noqa: E402


def m(cost: float, conv: float, value: float = 0.0) -> dict:
    return {"cost": cost, "conv": conv, "value": value, "clicks": 0, "impressions": 0}


class FormatLabelTest(unittest.TestCase):
    def test_product_data_splits_networks(self):
        self.assertTrue(pr.format_label("SEARCH", True).startswith("Shopping"))
        self.assertTrue(pr.format_label("SEARCH", False).startswith("Textové"))
        self.assertTrue(pr.format_label("CONTENT", True).startswith("Dynamický remarketing"))
        self.assertTrue(pr.format_label("CONTENT", False).startswith("Display"))
        self.assertEqual(pr.format_label("YOUTUBE", False), "YouTube")
        self.assertEqual(pr.format_label("GMAIL", True), "GMAIL (s produktmi)")


class EngagedViewTest(unittest.TestCase):
    def test_none_without_engaged_view(self):
        self.assertIsNone(pr.engaged_view_note(m(100, 10, 500), {"conv": 0.0, "value": 0.0}, True))

    def test_small_share_is_informative(self):
        note = pr.engaged_view_note(m(100, 20, 1000), {"conv": 1.0, "value": 40.0}, True)
        self.assertNotIn("⚠️", note)

    def test_large_share_warns_with_roas_without_them(self):
        note = pr.engaged_view_note(m(100, 10, 500), {"conv": 4.0, "value": 200.0}, True)
        self.assertIn("⚠️", note)
        self.assertIn("ROAS bez nich 300 %", note)

    def test_lead_gen_cpa_without_them(self):
        note = pr.engaged_view_note(m(100, 10), {"conv": 5.0, "value": 0.0}, False)
        self.assertIn("cena za konverziu bez nich 20", note)


class BrandSplitTest(unittest.TestCase):
    def test_target_met_only_thanks_to_brand(self):
        # Kampaň 1000 € / 4000 € (400 %) pri cieli 350 %; viditeľný brand 300 € / 2000 €. Bez neho 700 € / 2000 €.
        split = pr.brand_split(m(1000, 40, 4000), m(600, 30, 3000), m(300, 20, 2000), "roas", 3.5, True)
        self.assertAlmostEqual(split["brand_share"], 0.5)
        self.assertIn("cieľ plní len vďaka brandu", split["flags"])
        self.assertIn("brand 50 % viditeľných nákladov", split["flags"])

    def test_no_target_comparison_against_own_average(self):
        split = pr.brand_split(m(1000, 40, 4000), m(600, 30, 3000), m(300, 20, 2000), "roas", 4.0, False)
        self.assertNotIn("cieľ plní len vďaka brandu", split["flags"])

    def test_without_brand_no_flags(self):
        split = pr.brand_split(m(1000, 40, 4000), m(500, 20, 2000), m(0, 0, 0), "roas", 3.5, True)
        self.assertEqual(split["flags"], [])
        self.assertEqual(split["rest"]["value"], 4000)


class ProductOverlapTest(unittest.TestCase):
    def test_same_day_and_window(self):
        rows = [
            {"campaign": "A", "date": "2026-10-01", "item": "p1", "cost": 2.0},
            {"campaign": "B", "date": "2026-10-01", "item": "p1", "cost": 1.0},   # ten istý deň v dvoch kampaniach
            {"campaign": "A", "date": "2026-10-01", "item": "p2", "cost": 1.0},
            {"campaign": "B", "date": "2026-10-02", "item": "p2", "cost": 1.0},   # iný deň: presun, nie kanibalizácia
        ]
        o = pr.product_overlap(rows)
        self.assertEqual((o["day_multi"], o["day_pairs"]), (1, 3))
        self.assertAlmostEqual(o["cost_share"], 0.6)
        self.assertEqual((o["items_multi"], o["items"]), (2, 2))
        self.assertEqual(o["top"][0]["item"], "p1")
        self.assertEqual(o["pairs"][0], (("A", "B"), 1))

    def test_single_campaign(self):
        o = pr.product_overlap([{"campaign": "A", "date": "2026-10-01", "item": "p1", "cost": 1.0}])
        self.assertEqual(o["campaigns"], 1)
        self.assertEqual(o["day_share"], 0.0)


class BrandAliasTest(unittest.TestCase):
    def test_distance(self):
        self.assertEqual(ss.osa_distance("svetloshop", "svetlosop"), 1)
        self.assertEqual(ss.osa_distance("svetloshop", "svetloshpo"), 1)   # prehodené písmená
        self.assertEqual(ss.osa_distance("notebookbazar", "notebokbazar"), 1)

    def test_typo_and_spacing_found(self):
        terms = [{"key": "svetlosop reflektory", "clicks": 2, "cost": 1.5},
                 {"key": "s vetloshop", "clicks": 1, "cost": 0.5},
                 {"key": "zvetloshop nabytok", "clicks": 5, "cost": 3.0},     # iné prvé písmeno: nie variant
                 {"key": "reflektory", "clicks": 9, "cost": 9.0}]
        found = {a["variant"]: a for a in ss.brand_alias_candidates(terms, ["svetloshop"])}
        self.assertIn("svetlosop", found)
        self.assertIn("s vetloshop", found)
        self.assertNotIn("zvetloshop", found)
        self.assertEqual(found["svetlosop"]["cost"], 1.5)

    def test_compound_brand_glued(self):
        found = ss.brand_alias_candidates([{"key": "itpodpora kontakt", "clicks": 1, "cost": 1.0}], ["it podpora"])
        self.assertEqual(found[0]["variant"], "itpodpora")

    def test_short_brand_ignored(self):
        self.assertEqual(ss.brand_alias_candidates([{"key": "abd", "clicks": 1, "cost": 1.0}], ["abc"]), [])


class QueryTitleCoverageTest(unittest.TestCase):
    TITLES = ["Plastový reflektor biely 200 mm", "Záhradná brána sekčná 2500 x 2125", "Okenná kľučka Fixa"]

    def q(self, term, cost=1.0, clicks=1, conv=0.0):
        return {"term": term, "cost": cost, "clicks": clicks, "conv": conv}

    def test_stem_and_missing_words(self):
        r = fa.query_title_coverage([self.q("reflektory biele", 2.0), self.q("zahradne brany na mieru", 5.0, conv=1),
                                     self.q("použite notebooky", 3.0), self.q("svetloshop reflektor", 4.0),
                                     self.q("cena", 1.0)],
                                    self.TITLES, ["svetloshop"])
        t = r["totals"]
        self.assertEqual(t["brand_queries"], 1)
        self.assertEqual(t["queries"], 3)            # „cena“ nemá významné slovo
        self.assertEqual(t["covered_queries"], 2)
        missing = {x["word"]: x for x in r["missing"]}
        self.assertIn("mieru", missing)
        self.assertEqual(missing["mieru"]["conv"], 1)
        self.assertNotIn("brany", missing)           # brána / brány na kmeni
        self.assertEqual(r["uncovered"][0]["term"], "použite notebooky")

    def test_word_stem_unchanged(self):
        self.assertEqual(fa.word_stem("peny"), "pen")
        self.assertEqual(fa.word_stem("brany"), "bran")
        self.assertEqual(fa.word_stem("reflektory"), "reflekto")


class BrandExclusionTest(unittest.TestCase):
    """Audit checklist bod 8: vylúčenie značky brand listom aj vylučujúcimi slovami."""

    def test_exact_only(self):
        text = pr.brand_exclusion(False, [("svetloshop", "EXACT"), ("svetloshop sk", "EXACT"), ("reflektory lacno", "PHRASE")],
                                  ["svetloshop"])
        self.assertEqual(text, "len presné negatíva 2: značka s ďalším slovom prejde")

    def test_phrase_blocks_more(self):
        self.assertIn("frázové/voľné 1", pr.brand_exclusion(False, [("svetloshop", "PHRASE"), ("svetloshop sk", "EXACT")],
                                                             ["svetloshop"]))

    def test_brand_list_and_none(self):
        self.assertEqual(pr.brand_exclusion(True, [], ["svetloshop"]), "brand list")
        self.assertEqual(pr.brand_exclusion(False, [("okno", "EXACT")], ["svetloshop"]), "nie")
        self.assertIn("nezadaná", pr.brand_exclusion(False, [("svetloshop", "EXACT")], []))


class DeadTreeIdsTest(unittest.TestCase):
    """Audit checklist bod 11: item ID v strome, ktoré feed nemá (Svetloshop CZ: „-334“ vs. „-334_…“)."""

    def test_dead_ids(self):
        nodes = [{"campaign": "CZ | SHO | Vnitřní žiarovky", "group": "g", "item": "-334", "included": True},
                 {"campaign": "CZ | SHO | Vnitřní žiarovky", "group": "g", "item": "-10_par/pvc", "included": True},
                 {"campaign": "B", "group": "g", "item": "old", "included": False}]
        t = fa.dead_tree_ids(nodes, ["-10_PAR/PVC", "-334_ch/x"])
        self.assertEqual((t["nodes"], t["dead"]), (3, 2))
        self.assertEqual(t["by_campaign"]["CZ | SHO | Vnitřní žiarovky"]["included"], ["-334"])
        self.assertEqual(t["by_campaign"]["B"]["excluded"], ["old"])


if __name__ == "__main__":
    unittest.main()

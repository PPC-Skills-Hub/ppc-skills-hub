"""Regresné testy k scripts/competitor_gap.py (skóre konkurentov, stránky, párovanie, typ medzery, Ads, cena).

Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import competitor_gap as cg  # noqa: E402


class Competitors(unittest.TestCase):
    def test_ignore_aggregators_and_own(self):
        self.assertTrue(cg.ignored("dom.bazos.sk", "svetloshop.sk", []))
        self.assertTrue(cg.ignored("www.heureka.sk", "svetloshop.sk", []))
        self.assertTrue(cg.ignored("shop.svetloshop.sk", "svetloshop.sk", []))
        self.assertFalse(cg.ignored("www.najreflektory.sk", "svetloshop.sk", []))
        self.assertTrue(cg.ignored("www.hornbach.sk", "svetloshop.sk", ["hornbach."]))

    def test_score_is_sum_of_three_signals(self):
        rows = cg.shortlist({"a.sk": {"serp_share": 0.5, "auction": 0.4, "shared": 200},
                             "b.sk": {"serp_share": 0.8, "shared": 50},
                             "c.sk": {"serp_share": 0.1, "shared": 0}}, 2)
        self.assertEqual([r["domain"] for r in rows], ["a.sk", "b.sk"])
        self.assertEqual(rows[0]["score"], 1.9)            # 0,5 + 0,4 + 200/200
        self.assertEqual(rows[1]["score"], 1.05)           # 0,8 + 0 + 50/200

    def test_domain_stem(self):
        self.assertEqual(cg.domain_stem("www.hornbach.sk"), "hornbach")
        self.assertEqual(cg.domain_stem("reflektory-online.sk"), "reflektoryonline")


class Pages(unittest.TestCase):
    ROWS = [
        {"keyword": "hornbach", "volume": 90500, "url": "https://www.hornbach.sk/", "etv": 27512, "rank": 1},
        {"keyword": "hornbach reflektory", "volume": 500, "url": "https://www.hornbach.sk/c/reflektory/", "etv": 140, "rank": 1},
        {"keyword": "reflektory", "volume": 5000, "url": "https://www.hornbach.sk/c/reflektory/", "etv": 400, "rank": 3},
        {"keyword": "vnutorne reflektory", "volume": 1000, "url": "https://www.hornbach.sk/c/reflektory/?sort=1", "etv": None, "rank": 2},
        {"keyword": "montessori hracky", "volume": 100, "url": "https://www.hornbach.sk/x/", "etv": 900, "rank": 1},
    ]

    def test_group_without_homepage_and_own_brand(self):
        pages = cg.group_pages(self.ROWS, "www.hornbach.sk")
        by = {p["url"]: p for p in pages}
        self.assertNotIn("https://hornbach.sk/", by)                    # domovská stránka nie je medzera
        p = by["https://hornbach.sk/c/reflektory"]
        self.assertEqual(p["keyword_count"], 2)                        # bez „hornbach reflektory“, s parametrom zlúčené
        self.assertEqual(p["volume"], 6000)
        self.assertAlmostEqual(p["traffic"], 400 + 1000 * 0.15)       # chýbajúce etv z CTR pozície 2
        self.assertEqual(p["top_keywords"][0], "reflektory")
        self.assertEqual(by["https://hornbach.sk/x"]["traffic"], 100)  # odhad orezaný na hľadanosť


class Matching(unittest.TestCase):
    def setUp(self):
        items = {"/reflektory/vnutorne-reflektory/c12": "Vnútorné reflektory | Svetloshop",
                 "/vnutorne-ziarovky/c6": "Vnútorné žiarovky",
                 "/zahradne-brany/c2": "Záhradné brány"}
        self.index = cg.OwnIndex(items, {"reflektory vonkajsie": "/reflektory/vonkajsie-reflektory/c13"})

    def page(self, kws):
        return {"keywords": [(k, t, 100) for k, t in kws], "traffic": sum(t for _, t in kws),
                "top_keywords": [k for k, _ in kws]}

    def test_match_by_own_ranking_keywords(self):
        own, how, _ = self.index.prematch(self.page([("reflektory vonkajšie", 80), ("reflektory", 20)]))
        self.assertEqual((own, how), ("/reflektory/vonkajsie-reflektory/c13", "slová"))

    def test_match_by_title_with_inflection(self):
        own, how, _ = self.index.prematch(self.page([("vnútorný reflektor", 50)]))   # skloňovanie: reflektor ~ reflektory
        self.assertEqual((own, how), ("/reflektory/vnutorne-reflektory/c12", "text"))

    def test_unmatched_gets_candidates(self):
        own, how, cands = self.index.prematch(self.page([("sekčné záhradné brány na mieru", 50)]))
        self.assertIsNone(own)
        self.assertEqual(cands[0][0], "/zahradne-brany/c2")


class GapMeaning(unittest.TestCase):
    def test_hint_pattern(self):
        page = lambda url, kw: {"url": url, "top_keywords": [kw]}
        self.assertEqual(cg.hint_pattern(page("https://x.sk/blog/ako-vybrat-reflektor", "ako vybrať reflektor"), set()), "howto")
        self.assertEqual(cg.hint_pattern(page("https://x.sk/magazin/trendy-2026", "trendy bývanie"), set()), "content")
        self.assertEqual(cg.hint_pattern(page("https://x.sk/c/soudal-peny", "soudal pena"), {"soudal"}), "brand")
        self.assertEqual(cg.hint_pattern(page("https://x.sk/c/podokenice", "podokenice"), set()), "")

    def test_ads_action(self):
        self.assertEqual(cg.ads_action({"gap_pattern": "synonym", "stocked": "yes", "ads_landing": "/reflektory/c11",
                                        "in_account": "no"}), "pridať slová (stránka existuje)")
        self.assertEqual(cg.ads_action({"gap_pattern": "synonym", "stocked": "yes", "ads_landing": "/reflektory/c11",
                                        "in_account": "yes"}), "slová v účte už sú")
        self.assertEqual(cg.ads_action({"gap_pattern": "attribute", "stocked": "yes", "ads_landing": ""}), "po novej stránke")
        self.assertEqual(cg.ads_action({"gap_pattern": "brand", "stocked": "no", "ads_landing": ""}), "najprv sortiment")
        self.assertEqual(cg.ads_action({"gap_pattern": "howto", "stocked": "n/a"}), "remarketing z obsahu")

    def test_stocked_hint(self):
        prods = [cg.stems("Vonkajšie reflektory hliníkové biela"), cg.stems("Vnútorné žiarovky IDEAL")]
        self.assertEqual(cg.stocked_hint("hliníkový reflektor", prods), 1)
        self.assertEqual(cg.stocked_hint("podokenice", prods), 0)

    def test_validation(self):
        gaps = [{"competitor_url": "https://a.sk/x", "sum_monthly_searches": 0, "est_monthly_traffic": 0},
                {"competitor_url": "https://a.sk/reflektory", "sum_monthly_searches": 10, "est_monthly_traffic": 20}]
        problems = cg.validate(gaps, {"/reflektory"})
        self.assertEqual(len(problems), 3)


class Cost(unittest.TestCase):
    def test_plan_cost(self):
        c = cg.plan_cost(seeds=80, candidates=12, competitors=5, max_keywords=5000, manual=False)
        self.assertAlmostEqual(c["serp"], 0.16)
        self.assertAlmostEqual(c["intersection"], 0.1452)
        self.assertAlmostEqual(c["ranked"], 6 * (5 * 0.012 + 5000 * 0.00012))   # 6 domén × 0,66 $
        manual = cg.plan_cost(seeds=0, candidates=12, competitors=2, max_keywords=1000, manual=True)
        self.assertEqual(manual["serp"] + manual["intersection"], 0)

    def test_seeds_mix_cost_and_conversions(self):
        terms = [{"term": f"t{i}", "cost": 100 - i, "conv": 0} for i in range(10)] + \
                [{"term": "cheap converting", "cost": 1, "conv": 5}]
        seeds = cg.pick_seeds(terms, 4)
        self.assertEqual(seeds, ["t0", "t1", "t2", "cheap converting"])

    def test_seeds_same_words_once(self):
        terms = [{"term": "vonkajšie reflektory", "cost": 50, "conv": 3}, {"term": "reflektory vonkajsie", "cost": 40, "conv": 2},
                 {"term": "reflektory", "cost": 30, "conv": 1}]
        self.assertEqual(cg.pick_seeds(terms, 3), ["vonkajšie reflektory", "reflektory"])


class Candidates(unittest.TestCase):
    def test_ignore_applies_to_auction_insights(self):
        """Audit 19. 10.: porovnávač z Auction Insights sa nesmie vrátiť medzi kandidátov po filtri SERP."""
        serp = {"heureka.sk": {"serp_share": 0.9}, "hornbach.sk": {"serp_share": 0.4}}
        auction = {"heureka.sk": 0.3, "obi.sk": 0.2, "svetloshop.sk": 0.5, "bauhaus.sk": 0.1}
        cands, dropped = cg.merge_candidates(serp, auction, "svetloshop.sk", ["bauhaus."])
        self.assertEqual(set(cands), {"hornbach.sk", "obi.sk"})
        self.assertEqual(sorted(dropped), ["bauhaus.sk", "heureka.sk", "svetloshop.sk"])
        self.assertEqual(cands["obi.sk"], {"serp_share": 0.0, "auction": 0.2})


class PaidCap(unittest.TestCase):
    """Audit 19. 10.: strop útraty sa kontroluje aj pred opakovaním a zaplatená prázdna odpoveď sa neopakuje."""

    class Http:
        def __init__(self, replies):
            self.replies, self.calls = list(replies), 0

        def post(self, *_a, **_k):
            self.calls += 1
            reply = self.replies.pop(0)

            class R:
                status_code = 200

                def json(self):
                    return reply
            return R()

    def test_paid_empty_reply_not_retried(self):
        http = self.Http([{"tasks": [{"cost": 0.01, "result": None, "status_message": "partial"}]}])
        dfs = cg.DataForSEO(1.0, http=http)
        self.assertIsNone(dfs.post("x", {}, 0.01))
        self.assertEqual(http.calls, 1)
        self.assertAlmostEqual(dfs.spent, 0.01)

    def test_estimate_grows_after_expensive_reply(self):
        http = self.Http([{"tasks": [{"cost": 0.03, "result": [{"ok": 1}]}]}])
        dfs = cg.DataForSEO(0.05, http=http)
        self.assertEqual(dfs.post("x", {}, 0.01), {"ok": 1})           # stálo 3× odhad
        with self.assertRaises(RuntimeError):                         # 0,03 + 0,01 × 3 > 0,05
            dfs.post("x", {}, 0.01)
        self.assertEqual(http.calls, 1)

    def test_unpaid_error_retried_with_cap_check(self):
        import competitor_gap
        sleep, competitor_gap.time.sleep = competitor_gap.time.sleep, lambda _s: None
        try:
            http = self.Http([{"tasks": [{"cost": 0, "result": None, "status_message": "Internal SE Server Error"}]},
                              {"tasks": [{"cost": 0.002, "result": [{"ok": 2}]}]}])
            dfs = cg.DataForSEO(0.01, http=http)
            self.assertEqual(dfs.post("x", {}, 0.002), {"ok": 2})
            self.assertEqual(http.calls, 2)
        finally:
            competitor_gap.time.sleep = sleep


if __name__ == "__main__":
    unittest.main()

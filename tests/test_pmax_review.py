"""Regresné testy k scripts/pmax_review.py (index, zaradenie skupín, pokrytie, podiel zobrazení).

Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import pmax_review as pr  # noqa: E402


def m(cost: float, conv: float, value: float = 0.0) -> dict:
    return {"cost": cost, "conv": conv, "value": value, "clicks": 0, "impressions": 0}


class Index(unittest.TestCase):
    def test_roas_and_cpa(self):
        self.assertAlmostEqual(pr.index(m(100, 10, 500), "roas", 4.0), 1.25)
        self.assertAlmostEqual(pr.index(m(100, 10), "cpa", 12.0), 1.2)
        self.assertEqual(pr.index(m(100, 0), "cpa", 12.0), 0.0)
        self.assertIsNone(pr.index(m(100, 10), "cpa", None))

    def test_group_equal_to_campaign_is_on_target(self):
        # Svetloshop CZ 10/2026: jediná skupina, meradlo = ROAS kampane; bez zaokrúhlenia vyšlo 0,9999… → „zaostáva“.
        g = m(38932.17, 31.0, 74480.19)
        idx = pr.index(g, "roas", g["value"] / g["cost"])
        self.assertEqual(pr.group_tier(g, idx, 1000), "v cieli")


class Automation(unittest.TestCase):
    # Svetloshop SK 4. 11. 2026: API vracia 5 z 7 typov, dizajnové verzie obrázkov a videá z webu nenastavené.
    SVETLOSHOP = {"TEXT_ASSET_AUTOMATION": "OPTED_OUT", "FINAL_URL_EXPANSION_TEXT_ASSET_AUTOMATION": "OPTED_OUT",
             "GENERATE_IMAGE_EXTRACTION": "OPTED_OUT", "GENERATE_IMAGE_ENHANCEMENT": "OPTED_OUT",
             "GENERATE_ENHANCED_YOUTUBE_VIDEOS": "OPTED_OUT"}

    def test_unset_is_not_off(self):
        a = pr.automation_summary(self.SVETLOSHOP)
        self.assertEqual(a["on"], [])
        self.assertEqual(len(a["off"]), 5)
        self.assertEqual(a["unset"], ["dizajnové verzie obrázkov", "videá z webu"])

    def test_opted_in_and_demand_gen_type_ignored(self):
        # OSVETA: zapnuté typy; typ Demand Genu sa do 7 typov PMax nepočíta.
        a = pr.automation_summary({"GENERATE_IMAGE_EXTRACTION": "OPTED_IN", "GENERATE_VIDEOS_FROM_OTHER_ASSETS": "OPTED_IN"})
        self.assertEqual(a["on"], ["obrázky z webu"])
        self.assertEqual(len(a["unset"]), 6)

    def test_flags_only_for_feed_only(self):
        on = pr.automation_summary({"TEXT_ASSET_AUTOMATION": "OPTED_IN"})
        self.assertEqual(pr.automation_flags(on, False), [])
        self.assertIn("feed-only so zapnutou automatizáciou", pr.automation_flags(on, True))
        unset = pr.automation_summary(self.SVETLOSHOP)
        self.assertEqual(pr.automation_flags(unset, True), ["feed-only: nenastavené over v rozhraní"])
        all_off = pr.automation_summary({k: "OPTED_OUT" for k in pr.PMAX_AUTOMATION})
        self.assertEqual(pr.automation_flags(all_off, True), [])


class GroupTier(unittest.TestCase):
    def test_too_early(self):
        self.assertEqual(pr.group_tier(m(15, 2), 1.5, 10), "skoro hodnotiť")

    def test_problem_no_conversion_after_three_times_cpa(self):
        # Pravidlo výdavkov z core-ppc-reasoning.md: bez konverzie až od 3× ceny (pri 2× je nula náhodou v ~13 %).
        self.assertEqual(pr.group_tier(m(30, 0), 0.0, 10), "problém")
        self.assertEqual(pr.group_tier(m(25, 0), 0.0, 10), "skoro hodnotiť")     # 2,5× (do 22. 10. „problém“)

    def test_problem_low_index(self):
        self.assertEqual(pr.group_tier(m(200, 10), 0.7, 10), "problém")

    def test_star_needs_volume(self):
        self.assertEqual(pr.group_tier(m(100, 10), 1.3, 10), "silná")
        self.assertEqual(pr.group_tier(m(100, 4), 1.3, 10), "v cieli")   # 1,3, ale pod 5 konverziami

    def test_behind(self):
        self.assertEqual(pr.group_tier(m(100, 10), 0.9, 10), "zaostáva")


class Coverage(unittest.TestCase):
    def test_flags(self):
        flags = dict((f, s) for f, n, s in pr.coverage_flags({"HEADLINE": 2, "DESCRIPTION": 3, "LONG_HEADLINE": 2,
                                                              "MARKETING_IMAGE": 4, "SQUARE_MARKETING_IMAGE": 4,
                                                              "PORTRAIT_MARKETING_IMAGE": 2, "YOUTUBE_VIDEO": 1},
                                                             brand_on_campaign=True))
        self.assertEqual(flags["HEADLINE"], "❌")          # pod minimom 3
        self.assertEqual(flags["DESCRIPTION"], "⚠️")       # pod cieľom 4
        self.assertNotIn("LOGO", flags)                    # brand guidelines: logo je na kampani
        self.assertNotIn("BUSINESS_NAME", flags)

    def test_logo_checked_without_brand_guidelines(self):
        flags = {f for f, n, s in pr.coverage_flags({}, brand_on_campaign=False)}
        self.assertIn("LOGO", flags)
        self.assertIn("BUSINESS_NAME", flags)


class Serving(unittest.TestCase):
    def test_low_served(self):
        assets = [{"field": "HEADLINE", "label": "A", "impressions": 900},
                  {"field": "HEADLINE", "label": "B", "impressions": 80},
                  {"field": "HEADLINE", "label": "C", "impressions": 20},
                  {"field": "DESCRIPTION", "label": "D", "impressions": 500}]   # len jeden popis → nehodnotí sa
        out = pr.serving(assets)
        self.assertEqual(out["HEADLINE"][0][0], "A")
        self.assertTrue(out["HEADLINE"][2][2])             # C má 2 %
        self.assertFalse(out["HEADLINE"][1][2])            # B má 8 %
        self.assertNotIn("DESCRIPTION", out)


class Placements(unittest.TestCase):
    def test_flag_suspect_domains(self):
        # Novostav 10/2026: bezcenné domény na .shop / .top / .online a náhodné názvy.
        self.assertEqual(pr.placement_flag("WEBSITE", "xqpzee.shop"), "koncovka .shop")
        self.assertEqual(pr.placement_flag("WEBSITE", "https://www.okieu.top/clanok"), "koncovka .top")
        self.assertEqual(pr.placement_flag("WEBSITE", "xqpzee.com"), "náhodný názov")
        self.assertEqual(pr.placement_flag("MOBILE_APPLICATION", "1-333903271"), "aplikácia")

    def test_no_flag_for_home_and_ordinary_sites(self):
        self.assertIsNone(pr.placement_flag("WEBSITE", "aktuality.sk"))
        self.assertIsNone(pr.placement_flag("WEBSITE", "idnes.cz"))
        self.assertIsNone(pr.placement_flag("WEBSITE", "weather.com"))
        self.assertIsNone(pr.placement_flag("WEBSITE", "techcrunch.com"))   # dlhý názov so spoluhláskami
        self.assertIsNone(pr.placement_flag("YOUTUBE_VIDEO", "abc123"))

    def test_summary_skips_already_excluded(self):
        rows = [{"type": "WEBSITE", "url": "xqpzee.shop", "name": "", "impressions": 300},
                {"type": "WEBSITE", "url": "okieu.top", "name": "", "impressions": 100},
                {"type": "WEBSITE", "url": "aktuality.sk", "name": "", "impressions": 600}]
        s = pr.summarize_placements(rows, excluded={"okieu.top"})
        self.assertEqual(s["total"], 1000)
        self.assertEqual([r["url"] for r in s["flagged"]], ["xqpzee.shop"])
        self.assertAlmostEqual(s["flagged_share"], 0.3)
        self.assertTrue(next(r for r in s["rows"] if r["url"] == "okieu.top")["excluded"])
        self.assertEqual(s["rows"][0]["url"], "aktuality.sk")              # zoradené podľa zobrazení


if __name__ == "__main__":
    unittest.main()

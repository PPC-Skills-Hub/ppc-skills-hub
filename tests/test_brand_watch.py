"""Regresné testy k scripts/brand_watch.py a k dobiehaniu konverzií v change_impact.py. Bez API a bez zápisov."""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import brand_watch as bw  # noqa: E402
import change_impact as ci  # noqa: E402
from landing_page_priority import is_brand_campaign  # noqa: E402


def summary(clicks=100, cpc=0.2, share=0.95, top=0.9, lost=0.0):
    return {"clicks": clicks, "cost": clicks * (cpc or 0), "cpc": cpc, "is": share, "abs_top": top, "budget_lost": lost}


class Windows(unittest.TestCase):
    def test_full_weeks_ending_last_sunday(self):
        # 5. 11. 2026 je štvrtok, posledná celá nedeľa 1. 11.
        self.assertEqual(bw.windows(date(2026, 11, 5)),
                         (date(2026, 9, 7), date(2026, 10, 4), date(2026, 10, 5), date(2026, 11, 1)))

    def test_monday_uses_yesterday(self):
        self.assertEqual(bw.windows(date(2026, 11, 2))[3], date(2026, 11, 1))

    def test_sunday_is_not_complete_yet(self):
        self.assertEqual(bw.windows(date(2026, 11, 1))[3], date(2026, 10, 25))


class BrandCampaign(unittest.TestCase):
    def test_nonbrand_is_not_brand(self):
        # Kontrola 4. 11. tým započítala nebrandovú kampaň notebookbazar do brandu.
        for name in ("s_conv_sk_nonbrand-bazar-notebooky_evergreen", "s_conv_maxcv_sk_nonbrand-x", "Search non-brand"):
            self.assertFalse(is_brand_campaign(name, bw.BRAND_WORDS), name)

    def test_brand_names(self):
        for name in ("s_conv_tis95_sk_brand", "SEA | tIS 95% | Brand", "Značka SK"):
            self.assertTrue(is_brand_campaign(name, bw.BRAND_WORDS), name)


class Summarize(unittest.TestCase):
    def test_shares_weighted_by_eligible_impressions(self):
        rows = [{"impressions": 90, "clicks": 9, "cost": 9.0, "is": 0.9, "budget_lost": 0.0, "abs_top": 0.8},
                {"impressions": 10, "clicks": 1, "cost": 1.0, "is": 0.1, "budget_lost": 0.5, "abs_top": 0.0}]
        s = bw.summarize(rows)      # oprávnené 100 a 100
        self.assertAlmostEqual(s["is"], 0.5)
        self.assertAlmostEqual(s["budget_lost"], 0.25)
        self.assertAlmostEqual(s["abs_top"], 0.4)
        self.assertAlmostEqual(s["cpc"], 1.0)

    def test_no_share_data(self):
        s = bw.summarize([{"impressions": 5, "clicks": 0, "cost": 0.0, "is": 0.0, "budget_lost": 0.0, "abs_top": 0.0}])
        self.assertIsNone(s["is"])
        self.assertIsNone(s["cpc"])


class Flags(unittest.TestCase):
    def test_quiet(self):
        self.assertEqual(bw.flags(summary(), summary()), [])

    def test_all_thresholds(self):
        self.assertEqual(bw.flags(summary(), summary(cpc=0.25, share=0.89, top=0.8, lost=0.1)),
                         ["cpc", "abs_top", "is", "budget"])

    def test_just_below_thresholds(self):
        self.assertEqual(bw.flags(summary(), summary(cpc=0.249, share=0.90, top=0.81, lost=0.09)), [])

    def test_few_clicks_are_not_judged(self):
        self.assertEqual(bw.flags(summary(), summary(clicks=29, cpc=1.0, share=0.5)), [])

    def test_new_campaign_without_earlier_clicks_judges_only_share(self):
        self.assertEqual(bw.flags(summary(clicks=0, cpc=None, share=None, top=None, lost=None),
                                  summary(cpc=1.0, share=0.5)), ["is"])


class Changes(unittest.TestCase):
    ARCHIVE = [{"kampan_id": "1", "paka": "rozpocet", "cas": "2026-09-21 10:00", "pred": "5", "po": "8"},
               {"kampan_id": "1", "paka": "nazov", "cas": "2026-10-12 10:00", "pred": "a", "po": "b"},
               {"kampan_id": "2", "paka": "rozpocet", "cas": "2026-10-12 10:00", "pred": "1", "po": "2"},
               {"kampan_id": "1", "paka": "rozpocet", "cas": "2026-01-01 10:00", "pred": "1", "po": "2"}]

    def test_only_real_changes_of_brand_campaigns_in_window(self):
        found = bw.own_changes(self.ARCHIVE, {"1"}, date(2026, 9, 7), date(2026, 11, 1))
        self.assertEqual([r["cas"][:10] for r in found], ["2026-09-21"])

    def test_next_step_order(self):
        self.assertIn("Bez nálezu", bw.next_step([], []))
        self.assertIn("rozpočet", bw.next_step(["cpc", "budget"], self.ARCHIVE))
        self.assertIn("naše zmeny", bw.next_step(["cpc"], self.ARCHIVE))
        self.assertIn("nič nemenili", bw.next_step(["cpc"], []))


class SettledLag(unittest.TestCase):
    def test_long_tail_extends_beyond_seven_days(self):
        # Vzor notebookbazar: 18 % konverzií po 7 dňoch, 95 % až v košíku 14–21 dní.
        self.assertEqual(ci.settled_lag_days({1: 60, 7: 22, 14: 10, 21: 5, 30: 3}), 21)

    def test_same_day_is_at_least_one(self):
        self.assertEqual(ci.settled_lag_days({1: 40}), 1)

    def test_few_conversions_are_not_used(self):
        self.assertIsNone(ci.settled_lag_days({1: 20, 30: 9}))
        self.assertIsNone(ci.settled_lag_days({}))


class ResolveLag(unittest.TestCase):
    class Fake:
        """ga.search s jedným košíkom; zistí aj, či skript zbytočne volal API."""
        def __init__(self, bucket, conversions, name="kampan"):
            self.calls = 0
            self.row = type("R", (), {
                "campaign": type("C", (), {"name": name}),
                "segments": type("S", (), {"conversion_lag_bucket": type("B", (), {"name": bucket})}),
                "metrics": type("M", (), {"conversions": conversions})})

        def search(self, customer_id, query):
            self.calls += 1
            return [self.row]

    def test_explicit_value_skips_api(self):
        fake = self.Fake("ONE_TO_TWO_DAYS", 100)
        self.assertEqual(ci.resolve_lag(fake, "1", date(2026, 11, 5), None, 10)[0], 10)
        self.assertEqual(fake.calls, 0)

    def test_from_account(self):
        self.assertEqual(ci.resolve_lag(self.Fake("TEN_TO_ELEVEN_DAYS", 100), "1", date(2026, 11, 5), None, None)[0], 11)

    def test_default_when_thin(self):
        days, source = ci.resolve_lag(self.Fake("TEN_TO_ELEVEN_DAYS", 5), "1", date(2026, 11, 5), None, None)
        self.assertEqual(days, ci.LAG_DEFAULT)
        self.assertIn("predvolené", source)

    def test_prefix_of_shared_account(self):
        fake = self.Fake("TEN_TO_ELEVEN_DAYS", 100, name="iny_klient")
        self.assertEqual(ci.fetch_lag(fake, "1", date(2026, 11, 5), "notebookbazar"), {})


if __name__ == "__main__":
    unittest.main()

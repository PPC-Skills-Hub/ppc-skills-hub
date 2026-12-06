"""Regresné testy k scripts/display_video_review.py (umiestnenia, aplikácie a YouTube, video, Demand Gen).

Modelové prípady sú z účtov 1. 11. 2026 (Svetloshop HU, Pekarex, OSVETA, Svetloshop SK). Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import display_video_review as dv  # noqa: E402


def plc(cost=0.0, conv=0.0, clicks=0, impressions=1000, kind="WEBSITE", url="example.com", placement=""):
    return {"cost": cost, "conv": conv, "clicks": clicks, "impressions": impressions, "type": kind, "url": url,
            "placement": placement or url, "value": 0.0}


class Goal(unittest.TestCase):
    def test_strategy_decides_before_account(self):
        self.assertEqual(dv.campaign_goal("MAXIMIZE_CONVERSIONS", None), "conv")
        self.assertEqual(dv.campaign_goal("TARGET_CPV", "value"), "awareness")

    def test_click_strategy_follows_account_metric(self):
        # Svetloshop HU: Display remarketing na Max. kliknutiach, e-shop → hodnotí sa cez konverzie.
        self.assertEqual(dv.campaign_goal("TARGET_SPEND", "value"), "conv")
        # OSVETA, Pekarex: bez poľa metric → dosah a návštevnosť.
        self.assertEqual(dv.campaign_goal("MANUAL_CPC", None), "awareness")
        self.assertEqual(dv.campaign_goal("MANUAL_CPC", None, "conv"), "conv")

    def test_clicks_paid(self):
        self.assertTrue(dv.clicks_paid("MANUAL_CPC", "awareness"))
        self.assertFalse(dv.clicks_paid("TARGET_CPM", "awareness"))


class ReferenceCpa(unittest.TestCase):
    account = {"cost": 1000.0, "conv": 40.0, "value": 4000.0}

    def test_order(self):
        self.assertEqual(dv.reference_cpa({"tcpa": 12.0}, 20.0, None, self.account), (12.0, "tCPA kampane"))
        self.assertEqual(dv.reference_cpa({}, 20.0, None, self.account)[0], 20.0)
        # tROAS 4 pri hodnote konverzie 100 → cena za konverziu, pri ktorej sa plní cieľ, je 25.
        self.assertAlmostEqual(dv.reference_cpa({"troas": 4.0}, None, None, self.account)[0], 25.0)
        self.assertEqual(dv.reference_cpa({}, None, None, self.account)[0], 25.0)

    def test_no_conversions(self):
        self.assertIsNone(dv.reference_cpa({}, None, None, {"cost": 10.0, "conv": 0.0, "value": 0.0})[0])


class ClassifyPlacement(unittest.TestCase):
    def test_converting_placement_is_protected(self):
        # Svetloshop HU: comfortweather.com CTR 6,4 %, ale 8 z 12 konverzií kampane.
        p = plc(cost=12658, conv=8, clicks=249, impressions=3890)
        self.assertEqual(dv.classify_placement(p, 8611, "conv", True), "protect")

    def test_three_times_cpa_not_one(self):
        # 1× bez konverzie je náhoda v ~37 % prípadov → len sledovať; vylúčiť až od 3×.
        self.assertEqual(dv.classify_placement(plc(cost=30, clicks=1, impressions=5000), 25, "conv", True), "watch")
        self.assertEqual(dv.classify_placement(plc(cost=80, clicks=1, impressions=5000), 25, "conv", True), "exclude_spend")

    def test_accidental_clicks_need_five(self):
        self.assertEqual(dv.classify_placement(plc(cost=1, clicks=2, impressions=20), 25, "conv", True), "tail")
        p = plc(cost=1.65, clicks=17, impressions=111, url="minigame.com")   # OSVETA GDN PL
        self.assertEqual(dv.classify_placement(p, None, "awareness", True), "exclude_clicks")

    def test_cpm_campaign_has_no_accidental_rule(self):
        p = plc(cost=1, clicks=10, impressions=100)
        self.assertEqual(dv.classify_placement(p, None, "awareness", False), "tail")

    def test_youtube_channel_is_judged_by_type_not_one_by_one(self):
        # Pekarex Demand Gen: 64 kanálov s CTR nad 5 % po centoch; kliky robí formát, nie kanál.
        p = plc(cost=0.14, clicks=12, impressions=214, kind="YOUTUBE_CHANNEL", url="youtube.com/channel/UCx")
        self.assertEqual(dv.classify_placement(p, None, "awareness", True), "tail")

    def test_google_properties_never_listed(self):
        p = plc(cost=500, clicks=49, impressions=7000, url="youtube.com")
        self.assertEqual(dv.classify_placement(p, 25, "conv", True), "google")
        self.assertEqual(dv.classify_placement(plc(cost=500, kind="GOOGLE_PRODUCTS", url="discover.google.com"),
                                               25, "conv", True), "google")


class ExclusionEntry(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(dv.exclusion_entry(plc(url="https://www.dreametrip.com/a")), "dreametrip.com")
        app = plc(kind="MOBILE_APPLICATION", url="", placement="2-com.moneytracker.wallet")
        self.assertEqual(dv.exclusion_entry(app), "mobileapp::2-com.moneytracker.wallet")
        app2 = plc(kind="MOBILE_APPLICATION", url="", placement="mobileapp::2-com.x")
        self.assertEqual(dv.exclusion_entry(app2), "mobileapp::2-com.x")
        yt = plc(kind="YOUTUBE_CHANNEL", url="youtube.com/channel/UCabc")
        self.assertEqual(dv.exclusion_entry(yt), "youtube.com/channel/UCabc")


class Scores(unittest.TestCase):
    def test_placement_score(self):
        self.assertEqual(dv.placement_score(1, 100), "pass")
        self.assertEqual(dv.placement_score(10, 100), "warn")
        self.assertEqual(dv.placement_score(20, 100), "fail")
        self.assertEqual(dv.placement_score(0, 0), "na")


class TypeFinding(unittest.TestCase):
    def test_apps_below_click_share(self):
        # Svetloshop HU: aplikácie 14 % klikov pri CTR 4,7× weby → len informácia.
        by_type = {"WEBSITE": {"clicks": 882, "impressions": 55472, "conv": 12, "cost": 45660},
                   "MOBILE_APPLICATION": {"clicks": 145, "impressions": 1946, "conv": 0, "cost": 3513},
                   "YOUTUBE_CHANNEL": {"clicks": 14, "impressions": 103, "conv": 0, "cost": 624}}
        f = dv.type_finding(by_type)
        self.assertFalse(f["flag"])
        self.assertAlmostEqual(f["ratio"], 4.7, places=1)

    def test_youtube_clicks_on_click_campaign(self):
        # Pekarex Demand Gen na Max. kliknutiach: YouTube 82 % klikov, CTR 7,03 % oproti 0,99 %, 1 konverzia.
        by_type = {"WEBSITE": {"clicks": 2450, "impressions": 247475, "conv": 0, "cost": 57.4},
                   "YOUTUBE_CHANNEL": {"clicks": 11107, "impressions": 157994, "conv": 1, "cost": 66.4}}
        self.assertIsNone(dv.type_finding(by_type, "YOUTUBE_CHANNEL", judge_conv=True))
        f = dv.type_finding(by_type, "YOUTUBE_CHANNEL", judge_conv=False)
        self.assertTrue(f["flag"])


class Video(unittest.TestCase):
    @staticmethod
    def ad(ad_id, impressions, views, fmt="INSTREAM_SKIPPABLE", q=(0.8, 0.5, 0.45, 0.4), cost=10.0):
        return {"ad_id": ad_id, "impressions": impressions, "views": views, "format": fmt, "q": q, "cost": cost}

    def test_view_rate_is_sum_not_average(self):
        rows = [self.ad(1, 1000, 500), self.ad(2, 9000, 900)]
        self.assertAlmostEqual(dv.view_rate(rows), 0.14)

    def test_weak_ad_inside_format(self):
        rows = [self.ad(1, 6000, 2640), self.ad(2, 5000, 900), self.ad(3, 500, 10)]
        weak = dv.weak_ads(rows)
        self.assertEqual([w["ad_id"] for w in weak], [2])      # 3 má pod 1 000 zobrazení

    def test_single_ad_format_is_not_compared(self):
        # Pekarex: Shorts 2,3 % a in-stream 44 % sú rôzne skupiny, jedna reklama v skupine sa neporovnáva.
        self.assertEqual(dv.weak_ads([self.ad(1, 22328, 514, "SHORTS")]), [])

    def test_bumper_uses_completion(self):
        rows = [self.ad(1, 12849, 0, "BUMPER", (0.94, 0.9, 0.89, 0.88)),
                self.ad(2, 5000, 0, "BUMPER", (0.6, 0.5, 0.45, 0.40))]
        weak = dv.weak_ads(rows)
        self.assertEqual([w["ad_id"] for w in weak], [2])
        self.assertEqual(weak[0]["measure"], "dopozeranie")

    def test_biggest_drop(self):
        self.assertEqual(dv.biggest_drop((0.09, 0.03, 0.01, 0.01))[0], "začiatok → 25 %")
        self.assertEqual(dv.biggest_drop((0.80, 0.51, 0.47, 0.44))[0], "25 → 50 %")

    def test_partners(self):
        # OSVETA YT PL: partneri 28 % nákladov s vyššou mierou ako YouTube → bez nálezu.
        nets = {"YOUTUBE": {"cost": 556, "views": 39095, "impressions": 145301},
                "CONTENT": {"cost": 217, "views": 25375, "impressions": 44309}}
        self.assertFalse(dv.partner_finding(nets)["flag"])
        nets["CONTENT"]["views"] = 2000
        self.assertTrue(dv.partner_finding(nets)["flag"])


class DemandGen(unittest.TestCase):
    def test_allowed_networks(self):
        self.assertIsNone(dv.allowed_networks("ALL_CHANNELS", {}))
        self.assertEqual(dv.allowed_networks("ALL_OWNED_AND_OPERATED_CHANNELS", {}), {"YOUTUBE", "DISCOVER", "GMAIL"})
        sel = {"youtube_in_feed": True, "youtube_in_stream": True, "youtube_shorts": True, "discover": True,
               "gmail": False, "display": False}
        self.assertEqual(dv.allowed_networks("UNSPECIFIED", sel), {"YOUTUBE", "DISCOVER"})

    def test_channel_gap(self):
        self.assertEqual(dv.channel_gap({"YOUTUBE", "DISCOVER"}, {"CONTENT": 2.0, "YOUTUBE": 1.0}), ["CONTENT"])
        self.assertEqual(dv.channel_gap(None, {"CONTENT": 2.0}), [])

    def test_creative_flags(self):
        base = {"type": "DEMAND_GEN_MULTI_ASSET_AD", "headlines": 5, "square": 1, "portrait": 0, "videos": 0}
        self.assertEqual(dv.creative_flags(base), ["bez obrázka na výšku"])
        self.assertEqual(dv.creative_flags({"type": "DEMAND_GEN_VIDEO_RESPONSIVE_AD", "videos": 1}), ["jedno video"])

    def test_budget_is_information(self):
        # Svetloshop SK: 15 €/deň pri cene za konverziu 25 € = 0,6×; pod 10× hlási, do výsledku sa nepočíta.
        b = dv.budget_check(15, None, 25)
        self.assertTrue(b["flag"] and b["estimate"])
        res, _ = dv.dg_result({"cost": 47, "conv": 0}, 25, None, "conv", 30, 0, young=True)
        self.assertEqual(res, "pass")

    def test_dg_result_rules(self):
        self.assertEqual(dv.dg_result({"cost": 80, "conv": 0}, 25, None, "conv", 30, 0)[0], "fail")
        self.assertEqual(dv.dg_result({"cost": 40, "conv": 40}, 25, None, "conv", 30, 0)[0], "pass")
        self.assertEqual(dv.dg_result({"cost": 40, "conv": 10}, 25, None, "conv", 30, 0)[0], "warn")
        self.assertEqual(dv.dg_result({"cost": 40, "conv": 40}, 25, 0.6, "conv", 30, 0)[0], "warn")   # 1 > 1,5 × 0,6
        self.assertEqual(dv.dg_result({"cost": 300, "conv": 1}, None, None, "awareness", 30, 1)[0], "fail")

    def test_threshold_uses_last_30_days_not_report_window(self):
        """Audit 5. 11. 2026, nález 6: 60 konverzií za 90 dní (20 mesačne) prešlo prahom 30 bez poznámky."""
        res, notes = dv.dg_result({"cost": 600, "conv": 60}, 25, None, "conv", 30, 0, conv_30=20.0)
        self.assertEqual(res, "warn")
        self.assertIn("20 konverzií za posledných 30 dní, pod prahom 30: bez cieľa", notes[0])
        # Krátke okno (7 dní, 10 konverzií) pri 40 za 30 dní: prah splnený.
        self.assertEqual(dv.dg_result({"cost": 70, "conv": 10}, 25, None, "conv", 30, 0, conv_30=40.0), ("pass", []))

    def test_existing_target_below_threshold_is_not_told_to_drop_it(self):
        _, notes = dv.dg_result({"cost": 600, "conv": 60}, 25, 25, "conv", 30, 0, conv_30=20.0, own_target=True)
        self.assertIn("cieľ automaticky nerušiť", notes[0])
        self.assertNotIn("bez cieľa", notes[0])



# ---------- nález 5 auditu 5. 11. 2026: mäkké akcie v rozhodovaní ----------
import contextlib  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import tempfile  # noqa: E402
from types import SimpleNamespace as NS  # noqa: E402
from unittest import mock  # noqa: E402


def m_(cost=0.0, conv=0.0, value=0.0, clicks=0, impressions=0):
    return NS(cost_micros=cost * 1e6, conversions=conv, conversions_value=value, clicks=clicks, impressions=impressions,
              view_through_conversions=0, video_trueview_views=0)


def seg(category="PURCHASE", network="CONTENT"):
    return NS(conversion_action_category=NS(name=category), ad_network_type=NS(name=network), date="2026-10-20")


class SoftHarden(unittest.TestCase):
    def test_cart_alone_no_longer_protects_placement(self):
        """Umiestnenie za 60 pri referenčnej cene 10, bez nákupu, s jedným primárným košíkom → bolo „protect“."""
        p = plc(cost=60, conv=1, clicks=10, impressions=5000)
        soft = dv.soft_by([NS(segments=seg("ADD_TO_CART"), metrics=m_(conv=1))], lambda r: "k")
        dv.subtract_soft(p, soft["k"])
        self.assertEqual((p["conv"], p["soft"]), (0.0, 1.0))
        self.assertEqual(dv.classify_placement(p, 10, "conv", True), "exclude_spend")

    def test_purchase_rows_are_not_soft_and_missing_entry_is_ignored(self):
        soft = dv.soft_by([NS(segments=seg("PURCHASE"), metrics=m_(conv=3))], lambda r: "k")
        self.assertEqual(dict(soft), {})
        dv.subtract_soft(None, {"conv": 1.0, "value": 0.0})   # mäkká akcia na riadku, ktorý v hlavnom dotaze nie je


class FakeGa:
    """Falošná GoogleAdsService pre celý beh main(): Display kampaň a jedno umiestnenie s jediným košíkom."""

    CAMPAIGN = NS(id=1, name="d_conv_tcpa10_sk_test", advertising_channel_type=NS(name="DISPLAY"),
                  bidding_strategy_type=NS(name="TARGET_CPA"), target_cpa=NS(target_cpa_micros=10e6),
                  maximize_conversions=NS(target_cpa_micros=0), target_roas=NS(target_roas=0),
                  maximize_conversion_value=NS(target_roas=0), network_settings=NS(target_content_network=False))

    def search(self, customer_id, query):
        frm = re.search(r"FROM (\w+)", query).group(1)
        soft = "conversion_action_category" in query
        if frm == "customer":
            return [NS(customer=NS(currency_code="EUR", descriptive_name="Test"))]
        if frm == "campaign" and "campaign_budget.amount_micros" in query:
            return [NS(campaign=self.CAMPAIGN, campaign_budget=NS(amount_micros=20e6),
                       metrics=m_(cost=300, conv=11, clicks=200, impressions=50000))]
        if frm == "campaign" and soft:   # 10 nákupov + 1 košík v kampani
            return [NS(campaign=self.CAMPAIGN, segments=seg("PURCHASE"), metrics=m_(conv=10)),
                    NS(campaign=self.CAMPAIGN, segments=seg("ADD_TO_CART"), metrics=m_(conv=1))]
        if frm == "group_placement_view":
            g = NS(placement_type=NS(name="WEBSITE"), display_name="spam.example", target_url="spam.example",
                   placement="spam.example")
            if soft:
                return [NS(campaign=NS(id=1), group_placement_view=g, segments=seg("ADD_TO_CART"), metrics=m_(conv=1))]
            return [NS(campaign=NS(id=1), group_placement_view=g, metrics=m_(cost=60, conv=1, clicks=10, impressions=5000))]
        return []


class MainSoftActions(unittest.TestCase):
    def test_full_run_lists_cart_only_placement_for_exclusion(self):
        """Celé zostavenie vstupov (audit 5. 11. 2026, nález 5): umiestnenie s jediným košíkom nie je chránené."""
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "out.json"
            argv = ["display_video_review.py", "--customer-id", "123", "--login-customer-id", "1", "--json", str(out_path)]
            with mock.patch.object(dv, "build_client", return_value=NS(get_service=lambda name: FakeGa())), \
                    mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()) as stdout:
                self.assertEqual(dv.main(), 0)
            out = json.loads(out_path.read_text(encoding="utf-8"))
        placement = out["placements"][0]
        self.assertEqual((placement["conv"], placement["soft"], placement["cls"]), (0.0, 1.0, "exclude_spend"))
        self.assertEqual(out["campaigns"][0]["m"]["conv"], 10.0)
        self.assertIn("Mäkké akcie v konverziách za okno: košík 1,0", stdout.getvalue())


# ---------- nález 2 auditu 5. 11. 2026: spoločný zoznam vylúčení ----------
def plc2(cid, url, cls, cost=60.0, conv=0.0):
    return {**plc(cost=cost, conv=conv, url=url), "campaign_id": cid, "cls": cls}


class SplitExclusions(unittest.TestCase):
    def test_converting_elsewhere_stays_off_shared_list(self):
        """Web v A za 60 pri cieľovej cene 10 bez konverzie, v B 4 konverzie → bol v spoločnom zozname."""
        a, b = plc2(1, "web.example", "exclude_spend"), plc2(2, "web.example", "protect", cost=30, conv=4)
        other = plc2(1, "spam.example", "exclude_spend")
        shared, conflicts = dv.split_exclusions([a, other], [a, b, other])
        self.assertEqual(shared, ["spam.example"])
        self.assertEqual([(c["entry"], c["campaign_ok"], len(c["protect"])) for c in conflicts], [("web.example", [1], 1)])

    def test_converting_subdomain_blocks_domain_even_in_same_campaign(self):
        a, sub = plc2(1, "example.com", "exclude_spend"), plc2(1, "m.example.com", "protect", conv=2)
        shared, conflicts = dv.split_exclusions([a], [a, sub])
        self.assertEqual((shared, conflicts[0]["campaign_ok"]), ([], []))

    def test_similar_domain_is_not_subdomain(self):
        a, other = plc2(1, "example.com", "exclude_spend"), plc2(2, "badexample.com", "protect", conv=2)
        self.assertEqual(dv.split_exclusions([a], [a, other]), (["example.com"], []))


class FakeGaTwoCampaigns(FakeGa):
    """Dve Display kampane s tým istým webom: v A bez konverzie za 60 (tCPA 10), v B so 4 nákupmi."""

    def campaign(self, cid):
        return NS(**{**vars(self.CAMPAIGN), "id": cid, "name": f"d_conv_tcpa10_sk_{'ab'[cid - 1]}"})

    def search(self, customer_id, query):
        frm = re.search(r"FROM (\w+)", query).group(1)
        soft = "conversion_action_category" in query
        if frm == "campaign" and "campaign_budget.amount_micros" in query:
            return [NS(campaign=self.campaign(cid), campaign_budget=NS(amount_micros=20e6),
                       metrics=m_(cost=300, conv=10, clicks=200, impressions=50000)) for cid in (1, 2)]
        if frm == "campaign" and soft:
            return []
        if frm == "group_placement_view" and not soft:
            g = NS(placement_type=NS(name="WEBSITE"), display_name="web.example", target_url="web.example",
                   placement="web.example")
            return [NS(campaign=NS(id=1), group_placement_view=g, metrics=m_(cost=60, clicks=10, impressions=5000)),
                    NS(campaign=NS(id=2), group_placement_view=g, metrics=m_(cost=30, conv=4, clicks=10, impressions=5000))]
        return super().search(customer_id, query) if frm == "customer" else []


class MainSharedList(unittest.TestCase):
    def test_full_run_keeps_conflict_out_of_shared_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "out.json"
            argv = ["display_video_review.py", "--customer-id", "123", "--login-customer-id", "1", "--json", str(out_path)]
            with mock.patch.object(dv, "build_client", return_value=NS(get_service=lambda name: FakeGaTwoCampaigns())), \
                    mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()) as stdout:
                self.assertEqual(dv.main(), 0)
            out = json.loads(out_path.read_text(encoding="utf-8"))
        self.assertEqual(out["exclude_shared"], [])
        self.assertEqual([c["entry"] for c in out["exclude_conflicts"]], ["web.example"])
        text = stdout.getvalue()
        self.assertIn("**Len na úrovni kampane**", text)
        self.assertIn("| web.example | d_conv_tcpa10_sk_a | 60,00 | d_conv_tcpa10_sk_b | 4,0 |", text)
        self.assertNotIn("**Zoznam na vloženie**", text)
        self.assertNotIn("Umiestnenie s konverziou na žiadnom zozname nie je", text)


if __name__ == "__main__":
    unittest.main()

"""Regresné testy k scripts/audience_review.py (test segmentu, zoznamy, Customer Match, demografia).

Modelové prípady sú z účtov 1. 11. 2026 (90 dní). Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import audience_review as ar  # noqa: E402


class Poisson(unittest.TestCase):
    def test_cdf(self):
        self.assertAlmostEqual(ar.poisson_cdf(0, 3.0), 0.0498, places=4)
        self.assertEqual(ar.poisson_cdf(-1, 3.0), 0.0)
        self.assertEqual(ar.poisson_cdf(2, 0.0), 1.0)

    def test_large_counts_do_not_overflow(self):
        # Brand so stovkami konverzií: pôvodný súčet s lam**i pretiekol.
        self.assertAlmostEqual(ar.poisson_cdf(400, 400.0), 0.513, places=2)


class SegmentTest(unittest.TestCase):
    def test_exclude_needs_three_expected(self):
        # Vekový segment v Shoppingu: 0 konverzií pri 4,2 očakávaných.
        t = ar.segment_test(41669, 0, 41669 * 10, 42)
        self.assertEqual(t["verdict"], "exclude")
        self.assertEqual(ar.segment_test(100, 0, 1000, 20)["verdict"], "thin")     # očakávané 2

    def test_costly_and_strong(self):
        # Display remarketing: 3 konverzie pri 13,5 očakávaných.
        self.assertEqual(ar.segment_test(24122, 3, 89300, 50)["verdict"], "costly")
        # Záujmový segment: 14,5 konverzie pri 4,4 očakávaných.
        self.assertEqual(ar.segment_test(6720, 14.5, 89158, 57.9)["verdict"], "strong")

    def test_inline(self):
        self.assertEqual(ar.segment_test(1000, 10, 10000, 100)["verdict"], "inline")

    def test_by_chance(self):
        # 67 segmentov publík → ~3,4 náhodných nálezov; 2 nájdené sú v pásme náhody.
        self.assertAlmostEqual(ar.by_chance(67), 3.35)

    def test_chance_text(self):
        self.assertEqual(ar.chance_text(0.0004), "pod 0,1 %")
        self.assertEqual(ar.chance_text(0.021), "2,1 %")
        self.assertEqual(ar.chance_text(None), "—")


class Lists(unittest.TestCase):
    @staticmethod
    def ul(**kw):
        base = {"type": "RULE_BASED", "size_search": 0, "size_display": 0, "membership": "OPEN", "status": "ENABLED"}
        return {**base, **kw}

    def test_can_serve(self):
        # Zoznam starej domény 0 / 0 → nebeží; zoznam hlavnej domény 2 000 / 4 500 → beží.
        self.assertFalse(ar.can_serve(self.ul()))
        self.assertTrue(ar.can_serve(self.ul(size_search=2000, size_display=4500)))
        self.assertTrue(ar.can_serve(self.ul(size_search=40, size_display=190)))   # stačí jedna sieť

    def test_lookalike_has_no_size(self):
        # Lookalike segmenty Demand Gen vracajú 0, nie je to nález.
        self.assertIsNone(ar.can_serve(self.ul(type="LOOKALIKE")))
        self.assertIsNone(ar.can_serve(self.ul(type="SIMILAR")))

    def test_collecting(self):
        self.assertTrue(ar.is_collecting(self.ul()))
        self.assertFalse(ar.is_collecting(self.ul(membership="CLOSED")))
        self.assertFalse(ar.is_collecting(self.ul(status="DISABLED")))

    def test_all_visitors(self):
        self.assertTrue(ar.is_all_visitors("All Visitors - svetloshop.sk - 30 Days"))
        self.assertTrue(ar.is_all_visitors("Všetci návštevníci (AdWords)"))
        self.assertFalse(ar.is_all_visitors("Pekárske produkty 180d"))


class ListReadiness(unittest.TestCase):
    @staticmethod
    def ul(name, life=30, serve=True, collecting=True):
        return {"name": name, "life": life, "serve": serve, "collecting": collecting}

    def test_only_system_and_all_visitors_30d(self):
        lists = [self.ul("Všetci návštevníci (30)"), self.ul("All visitors (AdWords)"),
                 self.ul("AdWords optimized list"), self.ul("All Users of klimaservis.sk", life=540, serve=False),
                 self.ul("All Converters", life=180, serve=False)]
        notes = ar.list_readiness(lists)
        self.assertEqual(len(notes), 2)
        self.assertIn("len systémové", notes[0])
        self.assertIn("30 d", notes[1])

    def test_own_long_list_passes(self):
        lists = [self.ul("All visitors (AdWords)"), self.ul("rmk_firemne-stranky_90d", life=90)]
        self.assertEqual(ar.list_readiness(lists), [])

    def test_long_list_that_cannot_serve_does_not_count(self):
        # 540-dňový zoznam so 16 ľuďmi nebeží: dlhé členstvo nepomôže.
        lists = [self.ul("Košík 30d"), self.ul("Návštevníci 180d", life=180, serve=False)]
        notes = ar.list_readiness(lists)
        self.assertEqual(len(notes), 1)
        self.assertIn("Najdlhší použiteľný", notes[0])

    def test_no_lists_no_readiness_note(self):
        self.assertEqual(ar.list_readiness([]), [])


class CustomerMatchDate(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(ar.date_from_name("Zákazníci Svetloshop.sk k 27.10.2025"), (date(2025, 10, 27), True))
        self.assertEqual(ar.date_from_name("wpforms-18403-Kviz-form-2024-08-20-14-03-19"), (date(2024, 8, 20), True))
        self.assertEqual(ar.date_from_name("E-mail subsribers - 1/2022"), (date(2022, 1, 1), True))
        self.assertEqual(ar.date_from_name("Zákazníci 2025 (všetci)"), (date(2025, 7, 1), False))
        self.assertEqual(ar.date_from_name("customer list"), (None, False))


class Demographics(unittest.TestCase):
    def test_labels(self):
        self.assertEqual(ar.demo_label("vek", "AGE_RANGE_25_34"), "25–34")
        self.assertEqual(ar.demo_label("vek", "AGE_RANGE_65_UP"), "65+")
        self.assertEqual(ar.demo_label("pohlavie", "FEMALE"), "ženy")
        self.assertEqual(ar.demo_label("rodičia", "NOT_A_PARENT"), "nie rodič")
        self.assertEqual(ar.demo_label("rodičia", "UNKNOWN"), "neurčené")
        self.assertEqual(ar.demo_label("príjem", "INCOME_RANGE_90_UP"), "top 10 %")

    def test_bid_only_on_click_strategies_and_capped(self):
        self.assertEqual(ar.bid_suggestion("costly", "TARGET_SPEND", 13.5, 3), "−30 %")
        self.assertEqual(ar.bid_suggestion("strong", "MANUAL_CPC", 10, 11.5), "+15 %")
        self.assertIsNone(ar.bid_suggestion("costly", "TARGET_ROAS", 13.5, 3))      # Smart Bidding ignoruje
        self.assertIsNone(ar.bid_suggestion("inline", "MANUAL_CPC", 10, 10))
        # Shopping na Ručnej CPC: Shopping úpravu ponuky pre vek neprijme.
        self.assertIsNone(ar.bid_suggestion("costly", "MANUAL_CPC", 9.7, 3, "SHOPPING"))

    def test_rest_of_account(self):
        # 18–24 vylúčené v 3 skupinách, zvyšok účtu 2 973 Kč a 8 konverzií.
        rows = [{"ad_group_id": 1, "value": "AGE_RANGE_18_24", "cost": 500.0, "conv": 0.0},
                {"ad_group_id": 9, "value": "AGE_RANGE_18_24", "cost": 2973.0, "conv": 8.0},
                {"ad_group_id": 9, "value": "AGE_RANGE_25_34", "cost": 100.0, "conv": 1.0}]
        r = ar.rest_comparison(rows, {1}, "AGE_RANGE_18_24")
        self.assertEqual((r["cost"], r["conv"]), (2973.0, 8.0))
        self.assertAlmostEqual(r["cpa"], 371.625)


class PolicyGateMain(unittest.TestCase):
    """Audit 5. 11. 2026, nález 9: pri --policy housing hlavné akcie odporúčali vylúčiť vek 18–24 („zápis po
    schválení“), kým detail napísal „nepoužiť (policy)“. Celý beh main() nad falošným API."""

    class Ga:
        def search(self, customer_id, query):
            import re
            from types import SimpleNamespace as NS
            frm = re.search(r"FROM (\w+)", query).group(1)
            camp = NS(id=1, name="s_lead_maxconv_us_byty", status=NS(name="ENABLED"),
                      advertising_channel_type=NS(name="SEARCH"), bidding_strategy_type=NS(name="MAXIMIZE_CONVERSIONS"))
            if frm == "customer":
                return [NS(customer=NS(currency_code="EUR", descriptive_name="Test"))]
            if frm == "campaign" and "bidding_strategy_type" in query:
                return [NS(campaign=camp, metrics=NS(cost_micros=100e6, conversions=10.0, conversions_value=0.0))]
            if frm == "age_range_view":
                row = lambda t, cost, conv: NS(campaign=NS(id=1), ad_group=NS(id=5),  # noqa: E731
                                               ad_group_criterion=NS(age_range=NS(type_=NS(name=t)), bid_modifier=0.0),
                                               metrics=NS(cost_micros=cost * 1e6, conversions=conv))
                return [row("AGE_RANGE_18_24", 40, 0.0), row("AGE_RANGE_25_34", 60, 10.0)]
            return []

    def run_main(self, policy):
        import contextlib
        import io
        from types import SimpleNamespace as NS
        from unittest import mock
        argv = ["audience_review.py", "--customer-id", "1", "--login-customer-id", "2", "--policy", policy]
        with mock.patch.object(ar, "build_client", return_value=NS(get_service=lambda name: self.Ga())), \
                mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()) as out:
            ar.main()
        return out.getvalue()

    def test_housing_keeps_age_out_of_actions(self):
        text = self.run_main("housing")
        self.assertIn("nepoužiť (policy)", text)
        self.assertNotIn("kandidát na vylúčenie", text)
        self.assertNotIn("| 4 Demografia | ❌", text)

    def test_normal_policy_still_proposes_exclusion(self):
        self.assertIn("kandidát na vylúčenie", self.run_main("normal"))


class PolicyTargetAgeMain(unittest.TestCase):
    """Overenie opráv 7. 11. 2026, bod B: pri --policy housing a nastavenom target_age detail sekcie 5 radil
    „vylúčenie veku na skupine“ a skóre bolo ⚠️, hoci vek sa podľa tej istej brány nesmie použiť."""

    class Ga:
        def search(self, customer_id, query):
            import re
            from types import SimpleNamespace as NS
            frm = re.search(r"FROM (\w+)", query).group(1)
            camp = NS(id=1, name="d_lead_maxconv_us_housing", status=NS(name="ENABLED"),
                      advertising_channel_type=NS(name="DISPLAY"), bidding_strategy_type=NS(name="MAXIMIZE_CONVERSIONS"))
            if frm == "customer":
                return [NS(customer=NS(currency_code="EUR", descriptive_name="Test"))]
            if frm == "campaign" and "bidding_strategy_type" in query:
                return [NS(campaign=camp, metrics=NS(cost_micros=100e6, conversions=10.0, conversions_value=0.0))]
            if frm == "age_range_view" and "campaign.name" in query:   # target_age.check
                row = lambda t, cost: NS(campaign=camp, ad_group=NS(id=5, name="skupina"),  # noqa: E731
                                         ad_group_criterion=NS(age_range=NS(type_=NS(name=t))),
                                         metrics=NS(impressions=1000, cost_micros=cost * 1e6, conversions=1.0))
                return [row("AGE_RANGE_18_24", 40), row("AGE_RANGE_25_34", 60)]
            if frm == "ad_group" and "exclude_demographic_expansion" in query:
                return [NS(campaign=camp, ad_group=NS(id=5, name="skupina", optimized_targeting_enabled=True,
                                                      exclude_demographic_expansion=False))]
            return []

    def run_main(self, policy):
        import contextlib
        import io
        from types import SimpleNamespace as NS
        from unittest import mock
        account = {"client": "test", "name": "Test", "customer_id": "1", "login_customer_id": "2",
                   "target_age": [{"match": "*", "age": "25-64"}]}
        argv = ["audience_review.py", "--client", "test", "--policy", policy]
        with mock.patch.object(ar, "build_client", return_value=NS(get_service=lambda name: self.Ga())), \
                mock.patch.object(ar, "load_accounts", return_value=[account]), \
                mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()) as out:
            ar.main()
        return out.getvalue()

    def test_housing_target_age_is_information_only(self):
        text = self.run_main("housing")
        section = text[text.index("## 5. Cieľový vek"):]
        self.assertIn("| 5 Cieľový vek | ℹ️ |", text)
        self.assertIn("nepoužiť (policy)", section)
        self.assertNotIn("vylúčenie veku na skupine", section)
        self.assertNotIn("⚠️", section)
        self.assertNotIn("mimo cieľového veku (sekcia 5)", text)

    def test_normal_policy_keeps_lever_and_warning(self):
        text = self.run_main("normal")
        self.assertIn("| 5 Cieľový vek | ⚠️ |", text)
        self.assertIn("vylúčenie veku na skupine", text)
        self.assertIn("mimo cieľového veku (sekcia 5)", text)


if __name__ == "__main__":
    unittest.main()

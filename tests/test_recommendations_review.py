"""Regresné testy k scripts/recommendations_review.py. Bez API a bez zápisov."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import recommendations_review as rr  # noqa: E402


def delta(cost=0.0, clicks=0.0, conversions=0.0, value=0.0):
    return {"cost": cost, "clicks": clicks, "conversions": conversions, "value": value}


def rec(rec_type, campaigns=("A",), d=None):
    return {"type": rec_type, "campaign_ids": ["1"], "campaigns": list(campaigns), "budget_now": None, "budget_new": None,
            "delta": d or delta()}


class Rules(unittest.TestCase):
    def test_every_rule_has_a_known_verdict_and_next_step(self):
        for rec_type, (verdict, label, _why, step) in rr.RULES.items():
            self.assertIn(verdict, rr.VERDICTS, rec_type)
            self.assertTrue(label and step, rec_type)

    def test_unknown_type_is_never_dismissed_blindly(self):
        self.assertEqual(rr.rule_for("NEW_GOOGLE_IDEA")[0], rr.REVIEW)

    def test_broken_delivery_comes_first(self):
        for rec_type in ("SHOPPING_FIX_DISAPPROVED_PRODUCTS", "SHOPPING_FIX_SUSPENDED_MERCHANT_CENTER_ACCOUNT",
                         "IMPROVE_GOOGLE_TAG_COVERAGE"):
            self.assertEqual(rr.rule_for(rec_type)[0], rr.CRITICAL, rec_type)

    def test_settings_against_our_rules_are_dismissed(self):
        for rec_type in ("USE_BROAD_MATCH_KEYWORD", "DISPLAY_EXPANSION_OPT_IN", "SEARCH_PARTNERS_OPT_IN",
                         "SHOPPING_MIGRATE_REGULAR_SHOPPING_CAMPAIGN_OFFERS_TO_PERFORMANCE_MAX", "TARGET_ROAS_OPT_IN"):
            self.assertEqual(rr.rule_for(rec_type)[0], rr.DISMISS, rec_type)


class BudgetVerdict(unittest.TestCase):
    def test_marginal_return_below_target_is_dismissed(self):
        # Svetloshop SK 18. 11. 2026, PMax Reflektory: +1 204 € za +2 384 € hodnoty pri cieli 350 %.
        verdict, why = rr.budget_verdict(delta(cost=1204, value=2384), "roas", 3.5)
        self.assertEqual(verdict, rr.DISMISS)
        self.assertIn("198 %", why)

    def test_marginal_return_on_target_goes_to_review(self):
        self.assertEqual(rr.budget_verdict(delta(cost=100, value=350), "roas", 3.5)[0], rr.REVIEW)

    def test_breakeven_is_used_without_target(self):
        self.assertEqual(rr.budget_verdict(delta(cost=100, value=150), None, None, breakeven=2.05)[0], rr.DISMISS)
        self.assertEqual(rr.budget_verdict(delta(cost=100, value=250), None, None, breakeven=2.05)[0], rr.REVIEW)

    def test_value_without_any_benchmark_goes_to_review(self):
        self.assertEqual(rr.budget_verdict(delta(cost=100, value=150), None, None)[0], rr.REVIEW)

    def test_cpa_against_target(self):
        self.assertEqual(rr.budget_verdict(delta(cost=100, conversions=2), "cpa", 40)[0], rr.DISMISS)
        self.assertEqual(rr.budget_verdict(delta(cost=100, conversions=4), "cpa", 40)[0], rr.REVIEW)

    def test_conversions_without_value_go_to_review(self):
        # SEA Reflektory: Google odhadol konverzie bez hodnoty, tROAS sa z toho posúdiť nedá.
        self.assertEqual(rr.budget_verdict(delta(cost=229, conversions=8.67), "roas", 3.6)[0], rr.REVIEW)

    def test_only_clicks_are_dismissed(self):
        self.assertEqual(rr.budget_verdict(delta(cost=32, clicks=133), None, None)[0], rr.DISMISS)

    def test_no_extra_cost_goes_to_review(self):
        self.assertEqual(rr.budget_verdict(delta(), None, None)[0], rr.REVIEW)


class Classify(unittest.TestCase):
    def test_budget_uses_campaign_target(self):
        r = rr.classify(rec("CAMPAIGN_BUDGET", d=delta(cost=100, value=200)), {"target_kind": "roas", "target": 3.5}, None)
        self.assertEqual(r["verdict"], rr.DISMISS)

    def test_budget_without_campaign_does_not_fail(self):
        self.assertEqual(rr.classify(rec("CAMPAIGN_BUDGET", d=delta(cost=100, value=200)), None, None)["verdict"], rr.REVIEW)

    def test_other_types_keep_their_rule(self):
        self.assertEqual(rr.classify(rec("SITELINK_ASSET"), None, None)["verdict"], rr.REVIEW)


class GroupRows(unittest.TestCase):
    def classified(self, rec_type, campaign, cost=0.0):
        return rr.classify(rec(rec_type, (campaign,), delta(cost=cost, clicks=10)), None, None)

    def test_same_type_is_merged_without_duplicate_campaigns(self):
        rows = rr.group_rows([self.classified("SEARCH_PARTNERS_OPT_IN", "A"), self.classified("SEARCH_PARTNERS_OPT_IN", "B"),
                              self.classified("SEARCH_PARTNERS_OPT_IN", "A")])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["campaigns"], ["A", "B"])
        self.assertEqual(rows[0]["delta"]["clicks"], 30)

    def test_budgets_stay_per_campaign(self):
        rows = rr.group_rows([self.classified("CAMPAIGN_BUDGET", "A", 10), self.classified("CAMPAIGN_BUDGET", "B", 20)])
        self.assertEqual([r["campaigns"] for r in rows], [["B"], ["A"]])

    def test_input_is_not_changed(self):
        items = [self.classified("SEARCH_PARTNERS_OPT_IN", "A"), self.classified("SEARCH_PARTNERS_OPT_IN", "B")]
        rr.group_rows(items)
        self.assertEqual(items[0]["campaigns"], ["A"])


class Uplift(unittest.TestCase):
    def budget(self, campaign_id, verdict=rr.DISMISS):
        return {**rec("CAMPAIGN_BUDGET"), "campaign_ids": [campaign_id], "verdict": verdict}

    def test_budget_uses_campaign_value(self):
        # Svetloshop SK 18. 11. 2026: PMax Reflektory 2,78 b., Shopping brány 0,24 b. z 5,77 b. za typ.
        recs = [self.budget("pmax"), self.budget("brany")]
        rr.attach_uplift(recs, {"CAMPAIGN_BUDGET": 5.77},
                         {("CAMPAIGN_BUDGET", "pmax"): 2.78, ("CAMPAIGN_BUDGET", "brany"): 0.24})
        self.assertEqual([r["uplift"] for r in recs], [2.78, 0.24])

    def test_budget_without_campaign_value_gets_the_rest(self):
        recs = [self.budget("a"), self.budget("b")]
        rr.attach_uplift(recs, {"CAMPAIGN_BUDGET": 5.0}, {("CAMPAIGN_BUDGET", "a"): 3.0})
        self.assertAlmostEqual(recs[1]["uplift"], 2.0)

    def test_same_type_is_split_evenly_and_sums_to_type(self):
        recs = [{**rec("SEARCH_PARTNERS_OPT_IN"), "verdict": rr.DISMISS} for _ in range(4)]
        rr.attach_uplift(recs, {"SEARCH_PARTNERS_OPT_IN": 2.0}, {})
        self.assertAlmostEqual(rr.uplift_of(recs, rr.DISMISS), 2.0)

    def test_types_outside_the_list_are_reported_separately(self):
        recs = [{**rec("SITELINK_ASSET"), "verdict": rr.REVIEW}]
        self.assertAlmostEqual(rr.attach_uplift(recs, {"SITELINK_ASSET": 1.0, "UNKNOWN": 1.6}, {}), 1.6)

    def test_group_keeps_the_sum(self):
        recs = [{**rr.classify(rec("SEARCH_PARTNERS_OPT_IN", (c,)), None, None), "uplift": 0.5} for c in "AB"]
        self.assertAlmostEqual(rr.group_rows(recs)[0]["uplift"], 1.0)

    def test_only_the_chosen_group_counts(self):
        recs = [{"verdict": rr.DISMISS, "uplift": 3.0}, {"verdict": rr.REVIEW, "uplift": 7.0}]
        self.assertEqual(rr.uplift_of(recs, rr.DISMISS), 3.0)

    def test_projection(self):
        self.assertAlmostEqual(rr.projected_score(0.6674, 15.85), 82.59)

    def test_projection_never_exceeds_100(self):
        self.assertEqual(rr.projected_score(0.95, 10.0), 100.0)

    def test_account_without_score_has_no_projection(self):
        # Notebookbazar CZ 18. 11. 2026: Google skóre neuvádza.
        self.assertIsNone(rr.projected_score(0.0, 5.0))
        self.assertEqual(rr.projection_text(0.0, 5.0), "—")


class SharedAccount(unittest.TestCase):
    """Kontrola 19. 11. 2026, bod 6: zdieľaný účet s campaign_prefix (OSVETA „VA | OSVETA |“)."""
    PREFIX = "VA | OSVETA |"

    def recs(self):
        own = {**rec("KEYWORD_MATCH_TYPE", ("VA | OSVETA | sk",)), "campaign_ids": ["1"]}
        foreign = {**rec("KEYWORD_MATCH_TYPE", ("OTHER | Brand",)), "campaign_ids": ["2"]}
        mixed = {**rec("SEARCH_PARTNERS_OPT_IN", ("VA | OSVETA | cz", "OTHER | Brand")), "campaign_ids": ["3", "2"]}
        account = {**rec("SITELINK_ASSET"), "campaign_ids": [], "campaigns": []}
        return [own, foreign, mixed, account]

    def test_foreign_campaigns_are_dropped(self):
        got, _ = rr.prepare(self.recs(), {}, {"KEYWORD_MATCH_TYPE": 4.0, "SEARCH_PARTNERS_OPT_IN": 1.0,
                                              "SITELINK_ASSET": 0.5}, {}, self.PREFIX, None, "EUR")
        self.assertEqual([(r["type"], r["campaigns"], r["scope"]) for r in got], [
            ("KEYWORD_MATCH_TYPE", ["VA | OSVETA | sk"], None),
            ("SEARCH_PARTNERS_OPT_IN", ["VA | OSVETA | cz"], "mixed"),
            ("SITELINK_ASSET", [], "account")])
        self.assertEqual(got[0]["uplift"], 2.0)           # body typu delené aj s cudzím odporúčaním, nie 4,0

    def test_without_prefix_nothing_changes(self):
        got, _ = rr.prepare(self.recs(), {}, {"KEYWORD_MATCH_TYPE": 4.0}, {}, None, None, "EUR")
        self.assertEqual(len(got), 4)
        self.assertTrue(all("scope" not in r for r in got))

    def test_scope_is_shown_and_kept_apart(self):
        got, _ = rr.prepare(self.recs(), {}, {}, {}, self.PREFIX, None, "EUR")
        plain = {**got[0], "type": "SEARCH_PARTNERS_OPT_IN", "verdict": got[1]["verdict"], "scope": None}
        rows = rr.group_rows([got[1], plain])
        self.assertEqual(sorted(str(r.get("scope")) for r in rows), ["None", "mixed"])
        self.assertIn("celý zdieľaný účet", rr.SCOPE_NOTE["account"])


class Texts(unittest.TestCase):
    def test_empty_estimate_is_a_dash(self):
        self.assertEqual(rr.estimate_text(delta(), "EUR"), "—")

    def test_estimate_rounded_to_zero_is_a_dash(self):
        # itpodpora.sk 18. 11. 2026: odhad 0,2 EUR sa vypísal ako „náklady +0 EUR“.
        self.assertEqual(rr.estimate_text(delta(cost=0.2, clicks=0.3), "EUR"), "—")

    def test_estimate_names_value_and_cost(self):
        text = rr.estimate_text(delta(cost=1204, value=2384), "EUR")
        self.assertIn("2 384 EUR hodnoty", text)
        self.assertIn("náklady +1 204 EUR", text)

    def test_long_campaign_list_is_shortened(self):
        self.assertTrue(rr.campaigns_text(["A", "B", "C", "D", "E"]).endswith("a 2 ďalšie"))

    def test_account_level_recommendation(self):
        self.assertEqual(rr.campaigns_text([]), "celý účet")

    def test_breakeven_needs_margin(self):
        self.assertIsNone(rr.account_breakeven({"value_vat": 1.23}))
        self.assertAlmostEqual(rr.account_breakeven({"margin": 0.6, "value_vat": 1.23}), 2.05)


if __name__ == "__main__":
    unittest.main()

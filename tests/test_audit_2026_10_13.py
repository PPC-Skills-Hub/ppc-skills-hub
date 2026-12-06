"""Regresné testy k nálezom auditu nástroja z 13. 10. 2026 (N1 až N9 a prah konverzií pre tROAS).

Každý test je modelový prípad jedného nálezu, popísaný pri triede. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import budget_advisor  # noqa: E402
import change_archive  # noqa: E402
import change_impact  # noqa: E402
import keyword_monitor  # noqa: E402
import lead_review  # noqa: E402
import negative_conflicts  # noqa: E402
import rsa_review  # noqa: E402


def campaign(**overrides) -> dict:
    """Kampaň, ktorú rozpočet nebrzdí, cieľ prekračuje dvojnásobne a polovicu zobrazení stráca na hodnotení."""
    base = {"budget": 20.0, "reasons": [], "lost_budget": 0.0, "lost_rank": 0.5, "utilization": 0.8,
            "daily_cost": 16.0, "portfolio": False, "brand_tis": False, "main": {"conv": 40.0, "cost": 480.0},
            "target_kind": "cpa", "target": 20.0, "target_source": "kampaň", "ratio_main": 2.0, "ratio_recent": 2.0}
    return {**base, **overrides}


class BudgetAdvisorTarget(unittest.TestCase):
    """N1: krok tROAS/tCPA sa navrhuje len kampani, ktorá cieľ naozaj má."""

    def test_own_target_is_loosened(self):
        verdict, reason = budget_advisor.decide_lever(campaign())
        self.assertEqual(verdict, "UVOĽNIŤ CIEĽ")
        self.assertIn("tCPA na 21,0–22,0", reason)

    def test_account_goal_is_not_a_campaign_target(self):
        verdict, reason = budget_advisor.decide_lever(campaign(target_source="účet"))
        self.assertEqual(verdict, "NIČ")
        self.assertNotIn("krok", reason)
        self.assertIn("vlastný cieľ kampaň nemá", reason)

    def test_troas_below_playbook_standard_is_noted_not_blocked(self):
        c = campaign(target_kind="roas", target=4.0, main={"conv": 40.0, "cost": 480.0}, lost_rank=0.0,
                     ratio_main=1.0, ratio_recent=1.0)
        verdict, reason = budget_advisor.decide(c, budget_advisor.date(2026, 10, 13))
        self.assertEqual(verdict, "NIČ")
        self.assertIn("Pod štandardom pre tROAS", reason)
        c = campaign(lost_rank=0.0, ratio_main=1.0, ratio_recent=1.0)          # tCPA so 40 konverziami je v norme
        self.assertNotIn("Pod štandardom", budget_advisor.decide(c, budget_advisor.date(2026, 10, 13))[1])

    def test_account_goal_still_decides_budget(self):
        limited = campaign(target_source="účet", reasons=["BUDGET_CONSTRAINED"], ratio_main=1.1, ratio_recent=1.0)
        self.assertEqual(budget_advisor.decide_lever(limited)[0], "ZVÝŠIŤ ROZPOČET")


def headline(ctr_ratio: float, cvr_ratio: float | None) -> tuple:
    asset = {"text": f"nadpis {ctr_ratio} {cvr_ratio}", "impressions": 1000, "clicks": 50,
             "ctr": {"enough": True, "ratio": ctr_ratio},
             "cvr": {"enough": True, "ratio": cvr_ratio} if cvr_ratio is not None else {"enough": False}}
    return ({}, asset)


class RsaGroupGuard(unittest.TestCase):
    """N5: jednotnosť konverzného pomeru sa posudzuje podľa konverzií, nie podľa prekliku."""

    def row(self, members: list, ctr: str, cvr: str) -> dict:
        below, above = rsa_review.directions(members, "ctr")
        cvr_below, cvr_above = rsa_review.directions(members, "cvr")
        return {"below": below, "above": above, "cvr_below": cvr_below, "cvr_above": cvr_above,
                "ctr": {"enough": True, "verdict": ctr}, "cvr": {"enough": True, "verdict": cvr}}

    def test_lower_ctr_with_consistently_higher_cvr(self):
        row = self.row([headline(0.8, 1.3)] * 5, ctr="nižší", cvr="vyšší")
        rsa_review.guard_groups([row])
        self.assertEqual(row["ctr"]["verdict"], "nižší")
        self.assertEqual(row["cvr"]["verdict"], "vyšší")

    def test_mixed_cvr_is_flagged_despite_uniform_ctr(self):
        members = [headline(1.2, 1.3)] * 3 + [headline(1.2, 0.7)] * 3
        row = self.row(members, ctr="vyšší", cvr="vyšší")
        rsa_review.guard_groups([row])
        self.assertEqual(row["ctr"]["verdict"], "vyšší")
        self.assertEqual(row["cvr"]["verdict"], "nejednotné")

    def test_cvr_on_few_headlines(self):
        members = [headline(1.2, 1.3)] * 2 + [headline(1.2, None)] * 4
        row = self.row(members, ctr="vyšší", cvr="vyšší")
        rsa_review.guard_groups([row])
        self.assertEqual(row["cvr"]["verdict"], "vyšší, málo nadpisov")


def word(text: str, match: str = "BROAD", **scope) -> dict:
    tokens = negative_conflicts.tokenize(text)
    return {"text": text, "match": match, "tokens": tokens, "ftokens": negative_conflicts.fold(tokens), **scope}


class NewKeywordsAgainstNegatives(unittest.TestCase):
    """N6: navrhované kľúčové slovo sa preveruje proti existujúcim negatívam, nie naopak."""

    campaigns = {1: "Search A", 2: "Search B"}
    negatives = [word("zadarmo", level="ACCOUNT", source="zoznam účtu"),
                 word("lacné", "PHRASE", level="CAMPAIGN", source="kampaň A", campaign_id=1),
                 word("bazár", level="AD_GROUP", source="skupina X", ad_group_id=7)]

    def check(self, text: str, match: str = "EXACT") -> dict:
        return negative_conflicts.negatives_blocking([word(text, match)], self.negatives, self.campaigns)[0]

    def test_account_negative_blocks_everywhere(self):
        self.assertEqual(set(self.check("okná zadarmo")["campaigns"]), {1, 2})

    def test_campaign_negative_blocks_only_its_campaign(self):
        result = self.check("lacné okná")
        self.assertEqual(set(result["campaigns"]), {1})
        self.assertEqual(result["campaigns"][1][0]["source"], "kampaň A")

    def test_ad_group_negative_is_reported_separately(self):
        result = self.check("okná bazár")
        self.assertEqual(result["campaigns"], {})
        self.assertEqual([n["text"] for n in result["ad_groups"]], ["bazár"])

    def test_clean_keyword(self):
        result = self.check("plastové okná")
        self.assertEqual((result["campaigns"], result["ad_groups"]), ({}, []))

    def test_keyword_does_not_act_as_negative(self):
        # Voľné slovo „okná“ ako negatívum by blokovalo všetko s „okná“; ako kľúčové slovo neblokuje nič.
        self.assertEqual(self.check("okná", "BROAD")["campaigns"], {})


def lead(campaign: str = "", gclid: str = "", source: str = "") -> dict:
    return {"campaign_raw": campaign, "campaign_id_raw": "", "gclid": gclid, "source": source}


class LeadReviewCampaignFilter(unittest.TestCase):
    """N2: výber kampaní platí pre náklady aj pre dopyty."""

    names = {1: "Search A", 2: "Search B"}

    def test_lead_from_other_campaign_is_left_out(self):
        leads = [lead("Search A", gclid="x"), lead("Search B", gclid="y", source="google / cpc")]
        groups, _, _, outside = lead_review.assign_leads(leads, self.names, selected={1})
        self.assertEqual({key: len(items) for key, items in groups.items()}, {1: 1})
        self.assertEqual(len(outside), 1)

    def test_without_filter_every_campaign_counts(self):
        leads = [lead("Search A"), lead("Search B"), lead(gclid="z"), lead(source="facebook")]
        groups, _, _, outside = lead_review.assign_leads(leads, self.names)
        self.assertEqual({key: len(items) for key, items in groups.items()},
                         {1: 1, 2: 1, lead_review.ADS_UNKNOWN: 1, lead_review.NON_ADS: 1})
        self.assertEqual(outside, [])


class MetricChoice(unittest.TestCase):
    """N9: e-shop alebo lead gen určuje konfigurácia, nie to, či je ROAS práve nad 100 %."""

    def test_configured_eshop_with_weak_roas_stays_on_value(self):
        self.assertEqual(change_impact.value_metric({"metric": "value"}, 50, 100)[0], True)

    def test_configured_lead_gen_with_valued_leads_stays_on_count(self):
        self.assertEqual(change_impact.value_metric({"metric": "conv"}, 300, 100)[0], False)

    def test_switch_beats_configuration(self):
        self.assertEqual(change_impact.value_metric({"metric": "conv"}, 0, 100, "value"), (True, "prepínač --metric"))

    def test_without_configuration_falls_back_to_data_and_says_so(self):
        has_value, source = change_impact.value_metric({}, 50, 100)
        self.assertFalse(has_value)
        self.assertIn("odhad z dát", source)


class KeywordMonitorSources(unittest.TestCase):
    """N3: slovo účtu vrátené Keyword Plannerom len medzi blízkymi variantmi nestráca označenie „v účte“."""

    def test_account_keyword_among_close_variants(self):
        row = {"keyword": "reflektory", "close_variants": "reflektor; reflektorov"}
        self.assertEqual(keyword_monitor.own_sources(row, {}, {"reflektor"}), "U")

    def test_both_sources_from_different_forms(self):
        row = {"keyword": "reflektory", "close_variants": "reflektor"}
        self.assertEqual(keyword_monitor.own_sources(row, {"reflektory": 2.0}, {"reflektor"}), "DU")

    def test_unrelated_row_gets_no_source(self):
        self.assertEqual(keyword_monitor.own_sources({"keyword": "okná", "close_variants": ""}, {}, {"reflektor"}), "")


class KeywordMonitorRoots(unittest.TestCase):
    """N4: skrátenie na koreň nesmie spojiť rôzne slová; tvary jedného slova spájať má."""

    def same(self, a: str, b: str) -> bool:
        return keyword_monitor.signature(a) == keyword_monitor.signature(b)

    def test_model_numbers_are_not_truncated(self):
        self.assertFalse(self.same("lenovo thinkpad p51", "lenovo thinkpad p51s"))
        self.assertFalse(self.same("thinkpad p71", "thinkstation p710"))

    def test_configured_roots_separate_different_words(self):
        # Korene zadané priamo: konfiguráciu si každý používateľ prepíše vlastnými klientmi.
        with mock.patch.object(keyword_monitor, "ROOTS", ("thinkbook", "thinkpad", "nejleps", "nejlevn")):
            self.assertFalse(self.same("lenovo thinkpad yoga", "lenovo thinkbook yoga"))
            self.assertFalse(self.same("nejlevnější žiarovky", "nejlepší žiarovky"))

    def test_word_forms_and_order_still_merge(self):
        self.assertTrue(self.same("vnútorné reflektory", "reflektor vnútorný"))
        self.assertTrue(self.same("thinkpad", "thinkpady"))
        self.assertTrue(self.same("klimatizácia", "klimatizacia"))


class ChangeArchiveStatus(unittest.TestCase):
    """N8: účet, ktorý narazil na limit udalostí, nesmie skončiť stavom ÚPLNÝ."""

    def test_limit_hit_is_partial(self):
        self.assertEqual(change_archive.run_status(accounts=1, failures=0, incomplete=1), ("ČIASTOČNÝ", 2))

    def test_clean_run_and_total_failure(self):
        self.assertEqual(change_archive.run_status(3, 0, 0), ("ÚPLNÝ", 0))
        self.assertEqual(change_archive.run_status(3, 1, 0), ("ČIASTOČNÝ", 2))
        self.assertEqual(change_archive.run_status(3, 3, 0), ("NEÚSPEŠNÝ", 1))


if __name__ == "__main__":
    unittest.main()


class KeywordMonitorOverview(unittest.TestCase):
    """Prehľad za klientov (14. 10. 2026): téma, ktorá sa obracia, ukazuje posledné 3 mesiace, nie ročnú zmenu
    (inak „↗ obracia sa nahor −10 %“ pôsobí ako protirečenie)."""

    def test_turning_theme_shows_last_three_months(self):
        self.assertEqual(keyword_monitor.theme_move("Notebooky", "obracia sa nahor", -0.10, 0.12),
                         "↗ Notebooky +12 % za 3 mes.")

    def test_trending_theme_shows_yearly_change(self):
        self.assertEqual(keyword_monitor.theme_move("Žiarovky", "klesá", -0.14, -0.08), "↓ Žiarovky −14 %")

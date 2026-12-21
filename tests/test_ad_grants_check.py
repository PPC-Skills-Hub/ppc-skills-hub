"""Regresné testy k scripts/ad_grants_check.py (grantový účet Google Ad Grants). Bez API a bez zápisov."""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import ad_grants_check as ag  # noqa: E402


def month(m, impressions, clicks, channel="SEARCH", cost=0.0, conversions=0.0):
    return {"id": "1", "channel": channel, "month": m, "impressions": float(impressions), "clicks": float(clicks),
            "cost": cost, "conversions": conversions}


def kw(key, text, impressions=0, clicks=0, conversions=0.0, qs=0, lp="UNSPECIFIED", cost=0.0, campaign_id="1"):
    return {"key": key, "text": text, "impressions": float(impressions), "clicks": float(clicks),
            "conversions": conversions, "qs": qs, "lp": lp, "cost": cost, "campaign_id": campaign_id,
            "campaign": "kampan", "ad_group": "skupina", "match": "BROAD"}


def campaign(cid, strategy="TARGET_SPEND", channel="SEARCH", geo="PRESENCE", **extra):
    return {"id": cid, "name": f"kampan-{cid}", "channel": channel, "strategy": strategy, "budget": 100.0,
            "geo_type": geo, "cost": 0.0, "clicks": 0.0, "conversions": 0.0, **extra}


class Windows(unittest.TestCase):
    def test_month_to_date_when_enough_days(self):
        w = ag.windows(date(2026, 12, 21))
        self.assertEqual(w["kw_start"], date(2026, 12, 1))
        self.assertEqual((w["last_start"], w["last_end"]), (date(2026, 11, 1), date(2026, 11, 30)))
        self.assertEqual(w["first"], date(2026, 9, 1))          # tri celé mesiace: september až november

    def test_early_in_month_uses_last_30_days(self):
        # 3. deň mesiaca: dva dni dát nestačia, slová a dopyty sa čítajú za posledných 30 dní.
        w = ag.windows(date(2027, 1, 3))
        self.assertEqual(w["kw_end"], date(2027, 1, 2))
        self.assertEqual(w["kw_start"], date(2026, 12, 4))
        self.assertEqual(w["first"], date(2026, 10, 1))


class Ctr(unittest.TestCase):
    def test_ctr_from_sums_and_smart_excluded(self):
        # CTR zo súčtov klikov a zobrazení, nie priemer CTR kampaní; Smart kampane sú vyňaté.
        rows = [month("2026-11-01", 100, 10), month("2026-11-01", 900, 9), month("2026-11-01", 5000, 5, channel="SMART")]
        months = ag.monthly_ctr(rows, "2026-12-01")
        self.assertAlmostEqual(months[0]["ctr"], 19 / 1000)
        self.assertTrue(months[0]["complete"])

    def test_two_complete_months_under_rule_is_violation(self):
        rows = [month("2026-10-01", 1000, 40), month("2026-11-01", 1000, 45), month("2026-12-01", 1000, 80)]
        status, _ = ag.ctr_status(ag.monthly_ctr(rows, "2026-12-01"))
        self.assertEqual(status, ag.FAIL)

    def test_one_month_under_rule_is_risk(self):
        rows = [month("2026-10-01", 1000, 80), month("2026-11-01", 1000, 45), month("2026-12-01", 1000, 80)]
        self.assertEqual(ag.ctr_status(ag.monthly_ctr(rows, "2026-12-01"))[0], ag.RISK)
        rows = [month("2026-10-01", 1000, 80), month("2026-11-01", 1000, 80), month("2026-12-01", 1000, 45)]
        self.assertEqual(ag.ctr_status(ag.monthly_ctr(rows, "2026-12-01"))[0], ag.RISK)

    def test_young_account_is_not_reviewed(self):
        rows = [month("2026-10-01", 1000, 10), month("2026-11-01", 1000, 10)]
        self.assertEqual(ag.ctr_status(ag.monthly_ctr(rows, "2026-12-01"), age_days=60)[0], ag.OK)

    def test_high_ctr_account_passes(self):
        rows = [month("2026-09-01", 215, 53), month("2026-10-01", 301, 58), month("2026-11-01", 398, 78)]
        self.assertEqual(ag.ctr_status(ag.monthly_ctr(rows, "2026-12-01"))[0], ag.OK)


class SingleWords(unittest.TestCase):
    def test_single_word_with_diacritics_and_match_symbols(self):
        self.assertTrue(ag.is_single_word("dyskalkúlia"))
        self.assertTrue(ag.is_single_word("[klub]"))
        self.assertTrue(ag.is_single_word('"hobby"'))
        self.assertFalse(ag.is_single_word("klub inteligentných"))

    def test_dash_period_and_special_chars_are_not_single(self):
        # Google: výraz s pomlčkou, bodkou alebo špeciálnym znakom sa za jednoslovný nepovažuje.
        for text in ("e-learning", "dobrota.sk", "iq&eq"):
            self.assertFalse(ag.is_single_word(text), text)

    def test_exceptions(self):
        allowed = {ag.fold("Dobrota"), ag.fold("autizmus")}
        self.assertIsNone(ag.single_word_verdict("donate", set()))           # zoznam Googlu
        self.assertIsNone(ag.single_word_verdict("dobrota", allowed))          # brand
        self.assertIsNone(ag.single_word_verdict("Autizmus", allowed))       # potvrdená diagnóza
        self.assertEqual(ag.single_word_verdict("ADHD", set()), "review")    # skratka na potvrdenie
        self.assertEqual(ag.single_word_verdict("rande", set()), "fail")
        # Slovenský ekvivalent výnimky v zozname Googlu nie je.
        self.assertEqual(ag.single_word_verdict("dobrovolnictvo", set()), "fail")

    def test_findings_status(self):
        found = ag.keyword_findings([kw("a", "klub"), kw("b", "testovanie iq", qs=2), kw("c", "dobrota test", qs=7)], set())
        self.assertEqual(found["status"], ag.FAIL)
        self.assertEqual([k["key"] for k in found["single"]], ["a"])
        self.assertEqual([k["key"] for k in found["low_qs"]], ["b"])
        self.assertEqual(found["no_score"], 1)                               # slovo bez skóre sa neposudzuje

    def test_generic_is_review_only(self):
        found = ag.keyword_findings([kw("a", "kritické myslenie", impressions=200, clicks=4, lp="BELOW_AVERAGE", qs=4)],
                                    set())
        self.assertEqual(found["status"], ag.RISK)
        self.assertEqual(len(found["generic"]), 1)


class Rules(unittest.TestCase):
    def test_structure_campaign_sitelinks_replace_account_ones(self):
        campaigns = [campaign("1"), campaign("2"), campaign("3", channel="PERFORMANCE_MAX")]
        found = ag.structure_findings(campaigns, {"1": 1, "2": 2}, {"2": {11}}, {21, 22, 23})
        self.assertEqual([c["id"] for c in found["few_groups"]], ["1"])
        self.assertEqual([c["id"] for c in found["few_links"]], ["2"])        # jeden vlastný odkaz nahradil tri účtové
        self.assertEqual(found["status"], ag.FAIL)

    def test_geo(self):
        found = ag.geo_findings([campaign("1"), campaign("2", geo="PRESENCE_OR_INTEREST")], {"2"})
        self.assertEqual([c["id"] for c in found["no_geo"]], ["1"])
        self.assertEqual([c["id"] for c in found["interest"]], ["2"])
        self.assertEqual(found["status"], ag.FAIL)

    def test_bidding_depends_on_account_creation(self):
        campaigns = [campaign("1"), campaign("2", strategy="MAXIMIZE_CONVERSIONS"), campaign("3", channel="SMART")]
        self.assertEqual(ag.bidding_findings(campaigns, None)["status"], ag.RISK)
        self.assertEqual(ag.bidding_findings(campaigns, date(2019, 4, 22))["status"], ag.FAIL)
        self.assertEqual(ag.bidding_findings(campaigns, date(2019, 4, 21))["status"], ag.OK)
        self.assertEqual(len(ag.bidding_findings(campaigns, None)["off"]), 1)   # Smart kampaň je vyňatá

    def test_conversions(self):
        actions = [{"name": "Registrácia", "category": "PURCHASE", "counted": True, "counting": "MANY_PER_CLICK"},
                   {"name": "Odber", "category": "SIGNUP", "counted": False, "counting": "ONE_PER_CLICK"}]
        self.assertEqual(ag.conversion_findings(actions, {"clicks": 78.0, "conversions": 0.0})["status"], ag.FAIL)
        self.assertEqual(ag.conversion_findings(actions, {"clicks": 78.0, "conversions": 3.0})["status"], ag.OK)
        self.assertEqual(ag.conversion_findings(actions, {"clicks": 10.0, "conversions": 6.0})["status"], ag.RISK)
        self.assertEqual(ag.conversion_findings([], {"clicks": 10.0, "conversions": 0.0})["status"], ag.FAIL)
        vanity = actions + [{"name": "Návšteva", "category": "PAGE_VIEW", "counted": True, "counting": "ONE_PER_CLICK"}]
        found = ag.conversion_findings(vanity, {"clicks": 100.0, "conversions": 5.0})
        self.assertEqual((found["status"], len(found["vanity"])), (ag.RISK, 1))


class CtrPlan(unittest.TestCase):
    def setUp(self):
        self.keywords = [
            kw("good", "testovanie iq bratislava", 1000, 80, conversions=3.0),
            kw("single", "klub", 2000, 20),                                   # porušuje pravidlo
            kw("drag", "voľný čas tipy", 3000, 30),                           # najväčšia záťaž
            kw("small", "záujmové krúžky", 500, 10),
            kw("conv", "dobrota členstvo cena", 800, 16, conversions=1.0),      # pod 5 %, ale s konverziou
            kw("none", "bez zobrazení", 0, 0),
        ]

    def test_steps_and_projection(self):
        plan = ag.ctr_fix_plan(self.keywords, {"single"}, target=0.055)
        self.assertAlmostEqual(plan["start"], 156 / 7300)
        self.assertAlmostEqual(plan["after_step1"], 136 / 5300)
        self.assertEqual([k["key"] for k in plan["step2"]], ["drag", "small"])   # od najväčšej záťaže
        self.assertAlmostEqual(plan["step2"][0]["ctr_after"], 106 / 2300)
        self.assertAlmostEqual(plan["after_step2"], 96 / 1800)

    def test_converting_keyword_is_never_paused_for_ctr(self):
        plan = ag.ctr_fix_plan(self.keywords, {"single"}, target=0.055)
        self.assertNotIn("conv", [k["key"] for k in plan["step2"]])
        self.assertEqual([k["key"] for k in plan["protected"]], ["conv"])
        self.assertFalse(plan["reached"])                                      # 5,33 % < 5,5 %: zvyšok je práca na reklamách
        self.assertEqual(plan["carried"]["clicks"], 60.0)

    def test_stops_when_target_reached(self):
        plan = ag.ctr_fix_plan([kw("a", "dobré slovo", 1000, 100), kw("b", "slabé slovo", 100, 1)], set())
        self.assertEqual(plan["step2"], [])                                    # 9,18 % je nad cieľom, nič sa nepozastavuje
        self.assertTrue(plan["reached"])

    def test_rule_violation_can_pause_converting_keyword(self):
        plan = ag.ctr_fix_plan([kw("a", "klub", 100, 10, conversions=2.0)], {"a"})
        self.assertEqual([k["key"] for k in plan["converting_paused"]], ["a"])
        self.assertIsNone(plan["after_step1"])


class TermsAndSpend(unittest.TestCase):
    def term(self, text, impressions, clicks, conversions=0.0, keyword_key="x"):
        return {"term": text, "ad_group": "skupina", "keyword_key": keyword_key, "impressions": float(impressions),
                "clicks": float(clicks), "cost": 0.0, "conversions": conversions}

    def test_negative_candidates(self):
        terms = [self.term("iq test zadarmo online", 400, 4), self.term("dobrota test", 300, 3, conversions=1.0),
                 self.term("malo zobrazeni", 99, 0), self.term("dobre ctr", 200, 10),
                 self.term("zmizne so slovom", 500, 1, keyword_key="paused")]
        self.assertEqual([t["term"] for t in ag.negative_candidates(terms, {"paused"})], ["iq test zadarmo online"])

    def test_keyword_candidates(self):
        terms = [self.term("testovanie iq žilina", 40, 6, conversions=2.0), self.term("dobrota", 100, 30, conversions=5.0),
                 self.term("Členstvo v Dobrote", 50, 5, conversions=1.0), self.term("nizke ctr vyraz", 100, 2, conversions=1.0)]
        new = ag.keyword_candidates(terms, {ag.fold("členstvo v dobrote")})
        self.assertEqual([t["term"] for t in new], ["testovanie iq žilina"])

    def test_above_cap_only_conversion_bidding(self):
        campaigns = [campaign("1", strategy="MAXIMIZE_CONVERSIONS"), campaign("2")]
        keywords = [kw("a", "drahé slovo", 100, 10, conversions=4.0, cost=35.0, campaign_id="1"),
                    kw("b", "lacné slovo", 100, 10, conversions=1.0, cost=12.0, campaign_id="1"),
                    kw("c", "mimo", 100, 10, conversions=9.0, cost=90.0, campaign_id="2")]
        rows = ag.above_cap(keywords, campaigns)
        self.assertEqual(len(rows), 1)
        self.assertAlmostEqual(rows[0]["share"], 4 / 5)
        self.assertEqual(rows[0]["cap_clicks"], 10.0)

    def test_switch_candidates(self):
        campaigns = [campaign("1", rank_lost=0.45, conversions=2.0), campaign("2", rank_lost=0.45),
                     campaign("3", strategy="TARGET_CPA", rank_lost=0.6, conversions=5.0),
                     campaign("4", rank_lost=0.2, conversions=5.0)]
        self.assertEqual([c["id"] for c in ag.switch_candidates(campaigns)], ["1"])

    def test_spend_plan(self):
        # Horný odhad = náklady × (strata pre rozpočet ÷ podiel zobrazení); súčet sa orezáva rezervou grantu.
        campaigns = [campaign("1", cost=600.0, budget_lost=0.3, impression_share=0.5, conversions=4.0),
                     campaign("2", cost=100.0, budget_lost=0.5, impression_share=0.4)]            # bez konverzie
        plan = ag.spend_plan(campaigns, 3240.0)
        self.assertAlmostEqual(plan["headroom"], 6760.0)
        self.assertEqual([c["id"] for c in plan["limited"]], ["1"])
        self.assertAlmostEqual(plan["limited"][0]["extra"], 360.0)
        self.assertAlmostEqual(plan["limited"][0]["budget_test"], 160.0)
        self.assertAlmostEqual(plan["extra"], 360.0)
        self.assertAlmostEqual(ag.spend_plan(campaigns, 9900.0)["extra"], 100.0)

    def test_low_spend_account_has_full_headroom(self):
        plan = ag.spend_plan([campaign("1", cost=30.93)], 30.93)
        self.assertAlmostEqual(plan["headroom"], 9969.07)
        self.assertEqual(plan["limited"], [])


if __name__ == "__main__":
    unittest.main()

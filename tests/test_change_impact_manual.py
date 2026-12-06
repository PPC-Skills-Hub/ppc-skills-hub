"""Regresné testy: zmena stratégie a ručne zadaná zmena (--change) v scripts/change_impact.py (20. 11. 2026).
Bez API a bez zápisov."""

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import change_impact as ci  # noqa: E402
from test_change_impact_feature import arch, series  # noqa: E402  (spoločné pomôcky testov zapnutia funkcie)

DAY = date(2026, 9, 1)


class Strategy(unittest.TestCase):
    def test_portfolio_move_is_text_intervention(self):
        row = arch(paka="strategia", pred="", po="customers/1000403257/biddingStrategies/1000518611",
                   pole="bidding_strategy")
        found = ci.interventions([row], {"strategia"}, None)
        self.assertEqual((found[0]["before"], found[0]["after"]),
                         ("vlastná stratégia kampane", "portfólio 1000518611"))

    def test_strategy_type_switch_names_new_type(self):
        row = arch(paka="strategia", pred="", po="", pole="maximize_conversion_value.target_roas")
        self.assertEqual(ci.interventions([row], {"strategia"}, None)[0]["after"], "maximize conversion value")

    def test_target_set_same_day_is_part_of_change_not_disturbance(self):
        rows = [arch(paka="strategia", pred="", po="", pole="maximize_conversion_value"),
                arch(paka="troas", pred="", po="4.0", pole="maximize_conversion_value.target_roas")]
        iv = ci.interventions(rows, {"strategia"}, None)[0]
        today = DAY + timedelta(days=ci.STRATEGY_WINDOW + ci.LEARNING_DAYS + 3)
        res = ci.evaluate_feature(iv, series(DAY - timedelta(days=220), today - timedelta(days=1)), {},
                                  ci.disturbance_index(rows), today, 7, 26, True, n=ci.STRATEGY_WINDOW)
        self.assertNotIn("skipped", res)
        self.assertEqual(res["same_day"], [])


class Manual(unittest.TestCase):
    def test_parse_spec(self):
        iv = ci.manual_change("2026-10-27:generic:nové texty reklám")
        self.assertEqual((iv["day"], iv["match"], iv["after"], iv["paka"]),
                         (date(2026, 10, 27), "generic", "nové texty reklám", "rucne"))
        self.assertEqual(ci.manual_change("2026-10-27:brand")["after"], "ručne zadaná zmena")
        with self.assertRaises(ValueError):
            ci.manual_change("2026-10-27")

    def test_resolve_campaigns_by_name_part(self):
        names = {"1": "s_lead_maxclicks_sk_klimatizácia-generic", "2": "s_lead_maxclicks_sk_brand"}
        iv = ci.resolve_manual(ci.manual_change("2026-10-27:GENERIC"), names)
        self.assertEqual(iv["ids"], ["1"])

    def test_manual_change_evaluated_like_feature(self):
        iv = ci.resolve_manual(ci.manual_change(f"{DAY.isoformat()}:test:nová stránka"), {"1": "x_test", "2": "y"})
        today = DAY + timedelta(days=20)
        daily = series(DAY - timedelta(days=220), today - timedelta(days=1), learning_conv=2.0, learning=0)
        res = ci.evaluate_feature(iv, daily, {}, {}, today, 3, 26, True, n=14, learning=0)
        self.assertNotIn("skipped", res)
        self.assertAlmostEqual(res["treated"]["delta"]["conv"], 1.0)        # 1 → 2 konverzie denne
        self.assertIsNone(ci.observed(res, True))                          # do prevodového pomeru nejde

    def test_manual_change_respects_other_changes_in_window(self):
        iv = ci.resolve_manual(ci.manual_change(f"{DAY.isoformat()}:test"), {"1": "x_test", "2": "y"})
        other = arch(paka="rozpocet", pred="10", po="15", pole="amount_micros", day=DAY + timedelta(days=5))
        today = DAY + timedelta(days=40)
        res = ci.evaluate_feature(iv, series(DAY - timedelta(days=220), today), {}, ci.disturbance_index([other]),
                                  today, 3, 26, True, n=14, learning=0)
        self.assertIn("iný zásah", res["skipped"])


    def test_two_manual_changes_in_one_window_see_each_other(self):
        # kontrola 20. 11. 2026, nález 5: nová stránka 1. 9. a nové reklamy 6. 9. v tej istej kampani
        names = {"1": "x_test", "2": "y"}
        found = [ci.resolve_manual(ci.manual_change(f"{d.isoformat()}:test:{w}"), names)
                 for d, w in ((DAY, "nová stránka"), (DAY + timedelta(days=5), "nové reklamy"))]
        index = {}
        ci.add_manual_to_index(found, index)
        today = DAY + timedelta(days=45)
        daily = series(DAY - timedelta(days=220), today)
        for iv in found:
            res = ci.evaluate_feature(iv, daily, {}, index, today, 3, 26, True, n=14, learning=0)
            self.assertIn("iný zásah", res.get("skipped", ""))

    def test_manual_change_does_not_clash_with_itself(self):
        iv = ci.resolve_manual(ci.manual_change(f"{DAY.isoformat()}:test:stránka"), {"1": "x_test", "2": "y"})
        index = {}
        ci.add_manual_to_index([iv], index)
        today = DAY + timedelta(days=20)
        res = ci.evaluate_feature(iv, series(DAY - timedelta(days=220), today), {}, index, today, 3, 26, True, n=14,
                                  learning=0)
        self.assertNotIn("skipped", res)
        self.assertEqual(res["same_day"], [])


if __name__ == "__main__":
    unittest.main()

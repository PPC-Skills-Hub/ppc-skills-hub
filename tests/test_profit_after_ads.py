"""Regresné testy k zisku po reklame a bodu zvratu zníženia tROAS (21. 10. 2026).

Target ROAS. Modelový prípad je ich príklad
z videa: marža 32,5 %, cieľ 600 → 500 % vyžadoval +52 % útraty, útrata narástla o 22,8 %, hodnota klesla o 3,9 %
a zisk po reklame o 30,9 %. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import budget_advisor as ba  # noqa: E402
import change_impact as ci  # noqa: E402


def result(pre_cost=1000.0, pre_value=6130.0, post_cost=1228.0, post_value=5891.0, paka="troas", before=600.0,
           after=500.0, control=None):
    pre = {"cost": pre_cost, "value": pre_value, "conv": 50.0, "clicks": 1000, "eff": pre_value / pre_cost}
    post = {"cost": post_cost, "value": post_value, "conv": 48.0, "clicks": 1200, "eff": post_value / post_cost}
    delta = {k: ci.rel(post[k], pre[k]) for k in ("cost", "value", "conv", "eff")}
    return {"paka": paka, "before": before, "after": after, "unit": "%", "n": 14, "measurement": None,
            "treated": {"pre": pre, "post": post, "delta": delta}, "control": control}


class Formulas(unittest.TestCase):
    def test_breakeven_growth(self):
        self.assertAlmostEqual(ci.required_spend_growth(6.0, 5.0, 0.325), 0.52, places=2)

    def test_profit_per_100_spend(self):
        self.assertAlmostEqual(ci.profit_after_ads(600, 100, 0.325), 95.0)
        self.assertAlmostEqual(ci.profit_after_ads(500, 100, 0.325), 62.5)

    def test_vat_in_value(self):
        # notebookbazar: marža 60 %, hodnoty s DPH 23 % → bod zvratu 205 %, nie 167 %
        self.assertAlmostEqual(ci.breakeven_roas(0.6, 1.23), 2.05)
        self.assertAlmostEqual(ci.profit_after_ads(1230, 100, 0.6, 1.23), 500.0)

    def test_raising_target_allows_lower_spend(self):
        self.assertLess(ci.required_spend_growth(5.0, 6.0, 0.325), 0)

    def test_target_below_breakeven(self):
        self.assertIsNone(ci.required_spend_growth(6.0, 3.0, 0.325))     # bod zvratu 308 %
        self.assertIsNone(ci.required_spend_growth(3.0, 2.5, 0.325))     # pod bodom zvratu už pred zmenou

    def test_margin_threshold(self):
        self.assertEqual(ci.margin_threshold(100, 400), {"kind": "above", "margin": 0.25})
        self.assertEqual(ci.margin_threshold(100, -50)["kind"], "never")
        self.assertEqual(ci.margin_threshold(-100, 50)["kind"], "always")
        below = ci.margin_threshold(-100, -400, 1.23)                      # menej útraty aj hodnoty
        self.assertEqual(below["kind"], "below")
        self.assertAlmostEqual(below["margin"], 0.3075)
        self.assertEqual(ci.margin_threshold(100, 80)["kind"], "never")    # hraničná marža nad 100 %


class MarginSetup(unittest.TestCase):
    def test_percent_and_share(self):
        self.assertEqual(ci.margin_setup({"margin": 60})["margin"], 0.6)
        self.assertEqual(ci.margin_setup({"margin": 0.6})["margin"], 0.6)

    def test_switch_wins_over_config(self):
        m = ci.margin_setup({"margin": 0.6, "value_vat": 1.23}, margin=40, value_vat=1.0)
        self.assertEqual((m["margin"], m["vat"], m["margin_source"]), (0.4, 1.0, "prepínač --margin"))

    def test_missing_and_invalid(self):
        m = ci.margin_setup({})
        self.assertEqual((m["margin"], m["vat"], m["vat_known"]), (None, 1.0, False))
        with self.assertRaises(ValueError):
            ci.margin_setup({"margin": 150})
        with self.assertRaises(ValueError):
            ci.margin_setup({"value_vat": 23})


class ProfitView(unittest.TestCase):
    def test_video_case(self):
        pv = ci.profit_view(result(), ci.margin_setup({"margin": 0.325}))
        self.assertAlmostEqual(pv["delta"], -0.309, places=2)
        # z dosiahnutých 613 % (Zdroj rátal +52 % z cieľa 600 %, dosiahnutý ROAS je prísnejšie východisko)
        self.assertAlmostEqual(pv["needed_growth"], 0.588, places=3)
        self.assertAlmostEqual(pv["cost_growth"], 0.228, places=3)
        text = "\n".join(ci.profit_lines(pv, ci.margin_setup({"margin": 0.325}), "EUR", 14))
        self.assertIn("musela narásť aspoň o 59 %, zmenila sa o +23 %", text)

    def test_against_control(self):
        control = {"enough": True, "delta": {"cost": 0.0, "value": 0.10}}
        pv = ci.profit_view(result(control=control), ci.margin_setup({"margin": 0.325}))
        expected = 6130 * 1.10 * 0.325 - 1000
        self.assertAlmostEqual(pv["expected"], expected)
        self.assertLess(pv["vs_control"], 0)

    def test_without_margin(self):
        minfo = ci.margin_setup({})
        pv = ci.profit_view(result(), minfo)
        self.assertNotIn("pre", pv)
        self.assertEqual(pv["threshold"]["kind"], "never")              # viac útraty, menej hodnoty
        text = "\n".join(ci.profit_lines(pv, minfo, "EUR", 14))
        self.assertIn("klesol pri akejkoľvek marži", text)
        self.assertIn("na nule pri marži 20 %", text)                   # cieľ 500 % = marža 20 %
        self.assertIn("predpoklad: hodnota konverzií bez DPH", text)

    def test_measurement_change_skips(self):
        res = result()
        res["measurement"] = {"actions": ["x"]}
        self.assertIsNone(ci.profit_view(res, ci.margin_setup({"margin": 0.3})))

    def test_budget_change_has_no_breakeven_line(self):
        pv = ci.profit_view(result(paka="rozpocet", before=100, after=120, post_value=7000),
                            ci.margin_setup({"margin": 0.3}))
        self.assertNotIn("needed_growth", pv)
        self.assertGreater(pv["delta"], 0)


def loosen(target=5.0, ratio=1.2):
    return {"underlying": "UVOĽNIŤ CIEĽ", "target_kind": "roas", "target": target, "ratio_main": ratio}


class CutPricing(unittest.TestCase):
    def test_with_margin(self):
        text = ba.cut_pricing(loosen(), ci.margin_setup({"margin": 0.325}))
        # dosiahnutých 600 % → cieľ 450–475 %: (1,95 − 1) ÷ (4,75 × 0,325 − 1) − 1 = +75 %, pri 450 % +105 %
        self.assertIn("dosiahnutý ROAS 600 % → cieľ 450–475 %", text)
        self.assertIn("aspoň o 75–105 %", text)

    def test_below_breakeven(self):
        text = ba.cut_pricing(loosen(target=2.2, ratio=1.3), ci.margin_setup({"margin": 0.6, "value_vat": 1.23}))
        self.assertIn("nezniž ho pod 205 %", text)

    def test_without_margin(self):
        text = ba.cut_pricing(loosen(), ci.margin_setup({"value_vat": 1.23}))
        self.assertIn("na nule pri marži 27 %", text)                   # 1,23 ÷ 4,5
        self.assertIn("pri marži 30 %", text)
        self.assertNotIn("pri marži 20 %", text)                        # pod bodom zvratu, rast neexistuje

    def test_only_for_loosen_troas(self):
        self.assertEqual(ba.cut_pricing(dict(loosen(), underlying="ZVÝŠIŤ ROZPOČET"), ci.margin_setup({})), "")
        self.assertEqual(ba.cut_pricing(dict(loosen(), target_kind="cpa"), ci.margin_setup({})), "")


if __name__ == "__main__":
    unittest.main()

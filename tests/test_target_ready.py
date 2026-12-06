"""Regresné testy k bráne B4 plánu rozbehu v scripts/budget_advisor.py (20. 10. 2026).

Kampaň bez vlastného cieľa, ktorá dosiahla prah pre cieľ: 30 konverzií (tCPA), pri e-shope 50 (tROAS), rovnomerne
po týždňoch. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import budget_advisor as ba  # noqa: E402


def campaign(strategy="MAXIMIZE_CONVERSIONS", conv=40.0, cost=800.0, value=0.0, **kw):
    return {"strategy": strategy, "brand_tis": False, "target_source": None, "mature_main": 1.0,
            "main": {"conv": conv, "cost": cost, "value": value, "clicks": 1000}, **kw}


class TargetReady(unittest.TestCase):
    def test_lead_gen_ready_for_tcpa(self):
        text = ba.target_ready(campaign(), False, [10, 9, 11, 10])
        self.assertTrue(text.startswith("PRAH SPLNENÝ:"))
        self.assertIn("tCPA 22,00–24,00", text)               # cena 20 €, štart o 10–20 % vyššie
        self.assertIn("lead-review", text)

    def test_maturity_lowers_cpa(self):
        text = ba.target_ready(campaign(mature_main=0.8), False, [10, 9, 11, 10])
        self.assertIn("dosahovaná po dozretí 16,00", text)     # 40 / 0,8 = 50 konverzií

    def test_uneven_weeks_stay_without_target(self):
        # Playbook: 5 jeden týždeň, 25 ďalší = zostať bez cieľa aj pri priemere 30 mesačne.
        text = ba.target_ready(campaign(conv=36), False, [3, 25, 4, 4])
        self.assertTrue(text.startswith("PRAH SPLNENÝ NEROVNOMERNE"))

    def test_below_threshold_and_own_target(self):
        self.assertEqual(ba.target_ready(campaign(conv=29), False, [7, 7, 7, 8]), "")
        self.assertEqual(ba.target_ready(campaign(target_source="kampaň"), False, [10, 10, 10, 10]), "")
        self.assertEqual(ba.target_ready(campaign(brand_tis=True), False, [10, 10, 10, 10]), "")
        self.assertEqual(ba.target_ready(campaign("TARGET_ROAS"), False, [10, 10, 10, 10]), "")

    def test_account_goal_is_not_own_target(self):
        self.assertTrue(ba.target_ready(campaign(target_source="účet"), False, [10, 9, 11, 10]))

    def test_eshop_troas_from_50(self):
        c = campaign("MAXIMIZE_CONVERSION_VALUE", conv=55, cost=1000, value=5000)
        self.assertIn("tROAS 400–450 %", ba.target_ready(c, True, [14, 13, 14, 14]))
        self.assertEqual(ba.target_ready(campaign("MAXIMIZE_CONVERSION_VALUE", conv=40, value=4000), True,
                                         [10, 10, 10, 10]), "")

    def test_from_15_to_max_conversions(self):
        # Používateľ 2. 12. 2026: Search a Shopping na Manual CPC / Max. kliknutiach od 15 konverzií, e-shop aj lead gen.
        eshop = ba.target_ready(campaign("TARGET_SPEND", conv=35, value=3000, channel="SHOPPING"), True, [9, 8, 9, 9])
        self.assertIn("Max. hodnota konverzií bez cieľa", eshop)
        lead = ba.target_ready(campaign("MANUAL_CPC", conv=15, channel="SEARCH"), False, [0, 12, 1, 2])
        self.assertIn("Max. konverzie bez cieľa", lead)                      # nerovnomerné týždne nevadia
        self.assertIn("lead-review", lead)

    def test_max_conversions_step_limits(self):
        def ready(**kw):
            base = {"strategy": "MANUAL_CPC", "conv": 20, "channel": "SEARCH", "name": "s_lead_cpc_sk_okna"}
            return ba.target_ready(campaign(**{**base, **kw}), False, [5, 5, 5, 5])
        self.assertTrue(ready())
        self.assertTrue(ready(name="s_conv_cpc_sk_nonbrand-okna"))
        self.assertEqual(ready(conv=14), "")
        self.assertEqual(ready(strategy="MAXIMIZE_CONVERSIONS"), "")
        self.assertEqual(ready(channel="DISPLAY"), "")
        self.assertEqual(ready(name="s_lead_cpc_sk_brand"), "")
        self.assertEqual(ready(name="shop_conv_maxclicks_sk_zombie", channel="SHOPPING"), "")

    def test_contact_share_in_lead_gen(self):
        self.assertEqual(ba.contact_note(0, 20), "")
        self.assertIn("25 %", ba.contact_note(5, 20))
        self.assertNotIn("najprv over", ba.contact_note(5, 20))
        self.assertIn("najprv over, či sú to dopyty", ba.contact_note(10, 20))

    def test_start_strategy_threshold(self):
        self.assertEqual(ba.START_MIN_CLICKS, 500)                           # 15 konverzií ÷ 3 %
        self.assertTrue(ba.start_strategy(500).startswith("Manual CPC"))
        self.assertTrue(ba.start_strategy(499).startswith("Max. kliknutia so stropom"))

    def test_weekly_conv_windows(self):
        end = date(2026, 10, 16)
        series = {end - timedelta(days=d): {"cost": 1.0, "clicks": 1, "conv": 1.0, "value": 0.0} for d in range(40)}
        self.assertEqual(ba.weekly_conv(series, end), [7.0, 7.0, 7.0, 7.0])


if __name__ == "__main__":
    unittest.main()

"""Regresný test: vlastný cieľ skupiny prebíja cieľ kampane (scripts/budget_advisor.py, 19. 11. 2026).

Svetloshop SK `shop_conv_troas450_sk_ziarovky`: kampaň mala tROAS 450 %, jediná zapnutá skupina `Vnútorné žiarovky`
vlastných 520 %. budget_advisor.py čítal len cieľ kampane, plnenie rátal oproti 450 % a dal verdikt NIČ, hoci
bidding pracoval s 520 %. Bez API: .venv/bin/python -m unittest tests.test_ad_group_targets -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import budget_advisor as ba  # noqa: E402


def campaign(target=4.5, kind="roas", source="kampaň"):
    return {"id": "1", "name": "shop_conv_troas450_sk_ziarovky", "strategy": "TARGET_ROAS", "target_kind": kind,
            "target": target, "target_source": source, "cap": None}


def group(gid, name, roas, own, cid="1"):
    return {"campaign_id": cid, "ad_group_id": gid, "name": name, "roas": roas,
            "roas_source": "AD_GROUP" if own else "CAMPAIGN_BIDDING_STRATEGY", "cpa": None, "cpa_source": ""}


class AdGroupTargetTest(unittest.TestCase):
    def test_single_group_override_replaces_campaign_target(self):
        campaigns = {"1": campaign()}
        ba.apply_ad_group_targets(campaigns, [group("9", "Vnútorné žiarovky", 5.2, True)], {"9": 1605.0})
        c = campaigns["1"]
        self.assertAlmostEqual(c["target"], 5.2)
        self.assertEqual(c["target_source"], "skupiny")
        self.assertTrue(ba.own_target(c))
        text = ba.strategy_text(c)
        self.assertIn("Vnútorné žiarovky 520 %", text)
        self.assertIn("cieľ kampane 450 % neplatí", text)

    def test_mixed_groups_weighted_by_cost(self):
        # skupina s vlastným 6,0 (300 €) a skupina, ktorá dedí 4,0 z kampane (100 €) → 5,5
        campaigns = {"1": campaign(target=4.0)}
        ba.apply_ad_group_targets(campaigns, [group("8", "A", 6.0, True), group("9", "B", 4.0, False)],
                                  {"8": 300.0, "9": 100.0})
        self.assertAlmostEqual(campaigns["1"]["target"], 5.5)

    def test_no_cost_uses_simple_mean(self):
        campaigns = {"1": campaign(target=4.0)}
        ba.apply_ad_group_targets(campaigns, [group("8", "A", 6.0, True), group("9", "B", 4.0, False)], {})
        self.assertAlmostEqual(campaigns["1"]["target"], 5.0)

    def test_inherited_targets_leave_campaign_untouched(self):
        campaigns = {"1": campaign()}
        ba.apply_ad_group_targets(campaigns, [group("9", "Vnútorné žiarovky", 4.5, False)], {"9": 1605.0})
        self.assertEqual(campaigns["1"]["target_source"], "kampaň")
        self.assertAlmostEqual(campaigns["1"]["target"], 4.5)

    def test_campaign_without_target_is_skipped(self):
        campaigns = {"1": campaign(target=None, kind=None, source=None)}
        ba.apply_ad_group_targets(campaigns, [group("9", "X", 5.0, True)], {"9": 10.0})
        self.assertIsNone(campaigns["1"]["target_kind"])

    def test_portfolio_target_is_named_as_overridden(self):
        campaigns = {"1": dict(campaign(target=3.6, source="portfólio"), portfolio_name="Reflektory SEA")}
        ba.apply_ad_group_targets(campaigns, [group("9", "X", 4.0, True)], {"9": 10.0})
        self.assertIn("cieľ portfólia 360 % neplatí", ba.strategy_text(campaigns["1"]))


if __name__ == "__main__":
    unittest.main()

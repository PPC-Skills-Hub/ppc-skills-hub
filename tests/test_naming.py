"""Regresné testy k scripts/naming.py (stratégia v názve kampane, UTM bez stratégie).

Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import naming  # noqa: E402
import utm_setup  # noqa: E402


class UtmName(unittest.TestCase):
    def test_strips_strategy(self):
        self.assertEqual(naming.utm_name("shop_conv_troas450_sk_ziarovky"), "shop_conv_sk_ziarovky")
        self.assertEqual(naming.utm_name("s_conv_tis90_sk_brand"), "s_conv_sk_brand")
        self.assertEqual(naming.utm_name("v_aware_cpv_sk_brand-launch_q4-2026"), "v_aware_sk_brand-launch_q4-2026")
        self.assertEqual(naming.utm_name("shop_conv_maxclicks_sk_sietky-proti-hmyzu"),
                         "shop_conv_sk_sietky-proti-hmyzu")

    def test_keeps_time_frame(self):
        self.assertEqual(naming.utm_name("shop_conv_maxcv_sk_vypredaj_blackfriday"),
                         "shop_conv_sk_vypredaj_blackfriday")

    def test_target_change_keeps_utm(self):
        # Zmena cieľa mení názov, ale nie hodnotu v UTM.
        self.assertEqual(naming.utm_name("pmax_conv_troas350_sk_reflektory"),
                         naming.utm_name("pmax_conv_troas280_sk_reflektory"))

    def test_names_without_strategy_unchanged(self):
        for name in ("s_conv_sk_brand", "SK | SEA | tROAS 360% | Reflektory", "s_lead_sk_it-sprava_evergreen",
                     "shop_conv_sk_cpc", "abc"):
            self.assertEqual(naming.utm_name(name), name)

    def test_utm_setup_uses_utm_name(self):
        self.assertEqual(utm_setup.campaign_param("s_conv_tis90_sk_brand"), "s_conv_sk_brand")
        self.assertEqual(utm_setup.campaign_param("SK | SHO | Žiarovky"), "SK%20%7C%20SHO%20%7C%20%C5%BDiarovky")

    def test_pilot_suffix_only_on_pilot_account(self):
        """Audit 20. 10.: pred overením pilotu nesmie iný účet dostať {product_id} bez --rollout."""
        old = utm_setup.PILOT_VERIFIED
        try:
            utm_setup.PILOT_VERIFIED = False
            self.assertEqual(utm_setup.target_suffix("1000403257"), utm_setup.SUFFIX)          # Svetloshop SK
            self.assertEqual(utm_setup.target_suffix("1000615594"), utm_setup.PREVIOUS_SUFFIXES[0])  # notebookbazar
            self.assertNotIn("{product_id}", utm_setup.target_suffix("1000615594"))
            self.assertEqual(utm_setup.target_suffix("1000615594", rollout=True), utm_setup.SUFFIX)
            utm_setup.PILOT_VERIFIED = True
            self.assertEqual(utm_setup.target_suffix("1000615594"), utm_setup.SUFFIX)
        finally:
            utm_setup.PILOT_VERIFIED = old


class ExpectedToken(unittest.TestCase):
    def test_roas(self):
        self.assertEqual(naming.expected_token("TARGET_ROAS", target_roas=4.5), "troas450")
        self.assertEqual(naming.expected_token("TARGET_ROAS", target_roas=4.048), "troas405")
        self.assertEqual(naming.expected_token("MAXIMIZE_CONVERSION_VALUE", target_roas=3.6), "troas360")
        self.assertEqual(naming.expected_token("MAXIMIZE_CONVERSION_VALUE"), "maxcv")

    def test_cpa_and_conversions(self):
        self.assertEqual(naming.expected_token("MAXIMIZE_CONVERSIONS"), "maxconv")
        self.assertEqual(naming.expected_token("MAXIMIZE_CONVERSIONS", target_cpa_micros=25_000_000), "tcpa25")
        self.assertEqual(naming.expected_token("TARGET_CPA", target_cpa_micros=24_600_000), "tcpa25")

    def test_other(self):
        self.assertEqual(naming.expected_token("TARGET_SPEND"), "maxclicks")
        # Target CPC (Demand Gen na návštevnosť): skratka bez čísla, do UTM nejde
        self.assertEqual(naming.expected_token("TARGET_CPC"), "tcpc")
        self.assertEqual(naming.strategy_token("dg_traffic_tcpc_sk_ziarovky"), "tcpc")
        self.assertEqual(naming.utm_name("dg_traffic_tcpc_sk_ziarovky"), "dg_traffic_sk_ziarovky")
        self.assertEqual(naming.expected_token("TARGET_IMPRESSION_SHARE", impression_share_micros=900_000), "tis90")
        self.assertEqual(naming.expected_token("MANUAL_CPC"), "cpc")
        self.assertEqual(naming.expected_token("TARGET_CPV"), "cpv")
        self.assertEqual(naming.expected_token("TARGET_CPM"), "cpm")
        self.assertIsNone(naming.expected_token("COMMISSION"))


class Mismatch(unittest.TestCase):
    def test_mismatch(self):
        self.assertEqual(naming.strategy_mismatch("shop_conv_troas450_sk_ziarovky", "troas500"), "troas450")
        self.assertIsNone(naming.strategy_mismatch("shop_conv_troas450_sk_ziarovky", "troas450"))

    def test_not_checked(self):
        # Starý tvar názvu a neznáma stratégia sa nehlásia.
        self.assertIsNone(naming.strategy_mismatch("SK | SHO | tROAS | Žiarovky", "troas450"))
        self.assertIsNone(naming.strategy_mismatch("s_conv_sk_brand", "tis90"))
        self.assertIsNone(naming.strategy_mismatch("v_aware_cpc_sk_brand", None))


if __name__ == "__main__":
    unittest.main()


class GroupTargetMismatch(unittest.TestCase):
    """Vlastný cieľ skupiny prebíja cieľ kampane (Svetloshop SK Žiarovky 19. 11. 2026: názov a kampaň 450 %, skupina 520 %)."""

    def test_single_group_override_is_reported(self):
        found = naming.group_target_mismatch("shop_conv_troas450_sk_ziarovky", "TARGET_ROAS", "troas450",
                                             [("Vnútorné žiarovky", 5.2, 0)], inheriting=0)
        self.assertEqual(found[0], "troas450")
        self.assertIn("Vnútorné žiarovky troas520", found[1])
        self.assertIn("neplatí", found[1])

    def test_name_matching_group_target_passes(self):
        self.assertIsNone(naming.group_target_mismatch("shop_conv_troas520_sk_ziarovky", "TARGET_ROAS", "troas450",
                                                       [("Vnútorné žiarovky", 5.2, 0)], inheriting=0))

    def test_mixed_group_and_inherited_targets_cannot_match_one_name(self):
        found = naming.group_target_mismatch("shop_conv_troas450_sk_ziarovky", "TARGET_ROAS", "troas450",
                                             [("A", 5.2, 0)], inheriting=2)
        self.assertIn("dedí ho 2 skupín", found[1])

    def test_old_name_without_strategy_is_not_checked(self):
        self.assertIsNone(naming.group_target_mismatch("SK | SHO | Žiarovky", "TARGET_ROAS", "troas450",
                                                       [("A", 5.2, 0)], inheriting=0))

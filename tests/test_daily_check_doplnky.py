"""Regresné testy k doplnkom dennej kontroly (22. 10. 2026).

CONV_DROP dostane GA4 ako druhý zdroj (meranie
v Ads, alebo web?), ZERO_SPEND kampane rozlíši 0 zobrazení od zobrazení bez kliknutia a EXTERNAL vypíše presné
zmenené polia. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import daily_check as dc  # noqa: E402


def shop(mobile: dict, desktop: dict) -> dict:
    return {"mobile": mobile, "desktop": desktop}


# Okno pred poklesom v tvare Svetloshop SK (bez begin_checkout): nákupy 40 + 20, zapojené relácie 3 000 + 500
PREV = shop({"sessions": 3000, "view_item": 4000, "add_to_cart": 400, "purchase": 40},
            {"sessions": 500, "view_item": 600, "add_to_cart": 180, "purchase": 20})


class Ga4DiagnosisTest(unittest.TestCase):
    def test_ga4_holds_points_to_ads_measurement(self):
        now = shop({"sessions": 2900, "view_item": 3900, "add_to_cart": 390, "purchase": 38},
                   {"sessions": 510, "view_item": 610, "add_to_cart": 175, "purchase": 19})
        text = dc.ga4_diagnosis(now, PREV, "value")
        self.assertIn("nákupy 60 → 57", text)
        self.assertIn("meranie v Google Ads", text)
        self.assertNotIn("lieviku", text)

    def test_mobile_checkout_broken_shows_step_and_device(self):
        # Mobil: košíky držia, nákupy takmer zmizli; počítač v poriadku. Celkovo −57 %.
        now = shop({"sessions": 2950, "view_item": 3950, "add_to_cart": 395, "purchase": 6},
                   {"sessions": 500, "view_item": 600, "add_to_cart": 180, "purchase": 20})
        text = dc.ga4_diagnosis(now, PREV, "value")
        self.assertIn("Pokles je aj v GA4 pri držiacej návštevnosti", text)
        self.assertIn("košík → nákup", text)
        self.assertIn("hlavne na mobile", text)

    def test_traffic_drop_is_named(self):
        now = shop({"sessions": 1500, "view_item": 2000, "add_to_cart": 200, "purchase": 15},
                   {"sessions": 250, "view_item": 300, "add_to_cart": 90, "purchase": 8})
        self.assertIn("návštevnosť celého webu", dc.ga4_diagnosis(now, PREV, "value"))

    def test_lead_gen_uses_key_events(self):
        prev = shop({"sessions": 100, "key_events": 8}, {"sessions": 50, "key_events": 4})
        now = shop({"sessions": 100, "key_events": 8}, {"sessions": 50, "key_events": 3})
        text = dc.ga4_diagnosis(now, prev, "conv")
        self.assertIn("kľúčové udalosti 12 → 11", text)
        self.assertIn("meranie v Google Ads", text)

    def test_small_base_gives_no_verdict(self):
        prev = shop({"sessions": 30, "key_events": 2}, {"sessions": 20, "key_events": 1})
        now = shop({"sessions": 30, "key_events": 0}, {"sessions": 20, "key_events": 0})
        text = dc.ga4_diagnosis(now, prev, "conv")
        self.assertIn("málo konverzií", text)
        self.assertNotIn("meranie v Google Ads", text)

    def test_missing_metric_falls_back_to_purchase(self):
        now = shop({"sessions": 2900, "purchase": 39}, {"sessions": 500, "purchase": 20})
        self.assertIn("nákupy", dc.ga4_diagnosis(now, PREV, None))


class ZeroSpendTextTest(unittest.TestCase):
    def test_impressions_mean_losing_auctions(self):
        text = dc.zero_spend_text(12.0, 950, "EUR")
        self.assertIn("950 zobrazení", text)
        self.assertIn("prehráva aukcie", text)

    def test_no_impressions_means_not_serving(self):
        self.assertIn("kampaň nebeží", dc.zero_spend_text(12.0, 0, "EUR"))


class DescribeChangesTest(unittest.TestCase):
    def test_fields_and_operations(self):
        changes = [
            {"resource": "CAMPAIGN", "operation": "UPDATE",
             "fields": ["geo_target_type_setting.positive_geo_target_type"]},
            {"resource": "CAMPAIGN_BUDGET", "operation": "UPDATE", "fields": ["amount_micros"]},
            {"resource": "AD_GROUP_CRITERION", "operation": "CREATE", "fields": ["keyword.text", "status"]},
            {"resource": "AD_GROUP_CRITERION", "operation": "CREATE", "fields": ["keyword.text"]},
            {"resource": "AD_GROUP_CRITERION", "operation": "REMOVE", "fields": []},
        ]
        text = dc.describe_changes(changes)
        self.assertIn("CAMPAIGN: geo_target_type_setting.positive_geo_target_type", text)
        self.assertIn("CAMPAIGN_BUDGET: amount_micros", text)
        self.assertIn("AD_GROUP_CRITERION: 2× nové; 1× odstránené", text)
        self.assertNotIn("keyword.text", text)  # pri vytvorení sa polia nevypisujú

    def test_many_fields_are_counted(self):
        fields = [f"f{i}" for i in range(9)]
        text = dc.describe_changes([{"resource": "CAMPAIGN", "operation": "UPDATE", "fields": fields}])
        self.assertIn("+3 ďalšie", text)


class FakeGA:
    def __init__(self, rows):
        self.rows = rows

    def search(self, customer_id, query):
        return self.rows


class ExternalChangesFieldsTest(unittest.TestCase):
    def test_fields_are_read_from_change_event(self):
        row = NS(change_event=NS(
            change_date_time="2026-10-21 10:15:00", user_email="klient@example.sk", client_type=NS(name="GOOGLE_ADS_WEB_CLIENT"),
            change_resource_type=NS(name="CAMPAIGN"), resource_change_operation=NS(name="UPDATE"),
            changed_fields=NS(paths=["network_settings.target_content_network"]), campaign=""))
        changes, truncated = dc.fetch_external_changes(FakeGA([row]), "1", 3, date(2026, 10, 21), [])
        self.assertFalse(truncated)
        self.assertEqual(changes[0]["fields"], ["network_settings.target_content_network"])
        self.assertEqual(changes[0]["operation"], "UPDATE")


if __name__ == "__main__":
    unittest.main()

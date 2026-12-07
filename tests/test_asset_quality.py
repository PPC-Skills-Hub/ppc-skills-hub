"""Regresné testy časti „Kvalita assetov“ (scripts/asset_coverage.py, 7. 12. 2026).

Koncový dátum, rok a sezóna v texte, odkaz na tú istú stránku ako reklama, užšia sada, ktorá skrýva väčšiu,
assety vytvorené Googlom a reťaz presmerovaní. Bez API a bez webu:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import asset_coverage as ac  # noqa: E402

TODAY = date(2026, 12, 7)


def link(level="kampaň", field_type="SITELINK", urls=(), campaign_id=1, ad_group_id=0, source="ADVERTISER",
         text="", end_date="", asset_id=10):
    return {"level": level, "campaign_id": campaign_id, "ad_group_id": ad_group_id, "where": level,
            "field_type": field_type, "source": source, "asset_id": asset_id, "text": text, "label": text,
            "key": (level, campaign_id, ad_group_id, asset_id, field_type), "end_date": end_date,
            "final_urls": list(urls)}


class NormalizeUrlTest(unittest.TestCase):
    def test_scheme_www_slash_and_tracking_do_not_matter(self):
        base = ac.normalize_url("https://www.shop.sk/kategoria/")
        for variant in ("http://shop.sk/kategoria", "https://SHOP.sk/kategoria/?utm_source=google&gclid=abc",
                        "https://www.shop.sk/kategoria#recenzie", "https://shop.sk/kategoria/?gad_source=1&_gl=x"):
            self.assertEqual(ac.normalize_url(variant), base, variant)

    def test_content_parameters_and_path_matter(self):
        self.assertNotEqual(ac.normalize_url("https://shop.sk/kategoria?farba=biela"),
                            ac.normalize_url("https://shop.sk/kategoria"))
        self.assertNotEqual(ac.normalize_url("https://shop.sk/kategoria/podkategoria"),
                            ac.normalize_url("https://shop.sk/kategoria"))
        self.assertEqual(ac.normalize_url("https://shop.sk/k?b=2&a=1"), ac.normalize_url("https://shop.sk/k?a=1&b=2"))


class SamePageTest(unittest.TestCase):
    ADS = {("ad_group", 7): {"shop.sk/brany"}, ("campaign", 1): {"shop.sk/brany", "shop.sk/vrata"},
           ("campaign", 2): {"shop.sk/okna"}, "all": {"shop.sk/brany", "shop.sk/vrata", "shop.sk/okna"}}

    def test_campaign_sitelink_compared_with_ads_of_its_campaign_only(self):
        hit = link(urls=["https://www.shop.sk/vrata/?utm_source=x"], campaign_id=1)
        other = link(urls=["https://shop.sk/okna"], campaign_id=1)      # stránka reklamy inej kampane
        found = ac.same_page_links([hit, other], self.ADS)
        self.assertEqual([f["final_urls"] for f in found], [hit["final_urls"]])

    def test_ad_group_and_account_level(self):
        group = link(level="skupina", urls=["https://shop.sk/vrata"], campaign_id=1, ad_group_id=7)
        self.assertEqual(ac.same_page_links([group], self.ADS), [])     # skupina 7 vedie na /brany, nie /vrata
        account = link(level="účet", urls=["https://shop.sk/okna/"], campaign_id=0)
        self.assertEqual(len(ac.same_page_links([account], self.ADS)), 1)

    def test_other_asset_types_ignored(self):
        promo = link(field_type="PROMOTION", urls=["https://shop.sk/brany"])
        self.assertEqual(ac.same_page_links([promo], self.ADS), [])


class StaleTest(unittest.TestCase):
    def test_end_date(self):
        self.assertEqual(ac.end_date_state("2026-11-30", TODAY), "skončil 30. 11. 2026")
        self.assertEqual(ac.end_date_state("2026-12-14", TODAY), "končí 14. 12. 2026")     # presne 7 dní
        self.assertIsNone(ac.end_date_state("2026-12-15", TODAY))
        self.assertIsNone(ac.end_date_state("", TODAY))
        self.assertIsNone(ac.end_date_state("nezmysel", TODAY))

    def test_year_in_text(self):
        self.assertEqual(ac.stale_year("Novinky 2025, skladom", TODAY), 2025)
        self.assertEqual(ac.stale_year("Akcia do 31.12.2025", TODAY), 2025)
        self.assertIsNone(ac.stale_year("Kolekcia 2026 a 2027", TODAY))
        self.assertIsNone(ac.stale_year("od 2025,00 € · kód 120254", TODAY))    # cena a kód nie sú rok

    def test_season_outside_its_window(self):
        self.assertEqual(ac.stale_season("Black Friday zľavy", TODAY), "Black Friday")
        self.assertIsNone(ac.stale_season("Black Friday zľavy", date(2026, 11, 20)))
        self.assertIsNone(ac.stale_season("Vianočné darčeky", TODAY))
        self.assertEqual(ac.stale_season("Vianočné darčeky", date(2027, 2, 1)), "Viano")
        self.assertIsNone(ac.stale_season("Zimný výpredaj", date(2027, 1, 20)))             # okno cez Nový rok
        self.assertIsNone(ac.stale_season("Doprava zadarmo", TODAY))

    def test_reasons_combined(self):
        reasons = ac.stale_reasons(link(text="Black Friday 2025", end_date="2026-11-30"), TODAY)
        self.assertEqual(len(reasons), 3)
        self.assertEqual(ac.stale_reasons(link(text="Doprava zadarmo"), TODAY), [])


class HiddenSetTest(unittest.TestCase):
    def test_narrow_callout_set_hides_wider_account_set(self):
        hidden = ac.hidden_wider_set("CALLOUT", {1, 2, 3, 4, 5, 6}, {7, 8}, set())
        self.assertEqual(hidden, {"used": "kampaň", "used_n": 2, "hidden": "účet", "hidden_n": 6})

    def test_no_finding_when_narrow_set_meets_target_or_nothing_above(self):
        self.assertIsNone(ac.hidden_wider_set("CALLOUT", {1, 2, 3, 4, 5, 6}, {7, 8, 9, 10}, set()))
        self.assertIsNone(ac.hidden_wider_set("CALLOUT", set(), {7, 8}, set()))
        self.assertIsNone(ac.hidden_wider_set("CALLOUT", {1}, {7, 8}, set()))         # vyššie je menšia sada
        self.assertIsNone(ac.hidden_wider_set("CALLOUT", {1, 2}, set(), set()))        # účet je najvyššia úroveň

    def test_sitelinks_show_together_so_never_hidden(self):
        self.assertIsNone(ac.hidden_wider_set("SITELINK", {1, 2, 3, 4, 5, 6}, {7}, set()))

    def test_ad_group_set_hides_campaign_set(self):
        hidden = ac.hidden_wider_set("STRUCTURED_SNIPPET", {1}, {2, 3, 4}, {5})
        self.assertEqual((hidden["used"], hidden["hidden"], hidden["hidden_n"]), ("skupina", "kampaň", 3))


class AutoCreatedTest(unittest.TestCase):
    def test_only_google_created_links_grouped_with_performance(self):
        a = link(level="skupina", field_type="AD_IMAGE", source=ac.AUTO_SOURCE, asset_id=1, ad_group_id=5)
        b = link(level="skupina", field_type="AD_IMAGE", source=ac.AUTO_SOURCE, asset_id=2, ad_group_id=5)
        own = link(level="skupina", field_type="AD_IMAGE", asset_id=3, ad_group_id=5)
        groups = ac.summarize_auto([a, b, own], {a["key"]: (100, 4), own["key"]: (900, 50)})
        self.assertEqual(len(groups), 1)
        g = groups[0]
        self.assertEqual((g["count"], g["served"], g["impressions"], g["clicks"]), (2, 1, 100, 4))
        self.assertEqual(g["items"][0]["impressions"], 100)       # najzobrazovanejší prvý

    def test_none(self):
        self.assertEqual(ac.summarize_auto([link()], {}), [])


class RedirectChainTest(unittest.TestCase):
    def test_note_from_two_hops(self):
        self.assertIsNone(ac.redirect_note({"hops": 1}))
        self.assertIsNone(ac.redirect_note({}))
        self.assertIn("2 presmerovaní", ac.redirect_note({"hops": 2}))


if __name__ == "__main__":
    unittest.main()

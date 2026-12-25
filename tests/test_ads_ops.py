"""Regresné testy hotových operácií zápisu (scripts/ads_ops.py, 24. 12. 2026): čítanie zadania, kontroly pred
odoslaním a skladanie operácií nad falošným účtom. Bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import re
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import ads_ops as ops  # noqa: E402
import ads_write as aw  # noqa: E402
from test_ads_write import REAL, FakeAds, FakeClient, KNOWN  # noqa: E402


class Zadanie(unittest.TestCase):
    def test_umiestnenie_podla_tvaru(self):
        self.assertEqual(ops.placement_of("https://Spam.com/"), ("placement.url", "spam.com"))
        self.assertEqual(ops.placement_of("mobileapp::2-com.sec.android.app"), ("mobile_application.app_id", "2-com.sec.android.app"))
        self.assertEqual(ops.placement_of("1-123456789"), ("mobile_application.app_id", "1-123456789"))
        self.assertEqual(ops.placement_of("youtube.com/channel/UCabcdefghijklmnopqrstuv"),
                         ("youtube_channel.channel_id", "UCabcdefghijklmnopqrstuv"))
        self.assertEqual(ops.placement_of("https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
                         ("youtube_video.video_id", "dQw4w9WgXcQ"))
        with self.assertRaises(ops.Stop):
            ops.placement_of("toto nie je web")

    def test_hole_id_podla_prepinaca(self):
        self.assertEqual(ops.typed_placement("youtube_video", "dQw4w9WgXcQ"), ("youtube_video.video_id", "dQw4w9WgXcQ"))
        self.assertEqual(ops.typed_placement("youtube_channel", "UCabcdefghijklmnopqrstuv"),
                         ("youtube_channel.channel_id", "UCabcdefghijklmnopqrstuv"))
        self.assertEqual(ops.typed_placement("app", "mobileapp::2-com.hra"), ("mobile_application.app_id", "2-com.hra"))
        with self.assertRaises(ops.Stop):
            ops.typed_placement("app", "spam.com")

    def test_polozky_zo_suboru_bez_opakovania(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as fh:
            fh.write("spam.com\n# komentár\n\nhry.top  # poznámka\nSPAM.com\n")
        self.assertEqual(ops.read_items(["prvy.sk"], fh.name), ["prvy.sk", "spam.com", "hry.top"])

    def test_nove_oproti_existujucim(self):
        wanted = [("placement.url", "spam.com"), ("placement.url", "nove.sk")]
        new, have = ops.split_new(wanted, {("placement.url", "SPAM.com")})
        self.assertEqual((new, have), ([("placement.url", "nove.sk")], [("placement.url", "spam.com")]))

    def test_texty_a_datumy(self):
        ops.check_texts(["Doprava zdarma"], ops.CALLOUT_MAX, "Popisok", no_exclamation=True)
        with self.assertRaises(ops.Stop):
            ops.check_texts(["x" * 26], ops.CALLOUT_MAX, "Popisok")
        with self.assertRaises(ops.Stop):
            ops.check_texts(["Kúp teraz!"], ops.CALLOUT_MAX, "Popisok", no_exclamation=True)
        ops.check_dates("2026-12-27", "2027-01-06", today=date(2026, 12, 24))
        for start, end in (("2027-01-06", "2026-12-27"), (None, "2026-12-01"), ("27.12.2026", None)):
            with self.assertRaises(ops.Stop):
                ops.check_dates(start, end, today=date(2026, 12, 24))

    def test_odkaz_na_podstranku(self):
        self.assertEqual(ops.parse_sitelink("Výpredaj|https://e.sk/v|Až −40 %|Do 6. 1."),
                         {"text": "Výpredaj", "url": "https://e.sk/v", "d1": "Až −40 %", "d2": "Do 6. 1."})
        self.assertEqual(ops.parse_sitelink("Kontakt|https://e.sk/k"), {"text": "Kontakt", "url": "https://e.sk/k"})
        for bad in ("Kontakt|e.sk/k", "Kontakt|https://e.sk/k|len jeden popis", "x" * 26 + "|https://e.sk"):
            with self.assertRaises(ops.Stop):
                ops.parse_sitelink(bad)

    def test_dni_a_cas(self):
        self.assertEqual(ops.parse_days("po-pi"), ops.DAYS[:5])
        self.assertEqual(ops.parse_days("so,ne,po"), ["MONDAY", "SATURDAY", "SUNDAY"])
        self.assertEqual(ops.parse_days("all"), ops.DAYS)
        self.assertEqual(ops.parse_time("7:00"), (7, "ZERO"))
        self.assertEqual(ops.parse_time("23:30"), (23, "THIRTY"))
        self.assertEqual(ops.parse_time("24:00"), (24, "ZERO"))
        for bad in ("pi-po", "pondelok"):
            with self.assertRaises(ops.Stop):
                ops.parse_days(bad)
        for bad in ("7:10", "25:00", "24:15", "ráno"):
            with self.assertRaises(ops.Stop):
                ops.parse_time(bad)

    def test_rozvrh_polia(self):
        rows = ops.schedule_fields("customers/1/campaigns/2", ["MONDAY", "TUESDAY"], (7, "ZERO"), (23, "THIRTY"))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["ad_schedule.end_minute"], "THIRTY")
        with self.assertRaises(ops.Stop):
            ops.schedule_fields("c", ["MONDAY"], (9, "ZERO"), (9, "ZERO"))

    def test_kanaly_demand_gen(self):
        on_all = {f: True for f in ops.DG_CHANNELS.values()}
        new = ops.dg_channels(on_all, [], ["shorts", "display"])
        self.assertEqual([f for f, v in new.items() if not v], ["youtube_shorts", "display"])
        unset = {f: False for f in ops.DG_CHANNELS.values()}          # skupina bez vybraných kanálov beží na všetkých
        self.assertEqual(sum(ops.dg_channels(unset, [], ["shorts"]).values()), 5)
        with self.assertRaises(ops.Stop):
            ops.dg_channels(on_all, [], list(ops.DG_CHANNELS))          # všetko vypnuté
        with self.assertRaises(ops.Stop):
            ops.dg_channels(on_all, ["gmail"], ["gmail"])
        with self.assertRaises(ops.Stop):
            ops.dg_channels(on_all, ["tiktok"], [])

    def test_stranka_so_stitkami(self):
        self.assertEqual(ops.parse_page("https://e.sk/kosacky|kosacky, zahrada,kosacky"),
                         ("https://e.sk/kosacky", ["kosacky", "zahrada"]))
        self.assertEqual(ops.parse_page("https://e.sk/"), ("https://e.sk/", []))
        for bad in ("e.sk/kosacky", "https://e.sk/a|" + "x" * 81, "https://e.sk/a|jeden;dva"):
            with self.assertRaises(ops.Stop):
                ops.parse_page(bad)

    def test_ai_max_po_castiach(self):
        T, U, IN, OUT = ops.TEXTS, ops.URL_EXPANSION, "OPTED_IN", "OPTED_OUT"
        # zapnutie dá len rozširovanie dopytov; texty a URL výslovne vypnuté, aj keď ich kampaň mala z rozhrania zapnuté
        self.assertEqual(ops.automation_plan([(T, IN), (U, IN)], False, True, None, None), (True, [(T, OUT), (U, OUT)]))
        self.assertEqual(ops.automation_plan([], False, True, None, None), (True, [(T, OUT), (U, OUT)]))
        # ďalší krok: texty; rozšírenie URL ostáva
        self.assertEqual(ops.automation_plan([(T, OUT), (U, OUT)], True, None, True, None), (True, [(T, IN), (U, OUT)]))
        # vypnutie odhlási oboje v tej istej požiadavke a iné typy automatiky nechá
        self.assertEqual(ops.automation_plan([("GENERATE_IMAGE_EXTRACTION", IN), (T, IN), (U, IN)], True, False, None, None),
                         (False, [("GENERATE_IMAGE_EXTRACTION", IN), (T, OUT), (U, OUT)]))
        # vypnutie textov stiahne aj rozšírenie URL
        self.assertEqual(ops.automation_plan([(T, IN), (U, IN)], True, None, False, None), (True, [(T, OUT), (U, OUT)]))
        for args in (([], True, None, None, True),            # URL bez textov
                     ([], False, None, True, None),           # texty bez AI Max
                     ([(T, IN)], True, False, True, None)):   # vypnúť a zároveň zapnúť texty
            with self.assertRaises(ops.Stop):
                ops.automation_plan(*args)

    def test_rezim_publik_necha_ostatne_rozmery(self):
        self.assertEqual(ops.restrictions_with_audience([("KEYWORD", False), ("AUDIENCE", False)], True),
                         [("KEYWORD", False), ("AUDIENCE", True)])

    def test_prave_jedna_uroven(self):
        self.assertEqual(ops.scope_of(NS(account=True, campaign_id=None, ad_group_id=None)), ("account", [""]))
        self.assertEqual(ops.scope_of(NS(account=False, campaign_id=["1"], ad_group_id=None)), ("campaign", ["1"]))
        for bad in (NS(account=True, campaign_id=["1"], ad_group_id=None), NS(account=False, campaign_id=None, ad_group_id=None)):
            with self.assertRaises(ops.Stop):
                ops.scope_of(bad)

    def test_id_len_cisla(self):
        self.assertEqual(ops.ids_sql(["12", "34"]), "12, 34")
        with self.assertRaises(ops.Stop):
            ops.ids_sql(["12 OR 1=1"])


class Operacie(unittest.TestCase):
    """Skladanie operácií nad falošným účtom: čo sa pošle, čo sa preskočí a kedy sa beh zastaví."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ads = FakeAds({})
        self.rows: dict[str, list] = {}

        def make_run(args, purpose, **allow):
            run = aw.WriteRun("novostav", "123", purpose, apply=args.apply, client=FakeClient(self.ads),
                              log_dir=Path(self.tmp.name), known_accounts=KNOWN, label=False, **allow)
            run._search = lambda query: self.rows.get(re.search(r"FROM (\w+)", query).group(1), [])
            run.read = lambda infos: {}
            run.verify = lambda infos, results: []
            return run

        for target, new in (("ads_ops.make_run", make_run), ("builtins.print", mock.Mock())):
            patcher = mock.patch(target, new)
            patcher.start()
            self.addCleanup(patcher.stop)

    def sent(self):
        return [aw.describe(m) for m in self.ads.requests[-1].mutate_operations]

    @staticmethod
    def campaign(cid="1", name="K", channel="SEARCH", restrictions=()):
        e = REAL.enums
        return NS(campaign=NS(id=int(cid), resource_name=f"customers/123/campaigns/{cid}", name=name,
                              status=e.CampaignStatusEnum.ENABLED,
                              advertising_channel_type=e.AdvertisingChannelTypeEnum[channel],
                              targeting_setting=NS(target_restrictions=[
                                  NS(targeting_dimension=e.TargetingDimensionEnum[d], bid_only=b) for d, b in restrictions])))

    def test_vylucenia_pre_ucet_preskocia_existujuce(self):
        self.rows["customer_negative_criterion"] = [NS(customer_negative_criterion=NS(
            placement=NS(url="spam.com"), mobile_application=NS(app_id=""), youtube_channel=NS(channel_id=""),
            youtube_video=NS(video_id="")))]
        self.assertEqual(ops.main(["umiestnenia", "--client", "novostav", "--account",
                                   "--url", "spam.com", "--url", "hry.top", "--app", "2-com.hra"]), 0)
        sent = self.sent()
        self.assertTrue(self.ads.requests[-1].validate_only)                      # bez --apply len náhľad
        self.assertEqual([(d["resource"], d["fields"]) for d in sent],
                         [("customer_negative_criterion", {"placement.url": "hry.top"}),
                          ("customer_negative_criterion", {"mobile_application.app_id": "2-com.hra"})])

    def test_novy_zoznam_vyluceni_sa_zalozi_a_pripoji(self):
        self.rows["campaign"] = [self.campaign("1", "GDN", "DISPLAY")]
        ops.main(["umiestnenia", "--client", "novostav", "--list", "Vylúčenia", "--url", "spam.com", "--campaign-id", "1"])
        self.assertEqual([d["resource"] for d in self.sent()], ["shared_set", "shared_criterion", "campaign_shared_set"])
        self.assertEqual(self.sent()[0]["fields"]["type_"], "NEGATIVE_PLACEMENTS")

    def test_publikum_v_cieleni_zastavi_bez_prepinaca(self):
        self.rows["campaign"] = [self.campaign(restrictions=[("AUDIENCE", False)])]
        self.assertEqual(ops.main(["publika", "--client", "novostav", "--campaign-id", "1", "--user-list", "9"]), 1)
        self.assertEqual(self.ads.requests, [])

    def test_publikum_s_nastavenim_pozorovania(self):
        self.rows["campaign"] = [self.campaign(restrictions=[("KEYWORD", False)])]
        ops.main(["publika", "--client", "novostav", "--campaign-id", "1", "--user-list", "9",
                  "--user-interest", "80204", "--set-observation"])
        sent = self.sent()
        self.assertEqual([(d["resource"], d["kind"]) for d in sent],
                         [("campaign", "update"), ("campaign_criterion", "create"), ("campaign_criterion", "create")])
        self.assertEqual(sent[0]["fields"]["targeting_setting.target_restrictions"],
                         [{"targeting_dimension": 2, "bid_only": False}, {"targeting_dimension": 3, "bid_only": True}])
        self.assertEqual(sent[1]["fields"]["user_list.user_list"], "customers/123/userLists/9")
        self.assertEqual(sent[2]["fields"]["user_interest.user_interest_category"], "customers/123/userInterests/80204")

    def test_popisky_s_datumom_na_kampani(self):
        self.rows["campaign"] = [self.campaign()]
        ops.main(["popisky", "--client", "novostav", "--campaign-id", "1", "--text", "Doprava zdarma",
                  "--start", "2027-01-02", "--end", "2027-01-06"])
        sent = self.sent()
        self.assertEqual([d["resource"] for d in sent], ["asset", "campaign_asset"])
        self.assertEqual(sent[0]["fields"]["callout_asset.end_date"], "2027-01-06")
        self.assertEqual(sent[1]["fields"]["field_type"], "CALLOUT")
        self.assertEqual(sent[1]["fields"]["campaign"], "customers/123/campaigns/1")

    def test_dlhy_popisok_sa_neodosle(self):
        self.assertEqual(ops.main(["popisky", "--client", "novostav", "--account", "--text", "x" * 30]), 1)
        self.assertEqual(self.ads.requests, [])

    def test_rozvrh_existujuci_zastavi_a_replace_ho_nahradi(self):
        e = REAL.enums
        self.rows["campaign"] = [self.campaign()]
        self.rows["campaign_criterion"] = [NS(campaign=NS(id=1), campaign_criterion=NS(
            resource_name="customers/123/campaignCriteria/1~5",
            ad_schedule=NS(day_of_week=e.DayOfWeekEnum.MONDAY, start_hour=8, end_hour=17)))]
        base = ["rozvrh", "--client", "novostav", "--campaign-id", "1", "--days", "po-pi", "--from", "7:00", "--to", "20:00"]
        self.assertEqual(ops.main(base), 1)
        self.assertEqual(self.ads.requests, [])
        self.assertEqual(ops.main(base + ["--replace"]), 0)
        kinds = [(d["resource"], d["kind"]) for d in self.sent()]
        self.assertEqual(kinds, [("campaign_criterion", "remove")] + [("campaign_criterion", "create")] * 5)

    def search_campaign(self, enabled=False, settings=(), bidding="MAXIMIZE_CONVERSIONS", cid=1):
        e = REAL.enums
        return NS(campaign=NS(id=cid, resource_name=f"customers/123/campaigns/{cid}", name="Search",
                              status=e.CampaignStatusEnum.ENABLED,
                              advertising_channel_type=e.AdvertisingChannelTypeEnum.SEARCH,
                              bidding_strategy_type=e.BiddingStrategyTypeEnum[bidding],
                              ai_max_setting=NS(enable_ai_max=enabled),
                              targeting_setting=NS(target_restrictions=[]),
                              asset_automation_settings=[NS(asset_automation_type=e.AssetAutomationTypeEnum[t],
                                                            asset_automation_status=e.AssetAutomationStatusEnum[s])
                                                         for t, s in settings]))

    def test_ai_max_zapnutie_posle_texty_a_url_vyslovne_vypnute(self):
        self.rows["campaign"] = [self.search_campaign()]
        self.assertEqual(ops.main(["ai-max", "--client", "novostav", "--campaign-id", "1", "--on"]), 0)
        fields = self.sent()[0]["fields"]
        self.assertIs(fields["ai_max_setting.enable_ai_max"], True)
        e = REAL.enums
        self.assertEqual(fields["asset_automation_settings"], [
            {"asset_automation_type": e.AssetAutomationTypeEnum.TEXT_ASSET_AUTOMATION.value,
             "asset_automation_status": e.AssetAutomationStatusEnum.OPTED_OUT.value},
            {"asset_automation_type": e.AssetAutomationTypeEnum.FINAL_URL_EXPANSION_TEXT_ASSET_AUTOMATION.value,
             "asset_automation_status": e.AssetAutomationStatusEnum.OPTED_OUT.value}])

    def test_ai_max_vynatie_skupiny_nemeni_kampan(self):
        self.rows["campaign"] = [self.search_campaign(enabled=True)]
        self.rows["ad_group"] = [NS(campaign=NS(id=1, name="Search"), ad_group=NS(
            id=7, resource_name="customers/123/adGroups/7", name="Skupina",
            ai_max_ad_group_setting=NS(disable_search_term_matching=False)))]
        ops.main(["ai-max", "--client", "novostav", "--campaign-id", "1", "--group-off", "7"])
        sent = self.sent()
        self.assertEqual([(d["resource"], d["fields"]) for d in sent],
                         [("ad_group", {"ai_max_ad_group_setting.disable_search_term_matching": True})])

    def test_ai_max_len_search_a_uz_nastavene(self):
        self.rows["campaign"] = [self.campaign("1", "GDN", "DISPLAY")]
        self.rows["campaign"][0].campaign.bidding_strategy_type = REAL.enums.BiddingStrategyTypeEnum.MANUAL_CPC
        self.rows["campaign"][0].campaign.ai_max_setting = NS(enable_ai_max=False)
        self.rows["campaign"][0].campaign.asset_automation_settings = []
        self.assertEqual(ops.main(["ai-max", "--client", "novostav", "--campaign-id", "1", "--on"]), 1)
        self.rows["campaign"] = [self.search_campaign(enabled=True, settings=[(ops.TEXTS, "OPTED_OUT")])]
        self.assertEqual(ops.main(["ai-max", "--client", "novostav", "--campaign-id", "1", "--texts", "off"]), 0)
        self.assertEqual(self.ads.requests, [])                                  # nič na zápis

    def test_page_feed_novy_zoznam_stranky_a_kampan(self):
        self.rows["campaign"] = [self.campaign()]
        ops.main(["page-feed", "--client", "novostav", "--name", "Kategórie", "--campaign-id", "1",
                  "--page", "https://e.sk/kosacky|kosacky", "--page", "https://e.sk/pily"])
        sent = self.sent()
        self.assertEqual([d["resource"] for d in sent],
                         ["asset_set", "asset", "asset_set_asset", "asset", "asset_set_asset", "campaign_asset_set"])
        self.assertEqual(sent[0]["fields"]["type_"], "PAGE_FEED")
        self.assertEqual(sent[1]["fields"]["page_feed_asset.labels"], ["kosacky"])
        self.assertNotIn("page_feed_asset.labels", sent[3]["fields"])

    def test_page_feed_stitok_na_beznej_skupine_len_s_rozsirenim_url(self):
        e = REAL.enums
        self.rows["asset_set"] = [NS(asset_set=NS(resource_name="customers/123/assetSets/5"))]
        self.rows["asset_set_asset"] = [NS(asset=NS(page_feed_asset=NS(page_url="https://e.sk/kosacky", labels=["kosacky"])))]
        group = NS(id=7, resource_name="customers/123/adGroups/7", name="Skupina", status=e.AdGroupStatusEnum.ENABLED,
                   type_=e.AdGroupTypeEnum.SEARCH_STANDARD, targeting_setting=NS(target_restrictions=[]))
        row = self.search_campaign(enabled=True, settings=[(ops.TEXTS, "OPTED_IN"), (ops.URL_EXPANSION, "OPTED_OUT")])
        row.ad_group = group
        self.rows["ad_group"] = [row]
        argv = ["page-feed", "--client", "novostav", "--name", "Kategórie", "--ad-group-id", "7", "--label", "kosacky"]
        self.assertEqual(ops.main(argv), 1)                                      # rozšírenie URL vypnuté
        self.assertEqual(self.ads.requests, [])
        row.campaign.asset_automation_settings[1].asset_automation_status = e.AssetAutomationStatusEnum.OPTED_IN
        self.assertEqual(ops.main(argv), 0)
        sent = self.sent()
        self.assertEqual(sent[0]["resource"], "ad_group_criterion")
        self.assertEqual(sent[0]["fields"]["webpage.conditions"][0]["argument"], "kosacky")
        self.assertEqual(ops.main(argv[:-1] + ["neznamy"]), 1)                   # štítok, ktorý zoznam nemá

    def test_dg_kanaly_posle_vsetkych_sest(self):
        e = REAL.enums
        selected = NS(**{f: True for f in ops.DG_CHANNELS.values()})
        self.rows["ad_group"] = [NS(campaign=NS(name="DG", advertising_channel_type=e.AdvertisingChannelTypeEnum.DEMAND_GEN),
                                    ad_group=NS(resource_name="customers/123/adGroups/7", name="Skupina",
                                                demand_gen_ad_group_settings=NS(channel_controls=NS(selected_channels=selected))))]
        ops.main(["dg-kanaly", "--client", "novostav", "--campaign-id", "1", "--off", "shorts"])
        fields = self.sent()[0]["fields"]
        self.assertEqual(len(fields), 6)
        self.assertIs(fields[ops.DG_BASE + "youtube_shorts"], False)
        self.assertIs(fields[ops.DG_BASE + "gmail"], True)


class Strom(unittest.TestCase):
    def test_parser_stromu_berie_hodnotu_s_pomlckou_cez_rovna_sa(self):
        args = ops.build_parser().parse_args(
            ["strom", "--client", "x", "--ad-group-id", "1", "--by", "id", "--exclude=-228_par/feo/9016"])
        self.assertEqual((args.exclude, args.replace, args.flip, args.bid), (["-228_par/feo/9016"], False, False, None))

    def test_chyby_googlu_su_kratke_a_rovnake_sa_spocitaju(self):
        class Enum:  # noqa: D401
            name = "REQUIRED"

        class Code:
            field_error = Enum()

            class _pb:
                @staticmethod
                def WhichOneof(_):
                    return "field_error"

        class Part:
            def __init__(self, name):
                self.field_name = name

        class Error:
            error_code, message = Code(), "The required field was not present."

            class location:
                field_path_elements = [Part("mutate_operations"), Part("create"), Part("cpc_bid_micros")]

        class Failure:
            errors = [Error(), Error()]

        class Exc(Exception):
            failure = Failure()

        self.assertEqual(ops.google_errors(Exc()),
                         ["field_error: REQUIRED. The required field was not present. [create.cpc_bid_micros] (2×)"])


class SkupinaARsa(unittest.TestCase):
    def test_slovo_a_zhoda(self):
        self.assertEqual(ops.parse_keyword("solárne panely"), ("solárne panely", "PHRASE"))
        self.assertEqual(ops.parse_keyword("[solárny panel]"), ("solárny panel", "EXACT"))
        self.assertEqual(ops.parse_keyword('"solárny panel"'), ("solárny panel", "PHRASE"))
        self.assertEqual(ops.parse_keyword("klimatizácia|Broad"), ("klimatizácia", "BROAD"))
        self.assertEqual(ops.parse_keyword("klimatizácia", "exact"), ("klimatizácia", "EXACT"))
        self.assertEqual(ops.parse_keyword("[panel]|phrase"), ("panel", "PHRASE"))      # výslovná zhoda má prednosť
        for bad in ("", "[]", "panel|presne", "panel!", " ".join(["slovo"] * 11), "x" * 81):
            with self.assertRaises(ops.Stop):
                ops.parse_keyword(bad)

    def test_vyber_reklamy_zo_suboru(self):
        class Ad:
            def __init__(self, name, channel="rsa"):
                self.name, self.channel = name, channel
        ads = [Ad("1. Reflektory"), Ad("PMax skupina", "pmax"), Ad("2. Brand (Svetloshop)")]
        self.assertEqual(ops.pick_ad(ads, "2").name, "2. Brand (Svetloshop)")              # poradie medzi RSA, nie v súbore
        self.assertEqual(ops.pick_ad(ads, "brand").name, "2. Brand (Svetloshop)")
        self.assertEqual(ops.pick_ad(ads[:2], None).name, "1. Reflektory")
        with self.assertRaisesRegex(ops.Stop, "práve jednu"):
            ops.pick_ad(ads, None)
        with self.assertRaisesRegex(ops.Stop, "práve jednu"):
            ops.pick_ad(ads, "pmax")

    def test_pin(self):
        self.assertEqual(ops.pin_name("nadpis", 1), "HEADLINE_1")
        self.assertEqual(ops.pin_name("popis", 2), "DESCRIPTION_2")
        self.assertIsNone(ops.pin_name("nadpis", None))
        with self.assertRaises(ops.Stop):
            ops.pin_name("popis", 3)

    def test_rozdiel_textov_a_zaniknuty_pin(self):
        diff = ops.text_diff([("a", "HEADLINE_1"), ("b", None), ("c", "HEADLINE_2")],
                             [("a", None), ("c", "HEADLINE_2"), ("d", None)])
        self.assertEqual(diff, {"removed": ["b"], "added": ["d"], "kept": ["a", "c"], "pins_lost": ["a"]})

    def test_parser_rsa_a_skupiny(self):
        a = ops.build_parser().parse_args(["rsa", "--client", "x", "--file", "t.md", "--ad-id", "5"])
        self.assertEqual((a.rsa_file, a.ad_id, a.ad_group_id, a.enabled), ("t.md", "5", None, False))
        a = ops.build_parser().parse_args(["skupina", "--client", "x", "--campaign-id", "1", "--name", "N",
                                           "--keyword", "[a b]"])
        self.assertEqual((a.campaign_id, a.enabled, a.match, a.rsa_file), (["1"], False, "phrase", None))


class ChybaPoZapise(unittest.TestCase):
    """Chyba po prijatom zápise sa nesmie hlásiť ako „nič nezapísané“: používateľ by zmenu zopakoval."""

    def run_main(self, written, exc):
        import contextlib
        import io

        class Run:
            pass

        def func(args):
            run = Run()
            run.written = written
            ops.RUNS.append(run)
            raise exc

        parser = mock.Mock()
        parser.parse_args.return_value = mock.Mock(func=func)
        out = io.StringIO()
        with mock.patch.object(ops, "build_parser", lambda: parser), contextlib.redirect_stdout(out):
            code = ops.main([])
        return code, out.getvalue()

    def test_citanie_po_zapise_zlyhalo(self):
        code, text = self.run_main(True, RuntimeError("spojenie spadlo"))
        self.assertEqual(code, 1)
        self.assertIn("ZÁPIS PREBEHOL", text)
        self.assertIn("NESPÚŠŤAJ znova --apply", text)
        self.assertNotIn("nič nezapísané", text)
        code, text = self.run_main(True, ops.Stop("strom nesedí"))
        self.assertIn("ZÁPIS PREBEHOL", text)
        self.assertNotIn("nič neodoslané", text)

    def test_chyba_pred_zapisom_ostava_ako_bola(self):
        code, text = self.run_main(False, ops.Stop("zlý vstup"))
        self.assertIn("ZASTAVENÉ, nič neodoslané: zlý vstup", text)
        with self.assertRaises(RuntimeError):
            self.run_main(False, RuntimeError("chyba v kóde"))


if __name__ == "__main__":
    unittest.main()

"""Regresné testy spoločného modulu zápisov (scripts/ads_write.py, 31. 10. 2026).

Poistky (odstránenie, kampaň PAUSED, skok rozpočtu a cieľa, zmena cieľa Smart Biddingu), maska aj s False / 0
(primary_for_goal = False cez field_mask() „prešlo“ a nič nezmenilo), overenie spätným
čítaním a log zápisov. Google Ads API nahrádza falošná služba, nič sa nikam neposiela:
    .venv/bin/python -m unittest discover -s tests -v
"""

import csv
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from google.ads.googleads.client import GoogleAdsClient  # noqa: E402
from google.oauth2.credentials import Credentials  # noqa: E402

import ads_write as aw  # noqa: E402

REAL = GoogleAdsClient(credentials=Credentials(token="x"), developer_token="x", use_proto_plus=True)
BUDGET = "customers/123/campaignBudgets/1"
CAMPAIGN = "customers/123/campaigns/1"
ACTION = "customers/123/conversionActions/7"
KEYWORD = "customers/123/adGroupCriteria/5~9"
KNOWN = {"by_client": {"novostav": "123", "iny-klient": "456"}, "ids": {"123", "456", "789"},
         "hub": {"789": {"novy", "novy-klient"}}}


def set_ns(obj, path, value):
    *parents, leaf = path.split(".")
    for part in parents:
        if not hasattr(obj, part):
            setattr(obj, part, NS())
        obj = getattr(obj, part)
    setattr(obj, leaf, value)


class FakeAds:
    """Falošná GoogleAdsService: search číta zo slovníka, mutate ho mení (okrem validate_only)."""

    def __init__(self, store: dict, drop_falsy: bool = False):
        self.store, self.drop_falsy, self.requests, self.counter = store, drop_falsy, [], 100

    def search(self, customer_id, query):
        res = re.search(r"FROM (\w+)", query).group(1)
        names = re.findall(r"'([^']+)'", query)
        if f"{res}.status" in query and any("status" not in vars(self.store[n][1]) for n in names if n in self.store):
            raise RuntimeError("status nie je pole tohto zdroja")
        return [NS(**{res: obj}) for n in names if n in self.store for r, obj in [self.store[n]] if r == res]

    def mutate(self, request):
        self.requests.append(request)
        response = REAL.get_type("MutateGoogleAdsResponse")
        for mop in request.mutate_operations:
            info = aw.describe(mop)
            rn = info["resource_name"]
            if not request.validate_only:
                if info["kind"] == "update":
                    for path, value in info["fields"].items():
                        if not (self.drop_falsy and not value):   # stará chyba: field_mask() bez False / 0
                            set_ns(self.store[rn][1], path, value)
                elif info["kind"] == "create":
                    self.counter += 1
                    rn = f"customers/123/{info['resource']}s/{self.counter}"
                    obj = NS(resource_name=rn)
                    for path, value in info["fields"].items():
                        set_ns(obj, path, value)
                    self.store[rn] = (info["resource"], obj)
                else:
                    self.store.pop(rn)
            r = REAL.get_type("MutateOperationResponse")
            if not request.validate_only:
                getattr(r, f"{info['resource']}_result").resource_name = rn
            response.mutate_operation_responses.append(r)
        return response


class FakeClient:
    def __init__(self, service):
        self.service, self.enums = service, REAL.enums

    def get_type(self, name):
        return REAL.get_type(name)

    def get_service(self, name):
        return self.service


def store() -> dict:
    return {
        BUDGET: ("campaign_budget", NS(resource_name=BUDGET, name="PMax prenájom", amount_micros=8_000_000)),
        CAMPAIGN: ("campaign", NS(resource_name=CAMPAIGN, name="pmax_lead", status="ENABLED", bidding_strategy="",
                                  bidding_strategy_type="MAXIMIZE_CONVERSION_VALUE",
                                  maximize_conversion_value=NS(target_roas=4.5))),
        ACTION: ("conversion_action", NS(resource_name=ACTION, name="Kliknutie na telefón", primary_for_goal=True,
                                         status="ENABLED")),
        KEYWORD: ("ad_group_criterion", NS(resource_name=KEYWORD, status="ENABLED")),
    }


class WriteRunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = store()
        quiet = mock.patch("builtins.print")   # plán zápisu na konzolu tu netreba
        quiet.start()
        self.addCleanup(quiet.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def run_(self, apply=True, drop_falsy=False, **allow):
        self.ads = FakeAds(self.data, drop_falsy)
        known = allow.pop("known_accounts", KNOWN)
        allow.setdefault("label", False)          # dátumový štítok má vlastné testy (LabelTest)
        return aw.WriteRun(allow.pop("client_key", "novostav"), allow.pop("customer_id", "123"), "test",
                           apply=apply, client=FakeClient(self.ads), log_dir=Path(self.tmp.name),
                           known_accounts=known, **allow)

    def log_rows(self):
        path = Path(self.tmp.name) / "novostav.csv"
        if not path.exists():
            return []
        with open(path, encoding="utf-8") as fh:
            return list(csv.DictReader(fh))

    def test_preview_sends_validate_only_and_changes_nothing(self):
        run = self.run_(apply=False)
        self.assertEqual(run.execute([run.update("campaign_budget", BUDGET, {"amount_micros": 9_600_000})]), [])
        self.assertTrue(self.ads.requests[0].validate_only)
        self.assertEqual(self.data[BUDGET][1].amount_micros, 8_000_000)
        self.assertEqual(self.log_rows(), [])

    def test_apply_budget_logs_before_after(self):
        run = self.run_()
        run.execute([run.update("campaign_budget", BUDGET, {"amount_micros": 9_600_000})])
        self.assertEqual(self.data[BUDGET][1].amount_micros, 9_600_000)
        row = self.log_rows()[0]
        self.assertEqual((row["operacia"], row["nazov"], row["overene"]), ("update", "PMax prenájom", "áno"))
        self.assertEqual(row["pred"], '{"amount_micros": 8000000}')

    def test_account_guard_stops_unknown_and_mismatched_account(self):
        # Účet mimo sledovaných aj registra: zastaví sa ešte pred čítaním a nič sa neodošle.
        run = self.run_(client_key="novy-klient", customer_id="999")
        with self.assertRaises(SystemExit) as cm:
            run.execute([run.update("campaign_budget", BUDGET, {"amount_micros": 9_000_000})])
        self.assertIn("nie je medzi sledovanými", str(cm.exception))
        self.assertEqual(self.ads.requests, [])
        self.assertEqual(self.log_rows(), [])
        # Sledovaný účet pod kľúčom iného klienta (zámena účtov dvoch klientov).
        self.assertIn("vedený ako „iny-klient“", aw.account_guard("novostav", "456", KNOWN)[0])
        self.assertIn("má v konfigurácii účet 123", aw.account_guard("novostav", "789", KNOWN)[0])
        # Správna dvojica, klient len v registri registra a výslovné povolenie prejdú.
        self.assertEqual(aw.account_guard("novostav", "123", KNOWN), [])
        self.assertEqual(aw.account_guard("novy-klient", "789", KNOWN), [])
        self.assertEqual(aw.account_guard("novy-klient", "999", KNOWN, allow_account=True), [])
        # Účet len z registra registra pod kľúčom iného klienta: ID v registri nestačí.
        self.assertIn("v registri registra vedený pod „novy, novy-klient“", aw.account_guard("cudzi-klient", "789", KNOWN)[0])
        self.assertEqual(aw.account_guard("cudzi-klient", "789", KNOWN, allow_account=True), [])
        # Nečitateľná konfigurácia nie je súhlas.
        self.assertIn("sa nedal prečítať", aw.account_guard("novostav", "123", None)[0])

    def test_known_accounts_from_config_and_hub(self):
        tmp = Path(self.tmp.name)
        cid = "1000423586"
        dashed = f"{cid[:3]}-{cid[3:6]}-{cid[6:]}"      # ID s pomlčkami, ako ho ukazuje rozhranie
        (tmp / "c.json").write_text('{"accounts": [{"client": "a", "customer_id": "%s"}, {"name": "x"}]}' % dashed,
                                    encoding="utf-8")
        (tmp / "hub.yaml").write_text(
            "# komentár\n"
            "k:\n  google_ads: [{id: 1000158755, mcc: 1000813027}]\n  meta: {ucet: 1234567890}\n"
            "  priecinky:\n    ads: ~/claude-google-ads/clients/k_sk\n\n"
            "b:   # dva účty, dva priečinky\n  google_ads:\n    - {id: 1000437308, mcc: 1000813027, trh: SK}\n"
            "    - {id: \"1000716640\", trh: CZ}\n"
            "  priecinky:\n    ads: [~/claude-google-ads/clients/b_sk,\n          ~/claude-google-ads/clients/b-cz]\n",
            encoding="utf-8")
        known = aw.load_known_accounts(tmp / "c.json", tmp / "hub.yaml")
        self.assertEqual(known["by_client"], {"a": "1000423586"})
        self.assertEqual(known["ids"], {"1000423586", "1000158755", "1000437308", "1000716640"})
        self.assertEqual(known["hub"], {"1000158755": {"k", "k_sk"}, "1000437308": {"b", "b_sk", "b-cz"},
                                        "1000716640": {"b", "b_sk", "b-cz"}})
        # Poznámka klienta, ktorá spomína účet alebo priečinok iného klienta, nič nepovolí.
        (tmp / "hub2.yaml").write_text(
            "a:\n  google_ads: [{id: 1000675440, mcc: 1000813027, pozn: \"predtým id: 1000811419\"}]\n"
            "  pozn: \"účet klienta b má id: 1000811419, priečinok ~/claude-google-ads/clients/b_sk\"\n"
            "  meta: {ucet: 1000633767, pozn: \"{id: 1000811419}\"}\n"
            "  priecinky:\n    ads: ~/claude-google-ads/clients/a_sk\n"
            "b:\n  google_ads:\n    - id: 1000811419\n      trh: SK\n  priecinky: {ads: ~/claude-google-ads/clients/b_sk}\n"
            "c:\n  google_ads: 1000190149\n",
            encoding="utf-8")
        hub2 = aw.load_known_accounts(tmp / "c.json", tmp / "hub2.yaml")
        self.assertEqual(hub2["hub"], {"1000675440": {"a", "a_sk"}, "1000811419": {"b", "b_sk"}, "1000190149": {"c"}})
        self.assertIn("v registri registra vedený pod", aw.account_guard("a_sk", "1000811419", hub2)[0])
        self.assertIn("v registri registra vedený pod", aw.account_guard("b_sk", "1000675440", hub2)[0])
        # Dvaja klienti v registri: účet klienta b pod kľúčom klienta k neprejde, pod vlastným priečinkom áno.
        self.assertIn("v registri registra vedený pod", aw.account_guard("k_sk", "1000437308", known)[0])
        self.assertEqual(aw.account_guard("b_sk", "1000437308", known), [])
        self.assertEqual(aw.account_guard("k", "1000158755", known), [])
        self.assertEqual(aw.load_known_accounts(tmp / "c.json", tmp / "chyba.yaml")["ids"], {"1000423586"})
        self.assertIsNone(aw.load_known_accounts(tmp / "chyba.json", tmp / "hub.yaml"))

    def test_budget_guard_is_20_percent(self):
        """Poistka rozpočtu je 20 % (10. 11. 2026, predtým 30 %): +25 % zastaví, presne +20 % prejde."""
        run = self.run_()
        with self.assertRaises(SystemExit) as cm:
            run.execute([run.update("campaign_budget", BUDGET, {"amount_micros": 10_000_000})])
        self.assertIn("(+25 %), viac než ±20 %", str(cm.exception))
        self.assertEqual(self.ads.requests, [])
        run.execute([run.update("campaign_budget", BUDGET, {"amount_micros": 9_600_000})])
        self.assertEqual(self.data[BUDGET][1].amount_micros, 9_600_000)

    def test_budget_jump_stops_before_sending(self):
        run = self.run_()
        with self.assertRaises(SystemExit) as cm:
            run.execute([run.update("campaign_budget", BUDGET, {"amount_micros": 14_000_000})])
        self.assertIn("rozpočet 8.00 → 14.00 (+75 %)", str(cm.exception))
        self.assertEqual(self.ads.requests, [])
        run = self.run_(allow_large=True)
        run.execute([run.update("campaign_budget", BUDGET, {"amount_micros": 14_000_000})])
        self.assertEqual(self.data[BUDGET][1].amount_micros, 14_000_000)

    def test_secondary_needs_bidding_flag_and_mask_keeps_false(self):
        run = self.run_()
        with self.assertRaises(SystemExit) as cm:
            run.execute([run.update("conversion_action", ACTION, {"primary_for_goal": False})])
        self.assertIn("na čo optimalizuje Smart Bidding", str(cm.exception))
        run = self.run_(allow_bidding_change=True)
        run.execute([run.update("conversion_action", ACTION, {"primary_for_goal": False})])
        sent = self.ads.requests[0].mutate_operations[0].conversion_action_operation
        self.assertEqual(list(sent.update_mask.paths), ["primary_for_goal"])
        self.assertIs(self.data[ACTION][1].primary_for_goal, False)

    def test_verify_catches_write_that_changed_nothing(self):
        run = self.run_(drop_falsy=True, allow_bidding_change=True)
        with self.assertRaises(SystemExit) as cm:
            run.execute([run.update("conversion_action", ACTION, {"primary_for_goal": False})])
        self.assertIn("OVERENIE NESEDÍ", str(cm.exception))
        self.assertEqual(self.log_rows()[0]["overene"], "nie")

    def test_failed_verify_read_still_logs_write_as_unverified(self):
        """Audit 5. 11. 2026, nález 1: mutate prešiel (8 → 9), overovacie čítanie spadlo. Zápis sa musí
        zalogovať ako neoverený s dôvodom a výsledok vypísať, nie stratiť (opakované --apply = duplikát)."""
        run = self.run_()
        ops = [run.update("campaign_budget", BUDGET, {"amount_micros": 9_000_000}),
               run.create("customer_negative_criterion", {"placement.url": "bebesong.com"})]
        original_search = self.ads.search
        calls = {"n": 0}

        def flaky_search(customer_id, query):   # 1. čítanie pred zápisom prejde, overenie po ňom nie
            calls["n"] += 1
            if calls["n"] > 1:
                raise RuntimeError("UNAVAILABLE: dočasne nedostupné")
            return original_search(customer_id, query)

        self.ads.search = flaky_search
        with self.assertRaises(SystemExit) as cm:
            run.execute(ops)
        self.assertEqual(self.data[BUDGET][1].amount_micros, 9_000_000)
        msg = str(cm.exception)
        self.assertIn("OVERENIE NEPREBEHLO", msg)
        self.assertIn("nespúšťaj znova --apply", msg)
        self.assertIn("customers/123/customer_negative_criterions/101", msg)   # nový zdroj nie je stratený
        rows = self.log_rows()
        self.assertEqual(len(rows), 2)
        self.assertEqual({r["overene"] for r in rows}, {"neoverené: RuntimeError: UNAVAILABLE: dočasne nedostupné"})
        self.assertEqual(rows[0]["pred"], '{"amount_micros": 8000000}')
        self.assertEqual(rows[1]["resource_name"], "customers/123/customer_negative_criterions/101")

    def test_remove_needs_flag_and_is_verified(self):
        run = self.run_()
        with self.assertRaises(SystemExit) as cm:
            run.execute([run.remove("ad_group_criterion", KEYWORD)])
        self.assertIn("predvolene pozastav", str(cm.exception))
        run = self.run_(allow_remove=True)
        run.execute([run.remove("ad_group_criterion", KEYWORD)])
        self.assertNotIn(KEYWORD, self.data)

    def test_replaced_listing_group_with_same_id_is_not_a_problem(self):
        """UNIT nahradený SUBDIVISION s tou istou hodnotou dostane to isté ID; overenie
        nesmie hlásiť „po odstránení stále existuje“."""
        run = self.run_(allow_remove=True)
        original = self.ads.mutate

        def reuse(request):   # Google: nový uzol s hodnotou odstráneného má jeho resource name
            response = original(request)
            if not request.validate_only:
                self.data[KEYWORD] = ("ad_group_criterion", NS(resource_name=KEYWORD, status="ENABLED"))
                response.mutate_operation_responses[1].ad_group_criterion_result.resource_name = KEYWORD
            return response

        self.ads.mutate = reuse
        results = run.execute([run.remove("ad_group_criterion", KEYWORD),
                               run.create("ad_group_criterion", {"listing_group.type_": "SUBDIVISION"})])
        self.assertEqual(results, [KEYWORD, KEYWORD])
        self.assertEqual({r["overene"] for r in self.log_rows()}, {"áno"})

    def test_create_campaign_must_be_paused(self):
        run = self.run_()
        with self.assertRaises(SystemExit) as cm:
            run.execute([run.create("campaign", {"name": "nova", "status": "ENABLED"})])
        self.assertIn("musí vzniknúť so stavom PAUSED", str(cm.exception))
        results = run.execute([run.create("customer_negative_criterion", {"placement.url": "bebesong.com"})])
        self.assertEqual(self.data[results[0]][1].placement.url, "bebesong.com")


class LabelTest(unittest.TestCase):
    """Dátumový štítok na zmenenej kampani (24. 12. 2026): kde a kedy sa naposledy menilo, vidno v rozhraní."""
    C1, C2 = "customers/123/campaigns/1", "customers/123/campaigns/2"

    def run_(self, rows: dict, label=True):
        self.ads = FakeAds({})
        run = aw.WriteRun("novostav", "123", "test", client=FakeClient(self.ads), known_accounts=KNOWN, label=label)
        self.queries = []

        def search(query):
            self.queries.append(" ".join(query.split()))
            source = re.search(r"FROM (\w+)", query).group(1)
            return rows.get(source, [])
        run._search = search
        return run

    def test_name_and_pattern(self):
        from datetime import date
        self.assertEqual(aw.label_name("zmena", date(2026, 12, 4)), "zmena 4.12.2026")
        ours = aw.label_pattern("zmena")
        self.assertTrue(ours.match("zmena 24.12.2026"))
        for foreign in ("zmena ceny 2026", "Zmena 24.12.2026", "zmena 24.12.2026 test", "BF 24.12.2026"):
            self.assertFalse(ours.match(foreign), foreign)

    def test_prefix_from_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "c.json"
            self.assertEqual(aw.load_label_prefix(cfg), "zmena")                    # bez konfigurácie predvolená
            cfg.write_text('{"accounts": []}', encoding="utf-8")
            self.assertEqual(aw.load_label_prefix(cfg), "zmena")
            cfg.write_text('{"change_label_prefix": "úprava"}', encoding="utf-8")
            self.assertEqual(aw.load_label_prefix(cfg), "úprava")
            cfg.write_text('{"change_label_prefix": ""}', encoding="utf-8")
            self.assertEqual(aw.load_label_prefix(cfg), "")                         # prázdna = vypnuté

    def test_touched_levels(self):
        infos = [
            {"resource": "campaign_budget", "kind": "update", "resource_name": "customers/123/campaignBudgets/7", "fields": {}},
            {"resource": "campaign_criterion", "kind": "create", "resource_name": "", "fields": {"campaign": self.C1}},
            {"resource": "ad_group_criterion", "kind": "update", "resource_name": "customers/123/adGroupCriteria/5~9", "fields": {}},
            {"resource": "ad_group_ad", "kind": "create", "resource_name": "", "fields": {"ad_group": "customers/123/adGroups/-2"}},
            {"resource": "asset_group_asset", "kind": "remove", "resource_name": "customers/123/assetGroupAssets/4~8~HEADLINE", "fields": {}},
            {"resource": "ad", "kind": "update", "resource_name": "customers/123/ads/77", "fields": {}},
            {"resource": "conversion_action", "kind": "update", "resource_name": "customers/123/conversionActions/7", "fields": {}},
            {"resource": "campaign", "kind": "create", "resource_name": "customers/123/campaigns/-1", "fields": {}},
        ]
        results = [""] * 7 + ["customers/123/campaigns/55"]
        got = aw.touched(infos, results)
        self.assertEqual(got["budget"], {"customers/123/campaignBudgets/7"})
        self.assertEqual(got["campaign"], {self.C1, "customers/123/campaigns/55"})   # dočasný názov −1 sa neberie
        self.assertEqual(got["ad_group"], {"customers/123/adGroups/5"})              # skupina s dočasným ID sa neberie
        self.assertEqual(got["asset_group"], {"customers/123/assetGroups/4"})
        self.assertEqual(got["ad"], {"customers/123/ads/77"})
        self.assertEqual(got["strategy"], set())

    def test_creates_label_attaches_and_detaches_only_our_old_label(self):
        from datetime import date
        rows = {
            "campaign": [NS(campaign=NS(resource_name=self.C1, name="K1", status="ENABLED")),
                         NS(campaign=NS(resource_name=self.C2, name="K2", status="PAUSED"))],
            "label": [],
            "campaign_label": [
                NS(campaign=NS(resource_name=self.C1), label=NS(name="zmena 1.12.2026"),
                   campaign_label=NS(resource_name="customers/123/campaignLabels/1~10")),
                NS(campaign=NS(resource_name=self.C1), label=NS(name="Black Friday"),
                   campaign_label=NS(resource_name="customers/123/campaignLabels/1~11")),
                NS(campaign=NS(resource_name=self.C2), label=NS(name="zmena 24.12.2026"),
                   campaign_label=NS(resource_name="customers/123/campaignLabels/2~12"))],
        }
        run = self.run_(rows)
        self.ads.store["customers/123/campaignLabels/1~10"] = ("campaign_label", NS())   # falošná služba ho odstráni
        infos = [{"resource": "campaign", "kind": "update", "resource_name": self.C1, "fields": {}},
                 {"resource": "campaign", "kind": "update", "resource_name": self.C2, "fields": {}}]
        with mock.patch("builtins.print"):
            done = run.label_campaigns(infos, [self.C1, self.C2], today=date(2026, 12, 24))
        self.assertEqual(done, ["K1", "K2"])
        ops = [aw.describe(m) for m in self.ads.requests[0].mutate_operations]
        self.assertFalse(self.ads.requests[0].validate_only)
        self.assertEqual([(o["resource"], o["kind"]) for o in ops],
                         [("label", "create"), ("campaign_label", "create"), ("campaign_label", "remove")])
        self.assertEqual(ops[0]["fields"]["name"], "zmena 24.12.2026")
        self.assertEqual(ops[1]["fields"]["campaign"], self.C1)                      # K2 dnešný štítok už má
        self.assertEqual(ops[2]["resource_name"], "customers/123/campaignLabels/1~10")   # cudzí štítok ostáva

    def test_off_or_no_campaign_writes_nothing(self):
        infos = [{"resource": "campaign", "kind": "update", "resource_name": self.C1, "fields": {}}]
        run = self.run_({}, label=False)
        self.assertEqual(run.label_campaigns(infos, [self.C1]), [])
        self.assertEqual(self.queries, [])
        run = self.run_({}, label="zmena")
        account_only = [{"resource": "conversion_action", "kind": "update",
                         "resource_name": "customers/123/conversionActions/7", "fields": {}}]
        self.assertEqual(run.label_campaigns(account_only, [""]), [])
        self.assertEqual(self.ads.requests, [])

    def test_label_failure_does_not_raise(self):
        run = self.run_({}, label="zmena")
        run._search = mock.Mock(side_effect=RuntimeError("výpadok"))
        with mock.patch("builtins.print") as out:
            self.assertEqual(run.label_campaigns([{"resource": "campaign", "kind": "update", "resource_name": self.C1,
                                                   "fields": {}}], [self.C1]), [])
        self.assertIn("Zápis prebehol", out.call_args[0][0])


class AudienceModeTest(unittest.TestCase):
    """Upozornenie na režim publík v náhľade (24. 12. 2026): Cielenie v Searchi zúži reklamu na ľudí zo segmentov."""
    GROUP = "customers/123/adGroups/9"

    def changes(self, ops):
        return aw.audience_changes([aw.describe(m) for m in ops])

    def run_(self):
        return aw.WriteRun("novostav", "123", "test", client=FakeClient(FakeAds({})), known_accounts=KNOWN)

    def test_new_audience_and_mode_are_read_from_operations(self):
        run = self.run_()
        restriction = REAL.get_type("TargetRestriction")
        restriction.targeting_dimension = REAL.enums.TargetingDimensionEnum.AUDIENCE
        restriction.bid_only = False
        ops = [run.create("ad_group_criterion", {"ad_group": self.GROUP, "user_list.user_list": "customers/123/userLists/1"}),
               run.create("ad_group_criterion", {"ad_group": self.GROUP, "keyword.text": "byty", "keyword.match_type": "EXACT"}),
               run.create("ad_group_criterion", {"ad_group": self.GROUP, "negative": True,
                                                 "user_list.user_list": "customers/123/userLists/2"}),
               run.update("ad_group", self.GROUP, {"targeting_setting.target_restrictions": [restriction]})]
        self.assertEqual(self.changes(ops), {self.GROUP: {"adding": 1, "observation": False}})

    def test_audience_dimension_number_matches_enum(self):
        self.assertEqual(REAL.enums.TargetingDimensionEnum.AUDIENCE.value, aw.AUDIENCE_DIMENSION[1])

    def test_observation_switch_is_read(self):
        run = self.run_()
        restriction = REAL.get_type("TargetRestriction")
        restriction.targeting_dimension = REAL.enums.TargetingDimensionEnum.AUDIENCE
        restriction.bid_only = True
        ops = [run.update("ad_group", self.GROUP, {"targeting_setting.target_restrictions": [restriction]})]
        self.assertEqual(self.changes(ops), {self.GROUP: {"adding": 0, "observation": True}})

    @staticmethod
    def group(**kw):
        return {"name": "Byty", "channel": "SEARCH", "observation": True, "audiences": 0, "adding": 0,
                "new_observation": None, **kw}

    def test_first_audience_in_targeting_group_warns(self):
        lines = aw.audience_warnings([self.group(observation=False, adding=2)])
        self.assertEqual(len(lines), 1)
        self.assertIn("len ľudia z 2 pridaných segmentov", lines[0])

    def test_switch_to_targeting_warns_with_segment_count(self):
        lines = aw.audience_warnings([self.group(audiences=3, new_observation=False)])
        self.assertIn("z Pozorovania na Cielenie", lines[0])
        self.assertIn("z 3 segmentov", lines[0])

    def test_switch_to_observation_warns_about_reach(self):
        lines = aw.audience_warnings([self.group(observation=False, audiences=2, new_observation=True)])
        self.assertIn("z Cielenia na Pozorovanie", lines[0])

    def test_observation_and_display_are_quiet(self):
        self.assertEqual(aw.audience_warnings([self.group(adding=3),
                                               self.group(channel="DISPLAY", observation=False, adding=1),
                                               self.group(new_observation=True)]), [])


class GuardTest(unittest.TestCase):
    CUR = {CAMPAIGN: {"name": "pmax", "bidding_strategy_type": "MAXIMIZE_CONVERSION_VALUE", "bidding_strategy": "",
                      "maximize_conversion_value.target_roas": 4.5}}

    def info(self, fields, res="campaign", rn=CAMPAIGN):
        return [{"resource": res, "kind": "update", "resource_name": rn, "fields": fields}]

    def test_target_step(self):
        self.assertEqual(aw.guard(self.info({"maximize_conversion_value.target_roas": 5.0}), self.CUR), [])
        self.assertIn("+33 %", aw.guard(self.info({"maximize_conversion_value.target_roas": 6.0}), self.CUR)[0])

    def test_removing_target_is_bidding_change(self):
        stop = aw.guard(self.info({"maximize_conversion_value.target_roas": 0.0}), self.CUR)
        self.assertIn("bez cieľa", stop[0])
        self.assertEqual(aw.guard(self.info({"maximize_conversion_value.target_roas": 0.0}), self.CUR,
                                  allow_bidding_change=True), [])

    def test_ad_group_target_guard(self):
        # Cieľ skupiny prebíjal cieľ kampane; zrušenie = skupina zdedí cieľ kampane.
        ag = "customers/123/adGroups/9"
        cur = {ag: {"name": "Vnútorné žiarovky", "target_roas": 5.2}}
        stop = aw.guard(self.info({"target_roas": 0.0}, res="ad_group", rn=ag), cur)
        self.assertIn("zdedí cieľ kampane", stop[0])
        self.assertEqual(aw.guard(self.info({"target_roas": 0.0}, res="ad_group", rn=ag), cur,
                                  allow_bidding_change=True), [])
        self.assertIn("+35 %", aw.guard(self.info({"target_roas": 7.0}, res="ad_group", rn=ag), cur)[0])
        self.assertEqual(aw.guard(self.info({"target_roas": 5.5}, res="ad_group", rn=ag), cur), [])

    def test_update_none_clears_field_via_mask(self):
        # Hodnotu 0 Google pri ad_group.target_roas odmietne (TOO_LOW); vymazanie = cesta v maske bez hodnoty.
        run = aw.WriteRun("x", "123", "test", client=FakeClient(FakeAds({})), log_dir=Path(tempfile.gettempdir()))
        op = run.update("ad_group", "customers/123/adGroups/9", {"target_roas": None}).ad_group_operation
        self.assertEqual(list(op.update_mask.paths), ["target_roas"])
        self.assertNotIn("target_roas", op.update)

    def test_strategy_switch_and_portfolio(self):
        stop = aw.guard(self.info({"maximize_conversions.target_cpa_micros": 20_000_000}), self.CUR)
        self.assertIn("MAXIMIZE_CONVERSION_VALUE → MAXIMIZE_CONVERSIONS", stop[0])
        cur = {CAMPAIGN: self.CUR[CAMPAIGN] | {"bidding_strategy": "customers/123/biddingStrategies/4"}}
        stop = aw.guard(self.info({"maximize_conversion_value.target_roas": 4.5}), cur)
        self.assertIn("portfóliovej stratégii", stop[0])

    def test_status_and_name_changes_pass(self):
        self.assertEqual(aw.guard(self.info({"status": "PAUSED", "name": "x"}), self.CUR), [])
        self.assertEqual(aw.guard(self.info({"name": "Telefón"}, "conversion_action", ACTION), {}), [])

    def test_empty_mask_stops(self):
        self.assertIn("žiadne pole", aw.guard(self.info({}), self.CUR)[0])

    def test_plan_shows_money_and_bool_without_percent(self):
        lines = aw.plan_lines([{"resource": "campaign_budget", "kind": "update", "resource_name": BUDGET,
                                "fields": {"amount_micros": 10_000_000}},
                               {"resource": "conversion_action", "kind": "update", "resource_name": ACTION,
                                "fields": {"primary_for_goal": False}}],
                              {BUDGET: {"name": "PMax", "amount_micros": 8_000_000},
                               ACTION: {"name": "Tel", "primary_for_goal": True}})
        self.assertEqual(lines[0], "  UPDATE campaign_budget PMax: amount_micros 8.00 → 10.00 (+25 %)")
        self.assertEqual(lines[1], "  UPDATE conversion_action Tel: primary_for_goal True → False")

    def test_plan_shows_list_of_plain_values_on_create(self):
        infos = [{"resource": "asset", "kind": "create", "resource_name": "", "fields": {
            "sitelink_asset.link_text": "Kontakt", "final_urls": ["https://e.sk/kontakt"],
            "nested": [{"a": 1}]}}]
        line = aw.plan_lines(infos, {})[0]
        self.assertIn('final_urls=["https://e.sk/kontakt"]', line)
        self.assertNotIn("nested", line)

    def test_repeated_message_field_is_plain(self):
        # Audience.dimensions (opakované proto-plus správy) padalo v náhľade na JSON.
        mop = REAL.get_type("MutateOperation")
        op = mop.audience_operation
        op.update.resource_name = "customers/123/audiences/9"
        dim = REAL.get_type("AudienceDimension")
        seg = REAL.get_type("AgeSegment")
        seg.min_age, seg.max_age = 18, 64
        dim.age.age_ranges.append(seg)
        dim.age.include_undetermined = True
        op.update.dimensions.append(dim)
        op.update_mask.paths.append("dimensions")
        info = aw.describe(mop)
        self.assertEqual(info["fields"]["dimensions"],
                         [{"age": {"age_ranges": [{"min_age": 18, "max_age": 64}], "include_undetermined": True}}])
        self.assertIn("dimensions", aw.plan_lines([info], {})[0])

    def test_same_ignores_order_of_message_list(self):
        # Google uložil vek pred segment; overenie hlásilo nezhodu, hoci obsah sedel.
        seg = {"audience_segments": {"segments": [{"user_list": {"user_list": "x"}}]}}
        age = {"age": {"age_ranges": [{"min_age": 18, "max_age": 64}], "include_undetermined": True}}
        self.assertTrue(aw.same([age, seg], [seg, age]))
        self.assertFalse(aw.same([age], [seg, age]))
        self.assertFalse(aw.same(["a", "b"], ["b", "a"]))     # obyčajné zoznamy ostávajú s poradím


if __name__ == "__main__":
    unittest.main()

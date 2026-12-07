"""Regresné testy kontrol zásad, prístupov a stavu účtu v dennej kontrole (scripts/daily_check_guard.py, 7. 12. 2026).

Modelové prípady: zoskupenie položiek s tou istou príčinou (zamietnutá reklama a asset na tej istej nefunkčnej
stránke), rozdiel snímok prístupov vrátane prvého behu, porovnanie domén cieľových URL a filtrovanie dôvodov stavu
kampaní. Bežia bez API:
    .venv/bin/python -m unittest discover -s tests -v
"""

import json
import sys
import tempfile
import unittest
from enum import IntEnum
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import daily_check as dc  # noqa: E402
import daily_check_guard as g  # noqa: E402


class OneOf:
    """Náhrada protobuf správy s oneof poľom: WhichOneof vráti nastavené pole."""

    def __init__(self, which=None, **fields):
        self._which = which
        self.__dict__.update(fields)

    def WhichOneof(self, _name):
        return self._which


def entry(topic, evidences=(), constraints=()):
    return NS(topic=topic, evidences=list(evidences), constraints=list(constraints))


def item(what, label, campaign, status="DISAPPROVED", topic="DESTINATION_NOT_WORKING", url="", evidences=()):
    return g.policy_item(what, label, campaign, status, [entry(topic, evidences)], url)


class PolicyCauseTest(unittest.TestCase):
    def test_page_key_ignores_scheme_www_query(self):
        self.assertEqual(g.page_key("https://www.shop.sk/pages/akcia/?utm=1"), "shop.sk/pages/akcia")
        self.assertEqual(g.page_key("http://shop.sk/pages/akcia"), "shop.sk/pages/akcia")
        self.assertEqual(g.page_key(""), "")

    def test_evidence_texts(self):
        e = entry("TRADEMARKS", [OneOf("text_list", text_list=NS(texts=["Brand X"]))],
                  [OneOf("country_constraint_list", country_constraint_list=NS(total_targeted_countries=2))])
        self.assertEqual(g.entry_evidence(e), ["text „Brand X“", "obmedzenie v 2 cielených krajinách"])
        dead = OneOf("destination_not_working", destination_not_working=OneOf(
            "http_error_code", expanded_url="https://shop.sk/x", http_error_code=404, dns_error_name=""))
        self.assertEqual(g.entry_evidence(entry("DESTINATION_NOT_WORKING", [dead])),
                         ["stránka https://shop.sk/x HTTP 404"])

    def test_empty_evidence_object(self):
        self.assertEqual(g.entry_evidence(entry("DESTINATION_NOT_WORKING", [OneOf(None)], [OneOf(None)])), [])

    def test_same_page_groups_ad_and_asset(self):
        ad = item("reklama", "brand", "s_brand", url="https://www.shop.sk/pages/akcia")
        asset = item("asset: akcia", "Výpredaj", "s_brand", url="https://shop.sk/pages/akcia/")
        other = item("asset: popisok", "Doprava zdarma", "účet", topic="COPYRIGHTED_CONTENT")
        groups = g.group_causes([ad, asset, other])
        self.assertEqual(len(groups), 2)
        self.assertEqual((groups[0]["topics"], groups[0]["page"], len(groups[0]["items"])),
                         ("DESTINATION_NOT_WORKING", "shop.sk/pages/akcia", 2))
        self.assertIn("stránka shop.sk/pages/akcia", g.cause_text(groups[0]))

    def test_text_topic_does_not_merge_by_page(self):
        # dve textové chyby s rovnakou stránkou sú jedna príčina len vtedy, keď majú rovnakú tému
        a = item("reklama", "a", "k", topic="TRADEMARKS", url="https://shop.sk/x")
        b = item("reklama", "b", "k", topic="PUNCTUATION", url="https://shop.sk/x")
        self.assertEqual(len(g.group_causes([a, b])), 2)
        self.assertEqual(g.cause_key(a)[1], "")

    def test_asset_with_ad_cause_is_folded(self):
        ad = item("reklama", "brand", "s_brand", url="https://shop.sk/pages/akcia")
        same = item("asset: akcia", "Výpredaj", "s_brand", url="https://www.shop.sk/pages/akcia")
        limited = item("asset: obrázok", "banner", "s_brand", status="APPROVED_LIMITED", topic="ALCOHOL")
        own = item("asset: popisok", "Doprava zdarma", "účet", topic="COPYRIGHTED_CONTENT")
        shared, rest = g.split_shared_causes([same, limited, own], [ad])
        self.assertEqual(list(shared), ["s_brand"])
        self.assertEqual([a["label"] for a in shared["s_brand"]], ["Výpredaj"])
        alerts = g.asset_alerts(rest)
        self.assertEqual([(a["severity"], a["kind"], a["scope"]) for a in alerts],
                         [("STREDNÉ", "ASSET_DISAPPROVED", "účet"), ("INFO", "ASSET_LIMITED", "s_brand")])
        self.assertIn("popisok „Doprava zdarma“", alerts[0]["message"])

    def test_same_asset_cause_on_two_campaigns_is_one_row(self):
        a = item("asset: odkaz na podstránku", "Kontakt", "k1", url="https://shop.sk/kontakt")
        b = item("asset: odkaz na podstránku", "Kontakt", "k2", url="https://shop.sk/kontakt")
        alerts = g.asset_alerts([a, b])
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["scope"], "účet")
        self.assertIn("Pripojené: k1, k2", alerts[0]["message"])


def snap(users=None, invitations=None, managers=None, billing=None):
    return {"users": users or {}, "invitations": invitations or {}, "managers": managers or {},
            "billing": billing or {}}


USER = {"email": "ja…@klient.sk", "role": "ADMIN", "since": "2020-01-01"}


class AccessDiffTest(unittest.TestCase):
    def test_mask_email(self):
        self.assertEqual(g.mask_email("Jan.Novak@Example.sk"), "Ja…@example.sk")
        self.assertEqual(g.mask_email(""), "neznámy")

    def test_no_change_no_alert(self):
        s = snap({"1": USER}, managers={"111": "ACTIVE"}, billing={"9": {"status": "APPROVED", "since": "2020-01-01"}})
        self.assertEqual(g.diff_access(s, s), [])
        self.assertIsNone(g.access_alert([], "6. 12."))

    def test_new_user_is_high(self):
        before = snap({"1": USER})
        after = snap({"1": USER, "2": {"email": "xx…@gmail.com", "role": "ADMIN", "since": "2026-12-07"}})
        alert = g.access_alert(g.diff_access(before, after), "6. 12.")
        self.assertEqual((alert["severity"], alert["kind"]), ("VYSOKÉ", "ACCESS_CHANGE"))
        self.assertIn("nový používateľ xx…@gmail.com (rola ADMIN)", alert["message"])

    def test_allowed_domain_and_manager_is_info(self):
        before = snap({"1": USER}, managers={"111": "ACTIVE", "222": "INACTIVE"})
        after = snap({"1": USER, "2": {"email": "ko…@agentura.sk", "role": "STANDARD", "since": "2026-12-07"}},
                     managers={"111": "ACTIVE", "222": "ACTIVE"})
        changes = g.diff_access(before, after)
        self.assertEqual(len(changes), 2)
        self.assertEqual(g.access_alert(changes, "6. 12.", ["agentura.sk"], ["222"])["severity"], "INFO")
        # stačí jedna nová položka mimo povolených
        self.assertEqual(g.access_alert(changes, "6. 12.", ["agentura.sk"], [])["severity"], "VYSOKÉ")

    def test_pending_invitation_role_change_and_billing(self):
        before = snap({"1": dict(USER, role="STANDARD")},
                      invitations={"5": {"email": "aa…@x.sk", "role": "ADMIN", "status": "EXPIRED"}},
                      billing={"9": {"status": "APPROVED", "since": "2020-01-01"}})
        after = snap({"1": USER},
                     invitations={"5": {"email": "aa…@x.sk", "role": "ADMIN", "status": "EXPIRED"},
                                  "6": {"email": "bb…@y.sk", "role": "ADMIN", "status": "PENDING"}},
                     billing={"9": {"status": "APPROVED", "since": "2020-01-01"},
                              "10": {"status": "PENDING", "since": "2026-12-07"}})
        texts = [c["text"] for c in g.diff_access(before, after)]
        self.assertEqual(texts, ["zmena roly ja…@klient.sk: STANDARD → ADMIN",
                                 "nová čakajúca pozvánka pre bb…@y.sk (rola ADMIN)",
                                 "nové nastavenie fakturácie (stav PENDING, od 2026-12-07)"])

    def test_removal_only_is_medium(self):
        changes = g.diff_access(snap({"1": USER}, managers={"111": "ACTIVE"}), snap(managers={"111": "INACTIVE"}))
        self.assertEqual([c["added"] for c in changes], [False, False])
        self.assertEqual(g.access_alert(changes, "6. 12.")["severity"], "STREDNÉ")


def url(host, what="reklama", campaign="k1"):
    return {"host": host, "what": what, "campaign": campaign}


class DomainTest(unittest.TestCase):
    def test_host_and_base_domain(self):
        self.assertEqual(g.host_of("https://www.Shop.sk:443/x?y=1"), "shop.sk")
        self.assertEqual(g.host_of("{lpurl}?utm=1"), "")
        self.assertEqual(g.host_of("https://track.nastroj.com/c?u={lpurl}"), "track.nastroj.com")
        self.assertEqual(g.host_of("shop.sk"), "shop.sk")
        self.assertEqual(g.base_domain("blog.shop.sk"), "shop.sk")
        self.assertEqual(g.base_domain("shop.example.co.uk"), "example.co.uk")

    def test_subdomain_and_www_are_fine(self):
        alert, today = g.domain_check([url("shop.sk"), url("blog.shop.sk")], ["www.shop.sk"], ["shop.sk"])
        self.assertIsNone(alert)
        self.assertEqual(today, ["shop.sk"])

    def test_new_foreign_domain_is_high(self):
        items = [url("shop.sk"), url("shop.sk"), url("lacne-zlavy.xyz", campaign="k2"),
                 url("track.zly.com", "šablóna sledovania kampane", "k2")]
        alert, today = g.domain_check(items, ["shop.sk"], ["shop.sk"])
        self.assertEqual((alert["severity"], alert["kind"]), ("VYSOKÉ", "URL_DOMAIN"))
        self.assertIn("lacne-zlavy.xyz (1× reklama; k2)", alert["message"])
        self.assertIn("zly.com (1× šablóna sledovania kampane; k2)", alert["message"])
        self.assertEqual(today, ["lacne-zlavy.xyz", "shop.sk", "zly.com"])

    def test_first_run_reports_medium_then_quiet_without_known(self):
        items = [url("shop.sk"), url("shop.sk"), url("druhyweb.sk")]
        first, today = g.domain_check(items, [], None)             # prvý beh: prevládajúca doména, odchýlka STREDNÉ
        self.assertEqual(first["severity"], "STREDNÉ")
        self.assertIn("prevládajúcej domény reklám (shop.sk)", first["message"])
        again, _ = g.domain_check(items, [], today)                 # doména je v snímke, domény klienta nepoznáme
        self.assertIsNone(again)

    def test_persisting_outside_known_is_medium(self):
        alert, _ = g.domain_check([url("shop.sk"), url("druhyweb.sk")], ["shop.sk"], ["shop.sk", "druhyweb.sk"])
        self.assertEqual(alert["severity"], "STREDNÉ")
        ok, _ = g.domain_check([url("shop.sk"), url("druhyweb.sk")], ["shop.sk", "druhyweb.sk"], ["shop.sk"])
        self.assertIsNone(ok)

    def test_no_urls(self):
        self.assertEqual(g.domain_check([], ["shop.sk"], None), (None, []))

    def test_client_domains_from_config_and_monitor(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "km.json"
            cfg.write_text(json.dumps({"clients": {"shop": {"site": "shop.sk"}}}), encoding="utf-8")
            self.assertEqual(dc.client_domains({"client": "shop", "domains": ["druhyweb.sk"]}, cfg),
                             ["druhyweb.sk", "shop.sk"])
            self.assertEqual(dc.client_domains({"client": "iny"}, cfg), [])
            self.assertEqual(dc.client_domains({"client": "shop"}, Path(tmp) / "chyba.json"), [])


class Reason(IntEnum):
    UNKNOWN = 1
    BUDGET_CONSTRAINED = 11
    NO_AD_GROUP_ADS = 19


def camp(name, reasons, status="LIMITED"):
    return {"name": name, "status": status, "reasons": reasons}


class StatusReasonTest(unittest.TestCase):
    def test_unknown_enum_value_keeps_raw_number(self):
        self.assertEqual(g.reason_names([11, 1, 44], Reason), ["BUDGET_CONSTRAINED", "UNKNOWN", "kód 44"])

    def test_budget_learning_volume_and_unknown_are_not_blockers(self):
        campaigns = [camp("a", ["BUDGET_CONSTRAINED"]), camp("b", ["BIDDING_STRATEGY_LEARNING"]),
                     camp("c", ["SEARCH_VOLUME_LIMITED"]), camp("d", ["UNKNOWN", "kód 44"]),
                     camp("e", ["BIDDING_STRATEGY_LIMITED"]), camp("f", ["HAS_ADS_DISAPPROVED"], "ELIGIBLE"),
                     camp("g", ["CAMPAIGN_ENDED"], "ENDED")]
        self.assertEqual(g.blocked_alerts(campaigns, []), [])

    def test_blocking_reasons(self):
        alerts = g.blocked_alerts([camp("nova", ["NO_AD_GROUP_ADS", "BUDGET_CONSTRAINED"], "NOT_ELIGIBLE"),
                                   camp("lokalna", ["MISSING_LOCATION_TARGETING"], "MISCONFIGURED")], [])
        self.assertEqual([(a["severity"], a["kind"], a["scope"]) for a in alerts],
                         [("VYSOKÉ", "CAMPAIGN_BLOCKED", "nova"), ("VYSOKÉ", "CAMPAIGN_BLOCKED", "lokalna")])
        self.assertIn("kampaň nemá žiadnu reklamu", alerts[0]["message"])
        self.assertNotIn("BUDGET", alerts[0]["message"])

    def test_dead_status_with_unnamed_reason(self):
        alerts = g.blocked_alerts([camp("x", ["kód 44"], "NOT_ELIGIBLE"),
                                   camp("y", ["HAS_ADS_DISAPPROVED"], "NOT_ELIGIBLE")], [])
        self.assertEqual([(a["severity"], a["scope"]) for a in alerts], [("STREDNÉ", "x")])
        self.assertIn("kód 44", alerts[0]["message"])

    def test_ad_groups_grouped_per_campaign(self):
        groups = [{"campaign": "k", "name": "s1", "reasons": ["NO_AD_GROUP_ADS"]},
                  {"campaign": "k", "name": "s2", "reasons": ["KEYWORDS_PAUSED"]},
                  {"campaign": "k", "name": "s3", "reasons": ["HAS_ADS_DISAPPROVED"]},      # hlási AD_DISAPPROVED
                  {"campaign": "skoncena", "name": "s4", "reasons": ["CAMPAIGN_ENDED", "NO_AD_GROUP_ADS"]},
                  {"campaign": "nova", "name": "s5", "reasons": ["NO_AD_GROUP_ADS"]}]       # kampaň už má nález
        alerts = g.blocked_alerts([camp("nova", ["NO_AD_GROUP_ADS"], "NOT_ELIGIBLE")], groups)
        self.assertEqual([(a["kind"], a["scope"]) for a in alerts],
                         [("CAMPAIGN_BLOCKED", "nova"), ("AD_GROUP_BLOCKED", "k")])
        self.assertIn("2 zapnutých skupín", alerts[1]["message"])
        self.assertIn("„s1“ (bez reklamy)", alerts[1]["message"])


BILL_OK = {"1": {"status": "APPROVED", "since": "2020-01-01"}}


class AccountStatusTest(unittest.TestCase):
    def test_enabled_with_billing_is_quiet(self):
        self.assertEqual(g.account_status_alerts("ENABLED", BILL_OK, 0.0), [])

    def test_suspended_is_critical(self):
        alerts = g.account_status_alerts("SUSPENDED", BILL_OK, 0.0)
        self.assertEqual([(a["severity"], a["kind"]) for a in alerts], [("KRITICKÉ", "ACCOUNT_STATUS")])
        self.assertIn("pozastavený", alerts[0]["message"])

    def test_billing_missing(self):
        none = {"1": {"status": "CANCELLED", "since": "2020-01-01"}}
        self.assertEqual(g.account_status_alerts("ENABLED", none, 0.0)[0]["severity"], "KRITICKÉ")
        self.assertEqual(g.account_status_alerts("ENABLED", {}, 0.0)[0]["kind"], "BILLING_SETUP")
        # účet míňa (fakturácia cez iný účet) alebo nemá zapnutú kampaň: len informácia
        self.assertEqual(g.account_status_alerts("ENABLED", none, 12.5)[0]["severity"], "INFO")
        self.assertEqual(g.account_status_alerts("ENABLED", none, 0.0, has_live_campaigns=False)[0]["severity"], "INFO")
        # prístupy sa nepodarilo načítať: fakturácia sa nehodnotí
        self.assertEqual(g.account_status_alerts("ENABLED", None, 0.0), [])


class SkipChecksTest(unittest.TestCase):
    def test_unavailable_follows_parent_kind(self):
        alerts = [dc.Alert("INFO", "ACCESS_UNAVAILABLE", "účet", "x"), dc.Alert("VYSOKÉ", "ACCESS_CHANGE", "účet", "x"),
                  dc.Alert("VYSOKÉ", "URL_DOMAIN", "účet", "x")]
        kept = dc.skip_checks(alerts, {"skip_checks": ["access_change"]})
        self.assertEqual([a.kind for a in kept], ["URL_DOMAIN"])


if __name__ == "__main__":
    unittest.main()

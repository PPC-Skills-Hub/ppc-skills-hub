"""Modelové prípady k nálezom auditu 24. 11. 2026.

Bez API a bez zápisov. Každý test zachytí chybu, ktorú audit našiel, alebo stráži zjednotenie pravidla.
"""
import datetime
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import ai_max_review  # noqa: E402
import bidding_events  # noqa: E402
import budget_advisor  # noqa: E402
import daily_check  # noqa: E402
import landing_page_priority  # noqa: E402
import launch_check  # noqa: E402
import market_expansion  # noqa: E402
import pmax_review  # noqa: E402
import product_bucketing  # noqa: E402
import quality_score  # noqa: E402
import title_words  # noqa: E402

NOT_BRAND = ["s_conv_sk_nonbrand-bazar-notebooky_evergreen", "PMax bez brandu", "Search non-brand"]


class BrandCampaign(unittest.TestCase):
    """Nález 1: kampaň s „nonbrand“ v názve nie je brandová v žiadnom skripte."""

    def test_ai_max_knows_negations(self):
        for name in NOT_BRAND:
            self.assertFalse(ai_max_review.is_brand_campaign(name, []), name)
        self.assertTrue(ai_max_review.is_brand_campaign("s_conv_sk_brand", []))
        self.assertTrue(ai_max_review.is_brand_campaign("Search | Svetloshop", ["svetloshop"]))

    def test_scripts_share_one_rule(self):
        for module in (launch_check, pmax_review, market_expansion):
            self.assertIs(module.is_brand_campaign, landing_page_priority.is_brand_campaign, module.__name__)

    def test_no_own_substring_test(self):
        # vlastný test na podreťazec „brand“ v názve kampane sa do týchto skriptov nesmie vrátiť
        for name in ("launch_check", "pmax_review", "market_expansion"):
            source = (ROOT / "scripts" / f"{name}.py").read_text(encoding="utf-8")
            self.assertNotIn('"brand" in name', source, name)
            self.assertNotIn('"brand" in fold(name)', source, name)
            self.assertNotIn('brand + ["brand"]', source, name)


class BudgetLimitedThreshold(unittest.TestCase):
    """Nález 2: „brzdená rozpočtom“ má jeden prah v dennej kontrole aj v budget_advisor.py."""

    def test_daily_check_matches_budget_advisor(self):
        config = json.loads((ROOT / "operations" / "daily-check-config.json").read_text(encoding="utf-8"))
        self.assertEqual(config["thresholds"]["budget_lost_is_pct"], round(budget_advisor.BUDGET_LOST_LIMITED * 100))


class AccountCurrency(unittest.TestCase):
    """Nález 3: sumy v mene účtu, nie napevno v eurách."""

    def test_quality_score_money(self):
        self.assertEqual(quality_score.fmt_money(12.5, "CZK"), "12,50 CZK")
        self.assertEqual(quality_score.fmt_money(12.5), "12,50")
        self.assertEqual(quality_score.fmt_money(None, "HUF"), "—")

    def test_no_hardcoded_euro_in_output(self):
        for name in ("quality_score", "product_bucketing"):
            source = (ROOT / "scripts" / f"{name}.py").read_text(encoding="utf-8")
            code = [line for line in source.split('"""')[2].splitlines() if not line.strip().startswith("#")]
            self.assertFalse([line for line in code if "€" in line and "print" in line or "€\"" in line], name)

    def test_bucketing_shrinkage_prints_currency(self):
        import contextlib
        import io
        cmp = {"active": True, "prior": {"beta": 120.0}, "silver_now": 1, "silver_other": 2, "label_changes": 1,
               "to_silver": ["produkt a"], "from_silver": []}
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            product_bucketing.print_shrinkage(cmp, {"produkt a": [1, 5000.0, 3.0, 20000.0]}, "HUF")
        self.assertIn("120 HUF", out.getvalue())
        self.assertIn("5000 HUF", out.getvalue())
        self.assertNotIn("€", out.getvalue())


class PostDampening(unittest.TestCase):
    """Nález 6: bez známeho ROAS akcie skript netvrdí, že akcia cieľ splnila."""

    WINDOWS = {"base": {"clicks_day": 100, "cpc": 1.0}, "post": {"clicks_day": 80, "cpc": 0.8}}

    def test_unknown_event_roas(self):
        text = bidding_events.post_dampening({**self.WINDOWS, "event": {"click": None}}, True, 4.0)
        self.assertNotIn("cieľ splnila", text)
        self.assertIn("nepoznáme", text)

    def test_known_event_roas_unchanged(self):
        met = bidding_events.post_dampening({**self.WINDOWS, "event": {"click": 5.0}}, True, 4.0)
        missed = bidding_events.post_dampening({**self.WINDOWS, "event": {"click": 3.0}}, True, 4.0)
        self.assertIn("cieľ splnila", met)
        self.assertIn("pod cieľom", missed)


class OfflineUploadTexts(unittest.TestCase):
    """Nález 7: texty OFFLINE_UPLOAD a vypnutie sprievodného nálezu."""

    ACTIONS = {"customers/1/conversionActions/9": {"name": "Nákup", "status": "ENABLED", "include": True}}

    @staticmethod
    def summary(**kw):
        return {"action_id": "9", "name": "Nákup", "client": "GOOGLE_ADS_API", "status": "SUCCESS",
                "last_upload": "2026-11-22 10:11:12", "jobs": [], "alerts": [], **kw}

    def test_all_failed_without_raw_status(self):
        s = self.summary(jobs=[{"date": "x", "ok": 0, "fail": 3, "pending": 0}])
        (alert,) = daily_check.upload_alerts([s], self.ACTIONS)
        self.assertEqual(alert.severity, "KRITICKÉ")
        self.assertNotIn("success", alert.message.lower())
        self.assertIn("všetky zlyhali", alert.message)

    def test_unknown_action_is_not_called_secondary(self):
        s = self.summary(action_id="77", status="NEEDS_ATTENTION")
        (alert,) = daily_check.upload_alerts([s], self.ACTIONS)
        self.assertEqual(alert.severity, "INFO")
        self.assertNotIn("je sekundárna", alert.message)
        self.assertIn("nenašla", alert.message)

    def test_skip_checks_covers_unavailable(self):
        alerts = [daily_check.Alert("INFO", "OFFLINE_UPLOAD_UNAVAILABLE", "účet", "x"),
                  daily_check.Alert("INFO", "BUDGET_LIMITED", "kampaň", "y")]
        left = daily_check.skip_checks(alerts, {"skip_checks": ["OFFLINE_UPLOAD"]})
        self.assertEqual([a.kind for a in left], ["BUDGET_LIMITED"])


class ArchiveGuard(unittest.TestCase):
    """Nález 8: každý jednorazový skript v archíve má poistku ARCHIVE_RUN."""

    def test_every_archive_script_has_guard(self):
        missing = [p.name for p in sorted((ROOT / "scripts" / "archive").glob("*.py"))
                   if 'environ.get("ARCHIVE_RUN")' not in p.read_text(encoding="utf-8")]
        self.assertEqual(missing, [])


class ChannelPriority(unittest.TestCase):
    """Nález 9: stav priority kanálov PMax z campaign_budget.budget_network_settings."""

    def test_not_set(self):
        text = pmax_review.channel_priority_text([], {}, 88.0, "EUR")
        self.assertIn("nenastavená", text)
        # Novostav 24. 11. 2026: pri nenastavenej priorite rada tvrdila, že je už nastavená (zhoda podreťazca)
        self.assertFalse(pmax_review.priority_is_set(text))
        self.assertFalse(pmax_review.priority_is_set("Priorita kanálov: nepodarilo sa prečítať z API, over v rozhraní."))

    def test_set_with_cap_in_currency(self):
        # Svetloshop SK, PMax Reflektory 24. 11. 2026: obsahová sieť nízka so stropom 5 % z 88 €
        text = pmax_review.channel_priority_text(
            [("TIER1", ["OWNED_AND_OPERATED"]), ("TIER2", ["SEARCH_PARTNER", "GOOGLE_DISPLAY"])],
            {"GOOGLE_DISPLAY": 5000}, 88.0, "EUR")
        self.assertIn("Kanály na Googli vysoká", text)
        self.assertIn("partneri vo vyhľadávaní nízka bez stropu", text)
        self.assertIn("obsahová sieť nízka, strop 5 % denného rozpočtu ≈ 4,40 EUR z 88,00", text)
        self.assertNotIn("⚠️", text)
        self.assertTrue(pmax_review.priority_is_set(text))

    def test_low_priority_on_google_channels_is_flagged(self):
        text = pmax_review.channel_priority_text([("TIER2", ["OWNED_AND_OPERATED"])], {"OWNED_AND_OPERATED": 20000},
                                                 10.0, "EUR", shared=True)
        self.assertIn("⚠️", text)
        self.assertIn("zdieľaný", text)


class TitlesCsvPath(unittest.TestCase):
    """Nález 10: CSV z --titles nejde do koreňa repozitára, keď účet má priečinok klienta."""

    def test_known_account_goes_to_client_folder(self):
        # Dočasný koreň: test nezávisí od účtov, ktoré má používateľ v daily-check-config.json.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "operations").mkdir()
            (root / "clients" / "vzor_sk").mkdir(parents=True)
            (root / "operations" / "daily-check-config.json").write_text(
                json.dumps({"accounts": [{"client": "vzor_sk", "customer_id": "1234567890"}]}), encoding="utf-8")
            with mock.patch.object(title_words, "ROOT", str(root)):
                path = Path(title_words.default_out("1234567890", "123456789", "spend", datetime.date(2026, 11, 24)))
            self.assertEqual(path, root / "clients" / "vzor_sk" / "reports" / "data" / "2026-11-24_vzor_sk_titulky-spend.csv")

    def test_unknown_account_stays_local(self):
        self.assertEqual(Path(title_words.default_out("0000000000", "1", "sales")), Path("titulky_1_sales.csv"))


if __name__ == "__main__":
    unittest.main()

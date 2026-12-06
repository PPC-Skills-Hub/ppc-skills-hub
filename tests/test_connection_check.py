"""Testy skúšky napojení (scripts/connection_check.py) a zdroja ID GA4 a Merchant Center.

Modelové prípady: rada podľa podpisu chyby, prednosť polí konfigurácie pred registrom, výsledný kód behu
a čítanie `ga4_property` a `merchant_id` z konfigurácie účtov. Bez siete a bez zápisov.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import connection_check as cc  # noqa: E402
import landing_page_priority as lp  # noqa: E402


class Remedy(unittest.TestCase):
    def test_known_signatures(self):
        self.assertIn("refresh token", cc.remedy("ads", "invalid_grant: Token has been expired or revoked."))
        self.assertIn("Google Analytics Data API", cc.remedy(
            "ga4", "GA4 123: HTTP 403: Google Analytics Data API has not been used in project 1 before or it is disabled"))
        self.assertIn("Čitateľ", cc.remedy("ga4", "GA4 123: HTTP 403: User does not have sufficient permissions"))
        # Chýbajúca rola na Cloud projekte nesmie spadnúť do všeobecnej rady o prístupe k vlastnosti GA4.
        self.assertIn("Service Usage Consumer", cc.remedy(
            "ga4", "GA4 123: HTTP 403: Caller does not have required permission to use project my-project-123. "
                   "Grant the caller the roles/serviceusage.serviceUsageConsumer role"))
        self.assertIn("--client-id-file", cc.remedy("ga4", "gcloud: command not found"))
        self.assertIn("používateľom", cc.remedy("merchant", "HTTP 403: The caller does not have permission"))
        self.assertIn("zaregistrovaný", cc.remedy("merchant", "HTTP 401: GCP project is not registered with the merchant"))
        # Sheet zmien: nezdieľaný Sheet a vypnuté API sú dve rôzne rady, hoci obe prídu ako HTTP 403.
        self.assertIn("editora", cc.remedy("sheets", "HTTP 403: The caller does not have permission"))
        self.assertIn("Google Sheets API", cc.remedy(
            "sheets", "HTTP 403: Google Sheets API has not been used in project 1 before or it is disabled"))
        self.assertIn("_sheety.json", cc.remedy("sheets", "HTTP 404: Requested entity was not found."))

    def test_unknown_error_returns_first_line(self):
        self.assertEqual(cc.remedy("ads", "niečo iné\ndruhý riadok"), "niečo iné")
        self.assertEqual(cc.remedy("ga4", ""), "neznáma chyba")


class Ids(unittest.TestCase):
    def test_config_fields_win_over_register(self):
        account = {"ga4_property": "111", "merchant_id": None}
        self.assertEqual(cc.account_ids(account, {"ga4": "999", "merchant": "555"}), {"ga4": "111", "merchant": "555"})
        self.assertEqual(cc.account_ids({}, {}), {"ga4": None, "merchant": None})

    def test_config_ids_reads_account_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(json.dumps({"accounts": [
                {"client": "a", "customer_id": "1234567890", "ga4_property": "123456789", "merchant_id": 987654321},
                {"client": "b", "customer_id": "1111111111"}]}), encoding="utf-8")
            self.assertEqual(lp.config_ids("1234567890", path), {"ga4": "123456789", "merchant": "987654321"})
            self.assertEqual(lp.config_ids("1111111111", path), {})
            self.assertEqual(lp.config_ids("0000000000", path), {})
            self.assertEqual(lp.config_ids("1234567890", Path(tmp) / "chyba.json"), {})


class Result(unittest.TestCase):
    def test_exit_code(self):
        ok = {"ads": (cc.OK, ""), "ga4": (cc.MISSING, ""), "merchant": (cc.OK, "")}
        bad = {"ads": (cc.OK, ""), "ga4": (cc.FAILED, "x")}
        self.assertEqual(cc.exit_code(True, [ok]), 0)          # nenastavené napojenie nie je chyba
        self.assertEqual(cc.exit_code(True, [ok, bad]), 1)
        self.assertEqual(cc.exit_code(False, []), 2)

    def test_missing_env_and_row(self):
        self.assertEqual(cc.missing_env({"GOOGLE_ADS_CLIENT_ID": "x"}),
                         ["GOOGLE_ADS_CLIENT_SECRET", "GOOGLE_ADS_REFRESH_TOKEN", "GOOGLE_ADS_CUSTOMER_ID"])
        row = cc.summary_row("klient", {"ads": (cc.OK, ""), "merchant": (cc.FAILED, "x")})
        self.assertEqual([c for c in row if c in "✓–✗"], ["✓", "–", "✗", "–"])
        row = cc.summary_row("klient", {"ads": (cc.OK, ""), "sheets": (cc.OK, "")})
        self.assertEqual([c for c in row if c in "✓–✗"], ["✓", "–", "–", "✓"])


class Sheets(unittest.TestCase):
    def test_sheet_ids_skip_comment_and_missing_file(self):
        import change_archive
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "_sheety.json"
            with mock.patch.object(change_archive, "SHEETS_CONFIG_PATH", path):
                self.assertEqual(cc.sheet_ids(), {})             # bez súboru nie je čo skúšať, nie chyba
                path.write_text(json.dumps({"_comment": "x", "a": "ID1", "b": ""}), encoding="utf-8")
                self.assertEqual(cc.sheet_ids(), {"a": "ID1"})

    def test_check_sheet_turns_error_into_advice(self):
        import change_archive
        from unittest import mock
        with mock.patch.object(change_archive, "sheets_session", return_value=None), \
                mock.patch.object(change_archive, "sheets_call",
                                  side_effect=change_archive.SheetsError("HTTP 403: The caller does not have permission")):
            state, note = cc.check_sheet("ID1")
        self.assertEqual(state, cc.FAILED)
        self.assertIn("editora", note)
        with mock.patch.object(change_archive, "sheets_session", return_value=None), \
                mock.patch.object(change_archive, "sheets_call", return_value={"properties": {"title": "Zmeny klienta"}}):
            self.assertEqual(cc.check_sheet("ID1"), (cc.OK, "Zmeny klienta (ID1)"))


class OnlyWithoutAds(unittest.TestCase):
    def run_main(self, argv):
        import contextlib
        import io
        import os
        from unittest import mock
        env = {k: v for k, v in os.environ.items() if k not in cc.ADS_ENV}
        out = io.StringIO()
        with mock.patch.dict(os.environ, env, clear=True), contextlib.redirect_stdout(out):
            code = cc.main(argv)
        return code, out.getvalue()

    def test_ga4_and_merchant_do_not_need_ads_env(self):
        # Kontrola 2. 12. 2026: zdokumentované --only ga4,merchant končilo na premenných Google Ads.
        code, text = self.run_main(["--only", "ga4,merchant", "--client", "__neexistuje__"])
        self.assertEqual(code, 1)                    # došlo až k výberu účtu, nie k chybe prostredia (2)
        self.assertIn("neskúša sa", text)

    def test_ads_still_requires_env(self):
        code, text = self.run_main(["--client", "__neexistuje__"])
        self.assertEqual(code, 2)
        self.assertIn("chýbajú premenné prostredia", text)


if __name__ == "__main__":
    unittest.main()

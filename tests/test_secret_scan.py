"""Regresné testy kontroly tajomstiev pred commitom (scripts/secret_scan.py, 31. 10. 2026).

Vzorové tokeny sa skladajú za behu, aby tento súbor sám neobsahoval nič, čo hook zastaví. Bežia bez API
a bez zápisov do repozitára:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import secret_scan as ss  # noqa: E402

REFRESH = "1//0" + "g" * 40
SECRET = "GOCSPX-" + "a1B2" * 7
KEY_HEADER = "-----BEGIN " + "PRIVATE KEY-----"


class ScanLineTest(unittest.TestCase):
    def test_known_shapes(self):
        self.assertEqual(ss.scan_line(f'"refresh_token": "{REFRESH}"', {}), ["refresh token Google"])
        self.assertEqual(ss.scan_line(f"client_secret = '{SECRET}'", {}), ["client secret Google"])
        self.assertEqual(ss.scan_line(f'"private_key": "{KEY_HEADER}\\nMIIE', {}), ["súkromný kľúč"])
        self.assertEqual(ss.scan_line("smtp://user:" + "tajneheslo" + "@smtp.gmail.com", {}), ["heslo v URL"])

    def test_docs_and_patterns_do_not_match(self):
        # Zmienky v CLAUDE.md a samotné regexy nesmú hlásiť
        for text in ["refresh token `1//`, client secret `GOCSPX-`, kľúč `AIza`",
                     r're.compile(r"\bGOCSPX-[0-9A-Za-z_\-]{20,}")',
                     "os.environ['GOOGLE_ADS_REFRESH_TOKEN']", "https://example.com/guides"]:
            self.assertEqual(ss.scan_line(text, {}), [], text)

    def test_exact_value_and_ignore_mark(self):
        values = {"x" * 12 + "QWE": "DATAFORSEO_PASSWORD"}
        self.assertEqual(ss.scan_line("heslo: " + "x" * 12 + "QWE", values), ["hodnota premennej DATAFORSEO_PASSWORD"])
        self.assertEqual(ss.scan_line(f"{REFRESH}  # {ss.IGNORE_MARK}", values), [])


class KnownValuesTest(unittest.TestCase):
    def test_reads_only_secret_names_and_long_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            rc = Path(tmp) / ".zshrc"
            rc.write_text('export GOOGLE_ADS_REFRESH_TOKEN="abcdefghijklmnop"\n'
                          "export GOOGLE_ADS_CUSTOMER_ID=1000782080\n"
                          "export FIRECRAWL_API_KEY='fc-short'\n"
                          "export DAILY_CHECK_SMTP_PASSWORD=abcd efgh ijkl mnop\n"   # bez úvodzoviek: len „abcd“
                          'export CLARITY_KLIMASERVIS_API_TOKEN="abcd efgh ijkl mnop"\n'
                          "  export DATAFORSEO_PASSWORD=Secret12345678 # komentár\n", encoding="utf-8")
            values = ss.known_secret_values(rc, environ={"PROJEKTY_API_TOKEN": "p" * 20, "HOME": "/Users/x" * 3})
        self.assertEqual(sorted(set(values.values())), ["CLARITY_KLIMASERVIS_API_TOKEN", "DATAFORSEO_PASSWORD",
                                                        "GOOGLE_ADS_REFRESH_TOKEN", "PROJEKTY_API_TOKEN"])
        self.assertEqual(values["Secret12345678"], "DATAFORSEO_PASSWORD")
        self.assertIn("abcdefghijklmnop", values)    # heslo s medzerami aj bez nich
        self.assertIn("abcd efgh ijkl mnop", values)


class ScanTest(unittest.TestCase):
    def test_forbidden_files_and_line_numbers(self):
        lines = [("scripts/x.py", 7, f"TOKEN = '{REFRESH}'"), ("README.md", 1, "nič")]
        names = ["scripts/x.py", ".env", "keys/novostav-service-account.json", "ok/token.json.md"]
        found = ss.scan(lines, names, {})
        self.assertIn("scripts/x.py:7: refresh token Google", found)
        self.assertIn(".env: súbor tohto typu do repozitára nepatrí", found)
        self.assertIn("keys/novostav-service-account.json: súbor tohto typu do repozitára nepatrí", found)
        self.assertEqual(len(found), 3)


if __name__ == "__main__":
    unittest.main()

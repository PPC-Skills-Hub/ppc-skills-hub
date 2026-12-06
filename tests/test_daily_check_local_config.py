"""Regresné testy k osobnému nastaveniu dennej kontroly (operations/daily-check-local.json, merge_local).

Podnet: zdieľanie repozitára s kolegom (17. 11. 2026). Adresát e-mailov bol v spoločnej konfigurácii, takže by kolegovi
s kópiou repozitára chodili upozornenia používateľovi. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import daily_check as dc  # noqa: E402
import daily_check_email as de  # noqa: E402

SHARED = {"accounts": [{"client": "a"}], "our_emails": ["tim@example.com"],
          "email": {"to": [], "min_severity": "KRITICKÉ", "repeat_after_days": 3}, "thresholds": {"x": 1}}


class MergeLocal(unittest.TestCase):
    def test_email_recipient_from_local(self):
        merged = dc.merge_local(SHARED, {"email": {"to": ["kolega@example.com"]}})
        cfg = de.email_config(merged)
        self.assertEqual(cfg["to"], ["kolega@example.com"])
        self.assertEqual(cfg["min_severity"], "KRITICKÉ")      # ostatné kľúče zo spoločného bloku
        self.assertEqual(SHARED["email"]["to"], [])            # spoločná konfigurácia sa nemení

    def test_our_emails_union_without_duplicates(self):
        merged = dc.merge_local(SHARED, {"our_emails": ["kolega@example.com", "tim@example.com"]})
        self.assertEqual(merged["our_emails"], ["tim@example.com", "kolega@example.com"])

    def test_other_keys_ignored(self):
        merged = dc.merge_local(SHARED, {"accounts": [], "thresholds": {"x": 99}, "automation_host": "moj-mac"})
        self.assertEqual(merged["accounts"], SHARED["accounts"])
        self.assertEqual(merged["thresholds"], {"x": 1})
        self.assertNotIn("automation_host", merged)

    def test_without_local_no_email(self):
        self.assertEqual(de.email_config(dc.merge_local(SHARED, {}))["to"], [])

    def test_shared_config_has_no_personal_recipient(self):
        shared = json.loads(dc.CONFIG_PATH.read_text(encoding="utf-8"))
        self.assertEqual(shared["email"]["to"], [])
        self.assertTrue(shared.get("automation_host"))

    def test_local_file_is_gitignored(self):
        ignore = (dc.ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("operations/daily-check-local.json", ignore.splitlines())


if __name__ == "__main__":
    unittest.main()

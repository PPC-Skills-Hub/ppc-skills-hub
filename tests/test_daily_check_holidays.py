"""Regresné testy k poznámke o sviatku v nálezoch dennej kontroly (scripts/daily_check.py).

Prípad, ktorý ju vyvolal: spätný beh na Vianociach ukázal SPEND_DROP na Štedrý deň a KRITICKÝ CONV_DROP po
sviatkoch pri účtoch, kde sa nič nepokazilo. Nález ostáva, dostane poznámku. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import daily_check as dc  # noqa: E402


def alert(kind: str, severity: str = "VYSOKÉ") -> dc.Alert:
    return dc.Alert(severity, kind, "účet", "Text nálezu.", "krátko")


class HolidayCalendarTest(unittest.TestCase):
    def test_fixed_days(self):
        self.assertEqual(dc.holiday_name(date(2026, 12, 24)), "Štedrý deň")
        self.assertEqual(dc.holiday_name(date(2027, 1, 1)), "Nový rok")
        self.assertIsNone(dc.holiday_name(date(2026, 12, 23)))

    def test_easter(self):
        self.assertEqual(dc.easter_sunday(2026), date(2026, 4, 5))
        self.assertEqual(dc.easter_sunday(2027), date(2027, 3, 28))
        self.assertEqual(dc.holiday_name(date(2027, 3, 26)), "Veľký piatok")
        self.assertEqual(dc.holiday_name(date(2027, 3, 29)), "Veľkonočný pondelok")

    def test_account_holidays(self):
        self.assertIsNone(dc.holiday_name(date(2026, 11, 17)))
        self.assertIsNotNone(dc.holiday_name(date(2026, 11, 17), ["11-17"]))
        self.assertIsNotNone(dc.holiday_name(date(2026, 11, 17), ["2026-11-17"]))
        self.assertIsNone(dc.holiday_name(date(2027, 11, 17), ["2026-11-17"]))


class HolidayNotesTest(unittest.TestCase):
    def test_spend_drop_on_holiday_gets_note_and_keeps_severity(self):
        a = dc.holiday_notes([alert("SPEND_DROP")], date(2026, 12, 24), {})[0]
        self.assertIn("Sviatok", a.message)
        self.assertIn("Štedrý deň", a.message)
        self.assertEqual(a.severity, "VYSOKÉ")
        self.assertTrue(a.short.endswith("(sviatok)"))

    def test_spend_drop_on_ordinary_day_unchanged(self):
        a = dc.holiday_notes([alert("SPEND_DROP")], date(2026, 12, 28), {})[0]
        self.assertEqual(a.message, "Text nálezu.")

    def test_conv_drop_looks_back_seven_days(self):
        a = dc.holiday_notes([alert("CONV_DROP", "KRITICKÉ")], date(2026, 12, 30), {})[0]   # okno 24.–30. 12.
        self.assertIn("24. 12., 25. 12., 26. 12.", a.message)
        self.assertEqual(a.severity, "STREDNÉ")          # KRITICKÉ so sviatkom v okne klesá, e-mail nejde
        self.assertIn("znížený", a.message)
        b = dc.holiday_notes([alert("CONV_DROP")], date(2027, 1, 8), {})[0]                 # okno 2.–8. 1.
        self.assertEqual(b.message, "Text nálezu.")

    def test_conv_drop_outside_holidays_stays_critical(self):
        a = dc.holiday_notes([alert("CONV_DROP", "KRITICKÉ")], date(2027, 1, 8), {})[0]
        self.assertEqual(a.severity, "KRITICKÉ")

    def test_zero_spend_on_holiday_stays_critical(self):
        a = dc.holiday_notes([alert("ZERO_SPEND", "KRITICKÉ")], date(2026, 12, 25), {})[0]
        self.assertEqual(a.severity, "KRITICKÉ")
        self.assertIn("Sviatok", a.message)

    def test_other_kinds_untouched(self):
        a = dc.holiday_notes([alert("BUDGET_LIMITED")], date(2026, 12, 25), {})[0]
        self.assertEqual(a.message, "Text nálezu.")

    def test_account_holiday_from_config(self):
        a = dc.holiday_notes([alert("ZERO_SPEND", "KRITICKÉ")], date(2026, 11, 17), {"holidays": ["11-17"]})[0]
        self.assertIn("Sviatok", a.message)


if __name__ == "__main__":
    unittest.main()

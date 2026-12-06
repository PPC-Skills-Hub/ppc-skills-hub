"""Regresné testy k zmene merania v dennej kontrole (31. 10. 2026).

Novostav 22. 10. 2026: kliky na e-mail a telefón prepnuté na sekundárne, denná kontrola potom 7 dní hlásila KRITICKÝ
CONV_DROP. MEASUREMENT_CHANGE porovná okná len cez akcie, ktoré sa dnes počítajú do Konverzií; CONV_SETTINGS hlási
zmenu nastavenia akcií z dennej snímky (v change_event zmeny konverzných akcií nie sú). Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import daily_check as dc  # noqa: E402

PHONE, EMAIL, FORM = "ca/phone", "ca/email", "ca/form"


def action(name: str, include: bool, primary: bool | None = None, status: str = "ENABLED",
           counting: str = "ONE_PER_CLICK", category: str = "CONTACT") -> dict:
    return {"name": name, "status": status, "primary": include if primary is None else primary,
            "include": include, "counting": counting, "category": category}


# Nastavenie Novostav po 22. 10.: kliky sekundárne, formulár primárny
ACTIONS = {PHONE: action("Kliknutie na telefónne číslo", False),
           EMAIL: action("Kliknutie na emailovú adresu", False),
           FORM: action("Odoslanie formulára z webu", True, category="SUBMIT_LEAD_FORM")}
# Stĺpec Konverzie 16.–22. 10. (17) a 23.–29. 10. (0)
PREV = {PHONE: {"name": "Kliknutie na telefónne číslo", "conv": 9.0},
        EMAIL: {"name": "Kliknutie na emailovú adresu", "conv": 7.0},
        FORM: {"name": "Odoslanie formulára z webu", "conv": 1.0}}


class MeasurementSplitTest(unittest.TestCase):
    def test_novostav_secondary_clicks_leave_comparison(self):
        split = dc.measurement_split(PREV, {}, ACTIONS)
        self.assertEqual((split["prev_kept"], split["now_kept"]), (1.0, 0.0))
        self.assertEqual([x[0] for x in split["left"]], ["Kliknutie na telefónne číslo",
                                                         "Kliknutie na emailovú adresu"])
        self.assertEqual(split["left"][0][3], "sekundárna")

    def test_action_counted_after_target_day_stays(self):
        # Historický beh za 28. 9.: kliky sa počítali ešte do 22. 10., ich pokles bol skutočný
        split = dc.measurement_split(PREV, {}, ACTIONS, counted_after={PHONE, EMAIL})
        self.assertEqual(split["left"], [])
        self.assertEqual(split["prev_kept"], 17.0)
        self.assertEqual(split["drops"][0][0], "Kliknutie na telefónne číslo")

    def test_unknown_action_is_counted(self):
        split = dc.measurement_split({"ca/x": {"name": "X", "conv": 5.0}}, {"ca/x": {"name": "X", "conv": 1.0}}, {})
        self.assertEqual((split["prev_kept"], split["now_kept"], split["left"]), (5.0, 1.0, []))

    def test_primary_without_biddable_goal_and_hidden(self):
        actions = {"ca/yt": action("YouTube subscriptions", False, primary=True),
                   "ca/ga4": action("GA4 purchase", False, status="HIDDEN")}
        prev = {"ca/yt": {"name": "YouTube subscriptions", "conv": 3.0}, "ca/ga4": {"name": "GA4 purchase", "conv": 2.0}}
        why = {x[0]: x[3] for x in dc.measurement_split(prev, {}, actions)["left"]}
        self.assertEqual(why["YouTube subscriptions"], "primárna, no jej cieľ nie je v biddingu účtu")
        self.assertEqual(why["GA4 purchase"], "skrytá")

    def test_drops_sorted_by_size(self):
        prev = {"a": {"name": "A", "conv": 4.0}, "b": {"name": "B", "conv": 20.0}, "c": {"name": "C", "conv": 2.0}}
        now = {"a": {"name": "A", "conv": 3.0}, "b": {"name": "B", "conv": 5.0}, "c": {"name": "C", "conv": 6.0}}
        self.assertEqual([d[0] for d in dc.measurement_split(prev, now, {})["drops"]], ["B", "A"])


class ConvSettingsTest(unittest.TestCase):
    BEFORE = {PHONE: action("Kliknutie na telefónne číslo", True),
              EMAIL: action("Kliknutie na emailovú adresu", True),
              FORM: action("Odoslanie formulára z webu", True, category="SUBMIT_LEAD_FORM")}

    def test_switch_to_secondary_is_lost_and_high(self):
        changes = dc.diff_conv_actions(self.BEFORE, ACTIONS)
        self.assertEqual(len(changes), 2)
        self.assertTrue(all(c["lost"] for c in changes))
        self.assertIn("prestala sa počítať do Konverzií, primárna → sekundárna", changes[1]["text"])
        alert = dc.conv_settings_alert(changes, ACTIONS, "21. 10.")
        self.assertEqual((alert.severity, alert.kind), ("VYSOKÉ", "CONV_SETTINGS"))
        self.assertIn("Od kontroly 21. 10.", alert.message)

    def test_nothing_left_is_critical(self):
        after = {k: v | {"include": False, "primary": False} for k, v in self.BEFORE.items()}
        alert = dc.conv_settings_alert(dc.diff_conv_actions(self.BEFORE, after), after, "21. 10.")
        self.assertEqual(alert.severity, "KRITICKÉ")
        self.assertIn("nepočíta žiadna akcia", alert.message)

    def test_counting_change_is_medium(self):
        after = dict(self.BEFORE) | {FORM: self.BEFORE[FORM] | {"counting": "MANY_PER_CLICK"}}
        changes = dc.diff_conv_actions(self.BEFORE, after)
        self.assertEqual(changes[0]["text"], "„Odoslanie formulára z webu“: počítanie jedna → každá")
        self.assertEqual(dc.conv_settings_alert(changes, after, "21. 10.").severity, "STREDNÉ")

    def test_new_hidden_ga4_action_is_quiet_new_enabled_is_reported(self):
        after = dict(self.BEFORE) | {"ca/ga4": action("GA4 (web) purchase", False, status="HIDDEN"),
                                     "ca/new": action("Nákup", True, category="PURCHASE")}
        changes = dc.diff_conv_actions(self.BEFORE, after)
        self.assertEqual(len(changes), 1)
        self.assertIn("nová akcia „Nákup“ (počíta sa do Konverzií, PURCHASE", changes[0]["text"])
        self.assertFalse(changes[0]["lost"])

    def test_removed_counted_action_and_rename(self):
        after = {PHONE: self.BEFORE[PHONE] | {"name": "Telefón"}, FORM: self.BEFORE[FORM]}
        changes = {c["action"]: c for c in dc.diff_conv_actions(self.BEFORE, after)}
        self.assertTrue(changes["Kliknutie na emailovú adresu"]["lost"])
        self.assertIn("premenovaná z „Kliknutie na telefónne číslo“", changes["Telefón"]["text"])

    def test_no_changes_no_alert(self):
        self.assertIsNone(dc.conv_settings_alert(dc.diff_conv_actions(ACTIONS, ACTIONS), ACTIONS, "21. 10."))

    def test_snapshot_keeps_recent_changes(self):
        state = {"changes": [{"date": "2026-09-01", "action": "A", "text": "x", "lost": True},
                             {"date": "2026-10-22", "action": "B", "text": "y", "lost": True}]}
        snap = dc.record_conv_snapshot(state, "2026-10-31", ACTIONS, [{"action": "C", "text": "z", "lost": False}])
        self.assertEqual([c["action"] for c in snap["changes"]], ["B", "C"])
        self.assertEqual(snap["changes"][-1]["date"], "2026-10-31")
        self.assertEqual(snap["date"], "2026-10-31")


class OurWritesTest(unittest.TestCase):
    BEFORE = ConvSettingsTest.BEFORE

    def write(self, resource, zdroj="conversion_action"):
        return {"cas": "2026-10-31 10:15", "skript": "novostav_kliky_sekundarne.py", "zdroj": zdroj,
                "resource_name": resource}

    def test_change_from_our_log_is_info(self):
        changes = dc.diff_conv_actions(self.BEFORE, ACTIONS)
        alert = dc.conv_settings_alert(changes, ACTIONS, "30. 10.", [self.write(PHONE), self.write(EMAIL)])
        self.assertEqual(alert.severity, "INFO")
        self.assertIn("Náš zápis cez API: novostav_kliky_sekundarne.py (2026-10-31 10:15)", alert.message)

    def test_partly_ours_keeps_severity_and_names_log(self):
        changes = dc.diff_conv_actions(self.BEFORE, ACTIONS)
        alert = dc.conv_settings_alert(changes, ACTIONS, "30. 10.", [self.write(PHONE)])
        self.assertEqual(alert.severity, "VYSOKÉ")
        self.assertIn("V logu našich zápisov je od poslednej kontroly", alert.message)

    def test_reads_log_since_day(self):
        import csv
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "novostav.csv"
            with open(path, "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=["cas", "skript", "zdroj", "resource_name"])
                w.writeheader()
                w.writerow({"cas": "2026-10-20 09:00", "skript": "a.py", "zdroj": "conversion_action", "resource_name": PHONE})
                w.writerow({"cas": "2026-10-31 09:00", "skript": "b.py", "zdroj": "campaign_budget", "resource_name": "x"})
                w.writerow({"cas": "2026-10-31 09:05", "skript": "c.py", "zdroj": "customer_conversion_goal",
                            "resource_name": "g"})
            rows = dc.our_conv_writes("novostav", "2026-10-30", Path(tmp))
        self.assertEqual([r["skript"] for r in rows], ["c.py"])
        self.assertEqual(dc.our_conv_writes("nikto", "2026-10-30", Path("/neexistuje")), [])


class SkipDerivedTest(unittest.TestCase):
    def test_skip_conv_drop_also_skips_measurement_change(self):
        alerts = [dc.Alert("STREDNÉ", "MEASUREMENT_CHANGE", "účet", "x"), dc.Alert("STREDNÉ", "CONV_SETTINGS", "účet", "y")]
        kept = dc.skip_checks(alerts, {"skip_checks": ["CONV_DROP"]})
        self.assertEqual([a.kind for a in kept], ["CONV_SETTINGS"])


if __name__ == "__main__":
    unittest.main()

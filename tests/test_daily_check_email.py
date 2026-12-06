"""Regresné testy k scripts/daily_check_email.py (výber nálezov do e-mailu a neopakovanie rovnakého nálezu).

Bežia bez API, bez odosielania a bez zápisov do repozitára:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import daily_check_email as m  # noqa: E402

TODAY = date(2026, 10, 20)


class A:
    def __init__(self, severity, kind="ZERO_SPEND", scope="účet", message="x"):
        self.severity, self.kind, self.scope, self.message = severity, kind, scope, message


SVETLOSHOP = {"client": "svetloshop", "name": "Svetloshop SK"}
KLIMASERVIS = {"client": "klimaservis", "name": "Klimaservis"}


def day(n):
    return (TODAY - timedelta(days=n)).isoformat()


class Select(unittest.TestCase):
    def test_only_critical_by_default(self):
        items = m.select_items([(SVETLOSHOP, [A("KRITICKÉ"), A("VYSOKÉ", "SPEND_DROP"), A("INFO", "EXTERNAL")])],
                               "KRITICKÉ", False, True, [])
        self.assertEqual([i["kind"] for i in items], ["ZERO_SPEND"])

    def test_high_threshold_includes_high(self):
        items = m.select_items([(SVETLOSHOP, [A("VYSOKÉ", "SPEND_DROP"), A("KRITICKÉ")])], "VYSOKÉ", False, True, [])
        self.assertEqual([i["severity"] for i in items], ["KRITICKÉ", "VYSOKÉ"])

    def test_failed_run_respects_switch(self):
        fails = ["- **Svetloshop SK** (1000403257): RefreshError — invalid_grant"]
        self.assertEqual(m.select_items([], "KRITICKÉ", True, True, fails)[0]["kind"], "RUN_FAILED")
        self.assertEqual(m.select_items([], "KRITICKÉ", True, False, fails), [])
        self.assertNotIn("**", m.select_items([], "KRITICKÉ", True, True, fails)[0]["message"])

    def test_key_ignores_message(self):
        a = m.select_items([(SVETLOSHOP, [A("KRITICKÉ", message="0,00 € (obvykle 40 €)")])], "KRITICKÉ", False, True, [])
        b = m.select_items([(SVETLOSHOP, [A("KRITICKÉ", message="0,00 € (obvykle 38 €)")])], "KRITICKÉ", False, True, [])
        self.assertEqual(a[0]["key"], b[0]["key"])


def items_for(*accounts):
    return m.select_items([(acc, [A("KRITICKÉ")]) for acc in accounts], "KRITICKÉ", False, True, [])


class Plan(unittest.TestCase):
    def test_new_finding_is_sent(self):
        to_send, state = m.plan(items_for(SVETLOSHOP), {}, TODAY, 3)
        self.assertEqual(len(to_send), 1)
        self.assertTrue(to_send[0]["new"])
        self.assertEqual(state["svetloshop|ZERO_SPEND|účet"]["last_sent"], TODAY.isoformat())

    def test_continuing_finding_waits_then_reminds(self):
        key = "svetloshop|ZERO_SPEND|účet"
        state = {key: {"first": day(2), "last_seen": day(1), "last_sent": day(2)}}
        to_send, new = m.plan(items_for(SVETLOSHOP), state, TODAY, 3)
        self.assertEqual(to_send, [])                      # poslaný pred 2 dňami, pripomenutie až po 3
        self.assertEqual(new[key]["first"], day(2))
        self.assertEqual(new[key]["last_seen"], TODAY.isoformat())
        state = {key: {"first": day(3), "last_seen": day(1), "last_sent": day(3)}}
        to_send, _ = m.plan(items_for(SVETLOSHOP), state, TODAY, 3)
        self.assertEqual(len(to_send), 1)
        self.assertFalse(to_send[0]["new"])
        self.assertEqual(to_send[0]["since"], day(3))

    def test_finding_back_after_long_gap_is_new(self):
        key = "svetloshop|ZERO_SPEND|účet"
        state = {key: {"first": day(10), "last_seen": day(5), "last_sent": day(10)}}
        to_send, new = m.plan(items_for(SVETLOSHOP), state, TODAY, 3)
        self.assertTrue(to_send[0]["new"])
        self.assertEqual(new[key]["first"], TODAY.isoformat())

    def test_short_gap_keeps_state(self):
        # Účet raz nebol skontrolovaný (čiastočný beh): stav ostane a nález sa nepošle znova ako nový.
        key = "klimaservis|ZERO_SPEND|účet"
        state = {key: {"first": day(2), "last_seen": day(1), "last_sent": day(2)}}
        to_send, new = m.plan([], state, TODAY, 3)
        self.assertEqual(to_send, [])
        self.assertIn(key, new)
        to_send, after = m.plan(items_for(KLIMASERVIS), new, TODAY + timedelta(days=1), 3)
        self.assertFalse(to_send[0]["new"])                # pripomenutie po 3 dňoch, nie nový nález
        self.assertEqual(after[key]["first"], day(2))

    def test_old_entries_are_dropped(self):
        state = {"x|y|z": {"first": day(9), "last_seen": day(3), "last_sent": day(9)}}
        _, new = m.plan([], state, TODAY, 3)
        self.assertEqual(new, {})


class Compose(unittest.TestCase):
    def test_subject_and_body(self):
        to_send, _ = m.plan(items_for(SVETLOSHOP, KLIMASERVIS), {}, TODAY, 3)
        subject, body = m.compose(to_send, TODAY - timedelta(days=1), "ČIASTOČNÝ", 10, 11,
                                  {"critical_old": 0, "high": 2, "other": 5},
                                  ["- **Kurzonline** (123): RefreshError — x"], Path("/tmp/r.md"))
        self.assertEqual(subject, "⛔ Google Ads: 2 kritické – Svetloshop SK, Klimaservis")
        self.assertIn("Neskontrolované účty", body)
        self.assertIn("Kurzonline (123)", body)
        self.assertIn("vysoké: 2", body)

    def test_failed_run_subject(self):
        items = m.select_items([], "KRITICKÉ", True, True, ["- **Svetloshop SK** (1): x"])
        to_send, _ = m.plan(items, {}, TODAY, 3)
        subject, _ = m.compose(to_send, date(2026, 10, 19), "NEÚSPEŠNÝ", 0, 11, {}, [], Path("/tmp/r.md"))
        self.assertEqual(subject, "⛔ Google Ads: denná kontrola 19. 10. zlyhala")

    def test_send_without_credentials_fails_cleanly(self):
        import os
        saved = {k: os.environ.pop(k, None) for k in ("DAILY_CHECK_SMTP_USER", "DAILY_CHECK_SMTP_PASSWORD")}
        try:
            ok, info = m.send({"to": ["a@b.sk"]}, "s", "b")
            self.assertFalse(ok)
            self.assertIn("DAILY_CHECK_SMTP", info)
        finally:
            for k, v in saved.items():
                if v is not None:
                    os.environ[k] = v


if __name__ == "__main__":
    unittest.main()

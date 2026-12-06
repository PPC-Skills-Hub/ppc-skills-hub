"""Regresné testy k nálezu OFFLINE_UPLOAD (stav uploadu offline konverzií) v scripts/daily_check.py.

notebookbazar a notebookbazarcz majú primárny
nákup cez upload klikov zo serverového merania; zlyhaný upload notebookbazarcz zo 17. 8. 2026 sme našli až ručne. Bežia bez API:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import daily_check as dc  # noqa: E402

ACTIONS = {
    "customers/1/conversionActions/11": {"name": "Purchase", "status": "ENABLED", "include": True},
    "customers/1/conversionActions/22": {"name": "Rc Purchase", "status": "ENABLED", "include": False},
    "customers/1/conversionActions/33": {"name": "Stará", "status": "REMOVED", "include": False},
}


def summary(action_id: str, status: str, jobs: list[tuple[int, int, int]], alerts=()) -> dict:
    return {"action_id": action_id, "name": f"akcia {action_id}", "client": "GOOGLE_ADS_API", "status": status,
            "last_upload": "2026-11-21 18:56:57.530342",
            "jobs": [{"date": "", "ok": o, "fail": f, "pending": p} for o, f, p in jobs], "alerts": list(alerts)}


class OfflineUploadTest(unittest.TestCase):
    def test_healthy_upload_is_quiet(self):
        s = [summary("11", "EXCELLENT", [(5, 0, 0), (6, 2, 0)]), summary("22", "GOOD", [(1, 0, 0)])]
        self.assertEqual(dc.upload_alerts(s, ACTIONS), [])

    def test_counted_action_needs_attention_is_high(self):
        s = [summary("11", "NEEDS_ATTENTION", [(3, 3, 0)], [("CONVERSION_PRECEDES_EVENT", 0.5)])]
        (a,) = dc.upload_alerts(s, ACTIONS)
        self.assertEqual((a.severity, a.kind), ("VYSOKÉ", "OFFLINE_UPLOAD"))
        self.assertIn("časové pásmo", a.message)
        self.assertIn("21. 11. 18:56", a.message)
        self.assertIn("prešlo 3 z 6 riadkov", a.message)

    def test_all_failed_counted_is_critical_even_if_google_says_good(self):
        s = [summary("11", "GOOD", [(0, 4, 0), (0, 2, 0)])]
        (a,) = dc.upload_alerts(s, ACTIONS)
        self.assertEqual(a.severity, "KRITICKÉ")

    def test_pending_rows_are_not_all_failed(self):
        s = [summary("11", "GOOD", [(0, 1, 3)])]
        self.assertEqual(dc.upload_alerts(s, ACTIONS), [])

    def test_secondary_action_is_info(self):
        # notebookbazar 23. 11. 2026: „Rc Purchase“ sekundárna, NEEDS_ATTENTION, EXPIRED_EVENT 50 %
        s = [summary("22", "NEEDS_ATTENTION", [(1, 1, 0)], [("EXPIRED_EVENT", 0.5)])]
        (a,) = dc.upload_alerts(s, ACTIONS)
        self.assertEqual(a.severity, "INFO")
        self.assertIn("sekundárna", a.message)
        self.assertIn("EXPIRED_EVENT 50 %", a.message)

    def test_no_recent_upload_and_removed_action(self):
        s = [summary("11", "NO_RECENT_UPLOAD", []), summary("33", "NO_RECENT_UPLOAD", [])]
        (a,) = dc.upload_alerts(s, ACTIONS)
        self.assertIn("žiadny nedávny upload", a.message)
        self.assertNotIn("uploadoch", a.message)

    def test_unknown_action_is_not_counted(self):
        s = [summary("99", "NEEDS_ATTENTION", [(1, 1, 0)])]
        (a,) = dc.upload_alerts(s, ACTIONS)
        self.assertEqual(a.severity, "INFO")


if __name__ == "__main__":
    unittest.main()

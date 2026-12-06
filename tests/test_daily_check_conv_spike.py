"""Regresné testy k CONV_SPIKE v dennej kontrole (4. 11. 2026). Bez API a bez zápisov."""

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import daily_check as dc  # noqa: E402

TARGET = date(2026, 8, 27)


def series(value: float) -> dict[str, float]:
    return {(TARGET - timedelta(days=i)).isoformat(): value for i in range(56)}


class ConvSpike(unittest.TestCase):
    def test_notebookbazar_server_meranie(self):
        # notebookbazar 26. 8. 2026: 26,5 konverzie oproti bežným 2–7 pri prechode na serverové meranie.
        clicks, conv = series(180), series(4)
        conv["2026-08-26"], clicks["2026-08-26"] = 26.5, 114
        alert = dc.conv_spike_alert(clicks, conv, TARGET)
        self.assertEqual(alert.kind, "CONV_SPIKE")
        self.assertEqual(alert.severity, "STREDNÉ")

    def test_older_run_is_not_repeated(self):
        clicks, conv = series(180), series(4)
        conv["2026-08-10"] = 26.5
        self.assertIsNone(dc.conv_spike_alert(clicks, conv, TARGET))

    def test_normal_days_are_quiet(self):
        self.assertIsNone(dc.conv_spike_alert(series(180), series(4), TARGET))


if __name__ == "__main__":
    unittest.main()

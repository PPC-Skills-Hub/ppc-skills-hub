"""Regresné testy k sekcii Zásah v scripts/monthly_report.py (12. 11. 2026, Google Ads API v26.2).

Zásah za účet je bez duplicít medzi kampaňami; súčet kampaní je vyšší. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import monthly_report as mr  # noqa: E402


class Reach(unittest.TestCase):
    def test_overlap_from_campaign_sum(self):
        # Pekarex 10/2026: účet 266 970, kampane spolu 297 825 → 10 % zo súčtu sú ľudia rátaní viackrát.
        campaigns = [{"users": 172563}, {"users": 64935}, {"users": 59174}, {"users": 1153}]
        self.assertAlmostEqual(mr.overlap(266970, campaigns), 0.1036, places=3)
        self.assertIsNone(mr.overlap(0, campaigns))
        self.assertIsNone(mr.overlap(1000, []))

    def test_frequency(self):
        self.assertAlmostEqual(mr.frequency({"users": 266970, "impressions": 1021480}), 3.83, places=2)
        self.assertIsNone(mr.frequency({"users": 0, "impressions": 500}))

    def test_complete_state_is_not_a_warning(self):
        # Prvá verzia označila každú hodnotu ako skrytú, lebo stav COMPLETE nepoznala.
        self.assertEqual(mr.reach_note(["COMPLETE"]), "")
        self.assertEqual(mr.reach_note([]), "")
        self.assertIn("súkromie", mr.reach_note(["PRIVACY_SUPPRESSION"]))
        self.assertIn("kvalita", mr.reach_note(["COMPLETE", "LOW_QUALITY"]))


if __name__ == "__main__":
    unittest.main()

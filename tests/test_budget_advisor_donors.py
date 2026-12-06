"""Regresný test: darcovia rozpočtu v časti 3 budget_advisor.py (bez API)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import budget_advisor  # noqa: E402


class SavingsDonorsTest(unittest.TestCase):
    def test_brand_preverit_bez_plnenia_ciela_nie_je_darca(self):
        # Svetloshop HU 4. 12. 2026: brand na cieľový podiel zobrazení má PREVERIŤ bez ratio_main, časť 3 spadla.
        rows = [
            {"name": "brand", "verdict": "PREVERIŤ", "ratio_main": None},
            {"name": "tesnenia", "verdict": "ROZPOČET NEPRIDÁVAŤ", "ratio_main": 0.70},
            {"name": "portfolio", "verdict": "PREVERIŤ", "ratio_main": 0.8, "portfolio_conflict": True},
            {"name": "ok", "verdict": "NIČ", "ratio_main": 1.1},
        ]
        self.assertEqual([c["name"] for c in budget_advisor.savings_donors(rows)], ["tesnenia"])


if __name__ == "__main__":
    unittest.main()

"""Čísla účtov (scripts/account_kpi.py): okná, pomery zo súčtov a zmena oproti predchádzajúcemu obdobiu."""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import account_kpi as ak  # noqa: E402

END = date(2026, 12, 9)


def row(day, cost, conv=0.0, value=0.0):
    return {"date": date.fromisoformat(day), "cost": cost, "conv": conv, "value": value, "clicks": 0.0, "impr": 0.0}


class Okna(unittest.TestCase):
    def test_pomery_zo_suctov_nie_priemer_dni(self):
        days = [row("2026-12-09", 100, 1, 1000), row("2026-12-08", 300, 1, 200), row("2026-12-02", 200, 4, 800)]
        s = ak.summarize(days, END, 7)
        self.assertEqual(s["now"]["cost"], 400)
        self.assertEqual(s["now"]["roas"], 3.0)            # 1200 / 400; priemer denných ROAS by bol 5,33
        self.assertEqual(s["now"]["cpa"], 200)
        self.assertEqual(s["before"]["cost"], 200)          # 26. 11. – 2. 12.
        self.assertEqual(s["change"]["cost"], 100.0)
        self.assertEqual(s["change"]["conv"], -50.0)

    def test_utrata_bez_konverzie_a_chybajuci_zaklad(self):
        s = ak.summarize([row("2026-12-09", 50)], END, 7)
        self.assertIsNone(s["now"]["cpa"])
        self.assertIsNone(s["now"]["roas"])
        self.assertIsNone(s["change"]["cost"])              # pred tým nula
        self.assertEqual(ak.pct(None), "–")
        self.assertEqual(ak.pct(12.4), "+12 %")
        self.assertEqual(ak.num(1234.5, 1), "1 234,5")


if __name__ == "__main__":
    unittest.main()

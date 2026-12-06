"""Regresné testy ACCOUNT_BUDGET v dennej kontrole (rozpočet účtu, 31. 10. 2026).

Limit rozpočtu účtu vystačí na málo dní, je minutý, alebo rozpočet končí bez nadväzujúceho. K 31. 10. 2026 majú
všetky sledované účty limit bez obmedzenia a bez konca (prvý prípad nižšie). Bežia bez API:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import daily_check as dc  # noqa: E402

NOW = "2026-10-31 09:00"


def budget(start="2026-10-01 00:00", end=None, limit=None, served=0.0, name="Október"):
    return {"name": name, "start": start, "end": end, "limit": limit, "served": served}


class AccountBudgetTest(unittest.TestCase):
    def test_infinite_forever_is_quiet(self):
        # stav všetkých 11 sledovaných účtov
        self.assertIsNone(dc.account_budget_alert([budget(start="2022-04-08 00:00")], NOW, 0.0, "EUR"))

    def test_no_budgets_card_payment(self):
        self.assertIsNone(dc.account_budget_alert([], NOW, 100.0, "EUR"))

    def test_limit_days_left(self):
        warn = dc.account_budget_alert([budget(limit=3000, served=2500)], NOW, 100.0, "EUR")   # 5 dní
        self.assertEqual((warn.severity, warn.kind), ("VYSOKÉ", "ACCOUNT_BUDGET"))
        self.assertIn("ostáva 500 EUR, pri útrate ~100 EUR/deň na 5.0 dňa", warn.message)
        crit = dc.account_budget_alert([budget(limit=3000, served=2800)], NOW, 100.0, "EUR")   # 2 dni
        self.assertEqual(crit.severity, "KRITICKÉ")
        self.assertIsNone(dc.account_budget_alert([budget(limit=3000, served=1000)], NOW, 100.0, "EUR"))  # 20 dní

    def test_limit_spent(self):
        alert = dc.account_budget_alert([budget(limit=3000, served=3000)], NOW, 0.0, "EUR")
        self.assertEqual(alert.severity, "KRITICKÉ")
        self.assertIn("je minutý", alert.message)

    def test_end_soon_without_next(self):
        ending = budget(end="2026-11-03 23:59")
        alert = dc.account_budget_alert([ending], NOW, 50.0, "EUR")
        self.assertEqual(alert.severity, "VYSOKÉ")
        self.assertIn("končí 2026-11-03 a nový za ním nie je", alert.message)
        follow = budget(start="2026-11-03 23:59", name="November")
        self.assertIsNone(dc.account_budget_alert([ending, follow], NOW, 50.0, "EUR"))

    def test_no_active_budget(self):
        alert = dc.account_budget_alert([budget(start="2026-09-01 00:00", end="2026-09-30 23:59")], NOW, 0.0, "EUR")
        self.assertEqual(alert.severity, "KRITICKÉ")
        self.assertIn("nemá platný rozpočet účtu", alert.message)

    def test_past_budget_ignored_when_current_exists(self):
        # Novostav: starý rozpočet 11.–17. 9. 2025 a súčasný bez konca
        old = budget(start="2025-09-11 00:00", end="2025-09-17 00:00")
        self.assertIsNone(dc.account_budget_alert([old, budget(start="2025-09-17 00:00")], NOW, 10.0, "EUR"))


if __name__ == "__main__":
    unittest.main()

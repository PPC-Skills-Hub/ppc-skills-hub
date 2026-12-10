"""Zoznam účtov pod manažérskymi účtami (scripts/account_list.py): zlúčenie účtov z viacerých MCC a hľadanie."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import account_list as al  # noqa: E402

GROUPS = [
    ("200", "Hlavný MCC", [{"id": "200", "name": "Hlavný MCC", "currency": "EUR", "manager": True},
                           {"id": "11", "name": "Zdieľaný účet", "currency": "EUR", "manager": False},
                           {"id": "12", "name": "Alfa\tobchod", "currency": "CZK", "manager": False}]),
    ("100", "Môj MCC", [{"id": "11", "name": "Zdieľaný účet", "currency": "EUR", "manager": False},
                        {"id": "13", "name": "Beta-shop", "currency": "EUR", "manager": False}]),
]


class Zoznam(unittest.TestCase):
    def test_ucet_raz_s_prednostou_vlastneho_mcc(self):
        rows = al.merge(GROUPS, "100")
        self.assertEqual([(r["id"], r["mcc"]) for r in rows], [("13", "100"), ("11", "100"), ("12", "200")])
        self.assertNotIn("200", [r["id"] for r in rows])            # manažérsky účet sa nevypisuje
        self.assertEqual([(r["id"], r["mcc"]) for r in al.merge(GROUPS, "neznamy")][0], ("12", "200"))

    def test_hladanie_a_strojovy_vystup(self):
        rows = al.merge(GROUPS, "100")
        self.assertEqual([r["id"] for r in rows if al.matches(r, "beta shop".replace(" ", "-"))], ["13"])
        self.assertEqual([r["id"] for r in rows if al.matches(r, "1-2")], ["12"])
        self.assertEqual(len([r for r in rows if al.matches(r, "")]), 3)
        line = al.tsv_line(next(r for r in rows if r["id"] == "12"))
        self.assertEqual(line.split("\t"), ["12", "Alfa obchod", "CZK", "200", "Hlavný MCC"])


if __name__ == "__main__":
    unittest.main()

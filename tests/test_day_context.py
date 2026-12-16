"""Koniec session (scripts/day_context.py): dnešné záznamy logu, úlohy bez termínu, zápisy bez logu. Bez súborov a gitu."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import day_context as dc  # noqa: E402

DAY = date(2026, 12, 16)
LOG = """# Denník
| Dátum | Rozhodnutie | Dôvod |
|---|---|---|
| 2026-12-16 | **Rozpočet 40 → 48 €** (schválené). Vyhodnotiť 30. 12. | brzdil |
| 2026-12-15 | Staré. Overiť 20. 12. | x |
## Poznámky
### 2026-12-16 — Weekly check
Report `2026-12-16_obchod_weekly-check.md`.
Skontrolovať feed 5. 1. Akcia trvá do 24. 12.
### 2026-12-10 — Staršie
Overiť 22. 12.
"""


def term(day, client="obchod", stav="otvorené"):
    return {"id": "t", "datum": day, "klient": client, "co": "x", "stav": stav}


class Log(unittest.TestCase):
    def test_len_dnesne_zaznamy(self):
        entries = dc.day_entries(LOG, DAY)
        self.assertEqual(len(entries), 2)
        self.assertIn("Skontrolovať feed", entries[1])
        self.assertNotIn("Staršie", entries[1])

    def test_ulohy_s_buducim_datumom(self):
        tasks = dc.future_tasks("\n".join(dc.day_entries(LOG, DAY)), DAY)
        self.assertEqual([d for d, _ in tasks], [date(2026, 12, 30), date(2027, 1, 5)])     # koniec akcie nie je úloha

    def test_dlha_veta_ukaze_okolie_datumu(self):
        text = "x " * 300 + "vyhodnotiť 30. 12. ROAS"
        self.assertIn("vyhodnotiť 30. 12.", dc.excerpt(text, date(2026, 12, 30)))
        self.assertLess(len(dc.excerpt(text, date(2026, 12, 30))), 210)

    def test_minuly_a_neplatny_datum(self):
        self.assertEqual(dc.future_tasks("Overené 1. 12., vyhodnotiť 31. 2. a 2026-12-01", DAY), [])


class Terminy(unittest.TestCase):
    def test_chybajuci_termin(self):
        tasks = [(date(2026, 12, 30), "a"), (date(2027, 1, 5), "b")]
        self.assertEqual(dc.missing_terms(tasks, [term("2026-12-29"), term("2027-01-05", "iny")], "obchod"), [tasks[1]])
        self.assertEqual(dc.missing_terms(tasks, [term("2026-12-30", "všetci", "hotové"), term("2027-01-04")], "obchod"), [])

    def test_veta_s_dvomi_datumami(self):
        tasks = [(date(2027, 1, 1), "veta"), (date(2026, 12, 29), "veta")]
        self.assertEqual(dc.missing_terms(tasks, [term("2026-12-29")], "obchod"), [])


class Medzery(unittest.TestCase):
    def gaps(self, log, writes=(), reports=(), terms=()):
        return dc.gaps("obchod", DAY, [{"ucel": u} for u in writes], list(reports), log, list(terms), [])

    def test_zapis_bez_logu(self):
        self.assertEqual(self.gaps("", ["Rozpočet", "Rozpočet", "Cieľ"])["zapisy_bez_logu"], ["Rozpočet", "Cieľ"])
        self.assertEqual(self.gaps(LOG, ["Rozpočet"])["zapisy_bez_logu"], [])

    def test_report_bez_odkazu(self):
        out = self.gaps(LOG, reports=["2026-12-16_obchod_weekly-check.md", "2026-12-16_obchod_feed-audit.md"])
        self.assertEqual(out["reporty_bez_odkazu"], ["2026-12-16_obchod_feed-audit.md"])

    def test_terminy_po_lehote(self):
        out = self.gaps(LOG, terms=[term("2026-12-15"), term("2026-12-15", stav="hotové"), term("2026-12-17"), term("2026-12-15", "iny")])
        self.assertEqual(len(out["terminy"]), 1)


if __name__ == "__main__":
    unittest.main()

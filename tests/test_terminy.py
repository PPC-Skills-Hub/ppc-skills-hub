"""Regresné testy k scripts/terminy.py (termíny rozbehnutých vecí a A/B testy bez začiatku či po konci okna).

Bežia bez API a bez zápisov do repozitára:
    .venv/bin/python -m unittest discover -s tests -v
"""

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import terminy as t  # noqa: E402

TODAY = date(2026, 10, 20)


def row(d, client="svetloshop", stav=t.OPEN, rid=None):
    return {"id": rid or f"{client}-{d}", "datum": d, "klient": client, "co": "x", "ako": "", "zdroj": "",
            "stav": stav, "vybavene": ""}


class Due(unittest.TestCase):
    def test_groups_and_closed_items(self):
        rows = [row("2026-10-16"), row("2026-10-20"), row("2026-10-23"), row("2026-11-30"),
                row("2026-10-10", stav="hotové"), row("bez-datumu")]
        g = t.due(rows, TODAY, 7)
        self.assertEqual([r["datum"] for r in g["po_termine"]], ["2026-10-16"])
        self.assertEqual([r["datum"] for r in g["dnes"]], ["2026-10-20"])
        self.assertEqual([r["datum"] for r in g["coskoro"]], ["2026-10-23"])     # 30. 11. je za horizontom

    def test_client_filter_keeps_all_clients_items(self):
        rows = [row("2026-10-21", "svetloshop"), row("2026-10-21", "notebookbazar"), row("2026-10-21", "všetci", rid="v")]
        g = t.due(rows, TODAY, 7, client="notebookbazar")
        self.assertEqual(sorted(r["klient"] for r in g["coskoro"]), ["notebookbazar", "všetci"])

    def test_render_empty_and_late_days(self):
        self.assertEqual(t.render({"po_termine": [], "dnes": [], "coskoro": []}, TODAY), "")
        text = t.render(t.due([row("2026-10-16")], TODAY, 3), TODAY)
        self.assertIn("o 4 d", text)


class AbTests(unittest.TestCase):
    """Audit 20. 10.: test s uloženým návrhom, ale bez `start`, nesmie zostať nevidený (Svetloshop SK, titulky brán)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "svetloshop").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def _design(self, name, **kw):
        (self.dir / "svetloshop" / f"{name}.json").write_text(json.dumps({"client": "svetloshop", "test": name, **kw}))

    def test_missing_start_becomes_overdue(self):
        self._design("titulky", created="2026-10-14", start=None, length=28)
        items = t.ab_test_terms(self.dir)
        self.assertEqual(items[0]["datum"], "2026-10-16")
        self.assertIn("nemá zapísaný začiatok", items[0]["co"])
        self.assertEqual(len(t.due(items, TODAY, 3)["po_termine"]), 1)

    def test_started_test_due_day_after_window(self):
        self._design("titulky", created="2026-10-14", start="2026-10-15", length=28)
        items = t.ab_test_terms(self.dir)
        self.assertEqual(items[0]["datum"], "2026-11-12")                        # okno 15. 10. – 11. 11.

    def test_evaluated_test_disappears_and_other_json_ignored(self):
        self._design("hotovy", created="2026-09-01", start="2026-09-02", length=28, evaluated="2026-10-01")
        (self.dir / "svetloshop" / "skupiny.json").write_text(json.dumps([1, 2]))
        self.assertEqual(t.ab_test_terms(self.dir), [])


class Store(unittest.TestCase):
    def test_write_sorted_and_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "terminy.csv"
            t.write_terms([row("2026-11-01", rid="b"), row("2026-10-21", rid="a")], p)
            back = t.read_terms(p)
            self.assertEqual([r["id"] for r in back], ["a", "b"])
            self.assertEqual(back[0]["stav"], t.OPEN)

    def test_slug(self):
        self.assertEqual(t.slug("Meranie QS po 14 dňoch: „solárne“"), "meranie-qs-po-14-dnoch-solarne")


if __name__ == "__main__":
    unittest.main()

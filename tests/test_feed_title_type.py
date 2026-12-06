"""Regresné testy ku kontrole „druh produktu v titulku“ v scripts/feed_audit.py, sekcia D (20. 10. 2026).

Titulky a productTypes sú skutočné z feedov Svetloshop SK (MC 100000002) a notebookbazar (MC 100000001). Bežia bez API:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import feed_audit as fa  # noqa: E402


class TypeInTitle(unittest.TestCase):
    def test_inflected_forms_match(self):
        r = fa.type_in_title("Typizovaná sekčná záhradná brána SVETLOSHOP SILENT | biela - RAL 9016",
                             ["Záhradné brány > Typizované sekčné záhradné brány"])
        self.assertEqual(r["status"], "ok")
        self.assertEqual(fa.type_in_title("Vnútorné PVC reflektory | betón",
                                          ["Reflektory > Vnútorné reflektory"])["status"], "ok")

    def test_short_word_stem(self):
        r = fa.type_in_title("illbruck FM343 nízkoexpanzná pena - celoročná", ["Stavebná chémia > PUR peny"])
        self.assertEqual(r["status"], "ok")

    def test_lumina_missing_sekcna(self):
        # Odložený nález Svetloshop SK: titulok modelu Lumina nemá „sekčná“, dopyt „sekčné záhradné brány lumex“ predáva.
        r = fa.type_in_title("Záhradná brána LUMEX Lumina | prelis M | orech",
                             ["Záhradné brány > Sekčné záhradné brány LUMEX Lumina"])
        self.assertEqual(r["status"], "partial")
        self.assertEqual(r["missing"], ["sekcne"])

    def test_notebookbazar_notebook_without_type_word(self):
        r = fa.type_in_title("HP EliteBook 840 (G8) i5, 8GB/256GB, Windows 11 - C | Záruka: 1 rok", ["Notebook"])
        self.assertEqual(r["status"], "missing")

    def test_list_type_is_alternatives(self):
        r = fa.type_in_title("SOUDAL Tmel na parkety, buk, 280ml", ["Stavebná chémia > Tmely, akryláty a silikóny"])
        self.assertEqual(r["status"], "ok")

    def test_qualifier_after_preposition_ignored(self):
        self.assertEqual(fa.type_phrases(["Pre záhradné brány > Náhradné diely pre sekčné záhradné brány"]),
                         [["nahradne", "diely"]])
        self.assertEqual(fa.type_phrases(["Príslušenstvo k penám, tmelom, lepidlám"]), [["prislusenstvo"]])

    def test_type_starting_with_preposition_keeps_words(self):
        self.assertEqual(fa.type_in_title("Plastové okno jednokrídlové", ["Pre okná"])["status"], "ok")

    def test_late_position(self):
        title = "Set LENOVO ThinkVision T22i-10 (2 ks) + Lenovo USB 3.0 Ultra Dock + EVO Dual Monitor"
        r = fa.type_in_title(title, ["Monitor"])
        self.assertEqual(r["status"], "late")
        self.assertGreater(r["pos"], fa.TITLE_VISIBLE)

    def test_no_type(self):
        self.assertEqual(fa.type_in_title("Lenovo ThinkPad T14 G2 (20W00122CK)", None)["status"], "no_type")


if __name__ == "__main__":
    unittest.main()

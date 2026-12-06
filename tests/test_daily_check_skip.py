"""Regresné testy k vypínaniu typov nálezov pri účte (`skip_checks`) v scripts/daily_check.py.

Prípad, ktorý ho vyvolal (18. 10. 2026): OSVETA je awareness účet bez konverzného cieľa, no denná kontrola
hlásila KRITICKÝ CONV_DROP (3 → 0), lebo do konverzií padali webové formuláre. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import daily_check as dc  # noqa: E402


def alerts():
    return [
        dc.Alert("KRITICKÉ", "CONV_DROP", "účet", "Konverzie 3.0 → 0.0"),
        dc.Alert("INFO", "CHANGE", "účet", "zmeny"),
        dc.Alert("VYSOKÉ", "ZERO_SPEND", "kampaň", "neminula nič"),
    ]


class SkipChecksTest(unittest.TestCase):
    def test_bez_nastavenia_ostane_vsetko(self):
        self.assertEqual(len(dc.skip_checks(alerts(), {"client": "svetloshop"})), 3)

    def test_osveta_vyradi_len_conv_drop(self):
        out = dc.skip_checks(alerts(), {"client": "osveta", "skip_checks": ["CONV_DROP"]})
        self.assertEqual([a.kind for a in out], ["CHANGE", "ZERO_SPEND"])

    def test_typ_bez_ohladu_na_velkost_pismen(self):
        out = dc.skip_checks(alerts(), {"skip_checks": ["conv_drop", "zero_spend"]})
        self.assertEqual([a.kind for a in out], ["CHANGE"])


if __name__ == "__main__":
    unittest.main()

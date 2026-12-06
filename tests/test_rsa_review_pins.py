"""Regresné testy pinov v scripts/rsa_review.py (skill google-ads-rsa-copywriting, sekcie 6.3 a 6.5, 7. 11. 2026).

Aspoň 3 nadpisy na pripnutej pozícii; 2 len na pozícii 1 ako výnimka pre relevantnosť s dôvodom v logu klienta,
ktorý skript nečíta: preto „na overenie“, nie porušenie. Bez API: .venv/bin/python -m unittest discover -s tests
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import rsa_review as rr  # noqa: E402


class PinStatus(unittest.TestCase):
    def test_no_pins_and_three_on_one_position_pass(self):
        self.assertIsNone(rr.pin_status({}))
        self.assertIsNone(rr.pin_status({1: 3}))
        self.assertIsNone(rr.pin_status({1: 4}))

    def test_two_on_position_one_is_check_not_flag(self):
        self.assertEqual(rr.pin_status({1: 2}), "check")

    def test_flags(self):
        self.assertEqual(rr.pin_status({1: 1}), "flag")            # jeden nadpis na pine
        self.assertEqual(rr.pin_status({2: 2}), "flag")            # výnimka platí len pre pozíciu 1
        self.assertEqual(rr.pin_status({1: 3, 2: 3}), "flag")      # dve pripnuté pozície
        self.assertEqual(rr.pin_status({1: 2, 2: 1}), "flag")      # Klimaservis 9/2026: poz. 1 aj 2


if __name__ == "__main__":
    unittest.main()

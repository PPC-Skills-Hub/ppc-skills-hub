"""Regresné testy scripts/rsa_lint.py: pin kľúčového slova na pozíciu 1 (skill google-ads-rsa-copywriting, 6.4).

Porovnanie 2. 12. 2026 nad desiatkami účtov: slovo skupiny, ktoré nie je v pripnutom statickom nadpise, malo relevantnosť
nad priemerom len v 10 % prípadov. Lint preto pri pripnutej pozícii 1 hlási slovo bez pripnutého nadpisu; pripnuté
DKI pokryje všetky. Reklama bez pinu (default) nedostane nič. Bez API.
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import rsa_lint as rl  # noqa: E402

FILL = ["Montáž do 14 dní", "Záruka na prácu", "Bezplatná obhliadka", "Overení montážnici",
        "Ozveme sa do 24 hodín", "Široký výber farieb"]


def ad(pinned, free=FILL):
    a = rl.Ad("test")
    for text in pinned:
        a.add("nadpis", text, pin=1)
    for text in free:
        a.add("nadpis", text)
    a.add("popis", "Popis jeden pre test.")
    a.add("popis", "Popis dva pre test.")
    return a


def msgs(res, needle):
    return [(lvl, m) for lvl, m in res if needle in m]


class PinKeyword(unittest.TestCase):
    KW = ["plastové okná", "vonkajšie žiarovky"]

    def test_keyword_outside_pin_warns(self):
        res = rl.check_ad(ad(["Plastové okná na mieru", "Plastové okná Bratislava", "Plastové okná s montážou"],
                             FILL + ["Vonkajšie žiarovky"]), None, self.KW, set(), date(2026, 12, 2))
        warn = msgs(res, "nemá nadpis pripnutý na pozíciu 1")
        self.assertEqual(len(warn), 1)
        self.assertIn("vonkajšie žiarovky", warn[0][1])
        self.assertEqual(warn[0][0], "WARN")

    def test_all_keywords_pinned_ok(self):
        res = rl.check_ad(ad(["Plastové okná na mieru", "Vonkajšie žiarovky na mieru", "Plastové okná s montážou"]),
                          None, self.KW, set(), date(2026, 12, 2))
        self.assertFalse(msgs(res, "nemá nadpis pripnutý"))

    def test_pinned_dki_covers_all(self):
        res = rl.check_ad(ad(["{Keyword:Okná a žiarovky}", "Plastové okná na mieru", "Plastové okná s montážou"]),
                          None, self.KW, set(), date(2026, 12, 2))
        self.assertFalse(msgs(res, "nemá nadpis pripnutý"))

    def test_no_pin_no_message(self):
        # Default je bez pinov (skill 6): reklama bez pinu nedostane k pinom nič.
        res = rl.check_ad(ad([], FILL + ["Plastové okná", "Vonkajšie žiarovky"]), None, self.KW, set(), date(2026, 12, 2))
        self.assertFalse(msgs(res, "pripnut"))


if __name__ == "__main__":
    unittest.main()

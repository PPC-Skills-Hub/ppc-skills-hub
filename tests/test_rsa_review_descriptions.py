"""Regresné testy k časti 6 (popisy) v scripts/rsa_review.py.

Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import rsa_review  # noqa: E402

LONG = "Vonkajšie reflektory na mieru s dopravou po celom Slovensku. Pozrite si cenník a objednajte."  # 89
SHORT = "Reflektory na mieru. Objednajte online."


def asset(text: str, enabled: bool = True, impressions: int = 100, clicks: int = 5) -> dict:
    return {"text": text, "enabled": enabled, "impressions": impressions, "clicks": clicks}


def ad(name: str, descriptions: list[dict], current: bool = True) -> dict:
    return {"campaign": "SEA", "ad_group": name, "current": current,
            "assets": {"HEADLINE": {}, "DESCRIPTION": {i: d for i, d in enumerate(descriptions)}}}


class Descriptions(unittest.TestCase):
    def test_short_flag_and_length(self):
        rows = rsa_review.description_rows([ad("Reflektory", [asset(LONG), asset(SHORT)])])
        by_text = {r["text"]: r for r in rows}
        self.assertEqual(by_text[LONG]["chars"], len(LONG))
        self.assertFalse(by_text[LONG]["short"])
        self.assertTrue(by_text[SHORT]["short"])

    def test_same_text_across_ads_is_one_row(self):
        rows = rsa_review.description_rows([ad("Reflektory", [asset(SHORT, impressions=100, clicks=4)]),
                                            ad("Žiarovky", [asset(SHORT, impressions=50, clicks=1)])])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["impressions"], 150)
        self.assertEqual(rows[0]["clicks"], 5)
        self.assertEqual(len(rows[0]["ads"]), 2)

    def test_removed_and_not_running_skipped(self):
        rows = rsa_review.description_rows([ad("Reflektory", [asset(SHORT, enabled=False)]),
                                            ad("Staré", [asset(LONG)], current=False)])
        self.assertEqual(rows, [])

    def test_dynamic_text_not_judged_on_length(self):
        rows = rsa_review.description_rows([ad("Reflektory", [asset("{KeyWord:Reflektory} na mieru.")])])
        self.assertTrue(rows[0]["dki"])
        self.assertFalse(rows[0]["short"])


if __name__ == "__main__":
    unittest.main()

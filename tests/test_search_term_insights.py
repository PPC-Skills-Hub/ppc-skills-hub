"""Regresné testy k témam dopytov (campaign_search_term_insight) v scripts/ngram_search_terms.py (16. 10. 2026).

Svetloshop SK 10/2026: fragment „reflektory vonkajsie“ nemal ani za 90 dní konverziu na viditeľných dopytoch, téma
„reflektory vonkajšie“ ich vrátane skrytých mala 66. Frázové negatívum by ju vyplo. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import ngram_search_terms as ng  # noqa: E402


class InsightVeto(unittest.TestCase):
    def test_diacritics_and_order(self):
        self.assertEqual(ng.insight_veto("reflektory vonkajsie", ["reflektory vonkajšie", "hlinikove reflektory"]),
                         ["reflektory vonkajšie"])

    def test_whole_words_only(self):
        # „vonkajsie“ nie je to isté slovo ako „vonkajsieho“; „reflektory“ sa nájde aj uprostred témy.
        self.assertEqual(ng.insight_veto("vonkajsie", ["reflektory vonkajsieho okna"]), [])
        self.assertEqual(ng.insight_veto("reflektory", ["hlinikove reflektory vonkajsie"]),
                         ["hlinikove reflektory vonkajsie"])

    def test_word_order_matters(self):
        self.assertEqual(ng.insight_veto("vonkajsie reflektory", ["reflektory vonkajšie"]), [])


def campaign(name, clicks, cost, conversions, categories):
    return {"campaign_id": 1, "campaign": name, "clicks": clicks, "cost": cost, "conversions": conversions,
            "categories": [{"label": l, "clicks": c, "conversions": v} for l, c, v in categories]}


class HiddenThemes(unittest.TestCase):
    def test_threshold_from_campaign_cvr(self):
        # CVR 10 % → prah 29 kliknutí (nula konverzií náhodou pod 5 %).
        c = campaign("Search", 1000, 500.0, 100.0, [("lacne", 40, 0.0), ("cennik", 15, 0.0), ("ok", 300, 30.0),
                                                     ("", 200, 20.0), ("malo", 5, 0.0)])
        themes, coverage = ng.hidden_themes([c])
        by_label = {t["label"]: t for t in themes}
        self.assertEqual(by_label["lacne"]["status"], "nad prahom")
        self.assertEqual(by_label["lacne"]["threshold"], 29)
        self.assertAlmostEqual(by_label["lacne"]["est_cost"], 20.0)      # 40 kl. × 0,50 CPC
        self.assertEqual(by_label["cennik"]["status"], "sledovať")
        self.assertNotIn("malo", by_label)                              # pod 10 kliknutí sa nehlási
        self.assertNotIn("", by_label)                                  # téma bez názvu nie je kandidát
        self.assertEqual(coverage["unlabeled"], 200)

    def test_low_volume_campaign_uses_pooled_cvr(self):
        big = campaign("A", 1000, 500.0, 50.0, [])
        small = campaign("B", 100, 80.0, 1.0, [("x", 60, 0.0)])
        themes, _ = ng.hidden_themes([big, small])
        # CVR spolu 51/1100 ≈ 4,6 % → prah 64; kampaň B s 1 konverziou vlastné CVR nepoužije.
        self.assertEqual(themes[0]["threshold"], ng.n_min(51 / 1100))
        self.assertEqual(themes[0]["status"], "sledovať")


if __name__ == "__main__":
    unittest.main()

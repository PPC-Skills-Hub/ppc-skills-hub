"""Regresné testy k scripts/feed_audit.py: prečo sa produkt nezobrazuje (sekcia E) a label v strome (sekcia G).

Schválený produkt na sklade bez zobrazenia nemusí byť produkt na oživenie: Google Ads pri ňom uvádza, či ho
niektorá kampaň vôbec inzeruje. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import feed_audit as fa  # noqa: E402

NIC = fa.NOT_IN_CAMPAIGN


class ZombieReasons(unittest.TestCase):
    def setUp(self):
        self.states = {
            "a": {"eligible": False, "codes": {NIC}},                           # mimo kampaní
            "b": {"eligible": False, "codes": {NIC}},                           # mimo kampaní, pozastavená skupina
            "c": {"eligible": True, "codes": set()},                            # cielený, nezobrazil sa
            "d": {"eligible": False, "codes": {NIC, "missing_shipping_weight"}},  # chyba produktu má prednosť
            "e": {"eligible": False, "codes": set()},                           # nespôsobilý bez dôvodu
            "f": {"eligible": False, "codes": {NIC}},
        }
        self.paused = {"b": ["shop_brany"], "c": ["shop_brany"]}
        self.types = {"a": "chémia", "f": "chémia", "b": "brány"}

    def test_buckets(self):
        z = fa.zombie_reasons(["a", "b", "c", "d", "e", "f", "x"], self.states, self.paused, self.types)
        self.assertEqual(z["not_in_campaign"], ["a", "f"])
        self.assertEqual(z["paused_group"], {"b": ["shop_brany"]})
        self.assertEqual(z["targeted"], ["c"])              # pozastavená skupina inde ho zo zombie nevyraďuje
        self.assertEqual(z["other"], {"missing_shipping_weight": ["d"], "bez uvedeného dôvodu": ["e"]})
        self.assertEqual(z["unknown"], ["x"])
        self.assertEqual(z["by_type"], [("chémia", 2)])

    def test_every_product_once(self):
        ids = ["a", "b", "c", "d", "e", "f", "x"]
        z = fa.zombie_reasons(ids, self.states, self.paused)
        n = (len(z["not_in_campaign"]) + len(z["paused_group"]) + len(z["targeted"]) + len(z["unknown"])
             + sum(len(v) for v in z["other"].values()))
        self.assertEqual(n, len(ids))
        self.assertEqual(z["by_type"], [("(bez typu)", 2)])

    def test_empty(self):
        z = fa.zombie_reasons([], {}, {})
        self.assertEqual((z["not_in_campaign"], z["targeted"], z["by_type"]), ([], [], []))


class LabelUsage(unittest.TestCase):
    def test_filled_and_used(self):
        u = fa.label_usage({0: 146, 1: 20, 2: 0}, {1: ["pmax_a", "shop_b"], 3: ["shop_c"]})
        self.assertIn("NIE", u[0])                           # vyplnený, nikto podľa neho nedelí
        self.assertEqual(u[1], "v strome: pmax_a, shop_b")
        self.assertNotIn(2, u)                               # prázdny a nepoužitý sa nevypisuje
        self.assertTrue(u[3].startswith("PRÁZDNY"))          # strom delí podľa labelu, ktorý feed neplní

    def test_nothing(self):
        self.assertEqual(fa.label_usage({}, {}), {})


if __name__ == "__main__":
    unittest.main()

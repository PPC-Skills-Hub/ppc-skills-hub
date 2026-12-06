"""Regresný test konverzačných atribútov v /feed-audit (scripts/feed_audit.py v1.6, 31. 10. 2026).

Atribúty pre AI Mode z GML 5/2026 sa rátajú za všetky produkty, varianty (item_group_title, variant_option) len
v skupinách s aspoň dvoma produktmi: notebookbazar má item_group_id pri každom produkte zvlášť. Beží bez API:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import feed_audit as fa  # noqa: E402


def product(**attrs):
    return {"productAttributes": attrs}


class ConversationalCoverageTest(unittest.TestCase):
    def test_counts_and_variant_base(self):
        products = [
            product(itemGroupId="G1", itemGroupTitle="Reflektor PVC", variantOptions=[{"name": "farba", "value": "biela"}]),
            product(itemGroupId="G1", popularityRank=0.0),          # 0,0 je platná hodnota, nie chýbajúca
            product(itemGroupId="SOLO", questionsAndAnswers=[{"question": "Q", "answer": "A"}]),   # „skupina“ s 1 produktom
            product(documentLinks=[], relatedProducts=[{"id": "X", "idType": "ID", "relationshipType": "ACCESSORY"}]),
        ]
        c = fa.conversational_coverage(products)
        self.assertEqual((c["n"], c["variant_products"], c["variant_groups"]), (4, 2, 1))
        a = c["attributes"]
        self.assertEqual(a["question_and_answer"], {"have": 1, "base": 4})
        self.assertEqual(a["document_link"], {"have": 0, "base": 4})       # prázdny zoznam = nemá
        self.assertEqual(a["related_product"], {"have": 1, "base": 4})
        self.assertEqual(a["popularity_rank"], {"have": 1, "base": 4})
        self.assertEqual(a["item_group_title"], {"have": 1, "base": 2})
        self.assertEqual(a["variant_option"], {"have": 1, "base": 2})

    def test_shop_without_variants(self):
        c = fa.conversational_coverage([product(itemGroupId=f"G{i}") for i in range(3)])
        self.assertEqual((c["variant_products"], c["attributes"]["variant_option"]["base"]), (0, 0))


if __name__ == "__main__":
    unittest.main()

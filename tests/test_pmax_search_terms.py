"""Regresné testy k dopytom Performance Max v negative-keywords (22. 10. 2026).

Svetloshop SK 10/2026: ngram_search_terms.py a negative_conflicts.py čítali len search_term_view, ktorý PMax neobsahuje.
PMax Reflektory (2 490 € vo vyhľadávaní za 30 dní) príkaz negative-keywords vôbec nevidel. Dopyty PMax sú
v campaign_search_term_view segmentované sieťou; zlúčiť treba len vyhľadávanie. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import negative_conflicts as nc  # noqa: E402
import ngram_search_terms as ng  # noqa: E402


def raw(term, network, clicks, cost, conversions=0.0, campaign_id=1):
    return {"term": term, "campaign_id": campaign_id, "campaign": f"pmax {campaign_id}", "network": network,
            "impressions": clicks * 10, "clicks": clicks, "cost": cost, "conversions": conversions,
            "conv_value": conversions * 100}


class MergePmaxRows(unittest.TestCase):
    def test_search_networks_summed_content_dropped(self):
        rows = nc.merge_pmax_rows([
            raw("reflektory antracit", "SEARCH", 4, 10.0),
            raw("reflektory antracit", "SEARCH_PARTNERS", 1, 1.5),
            raw("reflektory antracit", "CONTENT", 3, 2.0),
            raw("reflektory antracit", "YOUTUBE", 1, 0.5),
        ])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["clicks"], 5)
        self.assertAlmostEqual(rows[0]["cost"], 11.5)

    def test_same_term_in_two_campaigns_stays_separate(self):
        rows = nc.merge_pmax_rows([raw("krytky", "SEARCH", 2, 3.0, campaign_id=1),
                                   raw("krytky", "SEARCH", 1, 1.0, campaign_id=2)])
        self.assertEqual(sorted(r["campaign_id"] for r in rows), [1, 2])


class PmaxInNgrams(unittest.TestCase):
    def test_channels_per_ngram(self):
        rows = [
            {"term": "reflektory antracit", "channel": "SEARCH", "cost": 5.0, "clicks": 2, "impressions": 20,
             "conversions": 0.0, "conv_value": 0.0},
            {"term": "antracit krytky", "channel": "PERFORMANCE_MAX", "cost": 7.0, "clicks": 3, "impressions": 30,
             "conversions": 0.0, "conv_value": 0.0},
        ]
        agg = ng.aggregate(rows, 1)
        self.assertEqual(dict(agg["antracit"]["channels"]), {"SEARCH": 5.0, "PERFORMANCE_MAX": 7.0})
        self.assertEqual(ng.channel_summary(rows)["PERFORMANCE_MAX"]["terms"], 1)

    def test_visibility_counts_pmax_campaign(self):
        rows = [{"campaign_id": 9, "clicks": 50, "cost": 100.0}]
        totals = {9: {"campaign": "pmax_conv_troas350_sk_reflektory", "clicks": 100, "cost": 250.0}}
        vis = ng.visibility(rows, totals)
        self.assertAlmostEqual(vis["hidden_cost_share"], 0.6)


class PmaxNegativeReach(unittest.TestCase):
    def test_ad_group_negative_does_not_reach_pmax(self):
        # PMax dopyt má ad_group_id 0: negatívum reklamnej skupiny ho nezasiahne, negatívum kampane áno.
        term = {"campaign_id": 9, "ad_group_id": 0}
        self.assertFalse(nc.reaches({"level": "AD_GROUP", "ad_group_id": 5}, term))
        self.assertTrue(nc.reaches({"level": "CAMPAIGN", "campaign_id": 9}, term))
        self.assertTrue(nc.reaches({"level": "LIST", "campaigns": {9}}, term))


if __name__ == "__main__":
    unittest.main()

"""Regresné testy, kontrola 1. 12. 2026.

1. Simulácie tCPA metódou SCALING (body sú násobky cieľa) sa prepočítajú na eurá (Svetloshop CZ brand ich mal len tak).
2. Brand na cieľový podiel zobrazení: dosiahnutý podiel na mieste cieľa oproti cieľu (Svetloshop HU: 90 % abs. vrch, 46 %).
3. Čerpanie: celkový rozpočet na obdobie a dátum konca kampane (OSVETA Zimná výzva 2026).
4. Kampane bez zdieľaného zoznamu vylučujúcich slov (Novostav, OSVETA, Klimaservis, Svetloshop CZ).
5. Brand v témach dopytov PMax vrátane skrytých.
6. Víťazný dopyt zhodný s pozastaveným slovom sa nenavrhuje ako nové slovo (notebookbazar „notebook bazar“).
Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import budget_advisor as ba  # noqa: E402
import budget_pacing as bp  # noqa: E402
import negative_conflicts as nc  # noqa: E402
import ngram_search_terms as ng  # noqa: E402
import pmax_review as pr  # noqa: E402


def point(x, cost, conv, value=0.0):
    return {"x": x, "cost": cost, "clicks": cost, "conv": conv, "value": value}


class ScalingSimulation(unittest.TestCase):
    """Násobky 0,75 / 1 / 1,25 pri cieli 100 € sú body 75 / 100 / 125 €."""

    def test_scaling_points_use_campaign_target(self):
        sim = {"kind": "TARGET_CPA", "start": "2026-11-22", "end": "2026-11-28", "scaling": True,
               "points": [point(0.75, 70.0, 1.0), point(1.0, 100.0, 1.25), point(1.25, 140.0, 1.5)]}
        campaign = {"target_kind": "cpa", "target": 100.0, "budget": 50.0}
        r = ba.response(sim, campaign, has_value=False)
        self.assertFalse(r.get("out_of_range"))
        self.assertAlmostEqual(r["now"], 100.0)
        self.assertAlmostEqual(r["base"]["cost"], 100.0)           # násobok 1,0 = dnešný cieľ
        self.assertGreater(r["d_cost"], 0)                          # uvoľnenie na 111,11 € je medzi 1,0 a 1,25

    def test_uniform_points_unchanged(self):
        sim = {"kind": "TARGET_CPA", "start": "", "end": "", "scaling": False,
               "points": [point(80.0, 70.0, 1.0), point(120.0, 140.0, 1.5)]}
        r = ba.response(sim, {"target_kind": "cpa", "target": 100.0, "budget": 50.0}, has_value=False)
        self.assertAlmostEqual(r["base"]["cost"], 105.0)


def tis_campaign(**kw):
    c = {"tis_target": 0.90, "tis_location": "ABSOLUTE_TOP_OF_PAGE", "tis_achieved": 0.46,
         "main": {"cost": 1290.0, "clicks": 114, "conv": 2.0, "value": 0.0}, "cap": 60.0, "system_status": ""}
    c.update(kw)
    return c


class TargetImpressionShare(unittest.TestCase):
    def test_short_by_rank(self):
        gap = ba.tis_gap(tis_campaign())                            # CPC 11,3 € je 19 % stropu 60 €
        self.assertTrue(gap["short"])
        self.assertIn("hodnotenie", gap["text"])

    def test_short_by_cap(self):
        gap = ba.tis_gap(tis_campaign(cap=14.0))                    # CPC 11,3 € je 81 % stropu
        self.assertTrue(gap["short"])
        self.assertIn("strop", gap["text"])
        self.assertTrue(ba.tis_gap(tis_campaign(system_status="LIMITED_BY_CPC_BID_CEILING"))["short"])

    def test_within_band(self):
        self.assertFalse(ba.tis_gap(tis_campaign(tis_target=0.90, tis_achieved=0.85))["short"])

    def test_without_target(self):
        self.assertIsNone(ba.tis_gap(tis_campaign(tis_target=None)))


class TotalBudgetPacing(unittest.TestCase):
    END, LAST = date(2026, 11, 28), date(2026, 11, 30)

    def test_run_days_stop_at_end_date_and_wait_for_start(self):
        self.assertEqual(bp.run_days({"start": date(2026, 5, 1), "end_date": None}, self.END, self.LAST), 2)
        self.assertEqual(bp.run_days({"start": date(2026, 5, 1), "end_date": date(2026, 11, 29)}, self.END, self.LAST), 1)
        self.assertEqual(bp.run_days({"start": date(2026, 12, 1), "end_date": date(2026, 12, 15)}, self.END, self.LAST), 0)

    def test_total_budget_left_per_day(self):
        c = {"budget_total": 450.0, "start": date(2026, 11, 27), "end_date": date(2026, 12, 15)}
        st = bp.total_budget_state(c, spent=42.0, end=self.END)
        self.assertAlmostEqual(st["left"], 408.0)
        self.assertEqual(st["days_left"], 17)                       # 29. 11. až 15. 12.
        self.assertAlmostEqual(st["daily"], 24.0)

    def test_not_started_class(self):
        row = {"not_started": True, "stopped": False, "lost_budget": 0.0, "utilization": 0.0}
        self.assertEqual(bp.classify(row), "NEZAČALA")

    def test_projection_uses_rest(self):
        p = bp.projections(1000.0, date(2026, 11, 1), self.END, self.LAST, None, campaign_daily=50.0,
                           campaign_rest=30.0)
        self.assertAlmostEqual(p["campaign_sum"], 1030.0)
        p = bp.projections(1000.0, date(2026, 11, 1), self.END, self.LAST, None, campaign_daily=50.0)
        self.assertAlmostEqual(p["campaign_sum"], 1100.0)          # bez rest tempo × 2 zvyšné dni

    def test_shared_pool_rest_capped(self):
        rows = [{"shared": True, "budget_resource": "b/1", "budget": 10.0, "rest": 30.0},
                {"shared": True, "budget_resource": "b/1", "budget": 10.0, "rest": 30.0},
                {"shared": False, "budget_resource": "b/2", "budget": 5.0, "rest": 7.0}]
        self.assertAlmostEqual(bp.pool_rest(rows, remaining=2), 27.0)   # 20 zdieľaný + 7


def camp(cid, name, channel="SEARCH"):
    return {"id": cid, "name": name, "channel": channel, "brand": nc.is_brand(name)}


class ListCoverage(unittest.TestCase):
    def test_bare_missing_and_brand(self):
        campaigns = [camp(1, "s_lead_maxclicks_sk_a"), camp(2, "s_lead_maxclicks_sk_b"),
                     camp(3, "s_lead_maxclicks_sk_c"), camp(4, "s_lead_maxclicks_sk_brand")]
        lists = {10: {"name": "NEG_mimo", "members": 14, "refs": 3},
                 11: {"name": "NEG_cena", "members": 12, "refs": 2},
                 12: {"name": "NEG_stary", "members": 0, "refs": 0}}
        links = {10: {1, 2, 3}, 11: {1, 2}}
        r = nc.list_coverage(campaigns, lists, links, set())
        self.assertEqual([c["id"] for c in r["bare"]], [4])
        self.assertEqual([(c["id"], lack) for c, lack in r["missing"]], [(3, ["NEG_cena"])])
        self.assertEqual(r["empty"], ["NEG_stary"])
        self.assertEqual(r["unused"], ["NEG_stary"])

    def test_account_list_covers_everything(self):
        r = nc.list_coverage([camp(1, "a"), camp(2, "b")], {10: {"name": "ucet", "members": 5, "refs": 1}},
                             {}, {10})
        self.assertEqual(r["bare"], [])
        self.assertEqual(r["unused"], [])

    def test_nonbrand_is_not_brand(self):
        self.assertFalse(nc.is_brand("s_conv_sk_nonbrand-notebooky"))
        self.assertTrue(nc.is_brand("s_conv_tis90_hu_brand"))


class ThemeBrand(unittest.TestCase):
    def test_share_from_named_themes(self):
        themes = [{"label": "svetloshop reflektory", "clicks": 30, "conv": 2.0},
                  {"label": "reflektory vnutorne", "clicks": 70, "conv": 5.0},
                  {"label": "", "clicks": 100, "conv": 1.0}]
        tb = pr.theme_brand(themes, ["svetloshop"])
        self.assertAlmostEqual(tb["share"], 0.30)
        self.assertAlmostEqual(tb["unlabeled"], 0.50)
        self.assertEqual(tb["top"], ["svetloshop reflektory"])

    def test_no_themes(self):
        self.assertIsNone(pr.theme_brand([], ["svetloshop"]))
        self.assertIsNone(pr.theme_brand([{"label": "", "clicks": 5, "conv": 0.0}], ["svetloshop"]))


def search_row(term, keyword, match="PHRASE", ad_group_id=7, conversions=2.0):
    return {"term": term, "campaign_id": 1, "campaign": "s_conv_tis95_sk_brand", "ad_group_id": ad_group_id,
            "ad_group": "notebookbazar.sk", "clicks": 50, "cost": 20.0, "conversions": conversions, "conv_value": 300.0,
            "keyword": keyword, "match": match}


class PausedKeywordWinners(unittest.TestCase):
    def test_paused_keyword_marks_term(self):
        inactive = {"notebook bazar": [("s_conv_tis95_sk_brand", "notebookbazar.sk", "BROAD", 7, "slovo")]}
        unbid, _ = ng.winning_terms([search_row("notebook bazar", "notebookbazar")], {}, inactive)
        self.assertEqual(unbid[0]["paused"][0][4], "slovo")

    def test_trigger_with_same_text_counts_as_existing(self):
        # Pozastavená kampaň: dopyt spustilo slovo s rovnakým textom, ktoré dnes aktívne nie je.
        unbid, _ = ng.winning_terms([search_row("správca siete", "správca siete", "EXACT")], {}, {})
        self.assertEqual(unbid[0]["paused"][0][4], "slovo už nie je aktívne")

    def test_plain_winner_unchanged(self):
        unbid, _ = ng.winning_terms([search_row("notebookbazar recenzie", "notebookbazar")], {}, {})
        self.assertNotIn("paused", unbid[0])

    def test_same_ad_group_first(self):
        inactive = {"notebook bazar": [("x", "iná", "EXACT", 99, "skupina"), ("y", "notebookbazar.sk", "BROAD", 7, "slovo")]}
        unbid, _ = ng.winning_terms([search_row("notebook bazar", "notebookbazar")], {}, inactive)
        self.assertEqual(unbid[0]["paused"][0][3], 7)


if __name__ == "__main__":
    unittest.main()

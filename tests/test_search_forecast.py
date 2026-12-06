"""Regresné testy k scripts/search_forecast.py (výber slov, ponuky, financovanie, interval, bod zvratu).

Modelové prípady sú z Svetloshop SK, záhradné brány (Keyword Planner 2. 11. 2026). Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import search_forecast as sf  # noqa: E402


def kw(text, volume, low=0.3, high=1.0, monthly=None):
    return {"keyword": text, "volume": volume, "low": low, "high": high, "monthly": monthly or {}}


SERIES = {"2026-01": 260, "2026-02": 390, "2026-03": 480, "2026-04": 720}


class Select(unittest.TestCase):
    def test_diacritics_twins_count_once(self):
        # Keyword Planner dal „zahradne brany“ aj „zahradné brany“ po 590: jedno hľadanie, ráta sa raz.
        # „záhradné brány“ s 2 400 meria zvlášť: slovo v účte zachytí oba tvary, hľadanosť sa sčíta
        # (do 2. 12. 2026 ostal len najhľadanejší tvar a dopyt sa podhodnotil).
        rows = [kw("záhradné brány", 2400), kw("zahradne brany", 590), kw("zahradné brany", 590)]
        notes = []
        plan, _ = sf.select_keywords(rows, ["zahrad"], [], notes)
        self.assertEqual([r["volume"] for r in plan], [2990])
        self.assertEqual(plan[0]["keyword"], "záhradné brány")
        self.assertEqual({k for k, _, _ in notes}, {"raz", "sčítané"})

    def test_word_order_counts_once(self):
        # Keyword Planner 2. 12. 2026: „exterierove ziarovky“ a „ziarovky exterierove“ po 480 s tým istým radom.
        rows = [kw("exterierove ziarovky", 480, 0.49, 2.81, SERIES), kw("ziarovky exterierove", 480, 0.49, 2.81, SERIES)]
        plan, _ = sf.select_keywords(rows, ["ziarov"], [])
        self.assertEqual([r["volume"] for r in plan], [480])
        self.assertEqual(len(plan[0]["variants"]), 2)

    def test_different_words_same_numbers(self):
        # „tree removal austin“ a „tree removal austin tx“: iné slová, identické čísla = jedno hľadanie.
        # Pod 50 hľadaní a pri rovnom rade sa čísla zhodujú náhodou (16 slov po 10 na žiarovky) a ostávajú zvlášť.
        rows = [kw("plastové okná bratislava", 90, 1.71, 6.88, SERIES),
                kw("plastové okná bratislava sk", 90, 1.71, 6.88, SERIES),
                kw("okná eshop", 10, None, None, {"2026-01": 10, "2026-02": 10}),
                kw("okná rozmery", 10, None, None, {"2026-01": 10, "2026-02": 10})]
        plan, _ = sf.select_keywords(rows, ["okn"], [])
        self.assertEqual(sorted(r["volume"] for r in plan), [10, 10, 90])

    def test_merge_before_min_volume(self):
        # Tvar pod 10 sa najprv pripočíta k ostatným, až potom platí prah hľadanosti.
        rows = [kw("rolety na mieru", 5), kw("rolety mieru na", 0, 0.1, 0.2)]
        plan, left = sf.select_keywords(rows, ["rolet"], [])
        self.assertEqual(plan, [])
        self.assertTrue(any("pod" in why for _, why in left))

    def test_filters(self):
        rows = [kw("záhradné brány bazos", 260), kw("ako vybrať záhradnú bránu", 50), kw("záhradná brána", 5),
                kw("plastové okná", 900), kw("sekčné záhradné brány", 90)]
        plan, left = sf.select_keywords(rows, ["zahrad"], ["bazos"])
        self.assertEqual([r["keyword"] for r in plan], ["sekčné záhradné brány"])
        reasons = {w for _, w in left}
        self.assertTrue(any("bazos" in w for w in reasons) and any("otázka" in w for w in reasons))


class Bids(unittest.TestCase):
    def test_borrowed_bid(self):
        rows = [kw("a", 10, 0.2, 0.6), kw("b", 10, 0.4, 1.0), kw("c", 10, None, None)]
        sf.fill_bids(rows)
        self.assertTrue(rows[2]["borrowed"])
        self.assertAlmostEqual(rows[2]["low"], 0.3)

    def test_factor_keeps_case_order(self):
        # Zväčšenie len stredného scenára ho spravilo drahším než opatrný; pomer ide na všetky tri.
        r = kw("x", 100, 0.3, 1.0)
        cpcs = [sf.case_cpc(r, c, 1.7) for c in sf.CASES]
        self.assertEqual(cpcs, sorted(cpcs))


class Funding(unittest.TestCase):
    def test_most_searched_first_and_ceiling(self):
        rows = [kw("zámky na záhradné brány", 90, 0.09, 0.32), kw("záhradné brány", 2400, 0.35, 1.53)]
        r = sf.fund(rows, 100, 0.10, "stredný")
        self.assertEqual(r["keywords"][0]["keyword"], "záhradné brány")      # nie najlacnejšie príslušenstvo
        self.assertLessEqual(r["keywords"][0]["clicks"], 240 + 1e-9)          # strop = 2 400 × 10 %
        self.assertAlmostEqual(r["cost"], 100, places=6)

    def test_goal_beyond_market(self):
        rows = [kw("záhradné brány", 100, 0.5, 0.5)]
        r = sf.fund(rows, None, 0.10, "stredný", clicks_needed=50)
        self.assertAlmostEqual(r["clicks"], 10)                               # trh dá len 10 klikov


class Rates(unittest.TestCase):
    def test_wilson(self):
        lo, hi = sf.wilson(19.5, 3600)
        self.assertLess(lo, 19.5 / 3600)
        self.assertGreater(hi, 19.5 / 3600)
        self.assertIsNone(sf.wilson(1, 0))

    def test_wilson_more_conversions_than_clicks(self):
        # Kontrola 2. 12. 2026: 120 konverzií zo 100 klikov (počítanie „každá“) končilo TypeError.
        lo, hi = sf.wilson(120, 100)
        self.assertTrue(0 < lo < 1.2 < hi)
        self.assertAlmostEqual((lo + hi) / 2, 1.2)
        lo1, hi1 = sf.wilson(100, 100)
        self.assertTrue(lo1 < 1.0 < hi1)

    def test_start_strategy_at_500_boundary(self):
        # rozpočet 300,02 € dal medzivýpočtom 499,99999999999994 klikov a výstup
        # „500 klikov mesačne, pod 500“ s Max. kliknutiami. Rozhoduje číslo, ktoré sa vypíše.
        clicks, _ = sf.start_clicks(300.02, {"clicks": 1000.0, "cost": 600.04})
        self.assertAlmostEqual(clicks, 500.0)
        text = sf.start_strategy(clicks)
        self.assertTrue(text.startswith("Manual CPC"), text)
        self.assertNotIn("pod 500", sf.start_strategy(499.99999999999994))
        self.assertTrue(sf.start_strategy(499.4).startswith("Max. kliknutia so stropom"))

    def test_start_clicks_follow_forecast_not_budget(self):
        # Rozpočet 600 pri CPC 1 by kúpil 600 klikov, dopyt dá 300: pod 500 → Max. kliknutia, nie Manual CPC.
        clicks, by_budget = sf.start_clicks(600.0, {"clicks": 300.0, "cost": 300.0})
        self.assertEqual((clicks, by_budget), (300.0, 600.0))
        self.assertTrue(sf.start_strategy(clicks).startswith("Max. kliknutia so stropom"))
        clicks, by_budget = sf.start_clicks(600.0, {"clicks": 600.0, "cost": 600.0})
        self.assertTrue(sf.start_strategy(clicks).startswith("Manual CPC"))

    def test_break_even(self):
        self.assertAlmostEqual(sf.break_even(408.61, 0.3, 1.23, None, None), 408.61 / 1.23 * 0.3)
        self.assertEqual(sf.break_even(None, None, 1.0, 0.2, 400), 80)
        self.assertIsNone(sf.break_even(400, None, 1.23, None, None))
        # stredný scenár 154 € za konverziu pri objednávke 332 € bez DPH → na nule pri marži ~46 %
        self.assertAlmostEqual(sf.margin_at_zero(154.13, 408.61, 1.23), 0.464, places=2)


class CeilingAgainstReality(unittest.TestCase):
    """Svetloshop SK 12/2026: strop prognózy oproti kampaniam, ktoré v účte bežia."""

    def test_reachable_keeps_rank_loss_not_budget_loss(self):
        self.assertAlmostEqual(sf.reachable_clicks(1103, 0.58, 0.24), 1445.3, places=0)
        self.assertIsNone(sf.reachable_clicks(1103, None, 0.24))

    def test_gap_both_directions(self):
        self.assertAlmostEqual(sf.ceiling_gap(2249, 1445), 1.556, places=2)     # záhradné brány: prognóza vyššia
        self.assertAlmostEqual(sf.ceiling_gap(763, 1230), 0.62, places=2)       # reflektory: nižšia než skutočnosť
        self.assertIsNone(sf.ceiling_gap(1500, 1445))
        self.assertIsNone(sf.ceiling_gap(1500, None))

    def test_shares_weighted_by_eligible_impressions(self):
        s = sf.impression_shares([(100, 0.5, 0.3, 0.2), (300, 1.0, 0.0, 0.0), (50, 0.0, 0.0, 0.0)])
        self.assertAlmostEqual(s["share"], 400 / 500)                           # 200 + 300 možných zobrazení
        self.assertAlmostEqual(s["rank_lost"], 0.08)
        self.assertIsNone(sf.impression_shares([]))


if __name__ == "__main__":
    unittest.main()


class AccountNumbers(unittest.TestCase):
    """Audit 5. 11. 2026, nálezy 4 a 5: čísla z účtu len z kampaní klienta a bez mäkkých akcií."""

    class Ga:
        def search(self, customer_id, query):
            from types import SimpleNamespace as NS
            soft = "conversion_action_category" in query

            def row(name, clicks, cost, conv, category="PURCHASE"):
                return NS(campaign=NS(name=name), segments=NS(conversion_action_category=NS(name=category), month=""),
                          metrics=NS(clicks=clicks, cost_micros=cost * 1e6, impressions=clicks * 20, conversions=conv,
                                     conversions_value=0.0))
            if soft:
                return [row("mm_s_skoly", 0, 0, 5), row("mm_s_skoly", 0, 0, 95, "ADD_TO_CART"),
                        row("ine_s_drahe", 0, 0, 9)]
            return [row("mm_s_skoly", 1000, 1000, 100), row("ine_s_drahe", 100, 8100, 9)]

    def test_prefix_and_soft(self):
        account = {"customer_id": "1", "campaign_prefix": "mm_", "brand": []}
        acc = sf.account_numbers(account, None, ga=self.Ga())
        self.assertAlmostEqual(acc["cpc"], 1.0)        # s cudzou kampaňou by bolo 9,10
        self.assertAlmostEqual(acc["cvr"], 0.005)      # 5 nákupov na 1 000 klikov, nie 10 % s košíkmi
        self.assertEqual(acc["soft90"], 95.0)

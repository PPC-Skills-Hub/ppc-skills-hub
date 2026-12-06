"""Regresné testy k scripts/market_expansion.py (seedy, čistenie, simulácia, normalizácia, skóre a penalizácie).

Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import market_expansion as me  # noqa: E402


class Seeds(unittest.TestCase):
    def test_split_paths_skip_sale_and_threshold(self):
        types = {"Reflektory > Vnútorné reflektory": 33, "Reflektory > Vonkajšie reflektory": 23, "Výpredaj": 6,
                 "Stavebná chémia > Sypké zmesi": 1}
        levels = {lv["name"]: lv for lv in me.split_types(types, min_products=2)}
        self.assertEqual(levels["Reflektory"]["products"], 56)           # nadradená kategória sčíta podkategórie
        self.assertEqual(levels["Vnútorné reflektory"]["path"], "Reflektory > Vnútorné reflektory")
        self.assertNotIn("Výpredaj", levels)
        self.assertNotIn("Sypké zmesi", levels)                         # pod prahom
        self.assertNotIn("Stavebná chémia", levels)                    # nadradená s 1 produktom tiež pod prahom


class Cleaning(unittest.TestCase):
    def test_keyword_level_relevance_and_deal(self):
        self.assertTrue(me.relevant("fensterbank innen weiß", "Fensterbänke innen"))   # skloňovanie / tvar
        self.assertFalse(me.relevant("bundesliga tabelle", "fussball"))
        self.assertTrue(me.relevant("fussballschuhe", "fussball"))                      # zložené slovo (nemčina)
        self.assertTrue(me.deal_intent("fensterbank günstig"))
        self.assertTrue(me.deal_intent("lacné reflektory"))
        self.assertFalse(me.deal_intent("reflektory na mieru"))

    def test_median_cpc(self):
        self.assertEqual(me.kp_median_cpc([{"cpc": 1.0}, {"cpc": None}, {"cpc": 3.0}, {"cpc": 2.0}]), 2.0)
        self.assertIsNone(me.kp_median_cpc([{"cpc": None}]))


class Economics(unittest.TestCase):
    def test_simulate(self):
        s = me.simulate(cpc=0.5, cr=0.02, aov=100, target=3.6)
        self.assertAlmostEqual(s["sim_roas"], 4.0)                     # 100 × 0,02 ÷ 0,5
        self.assertAlmostEqual(s["required_cr"], 0.018)                # 0,5 × 3,6 ÷ 100
        self.assertIsNone(me.simulate(None, 0.02, 100, 3.6)["sim_roas"])

    def test_entry_ease(self):
        self.assertEqual(me.entry_ease({"eu": "1", "same_currency": "1", "language_covered": "0", "payment_fit": "1"}), 3.0)
        self.assertIsNone(me.entry_ease({}))


class Scoring(unittest.TestCase):
    def test_normalize_invert_and_cap(self):
        n = me.normalize({"A": 10, "B": 20, "C": None})
        self.assertEqual((n["A"], n["B"], n["C"]), (0.0, 1.0, None))
        self.assertEqual(me.normalize({"A": 10, "B": 20}, invert=True)["A"], 1.0)
        capped = me.normalize({"A": 1, "B": 2, "C": 3, "D": 1000}, cap_q=0.95)
        self.assertLess(capped["C"], 1.0)
        self.assertEqual(capped["D"], 1.0)
        self.assertEqual(me.normalize({"A": 5, "B": 5})["A"], 0.5)

    def test_weights_sum_and_penalties(self):
        self.assertAlmostEqual(sum(me.WEIGHTS.values()), 1.0)
        raw = {"SK": {"sim_roas": 4.0, "avg_cpc": 0.5, "demand": 1000},
               "AT": {"sim_roas": 1.0, "avg_cpc": 1.5, "demand": 5000},
               "XX": {"sim_roas": None, "avg_cpc": None, "demand": 100}}
        rows = {r["country"]: r for r in me.score_markets(raw, viability=3.0)}
        self.assertEqual(rows["AT"]["penalties"], ["roas"])
        self.assertEqual(rows["XX"]["penalties"], ["no_cpc"])
        self.assertIn("logistics_cost", rows["SK"]["data_gaps"])        # bez údajov = 0,5 a v zozname
        self.assertTrue(rows["SK"]["few_factors"])
        self.assertGreater(rows["SK"]["score"], rows["AT"]["score"])

    def test_organic_opportunity(self):
        serps = [["heureka.sk", "a.sk"], ["a.sk", "b.sk", "c.sk", "d.sk"]]
        self.assertEqual(me.organic_opportunity(serps), 0.5)            # prvý seed má len 1 e-shop
        self.assertIsNone(me.organic_opportunity([]))

    def test_partial_entry_ease_is_gap(self):
        """Audit 19. 10.: EÚ = 1 a tri prázdne polia nesmú dať 1 bod zo 4 (akoby tri položky boli „nie“)."""
        partial = {"eu": "1", "same_currency": "", "language_covered": "", "payment_fit": ""}
        self.assertEqual(me.entry_ease(partial), 2.5)                   # 1 + 3 × 0,5
        self.assertEqual(me.entry_missing(partial), ["same_currency", "language_covered", "payment_fit"])
        self.assertEqual(me.entry_missing({}), [])                       # úplne prázdne rieši data_gaps faktora
        raw = {"SK": {"sim_roas": 4.0, "avg_cpc": 0.5, "entry_ease": 4.0, "entry_missing": []},
               "AT": {"sim_roas": 3.0, "avg_cpc": 0.7, "entry_ease": 2.5, "entry_missing": ["payment_fit"]}}
        rows = {r["country"]: r for r in me.score_markets(raw, viability=None)}
        self.assertIn("entry_ease_partial", rows["AT"]["data_gaps"])
        self.assertNotIn("entry_ease_partial", rows["SK"]["data_gaps"])


class KeywordCheckpoint(unittest.TestCase):
    """Audit 19. 10.: Keyword Planner sa ukladá po seedoch; prerušený beh pokračuje, zmenený preklad sa stiahne znova."""

    ROWS = [{"seed_id": "a", "seed_query": "Fliegengitter", "keyword": "fliegengitter"},
            {"seed_id": "b", "seed_query": "Garagentor", "keyword": "garagentor"}]

    def test_resume_after_interruption(self):
        current = {"a": "Fliegengitter", "b": "Garagentor", "c": "Fensterbank"}
        keep, todo, changed = me.kw_plan(current, self.ROWS, {"a": "Fliegengitter", "b": "Garagentor"}, False)
        self.assertEqual(todo, ["c"])
        self.assertEqual(len(keep), 2)
        self.assertEqual(changed, [])

    def test_changed_translation_refetched_and_removed_seed_dropped(self):
        current = {"a": "Insektenschutz Fenster"}                       # a preložený inak, b zo seeds.csv odstránený
        keep, todo, changed = me.kw_plan(current, self.ROWS, {}, False)  # starší súbor bez seeds.json
        self.assertEqual(keep, [])
        self.assertEqual(todo, ["a"])
        self.assertEqual(changed, ["a"])

    def test_seed_without_ideas_not_refetched(self):
        keep, todo, _ = me.kw_plan({"z": "nič"}, [], {"z": "nič"}, False)
        self.assertEqual(todo, [])

    def test_refresh(self):
        keep, todo, _ = me.kw_plan({"a": "Fliegengitter"}, self.ROWS, {"a": "Fliegengitter"}, True)
        self.assertEqual((keep, todo), ([], ["a"]))


class PriceRuns(unittest.TestCase):
    """Audit 19. 10.: skóre nesmie potichu brať ceny k iným trhom či slovám; druhý beh v deň neprepíše prvý."""

    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.pdir = Path(self.tmp.name)
        self.markets = [{"country": "SK"}, {"country": "AT"}]
        for name in ("products.csv", "keywords_SK.csv", "keywords_AT.csv"):
            (self.pdir / name).write_text(name, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, markets):
        import json
        run = self.pdir / "2026-10-19"
        run.mkdir()
        (run / "run.json").write_text(json.dumps(me.run_inputs(self.pdir, markets)), encoding="utf-8")
        return run

    def test_matching_run_no_warning(self):
        run = self._run(self.markets)
        self.assertEqual(me.run_mismatch(self.pdir, run, self.markets), [])

    def test_changed_keywords_and_new_market(self):
        run = self._run(self.markets)
        (self.pdir / "keywords_AT.csv").write_text("nové seedy", encoding="utf-8")
        (self.pdir / "keywords_PL.csv").write_text("pl", encoding="utf-8")
        warn = me.run_mismatch(self.pdir, run, self.markets + [{"country": "PL"}])
        self.assertTrue(any("PL" in w and "bez cien" in w for w in warn))
        self.assertTrue(any("keywords_AT.csv" in w for w in warn))

    def test_old_run_without_record(self):
        run = self.pdir / "2026-10-18"
        run.mkdir()
        self.assertEqual(len(me.run_mismatch(self.pdir, run, self.markets)), 1)

    def test_second_run_same_day_new_dir_and_order(self):
        from datetime import datetime
        now = datetime(2026, 10, 19, 23, 15, 0)
        first = me.new_run_dir(self.pdir, now)
        self.assertEqual(first.name, "2026-10-19")
        first.mkdir()
        second = me.new_run_dir(self.pdir, now)
        self.assertEqual(second.name, "2026-10-19-231500")
        second.mkdir()
        (self.pdir / "2026-10-18").mkdir()
        self.assertEqual(me.latest_run(self.pdir).name, "2026-10-19-231500")

    def test_merchant_from_project(self):
        import json
        (self.pdir / "project.json").write_text(json.dumps({"merchant": "123"}), encoding="utf-8")
        self.assertEqual(me.project_merchant(self.pdir, None, "x", ""), "123")
        self.assertEqual(me.project_merchant(self.pdir, "999", "x", ""), "999")      # --merchant má prednosť


if __name__ == "__main__":
    unittest.main()

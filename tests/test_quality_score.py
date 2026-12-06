"""Regresné testy k scripts/quality_score.py (podiel nákladov na zložkách, oprava, zhoda s nadpismi, URL).

Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import quality_score as qs  # noqa: E402


def kw(cost: float, qs_: int = 5, ctr: str = "AVERAGE", rel: str = "AVERAGE", lp: str = "AVERAGE") -> dict:
    return {"cost": cost, "qs": qs_, "ctr": ctr, "rel": rel, "lp": lp}


class Shares(unittest.TestCase):
    def test_weighted_by_cost_and_unscored_left_out(self):
        total, shares = qs.part_shares([kw(80, lp="BELOW_AVERAGE"), kw(20), kw(500, qs_=0, lp="BELOW_AVERAGE")])
        self.assertEqual(total, 100)                       # slovo bez QS sa neráta
        self.assertAlmostEqual(shares["lp"], 0.8)
        self.assertEqual(qs.grade(shares["lp"]), "❌")
        self.assertEqual(qs.grade(0.25), "⚠️")
        self.assertEqual(qs.grade(0.1), "✅")


class Fix(unittest.TestCase):
    def test_order_relevance_then_landing_page_then_ctr(self):
        self.assertEqual(qs.fix_for(kw(1, rel="BELOW_AVERAGE", ctr="BELOW_AVERAGE", lp="BELOW_AVERAGE")),
                         "zhoda slova s reklamou")
        # od 19. 10. 2026: landing page pred mierou prekliku
        self.assertEqual(qs.fix_for(kw(1, ctr="BELOW_AVERAGE", lp="BELOW_AVERAGE")), "landing page")
        self.assertEqual(qs.fix_for(kw(1, ctr="BELOW_AVERAGE")), "texty a piny")
        self.assertIsNone(qs.fix_for(kw(1)))


class CrossGroup(unittest.TestCase):
    def test_same_keyword_different_rating(self):
        a = {**kw(30, rel="BELOW_AVERAGE"), "ag": 1, "text": "Solárne panely"}
        b = {**kw(10), "ag": 2, "text": "[solárne panely]"}                    # iný zápis, rovnaké slovo
        c = {**kw(5), "ag": 3, "text": "klimatizácia"}
        d = {**kw(5), "ag": 4, "text": "klimatizácia"}                          # rovnaké hodnotenie → nie nález
        e = {**kw(99, qs_=0), "ag": 5, "text": "solárne panely"}               # bez QS sa neráta
        out = qs.cross_group([a, b, c, d, e])
        self.assertEqual([t for t, _ in out], ["solárne panely"])
        self.assertEqual([k["ag"] for k in out[0][1]], [1, 2])


def day(d: str, qs_: int = 0, rel: str = "UNSPECIFIED", impr: int = 0, clicks: int = 0, cost: float = 0.0,
        is_: float = 0.0, ag: int = 1) -> dict:
    return {"date": d, "qs": qs_, "rel": rel, "lp": "BELOW_AVERAGE", "ctr": "BELOW_AVERAGE", "impr": impr,
            "clicks": clicks, "cost": cost, "is_": is_, "ag": ag}


class Measure(unittest.TestCase):
    def test_before_is_last_scored_day_before_change(self):
        rows = [day("2026-10-15", 1, "BELOW_AVERAGE"), day("2026-10-17"),         # 17. bez hodnotenia
                day("2026-10-18", 3, "AVERAGE"), day("2026-10-20", 5, "AVERAGE"), day("2026-10-21")]
        b, now = qs.before_now(rows, "2026-10-18")
        self.assertEqual((b["date"], b["qs"]), ("2026-10-15", 1))                 # deň zmeny nie je „pred“
        self.assertEqual((now["date"], now["qs"]), ("2026-10-20", 5))             # pomlčka ≠ zhoršenie

    def test_window_stats_and_share(self):
        rows = [day("2026-10-10", impr=100, clicks=10, cost=20, is_=0.5),
                day("2026-10-11", impr=100, clicks=10, cost=10, is_=0.25),
                day("2026-10-12", impr=50, clicks=5, cost=99)]                       # mimo okna
        s = qs.window_stats(rows, "2026-10-10", "2026-10-11")
        self.assertEqual((s["clicks"], s["cost"]), (20, 30))
        self.assertAlmostEqual(s["cpc"], 1.5)
        self.assertAlmostEqual(s["ctr"], 0.1)
        self.assertAlmostEqual(s["is_"], 200 / (200 + 400))                         # nárok 200 + 400 zobrazení
        empty = qs.window_stats(rows, "2026-09-01", "2026-09-02")
        self.assertIsNone(empty["cpc"])
        self.assertIsNone(empty["is_"])

    def test_change_and_low_share(self):
        self.assertAlmostEqual(qs.pct_change(2.0, 1.68), -0.16)
        self.assertIsNone(qs.pct_change(None, 1.0))
        self.assertTrue(qs.is_unreliable(0.0999, 0.0999))                           # Klimaservis 10/2026: „pod 10 %“
        self.assertFalse(qs.is_unreliable(0.0999, 0.2))

    def test_control_same_campaign_then_account(self):
        weak = {1: 100, 2: 100, 3: 200}                                             # skupina → kampaň
        self.assertEqual(qs.pick_control(weak, {1})[0], {2})
        ctrl, note = qs.pick_control({1: 100, 3: 200}, {1})
        self.assertEqual(ctrl, {3})
        self.assertIn("celého účtu", note)
        self.assertEqual(qs.pick_control({1: 100}, {1})[0], set())

    def test_check_label(self):
        self.assertIn("príliš skoro", qs.check_label(3))
        self.assertIn("14 dňoch", qs.check_label(15))
        self.assertIn("30 dňoch", qs.check_label(30))


class Headlines(unittest.TestCase):
    def test_missing_words(self):
        heads = qs.roots("Klimatizácia pre firmy") | qs.roots("Montáž FVE na kľúč")
        self.assertTrue(qs.missing_in_headlines("solárne panely", heads))          # Klimaservis 10/2026
        self.assertFalse(qs.missing_in_headlines("klimatizácia pre firmy", heads))
        self.assertFalse(qs.missing_in_headlines("klimatizácie firmám", heads))     # iný tvar, rovnaký koreň

    def test_diacritics_ignored(self):
        self.assertFalse(qs.missing_in_headlines("kancelarie zilina", qs.roots("Kancelárie v Žiline")))


class Urls(unittest.TestCase):
    def test_clean_and_home(self):
        self.assertEqual(qs.clean_url("https://a.sk/sluzba/?gclid=1"), "https://a.sk/sluzba")
        self.assertEqual(qs.clean_url("https://a.sk/x{ignore}?utm=1"), "https://a.sk/x")
        self.assertTrue(qs.is_home("https://www.klimaservis.sk/"))
        self.assertFalse(qs.is_home("https://www.klimaservis.sk/kontakt"))


if __name__ == "__main__":
    unittest.main()

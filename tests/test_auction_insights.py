"""Regresné testy k scripts/auction_insights.py. Bez API a bez zápisov."""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import auction_insights as ai  # noqa: E402

SHOPPING_SK = """Prehľad štatistík aukcie
15. októbra 2026 - 13. novembra 2026
Zobrazovaný názov obchodu,Podiel zobrazení,Miera prekrytí,Podiel víťazných zobrazení
Allegro.sk,"60,42%","62,07%","55,83%"
Lidl.sk,< 10 %,"6,04%","80,70%"
"Spájame, s.r.o.","14,16%","14,54%","77,34%"
Vy,"82,35%", --, --
"""

SEARCH_EN = "Auction insights report\nOct 1, 2026 - Oct 31, 2026\n" + "\t".join(
    ["Display URL domain", "Impression share", "Overlap rate", "Position above rate", "Top of page rate",
     "Abs. Top of page rate", "Outranking share"]) + "\n" + "\t".join(
    ["a.sk", "35.5%", "40.1%", "55.0%", "80.2%", "30.3%", "45.9%"]) + "\n" + "\t".join(
    ["You", "70.0%", "--", "--", "85.0%", "40.0%", "--"]) + "\n"


def row(name, overlap=None, outrank=None, share=None, above=None, own=False):
    return {"nazov": name, "nas": own, "is": share, "overlap": overlap, "outrank": outrank, "above": above,
            "top": None, "abs_top": None}


class Reading(unittest.TestCase):
    def test_slovak_shopping_export(self):
        period, rows, unknown = ai.read_export(SHOPPING_SK)
        self.assertEqual(period, (date(2026, 10, 15), date(2026, 11, 13)))
        self.assertEqual(unknown, [])
        by = {r["nazov"]: r for r in rows}
        self.assertEqual(by["Allegro.sk"]["overlap"], 62.07)
        self.assertEqual(by["Allegro.sk"]["outrank"], 55.83)
        self.assertEqual(by["Lidl.sk"]["is"], "<10")          # pod 10 % nie je číslo
        self.assertIn("Spájame, s.r.o.", by)                   # čiarka v názve v úvodzovkách
        self.assertTrue(by["Vy"]["nas"])
        self.assertIsNone(by["Vy"]["overlap"])

    def test_english_search_export_with_tabs(self):
        period, rows, unknown = ai.read_export(SEARCH_EN)
        self.assertEqual(period, (date(2026, 10, 1), date(2026, 10, 31)))
        self.assertEqual(unknown, [])
        a = rows[0]
        self.assertEqual((a["is"], a["overlap"], a["above"], a["top"], a["abs_top"], a["outrank"]),
                         (35.5, 40.1, 55.0, 80.2, 30.3, 45.9))
        self.assertTrue(rows[1]["nas"])

    def test_utf16_export_is_decoded(self):
        # 16. 11. 2026: UTF-8 súbor čítaný ako UTF-16 dal nezmyselné znaky; kódovanie sa určuje z bajtov.
        self.assertEqual(ai.decode(SEARCH_EN.encode("utf-16")), SEARCH_EN)
        self.assertEqual(ai.decode(SHOPPING_SK.encode("utf-8")), SHOPPING_SK)
        self.assertEqual(ai.decode(b"\xef\xbb\xbf" + SHOPPING_SK.encode("utf-8")), SHOPPING_SK)

    def test_segmented_export_is_refused(self):
        with self.assertRaises(ValueError):
            ai.read_export(SHOPPING_SK + 'Allegro.sk,"50,00%","51,00%","60,00%"\n')

    def test_file_without_header_is_refused(self):
        with self.assertRaises(ValueError):
            ai.read_export("Kampaň,Kliky\nx,5\n")

    def test_numeric_period_and_garbage(self):
        self.assertEqual(ai.parse_period("15. 10. 2026 – 13. 11. 2026"), (date(2026, 10, 15), date(2026, 11, 13)))
        self.assertIsNone(ai.parse_period("Prehľad štatistík aukcie"))

    def test_scope_from_filename(self):
        self.assertEqual(ai.scope_from_filename("2026-11-16_auction-insights-shopping.csv"), "shopping")
        self.assertEqual(ai.scope_from_filename("2026-11-16_auction-insights-search-brand.csv"), "search-brand")
        self.assertEqual(ai.scope_from_filename("2026-11-16_auction-insights.csv"), "ucet")


class Comparison(unittest.TestCase):
    def setUp(self):
        self.prev = [row("Vy", share=85.0, own=True), row("A", 40.0, 70.0), row("B", 20.0, 80.0),
                     row("Starý", 15.0, 80.0), row("Malý", 6.0, 80.0)]
        self.cur = [row("Vy", share=78.0, own=True), row("a", 47.0, 63.0), row("B", 22.0, 79.0),
                    row("Nový", 12.0, 75.0), row("Drobný", 5.0, 81.0)]

    def test_matching_ignores_case_and_splits_new_and_gone(self):
        cmp = ai.compare(self.prev, self.cur)
        self.assertEqual(sorted(r["nazov"] for r in cmp["both"]), ["B", "a"])
        self.assertEqual(sorted(r["nazov"] for r in cmp["new"]), ["Drobný", "Nový"])
        self.assertEqual(sorted(r["nazov"] for r in cmp["gone"]), ["Malý", "Starý"])
        self.assertEqual(cmp["d_own_is"], -7.0)

    def test_findings_only_above_thresholds(self):
        text = "\n".join(ai.findings(ai.compare(self.prev, self.cur)))
        self.assertIn("Náš podiel zobrazení", text)
        self.assertIn("a zosilnel", text)                      # víťazné −7 (pod 5 konkurentov sa medián neráta)
        self.assertNotIn("B zosilnel", text)                   # +2 a −1 je pod prahom
        self.assertIn("Nový konkurent Nový", text)
        self.assertNotIn("Drobný", text)                       # nový pod 10 % prekrytia
        self.assertIn("Starý v exporte už nie je", text)
        self.assertNotIn("Malý", text)

    def test_below_ten_percent_gives_no_change(self):
        cmp = ai.compare([row("Vy", share="<10", own=True)], [row("Vy", share=12.0, own=True)])
        self.assertIsNone(cmp["d_own_is"])
        self.assertEqual(ai.findings(cmp), [])

    def test_weaker_competitor_is_not_a_finding(self):
        cmp = ai.compare([row("A", 40.0, 60.0)], [row("A", 30.0, 75.0)])
        self.assertEqual(ai.findings(cmp), [])


class OutrankingAgainstMedian(unittest.TestCase):
    """Svetloshop SK 16. 11. 2026: náš podiel zobrazení 71 → 82 % zdvihol víťazné zobrazenia voči všetkým o ~11 bodov."""

    def setUp(self):
        self.prev = [row(n, 20.0, 70.0) for n in "ABCDE"] + [row("Allegro", 56.0, 52.0)]
        self.cur = [row(n, 20.0, 81.0) for n in "ABCDE"] + [row("Allegro", 62.0, 56.0)]

    def test_smaller_gain_than_others_means_stronger(self):
        cmp = ai.compare(self.prev, self.cur)
        self.assertEqual(cmp["outrank_base"], 11.0)
        text = "\n".join(ai.findings(cmp))
        self.assertIn("Allegro zosilnel", text)                # +4 pri mediáne +11 = −7 oproti ostatným
        self.assertNotIn("A zosilnel", text)

    def test_overlap_rise_alone_is_not_stronger(self):
        cur = [row(n, 20.0, 81.0) for n in "ABCDE"] + [row("Allegro", 62.0, 63.0)]
        text = "\n".join(ai.findings(ai.compare(self.prev, cur)))
        self.assertIn("Allegro je v našich aukciách častejšie", text)
        self.assertNotIn("zosilnel", text)


class Periods(unittest.TestCase):
    def test_previous_is_latest_ended_before_current(self):
        periods = [(date(2026, 8, 1), date(2026, 8, 31)), (date(2026, 9, 1), date(2026, 9, 30)),
                   (date(2026, 10, 1), date(2026, 10, 31))]
        self.assertEqual(ai.pick_previous(periods, periods[2]), periods[1])
        self.assertIsNone(ai.pick_previous(periods[:1], periods[0]))

    def test_overlap_and_length_warnings(self):
        cur = (date(2026, 10, 15), date(2026, 11, 13))
        self.assertEqual(ai.period_warnings((date(2026, 9, 15), date(2026, 10, 14)), cur), [])
        self.assertEqual(len(ai.period_warnings((date(2026, 10, 1), date(2026, 10, 20)), cur)), 2)

    def test_reimport_replaces_same_period(self):
        period = (date(2026, 10, 15), date(2026, 11, 13))
        history = ai.merge([], period, "shopping", [row("A", 40.0, 70.0)], "x.csv")
        history = ai.merge(history, period, "shopping", [row("A", 41.0, 70.0)], "x.csv")
        history = ai.merge(history, period, "search", [row("A", 10.0, 70.0)], "y.csv")
        self.assertEqual(sorted((r["rozsah"], r["overlap"]) for r in history), [("search", 10.0), ("shopping", 41.0)])


if __name__ == "__main__":
    unittest.main()

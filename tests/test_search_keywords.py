"""Regresné testy k časti 5 scripts/search_structure.py (kandidáti na presnú zhodu, nízka hľadanosť).

Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import search_structure as ss  # noqa: E402


def kw(text: str, match: str, conv: float, cost: float, value: float = 0.0, cid: int = 1) -> dict:
    return {"campaign_id": cid, "text": text, "match": match, "clicks": 100, "cost": cost, "conv": conv, "value": value}


def live(text: str, match: str, rarely: bool = False, cid: int = 1) -> dict:
    return {"campaign_id": cid, "campaign": "SEA", "ad_group": "AG", "text": text, "match": match, "rarely": rarely}


CAMPAIGN = {1: {"clicks": 1000, "cost": 1000.0, "conv": 50.0, "value": 5000.0}}     # cena 20, ROAS 500 %


class ExactCandidates(unittest.TestCase):
    def test_steady_phrase_without_exact_twin(self):
        out = ss.exact_candidates([kw("záhradné brány", "PHRASE", 20, 300)], [], CAMPAIGN, 90, False)
        self.assertEqual([k["text"] for k in out], ["záhradné brány"])

    def test_exact_twin_matches_order_diacritics_prepositions(self):
        twin = [live("brány do záhrade", "EXACT")]
        self.assertEqual(ss.exact_candidates([kw("zahrade brany", "PHRASE", 20, 300)], twin, CAMPAIGN, 90, False), [])

    def test_threshold_scales_with_window(self):
        # 90 dní → treba 15 konverzií; 10 nestačí, pri 30-dňovom okne (5) áno.
        k = [kw("záhradné dvere", "PHRASE", 10, 150)]
        self.assertEqual(ss.exact_candidates(k, [], CAMPAIGN, 90, False), [])
        self.assertEqual(len(ss.exact_candidates(k, [], CAMPAIGN, 30, False)), 1)

    def test_expensive_keyword_left_out(self):
        # Cena 30 > 1,3 × 20: kandidát na zúženie, nie na presnú zhodu.
        self.assertEqual(ss.exact_candidates([kw("brány", "PHRASE", 20, 600)], [], CAMPAIGN, 90, False), [])

    def test_roas_mode(self):
        good = kw("brány", "PHRASE", 20, 300, value=1200)        # ROAS 400 % ≥ 500 % ÷ 1,3
        bad = kw("dvere", "PHRASE", 20, 300, value=900)          # ROAS 300 %
        self.assertEqual([k["text"] for k in ss.exact_candidates([good, bad], [], CAMPAIGN, 90, True)], ["brány"])

    def test_rows_of_one_keyword_add_up(self):
        rows = [kw("brány", "PHRASE", 8, 120), kw("brány", "PHRASE", 8, 120)]     # dve siete vyhľadávania
        self.assertEqual(len(ss.exact_candidates(rows, [], CAMPAIGN, 90, False)), 1)


class LowVolume(unittest.TestCase):
    def test_covered_by_serving_phrase(self):
        kws = [live("klimatizácia", "PHRASE"), live("klimatizácia pre firmy", "PHRASE", rarely=True),
               live("priemyselná klimatizácia", "EXACT", rarely=True)]
        row = ss.low_volume(kws)[0]
        self.assertEqual((row["rare"], row["covered"]), (2, 2))
        self.assertTrue(row["flag"])                           # 2 z 3 > 25 %

    def test_uncovered_listed(self):
        kws = [live("klimatizácia", "EXACT"), live("firemná klimatizácia", "PHRASE", rarely=True)]
        row = ss.low_volume(kws)[0]
        self.assertEqual(row["covered"], 0)                     # presné slovo dopyty iného znenia nezachytí
        self.assertEqual(row["uncovered"][0]["text"], "firemná klimatizácia")


def live_in(text: str, match: str, cid: int, campaign: str) -> dict:
    return {"campaign_id": cid, "campaign": campaign, "ad_group": "AG", "text": text, "match": match, "rarely": False}


SK, KE = frozenset({"geoTargetConstants/2703"}), frozenset({"geoTargetConstants/1003870"})


class DuplicateKeywords(unittest.TestCase):
    def test_same_area_is_finding_with_traffic_per_campaign(self):
        kws = [live_in("záhradné brány", "PHRASE", 1, "A"), live_in("zahradne brany", "EXACT", 2, "B")]
        stats = [kw("záhradné brány", "PHRASE", 3, 120, cid=1), kw("zahradne brany", "EXACT", 0, 5, cid=2)]
        out = ss.duplicate_keywords(kws, stats, {1: SK, 2: SK})
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0]["same_area"])
        self.assertEqual([(r["campaign"], r["matches"], r["cost"]) for r in out[0]["rows"]],
                         [("A", ["PHRASE"], 120), ("B", ["EXACT"], 5)])

    def test_split_by_area_is_not_finding(self):
        # Novostav: Slovensko a Žilina sú rozdelené zámerne; nálezy idú pred rozdelené.
        kws = [live_in("tesnenie okien", "PHRASE", 1, "SK"), live_in("tesnenie okien", "PHRASE", 2, "KE"),
               live_in("servis okien", "PHRASE", 1, "SK"), live_in("servis okien", "PHRASE", 3, "SK2")]
        out = ss.duplicate_keywords(kws, [], {1: SK, 2: KE, 3: SK})
        self.assertEqual([(d["text"], d["same_area"]) for d in out],
                         [("servis okien", True), ("tesnenie okien", False)])

    def test_campaigns_without_location_count_as_same_area(self):
        kws = [live_in("brány", "PHRASE", 1, "A"), live_in("brány", "BROAD", 2, "B")]
        self.assertTrue(ss.duplicate_keywords(kws, [], {})[0]["same_area"])

    def test_same_campaign_other_ad_group_is_not_duplicate(self):
        kws = [live_in("brány", "PHRASE", 1, "A"), live_in("brány", "EXACT", 1, "A")]
        self.assertEqual(ss.duplicate_keywords(kws, [], {}), [])


class KeywordlessTerms(unittest.TestCase):
    """Segment kľúčového slova vyradí dopyty bez slova; AI Max bez slova a DSA musia prísť vlastným dotazom."""

    @staticmethod
    def row(source: str, term: str):
        from types import SimpleNamespace as NS
        return NS(campaign=NS(id=1), campaign_search_term_view=NS(search_term=term),
                  segments=NS(ad_network_type=NS(name="SEARCH"), search_term_match_source=NS(name=source),
                              keyword=NS(info=NS(text="slovo", match_type=NS(name="PHRASE"))), search_term_match_type=NS(name="PHRASE")),
                  metrics=NS(clicks=3, cost_micros=1_000_000, conversions=1.0, conversions_value=10.0))

    def test_keywordless_rows_are_kept_without_keyword(self):
        case = self

        class Ga:
            def search(self, customer_id, query):
                if "AI_MAX_KEYWORDLESS" in query:
                    return [case.row("AI_MAX_KEYWORDLESS", "bez slova")]
                if "segments.keyword.info.text" in query:
                    return [case.row("ADVERTISER_PROVIDED_KEYWORD", "so slovom")]
                return []

        terms = ss.fetch_terms(Ga(), "1", "2026-10-01", "2026-10-30", {1: {"channel": "SEARCH"}})
        by_term = {t["term"]: t for t in terms}
        self.assertEqual(set(by_term), {"bez slova", "so slovom"})
        self.assertEqual(by_term["bez slova"]["kw_text"], "")
        self.assertEqual(by_term["bez slova"]["source"], "AI_MAX_KEYWORDLESS")
        self.assertEqual(by_term["so slovom"]["kw_text"], "slovo")


if __name__ == "__main__":
    unittest.main()

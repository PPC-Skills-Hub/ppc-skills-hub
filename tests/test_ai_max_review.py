"""Regresné testy k scripts/ai_max_review.py. Bez API a bez zápisov: .venv/bin/python -m unittest discover -s tests"""

import sys
import unittest
from types import SimpleNamespace as NS
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import ai_max_review as am  # noqa: E402


def metrics(clicks=100, conv=5, cost=100, value=500, impressions=1000):
    return {"clicks": float(clicks), "conv": float(conv), "cost": float(cost), "value": float(value), "impressions": float(impressions)}


def campaign(**kw):
    base = {"name": "s_conv_x", "strategy": "MAXIMIZE_CONVERSION_VALUE", "target": None, "target_kind": None, "conv_30": 60.0,
            "budget_lost": 0.0, "rank_lost": 0.1, "m": metrics(), "is_brand": False, "brand_exclusion": True, "url": "vypnuté",
            "url_exclusions": 0, "migrated": ""}
    return {**base, **kw}


def term(text, clicks=10, conv=1, cost=10, value=50):
    return {"term": text, **metrics(clicks, conv, cost, value)}


def week(clicks=20, conv=4, cost=20, value=100):
    return {"week": "2026-11-02", "ai": metrics(clicks, conv, cost, value), "keywords": metrics(0, 0, 0, 0, 0)}


class Coverage(unittest.TestCase):
    def test_term_is_compared_without_diacritics(self):
        split = am.coverage_split([term("Záhradné brány")], {am.fold("zahradne brany")})
        self.assertEqual((split["covered"]["terms"], split["new"]["terms"]), (1, 0))

    def test_shares_use_cost_not_term_count(self):
        # Pokrytý je jeden dopyt z dvoch, ale 75 % nákladov.
        split = am.coverage_split([term("a", cost=30), term("b", cost=10)], {"a"})
        self.assertEqual(split["covered"]["share"], 0.75)
        self.assertEqual(split["new"]["share"], 0.25)

    def test_same_term_in_two_campaigns_counts_once(self):
        split = am.coverage_split([term("a"), term("A")], set())
        self.assertEqual(split["new"]["terms"], 1)
        self.assertEqual(split["new"]["cost"], 20)

    def test_no_terms_do_not_fail(self):
        self.assertEqual(am.coverage_split([], set())["new"]["share"], 0.0)

    def test_note_needs_enough_clicks(self):
        self.assertIsNone(am.coverage_note(am.coverage_split([term("a", clicks=5)], {"a"})))

    def test_note_mostly_covered(self):
        self.assertIn("zúženie", am.coverage_note(am.coverage_split([term("a", clicks=50)], {"a"})))

    def test_note_mostly_new(self):
        self.assertIn("nové dopyty", am.coverage_note(am.coverage_split([term("a", clicks=50)], set())))

    def test_note_in_between_never_claims_increment(self):
        note = am.coverage_note(am.coverage_split([term("a", clicks=50), term("b", clicks=50)], {"a"}))
        self.assertIn("porovnanie celej kampane", note)


class Trend(unittest.TestCase):
    def test_window_is_full_weeks_ending_sunday(self):
        # 19. 11. 2026 je štvrtok, posledná celá nedeľa 15. 11.
        start, end = am.trend_window(date(2026, 11, 19))
        self.assertEqual(end, date(2026, 11, 15))
        self.assertEqual(start.weekday(), 0)
        self.assertEqual((end - start).days + 1, 7 * am.TREND_WEEKS)

    def test_unripe_weeks_are_left_out(self):
        # Posledné dva týždne s prepadom konverzií porovnanie nesmú ovplyvniť.
        weeks = [week() for _ in range(6)] + [week(conv=0, value=0), week(conv=0, value=0)]
        self.assertIn("(+0 %)", am.trend_note(weeks, True, "EUR"))

    def test_too_few_ripe_weeks(self):
        self.assertIsNone(am.trend_note([week() for _ in range(5)], True))

    def test_too_few_clicks(self):
        self.assertIsNone(am.trend_note([week(clicks=5) for _ in range(8)], True))

    def test_value_account_compares_roas(self):
        weeks = [week(value=100)] * 3 + [week(value=50)] * 3 + [week(), week()]
        self.assertIn("ROAS 500 → 250 % (−50 %)", am.trend_note(weeks, True, "EUR"))

    def test_lead_account_compares_cost_per_conversion(self):
        weeks = [week(cost=20, conv=5)] * 3 + [week(cost=40, conv=5)] * 3 + [week(), week()]
        self.assertIn("cena za konverziu 4,00 → 8,00 EUR (+100 %)", am.trend_note(weeks, False, "EUR"))

    def test_few_conversions_compare_only_cpc(self):
        note = am.trend_note([week(conv=1)] * 8, True, "EUR")
        self.assertIn("cena za klik", note)
        self.assertNotIn("ROAS", note)


class Clicks(unittest.TestCase):
    def test_three_over_cvr(self):
        self.assertEqual(am.min_clicks(0.03), 99)
        self.assertEqual(am.min_clicks(0.01), 299)

    def test_unknown_cvr(self):
        self.assertIsNone(am.min_clicks(0))
        self.assertIsNone(am.min_clicks(1))

    def test_one_over_cvr_would_be_chance(self):
        # Bežný postup berie 1 / CVR kliknutí: nula konverzií je tam náhodou v ~37 %, preto 3 / CVR.
        self.assertAlmostEqual((1 - 0.03) ** round(1 / 0.03), 0.36, delta=0.02)
        self.assertLess((1 - 0.03) ** am.min_clicks(0.03), 0.05)

    def test_zero_rows_respect_threshold_and_floor(self):
        rows = [{"page": "a", "clicks": 99.0, "conv": 0.0, "cost": 9.0}, {"page": "b", "clicks": 98.0, "conv": 0.0, "cost": 50.0},
                {"page": "c", "clicks": 200.0, "conv": 1.0, "cost": 90.0}]
        self.assertEqual([r["page"] for r in am.zero_conv_rows(rows, 0.03)], ["a"])
        # Nafúknutá miera konverzie 86 %: prah by bol 2 kliky, pod 10 sa nález nedáva.
        self.assertEqual(am.zero_conv_rows([{"page": "a", "clicks": 5.0, "conv": 0.0, "cost": 1.0}], 0.86), [])


ON_TARGET = {"target": 4.0, "target_kind": "roas"}   # ROAS 5,0 pri cieli 4,0


class Readiness(unittest.TestCase):
    def test_all_pass(self):
        self.assertEqual(am.readiness(campaign(**ON_TARGET))["verdict"], "áno")

    def test_unknown_target_is_unverified_not_pass(self):
        """Audit 5. 11. 2026, nález 7: Max. konverzie bez cieľa, 40 tvrdých konverzií, nič nebrzdí → bolo „áno“."""
        r = am.readiness(campaign(strategy="MAXIMIZE_CONVERSIONS", conv_30=40.0))
        self.assertEqual((r["verdict"], r["failed"], r["unverified"]), ("overiť", [], ["plní cieľ"]))
        self.assertEqual(am.readiness_gap(r), "neoverené: plní cieľ")

    def test_account_goal_from_brief_decides(self):
        c = campaign(strategy="MAXIMIZE_CONVERSIONS", conv_30=40.0, m=metrics(cost=100, conv=5))
        self.assertEqual(am.readiness(c, ("cpa", 25.0))["verdict"], "áno")
        self.assertEqual(am.readiness(c, ("cpa", 10.0))["failed"], ["plní cieľ"])
        # Vlastný cieľ kampane má prednosť pred cieľom účtu.
        self.assertEqual(am.goal_of(campaign(**ON_TARGET), ("roas", 9.0))[2], "kampaň")

    def test_soft_actions_block(self):
        """Audit 5. 11. 2026, nález 7: desať mäkkých akcií v konverziách nesmie prejsť ako pripravená kampaň."""
        r = am.readiness(campaign(conv_30=40.0, soft_30=10.0, **ON_TARGET))
        self.assertEqual(r["verdict"], "nie")
        self.assertEqual(r["failed"], ["mäkké akcie v konverziách (10,0)"])

    def test_cpa_target_ignores_soft_conversions(self):
        """Audit 5. 11. 2026, nález 5: 5 nákupov + 95 košíkov za 100 € nie je CPA 1 €, ale 20 €."""
        c = campaign(target=10.0, target_kind="cpa", m=metrics(cost=100, conv=100), soft=95.0)
        self.assertFalse(am.on_target(c))

    def test_one_missing_is_close(self):
        r = am.readiness(campaign(budget_lost=0.23, **ON_TARGET))
        self.assertEqual((r["verdict"], r["failed"]), ("blízko", ["rozpočet nebrzdí"]))

    def test_max_clicks_with_low_volume_is_no(self):
        self.assertEqual(am.readiness(campaign(strategy="TARGET_SPEND", conv_30=4.0))["verdict"], "nie")

    def test_target_missed_by_more_than_30_percent(self):
        c = campaign(target=8.0, target_kind="roas", m=metrics(cost=100, value=500))
        self.assertFalse(am.on_target(c))
        self.assertEqual(am.readiness(c)["failed"], ["plní cieľ"])

    def test_no_target_is_not_judged(self):  # None = neoverené, nie splnené
        self.assertIsNone(am.on_target(campaign()))

    def test_cpa_target(self):
        self.assertTrue(am.on_target(campaign(target=25.0, target_kind="cpa", m=metrics(cost=100, conv=5))))
        self.assertFalse(am.on_target(campaign(target=10.0, target_kind="cpa", m=metrics(cost=100, conv=5))))


def row(cid=1, category="PURCHASE", conv=0.0, **m):
    metrics_ = NS(clicks=m.get("clicks", 0), impressions=m.get("impressions", 0), cost_micros=m.get("cost", 0) * 1e6,
                  conversions=conv, conversions_value=m.get("value", 0.0), search_budget_lost_impression_share=0.0,
                  search_rank_lost_impression_share=0.0)
    return NS(campaign=NS(id=cid), metrics=metrics_, segments=NS(ad_network_type=NS(name="SEARCH"), month="2026-11-01",
                                                                 conversion_action_category=NS(name=category)))


class FakeGa:
    """Odpovedá podľa okna v dotaze: 1-dňové okno --days 1 a samostatné posledné 30 dni."""

    def __init__(self, by_window):
        self.by_window, self.queries = by_window, []

    def search(self, customer_id, query):
        self.queries.append(query)
        if "conversion_action_category" not in query:
            return [row(clicks=10, impressions=100, cost=20, conv=2)] if "segments.ad_network_type" in query else []
        for since, rows in self.by_window.items():
            if f"BETWEEN '{since}'" in query:
                return rows
        return []


class FetchPerformance(unittest.TestCase):
    def test_one_day_window_is_not_scaled_to_month(self):
        """Audit 5. 11. 2026, nález 7: --days 1 s 2 konverziami bolo „60 za 30 dní“. Prah ráta skutočných 30 dní."""
        end = date(2026, 11, 5)
        ga = FakeGa({str(end): [row(conv=2.0), row(category="ADD_TO_CART", conv=1.0)],
                     str(date(2026, 10, 7)): [row(conv=12.0), row(category="ADD_TO_CART", conv=4.0)]})
        c = {"m": am.blank(), "search": am.blank(), "partners": am.blank(), "budget_lost": 0.0, "rank_lost": 0.0,
             "conv_30": 0.0, "soft": 0.0, "soft_30": 0.0, "soft_categories": {}, "months": {}}
        am.fetch_performance(ga, "1", {1: c}, end, end, date(2026, 11, 6))
        self.assertEqual((c["conv_30"], c["soft_30"], c["soft"]), (12.0, 4.0, 1.0))
        self.assertEqual(c["soft_categories"], {"ADD_TO_CART": 1.0})
        r = am.readiness({**campaign(**ON_TARGET), **c, "strategy": "MAXIMIZE_CONVERSIONS"})
        self.assertEqual(r["failed"][:2], ["mäkké akcie v konverziách (4,0)", "aspoň 30 konverzií za 30 dní"])


class Season(unittest.TestCase):
    def test_low_months_ahead(self):
        months = {"2025-12": 31.0, "2026-01": 28.0, "2026-02": 25.0}
        self.assertEqual(am.season_warning(months, date(2026, 11, 4)), "vlani pod prahom 1/26: 28, 2/26: 25")

    def test_no_history_is_silent(self):
        self.assertIsNone(am.season_warning({}, date(2026, 11, 4)))

    def test_year_rollover(self):
        self.assertIn("1/26", am.season_warning({"2026-01": 5.0}, date(2026, 12, 15)))


class Findings(unittest.TestCase):
    def test_clean_campaign(self):
        self.assertEqual(am.campaign_findings(campaign()), [])

    def test_manual_bidding_is_flagged_in_slovak(self):
        found = am.campaign_findings(campaign(strategy="MANUAL_CPC"))
        self.assertIn("Manuálne CPC", found[0])

    def test_brand_campaign(self):
        self.assertTrue(any("brandovej" in f for f in am.campaign_findings(campaign(is_brand=True))))

    def test_inflated_cvr_comes_first(self):
        found = am.campaign_findings(campaign(m=metrics(clicks=100, conv=49), strategy="MANUAL_CPC"))
        self.assertIn("Miera konverzie 49 %", found[0])

    def test_url_expansion_without_exclusions(self):
        self.assertTrue(any("Rozšírenie URL" in f for f in am.campaign_findings(campaign(url="zapnuté"))))
        self.assertFalse(any("Rozšírenie URL" in f for f in am.campaign_findings(campaign(url="zapnuté", url_exclusions=2))))

    def test_budget_and_migration(self):
        found = am.campaign_findings(campaign(budget_lost=0.3, migrated="voľná zhoda 2026-09-29"))
        self.assertTrue(any("Rozpočet brzdí" in f for f in found))
        self.assertTrue(any("voľná zhoda 2026-09-29" in f for f in found))


class Partners(unittest.TestCase):
    def test_flag(self):
        # Živý lead gen účet 11/2026: partneri 34 % zobrazení, miera 0 % oproti 49 %.
        text = am.partner_finding(metrics(clicks=77, conv=38, impressions=660), metrics(clicks=10, conv=0, impressions=340))
        self.assertIn("34 %", text)

    def test_normal_share_is_silent(self):
        self.assertIsNone(am.partner_finding(metrics(impressions=950), metrics(clicks=5, conv=0, impressions=50)))

    def test_no_partner_clicks(self):
        self.assertIsNone(am.partner_finding(metrics(), metrics(clicks=0, conv=0, impressions=0)))


class Helpers(unittest.TestCase):
    def test_brand_campaign_names(self):
        self.assertTrue(am.is_brand_campaign("S - Značka", []))
        self.assertTrue(am.is_brand_campaign("FM-VYH-Brand-Noznicovystan.sk", []))
        self.assertTrue(am.is_brand_campaign("s_conv_tis90_sk_brand", []))
        self.assertTrue(am.is_brand_campaign("SK | Acme | Search", ["acme"]))
        self.assertFalse(am.is_brand_campaign("s_conv_troas_sk_reflektory", ["acme"]))
        self.assertFalse(am.is_brand_campaign("Brandy a whisky", []))

    def test_contains_any(self):
        self.assertTrue(am.contains_any("Bosch vrtačka cena", ["bosch"]))
        self.assertTrue(am.contains_any("svetlloshop reflektory", ["svetlloshop"]))
        self.assertTrue(am.contains_any("merkurylevice", ["merkury levice"]))
        self.assertFalse(am.contains_any("boschova ulica", ["bosch"]))

    def test_automation_unset_is_not_off(self):
        state = am.automation_state({"TEXT_ASSET_AUTOMATION": "OPTED_OUT"})
        self.assertEqual(state, {"text": "vypnuté", "url": "nenastavené"})

    def test_suspicious_url(self):
        self.assertTrue(am.suspicious_url("https://x.sk/kontakt/?gad_source=1"))
        self.assertTrue(am.suspicious_url("https://x.sk/sk/blog/ako-vybrat-ziarovku"))
        self.assertTrue(am.suspicious_url("https://x.sk/obchodné-podmienky"))
        self.assertFalse(am.suspicious_url("https://blog.x.sk/produkt/reflektor"))
        self.assertFalse(am.suspicious_url("https://x.sk/kontaktne-sosovky"))

    def test_loose_traffic_note(self):
        # Prípad z praxe: náklady 1:1, zobrazenia 2:1 v prospech AI Max.
        rows = {am.KEYWORD_SOURCE: metrics(clicks=100, cost=50, impressions=1000),
                "AI_MAX_KEYWORDLESS": metrics(clicks=50, cost=50, impressions=2000)}
        table = am.source_table(rows, 100, 3000)
        self.assertAlmostEqual(next(r for r in table if r["key"] == "AI_MAX_KEYWORDLESS")["impr_share"], 2 / 3)
        note = am.loose_traffic_note(table)
        self.assertIn("2,0× viac zobrazení", note)
        self.assertIn("hlavne nižší preklik", note)   # CTR 2,5 % oproti 10 %, CPC 1 oproti 0,5
        self.assertNotIn("dopyty sú voľnejšie", note)

    def test_same_ctr_cheaper_click_is_not_looser_queries(self):
        """Audit 5. 11. 2026, nález 8: rovnaké CTR 10 %, slová 100, AI Max 50 → bolo „dopyty sú voľnejšie“."""
        rows = {am.KEYWORD_SOURCE: metrics(clicks=100, cost=100, impressions=1000),
                "AI_MAX_KEYWORDLESS": metrics(clicks=100, cost=50, impressions=1000)}
        note = am.loose_traffic_note(am.source_table(rows, 150, 2000))
        self.assertIn("2,0×", note)
        self.assertIn("lacnejší klik pri podobnom preklikovaní", note)
        self.assertNotIn("voľnejšie dopyty sú", note)
        self.assertNotIn("dopyty sú voľnejšie", note)

    def test_loose_traffic_needs_gap_and_clicks(self):
        even = {am.KEYWORD_SOURCE: metrics(clicks=100, cost=50, impressions=1000), "AI_MAX_KEYWORDLESS": metrics(clicks=50, cost=50, impressions=1000)}
        self.assertIsNone(am.loose_traffic_note(am.source_table(even, 100, 2000)))
        few = {am.KEYWORD_SOURCE: metrics(clicks=100, cost=90, impressions=500), "AI_MAX_KEYWORDLESS": metrics(clicks=5, cost=10, impressions=500)}
        self.assertIsNone(am.loose_traffic_note(am.source_table(few, 100, 1000)))
        only_ai = {"AI_MAX_KEYWORDLESS": metrics(clicks=50, cost=50, impressions=2000)}
        self.assertIsNone(am.loose_traffic_note(am.source_table(only_ai, 50, 2000)))

    def test_sources_and_groups(self):
        table = am.source_table({am.KEYWORD_SOURCE: metrics(clicks=200, conv=20), "AI_MAX_KEYWORDLESS": metrics(clicks=100, conv=5, cost=50)}, 300)
        self.assertEqual(table[0]["label"], "Kľúčové slová")
        self.assertAlmostEqual(table[1]["share"], 50 / 300)
        grouped = am.group_rows([{"page": "a", **metrics(clicks=1)}, {"page": "a", **metrics(clicks=2)}], "page")
        self.assertEqual(grouped[0]["clicks"], 3.0)


if __name__ == "__main__":
    unittest.main()

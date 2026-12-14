"""Regresné testy k scripts/launch_check.py (služba v texte, okno histórie, očakávané CPC, kliky za deň).

Modelové prípady sú z účtov 1. 11. 2026. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import launch_check as lc  # noqa: E402


class Service(unittest.TestCase):
    def test_stems_without_diacritics(self):
        self.assertTrue(lc.has_service("Sekčné záhradné brány cena", ["zahrad", "bran"]))
        self.assertTrue(lc.has_service("refurbished notebook", ["bazar", "refurb"]))
        self.assertFalse(lc.has_service("lacné notebooky", ["bazar", "refurb"]))
        # Naša konvencia názvov: slová oddeľuje „_“ aj „-“.
        self.assertTrue(lc.has_service("s_conv_maxconv_sk_jazykove-skoly", ["skol"]))
        self.assertTrue(lc.has_service("s_conv_troas360_sk_reflektory", ["reflektor"]))
        self.assertFalse(lc.has_service("s_conv_troas360_sk_reflektory", ["sk_"]))
        # začiatok slova, nie podreťazec: „obrany“ nie je „brány“
        self.assertFalse(lc.has_service("protivzdušné obrany", ["bran"]))

    def test_brand(self):
        self.assertTrue(lc.is_brand("notebook bazar notebooky", ["notebookbazar"]))
        self.assertFalse(lc.is_brand("použité notebooky", ["notebookbazar"]))


class Window(unittest.TestCase):
    def test_twelve_months_to_last_spend(self):
        # Stará kampaň naposledy míňala 7/2025 → okno 8/2024–7/2025.
        self.assertEqual(lc.history_window(["2025-06-01", "2025-07-01"]), ("2024-08-01", "2025-07-31"))
        self.assertEqual(lc.history_window(["2026-03-01"]), ("2025-04-01", "2026-03-31"))
        self.assertEqual(lc.history_window(["2025-12-01"]), ("2025-01-01", "2025-12-31"))
        self.assertIsNone(lc.history_window([]))


class Budget(unittest.TestCase):
    def test_higher_cpc_wins(self):
        # Stará kampaň 0,94 €, dnešný non-brand 1,36 € → 1,36 €.
        self.assertEqual(lc.expected_cpc(0.94, 1.36)[0], 1.36)
        self.assertEqual(lc.expected_cpc(0.70, None)[0], 0.70)
        self.assertIsNone(lc.expected_cpc(None, None)[0])

    def test_clicks_and_conversions(self):
        p = lc.budget_plan(15, 1.36, 0.0112)
        self.assertAlmostEqual(p["clicks_day"], 11.03, places=2)
        self.assertAlmostEqual(p["conv_month"], 11.03 * 30.4 * 0.0112, places=1)
        self.assertFalse(p["warn"])
        self.assertTrue(lc.budget_plan(5, 1.36, None)["warn"])            # 3,7 klikov denne
        self.assertIsNone(lc.budget_plan(5, 1.36, None)["conv_month"])
        self.assertIsNone(lc.budget_plan(None, 1.36, 0.01))


class Readiness(unittest.TestCase):
    def test_verdict(self):
        self.assertEqual(lc.verdict(["pass", "pass"]), "PRIPRAVENÉ")
        self.assertEqual(lc.verdict(["pass", "unknown"]), "PRIPRAVENÉ S VAROVANÍM")
        self.assertEqual(lc.verdict(["warn", "fail"]), "ZABLOKOVANÉ")

    def test_counting(self):
        actions = [{"name": "Calls from ads", "category": "PHONE_CALL_LEAD", "counted": True, "counting": "MANY_PER_CLICK"},
                   {"name": "Objednávka", "category": "PURCHASE", "counted": True, "counting": "MANY_PER_CLICK"},
                   {"name": "Formulár", "category": "SUBMIT_LEAD_FORM", "counted": False, "counting": "MANY_PER_CLICK"}]
        self.assertEqual(lc.counting_problem(actions), ["Calls from ads"])   # nákup „každá“ je v poriadku



class PageContent(unittest.TestCase):
    FACTS = {"title": "Záhradné brány na mieru | Svetloshop", "h1": ["Záhradné brány"], "tel": True, "form_fields": 0,
             "form_embedded": False, "article": False}

    def test_sluzba_na_stranke_bez_varovania(self):
        warn, text = lc.page_content_note(self.FACTS, ["zahrad", "bran"], False)
        self.assertFalse(warn)
        self.assertIn("služba v title áno, v H1 áno", text)

    def test_sluzba_nie_je_v_title_ani_h1(self):
        warn, _ = lc.page_content_note(self.FACTS, ["rolet"], False)
        self.assertTrue(warn)

    def test_dopyty_bez_formulara_aj_telefonu(self):
        warn, text = lc.page_content_note(self.FACTS | {"tel": False}, ["zahrad"], True)
        self.assertTrue(warn)
        self.assertIn("bez formulára aj telefónu", text)
        # e-shop formulár ani telefón mať nemusí
        self.assertFalse(lc.page_content_note(self.FACTS | {"tel": False}, ["zahrad"], False)[0])

    def test_bez_html_nie_je_nalez(self):
        self.assertEqual(lc.page_content_note(None, ["zahrad"], True), (False, ""))

if __name__ == "__main__":
    unittest.main()


class SoftActionsInBudget(unittest.TestCase):
    """Audit 5. 11. 2026, nález 5: 5 nákupov a 95 košíkov na 1 000 klikov je miera konverzie 0,5 %, nie 10 %."""

    class Ga:
        def search(self, customer_id, query):
            import re
            from types import SimpleNamespace as NS
            frm = re.search(r"FROM (\w+)", query).group(1)
            camp = NS(id=7, name="s_conv_maxconv_sk_skoly", advertising_channel_type=NS(name="SEARCH"),
                      geo_target_type_setting=NS(positive_geo_target_type=NS(name="PRESENCE")))
            if frm == "customer" and "auto_tagging" in query:
                return [NS(customer=NS(descriptive_name="Test", currency_code="EUR", time_zone="Europe/Bratislava",
                                       auto_tagging_enabled=True, manager=False, status=NS(name="ENABLED")))]
            if frm == "campaign" and "geo_target_type_setting" in query:
                return [NS(campaign=camp, metrics=NS(cost_micros=1000e6, clicks=1000, conversions=100.0,
                                                     conversions_value=0.0))]
            if frm == "campaign" and "conversion_action_category" in query and "campaign.id," in query:
                m = lambda c: NS(conversions=c, conversions_value=0.0)  # noqa: E731
                return [NS(campaign=camp, segments=NS(conversion_action_category=NS(name="PURCHASE")), metrics=m(5.0)),
                        NS(campaign=camp, segments=NS(conversion_action_category=NS(name="ADD_TO_CART")), metrics=m(95.0))]
            return []

    def test_budget_uses_purchases_only(self):
        import contextlib
        import io
        from types import SimpleNamespace as NS
        from unittest import mock
        argv = ["launch_check.py", "--customer-id", "1", "--login-customer-id", "2", "--service", "jazykove kurzy",
                "--budget", "20"]
        with mock.patch.object(lc, "build_client", return_value=NS(get_service=lambda name: self.Ga())), \
                mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()) as out:
            lc.main()
        text = out.getvalue()
        self.assertIn("Miera konverzie: 0,50 %", text)
        self.assertIn("bez mäkkých akcií, 95,0 košíkov a pod. sa nerátajú", text)


class DuplicateKeywordSoftActions(unittest.TestCase):
    """Overenie opráv 7. 11. 2026, bod A: to isté slovo v dvoch skupinách, každé 20 košíkov. Párovanie len podľa textu
    odčítalo 40 z prvého riadka a druhý ostal kandidátom s 20 konverziami."""

    @staticmethod
    def ga(purchases_b=0.0):
        from types import SimpleNamespace as NS

        def m(conv=0.0, cost=0.0, clicks=0):
            return NS(conversions=conv, conversions_value=0.0, cost_micros=cost * 1e6, clicks=clicks)

        def kw(group, conv):
            return NS(ad_group_criterion=NS(resource_name=f"customers/1/adGroupCriteria/{group}~77",
                                            keyword=NS(text="jazykove skoly", match_type=NS(name="EXACT"))),
                      segments=NS(conversion_action_category=NS(name="ADD_TO_CART")), metrics=m(conv, 100, 100))

        class Ga:
            def search(self, customer_id, query):
                soft = "conversion_action_category" in query
                if "auto_tagging_enabled" in query:
                    return [NS(customer=NS(descriptive_name="Test", currency_code="EUR", time_zone="Europe/Bratislava",
                                           auto_tagging_enabled=True, manager=False, status=NS(name="ENABLED")))]
                if "campaign.status FROM campaign" in query:
                    return [NS(campaign=NS(id=9, name="s_conv_maxconv_sk_jazykove-skoly", status=NS(name="PAUSED")))]
                if "segments.month" in query:
                    return [NS(campaign=NS(id=9), segments=NS(month="2025-03-01"), metrics=m(40 + purchases_b, 200, 200))]
                if "FROM campaign WHERE campaign.id = 9" in query:
                    if soft:
                        return [NS(segments=NS(conversion_action_category=NS(name="ADD_TO_CART")), metrics=m(40.0))]
                    return [NS(metrics=m(40 + purchases_b, 200, 200))]
                if "FROM keyword_view" in query:
                    if soft:
                        return [kw(1, 20.0), kw(2, 20.0)]
                    return [kw(1, 20.0), kw(2, 20.0 + purchases_b)]
                return []
        return Ga()

    def run_main(self, ga):
        import contextlib
        import io
        from types import SimpleNamespace as NS
        from unittest import mock
        argv = ["launch_check.py", "--customer-id", "1", "--login-customer-id", "2", "--service", "skol"]
        with mock.patch.object(lc, "build_client", return_value=NS(get_service=lambda name: ga)), \
                mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()) as out:
            lc.main()
        return out.getvalue()

    def test_carts_only_in_two_groups_is_no_candidate(self):
        text = self.run_main(self.ga())
        self.assertIn("konverzie 0,0", text)
        self.assertIn("**Kandidáti 1 – slová s konverziou a službou** (0): žiadne.", text)

    def test_purchase_in_one_group_counts_once(self):
        text = self.run_main(self.ga(purchases_b=3.0))
        self.assertIn("**Kandidáti 1 – slová s konverziou a službou** (1): jazykove skoly [EXACT] 3,0.", text)

    def test_merge_keywords(self):
        rows = [{"text": "a", "match": "EXACT", "conv": 1.0, "cost": 5.0, "clicks": 3},
                {"text": "a", "match": "EXACT", "conv": 2.0, "cost": 1.0, "clicks": 1},
                {"text": "a", "match": "PHRASE", "conv": 0.0, "cost": 9.0, "clicks": 4}]
        merged = lc.merge_keywords(rows)
        self.assertEqual([(k["match"], k["conv"], k["cost"]) for k in merged], [("EXACT", 3.0, 6.0), ("PHRASE", 0.0, 9.0)])

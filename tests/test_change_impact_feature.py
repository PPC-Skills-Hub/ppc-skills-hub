"""Regresné testy: vyhodnotenie zapnutia funkcie v scripts/change_impact.py (audit 5. 11. 2026, nález 3).

Archív zapisuje AI Max ako False → True a migrácie Googlom ako prázdne → „AI Max“. Skript ich predtým zahodil
(chcel čísla) a mal len okná 14 dní hneď po zmene. Bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import change_impact as ci  # noqa: E402

DAY = date(2026, 9, 1)


def arch(paka="ai_max", pred="False", po="True", pole="ai_max_setting.enable_ai_max", day=DAY, cid="1"):
    return {"cas": f"{day.isoformat()} 10:00:00", "operacia": "UPDATE", "pole": pole, "paka": paka, "pred": pred,
            "po": po, "jednotka": "", "kampan_id": cid, "kampan": "s_conv_maxconv_sk_test", "kto": "spravca@example.com",
            "cez": "GOOGLE_ADS_API"}


def series(start: date, end: date, learning_conv=0.0, post_conv=2.0, change=DAY, learning=14):
    """Kampaň 1: 10 € a 1 konverzia denne pred zmenou, počas učenia learning_conv, potom post_conv. Kampaň 2 bez zmeny."""
    daily = {"1": {}, "2": {}}
    day = start
    while day <= end:
        conv = 1.0 if day < change else learning_conv if day <= change + timedelta(days=learning) else post_conv
        daily["1"][day] = {"cost": 10.0, "clicks": 20, "conv": conv, "value": conv * 50}
        daily["2"][day] = {"cost": 20.0, "clicks": 40, "conv": 2.0, "value": 100.0}
        day += timedelta(days=1)
    return daily


class Interventions(unittest.TestCase):
    def test_boolean_archive_row_becomes_intervention(self):
        found = ci.interventions([arch()], {"ai_max"}, None)
        self.assertEqual([(i["paka"], i["before"], i["after"]) for i in found], [("ai_max", False, True)])

    def test_default_levers_still_skip_it_and_bundling_is_not_a_switch(self):
        self.assertEqual(ci.interventions([arch()], {"rozpocet", "troas", "tcpa"}, None), [])
        self.assertEqual(ci.interventions([arch(pole="ai_max_setting.bundling_required", pred="", po="REQUIRED")],
                                          {"ai_max"}, None), [])

    def test_google_migration_empty_to_label(self):
        found = ci.interventions([arch(paka="ai_max_migracia", pred="", po="AI Max", pole="aca_migration_date_time")],
                                 {"ai_max_migracia"}, None)
        self.assertEqual((found[0]["before"], found[0]["after"]), (False, True))


class FeatureWindows(unittest.TestCase):
    def setUp(self):
        self.iv = ci.interventions([arch()], {"ai_max"}, None)[0]
        self.index = ci.disturbance_index([arch()])

    def run_(self, today, daily=None, index=None, lag=7):
        daily = daily or series(DAY - timedelta(days=220), today - timedelta(days=1))
        return ci.evaluate_feature(self.iv, daily, {}, index or self.index, today, lag, 26, True)

    def test_window_length_from_conversion_cycles(self):
        self.assertEqual(ci.feature_window(7), 28)
        self.assertEqual(ci.feature_window(21), 63)   # 3 cykly po 21 dňoch sú dlhšie než 4 týždne

    def test_too_early_says_when(self):
        res = self.run_(DAY + timedelta(days=30))
        self.assertIn("vyhodnotenie od 2026-10-14", res["skipped"])   # 1. 9. + 14 dní učenia + 28 dní + 1

    def test_learning_is_excluded_from_post_window(self):
        """Učenie s nulou konverzií nesmie stiahnuť výsledok: po učení 2 konverzie denne oproti 1 = +100 %."""
        res = self.run_(date(2026, 10, 20))
        self.assertNotIn("skipped", res)
        self.assertEqual((res["n"], res["pre"], res["post"]), (28, ["2026-08-04", "2026-08-31"], ["2026-09-16", "2026-10-13"]))
        self.assertAlmostEqual(res["treated"]["delta"]["conv"], 1.0)
        self.assertAlmostEqual(res["control"]["delta"]["conv"], 0.0)
        self.assertIsNone(ci.observed(res, True))   # funkcia nejde do prevodového pomeru

    def test_asset_automation_same_day_is_part_of_change(self):
        rows = [arch(), arch(paka="automatizacia_podkladov", pole="asset_automation_settings", pred="[]", po="[...]")]
        res = self.run_(date(2026, 10, 20), index=ci.disturbance_index(rows))
        self.assertEqual(res["same_day"], [])

    def test_other_change_inside_windows_is_not_evaluated(self):
        rows = [arch(), arch(paka="rozpocet", pole="amount_micros", pred="10", po="12", day=DAY + timedelta(days=20))]
        res = self.run_(date(2026, 10, 20), index=ci.disturbance_index(rows))
        self.assertIn("iný zásah v kampani 2026-09-21", res["skipped"])


class FakeGa:
    def __init__(self, daily):
        self.daily = daily

    def search(self, customer_id, query):
        if "FROM customer" in query:
            return [NS(customer=NS(currency_code="EUR"))]
        if "conversion_action_name" in query:
            return []
        rows = []
        for cid, days in self.daily.items():
            for day, m in days.items():
                rows.append(NS(campaign=NS(id=int(cid), name=f"kampan_{cid}"), segments=NS(date=day.isoformat()),
                               metrics=NS(cost_micros=m["cost"] * 1e6, clicks=m["clicks"], conversions=m["conv"],
                                          conversions_value=m["value"])))
        return rows


class AnalyzeFromArchive(unittest.TestCase):
    def test_archive_row_to_evaluated_feature(self):
        """Celý reťazec: riadok archívu False → True → výber zásahu → okná bez učenia (audit: vracalo prázdny zoznam)."""
        today = date(2026, 10, 20)
        daily = series(DAY - timedelta(days=230), today - timedelta(days=1))
        with mock.patch.object(ci, "read_archive", return_value=[arch()]):
            out = ci.analyze("test", {"customer_id": "1", "metric": "value"}, FakeGa(daily), {"ai_max"}, None, 7, 26,
                             "auto", today)
        res = out["results"][0]
        self.assertTrue(res["feature"])
        self.assertEqual(res["post"][0], "2026-09-16")
        self.assertAlmostEqual(res["treated"]["delta"]["value"], 1.0)
        self.assertEqual(out["observations"], [])
        self.assertIn("zapnutie: AI Max", ci.render(res, out["names"], True, "EUR"))


if __name__ == "__main__":
    unittest.main()

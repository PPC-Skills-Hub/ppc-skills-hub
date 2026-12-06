"""Regresné testy k scripts/bidding_events.py (vylúčenia dát, sezónne úpravy). Bez API a bez zápisov."""

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import bidding_events as be  # noqa: E402
import budget_advisor as ba  # noqa: E402


def series(days: int, value: float, start: date = date(2026, 6, 1)) -> dict[str, float]:
    return {(start + timedelta(days=i)).isoformat(): value for i in range(days)}


class Lag(unittest.TestCase):
    def test_upper_edge_of_bucket_reaching_90_percent(self):
        self.assertEqual(be.lag_days({1: 50, 3: 40, 14: 10}), 3)

    def test_at_least_one_day_and_empty(self):
        self.assertEqual(be.lag_days({0: 100}), 1)
        self.assertEqual(be.lag_days({}), 1)


class Flags(unittest.TestCase):
    def test_weekend_is_not_flagged(self):
        # Nedeľa je stále nízko: bežný priemer by ju hlásil, medián dňa v týždni nie.
        clicks, conv = series(56, 100), series(56, 10)
        for iso in conv:
            if date.fromisoformat(iso).weekday() == 6:
                conv[iso], clicks[iso] = 1, 30
        self.assertEqual(be.flag_days(clicks, conv), [])

    def test_drop_with_normal_clicks(self):
        clicks, conv = series(56, 100), series(56, 10)
        conv["2026-07-06"] = conv["2026-07-07"] = 1
        flags = be.flag_days(clicks, conv)
        self.assertEqual([(f["kind"], f["start"], f["end"]) for f in flags], [("drop", "2026-07-06", "2026-07-07")])

    def test_small_account_zero_run_is_no_evidence(self):
        # Očakávaných 5 konverzií spolu: nulový beh malého účtu nie je dôkaz.
        clicks, conv = series(56, 40), series(56, 2.5)
        conv["2026-07-06"] = conv["2026-07-07"] = 0
        self.assertEqual(be.flag_days(clicks, conv), [])

    def test_single_over_day_is_not_flagged(self):
        # Svetloshop HU 16. 9. 2026: 20 oproti 5 v jeden deň, osamotený deň sám na nález nestačí.
        clicks, conv = series(56, 100), series(56, 5)
        conv["2026-07-06"] = 20
        self.assertEqual(be.flag_days(clicks, conv), [])

    def test_single_extreme_day_is_flagged(self):
        # notebookbazar 26. 8. 2026 pri prechode na serverové meranie: 26,5 konverzie oproti bežným 2–7.
        clicks, conv = series(56, 180), series(56, 4)
        conv["2026-07-06"], clicks["2026-07-06"] = 26.5, 114      # skutočné čísla: kliky boli pod 70 % očakávania
        flags = be.flag_days(clicks, conv)
        self.assertEqual([(f["kind"], f["start"]) for f in flags], [("over", "2026-07-06")])

    def test_extreme_ratio_on_few_conversions_is_not_flagged(self):
        clicks, conv = series(56, 100), series(56, 1)
        conv["2026-07-06"] = 6
        self.assertEqual(be.flag_days(clicks, conv), [])

    def test_over_two_days_in_row(self):
        clicks, conv = series(56, 100), series(56, 5)
        conv["2026-07-06"] = conv["2026-07-07"] = 20
        self.assertEqual([f["kind"] for f in be.flag_days(clicks, conv)], ["over"])

    def test_drop_with_fewer_clicks_is_not_measurement(self):
        clicks, conv = series(56, 100), series(56, 10)
        for iso in ("2026-07-06", "2026-07-07"):
            conv[iso], clicks[iso] = 1, 30
        self.assertEqual(be.flag_days(clicks, conv), [])

    def test_traffic_spike_is_not_flagged(self):
        # Rastúci účet (itpodpora, Klimaservis 09/2026): kliky nad očakávaním nie sú chyba merania.
        clicks, conv = series(56, 100), series(56, 10)
        clicks["2026-07-06"] = 300
        self.assertEqual(be.flag_days(clicks, conv), [])


class ActionGaps(unittest.TestCase):
    def test_gap_on_regular_action(self):
        days = sorted(series(56, 0))
        values = series(56, 6)
        del values["2026-07-06"], values["2026-07-07"]
        flags = be.action_gaps({"Nákup": values}, days)
        self.assertEqual([(f["kind"], f["start"], f["end"]) for f in flags], [("gap", "2026-07-06", "2026-07-07")])

    def test_batched_import_judged_by_week(self):
        # Import raz týždenne: nula väčšinu dní je normálna, hlási sa až slabý týždeň.
        days = sorted(series(56, 0))
        values = {d: 10.0 for d in days if date.fromisoformat(d).weekday() == 0}
        self.assertEqual(be.action_gaps({"Import": values}, days), [])
        values["2026-07-06"] = 0.0
        self.assertEqual([f["kind"] for f in be.action_gaps({"Import": values}, days)], ["batch"])


class Exclusion(unittest.TestCase):
    def test_window_starts_lag_days_before_break(self):
        self.assertEqual(be.exclusion_window(date(2026, 8, 22), date(2026, 9, 14), 3), (date(2026, 8, 19), date(2026, 9, 14)))

    def test_fixed_before_broke(self):
        with self.assertRaises(ValueError):
            be.exclusion_window(date(2026, 8, 22), date(2026, 8, 1), 3)

    def test_scope(self):
        self.assertTrue(be.eligible_for_exclusion("PERFORMANCE_MAX", "MAXIMIZE_CONVERSION_VALUE"))
        self.assertTrue(be.eligible_for_exclusion("SEARCH", "MAXIMIZE_CONVERSIONS"))
        self.assertFalse(be.eligible_for_exclusion("SEARCH", "TARGET_SPEND"))
        self.assertFalse(be.eligible_for_exclusion("SEARCH", "TARGET_IMPRESSION_SHARE"))


class Marks(unittest.TestCase):
    def test_overlap_with_window(self):
        rows = [{"name": "serverové meranie", "start": "2026-08-22", "end": "2026-09-14"},
                {"name": "staré", "start": "2025-01-01", "end": "2025-01-02"}]
        found = ba.overlapping_marks(rows, date(2026, 9, 1), date(2026, 9, 30))
        self.assertEqual([r["name"] for r in found], ["serverové meranie"])


class Season(unittest.TestCase):
    def test_lift_svetloshop_black_friday_2025(self):
        # Svetloshop SK 28. 11. – 1. 12. 2025: 40,6 nákupu z 1 438 klikov oproti 233,5 z 11 806 = +43 %.
        lift = be.event_lift(40.6, 1438, 233.5, 11806)
        self.assertAlmostEqual(lift, 1.4275, places=3)
        result = be.size_adjustment([{"lift": lift, "conv": 40.6}])
        self.assertEqual(result["verdict"], "nastaviť")
        self.assertFalse(result["rough"])
        # Nie modifikátor 1,43 (celý nárast, postup Googlu), ale štart +20 %.
        self.assertEqual((result["start"], result["modifier"]), (0.20, 1.20))

    def test_start_steps(self):
        self.assertEqual(be.size_adjustment([{"lift": 1.15, "conv": 40}])["start"], 0.10)   # 10–20 % → +10 %
        self.assertEqual(be.size_adjustment([{"lift": 1.20, "conv": 40}])["start"], 0.10)   # 20 % presne → +10 %
        self.assertEqual(be.size_adjustment([{"lift": 3.0, "conv": 40}])["modifier"], 1.20)  # aj štvornásobok → +20 %
        self.assertIsNone(be.size_adjustment([{"lift": 1.05, "conv": 40}])["start"])
        self.assertIsNone(be.size_adjustment([{"lift": 0.7, "conv": 40}])["modifier"])       # pokles: nič automaticky

    def test_step_down_when_event_not_comparable(self):
        # iná štruktúra zliav než vlani → štart o stupeň nižšie
        self.assertEqual(be.step_down(0.20), 0.10)
        self.assertIsNone(be.step_down(0.10))
        self.assertIsNone(be.step_down(None))

    def test_under_ten_percent_none(self):
        self.assertEqual(be.size_adjustment([{"lift": 1.09, "conv": 9}])["verdict"], "nerobiť")

    def test_one_small_event_is_rough(self):
        self.assertTrue(be.size_adjustment([{"lift": 1.5, "conv": 12}])["rough"])

    def test_median_of_more_events(self):
        result = be.size_adjustment([{"lift": 1.2, "conv": 40}, {"lift": 1.4, "conv": 40}, {"lift": 2.0, "conv": 40}])
        self.assertAlmostEqual(result["lift"], 1.4)
        self.assertFalse(result["rough"])

    def test_drop_and_empty(self):
        self.assertEqual(be.size_adjustment([{"lift": 0.8, "conv": 34}])["verdict"], "pokles")
        self.assertEqual(be.size_adjustment([{"lift": None, "conv": 0}])["verdict"], "bez dát")

    def test_no_prior_conversions(self):
        self.assertIsNone(be.event_lift(5, 100, 0, 100))

    def test_length(self):
        self.assertEqual(be.event_length_note(date(2026, 11, 27), date(2026, 11, 30))[0], "ok")
        self.assertEqual(be.event_length_note(date(2026, 11, 20), date(2026, 11, 30))[0], "warn")
        self.assertEqual(be.event_length_note(date(2026, 11, 1), date(2026, 11, 30))[0], "no")

    def test_eligibility(self):
        self.assertTrue(be.eligible_for_adjustment("PERFORMANCE_MAX", "MAXIMIZE_CONVERSION_VALUE", False))
        self.assertTrue(be.eligible_for_adjustment("SEARCH", "MAXIMIZE_CONVERSION_VALUE", True))
        self.assertFalse(be.eligible_for_adjustment("SEARCH", "MAXIMIZE_CONVERSION_VALUE", False))
        self.assertFalse(be.eligible_for_adjustment("SEARCH", "TARGET_SPEND", False))


if __name__ == "__main__":
    unittest.main()

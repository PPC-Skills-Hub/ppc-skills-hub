"""Regresné testy k nálezu SPEND_NO_CONV (útrata bez konverzií) v scripts/daily_check.py.

Nález (17. 11. 2026) dáva v dennej kontrole navrch kampane s útratou a nulou konverzií. CONV_DROP
stráži prepad konverzií účtu, nie kampaň, ktorá dlhodobo míňa bez konverzie (Svetloshop SK Demand Gen brány: 220 € za
14 dní, CPA účtu 25 €, 0 konverzií za 60 dní). Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import daily_check as dc  # noqa: E402

TARGET = date(2026, 11, 16)
HISTORY_START = TARGET - timedelta(days=dc.HISTORY_DAYS)


def series(daily_cost: float, daily_conv: float, first: date = HISTORY_START) -> dict:
    """Kampaň s rovnakou útratou a konverziami každý deň od `first` po TARGET."""
    s = {"cost": {}, "clicks": {}, "conversions": {}, "impressions": {}}
    d = first
    while d <= TARGET:
        s["cost"][d] = daily_cost
        s["conversions"][d] = daily_conv
        d += timedelta(days=1)
    return s


def meta(name: str, status: str = "ENABLED", bidding: str = "MAXIMIZE_CONVERSIONS") -> dict:
    return {"name": name, "status": status, "channel": "DEMAND_GEN", "budget": 15.0, "budget_id": 1,
            "shared": False, "bidding": bidding}


def run(per: dict, met: dict, thresholds: dict | None = None) -> list:
    return dc.spend_no_conv_alerts(per, met, TARGET, thresholds or {}, "EUR", history_start=HISTORY_START)


class SpendNoConv(unittest.TestCase):
    def setUp(self):
        # Účet: Search 100 €/deň, 4 konverzie/deň. CPA účtu ~25 € (s kampaňou bez konverzií o niečo vyššie).
        self.per = {1: series(100.0, 4.0)}
        self.meta = {1: meta("s_conv_search")}

    def test_svetloshop_dg_case_high(self):
        # 15,7 €/deň × 14 = 220 € pri CPA ~29 € → ~7,6× → VYSOKÉ
        self.per[2] = series(15.7, 0.0)
        self.meta[2] = meta("dg_conv_maxconv_sk_zahradne-brany")
        alerts = run(self.per, self.meta)
        self.assertEqual([(a.kind, a.severity, a.scope) for a in alerts],
                         [("SPEND_NO_CONV", "VYSOKÉ", "dg_conv_maxconv_sk_zahradne-brany")])
        self.assertNotIn("nová alebo obnovená", alerts[0].message)

    def test_medium_between_3_and_5_cpa(self):
        # 7 €/deň × 14 = 98 € pri CPA ~26,7 € → ~3,7× → STREDNÉ
        self.per[2] = series(7.0, 0.0)
        self.meta[2] = meta("dg_test")
        alerts = run(self.per, self.meta)
        self.assertEqual([a.severity for a in alerts], ["STREDNÉ"])

    def test_below_multiplier_no_alert(self):
        # 4 €/deň × 14 = 56 € < 3 × ~26 € → bez nálezu
        self.per[2] = series(4.0, 0.0)
        self.meta[2] = meta("dg_test")
        self.assertEqual(run(self.per, self.meta), [])

    def test_one_conversion_in_window_no_alert(self):
        self.per[2] = series(15.7, 0.0)
        self.per[2]["conversions"][TARGET - timedelta(days=13)] = 1.0
        self.meta[2] = meta("dg_test")
        self.assertEqual(run(self.per, self.meta), [])

    def test_conversion_just_outside_window_alerts(self):
        self.per[2] = series(15.7, 0.0)
        self.per[2]["conversions"][TARGET - timedelta(days=14)] = 1.0
        self.meta[2] = meta("dg_test")
        self.assertEqual(len(run(self.per, self.meta)), 1)

    def test_absolute_floor(self):
        # Lacný účet: CPA 2 €, kampaň 14 € za 14 dní = 7× CPA, ale pod 20 € → bez nálezu
        per = {1: series(10.0, 5.0), 2: series(1.0, 0.0)}
        met = {1: meta("a"), 2: meta("b")}
        self.assertEqual(run(per, met), [])

    def test_floor_in_account_currency(self):
        # Prah v mene účtu: check_account ho násobí kurzom (HUF 400 → 8 000 HUF); tu ho dostane už prepočítaný.
        per = {1: series(4000.0, 2.0), 2: series(500.0, 0.0)}   # CPA 2 250 HUF, kampaň 7 000 HUF = 3,1× CPA
        met = {1: meta("a"), 2: meta("b")}
        self.assertEqual(len(run(per, met)), 1)                                   # bez prepočtu 20 → nález
        self.assertEqual(run(per, met, {"spend_no_conv_min_abs": 8000.0}), [])   # 8 000 HUF → pod prahom

    def test_unreliable_account_cpa_skipped(self):
        # Účet so 4 konverziami za 30 dní (Klimaservis, OSVETA): CPA účtu nie je merítko
        per = {1: series(10.0, 0.0), 2: series(20.0, 0.0)}
        per[1]["conversions"][TARGET - timedelta(days=20)] = 4.0
        met = {1: meta("a"), 2: meta("b")}
        self.assertEqual(run(per, met), [])

    def test_whole_account_without_conversions_is_conv_drop(self):
        # 14 dní bez konverzií v celom účte = výpadok merania (CONV_DROP), nie nález po kampaniach
        per = {1: series(100.0, 0.0), 2: series(20.0, 0.0)}
        for i in range(15, 30):
            per[1]["conversions"][TARGET - timedelta(days=i)] = 4.0
        met = {1: meta("a"), 2: meta("b")}
        self.assertEqual(run(per, met), [])

    def test_paused_and_awareness_skipped(self):
        self.per[2] = series(15.7, 0.0)
        self.meta[2] = meta("dg_paused", status="PAUSED")
        self.per[3] = series(15.7, 0.0)
        self.meta[3] = meta("vid_reach", bidding="TARGET_CPM")
        self.per[4] = series(15.7, 0.0)
        self.meta[4] = meta("vid_views", bidding="TARGET_CPV")
        self.assertEqual(run(self.per, self.meta), [])

    def test_new_campaign_marked(self):
        first = TARGET - timedelta(days=13)
        self.per[2] = series(15.7, 0.0, first=first)
        self.meta[2] = meta("dg_new")
        alerts = run(self.per, self.meta)
        self.assertEqual(len(alerts), 1)
        self.assertIn("nová alebo obnovená", alerts[0].message)
        self.assertIn("3. 11.", alerts[0].message)

    def test_config_overrides_defaults(self):
        self.per[2] = series(7.0, 0.0)   # ~3,7× CPA
        self.meta[2] = meta("dg_test")
        self.assertEqual(run(self.per, self.meta, {"spend_no_conv_cpa_mult": 5.0}), [])

    def test_threshold_is_absolute_currency_key(self):
        self.assertIn("spend_no_conv_min_abs", dc.ABS_THRESHOLDS)


if __name__ == "__main__":
    unittest.main()

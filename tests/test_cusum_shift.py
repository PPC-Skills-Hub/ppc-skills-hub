"""Regresné testy k detekcii bodu zmeny (scripts/stat_models.py, cusum_shift) a nálezu CONV_SHIFT v dennej kontrole
(22. 10. 2026). Dve akcie, ktoré merajú to isté, sa pri zmene dopytu hýbu spolu; posun ich podielu je zmena v meraní.
Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import random
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import daily_check as dc  # noqa: E402
import stat_models as sm  # noqa: E402

START = date(2026, 8, 1)


def share_days(n_days=56, total=20, share=0.55, shift_at=None, new_share=None, seed=1, demand=None):
    """Denné (deň, A+B, A): `total` nákupov denne (pri `demand` sa mení), podiel A `share`, od `shift_at` `new_share`."""
    rnd = random.Random(seed)
    out = []
    for i in range(n_days):
        n = total if demand is None else demand(i)
        p = new_share if shift_at is not None and i >= shift_at else share
        a = sum(1 for _ in range(n) if rnd.random() < p)
        out.append((START + timedelta(days=i), float(n), float(a)))
    return out


class CusumShift(unittest.TestCase):
    def test_stable_share_no_alarm(self):
        for seed in range(5):
            self.assertIsNone(sm.cusum_shift(share_days(seed=seed), binomial=True))

    def test_demand_swing_without_measurement_change(self):
        # dopyt kolíše 10 → 40 nákupov denne, podiel ostáva: nič nehlásiť
        swing = lambda i: 10 + (i % 14) * 2
        self.assertIsNone(sm.cusum_shift(share_days(demand=swing), binomial=True))

    def test_tag_drop_detected(self):
        r = sm.cusum_shift(share_days(shift_at=40, new_share=0.25), binomial=True)
        self.assertEqual(r["direction"], "down")
        self.assertLessEqual(abs((r["since"] - (START + timedelta(days=40))).days), 3)
        self.assertLess(r["change"], -0.3)

    def test_duplicate_up_detected(self):
        r = sm.cusum_shift(share_days(shift_at=36, new_share=0.8), binomial=True)
        self.assertEqual(r["direction"], "up")
        self.assertGreater(r["change"], 0.2)

    def test_too_short_or_too_little_data(self):
        self.assertIsNone(sm.cusum_shift(share_days(n_days=30), binomial=True))
        self.assertIsNone(sm.cusum_shift(share_days(total=0), binomial=True))

    def test_fresh_shift_needs_min_days(self):
        self.assertIsNone(sm.cusum_shift(share_days(shift_at=53, new_share=0.05), binomial=True))   # 3 dni


class MeasurementShift(unittest.TestCase):
    def actions(self, days, lead=False):
        cat = "SUBMIT_LEAD_FORM" if lead else "PURCHASE"
        return {"Objednávka - G Ads": {"cat": cat, "days": {d: a for d, _, a in days}},
                "Purchase - GA4": {"cat": cat, "days": {d: n - a for d, n, a in days}},
                "Košík": {"cat": "ADD_TO_CART", "days": {d: 50.0 for d, _, _ in days}}}

    def test_pair_of_purchases(self):
        days = share_days(shift_at=40, new_share=0.25)
        r = dc.measurement_shift(self.actions(days), days[0][0], days[-1][0])
        self.assertEqual((r["group"], r["a"], r["b"], r["direction"]), ("nákupy", "Objednávka - G Ads", "Purchase - GA4", "down"))

    def test_lead_pair(self):
        days = share_days(shift_at=40, new_share=0.85)
        self.assertEqual(dc.measurement_shift(self.actions(days, lead=True), days[0][0], days[-1][0])["group"], "dopyty")

    def test_single_measurement_is_skipped(self):
        days = share_days()
        acts = self.actions(days)
        del acts["Purchase - GA4"]
        self.assertIsNone(dc.measurement_shift(acts, days[0][0], days[-1][0]))


if __name__ == "__main__":
    unittest.main()

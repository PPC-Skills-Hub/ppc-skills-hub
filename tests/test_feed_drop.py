"""Regresné testy ku kontrole výpadku produktov (FEED_DROP) v scripts/daily_check.py.

Prípad, ktorý ju vyvolal (16. 10. 2026): kolegovi 3 dni nebežal Shopping kvôli chybe v Merchant Center
a denná kontrola to nehlásila. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import daily_check as dc  # noqa: E402

TH = {"feed_drop_pct": 20, "feed_drop_min_products": 10}


def products(ok: int, bad: int = 0, reason: str = "Out of stock", start: int = 0) -> dict:
    """ok produktov, ktoré môžu bežať (p0…), a bad produktov s dôvodom (za nimi)."""
    out = {f"p{i}": {"ok": True, "reason": None} for i in range(start, start + ok)}
    out.update({f"p{i}": {"ok": False, "reason": reason} for i in range(start + ok, start + ok + bad)})
    return out


def history(days: dict[str, int]) -> dict:
    """{deň: počet produktov, ktoré mohli bežať} -> história v tvare feed-stav.json (p0…pN-1)."""
    return {d: {"eligible": [f"p{i}" for i in range(n)], "total": n} for d, n in days.items()}


DAYS = {f"2026-10-{d:02d}": 100 for d in range(8, 16)}   # 8 dní po 100 produktov


class FeedDrop(unittest.TestCase):
    def test_no_history_collects_baseline(self):
        alert, info = dc.evaluate_feed({}, "2026-10-16", products(100), TH)
        self.assertIsNone(alert)
        self.assertIsNone(info["baseline"])

    def test_stable_feed_no_alert(self):
        alert, info = dc.evaluate_feed(history(DAYS), "2026-10-16", products(95, 5), TH)
        self.assertIsNone(alert)
        self.assertEqual(info["baseline"], 100)

    def test_full_outage_is_critical(self):
        # Celý feed zmizol (rows = 0): všetko „zmizlo z Merchant Center“.
        alert, _ = dc.evaluate_feed(history(DAYS), "2026-10-16", {}, TH)
        self.assertEqual(alert.severity, "KRITICKÉ")
        self.assertEqual(alert.kind, "FEED_DROP")
        self.assertIn(dc.GONE_FROM_MC, alert.message)
        self.assertIn("100", alert.message)

    def test_partial_outage_is_high(self):
        alert, _ = dc.evaluate_feed(history(DAYS), "2026-10-16",
                                    products(70, 30, "Product page unavailable"), TH)
        self.assertEqual(alert.severity, "VYSOKÉ")
        self.assertIn("Product page unavailable: 30", alert.message)

    def test_outage_keeps_alerting_on_following_days(self):
        # Druhý a tretí deň výpadku: medián 7 dní je stále ~100, takže alert trvá (porovnanie len so
        # včerajškom by ho na druhý deň stratilo — presne prípad 3-dňového výpadku).
        days = dict(DAYS)
        days["2026-10-16"] = 0
        days["2026-10-17"] = 0
        alert, _ = dc.evaluate_feed(history(days), "2026-10-18", {}, TH)
        self.assertEqual(alert.severity, "KRITICKÉ")
        self.assertIn("2026-10-15", alert.message)   # porovnáva s posledným normálnym dňom

    def test_paused_campaign_is_medium(self):
        # Produkty sú v poriadku, len nie sú v žiadnej bežiacej kampani (pozastavený Shopping).
        alert, _ = dc.evaluate_feed(history(DAYS), "2026-10-16",
                                    products(0, 100, dc.NOT_IN_CAMPAIGN), TH)
        self.assertEqual(alert.severity, "STREDNÉ")
        self.assertIn("nie sú v žiadnej bežiacej kampani", alert.message)

    def test_small_absolute_drop_ignored(self):
        # Malý katalóg: -40 %, ale len 4 kusy — pod absolútnym prahom.
        days = {d: 10 for d in DAYS}
        alert, _ = dc.evaluate_feed(history(days), "2026-10-16", products(6, 4), TH)
        self.assertIsNone(alert)

    def test_snapshot_keeps_last_days(self):
        h = history(DAYS)
        new = dc.record_feed_snapshot(h, "2026-10-16", products(3, 2))
        self.assertEqual(len(new), dc.FEED_HISTORY_DAYS)
        self.assertNotIn("2026-10-08", new)
        self.assertEqual(new["2026-10-16"], {"eligible": ["p0", "p1", "p2"], "total": 5})


if __name__ == "__main__":
    unittest.main()

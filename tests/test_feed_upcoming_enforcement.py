"""Regresné testy k scripts/feed_audit.py, sekcia B6 „Budúce vynútenie“ (1. 12. 2026).

Varovanie image_too_small_for_high_resolution je dnes NOT_IMPACTED, preto ho sekcie B a B2 medzi ⛔ neukázali.
Od 31. 1. 2027 Google vyžaduje obrázok aspoň 500 × 500 px. Svetloshop SK: 84 produktov, 8 % nákladov Shoppingu a PMax.
Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import feed_audit as fa  # noqa: E402


def issue(offers, in_stock=()):
    return {"offers": set(offers), "in_stock": set(in_stock), "ctx": set(), "desc": "", "countries": set()}


class UpcomingEnforcement(unittest.TestCase):
    def test_share_and_order(self):
        agg = {"image_too_small_for_high_resolution": issue({"a", "b", "c"}, {"a"}),
               "low_image_quality": issue({"d"})}
        perf = {"a": {"cost": 10.0, "clicks": 5, "title": "A"}, "b": {"cost": 90.0, "clicks": 20, "title": "B"},
                "x": {"cost": 900.0, "clicks": 75, "title": "X"}}
        out = fa.upcoming_enforcement(agg, perf, "2026-12-01")
        self.assertEqual(len(out), 1)                                  # low_image_quality nie je ohlásené vynútenie
        u = out[0]
        self.assertEqual((u["products"], u["in_stock"]), (3, 1))
        self.assertAlmostEqual(u["cost"], 100.0)
        self.assertAlmostEqual(u["cost"] / u["total_cost"], 0.1)
        self.assertEqual([r["offer"] for r in u["top"]], ["b", "a"])  # najdrahší navrchu, bez nákladov nevypisuje
        self.assertEqual(u["days_left"], 61)

    def test_without_ads(self):
        u = fa.upcoming_enforcement({"image_too_small_for_high_resolution": issue({"a"})}, {}, "2026-12-01")[0]
        self.assertEqual((u["cost"], u["top"]), (0, []))

    def test_no_issue(self):
        self.assertEqual(fa.upcoming_enforcement({}, {}, "2026-12-01"), [])


if __name__ == "__main__":
    unittest.main()

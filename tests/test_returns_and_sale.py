"""Vratky v bode zvratu a zľava pri akcii (15. 12. 2026). Bez API."""
import contextlib
import io
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import change_impact as ci  # noqa: E402
import promo_readiness as pr  # noqa: E402
import recommendations_review as rr  # noqa: E402


class Returns(unittest.TestCase):
    def test_breakeven_rises_with_returns(self):
        base = ci.margin_setup({"margin": 0.4, "value_vat": 1.23})
        back = ci.margin_setup({"margin": 0.4, "value_vat": 1.23, "returns": 0.1})
        self.assertAlmostEqual(ci.breakeven_roas(base["margin"], base["vat"]), 3.075)
        self.assertAlmostEqual(ci.breakeven_roas(back["margin"], back["vat"]), 3.4167, places=3)
        self.assertEqual(back["vat_rate"], 1.23)

    def test_without_returns_nothing_changes(self):
        self.assertEqual(ci.margin_setup({"margin": 0.4, "value_vat": 1.23})["vat"], 1.23)
        self.assertEqual(ci.value_divisor({}), 1.0)

    def test_percent_share_switch_and_limits(self):
        self.assertAlmostEqual(ci.returns_share(10), 0.1)
        self.assertAlmostEqual(ci.returns_share(0.1), 0.1)
        self.assertAlmostEqual(ci.margin_setup({"margin": 0.4, "returns": 0.1}, returns=20)["returns"], 0.2)
        for bad in (-0.1, 99):
            with self.assertRaises(ValueError):
                ci.returns_share(bad)

    def test_switch_is_always_percent(self):
        half = ci.margin_setup({"margin": 0.4}, returns=0.5)              # --returns 0.5 = pol percenta, nie polovica
        self.assertAlmostEqual(half["returns"], 0.005)
        self.assertAlmostEqual(ci.breakeven_roas(half["margin"], half["vat"]), 2.5126, places=3)
        self.assertEqual(ci.returns_text(half), ", vratky a storná 0,5 %")
        self.assertEqual(ci.margin_setup({"margin": 0.4, "returns": 0.1}, returns=0)["returns"], 0)
        for bad in (-1, 95, 150):
            with self.assertRaises(ValueError):
                ci.margin_setup({"margin": 0.4}, returns=bad)

    def test_profit_counts_only_kept_orders(self):
        m = ci.margin_setup({"margin": 0.5, "returns": 0.2})
        self.assertAlmostEqual(ci.profit_after_ads(1000, 100, m["margin"], m["vat"]), 300)      # 800 × 50 % − 100

    def test_header_names_vat_rate_and_returns(self):
        text = ci.margin_header(ci.margin_setup({"margin": 0.4, "value_vat": 1.23, "returns": 0.1}))
        self.assertIn("s DPH 1,23", text)
        self.assertIn("vratky a storná 10 %", text)
        self.assertIn("342 %", text)
        self.assertIn("nie sú zadané", ci.margin_header(ci.margin_setup({"margin": 0.4})))

    def test_recommendations_use_the_same_breakeven(self):
        self.assertAlmostEqual(rr.account_breakeven({"margin": 0.5, "returns": 0.2}), 2.5)


class Sale(unittest.TestCase):
    def test_example(self):
        s = pr.sale_math(0.40, 0.25)                       # marža 40 %, zľava 25 % → 20 %, bod zvratu 500 %
        self.assertAlmostEqual(s["margin"], 0.20)
        self.assertAlmostEqual(s["breakeven"], 5.0)
        self.assertAlmostEqual(s["keep"], 0.75)
        self.assertAlmostEqual(s["more"], 5 / 3)           # 0,40 ÷ 0,15 − 1

    def test_margin_from_client(self):
        s = pr.sale_math(0.40, 0.25, sale_margin=0.25)     # časť zľavy hradí dodávateľ
        self.assertAlmostEqual(s["breakeven"], 4.0)

    def test_part_of_assortment(self):
        s = pr.sale_math(0.40, 0.25, share=0.5)
        self.assertAlmostEqual(s["keep"], 0.875)
        self.assertAlmostEqual(s["margin"], (0.40 - 0.125) / 0.875)

    def test_discount_eats_margin(self):
        s = pr.sale_math(0.20, 0.25)
        self.assertIsNone(s["breakeven"])
        self.assertIsNone(s["more"])
        self.assertIn("nezarába", pr.sale_verdict(6.0, 4.0, s))

    def test_vat_and_returns_raise_sale_breakeven(self):
        self.assertAlmostEqual(pr.sale_math(0.40, 0.25, divisor=1.23)["breakeven"], 6.15)

    def test_verdicts(self):
        s = pr.sale_math(0.40, 0.25, sale_margin=0.25)     # bod zvratu 400 %
        self.assertIn("zvýšiť aspoň na 400 %", pr.sale_verdict(6.0, 3.5, s))
        self.assertIn("neznižovať", pr.sale_verdict(5.22, 5.0, s))          # odhad 392 %
        self.assertIn("cieľ nechať", pr.sale_verdict(6.08, 4.0, s))         # odhad 456 %
        self.assertIn("najviac na 400 %", pr.sale_verdict(6.0, 5.0, s))     # odhad 450 % pod cieľom 500 %
        self.assertIn("bez cieľa", pr.sale_verdict(6.0, None, s))

    def day(self, yday, rows, camps=None):
        """Výpis fázy den; rows: koniec okna → {kampaň: (náklady, hodnota)}."""
        asked, out = [], io.StringIO()

        def fetch(ga, cid, start, end):
            asked.append(end)
            return rows
        minfo = ci.margin_setup({"margin": 0.4})
        with mock.patch.object(pr, "fetch_roas", fetch), contextlib.redirect_stdout(out):
            pr.print_sale_day(None, "1", camps or {"1": "nasa"}, minfo, pr.sale_math(0.4, 0.25), 1.0,
                              date(2026, 11, 27), date(2026, 11, 30), yday)
        return asked, out.getvalue()

    def test_day_keeps_client_campaigns_and_sale_window(self):
        asked, text = self.day(date(2026, 12, 5), {"1": (100.0, 600.0), "9": (500.0, 100.0)})
        self.assertEqual(asked, [date(2026, 11, 30), date(2026, 11, 30)])       # dni po akcii sa nerátajú
        self.assertIn("nasa", text)
        self.assertNotIn("| 9 |", text)
        self.assertNotIn("Spolu**", text)

    def test_day_without_fresh_days_and_total(self):
        asked, text = self.day(date(2026, 11, 30), {"1": (100.0, 600.0), "2": (100.0, 200.0)}, {"1": "a", "2": "b"})
        self.assertEqual(asked, [date(2026, 11, 30), date(2026, 11, 27)])
        self.assertIn("| **Spolu** |", text)
        self.assertIn("400,0 %", text)
        asked, text = self.day(date(2026, 11, 28), {"1": (100.0, 600.0)})
        self.assertEqual(asked, [date(2026, 11, 28)])                           # 3 dni ešte neubehli
        self.assertIn("zatiaľ niet", text)

    def test_summary_text(self):
        text = pr.sale_summary(ci.margin_setup({"margin": 0.4}), pr.sale_math(0.4, 0.25), 1.0)
        self.assertIn("40 % → **20 %**", text)
        self.assertIn("167 % viac objednávok", text)


if __name__ == "__main__":
    unittest.main()

"""Regresné testy k cieľom skupín v scripts/product_bucketing.py (21. 10. 2026).

1. Bod zvratu s DPH v hodnote: notebookbazar marža 60 %, hodnoty s DPH 23 % → 205 %, nie 167 %.
2. Skupina pod 50 konverziami mesačne: Max. hodnota konverzií bez cieľa, cieľ len „neskôr“.
3. Cena cieľa v zisku: PLATINUM s cieľom 0,9× pod dosiahnutým ROAS → o koľko musí narásť útrata.
Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import product_bucketing as pb  # noqa: E402


class BreakEven(unittest.TestCase):
    def test_vat_in_value(self):
        self.assertAlmostEqual(pb.break_even_roas(60, 1.23), 2.05)
        self.assertAlmostEqual(pb.break_even_roas(60), 100 / 60)
        self.assertIsNone(pb.break_even_roas(None, 1.23))

    def test_account_vat_from_daily_check_config(self):
        # Dočasná konfigurácia: test nezávisí od účtov, ktoré má používateľ v daily-check-config.json.
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "daily-check-config.json"
            config.write_text(json.dumps({"accounts": [{"client": "eshop", "value_vat": 1.23},
                                                       {"client": "leadgen"}]}), encoding="utf-8")
            with mock.patch.object(pb, "DAILY_CHECK_CONFIG", str(config)):
                self.assertEqual(pb.account_vat("eshop"), 1.23)
                self.assertIsNone(pb.account_vat("leadgen"))
                self.assertIsNone(pb.account_vat(None))


class Strategy(unittest.TestCase):
    def test_low_volume_bucket_runs_without_target(self):
        x = pb.bucket_target("GOLD", 6.0, 20.0, 5.0, None)
        self.assertEqual(x["strategy"], "MAX_VALUE")
        self.assertIsNone(x["troas"])
        self.assertAlmostEqual(x["troas_later"], 5.0)
        self.assertIn("až od 50 konv./mes.", pb.target_text(x))

    def test_enough_volume_gets_target(self):
        x = pb.bucket_target("SILVER", 5.0, 60.0, 5.0, None)
        self.assertEqual(x["strategy"], "tROAS")
        self.assertAlmostEqual(x["troas"], 6.0)                      # 1,2× cieľa obchodu

    def test_no_store_target(self):
        x = pb.bucket_target("PLATINUM", 8.0, 80.0, None, None)
        self.assertEqual(x["strategy"], "MAX_VALUE")
        self.assertIsNone(x["troas_later"])


class ProfitPrice(unittest.TestCase):
    def test_platinum_cut_needs_spend_growth(self):
        # PLATINUM dosahuje 8,0; cieľ 0,9 × 5,0 = 4,5; marža 40 %, bez DPH: (3,2 − 1) ÷ (1,8 − 1) − 1 = +175 %
        x = pb.bucket_target("PLATINUM", 8.0, 80.0, 5.0, 40)
        self.assertAlmostEqual(x["troas"], 4.5)
        self.assertAlmostEqual(x["needed_growth"], 1.75)
        self.assertIn("útrata +175 %", pb.target_text(x))

    def test_target_above_actual_allows_lower_spend(self):
        x = pb.bucket_target("SILVER", 4.0, 60.0, 5.0, 40)          # cieľ 6,0 nad dosiahnutými 4,0
        self.assertLess(x["needed_growth"], 0)
        self.assertIn("smie klesnúť", pb.target_text(x))

    def test_target_raised_to_break_even(self):
        # notebookbazar: cieľ obchodu 2,0 × 0,9 = 1,8 by bol pod bodom zvratu 2,05
        x = pb.bucket_target("PLATINUM", 6.0, 80.0, 2.0, 60, 1.23)
        self.assertAlmostEqual(x["troas"], 2.05)
        self.assertTrue(x["raised_to_break_even"])
        self.assertIn("zdvihnuté na bod zvratu", pb.target_text(x))

    def test_without_margin_shows_zero_margin(self):
        x = pb.bucket_target("PLATINUM", 8.0, 80.0, 5.0, None, 1.23)
        self.assertIsNone(x["needed_growth"])
        self.assertIn("na nule pri marži 27 %", pb.target_text(x))   # 1,23 ÷ 4,5


if __name__ == "__main__":
    unittest.main()

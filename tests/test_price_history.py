"""Regresné testy histórie cien (scripts/price_history.py, 31. 10. 2026).

Zápis len zmien (východisko, zmena našej ceny, zmiznutý produkt, prah benchmarku) a súhrn obdobia (hladina vážená
nákladmi, dočasná akcia, pozícia oproti trhu, začiatok histórie). Od 21. 11. 2026 trh cez medián okna: denné
kmitanie benchmarku nie je zmena, posun úrovne áno. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import price_history as ph  # noqa: E402

MC = "100000002"
A, B, C = (ph.key_of(MC, "SK", i) for i in ("PAR_A", "PAR_B", "PAR_C"))


def info(item, price, title="Reflektor"):
    return {"item_id": item, "price": price, "currency": "EUR", "title": title}


def apply(rows, day, own, market):
    """Jeden denný snímok: pridá riadky do histórie ako cmd_snapshot."""
    new = ph.diff(ph.last_values(rows), own, market, day)
    return rows + new, new


class DiffTest(unittest.TestCase):
    def test_baseline_then_only_changes(self):
        rows, new = apply([], "2026-11-01", {A: info("PAR_A", 100.0), B: info("PAR_B", 50.0)},
                          {A: info("PAR_A", 110.0)})
        self.assertEqual(len(new), 3)
        self.assertTrue(all(r["pred"] == "" for r in new))
        rows, new = apply(rows, "2026-11-02", {A: info("PAR_A", 100.0), B: info("PAR_B", 45.0)},
                          {A: info("PAR_A", 110.5)})          # benchmark +0,45 %: šum, nezapisuje sa
        self.assertEqual([(r["item_id"], r["zdroj"], r["pred"], r["po"]) for r in new],
                         [("PAR_B", "nasa", "50.00", "45.00")])

    def test_product_gone_and_back_market_gap_ignored(self):
        rows, _ = apply([], "2026-11-01", {A: info("PAR_A", 100.0)}, {A: info("PAR_A", 110.0)})
        rows, new = apply(rows, "2026-11-02", {}, {})       # produkt zmizol, benchmark v ten deň chýba
        self.assertEqual([(r["zdroj"], r["po"]) for r in new], [("nasa", "")])
        rows, new = apply(rows, "2026-11-03", {A: info("PAR_A", 95.0)}, {A: info("PAR_A", 104.5)})
        self.assertEqual([(r["zdroj"], r["pred"], r["po"]) for r in new],
                         [("nasa", "", "95.00"), ("trh", "110.00", "104.50")])

    def test_key_includes_merchant_center(self):
        # Ten istý item_id v dvoch Merchant Center (jeden klient, dva e-shopy)
        other = ph.key_of("1000665537", "SK", "PAR_A")
        rows, new = apply([], "2026-11-01", {A: info("PAR_A", 100.0), other: info("PAR_A", 120.0)}, {})
        self.assertEqual(len(new), 2)
        self.assertEqual(len(ph.last_values(rows)), 2)


class SummarizeTest(unittest.TestCase):
    def setUp(self):
        rows, _ = apply([], "2026-11-01", {A: info("PAR_A", 100.0, "Reflektor A"), B: info("PAR_B", 50.0),
                                           C: info("PAR_C", 20.0)},
                        {A: info("PAR_A", 100.0), B: info("PAR_B", 50.0)})
        rows, _ = apply(rows, "2026-11-05", {A: info("PAR_A", 100.0), B: info("PAR_B", 50.0), C: info("PAR_C", 15.0)},
                        {A: info("PAR_A", 100.0), B: info("PAR_B", 50.0)})       # akcia na C
        rows, _ = apply(rows, "2026-11-08", {A: info("PAR_A", 100.0), B: info("PAR_B", 50.0), C: info("PAR_C", 20.0)},
                        {A: info("PAR_A", 100.0), B: info("PAR_B", 50.0)})       # C späť
        # názov sa berie z posledného záznamu (premenovaný produkt má aktuálny názov)
        rows, _ = apply(rows, "2026-11-10", {A: info("PAR_A", 110.0, "Reflektor A"), B: info("PAR_B", 50.0),
                                             C: info("PAR_C", 20.0)},
                        {A: info("PAR_A", 100.0), B: info("PAR_B", 45.0)})       # A zdražel, trh pri B zlacnel
        self.rows = rows
        self.weights = {(MC, "par_a"): 300.0, (MC, "par_b"): 100.0, (MC, "par_c"): 0.0}

    def test_levels_weighted_by_cost(self):
        s = ph.summarize(self.rows, "2026-11-01", "2026-11-30", self.weights)
        self.assertEqual((s["nasa"]["changed"], s["nasa"]["up"], s["nasa"]["temporary"]), (1, 1, 1))
        self.assertAlmostEqual(s["nasa"]["level"], 0.075)           # (300 × 10 % + 100 × 0 %) / 400
        self.assertAlmostEqual(s["nasa"]["cost_share_changed"], 0.75)
        self.assertAlmostEqual(s["trh"]["level"], -0.025)           # (300 × 0 % + 100 × −10 %) / 400
        self.assertAlmostEqual(s["trh"]["coverage"], 1.0)
        before, after = s["position"]
        self.assertAlmostEqual(before, 0.0)
        self.assertAlmostEqual(after, (300 * 0.10 + 100 * (50 / 45 - 1)) / 400)
        self.assertEqual(s["top"][0]["title"], "Reflektor A")
        self.assertEqual((s["top"][0]["nasa_pred"], s["top"][0]["nasa_po"]), (100.0, 110.0))

    def test_window_before_change_sees_nothing(self):
        s = ph.summarize(self.rows, "2026-11-08", "2026-11-09", self.weights)
        self.assertEqual(s["nasa"]["changed"], 0)
        self.assertEqual(s["nasa"]["temporary"], 0)

    def test_no_weights_falls_back_to_plain_mean(self):
        s = ph.summarize(self.rows, "2026-11-01", "2026-11-30", {})
        self.assertAlmostEqual(s["nasa"]["level"], 0.10 / 3)

    def test_lines_and_history_start(self):
        s = ph.summarize(self.rows, "2026-10-01", "2026-11-30", self.weights)
        s["requested_from"] = "2026-10-01"
        text = " ".join(ph.summary_lines(s))
        self.assertIn("zmenilo sa 1 z 3 produktov (75 % nákladov, 1 hore), cenová hladina vážená nákladmi +7,5 %", text)
        self.assertIn("dočasná zmena (akcia, na konci späť): 1", text)
        self.assertIn("Naša cena oproti trhu (produkty s benchmarkom): +0,0 % →", text)
        self.assertIn("História cien začína 2026-11-01", text)

    def test_history_after_period_says_so(self):
        s = ph.summarize(self.rows, "2026-10-01", "2026-10-27", self.weights)
        self.assertEqual(ph.summary_lines(s), ["História cien začína 2026-11-01, obdobie do 2026-10-27 ešte nepokrýva."])

    def test_empty_history(self):
        self.assertEqual(ph.summary_lines(ph.summarize([], "2026-11-01", "2026-11-30", {})),
                         ["História cien pre klienta zatiaľ nie je (operations/ceny/)."])


class OwnMerchantTest(unittest.TestCase):
    """Účet vidí aj produkty iného prepojeného Merchant Center (iný trh); ukladá a hodnotí sa len vlastné."""
    OTHER = "999"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "k.csv"
        ph.append_rows(self.path, ph.diff({}, {A: info("PAR_A", 10), (self.OTHER, "SK", "x"): info("X", 100)}, {}, "2026-12-01"))

    def snapshot(self, merchant_id, own):
        account = {"client": "k", "customer_id": "1", "merchant_id": merchant_id}
        with mock.patch.object(ph, "load_accounts", lambda c=None: [account]), mock.patch.object(ph, "google_ads", lambda a: None), \
             mock.patch.object(ph, "fetch_own", lambda ga, cid: own), mock.patch.object(ph, "history_path", lambda c: self.path), \
             mock.patch.dict(sys.modules, {"merchant_api": None}), contextlib.redirect_stdout(io.StringIO()) as out:
            ph.cmd_snapshot(SimpleNamespace(client="k", quiet=False))
        return ph.load_rows(self.path)[2:], out.getvalue()

    def test_foreign_feed_is_skipped_without_gone_rows(self):
        own = {A: info("PAR_A", 12), (self.OTHER, "SK", "x"): info("X", 101)}
        rows, _ = self.snapshot(MC, own)
        self.assertEqual([(r["mc"], r["po"]) for r in rows], [(MC, "12.00")])

    def test_without_id_or_with_wrong_id_everything_stays(self):
        own = {A: info("PAR_A", 12), (self.OTHER, "SK", "x"): info("X", 101)}
        self.assertEqual(len(self.snapshot("", own)[0]), 2)
        rows, text = self.snapshot("123", {A: info("PAR_A", 13)})
        self.assertIn("over konfiguráciu", text)
        self.assertIn("13.00", [r["po"] for r in rows])

    def test_report_rows(self):
        rows = ph.load_rows(self.path)
        self.assertEqual({r["mc"] for r in ph.only_own(rows, {"merchant_id": MC})}, {MC})
        self.assertEqual(len(ph.only_own(rows, {"merchant_id": MC, "price_merchant_ids": [MC, self.OTHER]})), 2)
        self.assertEqual(len(ph.only_own(rows, {})), 2)


class MarketNoiseTest(unittest.TestCase):
    """Benchmark trhu denne kmitá okolo stabilnej úrovne; kmitanie nie je zmena trhu."""

    def build(self, market_a):
        rows = []
        for i, m in enumerate(market_a):
            rows, _ = apply(rows, f"2026-11-{i + 1:02d}", {A: info("PAR_A", 100.0)}, {A: info("PAR_A", m)})
        return rows

    def test_daily_noise_is_not_a_change(self):
        # posledný deň náhodou o 9 % nižšie; bodové porovnanie by hlásilo zmenu trhu
        rows = self.build([100, 104, 97, 103, 96, 102, 99, 101, 95, 104, 98, 103, 97, 91])
        s = ph.summarize(rows, "2026-11-01", "2026-11-14", {})
        self.assertEqual(s["market_window"], 7)
        self.assertEqual(s["trh"]["changed"], 0)
        self.assertLess(abs(s["trh"]["level"]), 0.03)
        self.assertEqual(s["top"], [])
        self.assertIn("v pásme denného šumu benchmarku", " ".join(ph.summary_lines(s)))

    def test_level_shift_is_a_change(self):
        rows = self.build([100, 104, 97, 103, 96, 102, 99, 91, 88, 93, 89, 92, 90, 87])
        s = ph.summarize(rows, "2026-11-01", "2026-11-14", {})
        self.assertEqual(s["trh"]["changed"], 1)
        self.assertAlmostEqual(s["trh"]["level"], 90 / 100 - 1)       # medián 1.–7. 11. = 100, 8.–14. = 90
        self.assertNotIn("pásme denného šumu", " ".join(ph.summary_lines(s)))
        self.assertEqual((s["top"][0]["trh_pred"], s["top"][0]["trh_po"]), (100, 90))

    def test_gap_days_carry_last_value(self):
        rows, _ = apply([], "2026-11-01", {A: info("PAR_A", 100.0)}, {A: info("PAR_A", 100.0)})
        rows, _ = apply(rows, "2026-11-05", {A: info("PAR_A", 100.0)}, {A: info("PAR_A", 120.0)})
        self.assertEqual(ph.market_window(rows, "2026-11-01", "2026-11-07")[A], 100.0)   # 4× 100, 3× 120
        self.assertEqual(ph.market_window(rows, "2026-11-04", "2026-11-10")[A], 120.0)   # 1× 100, 6× 120
        self.assertEqual(ph.market_window(rows, "2026-10-25", "2026-11-02")[A], 100.0)   # pred históriou nič

    def test_short_period_window(self):
        self.assertEqual(ph.window_days("2026-11-08", "2026-11-09"), 1)
        self.assertEqual(ph.window_days("2026-11-20", "2026-11-29"), 5)


if __name__ == "__main__":
    unittest.main()

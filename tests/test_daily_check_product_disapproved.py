"""Regresné testy k PRODUCT_DISAPPROVED v scripts/daily_check.py (3. 12. 2026). Prípady z účtov v deň zavedenia: Svetloshop SK sieťovina „Product page
unavailable“ a Lumex Lumina „Promotional overlay“ pod prahom FEED_DROP; notebookbazar a notebookbazarcz zamietnuté predané
kusy bez klikov (šum). Bez API a bez zápisov."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import daily_check as dc  # noqa: E402

TH = {}   # predvolené prahy: 10 % VYSOKÉ, 1 % alebo 20 € STREDNÉ


def prod(item, codes, ok=False, title=""):
    return {"ok": ok, "reason": None, "item_id": item, "title": title or item, "mc": "1",
            "codes": [(c, c.replace("_", " ")) for c in codes], "regions": ["SK"]}


class Codes(unittest.TestCase):
    def test_skip_not_in_campaign_and_stock(self):
        self.assertEqual(dc.disapproval_codes(prod("a", ["landing_page_error", "not_eligible_in_any_campaign"])), [])
        self.assertEqual(dc.disapproval_codes(prod("a", ["not_eligible_out_of_stock"])), [])
        self.assertEqual(dc.disapproval_codes(prod("a", ["landing_page_error"], ok=True)), [])
        self.assertEqual([c for c, _ in dc.disapproval_codes(
            prod("a", ["landing_page_error", "preemptive_item_disapproval_price_untrusted"]))],
            ["landing_page_error", "preemptive_item_disapproval_price_untrusted"])

    def test_since_carries_over(self):
        products = {"k1": prod("A1", ["landing_page_error"]), "k2": prod("A2", ["image_unwanted_overlays"])}
        prev = {"k1": {"since": "2026-11-30"}}
        state = dc.update_disapprovals(prev, "2026-12-03", products)
        self.assertEqual(state["k1"]["since"], "2026-11-30")
        self.assertEqual(state["k2"]["since"], "2026-12-03")

    def test_advice_groups(self):
        groups = [g for g, _ in dc.advice_for(["image_unwanted_overlays", "landing_page_error",
                                              "preemptive_item_disapproval_price_untrusted", "missing_shipping_weight",
                                              "item_missing_required_attribute"])]
        # „unwanted_overlays“ je obrázok, nie pravidlá
        self.assertEqual(groups, ["obrázok", "stránka", "cena", "doprava", "údaje feedu"])


class Evaluate(unittest.TestCase):
    def state(self, since="2026-12-03"):
        return {"k1": {"item": "559_ND/SH/G/800", "title": "Sieťovina", "codes": [("landing_page_error", "Product page unavailable")],
                       "regions": ["SK"], "since": since, "mc": "1"},
                "k2": {"item": "OLD", "mc": "1", "title": "Predaný kus", "codes": [("landing_page_error", "x")], "regions": [], "since": since}}

    def test_new_with_clicks_reported(self):
        clicks = {("1", "559_nd/sh/g/800"): (132.0, 27.0)}   # item_id z výkonu je malými písmenami
        a = dc.evaluate_disapprovals(self.state(), "2026-12-03", False, clicks, 12915, TH)
        self.assertEqual(a.kind, "PRODUCT_DISAPPROVED")
        self.assertEqual(a.severity, "STREDNÉ")        # 1,0 % klikov, 27 € ≥ 20 €
        self.assertIn("Sieťovina", a.message)
        self.assertNotIn("Predaný kus", a.message)      # bez klikov sa nehlási
        self.assertIn("1,0 %", a.message)

    def test_same_item_in_two_merchant_centers_not_doubled(self):
        # rovnaké item_id v dvoch MC dostalo každé všetky kliky → 200 % klikov, dvojnásobný náklad.
        state = {"mcA~SK~ONLINE~X1": {"item": "X1", "mc": "A", "title": "Produkt", "since": "2026-12-03",
                                      "codes": [("landing_page_error", "Stránka")], "regions": ["SK"]},
                 "mcB~CZ~ONLINE~X1": {"item": "X1", "mc": "B", "title": "Produkt", "since": "2026-12-03",
                                      "codes": [("landing_page_error", "Stránka")], "regions": ["CZ"]}}
        a = dc.evaluate_disapprovals(state, "2026-12-03", False, {("A", "x1"): (100.0, 40.0)}, 100, TH)
        self.assertIn("1 produkt s 100,0 %", a.message)
        self.assertIn("40 EUR", a.message)

    def test_same_item_two_feed_labels_counted_once(self):
        state = {k: {"item": "X1", "mc": "A", "title": "Produkt", "since": "2026-12-03",
                     "codes": [("landing_page_error", "Stránka")], "regions": [r]}
                 for k, r in (("A~SK~ONLINE~X1", "SK"), ("A~SK~LOCAL~X1", "SK"), ("A~CZ~ONLINE~X1", "CZ"))}
        a = dc.evaluate_disapprovals(state, "2026-12-03", False, {("A", "x1"): (50.0, 10.0)}, 100, TH)
        self.assertIn("1 produkt s 50,0 %", a.message)
        self.assertIn("SK/CZ", a.message)

    def test_no_clicks_no_alert(self):
        self.assertIsNone(dc.evaluate_disapprovals(self.state(), "2026-12-03", False, {}, 4586, TH))

    def test_severity_levels(self):
        self.assertEqual(dc.disapproval_severity(12, 0, TH), "VYSOKÉ")
        self.assertEqual(dc.disapproval_severity(0.5, 25, TH), "STREDNÉ")
        self.assertEqual(dc.disapproval_severity(0.5, 5, TH), "INFO")

    def test_persisting_only_on_remind_days(self):
        clicks = {("1", "559_nd/sh/g/800"): (900.0, 200.0)}
        # zamietnuté od 30. 11.: 3. 12. je 3. deň → pripomenie; 4. 12. nie
        self.assertIn("Trvá", dc.evaluate_disapprovals(self.state("2026-11-30"), "2026-12-03", False, clicks, 5000, TH).message)
        self.assertIsNone(dc.evaluate_disapprovals(self.state("2026-11-30"), "2026-12-04", False, clicks, 5000, TH))

    def test_small_persisting_not_reminded(self):
        clicks = {("1", "559_nd/sh/g/800"): (5.0, 1.0)}
        self.assertIsNone(dc.evaluate_disapprovals(self.state("2026-11-30"), "2026-12-03", False, clicks, 5000, TH))

    def test_first_run_reports_existing(self):
        clicks = {("1", "559_nd/sh/g/800"): (132.0, 27.0)}
        a = dc.evaluate_disapprovals(self.state("2026-11-20"), "2026-12-03", True, clicks, 12915, TH)
        self.assertIn("prvý beh", a.message)

    def test_page_note_in_message(self):
        clicks = {("1", "559_nd/sh/g/800"): (132.0, 27.0)}
        a = dc.evaluate_disapprovals(self.state(), "2026-12-03", False, clicks, 12915, TH, page_notes={"k1": "HTTP 404"})
        self.assertIn("stránka: HTTP 404", a.message)


class Snapshot(unittest.TestCase):
    def test_snapshot_keeps_disapproved(self):
        h = dc.record_feed_snapshot({}, "2026-12-03", {"k1": prod("A", ["landing_page_error"])}, {"k1": {"since": "2026-12-03"}})
        self.assertIn("disapproved", h["2026-12-03"])
        h2 = dc.record_feed_snapshot({}, "2026-12-03", {"k1": prod("A", [])})
        self.assertNotIn("disapproved", h2["2026-12-03"])   # starý tvar ostáva


if __name__ == "__main__":
    unittest.main()

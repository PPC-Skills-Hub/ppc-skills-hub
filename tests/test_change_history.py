"""Regresný test: rozbor exportu histórie zmien a výpočty scripts/change_history.py (bez API)."""
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import change_history as ch  # noqa: E402

EN = '''Change history report
"December 1, 2025 - December 15, 2026"
Date & time,User,Campaign,Ad group,Changes
"Dec 3, 2026, 10:15:22 AM",anna@example.com,Shop | PMax,,"Budget changed from €50.00 to €60.00"
"Dec 1, 2026, 9:00:00 AM",anna@example.com,Shop | PMax,,"Target ROAS changed from 400% to 420%
Status changed from paused to enabled"
"Nov 20, 2026, 9:00:00 AM",google,Shop | PMax,,"Conversion action ""Nákup"" changed from secondary to primary"
"Nov 19, 2026, 9:00:00 AM",anna@example.com,Search | Brand,Brand exact,"Keyword added: [brand]"
'''

SK = ('Dátum a čas\tPoužívateľ\tKampaň\tReklamná skupina\tZmeny\n'
      '15. 12. 2026 10:15:22\tpeter@example.sk\tShop | PMax\t\tRozpočet sa zmenil z 1 234,50 € na 1 500,00 €\n'
      '14. 12. 2026 08:00:00\tpeter@example.sk\tShop | PMax\t\tCieľová CPA: 12,00 € → 14,50 €\n'
      '13. 12. 2026 08:00:00\tpeter@example.sk\tShop | PMax\t\tNastavenie siete Partneri vo vyhľadávaní zapnuté\n')


def write(text: str, encoding: str = "utf-8") -> Path:
    f = tempfile.NamedTemporaryFile("wb", suffix=".csv", delete=False)
    f.write(text.encode(encoding))
    f.close()
    return Path(f.name)


class ParseTest(unittest.TestCase):
    def test_anglicky_export_s_uvodom_a_viacerymi_zmenami_v_bunke(self):
        parsed = ch.read_export(write(EN))
        self.assertEqual(parsed["header_row"], 2)
        changes = parsed["changes"]
        self.assertEqual(len(changes), 5)
        budget = changes[0]
        self.assertEqual((budget["kategoria"], budget["pred"], budget["po"], budget["den"]),
                         ("rozpocet", 50.0, 60.0, date(2026, 12, 3)))
        troas = changes[1]
        self.assertEqual(troas["kategoria"], "troas")
        self.assertAlmostEqual(troas["pred"], 4.0)
        self.assertAlmostEqual(troas["po"], 4.2)
        self.assertEqual((changes[2]["kategoria"], changes[2]["pred"], changes[2]["po"]), ("stav", "PAUSED", "ENABLED"))
        self.assertEqual(changes[3]["kategoria"], "konverzie")
        self.assertEqual(changes[4]["kategoria"], "ine")

    def test_slovensky_export_utf16_tabulator(self):
        parsed = ch.read_export(write(SK, "utf-16"))
        self.assertEqual(parsed["delimiter"], "\t")
        b, t, other = parsed["changes"]
        self.assertEqual((b["pred"], b["po"], b["den"]), (1234.5, 1500.0, date(2026, 12, 15)))
        self.assertEqual((t["kategoria"], t["pred"], t["po"]), ("tcpa", 12.0, 14.5))
        self.assertEqual(other["kategoria"], "ine")          # „nastavenie“ nie je stav

    def test_cisla_a_datumy(self):
        self.assertEqual(ch.parse_number("$1,234.56/day"), 1234.56)
        self.assertEqual(ch.parse_number("1,234"), 1234.0)
        self.assertEqual(ch.parse_number("12,5 €"), 12.5)
        self.assertEqual(ch.parse_number("1.234,50 Kč"), 1234.5)
        self.assertEqual(ch.parse_date("15. dec 2026 10:00"), date(2026, 12, 15))
        self.assertEqual(ch.parse_date("2026-12-15 10:00:00"), date(2026, 12, 15))
        self.assertEqual(ch.parse_date("12/03/2026"), date(2026, 12, 3))
        self.assertEqual(ch.parse_date("12/03/2026", "dmy"), date(2026, 3, 12))


def change(day, before, after):
    return {"den": day, "pred": before, "po": after}


class StatsTest(unittest.TestCase):
    def test_kroky_navraty_a_ucenie(self):
        # Malé kroky a hneď späť: 3,0 → 3,15 (5 %) a o 5 dní späť na 3,0; po 30 dňoch 3,0 → 3,9 (30 %).
        d = date(2026, 1, 1)
        st = ch.target_stats([change(d, 3.0, 3.15), change(d + timedelta(days=5), 3.15, 3.0),
                              change(d + timedelta(days=35), 3.0, 3.9)])
        self.assertEqual((st["n"], st["small"], st["mid"], st["large"]), (3, 2, 0, 1))
        self.assertEqual(st["reverts"], 1)
        self.assertEqual(st["early"], 1)

    def test_rozpocet_zo_zmien_a_odozva(self):
        d = date(2026, 3, 1)
        timeline = [(d, 50.0, 100.0), (d + timedelta(days=10), 100.0, 80.0)]
        self.assertEqual(ch.value_on(timeline, d - timedelta(days=1)), 50.0)
        self.assertEqual(ch.value_on(timeline, d + timedelta(days=12)), 80.0)
        avg, lo, hi = ch.month_targets(timeline, date(2026, 3, 1), date(2026, 3, 31))
        self.assertAlmostEqual(avg, (10 * 100 + 21 * 80) / 31)
        self.assertEqual((lo, hi), (80.0, 100.0))
        # Míňala 49/50 denne, po zvýšení na 100 míňa 97: útrata ide s rozpočtom.
        r = ch.budget_response({"cost_before": 49.0, "d_cost": 97 / 49 - 1}, 50.0, 100.0)
        self.assertTrue(r["tracks"])
        self.assertAlmostEqual(r["response"], (97 / 49 - 1) / 1.0)
        r = ch.budget_response({"cost_before": 30.0, "d_cost": 0.02}, 50.0, 100.0)
        self.assertFalse(r["tracks"])                       # rozpočet nečerpala, zvýšenie nemalo čo spraviť

    def test_balik_susednych_zmien_a_zmeny_bez_ucinku(self):
        d = date(2026, 12, 3)
        out = ch.bundle([{**change(d, 36.0, 30.0), "kto": "a"}, {**change(d + timedelta(days=1), 30.0, 20.0), "kto": "a"},
                         {**change(d + timedelta(days=20), 20.0, 20.0), "kto": "a"},
                         {**change(d + timedelta(days=30), 20.0, 25.0), "kto": "b"}])
        self.assertEqual([(c["pred"], c["po"], c["n"]) for c in out], [(36.0, 20.0, 2), (20.0, 25.0, 1)])
        self.assertEqual(out[0]["den_do"], d + timedelta(days=1))
        self.assertEqual(ch.tracking_verdict(1, 1), "jedno zvýšenie išlo s rozpočtom, na záver je to málo")
        self.assertTrue(ch.tracking_verdict(4, 3).startswith("útrata kopíruje"))

    def test_pred_a_po_so_zvyskom_uctu_a_skratenim(self):
        day = date(2026, 5, 15)
        series = {day + timedelta(days=i): {"cost": 10.0 if i < 0 else 20.0, "conv": 1.0, "value": 50.0}
                  for i in range(-14, 15)}
        rest = {day + timedelta(days=i): {"cost": 100.0, "conv": 5.0, "value": 500.0} for i in range(-14, 15)}
        b = ch.before_after(series, rest, day, True, day + timedelta(days=30), next_change=day + timedelta(days=8))
        self.assertEqual((b["days_before"], b["days_after"]), (14, 7))
        self.assertTrue(b["short"])
        self.assertAlmostEqual(b["d_cost"], 1.0)
        self.assertAlmostEqual(b["ratio_before"], 5.0)
        self.assertAlmostEqual(b["ratio_after"], 2.5)
        self.assertAlmostEqual(b["d_rest"], 0.0)
        # CPA: útrata bez konverzie nie je cena 0
        self.assertIsNone(ch.ratio({"cost": 10.0, "conv": 0.0, "value": 0.0}, False))


if __name__ == "__main__":
    unittest.main()

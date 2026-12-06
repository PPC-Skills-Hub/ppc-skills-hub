"""Regresné testy k alternatíve podľa marže v scripts/product_bucketing.py (21. 10. 2026).

S maržou po kategóriách alebo produktoch skript spraví druhé delenie podľa marže v eurách (POAS) a cieľ skupiny
odvodí tak, aby euro reklamy prinieslo v každej skupine rovnaký zisk.
Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import product_bucketing as pb  # noqa: E402

SHEET_EXPORT = """Marže podľa kategórií,,,
Prečo je to potrebné: podľa marže nastavíme...,,,
,,,
Kategória,Čo do nej patrí,Marža (%),Poznámka (nepovinné)
Vzor vyplnenia,takto vyzerá vyplnený riadok,45%,odhad
Vnútorné reflektory,PVC a drevotrieskové,"55,5%",
Vonkajšie reflektory,hliníkové,30,
Stavebná chémia,Soudal,,
"""


def write(text: str) -> str:
    f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8")
    f.write(text)
    f.close()
    return f.name


def item(pt1, pt2=""):
    attrs = {a: "" for a in pb.ATTRIBUTES}
    attrs.update(product_type_level1=pt1, product_type_level2=pt2)
    return {"attrs": attrs}


class ReadMargins(unittest.TestCase):
    def test_parse(self):
        self.assertEqual([pb.parse_margin(x) for x in ("45", "45 %", "45,5%", "0,45", "", "x", "150")],
                         [45, 45, 45.5, 45, None, None, None])

    def test_sheet_export(self):
        by_cat, by_id = pb.read_margins(write(SHEET_EXPORT))
        self.assertEqual(by_cat, {"Vnútorné reflektory": 55.5, "Vonkajšie reflektory": 30})   # vzor a prázdne preč
        self.assertEqual(by_id, {})

    def test_product_ids_semicolon(self):
        _, by_id = pb.read_margins(write("id;marža\nSKU-1;40 %\nsku-2;0,25\n"))
        self.assertEqual(by_id, {"sku-1": 40, "sku-2": 25})

    def test_missing_header(self):
        with self.assertRaises(SystemExit):
            pb.read_margins(write("a,b\n1,2\n"))


class ItemMargins(unittest.TestCase):
    CATALOG = {"p1": item("reflektory", "vnútorné reflektory"), "p2": item("reflektory", "vonkajšie reflektory"),
               "c1": item("stavebná chémia"), "x1": item("výpredaj")}
    MAP = {"_note": "poznámka", "Vnútorné reflektory": ["vnútorné reflektory"], "Vonkajšie reflektory": ["vonkajšie reflektory"],
           "Reflektory ostatné": ["reflektory"], "Stavebná chémia": ["stavebná chémia"]}

    def test_deepest_level_wins_and_fallback(self):
        by_cat = {"Vnútorné reflektory": 55, "Vonkajšie reflektory": 30, "Reflektory ostatné": 40}
        m = pb.item_margins(self.CATALOG, by_cat, {}, self.MAP, fallback=35)
        self.assertEqual(m, {"p1": 55, "p2": 30, "c1": 35, "x1": 35})   # chémia bez marže → fallback

    def test_product_id_overrides_category(self):
        m = pb.item_margins(self.CATALOG, {"Vnútorné reflektory": 55}, {"p1": 70}, self.MAP, None)
        self.assertEqual((m["p1"], m["p2"]), (70, None))

    def test_without_map_category_name_is_value(self):
        m = pb.item_margins(self.CATALOG, {"Stavebná chémia": 25}, {}, None, None)
        self.assertEqual(m["c1"], 25)


class Targets(unittest.TestCase):
    def test_equal_poas_across_buckets(self):
        # PLATINUM: hodnota 1230, marža 50 % → 500 € marže; GOLD: hodnota 1230, marža 25 % → 250 €. DPH 1,23.
        sums_v = {"PLATINUM": [1, 10, 100.0, 60.0, 1230.0], "GOLD": [5, 10, 100.0, 60.0, 1230.0]}
        sums_m = {"PLATINUM": [1, 10, 100.0, 60.0, 500.0], "GOLD": [5, 10, 100.0, 60.0, 250.0]}
        t = pb.margin_targets(sums_v, sums_m, 5.0, 1.23, lambda c: c)
        self.assertAlmostEqual(t["blend_margin"], 0.375)
        poas = t["store_poas"]
        self.assertAlmostEqual(poas, 5.0 * 0.375 / 1.23)
        p, g = t["buckets"]["PLATINUM"], t["buckets"]["GOLD"]
        self.assertAlmostEqual(p["troas"] * 0.5 / 1.23, poas)          # rovnaký zisk z eura v oboch skupinách
        self.assertAlmostEqual(g["troas"] * 0.25 / 1.23, poas)
        self.assertLess(p["troas"], g["troas"])                        # vyššia marža unesie nižší tROAS


def rows_for(items: dict, end: dt.date, days: int = 180) -> dict:
    """items: id → (klikov, náklady, konverzie, hodnota) za deň."""
    out = {}
    for n in range(days):
        d = (end - dt.timedelta(days=n)).isoformat()
        for k, (c, cost, conv, val) in items.items():
            out[(k, d)] = [c * 10, c, cost, conv, val]
    return out


class Alternative(unittest.TestCase):
    END = dt.date(2026, 10, 20)
    PARAMS = {"min_clicks": 50, "platinum_min": 10, "platinum_max": 50, "platinum_value_share": 0.5,
              "platinum_min_sales": 1, "min_sellers": 10, "min_conv_month_campaign": 30}

    def run_alt(self, margins, fallback=None):
        items = {"h1": (5, 100.0, 1.0, 1000.0)}                              # hrdina: najväčší obrat
        items.update({f"o{i}": (5, 100.0, 1.0, 300.0) for i in range(11)})
        rows = rows_for(items, self.END)
        key = lambda k: k
        start = (self.END - dt.timedelta(days=29)).isoformat()
        main_agg = pb.aggregate(rows, key, start, self.END.isoformat())
        roas_b, _ = pb.classify(main_agg, set(items), self.PARAMS)
        alt = pb.margin_alternative(rows, margins, fallback, 1.23, key, set(items), self.PARAMS, start,
                                    self.END.isoformat(), 90, self.END, roas_b, main_agg, False, 3.5,
                                    lambda c: c, 100.0)
        return alt, roas_b

    def test_low_margin_hero_leaves_platinum(self):
        margins = {"h1": 5, **{f"o{i}": 40 for i in range(11)}}
        alt, roas_b = self.run_alt(margins)
        self.assertEqual(roas_b["h1"], "PLATINUM")
        self.assertNotIn("skipped", alt)
        self.assertIn("h1", [e["entita"] for e in alt["roas_only"]])
        self.assertEqual([e["margin"] for e in alt["roas_only"] if e["entita"] == "h1"], [5.0])

    def test_uniform_margin_is_skipped(self):
        alt, _ = self.run_alt({}, fallback=40)
        self.assertIn("rovnaká", alt["skipped"])

    def test_low_coverage_is_skipped(self):
        alt, _ = self.run_alt({"o1": 40, "o2": 30})
        self.assertIn("pokrýva len", alt["skipped"])


if __name__ == "__main__":
    unittest.main()

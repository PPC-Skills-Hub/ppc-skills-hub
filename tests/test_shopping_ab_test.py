"""Regresné testy k scripts/shopping_ab_test.py (A/B test titulkov a obrázkov, workflow A/B testu).

Modelové prípady rozdelenia a odhadu na vymyslených produktoch. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import math
import random
from collections import Counter
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import shopping_ab_test as ab  # noqa: E402


def make_units(spec: dict[str, list[int]]) -> dict:
    """Jednotky s atribútom a klikmi v histórii: {atribút: [kliky, ...]}."""
    units = {}
    for attr, clicks in spec.items():
        for i, c in enumerate(clicks):
            units[f"{attr}-{i}"] = {"items": [{"id": f"{attr}-{i}", "title": "x"}], "attr": attr,
                                    "hist": [c * 50, c, c * 0.5, c * 0.02, c * 2.0]}
    return units


def synthetic(units: dict, effect: float, noise: float, seed: int, pre_boost: dict | None = None) -> dict:
    """Výkon pred testom a počas neho. Každý produkt má vlastnú úroveň (hist) s náhodným kolísaním;
    produkty v `pre_boost` majú rovnaký násobok v oboch obdobiach (trvalo silnejšie, nie účinok testu).
    `effect` násobí kliky testovej skupiny počas testu (zobrazenia sa nemenia)."""
    rng = random.Random(seed)
    groups = ab.assign(units, 1)
    base = {}
    for name, u in units.items():
        level = (pre_boost or {}).get(name, 1.0)

        def draw(mult):
            f = level * rng.lognormvariate(0, noise)
            return [u["hist"][0] * f, u["hist"][1] * f * mult, u["hist"][2] * f, u["hist"][3] * f * mult,
                    u["hist"][4] * f * mult]
        base[name] = (u["stratum"], draw(1.0), draw(1 + effect if groups[name] == "TEST" else 1.0))
    return base, groups


class Split(unittest.TestCase):
    """Rozdelenie: dvojice podľa objemu, ťahúni na opačných stranách, opakovateľnosť."""

    def setUp(self):
        self.units = make_units({"reflektory": [900, 850, 300, 280, 120, 100, 40, 30, 10, 8, 5, 2],
                                 "brany": [700, 650, 90, 85, 20, 15, 3],
                                 "malé": [500, 1], "drobné": [4]})
        ab.stratify(self.units)

    def test_small_attributes_merge(self):
        self.assertTrue(all(not u["stratum"].startswith(("malé", "drobné")) for u in self.units.values()))
        self.assertIn("(ostatné) · všetky", {u["stratum"] for u in self.units.values()})

    def test_bands_split_by_volume(self):
        self.assertEqual(self.units["reflektory-0"]["stratum"], "reflektory · vyšší objem")   # 12 produktov = 2 pásma
        self.assertEqual(self.units["reflektory-11"]["stratum"], "reflektory · nižší objem")
        self.assertEqual(self.units["brany-0"]["stratum"], "brany · všetky")   # 7 produktov = jedno pásmo

    def test_pairs_put_leaders_on_opposite_sides(self):
        for seed in range(20):
            groups = ab.assign(self.units, seed)
            self.assertNotEqual(groups["reflektory-0"], groups["reflektory-1"])
            self.assertNotEqual(groups["brany-0"], groups["brany-1"])
            counts = {g: sum(1 for v in groups.values() if v == g) for g in ab.GROUPS}
            self.assertLessEqual(abs(counts["TEST"] - counts["KONTROLA"]), 4)   # nepárny zvyšok po vrstvách

    def test_same_seed_same_split(self):
        self.assertEqual(ab.assign(self.units, 42), ab.assign(self.units, 42))
        self.assertNotEqual(ab.assign(self.units, 42), ab.assign(self.units, 43))

    def test_seed_from_name_is_stable(self):
        self.assertEqual(ab.seed_for("svetloshop", "titulky-1"), ab.seed_for("svetloshop", "titulky-1"))
        self.assertNotEqual(ab.seed_for("svetloshop", "titulky-1"), ab.seed_for("svetloshop_cz", "titulky-1"))


class Estimate(unittest.TestCase):
    """Odhad: známy účinok sa nájde, nulový sa neoznačí, rozdiel v úrovni produktov sa očistí."""

    def setUp(self):
        rng = random.Random(5)
        self.units = make_units({"a": sorted((int(rng.paretovariate(1.2) * 20) for _ in range(40)), reverse=True),
                                 "b": sorted((int(rng.paretovariate(1.2) * 20) for _ in range(30)), reverse=True)})
        ab.stratify(self.units)

    def test_known_effect_without_noise(self):
        # Nález z 14. 10. 2026: so spoločným sklonom očistenia vyšlo +18,2 % namiesto +20 %.
        base, groups = synthetic(self.units, effect=0.20, noise=0.0, seed=1)
        lift = ab.lifts(ab.point(ab.with_groups(base, groups)))
        self.assertAlmostEqual(lift["clicks"], 0.20, places=6)
        self.assertAlmostEqual(lift["impressions"], 0.0, places=6)
        self.assertAlmostEqual(lift["ctr"], 0.20, places=6)       # pomer sa skladá z odhadov súčtov

    def test_cuped_removes_level_difference(self):
        # Produkty testu sú trvalo o 50 % silnejšie v oboch obdobiach; účinok zmeny je nulový.
        groups = ab.assign(self.units, 1)
        boost = {n: 1.5 for n, g in groups.items() if g == "TEST"}
        base, groups = synthetic(self.units, effect=0.0, noise=0.0, seed=1, pre_boost=boost)
        rows = ab.with_groups(base, groups)
        self.assertAlmostEqual(ab.lifts(ab.point(rows))["clicks"], 0.0, places=6)
        self.assertGreater(ab.lifts(ab.point(rows, cuped=False))["clicks"], 0.3)

    def test_no_effect_is_not_flagged(self):
        flagged = 0
        for seed in range(10):
            base, groups = synthetic(self.units, effect=0.0, noise=0.3, seed=seed)
            result = ab.estimate(self.units, base, groups, rounds=300)
            flagged += ab.verdict(result["clicks"]) != "nedá sa odlíšiť"
        self.assertLessEqual(flagged, 2)

    def test_large_effect_is_found(self):
        base, groups = synthetic(self.units, effect=0.5, noise=0.15, seed=3)
        result = ab.estimate(self.units, base, groups, rounds=500)
        self.assertEqual(ab.verdict(result["clicks"]), "test lepší")
        self.assertLess(result["clicks"]["low"], 0.5)
        self.assertGreater(result["clicks"]["high"], 0.5)

    def test_empty_group_has_no_estimate(self):
        rows = [("s", "TEST", [1, 1, 1, 0, 0], [1, 1, 1, 0, 0])]
        self.assertIsNone(ab.point(rows))
        self.assertIsNone(ab.lifts(None)["clicks"])


class ExtraStrata(unittest.TestCase):
    """Ďalšia vrstva (cena alebo marža): len vo veľkých kategóriách, bez údajov ako predtým, výber podľa A/A."""

    @staticmethod
    def priced(n: int, attr: str = "reflektory", missing: int = 0) -> dict:
        """n jednotiek s cenou 10, 20, … a klesajúcimi klikmi (lacné produkty nemajú najviac klikov)."""
        units = make_units({attr: [1000 - 7 * i for i in range(n)]})
        for i, name in enumerate(sorted(units, key=lambda k: int(k.rsplit("-", 1)[1]))):
            units[name]["price"] = None if i < missing else 10.0 * ((i * 7) % n + 1)
        return units

    @staticmethod
    def with_margins(n: int, margins: list) -> dict:
        """n jednotiek, marža podľa poradia z `margins` (opakuje sa po blokoch ako marža po podkategóriách)."""
        units = make_units({"reflektory": [1000 - 7 * i for i in range(n)]})
        block = math.ceil(n / len(margins))
        for i, name in enumerate(sorted(units, key=lambda k: int(k.rsplit("-", 1)[1]))):
            units[name]["margin"] = margins[i // block]
        return units

    def test_small_category_has_no_price_band(self):
        units = self.priced(23)
        ab.stratify(units, "cena")
        self.assertFalse(any("cena" in u["stratum"] for u in units.values()))

    def test_two_and_three_bands(self):
        for n, names in ((24, {"nižšia cena", "vyššia cena"}), (36, {"nízka cena", "stredná cena", "vysoká cena"})):
            units = self.priced(n)
            ab.stratify(units, "cena")
            found = {u["stratum"].split(" · ")[1] for u in units.values()}
            self.assertEqual(found, names)

    def test_bands_are_ordered_by_price(self):
        units = self.priced(36)
        ab.stratify(units, "cena")
        band = {u["price"]: u["stratum"].split(" · ")[1] for u in units.values()}
        self.assertEqual(band[min(band)], "nízka cena")
        self.assertEqual(band[max(band)], "vysoká cena")

    def test_volume_bands_stay_inside_price_band(self):
        units = self.priced(36)
        ab.stratify(units, "cena")
        self.assertIn("reflektory · nízka cena · vyšší objem", {u["stratum"] for u in units.values()})

    def test_default_and_missing_data_keep_old_strata(self):
        units = self.priced(36)
        ab.stratify(units)                      # default = bez ďalšej vrstvy
        self.assertFalse(any("cena" in u["stratum"] for u in units.values()))
        plain = make_units({"reflektory": [1000 - 7 * i for i in range(36)]})
        for extra in ("cena", "marza"):
            ab.stratify(plain, extra)
            self.assertTrue(all(u["stratum"].count(" · ") == 1 for u in plain.values()))

    def test_missing_price_gets_median_not_edge(self):
        units = self.priced(36, missing=3)
        ab.stratify(units, "cena")
        bands = Counter(u["stratum"].split(" · ")[1] for u in units.values() if u["price"] is None)
        self.assertEqual(set(bands), {"stredná cena"})   # nie medzi najlacnejšími ani najdrahšími

    def test_margin_splits_at_boundary_and_keeps_equal_margins_together(self):
        for n, margins in ((30, [25.0, 40.0, 40.0]), (30, [25.0, 35.0, 40.0])):   # hranice po 10/20: strana pod 12
            units = self.with_margins(n, margins)
            self.assertEqual(ab.margin_split(units, list(units)), [(None, list(units))])
        units = self.with_margins(36, [25.0, 35.0, 40.0])   # 12 / 12 / 12: hranica po 12 aj 24, rovnako ďaleko
        bands = dict(ab.margin_split(units, sorted(units)))
        self.assertEqual({units[n]["margin"] for n in bands["nižšia marža"]}, {25.0})
        self.assertEqual({units[n]["margin"] for n in bands["vyššia marža"]}, {35.0, 40.0})

    def test_margin_same_everywhere_adds_nothing(self):
        units = self.with_margins(40, [30.0])       # marža po tej istej kategórii, ako sú vrstvy
        ab.stratify(units, "marza")
        self.assertFalse(any("marža" in u["stratum"] for u in units.values()))
        self.assertFalse(ab.has_extra_strata(units, "marza"))

    def test_margin_needs_coverage(self):
        units = self.with_margins(30, [20.0, 45.0])
        for name in sorted(units)[:7]:                # 7 z 30 bez marže = 77 % pokrytie
            units[name]["margin"] = None
        self.assertEqual(ab.margin_split(units, list(units)), [(None, list(units))])

    def test_margin_strata_end_to_end(self):
        units = self.with_margins(24, [20.0, 45.0])
        ab.stratify(units, "marza")
        self.assertEqual({u["stratum"].split(" · ")[1] for u in units.values()}, set(ab.MARGIN_NAMES))
        self.assertTrue(ab.has_extra_strata(units, "marza"))

    def test_has_extra_strata_does_not_touch_units(self):
        units = self.priced(24)
        self.assertTrue(ab.has_extra_strata(units, "cena"))
        self.assertTrue(ab.has_extra_strata(units, "bez"))
        self.assertFalse(any("stratum" in u for u in units.values()))
        self.assertFalse(ab.has_extra_strata(self.priced(23), "cena"))

    def test_aa_score_ignores_missing_lengths(self):
        self.assertAlmostEqual(ab.aa_score({14: {"clicks": 0.3}, 28: {"clicks": 0.2}, 42: {"clicks": None}}), 0.25)
        self.assertEqual(ab.aa_score({14: {"clicks": None}}), float("inf"))

    def test_prices_keep_majority_currency(self):
        class Row:
            def __init__(self, item, price, cur):
                self.shopping_product = type("P", (), {"item_id": item, "price_micros": int(price * 1e6),
                                                       "currency_code": cur})

        class Ga:
            def search(self, customer_id, query):
                return [Row("A", 10, "EUR"), Row("A", 12, "EUR"), Row("B", 20, "EUR"), Row("C", 500, "CZK"),
                        Row("D", 0, "EUR")]
        self.assertEqual(ab.pull_prices(Ga(), "1"), {"a": 11.0, "b": 20.0})

    def test_margins_missing_never_fail(self):
        catalog = {"a": {"id": "A", "attrs": {"product_type_level1": "reflektory"}}}
        self.assertEqual(ab.load_margins({}, catalog, None)[0], {})
        margins, note = ab.load_margins({"margins_file": "clients/neexistuje/inputs/marze.csv"}, catalog, None)
        self.assertEqual(margins, {})
        self.assertIn("na tomto počítači nie je", note)

    def test_margins_from_file_by_category(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as fh:
            fh.write("Kategória;Čo do nej patrí;Marža (%)\nVzor vyplnenia;x;45%\nReflektory;;35 %\nBrány;;\n")
        catalog = {"a": {"id": "A", "attrs": {"product_type_level1": "reflektory"}},
                   "b": {"id": "B", "attrs": {"product_type_level1": "brány"}}}
        margins, note = ab.load_margins({"margins_file": fh.name}, catalog, None)
        self.assertEqual(margins, {"a": 35.0})       # prázdna bunka = bez marže, nie chyba
        Path(fh.name).unlink()
        empty = {"margins_file": fh.name}
        with open(fh.name, "w", encoding="utf-8") as out:
            out.write("Kategória;Marža (%)\nReflektory;\n")
        self.assertIn("prázdna", ab.load_margins(empty, catalog, None)[1])
        Path(fh.name).unlink()


class Helpers(unittest.TestCase):

    def test_windows_are_equal_and_adjacent(self):
        pre, post = ab.windows(date(2026, 10, 20), 28)
        self.assertEqual(post, ("2026-10-20", "2026-11-16"))
        self.assertEqual(pre, ("2026-09-22", "2026-10-19"))

    def test_lift_text(self):
        self.assertEqual(ab.lift_text(-0.123), "−12,3 %")
        self.assertEqual(ab.lift_text(0.0004), "0 %")
        self.assertEqual(ab.plusminus(0.172), "±17,2 %")


if __name__ == "__main__":
    unittest.main()

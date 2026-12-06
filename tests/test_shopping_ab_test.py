"""Regresné testy k scripts/shopping_ab_test.py (A/B test titulkov a obrázkov, workflow A/B testu).

Modelové prípady rozdelenia a odhadu na vymyslených produktoch. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import random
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

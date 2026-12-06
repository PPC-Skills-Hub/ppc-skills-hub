"""Regresné testy: balík zmien rovnakej páky, dôvod preskočenia s pákou susedného zásahu a jeden dominantný deň
v kontrole v scripts/change_impact.py (1. 12. 2026).

Modelové prípady z overenia: notebookbazar notebooky 17. 11. rozpočet 97 → 50 a 19. 11. 50 → 140 (balík jednej páky);
zhluk poloha + rozpočet (rôzne páky, nevyhodnocuje sa); notebookbazar 12. 10., keď jeden deň brandu tvoril 87 % hodnoty
kontroly v okne pred. Bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import change_impact as ci  # noqa: E402
from test_change_impact_feature import FakeGa, arch  # noqa: E402  (spoločné pomôcky testov change_impact)


def budget(day: date, pred: str, po: str, cid: str = "1") -> dict:
    return arch(paka="rozpocet", pole="amount_micros", pred=pred, po=po, day=day, cid=cid)


def flat(start: date, end: date, spikes: dict | None = None) -> dict:
    """Kampaň 1 (so zmenou) 40 € a 200 € hodnoty denne, kampaň 2 (kontrola) 20 € a 100 € denne.
    `spikes` = {deň: hodnota kontroly v ten deň} (jedna veľká objednávka)."""
    daily = {"1": {}, "2": {}}
    day = start
    while day <= end:
        daily["1"][day] = {"cost": 40.0, "clicks": 80, "conv": 4.0, "value": 200.0}
        daily["2"][day] = {"cost": 20.0, "clicks": 40, "conv": 2.0, "value": (spikes or {}).get(day, 100.0)}
        day += timedelta(days=1)
    return daily


def run(rows: list[dict], day: date, today: date, daily: dict) -> dict:
    """evaluate() zmeny rozpočtu z daného dňa tak, ako ju volá analyze() (s pool všetkých zmien čísel)."""
    found = ci.interventions(rows, {"rozpocet", "troas", "tcpa"}, None)
    iv = next(i for i in found if i["day"] == day)
    return ci.evaluate(iv, daily, {}, ci.disturbance_index(rows), today, 7, 26, True,
                       pool=ci.interventions(rows, ci.BUNDLE_LEVERS, None))


class SameLeverBundle(unittest.TestCase):
    """notebookbazar notebooky: 17. 11. rozpočet 97 → 50, 19. 11. 50 → 140. Samostatne sa nevyhodnotí ani jedna zmena."""

    def setUp(self):
        self.rows = [budget(date(2026, 11, 17), "97", "50"), budget(date(2026, 11, 19), "50", "140")]
        self.today = date(2026, 12, 5)
        self.daily = flat(date(2026, 4, 1), self.today - timedelta(days=1))

    def test_bundle_is_evaluated_first_before_last_after(self):
        res = run(self.rows, date(2026, 11, 17), self.today, self.daily)
        self.assertNotIn("skipped", res)
        self.assertEqual((res["before"], res["after"]), (97.0, 140.0))
        self.assertEqual(res["bundle"]["count"], 2)
        self.assertEqual(res["bundle"]["days"], ["2026-11-17", "2026-11-19"])
        # Okno pred končí pred prvou zmenou, okno po začína po poslednej (dni 18. a 19. 11. sa nepočítajú).
        self.assertEqual((res["n"], res["pre"], res["post"]),
                         (14, ["2026-11-03", "2026-11-16"], ["2026-11-20", "2026-12-03"]))
        # Čerpanie: pred voči prvej hodnote (97), po voči poslednej (140).
        self.assertAlmostEqual(res["utilization"]["pre"], 40 / 97)
        self.assertAlmostEqual(res["utilization"]["post"], 40 / 140)
        text = ci.render(res, {"1": "notebooky", "2": "kontrola"}, True, "EUR")
        self.assertIn("rozpočet 97 → 140", text)
        self.assertIn("balík 2 zmien (2026-11-17, 2026-11-19)", text)
        self.assertIn("2026-11-17 97 → 50, 2026-11-19 50 → 140", text)

    def test_later_member_gives_same_bundle_and_is_listed_once(self):
        first = run(self.rows, date(2026, 11, 17), self.today, self.daily)
        second = run(self.rows, date(2026, 11, 19), self.today, self.daily)
        self.assertEqual(second["bundle"], first["bundle"])
        seen: dict = {}
        found = ci.interventions(self.rows, {"rozpocet"}, None)
        out = [ci.bundle_member(found[0], first, seen), ci.bundle_member(found[1], second, seen)]
        self.assertNotIn("skipped", out[0])
        self.assertIn("súčasť balíka 2 zmien", out[1]["skipped"])
        self.assertEqual((out[1]["day"], out[1]["before"], out[1]["after"]), ("2026-11-19", 50.0, 140.0))

    def test_bundle_stays_out_of_pooled_ratio(self):
        res = run(self.rows, date(2026, 11, 17), self.today, self.daily)
        o = ci.observed(res, True)
        self.assertFalse(o["usable"])
        self.assertTrue(any("balík" in w for w in o["why_not"]))
        self.assertEqual(ci.pooled([o] * ci.POOL_MIN, "rozpocet")["usable"], 0)

    def test_too_early_after_last_change(self):
        res = run(self.rows, date(2026, 11, 17), date(2026, 11, 23), self.daily)
        self.assertIn("po poslednej zmene balíka (2026-11-19)", res["skipped"])

    def test_without_pool_old_behaviour(self):
        found = ci.interventions(self.rows, {"rozpocet"}, None)
        res = ci.evaluate(found[0], self.daily, {}, ci.disturbance_index(self.rows), self.today, 7, 26, True)
        self.assertIn("ďalší zásah (rozpočet) prišiel 2026-11-19", res["skipped"])

    def test_analyze_lists_bundle_once(self):
        with mock.patch.object(ci, "read_archive", return_value=self.rows):
            out = ci.analyze("test", {"customer_id": "1", "metric": "value"}, FakeGa(self.daily),
                             {"rozpocet"}, None, 7, 26, "auto", self.today)
        done = [r for r in out["results"] if "skipped" not in r]
        self.assertEqual(len(done), 1)
        self.assertEqual(done[0]["bundle"]["count"], 2)
        self.assertIn("vyhodnotený spolu pod 2026-11-17", out["results"][1]["skipped"])
        self.assertEqual([o["usable"] for o in out["observations"]], [False])


class BoundaryUnchanged(unittest.TestCase):
    def test_change_seven_days_after_previous_is_evaluated_alone(self):
        """Kurzonline 13. 10. (7 dní po predošlom zásahu) sa vyhodnocoval samostatne s oknom 6 dní; balík to nemení."""
        rows = [budget(date(2026, 10, 6), "20", "30"), budget(date(2026, 10, 13), "30", "40")]
        res = run(rows, date(2026, 10, 13), date(2026, 11, 10), flat(date(2026, 4, 1), date(2026, 11, 9)))
        self.assertNotIn("skipped", res)
        self.assertNotIn("bundle", res)
        self.assertEqual(res["n"], 6)


class MixedLevers(unittest.TestCase):
    def test_mixed_cluster_is_skipped_with_neighbour_lever(self):
        rows = [arch(paka="poloha", pole="geo_target_type_setting.positive_geo_target_type", pred="PRESENCE",
                     po="PRESENCE_OR_INTEREST", day=date(2026, 10, 11)),
                budget(date(2026, 10, 13), "50", "70")]
        res = run(rows, date(2026, 10, 13), date(2026, 11, 20), flat(date(2026, 4, 1), date(2026, 11, 19)))
        self.assertIn("predošlý zásah (poloha) bol 2026-10-11, len 2 dni pred zmenou", res["skipped"])
        self.assertIn("rôzne páky (poloha, rozpočet)", res["skipped"])
        self.assertNotIn("bundle", res)

    def test_next_neighbour_lever_named(self):
        rows = [budget(date(2026, 10, 13), "50", "70"),
                arch(paka="frekvencia", pole="frequency_caps", pred="", po="3", day=date(2026, 10, 15))]
        res = run(rows, date(2026, 10, 13), date(2026, 11, 20), flat(date(2026, 4, 1), date(2026, 11, 19)))
        self.assertIn("ďalší zásah (frekvencia) prišiel 2026-10-15", res["skipped"])


class ControlDominantDay(unittest.TestCase):
    """notebookbazar 12. 10.: 1. 10. tvoril 87 % hodnoty kontroly v okne pred (13 dní po 100 € + 8 700 €)."""

    def setUp(self):
        self.rows = [budget(date(2026, 10, 12), "50", "70")]
        self.daily = flat(date(2026, 4, 1), date(2026, 11, 19), spikes={date(2026, 10, 1): 8700.0})
        self.res = run(self.rows, date(2026, 10, 12), date(2026, 11, 20), self.daily)

    def test_control_outlier_found_with_campaign(self):
        o = self.res["control"]["outliers"]
        self.assertEqual(len(o), 1)
        self.assertEqual((o[0]["day"], o[0]["window"], o[0]["campaign_id"]), ("2026-10-01", "pred", "2"))
        self.assertAlmostEqual(o[0]["share"], 0.87)
        self.assertAlmostEqual(o[0]["campaign_share"], 1.0)
        self.assertEqual(self.res["outliers"], [])   # kampaň so zmenou dominantný deň nemá

    def test_value_row_vs_control_not_used(self):
        text = ci.render(self.res, {"1": "notebooky", "2": "s_conv_sk_brand"}, True, "EUR")
        self.assertIn("KONTROLA: JEDEN DEŇ 2026-10-01 tvorí 87 % hodnoty konverzií kontroly v okne pred", text)
        self.assertIn("z toho s_conv_sk_brand 100 %", text)
        value_row = next(l for l in text.splitlines() if l.startswith("| Kampaň oproti kontrole: hodnota"))
        self.assertIn("neporovnateľné: KONTROLA: JEDEN DEŇ 2026-10-01", value_row)
        cost_row = next(l for l in text.splitlines() if l.startswith("| Kampaň oproti kontrole: náklady"))
        self.assertNotIn("neporovnateľné", cost_row)

    def test_profit_skips_control_comparison(self):
        pv = ci.profit_view(self.res, ci.margin_setup({"margin": 0.3}))
        self.assertNotIn("vs_control", pv)
        self.assertIn("2026-10-01", pv["control_note"])

    def test_no_outlier_without_spike(self):
        res = run(self.rows, date(2026, 10, 12), date(2026, 11, 20), flat(date(2026, 4, 1), date(2026, 11, 19)))
        self.assertEqual(res["control"]["outliers"], [])
        self.assertIn("vs_control", ci.profit_view(res, ci.margin_setup({"margin": 0.3})))


class BrandInControl(unittest.TestCase):
    def test_brand_share_of_control_cost(self):
        daily = flat(date(2026, 10, 1), date(2026, 10, 14))
        daily["3"] = {d: {"cost": 60.0, "clicks": 1, "conv": 0.0, "value": 0.0} for d in daily["2"]}
        names = {"1": "s_conv_sk_notebooky", "2": "s_conv_sk_brand", "3": "s_conv_sk_nonbrand-krmivo"}
        ids = ci.brand_campaign_ids("test", {"brand": ["notebookbazar"]}, names)
        self.assertEqual(ids, {"2"})   # „nonbrand“ brandom nie je
        b = ci.control_brand(daily, ["2", "3"], ids, names, date(2026, 10, 1), date(2026, 10, 14))
        self.assertEqual(b["campaigns"], ["s_conv_sk_brand"])
        self.assertAlmostEqual(b["cost_share"], 0.25)


if __name__ == "__main__":
    unittest.main()

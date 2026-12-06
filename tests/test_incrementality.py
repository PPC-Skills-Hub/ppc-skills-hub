"""Regresné testy k scripts/incrementality.py (inkrementalita, vo vývoji – fáza 1: plan).

Modelové prípady A/A odhadov, rozdelenia regiónov a presnosti IF na vymyslených radoch. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import math
import random
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import incrementality as inc  # noqa: E402


def days_from(start: date, n: int) -> list[date]:
    return [start + timedelta(days=i) for i in range(n)]


class ClassifyTest(unittest.TestCase):
    def test_types(self):
        brand = ["notebookbazar", "notebook bazar"]
        self.assertEqual(inc.classify("s_conv_sk_brand_evergreen", "SEARCH", brand), "brand")
        self.assertEqual(inc.classify("SK | Search | notebookbazar", "SEARCH", brand), "brand")
        self.assertEqual(inc.classify("dg_rmk_sk_kosik", "DEMAND_GEN", brand), "remarketing")
        self.assertEqual(inc.classify("pmax_conv_troas350_sk_reflektory", "PERFORMANCE_MAX", brand), "pmax")
        self.assertEqual(inc.classify("shop_conv_troas450_sk_ziarovky", "SHOPPING", brand), "shopping")
        self.assertEqual(inc.classify("s_conv_troas360_sk_reflektory", "SEARCH", brand), "search")
        self.assertEqual(inc.classify("dg_conv_sk_prospecting", "DEMAND_GEN", brand), "upper")

    def test_remarketing_is_whole_word(self):
        # „rmk“ ako časť iného slova nie je remarketing
        self.assertEqual(inc.classify("shop_conv_sk_formka", "SHOPPING", []), "shopping")


class RegionKeyTest(unittest.TestCase):
    def test_ga4_matches_ads(self):
        self.assertEqual(inc.region_key("Bratislava Region"), inc.region_key("Bratislava Region"))
        self.assertEqual(inc.region_key("Banska Bystrica Region"), "banska bystrica")
        self.assertEqual(inc.region_key("Pest County"), "pest")
        self.assertEqual(inc.region_key("Kraj Vysočina"), "vysocina")


class BlackoutTest(unittest.TestCase):
    def test_overlap(self):
        self.assertTrue(inc.in_blackout(date(2025, 11, 1), date(2025, 11, 20)))
        self.assertTrue(inc.in_blackout(date(2025, 12, 20), date(2026, 1, 10)))
        self.assertFalse(inc.in_blackout(date(2026, 1, 5), date(2026, 3, 1)))
        self.assertFalse(inc.in_blackout(date(2026, 9, 1), date(2026, 11, 14)))


class GeoEstimatesTest(unittest.TestCase):
    def test_common_season_cancels(self):
        # rovnaká sezóna v teste aj kontrole, iná úroveň → odhad 0 v každom okne
        days = days_from(date(2026, 1, 5), 200)
        season = [1 + 0.5 * math.sin(i / 20) for i in range(200)]
        test = [10 * s for s in season]
        control = [25 * s for s in season]
        est = inc.geo_estimates(test, control, days, 28)
        self.assertTrue(est)
        for _, e in est:
            self.assertAlmostEqual(e, 0.0, places=9)

    def test_effect_in_last_window(self):
        # posledných 28 dní test o 20 % nižšie → posledný odhad log(0,8)
        days = days_from(date(2026, 1, 5), 120)
        test = [10.0] * 92 + [8.0] * 28
        control = [20.0] * 120
        est = inc.geo_estimates(test, control, days, 28)
        self.assertEqual(est[0][0], days[-1])
        self.assertAlmostEqual(est[0][1], math.log(0.8), places=9)

    def test_blackout_windows_skipped(self):
        days = days_from(date(2025, 9, 1), 150)          # do 28. 1. 2026
        est = inc.geo_estimates([1.0] * 150, [1.0] * 150, days, 28, step=1)
        for end, _ in est:
            self.assertFalse(inc.in_blackout(end - timedelta(days=28 + 56 - 1), end))


class SwitchbackTest(unittest.TestCase):
    def test_abba(self):
        self.assertEqual(inc.abba(8), [False, True, True, False] * 2)

    def test_linear_trend_cancels(self):
        # lineárny trend: ABBA ho vyruší presne (aj s vynechaným prvým dňom týždňa)
        start = date(2026, 1, 5)                          # pondelok
        days = days_from(start, 70)
        total = [100 + 2 * i for i in range(70)]
        est = inc.switch_estimates(total, days, 4)
        self.assertTrue(est)
        for _, e in est:
            self.assertAlmostEqual(e, 0.0, places=9)

    def test_effect_in_off_weeks(self):
        start = date(2026, 1, 5)
        days = days_from(start, 28)
        pattern = inc.abba(4)
        total = [50.0 * (0.7 if pattern[i // 7] else 1.0) for i in range(28)]
        est = inc.switch_estimates(total, days, 4)
        self.assertEqual(len(est), 1)
        self.assertAlmostEqual(est[0][1], math.log(0.7), places=9)


class NoiseAndSubsetsTest(unittest.TestCase):
    def test_noise_around_zero(self):
        d = date(2026, 1, 1)
        self.assertAlmostEqual(inc.noise([(d, 0.1), (d, -0.1)]), 0.1)
        self.assertAlmostEqual(inc.noise([(d, 0.1), (d, 0.1)]), 0.1)   # posun mimo nuly je tiež šum
        self.assertIsNone(inc.noise([(d, 0.1)]))

    def test_subsets_in_band(self):
        shares = {"A": 0.4, "B": 0.3, "C": 0.2, "D": 0.1}
        subs = inc.candidate_subsets(shares, 0.3, 0.5)
        self.assertTrue(subs)
        for s in subs:
            self.assertTrue(0.3 <= sum(shares[n] for n in s) <= 0.5)
        self.assertIn(frozenset({"A"}), subs)
        self.assertIn(frozenset({"B", "C"}), subs)
        self.assertNotIn(frozenset({"A", "B"}), subs)

    def test_group_series(self):
        t, c = inc.group_series({"A": [1, 2], "B": [3, 4], "C": [5, 6]}, frozenset({"A", "C"}))
        self.assertEqual(t, [6, 8])
        self.assertEqual(c, [3, 4])


class PrecisionTest(unittest.TestCase):
    def test_verdicts(self):
        p = inc.precision(0.10, 0.50)                     # ±1,96 × 0,1 ÷ 0,5 = ±0,39
        self.assertAlmostEqual(p["halfwidth"], 0.392, places=3)
        self.assertEqual(p["verdict"], "hrubý")
        self.assertEqual(inc.precision(0.05, 0.50)["verdict"], "použiteľný")
        self.assertEqual(inc.precision(0.10, 0.20)["verdict"], "nemá zmysel")
        self.assertIsNone(inc.precision(None, 0.5))
        self.assertIsNone(inc.precision(0.1, 0.0))

    def test_shares_from_ga4_not_ads(self):
        # Ads pripisuje brandu 3,5× viac nákupov než GA4 (notebookbazar 10/2026); podiel pre test je z GA4
        c = {"conv": 60.0, "value": 50000.0, "ga4_tr": 17.0, "ga4_rev": 4400.0}
        den = {"tr": 243.0, "rev": 150000.0, "gtr": 69.0, "grev": 40000.0}
        ga4 = inc.campaign_shares(c, den)
        self.assertAlmostEqual(ga4["tr"], 17 / 243)
        self.assertAlmostEqual(ga4["gtr"], 17 / 69)
        self.assertAlmostEqual(ga4["grev"], 4400 / 40000)
        ads = inc.campaign_shares(c, den, source="ads")
        self.assertAlmostEqual(ads["tr"], 60 / 243)
        self.assertGreater(ads["gtr"], ga4["gtr"])

    def test_best_precision_picks_metric_with_share(self):
        # menší šum pri malom podiele môže prehrať s väčším šumom pri veľkom podiele
        options = [("tr", "28 dní", 0.10), ("gtr", "28 dní", 0.15)]
        best = inc.best_precision(options, {"tr": 0.10, "gtr": 0.40})
        self.assertEqual(best["metric"], "gtr")
        self.assertEqual(best["length"], "28 dní")


class NonbrandTest(unittest.TestCase):
    def test_nonbrand_is_not_brand(self):
        # notebookbazar 10/2026: „nonbrand“ v názve sa zaradilo ako brand (aj v landing_page_priority.py)
        self.assertEqual(inc.classify("s_conv_sk_nonbrand-bazar-notebooky_evergreen", "SEARCH", ["notebookbazar"]), "search")
        self.assertEqual(inc.classify("SK | Search | Non-brand", "SEARCH", []), "search")
        self.assertEqual(inc.classify("s_conv_sk_brand_evergreen", "SEARCH", ["notebookbazar"]), "brand")


class EpisodesTest(unittest.TestCase):
    def test_pause_with_return(self):
        clicks = [20.0] * 40 + [0.0] * 3 + [20.0] * 30
        self.assertEqual(inc.find_episodes(clicks), [(40, 42, 20.0)])

    def test_end_is_not_episode(self):
        clicks = [20.0] * 40 + [0.0] * 40
        self.assertEqual(inc.find_episodes(clicks), [])

    def test_one_day_and_small_campaign_ignored(self):
        self.assertEqual(inc.find_episodes([20.0] * 40 + [0.0] + [20.0] * 30), [])
        self.assertEqual(inc.find_episodes([3.0] * 40 + [0.0] * 3 + [3.0] * 30), [])

    def test_too_long_pause_ignored(self):
        self.assertEqual(inc.find_episodes([20.0] * 40 + [0.0] * 40 + [20.0] * 30), [])

    def test_merge_overlapping(self):
        events = inc.merge_episodes({"A": [(10, 12, 50.0)], "B": [(11, 14, 30.0)], "C": [(30, 31, 10.0)]})
        self.assertEqual(len(events), 2)
        self.assertEqual((events[0]["start"], events[0]["end"]), (10, 14))
        self.assertEqual(set(events[0]["campaigns"]), {"A", "B"})


class EpisodeEffectTest(unittest.TestCase):
    def test_weekday_factors(self):
        days = days_from(date(2026, 1, 5), 14)               # dva celé týždne od pondelka
        values = [10, 10, 10, 10, 10, 20, 20] * 2
        f = inc.weekday_factors(values, days)
        self.assertAlmostEqual(f[5] / f[0], 2.0)

    def test_window_and_placebo(self):
        adjusted = [10.0] * 100
        adjusted[50:53] = [7.0, 7.0, 7.0]
        inside, around = inc.window_means(adjusted, 50, 52)
        self.assertAlmostEqual(inside, 7.0)
        self.assertAlmostEqual(around, 10.0)
        placebos = inc.placebo_effects(adjusted, 3, blocked={50, 51, 52})
        self.assertTrue(placebos)
        self.assertTrue(all(abs(p) < 1e-12 for p in placebos))   # bez epizódy sa nič nedeje
        self.assertIsNone(inc.window_means(adjusted, 5, 7))       # okolie nie je celé
        # okolie inej epizódy sa do porovnania nezapočíta
        inside, around = inc.window_means(adjusted, 60, 62, blocked={50, 51, 52})
        self.assertAlmostEqual(around, 10.0)

    def test_interval_centers_on_placebo(self):
        placebos = [0.1 + 0.01 * (i % 21 - 10) for i in range(200)]   # posun +0,1 je systematický
        est, lo, hi = inc.interval(-0.2, placebos)
        self.assertAlmostEqual(est, -0.3, places=2)
        self.assertLess(lo, est)
        self.assertGreater(hi, est)
        self.assertIsNone(inc.interval(0.0, [0.0] * 10))

    def test_implied_if(self):
        # kampane s 40 % výsledku vypnuté úplne, výsledok klesol o 20 % → IF 0,5
        self.assertAlmostEqual(inc.implied_if(math.log(0.8), 0.4), 0.5)
        self.assertIsNone(inc.implied_if(-0.1, 0.0))

    def test_pool(self):
        est, lo, hi = inc.pool([(0.5, 0.3, 0.7), (0.7, 0.5, 0.9)])
        self.assertAlmostEqual(est, 0.6)
        self.assertLess(hi - lo, 0.4)
        self.assertIsNone(inc.pool([(0.5, 0.3, 0.7)]))

    def test_notes(self):
        self.assertTrue(inc.episode_note({"season": True}).startswith("sezóna"))
        self.assertEqual(inc.episode_note({"loss_ga4": 0.3}), "málo dát vo výsledku")
        base = {"change": (0, 0, 0), "loss_ga4": 0.3}
        # IF nad 1 nemusí byť chyba: aj podhodnotená atribúcia (kontrola 26. 10. 2026)
        note = inc.episode_note(dict(base, if_ga4=(2.0, 1.2, 2.8)))
        self.assertIn("súbežná príčina", note)
        self.assertIn("atribúcia", note)
        self.assertEqual(inc.episode_note(dict(base, if_ga4=(0.6, 0.2, 1.0))), "bez zjavného rozporu")
        self.assertIn("malý", inc.episode_note(dict(base, loss_ga4=0.01)))

    def test_pool_only_approved_by_id(self):
        # kontrola: súhrn spájal aj epizódy s výkladom „súbežná príčina“ a zoskupoval podľa názvov
        d = [date(2026, 3, 1), date(2026, 4, 1), date(2026, 5, 1), date(2026, 6, 1)]
        events = [{"start": d[0], "ids": ["1"], "campaigns": ["A"], "if_ga4": (0.5, 0.3, 0.7)},
                  {"start": d[1], "ids": ["1"], "campaigns": ["A (premenovaná)"], "if_ga4": (0.7, 0.5, 0.9)},
                  {"start": d[2], "ids": ["1"], "campaigns": ["A"], "if_ga4": (2.0, 1.2, 2.8)},
                  {"start": d[3], "ids": ["2"], "campaigns": ["B"], "if_ga4": (0.9, 0.1, 1.7)}]
        self.assertEqual(inc.pool_by_campaigns(events, {}), [])          # nič neoverené → žiadny súhrn
        statuses = {d[0].isoformat(): {"status": "použiteľná"}, d[1].isoformat(): {"status": "použiteľná"},
                    d[2].isoformat(): {"status": "vylúčená", "reason": "zmena webu"},
                    d[3].isoformat(): {"status": "použiteľná"}}
        pooled = inc.pool_by_campaigns(events, statuses)
        self.assertEqual(len(pooled), 1)                                 # B má len jednu epizódu
        self.assertAlmostEqual(pooled[0][1][0], 0.6)                     # vylúčená epizóda IF 2,0 nie je v súhrne
        self.assertEqual(pooled[0][2], 2)

    def test_zero_outcome_episode_not_dropped(self):
        # kontrola: nula počas epizódy vypadla (log 0)
        self.assertIsNotNone(inc.log_ratio(0.0, 1.5, 2))
        self.assertLess(inc.log_ratio(0.0, 1.5, 2), 0)
        self.assertAlmostEqual(inc.log_ratio(2.0, 2.0, 3), 0.0)

    def test_missing_days_are_not_zero(self):
        # Search Console bez posledných dní: None, nie nula
        adjusted = [10.0] * 90 + [None] * 10 + [10.0] * 60
        self.assertIsNone(inc.window_means(adjusted, 90, 92))           # okno bez dát sa nehodnotí
        self.assertEqual(inc.window_means(adjusted, 60, 62), (10.0, 10.0))   # okolie dni bez dát vynechá
        days = days_from(date(2026, 1, 5), 160)
        f = inc.weekday_factors(adjusted, days)
        self.assertAlmostEqual(f[0], 1.0)

    def test_weekday_factors_skip_episodes(self):
        days = days_from(date(2026, 1, 5), 28)
        values = [10.0] * 28
        values[0] = 0.0                                                  # pondelok s výpadkom
        self.assertLess(inc.weekday_factors(values, days)[0], 1.0)
        self.assertAlmostEqual(inc.weekday_factors(values, days, skip={0})[0], 1.0)

    def test_placebo_excludes_season(self):
        adjusted = [10.0] * 200
        adjusted[100:110] = [3.0] * 10                                   # „Vianoce“
        season = set(range(100, 110))
        placebos = inc.placebo_effects(adjusted, 3, blocked=set(), excluded=season)
        self.assertTrue(placebos)
        self.assertTrue(all(abs(p) < 1e-12 for p in placebos))

    def test_band_coverage_on_simulated_counts(self):
        # Nulový efekt: Poisson s týždenným rytmom. Pásmo z placeba má pokryť skutočný efekt 0 zhruba v 95 %.
        rng = random.Random(7)

        def poisson(lam):
            limit, k, p = math.exp(-lam), 0, 1.0
            while True:
                p *= rng.random()
                if p <= limit:
                    return k
                k += 1

        days = days_from(date(2025, 1, 6), 400)
        weekly = [1.0, 1.1, 1.1, 1.0, 0.9, 0.7, 0.8]
        hits = total = 0
        for rep in range(4):
            series = [float(poisson(12 * weekly[d.weekday()])) for d in days]
            adj = inc.adjust(series, days, inc.weekday_factors(series, days))
            for s in range(40, 360, 9):
                blocked = set(range(s, s + 3))
                m = inc.window_means(adj, s, s + 2, blocked=blocked)
                iv = inc.interval(inc.log_ratio(m[0], m[1], 3), inc.placebo_effects(adj, 3, blocked))
                total += 1
                hits += iv[1] <= 0 <= iv[2]
        self.assertGreater(hits / total, 0.88)
        self.assertLess(hits / total, 0.995)


class RangeTest(unittest.TestCase):
    def test_required_if(self):
        be = 1.23 / 0.6                                                  # bod zvratu 2,05
        self.assertAlmostEqual(inc.required_if(197.0, be), be / 197.0)   # notebookbazar brand: ~1 %
        self.assertAlmostEqual(inc.required_if(40.0, 50.0, lead=True), 0.8)
        self.assertIsNone(inc.required_if(3.0, None))

    def test_scenario_verdict(self):
        self.assertEqual(inc.scenario_verdict(0.0104, (0.25, 0.5)), "nad bodom zvratu v celom scenári")
        self.assertEqual(inc.scenario_verdict(0.7, (0.6, 0.9)), "rozhoduje IF (scenár ho nevylúči)")
        self.assertEqual(inc.scenario_verdict(0.95, (0.6, 0.9)), "pod bodom zvratu v celom scenári")
        self.assertEqual(inc.scenario_verdict(1.1, None), "pod bodom zvratu aj pri IF 1")
        self.assertEqual(inc.scenario_verdict(0.5, None), "—")

    def test_group_scenario_uses_only_covered(self):
        # kontrola: brand 100 + Demand Gen 900 → faktor brandu sa nesmie uplatniť na celú skupinu
        members = [{"kind": "brand", "value": 100.0, "conv": 1}, {"kind": "upper", "value": 900.0, "conv": 9}]
        scen = inc.group_scenario(members, inc.IF_RANGE, "value")
        self.assertAlmostEqual(scen["coverage"], 0.1)
        full = [{"kind": "brand", "value": 100.0, "conv": 5}, {"kind": "shopping", "value": 300.0, "conv": 1}]
        lo, hi = inc.group_scenario(full, inc.IF_RANGE, "value")["range"]
        self.assertAlmostEqual(lo, (100 * 0.25 + 300 * 0.6) / 400)
        # lead gen sa váži konverziami, nie zmesou peňazí a počtov
        lo_conv, _ = inc.group_scenario(full, inc.IF_RANGE, "conv")["range"]
        self.assertAlmostEqual(lo_conv, (5 * 0.25 + 1 * 0.6) / 6)

    def test_bez_brandu_is_not_brand(self):
        # kontrola: „PMax bez brandu“ sa zaradilo ako brand
        self.assertEqual(inc.classify("PMax bez brandu", "PERFORMANCE_MAX", []), "pmax")
        self.assertEqual(inc.classify("Search brand-excluded", "SEARCH", []), "search")


class OutcomeSpecTest(unittest.TestCase):
    def test_lead_without_definition_has_no_ads_basis(self):
        # kontrola: lead gen porovnával všetky keyEvents GA4 so všetkými konverziami Ads
        spec = inc.outcome_spec({"metric": "conv"}, {})
        self.assertIsNone(spec["ads"])
        self.assertFalse(spec["defined"])
        spec = inc.outcome_spec({"metric": "conv"}, {"outcome": {"ga4_events": ["generate_lead"],
                                                                  "ads_actions": ["Formulár"]}})
        self.assertEqual(spec["ads"], "actions")
        self.assertTrue(spec["defined"])

    def test_eshop_uses_purchases(self):
        spec = inc.outcome_spec({"metric": "value"}, {})
        self.assertEqual(spec["ads"], "purchase")
        self.assertEqual(spec["metrics"][0], "transactions")


if __name__ == "__main__":
    unittest.main()

"""Regresné testy k modelom z 12. 11. 2026 v scripts/stat_models.py a k ich použitiu:

- pelt_segments a rate_drop (detekcia bodov zmeny PELT) a únava kreatívy Demand Gen v display_video_review.py:
  deň, od ktorého je CTR reklamy trvalo pod vrcholom, a odlíšenie od poklesu celej kampane.
- gamma_poisson_prior a shrunk_rate (Empirical Bayes) pri víťazných dopytoch v ngram_search_terms.py: dopyt
  s konverziou z jedného kliku nie je víťaz so 100 % mierou.
Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import random
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import display_video_review as dv  # noqa: E402
import ngram_search_terms as ng  # noqa: E402
import stat_models as sm  # noqa: E402

START = date(2026, 8, 14)


def poisson(rnd: random.Random, mean: float) -> int:
    """Poissonovo číslo bez numpy (Knuth po častiach, stredná hodnota do stoviek)."""
    total, left = 0, mean
    while left > 0:
        step = min(left, 30.0)
        limit, k, p = pow(2.718281828459045, -step), 0, 1.0
        while True:
            p *= rnd.random()
            if p <= limit:
                break
            k += 1
        total, left = total + k, left - step
    return total


def ctr_days(rates, impressions=5000, seed=1, noise=0.15):
    """Denné (deň, zobrazenia, kliky). rates: [(počet dní, CTR)]. Víkend má o 20 % nižšie CTR a každý deň
    náhodný posun ±noise (mix kanálov), aby rad kolísal viac než čistý Poisson."""
    rnd = random.Random(seed)
    out, i = [], 0
    for n, rate in rates:
        for _ in range(n):
            d = START + timedelta(days=i)
            r = rate * (0.8 if d.weekday() >= 5 else 1.0) * (1 + rnd.uniform(-noise, noise))
            out.append((d, float(impressions), float(poisson(rnd, impressions * r))))
            i += 1
    return out


class Pelt(unittest.TestCase):
    def test_drop_found_near_true_day(self):
        found = sm.rate_drop(ctr_days([(60, 0.015), (30, 0.009)]), 100)
        self.assertIsNotNone(found)
        self.assertLessEqual(abs((found["since"] - (START + timedelta(days=60))).days), 3)
        self.assertAlmostEqual(found["change"], -0.40, delta=0.08)
        self.assertGreaterEqual(found["days"], 27)

    def test_stable_series_has_no_drop(self):
        for seed in range(1, 9):                       # víkendy a denný šum nie sú zlom
            self.assertIsNone(sm.rate_drop(ctr_days([(90, 0.012)], seed=seed), 100), seed)

    def test_rise_is_not_a_drop(self):
        self.assertIsNone(sm.rate_drop(ctr_days([(45, 0.008), (45, 0.014)]), 100))

    def test_small_drop_under_threshold(self):
        self.assertIsNone(sm.rate_drop(ctr_days([(45, 0.0150), (45, 0.0135)]), 100))   # −10 %

    def test_two_steps_counted_from_first_step_over_threshold(self):
        found = sm.rate_drop(ctr_days([(30, 0.020), (30, 0.014), (30, 0.010)]), 100)
        self.assertIsNotNone(found)
        self.assertLessEqual(abs((found["since"] - (START + timedelta(days=30))).days), 3)

    def test_dip_that_recovered_is_not_reported(self):
        self.assertIsNone(sm.rate_drop(ctr_days([(40, 0.015), (20, 0.008), (30, 0.015)]), 100))

    def test_launch_week_spike_is_not_the_peak(self):
        # OSVETA 9/2026: prvý týždeň 2,80 %, potom 27 dní 2,19 %. Usadenie po spustení nie je únava.
        self.assertIsNone(sm.rate_drop(ctr_days([(7, 0.028), (53, 0.0215)]), 100))
        # Týždňový výkyv uprostred (2,28 → 2,72 → 2,16 %) tiež nie.
        self.assertIsNone(sm.rate_drop(ctr_days([(20, 0.0228), (7, 0.0272), (10, 0.0216)]), 100))

    def test_little_data_is_skipped(self):
        self.assertIn("skipped", sm.rate_drop(ctr_days([(20, 0.015)]), 100))
        self.assertIn("skipped", sm.rate_drop(ctr_days([(60, 0.015)], impressions=50), 100))

    def test_segments_cover_whole_series(self):
        days = ctr_days([(60, 0.015), (30, 0.009)])
        segments = sm.pelt_segments(days)
        self.assertEqual(sum(s["days"] for s in segments), 90)
        self.assertEqual(segments[0]["start"], days[0][0])
        self.assertEqual(segments[-1]["end"], days[-1][0])
        self.assertTrue(all(s["days"] >= sm.PELT_MIN_SEGMENT for s in segments))


def objective(days, cuts, penalty=sm.PELT_PENALTY):
    """Účelová funkcia pelt_segments pre dané delenie [(i, j)]: súčet cien úsekov + pokuta za každý bod zmeny."""
    phi, beta = sm._dispersion(days), penalty * sm.math.log(max(len(days), 2))
    total = 0.0
    for k, (i, j) in enumerate(cuts):
        x, c = sum(d[1] for d in days[i:j]), sum(d[2] for d in days[i:j])
        total += (0.0 if c <= 0 else -2.0 * (c * sm.math.log(c / x) - c) / phi) + (beta if k else 0.0)
    return total


def all_partitions(n, min_segment, start=0):
    """Všetky delenia [start, n) na úseky dlhé aspoň min_segment (hrubá sila, len na krátke rady)."""
    if n - start < min_segment:
        return
    yield [(start, n)]
    for cut in range(start + min_segment, n - min_segment + 1):
        for rest in all_partitions(n, min_segment, cut):
            yield [(start, cut)] + rest


def as_cuts(segments):
    cuts, i = [], 0
    for s in segments:
        cuts.append((i, i + s["days"]))
        i += s["days"]
    return cuts


class PeltOptimal(unittest.TestCase):
    """Kontrola 19. 11. 2026, bod 5: orezávanie PELT pri minimálnej dĺžke úseku vyradilo začiatok, ktorý
    neskôr vyhral. Delenie musí mať najnižšiu účelovú funkciu zo všetkých prípustných delení."""

    def test_codex_series_is_one_segment(self):
        clicks = [10, 5, 1, 40, 1, 5, 3, 1, 10, 10, 5, 3, 10, 10, 40, 20, 10, 40, 5, 40, 20, 10, 5, 1, 1, 5, 20, 1, 40,
                  40, 5, 20, 5, 5, 40]
        days = [(date(2026, 1, 1) + timedelta(days=i), 1000.0, float(c)) for i, c in enumerate(clicks)]
        segments = sm.pelt_segments(days)
        self.assertEqual(as_cuts(segments), [(0, 35)])        # orezávanie dávalo [0:14], [14:35]: 661,24 > 658,26
        self.assertAlmostEqual(objective(days, as_cuts(segments)), 658.255374, places=5)

    def test_matches_brute_force(self):
        rnd = random.Random(7)
        for t in range(150):
            n, min_seg = rnd.randint(8, 24), rnd.choice([2, 3, 4, 5])
            cut = rnd.randint(1, n - 1)
            days = [(START + timedelta(days=i), float(rnd.choice([200, 1000, 3000])),
                     float(poisson(rnd, 30 * (0.5 if i >= cut and rnd.random() < 0.8 else 1.0))))
                    for i in range(n)]
            got = objective(days, as_cuts(sm.pelt_segments(days, min_segment=min_seg, penalty=1.0)), penalty=1.0)
            best = min(objective(days, p, penalty=1.0) for p in all_partitions(n, min_seg))
            self.assertAlmostEqual(got, best, places=6, msg=f"rad {t}: n={n}, min={min_seg}")


def with_conv(days):
    return [(d, i, c, 0.0) for d, i, c in days]


class CreativeFatigue(unittest.TestCase):
    def test_one_tired_ad_among_stable(self):
        ads = {1: with_conv(ctr_days([(60, 0.015), (30, 0.009)], seed=1)),
               2: with_conv(ctr_days([(90, 0.012)], seed=2)),
               3: with_conv(ctr_days([(90, 0.013)], seed=3))}
        drops = [f for f in dv.creative_fatigue(ads) if "skipped" not in f]
        self.assertEqual([(f["ad_id"], f["metric"]) for f in drops], [(1, "ctr")])
        self.assertFalse(drops[0]["shared"])
        self.assertFalse(drops[0]["alone"])

    def test_whole_campaign_drop_is_shared(self):
        ads = {i: with_conv(ctr_days([(60, 0.015), (30, 0.009)], seed=i)) for i in (1, 2, 3)}
        drops = [f for f in dv.creative_fatigue(ads) if "skipped" not in f]
        self.assertEqual(len(drops), 3)
        self.assertTrue(all(f["shared"] for f in drops))

    def test_single_ad_cannot_be_compared(self):
        drops = [f for f in dv.creative_fatigue({1: with_conv(ctr_days([(60, 0.015), (30, 0.009)]))})
                 if "skipped" not in f]
        self.assertTrue(drops[0]["alone"])
        self.assertFalse(drops[0]["shared"])

    def test_conversion_rate_needs_volume(self):
        ads = {1: with_conv(ctr_days([(90, 0.012)]))}                 # bez konverzií: CVR nehodnotené, nie nález
        cvr = [f for f in dv.creative_fatigue(ads) if f["metric"] == "cvr"]
        self.assertEqual(len(cvr), 1)
        self.assertIn("skipped", cvr[0])


class Automation(unittest.TestCase):
    def test_generated_videos_are_flagged(self):
        # Pekarex 12. 11. 2026: multi-asset reklama s dizajnovými verziami a videami z obrázkov.
        a = dv.automation_summary({"GENERATE_ANIMATED_IMAGES_FROM_OTHER_ASSETS": "OPTED_OUT",
                                   "GENERATE_DESIGN_VERSIONS_FOR_IMAGES": "OPTED_IN",
                                   "GENERATE_VIDEOS_FROM_OTHER_ASSETS": "OPTED_IN"})
        self.assertEqual(len(a["on"]), 2)
        self.assertEqual(a["warn"], ["videá poskladané z obrázkov"])

    def test_all_off_and_unknown(self):
        off = dv.automation_summary({"OVERLAY_TEXT_ON_VIDEOS": "OPTED_OUT", "GENERATE_SHORTER_YOUTUBE_VIDEOS": "OPTED_OUT"})
        self.assertEqual((off["on"], off["warn"], off["known"]), ([], [], True))
        self.assertFalse(dv.automation_summary({})["known"])          # carousel: bez nastavení, nie „vypnuté“
        new = dv.automation_summary({"SOMETHING_NEW": "OPTED_IN", "OVERLAY_TEXT_ON_VIDEOS": "OPTED_IN"})
        self.assertIn("SOMETHING_NEW", new["on"])
        self.assertEqual(new["warn"], ["text cez video"])


def term(clicks, conv, campaign=1):
    return {"campaign_id": campaign, "clicks": clicks, "conversions": float(conv)}


class TermShrinkage(unittest.TestCase):
    def pool(self):
        """Kampaň s mierou 4 %: 200 bežných dopytov okolo priemeru, pár naozaj lepších a horších s veľa klikmi."""
        rnd = random.Random(7)
        terms = [term(c, poisson(rnd, c * 0.04)) for c in [rnd.randint(1, 40) for _ in range(200)]]
        terms += [term(300, 30), term(400, 36), term(350, 2), term(500, 4)]
        return terms

    def test_one_click_one_conversion_stays_at_campaign(self):
        lucky, proven, pool = term(1, 1), term(300, 30), self.pool()
        prior = ng.shrink_terms([lucky, proven], {1: 0.04}, pool + [lucky])
        self.assertEqual((prior["with_spread"], prior["assessed"]), (1, 1))
        self.assertTrue(lucky["cvr_spread"])
        self.assertEqual(lucky["cvr_raw"], 1.0)
        self.assertLess(lucky["cvr_eb"], 0.10)                       # surových 100 % je náhoda
        self.assertGreater(proven["cvr_eb"], 0.08)                   # 30 z 300 ostáva blízko svojich 10 %
        self.assertGreater(proven["cvr_eb"], lucky["cvr_eb"])

    def test_checkmark_needs_two_conversions_and_rate_at_campaign(self):
        good, slow, single = term(40, 4), term(120, 2), term(3, 1)
        ng.shrink_terms([good, slow, single], {1: 0.04}, self.pool())
        self.assertTrue(ng.strong_winner(good))
        self.assertFalse(ng.strong_winner(slow))                     # 2 konverzie, ale 1,7 % pri kampani 4 %
        self.assertFalse(ng.strong_winner(single))

    def test_no_spread_means_campaign_rate(self):
        pool = [term(100, 4) for _ in range(20)]
        t = term(2, 1)
        prior = ng.shrink_terms([t], {1: 0.04}, pool)
        self.assertEqual(prior["with_spread"], 0)
        self.assertFalse(t["cvr_spread"])
        self.assertAlmostEqual(t["cvr_eb"], 0.04, places=6)

    def test_spread_in_one_campaign_is_not_lost_in_account(self):
        # notebookbazar 12. 11. 2026: v brande sa dopyty líšia (2 % oproti 10 %), nebrand je v rámci náhody. V súčte za účet
        # vyšlo „nelíšia sa“; odhad po kampaniach rozdiel v brande nájde a nebrand nechá pri miere kampane.
        brand = [term(520, 11, 2), term(60, 6, 2), term(80, 9, 2), term(40, 5, 2), term(30, 3, 2), term(25, 3, 2)]
        pool = [term(100, 4) for _ in range(20)] + brand
        weak, other = term(520, 11, 2), term(100, 4)
        cvr = ng.visible_cvr(pool)
        prior = ng.shrink_terms([weak, other], cvr, pool)
        self.assertEqual((prior["with_spread"], prior["assessed"]), (1, 2))
        self.assertLess(weak["cvr_eb"], cvr[2] * 0.7)                # „víťaz“ podľa počtu konverzií je pod kampaňou
        self.assertFalse(ng.strong_winner(weak))
        self.assertFalse(other["cvr_spread"])
        self.assertTrue(ng.strong_winner(other))

    def test_conversion_without_click_does_not_crash(self):
        # Svetloshop SK 12. 11. 2026: dopyt s 1 konverziou a 0 klikmi (konverzia z kliku pred oknom) zhodil výpis.
        t = term(0, 1)
        ng.shrink_terms([t], {1: 0.04}, self.pool())
        self.assertIsNone(t["cvr_raw"])
        self.assertIsNone(t["cvr_eb"])
        self.assertFalse(ng.strong_winner(t))

    def test_visible_rate_per_campaign_with_fallback(self):
        pool = [term(1000, 40, campaign=1), term(50, 2, campaign=2)]
        cvr = ng.visible_cvr(pool)
        self.assertAlmostEqual(cvr[1], 0.04)
        self.assertAlmostEqual(cvr[2], 42 / 1050)                    # 2 konverzie z 50 klikov: miera všetkých spolu
        low = ng.visible_cvr([term(1000, 100, campaign=1), term(600, 2, campaign=2)])
        self.assertAlmostEqual(low[2], 2 / 600)                      # veľa klikov, málo konverzií: vlastná nízka miera

    def test_campaign_without_rate_keeps_old_rule(self):
        t = term(10, 2, campaign=9)
        ng.shrink_terms([t], {1: 0.04}, self.pool())
        self.assertIsNone(t["cvr_eb"])
        self.assertTrue(ng.strong_winner(t))


if __name__ == "__main__":
    unittest.main()

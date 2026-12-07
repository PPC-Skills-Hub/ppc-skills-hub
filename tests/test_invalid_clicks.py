"""Regresné testy k scripts/invalid_clicks.py a k stavu slov v scripts/quality_score.py (časť 7). Bez API a bez zápisov."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import invalid_clicks as ic  # noqa: E402
import quality_score as qs  # noqa: E402


def day(cid, d, clicks, invalid, name=None, channel="SEARCH", cost=1.0):
    return {"id": cid, "name": name or f"kampan-{cid}", "channel": channel, "date": d,
            "clicks": float(clicks), "invalid": float(invalid), "cost": cost}


class Rate(unittest.TestCase):
    def test_rate_is_share_of_all_clicks(self):
        # Miera = neplatné ÷ (platené + neplatné), nie neplatné ÷ platené.
        self.assertAlmostEqual(ic.invalid_rate(75, 25), 0.25)

    def test_no_clicks_has_no_rate(self):
        self.assertIsNone(ic.invalid_rate(0, 0))


class Campaigns(unittest.TestCase):
    def test_campaign_is_compared_with_rest_of_account(self):
        # Veľká kampaň by oproti účtu VRÁTANE seba vyšla len na 3,1×; oproti zvyšku je to 6,9×.
        days = [day("1", "2026-11-10", 963, 310), day("2", "2026-11-10", 4755, 174, channel="SHOPPING")]
        account, rows = ic.campaign_table(days)
        self.assertAlmostEqual(account["rate"], 484 / 6202)
        top = rows[0]
        self.assertEqual(top["id"], "1")
        self.assertAlmostEqual(top["rate"], 310 / 1273)
        self.assertAlmostEqual(top["rest_rate"], 174 / 4929)
        self.assertTrue(top["flag"])
        self.assertFalse(rows[1]["flag"])

    def test_few_invalid_clicks_are_not_flagged(self):
        # 10 % pri 1 neplatnom kliku z 10 je šum, hoci násobok je vysoký.
        days = [day("1", "2026-11-10", 9, 1), day("2", "2026-11-10", 990, 10)]
        _, rows = ic.campaign_table(days)
        small = next(r for r in rows if r["id"] == "1")
        self.assertGreater(small["ratio"], ic.CAMPAIGN_RATIO)
        self.assertFalse(small["flag"])

    def test_single_campaign_has_no_rest(self):
        _, rows = ic.campaign_table([day("1", "2026-11-10", 100, 50)])
        self.assertIsNone(rows[0]["ratio"])
        self.assertFalse(rows[0]["flag"])

    def test_days_are_summed_per_campaign(self):
        _, rows = ic.campaign_table([day("1", "2026-11-10", 10, 2), day("1", "2026-11-11", 30, 8)])
        self.assertEqual((rows[0]["clicks"], rows[0]["invalid"]), (40.0, 10.0))


class Spikes(unittest.TestCase):
    def setUp(self):
        # Kampaň: 29 pokojných dní po 2 neplatných zo 100 a jeden deň 40 z 80. Miera za okno 98 / 2 980 = 3,3 %.
        self.days = [day("1", f"2026-11-{d:02d}", 98, 2) for d in range(1, 30)] + [day("1", "2026-11-30", 40, 40)]
        _, self.campaigns = ic.campaign_table(self.days)

    def test_spike_day_found(self):
        spikes = ic.spike_days(self.days, self.campaigns)
        self.assertEqual([s["date"] for s in spikes], ["2026-11-30"])
        self.assertAlmostEqual(spikes[0]["rate"], 0.5)

    def test_below_minimum_invalid_is_not_a_spike(self):
        # 9 neplatných z 10 klikov je vysoká miera, ale pod prahom počtu.
        days = self.days[:29] + [day("1", "2026-11-30", 1, 9)]
        _, campaigns = ic.campaign_table(days)
        self.assertEqual(ic.spike_days(days, campaigns), [])

    def test_high_but_steady_rate_is_not_a_spike(self):
        # Kampaň s trvalo vysokou mierou (25 % každý deň) nemá deň so skokom: skok sa meria oproti vlastnej miere.
        days = [day("1", f"2026-11-{d:02d}", 60, 20) for d in range(1, 31)]
        _, campaigns = ic.campaign_table(days)
        self.assertEqual(ic.spike_days(days, campaigns), [])

    def test_exactly_double_counts(self):
        days = [day("1", "2026-11-01", 90, 10), day("1", "2026-11-02", 270, 10), day("1", "2026-11-03", 56, 14)]
        _, campaigns = ic.campaign_table(days)        # miera okna 34 / 450; deň 3: 14 / 70 = 0,2
        self.assertAlmostEqual(campaigns[0]["rate"], 34 / 450)
        self.assertEqual([s["date"] for s in ic.spike_days(days, campaigns)], ["2026-11-03"])


def word(text, reasons, cost=0.0):
    return {"text": text, "reasons": reasons, "cost": cost}


class KeywordStatus(unittest.TestCase):
    def test_prefix_is_stripped(self):
        self.assertEqual(qs.reason_key("AD_GROUP_CRITERION_LOW_QUALITY"), "LOW_QUALITY")
        self.assertEqual(qs.reason_key("CAMPAIGN_CRITERION_NEGATIVE"), "CAMPAIGN_CRITERION_NEGATIVE")

    def test_grouped_by_reason_and_sorted_by_cost(self):
        # Počet slov by dal navrch „zriedka zobrazované“; rozhodujú náklady.
        words = [word(f"chvost {i}", ["AD_GROUP_CRITERION_RARELY_SERVED"]) for i in range(36)]
        words += [word("solárne panely", ["AD_GROUP_CRITERION_LOW_QUALITY"], 164.0),
                  word("klimatizacia", ["AD_GROUP_CRITERION_LOW_QUALITY"], 69.0)]
        out = qs.status_summary(words)
        self.assertEqual([g["reason"] for g in out], ["LOW_QUALITY", "RARELY_SERVED"])
        self.assertEqual((out[0]["count"], out[0]["cost"]), (2, 233.0))
        self.assertEqual(out[0]["words"][0]["text"], "solárne panely")
        self.assertEqual(out[1]["count"], 36)
        self.assertEqual(len(out[1]["words"]), qs.STATUS_EXAMPLES)

    def test_word_with_two_reasons_is_in_both_rows(self):
        out = qs.status_summary([word("x", ["AD_GROUP_CRITERION_LOW_QUALITY", "AD_GROUP_CRITERION_BELOW_FIRST_PAGE_BID"], 5.0)])
        self.assertEqual({g["reason"] for g in out}, {"LOW_QUALITY", "BELOW_FIRST_PAGE_BID"})
        self.assertTrue(all(g["count"] == 1 and g["cost"] == 5.0 for g in out))

    def test_unknown_reason_is_kept_raw(self):
        # Hodnota, ktorú skript nepozná, sa nesmie stratiť ani premenovať.
        out = qs.status_summary([word("x", ["AD_GROUP_CRITERION_NOVY_DOVOD"]), word("y", ["UNKNOWN"])])
        self.assertEqual({g["reason"] for g in out}, {"NOVY_DOVOD", "UNKNOWN"})

    def test_blocking_reasons_before_soft_ones_at_equal_cost(self):
        out = qs.status_summary([word("a", ["AD_GROUP_CRITERION_RARELY_SERVED"]),
                                 word("b", ["AD_GROUP_CRITERION_DISAPPROVED"])])
        self.assertEqual([g["reason"] for g in out], ["DISAPPROVED", "RARELY_SERVED"])


if __name__ == "__main__":
    unittest.main()

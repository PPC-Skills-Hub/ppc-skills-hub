"""Regresné testy k verdiktu ZVÝŠIŤ CIEĽ v scripts/budget_advisor.py (21. 10. 2026).

Cesta „viac zisku“ Target ROAS: kampaň prekonáva tROAS o 30 %+, rozpočet ju nebrzdí a na hodnotení
stráca málo → rozpočet ostáva, cieľ ide hore o 10–20 %, nie nad 90 % dosiahnutého ROAS. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import budget_advisor as ba  # noqa: E402
import change_impact as ci  # noqa: E402


def campaign(**overrides) -> dict:
    """Kampaň s vlastným tROAS 400 %, 60 konverziami, ktorú rozpočet nebrzdí a ktorá cieľ prekonáva o 40 %."""
    base = {"budget": 100.0, "reasons": [], "lost_budget": 0.05, "lost_rank": 0.10, "utilization": 0.8,
            "daily_cost": 80.0, "portfolio": None, "brand_tis": False,
            "main": {"conv": 60.0, "cost": 2400.0, "clicks": 3000.0, "value": 13440.0},
            "target_kind": "roas", "target": 4.0, "target_source": "kampaň", "ratio_main": 1.4, "ratio_recent": 1.3}
    return {**base, **overrides}


class RaiseTarget(unittest.TestCase):
    def test_overperformer_gets_raise(self):
        verdict, reason = ba.decide_lever(campaign())
        self.assertEqual(verdict, "ZVÝŠIŤ CIEĽ")
        self.assertIn("tROAS na 440–480 %", reason)            # +10 až +20 %; 90 % z 560 % = 504 %, strop je +20 %

    def test_step_capped_at_90_percent_of_achieved(self):
        _, reason = ba.decide_lever(campaign(ratio_main=1.3, ratio_recent=1.25))
        self.assertIn("tROAS na 440–468 %", reason)            # 90 % z 520 % = 468 %

    def test_rank_loss_means_loosen_not_raise(self):
        self.assertEqual(ba.decide_lever(campaign(lost_rank=0.3))[0], "UVOĽNIŤ CIEĽ")

    def test_budget_limited_means_budget(self):
        self.assertEqual(ba.decide_lever(campaign(lost_budget=0.3))[0], "ZVÝŠIŤ ROZPOČET")

    def test_below_threshold_is_nothing(self):
        self.assertEqual(ba.decide_lever(campaign(ratio_main=1.25))[0], "NIČ")
        self.assertEqual(ba.decide_lever(campaign(ratio_recent=1.1))[0], "NIČ")

    def test_too_few_conversions(self):
        c = campaign(main={"conv": 40.0, "cost": 2400.0, "clicks": 3000.0, "value": 13440.0})
        verdict, reason = ba.decide_lever(c)
        self.assertEqual(verdict, "NIČ")
        self.assertIn("aspoň 50 konverzií", reason)

    def test_portfolio_volume_counts(self):
        c = campaign(main={"conv": 20.0, "cost": 800.0, "clicks": 1000.0, "value": 4480.0}, target_source="portfólio",
                     portfolio="p", portfolio_name="Shopping", pool_conv=80.0, pool_size=3)
        verdict, reason = ba.decide_lever(c)
        self.assertEqual(verdict, "ZVÝŠIŤ CIEĽ")
        self.assertIn("všetkých 3", reason)

    def test_dominant_day_blocks(self):
        verdict, reason = ba.decide_lever(campaign(dominant=("2026-10-01", 0.6, 8000.0)))
        self.assertEqual(verdict, "NIČ")
        self.assertIn("jednom dni", reason)

    def test_tcpa_only_note(self):
        verdict, reason = ba.decide_lever(campaign(target_kind="cpa", target=20.0))
        self.assertEqual(verdict, "NIČ")
        self.assertIn("lead gene", reason)

    def test_account_goal_never_raised(self):
        self.assertEqual(ba.decide_lever(campaign(target_source="účet"))[0], "NIČ")

    def test_underspending_mentions_volume(self):
        verdict, reason = ba.decide_lever(campaign(utilization=0.4))
        self.assertEqual(verdict, "ZVÝŠIŤ CIEĽ")
        self.assertIn("míňa len 40 % rozpočtu", reason)


class RaisePricing(unittest.TestCase):
    def priced(self, **minfo):
        c = campaign()
        c["verdict"], c["reason"] = ba.decide(c, ba.date(2026, 10, 21))
        return ba.raise_pricing(c, ci.margin_setup(minfo))

    def test_with_margin(self):
        # marža 50 %: (4 × 0,5 − 1) ÷ (4,4 × 0,5 − 1) − 1 = −17 %, pri 480 % −29 %
        self.assertIn("klesnúť najviac o 17–29 %", self.priced(margin=0.5))

    def test_target_below_breakeven(self):
        self.assertIn("pod bodom zvratu 492 %", self.priced(margin=0.25, value_vat=1.23))

    def test_without_margin(self):
        text = self.priced()
        self.assertIn("na nule pri marži 25 %", text)
        self.assertIn("bez marže spočítať nedá", text)

    def test_only_for_raise(self):
        self.assertEqual(ba.raise_pricing(dict(campaign(), underlying="NIČ"), ci.margin_setup({"margin": 0.5})), "")


class PmaxBudget(unittest.TestCase):
    """PMax stratu zobrazení pre rozpočet takmer nehlási: brzdu spoznáme podľa čerpania."""

    def test_pmax_full_spend_counts_as_limited(self):
        verdict, reason = ba.decide_lever(campaign(channel="PERFORMANCE_MAX", utilization=0.97))
        self.assertEqual(verdict, "ZVÝŠIŤ ROZPOČET")
        self.assertIn("míňa 97 % rozpočtu", reason)

    def test_search_full_spend_is_not_limited(self):
        self.assertEqual(ba.decide_lever(campaign(channel="SEARCH", utilization=0.97))[0], "ZVÝŠIŤ CIEĽ")

    def test_pmax_on_shared_budget_not_by_spend(self):
        c = campaign(channel="PERFORMANCE_MAX", utilization=0.97, shared=True)
        self.assertEqual(ba.decide_lever(c)[0], "ZVÝŠIŤ CIEĽ")

    def test_pmax_below_full_spend(self):
        self.assertEqual(ba.decide_lever(campaign(channel="PERFORMANCE_MAX", utilization=0.9))[0], "ZVÝŠIŤ CIEĽ")

    def test_pmax_full_spend_below_target(self):
        c = campaign(channel="PERFORMANCE_MAX", utilization=0.98, ratio_main=0.7, ratio_recent=0.7)
        self.assertEqual(ba.decide_lever(c)[0], "ROZPOČET NEPRIDÁVAŤ")


class BlackFriday(unittest.TestCase):
    def test_window_with_black_friday(self):
        # 2026: Black Friday 27. 11. → týždeň 20. 11. až 30. 11.
        self.assertEqual(ba.sale_window(ba.date(2026, 11, 10), ba.date(2026, 12, 9)),
                         (ba.date(2026, 11, 20), ba.date(2026, 11, 30)))

    def test_window_without_black_friday(self):
        self.assertIsNone(ba.sale_window(ba.date(2026, 9, 18), ba.date(2026, 10, 17)))
        self.assertIsNone(ba.sale_window(ba.date(2026, 12, 2), ba.date(2026, 12, 31)))

    def test_window_across_new_year(self):
        self.assertIsNone(ba.sale_window(ba.date(2026, 12, 15), ba.date(2027, 1, 13)))
        self.assertEqual(ba.sale_window(ba.date(2025, 11, 1), ba.date(2025, 11, 30))[0], ba.date(2025, 11, 21))


if __name__ == "__main__":
    unittest.main()

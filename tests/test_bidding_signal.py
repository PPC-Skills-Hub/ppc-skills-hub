"""Regresné testy k signálu pre bidding v scripts/budget_advisor.py (16. 10. 2026).

Mäkké konverzie mimo verdiktu (Svetloshop HU: košík v konverziách), stav stratégie podľa Googlu, dlhšia čakacia
doba pri neskorých konverziách, portfólio a zmrazenie. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import budget_advisor as ba  # noqa: E402

TODAY = date(2026, 10, 16)


def campaign(**overrides) -> dict:
    """Kampaň s vlastným tCPA, ktorú rozpočet nebrzdí a ktorá cieľ plní presne."""
    base = {"budget": 20.0, "reasons": [], "lost_budget": 0.0, "lost_rank": 0.1, "utilization": 0.8,
            "daily_cost": 16.0, "portfolio": None, "brand_tis": False,
            "main": {"conv": 40.0, "cost": 480.0, "clicks": 300.0}, "target_kind": "cpa", "target": 12.0,
            "target_source": "kampaň", "ratio_main": 1.0, "ratio_recent": 1.0}
    return {**base, **overrides}


class SoftConversions(unittest.TestCase):
    def test_soft_removed_from_daily(self):
        day = date(2026, 10, 1)
        daily = {"1": {day: {"cost": 10.0, "clicks": 5, "conv": 5.0, "value": 300.0}}}
        ba.remove_soft(daily, {"1": {day: {"conv": 4.0, "value": 4.0}}})
        self.assertEqual(daily["1"][day]["conv"], 1.0)
        self.assertEqual(daily["1"][day]["value"], 296.0)

    def test_soft_never_negative(self):
        day = date(2026, 10, 1)
        daily = {"1": {day: {"cost": 10.0, "clicks": 5, "conv": 1.0, "value": 0.0}}}
        ba.remove_soft(daily, {"1": {day: {"conv": 2.0, "value": 1.0}}})
        self.assertEqual(daily["1"][day]["conv"], 0.0)
        self.assertEqual(daily["1"][day]["value"], 0.0)

    def test_inflated_campaign_falls_under_threshold(self):
        # 40 „konverzií“, z toho 25 košíkov: po odpočte 15 skutočných, teda pod prahom 30 pre cieľ.
        verdict, reason = ba.decide(campaign(main={"conv": 15.0, "cost": 480.0, "clicks": 300.0}), TODAY)
        self.assertEqual(verdict, "MÁLO DÁT")


class GoogleStatus(unittest.TestCase):
    def test_misconfigured_goes_first(self):
        verdict, reason = ba.decide(campaign(system_status="MISCONFIGURED_CONVERSION_TYPES",
                                             last_change=(TODAY, ["troas"])), TODAY)
        self.assertEqual(verdict, "PREVERIŤ")
        self.assertIn("MISCONFIGURED_CONVERSION_TYPES", reason)

    def test_learning_status_waits(self):
        verdict, _ = ba.decide(campaign(system_status="LEARNING_NEW"), TODAY)
        self.assertEqual(verdict, "ČAKAŤ")

    def test_cpc_ceiling_note(self):
        note = ba.status_note(campaign(system_status="LIMITED_BY_CPC_BID_CEILING", cap=1.6, lost_rank=0.44))
        self.assertIn("strop CPC 1,60", note)
        self.assertIn("1,60 pri priemernom CPC 1,60", note)
        self.assertIn("44 %", note)
        self.assertEqual(ba.status_note(campaign(system_status="ENABLED")), "")


class LateConversions(unittest.TestCase):
    def test_late_share_extends_cooldown(self):
        c = campaign(last_change=(date(2026, 10, 1), ["rozpocet"]), late_share=0.25)
        verdict, reason = ba.decide(c, TODAY)          # 14 + 7 dní → do 22. 10.
        self.assertEqual(verdict, "ČAKAŤ")
        self.assertIn("21 dní", reason)
        self.assertEqual(c["wait_until"], date(2026, 10, 22))

    def test_short_lag_keeps_standard_cooldown(self):
        verdict, _ = ba.decide(campaign(last_change=(date(2026, 10, 1), ["rozpocet"]), late_share=0.1), TODAY)
        self.assertNotEqual(verdict, "ČAKAŤ")          # 14 dní od 1. 10. uplynulo 15. 10.


class Portfolio(unittest.TestCase):
    def test_pool_volume_decides_threshold(self):
        # Kampaň má sama 12 konverzií, portfólio spolu 45: prah 30 sa ráta za portfólio.
        c = campaign(target_source="portfólio", portfolio="customers/1/biddingStrategies/2", pool_conv=45.0,
                     pool_size=3, main={"conv": 12.0, "cost": 144.0, "clicks": 100.0})
        self.assertNotEqual(ba.decide_lever(c)[0], "MÁLO DÁT")
        self.assertEqual(ba.decide_lever(dict(c, pool_conv=20.0))[0], "MÁLO DÁT")

    def test_loosen_mentions_portfolio(self):
        c = campaign(target_source="portfólio", portfolio="p", portfolio_name="Reflektory SEA", pool_conv=60.0,
                     pool_size=2, lost_rank=0.5, ratio_main=2.0, ratio_recent=2.0)
        verdict, reason = ba.decide_lever(c)
        self.assertEqual(verdict, "UVOĽNIŤ CIEĽ")
        self.assertIn("portfóliu Reflektory SEA", reason)
        self.assertIn("všetkých 2", reason)

    def test_portfolio_without_target_is_like_campaign_without_target(self):
        c = campaign(portfolio="p", target_kind=None, target=None, target_source=None, utilization=0.01)
        self.assertEqual(ba.decide_lever(c)[0], "ROZPOČET NEČERPANÝ")


def budget_row(event_id: str, when: str, before: str, after: str, cid: str = "1") -> dict:
    return {"event_id": event_id, "cas": when, "paka": "rozpocet", "pred": before, "po": after, "kampan_id": cid}


class BudgetCooldown(unittest.TestCase):
    """Zmena rozpočtu spúšťa čakanie len pri čistej zmene nad 20 % za 14 dní."""

    def test_small_change_is_note(self):
        rows = [budget_row("a", "2026-10-10 10:00:00", "100", "110")]
        self.assertEqual(ba.small_budget_changes(rows), {"a"})
        changes = ba.last_changes("x", ba.COOLDOWN_LEVERS, rows, ba.small_budget_changes(rows))
        notes = ba.last_changes("x", ba.NOTE_LEVERS, rows, ba.small_budget_changes(rows))
        self.assertNotIn("1", changes)
        self.assertEqual(notes["1"][1], [ba.SMALL_BUDGET_LEVER])

    def test_two_small_steps_add_up(self):
        rows = [budget_row("a", "2026-10-01 10:00:00", "100", "110"),
                budget_row("b", "2026-10-08 10:00:00", "110", "121")]      # spolu +21 %
        self.assertEqual(ba.small_budget_changes(rows), {"a"})

    def test_steps_outside_window_do_not_add_up(self):
        rows = [budget_row("a", "2026-09-01 10:00:00", "100", "110"),
                budget_row("b", "2026-10-08 10:00:00", "110", "121")]      # 37 dní od seba
        self.assertEqual(ba.small_budget_changes(rows), {"a", "b"})

    def test_big_cut_and_new_budget_wait(self):
        rows = [budget_row("a", "2026-10-10 10:00:00", "120", "80"),
                budget_row("b", "2026-10-10 11:00:00", "", "10", cid="2")]
        self.assertEqual(ba.small_budget_changes(rows), set())
        self.assertEqual(ba.last_changes("x", ba.COOLDOWN_LEVERS, rows, set())["1"][1], ["rozpocet"])

    def test_correction_back_is_small(self):
        rows = [budget_row("a", "2026-10-10 10:00:00", "100", "150"),
                budget_row("b", "2026-10-10 10:05:00", "150", "105")]      # preklep opravený: netto +5 %
        self.assertEqual(ba.small_budget_changes(rows), {"b"})


class Allocation(unittest.TestCase):
    """Rozdelenie rozpočtu (16. 10. 2026)."""

    def test_account_goal_on_few_conversions_is_not_judged(self):
        c = campaign(target_source="účet", main={"conv": 3.0, "cost": 30.0, "clicks": 40.0},
                     ratio_main=0.5, ratio_recent=0.5)                       # bez pravidla by vyšlo PREVERIŤ
        verdict, reason = ba.decide_lever(c)
        self.assertEqual(verdict, "MÁLO DÁT")
        self.assertIn("ako zdroj ani cieľ presunu", reason)

    def test_cpa_spent_three_times_target_is_judged(self):
        c = campaign(target_source="účet", main={"conv": 0.0, "cost": 40.0, "clicks": 50.0},
                     ratio_main=0.0, ratio_recent=0.0)                       # 40 € ≥ 3 × 12 € bez konverzie
        self.assertEqual(ba.decide_lever(c)[0], "PREVERIŤ")

    def test_own_target_keeps_its_threshold(self):
        # Vlastný cieľ kampane má prah 30; pravidlo 5 konverzií sa ho netýka.
        self.assertEqual(ba.decide_lever(campaign(main={"conv": 3.0, "cost": 30.0, "clicks": 40.0}))[0], "MÁLO DÁT")

    def test_budget_increase_mentions_rank_loss(self):
        c = campaign(reasons=["BUDGET_CONSTRAINED"], lost_rank=0.4, ratio_main=1.2, ratio_recent=1.1)
        verdict, reason = ba.decide_lever(c)
        self.assertEqual(verdict, "ZVÝŠIŤ ROZPOČET")
        self.assertIn("40 % zobrazení", reason)
        pmax = dict(c, channel="PERFORMANCE_MAX")                           # pri PMax strata nie je spoľahlivá
        self.assertNotIn("hodnotení", ba.decide_lever(pmax)[1])


WEEKS = [f"2026-07-{d:02d}" for d in (20, 27)] + [f"2026-08-{d:02d}" for d in (3, 10, 17, 24, 31)] + \
        [f"2026-09-{d:02d}" for d in (7, 14, 21, 28)] + ["2026-10-05"]


def week(impressions: float, share: float, budget: float, rank: float) -> list[float]:
    eligible = impressions / share
    return [impressions, eligible, budget * eligible, rank * eligible]


class ImpressionShareTrend(unittest.TestCase):
    """Svetloshop SK SEA Reflektory 10/2026: hodnotenie sa zlepšilo, začal brzdiť rozpočet."""

    def test_swap_is_detected(self):
        weeks = {w: week(1000, 0.44, 0.19, 0.37) for w in WEEKS[:4]}
        weeks.update({w: week(1000, 0.29, 0.61, 0.10) for w in WEEKS[-4:]})
        t = ba.is_trend(weeks, WEEKS)
        self.assertTrue(t["flag"])
        self.assertAlmostEqual(t["moves"]["budget"], 42, places=5)
        self.assertEqual(ba.is_cause(t["moves"]), "výmena: hodnotenie sa zlepšilo, teraz brzdí rozpočet")

    def test_weighted_by_eligible_not_plain_average(self):
        # Týždeň s 90 % podielom a 100 zobrazeniami nemá rovnakú váhu ako týždeň s 10 % a 1000 zobrazeniami.
        weeks = {WEEKS[0]: week(100, 0.9, 0.0, 0.1), WEEKS[1]: week(1000, 0.1, 0.0, 0.9)}
        weeks.update({w: week(500, 0.5, 0.0, 0.5) for w in WEEKS[-4:]})
        t = ba.is_trend(weeks, WEEKS)
        self.assertAlmostEqual(t["first"]["share"], 1100 / (100 / 0.9 + 1000 / 0.1))

    def test_stopped_campaign_is_thin_not_dropped(self):
        weeks = {w: week(1000, 0.5, 0.1, 0.4) for w in WEEKS[:4]}          # posledné 4 týždne bez riadkov
        t = ba.is_trend(weeks, WEEKS)
        self.assertTrue(t["thin"])
        self.assertFalse(t["flag"])

    def test_two_small_moves_named(self):
        # Novostav SEA Žilina: podiel +14 bodov, rozpočet −7 a hodnotenie −6; ani jedna strata sama nie je 10.
        self.assertIn("rozpočet -7, hodnotenie -6", ba.is_cause({"share": 14, "budget": -7, "rank": -6}))

    def test_quiet_campaign_not_flagged(self):
        weeks = {w: week(1000, 0.5, 0.1, 0.4) for w in WEEKS}
        self.assertFalse(ba.is_trend(weeks, WEEKS)["flag"])


class Freeze(unittest.TestCase):
    def test_freeze_when_half_wait(self):
        rows = [{"verdict": "ČAKAŤ", "wait_until": date(2026, 10, 22)},
                {"verdict": "ČAKAŤ", "wait_until": date(2026, 10, 29)},
                {"verdict": "NIČ"}, {"verdict": "ZVÝŠIŤ ROZPOČET"}]
        self.assertEqual(ba.freeze_until(rows), date(2026, 10, 29))

    def test_no_freeze_below_half(self):
        rows = [{"verdict": "ČAKAŤ", "wait_until": date(2026, 10, 22)}, {"verdict": "NIČ"}, {"verdict": "NIČ"}]
        self.assertIsNone(ba.freeze_until(rows))


if __name__ == "__main__":
    unittest.main()

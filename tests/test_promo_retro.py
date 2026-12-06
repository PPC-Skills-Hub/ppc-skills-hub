"""Regresné testy retrospektívy akcie (scripts/bidding_events.py retro) a kontroly pripravenosti na akciu
(scripts/promo_readiness.py), 10. 11. 2026. Bez API:
    .venv/bin/python -m unittest discover -s tests -v
"""

import contextlib
import io
import math
import sys
import unittest
from datetime import date, timedelta
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import bidding_events as be  # noqa: E402
import promo_readiness as pr  # noqa: E402


def series(start, end, **per_day):
    out, d = {}, start
    while d <= end:
        out[d.isoformat()] = dict(per_day)
        d += timedelta(days=1)
    return out


class RetroWindows(unittest.TestCase):
    def test_windows_around_bf_2025(self):
        w = be.retro_windows(date(2025, 11, 24), date(2025, 11, 30))
        self.assertEqual([(k, a.isoformat(), b.isoformat()) for k, _, a, b in w], [
            ("base", "2025-10-06", "2025-11-02"), ("lead", "2025-11-03", "2025-11-23"),
            ("event", "2025-11-24", "2025-11-30"), ("post", "2025-12-01", "2025-12-10"),
            ("late", "2025-12-11", "2025-12-21")])

    def test_metrics_and_gap(self):
        # Svetloshop SK, nábeh 2025: ROAS podľa kliku 3,54, podľa dňa konverzie 4,69 → rozdiel +32 %.
        t = {"cost": 1000.0, "clicks": 2000.0, "conv": 49.0, "value": 3540.0, "conv_d": 55.0, "value_d": 4690.0,
             "days": 21}
        m = be.window_metrics(t, True)
        self.assertAlmostEqual(m["click"], 3.54)
        self.assertAlmostEqual(m["date"], 4.69)
        self.assertAlmostEqual(m["gap"], 4.69 / 3.54 - 1)
        self.assertAlmostEqual(m["cpc"], 0.5)

    def test_cpa_gap_direction(self):
        # Lead gen: viac konverzií podľa dňa konverzie = nižšia CPA = kladný rozdiel
        m = be.window_metrics({"cost": 100.0, "clicks": 50.0, "conv": 4.0, "value": 0, "conv_d": 5.0, "value_d": 0,
                               "days": 7}, False)
        self.assertAlmostEqual(m["click"], 25.0)
        self.assertAlmostEqual(m["date"], 20.0)
        self.assertGreater(m["gap"], 0)

    def test_window_totals(self):
        d = series(date(2025, 11, 1), date(2025, 11, 10), cost=10.0, clicks=20.0, conv=1.0, value=50.0,
                   conv_d=1.0, value_d=60.0)
        t = be.window_totals(d, date(2025, 11, 3), date(2025, 11, 5))
        self.assertEqual((t["cost"], t["days"], t["value_d"]), (30.0, 3, 180.0))


def metrics(cpc, cr, click, date_=None):
    clicks = 1000.0
    cost = cpc * clicks
    return {"cost": cost, "clicks": clicks, "cpc": cpc, "cr": cr, "click": click, "date": date_ or click,
            "gap": (date_ / click - 1) if date_ else 0.0, "cost_day": cost / 7, "clicks_day": clicks / 7,
            "conv": cr * clicks}


def quieter(m, clicks_share):
    """Okno s menej klikmi za deň (podiel bežného), ostatné ostáva."""
    m = dict(m)
    m["clicks_day"] *= clicks_share
    return m


class RetroNotes(unittest.TestCase):
    def base(self, **post):
        return {"base": metrics(0.5, 0.03, 5.0), "lead": metrics(0.5, 0.025, 3.5, 4.7),
                "event": metrics(0.6, 0.045, 7.8), "post": metrics(**post), "late": metrics(0.5, 0.03, 5.0)}

    def test_overshoot_after_event(self):
        notes = be.retro_notes(self.base(cpc=0.6, cr=0.024, click=3.0), True)
        self.assertTrue(any("dobiehal akciu" in n for n in notes))

    def test_gap_alone_is_no_reason_to_relax_target(self):
        # Kontrola 19. 11. 2026, bod 1: nábeh náklady 100, hodnota podľa kliku 500, podľa dňa konverzie 1 500;
        # rozdiel tvoria len staršie kliky pred nábehom. Bez merania presunu nesmie vzniknúť miernejší cieľ.
        m = self.base(cpc=0.52, cr=0.031, click=5.9)
        m["lead"] = metrics(0.1, 0.03, 5.0, 15.0)
        notes = be.retro_notes(m, True)
        self.assertFalse(any("miernejší" in n for n in notes))
        self.assertIn("nie je zmeraný", notes[0])

    def test_lead_note_from_carry(self):
        notes = be.retro_notes(self.base(cpc=0.52, cr=0.031, click=5.9), True,
                               carry_info={"lead": 0.15, "base": 0.05, "relax": 1 - 0.85 / 0.95})
        self.assertIn("miernejší", notes[0])
        self.assertIn("ROAS nižší o ~11 %", notes[0])
        calm = be.retro_notes(self.base(cpc=0.52, cr=0.031, click=5.9), True,
                              carry_info={"lead": 0.07, "base": 0.05, "relax": 1 - 0.93 / 0.95})
        self.assertIn("netreba upravovať", calm[0])
        cpa = be.lead_note({"lead": 0.15, "base": 0.05, "relax": 1 - 0.85 / 0.95}, False)
        self.assertIn("CPA vyšší o ~12 %", cpa)

    def test_no_overshoot_when_cpc_flat(self):
        # Svetloshop SK 2025: CPC po BF na úrovni novembra, miera konverzie bežná → úprava nadol nepodložená
        notes = be.retro_notes(self.base(cpc=0.52, cr=0.031, click=5.9), True)
        self.assertTrue(any("bez prestrelenia" in n for n in notes))

    def test_drop_without_expensive_clicks(self):
        notes = be.retro_notes(self.base(cpc=0.5, cr=0.02, click=3.0), True)
        self.assertTrue(any("Prestrelenie ponúk nebolo" in n for n in notes))

    def test_goal_comparison(self):
        notes = be.retro_notes(self.base(cpc=0.5, cr=0.03, click=6.0), True, goal=4.5)
        self.assertTrue(any("horšie nábeh" in n and "splnené akcia, po akcii" in n for n in notes))

    def test_account_did_not_run(self):
        m = {k: metrics(0.5, 0.03, 5.0) for k in ("base", "lead", "event", "post", "late")}
        m["base"]["clicks"] = 0
        self.assertIn("nebežal", be.retro_notes(m, True)[0])


class PostDampening(unittest.TestCase):
    """Útlm po akcii: po akcii s ROAS pod cieľom menej a lacnejších klikov."""

    def model(self, event_roas=3.8, post_clicks=0.7, post_cpc=0.42, late_clicks=1.0):
        return {"base": metrics(0.5, 0.03, 5.0), "lead": metrics(0.5, 0.03, 5.0),
                "event": metrics(0.6, 0.035, event_roas),
                "post": quieter(metrics(post_cpc, 0.03, 4.8), post_clicks),
                "late": quieter(metrics(0.5, 0.03, 5.0), late_clicks)}

    def test_dampening_after_event_below_goal(self):
        # kliky −30 %, CPC −16 % po akcii s ROAS 380 % pri cieli 450 % → útlm, úprava o stupeň nižšie
        note = be.post_dampening(self.model(), True, goal=4.5)
        self.assertIn("útlm", note)
        self.assertIn("pod cieľom", note)
        self.assertIn("o stupeň nižšie", note)
        self.assertIn("kliky za deň -30 %", note)
        notes = be.retro_notes(self.model(), True, goal=4.5)
        self.assertTrue(any("Po akcii útlm" in n for n in notes))

    def test_lasting_dampening(self):
        m = self.model()
        self.assertNotIn("aj ďalších", be.post_dampening(m, True, 4.5))      # potom už bežné kliky a CPC
        m["late"] = quieter(metrics(0.42, 0.03, 5.0), 0.8)                     # aj potom −20 % klikov, CPC −16 %
        self.assertIn("aj ďalších 11 dní", be.post_dampening(m, True, 4.5))

    def test_goal_met_is_not_compensation(self):
        note = be.post_dampening(self.model(event_roas=6.0), True, goal=4.5)
        self.assertIn("cieľ splnila", note)
        self.assertNotIn("o stupeň nižšie", note)

    def test_without_goal_asks_for_it(self):
        self.assertIn("--goal-roas", be.post_dampening(self.model(), True))
        cpa = self.model(event_roas=30.0)        # pri lead gene je „click“ cena za konverziu
        self.assertIn("pod cieľom (CPA", be.post_dampening(cpa, False, goal=25.0))

    def test_no_dampening(self):
        self.assertIsNone(be.post_dampening(self.model(post_clicks=0.95), True, 4.5))   # kliky −5 %: v šume
        self.assertIsNone(be.post_dampening(self.model(post_cpc=0.6), True, 4.5))       # drahšie kliky: nie útlm
        self.assertIsNone(be.post_dampening(self.model(post_clicks=1.0, post_cpc=0.5), True, 4.5))


class RetroCarry(unittest.TestCase):
    """Presun predaja z nábehu do akcie z dňa kliku a pásma oneskorenia (kontrola 19. 11. 2026, bod 1)."""

    W = be.retro_windows(date(2025, 11, 24), date(2025, 11, 30))     # nábeh 3.–23. 11., akcia 24.–30. 11.

    def test_bucket_ranges(self):
        self.assertEqual(be.LAG_BUCKET_RANGE["LESS_THAN_ONE_DAY"], (0, 0))
        self.assertEqual(be.LAG_BUCKET_RANGE["ONE_TO_TWO_DAYS"], (1, 1))
        self.assertEqual(be.LAG_BUCKET_RANGE["FOURTEEN_TO_TWENTY_ONE_DAYS"], (14, 20))
        self.assertEqual(be.LAG_BUCKET_RANGE["SIXTY_TO_NINETY_DAYS"], (60, 89))

    def test_carry_spreads_bucket(self):
        # klik 20. 11., pásmo 3–4 dni → 23. 11. (nábeh); pásmo 14–20 dní → 4.–10. 12., mimo akcie
        lag = {"2025-11-20": {"THREE_TO_FOUR_DAYS": 100.0, "FOURTEEN_TO_TWENTY_ONE_DAYS": 70.0,
                              "FOUR_TO_FIVE_DAYS": 50.0, "UNKNOWN": 999.0}}
        moved, total = be.carry(lag, (date(2025, 11, 3), date(2025, 11, 23)), (date(2025, 11, 24), date(2025, 11, 30)))
        self.assertEqual((moved, total), (50.0, 220.0))
        # klik 15. 11., pásma 9 a 12 dní → 24. a 27. 11., oboje v akcii
        lag = {"2025-11-15": {"NINE_TO_TEN_DAYS": 10.0, "TWELVE_TO_THIRTEEN_DAYS": 10.0}}
        self.assertEqual(be.carry(lag, (date(2025, 11, 3), date(2025, 11, 23)),
                                  (date(2025, 11, 24), date(2025, 11, 30))), (20.0, 20.0))
        # 14–20 dní po 5. 11. = 19.–25. 11.: 2 zo 7 dní v akcii
        lag = {"2025-11-05": {"FOURTEEN_TO_TWENTY_ONE_DAYS": 70.0}}
        self.assertAlmostEqual(be.carry(lag, (date(2025, 11, 3), date(2025, 11, 23)),
                                        (date(2025, 11, 24), date(2025, 11, 30)))[0], 20.0)

    def test_codex_model_older_clicks_do_not_count(self):
        # Hodnota podľa dňa konverzie v nábehu vyššia vďaka klikom spred nábehu; kliky z nábehu predali hneď.
        lag = {f"2025-11-{d:02d}": {"LESS_THAN_ONE_DAY": 25.0} for d in range(3, 24)}
        lag.update({f"2025-10-{d:02d}": {"LESS_THAN_ONE_DAY": 25.0, "TWENTY_ONE_TO_THIRTY_DAYS": 50.0}
                    for d in range(13, 31)})
        info = be.carry_shares(lag, self.W)
        self.assertEqual(info["lead"], 0.0)
        self.assertEqual(info["relax"], 0.0)
        self.assertIn("netreba upravovať", be.lead_note(info, True))

    def test_deferred_purchases_in_lead(self):
        # Bežne nič nepresahuje; v nábehu tretina hodnoty príde o 7 dní neskôr, časť z nej v akcii.
        lag = {f"2025-10-{d:02d}": {"LESS_THAN_ONE_DAY": 30.0} for d in range(6, 32)}
        lag.update({f"2025-11-{d:02d}": {"LESS_THAN_ONE_DAY": 20.0, "SEVEN_TO_EIGHT_DAYS": 10.0}
                    for d in range(3, 24)})
        info = be.carry_shares(lag, self.W)
        self.assertEqual(info["base"], 0.0)
        self.assertAlmostEqual(info["lead"], 7 * 10.0 / (21 * 30.0))      # kliky 17.–23. 11. (+7 dní = 24.–30. 11.)
        self.assertAlmostEqual(info["relax"], info["lead"])
        self.assertIn("miernejší", be.lead_note(info, True))

    def test_no_data(self):
        self.assertIsNone(be.carry_shares({}, self.W))

    # Overenie opráv: 100 % presun delil pri lead gene nulou, e-shopu dal cieľ ROAS nižší o 100 %.
    FULL = {"2025-10-20": {"LESS_THAN_ONE_DAY": 100.0}, "2025-11-23": {"ONE_TO_TWO_DAYS": 100.0}}

    def test_full_carry_has_no_number(self):
        info = be.carry_shares(self.FULL, self.W, self.FULL)
        self.assertEqual((info["lead"], info["base"], info["relax"], info["lead_conv"]), (1.0, 0.0, 1.0, 100.0))
        for has_value in (False, True):
            note = be.lead_note(info, has_value)
            self.assertIn("číselný návrh preto nie je", note)
            self.assertNotIn("nižší o", note)
            self.assertNotIn("vyšší o", note)

    def test_just_below_one_and_over_limit(self):
        for relax in (0.999, 0.31):
            info = {"lead": relax, "base": 0.0, "relax": relax, "lead_conv": 200.0}
            self.assertIn("nedáva zmysel", be.lead_note(info, False))
            self.assertIn("nedáva zmysel", be.lead_note(info, True))

    def test_at_limit_still_numeric(self):
        info = {"lead": 0.30, "base": 0.0, "relax": 0.30, "lead_conv": 200.0}
        self.assertIn("ROAS nižší o ~30 %", be.lead_note(info, True))
        self.assertIn("CPA vyšší o ~43 %", be.lead_note(info, False))

    def test_small_sample_has_no_number(self):
        info = {"lead": 0.2, "base": 0.0, "relax": 0.2, "lead_conv": 3.0}
        note = be.lead_note(info, True)
        self.assertIn("z 3 konverzií nábehu je podiel náhoda", note)
        self.assertNotIn("nižší o", note)

    def test_cmd_retro_completes_for_lead_gen(self):
        # celý report pre lead gen pri 100 % presune: dobehne až po kampane, bez výnimky
        start, end = date(2025, 11, 24), date(2025, 11, 30)
        daily = series(date(2025, 10, 6), date(2025, 12, 21), cost=10.0, clicks=20.0, conv=1.0, value=0.0,
                       conv_d=1.0, value_d=0.0)
        campaigns = {1: {"name": "Search", "daily": daily}}
        args = type("A", (), {"event": f"{start}:{end}", "goal_roas": None, "goal_cpa": 20.0})()
        account = {"login_customer_id": "1", "customer_id": "2", "metric": "conv", "name": "Lead gen"}
        out = io.StringIO()
        with mock.patch.object(be, "build_client"), mock.patch.object(be, "fetch_lag", return_value={}), \
                mock.patch.object(be, "fetch_retro_daily", return_value=(daily, campaigns)), \
                mock.patch.object(be, "fetch_retro_lag", return_value=(self.FULL, self.FULL)), \
                mock.patch.object(be, "fetch_clicks", return_value=100.0), contextlib.redirect_stdout(out):
            be.cmd_retro(args, account)
        text = out.getvalue()
        self.assertIn("číselný návrh preto nie je", text)
        self.assertIn("Výklad a čo s tým", text)            # posledný riadok reportu


class Readiness(unittest.TestCase):
    def test_capped_days(self):
        self.assertEqual(pr.capped_days([97, 96, 50, 92.0, 92.2, 0, 97], 97), 4)   # hranica 95 % = 92,15
        self.assertEqual(pr.capped_days([10, 10], 0), 0)

    def test_expected_spend(self):
        self.assertEqual(pr.expected_spend(4730.0, 0.16, 100, 44)[0], 4730.0 * 1.16)
        val, how = pr.expected_spend(0, None, 961.0, 44)
        self.assertEqual(val, 961.0 * 44)
        self.assertIn("vlani bez útraty", how)

    def test_promo_dates(self):
        s, e = date(2026, 11, 27), date(2026, 11, 30)
        self.assertTrue(pr.promo_covers({"start": None, "end": None}, s, e))
        self.assertTrue(pr.promo_covers({"start": "2026-11-20", "end": "2026-11-27"}, s, e))
        self.assertFalse(pr.promo_covers({"start": "2026-12-01", "end": None}, s, e))
        self.assertTrue(pr.promo_runs_after({"start": "2026-11-27", "end": None}, e))
        self.assertFalse(pr.promo_runs_after({"start": "2026-11-27", "end": "2026-11-30"}, e))
        self.assertEqual(pr.promo_dates({"occasion": "BLACK_FRIDAY", "start": None, "end": None}),
                         "príležitosť BLACK_FRIDAY, bez dátumov")

    def test_cap_note(self):
        check = {"ratio": 2.4, "cpc": 0.5, "state": "V PÁSME"}
        self.assertIsNone(pr.cap_note(check, sba=False))
        self.assertIn("1,50–2,00", pr.cap_note(check, sba=True))
        self.assertIn("príliš tesný", pr.cap_note({"ratio": 1.2, "cpc": 0.5, "state": "PRÍLIŠ TESNÝ"}, False))
        self.assertIsNone(pr.cap_note(None, True))

    def test_text_hits(self):
        self.assertEqual(pr.text_hits(["Black Friday −30 %", "Doprava zdarma"]), (True, False))
        self.assertEqual(pr.text_hits(["Darček pod stromček", "Černý pátek"]), (True, True))
        self.assertEqual(pr.text_hits(["Fekete péntek akció"]), (True, False))
        self.assertEqual(pr.text_hits(["Použité notebooky", "Záruka 2 roky"]), (False, False))

    def test_levers(self):
        # notebookbazar a notebookbazarcz 11. 11. 2026
        shop_troas = {"channel": "SHOPPING", "strategy": "TARGET_ROAS", "target_kind": "roas", "target_source": "kampaň"}
        # Pomocník Googlu 18111661 (24. 11. 2026): Standard Shopping s cieľom ROAS na kampani Promotion mode má.
        self.assertEqual((pr.levers(shop_troas)["sba"], pr.levers(shop_troas)["promo"]), (True, "áno"))
        shop_portfolio = dict(shop_troas, target_source="portfólio", portfolio="customers/1/biddingStrategies/3")
        self.assertEqual(pr.levers(shop_portfolio)["promo"], "nie")
        self.assertEqual(pr.levers({"channel": "DEMAND_GEN", "strategy": "TARGET_ROAS", "target_kind": "roas",
                                    "target_source": "kampaň"})["why"], "len Search, Shopping a PMax")
        manual = pr.levers({"channel": "SHOPPING", "strategy": "MANUAL_CPC"})
        self.assertEqual((manual["sba"], manual["promo"]), (False, "nie"))
        self.assertIn("ponuky", manual["only"])
        portfolio = {"channel": "SEARCH", "strategy": "TARGET_ROAS", "target_kind": "roas", "target_source": "portfólio",
                     "portfolio": "customers/1/biddingStrategies/2"}
        self.assertEqual((pr.levers(portfolio)["sba"], pr.levers(portfolio)["promo"]), (True, "nie"))
        search = dict(portfolio, portfolio=None, target_source="kampaň")
        self.assertEqual(pr.levers(search)["promo"], "áno")
        # Zdieľaný rozpočet Promotion mode vylučuje, sezónnu úpravu nie.
        shared = pr.levers(dict(search, shared=True))
        self.assertEqual((shared["sba"], shared["promo"]), (True, "nie"))
        self.assertIn("zdieľanom rozpočte", shared["why"])
        # API v26.2 (11. 11. 2026): Demand Gen s cieľom sezónnu úpravu dostane, ale ako beta a bez Discover.
        dg = pr.levers({"channel": "DEMAND_GEN", "strategy": "TARGET_CPA", "target_source": "kampaň", "target_kind": "cpa"})
        self.assertTrue(dg["sba"])
        self.assertIn("Discover", dg["sba_note"])
        self.assertEqual(pr.levers(search)["sba_note"], "")
        no_target = pr.levers({"channel": "DEMAND_GEN", "strategy": "MAXIMIZE_CONVERSIONS"})
        self.assertEqual((no_target["sba"], no_target["sba_note"]), (False, ""))
        pmax_no_target = pr.levers({"channel": "PERFORMANCE_MAX", "strategy": "MAXIMIZE_CONVERSION_VALUE"})
        self.assertEqual((pmax_no_target["sba"], pmax_no_target["promo"]), (True, "nie"))   # úprava áno, tolerancia nie
        brand = pr.levers({"channel": "SEARCH", "strategy": "TARGET_IMPRESSION_SHARE"})
        self.assertIn("strop CPC", brand["only"])

    def test_promo_mode_window(self):
        # Víkendová akcia piatok – nedeľa: zapnúť v pondelok až stredu.
        w = pr.promo_mode_window(date(2026, 11, 27), date(2026, 11, 29))
        self.assertEqual((w["days"], w["early"], w["late"], w["window"]),
                         (3, date(2026, 11, 22), date(2026, 11, 24), 8))
        # 7 dní je ešte krátka akcia, s 5 dňami vopred sa zmestí do 14.
        w = pr.promo_mode_window(date(2026, 11, 23), date(2026, 11, 29))
        self.assertEqual((w["early"], w["window"]), (date(2026, 11, 18), 12))
        # Nad 7 dní od prvého dňa akcie, nad 14 dní sa nezmestí.
        w = pr.promo_mode_window(date(2026, 11, 20), date(2026, 11, 30))
        self.assertEqual((w["early"], w["late"], w["window"]), (date(2026, 11, 20), date(2026, 11, 20), 11))
        self.assertFalse(pr.promo_mode_window(date(2026, 11, 16), date(2026, 11, 30))["fits"])
        self.assertTrue(pr.promo_mode_window(date(2026, 11, 17), date(2026, 11, 30))["fits"])

    def test_promo_mode_timing(self):
        bf = (date(2026, 11, 27), date(2026, 11, 30))
        early = pr.promo_mode_timing(*bf, today=date(2026, 11, 18))
        self.assertIn("2026-11-22 až 2026-11-24", early)
        self.assertIn("akcia trvá 4 dni,", early)
        self.assertEqual([pr.days_text(n) for n in (1, 2, 5, 11)], ["1 deň", "2 dni", "5 dní", "11 dní"])
        self.assertNotIn("prešiel", early)
        self.assertIn("zapni ho hneď", pr.promo_mode_timing(*bf, today=date(2026, 11, 26)))
        self.assertIn("akcia beží", pr.promo_mode_timing(*bf, today=date(2026, 11, 28)))
        self.assertIn("nevystačí", pr.promo_mode_timing(date(2026, 11, 10), date(2026, 11, 30), today=date(2026, 11, 1)))
        self.assertIn("v prvý deň akcie", pr.promo_mode_timing(date(2026, 11, 20), date(2026, 11, 30), today=date(2026, 11, 1)))

    def test_budget_restores(self):
        rows = [{"cas": "2026-11-20 10:00:00", "paka": "rozpocet", "kampan": "Shop", "pred": "97", "po": "150"},
                {"cas": "2026-11-28 09:00:00", "paka": "rozpocet", "kampan": "Shop", "pred": "150", "po": "200"},
                {"cas": "2026-10-01 09:00:00", "paka": "rozpocet", "kampan": "Shop", "pred": "80", "po": "97"},
                {"cas": "2026-11-21 09:00:00", "paka": "troas", "kampan": "Shop", "pred": "650", "po": "600"}]
        r = pr.budget_restores(rows, date(2026, 11, 20))
        self.assertEqual(r, {"Shop": {"before": "97", "now": "200", "changes": 2}})


class DayOfEvent(unittest.TestCase):
    """Fáza `den` a stav schválenia (20. 11. 2026)."""

    def test_review_issue(self):
        self.assertIsNone(pr.review_issue("APPROVED", "REVIEWED"))
        self.assertEqual(pr.review_issue("DISAPPROVED", "REVIEWED"), "zamietnuté")
        self.assertEqual(pr.review_issue("UNKNOWN", "REVIEW_IN_PROGRESS"), "v kontrole")
        self.assertIn("môže sa zobrazovať", pr.review_issue("APPROVED", "ELIGIBLE_MAY_SERVE"))
        self.assertIn("obmedzením", pr.review_issue("APPROVED_LIMITED", "REVIEWED"))
        # zamietnutie má prednosť pred odvolaním
        self.assertEqual(pr.review_issue("DISAPPROVED", "UNDER_APPEAL"), "zamietnuté")

    def test_upto_and_avg(self):
        series = {("2026-11-20", 8): 2.0, ("2026-11-20", 15): 5.0, ("2026-11-19", 9): 3.0, ("2026-11-18", 9): 1.0}
        self.assertEqual(pr.upto(series, date(2026, 11, 20), 15), 2.0)          # hodina 15 sa už neráta
        self.assertEqual(pr.avg_upto(series, [date(2026, 11, 18), date(2026, 11, 19)], 15), 2.0)

    def level(self, t, w):
        return [lvl for lvl, _ in pr.measurement_verdict(t, w)]

    def test_ga4_zero_purchases_is_critical(self):
        # notebookbazar 20. 11. do 15:00: bežne 3,7 nákupu v GA4; nula pri bežnej návštevnosti = meranie alebo pokladňa
        w = {"sessions": 3609, "ga4_buy": 3.7, "ads_buy": 1.1}
        self.assertEqual(self.level({"sessions": 3911, "ga4_buy": 0, "ads_buy": 0}, w), ["KRITICKÉ"])
        self.assertEqual(self.level({"sessions": 3911, "ga4_buy": 10, "ads_buy": 3}, w), ["OK"])

    def test_low_traffic_is_not_purchase_alarm(self):
        # web padol alebo tag GA4: hlási návštevnosť, nie chybu nákupu
        w = {"sessions": 3600, "ga4_buy": 4.0, "ads_buy": 2.0}
        self.assertEqual(self.level({"sessions": 800, "ga4_buy": 0, "ads_buy": 0}, w), ["PREVERIŤ"])

    def test_ads_missing_while_ga4_sells(self):
        w = {"sessions": 3600, "ga4_buy": 4.0, "ads_buy": 3.0}
        self.assertEqual(self.level({"sessions": 3700, "ga4_buy": 6, "ads_buy": 0}, w), ["PREVERIŤ"])

    def test_small_shop_is_inconclusive(self):
        # notebookbazarcz: bežne do 15:00 menej než 1 nákup
        self.assertEqual(self.level({"sessions": 233, "ga4_buy": 0, "ads_buy": 0},
                                    {"sessions": 300, "ga4_buy": 0.6, "ads_buy": 0.3}), ["INFO"])

    def test_without_ga4(self):
        self.assertEqual(self.level({"sessions": None, "ga4_buy": None, "ads_buy": 0},
                                    {"sessions": None, "ga4_buy": None, "ads_buy": 4.0}), ["PREVERIŤ"])
        # kontrola 20. 11. 2026, nález 2: bez GA4 a pri malom objeme nie OK, ale „nedá sa rozhodnúť“
        self.assertEqual(self.level({"sessions": None, "ga4_buy": None, "ads_buy": 0},
                                    {"sessions": None, "ga4_buy": None, "ads_buy": 1.0}), ["INFO"])
        self.assertEqual(self.level({"sessions": None, "ga4_buy": None, "ads_buy": 0},
                                    {"sessions": None, "ga4_buy": None, "ads_buy": 0}), ["INFO"])
        ok = pr.measurement_verdict({"sessions": None, "ga4_buy": None, "ads_buy": 5},
                                    {"sessions": None, "ga4_buy": None, "ads_buy": 4.0})
        self.assertEqual(ok[0][0], "OK")
        self.assertNotIn("GA4 aj", ok[0][1])

    def test_no_purchase_action(self):
        levels = [lvl for lvl, _ in pr.measurement_verdict({"sessions": None, "ga4_buy": None, "ads_buy": 0},
                                                           {"sessions": None, "ga4_buy": None, "ads_buy": 0},
                                                           has_actions=False)]
        self.assertIn("PREVERIŤ", levels)
        self.assertNotIn("OK", levels)

    def test_structure_changes_function_exists(self):
        # kontrola 20. 11. 2026, nález 1: fáza pred volala odstránenú funkciu
        self.assertTrue(callable(getattr(pr, "fetch_structure_changes", None)))


if __name__ == "__main__":
    unittest.main()


class SalesPace(unittest.TestCase):
    """Fáza `den`, časť „Ťahá akcia?“ (3. 12. 2026): predaj do hodiny oproti
    bežným dňom, odhad dňa, rozpočty v Ads."""

    def test_day_share(self):
        s = {("2026-11-01", 9): 2.0, ("2026-11-01", 20): 2.0, ("2026-11-02", 10): 1.0, ("2026-11-02", 22): 3.0}
        self.assertAlmostEqual(pr.day_share(s, [date(2026, 11, 1), date(2026, 11, 2)], 12), 3 / 8)
        self.assertIsNone(pr.day_share(s, [date(2026, 11, 5)], 12))

    def test_tails_poisson(self):
        ge, le = pr.count_tails(0, 2.0, 2.0)
        self.assertAlmostEqual(ge, 1.0)
        self.assertAlmostEqual(le, math.exp(-2), places=6)

    def test_small_volume_is_inconclusive(self):
        # notebookbazarcz: bežne do 15:00 menej než 1 nákup
        self.assertEqual(pr.sales_verdict(4, [0, 1, 0, 2, 1, 0, 1])[0], "NEROZHODNÉ")

    def test_clear_surplus_and_drop(self):
        base = [8, 9, 7, 8, 10, 8, 7, 9, 8, 8, 9, 7, 8, 8]
        self.assertEqual(pr.sales_verdict(20, base)[0], "ŤAHÁ")
        self.assertEqual(pr.sales_verdict(1, base)[0], "SLABŠIE")
        # notebookbazar 3. 12. 2026 do 16:00: 6 nákupov oproti bežným ~7 je bežné kolísanie
        self.assertEqual(pr.sales_verdict(6, base)[0], "BEŽNE")

    def test_overdispersion_is_more_cautious(self):
        # rovnaký priemer 5, raz pokojné dni, raz rozkolísané: 11 nákupov je ŤAHÁ len pri pokojných
        calm = [5, 4, 6, 5, 5, 4, 6, 5, 5, 5]
        wild = [1, 12, 2, 9, 0, 11, 3, 8, 2, 2]
        self.assertEqual(pr.sales_verdict(11, calm)[0], "ŤAHÁ")
        self.assertEqual(pr.sales_verdict(11, wild)[0], "BEŽNE")

    def test_project_day(self):
        self.assertAlmostEqual(pr.project_day(6, 0.6), 10)
        self.assertIsNone(pr.project_day(1, 0.1))     # ráno sa neodhaduje
        self.assertIsNone(pr.project_day(1, None))

    def test_budget_exhaust_hour(self):
        curve = pr.cumulative_curve({h: 1.0 for h in range(24)})   # rovnomerná útrata
        self.assertAlmostEqual(curve[12], 0.5)
        self.assertEqual(pr.budget_exhaust_hour(50, 80, curve, 12), 20)   # tempo 100 za deň → 80 okolo 20:00
        self.assertIsNone(pr.budget_exhaust_hour(30, 80, curve, 12))      # tempo 60, rozpočet nemine
        self.assertEqual(pr.budget_exhaust_hour(128, 115, curve, 19), 19)  # už minutý (notebookbazar notebooky 3. 12.)
        self.assertIsNone(pr.budget_exhaust_hour(5, 80, curve, 1))        # pred 10 % dňa sa neodhaduje

    def test_aligned_last_year(self):
        ly = (date(2025, 11, 28), date(2025, 12, 1))
        self.assertEqual(pr.aligned_last_year(date(2026, 11, 28), date(2026, 11, 27), ly), date(2025, 11, 29))
        self.assertIsNone(pr.aligned_last_year(date(2026, 12, 3), date(2026, 11, 27), ly))   # po konci vlaňajšej
        self.assertIsNone(pr.aligned_last_year(date(2026, 11, 26), date(2026, 11, 27), ly))  # pred akciou
        self.assertIsNone(pr.aligned_last_year(date(2026, 11, 28), date(2026, 11, 27), None))

    def test_base_days_before_event(self):
        days = pr.base_days(date(2026, 11, 29), date(2026, 11, 27))
        self.assertEqual(len(days), pr.CURVE_DAYS)
        self.assertEqual(days[-1], date(2026, 11, 26))                  # dni akcie nie sú „bežné“
        self.assertEqual(pr.base_days(date(2026, 11, 20), date(2026, 11, 27))[-1], date(2026, 11, 19))

    def test_cpc_note(self):
        self.assertIsNotNone(pr.cpc_note(150, 150, 150, 100, "minulý týždeň"))   # CPC +50 %, kliky rovnako
        self.assertIsNone(pr.cpc_note(200, 200, 150, 100, "minulý týždeň"))      # kliky +33 %: objem pribúda
        self.assertIsNone(pr.cpc_note(150, 110, 150, 100, "minulý týždeň"))      # CPC len +10 %
        self.assertIsNone(pr.cpc_note(0, 0, 150, 100, "minulý týždeň"))

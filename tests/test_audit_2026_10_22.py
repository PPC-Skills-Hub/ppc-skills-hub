"""Regresné testy k auditu.

1. budget_advisor.py, časť 1c: strop na portfóliu Max. konverzií/hodnoty bez cieľa Google v Searchi ignoruje (nález 8).
2. budget_advisor.py: čakanie po zmene cieľa ráta skutočné konverzie od zásahu, nie odhad z 30 dní (nález 2).
3. budget_advisor.py: pri viacerých zásahoch platí najneskorší koniec čakania (nález 3).
4. budget_advisor.py: krok cieľa portfólia sa posúdi raz za portfólio (nález 4).
5. daily_check.py, CONV_SHIFT: dvojica len z rovnakej kategórie alebo potvrdená v konfigurácii (nález 6).
6. product-bucketing-monitor.js triedi zhodne s product_bucketing.py vrátane Empirical Bayes; pri delení podľa marže
   --print-ads-config CONFIG odmietne (nález 1). Porovnanie s JS beží cez node, bez neho sa preskočí.
Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import contextlib
import io
import json
import shutil
import subprocess
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))          # share_days z test_cusum_shift

import budget_advisor as ba  # noqa: E402
import daily_check as dc  # noqa: E402
import product_bucketing as pb  # noqa: E402
from test_cusum_shift import share_days  # noqa: E402
from test_product_bucketing_shrinkage import P, account  # noqa: E402


# ---------------------------------------------------------------- nález 8: strop CPC
def capped(strategy="MAXIMIZE_CONVERSION_VALUE", channel="SEARCH", cap=3.0, **kw):
    return {"name": "x", "channel": channel, "strategy": strategy, "cap": cap, "system_status": "",
            "portfolio_name": "p", **kw}


class IgnoredCap(unittest.TestCase):
    def test_codex_case_is_not_in_band(self):
        # Search, Max. hodnota, portfólio, priemer 1, strop 3 → predtým V PÁSME.
        r = ba.cap_check(capped(), 1000.0, 1000)
        self.assertEqual(r["state"], "NEPLATÍ")
        self.assertIn("ignoruje", r["text"])
        self.assertIn("Max. kliknutia so stropom", r["text"])

    def test_ignored_even_with_few_clicks(self):
        # notebookbazar 10/2026: nová kampaň s pár klikmi; strop nefunguje bez ohľadu na počet klikov.
        self.assertEqual(ba.cap_check(capped("MAXIMIZE_CONVERSIONS", cap=1.2), 40.0, 60)["state"], "NEPLATÍ")

    def test_portfolio_with_target_keeps_band(self):
        # Svetloshop SK Reflektory: Max. hodnota s tROAS na portfóliu, strop drží.
        r = ba.cap_check(capped(target_source="portfólio", target_kind="roas", target=3.6), 1000.0, 1000)
        self.assertEqual(r["state"], "V PÁSME")

    def test_shopping_not_affected(self):
        self.assertEqual(ba.cap_check(capped(channel="SHOPPING"), 1000.0, 1000)["state"], "V PÁSME")

    def test_no_cap_does_not_suggest_ineffective_one(self):
        r = ba.cap_check(capped(cap=None, portfolio_name=None), 1000.0, 1000)
        self.assertEqual(r["state"], "BEZ STROPU")
        self.assertNotIn("hygienický", r["text"])
        self.assertIn("ignoruje", r["text"])

    def test_target_cpa_without_cap_still_gets_hygiene(self):
        r = ba.cap_check(capped("TARGET_CPA", cap=None, portfolio_name=None, target_source="kampaň"), 1000.0, 1000)
        self.assertEqual(r["state"], "BEZ STROPU")
        self.assertIn("hygienický", r["text"])


# ---------------------------------------------------------------- nálezy 2 a 3: čakanie po zásahoch
TODAY = date(2026, 10, 22)
END = TODAY - timedelta(days=4)                  # okno končí pred 3 dobiehajúcimi dňami (lag 3)


def series(per_day: dict[tuple[date, date], float]) -> dict[date, float]:
    """{(od, do): konverzie za deň} → denná séria."""
    out = {}
    for (a, b), n in per_day.items():
        d = a
        while d <= b:
            out[d] = n
            d += timedelta(days=1)
    return out


def overperformer(**overrides) -> dict:
    """Kampaň s vlastným tROAS 400 %, ktorá ho prekonáva o 40 % a nič ju nebrzdí → bez čakania ZVÝŠIŤ CIEĽ."""
    base = {"name": "x", "budget": 100.0, "reasons": [], "lost_budget": 0.05, "lost_rank": 0.10, "utilization": 0.8,
            "daily_cost": 80.0, "portfolio": None, "brand_tis": False, "system_status": "",
            "main": {"conv": 100.0, "cost": 2400.0, "clicks": 3000.0, "value": 13440.0},
            "target_kind": "roas", "target": 4.0, "target_source": "kampaň", "ratio_main": 1.4, "ratio_recent": 1.3}
    return {**base, **overrides}


class WaitCountsRealConversions(unittest.TestCase):
    def codex_case(self):
        # zmena tROAS 6. 10., v okne 100 konverzií, z toho len 40 po dni zmeny.
        start = END - timedelta(days=ba.WINDOW_DAYS - 1)
        conv = series({(start, date(2026, 10, 6)): 60 / 18, (date(2026, 10, 7), END): 40 / 12})
        return overperformer(changes={date(2026, 10, 6): ["troas"]}, conv_series=conv, series_end=END)

    def test_codex_case_waits(self):
        verdict, reason = ba.decide(self.codex_case(), TODAY)
        self.assertEqual(verdict, "ČAKAŤ")                        # predtým odhad 15 dní → ZVÝŠIŤ CIEĽ
        self.assertIn("po zmene 40,0 z 50 konverzií v dozretých dňoch", reason)
        self.assertIn("Bez čakania by vyšlo ZVÝŠIŤ CIEĽ", reason)

    def test_estimate_alone_would_not_wait(self):
        # Bez dennej série (odhad z tempa okna) by čakanie skončilo 21. 10. — práve tá chyba z auditu.
        c = self.codex_case()
        del c["conv_series"]
        self.assertEqual(ba.decide(c, TODAY)[0], "ZVÝŠIŤ CIEĽ")

    def test_fifty_reached_ends_wait(self):
        c = overperformer(changes={date(2026, 9, 26): ["troas"]}, series_end=END,
                          conv_series=series({(date(2026, 9, 27), END): 3.0}))   # 50 dosiahnutých 13. 10.
        until, text = ba.wait_end(c, date(2026, 9, 26), ["troas"], TODAY)
        self.assertEqual(until, date(2026, 10, 14))
        self.assertIn("nazbierala 2026-10-13", text)
        self.assertEqual(ba.decide(c, TODAY)[0], "ZVÝŠIŤ CIEĽ")

    def test_minimum_days_still_apply(self):
        # 50 konverzií za 5 dní, ale kampaň pod 100 konverziami mesačne čaká aspoň 14 dní.
        c = overperformer(main={"conv": 60.0, "cost": 2400.0, "clicks": 3000.0, "value": 13440.0},
                          conv_series=series({(date(2026, 10, 2), END): 10.0}), series_end=END)
        until, text = ba.wait_end(c, date(2026, 10, 1), ["troas"], TODAY)
        self.assertEqual(until, date(2026, 10, 15))
        self.assertIn("platí minimum 14 dní", text)

    def test_cap_30_days(self):
        c = overperformer(conv_series=series({(date(2026, 9, 20), END): 0.5}), series_end=END)
        until, text = ba.wait_end(c, date(2026, 9, 19), ["troas"], TODAY)
        self.assertEqual(until, date(2026, 10, 19))
        self.assertIn("najviac 30 dní", text)

    def test_change_in_lag_days_uses_window_rate(self):
        # Zmena 20. 10. je po konci okna: po nej ešte nič nie je, zvyšok z tempa okna (100 / 30 denne).
        c = overperformer(conv_series=series({(END - timedelta(days=29), END): 100 / 30}), series_end=END)
        until, text = ba.wait_end(c, date(2026, 10, 20), ["troas"], TODAY)
        self.assertEqual(until, TODAY + timedelta(days=15))
        self.assertIn("tempa okna", text)

    def test_portfolio_series_counts_all_campaigns(self):
        # Kampaň má po zmene 10 konverzií, portfólio 60: rozhoduje portfólio.
        c = overperformer(changes={date(2026, 10, 1): ["troas"]}, series_end=END, pool_conv=120.0,
                          conv_series=series({(date(2026, 10, 2), END): 60 / 17}))
        self.assertEqual(ba.decide(c, TODAY)[0], "ZVÝŠIŤ CIEĽ")

    def test_late_conversions_add_seven_days(self):
        c = overperformer(conv_series=series({(date(2026, 10, 2), END): 10.0}), series_end=END, late_share=0.3)
        until, _ = ba.wait_end(c, date(2026, 10, 1), ["troas"], TODAY)
        self.assertEqual(until, date(2026, 10, 15))                # 7 (100+ konverzií) + 7 neskoré

    def test_budget_change_keeps_fixed_days(self):
        c = overperformer(main={"conv": 60.0, "cost": 2400.0, "clicks": 3000.0, "value": 13440.0},
                          conv_series={}, series_end=END)
        self.assertEqual(ba.wait_end(c, date(2026, 10, 7), ["rozpocet"], TODAY), (date(2026, 10, 21), ""))


class LatestWaitWins(unittest.TestCase):
    def test_codex_case(self):
        # tROAS 2. 10., veľký rozpočet 7. 10., 60 konverzií mesačne. Cieľ čaká do 27. 10., rozpočet do 21. 10.
        c = overperformer(main={"conv": 60.0, "cost": 2400.0, "clicks": 3000.0, "value": 13440.0},
                          changes={date(2026, 10, 2): ["troas"], date(2026, 10, 7): ["rozpocet"]})
        verdict, reason = ba.decide(c, TODAY)
        self.assertEqual(verdict, "ČAKAŤ")                        # predtým ZVÝŠIŤ CIEĽ
        self.assertIn("zásah 2026-10-02 (troas)", reason)
        self.assertIn("hodnotiť od 2026-10-27", reason)
        self.assertIn("neskorší zásah 2026-10-07 (rozpocet) by čakal kratšie", reason)
        self.assertEqual(c["wait_until"], date(2026, 10, 27))

    def test_codex_case_with_real_series(self):
        c = overperformer(main={"conv": 60.0, "cost": 2400.0, "clicks": 3000.0, "value": 13440.0},
                          changes={date(2026, 10, 2): ["troas"], date(2026, 10, 7): ["rozpocet"]},
                          conv_series=series({(date(2026, 9, 19), END): 2.0}), series_end=END)
        verdict, reason = ba.decide(c, TODAY)
        self.assertEqual(verdict, "ČAKAŤ")
        self.assertIn("po zmene 32,0 z 50 konverzií", reason)        # 3.–18. 10. po 2

    def test_single_change_unchanged(self):
        c = overperformer(changes={date(2026, 10, 1): ["rozpocet"]})
        self.assertEqual(ba.decide(c, TODAY)[0], "ZVÝŠIŤ CIEĽ")    # 7 dní pri 100 konverziách, dávno po

    def test_change_days_keeps_every_day(self):
        rows = [{"event_id": "1", "cas": "2026-10-02 10:00:00", "paka": "troas", "kampan_id": "5"},
                {"event_id": "2", "cas": "2026-10-07 10:00:00", "paka": "rozpocet", "kampan_id": "5;6"}]
        days = ba.change_days("x", ba.COOLDOWN_LEVERS, rows)
        self.assertEqual(days["5"], {date(2026, 10, 2): ["troas"], date(2026, 10, 7): ["rozpocet"]})
        self.assertEqual(ba.last_changes("x", ba.COOLDOWN_LEVERS, rows)["5"], (date(2026, 10, 7), ["rozpocet"]))


# ---------------------------------------------------------------- nález 4: portfólio
def member(name, lost_rank, cost=1200.0, **overrides) -> dict:
    """Kampaň portfólia s tROAS 400 %: hlavné plnenie 140 %, nedávne 130 %, rozpočet nebrzdí."""
    c = overperformer(**{"name": name, "lost_rank": lost_rank, "portfolio": "customers/1/biddingStrategies/9",
                         "portfolio_name": "Shopping", "target_source": "portfólio", "pool_conv": 120.0, "pool_size": 2,
                         "main": {"conv": 60.0, "cost": cost, "clicks": 1500.0, "value": cost * 5.6},
                         "recent": {"conv": 28.0, "cost": cost * 0.5, "clicks": 700.0, "value": cost * 0.5 * 5.2},
                         "mature_main": 1.0, "mature_recent": 1.0, **overrides})
    c["verdict"], c["reason"] = ba.decide(c, TODAY)
    return c


class PortfolioOneDecision(unittest.TestCase):
    def test_codex_case_opposite_steps(self):
        a, b = member("A", 0.10), member("B", 0.30)
        self.assertEqual((a["verdict"], b["verdict"]), ("ZVÝŠIŤ CIEĽ", "UVOĽNIŤ CIEĽ"))    # pôvodný rozpor
        ba.reconcile_portfolios([a, b], TODAY)
        self.assertEqual((a["verdict"], b["verdict"]), ("PREVERIŤ", "PREVERIŤ"))
        self.assertIn("A ZVÝŠIŤ CIEĽ; B UVOĽNIŤ CIEĽ", a["reason"])
        self.assertIn("Kampaň samotná: ZVÝŠIŤ CIEĽ", a["reason"])
        self.assertTrue(a["portfolio_conflict"])

    def test_same_step_for_whole_portfolio(self):
        a, b = member("A", 0.25), member("B", 0.30)
        ba.reconcile_portfolios([a, b], TODAY)
        self.assertEqual((a["verdict"], b["verdict"]), ("UVOĽNIŤ CIEĽ", "UVOĽNIŤ CIEĽ"))
        self.assertIn("portfólio Shopping ako celok (2 kampaní)", a["reason"])
        self.assertIn("Krok urob raz za portfólio", a["reason"])

    def test_step_not_backed_by_whole(self):
        # Malá kampaň s veľkou stratou na hodnotení, veľká bez nej: za celok strata 13 %, uvoľniť nevychádza.
        a, b = member("A", 0.10, cost=4000.0), member("B", 0.40, cost=400.0)
        self.assertEqual(b["verdict"], "UVOĽNIŤ CIEĽ")
        ba.reconcile_portfolios([a, b], TODAY)
        self.assertEqual(b["verdict"], "PREVERIŤ")
        self.assertIn("za portfólio ako celok vychádza", b["reason"])

    def test_waiting_member_holds_portfolio_step(self):
        a, b = member("A", 0.25), member("B", 0.30)
        a.update(verdict="ČAKAŤ", wait_until=date(2026, 10, 30))
        ba.reconcile_portfolios([a, b], TODAY)
        self.assertEqual(b["verdict"], "ČAKAŤ")
        self.assertEqual(b["wait_until"], date(2026, 10, 30))
        self.assertIn("kampaň A toho istého portfólia", b["reason"])

    def test_single_campaign_portfolio_untouched(self):
        b = member("B", 0.30, pool_size=1)
        before = b["reason"]
        ba.reconcile_portfolios([b], TODAY)
        self.assertEqual((b["verdict"], b["reason"]), ("UVOĽNIŤ CIEĽ", before))



# ---------------------------------------------------------------- nález 6: CONV_SHIFT
def acts(days, cat_a, cat_b, names=("Formulár", "Kvalifikovaný lead")):
    return {names[0]: {"cat": cat_a, "days": {d: a for d, _, a in days}},
            names[1]: {"cat": cat_b, "days": {d: n - a for d, n, a in days}}}


class ShiftPair(unittest.TestCase):
    def test_codex_case_funnel_steps_not_paired(self):
        # formulár a kvalifikovaný lead s meniacim sa pomerom → predtým „posun v meraní“ o 53 %.
        days = share_days(shift_at=40, new_share=0.85)
        self.assertIsNone(dc.measurement_shift(acts(days, "SUBMIT_LEAD_FORM", "QUALIFIED_LEAD"), days[0][0], days[-1][0]))

    def test_same_category_is_auto_pair(self):
        days = share_days(shift_at=40, new_share=0.85)
        r = dc.measurement_shift(acts(days, "SUBMIT_LEAD_FORM", "SUBMIT_LEAD_FORM"), days[0][0], days[-1][0])
        self.assertEqual((r["group"], r["confirmed"]), ("dopyty", False))

    def test_confirmed_pair_across_categories(self):
        # Používateľ potvrdí, že import z CRM a formulár merajú to isté → dvojica platí aj pri rôznych kategóriách.
        days = share_days(shift_at=40, new_share=0.85)
        r = dc.measurement_shift(acts(days, "SUBMIT_LEAD_FORM", "IMPORTED_LEAD"), days[0][0], days[-1][0],
                                 ["Formulár", "Kvalifikovaný lead"])
        self.assertEqual((r["a"], r["b"], r["confirmed"]), ("Formulár", "Kvalifikovaný lead", True))

    def test_confirmed_pair_missing_action_skips(self):
        days = share_days(shift_at=40, new_share=0.85)
        self.assertIsNone(dc.measurement_shift(acts(days, "PURCHASE", "PURCHASE"), days[0][0], days[-1][0],
                                               ["Formulár", "Purchase - GA4"]))

    def test_largest_same_category_pair_wins(self):
        days = share_days(total=30)
        a = acts(days, "PURCHASE", "PURCHASE", ("Nákup Ads", "Nákup GA4"))
        a["Formulár"] = {"cat": "SUBMIT_LEAD_FORM", "days": {d: 40.0 for d, _, _ in days}}
        self.assertEqual(dc.shift_pair(a, lambda x: sum(x["days"].values()), None)[1:3], ("Nákup Ads", "Nákup GA4"))



# ---------------------------------------------------------------- nález 1: údržba labelov
JS = Path(__file__).resolve().parent.parent / "google-ads-scripts" / "product-bucketing-monitor.js"
NODE_CLASSIFY = """
const fs = require('fs'), vm = require('vm');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const ctx = {};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(input.path, 'utf8'), ctx);
Object.assign(ctx.CONFIG, input.config);
console.log(JSON.stringify(ctx.classify(input.agg).buckets));
"""


def js_classify(agg: dict, shrinkage: bool) -> dict:
    config = {"MIN_CLICKS": P["min_clicks"], "PLATINUM_MIN": P["platinum_min"], "PLATINUM_MAX": P["platinum_max"],
              "PLATINUM_VALUE_SHARE": P["platinum_value_share"], "PLATINUM_MIN_SALES": P["platinum_min_sales"],
              "SHRINKAGE": shrinkage}
    rows = {k: {"clicks": x[0], "cost": x[1], "conv": x[2], "value": x[3]} for k, x in agg.items()}
    out = subprocess.run(["node", "-e", NODE_CLASSIFY], input=json.dumps({"path": str(JS), "config": config, "agg": rows}),
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@unittest.skipUnless(shutil.which("node"), "node nie je nainštalovaný")
class MonitorMatchesAnalysis(unittest.TestCase):
    def test_codex_case_small_product(self):
        # produkt „small“ Python (Empirical Bayes) GOLD, JS SILVER.
        py, _ = pb.classify(account(), set(), dict(P, shrinkage=True))
        js = js_classify(account(), True)
        self.assertEqual(js["small"], "GOLD")
        self.assertEqual(js, py)

    def test_raw_roas_mode_matches(self):
        py, _ = pb.classify(account(), set(), dict(P, shrinkage=False))
        self.assertEqual(js_classify(account(), False), py)

    def test_no_real_differences_matches(self):
        agg = {f"p{i}": [100, 100.0, 4.0, 400.0 + i, set()] for i in range(8)}
        agg["zero"] = [100, 120.0, 0.0, 0.0, set()]
        py, _ = pb.classify(agg, set(), dict(P, shrinkage=True))
        self.assertEqual(js_classify(agg, True), py)


class AdsConfig(unittest.TestCase):
    def config(self, cfg, shrinkage=True):
        params = dict(P, shrinkage=shrinkage)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            pb.print_ads_config(cfg, lambda name, default=None: cfg.get(name, default), "id", None,
                                "product_type_level1", None, None, "custom_label_4", "BKT_", params, set(), 30)
        return buf.getvalue()

    def test_shrinkage_carried(self):
        self.assertIn("SHRINKAGE: true", self.config({"campaign_ids": ["1"]}))
        self.assertIn("SHRINKAGE: false", self.config({"campaign_ids": ["1"]}, shrinkage=False))

    def test_margin_basis_refused(self):
        with self.assertRaises(SystemExit) as e:
            self.config({"campaign_ids": ["1"], "bucketing_basis": "marza"})
        self.assertIn("maržu nepočíta", str(e.exception))


if __name__ == "__main__":
    unittest.main()

"""Regresné testy k vlastným monitorom (scripts/custom_monitors.py) a ich napojeniu do daily_check.py.

Monitory zadané vetou. Testy overujú formát, dotaz, súčty po dňoch,
odvodené metriky, porovnanie s predošlým oknom, podmienku voči účtu, prepočet meny a to, že zlý monitor nezhodí
dennú kontrolu. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import enum
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import custom_monitors as cm  # noqa: E402
import daily_check as dc  # noqa: E402

END = date(2026, 11, 16)


class Channel(enum.IntEnum):
    SEARCH = 2
    SHOPPING = 4


def row(day: date, name: str, cost: float = 0.0, clicks: int = 0, impr: int = 0, conv: float = 0.0,
        value: float = 0.0, channel: Channel = Channel.SEARCH, term: str | None = None):
    return NS(
        campaign=NS(name=name, id=hash(name) % 10_000, advertising_channel_type=channel),
        search_term_view=NS(search_term=term),
        segments=NS(date=day.isoformat()),
        metrics=NS(cost_micros=int(cost * 1e6), clicks=clicks, impressions=impr, conversions=conv,
                   conversions_value=value, all_conversions=conv, view_through_conversions=0),
    )


def monitor(**kw) -> dict:
    m = {"id": "test-monitor", "name": "Test", "enabled": True, "accounts": "*", "resource": "campaign",
         "dimensions": ["campaign.name"], "window_days": 1,
         "conditions": [{"metric": "cost", "op": ">=", "value": 300}, {"metric": "conversions", "op": "==", "value": 0}]}
    m.update(kw)
    return m


class FakeGa:
    """GoogleAdsService.search: vráti riadky podľa toho, či dotaz ide na monitor, alebo na súčty účtu."""

    def __init__(self, rows, account_rows=None, fail=False):
        self.rows, self.account_rows, self.fail, self.queries = rows, account_rows, fail, []

    def search(self, customer_id, query):
        self.queries.append(query)
        if self.fail:
            raise RuntimeError("Unrecognized field in the query: 'campaign.nazov'")
        if self.account_rows is not None and query.startswith("SELECT campaign.id,"):
            return self.account_rows
        return self.rows


class Validate(unittest.TestCase):
    def test_valid_example_file(self):
        monitors = cm.load_monitors()
        clients = {a["client"] for a in dc.load_config()["accounts"]}
        self.assertEqual(cm.validate(monitors, clients), [])

    def test_errors(self):
        bad = monitor(id="Zlé ID", window_days=0, severity="VEĽKÉ",
                      conditions=[{"metric": "cost_prev", "op": "~", "value": "300"}],
                      where=["segments.date DURING LAST_7_DAYS"], accounts=["neexistuje"])
        errors = " | ".join(cm.validate([bad, monitor(), monitor()], {"svetloshop"}))
        for part in ("id musí", "window_days", "severity", "compare_previous", "op „~“", "value musí",
                     "dátum dopĺňa skript", "neznámi klienti", "duplicitné"):
            self.assertIn(part, errors)

    def test_account_ref_value(self):
        ok = monitor(conditions=[{"metric": "cpa", "op": ">=", "value": {"account": "cpa", "mult": 2}}])
        self.assertEqual(cm.validate([ok]), [])
        bad = monitor(conditions=[{"metric": "cpa", "op": ">=", "value": {"account": "nic", "mult": 2}}])
        self.assertTrue(cm.validate([bad]))


class Query(unittest.TestCase):
    def test_build_query(self):
        q = cm.build_query(monitor(where=["campaign.status = 'ENABLED'"]), date(2026, 11, 1), END)
        self.assertTrue(q.startswith("SELECT campaign.name, segments.date, metrics.cost_micros"))
        self.assertIn("FROM campaign WHERE segments.date BETWEEN '2026-11-01' AND '2026-11-16'", q)
        self.assertIn("campaign.experiment_type = 'BASE'", q)
        self.assertIn("campaign.status = 'ENABLED'", q)
        self.assertNotIn("view_through", q)

    def test_customer_resource_without_campaign_filter(self):
        q = cm.build_query(monitor(resource="customer", dimensions=["customer.descriptive_name"]), END, END)
        self.assertNotIn("experiment_type", q)

    def test_prefix_adds_campaign_name(self):
        q = cm.build_query(monitor(resource="search_term_view", dimensions=["search_term_view.search_term"]),
                           END, END, need_campaign_name=True)
        self.assertIn("search_term_view.search_term, campaign.name, segments.date", q)

    def test_metric_only_when_used(self):
        m = monitor(conditions=[{"metric": "view_through_conversions", "op": ">=", "value": 1}])
        self.assertIn("metrics.view_through_conversions", cm.build_query(m, END, END))

    def test_span_start(self):
        self.assertEqual(cm.span_start(monitor(window_days=7), END), date(2026, 11, 10))
        self.assertEqual(cm.span_start(monitor(window_days=7, compare_previous=True), END), date(2026, 11, 3))
        self.assertEqual(cm.span_start(monitor(window_days=1), END, backtest=30), date(2026, 10, 17))


class Evaluate(unittest.TestCase):
    def run_monitor(self, m, rows, factor=1.0, account_rows=None, prefix=None):
        daily, labels = cm.collect(rows, m, prefix)
        acc = None
        if account_rows is not None:
            acc_m = {"resource": "campaign", "dimensions": ["campaign.id"], "conditions": m["conditions"]}
            acc, _ = cm.collect(account_rows, acc_m)
        return cm.evaluate(m, daily, labels, END, factor, acc)

    def test_example(self):
        rows = [row(END, "a", cost=320), row(END, "b", cost=500, conv=1), row(END, "c", cost=120),
                row(END - timedelta(days=1), "c", cost=400)]
        hits = self.run_monitor(monitor(), rows)
        self.assertEqual([h["labels"]["campaign.name"] for h in hits], ["a"])

    def test_window_sums_days(self):
        rows = [row(END - timedelta(days=i), "a", cost=30) for i in range(14)]   # 420 za 14 dní
        rows.append(row(END - timedelta(days=14), "a", conv=3))                  # mimo okna
        self.assertEqual(len(self.run_monitor(monitor(window_days=14), rows)), 1)
        self.assertEqual(self.run_monitor(monitor(window_days=15), rows), [])

    def test_currency_factor_money_only(self):
        rows = [row(END, "a", cost=8000, clicks=50)]
        m = monitor(conditions=[{"metric": "cost", "op": ">=", "value": 300},
                                {"metric": "clicks", "op": ">=", "value": 40}])
        self.assertEqual(len(self.run_monitor(m, rows, factor=25.0)), 1)    # 8000 CZK ≥ 7500, kliky bez prepočtu
        self.assertEqual(self.run_monitor(m, rows, factor=400.0), [])       # 8000 HUF < 120 000

    def test_derived_and_none(self):
        rows = [row(END, "a", cost=100, clicks=0, impr=0), row(END, "b", cost=100, clicks=50, impr=1000, value=150)]
        m = monitor(conditions=[{"metric": "ctr", "op": "<", "value": 10}])
        self.assertEqual([h["labels"]["campaign.name"] for h in self.run_monitor(m, rows)], ["b"])  # a: CTR None
        roas = monitor(conditions=[{"metric": "roas", "op": "<", "value": 200}])
        hit = self.run_monitor(roas, rows)
        self.assertEqual([h["labels"]["campaign.name"] for h in hit], ["a", "b"])
        self.assertAlmostEqual(hit[1]["values"]["roas"], 150.0)   # ROAS v % ako cieľ tROAS

    def test_compare_previous(self):
        rows = []
        for i in range(7):
            rows.append(row(END - timedelta(days=i), "a", clicks=10, impr=1000))       # CTR 1 %
            rows.append(row(END - timedelta(days=7 + i), "a", clicks=20, impr=1000))   # predtým 2 %
        m = monitor(window_days=7, compare_previous=True,
                    conditions=[{"metric": "ctr_change_pct", "op": "<=", "value": -30},
                                {"metric": "impressions_prev", "op": ">=", "value": 500}])
        hits = self.run_monitor(m, rows)
        self.assertEqual(len(hits), 1)
        self.assertAlmostEqual(hits[0]["values"]["ctr_change_pct"], -50.0)

    def test_drop_to_zero_without_row(self):
        # Kontrola 19. 11. 2026, bod 2: včera 100, dnes žiadny riadok z API → pokles −100 %, nie „neznáme“.
        m = monitor(compare_previous=True, conditions=[{"metric": "cost_change_pct", "op": "<=", "value": -90}])
        hits = self.run_monitor(m, [row(END - timedelta(days=1), "a", cost=100, clicks=50, impr=1000)])
        self.assertEqual(len(hits), 1)
        self.assertEqual((hits[0]["values"]["cost"], hits[0]["values"]["cost_change_pct"]), (0.0, -100.0))
        self.assertIsNone(hits[0]["values"]["cpc"])                   # pomer bez kliku ostáva neznámy
        near = [row(END - timedelta(days=1), "a", cost=100), row(END, "a", cost=1)]
        self.assertEqual(len(self.run_monitor(m, near)), 1)            # 100 → 1
        new = [row(END, "b", cost=50)]                                 # bez predošlej histórie: zmena neznáma
        self.assertEqual(self.run_monitor(m, new), [])
        zero_clicks = monitor(window_days=1, conditions=[{"metric": "clicks", "op": "==", "value": 0}])
        span = [row(END - timedelta(days=3), "a", cost=20, clicks=4, impr=300)]   # riadok skôr v období, dnes nič
        daily, labels = cm.collect(span, zero_clicks)
        self.assertEqual(len(cm.evaluate(zero_clicks, daily, labels, END)), 1)

    def test_outage_note(self):
        self.assertIsNotNone(cm.outage_note(monitor(conditions=[{"metric": "clicks", "op": "==", "value": 0}])))
        self.assertIsNone(cm.outage_note(monitor()))                   # cost >= 300 a 0 konverzií: má objem
        self.assertIsNone(cm.outage_note(monitor(compare_previous=True,
                                                 conditions=[{"metric": "clicks", "op": "==", "value": 0}])))
        self.assertIsNone(cm.outage_note(monitor(conditions=[{"metric": "ctr", "op": "<", "value": 1}])))

    def test_account_reference(self):
        rows = [row(END, "a", cost=300, conv=2), row(END, "b", cost=100, conv=4)]
        # CPA účtu = 400 / 6 = 66,7; kampaň a 150 ≥ 2 × 66,7, kampaň b 25 nie
        m = monitor(conditions=[{"metric": "cpa", "op": ">=", "value": {"account": "cpa", "mult": 2}}])
        hits = self.run_monitor(m, rows, account_rows=rows)
        self.assertEqual([h["labels"]["campaign.name"] for h in hits], ["a"])
        self.assertIn("cena za konverziu účtu 66.67 EUR", cm.hit_message(m, hits[0], "EUR"))

    def test_prefix_filters_shared_account(self):
        rows = [row(END, "VA | OSVETA | x", cost=400), row(END, "cudzia", cost=900)]
        hits = self.run_monitor(monitor(), rows, prefix="VA | OSVETA |")
        self.assertEqual([h["labels"]["campaign.name"] for h in hits], ["VA | OSVETA | x"])

    def test_enum_dimension_and_sort(self):
        rows = [row(END, "a", cost=310, channel=Channel.SHOPPING), row(END, "b", cost=900)]
        m = monitor(dimensions=["campaign.name", "campaign.advertising_channel_type"])
        hits = self.run_monitor(m, rows)
        self.assertEqual([tuple(h["labels"].values()) for h in hits], [("b", "SEARCH"), ("a", "SHOPPING")])


class Alerts(unittest.TestCase):
    def test_max_rows_and_rest(self):
        hits = [{"labels": {"campaign.name": f"k{i}"}, "values": {"cost": 400.0 - i, "conversions": 0.0},
                 "account": None} for i in range(7)]
        out = cm.to_alerts(monitor(max_rows=5, severity="VYSOKÉ", advice="Over dopyty."), hits, "EUR")
        self.assertEqual(len(out), 6)
        self.assertEqual({a["kind"] for a in out}, {"MONITOR test-monitor"})
        self.assertEqual(out[0]["severity"], "VYSOKÉ")
        self.assertIn("Test: včera útrata 400.00 EUR, konverzie 0.0. Over dopyty.", out[0]["message"])
        self.assertEqual(out[-1]["severity"], "INFO")
        self.assertIn("ešte 2 riadky", out[-1]["message"])


class DailyAlerts(unittest.TestCase):
    account = {"client": "svetloshop", "customer_id": "1", "metric": "value"}

    def test_only_enabled_and_applicable(self):
        ga = FakeGa([row(END, "a", cost=320)])
        monitors = [monitor(id="zapnuty"), monitor(id="vypnuty", enabled=False),
                    monitor(id="len-lead", only_metric="conv"), monitor(id="iny", accounts=["notebookbazar"]),
                    monitor(id="vylucene", exclude_accounts=["svetloshop"])]
        out = cm.daily_alerts(ga, self.account, END, "EUR", 1.0, monitors)
        self.assertEqual([a["kind"] for a in out], ["MONITOR zapnuty"])
        self.assertEqual(len(ga.queries), 1)

    def test_broken_monitor_is_info(self):
        out = cm.daily_alerts(FakeGa([], fail=True), self.account, END, "EUR", 1.0, [monitor()])
        self.assertEqual([(a["severity"], a["kind"]) for a in out], [("INFO", "MONITOR_ERROR")])
        self.assertIn("campaign.nazov", out[0]["message"])

    def test_skip_checks_monitor(self):
        alerts = [dc.Alert("STREDNÉ", "MONITOR test-monitor", "a", "x"), dc.Alert("STREDNÉ", "ZERO_SPEND", "a", "x")]
        kept = dc.skip_checks(alerts, {"skip_checks": ["MONITOR"]})
        self.assertEqual([a.kind for a in kept], ["ZERO_SPEND"])
        kept = dc.skip_checks(alerts, {"skip_checks": ["monitor test-monitor"]})
        self.assertEqual([a.kind for a in kept], ["ZERO_SPEND"])


if __name__ == "__main__":
    unittest.main()

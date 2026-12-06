"""Regresné testy k scripts/shift_suspects.py (zlomy a podozrivé zmeny, 20. 11. 2026). Bez API a bez zápisov."""

import random
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import shift_suspects as ss  # noqa: E402

START = date(2026, 9, 1)
WEEK = [1.2, 1.1, 1.0, 1.0, 0.9, 0.7, 0.6]          # obvyklý týždeň: víkend slabší


def poisson(rng, lam):
    """Poissonovo číslo bez numpy (Knuth), stačí pre malé až stredné lambda."""
    if lam > 60:
        return max(0, round(rng.gauss(lam, lam ** 0.5)))
    limit, k, p = pow(2.718281828459045, -lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def days_with_clicks(levels, seed=7):
    """{deň: riadok} s klikmi podľa úrovní [(počet dní, kliky za priemerný deň)] a týždenného vzoru."""
    rng, out, d = random.Random(seed), {}, START
    for n, lam in levels:
        for _ in range(n):
            row = ss.blank()
            row["clicks"] = poisson(rng, lam * WEEK[d.weekday()])
            row["impressions"] = row["clicks"] * 20
            out[d] = row
            d += timedelta(days=1)
    return out


class Shifts(unittest.TestCase):
    def test_step_change_is_found_on_its_day(self):
        days = days_with_clicks([(40, 100), (30, 60)])
        found = ss.find_shifts(ss.series(days, "clicks", max(days)), 0.2)
        self.assertEqual(len(found), 1)
        self.assertLessEqual(abs((found[0]["day"] - (START + timedelta(days=40))).days), 1)
        self.assertAlmostEqual(found[0]["change"], -0.4, delta=0.08)

    def test_weekly_pattern_alone_is_not_a_shift(self):
        days = days_with_clicks([(84, 100)], seed=3)
        self.assertEqual(ss.find_shifts(ss.series(days, "clicks", max(days)), 0.2), [])

    def test_short_dip_and_back_is_one_blip(self):
        days = days_with_clicks([(35, 100), (10, 40), (35, 100)], seed=11)
        found = ss.find_shifts(ss.series(days, "clicks", max(days)), 0.2)
        self.assertEqual(len(found), 1)
        self.assertIn("blip_end", found[0])

    def test_drop_to_zero_with_one_last_day_is_kept(self):
        # SK | SHO | CPC | Okná 9/2026: 19 klikov v posledný deň, potom nula; filter jedného dňa ho nesmie vyradiť
        days = days_with_clicks([(30, 110)])
        last = max(days)
        for i in range(1, 15):
            row = ss.blank()
            row["clicks"] = 19 if i == 1 else 0
            days[last + timedelta(days=i)] = row
        found = ss.find_shifts(ss.series(days, "clicks", max(days)), 0.2)
        self.assertTrue(found and found[0]["change"] < -0.9)

    def test_conversions_wait_for_lag(self):
        days = days_with_clicks([(30, 50)])
        conv_end = START + timedelta(days=20)
        self.assertEqual(max(d for d, _, _ in ss.series(days, "cvr", conv_end)), conv_end)
        self.assertEqual(max(d for d, _, _ in ss.series(days, "clicks", conv_end)), max(days))


class Scoring(unittest.TestCase):
    def shift(self, day, metric="cpc", campaign="1", strength=100):
        return {"day": day, "metric": metric, "campaign_id": campaign, "strength": strength}

    def test_budget_vs_target_for_cpc(self):
        d = date(2026, 10, 12)
        sus = [ss.suspect(d - timedelta(days=1), "cieľ a ponuky", "tis 90 %", "1"),
               ss.suspect(d - timedelta(days=1), "rozpočet", "8 → 15", "1"),
               ss.suspect(d - timedelta(days=1), "cieľ a ponuky", "iná kampaň", "2"),
               ss.suspect(d + timedelta(days=1), "cieľ a ponuky", "po zlome", "1")]
        ranked = ss.rank_suspects(self.shift(d), sus)
        self.assertEqual([x["text"] for _, x in ranked], ["tis 90 %", "8 → 15", "iná kampaň"])
        self.assertEqual(ranked[0][0], 1.0)

    def test_weak_shift_allows_change_a_day_after(self):
        d = date(2026, 10, 12)
        sus = [ss.suspect(d + timedelta(days=1), "rozpočet", "deň po", "1")]
        self.assertEqual(ss.rank_suspects(self.shift(d, "clicks", strength=100), sus), [])
        self.assertEqual(len(ss.rank_suspects(self.shift(d, "clicks", strength=20), sus)), 1)

    def test_account_shift_weights_campaign_by_share(self):
        d = date(2026, 10, 12)
        sus = [ss.suspect(d, "rozpočet", "veľká", "1"), ss.suspect(d, "rozpočet", "malá", "2")]
        ranked = ss.rank_suspects(self.shift(d, "clicks", campaign=None), sus, {"1": 0.9, "2": 0.05})
        self.assertEqual([x["text"] for _, x in ranked], ["veľká", "malá"])

    def test_same_day_log_of_same_kind_is_context_other_kind_stays(self):
        d = date(2026, 10, 11)
        log = dict(who="log klienta")
        ranked = [(1.0, ss.suspect(d, "rozpočet", "rozpočet 8 → 15", "1")),
                  (0.7, {**ss.suspect(d, "rozpočet", "log: rozpočet do generic"), **log}),
                  (0.7, {**ss.suspect(d, "meranie", "log: Meranie opravené (GTM verzia 29)"), **log})]
        keep, context = ss.merge_log(ranked)
        self.assertEqual([x["text"] for _, x in keep], ["rozpočet 8 → 15", "log: Meranie opravené (GTM verzia 29)"])
        self.assertEqual([x["text"] for x in context], ["log: rozpočet do generic"])

    def test_account_wide(self):
        d = date(2026, 10, 5)
        shifts = [{"metric": "cvr", "change": -0.4, "day": d + timedelta(days=i % 3), "campaign_id": str(i)}
                  for i in range(4)]
        wide = ss.account_wide(shifts, {"cvr": 6})
        self.assertEqual(len(wide), 1)
        self.assertEqual(len(wide[0]["campaigns"]), 4)
        self.assertEqual(ss.account_wide(shifts, {"cvr": 12}), [])


class Sources(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.old = ss.CLIENTS_DIR, ss.ARCHIVE_DIR
        ss.CLIENTS_DIR, ss.ARCHIVE_DIR = self.tmp, self.tmp
        (self.tmp / "klient" / "reports" / "dailycheck").mkdir(parents=True)

    def tearDown(self):
        ss.CLIENTS_DIR, ss.ARCHIVE_DIR = self.old

    def test_log_keeps_only_actions(self):
        (self.tmp / "klient" / "log.md").write_text(
            "## 2026-10-18 — rozpočet do generic a batérií (implementované)\n"
            "## 2026-10-18 — naming so stratégiou a UTM podľa štandardu (implementované)\n"
            "## 2026-10-24 — brand: dni bez zobrazení (len čítanie, nič nemenené)\n"
            "## 2026-10-21 — Vyhodnotenie zmeny Smart Biddingu\n"
            "## 2026-10-11 — Meranie opravené (GTM verzia 29)\n", encoding="utf-8")
        out = ss.from_log("klient", date(2026, 10, 1))
        self.assertEqual([(x["kind"], x["day"].day) for x in out], [("rozpočet", 18), ("meranie", 11)])

    def test_daily_check_runs_start_a_day_before_first_report(self):
        row = "| VYSOKÉ | `FEED_DROP` | účet | Produkty: 96 (obvykle 130). |\n"
        for day in ("2026-11-09", "2026-11-10", "2026-11-20"):
            (self.tmp / "klient" / "reports" / "dailycheck" / f"{day}.md").write_text(row, encoding="utf-8")
        out = ss.from_daily_check("klient", date(2026, 11, 1), {})
        self.assertEqual([x["day"] for x in out], [date(2026, 11, 8), date(2026, 11, 19)])
        self.assertEqual(out[0]["kind"], "feed a ceny")

    def test_archive_groups_one_budget_change(self):
        head = ("event_id,cas,klient,customer_id,zdroj,operacia,pole,paka,pred,po,jednotka,kampan_id,kampan,"
                "strategia_pri_zapise,kto,cez,zapisane\n")
        rows = [
            "e1,2026-10-15 10:00:00,klient,1,CAMPAIGN_BUDGET,UPDATE,amount_micros,rozpocet,,10,EUR,5,K,,a@b,API,x",
            "e2,2026-10-15 10:00:00,klient,1,CAMPAIGN_BUDGET,CREATE,name,rozpocet_nastavenie,,K – rozpočet,,5,K,,a@b,API,x",
            "e3,2026-10-15 10:00:00,klient,1,CAMPAIGN,UPDATE,campaign_budget,priradeny_rozpocet,,customers/1/b/2,,5,K,,a@b,API,x",
            "e4,2026-10-15 10:00:00,klient,1,CAMPAIGN,UPDATE,name,nazov,a,b,,5,K,,a@b,API,x",
        ]
        (self.tmp / "klient.csv").write_text(head + "\n".join(rows) + "\n", encoding="utf-8")
        out, _ = ss.from_archive("klient", date(2026, 10, 1))
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["text"], "rozpocet — → 10 EUR")


if __name__ == "__main__":
    unittest.main()

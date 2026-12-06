"""Regresné testy zamietnutí podľa stratených klikov, vzorky stránok a overenia opravy v /feed-audit
.

Bežia bez API a bez siete:
    .venv/bin/python -m unittest discover -s tests -v
"""

import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import feed_audit as fa  # noqa: E402


def days(n):
    from datetime import date, timedelta
    start = date(2026, 8, 11)
    return [(start + timedelta(days=i)).isoformat() for i in range(n)]


class DropStartTest(unittest.TestCase):
    def test_clear_drop_found_on_right_day(self):
        # Príklad z videa v malom: ~190 klikov denne, od dňa 42 ~15 (7 týždňov pred koncom pri 91 dňoch).
        series = [190] * 42 + [15] * 49
        self.assertEqual(fa.drop_start(series), 42)

    def test_recent_drop_six_days_ago(self):
        series = [200] * 85 + [65] * 6          # cenová chyba spred 6 dní
        self.assertEqual(fa.drop_start(series), 85)

    def test_noise_without_drop(self):
        rnd = random.Random(7)
        series = [rnd.choice([3, 4, 5, 6, 7]) for _ in range(91)]
        self.assertIsNone(fa.drop_start(series))

    def test_small_volumes_no_false_drop(self):
        # SK objemy: klik každý tretí deň, posledné dni náhodou bez kliku. Zlom to nie je.
        series = [1, 0, 0] * 28 + [0] * 7
        self.assertIsNone(fa.drop_start(series))

    def test_sparse_to_zero_is_drop_but_small_loss(self):
        # 12 klikov za 6 týždňov, potom 52 dní nula: skutočný prepad, ale v poradí príčin dole (~2 kliky/týždeň).
        d = days(91)
        series = [1, 0, 0, 1, 0, 0, 0] * 6 + [0] * 49
        daily = {day: {"a": c, "o": 30} for day, c in zip(d, series)}
        imp = fa.cause_impact(d, daily, {"a"})
        self.assertIsNotNone(imp["drop_day"])
        self.assertLess(imp["lost_week"], 3)

    def test_rise_is_not_drop(self):
        self.assertIsNone(fa.drop_start([5] * 50 + [40] * 41))

    def test_old_drop_recovered_is_not_reported(self):
        # Prepad a návrat: posledných 7 dní nie je o 30 % pod úrovňou pred zlomom.
        self.assertIsNone(fa.drop_start([100] * 30 + [10] * 20 + [100] * 41))


class CauseImpactTest(unittest.TestCase):
    def test_lost_clicks_and_share(self):
        d = days(91)
        daily = {}
        for i, day in enumerate(d):
            affected = 20 if i < 63 else 2
            daily[day] = {"a1": affected // 2, "a2": affected - affected // 2, "other": 80}
        imp = fa.cause_impact(d, daily, {"a1", "a2"})
        self.assertEqual(imp["drop_day"], d[63])
        self.assertEqual(imp["before_week"], 140.0)
        self.assertEqual(imp["last7"], 14)
        self.assertEqual(imp["lost_week"], 126.0)
        self.assertAlmostEqual(imp["share_before"], 0.2)
        self.assertAlmostEqual(imp["share_now"], 2 / 82)

    def test_no_clicks_waits(self):
        d = days(91)
        imp = fa.cause_impact(d, {day: {"other": 50} for day in d}, {"x"})
        self.assertEqual(imp["clicks_window"], 0)
        self.assertIsNone(imp["drop_day"])
        self.assertEqual(imp["lost_week"], 0)


class FixVerdictTest(unittest.TestCase):
    BASE = {"count": 410, "share_before": 0.115}

    def test_step1_threshold_two_percent(self):
        self.assertTrue(fa.fix_verdict(self.BASE, 7, None, True)["step1"])     # 410 → menej než 8
        self.assertFalse(fa.fix_verdict(self.BASE, 9, None, True)["step1"])

    def test_small_cause_needs_zero(self):
        self.assertFalse(fa.fix_verdict({"count": 29, "share_before": 0.02}, 1, None, True)["step1"])
        self.assertTrue(fa.fix_verdict({"count": 29, "share_before": 0.02}, 0, None, True)["step1"])

    def test_share_return(self):
        self.assertEqual(fa.fix_verdict(self.BASE, 0, 0.11, True)["step2"], "vrátil sa")
        self.assertEqual(fa.fix_verdict(self.BASE, 0, 0.07, True)["step2"], "čiastočne")
        self.assertEqual(fa.fix_verdict(self.BASE, 0, 0.02, True)["step2"], "nevrátil sa")
        self.assertIn("orientačné", fa.fix_verdict(self.BASE, 0, 0.11, False)["step2"])


class PriceTest(unittest.TestCase):
    def test_parse_price_formats(self):
        self.assertEqual(fa.parse_price("1 299,90 €"), 1299.9)
        self.assertEqual(fa.parse_price("1.299,90"), 1299.9)
        self.assertEqual(fa.parse_price("1,299.90"), 1299.9)
        self.assertEqual(fa.parse_price("12,5"), 12.5)
        self.assertEqual(fa.parse_price("12 990"), 12990.0)
        self.assertEqual(fa.parse_price(39.47), 39.47)
        self.assertIsNone(fa.parse_price("na dopyt"))

    def test_page_prices_jsonld_graph_and_meta(self):
        html = """<html><head><title>Reflektor</title>
        <script type="application/ld+json">{"@context":"https://schema.org","@graph":[{"@type":"Product","name":"P",
          "offers":[{"@type":"Offer","price":"39.47","priceCurrency":"EUR"},
                    {"@type":"AggregateOffer","lowPrice":"35,00","highPrice":"52.63","priceCurrency":"EUR"}]}]}</script>
        <meta property="product:price:amount" content="39.47"></head></html>"""
        prices, cur = fa.page_prices(html)
        self.assertEqual(prices, [35.0, 39.47, 52.63])
        self.assertEqual(cur, {"EUR"})

    def test_page_prices_itemprop_and_broken_json(self):
        html = '<script type="application/ld+json">{nefunkčné</script><span itemprop="price" content="20.49">20,49 €</span>'
        self.assertEqual(fa.page_prices(html)[0], [20.49])

    def test_verdicts(self):
        self.assertEqual(fa.price_verdict([39.47], 52.63, 39.47)[0], "zhoda")
        self.assertEqual(fa.price_verdict([52.63], 52.63, 39.47)[0], "bežná cena")
        self.assertEqual(fa.price_verdict([123.0], 100.0)[0], "DPH")              # stránka s DPH 23 %, feed bez
        st, note = fa.price_verdict([80.0], 100.0)
        self.assertEqual(st, "nesedí")
        self.assertIn("-20 %", note)
        self.assertIn("sale_price", note)                                          # stránka lacnejšia, zľava bez sale_price
        self.assertEqual(fa.price_verdict([], 100.0)[0], "nenájdená")


class FakeResponse:
    def __init__(self, status, text="", url="", headers=None):
        self.status_code, self.text, self.url, self.headers = status, text, url, headers or {}
        self.ok = status < 400


class FakeSession:
    """Robots.txt bez obmedzenia, stránky podľa slovníka url -> FakeResponse; zapisuje, čo sa volalo."""
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def get(self, url, **kw):
        self.calls.append(url)
        if url.endswith("/robots.txt"):
            return FakeResponse(200, "User-agent: *\nDisallow: /kosik\n", url)
        return self.pages[url]


class CheckPagesTest(unittest.TestCase):
    def sample(self, url, code="landing_page_error", price=10.0):
        return {"code": code, "offer": url[-2:], "url": url, "price": price, "sale_price": None,
                "currency": "EUR", "clicks": 1}

    def test_challenge_redirect_and_throttle(self):
        a, b, c, d = (f"https://shop.sk/p{i}" for i in range(1, 5))
        http = FakeSession({
            a: FakeResponse(403, "<title>Just a moment...</title>", a),
            b: FakeResponse(200, "<title>Kategória</title>", "https://shop.sk/kategoria"),
            c: FakeResponse(429, "Too Many Requests", c, {"retry-after": "60"}),
        })
        rows = fa.check_pages([self.sample(a), self.sample(b), self.sample(c), self.sample(d)], http=http, pause=0)
        self.assertIn("ochrana proti robotom", fa.page_problem(rows[0]))
        self.assertIn("presmeruje", fa.page_problem(rows[1]))
        self.assertTrue(rows[2]["throttled"] and rows[3]["skipped"])
        self.assertEqual(fa.page_problem(rows[2]), "")                 # 429 = nevyhodnotené, nie chyba produktu
        self.assertNotIn(d, http.calls)                                 # po 429 web ďalej nezaťažujeme

    def test_robots_block_and_price(self):
        u = "https://shop.sk/kosik/p9"
        http = FakeSession({u: FakeResponse(200, '<span itemprop="price" content="8.00"></span>', u)})
        row = fa.check_pages([self.sample(u, "price_mismatch", 10.0)], http=http, pause=0)[0]
        prob = fa.page_problem(row)
        self.assertIn("robots.txt zakazuje Googlebot", prob)
        self.assertIn("cena: stránka 8.00, feed 10.00", prob)


if __name__ == "__main__":
    unittest.main()

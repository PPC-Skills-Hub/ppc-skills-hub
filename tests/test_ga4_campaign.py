"""Kampaň pohľadom GA4 (ga4_campaign.py) a nulové kľúčové udalosti (ga4_events.py). Bez API."""
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import ga4_campaign as g  # noqa: E402
import ga4_events as z  # noqa: E402

DAY = date(2026, 12, 15)


def row(sessions, engaged=0, conv=0, **steps):
    r = g.blank()
    r.update(sessions=float(sessions), engaged=float(engaged), conv=float(conv))
    r["steps"].update(steps)
    return r


class Hodnotenie(unittest.TestCase):
    def test_miera_konverzie(self):
        rest = row(2759, 2000, 102)
        self.assertEqual(g.judge_conv(row(731, 570, 0), rest), "nižšia")
        self.assertEqual(g.judge_conv(row(731, 570, 27), rest), "v norme")
        self.assertEqual(g.judge_conv(row(731, 570, 60), rest), "vyššia")
        self.assertEqual(g.judge_conv(row(100, 70, 0), rest), "málo dát")          # čakajú sa necelé 4
        self.assertEqual(g.judge_conv(row(731, 570, 0), row(500, 300, 0)), "málo dát")

    def test_zapojenie_a_veta(self):
        rest = row(1000, 700, 0)
        self.assertEqual(g.judge_engaged(row(500, 250), rest), "nižšie")
        self.assertEqual(g.judge_engaged(row(50, 5), rest), "málo dát")
        self.assertEqual(g.verdict(row(500, 350), rest), "zapojenie v norme, konverzií málo")
        self.assertEqual(g.verdict(row(50, 5), rest), "málo dát")

    def test_dva_podiely(self):
        self.assertIsNone(g.two_shares_p(0, 0, 5, 10))
        self.assertIsNone(g.two_shares_p(0, 10, 0, 10))
        self.assertAlmostEqual(g.two_shares_p(50, 100, 50, 100), 1.0)


class Lievik(unittest.TestCase):
    def test_najslabsi_krok(self):
        mine = row(731, 570, 0, view_item=706, add_to_cart=6)
        rest = row(2759, 2000, 102, view_item=2428, add_to_cart=216, purchase=102)
        steps = g.funnel(mine, rest)
        self.assertEqual([s["to"] for s in steps], ["produkt", "košík", "nákup"])      # pokladňu web nemeria
        bad = g.worst_step(steps)
        self.assertEqual((bad["from"], bad["to"]), ("produkt", "košík"))
        self.assertAlmostEqual(bad["missing"], 706 * 216 / 2428 - 6, places=3)
        self.assertIsNone(steps[2]["p"])                                               # 6 košíkov na verdikt nestačí

    def test_krok_nad_sto_percent_sa_netestuje(self):
        s = g.funnel(row(500, 0, 0, add_to_cart=40, purchase=60), row(500, 0, 0, add_to_cart=50, purchase=20))
        self.assertIsNone(s[-1]["p"])
        self.assertIsNone(g.worst_step(s))


class Citanie(unittest.TestCase):
    """Fiktívny report GA4: 10 relácií, 8 s udalosťou A, 7 s B, s aspoň jednou z nich 9."""

    def report(self, dims, metrics, equals=None, any_of=None):
        self.calls.append((tuple(dims), tuple(metrics), any_of))
        if any_of:
            return [("c1", "9")]
        if "eventName" in dims:
            return [("c1", "A", "8"), ("c1", "B", "7"), ("c1", "view_item", "6")]
        return [("c1", "10", "5", "100")]

    def setUp(self):
        self.calls = []

    def test_prekryv_udalosti_nerobi_mieru_nad_100(self):
        r = g.load(self.report, ["sessionGoogleAdsCampaignId"], ["A", "B"])[("c1",)]
        self.assertEqual(r["conv"], 9.0)                                  # nie 8 + 7
        self.assertLessEqual(r["conv"], r["sessions"])
        self.assertEqual(r["steps"]["view_item"], 6.0)
        self.assertEqual(self.calls[-1][2], {"eventName": ["A", "B"]})

    def test_jedna_udalost_bez_dalsieho_dotazu(self):
        r = g.load(self.report, ["sessionGoogleAdsCampaignId"], ["A"])[("c1",)]
        self.assertEqual(r["conv"], 8.0)
        self.assertEqual(len(self.calls), 2)

    def test_referencia_rezu(self):
        by_key = {("c1", "mobile"): row(100, 50, 5), ("c2", "mobile"): row(200, 90, 4), ("(not set)", "mobile"): row(1000, 600, 30),
                  ("c2", "desktop"): row(50, 30, 2)}
        base = g.reference(by_key, lambda i: i in ["c2"])
        self.assertEqual((base[("mobile",)]["sessions"], base[("desktop",)]["conv"]), (200.0, 2.0))
        # bez porovnávacej kampane: zvyšok webu mimo kampaní Google Ads, nie prázdna referencia
        web = g.reference(by_key, lambda i: i not in {"c1", "c2"})
        self.assertEqual((web[("mobile",)]["sessions"], web[("mobile",)]["conv"]), (1000.0, 30.0))
        self.assertNotIn(("desktop",), web)


class Vyber(unittest.TestCase):
    NAMES = {"1": "shop_vrata", "2": "s_vrata", "3": "pmax_reflektory", "4": "vrata"}

    def test_kampan(self):
        self.assertEqual(g.pick(self.NAMES, "reflektory")[0], "3")
        self.assertEqual(g.pick(self.NAMES, "2")[0], "2")
        self.assertEqual(g.pick(self.NAMES, "vrata")[0], "4")                           # presný názov má prednosť
        self.assertEqual(len(g.pick(self.NAMES, "_vrata")[1]), 2)

    def test_konverzne_udalosti(self):
        events = {"contact_form_send": True, "button_click": True, "page_view": False, "purchase": True}
        self.assertEqual(g.conv_events(events, "value", []), ["purchase"])
        self.assertEqual(g.conv_events(events, "conv", []), ["contact_form_send"])
        self.assertEqual(g.conv_events(events, "conv", ["page_view"]), ["page_view"])


class NuloveUdalosti(unittest.TestCase):
    def series(self, per_day, zero_days=0):
        return {DAY - timedelta(days=i): 0.0 if i < zero_days else float(per_day) for i in range(60)}

    def test_vypadok_pri_beznej_navstevnosti(self):
        out = z.zero_events({"purchase": self.series(13, 1)}, self.series(500), DAY)
        self.assertEqual((out[0]["event"], out[0]["days"]), ("purchase", 1))
        self.assertIn("`purchase` 0 za posledný deň", z.text(out))

    def test_malo_udalosti_caka_na_dlhsie_okno(self):
        self.assertEqual(z.zero_events({"purchase": self.series(3, 1)}, self.series(500), DAY), [])
        self.assertEqual(z.zero_events({"purchase": self.series(3, 3)}, self.series(500), DAY)[0]["days"], 3)
        self.assertEqual(z.zero_events({"purchase": self.series(0.5, 7)}, self.series(500), DAY), [])

    def test_pokles_navstevnosti_a_bezny_den_nie_su_nalez(self):
        low = self.series(500)
        low[DAY] = 100.0
        self.assertEqual(z.zero_events({"purchase": self.series(13, 1)}, low, DAY), [])
        self.assertEqual(z.zero_events({"purchase": self.series(13)}, self.series(500), DAY), [])

    def test_predchadzajuci_vypadok_neurci_zaklad(self):
        s = self.series(13, 1)
        s[DAY - timedelta(days=7)] = 0.0
        self.assertEqual([f["days"] for f in z.zero_events({"purchase": s}, self.series(500), DAY)], [])


if __name__ == "__main__":
    unittest.main()

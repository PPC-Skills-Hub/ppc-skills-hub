"""Regresné testy k režimu --clicks v scripts/performance_drivers.py (rozklad zmeny klikov, 2. 12. 2026).
Bez API a bez zápisov."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import performance_drivers as pdr  # noqa: E402


def w(clicks, impr, share=None, lost_budget=0.0, lost_rank=0.0):
    return {"clicks": clicks, "impr": impr, "share": share, "lost_budget": lost_budget, "lost_rank": lost_rank}


class ClickParts(unittest.TestCase):
    def assert_sums(self, b, a):
        parts = pdr.click_parts(b, a)
        self.assertAlmostEqual(sum(parts.values()), a["clicks"] - b["clicks"], places=6)
        return parts

    def test_budget_exhausted(self):
        # Rovnaký dopyt (20 000 aukcií) aj CTR, strata na rozpočte 10 → 40 %: celý pokles patrí rozpočtu.
        p = self.assert_sums(w(500, 10000, 0.5, 0.10, 0.40), w(200, 4000, 0.2, 0.40, 0.40))
        self.assertAlmostEqual(p["demand"], 0.0, places=6)
        self.assertAlmostEqual(p["ctr"], 0.0, places=6)
        self.assertAlmostEqual(p["rank"], 0.0, places=6)
        self.assertAlmostEqual(p["budget"], -300.0, places=6)

    def test_market_drop(self):
        # Podiel zobrazení aj CTR rovnaké, aukcií o štvrtinu menej: pokles je dopyt, nie účet.
        p = self.assert_sums(w(400, 8000, 0.8, 0.05, 0.15), w(300, 6000, 0.8, 0.05, 0.15))
        self.assertAlmostEqual(p["demand"], -100.0, places=6)
        self.assertAlmostEqual(p["budget"], 0.0, places=6)
        self.assertAlmostEqual(p["rank"], 0.0, places=6)

    def test_rank_and_budget_split_by_points(self):
        # Podiel 60 → 40 %: rozpočet −5 bodov, hodnotenie −15 bodov → štvrtina a tri štvrtiny účinku podielu.
        p = self.assert_sums(w(600, 6000, 0.6, 0.10, 0.30), w(400, 4000, 0.4, 0.15, 0.45))
        self.assertAlmostEqual(p["budget"] / (p["budget"] + p["rank"]), 0.25, places=6)
        self.assertLess(p["rank"], p["budget"])

    def test_offsetting_losses_with_flat_share(self):
        # Rozpočet uvoľnený o 10 bodov, hodnotenie o 10 bodov horšie: podiel sa nepohol, zložky sa rušia.
        p = self.assert_sums(w(500, 5000, 0.5, 0.20, 0.30), w(500, 5000, 0.5, 0.10, 0.40))
        self.assertAlmostEqual(p["budget"], 100.0, places=6)
        self.assertAlmostEqual(p["rank"], -100.0, places=6)

    def test_ctr_only(self):
        p = self.assert_sums(w(300, 10000, 0.5, 0.1, 0.4), w(200, 10000, 0.5, 0.1, 0.4))
        self.assertAlmostEqual(p["ctr"], -100.0, places=6)

    def test_campaign_without_share(self):
        # PMax, Demand Gen alebo podiel pod 10 %: len zobrazenia a CTR.
        p = self.assert_sums(w(100, 20000), w(180, 30000))
        self.assertEqual(set(p), {"ctr", "impr_other"})
        self.assertGreater(p["impr_other"], 0)

    def test_share_in_one_window_only_falls_back(self):
        p = self.assert_sums(w(100, 2000, 0.5, 0.1, 0.4), w(80, 1500))
        self.assertIn("impr_other", p)

    def test_started_or_stopped(self):
        self.assertEqual(pdr.click_parts(w(0, 0), w(120, 3000, 0.4, 0.2, 0.4)), {"onoff": 120})
        self.assertEqual(pdr.click_parts(w(90, 2500, 0.4, 0.2, 0.4), w(0, 0)), {"onoff": -90})

    def test_impressions_without_clicks_is_not_stopped(self):
        # Kontrola 2. 12. 2026: 1 000 zobrazení a nula klikov nie je zastavená kampaň.
        self.assertEqual(pdr.click_parts(w(12, 900), w(0, 1000)), {"zero": -12})
        self.assertEqual(pdr.click_parts(w(0, 500), w(4, 600)), {"zero": 4})


class Shares(unittest.TestCase):
    def test_usable_share(self):
        self.assertIsNone(pdr.usable_share(0.0999))      # „< 10 %“
        self.assertIsNone(pdr.usable_share(0.0))
        self.assertEqual(pdr.usable_share(0.35), 0.35)

    def test_totals_weighted_by_auctions(self):
        # 1 000 zobrazení pri 50 % (2 000 aukcií) a 1 000 pri 25 % (4 000 aukcií): účet 2 000 / 6 000.
        rows = [w(50, 1000, 0.5, 0.3, 0.2), w(20, 1000, 0.25, 0.0, 0.75), w(10, 500)]
        t = pdr.share_totals(rows)
        self.assertAlmostEqual(t["eligible"], 6000.0)
        self.assertAlmostEqual(t["share"], 1 / 3)
        self.assertAlmostEqual(t["lost_budget"], 0.1)
        self.assertAlmostEqual(t["lost_rank"], (2000 * 0.2 + 4000 * 0.75) / 6000)
        self.assertEqual(t["clicks"], 70)
        self.assertIsNone(pdr.share_totals([w(10, 500)]))

    def test_top_share_only_from_campaigns_that_have_it(self):
        rows = [{"impr": 1000, "top": 0.8}, {"impr": 3000, "top": 0.4}, {"impr": 9000, "top": 0.0}]
        self.assertAlmostEqual(pdr.top_share(rows, "top"), 0.5)


class CtrFocus(unittest.TestCase):
    """Kontext ku CTR sa viaže na kanál, ktorý zložku tvorí (kontrola 2. 12. 2026)."""

    def test_demand_gen_drives_ctr(self):
        # Svetloshop SK: Demand Gen −556 z −561 klikov pripísaných CTR; pozícia v Searchi to nevysvetľuje.
        parts = {"dg": {"ctr": -556.0, "impr_other": 300.0}, "s1": {"ctr": -20.0, "demand": 5.0},
                 "shop": {"ctr": 15.0}, "new": {"onoff": 40.0}}
        channels = {"dg": "Demand Gen", "s1": "Search", "shop": "Shopping", "new": "Search"}
        channel, value, total = pdr.ctr_focus(parts, channels)
        self.assertEqual(channel, "Demand Gen")
        self.assertAlmostEqual(value, -556.0)
        self.assertAlmostEqual(total, -561.0)
        self.assertIn("Demand Gen", pdr.CTR_NEXT)

    def test_spread_across_channels_has_no_focus(self):
        parts = {"a": {"ctr": -40.0}, "b": {"ctr": -35.0}, "c": {"ctr": -30.0}}
        channel, _, total = pdr.ctr_focus(parts, {"a": "Search", "b": "Shopping", "c": "PMax"})
        self.assertIsNone(channel)
        self.assertAlmostEqual(total, -105.0)

    def test_opposing_channel_is_not_focus(self):
        # Search +300 a Shopping −400: zložka je −100, tvorí ju Shopping, nie najväčšie kladné číslo.
        channel, value, _ = pdr.ctr_focus({"a": {"ctr": 300.0}, "b": {"ctr": -400.0}}, {"a": "Search", "b": "Shopping"})
        self.assertEqual((channel, value), ("Shopping", -400.0))


class ShareChannels(unittest.TestCase):
    def test_pmax_is_not_split_into_demand_and_share(self):
        # Podiel zobrazení PMax je len zo Searchu a Shoppingu, zobrazenia kampane zo všetkých kanálov.
        self.assertNotIn("PERFORMANCE_MAX", pdr.SHARE_CHANNELS)
        self.assertEqual(pdr.SHARE_CHANNELS, {"SEARCH", "SHOPPING", "DISPLAY"})


class Conclusion(unittest.TestCase):
    def test_main_and_opposing(self):
        text, main = pdr.clicks_conclusion({"demand": -300.0, "budget": -40.0, "ctr": 60.0, "rank": 0.2}, 1000, 720)
        self.assertEqual(main, "demand")
        self.assertIn("Hlavná zložka: dopyt", text)
        self.assertIn("Proti nej pôsobí CTR", text)
        self.assertNotIn("hodnotenie", text)              # zložka pod pol kliku sa nevypisuje

    def test_main_goes_with_direction_of_change(self):
        # Novostav 11/2026: kliky +13 %, najväčšie číslo v mínuse nesmie byť „hlavná zložka“ rastu. Rozpočet
        # a hodnotenie sa prelievajú, rátajú sa spolu (+422) a hlavná je tá, ktorá ide smerom podielu.
        text, main = pdr.clicks_conclusion({"demand": 203.0, "budget": -705.0, "rank": 1127.0, "ctr": -486.0},
                                           1057, 1197)
        self.assertEqual(main, "rank")
        self.assertIn("podiel zobrazení spolu +422", text)
        self.assertIn("Proti nej pôsobí CTR", text)
        self.assertIn("idú proti sebe", text)

    def test_drop_explained_by_drop(self):
        # Kliky klesli: CTR +200 je najväčšie číslo, ale pokles vysvetľuje rozpočet.
        text, main = pdr.clicks_conclusion({"ctr": 200.0, "budget": -180.0, "demand": -120.0}, 1000, 900)
        self.assertEqual(main, "budget")

    def test_campaign_row_uses_same_rule(self):
        # OSVETA HU 11/2026: kliky 1 158 → 790; rozpočet +727 je najväčšie číslo, pokles však robí dopyt a hodnotenie.
        top, main, _, _ = pdr.main_part({"demand": -363.0, "budget": 727.0, "rank": -492.0, "ctr": -240.0}, -368)
        self.assertEqual((top, main), ("demand", "demand"))

    def test_no_change(self):
        text, main = pdr.clicks_conclusion({"ctr": 0.1}, 500, 500)
        self.assertIsNone(main)


if __name__ == "__main__":
    unittest.main()

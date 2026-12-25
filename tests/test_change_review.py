"""Termín kontroly po nahratí zmeny a strom produktov pred zapnutím. Bez API a bez zápisu do repozitára."""
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import pending_changes as pc  # noqa: E402
import product_tree as pt  # noqa: E402
import terminy as t  # noqa: E402

TODAY = date(2026, 12, 16)                      # streda
ACCOUNT = {"customer_id": "1", "login_customer_id": "9"}
CAMP = {"id": "2", "name": "s_conv_sk_x", "conv": 40}


def z(kind, resource_name, fields, text="Rozpočet s_conv_sk_x: 10 → 12"):
    return {"id": "a", "druh": kind, "popis": text, "operacia": {"resource_name": resource_name, "fields": fields}}


BUDGET = z("rozpocet", "customers/1/campaignBudgets/7", {"amount_micros": 12})
TARGET = z("ciel", "customers/1/campaigns/2", {"target_roas.target_roas": 4.5}, "Cieľ s_conv_sk_x: 400 → 450 %")


class Lehoty(unittest.TestCase):
    def test_podla_playbookov(self):
        self.assertEqual(pc.review_days("rozpocet", {}, "", 40), 14)
        self.assertEqual(pc.review_days("rozpocet", {}, "", 100), 7)
        self.assertEqual(pc.review_days("ciel", {}, "campaign", 50), 30)
        self.assertEqual(pc.review_days("ciel", {}, "campaign", 100), 15)
        self.assertEqual(pc.review_days("ciel", {}, "campaign", 200), 8)
        self.assertEqual(pc.review_days("ciel", {}, "campaign", 5000), 7)
        self.assertEqual(pc.review_days("ciel", {}, "campaign", None), 30)
        self.assertEqual(pc.review_days("stav", {"status": "ENABLED"}, "campaign", 10), 2)
        self.assertEqual(pc.review_days("stav", {"status": "PAUSED"}, "campaign", 10), 14)

    def test_vikend_na_pondelok(self):
        self.assertEqual(pc.working_day(date(2026, 12, 19)), date(2026, 12, 21))
        self.assertEqual(pc.working_day(date(2026, 12, 20)), date(2026, 12, 21))
        self.assertEqual(pc.working_day(date(2026, 12, 18)), date(2026, 12, 18))


class Plan(unittest.TestCase):
    def plan(self, items, camps):
        return pc.review_plan("k", ACCOUNT, items, camps, TODAY)

    def test_dve_zmeny_kampane_jeden_termin_s_neskorsim_datumom(self):
        out = self.plan([BUDGET, TARGET], [CAMP, CAMP])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["day"], date(2027, 1, 15))          # cieľ pri 40 konverziách: strop 30 dní
        self.assertIn("change_impact.py --client k --since 2026-12-16", out[0]["how"])

    def test_vylucujuce_slova_su_jeden_riadok(self):
        words = [z("negativum", "", {"shared_set": "customers/1/sharedSets/5", "keyword.text": w},
                   f"Vylučujúce slovo „{w}“ (frázová zhoda): zoznam X") for w in ("a", "b", "c")]
        out = self.plan(words, [None] * 3)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["what"], "vylučujúce slová (3), zoznam X; verdikt zapíš: pending_changes.py verdict "
                                         "--client k --id a")
        self.assertIn("--customer-id 1 --login-customer-id 9 --leaks", out[0]["how"])

    def test_prikaz_podla_druhu(self):
        kw = z("stav", "customers/1/adGroupCriteria/3~4", {"status": "PAUSED"}, "Pozastaviť: slovo")
        self.assertIn('--change "2026-12-16:s_conv_sk_x:', self.plan([kw], [CAMP])[0]["how"])
        off = z("stav", "customers/1/campaigns/2", {"status": "PAUSED"}, "Pozastaviť: kampaň")
        self.assertIn("weekly_compare.py", self.plan([off], [CAMP])[0]["how"])
        on = z("stav", "customers/1/campaigns/2", {"status": "ENABLED"}, "Zapnúť: kampaň")
        self.assertEqual(self.plan([on], [CAMP])[0]["day"], date(2026, 12, 18))


class ZapisTerminu(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "terminy.csv"

    def put(self, what, day, today):
        return t.upsert_review("k", "2", day, what, "príkaz", "zdroj", today, self.path)

    def test_dalsia_zmena_posunie_ten_isty_termin(self):
        self.assertTrue(self.put("rozpočet 10 → 12", date(2026, 12, 30), TODAY)["novy"])
        out = self.put("rozpočet 12 → 14", date(2027, 1, 4), date(2026, 12, 20))
        self.assertFalse(out["novy"])
        rows = t.read_terms(self.path)
        self.assertEqual([r["datum"] for r in rows], ["2027-01-04"])
        self.assertIn("10 → 12", rows[0]["co"])
        self.assertIn("potom 20. 12. rozpočet 12 → 14", rows[0]["co"])

    def test_termin_po_termine_sa_neodklada(self):
        self.put("a", date(2026, 12, 18), TODAY)
        self.assertTrue(self.put("b", date(2027, 1, 8), date(2026, 12, 22))["novy"])
        self.assertEqual(len(t.read_terms(self.path)), 2)

    def test_vypadok_citania_uctu_termin_zapise(self):
        with mock.patch.object(t, "TERMS_PATH", self.path), mock.patch.object(pc, "_ga", side_effect=RuntimeError):
            out = pc.schedule_reviews("k", ACCOUNT, [TARGET], TODAY)
        self.assertEqual(out[0]["datum"], "2027-01-15")


class Strom(unittest.TestCase):
    CAMPS = {"1": {"name": "pmax_x", "kind": "PMAX"}}

    def group(self, *nodes):
        return {"campaign": "1", "name": "Skupina", "nodes": list(nodes)}

    def test_v_poriadku(self):
        self.assertEqual(pt.warnings([self.group("split", "in", "out")], self.CAMPS), [])
        self.assertEqual(pt.warnings([], {}), [])                    # Search, PMax bez feedu

    def test_vsetko_vylucene_a_bez_stromu(self):
        out = pt.warnings([self.group("split", "out")], self.CAMPS)
        self.assertIn("všetko vylučuje", out[0])
        self.assertIn("nezobrazí žiadny produkt: nemá skupinu", out[1])
        out = pt.warnings([self.group("split", "out"), self.group("in")], self.CAMPS)
        self.assertEqual(len(out), 1)                                 # druhá skupina produkty má
        self.assertIn("nemá strom", pt.warnings([self.group()], self.CAMPS)[0])

    def test_kampan_bez_zapnutej_skupiny(self):
        self.assertIn("nemá zapnutú skupinu podkladov", pt.warnings([], self.CAMPS)[0])

    def test_zlyhanie_stromu_nezhodi_kontrolu(self):
        with mock.patch.object(pt, "fetch", side_effect=RuntimeError):
            self.assertIn("nepodarilo overiť", pc.tree_check(None, "1", "campaign", "2")[0])


if __name__ == "__main__":
    unittest.main()

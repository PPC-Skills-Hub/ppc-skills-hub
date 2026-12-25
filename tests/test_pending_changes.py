"""Fronta čakajúcich zmien (scripts/pending_changes.py): čo sa smie nahrať, kľúč náhľadu, súbor fronty. Bez API."""
import json
import shutil
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import pending_changes as pc  # noqa: E402

NOW = datetime(2026, 12, 11, 9, 0)
BUDGET = {"kind": "update", "resource": "campaign_budget", "resource_name": "customers/1/campaignBudgets/7", "fields": {"amount_micros": 2640000}}


def item(op, kind="rozpocet"):
    op = json.loads(json.dumps(op))                 # vlastná kópia: test smie zmenu upraviť bez vplyvu na ostatné
    return pc.new_item(kind, "popis zmeny", "dôvod s číslom 20 % strát", "report", "claude-code", op, {}, now=NOW)


class CoSaSmieNahrat(unittest.TestCase):
    def test_povolene_druhy(self):
        item(BUDGET)
        item({"kind": "update", "resource": "campaign", "resource_name": "customers/1/campaigns/2",
              "fields": {"maximize_conversion_value.target_roas": 4.8, "name": "shop_conv_troas480_sk_x"}}, "ciel")
        item({"kind": "update", "resource": "ad_group_criterion", "resource_name": "customers/1/adGroupCriteria/3~4",
              "fields": {"status": "PAUSED"}}, "stav")
        item({"kind": "create", "resource": "campaign_criterion", "resource_name": "",
              "fields": {"campaign": "customers/1/campaigns/2", "negative": True, "keyword.text": "zadarmo", "keyword.match_type": "PHRASE"}}, "negativum")
        item({"kind": "create", "resource": "shared_criterion", "resource_name": "",
              "fields": {"shared_set": "customers/1/sharedSets/5", "keyword.text": "bazár", "keyword.match_type": "EXACT"}}, "negativum")

    def test_vsetko_ostatne_sa_odmietne(self):
        bad = [
            {"kind": "remove", "resource": "campaign", "resource_name": "customers/1/campaigns/2", "fields": {"status": "REMOVED"}},
            {"kind": "update", "resource": "campaign", "resource_name": "customers/1/campaigns/2", "fields": {"status": "REMOVED"}},
            {"kind": "update", "resource": "campaign", "resource_name": "customers/1/campaigns/2", "fields": {"bidding_strategy": "customers/1/biddingStrategies/9"}},
            {"kind": "update", "resource": "campaign", "resource_name": "customers/1/campaigns/2", "fields": {"network_settings.target_content_network": True}},
            {"kind": "update", "resource": "conversion_action", "resource_name": "customers/1/conversionActions/3", "fields": {"primary_for_goal": False}},
            {"kind": "update", "resource": "campaign_budget", "resource_name": "", "fields": {"amount_micros": 1}},
            {"kind": "update", "resource": "campaign_budget", "resource_name": "customers/1/campaignBudgets/7", "fields": {}},
            {"kind": "create", "resource": "campaign", "resource_name": "", "fields": {"name": "nová", "status": "PAUSED"}},
            {"kind": "create", "resource": "ad_group_criterion", "resource_name": "", "fields": {"ad_group": "x", "keyword.text": "nové slovo"}},
            {"kind": "create", "resource": "ad_group_criterion", "resource_name": "", "fields": {"ad_group": "x", "negative": False, "keyword.text": "slovo"}},
        ]
        for op in bad:
            with self.assertRaises(pc.Invalid, msg=str(op)[:80]):
                item(op)

    def test_dovod_je_povinny(self):
        with self.assertRaises(pc.Invalid):
            pc.new_item("rozpocet", "popis", "krátky", "", "x", BUDGET, {})


class Texty(unittest.TestCase):
    def test_percenta(self):
        self.assertEqual(pc.pct_text(2.64, 2.63), "+0,4 %")
        self.assertEqual(pc.pct_text(12, 10), "+20 %")
        self.assertEqual(pc.pct_text(4.0, 4.5), "−11 %")

    def test_krok_nad_poistku(self):
        self.assertEqual(pc.step_problem(12, 10, 20, "Rozpočet"), "")              # presne 20 % prejde
        self.assertIn("najviac 20 %", pc.step_problem(12.1, 10, 20, "Rozpočet"))
        self.assertIn("90 %", pc.step_problem(5, 2.63, 20, "Rozpočet"))
        self.assertTrue(pc.step_problem(7, 10, 20, "Cieľ"))

    def test_premenovanie_pri_zmene_ciela(self):
        self.assertEqual(pc.renamed_for_target("shop_conv_troas450_sk_ziarovky", "roas", 4.8), "shop_conv_troas480_sk_ziarovky")
        self.assertEqual(pc.renamed_for_target("s_lead_tcpa25_sk_brany", "cpa", 30), "s_lead_tcpa30_sk_brany")
        self.assertIsNone(pc.renamed_for_target("shop_conv_troas450_sk_ziarovky", "roas", 4.5))      # názov už sedí
        self.assertIsNone(pc.renamed_for_target("SK | SEA | tROAS 360% | Reflektory", "roas", 4.0))   # starý tvar názvu
        self.assertIsNone(pc.renamed_for_target("s_conv_maxconv_sk_brany", "cpa", 30))

    def test_dve_zmeny_toho_isteho_pola(self):
        other = {**BUDGET, "fields": {"amount_micros": 2700000}}
        self.assertTrue(pc.same_target(BUDGET, other))
        self.assertFalse(pc.same_target(BUDGET, {**BUDGET, "resource_name": "customers/1/campaignBudgets/8"}))
        self.assertFalse(pc.same_target(BUDGET, {"kind": "create", "resource": "campaign_criterion", "resource_name": "", "fields": {"amount_micros": 1}}))


class KlucNahladu(unittest.TestCase):
    BEFORE = {"customers/1/campaignBudgets/7": {"amount_micros": 2630000}}

    def stored(self, ids=("a", "b"), when=NOW):
        return {"token": pc.preview_token(list(ids), self.BEFORE, when), "ids": list(ids), "pred": self.BEFORE,
                "cas": when.isoformat(timespec="seconds")}

    def test_plati_pre_ten_isty_vyber(self):
        s = self.stored()
        self.assertEqual(pc.token_problem(s, ["b", "a"], s["token"], NOW + timedelta(minutes=5)), "")

    def test_iny_vyber_stary_alebo_cudzi_kluc(self):
        s = self.stored()
        self.assertTrue(pc.token_problem(s, ["a"], s["token"], NOW))
        self.assertTrue(pc.token_problem(s, ["a", "b", "c"], s["token"], NOW))
        self.assertTrue(pc.token_problem(s, ["a", "b"], "0" * 32, NOW))
        self.assertTrue(pc.token_problem(s, ["a", "b"], "", NOW))
        self.assertTrue(pc.token_problem(None, ["a", "b"], s["token"], NOW))
        self.assertIn("starší", pc.token_problem(s, ["a", "b"], s["token"], NOW + timedelta(minutes=pc.PREVIEW_MINUTES + 1)))

    def test_ucet_sa_od_nahladu_zmenil(self):
        self.assertEqual(pc.changed_since(self.BEFORE, {"customers/1/campaignBudgets/7": {"amount_micros": 2630000}}), [])
        moved = pc.changed_since(self.BEFORE, {"customers/1/campaignBudgets/7": {"amount_micros": 3000000}})
        self.assertEqual(len(moved), 1)
        self.assertIn("3000000", moved[0])
        self.assertTrue(pc.changed_since({"x": {"status": "ENABLED"}}, {"x": {"status": "PAUSED"}}))
        self.assertTrue(pc.changed_since(self.BEFORE, {}))                          # položka z účtu zmizla


class DveZmenyKampane(unittest.TestCase):
    def test_nahlad_drzi_povodne_hodnoty_oboch_zmien(self):
        # Cieľ aj stav tej istej kampane: druhá zmena nesmie zakryť pôvodný cieľ z prvej.
        rn, troas = "customers/1/campaigns/2", "maximize_conversion_value.target_roas"
        infos = [{"kind": "update", "resource_name": rn, "fields": {troas: 4.8}},
                 {"kind": "update", "resource_name": rn, "fields": {"status": "PAUSED"}},
                 {"kind": "create", "resource_name": "", "fields": {"negative": True}}]
        before = pc.values_before(infos, {rn: {troas: 4.4, "status": "ENABLED", "name": "x"}})
        self.assertEqual(before, {rn: {troas: 4.4, "status": "ENABLED"}})
        self.assertEqual(len(pc.changed_since(before, {rn: {troas: 4.7, "status": "ENABLED"}})), 1)
        self.assertEqual(pc.changed_since(before, {rn: {troas: 4.4, "status": "ENABLED"}}), [])


class SubeznaPraca(unittest.TestCase):
    """Náhľad a nahratie čakajú na API; čo sa vo fronte zmení medzitým, nesmie zmiznúť ani ožiť."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.a, self.b = item(BUDGET), item({**BUDGET, "resource_name": "customers/1/campaignBudgets/8"})
        for p in (mock.patch.object(pc, "QUEUE_DIR", self.tmp),
                  mock.patch.object(pc, "DECISIONS_DIR", self.tmp / "rozhodnutia"),
                  mock.patch.object(pc, "account_of", lambda client: {"customer_id": "1"}),
                  mock.patch.object(pc, "schedule_reviews", lambda *a: [{"datum": "2026-12-28", "co": "x", "novy": True}]),
                  mock.patch.object(pc, "_execute", lambda run, ops: (["rn"] if run == "apply" else [], "Mutate prijatý" if run == "apply" else "", ""))):
            p.start()
            self.addCleanup(p.stop)
        pc.save("obchod", {"zmeny": [self.a], "nahlad": None})

    def run_with(self, during):
        def fake(client, account, items, apply):
            during()
            infos = [pc_info(z) for z in items]
            return "apply" if apply else "preview", [], infos, {i["resource_name"]: {"amount_micros": 2200000} for i in infos}
        return mock.patch.object(pc, "_run", fake)

    def propose_b(self):
        with mock.patch.object(pc, "_ga", lambda account: None), \
             mock.patch.object(pc, "build_budget", lambda *a: ("popis", self.b["operacia"], {}, "")):
            pc.add("obchod", "rozpocet", {"campaign_id": "1", "amount": 2, "why": "dôvod s číslom 20 % strát",
                                      "expect": "náklady +10 %, ROAS nad 400 %"})

    def test_navrh_pocas_nahladu_ostane(self):
        with self.run_with(self.propose_b):
            out = pc.preview("obchod", [self.a["id"]], now=NOW)
        data = pc.load("obchod")
        self.assertEqual(len(data["zmeny"]), 2)
        self.assertEqual(data["nahlad"]["token"], out["token"])

    def test_zamietnutie_pocas_nahladu_plati(self):
        with self.run_with(lambda: pc.reject("obchod", self.a["id"], "klient nechce", now=NOW)):
            with self.assertRaises(pc.Invalid):
                pc.preview("obchod", [self.a["id"]], now=NOW)
        data = pc.load("obchod")
        self.assertEqual((data["zmeny"][0]["stav"], data["nahlad"]), (pc.REJECTED, None))

    def test_nahratie_drzi_frontu_a_druhe_neprejde(self):
        with self.run_with(lambda: None):
            token = pc.preview("obchod", [self.a["id"]], now=NOW)["token"]
        errors = []

        def other():
            with mock.patch.object(pc, "LOCK_WAIT_S", 0):
                try:
                    pc.reject("obchod", self.a["id"], "klient nechce")
                except pc.Invalid as exc:
                    errors.append(str(exc))

        def during():
            t = threading.Thread(target=other)
            t.start()
            t.join()
        with self.run_with(during):
            self.assertTrue(pc.upload("obchod", [self.a["id"]], token, now=NOW)["ok"])
            self.assertIn("iný beh", errors[0])
            with self.assertRaises(pc.Invalid):                       # tá istá zmena sa druhýkrát nenahrá
                pc.upload("obchod", [self.a["id"]], token, now=NOW)
        self.assertEqual(pc.load("obchod")["zmeny"][0]["stav"], pc.UPLOADED)


def pc_info(z):
    op = z["operacia"]
    return {"kind": op["kind"], "resource": op["resource"], "resource_name": op["resource_name"], "fields": op["fields"]}


class SuborFronty(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.old = pc.QUEUE_DIR
        pc.QUEUE_DIR = self.tmp

    def tearDown(self):
        pc.QUEUE_DIR = self.old
        shutil.rmtree(self.tmp)

    def test_zamietnutie_ostava_ako_zaznam_a_rusi_nahlad(self):
        z = item(BUDGET)
        pc.save("obchod", {"zmeny": [z], "nahlad": {"token": "x", "ids": [z["id"]], "pred": {}, "cas": NOW.isoformat()}})
        pc.reject("obchod", z["id"], "klient rozpočet nechce zvyšovať", now=NOW)
        data = pc.load("obchod")
        self.assertEqual((data["zmeny"][0]["stav"], data["zmeny"][0]["dovod_zamietnutia"]), (pc.REJECTED, "klient rozpočet nechce zvyšovať"))
        self.assertIsNone(data["nahlad"])
        for item_id, reason in ((z["id"], "už zamietnutá, druhý pokus"), ("neexistuje", "dôvod zamietnutia"), (z["id"], "x")):
            with self.assertRaises(pc.Invalid):
                pc.reject("obchod", item_id, reason)

    def test_vyber_len_z_cakajucich_a_len_povolenych(self):
        a, b = item(BUDGET), item({**BUDGET, "resource_name": "customers/1/campaignBudgets/8"})
        b["stav"] = pc.UPLOADED
        data = {"zmeny": [a, b], "nahlad": None}
        self.assertEqual([z["id"] for z in pc._selected(data, None)], [a["id"]])
        with self.assertRaises(pc.Invalid):
            pc._selected(data, [b["id"]])                                            # už nahratá sa nenahrá znova
        a["operacia"]["fields"] = {"status": "REMOVED"}                              # súbor upravený ručne
        with self.assertRaises(pc.Invalid):
            pc._selected(data, [a["id"]])
        with self.assertRaises(pc.Invalid):
            pc._selected({"zmeny": [], "nahlad": None}, None)

    def test_historia_sa_orezava_cakajuce_ostavaju(self):
        waiting = item(BUDGET)
        done = []
        for i in range(pc.KEEP_DONE + 25):
            z = item({**BUDGET, "resource_name": f"customers/1/campaignBudgets/{i + 100}"})
            z["stav"] = pc.UPLOADED
            done.append(z)
        pc.save("obchod", {"zmeny": [waiting] + done, "nahlad": None})
        data = pc.load("obchod")
        self.assertEqual(len(data["zmeny"]), pc.KEEP_DONE + 1)
        self.assertEqual(data["zmeny"][0]["id"], waiting["id"])
        self.assertEqual(data["zmeny"][-1]["id"], done[-1]["id"])                    # ostávajú najnovšie

    def test_kluc_klienta(self):
        for bad in ("../x", "Obchod", "", "a/b"):
            with self.assertRaises(pc.Invalid):
                pc.queue_path(bad)


class OcakavanieAVerdikt(unittest.TestCase):
    """Čo sme čakali a ako to dopadlo: očakávanie pri návrhu, záznam po nahratí, verdikt k tej istej zmene."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        for p in (mock.patch.object(pc, "QUEUE_DIR", self.tmp), mock.patch.object(pc, "DECISIONS_DIR", self.tmp / "r")):
            p.start()
            self.addCleanup(p.stop)

    def uploaded(self, op=BUDGET, kind="rozpocet", expect="náklady +10 %, ROAS nad 400 %", batch=""):
        z = pc.new_item(kind, f"popis {op['resource_name'] or op['fields'].get('keyword.text')}", "dôvod s číslom 20 % strát",
                        "report", "claude-code", json.loads(json.dumps(op)), {}, batch=batch, now=NOW, expect=expect)
        z["stav"] = pc.UPLOADED
        return z

    def test_ocakavanie_je_pri_rozpocte_a_cieli_povinne_a_meratelne(self):
        for kind in ("rozpocet", "ciel"):
            for bad in ("", None, "bude lepšie", "viac predajov a nižšia cena"):
                with self.assertRaisesRegex(pc.Invalid, "--expect"):
                    pc.check_expect(kind, bad)
            self.assertEqual(pc.check_expect(kind, "  náklady  +15 %,  ROAS nad 400 % "), "náklady +15 %, ROAS nad 400 %")
        self.assertEqual(pc.check_expect("stav", ""), "")
        self.assertEqual(pc.check_expect("negativum", None), "")

    def test_termin_kontroly_opakuje_ocakavanie_a_hovori_kam_verdikt(self):
        z = self.uploaded()
        plan = pc.review_plan("obchod", {"customer_id": "1"}, [z], [{"id": "9", "name": "kampan", "conv": 10}], NOW.date())
        self.assertIn("očakávanie: náklady +10 %, ROAS nad 400 %", plan[0]["what"])
        self.assertIn(f"verdict --client obchod --id {z['id']}", plan[0]["what"])
        self.assertEqual(plan[0]["ids"], [z["id"]])

    def test_nahrata_zmena_sa_zapise_raz_a_davka_slov_ako_jedno_rozhodnutie(self):
        neg = {"kind": "create", "resource": "campaign_criterion", "resource_name": "",
               "fields": {"campaign": "customers/1/campaigns/2", "negative": True, "keyword.match_type": "PHRASE"}}
        words = []
        for text in ("zadarmo", "bazár", "návod"):
            op = json.loads(json.dumps(neg))
            op["fields"]["keyword.text"] = text
            z = self.uploaded(op, "negativum", "", batch="d1")
            z["popis"] = f"Vylučujúce slovo „{text}“ (frázová zhoda): kampaň X"
            words.append(z)
        budget = self.uploaded()
        terms = [{"datum": "2026-12-28", "co": "x", "ids": [budget["id"]]}, {"datum": "2026-12-25", "co": "y", "ids": [w["id"] for w in words]}]
        self.assertEqual(pc.record_decisions("obchod", [budget] + words, terms, NOW.date()), [budget["id"], words[0]["id"]])
        self.assertEqual(pc.record_decisions("obchod", [budget] + words, terms, NOW.date()), [])       # druhý raz nič
        rows = pc.read_decisions("obchod")
        self.assertEqual([(r["druh"], r["kontrola"], r["ocakavanie"]) for r in rows],
                         [("rozpocet", "2026-12-28", "náklady +10 %, ROAS nad 400 %"), ("negativum", "2026-12-25", "")])
        self.assertEqual(rows[1]["zmena"], "vylučujúce slová (3), kampaň X")

    def test_verdikt_k_tej_istej_zmene(self):
        z = self.uploaded()
        pc.save("obchod", {"zmeny": [z], "nahlad": None})
        pc.record_decisions("obchod", [z], [{"datum": "2026-12-28", "co": "x", "ids": [z["id"]]}], NOW.date())
        for bad in ({"result": "super", "note": "náklady +12 %"}, {"result": "potvrdene", "note": "krátke"},
                    {"result": "potvrdene", "note": "vyzerá to dobre, bez čísla"},
                    {"result": "potvrdene", "note": "náklady +12 %", "next_step": "zrusit"}):
            with self.assertRaises(pc.Invalid):
                pc.verdict("obchod", z["id"], **bad)
        with self.assertRaisesRegex(pc.Invalid, "nie je"):
            pc.verdict("obchod", "neznama", "potvrdene", "náklady +12 %, ROAS 410 %")
        out = pc.verdict("obchod", z["id"], "pasmo", "náklady +12 %, ROAS 410 → 405 %", "ponechat", today=NOW.date())
        self.assertEqual((out["rozhodnutie"]["verdikt"], out["rozhodnutie"]["dalej"], out["rozhodnutie"]["vyhodnotene"]),
                         ("v pásme", "ponechať", "2026-12-11"))
        queued = pc.load("obchod")["zmeny"][0]                                                # aj vo fronte, kým tam je
        self.assertEqual((queued["verdikt"], queued["vyhodnotene"], queued["dalej"], queued["verdikt_poznamka"]),
                         ("v pásme", "2026-12-11", "ponechať", "náklady +12 %, ROAS 410 → 405 %"))
        with self.assertRaisesRegex(pc.Invalid, "--force"):
            pc.verdict("obchod", z["id"], "potvrdene", "náklady +12 %, ROAS 430 %")
        pc.verdict("obchod", z["id"], "nevyhodnotene", "o tri dni neskôr zmena cieľa, okná sa prekryli", force=True)
        self.assertEqual(pc.read_decisions("obchod")[0]["verdikt"], "nevyhodnotené")

    def test_prehlad_rozhodnuti(self):
        a, b = self.uploaded(), self.uploaded({**BUDGET, "resource_name": "customers/1/campaignBudgets/8"})
        pc.record_decisions("obchod", [a], [{"datum": "2026-12-10", "co": "x", "ids": [a["id"]]}], NOW.date())
        pc.record_decisions("obchod", [b], [{"datum": "2026-12-28", "co": "x", "ids": [b["id"]]}], NOW.date())
        out = pc.decisions_overview(["obchod", "bez-suboru"], NOW.date())
        self.assertEqual([(r["id"], r["po_termine"]) for r in out["cakaju"]], [(a["id"], True), (b["id"], False)])
        pc.verdict("obchod", a["id"], "potvrdene", "náklady +9 %, ROAS 420 %")
        out = pc.decisions_overview(["obchod"], NOW.date())
        self.assertEqual((len(out["cakaju"]), len(out["hotove"]), out["suhrn"]), (1, 1, {"rozpocet": {"potvrdené": 1}}))
        self.assertEqual(pc.decisions_overview(["obchod"], NOW.date(), only_open=True)["hotove"], [])


if __name__ == "__main__":
    unittest.main()

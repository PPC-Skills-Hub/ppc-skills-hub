"""Regresné testy k scripts/terminy.py (termíny rozbehnutých vecí a A/B testy bez začiatku či po konci okna).

Bežia bez API a bez zápisov do repozitára:
    .venv/bin/python -m unittest discover -s tests -v
"""

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import terminy as t  # noqa: E402

TODAY = date(2026, 10, 20)


def row(d, client="svetloshop", stav=t.OPEN, rid=None):
    return {"id": rid or f"{client}-{d}", "datum": d, "klient": client, "co": "x", "ako": "", "zdroj": "",
            "stav": stav, "vybavene": ""}


class Due(unittest.TestCase):
    def test_groups_and_closed_items(self):
        rows = [row("2026-10-16"), row("2026-10-20"), row("2026-10-23"), row("2026-11-30"),
                row("2026-10-10", stav="hotové"), row("bez-datumu")]
        g = t.due(rows, TODAY, 7)
        self.assertEqual([r["datum"] for r in g["po_termine"]], ["2026-10-16"])
        self.assertEqual([r["datum"] for r in g["dnes"]], ["2026-10-20"])
        self.assertEqual([r["datum"] for r in g["coskoro"]], ["2026-10-23"])     # 30. 11. je za horizontom

    def test_client_filter_keeps_all_clients_items(self):
        rows = [row("2026-10-21", "svetloshop"), row("2026-10-21", "notebookbazar"), row("2026-10-21", "všetci", rid="v")]
        g = t.due(rows, TODAY, 7, client="notebookbazar")
        self.assertEqual(sorted(r["klient"] for r in g["coskoro"]), ["notebookbazar", "všetci"])

    def test_render_empty_and_late_days(self):
        self.assertEqual(t.render({"po_termine": [], "dnes": [], "coskoro": []}, TODAY), "")
        text = t.render(t.due([row("2026-10-16")], TODAY, 3), TODAY)
        self.assertIn("o 4 d", text)


class AbTests(unittest.TestCase):
    """Test s uloženým návrhom, ale bez `start`, nesmie zostať nevidený."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "svetloshop").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def _design(self, name, **kw):
        (self.dir / "svetloshop" / f"{name}.json").write_text(json.dumps({"client": "svetloshop", "test": name, **kw}))

    def test_missing_start_becomes_overdue(self):
        self._design("titulky", created="2026-10-14", start=None, length=28)
        items = t.ab_test_terms(self.dir)
        self.assertEqual(items[0]["datum"], "2026-10-16")
        self.assertIn("nemá zapísaný začiatok", items[0]["co"])
        self.assertEqual(len(t.due(items, TODAY, 3)["po_termine"]), 1)

    def test_started_test_due_day_after_window(self):
        self._design("titulky", created="2026-10-14", start="2026-10-15", length=28)
        items = t.ab_test_terms(self.dir)
        self.assertEqual(items[0]["datum"], "2026-11-12")                        # okno 15. 10. – 11. 11.

    def test_evaluated_test_disappears_and_other_json_ignored(self):
        self._design("hotovy", created="2026-09-01", start="2026-09-02", length=28, evaluated="2026-10-01")
        (self.dir / "svetloshop" / "skupiny.json").write_text(json.dumps([1, 2]))
        self.assertEqual(t.ab_test_terms(self.dir), [])


class Store(unittest.TestCase):
    def test_write_sorted_and_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "terminy.csv"
            t.write_terms([row("2026-11-01", rid="b"), row("2026-10-21", rid="a")], p)
            back = t.read_terms(p)
            self.assertEqual([r["id"] for r in back], ["a", "b"])
            self.assertEqual(back[0]["stav"], t.OPEN)

    def test_slug(self):
        self.assertEqual(t.slug("Meranie QS po 14 dňoch: „solárne“"), "meranie-qs-po-14-dnoch-solarne")


if __name__ == "__main__":
    unittest.main()


class AccountHints(unittest.TestCase):
    """Termín po lehote, ktorý mohol byť vybavený ručne v rozhraní: riadok z histórie zmien účtu."""

    TODAY = date(2026, 12, 16)
    NAMES = {"111111111": "kampan_youtube_pawel", "222222222": "kampan_remarketing", "333333333": "kampan_ina"}

    def ev(self, when, campaign, via="GOOGLE_ADS_WEB_CLIENT", resource="CAMPAIGN_BUDGET", fields=("amount_micros",)):
        from datetime import datetime
        return {"when": datetime.fromisoformat(when), "via": via, "who": "kolega", "resource": resource,
                "fields": list(fields), "campaign": campaign}

    def term(self, co, ako="", zdroj="clients/x/log.md 2026-12-12", datum="2026-12-15"):
        return {"id": "x-1", "datum": datum, "klient": "x", "co": co, "ako": ako, "zdroj": zdroj, "stav": t.OPEN,
                "vybavene": ""}

    def test_action_vs_evaluation(self):
        self.assertTrue(t.is_action(self.term("Zníženie mimo sezóny: rozpočty na polovicu")))
        self.assertTrue(t.is_action(self.term("Rozpočty 115 → 60 €", ako="scripts/ads_write.py")))
        self.assertTrue(t.is_action(self.term("Návrat", ako="python x.py --apply")))
        self.assertFalse(t.is_action(self.term("Vyhodnotiť zníženie rozpočtov zo 4. 12.")))
        self.assertFalse(t.is_action(self.term("GDN remarketing po 60 dňoch: pod 1 objednávku pozastaviť")))
        self.assertFalse(t.is_action(self.term("Kontrola po /negative-keywords")))

    def test_campaigns_from_text_name_and_script(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "scripts" / "archive").mkdir(parents=True)
            (Path(d) / "scripts" / "archive" / "zmena.py").write_text('BUDGETS = {"111111111": ("999999999", 1.6, 0.8)}')
            row = self.term("Zníženie: kampan_remarketing na polovicu", ako="python scripts/archive/zmena.py --apply")
            # ID rozpočtu 999999999 účet ako kampaň nemá, nepočíta sa
            self.assertEqual(t.term_campaigns(row, self.NAMES, Path(d)), {"111111111", "222222222"})

    def test_targeted_hit_after_source_date(self):
        row = self.term("Zníženie: kampan_remarketing 3,40 → 1,70 €")
        hint = t.change_hint(row, [self.ev("2026-12-16T11:57:00", "222222222")], self.NAMES, self.TODAY)
        self.assertIn("možno vybavené v účte", hint)
        self.assertIn("rozpočet", hint)
        self.assertIn("16. 12. 11:57", hint)
        self.assertIn("terminy.py done --id x-1", hint)

    def test_targeted_ignores_other_campaigns_old_changes_and_automation(self):
        row = self.term("Zníženie: kampan_remarketing 3,40 → 1,70 €")
        events = [self.ev("2026-12-16T10:00:00", "333333333"),                          # iná kampaň
                  self.ev("2026-12-10T10:00:00", "222222222"),                          # pred schválením
                  self.ev("2026-12-16T10:00:00", "222222222", via="GOOGLE_ADS_RECOMMENDATIONS_SUBSCRIPTION")]
        self.assertEqual(t.change_hint(row, events, self.NAMES, self.TODAY), "")

    def test_fallback_only_manual_changes(self):
        row = self.term("Zníženie rozpočtov mimo sezóny na polovicu")               # kampane sa určiť nedajú
        api = [self.ev("2026-12-16T10:00:00", "333333333", via="GOOGLE_ADS_API")]
        self.assertEqual(t.change_hint(row, api, self.NAMES, self.TODAY), "")      # API je v api-zapisy
        ui = api + [self.ev("2026-12-16T10:05:00", "333333333", resource="CAMPAIGN", fields=("status",))]
        self.assertIn("ručné zmeny v účte", t.change_hint(row, ui, self.NAMES, self.TODAY))

    def test_window_without_source_date_and_30_day_limit(self):
        self.assertEqual(t.window_start(self.term("x", zdroj=""), self.TODAY), date(2026, 12, 1))
        self.assertEqual(t.window_start(self.term("x", zdroj="log 2026-10-01"), self.TODAY), date(2026, 11, 17))

    def test_account_hints_skips_evaluations_and_survives_errors(self):
        calls = []

        def fetch(account, since, today):
            calls.append(account["client"])
            return [self.ev("2026-12-16T11:57:00", "222222222")], self.NAMES

        late = [self.term("Zníženie: kampan_remarketing na polovicu"),
                dict(self.term("Vyhodnotiť zníženie kampan_remarketing"), id="x-2")]
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "c.json"
            cfg.write_text(json.dumps({"accounts": [{"client": "x", "customer_id": "1"}]}))
            orig, t.CONFIG_PATH = t.CONFIG_PATH, cfg
            try:
                hints, notes = t.account_hints(late, self.TODAY, fetch)
                self.assertEqual(list(hints), ["x-1"])
                self.assertEqual((calls, notes), (["x"], []))

                def no_env(*a):
                    raise KeyError("GOOGLE_ADS_REFRESH_TOKEN")
                hints, notes = t.account_hints(late, self.TODAY, no_env)
                self.assertEqual(hints, {})
                self.assertIn("nekontrolovala", notes[0])
            finally:
                t.CONFIG_PATH = orig

    def test_render_puts_hint_under_term(self):
        g = t.due([self.term("Zníženie")], self.TODAY, 3)
        text = t.render(g, self.TODAY, hints={"x-1": "↳ možno vybavené"}, notes=["poznámka"])
        self.assertIn("\n  - ↳ možno vybavené", text)
        self.assertIn("_poznámka_", text)

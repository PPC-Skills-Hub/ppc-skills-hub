"""Regresné testy k automatickým migráciám kampaní Googlom (21. 10. 2026).

Google prepína kampane na AI Max alebo voľnú zhodu sám a change_event to neukáže (notebookbazar SEA Použité notebooky,
16. 10. 2026). Dátum je pole kampane z API v25.1+ (knižnica google-ads 33.0.0). Archív zmien ho ukladá ako zmenu
od „Google (automatická migrácia)“, denná kontrola hlási GOOGLE_MIGRATION. Bežia bez API a bez zápisov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import change_archive as ca  # noqa: E402
import change_impact as ci  # noqa: E402
import daily_check as dc  # noqa: E402


def campaign(name, aca="", broad="", status="ENABLED", cid=1):
    return NS(campaign=NS(id=cid, name=name, aca_migration_date_time=aca, broad_match_migration_date_time=broad,
                          status=NS(name=status), bidding_strategy_type=NS(name="MAXIMIZE_CONVERSION_VALUE")))


class FakeGA:
    def __init__(self, rows):
        self.rows = rows

    def search(self, customer_id, query):
        return self.rows


ROWS = [campaign("Notebookbazar.SK SEA: Použité notebooky", broad="2026-10-16 00:03:10", status="PAUSED", cid=7),
        campaign("SEA Brand", aca="2026-08-01 10:00:00", cid=8),
        campaign("Bez migrácie", cid=9)]


class Archive(unittest.TestCase):
    def test_rows_for_each_migration(self):
        rows = ca.fetch_migrations(FakeGA(ROWS), {"customer_id": "1000615594", "client": "notebookbazar"}, date(2026, 10, 21))
        self.assertEqual(len(rows), 2)
        broad = rows[0]
        self.assertEqual((broad["paka"], broad["po"], broad["cas"]), ("zhoda_migracia", "voľná zhoda", "2026-10-16 00:03:10"))
        self.assertEqual(broad["kto"], ca.MIGRATION_WHO)
        self.assertEqual(rows[1]["paka"], "ai_max_migracia")

    def test_same_key_every_run(self):
        acc = {"customer_id": "1", "client": "x"}
        a = ca.fetch_migrations(FakeGA(ROWS), acc, date(2026, 10, 21))
        b = ca.fetch_migrations(FakeGA(ROWS), acc, date(2026, 10, 22))
        self.assertEqual([(r["event_id"], r["pole"]) for r in a], [(r["event_id"], r["pole"]) for r in b])

    def test_prefix_filters_shared_account(self):
        rows = ca.fetch_migrations(FakeGA(ROWS), {"customer_id": "1", "client": "x", "campaign_prefix": "SEA"},
                                   date(2026, 10, 21))
        self.assertEqual([r["kampan"] for r in rows], ["SEA Brand"])

    def test_lever_survives_reclassification(self):
        # read_archive prepočíta páku podľa lever(); migrácia nesmie spadnúť do „ine“
        self.assertEqual(ca.lever("CAMPAIGN", "aca_migration_date_time"), "ai_max_migracia")
        self.assertEqual(ca.lever("CAMPAIGN", "broad_match_migration_date_time"), "zhoda_migracia")

    def test_sheet_record_is_readable(self):
        row = ca.fetch_migrations(FakeGA(ROWS[:1]), {"customer_id": "1", "client": "x"}, date(2026, 10, 21))[0]
        rec = ca.sheet_record(row, "notebookbazar")
        self.assertEqual(rec["Čo sa zmenilo"], "Google prepol kampaň na voľnú zhodu")
        self.assertEqual(rec["Ako"], "automaticky Googlom (bez zásahu v účte)")

    def test_migration_disturbs_change_impact(self):
        self.assertTrue({"ai_max_migracia", "zhoda_migracia"} <= ci.DISTURBANCES)


class DailyCheck(unittest.TestCase):
    def test_recent_migration_only(self):
        found = dc.fetch_migrations(FakeGA(ROWS), "1", date(2026, 10, 15))
        self.assertEqual([(m["campaign"], m["what"]) for m in found],
                         [("Notebookbazar.SK SEA: Použité notebooky", "voľnú zhodu")])
        self.assertEqual(found[0]["status"], "PAUSED")

    def test_nothing_after_window(self):
        self.assertEqual(dc.fetch_migrations(FakeGA(ROWS), "1", date(2026, 10, 17)), [])


if __name__ == "__main__":
    unittest.main()

"""Regresné testy k prepojeniu automatického mesačného reportu a výkladu v scripts/keyword_monitor.py (režim link).

Automatický report vzniká raz mesačne pri snapshote, výklad /keyword-monitor neskôr; denný beh --if-missing report
znova nepíše. Prepojenie preto robí `link` po uložení výkladu a musí byť opakovateľné bez zdvojenia.
Bežia bez API a bez zápisov do repozitára (dočasný priečinok):
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import keyword_monitor as km  # noqa: E402

AUTO = ("# Svetloshop SK — monitor kľúčových slov, snapshot 2026-12\n\n"
        + km.AUTO_NOTE.format(client="svetloshop") + "\n\nSlov v sade: 1622\n\n## 1. Témy\n")
VYKLAD = "# Svetloshop SK — monitor kľúčových slov, december 2026\n\nZdroj: skript.\n\n## Čo z toho plynie\n"


class LinkTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_root = km.ROOT
        km.ROOT = Path(self.tmp.name)
        self.reports = km.ROOT / "clients" / "svetloshop" / "reports"
        (self.reports / "keyword-monitor").mkdir(parents=True)
        self.auto = self.reports / "keyword-monitor" / "2026-12.md"
        self.auto.write_text(AUTO, encoding="utf-8")

    def tearDown(self):
        km.ROOT = self.old_root
        self.tmp.cleanup()

    def vyklad(self, day: str) -> Path:
        path = self.reports / f"2026-12-{day}_svetloshop_keyword-monitor.md"
        path.write_text(VYKLAD, encoding="utf-8")
        return path

    def test_bez_vykladu_vseobecna_veta(self):
        self.assertEqual(km.auto_note("svetloshop", "2026-12"), km.AUTO_NOTE.format(client="svetloshop"))
        self.assertIn("nie je čo prepojiť", km.link_interpretation("svetloshop", "2026-12")[0])
        self.assertEqual(self.auto.read_text(encoding="utf-8"), AUTO)

    def test_prepojenie_oboma_smermi(self):
        v = self.vyklad("01")
        km.link_interpretation("svetloshop", "2026-12")
        auto = self.auto.read_text(encoding="utf-8")
        self.assertIn("[2026-12-01_svetloshop_keyword-monitor.md](../2026-12-01_svetloshop_keyword-monitor.md)", auto)
        self.assertNotIn("`/keyword-monitor svetloshop`", auto)   # všeobecná veta nahradená, nie pridaná
        self.assertEqual(auto.count(km.AUTO_NOTE_PREFIX), 1)
        self.assertIn("Slov v sade: 1622", auto)                 # obsah reportu ostal
        text = v.read_text(encoding="utf-8")
        self.assertIn("[keyword-monitor/2026-12.md](keyword-monitor/2026-12.md)", text)
        self.assertTrue(text.startswith("# Svetloshop SK — monitor kľúčových slov, december 2026\n\n> "))

    def test_opakovany_beh_nic_nezdvoji(self):
        v = self.vyklad("01")
        km.link_interpretation("svetloshop", "2026-12")
        auto1, v1 = self.auto.read_text(encoding="utf-8"), v.read_text(encoding="utf-8")
        self.assertEqual(km.link_interpretation("svetloshop", "2026-12"), ["Prepojenie už je, nič sa nemenilo."])
        self.assertEqual(self.auto.read_text(encoding="utf-8"), auto1)
        self.assertEqual(v.read_text(encoding="utf-8"), v1)
        self.assertEqual(v1.count(km.BACKLINK_PREFIX), 1)

    def test_druhy_vyklad_v_mesiaci_najnovsi_prvy(self):
        self.vyklad("01")
        km.link_interpretation("svetloshop", "2026-12")
        self.vyklad("15")
        km.link_interpretation("svetloshop", "2026-12")
        auto = self.auto.read_text(encoding="utf-8")
        self.assertLess(auto.index("2026-12-15_"), auto.index("2026-12-01_"))
        self.assertEqual(auto.count(km.AUTO_NOTE_PREFIX), 1)

    def test_vyklad_ineho_mesiaca_sa_neprepoji(self):
        (self.reports / "2026-11-20_svetloshop_keyword-monitor.md").write_text(VYKLAD, encoding="utf-8")
        self.assertEqual(km.interpretations("svetloshop", "2026-12"), [])

    def prehlad(self, label: str, where: str) -> Path:
        path = km.ROOT / "operations" / "keyword-monitor" / where
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# Monitor kľúčových slov — prehľad {label}\n\n| Klient | Trh | Report |\n|---|---|---|\n"
                        f"| Svetloshop SK | −11 % | `clients/svetloshop/reports/keyword-monitor/{label}.md` |\n"
                        f"| notebookbazar | −13 % | `clients/notebookbazar/reports/keyword-monitor/{label}.md` |", encoding="utf-8")
        return path

    def test_prehlad_dostane_odkaz_na_vyklad(self):
        latest, archiv = self.prehlad("2026-12", "latest.md"), self.prehlad("2026-12", "prehlad/2026-12.md")
        self.vyklad("01")
        km.link_interpretation("svetloshop", "2026-12")
        for path in (latest, archiv):
            lines = path.read_text(encoding="utf-8").split("\n")
            self.assertEqual(lines[4], "| Svetloshop SK | −11 % | `clients/svetloshop/reports/keyword-monitor/2026-12.md` · "
                                       "výklad `clients/svetloshop/reports/2026-12-01_svetloshop_keyword-monitor.md` |")
            self.assertEqual(lines[5], "| notebookbazar | −13 % | `clients/notebookbazar/reports/keyword-monitor/2026-12.md` |")
        text = latest.read_text(encoding="utf-8")
        km.link_interpretation("svetloshop", "2026-12")
        self.assertEqual(latest.read_text(encoding="utf-8"), text)   # opakovaný beh nič nezdvojí
        self.assertEqual(text.count("výklad"), 1)

    def test_latest_ineho_mesiaca_sa_nemeni(self):
        latest = self.prehlad("2027-01", "latest.md")
        before = latest.read_text(encoding="utf-8")
        self.vyklad("01")
        km.link_interpretation("svetloshop", "2026-12")
        self.assertEqual(latest.read_text(encoding="utf-8"), before)

    def test_novy_prehlad_ma_vyklad_ak_uz_je(self):
        self.vyklad("01")
        self.assertIn("· výklad `clients/svetloshop/reports/2026-12-01_svetloshop_keyword-monitor.md`",
                      km.overview_cell("svetloshop", "2026-12"))
        self.assertEqual(km.overview_cell("notebookbazar", "2026-12"), "`clients/notebookbazar/reports/keyword-monitor/2026-12.md`")

    def test_chyba_automaticky_report(self):
        self.vyklad("01")
        self.auto.unlink()
        self.assertIn("neexistuje", km.link_interpretation("svetloshop", "2026-12")[0])


if __name__ == "__main__":
    unittest.main()

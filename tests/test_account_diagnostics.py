"""Diagnostika účtu (scripts/account_diagnostics.py): výber adries, závažnosti, nastavenia a súhrn. Bez API."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import account_diagnostics as ad  # noqa: E402

AD = {"kind": "reklama", "where": "reklama v skupine A (kampaň)"}
ASSET = {"kind": "asset", "where": "Odkaz na podstránku (účet)"}


class Adresy(unittest.TestCase):
    def test_reklamy_maju_prednost_a_limit_sa_drzi(self):
        uses = {"https://web.sk/asset-vela": [ASSET] * 5, "https://web.sk/reklama": [AD], "https://web.sk/asset": [ASSET]}
        chosen, skipped = ad.pick_urls(uses, 2)
        self.assertEqual(chosen, ["https://web.sk/reklama", "https://web.sk/asset-vela"])
        self.assertEqual(skipped, 1)

    def test_kotva_sa_neotvara_dvakrat(self):
        chosen, skipped = ad.pick_urls({"https://web.sk/#a": [ASSET], "https://web.sk/#b": [AD], "https://web.sk/": [ASSET]}, 10)
        self.assertEqual((chosen, skipped), (["https://web.sk/"], 0))

    def test_zavaznost_podla_miesta_pouzitia(self):
        self.assertEqual(ad.url_severity([ASSET, AD], "HTTP 404"), "VYSOKÉ")           # platený klik na chybu
        self.assertEqual(ad.url_severity([ASSET], "HTTP 404"), "STREDNÉ")
        self.assertEqual(ad.url_severity([AD], "HTTP 403 (môže byť ochrana webu proti robotom, over v prehliadači)"), "INFO")


class Konflikty(unittest.TestCase):
    def test_kriticky_len_priamy_s_konverziou(self):
        self.assertEqual(ad.conflict_severity("PRIAMY", 3.0), "KRITICKÉ")
        self.assertEqual(ad.conflict_severity("PRIAMY", 0.0), "STREDNÉ")
        self.assertEqual(ad.conflict_severity("CIASTOCNY", 39.2), "STREDNÉ")
        self.assertEqual(ad.conflict_severity("DIAKRITIKA", 5.0), "INFO")


class Nastavenia(unittest.TestCase):
    def camp(self, **kw):
        return {"name": "kampaň", "channel": "SEARCH", "geo": "PRESENCE", "content_network": False, "partners": False, **kw}

    def test_cisty_ucet(self):
        self.assertEqual(ad.settings_findings([self.camp(), self.camp(partners=True)]), [])   # partneri nie sú nález

    def test_zaujem_o_polohu_a_obsahova_siet(self):
        found = ad.settings_findings([self.camp(geo="PRESENCE_OR_INTEREST", content_network=True)])
        self.assertEqual([f["severity"] for f in found], ["STREDNÉ", "STREDNÉ"])
        self.assertIn("prítomnosť alebo záujem", found[0]["text"])

    def test_obsahova_siet_mimo_searchu_nie_je_nalez(self):
        self.assertEqual(ad.settings_findings([self.camp(channel="DISPLAY", content_network=True)]), [])


class Suhrn(unittest.TestCase):
    def test_stavy(self):
        self.assertEqual(ad.summary_row("k", [], "ďalej")["state"], "bez nálezu")
        self.assertEqual(ad.summary_row("k", ["STREDNÉ", "KRITICKÉ", "INFO"], "ďalej"),
                         {"name": "k", "state": "KRITICKÉ", "count": "3", "next": "ďalej"})
        self.assertEqual(ad.summary_row("k", ["INFO"], "ďalej")["state"], "INFO")
        self.assertEqual(ad.summary_row("k", None, "spusti znova")["state"], "vynechaná")

    def test_neprebehnuta_kontrola_nie_je_bez_nalezu(self):
        row = ad.summary_row("k", [], "ďalej", error="výpadok API")
        self.assertEqual((row["state"], row["count"]), ("NEPREBEHLA", "—"))
        self.assertIn("výpadok API", row["next"])

    def test_najvyssia_zavaznost(self):
        self.assertEqual(ad.worst(["INFO", "VYSOKÉ", "STREDNÉ"]), "VYSOKÉ")
        self.assertEqual(ad.worst([]), "")


if __name__ == "__main__":
    unittest.main()

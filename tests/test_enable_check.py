"""Kontrola pred zapnutím (pending_changes.py) a neaktuálne texty reklám (account_diagnostics.py). Bez API a bez siete."""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import account_diagnostics as ad  # noqa: E402
import asset_coverage as ac  # noqa: E402
import pending_changes as pc  # noqa: E402

TODAY = date(2026, 12, 11)


def res(url, final=None, problem=None, uses=("reklama 1, skupina A",)):
    return {"url": url, "final": final or url, "problem": problem, "uses": list(uses)}


class RokNieCena(unittest.TestCase):
    def test_rok_v_texte(self):
        self.assertEqual(ac.stale_year("Leto 2024 na horách", TODAY), 2024)
        self.assertIsNone(ac.stale_year("Zápis 2027/2028", TODAY))
        self.assertIsNone(ac.stale_year("Novinky 2026", TODAY))

    def test_cislo_pred_menou_je_cena(self):
        for text in ("Doprava od 2025 Kč", "Szállítás 2019 Ft-tól", "Stôl za 2024 €", "Cena 2023,-", "len 2022 EUR"):
            self.assertIsNone(ac.stale_year(text, TODAY), text)


class UpozorneniaPredZapnutim(unittest.TestCase):
    def test_funkcna_stranka_a_cisty_text_bez_upozornenia(self):
        out = pc.enable_warnings([res("https://example.com/a", "https://www.example.com/a/?utm_source=x")], 0,
                                 [{"where": "reklama 1", "text": "Stoly na mieru"}], TODAY)
        self.assertEqual(out, [])

    def test_nefunkcna_a_presmerovana_stranka(self):
        out = pc.enable_warnings([res("https://example.com/stara", problem="HTTP 404"),
                                  res("https://example.com/m21", "https://example.com/c51")], 0, [], TODAY)
        self.assertEqual(len(out), 2)
        self.assertIn("HTTP 404", out[0])
        self.assertIn("presmeruje na https://example.com/c51", out[1])

    def test_stary_rok_a_sezona_raz_na_text(self):
        texts = [{"where": "reklama 1", "text": "Leto 2024"}, {"where": "reklama 1", "text": "Leto 2024"},
                 {"where": "reklama 1", "text": "Valentín so zľavou"}]
        out = pc.enable_warnings([], 0, texts, TODAY)
        self.assertEqual(len(out), 2)
        self.assertIn("rok 2024", out[0])
        self.assertIn("sezóna mimo obdobia", out[1])

    def test_neotvorene_adresy_sa_priznaju(self):
        self.assertIn("Neotvorených", pc.enable_warnings([], 3, [], TODAY)[0])

    def test_zlyhanie_kontroly_zmenu_nezastavi(self):
        class Broken:
            def search(self, **_):
                raise RuntimeError("výpadok")
        out = pc.enable_check(Broken(), "1", [("ad", "2~3")], TODAY)
        self.assertEqual(len(out), 1)
        self.assertIn("nepodarilo overiť", out[0])

    def test_uroven_z_nazvu_zdroja(self):
        self.assertEqual(pc.level_of("customers/1/adGroupAds/3~4"), ("ad", "3~4"))
        self.assertEqual(pc.level_of("customers/1/campaigns/9"), ("campaign", "9"))
        self.assertEqual(pc.level_of("customers/1/adGroupCriteria/3~4"), ("keyword", "3~4"))
        self.assertIsNone(pc.level_of("customers/1/campaignBudgets/7"))


class NeaktualneTextyReklam(unittest.TestCase):
    def test_rok_stredne_sezona_info_duplicity_raz(self):
        texts = [{"campaign": "K1", "where": "skupina A", "text": "Dovolenka 2025"},
                 {"campaign": "K1", "where": "skupina B", "text": "Dovolenka 2025"},
                 {"campaign": "K1", "where": "skupina A", "text": "Letný výpredaj stoličiek"},
                 {"campaign": "K1", "where": "skupina A", "text": "Doprava od 2025 Kč"},
                 {"campaign": "K2", "where": "skupina C", "text": "Black Friday zľavy"}]
        found = ad.stale_text_findings(texts, TODAY)
        self.assertEqual([(f["severity"], f["text"], f["count"]) for f in found],
                         [("STREDNÉ", "Dovolenka 2025", 2), ("INFO", "Letný výpredaj stoličiek", 1),
                          ("INFO", "Black Friday zľavy", 1)])


if __name__ == "__main__":
    unittest.main()

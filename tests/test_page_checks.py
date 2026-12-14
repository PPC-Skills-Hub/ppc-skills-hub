"""Regresný test: strojová kontrola obsahu cieľovej stránky (scripts/page_checks.py, bez siete)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import page_checks as pc  # noqa: E402

LEAD = """<html><head><title>Klimatizácia pre firmy | Montáž do 30 dní</title>
<meta name="viewport" content="width=device-width">
<script>var x = "<form><input name='fake'></form>";</script></head><body>
<form role="search"><input type="search" name="q"></form>
<h1>Klimatizačné <span>elektrárne</span> pre firmy</h1>
<p>Záruka 25 rokov, viac ako 1 200 inštalácií. Zavolajte <a href="tel:+421900000000">0900 000 000</a>.</p>
<form action="/dopyt"><input type="hidden" name="t"><input name="meno"><input type="email" name="email">
<input name="tel"><textarea name="sprava"></textarea><input type="submit" value="Odoslať"></form>
<script type="application/ld+json">{"aggregateRating": {"ratingValue": 4.8}}</script></body></html>"""

BARE = "<html><head><title>Domov</title></head><body><div id='app'></div></body></html>"


class FactsTest(unittest.TestCase):
    def test_fakty_zo_stranky(self):
        f = pc.page_facts(LEAD, "https://example.sk/klimatizácia-pre-firmy")
        self.assertEqual(f["h1"], ["Klimatizačné elektrárne pre firmy"])
        self.assertEqual(f["form_fields"], 4)        # skryté pole, tlačidlo a vyhľadávanie sa nepočítajú
        self.assertTrue(f["tel"] and f["viewport"] and f["rating"])
        self.assertFalse(f["article"])

    def test_formular_v_skripte_sa_nepocita(self):
        f = pc.page_facts("<script>document.write('<form><input name=a><input name=b></form>')</script>", "https://x.sk/")
        # HTMLParser obsah skriptu neparsuje ako značky
        self.assertEqual(f["form_fields"], 0)

    def test_vkladany_formular_je_neovereny(self):
        f = pc.page_facts(BARE + '<script src="https://js.hsforms.net/forms/v2.js"></script>', "https://x.sk/kontakt")
        self.assertEqual(pc.form_text(f), "neoverené (vkladaný skriptom)")
        self.assertEqual(pc.form_text(pc.page_facts(BARE, "https://x.sk/")), "v HTML nie je")

    def test_clanok_ako_ciel(self):
        self.assertTrue(pc.page_facts(BARE, "https://x.sk/blog/ako-vybrat-panely")["article"])
        self.assertFalse(pc.page_facts(BARE, "https://x.sk/blogy-a-weby")["article"])


class WordsTest(unittest.TestCase):
    def test_tvary_slov_bez_diakritiky(self):
        self.assertTrue(pc.words_in("klimatizácia pre firmu", "Klimatizačné elektrárne pre firmy"))
        self.assertFalse(pc.words_in("tepelné čerpadlo", "Klimatizačné elektrárne pre firmy"))
        self.assertIsNone(pc.words_in("", "čokoľvek"))

    def test_cisla_z_nadpisov(self):
        text = pc.page_facts(LEAD, "https://example.sk/")["text"]
        self.assertEqual(pc.numbers_missing(["Záruka 25 rokov", "Montáž do 30 dní"], text), [])
        self.assertEqual(pc.numbers_missing(["Zľava 15 %"], text), ["15 %"])
        self.assertIsNone(pc.numbers_missing(["Klimatizácia pre firmy", "Akcia 2026", "Top 5 dôvodov"], text))


class ReviewTest(unittest.TestCase):
    def test_bez_html_je_vsetko_neoverene(self):
        r = pc.review(None, "klimatizácia", ["Záruka 25 rokov"], True)
        self.assertEqual(r["in_title"], "neoverené")
        self.assertEqual(r["notes"], [])                  # ochrana proti robotom nie je nález

    def test_dobra_stranka_bez_poznamok(self):
        r = pc.review(pc.page_facts(LEAD, "https://example.sk/klimatizácia"), "klimatizácia pre firmy",
                      ["Záruka 25 rokov"], True)
        self.assertEqual((r["in_title"], r["in_h1"], r["numbers"], r["form"]), ("áno", "áno", "áno", "4 polí"))
        self.assertEqual(r["notes"], [])

    def test_lead_gen_bez_formulara_aj_telefonu(self):
        r = pc.review(pc.page_facts(BARE, "https://x.sk/"), "klimatizácia", [], True)
        self.assertTrue(any("bez formulára aj telefónu" in n for n in r["notes"]))
        self.assertTrue(any("nie je v title ani v H1" in n for n in r["notes"]))
        # e-shop formulár ani telefón mať nemusí
        self.assertFalse(any("bez formulára" in n for n in pc.review(pc.page_facts(BARE, "https://x.sk/"), "", [], False)["notes"]))

    def test_stav_odpovede(self):
        self.assertIn("ochrana proti robotom", pc.status_text({"status": 403, "final": "u", "error": None}, "u"))
        self.assertEqual(pc.status_text({"status": 200, "final": "https://x.sk/a/", "error": None}, "https://x.sk/a"), "200")
        self.assertIn("→", pc.status_text({"status": 200, "final": "https://x.sk/b", "error": None}, "https://x.sk/a"))


if __name__ == "__main__":
    unittest.main()

"""Regresné testy k scripts/feed_conversational.py (24. 12. 2026): popularita z predajov, návrh variantov, kontrola
podkladu oproti limitom Googlu a zápis hodnôt pre Google Sheets. Bez API, bez siete a bez zápisov do účtov:
    .venv/bin/python -m unittest discover -s tests -v
"""

import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import feed_conversational as fc  # noqa: E402


def product(offer, title="", types=("Záhrada > Kosačky",), group=None, gtin=None, **attrs):
    a = {"title": title or offer, "productTypes": list(types), **attrs}
    if group:
        a["itemGroupId"] = group
    if gtin:
        a["gtins"] = [gtin]
    return {"offerId": offer, "productAttributes": a}


class Popularita(unittest.TestCase):
    def test_percentil_v_kategorii_a_bez_predaja_nic(self):
        products = [product(f"K{i}") for i in range(5)] + [product(f"P{i}", types=("Dielňa > Píly",)) for i in range(5)]
        ranks = fc.popularity(products, {"k0": 10, "k1": 5, "k2": 5, "p0": 1})
        self.assertEqual(ranks["K0"], "100.0")                 # predal viac než všetci štyria ostatní
        self.assertEqual(ranks["K1"], "62.5")                  # 2 slabší + polovica jedného rovnakého zo 4
        self.assertEqual(ranks["K1"], ranks["K2"])
        self.assertEqual(ranks["P0"], "100.0")                 # poradie je v rámci vlastnej kategórie
        self.assertNotIn("K3", ranks)                          # bez predaja žiadna hodnota
        for value in ranks.values():
            self.assertRegex(value, r"^\d{1,3}\.\d$")          # najviac jedno desatinné miesto, bez %

    def test_mala_kategoria_sa_radi_v_celom_feede(self):
        products = [product(f"K{i}") for i in range(6)] + [product("M1", types=("Malá",)), product("M2", types=("Malá",))]
        ranks = fc.popularity(products, {"m1": 3, "k0": 9, "k1": 1})
        self.assertEqual(ranks["M1"], f"{(5 + 1) / 7 * 100:.1f}")   # 5 bez predaja a K1 predali menej, zo 7 ostatných

    def test_produkt_vo_viacerych_riadkoch_raz(self):
        products = [product("A")] * 2 + [product(f"B{i}") for i in range(4)]
        self.assertEqual(list(fc.popularity(products, {"a": 2})), ["A"])


class Varianty(unittest.TestCase):
    def test_spolocny_titulok_a_os_z_atributov(self):
        products = [product("T1", "Tričko Basic pánske modré", group="g", color="modrá", size="M"),
                    product("T2", "Tričko Basic pánske červené", group="g", color="červená", size="M"),
                    product("X", "Samostatný produkt", group="sam")]
        out, notes = fc.variant_proposals(products)
        self.assertEqual(out["T1"], {"item_group_title": "Tričko Basic pánske", "variant_option": "farba:modrá"})
        self.assertNotIn("X", out)                              # skupina s jedným produktom nie je variant
        self.assertEqual(notes, [])

    def test_bez_osi_a_opakovana_kombinacia(self):
        no_axis = [product("A", "Tmel na parkety, buk", group="1"), product("B", "Tmel na parkety, teak", group="1")]
        out, notes = fc.variant_proposals(no_axis)
        self.assertEqual(out["A"], {"item_group_title": "Tmel na parkety"})
        self.assertIn("1 skupín bez osi", notes[0])
        same = [product("A", "Lak biely 1 l", group="2", color="biela"), product("B", "Lak biely 5 l", group="2", color="biela"),
                product("C", "Lak čierny 1 l", group="2", color="čierna")]
        out, notes = fc.variant_proposals(same)
        self.assertNotIn("variant_option", out["A"])
        self.assertTrue(any("sa opakuje" in n for n in notes))

    def test_spolocny_zaciatok_bez_koncovej_spojky(self):
        self.assertEqual(fc.common_title(["Reflektor PVC biely 20 cm", "Reflektor PVC biely 30 cm"]), "Reflektor PVC biely")
        self.assertEqual(fc.common_title(["Krytka na reflektor", "Spojka na reflektor"]), "")
        self.assertEqual(fc.common_title(["Sada a kefa", "Sada a metla"]), "Sada")


class Podklad(unittest.TestCase):
    def setUp(self):
        self.products = [product("P1", "Kosačka X200", gtin="8590000000017"), product("P2", "Vrece ku kosačke"),
                         product("V1", "Reflektor biely 20 cm", group="g"), product("V2", "Reflektor biely 30 cm", group="g")]

    def build(self, rows):
        return fc.build_manual([dict(zip(("id", "attribute", "value1", "value2", "value3"), r + ("",) * (5 - len(r))))
                                for r in rows], self.products)

    def test_otazky_format_a_escapovanie(self):
        out, dropped = self.build([("p1", "question_and_answer", "Má pojazd?", "Áno, zadný: s reguláciou"),
                                   ("P1", "question_and_answer", "Aký je záber?", "46 cm")])
        self.assertEqual(out["P1"]["question_and_answer"],
                         "Má pojazd?:Áno\\, zadný\\: s reguláciou,Aký je záber?:46 cm")
        self.assertEqual(dropped, [])

    def test_otazky_bez_cien_datumov_a_opakovania(self):
        out, dropped = self.build([("P1", "question_and_answer", "Koľko stojí?", "299 €"),
                                   ("P1", "question_and_answer", "Kedy príde novinka?", "V roku 2027"),
                                   ("P1", "question_and_answer", "Čo to je?", "Kosačka X200"),
                                   ("P1", "question_and_answer", "Otázka", ""),
                                   ("P1", "question_and_answer", "Otázka?", "x" * 1001),
                                   ("ZZ", "question_and_answer", "Otázka?", "Odpoveď")])
        self.assertEqual(out, {})
        self.assertEqual(len(dropped), 6)
        self.assertTrue(any("cenu" in d for d in dropped) and any("dátum" in d for d in dropped))
        self.assertTrue(any("vo feede nie je" in d for d in dropped))

    def test_otazky_limit_poctu(self):
        out, dropped = self.build([("P1", "question_and_answer", f"Otázka {i}?", "Odpoveď") for i in range(32)])
        self.assertEqual(out["P1"]["question_and_answer"].count("?:"), 30)
        self.assertEqual(len(dropped), 2)

    def test_dokumenty_len_pdf_a_najviac_pat(self):
        rows = [("P1", "document_link", f"https://e.sk/navod{i}.pdf") for i in range(6)]
        rows += [("P1", "document_link", "https://e.sk/navod.html"), ("P1", "document_link", "e.sk/navod.pdf"),
                 ("P2", "document_link", "https://e.sk/list,a.pdf?v=2")]
        out, dropped = self.build(rows)
        self.assertEqual(out["P1"]["document_link"].count(","), 4)            # 5 adries
        self.assertEqual(out["P2"]["document_link"], "https://e.sk/list%2Ca.pdf?v=2")
        self.assertEqual(len(dropped), 3)

    def test_suvisiace_produkty(self):
        out, dropped = self.build([("P1", "related_product", "accessory", "id", "p2"),
                                   ("P2", "related_product", "required_part", "gtin", "8590000000017"),
                                   ("P1", "related_product", "prislusenstvo", "id", "P2"),
                                   ("P1", "related_product", "accessory", "id", "P1"),
                                   ("P1", "related_product", "accessory", "id", "NIE-JE"),
                                   ("P1", "related_product", "accessory", "id", "zly:znak")])
        self.assertEqual(out["P1"]["related_product"], "accessory:id:P2")     # ID v tvare, v akom je vo feede
        self.assertEqual(out["P2"]["related_product"], "required_part:gtin:8590000000017")
        self.assertEqual(len(dropped), 4)

    def test_nazov_skupiny_plati_pre_celu_skupinu(self):
        out, dropped = self.build([("V1", "item_group_title", "Reflektor biely")])
        self.assertEqual((out["V1"]["item_group_title"], out["V2"]["item_group_title"]), ("Reflektor biely", "Reflektor biely"))
        _, dropped = self.build([("V1", "item_group_title", "Reflektor biely 30 cm"), ("P1", "item_group_title", "Kosačky"),
                                 ("V1", "item_group_title", "Reflektor v akcii")])
        self.assertEqual(len(dropped), 3)                                     # titulok variantu, nie variant, propagácia

    def test_osi_variantu_rovnake_v_skupine(self):
        out, dropped = self.build([("V1", "variant_option", "šírka", "20 cm"), ("V2", "variant_option", "šírka", "30 cm")])
        self.assertEqual(out["V1"]["variant_option"], "šírka:20 cm")
        out, dropped = self.build([("V1", "variant_option", "šírka", "20 cm"), ("V2", "variant_option", "dĺžka", "30 cm")])
        self.assertNotIn("V1", out)
        self.assertTrue(all("rovnaké osi" in d for d in dropped))
        out, dropped = self.build([("V1", "variant_option", "šírka", "20 cm"), ("V2", "variant_option", "šírka", "20 cm")])
        self.assertEqual(out, {})

    def test_podklad_z_csv_a_vystup(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "podklad.csv"
            src.write_text("id;attribute;value1;value2;value3\nP1;document_link;https://e.sk/n.pdf;;\n;;;;\n", encoding="utf-8")
            rows = fc.read_input(str(src))
            self.assertEqual(rows, [{"id": "P1", "attribute": "document_link", "value1": "https://e.sk/n.pdf",
                                     "value2": "", "value3": ""}])
            manual, _ = fc.build_manual(rows, self.products)
            merged = fc.merge({"P1": {"popularity_rank": "97.5"}, "P2": {"popularity_rank": "12.5"}}, manual)
            out = Path(tmp) / "out.csv"
            self.assertEqual(fc.write_csv(merged, out), ["document_link", "popularity_rank"])
            with open(out, encoding="utf-8") as fh:
                self.assertEqual(list(csv.reader(fh)), [["id", "document_link", "popularity_rank"],
                                                        ["P1", "https://e.sk/n.pdf", "97.5"], ["P2", "", "12.5"]])

    def test_podklad_ma_prednost_pred_navrhom(self):
        merged = fc.merge({"V1": {"item_group_title": "Návrh"}}, {"V1": {"item_group_title": "Schválené"}})
        self.assertEqual(merged["V1"]["item_group_title"], "Schválené")


if __name__ == "__main__":
    unittest.main()

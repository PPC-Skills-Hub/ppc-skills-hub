"""Model stromu produktov (scripts/product_tree.py): zaradenie produktu do uzla a plán zmeny. Bez API."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import product_tree as pt  # noqa: E402

T, I, B = "product_type", "product_item_id", "product_brand"


def node(ident, parent, kind, dim=None, bid=0):
    return {"id": ident, "rn": f"rn/{ident}", "parent": f"rn/{parent}" if parent else "", "kind": kind, "dim": dim,
            "bid": bid}


def product(item_id, types=(), brand="", labels=()):
    return {"item_id": item_id, "types": list(types), "brand": brand, "labels": list(labels), "categories": []}


# Strom Shoppingu: koreň › reflektory (L1) › vonkajšie (L2) › ID; zvyšok vylúčený. Tvar zo živého účtu.
TREE = [
    node("1", "", "split"),
    node("2", "1", "split", (T, 1, "reflektory")),
    node("3", "1", "out", (T, 1, None)),
    node("4", "2", "split", (T, 2, "vonkajšie")),
    node("5", "2", "out", (T, 2, None)),
    node("6", "4", "out", (I, None, "a1")),
    node("7", "4", "in", (I, None, None), bid=90),
]
PRODUCTS = {p["item_id"]: p for p in [
    product("a1", ("reflektory", "vonkajšie")), product("a2", ("reflektory", "vonkajšie"), brand="acme"),
    product("b1", ("reflektory", "vnútorné")), product("c1", ("brány",)), product("d1")]}


class Zaradenie(unittest.TestCase):
    def test_produkt_skonci_v_najhlbsej_zhodnej_jednotke(self):
        self.assertEqual(pt.leaf_for(TREE, PRODUCTS["a1"])["id"], "6")
        self.assertEqual(pt.leaf_for(TREE, PRODUCTS["a2"])["id"], "7")
        self.assertEqual(pt.leaf_for(TREE, PRODUCTS["b1"])["id"], "5")
        self.assertEqual(pt.leaf_for(TREE, PRODUCTS["d1"])["id"], "3")      # bez typu produktu ide do „ostatné“

    def test_zahrnute_a_pocty(self):
        self.assertEqual(pt.included(TREE, PRODUCTS), {"a2"})
        counts = pt.node_counts(TREE, PRODUCTS)
        self.assertEqual((counts["1"], counts["2"], counts["4"], counts["3"]), (5, 3, 2, 2))

    def test_prazdny_strom_nezahrna_nic(self):
        self.assertIsNone(pt.leaf_for([], PRODUCTS["a1"]))
        self.assertEqual(pt.included([], PRODUCTS), set())

    def test_vypis_skrati_dlhy_rad_jednotiek(self):
        tree = [node("1", "", "split")] + [node(f"u{i}", "1", "out", (I, None, f"x{i}")) for i in range(30)] \
            + [node("o", "1", "in", (I, None, None))]
        lines = pt.render(tree, unit_limit=5)
        self.assertEqual(len(lines), 1 + 5 + 1 + 1)
        self.assertIn("ďalších 25 jednotiek (0 zahrnutých, 25 vylúčených)", lines[-1])


class PlanZmeny(unittest.TestCase):
    def test_nova_jednotka_pod_rozdelenie_prevezme_uroven_surodencov(self):
        plan = pt.plan_change(TREE, "2", T, None, ["Vnútorné"], "in")
        self.assertEqual(plan["remove"], [])
        self.assertEqual([(n["parent"], n["kind"], n["dim"]) for n in plan["create"]],
                         [("rn/2", "in", (T, 2, "vnútorné"))])
        self.assertEqual(pt.included(plan["after"], PRODUCTS), {"a2", "b1"})

    def test_hodnota_ktora_uz_v_strome_je_sa_preskoci(self):
        plan = pt.plan_change(TREE, "4", I, None, ["A1", "a2"], "out")
        self.assertEqual([n["dim"][2] for n in plan["create"]], ["a2"])
        self.assertEqual(len(plan["skipped"]), 1)
        self.assertEqual(pt.included(plan["after"], PRODUCTS), set())

    def test_nova_zahrnuta_jednotka_dedi_ponuku_ked_ju_surodenci_maju_rovnaku(self):
        plan = pt.plan_change(TREE, "4", I, None, ["a9"], "in")
        self.assertEqual(plan["create"][0]["bid"], 90)
        self.assertEqual(pt.plan_change(TREE, "4", I, None, ["a9"], "in", bid=120)["create"][0]["bid"], 120)
        self.assertEqual(pt.plan_change(TREE, "4", I, None, ["a9"], "out")["create"][0]["bid"], 0)

    def test_zmena_zahrnutia_existujucej_hodnoty_len_s_replace(self):
        with self.assertRaisesRegex(pt.TreeStop, "--replace"):
            pt.plan_change(TREE, "4", I, None, ["a1"], "in")
        plan = pt.plan_change(TREE, "4", I, None, ["a1"], "in", replace=True)
        self.assertEqual([n["id"] for n in plan["remove"]], ["6"])
        self.assertEqual(pt.included(plan["after"], PRODUCTS), {"a1", "a2"})

    def test_iny_rozmer_nez_maju_vetvy_uzla_zastavi(self):
        with self.assertRaisesRegex(pt.TreeStop, "ten istý rozmer"):
            pt.plan_change(TREE, "4", B, None, ["acme"], "out")
        with self.assertRaisesRegex(pt.TreeStop, "ten istý rozmer"):       # výslovná úroveň 3 pod vetvami L2
            pt.plan_change(TREE, "2", T, 3, ["x"], "in")

    def test_rozdelenie_jednotky_necha_zvysok_ako_bol(self):
        with self.assertRaisesRegex(pt.TreeStop, "--replace"):
            pt.plan_change(TREE, "5", B, None, ["acme"], "in")
        plan = pt.plan_change(TREE, "5", B, None, ["acme"], "in", bid=50, replace=True)
        split, unit, rest = plan["create"]
        self.assertEqual((split["kind"], split["dim"], split["parent"], split["copy"]["id"]),
                         ("split", (T, 2, None), "rn/2", "5"))
        self.assertEqual((unit["kind"], unit["dim"], unit["parent"], unit["bid"]), ("in", (B, None, "acme"), split["rn"], 50))
        self.assertEqual((rest["kind"], rest["dim"]), ("out", (B, None, None)))
        self.assertEqual([n["id"] for n in plan["remove"]], ["5"])

    def test_rozdelenie_ktore_nic_nezmeni_a_opakovany_rozmer_zastavia(self):
        with self.assertRaisesRegex(pt.TreeStop, "nezmenilo"):
            pt.plan_change(TREE, "5", B, None, ["acme"], "out", replace=True)
        with self.assertRaisesRegex(pt.TreeStop, "opakovať"):              # ID pod vetvou, ktorá sa už delí podľa ID
            pt.plan_change(TREE, "7", I, None, ["a2"], "out", replace=True)

    def test_typ_produktu_pod_jednotkou_ide_o_uroven_hlbsie(self):
        plan = pt.plan_change(TREE, "5", T, None, ["x"], "in", replace=True)
        self.assertEqual(plan["create"][1]["dim"], (T, 3, "x"))
        with self.assertRaisesRegex(pt.TreeStop, "hlbšie"):
            pt.plan_change(TREE, "5", T, 2, ["x"], "in", replace=True)

    def test_otocenie_jednotky(self):
        with self.assertRaisesRegex(pt.TreeStop, "--replace"):
            pt.plan_change(TREE, "3", flip=True)
        plan = pt.plan_change(TREE, "3", flip=True, replace=True, bid=70)
        self.assertEqual((plan["create"][0]["kind"], plan["create"][0]["dim"], plan["create"][0]["bid"]),
                         ("in", (T, 1, None), 70))
        self.assertEqual(pt.included(plan["after"], PRODUCTS), {"a2", "c1", "d1"})
        with self.assertRaisesRegex(pt.TreeStop, "jednotku"):
            pt.plan_change(TREE, "2", flip=True, replace=True)

    def test_ponuka_len_zahrnutej_jednotke(self):
        plan = pt.plan_change(TREE, "7", bid=95_000_000)
        self.assertEqual([(n["id"], b) for n, b in plan["update"]], [("7", 95_000_000)])
        self.assertEqual(next(n for n in plan["after"] if n["id"] == "7")["bid"], 95_000_000)
        self.assertEqual(pt.plan_change(TREE, "7", bid=90)["update"], [])
        with self.assertRaisesRegex(pt.TreeStop, "zahrnutá"):
            pt.plan_change(TREE, "6", bid=10)

    def test_skupina_bez_stromu_dostane_koren_a_ostatne_opacne(self):
        plan = pt.plan_change([], None, B, None, ["acme"], "in")
        self.assertEqual([(n["kind"], n["dim"]) for n in plan["create"]],
                         [("split", None), ("in", (B, None, "acme")), ("out", (B, None, None))])
        self.assertEqual(pt.included(plan["after"], PRODUCTS), {"a2"})

    def test_neznamy_uzol_a_rozmer(self):
        with self.assertRaisesRegex(pt.TreeStop, "v strome nie je"):
            pt.plan_change(TREE, "999", I, None, ["x"], "out")
        with self.assertRaisesRegex(pt.TreeStop, "nepoznám"):
            pt.parse_by("kategoria")
        self.assertEqual(pt.parse_by("label3"), ("product_custom_attribute", 3))
        self.assertEqual(pt.parse_by("typ", 2), (T, 2))

    def test_podpis_stromu_rozlisi_plan_od_ineho_stavu(self):
        plan = pt.plan_change(TREE, "2", T, None, ["vnútorné"], "in")
        same = TREE + [node("99", "2", "in", (T, 2, "vnútorné"))]            # to isté po zápise, s ID od Googlu
        self.assertEqual(pt.signature(plan["after"]), pt.signature(same))
        self.assertNotEqual(pt.signature(plan["after"]), pt.signature(TREE))


class PonukyAKatalog(unittest.TestCase):
    def test_podpis_rozlisi_ponuku_zahrnutej_jednotky(self):
        other = [dict(n, bid=120) if n["id"] == "7" else n for n in TREE]
        self.assertNotEqual(pt.signature(TREE), pt.signature(other))
        ignored = [dict(n, bid=50) if n["id"] in ("2", "6") else n for n in TREE]      # rozdelenie a vylúčená jednotka
        self.assertEqual(pt.signature(TREE), pt.signature(ignored))

    def test_produkt_patri_len_do_kampane_so_svojim_feed_labelom(self):
        sk = dict(product("a1"), feed_labels={"sk"})
        self.assertTrue(pt.in_feed(sk, ""))            # kampaň bez labelu berie celý Merchant Center
        self.assertTrue(pt.in_feed(sk, "SK"))
        self.assertFalse(pt.in_feed(sk, "CZ"))         # iný label = iný katalóg, nie prekrytie


if __name__ == "__main__":
    unittest.main()

"""Pravidlá z briefu (scripts/brief_rules.py): platnosť, párovanie so zmenou a výpis v náhľade zápisu. Bez API."""
import contextlib
import io
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import ads_write as aw  # noqa: E402
import brief_rules as br  # noqa: E402
import pending_changes as pc  # noqa: E402

TODAY = date(2026, 12, 16)
BRIEF = """# Brief
## Budget
- **Mesačný PPC budget Google Ads:** rámec 900 € za
  1. 11.–31. 12. 2026 pre oba weby
- **Ostatné kanály:** rozpočet Mety je inde
## Konkurenti
- [doplniť — 2 konkurenti]
- nevylučovať `kaktus`
## Trvalé pravidlá a výnimky
- **`dvere` NIKDY globálne negatívne** — klient predáva balkónové dvere.
- `montaz`/`montáž` nevylučovať, konvertuje; ani `жалюзи`.
- Nikdy necieliť B2C frázy (oprava PC, servis počítača) — globálne negatívne slová.
- **PMax nepridávať popri Shoppingu.**
- V reklamách NEPROPAGOVAŤ „14 dní na vyskúšanie“.
- Rozpočet nezvyšovať bez klienta (platí do 30. 11. 2026)
- Ciele ROAS nemeniť (platí do 2026-12-20)
- Niečo iné (platí do konca sezóny)
  - **Výnimka Black Week 2026:** kampaň `shop_conv_sk_bf` beží 20.–30. 11.
- V týždni 30. 8. – 5. 9. 2026 konvertovala téma dvere.
### Akcia (platí do 1. 12. 2026)
- Doprava zdarma v textoch
"""


class Platnost(unittest.TestCase):
    def setUp(self):
        self.rules = br.parse(BRIEF)
        self.status = br.status(self.rules, TODAY)

    def test_formaty_a_posledny_den(self):
        self.assertEqual(br.valid_until("x (platí do 30. 11. 2026)"), date(2026, 11, 30))
        self.assertEqual(br.valid_until("x (platí do: 2026-11-30)"), date(2026, 11, 30))
        self.assertIsNone(br.valid_until("x (platí do 31. 2. 2026)"))
        rule = br.parse("## Trvalé pravidlá\n- a (platí do 16. 12. 2026)")
        self.assertEqual(br.status(rule, TODAY)["po_platnosti"], [])

    def test_stav(self):
        old = [e["text"] for e in self.status["po_platnosti"]]
        self.assertEqual(len(old), 2)                       # značka v pravidle a značka v nadpise podsekcie
        self.assertIn("Doprava zdarma v textoch", old)
        self.assertEqual(len(self.status["konci"]), 1)
        self.assertEqual(len(self.status["necitatelne"]), 1)
        self.assertEqual(self.status["prazdne"], {"Konkurenti": 1})

    def test_podozrenie_len_pri_docasnom_pravidle(self):
        self.assertEqual([e["do"] for e in self.status["mozno"]], ["2026-11-30"])   # nie veta o výkone do 5. 9.

    def test_datum_na_zaciatku_riadka_nie_je_odrazka(self):
        self.assertTrue(any("900 € za 1. 11.–31. 12. 2026" in r.text for r in self.rules))


class Parovanie(unittest.TestCase):
    def setUp(self):
        self.rules = br.parse(BRIEF)

    def hits(self, kind, words=(), names=()):
        return " || ".join(r.text for r in br.relevant(self.rules, {"kind": kind, "words": list(words), "names": list(names)}))

    def test_vylucujuce_slovo(self):
        self.assertIn("balkónové", self.hits("negativum", ["dvere"]))
        self.assertIn("nevylučovať", self.hits("negativum", ["Montáže"]))
        self.assertIn("nevylučovať", self.hits("negativum", ["жалюзи"]))
        self.assertEqual(self.hits("negativum", ["zadarmo"]), "")
        self.assertEqual(self.hits("negativum", ["kaktus"]), "")      # pravidlo mimo sekcií s pravidlami

    def test_rozpocet_ciel_kanal_slovo_texty(self):
        budget = self.hits("rozpocet")
        self.assertIn("900 €", budget)
        self.assertNotIn("Ostatné kanály", budget)
        self.assertEqual(self.hits("ciel"), "Ciele ROAS nemeniť (platí do 2026-12-20)")
        self.assertIn("PMax nepridávať", self.hits("stav", names=["pmax_conv_sk_x"]))
        self.assertIn("shop_conv_sk_bf", self.hits("stav", names=["shop_conv_sk_bf"]))
        self.assertIn("B2C", self.hits("slovo", ["oprava pc"]))
        self.assertIn("14 dní", self.hits("texty", ["14 dní na vyskúšanie"]))

    def test_kratke_slova_sa_nezamienaju(self):
        self.assertTrue(br.same_word("dom", "domy"))
        self.assertFalse(br.same_word("pc", "pco"))
        self.assertFalse(br.same_word("okno", "oknoplast"))
        self.assertTrue(br.same_word("zahradne", "zahradna"))


class VNahladoch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / "k").mkdir()
        (Path(tmp.name) / "k" / "brief.md").write_text(BRIEF, encoding="utf-8")
        patch = mock.patch.object(br, "CLIENTS", Path(tmp.name))
        patch.start()
        self.addCleanup(patch.stop)

    def test_prepadnute_pravidlo_je_oznacene_a_viac_slov_sa_spoji(self):
        lines = br.check("k", [{"kind": "rozpocet"}], TODAY)
        self.assertTrue(any("PO PLATNOSTI 30. 11. 2026" in x for x in lines))
        lines = br.check("k", [{"kind": "negativum", "words": [w]} for w in ("dvere", "dverí")], TODAY)
        self.assertEqual(sum("balkónové" in x for x in lines), 1)

    def test_chyba_ani_chybajuci_brief_nezastavia(self):
        self.assertIn("neexistuje", br.check("iny", [{"kind": "rozpocet"}])[0])
        with mock.patch.object(br, "load", side_effect=OSError):
            self.assertIn("nepodarilo", br.check("k", [{"kind": "rozpocet"}])[0])

    def test_poznamka_vo_fronte(self):
        op = {"kind": "create", "resource": "campaign_criterion", "resource_name": "",
              "fields": {"campaign": "customers/1/campaigns/2", "negative": True, "keyword.text": "dvere"}}
        self.assertIn("NIKDY globálne", pc.brief_note("k", "Vylučujúce slovo „dvere“", op))
        op["fields"]["keyword.text"] = "zadarmo"
        self.assertEqual(pc.brief_note("k", "Vylučujúce slovo „zadarmo“", op), "")

    def test_nahlad_zapisu_cita_skutocne_operacie(self):
        from google.ads.googleads.client import GoogleAdsClient
        from google.oauth2.credentials import Credentials
        get = GoogleAdsClient(credentials=Credentials(token="x"), developer_token="x", use_proto_plus=True).get_type
        mop = get("MutateOperation")
        rsa = mop.ad_group_ad_operation.create.ad.responsive_search_ad
        text = get("AdTextAsset")
        text.text = "14 dní na vyskúšanie"
        rsa.headlines.append(text)
        neg = get("MutateOperation")
        neg.campaign_criterion_operation.create.negative = True
        neg.campaign_criterion_operation.create.keyword.text = "dvere"
        run = aw.WriteRun("k", "1", "účel", client=mock.Mock())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            run.print_brief_rules([aw.describe(mop), aw.describe(neg)], {})
        self.assertIn("NEPROPAGOVAŤ", out.getvalue())
        self.assertIn("„dvere“:", out.getvalue())


if __name__ == "__main__":
    unittest.main()

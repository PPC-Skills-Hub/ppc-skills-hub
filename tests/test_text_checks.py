"""Regresné testy kontrol textov: scripts/text_checks.py, rsa_lint.py a client_text_check.py (20. 11. 2026).
Bez API a bez zápisov; landing page sa nesťahuje."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import client_text_check as ctc  # noqa: E402
import rsa_lint as rl  # noqa: E402
import text_checks as tc  # noqa: E402


def lints(ad, facts=None, keywords=(), acronyms=()):
    return rl.check_ad(ad, facts, list(keywords), set(acronyms))


def levels(res, needle):
    return [lvl for lvl, msg in res if needle in msg]


class Numbers(unittest.TestCase):
    def test_slovak_format_and_units(self):
        nums = tc.find_numbers("Náklady 1 139,57 €, kliky +24 %, zásah 7,7 tis. ľudí")
        self.assertEqual([(n.value, n.decimals, n.unit, n.scale) for n in nums],
                         [(1139.57, 2, "€", 1.0), (24.0, 0, "%", 1.0), (7.7, 1, "", 1000.0)])

    def test_dates_years_times_ordinals_and_ids_are_not_metrics(self):
        text = ("13. 10. sme vylúčili ceny, 1.–13. 10. platilo staré, 18. októbra rozpočet, v roku 2026, "
                "od 0:00 do 7:00, na 4. poschodí, reklama 1000446130.")
        self.assertEqual(tc.find_numbers(text), [])

    def test_list_numbering_is_skipped(self):
        self.assertEqual([n.value for n in tc.find_numbers("1. Úprava stránok za 120 €")], [120.0])

    def test_rounding_to_shown_places(self):
        src = tc.source_values("náklady 661,07 · kliky +23,5 % · CTR 0.073")
        for text in ("661 €", "661,1 €", "+24 %", "+23 %", "7,3 %"):
            n = tc.find_numbers(text)[0]
            self.assertTrue(tc.number_matches(n, src), text)
        self.assertFalse(tc.number_matches(tc.find_numbers("662 €")[0], src))

    def test_hundredfold_only_for_percent(self):
        # kontrola 20. 11. 2026, nález 3: 12,34 € v zdroji potvrdilo 1 234 € v texte
        src = tc.source_values("Náklady 12,34 €, CTR 0,073")
        self.assertFalse(tc.number_matches(tc.find_numbers("1 234 €")[0], src))
        self.assertFalse(tc.number_matches(tc.find_numbers("1 234 kliknutí")[0], src))
        self.assertTrue(tc.number_matches(tc.find_numbers("7,3 %")[0], src))
        merged = tc.Sources().merge(src)
        self.assertTrue(tc.number_matches(tc.find_numbers("7,3 %")[0], merged))

    def test_hedge_allows_ten_percent(self):
        text = "približne 270 000 ľudí"
        n = tc.find_numbers(text)[0]
        src = tc.source_values("266 970")
        self.assertFalse(tc.number_matches(n, src))
        self.assertTrue(tc.number_matches(n, src, hedged=tc.is_hedged(text, n.start)))


class RsaParse(unittest.TestCase):
    MD = """## 1. Kancelárie
NADPISY (15):
1. Kancelárie na prenájom (22) [KW] [kľúčové slovo] — pin 1
2. Novostav (14) [Značka] [ponechaný] — pin 1
3. Vyžiadajte si ponuku (20) [CTA 2] [nový]

POPISY (4):
1. Pozrite si výmery priestorov na prenájom. (41) [landing page]

CESTY: `kancelarie` (10) / `zilina` (6)

## 2. Záhradná vrata

| # | Nadpis | Znaky | Skupina | Zdroj |
|---|---|---:|---|---|
| 1 | Záhradná vrata | 14 | kw | ponechaný (23 %) |

| # | Popis | Znaky | Zdroj |
|---|---|---:|---|
| 1 | Cenu znáte okamžitě. | 20 | ponechaný |

## 4. PMax — Skupina podkladov 1
NADPISY (5):
1. Nadpis PMax (11) [x]
POPISY (5):
1. Popis PMax (10) [x]
"""

    def test_numbered_table_pins_paths_and_pmax_skip(self):
        # od 1. 12. 2026 sa sekcia PMax nepreskakuje, číta sa ako samostatná reklama typu PMax
        ads = rl.parse_markdown(self.MD)
        self.assertEqual([a.name for a in ads], ["1. Kancelárie", "2. Záhradná vrata", "4. PMax — Skupina podkladov 1"])
        self.assertEqual([a.channel for a in ads], ["rsa", "rsa", "pmax"])
        first = ads[0]
        self.assertEqual([ln.pin for ln in first.of("nadpis")], [1, 1, None])
        self.assertEqual(first.of("nadpis")[2].source, "nový")
        self.assertEqual([ln.text for ln in first.of("cesta")], ["kancelarie", "zilina"])
        self.assertEqual(ads[1].of("popis")[0].source, "ponechaný")
        self.assertEqual(ads[1].of("nadpis")[0].stated, 14)


class RsaTemplate(unittest.TestCase):
    def test_skill_template_with_word_znakov(self):
        # kontrola 20. 11. 2026, nález 4: šablóna skillu „1. [Text] (XX znakov) [Kategória] [Zdroj]“
        md = """## Skupina A
NADPISY (3):
1. Kancelárie na prenájom (22 znakov) [KW] [kľúčové slovo]
2. Novostav (14 znakov) [Značka] [ponechaný]
3. Dohodnite si obhliadku (22 znakov) [CTA] [nový]

POPISY (2):
1. Pozrite si výmery priestorov. (29 znakov) [landing page]
2. Pošlite nám nezáväzný dopyt. (29 znakov) [nový]

CESTY: `kancelarie` (10 znakov) / `zilina` (6 znakov)
"""
        ads = rl.parse_markdown(md)
        self.assertEqual(len(ads), 1)
        self.assertEqual((len(ads[0].of("nadpis")), len(ads[0].of("popis")), len(ads[0].of("cesta"))), (3, 2, 2))
        self.assertEqual(ads[0].of("nadpis")[0].stated, 22)

    def test_subheadings_do_not_split_the_ad(self):
        md = """## 1. Záhradné brány

### Nadpisy

| # | Nadpis | Znaky | Zdroj |
|---|---|---:|---|
| 1 | Záhradné brány | 14 | kw |

### Popisy

| # | Popis | Znaky | Zdroj |
|---|---|---:|---|
| 1 | Cenu poznáte hneď. | 18 | ponechaný |
"""
        ads = rl.parse_markdown(md)
        self.assertEqual(len(ads), 1)
        self.assertEqual((len(ads[0].of("nadpis")), len(ads[0].of("popis"))), (1, 1))
        self.assertEqual(ads[0].name, "1. Záhradné brány")


class RsaRules(unittest.TestCase):
    def ad(self, heads, descs=("Popis jeden pre test.", "Popis dva pre test."), **kw):
        a = rl.Ad("test")
        for h in heads:
            a.add("nadpis", h, **kw)
        for d in descs:
            a.add("popis", d)
        return a

    def test_stated_count_mismatch_is_fail(self):
        # notebookbazar 9/2026: popis uvedený (71), v skutočnosti 73 znakov
        a = self.ad(["A", "B", "C"])
        a.add("popis", "Každý notebook je profesionálne otestovaný a 100 % funkčný. Záruka 1 rok.", stated=71)
        self.assertIn("FAIL", levels(lints(a), "v skutočnosti 73"))

    def test_limits_and_dki_fallback(self):
        a = self.ad(["Toto je nadpis, ktorý je určite dlhší", "{KeyWord:Záhradná vrata}", "C"])
        res = lints(a)
        self.assertIn("FAIL", levels(res, "limit 30"))
        self.assertEqual(rl.g_len("{KeyWord:Záhradná vrata}"), 14)

    def test_numbers_and_claims_need_facts(self):
        a = self.ad(["Od 146 m²", "Záruka 2 roky", "Najlepšie ceny"])
        res = lints(a, facts="Priestor 03 má 146,44 m². Záruka 2 roky na všetko.")
        self.assertIn("WARN", levels(res, "zaokrúhlené z podkladov (146,44)"))
        self.assertEqual(levels(res, "„2“"), [])
        self.assertIn("FAIL", levels(res, "tvrdenie „najlepsie“"))

    def test_kept_line_only_warns(self):
        a = self.ad(["Viac ako 450 recenzií", "B", "C"], source="ponechaný")
        self.assertEqual(levels(lints(a, facts="nič"), "„450“"), ["WARN"])

    def test_new_source_cannot_carry_number(self):
        a = self.ad(["Doprava zadarmo do 24 h", "B", "C"], source="nový")
        self.assertIn("FAIL", levels(lints(a, facts="Doprava zadarmo do 24 h"), "zdroj `nový`"))

    def test_punctuation_symbols_caps_phone(self):
        a = self.ad(["Akcia!", "Super ★ cena", "ZADARMO dnes", "Volajte 0905 123 456"])
        res = lints(a, facts="zadarmo")
        self.assertIn("FAIL", levels(res, "výkričník v nadpise"))
        self.assertIn("FAIL", levels(res, "symbol alebo emoji"))
        self.assertIn("WARN", levels(res, "VEĽKÉ písmená (ZADARMO)"))
        self.assertIn("FAIL", levels(res, "telefónne číslo"))
        self.assertEqual(levels(lints(self.ad(["LEED GOLD", "B", "C"]), acronyms={"LEED", "GOLD"}), "VEĽKÉ"), [])

    def test_duplicates(self):
        res = lints(self.ad(["Sekční záhradná vrata", "Sekcni záhradná vrata", "Sekční záhradná vrata"]))
        self.assertIn("WARN", levels(res, "len diakritikou"))
        self.assertIn("FAIL", levels(res, "rovnaký text ako Nadpis 1"))

    def test_same_word(self):
        self.assertTrue(rl.same_word("Žilina", "Žiliny"))
        self.assertTrue(rl.same_word("kancelárie", "kancelárií"))
        self.assertFalse(rl.same_word("Center", "centre"))     # Novostav: falošné „slovo sa opakuje“

    def test_price_makes_headline_a_different_message(self):
        res = lints(self.ad(["Záhradná vrata", "Záhradná vrata od 15 811 Kč", "Dvoukřídlá vrata"]),
                    facts="od 15 811 Kč")
        self.assertEqual(levels(res, "takmer to isté"), [])

    def test_pins(self):
        a = rl.Ad("p")
        for i in range(15):
            a.add("nadpis", f"Nadpis {chr(65 + i)}", pin=1 if i < 3 else None)
        self.assertEqual(rl.arrangements(a.of("nadpis"), 3), 3 * 12 * 11)
        self.assertEqual(rl.arrangements(a.of("nadpis"), 3, use_pins=False), 15 * 14 * 13)
        a.of("nadpis")[5].pin = 2
        res = lints(a)
        self.assertIn("FAIL", levels(res, "pozícii 1 aj 2"))
        self.assertIn("FAIL", levels(res, "pozícii 2 je pinnutý jediný"))

    def test_keyword_coverage_with_inflection(self):
        res = lints(self.ad(["Kancelárie v srdci Žiliny", "B", "C"]), keywords=["kancelárie žilina"])
        self.assertIn("INFO", levels(res, "kancelárie žilina“ → nadpis 1"))


class ClientText(unittest.TestCase):
    FILE = """# Klient — komentár (Google Ads)

Úvod pre používateľa: čísla z Google Ads API k 9. 11.

---

## Kampane v Google Ads

V októbri sme investovali **661,07 €**, kliky +23 %. Miera prekliku (CTR) 7,3 %.

---

## Interné poznámky (do reportu nevkladať)

- API vrátilo 999 €.
"""

    def test_client_part_skips_intro_and_internal_notes(self):
        part = ctc.client_part(self.FILE, None, False)
        self.assertNotIn("API", part)
        self.assertNotIn("999", part)
        self.assertIn("661,07", part)

    def test_numbers_and_words(self):
        src = tc.source_values("náklady 661,07 · kliky +23,5 % · CTR 7,3 %")
        res = ctc.check(ctc.client_part(self.FILE, None, False), src, set(), None)
        self.assertEqual([r for r in res if r[0] == "FAIL"], [])
        bad = ("Značku Klimaservis hľadá málo ľudí. Omylom sme minuli 700 €. Verdikt PREVERIŤ, kód CONV_DROP. "
               "Dáta cez Google Ads API a skript. Kontakt jan@firma.sk.")
        msgs = " ".join(m for lvl, m in ctc.check(bad, src, set(), None) if lvl == "FAIL")
        for needle in ("„Značku“", "omylom", "„PREVERIŤ“", "CONV_DROP", "(API)", "(skript)", "jan@firma.sk",
                       "„700 €“"):
            self.assertIn(needle, msgs)

    def test_allowed_mentions(self):
        text = ("Návštevy z AI asistentov (chatgpt.com, claude.ai): 9. Návratnosť (ROAS, hodnota nákupov delená "
                "nákladmi) 955 %. Brandová kampaň.")
        res = ctc.check(text, tc.source_values("955"), set(), None)
        self.assertEqual([r for r in res if r[0] in ("FAIL", "WARN")], [])

    def test_unexplained_abbreviation_warns(self):
        res = ctc.check("Remarketing dosiahol CTR 2,92 %.", tc.source_values("2,92"), set(), None)
        self.assertEqual(levels(res, "skratka CTR"), ["WARN"])


if __name__ == "__main__":
    unittest.main()

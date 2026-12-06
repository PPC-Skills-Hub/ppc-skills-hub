"""Regresné testy scripts/rsa_lint.py: odpočet {COUNTDOWN} a bloky PMax / Demand Gen (1. 12. 2026).

Overenie 1. 12. 2026: lint sekciu PMax v súbore Novostav ticho preskočil, tabuľku „Nadpisy (max. 40)“ Demand Gen
Svetloshop nenašiel vôbec a odpočet rátal doslova (48 znakov namiesto 8 + text). Bez API a bez zápisov.
"""

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import rsa_lint as rl  # noqa: E402

TODAY = date(2026, 12, 1)


def lints(ad, facts=None, today=TODAY):
    return rl.check_ad(ad, facts, [], set(), today)


def levels(res, needle):
    return [lvl for lvl, msg in res if needle in msg]


def rsa(heads, descs=("Popis jeden pre test.", "Popis dva pre test."), channel="rsa", **kw):
    a = rl.Ad("test", channel=channel)
    for h in heads:
        a.add("nadpis", h, **kw)
    for d in descs:
        a.add("popis", d)
    return a


class Countdown(unittest.TestCase):
    CD = "Akcia končí o {COUNTDOWN(2026-12-24 23:59:59,5)}"

    def test_length_is_eight(self):
        self.assertEqual(rl.g_len(self.CD), len("Akcia končí o ") + 8)
        self.assertEqual(rl.g_len("{GLOBAL_COUNTDOWN(2026-12-24 23:59:59,5)}"), 8)

    def test_no_fail_for_numbers_or_caps_from_token(self):
        a = rsa([self.CD, "Záhradné brány", "Brány na mieru", "Sekčné brány"], source="nový")
        res = lints(a, facts="záhradné brány")
        self.assertEqual(levels(res, "číslo"), [])
        self.assertEqual(levels(res, "zdroj `nový`"), [])
        self.assertEqual(levels(res, "VEĽKÉ"), [])
        self.assertEqual([lvl for lvl, _ in res if lvl == "FAIL"], [])
        self.assertIn("INFO", levels(res, "od 19. 12. 2026"))

    def test_stated_literal_count_only_warns(self):
        a = rsa(["A", "B", "C", "D"])
        a.add("nadpis", self.CD, stated=len(self.CD))
        self.assertEqual(levels(lints(a), "ráta odpočet doslova"), ["WARN"])

    def test_fail_in_pmax_and_demand_gen(self):
        for ch in ("pmax", "dg"):
            a = rsa([self.CD, "Záhradné brány", "Brány na mieru"], channel=ch)
            self.assertIn("FAIL", levels(lints(a), "odpočet v"), ch)

    def test_past_date_warns(self):
        a = rsa(["Akcia končí o {COUNTDOWN(2026-11-20 23:59:59,5)}", "A", "B", "C"])
        self.assertEqual(levels(lints(a), "v minulosti"), ["WARN"])

    def test_bad_format_pin_and_too_few_plain_headlines(self):
        a = rsa(["Koniec o {COUNTDOWN(2026/12/24 23:59:59,5)}", "Akcia {COUNTDOWN(2026-12-24 23:59:59,x)}", "A"])
        a.of("nadpis")[1].pin = 1
        res = lints(a)
        self.assertIn("FAIL", levels(res, "nemá tvar yyyy-MM-dd"))
        self.assertIn("FAIL", levels(res, "nie je číslo"))
        self.assertIn("WARN", levels(res, "pinnutý nadpis s odpočtom"))
        self.assertIn("WARN", levels(res, "nadpisov bez odpočtu je 1"))

    def test_countdown_not_in_near_duplicates(self):
        a = rsa(["Zľava končí {COUNTDOWN(2026-12-24 23:59:59,5)}", "Zľava na brány", "A", "B"])
        self.assertEqual(levels(lints(a), "takmer to isté"), [])


class PmaxBlock(unittest.TestCase):
    MD = """# Návrh textov

## 1. Search
NADPISY (3):
1. Záhradné brány (14) [KW] [kľúčové slovo]
2. Brány na mieru (14) [KW] [nový]
3. Sekčné brány (12) [KW] [nový]

POPISY (2):
1. Sekčné brány na mieru. (22) [nový]
2. Pozrite si ponuku brán. (23) [nový]

## 2. PMax — Skupina podkladov 1

NADPISY (3): Záhradné brány na mieru (23) · Sekčné záhradné brány (21) ·
Brány slovenskej výroby (23)

DLHÉ NADPISY (2):
1. Sekčné záhradné brány slovenskej výroby vyrobené na mieru vášho otvoru (70)
2. {long}

POPISY (2):
1. Sekčné záhradné brány slovenskej výroby, vyrobené na mieru vášho otvoru. (73)
2. Zateplený panel s PU penou znižuje tepelné straty aj vo vykurovanej záhradi. (75)

NÁZOV FIRMY: `svetloshop` (5)
"""
    LONG = "Záhradné brány na mieru " * 4      # 96 znakov → orezané na 91

    def ads(self):
        long = self.LONG[:91]
        return rl.parse_markdown(self.MD.replace("{long}", f"{long} ({len(long)})"))

    def test_parse_dot_list_long_headlines_and_business_name(self):
        ads = self.ads()
        self.assertEqual([a.channel for a in ads], ["rsa", "pmax"])
        pm = ads[1]
        self.assertEqual([ln.text for ln in pm.of("nadpis")],
                         ["Záhradné brány na mieru", "Sekčné záhradné brány", "Brány slovenskej výroby"])
        self.assertEqual(len(pm.of("dlhy_nadpis")), 2)
        self.assertEqual(pm.of("nazov_firmy")[0].text, "svetloshop")

    def test_long_headline_91_fails(self):
        res = lints(self.ads()[1])
        self.assertIn("FAIL", levels(res, "91 znakov, limit 90"))

    def test_missing_short_description_fails_and_no_short_headline_warns(self):
        res = lints(self.ads()[1])
        self.assertIn("FAIL", levels(res, "žiadny popis do 60 znakov"))
        self.assertIn("WARN", levels(res, "žiadny nadpis do 15 znakov"))
        self.assertEqual(levels(res, "piny"), [])

    def test_short_description_and_headline_pass(self):
        a = rsa(["Brány Svetloshop", "Sekčné záhradné brány", "Brány na mieru"],
                descs=("Brány na mieru.", "Zateplený panel s PU penou znižuje tepelné straty."), channel="pmax")
        res = lints(a)
        self.assertEqual(levels(res, "žiadny popis do 60"), [])
        self.assertEqual(levels(res, "žiadny nadpis do 15"), [])

    def test_rsa_section_untouched(self):
        res = lints(self.ads()[0])
        self.assertEqual(levels(res, "do 60 znakov"), [])


class DemandGenTable(unittest.TestCase):
    MD = """# Svetloshop SK — Demand Gen pre záhradné brány

## 4. Kreatíva

| Nadpisy (max. 40) | | Popisy (max. 90) | |
|---|---:|---|---:|
| Záhradné brány na mieru | 23 | Sekčné záhradné brány slovenskej výroby, vyrobené na mieru. | 59 |
| Sekčné, krídlové aj rolovacie brány | 35 | Zateplený panel s PU penou znižuje tepelné straty. | 50 |
| {h41} | 41 | Bránu s motorom ovládate aj zo smartfónu. | 41 |

Názov firmy `svetloshop`, tlačidlo **Nakúpiť**.
"""

    def test_table_parsed_as_demand_gen_and_41_fails(self):
        h41 = "Záhradné brány slovenskej výroby na mieru"
        self.assertEqual(len(h41), 41)
        ads = rl.parse_markdown(self.MD.replace("{h41}", h41))
        self.assertEqual(len(ads), 1)
        ad = ads[0]
        self.assertEqual(ad.channel, "dg")
        self.assertEqual((len(ad.of("nadpis")), len(ad.of("popis")), len(ad.of("nazov_firmy"))), (3, 3, 1))
        res = lints(ad)
        self.assertIn("FAIL", levels(res, "41 znakov, limit 40"))
        self.assertEqual(levels(res, "35 znakov, limit"), [])        # 35 by v RSA bolo nad 30
        self.assertEqual(levels(res, "Google chce aspoň 3"), [])

    def test_max_40_header_without_title_switches_to_demand_gen(self):
        md = self.MD.replace("# Svetloshop SK — Demand Gen pre záhradné brány", "# Svetloshop SK").replace("{h41}", "Brány")
        self.assertEqual(rl.parse_markdown(md)[0].channel, "dg")

    def test_popisky_table_is_not_ad_text(self):
        md = "## Assety\n\n| Popisky | Znaky |\n|---|---|\n| Doprava zdarma | 14 |\n"
        self.assertEqual(rl.parse_markdown(md), [])


if __name__ == "__main__":
    unittest.main()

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


class UpravyPonuk(unittest.TestCase):
    """Kontrola 10: čo stratégia s úpravou ponuky spraví (pomoc Google Ads, tabuľka úprav podľa stratégie)."""

    @staticmethod
    def row(strategy, modifier, kind="DEVICE", label="MOBILE", scope="kampaň", target=0.0):
        return {"campaign": "K", "strategy": strategy, "scope": scope, "kind": kind, "label": label,
                "modifier": modifier, "target_cpa": target}

    def test_tcpa_zariadenie_meni_ciel(self):
        found, excluded = ad.adjustment_findings([self.row("TARGET_CPA", 1.4, target=10.0)])
        self.assertEqual([f["severity"] for f in found], ["STREDNÉ"])
        self.assertIn("10,00 → 14,00", found[0]["text"])
        self.assertIn("+40 %", found[0]["text"])
        self.assertEqual(excluded, [])

    def test_tcpa_portfolio_bez_sumy(self):
        found, _ = ad.adjustment_findings([self.row("TARGET_CPA", 0.8)])
        self.assertIn("cieľ × 0,80", found[0]["text"])
        self.assertIn("−20 %", found[0]["text"])

    def test_smart_bidding_upravu_nepouzije(self):
        found, _ = ad.adjustment_findings([self.row("MAXIMIZE_CONVERSION_VALUE", 0.8, scope="Skupina A"),
                                           self.row("TARGET_IMPRESSION_SHARE", 1.2)])
        self.assertEqual([f["severity"] for f in found], ["INFO", "INFO"])
        self.assertTrue(any("skupina „Skupina A“" in f["campaign"] for f in found))

    def test_vylucenie_zariadenia_nie_je_nalez(self):
        found, excluded = ad.adjustment_findings([self.row("TARGET_ROAS", 0.0, label="TABLET"),
                                                  self.row("TARGET_CPA", 0.0, label="CONNECTED_TV")])
        self.assertEqual(found, [])
        self.assertEqual(excluded, ["K: TV", "K: tablet"])

    def test_vylucenie_na_kampani_sa_za_skupiny_neopakuje(self):
        _, excluded = ad.adjustment_findings([self.row("TARGET_ROAS", 0.0, label="TABLET"),
                                              self.row("TARGET_ROAS", 0.0, label="TABLET", scope="Skupina A"),
                                              self.row("TARGET_ROAS", 0.0, label="MOBILE", scope="Skupina A")])
        self.assertEqual(excluded, ["K, skupina „Skupina A“: mobil", "K: tablet"])

    def test_poloha_a_cas_sa_zlucia_na_kampan(self):
        found, _ = ad.adjustment_findings([self.row("TARGET_CPA", 1.2, kind="LOCATION", label="UNSPECIFIED"),
                                           self.row("TARGET_CPA", 0.7, kind="LOCATION", label="UNSPECIFIED"),
                                           self.row("TARGET_ROAS", 1.1, kind="AD_SCHEDULE", label="UNSPECIFIED")])
        self.assertEqual(len(found), 2)
        self.assertTrue(any("2 úprav ponuky pre poloha" in f["text"] and "−30 % až +20 %" in f["text"] for f in found))

    def test_rucna_cpc_max_kliknutia_a_bez_upravy_bez_nalezu(self):
        rows = [self.row("MANUAL_CPC", 0.5), self.row("TARGET_SPEND", 1.3), self.row("TARGET_ROAS", None),
                self.row("TARGET_ROAS", 1.0), self.row("MANUAL_CPC", 0.0)]
        self.assertEqual(ad.adjustment_findings(rows), ([], []))


if __name__ == "__main__":
    unittest.main()


def _action(name, type_="WEBPAGE", category="CONTACT", primary=True, duration=60):
    return {"name": name, "type": type_, "category": category, "primary": primary, "duration": duration}


ON = {"reporting": True, "conversion_reporting": True}
OFF = {"reporting": False, "conversion_reporting": True}


class MeranieHovorov(unittest.TestCase):
    def test_vypnute_prehlady_pri_telefone_v_reklame(self):
        found = ad.call_findings(OFF, [_action("Hovory z reklám", "AD_CALL", "PHONE_CALL_LEAD")],
                                 ["USE_ACCOUNT_LEVEL_CALL_CONVERSION_ACTION"])
        self.assertEqual([f["severity"] for f in found], ["VYSOKÉ"])

    def test_len_klik_na_cislo_primarny_je_nalez(self):
        found = ad.call_findings(ON, [_action("Hovory z reklám", "AD_CALL", "PHONE_CALL_LEAD"),
                                      _action("Kliknutie na telefónne číslo")], ["UNSPECIFIED"])
        self.assertEqual([(f["severity"], f["scope"]) for f in found], [("STREDNÉ", "klik na číslo")])

    def test_sekundarny_klik_je_len_info(self):
        found = ad.call_findings(ON, [_action("Calls from ads", "AD_CALL", "PHONE_CALL_LEAD"),
                                      _action("Klik na tel", primary=False)], [])
        self.assertEqual([f["severity"] for f in found], ["INFO"])

    def test_hovory_z_webu_alebo_upload_nalez_nerobia(self):
        for real in (_action("Hovory z webu", "WEBSITE_CALL", "PHONE_CALL_LEAD"),
                     _action("CallTrack", "UPLOAD_CLICKS", "PHONE_CALL_LEAD")):
            self.assertEqual(ad.call_findings(ON, [_action("Klik na telefón"), real], []), [])

    def test_telefon_v_reklame_bez_konverzie_hovoru(self):
        found = ad.call_findings(ON, [], ["UNSPECIFIED"])
        self.assertEqual([f["scope"] for f in found], ["telefón v reklame"])
        found = ad.call_findings({"reporting": True, "conversion_reporting": False},
                                 [_action("Hovory z reklám", "AD_CALL", "PHONE_CALL_LEAD")],
                                 ["USE_ACCOUNT_LEVEL_CALL_CONVERSION_ACTION", "DISABLED"])
        self.assertIn("2 z 2", found[0]["text"])

    def test_nazov_hotel_nie_je_telefon(self):
        self.assertFalse(ad.is_phone_action(_action("Rezervácia hotela", category="BOOK_APPOINTMENT")))
        self.assertTrue(ad.is_phone_action(_action("Tel. kontakt")))
        self.assertEqual(ad.call_findings(OFF, [_action("Formulár", category="SUBMIT_LEAD_FORM")], []), [])


def _camp(strategy, *actions):
    return {"name": "kampaň", "strategy": strategy,
            "actions": [{"name": n, "category": cat, "conv": c, "value": v} for n, cat, c, v in actions]}


class BiddingNaPocet(unittest.TestCase):
    def test_formular_a_mapy_rovnaka_vaha(self):
        # príklad z podnetu: formulár 100 €, klik na Mapy 1 €, kampaň na Max. konverzie
        found = ad.count_bidding_findings([_camp("MAXIMIZE_CONVERSIONS", ("Formulár", "SUBMIT_LEAD_FORM", 4, 400),
                                                 ("Mapy", "GET_DIRECTIONS", 12, 12))])
        self.assertEqual(len(found), 1)
        self.assertIn("75 % konverzií", found[0]["text"])
        self.assertIn("audit 7.1", found[0]["text"])          # mäkká akcia → vyradiť

    def test_dva_dopyty_odkaz_na_vyber_strategie(self):
        found = ad.count_bidding_findings([_camp("TARGET_CPA", ("Ponuka", "REQUEST_QUOTE", 5, 1000),
                                                 ("Telefonát", "PHONE_CALL_LEAD", 5, 50))])
        self.assertIn("Max. hodnotu", found[0]["text"])

    def test_bez_nalezu(self):
        cases = [
            _camp("MAXIMIZE_CONVERSION_VALUE", ("Formulár", "SUBMIT_LEAD_FORM", 4, 400), ("Mapy", "GET_DIRECTIONS", 12, 12)),
            _camp("MAXIMIZE_CONVERSIONS", ("Nákup", "PURCHASE", 30, 9000)),                       # jedna akcia
            _camp("MAXIMIZE_CONVERSIONS", ("Formulár", "SUBMIT_LEAD_FORM", 6, 0), ("Telefón", "PHONE_CALL_LEAD", 6, 0)),
            _camp("MAXIMIZE_CONVERSIONS", ("Formulár", "SUBMIT_LEAD_FORM", 2, 200), ("Mapy", "GET_DIRECTIONS", 2, 2)),  # málo
            _camp("MAXIMIZE_CONVERSIONS", ("Formulár", "SUBMIT_LEAD_FORM", 20, 2000), ("Mapy", "GET_DIRECTIONS", 2, 2)),  # 9 %
            _camp("MAXIMIZE_CONVERSIONS", ("Ponuka", "REQUEST_QUOTE", 5, 500), ("Telefonát", "PHONE_CALL_LEAD", 5, 300)),  # < 5×
        ]
        self.assertEqual(ad.count_bidding_findings(cases), [])


class VynimkaHovorov(unittest.TestCase):
    def test_vynimka_z_briefu(self):
        md = "## Tracking\n- **Meranie hovorov:** nedá sa nastaviť: web bez GTM; náhrada: výpis z ústredne mesačne\n"
        self.assertTrue(ad.brief_call_exception(md).startswith("nedá sa"))
        found = ad.apply_call_exception([{"severity": "VYSOKÉ", "scope": "účet", "text": "x"}], ad.brief_call_exception(md))
        self.assertEqual(found[0]["severity"], "INFO")
        self.assertIn("výnimka z briefu", found[0]["text"])

    def test_sablona_ani_merane_hovory_nie_su_vynimka(self):
        self.assertEqual(ad.brief_call_exception("- **Meranie hovorov:** [hovory z reklám od X s / nedá sa nastaviť: <dôvod>]"), "")
        self.assertEqual(ad.brief_call_exception("- **Meranie hovorov:** hovory z reklám od 60 s"), "")
        self.assertEqual(ad.brief_call_exception("bez riadku"), "")


class KonspiracneWeby(unittest.TestCase):
    REF = sorted(ad.DISINFO_REFERENCE)

    def test_display_na_sk_bez_zoznamu_je_nalez(self):
        found = ad.disinfo_findings([{"name": "d_aware", "channel": "DISPLAY", "countries": ["SK"]}], set(), {})
        self.assertEqual([f["severity"] for f in found], ["VYSOKÉ"])

    def test_zoznam_na_ucte_alebo_pri_kampani_staci(self):
        camps = [{"name": "dg", "channel": "DEMAND_GEN", "countries": ["CZ"]},
                 {"name": "pmax", "channel": "PERFORMANCE_MAX", "countries": ["SK"]}]
        self.assertEqual(ad.disinfo_findings(camps, set(self.REF), {}), [])
        self.assertEqual(ad.disinfo_findings(camps, set(), {"dg": set(self.REF), "pmax": set(self.REF[:6])}), [])
        self.assertEqual(len(ad.disinfo_findings(camps, set(self.REF[:5]), {})), 2)    # pod prahom 6

    def test_iny_trh_a_video_nie_su_nalez(self):
        camps = [{"name": "hu", "channel": "DISPLAY", "countries": ["HU"]},
                 {"name": "v", "channel": "VIDEO", "countries": ["SK"]},
                 {"name": "s", "channel": "SEARCH", "countries": ["SK"]}]
        self.assertEqual(ad.disinfo_findings(camps, set(), {}), [])

    def test_normalizacia_domeny(self):
        self.assertEqual(ad.norm_domain("https://www.Hlavnespravy.sk/clanok/1"), "hlavnespravy.sk")
        self.assertEqual(ad.norm_domain("voiceofeurope.com/cs/"), "voiceofeurope.com")

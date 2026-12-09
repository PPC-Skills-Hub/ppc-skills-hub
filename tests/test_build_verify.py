"""Regresné testy k scripts/build_verify.py (porovnanie plánu so stavom kampane, bez API).

    .venv/bin/python -m unittest discover -s tests -v
"""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import build_verify as bv  # noqa: E402

PLAN = {
    "customer_id": "1",
    "campaign": {"name": "s_lead_maxclicks_sk_okna", "status": "PAUSED", "budget": 30, "bidding": "TARGET_SPEND",
                 "cpc_ceiling": 1.5, "networks": {"google_search": True, "search_partners": False, "display": False},
                 "geo_type": "PRESENCE", "locations": ["21336"], "ai_max": False,
                 "conversion_goals": ["SUBMIT_LEAD_FORM/WEBSITE"], "shared_sets": ["Univerzálne negatíva SK"],
                 "negatives": [["praca", "PHRASE"]]},
    "ad_groups": [{"name": "okna", "keywords": [["plastové okná bratislava", "PHRASE"],
                                               ["plastové okná bratislava", "EXACT", 1.5]],
                   "ads": [{"headlines": [{"text": "Plastové okná Bratislava", "pin": "HEADLINE_1"}, "Montáž do 14 dní"],
                            "descriptions": ["Okná na mieru s montážou."], "final_url": "https://x.sk/okna",
                            "path1": "okna", "path2": ""}]}],
    "assets": {"callouts": ["Záruka 10 rokov"]},
}


def state_from(plan):
    """Stav účtu, ktorý presne zodpovedá plánu (tvar ako z fetch_state)."""
    s = copy.deepcopy(plan)
    s["campaign"].update({"target_cpa": None, "target_roas": None})
    for g in s["ad_groups"]:
        g.setdefault("status", "ENABLED")
        g.setdefault("negatives", [])
        g["keywords"] = [k if len(k) > 2 else k + [None] for k in g["keywords"]]
    return s


class Compare(unittest.TestCase):
    def test_typo_in_plan_key_is_not_silent_ok(self):
        # Kontrola 2. 12. 2026: „search_parnters: false“ prešlo aj pri zapnutých partneroch.
        plan = copy.deepcopy(PLAN)
        plan["campaign"]["networks"] = {"google_search": True, "search_parnters": False, "display": False}
        state = state_from(PLAN)
        state["campaign"]["networks"]["search_partners"] = True
        rep = bv.compare(plan, state)
        self.assertFalse(rep.ok)
        self.assertIn("search_parnters", rep.markdown())

    def test_unknown_keys_fail_and_underscore_note_is_allowed(self):
        plan = copy.deepcopy(PLAN)
        plan["campaign"]["_poznamka"] = "schválené 2. 12."
        self.assertTrue(bv.compare(plan, state_from(PLAN)).ok)
        plan["campaign"]["budjet"] = 30
        plan["ad_groups"][0]["keyword"] = []
        text = bv.compare(plan, state_from(PLAN)).markdown()
        self.assertIn("budjet", text)
        self.assertIn("„keyword“", text)

    def test_same_headlines_different_urls_pair_by_url(self):
        # Dve reklamy s rovnakými nadpismi a inou URL, v účte v opačnom poradí: zostava je rovnaká, nie rozdiel.
        plan = copy.deepcopy(PLAN)
        first = plan["ad_groups"][0]["ads"][0]
        second = dict(copy.deepcopy(first), final_url="https://x.sk/okna-akcia", path1="akcia")
        plan["ad_groups"][0]["ads"] = [first, second]
        state = state_from(plan)
        state["ad_groups"][0]["ads"].reverse()
        rep = bv.compare(plan, state)
        self.assertTrue(rep.ok, rep.markdown())
        # Skutočný rozdiel v URL sa naďalej chytí.
        state["ad_groups"][0]["ads"][0]["final_url"] = "https://x.sk/ine"
        self.assertFalse(bv.compare(plan, state).ok)

    def test_paused_inside_fails_even_when_plan_has_no_status(self):
        # Plán stav skupiny, slov ani reklám neuvádza; pozastavené vnútro by po zapnutí kampane nebežalo.
        plan = copy.deepcopy(PLAN)
        plan["ad_groups"][0].pop("status", None)
        s = state_from(plan)
        s["ad_groups"][0]["status"] = "ENABLED"
        self.assertTrue(bv.compare(plan, s).ok)
        s["ad_groups"][0]["_paused_keywords"] = [["plastové okná bratislava", "PHRASE"]]
        s["ad_groups"][0]["_paused_ads"] = 1
        r = bv.compare(plan, s)
        self.assertFalse(r.ok)
        self.assertIn("Pozastavené slová", r.markdown())
        self.assertIn("Pozastavené reklamy", r.markdown())
        s = state_from(plan)
        s["ad_groups"][0]["status"] = "PAUSED"
        r = bv.compare(plan, s)
        self.assertFalse(r.ok)
        self.assertIn("plán stav neuvádza", r.markdown())
        # Zámer: skupina pozastavená v pláne, alebo výslovné allow_paused.
        plan["ad_groups"][0]["status"] = "PAUSED"
        s["ad_groups"][0]["_paused_keywords"] = [["x", "EXACT"]]
        self.assertTrue(bv.compare(plan, s).ok)
        plan["ad_groups"][0].pop("status")
        plan["ad_groups"][0]["allow_paused"] = True
        self.assertTrue(bv.compare(plan, s).ok)

    def test_exact_match_passes(self):
        rep = bv.compare(PLAN, state_from(PLAN))
        self.assertTrue(rep.ok, rep.markdown())

    def test_keyword_case_and_spaces_ignored(self):
        s = state_from(PLAN)
        s["ad_groups"][0]["keywords"][0][0] = "Plastové  okná Bratislava"
        self.assertTrue(bv.compare(PLAN, s).ok)

    def test_headline_typo_and_pin(self):
        # Text reklamy sa porovnáva presne vrátane pinu: preklep alebo chýbajúci pin je rozdiel.
        s = state_from(PLAN)
        s["ad_groups"][0]["ads"][0]["headlines"][0] = "Plastové okná Bratislava"        # bez pinu
        s["ad_groups"][0]["ads"][0]["headlines"][1] = "Montáž do 14 dni"                 # bez dĺžňa
        rep = bv.compare(PLAN, s)
        self.assertFalse(rep.ok)
        bad = [r for r in rep.rows if not r[2]]
        self.assertEqual(len(bad), 1)
        self.assertIn("HEADLINE_1", bad[0][3])

    def test_match_type_bid_and_extra_keyword(self):
        s = state_from(PLAN)
        kws = s["ad_groups"][0]["keywords"]
        kws[1][2] = 2.0                                     # iná ponuka na presnej zhode
        kws.append(["okná", "BROAD", None])                 # slovo navyše
        rep = bv.compare(PLAN, s)
        items = {r[1] for r in rep.rows if not r[2]}
        self.assertIn("Slová", items)
        self.assertTrue(any(i.startswith("ponuka") for i in items))

    def test_settings(self):
        s = state_from(PLAN)
        s["campaign"]["networks"]["search_partners"] = True
        s["campaign"]["ai_max"] = True
        s["campaign"]["budget"] = 30.004                     # zaokrúhlenie mikier nie je rozdiel
        s["campaign"]["conversion_goals"] = ["SUBMIT_LEAD_FORM/WEBSITE", "PAGE_VIEW/WEBSITE"]
        bad = {r[1] for r in bv.compare(PLAN, s).rows if not r[2]}
        self.assertEqual(bad, {"Sieť search_partners", "AI Max", "Ciele konverzií"})

    def test_string_false_is_not_ok(self):
        # Kontrola 3. 12. 2026: "false" v úvodzovkách bool() vyhodnotí ako zapnuté a pri zapnutých
        # partneroch kontrola prešla. Hodnota musí byť logická, inak nezhoda aj pri zhodnom stave.
        plan = copy.deepcopy(PLAN)
        plan["campaign"]["networks"]["search_partners"] = "false"
        plan["campaign"]["ai_max"] = "false"
        for partners in (True, False):
            s = state_from(PLAN)
            s["campaign"]["networks"]["search_partners"] = partners
            bad = {r[1] for r in bv.compare(plan, s).rows if not r[2]}
            self.assertEqual(bad, {"Sieť search_partners", "AI Max"})

    def test_missing_campaign_and_group(self):
        self.assertFalse(bv.compare(PLAN, None).ok)
        s = state_from(PLAN)
        s["ad_groups"][0]["name"] = "ine"
        bad = {(r[0], r[1]) for r in bv.compare(PLAN, s).rows if not r[2]}
        self.assertEqual(bad, {("Skupina okna", "skupina"), ("Skupina ine", "skupina navyše")})

    def test_unlisted_sections_not_checked(self):
        # Plán prvej etapy bez assetov a bez skupín: assety a skupiny v účte sa nekontrolujú.
        plan = {"customer_id": "1", "campaign": {"name": "x", "status": "PAUSED"}}
        s = state_from(PLAN)
        s["campaign"]["name"] = "x"
        self.assertTrue(bv.compare(plan, s).ok)

    def test_paused_inside_found_without_ad_groups_section(self):
        # Plán bez sekcie ad_groups: pozastavená skupina, slovo a reklama sú nezhoda aj tak.
        plan = {"customer_id": "1", "campaign": {"name": "x", "status": "PAUSED"}}
        s = state_from(PLAN)
        s["campaign"]["name"] = "x"
        s["ad_groups"][0]["status"] = "PAUSED"
        bad = {(r[0], r[1]) for r in bv.compare(plan, s).rows if not r[2]}
        self.assertEqual(bad, {("Skupina okna", "Stav")})
        s["ad_groups"][0].update({"status": "ENABLED", "_paused_keywords": [("okná", "PHRASE")], "_paused_ads": 1})
        bad = {(r[0], r[1]) for r in bv.compare(plan, s).rows if not r[2]}
        self.assertEqual(bad, {("Skupina okna", "Pozastavené slová"), ("Skupina okna", "Pozastavené reklamy")})
        # Výslovná výnimka v pláne platí ďalej.
        s["ad_groups"][0]["status"] = "PAUSED"
        plan["ad_groups"] = [{"name": "okna", "allow_paused": True}]
        self.assertTrue(bv.compare(plan, s).ok)


if __name__ == "__main__":
    unittest.main()

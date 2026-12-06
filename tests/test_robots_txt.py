"""Regresné testy robots.txt podľa pravidiel Googlu (scripts/robots_txt.py) a nálezu ROBOTS_BLOCK v dennej kontrole.

Prípad, ktorý ich vyvolal: blokovanie AI robotov
cez `User-agent: *` + `Disallow: /` zablokovalo aj Google a kliky Shoppingu klesli na 13 % na štyri dni. Bez siete:
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import daily_check as dc  # noqa: E402
import robots_txt as rt  # noqa: E402

AI_BLOCK = """# blokovanie AI robotov
User-agent: GPTBot
User-agent: CCBot
Disallow: /

User-agent: *
Disallow: /
"""

AI_BLOCK_FIXED = AI_BLOCK + """
User-agent: Googlebot
User-agent: Storebot-Google
Allow: /
"""


def allowed(text, url, agent):
    return rt.check(text, url, (agent,))[agent]["allowed"]


class RobotsRules(unittest.TestCase):
    def test_ai_block_blocks_google_without_own_section(self):
        self.assertFalse(allowed(AI_BLOCK, "https://shop.sk/p1", "Googlebot"))
        self.assertFalse(allowed(AI_BLOCK, "https://shop.sk/p1", "Storebot-Google"))

    def test_own_section_fixes_it(self):
        self.assertTrue(allowed(AI_BLOCK_FIXED, "https://shop.sk/p1", "Googlebot"))
        self.assertTrue(allowed(AI_BLOCK_FIXED, "https://shop.sk/p1", "Storebot-Google"))

    def test_adsbot_ignores_star(self):
        self.assertTrue(allowed(AI_BLOCK, "https://shop.sk/p1", "AdsBot-Google"))
        self.assertFalse(allowed("User-agent: AdsBot-Google\nDisallow: /\n", "https://shop.sk/p1", "AdsBot-Google"))

    def test_longest_rule_wins_not_first(self):
        text = "User-agent: *\nDisallow: /\nAllow: /produkty/\n"
        self.assertTrue(allowed(text, "https://shop.sk/produkty/reflektor", "Googlebot"))
        self.assertFalse(allowed(text, "https://shop.sk/kosik", "Googlebot"))

    def test_allow_wins_tie(self):
        text = "User-agent: *\nDisallow: /p\nAllow: /p\n"
        self.assertTrue(allowed(text, "https://shop.sk/p1", "Googlebot"))

    def test_wildcards_and_query(self):
        text = "User-agent: *\nDisallow: /*?filter=\nDisallow: /*.pdf$\n"
        self.assertFalse(allowed(text, "https://shop.sk/kategoria?filter=farba", "Googlebot"))
        self.assertTrue(allowed(text, "https://shop.sk/kategoria", "Googlebot"))
        self.assertFalse(allowed(text, "https://shop.sk/navod.pdf", "Googlebot"))
        self.assertTrue(allowed(text, "https://shop.sk/navod.pdf?v=2", "Googlebot"))

    def test_empty_disallow_and_case(self):
        text = "user-agent: GOOGLEBOT\ndisallow:\n\nUser-agent: *\nDisallow: /\n"
        self.assertTrue(allowed(text, "https://shop.sk/p1", "Googlebot"))

    def test_groups_with_same_agent_merge(self):
        text = "User-agent: Googlebot\nDisallow: /a\n\nUser-agent: Googlebot\nDisallow: /b\n"
        self.assertFalse(allowed(text, "https://shop.sk/a1", "Googlebot"))
        self.assertFalse(allowed(text, "https://shop.sk/b1", "Googlebot"))

    def test_sitemap_does_not_split_group(self):
        text = "User-agent: Googlebot\nSitemap: https://shop.sk/s.xml\nUser-agent: Storebot-Google\nDisallow: /x\n"
        self.assertFalse(allowed(text, "https://shop.sk/x", "Googlebot"))


class RobotsAlerts(unittest.TestCase):
    URLS = [{"url": "https://shop.sk/p1", "clicks": 80, "shopping": True},
            {"url": "https://shop.sk/kategoria", "clicks": 20, "shopping": False}]

    def test_ai_block_is_critical(self):
        alerts = dc.robots_alerts(self.URLS, {"https://shop.sk": ("ok", AI_BLOCK, "")})
        kinds = {(a.kind, a.severity, a.short) for a in alerts}
        self.assertIn(("ROBOTS_BLOCK", "KRITICKÉ", "robots.txt blokuje Googlebot"), kinds)
        self.assertIn(("ROBOTS_BLOCK", "VYSOKÉ", "robots.txt blokuje Storebot-Google"), kinds)
        self.assertNotIn("robots.txt blokuje AdsBot-Google", {a.short for a in alerts})
        google = next(a for a in alerts if a.short.endswith("Googlebot"))
        self.assertIn("100 % klikov", google.message)

    def test_clean_and_404(self):
        self.assertEqual(dc.robots_alerts(self.URLS, {"https://shop.sk": ("ok", AI_BLOCK_FIXED, "")}), [])
        self.assertEqual(dc.robots_alerts(self.URLS, {"https://shop.sk": ("none", "", "HTTP 404")}), [])

    def test_storebot_only_on_shopping_pages(self):
        text = "User-agent: Storebot-Google\nDisallow: /kategoria\n"
        self.assertEqual(dc.robots_alerts(self.URLS, {"https://shop.sk": ("ok", text, "")}), [])

    def test_unreachable(self):
        alerts = dc.robots_alerts(self.URLS, {"https://shop.sk": ("unreachable", None, "HTTP 503")})
        self.assertEqual([(a.kind, a.severity) for a in alerts], [("ROBOTS_UNREACHABLE", "STREDNÉ")])

    def test_no_urls(self):
        self.assertEqual(dc.robots_alerts([], {}), [])


if __name__ == "__main__":
    unittest.main()

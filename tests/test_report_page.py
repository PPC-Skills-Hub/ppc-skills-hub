"""Stránka mesačného reportu: oddelenie interného textu, súčty a poistky (bez API)."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import report_page as rp  # noqa: E402
import report_page_template as tpl  # noqa: E402
from client_text_check import client_part  # noqa: E402

START, END = date(2026, 11, 1), date(2026, 11, 30)


def metrics(cost, value=0.0, conv=0.0, clicks=100):
    return {"cost": cost, "clicks": clicks, "impressions": 1000, "conv": conv, "value": value}


def sample(has_value=True):
    camp = lambda n, brand, m, p: {**m, "id": n, "name": n, "channel": "SEARCH", "brand": brand, "prev": p}
    return {"client": "x", "name": "Účet", "currency": "EUR", "run": "2026-12-15", "has_value": has_value, "notes": [],
            "periods": {"M": ["2026-11-01", "2026-11-30"]},
            "months": {"2026-10-01": metrics(80, 300), "2026-11-01": metrics(100, 500)},
            "sums": {"M": metrics(100, 500, 5), "P": metrics(80, 300, 4), "Y": metrics(0)},
            "mix": {"Nákup": {"category": "PURCHASE", "months": {"main": 5, "prev": 4}}},
            "campaigns": [camp("s_conv_sk_okna", False, metrics(90, 200, 2), metrics(70, 100, 1)),
                          camp("s_conv_sk_brand", True, metrics(10, 300, 3), metrics(10, 200, 3))],
            "ga4": {"channels": {"Paid Search": {"sessions": 50, "orders": 3, "revenue": 246.0},
                                 "Direct": {"sessions": 9, "orders": 1, "revenue": 50.0}},
                    "ads": {"sessions": 50, "orders": 3, "revenue": 246.0}}, "reach": None, "text": ""}


class Comment(unittest.TestCase):
    MD = ("# X\n\nÚvod pre kolegu TAJNE1\n\n---\n\n## Kampane v Google Ads\n\nHlavný text.\n\n### Čo sme v novembri urobili\n\n"
          "- **6. 11.** zmena\n\n### Ďalšie kroky v decembri\n\n- krok\n\n---\n\n## Interné poznámky (nevkladať)\n\nTAJNE2\n")

    def test_internal_text_never_reaches_page(self):
        page = rp.build(sample(), client_part(self.MD, None, False), {})
        self.assertNotIn("TAJNE", page)
        self.assertIn("Hlavný text.", page)

    def test_sections_are_split(self):
        main, done, nxt = rp.split_comment(client_part(self.MD, None, False))
        self.assertEqual(main, "Hlavný text.")
        self.assertIn("6. 11.", done)
        self.assertIn("krok", nxt)
        self.assertNotIn("krok", done)

    def test_markdown_is_escaped_and_bullets_continue(self):
        out = rp.md_html("<script>zle</script>\n\n- prvá\n  pokračuje\n- **druhá**")
        self.assertNotIn("<script>", out)
        self.assertIn("<li>prvá pokračuje</li><li><strong>druhá</strong></li>", out)

    def test_text_and_list_without_blank_line(self):
        self.assertEqual(rp.md_html("Úvod:\n- a\n- b"), "<p>Úvod:</p>\n<ul><li>a</li><li>b</li></ul>")

    def test_open_marks_are_highlighted(self):
        self.assertIn("<mark>[overiť: termín]</mark>", rp.md_html("text [overiť: termín]"))


class Store(unittest.TestCase):
    CSV = ("Dátum;Suma;Vrátené;Stav;Zdroj\n3.11.2026;1 230,00 €;123,00;vybavená;google / cpc\n"
           "2026-11-05;500,00;;stornovaná;google / cpc\n6.11.2026;100,00;;vybavená;facebook / cpc\n"
           "1.12.2026;999,00;;vybavená;google / cpc\nneviem;5,00;;vybavená;google / cpc\n")

    def test_net_revenue(self):
        s = rp.store_summary(self.CSV, START, END, 1.23)
        self.assertEqual((s["orders"], s["cancelled"], s["bad_dates"]), (1, 1, 1))
        self.assertAlmostEqual(s["net"], 1107.0)

    def test_net_of_vat_is_converted_or_refused(self):
        text = "Dátum,Suma bez DPH\n2026-11-03,100.00\n"
        self.assertAlmostEqual(rp.store_summary(text, START, END, 1.23)["net"], 123.0)
        with self.assertRaises(ValueError):
            rp.store_summary(text, START, END, None)

    def test_money(self):
        for raw, want in (("1.234,50", 1234.5), ("1,234.50", 1234.5), ("1 234,50 €", 1234.5), ("", 0.0)):
            self.assertAlmostEqual(rp.parse_money(raw), want)
        with self.assertRaises(ValueError):
            rp.parse_money("neznáma")

    def test_without_source_is_not_called_ads(self):
        s = rp.store_summary("Dátum,Suma\n2026-11-03,100\n", START, END, None)
        page = rp.build(sample(), "", {}, store=s)
        self.assertIn("E-shop spolu, všetky zdroje", page)


    def test_empty_source_column_means_whole_shop(self):
        s = rp.store_summary("Dátum,Suma,Zdroj\n2026-11-03,100,\n", START, END, None)
        self.assertEqual((s["orders"], s["net"], s["has_source"], s["no_source"]), (1, 100.0, False, 0))
        self.assertIn("E-shop spolu, všetky zdroje", rp.build(sample(), "", {}, store=s))

    def test_partly_filled_source_names_the_rest(self):
        s = rp.store_summary("Dátum,Suma,Vrátené,Stav,Zdroj\n2026-11-03,100,,,google / cpc\n2026-11-04,50,10,,\n"
                             "2026-11-05,70,,stornovaná,\n2026-11-06,30,,,facebook\n", START, END, None)
        self.assertEqual((s["orders"], s["net"], s["no_source"], s["no_source_net"]), (1, 100.0, 1, 40.0))
        page = rp.build(sample(), "", {}, store=s)
        self.assertIn("bez uvedeného zdroja", page)
        self.assertIn("1 obj., 40", page.replace("\u00a0", " "))


class Leads(unittest.TestCase):
    def test_counts(self):
        text = ("Dátum,Označenie,Zdroj,Typ,Relevantnosť\n4.11.2026,Jana Tajná,vyhľadávanie Google,domácnosť,nerelevantný\n"
                "5.11.2026,x,Google reklama,firma,relevantný\n16.11.2026,x,,firma,nerelevantný\n29.10.2026,x,,firma,relevantný\n")
        s = rp.leads_summary(text, START, END)
        self.assertEqual((s["total"], s["good"], s["firms"], s["good_firms"], s["ads"], s["no_source"]), (3, 1, 2, 1, 1, 1))
        self.assertNotIn("Tajná", str(s))


class Page(unittest.TestCase):
    def test_brand_is_separate_and_ratio_from_sums(self):
        text = rp.visible_text(tpl.campaigns(sample(), {}, "€"))
        self.assertIn("Spolu bez brandu", text)
        self.assertIn("222 %", text)           # 200 / 90, nie priemer pomerov

    def test_vat_column(self):
        text = rp.visible_text(rp.build(sample(), "", {}, vat=1.23))
        self.assertIn("200 €", text)           # 246 / 1,23

    def test_self_contained(self):
        page = rp.build(sample(), "text", {})
        self.assertNotRegex(page, r"(src|href)=['\"]https?:|url\(https?:")

    def test_campaign_label_hides_internal_name(self):
        c = {"name": "s_conv_troas360_sk_zahradne-brany", "channel": "SEARCH"}
        self.assertEqual(rp.campaign_label(c, {}), "Zahradne brany – vyhľadávanie")
        self.assertEqual(rp.campaign_label(c, {"campaigns": [["zahradne", "Záhradné brány"]]}), "Záhradné brány")

    def test_delta(self):
        self.assertEqual([rp.delta(110, 100), rp.delta(100.1, 100), rp.delta(900, 100), rp.delta(1, 0)],
                         ["+10 %", "0 %", "viac než 5×", None])

    def test_axis_fits_forints(self):
        self.assertEqual([rp.axis_num(7.5e6), rp.axis_num(750000), rp.axis_num(1e6)], ["7,5 mil.", "750 000", "1 mil."])


class LeadGen(unittest.TestCase):
    LEADS = {"total": 5, "good": 3, "firms": 2, "good_firms": 1, "ads": 0, "no_source": 2, "bad_dates": 0,
             "types": {"domácnosť": {"good": 2, "other": 1}, "firma": {"good": 1, "other": 1}}}

    def test_leads_replace_conversions_tile(self):
        text = rp.visible_text(tpl.kpis(sample(has_value=False), None, "€", self.LEADS))
        self.assertIn("relevantné od firiem 1", text)
        self.assertNotIn("Konverzie", text)
        self.assertIn("Konverzie", rp.visible_text(tpl.kpis(sample(has_value=False), None, "€")))

    def test_who_asked_puts_firms_first(self):
        text = rp.visible_text(tpl.who_asked(self.LEADS))
        self.assertLess(text.index("Firmy"), text.index("Domácnosti"))
        self.assertEqual(tpl.who_asked(None), "")

    def test_types_are_counted(self):
        text = "Dátum,Typ,Relevantnosť\n4.11.2026,Firma,relevantný\n5.11.2026,firma,spam\n6.11.2026,,relevantný\n"
        self.assertEqual(rp.leads_summary(text, START, END)["types"],
                         {"firma": {"good": 1, "other": 1}, "neuvedené": {"good": 1, "other": 0}})

    def test_terms_merge_diacritics(self):
        got = rp.merge_terms([("solarne panely", 39, 44.0), ("solárne panely", 10, 10.0), ("fve", 4, 8.0)])
        self.assertEqual([(t["term"], t["clicks"], t["cost"]) for t in got], [("solárne panely", 49, 54.0), ("fve", 4, 8.0)])


class Template(unittest.TestCase):
    CFG = {"campaigns": [["okna", "Okná – vyhľadávanie"], ["brand", "Brand (X)"]]}

    def page(self, text="", **kw):
        return rp.build(kw.pop("data", sample()), text, self.CFG, **kw)

    def test_one_look_for_all_clients(self):
        css = lambda p: p[p.index("<style>"):p.index("</style>")].split("@page")[0]
        a, b = rp.build(sample(), "", {"title": "A"}), rp.build(sample(has_value=False), "", {"title": "B"})
        self.assertEqual(css(a), css(b))

    def test_pdf_button(self):
        self.assertIn("data-file='x.pdf' hidden", self.page(pdf_name="x.pdf"))
        linked = self.page(pdf_link="https://example.com/a?b=1&c=2")
        self.assertIn("href='https://example.com/a?b=1&amp;c=2'", linked)
        self.assertNotIn("data-file=", linked)

    def test_small_groups_are_merged_and_brand_kept(self):
        data = sample()
        base = data["campaigns"][0]
        data["campaigns"] = [{**base, "name": f"s_conv_sk_tema{i}", "cost": 10.0 + i} for i in range(9)] + [data["campaigns"][1]]
        rows = tpl.groups(data, {})
        self.assertEqual(len(rows), tpl.MAX_GROUPS)
        self.assertEqual([g["name"] for g in rows[-2:]], ["Ostatné", "Brand"])
        self.assertAlmostEqual(sum(g["cost"] for g in rows), sum(c["cost"] for c in data["campaigns"]))
        self.assertEqual(len(set(tpl.group_colors(rows).values())), len(rows))

    def test_groups_put_brand_last_and_keep_totals(self):
        rows = tpl.groups(sample(), self.CFG)
        self.assertEqual([g["name"] for g in rows], ["Okná", "Brand"])
        self.assertEqual(sum(g["value"] for g in rows), 500)

    def test_text_color_matches_chart_group(self):
        text = "Úvod.\n\n**Okná** rástli.\n\n**Okná na mieru** klesli.\n\n**Niečo iné** stálo."
        self.assertEqual(self.page(text).count(f"<div style='--k:{tpl.PALETTE[0]}'><p>"), 2)

    def test_steps_drop_trailing_rule_and_escape(self):
        out = tpl.steps("green", "Čo ďalej", "Ďalšie kroky", "- **Prvý.** text <b>\n- **Druhý.** iný\n\n---", "next")
        self.assertNotIn("---", out)
        self.assertIn("&lt;b&gt;", out)
        self.assertEqual(out.count("<li>"), 2)

    def test_lead_gen_has_no_revenue(self):
        text = rp.visible_text(self.page(data=sample(has_value=False)))
        self.assertNotIn("Tržby", text)
        self.assertIn("Cena za kliknutie", text)


if __name__ == "__main__":
    unittest.main()

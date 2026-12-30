"""Regresné testy k scripts/brand_manual.py a scripts/banner_maker.py (bannery z fotiek klienta, 9. 12. 2026).

Geometria orezu a bezpečných zón, zalamovanie textu, kontrola sady a čítanie farieb z webu. Bežia bez API,
bez siete a bez súborov písem (šírka textu je v testoch náhradná funkcia):
    .venv/bin/python -m unittest discover -s tests -v
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import banner_maker as bm  # noqa: E402
import brand_manual as br  # noqa: E402

BRAND = {"farby": {"primarna": "#1a5fb4", "akcent": "#e66100", "text": "#3d3846", "pozadie": "#ffffff"},
         "nikdy_v_texte": ["najlacnej"]}


def spec(**banner):
    base = {"id": "a", "fotka": "zdroj/a.jpg", "prekryv": "ziadny"}
    base.update(banner)
    return {"kanal": "pmax", "bannery": [base]}


def severities(findings):
    return [s for s, _, _ in findings]


class Colors(unittest.TestCase):
    def test_norm_hex(self):
        self.assertEqual(br.norm_hex("#FFF"), "#ffffff")
        self.assertEqual(br.norm_hex("1A5FB4"), "#1a5fb4")
        self.assertIsNone(br.norm_hex("modrá"))
        self.assertIsNone(br.norm_hex("#12345"))

    def test_contrast_and_text_on(self):
        self.assertAlmostEqual(br.contrast("#000000", "#ffffff"), 21.0, places=1)
        self.assertEqual(br.text_on("#1a5fb4")[0], "#ffffff")          # na modrej biely text
        self.assertEqual(br.text_on("#ffe600")[0], "#222222")          # na žltej tmavý

    def test_palette_from_css(self):
        css = "a{color:#1a5fb4} b{color:#1A5FB4} c{background:#e66100} d{color:#3d3846} e{color:#fff} f{color:#1a5fb4}"
        colors = br.css_colors(css)
        self.assertEqual(colors["#1a5fb4"], 3)
        p = br.suggest_palette(colors)
        self.assertEqual((p["primarna"], p["akcent"], p["text"]), ("#1a5fb4", "#e66100", "#3d3846"))

    def test_fonts_skip_generic_and_icons(self):
        css = "body{font-family:'Poppins', Arial, sans-serif} i{font-family:FontAwesome} h1{font-family:Poppins}"
        self.assertEqual(br.css_fonts(css).most_common(), [("Poppins", 2)])

    def test_font_family_from_description(self):
        self.assertEqual(br.font_family("Poppins (Google Fonts, váhy 400/600) — nadpisy"), "Poppins")
        self.assertEqual(br.font_family("Montserrat / Hind Siliguri (Google Fonts)"), "Montserrat")
        self.assertIsNone(br.font_family(""))

    def test_logo_candidates(self):
        page = '<img src="/img/hero.jpg"><img class="logo" src="/img/logo.svg"><img alt="Logo" data-src="l2.png">'
        self.assertEqual(br.logo_candidates(page, "https://x.sk/a/"), ["https://x.sk/img/logo.svg", "https://x.sk/a/l2.png"])


class Geometry(unittest.TestCase):
    def test_cover_box_centered_and_focus(self):
        box, scale = bm.cover_box((1600, 1200), (1200, 1200))
        self.assertEqual(box, (200, 0, 1400, 1200))
        self.assertAlmostEqual(scale, 1.0)
        box, _ = bm.cover_box((1600, 1200), (1200, 1200), (1.0, 0.5))    # stred pri pravom okraji: výrez nevyjde von
        self.assertEqual(box, (400, 0, 1600, 1200))

    def test_cover_box_upscale(self):
        _, scale = bm.cover_box((1200, 1200), (1080, 1920))             # štvorec do 9:16: fotka je malá
        self.assertAlmostEqual(scale, 1.6)

    def test_contain_box_keeps_whole_photo(self):
        box, scale = bm.contain_box((1600, 1200), (0, 0, 1200, 600))
        self.assertEqual(box, (200, 0, 1000, 600))
        self.assertAlmostEqual(scale, 0.5)

    def test_band_content_inside_safe_zone(self):
        for fmt, size in ((f, bm.FORMATS[f]) for f in bm.BAND):      # pruh majú len formáty podkladov
            band, zone = bm.band_px(fmt, size)
            self.assertTrue(bm.inside(zone, bm.safe_px(fmt, size)), fmt)
            self.assertTrue(zone[3] - zone[1] > 0.1 * size[1] * 0.9 or fmt == "landscape", fmt)
            self.assertEqual((band[0], band[2]), (0, size[0]))

    def test_vertical_safe_zone_avoids_bottom_and_right(self):
        x0, y0, x1, y1 = bm.safe_px("vertical", bm.FORMATS["vertical"])
        self.assertLessEqual(y1, 0.80 * 1920)
        self.assertLessEqual(x1, 0.85 * 1080)

    def test_output_name_prefix(self):
        self.assertEqual(bm.output_name("portrait", "Zima 2026", "Stôl č. 1"), "portrait-4x5-zima-2026-stol-c-1.jpg")
        self.assertTrue(bm.output_name("vertical", "s", "a").startswith("portrait-9x16-"))


class Text(unittest.TestCase):
    measure = staticmethod(lambda px: (lambda t: len(t) * px * 0.5))

    def test_wrap(self):
        m = lambda t: len(t) * 10
        self.assertEqual(bm.wrap_lines("jedna dva tri", 90, m), ["jedna dva", "tri"])
        self.assertIsNone(bm.wrap_lines("jedna dva tri štyri päť šesť", 60, m))      # tri riadky
        self.assertIsNone(bm.wrap_lines("nezalomiteľnéslovo", 60, m))

    def test_wrap_keeps_one_letter_word_with_next(self):
        m = lambda t: len(t) * 10
        # „s“ neostane na konci riadka, hoci by sa naň ešte zmestilo
        self.assertEqual(bm.wrap_lines("brána aj s montážou", 110, m, 3), ["brána aj", "s montážou"])

    def test_wrap_binds_prepositions_only_when_asked(self):
        m = lambda t: len(t) * 10
        self.assertEqual(bm.wrap_lines("Brány na mieru", 85, m, 3), ["Brány na", "mieru"])
        self.assertEqual(bm.wrap_lines("Brány na mieru", 85, m, 3, bm.PREPOSITIONS), ["Brány", "na mieru"])
        self.assertEqual(bm.wrap_lines("dekory aj odtiene RAL", 180, m, 3), ["dekory aj odtiene", "RAL"])
        self.assertEqual(bm.wrap_lines("dekory aj odtiene RAL", 180, m, 3, bm.PREPOSITIONS), ["dekory", "aj odtiene RAL"])

    def test_fit_shrinks_until_it_fits(self):
        px, lines = bm.fit_text("Záhradné stoly", 200, 100, 60, 10, self.measure, max_lines=1)
        self.assertEqual(lines, ["Záhradné stoly"])
        self.assertLessEqual(len("Záhradné stoly") * px * 0.5, 200)
        self.assertIsNone(bm.fit_text("Veľmi dlhý text, ktorý sa nezmestí", 50, 20, 60, 30, self.measure))

    def test_unverified_numbers(self):
        facts = "Stoly už od 199 € a výroba od 14 dní. Zľava 12,5 %."
        self.assertEqual(bm.unverified_numbers(["Už od 199 €", "Výroba od 14 dní"], facts), [])
        self.assertEqual(bm.unverified_numbers(["Zľava 20 %", "do 12.5 %"], facts), ["20"])

    def test_button_like(self):
        self.assertTrue(bm.button_like("Kúpiť teraz"))
        self.assertTrue(bm.button_like("Pozrieť ponuku →"))
        self.assertFalse(bm.button_like("Už od 199 €"))
        self.assertFalse(bm.button_like("Novinka"))


class SpecCheck(unittest.TestCase):
    def test_ok_plain(self):
        self.assertEqual(bm.check_spec(spec(), BRAND, ""), [])

    def test_vertical_only_in_demand_gen(self):
        s = spec()
        s["formaty"] = ["vertical"]
        self.assertIn("CHYBA", severities(bm.check_spec(s, BRAND, "")))
        s["kanal"] = "demand-gen"
        self.assertEqual(bm.check_spec(s, BRAND, ""), [])

    def test_ids_with_same_file_name_collide(self):
        # „Akcia 1“ a „akcia-1“ dajú ten istý názov JPG, druhý obrázok by prepísal prvý.
        s = spec()
        s["bannery"] = [dict(s["bannery"][0], id="Akcia 1"), dict(s["bannery"][0], id="akcia-1")]
        self.assertEqual(bm.output_name("square", "sada", "Akcia 1"), bm.output_name("square", "sada", "akcia-1"))
        f = bm.check_spec(s, BRAND, "")
        self.assertEqual(severities(f), ["CHYBA"])
        self.assertIn("rovnaký názov súboru", f[0][2])
        s["bannery"][1]["id"] = "akcia-2"
        self.assertEqual(bm.check_spec(s, BRAND, ""), [])
        s["bannery"][1]["id"] = "!!!"
        self.assertIn("žiadne písmeno ani číslicu", bm.check_spec(s, BRAND, "")[0][2])

    def test_photo_rotated_by_exif(self):
        # Fotka z mobilu: 40×20 s otočením v EXIF (hodnota 6) sa má načítať ako 20×40.
        import tempfile
        from pathlib import Path
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mobil.jpg"
            img = Image.new("RGB", (40, 20), "#336699")
            exif = Image.Exif()
            exif[0x0112] = 6
            img.save(path, "JPEG", exif=exif)
            self.assertEqual(Image.open(path).size, (40, 20))
            self.assertEqual(bm.load_photo(path).size, (20, 40))
            png = Path(tmp) / "priehladna.png"
            Image.new("RGBA", (10, 10), (0, 0, 0, 0)).save(png)
            self.assertEqual(bm.load_photo(png, "#ff0000").convert("RGB").getpixel((5, 5)), (255, 0, 0))

    def test_unknown_only_id_keeps_preview(self):
        # Preklep v --only: chyba pred zápisom, hotový náhľad sady ostane.
        import tempfile
        from pathlib import Path
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            sheet = Path(tmp) / "nahlad-sada.html"
            sheet.write_text("pôvodný náhľad", encoding="utf-8")
            orig = bm.prepare
            bm.prepare = lambda args: (BRAND, spec(), Path(tmp), [])
            try:
                with self.assertRaises(SystemExit) as cm:
                    bm.cmd_build(SimpleNamespace(client="k", set="sada", only="b"))
            finally:
                bm.prepare = orig
            self.assertIn("v sade nie je", str(cm.exception))
            self.assertEqual(sheet.read_text(encoding="utf-8"), "pôvodný náhľad")
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ["nahlad-sada.html"])

    def test_partial_preview_cannot_hit_another_set(self):
        # Sada „leto“ s --only akcia a celá sada „leto-akcia“ nesmú písať do toho istého súboru.
        from pathlib import Path
        c = Path("creatives")
        part = bm.partial_sheet_path(c, "leto", "akcia")
        self.assertEqual(part, c / "nahlad-ciastkovy" / "leto" / "akcia.html")
        self.assertNotEqual(part.parent, c)                       # náhľady celých sád sú priamo v creatives/
        self.assertNotEqual(part, bm.partial_sheet_path(c, "leto-akcia", "akcia"))
        html_ = bm.contact_sheet("k", "leto", {"kanal": "pmax", "bannery": []}, [], [], img_prefix="../../")
        self.assertIn("leto", html_)

    def test_band_needs_headline_and_missing_photo(self):
        f = bm.check_spec(spec(prekryv="pruh"), BRAND, "", photo_exists=lambda p: False)
        self.assertEqual(severities(f).count("CHYBA"), 2)

    def test_button_sticker_and_banned_word(self):
        f = bm.check_spec(spec(prekryv="nalepka", nalepka="Kúpiť teraz"), BRAND, "")
        self.assertTrue(any("tlačidlo" in t for _, _, t in f))
        f = bm.check_spec(spec(prekryv="pruh", nadpis="Najlacnejšie stoly"), BRAND, "")
        self.assertTrue(any("nikdy_v_texte" in t for _, _, t in f))

    def test_number_not_in_brief_is_warning(self):
        f = bm.check_spec(spec(prekryv="nalepka", nalepka="Zľava 30 %"), BRAND, "výroba od 14 dní")
        self.assertEqual([(s, "30" in t) for s, _, t in f if s == "POZOR"], [("POZOR", True)])

    def test_pmax_without_plain_image_is_info(self):
        f = bm.check_spec(spec(prekryv="pruh", nadpis="Stoly na mieru"), BRAND, "")
        self.assertEqual(severities(f), ["INFO"])

    def test_block_template_and_uploaded_banners(self):
        gdn = {"kanal": "gdn", "bannery": [{"id": "a", "fotka": "zdroj/a.jpg", "prekryv": "blok", "nadpis": "Nadpis",
                                             "tlacidlo": "Viac info"}]}
        self.assertEqual(bm.check_spec(gdn, BRAND, ""), [])              # v nahrávanom banneri tlačidlo nevadí
        dg = dict(gdn, kanal="demand-gen")
        self.assertEqual(severities(bm.check_spec(dg, BRAND, "")), ["POZOR"])   # v podkladoch ho Google zamieta
        gdn["bannery"][0].pop("nadpis")
        self.assertIn("CHYBA", severities(bm.check_spec(gdn, BRAND, "")))
        other = {"kanal": "gdn", "bannery": [{"id": "a", "fotka": "zdroj/a.jpg", "prekryv": "pruh", "nadpis": "N"}]}
        self.assertIn("CHYBA", severities(bm.check_spec(other, BRAND, "")))     # gdn vie len šablónu blok

    def test_panel_template_layout_and_spec(self):
        got = {f: bm.panel_layout(size) for f, size in bm.FORMATS.items()}
        self.assertEqual(got["300x600"], "stacked")
        self.assertEqual(got["portrait"], "stacked")                     # 4:5 má plochu pod fotkou
        self.assertEqual(got["square"], "stacked")                       # vedľa plochy by bol motív odrezaný
        self.assertEqual(got["300x250"], "side")
        self.assertEqual(got["728x90"], "strip")
        gdn = {"kanal": "gdn", "bannery": [{"id": "a", "fotka": "zdroj/a.jpg", "prekryv": "panel", "nadpis": "Nadpis",
                                             "podnadpis": "Podnadpis", "tlacidlo": "Viac info"}]}
        self.assertEqual(bm.check_spec(gdn, BRAND, ""), [])
        self.assertEqual(severities(bm.check_spec(dict(gdn, kanal="pmax"), BRAND, "")), ["POZOR", "INFO"])
        blok = {"kanal": "gdn", "bannery": [{"id": "a", "fotka": "zdroj/a.jpg", "prekryv": "blok", "nadpis": "N",
                                              "plocha_hore": True, "web": "www.priklad.sk"}]}
        self.assertEqual(severities(bm.check_spec(blok, BRAND, "")), ["POZOR", "POZOR"])    # polia len pre panel

    def test_product_template_layout_and_spec(self):
        got = {f: bm.produkt_layout(size) for f, size in bm.FORMATS.items()}
        self.assertEqual(got["square"], "stacked")
        self.assertEqual(got["300x250"], "side")
        self.assertEqual(got["landscape"], "side")
        self.assertEqual(got["320x100"], "strip")
        b = {"id": "a", "fotka": "zdroj/a.jpg", "prekryv": "produkt", "nadpis": "Notebook", "cena": "319 €", "tlacidlo": "Pozri"}
        gdn = {"kanal": "gdn", "bannery": [b]}
        self.assertEqual(severities(bm.check_spec(gdn, BRAND, "319")), ["POZOR"])               # cena sa sama nezmení
        self.assertEqual(severities(bm.check_spec(gdn, BRAND, "")), ["POZOR", "POZOR"])         # a nie je v podkladoch
        old = {"kanal": "gdn", "bannery": [dict(b, cena_povodna="349 €")]}
        self.assertTrue(any("30 dní" in t for _, _, t in bm.check_spec(old, BRAND, "319 349")))
        note = {"kanal": "gdn", "bannery": [dict(b, cena="", cena_poznamka="bez DPH")]}
        self.assertIn("CHYBA", severities(bm.check_spec(note, BRAND, "")))                      # poznámka bez ceny
        tag = {"kanal": "gdn", "bannery": [dict(b, stitok="Novinka", stitok_farba="fialova")]}
        self.assertIn("CHYBA", severities(bm.check_spec(tag, BRAND, "319")))                    # farba mimo manuálu
        other = {"kanal": "gdn", "bannery": [dict(b, prekryv="panel")]}
        self.assertTrue(any("len šablóna produkt" in t for _, _, t in bm.check_spec(other, BRAND, "319")))

    def test_card_template_spec(self):
        b = {"id": "a", "fotka": "zdroj/a.jpg", "prekryv": "karta", "nadpis": "Víkend v meste", "cena": "99 €"}
        spec = lambda **k: {"kanal": "gdn", "bannery": [dict(b, **k)]}
        self.assertEqual(severities(bm.check_spec(spec(), BRAND, "99")), ["POZOR"])              # cena sa sama nezmení
        self.assertIn("CHYBA", severities(bm.check_spec(spec(rezim="contain"), BRAND, "99")))    # fotka cez celý banner
        self.assertTrue(any("stitok" in t for _, _, t in bm.check_spec(spec(stitok="Novinka"), BRAND, "99")))

    def test_layers_template_and_phone_number(self):
        b = {"id": "a", "fotka": "zdroj/a.jpg", "prekryv": "vrstvy", "nadpis": "Čistý domov", "podklad": "primarna"}
        spec = lambda **k: {"kanal": "gdn", "bannery": [dict(b, **k)]}
        self.assertEqual(bm.check_spec(spec(), BRAND, ""), [])
        hits = lambda text: [t for _, _, t in bm.check_spec(spec(podnadpis=text), BRAND, "") if "telefónne" in t]
        self.assertTrue(hits("Volajte +421 900 123 456"))
        self.assertFalse(hits("Od 1 290 € s DPH"))

    def test_library_shows_every_template_with_own_number(self):
        import banner_library as bl
        self.assertEqual({e["prekryv"] for e in bl.LIBRARY}, set(bm.OVERLAYS))                  # nová šablóna patrí aj sem
        numbers = [e["cislo"] for e in bl.LIBRARY]
        self.assertEqual(len(numbers), len(set(numbers)))
        self.assertTrue(all(code.startswith(str(e["cislo"])) for e in bl.LIBRARY for code, *_ in e.get("variants", [])))
        for e in bl.LIBRARY:                                                                    # náčrty prejdú kontrolou sady
            spec = {"kanal": "demand-gen", "bannery": [dict(bl.banner_for(e, "square"), fotka="zdroj/a.jpg")]}
            self.assertNotIn("CHYBA", severities(bm.check_spec(spec, BRAND, "")))

    def test_cut_product_keeps_inner_white_unless_asked(self):
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (200, 200), (255, 255, 255))
        d = ImageDraw.Draw(im)
        d.rectangle((40, 40, 159, 159), fill=(60, 60, 60))
        d.rectangle((80, 80, 119, 119), fill=(255, 255, 255))                                    # displej
        cut, share = bm.cut_product(im)
        self.assertEqual(cut.size, (120, 120))
        self.assertEqual(cut.getpixel((60, 60))[3], 255)                                        # biele vnútri ostáva
        self.assertAlmostEqual(share, 1.0, places=2)
        self.assertEqual(bm.cut_product(im, holes=True)[0].getpixel((60, 60))[3], 0)

    def test_cut_turns_photographed_shadow_into_transparent_one(self):
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (200, 200), (255, 255, 255))
        d = ImageDraw.Draw(im)
        d.rectangle((40, 40, 159, 139), fill=(60, 60, 60))
        for i in range(12):                                                                    # tieň slabne smerom nadol
            v = 140 + i * 9
            d.line((40, 140 + i, 159, 140 + i), fill=(v, v, v))
        cut, _ = bm.cut_product(im)
        r, g, b, a = cut.getpixel((60, 106))                                                   # šesť bodov pod produktom
        self.assertTrue(0 < a < 160 and max(r, g, b) < 40, (r, g, b, a))
        self.assertEqual(cut.getpixel((60, 50)), (60, 60, 60, 255))                            # produkt sa nezmenil

    def test_photo_with_own_transparency_is_used_as_is(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            im = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
            im.paste((250, 250, 250, 255), (20, 20, 80, 80))                                   # biely produkt
            im.save(Path(tmp) / "a.png")
            cut, share = bm.cut_product(bm.load_photo(Path(tmp) / "a.png").convert("RGB"))
        self.assertEqual((cut.size, share), ((60, 60), 1.0))
        self.assertEqual(cut.getpixel((30, 30)), (250, 250, 250, 255))

    def test_poster_template_spec(self):
        b = {"id": "a", "fotka": "zdroj/a.jpg", "prekryv": "plagat", "nadpis": "Notebook", "stitok": "Novinka",
             "poznamka": "Povinný text"}
        spec = lambda **k: {"kanal": "gdn", "bannery": [dict(b, **k)]}
        self.assertEqual(bm.check_spec(spec(), BRAND, ""), [])
        self.assertIn("CHYBA", severities(bm.check_spec(spec(rezim="cover"), BRAND, "")))
        self.assertTrue(any("poznamka" in t for _, _, t in bm.check_spec(spec(prekryv="blok"), BRAND, "")))

    def test_callouts_template_spec(self):
        b = {"id": "a", "fotka": "zdroj/a.jpg", "prekryv": "popisky", "nadpis": "Brána",
             "popisky": [{"text": "Tichý chod", "bod": [0.2, 0.5]}, {"text": "Pevný rám", "bod": [0.8, 0.5]}]}
        check = lambda **k: bm.check_spec({"kanal": "gdn", "bannery": [dict(b, **k)]}, BRAND, "")
        self.assertEqual(check(), [])
        self.assertEqual(severities(check(popisky=["Tichý chod", "Pevný rám"])), ["INFO"])     # bez bodu je bez čiary
        for bad in (None, "Tichý chod", ["Jeden"], ["a", "b", "c", "d", "e"], ["a", " "],
                    [{"text": "a", "bod": [2, 0]}, "b"]):
            self.assertIn("CHYBA", severities(check(popisky=bad)), bad)
        self.assertIn("CHYBA", severities(check(rezim="cover")))
        self.assertTrue(any("číta len šablóna popisky" in t for _, _, t in check(prekryv="blok")))
        # texty popiskov prechádzajú rovnakou kontrolou ako ostatné: neoverené číslo, zakázaný výraz
        self.assertTrue(any("77" in t for _, _, t in check(popisky=["Záruka 77 rokov", "Pevný rám"])))
        self.assertIn("CHYBA", severities(check(popisky=["Najlacnejšia", "Pevný rám"])))

    def test_callout_lines_do_not_cross(self):
        points = [(0.9, 0.9), (0.1, 0.8), (0.8, 0.1), (0.2, 0.2)]
        self.assertEqual(bm.callout_slots(points, "cols"), ([3, 1], [2, 0]))    # vľavo a vpravo, každý stĺpec zhora
        self.assertEqual(bm.callout_slots(points, "rows"), ([3, 2], [1, 0]))    # nad a pod, každý riadok zľava
        self.assertEqual(bm.callout_slots(points[:1], "cols"), ([0], []))

    def test_callouts_render_in_every_format(self):
        """Texty v bezpečnej zóne, písmo nad minimom a vyrezaný produkt pozná svoje miesto na fotke."""
        from unittest import mock
        import banner_library as bl
        entry = next(e for e in bl.LIBRARY if e["prekryv"] == "popisky")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "brand"
            bl.demo_brand_dir(folder)
            photo = bl.demo_photos()["produkt"]
            photo.info["cut_cache"] = {}
            box = bm.cut_product(photo)[0].info["cut_box"]
            self.assertTrue(0 < box[0] < box[2] < 1600 and 0 < box[1] < box[3] < 1600)
            with mock.patch.object(bm, "brand_dir", lambda client: folder):
                for fmt, size in bm.FORMATS.items():
                    image, info = bm.render(bl.banner_for(entry, fmt), fmt, bl.DEMO_BRAND, "x", photo)
                    self.assertEqual(image.size, size)
                    self.assertEqual([f for f in bm.lint_render(info, size) if f[0] != "INFO"], [], fmt)

    def test_cut_mode_only_in_two_templates(self):
        b = {"id": "a", "fotka": "zdroj/a.jpg", "prekryv": "panel", "nadpis": "N", "rezim": "vyrez"}
        self.assertIn("CHYBA", severities(bm.check_spec({"kanal": "gdn", "bannery": [b]}, BRAND, "")))
        ok = dict(b, prekryv="blok")
        self.assertEqual(bm.check_spec({"kanal": "gdn", "bannery": [ok]}, BRAND, ""), [])

    def test_parameters_wrap_only_between_segments(self):
        m = lambda t: len(t) * 10
        self.assertEqual(bm.wrap_segments("i5 · 16 GB RAM · 256 GB disk", 150, m), ["i5 · 16 GB RAM", "256 GB disk"])
        self.assertIsNone(bm.wrap_segments("i5 · 16 GB RAM · 256 GB disk", 90, m))              # parameter sa nerozdelí

    def test_block_layout_by_aspect_ratio(self):
        got = {f: bm.blok_layout(size) for f, size in bm.FORMATS.items()}
        self.assertEqual(got["300x600"], "stacked")
        self.assertEqual(got["square"], "stacked")
        self.assertEqual(got["landscape"], "side")
        self.assertEqual(got["728x90"], "strip")
        self.assertEqual(got["970x250"], "strip")
        for f, size in bm.GDN_FORMATS.items():                           # okraj nahrávaného bannera leží v ploche
            x0, y0, x1, y1 = bm.safe_px(f, size)
            self.assertTrue(0 < x0 < x1 < size[0] and 0 < y0 < y1 < size[1])

    def test_duplicate_id(self):
        s = spec()
        s["bannery"].append(dict(s["bannery"][0]))
        self.assertIn("CHYBA", severities(bm.check_spec(s, BRAND, "")))


class RenderLint(unittest.TestCase):
    def info(self, **extra):
        base = {"format": "square", "boxes": [], "content_boxes": [], "text_px": [], "findings": [], "scale": 1.0,
                "photo_box": (0, 0, 1200, 1200)}
        base.update(extra)
        return base

    def test_clean(self):
        self.assertEqual(bm.lint_render(self.info(), (1200, 1200), 100_000), [])

    def test_content_outside_safe_zone(self):
        f = bm.lint_render(self.info(content_boxes=[(20, 20, 300, 100)]), (1200, 1200))
        self.assertEqual(f[0][0], "CHYBA")

    def test_small_text_upscale_and_file_size(self):
        f = bm.lint_render(self.info(text_px=[20], scale=1.6), (1200, 1200), 6 * 1024 * 1024)
        self.assertEqual(sorted(s for s, _ in f), ["CHYBA", "CHYBA", "POZOR"])

    def test_visible_frame_around_photo(self):
        f = bm.lint_render(self.info(photo_box=(100, 100, 1100, 800), edge_diff=80), (1200, 1200))
        self.assertTrue(any(s == "CHYBA" and "rám" in t for s, t in f))
        f = bm.lint_render(self.info(photo_box=(50, 50, 1150, 1000), edge_diff=3), (1200, 1200))
        self.assertEqual(f, [])                                        # fotka na pozadí vo svojej farbe, 73 % plochy
        f = bm.lint_render(self.info(photo_box=(100, 100, 1100, 800), edge_diff=3), (1200, 1200))
        self.assertEqual([s for s, _ in f], ["INFO"])                  # pod polovicou plochy len informácia

    def test_uploaded_banner_size_limit_and_block_overlay_share(self):
        info = self.info(format="300x250", template="blok", boxes=[(0, 0, 300, 150)], photo_box=(0, 0, 300, 250))
        self.assertEqual(bm.lint_render(dict(info), (300, 250), 100 * 1024), [])     # plochy šablóny nie sú nález
        self.assertEqual(bm.lint_render(dict(info), (300, 250), 200 * 1024)[0][0], "CHYBA")   # nad 150 kB

    def test_large_text_needs_lower_contrast(self):
        self.assertEqual(bm.lint_render(self.info(text_px=[60], contrast=3.3), (1200, 1200)), [])
        self.assertEqual(bm.lint_render(self.info(text_px=[40, 20 + 20], contrast=2.5), (1200, 1200))[0][0], "POZOR")


class BrandCheck(unittest.TestCase):
    def test_missing_basics(self):
        f = br.check_brand("neexistujuci-klient-test", {"farby": {"primarna": "modrá"}, "pisma": {}})
        text = " | ".join(t for _, t in f)
        for part in ("farby.primarna", "loga", "pisma.nadpis"):
            self.assertIn(part, text)

    def test_generator_import_keeps_only_visual_system(self):
        brief = {"_meta": {"url": "https://x.sk"}, "brand_identity": {"name": "x"},
                 "visual_system": {"primary_font": "Poppins (Google Fonts)", "secondary_font": "Montserrat / Hind",
                                   "primary_color_hex": "#1A5FB4", "accent_color_hex": "#e66100",
                                   "ui_shapes": "ZAOBLENÉ tlačidlá"},
                 "product_details": {"price": "tajné"}}
        b = br.from_generator(brief, "/zdroj", "2026-12-09")
        self.assertEqual(b["farby"]["primarna"], "#1a5fb4")
        self.assertEqual(b["pisma"]["nadpis"]["rodina"], "Poppins")
        self.assertGreater(b["rohy"], 0)
        self.assertNotIn("product_details", b)
        self.assertEqual(b["zdroj"]["prevzate"], "2026-12-09")

    def test_card_hides_unwanted_logo_version_and_local_path(self):
        brand = {"znacka": "x", "farby": BRAND["farby"], "pisma": {}, "logo_verzie": "farebne",
                 "loga": {"farebne": "logo.png", "biele": "logo-white.png"},
                 "zdroj": {"typ": "prevzaté", "cesta": "/Users/niekto/generator/x", "prevzate": "2026-12-09"}}
        card = br.render_card("x", brand)
        self.assertIn("src='logo.png'", card)
        self.assertNotIn("logo-white.png", card)             # klient bielu verziu nechce, karta ju neukazuje
        self.assertNotIn("/Users/", card)                    # karta ide klientovi, cesta na disku do nej nepatrí
        self.assertIn("logo-white.png", br.render_card("x", dict(brand, logo_verzie="obe")))


class LogoOnBackground(unittest.TestCase):
    """Splývanie loga s podkladom sa meria podielom obrysu, ktorý nevidno."""

    @staticmethod
    def logo(parts, size=(200, 100)):
        from PIL import Image, ImageDraw
        im = Image.new("RGBA", size, (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for shape, box, rgb in parts:
            getattr(d, shape)(box, fill=rgb + (255,))
        return im

    def test_two_colour_logo_loses_name_on_band_in_that_colour(self):
        blue, green = (12, 65, 172), (154, 196, 60)
        logo = self.logo([("rectangle", (0, 20, 60, 80), green), ("rectangle", (80, 40, 199, 60), blue)])
        self.assertGreaterEqual(bm.logo_lost(logo, blue), bm.LOGO_LOST_SHARE)
        self.assertLess(bm.logo_lost(logo, (255, 255, 255)), bm.LOGO_LOST_SHARE)

    def test_white_lettering_inside_solid_mark_is_not_lost_on_white(self):
        wine = (110, 39, 61)
        logo = self.logo([("ellipse", (0, 0, 99, 99), wine), ("rectangle", (25, 30, 75, 70), (255, 255, 255))],
                         size=(100, 100))
        self.assertLess(bm.logo_lost(logo, (255, 255, 255)), 0.15)
        self.assertGreaterEqual(bm.logo_lost(logo, wine), bm.LOGO_LOST_SHARE)

    def test_vertical_band_stacks_logo_under_text(self):
        self.assertIn("vertical", bm.STACKED_BAND)
        band, zone = bm.band_px("vertical", bm.FORMATS["vertical"])
        self.assertTrue(bm.inside(zone, bm.safe_px("vertical", bm.FORMATS["vertical"])))


class ExportAFormaty(unittest.TestCase):
    """Jedno miesto pre výber formátov a export JPEG: volá ho výroba aj náhľad v lokálnej aplikácii."""

    def test_formaty_sady_a_bannera(self):
        spec = {"kanal": "demand-gen", "formaty": ["landscape", "square"]}
        self.assertEqual(bm.spec_formats(spec, {}), ["landscape", "square"])
        self.assertEqual(bm.spec_formats(spec, {"formaty": ["square", "vertical"]}), ["square"])
        self.assertEqual(bm.spec_formats({"kanal": "pmax"}, {}), list(bm.CHANNEL_FORMATS["pmax"]))

    def test_export_gdn_drzi_limit_velkosti(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("bez Pillow")
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            # šum JPEG takmer nestlačí: súbor je väčší než počet bodov, čo bez väčšej pamäte zápisu končilo
            # chybou „broken data stream“, a zároveň nad limitom 150 kB, takže kvalita musí klesať
            noise = Image.frombytes("RGB", (970, 250), os.urandom(970 * 250 * 3))
            path = Path(tmp) / "gdn.jpg"
            quality = bm.export_jpeg(noise, "970x250", path)
            self.assertLess(quality, bm.JPEG_QUALITY)                                # kvalita klesala kvôli limitu
            self.assertTrue(path.stat().st_size <= bm.GDN_MAX_BYTES or quality <= 60)
            plain = Path(tmp) / "pmax.jpg"
            self.assertEqual(bm.export_jpeg(Image.new("RGB", bm.FORMATS["square"], "#0073ba"), "square", plain), bm.JPEG_QUALITY)


if __name__ == "__main__":
    unittest.main()

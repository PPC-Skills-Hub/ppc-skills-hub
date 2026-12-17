#!/usr/bin/env python3
"""
Knižnica šablón bannerov: jedna stránka s očíslovanými náčrtmi všetkých šablón a prekryvov skladača.

Účel: vybrať šablónu podľa obrázka, nie podľa popisu („sprav sadu v šablóne 3“). Náčrty kreslí priamo skladač
(scripts/banner_maker.py), takže ukazujú skutočné rozloženie v každom formáte. Texty v náčrte pomenúvajú svoju úlohu
(Nadpis, Podnadpis, Cena…), fotka aj logo sú kreslené, farby vymyslené.

Použitie:
  python3 scripts/banner_library.py                    # operations/bannery/sablony.html (neutrálna značka)
  python3 scripts/banner_library.py --client <klient>  # clients/<klient>/brand/sablony.html vo farbách, písme a s logom
                                                       # klienta (potrebuje jeho brand manuál)

Po zmene skladača alebo pridaní šablóny stránku vygeneruj znova. Nová šablóna potrebuje záznam v LIBRARY, stráži to
tests/test_bannery.py. Čísla sa nemenia: nová šablóna dostane ďalšie voľné číslo,
jednoduché prekryvy majú P1 až P4.
"""
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)
import argparse
import base64
import html
import io
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import banner_maker as bm  # noqa: E402

DEMO = bm.ROOT / "operations" / "bannery" / "ukazka"       # písma neutrálnej značky
OUT = bm.ROOT / "operations" / "bannery" / "sablony.html"
DEMO_BRAND = {"znacka": "Vaša značka", "rohy": 0.35, "logo_verzie": "obe",
              "farby": {"primarna": "#3546b8", "akcent": "#f2a71b", "text": "#1f2430", "pozadie": "#ffffff"},
              "pisma": {"nadpis": {"rodina": "Poppins", "vaha": 600, "subor": "Poppins-SemiBold.ttf"},
                        "text": {"rodina": "Poppins", "vaha": 400, "subor": "Poppins-Regular.ttf"}},
              "loga": {"farebne": "logo.png", "biele": "logo-white.png"}}

ASSETS = ("square", "landscape", "portrait", "vertical")
GDN = ("300x250", "300x600", "160x600", "970x250", "728x90", "320x100")
LABEL = {"square": "1:1", "landscape": "1,91:1", "portrait": "4:5", "vertical": "9:16 (Demand Gen)"}
TEXT = {"nadpis": "Nadpis bannera", "podnadpis": "Podnadpis s jednou výhodou"}
PRODUCT = {"stitok": "Štítok", "nadpis": "Názov produktu", "podnadpis": "parameter 1 · parameter 2", "cena": "99 €",
           "cena_povodna": "129 €", "cena_poznamka": "s DPH"}

# Číslo, názov, pole prekryv v sade, kedy ju použiť, polia sady a obsah náčrtu. variants = tá istá šablóna inak.
LIBRARY = [
    {"cislo": 1, "prekryv": "blok", "nazov": "Blok", "podtitul": "výrazné plochy so šikmou hranou",
     "kedy": "Fotka z prostredia alebo realizácie a krátky silný nadpis. Najvýraznejšia z troch.",
     "polia": "nadpis, podnadpis, tlacidlo", "banner": TEXT, "tlacidlo": True, "gdn": True,
     "variants": [("1a", "produkt vyrezaný na farebnom podklade", {"rezim": "vyrez"}, "produkt", "rezim: vyrez")]},
    {"cislo": 2, "prekryv": "panel", "nazov": "Panel", "podtitul": "pokojná plocha s veľkým nadpisom",
     "kedy": "Ponuka, ktorá sa dá povedať dvomi-tromi slovami. Text fotku neprekrýva.",
     "polia": "nadpis, podnadpis, tlacidlo, web", "banner": TEXT, "tlacidlo": True, "gdn": True,
     "variants": [("2a", "tlačidlo na fotke a adresa webu", {"tlacidlo_na_fotke": True, "web": "www.vasweb.sk"}, "scena",
                   "tlacidlo_na_fotke: true, web"),
                  ("2b", "plocha nad fotkou", {"plocha_hore": True}, "scena", "plocha_hore: true")]},
    {"cislo": 3, "prekryv": "produkt", "nazov": "Produkt", "podtitul": "jeden produkt s parametrami a cenou",
     "kedy": "Konkrétny produkt z e-shopu. Cena, štítok aj parametre sú voliteľné; na dlhší beh radšej bez ceny.",
     "polia": "stitok, nadpis, podnadpis, cena, cena_povodna, cena_poznamka, tlacidlo", "banner": PRODUCT,
     "tlacidlo": True, "gdn": True, "foto": "produkt", "extra": {"rezim": "vyrez"},
     "variants": [("3a", "fotka z prostredia", {"rezim": "cover"}, "scena", "rezim: cover"),
                  ("3b", "bez ceny", {"cena": "", "cena_povodna": "", "cena_poznamka": ""}, "produkt", "bez poľa cena")]},
    {"cislo": 4, "prekryv": "karta", "nazov": "Karta", "podtitul": "fotka cez celý banner a texty v karte",
     "kedy": "Silná fotka z prostredia (miesto, interiér, realizácia), ktorá znesie kartu v spodnej časti. Hlavný motív má "
             "byť hore alebo vpravo.",
     "polia": "nadpis, podnadpis, cena, cena_povodna, cena_poznamka, tlacidlo, farba",
     "banner": dict(TEXT, cena="99 €", cena_poznamka="Poznámka k cene"), "tlacidlo": True, "gdn": True,
     "extra": {"stred": [0.53, 0.62]},
     "variants": [("4a", "svetlá karta", {"farba": "pozadie"}, "scena", "farba: pozadie"),
                  ("4b", "bez ceny", {"cena": "", "cena_poznamka": ""}, "scena", "bez poľa cena")]},
    {"cislo": 5, "prekryv": "vrstvy", "nazov": "Vrstvy", "podtitul": "farebný podklad a prekrývajúce sa karty",
     "kedy": "Služby, ľudia, realizácie: fotka ostáva v ráme a ponuka je v dvoch kartách. Farba značky je najvýraznejšia zo "
             "všetkých šablón.",
     "polia": "nadpis, podnadpis, tlacidlo, podklad, farba",
     "banner": {"nadpis": "Nadpis bannera", "podnadpis": "Podnadpis alebo jedna výhoda"}, "tlacidlo": True, "gdn": True,
     "variants": [("5a", "svetlý podklad", {"podklad": "#e9ecf8"}, "scena", "podklad: farba"),
                  ("5b", "produkt vyrezaný v ráme", {"rezim": "vyrez"}, "produkt", "rezim: vyrez")]},
    {"cislo": "P1", "prekryv": "pruh", "nazov": "Pruh", "podtitul": "farebný pruh s textom a logom",
     "kedy": "Jednoduchá možnosť, keď má fotka ostať takmer celá.",
     "polia": "nadpis, podnadpis, logo", "banner": TEXT},
    {"cislo": "P2", "prekryv": "nalepka", "nazov": "Nálepka", "podtitul": "krátky text v rohu a logo",
     "kedy": "Jedna krátka informácia, najviac asi 15 znakov. Nesmie pôsobiť ako tlačidlo.",
     "polia": "nalepka, nalepka_pozicia, logo", "banner": {"nalepka": "Krátka nálepka", "logo_podklad": True}},
    {"cislo": "P3", "prekryv": "logo", "nazov": "Len logo", "podtitul": "fotka a logo v rohu",
     "kedy": "Silná fotka, ktorá hovorí sama.", "polia": "logo, logo_podklad", "banner": {"logo_podklad": True}},
    {"cislo": "P4", "prekryv": "ziadny", "nazov": "Čistý orez", "podtitul": "fotka bez textu a loga",
     "kedy": "Do každej sady pre Performance Max aspoň jeden: Google si texty pridáva sám.",
     "polia": "stred alebo rezim", "banner": {}},
]


# ---------- kreslené podklady ----------

def draw_bottle(d, cx, base, height, body, cap, label):
    """Jednoduchá fľaša: výplň namiesto produktu klienta."""
    w = height * 0.36
    top = base - height
    d.rounded_rectangle((cx - w * 0.21, top, cx + w * 0.21, top + height * 0.16), radius=height * 0.02, fill=cap)
    d.rounded_rectangle((cx - w / 2, top + height * 0.15, cx + w / 2, base), radius=height * 0.08, fill=body)
    d.rectangle((cx - w / 2, top + height * 0.45, cx + w / 2, top + height * 0.72), fill=label)


def demo_photos():
    """(fotka z prostredia, produkt na bielom pozadí), obe kreslené v dvojnásobku a zmenšené."""
    from PIL import Image, ImageDraw, ImageFilter
    n = 3200
    scene = Image.new("RGB", (n, n), "#dfe3ea")
    d = ImageDraw.Draw(scene)
    for y in range(n):
        v = round(18 * y / n)
        d.line([(0, y), (n, y)], fill=(226 - v, 230 - v, 236 - v))
    d.rectangle((n * 0.08, 0, n * 0.40, n * 0.46), fill="#f5f8fc")                      # okno
    d.rectangle((n * 0.235, 0, n * 0.245, n * 0.46), fill="#c9d0da")
    d.rectangle((0, n * 0.70, n, n), fill="#c79f78")                                    # stôl
    d.rectangle((0, n * 0.70, n, n * 0.712), fill="#b48a63")
    for cx, cy, r in ((0.86, 0.36, 0.09), (0.93, 0.45, 0.08), (0.80, 0.46, 0.07), (0.88, 0.52, 0.08)):      # rastlina
        d.ellipse((n * (cx - r), n * (cy - r), n * (cx + r), n * (cy + r)), fill="#7fa58a")
    d.rounded_rectangle((n * 0.81, n * 0.56, n * 0.94, n * 0.74), radius=n * 0.02, fill="#f3efe9")
    shade = Image.new("L", (n, n), 0)
    ImageDraw.Draw(shade).ellipse((n * 0.36, n * 0.75, n * 0.72, n * 0.83), fill=90)
    scene.paste((70, 50, 40), (0, 0), shade.filter(ImageFilter.GaussianBlur(n * 0.012)))
    draw_bottle(ImageDraw.Draw(scene), n * 0.53, n * 0.80, n * 0.60, "#4a5568", "#232a36", "#e8b65a")
    product = Image.new("RGB", (n, n), "#ffffff")
    draw_bottle(ImageDraw.Draw(product), n * 0.5, n * 0.94, n * 0.88, "#4a5568", "#232a36", "#e8b65a")
    return {"scena": scene.resize((1600, 1600), Image.LANCZOS), "produkt": product.resize((1600, 1600), Image.LANCZOS)}


def demo_brand_dir(folder):
    """Priečinok neutrálnej značky: písma z operations/bannery/ukazka a kreslené logo v dvoch farbách."""
    from PIL import Image, ImageDraw, ImageFont
    (folder / "fonts").mkdir(parents=True)
    for f in DEMO.glob("*.ttf"):
        (folder / "fonts" / f.name).write_bytes(f.read_bytes())
    font = ImageFont.truetype(str(DEMO / "Poppins-SemiBold.ttf"), 150)
    for name, color in (("logo.png", DEMO_BRAND["farby"]["primarna"]), ("logo-white.png", "#ffffff")):
        im = Image.new("RGBA", (900, 220), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.ellipse((10, 30, 170, 190), outline=color, width=30)
        d.text((205, 110), "LOGO", font=font, fill=color, anchor="lm")
        im.crop(im.getbbox()).save(folder / name)


# ---------- stránka ----------

def data_uri(image, max_side):
    image = image.copy()
    image.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=86, subsampling=0)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def banner_for(entry, fmt, extra=None):
    b = {"stred": [0.53, 0.5], **entry["banner"], "id": "x", "prekryv": entry["prekryv"], **entry.get("extra", {})}
    if entry.get("tlacidlo") and fmt in bm.GDN_FORMATS:     # tlačidlo patrí len do nahrávaných bannerov
        b["tlacidlo"] = "Tlačidlo"
    b.update(extra or {})
    return b


CSS = """
:root{--bg:#f1f3f7;--surface:#fff;--ink:#1a1f2c;--muted:#5b6475;--line:#dbe0e9;--accent:#3546b8;--soft:#e7ebf3}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1320px;margin:0 auto;padding:32px 24px 72px}
h1{margin:0 0 6px;font-size:28px;letter-spacing:-.02em}h2{margin:0;font-size:22px}h3{margin:22px 0 10px;font-size:14px;color:var(--muted);font-weight:600}
p{margin:0}.lead{max-width:72ch;color:var(--muted);margin-bottom:24px}
code{padding:2px 6px;border-radius:5px;background:var(--soft);font-size:13px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:18px}
.card{display:flex;flex-direction:column;overflow:hidden;border:1px solid var(--line);border-radius:12px;background:var(--surface);color:inherit;text-decoration:none}
.card:hover,.card:focus-visible{border-color:var(--accent);outline:none}
.card img{display:block;width:100%;aspect-ratio:1;border-bottom:1px solid var(--line)}
.group{margin:28px 0 12px;font-size:18px}
.info{padding:14px 16px 16px}.name{display:flex;gap:10px;align-items:center;margin-bottom:6px;font-weight:700;font-size:17px}
.num{display:inline-grid;place-items:center;min-width:30px;height:30px;padding:0 8px;border-radius:8px;background:var(--accent);color:#fff;font-weight:700;font-size:16px}
.info p{color:var(--muted);font-size:14px}
section{margin-top:40px;padding:24px;border:1px solid var(--line);border-radius:12px;background:var(--surface);scroll-margin-top:16px}
.head{display:flex;gap:12px;align-items:center;margin-bottom:8px}.sub{color:var(--muted)}
.row{display:flex;flex-wrap:wrap;gap:18px;align-items:flex-start}
figure{margin:0;max-width:100%}figure img{display:block;max-width:100%;height:auto;border:1px solid var(--line)}
figcaption{margin-top:6px;font-size:13px;color:var(--muted)}figcaption b{color:var(--ink)}
.up{display:inline-block;margin-top:20px;color:var(--accent);font-size:14px}
"""


def figure(image, shown, caption, alt):
    """Obrázok zobrazený najviac v strane shown px; uložený v dvojnásobku, kým to rozmer dovolí."""
    w, h = image.size
    scale = min(1, shown / max(w, h))
    return (f'<figure><img src="{data_uri(image, min(max(w, h), shown * 2))}" width="{round(w * scale)}" '
            f'height="{round(h * scale)}" alt="{html.escape(alt)}"><figcaption>{caption}</figcaption></figure>')


def page(brand, client, photos, title, note):
    def draw(entry, fmt, extra=None, photo=None):
        return bm.render(banner_for(entry, fmt, extra), fmt, brand, client, photos[photo or entry.get("foto", "scena")])[0]

    cards, sections = {True: [], False: []}, []             # hlavné šablóny, jednoduché prekryvy
    for e in LIBRARY:
        n, name = e["cislo"], html.escape(e["nazov"])
        cards[e["prekryv"] in bm.TEMPLATES].append(f'<a class="card" href="#s{n}"><img src="{data_uri(draw(e, "square"), 560)}" alt="Náčrt šablóny {name}">'
                     f'<div class="info"><div class="name"><span class="num">{n}</span>{name}</div>'
                     f'<p>{html.escape(e["podtitul"])}</p></div></a>')
        body = [f'<div class="head"><span class="num">{n}</span><h2>{name}</h2><span class="sub">{html.escape(e["podtitul"])}</span></div>',
                f'<p>{html.escape(e["kedy"])}</p>',
                f'<p class="sub">V sade: <code>prekryv: {e["prekryv"]}</code>, polia <code>{html.escape(e["polia"])}</code></p>',
                '<h3>Performance Max a Demand Gen (bez tlačidla)</h3><div class="row">']
        body += [figure(draw(e, f), 300, LABEL[f], f"{e['nazov']}, {LABEL[f]}") for f in ASSETS]
        body.append("</div>")
        if e.get("variants"):
            body.append('<h3>Varianty</h3><div class="row">')
            body += [figure(draw(e, "portrait" if "hore" in how else "300x250" if "tlacidlo" in how else "square", extra, photo), 300,
                            f"<b>{code}</b> {html.escape(what)}<br><code>{html.escape(how)}</code>", f"Variant {code}: {what}")
                     for code, what, extra, photo, how in e["variants"]]
            body.append("</div>")
        if e.get("gdn"):
            body.append('<h3>Nahrávané bannery Obsahovej siete (skutočná veľkosť)</h3><div class="row">')
            body += [figure(draw(e, f), 970, f.replace("x", "×"), f"{e['nazov']}, {f}") for f in GDN]
            body.append("</div>")
        sections.append(f'<section id="s{n}">{"".join(body)}<a class="up" href="#hore">Späť na prehľad</a></section>')
    return (f'<!DOCTYPE html>\n<html lang="sk"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="robots" content="noindex"><title>{html.escape(title)}</title><style>{CSS}</style></head><body><main id="hore">'
            f'<h1>{html.escape(title)}</h1><p class="lead">{html.escape(note)}</p>'
            f'<h2 class="group">Šablóny</h2><div class="grid">{"".join(cards[True])}</div>'
            f'<h2 class="group">Jednoduché prekryvy</h2><div class="grid">{"".join(cards[False])}</div>'
            f'{"".join(sections)}</main></body></html>\n')


def main():
    ap = argparse.ArgumentParser(description="Knižnica šablón bannerov (HTML s náčrtmi)")
    ap.add_argument("--client", help="náčrty vo farbách, písme a s logom klienta")
    ap.add_argument("--out", help="iný výstupný súbor")
    args = ap.parse_args()
    note = ("Vyber šablónu podľa čísla, napríklad „sprav sadu v šablóne 3“ alebo „šablóna 2b“. Náčrty ukazujú rozloženie: "
            "fotka, texty a cena sú výplň, ")
    if args.client:
        brand = bm.load_brand(args.client)
        if any(s == "CHYBA" for s, _ in bm.check_brand(args.client, brand)):
            raise SystemExit("Brand manuál má chyby, najprv ich oprav (brand_manual.py check).")
        text = page(brand, args.client, demo_photos(), f"Šablóny bannerov: {brand.get('znacka') or args.client}",
                    note + "farby, písmo a logo sú z brand manuálu klienta.")
        out = bm.brand_dir(args.client) / "sablony.html"
    else:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "brand"
            demo_brand_dir(folder)
            original, bm.brand_dir = bm.brand_dir, lambda client: folder       # neutrálna značka nie je v clients/
            try:
                text = page(DEMO_BRAND, "ukazka", demo_photos(), "Šablóny bannerov",
                            note + "farby, písmo a logo sa pri klientovi vezmú z jeho brand manuálu.")
            finally:
                bm.brand_dir = original
        out = OUT
    out = Path(args.out) if args.out else out
    out.write_text(text, encoding="utf-8")
    print(f"{out} ({len(text) / 1e6:.1f} MB, {len(LIBRARY)} šablón a prekryvov)")


if __name__ == "__main__":
    main()

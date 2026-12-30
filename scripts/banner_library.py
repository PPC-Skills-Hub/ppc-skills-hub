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
import json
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
LABEL = {"square": "Štvorec 1:1", "landscape": "Na šírku 1,91:1", "portrait": "Na výšku 4:5", "vertical": "Na výšku 9:16"}
# „Akú fotku mám?“ na prehľade: fotka alebo ponuka → číslo šablóny
CHOOSE = (("Produkt na bielom pozadí s cenou", 3), ("Produkt na bielom, bez ceny", 6), ("Silná fotka miesta alebo interiéru", 4), ("Človek, služba, realizácia", 5),
          ("Produkt na bielom, dôležité sú jeho vlastnosti", 7), ("Ponuka na dve-tri slová", 2), ("Nadpis má byť čo najvýraznejší", 1))
TEXT = {"nadpis": "Nadpis bannera", "podnadpis": "Podnadpis s jednou výhodou"}
PRODUCT = {"stitok": "Štítok", "nadpis": "Názov produktu", "podnadpis": "parameter 1 · parameter 2", "cena": "99 €",
           "cena_povodna": "129 €", "cena_poznamka": "s DPH"}

# Číslo, názov, pole prekryv v sade, kedy ju použiť, polia sady a obsah náčrtu. variants = tá istá šablóna inak.
LIBRARY = [
    {"cislo": 1, "obsah": "Logo, nadpis, podnadpis, tlačidlo (len v Obsahovej sieti)", "prekryv": "blok", "nazov": "Blok", "podtitul": "výrazné plochy so šikmou hranou",
     "kedy": "Fotka z prostredia alebo realizácie a krátky silný nadpis na veľkej farebnej ploche.",
     "polia": "nadpis, podnadpis, tlacidlo", "banner": TEXT, "tlacidlo": True, "gdn": True,
     "variants": [("1a", "produkt vyrezaný na farebnom podklade", {"rezim": "vyrez"}, "produkt", "rezim: vyrez")]},
    {"cislo": 2, "obsah": "Logo, nadpis, podnadpis, adresa webu, tlačidlo (len v Obsahovej sieti)", "prekryv": "panel", "nazov": "Panel", "podtitul": "pokojná plocha s veľkým nadpisom",
     "kedy": "Ponuka, ktorá sa dá povedať dvomi-tromi slovami. Text fotku neprekrýva.",
     "polia": "nadpis, podnadpis, tlacidlo, web", "banner": TEXT, "tlacidlo": True, "gdn": True,
     "variants": [("2a", "tlačidlo na fotke a adresa webu", {"tlacidlo_na_fotke": True, "web": "www.vasweb.sk"}, "scena",
                   "tlacidlo_na_fotke: true, web"),
                  ("2b", "plocha nad fotkou", {"plocha_hore": True}, "scena", "plocha_hore: true")]},
    {"cislo": 3, "obsah": "Logo, štítok, názov, parametre, cena, prečiarknutá cena, tlačidlo (len v Obsahovej sieti)", "prekryv": "produkt", "nazov": "Produkt", "podtitul": "jeden produkt s parametrami a cenou",
     "kedy": "Konkrétny produkt z e-shopu. Štítok, parametre aj cena sú voliteľné; na dlhší beh radšej bez ceny.",
     "polia": "stitok, nadpis, podnadpis, cena, cena_povodna, cena_poznamka, tlacidlo", "banner": PRODUCT,
     "tlacidlo": True, "gdn": True, "foto": "produkt", "extra": {"rezim": "vyrez"},
     "variants": [("3a", "fotka z prostredia", {"rezim": "cover"}, "scena", "rezim: cover"),
                  ("3b", "bez ceny", {"cena": "", "cena_povodna": "", "cena_poznamka": ""}, "produkt", "bez poľa cena")]},
    {"cislo": 4, "obsah": "Logo, nadpis, podnadpis, cena s poznámkou, tlačidlo (len v Obsahovej sieti)", "prekryv": "karta", "nazov": "Karta", "podtitul": "fotka cez celý banner a texty v karte",
     "kedy": "Silná fotka miesta, interiéru alebo realizácie. Karta zakryje spodok, hlavný motív má byť hore alebo vpravo.",
     "polia": "nadpis, podnadpis, cena, cena_povodna, cena_poznamka, tlacidlo, farba",
     "banner": dict(TEXT, cena="99 €", cena_poznamka="Poznámka k cene"), "tlacidlo": True, "gdn": True,
     "extra": {"stred": [0.53, 0.62]},
     "variants": [("4a", "svetlá karta", {"farba": "pozadie"}, "scena", "farba: pozadie"),
                  ("4b", "bez ceny", {"cena": "", "cena_poznamka": ""}, "scena", "bez poľa cena")]},
    {"cislo": 5, "obsah": "Logo, nadpis, podnadpis, tlačidlo (len v Obsahovej sieti)", "prekryv": "vrstvy", "nazov": "Vrstvy", "podtitul": "farebný podklad a prekrývajúce sa karty",
     "kedy": "Služby, ľudia a realizácie. Fotka ostáva v ráme, ponuka je v dvoch kartách na farbe značky.",
     "polia": "nadpis, podnadpis, tlacidlo, podklad, farba",
     "banner": {"nadpis": "Nadpis bannera", "podnadpis": "Podnadpis alebo jedna výhoda"}, "tlacidlo": True, "gdn": True,
     "variants": [("5a", "svetlý podklad", {"podklad": "#e9ecf8"}, "scena", "podklad: farba"),
                  ("5b", "produkt vyrezaný v ráme", {"rezim": "vyrez"}, "produkt", "rezim: vyrez")]},
    {"cislo": 6, "obsah": "Logo, názov produktu, nadpis, štítok s ponukou, poznámka, tlačidlo (len v Obsahovej sieti)",
     "prekryv": "plagat", "nazov": "Plagát", "podtitul": "jednofarebné pozadie a vyrezaný produkt",
     "kedy": "Jeden produkt vo veľkom na farbe značky, bez ceny. Potrebuje fotku na bielom alebo priehľadnom pozadí.",
     "polia": "podnadpis (názov produktu), nadpis, stitok, poznamka, tlacidlo, podklad, vyrez_diery",
     "banner": {"podnadpis": "Názov produktu", "nadpis": "Nadpis bannera", "stitok": "Štítok s ponukou",
                "poznamka": "Poznámka k ponuke"},
     "tlacidlo": True, "gdn": True, "foto": "produkt",
     "variants": [("6a", "svetlé pozadie", {"podklad": "#e9ecf8"}, "produkt", "podklad: farba"),
                  ("6b", "len nadpis", {"podnadpis": "", "stitok": "", "poznamka": ""}, "produkt", "bez štítka a poznámky")]},
    {"cislo": 7, "obsah": "Logo, nadpis, podnadpis, dva až štyri popisky, tlačidlo (len v Obsahovej sieti)",
     "prekryv": "popisky", "nazov": "Popisky", "podtitul": "produkt a jeho vlastnosti s čiarami",
     "kedy": "Produkt, ktorý treba vysvetliť: materiál, rozmer, funkcia. Potrebuje fotku na bielom alebo priehľadnom pozadí.",
     "polia": "nadpis, podnadpis, popisky (text a bod na fotke), tlacidlo, podklad, vyrez_diery",
     "banner": {"nadpis": "Nadpis bannera", "podnadpis": "Podnadpis s jednou výhodou",
                "popisky": [{"text": "Vlastnosť 1", "bod": [0.46, 0.12]}, {"text": "Vlastnosť 2", "bod": [0.62, 0.30]},
                            {"text": "Vlastnosť 3", "bod": [0.40, 0.58]}, {"text": "Vlastnosť 4", "bod": [0.60, 0.84]}]},
     "tlacidlo": True, "gdn": True, "foto": "produkt",
     "variants": [("7a", "pozadie vo farbe značky", {"podklad": "primarna"}, "produkt", "podklad: primarna"),
                  ("7b", "dva popisky bez čiar", {"popisky": ["Vlastnosť 1", "Vlastnosť 2"]}, "produkt", "popisky bez poľa bod")]},
    {"cislo": "P1", "obsah": "Nadpis, podnadpis, logo", "prekryv": "pruh", "nazov": "Pruh", "podtitul": "farebný pruh s textom a logom",
     "kedy": "Jednoduchá možnosť, keď má fotka ostať takmer celá.",
     "polia": "nadpis, podnadpis, logo", "banner": TEXT},
    {"cislo": "P2", "obsah": "Nálepka, logo", "prekryv": "nalepka", "nazov": "Nálepka", "podtitul": "krátky text v rohu a logo",
     "kedy": "Jedna krátka informácia, najviac asi 15 znakov. Nesmie pôsobiť ako tlačidlo.",
     "polia": "nalepka, nalepka_pozicia, logo", "banner": {"nalepka": "Krátka nálepka", "logo_podklad": True}},
    {"cislo": "P3", "obsah": "Logo", "prekryv": "logo", "nazov": "Len logo", "podtitul": "fotka a logo v rohu",
     "kedy": "Silná fotka, ktorá hovorí sama.", "polia": "logo, logo_podklad", "banner": {"logo_podklad": True}},
    {"cislo": "P4", "obsah": "Nič, len fotka", "prekryv": "ziadny", "nazov": "Čistý orez", "podtitul": "fotka bez textu a loga",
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
    image.save(buf, "WEBP", quality=84, method=4)
    return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()


def banner_for(entry, fmt, extra=None):
    b = {"stred": [0.53, 0.5], **entry["banner"], "id": "x", "prekryv": entry["prekryv"], **entry.get("extra", {})}
    if entry.get("tlacidlo") and fmt in bm.GDN_FORMATS:     # tlačidlo patrí len do nahrávaných bannerov
        b["tlacidlo"] = "Tlačidlo"
    b.update(extra or {})
    return b


CSS = """
:root{--bg:#f6f7f9;--card:#fff;--ink:#1d2433;--muted:#5b6577;--brand:#2f6df6;--brand-d:#1b4fd0;--line:#e6e9ef;--chip:#eef3ff;--stage:#e9edf3}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.6 "Prompt",-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
button{font:inherit;color:inherit;cursor:pointer}
a:focus-visible,button:focus-visible{outline:2px solid var(--brand);outline-offset:2px}
.layout{display:grid;grid-template-columns:232px minmax(0,1fr);gap:36px;max-width:1340px;margin:0 auto;padding:32px 20px 80px}
main{min-width:0}
.toc{position:sticky;top:24px;align-self:start;font-size:14.5px}
.toc-title{font-size:12px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin:20px 0 8px 12px}
.toc a{display:flex;gap:10px;align-items:baseline;padding:7px 12px;border-radius:9px;color:var(--ink);text-decoration:none;line-height:1.35}
.toc a .i{color:var(--muted);font-size:12.5px;width:18px;flex:none;text-align:right}
.toc a:hover{background:#eceff5}
.toc a.active{background:var(--chip);color:var(--brand-d);font-weight:600}.toc a.active .i{color:var(--brand-d)}
h1{margin:0 0 6px;font-size:28px;line-height:1.25;letter-spacing:-.4px}
h2{margin:40px 0 4px;font-size:20px}
p{margin:0}.muted{color:var(--muted)}.lead{font-size:16px;max-width:68ch}
.n{display:inline-flex;align-items:center;justify-content:center;min-width:30px;height:30px;padding:0 7px;background:var(--brand);color:#fff;border-radius:9px;font-size:15px;font-weight:700;flex:none}
.cards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px;margin-top:18px}
.cards.small{grid-template-columns:repeat(4,minmax(0,1fr))}
.pick{display:flex;flex-direction:column;background:var(--card);border:1px solid var(--line);border-radius:14px;overflow:hidden;color:inherit;text-decoration:none;transition:border-color .15s}
.pick:hover{border-color:var(--brand)}
.pick .shot{background:var(--stage);padding:20px}
.pick img{display:block;width:100%;aspect-ratio:1;border-radius:4px}
.pick .txt{padding:16px 18px 18px}
.pick .name{display:flex;align-items:center;gap:10px;font-size:17px;font-weight:600;margin-bottom:6px}
.small .shot{padding:14px}.small .txt{padding:12px 14px 14px}.small .name{font-size:15px;margin-bottom:2px}.small p{font-size:13px}
.choose{grid-column:1/-1;background:var(--chip);border:1px solid #d8e3ff;border-radius:14px;padding:20px}
.choose h3{margin:0 0 8px;font-size:17px}
.choose a{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:11px 0;border-top:1px solid #d8e3ff;color:var(--ink);text-decoration:none;line-height:1.4}
.rows{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:0 32px}
.choose a:hover{color:var(--brand-d)}
.head{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,400px);gap:36px;align-items:start;margin-bottom:24px}
.head .title{display:flex;align-items:center;gap:12px;margin-bottom:8px}.head h1{margin:0}
.head p+p{margin-top:8px}
.ask{background:#0f1626;color:#dce4f5;border-radius:10px;padding:14px 16px}
.ask .say{font-family:"SF Mono",ui-monospace,Menlo,Consolas,monospace;line-height:1.5}
.ask .lab{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;color:#a9b6d0;font-size:13px}
.ask button{background:transparent;border:1px solid #42506e;border-radius:7px;padding:2px 10px;color:#dce4f5;font-size:13px}.ask button:hover{border-color:#7fb0ff}
.viewer{background:var(--card);border:1px solid var(--line);border-radius:14px;overflow:hidden}
.ctl{display:grid;grid-template-columns:84px minmax(0,1fr);gap:12px;align-items:center;padding:14px 20px;border-bottom:1px solid var(--line)}
.ctl>span{color:var(--muted);font-size:13px}
.opts{display:flex;flex-wrap:wrap;gap:8px}
.opts button{background:var(--card);border:1px solid var(--line);border-radius:999px;padding:5px 14px;font-size:14px}
.opts button:hover{border-color:var(--brand)}
.opts button[aria-pressed=true]{background:var(--brand);border-color:var(--brand);color:#fff;font-weight:600}
.opts .sep{flex-basis:100%;height:0}
.group{font-size:13px;color:var(--muted);align-self:center;min-width:210px}
.stage{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;min-height:520px;padding:28px 20px;background:var(--stage)}
.stage img{display:block;max-width:100%;height:auto;box-shadow:0 2px 10px rgba(20,30,60,.14)}
.stage p{font-size:13.5px;color:var(--muted);text-align:center}
details{margin-top:16px;color:var(--muted);font-size:13.5px}summary{cursor:pointer}details p{margin-top:8px}
code{background:#eef1f6;border:1px solid #e1e6ef;border-radius:6px;padding:1px 6px;font-size:13px;font-family:"SF Mono",ui-monospace,Menlo,Consolas,monospace}
.js .view{display:none}.js .view.on{display:block}.view+.view{margin-top:60px}.js .view+.view{margin-top:0}
@media(max-width:1300px){.group{flex-basis:100%;min-width:0}}
@media(max-width:1080px){.cards{grid-template-columns:repeat(2,minmax(0,1fr))}.head{grid-template-columns:1fr;gap:18px}.group{flex-basis:100%;min-width:0}}
@media(max-width:860px){.layout{display:block;padding-top:0}
.toc{top:0;z-index:10;display:flex;gap:6px;overflow-x:auto;background:var(--bg);padding:10px 20px;margin:0 -20px 18px;border-bottom:1px solid var(--line)}
.toc-title{display:none}.toc a{flex:none;white-space:nowrap;background:var(--card);border:1px solid var(--line);padding:6px 11px}.toc a .i{width:auto}.toc a .i:empty{display:none}
.cards.small{grid-template-columns:repeat(2,minmax(0,1fr))}.ctl{grid-template-columns:1fr;gap:8px}}
@media(max-width:560px){.cards{grid-template-columns:1fr}.stage{min-height:360px}}
"""

JS = """
const D=JSON.parse(document.getElementById('data').textContent);
const $=(q,e=document)=>e.querySelector(q),$$=(q,e=document)=>[...e.querySelectorAll(q)];
const state={};history.scrollRestoration='manual';
function draw(id){
  const t=D[id],v=state[id],box=$('#'+id),shots=t.v[v.v].img;
  const same=!shots[v.f],shot=shots[v.f]||t.v[0].img[v.f],f=D.formats[v.f],img=$('.stage img',box);
  img.src=shot;img.width=f.w;img.height=f.h;img.alt='Náčrt šablóny '+t.v[v.v].c+', '+f.l;
  $('.stage p',box).textContent=(f.gdn?'':f.l+' · ')+f.px+' px'+(f.gdn&&img.clientWidth>=f.w?' · skutočná veľkosť':' · zmenšené')+(same&&v.v?' · v tomto formáte vyzerá rovnako ako základná':'');
  $$('[data-v]',box).forEach(b=>b.setAttribute('aria-pressed',b.dataset.v==v.v));
  $$('[data-f]',box).forEach(b=>b.setAttribute('aria-pressed',b.dataset.f===v.f));
  $('.say',box).textContent='Sprav bannery pre <klient> v šablóne '+t.v[v.v].c+', kanál '+(f.gdn?'Obsahová sieť':'Demand Gen')+'.';
}
function show(){
  const id=(location.hash||'#prehlad').slice(1),ok=document.getElementById(id)?id:'prehlad';
  $$('.view').forEach(e=>e.classList.toggle('on',e.id===ok));
  $$('.toc a').forEach(a=>{const on=a.hash==='#'+ok;a.classList.toggle('active',on);on?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current')});
  if(D[ok]&&!state[ok]){state[ok]={v:0,f:'square'};draw(ok)}
  requestAnimationFrame(()=>scrollTo(0,0));
}
document.addEventListener('click',e=>{
  const b=e.target.closest('button');if(!b)return;
  const box=b.closest('.view'),id=box.id;
  if(b.dataset.v!==undefined){state[id].v=+b.dataset.v;draw(id)}
  if(b.dataset.f){state[id].f=b.dataset.f;draw(id)}
  if(b.dataset.copy!==undefined){navigator.clipboard.writeText($('.say',box).textContent).then(()=>{b.textContent='Skopírované';setTimeout(()=>b.textContent='Kopírovať',1500)},()=>{b.textContent='Nepodarilo sa'})}
});
addEventListener('hashchange',show);show();
"""


def page(brand, client, photos, title, note):
    esc = html.escape
    formats = {f: {"l": LABEL.get(f, f.replace("x", " × ")), "gdn": f in GDN,
                   "px": " × ".join(str(n) for n in bm.FORMATS[f]),
                   **dict(zip("wh", bm.FORMATS[f] if f in GDN else
                              [round(n * 520 / max(bm.FORMATS[f])) for n in bm.FORMATS[f]]))} for f in ASSETS + GDN}
    data, views, menu, cards = {"formats": formats}, [], {True: [], False: []}, {True: [], False: []}
    for e in LIBRARY:
        sid, number, name, main = f"s{e['cislo']}", str(e["cislo"]), esc(e["nazov"]), e["prekryv"] in bm.TEMPLATES
        shown = ASSETS + (GDN if e.get("gdn") else ())
        versions = [(number, "Základná", {}, None, "")] + list(e.get("variants", []))
        out, base = [], {}
        for code, what, extra, photo, _ in versions:
            shots = {}
            for f in shown:
                image = bm.render(banner_for(e, f, extra), f, brand, client, photos[photo or e.get("foto", "scena")])[0]
                uri = data_uri(image, max(bm.FORMATS[f]) if f in GDN else 1040 if f == "square" else 900)
                if code == number:
                    base[f] = uri
                    if f == "square":
                        card_image = data_uri(image, 640)
                if code == number or uri != base[f]:        # variant, ktorý sa v tomto formáte nelíši, sa neopakuje
                    shots[f] = uri
            out.append({"c": code, "img": shots})
        data[sid] = {"v": out}
        menu[main].append(f'<a href="#{sid}"><span class="i">{number}</span>{name}</a>')
        cards[main].append(f'<a class="pick" href="#{sid}"><div class="shot"><img src="{card_image}" alt=""></div><div class="txt">'
                           f'<div class="name"><span class="n">{number}</span>{name}</div>'
                           f'<p class="muted">{esc(e["kedy"] if main else e["podtitul"][:1].upper() + e["podtitul"][1:])}</p></div></a>')
        variants = "".join(f'<button type="button" data-v="{i}">{esc(f"{code} {what}" if i else what)}</button>'
                           for i, (code, what, *_) in enumerate(versions))
        pick = lambda names: "".join(f'<button type="button" data-f="{f}">{esc(formats[f]["l"])}</button>' for f in names)
        how = "".join(f" Variant {code}: <code>{esc(h)}</code>." for code, _, _, _, h in versions[1:])
        views.append(
            f'<section class="view" id="{sid}"><div class="head"><div><div class="title"><span class="n">{number}</span><h1>{name}</h1></div>'
            f'<p class="lead">{esc(e["kedy"])}</p><p class="muted">Obsahuje: {esc(e["obsah"][:1].lower() + e["obsah"][1:])}.</p></div>'
            f'<div class="ask"><div class="lab">Napíš Claudovi<button type="button" data-copy>Kopírovať</button></div><div class="say">'
            f'Sprav bannery pre &lt;klient&gt; v šablóne {number}.</div></div></div><div class="viewer">'
            + (f'<div class="ctl"><span>Vzhľad</span><div class="opts">{variants}</div></div>' if len(versions) > 1 else "")
            + f'<div class="ctl"><span>Formát</span><div class="opts"><span class="group">Performance Max a Demand Gen</span>{pick(ASSETS)}'
            + (f'<span class="sep"></span><span class="group">Obsahová sieť, s tlačidlom</span>{pick(GDN)}' if e.get("gdn") else "")
            + f'</div></div><div class="stage"><img src="{base["square"]}" width="520" height="520" alt="Náčrt šablóny {name}"><p></p></div></div>'
            f'<details><summary>Polia v sade</summary><p><code>prekryv: {e["prekryv"]}</code> a <code>{esc(e["polia"])}</code>.{how}</p></details></section>')
    rows = "".join(f'<a href="#s{n}"><span>{esc(what)}</span><span class="n">{n}</span></a>' for what, n in CHOOSE)
    overview = (f'<section class="view" id="prehlad"><h1>{esc(title)}</h1><p class="lead muted">{esc(note)}</p>'
                f'<div class="cards">{"".join(cards[True])}<div class="choose"><h3>Neviem, ktorú vybrať</h3><div class="rows">{rows}</div></div></div>'
                f'<h2>Jednoduché prekryvy</h2><p class="muted">Keď má fotka hovoriť sama a stačí pridať málo. Len pre Performance Max a Demand Gen.</p>'
                f'<div class="cards small">{"".join(cards[False])}</div></section>')
    return ('<!DOCTYPE html>\n<html lang="sk"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="robots" content="noindex"><title>{esc(title)}</title>'
            '<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
            '<link href="https://fonts.googleapis.com/css2?family=Prompt:wght@400;600;700&display=swap" rel="stylesheet">'
            f'<style>{CSS}</style><script>document.documentElement.className="js"</script></head><body><div class="layout">'
            f'<nav class="toc" aria-label="Šablóny"><a href="#prehlad"><span class="i"></span>Prehľad</a><div class="toc-title">Šablóny</div>{"".join(menu[True])}'
            f'<div class="toc-title">Jednoduché prekryvy</div>{"".join(menu[False])}</nav><main>{overview}{"".join(views)}</main></div>'
            f'<script type="application/json" id="data">{json.dumps(data, ensure_ascii=False, separators=(",", ":"))}</script><script>{JS}</script></body></html>\n')


def main():
    ap = argparse.ArgumentParser(description="Knižnica šablón bannerov (HTML s náčrtmi)")
    ap.add_argument("--client", help="náčrty vo farbách, písme a s logom klienta")
    ap.add_argument("--out", help="iný výstupný súbor")
    args = ap.parse_args()
    note = "Klikni na šablónu a pozri si ju v každom formáte. Claudovi potom stačí napísať jej číslo. Fotka a texty sú výplň, "
    if args.client:
        brand = bm.load_brand(args.client)
        if any(s == "CHYBA" for s, _ in bm.check_brand(args.client, brand)):
            raise SystemExit("Brand manuál má chyby, najprv ich oprav (brand_manual.py check).")
        text = page(brand, args.client, demo_photos(), f"Šablóny bannerov: {brand.get('znacka') or args.client}",
                    note + "farby, písmo a logo sú klientove.")
        out = bm.brand_dir(args.client) / "sablony.html"
    else:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "brand"
            demo_brand_dir(folder)
            original, bm.brand_dir = bm.brand_dir, lambda client: folder       # neutrálna značka nie je v clients/
            try:
                text = page(DEMO_BRAND, "ukazka", demo_photos(), "Šablóny bannerov",
                            note + "farby, písmo a logo budú klientove.")
            finally:
                bm.brand_dir = original
        out = OUT
    out = Path(args.out) if args.out else out
    out.write_text(text, encoding="utf-8")
    print(f"{out} ({len(text) / 1e6:.1f} MB, {len(LIBRARY)} šablón a prekryvov)")


if __name__ == "__main__":
    main()

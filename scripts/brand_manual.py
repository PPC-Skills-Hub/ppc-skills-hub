#!/usr/bin/env python3
"""
Brand manuál klienta – ľahká verzia pre bannery do PMax a Demand Gen (príkaz /bannery, krok 1).

Manuál je priečinok clients/<klient>/brand/: brand.json (farby, písma, tvar rohov, logá, pravidlá „vždy / nikdy“),
súbory loga, písma a brand-karta.html na odsúhlasenie klientom. Číta ho scripts/banner_maker.py. Nie je to
prieskum značky: persóny, konkurencia a tón textov patria do brief.md.

Použitie:
  python3 scripts/brand_manual.py scan --client <klient> --url https://web.sk
        # návrh z webu: najčastejšie farby a písma zo štýlov, kandidáti na logo → brand/navrh.json (nič neprepíše)
  python3 scripts/brand_manual.py import --client <klient> --from <priečinok s brand-research-brief.json>
        # prevzatie hotového manuálu z iného nástroja (farby, písma, logá); do brand.json zapíše zdroj a dátum
  python3 scripts/brand_manual.py fonts --client <klient>
        # stiahne písma z brand.json (rodiny Google Fonts, licencia OFL) do brand/fonts/
  python3 scripts/brand_manual.py check --client <klient>
        # overí brand.json: farby, súbory loga a písem, kontrast textu na farbách značky
  python3 scripts/brand_manual.py card --client <klient>
        # vytvorí brand/brand-karta.html (paleta, písma, logá, ukážky prekryvov, pravidlá)

Účty klientov skript nečíta ani nemení. `scan` a `fonts` idú na sieť (web klienta, github.com/google/fonts),
ostatné príkazy sú lokálne. Platené služby nepoužíva.
"""
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)
import argparse
import html
import json
import re
import shutil
import sys
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urljoin, urlparse

ROOT = Path(__file__).resolve().parent.parent
COLOR_KEYS = ("primarna", "akcent", "text", "pozadie", "zlava")
LOGO_KEYS = ("farebne", "biele", "stvorec", "stvorec_biele")
CONTRAST_MIN = 4.5              # WCAG AA pre bežný text; pod ním je text na farbe zle čitateľný
SCAN_CSS_FILES = 6              # koľko súborov štýlov najviac stiahnuť pri scan
SCAN_TIMEOUT = 20
UA = "Mozilla/5.0 (compatible; brand-manual/1.0)"
FONTS_BASE = "https://raw.githubusercontent.com/google/fonts/main"
WEIGHT_NAMES = {300: "Light", 400: "Regular", 500: "Medium", 600: "SemiBold", 700: "Bold", 800: "ExtraBold"}
# Farby, ktoré má v štýloch takmer každý web a o značke nič nehovoria.
NEUTRAL = {"#ffffff", "#000000", "#fff", "#000"}
GENERIC_FONTS = {"sans-serif", "serif", "monospace", "inherit", "initial", "system-ui", "arial", "helvetica",
                 "helvetica neue", "times new roman", "georgia", "verdana", "tahoma", "segoe ui", "roboto mono",
                 "courier new", "-apple-system", "blinkmacsystemfont", "apple color emoji", "segoe ui emoji",
                 "segoe ui symbol", "noto color emoji", "fontawesome", "font awesome 5 free", "font awesome 6 free",
                 "font awesome 5 brands", "font awesome 6 brands", "icomoon", "dashicons", "unset", "cursive"}


# ---------- farby ----------

def norm_hex(value):
    """'#FFF' / 'fff' / '#0073BA' → '#0073ba'; None, ak to nie je hex farba."""
    v = (value or "").strip().lower().lstrip("#")
    if re.fullmatch(r"[0-9a-f]{3}", v):
        v = "".join(c * 2 for c in v)
    return "#" + v if re.fullmatch(r"[0-9a-f]{6}", v) else None


def hex_rgb(value):
    v = norm_hex(value)
    if not v:
        raise ValueError(f"neplatná farba: {value!r}")
    return tuple(int(v[i:i + 2], 16) for i in (1, 3, 5))


def luminance(rgb):
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a, b):
    """Kontrastný pomer dvoch farieb (hex) podľa WCAG, 1–21."""
    la, lb = luminance(hex_rgb(a)), luminance(hex_rgb(b))
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def text_on(background, dark="#222222"):
    """Biely alebo tmavý text na danom podklade: ten s vyšším kontrastom. Vracia (farba, kontrast)."""
    white, ink = contrast("#ffffff", background), contrast(dark, background)
    return ("#ffffff", white) if white >= ink else (dark, ink)


def is_grey(value, tolerance=18):
    r, g, b = hex_rgb(value)
    return max(r, g, b) - min(r, g, b) <= tolerance


# ---------- čítanie štýlov webu ----------

HEX_RE = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
FONT_RE = re.compile(r"font-family\s*:\s*([^;}{]+)", re.I)


def css_colors(css):
    """Počet výskytov hex farieb v štýloch (normalizované)."""
    return Counter(c for c in (norm_hex(m) for m in HEX_RE.findall(css)) if c)


def css_fonts(css):
    """Počet výskytov rodín písma; všeobecné a ikonové rodiny sa nerátajú."""
    out = Counter()
    for decl in FONT_RE.findall(css):
        for name in decl.split(","):
            n = re.sub(r"\s*!important$", "", name.strip(), flags=re.I).strip("'\" ")
            # krátke názvy (lg, fa…) sú ikonové písma knižníc, nie písmo značky
            if len(n) >= 3 and not n.startswith("var(") and n.lower() not in GENERIC_FONTS:
                out[n] += 1
    return out


def suggest_palette(colors):
    """Z počtov farieb navrhne úlohy: primárna = najčastejšia sýta farba, akcent = druhá sýta dosť odlišná,
    text = najčastejšia tmavá sivá. Je to návrh na posúdenie, nie rozhodnutie."""
    vivid = [(c, n) for c, n in colors.most_common() if c not in NEUTRAL and not is_grey(c)]
    greys = [(c, n) for c, n in colors.most_common() if c not in NEUTRAL and is_grey(c)]
    out = {"pozadie": "#ffffff"}
    if vivid:
        out["primarna"] = vivid[0][0]
        p = hex_rgb(vivid[0][0])
        for c, _ in vivid[1:]:
            if sum(abs(a - b) for a, b in zip(hex_rgb(c), p)) > 150:
                out["akcent"] = c
                break
    dark = [c for c, _ in greys if luminance(hex_rgb(c)) < 0.15]
    out["text"] = dark[0] if dark else "#222222"
    return out


def logo_candidates(page, base_url):
    """Adresy obrázkov, ktoré vyzerajú ako logo (slovo „logo“ v značke img), bez duplicít, v poradí výskytu."""
    out = []
    for tag in re.findall(r"<img\b[^>]*>", page, flags=re.I):
        if "logo" not in tag.lower():
            continue
        m = re.search(r"""\b(?:data-src|src)\s*=\s*["']([^"']+)["']""", tag, flags=re.I)
        if m and not m.group(1).startswith("data:"):
            url = urljoin(base_url, html.unescape(m.group(1)))
            if url not in out:
                out.append(url)
    return out


def scan_site(url, http=None):
    """Stiahne stránku a jej štýly (rovnaká doména alebo CDN z odkazu) a vráti návrh palety, písem a loga."""
    import requests
    http = http or requests.Session()
    resp = http.get(url, headers={"User-Agent": UA}, timeout=SCAN_TIMEOUT)
    resp.raise_for_status()
    page = resp.text
    css = "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", page, flags=re.S | re.I))
    css += "\n" + " ".join(re.findall(r"""style\s*=\s*["']([^"']+)["']""", page, flags=re.I))
    links = re.findall(r"""<link\b[^>]*rel\s*=\s*["']?stylesheet["']?[^>]*>""", page, flags=re.I)
    fetched = []
    for tag in links:
        m = re.search(r"""href\s*=\s*["']([^"']+)["']""", tag, flags=re.I)
        if not m or len(fetched) >= SCAN_CSS_FILES:
            continue
        href = urljoin(resp.url, html.unescape(m.group(1)))
        try:
            r = http.get(href, headers={"User-Agent": UA}, timeout=SCAN_TIMEOUT)
            if r.ok:
                css += "\n" + r.text
                fetched.append(href)
        except requests.RequestException:
            continue
        time.sleep(0.5)
    colors, fonts = css_colors(css), css_fonts(css)
    google_fonts = sorted({f.replace("+", " ") for tag in links
                           for f in re.findall(r"family=([A-Za-z0-9+ ]+)", html.unescape(tag))})
    return {"url": resp.url, "css_subory": fetched, "farby_navrh": suggest_palette(colors),
            "farby_pocty": colors.most_common(15), "pisma_pocty": fonts.most_common(8),
            "google_fonts_v_odkazoch": google_fonts, "logo_kandidati": logo_candidates(page, resp.url)[:8]}


# ---------- brand.json ----------

def brand_dir(client):
    return ROOT / "clients" / client / "brand"


def load_brand(client):
    path = brand_dir(client) / "brand.json"
    if not path.is_file():
        raise SystemExit(f"Chýba {path.relative_to(ROOT)}. Založ ho: brand_manual.py import alebo scan "
                         f"(postup: operations/playbooks/bannery-skill.md, krok 1).")
    return json.loads(path.read_text(encoding="utf-8"))


def save_brand(client, brand):
    d = brand_dir(client)
    d.mkdir(parents=True, exist_ok=True)
    (d / "brand.json").write_text(json.dumps(brand, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return d / "brand.json"


def font_family(description):
    """Z voľného popisu písma vytiahne rodinu: 'Poppins (Google Fonts, váhy 400/600)' → 'Poppins';
    'Montserrat / Hind Siliguri' → 'Montserrat'."""
    name = re.split(r"[(/,;—–]| - ", description or "")[0].strip()
    return name or None


def from_generator(brief, source, today):
    """Z podkladu značky iného nástroja (brand-research-brief.json) zloží náš brand.json. Preberá len vizuálny
    systém; texty, persóny a fakty ostávajú v zdroji."""
    vs, ident = brief.get("visual_system", {}), brief.get("brand_identity", {})
    colors = {"primarna": norm_hex(vs.get("primary_color_hex")), "akcent": norm_hex(vs.get("accent_color_hex")),
              "text": norm_hex(vs.get("ink_color_hex")) or "#222222",
              "pozadie": norm_hex(vs.get("secondary_color_hex")) or "#ffffff",
              "zlava": norm_hex(vs.get("sale_color_hex"))}
    shapes = (vs.get("ui_shapes") or "").lower()
    sharp = any(w in shapes[:40] for w in ("hranat", "sharp", "ostr"))
    return {
        "znacka": ident.get("name") or "", "web": brief.get("_meta", {}).get("url") or "",
        "zdroj": {"typ": "prevzaté", "cesta": str(source), "prevzate": today,
                  "poznamka": "Platí zdroj. Pri zmene manuálu v zdroji prevezmi znova (brand_manual.py import)."},
        "farby": {k: v for k, v in colors.items() if v},
        "pisma": {"nadpis": {"rodina": font_family(vs.get("primary_font")), "vaha": 600},
                  "text": {"rodina": font_family(vs.get("secondary_font")), "vaha": 400}},
        "rohy": 0.0 if sharp else 0.35,
        "loga": {}, "logo_verzie": "obe", "vzdy": [], "nikdy": [], "nikdy_v_texte": [],
    }


def copy_logos(src_dir, dst_dir):
    """Skopíruje známe súbory loga a vráti ich mapu pre brand.json."""
    names = {"farebne": "logo.png", "biele": "logo-white.png", "stvorec": "logo-square.png",
             "stvorec_biele": "logo-square-white.png"}
    out = {}
    dst_dir.mkdir(parents=True, exist_ok=True)
    for key, name in names.items():
        if (src_dir / name).is_file():
            shutil.copy2(src_dir / name, dst_dir / name)
            out[key] = name
    return out


def font_file_candidates(family, weight):
    """Kde hľadať písmo v repozitári google/fonts: statický rez, potom variabilný súbor."""
    slug = re.sub(r"[^a-z0-9]", "", family.lower())
    compact = family.replace(" ", "")
    wname = WEIGHT_NAMES.get(weight, "Regular")
    return [(f"{FONTS_BASE}/ofl/{slug}/{compact}-{wname}.ttf", f"{compact}-{wname}.ttf", False),
            (f"{FONTS_BASE}/ofl/{slug}/static/{compact}-{wname}.ttf", f"{compact}-{wname}.ttf", False),
            (f"{FONTS_BASE}/ofl/{slug}/{compact}%5Bwght%5D.ttf", f"{compact}-variable.ttf", True),
            (f"{FONTS_BASE}/ofl/{slug}/{compact}%5Bwdth,wght%5D.ttf", f"{compact}-variable.ttf", True),
            (f"{FONTS_BASE}/apache/{slug}/{compact}-{wname}.ttf", f"{compact}-{wname}.ttf", False),
            (f"{FONTS_BASE}/apache/{slug}/{compact}%5Bwght%5D.ttf", f"{compact}-variable.ttf", True),
            (f"{FONTS_BASE}/apache/{slug}/{compact}%5Bwdth,wght%5D.ttf", f"{compact}-variable.ttf", True)]


def download_fonts(client, brand, http=None):
    """Stiahne písma z brand.json do brand/fonts/ a zapíše názvy súborov. Vracia zoznam riadkov na výpis."""
    import requests
    http = http or requests.Session()
    fdir = brand_dir(client) / "fonts"
    fdir.mkdir(parents=True, exist_ok=True)
    lines = []
    for role, spec in brand.get("pisma", {}).items():
        family, weight = spec.get("rodina"), int(spec.get("vaha", 400))
        if not family:
            lines.append(f"  {role}: rodina nie je zadaná")
            continue
        if spec.get("subor") and (fdir / spec["subor"]).is_file():
            lines.append(f"  {role}: {spec['subor']} už je stiahnutý")
            continue
        for url, name, variable in font_file_candidates(family, weight):
            r = http.get(url, headers={"User-Agent": UA}, timeout=SCAN_TIMEOUT)
            if r.ok and r.content[:4] in (b"\x00\x01\x00\x00", b"OTTO", b"true"):
                (fdir / name).write_bytes(r.content)
                spec["subor"], spec["variabilne"] = name, variable
                lic = url.rsplit("/", 1)[0].replace("/static", "") + "/" + ("OFL.txt" if "/ofl/" in url else "LICENSE.txt")
                lr = http.get(lic, headers={"User-Agent": UA}, timeout=SCAN_TIMEOUT)
                if lr.ok:
                    (fdir / f"{family.replace(' ', '')}-LICENCIA.txt").write_bytes(lr.content)
                lines.append(f"  {role}: {family} {weight} → fonts/{name}" + (" (variabilné)" if variable else ""))
                break
        else:
            lines.append(f"  {role}: {family} sa v github.com/google/fonts nenašlo. Súbor .ttf daj ručne do "
                         f"brand/fonts/ a jeho názov zapíš do brand.json (pisma.{role}.subor).")
    return lines


def check_brand(client, brand):
    """Nálezy k brand.json: [(závažnosť, text)]. CHYBA zastaví skladač bannerov, POZOR je na posúdenie."""
    d, out = brand_dir(client), []
    colors = brand.get("farby", {})
    for key in ("primarna", "text", "pozadie"):
        if not norm_hex(colors.get(key)):
            out.append(("CHYBA", f"farby.{key} chýba alebo nie je hex farba"))
    for key, val in colors.items():
        if key not in COLOR_KEYS:
            out.append(("POZOR", f"farby.{key}: neznáma úloha (známe: {', '.join(COLOR_KEYS)})"))
        elif val and not norm_hex(val):
            out.append(("CHYBA", f"farby.{key}: {val!r} nie je hex farba"))
    for key in ("primarna", "akcent", "zlava"):
        if norm_hex(colors.get(key)):
            col, ratio = text_on(colors[key], norm_hex(colors.get("text")) or "#222222")
            if ratio < CONTRAST_MIN:
                out.append(("POZOR", f"farby.{key} {colors[key]}: najlepší text ({col}) má kontrast {ratio:.1f} : 1, "
                                     f"pod {CONTRAST_MIN} : 1. Na tejto farbe text nedávaj alebo len veľký."))
    logos = brand.get("loga", {})
    if not logos.get("farebne") and not logos.get("biele"):
        out.append(("CHYBA", "loga: chýba farebné aj biele logo (PNG s priehľadným pozadím)"))
    for key, name in logos.items():
        if key not in LOGO_KEYS:
            out.append(("POZOR", f"loga.{key}: neznámy kľúč (známe: {', '.join(LOGO_KEYS)})"))
        elif not (d / name).is_file():
            out.append(("CHYBA", f"loga.{key}: súbor brand/{name} neexistuje"))
    if logos.get("farebne") and not logos.get("biele"):
        out.append(("POZOR", "loga: chýba biela verzia, na tmavej fotke alebo farebnom pruhu logo nebude čitateľné"))
    for role in ("nadpis", "text"):
        spec = brand.get("pisma", {}).get(role) or {}
        if not spec.get("subor"):
            out.append(("CHYBA", f"pisma.{role}: písmo nie je stiahnuté (brand_manual.py fonts --client {client})"))
        elif not (d / "fonts" / spec["subor"]).is_file():
            out.append(("CHYBA", f"pisma.{role}: súbor brand/fonts/{spec['subor']} neexistuje"))
    if brand.get("logo_verzie", "obe") not in ("obe", "farebne", "biele"):
        out.append(("CHYBA", "logo_verzie: povolené hodnoty sú obe, farebne, biele"))
    if not 0 <= float(brand.get("rohy", 0)) <= 0.5:
        out.append(("CHYBA", "rohy: hodnota má byť 0 (hranaté) až 0.5 (úplne oblé)"))
    if not brand.get("nikdy"):
        out.append(("POZOR", "nikdy: žiadne pravidlo. Doplň aspoň to, čo klient v obrázkoch nechce "
                             "(ceny, zľavy, cudzie značky); kontrola bannerov ho neskôr číta."))
    return out


# ---------- brand karta ----------

def render_card(client, brand, samples=()):
    """HTML jednej stránky na odsúhlasenie: logá, paleta, písma, ukážky prekryvov, pravidlá. samples = cesty
    k PNG ukážkam vzhľadom na brand/ (vyrába ich banner_maker.py samples)."""
    e = html.escape
    colors, fonts, logos = brand.get("farby", {}), brand.get("pisma", {}), brand.get("loga", {})
    names = {"primarna": "Primárna", "akcent": "Akcent", "text": "Text", "pozadie": "Pozadie", "zlava": "Zľavy"}
    faces = "".join(
        f"@font-face{{font-family:'bm-{role}';src:url('fonts/{e(spec['subor'])}');font-weight:100 900;}}"
        for role, spec in fonts.items() if spec.get("subor"))
    swatches = "".join(
        f"<div class='sw'><div class='chip' style='background:{e(v)}'></div><b>{names.get(k, k)}</b>"
        f"<span>{e(v.upper())}</span></div>" for k, v in colors.items() if norm_hex(v))
    primary = norm_hex(colors.get("primarna")) or "#333333"
    logo_boxes = ""
    allowed = brand.get("logo_verzie", "obe")          # verziu, ktorú klient v reklamách nechce, karta neukazuje
    for key, bg in (("farebne", "#ffffff"), ("stvorec", "#f2f2f2"), ("biele", primary), ("stvorec_biele", primary)):
        if logos.get(key) and (allowed == "obe" or key.endswith("biele") == (allowed == "biele")):
            logo_boxes += f"<div class='logo' style='background:{bg}'><img src='{e(logos[key])}' alt='logo'></div>"
    type_rows = "".join(
        f"<div class='type'><span>{'Nadpis' if role == 'nadpis' else 'Text'} · {e(str(spec.get('rodina')))} "
        f"{e(str(spec.get('vaha', '')))}</span><p style=\"font-family:'bm-{role}';font-weight:{int(spec.get('vaha', 400))};"
        f"font-size:{'34px' if role == 'nadpis' else '20px'}\">Príliš žltý kôň úpel ďábelské ódy 0123456789</p></div>"
        for role, spec in fonts.items())
    sample_html = "".join(f"<img src='{e(str(s))}' alt='ukážka prekryvu'>" for s in samples)
    rules = ""
    for title, key, mark in (("Vždy", "vzdy", "✓"), ("Nikdy", "nikdy", "✕")):
        items = "".join(f"<li><b>{mark}</b> {e(t)}</li>" for t in brand.get(key, []))
        rules += f"<div><h3>{title}</h3><ul>{items or '<li>(nezadané)</li>'}</ul></div>"
    src = brand.get("zdroj", {})
    # Karta ide klientovi: bez cesty k zdroju na disku (tá je v brand.json).
    note = (f"Podľa platného manuálu značky, stav k {e(str(src.get('prevzate', '')))}."
            if src.get("typ") == "prevzaté" else f"Zostavené z webu {e(brand.get('web', ''))}.")
    radius = int(float(brand.get("rohy", 0)) * 40)
    return f"""<!DOCTYPE html>
<html lang="sk"><head><meta charset="utf-8"><title>Brand karta – {e(brand.get('znacka') or client)}</title>
<style>{faces}
body{{font-family:'bm-text',system-ui,sans-serif;color:{e(norm_hex(colors.get('text')) or '#222')};margin:40px auto;
max-width:1000px;padding:0 24px;line-height:1.45}}
h1{{font-family:'bm-nadpis';margin:0 0 4px}} h2{{font-size:13px;letter-spacing:.14em;text-transform:uppercase;
margin:36px 0 12px;border-top:3px solid {primary};padding-top:14px}} h3{{margin:0 0 6px}}
.row{{display:flex;gap:16px;flex-wrap:wrap}} .sw{{width:150px;font-size:13px}} .sw span{{display:block;color:#777}}
.chip{{height:70px;border-radius:10px;border:1px solid #ddd;margin-bottom:6px}}
.logo{{flex:1;min-width:200px;height:130px;display:flex;align-items:center;justify-content:center;border-radius:10px;
border:1px solid #ddd}} .logo img{{max-width:70%;max-height:70%}}
.type span{{font-size:12px;color:#777;text-transform:uppercase;letter-spacing:.08em}} .type p{{margin:2px 0 14px}}
.samples img{{max-width:100%;border:1px solid #ddd;margin-bottom:12px}}
.rules{{display:grid;grid-template-columns:1fr 1fr;gap:24px}} ul{{list-style:none;padding:0;margin:0}} li{{margin:4px 0}}
.shape{{display:inline-block;background:{primary};color:{text_on(primary)[0]};padding:10px 22px;
border-radius:{radius}px;font-family:'bm-nadpis'}} .note{{color:#777;font-size:13px}}
</style></head><body>
<h1>{e(brand.get('znacka') or client)}</h1>
<div class="note">Brand karta pre bannery v Google Ads. {note}</div>
<h2>Logo</h2><div class="row">{logo_boxes or '(logo chýba)'}</div>
<h2>Farby</h2><div class="row">{swatches}</div>
<h2>Písmo</h2>{type_rows}
<h2>Tvar</h2><span class="shape">Nálepka a pruh</span>
<span class="note"> rohy {float(brand.get('rohy', 0)):.2f} (0 = hranaté, 0.5 = úplne oblé)</span>
<h2>Ukážky prekryvov</h2><div class="samples">{sample_html or '<span class="note">Ukážky vytvorí banner_maker.py samples.</span>'}</div>
<h2>Pravidlá</h2><div class="rules">{rules}</div>
</body></html>
"""


# ---------- príkazy ----------

def cmd_scan(args):
    data = scan_site(args.url)
    d = brand_dir(args.client)
    d.mkdir(parents=True, exist_ok=True)
    (d / "navrh.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Web: {data['url']} | súborov štýlov: {len(data['css_subory'])}")
    print("Návrh palety (na posúdenie, nie rozhodnutie):")
    for k, v in data["farby_navrh"].items():
        print(f"  {k}: {v}")
    print("Najčastejšie farby v štýloch: " + ", ".join(f"{c} ({n}×)" for c, n in data["farby_pocty"][:10]))
    print("Písma v štýloch: " + (", ".join(f"{f} ({n}×)" for f, n in data["pisma_pocty"]) or "nenašli sa"))
    if data["google_fonts_v_odkazoch"]:
        print("Google Fonts v odkazoch stránky: " + ", ".join(data["google_fonts_v_odkazoch"]))
    print("Kandidáti na logo:")
    for u in data["logo_kandidati"] or ["  (žiadny obrázok so slovom logo; vypýtaj si logo od klienta)"]:
        print(f"  {u}")
    print(f"\nUložené: {(d / 'navrh.json').relative_to(ROOT)}. Farby porovnaj so stránkou očami: štýly šablóny "
          f"e-shopu obsahujú aj farby, ktoré značka nepoužíva. brand.json zapíš až po posúdení.")


def cmd_import(args):
    src = Path(args.source).expanduser()
    brief_path = src / "brand-research-brief.json" if src.is_dir() else src
    if not brief_path.is_file():
        raise SystemExit(f"Nenašiel som {brief_path}. Zadaj priečinok s brand-research-brief.json.")
    target = brand_dir(args.client) / "brand.json"
    old = json.loads(target.read_text(encoding="utf-8")) if target.is_file() else {}
    if old and old.get("zdroj", {}).get("typ") != "prevzaté" and not args.force:
        raise SystemExit(f"{target.relative_to(ROOT)} už existuje a nie je prevzatý z iného nástroja. "
                         f"Prepísať ho môžeš s --force.")
    brand = from_generator(json.loads(brief_path.read_text(encoding="utf-8")), brief_path.parent,
                           time.strftime("%Y-%m-%d"))
    brand["loga"] = copy_logos(brief_path.parent, brand_dir(args.client))
    for key in ("vzdy", "nikdy", "nikdy_v_texte"):      # ručne doplnené pravidlá sa pri opätovnom prevzatí nestratia
        brand[key] = old.get(key, [])
    brand["logo_verzie"] = old.get("logo_verzie", "obe")
    for role, spec in old.get("pisma", {}).items():     # už stiahnuté písmo tej istej rodiny ostáva
        if spec.get("subor") and brand["pisma"].get(role, {}).get("rodina") == spec.get("rodina"):
            brand["pisma"][role] = spec
    path = save_brand(args.client, brand)
    print(f"Prevzaté z {brief_path}\n  farby: {brand['farby']}\n  písma: "
          f"{brand['pisma']['nadpis']['rodina']} / {brand['pisma']['text']['rodina']}\n  logá: "
          f"{', '.join(brand['loga'].values()) or 'žiadne'}\nUložené: {path.relative_to(ROOT)}")
    print("Ďalej: brand_manual.py fonts, doplň „vzdy“ a „nikdy“ z brand karty zdroja, potom check a card.")


def cmd_fonts(args):
    brand = load_brand(args.client)
    print("Písma:")
    for line in download_fonts(args.client, brand):
        print(line)
    save_brand(args.client, brand)


def cmd_check(args):
    findings = check_brand(args.client, load_brand(args.client))
    for sev, text in findings:
        print(f"  {sev}: {text}")
    errors = sum(1 for s, _ in findings if s == "CHYBA")
    print(f"Brand manuál {args.client}: {errors} chýb, {len(findings) - errors} upozornení.")
    return 1 if errors else 0


def cmd_card(args):
    brand = load_brand(args.client)
    d = brand_dir(args.client)
    samples = sorted(p.relative_to(d) for p in (d / "ukazky").glob("*.png")) if (d / "ukazky").is_dir() else []
    out = d / "brand-karta.html"
    out.write_text(render_card(args.client, brand, samples), encoding="utf-8")
    print(f"Brand karta: {out.relative_to(ROOT)} ({len(samples)} ukážok prekryvov)")


def main():
    ap = argparse.ArgumentParser(description="Brand manuál klienta pre bannery (ľahká verzia)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("scan", cmd_scan), ("import", cmd_import), ("fonts", cmd_fonts), ("check", cmd_check),
                     ("card", cmd_card)):
        p = sub.add_parser(name)
        p.add_argument("--client", required=True, help="priečinok klienta v clients/")
        p.set_defaults(fn=fn)
        if name == "scan":
            p.add_argument("--url", required=True)
        if name == "import":
            p.add_argument("--from", dest="source", required=True,
                           help="priečinok s brand-research-brief.json a súbormi loga")
            p.add_argument("--force", action="store_true", help="prepíš aj manuál, ktorý nebol prevzatý")
    args = ap.parse_args()
    if urlparse(getattr(args, "url", "https://x")).scheme not in ("http", "https"):
        raise SystemExit("--url musí začínať http:// alebo https://")
    sys.exit(args.fn(args) or 0)


if __name__ == "__main__":
    main()

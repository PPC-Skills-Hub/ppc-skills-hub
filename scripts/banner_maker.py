#!/usr/bin/env python3
"""
Skladač bannerov z fotiek klienta pre Performance Max, Demand Gen a nahrávané bannery Obsahovej siete
(príkaz /bannery, krok 2).

Fotku klienta oreže do rozmerov Google Ads a pridá prekryv podľa brand manuálu (scripts/brand_manual.py):
farebný pruh s textom a logom, nálepku s logom, len logo, nič, alebo šablónu: blok (logo na svetlej ploche, text
a tlačidlo na farebnej ploche so šikmou hranou), panel (jednofarebná plocha s logom, veľkým nadpisom, podnadpisom
a tlačidlom vo farbe akcentu) produkt (fotka produktu s logom, štítok, názov, parametre, cena a tlačidlo), karta (fotka cez celý banner, logo
na plôške a texty v samostatnej karte), vrstvy (farebný podklad, fotka v zaoblenom ráme a cez ňu prekrývajúce sa
karty s nadpisom a podnadpisom) či plagat (jednofarebné pozadie a vyrezaný produkt, nadpis, štítok s ponukou) či popisky (vyrezaný produkt a okolo
neho krátke vlastnosti s čiarou k miestu, ktorého sa týkajú). Šablóny volia rozloženie podľa pomeru strán. Obrázky negeneruje, len skladá; žiadna
platená služba. Účty nečíta ani nemení, nahratie do účtu je samostatný krok po schválení.

Použitie:
  python3 scripts/banner_maker.py build --client <klient> --set <sada> [--only <id>]
        # podľa clients/<klient>/brand/sady/<sada>.json vyrobí obrázky do clients/<klient>/creatives/<kanál>/,
        # skontroluje ich a zapíše náhľad clients/<klient>/creatives/nahlad-<sada>.html
        # s --only vyrobí len jeden banner a zapíše náhľad nahlad-ciastkovy/<sada>/<id>.html, náhľad sady ostane
  python3 scripts/banner_maker.py check --client <klient> --set <sada>
        # len kontrola sady a textov, nič nevyrába
  python3 scripts/banner_maker.py samples --client <klient>
        # ukážky prekryvov na neutrálnom podklade do brand/ukazky/ (pre brand kartu)

Sada (JSON): {"kanal": "pmax" | "demand-gen" | "gdn", "formaty": [...], "bannery": [{"id", "fotka", "rezim": "cover" |
"contain" | "vyrez" (len blok a produkt; "vyrez_diery": true vyreže aj uzavreté biele miesta), "stred": [x, y], "prekryv": "pruh" | "nalepka" | "logo" | "ziadny" | "blok" | "panel" | "produkt" | "karta" | "vrstvy" | "plagat" | "popisky", "nadpis", "podnadpis", "nalepka",
"tlacidlo" (len šablóny), "tlacidlo_na_fotke": true, "plocha_hore": true, "web" (len panel),
"stitok", "cena", "cena_povodna", "cena_poznamka", "stitok_farba", "poznamka" (len plagat), "popisky": [{"text", "bod": [x, y]}] (len popisky; bod = miesto na celej fotke, podiely 0–1), "podklad": farba z manuálu alebo "#rrggbb" (len produkt; ceny aj karta),
"farba": "primarna" | "akcent" | "zlava" | "pozadie", "text_farba", "formaty": [...], "logo": "bottom-left" | "bottom-right" | "top-left" | "top-right" |
"none", "logo_podklad": true, "nalepka_pozicia": "top-left" | "top-right", "pozadie": "#ffffff"}]}. Vzor: operations/bannery/sada-vzor.json.

Pravidlá Googlu (overené 9. 12. 2026 na stránkach pomocníka, čísla pri konštantách):
  - rozmery a 5 MB: support.google.com/google-ads/answer/14530211 (PMax), /answer/17140672 (Demand Gen);
  - PMax: „Content needs to be in the center 80% of the image“, prekryvy povolené, odporúčaný aspoň jeden obrázok
    bez prekryvu na pomer strán;
  - zásady: obrázok musí vyplniť plochu, nečitateľný text a rozmazaný obrázok sa zamietajú
    (support.google.com/adspolicy/answer/14848199), samostatné tlačidlá bez kontextu a priehľadné pozadie tiež
    (/answer/15937463).
  Najvyšší podiel textu v obrázku Google neuvádza; prah podielu prekryvu, najmenšie písmo a bezpečná zóna
  formátu 9:16 sú naše hodnoty (konštanty nižšie), nie pravidlo Googlu.
"""
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)
import argparse
import html
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from brand_manual import (ROOT, brand_dir, check_brand, contrast, hex_rgb, load_brand, luminance,  # noqa: E402
                          norm_hex, text_on)

# Odporúčané rozmery Googlu (answer/14530211 a answer/17140672). vertical (9:16) má len Demand Gen.
FORMATS = {"landscape": (1200, 628), "square": (1200, 1200), "portrait": (960, 1200), "vertical": (1080, 1920)}
FILE_PREFIX = {"landscape": "landscape", "square": "square", "portrait": "portrait-4x5", "vertical": "portrait-9x16"}
# Nahrávané obrázkové reklamy v Obsahovej sieti (kanál gdn): presné rozmery v pixeloch, súbor do 150 kB
# („Max. size 150KB“, formáty GIF, JPG, PNG; support.google.com/google-ads/answer/1722096, overené 9. 12. 2026).
# Výber zo zoznamu rozmerov na tej stránke, nie celý zoznam.
GDN_FORMATS = {"300x600": (300, 600), "160x600": (160, 600), "300x250": (300, 250), "336x280": (336, 280),
               "970x250": (970, 250), "728x90": (728, 90), "320x100": (320, 100)}
FORMATS.update(GDN_FORMATS)
FILE_PREFIX.update({k: f"gdn-{k}" for k in GDN_FORMATS})
GDN_MAX_BYTES = 150 * 1024
BUTTON_RADIUS = 0.45                    # zaoblenie tlačidla ako podiel zaoblenia z manuálu (rohy)
GDN_MIN_TEXT_PX = 12                    # najmenšie písmo v nahrávanom banneri, vo všetkých šablónach (naša hodnota)
COMPACT_LOGO = 1.6                      # logo s menším pomerom strán (štvorcové, okrúhle) sa kreslí vyššie,
COMPACT_LOGO_GROW = 1.55                # inak by pri rovnakej výške vyšlo oproti logu na šírku drobné
CHANNEL_FORMATS = {"pmax": ("landscape", "square", "portrait"),
                   "demand-gen": ("landscape", "square", "portrait", "vertical"),
                   "gdn": tuple(GDN_FORMATS)}
MAX_FILE_BYTES = 5 * 1024 * 1024        # „Maximum file size of 5 MB“
MAX_PER_FORMAT = 20                     # „up to 20“ obrázkov na pomer strán
# Bezpečná zóna (x0, y0, x1, y1) ako podiel plochy. PMax: stredných 80 % (Google). 9:16: spodných ~20 % a pravých
# ~15 % prekrývajú tlačidlá YouTube (naša hodnota zo skillu Demand Gen; Google dáva len šablóny PNG).
SAFE = {"default": (0.10, 0.10, 0.90, 0.90), "vertical": (0.08, 0.12, 0.85, 0.80)}
GDN_MARGIN = 0.04                       # nahrávaný banner sa neorezáva, stačí okraj (podiel kratšej strany)
BAND = {"landscape": (0.70, 1.0), "square": (0.76, 1.0), "portrait": (0.78, 1.0), "vertical": (0.58, 0.80)}
BLOK_LOGO_TOP = {"default": 0.05, "vertical": 0.08}    # šablóna blok: horný okraj loga vo formátoch podkladov (podiel
                                                        # výšky). Vyššie než bezpečná zóna, kontrola to uvedie ako INFO.
STACKED_BAND = ("vertical",)            # formáty, kde je v pruhu logo pod textom, nie vedľa neho
LOGO_POINT_CONTRAST = 1.5               # bod obrysu loga s nižším kontrastom voči podkladu nevidno (naša hodnota)
LOGO_LOST_SHARE = 0.30                  # logo splýva, keď nevidno aspoň toľko z jeho obrysu (naša hodnota)
# Naše prahy (nie pravidlá Googlu):
MIN_TEXT_SHARE = 0.032                  # najmenšie písmo ako podiel kratšej strany (20 px pri 628)
OVERLAY_SHARE_INFO = 0.40               # prekryv nad 40 % plochy: fotka už nie je hlavný obsah
BLANK_SHARE_WARN = 0.50                 # režim contain: pozadie okolo fotky nad polovicu plochy
UPSCALE_WARN, UPSCALE_ERROR = 1.0, 1.5  # zväčšenie fotky nad jej veľkosť = rozmazanie
EDGE_DIFF_WARN = 24                     # rozdiel farby okraja fotky a pozadia (0–255), od ktorého vidno rám
CONTRAST_MIN = 4.5
BUTTON_WHITE_MIN = 2.9                  # šablóna panel: od tohto kontrastu má tlačidlo biely text, aj keď tmavý má o málo
                                        # vyšší; text je v tučnom písme nadpisu (naša hodnota)
# Predložky a spojka aj, ktoré v šablóne panel neostávajú na konci riadka ani samy („Brány / na mieru“). SK a CZ.
PREPOSITIONS = ("na", "do", "od", "po", "zo", "ze", "so", "se", "vo", "ve", "ku", "ke", "za", "pre", "pro", "pri", "bez", "aj")
CONTRAST_LARGE, LARGE_TEXT_PX = 3.0, 24  # WCAG AA pre veľký text
JPEG_QUALITY = 92
TEMPLATES = ("blok", "panel", "produkt", "karta", "vrstvy", "plagat", "popisky")           # šablóny: rozloženie podľa pomeru strán, vlastné kreslenie
PRODUCT_FIELDS = ("stitok", "cena", "cena_povodna", "cena_poznamka")      # polia s cenou: šablóny produkt a karta
PRICE_TEMPLATES = ("produkt", "karta")
PRODUCT_WEIGHT = 700                    # váha názvu a ceny, keď je písmo nadpisu variabilné (inak váha z manuálu)
CUT_TINT = 0.30                         # to isté pri vyrezanom produkte (rezim vyrez)
CUT_WHITE = 14                          # rozdiel od bielej (0–255), do ktorého je bod pozadie
SHADOW_DARKEST = 130                    # tieň vo fotke končí v hrane tmavšej než toto (0–255)
SHADOW_STEP = 44                        # väčší skok medzi susednými bodmi už nie je tieň, ale hrana
SHADOW_MIN_PX = 5                       # kratší prechod je len vyhladený okraj produktu
CUT_MIN_SHARE = 0.35                    # menší podiel produktu v jeho obdĺžniku = vyrezanie zobralo aj produkt
PRODUCT_TINT = 0.10                     # podiel primárnej farby v podklade pod produktom (rezim contain)
CALLOUTS_MIN, CALLOUTS_MAX = 2, 4       # šablóna popisky: počet popiskov (naša hodnota, viac už nečitateľné)
CALLOUT_CHARS = 24                      # dlhší popisok sa v malých formátoch nezmestí (naša hodnota)
CALLOUT_TINT = 0.16                     # podiel primárnej farby v predvolenom svetlom pozadí šablóny popisky
CALLOUT_PRODUCT_MIN = 0.05              # menší podiel produktu v banneri = upozornenie (naša hodnota)
CUT_TEMPLATES = ("blok", "produkt", "vrstvy", "plagat", "popisky")        # šablóny, ktoré vedia rezim vyrez
OVERLAYS = ("pruh", "nalepka", "logo", "ziadny") + TEMPLATES
LOGO_POS = ("bottom-left", "bottom-right", "top-left", "top-right", "none")
# Slová, pri ktorých nálepka pôsobí ako tlačidlo (zásada „Misleading ad design“: samostatné tlačidlá bez kontextu).
BUTTON_WORDS = ("kupit", "kup teraz", "klikni", "kliknite", "stiahnut", "stiahni", "prehrat", "objednat",
                "zobrazit", "nakupovat", "koupit", "klikněte", "stahnout", "download", "play", "buy now", "click",
                "megveszem", "kattints", "letoltes")
BUTTON_SYMBOLS = "→►▶➜➔»›"
PHONE_RE = re.compile(r"(?:\+|00)?\d(?:[ /.-]?\d){8,}")       # deväť a viac číslic s bežnými oddeľovačmi
NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFKD", (text or "").lower()) if not unicodedata.combining(c))


# ---------- geometria (čisté funkcie, testované bez obrázkov) ----------

def cover_box(src, target, focus=(0.5, 0.5)):
    """Výrez zo zdroja (w, h) v pomere cieľa, čo najväčší, so stredom čo najbližšie k focus (podiely 0–1).
    Vracia (left, top, right, bottom) v pixeloch zdroja a mierku zväčšenia (>1 = fotka je malá)."""
    sw, sh = src
    tw, th = target
    ratio = tw / th
    cw, ch = (sw, sw / ratio) if sw / sh <= ratio else (sh * ratio, sh)
    left = min(max(focus[0] * sw - cw / 2, 0), sw - cw)
    top = min(max(focus[1] * sh - ch / 2, 0), sh - ch)
    return (round(left), round(top), round(left + cw), round(top + ch)), tw / cw


def contain_box(src, area):
    """Fotka (w, h) vpísaná celá do plochy area (x0, y0, x1, y1) v pixeloch, vycentrovaná.
    Vracia (x0, y0, x1, y1) a mierku."""
    sw, sh = src
    ax0, ay0, ax1, ay1 = area
    scale = min((ax1 - ax0) / sw, (ay1 - ay0) / sh)
    w, h = sw * scale, sh * scale
    x0, y0 = ax0 + ((ax1 - ax0) - w) / 2, ay0 + ((ay1 - ay0) - h) / 2
    return (round(x0), round(y0), round(x0 + w), round(y0 + h)), scale


def safe_px(fmt, size):
    w, h = size
    if fmt in GDN_FORMATS:
        m = max(4, round(GDN_MARGIN * min(w, h) * (2 if min(w, h) < 200 else 1)))
        return (m, m, w - m, h - m)
    z = SAFE["vertical"] if fmt == "vertical" else SAFE["default"]
    return (round(z[0] * w), round(z[1] * h), round(z[2] * w), round(z[3] * h))


def band_px(fmt, size):
    """Pruh (celá šírka) a jeho vnútorná zóna pre text a logo, ktorá leží v bezpečnej zóne."""
    w, h = size
    y0, y1 = round(BAND[fmt][0] * h), round(BAND[fmt][1] * h)
    sx0, _, sx1, sy1 = safe_px(fmt, size)
    pad = round(0.025 * min(w, h))
    return (0, y0, w, y1), (sx0, y0 + pad, sx1, min(y1, sy1) - (pad if y1 <= sy1 else 0))


def inside(box, zone, tolerance=1):
    return (box[0] >= zone[0] - tolerance and box[1] >= zone[1] - tolerance
            and box[2] <= zone[2] + tolerance and box[3] <= zone[3] + tolerance)


def area(box):
    return max(0, box[2] - box[0]) * max(0, box[3] - box[1])


def wrap_lines(text, max_width, measure, max_lines=2, bind=()):
    """Zalomí text po slovách do šírky; measure(text) → šírka v px. None, ak sa do max_lines nezmestí.
    bind = ďalšie slová (malými písmenami), ktoré musia ostať v riadku s nasledujúcim slovom; s ním neostáva samo
    v riadku ani posledné slovo do troch znakov."""
    lines, cur = [], ""
    words = []
    for word in text.split():                       # jednopísmenová predložka alebo spojka neostáva na konci riadka
        last = words[-1].split(" ")[-1] if words else ""
        if (len(last) == 1 and last.isalpha()) or (last and last.lower() in bind):
            words[-1] += " " + word
        else:
            words.append(word)
    if bind and len(words) > 1 and len(words[-1]) <= 3:    # krátke posledné slovo („RAL“) neostáva samo v riadku
        words[-2:] = [" ".join(words[-2:])]
    for word in words:
        trial = f"{cur} {word}".strip()
        if measure(trial) <= max_width:
            cur = trial
        else:
            if not cur or measure(word) > max_width:
                return None
            lines.append(cur)
            cur = word
    lines.append(cur)
    return lines if len(lines) <= max_lines else None


def fit_text(text, max_width, max_height, start_px, min_px, measure_at, max_lines=2, line_gap=1.18):
    """Najväčšie písmo od start_px po min_px, pri ktorom sa text zmestí. measure_at(px) → funkcia šírky.
    Vracia (px, riadky) alebo None."""
    px = int(start_px)
    while px >= int(min_px):
        lines = wrap_lines(text, max_width, measure_at(px), max_lines)
        if lines and len(lines) * px * line_gap <= max_height:
            return px, lines
        px -= 1
    return None


PARTIAL_DIR = "nahlad-ciastkovy"      # náhľady behov s --only, oddelene od náhľadov celých sád


def slug(text):
    """Časť názvu súboru: malé písmená bez diakritiky, všetko ostatné ako pomlčka."""
    return re.sub(r"[^a-z0-9]+", "-", fold(str(text))).strip("-")


def output_name(fmt, set_name, banner_id):
    return f"{FILE_PREFIX[fmt]}-{slug(set_name)}-{slug(banner_id)}.jpg"


# ---------- kontrola textov ----------

def panel_layout(size):
    """Rozloženie šablóny panel: stacked (fotka hore, plocha dole), side (plocha vľavo), strip (pás).
    Štvorec je stacked: vedľa plochy by ostal na fotku úzky pás a motív by bol odrezaný."""
    r = size[0] / size[1]
    return "stacked" if r <= 1.05 else "side" if r <= 3 else "strip"


def blok_layout(size):
    """Rozloženie šablóny blok podľa pomeru strán: stacked (logo hore, text dole), side (text vľavo), strip (pás)."""
    r = size[0] / size[1]
    return "stacked" if r <= 1.25 else "side" if r <= 3 else "strip"


def callouts(b):
    """Popisky bannera ako [(text, bod alebo None)]; v sade môže byť popisok text alebo {"text", "bod"}."""
    raw = b.get("popisky")
    out = []
    for c in raw if isinstance(raw, list) else []:
        text, point = (c.get("text"), c.get("bod")) if isinstance(c, dict) else (c, None)
        if isinstance(text, str) and text.strip():
            out.append((text.strip(), tuple(point) if valid_point(point) else None))
    return out


def valid_point(point):
    return (isinstance(point, (list, tuple)) and len(point) == 2
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1 for v in point))


def banner_texts(b):
    fields = ("nadpis", "podnadpis", "nalepka", "tlacidlo", "poznamka") + PRODUCT_FIELDS
    return [t for t in (b.get(k) for k in fields) if t] + [t for t, _ in callouts(b)]


def check_callouts(b):
    """Nálezy k poľu popisky: [(závažnosť, text)]."""
    raw = b.get("popisky")
    if b.get("prekryv") != "popisky":
        return [("POZOR", "pole popisky číta len šablóna popisky")] if raw else []
    if not isinstance(raw, list) or len(callouts(b)) != len(raw):
        return [("CHYBA", "šablóna popisky potrebuje pole popisky: zoznam textov alebo {\"text\", \"bod\"}, žiadny prázdny")]
    out = []
    if not CALLOUTS_MIN <= len(raw) <= CALLOUTS_MAX:
        out.append(("CHYBA", f"popiskov musí byť {CALLOUTS_MIN} až {CALLOUTS_MAX}, v sade je {len(raw)}"))
    if any(isinstance(c, dict) and c.get("bod") is not None and not valid_point(c["bod"]) for c in raw):
        out.append(("CHYBA", "bod popisku musí byť [x, y], podiely fotky od 0 do 1"))
    for text, _ in callouts(b):
        if len(text) > CALLOUT_CHARS:
            out.append(("POZOR", f"popisok „{text}“ má {len(text)} znakov, drž ho do {CALLOUT_CHARS}: inak v malých "
                                 f"formátoch vypadne"))
    missing = [t for t, point in callouts(b) if point is None]
    if missing:
        out.append(("INFO", f"bez poľa bod, teda bez čiary k produktu: {', '.join(missing)}"))
    return out


def unverified_numbers(texts, facts):
    """Čísla z textov bannera, ktoré nie sú v podkladoch (brief, brand). Vracia zoznam čísel na overenie."""
    known = set(NUMBER_RE.findall((facts or "").replace(" ", " ")))
    known |= {k.replace(",", ".") for k in known} | {k.replace(".", ",") for k in known}
    out = []
    for t in texts:
        for n in NUMBER_RE.findall(t):
            if n not in known and n not in out:
                out.append(n)
    return out


def button_like(text):
    """Text nálepky, ktorý pôsobí ako tlačidlo: výzva na klik alebo šípka."""
    f = fold(text)
    return any(s in (text or "") for s in BUTTON_SYMBOLS) or any(
        re.search(rf"\b{re.escape(w)}\b", f) for w in BUTTON_WORDS)


def banned_hits(texts, brand):
    """Výrazy z brand.json („nikdy_v_texte“), ktoré sa v textoch bannera nachádzajú."""
    hits = []
    for pattern in brand.get("nikdy_v_texte", []):
        if any(fold(pattern) in fold(t) for t in texts) and pattern not in hits:
            hits.append(pattern)
    return hits


def check_spec(spec, brand, facts, photo_exists=lambda p: True):
    """Nálezy k sade pred výrobou: [(závažnosť, id bannera alebo '-', text)]."""
    out = []
    channel = spec.get("kanal")
    if channel not in CHANNEL_FORMATS:
        return [("CHYBA", "-", f"kanal musí byť jeden z {', '.join(CHANNEL_FORMATS)}")]
    formats = spec.get("formaty") or list(CHANNEL_FORMATS[channel])
    for f in formats:
        if f not in FORMATS:
            out.append(("CHYBA", "-", f"neznámy formát {f!r} (známe: {', '.join(FORMATS)})"))
        elif f not in CHANNEL_FORMATS[channel]:
            out.append(("CHYBA", "-", f"formát {f} kanál {channel} nemá (9:16 je len v Demand Gen)"))
    banners = spec.get("bannery") or []
    if not banners:
        out.append(("CHYBA", "-", "sada nemá žiadny banner"))
    if len(banners) > MAX_PER_FORMAT:
        out.append(("CHYBA", "-", f"{len(banners)} bannerov: Google berie najviac {MAX_PER_FORMAT} obrázkov na pomer strán"))
    ids = [b.get("id") for b in banners]
    for i in {i for i in ids if ids.count(i) > 1}:
        out.append(("CHYBA", str(i), "id sa v sade opakuje, súbory by sa prepísali"))
    # Súbor sa volá podľa upraveného id (output_name): rôzne id s rovnakým výsledkom by sa na disku prepísali.
    by_slug = {}
    for i in dict.fromkeys(i for i in ids if i):
        by_slug.setdefault(slug(i), []).append(str(i))
    for name, same in by_slug.items():
        if not name:
            out.append(("CHYBA", same[0], "id nemá žiadne písmeno ani číslicu, z ktorých by vznikol názov súboru"))
        elif len(same) > 1:
            out.append(("CHYBA", same[0], f"id {', '.join(repr(x) for x in same)} dajú rovnaký názov súboru "
                                          f"(…-{name}.jpg), obrázky by sa prepísali. Premenuj jedno z nich"))
    for b in banners:
        bid = str(b.get("id") or "?")
        ov = b.get("prekryv", "ziadny")
        if not b.get("id") or not b.get("fotka"):
            out.append(("CHYBA", bid, "chýba id alebo fotka"))
        elif not photo_exists(b["fotka"]):
            out.append(("CHYBA", bid, f"fotka {b['fotka']} v creatives/ nie je"))
        for f in b.get("formaty") or []:
            if f not in formats:
                out.append(("CHYBA", bid, f"formát {f} nie je medzi formátmi sady"))
        if ov not in OVERLAYS:
            out.append(("CHYBA", bid, f"prekryv {ov!r} nepoznám (známe: {', '.join(OVERLAYS)})"))
        if b.get("rezim", "cover") not in ("cover", "contain", "vyrez"):
            out.append(("CHYBA", bid, "rezim musí byť cover, contain alebo vyrez"))
        if b.get("rezim") == "vyrez" and ov not in CUT_TEMPLATES:
            out.append(("CHYBA", bid, f"rezim vyrez vedia len šablóny {', '.join(CUT_TEMPLATES)}"))
        if ov in ("plagat", "popisky") and b.get("rezim", "vyrez") != "vyrez":
            out.append(("CHYBA", bid, f"šablóna {ov} kladie na farbu vyrezaný produkt, rezim musí byť vyrez (alebo chýbať)"))
        if b.get("poznamka") and ov != "plagat":
            out.append(("POZOR", bid, "pole poznamka číta len šablóna plagat"))
        out += [(s, bid, t) for s, t in check_callouts(b)]
        if ov == "karta" and b.get("rezim", "cover") != "cover":
            out.append(("CHYBA", bid, "šablóna karta má fotku cez celý banner, potrebuje fotku z prostredia a rezim cover"))
        if b.get("logo", "bottom-left") not in LOGO_POS:
            out.append(("CHYBA", bid, f"logo musí byť jedno z {', '.join(LOGO_POS)}"))
        if b.get("text_farba") and b["text_farba"] not in brand.get("farby", {}):
            out.append(("CHYBA", bid, f"text_farba {b['text_farba']!r} v brand.json nie je"))
        if b.get("farba", "akcent" if ov == "nalepka" and "akcent" in brand.get("farby", {}) else "primarna") \
                not in brand.get("farby", {}):
            out.append(("CHYBA", bid, f"farba {b.get('farba')!r} v brand.json nie je"))
        if ov in ("pruh",) + TEMPLATES and not b.get("nadpis"):
            out.append(("CHYBA", bid, f"prekryv {ov} potrebuje nadpis"))
        if channel == "gdn" and ov not in TEMPLATES:
            out.append(("CHYBA", bid, f"kanál gdn (nahrávané bannery) vie len šablóny ({', '.join(TEMPLATES)})"))
        if ov in TEMPLATES and b.get("tlacidlo") and channel != "gdn":
            out.append(("POZOR", bid, "tlačidlo v obrázku pre PMax a Demand Gen: Google samostatné tlačidlá v obrázkoch "
                                      "podkladov zamieta, tlačidlo k reklame pridáva sám. Zváž banner bez poľa tlacidlo"))
        for key in ("tlacidlo_na_fotke", "plocha_hore", "web"):
            if b.get(key) and ov != "panel":
                out.append(("POZOR", bid, f"pole {key} číta len šablóna panel"))
        if b.get("stitok_farba") and b["stitok_farba"] not in brand.get("farby", {}):
            out.append(("CHYBA", bid, f"stitok_farba {b['stitok_farba']!r} v brand.json nie je"))
        if b.get("podklad") and ov not in CUT_TEMPLATES:
            out.append(("POZOR", bid, f"pole podklad čítajú len šablóny {', '.join(CUT_TEMPLATES)}"))
        for key in PRODUCT_FIELDS + ("stitok_farba",):
            if b.get(key) and not (ov == "produkt" or ov == "karta" and key.startswith("cena")
                                      or ov == "plagat" and key.startswith("stitok")):
                out.append(("POZOR", bid, f"pole {key} číta len šablóna produkt" + (" (a karta)" if key.startswith("cena") else "")))
        if b.get("podklad") and not (b["podklad"] in brand.get("farby", {}) or norm_hex(b["podklad"])):
            out.append(("CHYBA", bid, f"podklad {b['podklad']!r} nie je farba z brand.json ani #rrggbb"))
        if ov in PRICE_TEMPLATES and (b.get("cena_povodna") or b.get("cena_poznamka")) and not b.get("cena"):
            out.append(("CHYBA", bid, "cena_povodna a cena_poznamka potrebujú pole cena"))
        if ov in PRICE_TEMPLATES and b.get("cena"):
            out.append(("POZOR", bid, f"cena „{b['cena']}“ v obrázku sa sama nezmení: over ju v deň výroby a banner vypni, "
                                      f"keď sa cena zmení alebo sa produkt vypredá"))
        if ov in PRICE_TEMPLATES and b.get("cena_povodna"):
            out.append(("POZOR", bid, "prečiarknutá cena musí byť najnižšia cena za 30 dní pred zľavou (pravidlo EÚ "
                                      "o zľavách): over ju v histórii cien"))
        if b.get("tlacidlo") and ov not in TEMPLATES:
            out.append(("POZOR", bid, f"prekryv {ov} tlačidlo nekreslí, pole tlacidlo je zbytočné"))
        if ov == "nalepka" and not b.get("nalepka"):
            out.append(("CHYBA", bid, "prekryv nalepka potrebuje text nalepka"))
        if ov in ("logo", "ziadny") and banner_texts(b):
            out.append(("POZOR", bid, f"prekryv {ov} texty nepoužije, v sade sú zbytočne"))
        texts = banner_texts(b) if ov in ("pruh", "nalepka") + TEMPLATES else []
        if ov == "nalepka" and button_like(b.get("nalepka")):
            out.append(("CHYBA", bid, f"nálepka „{b['nalepka']}“ pôsobí ako tlačidlo (výzva na klik alebo šípka); "
                                      f"Google samostatné tlačidlá v obrázku zamieta"))
        for hit in banned_hits(texts, brand):
            out.append(("CHYBA", bid, f"text obsahuje „{hit}“, čo brand manuál zakazuje (nikdy_v_texte)"))
        nums = unverified_numbers(texts, facts)
        if nums:
            out.append(("POZOR", bid, f"čísla {', '.join(nums)} nie sú v briefe ani v brand manuáli: over pred "
                                      f"schválením (cena, zľava, termín)"))
        for t in texts:
            if PHONE_RE.search(t):
                out.append(("POZOR", bid, f"„{t}“: telefónne číslo Google v texte reklamy zakazuje (adspolicy/answer/"
                                          f"14848200), pre obrázok sme výslovné pravidlo nenašli. Radšej asset volania"))
            if t.strip().endswith("!") or "!!" in t:
                out.append(("POZOR", bid, f"„{t}“: výkričník pôsobí krikľavo, zváž text bez neho"))
            if t.isupper() and len(t) > 12:
                out.append(("POZOR", bid, f"„{t}“: celý text veľkými písmenami, horšie sa číta"))
    plain = [b for b in banners if b.get("prekryv", "ziadny") == "ziadny"]
    if channel == "pmax" and banners and not plain:
        out.append(("INFO", "-", "žiadny banner bez prekryvu: Google pri PMax odporúča aspoň jeden obrázok bez "
                                 "prekryvu na každý pomer strán"))
    return out


# ---------- kreslenie (Pillow) ----------

def load_font(brand, client, role, px, weight=None):
    """Písmo roly z manuálu; weight prebije váhu (len pri variabilnom písme)."""
    from PIL import ImageFont
    spec = brand["pisma"][role]
    font = ImageFont.truetype(str(brand_dir(client) / "fonts" / spec["subor"]), px)
    if spec.get("variabilne"):
        try:
            axes = font.get_variation_axes()
            values = [a["default"] for a in axes]
            for i, a in enumerate(axes):
                tag = a.get("name")
                tag = tag.decode() if isinstance(tag, bytes) else str(tag)
                if "eight" in tag:
                    values[i] = min(max(int(weight or spec.get("vaha", 400)), a["minimum"]), a["maximum"])
            font.set_variation_by_axes(values)
        except (OSError, AttributeError):
            pass
    return font


def measurer(brand, client, role, weight=None):
    cache = {}

    def at(px):
        font = cache.setdefault(px, load_font(brand, client, role, px, weight))
        return lambda text: font.getlength(text)
    return at


def pixels(im):
    """Body obrázka ako zoznam; Pillow 12 premenoval getdata na get_flattened_data."""
    return getattr(im, "get_flattened_data", None)() if hasattr(im, "get_flattened_data") else im.getdata()


def logo_lost(logo, background_rgb):
    """Podiel obrysu loga (0–1), ktorý na podklade splýva (kontrast pod LOGO_POINT_CONTRAST). Meria sa obrys,
    nie priemer jasu: viacfarebné logo môže na podklade stratiť názov, hoci značka ostane viditeľná, a biele
    písmo vnútri farebného znaku sa na bielom podklade nestráca."""
    from PIL import ImageFilter
    im = logo.copy()
    im.thumbnail((96, 96))
    alpha = im.getchannel("A")
    inner = alpha.filter(ImageFilter.MinFilter(5))             # bod je na obryse, ak má do 2 bodov priehľadného suseda
    bg = luminance(background_rgb)
    edge = [luminance((r, g, b)) for (r, g, b, a), i in zip(pixels(im), pixels(inner)) if a > 128 and i <= 128]
    if not edge:
        return 0.0
    return sum((max(lum, bg) + 0.05) / (min(lum, bg) + 0.05) < LOGO_POINT_CONTRAST for lum in edge) / len(edge)


def logo_image(brand, client, background_rgb, square=False):
    """Logo, ktorého na podklade splýva najmenšia časť (farebné alebo biele). None, ak manuál logo nemá."""
    from PIL import Image
    logos, d = brand.get("loga", {}), brand_dir(client)
    pairs = (("stvorec", "stvorec_biele") if square and logos.get("stvorec") else ("farebne", "biele"))
    allowed = brand.get("logo_verzie", "obe")              # „farebne“ / „biele“ = klient chce len jednu verziu
    pairs = tuple(k for k in pairs if allowed == "obe" or k.endswith("biele") == (allowed == "biele"))
    options = [Image.open(d / logos[k]).convert("RGBA") for k in pairs if logos.get(k) and (d / logos[k]).is_file()]
    if not options:
        return None
    return min(options, key=lambda im: logo_lost(im, background_rgb))


def logo_grow(brand, client, background_rgb):
    """Násobok výšky loga podľa tvaru: štvorcové a okrúhle logo vyššie (COMPACT_LOGO_GROW), na šírku 1."""
    logo = logo_image(brand, client, background_rgb)
    return COMPACT_LOGO_GROW if logo is not None and logo.width / logo.height < COMPACT_LOGO else 1.0


def logo_lost_on(brand, client, background_rgb):
    """Podiel obrysu vybranej verzie loga, ktorý na podklade splýva (logo_lost); None bez loga."""
    logo = logo_image(brand, client, background_rgb)
    return None if logo is None else logo_lost(logo, background_rgb)


def default_band_color(banner, brand, client):
    """Farba pruhu, keď ju sada neurčí: primárna; ak by na nej logo splývalo (klient má len farebné logo),
    pruh je vo farbe pozadia a text v primárnej."""
    if banner.get("logo", "bottom-right") == "none":
        return "primarna"
    lost = logo_lost_on(brand, client, hex_rgb(brand["farby"]["primarna"]))
    return "pozadie" if lost is not None and lost >= LOGO_LOST_SHARE and brand["farby"].get("pozadie") else "primarna"


def band_ink(banner, colors, fill):
    """Farba textu na pruhu: zadaná (text_farba), inak primárna, ak je na pruhu čitateľná (svetlý pruh),
    inak biela alebo farba textu podľa kontrastu. Vracia (hex, kontrast)."""
    wanted = norm_hex(colors.get(banner.get("text_farba") or ""))
    if wanted:
        return wanted, contrast(wanted, fill)
    primary = norm_hex(colors.get("primarna"))
    if primary and primary != fill and contrast(primary, fill) >= CONTRAST_MIN:
        return primary, contrast(primary, fill)
    return text_on(fill, norm_hex(colors.get("text")) or "#222222")


def paste_logo(canvas, logo, box):
    """Vloží logo vpísané do box (x0, y0, x1, y1), zarovnané podľa toho, kde box leží. Vracia skutočný obdĺžnik."""
    from PIL import Image
    bw, bh = box[2] - box[0], box[3] - box[1]
    scale = min(bw / logo.width, bh / logo.height)
    w, h = max(1, round(logo.width * scale)), max(1, round(logo.height * scale))
    logo = logo.resize((w, h), Image.LANCZOS)
    x = box[0] if box[0] < canvas.width / 2 else box[2] - w
    y = box[1] + (bh - h) // 2
    canvas.alpha_composite(logo, (x, y))
    return (x, y, x + w, y + h)


def mean_rgb(im, box):
    patch = im.convert("RGB").crop(box).resize((1, 1))
    return patch.getpixel((0, 0))


def edge_diff(photo, background_rgb):
    """Najväčší rozdiel medzi farbou okraja fotky a pozadím (0–255): vysoký = okolo fotky bude vidno rám."""
    w, h = photo.size
    t = max(2, min(w, h) // 50)
    worst = 0
    for box in ((0, 0, w, t), (0, h - t, w, h), (0, 0, t, h), (w - t, 0, w, h)):
        rgb = mean_rgb(photo, box)
        worst = max(worst, max(abs(a - b) for a, b in zip(rgb, background_rgb)))
    return worst


def draw_text_block(draw, lines, font, x, y, fill, line_gap=1.18):
    for i, line in enumerate(lines):
        draw.text((x, y + round(i * font.size * line_gap)), line, font=font, fill=fill)


def render(banner, fmt, brand, client, photo):
    """Zloží jeden banner. Vracia (obrázok RGB, info): info = obdĺžniky prekryvu a čísla pre kontrolu."""
    from PIL import Image, ImageDraw
    size = FORMATS[fmt]
    w, h = size
    short = min(w, h)
    overlay = banner.get("prekryv", "ziadny")
    colors = brand["farby"]
    bg_rgb = hex_rgb(banner.get("pozadie") or colors.get("pozadie") or "#ffffff")
    canvas = Image.new("RGBA", size, bg_rgb + (255,))
    info = {"format": fmt, "boxes": [], "content_boxes": [], "text_px": [], "findings": []}
    safe = safe_px(fmt, size)
    if overlay == "blok":
        return render_blok(banner, fmt, brand, client, photo)
    if overlay == "panel":
        return render_panel(banner, fmt, brand, client, photo)
    if overlay == "produkt":
        return render_produkt(banner, fmt, brand, client, photo)
    if overlay == "karta":
        return render_karta(banner, fmt, brand, client, photo)
    if overlay == "vrstvy":
        return render_vrstvy(banner, fmt, brand, client, photo)
    if overlay == "plagat":
        return render_plagat(banner, fmt, brand, client, photo)
    if overlay == "popisky":
        return render_popisky(banner, fmt, brand, client, photo)
    band, band_zone = band_px(fmt, size)

    # 1) fotka
    src = photo.convert("RGB")
    if banner.get("rezim", "cover") == "cover":
        # Pruh pri spodnom okraji fotku zakrýva, preto sa orezáva len do plochy nad ním (stred ostane viditeľný).
        visible = (w, band[1]) if overlay == "pruh" and band[3] >= h else size
        box, scale = cover_box(src.size, visible, tuple(banner.get("stred", (0.5, 0.5))))
        canvas.paste(src.crop(box).resize(visible, Image.LANCZOS), (0, 0))
        info["photo_box"] = (0, 0, visible[0], visible[1])
    else:
        pad = round(0.04 * short)                  # fotka môže ísť takmer k okraju, bezpečná zóna je pre text a logo
        if overlay == "pruh":
            zone = (pad, pad, w - pad, band[1] - pad)
        elif fmt == "vertical":
            zone = (pad, safe[1], w - pad, safe[3])
        else:
            zone = (pad, pad, w - pad, h - pad)
        box, scale = contain_box(src.size, zone)
        canvas.paste(src.resize((box[2] - box[0], box[3] - box[1]), Image.LANCZOS), (box[0], box[1]))
        info["photo_box"] = box
        info["edge_diff"] = edge_diff(src, bg_rgb)
    info["scale"] = scale
    draw = ImageDraw.Draw(canvas)
    radius_share = float(brand.get("rohy", 0))

    # 2) prekryv
    if overlay == "pruh":
        fill = norm_hex(colors[banner.get("farba") or default_band_color(banner, brand, client)])
        ink, ratio = band_ink(banner, colors, fill)
        info["contrast"] = ratio
        draw.rectangle(band, fill=hex_rgb(fill) + (255,))
        if contrast(fill, "#%02x%02x%02x" % bg_rgb) < 1.25:
            # pruh vo farbe pozadia: od fotky ho oddelí tenká linka v primárnej farbe
            line = max(3, round(0.006 * short))
            draw.rectangle((0, band[1], w, band[1] + line), fill=hex_rgb(colors["primarna"]) + (255,))
        info["boxes"].append(band)
        lost = logo_lost_on(brand, client, hex_rgb(fill))
        if lost is not None and lost >= LOGO_LOST_SHARE and banner.get("logo", "bottom-right") != "none":
            info["findings"].append(("POZOR", f"na farbe pruhu splýva {lost * 100:.0f} % obrysu loga. "
                                              f"Daj pruhu farbu „pozadie“ alebo logo vypni (logo: none)"))
        zx0, zy0, zx1, zy1 = band_zone
        text_right = zx1
        logo = logo_image(brand, client, hex_rgb(fill)) if banner.get("logo", "bottom-right") != "none" else None
        stacked = fmt in STACKED_BAND
        if logo and stacked:
            # Úzky formát: logo pod textom, text má celú šírku zóny (vedľa seba by vyšiel drobný).
            lh = round((zy1 - zy0) * 0.24)
            lbox = paste_logo(canvas, logo, (zx0, zy1 - lh, zx0 + round((zx1 - zx0) * 0.5), zy1))
            info["content_boxes"].append(lbox)
            zy1 = lbox[1] - round(0.03 * short)
        elif logo:
            lw = round((zx1 - zx0) * 0.24)
            lh = round((zy1 - zy0) * 0.62)
            lbox = paste_logo(canvas, logo, (zx1 - lw, zy0 + ((zy1 - zy0) - lh) // 2, zx1, zy0 + ((zy1 - zy0) + lh) // 2))
            info["content_boxes"].append(lbox)
            text_right = lbox[0] - round(0.03 * w)
        sub = banner.get("podnadpis")
        head_h = (zy1 - zy0) * (0.58 if sub else 1.0)
        fitted = fit_text(banner["nadpis"], text_right - zx0, head_h, short * 0.075, short * 0.02,
                          measurer(brand, client, "nadpis"), max_lines=2 if stacked or not sub else 1)
        if not fitted:
            info["findings"].append(("CHYBA", f"nadpis „{banner['nadpis']}“ sa do pruhu nezmestí ani najmenším písmom"))
            return canvas.convert("RGB"), info
        px, lines = fitted
        sub_fit = None
        if sub:
            sub_fit = fit_text(sub, text_right - zx0, (zy1 - zy0) - len(lines) * px * 1.18, px * 0.70, short * 0.02,
                               measurer(brand, client, "text"), max_lines=1, line_gap=1.3)
            if not sub_fit:
                info["findings"].append(("CHYBA", f"podnadpis „{sub}“ sa do pruhu nezmestí"))
                return canvas.convert("RGB"), info
        total = len(lines) * px * 1.18 + (sub_fit[0] * 1.3 if sub_fit else 0)
        y = round(zy0 + ((zy1 - zy0) - total) / 2)
        font = load_font(brand, client, "nadpis", px)
        draw_text_block(draw, lines, font, zx0, y, hex_rgb(ink) + (255,))
        tw = max(font.getlength(line) for line in lines)
        info["text_px"].append(px)
        if sub_fit:
            sfont = load_font(brand, client, "text", sub_fit[0])
            sy = y + round(len(lines) * px * 1.18 + sub_fit[0] * 0.15)
            draw.text((zx0, sy), sub, font=sfont, fill=hex_rgb(ink) + (255,))
            tw = max(tw, sfont.getlength(sub))
            info["text_px"].append(sub_fit[0])
        info["content_boxes"].append((zx0, y, round(zx0 + tw), round(y + total)))

    elif overlay in ("nalepka", "logo"):
        if overlay == "nalepka":
            fill = norm_hex(colors.get(banner.get("farba", "akcent")) or colors["primarna"])
            ink, ratio = text_on(fill, norm_hex(colors.get("text")) or "#222222")
            info["contrast"] = ratio
            max_w = (safe[2] - safe[0]) * 0.62
            fitted = fit_text(banner["nalepka"], max_w, short * 0.22, short * 0.062, short * 0.02,
                              measurer(brand, client, "nadpis"))
            if not fitted:
                info["findings"].append(("CHYBA", f"nálepka „{banner['nalepka']}“ je pridlhá, skráť ju"))
                return canvas.convert("RGB"), info
            px, lines = fitted
            font = load_font(brand, client, "nadpis", px)
            pad_x, pad_y = round(px * 0.75), round(px * 0.5)
            bw = round(max(font.getlength(line) for line in lines)) + 2 * pad_x
            bh = round(len(lines) * px * 1.18) + 2 * pad_y
            left = banner.get("nalepka_pozicia", "top-left").endswith("left")
            x0 = safe[0] if left else safe[2] - bw
            box = (x0, safe[1], x0 + bw, safe[1] + bh)
            draw.rounded_rectangle(box, radius=round(radius_share * bh), fill=hex_rgb(fill) + (255,))
            draw_text_block(draw, lines, font, x0 + pad_x, safe[1] + pad_y - round(px * 0.08), hex_rgb(ink) + (255,))
            info["boxes"].append(box)
            info["content_boxes"].append(box)
            info["text_px"].append(px)
        pos = banner.get("logo", "bottom-left")
        if pos != "none":
            lw = round(w * (0.22 if fmt == "landscape" else 0.30))
            lh = round(lw * 0.34)
            x0 = safe[0] if pos.endswith("left") else safe[2] - lw
            y0 = safe[1] if pos.startswith("top") else safe[3] - lh
            lbox = (x0, y0, x0 + lw, y0 + lh)
            under = mean_rgb(canvas, lbox)
            logo = logo_image(brand, client, under)
            if logo:
                if banner.get("logo_podklad"):
                    # Svetlá (tmavá) plôška pod logom vo farbe pozadia značky, keď logo na fotke nevidno.
                    plate = hex_rgb(norm_hex(colors.get("pozadie")) or "#ffffff")
                    logo = logo_image(brand, client, plate)
                    m = round(lh * 0.28)
                    fitted_w = round(logo.width * min(lw / logo.width, lh / logo.height))
                    px0 = lbox[0] if pos.endswith("left") else lbox[2] - fitted_w - 2 * m
                    pbox = (px0, lbox[1] - 2 * m if not pos.startswith("top") else lbox[1],
                            px0 + fitted_w + 2 * m, lbox[3] if not pos.startswith("top") else lbox[3] + 2 * m)
                    draw.rounded_rectangle(pbox, radius=round(radius_share * (pbox[3] - pbox[1])), fill=plate + (255,))
                    lbox = (pbox[0] + m, pbox[1] + m, pbox[2] - m, pbox[3] - m)
                    info["boxes"].append(pbox)
                    info["content_boxes"].append(pbox)
                else:
                    lost = logo_lost(logo, under)
                    if lost >= LOGO_LOST_SHARE:
                        info["findings"].append(("POZOR", f"na fotke splýva {lost * 100:.0f} % obrysu loga. Daj ho do "
                                                          f"iného rohu, zapni podklad (logo_podklad: true) alebo použi pruh"))
                real = paste_logo(canvas, logo, lbox)
                info["boxes"].append(real)
                info["content_boxes"].append(real)
            else:
                info["findings"].append(("POZOR", "brand manuál nemá logo, banner je bez neho"))
    return canvas.convert("RGB"), info


def tint_rgb(banner, colors, paper, main):
    """Farba podkladu pod produktom: pole podklad (farba manuálu alebo #rrggbb), inak odtieň hlavnej farby (jemný pri
    contain, sýtejší pri vyrez, kde podklad farby produktu nemení)."""
    tint = banner.get("podklad")
    share = CUT_TINT if banner.get("rezim") == "vyrez" else PRODUCT_TINT
    return hex_rgb(norm_hex(colors.get(tint, tint))) if tint else mix(paper, main, share)


def cut_product(src, holes=False):
    """Vyreže produkt z bieleho pozadia: priehľadné je biele, ktoré súvisí s okrajom fotky. Biele miesta vnútri (displej,
    nápis) ostávajú; holes=True vyreže aj uzavreté čisto biele miesta (napr. medzi rámom a koľajnicou). Okraj má
    priehľadnosť dopočítanú z farby produktu, aby na tmavom pozadí nebol svetlý lem ani zuby; tieň vyfotený pod
    produktom sa zmení na priehľadný tieň. Fotka, ktorá už priehľadné pozadie má, sa použije tak, ako je.
    Vracia (RGBA orezané na produkt, podiel produktu v jeho obdĺžniku)."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageMath
    cache = src.info.get("cut_cache")                       # tá istá fotka sa kreslí do viacerých formátov
    if cache is not None and holes in cache:
        return cache[holes]
    ready = src.info.get("cutout")
    if ready is not None:
        box = ready.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox() or (0, 0) + ready.size
        done = ready.crop(box)
        done.info["cut_box"] = box
        return done, 1.0
    w, h = src.size
    white = Image.new("RGB", src.size, (255, 255, 255))
    diff = ImageChops.difference(src, white).convert("L")
    mask = Image.new("L", (w + 2, h + 2), 0)                # okraj 1 px, aby sa pozadie zalialo celé z jedného bodu
    mask.paste(diff.point(lambda v: 255 if v > CUT_WHITE else 0), (1, 1))
    ImageDraw.floodfill(mask, (0, 0), 128)
    if holes:
        small = max(30, round(w * h * 0.00015))             # menšie biele bodky (odlesk, nápis) ostávajú
        for y in range(1, h + 1, 5):
            for x in range(1, w + 1, 5):
                if mask.getpixel((x, y)) == 0:
                    ImageDraw.floodfill(mask, (x, y), 64)
                    found = mask.histogram()[64]
                    mask = mask.point(lambda v, to=128 if found >= small else 200: to if v == 64 else v)
    solid = mask.crop((1, 1, w + 1, h + 1)).point(lambda v: 0 if v == 128 else 255)
    solid, shade = split_shadow(src, solid)
    box = solid.getbbox() or (0, 0, w, h)
    share = solid.crop(box).histogram()[255] / max(1, area(box))
    # Okraj: bod je zmes produktu a bielej. Farba produktu = najtmavší sused, priehľadnosť = koľko z nej v bode je.
    near = src.filter(ImageFilter.MinFilter(5))
    ring = ImageChops.darker(solid.filter(ImageFilter.MaxFilter(3)), ImageChops.invert(solid).filter(ImageFilter.MaxFilter(5)))
    edge = ImageMath.lambda_eval(
        lambda a: a["convert"](a["min"]((255 - a["c"]) * 255 / a["max"](255 - a["n"], 1), 255), "L"),
        c=src.convert("L"), n=near.convert("L"))
    soft = solid.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.8))
    pale = near.convert("L").point(lambda v: 255 if v > 225 else 0)                 # svetlý produkt: okraj z bielej nevyčítaš
    alpha = Image.composite(Image.composite(soft, edge, pale), solid, ring)
    out = Image.composite(near, src, ring).convert("RGBA")
    out.putalpha(alpha)
    if shade is not None:                                   # vyfotený tieň leží pod produktom
        under = Image.new("RGBA", src.size, (0, 0, 0, 0))
        under.putalpha(shade)
        out = Image.alpha_composite(under, out)
        box = ImageChops.lighter(solid, shade.point(lambda v: 255 if v > 6 else 0)).getbbox() or box
    got = out.crop(box), share
    got[0].info["cut_box"] = box                            # kde výrez na fotke leží (body popiskov)
    if cache is not None:
        cache[holes] = got
    return got


def split_shadow(src, solid):
    """Oddelí tieň vyfotený pod produktom. V každom stĺpci ide zdola nahor: tieň je neutrálny, plynulo tmavne a končí
    v tmavej hrane produktu; kde tak nekončí (svetlý produkt bez tieňa), nechá stĺpec bez zmeny.
    Vracia (masku bez tieňa, priehľadnosť tieňa alebo None)."""
    from PIL import Image, ImageFilter
    box = solid.getbbox()
    if not box:
        return solid, None
    limit = round(box[3] - 0.25 * (box[3] - box[1]))        # vyššie než spodná štvrtina produktu tieň nehľadaj
    px, m = src.load(), solid.copy()
    mp = m.load()
    shade = Image.new("L", src.size, 0)
    sp = shade.load()
    ends = {}                                               # stĺpec → riadok, kde tieň končí a začína produkt
    for x in range(box[0], box[2]):
        y = box[3] - 1
        while y > limit and mp[x, y] == 0:
            y -= 1
        run, last = [], 255
        while y > limit:
            c = px[x, y]
            level = sum(c) // 3
            if level < SHADOW_DARKEST:                      # dosiahol tmavú hranu: prejdené body boli tieň
                if len(run) >= SHADOW_MIN_PX:
                    for yy, value in run:
                        mp[x, yy], sp[x, yy] = 0, 255 - value
                    ends[x] = y
                break
            if max(c) - min(c) > 14 or last - level > SHADOW_STEP or level - last > 12:
                break
            run.append((y, level))
            last = level
            y -= 1
    if not ends:
        return solid, None
    reach = round(0.03 * src.width)                         # kraje tieňa, kde tmavú hranu nevidno: podľa susedov
    for x in range(box[0], box[2]):
        close = min(ends, key=lambda known: abs(known - x)) if x not in ends else x
        if x in ends or abs(close - x) > reach:
            continue
        for y in range(ends[close] + 1, box[3]):
            c = px[x, y]
            if mp[x, y] and min(c) >= SHADOW_DARKEST and max(c) - min(c) <= 14:
                mp[x, y], sp[x, y] = 0, 255 - sum(c) // 3
    opened = m.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(5))    # tenké zvyšky tieňa pri spodku
    m.paste(opened.crop((0, limit, src.width, src.height)), (0, limit))
    return m, shade.filter(ImageFilter.GaussianBlur(1.5))


def product_on_tint(src, size, area_in, tint, banner=None):
    """Produkt na bielom pozadí celý do plochy area_in na farebnom podklade veľkosti size. Pri rezime contain sa biele
    okraje odstrihnú a fotka sa vynásobí farbou podkladu; pri rezime vyrez sa produkt vyreže. Tieň sa
    nepridáva, ostáva len ten, ktorý je na fotke.
    Vracia (obrázok, mierka, text chyby alebo None)."""
    from PIL import Image, ImageChops
    size = tuple(round(v) for v in size)
    if banner and banner.get("rezim") == "vyrez":
        cut, share = cut_product(src, bool(banner.get("vyrez_diery")))
        target, scale = contain_box(cut.size, area_in)
        cut = cut.resize((target[2] - target[0], target[3] - target[1]), Image.LANCZOS)
        out = Image.new("RGBA", size, tuple(tint) + (255,))
        layer = Image.new("RGBA", size, (0, 0, 0, 0))
        layer.paste(cut, target[:2])
        out = Image.alpha_composite(out, layer)
        problem = ("rezim vyrez potrebuje fotku produktu na bielom alebo priehľadnom pozadí, táto ju nemá. Použi rezim cover"
                   if "cutout" not in src.info and edge_diff(src, (255, 255, 255)) > EDGE_DIFF_WARN else
                   "vyrezanie ubralo veľkú časť produktu (biely alebo veľmi svetlý produkt): použi rezim contain alebo "
                   "fotku s priehľadným pozadím" if share < CUT_MIN_SHARE else None)
        return out.convert("RGB"), scale, problem
    diff = ImageChops.difference(src, Image.new("RGB", src.size, (255, 255, 255))).convert("L")
    cut = src.crop(diff.point(lambda v: 255 if v > 12 else 0).getbbox() or (0, 0) + src.size)
    target, scale = contain_box(cut.size, area_in)
    layer = Image.new("RGB", size, (255, 255, 255))
    layer.paste(cut.resize((target[2] - target[0], target[3] - target[1]), Image.LANCZOS), target[:2])
    problem = ("rezim contain potrebuje fotku produktu na bielom pozadí, táto ju nemá: vznikol by rám. Použi rezim cover"
               if edge_diff(src, (255, 255, 255)) > EDGE_DIFF_WARN else None)
    return ImageChops.multiply(layer, Image.new("RGB", size, tint)), scale, problem


def render_blok(banner, fmt, brand, client, photo):
    """Šablóna blok: fotka cez plochu, logo na ploche vo farbe pozadia, text a voliteľné tlačidlo na ploche
    v primárnej farbe, plochy so šikmou hranou. Rozloženie podľa pomeru strán (blok_layout). Kreslí sa vo
    zväčšení a zmenšuje, aby boli šikmé hrany a malé písmo hladké. Vracia (obrázok RGB, info) ako render."""
    from PIL import Image, ImageDraw
    w, h = FORMATS[fmt]
    k = 2 if min(w, h) >= 600 else 4                        # zväčšenie pri kreslení
    W, H = w * k, h * k
    short = min(W, H)
    colors = brand["farby"]
    primary = norm_hex(colors[banner.get("farba") or "primarna"])
    paper = norm_hex(banner.get("pozadie") or colors.get("pozadie")) or "#ffffff"
    ink, ratio = text_on(primary, norm_hex(colors.get("text")) or "#222222")
    info = {"format": fmt, "template": "blok", "boxes": [], "content_boxes": [], "text_px": [], "findings": [],
            "contrast": ratio}
    sx0, sy0, sx1, sy1 = (v * k for v in safe_px(fmt, (w, h)))
    layout = blok_layout((w, h))
    # Logo je vyššie než text: v nahrávanom banneri pri okraji, vo formátoch podkladov podľa BLOK_LOGO_TOP.
    ly0 = sy0 if fmt in GDN_FORMATS else BLOK_LOGO_TOP.get(fmt, BLOK_LOGO_TOP["default"]) * H
    canvas = Image.new("RGBA", (W, H), hex_rgb(paper) + (255,))
    draw = ImageDraw.Draw(canvas)
    src = photo.convert("RGB")
    focus = tuple(banner.get("stred", (0.5, 0.5)))
    radius_share = float(brand.get("rohy", 0))
    button = banner.get("tlacidlo")
    sub = banner.get("podnadpis")
    fill_p, fill_w = hex_rgb(primary) + (255,), hex_rgb(paper) + (255,)

    def place_photo(box, inner):
        """Fotka do box; pri rezime contain produkt celý do inner (časť, ktorú neprekrývajú šikmé plochy)."""
        x0, y0, x1, y1 = (round(v) for v in box)
        if banner.get("rezim") in ("contain", "vyrez"):
            m = 0.06 * min(inner[2] - inner[0], inner[3] - inner[1])
            area_in = (inner[0] - x0 + m, inner[1] - y0 + m, inner[2] - x0 - m, inner[3] - y0 - m)
            image, scale, problem = product_on_tint(src, (x1 - x0, y1 - y0), area_in, tint_rgb(banner, colors, paper, primary), banner)
            canvas.paste(image, (x0, y0))
            info["scale"] = scale / k
            info["photo_box"] = (0, 0, w, h)
            if problem:
                info["findings"].append(("CHYBA", problem))
            return
        crop, scale = cover_box(src.size, (x1 - x0, y1 - y0), focus)
        canvas.paste(src.crop(crop).resize((x1 - x0, y1 - y0), Image.LANCZOS), (x0, y0))
        info["scale"] = scale / k
        info["photo_box"] = (0, 0, w, h)

    def place_logo(box):
        logo = logo_image(brand, client, hex_rgb(paper))
        if not logo:
            info["findings"].append(("POZOR", "brand manuál nemá logo, banner je bez neho"))
            return
        if logo_lost(logo, hex_rgb(paper)) >= LOGO_LOST_SHARE:
            info["findings"].append(("POZOR", "logo na ploche vo farbe pozadia splýva, šablóna blok potrebuje "
                                              "farebnú verziu loga"))
        bw, bh = box[2] - box[0], box[3] - box[1]
        scale = min(bw / logo.width, bh / logo.height)
        lw, lh = max(1, round(logo.width * scale)), max(1, round(logo.height * scale))
        x, y = round(box[0] + (bw - lw) / 2), round(box[1] + (bh - lh) / 2)
        canvas.alpha_composite(logo.resize((lw, lh), Image.LANCZOS), (x, y))
        info["logo_box"] = (x, y, x + lw, y + lh)

    keep_button_off = [False]

    def place_text(box, start_px, max_lines, button_right=False, button_align="left", gap=0.7, center=False):
        """Nadpis, podnadpis a tlačidlo do box; zvislo na stred. Pri button_right je tlačidlo vpravo od textu."""
        x0, y0, x1, y1 = box
        bw, bh = x1 - x0, y1 - y0
        mid = (x0 + x1) / 2                                 # stred zóny textu (v 9:16 nie je stredom plochy)
        button = None if keep_button_off[0] else banner.get("tlacidlo")
        min_px = (GDN_MIN_TEXT_PX if fmt in GDN_FORMATS else MIN_TEXT_SHARE * min(w, h) * 0.8) * k
        head_at, text_at = measurer(brand, client, "nadpis"), measurer(brand, client, "text")
        px = int(start_px)
        while px >= min_px:
            bpx = max(round(px * 0.60), round(min_px))
            btn_w = round(text_at(bpx)(button) + 2.2 * bpx) if button else 0
            btn_h = round(bpx * 2.3) if button else 0
            spx = max(round(px * 0.62), round(min_px))
            text_w = bw - (btn_w + px if button and button_right else 0)
            lines = wrap_lines(banner["nadpis"], text_w, head_at(px), max_lines, PREPOSITIONS)
            subs = wrap_lines(sub, text_w, text_at(spx), 2, PREPOSITIONS) if sub else []
            sub_ok = subs is not None
            total = (len(lines) * px * 1.16 if lines else 0) + (len(subs) * spx * 1.25 + spx * 0.25 if subs else 0)
            if button and not button_right:
                total += btn_h + px * gap
            if lines and sub_ok and total <= bh and btn_w <= bw and btn_h <= bh:
                break
            px -= 1
        else:
            if button and not keep_button_off[0]:           # malý formát: skús to bez tlačidla
                keep_button_off[0] = True
                info["findings"].append(("INFO", f"tlačidlo sa do formátu {fmt} nezmestilo, banner je bez neho"))
                return place_text(box, start_px, max_lines, button_right, button_align, gap, center)
            info["findings"].append(("CHYBA", f"text „{banner['nadpis']}“ sa do šablóny blok vo formáte {fmt} nezmestí, skráť ho"))
            return
        y = round(y0 + (bh - total) / 2)
        font = load_font(brand, client, "nadpis", px)
        tw = max(font.getlength(line) for line in lines)
        if center:                                          # riadky na stred zóny textu
            for i, line in enumerate(lines):
                draw.text((round(mid - font.getlength(line) / 2), y + round(i * px * 1.16)), line, font=font,
                          fill=hex_rgb(ink) + (255,))
        else:
            draw_text_block(draw, lines, font, x0, y, hex_rgb(ink) + (255,), line_gap=1.16)
        yy = y + len(lines) * px * 1.16
        info["text_px"].append(px / k)
        if sub:
            sfont = load_font(brand, client, "text", spx)
            for i, line in enumerate(subs):
                sub_x = round(mid - sfont.getlength(line) / 2) if center else x0
                draw.text((sub_x, round(yy + spx * (0.15 + i * 1.25))), line, font=sfont, fill=hex_rgb(ink) + (255,))
                tw = max(tw, sfont.getlength(line))
            yy += len(subs) * spx * 1.25 + spx * 0.25
            info["text_px"].append(spx / k)
        tx0 = round(mid - tw / 2) if center else x0
        info["content_boxes"].append((tx0, y, round(tx0 + tw), round(yy)))
        if button:
            bx0 = (x1 - btn_w if button_right or button_align == "right"
                   else round(mid - btn_w / 2) if button_align == "center" else x0)
            by0 = round(y0 + (bh - btn_h) / 2) if button_right else round(yy + px * gap)
            # Tlačidlo vo farbe pozadia s textom v primárnej; ak by sa nečítal, v najčitateľnejšej farbe.
            b_ink = primary if contrast(primary, paper) >= CONTRAST_MIN else text_on(paper)[0]
            draw.rounded_rectangle((bx0, by0, bx0 + btn_w, by0 + btn_h), radius=round(radius_share * BUTTON_RADIUS * btn_h),
                                   fill=hex_rgb(paper) + (255,))
            bfont = load_font(brand, client, "text", bpx)
            draw.text((bx0 + btn_w / 2, by0 + btn_h / 2), button, font=bfont, fill=hex_rgb(b_ink) + (255,), anchor="mm")
            info["content_boxes"].append((bx0, by0, bx0 + btn_w, by0 + btn_h))
            info["text_px"].append(bpx / k)

    if layout == "stacked":
        tall = W / H < 0.6
        slant = 0.075 * W
        logo_h = (0.055 if tall else 0.085) * H * logo_grow(brand, client, hex_rgb(paper))
        top = ly0 + logo_h + 0.03 * H                       # stred šikmej hrany horného pásu
        if fmt == "vertical":                               # 9:16: obsah končí v 80 % výšky, plocha začína čo najnižšie
            panel = 0.54 * H
        elif fmt in CHANNEL_FORMATS["demand-gen"]:          # bez tlačidla menšia plocha v prospech fotky
            panel = (0.58 if button else 0.64) * H
        else:
            panel = (0.60 if tall else 0.53) * H
        place_photo((0, top - slant, W, panel + slant), (0, top + slant / 2, W, panel - slant / 2))
        draw.polygon([(0, 0), (W, 0), (W, top + slant / 2), (0, top - slant / 2)], fill=fill_w)
        # obe šikmé hrany idú rovnakým smerom: zľava doprava nadol
        draw.polygon([(0, panel - slant / 2), (W, panel + slant / 2), (W, H), (0, H)], fill=fill_p)
        info["boxes"] += [(0, 0, W, round(top)), (0, round(panel), W, H)]
        place_logo((sx0, ly0, sx1, ly0 + logo_h))
        inset = sx0                                         # text má celú šírku bezpečnej zóny
        # vysoký formát: nadpis aj tlačidlo na stred a tlačidlo ďalej od textu; inak tlačidlo vpravo pod textom
        place_text((inset, panel + slant / 2 + 0.02 * H, sx1, sy1), (0.14 if W / H < 0.35 else 0.12 if fmt == "vertical" else 0.085) * short, 4,
                   button_align="center" if tall else "right", gap=1.5 if tall else 0.7, center=tall)
    elif layout == "side":
        slant = 0.10 * H
        pw = 0.60 * W                                       # stred šikmej hrany ľavej plochy
        edge = lambda y: pw + slant / 2 - slant * y / H     # x šikmej hrany vo výške y
        place_photo((pw - slant, 0, W, H), (pw + slant / 2, 0, W, H))
        logo_h = 0.13 * H * min(1.35, logo_grow(brand, client, hex_rgb(paper)))
        strip = ly0 + logo_h + 0.05 * H
        tilt = 0.03 * H
        draw.polygon([(0, 0), (edge(0), 0), (edge(H), H), (0, H)], fill=fill_p)
        # hrana pod logom ide zľava doprava nadol, rovnako ako v rozložení na výšku
        draw.polygon([(0, 0), (edge(0), 0), (edge(strip + tilt), strip + tilt), (0, strip - tilt)], fill=fill_w)
        info["boxes"].append((0, 0, round(pw), H))
        text_x1 = edge(H) - 0.03 * W
        lbox_w = min(text_x1 - sx0, logo_h * 4.2)
        place_logo((sx0, ly0, sx0 + lbox_w, ly0 + logo_h))
        if info.get("logo_box"):                            # logo v ľavom rozložení zarovnaj doľava s textom
            x0, y0, x1, y1 = info["logo_box"]
            if x0 > sx0 + 1:
                patch = canvas.crop((x0, y0, x1, y1))
                draw.rectangle((x0 - 1, y0 - 1, x1 + 1, y1 + 1), fill=fill_w)
                canvas.paste(patch, (round(sx0), y0))
                info["logo_box"] = (round(sx0), y0, round(sx0) + (x1 - x0), y1)
        place_text((sx0, strip + tilt + 0.03 * H, text_x1, sy1), 0.105 * short, 3)
    else:                                                   # strip: logo | fotka | text a tlačidlo
        slant = 0.35 * H
        lw_box = min(0.24 * W, 3.4 * H)
        px0 = 0.50 * W if button or sub else 0.56 * W       # stred šikmej hrany pravej plochy
        place_photo((lw_box - slant, 0, px0 + slant, H), (lw_box + slant / 2, 0, px0 - slant / 2, H))
        draw.polygon([(0, 0), (lw_box + slant / 2, 0), (lw_box - slant / 2, H), (0, H)], fill=fill_w)
        draw.polygon([(px0 + slant / 2, 0), (W, 0), (W, H), (px0 - slant / 2, H)], fill=fill_p)
        info["boxes"] += [(0, 0, round(lw_box), H), (round(px0), 0, W, H)]
        place_logo((max(sx0, 0.018 * W), sy0 + 0.08 * H, lw_box - slant / 2 - 0.01 * W, sy1 - 0.08 * H))
        roomy = h >= 200                                    # vysoký pás: tlačidlo pod textom, písmo môže byť väčšie
        right = W - 0.045 * W if roomy else sx1            # vysoký pás: širší pravý okraj, nech text nie je na hrane
        place_text((px0 + slant / 2 + 0.015 * W, sy0, right, sy1), (0.22 if roomy else 0.30) * H, 2,
                   button_right=bool(button) and not roomy, button_align="right")

    out = canvas.convert("RGB").resize((w, h), Image.LANCZOS)
    scale_box = lambda b: tuple(round(v / k) for v in b)
    info["boxes"] = [scale_box(b) for b in info["boxes"]]
    info["content_boxes"] = [scale_box(b) for b in info["content_boxes"]]
    if info.get("logo_box"):
        info["logo_box"] = scale_box(info["logo_box"])
    info["text_px"] = [round(v) for v in info["text_px"]]
    return out, info


def render_panel(banner, fmt, brand, client, photo):
    """Šablóna panel: fotka a vedľa nej (alebo pod ňou) jednofarebná plocha s rovnou hranou, na nej logo, veľký
    nadpis, podnadpis a tlačidlo vo farbe akcentu. V úzkom páse je tlačidlo na fotke. Plocha je v primárnej farbe,
    ak na nej logo vidno, inak vo farbe pozadia s nadpisom v primárnej (pole farba to prebije).
    Vracia (obrázok RGB, info) ako render."""
    from PIL import Image, ImageDraw
    w, h = FORMATS[fmt]
    k = 2 if min(w, h) >= 600 else 4
    W, H = w * k, h * k
    short = min(W, H)
    colors = brand["farby"]
    primary = norm_hex(colors["primarna"])
    paper = norm_hex(banner.get("pozadie") or colors.get("pozadie")) or "#ffffff"
    text_col = norm_hex(colors.get("text")) or "#222222"
    if banner.get("farba"):
        fill = norm_hex(colors[banner["farba"]])
    else:
        lost = logo_lost_on(brand, client, hex_rgb(primary))
        fill = paper if lost is not None and lost >= LOGO_LOST_SHARE else primary
    light_panel = contrast(fill, paper) < 1.25
    ink = primary if light_panel and contrast(primary, fill) >= CONTRAST_LARGE else text_on(fill, text_col)[0]
    sub_ink = text_on(fill, text_col)[0]
    accent = norm_hex(colors.get("akcent"))
    btn_fill = accent if accent and contrast(accent, fill) >= 1.5 else (primary if fill != primary else paper)
    btn_ink = "#ffffff" if contrast("#ffffff", btn_fill) >= BUTTON_WHITE_MIN else text_on(btn_fill, text_col)[0]
    info = {"format": fmt, "template": "panel", "boxes": [], "content_boxes": [], "text_px": [], "findings": [],
            "contrast": contrast(ink, fill)}
    sx0, sy0, sx1, sy1 = (v * k for v in safe_px(fmt, (w, h)))
    gdn = fmt in GDN_FORMATS
    layout = panel_layout((w, h))
    canvas = Image.new("RGBA", (W, H), hex_rgb(fill) + (255,))
    draw = ImageDraw.Draw(canvas)
    src = photo.convert("RGB")
    focus = tuple(banner.get("stred", (0.5, 0.5)))
    radius_share = float(brand.get("rohy", 0))
    button, sub = banner.get("tlacidlo"), banner.get("podnadpis")
    min_px = (GDN_MIN_TEXT_PX if gdn else MIN_TEXT_SHARE * min(w, h) * 0.8) * k
    head_at, text_at = measurer(brand, client, "nadpis"), measurer(brand, client, "text")

    def place_photo(box):
        x0, y0, x1, y1 = (round(v) for v in box)
        if banner.get("rezim") == "contain":                # produkt na jednofarebnom pozadí ostane celý
            m = 0.05 * min(x1 - x0, y1 - y0)
            target, scale = contain_box(src.size, (x0 + m, y0 + m, x1 - m, y1 - m))
            draw.rectangle((x0, y0, x1, y1), fill=hex_rgb(paper) + (255,))
            canvas.paste(src.resize((target[2] - target[0], target[3] - target[1]), Image.LANCZOS), target[:2])
            info["scale"] = scale / k
            info["photo_box"] = (0, 0, w, h)
            diff = edge_diff(src, hex_rgb(paper))
            if diff > EDGE_DIFF_WARN:
                info["findings"].append(("CHYBA", f"okraj fotky sa líši od pozadia (rozdiel {diff}), okolo fotky bude "
                                                  f"vidno rám. Použi rezim cover alebo pozadie vo farbe fotky"))
            return
        crop, scale = cover_box(src.size, (x1 - x0, y1 - y0), focus)
        canvas.paste(src.crop(crop).resize((x1 - x0, y1 - y0), Image.LANCZOS), (x0, y0))
        info["scale"] = scale / k
        info["photo_box"] = (0, 0, w, h)

    def place_logo(box):
        """Logo vpísané do box, zarovnané vľavo a zvislo na stred."""
        logo = logo_image(brand, client, hex_rgb(fill))
        if not logo:
            info["findings"].append(("POZOR", "brand manuál nemá logo, banner je bez neho"))
            return
        if logo_lost(logo, hex_rgb(fill)) >= LOGO_LOST_SHARE:
            info["findings"].append(("POZOR", "logo na farbe plochy splýva, daj ploche inú farbu (pole farba)"))
        bw, bh = box[2] - box[0], box[3] - box[1]
        scale = min(bw / logo.width, bh / logo.height)
        lw, lh = max(1, round(logo.width * scale)), max(1, round(logo.height * scale))
        x, y = round(box[0]), round(box[1] + (bh - lh) / 2)
        canvas.alpha_composite(logo.resize((lw, lh), Image.LANCZOS), (x, y))
        info["logo_box"] = (x, y, x + lw, y + lh)

    def button_size(bpx):
        return round(head_at(bpx)(button) + 2.6 * bpx), round(bpx * 2.5)

    def draw_button(x0, y0, bpx, width=None):
        bw_, bh_ = button_size(bpx)
        bw_ = width or bw_
        draw.rounded_rectangle((x0, y0, x0 + bw_, y0 + bh_), radius=round(min(0.5, radius_share * 1.4) * bh_),
                               fill=hex_rgb(btn_fill) + (255,))
        draw.text((x0 + bw_ / 2, y0 + bh_ / 2), button, font=load_font(brand, client, "nadpis", bpx),
                  fill=hex_rgb(btn_ink) + (255,), anchor="mm")
        info["content_boxes"].append((round(x0), round(y0), round(x0 + bw_), round(y0 + bh_)))
        info["text_px"].append(bpx / k)

    drop_sub = [False]
    narrow = layout == "stacked" and W / H < 0.35           # 160×600: veľa výšky, málo šírky
    sub_ratio, btn_ratio = (0.56, 0.62) if narrow else (0.42, 0.40)

    def place_stack(box, start_px, head_lines, sub_lines, with_button, top_gap=0.0):
        """Nadpis a podnadpis od vrchu box, tlačidlo pri spodku. Najväčšie písmo, ktoré sa zmestí.
        Vracia False, keď sa text nezmestí."""
        x0, y0, x1, y1 = box
        bw, bh = x1 - x0, y1 - y0
        px = int(start_px)
        while px >= min_px:
            spx = max(round(px * sub_ratio), round(min_px if gdn else MIN_TEXT_SHARE * short + k))
            bpx = max(round(px * btn_ratio), round(min_px))
            lines = wrap_lines(banner["nadpis"], bw, head_at(px), head_lines, PREPOSITIONS)
            subs = wrap_lines(sub, bw, text_at(spx), sub_lines, PREPOSITIONS) if sub and not drop_sub[0] else []
            btn_w, btn_h = button_size(bpx) if with_button else (0, 0)
            head_h = len(lines) * px * 1.08 if lines else 0
            sub_h = len(subs) * spx * 1.3 + (spx * 0.5 if subs else 0) if subs is not None else 0
            total = top_gap * px + head_h + sub_h + (btn_h + px * 0.6 if with_button else 0)
            if lines and subs is not None and total <= bh and btn_w <= bw:
                break
            px -= 1
        else:
            return False
        # bez tlačidla text neostáva prilepený hore: posunie sa do voľného miesta pod logom
        y = round(y0 + top_gap * px + (bh - total) * (0.4 if narrow else 0.3 if with_button else 0.35))
        font = load_font(brand, client, "nadpis", px)
        draw_text_block(draw, lines, font, x0, y, hex_rgb(ink) + (255,), line_gap=1.08)
        tw = max(font.getlength(line) for line in lines)
        yy = y + head_h
        info["text_px"].append(px / k)
        if subs:
            sfont = load_font(brand, client, "text", spx)
            draw_text_block(draw, subs, sfont, x0, round(yy + spx * 0.5), hex_rgb(sub_ink) + (255,), line_gap=1.3)
            tw = max(tw, max(sfont.getlength(line) for line in subs))
            yy += sub_h
            info["text_px"].append(spx / k)
        info["content_boxes"].append((round(x0), y, round(x0 + tw), round(yy)))
        if with_button:
            draw_button(x0, y1 - btn_h, bpx, bw if narrow else None)
        return True

    def fit_or_report(box, start_px, head_lines, sub_lines, with_button, top_gap=0.0):
        if place_stack(box, start_px, head_lines, sub_lines, with_button, top_gap):
            return
        if with_button and place_stack(box, start_px, head_lines, sub_lines, False, top_gap):
            info["findings"].append(("INFO", f"tlačidlo sa do formátu {fmt} nezmestilo, banner je bez neho"))
            return
        if sub and not drop_sub[0]:                         # posledná možnosť: bez podnadpisu
            drop_sub[0] = True
            if place_stack(box, start_px, head_lines, 0, False, top_gap):
                info["findings"].append(("INFO", f"podnadpis sa do formátu {fmt} nezmestil, banner je bez neho"))
                return
        info["findings"].append(("CHYBA", f"text „{banner['nadpis']}“ sa do šablóny panel vo formáte {fmt} nezmestí, skráť ho"))

    pad = max(0.06 * short, sx0) if gdn else 0              # nahrávaný banner: vnútorný okraj plochy
    web = banner.get("web")
    on_photo = bool(button) and bool(banner.get("tlacidlo_na_fotke"))

    def button_on_photo(photo_box, bpx):
        """Tlačidlo v pravom dolnom rohu fotky (v bezpečnej zóne). False, keď sa nezmestí."""
        btn_w, btn_h = button_size(bpx)
        m = 0.05 * short
        x1 = min(photo_box[2] - m, sx1)
        y1 = min(photo_box[3] - m, sy1)
        if btn_w > (photo_box[2] - photo_box[0]) - 2 * m or y1 - btn_h < photo_box[1] + m:
            info["findings"].append(("INFO", f"tlačidlo sa na fotku vo formáte {fmt} nezmestilo, banner je bez neho"))
            return False
        draw_button(x1 - btn_w, y1 - btn_h, bpx)
        return True

    def panel_content(x0, x1, top, bottom, logo_h, start_px, photo_box):
        """Logo, text, adresa webu a tlačidlo (na ploche, alebo na fotke) v jednom stĺpci plochy."""
        place_logo((x0, top, x1, top + logo_h))
        if web:                                             # malý riadok s adresou pri spodku plochy
            wpx = max(round(min_px), round(0.028 * short))
            wfont = load_font(brand, client, "text", wpx)
            if wfont.getlength(web) <= x1 - x0:
                draw.text((x0, bottom - wpx * 1.25), web, font=wfont, fill=hex_rgb(sub_ink) + (255,))
                info["content_boxes"].append((round(x0), round(bottom - wpx * 1.25), round(x0 + wfont.getlength(web)), round(bottom)))
                info["text_px"].append(wpx / k)
                bottom -= wpx * 2.2
            else:
                info["findings"].append(("INFO", f"adresa webu sa do formátu {fmt} nezmestila, banner je bez nej"))
        fit_or_report((x0, top + logo_h, x1, bottom), start_px, 3, 3 if narrow or (gdn and layout == "side") else 2,
                      bool(button) and not on_photo, top_gap=0.5)
        if on_photo:
            button_on_photo(photo_box, max(round(min_px * 1.1), round(0.045 * short)))

    if layout == "side":
        pw = (0.50 if gdn else 0.52) * W
        place_photo((pw, 0, W, H))
        info["boxes"].append((0, 0, round(pw), H))
        x0, x1 = (pad, pw - pad) if gdn else (sx0, pw - 0.04 * W)
        top = pad if gdn else BLOK_LOGO_TOP["default"] * H
        panel_content(x0, x1, top, (H - pad) if gdn else sy1, 0.085 * H * logo_grow(brand, client, hex_rgb(fill)), 0.20 * short, (pw, 0, W, H))
    elif layout == "stacked":
        x0, x1 = (pad, W - pad) if gdn else (sx0, sx1)
        logo_h = (0.07 if narrow else 0.045 if W / H < 0.6 else 0.06) * H * logo_grow(brand, client, hex_rgb(fill))
        if fmt == "square":                                 # v štvorci je na plochu pod fotkou menej výšky
            logo_h = min(logo_h, 0.075 * H)
        start = (0.24 if narrow else 0.17) * W
        if banner.get("plocha_hore"):                       # plocha nad fotkou
            py = 0.50 * H
            place_photo((0, py, W, H))
            info["boxes"].append((0, 0, W, round(py)))
            top = pad if gdn else BLOK_LOGO_TOP.get(fmt, BLOK_LOGO_TOP["default"]) * H
            panel_content(x0, x1, top, py - (pad if gdn else 0.03 * H), logo_h, start, (0, py, W, H))
        else:
            if fmt == "vertical":                           # 9:16: obsah končí v 80 % výšky
                py = 0.50 * H                               # väčší nadpis, pod ním ostáva len zóna ovládania
            elif fmt == "square":
                py = 0.64 * H
            else:
                py = (0.56 if (button and not on_photo) or gdn else 0.64) * H
            place_photo((0, 0, W, py))
            info["boxes"].append((0, round(py), W, H))
            top = py + (pad if gdn else 0.035 * H)
            panel_content(x0, x1, top, (H - pad) if gdn else sy1, logo_h, start, (0, 0, W, py))
    else:                                                   # strip: plocha s logom a textom, tlačidlo na fotke
        roomy = h >= 200
        small = w < 400                                     # 320×100: tlačidlo pod nadpisom, fotka bez prekrytia
        pw = (0.42 if roomy else 0.68 if small else 0.52) * W
        place_photo((pw, 0, W, H))
        info["boxes"].append((0, 0, round(pw), H))
        m = 0.10 * H if roomy else 0.12 * H
        if roomy:                                           # logo nad textom
            logo_h = 0.22 * H * min(1.3, logo_grow(brand, client, hex_rgb(fill)))
            place_logo((m * 1.4, m, pw - m, m + logo_h))
            fit_or_report((m * 1.4, m + logo_h, pw - m, H - m), 0.30 * H, 2, 1, False, top_gap=0.35)
        else:                                               # logo vľavo, text vedľa
            if small and button and sub:                    # na podnadpis aj tlačidlo nie je výška, tlačidlo má prednosť
                drop_sub[0] = True
                info["findings"].append(("INFO", f"podnadpis sa do formátu {fmt} nezmestil, banner je bez neho"))
            lw_box = (0.30 if small else 0.34) * pw
            place_logo((m, m * 1.6, m + lw_box, H - m * 1.6))
            fit_or_report((m + lw_box + 0.04 * pw, m, pw - m * 0.6, H - m), (0.26 if small and button else 0.40) * H,
                          2 if small else 1, 1, small and bool(button))
            if small and on_photo:
                info["findings"].append(("INFO", f"vo formáte {fmt} je tlačidlo na ploche, na malej fotke by zakrylo motív"))
        if button and not small:
            bpx = round((0.11 if roomy else 0.17) * H)
            btn_w, btn_h = button_size(bpx)
            if btn_w <= (W - pw) * 0.8:
                draw_button(W - 0.03 * W - btn_w, (H - btn_h) / 2, bpx)
            else:
                info["findings"].append(("INFO", f"tlačidlo sa do formátu {fmt} nezmestilo, banner je bez neho"))

    out = canvas.convert("RGB").resize((w, h), Image.LANCZOS)
    scale_box = lambda b: tuple(round(v / k) for v in b)
    info["boxes"] = [scale_box(b) for b in info["boxes"]]
    info["content_boxes"] = [scale_box(b) for b in info["content_boxes"]]
    if info.get("logo_box"):
        info["logo_box"] = scale_box(info["logo_box"])
    info["text_px"] = [round(v) for v in info["text_px"]]
    return out, info


def wrap_segments(text, max_width, measure, max_lines=2):
    """Riadok parametrov „i5 · 16 GB · 256 GB“ zalomí len medzi parametrami, nikdy vnútri parametra.
    None, ak sa do max_lines nezmestí. Text bez „·“ sa láme po slovách."""
    parts = [t.strip() for t in text.split("·") if t.strip()]
    if len(parts) < 2:
        return wrap_lines(text, max_width, measure, max_lines, PREPOSITIONS)
    lines, cur = [], ""
    for part in parts:
        trial = f"{cur} · {part}" if cur else part
        if measure(trial) <= max_width:
            cur = trial
            continue
        if not cur or measure(part) > max_width:
            return None
        lines.append(cur)
        cur = part
    lines.append(cur)
    return lines if len(lines) <= max_lines else None


def produkt_layout(size):
    """Rozloženie šablóny produkt: stacked (fotka hore), side (text vľavo), strip (fotka, text, cena vedľa seba)."""
    r = size[0] / size[1]
    return "stacked" if r <= 1.05 else "side" if r <= 2.2 else "strip"


def mix(a, b, share):
    """Farba a s podielom share farby b (hex, hex → rgb)."""
    return tuple(round(x * (1 - share) + y * share) for x, y in zip(hex_rgb(a), hex_rgb(b)))


def render_produkt(banner, fmt, brand, client, photo):
    """Šablóna produkt: fotka produktu s logom v rohu a vedľa nej (pod ňou) plocha so štítkom, názvom, riadkom
    parametrov, cenou a tlačidlom. Text sa pod čitateľnú veľkosť nezmenšuje: čo sa nezmestí, vynechá sa v poradí
    parametre, štítok, tlačidlo. Názov a cena s poznámkou ostávajú vždy. Produkt na bielom pozadí (rezim contain)
    dostane jemný farebný podklad násobením, bez vyrezávania. Vracia (obrázok RGB, info) ako render."""
    from PIL import Image, ImageDraw
    w, h = FORMATS[fmt]
    k = 2 if min(w, h) >= 600 else 4
    W, H = w * k, h * k
    short = min(W, H)
    gdn = fmt in GDN_FORMATS
    colors = brand["farby"]
    paper = norm_hex(banner.get("pozadie") or colors.get("pozadie")) or "#ffffff"
    ink = text_on(paper, norm_hex(colors.get("text")) or "#222222")[0]
    main = norm_hex(colors[banner.get("farba") or "primarna"])
    main_ink = "#ffffff" if contrast("#ffffff", main) >= BUTTON_WHITE_MIN else text_on(main, ink)[0]
    price_ink = main if contrast(main, paper) >= CONTRAST_LARGE else ink
    radius = float(brand.get("rohy", 0))
    floor = (GDN_MIN_TEXT_PX if gdn else MIN_TEXT_SHARE * min(w, h) + 0.5) * k       # najmenšie písmo
    cozy = (15 if gdn else 0.058 * min(w, h)) * k           # názov pod touto veľkosťou: radšej niečo vynechaj
    sx0, sy0, sx1, sy1 = (v * k for v in safe_px(fmt, (w, h)))
    info = {"format": fmt, "template": "produkt", "boxes": [], "content_boxes": [], "text_px": [], "findings": [],
            "contrast": contrast(ink, paper)}
    canvas = Image.new("RGBA", (W, H), hex_rgb(paper) + (255,))
    draw = ImageDraw.Draw(canvas)
    src = photo.convert("RGB")
    head_at, text_at = measurer(brand, client, "nadpis"), measurer(brand, client, "text")
    bold_at = measurer(brand, client, "nadpis", PRODUCT_WEIGHT)
    # štítok v akcente značky, aby sa líšil od tlačidla; bez akcentu (alebo keď na ploche splýva) v primárnej
    accent = norm_hex(colors.get(banner.get("stitok_farba") or "akcent"))
    tag_fill = accent if accent and (banner.get("stitok_farba") or contrast(accent, paper) >= 1.5) else main
    tag_ink = "#ffffff" if contrast("#ffffff", tag_fill) >= BUTTON_WHITE_MIN else text_on(tag_fill, ink)[0]
    narrow = W / H < 0.35                                   # 160×600
    dropped = set()

    def place_photo(box):
        x0, y0, x1, y1 = (round(v) for v in box)
        size = (x1 - x0, y1 - y0)
        if banner.get("rezim") in ("contain", "vyrez"):
            m = 0.07 * min(size)
            top = m                                         # pri úzkej ploche alebo širokom logu začína produkt až pod logom
            wide_logo = (logo_size(size) or (0, 1))[0] >= 1.6 * (logo_size(size) or (0, 1))[1]
            if (wide_logo or size[0] < 1.5 * size[1]) and banner.get("logo") != "none":
                top += logo_space(size) + (0.02 * H if gdn else max(0, 0.05 * H - y0))
            image, scale, problem = product_on_tint(src, size, (m, top, size[0] - m, size[1] - m),
                                                    tint_rgb(banner, colors, paper, main), banner)
            canvas.paste(image, (x0, y0))
            if problem:
                info["findings"].append(("CHYBA", problem))
        else:
            crop, scale = cover_box(src.size, size, tuple(banner.get("stred", (0.5, 0.5))))
            canvas.paste(src.crop(crop).resize(size, Image.LANCZOS), (x0, y0))
        info["scale"] = scale / k
        info["photo_box"] = (0, 0, w, h)
        place_logo((x0, y0, x1, y1))

    def logo_size(size):
        """Logo podľa tvaru: štvorcové alebo okrúhle vyššie, na šírku nižšie."""
        logo = logo_image(brand, client, hex_rgb(paper))
        if not logo:
            return None
        ratio = logo.width / logo.height
        height = min((0.21 if ratio < 1.6 else 0.15) * min(size), 0.42 * size[0] / ratio)
        return round(height * ratio), round(height)

    def logo_space(size):
        got = logo_size(size)
        return got[1] if got else 0

    def place_logo(box):
        pos = banner.get("logo")
        got = logo_size((box[2] - box[0], box[3] - box[1]))
        if pos == "none":
            return
        if not got:
            info["findings"].append(("POZOR", "brand manuál nemá logo, banner je bez neho"))
            return
        lw, lh = got
        m = 0.05 * min(box[2] - box[0], box[3] - box[1])
        lx0, ly0 = max(box[0] + m, sx0 if box[0] == 0 else 0), max(box[1] + m, (0 if gdn else 0.05 * H) if box[1] == 0 else 0)
        lx1, ly1 = min(box[2] - m, sx1 if box[2] == W else W), min(box[3] - m, sy1 if box[3] == H else H)

        def spot(pos):
            """Poloha loga v rohu, verzia loga pre podklad a podiel obrysu, ktorý na ňom nevidno."""
            x = round(lx0 if pos.endswith("left") else lx1 - lw)
            y = round(ly0 if pos.startswith("top") else ly1 - lh)
            under = mean_rgb(canvas.convert("RGB"), (x, y, x + lw, y + lh))
            logo = logo_image(brand, client, under)
            return x, y, logo, logo_lost(logo, under)

        if not pos:                                         # bez zadania: vpravo hore, ak tam logo splýva, vľavo hore
            pos = next((c for c in ("top-right", "top-left") if spot(c)[3] < LOGO_LOST_SHARE), "top-right")
        x, y, logo, lost = spot(pos)
        if lost >= LOGO_LOST_SHARE or banner.get("logo_podklad"):
            p = round(0.18 * lh)                            # logo na fotke nevidno: plôška vo farbe pozadia
            logo = logo_image(brand, client, hex_rgb(paper))
            x, y = (x + p if pos.endswith("left") else x - p), (y + p if pos.startswith("top") else y - p)
            draw.rounded_rectangle((x - p, y - p, x + lw + p, y + lh + p), radius=round(radius * (lh + 2 * p) * 0.5),
                                   fill=hex_rgb(paper) + (255,))
        canvas.alpha_composite(logo.resize((lw, lh), Image.LANCZOS), (x, y))
        info["logo_box"] = (x, y, x + lw, y + lh)

    def plan(px, names, bw, head_lines, inline):
        """Rozmery prvkov pri veľkosti názvu px: zoznam (prvok, výška, údaje) alebo None, keď sa na šírku nezmestia."""
        small = max(round(px * 0.46), round(floor))
        out = []
        for name in names:
            if name == "stitok":
                fits = [t for t in (banner["stitok"].upper(), banner["stitok"]) if head_at(small)(t) + 1.3 * small <= bw]
                if not fits:                                # veľkými písmenami, v úzkom formáte tak, ako je zadaný
                    return None
                text = fits[0]
                out.append((name, small * 1.75, (text, small)))
            elif name == "nadpis":
                lines = wrap_lines(banner["nadpis"], bw, bold_at(px), head_lines, PREPOSITIONS)
                if not lines:
                    return None
                for width in range(int(bw * 0.97), int(bw * 0.5), -max(1, int(bw * 0.03))):     # vyrovnané riadky
                    even = wrap_lines(banner["nadpis"], width, bold_at(px), head_lines, PREPOSITIONS)
                    if not even or len(even) > len(lines):
                        break
                    lines = even
                out.append((name, len(lines) * px * 1.1, (lines, px)))
            elif name == "podnadpis":
                spx = max(round(px * 0.5), round(floor))
                lines = wrap_segments(banner["podnadpis"], bw, text_at(spx), 3 if narrow else 2)
                if not lines:
                    return None
                out.append((name, len(lines) * spx * 1.3, (lines, spx)))
            elif name == "cena":
                ppx = round(px * (1.3 if w < 600 and h <= 100 else 1.6))     # v 320×100 nechaj miesto na tlačidlo
                pw = bold_at(ppx)(banner["cena"])
                notes = [(t, t == banner.get("cena_povodna")) for t in (banner.get("cena_povodna"), banner.get("cena_poznamka")) if t]
                nw = max((text_at(small)(t) for t, _ in notes), default=0)
                side = not notes or pw + 0.4 * small + nw <= bw
                if max(pw, nw) > bw:
                    return None
                used = pw + (0.4 * small + nw if notes and side else 0)
                height = max(ppx * 0.95, len(notes) * small * 1.15 if side else 0) + (0 if side else len(notes) * small * 1.2)
                out.append((name, height, (ppx, pw, notes, small, side, used)))
            elif name == "tlacidlo":
                bpx = max(round(px * 0.5), round(floor))
                btn = (head_at(bpx)(banner["tlacidlo"]) + 2.2 * bpx, 2.25 * bpx)
                price = next((e for e in out if e[0] == "cena"), None)
                if price and inline and price[2][5] + px * 0.5 + btn[0] <= bw:
                    i = out.index(price)                    # tlačidlo v riadku s cenou
                    out[i] = (price[0], max(price[1], btn[1]), price[2] + ((btn, bpx),))
                elif btn[0] > bw:
                    return None
                else:
                    out.append((name, btn[1], (btn, bpx)))
        return out

    def gaps(items, px):
        """Medzera pred každým prvkom; pred cenou je v stĺpci s názvom miesto na deliacu čiaru."""
        out = [0]
        for prev, cur in zip(items, items[1:]):
            out.append(px * (0.75 if cur[0] == "cena" and prev[0] != "cena" else 0.5 if cur[0] == "tlacidlo"
                             else 0.4 if prev[0] == "stitok" else 0.22))
        return out

    def draw_button(x, y, btn, bpx):
        draw.rounded_rectangle((x, y, x + btn[0], y + btn[1]), radius=round(min(0.5, radius) * btn[1]),
                               fill=hex_rgb(main) + (255,))
        draw.text((x + btn[0] / 2, y + btn[1] / 2), banner["tlacidlo"], font=load_font(brand, client, "nadpis", bpx),
                  fill=hex_rgb(main_ink) + (255,), anchor="mm")
        info["text_px"].append(bpx / k)

    def stack(box, names, start_px, head_lines=2, inline=False, line=True):
        """Prvky pod sebou, celok zvislo na stred. Najprv sa skúša celý obsah, potom bez menej dôležitých prvkov."""
        x0, y0, x1, y1 = box
        bw, bh = x1 - x0, y1 - y0
        names = [n for n in names if banner.get(n)]
        order = [set(), {"stitok"}, {"podnadpis"}, {"podnadpis", "stitok"}, {"podnadpis", "stitok", "tlacidlo"}]
        best = None
        for low in (cozy, floor):                           # najprv s pohodlne veľkým názvom
            for skip in order:
                keep = [n for n in names if n not in skip]
                for px in range(int(start_px), int(min(low, start_px)) - 1, -1):
                    items = plan(px, keep, bw, head_lines, inline)
                    if items and sum(i[1] for i in items) + sum(gaps(items, px)) <= bh:
                        best = (px, items, set(names) - set(keep))
                        break
                if best:
                    break
            if best:
                break
        if not best:
            info["findings"].append(("CHYBA", f"názov „{banner['nadpis']}“ a cena sa do šablóny produkt vo formáte {fmt} "
                                              f"nezmestia, skráť názov"))
            return
        px, items, gone = best
        dropped.update(gone)
        space = gaps(items, px)
        y = y0 + (bh - sum(i[1] for i in items) - sum(space)) / 2
        for (name, height, data), gap in zip(items, space):
            y += gap
            right = x1
            if name == "stitok":
                text, tpx = data
                tw = head_at(tpx)(text) + 1.3 * tpx
                draw.rounded_rectangle((x0, y, x0 + tw, y + height), radius=round(min(0.5, radius) * height * 0.6),
                                       fill=hex_rgb(tag_fill) + (255,))
                draw.text((x0 + tw / 2, y + height / 2), text, font=load_font(brand, client, "nadpis", tpx),
                          fill=hex_rgb(tag_ink) + (255,), anchor="mm")
                info["text_px"].append(tpx / k)
                right = x0 + tw
            elif name in ("nadpis", "podnadpis"):
                lines, fpx = data
                role, lg = ("nadpis", 1.1) if name == "nadpis" else ("text", 1.3)
                font = load_font(brand, client, role, fpx, PRODUCT_WEIGHT if name == "nadpis" else None)
                draw_text_block(draw, lines, font, x0, round(y), hex_rgb(ink) + (255,), line_gap=lg)
                right = x0 + max(font.getlength(t) for t in lines)
                info["text_px"].append(fpx / k)
            elif name == "cena":
                ppx, pw, notes, npx, side, used = data[:6]
                if line and gap:                            # jemná deliaca čiara nad cenou
                    ly = round(y - gap * 0.45)
                    draw.line((x0, ly, x1, ly), fill=mix(paper, ink, 0.15) + (255,), width=k)
                row = height if side else ppx * 0.95
                draw.text((x0, y + row / 2), banner["cena"], font=load_font(brand, client, "nadpis", ppx, PRODUCT_WEIGHT),
                          fill=hex_rgb(price_ink) + (255,), anchor="lm")
                nfont = load_font(brand, client, "text", npx)
                nx = x0 + pw + 0.4 * npx if side else x0
                ny = y + (row - len(notes) * npx * 1.15) / 2 if side else y + row
                for text, old in notes:
                    draw.text((nx, ny + npx * 0.575), text, font=nfont, fill=hex_rgb(ink) + (255,), anchor="lm")
                    if old:
                        draw.line((nx, ny + npx * 0.6, nx + nfont.getlength(text), ny + npx * 0.6),
                                  fill=hex_rgb(ink) + (255,), width=max(k, round(npx * 0.08)))
                    ny += npx * 1.15
                info["text_px"] += [ppx / k] + ([npx / k] if notes else [])
                right = x0 + used
                if len(data) > 6:
                    btn, bpx = data[6]
                    draw_button(x1 - btn[0], y + (height - btn[1]) / 2, btn, bpx)
                    right = x1
            else:
                btn, bpx = data
                draw_button(x0, y, btn, bpx)
                right = x0 + btn[0]
            info["content_boxes"].append((round(x0), round(y), round(right), round(y + height)))
            y += height

    everything = ("stitok", "nadpis", "podnadpis", "cena", "tlacidlo")
    pad = max(0.055 * short, sx0) if gdn else 0
    layout = produkt_layout((w, h))
    if layout == "stacked":
        py = {"vertical": 0.42, "square": 0.50}.get(fmt, 0.54 if not gdn else 0.40 if narrow else 0.50) * H
        place_photo((0, 0, W, py))
        info["boxes"].append((0, round(py), W, H))
        x0, x1, y1 = (pad, W - pad, H - pad) if gdn else (sx0, sx1, sy1)
        stack((x0, py + (pad if gdn else 0.03 * H), x1, y1), everything, 0.15 * W if gdn else (0.11 if fmt == "vertical" else 0.085) * W,
              head_lines=3 if narrow else 2, inline=True)
    elif layout == "side":
        pw = (0.53 if gdn else 0.56) * W
        place_photo((pw, 0, W, H))
        info["boxes"].append((0, 0, round(pw), H))
        x0, x1, y0, y1 = (pad, pw - pad, pad, H - pad) if gdn else (sx0, pw - 0.04 * W, sy0, sy1)
        stack((x0, y0, x1, y1), everything, 0.12 * short, head_lines=2)
    else:
        pw = {"970x250": 0.34, "728x90": 0.20}.get(fmt, 0.36) * W
        place_photo((0, 0, pw, H))
        info["boxes"].append((round(pw), 0, W, H))
        m = 0.10 * H if h >= 200 else sy0
        gap = 0.12 * H if h >= 200 else (0.24 if w >= 600 else 0.15) * H
        if w >= 600:                                        # názov a cena vedľa seba
            split = (0.70 if h >= 200 else 0.60) * W
            stack((pw + gap, m, split - gap / 2, H - m), ("stitok", "nadpis", "podnadpis"), (0.17 if h >= 200 else 0.30) * H)
            stack((split + gap / 2, m, W - gap, H - m), ("cena", "tlacidlo"), (0.20 if h >= 200 else 0.26) * H,
                  inline=h < 200, line=False)
        else:
            stack((pw + gap, m, W - gap, H - m), everything, 0.24 * H, inline=True, line=False)
    names = {"podnadpis": "riadok parametrov", "stitok": "štítok", "tlacidlo": "tlačidlo"}
    if dropped:
        info["findings"].append(("INFO", f"do formátu {fmt} sa čitateľne nezmestí: "
                                         f"{', '.join(names[d] for d in names if d in dropped)} (vynechané)"))

    out = canvas.convert("RGB").resize((w, h), Image.LANCZOS)
    scale_box = lambda b: tuple(round(v / k) for v in b)
    info["boxes"] = [scale_box(b) for b in info["boxes"]]
    info["content_boxes"] = [scale_box(b) for b in info["content_boxes"]]
    if info.get("logo_box"):
        info["logo_box"] = scale_box(info["logo_box"])
    info["text_px"] = [round(v) for v in info["text_px"]]
    return out, info


def logo_pill(canvas, info, banner, brand, client, fill, paper, place):
    """Logo na plôške vo farbe fill; keď na nej splýva, na plôške vo farbe pozadia. place = (najväčšia šírka, výška
    loga, x, y, x je pravý okraj)."""
    from PIL import Image, ImageDraw
    max_w, lh, x, y, right = place
    if banner.get("logo") == "none":
        return
    logo = logo_image(brand, client, hex_rgb(fill))
    if not logo:
        info["findings"].append(("POZOR", "brand manuál nemá logo, banner je bez neho"))
        return
    back = fill
    if logo_lost(logo, hex_rgb(fill)) >= LOGO_LOST_SHARE:
        back, logo = paper, logo_image(brand, client, hex_rgb(paper))
    ratio = logo.width / logo.height
    compact = ratio < COMPACT_LOGO
    lh *= COMPACT_LOGO_GROW if compact else 1
    side, above = (0.22, 0.22) if compact else (0.55, 0.42)             # okraj plôšky ako podiel výšky loga
    lh = min(lh, max_w / (ratio + 2 * side))
    lw, px, py = lh * ratio, side * lh, above * lh
    x = x - lw - 2 * px if right else x
    share = min(0.5, float(brand.get("rohy", 0)) * 1.4)
    ImageDraw.Draw(canvas).rounded_rectangle((x, y, x + lw + 2 * px, y + lh + 2 * py), radius=round(share * (lh + 2 * py)),
                                             fill=hex_rgb(back) + (255,))
    canvas.alpha_composite(logo.resize((round(lw), round(lh)), Image.LANCZOS), (round(x + px), round(y + py)))
    info["logo_box"] = (round(x + px), round(y + py), round(x + px + lw), round(y + py + lh))


def render_karta(banner, fmt, brand, client, photo):
    """Šablóna karta: fotka cez celý banner, logo na plôške hore a karta s nadpisom, podnadpisom, cenou (poznámka nad
    ňou) a tlačidlom. Karta je vysoká podľa obsahu a sedí pri spodku (v širokom páse vpravo). Čo sa čitateľne nezmestí,
    vynechá sa: najprv podnadpis, potom tlačidlo. Vracia (obrázok RGB, info) ako render."""
    from PIL import Image, ImageDraw
    w, h = FORMATS[fmt]
    k = 2 if min(w, h) >= 600 else 4
    W, H = w * k, h * k
    short = min(W, H)
    gdn = fmt in GDN_FORMATS
    colors = brand["farby"]
    paper = norm_hex(banner.get("pozadie") or colors.get("pozadie")) or "#ffffff"
    text_col = norm_hex(colors.get("text")) or "#222222"
    primary = norm_hex(colors["primarna"])
    fill = norm_hex(colors[banner.get("farba") or "primarna"])
    ink = text_on(fill, text_col)[0]
    accent = norm_hex(colors.get("akcent"))
    if contrast(fill, paper) < 1.25:                        # svetlá karta: nadpis a tlačidlo v primárnej
        head_ink, btn_fill = (primary if contrast(primary, fill) >= CONTRAST_LARGE else ink), primary
    else:
        head_ink, btn_fill = ink, accent if accent and contrast(accent, fill) >= 1.8 else paper
    btn_ink = "#ffffff" if contrast("#ffffff", btn_fill) >= BUTTON_WHITE_MIN else text_on(btn_fill, text_col)[0]
    radius = float(brand.get("rohy", 0))
    floor = (GDN_MIN_TEXT_PX if gdn else MIN_TEXT_SHARE * min(w, h) + 0.5) * k
    # nadpis pod touto veľkosťou: radšej vynechaj podnadpis
    cozy = (max(16, 0.068 * w if h >= 200 and w < 400 else 0) if gdn else 0.055 * min(w, h)) * k
    sx0, sy0, sx1, sy1 = (v * k for v in safe_px(fmt, (w, h)))
    info = {"format": fmt, "template": "karta", "boxes": [], "content_boxes": [], "text_px": [], "findings": [],
            "contrast": contrast(ink, fill)}
    src = photo.convert("RGB")
    crop, scale = cover_box(src.size, (W, H), tuple(banner.get("stred", (0.5, 0.5))))
    canvas = src.crop(crop).resize((W, H), Image.LANCZOS).convert("RGBA")
    info["scale"], info["photo_box"] = scale / k, (0, 0, w, h)
    draw = ImageDraw.Draw(canvas)
    bold_at, text_at = measurer(brand, client, "nadpis", PRODUCT_WEIGHT), measurer(brand, client, "text")
    layout = "row" if w / h > 6 else "right" if w / h > 2.2 else "left" if w / h > 1.5 else "bottom"
    tall = h / w > 1.8
    pad = (0.065 if gdn else 0.05) * short if layout != "row" else 0.14 * H
    edge = max(0.035 * short, sx0) if gdn else 0            # okraj karty v nahrávanom banneri

    def rounded(box, share, color):
        draw.rounded_rectangle(box, radius=round(share), fill=hex_rgb(color) + (255,))

    def text(x, y, line, role, px, color, anchor="la", weight=None):
        draw.text((x, y), line, font=load_font(brand, client, role, px, weight), fill=hex_rgb(color) + (255,), anchor=anchor)

    def price_size(px, bw=None):
        """Cena s prečiarknutou cenou vedľa a poznámkou nad ňou (do šírky bw aj na dva riadky):
        (šírka, výška, veľkosť ceny, veľkosť poznámky, riadky poznámky)."""
        big, small = round(px * 1.05), max(round(px * 0.48), round(floor))
        note, old = banner.get("cena_poznamka"), banner.get("cena_povodna")
        width = bold_at(big)(banner["cena"]) + (0.5 * small + text_at(small)(old) if old else 0)
        notes = [note] if note else []
        if note and bw and text_at(small)(note) > bw:
            notes = wrap_lines(note, bw, text_at(small), 2, PREPOSITIONS) or notes
        return max([width] + [text_at(small)(n) for n in notes]), big * 1.05 + small * 1.3 * len(notes), big, small, notes

    def draw_price(x, y, size):
        _, _, big, small, notes = size
        for note in notes:
            text(x, y, note, "text", small, ink)
            y += small * 1.3
            info["text_px"].append(small / k)
        text(x, y + big * 0.525, banner["cena"], "nadpis", big, head_ink, "lm", PRODUCT_WEIGHT)
        info["text_px"].append(big / k)
        if banner.get("cena_povodna"):
            ox = x + bold_at(big)(banner["cena"]) + 0.5 * small
            text(ox, y + big * 0.525, banner["cena_povodna"], "text", small, ink, "lm")
            draw.line((ox, y + big * 0.55, ox + text_at(small)(banner["cena_povodna"]), y + big * 0.55),
                      fill=hex_rgb(ink) + (255,), width=max(k, round(small * 0.08)))
            info["text_px"].append(small / k)

    def button_size(px):
        bpx = max(round(px * 0.52), round(floor))
        return bold_at(bpx)(banner["tlacidlo"]) + 2.4 * bpx, 2.4 * bpx, bpx

    def draw_button(x, y, width, height, bpx):
        rounded((x, y, x + width, y + height), min(0.5, radius * 1.4) * height, btn_fill)
        text(x + width / 2, y + height / 2, banner["tlacidlo"], "nadpis", bpx, btn_ink, "mm", PRODUCT_WEIGHT)
        info["content_boxes"].append((round(x), round(y), round(x + width), round(y + height)))
        info["text_px"].append(bpx / k)

    def plan(px, bw, skip):
        """Výška a prvky obsahu karty pri veľkosti nadpisu px, None keď sa na šírku nezmestia."""
        head = wrap_lines(banner["nadpis"], bw, bold_at(px), 3 if w < 200 else 2, PREPOSITIONS)
        if not head:
            return None
        spx = max(round(px * 0.56), round(floor))
        sub = []
        if banner.get("podnadpis") and "podnadpis" not in skip:
            sub = wrap_lines(banner["podnadpis"], bw, text_at(spx), 4 if tall else 2, PREPOSITIONS)
            if sub is None:
                return None
        price = price_size(px, bw) if banner.get("cena") else None
        btn = button_size(px) if banner.get("tlacidlo") and "tlacidlo" not in skip else None
        if (price and price[0] > bw) or (btn and btn[0] > bw):
            return None
        inline = bool(price and btn and not tall and price[0] + px * 0.5 + btn[0] <= bw)
        height = len(head) * px * 1.1 + (len(sub) * spx * 1.25 + px * 0.3 if sub else 0)
        if price:
            height += px * 0.55 + (max(price[1], btn[1]) if inline else price[1])
        if btn and not inline:
            height += px * 0.55 + btn[1]
        return {"px": px, "spx": spx, "head": head, "sub": sub, "price": price, "btn": btn, "inline": inline, "h": height}

    def best_plan(bw, bh, start):
        order = [set(), {"podnadpis"}, {"podnadpis", "tlacidlo"}]
        for low in (cozy, floor):
            for skip in order:
                for px in range(int(start), int(min(low, start)) - 1, -1):
                    got = plan(px, bw, skip)
                    if got and got["h"] <= bh:
                        return got, {f for f in skip if banner.get(f)}
        return None, set()

    def card(box_w, max_h, start, x, bottom, middle=False):
        """Karta šírky box_w: výška podľa obsahu, spodok na bottom (alebo zvislo na stred banneru)."""
        got, gone = best_plan(box_w - 2 * pad, max_h - 2 * pad, start)
        if not got:
            info["findings"].append(("CHYBA", f"text „{banner['nadpis']}“ sa do šablóny karta vo formáte {fmt} nezmestí, skráť ho"))
            return
        ch = got["h"] + 2 * pad
        top = (H - ch) / 2 if middle else bottom - ch
        rounded((x, top, x + box_w, top + ch), radius * 0.15 * short, fill)
        info["boxes"].append((round(x), round(top), round(x + box_w), round(top + ch)))
        px, tx, y, right = got["px"], x + pad, top + pad, x + box_w - pad
        start_y = y
        draw_text_block(draw, got["head"], load_font(brand, client, "nadpis", px, PRODUCT_WEIGHT), tx, round(y),
                        hex_rgb(head_ink) + (255,), line_gap=1.1)
        info["text_px"].append(px / k)
        y += len(got["head"]) * px * 1.1
        if got["sub"]:
            y += px * 0.3
            draw_text_block(draw, got["sub"], load_font(brand, client, "text", got["spx"]), tx, round(y),
                            hex_rgb(ink) + (255,), line_gap=1.25)
            info["text_px"].append(got["spx"] / k)
            y += len(got["sub"]) * got["spx"] * 1.25
        if got["price"]:
            y += px * 0.55
            row = max(got["price"][1], got["btn"][1]) if got["inline"] else got["price"][1]
            draw_price(tx, y + (row - got["price"][1]) / 2, got["price"])
            if got["inline"]:
                bw_, bh_, bpx = got["btn"]
                draw_button(right - bw_, y + row - bh_, bw_, bh_, bpx)
            y += row
        info["content_boxes"].append((round(tx), round(start_y), round(right), round(y)))
        if got["btn"] and not got["inline"]:
            bw_, bh_, bpx = got["btn"]
            draw_button(tx, y + px * 0.55, right - tx if tall else bw_, bh_, bpx)      # na výšku cez celú kartu
        if gone:
            names = {"podnadpis": "podnadpis", "tlacidlo": "tlačidlo"}
            info["findings"].append(("INFO", f"do formátu {fmt} sa čitateľne nezmestí: "
                                             f"{', '.join(names[g] for g in names if g in gone)} (vynechané)"))

    def place_logo(max_w, lh, x, y, right=False):
        logo_pill(canvas, info, banner, brand, client, fill, paper, (max_w, lh, x, y, right))

    to_right = banner.get("logo") == "top-right"
    if layout == "bottom":
        x0 = edge if gdn else sx0 - pad
        full = W - 2 * x0 if gdn else sx1 + pad - x0
        box_w = full * (0.80 if fmt == "square" else 1)
        bottom = H - edge if gdn else sy1 + pad
        max_h = {"square": 0.56, "portrait": 0.54, "vertical": 0.46}.get(fmt, 0.64 if tall else 0.60) * H
        start = (0.115 if tall else 0.085) * W if gdn else {"vertical": 0.095}.get(fmt, 0.078) * W
        card(box_w, max_h, start, x0, bottom)
        ly = edge if gdn else BLOK_LOGO_TOP.get(fmt, BLOK_LOGO_TOP["default"]) * H
        place_logo(0.62 * full, (0.065 if w < 200 else 0.075 if gdn and not tall else 0.055 if tall else 0.06) * H * (0.8 if tall else 1),
                   W - x0 if to_right else x0, ly, to_right)
    elif layout == "left":                                  # 1,91:1: karta vľavo, motív vpravo
        x0 = sx0 - pad
        card(0.50 * W, 0.70 * H, 0.105 * H, x0, sy1 + pad)
        place_logo(0.40 * W, 0.075 * H, W - x0 if to_right else x0, 0.04 * H, to_right)
    elif layout == "right" and w >= 600:                    # 970×250: karta vpravo na celú výšku
        card(0.46 * W, H - 2 * edge, 0.19 * H, W - edge - 0.46 * W, 0, middle=True)
        place_logo(0.26 * W, 0.17 * H, edge, edge)
    elif layout == "right":                                 # 320×100
        pad = 0.10 * H
        card(0.60 * W, H - 2 * edge, 0.24 * H, W - edge - 0.60 * W, 0, middle=True)
        place_logo(0.32 * W, 0.20 * H, edge, edge)
    else:                                                   # 728×90: nadpis, cena a tlačidlo v jednom riadku
        x0, x1, gap = 0.30 * W, W - edge, 0.26 * H
        rounded((x0, edge, x1, H - edge), radius * 0.3 * H, fill)
        info["boxes"].append((round(x0), round(edge), round(x1), round(H - edge)))
        right = x1 - pad
        if banner.get("tlacidlo"):
            bw_, bh_, bpx = button_size(0.25 * H)
            draw_button(right - bw_, (H - bh_) / 2, bw_, bh_, bpx)
            right -= bw_ + gap
        if banner.get("cena"):
            size = price_size(0.27 * H)
            width, height = size[:2]
            draw_price(right - width, (H - height) / 2, size)
            info["content_boxes"].append((round(right - width), round((H - height) / 2), round(right), round((H + height) / 2)))
            right -= width + gap
        tx, room = x0 + pad * 1.3, H - 2 * edge - 0.12 * H
        sub, px = banner.get("podnadpis"), int(0.30 * H)
        for with_sub in ((True, False) if sub else (False,)):
            found = None
            for px in range(int(0.30 * H), int(floor if not with_sub else cozy) - 1, -1):
                lines = wrap_lines(banner["nadpis"], right - tx, bold_at(px), 1 if with_sub else 2, PREPOSITIONS)
                spx = max(round(px * 0.56), round(floor))
                if lines and (not with_sub or text_at(spx)(sub) <= right - tx) \
                        and len(lines) * px * 1.1 + (spx * 1.35 if with_sub else 0) <= room:
                    found = lines, spx, with_sub
                    break
            if found:
                break
        if not found:
            info["findings"].append(("CHYBA", f"text „{banner['nadpis']}“ sa do šablóny karta vo formáte {fmt} nezmestí, skráť ho"))
        else:
            lines, spx, with_sub = found
            total = len(lines) * px * 1.1 + (spx * 1.35 if with_sub else 0)
            y = (H - total) / 2
            draw_text_block(draw, lines, load_font(brand, client, "nadpis", px, PRODUCT_WEIGHT), tx, round(y),
                            hex_rgb(head_ink) + (255,), line_gap=1.1)
            info["text_px"].append(px / k)
            if with_sub:
                text(tx, y + len(lines) * px * 1.1 + spx * 0.1, sub, "text", spx, ink)
                info["text_px"].append(spx / k)
            elif sub:
                info["findings"].append(("INFO", f"do formátu {fmt} sa čitateľne nezmestí: podnadpis (vynechané)"))
            info["content_boxes"].append((round(tx), round(y), round(right), round(y + total)))
        place_logo(0.24 * W, 0.30 * H, edge, edge)

    out = canvas.convert("RGB").resize((w, h), Image.LANCZOS)
    scale_box = lambda b: tuple(round(v / k) for v in b)
    info["boxes"] = [scale_box(b) for b in info["boxes"]]
    info["content_boxes"] = [scale_box(b) for b in info["content_boxes"]]
    if info.get("logo_box"):
        info["logo_box"] = scale_box(info["logo_box"])
    info["text_px"] = [round(v) for v in info["text_px"]]
    return out, info


def render_vrstvy(banner, fmt, brand, client, photo):
    """Šablóna vrstvy: jednofarebný podklad, fotka v zaoblenom ráme s logom na plôške a prekrývajúce sa karty: nadpis
    v primárnej farbe a menšia karta vo farbe pozadia s podnadpisom (kontakt, výhoda, cena). Karty sú veľké podľa textu.
    Na výšku sú karty nad fotkou a tlačidlo na jej spodnej hrane, inak je fotka vľavo a karty cez jej pravý okraj.
    Vracia (obrázok RGB, info) ako render."""
    from PIL import Image, ImageDraw
    w, h = FORMATS[fmt]
    k = 2 if min(w, h) >= 600 else 4
    W, H = w * k, h * k
    short = min(W, H)
    gdn = fmt in GDN_FORMATS
    colors = brand["farby"]
    paper = norm_hex(banner.get("pozadie") or colors.get("pozadie")) or "#ffffff"
    text_col = norm_hex(colors.get("text")) or "#222222"
    main = norm_hex(colors[banner.get("farba") or "primarna"])
    as_hex = lambda rgb: "#%02x%02x%02x" % tuple(rgb)
    if banner.get("podklad"):
        base = norm_hex(colors.get(banner["podklad"], banner["podklad"]))
    else:                                                   # tmavý odtieň primárnej; pri tmavej značke svetlý
        base = as_hex(mix(main, "#000000", 0.55))
        if contrast(main, base) < 1.4:
            base = as_hex(mix(paper, main, 0.18))
    head_ink = text_on(main, text_col)[0]
    sub_ink = main if contrast(main, paper) >= CONTRAST_MIN else text_on(paper, text_col)[0]
    accent = norm_hex(colors.get("akcent"))
    # tlačidlo leží na podklade aj na fotke, musí sa líšiť od podkladu aj od karty
    btn_fill = accent if accent and contrast(accent, base) >= 1.5 else (main if contrast(main, base) >= 2 else paper)
    btn_ink = "#ffffff" if contrast("#ffffff", btn_fill) >= BUTTON_WHITE_MIN else text_on(btn_fill, text_col)[0]
    radius = float(brand.get("rohy", 0))
    corner = radius * 0.15 * short
    floor = (GDN_MIN_TEXT_PX if gdn else MIN_TEXT_SHARE * min(w, h) + 0.5) * k
    sx0, sy0, sx1, sy1 = (v * k for v in safe_px(fmt, (w, h)))
    info = {"format": fmt, "template": "vrstvy", "boxes": [(0, 0, W, H)], "content_boxes": [], "text_px": [],
            "findings": [], "contrast": contrast(head_ink, main)}
    canvas = Image.new("RGBA", (W, H), hex_rgb(base) + (255,))
    draw = ImageDraw.Draw(canvas)
    src = photo.convert("RGB")
    bold_at, text_at = measurer(brand, client, "nadpis", PRODUCT_WEIGHT), measurer(brand, client, "text")
    edge = max(0.045 * short, sx0) if gdn else 0.05 * short
    sub, button = banner.get("podnadpis"), banner.get("tlacidlo")
    gone = []

    def place_photo(box, free=None):
        """Fotka v zaoblenom ráme; produkt na bielom (contain, vyrez) na svetlom odtieni primárnej farby a len v časti,
        ktorú neprekryjú karty (free = x, kde karty začínajú)."""
        x0, y0, x1, y1 = (round(v) for v in box)
        size = (x1 - x0, y1 - y0)
        if banner.get("rezim") in ("contain", "vyrez"):
            m = 0.07 * min(size)
            plain = {key: v for key, v in banner.items() if key != "podklad"}       # podklad je tu farba banneru
            image, scale, problem = product_on_tint(src, size, (m, m, (min(free, x1) - x0 if free else size[0]) - m, size[1] - m),
                                                    tint_rgb(plain, colors, paper, main), banner)
            if problem:
                info["findings"].append(("CHYBA", problem))
        else:
            crop, scale = cover_box(src.size, size, tuple(banner.get("stred", (0.5, 0.5))))
            image = src.crop(crop).resize(size, Image.LANCZOS)
        mask = Image.new("L", size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=round(corner), fill=255)
        canvas.paste(image, (x0, y0), mask)
        info["scale"], info["photo_box"] = scale / k, (0, 0, w, h)

    def fit(text, at, start, low, max_w, max_h, max_lines):
        """Najväčšie písmo, pri ktorom sa text zmestí: (px, riadky, šírka, výška) alebo None."""
        for px in range(int(start), int(low) - 1, -1):
            lines = wrap_lines(text, max_w, at(px), max_lines, PREPOSITIONS)
            if lines and len(lines) * px * 1.15 <= max_h:
                for width in range(int(max_w * 0.96), int(max_w * 0.45), -max(1, int(max_w * 0.04))):   # vyrovnané riadky
                    even = wrap_lines(text, width, at(px), max_lines, PREPOSITIONS)
                    if not even or len(even) > len(lines):
                        break
                    lines = even
                return px, lines, max(at(px)(t) for t in lines), len(lines) * px * 1.15
        return None

    def card(x, y, pads, got, role, fill, ink, center):
        """Karta veľká podľa textu. Vracia jej (x1, y1)."""
        px, lines, tw, th = got
        padx, pady = pads
        x1, y1 = x + tw + 2 * padx, y + th + 2 * pady
        draw.rounded_rectangle((x, y, x1, y1), radius=round(corner), fill=hex_rgb(fill) + (255,))
        font = load_font(brand, client, role, px, PRODUCT_WEIGHT if role == "nadpis" else None)
        for i, line in enumerate(lines):
            tx = x + padx + ((tw - font.getlength(line)) / 2 if center else 0)
            draw.text((tx, y + pady + (i + 0.5) * px * 1.15), line, font=font, fill=hex_rgb(ink) + (255,), anchor="lm")
        info["content_boxes"].append((round(x + padx), round(y + pady), round(x + padx + tw), round(y + pady + th)))
        info["text_px"].append(px / k)
        return x1, y1

    def cards(x0, x1, y0, max_h, start, center, head_lines=2, offset=0.16, middle=False, sub=sub):
        """Dvojica prekrývajúcich sa kariet v stĺpci x0–x1 od y0: podnadpis je posunutý doprava. Vracia spodok (alebo
        None). Keď sa podnadpis nezmestí, ostane len nadpis."""
        zone = x1 - x0
        pad = (0.055 if gdn else 0.05) * short
        for with_sub in ((True, False) if sub else (False,)):
            for px in range(int(start), int(floor) - 1, -1):
                pads = (max(0.6 * px, 0.6 * pad), max(0.55 * px, 0.5 * pad))
                head = fit(banner["nadpis"], bold_at, px, px, zone * (1 if not with_sub else 0.96) - 2 * pads[0], max_h, head_lines)
                if not head:
                    continue
                height, small = head[3] + 2 * pads[1], None
                if with_sub:
                    spx = max(round(px * 0.58), round(floor))
                    small = fit(sub, text_at, spx, spx, zone * (1 - offset * 0.5) - 1.6 * spx, max_h, 2 if not center else 3)
                    if not small:
                        continue
                    spads = (0.8 * spx, 0.6 * spx)
                    lap = min(pads[1] * 0.6, spads[1])      # prekrytie kariet, text nadpisu ostáva voľný
                    height += small[3] + 2 * spads[1] - lap
                if height > max_h:
                    continue
                y = y0 + (max_h - height) / 2 if middle else y0
                right, bottom = card(x0, y, pads, head, "nadpis", main, head_ink, center)
                if small:
                    sw = small[2] + 2 * spads[0]
                    sx = min(max(x0 + offset * zone, right - sw + offset * zone), x1 - sw)
                    _, bottom = card(sx, bottom - lap, spads, small, "text", paper, sub_ink, center)
                elif sub:
                    gone.append("podnadpis")
                return bottom
        info["findings"].append(("CHYBA", f"text „{banner['nadpis']}“ sa do šablóny vrstvy vo formáte {fmt} nezmestí, skráť ho"))
        return None

    def button_box(px):
        bpx = max(round(px), round(floor))
        return bold_at(bpx)(button) + 2.6 * bpx, 2.6 * bpx, bpx

    def draw_button(x, y, size, width=None):
        bw, bh, bpx = size
        bw = width or bw
        draw.rounded_rectangle((x, y, x + bw, y + bh), radius=round(min(0.5, radius * 1.4) * bh), fill=hex_rgb(btn_fill) + (255,))
        draw.text((x + bw / 2, y + bh / 2), button, font=load_font(brand, client, "nadpis", bpx, PRODUCT_WEIGHT),
                  fill=hex_rgb(btn_ink) + (255,), anchor="mm")
        info["content_boxes"].append((round(x), round(y), round(x + bw), round(y + bh)))
        info["text_px"].append(bpx / k)

    def place_logo(max_w, lh, x, y, right=False):
        logo_pill(canvas, info, banner, brand, client, main, paper, (max_w, lh, x, y, right))

    ratio = w / h
    if ratio < 0.9:                                         # na výšku: karty hore, pod nimi fotka
        pad = 0.05 * short
        x0, x1 = (edge, W - edge) if gdn else (sx0 - pad * 0.6, sx1 + pad * 0.6)
        y0 = edge * 1.2 if gdn else sy0 - 0.02 * H
        bottom = cards(x0, x1, y0, (0.42 if w < 200 else 0.38) * H, (0.125 if gdn else 0.10) * W, True, 3 if w < 200 else 2)
        size = button_box(0.07 * W if w >= 200 else 0) if button else None
        py0 = (bottom or y0) + 0.028 * H
        py1 = H - edge - (size[1] * 0.62 if size else 0) if gdn else H - edge
        px0, px1 = (x0, x1) if gdn else (edge, W - edge)
        place_photo((px0, py0, px1, py1))
        lh = (0.034 if w >= 200 else 0.03) * H
        place_logo(0.55 * (px1 - px0), lh, px0 + 0.04 * W, py0 + 0.04 * W)
        if size:
            width = max(size[0], 0.6 * (x1 - x0))
            draw_button((W - width) / 2, H - edge - size[1], size, width)
    elif ratio <= 2.2:                                      # štvorec a na šírku: fotka vľavo, karty cez jej okraj
        wide = ratio > 1.5
        photo_x1 = (0.50 if wide else 0.52) * W
        x0 = (0.43 if wide else 0.41) * W
        place_photo((edge, edge, photo_x1, H - edge), x0)
        x1 = W - edge if gdn else sx1 + 0.03 * short
        size = button_box(0.052 * short) if button else None
        space = H - 2 * edge - 0.04 * H - (size[1] * 1.05 if size else 0)
        top = edge + 0.02 * H if gdn else max(edge + 0.02 * H, sy0 - 0.03 * H)
        room = space if gdn else sy1 + 0.03 * H - top
        bottom = cards(x0, x1, top, room, (0.125 if wide else 0.115 if gdn else 0.098) * short, False, 3, middle=True)
        if size and bottom:
            draw_button(x0, min(bottom + 0.035 * H, H - edge - 0.02 * H - size[1]), size)
        place_logo(0.26 * W, (0.07 if gdn else 0.055) * H, edge + 0.03 * short, edge + 0.03 * short)
    else:                                                   # pás: fotka vľavo, karty v strede, tlačidlo vpravo
        if w < 600:
            edge = 0.07 * H
        small = h < 200
        photo_x1 = (0.34 if w < 600 else 0.24 if small else 0.40) * W
        x0 = photo_x1 - (0.05 if w < 600 else 0.03 if small else 0.06) * W
        place_photo((edge, edge, photo_x1, H - edge), x0)
        size = button_box((0.15 if small else 0.10) * H) if button else None
        x1 = W - edge
        if size and w >= 600:
            x1 -= size[0] + 0.12 * H
            draw_button(W - edge - size[0], (H - size[1]) / 2, size)
        if small and w >= 600 and sub:                      # 728×90: karty vedľa seba, svetlá nižšie
            size2 = fit(sub, text_at, 0.17 * H, floor, 0.30 * W, 0.5 * H, 2)
            if not size2:
                gone.append("podnadpis")
            sw = size2[2] + 1.6 * size2[0] if size2 else 0
            head = fit(banner["nadpis"], bold_at, 0.27 * H, floor, x1 - x0 - sw - 0.30 * H, 0.66 * H, 2)
            if not head:
                info["findings"].append(("CHYBA", f"text „{banner['nadpis']}“ sa do šablóny vrstvy vo formáte {fmt} nezmestí, skráť ho"))
            else:
                y = (H - head[3] - 0.24 * H) / 2
                right, _ = card(x0, y, (0.20 * H, 0.12 * H), head, "nadpis", main, head_ink, False)
                if size2:
                    sh = size2[3] + 1.0 * size2[0]
                    card(right - 0.08 * H, H - edge - sh, (0.8 * size2[0], 0.5 * size2[0]), size2, "text", paper, sub_ink, False)
        else:
            under = size[1] + 0.05 * H if size and w < 600 else 0
            hide = w < 600 and bool(button)                 # 320×100: nadpis a tlačidlo, na podnadpis niet miesta
            if hide and sub:
                gone.append("podnadpis")
            bottom = cards(x0, x1, edge, H - 2 * edge - under, (0.22 if small else 0.17) * H, False, 2,
                           offset=0.30 if not small else 0.16, middle=not under, sub=None if hide else sub)
            if size and w < 600 and bottom:
                draw_button(x0, min(bottom + 0.05 * H, H - edge - size[1]), size)
        place_logo((0.16 if small else 0.2) * W, (0.16 if small else 0.10) * H, edge + 0.05 * H, edge + 0.05 * H)
    if gone:
        info["findings"].append(("INFO", f"do formátu {fmt} sa čitateľne nezmestí: {', '.join(dict.fromkeys(gone))} (vynechané)"))

    out = canvas.convert("RGB").resize((w, h), Image.LANCZOS)
    scale_box = lambda b: tuple(round(v / k) for v in b)
    info["boxes"] = [scale_box(b) for b in info["boxes"]]
    info["content_boxes"] = [scale_box(b) for b in info["content_boxes"]]
    if info.get("logo_box"):
        info["logo_box"] = scale_box(info["logo_box"])
    info["text_px"] = [round(v) for v in info["text_px"]]
    return out, info


def render_plagat(banner, fmt, brand, client, photo):
    """Šablóna plagát: jednofarebné pozadie, na ňom vyrezaný produkt a texty: podnadpis (názov produktu) nad nadpisom,
    nadpis, štítok s ponukou, poznámka pod ním (povinný text, napr. pri splátkach) a tlačidlo. Na výšku a vo štvorci sú
    texty hore na stred a produkt pod nimi, na šírku texty vľavo a produkt vpravo. Štítok a poznámka patria k sebe:
    vynechajú sa len spolu. Vracia (obrázok RGB, info) ako render."""
    from PIL import Image, ImageDraw
    w, h = FORMATS[fmt]
    k = 2 if min(w, h) >= 600 else 4
    W, H = w * k, h * k
    short = min(W, H)
    gdn = fmt in GDN_FORMATS
    colors = brand["farby"]
    paper = norm_hex(banner.get("pozadie") or colors.get("pozadie")) or "#ffffff"
    text_col = norm_hex(colors.get("text")) or "#222222"
    tint = banner.get("podklad") or banner.get("farba") or "primarna"
    base = norm_hex(colors.get(tint, tint))
    ink = text_on(base, text_col)[0]
    accent = norm_hex(colors.get(banner.get("stitok_farba") or "akcent"))
    tag_fill = accent if accent and contrast(accent, base) >= 1.5 else (paper if contrast(paper, base) >= 1.5 else text_col)
    readable = lambda fill: "#ffffff" if contrast("#ffffff", fill) >= BUTTON_WHITE_MIN else text_on(fill, text_col)[0]
    tag_ink = readable(tag_fill)
    btn_fill = paper if contrast(paper, base) >= 1.5 else norm_hex(colors["primarna"])
    btn_ink = base if contrast(base, btn_fill) >= CONTRAST_MIN else readable(btn_fill)
    radius = float(brand.get("rohy", 0))
    floor = (GDN_MIN_TEXT_PX if gdn else MIN_TEXT_SHARE * min(w, h) + 1) * k
    cozy = (15 if gdn else 0.055 * min(w, h)) * k
    sx0, sy0, sx1, sy1 = (v * k for v in safe_px(fmt, (w, h)))
    info = {"format": fmt, "template": "plagat", "boxes": [], "content_boxes": [], "text_px": [], "findings": [],
            "contrast": contrast(ink, base)}
    canvas = Image.new("RGBA", (W, H), hex_rgb(base) + (255,))
    front = Image.new("RGBA", (W, H), (0, 0, 0, 0))         # texty a logo ležia nad produktom
    draw = ImageDraw.Draw(front)
    src = photo.convert("RGB")
    bold_at, text_at = measurer(brand, client, "nadpis", PRODUCT_WEIGHT), measurer(brand, client, "text")
    edge = max(0.05 * short, sx0) if gdn else 0
    tag_pad = 1.3 if w < 200 else 1.9                       # okraje textu v štítku (násobok písma)

    def place_product(box):
        """Vyrezaný produkt vpísaný do box, na čistej farbe. Tieň sa nepridáva, ostáva len vyfotený."""
        cut, share = cut_product(src, bool(banner.get("vyrez_diery")))
        target, scale = contain_box(cut.size, box)
        size = (target[2] - target[0], target[3] - target[1])
        cut = cut.resize(size, Image.LANCZOS)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        layer.paste(cut, target[:2])
        canvas.alpha_composite(layer)
        info["scale"], info["photo_box"] = scale / k, (0, 0, w, h)
        if "cutout" not in src.info and edge_diff(src, (255, 255, 255)) > EDGE_DIFF_WARN:
            info["findings"].append(("CHYBA", "šablóna plagat potrebuje produkt na bielom alebo priehľadnom pozadí, táto fotka "
                                              "ho nemá. Pre fotku z prostredia použi šablónu karta alebo vrstvy"))
        elif share < CUT_MIN_SHARE:
            info["findings"].append(("CHYBA", "vyrezanie ubralo veľkú časť produktu (biely alebo veľmi svetlý produkt): použi "
                                              "fotku s priehľadným pozadím"))

    def plan(px, bw, skip, head_lines):
        """Prvky textu pri veľkosti nadpisu px: [(názov, výška, riadky, písmo, medzera pred ním)] alebo None."""
        out = []
        small = max(round(px * 0.44), round(floor))
        if banner.get("podnadpis") and "podnadpis" not in skip:
            lines = wrap_lines(banner["podnadpis"], bw, text_at(small), 1, PREPOSITIONS)
            if not lines:
                return None
            out.append(("podnadpis", small * 1.25, lines, small, 0))
        head = wrap_lines(banner["nadpis"], bw, bold_at(px), head_lines, PREPOSITIONS)
        if not head:
            return None
        for width in range(int(bw * 0.96), int(bw * 0.5), -max(1, int(bw * 0.04))):     # vyrovnané riadky
            even = wrap_lines(banner["nadpis"], width, bold_at(px), head_lines, PREPOSITIONS)
            if not even or len(even) > len(head):
                break
            head = even
        out.append(("nadpis", len(head) * px * 1.1, head, px, px * 0.18 if out else 0))
        if banner.get("stitok") and "stitok" not in skip:
            if bold_at(small)(banner["stitok"]) + tag_pad * small > bw:
                return None
            out.append(("stitok", small * 2.0, [banner["stitok"]], small, px * 0.42))
            if banner.get("poznamka"):
                tiny = max(round(px * 0.27), round(floor))
                lines = wrap_lines(banner["poznamka"], bw, text_at(tiny), 2, PREPOSITIONS)
                if not lines:
                    return None
                out.append(("poznamka", len(lines) * tiny * 1.25, lines, tiny, px * 0.22))
        if banner.get("tlacidlo") and "tlacidlo" not in skip:
            if bold_at(small)(banner["tlacidlo"]) + 2.4 * small > bw:
                return None
            out.append(("tlacidlo", small * 2.3, [banner["tlacidlo"]], small, px * 0.45))
        return out

    def texts(box, start, head_lines, center, middle=True):
        """Texty do box; vráti spodok textu. Najprv celý obsah, potom bez podnadpisu a bez štítka s poznámkou."""
        x0, y0, x1, y1 = box
        bw, bh = x1 - x0, y1 - y0
        got, gone = None, set()
        for low in (cozy, floor):
            for skip in (set(), {"podnadpis"}, {"podnadpis", "stitok"}, {"podnadpis", "stitok", "tlacidlo"}):
                for px in range(int(start), int(min(low, start)) - 1, -1):
                    items = plan(px, bw, skip, head_lines)
                    if items and sum(i[1] + i[4] for i in items) <= bh:
                        got, gone = items, {n for n in skip if banner.get(n)}
                        break
                if got:
                    break
            if got:
                break
        if not got:
            info["findings"].append(("CHYBA", f"text „{banner['nadpis']}“ sa do šablóny plagat vo formáte {fmt} nezmestí, skráť ho"))
            return y0
        if gone:
            names = {"podnadpis": "podnadpis", "stitok": "štítok" + (" s poznámkou" if banner.get("poznamka") else ""),
                     "tlacidlo": "tlačidlo"}
            info["findings"].append(("INFO", f"do formátu {fmt} sa čitateľne nezmestí: "
                                             f"{', '.join(names[n] for n in names if n in gone)} (vynechané)"))
        y = y0 + ((bh - sum(i[1] + i[4] for i in got)) / 2 if middle else 0)
        mid = (x0 + x1) / 2
        for name, height, lines, px, gap in got:
            y += gap
            if name in ("stitok", "tlacidlo"):
                fill, tone = (tag_fill, tag_ink) if name == "stitok" else (btn_fill, btn_ink)
                tw = bold_at(px)(lines[0]) + (tag_pad if name == "stitok" else 2.4) * px
                x = mid - tw / 2 if center else x0
                draw.rounded_rectangle((x, y, x + tw, y + height), radius=round(min(0.5, radius * 1.4) * height),
                                       fill=hex_rgb(fill) + (255,))
                draw.text((x + tw / 2, y + height / 2), lines[0], font=load_font(brand, client, "nadpis", px, PRODUCT_WEIGHT),
                          fill=hex_rgb(tone) + (255,), anchor="mm")
            else:
                bold = name == "nadpis"
                font = load_font(brand, client, "nadpis" if bold else "text", px, PRODUCT_WEIGHT if bold else None)
                step = height / len(lines)
                tw = max(font.getlength(t) for t in lines)
                x = mid - tw / 2 if center else x0
                for i, line in enumerate(lines):
                    draw.text((mid if center else x0, y + (i + 0.5) * step), line, font=font, fill=hex_rgb(ink) + (255,),
                              anchor="mm" if center else "lm")
            info["content_boxes"].append((round(x), round(y), round(x + tw), round(y + height)))
            info["text_px"].append(px / k)
            y += height
        return y

    def place_logo(max_w, lh, x, y, align="left"):
        """Logo priamo na farbe; keď na nej splýva, na svetlej plôške. x je ľavý okraj, stred alebo pravý okraj."""
        if banner.get("logo") == "none":
            return
        logo = logo_image(brand, client, hex_rgb(base))
        if logo is None:
            info["findings"].append(("POZOR", "brand manuál nemá logo, banner je bez neho"))
            return
        ratio = logo.width / logo.height
        compact = ratio < COMPACT_LOGO
        if logo_lost(logo, hex_rgb(base)) >= LOGO_LOST_SHARE:
            tall = lh * (COMPACT_LOGO_GROW if compact else 1)
            side = 0.22 if compact else 0.55
            full = min(tall * (ratio + 2 * side), max_w)
            left = x - full / 2 if align == "center" else x - full if align == "right" else x
            logo_pill(front, info, banner, brand, client, paper, paper, (max_w, lh, left, y, False))
            return
        lh = min(lh * (2 if compact else 1.35), max_w / ratio)
        lw = lh * ratio
        left = x - lw / 2 if align == "center" else x - lw if align == "right" else x
        front.alpha_composite(logo.resize((round(lw), round(lh)), Image.LANCZOS), (round(left), round(y)))
        info["logo_box"] = (round(left), round(y), round(left + lw), round(y + lh))

    ratio = w / h
    if ratio <= 1.05:                                       # štvorec a na výšku: texty hore, produkt dole
        x0, x1 = (edge, W - edge) if gdn else (sx0, sx1)
        lh = (0.034 if gdn else 0.042) * H if ratio < 0.9 else 0.052 * H
        top = edge if gdn else max(sy0 * 0.55, BLOK_LOGO_TOP.get(fmt, BLOK_LOGO_TOP["default"]) * H)
        place_logo(0.6 * (x1 - x0), lh, (x0 + x1) / 2, top, "center")
        y0 = (info["logo_box"][3] + 0.75 * lh if info.get("logo_box") else top) + 0.02 * H
        if not gdn:
            y0 = max(y0, sy0)
        share = {"square": 0.30, "portrait": 0.34, "vertical": 0.36}.get(fmt, 0.42)
        bottom = texts((x0, y0, x1, y0 + share * H), (0.12 if gdn else 0.095 if fmt == "vertical" else 0.085) * W, 3, True, False)
        m = 0.06 * W
        place_product((m, bottom + 0.035 * H, W - m, (0.86 if w < 200 else 0.95) * H))
    elif ratio <= 2.2:                                      # na šírku: texty vľavo, produkt vpravo
        x0, split = (edge if gdn else sx0), 0.50 * W
        top = edge if gdn else BLOK_LOGO_TOP["default"] * H
        place_logo(0.36 * W, (0.07 if gdn else 0.065) * H, x0, top)
        y0 = (info["logo_box"][3] if info.get("logo_box") else top) + 0.05 * H
        texts((x0, y0, split, H - edge if gdn else sy1), 0.125 * short, 4, False)
        place_product((split + 0.02 * W, 0.08 * H, W - 0.035 * W, H - 0.08 * H))
    else:                                                   # pás: logo a texty vľavo, produkt vpravo
        big = h >= 200
        pad = 0.09 * H
        if w < 600:                                         # 320×100: logo je malé nad produktom
            texts((pad, pad, 0.60 * W, H - pad), 0.25 * H, 2, False)
            place_product((0.63 * W, 0.08 * H, W - pad, H - 0.08 * H))
            place_logo(0.2 * W, 0.12 * H, W - pad * 0.6, pad * 0.6, "right")
        elif big:
            place_logo(0.15 * W, 0.17 * H, pad * 1.4, 0.36 * H)
            lx = (info["logo_box"][2] if info.get("logo_box") else pad) + 0.05 * W
            texts((lx, pad * 0.8, 0.63 * W, H - pad * 0.8), 0.19 * H, 2, False)
            place_product((0.65 * W, 0.07 * H, W - pad, H - 0.07 * H))
        else:                                               # 728×90: logo | nadpis | produkt | tlačidlo
            place_logo(0.17 * W, 0.26 * H, pad * 1.5, 0.28 * H)
            lx = (info["logo_box"][2] if info.get("logo_box") else pad) + 0.045 * W
            button = banner.get("tlacidlo")
            right = W - pad * 1.5
            if button:
                px = max(round(0.15 * H), round(floor))
                tw, th = bold_at(px)(button) + 2.4 * px, 2.3 * px
                draw.rounded_rectangle((right - tw, (H - th) / 2, right, (H + th) / 2), radius=round(min(0.5, radius * 1.4) * th),
                                       fill=hex_rgb(btn_fill) + (255,))
                draw.text((right - tw / 2, H / 2), button, font=load_font(brand, client, "nadpis", px, PRODUCT_WEIGHT),
                          fill=hex_rgb(btn_ink) + (255,), anchor="mm")
                info["content_boxes"].append((round(right - tw), round((H - th) / 2), round(right), round((H + th) / 2)))
                info["text_px"].append(px / k)
                right -= tw + 0.02 * W
            px0 = right - 1.5 * H
            place_product((px0, 0.05 * H, right, H - 0.05 * H))
            banner = {key: v for key, v in banner.items() if key != "tlacidlo"}
            texts((lx, 0.06 * H, px0 - 0.015 * W, H - 0.06 * H), 0.30 * H, 2, False)

    canvas.alpha_composite(front)
    out = canvas.convert("RGB").resize((w, h), Image.LANCZOS)
    scale_box = lambda b: tuple(round(v / k) for v in b)
    info["content_boxes"] = [scale_box(b) for b in info["content_boxes"]]
    if info.get("logo_box"):
        info["logo_box"] = scale_box(info["logo_box"])
    info["text_px"] = [round(v) for v in info["text_px"]]
    return out, info


def callout_slots(points, layout):
    """Priradí popisky k miestam tak, aby sa čiary nekrížili. points = body v produkte (podiely 0–1), layout „cols“
    (stĺpce vľavo a vpravo) alebo „rows“ (riadky nad a pod produktom). Vracia (poradie prvej skupiny, druhej skupiny)."""
    across, along = (0, 1) if layout == "cols" else (1, 0)
    order = sorted(range(len(points)), key=lambda i: points[i][across])
    first = order[:(len(order) + 1) // 2]
    second = order[len(first):]
    return sorted(first, key=lambda i: points[i][along]), sorted(second, key=lambda i: points[i][along])


def render_popisky(banner, fmt, brand, client, photo):
    """Šablóna popisky: jednofarebné pozadie, vyrezaný produkt a okolo neho krátke vlastnosti na plôškach. Čiara vedie
    od plôšky k miestu produktu (bod na fotke); popisok bez bodu je bez čiary. Popisky sú v stĺpcoch vedľa produktu alebo
    v riadkoch nad a pod ním, podľa toho, kde produkt vyjde väčší. V úzkych formátoch sú ako zoznam bez čiar.
    Vracia (obrázok RGB, info) ako render."""
    from PIL import Image, ImageDraw
    w, h = FORMATS[fmt]
    k = 2 if min(w, h) >= 600 else 4
    W, H = w * k, h * k
    short, ratio, gdn = min(W, H), w / h, fmt in GDN_FORMATS
    colors = brand["farby"]
    paper = norm_hex(banner.get("pozadie") or colors.get("pozadie")) or "#ffffff"
    text_col = norm_hex(colors.get("text")) or "#222222"
    main = norm_hex(colors["primarna"])
    tint = banner.get("podklad") or banner.get("farba")
    base = norm_hex(colors.get(tint, tint)) if tint else "#%02x%02x%02x" % mix(paper, main, CALLOUT_TINT)
    best = lambda fill: main if contrast(main, fill) >= CONTRAST_MIN else text_on(fill, text_col)[0]
    ink, pill_ink = best(base), text_on(paper, text_col)[0]
    line_col = main if contrast(main, base) >= 1.5 and contrast(main, paper) >= 1.5 else pill_ink
    btn_fill = main if contrast(main, base) >= 1.5 else paper
    btn_ink = "#ffffff" if contrast("#ffffff", btn_fill) >= BUTTON_WHITE_MIN else text_on(btn_fill, text_col)[0]
    radius = float(brand.get("rohy", 0))
    floor = round((GDN_MIN_TEXT_PX if gdn else MIN_TEXT_SHARE * min(w, h) + 1) * k)
    sx0, sy0, sx1, sy1 = (v * k for v in safe_px(fmt, (w, h)))
    info = {"format": fmt, "template": "popisky", "boxes": [], "content_boxes": [], "text_px": [], "findings": [],
            "contrast": min(contrast(ink, base), contrast(pill_ink, paper)), "photo_box": (0, 0, w, h), "scale": 0}
    canvas = Image.new("RGBA", (W, H), hex_rgb(base) + (255,))
    front = Image.new("RGBA", (W, H), (0, 0, 0, 0))         # čiary, plôšky, texty a logo ležia nad produktom
    draw = ImageDraw.Draw(front)
    src = photo.convert("RGB")
    bold_at, text_at = measurer(brand, client, "nadpis", PRODUCT_WEIGHT), measurer(brand, client, "text")
    cut, share = cut_product(src, bool(banner.get("vyrez_diery")))
    if "cutout" not in src.info and edge_diff(src, (255, 255, 255)) > EDGE_DIFF_WARN:
        info["findings"].append(("CHYBA", "šablóna popisky potrebuje produkt na bielom alebo priehľadnom pozadí, táto fotka "
                                          "ho nemá. Pre fotku z prostredia použi šablónu karta alebo vrstvy"))
    elif share < CUT_MIN_SHARE:
        info["findings"].append(("CHYBA", "vyrezanie ubralo veľkú časť produktu (biely alebo veľmi svetlý produkt): použi "
                                          "fotku s priehľadným pozadím"))
    cb = cut.info.get("cut_box") or (0, 0) + src.size
    items = []                                              # (text, bod v produkte alebo None)
    for text, point in callouts(banner):
        if point:
            point = ((point[0] * src.width - cb[0]) / (cb[2] - cb[0]), (point[1] * src.height - cb[1]) / (cb[3] - cb[1]))
            if not all(-0.02 <= v <= 1.02 for v in point):
                info["findings"].append(("POZOR", f"bod popisku „{text}“ leží mimo produktu, čiara je vynechaná: oprav pole bod"))
                point = None
        items.append((text, point))

    def note(box, px):
        info["content_boxes"].append(tuple(round(v) for v in box))
        info["text_px"].append(px / k)

    def dropped(names):
        if names:
            info["findings"].append(("INFO", f"do formátu {fmt} sa čitateľne nezmestí: {', '.join(names)} (vynechané)"))

    def put_product(box):
        """Vyrezaný produkt vpísaný do box; vracia jeho obdĺžnik."""
        target, scale = contain_box(cut.size, box)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        layer.paste(cut.resize((target[2] - target[0], target[3] - target[1]), Image.LANCZOS), target[:2])
        canvas.alpha_composite(layer)
        info["scale"] = scale / k
        return target

    def put_logo(max_w, lh, x, y, align="left"):
        """Logo na farbe, pri splývaní na plôške. Vracia spodok loga (bez loga y)."""
        logo = None if banner.get("logo") == "none" else logo_image(brand, client, hex_rgb(base))
        if logo is None:
            if banner.get("logo") != "none":
                info["findings"].append(("POZOR", "brand manuál nemá logo, banner je bez neho"))
            return y
        r = logo.width / logo.height
        compact = r < COMPACT_LOGO
        if logo_lost(logo, hex_rgb(base)) >= LOGO_LOST_SHARE:
            side = 0.22 if compact else 0.55
            full = min(lh * (COMPACT_LOGO_GROW if compact else 1) * (r + 2 * side), max_w)
            logo_pill(front, info, banner, brand, client, paper, paper, (max_w, lh, x - full / 2 if align == "center" else x, y, False))
            return info["logo_box"][3] + 0.3 * lh
        lh = min(lh * (1.8 if compact else 1.3), max_w / r)
        left = x - lh * r / 2 if align == "center" else x
        front.alpha_composite(logo.resize((round(lh * r), round(lh)), Image.LANCZOS), (round(left), round(y)))
        info["logo_box"] = (round(left), round(y), round(left + lh * r), round(y + lh))
        return y + lh

    def head_plan(bw, bh, start, lines, skip=()):
        """Najväčší nadpis s podnadpisom do bw × bh: (px, riadky, malé px, riadky podnadpisu, výška) alebo None."""
        sub = "" if "podnadpis" in skip else banner.get("podnadpis")
        for px in range(round(start), floor - 1, -1):
            head = wrap_lines(banner["nadpis"], bw, bold_at(px), lines, PREPOSITIONS)
            small = max(round(px * 0.5), floor)
            extra = wrap_lines(sub, bw, text_at(small), 2, PREPOSITIONS) if sub else []
            if head and extra is not None:
                tall = len(head) * px * 1.12 + (px * 0.2 + len(extra) * small * 1.25 if extra else 0)
                if tall <= bh:
                    return px, head, small, extra, tall
        return None

    def put_head(box, start, lines, center=False, middle=False):
        """Nadpis a podnadpis; keď sa oboje nezmestí, vypadne podnadpis. Vracia spodok textu."""
        x0, y0, x1, y1 = box
        plan = head_plan(x1 - x0, y1 - y0, start, lines)
        if not plan:
            plan = head_plan(x1 - x0, y1 - y0, start, lines, ("podnadpis",))
            if plan:
                dropped(["podnadpis"])
        if not plan:
            info["findings"].append(("CHYBA", f"text „{banner['nadpis']}“ sa do šablóny popisky vo formáte {fmt} nezmestí, skráť ho"))
            return y0
        px, head, small, extra, tall = plan
        y = y0 + (y1 - y0 - tall) / 2 if middle else y0
        for rows, size, role in ((head, px, "nadpis"), (extra, small, "text")):
            if not rows:
                continue
            font = load_font(brand, client, role, size, PRODUCT_WEIGHT if role == "nadpis" else None)
            step = size * (1.12 if role == "nadpis" else 1.25)
            tw = max(font.getlength(t) for t in rows)
            left = (x0 + x1 - tw) / 2 if center else x0
            for i, row in enumerate(rows):
                draw.text(((x0 + x1) / 2 if center else x0, y + (i + 0.5) * step), row, font=font, fill=hex_rgb(ink) + (255,),
                          anchor="mm" if center else "lm")
            note((left, y, left + tw, y + len(rows) * step), size)
            y += len(rows) * step + (px * 0.2 if role == "nadpis" and extra else 0)
        return y

    def put_button(x, y, px, align="left"):
        """Tlačidlo; x je ľavý okraj, stred alebo pravý okraj, y horný okraj. Vracia jeho obdĺžnik."""
        tw, th = bold_at(px)(banner["tlacidlo"]) + 2.2 * px, 2.2 * px
        left = x - tw / 2 if align == "center" else x - tw if align == "right" else x
        draw.rounded_rectangle((left, y, left + tw, y + th), radius=round(min(0.5, radius * 1.4) * th), fill=hex_rgb(btn_fill) + (255,))
        draw.text((left + tw / 2, y + th / 2), banner["tlacidlo"], font=load_font(brand, client, "nadpis", px, PRODUCT_WEIGHT),
                  fill=hex_rgb(btn_ink) + (255,), anchor="mm")
        note((left, y, left + tw, y + th), px)
        return left, y, left + tw, y + th

    def pill_size(text, max_w, px, lines=2):
        """(šírka, výška, riadky) plôšky alebo None, keď sa text do max_w nezmestí."""
        rows = wrap_lines(text, max_w - 1.2 * px, bold_at(px), lines, PREPOSITIONS)
        return rows and (max(bold_at(px)(t) for t in rows) + 1.2 * px, len(rows) * px * 1.2 + 0.75 * px, rows)

    def arrange(layout, box, wide, chosen, px):
        """Rozmiestni popisky (indexy chosen) pri veľkosti písma px. box = zóna pre texty, wide = (ľavý, pravý) okraj, po
        ktorý smie produkt. Vracia (mierka produktu, plocha produktu, [(index, obdĺžnik, riadky)]) alebo None."""
        x0, y0, x1, y1 = box
        gap = px * 1.1
        spots = ((0.1, 0.25), (0.9, 0.25), (0.1, 0.75), (0.9, 0.75))
        points = [items[i][1] or spots[n] for n, i in enumerate(chosen)]
        groups = [[chosen[j] for j in g] for g in callout_slots(points, layout)]
        out = []
        if layout == "cols":
            sizes = [[pill_size(items[i][0], 0.32 * (x1 - x0), px) for i in g] for g in groups]
            if any(s is None for g in sizes for s in g):
                return None
            for g, sz, left in zip(groups, sizes, (True, False)):
                room = (y1 - y0) - sum(s[1] for s in sz)
                if room < px * 0.6 * (len(g) + 1):
                    return None
                y = y0
                for i, (pw, ph, rows) in zip(g, sz):
                    y += room / (len(g) + 1)
                    x = x0 if left else x1 - pw
                    out.append((i, (x, y, x + pw, y + ph), rows))
                    y += ph
            area_in = (x0 + max(s[0] for s in sizes[0]) + gap, y0, x1 - max([s[0] for s in sizes[1]] or [0]) - gap, y1)
        else:
            tops = []
            for g in groups:
                cell = (x1 - x0 - px * 0.7 * (len(g) - 1)) / max(1, len(g))
                sz = [pill_size(items[i][0], cell, px) for i in g]
                if any(s is None for s in sz):
                    return None
                tops.append((g, sz, cell, max([s[1] for s in sz] or [0])))
            area_in = (wide[0], y0 + tops[0][3] + gap, wide[1], y1 - tops[1][3] - gap)
            for (g, sz, cell, tall), upper in zip(tops, (True, False)):
                for n, (i, (pw, ph, rows)) in enumerate(zip(g, sz)):
                    x = x0 + n * (cell + px * 0.7) + (cell - pw) / 2
                    y = y0 + (tall - ph) / 2 if upper else y1 - tall + (tall - ph) / 2
                    out.append((i, (x, y, x + pw, y + ph), rows))
        if area_in[2] - area_in[0] < 0.2 * (x1 - x0) or area_in[3] - area_in[1] < 0.35 * (y1 - y0):
            return None
        return contain_box(cut.size, area_in)[1], area_in, out

    def scene(box, wide, start):
        """Produkt s popiskami do box: najprv všetky, potom o jeden menej. Vyhrá najväčšie písmo, pri ktorom má produkt
        aspoň 80 % veľkosti, akú by mal pri najmenšom písme."""
        start = max(start, floor)
        for count in range(len(items), 0, -1):
            chosen = list(range(count))
            sizes = dict.fromkeys(round(v) for v in (start, (start + floor) / 2, floor))
            found = [(px,) + f for px in sizes for f in (arrange(n, box, wide, chosen, px) for n in ("cols", "rows")) if f]
            if found:
                break
        else:
            put_product(box)
            dropped([f"popisok „{t}“" for t, _ in items])
            return
        dropped([f"popisok „{t}“" for t, _ in items[count:]])
        limit = 0.8 * max(f[1] for f in found)
        px, _, area_in, pills = max((f for f in found if f[1] >= limit), key=lambda f: (f[0], f[1]))
        prod = put_product(area_in)
        if area(prod) < CALLOUT_PRODUCT_MIN * W * H:
            info["findings"].append(("POZOR", f"produkt zaberá vo formáte {fmt} len {100 * area(prod) / (W * H):.0f} % plochy: "
                                              f"skráť popisky alebo nadpis, prípadne formát vynechaj"))
        thick = max(1.4 * k, 0.0032 * short)
        dot = 2.6 * thick
        for i, b, _ in pills:                               # najprv čiary, plôšky ležia nad nimi
            if not items[i][1]:
                continue
            tx = prod[0] + items[i][1][0] * (prod[2] - prod[0])
            ty = prod[1] + items[i][1][1] * (prod[3] - prod[1])
            sx, sy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            for color, grow in ((paper, thick), (line_col, 0)):         # svetlý lem: čiaru vidno aj na tmavom produkte
                draw.line((sx, sy, tx, ty), fill=hex_rgb(color) + (255,), width=round(thick + 2 * grow))
                r = dot + grow
                draw.ellipse((tx - r, ty - r, tx + r, ty + r), fill=hex_rgb(color) + (255,))
        font = load_font(brand, client, "nadpis", px, PRODUCT_WEIGHT)
        for i, b, rows in pills:
            draw.rounded_rectangle(b, radius=round(min(0.5, radius * 1.2) * min(b[3] - b[1], px * 2)), fill=hex_rgb(paper) + (255,))
            for n, row in enumerate(rows):
                draw.text(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2 + (n - (len(rows) - 1) / 2) * px * 1.2), row, font=font,
                          fill=hex_rgb(pill_ink) + (255,), anchor="mm")
            note(b, px)

    def put_list(box, px, center=False):
        """Popisky ako zoznam s bodkami, bez čiar (úzke formáty a pásy). Vracia spodok zoznamu."""
        x0, y, x1, y1 = box
        font, gone = load_font(brand, client, "text", px), []
        for text, _ in items:
            rows = wrap_lines(text, x1 - x0 - px, text_at(px), 2, PREPOSITIONS)
            if not rows or y + len(rows) * px * 1.25 > y1 + 1:
                gone.append(f"popisok „{text}“")
                continue
            r = 0.17 * px
            draw.ellipse((x0, y + 0.62 * px - r, x0 + 2 * r, y + 0.62 * px + r), fill=hex_rgb(ink) + (255,))
            for n, row in enumerate(rows):
                draw.text((x0 + px * 0.8, y + (n + 0.5) * px * 1.25), row, font=font, fill=hex_rgb(ink) + (255,), anchor="lm")
            tall = len(rows) * px * 1.25
            note((x0, y, x0 + px * 0.8 + max(font.getlength(t) for t in rows), y + tall), px)
            y += tall + px * 0.35
        dropped(gone)
        return y

    button = banner.get("tlacidlo")
    m = max(0.05 * short, sx0) if gdn else sx0
    if w < 200:                                             # 160×600: logo, nadpis, produkt, zoznam, tlačidlo
        y = put_logo(W - 2 * m, 0.032 * H, W / 2, m, "center") + 0.03 * H
        y = put_head((m, y, W - m, y + 0.24 * H), 0.16 * W, 4, True) + 0.03 * H
        bottom = H - m
        if button:
            px = max(floor, round(0.085 * W))
            bottom = put_button(W / 2, bottom - 2.2 * px, px, "center")[1] - 0.03 * H
        px = max(floor, round(0.08 * W))
        need = sum(len(wrap_lines(t, W - 2 * m - px, text_at(px), 2, PREPOSITIONS) or ()) * 1.25 * px + 0.35 * px for t, _ in items)
        top = max(bottom - need, y + 0.2 * H)
        gap = 0.03 * H
        tall = contain_box(cut.size, (0.05 * W, y, 0.95 * W, top - gap))[1] * cut.height
        spare = (top - gap - y - tall) / 3                  # nízky produkt: voľné miesto rozdeľ okolo neho a pod zoznam
        put_product((0.05 * W, y + spare, 0.95 * W, y + spare + tall))
        put_list((m, y + 2 * spare + tall + gap, W - m, bottom), px)
    elif ratio <= 1.3:                                      # štvorec a na výšku: nadpis hore, produkt s popiskami pod ním
        x0, x1 = (m, W - m) if gdn else (sx0, sx1)
        small = h <= 300
        top = m if gdn else BLOK_LOGO_TOP.get(fmt, BLOK_LOGO_TOP["default"]) * H
        lh = (0.075 if small else 0.036 if ratio < 0.7 else 0.045) * H
        y = put_logo(0.5 * (x1 - x0), lh, (x0 + x1) / 2, top, "center") + (0.03 if small else 0.022) * H
        y = y if gdn else max(y, sy0)
        head = 0.1 * H if small else 0.2 * H
        y = put_head((x0, y, x1, y + head), (0.075 if small else 0.085) * W, 1 if small else 2, True) + 0.025 * H
        bottom = H - m if gdn else sy1
        if button:
            px = max(floor, round((0.045 if small else 0.05) * W))
            bottom = put_button((x0 + x1) / 2, bottom - 2.2 * px, px, "center")[1] - 0.025 * H
        scene((x0, y, x1, bottom), (0.04 * W, 0.96 * W), 0.047 * W if gdn else (0.044 if fmt == "vertical" else 0.036) * short)
    elif ratio <= 2.2:                                      # na šírku: nadpis vľavo, produkt s popiskami vpravo
        y = put_logo(0.28 * W, 0.075 * H, sx0, BLOK_LOGO_TOP["default"] * H)
        split = 0.40 * W
        bottom = sy1
        if button:
            px = max(floor, round(0.045 * H))
            bottom = put_button(sx0, sy1 - 2.2 * px, px)[1] - 0.04 * H
        put_head((sx0, max(sy0, y + 0.03 * H), split, bottom), 0.12 * H, 4, middle=True)
        scene((split + 0.03 * W, sy0, sx1, sy1), (split + 0.02 * W, 0.97 * W), 0.045 * H)
    elif h >= 200:                                          # 970×250: logo a nadpis vľavo, produkt s popiskami vpravo
        y = put_logo(0.2 * W, 0.13 * H, m, m)
        bottom = H - m
        if button:
            px = max(floor, round(0.068 * H))
            bottom = put_button(m, H - m - 2.2 * px, px)[1] - 0.04 * H
        put_head((m, y + 0.04 * H, 0.36 * W, bottom), 0.17 * H, 3, middle=True)
        scene((0.40 * W, m, W - m, H - m), (0.40 * W, W - m), 0.075 * H)
    else:                                                   # 728×90 a 320×100: logo a produkt, nadpis nad zoznamom, tlačidlo
        tiny, right = w < 600, W - m
        if button and not tiny:
            px = max(floor, round(0.15 * H))
            right = put_button(W - m, (H - 2.2 * px) / 2, px, "right")[0] - 0.015 * W
        elif button:
            dropped(["tlačidlo"])
        lx = m
        if tiny:
            info["findings"].append(("INFO", f"do formátu {fmt} sa čitateľne nezmestí: logo (vynechané)"))
        else:
            put_logo(0.17 * W, 0.26 * H, m, 0.33 * H)
            lx = (info["logo_box"][2] if info.get("logo_box") else m) + 0.03 * W
        prod = 0.30 * W if tiny else 1.5 * H
        put_product((right - prod, 0.06 * H, right, 0.94 * H))
        tx1 = right - prod - 0.015 * W
        if banner.get("podnadpis"):                         # v páse majú prednosť vlastnosti
            dropped(["podnadpis"])
            banner = {key: v for key, v in banner.items() if key != "podnadpis"}
        y = put_head((lx, 0.13 * H, tx1, 0.47 * H), 0.27 * H, 2 if tiny else 1) + 0.06 * H
        rows, gone = [], []
        for count in range(len(items), 0, -1):              # vlastnosti v riadkoch „a · b“, zalomené len medzi nimi
            rows = wrap_segments(" · ".join(t for t, _ in items[:count]), tx1 - lx, text_at(floor), 2)
            if rows and y + len(rows) * floor * 1.25 <= H - m * 0.5:
                gone = items[count:]
                break
            rows = []
        else:
            gone = items
        for n, row in enumerate(rows):
            draw.text((lx, y + (n + 0.5) * floor * 1.25), row, font=load_font(brand, client, "text", floor),
                      fill=hex_rgb(ink) + (255,), anchor="lm")
            note((lx, y + n * floor * 1.25, lx + text_at(floor)(row), y + (n + 1) * floor * 1.25), floor)
        dropped([f"popisok „{t}“" for t, _ in gone])

    canvas.alpha_composite(front)
    out = canvas.convert("RGB").resize((w, h), Image.LANCZOS)
    scale_box = lambda b: tuple(round(v / k) for v in b)
    info["content_boxes"] = [scale_box(b) for b in info["content_boxes"]]
    if info.get("logo_box"):
        info["logo_box"] = scale_box(info["logo_box"])
    info["text_px"] = [round(v) for v in info["text_px"]]
    return out, info


def lint_render(info, size, file_bytes=None):
    """Nálezy k hotovému obrázku z čísel, ktoré vrátil render: [(závažnosť, text)]."""
    out = list(info.get("findings", []))
    fmt = info["format"]
    w, h = size
    safe = safe_px(fmt, size)
    for box in info.get("content_boxes", []):
        if not inside(box, safe):
            out.append(("CHYBA", f"text alebo logo je mimo bezpečnej zóny {fmt} (obdĺžnik {box}, zóna {safe})"))
    min_px = GDN_MIN_TEXT_PX if fmt in GDN_FORMATS else MIN_TEXT_SHARE * min(w, h)
    if info.get("logo_box") and not inside(info["logo_box"], safe):
        out.append(("INFO", "logo je mimo bezpečnej zóny (šablóna ho dáva vyššie): v umiestnení, kde Google "
                            "obrázok orezáva alebo prekrýva ovládaním, môže byť logo odrezané či zakryté"))
    for px in info.get("text_px", []):
        if px < min_px:
            out.append(("POZOR", f"písmo {px} px je pod {min_px:.0f} px: na mobile ťažko čitateľné "
                                 f"(nečitateľný text Google zamieta), skráť text"))
    # WCAG: veľký text (od 24 px) stačí 3 : 1, menší potrebuje 4,5 : 1.
    need = CONTRAST_LARGE if info.get("text_px") and min(info["text_px"]) >= LARGE_TEXT_PX else CONTRAST_MIN
    if info.get("contrast") and info["contrast"] < need:
        out.append(("POZOR", f"kontrast textu na farbe prekryvu {info['contrast']:.1f} : 1 je pod {need} : 1"))
    scale = info.get("scale", 1)
    if scale > UPSCALE_ERROR:
        out.append(("CHYBA", f"fotka je pre {fmt} malá (zväčšenie {scale:.2f}×), obrázok bude rozmazaný"))
    elif scale > UPSCALE_WARN + 0.001:
        out.append(("POZOR", f"fotka sa pre {fmt} zväčšuje {scale:.2f}×, pozri ostrosť"))
    overlay = sum(area(b) for b in info.get("boxes", [])) / (w * h)
    info["overlay_share"] = overlay
    if overlay > OVERLAY_SHARE_INFO and not info.get("template"):           # šablóny majú plochy v návrhu
        out.append(("INFO", f"prekryv zaberá {overlay * 100:.0f} % plochy (náš prah {OVERLAY_SHARE_INFO * 100:.0f} %)"))
    pb = info.get("photo_box")
    if pb and area(pb) < w * h:
        band = info["boxes"][0] if info.get("boxes") and info["boxes"][0][2] - info["boxes"][0][0] == w else None
        blank = 1 - (area(pb) + (area(band) if band else 0)) / (w * h)
        info["blank_share"] = blank
        if info.get("edge_diff", 0) > EDGE_DIFF_WARN:
            out.append(("CHYBA", f"fotka nevypĺňa plochu a jej okraj sa líši od pozadia (rozdiel {info['edge_diff']}): "
                                 f"okolo fotky bude vidno rám, Google také obrázky zamieta. Použi rezim cover alebo "
                                 f"pozadie vo farbe fotky"))
        elif blank > BLANK_SHARE_WARN:
            out.append(("INFO", f"fotka zaberá len {100 - blank * 100:.0f} % plochy {fmt} (zvyšok je pozadie v jej "
                                f"farbe): pri tomto formáte zváž fotku s iným pomerom strán alebo rezim cover"))
    if fmt in GDN_FORMATS and file_bytes is not None and file_bytes > GDN_MAX_BYTES:
        out.append(("CHYBA", f"súbor má {file_bytes / 1024:.0f} kB, nahrávaný banner smie mať najviac 150 kB"))
    elif file_bytes is not None and file_bytes > MAX_FILE_BYTES:
        out.append(("CHYBA", f"súbor má {file_bytes / 1e6:.1f} MB, Google berie najviac 5 MB"))
    return out


# ---------- príkazy ----------

def load_spec(client, set_name):
    path = brand_dir(client) / "sady" / f"{set_name}.json"
    if not path.is_file():
        raise SystemExit(f"Chýba {path.relative_to(ROOT)} (vzor: operations/bannery/sada-vzor.json).")
    return json.loads(path.read_text(encoding="utf-8"))


def facts_text(client, brand):
    brief = ROOT / "clients" / client / "brief.md"
    parts = [brief.read_text(encoding="utf-8") if brief.is_file() else "", json.dumps(brand, ensure_ascii=False)]
    extra = brand.get("fakty_subor")
    if extra and (ROOT / extra).is_file():
        parts.append((ROOT / extra).read_text(encoding="utf-8"))
    return "\n".join(parts)


def prepare(args):
    brand = load_brand(args.client)
    problems = [(s, t) for s, t in check_brand(args.client, brand) if s == "CHYBA"]
    if problems:
        for s, t in problems:
            print(f"  {s}: {t}")
        raise SystemExit("Brand manuál má chyby, najprv ich oprav (brand_manual.py check).")
    spec = load_spec(args.client, args.set)
    creatives = ROOT / "clients" / args.client / "creatives"
    findings = check_spec(spec, brand, facts_text(args.client, brand), lambda p: (creatives / p).is_file())
    return brand, spec, creatives, findings


def print_findings(findings):
    for sev, bid, text in findings:
        print(f"  {sev} [{bid}]: {text}")


def cmd_check(args):
    _, spec, _, findings = prepare(args)
    print(f"Sada {args.set} ({spec.get('kanal')}): {len(spec.get('bannery', []))} bannerov")
    print_findings(findings)
    errors = sum(1 for s, _, _ in findings if s == "CHYBA")
    print(f"{errors} chýb, {len(findings) - errors} upozornení a informácií.")
    return 1 if errors else 0


def load_photo(path, background="#ffffff"):
    """Fotka pripravená na orez: otočená podľa EXIF a bez priehľadnosti.

    Fotka z mobilu máva otočenie zapísané len v EXIF. Pillow ho pri načítaní nepoužije a JPEG na výstupe EXIF
    nemá, takže by banner vyšiel otočený nabok.
    """
    from PIL import Image, ImageOps
    photo = ImageOps.exif_transpose(Image.open(path))
    if photo.mode in ("RGBA", "LA", "P"):                          # priehľadné pozadie Google zamieta
        rgba = photo.convert("RGBA")
        flat = Image.new("RGBA", rgba.size, hex_rgb(background) + (255,))
        flat.alpha_composite(rgba)
        photo = flat
        if rgba.getchannel("A").getextrema()[0] < 8:               # produkt už je vyrezaný, rezim vyrez ho použije
            photo.info["cutout"] = rgba
    photo.info["cut_cache"] = {}                                   # výrez sa počíta raz pre všetky formáty
    return photo


def export_jpeg(image, fmt, path):
    """Uloží banner ako JPEG tak, ako ide do účtu, a vráti použitú kvalitu. Jediné miesto exportu: výroba aj
    náhľad v lokálnej aplikácii volajú toto, aby náhľad ukázal ten istý súbor (veľkosť, ostrosť), aký vznikne."""
    from PIL import ImageFile
    # Pillow pri optimize=True zapisuje do vyrovnávacej pamäte veľkej ako počet bodov obrázka; súbor väčší než ona
    # (veľmi detailná fotka v malom formáte bez podvzorkovania) skončí chybou „broken data stream“. Väčšia pamäť
    # je bežná obchádzka a výsledný súbor nemení.
    ImageFile.MAXBLOCK = max(ImageFile.MAXBLOCK, 4 * image.size[0] * image.size[1])
    sub = {"subsampling": 0} if fmt in GDN_FORMATS else {}        # malý banner: bez podvzorkovania farby,
    quality = JPEG_QUALITY                                         # inak má biele tlačidlo okolo seba tieň
    image.save(path, "JPEG", quality=quality, optimize=True, **sub)
    while fmt in GDN_FORMATS and path.stat().st_size > GDN_MAX_BYTES and quality > 60:
        quality -= 6                                               # nahrávaný banner: najviac 150 kB
        image.save(path, "JPEG", quality=quality, optimize=True, **sub)
    return quality


def spec_formats(spec, banner):
    """Formáty, v ktorých sa banner sady vyrobí: formáty sady (inak kanála) zúžené o vlastné formáty bannera."""
    formats = spec.get("formaty") or list(CHANNEL_FORMATS[spec["kanal"]])
    return [f for f in formats if f in (banner.get("formaty") or formats)]


def cmd_build(args):
    from PIL import Image
    brand, spec, creatives, findings = prepare(args)
    print(f"Sada {args.set} ({spec['kanal']})")
    print_findings(findings)
    if any(s == "CHYBA" for s, _, _ in findings):
        raise SystemExit("Sada má chyby, nič som nevyrobil.")
    # Preklep v --only by nevyrobil nič a hotový náhľad sady by prepísal prázdnym: id sa overí pred prvým zápisom.
    ids = [str(b["id"]) for b in spec["bannery"]]
    if args.only and str(args.only) not in ids:
        raise SystemExit(f"Banner s id {args.only!r} v sade nie je (sú v nej: {', '.join(ids)}). Nič som nevyrobil.")
    out_dir = creatives / spec["kanal"]
    out_dir.mkdir(parents=True, exist_ok=True)
    rows, errors = [], 0
    for b in spec["bannery"]:
        if args.only and str(b["id"]) != str(args.only):
            continue
        photo = load_photo(creatives / b["fotka"], b.get("pozadie") or brand["farby"].get("pozadie") or "#ffffff")
        for fmt in spec_formats(spec, b):
            image, info = render(b, fmt, brand, args.client, photo)
            path = out_dir / output_name(fmt, args.set, b["id"])
            export_jpeg(image, fmt, path)
            lint = lint_render(info, FORMATS[fmt], path.stat().st_size)
            errors += sum(1 for s, _ in lint if s == "CHYBA")
            rows.append((b, fmt, path, info, lint))
            mark = "CHYBA" if any(s == "CHYBA" for s, _ in lint) else "POZOR" if any(s == "POZOR" for s, _ in lint) else "OK"
            print(f"  {mark:5} {path.relative_to(ROOT)}  ({FORMATS[fmt][0]}×{FORMATS[fmt][1]}, "
                  f"{path.stat().st_size / 1024:.0f} kB, prekryv {info.get('overlay_share', 0) * 100:.0f} %)")
            for sev, text in lint:
                print(f"        {sev}: {text}")
    # Beh s --only náhľad celej sady neprepíše (ostali by v ňom len tieto obrázky). Čiastkový náhľad ide do
    # vlastného podpriečinka: názov v creatives/ by sa mohol zhodovať s náhľadom inej sady (sada „leto“ a id
    # „akcia“ oproti sade „leto-akcia“).
    sheet = partial_sheet_path(creatives, args.set, args.only) if args.only else creatives / f"nahlad-{args.set}.html"
    sheet.parent.mkdir(parents=True, exist_ok=True)
    sheet.write_text(contact_sheet(args.client, args.set, spec, rows, findings,
                                   img_prefix="../../" if args.only else ""), encoding="utf-8")
    print(f"Náhľad: {sheet.relative_to(ROOT)} | obrázkov {len(rows)}, s chybou {errors}")
    if args.only:
        print(f"Náhľad celej sady (nahlad-{args.set}.html) ostal bez zmeny: obrázok v ňom je nový, poznámky "
              f"kontroly k nemu sú z posledného behu celej sady.")
    print("Každý obrázok si pozri (orez, čitateľnosť, logo). Do účtu sa nahráva až po schválení.")
    return 1 if errors else 0


def partial_sheet_path(creatives, set_name, banner_id):
    """Náhľad behu s --only: creatives/nahlad-ciastkovy/<sada>/<id>.html, mimo náhľadov celých sád."""
    return creatives / PARTIAL_DIR / set_name / f"{slug(banner_id)}.html"


def contact_sheet(client, set_name, spec, rows, findings, img_prefix=""):
    e = html.escape
    cards = ""
    for b, fmt, path, info, lint in rows:
        notes = "".join(f"<li class='{e(s.lower())}'>{e(s)}: {e(t)}</li>" for s, t in lint) or "<li class='ok'>bez nálezov</li>"
        cards += (f"<figure><img src='{img_prefix}{e(spec['kanal'])}/{e(path.name)}' loading='lazy'>"
                  f"<figcaption><b>{e(str(b['id']))}</b> · {e(fmt)} {FORMATS[fmt][0]}×{FORMATS[fmt][1]} · "
                  f"prekryv {info.get('overlay_share', 0) * 100:.0f} %<ul>{notes}</ul></figcaption></figure>")
    spec_notes = "".join(f"<li class='{e(s.lower())}'>{e(s)} [{e(b)}]: {e(t)}</li>" for s, b, t in findings)
    texts = "".join(f"<tr><td>{e(str(b['id']))}</td><td>{e(b.get('prekryv', 'ziadny'))}</td><td>{e(b.get('nadpis') or '')}</td>"
                    f"<td>{e(b.get('podnadpis') or '')}</td><td>{e(b.get('nalepka') or '')}</td><td>{e(b['fotka'])}</td></tr>"
                    for b in spec["bannery"])
    return f"""<!DOCTYPE html><html lang="sk"><head><meta charset="utf-8"><title>Náhľad bannerov – {e(client)} – {e(set_name)}</title>
<style>body{{font-family:system-ui,sans-serif;margin:24px;background:#f4f4f4;color:#222}}
.grid{{display:flex;flex-wrap:wrap;gap:20px;align-items:flex-start}} figure{{margin:0;background:#fff;padding:10px;border:1px solid #ddd;max-width:420px}}
img{{max-width:400px;max-height:420px;display:block;border:1px solid #eee}} figcaption{{font-size:13px;margin-top:8px}}
ul{{margin:6px 0 0;padding-left:18px}} .chyba{{color:#b00020}} .pozor{{color:#9a5b00}} .info{{color:#555}} .ok{{color:#1b7a3d}}
table{{border-collapse:collapse;background:#fff;margin:12px 0 24px;font-size:13px}} td,th{{border:1px solid #ddd;padding:5px 9px;text-align:left}}
</style></head><body><h1>{e(client)} · {e(set_name)} · {e(spec['kanal'])}</h1>
<table><tr><th>id</th><th>prekryv</th><th>nadpis</th><th>podnadpis</th><th>nálepka</th><th>fotka</th></tr>{texts}</table>
<ul>{spec_notes}</ul><div class="grid">{cards}</div></body></html>
"""


def cmd_samples(args):
    """Ukážky troch prekryvov na neutrálnom podklade, aby sa dal manuál odsúhlasiť skôr, než prídu fotky."""
    from PIL import Image, ImageDraw
    brand = load_brand(args.client)
    if any(s == "CHYBA" for s, _ in check_brand(args.client, brand)):
        raise SystemExit("Brand manuál má chyby, najprv ich oprav (brand_manual.py check).")
    w, h = 1600, 1200
    photo = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(photo)
    for y in range(h):                                             # sivý prechod namiesto fotky
        v = 205 - round(70 * y / h)
        d.line([(0, y), (w, y)], fill=(v, v + 2, v + 6))
    out = brand_dir(args.client) / "ukazky"
    out.mkdir(parents=True, exist_ok=True)
    name = brand.get("znacka") or args.client
    variants = [("pruh", {"prekryv": "pruh", "nadpis": f"{name}: nadpis bannera", "podnadpis": "Podnadpis s jednou výhodou"}),
                ("nalepka", {"prekryv": "nalepka", "nalepka": "Krátka nálepka", "logo": "bottom-left"}),
                ("logo", {"prekryv": "logo", "logo": "bottom-right"})]
    for key, banner in variants:
        banner.update({"id": key, "rezim": "cover"})
        if key == "nalepka" and "akcent" not in brand["farby"]:
            banner["farba"] = "primarna"
        if key != "pruh":
            # Logo, ktoré na sivej fotke splýva, ukážka rovno ukáže s podkladom (tak sa na tmavej fotke použije).
            logo = logo_image(brand, args.client, (150, 152, 156))
            banner["logo_podklad"] = bool(logo and logo_lost(logo, (150, 152, 156)) >= LOGO_LOST_SHARE)
        image, _ = render(banner, "landscape", brand, args.client, photo)
        image.save(out / f"ukazka-{key}.png")
        print(f"  {(out / f'ukazka-{key}.png').relative_to(ROOT)}")
    print("Ukážky sú na sivom podklade bez fotky. Brand kartu obnov: brand_manual.py card.")


def main():
    ap = argparse.ArgumentParser(description="Skladač bannerov z fotiek klienta (PMax, Demand Gen)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("build", cmd_build), ("check", cmd_check), ("samples", cmd_samples)):
        p = sub.add_parser(name)
        p.add_argument("--client", required=True)
        p.set_defaults(fn=fn)
        if name != "samples":
            p.add_argument("--set", required=True, help="názov sady v clients/<klient>/brand/sady/")
        if name == "build":
            p.add_argument("--only", help="len banner s týmto id")
    args = ap.parse_args()
    sys.exit(args.fn(args) or 0)


if __name__ == "__main__":
    main()

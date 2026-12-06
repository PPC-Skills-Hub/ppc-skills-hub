#!/usr/bin/env python3
"""
Kontrola RSA textov pred nasadením (Google Ads)
===============================================

ÚČEL
    Prísna kontrola responzívnej reklamy vo vyhľadávaní (a assetov), kým ju niekto nahrá do účtu. Znaky a čísla
    počíta skript, nie odhad. Pravidlá sú zo skillu `.claude/skills/google-ads-rsa-copywriting/SKILL.md`
    (sekcie 1, 6 a 8) a z redakčných zásad Googlu, ktoré skill cituje.

    FAIL (reklamu takto nenasadzovať):
      - text nad limit (nadpis 30, popis 90, cesta 15, sitelink 25, popis sitelinku 35, popisok 25, úryvok 25);
        pri dynamickom vkladaní ({KeyWord:…}) sa počíta záložný text
      - uvedený počet znakov „(28)“ nesedí so skutočným (preklep pri počítaní odhadom)
      - číslo (cena, zľava, lehota, výmera, hodnotenie…) nie je v podkladoch (brief, landing page, súbory z --facts);
        riadok so zdrojom `nový` nesmie niesť číslo ani tvrdenie vôbec
      - tvrdenie (najlepší / nejlepší, garancia / záruka, zadarmo / zdarma, č. 1, ocenenie…) bez opory v podkladoch
      - výkričník v nadpise, viac ako jeden v popise, opakované znamienka („!!“), emoji a symboly (★ • ✓),
        dvojitá medzera, telefónne číslo v texte
      - rovnaký text dvakrát; piny na pozícii 1 aj 2 naraz; pinnutá pozícia s jediným nadpisom
      - menej ako 3 nadpisy / 2 popisy alebo viac ako 15 / 4
    WARN (over alebo zdôvodni):
      - číslo alebo tvrdenie v ponechanom riadku či assete účtu, ktoré podklady nepotvrdzujú (beží v účte, over,
        že ešte platí); bez --facts / --url sa čísla ani tvrdenia neoveria vôbec (WARN pri každom)
      - takmer rovnaké nadpisy (to isté posolstvo dvakrát), slovo opakované v jednom texte, SLOVO VEĽKÝMI
        (mimo --acronyms), menej ako 15 nadpisov / 4 popisy, 2 nadpisy na pinnutej pozícii, cesta s diakritikou
        alebo medzerou, kľúčové slovo z --keyword bez nadpisu so všetkými jeho slovami, záložný text DKI nad 27,
        kľúčové slovo bez nadpisu pripnutého na pozíciu 1, keď je pozícia 1 pripnutá (skill 6.4; pripnuté DKI pokryje všetky)
    INFO: text nad bezpečný cieľ (27 / 85), počet kombinácií nadpisov pri pinoch, riadky označené [overiť].

    ODPOČET {COUNTDOWN(yyyy-MM-dd HH:mm:ss,dni)} a {GLOBAL_COUNTDOWN(…)} (support.google.com/google-ads/answer/6193743):
      - do dĺžky sa ráta 8 znakov („could generate a string that's 8 characters long“), nie text tokenu; čísla
        a VEĽKÉ písmená z tokenu sa nekontrolujú a token sa nepočíta do „takmer to isté“
      - FAIL: zlý formát dátumu (yyyy/MM/dd zo starých textových reklám, chýbajúci dátum), počet dní nie je číslo,
        odpočet v PMax, Demand Gen alebo v assete (funguje len v RSA, textových reklamách a DSA)
      - WARN: dátum konca je v minulosti (oproti --today, inak dnes; reklama sa po ňom nezobrazí), pinnutý nadpis
        s odpočtom (Google radí po konci odpočtu odopnúť), menej ako 3 nadpisy bez odpočtu, jazyk v RSA (RSA ho
        nemá, zistí sa z textu), uvedený počet znakov ráta token doslova
      - INFO: od kedy sa odpočet zobrazí (predvolene 5 dní pred koncom)

    PMAX A DEMAND GEN (namiesto preskočenia sa kontrolujú s vlastnými limitmi; ostatné pravidlá ako pri RSA):
      - PMax (support.google.com/google-ads/answer/17091269): nadpis 30 (3–15), dlhý nadpis 90 (1–5), popis 90 (2–5),
        názov firmy 25. FAIL: žiadny popis do 60 znakov (API chyba SHORT_DESCRIPTION_REQUIRED). WARN: žiadny nadpis
        do 15 znakov (Google odporúča aspoň jeden), menej ako 15 / 5 / 5.
      - Demand Gen (answer/17140672, 17141078): nadpis 40 (1–5, Google chce aspoň 3), dlhý nadpis 90 (video, do 5),
        popis 90 (1–5, aspoň 3), názov firmy 25, nadpis karty karuselu 40. Popis karty karuselu má v dokumentácii
        limit 40, živé reklamy však majú 81–85 znakov: nad 40 je len INFO.
      - Názov firmy sa kontroluje len na dĺžku a symboly (značka smie byť veľkými písmenami). Chýbajúci názov firmy
        je INFO (môže byť na úrovni kampane alebo účtu). Piny sa v PMax a Demand Gen nekontrolujú.

    Skript nič nezapisuje a účet nečíta. Číta len zadané súbory a stránky z --url (jedna požiadavka na stránku).

VSTUP
    1. Markdown zo skillu (`clients/<klient>/ads/*.md`): bloky „NADPISY (15):“ / „POPISY (4):“ s riadkami
       `1. Text (22) [Kategória] [Zdroj]`, alebo tabuľky `| # | Nadpis | Znaky | … | Zdroj |`; „CESTY: `a` (5) / `b` (3)“
       alebo „**Cesty:** …“; piny „Pozícia 1 (…): Nadpis 1, 2, 12“. Viac reklám v jednom súbore = viac blokov,
       názov reklamy je posledný nadpis `##` pred blokom.
       Formát pre PMax a Demand Gen (rozpoznávanie je tolerantné, skilly ho majú dodržať):
         - Typ určí nadpis sekcie (`#`–`###`) so slovom „PMax“, „Performance Max“, „skupina podkladov“ / „asset
           group“ (PMax) alebo „Demand Gen“ (Demand Gen). Nadpis `#` celého súboru určí typ pre všetky sekcie bez
           vlastného. Bez zmienky je to RSA; `--channel` typ vynúti. Blok „DLHÉ NADPISY“ v RSA sekcii ju prepne na PMax,
           hlavička tabuľky s „(max. 40)“ pri nadpisoch na Demand Gen.
         - Bloky „NADPISY (15):“, „DLHÉ NADPISY (5):“, „POPISY (5):“, „NÁZOV FIRMY:“, „NADPISY KARÚSELU:“,
           „POPISY KARÚSELU:“ s číslovanými riadkami ako pri RSA, alebo so zoznamom na tom istom riadku oddeleným „·“
           (`NADPISY (15): Text (21) · Text (22) · …`, môže pokračovať na ďalších riadkoch až po prázdny riadok).
         - Tabuľka so stĺpcami vedľa seba: `| Nadpisy (max. 40) | | Popisy (max. 90) | |`, prázdny stĺpec alebo
           „Znaky“ za textom je počet znakov; ďalšie hlavičky „Dlhé nadpisy“, „Názov firmy“.
         - Riadok „Názov firmy `svetloshop`“ (aj „**Názov firmy:** `svetloshop` (5)“).
    2. CSV (stĺpce `typ,text,pin,zdroj`, voliteľne `reklama`, `kanal` rsa | pmax | dg): typ nadpis | popis | cesta |
       sitelink | sitelink_popis | popisok | uryvok | dlhy_nadpis | nazov_firmy (aj anglicky headline, description,
       path, callout, snippet, long_headline, business_name); pin 1–3 pri nadpise (H1–H3), 1–2 pri popise (D1–D2).

POUŽITIE
    python3 scripts/rsa_lint.py clients/novostav/ads/2026-11-rsa-ponuky-priestorov.md \\
        --facts clients/novostav/brief.md --url https://novostav.sk/priestory-na-prenajom/
    python3 scripts/rsa_lint.py ad.csv --facts fakty.md --keyword "prenájom kancelárie žilina" --acronyms LEED,ALFA
    python3 scripts/rsa_lint.py subor.md --ad 2            # len druhá reklama v súbore (číslo alebo časť názvu)

    --facts     súbor s podkladmi (brief, text landing page, schválené assety); opakovateľné
    --url       landing page, ktorej text (title, meta description, obsah) sa pridá k podkladom; opakovateľné
    --keyword   kľúčové slovo, ktoré má mať nadpis so všetkými slovami (poradie a predložky nerozhodujú); opakovateľné
    --acronyms  slová veľkými písmenami, ktoré sú značkou alebo skratkou (LEED,ITALPANNELLI)
    --ad        kontrolovať len reklamu s týmto poradím alebo časťou názvu
    --channel   rsa | pmax | dg: typ všetkých reklám v súbore (inak sa určí z nadpisov sekcií)
    --today     YYYY-MM-DD: referenčný dátum pre odpočet (predvolene dnes)

    Exit kód 1 pri aspoň jednom FAIL, inak 0.
"""
from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import html
import itertools
import re
import sys
import unicodedata
import urllib.request
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from text_checks import find_numbers, fold, source_values   # rovnaký priečinok

LIMITS = {"nadpis": 30, "popis": 90, "cesta": 15, "sitelink": 25, "sitelink_popis": 35, "popisok": 25, "uryvok": 25,
          "nazov_firmy": 25}
# Limity podľa typu reklamy (dokumentácia Googlu, overené 1. 12. 2026; odkazy v hlavičke).
CHANNEL_LIMITS = {
    "rsa": LIMITS,
    "pmax": {**LIMITS, "nadpis": 30, "dlhy_nadpis": 90, "popis": 90},
    "dg": {**LIMITS, "nadpis": 40, "dlhy_nadpis": 90, "popis": 90, "karusel_nadpis": 40},
}
# Počty podkladov: (minimum, maximum, odporúčané). Minimum/maximum = FAIL, pod odporúčaným WARN.
CHANNEL_COUNTS = {
    "rsa": {"nadpis": (3, 15, 15), "popis": (2, 4, 4)},
    "pmax": {"nadpis": (3, 15, 15), "dlhy_nadpis": (1, 5, 5), "popis": (2, 5, 5)},
    "dg": {"nadpis": (1, 5, 3), "popis": (1, 5, 3)},
}
CHANNEL_NAME = {"rsa": "RSA", "pmax": "PMax", "dg": "Demand Gen"}
SAFE = {"nadpis": 27, "popis": 85}                 # bezpečný cieľ zo skillu, sekcia 1 (len pri limite 30 / 90)
DKI_FALLBACK_SAFE = 27                             # skill, sekcia 7: záložný text nadpisu do 27 znakov
PMAX_SHORT_DESC = 60                               # PMax: aspoň jeden popis do 60 znakov (SHORT_DESCRIPTION_REQUIRED)
PMAX_SHORT_HEAD = 15                               # PMax: Google odporúča aspoň jeden nadpis do 15 znakov
CAROUSEL_DESC_DOC = 40                             # popis karty karuselu: dokumentácia 40, živé reklamy 81–85 → INFO
COUNTDOWN_LEN = 8                                  # answer/6193743: „could generate a string that's 8 characters long“
COUNTDOWN_DAYS_DEFAULT = 5
LABEL = {"nadpis": "Nadpis", "popis": "Popis", "cesta": "Cesta", "sitelink": "Sitelink",
         "sitelink_popis": "Popis sitelinku", "popisok": "Popisok", "uryvok": "Úryvok", "dlhy_nadpis": "Dlhý nadpis",
         "nazov_firmy": "Názov firmy", "karusel_nadpis": "Nadpis karty", "karusel_popis": "Popis karty"}
HEADLINE_KINDS = ("nadpis", "dlhy_nadpis", "karusel_nadpis")   # výkričník v nich Google zamieta
TYPE_ALIASES = {
    "nadpis": "nadpis", "headline": "nadpis", "popis": "popis", "description": "popis", "cesta": "cesta",
    "path": "cesta", "sitelink": "sitelink", "sitelink_text": "sitelink", "sitelink_popis": "sitelink_popis",
    "sitelink_description": "sitelink_popis", "popisok": "popisok", "callout": "popisok", "uryvok": "uryvok",
    "snippet": "uryvok", "snippet_value": "uryvok", "dlhy_nadpis": "dlhy_nadpis", "long_headline": "dlhy_nadpis",
    "nazov_firmy": "nazov_firmy", "business_name": "nazov_firmy",
}
CHANNEL_ALIASES = {"rsa": "rsa", "search": "rsa", "pmax": "pmax", "performance max": "pmax", "dg": "dg",
                   "demand gen": "dg", "demandgen": "dg"}
# Zdroje riadku zo skillu (sekcia 8): `ponechaný` a `asset účtu` už bežia v účte, `nový` nesmie niesť tvrdenie.
KEPT_SOURCES = ("ponechan", "asset uctu", "asset")
NEW_SOURCE = "novy"

# Tvrdenia, ktoré musia podklady dokladať (SK, CZ, HU, RO). Porovnáva sa bez diakritiky, začiatkom slova.
CLAIM_STEMS = [
    "garant", "garanc", "zaruk", "zaruc", "zadarmo", "zdarma", "bezplatn", "ocenen", "vitaz", "vitez",
    "cislo 1", "c. 1", "#1", "jednotka na trhu", "jednicka na trhu", "100 %", "100%",
    "legjobb", "ingyen", "garancia", "cel mai bun", "gratuit", "garantie",
]
# Superlatívy „naj… / nej…“ okrem bežných slov, ktoré tak len začínajú (nájom, najmä, nájdete, nejsou, nějaký…).
SUPERLATIVE_RE = re.compile(r"\b(?:naj|nej)[a-z]{3,}")
SUPERLATIVE_EXCEPT = ("najom", "najm", "najem", "najd", "najst", "najma", "najdi", "nejsou", "nejen", "nejak",
                      "nejdr", "nejd", "nejprve")
BULLETS = set("•·▪►▶✓✔★☆✦✧❤♥→←↑↓")
EMOJI_RANGES = [(0x1F000, 0x1FAFF), (0x2600, 0x27BF), (0x1F900, 0x1F9FF)]
PREPOSITIONS = {"v", "vo", "na", "do", "z", "zo", "s", "so", "k", "ku", "pre", "pri", "o", "od", "po", "za", "pod",
                "nad", "u", "a", "i", "pro", "ve", "ze", "se", "ke", "bez", "the", "for", "in"}
PHONE_RE = re.compile(r"(?:\+\d{3}\s?)?\b0?\d{3}\s?\d{3}\s?\d{3}\b")
DKI_RE = re.compile(r"\{\s*keyword\s*:\s*([^}]*)\}", re.I)
# Odpočet RSA {COUNTDOWN(…)} / {GLOBAL_COUNTDOWN(…)}, aj starý tvar textových reklám {=COUNTDOWN("…")}.
COUNTDOWN_RE = re.compile(r"\{\s*(=)?\s*(GLOBAL_)?COUNTDOWN\s*\(([^)]*)\)\s*\}", re.I)
PMAX_HEADINGS = ("pmax", "performance max", "skupina podkladov", "asset group")
DG_HEADINGS = ("demand gen", "demandgen", "demand-gen")
# Bloky „NADPISY (15):“ a pod.; skupina 1 = názov bloku, skupina 2 = obsah zátvorky, skupina 3 = zvyšok riadku.
BLOCK_RE = re.compile(r"(?:\*\*)?(DLHÉ\s+NADPISY|NADPISY\s+KAR[ÚU]SEL\w*|POPISY\s+KAR[ÚU]SEL\w*|NADPISY|POPISY|"
                      r"N[ÁA]ZOV\s+FIRMY)\s*(?:\(([^)]*)\))?\s*(?:\*\*)?\s*:\s*(?:\*\*)?\s*(.*)$", re.I)
ITEM_RE = re.compile(r"(.+?)\s+\((\d+)(?:\s*znak\w*)?\)(.*)$")      # „Text (22) [Kategória] [Zdroj]“


def heading_channel(text: str) -> str | None:
    """Typ reklamy podľa nadpisu sekcie (PMax / Demand Gen), inak None."""
    f = fold(text)
    if any(k in f for k in PMAX_HEADINGS):
        return "pmax"
    if any(k in f for k in DG_HEADINGS):
        return "dg"
    return None


def label_kind(label: str) -> str | None:
    """Druh textu z názvu bloku alebo hlavičky stĺpca (Nadpisy, DLHÉ NADPISY, Popisy karuselu, Názov firmy…).
    „Popisky“ (assety) ani „Popis kampane“ nie sú text reklamy: slovo musí stáť samo (nadpis, nadpisy, popis, popisy)."""
    f = fold(label).strip()
    carousel = re.search(r"karusel|kart|card|carousel", f)
    if re.match(r"(dlhe nadpisy?|long headlines?)\b", f):
        return "dlhy_nadpis"
    if re.match(r"(nadpisy?|headlines?)\b", f):
        return "karusel_nadpis" if carousel else "nadpis"
    if re.match(r"(popisy?|descriptions?)\b(?! kampan| skupin| sekci)", f):
        return "karusel_popis" if carousel else "popis"
    if re.match(r"(nazov firmy|business name)\b", f):
        return "nazov_firmy"
    return None


@dataclass
class Line:
    kind: str
    text: str
    idx: int                   # poradie v rámci typu (Nadpis 4)
    pin: int | None = None
    source: str = ""
    stated: int | None = None  # počet znakov uvedený v súbore
    verify: bool = False       # riadok označený [overiť]


@dataclass
class Ad:
    name: str
    lines: list[Line] = field(default_factory=list)
    channel: str = "rsa"       # rsa | pmax | dg

    def of(self, kind: str) -> list[Line]:
        return [ln for ln in self.lines if ln.kind == kind]

    def add(self, kind: str, text: str, **kw) -> Line:
        ln = Line(kind, text, len(self.of(kind)) + 1, **kw)
        self.lines.append(ln)
        return ln


# ---------- načítanie ----------

def clean(text: str) -> str:
    """Bez markdownu okolo textu (**tučné**, `kód`, úvodzovky okolo celého textu)."""
    t = text.strip().replace("**", "").strip("`").strip()
    if len(t) > 1 and t[0] in "„\"" and t[-1] in "“\"":
        t = t[1:-1]
    return t


def heading_channel_strict(text: str) -> str | None:
    """Typ podľa nadpisu sekcie vrátane výslovného RSA / Searchu (ten prebije typ z nadpisu súboru)."""
    ch = heading_channel(text)
    if ch:
        return ch
    if re.search(r"\brsa\b|\bsearch\b|vyhladavac", fold(text)):
        return "rsa"
    return None


def parse_item(ad: Ad, kind: str, body: str, need_count: bool = False) -> bool:
    """Pridá jeden text „Text (22) [Kategória] [Zdroj] — pin 1“ do reklamy. Bez počtu znakov len ak need_count=False."""
    m = ITEM_RE.match(body.strip())
    if not m and need_count:
        return False
    text, stated, rest = (m.group(1), int(m.group(2)), m.group(3)) if m else (body, None, "")
    brackets = [b.strip() for b in re.findall(r"\[([^\]]+)\]", rest)]
    verify = any(fold(b).startswith("overit") for b in brackets)
    brackets = [b for b in brackets if not fold(b).startswith("overit")]
    pin = re.search(r"\bpin\w*\s*(?:na\s+)?(?:pozíciu\s+|H|D)?(\d)", rest, re.I)
    text = clean(re.sub(r"\s*\[[^\]]*\]\s*$", "", text) if not m else text)
    if not text:
        return False
    ad.add(kind, text, stated=stated, pin=int(pin.group(1)) if pin else None,
           source=brackets[-1] if brackets else "", verify=verify)
    return True


def parse_markdown(text: str, channel: str | None = None) -> list[Ad]:
    """Reklamy zo súboru skillu. `channel` vynúti typ (rsa | pmax | dg) všetkým reklamám; formát v hlavičke."""
    ads: list[Ad] = []
    cur: Ad | None = None
    heading = "(bez nadpisu)"
    doc_channel: str | None = None      # z nadpisu `#` celého súboru
    sec_channel: str | None = None      # z nadpisu sekcie
    mode: str | None = None             # druh textu v číslovanom bloku
    table: dict | None = None
    dot: list | None = None             # rozpracovaný zoznam s „·“: [druh, [časti riadkov]]

    def chan() -> str:
        return channel or sec_channel or doc_channel or "rsa"

    def start_ad() -> Ad:
        nonlocal cur
        cur = Ad(heading, channel=chan())
        ads.append(cur)
        return cur

    def open_block(kind: str, hint: str = "") -> bool:
        """Reklama pre nový blok. Nadpisy na reklame, ktorá už nadpisy má, začnú novú; popisy bez nadpisov v RSA
        sekcii (poznámky) sa preskočia. Vráti False, keď sa blok nečíta."""
        if kind == "nadpis":
            if cur is None or cur.of("nadpis"):
                start_ad()
        elif cur is None:
            if kind in ("popis", "karusel_popis") and chan() == "rsa":
                return False
            start_ad()
        if not channel and cur.channel == "rsa":
            if kind in ("dlhy_nadpis", "karusel_nadpis", "karusel_popis"):   # RSA ich nemá
                cur.channel = "dg" if kind.startswith("karusel") else "pmax"
            elif kind == "nadpis" and re.search(r"\b40\b", hint):            # „Nadpisy (max. 40)“ = Demand Gen
                cur.channel = "dg"
        return True

    def flush_dot() -> None:
        nonlocal dot
        if dot and cur is not None:
            kind, parts = dot
            for item in " ".join(parts).split("·"):
                if item.strip():
                    parse_item(cur, kind, item)
        dot = None

    for raw in text.splitlines():
        line = raw.strip()

        if dot is not None:                             # pokračovanie zoznamu s „·“ na ďalšom riadku
            if line and not line.startswith(("#", "|")) and not BLOCK_RE.match(line) \
                    and not re.match(r"\d+\.\s", line):
                dot[1].append(line)
                continue
            flush_dot()

        m = re.match(r"(#{1,6})\s+(.*)", line)
        if m:
            text_h, level = m.group(2).strip(), len(m.group(1))
            mode, table = None, None
            hc = heading_channel_strict(text_h)
            if level == 1:
                doc_channel = hc
            if level <= 2:              # nová sekcia = nová reklama; podnadpisy (### Nadpisy, ### Popisy) reklamu nedelia
                heading, cur, sec_channel = text_h, None, hc
            elif hc and hc != sec_channel:              # ### PMax v sekcii RSA = nová reklama iného typu
                heading, cur, sec_channel = text_h, None, hc
            continue

        m = BLOCK_RE.match(line)
        if m:
            table = None
            kind = label_kind(m.group(1))
            mode = None
            if not kind or not open_block(kind, m.group(2) or ""):
                continue
            rest = m.group(3).strip()
            if rest:                                    # „NADPISY (15): A (5) · B (7) · …“ alebo „NÁZOV FIRMY: `x`“
                dot = [kind, [rest]]
            else:
                mode = kind
            continue

        if mode:
            m = re.match(r"(\d+)\.\s+(.+)$", line)
            if m and parse_item(cur, mode, m.group(2), need_count=True):   # „(22)“ aj „(22 znakov)“ zo šablóny
                continue
            if line:
                mode = None

        m = re.match(r"(?:\*\*)?N[áa]zov\s+firmy(?:\*\*)?\s*:?\s*(?:\*\*)?\s*`([^`]+)`(?:\s*\((\d+)\))?", line, re.I)
        if m and cur is not None:                       # „Názov firmy `svetloshop`, tlačidlo …“
            if not cur.of("nazov_firmy"):
                cur.add("nazov_firmy", m.group(1).strip(), stated=int(m.group(2)) if m.group(2) else None)
            continue

        m = re.match(r"(?:CESTY|\*\*Cesty:\*\*)\s*:?\s*(.*)$", line, re.I)
        if m and cur is not None:
            for p in re.finditer(r"`([^`]*)`\s*\((\d+)(?:\s*znak\w*)?\)", m.group(1)):
                cur.add("cesta", p.group(1), stated=int(p.group(2)))
            continue

        m = re.match(r"Pozícia\s+(\d)\b[^:]*:\s*(?:Nadpis[ys]?\s*)?([\d,\sa]+)", line, re.I)
        if m and cur is not None:
            pos = int(m.group(1))
            for n in re.findall(r"\d+", m.group(2)):
                for ln in cur.of("nadpis"):
                    if ln.idx == int(n):
                        ln.pin = pos
            continue

        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            folded = [fold(c) for c in cells]
            if all(re.fullmatch(r":?-+:?", c) for c in cells if c):
                continue
            if "nadpis" in folded or "popis" in folded or ("text" in folded and "#" in cells):
                kind = "nadpis" if "nadpis" in folded else "popis"
                col = folded.index("nadpis" if kind == "nadpis" else ("popis" if "popis" in folded else "text"))
                table = {"kind": kind, "text": col,
                         "chars": folded.index("znaky") if "znaky" in folded else None,
                         "source": folded.index("zdroj") if "zdroj" in folded else None,
                         "pin": next((i for i, c in enumerate(folded) if c in ("pin", "pozicia")), None)}
                if not open_block(kind):
                    table = None
                continue
            groups = [(label_kind(c), i) for i, c in enumerate(cells) if label_kind(c)]
            if groups:                                  # tabuľka so stĺpcami vedľa seba: | Nadpisy (max. 40) | | Popisy |
                table = {"groups": [], "source": folded.index("zdroj") if "zdroj" in folded else None}
                for kind, i in sorted(groups, key=lambda g: g[0] != "nadpis"):   # nadpisy prvé: začnú reklamu
                    if not open_block(kind, cells[i]):
                        continue
                    nxt = folded[i + 1] if i + 1 < len(folded) else None
                    chars = i + 1 if nxt is not None and (nxt == "" or nxt.startswith("znak")) else None
                    table["groups"].append((kind, i, chars))
                if not table["groups"]:
                    table = None
                continue
            if table and "groups" in table:
                src = cells[table["source"]] if table["source"] is not None and table["source"] < len(cells) else ""
                for kind, i, chars in sorted(table["groups"], key=lambda g: g[1]):
                    txt = cells[i] if i < len(cells) else ""
                    if not clean(txt):
                        continue
                    stated = re.match(r"\d+", cells[chars]) if chars is not None and chars < len(cells) else None
                    cur.add(kind, clean(txt), stated=int(stated.group(0)) if stated else None, source=src,
                            verify="overit" in fold(src))
                continue
            if table and cells and re.fullmatch(r"\d+", cells[0]):
                def cell(key):
                    i = table[key]
                    return cells[i] if i is not None and i < len(cells) else ""
                stated = re.match(r"\d+", cell("chars") or "")
                pin = re.search(r"\d", cell("pin") or "")
                src = cell("source")
                cur.add(table["kind"], clean(cell("text")), stated=int(stated.group(0)) if stated else None,
                        source=src, verify="overit" in fold(src), pin=int(pin.group(0)) if pin else None)
            continue
        table = None if line else table
    flush_dot()
    return [a for a in ads if a.lines]


def parse_csv(path: Path, channel: str | None = None) -> list[Ad]:
    ads: dict[str, Ad] = {}
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            r = {fold(k or "").strip(): (v or "").strip() for k, v in r.items()}
            kind = TYPE_ALIASES.get(fold(r.get("typ") or r.get("type") or ""))
            if not kind or not (r.get("text")):
                continue
            name = r.get("reklama") or r.get("ad") or path.stem
            ch = channel or CHANNEL_ALIASES.get(fold(r.get("kanal") or r.get("channel") or ""), "rsa")
            ad = ads.setdefault(name, Ad(name, channel=ch))
            pin = re.search(r"\d", r.get("pin", ""))
            ad.add(kind, r["text"], pin=int(pin.group(0)) if pin else None, source=r.get("zdroj") or r.get("source", ""))
    return list(ads.values())


def page_text(url: str) -> str:
    """Text stránky: title, meta description a obsah bez skriptov a štýlov."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; ad-text-check)"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
    doc = raw.decode(charset, errors="replace")
    meta = " ".join(re.findall(r'<meta[^>]+(?:name|property)=["\'](?:description|og:title|og:description)["\'][^>]*'
                               r'content=["\']([^"\']*)', doc, re.I))
    doc = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", doc)
    doc = re.sub(r"(?s)<[^>]+>", " ", doc)
    return html.unescape(meta + " " + doc)


# ---------- výpočty ----------

def g_len(text: str) -> int:
    """Dĺžka podľa Googlu: znaky dvojitej šírky (CJK) 2, ostatné 1; pri DKI sa počíta záložný text,
    odpočet {COUNTDOWN(…)} ako 8 znakov (answer/6193743)."""
    shown = DKI_RE.sub(lambda m: m.group(1), text)
    shown = COUNTDOWN_RE.sub("x" * COUNTDOWN_LEN, shown)
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in shown)


def without_countdown(text: str, repl: str = "odpocet") -> str:
    """Text s odpočtom nahradeným neutrálnym slovom (bez číslic a veľkých písmen) pre kontroly interpunkcie,
    čísel, tvrdení a VEĽKÝCH písmen."""
    return COUNTDOWN_RE.sub(repl, text)


@dataclass
class Countdown:
    raw: str
    is_global: bool
    end: datetime | None
    days: int
    problems: list[tuple[str, str]]      # (úroveň, správa) z formátu


def parse_countdowns(text: str) -> list[Countdown]:
    """Odpočty v texte s kontrolou formátu {COUNTDOWN(yyyy-MM-dd HH:mm:ss,dni)} podľa answer/6193743."""
    out = []
    for m in COUNTDOWN_RE.finditer(text):
        legacy, is_global, args = m.group(1), bool(m.group(2)), m.group(3)
        parts = [p.strip().strip("\"'") for p in args.split(",")]
        problems: list[tuple[str, str]] = []
        if legacy:
            problems.append(("FAIL", "starý tvar textových reklám {=COUNTDOWN(\"…\")}; v RSA "
                                     "{COUNTDOWN(yyyy-MM-dd HH:mm:ss,dni)}."))
        end = None
        stamp = parts[0] if parts else ""
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                end = datetime.strptime(stamp, fmt)
                break
            except ValueError:
                pass
        if end is None:
            hint = " (lomky sú zo starých textových reklám)" if "/" in stamp else ""
            problems.append(("FAIL", f"dátum odpočtu „{stamp}“ nemá tvar yyyy-MM-dd HH:mm:ss{hint}."))
        elif not re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", stamp):
            problems.append(("WARN", f"dátum odpočtu „{stamp}“ bez úplného času; zapíš yyyy-MM-dd HH:mm:ss "
                                     f"(napr. 23:59:59), inak koniec nie je istý."))
            if len(stamp) == 10:
                end = end.replace(hour=0, minute=0, second=0)
        days = COUNTDOWN_DAYS_DEFAULT
        rest = [p for p in parts[1:] if p != ""]
        nums = [p for p in rest if re.fullmatch(r"\d+", p)]
        other = [p for p in rest if not re.fullmatch(r"\d+", p)]
        if nums:
            days = int(nums[-1])
        for p in other:
            if re.fullmatch(r"[a-z]{2}(?:[-_][A-Za-z]{2})?", p):
                problems.append(("WARN", f"jazyk „{p}“: RSA ho nemá, Google ho zistí z textu reklamy."))
            else:
                problems.append(("FAIL", f"počet dní pred koncom „{p}“ nie je číslo."))
        out.append(Countdown(m.group(0), is_global, end, days, problems))
    return out


def same_word(a: str, b: str) -> bool:
    """Dva tvary toho istého slova (kancelárie / kancelárií, Žilina / Žiliny), nie len rovnaký začiatok
    (Center / centre): spoločný začiatok aspoň 5 písmen a líšia sa najviac poslednými dvoma písmenami kratšieho."""
    fa, fb = fold(a), fold(b)
    if fa == fb:
        return True
    p = 0
    while p < min(len(fa), len(fb)) and fa[p] == fb[p]:
        p += 1
    return p >= 5 and p >= min(len(fa), len(fb)) - 2


def content_words(text: str, with_numbers: bool = False) -> list[str]:
    shown = DKI_RE.sub(lambda m: m.group(1), without_countdown(text, " "))   # odpočet nie je posolstvo
    words = [fold(w) for w in re.findall(r"[^\W\d_]+", shown) if fold(w) not in PREPOSITIONS and len(w) > 2]
    if with_numbers:                                   # cena či lehota je samostatné posolstvo
        words += [f"#{n.value:g}" for n in find_numbers(shown, skip_not_metric=False)]
    return words


def overlap(a: list[str], b: list[str]) -> float:
    """Podiel spoločných slov dvoch textov (tvary slova sa berú ako jedno slovo)."""
    common = sum(1 for w in a if any(same_word(w, x) for x in b))
    return common / (len(a) + len(b) - common) if a and b else 0.0


def arrangements(headlines: list[Line], slots: int, use_pins: bool = True) -> int:
    """Počet rôznych poradí nadpisov na `slots` pozíciách. Pinnutý nadpis ide len na svoju pozíciu,
    nepinnutý na ktorúkoľvek pozíciu bez pinov."""
    pinned = {ln.idx: ln.pin for ln in headlines if use_pins and ln.pin}
    free = [ln.idx for ln in headlines if ln.idx not in pinned]
    cands = []
    for pos in range(1, slots + 1):
        on_pos = [i for i, p in pinned.items() if p == pos]
        cands.append(on_pos or free)
    return sum(1 for combo in itertools.product(*cands) if len(set(combo)) == len(combo))


def claims_in(text: str) -> list[str]:
    f = fold(text)
    found = [c for c in CLAIM_STEMS if re.search(r"(?:^|\W)" + re.escape(c), f)]
    for m in SUPERLATIVE_RE.finditer(f):
        if not m.group(0).startswith(SUPERLATIVE_EXCEPT):
            found.append(m.group(0))
    return found


def sk(v: float) -> str:
    return f"{v:,.2f}".replace(",", " ").replace(".", ",").rstrip("0").rstrip(",")


def is_kept(source: str) -> bool:
    s = fold(source)
    return any(k in s for k in KEPT_SOURCES)


def is_new(source: str) -> bool:
    return fold(source).strip().startswith(NEW_SOURCE)


def bad_symbols(text: str) -> list[str]:
    out = []
    for c in text:
        cp = ord(c)
        if c in BULLETS or any(a <= cp <= b for a, b in EMOJI_RANGES) or unicodedata.category(c) == "So":
            if c not in "©®™":
                out.append(c)
    return out


# ---------- kontrola jednej reklamy ----------

def check_ad(ad: Ad, facts: str | None, keywords: list[str], acronyms: set[str],
             today: date | None = None) -> list[tuple[str, str]]:
    res: list[tuple[str, str]] = []
    fact_vals = source_values(facts) if facts else set()
    fact_fold = fold(facts) if facts else ""
    ref = today or date.today()
    limits = CHANNEL_LIMITS.get(ad.channel, LIMITS)
    ch_name = CHANNEL_NAME.get(ad.channel, "RSA")

    def say(level: str, ln: Line | None, msg: str) -> None:
        where = f"{LABEL[ln.kind]} {ln.idx} „{ln.text}“: " if ln else ""
        res.append((level, where + msg))

    heads, descs = ad.of("nadpis"), ad.of("popis")

    # Počty podľa typu reklamy
    def plural(kind: str, k: int) -> str:
        few = 2 <= k <= 4
        return {"nadpis": "nadpisy" if few else "nadpisov", "popis": "popisy" if few else "popisov",
                "dlhy_nadpis": "dlhé nadpisy" if few else "dlhých nadpisov"}[kind]
    recommend = {"rsa": "skill chce {rec}" + " (viac kombinácií na testovanie)",
                 "pmax": "Google odporúča {rec} (viac kombinácií)", "dg": "Google chce aspoň {rec} rôzne"}
    counts = CHANNEL_COUNTS.get(ad.channel, CHANNEL_COUNTS["rsa"])
    if any(ad.of(k) for k in counts) or (ad.channel == "pmax" and ad.of("dlhy_nadpis")):
        for kind, (lo, hi, rec) in counts.items():
            k = len(ad.of(kind))
            who = "Google" if ad.channel == "rsa" else ch_name
            if not lo <= k <= hi:
                say("FAIL", None, f"{k} {plural(kind, k)}, {who} pripúšťa {lo} až {hi}.")
            elif k < rec:
                say("WARN", None, f"{k} {plural(kind, k)}, " + recommend[ad.channel].format(rec=rec) + ".")
    if ad.channel == "dg" and len(ad.of("dlhy_nadpis")) > 5:
        say("FAIL", None, f"{len(ad.of('dlhy_nadpis'))} dlhých nadpisov, Demand Gen pripúšťa najviac 5.")
    if ad.channel in ("pmax", "dg"):
        if not ad.of("nazov_firmy"):
            say("INFO", None, "názov firmy (do 25 znakov) v súbore nie je; over, že je v kampani alebo na účte.")
        if any(ln.pin for ln in ad.lines):
            say("INFO", None, f"{ch_name} piny nemá, uvedené piny sa ignorujú.")
    if ad.channel == "pmax":
        if descs and not any(g_len(d.text) <= PMAX_SHORT_DESC for d in descs):
            say("FAIL", None, f"žiadny popis do {PMAX_SHORT_DESC} znakov (najkratší {min(g_len(d.text) for d in descs)}): "
                              f"PMax ho vyžaduje, API vráti chybu SHORT_DESCRIPTION_REQUIRED.")
        if heads and not any(g_len(h.text) <= PMAX_SHORT_HEAD for h in heads):
            say("WARN", None, f"žiadny nadpis do {PMAX_SHORT_HEAD} znakov (najkratší {min(g_len(h.text) for h in heads)}): "
                              f"Google odporúča aspoň jeden krátky (answer/17091269).")

    # Odpočet: Google chce aspoň 3 nadpisy bez neho (answer/6193743)
    cd_heads = [ln for ln in heads if COUNTDOWN_RE.search(ln.text)]
    if cd_heads and ad.channel == "rsa" and len(heads) - len(cd_heads) < 3:
        say("WARN", None, f"nadpisov bez odpočtu je {len(heads) - len(cd_heads)}; Google chce aspoň 3, aby reklama "
                          f"mala čo zobraziť pred začiatkom a po konci odpočtu.")

    seen: dict[str, Line] = {}
    for ln in ad.lines:
        t = ln.text
        tc = without_countdown(t)                       # odpočet: čísla a VEĽKÉ písmená z tokenu sa nekontrolujú
        n = g_len(t)
        limit = limits.get(ln.kind)
        if ln.kind == "karusel_popis":
            if n > CAROUSEL_DESC_DOC:
                say("INFO", ln, f"{n} znakov; dokumentácia uvádza pre popis karty {CAROUSEL_DESC_DOC}, živé reklamy "
                                f"majú aj 85. Over v rozhraní.")
        elif limit and n > limit:
            say("FAIL", ln, f"{n} znakov, limit {limit}.")
        elif ln.kind in SAFE and limit == LIMITS[ln.kind] and n > SAFE[ln.kind]:
            say("INFO", ln, f"{n} znakov, nad bezpečným cieľom {SAFE[ln.kind]}.")
        if ln.stated is not None and ln.stated != n:
            literal = len(DKI_RE.sub(lambda m: m.group(1), t))
            if COUNTDOWN_RE.search(t) and ln.stated == literal:
                say("WARN", ln, f"uvedené ({ln.stated}) znakov ráta odpočet doslova; Google ho počíta ako "
                                f"{COUNTDOWN_LEN} znakov, teda {n}. Oprav počet.")
            else:
                say("FAIL", ln, f"v súbore uvedené ({ln.stated}) znakov, v skutočnosti {n}.")
        for fb in DKI_RE.findall(t):
            if ln.kind == "nadpis" and g_len(fb) > DKI_FALLBACK_SAFE:
                say("WARN", ln, f"záložný text DKI má {g_len(fb)} znakov, skill chce najviac {DKI_FALLBACK_SAFE}.")
        if ln.verify:
            say("INFO", ln, "označené [overiť], pred nasadením potvrdiť.")

        # Odpočet (answer/6193743): len RSA nadpis a popis, formát, dátum v budúcnosti, bez pinu
        for cd in parse_countdowns(t):
            if ad.channel != "rsa":
                say("FAIL", ln, f"odpočet v {ch_name} nefunguje (len RSA, textové reklamy a DSA); Google by token "
                                f"zobrazil ako text alebo podklad zamietol.")
                continue
            if ln.kind not in ("nadpis", "popis"):
                say("FAIL", ln, "odpočet patrí do nadpisu alebo popisu RSA, nie do assetu.")
                continue
            for lvl, msg in cd.problems:
                say(lvl, ln, msg)
            if cd.end is not None:
                end_s = f"{cd.end.day}. {cd.end.month}. {cd.end.year} {cd.end:%H:%M}"
                if cd.end < datetime.combine(ref, datetime.min.time()):
                    say("WARN", ln, f"koniec odpočtu {end_s} je v minulosti (k {ref.day}. {ref.month}. {ref.year}); "
                                    f"reklama s ním sa už nezobrazí.")
                else:
                    start = cd.end.date() - timedelta(days=cd.days)
                    zone = "časové pásmo účtu" if cd.is_global else "časové pásmo hľadajúceho"
                    say("INFO", ln, f"odpočet sa zobrazí od {start.day}. {start.month}. {start.year} do {end_s} "
                                    f"({zone}), v dĺžke ráta {COUNTDOWN_LEN} znakov.")
            if ln.kind == "nadpis" and ln.pin:
                say("WARN", ln, "pinnutý nadpis s odpočtom: po konci odpočtu ho Google radí odopnúť alebo zmeniť, "
                                "inak pozícia nemá čo zobraziť.")

        key = fold(re.sub(r"\s+", " ", t)).strip()
        if key in seen and seen[key].kind == ln.kind:
            other = seen[key]
            if other.text.lower() == t.lower():
                say("FAIL", ln, f"rovnaký text ako {LABEL[ln.kind]} {other.idx}.")
            else:
                say("WARN", ln, f"líši sa od {LABEL[ln.kind]} {other.idx} len diakritikou: Google ho prijme, "
                                f"ale posolstvo je to isté (zámer pri slove bez diakritiky zdôvodni).")
        seen.setdefault(key, ln)

        if ln.kind == "cesta":
            if " " in t or fold(t) != t.lower():
                say("WARN", ln, "cesta bez diakritiky a medzier (pomlčka), skill sekcia 1.")
            continue
        if ln.kind == "nazov_firmy":                    # značka: len dĺžka a symboly
            sym = bad_symbols(t)
            if sym:
                say("FAIL", ln, f"symbol alebo emoji ({' '.join(sym)}).")
            continue

        # Interpunkcia a symboly (redakčné zásady Googlu, skill sekcia 1)
        if ln.kind in HEADLINE_KINDS and "!" in tc:
            say("FAIL", ln, "výkričník v nadpise.")
        if ln.kind not in HEADLINE_KINDS and tc.count("!") > 1:
            say("FAIL", ln, "viac ako jeden výkričník.")
        if re.search(r"([!?,;:])\1", tc):
            say("FAIL", ln, "opakované znamienko.")
        if "..." in tc or "…" in tc:
            say("WARN", ln, "tri bodky Google často zamieta ako zbytočnú interpunkciu.")
        sym = bad_symbols(tc)
        if sym:
            say("FAIL", ln, f"symbol alebo emoji ({' '.join(sym)}).")
        if "  " in tc:
            say("FAIL", ln, "dvojitá medzera.")
        if re.search(r"\s[,.!?:;]", tc) or tc != tc.strip():
            say("WARN", ln, "medzera pred interpunkciou alebo na okraji textu.")
        if PHONE_RE.search(tc):
            say("FAIL", ln, "telefónne číslo do textu nepatrí (asset Telefonát).")
        caps = [w for w in re.findall(r"[^\W\d_]{4,}", tc) if w.isupper() and w.upper() not in acronyms]
        if caps:
            say("WARN", ln, f"VEĽKÉ písmená ({', '.join(caps)}): len pri značke či skratke, inak zamietnutie. "
                            f"Značku pridaj do --acronyms.")
        if re.search(r"\b(?:[^\W\d_]\s){3,}[^\W\d_]\b", tc) or re.search(r"\b(?:[^\W\d_]\.){3,}", tc):
            say("WARN", ln, "rozostupy alebo bodky medzi písmenami.")
        words = [w for w in content_words(t) if len(w) >= 4]
        dup = sorted({w for i, w in enumerate(words) if any(same_word(w, x) for x in words[i + 1:])})
        if dup:
            say("WARN", ln, f"slovo sa v texte opakuje ({', '.join(dup)}).")

        # Čísla a tvrdenia z podkladov (skill, pravidlo tvrdení)
        nums = find_numbers(tc, skip_not_metric=False)
        claims = claims_in(tc)
        if is_new(ln.source) and (nums or claims):
            say("FAIL", ln, "zdroj `nový` nesmie niesť číslo ani tvrdenie ("
                + ", ".join([x.raw for x in nums] + claims) + ").")
            continue
        level = "WARN" if is_kept(ln.source) else "FAIL"
        for x in nums:
            if not facts:
                say("WARN", ln, f"číslo „{x.raw}“ neoverené (chýba --facts / --url).")
            elif not any(abs(abs(v) - x.value * x.scale) < 1e-6 for v in fact_vals):
                rounded = sorted(v for v in fact_vals if v != int(v) and int(v) == x.value * x.scale and not x.decimals)
                if rounded:
                    say("WARN", ln, f"číslo „{x.raw}“ je zaokrúhlené z podkladov ({sk(rounded[0])}); skill chce "
                                    f"čísla presne, zaokrúhlenie nadol pri „od“ zdôvodni.")
                    continue
                tail = " Beží v účte, over, že ešte platí." if level == "WARN" else ""
                say(level, ln, f"číslo „{x.raw}“ nie je v podkladoch.{tail}")
        for c in claims:
            if not facts:
                say("WARN", ln, f"tvrdenie „{c}“ neoverené (chýba --facts / --url).")
            elif c not in fact_fold:
                tail = " Beží v účte, over, že ešte platí." if level == "WARN" else ""
                say(level, ln, f"tvrdenie „{c}“ podklady nedokladajú.{tail}")

    # Takmer rovnaké nadpisy (to isté posolstvo dvakrát mrhá pozíciou)
    for a, b in itertools.combinations(heads, 2):
        sa, sb = content_words(a.text, True), content_words(b.text, True)
        if a.pin and a.pin == b.pin:                     # varianty na tej istej pinnutej pozícii sú zámer
            continue
        if len(sa) >= 2 and len(sb) >= 2 and fold(a.text) != fold(b.text):
            if overlap(sa, sb) >= 0.75:
                say("WARN", None, f"Nadpisy {a.idx} a {b.idx} hovoria takmer to isté („{a.text}“ / „{b.text}“).")

    # Piny (skill, sekcia 6); PMax a Demand Gen ich nemajú
    if heads and ad.channel == "rsa":
        pinned = {}
        for ln in heads:
            if ln.pin:
                pinned.setdefault(ln.pin, []).append(ln.idx)
        if 1 in pinned and 2 in pinned:
            say("FAIL", None, "piny na pozícii 1 aj 2: na mobile (2 nadpisy) zostane málo kombinácií, skill 6.2.")
        for pos, idxs in sorted(pinned.items()):
            if len(idxs) == 1:
                say("FAIL", None, f"na pozícii {pos} je pinnutý jediný nadpis ({idxs[0]}); skill chce aspoň 3.")
            elif len(idxs) == 2:
                say("WARN", None, f"na pozícii {pos} sú pinnuté 2 nadpisy; dovolené len pri dvoch hlavných "
                                  f"slovách bez zmysluplného variantu, s dôvodom v logu (skill 6.4).")
        if pinned:
            say("INFO", None, f"kombinácie nadpisov: 3 zobrazené {arrangements(heads, 3)} "
                              f"(bez pinov {arrangements(heads, 3, False)}), 2 zobrazené {arrangements(heads, 2)} "
                              f"(bez pinov {arrangements(heads, 2, False)}).")
        for ln in descs:
            if ln.pin and sum(1 for d in descs if d.pin == ln.pin) == 1:
                say("WARN", ln, f"jediný popis pinnutý na pozíciu {ln.pin}.")

    # Pokrytie kľúčových slov (skill, pravidlo tvrdení)
    kw_hits: dict[str, list[int]] = {}
    for kw in keywords:
        need = [fold(w) for w in re.findall(r"[^\W\d_]+|\d+", kw) if fold(w) not in PREPOSITIONS]
        allowed_miss = 1 if len(kw) > 30 else 0
        hit = [ln.idx for ln in heads
               if sum(1 for w in need if not any(same_word(w, x) for x in
                                                 content_words(ln.text) + re.findall(r"\d+", ln.text))) <= allowed_miss]
        kw_hits[kw] = hit
        if not hit:
            say("WARN", None, f"kľúčové slovo „{kw}“ nemá nadpis so všetkými slovami.")
        else:
            say("INFO", None, f"kľúčové slovo „{kw}“ → nadpis {', '.join(map(str, hit))}.")

    # Pin na pozícii 1 (skill 6.4): pripnuté nadpisy musia pokryť každé hlavné slovo, slovo mimo pinu
    # má relevantnosť nad priemerom len výnimočne. Pripnuté DKI pokryje všetky slová skupiny.
    if keywords and heads and ad.channel == "rsa":
        pos1 = [ln for ln in heads if ln.pin == 1]
        if pos1 and not any(DKI_RE.search(ln.text) for ln in pos1):
            for kw in keywords:
                if kw not in kw_hits:
                    continue
                if not set(kw_hits[kw]) & {ln.idx for ln in pos1}:
                    say("WARN", None, f"kľúčové slovo „{kw}“ nemá nadpis pripnutý na pozíciu 1: mimo pinu má "
                                      f"relevantnosť zvyčajne pod priemerom (skill 6.4). Doplň nadpis na pozíciu 1, "
                                      f"pin zruš, alebo skupinu rozdeľ.")
    return res


def main() -> int:
    ap = argparse.ArgumentParser(description="Kontrola RSA textov pred nasadením (len číta).")
    ap.add_argument("file", type=Path)
    ap.add_argument("--facts", action="append", default=[], type=Path)
    ap.add_argument("--url", action="append", default=[])
    ap.add_argument("--keyword", action="append", default=[])
    ap.add_argument("--acronyms", default="")
    ap.add_argument("--ad")
    ap.add_argument("--channel", choices=["rsa", "pmax", "dg"], help="typ všetkých reklám v súbore")
    ap.add_argument("--today", type=date.fromisoformat, help="referenčný dátum pre odpočet (YYYY-MM-DD)")
    a = ap.parse_args()

    ads = (parse_csv(a.file, a.channel) if a.file.suffix.lower() == ".csv"
           else parse_markdown(a.file.read_text(encoding="utf-8"), a.channel))
    if a.ad:
        ads = [ad for i, ad in enumerate(ads, 1) if (a.ad == str(i) if a.ad.isdigit() else fold(a.ad) in fold(ad.name))]
    if not ads:
        print("Nenašiel som žiadnu reklamu (bloky NADPISY / POPISY / DLHÉ NADPISY, tabuľku | # | Nadpis | alebo "
              "| Nadpisy | | Popisy | |, CSV typ,text; formát v hlavičke skriptu).")
        return 1

    parts, sources = [], []
    for p in a.facts:
        parts.append(p.read_text(encoding="utf-8", errors="replace"))
        sources.append(str(p))
    for u in a.url:
        try:
            parts.append(page_text(u))
            sources.append(u)
        except Exception as exc:                                   # stránka nedostupná: pokračuj bez nej
            print(f"WARN  stránku {u} sa nepodarilo prečítať ({exc}); jej obsah nie je v podkladoch.")
    facts = "\n".join(parts) if parts else None
    acronyms = {x.strip().upper() for x in a.acronyms.split(",") if x.strip()}

    print(f"Podklady: {', '.join(sources) if sources else 'žiadne (čísla a tvrdenia sa neoveria)'}")
    fails = warns = 0
    for i, ad in enumerate(ads, 1):
        names = [("nadpis", "nadpisov"), ("dlhy_nadpis", "dlhých nadpisov"), ("popis", "popisov"),
                 ("cesta", "cesty"), ("nazov_firmy", "názov firmy")]
        known = sum(len(ad.of(k)) for k, _ in names)
        parts_txt = [f"{len(ad.of(k))} {lbl}" for k, lbl in names
                     if ad.of(k) or k in ("nadpis", "popis") or (k == "cesta" and ad.channel == "rsa")]
        if len(ad.lines) - known:
            parts_txt.append(f"{len(ad.lines) - known} assetov")
        print(f"\n== Reklama {i} ({CHANNEL_NAME.get(ad.channel, 'RSA')}): {ad.name} ({', '.join(parts_txt)})")
        res = check_ad(ad, facts, a.keyword, acronyms, a.today)
        for level, msg in sorted(res, key=lambda r: ("FAIL", "WARN", "INFO").index(r[0])):
            print(f"{level:<5} {msg}")
        if not res:
            print("OK    bez nálezov")
        fails += sum(1 for r in res if r[0] == "FAIL")
        warns += sum(1 for r in res if r[0] == "WARN")
    print(f"\nKontrola: {fails} FAIL, {warns} WARN v {len(ads)} reklamách."
          + (" Opraviť všetky FAIL a spustiť znova." if fails else ""))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())

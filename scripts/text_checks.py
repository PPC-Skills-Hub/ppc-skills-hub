"""Spoločné pomôcky pre kontroly textov: `rsa_lint.py` (RSA pred nasadením) a `client_text_check.py` (text pre klienta).

Nie je to spúšťaný skript, len modul. Bez API a bez závislostí mimo štandardnej knižnice.

Čo tu je:
- `fold`         malé písmená bez diakritiky (porovnávanie slov bez ohľadu na diakritiku).
- `stem`         hrubý kmeň slova pre slovenčinu a češtinu (porovnávanie tvarov: Žilina / Žiliny).
- `find_numbers` čísla v texte v slovenskom zápise (`1 139,57 €`, `24 %`, `7,7 tis.`) s jednotkou a počtom desatinných
                 miest; voliteľne bez dátumov, časov, rokov, poradových čísel a ID.
- `source_values` všetky hodnoty, ktoré súbor so zdrojovými číslami pripúšťa (slovenský aj anglický zápis).
- `number_matches` či číslo z textu sedí s niektorou zdrojovou hodnotou po zaokrúhlení na zobrazené miesta.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

SPACE = "[   ]"           # medzera, nezalomiteľná a úzka nezalomiteľná medzera (oddeľovač tisícov)

# Mesiace v 2. páde (13. októbra, 13. října) a v 1. páde po čísle zriedka; stačí začiatok slova.
MONTHS = (r"(?:januára|februára|marca|apríla|mája|júna|júla|augusta|septembra|októbra|novembra|decembra|"
          r"ledna|února|března|dubna|května|června|července|srpna|září|října|listopadu|prosince|"
          r"januar|februar|march|april|may|june|july|august|september|october|november|december)")

# Čo nie je metrika: dátumy, roky, časy, štvrťroky, poradové čísla, číslovanie zoznamu, dlhé ID.
_NOT_METRIC = [
    r"\b\d{4}-\d{2}-\d{2}\b",                                              # 2026-10-13
    r"\b\d{1,2}\.\s?[–-]\s?\d{1,2}\.\s?\d{1,2}\.(?:\s?\d{4})?",            # 1.–13. 10. 2026
    r"\b\d{1,2}\.\s?\d{1,2}\.(?:\s?\d{4})?",                               # 13. 10. 2026, 13.10.
    r"\b\d{1,2}\.\s?[–-]\s?\d{1,2}\.\s?" + MONTHS,                          # 1.–3. novembra
    r"\b\d{1,2}\.\s?" + MONTHS,                                             # 13. októbra
    r"\b\d{1,2}/\d{4}\b", r"\b\d{4}/\d{2}\b",                               # 10/2026
    r"\b\d{4}-?Q[1-4]\b", r"\bQ[1-4]\b",                                    # 2026-Q4
    r"\b(?:19|20)\d{2}\b",                                                  # roky
    r"\b\d{1,2}:\d{2}\b",                                                   # 7:00
    r"\b\d{1,2}\.(?=\s+[a-záäčďéíĺľňóôŕšťúýžěřůö])",                        # 4. poschodie (poradové)
    r"(?m)^\s*(?:#+\s*)?\d{1,2}\.(?=\s)",                                   # číslovanie zoznamu a nadpisov
    r"\b\d{7,}\b",                                                          # ID reklám, účtov, kampaní
]
_NOT_METRIC_RE = [re.compile(p, re.I) for p in _NOT_METRIC]

_NUM_RE = re.compile(
    r"(?<![\w.,])"
    r"(?P<int>\d{1,3}(?:" + SPACE + r"\d{3})+|\d+)"
    r"(?:,(?P<dec>\d+))?"
    r"(?![\w])"
    r"(?P<after>\s?(?:%|€|eur\b|eur[áa]\b|kč|czk\b|ft\b|huf\b|lei\b|ron\b|×|x\b|tis\.|tisíc\w*|mil\.|milión\w*)?)",
    re.I)

HEDGES = ("priblizne", "asi", "okolo", "cca", "zhruba", "takmer", "skoro", "vyse", "viac ako", "menej ako",
          "radovo", "nad", "pod", "do", "az", "temer", "pres", "nejmene", "aspon", "~", "≈")


def fold(text: str) -> str:
    """Malé písmená bez diakritiky (dĺžka textu sa zachová pri bežných znakoch SK/CZ/HU)."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


def stem(word: str) -> str:
    """Hrubý kmeň: bez diakritiky a bez posledných dvoch písmen pri dlhších slovách (kancelárie ~ kancelárií)."""
    w = fold(word)
    return w if len(w) <= 4 else w[:max(4, len(w) - 2)]


def mask_not_metric(text: str) -> str:
    """Dátumy, roky, časy, poradové čísla a ID nahradí medzerami (rovnaká dĺžka, pozície ostanú)."""
    out = text
    for rx in _NOT_METRIC_RE:
        out = rx.sub(lambda m: " " * len(m.group(0)), out)
    return out


@dataclass
class Number:
    value: float          # bez znamienka, v zobrazených jednotkách (7,7 tis. → 7.7, scale 1000)
    decimals: int
    unit: str             # "%", "€", "kč", "×", "" …
    scale: float          # 1, 1000, 1e6
    raw: str
    start: int
    end: int


def _unit(after: str) -> tuple[str, float]:
    a = fold(after.strip())
    if not a:
        return "", 1.0
    if a.startswith("tis"):
        return "", 1000.0
    if a.startswith("mil"):
        return "", 1e6
    if a in ("€", "eur", "eura", "eur") or a.startswith("eur"):
        return "€", 1.0
    if a in ("x", "×"):
        return "×", 1.0
    return a, 1.0


def find_numbers(text: str, skip_not_metric: bool = True) -> list[Number]:
    """Čísla v slovenskom zápise (tisíce medzerou, desatinná čiarka). Znamienko sa ignoruje (−24 % = 24 %)."""
    scan = mask_not_metric(text) if skip_not_metric else text
    out = []
    for m in _NUM_RE.finditer(scan):
        digits = re.sub(SPACE, "", m.group("int"))
        dec = m.group("dec") or ""
        unit, scale = _unit(m.group("after") or "")
        value = float(f"{digits}.{dec}" if dec else digits)
        out.append(Number(value, len(dec), unit, scale, text[m.start():m.end()].strip(), m.start(), m.end()))
    return out


_SRC_RE = re.compile(r"\d+(?:" + SPACE + r"\d{3})*(?:[.,]\d+)?")


class Sources(set):
    """Hodnoty zo zdrojov. `pct` = tie isté hodnoty × 100: podiel 0,073 v zdroji smie potvrdiť len percento
    (7,3 %) v texte, nie sumu, počet ani lehotu (kontrola 20. 11. 2026, nález 3: 12,34 € potvrdilo 1 234 €)."""
    def __init__(self, *args):
        super().__init__(*args)
        self.pct: set[float] = set()

    def merge(self, other: "Sources") -> "Sources":
        self.update(other)
        self.pct |= getattr(other, "pct", set())
        return self


def source_values(text: str) -> Sources:
    """Všetky hodnoty, ktoré zdroj pripúšťa. Pri nejasnom zápise berie každý výklad (`7 696` = 7696, 7 aj 696;
    `1,234` = 1,234 aj 1234), lebo zdroj má čísla len potvrdiť, nie sám niečo tvrdiť. Násobky 100 (podiel ako
    percento) sú zvlášť v `.pct` a platia len pre percentá v texte."""
    vals = Sources()
    for m in _SRC_RE.finditer(text):
        tok = m.group(0)
        groups = re.split(SPACE, tok)
        variants = {re.sub(SPACE, "", tok)} | set(groups)
        for v in variants:
            for cand in _decimal_readings(v):
                vals.add(cand)
                vals.pct.add(round(cand * 100, 6))
    return vals


def _decimal_readings(tok: str) -> list[float]:
    out = []
    if "," in tok and "." in tok:                        # 1,234.56 (anglický zápis)
        out.append(float(tok.replace(",", "")))
    elif "," in tok:
        out.append(float(tok.replace(",", ".")))
        head, tail = tok.split(",", 1)
        if len(tail) == 3:
            out.append(float(head + tail))
    elif "." in tok:
        out.append(float(tok))
        head, tail = tok.split(".", 1)
        if len(tail) == 3:
            out.append(float(head + tail))
    else:
        out.append(float(tok))
    return out


def is_hedged(text: str, start: int) -> bool:
    """Predchádza číslu slovo odhadu („približne 270 000“, „takmer 30 %“)?"""
    before = fold(text[max(0, start - 22):start])
    return any(re.search(r"(?:^|\W)" + re.escape(h) + r"\W*$", before) for h in HEDGES)


def number_matches(n: Number, sources: set[float], hedged: bool = False, tolerance: float = 0.1) -> bool:
    """Číslo z textu sedí so zdrojom po zaokrúhlení na zobrazené miesta (661 € = 661,07; 7,7 tis. = 7 689).
    Pri slove odhadu stačí odchýlka do `tolerance` (10 %)."""
    half = 0.5 * 10 ** (-n.decimals) + 1e-9
    pool = set(sources) | (getattr(sources, "pct", set()) if n.unit == "%" else set())
    for s in pool:
        a = abs(s) / n.scale
        if abs(a - n.value) <= half:
            return True
        if hedged and n.value and abs(a - n.value) / n.value <= tolerance:
            return True
    return False

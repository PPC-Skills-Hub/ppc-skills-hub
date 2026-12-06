#!/usr/bin/env python3
"""
Štatistiky aukcií (Auction Insights): história exportov a porovnanie období
===========================================================================

ÚČEL
    Google Ads API Štatistiky aukcií neposkytuje, sú len v rozhraní. Bez ukladania z nich nevzniká história
    a nevieme povedať, kto v aukcii pribudol alebo zosilnel. Skript číta exporty z rozhrania uložené v
    `clients/<klient>/inputs/`, ukladá ich do verzovanej histórie `operations/auction-insights/<klient>.csv`
    (priečinok inputs/ sa neverzionuje) a porovná posledné obdobie s predchádzajúcim:
      - náš podiel zobrazení,
      - komu narástla miera prekrytia (stretávame sa častejšie),
      - voči komu klesol podiel víťazných zobrazení (je nad nami častejšie),
      - kto pribudol a kto zmizol.
    Číta ho `/auction-insights`, `weekly-check` (krok 1) a `competitor-gap` (krok 1); výklad je v playbooku
    `operations/playbooks/auction-insights-skill.md`.

    Prahy sú pracovné, nie od Googlu (konštanty nižšie):
      - zmena miery prekrytia alebo podielu víťazných zobrazení od 5 percentuálnych bodov,
      - nový alebo zmiznutý konkurent sa hlási od prekrytia 10 %,
      - hlavný konkurent = prekrytie od 20 %,
      - export starší ako 45 dní: vyžiadať nový.

    Skript LEN ČÍTA súbory a zapisuje históriu. Do účtu nesiaha a API nevolá.

NASTAVENIE (export z rozhrania)
    1. Google Ads → Kampane → vyber kampane (alebo celý účet) → Štatistiky aukcií (Auction insights).
    2. Obdobie: celé týždne alebo mesiac, zakaždým rovnako dlhé. Bez segmentácie (deň, týždeň, zariadenie).
    3. Stiahni CSV a ulož ako `clients/<klient>/inputs/YYYY-MM-DD_auction-insights-<rozsah>.csv`.
       Rozsah pomenuje, čo export pokrýva, a porovnáva sa len rovnaký s rovnakým: `shopping`, `search`,
       `search-brand`, `pmax`… Shopping a Search exportuj zvlášť, majú iné stĺpce aj iných konkurentov.

POUŽITIE
    python3 scripts/auction_insights.py --client svetloshop                 # načíta nové exporty, porovná každý rozsah
    python3 scripts/auction_insights.py --client svetloshop --scope shopping
    python3 scripts/auction_insights.py --client svetloshop --list          # uložené obdobia
    python3 scripts/auction_insights.py --client svetloshop --trend         # všetky obdobia vedľa seba
    python3 scripts/auction_insights.py --client svetloshop --file cesta.csv --scope search --from 2026-10-01 --to 2026-10-31

OBMEDZENIA
    - Hodnoty „< 10 %“ Google nezverejňuje presne; zmena podielu zobrazení sa pri nich neráta.
    - Konkurent, ktorý z exportu zmizol, mohol len klesnúť pod prah zobrazenia Googlu. Neznamená to, že prestal inzerovať.
    - Shopping uvádza názov obchodu, Search doménu. Názvy sa párujú presne (bez ohľadu na veľkosť písmen); premenovaný
      obchod vyjde ako zmiznutý a nový zároveň.
    - Obdobia rôznej dĺžky alebo s inou zostavou kampaní sa porovnávajú zle; skript upozorní len na dĺžku a prekryv.
    - Segmentovaný export (ten istý konkurent vo viacerých riadkoch) skript odmietne.
    - Obdobie číta z hlavičky exportu (slovensky, anglicky, číselne); keď ho nenájde, zadaj `--from` a `--to`.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import io
import re
import sys
import unicodedata
from datetime import date
from statistics import median
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HISTORY_DIR = ROOT / "operations" / "auction-insights"

CHANGE_PP = 5.0          # zmena prekrytia, víťazných zobrazení, pozície nad nami a nášho podielu (percentuálne body)
NEW_MIN_OVERLAP = 10.0   # nový alebo zmiznutý konkurent sa hlási od tohto prekrytia
MAIN_OVERLAP = 20.0      # hlavný konkurent
STALE_DAYS = 45          # starší export: vyžiadať nový
LENGTH_TOLERANCE = 0.25  # o koľko sa môže líšiť dĺžka období
MIN_FOR_MEDIAN = 5       # od koľkých spoločných konkurentov sa víťazné zobrazenia hodnotia oproti mediánu zmeny
TREND_MIN_OVERLAP = 10.0 # do tabuľky trendu ide konkurent, ktorý mal aspoň raz takéto prekrytie

FIELDS = ["od", "do", "rozsah", "nazov", "nas", "podiel_zobrazeni", "miera_prekrytia", "podiel_vitaznych",
          "pozicia_nad", "navrchu", "abs_navrchu", "subor"]
METRICS = {"is": "podiel_zobrazeni", "overlap": "miera_prekrytia", "outrank": "podiel_vitaznych",
           "above": "pozicia_nad", "top": "navrchu", "abs_top": "abs_navrchu"}
OWN_NAMES = {"vy", "you"}
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "maj": 5, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9,
          "okt": 10, "oct": 10, "nov": 11, "dec": 12}


# ---------- čisté výpočty ----------

def plain(text: str) -> str:
    """Malé písmená bez diakritiky a nadbytočných medzier."""
    text = unicodedata.normalize("NFKD", text.replace("\xa0", " "))
    return " ".join("".join(ch for ch in text if not unicodedata.combining(ch)).lower().split())


def decode(raw: bytes) -> str:
    """Export býva v UTF-8 alebo UTF-16 (oddelený tabulátormi)."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    if b"\x00" in raw[:200]:
        return raw.decode("utf-16-le")
    return raw.decode("utf-8-sig")


def parse_value(cell: str):
    """Percento ako číslo, „< 10 %“ ako text '<10', prázdne a „--“ ako None."""
    text = cell.replace("\xa0", "").replace(" ", "").replace("%", "").strip()
    if text in ("", "--", "-", "–"):
        return None
    if text[0] in "<>":
        return text[0] + text[1:].replace(",", ".")
    try:
        return float(text.replace(",", "."))
    except ValueError:
        return None


def parse_period(line: str):
    """Obdobie z hlavičky exportu: „15. októbra 2026 - 13. novembra 2026“, „Oct 15, 2026 - Nov 13, 2026“, „15. 10. 2026 – 13. 11. 2026“."""
    text = plain(line)
    found = []
    for d, m, y in re.findall(r"(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})", text):
        found.append((int(y), int(m), int(d)))
    if len(found) < 2:
        found = [(int(y), MONTHS[m[:3]], int(d)) for d, m, y in re.findall(r"(\d{1,2})\.?\s+([a-z]{3,})\s+(\d{4})", text)
                 if m[:3] in MONTHS]
    if len(found) < 2:
        found = [(int(y), MONTHS[m[:3]], int(d)) for m, d, y in re.findall(r"([a-z]{3,})\s+(\d{1,2}),\s*(\d{4})", text)
                 if m[:3] in MONTHS]
    if len(found) != 2:
        return None
    try:
        start, end = date(*found[0]), date(*found[1])
    except ValueError:
        return None
    return (start, end) if start <= end else None


def column_metric(header: str):
    """Ktorú metriku stĺpec nesie (slovenské aj anglické rozhranie). Poradie podmienok je dôležité."""
    h = plain(header)
    if "vitazn" in h or "outranking" in h:
        return "outrank"
    if "abs" in h and ("top" in h or "navrchu" in h or "hornej" in h or "najvyss" in h):
        return "abs_top"
    if "top of page" in h or "navrchu" in h or "hornej" in h:
        return "top"
    if "prekryt" in h or "overlap" in h:
        return "overlap"
    if "position above" in h or "pozicie nad" in h or "pozicia nad" in h:
        return "above"
    if "podiel zobrazeni" in h or "impression share" in h:
        return "is"
    return None


def read_export(text: str):
    """Vráti (obdobie alebo None, riadky, neznáme stĺpce). Riadok: nazov, nas a metriky podľa METRICS."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    period, header_at = None, None
    for i, ln in enumerate(lines):
        delim = "\t" if "\t" in ln else ","
        cells = next(csv.reader([ln], delimiter=delim))
        if len(cells) >= 2 and any(column_metric(c) == "is" for c in cells[1:]):
            header_at = i
            break
        period = period or parse_period(ln)
    if header_at is None:
        raise ValueError("V súbore nie je hlavička so stĺpcom podielu zobrazení; je to export Štatistík aukcií?")
    delim = "\t" if "\t" in lines[header_at] else ","
    table = list(csv.reader(io.StringIO("\n".join(lines[header_at:])), delimiter=delim))
    header = table[0]
    mapping = {i: column_metric(h) for i, h in enumerate(header) if i > 0}
    unknown = [header[i] for i, m in mapping.items() if m is None]
    rows, seen = [], set()
    for cells in table[1:]:
        name = cells[0].strip()
        if not name:
            continue
        key = name.casefold()
        if key in seen:
            raise ValueError(f"„{name}“ je v exporte viackrát: export je segmentovaný, stiahni ho bez segmentácie.")
        seen.add(key)
        row = {"nazov": name, "nas": plain(name) in OWN_NAMES}
        row.update({m: None for m in METRICS})
        for i, metric in mapping.items():
            if metric and i < len(cells):
                row[metric] = parse_value(cells[i])
        rows.append(row)
    return period, rows, unknown


def scope_from_filename(name: str) -> str:
    """`2026-11-16_auction-insights-shopping.csv` → `shopping`; bez prípony rozsahu `ucet`."""
    m = re.search(r"auction-insights[-_]?([a-z0-9-]*)", name.lower())
    return (m.group(1).strip("-") if m else "") or "ucet"


def number(value):
    return value if isinstance(value, float) else None


def delta(cur, prev):
    """Rozdiel v percentuálnych bodoch; None, keď jedna z hodnôt nie je presné číslo."""
    a, b = number(cur), number(prev)
    return None if a is None or b is None else round(a - b, 2)


def compare(prev: list[dict], cur: list[dict]) -> dict:
    """Porovnanie dvoch období toho istého rozsahu. Konkurenti sa párujú podľa názvu."""
    p = {r["nazov"].casefold(): r for r in prev if not r["nas"]}
    c = {r["nazov"].casefold(): r for r in cur if not r["nas"]}
    own_prev = next((r for r in prev if r["nas"]), None)
    own_cur = next((r for r in cur if r["nas"]), None)
    both = [{"nazov": c[k]["nazov"], "cur": c[k], "prev": p[k],
             "d_overlap": delta(c[k]["overlap"], p[k]["overlap"]),
             "d_outrank": delta(c[k]["outrank"], p[k]["outrank"]),
             "d_above": delta(c[k]["above"], p[k]["above"])} for k in c if k in p]
    # Náš podiel víťazných zobrazení rastie voči všetkým naraz, keď rastie náš podiel zobrazení (ráta aj zobrazenia
    # bez konkurenta). Silu konkurenta preto ukazuje odchýlka od mediánu zmeny, nie zmena sama.
    shifts = [r["d_outrank"] for r in both if r["d_outrank"] is not None]
    base = round(median(shifts), 2) if len(shifts) >= MIN_FOR_MEDIAN else 0.0
    for r in both:
        r["d_outrank_rel"] = None if r["d_outrank"] is None else round(r["d_outrank"] - base, 2)
    return {"outrank_base": base, "own_cur": own_cur, "own_prev": own_prev,
            "d_own_is": delta(own_cur["is"], own_prev["is"]) if own_cur and own_prev else None,
            "both": both,
            "new": [c[k] for k in c if k not in p],
            "gone": [p[k] for k in p if k not in c]}


def findings(cmp: dict) -> list[str]:
    """Nálezy nad prahmi, zoradené podľa dnešného prekrytia."""
    out = []
    if cmp["d_own_is"] is not None and abs(cmp["d_own_is"]) >= CHANGE_PP:
        out.append(f"Náš podiel zobrazení {fmt(cmp['own_prev']['is'])} → {fmt(cmp['own_cur']['is'])} "
                   f"({signed(cmp['d_own_is'])}).")
    for r in sorted(cmp["both"], key=lambda r: -(number(r["cur"]["overlap"]) or 0)):
        stronger = []
        if r["d_outrank_rel"] is not None and r["d_outrank_rel"] <= -CHANGE_PP:
            text = f"náš podiel víťazných zobrazení {fmt(r['prev']['outrank'])} → {fmt(r['cur']['outrank'])}"
            if cmp["outrank_base"]:
                text += f" ({signed(r['d_outrank_rel'])} oproti zmene u ostatných)"
            stronger.append(text)
        if r["d_above"] is not None and r["d_above"] >= CHANGE_PP:
            stronger.append(f"pozícia nad nami {fmt(r['prev']['above'])} → {fmt(r['cur']['above'])}")
        more = r["d_overlap"] is not None and r["d_overlap"] >= CHANGE_PP
        overlap = f"prekrytie {fmt(r['prev']['overlap'])} → {fmt(r['cur']['overlap'])}"
        if stronger:
            out.append(f"{r['nazov']} zosilnel: {', '.join(stronger + ([overlap] if more else []))}.")
        elif more:
            out.append(f"{r['nazov']} je v našich aukciách častejšie: {overlap}.")
    for r in sorted(cmp["new"], key=lambda r: -(number(r["overlap"]) or 0)):
        if (number(r["overlap"]) or 0) >= NEW_MIN_OVERLAP:
            out.append(f"Nový konkurent {r['nazov']}: prekrytie {fmt(r['overlap'])}, "
                       f"náš podiel víťazných zobrazení {fmt(r['outrank'])}.")
    for r in sorted(cmp["gone"], key=lambda r: -(number(r["overlap"]) or 0)):
        if (number(r["overlap"]) or 0) >= NEW_MIN_OVERLAP:
            out.append(f"{r['nazov']} v exporte už nie je (predtým prekrytie {fmt(r['overlap'])}).")
    return out


def period_warnings(prev: tuple[date, date], cur: tuple[date, date]) -> list[str]:
    """Kedy sa obdobia porovnávajú zle: prekryv a rozdielna dĺžka."""
    out = []
    if prev[1] >= cur[0]:
        out.append("Obdobia sa prekrývajú, zmeny vyjdú menšie než v skutočnosti.")
    len_prev, len_cur = (prev[1] - prev[0]).days + 1, (cur[1] - cur[0]).days + 1
    if abs(len_prev - len_cur) / max(len_prev, len_cur) > LENGTH_TOLERANCE:
        out.append(f"Obdobia sú rôzne dlhé ({len_prev} a {len_cur} dní); v dlhšom sa objaví viac malých konkurentov.")
    return out


def pick_previous(periods: list[tuple[date, date]], cur: tuple[date, date]):
    """Predchádzajúce obdobie: najnovšie, ktoré sa skončilo pred začiatkom aktuálneho; inak najnovšie so skorším začiatkom."""
    before = [p for p in periods if p[1] < cur[0]]
    earlier = [p for p in periods if p[0] < cur[0]]
    return max(before or earlier, default=None)


# ---------- formát ----------

def fmt(value) -> str:
    if value is None:
        return "–"
    if isinstance(value, str):
        return f"{value[0]} {value[1:]} %"
    return f"{value:.1f} %".replace(".", ",")


def signed(value) -> str:
    if value is None:
        return "–"
    return f"{value:+.1f} p. b.".replace(".", ",", 1).replace("-", "−")


def sk_date(d: date) -> str:
    return f"{d.day}. {d.month}. {d.year}"


# ---------- história ----------

def stored(value) -> str:
    return "" if value is None else (value if isinstance(value, str) else f"{value:g}")


def load_history(client: str) -> list[dict]:
    path = HISTORY_DIR / f"{client}.csv"
    if not path.exists():
        return []
    rows = []
    with path.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            row = {"od": date.fromisoformat(r["od"]), "do": date.fromisoformat(r["do"]), "rozsah": r["rozsah"],
                   "nazov": r["nazov"], "nas": r["nas"] == "1", "subor": r["subor"]}
            for metric, column in METRICS.items():
                row[metric] = parse_value(r[column])
            rows.append(row)
    return rows


def save_history(client: str, rows: list[dict]) -> None:
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda r: (r["rozsah"], r["od"], r["do"], not r["nas"], r["nazov"].casefold()))
    with (HISTORY_DIR / f"{client}.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        for r in rows:
            out = {"od": r["od"].isoformat(), "do": r["do"].isoformat(), "rozsah": r["rozsah"], "nazov": r["nazov"],
                   "nas": "1" if r["nas"] else "0", "subor": r["subor"]}
            out.update({column: stored(r[metric]) for metric, column in METRICS.items()})
            w.writerow(out)


def merge(history: list[dict], period: tuple[date, date], scope: str, rows: list[dict], source: str) -> list[dict]:
    """Nahradí riadky toho istého obdobia a rozsahu (opakovaný import nič nezdvojí)."""
    kept = [r for r in history if not (r["od"] == period[0] and r["do"] == period[1] and r["rozsah"] == scope)]
    return kept + [dict(r, od=period[0], do=period[1], rozsah=scope, subor=source) for r in rows]


def import_file(history, path: Path, scope, forced_period):
    """Načíta jeden export do histórie. Vráti (história, správa)."""
    period, rows, unknown = read_export(decode(path.read_bytes()))
    period = forced_period or period
    if not period:
        raise ValueError("obdobie sa z hlavičky nepodarilo prečítať, zadaj --from a --to")
    scope = scope or scope_from_filename(path.name)
    note = f"{path.name}: {scope}, {sk_date(period[0])} – {sk_date(period[1])}, {sum(not r['nas'] for r in rows)} konkurentov"
    if unknown:
        note += f"; neznáme stĺpce vynechané: {', '.join(unknown)}"
    return merge(history, period, scope, rows, path.name), note


# ---------- výstup ----------

def table(rows: list[dict], cmp: dict | None) -> list[str]:
    """Tabuľka konkurentov podľa prekrytia; stĺpce Searchu len keď ich export má."""
    extra = [(m, label) for m, label in (("above", "Pozícia nad nami"), ("top", "Navrchu stránky"),
                                         ("abs_top", "Absolútne navrchu")) if any(r[m] is not None for r in rows)]
    changes = {r["nazov"].casefold(): r for r in cmp["both"]} if cmp else {}
    new = {r["nazov"].casefold() for r in cmp["new"]} if cmp else set()
    head = ["Konkurent", "Podiel zobrazení", "Prekrytie"] + (["Zmena"] if cmp else []) + ["Naše víťazné zobrazenia"] \
        + (["Zmena"] if cmp else []) + [label for _, label in extra]
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in sorted((r for r in rows if not r["nas"]), key=lambda r: -(number(r["overlap"]) or 0)):
        key = r["nazov"].casefold()
        ch = changes.get(key)
        mark = "nový" if key in new else None
        cells = [r["nazov"], fmt(r["is"]), fmt(r["overlap"])]
        if cmp:
            cells.append(mark or signed(ch["d_overlap"] if ch else None))
        cells.append(fmt(r["outrank"]))
        if cmp:
            cells.append(mark or signed(ch["d_outrank"] if ch else None))
        cells += [fmt(r[m]) for m, _ in extra]
        out.append("| " + " | ".join(cells) + " |")
    return out


def report(client: str, scope: str, history: list[dict], today: date) -> list[str]:
    rows = [r for r in history if r["rozsah"] == scope]
    periods = sorted({(r["od"], r["do"]) for r in rows})
    cur = max(periods, key=lambda p: (p[1], p[0]))
    prev = pick_previous(periods, cur)
    cur_rows = [r for r in rows if (r["od"], r["do"]) == cur]
    prev_rows = [r for r in rows if (r["od"], r["do"]) == prev] if prev else []
    cmp = compare(prev_rows, cur_rows) if prev else None
    own = next((r for r in cur_rows if r["nas"]), None)

    out = [f"## Štatistiky aukcií: {client}, {scope}", "",
           f"- Obdobie: {sk_date(cur[0])} – {sk_date(cur[1])}"
           + (f", porovnané s {sk_date(prev[0])} – {sk_date(prev[1])}" if prev else "")]
    if own:
        out.append(f"- Náš podiel zobrazení: {fmt(own['is'])}"
                   + (f" ({signed(cmp['d_own_is'])})" if cmp and cmp["d_own_is"] is not None else ""))
    count = sum(not r["nas"] for r in cur_rows)
    out.append(f"- Konkurentov v exporte: {count}"
               + (f" (predtým {sum(not r['nas'] for r in prev_rows)})" if prev else ""))
    main = [r for r in cur_rows if not r["nas"] and (number(r["overlap"]) or 0) >= MAIN_OVERLAP]
    out.append("- Hlavní konkurenti (prekrytie od {:.0f} %): ".format(MAIN_OVERLAP)
               + (", ".join(f"{r['nazov']} {fmt(r['overlap'])}"
                            for r in sorted(main, key=lambda r: -r["overlap"])) or "žiadny"))
    age = (today - cur[1]).days
    if age > STALE_DAYS:
        out.append(f"- ⚠️ Export je starý {age} dní: vyžiadaj nový za rovnako dlhé obdobie.")
    out.append("")

    if cmp:
        out.append("### Nálezy")
        out += [f"- ⚠️ {w}" for w in period_warnings(prev, cur)]
        found = findings(cmp)
        if cmp["outrank_base"]:
            out.append(f"- Náš podiel víťazných zobrazení sa voči konkurentom pohol spolu o {signed(cmp['outrank_base'])} "
                       f"(medián). Hýbe sa s naším podielom zobrazení, preto sa konkurenti hodnotia oproti tomuto mediánu.")
        out += [f"- {f}" for f in found] or [f"- Bez zmeny nad prahom {CHANGE_PP:.0f} percentuálnych bodov."]
        small_new = [r["nazov"] for r in cmp["new"] if (number(r["overlap"]) or 0) < NEW_MIN_OVERLAP]
        small_gone = [r["nazov"] for r in cmp["gone"] if (number(r["overlap"]) or 0) < NEW_MIN_OVERLAP]
        if small_new:
            out.append(f"- Noví pod {NEW_MIN_OVERLAP:.0f} % prekrytia: {', '.join(small_new)}.")
        if small_gone:
            out.append(f"- Zmizli (boli pod {NEW_MIN_OVERLAP:.0f} % prekrytia): {', '.join(small_gone)}.")
    else:
        out += ["### Nálezy", "- Prvé obdobie tohto rozsahu, nie je s čím porovnať. Ďalší export za rovnako dlhé "
                              "obdobie ukáže, kto pribudol a kto zosilnel."]
    out += ["", "### Konkurenti podľa prekrytia"] + table(cur_rows, cmp) + [
        "",
        "Prekrytie: ako často sa konkurent zobrazil v tej istej aukcii ako my. Naše víťazné zobrazenia: ako často "
        "sme boli nad ním alebo sme sa zobrazili bez neho; pokles znamená, že zosilnel. Hodnoty „< 10 %“ Google "
        "nezverejňuje presne. Kto z exportu zmizol, mohol len klesnúť pod prah zobrazenia."]
    return out


def trend(client: str, scope: str, history: list[dict]) -> list[str]:
    """Prekrytie a náš podiel víťazných zobrazení po obdobiach; konkurenti, ktorí mali aspoň raz prekrytie nad prahom."""
    rows = [r for r in history if r["rozsah"] == scope]
    periods = sorted({(r["od"], r["do"]) for r in rows})
    by = {(r["od"], r["do"], r["nazov"].casefold()): r for r in rows}
    names = {}
    for r in rows:
        if not r["nas"] and (number(r["overlap"]) or 0) >= TREND_MIN_OVERLAP:
            names.setdefault(r["nazov"].casefold(), r["nazov"])
    last = periods[-1]
    order = sorted(names, key=lambda k: -(number((by.get((*last, k)) or {}).get("overlap")) or 0))
    head = ["Konkurent"] + [f"{p[0].day}. {p[0].month}. {p[0].year} – {p[1].day}. {p[1].month}." for p in periods]
    out = [f"## Štatistiky aukcií, trend: {client}, {scope}", "",
           f"Prekrytie / náš podiel víťazných zobrazení. Konkurenti s prekrytím aspoň {TREND_MIN_OVERLAP:.0f} % "
           f"v niektorom období; „–“ = v exporte nebol.", "",
           "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    own = [next((r for r in rows if r["nas"] and (r["od"], r["do"]) == p), None) for p in periods]
    out.append("| **Náš podiel zobrazení** | " + " | ".join(fmt(o["is"]) if o else "–" for o in own) + " |")
    out.append("| Konkurentov v exporte | " + " | ".join(
        str(sum(not r["nas"] and (r["od"], r["do"]) == p for r in rows)) for p in periods) + " |")
    for k in order:
        cells = []
        for p in periods:
            r = by.get((*p, k))
            cells.append(f"{fmt(r['overlap'])} / {fmt(r['outrank'])}" if r else "–")
        out.append(f"| {names[k]} | " + " | ".join(cells) + " |")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Štatistiky aukcií: história exportov z rozhrania a porovnanie období.")
    ap.add_argument("--client", required=True, help="priečinok klienta v clients/")
    ap.add_argument("--scope", help="rozsah exportu (shopping, search, search-brand…); inak z názvu súboru")
    ap.add_argument("--file", help="jeden export mimo inputs/")
    ap.add_argument("--from", dest="start", help="začiatok obdobia YYYY-MM-DD, keď ho hlavička exportu nemá")
    ap.add_argument("--to", dest="end", help="koniec obdobia YYYY-MM-DD")
    ap.add_argument("--list", action="store_true", help="vypíš uložené obdobia a skonči")
    ap.add_argument("--trend", action="store_true", help="tabuľka všetkých uložených období namiesto porovnania dvoch")
    ap.add_argument("--no-import", action="store_true", help="nečítaj inputs/, použi len uloženú históriu")
    args = ap.parse_args()

    client_dir = ROOT / "clients" / args.client
    if not client_dir.is_dir():
        print(f"Priečinok clients/{args.client} neexistuje.", file=sys.stderr)
        return 1
    if bool(args.start) != bool(args.end):
        print("--from a --to zadaj spolu.", file=sys.stderr)
        return 1
    forced = (date.fromisoformat(args.start), date.fromisoformat(args.end)) if args.start else None
    if forced and not args.file:
        print("--from a --to platia len s --file (jeden export).", file=sys.stderr)
        return 1

    history = load_history(args.client)
    before = [tuple(sorted((k, str(v)) for k, v in r.items())) for r in history]
    if not args.no_import:
        files = [Path(args.file)] if args.file else sorted((client_dir / "inputs").glob("*auction-insights*.csv"))
        failed = False
        for path in files:
            try:
                history, note = import_file(history, path, args.scope if args.file else None, forced)
                print(f"Načítané: {note}", file=sys.stderr)
            except (ValueError, OSError, UnicodeError) as e:
                failed = True
                print(f"NENAČÍTANÉ {path.name}: {e}", file=sys.stderr)
        after = [tuple(sorted((k, str(v)) for k, v in r.items())) for r in history]
        if sorted(after) != sorted(before):
            save_history(args.client, history)
            print(f"História uložená: operations/auction-insights/{args.client}.csv (commitni ju s prácou).", file=sys.stderr)
        if failed and not history:
            return 1

    if not history:
        print(f"Klient {args.client} nemá žiadny export Štatistík aukcií. Postup exportu je v hlavičke skriptu "
              f"(NASTAVENIE); súbor patrí do clients/{args.client}/inputs/YYYY-MM-DD_auction-insights-<rozsah>.csv.")
        return 0

    scopes = sorted({r["rozsah"] for r in history})
    if args.list:
        for s in scopes:
            for od, do in sorted({(r["od"], r["do"]) for r in history if r["rozsah"] == s}):
                print(f"{s}: {sk_date(od)} – {sk_date(do)}")
        return 0
    if args.scope:
        if args.scope not in scopes:
            print(f"Rozsah „{args.scope}“ v histórii nie je. Uložené: {', '.join(scopes)}.", file=sys.stderr)
            return 1
        scopes = [args.scope]
    for i, s in enumerate(scopes):
        if i:
            print()
        print("\n".join(trend(args.client, s, history) if args.trend
                        else report(args.client, s, history, date.today())))
    return 0


if __name__ == "__main__":
    sys.exit(main())

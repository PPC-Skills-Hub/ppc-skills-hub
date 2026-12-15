#!/usr/bin/env python3
"""
História zmien z exportu rozhrania Google Ads (prevzatý účet, audit pred nástupom)
==================================================================================

ÚČEL
    API (`change_event`) aj náš archív zmien (`operations/change-archive/`) siahajú krátko: change_event 30 dní, archív
    od dňa, keď účet sledujeme. Pri prevzatom účte (ppc-audit, krok 0b) a pri audite pre nového klienta
    preto nevidíme, čo s účtom robil predchodca. Rozhranie Google Ads drží históriu zmien 2 roky a dá sa stiahnuť ako
    CSV (Nástroje → História zmien → Stiahnuť). Tento skript ten súbor prečíta a postaví vedľa výkonu z API:

      1. SÚBOR: obdobie, zmeny podľa typu a autora, nerozpoznané riadky, kampane bez zhody v účte.
      2. ZMENY CIEĽA (tROAS/tCPA): koľko, o koľko (do 5 %, 5–20 %, nad 20 %), návraty na pôvodnú hodnotu do 14 dní,
         zmeny skôr, než stratégia dobehla učenie (do 14 dní od predošlej). Pri každej zmene útrata a ROAS/CPA kampane
         14 dní pred a po oproti zvyšku účtu. Cieľ oproti skutočnému ROAS/CPA po mesiacoch. Odpovedá na otázku
         „zhoršili zmeny cieľa výkon?“ (často nie: zmeny boli malé, vrátené, alebo s výkonom nesúvisia).
      3. ROZPOČET A ÚTRATA: pri každej zmene rozpočtu útrata 14 dní pred a po, čerpanie pred zmenou a odozva
         (zmena útraty ÷ zmena rozpočtu). Kampaň, ktorej útrata rastie s každým zvýšením a pred ním míňa celý rozpočet,
         „kopíruje rozpočet“: rozpočet ju brzdí. Po mesiacoch rozpočet, útrata, čerpanie, strata zobrazení pre rozpočet
         podľa Googlu a ROAS/CPA: brzdil rozpočet kampaň, ktorá plnila cieľ?
      4. KONVERZNÉ AKCIE A CIELE: zmeny v čase (porovnateľnosť výkonu medzi obdobiami).
      5. ÚČET PO MESIACOCH: hraničný ROAS/CPA (časť 4c `budget_advisor.py`).

FORMÁT SÚBORU
    Google formát exportu histórie zmien nezverejňuje (pomocník popisuje len 2-ročnú históriu a stiahnutie). Overený
    tvar slovenského rozhrania: dva úvodné riadky (názov, obdobie), hlavička „Dátum a čas, Používateľ, Kampaň,
    Reklamná skupina, Zmeny“, dátum „28. 11. 2026, 12:17:26“, riadky od najnovšieho, stĺpec Kampaň s dnešným názvom
    kampane. V bunke Zmeny je hlavička („Položka Rozpočet bola zmenená“, „Bola zvýšená suma 1 rozpočtu“) a pod ňou
    odsadené riadky s hodnotami („…: stĺpec Výška rozpočtu sa zmenil z hodnoty 25 000 HUF na hodnotu 30 000 HUF“,
    „Položka Cieľová návratnosť výdavkov na inzerciu sa zmenila z hodnoty 450% na hodnotu 460%“), medzi číslom a menou
    pevná medzera. Premenovanie nesie starý názov („HU | SHO | tROAS 460% | …“), preto sa ráta zvlášť. Pre iné jazyky
    a tvary je skript tolerantný: UTF-8 aj UTF-16, čiarka, bodkočiarka aj tabulátor, úvodné riadky pred
    hlavičkou, hlavička po anglicky, slovensky aj česky, dátum ISO, „15. 12. 2026“, „Dec 15, 2026“ aj „15. dec 2026“,
    hodnoty „from X to Y“, „z X na Y“ aj „X → Y“, viac zmien v jednej bunke (po riadkoch). Čo nespozná, vypíše
    v časti 1. **Pred prvým použitím na novom exporte spusti `--inspect`** (bez API) a over, že typy zmien a hodnoty
    sedia; nerozpoznaný tvar doplň do vzorov nižšie (CATEGORY_WORDS, VALUE_PATTERNS) s testom.

POUŽITIE
    python3 scripts/change_history.py --file clients/notebookbazar/inputs/2026-12-15_change-history.csv --inspect
    python3 scripts/change_history.py --client notebookbazar --file clients/notebookbazar/inputs/2026-12-15_change-history.csv
    python3 scripts/change_history.py --customer-id 1234567890 --login-customer-id 1234567890 \\
        --file clients/pekarex/inputs/2026-12-15_change-history.csv --metric value --margin 40

    --file               export histórie zmien z rozhrania (povinné; ulož do clients/<klient>/inputs/)
    --inspect            len rozbor súboru, bez API
    --client             klient z operations/daily-check-config.json, alebo
    --customer-id        účet mimo konfigurácie (prevzatý, pred nástupom) a --login-customer-id (MCC, default hlavné MCC)
    --metric             auto | value | conv (ako v change_impact.py)
    --margin, --value-vat  marža a DPH v hodnote (zisk po reklame, bod zvratu), inak z konfigurácie účtu
    --date-order         mdy | dmy pre dátum s lomkami (default mdy, ako anglické rozhranie)
    --json               uložiť výsledok aj strojovo

AKO ČÍTAŤ VÝSTUP
    - Pred/po je jednoduché porovnanie 14 dní, nie `change_impact.py` (bez pásma bežného kolísania). „Zvyšok účtu“
      odčíta sezónu a trh len zhruba. Okno, ktoré zasahuje ďalšiu zmenu cieľa tej istej kampane, je označené.
    - Odozva rozpočtu okolo 1 = útrata sa pohla presne o toľko ako rozpočet: rozpočet je to, čo kampaň brzdí.
      Okolo 0 = rozpočet nebol obmedzením, zmena nemala čo spôsobiť.
    - Cieľ po mesiacoch je vážený dňami; pri zmene v mesiaci je v bunke aj rozpätie.
    - Hodnoty pred prvou zmenou v súbore skript berie z „pred“ hodnoty prvej zmeny; rozpočet kampane bez zmeny
      v súbore z dnešného nastavenia (označené).

OBMEDZENIA
    - Kampane sa párujú podľa názvu. Slovenský export uvádza dnešný názov aj pri starších zmenách; kampaň, ktorú
      v účte nenájde (odstránená, iný tvar exportu), vypíše ako kampaň bez zhody.
    - Zmena rozpočtu so súbežnou zmenou cieľa, stratégie či stavu v oknách pred a po sa do záveru „útrata kopíruje
      rozpočet“ neráta (stĺpec „Súbežne v kampani“).
    - Zdieľané rozpočty a ciele portfólií nemajú v riadku kampaň: skript ich vymenuje, k výkonu ich nepriradí.
    - Strata zobrazení pre rozpočet je len pri vyhľadávaní, Shoppingu a PMax (Display, video a Demand Gen nie).
    - Skript LEN ČÍTA súbor aj účet a nerobí odporúčania.
"""

from __future__ import annotations
import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import io
import json
import os
import re
import statistics
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "operations" / "daily-check-config.json"

WINDOW = 14                     # dni pred a po zmene (deň zmeny sa nepočíta)
LEARNING_DAYS = 14              # ďalšia zmena cieľa skôr = stratégia nedobehla učenie (bidding playbook, ČAKAŤ 14 dní)
REVERT_DAYS = 14                # návrat na pôvodnú hodnotu do tohto počtu dní
REVERT_TOLERANCE = 0.02         # „pôvodná hodnota“ = do 2 % od hodnoty pred predošlou zmenou
STEP_BUCKETS = (0.05, 0.20)     # do 5 %, 5–20 %, nad 20 % (krok cieľa 5–10 % podľa playbooku, poistka zápisov 20 %)
FULL_SPEND = 0.95               # čerpanie, od ktorého kampaň míňa celý rozpočet (PMax pravidlo v budget_advisor.py)
BUNDLE_DAYS = 6                 # zmeny tej istej páky najviac 6 dní od seba = jeden balík (ako change_impact.py)
TRACKS_BUDGET = 0.7             # pracovný prah: odozva útraty na rozpočet od 0,7 = útrata ide s rozpočtom
MIN_MATURE = 0.9                # okno po zmene s menej dobehnutými konverziami je predbežné

# ---------------------------------------------------------------------------------------------------------------
# Rozbor súboru (bez API)
# ---------------------------------------------------------------------------------------------------------------


def plain(text: str) -> str:
    """Malé písmená bez diakritiky a nadbytočných medzier (na porovnávanie hlavičiek a slov)."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", text.replace("\u00a0", " ")).strip().lower()


# Hlavičky stĺpcov (bez diakritiky, malými). Poradie rozhoduje pri dvojznačnosti: prvý stĺpec, ktorý sedí.
COLUMN_WORDS = {
    "date": ("date & time", "date and time", "datum a cas", "date", "datum", "cas zmeny", "time"),
    "user": ("user", "pouzivatel", "uzivatel", "changed by", "zmenil"),
    "campaign": ("campaign", "kampan"),
    "ad_group": ("ad group", "reklamna skupina", "reklamni sestava", "sestava"),
    "changes": ("changes", "change", "zmeny", "zmena", "popis zmeny"),
    "item": ("item", "changed item", "type", "polozka", "typ", "uroven"),
    "tool": ("tool", "nastroj", "client", "rozhranie", "rozhrani"),
}

# Typ zmeny podľa slov v texte zmeny (bez diakritiky). Poradie: prvý typ, ktorého slovo sa v texte nájde. Slovo sa
# hľadá od začiatku slova, takže kmeň chytí aj iné pády („rozpoct“ = rozpočtu, rozpočtom). Premenovanie je prvé:
# starý názov kampane či rozpočtu („HU | SHO | tROAS 460% | …“) by inak vyzeral ako zmena cieľa.
CATEGORY_WORDS = (
    ("nazov", ("zmenila nazov", "zmenil nazov", "nazov rozpoctu", "nazov kampane", "name changed", "renamed",
               "changed name", "zmenila jmeno", "nazev")),
    ("konverzie", ("conversion", "konverz", "primary action", "primarna akcia", "primarni akce", "conversion goal",
                   "ciele uctu", "ciele kampane", "account goals", "campaign goals", "cile uctu")),
    ("strategia", ("bid strategy", "bidding strategy", "bid strategy type", "strategi", "nabidkova strategie")),
    ("troas", ("target roas", "troas", "cielova navratnost", "cielovu navratnost", "cilova navratnost", "ciel roas",
               "cilova hodnota roas", "target return on ad spend")),
    ("tcpa", ("target cpa", "tcpa", "cielova cpa", "cielova cena za akciu", "cilova cpa", "cilova cena za akci",
              "target cost per action")),
    ("rozpocet", ("budget", "rozpocet", "rozpoct")),
    ("stav", ("status", "stav")),
)
NUMERIC = {"troas", "tcpa", "rozpocet"}

# Hodnota pred a po. Skúšajú sa v tomto poradí; prvý vzor, ktorý sedí, platí.
VALUE_PATTERNS = (
    re.compile(r"\bfrom\s+(?P<before>.+?)\s+to\s+(?P<after>.+?)\s*\.?$", re.I),
    re.compile(r"\bz\s+(?P<before>.+?)\s+na\s+(?P<after>.+?)\s*\.?$", re.I),
    re.compile(r"(?P<before>[^:→>]+?)\s*(?:→|->|=>|>)\s*(?P<after>.+?)\s*\.?$"),
)

STATUS_WORDS = {
    "ENABLED": ("enabled", "active", "aktivna", "aktivne", "aktivni", "povolena", "povolene", "povoleno", "spustena",
                "zapnuta"),
    "PAUSED": ("paused", "pozastavena", "pozastavene", "pozastaveno"),
    "REMOVED": ("removed", "odstranena", "odstranene", "odstraneno"),
}

MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "maj": 5, "kve": 5, "jun": 6, "cvn": 6, "jul": 7,
          "cvc": 7, "aug": 8, "srp": 8, "sep": 9, "zar": 9, "oct": 10, "okt": 10, "rij": 10, "nov": 11, "lis": 11,
          "dec": 12, "pro": 12, "led": 1, "uno": 2, "bre": 3, "dub": 4}


def decode(raw: bytes) -> str:
    """Text súboru: UTF-16 podľa BOM (export „pre Excel“), inak UTF-8, záložne cp1250."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1250")


def sniff_delimiter(lines: list[str]) -> str:
    """Oddeľovač, ktorý sa v prvých riadkoch vyskytuje najčastejšie (tabulátor, bodkočiarka, čiarka)."""
    sample = "\n".join(lines[:30])
    counts = {d: sample.count(d) for d in ("\t", ";", ",")}
    return max(counts, key=counts.get) if any(counts.values()) else ","


def map_columns(header: list[str]) -> dict[str, int]:
    """Stĺpec → index podľa COLUMN_WORDS. Hlavička bez stĺpca dátumu a zmien vráti prázdny slovník."""
    names = [plain(h) for h in header]
    out: dict[str, int] = {}
    for col, words in COLUMN_WORDS.items():
        for word in words:
            hit = next((i for i, n in enumerate(names) if i not in out.values() and (n == word or n.startswith(word))),
                       None)
            if hit is not None:
                out[col] = hit
                break
    return out if {"date", "changes"} <= set(out) else {}


def parse_date(text: str, order: str = "mdy") -> date | None:
    """Dátum zo začiatku bunky (čas sa zahodí). Podporované tvary pozri docstring modulu. Dátum, ktorý v kalendári
    nie je (31. 11.), vráti None ako nečitateľný: riadok skončí v `bad_rows` a ostatné sa spracujú."""
    try:
        return _read_date(plain(text), order)
    except ValueError:
        return None


def _read_date(t: str, order: str) -> date | None:
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if m:
        return date(int(m[1]), int(m[2]), int(m[3]))
    m = re.search(r"(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})", t)
    if m:
        return date(int(m[3]), int(m[2]), int(m[1]))
    m = re.search(r"([a-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})", t)                 # Dec 15, 2026
    if m and m[1][:3] in MONTHS:
        return date(int(m[3]), MONTHS[m[1][:3]], int(m[2]))
    m = re.search(r"(\d{1,2})\.?\s+([a-z]{3,9})\.?,?\s+(\d{4})", t)              # 15. dec 2026, 15 Dec 2026
    if m and m[2][:3] in MONTHS:
        return date(int(m[3]), MONTHS[m[2][:3]], int(m[1]))
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", t)
    if m:
        a, b, y = int(m[1]), int(m[2]), int(m[3])
        if order == "dmy" or a > 12:
            a, b = b, a
        return date(y, a, b)
    return None


def parse_time(text: str) -> int:
    """Čas zmeny v sekundách od polnoci („12:17:26“, „9:00:00 AM“); bez času 0. Treba ho na poradie zmien v jeden deň:
    export ide od najnovšej, takže 20 000 → 15 000 a 15 000 → 18 000 z toho istého dňa by sa inak prehodili."""
    m = re.search(r"(\d{1,2}):(\d{2})(?::(\d{2}))?\s*([ap])?\.?\s*m?\b", plain(text))
    if not m:
        return 0
    h = int(m[1]) % 12 + (12 if m[4] == "p" else 0) if m[4] else int(m[1])
    return h * 3600 + int(m[2]) * 60 + int(m[3] or 0)


def order(c: dict) -> tuple:
    """Kľúč chronologického poradia zmeny: deň, čas, poradie v súbore (pozri read_export)."""
    return c.get("poradie") or (c["den"], 0, 0)


def parse_number(text: str) -> float | None:
    """Prvé číslo v texte: „€50.00“, „50,00 €“, „1 234,56“, „1,234.56“, „400%“. Čiarka s presne tromi číslicami na
    konci je oddeľovač tisícov (EN), inak desatinná čiarka (SK/CZ)."""
    m = re.search(r"-?\d[\d\s\u00a0.,]*", text or "")
    if not m:
        return None
    s = re.sub(r"[\s\u00a0]", "", m.group(0)).rstrip(".,")
    if "," in s and "." in s:
        dec = "," if s.rfind(",") > s.rfind(".") else "."
        s = s.replace("." if dec == "," else ",", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", "") if re.fullmatch(r"-?\d{1,3}(,\d{3})+", s) else s.replace(",", ".")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def status_value(text: str) -> str | None:
    t = plain(text)
    for status, words in STATUS_WORDS.items():
        if any(w in t for w in words):
            return status
    return None


def classify(line: str, context: str = "") -> str:
    """Typ zmeny. Slovo sa hľadá od začiatku slova („stav“ nesmie chytiť „nastavenie“). context = hlavička bunky,
    pod ktorou je riadok odsadený („Položka Kampaň bola zmenená“): stav sa ráta len pri kampani, nie pri reklame,
    slove či podklade."""
    t = plain(line)
    for category, words in CATEGORY_WORDS:
        if any(re.search(r"\b" + re.escape(w), t) for w in words):
            if category == "stav" and context and not re.search(r"\b(kampan|campaign)", plain(context)):
                return "ine"
            return category
    return "ine"


def parse_change(line: str, context: str = "") -> dict:
    """Jedna zmena (jeden riadok textu): {kategoria, pred, po, text, kontext}. Pri číselných typoch pred/po ako čísla
    (tROAS ako podiel: 400 % → 4,0), pri stave ENABLED/PAUSED/REMOVED, inak text. None = hodnotu nevyčítal."""
    category = classify(line, context)
    out = {"kategoria": category, "pred": None, "po": None, "text": line.strip(), "kontext": context.strip()}
    body = line.split(":", 1)[1] if category in NUMERIC and ":" in line and not re.search(r"\d:\d", line) else line
    for pattern in VALUE_PATTERNS:
        m = pattern.search(body)
        if not m:
            continue
        before, after = m["before"], m["after"]
        if category in NUMERIC:
            b, a = parse_number(before), parse_number(after)
            if b is None or a is None:
                continue
            if category == "troas":
                b, a = b / 100, a / 100
            out.update(pred=b, po=a)
        elif category == "stav":
            out.update(pred=status_value(before) or before.strip(), po=status_value(after) or after.strip())
        else:
            out.update(pred=before.strip(), po=after.strip())
        break
    return out


def cell_lines(cell: str) -> list[tuple[str, str]]:
    """Riadky bunky so zmenami ako [(riadok, hlavička)]. Rozhranie píše hlavičku bez odsadenia („Položka Rozpočet
    bola zmenená“, „Bola znížená suma 1 rozpočtu“) a pod ňu odsadené riadky s hodnotami (overené na slovenskom
    exporte 12/2026). Hlavička s odsadenými riadkami sa ako zmena nepočíta, nesie len kontext; hlavička bez nich
    (napr. zmena konverznej akcie) je zmena sama. Bunka bez odsadenia = každý riadok je zmena."""
    out: list[tuple[str, str]] = []
    header, details = None, []

    def flush() -> None:
        if header is None:
            return
        if details:
            out.extend((d, header) for d in details)
        else:
            out.append((header, ""))

    for raw in re.split(r"\r\n|\r|\n", cell or ""):
        if not raw.strip():
            continue
        if raw[:1] in (" ", "\t", "\u00a0"):
            if header is None:
                out.append((raw.strip(), ""))
            else:
                details.append(raw.strip())
        else:
            flush()
            header, details = raw.strip(), []
    flush()
    return out


def read_export(path: Path, date_order: str = "mdy") -> dict:
    """Celý export: {changes: [...], columns, delimiter, header_row, unparsed_rows, problems}.

    Každá zmena: {den, kto, kampan, skupina, polozka, cez, kategoria, pred, po, text}. Bunka so zmenami sa delí po
    riadkoch; každý riadok je samostatná zmena."""
    text = decode(path.read_bytes())
    lines = text.splitlines()
    delimiter = sniff_delimiter(lines)
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    header_row, columns = None, {}
    for i, row in enumerate(rows[:30]):
        columns = map_columns(row)
        if columns:
            header_row = i
            break
    out = {"columns": columns, "delimiter": delimiter, "header_row": header_row, "changes": [], "bad_rows": [],
           "header": rows[header_row] if header_row is not None else []}
    if header_row is None:
        return out

    def get(row: list[str], col: str) -> str:
        i = columns.get(col)
        return row[i].strip() if i is not None and i < len(row) else ""

    for index, row in enumerate(rows[header_row + 1:]):
        if not any(c.strip() for c in row):
            continue
        day = parse_date(get(row, "date"), date_order)
        if day is None:
            if get(row, "date") and not plain(get(row, "date")).startswith(("total", "spolu", "celkem")):
                out["bad_rows"].append(row)
            continue
        secs = parse_time(get(row, "date"))
        for line_no, (line, context) in enumerate(cell_lines(get(row, "changes"))):
            ch = parse_change(line, context)
            ch.update(den=day, kto=get(row, "user"), kampan=get(row, "campaign"), skupina=get(row, "ad_group"),
                      polozka=get(row, "item"), cez=get(row, "tool"), poradie=(day, secs, index, line_no))
            out["changes"].append(ch)
    # Riadky s tým istým časom: v súbore od najnovšieho (overené na slovenskom exporte) je starší ten nižšie.
    ch_all = out["changes"]
    if len(ch_all) > 1 and order(ch_all[0]) > order(ch_all[-1]):
        for c in ch_all:
            d, secs, index, line_no = c["poradie"]
            c["poradie"] = (d, secs, -index, line_no)
    return out


# ---------------------------------------------------------------------------------------------------------------
# Výpočty nad zmenami a dennými dátami (bez API)
# ---------------------------------------------------------------------------------------------------------------


def target_stats(changes: list[dict]) -> dict:
    """Zmeny cieľa jednej kampane (zoradené podľa dňa, s pred/po): počet, kroky po pásmach, medián kroku, návraty
    a zmeny pred koncom učenia."""
    ch = [c for c in sorted(changes, key=order)
          if c["pred"] and c["po"] is not None and abs(c["po"] - c["pred"]) > 1e-9]
    steps = [round(abs(c["po"] / c["pred"] - 1), 6) for c in ch]     # 3,0 → 3,15 je presne 5 %, nie 5,000…1 %
    small, mid = STEP_BUCKETS
    reverts = early = 0
    for prev, cur in zip(ch, ch[1:]):
        gap = (cur["den"] - prev["den"]).days
        if gap < LEARNING_DAYS:
            early += 1
        if gap <= REVERT_DAYS and prev["pred"] and abs(cur["po"] / prev["pred"] - 1) <= REVERT_TOLERANCE:
            reverts += 1
    return {"n": len(ch), "median_step": statistics.median(steps) if steps else None,
            "small": sum(s <= small for s in steps), "mid": sum(small < s <= mid for s in steps),
            "large": sum(s > mid for s in steps), "reverts": reverts, "early": early}


def window(series: dict[date, dict], start: date, end: date) -> dict:
    total = {"cost": 0.0, "conv": 0.0, "value": 0.0, "days": 0}
    d = start
    while d <= end:
        m = series.get(d)
        if m:
            total["cost"] += m["cost"]
            total["conv"] += m["conv"]
            total["value"] += m["value"]
        total["days"] += 1
        d += timedelta(days=1)
    return total


def ratio(w: dict, has_value: bool) -> float | None:
    """ROAS (podiel) alebo CPA zo súčtov okna. Útrata bez konverzie = None (nie cena 0)."""
    if has_value:
        return w["value"] / w["cost"] if w["cost"] else None
    return w["cost"] / w["conv"] if w["conv"] else None


def rel(after: float | None, before: float | None) -> float | None:
    return after / before - 1 if after is not None and before else None


def before_after(series: dict[date, dict], rest: dict[date, dict], day: date, has_value: bool, last_day: date,
                 next_change: date | None = None, prev_change: date | None = None, day_to: date | None = None) -> dict:
    """Útrata a ROAS/CPA kampane 14 dní pred zmenou a po nej (deň zmeny sa nepočíta) a to isté za zvyšok účtu.
    Okno po skončí pred ďalšou zmenou tej istej páky, okno pred začína po predošlej; skrátené okno sa označí.
    day_to = posledný deň balíka zmien (pozri `bundle`): dni medzi prvou a poslednou zmenou sa nepočítajú."""
    day_to = day_to or day
    b_start = max(day - timedelta(days=WINDOW), prev_change + timedelta(days=1) if prev_change else date.min)
    a_end = min(day_to + timedelta(days=WINDOW), last_day,
                next_change - timedelta(days=1) if next_change else date.max)
    b_end, a_start = day - timedelta(days=1), day_to + timedelta(days=1)
    if a_end < a_start or b_end < b_start:
        return {"skipped": "žiadny deň po zmene" if a_end < a_start else "žiadny deň pred zmenou"}
    cb, ca = window(series, b_start, b_end), window(series, a_start, a_end)
    rb, ra = window(rest, b_start, b_end), window(rest, a_start, a_end)
    out = {"days_before": cb["days"], "days_after": ca["days"],
           "cost_before": cb["cost"] / cb["days"], "cost_after": ca["cost"] / ca["days"],
           "ratio_before": ratio(cb, has_value), "ratio_after": ratio(ca, has_value),
           "rest_ratio_before": ratio(rb, has_value), "rest_ratio_after": ratio(ra, has_value),
           "b_start": b_start, "a_start": a_start, "a_end": a_end,
           "short": cb["days"] < WINDOW or ca["days"] < WINDOW}
    out["d_cost"] = rel(out["cost_after"], out["cost_before"])
    out["d_ratio"] = rel(out["ratio_after"], out["ratio_before"])
    out["d_rest"] = rel(out["rest_ratio_after"], out["rest_ratio_before"])
    return out


def bundle(changes: list[dict]) -> list[dict]:
    """Zmeny tej istej páky v kampani zoradené podľa dňa: zmeny bez účinku (pred = po) vypustí a zmeny najviac
    BUNDLE_DAYS od seba zlúči do jednej (pred prvej → po poslednej, `den` prvej, `den_do` poslednej). Rovnaké pravidlo
    ako balík rovnakej páky v change_impact.py; inak by sa susedné zmeny navzájom zakryli."""
    out: list[dict] = []
    for c in sorted(changes, key=order):
        if c["pred"] is None or c["po"] is None or abs(c["po"] - c["pred"]) < 1e-9:
            continue
        last = out[-1] if out else None
        if last and (c["den"] - last["den_do"]).days <= BUNDLE_DAYS:
            last.update(po=c["po"], den_do=c["den"], n=last["n"] + 1, kto=last["kto"] if last["kto"] == c["kto"]
                        else f"{last['kto']}, {c['kto']}")
        else:
            out.append({**c, "den_do": c["den"], "n": 1})
    return out


LEVERS = {"troas", "tcpa", "rozpocet", "strategia", "stav"}


def concurrent(items: list[dict], lever: str, start: date, end: date) -> str:
    """Zmeny iných pák tej istej kampane v oknách pred a po (start–end): ich vplyv sa od skúmanej zmeny neoddelí."""
    hits = sorted({(c["den"], c["kategoria"]) for c in items
                   if c["kategoria"] in LEVERS and c["kategoria"] != lever and start <= c["den"] <= end})
    return "; ".join(f"{CATEGORY_NAMES[k]} {d}" for d, k in hits)


def day_text(c: dict) -> str:
    """Deň zmeny, pri balíku rozpätie a počet zmien."""
    if c.get("den_do") and c["den_do"] != c["den"]:
        return f"{c['den']} – {c['den_do']} ({c['n']} zmeny)" if c["n"] < 5 else f"{c['den']} – {c['den_do']} ({c['n']} zmien)"
    return str(c["den"])


def tracking_verdict(increases: int, tracked: int) -> str:
    """Záver o tom, či útrata kopíruje rozpočet (z počtu zvýšení a tých, pri ktorých išla útrata s rozpočtom)."""
    if tracked >= 2 and tracked >= increases / 2:
        return "útrata kopíruje rozpočet: rozpočet kampaň brzdil"
    if tracked == 1:
        return "jedno zvýšenie išlo s rozpočtom, na záver je to málo"
    return "útrata rozpočet nekopíruje"


def value_on(timeline: list[tuple[date, float, float]], day: date, fallback: float | None = None) -> float | None:
    """Hodnota páky v daný deň z časovej osi zmien [(deň, pred, po)]: v deň zmeny už platí „po“ (deň sa pri
    porovnaní okien aj tak vynecháva), pred prvou zmenou „pred“ prvej zmeny. Bez zmien fallback."""
    if not timeline:
        return fallback
    current = timeline[0][1]
    for d, _before, after in timeline:
        if d <= day:
            current = after
        else:
            break
    return current


def month_targets(timeline: list[tuple[date, float, float]], first: date, last: date) -> tuple[float, float, float]:
    """Cieľ za mesiac (prvý–posledný deň): vážený dňami, najnižší a najvyšší."""
    vals = []
    d = first
    while d <= last:
        v = value_on(timeline, d)
        if v is not None:
            vals.append(v)
        d += timedelta(days=1)
    return (sum(vals) / len(vals), min(vals), max(vals)) if vals else (None, None, None)


def budget_response(b: dict, budget_before: float, budget_after: float) -> dict:
    """Odozva útraty na zmenu rozpočtu: čerpanie pred zmenou a (zmena útraty ÷ zmena rozpočtu)."""
    d_budget = budget_after / budget_before - 1 if budget_before else None
    use_before = b["cost_before"] / budget_before if budget_before else None
    resp = b["d_cost"] / d_budget if d_budget and b.get("d_cost") is not None else None
    return {"d_budget": d_budget, "use_before": use_before, "response": resp,
            "tracks": bool(d_budget and d_budget > 0 and use_before is not None and use_before >= FULL_SPEND
                           and resp is not None and resp >= TRACKS_BUDGET)}


# ---------------------------------------------------------------------------------------------------------------
# Výpis
# ---------------------------------------------------------------------------------------------------------------


def sk_num(x: float | None, decimals: int = 0) -> str:
    if x is None:
        return "—"
    return f"{x:,.{decimals}f}".replace(",", " ").replace(".", ",").replace("-", "−")


def sk_pct(x: float | None) -> str:
    if x is None:
        return "—"
    return "0 %" if round(x * 100) == 0 else f"{x * 100:+.0f} %".replace("-", "−")


def ratio_text(x: float | None, has_value: bool) -> str:
    if x is None:
        return "bez konverzie" if not has_value else "—"
    return f"{x * 100:.0f} %" if has_value else sk_num(x, 2)


def lever_text(category: str, v: float | None) -> str:
    if v is None:
        return "—"
    return f"{v * 100:.0f} %" if category == "troas" else sk_num(v, 2)


def cell(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


CATEGORY_NAMES = {"nazov": "premenovanie kampane či rozpočtu", "troas": "cieľ tROAS", "tcpa": "cieľ tCPA", "rozpocet": "rozpočet", "strategia": "stratégia",
                  "stav": "stav", "konverzie": "konverzné akcie a ciele", "ine": "iné (slová, reklamy, cielenie…)"}


def print_inspect(parsed: dict, path: Path) -> None:
    ch = parsed["changes"]
    print(f"# Rozbor exportu histórie zmien: {path.name}\n")
    if parsed["header_row"] is None:
        print("Hlavičku so stĺpcom dátumu a zmien sa v prvých 30 riadkoch nájsť nepodarilo. Prvé riadky súboru:\n")
        for line in decode(path.read_bytes()).splitlines()[:8]:
            print(f"    {line[:160]}")
        print("\nDoplň názvy stĺpcov do COLUMN_WORDS v scripts/change_history.py (s testom).")
        return
    sep = {"\t": "tabulátor", ";": "bodkočiarka", ",": "čiarka"}[parsed["delimiter"]]
    print(f"Hlavička na riadku {parsed['header_row'] + 1}, oddeľovač {sep}. Stĺpce: "
          + ", ".join(f"{k} = „{parsed['header'][i]}“" for k, i in parsed["columns"].items()) + ".")
    missing = [k for k in COLUMN_WORDS if k not in parsed["columns"]]
    if missing:
        print(f"Nenájdené stĺpce: {', '.join(missing)}.")
    if not ch:
        print("\nŽiadna zmena s rozpoznaným dátumom.")
        return
    days = [c["den"] for c in ch]
    print(f"Zmien {len(ch)} od {min(days)} do {max(days)}; riadkov s nerozpoznaným dátumom {len(parsed['bad_rows'])}.\n")
    print("| Typ | Zmien | Hodnota pred/po vyčítaná | Príklad |")
    print("|---|---:|---:|---|")
    by_cat = defaultdict(list)
    for c in ch:
        by_cat[c["kategoria"]].append(c)
    for cat in CATEGORY_NAMES:
        items = by_cat.get(cat, [])
        if not items:
            continue
        with_values = sum(c["pred"] is not None for c in items)
        sample = next((c for c in items if c["pred"] is not None), items[0])
        shown = (f"{cell(sample['text'][:90])} → {lever_text(cat, sample['pred'])} / {lever_text(cat, sample['po'])}"
                 if cat in NUMERIC and sample["pred"] is not None else cell(sample["text"][:110]))
        print(f"| {CATEGORY_NAMES[cat]} | {len(items)} | {with_values} | {shown} |")
    unread = [c for c in ch if c["kategoria"] in NUMERIC and c["pred"] is None]
    if unread:
        print(f"\n**{len(unread)} zmien rozpočtu či cieľa bez vyčítanej hodnoty** (doplň vzor do VALUE_PATTERNS):")
        for c in unread[:8]:
            print(f"- {c['den']} {cell(c['kampan'] or '(bez kampane)')}: {cell(c['text'][:150])}")
    if parsed["bad_rows"]:
        print("\nRiadky s nerozpoznaným dátumom (prvé 3):")
        for row in parsed["bad_rows"][:3]:
            print(f"- {cell(' ; '.join(row)[:150])}")


# ---------------------------------------------------------------------------------------------------------------
# API a hlavný beh
# ---------------------------------------------------------------------------------------------------------------


def fetch_campaigns(ga, customer_id: str) -> dict[str, dict]:
    """Kampane účtu (aj pozastavené a odstránené) podľa názvu: {name: {id, channel, budget, status}}."""
    out = {}
    for r in ga.search(customer_id=customer_id, query="""
            SELECT campaign.id, campaign.name, campaign.status, campaign.advertising_channel_type,
                   campaign_budget.amount_micros, campaign_budget.explicitly_shared
            FROM campaign WHERE campaign.experiment_type = 'BASE'"""):
        out[r.campaign.name] = {"id": str(r.campaign.id), "name": r.campaign.name, "status": r.campaign.status.name,
                                "channel": r.campaign.advertising_channel_type.name,
                                "budget": r.campaign_budget.amount_micros / 1e6 or None,
                                "shared": r.campaign_budget.explicitly_shared}
    return out


def fetch_month_shares(ga, customer_id: str, start: date, end: date) -> dict[str, dict[str, float]]:
    """Strata zobrazení pre rozpočet po mesiacoch (Google ju počíta za celý mesiac): kampaň → {mesiac: podiel}."""
    out: dict[str, dict[str, float]] = defaultdict(dict)
    for r in ga.search(customer_id=customer_id, query=f"""
            SELECT campaign.id, segments.month, metrics.search_budget_lost_impression_share, metrics.impressions
            FROM campaign
            WHERE segments.date BETWEEN '{start.isoformat()}' AND '{end.isoformat()}'
              AND campaign.experiment_type = 'BASE' AND metrics.impressions > 0"""):
        out[str(r.campaign.id)][r.segments.month[:7]] = r.metrics.search_budget_lost_impression_share
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="História zmien z exportu rozhrania Google Ads")
    parser.add_argument("--file", required=True)
    parser.add_argument("--inspect", action="store_true")
    parser.add_argument("--client")
    parser.add_argument("--customer-id")
    parser.add_argument("--login-customer-id", default=os.environ.get("GOOGLE_ADS_CUSTOMER_ID"))
    parser.add_argument("--metric", choices=["auto", "value", "conv"], default="auto")
    parser.add_argument("--margin", type=float)
    parser.add_argument("--value-vat", type=float)
    parser.add_argument("--returns", type=float, help="podiel vrátených a stornovaných objednávok v %%")
    parser.add_argument("--date-order", choices=["mdy", "dmy"], default="mdy")
    parser.add_argument("--json")
    args = parser.parse_args()

    path = Path(args.file)
    if not path.exists():
        print(f"Súbor {path} neexistuje.")
        return 1
    parsed = read_export(path, args.date_order)
    if args.inspect:
        print_inspect(parsed, path)
        return 0
    if parsed["header_row"] is None or not parsed["changes"]:
        print_inspect(parsed, path)
        return 1

    # Import až tu: --inspect funguje aj bez knižnice google-ads a prihlásenia.
    import budget_advisor as ba
    import change_impact

    if args.client:
        accounts = [a for a in json.loads(CONFIG_PATH.read_text(encoding="utf-8"))["accounts"]
                    if a["client"] == args.client]
        if not accounts:
            print(f"Klient '{args.client}' nie je v konfigurácii; pre účet mimo nej použi --customer-id.")
            return 1
        account = accounts[0]
    elif args.customer_id:
        account = {"customer_id": args.customer_id.replace("-", ""), "login_customer_id": args.login_customer_id}
    else:
        print("Zadaj --client alebo --customer-id (alebo --inspect bez API).")
        return 1
    customer_id = account["customer_id"]
    prefix = account.get("campaign_prefix")
    try:
        minfo = change_impact.margin_setup(account, args.margin, args.value_vat, args.returns)
    except ValueError as exc:
        print(f"Chybná marža alebo DPH: {exc}")
        return 1
    ga = ba.build_client(account.get("login_customer_id") or os.environ["GOOGLE_ADS_CUSTOMER_ID"]).get_service(
        "GoogleAdsService")
    currency = next(iter(ga.search(customer_id=customer_id,
                                   query="SELECT customer.currency_code FROM customer"))).customer.currency_code

    changes = parsed["changes"]
    today = date.today()
    last_day = today - timedelta(days=1)
    first_day = min(c["den"] for c in changes) - timedelta(days=WINDOW + 1)
    campaigns = fetch_campaigns(ga, customer_id)
    if prefix:
        campaigns = {n: c for n, c in campaigns.items() if n.startswith(prefix)}
    by_id = {c["id"]: c for c in campaigns.values()}
    daily = ba.fetch_daily(ga, customer_id, first_day, last_day)
    soft, _ = ba.fetch_conversion_mix(ga, customer_id, first_day, last_day)
    ba.remove_soft(daily, soft)
    daily = {cid: s for cid, s in daily.items() if cid in by_id}
    total_cost = sum(m["cost"] for s in daily.values() for m in s.values())
    total_value = sum(m["value"] for s in daily.values() for m in s.values())
    has_value, metric_source = change_impact.value_metric(account, total_value, total_cost, args.metric)
    curve, _ = ba.fetch_lag_curve(ga, customer_id, today, prefix, has_value)
    shares = fetch_month_shares(ga, customer_id, ba.month_start(first_day), last_day)
    word = "ROAS" if has_value else "CPA"

    # Zmeny podľa kampane (zhoda podľa názvu). Bez kampane = účet, zdieľaný rozpočet, portfólio.
    per_campaign: dict[str, list[dict]] = defaultdict(list)
    unmatched: Counter = Counter()
    for c in changes:
        if c["kampan"] in campaigns:
            per_campaign[campaigns[c["kampan"]]["id"]].append(c)
        elif c["kategoria"] in NUMERIC | {"strategia", "stav"} and not c["skupina"]:
            unmatched[(c["kampan"] or "(bez kampane: účet, zdieľaný rozpočet alebo portfólio)", c["kategoria"])] += 1

    def rest_series(cid: str) -> dict[date, dict]:
        rest: dict[date, dict] = defaultdict(lambda: {"cost": 0.0, "conv": 0.0, "value": 0.0})
        for other, s in daily.items():
            if other == cid:
                continue
            for d, m in s.items():
                for k in ("cost", "conv", "value"):
                    rest[d][k] += m[k]
        return rest

    def mature_note(b: dict) -> str:
        if b.get("skipped") or not curve:
            return ""
        flat = {d: {"cost": 1.0} for d in (b["a_start"] + timedelta(days=i)
                                         for i in range((b["a_end"] - b["a_start"]).days + 1))}
        m = ba.maturity(curve, flat, b["a_start"], b["a_end"], today)
        return f" predbežné ({m * 100:.0f} % konverzií)" if m < MIN_MATURE else ""

    # --- 1. Súbor
    days = [c["den"] for c in changes]
    print(f"# História zmien: {args.client or customer_id} ({customer_id}), {currency}")
    print(f"Súbor `{path.name}`: {len(changes)} zmien od {min(days)} do {max(days)}. Metrika: "
          f"{'hodnota a ROAS' if has_value else 'konverzie a CPA'} ({metric_source}). Konverzie bez mäkkých akcií, "
          f"podľa dňa kliknutia.\n")
    print("## 1. Čo súbor obsahuje\n")
    cats = Counter(c["kategoria"] for c in changes)
    print("| Typ | Zmien | Najčastejší autori |")
    print("|---|---:|---|")
    for cat in CATEGORY_NAMES:
        if cats.get(cat):
            who = Counter(c["kto"] or "neuvedené" for c in changes if c["kategoria"] == cat).most_common(3)
            print(f"| {CATEGORY_NAMES[cat]} | {cats[cat]} | {cell(', '.join(f'{w} ({n})' for w, n in who))} |")
    unread = [c for c in changes if c["kategoria"] in NUMERIC and c["pred"] is None]
    if unread:
        print(f"\n{len(unread)} zmien rozpočtu či cieľa bez vyčítanej hodnoty (do výpočtov nejdú; `--inspect` ukáže príklady).")
    if unmatched:
        print("\nBez zhody s kampaňou v účte (premenovaná kampaň, zdieľaný rozpočet, portfólio), k výkonu nepriradené:")
        for (name, cat), n in unmatched.most_common(12):
            print(f"- {cell(name)}: {CATEGORY_NAMES[cat]} {n}×")

    result = {"file": path.name, "customer_id": customer_id, "currency": currency, "has_value": has_value,
              "targets": [], "budgets": [], "conversions": []}

    # --- 2. Zmeny cieľa
    print(f"\n## 2. Zmeny cieľa a {word}\n")
    target_rows = []
    for cid, items in per_campaign.items():
        for cat in ("troas", "tcpa"):
            ch = sorted((c for c in items if c["kategoria"] == cat and c["pred"] is not None), key=order)
            if ch:
                target_rows.append((by_id[cid], cat, ch))
    if not target_rows:
        print("V súbore nie je zmena cieľa tROAS/tCPA priradená ku kampani.")
    else:
        print(f"Kroky: do {STEP_BUCKETS[0] * 100:.0f} % / {STEP_BUCKETS[0] * 100:.0f}–{STEP_BUCKETS[1] * 100:.0f} % / "
              f"nad {STEP_BUCKETS[1] * 100:.0f} %. Bidding playbook mení cieľ po 5–10 % a ďalší krok až po učení "
              f"(14 dní); väčší krok než 20 % zastaví poistka zápisov. Návrat = späť na pôvodnú hodnotu do "
              f"{REVERT_DAYS} dní.\n")
        print("| Kampaň | Cieľ | Zmien | Medián kroku | Kroky (malé / stredné / veľké) | Návraty | Pred koncom učenia |")
        print("|---|---|---:|---:|---|---:|---:|")
        for camp, cat, ch in target_rows:
            st = target_stats(ch)
            print(f"| {cell(camp['name'])} | {CATEGORY_NAMES[cat]} | {st['n']} | "
                  f"{sk_num(st['median_step'] * 100 if st['median_step'] is not None else None)} % | "
                  f"{st['small']} / {st['mid']} / {st['large']} | {st['reverts']} | {st['early']} |")
            result["targets"].append({"campaign": camp["name"], "lever": cat, **st})

        print(f"\n### Pri každej zmene: kampaň 14 dní pred a po oproti zvyšku účtu\n")
        print(f"| Dátum | Kampaň | Cieľ | Útrata/deň | {word} kampane | {word} zvyšku účtu | Súbežne v kampani | Kto |")
        print("|---|---|---|---|---|---|---|---|")
        for camp, cat, ch in target_rows:
            series, rest = daily.get(camp["id"], {}), rest_series(camp["id"])
            items = per_campaign[camp["id"]]
            bundles = bundle(ch)
            for i, c in enumerate(bundles):
                nxt = bundles[i + 1]["den"] if i + 1 < len(bundles) else None
                prv = bundles[i - 1]["den_do"] if i else None
                b = before_after(series, rest, c["den"], has_value, last_day, nxt, prv, c["den_do"])
                if b.get("skipped"):
                    print(f"| {day_text(c)} | {cell(camp['name'])} | {lever_text(cat, c['pred'])} → "
                          f"{lever_text(cat, c['po'])} | {b['skipped']} | | | | {cell(c['kto'])} |")
                    continue
                short = f" (skrátené {b['days_before']}/{b['days_after']} dní)" if b["short"] else ""
                also = concurrent(items, cat, b["b_start"], b["a_end"]) or "—"
                print(f"| {day_text(c)} | {cell(camp['name'])} | {lever_text(cat, c['pred'])} → {lever_text(cat, c['po'])} "
                      f"| {sk_num(b['cost_before'], 1)} → {sk_num(b['cost_after'], 1)} ({sk_pct(b['d_cost'])}){short} "
                      f"| {ratio_text(b['ratio_before'], has_value)} → {ratio_text(b['ratio_after'], has_value)} "
                      f"({sk_pct(b['d_ratio'])}){mature_note(b)} | {sk_pct(b['d_rest'])} | {cell(also)} | {cell(c['kto'])} |")

        print(f"\n### Cieľ oproti skutočnému {word} po mesiacoch\n")
        print(f"| Kampaň | Mesiac | Cieľ (vážený dňami) | Skutočný {word} | Plnenie cieľa |")
        print("|---|---|---|---:|---:|")
        for camp, cat, ch in target_rows:
            timeline = [(c["den"], c["pred"], c["po"]) for c in ch]
            series = daily.get(camp["id"], {})
            m = ba.month_start(ch[0]["den"])
            while m <= ba.month_start(last_day):
                end = min(ba.add_months(m, 1) - timedelta(days=1), last_day)
                tgt, lo, hi = month_targets(timeline, m, end)
                w = window(series, m, end)
                actual = ratio(w, has_value)
                if w["cost"] > 0 and tgt:
                    span = f" ({lever_text(cat, lo)}–{lever_text(cat, hi)})" if hi - lo > 1e-9 else ""
                    fill = (actual / tgt if has_value else tgt / actual) if actual else None
                    print(f"| {cell(camp['name'])} | {m.strftime('%Y-%m')} | {lever_text(cat, tgt)}{span} | "
                          f"{ratio_text(actual, has_value)} | {sk_num(fill * 100 if fill else None)} % |")
                m = ba.add_months(m, 1)
        print(f"\nPlnenie: {'skutočný ROAS ÷ cieľ' if has_value else 'cieľ ÷ skutočná CPA'}; posledný mesiac je neúplný "
              f"a jeho konverzie ešte dobiehajú.")

    # --- 3. Rozpočet a útrata
    print("\n## 3. Rozpočet a útrata\n")
    budget_rows = []
    for cid, items in per_campaign.items():
        ch = sorted((c for c in items if c["kategoria"] == "rozpocet" and c["pred"] is not None), key=order)
        if ch:
            budget_rows.append((by_id[cid], ch))
    if not budget_rows:
        print("V súbore nie je zmena rozpočtu priradená ku kampani.")
    for camp, ch in budget_rows:
        series, rest = daily.get(camp["id"], {}), rest_series(camp["id"])
        print(f"### {cell(camp['name'])} ({camp['channel'].lower()})\n")
        print(f"| Dátum | Rozpočet/deň | Útrata/deň 14 dní pred → po | Čerpanie pred | Odozva útraty | "
              f"{word} pred → po | Súbežne v kampani | Kto |")
        print("|---|---|---|---:|---:|---|---|---|")
        tracked = increases = mixed = 0
        items = per_campaign[camp["id"]]
        bundles = bundle(ch)
        for i, c in enumerate(bundles):
            nxt = bundles[i + 1]["den"] if i + 1 < len(bundles) else None
            prv = bundles[i - 1]["den_do"] if i else None
            b = before_after(series, rest, c["den"], has_value, last_day, nxt, prv, c["den_do"])
            if b.get("skipped"):
                print(f"| {day_text(c)} | {sk_num(c['pred'], 2)} → {sk_num(c['po'], 2)} | {b['skipped']} | | | | | "
                      f"{cell(c['kto'])} |")
                continue
            r = budget_response(b, c["pred"], c["po"])
            also = concurrent(items, "rozpocet", b["b_start"], b["a_end"])
            if r["d_budget"] and r["d_budget"] > 0:
                if also:
                    mixed += 1          # súbežná zmena cieľa či stratégie: odozvu útraty nemožno pripísať rozpočtu
                else:
                    increases += 1
                    tracked += r["tracks"]
            short = f" (skrátené {b['days_before']}/{b['days_after']} dní)" if b["short"] else ""
            print(f"| {day_text(c)} | {sk_num(c['pred'], 2)} → {sk_num(c['po'], 2)} ({sk_pct(r['d_budget'])}) "
                  f"| {sk_num(b['cost_before'], 1)} → {sk_num(b['cost_after'], 1)} ({sk_pct(b['d_cost'])}){short} "
                  f"| {sk_num(r['use_before'] * 100 if r['use_before'] is not None else None)} % "
                  f"| {sk_num(r['response'], 2)} | {ratio_text(b['ratio_before'], has_value)} → "
                  f"{ratio_text(b['ratio_after'], has_value)}{mature_note(b)} | {cell(also or '—')} | {cell(c['kto'])} |")
            result["budgets"].append({"campaign": camp["name"], "day": c["den"].isoformat(), "before": c["pred"],
                                      "after": c["po"], **{k: v for k, v in r.items()},
                                      "cost_before": b["cost_before"], "cost_after": b["cost_after"]})
        if increases or mixed:
            print(f"\nZvýšenia rozpočtu bez súbežnej zmeny inej páky: {increases}, z toho {tracked} pri kampani, ktorá pred "
                  f"zvýšením míňala {FULL_SPEND * 100:.0f} %+ rozpočtu a útrata išla s ním (odozva od "
                  f"{sk_num(TRACKS_BUDGET, 1)}) → {tracking_verdict(increases, tracked)}."
                  + (f" Ďalšie {mixed} so súbežnou zmenou cieľa, stratégie či stavu sa do záveru nerátajú." if mixed else ""))
        # Po mesiacoch: rozpočet zo zmien, útrata, čerpanie, strata pre rozpočet podľa Googlu, výkon
        timeline = [(c["den"], c["pred"], c["po"]) for c in ch]
        print(f"\n| Mesiac | Rozpočet/deň (priemer) | Útrata/deň | Čerpanie | Strata zobrazení pre rozpočet | {word} |")
        print("|---|---:|---:|---:|---:|---:|")
        m = ba.month_start(ch[0]["den"])
        while m <= ba.month_start(last_day):
            end = min(ba.add_months(m, 1) - timedelta(days=1), last_day)
            budget, _, _ = month_targets(timeline, m, end)
            w = window(series, m, end)
            if w["cost"] > 0 and budget:
                spend = w["cost"] / w["days"]
                lost = shares.get(camp["id"], {}).get(m.strftime("%Y-%m"))
                print(f"| {m.strftime('%Y-%m')} | {sk_num(budget, 1)} | {sk_num(spend, 1)} | "
                      f"{sk_num(spend / budget * 100)} % | {sk_num(lost * 100) + ' %' if lost is not None else '—'} | "
                      f"{ratio_text(ratio(w, has_value), has_value)} |")
            m = ba.add_months(m, 1)
        print()
    if budget_rows:
        print(f"Rozpočet brzdí od {ba.BUDGET_LOST_LIMITED * 100:.0f} % straty zobrazení pre rozpočet (budget_advisor.py); "
              f"čerpanie nad 100 % je bežné (Google smie minúť až 2× denný rozpočet, v mesiaci 30,4×). Zmeny tej istej "
              f"páky najviac {BUNDLE_DAYS} dní od seba sú v jednom riadku (prvá hodnota → posledná).\n")
    last_month = ba.add_months(ba.month_start(last_day), -1).strftime("%Y-%m")
    changed = {b[0]["id"] for b in budget_rows}
    no_budget_change = [c for c in campaigns.values() if c["id"] in daily and c["id"] not in changed
                        and shares.get(c["id"], {}).get(last_month, 0) >= ba.BUDGET_LOST_LIMITED]
    if no_budget_change:
        print(f"Kampane bez zmeny rozpočtu v súbore, ktoré v {last_month} strácali pre rozpočet "
              f"{ba.BUDGET_LOST_LIMITED * 100:.0f} %+ zobrazení: "
              + ", ".join(cell(c["name"]) for c in no_budget_change) + " (detail `budget_advisor.py`).")

    # --- 4. Konverzné akcie
    conv = sorted((c for c in changes if c["kategoria"] == "konverzie"), key=order)
    print("\n## 4. Konverzné akcie a ciele\n")
    if not conv:
        print("V súbore nie je zmena konverznej akcie ani cieľa.")
    else:
        print("Zmena toho, čo sa počíta do konverzií, rozbije porovnanie výkonu pred a po. Dni zmien over oproti "
              "skokom v tabuľkách vyššie.\n")
        print("| Dátum | Kto | Zmena |")
        print("|---|---|---|")
        for c in conv[:60]:
            print(f"| {c['den']} | {cell(c['kto'])} | {cell(c['text'][:180])} |")
            result["conversions"].append({"day": c["den"].isoformat(), "who": c["kto"], "text": c["text"]})
        if len(conv) > 60:
            print(f"\n… a ďalších {len(conv) - 60} (celé v `--json`).")
            result["conversions"] += [{"day": c["den"].isoformat(), "who": c["kto"], "text": c["text"]}
                                      for c in conv[60:]]

    # --- 5. Účet po mesiacoch (budget_advisor časť 4c)
    result["months"] = ba.run_monthly(ga, customer_id, prefix, today, has_value, minfo, currency, curve,
                                      title="## 5. Účet po mesiacoch")

    if args.json:
        Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

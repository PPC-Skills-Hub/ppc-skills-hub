#!/usr/bin/env python3
"""
Pravidlá z briefu klienta: platnosť a kontrola navrhovaných zmien
=================================================================

ÚČEL
    1. Ku každej navrhovanej zmene v účte nájde v `clients/<klient>/brief.md` pravidlá, ktorých sa týka, a vypíše
       ich ako upozornenie. Volá to fronta čakajúcich zmien (`pending_changes.py add`) a náhľad každého zápisu
       cez `ads_write.py`. Zmenu nikdy nezastaví: či je v rozpore s pravidlom, posúdi človek, ktorý ju schvaľuje.
    2. Vypíše, čo v briefe zostarlo: pravidlá po platnosti, pravidlá, ktoré ako prepadnuté vyzerajú, a nevyplnené
       polia. Používa to weekly check (krok 0d).

    Platnosť sa píše do zátvorky kdekoľvek v pravidle: „(platí do 30. 11. 2026)“ alebo „(platí do 2026-11-30)“.
    V nadpise podsekcie platí pre všetky pravidlá pod ním. Posledný deň ešte platí. Trvalé pravidlo značku nemá.

POUŽITIE
    python3 scripts/brief_rules.py                          # stav všetkých briefov
    python3 scripts/brief_rules.py --client <klient> [--days 14] [--json]

ČO SA HĽADÁ PRI ZMENE (sekcie Trvalé pravidlá, Špecifiká a obmedzenia, Čo nepredávame, Budget)
    vylučujúce slovo    pravidlá o vylučovaní, ktoré spomínajú to isté slovo (bez diakritiky, aj skloňované)
    rozpočet            mesačný rozpočet a pravidlá o rozpočte
    cieľ, stratégia     pravidlá o cieli, marži a stratégii ponúk
    zapnutie, nová kampaň a slovo    pravidlá o type kampane (PMax, Display…), o kampani a o tom istom slove
    texty reklám        zákazy o textoch a pravidlá, ktoré spomínajú slovo z textu

OBMEDZENIA
    - Porovnávajú sa slová, nie význam. „Nič nenašiel“ preto neznamená, že zmena s briefom nie je v rozpore; brief
      treba pred prácou na účte čítať ďalej. Synonymum ani iný jazyk kontrola nespáruje (azbuku áno).
    - „Možno prepadnuté“ je odhad z dátumu v texte dočasného pravidla (výnimka, dočasne, počas); potvrď ho ručne.
    - Brief len číta, nič v ňom nemení.
"""
from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLIENTS = ROOT / "clients"
MAX_RULES = 4                 # koľko pravidiel najviac ukázať pri jednej zmene
RULE_CHARS = 260              # dĺžka pravidla vo výpise
SOON_DAYS = 14

RULE_SECTIONS = ("trvale pravidla", "specifika a obmedzenia", "co nepredavame", "budget")
D = r"(?:(\d{4})-(\d{2})-(\d{2})|(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4}))"
VALID_RE = re.compile(r"plat[íi]\s+do:?\s*" + D, re.I)
VALID_ANY_RE = re.compile(r"\(plat[íi]\s+do\b[^)]*\)", re.I)
END_RE = re.compile(r"(?:[–-]|\bdo)\s*(\d{1,2})\.\s*(\d{1,2})\.(?:\s*(\d{4}))?")
TEMPORARY_RE = re.compile(r"\b(vynimk\w*|docasn\w*|pocas (?:akcie|kampane|vypredaja))")
EMPTY_RE = re.compile(r"\[doplni[ťt][^\]]*\]|❓")
QUOTED_RE = re.compile(r"`([^`]+)`|„([^“”\"]+)[“”\"]|\*\*([^*]+)\*\*")

EXCLUDE_RE = re.compile(r"vyluc|negativ|nepridava|neblokova")
PROTECT_RE = re.compile(r"nevyluc|nepridava|nikdy|nerus|zakaz|\bnie\b|nesmi|nepouzi|nepropag|nekomunik|neprijima|nenavrh")
BUDGET_RE = re.compile(r"rozpoct|rozpocet|budget|mediaplan")
TARGET_RE = re.compile(r"\bt?roas|\bt?cpa\b|marz|bod\w* zvratu|smart bidding|strategi\w* ponuk|bidding|maximi[zs]")
TEXT_RE = re.compile(r"reklam\w* text|textoch|texty|v reklam|reklame|nadpis|komunik|propag|claim|\bcopy\b")
CHANNELS = {"pmax": r"\bpmax|performance max", "dg": r"demand gen", "gdn": r"\bdisplay|\bgdn\b",
            "yt": r"youtube|\bvideo", "vid": r"youtube|\bvideo"}
STOP = set("""ad aj ak az by ci co do ho im je ju ku ma mi mu my na od po sa si sk so su ta to tu ty uz vo za ze aby ako ale alebo ani bez bude cez dna dni iba ich jeho kde ked keď ktore len mimo nad nie nikdy nas nase nasa
 pod pre pred pri sme som sou su tak ten tie toto tym uz vam vas vase vsetky www com the and for shop conv troas tcpa
 maxcv maxconv maxclicks maxkliky cpc sea sho search kampan kampane skupina zoznam reklama slovo""".split())


@dataclass
class Rule:
    text: str
    section: str
    heading: str = ""
    parent: str = ""
    line: int = 0
    until: date | None = None
    table: bool = False
    folded: str = field(default="", repr=False)
    words: set = field(default_factory=set, repr=False)
    quoted: list = field(default_factory=list, repr=False)


# ---------- čisté pomocníky (testované v tests/test_brief_rules.py) ----------

def fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text))
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[^\W_]+", fold(text)) if len(t) >= 2 and t not in STOP and not t.isdigit()]


def same_word(a: str, b: str) -> bool:
    """To isté slovo aj v inom tvare: spoločný začiatok aspoň 5 znakov a najviac 3 znaky koncovky."""
    if a == b:
        return True
    common = 0
    for x, y in zip(a, b):
        if x != y:
            break
        common += 1
    short = min(len(a), len(b))
    if short <= 4:                                       # byt/bytu, dom/domy
        return short >= 3 and common == short and max(len(a), len(b)) - short <= 1
    return common >= 4 and common >= short - 2 and max(len(a), len(b)) - common <= 3


def to_date(groups: tuple) -> date | None:
    y1, m1, d1, d2, m2, y2 = groups
    try:
        return date(int(y1), int(m1), int(d1)) if y1 else date(int(y2), int(m2), int(d2))
    except ValueError:
        return None


def valid_until(text: str) -> date | None:
    found = VALID_RE.search(text)
    return to_date(found.groups()) if found else None


def seems_expired(text: str, today: date) -> date | None:
    """Dočasné pravidlo bez značky platnosti, ktorého posledný konečný dátum už prešiel. Rok sa berie z dátumu,
    inak z iného roku v tom istom texte; bez roku sa nehodnotí."""
    if valid_until(text) or not TEMPORARY_RE.search(fold(text)):
        return None
    years = [int(y) for y in re.findall(r"\b(20\d\d)\b", text)]
    ends = []
    for d, m, y in END_RE.findall(text):
        year = int(y) if y else (max(years) if years else None)
        try:
            ends += [date(year, int(m), int(d))] if year else []
        except ValueError:
            pass
    return max(ends) if ends and max(ends) < today else None


def parse(md: str) -> list[Rule]:
    """Všetky odrážky, odseky a riadky tabuliek briefu so sekciou, podnadpisom a platnosťou."""
    rules: list[Rule] = []
    section = heading = ""
    head_until: date | None = None
    parents: list[tuple[int, str]] = []
    current: Rule | None = None
    fenced = False
    for no, raw in enumerate(md.splitlines(), 1):
        line = raw.strip()
        if line.startswith("```"):
            fenced, current = not fenced, None
            continue
        if fenced:
            continue
        if line.startswith("#"):
            title = line.lstrip("#").strip()
            if len(line) - len(line.lstrip("#")) <= 2:
                section, heading, head_until = title, "", None
            else:
                heading, head_until = title, valid_until(title)
            current, parents = None, []
            continue
        if not line or line.startswith(">") or set(line) <= set("-|: "):
            current = None
            continue
        bullet = re.match(r"(\s*)(?:[-*+]|\d+\.(?!\s*\d+\.))\s+(.*)", raw)     # „1. 11.“ je dátum
        if line.startswith("|"):
            current = None
            rules.append(Rule(line.strip("| "), section, heading, line=no, until=head_until, table=True))
        elif bullet:
            indent = len(bullet.group(1))
            parents = [p for p in parents if p[0] < indent]
            current = Rule(bullet.group(2).strip(), section, heading, parents[-1][1] if parents else "", no, head_until)
            parents.append((indent, current.text))
            rules.append(current)
        elif current:
            current.text += " " + line
        else:
            current = Rule(line, section, heading, line=no, until=head_until)
            rules.append(current)
    for r in rules:
        r.until = valid_until(r.text) or r.until
        r.folded = fold(f"{r.heading} {r.text}")
        r.words = set(tokens(r.text))
        r.quoted = [tokens(next(filter(None, q))) for q in QUOTED_RE.findall(r.text)]
        r.quoted = [q for q in r.quoted if q]
    return rules


def is_rule(r: Rule) -> bool:
    return not r.table and fold(r.section).startswith(RULE_SECTIONS) and not EMPTY_RE.search(r.text)


def mentions(r: Rule, text: str) -> int:
    """Ako silno pravidlo spomína slová textu: 3 = výraz v úvodzovkách, inak počet spoločných slov (najviac 2)."""
    words = tokens(text)
    if re.search(r"[а-яіїєґ]", fold(text)) and re.search(r"azbuk|ukrajin|rustin", r.folded):
        return 3
    if not words:
        return 0
    if any(all(any(same_word(q, w) for w in words) for q in quoted) for quoted in r.quoted):
        return 3
    return min(2, sum(1 for w in set(words) if any(same_word(w, x) for x in r.words)))


def relevant(rules: list[Rule], change: dict) -> list[Rule]:
    """Pravidlá, ktorých sa zmena týka, najsilnejšie prvé.
    change: {"kind": negativum|rozpocet|ciel|stav|slovo|kampan|texty, "words": [slová alebo texty], "names": [kampane]}"""
    kind = change["kind"]
    words, names = [w for w in change.get("words") or [] if w], [n for n in change.get("names") or [] if n]
    scored = []
    for r in rules:
        if not is_rule(r):
            continue
        hit = max((mentions(r, w) for w in words), default=0)
        named = any(len(n) >= 6 and fold(n) in r.folded for n in names)
        protect = bool(PROTECT_RE.search(r.folded))
        score = 0
        if kind == "negativum":
            # jedno zhodné slovo stačí pri jednoslovnom výraze; pri viacslovnom len výraz v úvodzovkách alebo dve slová
            need = 1 if min((len(tokens(w)) for w in words), default=1) <= 1 else 2
            if EXCLUDE_RE.search(r.folded) and hit >= need:
                score = hit * 2
        elif kind == "rozpocet":
            if re.search(r"mesacny (?:ppc )?(?:budget|rozpocet)", r.folded):
                score = 5
            elif BUDGET_RE.search(fold(r.text)) and "ostatne kanaly" not in r.folded:
                score = 3 if fold(r.section).startswith("trvale") else 2
        elif kind == "ciel":
            score = 2 if TARGET_RE.search(fold(r.text)) and not fold(r.section).startswith("budget") else 0
        elif kind in ("stav", "kampan", "slovo"):
            channels = {c for n in names for c in CHANNELS if c in re.split(r"[^a-z]+", fold(n))}
            if any(re.search(CHANNELS[c], fold(r.text)) for c in channels):
                score = 3
            if hit == 3 or (hit == 2 and kind == "slovo"):
                score = max(score, hit)
        elif kind == "texty":
            if TEXT_RE.search(r.folded):
                score = 4 if hit == 3 else 2 if protect else 0
        if named:
            score = max(score, 1) + 4
        if score:
            scored.append((score + protect, r))
    scored.sort(key=lambda x: (-x[0], x[1].line))
    return [r for _, r in scored]


def show(r: Rule, today: date) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", r.text).replace("**", "")
    text = text if len(text) <= RULE_CHARS else text[:RULE_CHARS].rsplit(" ", 1)[0] + "…"
    old = r.until if r.until and r.until < today else seems_expired(r.text, today)
    mark = f" [PO PLATNOSTI {sk_date(old)}: over, či ešte platí]" if old else ""
    return f"{text}{mark} (brief, riadok {r.line})"


def sk_date(d: date) -> str:
    return f"{d.day}. {d.month}. {d.year}"


def strings(value) -> list[str]:
    """Texty z poľa operácie (aj vnorené); bez adries, názvov zdrojov a hodnôt enumov."""
    if isinstance(value, dict):
        return [s for v in value.values() for s in strings(v)]
    if isinstance(value, (list, tuple)):
        return [s for v in value for s in strings(v)]
    if isinstance(value, str) and value and not re.match(r"customers/|https?://|[A-Z0-9_]+$", value):
        return [value]
    return []


def change_of(info: dict, current: dict | None = None, hint: str = "") -> dict | None:
    """Operácia z ads_write.describe() → zmena pre relevant(); None = druh, ku ktorému sa pravidlá nehľadajú."""
    res, fields = info["resource"], info["fields"]
    current = current or {}
    names = [str(x) for x in (fields.get("name"), current.get("name")) if x]
    # názvy kampaní z popisu zmeny: slovo s podčiarkovníkom (naming konvencia)
    names += re.findall(r"\b\w+(?:_[\w-]+)+", hint)
    names += re.findall(r"campaigns/(\d+)", f"{info.get('resource_name', '')} {fields.get('campaign', '')}")
    paths = " ".join(fields)
    keyword = fields.get("keyword.text")
    if info["kind"] == "remove":
        return None
    if keyword and info["kind"] == "create":
        excluded = res == "shared_criterion" or fields.get("negative")
        return {"kind": "negativum" if excluded else "slovo", "words": [keyword], "names": names}
    if res == "campaign_budget" and info["kind"] == "update":
        return {"kind": "rozpocet", "names": names}
    if res == "campaign" and info["kind"] == "create":
        return {"kind": "kampan", "names": names}
    if re.search(r"target_roas|target_cpa|bidding_strategy|maximize_conversion", paths):
        return {"kind": "ciel", "names": names}
    if fields.get("status") == "ENABLED" and info["kind"] == "update":
        return {"kind": "stav", "words": re.findall(r"„([^“]+)“", hint), "names": names}
    if res in ("ad_group_ad", "ad", "asset"):
        texts = [s for k, v in fields.items() if k != "name" for s in strings(v)]
        return {"kind": "texty", "words": texts, "names": names} if texts else None
    return None


# ---------- použitie v skriptoch ----------

def load(client: str) -> list[Rule] | None:
    path = CLIENTS / client / "brief.md"
    return parse(path.read_text(encoding="utf-8")) if path.is_file() else None


def check(client: str, changes: list[dict | None], today: date | None = None) -> list[str]:
    """Riadky upozornenia k zmenám. Rovnaké pravidlo pri viacerých zmenách len raz. Chyba kontroly nič nezastaví."""
    today = today or date.today()
    changes = [c for c in changes if c]
    if not changes:
        return []
    try:
        rules = load(client)
        if rules is None:
            return [f"Brief klienta {client} neexistuje, pravidlá sa nedali overiť"]
        hits: dict[int, tuple[Rule, list[str]]] = {}
        groups: dict[str, dict] = {}
        for c in changes:            # texty jednej reklamy a viac rozpočtov naraz sú jedna otázka na brief
            key = c["kind"] if c["kind"] != "negativum" else json.dumps(c, sort_keys=True, ensure_ascii=False)
            g = groups.setdefault(key, {"kind": c["kind"], "words": [], "names": []})
            g["words"] += c.get("words") or []
            g["names"] += c.get("names") or []
        for c in groups.values():
            for r in relevant(rules, c)[:MAX_RULES]:
                hits.setdefault(r.line, (r, []))[1].extend(c["words"] if c["kind"] == "negativum" else [])
        out = []
        for r, words in hits.values():
            label = ", ".join(f"„{w}“" for w in list(dict.fromkeys(words))[:5])
            out.append((f"{label}: " if label else "") + show(r, today))
        return out
    except Exception as exc:  # noqa: BLE001  (kontrola je doplnok, nesmie zastaviť návrh ani náhľad)
        return [f"Pravidlá z briefu sa nepodarilo overiť ({type(exc).__name__}); prečítaj brief ručne"]


def status(rules: list[Rule], today: date, days: int = SOON_DAYS) -> dict:
    """Čo v briefe zostarlo: po platnosti, končí čoskoro, možno prepadnuté, nečitateľná platnosť, prázdne polia."""
    out = {"po_platnosti": [], "konci": [], "mozno": [], "necitatelne": [], "prazdne": {}}
    for r in rules:
        entry = {"riadok": r.line, "text": r.text[:RULE_CHARS], "do": r.until.isoformat() if r.until else ""}
        if r.until and r.until < today:
            out["po_platnosti"].append(entry)
        elif r.until and r.until <= today + timedelta(days=days):
            out["konci"].append(entry)
        elif not r.until and VALID_ANY_RE.search(r.text):
            out["necitatelne"].append(entry)
        elif is_rule(r) and (end := seems_expired(r.text, today)):
            out["mozno"].append(dict(entry, do=end.isoformat()))
        empty = len(EMPTY_RE.findall(r.text))
        if empty:
            out["prazdne"][r.section] = out["prazdne"].get(r.section, 0) + empty
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Platnosť pravidiel a nevyplnené polia v briefoch klientov")
    ap.add_argument("--client")
    ap.add_argument("--days", type=int, default=SOON_DAYS, help="koľko dní dopredu hlásiť koniec platnosti")
    ap.add_argument("--json", action="store_true", dest="as_json")
    args = ap.parse_args()
    today = date.today()
    names = [args.client] if args.client else sorted(p.parent.name for p in CLIENTS.glob("*/brief.md")
                                                     if not p.parent.name.startswith("_"))
    result = {}
    for name in names:
        rules = load(name)
        if rules is None:
            print(f"Brief clients/{name}/brief.md neexistuje.", file=sys.stderr)
            return 1
        result[name] = status(rules, today, args.days)
    if args.as_json:
        print(json.dumps(result, ensure_ascii=False))
        return 0
    titles = {"po_platnosti": "PO PLATNOSTI (odstráň, alebo predĺž po potvrdení)", "konci": f"Končí do {args.days} dní",
              "mozno": "Možno prepadnuté (dočasné pravidlo so starým dátumom, bez značky platnosti)",
              "necitatelne": "Platnosť sa nedá prečítať (píš „platí do 30. 11. 2026“)"}
    for name, s in result.items():
        empty = sum(s["prazdne"].values())
        if not empty and not any(s[k] for k in titles):
            print(f"{name}: v poriadku")
            continue
        print(f"{name}:")
        for key, title in titles.items():
            if s[key]:
                print(f"  {title}")
            for e in s[key]:
                until = f" [{sk_date(date.fromisoformat(e['do']))}]" if e["do"] else ""
                print(f"    - riadok {e['riadok']}{until}: {e['text']}")
        if empty:
            print(f"  Nevyplnené polia: {empty} (" + ", ".join(f"{k} {n}" for k, n in s["prazdne"].items()) + ")")
    return 0


if __name__ == "__main__":
    sys.exit(main())

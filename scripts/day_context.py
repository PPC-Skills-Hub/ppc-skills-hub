#!/usr/bin/env python3
"""
Koniec session: čo sa dnes urobilo a nie je zapísané
====================================================

ÚČEL
    Podklad pre príkaz /koniec-session. Claude vie, čo sa riešilo v jeho rozhovore; čo sa stalo v iných session, v aplikácii
    alebo skriptom, vidno len v súboroch. Skript ich prejde a vypíše medzery:
      - zápis do účtu (operations/api-zapisy/) bez dnešného záznamu v logu klienta,
      - dnešný report klienta, na ktorý log neodkazuje,
      - dátum do budúcnosti v dnešnom zázname logu („vyhodnotiť 30. 12.“), ku ktorému nie je termín,
      - zmeny, ktoré čakajú vo fronte na schválenie,
      - termíny po termíne a dnešné, ktoré sa dajú uzavrieť,
      - prepadnuté pravidlá v briefe klienta, na ktorom sa dnes pracovalo,
      - necommitnuté súbory a commity, ktoré nie sú na GitHube.
    Skript LEN ČÍTA súbory repozitára; účty ani internet nepotrebuje.

POUŽITIE
    python3 scripts/day_context.py                       # dnešok, všetci klienti
    python3 scripts/day_context.py --client <klient> --date 2026-12-15 [--json]

OBMEDZENIA
    - Nájde, že záznam chýba, nie či je úplný. Rozhodnutie, ktoré padlo len v rozhovore, vidí len ten rozhovor.
    - Dnešný záznam logu spozná podľa dátumu na začiatku riadka tabuľky alebo nadpisu (RRRR-MM-DD).
    - Budúci dátum v logu nemusí byť úloha (koniec akcie); preto je to otázka, nie chyba.
"""
from __future__ import annotations

import venv_guard  # noqa: F401,E402  (spustí skript cez .venv, scripts/venv_guard.py)

import argparse
import csv
import json
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HORIZON_DAYS = 120             # vzdialenejší dátum v logu býva údaj (koniec zmluvy), nie úloha
NEAR_DAYS = 1                  # termín o deň inde je ten istý (posun z víkendu)
TASK_RE = re.compile(r"vyhodnot|overi|skontrol|preveri|pripomen|zopakov|znizi|zvysi|zmeni|zapnu|vypnu|pozastav|posudi|termin")
DATE_RE = re.compile(r"(?<![\d.])(\d{1,2})\.\s?(\d{1,2})\.(?:\s?(\d{4}))?|(\d{4})-(\d{2})-(\d{2})")


# ---------- čisté pomocníky (testované v tests/test_day_context.py) ----------

def day_entries(log: str, day: date) -> list[str]:
    """Záznamy logu z daného dňa: riadky tabuľky rozhodnutí a sekcie ### s dátumom (celé, po ďalší nadpis)."""
    out, section = [], None
    for line in log.splitlines():
        if line.startswith("#"):
            section = None
            if re.match(rf"#+\s*{day.isoformat()}\b", line):
                section = len(out)
                out.append(line)
        elif section is not None:
            out[section] += "\n" + line
        elif re.match(rf"\|\s*{day.isoformat()}\s*\|", line):
            out.append(line)
    return out


def future_tasks(text: str, day: date) -> list[tuple[date, str]]:
    """Budúce dátumy vo vetách, ktoré hovoria o úlohe: [(dátum, veta)]. Dátum bez roku je najbližší budúci."""
    from brief_rules import fold
    out = []
    # veta končí bodkou a veľkým písmenom, aby ju nerozsekol dátum „30. 12.“
    for sentence in re.split(r"(?<=[.;!?])\s+(?=[A-ZÁČĎÉÍĽŇÓŠŤÚÝŽ*])|\n|\|", text):
        if not TASK_RE.search(fold(sentence)):
            continue
        for d, m, y, y2, m2, d2 in DATE_RE.findall(sentence):
            try:
                when = date(int(y2), int(m2), int(d2)) if y2 else date(int(y or day.year), int(m), int(d))
            except ValueError:
                continue
            if not y and not y2 and when < day - timedelta(days=180):
                when = when.replace(year=day.year + 1)
            if day < when <= day + timedelta(days=HORIZON_DAYS):
                out.append((when, " ".join(sentence.split())))
    return list({w: (w, s) for w, s in reversed(out)}.values())[::-1]


def missing_terms(tasks: list[tuple[date, str]], terms: list[dict], client: str) -> list[tuple[date, str]]:
    """Úlohy, pri ktorých klient (ani „všetci“) nemá termín v ten deň ±NEAR_DAYS, v akomkoľvek stave. Veta s viacerými
    dátumami je vybavená, keď termín má aspoň jeden z nich („od 1. 1. …, termín 29. 12.“)."""
    days = []
    for t in terms:
        if t["klient"] in (client, "všetci"):
            try:
                days.append(date.fromisoformat(t["datum"]))
            except ValueError:
                continue
    covered = {s for w, s in tasks if any(abs((w - d).days) <= NEAR_DAYS for d in days)}
    return [(w, s) for w, s in tasks if s not in covered]


def unlinked(reports: list[str], entries: list[str]) -> list[str]:
    text = "\n".join(entries)
    return [r for r in reports if r not in text]


def gaps(client: str, day: date, writes: list[dict], reports: list[str], log: str, terms: list[dict], queue: list[dict]) -> dict:
    """Čo klientovi za deň chýba. writes: riadky api-zapisy z toho dňa; queue: zmeny fronty v stave „čaká“."""
    entries = day_entries(log, day)
    purposes = list(dict.fromkeys(w["ucel"] for w in writes))
    return {"zapisy": purposes, "zapisy_bez_logu": purposes if not entries else [],
            "v_logu": len(entries), "reporty_bez_odkazu": unlinked(reports, entries),
            "bez_terminu": missing_terms(future_tasks("\n".join(entries), day), terms, client),
            "fronta": [z["popis"] for z in queue],
            "terminy": [f"{t['datum']} {t['co'][:150]} [{t['id']}]" for t in terms
                        if t["klient"] == client and t.get("stav") == "otvorené" and t["datum"] <= day.isoformat()]}


def excerpt(sentence: str, when: date, size: int = 200) -> str:
    """Časť dlhej vety okolo dátumu, aby bolo vidno, o akú úlohu ide."""
    if len(sentence) <= size:
        return sentence
    found = re.search(rf"(?<![\d.]){when.day}\.\s?{when.month}\.|{when.isoformat()}", sentence)
    start = max(0, (found.start() if found else 0) - size * 2 // 3)
    return ("…" if start else "") + sentence[start:start + size].strip() + ("…" if start + size < len(sentence) else "")


# ---------- čítanie ----------

def rows_of(path: Path, day: date) -> list[dict]:
    if not path.is_file():
        return []
    with open(path, encoding="utf-8", newline="") as fh:
        return [r for r in csv.DictReader(fh) if r["cas"].startswith(day.isoformat())]


def git(*args: str) -> list[str]:
    done = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=ROOT, capture_output=True, text=True)
    return [x for x in done.stdout.splitlines() if x.strip()] if done.returncode == 0 else []


def collect(day: date, only: str | None) -> dict:
    import brief_rules
    import pending_changes
    import terminy
    terms = terminy.read_terms()
    touched = {m.group(1) for line in git("log", f"--since={day} 00:00", f"--until={day} 23:59:59", "--name-only", "--format=")
               + ([x[3:] for x in git("status", "--porcelain", "-uall")] if day == date.today() else [])
               if (m := re.match(r"clients/([^/]+)/", line.strip('"')))}
    out = {}
    for folder in sorted(p for p in (ROOT / "clients").iterdir() if p.is_dir()):
        name = folder.name
        if only and name != only:
            continue
        log = folder / "log.md"
        reports = [p.name for p in (folder / "reports").glob(f"{day.isoformat()}_*.md")] if (folder / "reports").is_dir() else []
        queue = [z for z in pending_changes.load(name)["zmeny"] if z.get("stav") == pending_changes.OPEN] \
            if (pending_changes.QUEUE_DIR / f"{name}.json").is_file() else []
        g = gaps(name, day, rows_of(ROOT / "operations" / "api-zapisy" / f"{name}.csv", day), reports,
                 log.read_text(encoding="utf-8") if log.is_file() else "", terms, queue)
        g["pracovalo_sa"] = bool(name in touched or g["zapisy"] or g["v_logu"] or reports)
        rules = brief_rules.load(name) if g["pracovalo_sa"] else None
        s = brief_rules.status(rules, day) if rules else {}
        g["brief"] = [f"riadok {r['riadok']}: {r['text'][:140]}" for r in s.get("po_platnosti", []) + s.get("mozno", [])]
        if g["pracovalo_sa"] or g["fronta"] or g["terminy"]:
            out[name] = g                        # klient bez dnešnej práce ide do výpisu len súhrnom
    return out


LABELS = [("zapisy_bez_logu", "Zápis do účtu bez záznamu v logu"), ("reporty_bez_odkazu", "Dnešný report, na ktorý log neodkazuje"),
          ("bez_terminu", "Dátum v logu bez termínu (over, či je to úloha)"), ("fronta", "Čaká vo fronte na schválenie"),
          ("terminy", "Termín dnes alebo po termíne"), ("brief", "Prepadnuté pravidlo v briefe")]


def main() -> int:
    ap = argparse.ArgumentParser(description="Koniec session: čo sa dnes urobilo a nie je zapísané")
    ap.add_argument("--client")
    ap.add_argument("--date", type=date.fromisoformat, default=date.today())
    ap.add_argument("--json", action="store_true", dest="as_json")
    args = ap.parse_args()
    if args.client and not (ROOT / "clients" / args.client).is_dir():
        print(f"Priečinok clients/{args.client} neexistuje.", file=sys.stderr)
        return 1
    data = collect(args.date, args.client)
    dirty = git("status", "--porcelain") if args.date == date.today() else []
    ahead = git("log", "@{u}..HEAD", "--format=%h %s") if args.date == date.today() else []
    if args.as_json:
        print(json.dumps({"klienti": data, "necommitnute": dirty, "nepushnute": ahead}, ensure_ascii=False, default=str))
        return 0
    print(f"# Koniec session: práca {args.date.day}. {args.date.month}. {args.date.year}\n")
    worked = [n for n, g in data.items() if g["pracovalo_sa"]]
    print("Pracovalo sa na: " + (", ".join(worked) or "žiadnom klientovi (podľa súborov)") + ".")
    idle = {n: g for n, g in data.items() if not g["pracovalo_sa"]}
    for name in worked:
        g = data[name]
        found = [(label, g[key]) for key, label in LABELS if g[key]]
        print(f"\n## {name}")
        print(f"Zápisy do účtu: {len(g['zapisy'])}, záznamov v logu: {g['v_logu']}.")
        for label, items in found:
            print(f"- **{label}:**")
            for x in items:
                print(f"  - {x[0].isoformat()}: {excerpt(x[1], x[0])}" if isinstance(x, tuple) else f"  - {x}")
        if not found:
            print("- Bez medzier.")
    if idle:
        print("\n## Klienti bez dnešnej práce")
        print("- Termíny dnes alebo po termíne: " + (", ".join(f"{n} {len(g['terminy'])}" for n, g in idle.items() if g["terminy"]) or "žiadne")
              + ". Čaká vo fronte: " + (", ".join(f"{n} {len(g['fronta'])}" for n, g in idle.items() if g["fronta"]) or "nič") + ".")
    if args.date == date.today():
        print("\n## Repozitár")
        print(f"- Necommitnuté súbory: {len(dirty)}" + (": " + ", ".join(x[3:] for x in dirty[:12]) + (" …" if len(dirty) > 12 else "") if dirty else "."))
        print(f"- Commity mimo GitHubu: {len(ahead)}" + (": " + "; ".join(ahead[:6]) if ahead else "."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
